"""
TDD contract for offline DOM replay (``mql5bots.dom.replay``).

DOM data is broadcast-only and is NOT available inside the MT5 Strategy Tester
(MQL5 Programming for Traders, §6.2.1, p1136). The only way to exercise an
order-book strategy is to record snapshots live and REPLAY them offline into a
synthetic bar series. These tests pin that replay: OHLC is built from the
top-of-book MID price, tick_volume counts the snapshots, and an empty snapshot
stream yields NO bars rather than an invented one.

Written before the implementation.
"""
from __future__ import annotations

import pytest

from mql5bots.core import AccountState, Bar, ConfigError, Decision, RiskLimits
from mql5bots.dom.book_model import BookLevel, OrderBook
from mql5bots.dom.replay import Snapshot, replay_into_strategy, snapshots_to_bars

INTERVAL = 1_000  # ms


def _book(mid, half=1.0, symbol="FIXTURE"):
    """A two-sided book whose touch midpoint is exactly *mid*."""
    return OrderBook(symbol, [BookLevel(price=mid - half, volume=10.0, side="bid"),
                              BookLevel(price=mid + half, volume=10.0, side="ask")])


def _snap(t, mid, half=1.0):
    return Snapshot(time=t, book=_book(mid, half))


class _Recorder:
    """A stand-in order-book strategy that records the bars it is handed."""

    name = "recorder"
    limits = RiskLimits()

    def __init__(self):
        self.seen = []
        self.calls = 0

    def on_bar(self, bar, history, account):
        self.calls += 1
        self.seen.append((bar, len(history)))
        return Decision(action="hold", reason="bar %d" % self.calls)

    def params(self):
        return {}

    def set_params(self, params):
        pass


# ------------------------------------------------------------------ empty input


def test_empty_snapshot_list_yields_no_bars():
    assert snapshots_to_bars([], INTERVAL) == []


def test_empty_snapshot_list_replays_to_no_decisions():
    assert replay_into_strategy([], _Recorder(), INTERVAL) == []


# ------------------------------------------------------------------ one interval


def test_two_snapshots_in_one_interval_make_exactly_one_bar():
    bars = snapshots_to_bars([_snap(0, 102.0), _snap(400, 100.0)], INTERVAL)
    assert len(bars) == 1


def test_bar_ohlc_comes_from_the_mid_price():
    bar = snapshots_to_bars([_snap(0, 102.0), _snap(400, 100.0)], INTERVAL)[0]
    assert bar.open == 102.0     # first snapshot's mid
    assert bar.high == 102.0     # max mid in the interval
    assert bar.low == 100.0      # min mid in the interval
    assert bar.close == 100.0    # last snapshot's mid
    assert bar.time == 0


def test_tick_volume_counts_the_snapshots():
    bar = snapshots_to_bars([_snap(0, 102.0), _snap(400, 100.0)], INTERVAL)[0]
    assert bar.tick_volume == 2


def test_two_intervals_make_two_bars_in_time_order():
    snaps = [_snap(0, 100.0), _snap(500, 101.0), _snap(1_200, 103.0)]
    bars = snapshots_to_bars(snaps, INTERVAL)
    assert [b.time for b in bars] == [0, INTERVAL]
    assert [b.tick_volume for b in bars] == [2, 1]


# ------------------------------------------------------------------ empty books


def test_all_empty_books_make_a_flat_bar():
    snaps = [Snapshot(time=0, book=OrderBook("FIXTURE", [])),
             Snapshot(time=500, book=OrderBook("FIXTURE", []))]
    bar = snapshots_to_bars(snaps, INTERVAL)[0]
    assert bar.high == bar.low, "an unmeasurable interval must be genuinely flat"
    assert bar.open == bar.close


def test_the_empty_book_flatness_is_documented_as_a_known_limitation():
    doc = (snapshots_to_bars.__doc__ or "").lower()
    assert "empty book" in doc
    assert "known limitation" in doc
    assert "high" in doc and "low" in doc


def test_a_one_sided_book_is_unmeasurable_and_flat():
    snaps = [Snapshot(time=0, book=OrderBook("FIXTURE", [BookLevel(10.0, 5.0, "bid")]))]
    bar = snapshots_to_bars(snaps, INTERVAL)[0]
    assert bar.high == bar.low


# ------------------------------------------------------------------ replay


def test_replay_runs_on_bar_once_per_derived_bar():
    snaps = [_snap(0, 100.0), _snap(500, 101.0), _snap(1_200, 103.0)]
    strat = _Recorder()
    decisions = replay_into_strategy(snaps, strat, INTERVAL)
    bars = snapshots_to_bars(snaps, INTERVAL)
    assert len(decisions) == len(bars) == 2
    assert strat.calls == 2
    # history grows: the first call sees none, the second sees the first bar.
    assert [n for _bar, n in strat.seen] == [0, 1]
    assert all(isinstance(d, Decision) for d in decisions)


def test_replay_is_deterministic():
    snaps = [_snap(0, 100.0), _snap(500, 101.0), _snap(1_200, 103.0), _snap(1_500, 99.0)]
    assert replay_into_strategy(snaps, _Recorder(), INTERVAL) == \
        replay_into_strategy(snaps, _Recorder(), INTERVAL)
    assert snapshots_to_bars(snaps, INTERVAL) == snapshots_to_bars(snaps, INTERVAL)


# ------------------------------------------------------------------ guards


def test_non_positive_interval_is_rejected():
    with pytest.raises(ConfigError):
        snapshots_to_bars([_snap(0, 100.0)], 0)
