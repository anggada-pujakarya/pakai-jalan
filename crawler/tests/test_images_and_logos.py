import argparse

import main as M
from models import Candidate, Source
from registry import Registry
from sources.brand_crawler import BrandCrawler
from textmine import TextMiner


class FakeHttp:
    def __init__(self, pages):
        self.pages = pages
        self.domain_delay_override = {}

    def get_text(self, url, component, **kw):
        return self.pages.get(url)


class H:
    def inc(self, *a, **k):
        pass

    def error(self, *a, **k):
        pass


def crawler(pages):
    reg = Registry()
    return reg, BrandCrawler(FakeHttp(pages), TextMiner(reg.keywords), H())


def test_logo_prefers_apple_touch_icon_then_header_logo_then_favicon_service():
    reg, bc = crawler({
        "https://bro.do/": '<html><head><link rel="apple-touch-icon" sizes="180x180" href="//bro.do/cdn/touch.png">'
                           '</head><body><header><img class="logo" src="/logo.svg"></header></body></html>',
    })
    assert bc.fetch_logo(reg.get("brodo")) == "https://bro.do/cdn/touch.png"
    reg, bc = crawler({
        "https://www.kanky.com/": '<html><body><header><img alt="Kanky logo" src="/img/kanky-logo.png"></header></body></html>',
    })
    assert bc.fetch_logo(reg.get("kanky")) == "https://www.kanky.com/img/kanky-logo.png"
    reg, bc = crawler({})  # homepage unreachable
    assert bc.fetch_logo(reg.get("kanky")).startswith("https://www.google.com/s2/favicons?domain=kanky.com")


def test_logo_skipped_for_reseller_subpages_and_missing_sites():
    reg, bc = crawler({})
    b = reg.get("jalan-sriwijaya")
    b.official_url = "https://www.gmt-tokyo.com/pages/jalansriwijaya"
    assert bc.fetch_logo(b) is None  # gmt-tokyo.com/pages/... is a retailer page
    assert bc.fetch_logo(reg.get("onderhoud-handmade")) is None  # no website


def test_junk_banner_images_rejected():
    m = TextMiner(Registry().keywords)
    assert not m.image_ok("https://infobrand.id/assets/images/banners/2026/09/inject-artikel-2.jpeg")
    assert not m.image_ok("https://cdn.x.id/iklan/sepatu.jpg")
    assert m.image_ok("https://cdn.shopify.com/s/files/1/0259/files/DSC03011.jpg?v=1")


def _crawler_obj():
    args = argparse.Namespace(max_minutes=5, brands="", skip_news=True, skip_brands=True, skip_suggest=True,
                              sync_assets=False, no_write=True, verbose=False)
    return M.Crawler(args)


def test_news_card_gets_store_photos_when_model_is_named():
    c = _crawler_obj()
    c.pool = {"ardiles": [
        {"title": "Ardiles Fusion", "url": "https://www.ardiles.co.id/products/1", "images": ["https://x/f.jpg"]},
        {"title": "Ardiles Coventry 2.0", "url": "https://www.ardiles.co.id/products/2",
         "images": ["https://x/c1.jpg", "https://x/c2.jpg", "https://x/c3.jpg"]},
    ]}
    cand = Candidate(
        brand_id="ardiles", brand_name="Ardiles", brand_city="Surabaya", rank=6, is_top_100=True,
        verified_origin="top_100_verified", model_name="Ardiles x 2TimesToo", model_from="headline_model",
        category="Basketball", status="CONFIRMED_RELEASE", published="2026-12-04",
        headline="Ardiles x 2TimesToo Hadirkan Coventry, Sepatu Bergaya Sporty",
        sources=[Source("t", "okinews", "https://okinews.disway.id/1", "2026-12-04")],
    )
    c.backfill_from_stores([cand])
    assert cand.images == ["https://x/c1.jpg", "https://x/c2.jpg", "https://x/c3.jpg"]
    assert cand.official_url == "https://www.ardiles.co.id/products/2"
    assert any(s.kind == "official" for s in cand.sources)


def test_distinctive_tokens():
    assert M.distinctive_tokens("Ardiles x 2TimesToo", "Ardiles") == ["2timestoo"]
    assert M.distinctive_tokens("MILLS Hypercharge R26", "MILLS") == ["hypercharge", "r26"]
