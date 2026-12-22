"""
TDD contract for order-book (Depth of Market) derived signals.

Written before the implementation. Every function returns ``None`` when the book
cannot be measured — a zero-volume book is NOT a perfectly balanced book, and
reporting ``0.0`` for it would read as "exactly balanced" when nothing was
measurable at all. That distinction is the whole point of the contract.

Book A (MQL5 Programming for Traders) §6.2 Depth of Market is the source of the
level tuples: each side is a sequence of ``(price, volume)`` pairs, best first.
"""
from __future__ import annotations

from mql5bots.dom.imbalance import (
    book_imbalance,
    pressure_ratio,
    signal_from_book,
    weighted_mid,
)

# --- fixtures ---------------------------------------------------------------

_ZERO = ([(100.0, 0.0), (99.0, 0.0)], [(101.0, 0.0), (102.0, 0.0)])
_BID_HEAVY = ([(100.0, 100.0), (99.0, 50.0)], [(101.0, 1.0), (102.0, 1.0)])
_ASK_HEAVY = ([(100.0, 1.0), (99.0, 1.0)], [(101.0, 100.0), (102.0, 50.0)])
_BALANCED = ([(100.0, 5.0), (99.0, 5.0)], [(101.0, 5.0), (102.0, 5.0)])
_SHALLOW = ([(100.0, 4.0), (99.0, 4.0)], [(101.0, 4.0), (102.0, 4.0)])


# --- zero-volume: NOT MEASURED, never 0.0 -----------------------------------

def test_zero_volume_book_returns_none_from_every_function():
    bids, asks = _ZERO
    assert book_imbalance(bids, asks, 2) is None
    assert weighted_mid(bids, asks, 2) is None
    assert pressure_ratio(bids, asks, 2) is None
    assert signal_from_book(bids, asks, 2, 0.3) is None


def test_zero_volume_is_not_reported_as_balanced_zero():
    # The defect this guards: 0.0 imbalance would read as "perfectly balanced".
    out = book_imbalance(*_ZERO, 2)
    assert out is None, "zero-volume book must be NOT MEASURED, not 0.0"


# --- imbalance sign and range ----------------------------------------------

def test_bid_heavy_book_gives_imbalance_near_plus_one():
    out = book_imbalance(*_BID_HEAVY, 2)
    assert out is not None
    assert out > 0.9
    assert out <= 1.0


def test_ask_heavy_book_gives_imbalance_near_minus_one():
    out = book_imbalance(*_ASK_HEAVY, 2)
    assert out is not None
    assert out < -0.9
    assert out >= -1.0


def test_imbalance_is_within_unit_range():
    for book in (_BID_HEAVY, _ASK_HEAVY, _BALANCED):
        out = book_imbalance(*book, 2)
        assert out is not None
        assert -1.0 <= out <= 1.0


def test_balanced_book_has_zero_imbalance():
    assert book_imbalance(*_BALANCED, 2) == 0.0


# --- signals ----------------------------------------------------------------

def test_bid_heavy_book_signals_buy_above_threshold():
    assert signal_from_book(*_BID_HEAVY, 2, 0.3) == "buy"


def test_ask_heavy_book_signals_sell_above_threshold():
    assert signal_from_book(*_ASK_HEAVY, 2, 0.3) == "sell"


def test_balanced_book_signals_hold():
    assert signal_from_book(*_BALANCED, 2, 0.3) == "hold"


def test_signal_is_none_when_book_is_unmeasurable():
    assert signal_from_book(*_ZERO, 2, 0.3) is None


def test_signal_respects_threshold_boundary():
    # imbalance 0.0 against a 0.0 threshold is inclusive -> buy.
    assert signal_from_book(*_BALANCED, 2, 0.0) == "buy"


# --- pressure ratio ---------------------------------------------------------

def test_pressure_ratio_is_exactly_half_for_symmetric_volumes():
    assert pressure_ratio(*_BALANCED, 2) == 0.5


def test_pressure_ratio_tracks_the_bid_side():
    out = pressure_ratio(*_BID_HEAVY, 2)
    assert out is not None
    assert out > 0.9
    out_ask = pressure_ratio(*_ASK_HEAVY, 2)
    assert out_ask is not None
    assert out_ask < 0.1


# --- depth exceeding the supplied levels ------------------------------------

def test_depth_beyond_available_levels_returns_none():
    bids, asks = _SHALLOW
    assert book_imbalance(bids, asks, 5) is None
    assert weighted_mid(bids, asks, 5) is None
    assert pressure_ratio(bids, asks, 5) is None
    assert signal_from_book(bids, asks, 5, 0.3) is None


def test_depth_equal_to_levels_is_measured():
    bids, asks = _SHALLOW
    assert book_imbalance(bids, asks, 2) is not None


# --- weighted mid -----------------------------------------------------------

def test_weighted_mid_is_between_best_bid_and_best_ask():
    out = weighted_mid(*_BALANCED, 2)
    assert out is not None
    assert 100.0 <= out <= 101.0


def test_weighted_mid_leans_toward_the_heavy_side():
    # A bid-heavy book (more size resting on the bid) pulls the weighted mid
    # toward the bid side relative to a symmetric book.
    heavy = weighted_mid(*_BID_HEAVY, 2)
    balanced = weighted_mid(*_BALANCED, 2)
    assert heavy is not None and balanced is not None
    assert heavy < balanced


def test_weighted_mid_ignores_levels_beyond_depth():
    # Same top level, wildly different deeper level: depth=1 must ignore it.
    deep_heavy = ([(100.0, 1.0), (99.0, 1000.0)], [(101.0, 1.0), (102.0, 1.0)])
    out = weighted_mid(*deep_heavy, 1)
    assert out is not None
    assert out == 100.5


# --- input hygiene ----------------------------------------------------------

def test_non_positive_depth_returns_none():
    bids, asks = _BALANCED
    assert book_imbalance(bids, asks, 0) is None
    assert weighted_mid(bids, asks, 0) is None
    assert pressure_ratio(bids, asks, 0) is None
    assert signal_from_book(bids, asks, 0, 0.3) is None
