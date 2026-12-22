"""
CarryDifferential — the carry strategy. Behavioural contract, written BEFORE the module.

WHY THIS BOT EXISTS — carry is a different return source, not a different shape
  Every other bot in the fleet earns from PRICE SHAPE: a breakout buys strength, a fade sells
  it, a ladder quotes around a mid. Their returns are all functions of the same price path, so
  they are correlated by construction and diversify nothing.

  CarryDifferential earns from the INTEREST-RATE DIFFERENTIAL. The return accrues as swap while
  the position is held, and it is independent of whether price trends, chops or crashes. That
  structural independence is the whole point: a carry book and a breakout book can both lose to
  the same drawdown gate yet their edge comes from different, uncorrelated sources.

WHAT THIS FILE PINS
  1. SIGN (the thesis): the strategy HOLDS THE HIGHER-YIELDING LEG. With the base leg yielding
     more it goes long (buy); with the quote leg yielding more it goes short (sell). Asserted in
     BOTH directions, so the sign cannot be hard-wired to one side.
  2. FAIL CLOSED — with no injected carry table (the default) it proposes NOTHING. Exactly as
     news_guard fails closed on a missing calendar: silently trading an absent signal is the
     dangerous default.
  3. THE VOLATILITY GATE — carry is only harvested while realized volatility sits at or below a
     multiple of its OWN rolling median; when vol spikes above that, it stands aside.
  4. THE IRON INVARIANT — no entry without a stop (Decision.validate enforces it; this asserts
     the strategy never relies on the caller to catch it).
  5. SIZING CLAMP (R3) — lots are never proposed above `limits.max_lot`. Raw `position_size`
     is 14-50 lots against a max_lot of 1.0 at small ATR; returning it raw is the defect.
  6. DETERMINISM — no clock, no RNG, no I/O: identical inputs give an identical decision stream.
  7. PARAMS — a non-empty search space, round-trips, and rejects unknown/out-of-range values.
  8. E2E — runs clean through the harness and breaches nothing.

Run: pytest tests/test_carry_differential.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

from typing import Dict, List

import pytest

from harness.market import make_bars
from mql5bots import registry
from mql5bots.core import (AccountState, Bar, ConfigError, Decision, Position,
                           RiskLimits, position_size)

CD = "carry_differential"

#: A calm, constant-close fixture: close-to-close returns are exactly zero, so realized
#: volatility is 0 and the gate is open, while the tiny wicks leave a small but non-zero ATR.
#: That small ATR is what makes raw position_size blow past max_lot — the R3 defect fixture.
_CALM_PRICE = 1.10000
_CALM_WICK = 0.00005
_EQUITY = 10_000.0

#: Base (EUR) yields more than the quote (USD) -> hold the BASE leg -> go long.
HIGH_BASE = {"EUR": 0.050, "USD": 0.020}
#: Quote (USD) yields more than the base (EUR) -> hold the QUOTE leg -> go short.
HIGH_QUOTE = {"EUR": 0.020, "USD": 0.050}


def _cls():
    return registry.get(CD)


def _strategy(**kw):
    return _cls()(**kw)


def _account(equity: float = _EQUITY, positions: int = 0,
             day_start: float = None) -> AccountState:
    a = AccountState(balance=equity, equity=equity,
                     day_start_equity=equity if day_start is None else day_start)
    for i in range(positions):
        a.positions.append(Position(symbol="EURUSD", side="buy", lots=0.1,
                                    entry=1.10, stop=1.09, ticket=i + 1))
    return a


def _calm_bars(n: int, price: float = _CALM_PRICE, wick: float = _CALM_WICK,
               t0: int = 1_700_000_000) -> List[Bar]:
    """`n` flat-close bars: zero returns (gate open) and a tiny non-zero ATR."""
    return [Bar(time=t0 + i * 3600, open=price, high=price + wick,
                low=price - wick, close=price) for i in range(n)]


def _next_bar(after: Bar, price: float = _CALM_PRICE, wick: float = _CALM_WICK) -> Bar:
    return _calm_bars(1, price=price, wick=wick, t0=after.time + 3600)[0]


def _calm_history(n: int = 30) -> List[Bar]:
    return _calm_bars(n)


def _chop_bars(n: int = 140) -> List[Bar]:
    """"chop" is the harness' documented MEAN-REVERTING regime (the name matters: an unknown
    regime silently falls through to `mixed`)."""
    return make_bars(n=n, seed=7001, regime="chop")


# ------------------------------------------------------------------ registration

def test_carry_differential_is_registered():
    assert CD in registry.all_strategies(), (
        "module must register itself via @register — auto-discovery imports the sibling and "
        "the registry test pins it, so a missing entry is visible")


def test_exposes_name_and_valid_limits():
    cls = _cls()
    assert cls.name == CD
    assert isinstance(cls.limits, RiskLimits)
    cls.limits.validate()


# ------------------------------------------------------------------ the sign (the thesis)

def test_holds_the_higher_yielding_leg_when_the_base_yields_more():
    """EUR yields more than USD -> hold EUR -> LONG. The quote leg must NOT be the one held."""
    s = _strategy(carry_rates=HIGH_BASE, carry_threshold=0.0025, vol_lookback=5)
    hist = _calm_history()
    bar = _next_bar(hist[-1])
    d = s.on_bar(bar, hist, _account())
    assert d.action == "buy", (
        "a positive carry differential must hold the higher-yielding (base) leg, got %r" % d.action)
    assert d.action != "sell", "the lower-yielding leg must not be held"
    assert d.stop is not None and d.stop < bar.close, "the stop must sit below a long"


def test_holds_the_higher_yielding_leg_when_the_quote_yields_more():
    """USD yields more than EUR -> hold USD -> SHORT. Proves the sign is not hard-wired."""
    s = _strategy(carry_rates=HIGH_QUOTE, carry_threshold=0.0025, vol_lookback=5)
    hist = _calm_history()
    bar = _next_bar(hist[-1])
    d = s.on_bar(bar, hist, _account())
    assert d.action == "sell", (
        "a negative carry differential must hold the higher-yielding (quote) leg, got %r"
        % d.action)
    assert d.action != "buy", "the lower-yielding leg must not be held"
    assert d.stop is not None and d.stop > bar.close, "the stop must sit above a short"


def test_stands_aside_when_the_differential_is_below_the_threshold():
    """A differential too small to pay for the risk is not worth taking."""
    rates = {"EUR": 0.0200, "USD": 0.0190}          # 10bp < the 25bp threshold
    s = _strategy(carry_rates=rates, carry_threshold=0.0025, vol_lookback=5)
    hist = _calm_history()
    d = s.on_bar(_next_bar(hist[-1]), hist, _account())
    assert d.action == "hold", (
        "a differential under carry_threshold must not be traded, got %r" % d.action)


# ------------------------------------------------------------------ fail closed

def test_fails_closed_without_any_carry_data():
    """Default constructor injects no table: propose NOTHING (mirrors news_guard)."""
    s = _strategy()                                  # no carry_rates
    hist = _calm_history()
    d = s.on_bar(_next_bar(hist[-1]), hist, _account())
    assert d.action == "hold", (
        "with no carry table the strategy must fail closed, not invent a signal, got %r"
        % d.action)


def test_fails_closed_when_the_quote_legs_rate_is_missing():
    s = _strategy(carry_rates={"EUR": 0.05}, carry_threshold=0.0025, vol_lookback=5)
    hist = _calm_history()
    d = s.on_bar(_next_bar(hist[-1]), hist, _account())
    assert d.action == "hold", "an incomplete carry table must fail closed, got %r" % d.action


# ------------------------------------------------------------------ the volatility gate

def test_stands_aside_when_realized_vol_exceeds_its_rolling_median():
    """Calm history, then one large bar: realized vol spikes above its rolling median."""
    s = _strategy(carry_rates=HIGH_BASE, carry_threshold=0.0025, vol_gate_mult=1.0,
                  vol_lookback=5)
    hist = _calm_history(30)                          # 30 zero-return bars -> median vol 0
    spike = Bar(time=hist[-1].time + 3600, open=_CALM_PRICE, high=_CALM_PRICE * 1.05,
                low=_CALM_PRICE, close=_CALM_PRICE * 1.05)
    d = s.on_bar(spike, hist, _account())
    assert d.action == "hold", (
        "a volatility spike above the rolling median must close the gate, got %r" % d.action)
    assert "vol" in d.reason.lower(), (
        "the reason must name the volatility gate, got %r" % d.reason)


def test_consults_the_hard_gate_before_any_entry():
    s = _strategy(carry_rates=HIGH_BASE, carry_threshold=0.0025, vol_lookback=5)
    hist = _calm_history()
    acct = _account(day_start=2.0 * _EQUITY)          # 50% daily loss >= the 5% limit
    d = s.on_bar(_next_bar(hist[-1]), hist, acct)
    assert d.action in ("close", "hold"), (
        "the hard gate must be consulted first; it returned %r" % d.action)


# ------------------------------------------------------------------ R3: the sizing clamp

def test_lots_never_exceed_the_fleet_max_lot():
    """Tiny ATR fixture: raw position_size would propose far more than max_lot (R3 defect)."""
    s = _strategy(carry_rates=HIGH_BASE, carry_threshold=0.0025, vol_lookback=5, atr_mult=1.5)
    hist = _calm_history()
    bar = _next_bar(hist[-1])
    d = s.on_bar(bar, hist, _account())
    assert d.action == "buy", "fixture must produce an entry, got %r" % d.action
    assert d.lots > 0.0
    assert d.lots <= s.limits.max_lot, (
        "proposed %.4f lots against max_lot %.4f" % (d.lots, s.limits.max_lot))

    # Prove the clamp is doing real work: sizing the SAME stop raw would breach max_lot.
    stop_distance = bar.close - d.stop
    raw = position_size(_EQUITY, s.limits.max_risk_per_trade, stop_distance)
    assert raw > s.limits.max_lot, (
        "fixture must be one where raw sizing breaches max_lot (raw=%.2f, max_lot=%.2f); "
        "otherwise this test proves nothing" % (raw, s.limits.max_lot))
    assert d.lots == pytest.approx(s.limits.max_lot), (
        "the clamped size must equal max_lot here, got %.6f" % d.lots)


def test_raw_position_size_on_this_fixture_really_would_breach():
    """Guard against a fixture that stops exercising R3 (non-vacuity of the clamp test)."""
    stop_distance = 1.5 * (2.0 * _CALM_WICK)          # atr_mult x ATR on a uniform calm bar
    raw = position_size(_EQUITY, RiskLimits().max_risk_per_trade, stop_distance)
    assert raw > RiskLimits().max_lot


# ------------------------------------------------------------------ R4: iron invariant

def test_never_returns_a_naked_entry_over_every_fixture_bar():
    s = _strategy(carry_rates=HIGH_BASE, carry_threshold=0.0025, vol_lookback=5)
    bars = _calm_bars(60)
    hist: List[Bar] = []
    fired = 0
    for b in bars:
        d = s.on_bar(b, hist, _account())
        assert isinstance(d, Decision)
        if d.action in ("buy", "sell"):
            fired += 1
            assert d.stop is not None, "naked entry at %r" % (b,)
            assert d.lots > 0
            assert d.lots <= s.limits.max_lot
        d.validate()
        hist.append(b)
    assert fired > 0, "the fixture never triggered an entry, so the invariant was not exercised"


def test_holds_when_already_positioned():
    s = _strategy(carry_rates=HIGH_BASE, carry_threshold=0.0025, vol_lookback=5)
    hist = _calm_history()
    d = s.on_bar(_next_bar(hist[-1]), hist, _account(positions=1))
    assert d.action == "hold", "one position is the fleet default; a second is not proposed"


# ------------------------------------------------------------------ R5: determinism

def test_is_deterministic():
    a = _strategy(carry_rates=HIGH_BASE, carry_threshold=0.0025, vol_lookback=10)
    b = _strategy(carry_rates=HIGH_BASE, carry_threshold=0.0025, vol_lookback=10)
    bars = _chop_bars(90)
    for i in range(15, len(bars)):
        da = a.on_bar(bars[i], bars[:i], _account())
        db = b.on_bar(bars[i], bars[:i], _account())
        assert da == db, "same inputs diverged at bar %d" % i


# ------------------------------------------------------------------ R6: params

def test_params_are_a_non_empty_search_space_and_roundtrip():
    s = _strategy()
    p: Dict[str, float] = dict(s.params())
    assert p, "params() must expose a search space for the evolution harness"
    for k, v in p.items():
        assert isinstance(k, str) and isinstance(v, float)
    s.set_params(p)
    assert s.params() == p
    with pytest.raises(ConfigError):
        s.set_params({"__no_such_param__": 1.0})


def test_rejects_nonsense_parameters():
    with pytest.raises(ConfigError):
        _strategy(vol_lookback=0)
    with pytest.raises(ConfigError):
        _strategy(carry_threshold=-1.0)
    s = _strategy()
    with pytest.raises(ConfigError):
        s.set_params({"vol_lookback": 0.0})
    with pytest.raises(ConfigError):
        s.set_params({"vol_gate_mult": 0.0})


# ------------------------------------------------------------------ e2e through the fleet

def test_runs_clean_end_to_end_and_breaches_nothing():
    from harness.evaluate import run_e2e
    res = run_e2e(_cls(), make_bars(n=200, seed=7001, regime="chop"))
    assert res.errors == [], "strategy raised during e2e: %s" % res.errors[:3]
    assert res.risk_breaches == 0, "risk gate failed %d time(s)" % res.risk_breaches
