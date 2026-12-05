"""Builds the final JSON artifacts: feed.json, other_local.json, brands_index.json,
pending_review.json and meta.json — plus strict validation used by CI."""
from __future__ import annotations

import os
import shutil
from datetime import date

from common import ASSETS_DATA_DIR, DATA_DIR, days_ago, load_json, now_utc_iso, save_json, slugify, today_jakarta
from pipeline.scorer import W_RECENCY, recency_factor

SCHEMA_VERSION = "1.0.0"
FEED_CAP = 150
MAX_SITE_ONLY_PER_BRAND = 3
OTHER_RECENT_CAP = 3
OTHER_ANTICIPATED_CAP = 5
CARRY_OVER_DAYS = 14
CARRY_OVER_CAP = 40

STATUSES = {"CONFIRMED_RELEASE", "RUMOR"}
CATEGORIES = {
    "Formal/Dress", "Sneakers & Running", "Sandal", "Outdoor & Mountain",
    "Safety Shoes", "Football & Futsal", "Basketball",
}
REQUIRED_FIELDS = [
    "id", "brand_id", "brand_name", "brand_rank", "brand_city", "is_top_100", "verified_origin", "category",
    "model_name", "status", "release_date", "rumor_date", "summary", "images", "materials", "sizes_available",
    "price_idr", "metrics", "official_url", "sources", "last_updated",
]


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
        if not urls or any(u in seen for u in urls):
            continue
        age = days_ago(it.get("sort_date"))
        limit = 45 if degraded else CARRY_OVER_DAYS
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


def build_other_local(items: list[dict], generated_at: str) -> dict:
    recent, anticipated = select_other_local(items)
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": generated_at,
        "caps": {"most_recent": OTHER_RECENT_CAP, "most_anticipated": OTHER_ANTICIPATED_CAP},
        "most_recent": recent,
        "most_anticipated": anticipated,
    }


def instagram_url(handle: str | None) -> str | None:
    if not handle:
        return None
    h = handle.strip().lstrip("@")
    return f"https://www.instagram.com/{h}" if h and " " not in h else None


def build_brands_index(registry, items: list[dict], generated_at: str, logos: dict[str, str] | None = None) -> dict:
    from assets import load_logo_manifest, logo_url_for

    logos = logos or {}
    manifest = load_logo_manifest()
    prev = load_json(os.path.join(DATA_DIR, "brands_index.json"), {}) or {}
    prev_logos = {b.get("id"): b.get("logo_url") for b in prev.get("brands", []) if b.get("logo_url")}
    counts: dict[str, dict[str, int]] = {}
    for it in items:
        c = counts.setdefault(it["brand_id"], {"releases": 0, "rumors": 0})
        c["releases" if it["status"] == "CONFIRMED_RELEASE" else "rumors"] += 1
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
        })
    return {"schema_version": SCHEMA_VERSION, "generated_at": generated_at, "count": len(brands), "brands": brands}


def write_outputs(feed: dict, other: dict, brands: dict, pending: dict, meta: dict, sync_assets: bool = False) -> None:
    save_json(os.path.join(DATA_DIR, "feed.json"), feed)
    save_json(os.path.join(DATA_DIR, "other_local.json"), other)
    save_json(os.path.join(DATA_DIR, "brands_index.json"), brands)
    save_json(os.path.join(DATA_DIR, "pending_review.json"), pending)
    save_json(os.path.join(DATA_DIR, "meta.json"), meta)
    if sync_assets:
        sync_to_assets()


def sync_to_assets() -> None:
    os.makedirs(ASSETS_DATA_DIR, exist_ok=True)
    for name in ("feed.json", "other_local.json", "brands_index.json", "meta.json"):
        src = os.path.join(DATA_DIR, name)
        if os.path.exists(src):
            shutil.copyfile(src, os.path.join(ASSETS_DATA_DIR, name))


def load_previous() -> tuple[list[dict], list[dict]]:
    feed = load_json(os.path.join(DATA_DIR, "feed.json"), {}) or {}
    other = load_json(os.path.join(DATA_DIR, "other_local.json"), {}) or {}
    prev_other = (other.get("most_recent") or []) + (other.get("most_anticipated") or [])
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
    for it in recent + anticipated:
        errs += _validate_item(it, "other_local.json", verifier)
        if it.get("is_top_100"):
            errs.append(f"other_local.json: {it.get('id')} is a Top 100 item")
        origin = it.get("verified_origin")
        if origin not in ("verified_watchlist", "article_verified_local"):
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
