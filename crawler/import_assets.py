#!/usr/bin/env python3
"""Imports manual assets and patches the published feeds immediately (no full crawl needed).

  * Brand logos listed in config/brand_logos.json (Google Drive file ids, shared "Anyone with
    the link") → data/logos/<brand_id>.png, flattened on white, square, 512 px.
  * Product photos referenced as "drive:<file id>" in config/manual_overrides.json →
    data/images/<item_id>/<n>.jpg.
  * Re-applies manual_overrides.json and brand names from the registry to data/*.json and
    refreshes logo_url in brands_index.json.

Usage: python crawler/import_assets.py [--force]
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import requests  # noqa: E402

from assets import (  # noqa: E402
    BRAND_LOGOS_FILE, IMAGE_DIR, IMAGE_MANIFEST, LOGO_DIR, LOGO_MANIFEST, MANUAL_LOGO_SIZE, _is_svg,
    apply_overrides, drive_download_urls, drive_refs_in_overrides, load_logo_manifest, load_overrides,
    OVERRIDES_FILE as OVERRIDES_PATH, apply_size_fallbacks, apply_suggestions, logo_url_for,
    parse_suggestion_lines, save_logo, save_manifest, to_photo_jpeg, to_square_png,
)
from common import DATA_DIR, USER_AGENT, load_json, save_json  # noqa: E402
from registry import Registry  # noqa: E402


def download_drive(file_id: str) -> bytes | None:
    for url in drive_download_urls(file_id):
        try:
            r = requests.get(url, timeout=30, headers={"User-Agent": USER_AGENT})
        except requests.RequestException:
            continue
        data = r.content
        if r.status_code == 200 and data and not (data.lstrip()[:1] == b"<" and not _is_svg(data)):
            return data
    return None


def parse_folder_listing(html: str) -> list[tuple[str, str]]:
    """(file_id, title) pairs from Google Drive's public embedded folder view."""
    import html as htmllib
    import re

    out = []
    for m in re.finditer(r'id="entry-([\w-]{20,})".*?class="flip-entry-title">(.*?)</div>', html, re.S):
        out.append((m.group(1), htmllib.unescape(m.group(2)).strip()))
    return out


def scan_drive_folder() -> list[str]:
    """Picks up logos dropped into the shared Drive folder (no config edit needed). A file named
    after any tracked brand (Top 100, verified or discovered; its name, short name, id, an alias, or
    a distinctive first word like "Wander" or "Bossindo") becomes that brand's logo; a file not seen
    before replaces the old one."""
    import re

    cfg = load_json(BRAND_LOGOS_FILE, {}) or {}
    m = re.search(r"folders/([\w-]+)", cfg.get("source_folder") or "")
    if not m:
        return []
    try:
        r = requests.get(f"https://drive.google.com/embeddedfolderview?id={m.group(1)}", timeout=30,
                         headers={"User-Agent": "Mozilla/5.0"})
    except requests.RequestException:
        return []
    if r.status_code != 200:
        return []
    files = parse_folder_listing(r.text)
    if not files:
        return []
    reg = Registry()
    try:
        from discovered import DiscoveredBrands
        reg.add(DiscoveredBrands().raws())
    except Exception:  # noqa: BLE001
        pass

    def key(s: str) -> str:
        return re.sub(r"[^a-z0-9]", "", s.lower())

    by_name: dict[str, str] = {}
    first_words: dict[str, set[str]] = {}
    for b in reg.all_brands():
        for k in [b.name, b.short_name, b.id, *b.alias_keywords]:
            by_name.setdefault(key(k), b.id)
        w = key(b.name.split()[0]) if b.name.split() else ""
        if len(w) >= 5:
            first_words.setdefault(w, set()).add(b.id)
    for w, ids in first_words.items():  # "Wander.png" -> WANDER .etc, when no other brand starts with it
        if len(ids) == 1:
            by_name.setdefault(w, next(iter(ids)))
    logos = cfg.setdefault("logos", {})
    history = set(cfg.get("seen_file_ids") or []) | {v["drive_file_id"] for v in logos.values()}
    changes = []
    for fid, title in files:
        stem = re.sub(r"\.(png|jpe?g|webp|svg|gif)$", "", title, flags=re.I)
        bid = by_name.get(key(stem))
        if not bid or fid in history:
            continue
        logos[bid] = {"drive_file_id": fid, "file_name": title}
        changes.append(f"{bid} <- {title}")
        history.add(fid)
    cfg["seen_file_ids"] = sorted(history)
    cfg["logos"] = dict(sorted(logos.items()))
    save_json(BRAND_LOGOS_FILE, cfg)
    return changes


def import_logos(force: bool) -> tuple[int, list[str]]:
    cfg = load_json(BRAND_LOGOS_FILE, {}) or {}
    manifest = load_logo_manifest()
    done, failed = 0, []
    logos = {bid: f"drive:{e['drive_file_id']}" for bid, e in (cfg.get("logos") or {}).items() if e.get("drive_file_id")}
    # logos suggested from the app (Drive link or https image) win over the folder
    for bid, ov in ((load_overrides().get("brands") or {}).items()):
        if (ov or {}).get("logo"):
            logos[bid] = ov["logo"]
    for brand_id, source in sorted(logos.items()):
        entry = (cfg.get("logos") or {}).get(brand_id) or {"file_name": source}
        current = manifest.get(brand_id) or {}
        if not force and current.get("source") == source and os.path.exists(os.path.join(LOGO_DIR, f"{brand_id}.png")):
            continue
        if source.startswith("drive:"):
            raw = download_drive(source.split(":", 1)[1])
        else:
            try:
                r = requests.get(source, timeout=30, headers={"User-Agent": USER_AGENT})
                raw = r.content if r.status_code == 200 else None
            except requests.RequestException:
                raw = None
        # Manual logos are already square artwork: no trimming, no margin → fills the frame
        png = to_square_png(raw, MANUAL_LOGO_SIZE, trim=False, margin=0.0) if raw else None
        if not png:
            failed.append(f"{brand_id} ({entry.get('file_name')})")
            continue
        save_logo(brand_id, png, source, manual=True, manifest=manifest)
        done += 1
    save_manifest(LOGO_MANIFEST, manifest)
    return done, failed


def import_product_photos() -> tuple[int, list[str]]:
    overrides = load_overrides()
    manifest = load_json(IMAGE_MANIFEST, {}) or {}
    done, failed = 0, []
    for item_id, ref, idx in drive_refs_in_overrides(overrides):
        rel = f"{item_id}/{idx + 1}.jpg"
        if manifest.get(ref) == rel and os.path.exists(os.path.join(IMAGE_DIR, rel)):
            continue
        raw = download_drive(ref.split(":", 1)[1])
        jpg = to_photo_jpeg(raw) if raw else None
        if not jpg:
            failed.append(f"{item_id} {ref}")
            continue
        os.makedirs(os.path.join(IMAGE_DIR, item_id), exist_ok=True)
        with open(os.path.join(IMAGE_DIR, rel), "wb") as fh:
            fh.write(jpg)
        manifest[ref] = rel
        done += 1
    if manifest:
        save_manifest(IMAGE_MANIFEST, manifest)
    return done, failed


def patch_feeds() -> None:
    reg = Registry()
    manifest = load_logo_manifest()
    names = {b.id: b.short_name for b in reg.all_brands()}
    idx_path = os.path.join(DATA_DIR, "brands_index.json")
    idx = load_json(idx_path, {}) or {}
    for b in idx.get("brands", []):
        brand = reg.get(b.get("id"))
        if brand:
            b["name"], b["short_name"] = brand.name, brand.short_name
        url = logo_url_for(b.get("id"), manifest)
        if url:
            b["logo_url"] = url
    brand_ov = (load_json(OVERRIDES_PATH, {}) or {}).get("brands") or {}
    for b in idx.get("brands", []):
        url = (brand_ov.get(b.get("id")) or {}).get("official_url")
        if url:
            b["official_url"] = url
    if idx:
        save_json(idx_path, idx)

    def fix(items: list[dict]) -> list[dict]:
        for it in items:
            if it.get("brand_id") in names:
                it["brand_name"] = names[it["brand_id"]]
        items = apply_overrides(items)
        return apply_size_fallbacks(items, brand_overrides=brand_ov)

    feed_path = os.path.join(DATA_DIR, "feed.json")
    feed = load_json(feed_path, {}) or {}
    if feed.get("items") is not None:
        feed["items"] = fix(feed["items"])
        feed["count"] = len(feed["items"])
        save_json(feed_path, feed)
    other_path = os.path.join(DATA_DIR, "other_local.json")
    other = load_json(other_path, {}) or {}
    for key in ("items", "most_recent", "most_anticipated"):
        if other.get(key) is not None:
            other[key] = fix(other[key])
    if other:
        save_json(other_path, other)


def apply_suggestion_issue(title: str, body: str) -> str:
    """'suggest: …' issue opened from the app's Suggestions outbox (many fixes in one batch)."""
    from assets import OVERRIDES_FILE

    from assets import apply_brand_requests

    suggestions = parse_suggestion_lines(body)
    if not suggestions:
        return "No suggestions found."
    ov = load_json(OVERRIDES_FILE, {}) or {}
    notes = apply_suggestions(ov, suggestions)
    save_json(OVERRIDES_FILE, ov)
    issue = int(os.environ.get("ISSUE_NUMBER") or 0) or None
    notes += apply_brand_requests(suggestions, issue=issue)
    return f"Applied {len(notes)} of {len(suggestions)} suggestion(s)."


def apply_photo_fix_issue(title: str, body: str) -> str:
    """Issue opened from the app: 'photo-fix: <card id>' with image links (or 'hide photos').
    Writes the fix into manual_overrides.json. Returns a short summary for the issue comment."""
    import re

    from assets import OVERRIDES_FILE

    m = re.search(r"photo-fix:\s*([a-z0-9][a-z0-9\-]+)", title or "", re.I)
    card = m.group(1).lower() if m else None
    m2 = re.search(r"card[_ ]id:\s*([a-z0-9][a-z0-9\-]+)", body or "", re.I)
    card = card or (m2.group(1).lower() if m2 else None)
    if not card:
        return "No card ID found."
    refs = []
    for line in (body or "").splitlines():
        line = line.strip().strip("<>")
        d = re.search(r"drive\.google\.com/(?:file/d/|open\?id=|uc\?(?:.*&)?id=|thumbnail\?id=)([\w-]{20,})", line)
        if line.startswith("drive:"):
            refs.append(line)
        elif d:
            refs.append(f"drive:{d.group(1)}")
        elif re.match(r"^https://\S+$", line):
            refs.append(line)
    ov = load_json(OVERRIDES_FILE, {}) or {}
    items = ov.setdefault("items", {})
    entry = items.setdefault(card, {})
    if re.search(r"(?im)^\s*action:\s*hide[_ ]photos", body or ""):
        entry.pop("images", None)
        entry["hide_images"] = True
        summary = f"Photos hidden for `{card}`."
    elif refs:
        entry.pop("hide_images", None)
        entry["images"] = refs[:3]
        summary = f"`{card}` now uses {len(refs[:3])} photo(s)."
    else:
        return "No image links found in the issue."
    for line in (body or "").splitlines():
        b = re.match(r"^\s*block:\s*(https://\S+)", line)
        if b:
            ov.setdefault("blocked_images", [])
            if b.group(1) not in ov["blocked_images"]:
                ov["blocked_images"].append(b.group(1))
    save_json(OVERRIDES_FILE, ov)
    return summary


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--force", action="store_true", help="re-download every manual logo")
    p.add_argument("--no-scan", action="store_true", help="don't scan the Drive folder for new logos")
    p.add_argument("--issue", action="store_true", help="apply a photo-fix issue from ISSUE_TITLE / ISSUE_BODY env")
    args = p.parse_args()
    if args.issue:
        title, body = os.environ.get("ISSUE_TITLE", ""), os.environ.get("ISSUE_BODY", "")
        if title.lower().startswith("suggest"):
            summary = apply_suggestion_issue(title, body)
        else:
            summary = apply_photo_fix_issue(title, body)
        print(summary)
        with open(os.environ.get("GITHUB_OUTPUT", os.devnull), "a") as fh:
            fh.write(f"summary={summary}\n")
    if not args.no_scan:
        for c in scan_drive_folder():
            print(f"new logo from Drive folder: {c}")
    n_logos, bad_logos = import_logos(args.force)
    n_photos, bad_photos = import_product_photos()
    patch_feeds()
    print(f"logos imported: {n_logos}, product photos imported: {n_photos}")
    for f in bad_logos + bad_photos:
        print(f"::warning::could not import {f} (is the Drive file shared 'Anyone with the link'?)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
