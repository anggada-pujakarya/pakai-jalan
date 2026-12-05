"""Hot-product & anticipation scoring (0–100).

composite = article_count (35) + share_of_voice (30) + searchability (20) + recency (15)
"""
from __future__ import annotations

from datetime import date

from common import days_ago, today_jakarta

W_ARTICLES = 35.0
W_SOV = 30.0
W_SEARCH = 20.0
W_RECENCY = 15.0


def recency_factor(days: int | None) -> float:
    if days is None:
        return 0.15
    if days < 0:  # upcoming drop
        return 1.0
    if days <= 14:
        return 1.0
    if days <= 30:
        return 0.7
    if days <= 60:
        return 0.4
    return 0.15


def article_count_score(unique_publishers: int) -> float:
    return min(unique_publishers / 8.0, 1.0) * W_ARTICLES


def share_of_voice(unique_publishers: int, max_publishers_in_feed: int, brand_site: bool,
                   mentions_7d: int, mentions_30d: int) -> float:
    """0–100: distinct outlets (absolute + relative to the busiest item), brand-site confirmation,
    and 7-day vs 30-day mention velocity."""
    outlets_abs = min(unique_publishers / 6.0, 1.0)
    outlets_rel = (unique_publishers / max_publishers_in_feed) if max_publishers_in_feed > 0 else 0.0
    velocity = (mentions_7d / mentions_30d) if mentions_30d > 0 else 0.0
    score = 45 * outlets_abs + 15 * outlets_rel + 20 * (1.0 if brand_site else 0.0) + 20 * velocity
    return round(min(score, 100.0), 1)


def searchability(suggest_score: float, density: float) -> float:
    """0–100 from Google Suggest match (60%) + exact-model headline density (40%)."""
    return round(min(100.0, 60 * max(0.0, min(suggest_score, 1.0)) + 40 * max(0.0, min(density, 1.0))), 1)


def composite(unique_publishers: int, sov: float, search: float, days: int | None) -> tuple[float, float, float]:
    acs = article_count_score(unique_publishers)
    rf = recency_factor(days)
    hot = acs + W_SOV * sov / 100.0 + W_SEARCH * search / 100.0 + W_RECENCY * rf
    return round(min(hot, 100.0), 1), round(acs, 1), rf


def best_reference_date(release_date: str | None, rumor_date: str | None, latest_source: str | None,
                        discovered_at: str | None) -> str | None:
    """Date used for freshness: upcoming release > latest coverage > release > rumor > discovery."""
    today = today_jakarta()
    if release_date and len(release_date) == 10:
        try:
            if date.fromisoformat(release_date) > today:
                return release_date
        except ValueError:
            pass
    candidates = [d for d in (latest_source, release_date, rumor_date) if d and len(d) == 10]
    if candidates:
        return max(candidates)
    return discovered_at


def mention_velocity(dates: list[str | None]) -> tuple[int, int]:
    m7 = m30 = 0
    for d in dates:
        age = days_ago(d)
        if age is None:
            continue
        if age <= 7:
            m7 += 1
        if age <= 30:
            m30 += 1
    return m7, m30
