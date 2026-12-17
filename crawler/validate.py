#!/usr/bin/env python3
"""CI gate for data/*.json: schema, caps (Other Local list <= 100, legacy 3 recent / 5 anticipated),
tags and zero blocklisted brands."""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from common import DATA_DIR, load_json  # noqa: E402
from pipeline.builder import validate_outputs  # noqa: E402
from pipeline.verifier import Verifier  # noqa: E402
from registry import BrandMatcher, Registry  # noqa: E402
from textmine import TextMiner  # noqa: E402

FEED_SCHEMA = {
    "type": "object",
    "required": ["schema_version", "generated_at", "count", "items"],
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["id", "brand_id", "brand_name", "model_name", "status", "images", "materials", "metrics", "sources"],
                "properties": {
                    "status": {"enum": ["CONFIRMED_RELEASE", "RUMOR"]},
                    "tag": {"enum": ["RELEASED", "RUMOR", "PROMO"]},
                    "images": {"type": "array", "maxItems": 3, "items": {"type": "string"}},
                    "materials": {"type": "array", "items": {"type": "string"}},
                    "sizes_available": {"type": ["string", "null"]},
                    "brand_rank": {"type": ["integer", "string"]},
                    "sources": {
                        "type": "array",
                        "items": {"type": "object", "required": ["title", "publisher", "url"]},
                    },
                },
            },
        }
    },
}
OTHER_SCHEMA = {
    "type": "object",
    "required": ["most_recent", "most_anticipated"],
    "properties": {
        "most_recent": {"type": "array", "maxItems": 3},
        "most_anticipated": {"type": "array", "maxItems": 5},
        "items": {"type": "array", "maxItems": 100},
    },
}


def main() -> int:
    files = {n: load_json(os.path.join(DATA_DIR, n)) for n in
             ("feed.json", "other_local.json", "brands_index.json", "meta.json", "pending_review.json")}
    missing = [n for n, v in files.items() if v is None]
    if missing:
        print(f"::error::missing or invalid JSON: {', '.join(missing)}")
        return 1
    errors: list[str] = []
    try:
        import jsonschema  # type: ignore

        for name, schema in (("feed.json", FEED_SCHEMA), ("other_local.json", OTHER_SCHEMA)):
            v = jsonschema.Draft202012Validator(schema)
            for e in v.iter_errors(files[name]):
                errors.append(f"{name}: schema: {'/'.join(map(str, e.path))} {e.message}")
    except ImportError:
        print("jsonschema not installed; structural checks only")
    reg = Registry()
    try:  # brands that joined by themselves + the monthly re-rank, as the crawler sees them
        from discovered import DiscoveredBrands
        from ranking import load_ranking
        reg.add(DiscoveredBrands().raws())
        reg.apply_ranking(load_ranking().get("ranks") or {})
    except Exception:  # noqa: BLE001
        pass
    verifier = Verifier(reg, BrandMatcher(reg), TextMiner(reg.keywords))
    errors += validate_outputs(files["feed.json"], files["other_local.json"], reg, verifier)
    if len(files["brands_index.json"].get("brands", [])) != 100:
        errors.append("brands_index.json: expected 100 brands")
    news = load_json(os.path.join(DATA_DIR, "brand_news.json"))
    if news is not None:  # EVENTS + brand-wide deals (optional file)
        for key, cap in (("events", 80), ("deals", 60)):
            recs = news.get(key)
            if not isinstance(recs, list) or len(recs) > cap:
                errors.append(f"brand_news.json: {key} missing or over {cap}")
                continue
            for r in recs:
                if not r.get("id") or not r.get("title") or not isinstance(r.get("bullets"), list):
                    errors.append(f"brand_news.json: {key} record without id/title/bullets")
                bid = str(r.get("brand_id") or "")
                if bid.startswith("festival-"):
                    # multi-brand festival card: every listed brand must be one we track
                    names = {b.short_name for b in reg.all_brands()}
                    bad = [n for n in r.get("brands") or [] if n not in names]
                    if not r.get("brands") or bad:
                        errors.append(f"brand_news.json: festival {bid} with unknown brands {bad}")
                elif reg.get(bid) is None:
                    errors.append(f"brand_news.json: unknown brand {bid}")
    feed = files["feed.json"]
    other = files["other_local.json"]
    summary = {
        "feed_items": len(feed.get("items", [])),
        "other_local_items": len(other.get("items", [])),
        "other_most_recent": len(other.get("most_recent", [])),
        "other_most_anticipated": len(other.get("most_anticipated", [])),
        "pending_review": len(files["pending_review.json"].get("items", [])),
        "events": len((news or {}).get("events", [])),
        "deals": len((news or {}).get("deals", [])),
        "errors": len(errors),
    }
    print(json.dumps(summary))
    for e in errors[:50]:
        print(f"::error::{e}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
