"""Google News RSS discovery + publisher URL decoding (googlenewsdecoder with a built-in fallback)."""
from __future__ import annotations

import base64
import inspect
import json
import os
import re
from dataclasses import dataclass, field
from urllib.parse import quote, quote_plus, urlparse

from common import (
    CACHE_DIR, Health, HttpClient, clean_ws, load_json, save_json, strip_html, to_iso_date, today_jakarta,
)

try:
    import feedparser  # type: ignore
except Exception:  # pragma: no cover - optional at import time
    feedparser = None

try:
    from googlenewsdecoder import gnewsdecoder as _lib_gnewsdecoder  # type: ignore
except Exception:  # pragma: no cover - library optional (import can fail on dep mismatch)
    _lib_gnewsdecoder = None

RSS_BASE = "https://news.google.com/rss/search"
LOCALES = {
    "id": {"hl": "id", "gl": "ID", "ceid": "ID:id"},
    "en": {"hl": "en-US", "gl": "US", "ceid": "US:en"},
}
TOPIC_TERMS = "(sepatu OR sandal OR sneakers OR rilis OR kolaborasi OR koleksi OR bocoran OR rumor)"
EN_TOPIC_TERMS = "(boots OR shoes OR footwear OR release OR collaboration OR collection)"
GLOBAL_ARTISAN_IDS = {
    "sagara-bootmaker", "onderhoud-handmade", "briselblack-bootmakers", "winson-shoemaker",
    "txture", "jalan-sriwijaya",
}
DISCOVERY_QUERIES = [
    ('("brand sepatu lokal" OR "sepatu lokal terbaru" OR "rilis sepatu lokal") '
     '(rilis OR meluncurkan OR kolaborasi OR terbaru) when:30d', "discovery_recent"),
    ('("sepatu lokal" OR "sneakers lokal" OR "sandal lokal") '
     '(rumor OR bocoran OR "segera rilis" OR teaser OR "coming soon") when:60d', "discovery_rumor"),
    ('("sepatu buatan Indonesia" OR "brand lokal asal Bandung" OR "pengrajin sepatu") '
     '(rilis OR koleksi OR meluncurkan) when:30d', "discovery_origin"),
    # wording used by lifestyle media for small labels ("jenama lokal", "label asal Indonesia")
    ('("jenama lokal" OR "label asal Indonesia" OR "footwear label" OR "label sepatu") '
     '(sepatu OR sneakers OR footwear OR boots) when:30d', "discovery_label"),
    # drops that only exist as PO / restock / exclusive releases
    ('("sepatu lokal" OR "brand lokal" OR "sneakers lokal") '
     '(restock OR "PO dibuka" OR "pre-order" OR "exclusive release" OR "limited edition") when:30d', "discovery_drop"),
    # the big local sneaker events: every brand that drops there
    ('("Jakarta Sneakers Day" OR "Urban Sneaker Society" OR "USS 2026" OR "Jakarta Fashion Week" OR Brightspot) '
     '(sepatu OR sneakers OR footwear) lokal when:45d', "discovery_event"),
    # sports: races a local brand organises/sponsors, leagues & tournaments it equips
    ('("brand lokal" OR "sepatu lokal" OR "apparel lokal" OR "brand olahraga lokal") '
     '("fun run" OR marathon OR "lomba lari" OR liga OR turnamen OR "sponsor resmi" OR "official partner" OR "apparel resmi") '
     'when:45d', "discovery_sports"),
    ('(Ortuseight OR Specs OR "910 Nineten" OR Mills OR Kanky OR "League sepatu" OR Ardiles OR "AZA" OR Piero OR Spotec) '
     '(liga OR turnamen OR "fun run" OR marathon OR "sponsor resmi" OR "official partner" OR kejuaraan) when:60d',
     "discovery_sports_brands"),
    ('(Jakcloth OR Kickfest OR INACRAFT OR "Jakarta Sneakers Day" OR "Urban Sneaker Society" OR Brightspot) '
     '(brand OR tenant OR jenama) when:60d', "discovery_festival"),
    # big sizes (GET IT BIG)
    ('("sepatu big size" OR "ukuran jumbo" OR "ukuran besar") (lokal OR Bandung) (rilis OR koleksi OR terbaru) when:60d',
     "discovery_bigsize"),
]


@dataclass
class RssItem:
    title: str
    gn_url: str
    published: str | None
    publisher: str
    publisher_url: str
    query_tag: str
    locale: str
    description: str = ""
    brand_hint_ids: list[str] = field(default_factory=list)

    @property
    def clean_title(self) -> str:
        t = self.title
        if self.publisher and t.endswith(f" - {self.publisher}"):
            t = t[: -len(self.publisher) - 3]
        return clean_ws(t)


def build_rss_url(query: str, locale: str = "id") -> str:
    loc = LOCALES.get(locale, LOCALES["id"])
    return f"{RSS_BASE}?q={quote_plus(query)}&hl={loc['hl']}&gl={loc['gl']}&ceid={quote(loc['ceid'])}"


def _quote_term(term: str) -> str:
    return '"' + term.replace('"', "") + '"'


def brand_query_terms(brand) -> list[str]:
    """One or two distinctive search phrases per brand (aliases are ordered by the config)."""
    terms: list[str] = []
    for alias in brand.alias_keywords[:2] or [brand.short_name]:
        if alias and alias.lower() not in {t.lower() for t in terms}:
            terms.append(alias)
    return terms or [brand.short_name]


def build_brand_batches(brands, terms_per_query: int = 6, window: str = "when:30d") -> list[tuple[str, list[str]]]:
    """OR-batched queries, e.g. ("Ortuseight" OR "910 Nineten" ...) (sepatu OR rilis ...) when:30d."""
    batches: list[tuple[str, list[str]]] = []
    cur_terms: list[str] = []
    cur_ids: list[str] = []
    for b in brands:
        terms = brand_query_terms(b)
        if cur_terms and len(cur_terms) + len(terms) > terms_per_query:
            batches.append((f"({' OR '.join(cur_terms)}) {TOPIC_TERMS} {window}", cur_ids))
            cur_terms, cur_ids = [], []
        cur_terms.extend(_quote_term(t) for t in terms)
        cur_ids.append(b.id)
    if cur_terms:
        batches.append((f"({' OR '.join(cur_terms)}) {TOPIC_TERMS} {window}", cur_ids))
    return batches


def parse_rss(xml_text: str, query_tag: str, locale: str, brand_ids: list[str] | None = None) -> list[RssItem]:
    items: list[RssItem] = []
    if not xml_text:
        return items
    if feedparser is not None:
        feed = feedparser.parse(xml_text)
        for e in feed.entries:
            src = e.get("source") or {}
            items.append(RssItem(
                title=clean_ws(e.get("title", "")),
                gn_url=e.get("link", ""),
                published=to_iso_date(e.get("published") or e.get("updated")),
                publisher=clean_ws(src.get("title", "")) if isinstance(src, dict) else "",
                publisher_url=src.get("href", "") if isinstance(src, dict) else "",
                query_tag=query_tag,
                locale=locale,
                description=strip_html(e.get("summary", ""))[:400],
                brand_hint_ids=list(brand_ids or []),
            ))
        return items
    # Fallback parser (stdlib) – used in local tests where feedparser is absent
    import xml.etree.ElementTree as ET

    try:
        root = ET.fromstring(xml_text.encode("utf-8") if isinstance(xml_text, str) else xml_text)
    except ET.ParseError:
        return items
    for it in root.iter("item"):
        src = it.find("source")
        items.append(RssItem(
            title=clean_ws(it.findtext("title", "")),
            gn_url=clean_ws(it.findtext("link", "")),
            published=to_iso_date(it.findtext("pubDate")),
            publisher=clean_ws(src.text if src is not None and src.text else ""),
            publisher_url=src.get("url", "") if src is not None else "",
            query_tag=query_tag,
            locale=locale,
            description=strip_html(it.findtext("description", ""))[:400],
            brand_hint_ids=list(brand_ids or []),
        ))
    return items


class GoogleNewsClient:
    def __init__(self, http: HttpClient, health: Health):
        self.http = http
        self.health = health
        self.http.domain_delay_override["news.google.com"] = (1.0, 1.8)

    def search(self, query: str, tag: str, locale: str = "id", brand_ids: list[str] | None = None) -> list[RssItem]:
        url = build_rss_url(query, locale)
        text = self.http.get_text(url, "google_news_rss", check_robots=False)
        items = parse_rss(text or "", tag, locale, brand_ids)
        self.health.inc("google_news_rss.items", len(items))
        return items


# ---------------------------------------------------------------------------- decoding
class GoogleNewsDecoder:
    """Resolves news.google.com/rss/articles/... links to publisher URLs.

    Order: JSON cache → googlenewsdecoder library (interval=0.5, timeout=10.0 where supported)
    → built-in batchexecute fallback (same protocol, batched). Every resolved URL is cached
    across runs so a link is never decoded twice."""

    # v2: entries from the old multi-article batch fallback could be misaligned, so they are discarded
    CACHE_FILE = os.path.join(CACHE_DIR, "decoded_urls_v2.json")
    BATCH_URL = "https://news.google.com/_/DotsSplashUi/data/batchexecute"

    def __init__(self, http: HttpClient, health: Health, interval: float = 0.5, timeout: float = 10.0):
        self.http = http
        self.health = health
        self.interval = interval
        self.timeout = timeout
        raw = load_json(self.CACHE_FILE, {}) or {}
        self.cache: dict[str, dict] = raw if isinstance(raw, dict) else {}
        self._lib_kwargs = self._library_kwargs()

    def _library_kwargs(self) -> dict:
        if _lib_gnewsdecoder is None:
            return {}
        try:
            params = inspect.signature(_lib_gnewsdecoder).parameters
        except (TypeError, ValueError):
            return {"interval": self.interval}
        kw = {}
        if "interval" in params:
            kw["interval"] = self.interval
        if "timeout" in params:
            kw["timeout"] = self.timeout
        return kw

    @staticmethod
    def article_id(gn_url: str) -> str | None:
        p = urlparse(gn_url)
        if p.hostname != "news.google.com":
            return None
        parts = [x for x in p.path.split("/") if x]
        if len(parts) >= 2 and parts[-2] in ("articles", "read"):
            return parts[-1]
        return None

    @staticmethod
    def _decode_legacy(art_id: str) -> str | None:
        """Older IDs embed the URL directly in base64."""
        try:
            raw = base64.urlsafe_b64decode(art_id + "=" * (-len(art_id) % 4))
        except Exception:
            return None
        m = re.search(rb"https?://[\x21-\x7e]+", raw)
        if not m:
            return None
        url = m.group(0).decode("ascii", "ignore")
        if url.startswith("AU_yqL") or "news.google.com" in url:
            return None
        return re.split(r"[\x00-\x20\xd2]", url)[0]

    def get_cached(self, gn_url: str) -> str | None:
        aid = self.article_id(gn_url) or gn_url
        hit = self.cache.get(aid)
        return hit.get("url") if isinstance(hit, dict) else None

    def _remember(self, gn_url: str, url: str) -> None:
        aid = self.article_id(gn_url) or gn_url
        self.cache[aid] = {"url": url, "ts": today_jakarta().isoformat()}

    def _decode_with_library(self, gn_url: str) -> str | None:
        if _lib_gnewsdecoder is None:
            return None
        try:
            res = _lib_gnewsdecoder(gn_url, **self._lib_kwargs)
        except Exception as exc:
            self.health.error("gnews_decoder", f"library {type(exc).__name__}")
            return None
        url = self._library_url(res)
        if url:
            return url
        self.health.inc("gnews_decoder.library_miss")
        if not getattr(self, "_logged_shape", False):
            self._logged_shape = True
            shape = sorted(res.keys()) if isinstance(res, dict) else type(res).__name__
            self.health.error("gnews_decoder", f"unrecognised library result shape: {shape}")
        return None

    @staticmethod
    def _library_url(res) -> str | None:
        """Accepts the result shapes used across googlenewsdecoder versions."""
        def ok(u):
            return isinstance(u, str) and u.startswith("http") and "news.google.com" not in u
        if ok(res):
            return res
        if isinstance(res, dict):
            if res.get("status") is False:
                return None
            for k in ("decoded_url", "url", "source_url", "original_url", "decoded"):
                if ok(res.get(k)):
                    return res[k]
            data = res.get("data") or res.get("result")
            if isinstance(data, dict):
                for k in ("decoded_url", "url", "source_url"):
                    if ok(data.get(k)):
                        return data[k]
            if ok(data):
                return data
        for attr in ("decoded_url", "url", "source_url"):
            if ok(getattr(res, attr, None)):
                return getattr(res, attr)
        if isinstance(res, (list, tuple)) and res:
            return GoogleNewsDecoder._library_url(res[0])
        return None

    def _fetch_params(self, art_id: str) -> dict | None:
        for path in (f"https://news.google.com/articles/{art_id}", f"https://news.google.com/rss/articles/{art_id}"):
            html = self.http.get_text(path, "gnews_decoder", check_robots=False, timeout=(5, self.timeout))
            if not html:
                continue
            sg = re.search(r'data-n-a-sg="([^"]+)"', html)
            ts = re.search(r'data-n-a-ts="([^"]+)"', html)
            if sg and ts:
                return {"id": art_id, "sg": sg.group(1), "ts": ts.group(1)}
        return None

    def _batch_execute(self, params: list[dict]) -> dict[str, str]:
        reqs = []
        for p in params:
            inner = (
                '["garturlreq",[["X","X",["X","X"],null,null,1,1,"US:en",null,1,null,null,null,null,null,0,1],'
                f'"X","X",1,[1,1,1],1,1,null,0,0,null,0],"{p["id"]}",{p["ts"]},"{p["sg"]}"]'
            )
            reqs.append(["Fbv4je", inner])
        payload = "f.req=" + quote(json.dumps([reqs]))
        resp = self.http.request(
            "POST", self.BATCH_URL, "gnews_decoder", check_robots=False, data=payload,
            headers={"Content-Type": "application/x-www-form-urlencoded;charset=UTF-8"},
            timeout=(5, self.timeout),
        )
        out: dict[str, str] = {}
        if resp is None:
            return out
        try:
            body = resp.text.split("\n\n", 1)[1]
            rows = json.loads(body)[:-2]
            for p, row in zip(params, rows):
                decoded = json.loads(row[2])[1]
                if isinstance(decoded, str) and decoded.startswith("http"):
                    out[p["id"]] = decoded
        except Exception as exc:
            self.health.error("gnews_decoder", f"batch parse {type(exc).__name__}")
        return out

    @staticmethod
    def _site(host: str) -> str:
        parts = [p for p in host.lower().split(".") if p and p != "www"]
        if len(parts) >= 3 and parts[-2] in ("co", "ac", "or", "go", "com", "net", "web", "my", "sch"):
            return ".".join(parts[-3:])
        return ".".join(parts[-2:])

    @classmethod
    def same_site(cls, url: str, publisher_url: str | None) -> bool:
        """Decoded URL must belong to the RSS item's publisher (guards against misaligned decodes)."""
        if not publisher_url:
            return True
        a, b = urlparse(url).netloc, urlparse(publisher_url).netloc
        if not a or not b:
            return True
        return cls._site(a) == cls._site(b)

    def verified(self, decoded: dict[str, str], publishers: dict[str, str]) -> dict[str, str]:
        """Drop (and un-cache) decodes whose domain doesn't match the publisher's site."""
        out = {}
        for gn, url in decoded.items():
            if self.same_site(url, publishers.get(gn)):
                out[gn] = url
            else:
                self.health.inc("gnews_decoder.publisher_mismatch")
                self.cache.pop(self.article_id(gn) or gn, None)
        return out

    def decode_many(self, gn_urls: list[str], budget: int = 200, deadline=None) -> dict[str, str]:
        """Returns {gn_url: publisher_url} for everything resolvable within budget."""
        result: dict[str, str] = {}
        todo: list[str] = []
        for u in dict.fromkeys(gn_urls):
            cached = self.get_cached(u)
            if cached:
                result[u] = cached
                self.health.inc("gnews_decoder.cache_hit")
                continue
            aid = self.article_id(u)
            if aid is None:
                if u.startswith("http") and "news.google.com" not in u:
                    result[u] = u
                continue
            legacy = self._decode_legacy(aid)
            if legacy:
                result[u] = legacy
                self._remember(u, legacy)
                continue
            todo.append(u)
        todo = todo[:budget]
        fallback: list[str] = []
        for u in todo:
            if deadline is not None and deadline.expired(reserve=240):
                self.health.inc("gnews_decoder.skipped_deadline")
                break
            url = self._decode_with_library(u)
            if url:
                result[u] = url
                self._remember(u, url)
                self.health.inc("gnews_decoder.library_ok")
            else:
                fallback.append(u)
        # Built-in batched fallback
        pending: list[dict] = []
        id_to_url: dict[str, str] = {}
        for u in fallback:
            if deadline is not None and deadline.expired(reserve=240):
                break
            aid = self.article_id(u)
            if not aid:
                continue
            prm = self._fetch_params(aid)
            if prm:
                pending.append(prm)
                id_to_url[aid] = u
            # One article per batchexecute call: response rows aren't guaranteed to follow request
            # order, and a misaligned row would attach the wrong publisher URL to a headline.
            if len(pending) >= 1:
                for aid2, url in self._batch_execute(pending).items():
                    result[id_to_url[aid2]] = url
                    self._remember(id_to_url[aid2], url)
                    self.health.inc("gnews_decoder.fallback_ok")
                pending = []
        if pending:
            for aid2, url in self._batch_execute(pending).items():
                result[id_to_url[aid2]] = url
                self._remember(id_to_url[aid2], url)
                self.health.inc("gnews_decoder.fallback_ok")
        return result

    def save(self, max_entries: int = 6000) -> None:
        items = list(self.cache.items())
        if len(items) > max_entries:
            items.sort(key=lambda kv: (kv[1] or {}).get("ts") or "", reverse=True)
            items = items[:max_entries]
        save_json(self.CACHE_FILE, dict(items))
