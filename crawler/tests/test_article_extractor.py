import os
from datetime import timedelta

import pytest

from common import today_jakarta
from registry import Registry
from sources.article_extractor import ArticleExtractor, extract_body, rank_images
from sources.htmlmeta import content_container, inline_images, og_image_candidates, soup_of
from textmine import TextMiner

FIX = os.path.join(os.path.dirname(__file__), "fixtures")


@pytest.fixture(scope="module")
def miner():
    return TextMiner(Registry().keywords)


@pytest.fixture(scope="module")
def html():
    with open(os.path.join(FIX, "article_kanky.html"), encoding="utf-8") as fh:
        return fh.read()


class FakeHttp:
    def __init__(self, pages):
        self.pages = pages

    def get_text(self, url, component, **kw):
        return self.pages.get(url)


class FakeHealth:
    def inc(self, *a, **k):
        pass

    def error(self, *a, **k):
        pass


def test_extracts_two_to_three_shoe_images_and_drops_junk(miner, html, tmp_path, monkeypatch):
    monkeypatch.setattr(ArticleExtractor, "CACHE_FILE", str(tmp_path / "articles.json"))
    url = "https://www.contohmedia.id/lifestyle/kanky-nxt"
    ex = ArticleExtractor(FakeHttp({url: html}), miner, FakeHealth())
    art = ex.extract(url, ["Kanky", "NXT"])
    assert art.ok
    assert art.published == "2026-11-28"
    picked = miner.pick_images(art.images)
    assert 2 <= len(picked) <= 3
    assert all("/uploads/" in u for u in picked)  # '/uploads/' must NOT be rejected as 'ads'
    joined = " ".join(art.images)
    assert "logo" not in joined and "avatar" not in joined and "banner" not in joined
    assert "Kanky NXT SPD-01" in art.title


def test_body_materials_sizes_price(miner, html):
    body = extract_body(html, soup_of(html))
    assert "breathable mesh" in body
    mats = miner.extract_materials(body)
    assert "Engineered Mesh / Knit" in mats
    assert "EVA / Phylon" in mats
    assert miner.extract_sizes(body) == "EU 39 - 45"
    assert miner.extract_price_idr(body) == "Rp 388.000"


def test_materials_never_fabricated(miner):
    assert miner.extract_materials("Sepatu baru ini tampil keren untuk harian.") == []
    assert miner.extract_sizes("Tersedia dalam banyak pilihan warna.") is None
    # 'eva' inside another word must not count
    assert "EVA / Phylon" not in miner.extract_materials("Hasil evaluasi tim desain sangat positif.")


def test_status_classification(miner):
    assert miner.classify_status("Bocoran Ventela Terbaru Segera Rilis", "") == "RUMOR"
    assert miner.classify_status("Kanky NXT Resmi Rilis", "") == "CONFIRMED_RELEASE"
    future = (today_jakarta() + timedelta(days=30)).isoformat()
    assert miner.classify_status("Compass Gazelle Baru", "", future) == "RUMOR"
    assert miner.classify_status("Compass hadir di Jakarta", "Teaser dan bocoran desain beredar, rumor rilis.") == "RUMOR"


def test_release_date_extraction(miner):
    year = today_jakarta().year
    iso, disp = miner.extract_release_date(f"Sepatu ini akan rilis 15 Desember {year} di toko resmi")
    assert iso == f"{year}-12-15" and disp is None
    iso, disp = miner.extract_release_date(f"Launching Februari {year} mendatang")
    assert iso is None and disp == f"Feb {year}"


def test_model_name_from_headline(miner):
    reg = Registry()
    k = reg.get("kanky")
    assert miner.extract_model_name("Kanky NXT SPD-01 Resmi Rilis - Popbela", k.display_prefix, [k.name, k.short_name]) == "Kanky NXT SPD-01"
    n = reg.get("910-nineten")
    got = miner.extract_model_name("910 Nineten Rilis Trancetopia FW26 untuk Pelari", n.display_prefix, [n.name, n.short_name])
    assert got == "910 Trancetopia FW26"
    d = reg.get("declan-studios")
    assert miner.extract_model_name("Declan Summit, Boots Gunung Lokal", d.display_prefix, [d.name, d.short_name]) == "Declan Summit"


def test_image_filter_tokens(miner):
    assert miner.image_ok("https://cdn.x.id/wp-content/uploads/2026/12/shoe.jpg")
    assert miner.image_ok("https://cdn.x.id/img/silicone-sole.jpg")
    assert not miner.image_ok("https://cdn.x.id/img/brand-logo.png")
    assert not miner.image_ok("https://cdn.x.id/img/shoe.svg")
    assert not miner.image_ok("https://cdn.x.id/ads/shoe.jpg")
    assert not miner.image_ok("https://cdn.x.id/img/shoe.jpg", width=120, height=120)


def test_rank_images_prefers_keyword_matches(miner, html):
    soup = soup_of(html)
    base = "https://www.contohmedia.id"
    cands = [(u, w, h, "og:") for u, w, h in og_image_candidates(soup)]
    cands += inline_images(content_container(soup), base)
    ranked = rank_images(cands, ["kanky", "nxt"], miner, base)
    assert ranked and "kanky" in ranked[0]


def test_non_footwear_word_boundaries(miner):
    assert not miner.is_non_footwear_product("Sepatu Capung Classic")  # 'cap' must not hit 'capung'
    assert miner.is_non_footwear_product("Kaos Kaki Running Ankle")
    assert not miner.is_non_footwear_product("Sepatu Lari Kaos Kaki Edition")


def test_live_sizes_from_variants():
    assert TextMiner.sizes_from_values(["39", "40", "41", "44"]) == "EU 39 - 44"
    assert TextMiner.sizes_from_values(["EU 42"]) == "EU 42"
    assert TextMiner.sizes_from_values(["Black", "White"]) is None
