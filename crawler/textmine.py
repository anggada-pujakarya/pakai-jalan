"""Text mining helpers driven by keywords.json: status, dates, model names, materials,
sizes, prices, categories and image filtering. Nothing here invents data: every value
is either found in the source text or returned empty/None."""
from __future__ import annotations

import re
from datetime import date
from urllib.parse import urljoin, urlparse, urlunparse

from common import clean_ws, contains_term, find_terms, norm, today_jakarta

CATEGORIES = [
    "Formal/Dress", "Sneakers & Running", "Sandal", "Outdoor & Mountain",
    "Safety Shoes", "Football & Futsal", "Basketball",
]

CATEGORY_HINTS: list[tuple[str, list[str]]] = [
    ("Safety Shoes", ["sepatu safety", "safety shoes", "safety boots", "steel toe", "ujung besi", "sni 7079", "sepatu kerja"]),
    ("Football & Futsal", ["futsal", "sepatu bola", "football boots", "soccer", "sepak bola", "fg", "turf"]),
    ("Basketball", ["sepatu basket", "basketball", "basket", "hoops", "dbl"]),
    ("Outdoor & Mountain", ["sepatu gunung", "hiking", "trekking", "trail", "outdoor", "pendakian", "mountain", "gore-tex"]),
    ("Sandal", ["sandal", "sendal", "slides", "slide", "flip flop", "selop", "recovery sandal", "clogs"]),
    ("Formal/Dress", ["pantofel", "oxford", "derby", "loafer", "loafers", "brogue", "chelsea boots", "boots", "heels",
                       "flatshoes", "flat shoes", "mules", "slingback", "mary jane", "monk strap", "formal", "goodyear welt", "handwelted"]),
    ("Sneakers & Running", ["sepatu lari", "running", "runner", "sneakers", "sneaker", "kets", "lari", "marathon", "jogging"]),
]

ID_STOPWORDS = {
    "resmi", "rilis", "merilis", "meluncurkan", "luncurkan", "meluncur", "hadirkan", "menghadirkan", "kenalkan",
    "memperkenalkan", "terbaru", "baru", "koleksi", "edisi", "sepatu", "sandal", "sendal", "sneakers", "sneaker",
    "lokal", "brand", "merek", "untuk", "dengan", "yang", "dan", "di", "ke", "dari", "ini", "itu", "jadi", "kini",
    "bakal", "akan", "segera", "siap", "hadir", "tampil", "intip", "bocoran", "rumor", "teaser", "kolaborasi",
    "gandeng", "bareng", "bersama", "x", "harga", "spesifikasi", "review", "ulasan", "cek", "simak", "berikut",
    "inilah", "ternyata", "begini", "cara", "tips", "launching", "launch", "new", "the", "drop", "drops", "pre-order",
    "preorder", "series", "seri", "versi", "warna", "colorway", "indonesia", "asal", "bandung", "jakarta", "surabaya",
    "pertama", "terbatas", "limited", "edition", "official", "officially", "release", "releases", "unveils",
    "introduces", "launches", "first", "look", "now", "available", "on", "in", "of", "for", "a", "an", "is", "its",
    "sold", "out", "ludes", "terjual", "habis", "viral", "laris", "makin", "lebih", "paling", "keren", "cocok",
    "sebagai", "pakai", "dipakai", "lari", "basket", "futsal", "gunung", "safety", "boots", "boot", "shoes",
    "footwear", "pria", "wanita", "anak", "rp", "ribu", "juta", "tahun", "2024", "2025", "2026", "2027",
}

# Descriptive words that are never a model name on their own ("Boots Kulit Baru" is not a model)
GENERIC_DESCRIPTORS = {
    "kulit", "kanvas", "karet", "suede", "mesh", "model", "desain", "gaya", "spesial", "khusus", "cantik",
    "nyaman", "murah", "mewah", "unik", "futuristis", "elegan", "sporty", "casual", "kasual", "harian", "kerja",
    "sekolah", "kuliah", "kantor", "pesta", "santai", "hitam", "putih", "merah", "biru", "hijau", "lucu",
    "stylish", "trendi", "kekinian", "ringan", "empuk", "tahan", "air", "anti", "slip", "original", "asli",
    "pelari", "pendaki", "pemain", "atlet", "timnas", "persib", "persija", "hadiah", "promo", "diskon",
    "jalan", "toko", "lokasi", "store", "flagship", "gerai", "outlet", "mall", "plaza", "butik", "showroom",
    "mulai", "ribu", "ribuan", "juta", "jutaan", "persen", "harga", "ukuran", "nomor", "halaman", "all",
    "jepang", "korea", "china", "tiongkok", "amerika", "eropa", "singapura", "malaysia", "thailand", "vietnam",
    "australia", "inggris", "prancis", "jerman", "italia", "belanda", "asia", "dunia", "global", "internasional",
    "nasional", "teknologi", "inovasi", "performa", "performance", "kualitas", "produk", "pasar",
}
PLACE_PREPOSITIONS = {"di", "ke", "dari", "in", "at", "from", "to"}

# Non-footwear items not covered by keywords.json (bags, accessories, etc.)
EXTRA_NON_FOOTWEAR = [
    "handbag", "hand bag", "tas", "bag", "pouch", "clutch", "purse", "card holder", "keychain", "gantungan kunci",
    "masker", "scarf", "syal", "hijab", "kerudung", "gelang", "kalung", "cincin", "jam tangan", "payung",
    "umbrella", "gift card", "voucher", "kemeja", "dress", "rok", "blouse", "tumbler",
    "jersey", "baju", "kaos", "t-shirt", "tshirt", "hoodie", "jaket", "jacket", "celana", "arm sleeve",
    "pants", "shorts", "socks", "kaos kaki", "topi", "legging", "singlet",
    "paperbag", "paper bag", "kipas", "hand fan", "paddle fan", "gantungan kunci", "keychain", "sticker", "stiker",
    "lanyard", "dompet", "wallet", "masker", "botol", "bottle", "handuk", "towel", "poster", "gift box", "kotak sepatu",
    "conditioner", "shoe cleaner", "cleaning kit", "semir", "shoe polish", "tali sepatu", "shoelace",
    "ankle brace", "knee pad", "deker", "penyangga", "decker", "shin guard", "sarung tangan", "glove",
    # apparel & accessories some shoe brands also sell (e.g. "VAIA Maurice Shirt")
    "shirt", "tee", "polo", "sweater", "sweatshirt", "crewneck", "cardigan", "outer", "outerwear", "vest", "rompi",
    "windbreaker", "parka", "trousers", "chino", "jogger pants", "cap", "hat", "beanie", "bucket hat", "tote",
    "backpack", "ransel", "sling bag", "waist bag", "apron", "sarung", "pajama", "piyama", "underwear", "boxer",
    # shoe care & accessories, custom-order add-ons, home goods (e.g. "Sagara Squadron Leather Patches",
    # "Sagara X Siege Incense Holder", "Sagara OUTSOLE - Vibram", "CONSTRUCTION - Norvegese")
    "patch", "patches", "incense", "holder", "candle", "lanyard", "pin", "sticker", "poster", "mug", "tumbler",
    "shoe tree", "shoetree", "shoe horn", "shoehorn", "shoe care", "polish", "semir", "wax", "brush", "sikat",
    "cleaner", "deodorizer", "care kit", "dubbin", "conditioner", "laces", "tali sepatu", "shoelace", "insole",
    "outsole", "midsole", "construction", "leather swatch", "gift card", "voucher",
]
# custom-order option pages: "Sagara UPPER - Horween…", "OUTSOLE - Vibram", "CONSTRUCTION - Norvegese"
ADDON_TITLE_RX = re.compile(r"\b(UPPER|OUTSOLE|MIDSOLE|INSOLE|CONSTRUCTION|LEATHER|LINING|HEEL|TOE ?CAP|EYELETS?|HARDWARE|LACES)\s*[-–:]")
ACRONYM_STOP = {
    "TKDN", "UMKM", "SNI", "BUMN", "RI", "JNE", "IKM", "DKI", "PT", "CV", "CEO", "IG", "TV", "USD", "IDR", "SD",
    "SMP", "SMA", "HUT", "UMR", "PON", "KONI", "PSSI", "DPR", "OJK", "BPOM", "MUI", "WIB", "FIFA", "AFF", "NBA",
}
LEADING_GENERIC = {
    "sepatu", "sandal", "sendal", "sneakers", "sneaker", "boots", "boot", "basket", "futsal", "bola", "lari",
    "running", "gunung", "hiking", "safety", "pria", "wanita", "anak", "kids", "men", "women", "unisex", "new",
    "original", "official", "casual", "slip", "on", "flat", "shoes", "loafers", "heels", "olahraga", "sport",
}
LISTICLE = re.compile(
    r"^\s*((\d+|dua|tiga|empat|lima|enam|tujuh|delapan|sembilan|sepuluh|sederet|segudang|beberapa|sejumlah)\s+"
    r"(rekomendasi|sepatu|sandal|sendal|sneakers|brand|merek|merk|deretan|daftar|pilihan|tips|cara|model|jenis|"
    r"produk|alasan|fakta)|rekomendasi|daftar|deretan|kumpulan|pilihan)\b",
    re.IGNORECASE,
)

WEAK_RUMOR = {"intip", "dinantikan", "antisipasi", "sample", "sampel awal", "prototype", "first look"}
AVAILABILITY_HINTS = ["harga", "review", "ulasan", "spesifikasi", "dijual", "beli", "tersedia", "cocok untuk",
                      "unboxing", "first impression", "price", "where to buy"]

MODEL_TOKEN = re.compile(r"^(?:[A-Z0-9][\w\-\.'’+/]*|[a-z]+[A-Z0-9][\w\-]*)$")


class TextMiner:
    def __init__(self, keywords: dict):
        self.kw = keywords
        self.footwear_terms: list[str] = keywords.get("footwear_context_terms", [])
        self.non_footwear: list[str] = list(keywords.get("non_footwear_exclusions", [])) + EXTRA_NON_FOOTWEAR
        rel = keywords.get("release_signals", {})
        rum = keywords.get("rumor_signals", {})
        self.release_signals = list(rel.get("id", [])) + list(rel.get("en", []))
        self.rumor_signals = list(rum.get("id", [])) + list(rum.get("en", []))
        dp = keywords.get("date_parsing", {})
        self.months: dict[str, int] = dp.get("indonesian_months", {})
        self.months.update({
            "january": 1, "february": 2, "march": 3, "may": 5, "june": 6, "july": 7, "august": 8,
            "october": 10, "december": 12, "aug": 8, "oct": 10, "dec": 12,
        })
        self.date_regexes = [re.compile(p, re.IGNORECASE) for p in dp.get("release_date_regexes", [])]
        self.materials: dict[str, list[str]] = keywords.get("materials_lexicon", {})
        sp = keywords.get("size_patterns", {})
        # Leading guard so 'eu' / 'us' only match as standalone words
        self.size_regexes = [re.compile(r"(?<![a-z])" + p, re.IGNORECASE) for p in sp.get("range_regexes", [])]
        self.eu_min = int(sp.get("valid_eu_min", 34))
        self.eu_max = int(sp.get("valid_eu_max", 50))
        origin = keywords.get("indonesian_origin_verification", {})
        self.origin_signals: list[str] = origin.get("positive_origin_signals", [])
        self.cities: list[str] = origin.get("indonesian_cities", [])
        self.foreign_disqualifiers: list[str] = origin.get("foreign_origin_disqualifiers", [])
        imf = keywords.get("image_filters", {})
        self.img_reject = [s.lower() for s in imf.get("rejected_url_substrings", [])]
        self.img_reject_ext = [s.lower() for s in imf.get("rejected_extensions", [])]
        self.img_min_w = int(imf.get("min_width_px", 300))
        self.img_min_h = int(imf.get("min_height_px", 250))
        self.img_max = int(imf.get("target_images_max", 3))

    # ------------------------------------------------------------------ footwear
    def is_footwear_text(self, text: str) -> bool:
        return any(contains_term(text, t) for t in self.footwear_terms)

    def is_non_footwear_product(self, title: str, extra: str = "") -> bool:
        """True when a product title/type names a non-footwear item and no footwear word."""
        hay = f"{title} {extra}"
        if ADDON_TITLE_RX.search(title or ""):
            return True
        if not find_terms(hay, self.non_footwear):
            return False
        return not self.is_footwear_text(title)

    # ------------------------------------------------------------------ status
    def classify_status(self, title: str, body: str = "", release_date: str | None = None) -> str:
        t_rumor = find_terms(title, self.rumor_signals)
        t_release = find_terms(title, self.release_signals)
        # "Intip Teknologi, Harga dan Ulasannya" is a review of a shoe on sale, not a rumor
        if t_rumor and all(r.lower() in WEAK_RUMOR for r in t_rumor) and find_terms(title, AVAILABILITY_HINTS):
            t_rumor = []
        if release_date and len(release_date) == 10:
            try:
                if date.fromisoformat(release_date) > today_jakarta():
                    return "RUMOR"  # announced but not yet generally available
            except ValueError:
                pass
        if t_rumor and not t_release:
            return "RUMOR"
        if t_release:
            return "CONFIRMED_RELEASE"
        lead = body[:1500]
        available = bool(find_terms(f"{title} {lead}", AVAILABILITY_HINTS))
        b_rumor = len([r for r in find_terms(lead, self.rumor_signals) if not (available and r.lower() in WEAK_RUMOR)])
        b_release = len(find_terms(lead, self.release_signals))
        if b_rumor > b_release:
            return "RUMOR"
        return "CONFIRMED_RELEASE"

    # ------------------------------------------------------------------ dates
    def _month_num(self, word: str) -> int | None:
        return self.months.get(word.lower().strip("."))

    def parse_date_phrase(self, phrase: str) -> tuple[str | None, str | None]:
        """'15 Desember 2026' -> ('2026-12-15', None); 'Februari 2026' -> (None, 'Feb 2026')."""
        phrase = clean_ws(phrase)
        m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", phrase)
        if m:
            try:
                return date(int(m[1]), int(m[2]), int(m[3])).isoformat(), None
            except ValueError:
                return None, None
        m = re.fullmatch(r"(\d{1,2})\s+([A-Za-z\.]+)\s+(\d{4})", phrase)
        if m:
            mon = self._month_num(m[2])
            if mon:
                try:
                    return date(int(m[3]), mon, int(m[1])).isoformat(), None
                except ValueError:
                    return None, None
            return None, None
        m = re.fullmatch(r"([A-Za-z\.]+)\s+(\d{4})", phrase)
        if m:
            mon = self._month_num(m[1])
            if mon:
                names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
                return None, f"{names[mon - 1]} {m[2]}"
        return None, None

    def extract_release_date(self, text: str) -> tuple[str | None, str | None]:
        """Returns (iso_date, month_display). Only dates near release words count."""
        for rx in self.date_regexes:
            for m in rx.finditer(text or ""):
                iso, display = self.parse_date_phrase(m.group(1))
                if iso or display:
                    year = int((iso or display or "0")[-4:] if display else iso[:4])
                    if abs(year - today_jakarta().year) <= 2:
                        return iso, display
        return None, None

    # ------------------------------------------------------------------ materials / sizes / price
    def extract_materials(self, text: str) -> list[str]:
        found: list[str] = []
        for label, terms in self.materials.items():
            if any(contains_term(text, t) for t in terms):
                found.append(label)
        return found

    CM_RANGE_RX = re.compile(r"(?<![\d.])(\d{2}(?:[.,]5)?)\s*(?:-|–|s/?d|sampai|to)\s*(\d{2}(?:[.,]5)?)\s*cm\b", re.I)

    def extract_sizes(self, text: str) -> str | None:
        found = self._extract_sizes(text)
        if found:
            return found
        m = self.CM_RANGE_RX.search(text or "")
        if m:
            lo, hi = float(m.group(1).replace(",", ".")), float(m.group(2).replace(",", "."))
            if 15 <= lo < hi <= 36:
                return f"CM {m.group(1)} - {m.group(2)}"
        return None

    def _extract_sizes(self, text: str) -> str | None:
        for i, rx in enumerate(self.size_regexes):
            m = rx.search(text or "")
            if not m:
                continue
            lo, hi = m.group(1), m.group(2)
            try:
                flo, fhi = float(lo), float(hi)
            except ValueError:
                continue
            if fhi <= flo:
                continue
            if i == 0:
                if not (self.eu_min <= flo <= self.eu_max and self.eu_min <= fhi <= self.eu_max):
                    continue
                return f"EU {lo} - {hi}"
            prefix = "US" if i == 1 else "UK"
            return f"{prefix} {lo} - {hi}"
        return None

    PROMO_RX = re.compile(
        r"\b(diskon|discount|promo|sale|flash\s*sale|midnight\s*sale|clearance|potongan\s+harga|cashback|"
        r"harbolnas|payday\s*sale|buy\s*1\s*get\s*1|b1g1|beli\s*1\s*gratis\s*1|\d{1,2}\s*%\s*off|"
        r"\d{1,2}\.\d{1,2}\s*sale|harga\s+spesial|special\s+price)\b",
        re.IGNORECASE,
    )

    @classmethod
    def is_promo(cls, text: str) -> bool:
        """Discount / sale wording (headline or lead). 'Pre-order' alone is not a promo."""
        return bool(cls.PROMO_RX.search(text or ""))

    @staticmethod
    def sizes_from_values(values: list[str]) -> str | None:
        """Summarise live variant sizes (e.g. Shopify) into 'EU 39 - 44' or a short list."""
        nums: list[float] = []
        cms: list[float] = []
        labels: list[str] = []
        for v in values:
            v = str(v).strip()
            cm = re.search(r"(?<![\d.])(1[5-9]|2\d|3[0-6])(?:[.,]5)?\s*cm\b", v, re.I)
            if cm:  # foot length (e.g. "29 cm"), kept as CM so the app can convert it
                cms.append(float(cm.group(0).lower().replace("cm", "").replace(",", ".").strip()))
                continue
            m = re.search(r"(?<![\d.])(3[4-9]|4\d|5[0-2])(?:[.,]5)?(?![\d])", v)
            if m:
                nums.append(float(m.group(0).replace(",", ".")))
            elif re.fullmatch(r"(XXS|XS|S|M|L|XL|XXL|\d{1,2}(?:\.5)?)", v, re.IGNORECASE):
                labels.append(v.upper())
        fmt = lambda x: str(int(x)) if x.is_integer() else str(x)
        if nums:
            nums = sorted(set(nums))
            if len(nums) == 1:
                return f"EU {fmt(nums[0])}"
            return f"EU {fmt(nums[0])} - {fmt(nums[-1])}"
        if cms:
            cms = sorted(set(cms))
            return f"CM {fmt(cms[0])}" if len(cms) == 1 else f"CM {fmt(cms[0])} - {fmt(cms[-1])}"
        if labels:
            uniq = list(dict.fromkeys(labels))
            return ", ".join(uniq[:8])
        return None

    @staticmethod
    def extract_price_idr(text: str) -> str | None:
        m = re.search(r"Rp\.?\s?(\d{1,3}(?:[.,]\d{3})+|\d{5,8})(?![\d])", text or "")
        if not m:
            return None
        digits = re.sub(r"\D", "", m.group(1))
        if not digits:
            return None
        val = int(digits)
        if val < 20_000 or val > 50_000_000:
            return None
        return format_idr(val)

    # ------------------------------------------------------------------ category
    def infer_category(self, text: str, default: str) -> str:
        """Brand category unless the text clearly says otherwise (e.g. an EIGER sandal)."""
        scores: dict[str, int] = {}
        for cat, hints in CATEGORY_HINTS:
            scores[cat] = sum(1 for h in hints if contains_term(text, h))
        best = max(scores.items(), key=lambda kv: kv[1])
        if best[1] == 0:
            return default if default in CATEGORIES else "Sneakers & Running"
        if scores.get(default, 0) >= best[1]:
            return default
        return best[0]

    # ------------------------------------------------------------------ model names
    @staticmethod
    def is_listicle(title: str) -> bool:
        return bool(LISTICLE.search(title or ""))

    @staticmethod
    def _title_case_heavy(title: str) -> bool:
        words = [w for w in re.findall(r"[A-Za-z][A-Za-z'’\-]+", title) if len(w) > 3]
        if not words:
            return False
        caps = sum(1 for w in words if w[0].isupper())
        return caps / len(words) >= 0.6

    @staticmethod
    def _proper_noun_in_body(tok: str, body: str) -> bool:
        """Capitalised mid-sentence in normal prose (and not more often lowercase) → proper noun."""
        if not body:
            return False
        caps = len(re.findall(r"(?<=[a-z,;:] )" + re.escape(tok) + r"(?![\w])", body))
        lower = len(re.findall(r"(?<![\w])" + re.escape(tok.lower()) + r"(?![\w])", body))
        return caps >= 2 and caps > lower  # a real model name is repeated, capitalised, in the article

    def _token_evidence(self, tok: str, title_case: bool, body: str, known: set[str]) -> str:
        """'strong' (code/digits/ALL-CAPS/known model word), 'weak' (proper noun), 'cap' (capitalised
        but unproven) or '' (not a model word)."""
        lt = tok.lower().strip(".")
        if lt in known:
            return "strong"
        if lt in ID_STOPWORDS or lt in GENERIC_DESCRIPTORS or tok.upper() in ACRONYM_STOP or len(tok) > 20:
            return ""
        if re.match(r"(?i)rp\.?\d", tok) or re.fullmatch(r"\d{1,3}([.,]\d{3})+([.,]\d+)?", tok):
            return ""  # prices like Rp189.900 / 99.900
        if any(ch.isdigit() for ch in tok):
            if re.fullmatch(r"\d{1,2}|(19|20)\d\d|\d+%", tok):
                return ""  # small numbers, years, percentages
            return "strong"
        if len(tok) >= 2 and tok.isupper() and tok.isalnum():
            return "strong"
        if re.search(r"[a-z][A-Z]", tok) and len(re.findall(r"[A-Z]", tok)) <= 3:
            return "strong"
        if not tok[:1].isupper():
            return ""
        if not title_case or self._proper_noun_in_body(tok, body):
            return "weak"
        return "cap"

    def extract_model_name(
        self, title: str, brand_prefix: str, brand_aliases: list[str], body: str = "",
        known_models: list[str] | None = None,
    ) -> str | None:
        """Proper-noun model phrase near the brand in a headline, e.g. 'Kanky NXT SPD-01'.

        `brand_aliases` should be brand *names* only. In Title-Case headlines a plain capitalised
        word only counts when the article body also treats it as a proper noun; tokens with digits,
        ALL-CAPS codes, or known model words from the brand config always count."""
        title = re.split(r"\s+[\-–—|]\s+(?=[^\-–—|]+$)", title)[0]  # drop ' - Publisher'
        title = re.sub(r"[\"“”‘’«»]", " ", title)
        collab = self._collab_name(title, brand_prefix)
        if collab:
            return collab
        brand_words = set()
        for a in brand_aliases + [brand_prefix]:
            for w in re.findall(r"[\w\-]+", a.lower()):
                brand_words.add(w)
        # Model words from config aliases: only words AFTER the brand ("Kanky NXT" → NXT);
        # aliases like "House of Donatello" are alternative brand names, not models.
        known: set[str] = set()
        for km in known_models or []:
            words = re.findall(r"[\w\-]+", km.lower())
            idx = next((i for i, w in enumerate(words) if w in brand_words), -1)
            if idx < 0:
                continue
            for w in words[idx + 1:]:
                if w not in brand_words and w not in ID_STOPWORDS and w not in GENERIC_DESCRIPTORS and len(w) > 1:
                    known.add(w)
        title_case = self._title_case_heavy(title)
        tokens = re.findall(r"[\w][\w\-\.'’+/]*", title)
        low_tokens = [t.lower() for t in tokens]
        prefix_first = brand_prefix.split()[0].lower() if brand_prefix else ""
        pos = next((i for i, t in enumerate(low_tokens) if t == prefix_first or t in brand_words), -1)
        ev = [
            "" if tok.lower().strip(".") in brand_words else self._token_evidence(tok, title_case, body, known)
            for tok in tokens
        ]
        # The first word of a sentence-case headline is capitalised anyway: needs body evidence
        if ev and ev[0] == "weak" and not title_case and not self._proper_noun_in_body(tokens[0], body):
            ev[0] = "cap"
        # An unproven capitalised word right next to a model code is part of the name ("Trancetopia FW26")
        okf = [
            e in ("strong", "weak")
            or (e == "cap" and ((i > 0 and ev[i - 1] == "strong") or (i + 1 < len(ev) and ev[i + 1] == "strong")))
            for i, e in enumerate(ev)
        ]
        runs: list[tuple[int, list[str]]] = []
        cur: list[str] = []
        for i, tok in enumerate(tokens):
            ok = okf[i]
            if ok:
                cur.append(tok.strip(".,:;"))
            else:
                if cur:
                    runs.append((i - len(cur), list(cur)))
                cur = []
        if cur:
            runs.append((len(tokens) - len(cur), list(cur)))
        # A capitalised run right after "di/ke/dari" is a place ("laris di Jepang", "di Pacific Place")
        runs = [
            r for r in runs
            if not (r[0] > 0 and low_tokens[r[0] - 1] in PLACE_PREPOSITIONS
                    and not any(ev[r[0] + k] == "strong" for k in range(len(r[1]))))
        ]
        if not runs:
            return None

        def dist(run: tuple[int, list[str]]) -> int:
            start = run[0]
            if pos < 0:
                return start
            return (start - pos) if start > pos else 100 + (pos - start)

        best = min(runs, key=dist)[1][:4]
        phrase = " ".join(best).strip(" .,:;")
        if len(phrase) < 2 or phrase.lower() in ID_STOPWORDS:
            return None
        return f"{brand_prefix} {phrase}".strip()

    @staticmethod
    def _collab_name(title: str, brand_prefix: str) -> str | None:
        """'Ventela x Pokemon Edisi Baru' -> 'Ventela x Pokemon' (collab marker kept)."""
        if not brand_prefix:
            return None
        m = re.search(r"(?i)(?<![\w])" + re.escape(brand_prefix) + r"\s+(?:x|×)\s+(.+)$", title)
        if not m:
            return None
        partner: list[str] = []
        for tok in re.findall(r"[\w][\w\-\.'’+&]*", m.group(1)):
            lt = tok.lower()
            if lt in ID_STOPWORDS or lt in GENERIC_DESCRIPTORS or not (tok[0].isupper() or tok[0].isdigit()):
                break
            partner.append(tok)
            if len(partner) >= 3:
                break
        if not partner:
            return None
        return f"{brand_prefix} x {' '.join(partner)}"

    @staticmethod
    def clean_product_title(title: str, brand_prefix: str) -> str:
        """Store titles → '<Brand> <model>':
        'Sepatu Basket Ballerbro BB PRO 2' → 'Ballerbro BB PRO 2'
        'PAULMAY - Sepatu Sneakers Mono Series' → 'Paulmay Mono Series'
        'Ilona Flat Shoes - Dianable' → 'Dianable Ilona Flat Shoes'"""
        t = clean_ws(re.sub(r"\s*[\|–—]\s*.*$", "", title or ""))
        m = re.match(r"^(.*\S)\s+-\s+(.{1,40})$", t)
        if m and brand_prefix and brand_prefix.lower() in m.group(2).lower():
            t = m.group(1)
        low = t.lower()
        p = (brand_prefix or "").lower()
        idx = low.find(p) if p else -1
        if idx >= 0 and all(w in LEADING_GENERIC for w in re.findall(r"[a-z]+", low[:idx])):
            rest = t[idx + len(p):]
        else:
            rest = t
        words = rest.strip(" -–—:|,").split()
        while len(words) > 1 and words[0].lower().strip(",") in LEADING_GENERIC:
            words = words[1:]
        body = " ".join(words)
        return (f"{brand_prefix} {body}".strip() if brand_prefix else body)[:90]

    @staticmethod
    def headline_name(title: str, brand_prefix: str) -> str:
        """Fallback card title from a headline (no model found): keep the headline readable."""
        t = clean_ws(re.split(r"\s+[\-–—|]\s+(?=[^\-–—|]+$)", title or "")[0])
        if brand_prefix and brand_prefix.lower() not in t.lower():
            t = f"{brand_prefix}: {t}"
        return t[:90]

    # ------------------------------------------------------------------ origin signals
    def origin_evidence(self, sentence: str) -> bool:
        s = sentence.lower()
        if any(contains_term(s, f) for f in self.foreign_disqualifiers):
            return False
        if any(contains_term(s, sig) for sig in self.origin_signals):
            return True
        for city in self.cities:
            if re.search(r"(asal|dari|berbasis di|bermarkas di|lahir di|based in|from)\s+" + re.escape(city) + r"\b", s):
                return True
        return False

    def foreign_evidence(self, text: str) -> bool:
        return any(contains_term(text, f) for f in self.foreign_disqualifiers)

    # ------------------------------------------------------------------ images
    def image_ok(self, url: str | None, width: int | None = None, height: int | None = None) -> bool:
        if not url or not url.startswith(("http://", "https://")) or len(url) > 1200:
            return False
        parsed = urlparse(url)
        path = parsed.path.lower()
        if any(path.endswith(ext) for ext in self.img_reject_ext):
            return False
        if "data:image" in url:
            return False
        # Token-level matching: 'ads' must not reject '/uploads/', 'icon' must not reject 'silicone'
        hay = f"{parsed.netloc.lower()}{path}"
        raw_tokens = set(re.split(r"[^a-z0-9]+", hay))
        # plural forms count too ("banners", "logos"), plus Indonesian ad/promo markers
        tokens = raw_tokens | {t[:-1] for t in raw_tokens if t.endswith("s") and len(t) > 3}
        if tokens & {"iklan", "advertorial", "inject", "sponsored", "thumbnail_default", "promo_banner"}:
            return False
        for bad in self.img_reject:
            if re.search(r"[^a-z0-9]", bad):
                if bad in hay:
                    return False
            elif bad in tokens:
                return False
        if width is not None and width < self.img_min_w:
            return False
        if height is not None and height < self.img_min_h:
            return False
        return True

    @staticmethod
    def normalize_image_url(url: str, base: str | None = None) -> str:
        url = (url or "").strip()
        if url.startswith("//"):
            url = "https:" + url
        if base and not url.startswith(("http://", "https://")):
            url = urljoin(base, url)
        if url.startswith("http://"):
            url = "https://" + url[7:]
        return url

    @staticmethod
    def image_key(url: str) -> str:
        """Dedupe key: same file at different CDN sizes counts once."""
        p = urlparse(url)
        path = re.sub(r"[_-]\d{2,4}x\d{2,4}(?=\.\w+$)", "", p.path.lower())
        path = re.sub(r"/(w|h|q|s)_\d+[^/]*", "", path)
        return urlunparse(("", p.netloc.lower().replace("www.", ""), path, "", "", ""))

    def pick_images(self, candidates: list[str], limit: int | None = None) -> list[str]:
        limit = limit or self.img_max
        out: list[str] = []
        keys: set[str] = set()
        for u in candidates:
            if not u:
                continue
            k = self.image_key(u)
            if k in keys:
                continue
            keys.add(k)
            out.append(u)
            if len(out) >= limit:
                break
        return out


def format_idr(value: int | float) -> str:
    return "Rp " + f"{int(round(value)):,}".replace(",", ".")
