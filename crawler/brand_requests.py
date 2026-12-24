"""Brands suggested from the Android app ("Suggest a brand").

Flow: the app sends `newbrand:` lines in its usual suggestion issue (only the repo owner's issues are
applied) → import_assets.py records them here as "checking" → each crawl researches a few of them:

  * its shop (Shopify / WooCommerce / sitemap) — does it sell footwear, priced in rupiah?
  * Google News — headlines that name the brand next to shoe words (never person, sports or unrelated
    event stories), and whether they call it Indonesian / local or foreign.

Outcome: "added" (joins discovered_brands.json → tracked on Radar, Other Local, Search, brand pages, and in
the monthly Top 100 re-rank like any other brand), "needs_info" (nothing found after 14 days),
"not_added" (foreign, or no footwear), or "tracked" (already followed). With "Trust my pick" the brand is
added on the owner's word when nothing contradicts it.

State: data/state/brand_requests.json. The app reads the public summary in data/brand_requests.json.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
from urllib.parse import urlparse

from common import DATA_DIR, load_json, slugify
from discovered import clean_name, plausible
from newsintel import sports_news

STATE_PATH = os.path.join(DATA_DIR, "state", "brand_requests.json")
PUBLIC_PATH = os.path.join(DATA_DIR, "brand_requests.json")
PER_RUN = 3                # brands researched per crawl (keeps Google News happy)
GIVE_UP_DAYS = 14          # then "needs info"
STATUS_LABEL = {"checking": "Checking", "added": "Added", "tracked": "Already tracked",
                "needs_info": "Needs info", "not_added": "Not added"}
CATEGORIES = ("Sneakers & Running", "Formal/Dress", "Outdoor & Mountain", "Football & Futsal", "Basketball",
              "Sandal", "Safety Shoes")
MARKETPLACES = ("tokopedia.com", "shopee.co.id", "blibli.com", "lazada.co.id", "tiktok.com", "zalora.co.id",
                "bukalapak.com")
ID_MARKET_COOKIES = {"localization": "ID", "cart_currency": "IDR"}

SHOE_RX = re.compile(r"\b(sepatu|shoes?|sneakers?|footwear|sandal|sendal|slides?|boots?|loafers?|pantofel|"
                     r"oxford|derby|mules|heels|wedges|slip[- ]on|kets|espadrilles?|clogs?|flip[- ]?flops?)\b", re.I)
NEWS_SHOE_RX = re.compile(r"\b(sepatu|shoes?|sneakers?|footwear|sandal|sendal|boots|loafers?|pantofel|alas\s+kaki|"
                          r"brand\s+lokal|jenama\s+lokal|merek\s+lokal|local\s+brand)\b", re.I)
LOCAL_RX = re.compile(
    r"\b(lokal|local\s+brand|buatan\s+indonesia|made\s+in\s+indonesia|produk\s+indonesia|karya\s+anak\s+bangsa|"
    r"umkm|cibaduyut|asal\s+(?:indonesia|bandung|jakarta|surabaya|yogyakarta|jogja|bali|malang|medan|semarang|"
    r"solo|bogor|depok|tangerang|bekasi|makassar|garut|sidoarjo|mojokerto|magetan|tasikmalaya|cimahi|denpasar)|"
    r"(?:bandung|jakarta|surabaya|yogyakarta|jogja|bali|malang|semarang|bogor|tangerang)-based)\b", re.I)
FOREIGN_RX = re.compile(
    r"\b(?:asal|dari|brand|merek|jenama|buatan|made\s+in)\s+(jepang|japan|korea|amerika|america|usa|eropa|europe|"
    r"italia|italy|inggris|uk|jerman|germany|prancis|perancis|france|spanyol|spain|china|tiongkok|thailand|"
    r"vietnam|malaysia|singapura|singapore|australia|taiwan|filipina)\b", re.I)
PERSON_RX = re.compile(r"\b(kata|ujar|mengatakan|pemain|artis|aktor|aktris|penyanyi|selebgram|influencer|pelatih|"
                       r"istri|suami|anak|meninggal|menikah|ditangkap|tersangka|pak|bu|mas|mbak)\b", re.I)
NON_SHOE_RX = re.compile(r"\b(shirt|t-?shirt|kaos|kemeja|hoodie|jacket|jaket|celana|pants|jeans|dress|rok|skirt|"
                         r"bag|tas|wallet|dompet|cap|topi|hat|sock|kaos\s+kaki|belt|sabuk|watch|jam|perfume|parfum|"
                         r"mask|masker|keychain|gantungan|sticker|voucher|gift\s+card)\b", re.I)


def _today() -> str:
    from common import today_jakarta
    return today_jakarta().isoformat()


def classify_links(links: list[str]) -> dict:
    out = {"website": None, "instagram": None, "marketplace": None, "other": []}
    for raw in links:
        u = raw.strip().rstrip(").,")
        if not re.match(r"^https?://\S+\.\S+", u):
            m = re.match(r"^@?([A-Za-z0-9._]{2,30})$", u)
            if m and not out["instagram"]:
                out["instagram"] = m.group(1)
            continue
        host = (urlparse(u).hostname or "").lower().removeprefix("www.")
        if host.endswith("instagram.com"):
            h = urlparse(u).path.strip("/").split("/")[0]
            if h and not out["instagram"]:
                out["instagram"] = h
        elif any(host == m or host.endswith("." + m) for m in MARKETPLACES):
            out["marketplace"] = out["marketplace"] or u
        elif host and not out["website"] and not host.endswith(("linktr.ee", "facebook.com", "x.com", "twitter.com",
                                                                 "youtube.com", "wa.me", "whatsapp.com")):
            out["website"] = f"{urlparse(u).scheme}://{urlparse(u).hostname}"
        else:
            out["other"].append(u)
    return out


def name_in(text: str, name: str) -> re.Match | None:
    return re.search(r"(?<![\w&])" + re.escape(name) + r"(?![\w&])", text or "", re.I)


def headline_about_brand(title: str, name: str) -> bool:
    """The headline names the brand next to shoe words, and is not a person or sports story."""
    m = name_in(title, name)
    if not m or sports_news(title):
        return False
    s, e = m.span()
    around = f"{title[max(0, s - 80): s]} … {title[e: e + 80]}"  # shoe words outside the name itself
    if not NEWS_SHOE_RX.search(around):
        return False
    near = title[max(0, s - 40): e + 40]
    if PERSON_RX.search(near) and not SHOE_RX.search(f"{title[max(0, s - 14): s]} … {title[e: e + 14]}"):
        return False
    return True


class BrandRequests:
    def __init__(self, path: str = STATE_PATH, public_path: str = PUBLIC_PATH):
        self.path, self.public_path = path, public_path
        data = load_json(path, {}) or {}
        self.requests: dict[str, dict] = dict(data.get("requests") or {})

    # ------------------------------------------------------------------ intake (import_assets.py)
    def submit(self, name: str, links: list[str], city: str | None = None, category: str | None = None,
               note: str | None = None, trust: bool = False, issue: int | None = None,
               today: str | None = None) -> dict | None:
        name = clean_name(name)
        if not plausible(name):
            return None
        today = today or _today()
        rid = slugify(name)
        req = self.requests.get(rid)
        if req is None:
            req = {"id": rid, "name": name, "links": [], "submitted": today, "attempts": 0}
            self.requests[rid] = req
        for u in links:
            if u and u not in req["links"]:
                req["links"].append(u)
        if city:
            req["city"] = city[:40]
        if category in CATEGORIES:
            req["category"] = category
        if note:
            req["note"] = note[:200]
        req["trust"] = bool(trust) or bool(req.get("trust"))
        if issue:
            req["issue"] = issue
        if req.get("status") in (None, "needs_info", "not_added"):  # new info → check again
            req.update(status="checking", reason="Waiting for the next crawl", attempts=0, resubmitted=today)
        return req

    def pending(self, today: str, limit: int = PER_RUN) -> list[dict]:
        todo = [r for r in self.requests.values() if r.get("status") == "checking" and r.get("checked") != today]
        todo.sort(key=lambda r: (r.get("attempts", 0), r.get("submitted", "")))
        return todo[:limit]

    # ------------------------------------------------------------------ research (each crawl)
    def research(self, req: dict, *, http, news, registry, today: str) -> dict | None:
        """Updates `req` in place; returns a registry entry when the brand should be added."""
        name = req["name"]
        req["checked"] = today
        req["attempts"] = int(req.get("attempts") or 0) + 1
        known = self._known(registry, name)
        if known:
            req.update(status="tracked", brand_id=known, reason="Already followed by Pakai Jalan")
            return None
        if any(b.get("name", "").lower() == name.lower() for b in registry.blocked):
            req.update(status="not_added", reason="On the foreign / not-local brand list")
            return None
        links = classify_links(req.get("links") or [])
        shop = self._probe_shop(http, links["website"]) if links["website"] else {}
        ev = self._news(news, name)
        req["evidence"] = {
            "shop": shop.get("platform"), "shop_products": shop.get("products", 0),
            "shop_footwear": shop.get("footwear", 0), "news": ev["news"], "local_mentions": ev["local"],
            "foreign_mentions": ev["foreign"], "links": ev["links"][:3],
        }
        if ev["foreign"] and ev["foreign"] > ev["local"] and not req.get("trust"):
            req.update(status="not_added", reason=f"News calls it a brand from {ev['country'].title()}")
            return None
        if shop.get("products", 0) >= 5 and shop.get("footwear", 0) == 0:
            req.update(status="not_added", reason="Its shop sells no footwear")
            return None
        website = links["website"] or ""
        local_ok = bool(ev["local"] or links["marketplace"] or shop.get("idr")
                        or (urlparse(website).hostname or "").endswith(".id"))
        shoe_ok = shop.get("footwear", 0) >= 2 or ev["news"] >= 1
        if local_ok and shoe_ok:
            req.update(status="added", reason="Confirmed: Indonesian footwear brand")
            return self._entry(req, links, shop, registry, owner_added=False)
        if req.get("trust"):
            req.update(status="added", reason="Added on your word (Trust my pick)")
            return self._entry(req, links, shop, registry, owner_added=True)
        days = (dt.date.fromisoformat(today) - dt.date.fromisoformat(req.get("resubmitted") or req["submitted"])).days
        if days >= GIVE_UP_DAYS:
            req.update(status="needs_info", reason="Couldn't confirm it's an Indonesian footwear brand. Add its "
                                                    "website, marketplace shop or a news link, or use Trust my pick.")
        else:
            missing = [] if local_ok else ["Indonesian origin"]
            missing += [] if shoe_ok else ["footwear"]
            req.update(status="checking", reason=f"Still looking for proof of {' and '.join(missing)}")
        return None

    @staticmethod
    def _known(registry, name: str) -> str | None:
        n = name.lower()
        rid = slugify(name)
        for b in registry.all_brands():
            if b.id == rid or n in {b.name.lower(), b.short_name.lower()} or n in {a.lower() for a in b.alias_keywords}:
                return b.id
        return None

    @staticmethod
    def _probe_shop(http, base: str) -> dict:
        """Shopify products.json → WooCommerce Store API → sitemap. Counts footwear products, checks rupiah."""
        base = base.rstrip("/")
        q = "country=ID&currency=IDR"
        data = http.get_json(f"{base}/products.json?limit=60&{q}", "brand_request", cookies=ID_MARKET_COOKIES)
        if isinstance(data, dict) and isinstance(data.get("products"), list):
            prods = data["products"]
            shoes, prices = 0, []
            for p in prods:
                text = f"{p.get('title', '')} {p.get('product_type', '')} {' '.join(p.get('tags') or [])}"
                if SHOE_RX.search(text) and not NON_SHOE_RX.search(p.get("title", "")):
                    shoes += 1
                for v in p.get("variants") or []:
                    try:
                        prices.append(float(v.get("price")))
                    except (TypeError, ValueError):
                        pass
            return {"platform": "shopify", "products": len(prods), "footwear": shoes,
                    "idr": bool(prices) and sorted(prices)[len(prices) // 2] >= 20000,
                    "endpoints": [f"{base}/products.json?limit=15"]}
        data = http.get_json(f"{base}/wp-json/wc/store/v1/products?per_page=40", "brand_request")
        if isinstance(data, list):
            shoes = sum(1 for p in data if SHOE_RX.search(f"{p.get('name', '')} "
                                                           f"{' '.join(c.get('name', '') for c in p.get('categories') or [])}")
                        and not NON_SHOE_RX.search(p.get("name", "")))
            cur = {((p.get("prices") or {}).get("currency_code") or "").upper() for p in data}
            return {"platform": "wordpress", "products": len(data), "footwear": shoes, "idr": "IDR" in cur,
                    "endpoints": [f"{base}/wp-json/wc/store/v1/products?per_page=15"]}
        sm = http.get_text(f"{base}/sitemap.xml", "brand_request")
        home = http.get_text(base, "brand_request") or ""
        out = {"platform": None, "products": 0, "footwear": 0,
               "idr": bool(re.search(r"\bRp\.?\s?\d", home)) or 'lang="id' in home.lower()}
        if sm and ("<urlset" in sm or "<sitemapindex" in sm):
            out.update(platform="sitemap", endpoints=[f"{base}/sitemap.xml"])
            out["footwear"] = len(re.findall(r"/(?:products?|produk|shop)/[^<]*?(?:sepatu|shoe|sneaker|boot|sandal|loafer)",
                                             sm, re.I))
        elif SHOE_RX.search(home):
            out["footwear"] = len(SHOE_RX.findall(home[:200000])) // 3
        return out

    @staticmethod
    def _news(news, name: str) -> dict:
        ev = {"news": 0, "local": 0, "foreign": 0, "country": "", "links": []}
        if news is None:
            return ev
        q = f'"{name}" (sepatu OR sneakers OR footwear OR sandal OR boots OR "brand lokal") when:1y'
        try:
            items = news.search(q, "brand_request")
        except Exception:  # noqa: BLE001 - research is best effort
            return ev
        seen = set()
        for it in items[:40]:
            title = it.clean_title() if hasattr(it, "clean_title") else it.title
            if title in seen or not headline_about_brand(title, name):
                continue
            seen.add(title)
            ev["news"] += 1
            text = f"{title} {getattr(it, 'description', '')}"
            if LOCAL_RX.search(text):
                ev["local"] += 1
            f = FOREIGN_RX.search(text)
            if f:
                ev["foreign"] += 1
                ev["country"] = f.group(1)
            if len(ev["links"]) < 3:
                ev["links"].append({"title": title[:140], "url": it.gn_url, "publisher": it.publisher})
        return ev

    @staticmethod
    def _entry(req: dict, links: dict, shop: dict, registry, owner_added: bool) -> dict:
        name = req["name"]
        bid = slugify(name)
        ids = {b.id for b in registry.all_brands()}
        if bid in ids:
            bid = f"{bid}-footwear"
        req["brand_id"] = bid
        official = links["website"] if shop.get("platform") or not links["marketplace"] else links["marketplace"]
        official = official or links["marketplace"] or (f"https://www.instagram.com/{links['instagram']}"
                                                       if links["instagram"] else None)
        return {
            "id": bid, "name": name, "category": req.get("category") or "Sneakers & Running",
            "city": req.get("city") or "Indonesia", "status": "active",
            "platform_hint": shop.get("platform") or "news_only", "official_url": official,
            "crawl_endpoints": shop.get("endpoints") or [],
            "social_handles": [f"@{links['instagram']}"] if links["instagram"] else [],
            "alias_keywords": [name, f"Sepatu {name}"], "rss_locale": "id",
            "origin": "owner_suggested", "strict": True, "owner_added": owner_added,
        }

    # ------------------------------------------------------------------ output
    def save(self, ranks: dict[str, int] | None = None, generated_at: str | None = None) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump({"note": "Brands suggested in the app. status: checking | added | tracked | needs_info | not_added",
                       "requests": dict(sorted(self.requests.items()))}, fh, ensure_ascii=False, indent=1)
            fh.write("\n")
        ranks = ranks or {}
        public = []
        for r in sorted(self.requests.values(), key=lambda r: r.get("submitted", ""), reverse=True):
            st = r.get("status") or "checking"
            bid = r.get("brand_id")
            public.append({
                "id": r["id"], "name": r["name"], "status": st, "label": STATUS_LABEL.get(st, st),
                "reason": r.get("reason") or "", "brand_id": bid, "submitted": r.get("submitted"),
                "checked": r.get("checked"), "trust": bool(r.get("trust")),
                "rank": ranks.get(bid) if bid else None,
                "news": (r.get("evidence") or {}).get("news", 0),
                "shop": (r.get("evidence") or {}).get("shop"),
            })
        with open(self.public_path, "w", encoding="utf-8") as fh:
            json.dump({"schema_version": 1, "generated_at": generated_at, "requests": public}, fh,
                      ensure_ascii=False, indent=1)
            fh.write("\n")
