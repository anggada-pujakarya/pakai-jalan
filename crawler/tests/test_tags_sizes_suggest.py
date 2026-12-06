import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import assets  # noqa: E402
from models import Candidate  # noqa: E402
from pipeline import builder  # noqa: E402
from pipeline.deduplicator import COLOR_WORDS, Cluster  # noqa: E402
from textmine import TextMiner  # noqa: E402


def test_clean_headline_keeps_brand_and_model_only():
    h = builder.clean_headline("MILLS DYNAPLATE RUSH M2 FL COTTON PINK/FLARE PEACH/WHITE 9106706", "MILLS", COLOR_WORDS)
    assert h == "MILLS Dynaplate Rush M2 FL"
    assert builder.clean_headline("Kanky - Dynakill", "Kanky", COLOR_WORDS) == "Kanky Dynakill"
    assert builder.clean_headline("Paulmay Denver - White", "Paulmay", COLOR_WORDS) == "Paulmay Denver"
    assert builder.clean_headline("Kanky x Tirta Story Mizu", "Kanky", COLOR_WORDS) == "Kanky x Tirta Story Mizu"
    assert builder.clean_headline("Summit", "Declan", COLOR_WORDS) == "Declan Summit"


def test_one_tag_per_card():
    assert builder.item_tag("CONFIRMED_RELEASE", False) == "RELEASED"
    assert builder.item_tag("RUMOR", False) == "RUMOR"
    assert builder.item_tag("CONFIRMED_RELEASE", True) == "PROMO"


def test_promo_wording():
    assert TextMiner.is_promo("Diskon 50% Nokha Wave di Harbolnas 12.12")
    assert TextMiner.is_promo("Ventela flash sale akhir tahun")
    assert not TextMiner.is_promo("Kanky rilis NXT, pre-order dibuka besok")


def _item(i, brand, search, sort_date, top=False, articles=1):
    return {"id": f"{brand}-{i}", "brand_id": brand, "is_top_100": top, "sort_date": sort_date,
            "release_date": sort_date, "metrics": {"searchability_score": search, "article_count": articles}}


def test_other_local_list_caps_at_100_and_ranks_search_plus_newest():
    items = [_item(i, f"b{i % 30}", search=i % 100, sort_date="2026-12-01") for i in range(150)]
    items.append(_item(999, "top", 100, "2026-12-06", top=True))
    out = builder.select_other_list(items)
    assert len(out) == 100
    assert all(not i["is_top_100"] for i in out)
    scores = [i["other_score"] for i in out]
    assert scores[0] >= scores[-1]


def test_release_date_prefers_store_then_stated_then_first_coverage():
    def cand(**kw):
        base = dict(brand_id="kanky", brand_name="Kanky", brand_city="Bandung", rank=1, is_top_100=True,
                    verified_origin="top_100_verified", model_name="Kanky NXT", model_from="headline_model",
                    category="Sneakers & Running", status="CONFIRMED_RELEASE", published=None)
        base.update(kw)
        return Candidate(**base)

    miner = TextMiner({})
    news_late = cand(published="2026-11-20", release_date="2026-11-20")
    news_stated = cand(published="2026-11-25", release_date="2026-11-18", release_from_text=True)
    cl = Cluster(brand_id="kanky", key="k", members=[news_late, news_stated])
    assert cl.merged(miner)["release_date"] == "2026-11-18"
    store = cand(published="2026-11-10", release_date="2026-11-10", from_brand_site=True, release_from_text=True)
    cl2 = Cluster(brand_id="kanky", key="k", members=[news_late, news_stated, store])
    m = cl2.merged(miner)
    assert m["release_date"] == "2026-11-10" and m["release_source"] == "official_store"
    cl3 = Cluster(brand_id="kanky", key="k", members=[cand(published="2026-11-30", release_date="2026-11-30", promo=True), news_late])
    m3 = cl3.merged(miner)
    assert m3["release_date"] == "2026-11-20" and m3["promo"] is True


def test_suggestion_batch_parses_and_merges():
    body = (
        "card: kanky-nxt-2026 | price: Rp 1.299.000\n"
        "card: kanky-nxt-2026 | sizes: 39-44\n"
        "card: kanky-nxt-2026 | link: https://kanky.id/products/nxt\n"
        "card: nokha-wave-2026 | photos: https://cdn.x.id/a.jpg, https://drive.google.com/file/d/1AbCdEfGhIjKlMnOpQrStUvWxYz012345/view\n"
        "card: nokha-wave-2026 | block: https://bad.example/wrong.jpg\n"
        "card: old-card-2026 | hide photos\n"
        "brand: jovem | website: https://jovem.example.id\n"
        "brand: jovem | sizes: EU 36 - 44\n"
        "random text that is ignored\n"
    )
    sugg = assets.parse_suggestion_lines(body)
    assert len(sugg) == 8
    ov = {"items": {}, "blocked_images": []}
    notes = assets.apply_suggestions(ov, sugg)
    assert len(notes) == 8
    k = ov["items"]["kanky-nxt-2026"]
    assert k["price_idr"] == "Rp 1.299.000" and k["sizes_available"] == "EU 39 - 44"
    assert k["official_url"] == "https://kanky.id/products/nxt"
    assert ov["items"]["nokha-wave-2026"]["images"][1] == "drive:1AbCdEfGhIjKlMnOpQrStUvWxYz012345"
    assert ov["blocked_images"] == ["https://bad.example/wrong.jpg"]
    assert ov["items"]["old-card-2026"]["hide_images"] is True
    assert ov["brands"]["jovem"] == {"official_url": "https://jovem.example.id", "sizes": "EU 36 - 44"}


def test_size_fallback_order():
    rows = assets.parse_size_sheet_csv("Brand,Model,Sizes\nKanky,,38-45\nKanky,NXT,39 - 44\nNokha,all,36-41\n")
    assert rows[1] == {"brand": "Kanky", "model": "NXT", "sizes": "EU 39 - 44"}
    items = [
        {"id": "a", "brand_id": "kanky", "brand_name": "Kanky", "model_name": "Kanky NXT", "sizes_available": None},
        {"id": "b", "brand_id": "kanky", "brand_name": "Kanky", "model_name": "Kanky Kinetic", "sizes_available": None},
        {"id": "c", "brand_id": "jovem", "brand_name": "Jovem", "model_name": "Jovem Corso", "sizes_available": None},
        {"id": "d", "brand_id": "ardiles", "brand_name": "Ardiles", "model_name": "Ardiles X", "sizes_available": None},
        {"id": "e", "brand_id": "nokha", "brand_name": "Nokha", "model_name": "Nokha Wave", "sizes_available": "EU 37"},
    ]
    out = assets.apply_size_fallbacks(items, sheet_rows=rows, brand_overrides={"jovem": {"sizes": "36-44"}},
                                      guides={"ardiles": "EU 38 - 45", "kanky": "EU 30 - 50"})
    by = {i["id"]: i for i in out}
    assert (by["a"]["sizes_available"], by["a"]["sizes_source"]) == ("EU 39 - 44", "sheet")
    assert (by["b"]["sizes_available"], by["b"]["sizes_source"]) == ("EU 38 - 45", "sheet")
    assert (by["c"]["sizes_available"], by["c"]["sizes_source"]) == ("EU 36 - 44", "suggest")
    assert (by["d"]["sizes_available"], by["d"]["sizes_source"]) == ("EU 38 - 45", "size_guide")
    assert by["e"]["sizes_source"] == "official"
