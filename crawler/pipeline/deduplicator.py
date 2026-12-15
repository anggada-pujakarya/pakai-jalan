"""Clusters brand-site products and news articles about the same (brand, model) into one card."""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from common import norm
from models import Candidate, Source
from textmine import ID_STOPWORDS, TextMiner

try:
    from rapidfuzz import fuzz as _rf_fuzz  # type: ignore
except Exception:  # pragma: no cover
    _rf_fuzz = None

SIMILARITY_THRESHOLD = 78
COLOR_WORDS = {
    "black", "white", "hitam", "putih", "navy", "grey", "gray", "abu", "cream", "krem", "brown", "coklat", "cokelat",
    "red", "merah", "blue", "biru", "green", "hijau", "olive", "tan", "beige", "khaki", "maroon", "pink", "yellow",
    "kuning", "orange", "silver", "gold", "triple", "all", "full", "monochrome", "edition",
    "ink", "almond", "wood", "mocca", "mocha", "choco", "chocolate", "latte", "sand", "stone", "ivory", "nude",
    "bone", "taupe", "camel", "cognac", "tobacco", "burgundy", "wine", "mustard", "sage", "mint", "lilac",
    "lavender", "peach", "rose", "blush", "charcoal", "slate", "jet", "onyx", "midnight", "pearl", "champagne",
    "bronze", "copper", "rust", "army", "forest", "oak", "walnut", "espresso", "caramel", "honey", "butter",
    "vanilla", "milk", "cocoa", "coffee", "smoke", "ash", "fog", "cloud", "snow", "coral", "salmon", "teal",
    "turquoise", "aqua", "indigo", "ungu", "oranye", "emas", "perak", "tua", "muda", "dark", "light", "off",
    "colorway", "colourway", "warna", "new", "colors", "colours", "color", "colour",
}


def token_set_ratio(a: str, b: str) -> float:
    if _rf_fuzz is not None:
        return float(_rf_fuzz.token_set_ratio(a, b))
    ta, tb = set(a.split()), set(b.split())
    if not ta or not tb:
        return 0.0
    inter = ta & tb
    if inter and (not (ta - tb) or not (tb - ta)):
        return 100.0
    s1 = " ".join(sorted(inter))
    s2 = (s1 + " " + " ".join(sorted(ta - tb))).strip()
    s3 = (s1 + " " + " ".join(sorted(tb - ta))).strip()
    r = lambda x, y: SequenceMatcher(None, x, y).ratio() * 100
    scores = [r(s2, s3)]
    if s1:
        scores += [r(s1, s2), r(s1, s3)]
    return max(scores)


def normalize_model(model_name: str, brand_words: set[str]) -> str:
    toks = re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", norm(model_name))
    keep = [t for t in toks if t not in brand_words and t not in ID_STOPWORDS and t not in COLOR_WORDS]
    return " ".join(keep)


@dataclass
class Cluster:
    brand_id: str
    key: str
    members: list[Candidate] = field(default_factory=list)

    # ---------------------------------------------------------------- merged views
    @property
    def best(self) -> Candidate:
        order = {"product": 0, "headline_model": 1, "headline": 2}
        return sorted(self.members, key=lambda c: (order.get(c.model_from, 3), -len(c.images)))[0]

    @property
    def news_sources(self) -> list[Source]:
        seen, out = set(), []
        for c in self.members:
            for s in c.sources:
                if s.kind == "news" and s.url not in seen:
                    seen.add(s.url)
                    out.append(s)
        return out

    @property
    def official_sources(self) -> list[Source]:
        seen, out = set(), []
        for c in self.members:
            for s in c.sources:
                if s.kind == "official" and s.url and s.url not in seen:
                    seen.add(s.url)
                    out.append(s)
        return out

    @property
    def headlines(self) -> list[str]:
        return [c.headline for c in self.members if c.headline]

    @property
    def has_brand_site(self) -> bool:
        return any(c.from_brand_site for c in self.members)

    def merged(self, miner: TextMiner) -> dict:
        best = self.best
        brand_first = sorted(self.members, key=lambda c: (not c.from_brand_site, -(len(c.images))))
        images: list[str] = []
        for c in brand_first:
            images.extend(c.images)
        materials: list[str] = []
        for c in brand_first:
            for m in c.materials:
                if m not in materials:
                    materials.append(m)
        sizes = next((c.sizes for c in brand_first if c.sizes), None)
        price = next((c.price_idr for c in brand_first if c.price_idr), None)
        confirmed = [c for c in self.members if c.status == "CONFIRMED_RELEASE"]
        rumors = [c for c in self.members if c.status == "RUMOR"]
        status = "CONFIRMED_RELEASE" if confirmed else "RUMOR"
        # Release date: 1) first publication on the official store, 2) a date stated in an article,
        # 3) the first article that covered the release. Earliest wins at each level.
        site_dates = sorted(c.release_date for c in self.members if c.from_brand_site and c.release_date)
        stated = sorted(c.release_date for c in self.members if not c.from_brand_site and c.release_date
                        and c.release_from_text)
        covered = sorted(c.release_date for c in self.members if not c.from_brand_site and c.release_date)
        release_dates = site_dates or stated or covered
        release_date = release_dates[0] if release_dates else None
        release_source = "official_store" if site_dates else ("article" if stated else ("first_coverage" if covered else None))
        release_display = None if release_date else next((c.release_display for c in self.members if c.release_display), None)
        rumor_dates = sorted([d for d in ([c.rumor_date for c in rumors] + [c.published for c in rumors]) if d])
        rumor_date = rumor_dates[0] if rumor_dates else None
        cat_votes = Counter(c.category for c in brand_first)
        category = brand_first[0].category if brand_first[0].from_brand_site else cat_votes.most_common(1)[0][0]
        summary = next((c.summary for c in brand_first if c.summary and len(c.summary) > 40), best.summary)
        official = next((c.official_url for c in self.members if c.from_brand_site and c.official_url), None)
        return {
            "model_name": best.model_name,
            "model_from": best.model_from,
            "category": category,
            "status": status,
            "release_date": release_date,
            "release_display": release_display,
            "release_source": release_source,
            "rumor_date": rumor_date,
            "promo": any(c.promo for c in self.members),
            "promo_note": next((c.promo_note for c in brand_first if c.promo_note), None),
            "promo_kind": next((c.promo_kind for c in brand_first if c.promo_kind), None),
            "new_arrival": any(c.new_arrival for c in self.members),
            "images": miner.pick_images(images),
            "materials": materials[:8],
            "sizes": sizes,
            "price_idr": price,
            "summary": summary,
            "official_url": official or best.official_url,
        }


def cluster_candidates(cands: list[Candidate], brand_words_of: dict[str, set[str]]) -> list[Cluster]:
    clusters: list[Cluster] = []
    by_brand: dict[str, list[Cluster]] = {}
    order = {"product": 0, "headline_model": 1, "headline": 2}
    for c in sorted(cands, key=lambda c: order.get(c.model_from, 3)):
        bw = brand_words_of.get(c.brand_id, set())
        key = normalize_model(c.model_name, bw)
        pool = by_brand.setdefault(c.brand_id, [])
        target = None
        best_score = 0.0
        for cl in pool:
            if not key or not cl.key:
                # headline-only sightings merge only on near-identical headlines
                score = token_set_ratio(norm(c.headline), norm(cl.members[0].headline)) if not key and not cl.key else 0
                if score >= 90 and score > best_score:
                    target, best_score = cl, score
                continue
            score = token_set_ratio(key, cl.key)
            if score >= SIMILARITY_THRESHOLD and score > best_score:
                target, best_score = cl, score
        if target is None:
            target = Cluster(brand_id=c.brand_id, key=key)
            pool.append(target)
            clusters.append(target)
        target.members.append(c)
    return clusters
