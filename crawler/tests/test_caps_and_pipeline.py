import os
from datetime import timedelta

from common import today_jakarta
from models import Candidate, Source
from pipeline import builder
from pipeline.deduplicator import cluster_candidates, token_set_ratio
from pipeline.verifier import Verifier
from registry import BrandMatcher, Registry
from sources.google_news_rss import GoogleNewsDecoder, build_brand_batches, build_rss_url, parse_rss
from textmine import TextMiner

FIX = os.path.join(os.path.dirname(__file__), "fixtures")


def mk_item(i, status="CONFIRMED_RELEASE", hot=50.0, days=1, top=False, release=None):
    d = (today_jakarta() - timedelta(days=days)).isoformat()
    return {
        "id": f"item-{i}", "brand_id": "nokha", "brand_name": "Nokha", "brand_rank": "Other Local",
        "brand_city": "Bandung", "is_top_100": top, "verified_origin": "verified_watchlist",
        "category": "Sneakers & Running", "model_name": f"Nokha Model {i}", "status": status,
        "release_date": release if release else (d if status == "CONFIRMED_RELEASE" else None),
        "rumor_date": d if status == "RUMOR" else None, "sort_date": d, "discovered_at": d,
        "summary": "", "images": [], "materials": [], "sizes_available": None, "price_idr": None,
        "metrics": {"article_count": 1, "unique_publishers": 1, "share_of_voice_score": 10,
                    "searchability_score": 10, "hot_score": hot, "recency_factor": 1.0},
        "official_url": None, "sources": [], "last_updated": "2026-12-05T00:00:00Z",
    }


def test_other_local_caps_3_recent_5_anticipated():
    items = [mk_item(i, days=i, hot=10 + i) for i in range(10)]
    items += [mk_item(100 + i, status="RUMOR", days=i, hot=40 + i) for i in range(9)]
    recent, anticipated = builder.select_other_local(items)
    assert len(recent) == 3
    assert len(anticipated) == 5
    assert [r["id"] for r in recent] == ["item-0", "item-100", "item-1"] or len({r["id"] for r in recent}) == 3
    assert not ({r["id"] for r in recent} & {a["id"] for a in anticipated})  # no overlap with >= 8 items
    assert all(a["anticipation_label"] in ("Rumor", "Upcoming drop") for a in anticipated)


def test_other_local_fallback_is_labelled_and_overlap_allowed_when_small():
    items = [mk_item(i, days=i, hot=20 + i) for i in range(4)] + [mk_item(50, status="RUMOR", hot=70)]
    recent, anticipated = builder.select_other_local(items)
    assert len(recent) == 3 and len(anticipated) == 5
    assert anticipated[0]["id"] == "item-50" and anticipated[0]["anticipation_label"] == "Rumor"
    assert any(a["anticipation_label"].startswith("Buzz pick") for a in anticipated)


def test_other_local_brand_diversity():
    items = []
    for i in range(4):
        it = mk_item(i, days=i, hot=30)
        it["brand_id"] = "shaddy" if i < 3 else "dianable"
        items.append(it)
    for j in range(3):
        it = mk_item(10 + j, days=10 + j, hot=20)
        it["brand_id"] = f"brand{j}"
        items.append(it)
    recent, _ = builder.select_other_local(items)
    assert len({r["brand_id"] for r in recent}) == 3  # one card per brand while enough brands exist


def test_carry_over_skips_refound_and_reprocessed_items():
    old_news = mk_item(1)
    old_news["sources"] = [{"title": "t", "publisher": "p", "url": "https://pub.id/a", "kind": "news"}]
    renamed = mk_item(2)
    renamed["sources"] = [{"title": "t", "publisher": "p", "url": "https://pub.id/a", "kind": "news"}]
    missed = mk_item(3)
    missed["sources"] = [{"title": "t", "publisher": "p", "url": "https://pub.id/z", "kind": "news"}]
    rejected_now = mk_item(4)
    rejected_now["sources"] = [{"title": "t", "publisher": "p", "url": "https://pub.id/r", "kind": "news"}]
    site_only = mk_item(5)
    site_only["sources"] = [{"title": "t", "publisher": "shop", "url": "https://shop.id/p", "kind": "official"}]
    carried = builder.carry_over([renamed], [old_news, missed, rejected_now, site_only], False,
                                 seen_urls={"https://pub.id/r"})
    assert [c["id"] for c in carried] == ["item-3"]


def test_decoder_publisher_guard():
    from sources.google_news_rss import GoogleNewsDecoder as D
    assert D.same_site("https://www.suara.com/lifestyle/x", "https://www.suara.com")
    assert D.same_site("https://lifestyle.kompas.com/read/x", "https://www.kompas.com")
    assert D.same_site("https://jabar.tribunnews.com/x", "https://www.tribunnews.com")
    assert D.same_site("https://www.unpad.ac.id/x", "https://unpad.ac.id")
    assert not D.same_site("https://okinews.disway.id/read/1", "https://www.suara.com")
    assert not D.same_site("https://a.co.id/x", "https://b.co.id")


def test_decoder_accepts_library_result_shapes():
    from sources.google_news_rss import GoogleNewsDecoder as D
    assert D._library_url({"status": True, "decoded_url": "https://pub.id/a"}) == "https://pub.id/a"
    assert D._library_url({"url": "https://pub.id/b"}) == "https://pub.id/b"
    assert D._library_url("https://pub.id/c") == "https://pub.id/c"
    assert D._library_url({"status": False, "message": "x"}) is None
    assert D._library_url({"decoded_url": "https://news.google.com/x"}) is None


def test_upcoming_release_counts_as_anticipated():
    fut = (today_jakarta() + timedelta(days=10)).isoformat()
    items = [mk_item(i, days=i) for i in range(9)] + [mk_item(77, release=fut, hot=99)]
    _, anticipated = builder.select_other_local(items)
    assert anticipated[0]["id"] == "item-77" and anticipated[0]["anticipation_label"] == "Upcoming drop"


def test_validate_outputs_flags_cap_and_blocklist_violations():
    reg = Registry()
    ver = Verifier(reg, BrandMatcher(reg), TextMiner(reg.keywords))
    feed = {"items": []}
    other = {"most_recent": [mk_item(i) for i in range(4)], "most_anticipated": []}
    errs = builder.validate_outputs(feed, other, reg, ver)
    assert any("most_recent has 4" in e for e in errs)
    bad = mk_item(9)
    bad["brand_name"] = "Nike"
    errs2 = builder.validate_outputs({"items": []}, {"most_recent": [bad], "most_anticipated": []}, reg, ver)
    assert any("blocklisted" in e for e in errs2)


def cand(model, brand="kanky", site=False, status="CONFIRMED_RELEASE", pub="2026-12-01", url=None, frm="headline_model"):
    return Candidate(
        brand_id=brand, brand_name="Kanky", brand_city="Bandung", rank=17, is_top_100=True,
        verified_origin="top_100_verified", model_name=model, model_from="product" if site else frm,
        category="Sneakers & Running", status=status, published=pub, release_date=pub if status == "CONFIRMED_RELEASE" else None,
        rumor_date=pub if status == "RUMOR" else None, images=[f"https://x.id/{model.replace(' ', '-')}.jpg"],
        sources=[Source(model, "Pub", url or f"https://pub.id/{model}", pub, "official" if site else "news")],
        from_brand_site=site, headline=model,
    )


def test_dedup_clusters_same_model_and_keeps_distinct_models():
    words = {"kanky": {"kanky", "sepatu"}}
    cl = cluster_candidates([
        cand("Kanky NXT SPD-01", site=True),
        cand("Kanky NXT", status="RUMOR", pub="2026-11-20", url="https://a.id/1"),
        cand("Kanky NXT SPD-01 Black", url="https://b.id/2"),
        cand("Kanky Story Klasik", url="https://c.id/3"),
    ], words)
    sizes = sorted(len(c.members) for c in cl)
    assert sizes == [1, 3]
    big = max(cl, key=lambda c: len(c.members))
    merged = big.merged(TextMiner(Registry().keywords))
    assert merged["model_name"] == "Kanky NXT SPD-01"  # brand-site title wins
    assert merged["status"] == "CONFIRMED_RELEASE"
    assert merged["rumor_date"] == "2026-11-20"  # earliest rumor preserved
    assert len(merged["images"]) <= 3


def test_token_set_ratio_threshold():
    assert token_set_ratio("nxt spd-01", "nxt") == 100
    assert token_set_ratio("public low", "ethnic low") < 78


def test_rss_parse_and_query_batches():
    with open(os.path.join(FIX, "rss_sample.xml"), encoding="utf-8") as fh:
        items = parse_rss(fh.read(), "top100", "id", ["kanky"])
    assert len(items) == 2
    assert items[0].clean_title == "Kanky NXT SPD-01 Resmi Rilis"
    assert items[0].publisher == "Contoh Media"
    assert items[0].published == "2026-11-28"
    reg = Registry()
    batches = build_brand_batches(reg.top100[:10])
    assert batches and all(q.endswith("when:30d") for q, _ in batches)
    assert sum(len(ids) for _, ids in batches) == 10
    url = build_rss_url(batches[0][0])
    assert url.startswith("https://news.google.com/rss/search?q=") and "hl=id&gl=ID&ceid=ID%3Aid" in url


def test_decoder_article_id_and_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(GoogleNewsDecoder, "CACHE_FILE", str(tmp_path / "decoded.json"))

    class H:
        def inc(self, *a, **k): pass
        def error(self, *a, **k): pass

    class Http:
        domain_delay_override = {}

    dec = GoogleNewsDecoder(Http(), H())
    assert dec.article_id("https://news.google.com/rss/articles/CBMiXYZ?oc=5") == "CBMiXYZ"
    dec.cache["CBMiXYZ"] = {"url": "https://pub.id/a", "ts": "2026-12-01"}
    assert dec.decode_many(["https://news.google.com/rss/articles/CBMiXYZ?oc=5"]) == {
        "https://news.google.com/rss/articles/CBMiXYZ?oc=5": "https://pub.id/a"}


def test_item_ids_are_stable_and_unique():
    taken = set()
    a = builder.make_item_id("kanky", "Kanky NXT SPD-01", "2026", taken)
    b = builder.make_item_id("kanky", "Kanky NXT SPD-01", "2026", taken)
    assert a == "kanky-nxt-spd-01-2026" and b == "kanky-nxt-spd-01-2026-2"
    assert builder.make_item_id("sagara-bootmaker", "Sagara Cordmaster", "2026", set()) == "sagara-cordmaster-2026"
