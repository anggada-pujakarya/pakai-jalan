import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import assets  # noqa: E402
from catalog import CatalogMemory, product_key  # noqa: E402
from newsintel import (  # noqa: E402
    EventSighting, SourceTiers, classify_article, event_dates, featured_products, is_junk_model, locations,
    partners, promo_details,
)
from pipeline import events as event_builder  # noqa: E402
from vision import ShoeVision  # noqa: E402


# ---------------------------------------------------------------- store memory
def test_baseline_then_first_appearance_is_the_release(tmp_path):
    path = str(tmp_path / "catalog.json")
    day1 = CatalogMemory(path, today="2026-12-01")
    # first crawl: sitemap-style products without a trustworthy date are the baseline, never "new"
    o = day1.observe("ardiles", "/products/coventry", name="Ardiles Coventry", price=489800, lastmod="2026-12-01")
    assert o.first_seen is None and not o.is_release
    day1.finish_brand("ardiles")
    day1.save()

    day2 = CatalogMemory(path, today="2026-12-15")
    # edited page (lastmod moved) is NOT a release
    o = day2.observe("ardiles", "/products/coventry", name="Ardiles Coventry", price=489800, lastmod="2026-12-15")
    assert not o.is_release and o.lastmod_changed
    # a product that was not there before is new today
    o = day2.observe("ardiles", "/products/helios", name="Ardiles Drive Helios", price=499800)
    assert o.first_seen == "2026-12-15" and o.appeared_now and o.is_release
    # an old product indexed late keeps its store date
    o = day2.observe("ardiles", "/products/old", name="Old", store_date="2025-03-01")
    assert o.first_seen == "2025-03-01" and not o.is_release


def test_price_change_and_new_sale_become_promos(tmp_path):
    path = str(tmp_path / "catalog.json")
    m = CatalogMemory(path, today="2026-12-01")
    m.observe("kanky", "/products/nxt", price=699000, on_sale=True)  # sale already running at baseline
    m.finish_brand("kanky")
    m.save()
    m2 = CatalogMemory(path, today="2026-12-10")
    o = m2.observe("kanky", "/products/nxt", price=559000, on_sale=True)
    assert o.price_kind == "PRICE_DROP" and "Rp 699.000 → Rp 559.000" in o.price_note and o.is_promo
    assert o.sale_started is None  # the sale itself is old
    m2.observe("kanky", "/products/mizu", price=500000, on_sale=False)
    m2.save()
    m3 = CatalogMemory(path, today="2026-12-12")
    o = m3.observe("kanky", "/products/mizu", price=500000, on_sale=True)
    assert o.sale_started == "2026-12-12" and o.is_promo
    o = m3.observe("kanky", "/products/nxt", price=560000, on_sale=True)  # tiny change: still the 12-10 drop
    assert o.price_kind == "PRICE_DROP"


def test_product_key():
    assert product_key("https://x.id/products/NXT-01?variant=3", "") == "/products/nxt-01"
    assert product_key(None, "Kanky NXT 01").startswith("t:kanky nxt 01")


# ---------------------------------------------------------------- news reading
def test_source_tiers_cover_subdomains_and_overrides():
    t = SourceTiers({"trusted": ["hypebeast.com"], "low": ["disway.id"], "watch_sites": ["hypebeast.com"]},
                    overrides={"sources": {"palpos.disway.id": "blocked"}, "watch_sites": ["popbela.com"]})
    assert t.tier("https://okinews.disway.id/read/1") == "low"
    assert t.tier("palpos.disway.id") == "blocked"
    assert t.tier("https://hypebeast.com/id/2026/12/x") == "trusted"
    assert t.tier("https://www.example.com/a") == "normal"
    assert t.watch_sites == ["hypebeast.com", "popbela.com"]


def test_city_sales_are_deals_and_ambassador_is_event():
    assert classify_article("BUCCHERI Makassar Tawarkan Cashback Rp 500 Ribu-Diskon 50%", "", has_model=False) == "deal"
    assert classify_article("League Perkenalkan Ahok Sebagai Brand Ambassador dan Luncurkan 3 Koleksi Baru", "",
                            has_model=False) == "event"
    assert classify_article("Ortuseight Jogosala, The Next Chapter Of Futsal", "", has_model=True) == "product"
    assert classify_article("Kanky gelar launching event NXT di Pondok Indah Mall", "", has_model=True) == "event"


def test_junk_models_are_not_shoes():
    for m in ("Buccheri Makassar", "Buccheri End", "Buccheri 500", "Carvil Tawarkan", "Ardiles Hadirkan Tiga Seri"):
        assert is_junk_model(m, m.split()[0]), m
    for m in ("Kanky NXT SPD 01", "MILLS Hypercharge R26", "Declan Summit", "Ardiles x 2TimesToo"):
        assert not is_junk_model(m, m.split()[0]), m


def test_promo_details():
    k, n = promo_details("BUCCHERI Tawarkan Cashback Rp 500 Ribu dan Diskon 50% di Kendari")
    assert k == "CASHBACK" and "50% off" in n and "cashback Rp 500.000" in n
    k, n = promo_details("Paket bundling: beli 2 gratis 1 kaos kaki")
    assert k == "BUNDLE" and "bundle" in n.lower()
    assert promo_details("Kanky rilis NXT") == (None, None)


def test_event_facts():
    text = ("Kanky menggelar launching event Kanky NXT di Pondok Indah Mall, Jakarta pada 12-14 Desember 2026 "
            "bersama Tirta. Harga Rp 699.000.")
    label, start, end = event_dates(text, 2026)
    assert label == "12–14 Dec 2026" and start == "2026-12-12" and end == "2026-12-14"
    assert locations(text)[:2] == ["Pondok Indah Mall", "Jakarta"]
    assert featured_products(text, "Kanky", ["Kanky NXT SPD 01"], {"kanky"}) == ["Kanky NXT SPD"] or \
        featured_products(text, "Kanky", ["Kanky NXT SPD 01"], {"kanky"})[0].startswith("Kanky NXT")
    assert partners("League menggandeng Ahok sebagai brand ambassador", {"league"}) == ["Ahok"]


def _sighting(city, url, day, tier="normal"):
    return EventSighting(kind="deal", brand_id="buccheri", brand_name="Buccheri", is_top_100=True,
                         title=f"Buccheri {city} diskon 50%", url=url, publisher=f"news-{city}.id",
                         published=f"2026-12-{day:02d}", tier=tier, type_code="SALE", type_label="Sale",
                         places=[city], deal="Up to 50% off, cashback Rp 500.000")


def test_city_sales_merge_into_one_deal(monkeypatch):
    import pipeline.events as ev

    monkeypatch.setattr(ev, "days_ago", lambda d: 0 if d else None)
    s = [_sighting(c, f"https://n/{i}", 10 + i) for i, c in enumerate(["Makassar", "Medan", "Kendari"])]
    doc = event_builder.build(s, {})
    assert len(doc["deals"]) == 1
    d = doc["deals"][0]
    assert d["title"] == "Buccheri sale · 3 cities"
    assert d["bullets"][0] == "Deal: Up to 50% off, cashback Rp 500.000"
    assert "Where: Makassar, Medan, Kendari" in d["bullets"]
    # content-farm only → hidden
    low = event_builder.build([_sighting("Palu", "https://okinews.disway.id/1", 12, tier="low")], {})
    assert low["deals"] == []


# ---------------------------------------------------------------- photos
def test_vision_verdicts(tmp_path, monkeypatch):
    import vision

    monkeypatch.setattr(vision, "CACHE_FILE", str(tmp_path / "img.json"))

    class FakeHttp:
        def request(self, method, url, component, check_robots=True):
            class R:
                status_code = 200 if "blocked" not in url else 403
                content = url.encode()
            return R()

    v = ShoeVision(FakeHttp(), scorer=lambda blobs: [0.9 if b"shoe" in b else 0.1 for b in blobs])
    v.check_many(["https://a/shoe.jpg", "https://a/crowd.jpg", "https://a/blocked.jpg"])
    assert v.verdict(["https://a/crowd.jpg", "https://a/shoe.jpg"]) == "shoe"
    assert v.verdict(["https://a/crowd.jpg"]) == "no_shoe"
    assert v.verdict(["https://a/blocked.jpg"]) == "unreachable"
    assert v.verdict(["https://a/new.jpg"]) == "unknown"
    assert v.filter_images(["https://a/crowd.jpg", "https://a/shoe.jpg"]) == ["https://a/shoe.jpg"]
    assert v.filter_images(["https://a/crowd.jpg", "https://a/shoe.jpg"], allow_non_shoe=True)[0] == "https://a/shoe.jpg"


# ---------------------------------------------------------------- suggestions: enrich in batch
def test_enrichment_suggestions_batch():
    body = (
        "card: kanky-nxt-2026 | reference: https://hypebeast.com/id/2026/12/kanky-nxt\n"
        "brand: jovem | source: https://jovem.id/collections/new\n"
        "brand: jovem | source: https://instagram.com/jovemstudio\n"
        "brand: jovem | logo: https://drive.google.com/file/d/1AbCdEfGhIjKlMnOpQrStUvWxYz012345/view\n"
        "source: okinews.disway.id | blocked\n"
        "site: hypebae.com | watch\n"
        "spot: kanky | release | NXT 02 | https://www.instagram.com/p/abc/ | photo: https://cdn.x/p.jpg | note: drops Friday\n"
    )
    sugg = assets.parse_suggestion_lines(body)
    assert len(sugg) == 7
    ov = {"items": {}, "blocked_images": []}
    assert len(assets.apply_suggestions(ov, sugg)) == 7
    assert ov["items"]["kanky-nxt-2026"]["references"] == ["https://hypebeast.com/id/2026/12/kanky-nxt"]
    assert ov["brands"]["jovem"]["sources"] == ["https://jovem.id/collections/new", "https://instagram.com/jovemstudio"]
    assert ov["brands"]["jovem"]["logo"] == "drive:1AbCdEfGhIjKlMnOpQrStUvWxYz012345"
    assert ov["sources"] == {"okinews.disway.id": "blocked"} and ov["watch_sites"] == ["hypebae.com"]
    sp = ov["spotted"][0]
    assert sp["brand_id"] == "kanky" and sp["type"] == "RELEASE" and sp["model"] == "NXT 02" and sp["note"] == "drops Friday"
    items = assets.apply_overrides([{"id": "kanky-nxt-2026", "images": [], "sources": []}], ov)
    assert items[0]["sources"][0]["kind"] == "reference"


def test_brand_sources_become_endpoints_or_profiles():
    from registry import Registry

    reg = Registry()
    b = reg.get("jovem")
    assets.apply_brand_overrides(reg, {"brands": {"jovem": {"sources": [
        "https://jovem.id/collections/new", "https://instagram.com/jovemstudio"]}}})
    assert "https://jovem.id/collections/new" in b.crawl_endpoints
    assert "https://instagram.com/jovemstudio" in b.social_handles


def test_shopify_store_with_memory(tmp_path):
    from common import Health
    from registry import Registry
    from sources.brand_crawler import BrandCrawler
    from textmine import TextMiner

    reg = Registry()
    brand = reg.get("mills")

    def product(handle, title, created, price, ptype="Sepatu", sizes=("40", "41", "42")):
        return {"handle": handle, "title": title, "product_type": ptype, "tags": [], "created_at": created,
                "published_at": created, "body_html": "", "images": [],
                "variants": [{"option1": s, "price": str(price), "compare_at_price": None, "available": True} for s in sizes]}

    payload = {"products": [
        product("hyper", "MILLS Hypercharge R26", "2026-12-10T10:00:00+07:00", 799000),
        product("old", "MILLS Old Runner", "2025-01-10T10:00:00+07:00", 499000),
        product("cap", "MILLS Running Cap", "2026-12-11T10:00:00+07:00", 99000, ptype="Topi", sizes=("All Size",)),
        product("tee", "MILLS Jersey Training", "2026-12-11T10:00:00+07:00", 199000, ptype="Apparel", sizes=("S", "M", "L")),
        product("pack", "MILLS Bundle Hypercharge + Socks", "2026-12-12T10:00:00+07:00", 850000),
    ]}

    class Http:
        def get_json(self, url, component, **kw):
            return payload if "/collections/" not in url else None

    mem = CatalogMemory(str(tmp_path / "c.json"), today="2026-12-15")
    bc = BrandCrawler(Http(), TextMiner(reg.keywords), Health(), catalog=mem)
    out = bc.crawl(brand)
    names = {c.model_name: c for c in out}
    assert any("Hypercharge R26" in n for n in names)          # created 5 days ago on the store → release
    assert not any("Old Runner" in n for n in names)            # old product, no change → nothing
    assert not any("Cap" in n or "Jersey" in n for n in names)  # not footwear
    bundle = next(c for n, c in names.items() if "Bundle" in n)
    assert bundle.promo and bundle.promo_kind == "BUNDLE" and bundle.store_release is False


def test_city_sale_with_mall_event_word_is_a_deal():
    assert classify_article("Promo Akhir Tahun, BUCCHERI Palangka Raya Beri Cashback hingga Rp 500 Ribu",
                            "Pameran di mall berlangsung hingga 3 Januari", has_model=False) == "deal"
    assert classify_article("Kanky rilis NXT terbaru, diskon 10% hari pertama", "", has_model=True) == "product"


def test_promo_spesial_at_a_mall_is_a_deal():
    assert classify_article("Sambut Akhir Tahun, BUCCHERI Beri Promo Spesial di Bengkulu Indah Mall",
                            "Booth pameran digelar di atrium", has_model=False) == "deal"


def test_merged_deal_keeps_the_biggest_discount(monkeypatch):
    import pipeline.events as ev

    monkeypatch.setattr(ev, "days_ago", lambda d: 0 if d else None)
    a = _sighting("Medan", "https://n/1", 10)
    a.deal = "Up to 50% off, cashback Rp 500.000"
    b = _sighting("Palu", "https://n/2", 11)
    b.deal = "Up to 10% off, cashback Rp 500.000, voucher"
    doc = event_builder.build([a, b], {})
    assert doc["deals"][0]["bullets"][0] == "Deal: Up to 50% off, cashback Rp 500.000"


def test_sports_brand_news_and_festivals():
    from newsintel import brand_news_type, classify_article, festival_of
    assert brand_news_type("910 Nineten Gelar 910 Run 2026 di GBK", "")[0] == "SPORTS"
    assert brand_news_type("Ortuseight Jadi Sponsor Resmi Pro Futsal League 2026", "")[0] == "SPORTS"
    assert brand_news_type("Brodo Rayakan Ulang Tahun ke-16", "")[0] == "BRAND_NEWS"
    assert brand_news_type("Kasus Sepatu Palsu Compass", "") is None
    assert classify_article("Specs Jadi Apparel Resmi Liga Futsal Nusantara", "", has_model=False) == "event"
    assert festival_of("Jakarta Sneakers Day 2027 Hadirkan 200 Brand Lokal")[0] == "jsd"
    assert festival_of("Ventela Rilis Seri Baru") is None


def test_preorder_detection():
    from sources.brand_crawler import StoreProduct, is_preorder
    assert is_preorder(StoreProduct(title="[PO] Luthor Boots", url=None))
    assert is_preorder(StoreProduct(title="Aerion Low", url=None, extra_cat_text="pre-order new"))
    assert not is_preorder(StoreProduct(title="Aerion Low", url=None, text="Add to cart. Notify me when available"))


def test_name_collisions_and_addons():
    from registry import BrandMatcher, Registry
    from textmine import TextMiner
    reg = Registry()
    m = BrandMatcher(reg)
    t = "Woltemade kembali bersinar di Juventus, Del Piero sebutnya pemain istimewa sepatu"
    assert not [x for x in m.mentions(t, context_text=t) if x.brand_id == "piero"]
    ok = "Piero rilis sepatu lari Jogger V54 terbaru"
    assert [x for x in m.mentions(ok, context_text=ok) if x.brand_id == "piero"]
    tm = TextMiner(reg.keywords)
    assert tm.is_non_footwear_product("Sagara X Siege - Incense Holder")
    assert tm.is_non_footwear_product("Sagara UPPER - Horween Waxed Flesh")
    assert not tm.is_non_footwear_product("Sagara X NBDN - Yardmaster")
    assert not tm.is_non_footwear_product("Ventela Public Upper Black")


def test_price_version_reset_is_not_a_drop(tmp_path):
    from catalog import CatalogMemory, product_key
    mem = CatalogMemory(str(tmp_path / "c.json"), today="2026-12-17")
    key = product_key("https://s.id/products/x", "")
    mem.observe("b", key, name="X Boots", price=11825000)
    it = mem.brands["b"]["items"][key]
    it["pv"] = 1  # stored by the old (international-price) reader
    mem.today = "2026-12-18"
    obs = mem.observe("b", key, price=5912500)
    assert not obs.price_note and it["p"] == 5912500 and it["ph"] == [["2026-12-18", 5912500]]


def test_shopify_asks_for_indonesia_market(tmp_path):
    from sources.brand_crawler import BrandCrawler
    from catalog import CatalogMemory
    from registry import Registry
    from textmine import TextMiner
    from common import Health
    seen = []

    class Http:
        def get_json(self, url, component, **kw):
            seen.append((url, kw.get("cookies")))
            return {"products": []}

    reg = Registry()
    brand = reg.get("sagara-bootmaker")
    BrandCrawler(Http(), TextMiner(reg.keywords), Health(), catalog=CatalogMemory(str(tmp_path / "c.json"), today="2026-12-18")).crawl(brand)
    shop = [s for s in seen if "products.json" in s[0]]
    assert shop and all("country=ID" in u and "currency=IDR" in u and c == {"localization": "ID", "cart_currency": "IDR"}
                        for u, c in shop)


def test_sports_news_is_not_a_release():
    from newsintel import sports_news
    from registry import BrandMatcher, Registry
    assert sports_news("Klasemen Premier League: MU Natalan di Dasar Klasemen")
    assert sports_news("Chelsea vs Aston Villa Live di TV Mana? Ini Link Streamingnya")
    assert sports_news("Donyell Malen Alami Luka Sayat, Gian Piero Gasperini Ungkap Kondisi Terkini Penyerang AS Roma")
    assert not sports_news("Timnas Indonesia pakai sepatu Ortuseight di Piala AFF")
    assert not sports_news("Ortuseight resmi jadi apparel Persib musim 2026/27")
    assert not sports_news("Chelsea Boots lokal dari Brodo")
    m = BrandMatcher(Registry())
    for t, bid in [("Gian Piero Gasperini puji Roma, sepatu", "piero"), ("Premier League sepatu terbaik", "league"),
                   ("FC Porto menang, sepatu baru", "porto-x")]:
        assert not [x for x in m.mentions(t, context_text=t) if x.brand_id == bid], t
    assert [x for x in m.mentions("League rilis sepatu Axis W", context_text="sepatu") if x.brand_id == "league"]


def test_sports_and_old_cards_are_dropped():
    import main
    from registry import Registry, BrandMatcher
    from textmine import TextMiner
    c = main.Crawler.__new__(main.Crawler)
    c.registry = Registry(); c.matcher = BrandMatcher(c.registry); c.miner = TextMiner(c.registry.keywords)
    c.tiers = main.SourceTiers(overrides={})
    c._reject = lambda r: None
    news = lambda t, d="2026-12-20": {"kind": "news", "title": t, "publisher": "IDN Times", "url": "https://idntimes.com/x", "published_at": d}
    items = [
        {"id": "a", "brand_id": "league", "official_url": "https://league-world.com",
         "sources": [news("Klasemen Premier League: MU Natalan di Dasar Klasemen")]},
        {"id": "b", "brand_id": "specs", "official_url": "https://www.specs.id",
         "sources": [news("Tim Futsal PON Papua Lolos 8 Besar Turnamen Rafhely Specs Cup IX 2019", "2019-07-21")]},
        {"id": "c", "brand_id": "league", "official_url": "https://league-world.com/products/axis-w",
         "sources": [{"kind": "official", "title": "Axis W", "url": "https://league-world.com/products/axis-w"}]},
    ]
    assert [i["id"] for i in c.sane_sources(items)] == ["c"]


def test_people_news_is_not_a_release():
    from newsintel import model_is_person, people_news
    assert people_news("Ahok Jadi Brand Ambassador League, Akui Dulu Suka Beli Sepatu Merek Luar Negeri")
    assert people_news("Jadi BA League, Ahok Dorong Penggunaan Sepatu Lokal")
    assert not people_news("League x Ahok rilis sepatu signature edisi terbatas")
    assert not people_news("League Legion 2 resmi rilis, sepatu lari harian")
    body = "Basuki Tjahaja Purnama atau Ahok jadi brand ambassador League. Mantan Gubernur DKI Jakarta itu mengaku ..."
    assert model_is_person("League Ahok", "League", ("League",), "Ahok Jadi Brand Ambassador League", body)
    body2 = "League Legion hadir dengan midsole baru. Sepatu Legion dijual Rp 899.000, kata manajer League."
    assert not model_is_person("League Legion", "League", ("League",), "League Legion resmi meluncur", body2)


def test_ambassador_cards_are_dropped():
    import main
    from registry import Registry, BrandMatcher
    from textmine import TextMiner
    c = main.Crawler.__new__(main.Crawler)
    c.registry = Registry(); c.matcher = BrandMatcher(c.registry); c.miner = TextMiner(c.registry.keywords)
    c.tiers = main.SourceTiers(overrides={})
    c._reject = lambda r: None
    import datetime as dt
    today = dt.date.today().isoformat()
    news = lambda t: {"kind": "news", "title": t, "publisher": "Sonora.co.id", "url": "https://sonora.co.id/x", "published_at": today}
    items = [{"id": "league-ahok-2026", "brand_id": "league", "official_url": "https://league-world.com",
              "sources": [news("Ahok Jadi Brand Ambassador League, Akui Dulu Suka Beli Sepatu Merek Luar Negeri"),
                          news("Jadi BA League, Ahok Dorong Penggunaan Sepatu Lokal")]}]
    assert c.sane_sources(items) == []
