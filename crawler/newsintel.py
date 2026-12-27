"""Reading news the way a local sneakerhead would.

* Source quality: brand's own channels and established media are trusted; content farms (e.g. the Disway
  regional network) are 'low' and can never create a card on their own.
* What an article is about: a shoe (product), a brand event/activation (EVENT), a brand-wide promo (DEAL).
* Promo details: discount, cashback, bundling, voucher, free gift, flash sale.
* Model-name sanity: cities, verbs, numbers and promo words are not shoe models.
* Event facts for bullet summaries: type, when, where, featured products, partner/ambassador, deal terms.

No AI services: plain rules, tuned on Indonesian footwear news.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from urllib.parse import urlparse

from common import CRAWLER_DIR, load_json

SOURCES_FILE = os.path.join(CRAWLER_DIR, "config", "sources.json")

# ---------------------------------------------------------------------------- source quality
TIERS = ("trusted", "normal", "low", "blocked")


def domain(url_or_host: str | None) -> str:
    s = (url_or_host or "").strip().lower()
    if "://" in s:
        s = urlparse(s).netloc
    s = s.split("/")[0].split(":")[0]
    return s[4:] if s.startswith("www.") else s


class SourceTiers:
    """trusted / normal / low / blocked per domain (a rule for 'disway.id' covers every *.disway.id)."""

    def __init__(self, config: dict | None = None, overrides: dict | None = None):
        cfg = config if config is not None else (load_json(SOURCES_FILE, {}) or {})
        self.rules: dict[str, str] = {}
        for tier in TIERS:
            for d in cfg.get(tier) or []:
                self.rules[domain(d)] = tier
        for d, tier in ((overrides or {}).get("sources") or {}).items():
            if tier in TIERS:
                self.rules[domain(d)] = tier
        self.watch_sites: list[str] = [domain(d) for d in cfg.get("watch_sites") or []]
        for d in (overrides or {}).get("watch_sites") or []:
            if domain(d) not in self.watch_sites:
                self.watch_sites.append(domain(d))

    def tier(self, url_or_host: str | None) -> str:
        host = domain(url_or_host)
        while host:
            if host in self.rules:
                return self.rules[host]
            if "." not in host:
                break
            host = host.split(".", 1)[1]
        return "normal"


# ---------------------------------------------------------------------------- promos
PROMO_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("BUNDLE", re.compile(r"\b(bundl(?:e|ing)|paket\s+(?:hemat|bundling|spesial|combo)|combo\s+deal|beli\s*\d+\s*(?:gratis|free)\s*\d*|"
                          r"buy\s*\d+\s*get\s*\d+|b\d+g\d+|beli\s+\d+\s+(?:pasang|item)|2\s*for\s*\d)", re.I)),
    ("CASHBACK", re.compile(r"\bcash\s*back\b", re.I)),
    ("VOUCHER", re.compile(r"\b(voucher|kode\s+promo|promo\s+code|kupon)\b", re.I)),
    ("FREE_GIFT", re.compile(r"\b(gratis|free)\s+(?:kaos\s*kaki|socks|tote\s*bag|merchandise|merch|hadiah|gift)", re.I)),
    ("FLASH_SALE", re.compile(r"\b(flash\s*sale|midnight\s*sale|harbolnas|\d{1,2}\.\d{1,2}\s*sale|payday\s*sale)\b", re.I)),
    ("DISCOUNT", re.compile(r"\b(diskon|discount|promo|potongan\s+harga|sale|clearance|end\s+of\s+season|harga\s+spesial|"
                            r"special\s+price|\d{1,2}\s*%\s*off)\b", re.I)),
]
PCT_RX = re.compile(r"(?:diskon|discount|potongan|hingga|up\s+to|sampai)?\s*(\d{1,2})\s*(?:%|persen)", re.I)
CASHBACK_RX = re.compile(r"cash\s*back\s*(?:hingga|sampai|up\s+to|senilai|sebesar)?\s*(rp\s*[\d.,]+\s*(?:ribu|rb|juta|jt|k)?)", re.I)


def _rupiah(text: str) -> str:
    t = text.lower().replace(" ", "")
    m = re.match(r"rp\.?([\d.,]+)(ribu|rb|k|juta|jt)?", t)
    if not m:
        return text.strip()
    num = float(m.group(1).replace(".", "").replace(",", "."))
    mult = {"ribu": 1_000, "rb": 1_000, "k": 1_000, "juta": 1_000_000, "jt": 1_000_000}.get(m.group(2) or "", 1)
    return "Rp " + f"{int(num * mult):,}".replace(",", ".")


def promo_details(text: str) -> tuple[str | None, str | None]:
    """(kind, short note) for a promo article/product, or (None, None)."""
    kinds = [k for k, rx in PROMO_PATTERNS if rx.search(text or "")]
    if not kinds:
        return None, None
    parts: list[str] = []
    pcts = sorted({int(m.group(1)) for m in PCT_RX.finditer(text) if 5 <= int(m.group(1)) <= 90}, reverse=True)
    if pcts:
        parts.append(f"up to {pcts[0]}% off" if len(pcts) > 1 or re.search(r"hingga|up\s+to|sampai", text, re.I) else f"{pcts[0]}% off")
    cb = CASHBACK_RX.search(text)
    if cb:
        parts.append(f"cashback {_rupiah(cb.group(1))}")
    if "BUNDLE" in kinds:
        m = PROMO_PATTERNS[0][1].search(text)
        parts.append(f"bundle: {m.group(0).lower()}" if m else "bundle deal")
    if "FREE_GIFT" in kinds:
        m = PROMO_PATTERNS[3][1].search(text)
        parts.append(m.group(0).lower() if m else "free gift")
    if "VOUCHER" in kinds:
        parts.append("voucher")
    if "FLASH_SALE" in kinds:
        m = PROMO_PATTERNS[4][1].search(text)
        parts.append(m.group(0).lower() if m else "flash sale")
    kind = kinds[0]
    note = ", ".join(dict.fromkeys(parts)) or {"DISCOUNT": "discount"}.get(kind, kind.lower().replace("_", " "))
    return kind, note[:1].upper() + note[1:]


def is_bundle_title(title: str) -> bool:
    return bool(re.search(r"\b(bundl(?:e|ing)|paket|combo|set\s+of\s+\d)\b", title or "", re.I))


# ---------------------------------------------------------------------------- events
EVENT_TYPES: list[tuple[str, str, re.Pattern]] = [
    ("LAUNCH_EVENT", "Launch event", re.compile(
        r"\b(launching\s+event|launch\s+event|launch\s+party|grand\s+launching|soft\s+launching|acara\s+peluncuran|"
        r"peluncuran\s+(?:resmi|koleksi|produk)?\s*\w*\s*(?:di|digelar|berlangsung)|release\s+party|drop\s+party|"
        r"product\s+launch)\b", re.I)),
    ("POPUP", "Pop-up store", re.compile(r"\b(pop[\s-]?up(?:\s+store)?|booth)\b", re.I)),
    ("EXHIBITION", "Exhibition / festival", re.compile(
        r"\b(pameran|bazaa?r|expo|exhibition|festival|jakarta\s+sneakers?\s+day|\bjsd\b|urban\s+sneaker\s+society|\buss\b|"
        r"brightspot|jakcloth|jakarta\s+fashion\s+week|\bjfw\b|inacraft|trade\s+show|showcase)\b", re.I)),
    ("STORE_OPENING", "Store opening", re.compile(
        r"\b(grand\s+opening|store\s+opening|pembukaan\s+(?:toko|gerai|store|flagship)|buka\s+(?:toko|gerai|store)|"
        r"(?:gerai|toko|store)\s+(?:baru|pertama|terbaru)|flagship\s+store|resmikan\s+(?:toko|gerai|store))\b", re.I)),
    ("AMBASSADOR", "Brand ambassador", re.compile(r"\b(brand\s+ambassador|duta\s+merek|ambassador\s+baru)\b", re.I)),
    ("COMMUNITY", "Community / run", re.compile(
        r"\b(fun\s*run|run\s+club|lari\s+bersama|community\s+run|meet\s*(?:and|&|n)\s*greet|workshop|coaching\s+clinic|"
        r"turnamen|tournament|kompetisi|fun\s+walk|gathering|komunitas\s+\w+\s+(?:gelar|adakan))\b", re.I)),
]
# ---- sports: races / fun runs a local brand organises or sponsors; leagues & tournaments it equips
SPORT_EVENT_RX = re.compile(
    r"\b(fun\s*run|marathon|maraton|half\s+marathon|trail\s+run\w*|ultra\s*trail|lomba\s+lari|race|\d{1,2}\s?k\s+run|"
    r"\d{1,2}\s?k\b|run\s+20\d\d|liga|league|turnamen|tournament|kejuaraan|championship|piala|\bcup\b|kompetisi|"
    r"\bdbl\b|\bibl\b|pro\s+futsal\s+league|\bpfl\b|porprov|\bpon\b|sea\s+games|o2sn|popnas)\b", re.I)
SPORT_ROLE_RX = re.compile(
    r"\b(gelar|menggelar|digelar|selenggarakan|menyelenggarakan|diselenggarakan|adakan|mengadakan|sponsor\w*|"
    r"mensponsori|official\s+(?:partner|sponsor|apparel|footwear|kit|outfitter|ball)|mitra\s+resmi|"
    r"(?:apparel|sepatu|jersey|kit|seragam|outfitter)\s+resmi|kit\s+partner|presented\s+by|powered\s+by|"
    r"(?:dukung|mendukung)\s+(?:penuh\s+)?(?:tim|liga|turnamen|ajang|event))\b", re.I)
# ---- brand news that names no shoe: shown under Events as "Brand news"
BRAND_NEWS_RX = re.compile(
    r"\b(kolaborasi|berkolaborasi|collab\w*|ulang\s+tahun|anniversary|hut\s+ke|\d{1,3}\s+tahun\s+berkarya|"
    r"penghargaan|award|raih|ekspor|export|go\s+international|pasar\s+(?:global|internasional)|ekspansi|"
    r"buka\s+cabang|cabang\s+baru|gerai\s+baru|toko\s+baru|store\s+baru|flagship|grand\s+opening|"
    r"brand\s+ambassador|ambassador|duta(?:\s+merek)?|ba|endorser|wajah\s+baru|bintang\s+iklan|didapuk|ditunjuk|"
    r"digandeng|gandeng|rebranding|logo\s+baru|investasi|pendanaan|funding)\b", re.I)
NEGATIVE_NEWS_RX = re.compile(
    r"\b(gugat\w*|sengketa|kasus|pailit|pkpu|polisi|tersangka|penipuan|palsu|kw|tiruan|bangkrut|phk|tutup\s+permanen)\b", re.I)


# ---- sports news (match reports, coaches, transfers, standings): never a shoe card.
# Brand names that are also sports words ("League" in Premier League, "Piero" in Gian Piero Gasperini,
# "Porto", "Ardiles") made football stories look like releases.
SPORT_NEWS_STRONG_RX = re.compile(
    r"\b(klasemen|pelatih|cetak\s+gol|kartu\s+(?:merah|kuning)|bursa\s+transfer|link\s+streaming|live\s+streaming|"
    r"siaran\s+langsung|di\s+tv\s+mana|nonton\s+bola|jadwal\s+(?:siaran|pertandingan|liga|bola|lengkap)|"
    r"hasil\s+(?:pertandingan|laga|liga|akhir)|prediksi\s+skor|susunan\s+pemain|line-?up|"
    r"premier\s+league|champions\s+league|europa\s+league|conference\s+league|nations\s+league|super\s+league|"
    r"liga\s+(?:champions|inggris|italia|spanyol|jerman|prancis|belanda|europa|1|2|3|indonesia)|serie\s+a|la\s*liga|"
    r"bundesliga|ligue\s+1|eredivisie|piala\s+(?:dunia|asia|aff|fa|eropa|presiden|liga|super)|world\s+cup|"
    r"euro\s+20\d\d|timnas|penyerang|gelandang|striker|kiper|winger|full-?back|bek\s+(?:kanan|kiri|tengah)|"
    r"motogp|formula\s*1|grand\s+prix|"
    r"as\s+roma|juventus|real\s+madrid|atletico|barcelona|barca|chelsea|arsenal|liverpool|manchester\s+(?:united|city)|"
    r"man\s+(?:united|utd|city)|tottenham|newcastle|aston\s+villa|inter\s+milan|ac\s+milan|napoli|lazio|atalanta|"
    r"fiorentina|bayern|dortmund|leverkusen|psg|ajax|benfica|sporting\s+cp|fc\s+porto|al\s+nassr|al\s+hilal|"
    r"persib|persija|arema|persebaya|bali\s+united|psm\s+makassar|borneo\s+fc|dewa\s+united|psis|persik|persis|"
    r"madura\s+united|psbs|malut\s+united)\b", re.I)
SPORT_NEWS_WEAK_RX = re.compile(
    r"\b(laga|pertandingan|gol|menang|kalah|imbang|skor|pemain|skuad|cedera|derbi|derby|lawan|kontra|vs\.?|"
    r"juara|lolos|tersingkir|poin|babak|transfer|rekrut|kontrak|klub|suporter|tandang|kandang|wasit|penalti|mu)\b", re.I)
# a headline about the shoe itself ("Timnas pakai sepatu Ortuseight", "Chelsea boots") or a brand's
# sponsorship ("Ortuseight resmi jadi apparel Persib") stays
SHOE_TITLE_RX = re.compile(
    r"\b(sepatu|sneakers?|shoes?|footwear|sandal|boots?|cleats?|alas\s+kaki|insole|outsole|colorway|rilis|"
    r"luncurkan|meluncurkan|launch\w*|koleksi|collection|kolaborasi|collab\w*|apparel|jersey|kit|seragam|"
    r"outfitter|sponsor\w*|partner|mitra|gandeng|menggandeng)\b", re.I)


def sports_news(title: str) -> bool:
    """A sports story (match, club, coach, player, standings) with nothing about shoes in the headline."""
    t = title or ""
    if SHOE_TITLE_RX.search(t):
        return False
    weak = {m.group(0).lower() for m in SPORT_NEWS_WEAK_RX.finditer(t)}
    return bool(SPORT_NEWS_STRONG_RX.search(t)) or len(weak) >= 2


def sports_event(title: str, body: str) -> bool:
    lead = f"{title}. {(body or '')[:1500]}"
    return bool(SPORT_EVENT_RX.search(title) and SPORT_ROLE_RX.search(lead)) or bool(
        SPORT_EVENT_RX.search(lead) and SPORT_ROLE_RX.search(title))


# ---- people news: a public figure becomes the face of a brand, wears it, praises it. Brand news, never a shoe.
PEOPLE_NEWS_RX = re.compile(
    r"\b(brand\s+ambassador|ambassador|duta(?:\s+merek)?|ba|endorser|endorse\w*|wajah\s+baru|bintang\s+iklan|"
    r"representatif|perwakilan|didapuk|ditunjuk|digandeng|resmi\s+gandeng|jadi\s+(?:model|bintang|ikon|wajah))\b", re.I)
# ...unless the headline is also about a shoe coming out ("Ahok rilis sepatu signature bersama League")
RELEASE_VERB_RX = re.compile(
    r"\b(rilis|merilis|luncurkan|meluncurkan|launch\w*|kolaborasi|berkolaborasi|collab\w*|signature|edisi\s+khusus|"
    r"special\s+edition|colorway|model\s+baru|seri\s+baru|varian\s+baru|pre-?order)\b", re.I)
PERSON_TITLE_RX = re.compile(
    r"\b(mantan|gubernur|wakil|menteri|bupati|wali\s*kota|presiden|anggota|politisi|pejabat|tokoh|artis|aktor|aktris|"
    r"penyanyi|musisi|rapper|komika|komedian|presenter|selebgram|selebriti|influencer|youtuber|atlet|pemain|pelari|"
    r"pebasket|pesepak\s*bola|pebulutangkis|petinju|juara\s+dunia|ambassador|duta|sapaan\s+akrab|akrab\s+disapa|"
    r"yang\s+akrab|sosok|beliau|istri|suami|mengaku|mengatakan|kata|ujar|ungkap|menurut)\b", re.I)
PERSON_VERB_AFTER_RX = r"\s*,?\s+(?:jadi|resmi|didapuk|ditunjuk|mengaku|akui|bilang|kata|ungkap|dorong|ajak|pakai|kenakan|hadir|datang|bicara|beri|puji)\b"
PRODUCT_BEFORE_RX = re.compile(r"\b(sepatu|sneakers?|seri|series|model|tipe|varian|edisi|koleksi|line|x)\s*$", re.I)


def people_news(title: str) -> bool:
    """A headline about a person and the brand (ambassador, endorser, face of…) — not a shoe coming out."""
    return bool(PEOPLE_NEWS_RX.search(title or "")) and not RELEASE_VERB_RX.search(title or "")


def model_is_person(model: str, brand_prefix: str, brand_names: tuple[str, ...], title: str, body: str) -> bool:
    """'League Ahok' from 'Ahok Jadi Brand Ambassador League': the 'model' is a person in the story.
    Person context (role words, quotes, 'X jadi …') around the name and never written as a product."""
    core = (model or "").strip()
    for n in sorted({brand_prefix, *brand_names}, key=len, reverse=True):
        if n and core.lower().startswith(n.lower()):
            core = core[len(n):].strip(" :-–")
            break
    if len(core) < 3:
        return False
    rx = re.compile(r"(?<![\w&])" + re.escape(core) + r"(?![\w&])", re.I)
    text = f"{title}. {(body or '')[:2500]}"
    brands = [b.lower() for b in (brand_prefix, *brand_names) if b]
    person = product = 0
    for m in rx.finditer(text):
        before = text[max(0, m.start() - 24): m.start()]
        if PRODUCT_BEFORE_RX.search(before) or any(before.lower().rstrip().endswith(b) for b in brands):
            product += 1
            continue
        near = text[max(0, m.start() - 60): m.end() + 60]
        if re.match(PERSON_VERB_AFTER_RX, text[m.end(): m.end() + 30], re.I) or PERSON_TITLE_RX.search(near):
            person += 1
    return person > 0 and product == 0


def brand_news_type(title: str, body: str) -> tuple[str, str] | None:
    """Event type for brand-level news without a specific shoe, or None."""
    if NEGATIVE_NEWS_RX.search(title):
        return None
    if sports_event(title, body):
        return ("SPORTS", "Race / league")
    et = event_type(title)
    if et:
        return et
    if BRAND_NEWS_RX.search(title):
        return ("BRAND_NEWS", "Brand news")
    return None


# ---- big multi-brand festivals: one card per edition listing every local footwear brand there
FESTIVALS: list[tuple[str, str, re.Pattern]] = [
    ("jsd", "Jakarta Sneakers Day", re.compile(r"\b(jakarta\s+sneakers?\s+day|\bjsd\b)", re.I)),
    ("uss", "USS (Urban Sneaker Society)", re.compile(r"\b(urban\s+sneaker\s+society|\buss\s*20\d\d|uss\s+festival)\b", re.I)),
    ("brightspot", "Brightspot Market", re.compile(r"\bbrightspot\b", re.I)),
    ("jakcloth", "Jakcloth", re.compile(r"\bjakcloth\b", re.I)),
    ("jfw", "Jakarta Fashion Week", re.compile(r"\b(jakarta\s+fashion\s+week|\bjfw\s*20\d\d)\b", re.I)),
    ("inacraft", "INACRAFT", re.compile(r"\binacraft\b", re.I)),
    ("kickfest", "Kickfest", re.compile(r"\bkickfest\b", re.I)),
]


def festival_of(title: str) -> tuple[str, str] | None:
    for code, name, rx in FESTIVALS:
        if rx.search(title or ""):
            return code, name
    return None


EVENT_VERBS = re.compile(r"\b(gelar|menggelar|digelar|hadir\s+di|berlangsung|adakan|mengadakan|selenggarakan|diselenggarakan|"
                         r"resmikan|meresmikan|buka|membuka|umumkan|perkenalkan|ajak|hosted|held)\b", re.I)
DEAL_CONTEXT = re.compile(r"\b(akhir\s+tahun|end\s+of\s+season|year[\s-]end|cabang|gerai|toko|store|outlet|mall|plaza|"
                          r"seluruh\s+(?:toko|gerai|store)|semua\s+produk|all\s+items|storewide)\b", re.I)

VENUES = [
    "grand indonesia", "plaza indonesia", "senayan city", "plaza senayan", "pacific place", "pondok indah mall", "pim",
    "kota kasablanka", "kokas", "central park", "gandaria city", "mall taman anggrek", "lippo mall", "aeon mall",
    "summarecon mall", "living world", "the breeze", "ice bsd", "ice-bsd", "jiexpo", "jakarta convention center", "jcc",
    "gbk", "gelora bung karno", "blok m", "m bloc", "pos bloc", "paris van java", "pvj", "23 paskal", "trans studio mall",
    "tunjungan plaza", "pakuwon mall", "galaxy mall", "ciputra world", "beachwalk", "mal kelapa gading",
    "mall kelapa gading", "sun plaza", "delipark", "trans mart", "transmart", "sarinah", "taman ismail marzuki",
    "lapangan banteng", "kuningan city", "neo soho", "baywalk", "hartono mall", "ambarrukmo plaza", "jogja city mall",
]
CITIES = [
    "jakarta", "bandung", "surabaya", "yogyakarta", "jogja", "semarang", "solo", "medan", "makassar", "bali", "denpasar",
    "malang", "bekasi", "tangerang", "depok", "bogor", "palembang", "pekanbaru", "padang", "balikpapan", "samarinda",
    "banjarmasin", "pontianak", "manado", "kendari", "palu", "palangka raya", "jambi", "batam", "lampung",
    "bandar lampung", "cirebon", "tasikmalaya", "garut", "sidoarjo", "gresik", "kediri", "jember", "mataram", "kupang",
    "ambon", "jayapura", "aceh", "banda aceh", "bengkulu", "serang", "cilegon", "purwokerto", "magelang", "klaten",
    "sukabumi", "karawang", "cikarang", "bsd", "cibubur", "pangkal pinang", "tanjung pinang", "gorontalo", "ternate",
]
MONTHS = {"januari": 1, "jan": 1, "januari,": 1, "february": 2, "februari": 2, "feb": 2, "maret": 3, "march": 3, "mar": 3,
          "april": 4, "apr": 4, "mei": 5, "may": 5, "juni": 6, "june": 6, "jun": 6, "juli": 7, "july": 7, "jul": 7,
          "agustus": 8, "august": 8, "agu": 8, "ags": 8, "agt": 8, "aug": 8, "september": 9, "sep": 9, "sept": 9,
          "oktober": 10, "october": 10, "okt": 10, "oct": 10, "november": 11, "nov": 11, "desember": 12,
          "december": 12, "des": 12, "dec": 12}
MONTH_NAMES = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
_MON = "|".join(sorted(MONTHS, key=len, reverse=True))
DATE_RANGE_RX = re.compile(
    rf"\b(\d{{1,2}})(?:\s+({_MON}))?\s*(?:-|–|s\.?d\.?|sampai|hingga|to|until)\s*(\d{{1,2}})\s+({_MON})(?:\s+(20\d\d))?\b", re.I)
DATE_ONE_RX = re.compile(rf"\b(\d{{1,2}})\s+({_MON})(?:\s+(20\d\d))?\b", re.I)
UNTIL_RX = re.compile(rf"\b(?:hingga|sampai|until|berlaku\s+(?:hingga|sampai))\s+(\d{{1,2}})\s+({_MON})(?:\s+(20\d\d))?", re.I)


def event_type(text: str) -> tuple[str, str] | None:
    for code, label, rx in EVENT_TYPES:
        if rx.search(text or ""):
            return code, label
    return None


def classify_article(title: str, body: str, has_model: bool) -> str:
    """'event' | 'deal' | 'product'. Product = about a specific shoe (needs a valid model name)."""
    lead = f"{title}. {body[:1200]}"
    title_event = event_type(title)
    kind, _ = promo_details(title)
    if kind and not title_event:
        # "BUCCHERI Makassar tawarkan cashback & diskon 50%": a sale, even when held at a mall event
        launch = re.search(r"\b(rilis|luncur\w*|launch\w*|terbaru|new\s+release)\b", title, re.I)
        return "product" if (has_model and launch) else "deal"
    et = title_event or (event_type(lead) if EVENT_VERBS.search(lead) else None)
    if sports_event(title, body):
        return "event"
    if et and et[0] in ("LAUNCH_EVENT", "POPUP", "EXHIBITION", "STORE_OPENING", "COMMUNITY", "AMBASSADOR"):
        # "Ortuseight luncurkan Jogosala" is a product; "Ortuseight gelar launching event Jogosala di PIM" is an event
        if not (has_model and not event_type(title) and et[0] != "LAUNCH_EVENT"):
            return "event"
    if kind and not has_model:
        return "deal"
    if kind and has_model and DEAL_CONTEXT.search(title) and not re.search(r"\b(rilis|luncur|launch|baru|terbaru)\b", title, re.I):
        return "deal"
    return "product"


def _fmt_day(d: int, m: int, y: int | None) -> str:
    return f"{d} {MONTH_NAMES[m]}" + (f" {y}" if y else "")


def event_dates(text: str, year_hint: int) -> tuple[str | None, str | None, str | None]:
    """(label like '12–14 Dec 2026', start ISO, end ISO) from the first date or range in the text."""
    m = DATE_RANGE_RX.search(text or "")
    if m:
        d1, m1, d2, m2, y = int(m.group(1)), m.group(2), int(m.group(3)), MONTHS[m.group(4).lower()], m.group(5)
        mon1 = MONTHS[m1.lower()] if m1 else m2
        yr = int(y) if y else year_hint
        if 1 <= d1 <= 31 and 1 <= d2 <= 31:
            label = (f"{d1}–{d2} {MONTH_NAMES[m2]} {yr}" if mon1 == m2
                     else f"{_fmt_day(d1, mon1, None)} – {_fmt_day(d2, m2, yr)}")
            return label, f"{yr:04d}-{mon1:02d}-{d1:02d}", f"{yr:04d}-{m2:02d}-{d2:02d}"
    u = UNTIL_RX.search(text or "")
    if u:
        d, mo, y = int(u.group(1)), MONTHS[u.group(2).lower()], int(u.group(3)) if u.group(3) else year_hint
        if 1 <= d <= 31:
            return f"until {_fmt_day(d, mo, y)}", None, f"{y:04d}-{mo:02d}-{d:02d}"
    one = DATE_ONE_RX.search(text or "")
    if one:
        d, mo, y = int(one.group(1)), MONTHS[one.group(2).lower()], int(one.group(3)) if one.group(3) else year_hint
        if 1 <= d <= 31:
            iso = f"{y:04d}-{mo:02d}-{d:02d}"
            return _fmt_day(d, mo, y), iso, iso
    return None, None, None


def locations(text: str) -> list[str]:
    low = (text or "").lower()
    out: list[str] = []
    for v in VENUES:
        if re.search(rf"(?<![a-z]){re.escape(v)}(?![a-z])", low):
            name = v.upper() if len(v) <= 4 else v.title().replace("Bsd", "BSD").replace("Ice", "ICE")
            if name not in out:
                out.append(name)
    for c in CITIES:
        if re.search(rf"(?<![a-z]){re.escape(c)}(?![a-z])", low):
            name = "BSD" if c == "bsd" else ("Yogyakarta" if c == "jogja" else c.title())
            if name not in out and not any(name.lower() in o.lower() for o in out):
                out.append(name)
    return out[:6]


PERSON_RX = re.compile(
    r"(?:brand\s+ambassador|duta\s+merek|menggandeng|gandeng|berkolaborasi\s+dengan|kolaborasi\s+dengan|bersama)\s+"
    r"((?:[A-Z][\w'.-]+)(?:\s+[A-Z][\w'.-]+){0,2})")
COLLAB_RX = re.compile(r"\b[xX×]\s+((?:[A-Z0-9][\w'&.-]+)(?:\s+[A-Z0-9][\w'&.-]+){0,2})")


def partners(text: str, brand_words: set[str]) -> list[str]:
    out: list[str] = []
    for rx in (PERSON_RX, COLLAB_RX):
        for m in rx.finditer(text or ""):
            name = m.group(1).strip(" .,")
            words = name.lower().split()
            if not words or set(words) & brand_words or words[0] in JUNK_MODEL_WORDS:
                continue
            if name not in out:
                out.append(name)
    return out[:3]


# ---------------------------------------------------------------------------- model-name sanity
JUNK_MODEL_WORDS = {
    # verbs that headline writers put right after the brand
    "tawarkan", "hadirkan", "luncurkan", "gelar", "menggelar", "beri", "berikan", "perkenalkan", "rilis", "merilis",
    "hadir", "umumkan", "buka", "membuka", "resmikan", "ajak", "dukung", "raih", "catat", "gandeng", "jadi", "kembali",
    "siap", "bawa", "pamerkan", "tampilkan", "ungkap", "sambut", "rayakan", "berikan", "suguhkan", "hadirkan,",
    "perluas", "perkuat", "genjot", "incar", "bidik", "targetkan", "sasar", "punya", "tunjuk", "pilih", "lanjutkan",
    # promo / time words
    "promo", "diskon", "discount", "sale", "cashback", "end", "season", "akhir", "tahun", "awal", "bulan", "minggu",
    "harga", "spesial", "special", "gratis", "hemat", "murah", "ribu", "juta", "persen", "hingga", "mulai",
    # generic
    "sepatu", "koleksi", "collection", "seri", "series", "produk", "brand", "lokal", "terbaru", "baru", "new",
    "store", "toko", "gerai", "outlet", "cabang", "event", "acara", "the", "dan", "di", "ke", "untuk", "dengan",
    "ini", "itu", "yang", "tiga", "dua", "empat", "lima", "enam", "beberapa", "semua",
}


def is_junk_model(model: str | None, brand_prefix: str, brand_names: tuple[str, ...] = ()) -> bool:
    """True when what follows the brand is not a shoe model (city, verb, number, promo words...)."""
    if not model:
        return True
    rest = model.strip()
    for n in sorted({brand_prefix, *brand_names}, key=len, reverse=True):
        if n and rest.lower().startswith(n.lower()):
            rest = rest[len(n):].strip(" :-–")
            break
    words = re.findall(r"[\w'.-]+", rest.lower())
    if not words:
        return True
    if all(w in JUNK_MODEL_WORDS or w.isdigit() or w in CITIES for w in words):
        return True
    if words[0] in JUNK_MODEL_WORDS and words[0] not in {"x", "new"}:
        return True
    return " ".join(words) in CITIES


def featured_products(text: str, brand_prefix: str, catalog_names: list[str], brand_words: set[str]) -> list[str]:
    """Products the article names: store catalog names first, then '<Brand> <Model>' mentions."""
    low = (text or "").lower()
    out: list[str] = []
    for name in catalog_names:
        core = re.sub(rf"^{re.escape(brand_prefix.lower())}\s+", "", name.lower()).strip()
        toks = [t for t in re.findall(r"[a-z0-9]+", core) if len(t) >= 3 and t not in JUNK_MODEL_WORDS]
        if not toks:
            continue
        key = " ".join(toks[:2])
        if re.search(rf"(?<![a-z0-9]){re.escape(key)}(?![a-z0-9])", low):
            label = f"{brand_prefix} {' '.join(w.capitalize() if not any(c.isdigit() for c in w) else w.upper() for w in key.split())}"
            if label not in out:
                out.append(label)
    rx = re.compile(rf"\b{re.escape(brand_prefix)}\s+((?:[A-Z0-9][\w'.-]*)(?:\s+[A-Z0-9][\w'.-]*){{0,2}})")
    for m in rx.finditer(text or ""):
        cand = m.group(1).strip(" .,")
        words = cand.lower().split()
        if not words or words[0] in JUNK_MODEL_WORDS or set(words) & brand_words or words[0] in CITIES:
            continue
        cand = " ".join(w for w in cand.split() if w.lower() not in JUNK_MODEL_WORDS)
        label = f"{brand_prefix} {cand}".strip()
        if cand and label not in out and not any(label.lower() in o.lower() for o in out):
            out.append(label)
    return out[:5]


@dataclass
class EventSighting:
    """One article (or one shared post) about a brand event or a brand-wide deal."""
    kind: str  # "event" | "deal"
    brand_id: str
    brand_name: str
    is_top_100: bool
    title: str
    url: str
    publisher: str
    published: str | None
    tier: str
    type_code: str
    type_label: str
    date_label: str | None = None
    start: str | None = None
    end: str | None = None
    places: list[str] = field(default_factory=list)
    featured: list[str] = field(default_factory=list)
    brands: list[str] = field(default_factory=list)  # festivals: local footwear brands taking part
    partners: list[str] = field(default_factory=list)
    deal: str | None = None
    prices: list[str] = field(default_factory=list)
    images: list[str] = field(default_factory=list)
    spotted: bool = False
