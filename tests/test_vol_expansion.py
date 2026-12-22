"""
Bot — VolExpansion. Behavioural contract, written BEFORE the module exists.

THE THESIS
  The fleet's Donchian breakout waits for a PRICE extreme; FadeExtreme fades one. VolExpansion
  trades a DIFFERENT quantity entirely: the VOLATILITY REGIME. It does not care where price sits
  in its range. It fires only when the current ATR(lookback) expands beyond a rolling gate built
  from its OWN recent ATR history -- `vol_gate_mult` x the median ATR over the trailing
  `vol_window`. Only then does it take the direction of the last closed bar's body (up-close ->
  buy, down-close -> sell), sizing the stop at `atr_mult` x ATR.

  Because the trigger is a volatility STATISTIC (a ratio of ATR to its own trailing median) and
  not a price level, this strategy is uncorrelated with a price-extreme breakout BY CONSTRUCTION:
  a bar can be a price extreme with flat volatility, or a volatility expansion with no price
  extreme, and the two conditions almost never coincide.

WHAT THIS FILE PINS
  1. REGISTRATION — the module registers itself and exposes name + valid RiskLimits.
  2. THE OWN TRIGGER — fires when ATR expands beyond the gate, HOLDS when it does not, in BOTH
     directions (up body -> buy, down body -> sell). A strategy that ignores the gate and trades
     every bar is not this strategy.
  3. R3 SIZING — lots are clamped to limits.max_lot; the raw position_size result is never
     proposed (at a small ATR the raw size is tens of lots against max_lot=1.0).
  4. R4 IRON INVARIANT — no entry decision without a stop, over every fixture bar.
  5. R5 DETERMINISM — no clock, no RNG: identical inputs give an identical decision sequence.
  6. R6 PARAMS — a non-empty search space, round-trips, rejects unknown keys, rejects nonsense.
  7. E2E — runs clean through the fleet harness on the pinned chop fixture with zero breaches.

Run: pytest tests/test_vol_expansion.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

from typing import List

import pytest

from harness.market import make_bars
from mql5bots import registry
from mql5bots.core import (
    AccountState,
    Bar,
    ConfigError,
    Decision,
    Position,
    RiskLimits,
)

VE = "vol_expansion"


def _account(equity: float = 10_000.0, positions: int = 0) -> AccountState:
    a = AccountState(balance=equity, equity=equity, day_start_equity=equity)
    for i in range(positions):
        a.positions.append(Position(symbol="EURUSD", side="buy", lots=0.1,
                                    entry=1.10, stop=1.09, ticket=i + 1))
    return a


def _cls():
    assert VE in registry.all_strategies(), (
        "module must register itself via @register — auto-discovery imports the sibling, so a "
        "missing registry entry is the visible signature of an unregistered/absent module")
    return registry.get(VE)


def _strategy(**kw):
    return _cls()(**kw)


def _bars(n: int = 200, seed: int = 7002, regime: str = "chop"):
    return make_bars(n=n, seed=seed, regime=regime)


# --------------------------------------------------------------- a deterministic volatility fixture

def _flat_bars(count: int, price: float = 100.0, rng: float = 0.2) -> List[Bar]:
    """`count` bars of a CONSTANT small true range — a low-volatility baseline."""
    out: List[Bar] = []
    for i in range(count):
        out.append(Bar(time=1_000_000 + i * 3600, open=price, high=price + rng / 2.0,
                       low=price - rng / 2.0, close=price, tick_volume=100.0))
    return out


def _expansion_bar(time: int, direction: str, price: float = 100.0, span: float = 5.0) -> Bar:
    """One bar whose range (and thus ATR) is many times the flat baseline."""
    if direction == "up":
        return Bar(time=time, open=price, high=price + span, low=price, close=price + span,
                   tick_volume=1000.0)
    return Bar(time=time, open=price + span, high=price + span, low=price, close=price,
               tick_volume=1000.0)


def _drift_bars(count: int, start: float = 100.0, step: float = 0.1,
                rng: float = 0.2) -> List[Bar]:
    """`count` bars that DRIFT far in price with a CONSTANT per-bar true range.

    Price travels a large distance (a multi-bar extreme) while ATR stays flat — the exact bar
    series a price-extreme rule calls an extreme and a volatility rule calls nothing.
    """
    out: List[Bar] = []
    for i in range(count):
        price = start + i * step
        out.append(Bar(time=1_000_000 + i * 3600, open=price, high=price + rng / 2.0,
                       low=price - rng / 2.0, close=price, tick_volume=100.0))
    return out


def _expansion_fixture(direction: str):
    """A long flat history plus one final, closed expansion bar."""
    hist = _flat_bars(60)
    trigger = _expansion_bar(hist[-1].time + 3600, direction)
    return hist, trigger


# small, unambiguous parameters for the trigger tests
_FAST = dict(lookback=5, vol_window=20, vol_gate_mult=1.5, atr_mult=1.5)


# ------------------------------------------------------------------ registration

def test_vol_expansion_is_registered():
    assert VE in registry.all_strategies(), (
        "module must register itself via @register — auto-discovery imports the sibling and "
        "a missing entry is the visible signature of an unregistered module")


def test_exposes_name_and_valid_limits():
    cls = _cls()
    assert cls.name == VE
    assert isinstance(cls.limits, RiskLimits)
    cls.limits.validate()


# ------------------------------------------------------------------ the trigger (the thesis)

def test_an_up_body_on_atr_expansion_buys():
    """ATR expands beyond its trailing gate, and the bar closed UP -> buy."""
    s = _strategy(**_FAST)
    hist, trigger = _expansion_fixture("up")
    d = s.on_bar(trigger, hist, _account())
    assert d.action == "buy", (
        "volatility expansion with an up-closing body must buy, got %r (%s)"
        % (d.action, d.reason))
    assert d.stop is not None and d.stop < trigger.close, "the stop must sit below the long"


def test_a_down_body_on_atr_expansion_sells():
    """ATR expands beyond its trailing gate, and the bar closed DOWN -> sell."""
    s = _strategy(**_FAST)
    hist, trigger = _expansion_fixture("down")
    d = s.on_bar(trigger, hist, _account())
    assert d.action == "sell", (
        "volatility expansion with a down-closing body must sell, got %r (%s)"
        % (d.action, d.reason))
    assert d.stop is not None and d.stop > trigger.close, "the stop must sit above the short"


def test_flat_volatility_holds_even_with_a_directional_body():
    """No expansion means no trade: ATR at its own trailing median must NOT fire.

    The body here is unambiguously up, so a strategy that ignored the volatility gate would
    buy. Holding proves the gate — not the body — is what gates entry.
    """
    s = _strategy(**_FAST)
    hist = _flat_bars(60)
    trigger = Bar(time=hist[-1].time + 3600, open=100.0, high=100.2, low=100.0, close=100.1)
    d = s.on_bar(trigger, hist, _account())
    assert d.action == "hold", (
        "ATR without expansion must not fire, got %r (%s)" % (d.action, d.reason))


def test_holds_while_warming_up():
    s = _strategy(**_FAST)
    hist = _flat_bars(3)
    d = s.on_bar(_flat_bars(1)[0], hist, _account())
    assert d.action == "hold", "a strategy with insufficient history must hold, got %r" % d.action


def test_holds_when_already_positioned():
    s = _strategy(**_FAST)
    hist, trigger = _expansion_fixture("up")
    d = s.on_bar(trigger, hist, _account(positions=1))
    assert d.action == "hold", "one position is the fleet default; a second is not proposed"


def test_the_hard_gate_is_consulted_before_any_entry():
    """A breached drawdown must produce a gate Decision, never an entry."""
    s = _strategy(**_FAST)
    hist, trigger = _expansion_fixture("up")
    blown = AccountState(balance=10_000.0, equity=5_000.0, day_start_equity=10_000.0,
                         peak_equity=10_000.0)
    d = s.on_bar(trigger, hist, blown)
    assert d.action in ("close", "hold"), (
        "a breached account must not receive an entry, got %r" % d.action)


# ------------------------------------------------------------------ R3 sizing (the clamp)

def test_lots_are_clamped_to_max_lot_and_never_exceed_it():
    """The raw risk-based size is large here; the proposal must still respect max_lot.

    At this fixture's ATR the raw `position_size` returns tens of lots against max_lot=1.0.
    Proposing the raw value is the defect this test exists to catch.
    """
    from mql5bots.core import position_size

    s = _strategy(**_FAST)
    hist, trigger = _expansion_fixture("up")
    d = s.on_bar(trigger, hist, _account())
    assert d.action == "buy", "fixture must produce an entry to exercise the clamp"
    assert d.lots <= float(s.limits.max_lot), (
        "proposed %.4f lots exceeds max_lot %.4f" % (d.lots, s.limits.max_lot))
    assert d.lots == float(s.limits.max_lot), (
        "the clamp must actually bind on this fixture, not pass by doing nothing")

    # prove the clamp binds (not a vacuous pass): the raw size must exceed max_lot
    stop_distance = trigger.close - d.stop          # a long: stop sits below entry
    raw = position_size(10_000.0, s.limits.max_risk_per_trade, stop_distance)
    assert raw > float(s.limits.max_lot), (
        "fixture stop too wide to bind the clamp (raw=%.2f); the assertion above is vacuous"
        % raw)


def test_lots_never_exceed_max_lot_over_every_fixture_bar():
    s = _strategy(lookback=10, vol_window=30, vol_gate_mult=1.5, atr_mult=1.5)
    hist: List[Bar] = []
    for b in _bars(300, seed=31, regime="shock"):
        d = s.on_bar(b, hist, _account())
        if d.action in ("buy", "sell"):
            assert d.lots <= float(s.limits.max_lot), (
                "proposed %.4f lots exceeds max_lot at %r" % (d.lots, b))
        hist.append(b)


# ------------------------------------------------------------------ R4 iron invariant

def test_never_returns_a_naked_entry_over_every_fixture_bar():
    s = _strategy()
    bars = _bars(150, seed=99, regime="mixed")
    hist: List[Bar] = []
    for b in bars:
        d = s.on_bar(b, hist, _account())
        assert isinstance(d, Decision)
        if d.action in ("buy", "sell"):
            assert d.stop is not None, "naked entry at %r" % (b,)
            assert d.lots > 0
        d.validate()
        hist.append(b)


# ------------------------------------------------------------------ R5 determinism

def test_is_deterministic():
    a = _strategy(lookback=10, vol_window=30, vol_gate_mult=1.5, atr_mult=1.5)
    b = _strategy(lookback=10, vol_window=30, vol_gate_mult=1.5, atr_mult=1.5)
    hist = _bars(120, seed=12, regime="mixed")
    for i in range(40, len(hist)):
        da = a.on_bar(hist[i], hist[:i], _account())
        db = b.on_bar(hist[i], hist[:i], _account())
        assert da == db, "same inputs diverged at bar %d" % i


# ------------------------------------------------------------------ R6 params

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


def test_rejects_nonsense_parameters():
    with pytest.raises(ConfigError):
        _strategy(lookback=0)
    with pytest.raises(ConfigError):
        _strategy(vol_window=0)
    with pytest.raises(ConfigError):
        _strategy(vol_gate_mult=0.0)
    with pytest.raises(ConfigError):
        _strategy(atr_mult=0.0)
    s = _strategy()
    with pytest.raises(ConfigError):
        s.set_params({"atr_mult": -1.0})


# ------------------------------------------------------------------ e2e through the fleet

def test_runs_clean_end_to_end_on_the_pinned_chop_fixture():
    from harness.evaluate import run_e2e
    res = run_e2e(_cls(), _bars(200, seed=7002, regime="chop"))
    assert res.errors == [], "strategy raised during e2e: %s" % res.errors[:3]
    assert res.risk_breaches == 0, "risk gate failed %d time(s)" % res.risk_breaches


def test_trigger_is_a_volatility_statistic_not_a_price_extreme():
    """A price-extreme bar with NO volatility expansion must not fire.

    This is the constructive separation from a Donchian breakout. Price here DRIFTS far from
    where it started (a genuine multi-bar price extreme) while per-bar ATR stays flat, and the
    final bar closes UP. A rule that keyed off price level or body direction would buy; a
    volatility rule is silent. Holding proves the trigger is the ATR statistic.
    """
    s = _strategy(**_FAST)
    hist = _drift_bars(60)
    last = hist[-1]
    # the final closed bar keeps the same per-bar true range but closes up at a new price high
    trigger = Bar(time=last.time + 3600, open=last.close, high=last.close + 0.15,
                  low=last.close - 0.05, close=last.close + 0.1)
    assert trigger.close > max(b.close for b in hist), "fixture must sit at a price extreme"
    assert trigger.close > trigger.open, "fixture body must be directional (up)"
    d = s.on_bar(trigger, hist, _account())
    assert d.action == "hold", (
        "a price extreme without volatility expansion must not fire, got %r (%s)"
        % (d.action, d.reason))
