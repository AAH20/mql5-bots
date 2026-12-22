"""TDD tests for competitor MARKET LISTING FACTS (structural comparison only).

These are written BEFORE the implementation. They must fail first.
The subject is the PUBLISHED listing figures of other sellers' products;
none of these numbers are our results, and we have zero reviews.
"""
from __future__ import annotations

import os
import sys

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(_HERE)
for _p in (REPO_ROOT, os.path.join(REPO_ROOT, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from mql5bots.evidence import listing  # noqa: E402  (hard import: missing module must FAIL, not skip)


# --------------------------------------------------------------------- shape

def test_listing_is_frozen():
    l = listing.Listing("X", "utility", 10.0, 4.0, 5)
    with pytest.raises(Exception):
        l.name = "Y"


def test_every_comparator_has_a_non_empty_name_and_category():
    assert listing.COMPARATORS
    for c in listing.COMPARATORS:
        assert isinstance(c.name, str) and c.name.strip()
        assert isinstance(c.category, str) and c.category.strip()


def test_the_verified_comparator_figures_are_present_verbatim():
    got = {(c.name, c.category, c.price_usd, c.rating, c.review_count)
           for c in listing.COMPARATORS}
    expected = {
        ("Forex Trade Manager MT5", "utility", 99.0, 4.98, 686),
        ("Trade Assistant MT5", "utility", 100.0, 4.43, 216),
        ("News Trade EA MT5", "utility", 347.0, 4.55, 272),
        ("Local Trade Copier EA MT5", "utility", 50.0, 4.94, 149),
        ("Telegram to MT5 MultiChannel Copier", "utility", 129.99, 4.63, 19),
    }
    assert got == expected


# --------------------------------------------------------------------- ordering

def test_by_review_count_orders_descending():
    counts = [c.review_count for c in listing.by_review_count()]
    assert counts == sorted(counts, reverse=True)
    assert counts[0] >= counts[-1]


def test_by_review_count_keeps_every_comparator():
    assert len(listing.by_review_count()) == len(listing.COMPARATORS)


# --------------------------------------------------------------------- price band

def test_price_band_returns_the_true_min_and_max():
    lo, hi = listing.price_band("utility")
    prices = [c.price_usd for c in listing.COMPARATORS if c.category == "utility"]
    assert lo == min(prices)
    assert hi == max(prices)
    assert lo == pytest.approx(50.0)
    assert hi == pytest.approx(347.0)
    assert lo <= hi


# --------------------------------------------------------------------- honesty gate

def test_docstring_states_we_have_zero_reviews():
    doc = (listing.__doc__ or "").lower()
    assert "zero reviews" in doc
