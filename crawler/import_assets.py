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
    logo_url_for, save_logo, save_manifest, to_photo_jpeg, to_square_png,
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


def import_logos(force: bool) -> tuple[int, list[str]]:
    cfg = load_json(BRAND_LOGOS_FILE, {}) or {}
    manifest = load_logo_manifest()
    done, failed = 0, []
    for brand_id, entry in sorted((cfg.get("logos") or {}).items()):
        source = f"drive:{entry['drive_file_id']}"
        current = manifest.get(brand_id) or {}
        if not force and current.get("source") == source and os.path.exists(os.path.join(LOGO_DIR, f"{brand_id}.png")):
            continue
        raw = download_drive(entry["drive_file_id"])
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
    if idx:
        save_json(idx_path, idx)

    def fix(items: list[dict]) -> list[dict]:
        for it in items:
            if it.get("brand_id") in names:
                it["brand_name"] = names[it["brand_id"]]
        return apply_overrides(items)

    feed_path = os.path.join(DATA_DIR, "feed.json")
    feed = load_json(feed_path, {}) or {}
    if feed.get("items") is not None:
        feed["items"] = fix(feed["items"])
        feed["count"] = len(feed["items"])
        save_json(feed_path, feed)
    other_path = os.path.join(DATA_DIR, "other_local.json")
    other = load_json(other_path, {}) or {}
    for key in ("most_recent", "most_anticipated"):
        if other.get(key) is not None:
            other[key] = fix(other[key])
    if other:
        save_json(other_path, other)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--force", action="store_true", help="re-download every manual logo")
    args = p.parse_args()
    n_logos, bad_logos = import_logos(args.force)
    n_photos, bad_photos = import_product_photos()
    patch_feeds()
    print(f"logos imported: {n_logos}, product photos imported: {n_photos}")
    for f in bad_logos + bad_photos:
        print(f"::warning::could not import {f} (is the Drive file shared 'Anyone with the link'?)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
