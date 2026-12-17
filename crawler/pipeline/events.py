"""EVENTS (brand events / activations) and brand-wide DEALS → data/brand_news.json.

Several articles about the same event or the same sale (one per city, as regional media love to do) become
one record with bullet points: what, when, where, featured products, partner, deal terms, coverage."""
from __future__ import annotations

import hashlib
import re

from common import days_ago, today_jakarta
from newsintel import EventSighting

EVENT_KEEP_DAYS = 45      # past events stay this long after their end / last article
DEAL_KEEP_DAYS = 21
MERGE_WINDOW_DAYS = 21
MAX_EVENTS = 80
MAX_DEALS = 60
RULES = 4  # records made by older rules are rebuilt from scratch


def _id(*parts: str) -> str:
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:12]


def _deal_rank(note: str | None) -> tuple[int, int]:
    """Best deal wins when articles disagree: biggest % off, then the most detailed note."""
    if not note:
        return (-1, -1)
    pcts = [int(p) for p in re.findall(r"(\d{1,2})%", note)]
    return (max(pcts) if pcts else 0, len(note))


def _merge_key(s: EventSighting) -> tuple[str, str, str]:
    return s.kind, s.brand_id, s.type_code


def _close(a: str | None, b: str | None) -> bool:
    da, db = days_ago(a), days_ago(b)
    return da is None or db is None or abs(da - db) <= MERGE_WINDOW_DAYS


def _title(kind: str, brand: str, type_label: str, partners: list[str], featured: list[str], places: list[str],
           deal: str | None) -> str:
    if kind == "deal":
        what = "sale"
        if deal and "bundle" in deal.lower():
            what = "bundle deal"
        elif deal and "cashback" in deal.lower() and "off" not in deal.lower():
            what = "cashback promo"
        tail = f" · {len(places)} cities" if len(places) > 1 else (f" · {places[0]}" if places else "")
        return f"{brand} {what}{tail}"
    label = type_label.lower()
    if type_label == "Festival":
        return brand + (f" · {places[0]}" if places else "")
    if partners:
        return f"{brand} {label} · {partners[0]}"
    if featured:
        return f"{brand} {label} · {featured[0].replace(brand, '').strip() or featured[0]}"
    if places:
        return f"{brand} {label} · {places[0]}"
    return f"{brand} {label}"


def _bullets(rec: dict) -> list[str]:
    b: list[str] = []
    if rec["kind"] == "deal":
        if rec.get("deal"):
            b.append(f"Deal: {rec['deal']}")
        if rec.get("date_label"):
            b.append(f"Period: {rec['date_label']}")
        if rec.get("places"):
            b.append("Where: " + ", ".join(rec["places"]))
    else:
        what = rec["type_label"]
        if rec.get("partners"):
            what += " with " + ", ".join(rec["partners"])
        b.append(f"What: {what}")
        if rec.get("brands"):
            b.append(f"Local footwear brands ({len(rec['brands'])}): " + ", ".join(rec["brands"]))
        if rec.get("date_label"):
            b.append(f"When: {rec['date_label']}")
        if rec.get("places"):
            b.append("Where: " + ", ".join(rec["places"]))
        if rec.get("deal"):
            b.append(f"Deal: {rec['deal']}")
    if rec.get("featured"):
        b.append("Featured: " + ", ".join(rec["featured"]))
    if rec.get("prices"):
        b.append("Price: " + ", ".join(rec["prices"][:3]))
    pubs = sorted({s["publisher"] for s in rec["sources"] if s.get("publisher")})
    if rec.get("spotted"):
        b.append("Spotted by you" + (f" · also reported by {len(pubs)} source(s)" if len(pubs) > 1 else ""))
    else:
        n = len(rec["sources"])
        b.append(f"Coverage: {n} article{'s' if n != 1 else ''}" + (f" ({', '.join(pubs[:3])})" if pubs else ""))
    return b


def build(sightings: list[EventSighting], previous: dict, *, image_filter=None) -> dict:
    """Merge new sightings with the previous file and return the new brand_news document."""
    groups: list[dict] = []
    prev = (previous.get("events") or []) + (previous.get("deals") or [])
    for rec in prev:  # carry over, re-merged with new sightings below
        if rec.get("rules") != RULES:
            continue
        rec = dict(rec)
        rec["sources"] = list(rec.get("sources") or [])
        groups.append(rec)

    for s in sorted(sightings, key=lambda s: s.published or ""):
        target = None
        for g in groups:
            if (g["kind"], g["brand_id"], g["type_code"]) == _merge_key(s) and _close(g.get("last_seen"), s.published):
                if s.kind == "event" and g.get("start") and s.start and abs((days_ago(g["start"]) or 0) - (days_ago(s.start) or 0)) > 3:
                    continue  # same brand, same kind of event, different dates → another event
                target = g
                break
        if target is None:
            target = {
                "id": _id(s.kind, s.brand_id, s.type_code, s.start or s.published or ""),
                "kind": s.kind, "brand_id": s.brand_id, "brand_name": s.brand_name, "is_top_100": s.is_top_100,
                "type_code": s.type_code, "type_label": s.type_label, "date_label": None, "start": None, "end": None,
                "places": [], "featured": [], "partners": [], "brands": [], "deal": None, "prices": [], "images": [],
                "sources": [], "first_seen": s.published, "last_seen": s.published, "spotted": False,
            }
            groups.append(target)
        if any(src.get("url") == s.url for src in target["sources"]):
            continue
        target["sources"].append({"title": s.title[:180], "publisher": s.publisher, "url": s.url,
                                  "published_at": s.published, "tier": s.tier,
                                  "kind": "spotted" if s.spotted else "news"})
        target["last_seen"] = max(filter(None, [target.get("last_seen"), s.published]), default=None)
        target["first_seen"] = min(filter(None, [target.get("first_seen"), s.published]), default=None)
        if s.date_label and not target.get("date_label"):
            target["date_label"], target["start"], target["end"] = s.date_label, s.start, s.end
        target.setdefault("brands", [])
        for key, vals in (("places", s.places), ("featured", s.featured), ("partners", s.partners),
                          ("prices", s.prices), ("images", s.images), ("brands", s.brands)):
            for v in vals:
                if v and v not in target[key]:
                    target[key].append(v)
        if s.deal and _deal_rank(s.deal) > _deal_rank(target.get("deal")):
            target["deal"] = s.deal
        target["spotted"] = target["spotted"] or s.spotted

    events, deals = [], []
    for g in groups:
        ref = g.get("end") or g.get("last_seen")
        age = days_ago(ref)
        keep = DEAL_KEEP_DAYS if g["kind"] == "deal" else EVENT_KEEP_DAYS
        if age is not None and age > keep:
            continue
        # a record built only from low-quality sources is not shown (same rule as shoe cards)
        if not g.get("spotted") and all(src.get("tier") == "low" for src in g["sources"]):
            continue
        g["places"], g["featured"], g["partners"] = g["places"][:6], g["featured"][:5], g["partners"][:3]
        g["brands"] = (g.get("brands") or [])[:40]
        g["prices"] = g["prices"][:3]
        if image_filter is not None:
            g["images"] = image_filter(g["images"], allow_non_shoe=True)
        g["images"] = g["images"][:4]
        g["title"] = _title(g["kind"], g["brand_name"], g["type_label"], g["partners"], g["featured"], g["places"], g.get("deal"))
        g["bullets"] = _bullets(g)
        upcoming = g.get("start") and (days_ago(g["start"]) or 0) < 0
        g["status"] = "UPCOMING" if upcoming else ("ONGOING" if g.get("end") and (days_ago(g["end"]) or 0) <= 0 else "PAST"
                                                   if g.get("end") and (days_ago(g["end"]) or 0) > 0 else "REPORTED")
        g["sort_date"] = g.get("start") or g.get("last_seen") or today_jakarta().isoformat()
        g["rules"] = RULES
        (deals if g["kind"] == "deal" else events).append(g)
    events.sort(key=lambda g: (g["status"] != "UPCOMING", g["status"] != "ONGOING", -(len(g["sources"]))), reverse=False)
    events.sort(key=lambda g: g["sort_date"], reverse=True)
    deals.sort(key=lambda g: g.get("last_seen") or "", reverse=True)
    return {"events": events[:MAX_EVENTS], "deals": deals[:MAX_DEALS]}


def featured_links(rec: dict, items: list[dict]) -> list[dict]:
    """Featured product names → card ids when the app has a card for them."""
    out = []
    for name in rec.get("featured") or []:
        key = set(re.findall(r"[a-z0-9]+", name.lower()))
        best = None
        for it in items:
            if it.get("brand_id") != rec.get("brand_id"):
                continue
            words = set(re.findall(r"[a-z0-9]+", (it.get("headline") or it.get("model_name") or "").lower()))
            if key and key <= words:
                best = it.get("id")
                break
        out.append({"name": name, "item_id": best})
    return out
