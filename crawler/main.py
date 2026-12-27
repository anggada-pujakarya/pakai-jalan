#!/usr/bin/env python3
"""Pakai Jalan crawler — discovers releases & rumors from verified Indonesian footwear brands.

Usage:
    python crawler/main.py                    # full crawl, writes data/*.json
    python crawler/main.py --max-minutes 10   # tighter time budget
    python crawler/main.py --sync-assets      # also copy feeds into the Android app assets
"""
from __future__ import annotations

import argparse
from collections import Counter
import logging
import os
import datetime as dt
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from common import (  # noqa: E402
    CACHE_DIR, DATA_DIR, Deadline, Health, HttpClient, clean_ws, contains_term, days_ago, load_json, norm,
    now_utc_iso, save_json, sentences, slugify, today_jakarta,
)
from models import Candidate, Source  # noqa: E402
from pipeline import builder  # noqa: E402
from pipeline.deduplicator import COLOR_WORDS, cluster_candidates, normalize_model, token_set_ratio  # noqa: E402
from pipeline.scorer import best_reference_date, composite, mention_velocity, searchability, share_of_voice  # noqa: E402
from pipeline.verifier import Verifier  # noqa: E402
from registry import Brand, BrandMatcher, Registry  # noqa: E402
from sources.article_extractor import ArticleExtractor  # noqa: E402
from sources.brand_crawler import BrandCrawler  # noqa: E402
from sources.google_news_rss import (  # noqa: E402
    DISCOVERY_QUERIES, EN_TOPIC_TERMS, GLOBAL_ARTISAN_IDS, GoogleNewsClient, GoogleNewsDecoder, RssItem,
    build_brand_batches,
)
from textmine import GENERIC_DESCRIPTORS, ID_STOPWORDS  # noqa: E402
import assets  # noqa: E402
from catalog import CatalogMemory, rp  # noqa: E402
from brand_requests import BrandRequests  # noqa: E402
from discovered import DiscoveredBrands  # noqa: E402
from ranking import BrandActivity, load_ranking  # noqa: E402
from newsintel import (  # noqa: E402
    EventSighting, SourceTiers, brand_news_type, classify_article, domain, event_dates, event_type, featured_products,
    festival_of, is_bundle_title, is_junk_model, locations, model_is_person, partners, people_news, promo_details,
    sports_event, sports_news,
)
from pipeline import events as event_builder  # noqa: E402
from vision import ShoeVision  # noqa: E402
from sources.searchability import SuggestClient, headline_density  # noqa: E402
from textmine import TextMiner  # noqa: E402

log = logging.getLogger("pakai-jalan")
CRAWLER_VERSION = "1.1.0"
WATCH_SITE_QUERIES = 14     # curated media sites searched per crawl
SPOTTED_QUERIES = 10        # models you spotted, searched for confirmation
SPOTTED_DAYS = 60
MAX_ARTICLE_AGE_DAYS = 60
LOGO_CACHE = os.path.join(CACHE_DIR, "logos.json")
LOGO_MAX_AGE_DAYS = 14
SIZE_GUIDE_CACHE = os.path.join(CACHE_DIR, "size_guides.json")
SIZE_GUIDE_MAX_AGE_DAYS = 14
SIZE_GUIDE_BRANDS_PER_RUN = 25
ENRICH_QUERIES = 10
DAILY_CRAWL_LIMIT = 12
PROMO_DAYS = 14  # a sale/discount seen within this many days tags the card [PROMO]  # automatic crawls per Jakarta calendar day (manual runs always allowed)
DECODE_BUDGET = 220
EXTRACT_BUDGET = 200


def relevant_text(body: str, keys: list[str]) -> str:
    """Sentences around brand/model mentions, so a listicle's other shoes don't leak in."""
    if len(body) <= 1800:
        return body
    sents = sentences(body)
    idx = [i for i, s in enumerate(sents) if any(k and contains_term(s, k) for k in keys)]
    take: set[int] = set()
    for i in idx:
        take.update({i - 1, i, i + 1, i + 2})
    picked = " ".join(sents[i] for i in sorted(take) if 0 <= i < len(sents))
    return picked or body[:1500]


def is_product_page(url: str | None) -> bool:
    """An official product URL (not just the brand's homepage, which news cards also carry)."""
    if not url:
        return False
    path = urlparse(url).path.strip("/")
    return bool(path) and path.lower() not in ("id", "en", "shop", "store", "collections/all", "products")


# CJK, Hangul, Thai, Arabic, Cyrillic, Hebrew, Devanagari letters
FOREIGN_SCRIPT_RX = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\u0e00-\u0e7f\u0600-\u06ff\u0400-\u04ff\u0590-\u05ff\u0900-\u097f]")


class Crawler:
    def __init__(self, args: argparse.Namespace):
        self.args = args
        self.deadline = Deadline(args.max_minutes)
        self.health = Health()
        self.registry = Registry()
        # brands that joined by themselves (an article stated they are Indonesian) + the monthly Top 100 re-rank
        self.discovered = DiscoveredBrands()
        self.registry.add(self.discovered.raws())
        self.ranking = load_ranking()
        self.registry.apply_ranking(self.ranking.get("ranks") or {})
        self.matcher = BrandMatcher(self.registry)
        self.miner = TextMiner(self.registry.keywords)
        self.verifier = Verifier(self.registry, self.matcher, self.miner)
        self.http = HttpClient(self.health, self.deadline)
        self.pending: list[dict] = []
        self.rejections: dict[str, int] = {}
        self.seen_urls: set[str] = set()
        self.pool: dict[str, list[dict]] = {}
        self.logos: dict[str, str] = {}
        n = assets.apply_brand_overrides(self.registry)
        if n:
            log.info("brand websites/sources from suggestions: %d", n)
        self.overrides = assets.load_overrides()
        self.tiers = SourceTiers(overrides=self.overrides)
        self.catalog = CatalogMemory()
        self.events: list[EventSighting] = []
        self.vision: ShoeVision | None = None

    # ------------------------------------------------------------------ brands
    def selected_brands(self) -> list[Brand]:
        brands = self.registry.all_brands()
        if self.args.brands:
            wanted = {b.strip() for b in self.args.brands.split(",")}
            brands = [b for b in brands if b.id in wanted]
        return brands

    def crawl_brand_sites(self, brands: list[Brand]) -> list[Candidate]:
        crawler = BrandCrawler(self.http, self.miner, self.health, self.deadline, catalog=self.catalog)
        out: list[Candidate] = []
        targets = [b for b in brands if b.crawl_endpoints or (b.official_url and b.platform_hint != "news_only")]
        logo_cache = load_json(LOGO_CACHE, {}) or {}
        prev_index = load_json(os.path.join(DATA_DIR, "brands_index.json"), {}) or {}
        prev_logos = {b.get("id"): b.get("logo_url") for b in prev_index.get("brands", []) if b.get("logo_url")}

        def job(b: Brand) -> list[Candidate]:
            cands = crawler.crawl(b) if b in targets else []
            # every brand with its own website gets a logo (Top 100 and the other verified brands)
            if b.is_top_100 or b.official_url:
                hit = logo_cache.get(b.id) or {}
                age = days_ago(hit.get("ts"))
                if hit.get("url") and age is not None and age <= LOGO_MAX_AGE_DAYS:
                    logo = hit["url"]
                else:
                    try:
                        logo = crawler.fetch_logo(b)
                    except Exception as exc:
                        self.health.error("brand_logo", f"{type(exc).__name__} {b.id}")
                        logo = None
                    logo = logo or prev_logos.get(b.id)
                    if logo:
                        logo_cache[b.id] = {"url": logo, "ts": today_jakarta().isoformat()}
                if logo:
                    self.logos[b.id] = logo
            return cands

        jobs = [b for b in brands if b in targets or b.is_top_100 or b.official_url]
        with ThreadPoolExecutor(max_workers=6) as pool:
            futs = {pool.submit(job, b): b for b in jobs}
            for fut in as_completed(futs):
                b = futs[fut]
                try:
                    cands = fut.result()
                except Exception as exc:
                    self.health.error("brand_crawler", f"{type(exc).__name__} {b.id}")
                    continue
                for c in cands:
                    verdict = self.verifier.check_brand_site(b, c.headline)
                    if verdict.route in ("top100", "extra"):
                        out.append(c)
                    else:
                        self._reject(verdict.reason)
        self.pool = crawler.pool
        save_json(LOGO_CACHE, logo_cache)
        self.host_crawled_logos()
        self.health.inc("brand_logo.found", len(self.logos))
        log.info("brand sites: %d candidates from %d brands, %d logos", len(out), len(targets), len(self.logos))
        return out

    # ------------------------------------------------------------------ news
    def fetch_rss(self, brands: list[Brand]) -> list[RssItem]:
        gn = GoogleNewsClient(self.http, self.health)
        items: list[RssItem] = []
        top = [b for b in brands if b.is_top_100]
        top.sort(key=lambda b: (b.status != "active", b.rank or 999))
        extra = [b for b in brands if not b.is_top_100]
        queries: list[tuple[str, str, str, list[str]]] = []
        for q, ids in build_brand_batches(top):
            queries.append((q, "top100", "id", ids))
        for q, ids in build_brand_batches(extra):
            queries.append((q, "extra", "id", ids))
        artisans = [b for b in brands if b.id in GLOBAL_ARTISAN_IDS]
        if artisans:
            terms = " OR ".join(f'"{b.alias_keywords[0] if b.alias_keywords else b.short_name}"' for b in artisans)
            queries.append((f"({terms}) {EN_TOPIC_TERMS} when:30d", "artisan_en", "en", [b.id for b in artisans]))
        if not self.args.brands:
            for q, tag in DISCOVERY_QUERIES:
                queries.append((q, tag, "id", []))
            # curated media: sneaker / lifestyle outlets that cover local launches properly
            for site in self.tiers.watch_sites[:WATCH_SITE_QUERIES]:
                queries.append((f"site:{site} (sepatu OR sneakers OR footwear) lokal when:30d", "curated", "id", []))
        # shoes you spotted (shared from the app): look for news / store confirmation
        for sp in self.spotted()[:SPOTTED_QUERIES]:
            b = self.registry.get(sp.get("brand_id"))
            if b is not None and sp.get("model"):
                queries.append((f'"{b.display_prefix}" "{sp["model"]}" when:60d', "spotted", "id", [b.id]))
        self.health.inc("google_news_rss.queries", len(queries))
        for q, tag, loc, ids in queries:
            if self.deadline.expired(reserve=600):
                self.health.inc("google_news_rss.skipped_deadline")
                break
            items.extend(gn.search(q, tag, loc, ids))
        # de-duplicate by link, keep recent
        seen: set[str] = set()
        out = []
        for it in items:
            if not it.gn_url or it.gn_url in seen:
                self.health.inc("google_news_rss.dropped_duplicate")
                continue
            seen.add(it.gn_url)
            age = days_ago(it.published)
            if age is not None and age > MAX_ARTICLE_AGE_DAYS:
                self.health.inc("google_news_rss.dropped_old")
                continue
            if age is None:
                self.health.inc("google_news_rss.undated")
            out.append(it)
        log.info("rss: %d queries, %d unique recent items", len(queries), len(out))
        return out

    def prioritise(self, items: list[RssItem]) -> list[RssItem]:
        ranked: list[tuple[int, str, RssItem]] = []
        for it in items:
            title = it.clean_title
            prim = self.matcher.primary(title, it.description)
            if prim is not None and prim.kind == "blocked":
                self._reject(f"blocklisted primary brand: {prim.brand_id}")
                continue
            if prim is not None:
                prio = 0
            elif it.query_tag.startswith("discovery"):
                prio = 1
            else:
                prio = 2
            ranked.append((prio, it.published or "", it))
        ranked.sort(key=lambda t: t[1], reverse=True)  # newest first...
        ranked.sort(key=lambda t: t[0])  # ...inside each priority bucket (stable sort)
        return [t[2] for t in ranked]

    def news_candidates(self, items: list[RssItem]) -> list[Candidate]:
        decoder = GoogleNewsDecoder(self.http, self.health)
        extractor = ArticleExtractor(self.http, self.miner, self.health)
        ordered = self.prioritise(items)
        decoded = decoder.decode_many([i.gn_url for i in ordered], budget=DECODE_BUDGET, deadline=self.deadline)
        decoded = decoder.verified(decoded, {i.gn_url: i.publisher_url for i in ordered})
        decoder.save()
        work = [(it, decoded.get(it.gn_url)) for it in ordered[:EXTRACT_BUDGET]]
        results: list[tuple[RssItem, str | None, object]] = []

        def job(pair):
            it, url = pair
            art = None
            if url and not self.deadline.expired(reserve=150):
                keys = [it.clean_title.split(" ")[0]] + it.clean_title.split()[:6]
                art = extractor.extract(url, keys)
            return it, url, art

        with ThreadPoolExecutor(max_workers=6) as pool:
            for fut in as_completed([pool.submit(job, w) for w in work]):
                try:
                    results.append(fut.result())
                except Exception as exc:
                    self.health.error("article_extractor", type(exc).__name__)
        extractor.save()
        cands: list[Candidate] = []
        for it, url, art in results:
            if url:
                self.seen_urls.add(url)
            c = self.article_to_candidate(it, url, art)
            if c is not None:
                cands.append(c)
        cands += self.enrich_coverage(cands, decoder, extractor, {i.gn_url for i in ordered})
        decoder.save()
        extractor.save()
        log.info("news: %d decoded, %d candidates", len(decoded), len(cands))
        return cands

    # ------------------------------------------------------------------ photo enrichment
    def enrich_coverage(self, cands: list[Candidate], decoder, extractor, seen_gn: set[str]) -> list[Candidate]:
        """News cards without photos: search Google News for the exact model name and add other
        publishers' articles about it (more coverage, and usually an og:image)."""
        gn = GoogleNewsClient(self.http, self.health)
        extra: list[Candidate] = []
        done: set[str] = set()
        lacking = [c for c in cands if len(c.images) < 2 and c.model_from in ("headline_model", "product")]
        for c in lacking[:ENRICH_QUERIES]:
            key = norm(c.model_name)
            if key in done or self.deadline.expired(reserve=300):
                continue
            done.add(key)
            toks = distinctive_tokens(c.model_name, c.brand_name)
            if not toks:
                continue
            hits = [it for it in gn.search(f'"{c.model_name}" when:60d', "enrich", "id", [c.brand_id])
                    if it.gn_url not in seen_gn and all(t in norm(it.clean_title) for t in toks)][:3]
            if not hits:
                continue
            for it in hits:
                seen_gn.add(it.gn_url)
            urls = decoder.verified(decoder.decode_many([h.gn_url for h in hits], budget=3, deadline=self.deadline),
                                    {h.gn_url: h.publisher_url for h in hits})
            for it in hits:
                url = urls.get(it.gn_url)
                if not url or url in self.seen_urls:
                    continue
                self.seen_urls.add(url)
                art = extractor.extract(url, [c.brand_name] + toks)
                nc = self.article_to_candidate(it, url, art)
                if nc is not None:
                    extra.append(nc)
                    self.health.inc("enrich.articles")
        self.health.inc("enrich.queries", len(done))
        return extra

    ARCHIVE_DAYS = 90
    ARCHIVE_MAX = 1500

    def update_archive(self, items: list[dict], events: list[dict], deals: list[dict], today: str) -> None:
        """data/archive.json: every card and event/deal seen in the last 90 days, so older ones stay searchable
        in the app after they leave Radar. Each entry keeps its last-seen date."""
        path = os.path.join(DATA_DIR, "archive.json")
        prev = load_json(path, {}) or {}
        cutoff = (dt.date.fromisoformat(today) - dt.timedelta(days=self.ARCHIVE_DAYS)).isoformat()

        def merge(old: list[dict], new: list[dict]) -> list[dict]:
            by_id = {e.get("id"): e for e in old if e.get("id") and (e.get("last_seen") or "") >= cutoff}
            for e in new:
                if not e.get("id"):
                    continue
                c = dict(e)
                if isinstance(c.get("summary"), str):
                    c["summary"] = c["summary"][:400]
                c["first_seen"] = (by_id.get(e["id"]) or {}).get("first_seen") or today
                c["last_seen"] = today
                by_id[e["id"]] = c
            out = sorted(by_id.values(), key=lambda e: (e.get("last_seen") or "", e.get("sort_date") or ""), reverse=True)
            return out[: self.ARCHIVE_MAX]

        # the footwear gate applies to old entries too
        old_items = self.sane_sources(
            [e for e in prev.get("items", [])
             if not self.miner.is_non_footwear_product(e.get("headline") or "", e.get("model_name") or "")],
            max_age=self.ARCHIVE_DAYS)
        doc = {"schema_version": "1.0.0", "updated": today, "days": self.ARCHIVE_DAYS,
               "items": merge(old_items, items), "events": merge(prev.get("events", []), events),
               "deals": merge(prev.get("deals", []), deals)}
        save_json(path, doc)

    LETTER_SIZES_RX = re.compile(r"^\s*((xx?s|s|m|l|xx?l|\d?xl|all ?size|one ?size|free ?size)\s*[,/-]?\s*)+$", re.I)

    def strict_headline(self, verdict, title: str, body: str) -> bool:
        """New brands (found by the crawler or suggested in the app) need the headline itself to name them,
        with shoe words around the name (in the headline or the article's first lines), no person or
        sports story. Established brands keep the normal checks."""
        b = verdict.brand
        if b is not None and not b.strict:
            return True
        names = [a for a, _ in b.patterns] if b is not None else [verdict.unknown_name or ""]
        lead = f"{title}. {(body or '')[:600]}"
        for name in filter(None, names):
            m = re.search(r"(?<![\w&])" + re.escape(name) + r"(?![\w&])", title, re.I)
            if not m:
                continue
            if self.matcher.strict_ok(title, m.start(), m.end()):
                return True
            bm = re.search(r"(?<![\w&])" + re.escape(name) + r"(?![\w&])", lead[len(title) + 2:], re.I)
            if bm and self.matcher.strict_ok(lead, bm.start() + len(title) + 2, bm.end() + len(title) + 2):
                return True
        return False

    def bad_source(self, s: dict) -> bool:
        title = s.get("title") or ""
        if s.get("kind") == "news" and sports_news(title) and not sports_event(title, ""):
            return True
        if s.get("kind") == "news" and people_news(title):  # ambassador / public-figure story: Events, not a card
            return True
        return bool(FOREIGN_SCRIPT_RX.search(f"{s.get('publisher') or ''} {title}")) or \
            self.tiers.tier(s.get("url") or s.get("publisher") or "") == "blocked"

    def sane_sources(self, items: list[dict], max_age: int = MAX_ARTICLE_AGE_DAYS) -> list[dict]:
        """Drops foreign/blocked sources, and news cards whose articles never actually name the brand
        (e.g. 'Del Piero' read as the brand Piero). Applies to carried-over and archived cards too."""
        kept = []
        for it in items:
            srcs = it.get("sources") or []
            good = [s for s in srcs if not self.bad_source(s)]
            if srcs and not good:
                self._reject("foreign/blocked source")
                continue
            news = [s for s in good if s.get("kind") == "news"]
            news_only = bool(news) and len(news) == len(good) and not is_product_page(it.get("official_url"))
            if news_only and min(days_ago(s.get("published_at")) or 0 for s in news) > max_age:
                self._reject("old article")
                continue
            if news_only:
                bid = it.get("brand_id")
                b = self.registry.get(bid)
                if b is not None and b.strict:  # new brands: the headline itself names them (checked at intake)
                    names = [a for a, _ in b.patterns]
                    named = any(re.search(r"(?<![\w&])" + re.escape(n) + r"(?![\w&])", s.get("title") or "", re.I)
                                for s in news for n in names)
                else:
                    named = any(m.brand_id == bid for s in news
                                for m in self.matcher.mentions(s.get("title") or "", context_text=f"{s.get('title')} sepatu"))
                if not named:
                    self._reject("brand not named in source")
                    continue
            if len(good) != len(srcs):
                it = {**it, "sources": good}
            kept.append(it)
        return kept

    def footwear_only(self, items: list[dict]) -> list[dict]:
        """Last gate: only shoes, sandals & boots reach the app (no shirts, caps, bags... even from shoe brands)."""
        kept = []
        for it in items:
            head = it.get("headline") or ""
            sizes = it.get("sizes_available") or ""
            if it.get("tag") != "PROMO" or not it.get("promo_kind") == "BUNDLE":
                if self.miner.is_non_footwear_product(head, it.get("model_name") or ""):
                    self._reject("not footwear (title)")
                    continue
                if sizes and self.LETTER_SIZES_RX.match(sizes):
                    self._reject("not footwear (S/M/L sizes)")
                    continue
            kept.append(it)
        return kept

    def host_crawled_logos(self) -> None:
        """Copy crawled logos into data/logos as square white PNGs (manual logos are never touched)."""
        manifest = assets.load_logo_manifest()
        manual = assets.manual_logo_ids()
        changed = False
        for bid, url in sorted(self.logos.items()):
            if bid in manual or self.deadline.expired(reserve=420):
                continue
            entry = manifest.get(bid) or {}
            if entry.get("source") == url and os.path.exists(os.path.join(assets.LOGO_DIR, f"{bid}.png")):
                continue
            resp = self.http.request("GET", url, "brand_logo_host", check_robots=False)
            png = assets.to_square_png(resp.content, assets.CRAWLED_LOGO_SIZE, trim=True, margin=0.12) if resp else None
            if png:
                assets.save_logo(bid, png, url, manual=False, manifest=manifest)
                changed = True
                self.health.inc("brand_logo.hosted")
        if changed:
            assets.save_manifest(assets.LOGO_MANIFEST, manifest)

    def backfill_from_stores(self, cands: list[Candidate]) -> None:
        """Give news cards the official product photos when the store sells that model."""
        for c in cands:
            if c.from_brand_site or len(c.images) >= 2:
                continue
            products = self.pool.get(c.brand_id) or []
            if not products:
                continue
            hay = norm(f"{c.headline} {c.summary}")
            mkey = normalize_model(c.model_name, set(norm(c.brand_name).split()))
            best = None
            for p in products:
                pkey = normalize_model(p["title"], set(norm(c.brand_name).split()))
                ptoks = [t for t in pkey.split() if len(t) >= 3 and t not in COLOR_WORDS and t not in GENERIC_DESCRIPTORS]
                if not ptoks:
                    continue
                score = token_set_ratio(mkey, pkey) if mkey else 0
                named = all(t in hay for t in ptoks)
                if score >= 85 or named:
                    best = p
                    break
            if best:
                imgs = list(c.images) + [u for u in best["images"] if u not in c.images]
                c.images = self.miner.pick_images(imgs)
                if best.get("url") and not any(s.url == best["url"] for s in c.sources):
                    c.sources.append(Source(title=best["title"][:160], publisher=c.brand_name, url=best["url"],
                                            published_at=None, kind="official"))
                    c.official_url = best["url"]
                self.health.inc("enrich.store_photos")

    @staticmethod
    def _titles_match(rss_title: str, page_title: str) -> bool:
        a = set(re.findall(r"[a-z0-9]{3,}", norm(rss_title)))
        b = set(re.findall(r"[a-z0-9]{3,}", norm(page_title)))
        if not a or not b:
            return True
        return len(a & b) / max(1, min(len(a), len(b))) >= 0.35

    def article_to_candidate(self, it: RssItem, url: str | None, art) -> Candidate | None:
        title = it.clean_title
        if art is not None and getattr(art, "ok", False) and not self._titles_match(title, getattr(art, "title", "")):
            self.health.inc("article_extractor.title_mismatch")
            art = None  # page doesn't match the headline: trust only the RSS fields
        body = (getattr(art, "body", "") or "") if art is not None and getattr(art, "ok", False) else ""
        desc = (getattr(art, "description", "") or "") if art is not None else ""
        if not body:
            body = f"{it.description} {desc}".strip()
        published = (getattr(art, "published", None) if art is not None else None) or it.published
        # Indonesian / English news only: a Chinese, Thai, Arabic... outlet or headline is not about local shoes
        if FOREIGN_SCRIPT_RX.search(f"{it.publisher or ''} {title}"):
            self._reject("foreign-language source")
            return None
        if self.tiers.tier(url or it.publisher_url or it.publisher) == "blocked":
            self._reject("blocked source")
            return None
        # football/sports stories: only kept when a local brand organizes or sponsors the event (Events)
        if sports_news(title) and not sports_event(title, body):
            self._reject("sports news")
            return None
        # the article's own date beats the feed date (old stories get re-surfaced by search)
        if (days_ago(published) or 0) > MAX_ARTICLE_AGE_DAYS:
            self._reject("old article")
            return None
        fest = festival_of(title)
        if fest:
            images = list(getattr(art, "images", []) or []) if art is not None else []
            self.note_festival(fest, it, url or it.gn_url, title, body, published, images)
        verdict = self.verifier.check_article(title, body)
        if verdict.route == "reject":
            self._reject(verdict.reason)
            return None
        if verdict.route == "pending":
            self.pending.append({
                "name": verdict.unknown_name,
                "reason": verdict.reason,
                "evidence": verdict.evidence,
                "title": title,
                "publisher": it.publisher,
                "url": url or it.gn_url,
                "published_at": published,
                "spotted_at": today_jakarta().isoformat(),
            })
            return None
        if not self.strict_headline(verdict, title, body):
            self._reject("new brand not named next to shoes in the headline")
            return None
        if verdict.brand is not None:
            b = verdict.brand
            brand_id, brand_name, city, rank = b.id, b.short_name, b.city, b.rank
            is_top, origin, prefix = b.is_top_100, b.verified_origin, b.display_prefix
            aliases, default_cat = b.alias_keywords, b.category
            names = [b.name, b.short_name]
        else:  # article_verified_local
            name = verdict.unknown_name or "Unknown"
            brand_id, brand_name, rank, is_top = slugify(name), name, None, False
            origin, prefix, aliases, default_cat = "article_verified_local", name, [name], "Sneakers & Running"
            names = [name]
            city = next((c.title() for c in self.miner.cities if contains_term(verdict.evidence, c)), "Indonesia")
            # joins automatically: searched like any other brand from the next crawl on
            if not self.miner.is_listicle(title):
                known = {b.short_name.lower() for b in self.registry.all_brands()} | {
                    b.name.lower() for b in self.registry.all_brands()}
                bid = self.discovered.record(
                    name, known_ids=set(self.registry._by_id), known_names=known, city=city, category=default_cat,
                    evidence=verdict.evidence or "", url=url or it.gn_url, published=published,
                    today=today_jakarta().isoformat())
                if bid:
                    brand_id = bid
        if self.miner.is_listicle(title):
            self._reject("listicle / roundup")
            return None
        src_url = url or it.gn_url
        tier = self.tiers.tier(url or it.publisher_url or it.publisher)
        if tier == "blocked":
            self._reject("blocked source")
            return None
        lead = f"{title}. {body[:1500]}"
        iso, display = self.miner.extract_release_date(lead)
        status = self.miner.classify_status(title, body, iso)
        catalog_names = self.catalog.names(brand_id) if verdict.brand is not None else []
        model = self.miner.extract_model_name(title, prefix, names, body=body,
                                              known_models=list(aliases) + catalog_names[:200])
        if model and is_junk_model(model, prefix, tuple(names)):
            self.health.inc("news.junk_model")
            model = None
        # people, not shoes: "Ahok Jadi Brand Ambassador League" made a "League Ahok" release card.
        # Ambassador / endorser / public-figure stories go to Events (Brand news) instead.
        if model and (people_news(title) or model_is_person(model, prefix, tuple(names), title, body)):
            self.health.inc("news.person_model")
            model = None
        images = list(getattr(art, "images", []) or []) if art is not None else []
        kind = classify_article(title, body, has_model=bool(model))
        news_type = None
        if verdict.brand is not None and (verdict.brand_news or (kind == "product" and not model)):
            # brand-level news with no specific shoe (race it sponsors, new store, collab, anniversary...) → Events
            news_type = brand_news_type(title, body)
            if news_type:
                kind = "event"
            elif verdict.brand_news:
                self._reject("no footwear context")
                return None
        if kind in ("event", "deal") and verdict.brand is None:
            self._reject(f"{kind} by an unverified brand")
            return None
        if kind in ("event", "deal"):
            self.record_event(kind, it, src_url, tier, published, title, body, brand_id, brand_name, is_top,
                              prefix, names, images, etype=news_type)
            # a launch event that names a real shoe also makes (or supports) that shoe's card
            if not (model and kind == "event" and status == "CONFIRMED_RELEASE"):
                return None
        if not model:
            self._reject("no shoe model named")
            return None
        model_from = "headline_model"
        keys = [prefix] + aliases[:3] + model.split()[1:3]
        rel = relevant_text(body, keys)
        summary = clean_ws(desc or body[:240])[:240]
        source = Source(
            title=title[:180],
            publisher=it.publisher or (getattr(art, "site_name", "") if art is not None else "") or "",
            url=src_url,
            published_at=published,
            kind="news",
            tier=tier,
        )
        recent = (days_ago(published) or 0) <= PROMO_DAYS
        p_kind, p_note = promo_details(f"{title}. {rel[:600]}") if recent else (None, None)
        return Candidate(
            brand_id=brand_id, brand_name=brand_name, brand_city=city, rank=rank, is_top_100=is_top,
            verified_origin=origin, model_name=model, model_from=model_from,
            category=self.miner.infer_category(f"{title} {rel[:1500]}", default_cat), status=status,
            published=published,
            release_date=iso if iso else (published if status == "CONFIRMED_RELEASE" else None),
            release_display=display, rumor_date=published if status == "RUMOR" else None,
            summary=summary, images=self.miner.pick_images(images), materials=self.miner.extract_materials(rel),
            sizes=self.miner.extract_sizes(rel), price_idr=self.miner.extract_price_idr(rel),
            official_url=(verdict.brand.official_url if verdict.brand else None), sources=[source],
            from_brand_site=False, headline=title,
            promo=bool(p_kind) and promo_details(title)[0] is not None,
            release_from_text=bool(iso),
            promo_note=p_note if promo_details(title)[0] else None,
            promo_kind=p_kind if promo_details(title)[0] else None,
        )

    # ------------------------------------------------------------------ shared from the app
    def spotted(self) -> list[dict]:
        return assets.spotted_entries(self.overrides, SPOTTED_DAYS)

    def spotted_candidates(self) -> list[Candidate]:
        """Posts you shared to Pakai Jalan become cards (or events) — confirmed later by store or news."""
        out: list[Candidate] = []
        for sp in self.spotted():
            b = self.registry.get(sp["brand_id"])
            if b is None:
                continue
            kind = sp.get("type", "RELEASE")
            photo = sp.get("photo")
            if photo and photo.startswith("drive:"):
                photo = f"https://drive.google.com/thumbnail?id={photo.split(':', 1)[1]}&sz=w1600"
            images = [photo] if photo else []
            model = sp.get("model") or ""
            if kind == "EVENT":
                self.record_event("event", None, sp["url"], "trusted", sp.get("added"), model, sp.get("note") or "",
                                  b.id, b.short_name, b.is_top_100, b.display_prefix, [b.name, b.short_name], images,
                                  spotted=True)
                continue
            name = model if model.lower().startswith(b.display_prefix.lower()) else f"{b.display_prefix} {model}"
            src = Source(title=f"Spotted by you: {model}"[:180], publisher=domain(sp["url"]), url=sp["url"],
                         published_at=sp.get("added"), kind="spotted", tier="trusted")
            out.append(Candidate(
                brand_id=b.id, brand_name=b.short_name, brand_city=b.city, rank=b.rank, is_top_100=b.is_top_100,
                verified_origin=b.verified_origin, model_name=name, model_from="headline_model",
                category=self.miner.infer_category(f"{model} {sp.get('note') or ''}", b.category),
                status="RUMOR" if kind == "RUMOR" else "CONFIRMED_RELEASE", published=sp.get("added"),
                release_date=sp.get("added") if kind == "RELEASE" else None,
                rumor_date=sp.get("added") if kind == "RUMOR" else None, summary=sp.get("note") or "",
                images=images, official_url=b.official_url, sources=[src], headline=name,
                promo=kind == "PROMO", promo_note=(sp.get("note") or "Spotted promo") if kind == "PROMO" else None,
                promo_kind="DISCOUNT" if kind == "PROMO" else None,
            ))
        return out

    def record_event(self, kind: str, it, url: str, tier: str, published: str | None, title: str, body: str,
                     brand_id: str, brand_name: str, is_top: bool, prefix: str, names: list[str],
                     images: list[str], spotted: bool = False, etype: tuple[str, str] | None = None) -> None:
        text = f"{title}. {body[:4000]}"
        if etype is None and kind == "event" and sports_event(title, body):
            etype = ("SPORTS", "Race / league")
        et = etype or event_type(title) or event_type(text) or (("SALE", "Sale") if kind == "deal" else ("NEWS", "Brand event"))
        if kind == "deal":
            et = ("SALE", "Sale")
        year = int((published or today_jakarta().isoformat())[:4])
        label, start, end = event_dates(text, year)
        bw = set(re.findall(r"[a-z0-9]+", norm(" ".join(names))))
        catalog_names = self.catalog.names(brand_id)
        prices = []
        for m in re.finditer(r"rp\.?\s*[\d.]{5,}", text, re.I):
            before = text[max(0, m.start() - 30):m.start()].lower()
            if re.search(r"cash\s*back|potongan|diskon|voucher|hemat|belanja|minimal|min\.|hadiah|senilai", before):
                continue  # deal terms, not a shoe price
            p = self.miner.extract_price_idr(m.group(0))
            if p and p not in prices:
                prices.append(p)
        self.events.append(EventSighting(
            kind=kind, brand_id=brand_id, brand_name=brand_name, is_top_100=is_top, title=title,
            url=url, publisher=(it.publisher if it is not None else domain(url)) or domain(url),
            published=published, tier=tier, type_code=et[0], type_label=et[1], date_label=label, start=start, end=end,
            places=locations(text), featured=featured_products(text, prefix, catalog_names, bw),
            partners=partners(text, bw), deal=promo_details(text)[1],
            prices=prices[:3] if kind == "event" else [],
            images=self.miner.pick_images(images), spotted=spotted,
        ))
        self.health.inc(f"news.{kind}s")

    def note_festival(self, fest: tuple[str, str], it, url: str, title: str, body: str, published: str | None,
                      images: list[str]) -> None:
        """JSD, USS, Brightspot...: one event card per edition listing every local footwear brand that takes part,
        with its dates and city (merged across articles and crawls)."""
        tier = self.tiers.tier(url or it.publisher_url or it.publisher)
        if tier == "blocked":
            return
        text = f"{title}. {body[:12000]}"
        seen: list[str] = []
        top = False
        for mt in self.matcher.mentions(text, context_text=text + " sepatu"):
            if mt.kind == "blocked":
                continue
            b = self.registry.get(mt.brand_id)
            if b is not None and b.short_name not in seen:
                seen.append(b.short_name)
                top = top or b.is_top_100
        if not seen:
            self._reject("festival without local footwear brands")
            return
        year = int((published or today_jakarta().isoformat())[:4])
        label, start, end = event_dates(text, year)
        edition = (start or published or today_jakarta().isoformat())[:4]
        code, name = fest
        self.events.append(EventSighting(
            kind="event", brand_id=f"festival-{code}-{edition}", brand_name=f"{name} {edition}", is_top_100=top,
            title=title, url=url, publisher=(it.publisher if it is not None else domain(url)) or domain(url),
            published=published, tier=tier, type_code="FESTIVAL", type_label="Festival", date_label=label,
            start=start, end=end, places=locations(text), brands=seen, images=self.miner.pick_images(images),
        ))
        self.health.inc("news.festivals")

    def _reject(self, reason: str) -> None:
        key = re.sub(r":.*$", "", reason)
        self.rejections[key] = self.rejections.get(key, 0) + 1

    # ------------------------------------------------------------------ scoring & output
    def score(self, cands: list[Candidate], previous: list[dict]) -> list[dict]:
        brand_words = {}
        for b in self.registry.all_brands():
            words = set()
            for a in (b.short_name, b.display_prefix, b.name):  # not aliases: they hold model names
                words.update(re.findall(r"[a-z0-9]+", norm(a)))
            words -= {"x"}
            brand_words[b.id] = words
        for c in cands:
            if c.brand_id not in brand_words:
                brand_words[c.brand_id] = set(re.findall(r"[a-z0-9]+", norm(c.brand_name)))
        clusters = cluster_candidates(cands, brand_words)
        self.health.inc("pipeline.clusters", len(clusters))
        suggest = None if self.args.skip_suggest else SuggestClient(self.http, self.health, max_calls=280)
        prev_by_id = {p.get("id"): p for p in previous if p.get("id")}
        pub_counts = []
        for cl in clusters:
            pub_counts.append(len({norm(s.publisher) or s.url for s in cl.news_sources}))
        max_pubs = max(pub_counts) if pub_counts else 0
        # Suggest budget goes to the most-covered clusters first
        order = sorted(range(len(clusters)), key=lambda i: (-pub_counts[i], not clusters[i].has_brand_site))
        brand_score_cache: dict[str, float] = {}
        taken: set[str] = set()
        items: list[dict] = []
        now_iso = now_utc_iso()
        today = today_jakarta().isoformat()
        for idx in order:
            cl = clusters[idx]
            merged = cl.merged(self.miner)
            first = cl.members[0]
            brand = self.registry.get(cl.brand_id)
            prefix = brand.display_prefix if brand else first.brand_name
            news = cl.news_sources
            uniq_pubs = pub_counts[idx]
            m7, m30 = mention_velocity([s.published_at for s in news])
            sov = share_of_voice(uniq_pubs, max_pubs, cl.has_brand_site, m7, m30)
            s_score = 0.0
            if suggest is not None and not self.deadline.expired(reserve=60):
                if prefix not in brand_score_cache:
                    brand_score_cache[prefix] = suggest.brand_score(prefix)
                s_score = max(brand_score_cache[prefix], suggest.model_score(prefix, merged["model_name"]))
            density = headline_density(merged["model_name"], prefix, [c.headline for c in cl.members if not c.from_brand_site])
            search = searchability(s_score, density)
            year = builder.item_year(merged["release_date"], merged["release_display"], merged["rumor_date"])
            iid = builder.make_item_id(cl.brand_id, merged["model_name"], year, taken)
            prev = prev_by_id.get(iid) or {}
            discovered = prev.get("discovered_at") or today
            rumor_date = merged["rumor_date"]
            if prev.get("rumor_date") and (not rumor_date or prev["rumor_date"] < rumor_date):
                rumor_date = prev["rumor_date"]
            latest_source = max([s.published_at for s in news if s.published_at] or [""]) or None
            if cl.has_brand_site:
                site_dates = [c.published for c in cl.members if c.from_brand_site and c.published]
                latest_source = max([d for d in [latest_source] + site_dates if d] or [""]) or None
            ref = best_reference_date(merged["release_date"], rumor_date, latest_source, discovered)
            hot, acs, rf = composite(uniq_pubs, sov, search, days_ago(ref))
            sources = [s.to_json() for s in cl.official_sources[:2]]
            sources += [s.to_json() for c in cl.members for s in c.sources if s.kind == "spotted"][:2]
            sources += [s.to_json() for s in sorted(news, key=lambda s: s.published_at or "", reverse=True)[:12]]
            if merged.get("model_from") == "headline" and builder.is_sentence_like(merged["model_name"], strict=True):
                self._reject("news title, no shoe model")
                continue
            # content farms alone never make a card: they need the store or a better outlet to agree
            if not cl.has_brand_site and news and all(s.tier == "low" for s in news):
                self._reject("low-quality source only")
                continue
            release_out = merged["release_date"] or merged["release_display"]
            promo = bool(merged.get("promo"))
            items.append({
                "id": iid,
                "brand_id": cl.brand_id,
                "brand_name": brand.short_name if brand else first.brand_name,
                "brand_rank": first.rank if first.is_top_100 else "Other Local",
                "brand_city": first.brand_city,
                "is_top_100": first.is_top_100,
                "verified_origin": first.verified_origin,
                "category": merged["category"],
                "model_name": merged["model_name"],
                "headline": builder.clean_headline(merged["model_name"], prefix, COLOR_WORDS,
                                                   (brand.name, brand.short_name) if brand else ()),
                "tag": builder.item_tag(merged["status"], promo),
                "rules": builder.RULES_VERSION,
                "promo_note": merged.get("promo_note"),
                "promo_kind": merged.get("promo_kind"),
                "new_arrival": merged.get("new_arrival") or False,
                "status": merged["status"],
                "release_date": release_out,
                "release_source": merged.get("release_source"),
                "rumor_date": rumor_date,
                "sort_date": ref,
                "discovered_at": discovered,
                "summary": merged["summary"],
                "images": merged["images"][:3],
                "materials": merged["materials"],
                "sizes_available": merged["sizes"],
                "price_idr": merged["price_idr"],
                "metrics": {
                    "article_count": len(news),
                    "unique_publishers": uniq_pubs,
                    "share_of_voice_score": sov,
                    "searchability_score": search,
                    "hot_score": hot,
                    "article_count_score": acs,
                    "recency_factor": rf,
                    "brand_site_confirmed": cl.has_brand_site,
                    "mentions_7d": m7,
                    "mentions_30d": m30,
                },
                "official_url": merged["official_url"],
                "sources": sources,
                "last_updated": now_iso,
            })
        # validate & drop anything that would fail the CI gate
        clean = []
        for it in items:
            errs = builder._validate_item(it, "item", self.verifier)
            if errs:
                self.health.error("builder", errs[0])
                continue
            clean.append(it)
        return clean

    def research_brand_requests(self) -> None:
        """Brands suggested in the app: research a few per crawl; confirmed ones join next crawl."""
        reqs = BrandRequests()
        today = today_jakarta().isoformat()
        todo = reqs.pending(today)
        news = None if self.args.skip_news else GoogleNewsClient(self.http, self.health)
        for r in todo:
            if self.deadline.remaining() < 300:
                break
            raw = reqs.research(r, http=self.http, news=news, registry=self.registry, today=today)
            if raw:
                self.discovered.add_suggested(raw, today)
            log.info("brand suggestion %s: %s (%s)", r["name"], r.get("status"), r.get("reason"))
        reqs.save(ranks=self.ranking.get("ranks") or {}, generated_at=now_utc_iso())

    def run(self) -> int:
        if not self.args.brands:
            try:
                self.research_brand_requests()
            except Exception as e:  # noqa: BLE001 - never block the crawl
                log.warning("brand suggestions skipped: %s", e)
        brands = self.selected_brands()
        prev_items, prev_other = builder.load_previous()
        with ThreadPoolExecutor(max_workers=1) as bg:
            brand_future = None
            if not self.args.skip_brands:
                brand_future = bg.submit(self.crawl_brand_sites, brands)
            news_cands: list[Candidate] = []
            rss_items: list[RssItem] = []
            if not self.args.skip_news:
                rss_items = self.fetch_rss(brands)
                news_cands = self.news_candidates(rss_items)
            brand_cands = brand_future.result() if brand_future is not None else []
        self.backfill_from_stores(news_cands)
        all_cands = brand_cands + news_cands + self.spotted_candidates()
        items = self.score(all_cands, prev_items + prev_other)
        degraded = (not self.args.skip_news and len(rss_items) == 0) or len(items) == 0
        carried = builder.carry_over(items, prev_items + prev_other, degraded, self.seen_urls)
        items += carried
        items = assets.apply_overrides(items)
        items = self.finish_items(items)
        items = self.sane_sources(self.footwear_only(items))
        items = self.check_photos(items)
        for it in items:  # current price + history from store memory (official store cards, incl. carried-over ones)
            cur = self.catalog.current_price(it.get("brand_id"), it.get("official_url"))
            if cur:
                it["price_idr"] = rp(cur)
            ph = self.catalog.price_history(it.get("brand_id"), it.get("official_url"))
            if ph:
                it["price_history"] = ph
        generated = now_utc_iso()
        prev_news = load_json(os.path.join(DATA_DIR, "brand_news.json"), {}) or {}
        news_doc = event_builder.build(
            self.events, prev_news,
            image_filter=self.vision.filter_images if self.vision is not None and self.vision.available else None,
        )
        for rec in news_doc["events"] + news_doc["deals"]:
            rec["featured_links"] = event_builder.featured_links(rec, items)
        brand_news = {"schema_version": builder.SCHEMA_VERSION, "generated_at": generated, **news_doc}
        feed = builder.build_feed(items, generated)
        other = builder.build_other_local(items, generated)
        # activity log for the monthly Top 100 re-rank + brands that joined this run
        today_iso = today_jakarta().isoformat()
        if not self.args.brands:
            activity = BrandActivity()
            activity.observe(items, news_doc["events"] + news_doc["deals"], today_iso)
            activity.save(today_iso)
        if not self.args.brands:
            self.update_archive(feed["items"] + other["items"], news_doc["events"], news_doc["deals"], today_iso)
        self.discovered.save()
        if self.discovered.added:
            log.info("new brands joined: %s", ", ".join(self.discovered.added))
        brands_index = builder.build_brands_index(self.registry, items, generated, self.logos, ranking=self.ranking)
        pending = {
            "schema_version": builder.SCHEMA_VERSION,
            "generated_at": generated,
            "note": "Quarantined brands with ambiguous ownership. NOT shown in the app. Review and add verified "
                    "Indonesian brands to crawler/config/brands_verified_extra.json.",
            "count": 0,
            "items": [],
        }
        seen_names: set[str] = set()
        for p in sorted(self.pending, key=lambda p: p.get("published_at") or "", reverse=True):
            key = norm(p.get("name"))
            if key in seen_names:
                continue
            seen_names.add(key)
            pending["items"].append(p)
        pending["items"] = pending["items"][:60]
        pending["count"] = len(pending["items"])
        errors = builder.validate_outputs(feed, other, self.registry, self.verifier)
        prev_meta = load_json(os.path.join(DATA_DIR, "meta.json"), {}) or {}
        today = today_jakarta().isoformat()
        count_today = (prev_meta.get("crawl_count_today") or 0) + 1 if prev_meta.get("crawl_count_date") == today else 1
        meta = {
            "schema_version": builder.SCHEMA_VERSION,
            "crawl_count_date": today,
            "crawl_count_today": count_today,
            "crawl_daily_limit": DAILY_CRAWL_LIMIT,
            "crawler_version": CRAWLER_VERSION,
            "last_crawl_at": generated,
            "last_crawl_date_local": today_jakarta().isoformat(),
            "duration_seconds": round(self.deadline.elapsed(), 1),
            "degraded_run": degraded,
            "stats": {
                "brands_tracked": len(self.registry.top100),
                "verified_watchlist_brands": len(self.registry.extra),
                "rss_items": len(rss_items),
                "brand_site_candidates": len(brand_cands),
                "news_candidates": len(news_cands),
                "feed_items": feed["count"],
                "other_local_items": len(other.get("items") or []),
                "events": len(brand_news["events"]),
                "deals": len(brand_news["deals"]),
                "confidence": dict(Counter(i.get("confidence") for i in items)),
                "other_local_recent": len(other["most_recent"]),
                "other_local_anticipated": len(other["most_anticipated"]),
                "carried_over": len(carried),
                "pending_review": pending["count"],
                "rejections": dict(sorted(self.rejections.items(), key=lambda kv: -kv[1])),
                "validation_errors": errors[:20],
            },
            "health": self.health.summary(),
        }
        if self.args.no_write:
            log.info("dry run: feed=%d other=%d/%d pending=%d errors=%d", feed["count"], len(other["most_recent"]),
                     len(other["most_anticipated"]), pending["count"], len(errors))
            return 0 if not errors else 1
        if errors:
            log.error("validation failed; keeping previous data. First errors: %s", errors[:5])
            builder.write_outputs(*self._previous_outputs(), meta={**meta, "degraded_run": True})
            return 1
        builder.write_outputs(feed, other, brands_index, pending, meta, sync_assets=self.args.sync_assets,
                              brand_news=brand_news)
        self.catalog.save()
        if self.vision is not None:
            self.vision.save()
        log.info("done in %.0fs: feed=%d other_recent=%d other_anticipated=%d pending=%d", self.deadline.elapsed(),
                 feed["count"], len(other["most_recent"]), len(other["most_anticipated"]), pending["count"])
        return 0

    # ------------------------------------------------------------------ photos
    def check_photos(self, items: list[dict]) -> list[dict]:
        """Only shoe photos on shoe cards. News cards need a verified shoe photo; store products whose
        photos are all non-shoe (hats, bags, gear) are dropped."""
        self.vision = ShoeVision(self.http, enabled=not getattr(self.args, "no_vision", False))
        out: list[dict] = []
        if self.vision.available:
            urls = [u for it in items for u in (it.get("images") or [])[:4]]
            urls += [u for s in self.events for u in s.images[:3]]
            self.vision.check_many(urls, self.deadline)
        for it in items:
            kinds = {s.get("kind") for s in it.get("sources") or []}
            store = "official" in kinds
            mine = bool(kinds & {"spotted", "reference"})
            imgs = list(it.get("images") or [])
            if not mine and not imgs:
                self._reject("card without any photo")
                continue
            if self.vision.available and imgs:
                verdict = self.vision.verdict(imgs)
                if verdict == "no_shoe" and not mine:
                    self._reject("no shoe in the photos" if not store else "store item is not footwear")
                    continue
                if verdict == "unreachable" and not store and not mine:
                    self._reject("photos can't be checked (site blocks the crawler)")
                    continue
                it = dict(it)
                it["images"] = self.vision.filter_images(imgs)[:3]
                it["photo_check"] = verdict
            out.append(it)
        self.health.inc("vision.checked_new", self.vision.new_checks)
        return out

    # ------------------------------------------------------------------ final touches
    def finish_items(self, items: list[dict]) -> list[dict]:
        """Headline + tag for every card (carried-over ones too), promo expiry, missing sizes."""
        kept = []
        for it in items:
            srcs = it.get("sources") or []
            official = any(s.get("kind") == "official" for s in srcs)
            if not official and builder.is_sentence_like(it.get("model_name", "")):
                continue  # a news title, not a shoe
            if it.get("rules", 1) < builder.RULES_VERSION:
                # carried over from the old rules: apply today's checks
                brand = self.registry.get(it.get("brand_id"))
                prefix = brand.display_prefix if brand else it.get("brand_name", "")
                names = (brand.name, brand.short_name) if brand else ()
                if not official and is_junk_model(it.get("model_name"), prefix, names):
                    self._reject("old card: not a shoe model")
                    continue
                news = [s for s in srcs if s.get("kind", "news") == "news"]
                if not official and news and all(self.tiers.tier(s.get("url")) == "low" for s in news):
                    self._reject("old card: low-quality source only")
                    continue
                it["rules"] = builder.RULES_VERSION
            kept.append(it)
        items = kept
        for it in items:
            brand = self.registry.get(it.get("brand_id"))
            prefix = brand.display_prefix if brand else it.get("brand_name", "")
            names = (brand.name, brand.short_name) if brand else ()
            if not it.get("headline") or it["headline"] == it.get("model_name"):
                it["headline"] = builder.clean_headline(it.get("model_name", ""), prefix, COLOR_WORDS, names)
            tag = it.get("tag") or builder.item_tag(it.get("status"), False)
            if tag == "PROMO" and (days_ago(it.get("sort_date")) or 0) > PROMO_DAYS and not any(
                s.get("kind") == "official" for s in it.get("sources") or []
            ):
                tag = builder.item_tag(it.get("status"), False)
            it["tag"] = tag
        # one card per shoe: colourways listed as separate store products share a headline
        seen_heads: set[tuple[str, str]] = set()
        unique = []
        for it in sorted(items, key=lambda i: -((i.get("metrics") or {}).get("hot_score") or 0)):
            key = (it.get("brand_id"), (it.get("headline") or "").lower())
            brand = self.registry.get(it.get("brand_id"))
            bare = brand is not None and key[1].strip() in {brand.display_prefix.lower(), brand.short_name.lower()}
            if key in seen_heads or bare:
                self._reject("duplicate colourway / no model name")
                continue
            seen_heads.add(key)
            unique.append(it)
        items = unique
        for it in items:
            it["confidence"] = self.confidence(it)
        missing = sorted({it["brand_id"] for it in items if not it.get("sizes_available")})
        guides = self.size_guides(missing)
        sheet_rows = self.size_sheet_rows()
        brand_ov = (assets.load_overrides().get("brands") or {})
        items = assets.apply_size_fallbacks(items, sheet_rows=sheet_rows, brand_overrides=brand_ov, guides=guides)
        self.health.inc("sizes.filled_fallback", sum(1 for i in items if i.get("sizes_source") not in (None, "official")))
        return items

    def confidence(self, it: dict) -> str:
        """CONFIRMED (brand store), REPORTED (2+ independent good sources), SPOTTED (shared by you),
        SINGLE_SOURCE (one article)."""
        srcs = it.get("sources") or []
        for s in srcs:
            if s.get("kind") in ("news", "reference", "spotted"):
                s["tier"] = "trusted" if s.get("kind") != "news" else self.tiers.tier(s.get("url") or s.get("publisher"))
        if any(s.get("kind") == "official" for s in srcs):
            return "CONFIRMED"
        pubs = {domain(s.get("url") or s.get("publisher")) for s in srcs
                if s.get("kind") in ("news", "reference") and s.get("tier") != "low"}
        if len(pubs) >= 2:
            return "REPORTED"
        if any(s.get("kind") == "spotted" for s in srcs):
            return "REPORTED" if pubs else "SPOTTED"
        return "SINGLE_SOURCE"

    def size_sheet_rows(self) -> list[dict]:
        cfg = load_json(assets.SIZE_SHEET_FILE, {}) or {}
        url = cfg.get("csv_url")
        if not url or self.args.skip_brands:
            return []
        text = self.http.get_text(url, "size_sheet", check_robots=False)
        rows = assets.parse_size_sheet_csv(text or "")
        self.health.inc("size_sheet.rows", len(rows))
        return rows

    def size_guides(self, brand_ids: list[str]) -> dict[str, str]:
        cache = load_json(SIZE_GUIDE_CACHE, {}) or {}
        todo = []
        for bid in brand_ids:
            hit = cache.get(bid) or {}
            age = days_ago(hit.get("ts"))
            if age is None or age > SIZE_GUIDE_MAX_AGE_DAYS:
                b = self.registry.get(bid)
                if b is not None and b.official_url and urlparse(b.official_url).path in ("", "/"):
                    todo.append(b)
        if todo and not self.args.skip_brands:
            crawler = BrandCrawler(self.http, self.miner, self.health, self.deadline)
            with ThreadPoolExecutor(max_workers=6) as pool:
                futs = {pool.submit(crawler.fetch_size_guide, b): b for b in todo[:SIZE_GUIDE_BRANDS_PER_RUN]}
                for fut in as_completed(futs):
                    b = futs[fut]
                    try:
                        found = fut.result()
                    except Exception as exc:
                        self.health.error("brand_size_guide", f"{type(exc).__name__} {b.id}")
                        continue
                    cache[b.id] = {"sizes": found, "ts": today_jakarta().isoformat()}
            save_json(SIZE_GUIDE_CACHE, cache)
        return {bid: v["sizes"] for bid, v in cache.items() if v.get("sizes")}

    def _previous_outputs(self):
        from common import DATA_DIR, load_json

        def ld(name, default):
            return load_json(os.path.join(DATA_DIR, name), default) or default

        return (
            ld("feed.json", {"schema_version": builder.SCHEMA_VERSION, "items": [], "count": 0}),
            ld("other_local.json", {"most_recent": [], "most_anticipated": []}),
            ld("brands_index.json", {"brands": []}),
            ld("pending_review.json", {"items": []}),
        )


def distinctive_tokens(model_name: str, brand_name: str) -> list[str]:
    brand = set(norm(brand_name).split())
    toks = [t for t in re.findall(r"[a-z0-9][a-z0-9\-]*", norm(model_name))
            if t not in brand and t not in ID_STOPWORDS and t not in GENERIC_DESCRIPTORS and t != "x" and len(t) >= 2]
    return toks[:3]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Pakai Jalan footwear crawler")
    p.add_argument("--max-minutes", type=float, default=float(os.environ.get("CRAWL_MAX_MINUTES", "20")))
    p.add_argument("--brands", default="", help="comma-separated brand ids (debug subset)")
    p.add_argument("--skip-news", action="store_true")
    p.add_argument("--skip-brands", action="store_true")
    p.add_argument("--skip-suggest", action="store_true")
    p.add_argument("--sync-assets", action="store_true", help="copy feeds into android/app/src/main/assets/data")
    p.add_argument("--no-write", action="store_true", help="dry run: do not write data/*.json")
    p.add_argument("--no-vision", action="store_true", help="skip the shoe-photo check (CLIP)")
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("urllib3").setLevel(logging.ERROR)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("trafilatura").setLevel(logging.ERROR)
    return Crawler(args).run()


if __name__ == "__main__":
    sys.exit(main())
