"""Free searchability proxy using Google Suggest (autocomplete) for Indonesia."""
from __future__ import annotations

import json
import re
from urllib.parse import quote_plus

from common import Health, HttpClient, norm

SUGGEST_URL = "https://suggestqueries.google.com/complete/search?client=firefox&hl=id&gl=id&q={q}"


def model_tokens(model_name: str, brand_prefix: str) -> list[str]:
    brand_words = set(norm(brand_prefix).split())
    toks = [t for t in re.findall(r"[a-z0-9][a-z0-9\-]*", norm(model_name)) if t not in brand_words]
    return [t for t in toks if len(t) >= 2][:4]


class SuggestClient:
    def __init__(self, http: HttpClient, health: Health, max_calls: int = 160):
        self.http = http
        self.health = health
        self.max_calls = max_calls
        self.calls = 0
        self.cache: dict[str, list[str]] = {}
        self.http.domain_delay_override["suggestqueries.google.com"] = (0.25, 0.6)

    def suggest(self, query: str) -> list[str]:
        q = norm(query)
        if q in self.cache:
            return self.cache[q]
        if self.calls >= self.max_calls:
            self.health.inc("suggest.budget_exhausted")
            return []
        self.calls += 1
        resp = self.http.request("GET", SUGGEST_URL.format(q=quote_plus(q)), "suggest", check_robots=False)
        out: list[str] = []
        if resp is not None:
            try:
                data = json.loads(resp.content.decode("utf-8", errors="replace"))
                if isinstance(data, list) and len(data) > 1 and isinstance(data[1], list):
                    out = [norm(str(s)) for s in data[1]]
            except (ValueError, UnicodeDecodeError):
                self.health.error("suggest", "bad payload")
        self.cache[q] = out
        return out

    def brand_score(self, brand_prefix: str) -> float:
        """0.4 when '<brand> sepatu' style autocomplete knows the brand."""
        b = norm(brand_prefix)
        for q in (f"{b} sepatu", f"sepatu {b}"):
            sugg = self.suggest(q)
            if any(b in s for s in sugg):
                return 0.4
        return 0.0

    def model_score(self, brand_prefix: str, model_name: str) -> float:
        """1.0 when autocomplete completes the full model; 0.75 for brand + first model word."""
        b = norm(brand_prefix)
        toks = model_tokens(model_name, brand_prefix)
        if not toks:
            return 0.0
        sugg = self.suggest(f"{b} {toks[0]}")
        best = 0.0
        for s in sugg:
            if b in s and all(t in s for t in toks):
                return 1.0
            if b in s and toks[0] in s:
                best = max(best, 0.75)
        return best


def headline_density(model_name: str, brand_prefix: str, headlines: list[str]) -> float:
    """Share of RSS headlines in the cluster that contain the exact model words (capped at 3 hits)."""
    toks = model_tokens(model_name, brand_prefix)
    if not toks or not headlines:
        return 0.0
    hits = sum(1 for h in headlines if all(t in norm(h) for t in toks))
    return min(hits / 3.0, 1.0)
