"""Repo-hosted assets: square white-background brand logos and manual product-photo overrides.

Logos live in data/logos/<brand_id>.png and are served from raw.githubusercontent.com, so the
app shows identical, square, white-backed logos for every brand. Manual logos (from the user's
Google Drive folder, see config/brand_logos.json) always win over logos the crawler finds."""
from __future__ import annotations

import hashlib
import io
import os
import re

from common import CONFIG_DIR, DATA_DIR, load_json, save_json

REPO_SLUG = os.environ.get("GITHUB_REPOSITORY") or "anggada-pujakarya/pakai-jalan"
RAW_BASE = f"https://raw.githubusercontent.com/{REPO_SLUG}/main/data/"
LOGO_DIR = os.path.join(DATA_DIR, "logos")
LOGO_MANIFEST = os.path.join(LOGO_DIR, "manifest.json")
IMAGE_DIR = os.path.join(DATA_DIR, "images")
IMAGE_MANIFEST = os.path.join(IMAGE_DIR, "manifest.json")
OVERRIDES_FILE = os.path.join(CONFIG_DIR, "manual_overrides.json")
BRAND_LOGOS_FILE = os.path.join(CONFIG_DIR, "brand_logos.json")

MANUAL_LOGO_SIZE = 512
CRAWLED_LOGO_SIZE = 256


def drive_download_urls(file_id: str) -> list[str]:
    return [
        f"https://drive.usercontent.google.com/download?id={file_id}&export=download&confirm=t",
        f"https://drive.google.com/uc?export=download&id={file_id}",
    ]


def _is_svg(raw: bytes) -> bool:
    head = raw[:600].lstrip().lower()
    return head.startswith(b"<svg") or (head.startswith(b"<?xml") and b"<svg" in raw[:2000].lower())


def _open_image(raw: bytes, size: int):
    from PIL import Image

    if _is_svg(raw):
        try:
            import cairosvg  # type: ignore
        except Exception:
            return None
        raw = cairosvg.svg2png(bytestring=raw, output_width=size * 2)
    img = Image.open(io.BytesIO(raw))
    try:
        img.seek(0)  # first frame of ICO/GIF/animated WebP
    except Exception:
        pass
    return img


def to_square_png(raw: bytes, size: int, trim: bool, margin: float) -> bytes | None:
    """Flatten onto white, optionally trim white borders, pad to a centred square, resize."""
    try:
        from PIL import Image, ImageChops
    except ImportError:
        return None
    try:
        img = _open_image(raw, size)
    except Exception:
        return None
    if img is None:
        return None
    rgba = img.convert("RGBA")
    white = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
    flat = Image.alpha_composite(white, rgba).convert("RGB")
    if trim:
        diff = ImageChops.difference(flat, Image.new("RGB", flat.size, (255, 255, 255)))
        diff = diff.convert("L").point(lambda v: 255 if v > 14 else 0)
        box = diff.getbbox()
        if box:
            flat = flat.crop(box)
    w, h = flat.size
    side = int(max(w, h) * (1 + 2 * margin))
    canvas = Image.new("RGB", (side, side), (255, 255, 255))
    canvas.paste(flat, ((side - w) // 2, (side - h) // 2))
    canvas = canvas.resize((size, size), Image.LANCZOS)
    out = io.BytesIO()
    canvas.save(out, format="PNG", optimize=True)
    return out.getvalue()


def to_photo_jpeg(raw: bytes, max_side: int = 1600) -> bytes | None:
    try:
        from PIL import Image
        img = _open_image(raw, max_side)
        if img is None:
            return None
        rgba = img.convert("RGBA")
        white = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        flat = Image.alpha_composite(white, rgba).convert("RGB")
        flat.thumbnail((max_side, max_side), Image.LANCZOS)
        out = io.BytesIO()
        flat.save(out, format="JPEG", quality=86, optimize=True, progressive=True)
        return out.getvalue()
    except Exception:
        return None


def sha8(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()[:8]


def load_logo_manifest() -> dict:
    return load_json(LOGO_MANIFEST, {}) or {}


def save_logo(brand_id: str, png: bytes, source: str, manual: bool, manifest: dict) -> None:
    os.makedirs(LOGO_DIR, exist_ok=True)
    with open(os.path.join(LOGO_DIR, f"{brand_id}.png"), "wb") as fh:
        fh.write(png)
    manifest[brand_id] = {"file": f"{brand_id}.png", "sha": sha8(png), "source": source, "manual": manual}


def logo_url_for(brand_id: str, manifest: dict) -> str | None:
    entry = manifest.get(brand_id)
    if not entry or not os.path.exists(os.path.join(LOGO_DIR, entry["file"])):
        return None
    return f"{RAW_BASE}logos/{entry['file']}?v={entry['sha']}"  # ?v= busts app caches on change


def manual_logo_ids() -> set[str]:
    cfg = load_json(BRAND_LOGOS_FILE, {}) or {}
    return set((cfg.get("logos") or {}).keys())


# ---------------------------------------------------------------------------- overrides
def load_overrides() -> dict:
    return load_json(OVERRIDES_FILE, {}) or {}


def _resolve_image(ref: str, image_manifest: dict) -> str | None:
    if ref.startswith("drive:"):
        rel = image_manifest.get(ref)
        return f"{RAW_BASE}images/{rel}" if rel else None
    return ref if ref.startswith("https://") else None


def apply_overrides(items: list[dict], overrides: dict | None = None) -> list[dict]:
    """Manual fixes from config/manual_overrides.json: replace/remove photos, rename, hide cards,
    and drop specific wrong image URLs anywhere in the feed."""
    overrides = overrides if overrides is not None else load_overrides()
    per_item = overrides.get("items") or {}
    blocked = set(overrides.get("blocked_images") or [])
    image_manifest = load_json(IMAGE_MANIFEST, {}) or {}
    out = []
    for it in items:
        ov = per_item.get(it.get("id")) or {}
        if ov.get("hidden"):
            continue
        it = dict(it)
        if blocked:
            it["images"] = [u for u in it.get("images") or [] if u not in blocked]
        if ov.get("hide_images"):
            it["images"] = []
        if ov.get("images"):
            resolved = [u for u in (_resolve_image(r, image_manifest) for r in ov["images"]) if u]
            if resolved:
                it["images"] = resolved[:3]
        for key in ("model_name", "summary", "sizes_available", "price_idr", "official_url", "category"):
            if ov.get(key):
                it[key] = ov[key]
        if ov.get("materials"):
            it["materials"] = list(ov["materials"])
        out.append(it)
    return out


def drive_refs_in_overrides(overrides: dict) -> list[tuple[str, str, int]]:
    """(item_id, 'drive:<id>', index) for every Drive photo referenced in the overrides."""
    refs = []
    for item_id, ov in (overrides.get("items") or {}).items():
        for i, ref in enumerate(ov.get("images") or []):
            if isinstance(ref, str) and re.match(r"^drive:[\w\-]+$", ref):
                refs.append((item_id, ref, i))
    return refs


def save_manifest(path: str, data: dict) -> None:
    save_json(path, dict(sorted(data.items())))


# ---------------------------------------------------------------------------- sizes & brand fixes
SIZE_SHEET_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config", "size_sheet.json")


def _norm_words(s: str | None) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", (s or "").lower()))


def parse_size_sheet_csv(text: str) -> list[dict]:
    """Rows of the shared size sheet: Brand | Model (blank or 'all' = whole brand) | Sizes."""
    import csv
    import io

    rows = []
    for i, row in enumerate(csv.reader(io.StringIO(text or ""))):
        if i == 0 or len(row) < 3:
            continue  # header
        brand, model, sizes = (c.strip() for c in row[:3])
        if not brand or not sizes:
            continue
        rows.append({"brand": brand, "model": "" if model.lower() in ("", "all", "semua", "*") else model,
                     "sizes": normalize_sizes(sizes)})
    return rows


def normalize_sizes(raw: str) -> str:
    s = re.sub(r"\s+", " ", (raw or "").strip())
    m = re.fullmatch(r"(?:EU\s*)?(\d{2}(?:[.,]5)?)\s*(?:-|–|s/?d|sampai|to)\s*(\d{2}(?:[.,]5)?)", s, re.I)
    if m:
        return f"EU {m.group(1)} - {m.group(2)}"
    return s[:60]


def apply_brand_overrides(registry, overrides: dict | None = None) -> int:
    """Official websites suggested from the app (manual_overrides.json → brands)."""
    overrides = overrides if overrides is not None else load_overrides()
    n = 0
    for bid, ov in (overrides.get("brands") or {}).items():
        b = registry.get(bid)
        url = (ov or {}).get("official_url")
        if b is not None and url and url != b.official_url:
            b.official_url = url
            if b.platform_hint == "news_only":
                b.platform_hint = "auto"
            n += 1
    return n


def apply_size_fallbacks(items: list[dict], *, sheet_rows: list[dict] | None = None,
                         brand_overrides: dict | None = None, guides: dict | None = None) -> list[dict]:
    """Fill missing sizes. Order: store/article (already set) → sheet row for the model →
    size suggested for the brand in the app → sheet row for the whole brand → official size guide."""
    sheet_rows = sheet_rows or []
    brand_overrides = brand_overrides or {}
    guides = guides or {}
    out = []
    for it in items:
        it = dict(it)
        if it.get("sizes_available"):
            it.setdefault("sizes_source", "official")
            out.append(it)
            continue
        names = {_norm_words(it.get("brand_name")), _norm_words(it.get("brand_id")).replace(" ", " ")}
        model = _norm_words(it.get("model_name"))

        def brand_match(row: dict) -> bool:
            b = _norm_words(row["brand"])
            return b in names or b == _norm_words(it.get("brand_id"))

        found, src = None, None
        for row in sheet_rows:
            if row["model"] and brand_match(row) and _norm_words(row["model"]) in model:
                found, src = row["sizes"], "sheet"
                break
        if not found and (brand_overrides.get(it.get("brand_id")) or {}).get("sizes"):
            found, src = normalize_sizes(brand_overrides[it["brand_id"]]["sizes"]), "suggest"
        if not found:
            row = next((r for r in sheet_rows if not r["model"] and brand_match(r)), None)
            if row:
                found, src = row["sizes"], "sheet"
        if not found and guides.get(it.get("brand_id")):
            found, src = guides[it["brand_id"]], "size_guide"
        if found:
            it["sizes_available"], it["sizes_source"] = found, src
        out.append(it)
    return out


def parse_suggestion_lines(body: str) -> list[dict]:
    """Suggestion batch from the app, one per line:
      card: <id> | price: Rp 499.000
      card: <id> | link: https://…          card: <id> | sizes: 39-44
      card: <id> | photos: https://…, drive:<id>   card: <id> | hide photos
      card: <id> | block: https://…
      brand: <brand id> | website: https://…    brand: <brand id> | sizes: 38-45"""
    out = []
    for raw in (body or "").splitlines():
        line = raw.strip().lstrip("-* ").strip()
        m = re.match(r"^(card|brand)\s*:\s*([a-z0-9][a-z0-9\-]*)\s*\|\s*(.+)$", line, re.I)
        if not m:
            continue
        kind, target, rest = m.group(1).lower(), m.group(2).lower(), m.group(3).strip()
        if re.fullmatch(r"hide\s*photos?", rest, re.I):
            out.append({"kind": kind, "id": target, "field": "hide_photos", "value": True})
            continue
        f = re.match(r"^([a-z ]+?)\s*:\s*(.+)$", rest, re.I)
        if not f:
            continue
        field, value = f.group(1).strip().lower(), f.group(2).strip()
        field = {"website": "official_url", "link": "official_url", "official link": "official_url",
                 "price": "price_idr", "sizes": "sizes", "size": "sizes", "photos": "photos", "photo": "photos",
                 "block": "block"}.get(field)
        if field:
            out.append({"kind": kind, "id": target, "field": field, "value": value})
    return out


def _photo_ref(s: str) -> str | None:
    s = s.strip().strip("<>")
    d = re.search(r"drive\.google\.com/(?:file/d/|open\?id=|uc\?(?:.*&)?id=|thumbnail\?id=)([\w-]{20,})", s)
    if s.startswith("drive:") and len(s) > 26:
        return s
    if d:
        return f"drive:{d.group(1)}"
    return s if re.match(r"^https://\S+$", s) else None


def apply_suggestions(overrides: dict, suggestions: list[dict]) -> list[str]:
    """Merge app suggestions into manual_overrides; returns short change notes."""
    items = overrides.setdefault("items", {})
    brands = overrides.setdefault("brands", {})
    notes = []
    for s in suggestions:
        target, field, value = s["id"], s["field"], s["value"]
        if s["kind"] == "brand":
            entry = brands.setdefault(target, {})
            if field == "official_url" and re.match(r"^https?://\S+\.\S+", value):
                entry["official_url"] = value
            elif field == "sizes":
                entry["sizes"] = normalize_sizes(value)
            else:
                continue
            notes.append(f"brand {target}: {field}")
            continue
        entry = items.setdefault(target, {})
        if field == "hide_photos":
            entry.pop("images", None)
            entry["hide_images"] = True
        elif field == "photos":
            refs = [r for r in (_photo_ref(p) for p in re.split(r"[,\s]+", value)) if r]
            if not refs:
                continue
            entry.pop("hide_images", None)
            entry["images"] = refs[:3]
        elif field == "block":
            if not value.startswith("https://"):
                continue
            blocked = overrides.setdefault("blocked_images", [])
            if value not in blocked:
                blocked.append(value)
        elif field == "official_url":
            if not re.match(r"^https?://\S+\.\S+", value):
                continue
            entry["official_url"] = value
        elif field == "price_idr":
            digits = re.sub(r"[^\d]", "", value)
            if not digits or int(digits) < 10_000:
                continue
            entry["price_idr"] = "Rp " + f"{int(digits):,}".replace(",", ".")
        elif field == "sizes":
            entry["sizes_available"] = normalize_sizes(value)
        else:
            continue
        notes.append(f"{target}: {field}")
    return notes
