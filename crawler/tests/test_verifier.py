import pytest

from pipeline.verifier import Verifier
from registry import BrandMatcher, Registry
from textmine import TextMiner


@pytest.fixture(scope="module")
def verifier():
    reg = Registry()
    return Verifier(reg, BrandMatcher(reg), TextMiner(reg.keywords))


def test_registry_seed_sizes():
    reg = Registry()
    assert len(reg.top100) == 100
    assert sorted(b.rank for b in reg.top100) == list(range(1, 101))
    assert len(reg.extra) >= 34
    assert reg.get("kanky").display_prefix == "Kanky"
    assert reg.get("sagara-bootmaker").display_prefix == "Sagara"
    assert reg.get("eiger-adventure").display_prefix == "EIGER"
    assert reg.get("sepatu-compass").short_name == "Compass"


def test_top100_brand_routes_to_feed(verifier):
    v = verifier.check_article("Kanky NXT SPD-01 Resmi Rilis", "Sepatu lari terbaru dari Bandung.")
    assert v.route == "top100"
    assert v.brand.id == "kanky"


def test_verified_extra_routes_to_other_local(verifier):
    v = verifier.check_article("Nokha Rilis Sepatu Boots Baru", "Brand sepatu lokal Nokha menghadirkan boots kulit.")
    assert v.route == "extra"
    assert v.brand.id == "nokha"


def test_foreign_brand_is_rejected(verifier):
    v = verifier.check_article("Nike Air Max Terbaru Resmi Rilis di Indonesia", "Sepatu Nike baru tersedia.")
    assert v.route == "reject"
    assert "blocklisted" in v.reason


def test_audited_disqualified_brand_is_rejected(verifier):
    v = verifier.check_article("Sepatu Bata Rilis Koleksi Sekolah", "Bata menghadirkan sepatu sekolah terbaru.")
    assert v.route == "reject"


def test_local_led_collab_is_allowed(verifier):
    v = verifier.check_article("Ventela x Pokemon Rilis Edisi Terbaru", "Kolaborasi sepatu Ventela dengan Pokemon.")
    assert v.route == "top100"
    assert v.brand.id == "ventela"


def test_foreign_led_collab_is_rejected(verifier):
    v = verifier.check_article("Adidas x Compass Kolaborasi Sneakers", "Sepatu kolaborasi baru.")
    assert v.route == "reject"


def test_comparison_mention_does_not_make_article_foreign(verifier):
    v = verifier.check_article("Sepatu Lokal Lebih Nyaman dari Nike: Compass Retrograde Rilis", "Compass merilis sneakers baru.")
    assert v.route == "top100"
    assert v.brand.id == "sepatu-compass"


def test_weak_alias_needs_footwear_context(verifier):
    matcher = verifier.matcher
    assert not [m for m in matcher.mentions("Liga Champions League malam ini") if m.brand_id == "league"]
    assert [m for m in matcher.mentions("Sepatu lari League Kumo terbaru") if m.brand_id == "league"]


def test_unknown_brand_with_explicit_origin_is_admitted(verifier):
    title = "Kaliva, Brand Sepatu Lokal Asal Bandung Rilis Sneakers Kanvas"
    body = ("Kaliva merupakan brand sepatu lokal asal Bandung yang didirikan oleh dua sahabat. "
            "Kaliva kini merilis sneakers kanvas terbaru dengan sol karet. Produk Kaliva dibuat pengrajin Cibaduyut.")
    v = verifier.check_article(title, body)
    assert v.route == "article_verified_local"
    assert v.unknown_name == "Kaliva"


def test_unknown_brand_without_origin_goes_to_pending(verifier):
    title = "Brand Sepatu Zorvex Rilis Sneakers Terbaru"
    body = "Zorvex menghadirkan sneakers terbaru dengan desain futuristis. Zorvex dijual online."
    v = verifier.check_article(title, body)
    assert v.route == "pending"
    assert v.unknown_name == "Zorvex"


def test_unknown_brand_with_foreign_origin_is_not_admitted(verifier):
    title = "Brand Sepatu Qiloo Rilis Sneakers"
    body = "Qiloo adalah brand sepatu asal China yang masuk pasar. Qiloo merilis sneakers baru, brand lokal pesaing."
    v = verifier.check_article(title, body)
    assert v.route != "article_verified_local"


def test_brand_site_product_from_blocked_brand_rejected(verifier):
    reg = verifier.registry
    v = verifier.check_brand_site(reg.get("jalan-sriwijaya"), "Red Wing Iron Ranger 8111")
    assert v.route == "reject"
    v2 = verifier.check_brand_site(reg.get("jalan-sriwijaya"), "Jalan Sriwijaya 98998 Derby")
    assert v2.route == "top100"
