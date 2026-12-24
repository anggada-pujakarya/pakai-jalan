"""Brand registry (Top 100 + verified extras + blocklist) and brand-mention matching."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

from common import CONFIG_DIR, contains_term, load_json, norm
from newsintel import sports_news

# Model-name prefixes that can't be derived mechanically (brief example: "910 Trancetopia FW26")
PREFIX_OVERRIDES = {"910-nineten": "910", "shop-at-blow": "BLOW"}

GENERIC_SUFFIXES = [
    "outdoor gear", "goods co.", "goods co", "safety shoes", "safety footwear", "bootmakers", "bootmaker",
    "shoemaker", "handmade", "footwear", "adventure", "official", "company", "studios", "active",
    "heritage", "sports", "shoes", "sandals", "boots", "indonesia", "safety",
]


@dataclass
class Brand:
    id: str
    name: str
    category: str
    city: str
    status: str
    platform_hint: str
    official_url: str | None
    crawl_endpoints: list[str]
    social_handles: list[str]
    alias_keywords: list[str]
    rss_locale: str
    rank: int | None = None
    is_top_100: bool = False
    short_name: str = ""
    display_prefix: str = ""
    patterns: list[tuple[str, bool]] = field(default_factory=list)  # (alias, strong)
    origin: str | None = None  # "article_verified_local" for brands the crawler discovered itself
    exclude_phrases: list[str] = field(default_factory=list)  # e.g. "del piero" for Piero
    # new brands (found by the crawler or suggested in the app): only footwear stories about the brand itself —
    # its name must sit next to shoe words, never as part of a person, club or event story
    strict: bool = False
    owner_added: bool = False  # suggested in the app and added on the owner's word ("Trust my pick")

    @property
    def tier(self) -> int | None:
        if self.rank is None:
            return None
        return min(5, (self.rank - 1) // 20 + 1)

    @property
    def verified_origin(self) -> str:
        if self.is_top_100:
            return "top_100_verified"
        return self.origin or "verified_watchlist"


def derive_short_name(name: str) -> str:
    base = re.split(r"\s*\(|\s+/\s+", name)[0].strip()
    paren = re.search(r"\(([^)]+)\)", name)
    if base.lower().startswith("sepatu "):
        base = base[7:]
    if paren and base.lower().startswith("the ") and len(paren.group(1)) <= 6:
        return paren.group(1)  # "The Little Things She Needs (TLTSN)" -> TLTSN
    return base


def derive_prefix(short_name: str) -> str:
    """Prefix used in model names: 'Sagara Bootmaker' -> 'Sagara', 'EIGER Adventure' -> 'EIGER'."""
    words = short_name
    changed = True
    while changed:
        changed = False
        low = words.lower()
        for suf in GENERIC_SUFFIXES:
            if low.endswith(" " + suf) and len(words) > len(suf) + 2:
                words = words[: -len(suf)].strip()
                changed = True
                break
    return words or short_name


STRICT_ORIGINS = ("article_verified_local", "owner_suggested")
SHOE_QUALIFIER_RX = re.compile(r"\b(sepatu|shoes?|footwear|sneakers?|sandal|sendal|boots?|kicks)\b", re.I)
# shoe words that are also football/fashion words: not enough on their own next to a new brand's name
STRICT_SKIP_TERMS = {"futsal", "boot", "slides", "heels", "mules", "mary jane", "kets", "wedges"}
# a person or public-figure story around the name ("kata Rafi", "pemain …", "artis …")
PERSON_CUE_RX = re.compile(
    r"\b(kata|ujar|ucap|tutur|mengatakan|menurut|pemain|artis|aktor|aktris|penyanyi|musisi|rapper|selebgram|selebriti|"
    r"influencer|youtuber|presenter|komedian|pelatih|politisi|anggota\s+dprd?|bupati|wali\s*kota|gubernur|menteri|"
    r"istri|suami|anak|ayah|ibunda|pacar|kekasih|menikah|cerai|meninggal|wafat|ditangkap|tersangka|terdakwa|polisi|"
    r"pak|bu|mas|mbak|bapak|sosok|said|says|told)\b", re.I)


def _is_strong_alias(alias: str, short: str) -> bool:
    """Multi-word aliases and footwear-qualified aliases are strong; bare brand words are weak."""
    a = alias.strip()
    if " " not in a and "-" not in a:
        return False
    if norm(a) == norm(short) and len(a.split()) <= 1:
        return False
    return True


class Registry:
    def __init__(self, config_dir: str = CONFIG_DIR):
        top = load_json(os.path.join(config_dir, "brands_top100.json"), {"brands": []})
        extra = load_json(os.path.join(config_dir, "brands_verified_extra.json"), {"brands": []})
        self.blocklist = load_json(os.path.join(config_dir, "blocklist.json"), {})
        self.keywords = load_json(os.path.join(config_dir, "keywords.json"), {})
        self.top100: list[Brand] = [self._mk(b, True) for b in top.get("brands", [])]
        self.extra: list[Brand] = [self._mk(b, False) for b in extra.get("brands", [])]
        self._by_id = {b.id: b for b in self.top100 + self.extra}
        self.blocked: list[dict] = []
        for group in ("audited_disqualified", "foreign_brands"):
            for entry in self.blocklist.get(group, []):
                self.blocked.append({**entry, "group": group})

    @staticmethod
    def _mk(raw: dict, is_top: bool) -> Brand:
        b = Brand(
            id=raw["id"],
            name=raw["name"],
            category=raw.get("category", "Sneakers & Running"),
            city=raw.get("city", "Indonesia"),
            status=raw.get("status", "active"),
            platform_hint=raw.get("platform_hint", "news_only"),
            official_url=raw.get("official_url"),
            crawl_endpoints=list(raw.get("crawl_endpoints") or []),
            social_handles=list(raw.get("social_handles") or []),
            alias_keywords=list(raw.get("alias_keywords") or []),
            rss_locale=raw.get("rss_locale", "id"),
            rank=raw.get("rank") if is_top else None,
            is_top_100=is_top,
            origin=raw.get("origin"),
            exclude_phrases=[p.lower() for p in raw.get("exclude_phrases") or []],
            strict=bool(raw.get("strict")) or raw.get("origin") in STRICT_ORIGINS,
            owner_added=bool(raw.get("owner_added")),
        )
        b.short_name = raw.get("short_name") or derive_short_name(b.name)
        b.display_prefix = raw.get("display_prefix") or PREFIX_OVERRIDES.get(b.id) or derive_prefix(b.short_name)
        seen: set[str] = set()
        pats: list[tuple[str, bool]] = []
        for alias in b.alias_keywords + [b.name, b.short_name]:
            alias = alias.strip()
            if not alias or norm(alias) in seen or "(" in alias:
                continue
            seen.add(norm(alias))
            # a new brand's alias is strong only when it carries a shoe word itself ("Sepatu X", "X Footwear")
            strong = bool(SHOE_QUALIFIER_RX.search(alias)) if b.strict else _is_strong_alias(alias, b.short_name)
            pats.append((alias, strong))
        b.patterns = pats
        return b

    def add(self, raws: list[dict]) -> int:
        """Add brands found by the crawler (discovered.py); ids already tracked are skipped."""
        n = 0
        for raw in raws:
            if raw["id"] in self._by_id:
                continue
            b = self._mk(raw, False)
            self.extra.append(b)
            self._by_id[b.id] = b
            n += 1
        return n

    def apply_ranking(self, ranks: dict[str, int]) -> None:
        """Monthly re-rank (ranking.py): Top 100 membership and ranks come from data/state/top100_ranking.json."""
        if not ranks:
            return
        everyone = self.top100 + self.extra
        for b in everyone:
            r = ranks.get(b.id)
            b.is_top_100 = r is not None
            b.rank = r
        self.top100 = sorted((b for b in everyone if b.is_top_100), key=lambda b: b.rank or 999)
        self.extra = [b for b in everyone if not b.is_top_100]

    def all_brands(self) -> list[Brand]:
        return self.top100 + self.extra

    def get(self, brand_id: str) -> Brand | None:
        return self._by_id.get(brand_id)


@dataclass
class Mention:
    start: int
    end: int
    text: str
    kind: str  # "top100" | "extra" | "blocked"
    brand_id: str  # brand id or blocked name
    strong: bool


class BrandMatcher:
    """Finds verified and blocked brand mentions in text; longest alias wins on overlap."""

    def __init__(self, registry: Registry):
        self.registry = registry
        kw = registry.keywords
        self.footwear_terms: list[str] = kw.get("footwear_context_terms", [])
        self.strict_terms: list[str] = [t for t in self.footwear_terms if t not in STRICT_SKIP_TERMS]
        self._strict_ids = {b.id for b in registry.all_brands() if b.strict}
        entries: list[tuple[str, str, str, bool]] = []  # alias, kind, id, strong
        for b in registry.all_brands():
            kind = "top100" if b.is_top_100 else "extra"
            for alias, strong in b.patterns:
                entries.append((alias, kind, b.id, strong))
        for blk in registry.blocked:
            for alias in blk.get("aliases", [blk["name"]]):
                strong = not blk.get("requires_context", False)
                entries.append((alias, "blocked", blk["name"], strong))
        entries.sort(key=lambda e: -len(e[0]))
        self._entries = [
            (re.compile(r"(?<![\w&])" + re.escape(a) + r"(?![\w&])", re.IGNORECASE), a, k, i, s)
            for a, k, i, s in entries
        ]

    def has_footwear_context(self, text: str) -> bool:
        return any(contains_term(text, t) for t in self.footwear_terms)

    def strict_ok(self, text: str, s: int, e: int) -> bool:
        """New brands: shoe words right around the name (not just somewhere in the article), no person cue
        close by unless a shoe word is right next to the name ("sepatu X"), and not a sports story."""
        window = text[max(0, s - 80): e + 80]
        # shoe words outside the name itself ("Kalcer Footwear" alone says nothing about the story),
        # unless the text literally says "sepatu <brand>"
        around = f"{text[max(0, s - 80): s]} … {text[e: e + 80]}"
        said_shoe = re.match(r"(sepatu|sandal|sendal)\s", text[s:e], re.I)
        if not said_shoe and not any(contains_term(around, t) for t in self.strict_terms):
            return False
        near = text[max(0, s - 40): e + 40]
        if PERSON_CUE_RX.search(near):
            tight = f"{text[max(0, s - 14): s]} … {text[e: e + 14]}"
            if not said_shoe and not SHOE_QUALIFIER_RX.search(tight):
                return False
        return not sports_news(window)

    # surname particles only (not Indonesian "di"/"de"/"la", which are everyday words)
    NAME_PARTICLE = re.compile(r"(?:\b(?:del|della|delle|dos|das|van|von|der|den|bin|binti|mac|mc)\s+)$", re.I)

    def _person_name(self, text: str, s: int, e: int, bid: str) -> bool:
        """'Del Piero', 'van League'…: the alias is a surname, not the brand. Plus per-brand exclusions."""
        before = text[max(0, s - 12): s]
        if self.NAME_PARTICLE.search(before):
            return True
        b = self.registry.get(bid) if hasattr(self, "registry") else None
        if b is not None and b.exclude_phrases:
            window = text[max(0, s - 40): e + 40].lower()
            return any(p in window for p in b.exclude_phrases)
        return False

    def mentions(self, text: str, context_text: str | None = None) -> list[Mention]:
        """All non-overlapping mentions. Weak (bare-word) aliases need footwear context
        either within ±80 chars or anywhere in `context_text` (e.g. the article body)."""
        if not text:
            return []
        taken: list[tuple[int, int]] = []
        found: list[Mention] = []
        global_ctx = self.has_footwear_context(context_text) if context_text else False
        for rx, alias, kind, bid, strong in self._entries:
            for m in rx.finditer(text):
                s, e = m.span()
                if any(not (e <= ts or s >= te) for ts, te in taken):
                    continue
                if self._person_name(text, s, e, bid):
                    continue
                if bid in self._strict_ids and not self.strict_ok(text, s, e):
                    continue
                if not strong:
                    window = text[max(0, s - 80): e + 80]
                    if not (global_ctx or self.has_footwear_context(window)):
                        continue
                taken.append((s, e))
                found.append(Mention(s, e, m.group(0), kind, bid, strong))
        found.sort(key=lambda mm: mm.start)
        return found

    def primary(self, title: str, body: str = "") -> Mention | None:
        """Primary footwear brand of a headline.

        Earliest brand mention in the title wins, so '<local> x <anything>' collabs stay
        local while a foreign brand leading a collab ('Nike x Brand') stays foreign (rejected).
        Falls back to the lead of the body when the title names no brand."""
        ms = self.mentions(title, context_text=f"{title} {body[:1500]}")
        if not ms:
            lead = body[:600]
            ms = self.mentions(lead, context_text=body[:3000])
            if not ms:
                return None
        # Foreign names used only as a comparison ("lebih nyaman dari Nike", "vs Adidas",
        # "mirip Converse") do not make the article about that brand.
        kept: list[Mention] = []
        for m in ms:
            if m.kind == "blocked":
                before = title[max(0, m.start - 28): m.start].lower() if m.start < len(title) else ""
                if COMPARISON_CUE.search(before):
                    continue
            kept.append(m)
        return kept[0] if kept else None


COMPARISON_CUE = re.compile(
    r"(\bvs\.?|\bversus|\bmirip|\bkalahkan|\bsaingi|\btandingi|\brival|\bdari\s*$|\bketimbang|"
    r"\bdaripada|\bsetara|\bala\b|\balternatif|\bpengganti|\bkw\b|\bselain|\bbukan)\s*[\w\s]{0,10}$"
)
