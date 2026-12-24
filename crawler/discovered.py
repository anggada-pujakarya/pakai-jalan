"""Brands found by the crawler itself.

When an article names a footwear label we don't track and states plainly that it is Indonesian
(the verifier's "article_verified_local" route), the brand joins automatically: it is written to
data/state/discovered_brands.json, loaded into the registry on the next crawl, searched on Google News
like every other brand, and can be promoted into the Top 100 by the monthly re-rank.
"""
from __future__ import annotations

import json
import os
import re

from common import DATA_DIR, load_json, slugify

PATH = os.path.join(DATA_DIR, "state", "discovered_brands.json")
GENERIC = {
    "indonesia", "lokal", "local", "sepatu", "sandal", "sneakers", "sneaker", "footwear", "boots", "shoes", "brand",
    "official", "store", "shop", "collection", "koleksi", "edisi", "series", "new", "baru", "the", "x", "pt", "cv",
    "jakarta", "bandung", "surabaya", "bali", "yogyakarta", "malang", "medan", "semarang", "tangerang", "bekasi",
    "umkm", "fesyen", "fashion", "jenama", "label", "merek", "produk", "karya", "anak", "bangsa",
}


def clean_name(name: str) -> str:
    name = re.sub(r"\s+", " ", (name or "").strip(" .,'’\"-:;!?"))
    return name


def plausible(name: str) -> bool:
    """A brand-like name: 2–32 chars, 1–4 words, has letters, not a generic word or a sentence."""
    n = clean_name(name)
    if not (2 <= len(n) <= 32):
        return False
    words = n.split()
    if not 1 <= len(words) <= 4 or not re.search(r"[A-Za-z]", n):
        return False
    if all(w.lower() in GENERIC for w in words) or words[0].lower() in GENERIC:
        return False
    if re.fullmatch(r"[\d\W]+", n):
        return False
    return True


class DiscoveredBrands:
    def __init__(self, path: str = PATH):
        self.path = path
        data = load_json(path, {}) or {}
        self.brands: dict[str, dict] = dict(data.get("brands") or {})
        self.added: list[str] = []

    def raws(self) -> list[dict]:
        """Registry entries (same shape as config/brands_verified_extra.json)."""
        out = []
        for b in self.brands.values():
            if b.get("removed"):
                continue
            if b.get("raw"):  # suggested in the app and confirmed by brand_requests.py (full registry entry)
                out.append(dict(b["raw"]))
                continue
            out.append({
                "id": b["id"], "name": b["name"], "category": b.get("category") or "Sneakers & Running",
                "city": b.get("city") or "Indonesia", "status": "active", "platform_hint": "news_only",
                "official_url": None, "crawl_endpoints": [], "social_handles": [],
                "alias_keywords": [b["name"]], "rss_locale": "id", "origin": "article_verified_local",
            })
        return out

    def record(self, name: str, *, known_ids: set[str], known_names: set[str], city: str | None,
               category: str | None, evidence: str, url: str, published: str | None, today: str) -> str | None:
        name = clean_name(name)
        if not plausible(name):
            return None
        bid = slugify(name)
        if not bid or bid in known_ids and bid not in self.brands:
            return None
        if name.lower() in known_names and bid not in self.brands:
            return None
        b = self.brands.get(bid)
        if b is None:
            b = {"id": bid, "name": name, "city": city or "Indonesia", "category": category or "Sneakers & Running",
                 "first_seen": today, "sightings": 0, "evidence": evidence[:280], "source_url": url}
            self.brands[bid] = b
            self.added.append(bid)
        b["last_seen"] = today
        b["sightings"] = int(b.get("sightings") or 0) + 1
        if published:
            b["last_published"] = published[:10]
        return bid

    def add_suggested(self, raw: dict, today: str) -> str:
        """A brand suggested in the app that passed research (or the owner vouched for)."""
        bid = raw["id"]
        self.brands[bid] = {"id": bid, "name": raw["name"], "city": raw.get("city"), "category": raw.get("category"),
                            "first_seen": today, "last_seen": today, "sightings": 0, "origin": "owner_suggested",
                            "raw": raw}
        self.added.append(bid)
        return bid

    def save(self) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump({"note": "Brands that joined automatically (an article named them and stated Indonesian origin) "
                               "or were suggested in the app and confirmed. Set \"removed\": true on an entry to drop it.",
                       "brands": dict(sorted(self.brands.items()))}, fh, ensure_ascii=False, indent=1)
            fh.write("\n")
