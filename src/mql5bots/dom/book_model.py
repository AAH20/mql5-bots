"""
Depth of Market (DOM) reference model — offline book arithmetic.

CRITICAL AVAILABILITY CONSTRAINT
--------------------------------
This module models Depth of Market data, which in the MQL5 ecosystem is BROADCAST ONLY
and is NOT AVAILABLE IN THE STRATEGY TESTER (MQL5 Programming for Traders, §6.2.1,
p1136). The tester replays a recorded tick/bar stream; it never replays a recorded order
book. Nothing here can therefore be exercised during a backtest — it can only be
exercised against recorded DOM history captured from a live or demo connection.

Do not wire this model into a strategy that assumes it will run inside the tester. In
that context the book arrives empty, and an empty book read as "no imbalance" is the
exact defect class this fleet refuses: a MISSING measurement reported as a real value.
Stated plainly and once: DOM data is broadcast only and is not available in the tester,
so this model can only be exercised against recorded DOM history.
Accordingly, every accessor that cannot be answered from the snapshot returns ``None``
(NOT MEASURED) rather than ``0.0``, and only a genuine, present level can yield a number.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from ..core import ConfigError

_BID = "bid"
_ASK = "ask"
_SIDES = (_BID, _ASK)


@dataclass(frozen=True)
class BookLevel:
    """One DOM price level: an exact price, the volume resting there, and its side.

    ``side`` is ``"bid"`` or ``"ask"``. A level is immutable — a snapshot is a snapshot.
    """

    price: float
    volume: float
    side: str

    def __post_init__(self) -> None:
        if self.side not in _SIDES:
            raise ConfigError("BookLevel.side must be one of %s, got %r"
                              % (_SIDES, self.side))
        if self.volume < 0.0:
            raise ConfigError("BookLevel.volume must be >= 0, got %r" % (self.volume,))


class OrderBook:
    """An immutable-by-convention Depth of Market snapshot for one symbol.

    Built from a sequence of :class:`BookLevel`. Methods read the snapshot and never
    mutate it. Any question the snapshot cannot answer returns ``None`` (NOT MEASURED).
    """

    def __init__(self, symbol: str, levels: Sequence[BookLevel]) -> None:
        if not symbol:
            raise ConfigError("OrderBook requires a non-empty symbol")
        self.symbol = symbol
        self.levels = tuple(levels)  # type: Tuple[BookLevel, ...]

    # ------------------------------------------------------------------ internals

    def _side(self, side: str) -> List[BookLevel]:
        """Levels on one side, best-price first (bids descending, asks ascending)."""
        if side == _BID:
            return sorted((l for l in self.levels if l.side == _BID),
                          key=lambda l: l.price, reverse=True)
        return sorted((l for l in self.levels if l.side == _ASK),
                      key=lambda l: l.price)

    # ------------------------------------------------------------------ touch

    def best_bid(self) -> Optional[float]:
        """Highest bid price, or ``None`` when the book carries no bids."""
        bids = self._side(_BID)
        return bids[0].price if bids else None

    def best_ask(self) -> Optional[float]:
        """Lowest ask price, or ``None`` when the book carries no asks."""
        asks = self._side(_ASK)
        return asks[0].price if asks else None

    def spread(self) -> Optional[float]:
        """Best ask minus best bid, or ``None`` when either side is empty."""
        bid = self.best_bid()
        ask = self.best_ask()
        if bid is None or ask is None:
            return None
        return ask - bid

    def mid(self) -> Optional[float]:
        """Midpoint of the touch, or ``None`` when either side is empty."""
        bid = self.best_bid()
        ask = self.best_ask()
        if bid is None or ask is None:
            return None
        return (bid + ask) / 2.0

    # ------------------------------------------------------------------ shape

    def imbalance(self, depth: int) -> Optional[float]:
        """Volume imbalance over the top *depth* levels of each side, in ``[-1, 1]``.

        ``(bid_volume - ask_volume) / (bid_volume + ask_volume)`` where each volume is
        summed over the *depth* best levels of its own side: ``+1`` is an all-bid book,
        ``-1`` an all-ask book, ``0`` a balanced one.

        Returns ``None`` (NOT MEASURED) when the question cannot be answered from the
        snapshot:

        * ``depth`` exceeds the number of levels the snapshot holds — we refuse to
          report an imbalance over levels we never saw; and
        * the summed volume is zero — the ratio is undefined, and ``0.0`` would be an
          invented measurement.
        """
        if depth <= 0:
            raise ConfigError("imbalance depth must be > 0, got %r" % (depth,))
        if depth > len(self.levels):
            return None
        bid_volume = sum(l.volume for l in self._side(_BID)[:depth])
        ask_volume = sum(l.volume for l in self._side(_ASK)[:depth])
        total = bid_volume + ask_volume
        if total <= 0.0:
            return None
        return (bid_volume - ask_volume) / total

    def depth_at(self, price: float) -> float:
        """Total volume resting at exactly *price* across both sides.

        Returns ``0.0`` when no level sits at that price: that absence IS measured —
        the snapshot was searched and the price is genuinely empty.
        """
        return sum(l.volume for l in self.levels if l.price == price)
