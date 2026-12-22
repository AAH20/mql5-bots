"""
Order-book (Depth of Market) derived signals.

Everything here reads a two-sided book — each side a sequence of ``(price,
volume)`` pairs, best level first — and answers a single question: which side is
carrying the resting liquidity?

GROUNDING RULE, enforced by the test contract: when the book cannot be measured
the answer is ``None`` (NOT MEASURED), never ``0.0``. A zero-volume book is not a
balanced book; reporting ``0.0`` imbalance or pressure for it would read as
"exactly balanced" when nothing at all was on the book. Downstream code that
cannot tell "no signal" from "perfectly balanced" makes a real trading decision
out of a measurement that never happened.

Book A (MQL5 Programming for Traders) §6.2 Depth of Market supplies the level
tuples; the EA reads them straight off the terminal's DOM.

No market-data dependency, no third-party imports: pure stdlib so the functions
are unit-testable in isolation and usable inside the MQL5 parity harness.
"""
from __future__ import annotations

from typing import Optional, Sequence, Tuple

# A book level: (price, volume). Best (most aggressive) level comes first.
Level = Tuple[float, float]

__all__ = [
    "Level",
    "book_imbalance",
    "weighted_mid",
    "pressure_ratio",
    "signal_from_book",
]


# --------------------------------------------------------------------------- #
# internal helpers
# --------------------------------------------------------------------------- #

def _take(book: Sequence[Level], depth: int) -> Optional[list]:
    """Top ``depth`` levels of one side, or ``None`` if it cannot supply them.

    ``None`` (rather than a short/empty slice) is deliberate: a depth the book
    cannot cover means the requested measurement is incomplete, and an incomplete
    measurement must not silently masquerade as a complete one.
    """
    if depth <= 0:
        return None
    levels = list(book)
    if len(levels) < depth:
        return None
    return levels[:depth]


def _volume(levels: Sequence[Level]) -> float:
    total = 0.0
    for _price, size in levels:
        total += float(size)
    return total


def _sides(bids: Sequence[Level], asks: Sequence[Level], depth: int):
    """Both sides at ``depth``, or ``None`` if either side falls short."""
    bid_levels = _take(bids, depth)
    ask_levels = _take(asks, depth)
    if bid_levels is None or ask_levels is None:
        return None
    return bid_levels, ask_levels


# --------------------------------------------------------------------------- #
# public API
# --------------------------------------------------------------------------- #

def book_imbalance(bids: Sequence[Level], asks: Sequence[Level], depth: int) -> Optional[float]:
    """(bid volume - ask volume) / total volume over the top ``depth`` levels.

    Range is ``[-1.0, +1.0]``: ``+1`` is all size on the bid, ``-1`` all on the
    ask. Returns ``None`` when the book is unmeasurable — depth beyond the
    supplied levels, or zero total volume. Never ``0.0`` for an empty book.
    """
    sides = _sides(bids, asks, depth)
    if sides is None:
        return None
    bid_levels, ask_levels = sides
    bid_vol = _volume(bid_levels)
    ask_vol = _volume(ask_levels)
    total = bid_vol + ask_vol
    if total <= 0.0:
        return None
    return (bid_vol - ask_vol) / total


def weighted_mid(bids: Sequence[Level], asks: Sequence[Level], depth: int) -> Optional[float]:
    """Volume-weighted mid over the top ``depth`` levels of both sides.

    ``sum(price * volume) / sum(volume)`` across the considered levels. Because
    it is volume-weighted it leans toward the side carrying more resting size.
    Returns ``None`` when unmeasurable (depth beyond the supplied levels, or zero
    total volume) rather than collapsing to a bare midpoint of nothing.
    """
    sides = _sides(bids, asks, depth)
    if sides is None:
        return None
    bid_levels, ask_levels = sides
    notional = 0.0
    volume = 0.0
    for price, size in list(bid_levels) + list(ask_levels):
        size = float(size)
        notional += float(price) * size
        volume += size
    if volume <= 0.0:
        return None
    return notional / volume


def pressure_ratio(bids: Sequence[Level], asks: Sequence[Level], depth: int) -> Optional[float]:
    """Bid volume as a fraction of total volume over the top ``depth`` levels.

    ``bid_volume / (bid_volume + ask_volume)`` in ``[0.0, 1.0]``; ``0.5`` is a
    perfectly symmetric book. Returns ``None`` when the total volume is zero (or
    the depth exceeds the supplied levels) — an empty book is not a balanced one.
    """
    sides = _sides(bids, asks, depth)
    if sides is None:
        return None
    bid_levels, ask_levels = sides
    bid_vol = _volume(bid_levels)
    ask_vol = _volume(ask_levels)
    total = bid_vol + ask_vol
    if total <= 0.0:
        return None
    return bid_vol / total


def signal_from_book(bids: Sequence[Level], asks: Sequence[Level], depth: int,
                     threshold: float) -> Optional[str]:
    """Map book imbalance to ``'buy'`` / ``'sell'`` / ``'hold'`` / ``None``.

    ``imbalance >= +threshold`` is a ``'buy'`` (bid-heavy), ``imbalance <=
    -threshold`` a ``'sell'``, anything inside the band ``'hold'``. Returns
    ``None`` when the book is unmeasurable, so "no reading" never degrades into a
    confident ``'hold'``.
    """
    if threshold < 0.0:
        raise ValueError("threshold must be >= 0")
    imbalance = book_imbalance(bids, asks, depth)
    if imbalance is None:
        return None
    if imbalance >= threshold:
        return "buy"
    if imbalance <= -threshold:
        return "sell"
    return "hold"
