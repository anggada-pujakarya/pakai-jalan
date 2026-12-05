"""Fetches decoded publisher pages and extracts body text, dates, 2–3 shoe images,
materials, sizes and price. Results are cached across runs (articles rarely change)."""
from __future__ import annotations

import os
from dataclasses import asdict, dataclass, field
from urllib.parse import urlparse

from common import BROWSER_UA, CACHE_DIR, Health, HttpClient, clean_ws, days_ago, load_json, norm, save_json, to_iso_date, today_jakarta
from sources.htmlmeta import (
    content_container, inline_images, jsonld_objects, ld_images, ld_types, meta_content,
    og_image_candidates, published_time, soup_of,
)
from textmine import TextMiner

try:
    import trafilatura  # type: ignore
except Exception:  # pragma: no cover
    trafilatura = None


@dataclass
class ArticleData:
    url: str
    title: str = ""
    description: str = ""
    site_name: str = ""
    published: str | None = None
    body: str = ""
    images: list[str] = field(default_factory=list)
    ok: bool = False

    def to_json(self) -> dict:
        d = asdict(self)
        d["body"] = d["body"][:3000]
        return d


def extract_body(html: str, soup) -> str:
    if trafilatura is not None:
        try:
            txt = trafilatura.extract(html, include_comments=False, include_tables=False, favor_precision=True)
            if txt and len(txt) > 200:
                return clean_ws(txt)
        except Exception:
            pass
    node = content_container(soup)
    paras = [clean_ws(p.get_text(" ")) for p in node.find_all(["p", "li", "h2", "h3"])]
    paras = [p for p in paras if len(p) > 40]
    return clean_ws(" ".join(paras)) or clean_ws(node.get_text(" "))[:8000]


def rank_images(cands: list[tuple[str, int | None, int | None, str]], keywords: list[str], miner: TextMiner,
                base: str) -> list[str]:
    scored: list[tuple[float, int, str]] = []
    kws = [norm(k) for k in keywords if k]
    for idx, (url, w, h, alt) in enumerate(cands):
        u = miner.normalize_image_url(url, base)
        if not miner.image_ok(u, w, h):
            continue
        score = 0.0
        hay = norm(f"{alt} {urlparse(u).path}")
        if any(k and k in hay for k in kws):
            score += 2.0
        if w and h:
            score += 0.5 if min(w, h) >= 500 else 0.0
        if alt.startswith("og:"):
            score += 1.0
        scored.append((-score, idx, u))
    scored.sort()
    return [u for _s, _i, u in scored]


class ArticleExtractor:
    CACHE_FILE = os.path.join(CACHE_DIR, "articles.json")

    def __init__(self, http: HttpClient, miner: TextMiner, health: Health):
        self.http = http
        self.miner = miner
        self.health = health
        raw = load_json(self.CACHE_FILE, {}) or {}
        self.cache: dict[str, dict] = raw if isinstance(raw, dict) else {}

    def extract(self, url: str, keywords: list[str]) -> ArticleData:
        hit = self.cache.get(url)
        if isinstance(hit, dict) and hit.get("ok"):
            self.health.inc("article_extractor.cache_hit")
            fields = {k: hit.get(k) for k in ArticleData.__dataclass_fields__ if k in hit}
            return ArticleData(**fields)
        art = self._fetch(url, keywords)
        if art.ok:
            rec = art.to_json()
            rec["cached_at"] = today_jakarta().isoformat()
            self.cache[url] = rec
        return art

    def _fetch(self, url: str, keywords: list[str]) -> ArticleData:
        html = self.http.get_text(url, "article_extractor")
        if not html:
            # Some publishers (e.g. disway.id network) answer 403 to bot user agents; retry once as a browser
            resp = self.http.request("GET", url, "article_extractor_retry", headers={"User-Agent": BROWSER_UA})
            if resp is not None:
                if not resp.encoding or resp.encoding.lower() == "iso-8859-1":
                    resp.encoding = resp.apparent_encoding or "utf-8"
                html = resp.text
        art = ArticleData(url=url)
        if not html:
            return art
        soup = soup_of(html)
        ld = jsonld_objects(soup)
        art.title = clean_ws(meta_content(soup, "og:title", "twitter:title") or (soup.title.string if soup.title else ""))
        art.description = clean_ws(meta_content(soup, "og:description", "description", "twitter:description") or "")
        art.site_name = clean_ws(meta_content(soup, "og:site_name") or "")
        art.published = to_iso_date(published_time(soup, ld))
        art.body = extract_body(html, soup)
        base = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
        cands: list[tuple[str, int | None, int | None, str]] = []
        for u, w, h in og_image_candidates(soup):
            cands.append((u, w, h, "og:"))
        for obj in ld:
            if ld_types(obj) & {"newsarticle", "article", "blogposting", "product", "reportagenewsarticle"}:
                for u in ld_images(obj):
                    cands.append((u, None, None, "ld"))
        cands.extend(inline_images(content_container(soup), base, limit=15))
        art.images = rank_images(cands, keywords, self.miner, base)[:6]
        art.ok = bool(art.title or art.body)
        self.health.inc("article_extractor.ok" if art.ok else "article_extractor.empty")
        return art

    def save(self, max_age_days: int = 60, max_entries: int = 1500) -> None:
        keep = {}
        for url, rec in self.cache.items():
            age = days_ago((rec or {}).get("cached_at"))
            if age is None or age <= max_age_days:
                keep[url] = rec
        if len(keep) > max_entries:
            items = sorted(keep.items(), key=lambda kv: (kv[1] or {}).get("cached_at") or "", reverse=True)
            keep = dict(items[:max_entries])
        save_json(self.CACHE_FILE, keep)
