"""Store memory: what every brand store sold on earlier crawls.

A product counts as a new release only the first time it shows up in the store (or when the store itself
gives a trustworthy creation date), never because its page was edited. The same memory remembers prices,
so price drops / changes and newly started sales become PROMO cards.

Kept in data/state/catalog.json (committed with the data, so it survives cache evictions). Values change
rarely: "last seen" is only refreshed weekly to keep the commits small.
"""
from __future__ import annotations

import os
import re
import threading
from dataclasses import dataclass

from datetime import date

from common import DATA_DIR, days_ago, load_json, today_jakarta

STATE_DIR = os.path.join(DATA_DIR, "state")
CATALOG_FILE = os.path.join(STATE_DIR, "catalog.json")
RELEASE_WINDOW_DAYS = 60    # a store product stays a "new release" this long after it first appeared
PROMO_WINDOW_DAYS = 14      # price changes / sales that started this recently are PROMO cards
OLD_INDEX_DAYS = 30         # a "new" URL whose store date is older than this is an old product, re-indexed
PRICE_CHANGE_MIN = 0.03     # ignore rounding noise below 3 %
PRICE_HISTORY_POINTS = 12   # price points kept per product
PRICE_VERSION = 2           # bump when the way prices are read changes: old prices are replaced, not "changed"
MAX_ITEMS_PER_BRAND = 900
FORGET_AFTER_DAYS = 200


def product_key(url: str | None, title: str) -> str:
    """Stable id of a store product: its URL path (without query), else its normalised title."""
    if url:
        m = re.match(r"^https?://[^/]+(/[^?#]*)", url.strip())
        if m:
            path = re.sub(r"/+$", "", m.group(1).lower())
            if path:
                return path
    return "t:" + " ".join(re.findall(r"[a-z0-9]+", (title or "").lower()))[:120]


def price_int(text: str | int | float | None) -> int | None:
    if text is None:
        return None
    if isinstance(text, (int, float)):
        return int(text) if text >= 1000 else None
    digits = re.sub(r"[^\d]", "", str(text))
    return int(digits) if digits and int(digits) >= 1000 else None


def rp(n: int) -> str:
    return "Rp " + f"{n:,}".replace(",", ".")


@dataclass
class Observation:
    first_seen: str | None      # date the product first appeared (None = was already there before tracking)
    appeared_now: bool          # first appearance happened on this crawl (after the brand was baselined)
    price_note: str | None      # "Price dropped: Rp 599.000 → Rp 449.000" within the promo window
    price_kind: str | None      # PRICE_DROP / PRICE_UP
    sale_started: str | None    # date a store sale (compare-at price) started, if within the promo window
    lastmod_changed: bool       # sitemap lastmod moved since last time (worth re-checking the page)
    ref: date | None = None     # the crawl's "today" (tests pass a fixed date; None = the real clock)

    @property
    def is_release(self) -> bool:
        d = days_ago(self.first_seen, self.ref)
        return d is not None and -7 <= d <= RELEASE_WINDOW_DAYS

    @property
    def is_promo(self) -> bool:
        return bool(self.price_note) or bool(self.sale_started)


class CatalogMemory:
    def _age(self, iso: str | None) -> int:
        """Days since `iso` (0 = today); 99 when unknown. (`days_ago(...) or 99` turned "today" into 99.)"""
        d = days_ago(iso, self._ref)
        return 99 if d is None else d

    def __init__(self, path: str = CATALOG_FILE, today: str | None = None):
        self.path = path
        self.today = today or today_jakarta().isoformat()
        self._ref = date.fromisoformat(self.today)  # every "how many days ago" counts from the crawl's today
        data = load_json(path, {}) or {}
        self.brands: dict[str, dict] = data.get("brands") or {}
        self._lock = threading.Lock()
        self._baselined_now: set[str] = set()

    # ------------------------------------------------------------------ queries
    def has_baseline(self, brand_id: str) -> bool:
        return bool((self.brands.get(brand_id) or {}).get("baseline")) and brand_id not in self._baselined_now

    def known(self, brand_id: str, key: str) -> bool:
        return key in ((self.brands.get(brand_id) or {}).get("items") or {})

    def lastmod(self, brand_id: str, key: str) -> str | None:
        return (((self.brands.get(brand_id) or {}).get("items") or {}).get(key) or {}).get("m")

    def pending_fetch(self, brand_id: str) -> list[str]:
        items = (self.brands.get(brand_id) or {}).get("items") or {}
        return [k for k, v in items.items() if v.get("q")]

    def names(self, brand_id: str) -> list[str]:
        items = (self.brands.get(brand_id) or {}).get("items") or {}
        return [v["n"] for v in items.values() if v.get("n")]

    def new_arrivals_handle(self, brand_id: str) -> tuple[str | None, int | None]:
        na = (self.brands.get(brand_id) or {}).get("na") or {}
        return na.get("h"), days_ago(na.get("c"), self._ref)

    def set_new_arrivals_handle(self, brand_id: str, handle: str | None) -> None:
        with self._lock:
            b = self.brands.setdefault(brand_id, {"items": {}})
            b["na"] = {"h": handle or "", "c": self.today}

    # ------------------------------------------------------------------ updates
    def observe(self, brand_id: str, key: str, *, name: str | None = None, price: int | None = None,
                on_sale: bool = False, store_date: str | None = None, lastmod: str | None = None,
                fetched: bool = True) -> Observation:
        """Record one product seen in the store on this crawl and say what's new about it.

        store_date: a creation/publication date the store reports reliably (Shopify created_at, WooCommerce
        post date, JSON-LD releaseDate). Sitemap lastmod is NOT a store_date: it changes on every edit."""
        with self._lock:
            b = self.brands.setdefault(brand_id, {"items": {}})
            items = b.setdefault("items", {})
            baselined = bool(b.get("baseline")) and brand_id not in self._baselined_now
            it = items.get(key)
            appeared_now = False
            if it is None:
                if baselined:
                    old = days_ago(store_date, self._ref)
                    first = store_date if (old is not None and old > OLD_INDEX_DAYS) else self.today
                    appeared_now = first == self.today
                else:
                    first = store_date  # tracking starts now: only a trustworthy store date counts
                it = {"f": first} if first else {}
                items[key] = it
            elif not it.get("f") and store_date and not baselined:
                it["f"] = store_date
            if name:
                it["n"] = name[:90]
            # last seen, refreshed weekly
            if self._age(it.get("s")) >= 7:
                it["s"] = self.today
            lastmod_changed = False
            if lastmod:
                lastmod_changed = bool(it.get("m")) and it.get("m") != lastmod
                it["m"] = lastmod
            if fetched:
                it.pop("q", None)
            elif appeared_now:
                it["q"] = 1  # new URL not fetched yet: fetch it on a later run
            # price history: "ph" = [[date, price], ...], a point each time the price moves >= 3 %
            if price and it.get("pv") != PRICE_VERSION:
                # prices read a new way (e.g. Indonesia market instead of the international list): start over,
                # so the switch isn't mistaken for a price drop
                it["p"], it["ph"], it["pv"] = price, [[self.today, price]], PRICE_VERSION
                it.pop("pp", None)
                it.pop("pc", None)
                price = None
            if price:
                old_p = it.get("p")
                ph = it.setdefault("ph", [])
                if not ph:
                    ph.append([it.get("f") or self.today if not old_p else self.today, old_p or price])
                if old_p and abs(price - old_p) / old_p >= PRICE_CHANGE_MIN:
                    it["pp"], it["pc"] = old_p, self.today
                    if ph[-1][0] == self.today:
                        ph[-1][1] = price
                    else:
                        ph.append([self.today, price])
                    del ph[:-PRICE_HISTORY_POINTS]
                it["p"] = price
            price_note = price_kind = None
            if it.get("pc") and self._age(it["pc"]) <= PROMO_WINDOW_DAYS and it.get("pp") and it.get("p"):
                if it["p"] < it["pp"]:
                    pct = round(100 * (it["pp"] - it["p"]) / it["pp"])
                    price_note, price_kind = f"Price dropped: {rp(it['pp'])} → {rp(it['p'])} (−{pct}%)", "PRICE_DROP"
                else:
                    price_note, price_kind = f"Price changed: {rp(it['pp'])} → {rp(it['p'])}", "PRICE_UP"
            # sales: when did the compare-at price appear?
            sale_started = None
            if fetched:
                if on_sale:
                    if not it.get("o"):
                        it["o"] = self.today if baselined else "old"
                    if it["o"] != "old" and self._age(it["o"]) <= PROMO_WINDOW_DAYS:
                        sale_started = it["o"]
                else:
                    it.pop("o", None)
            return Observation(it.get("f"), appeared_now, price_note, price_kind, sale_started, lastmod_changed, self._ref)

    def current_price(self, brand_id: str, url: str | None) -> int | None:
        """Latest price the store showed for this product (Indonesia market), if known."""
        if not url:
            return None
        it = ((self.brands.get(brand_id) or {}).get("items") or {}).get(product_key(url, ""))
        return (it or {}).get("p") or None

    def price_history(self, brand_id: str, url: str | None) -> list[list] | None:
        """[[date, price], ...] for a store product (by its page URL), oldest first; None if unknown."""
        if not url:
            return None
        it = ((self.brands.get(brand_id) or {}).get("items") or {}).get(product_key(url, ""))
        ph = (it or {}).get("ph")
        return [list(p) for p in ph] if ph else None

    def touch(self, brand_id: str, key: str) -> None:
        """Seen again (without reading the page): keep it from being forgotten."""
        with self._lock:
            it = ((self.brands.get(brand_id) or {}).get("items") or {}).get(key)
            if it is not None and self._age(it.get("s")) >= 7:
                it["s"] = self.today

    def finish_brand(self, brand_id: str) -> None:
        """After a brand's first successful crawl its catalog is the baseline (nothing in it is 'new')."""
        with self._lock:
            b = self.brands.setdefault(brand_id, {"items": {}})
            if not b.get("baseline") and b.get("items"):
                b["baseline"] = self.today
                self._baselined_now.add(brand_id)

    def prune(self) -> None:
        for b in self.brands.values():
            items = b.get("items") or {}
            for k in [k for k, v in items.items() if (days_ago(v.get("s"), self._ref) or 0) > FORGET_AFTER_DAYS]:
                del items[k]
            if len(items) > MAX_ITEMS_PER_BRAND:
                keep = sorted(items.items(), key=lambda kv: kv[1].get("s") or "", reverse=True)[:MAX_ITEMS_PER_BRAND]
                b["items"] = dict(keep)

    def save(self) -> None:
        self.prune()
        import json

        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:  # one brand per line: small, readable diffs
            fh.write('{"version": 1, "updated": "%s", "brands": {\n' % self.today)
            rows = [f"{json.dumps(k)}: {json.dumps(v, ensure_ascii=False, separators=(',', ':'), sort_keys=True)}"
                    for k, v in sorted(self.brands.items())]
            fh.write(",\n".join(rows))
            fh.write("\n}}\n")
        os.replace(tmp, self.path)
