import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from discovered import DiscoveredBrands, plausible  # noqa: E402
from ranking import BrandActivity, rerank  # noqa: E402
from registry import Registry  # noqa: E402


def _item(bid, iid, urls, day="2026-12-10", tier="trusted"):
    return {"id": iid, "brand_id": bid, "release_date": day,
            "sources": [{"url": u, "kind": "news", "tier": tier, "published_at": day, "publisher": u.split("/")[2]}
                        for u in urls]}


def test_plausible_names():
    assert plausible("Akross") and plausible("WANDER .etc") and plausible("Kaliva")
    assert not plausible("sepatu lokal") and not plausible("Bandung") and not plausible("x")
    assert not plausible("Ini adalah sebuah brand sepatu yang sangat keren")


def test_discovered_brand_joins_registry():
    with tempfile.TemporaryDirectory() as d:
        store = DiscoveredBrands(os.path.join(d, "disc.json"))
        reg = Registry()
        bid = store.record("Kaliva", known_ids=set(reg._by_id), known_names=set(), city="Bandung",
                           category="Sneakers & Running", evidence="brand lokal asal Bandung", url="https://x.id/a",
                           published="2026-12-01", today="2026-12-17")
        assert bid == "kaliva"
        # an already tracked brand is not re-added
        assert store.record("Brodo", known_ids=set(reg._by_id), known_names={"brodo"}, city=None, category=None,
                            evidence="", url="u", published=None, today="2026-12-17") is None
        store.save()
        again = DiscoveredBrands(os.path.join(d, "disc.json"))
        assert reg.add(again.raws()) == 1
        b = reg.get("kaliva")
        assert b is not None and not b.is_top_100 and b.verified_origin == "article_verified_local"


def test_rerank_promotes_busy_newcomer_over_quiet_incumbent():
    reg = Registry()
    act = BrandActivity(os.path.join(tempfile.mkdtemp(), "a.json"))
    newcomer = reg.extra[0]
    urls = [f"https://site{i}.id/news/{i}" for i in range(8)]
    items = [_item(newcomer.id, f"n{i}", [urls[i]]) for i in range(8)]
    # most Top 100 brands get a little activity, the #100 brand none
    for b in reg.top100[:60]:
        items.append(_item(b.id, f"t-{b.id}", [f"https://kompas.com/{b.id}"]))
    act.observe(items, [], "2026-12-17")
    doc = rerank(reg.all_brands(), act, "2026-12-24")
    assert len(doc["ranks"]) == 100
    assert newcomer.id in doc["ranks"]
    assert any(p["id"] == newcomer.id for p in doc["promoted"])
    assert len(doc["demoted"]) == 1
    # the old #1 keeps a top spot (incumbency)
    assert doc["ranks"][reg.top100[0].id] <= 10
    reg.apply_ranking(doc["ranks"])
    assert reg.get(newcomer.id).is_top_100 and len(reg.top100) == 100


def test_rerank_needs_two_sources_for_newcomers():
    reg = Registry()
    act = BrandActivity(os.path.join(tempfile.mkdtemp(), "a.json"))
    newcomer = reg.extra[1]
    act.observe([_item(newcomer.id, "only", ["https://one.id/a"])], [], "2026-12-17")
    doc = rerank(reg.all_brands(), act, "2026-12-24")
    assert newcomer.id not in doc["ranks"]


def test_price_history_points():
    from catalog import CatalogMemory
    mem = CatalogMemory(os.path.join(tempfile.mkdtemp(), "c.json"), today="2026-12-19")  # fixed date, not the clock
    url = "https://shop.id/products/runner-x"
    from catalog import product_key
    key = product_key(url, "")
    mem.observe("b", key, name="Runner X", price=500000)
    mem.today = "2026-12-20"
    mem.observe("b", key, price=505000)          # < 3 %: no new point
    mem.today = "2026-12-21"
    mem.observe("b", key, price=400000)          # drop
    ph = mem.price_history("b", url)
    assert [p[1] for p in ph] == [500000, 400000]
    assert ph[-1][0] == "2026-12-21"
