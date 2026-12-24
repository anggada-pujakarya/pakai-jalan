"""Builds the final JSON artifacts: feed.json, other_local.json, brands_index.json,
pending_review.json and meta.json — plus strict validation used by CI."""
from __future__ import annotations

import os
import shutil
from datetime import date

from common import ASSETS_DATA_DIR, DATA_DIR, days_ago, load_json, now_utc_iso, save_json, slugify, today_jakarta
from pipeline.scorer import W_RECENCY, recency_factor

SCHEMA_VERSION = "1.1.0"
FEED_CAP = 150
MAX_SITE_ONLY_PER_BRAND = 3
OTHER_RECENT_CAP = 3          # legacy sections, kept for older app versions
OTHER_ANTICIPATED_CAP = 5
OTHER_LIST_CAP = 100          # Other Local: 10 pages x 10 cards
OTHER_PER_BRAND = 8           # spread the 100 slots across brands
OTHER_SITE_ONLY_PER_BRAND = 6
CARRY_OVER_DAYS = 14
OTHER_CARRY_OVER_DAYS = 60    # Other Local keeps a longer memory so it can fill 100 cards
CARRY_OVER_CAP = 160

STATUSES = {"CONFIRMED_RELEASE", "RUMOR"}
TAGS = {"RELEASED", "RUMOR", "PROMO"}
RULES_VERSION = 2  # 2 = store memory + shoe-only gate (Dec 2026); older cards are re-checked or dropped
CATEGORIES = {
    "Formal/Dress", "Sneakers & Running", "Sandal", "Outdoor & Mountain",
    "Safety Shoes", "Football & Futsal", "Basketball",
}
REQUIRED_FIELDS = [
    "id", "brand_id", "brand_name", "brand_rank", "brand_city", "is_top_100", "verified_origin", "category",
    "model_name", "status", "release_date", "rumor_date", "summary", "images", "materials", "sizes_available",
    "price_idr", "metrics", "official_url", "sources", "last_updated",
]


def item_tag(status: str | None, promo: bool) -> str:
    """One tag per card: PROMO (discount/sale seen recently) > RUMOR > RELEASED."""
    if promo:
        return "PROMO"
    return "RUMOR" if status == "RUMOR" else "RELEASED"


HEADLINE_STOP = {  # marketplace descriptors: the headline ends where these start
    "sepatu", "shoes", "shoe", "sneakers", "sneaker", "lifestyle", "running", "men", "women", "mens", "womens",
    "pria", "wanita", "unisex", "flatshoes", "original", "alat", "basketball", "football",
    "futsal", "sandal", "sandals", "genuine", "leather",
}
HEADLINE_DROP = {"defect", "factory", "kids", "anak", "sale", "broken", "size", "new", "colors", "colour", "color", "edition",
                 "pre-order", "preorder", "po", "online", "exclusive"}
COLOR_MODIFIERS = {"cotton", "light", "dark", "triple", "all", "off", "soft", "pastel", "neon", "deep", "bright",
                   "pale", "mint", "dusty", "core", "cloud", "flare", "mono", "putih", "hitam", "abu", "biru",
                   "merah", "hijau", "coklat", "cokelat", "krem", "tua", "muda"}


def is_sentence_like(name: str, strict: bool = False) -> bool:
    """A news title used as a name ('Bukan cuma soal desain, Ardiles uji ...')."""
    punct = "," in name or "?" in name or ": " in name or "!" in name
    return punct or (strict and len(name.split()) > 8)


def clean_headline(model_name: str, brand_prefix: str, color_words: set[str] | frozenset[str] = frozenset(),
                   brand_names: tuple[str, ...] = ()) -> str:
    """Brand + shoe model only: drops separators, SKU numbers, colourways, marketplace words and
    shouting caps. 'MILLS DYNAPLATE RUSH M2 FL COTTON PINK/FLARE PEACH/WHITE 9106706' -> 'MILLS Dynaplate Rush M2 FL'"""
    import re

    colors = set(color_words) | COLOR_MODIFIERS
    prefix = (brand_prefix or "").strip()
    s = re.sub(r"\s+", " ", model_name or "").strip()
    if prefix and not s.lower().startswith(prefix.lower()):
        s = f"{prefix} {s}"
    body = s[len(prefix):].strip() if prefix else s
    # the brand's long name repeated after the prefix: 'TLTSN The Little Things She Needs - AGATHA'
    for name in sorted({re.split(r"\s*\(|\s+/\s+", n)[0].strip() for n in brand_names if n} | {prefix}, key=len, reverse=True):
        if name and body.lower().startswith(name.lower() + " ") or body.lower() == name.lower():
            body = body[len(name):].strip()
    body = re.sub(r"\bflats?\s*shoes\b|\bflatshoes\b", " ", body, flags=re.I)
    body = re.sub(r"\[.*?(\]|$)|\(.*?(\)|$)", " ", body)          # [ SIZE 42 ], (LC), (Broken Size SALE)
    if " - " in body or body.startswith("- "):
        head, _, tail = body.partition("-") if body.startswith("- ") else body.partition(" - ")
        words = [w for w in head.split() if w.lower() not in HEADLINE_DROP and w.lower() != prefix.lower()]
        collab = any(w.lower() == "x" for w in words)
        body = f"{head} {tail}" if collab or len(words) <= 1 else head
    tokens = body.split()
    out: list[str] = []
    for i, t in enumerate(tokens):
        low = t.lower().strip(",.'\"")
        if "/" in t and i >= 1:
            break                                                    # colourway BLACK/WHITE
        if low in HEADLINE_STOP and len(out) >= 1:
            break
        if low == "in" and len(out) >= 1:
            break                                                    # "M43 in Vachetta Oil ..."
        if low in HEADLINE_DROP or (prefix and low == prefix.lower() and not out):
            continue
        if re.fullmatch(r"\d{5,}", t):
            continue                                                 # SKU / article number
        out.append(t)
    while len(out) > 1 and out[-1].lower().strip(",") in colors:
        out.pop()                                                    # trailing colourway
    if len(out) > 2 and re.fullmatch(r"\d{3,4}", out[-1]) and re.fullmatch(r"[A-Z]{3,6}", out[-2]):
        out = out[:-2]                                               # store code like 'MINNIK 0027'
    if len(out) > 1 and re.fullmatch(r"[A-Z]{1,4}\d{4,}[A-Z0-9-]*", out[-1]):
        out.pop()                                                    # trailing code like LTT1719 (only if a name is left)
    body = " ".join(out).strip(" -–|:")
    letters = [c for c in body if c.isalpha()]
    if letters and sum(c.isupper() for c in letters) / len(letters) > 0.8 and len(letters) > 4:
        def fix(w: str) -> str:
            if any(ch.isdigit() for ch in w) or (len(w) <= 2 and w.isalpha()):
                return w  # M2, FL, X
            lead = len(w) - len(w.lstrip("'\"([-"))
            return w[:lead] + w[lead:].capitalize()
        body = " ".join(fix(w) for w in body.split())
    return re.sub(r"\s+", " ", f"{prefix} {body}".strip())


def item_year(*dates: str | None) -> str:
    for d in dates:
        if d and len(d) >= 4 and d[-4:].isdigit() and not d[:4].isdigit():
            return d[-4:]  # "Feb 2026"
        if d and d[:4].isdigit():
            return d[:4]
    return str(today_jakarta().year)


def make_item_id(brand_id: str, model_name: str, year: str, taken: set[str]) -> str:
    base = slugify(model_name, 70)
    brand_slug = brand_id.split("-")[0]
    if not base.startswith(brand_slug):
        base = f"{brand_id}-{base}"
    iid = f"{base}-{year}"
    n = 2
    while iid in taken:
        iid = f"{base}-{year}-{n}"
        n += 1
    taken.add(iid)
    return iid


def sort_key_date(item: dict) -> str:
    rd = item.get("release_date")
    if rd and len(rd) == 10 and rd <= today_jakarta().isoformat():
        return rd
    return item.get("sort_date") or item.get("discovered_at") or ""


def refresh_recency(item: dict) -> dict:
    """Recompute the recency part of the hot score for carried-over items."""
    m = item.get("metrics") or {}
    old_rf = float(m.get("recency_factor", 0.0))
    new_rf = recency_factor(days_ago(item.get("sort_date")))
    hot = float(m.get("hot_score", 0.0)) - W_RECENCY * old_rf + W_RECENCY * new_rf
    m["recency_factor"] = new_rf
    m["hot_score"] = round(max(0.0, min(100.0, hot)), 1)
    item["metrics"] = m
    return item


def carry_over(new_items: list[dict], previous: list[dict], degraded: bool,
               seen_urls: set[str] | None = None) -> list[dict]:
    """Keep recently-covered news items that this run's RSS window happened to miss.

    Skipped: brand-site-only items (stores are re-crawled every run), items re-found under a new
    id, and items whose sources were seen again this run (re-processed → current rules decide)."""
    have = {i["id"] for i in new_items}
    covered = {s.get("url") for i in new_items for s in i.get("sources") or []}
    seen = (seen_urls or set()) | covered
    out = []
    for it in previous:
        if it.get("id") in have:
            continue
        urls = [s.get("url") for s in it.get("sources") or [] if s.get("kind", "news") == "news"]
        store_urls = [s.get("url") for s in it.get("sources") or [] if s.get("kind") == "official"]
        if not urls:
            # store-only card: a sitemap store is read once per new product, so keep it for the release window
            # (or the promo window). Cards made by the old rules (edit dates as release dates) are not kept.
            if it.get("rules", 1) < RULES_VERSION or not store_urls or any(u in seen for u in store_urls):
                continue
            promo_only = it.get("tag") == "PROMO" and not it.get("release_date")
            age = days_ago(it.get("discovered_at") if promo_only else it.get("release_date"))
            if age is not None and age <= (14 if promo_only else 60):
                out.append(refresh_recency(dict(it)))
            continue
        if any(u in seen for u in urls):
            continue
        age = days_ago(it.get("sort_date"))
        limit = OTHER_CARRY_OVER_DAYS if not it.get("is_top_100") else CARRY_OVER_DAYS
        if degraded:
            limit = max(limit, 45)
        if age is not None and age <= limit:
            out.append(refresh_recency(dict(it)))
        if len(out) >= CARRY_OVER_CAP:
            break
    return out


def cap_site_only(items: list[dict]) -> list[dict]:
    """At most N brand-site-only (no news) cards per brand so stores don't flood the radar."""
    per_brand: dict[str, int] = {}
    out = []
    for it in items:
        if (it.get("metrics") or {}).get("article_count", 0) == 0:
            n = per_brand.get(it["brand_id"], 0)
            if n >= MAX_SITE_ONLY_PER_BRAND:
                continue
            per_brand[it["brand_id"]] = n + 1
        out.append(it)
    return out


def build_feed(items: list[dict], generated_at: str) -> dict:
    top = [i for i in items if i.get("is_top_100")]
    top.sort(key=lambda i: (-(i["metrics"]["hot_score"]), -(i["metrics"]["article_count"]), i["id"]))
    top = cap_site_only(top)[:FEED_CAP]
    return {"schema_version": SCHEMA_VERSION, "generated_at": generated_at, "count": len(top), "items": top}


def select_other_local(items: list[dict]) -> tuple[list[dict], list[dict]]:
    pool = [i for i in items if not i.get("is_top_100")]
    today = today_jakarta().isoformat()

    def upcoming(i: dict) -> bool:
        rd = i.get("release_date")
        return bool(rd and len(rd) == 10 and rd > today)

    # "Most recent" = already-out news/releases; upcoming drops belong to "most anticipated"
    released = [i for i in pool if not upcoming(i)]
    by_date = sorted(released, key=lambda i: (sort_key_date(i), i["metrics"]["hot_score"]), reverse=True)
    recent = diversify(by_date, OTHER_RECENT_CAP, per_brand=1)
    recent_ids = {i["id"] for i in recent}
    allow_overlap = len(pool) < 8

    eligible = [i for i in pool if allow_overlap or i["id"] not in recent_ids]
    rumors = [dict(i) for i in eligible if i.get("status") == "RUMOR" or upcoming(i)]
    for r in rumors:
        r["anticipation_label"] = "Upcoming drop" if upcoming(r) else "Rumor"
    rumors.sort(key=lambda i: -i["metrics"]["hot_score"])
    anticipated = diversify(rumors, OTHER_ANTICIPATED_CAP, per_brand=2)
    if len(anticipated) < OTHER_ANTICIPATED_CAP:
        used = {i["id"] for i in anticipated}
        fillers = [dict(i) for i in eligible if i["id"] not in used]
        fillers.sort(key=lambda i: (-i["metrics"]["hot_score"], sort_key_date(i)), reverse=False)
        for f in diversify(fillers, OTHER_ANTICIPATED_CAP - len(anticipated), per_brand=2,
                           seed_counts=_brand_counts(anticipated)):
            f["anticipation_label"] = "Buzz pick (no rumor yet)"
            anticipated.append(f)
    return recent[:OTHER_RECENT_CAP], anticipated[:OTHER_ANTICIPATED_CAP]


def _brand_counts(items: list[dict]) -> dict[str, int]:
    out: dict[str, int] = {}
    for i in items:
        out[i["brand_id"]] = out.get(i["brand_id"], 0) + 1
    return out


def diversify(items: list[dict], cap: int, per_brand: int, seed_counts: dict[str, int] | None = None) -> list[dict]:
    """Keep the given order but allow at most `per_brand` cards per brand; if that leaves
    empty slots (few brands in the pool), fill them in the original order."""
    counts = dict(seed_counts or {})
    picked: list[dict] = []
    for it in items:
        if len(picked) >= cap:
            break
        if counts.get(it["brand_id"], 0) < per_brand:
            picked.append(it)
            counts[it["brand_id"]] = counts.get(it["brand_id"], 0) + 1
    if len(picked) < cap:
        ids = {i["id"] for i in picked}
        for it in items:
            if len(picked) >= cap:
                break
            if it["id"] not in ids:
                picked.append(it)
                ids.add(it["id"])
    return picked


def other_rank_score(item: dict) -> float:
    """Most searched + newest, equally weighted (0-100)."""
    m = item.get("metrics") or {}
    search = float(m.get("searchability_score") or 0.0)
    newest = 100.0 * recency_factor(days_ago(sort_key_date(item)))
    return round(0.5 * search + 0.5 * newest, 2)


def select_other_list(items: list[dict]) -> list[dict]:
    pool = [dict(i) for i in items if not i.get("is_top_100")]
    per_brand_site: dict[str, int] = {}
    kept = []
    for it in sorted(pool, key=lambda i: -other_rank_score(i)):
        if (it.get("metrics") or {}).get("article_count", 0) == 0:
            n = per_brand_site.get(it["brand_id"], 0)
            if n >= OTHER_SITE_ONLY_PER_BRAND:
                continue
            per_brand_site[it["brand_id"]] = n + 1
        it["other_score"] = other_rank_score(it)
        kept.append(it)
    return diversify(kept, OTHER_LIST_CAP, per_brand=OTHER_PER_BRAND)


def build_other_local(items: list[dict], generated_at: str) -> dict:
    recent, anticipated = select_other_local(items)
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": generated_at,
        "caps": {"most_recent": OTHER_RECENT_CAP, "most_anticipated": OTHER_ANTICIPATED_CAP, "items": OTHER_LIST_CAP},
        "items": select_other_list(items),
        "most_recent": recent,
        "most_anticipated": anticipated,
    }


def instagram_url(handle: str | None) -> str | None:
    if not handle:
        return None
    h = handle.strip().lstrip("@")
    return f"https://www.instagram.com/{h}" if h and " " not in h else None


def build_brands_index(registry, items: list[dict], generated_at: str, logos: dict[str, str] | None = None,
                       ranking: dict | None = None) -> dict:
    from assets import load_logo_manifest, logo_url_for

    logos = logos or {}
    manifest = load_logo_manifest()
    prev = load_json(os.path.join(DATA_DIR, "brands_index.json"), {}) or {}
    prev_logos = {b.get("id"): b.get("logo_url") for b in prev.get("brands", []) + prev.get("extra_brands", [])
                  if b.get("logo_url")}
    counts: dict[str, dict[str, int]] = {}
    for it in items:
        c = counts.setdefault(it["brand_id"], {"releases": 0, "rumors": 0})
        c["releases" if it["status"] == "CONFIRMED_RELEASE" else "rumors"] += 1
    ranking = ranking or {}
    prev_ranks = ranking.get("previous_ranks") or {}
    promoted = {p["id"] for p in ranking.get("promoted") or []}
    brands = []
    for b in registry.top100:
        c = counts.get(b.id, {"releases": 0, "rumors": 0})
        brands.append({
            "rank": b.rank,
            "tier": b.tier,
            "id": b.id,
            "name": b.name,
            "short_name": b.short_name,
            "category": b.category,
            "city": b.city,
            "status": b.status,
            "official_url": b.official_url,
            "instagram_url": instagram_url(b.social_handles[0] if b.social_handles else None),
            # repo-hosted square logo (manual first, then normalised crawled) → crawled URL → previous
            "logo_url": logo_url_for(b.id, manifest) or logos.get(b.id) or prev_logos.get(b.id),
            "social_handles": b.social_handles,
            "tracked_releases": c["releases"],
            "tracked_rumors": c["rumors"],
            "previous_rank": prev_ranks.get(b.id),
            "new_in_top100": b.id in promoted,
        })
    # verified brands outside the Top 100 (Other Local): for the app's brand picker (Spotted, suggestions)
    extra = [{"id": b.id, "name": b.short_name, "city": b.city, "category": b.category, "official_url": b.official_url,
              "discovered": b.origin in ("article_verified_local", "owner_suggested"),
              "suggested": b.origin == "owner_suggested", "owner_added": b.owner_added,
              "logo_url": logo_url_for(b.id, manifest) or logos.get(b.id) or prev_logos.get(b.id)}
             for b in sorted(registry.extra, key=lambda b: b.short_name.lower())]
    out = {"schema_version": SCHEMA_VERSION, "generated_at": generated_at, "count": len(brands), "brands": brands,
           "extra_brands": extra}
    if ranking.get("ranks"):
        out["top100_update"] = {
            "month": ranking.get("month"), "date": ranking.get("generated_at"),
            "promoted": [{"id": p["id"], "name": p["name"], "rank": p["rank"]} for p in ranking.get("promoted") or []],
            "demoted": [{"id": d["id"], "name": d["name"], "old_rank": d["old_rank"]} for d in ranking.get("demoted") or []],
        }
    return out


def write_outputs(feed: dict, other: dict, brands: dict, pending: dict, meta: dict, sync_assets: bool = False,
                  brand_news: dict | None = None) -> None:
    save_json(os.path.join(DATA_DIR, "feed.json"), feed)
    if brand_news is not None:
        save_json(os.path.join(DATA_DIR, "brand_news.json"), brand_news)
    save_json(os.path.join(DATA_DIR, "other_local.json"), other)
    save_json(os.path.join(DATA_DIR, "brands_index.json"), brands)
    save_json(os.path.join(DATA_DIR, "pending_review.json"), pending)
    save_json(os.path.join(DATA_DIR, "meta.json"), meta)
    # GET IT BIG reference (big-size brand guide), edited in crawler/config/bigsize_index.json
    guide = load_json(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config",
                                   "bigsize_index.json"), None)
    if guide:
        save_json(os.path.join(DATA_DIR, "bigsize_index.json"), guide)
    if sync_assets:
        sync_to_assets()


def sync_to_assets() -> None:
    os.makedirs(ASSETS_DATA_DIR, exist_ok=True)
    for name in ("feed.json", "other_local.json", "brands_index.json", "meta.json", "brand_news.json", "bigsize_index.json", "archive.json"):
        src = os.path.join(DATA_DIR, name)
        if os.path.exists(src):
            shutil.copyfile(src, os.path.join(ASSETS_DATA_DIR, name))


def load_previous() -> tuple[list[dict], list[dict]]:
    feed = load_json(os.path.join(DATA_DIR, "feed.json"), {}) or {}
    other = load_json(os.path.join(DATA_DIR, "other_local.json"), {}) or {}
    seen: set[str] = set()
    prev_other = []
    for it in (other.get("items") or []) + (other.get("most_recent") or []) + (other.get("most_anticipated") or []):
        if it.get("id") not in seen:
            seen.add(it.get("id"))
            prev_other.append(it)
    return list(feed.get("items") or []), prev_other


# ---------------------------------------------------------------------------- validation
def _validate_item(it: dict, where: str, verifier=None) -> list[str]:
    errs = []
    for f in REQUIRED_FIELDS:
        if f not in it:
            errs.append(f"{where}: {it.get('id')} missing '{f}'")
    if it.get("status") not in STATUSES:
        errs.append(f"{where}: {it.get('id')} bad status {it.get('status')}")
    if it.get("category") not in CATEGORIES:
        errs.append(f"{where}: {it.get('id')} bad category {it.get('category')}")
    if not isinstance(it.get("images"), list) or len(it.get("images") or []) > 3:
        errs.append(f"{where}: {it.get('id')} images must be a list of at most 3")
    if not isinstance(it.get("materials"), list):
        errs.append(f"{where}: {it.get('id')} materials must be a list")
    m = it.get("metrics") or {}
    for k in ("article_count", "unique_publishers", "share_of_voice_score", "searchability_score", "hot_score"):
        if k not in m:
            errs.append(f"{where}: {it.get('id')} metrics missing {k}")
    hs = m.get("hot_score", 0)
    if not (0 <= float(hs) <= 100):
        errs.append(f"{where}: {it.get('id')} hot_score out of range")
    if verifier is not None:
        name = f"{it.get('brand_name', '')}"
        if verifier.is_blocked_name(name):
            errs.append(f"{where}: {it.get('id')} blocklisted brand '{name}'")
        ms = verifier.matcher.mentions(it.get("model_name", ""), context_text="sepatu")
        if ms and ms[0].kind == "blocked":
            errs.append(f"{where}: {it.get('id')} model led by blocklisted brand '{ms[0].brand_id}'")
    return errs


def validate_outputs(feed: dict, other: dict, registry=None, verifier=None) -> list[str]:
    errs: list[str] = []
    items = feed.get("items")
    if not isinstance(items, list):
        return ["feed.json: 'items' must be a list"]
    ids = [i.get("id") for i in items]
    if len(ids) != len(set(ids)):
        errs.append("feed.json: duplicate ids")
    top_ids = {b.id for b in registry.top100} if registry is not None else None
    for it in items:
        errs += _validate_item(it, "feed.json", verifier)
        if not it.get("is_top_100"):
            errs.append(f"feed.json: {it.get('id')} is not a Top 100 item")
        if top_ids is not None and it.get("brand_id") not in top_ids:
            errs.append(f"feed.json: {it.get('id')} brand {it.get('brand_id')} not in Top 100 registry")
    recent = other.get("most_recent")
    anticipated = other.get("most_anticipated")
    if not isinstance(recent, list) or not isinstance(anticipated, list):
        return errs + ["other_local.json: most_recent/most_anticipated must be lists"]
    if len(recent) > OTHER_RECENT_CAP:
        errs.append(f"other_local.json: most_recent has {len(recent)} > {OTHER_RECENT_CAP}")
    if len(anticipated) > OTHER_ANTICIPATED_CAP:
        errs.append(f"other_local.json: most_anticipated has {len(anticipated)} > {OTHER_ANTICIPATED_CAP}")
    extra_ids = {b.id for b in registry.extra} if registry is not None else None
    listed = other.get("items") or []
    if len(listed) > OTHER_LIST_CAP:
        errs.append(f"other_local.json: items has {len(listed)} > {OTHER_LIST_CAP}")
    if len({i.get("id") for i in listed}) != len(listed):
        errs.append("other_local.json: duplicate ids in items")
    for it in items + listed:
        if it.get("tag") is not None and it.get("tag") not in TAGS:
            errs.append(f"{it.get('id')}: bad tag {it.get('tag')}")
    for it in recent + anticipated + listed:
        errs += _validate_item(it, "other_local.json", verifier)
        if it.get("is_top_100"):
            errs.append(f"other_local.json: {it.get('id')} is a Top 100 item")
        origin = it.get("verified_origin")
        if origin not in ("verified_watchlist", "article_verified_local", "owner_suggested"):
            errs.append(f"other_local.json: {it.get('id')} bad verified_origin {origin}")
        if origin == "verified_watchlist" and extra_ids is not None and it.get("brand_id") not in extra_ids:
            errs.append(f"other_local.json: {it.get('id')} not on the verified watchlist")
    return errs


def today_iso() -> str:
    return today_jakarta().isoformat()


def is_future(iso: str | None) -> bool:
    try:
        return bool(iso) and len(iso) == 10 and date.fromisoformat(iso) > today_jakarta()
    except ValueError:
        return False


__all__ = [
    "build_feed", "build_other_local", "build_brands_index", "write_outputs", "validate_outputs",
    "make_item_id", "item_year", "carry_over", "load_previous", "sync_to_assets", "now_utc_iso", "today_iso",
]
