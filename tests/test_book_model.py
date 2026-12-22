"""
TDD contract for the Depth of Market (DOM) reference model.

Written BEFORE the implementation. These tests pin the offline book arithmetic and — just as
importantly — pin the availability claim: DOM data is broadcast only and is NOT available in
the strategy tester, so every accessor that cannot be answered from the snapshot returns None
(NOT MEASURED), never a fabricated 0.0.
"""
from __future__ import annotations

import pytest

from mql5bots.core import ConfigError
from mql5bots.dom import book_model
from mql5bots.dom.book_model import BookLevel, OrderBook


# --------------------------------------------------------------------------- fixtures


def _book(*levels):
    """OrderBook over a fixture symbol. Levels are (price, volume, side) tuples."""
    return OrderBook(symbol="FIXTURE", levels=[BookLevel(*lvl) for lvl in levels])


ALL_BID = ((100.0, 5.0, "bid"), (99.5, 3.0, "bid"), (99.0, 2.0, "bid"))
ALL_ASK = ((100.5, 4.0, "ask"), (101.0, 6.0, "ask"), (101.5, 1.0, "ask"))
MIXED = ((100.0, 8.0, "bid"), (99.5, 2.0, "bid"),
         (100.5, 3.0, "ask"), (101.0, 7.0, "ask"))


# --------------------------------------------------------------------------- construction


def test_level_is_frozen_and_typed():
    lvl = BookLevel(price=100.0, volume=2.5, side="bid")
    assert lvl.price == 100.0 and lvl.volume == 2.5 and lvl.side == "bid"
    with pytest.raises(Exception):
        lvl.price = 101.0  # frozen: a snapshot level never mutates


def test_rejects_unknown_side():
    with pytest.raises(ConfigError):
        BookLevel(price=100.0, volume=1.0, side="middle")


def test_rejects_negative_volume():
    with pytest.raises(ConfigError):
        BookLevel(price=100.0, volume=-1.0, side="bid")


def test_symbol_is_kept():
    assert _book(*MIXED).symbol == "FIXTURE"


# --------------------------------------------------------------------------- best bid/ask


def test_best_bid_is_the_highest_bid():
    assert _book(*MIXED).best_bid() == 100.0


def test_best_ask_is_the_lowest_ask():
    assert _book(*MIXED).best_ask() == 100.5


def test_best_bid_none_when_no_bids():
    assert _book(*ALL_ASK).best_bid() is None


def test_best_ask_none_when_no_asks():
    assert _book(*ALL_BID).best_ask() is None


# --------------------------------------------------------------------------- spread


def test_spread_is_ask_minus_bid():
    assert _book(*MIXED).spread() == pytest.approx(0.5)


def test_spread_is_none_for_an_empty_side():
    # A one-sided book has no spread. 0.0 would be an invented measurement.
    assert _book(*ALL_BID).spread() is None
    assert _book(*ALL_ASK).spread() is None


# --------------------------------------------------------------------------- mid


def test_mid_is_the_average_of_the_touch():
    assert _book(*MIXED).mid() == pytest.approx(100.25)


def test_mid_is_none_when_a_side_is_empty():
    assert _book(*ALL_BID).mid() is None
    assert _book(*ALL_ASK).mid() is None


# --------------------------------------------------------------------------- imbalance


def test_imbalance_is_plus_one_for_an_all_bid_book():
    book = _book(*ALL_BID)
    assert book.imbalance(3) == pytest.approx(1.0)
    assert book.imbalance(1) == pytest.approx(1.0)


def test_imbalance_is_minus_one_for_an_all_ask_book():
    assert _book(*ALL_ASK).imbalance(3) == pytest.approx(-1.0)


def test_imbalance_is_none_when_depth_exceeds_available_levels():
    book = _book(*MIXED)          # four levels in the snapshot
    assert book.imbalance(4) is not None
    assert book.imbalance(5) is None
    # Same rule on a one-sided snapshot.
    assert _book(*ALL_BID).imbalance(4) is None


def test_imbalance_is_bounded_by_one():
    book = _book(*MIXED)
    for depth in range(1, 5):
        val = book.imbalance(depth)
        assert val is not None
        assert -1.0 <= val <= 1.0


def test_imbalance_is_none_when_no_volume_was_measured():
    # All-zero volumes: the ratio is undefined, so it is NOT MEASURED, not 0.0.
    book = _book((100.0, 0.0, "bid"), (100.5, 0.0, "ask"))
    assert book.imbalance(2) is None


def test_imbalance_rejects_non_positive_depth():
    with pytest.raises(ConfigError):
        _book(*MIXED).imbalance(0)


# --------------------------------------------------------------------------- depth_at


def test_depth_at_sums_volume_at_that_price():
    book = _book((100.0, 2.0, "bid"), (100.0, 3.0, "bid"), (99.5, 1.0, "bid"))
    assert book.depth_at(100.0) == pytest.approx(5.0)


def test_depth_at_is_zero_when_the_price_is_absent():
    # Absence IS measured here: we looked at the snapshot and found no level at that price.
    assert _book(*MIXED).depth_at(123.456) == pytest.approx(0.0)


# --------------------------------------------------------------------------- availability


def test_docstring_declares_dom_is_not_available_in_the_tester():
    doc = (book_model.__doc__ or "").lower()
    assert "not available in the tester" in doc, (
        "the module docstring must state that DOM data is not available in the tester"
    )
    assert "broadcast only" in doc
    assert "6.2.1" in doc and "1136" in doc
