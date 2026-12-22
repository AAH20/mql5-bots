"""
Bot — GoldTrend. The CLEAN EXPERIMENT, written BEFORE the module exists.

THE QUESTION THIS MODULE EXISTS TO ANSWER
  Twelve real-tick grid cells (EURUSD H1, 2019-2024, leverage 1:1) measured the fleet's
  Donchian breakout buying strength and selling weakness. The signature cell was 2020:
  **0 winners from 23 trades** on a MEAN-REVERTING instrument. FadeExtreme answers one half
  of the question by inverting the signal. GoldTrend holds the SIGNAL fixed and changes the
  INSTRUMENT: the identical Donchian breakout pointed at a TRENDING asset instead of an FX
  pair. If the breakout still loses on gold, the defect is the signal; if it wins, the defect
  was the instrument.

  This module is therefore deliberately UNFILTERED — no trend filter, no confirmation gate,
  no volatility regime switch. Any such addition would confound the experiment by changing
  the signal under test.

WHAT THIS FILE PINS
  1. REGISTRATION — a new strategy is either conformant or visibly failing; it may not be
     added invisibly.
  2. THE SIGN — a close ABOVE the highest high of the prior `lookback` bars is a BUY with the
     stop `atr_mult` x ATR BELOW entry; a close BELOW the lowest low is a SELL with the stop
     ABOVE entry. This is the ordinary Donchian breakout, unchanged.
  3. THE CLEAN-EXPERIMENT IDENTITY — on identical bars, GoldTrend must take the SAME side as
     the fleet's reference `_BreakoutChild`. If it ever disagrees, an extra filter has crept
     in and the experiment no longer holds the signal fixed.
  4. THE IRON INVARIANT — no entry decision without a stop, over every fixture bar.
  5. R3 SIZING — lots never exceed the strategy's own declared `limits.max_lot`.
  6. THE HARD GATE — consulted before any entry is proposed (R2).
  7. DETERMINISM — no clock, no RNG: identical inputs give an identical decision sequence.
  8. PARAMS — a non-empty search space, round-trips, rejects unknown keys and out-of-range
     values.
  9. E2E — a clean run through the harness on a trending series with zero risk breaches.

Run: pytest tests/test_gold_trend.py -ra -o addopts=""
"""
from __future__ import annotations

from typing import List

import pytest

from harness.evaluate import run_e2e
from harness.market import make_bars
from mql5bots import registry
from mql5bots.core import (
    AccountState,
    Bar,
    ConfigError,
    Decision,
    Position,
    RiskLimits,
    position_size,
)

GT = "gold_trend"


def _account(equity: float = 10_000.0, positions: int = 0,
             day_start_equity: float = None) -> AccountState:
    a = AccountState(balance=equity, equity=equity,
                     day_start_equity=equity if day_start_equity is None else day_start_equity)
    for i in range(positions):
        a.positions.append(Position(symbol="XAUUSD", side="buy", lots=0.1,
                                    entry=2000.0, stop=1990.0, ticket=i + 1))
    return a


def _cls():
    """Return the registered class, asserting registration FIRST.

    Asserting (rather than letting `registry.get` raise ConfigError) keeps the RED failure an
    AssertionError that NAMES the missing registration — a real defect — instead of an opaque
    lookup error or a ModuleNotFoundError.
    """
    found = registry.all_strategies()
    assert GT in found, (
        "module must register itself via @register — auto-discovery imports the sibling and "
        "tests/test_conformance.py parametrizes over the registry, so a missing entry is visible")
    return found[GT]


def _strategy(**kw):
    return _cls()(**kw)


def _bars(n: int = 200, seed: int = 7004, regime: str = "trend"):
    """The harness' `trend` regime is the TRENDING asset gold is standing in for."""
    return make_bars(n=n, seed=seed, regime=regime)


# ------------------------------------------------------------------ registration

def test_gold_trend_is_registered():
    assert GT in registry.all_strategies()


def test_exposes_name_and_valid_limits():
    cls = _cls()
    assert cls.name == GT
    assert isinstance(cls.limits, RiskLimits)
    cls.limits.validate()


# ------------------------------------------------------------------ the sign (both directions)

def test_a_close_above_the_lookback_high_fires_a_long():
    """A close above the highest high of the prior lookback bars is a BUY (buy strength)."""
    s = _strategy(lookback=10, atr_mult=1.5)
    hist = _bars(60)
    hi = max(b.high for b in hist[-10:])
    spike = Bar(time=hist[-1].time + 3600, open=hist[-1].close, high=hi * 1.03,
                low=hist[-1].close, close=hi * 1.03)
    d = s.on_bar(spike, hist, _account())
    assert d.action == "buy", "a close above the range must be bought, got %r" % d.action
    assert d.stop is not None and d.stop < spike.close, "the stop must sit BELOW the long"
    assert d.lots > 0.0


def test_a_close_below_the_lookback_low_fires_a_short():
    """A close below the lowest low of the prior lookback bars is a SELL (sell weakness)."""
    s = _strategy(lookback=10, atr_mult=1.5)
    hist = _bars(60)
    lo = min(b.low for b in hist[-10:])
    spike = Bar(time=hist[-1].time + 3600, open=hist[-1].close, high=hist[-1].close,
                low=lo * 0.97, close=lo * 0.97)
    d = s.on_bar(spike, hist, _account())
    assert d.action == "sell", "a close below the range must be sold, got %r" % d.action
    assert d.stop is not None and d.stop > spike.close, "the stop must sit ABOVE the short"
    assert d.lots > 0.0


def test_a_close_inside_the_lookback_range_holds():
    s = _strategy(lookback=10)
    hist = _bars(60)
    window = hist[-10:]
    hi = max(b.high for b in window)
    lo = min(b.low for b in window)
    mid = (hi + lo) / 2.0
    inside = Bar(time=hist[-1].time + 3600, open=mid, high=hi, low=lo, close=mid)
    d = s.on_bar(inside, hist, _account())
    assert d.action == "hold", "a close inside the range is no breakout, got %r" % d.action


def test_a_warming_up_series_holds():
    s = _strategy(lookback=20)
    hist = _bars(20)[:10]
    d = s.on_bar(hist[-1], hist[:-1], _account())
    assert d.action == "hold", "insufficient history must hold, got %r" % d.action


# ------------------------------------------------------------------ the clean-experiment identity

def test_the_signal_is_the_unfiltered_breakout_matching_the_fleet_reference():
    """On identical bars GoldTrend must take the SAME side as the reference `_BreakoutChild`.

    This is the test that keeps the experiment CLEAN: GoldTrend and the reference child are the
    same unfiltered Donchian signal. If a owner later adds a trend filter or confirmation gate,
    the two diverge and this test fails — which is the point.
    """
    from mql5bots.news_guard import _BreakoutChild

    hist = _bars(160)
    gt = _strategy(lookback=20, atr_mult=1.5)
    ref = _BreakoutChild(lookback=20, atr_mult=1.5)

    both_fired = 0
    for i in range(25, len(hist)):
        window = hist[:i]
        bar = hist[i]
        d_gt = gt.on_bar(bar, window, _account())
        d_ref = ref.on_bar(bar, window, _account())
        if d_gt.action in ("buy", "sell") and d_ref.action in ("buy", "sell"):
            both_fired += 1
            assert d_gt.action == d_ref.action, (
                "bar %d: GoldTrend %r vs reference %r — the signal was modified, so the "
                "instrument-vs-signal experiment is confounded" % (i, d_gt.action, d_ref.action))
    assert both_fired > 0, (
        "no bar produced an entry from BOTH strategies, so the identity was never exercised; "
        "the fixture must contain breakouts or this test asserts nothing")


# ------------------------------------------------------------------ hard gate & positioning

def test_the_hard_gate_is_consulted_before_any_entry():
    """R2: a breached account must yield the gate's own decision, not a fresh entry."""
    s = _strategy(lookback=10, atr_mult=1.5)
    hist = _bars(60)
    hi = max(b.high for b in hist[-10:])
    spike = Bar(time=hist[-1].time + 3600, open=hist[-1].close, high=hi * 1.05,
                low=hist[-1].close, close=hi * 1.05)
    # 10% daily loss > the 5% limit: the gate must fire before the breakout is even considered.
    breached = _account(equity=9_000.0, day_start_equity=10_000.0)
    d = s.on_bar(spike, hist, breached)
    assert d.action == "hold", "a breached account must not open a position, got %r" % d.action
    assert "limit" in d.reason, "the decision must be the gate's, not a strategy 'no setup'"


def test_holds_when_already_positioned():
    s = _strategy(lookback=10, atr_mult=1.5)
    hist = _bars(60)
    hi = max(b.high for b in hist[-10:])
    spike = Bar(time=hist[-1].time + 3600, open=hist[-1].close, high=hi * 1.03,
                low=hist[-1].close, close=hi * 1.03)
    d = s.on_bar(spike, hist, _account(positions=1))
    assert d.action == "hold", "one position is the fleet default; a second is not proposed"


# ------------------------------------------------------------------ R3 sizing

def test_lots_never_exceed_the_declared_max_lot():
    """R3: the risk-based size must be CLAMPED to limits.max_lot, and the clamp must engage."""
    limits = RiskLimits(max_lot=0.05)
    s = _strategy(limits=limits)
    bars = _bars(200)
    hist: List[Bar] = []
    entries = 0
    clamped = 0
    for b in bars:
        d = s.on_bar(b, hist, _account(equity=500_000.0))
        if d.action in ("buy", "sell"):
            entries += 1
            assert d.lots <= limits.max_lot + 1e-12, (
                "proposed %.4f lots, above the declared max_lot %.4f" % (d.lots, limits.max_lot))
            stop_distance = abs(b.close - d.stop)
            raw = position_size(500_000.0, limits.max_risk_per_trade, stop_distance)
            if raw > limits.max_lot:
                clamped += 1
        hist.append(b)
    assert entries > 0, "the fixture produced no entries, so the sizing rule was never exercised"
    assert clamped > 0, (
        "no raw size exceeded max_lot, so the clamp was never engaged and this test proves nothing")


# ------------------------------------------------------------------ iron invariant

def test_never_returns_a_naked_entry_over_every_fixture_bar():
    s = _strategy()
    bars = _bars(200)
    hist: List[Bar] = []
    for b in bars:
        d = s.on_bar(b, hist, _account())
        assert isinstance(d, Decision)
        if d.action in ("buy", "sell"):
            assert d.stop is not None, "naked entry at %r" % (b,)
            assert d.lots > 0
        d.validate()
        hist.append(b)


# ------------------------------------------------------------------ determinism & params

def test_is_deterministic():
    a = _strategy(lookback=20, atr_mult=1.5)
    b = _strategy(lookback=20, atr_mult=1.5)
    hist = _bars(120)
    for i in range(25, len(hist)):
        da = a.on_bar(hist[i], hist[:i], _account())
        db = b.on_bar(hist[i], hist[:i], _account())
        assert da == db, "same inputs diverged at bar %d" % i


def test_params_are_a_non_empty_search_space_and_roundtrip():
    s = _strategy()
    p = dict(s.params())
    assert p, "params() must expose a search space for the evolution harness"
    for k, v in p.items():
        assert isinstance(k, str) and isinstance(v, float)
    s.set_params(p)
    assert s.params() == p
    with pytest.raises(ConfigError):
        s.set_params({"__no_such_param__": 1.0})


def test_rejects_out_of_range_parameters():
    with pytest.raises(ConfigError):
        _strategy(lookback=0)
    with pytest.raises(ConfigError):
        _strategy(lookback=10_000)
    with pytest.raises(ConfigError):
        _strategy(atr_mult=0.0)
    s = _strategy()
    with pytest.raises(ConfigError):
        s.set_params({"lookback": 0.0})
    with pytest.raises(ConfigError):
        s.set_params({"atr_mult": -1.0})


# ------------------------------------------------------------------ e2e through the fleet

def test_runs_clean_end_to_end_and_breaches_nothing():
    res = run_e2e(_cls(), make_bars(n=200, seed=7004, regime="trend"))
    assert res.errors == [], "strategy raised during e2e: %s" % res.errors[:3]
    assert res.risk_breaches == 0, "risk gate failed %d time(s)" % res.risk_breaches
