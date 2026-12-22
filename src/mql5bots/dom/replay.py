"""
Offline replay of recorded Depth-of-Market snapshots into a synthetic bar series.

WHY THIS EXISTS
---------------
DOM is broadcast-only and is not available in the MT5 Strategy Tester (MQL5
Programming for Traders, §6.2.1, p1136): the tester replays ticks/bars, never a
recorded book. An order-book strategy can therefore only be exercised offline —
by recording snapshots live and REPLAYING them here into bars that ``on_bar``
can consume. This is a signal replay, not a fill simulator.

HOW A BAR IS BUILT
------------------
Snapshots are grouped into fixed windows of ``interval_ms``. Within a window the
open/high/low/close come from the MID price — the midpoint of each snapshot's
touch, ``OrderBook.mid()`` — and ``tick_volume`` is the number of snapshots in
the window. No clock and no RNG are used, so the same snapshots always yield the
same bars and the same decisions.

GROUNDING
---------
A snapshot whose book cannot supply a mid is NOT MEASURED and contributes no
mid; the fleet never renders a missing measurement as a real number.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

from ..core import AccountState, Bar, BotStrategy, ConfigError, Decision
from .book_model import OrderBook

__all__ = ["Snapshot", "snapshots_to_bars", "replay_into_strategy"]


@dataclass(frozen=True)
class Snapshot:
    """One recorded DOM snapshot: the ``book`` observed at epoch-millisecond ``time``.

    ``book`` may be ``None``, or a book whose touch cannot supply a midpoint; such
    a snapshot is NOT MEASURED and contributes no mid to its bar.
    """

    time: int
    book: Optional[OrderBook] = None

    def mid(self) -> Optional[float]:
        """Top-of-book midpoint, or ``None`` (NOT MEASURED) when unmeasurable."""
        if self.book is None:
            return None
        return self.book.mid()


def snapshots_to_bars(snapshots: Sequence[Snapshot], interval_ms: int) -> List[Bar]:
    """Aggregate recorded snapshots into OHLC bars, one per ``interval_ms`` window.

    Snapshots are grouped by ``time // interval_ms``; each window becomes one bar
    whose open/high/low/close come from the MID price (``Snapshot.mid()``) and
    whose ``tick_volume`` is the number of snapshots in the window.

    An empty snapshot LIST returns ``[]`` — no bar is fabricated from nothing.

    KNOWN LIMITATION: a snapshot whose book cannot supply a mid (an EMPTY book,
    or a one-sided one) is NOT MEASURED and contributes no mid. When EVERY
    snapshot in a window is unmeasurable, no price range exists to measure, so the
    bar is emitted GENUINELY FLAT — its high MUST equal its low (== open ==
    close), carrying the last measured mid forward (0.0 if none has been seen
    yet). That flat bar does NOT mean the market was flat; it means no mid was
    measured there. Reading it as a real flat market would be the defect this
    fleet refuses: a MISSING measurement reported as a real value.
    """
    if interval_ms <= 0:
        raise ConfigError("interval_ms must be > 0, got %r" % (interval_ms,))
    if not snapshots:
        return []

    buckets: Dict[int, List[Snapshot]] = {}
    for snap in snapshots:
        buckets.setdefault(snap.time // interval_ms, []).append(snap)

    bars: List[Bar] = []
    last_mid: Optional[float] = None
    for bucket in sorted(buckets):
        window = buckets[bucket]
        mids = [m for m in (s.mid() for s in window) if m is not None]
        if mids:
            open_, high, low, close = mids[0], max(mids), min(mids), mids[-1]
            last_mid = close
        else:
            # Known limitation: unmeasurable window -> genuinely flat bar.
            flat = last_mid if last_mid is not None else 0.0
            open_ = high = low = close = flat
        bars.append(Bar(time=bucket * interval_ms, open=open_, high=high, low=low,
                        close=close, tick_volume=float(len(window))))
    return bars


def replay_into_strategy(snapshots: Sequence[Snapshot], strategy: BotStrategy,
                         interval_ms: int,
                         account: Optional[AccountState] = None,
                         equity: float = 10_000.0) -> List[Decision]:
    """Run ``strategy.on_bar`` over the bars derived from ``snapshots``.

    Returns the Decisions, one per derived bar, in order. ``history`` handed to
    each call is the bars seen so far (empty for the first). Deterministic: no
    clock, no RNG — the same snapshots always produce the same decisions. An empty
    snapshot list yields no bars and therefore no decisions.

    ``account`` is a fixed account snapshot passed to every call; when omitted, a
    flat account with ``equity`` is used. Positions are not updated between bars —
    this is a signal replay, not a fill simulator.
    """
    bars = snapshots_to_bars(snapshots, interval_ms)
    if not bars:
        return []
    if account is None:
        account = AccountState(balance=equity, equity=equity, day_start_equity=equity)
    decisions: List[Decision] = []
    history: List[Bar] = []
    for bar in bars:
        decisions.append(strategy.on_bar(bar, tuple(history), account))
        history.append(bar)
    return decisions
