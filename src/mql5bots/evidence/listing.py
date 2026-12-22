"""Competitor MARKET LISTING FACTS — for structural comparison only.

Every figure below is another seller's PUBLISHED MQL5 Market listing fact
(product name, category, USD price, star rating, review count) as shown on
their public listing page. These are the COMPETITORS' facts, never our results:
we have ZERO reviews and no customers, so nothing here may be read as our
performance or traction.

Structural comparison only. No performance comparison to these products is
permitted — a listing price, star rating or review count is not evidence that
any product trades better, and none of these numbers were produced by us or
measured on our behalf.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import List, Tuple


@dataclass(frozen=True)
class Listing:
    """One competitor product's published MQL5 Market listing facts."""

    name: str
    category: str
    price_usd: float
    rating: float
    review_count: int


# Verified published listing figures, transcribed verbatim from the public
# listings. Do not add a product here without its listing page to cite.
COMPARATORS: List[Listing] = [
    Listing("Forex Trade Manager MT5", "utility", 99.0, 4.98, 686),
    Listing("Trade Assistant MT5", "utility", 100.0, 4.43, 216),
    Listing("News Trade EA MT5", "utility", 347.0, 4.55, 272),
    Listing("Local Trade Copier EA MT5", "utility", 50.0, 4.94, 149),
    Listing("Telegram to MT5 MultiChannel Copier", "utility", 129.99, 4.63, 19),
]


def by_review_count() -> List[Listing]:
    """Competitor listings, most-reviewed first (descending review_count)."""
    return sorted(COMPARATORS, key=lambda c: c.review_count, reverse=True)


def price_band(category: str) -> Tuple[float, float]:
    """(min, max) published USD price among competitors in `category`."""
    prices = [c.price_usd for c in COMPARATORS if c.category == category]
    if not prices:
        raise ValueError("no comparator listings in category: %r" % (category,))
    return (min(prices), max(prices))
