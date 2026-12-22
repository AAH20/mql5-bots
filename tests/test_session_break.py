"""
Bot — SessionBreak. Behavioural contract, written BEFORE the module exists.

DESIGN — the edge is in the SESSION OPEN, not in the candle.
  Entries here are CLOCK-driven. The bot records the high and low of the first `range_bars`
  bars after `open_hour` (server time, derived from `Bar.time`), then trades a close beyond
  that OPENING RANGE in either direction. A stop sits `atr_mult` x ATR away; an optional
  time stop flattens the position after `hold_bars` bars.

  Because entries fire only inside a narrow clock window, SessionBreak's trade TIMES barely
  overlap the fleet's price-pattern bots — a deliberate attempt at non-collinear trades.

WHAT THIS FILE PINS
  1. REGISTRATION & CONTRACT — registered as 'session_break', exposing name + RiskLimits.
  2. THE CLOCK — the hour is a PURE function of Bar.time (never the system clock).
  3. THE OPENING RANGE — break ABOVE the opening high -> BUY, break BELOW the low -> SELL,
     inside the range -> HOLD; a breakout outside the session window is ignored.
  4. SIZING — risk-based via core.position_size, CLAMPED to limits.max_lot.
  5. THE IRON INVARIANT — no entry decision without a stop (over every fixture bar).
  6. DETERMINISM — no clock, no RNG: identical inputs give identical decisions.
  7. PARAMS — non-empty search space, round-trips, rejects unknown/out-of-range values.
  8. E2E — a clean run over the chop fixture: no errors and zero risk breaches.

Run: pytest tests/test_session_break.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

from typing import List

import pytest

from harness.market import make_bars
from mql5bots import registry
from mql5bots.core import AccountState, Bar, ConfigError, Decision, Position, RiskLimits
from mql5bots.session_break import SessionBreak, _hour, _in_session

NAME = "session_break"

# harness/market.py seeds its clock at t0 = 1_760_000_000, which is hour 8 (server time) of
# the fixed day 20370. Fixtures below are built on that same epoch so the hour helper and the
# generator agree on what "hour 10" means.
_T0 = 1_760_000_000


def _t(hour: int) -> int:
    """Epoch seconds for `hour` of the pinned fixture day (hour 8 == _T0)."""
    return _T0 + (hour - 8) * 3600


def _mk(hour: int, o: float, h: float, l: float, c: float) -> Bar:
    return Bar(time=_t(hour), open=o, high=h, low=l, close=c, tick_volume=100.0)


def _account(equity: float = 10_000.0, positions: int = 0) -> AccountState:
    a = AccountState(balance=equity, equity=equity, day_start_equity=equity)
    for i in range(positions):
        a.positions.append(Position(symbol="EURUSD", side="buy", lots=0.1,
                                    entry=1.10, stop=1.09, ticket=i + 1))
    return a


def _cls():
    return registry.get(NAME)


def _opening_history() -> List[Bar]:
    """Three in-session bars (hours 8-10) whose opening range is high=10.5, low=9.0."""
    return [_mk(8, 9.5, 10.0, 9.0, 9.6),
            _mk(9, 9.6, 10.5, 9.4, 10.2),
            _mk(10, 10.2, 10.3, 9.3, 9.8)]


# ------------------------------------------------------------------ registration

def test_session_break_is_registered():
    assert NAME in registry.all_strategies(), (
        "module must register itself via @register — auto-discovery imports the sibling and "
        "the conformance suite pins the registry, so a missing entry is visible")


def test_exposes_name_and_valid_limits():
    cls = _cls()
    assert cls.name == NAME
    assert isinstance(cls.limits, RiskLimits)
    cls.limits.validate()


# ------------------------------------------------------------------ the clock

def test_hour_is_a_pure_function_of_bar_time():
    """The hour must come from Bar.time — a value on the bar — never the wall clock."""
    assert _hour(_mk(8, 1, 1, 1, 1)) == 8
    assert _hour(_mk(13, 1, 1, 1, 1)) == 13
    assert _hour(_mk(23, 1, 1, 1, 1)) == 23
    assert _hour(_mk(24, 1, 1, 1, 1)) == 0, "the day rolls over at hour 24 -> 0"


def test_in_session_helper_is_half_open():
    assert _in_session(8, 8, 16)
    assert _in_session(15, 8, 16)
    assert not _in_session(16, 8, 16), "the end hour is exclusive"
    assert not _in_session(7, 8, 16)


# ------------------------------------------------------------------ the opening range

def test_close_above_the_opening_range_high_buys():
    s = SessionBreak(open_hour=8, range_bars=3, atr_mult=1.0)
    hist = _opening_history()
    breakout = _mk(11, 9.8, 11.0, 9.8, 11.0)       # closes above the 10.5 range high
    d = s.on_bar(breakout, hist, _account())
    assert d.action == "buy", "a close above the opening high must BUY, got %r" % d.action
    assert d.stop is not None and d.stop < breakout.close, "the stop must sit below the long"


def test_close_below_the_opening_range_low_sells():
    s = SessionBreak(open_hour=8, range_bars=3, atr_mult=1.0)
    hist = _opening_history()
    breakout = _mk(11, 9.8, 9.8, 8.5, 8.5)         # closes below the 9.0 range low
    d = s.on_bar(breakout, hist, _account())
    assert d.action == "sell", "a close below the opening low must SELL, got %r" % d.action
    assert d.stop is not None and d.stop > breakout.close, "the stop must sit above the short"


def test_close_inside_the_opening_range_holds():
    s = SessionBreak(open_hour=8, range_bars=3, atr_mult=1.0)
    hist = _opening_history()
    inside = _mk(11, 9.8, 10.0, 9.5, 9.9)          # within [9.0, 10.5]
    d = s.on_bar(inside, hist, _account())
    assert d.action == "hold", "no break means no trade, got %r" % d.action


def test_entries_are_clock_gated_outside_the_session():
    """The SAME breakout shape at the wrong hour must not trade: the edge is the clock."""
    s = SessionBreak(open_hour=8, range_bars=3, atr_mult=1.0)
    hist = _opening_history()
    late = _mk(18, 9.8, 11.0, 9.8, 11.0)           # hour 18 is outside [8, 16)
    d = s.on_bar(late, hist, _account())
    assert d.action == "hold", "an out-of-session breakout must be ignored, got %r" % d.action


# ------------------------------------------------------------------ iron invariant & sizing

def test_never_returns_a_naked_entry_over_every_fixture_bar():
    s = SessionBreak()
    bars = make_bars(n=160, seed=5511, regime="chop")
    hist: List[Bar] = []
    acct = _account()
    for b in bars:
        d = s.on_bar(b, hist, acct)
        assert isinstance(d, Decision)
        if d.action in ("buy", "sell"):
            assert d.stop is not None, "naked entry at %r" % (b,)
            assert d.lots > 0
        d.validate()
        hist.append(b)


def test_lots_never_exceed_the_declared_max_lot():
    limits = RiskLimits(max_lot=0.02)
    s = SessionBreak(open_hour=8, range_bars=3, atr_mult=1.0, limits=limits)
    hist = _opening_history()
    breakout = _mk(11, 9.8, 11.0, 9.8, 11.0)
    d = s.on_bar(breakout, hist, _account())
    assert d.action == "buy"
    assert 0.0 < d.lots <= limits.max_lot, (
        "size %r must be clamped to max_lot %r — the raw risk-based size is far larger"
        % (d.lots, limits.max_lot))


# ------------------------------------------------------------------ determinism

def test_is_deterministic():
    s1 = SessionBreak(open_hour=8, range_bars=4, atr_mult=1.5, hold_bars=5)
    s2 = SessionBreak(open_hour=8, range_bars=4, atr_mult=1.5, hold_bars=5)
    bars = make_bars(n=150, seed=88, regime="chop")
    hist: List[Bar] = []
    for i, bar in enumerate(bars):
        da = s1.on_bar(bar, hist, _account())
        db = s2.on_bar(bar, hist, _account())
        assert da == db, "same inputs diverged at bar %d" % i
        hist.append(bar)


# ------------------------------------------------------------------ params

def test_params_roundtrip_and_rejects_unknown_key():
    s = SessionBreak()
    p = dict(s.params())
    assert p, "params() must expose a non-empty search space for the evolution harness"
    for k, v in p.items():
        assert isinstance(k, str) and isinstance(v, float)
    s.set_params(p)
    assert s.params() == p
    with pytest.raises(ConfigError):
        s.set_params({"__no_such_param__": 1.0})


def test_rejects_out_of_range_parameters():
    with pytest.raises(ConfigError):
        SessionBreak(range_bars=0)
    with pytest.raises(ConfigError):
        SessionBreak(atr_mult=0.0)
    with pytest.raises(ConfigError):
        SessionBreak(open_hour=99)


# ------------------------------------------------------------------ e2e through the fleet

def test_runs_clean_end_to_end_and_breaches_nothing():
    from harness.evaluate import run_e2e
    bars = make_bars(n=200, seed=7003, regime="chop")
    res = run_e2e(_cls(), bars)
    assert res.errors == [], "strategy raised during e2e: %s" % res.errors[:3]
    assert res.risk_breaches == 0, "risk gate failed %d time(s)" % res.risk_breaches
