"""Strict Indonesian-ownership gate (3 stages): blocklist → verified match → unknown-brand guardrail."""
from __future__ import annotations

import re
from dataclasses import dataclass

from common import contains_term, sentences
from registry import Brand, BrandMatcher, Registry
from newsintel import brand_news_type
from textmine import TextMiner

NAME = r"([A-Z][\w&'’\.\-]*(?:\s+[A-Z0-9][\w&'’\.\-]*){0,2})"
# Keyword parts are case-insensitive (scoped flags); the brand NAME itself must be capitalised.
UNKNOWN_PATTERNS = [
    re.compile(r"(?i:brand|merek|jenama|label)\s+(?i:fesyen\s+|fashion\s+|footwear\s+)?(?i:sepatu\s+|sandal\s+|sneakers?\s+|alas kaki\s+)?"
               r"(?i:lokal\s+)?(?i:asal\s+\w+\s*,?\s+)?" + NAME),
    re.compile(NAME + r"\s*,?\s*(?i:merupakan\s+|adalah\s+|sebuah\s+|yakni\s+)?(?i:brand|merek|jenama)\s+"
               r"(?i:sepatu\s+|sandal\s+|sneakers?\s+|alas kaki\s+)?(?i:lokal)"),
    re.compile(r"(?i:sepatu|sandal|sneakers?)\s+(?i:lokal\s+)?" + NAME + r"\s*,?\s*(?i:brand|merek|jenama)\s+(?i:lokal)"),
]
NAME_STOP = {
    "indonesia", "lokal", "sepatu", "sandal", "sneakers", "brand", "merek", "ini", "itu", "yang", "the", "dan",
    "terbaik", "terbaru", "keren", "murah", "populer", "berkualitas", "kekinian", "favorit", "asli", "baru",
    "rilis", "resmi", "koleksi", "simak", "berikut", "rekomendasi", "daftar", "top", "best", "deretan", "cek",
    "harga", "promo", "diskon", "kolaborasi", "segera", "intip", "bocoran", "rumor", "kini", "inilah", "begini",
    "pria", "wanita", "anak", "sekolah", "kerja", "olahraga", "lari", "basket", "futsal", "gunung", "safety",
    "januari", "februari", "maret", "april", "mei", "juni", "juli", "agustus", "september", "oktober",
    "november", "desember", "jakarta", "bandung", "surabaya", "yogyakarta", "jogja", "bali", "medan", "semarang",
    "tangerang", "bogor", "bekasi", "depok", "malang", "solo", "cibaduyut", "umkm", "ikm", "pengrajin", "local",
    "pride", "made", "in", "dari", "asal", "untuk", "bikin", "jadi", "punya", "hadir", "dengan", "bisa", "mau",
    "sejumlah", "satu", "dua", "tiga", "empat", "lima", "enam", "tujuh", "delapan", "sembilan", "sepuluh",
    "berbagai", "beberapa", "banyak", "para", "semua", "ragam", "aneka", "macam", "jenis", "kumpulan", "hitam",
    "putih", "merah", "biru", "coklat", "murah", "mahal", "mewah", "nyaman", "keren", "lucu", "unik", "trendi",
    "kece", "viral", "hits", "laris", "andalan", "pilihan", "alternatif", "kualitas", "harga", "terlaris",
    "baru", "kekinian", "termurah", "terbaik", "legendaris", "ternama", "terkenal", "sukses", "pemkot", "pemprov",
}


@dataclass
class Verdict:
    route: str  # "top100" | "extra" | "article_verified_local" | "pending" | "reject"
    brand: Brand | None = None
    unknown_name: str | None = None
    reason: str = ""
    evidence: str = ""
    brand_news: bool = False  # brand-level news / sports event without footwear words (goes to Events)


class Verifier:
    def __init__(self, registry: Registry, matcher: BrandMatcher, miner: TextMiner):
        self.registry = registry
        self.matcher = matcher
        self.miner = miner
        self._blocked_names = [b["name"].lower() for b in registry.blocked]

    # ------------------------------------------------------------------ helpers
    def is_blocked_name(self, name: str) -> bool:
        low = name.lower().strip()
        if low in self._blocked_names:
            return True
        for blk in self.registry.blocked:
            for alias in blk.get("aliases", []):
                if low == alias.lower():
                    return True
        return False

    def _route(self, brand: Brand, reason: str) -> Verdict:
        return Verdict("top100" if brand.is_top_100 else "extra", brand=brand, reason=reason)

    # ------------------------------------------------------------------ brand-site products
    def check_brand_site(self, brand: Brand, title: str) -> Verdict:
        """Official store items are the brand's own, unless a multi-brand store lists a blocked brand."""
        ms = self.matcher.mentions(title, context_text=title + " sepatu")
        if ms and ms[0].kind == "blocked":
            return Verdict("reject", reason=f"blocklisted brand in product title: {ms[0].brand_id}")
        return self._route(brand, "official brand site")

    # ------------------------------------------------------------------ news articles
    def check_article(self, title: str, body: str) -> Verdict:
        text = f"{title} {body[:4000]}"
        # Stage 1 + 2: primary brand
        prim = self.matcher.primary(title, body)
        if prim is not None:
            if prim.kind == "blocked":
                return Verdict("reject", reason=f"blocklisted primary brand: {prim.brand_id}")
            if not self.miner.is_footwear_text(text):
                # a tracked local footwear brand in the headline + a race/league, store opening, collab... → Events
                in_title_news = any(m.brand_id == prim.brand_id for m in self.matcher.mentions(title, context_text=text))
                brand = self.registry.get(prim.brand_id)
                if in_title_news and brand is not None and brand_news_type(title, body):
                    v = self._route(brand, f"brand news '{prim.text}'")
                    v.brand_news = True
                    return v
                return Verdict("reject", reason="no footwear context")
            in_title = any(m.brand_id == prim.brand_id for m in self.matcher.mentions(title, context_text=text))
            if not in_title:
                # Brand only found in the body (could be a sidebar/related-links mention): demand a
                # footwear headline and repeated mentions before trusting it.
                hits = sum(1 for m in self.matcher.mentions(body[:6000], context_text=text) if m.brand_id == prim.brand_id)
                if not self.miner.is_footwear_text(title) or hits < 2:
                    return Verdict("reject", reason="brand not in headline")
            if self.miner.is_non_footwear_product(title) and not self.miner.is_footwear_text(body[:800]):
                return Verdict("reject", reason="non-footwear product")
            brand = self.registry.get(prim.brand_id)
            if brand is None:
                return Verdict("reject", reason="unknown brand id")
            return self._route(brand, f"matched '{prim.text}'")
        # Stage 3: unknown brand guardrail
        if not self.miner.is_footwear_text(text):
            return Verdict("reject", reason="no footwear context")
        name = self.detect_unknown_brand(title, body)
        if not name:
            return Verdict("reject", reason="no identifiable brand")
        if self.is_blocked_name(name):
            return Verdict("reject", reason=f"blocklisted brand: {name}")
        sents = [s for s in sentences(f"{title}. {body[:5000]}") if contains_term(s, name)]
        evidence = next((s for s in sents if self.miner.origin_evidence(s)), "")
        foreign = any(self.miner.foreign_evidence(s) for s in sents)
        in_title = contains_term(title, name)
        body_hits = len(re.findall(r"(?<![\w])" + re.escape(name) + r"(?![\w])", body, re.IGNORECASE))
        if evidence and not foreign and in_title and body_hits >= 2:
            return Verdict("article_verified_local", unknown_name=name, reason="explicit Indonesian origin in article",
                           evidence=evidence[:280])
        return Verdict("pending", unknown_name=name,
                       reason="ownership not stated explicitly" if not foreign else "foreign origin signal",
                       evidence=(evidence or (sents[0] if sents else ""))[:280])

    def detect_unknown_brand(self, title: str, body: str) -> str | None:
        for hay in (title, body[:2500]):
            for rx in UNKNOWN_PATTERNS:
                for m in rx.finditer(hay):
                    name = m.group(1).strip(" .,'’-")
                    words = name.split()
                    # trim trailing stopwords ("Kaliva Rilis" -> "Kaliva")
                    while words and words[-1].lower() in NAME_STOP:
                        words.pop()
                    if not words or words[0].lower() in NAME_STOP:
                        continue
                    cand = " ".join(words)
                    if len(cand) < 3 or cand.isdigit():
                        continue
                    if self.matcher.mentions(cand, context_text="sepatu"):
                        continue  # actually a known brand
                    return cand
        return None
