import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from assets import parse_suggestion_lines  # noqa: E402
from brand_requests import BrandRequests, classify_links, headline_about_brand  # noqa: E402
from registry import BrandMatcher, Registry  # noqa: E402


class Item:
    def __init__(self, title, desc="", url="https://news.google.com/x", pub="Kompas"):
        self.title, self.description, self.gn_url, self.publisher = title, desc, url, pub

    def clean_title(self):
        return self.title


class News:
    def __init__(self, items):
        self.items = items

    def search(self, q, tag):
        return self.items


class Http:
    def __init__(self, products=None):
        self.products = products

    def get_json(self, url, component, **kw):
        if "products.json" in url and self.products is not None:
            assert kw.get("cookies") == {"localization": "ID", "cart_currency": "IDR"}
            return {"products": self.products}
        return None

    def get_text(self, url, component, **kw):
        return None


def store():
    d = tempfile.mkdtemp()
    return BrandRequests(os.path.join(d, "s.json"), os.path.join(d, "p.json"))


def test_parse_newbrand_line():
    s = parse_suggestion_lines("newbrand: Sepatu Kalcer | link: https://kalcer.id https://instagram.com/kalcer.id | "
                               "city: Bandung | category: Sneakers & Running | note: dari IG | trust: yes\n"
                               "card: x | price: Rp 1.000.000")
    nb = [x for x in s if x["kind"] == "newbrand"][0]
    assert nb["value"]["name"] == "Sepatu Kalcer" and nb["value"]["trust"] is True
    assert nb["value"]["links"] == ["https://kalcer.id", "https://instagram.com/kalcer.id"]
    assert classify_links(nb["value"]["links"]) == {"website": "https://kalcer.id", "instagram": "kalcer.id",
                                                    "marketplace": None, "other": []}


def test_headline_must_be_about_the_brand_and_shoes():
    assert headline_about_brand("Kalcer rilis sepatu lari lokal terbaru", "Kalcer")
    assert not headline_about_brand("Rafi Kalcer, kata pelatih, siap tampil di laga final", "Kalcer")
    assert not headline_about_brand("Kalcer Fest 2026 hadirkan musisi dan kuliner", "Kalcer")
    assert not headline_about_brand("Persib vs Kalcer FC: prediksi skor dan susunan pemain", "Kalcer")


def test_confirmed_brand_is_added_strict():
    reg = Registry()
    s = store()
    r = s.submit("Kalcer Footwear", ["https://kalcer.id"], city="Bandung", today="2026-12-24")
    prods = [{"title": f"Kalcer Runner {i}", "product_type": "Sepatu", "tags": [], "variants": [{"price": "459000"}]}
             for i in range(4)]
    news = News([Item("Kalcer Footwear, brand sepatu lokal asal Bandung rilis seri baru", "brand lokal")])
    raw = s.research(r, http=Http(prods), news=news, registry=reg, today="2026-12-24")
    assert r["status"] == "added" and raw["strict"] and raw["platform_hint"] == "shopify"
    assert raw["crawl_endpoints"] == ["https://kalcer.id/products.json?limit=15"]
    reg.add([raw])
    m = BrandMatcher(reg)
    hit = lambda t: [x for x in m.mentions(t, context_text=f"{t} sepatu sepatu") if x.brand_id == raw["id"]]
    assert hit("Kalcer Footwear rilis sepatu running baru")
    assert not hit("Kalcer Footwear juara turnamen futsal antarklub")      # no shoe words next to the name
    assert not hit("Kata pak Kalcer Footwear soal pilkada, sepatu")          # person story


def test_foreign_and_no_footwear_and_trust():
    reg = Registry()
    s = store()
    r = s.submit("Tokyo Kicks", ["https://tokyokicks.com"], today="2026-12-24")
    s.research(r, http=Http([]), news=News([Item("Tokyo Kicks, brand sepatu asal Jepang buka toko")]),
               registry=reg, today="2026-12-24")
    assert r["status"] == "not_added"
    r2 = s.submit("Kaos Kita", ["https://kaoskita.id"], today="2026-12-24")
    s.research(r2, http=Http([{"title": f"Kaos {i}", "variants": [{"price": "99000"}]} for i in range(6)]),
               news=News([]), registry=reg, today="2026-12-24")
    assert r2["status"] == "not_added" and "no footwear" in r2["reason"]
    r3 = s.submit("Langkah Kecil", ["https://instagram.com/langkahkecil"], trust=True, today="2026-12-24")
    raw = s.research(r3, http=Http(None), news=News([]), registry=reg, today="2026-12-24")
    assert r3["status"] == "added" and raw["owner_added"] and raw["social_handles"] == ["@langkahkecil"]
    r4 = s.submit("Jejak Sunyi", [], today="2026-12-01")
    s.research(r4, http=Http(None), news=News([]), registry=reg, today="2026-12-24")
    assert r4["status"] == "needs_info"
    r5 = s.submit("Compass", [], today="2026-12-24")
    s.research(r5, http=Http(None), news=News([]), registry=reg, today="2026-12-24")
    assert r5["status"] == "tracked"
    s.save(ranks={r5["brand_id"]: 1}, generated_at="x")
    import json
    pub = json.load(open(s.public_path))
    assert {p["name"]: p["status"] for p in pub["requests"]}["Compass"] == "tracked"
    assert [p for p in pub["requests"] if p["name"] == "Compass"][0]["rank"] == 1


def test_name_with_footwear_suffix_still_needs_shoe_words():
    assert not headline_about_brand("Kalcer Footwear juara turnamen futsal antarklub", "Kalcer Footwear")
    assert headline_about_brand("Kalcer Footwear rilis sepatu lari baru", "Kalcer Footwear")
