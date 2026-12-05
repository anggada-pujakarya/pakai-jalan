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

MODEL_TOKEN = re.compile(r"^(?:[A-Z0-9][\w\-\.'’+/]*|[a-z]+[A-Z0-9][\w\-]*)$")


class TextMiner:
    def __init__(self, keywords: dict):
        self.kw = keywords
        self.footwear_terms: list[str] = keywords.get("footwear_context_terms", [])
        self.non_footwear: list[str] = keywords.get("non_footwear_exclusions", [])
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
        if not find_terms(hay, self.non_footwear):
            return False
        return not self.is_footwear_text(title)

    # ------------------------------------------------------------------ status
    def classify_status(self, title: str, body: str = "", release_date: str | None = None) -> str:
        t_rumor = find_terms(title, self.rumor_signals)
        t_release = find_terms(title, self.release_signals)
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
        b_rumor = len(find_terms(lead, self.rumor_signals))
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

    def extract_sizes(self, text: str) -> str | None:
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

    @staticmethod
    def sizes_from_values(values: list[str]) -> str | None:
        """Summarise live variant sizes (e.g. Shopify) into 'EU 39 - 44' or a short list."""
        nums: list[float] = []
        labels: list[str] = []
        for v in values:
            v = str(v).strip()
            m = re.search(r"(?<![\d.])(3[4-9]|4\d|50)(?:[.,]5)?(?![\d])", v)
            if m:
                nums.append(float(m.group(0).replace(",", ".")))
            elif re.fullmatch(r"(XXS|XS|S|M|L|XL|XXL|\d{1,2}(?:\.5)?)", v, re.IGNORECASE):
                labels.append(v.upper())
        if nums:
            nums = sorted(set(nums))
            fmt = lambda x: str(int(x)) if x.is_integer() else str(x)
            if len(nums) == 1:
                return f"EU {fmt(nums[0])}"
            return f"EU {fmt(nums[0])} - {fmt(nums[-1])}"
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
    def extract_model_name(self, title: str, brand_prefix: str, brand_aliases: list[str]) -> str | None:
        """Proper-noun model phrase near the brand in a headline, e.g. 'Kanky NXT SPD-01'.

        `brand_aliases` should be brand *names* only (not model aliases such as 'Kanky NXT')."""
        title = re.split(r"\s+[\-–—|]\s+(?=[^\-–—|]+$)", title)[0]  # drop ' - Publisher'
        title = re.sub(r"[\"“”‘’«»]", " ", title)
        brand_words = set()
        for a in brand_aliases + [brand_prefix]:
            for w in re.findall(r"[\w\-]+", a.lower()):
                brand_words.add(w)
        tokens = re.findall(r"[\w][\w\-\.'’+/]*", title)
        # locate brand position
        pos = -1
        low_tokens = [t.lower() for t in tokens]
        prefix_first = brand_prefix.split()[0].lower() if brand_prefix else ""
        for i, t in enumerate(low_tokens):
            if t == prefix_first or t in brand_words:
                pos = i
                break
        runs: list[list[str]] = []
        cur: list[str] = []
        for i, tok in enumerate(tokens):
            lt = tok.lower().strip(".")
            is_brand = lt in brand_words
            ok = (
                not is_brand
                and lt not in ID_STOPWORDS
                and MODEL_TOKEN.match(tok) is not None
                and not re.fullmatch(r"\d{1,2}", tok)
            )
            if ok:
                cur.append(tok)
            else:
                if cur:
                    runs.append((i - len(cur), list(cur)))  # type: ignore[arg-type]
                cur = []
        if cur:
            runs.append((len(tokens) - len(cur), list(cur)))  # type: ignore[arg-type]
        if not runs:
            return None
        # prefer the run closest after the brand mention
        def dist(run):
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
    def clean_product_title(title: str, brand_prefix: str) -> str:
        t = clean_ws(re.sub(r"\s*[\|–—]\s*.*$", "", title or ""))
        t = re.sub(r"(?i)^(sepatu|sandal|sendal)\s+", "", t)
        if not norm(t).startswith(norm(brand_prefix)):
            t = f"{brand_prefix} {t}"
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
        tokens = set(re.split(r"[^a-z0-9]+", hay))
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
