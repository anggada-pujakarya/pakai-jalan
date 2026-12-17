"""Monthly Top 100 re-rank (run by .github/workflows/rank-top100.yml on the 24th).

python3 crawler/rank_top100.py            # only acts on the 24th (Asia/Jakarta)
python3 crawler/rank_top100.py --force    # any day
"""
from __future__ import annotations

import argparse
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from common import today_jakarta  # noqa: E402
from discovered import DiscoveredBrands  # noqa: E402
from ranking import BrandActivity, load_ranking, rerank, save_ranking  # noqa: E402
from registry import Registry  # noqa: E402

log = logging.getLogger("rank-top100")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    today = today_jakarta().isoformat()
    if not args.force and not today.endswith("-24"):
        log.info("not the 24th (%s): nothing to do", today)
        return 0
    reg = Registry()
    reg.add(DiscoveredBrands().raws())
    prev = load_ranking()
    reg.apply_ranking(prev.get("ranks") or {})
    doc = rerank(reg.all_brands(), BrandActivity(), today, prev)
    save_ranking(doc)
    log.info("Top 100 re-ranked for %s: %d brands, +%d / -%d", doc["month"], len(doc["ranks"]),
             len(doc["promoted"]), len(doc["demoted"]))
    for p in doc["promoted"]:
        log.info("  + %s #%d (%.1f pts, %d articles)", p["name"], p["rank"], p["points"], p["articles"])
    for d in doc["demoted"]:
        log.info("  - %s (was #%d)", d["name"], d["old_rank"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
