"""Official brand-site crawler: Shopify, WooCommerce/WordPress, Atom/RSS, sitemap + JSON-LD/OG pages.

Each adapter fails gracefully (returns []) so one broken site never stops the run."""
from __future__ import annotations

import re
import threading
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from catalog import CatalogMemory, price_int, product_key, rp
from newsintel import is_bundle_title
from common import Deadline, Health, HttpClient, clean_ws, days_ago, domain_of, strip_html, to_iso_date
from models import Candidate, Source
from registry import Brand
from sources.htmlmeta import (
    content_container, inline_images, jsonld_objects, ld_images, ld_types, meta_content,
    og_image_candidates, published_time, soup_of,
)
from textmine import TextMiner, format_idr

try:
    import feedparser  # type: ignore
except Exception:  # pragma: no cover
    feedparser = None

RECENT_DAYS = 180
MAX_PER_BRAND = 6          # release cards per brand per crawl
MAX_PROMO_PER_BRAND = 4    # promo (price change / sale) cards per brand per crawl
MAX_SITEMAP_PAGES = 6      # product pages fetched on a brand's first (baseline) crawl
MAX_NEW_PAGES = 8          # newly appeared product pages fetched per crawl
MAX_RECHECK_PAGES = 4      # known pages whose lastmod moved, re-read for price changes
SHOPIFY_PAGE = 250
NEW_ARRIVAL_HANDLES = ("new-arrivals", "new-arrival", "new-releases", "new-release", "new-in", "latest", "new")
# Broad outdoor/apparel brands sell lots of non-shoe gear: their store items need explicit footwear evidence
GEAR_HEAVY_CATEGORIES = {"Outdoor & Mountain", "Apparel & Footwear"}
SHOE_SIZE_RX = re.compile(r"(?<![\d.])(3[4-9]|4[0-7])(?:[.,]5)?(?![\d])")


@dataclass
class StoreProduct:
    """One product as the store lists it (before the store memory decides what's new about it)."""
    title: str
    url: str | None
    images: list[str] = field(default_factory=list)
    text: str = ""
    extra_cat_text: str = ""
    sizes: str | None = None
    size_values: list[str] = field(default_factory=list)
    price: str | None = None
    compare_price: int | None = None
    on_sale: bool = False
    store_date: str | None = None   # trustworthy creation/release date reported by the store
    lastmod: str | None = None      # sitemap lastmod (edit date, NOT a release date)
    new_arrival: bool = False
    fetched: bool = True
CURRENCY_BY_DOMAIN = {"gmt-tokyo.com": "JPY"}
# Prices as an Indonesian shopper sees them. Shopify Markets stores keep a separate, higher international price
# list: a US runner asking in Indonesian got Sagara's Cordmaster at Rp 9.270.800 instead of the Rp 5.390.000 shown
# in Indonesia (tested on a GitHub runner, Dec 2026). These cookies (they override the session's
# localization=US) plus the query below select the Indonesia market every time.
ID_MARKET_COOKIES = {"localization": "ID", "cart_currency": "IDR"}


def id_market(url: str) -> str:
    return _with_params(url, country="ID", currency="IDR")
# a new product the store sells as pre-order / coming soon → RUMOR until it's released
PREORDER_TITLE_RX = re.compile(r"(\bpre[\s-]?order\b|\[\s*PO\s*\]|\(PO\)|^PO\b|\bopen\s+po\b|\bcoming\s+soon\b|"
                               r"\bsegera\s+(?:hadir|rilis)\b|\bpre[\s-]?launch\b|\blaunching\s+soon\b)", re.I)
PREORDER_TAG_RX = re.compile(r"\b(pre[\s-]?order|preorder|coming[\s-]soon|upcoming|pre[\s-]?launch)\b", re.I)


def is_preorder(p: "StoreProduct") -> bool:
    return bool(PREORDER_TITLE_RX.search(p.title or "") or PREORDER_TAG_RX.search(p.extra_cat_text or "")
                or PREORDER_TITLE_RX.search((p.text or "")[:240]))


def _with_params(url: str, **params) -> str:
    p = urlparse(url)
    q = dict(parse_qsl(p.query))
    for k, v in params.items():
        q.setdefault(k, str(v))
    return urlunparse(p._replace(query=urlencode(q)))


GOOGLE_FAVICON = "https://www.google.com/s2/favicons?domain={host}&sz=128"


def _has_rel(rel, needle: str) -> bool:
    """BeautifulSoup passes multi-valued rel either as one string or a list."""
    if not rel:
        return False
    text = rel if isinstance(rel, str) else " ".join(rel)
    return needle in text.lower()


class BrandCrawler:
    def __init__(self, http: HttpClient, miner: TextMiner, health: Health, deadline: Deadline | None = None,
                 catalog: CatalogMemory | None = None):
        self.catalog = catalog
        self.today = catalog.today if catalog is not None else None
        self.http = http
        self.miner = miner
        self.health = health
        self.deadline = deadline
        # Every footwear product seen in a store (any age): used to give news cards real product photos
        self.pool: dict[str, list[dict]] = {}
        self._pool_lock = threading.Lock()

    def _remember(self, brand: Brand, title: str, url: str | None, images: list[str]) -> None:
        if not images:
            return
        with self._pool_lock:
            self.pool.setdefault(brand.id, []).append({"title": title, "url": url, "images": images[:3]})

    # ------------------------------------------------------------------ logos
    SIZE_GUIDE_PATHS = ("/pages/size-guide", "/pages/size-chart", "/pages/panduan-ukuran", "/size-guide",
                        "/size-chart", "/pages/size-guides")

    def fetch_size_guide(self, brand: Brand) -> str | None:
        """Brand-wide size range from the official size guide page ('EU 36 - 45'), or None."""
        if not brand.official_url:
            return None
        parsed = urlparse(brand.official_url)
        base = f"{parsed.scheme or 'https'}://{parsed.netloc}"
        for path in self.SIZE_GUIDE_PATHS:
            if self.deadline.expired(reserve=90):
                return None
            html = self.http.get_text(base + path, "brand_size_guide")
            if not html:
                continue
            found = self.sizes_from_guide_html(html)
            if found:
                self.health.inc("brand_size_guide.found")
                return found
        return None

    @staticmethod
    def sizes_from_guide_html(html: str) -> str | None:
        soup = soup_of(html)
        text = soup.get_text(" ", strip=True)
        if not re.search(r"size|ukuran", text, re.I):
            return None
        cells: list[str] = []
        for table in soup.find_all("table"):
            cells += [c.get_text(" ", strip=True) for c in table.find_all(["td", "th"])]
        nums = sorted({float(m.replace(",", ".")) for c in cells for m in re.findall(r"(?<![\d.,])(3[4-9]|4\d|50)(?:[.,]5)?(?![\d])", c)})
        if len(nums) >= 3:
            fmt = lambda x: str(int(x)) if float(x).is_integer() else str(x)
            return f"EU {fmt(nums[0])} - {fmt(nums[-1])}"
        m = re.search(r"(?:EU|size|ukuran)\s*:?\s*(3[4-9]|4\d)\s*(?:-|–|s/?d|sampai|to)\s*(3[4-9]|4\d|50)", text, re.I)
        if m and float(m.group(2)) > float(m.group(1)):
            return f"EU {m.group(1)} - {m.group(2)}"
        return None

    def fetch_logo(self, brand: Brand) -> str | None:
        """Brand logo from its own homepage: apple-touch-icon → JSON-LD logo → header logo image →
        large icon → Google's favicon service. Skipped when the official URL is a sub-page of
        another site (e.g. a retailer page), so a reseller's logo is never shown."""
        if not brand.official_url:
            return None
        parsed = urlparse(brand.official_url)
        if parsed.path not in ("", "/"):
            return None
        host = parsed.netloc
        base = f"{parsed.scheme or 'https'}://{host}"
        html = self.http.get_text(base + "/", "brand_logo")
        fallback = GOOGLE_FAVICON.format(host=host.replace("www.", ""))
        if not html:
            return fallback
        soup = soup_of(html)

        def norm_url(u: str | None) -> str | None:
            if not u or str(u).startswith("data:"):
                return None
            u = self.miner.normalize_image_url(str(u), base)
            return u if u.startswith("https://") else None

        def icon_size(tag) -> int:
            m = re.match(r"(\d+)x\d+", str(tag.get("sizes") or ""))
            return int(m.group(1)) if m else 0

        touch = sorted(soup.find_all("link", rel=lambda r: _has_rel(r, "apple-touch-icon")),
                       key=icon_size, reverse=True)
        for t in touch:
            u = norm_url(t.get("href"))
            if u:
                return u
        for obj in jsonld_objects(soup):
            if ld_types(obj) & {"organization", "brand", "store", "onlinestore", "corporation", "localbusiness"}:
                logo = obj.get("logo")
                if isinstance(logo, dict):
                    logo = logo.get("url") or logo.get("contentUrl")
                u = norm_url(logo if isinstance(logo, str) else None)
                if u:
                    return u
        for img in soup.select("header img, nav img, .header img, #header img, [class*=logo] img, img[class*=logo]"):
            hay = " ".join([str(img.get("class") or ""), str(img.get("id") or ""), str(img.get("alt") or ""),
                            str(img.get("src") or "")]).lower()
            if "logo" in hay or brand.short_name.lower() in hay:
                u = norm_url(img.get("src") or img.get("data-src"))
                if u:
                    return u
        icons = sorted(soup.find_all("link", rel=lambda r: _has_rel(r, "icon")), key=icon_size, reverse=True)
        for t in icons:
            if icon_size(t) >= 96:
                u = norm_url(t.get("href"))
                if u:
                    return u
        return fallback

    # ------------------------------------------------------------------ entry point
    def crawl(self, brand: Brand) -> list[Candidate]:
        products: list[StoreProduct] = []
        posts: list[Candidate] = []
        endpoints = list(brand.crawl_endpoints)
        tried_shopify = any("products.json" in e for e in endpoints)
        for ep in endpoints:
            if self.deadline is not None and self.deadline.expired(reserve=420):
                self.health.inc("brand_crawler.skipped_deadline")
                break
            try:
                got = self._dispatch(brand, ep)
            except Exception as exc:  # adapter bug or odd payload → log & continue
                self.health.error("brand_crawler", f"{type(exc).__name__} {domain_of(ep)}")
                continue
            products += [g for g in got if isinstance(g, StoreProduct)]
            posts += [g for g in got if isinstance(g, Candidate)]
        if not products and not posts and brand.official_url and not tried_shopify and brand.platform_hint != "news_only":
            host = urlparse(brand.official_url).netloc
            if host:
                products += self._shopify(brand, f"https://{host}/products.json?limit={SHOPIFY_PAGE}", probe=True)
        cands = self._decide(brand, products) + posts
        # dedupe by official URL, newest first; separate caps for releases and promos
        seen: set[str] = set()
        out: list[Candidate] = []
        n_rel = n_promo = 0
        for c in sorted(cands, key=lambda c: c.published or "", reverse=True):
            key = (c.official_url or c.model_name).lower()
            if key in seen:
                continue
            seen.add(key)
            if c.promo and c.store_release is False:
                if n_promo >= MAX_PROMO_PER_BRAND:
                    continue
                n_promo += 1
            else:
                if n_rel >= MAX_PER_BRAND:
                    continue
                n_rel += 1
            out.append(c)
        self.health.inc("brand_crawler.candidates", len(out))
        return out

    def _decide(self, brand: Brand, products: list[StoreProduct]) -> list[Candidate]:
        """Store memory decides: new release (first appearance), promo (price change / new sale), or neither."""
        out: list[Candidate] = []
        seen_keys: set[str] = set()
        for p in products:
            key = product_key(p.url, p.title)
            if key in seen_keys:
                continue
            seen_keys.add(key)
            if p.fetched and not self.is_footwear_product(brand, p):
                self.health.inc("brand_crawler.non_footwear")
                continue
            if p.fetched:
                self._remember(brand, p.title, p.url, p.images)
            if self.catalog is None:  # no memory (tests / tools): fall back to the store's own dates
                if p.fetched and self._recent(p.store_date):
                    out.append(self._product_candidate(brand, p, p.store_date, True, None, None))
                continue
            obs = self.catalog.observe(
                brand.id, key, name=self.miner.clean_product_title(p.title, brand.display_prefix) if p.fetched else p.title,
                price=price_int(p.price), on_sale=p.on_sale, store_date=p.store_date, lastmod=p.lastmod,
                fetched=p.fetched,
            )
            if not p.fetched:
                continue
            release = obs.is_release or (p.new_arrival and obs.first_seen is None)
            # pre-order / coming soon: RUMOR while it lasts; when the label goes away it's released
            mem = ((self.catalog.brands.get(brand.id) or {}).get("items") or {}).get(key)
            po = is_preorder(p)
            rumor = False
            if mem is not None:
                if po and (release or mem.get("po")):
                    mem["po"] = 1
                    rumor = True
                elif not po and mem.pop("po", None):
                    release = True  # pre-order is over: now it's a release
            note, kind = None, None
            if obs.price_note:
                note, kind = obs.price_note, obs.price_kind
            elif p.on_sale and (obs.sale_started or release):
                now = price_int(p.price)
                if p.compare_price and now and p.compare_price > now:
                    pct = round(100 * (p.compare_price - now) / p.compare_price)
                    note = f"Sale: {rp(now)} (was {rp(p.compare_price)}, −{pct}%)"
                else:
                    note = "On sale on the official store"
                kind = "DISCOUNT"
            if is_bundle_title(p.title) and (release or obs.price_note or obs.sale_started):
                note = note or "Bundle package on the official store"
                kind = kind or "BUNDLE"
                release = False  # a bundle is a deal, not a new shoe
            if not release and not note:
                continue
            if rumor:
                out.append(self._product_candidate(brand, p, obs.first_seen or self.today, False, None, None, rumor=True))
                continue
            first = (obs.first_seen or self.today) if release else None
            out.append(self._product_candidate(brand, p, first, release, note, kind))
        if products and self.catalog is not None:
            self.catalog.finish_brand(brand.id)
        return out

    def _product_candidate(self, brand: Brand, p: StoreProduct, first_seen: str | None, release: bool,
                           note: str | None, kind: str | None, rumor: bool = False) -> Candidate:
        title = PREORDER_TITLE_RX.sub(" ", p.title).strip(" -|·:") or p.title  # "[PO] Luthor Boots" → "Luthor Boots"
        c = self._make(
            brand, title=title, url=p.url or brand.official_url, published=first_seen, text=p.text,
            images=p.images, sizes=p.sizes, price=p.price, extra_cat_text=p.extra_cat_text, promo=bool(note),
            release_date=first_seen if release else None, status="RUMOR" if rumor else "CONFIRMED_RELEASE",
            release_display="Pre-order / coming soon in the official store" if rumor else None,
        )
        c.promo_note, c.promo_kind = note, kind
        c.store_release = release
        c.new_arrival = p.new_arrival
        return c

    def is_footwear_product(self, brand: Brand, p: StoreProduct) -> bool:
        hay = f"{p.title} {p.extra_cat_text}"
        shoe_sizes = sum(1 for v in p.size_values if SHOE_SIZE_RX.search(str(v)))
        if is_bundle_title(p.title) and (shoe_sizes or self.miner.is_footwear_text(hay)):
            return True  # "shoe + socks" bundle: still a shoe deal
        if self.miner.is_non_footwear_product(p.title, p.extra_cat_text):
            return False
        letter_sizes = sum(1 for v in p.size_values
                           if re.fullmatch(r"\s*(xx?s|s|m|l|xx?l|\d?xl|all ?size|one ?size)\s*", str(v), re.I))
        if letter_sizes and not shoe_sizes:
            return False  # S/M/L/XL → apparel
        if brand.category in GEAR_HEAVY_CATEGORIES:
            return bool(shoe_sizes) or self.miner.is_footwear_text(hay) or self.miner.is_footwear_text(p.text[:300])
        return True

    def _dispatch(self, brand: Brand, ep: str) -> list:
        low = ep.lower()
        if "products.json" in low:
            return self._shopify(brand, ep)
        if "/wp-json/wc/store" in low:
            return self._woo_store(brand, ep)
        if "/wp-json/wp/v2/posts" in low:
            return self._wp_posts(brand, ep)
        if low.endswith(".atom") or low.rstrip("/").endswith("/feed") or low.endswith(".rss"):
            return self._feed(brand, ep)
        if "sitemap" in low and low.endswith(".xml") or "sitemap_products" in low:
            return self._sitemap(brand, ep)
        return self._listing_page(brand, ep)

    # ------------------------------------------------------------------ candidate factory
    def _make(
        self, brand: Brand, *, title: str, url: str | None, published: str | None, text: str,
        images: list[str], sizes: str | None = None, price: str | None = None, model_from: str = "product",
        model_name: str | None = None, status: str | None = None, release_date: str | None = None,
        release_display: str | None = None, extra_cat_text: str = "", promo: bool = False,
    ) -> Candidate:
        host = domain_of(url) or domain_of(brand.official_url) or brand.short_name
        model = model_name or self.miner.clean_product_title(title, brand.display_prefix)
        st = status or self.miner.classify_status(title, text[:800], release_date)
        return Candidate(
            brand_id=brand.id,
            brand_name=brand.short_name,
            brand_city=brand.city,
            rank=brand.rank,
            is_top_100=brand.is_top_100,
            verified_origin=brand.verified_origin,
            model_name=model,
            model_from=model_from,
            category=self.miner.infer_category(f"{title} {extra_cat_text}", brand.category),
            status=st,
            published=published,
            release_date=release_date if release_date else (published if st == "CONFIRMED_RELEASE" else None),
            release_display=release_display,
            rumor_date=published if st == "RUMOR" else None,
            summary=clean_ws(text)[:240],
            images=self.miner.pick_images(images),
            materials=self.miner.extract_materials(f"{title} {text}"),
            sizes=sizes or self.miner.extract_sizes(text),
            price_idr=price or self.miner.extract_price_idr(text),
            official_url=url or brand.official_url,
            sources=[Source(title=clean_ws(title)[:160], publisher=host, url=url or (brand.official_url or ""),
                            published_at=published, kind="official")],
            from_brand_site=True,
            headline=title,
            promo=promo,
            release_from_text=True,  # store publish date = official release date
        )

    def _recent(self, published: str | None) -> bool:
        d = days_ago(published)
        return d is not None and -30 <= d <= RECENT_DAYS

    def _img(self, url: str | None, base: str, w=None, h=None) -> str | None:
        if not url:
            return None
        u = self.miner.normalize_image_url(str(url), base)
        return u if self.miner.image_ok(u, w, h) else None

    # ------------------------------------------------------------------ Shopify
    @staticmethod
    def _shopify_sizes(p: dict) -> str | None:
        options = p.get("options") or []
        size_pos = None
        for o in options:
            if isinstance(o, dict) and re.search(r"size|ukuran|\buk\b|\beu\b|\bus\b", str(o.get("name", "")), re.I):
                size_pos = o.get("position")
                break
        vals: list[str] = []
        for v in p.get("variants") or []:
            if not isinstance(v, dict) or v.get("available") is False:
                continue
            if size_pos:
                val = v.get(f"option{size_pos}")
                if val:
                    vals.append(str(val))
            else:
                for k in ("option1", "option2", "option3"):
                    if v.get(k):
                        vals.append(str(v[k]))
        return TextMiner.sizes_from_values(vals)

    @staticmethod
    def _shopify_price(p: dict, host: str) -> str | None:
        if CURRENCY_BY_DOMAIN.get(host, "IDR") != "IDR":
            return None
        prices = []
        for v in p.get("variants") or []:
            try:
                prices.append(float(v.get("price")))
            except (TypeError, ValueError):
                continue
        if not prices:
            return None
        lo = min(prices)
        if lo < 20_000:  # not rupiah-looking
            return None
        return format_idr(lo)

    @staticmethod
    def _shopify_on_sale(p: dict) -> bool:
        for v in p.get("variants") or []:
            try:
                cmp, price = float(v.get("compare_at_price") or 0), float(v.get("price") or 0)
            except (TypeError, ValueError):
                continue
            if v.get("available") is not False and cmp > price > 0:
                return True
        return False

    def _shopify_new_arrivals(self, brand: Brand, base: str) -> set[str]:
        """Handles in the store's own 'new arrivals' collection (found once, re-checked weekly when absent)."""
        if self.catalog is None:
            return set()
        handle, age = self.catalog.new_arrivals_handle(brand.id)
        if handle:
            candidates = [handle]
        elif age is not None and age < 7:
            return set()
        else:
            candidates = list(NEW_ARRIVAL_HANDLES)
        for h in candidates:
            data = self.http.get_json(id_market(f"{base}/collections/{h}/products.json?limit=60"), "brand_shopify_new",
                                      cookies=ID_MARKET_COOKIES)
            if isinstance(data, dict) and isinstance(data.get("products"), list) and data["products"]:
                if h != handle:
                    self.catalog.set_new_arrivals_handle(brand.id, h)
                return {p.get("handle") for p in data["products"] if isinstance(p, dict) and p.get("handle")}
        self.catalog.set_new_arrivals_handle(brand.id, None)
        return set()

    def _shopify(self, brand: Brand, url: str, probe: bool = False) -> list[StoreProduct]:
        if "limit=" in url:
            url = re.sub(r"([?&])limit=\d+", rf"\g<1>limit={SHOPIFY_PAGE}", url)
        else:
            url = _with_params(url, limit=SHOPIFY_PAGE)
        data = self.http.get_json(id_market(url), "brand_shopify", cookies=ID_MARKET_COOKIES)
        if not isinstance(data, dict) or not isinstance(data.get("products"), list):
            if probe:
                self.health.inc("brand_shopify.probe_miss")
            return []
        parsed = urlparse(url)
        base = f"{parsed.scheme}://{parsed.netloc}"
        host = domain_of(url)
        new_handles = self._shopify_new_arrivals(brand, base)
        out: list[StoreProduct] = []
        for p in data["products"]:
            if not isinstance(p, dict):
                continue
            title = clean_ws(p.get("title"))
            if not title:
                continue
            ptype = clean_ws(p.get("product_type"))
            tags = p.get("tags") or []
            tags_s = " ".join(tags) if isinstance(tags, list) else str(tags)
            # first publication on the official store = release date (published_at moves on re-publish)
            dates = [d for d in (to_iso_date(p.get("created_at")), to_iso_date(p.get("published_at"))) if d]
            imgs = []
            for im in p.get("images") or []:
                if isinstance(im, dict):
                    u = self._img(im.get("src"), base, im.get("width"), im.get("height"))
                    if u:
                        imgs.append(u)
            handle = p.get("handle")
            compare = 0
            size_vals: list[str] = []
            for v in p.get("variants") or []:
                if not isinstance(v, dict):
                    continue
                try:
                    compare = max(compare, int(float(v.get("compare_at_price") or 0)))
                except (TypeError, ValueError):
                    pass
                size_vals += [str(v.get(k)) for k in ("option1", "option2", "option3") if v.get(k)]
            out.append(StoreProduct(
                title=title, url=f"{base}/products/{handle}" if handle else brand.official_url, images=imgs,
                text=f"{strip_html(p.get('body_html'))} {ptype} {tags_s}", extra_cat_text=f"{ptype} {tags_s}",
                sizes=self._shopify_sizes(p), size_values=size_vals, price=self._shopify_price(p, host),
                compare_price=compare or None, on_sale=self._shopify_on_sale(p),
                store_date=min(dates) if dates else None, new_arrival=bool(handle and handle in new_handles),
            ))
        self.health.inc("brand_shopify.products", len(out))
        return out

    # ------------------------------------------------------------------ WooCommerce Store API
    def _woo_dates(self, base: str) -> dict[str, str]:
        data = self.http.get_json(f"{base}/wp-json/wp/v2/product?per_page=60&_fields=id,date,link", "brand_woo")
        out: dict[str, str] = {}
        if isinstance(data, list):
            for row in data:
                if isinstance(row, dict) and row.get("id") is not None and row.get("date"):
                    out[str(row["id"])] = to_iso_date(row["date"]) or ""
        return out

    def _woo_store(self, brand: Brand, url: str) -> list[StoreProduct]:
        data = self.http.get_json(_with_params(url, orderby="date", order="desc", per_page=60), "brand_woo")
        if not isinstance(data, list):
            return []
        parsed = urlparse(url)
        base = f"{parsed.scheme}://{parsed.netloc}"
        dates = self._woo_dates(base)
        out: list[StoreProduct] = []
        for p in data:
            if not isinstance(p, dict):
                continue
            title = clean_ws(strip_html(p.get("name")))
            if not title:
                continue
            cats = " ".join(clean_ws(c.get("name")) for c in p.get("categories") or [] if isinstance(c, dict))
            imgs = [u for u in (self._img(i.get("src"), base) for i in p.get("images") or [] if isinstance(i, dict)) if u]
            desc = strip_html(f"{p.get('short_description') or ''} {p.get('description') or ''}")
            sizes_vals: list[str] = []
            for attr in p.get("attributes") or []:
                if isinstance(attr, dict) and re.search(r"size|ukuran", str(attr.get("name", "")), re.I):
                    sizes_vals += [str(t.get("name")) for t in attr.get("terms") or [] if isinstance(t, dict)]
            price = None
            compare = None
            pr = p.get("prices") or {}
            on_sale = bool(p.get("on_sale"))
            try:
                minor = int(pr.get("currency_minor_unit") or 0)
                reg = int(pr.get("regular_price") or 0) / (10 ** minor)
                now = int(pr.get("sale_price") or pr.get("price") or 0) / (10 ** minor)
                on_sale = on_sale or reg > now > 0
                if (pr.get("currency_code") or "IDR").upper() == "IDR":
                    if pr.get("price"):
                        price = format_idr(int(pr["price"]) / (10 ** minor))
                    compare = int(reg) if reg > now > 0 else None
            except (TypeError, ValueError):
                pass
            out.append(StoreProduct(
                title=title, url=p.get("permalink") or brand.official_url, images=imgs, text=desc,
                extra_cat_text=cats, sizes=TextMiner.sizes_from_values(sizes_vals), size_values=sizes_vals,
                price=price, compare_price=compare, on_sale=on_sale, store_date=dates.get(str(p.get("id"))) or None,
            ))
        self.health.inc("brand_woo.products", len(out))
        return out

    # ------------------------------------------------------------------ WordPress posts / feeds
    def _post_candidate(self, brand: Brand, title: str, link: str, published: str | None, html: str,
                        featured: list[str]) -> Candidate | None:
        text = strip_html(html)
        hay = f"{title} {text[:600]}"
        if not self._recent(published):
            return None
        has_signal = bool(self.miner.extract_release_date(hay)[0]) or any(
            s for s in self.miner.release_signals + self.miner.rumor_signals if s and s.lower() in hay.lower()
        )
        if not (has_signal and self.miner.is_footwear_text(hay)):
            return None
        base = f"{urlparse(link).scheme}://{urlparse(link).netloc}"
        imgs = [u for u in (self._img(f, base) for f in featured) if u]
        node = soup_of(html)
        for u, w, h, _alt in inline_images(node, base):
            ok = self._img(u, base, w, h)
            if ok:
                imgs.append(ok)
        iso, display = self.miner.extract_release_date(hay)
        model = self.miner.extract_model_name(title, brand.display_prefix, [brand.name, brand.short_name],
                                              body=text, known_models=brand.alias_keywords)
        return self._make(
            brand, title=title, url=link, published=published, text=text, images=imgs,
            model_from="headline_model" if model else "headline",
            model_name=model or self.miner.headline_name(title, brand.display_prefix),
            release_date=iso, release_display=display,
        )

    def _wp_posts(self, brand: Brand, url: str) -> list[Candidate]:
        data = self.http.get_json(_with_params(url, _embed=1), "brand_wp")
        if not isinstance(data, list):
            return []
        out = []
        for post in data[:10]:
            if not isinstance(post, dict):
                continue
            title = clean_ws(strip_html((post.get("title") or {}).get("rendered")))
            html = (post.get("content") or {}).get("rendered") or (post.get("excerpt") or {}).get("rendered") or ""
            featured = []
            emb = post.get("_embedded") or {}
            for m in emb.get("wp:featuredmedia") or []:
                if isinstance(m, dict) and m.get("source_url"):
                    featured.append(m["source_url"])
            c = self._post_candidate(brand, title, post.get("link") or "", to_iso_date(post.get("date")), html, featured)
            if c:
                out.append(c)
        self.health.inc("brand_wp.posts", len(out))
        return out

    def _feed(self, brand: Brand, url: str) -> list[Candidate]:
        text = self.http.get_text(url, "brand_feed")
        if not text:
            return []
        entries: list[dict] = []
        if feedparser is not None:
            for e in feedparser.parse(text).entries[:10]:
                content = ""
                if e.get("content"):
                    content = e["content"][0].get("value", "")
                entries.append({
                    "title": e.get("title", ""), "link": e.get("link", ""),
                    "date": e.get("published") or e.get("updated"), "html": content or e.get("summary", ""),
                })
        else:
            try:
                root = ET.fromstring(text.encode("utf-8"))
            except ET.ParseError:
                return []
            ns = {"a": "http://www.w3.org/2005/Atom"}
            for e in root.findall("a:entry", ns)[:10]:
                link = e.find("a:link", ns)
                entries.append({
                    "title": e.findtext("a:title", "", ns), "link": link.get("href", "") if link is not None else "",
                    "date": e.findtext("a:published", "", ns) or e.findtext("a:updated", "", ns),
                    "html": e.findtext("a:content", "", ns) or e.findtext("a:summary", "", ns),
                })
            for it in root.iter("item"):
                entries.append({"title": it.findtext("title", ""), "link": it.findtext("link", ""),
                                "date": it.findtext("pubDate"), "html": it.findtext("description", "")})
        out = []
        for e in entries[:10]:
            c = self._post_candidate(brand, clean_ws(strip_html(e["title"])), e["link"], to_iso_date(e["date"]), e["html"], [])
            if c:
                out.append(c)
        return out

    # ------------------------------------------------------------------ sitemaps + product pages
    @staticmethod
    def _parse_sitemap(xml_text: str) -> tuple[list[tuple[str, str | None]], list[str]]:
        urls: list[tuple[str, str | None]] = []
        children: list[str] = []
        try:
            root = ET.fromstring(xml_text.encode("utf-8") if isinstance(xml_text, str) else xml_text)
        except ET.ParseError:
            return urls, children
        tag = root.tag.split("}")[-1]
        for node in root:
            loc = lastmod = None
            for child in node:
                ctag = child.tag.split("}")[-1]
                if ctag == "loc":
                    loc = (child.text or "").strip()
                elif ctag == "lastmod":
                    lastmod = (child.text or "").strip()
            if not loc:
                continue
            if tag == "sitemapindex":
                children.append(loc)
            else:
                urls.append((loc, lastmod))
        return urls, children

    @staticmethod
    def _slug_name(url: str) -> str:
        slug = urlparse(url).path.rstrip("/").split("/")[-1]
        slug = re.sub(r"\.html?$", "", slug)
        return " ".join(w for w in re.split(r"[-_]+", slug) if w).title()[:90]

    def _sitemap(self, brand: Brand, url: str) -> list:
        """Product sitemaps list every product with an EDIT date (lastmod), never a release date. New releases
        are URLs that were not in the sitemap on earlier crawls; known URLs whose lastmod moved are re-read
        (a few per run) to catch price changes."""
        text = self.http.get_text(url, "brand_sitemap")
        if not text:
            return []
        urls, children = self._parse_sitemap(text)
        if children:
            prefer = [c for c in children if "product" in c.lower()] or [c for c in children if "post" in c.lower()]
            for child in (prefer or children)[:2]:
                sub = self.http.get_text(child, "brand_sitemap")
                if sub:
                    urls.extend(self._parse_sitemap(sub)[0])
        productish = [(u, to_iso_date(m) if m else None) for u, m in urls
                      if re.search(r"/(products?|p|produk|shop|item)/", u, re.I)]
        if not productish:
            # a posts sitemap: blog posts announcing releases (dated by lastmod ≈ post date)
            recent = sorted([(u, to_iso_date(m)) for u, m in urls if m and self._recent(to_iso_date(m))],
                            key=lambda x: x[1] or "", reverse=True)[:MAX_SITEMAP_PAGES]
            out = []
            for u, d in recent:
                r = self._product_page(brand, u, d)
                if r is not None:
                    out.append(r)
            return out
        out: list = []
        mem = self.catalog
        if mem is None or not mem.has_baseline(brand.id):
            # First crawl of this brand: everything in the store already existed. Record it all and read a few
            # pages to learn names and prices; none of it becomes a "new release".
            if mem is not None:
                for u, m in productish:
                    mem.observe(brand.id, product_key(u, ""), name=self._slug_name(u), lastmod=m)
                mem.finish_brand(brand.id)
            pick = sorted(productish, key=lambda x: x[1] or "", reverse=True)[:MAX_SITEMAP_PAGES]
            for u, m in pick:
                if self.deadline is not None and self.deadline.expired(reserve=420):
                    break
                r = self._product_page(brand, u, m)
                if r is not None:
                    out.append(r)
            self.health.inc("brand_sitemap.baseline_urls", len(productish))
            return out
        pending = set(mem.pending_fetch(brand.id))
        new, moved = [], []
        for u, m in productish:
            k = product_key(u, "")
            if not mem.known(brand.id, k) or k in pending:
                new.append((u, m))
            else:
                old = mem.lastmod(brand.id, k)
                if m and old and old != m:
                    moved.append((u, m))
                mem.touch(brand.id, k)
        fetch_new = new[:MAX_NEW_PAGES]
        fetch_moved = sorted(moved, key=lambda x: x[1] or "", reverse=True)[:MAX_RECHECK_PAGES]
        for u, m in new[MAX_NEW_PAGES:]:
            out.append(StoreProduct(title=self._slug_name(u), url=u, lastmod=m, fetched=False))
        for u, m in fetch_new + fetch_moved:
            if self.deadline is not None and self.deadline.expired(reserve=420):
                break
            r = self._product_page(brand, u, m)
            if r is not None:
                out.append(r)
        self.health.inc("brand_sitemap.new_urls", len(new))
        self.health.inc("brand_sitemap.rechecked", len(fetch_moved))
        return out

    def _product_page(self, brand: Brand, url: str, lastmod: str | None):
        """A product page → StoreProduct; a blog post announcing a release → Candidate; else None."""
        html = self.http.get_text(url, "brand_page")
        if not html:
            return None
        soup = soup_of(html)
        ld = jsonld_objects(soup)
        base = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
        product = next((o for o in ld if ld_types(o) & {"product", "productgroup"}), None)
        title = None
        desc = ""
        imgs: list[str] = []
        price = None
        sizes = None
        vals: list[str] = []
        release = None
        if product:
            title = clean_ws(product.get("name"))
            desc = strip_html(str(product.get("description") or ""))
            imgs = [u for u in (self._img(i, base) for i in ld_images(product)) if u]
            release = to_iso_date(product.get("releaseDate"))
            offers = product.get("offers")
            offer_list = offers if isinstance(offers, list) else [offers] if isinstance(offers, dict) else []
            for off in offer_list:
                try:
                    if str(off.get("priceCurrency", "IDR")).upper() == "IDR":
                        val = off.get("price") or off.get("lowPrice")
                        if val is not None and float(val) >= 20_000:
                            price = format_idr(float(val))
                            break
                except (TypeError, ValueError, AttributeError):
                    continue
            variants = product.get("hasVariant") or []
            vals = [str(v.get("size")) for v in variants if isinstance(v, dict) and v.get("size")]
            if product.get("size"):
                vals.append(str(product["size"]))
            sizes = TextMiner.sizes_from_values(vals)
        else:
            og_type = (meta_content(soup, "og:type") or "").lower()
            if "product" not in og_type:
                # could be a blog post announcing a release
                art = next((o for o in ld if ld_types(o) & {"article", "newsarticle", "blogposting"}), None)
                if art or "article" in og_type:
                    t = clean_ws(meta_content(soup, "og:title") or (soup.title.string if soup.title else ""))
                    feat = [u for u, _w, _h in og_image_candidates(soup)]
                    return self._post_candidate(brand, t, url, to_iso_date(published_time(soup, ld)) or lastmod,
                                                str(content_container(soup)), feat) if t else None
                return None
            title = clean_ws(meta_content(soup, "og:title"))
            desc = clean_ws(meta_content(soup, "og:description", "description") or "")
            amt = meta_content(soup, "product:price:amount", "og:price:amount")
            cur = (meta_content(soup, "product:price:currency", "og:price:currency") or "IDR").upper()
            try:
                if amt and cur == "IDR" and float(amt) >= 20_000:
                    price = format_idr(float(amt))
            except ValueError:
                pass
        if not title:
            return None
        for u, w, h in og_image_candidates(soup):
            ok = self._img(u, base, w, h)
            if ok:
                imgs.append(ok)
        compare = None
        cmp_amt = meta_content(soup, "product:original_price:amount", "og:original_price:amount")
        try:
            compare = int(float(cmp_amt)) if cmp_amt else None
        except ValueError:
            compare = None
        now = price_int(price) or 0
        return StoreProduct(
            title=title, url=url, images=imgs, text=desc, sizes=sizes, size_values=vals, price=price,
            compare_price=compare, on_sale=bool(compare and now and compare > now), store_date=release,
            lastmod=lastmod,
        )

    def _listing_page(self, brand: Brand, url: str) -> list[StoreProduct]:
        """Collection/category pages: only JSON-LD Product/ItemList entries that carry a date."""
        html = self.http.get_text(url, "brand_listing")
        if not html:
            return []
        soup = soup_of(html)
        out = []
        for obj in jsonld_objects(soup):
            types = ld_types(obj)
            items = []
            if "itemlist" in types:
                for el in obj.get("itemListElement") or []:
                    if isinstance(el, dict):
                        items.append(el.get("item") if isinstance(el.get("item"), dict) else el)
            elif "product" in types:
                items.append(obj)
            for it in items:
                if not isinstance(it, dict):
                    continue
                published = to_iso_date(it.get("releaseDate") or it.get("datePublished"))
                name = clean_ws(it.get("name"))
                if not name or not self._recent(published):
                    continue
                base = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
                imgs = [u for u in (self._img(i, base) for i in ld_images(it)) if u]
                out.append(StoreProduct(title=name, url=it.get("url") or url, images=imgs,
                                        text=strip_html(str(it.get("description") or "")), store_date=published))
        return out
