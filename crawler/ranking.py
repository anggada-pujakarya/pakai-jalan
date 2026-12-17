"""Brand activity log + the monthly Top 100 re-rank (every 24th).

Each crawl records, per brand, the news articles, cards and events it saw (with dates). On the 24th the
re-rank scores every tracked brand on the last 90 days and rebuilds the Top 100:

  score = incumbency (old rank #1 = 1.00 ... #100 = 0.01, outsiders 0)  +  0.25 x activity percentile

so a busy brand can climb up to ~25 places in a month and a quiet one slips, while the order you know
stays recognisable. A brand outside the Top 100 gets in when its activity beats a quiet incumbent near
the bottom. Newcomers need real coverage (>= 4 activity points from >= 2 different sources) and at most
MAX_PROMOTIONS join per month. Dropped brands stay tracked (Radar shows every local brand anyway).
Result: data/state/top100_ranking.json, which the registry applies on every crawl.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os

from common import DATA_DIR, load_json

ACTIVITY_PATH = os.path.join(DATA_DIR, "state", "brand_activity.json")
RANKING_PATH = os.path.join(DATA_DIR, "state", "top100_ranking.json")
KEEP_DAYS = 120
WINDOW_DAYS = 90
TOP_N = 100
MAX_PROMOTIONS = 10
MIN_NEWCOMER_POINTS = 4.0
MIN_NEWCOMER_SOURCES = 2
TIER_WEIGHT = {"trusted": 1.0, "normal": 0.7, "low": 0.3}
W_ACTIVITY, W_INCUMBENT = 0.25, 1.0


def _h(url: str) -> str:
    return hashlib.sha1(url.encode("utf-8")).hexdigest()[:12]


def _day(value: str | None, fallback: str) -> str:
    v = (value or "")[:10]
    try:
        dt.date.fromisoformat(v)
        return v
    except ValueError:
        return fallback


class BrandActivity:
    def __init__(self, path: str = ACTIVITY_PATH):
        self.path = path
        self.data: dict[str, dict] = (load_json(path, {}) or {}).get("brands", {})

    def _b(self, bid: str) -> dict:
        return self.data.setdefault(bid, {"a": {}, "i": {}, "e": {}})

    def observe(self, items: list[dict], news: list[dict], today: str) -> None:
        for it in items:
            bid = it.get("brand_id")
            if not bid:
                continue
            b = self._b(bid)
            first = _day(it.get("release_date") or it.get("discovered_at") or it.get("sort_date"), today)
            b["i"].setdefault(it.get("id") or it.get("headline") or "", first)
            for s in it.get("sources") or []:
                url = s.get("url")
                if not url or s.get("kind") not in ("news", "reference", None):
                    continue
                key = _h(url)
                if key not in b["a"]:
                    b["a"][key] = [_day(s.get("published_at"), today), s.get("tier") or "normal",
                                   (s.get("publisher") or "")[:40]]
        for ev in news:
            bid = ev.get("brand_id")
            if bid:
                self._b(bid)["e"].setdefault(ev.get("id") or ev.get("title") or "", _day(ev.get("first_seen"), today))

    def prune(self, today: str) -> None:
        cutoff = (dt.date.fromisoformat(today) - dt.timedelta(days=KEEP_DAYS)).isoformat()
        for b in self.data.values():
            b["a"] = {k: v for k, v in b["a"].items() if v[0] >= cutoff}
            b["i"] = {k: v for k, v in b["i"].items() if v >= cutoff}
            b["e"] = {k: v for k, v in b["e"].items() if v >= cutoff}

    def stats(self, bid: str, today: str, window: int = WINDOW_DAYS) -> dict:
        b = self.data.get(bid) or {"a": {}, "i": {}, "e": {}}
        cutoff = (dt.date.fromisoformat(today) - dt.timedelta(days=window)).isoformat()
        arts = [v for v in b["a"].values() if v[0] >= cutoff]
        items = [v for v in b["i"].values() if v >= cutoff]
        events = [v for v in b["e"].values() if v >= cutoff]
        art_pts = sum(TIER_WEIGHT.get(v[1], 0.7) for v in arts)
        points = art_pts + 1.5 * len(items) + 2.0 * len(events)
        return {"articles": len(arts), "sources": len({v[2] for v in arts if v[2]}) + (1 if items else 0),
                "cards": len(items), "events": len(events), "points": round(points, 2)}

    def save(self, today: str) -> None:
        self.prune(today)
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump({"updated": today, "window_days": WINDOW_DAYS, "brands": dict(sorted(self.data.items()))},
                      fh, ensure_ascii=False, separators=(",", ":"))
            fh.write("\n")


def load_ranking(path: str = RANKING_PATH) -> dict:
    return load_json(path, {}) or {}


def rerank(brands: list, activity: BrandActivity, today: str, previous: dict | None = None) -> dict:
    """brands: registry Brand objects (current Top 100 carry .rank / .is_top_100). Returns the ranking doc."""
    previous = previous or {}
    stats = {b.id: activity.stats(b.id, today) for b in brands}
    pts = sorted(s["points"] for s in stats.values() if s["points"] > 0)  # percentile among active brands
    n = len(pts)

    def pct(p: float) -> float:
        if p <= 0 or n == 0:
            return 0.0
        below = sum(1 for x in pts if x < p)
        return (below + 0.5) / n

    scored = []
    for b in brands:
        s = stats[b.id]
        inc = (1.0 - (b.rank - 1) / TOP_N) if b.is_top_100 and b.rank else 0.0
        score = W_ACTIVITY * pct(s["points"]) + W_INCUMBENT * inc
        eligible = b.is_top_100 or (s["points"] >= MIN_NEWCOMER_POINTS and s["sources"] >= MIN_NEWCOMER_SOURCES
                                    and b.status != "legacy")
        scored.append((score, s["points"], b, eligible))
    scored.sort(key=lambda x: (-x[0], -x[1], x[2].rank or 999, x[2].id))
    chosen, promoted = [], []
    for score, points, b, eligible in scored:
        if len(chosen) >= TOP_N:
            break
        if not eligible:
            continue
        if not b.is_top_100:
            if len(promoted) >= MAX_PROMOTIONS:
                continue
            promoted.append(b)
        chosen.append((score, points, b))
    # if newcomers were capped, fill with the best remaining incumbents
    if len(chosen) < TOP_N:
        have = {b.id for _, _, b in chosen}
        for score, points, b, eligible in scored:
            if len(chosen) >= TOP_N:
                break
            if b.is_top_100 and b.id not in have:
                chosen.append((score, points, b))
        chosen.sort(key=lambda x: (-x[0], -x[1], x[2].rank or 999))
    ranks = {b.id: i + 1 for i, (_, _, b) in enumerate(chosen)}
    old = {b.id: b.rank for b in brands if b.is_top_100 and b.rank}
    demoted = [{"id": bid, "name": next(b.name for b in brands if b.id == bid), "old_rank": r}
               for bid, r in sorted(old.items(), key=lambda x: x[1]) if bid not in ranks]
    return {
        "month": today[:7],
        "generated_at": today,
        "method": "previous rank (1.00 for #1 ... 0.01 for #100) + 0.25 x 90-day activity percentile; "
                  "newcomers need >= 4 points from >= 2 sources; "
                  f"max {MAX_PROMOTIONS} new brands per month",
        "ranks": ranks,
        "previous_ranks": old,
        "promoted": [{"id": b.id, "name": b.name, "rank": ranks[b.id], **stats[b.id]} for b in promoted if b.id in ranks],
        "demoted": demoted,
        "scores": {b.id: {"score": round(score, 4), **stats[b.id]} for score, _, b in chosen},
        "history": (previous.get("history") or [])[-11:] + [{"month": today[:7], "promoted": [b.id for b in promoted],
                                                             "demoted": [d["id"] for d in demoted]}],
    }


def save_ranking(doc: dict, path: str = RANKING_PATH) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
