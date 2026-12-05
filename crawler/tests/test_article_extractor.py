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
    t = "Sepatu Mills Hypercharge R26 Cocok untuk Lari Apa? Intip Teknologi, Harga, dan Ulasannya"
    assert miner.classify_status(t, "") == "CONFIRMED_RELEASE"
    assert miner.classify_status(t, t + " Suara.com") == "CONFIRMED_RELEASE"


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
    v = reg.get("ventela")
    assert miner.extract_model_name("Bocoran Ventela x Pokemon Edisi Baru Segera Rilis", v.display_prefix, [v.name, v.short_name]) == "Ventela x Pokemon"
    nk = reg.get("nokha")
    assert miner.extract_model_name("Nokha Rilis Boots Kulit Baru", nk.display_prefix, [nk.name, nk.short_name]) is None
    d = reg.get("declan-studios")
    assert miner.extract_model_name("Declan Summit, boots gunung lokal", d.display_prefix, [d.name, d.short_name]) == "Declan Summit"
    # Title-Case headlines: plain words need proper-noun evidence in the body or a known model word
    assert miner.extract_model_name("Declan Summit Jadi Boots Gunung Favorit", d.display_prefix, [d.name, d.short_name],
                                    known_models=d.alias_keywords) == "Declan Summit"
    a = reg.get("ardiles")
    assert miner.extract_model_name("Ardiles Semakin Diminati Anak Muda", a.display_prefix, [a.name, a.short_name]) is None
    body = "Ardiles merilis Speedy Weedy, sneakers lari baru. Model ini, Speedy Weedy, hadir dalam tiga warna."
    assert miner.extract_model_name("Ardiles Luncurkan Speedy Weedy", a.display_prefix, [a.name, a.short_name], body=body) == "Ardiles Speedy Weedy"
    js = reg.get("jalan-sriwijaya")
    assert miner.extract_model_name("Produk Lokal Indonesia: Sepatu Jalan Sriwijaya Laris di Jepang", js.display_prefix,
                                    [js.name, js.short_name], body="Dijual di Jepang. Pembeli di Jepang suka.") is None
    v2 = reg.get("ventela")
    assert miner.extract_model_name("Ventela Rekomendasi Sepatu Lokal Terbaik", v2.display_prefix, [v2.name, v2.short_name]) is None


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


def test_product_title_cleanup(miner):
    assert miner.clean_product_title("Sepatu Basket Ballerbro BB PRO 2", "Ballerbro") == "Ballerbro BB PRO 2"
    assert miner.clean_product_title("Ilona Flat Shoes - Dianable", "Dianable") == "Dianable Ilona Flat Shoes"
    assert miner.clean_product_title("Signore Black", "Brodo") == "Brodo Signore Black"
    assert miner.clean_product_title("PAULMAY - Sepatu Sneakers Mono Series", "Paulmay") == "Paulmay Mono Series"
    assert miner.clean_product_title("PAULMAY Sepatu Slip On Pria Modena 33", "Paulmay") == "Paulmay Modena 33"
    assert miner.headline_name("Beda Aktivitas, Ini Pengembangan Terbaru Ardiles - Media", "Ardiles") == "Beda Aktivitas, Ini Pengembangan Terbaru Ardiles"
    assert miner.headline_name("Sepatu Lari Baru Hadir di Jakarta", "Kanky") == "Kanky: Sepatu Lari Baru Hadir di Jakarta"
    assert miner.is_non_footwear_product("Lyla Series Handbag Wanita")
    assert miner.is_listicle("7 Sepatu Hitam Merek Lokal untuk Acara Kantoran")
    assert miner.is_listicle("Rekomendasi Sepatu Lari Lokal 2026")
    assert miner.is_listicle("Lima Sepatu Lokal Ini Tawarkan Sol Empuk Mulai Rp189.900")
    assert not miner.is_listicle("Kanky NXT SPD-01 Resmi Rilis")


def test_non_footwear_word_boundaries(miner):
    assert not miner.is_non_footwear_product("Sepatu Capung Classic")  # 'cap' must not hit 'capung'
    assert miner.is_non_footwear_product("Kaos Kaki Running Ankle")
    assert not miner.is_non_footwear_product("Sepatu Lari Kaos Kaki Edition")


def test_live_sizes_from_variants():
    assert TextMiner.sizes_from_values(["39", "40", "41", "44"]) == "EU 39 - 44"
    assert TextMiner.sizes_from_values(["EU 42"]) == "EU 42"
    assert TextMiner.sizes_from_values(["Black", "White"]) is None
