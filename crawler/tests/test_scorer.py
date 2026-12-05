from datetime import timedelta

from common import today_jakarta
from pipeline import scorer


def test_recency_buckets():
    assert scorer.recency_factor(0) == 1.0
    assert scorer.recency_factor(14) == 1.0
    assert scorer.recency_factor(15) == 0.7
    assert scorer.recency_factor(30) == 0.7
    assert scorer.recency_factor(31) == 0.4
    assert scorer.recency_factor(60) == 0.4
    assert scorer.recency_factor(61) == 0.15
    assert scorer.recency_factor(None) == 0.15
    assert scorer.recency_factor(-5) == 1.0  # upcoming


def test_article_count_score_caps_at_8_publishers():
    assert scorer.article_count_score(0) == 0
    assert scorer.article_count_score(4) == 17.5
    assert scorer.article_count_score(8) == 35
    assert scorer.article_count_score(20) == 35


def test_composite_weights_sum_to_100():
    hot, acs, rf = scorer.composite(unique_publishers=8, sov=100, search=100, days=3)
    assert hot == 100.0 and acs == 35.0 and rf == 1.0
    hot0, _, _ = scorer.composite(unique_publishers=0, sov=0, search=0, days=400)
    assert hot0 == round(15 * 0.15, 1)


def test_share_of_voice_components():
    assert scorer.share_of_voice(0, 0, False, 0, 0) == 0
    assert scorer.share_of_voice(0, 5, True, 0, 0) == 20.0  # brand-site confirmation only
    full = scorer.share_of_voice(6, 6, True, 3, 3)
    assert full == 100.0


def test_searchability_mix():
    assert scorer.searchability(1.0, 1.0) == 100.0
    assert scorer.searchability(0.4, 0.0) == 24.0
    assert scorer.searchability(0.0, 0.5) == 20.0


def test_reference_date_prefers_upcoming_release():
    future = (today_jakarta() + timedelta(days=20)).isoformat()
    past = (today_jakarta() - timedelta(days=3)).isoformat()
    assert scorer.best_reference_date(future, past, past, None) == future
    assert scorer.best_reference_date("Feb 2026", None, past, None) == past
    assert scorer.best_reference_date(None, None, None, "2026-12-01") == "2026-12-01"


def test_mention_velocity():
    t = today_jakarta()
    dates = [(t - timedelta(days=d)).isoformat() for d in (1, 5, 10, 25, 40)]
    assert scorer.mention_velocity(dates) == (2, 4)
