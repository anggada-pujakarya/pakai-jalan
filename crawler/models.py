"""Plain data containers shared by sources and pipeline stages."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class Source:
    title: str
    publisher: str
    url: str
    published_at: str | None
    kind: str = "news"  # "news" | "official" | "reference" (added by you) | "spotted" (shared from the app)
    tier: str = "normal"  # source quality: "trusted" | "normal" | "low"

    def to_json(self) -> dict:
        return asdict(self)


@dataclass
class Candidate:
    """One sighting of a shoe: a brand-site product or one news article."""

    brand_id: str
    brand_name: str
    brand_city: str
    rank: int | None
    is_top_100: bool
    verified_origin: str
    model_name: str
    model_from: str  # "product" | "headline_model" | "headline"
    category: str
    status: str  # "CONFIRMED_RELEASE" | "RUMOR"
    published: str | None  # ISO date of the source (article date / product publish date)
    release_date: str | None = None  # ISO date if known
    release_display: str | None = None  # e.g. "Feb 2026" when only month is known
    rumor_date: str | None = None
    summary: str = ""
    images: list[str] = field(default_factory=list)
    materials: list[str] = field(default_factory=list)
    sizes: str | None = None
    price_idr: str | None = None
    official_url: str | None = None
    sources: list[Source] = field(default_factory=list)
    from_brand_site: bool = False
    headline: str = ""
    promo: bool = False  # discount / sale seen on the store or in a recent article
    release_from_text: bool = False  # release_date was stated in the source (not just its publish date)
    promo_note: str | None = None  # "Price dropped: Rp 599.000 → Rp 449.000 (−25%)", "Bundle: buy 2 get 15% off"
    promo_kind: str | None = None  # DISCOUNT | PRICE_DROP | PRICE_UP | CASHBACK | BUNDLE | VOUCHER
    store_release: bool | None = None  # store product: True = new release, False = promo on an older product
    new_arrival: bool = False  # listed in the store's own "new arrivals" collection
    shoe_photo_checked: bool = False
