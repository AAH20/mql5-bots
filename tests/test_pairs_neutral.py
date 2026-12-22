"""
PairsNeutral — market-neutral cointegration reversion on a SPREAD. Written BEFORE the module.

WHAT THIS FILE PINS
  1. REGISTRATION — the module registers itself via @register with name 'pairs_neutral' and
     valid RiskLimits, so the fleet-wide conformance suite can see it.
  2. THE Z-SCORE — the spread's standard score is computed correctly on a hand-constructed
     series; every reversion decision is downstream of this single number.
  3. REVERSION IN BOTH DIRECTIONS — a rich spread (z above +entry_z) is SOLD, a cheap spread
     (z below -entry_z) is BOUGHT, and a z inside the band holds. This is the thesis.
  4. CONFIG — entry_z must be strictly greater than exit_z must be strictly greater than 0;
     __init__ raises ConfigError otherwise.
  5. THE IRON INVARIANT (R3/R4) — no entry decision without a stop, and the size never
     exceeds self.limits.max_lot (the fleet defect class of proposing a forbidden size).
  6. THE GATE (R2) — the hard risk gate is consulted FIRST and its Decision is returned
     unchanged when a limit is breached.
  7. DETERMINISM (R5) — identical inputs give an identical decision sequence. No clock, no RNG.
  8. PARAMS (R6) — a non-empty search space, round-trips, rejects unknown keys.
  9. E2E — runs clean through the fleet harness with zero risk breaches.

The module is resolved THROUGH THE REGISTRY and never imported at module scope, so while it
does not exist the failure is a real AssertionError naming the missing registration — not a
ModuleNotFoundError that would make the whole file uncollectable (which would be the WRONG red).

Run: pytest tests/test_pairs_neutral.py -ra -o addopts=""
"""
from __future__ import annotations

import math
import sys
from typing import List

import pytest

from harness.market import make_bars
from mql5bots import registry
from mql5bots.core import AccountState, Bar, ConfigError, Decision, RiskLimits

NAME = "pairs_neutral"


# ------------------------------------------------------------------ fixtures / accessors


def _account(equity: float = 10_000.0, positions: int = 0) -> AccountState:
    from mql5bots.core import Position
    a = AccountState(balance=equity, equity=equity, day_start_equity=equity)
    for i in range(positions):
        a.positions.append(Position(symbol="FIXTURE", side="buy", lots=0.1,
                                    entry=100.0, stop=99.0, ticket=i + 1))
    return a


def _cls():
    """Resolve the strategy class through the registry.

    Resolved lazily (never imported at module scope) so an absent module fails as a real
    AssertionError about the missing registration rather than a collection-time ImportError.
    """
    found = registry.all_strategies()
    assert NAME in found, (
        "pairs_neutral must register itself via @register; module missing or unregistered "
        "(registry has: %s)" % sorted(found))
    return found[NAME]


def _strategy(**kw):
    return _cls()(**kw)


def _module():
    """The implementation module, reached through the registered class."""
    return sys.modules[_cls().__module__]


def _bar(close: float, t: int = 0, wick: float = 0.5) -> Bar:
    """A flat-range bar whose close IS one spread observation."""
    return Bar(time=t, open=close, high=close + wick, low=close - wick, close=close)


def _spread_history(closes: List[float]) -> List[Bar]:
    return [_bar(c, t=i) for i, c in enumerate(closes)]


# ------------------------------------------------------------------ (1) registration


def test_pairs_neutral_is_registered():
    assert NAME in registry.all_strategies(), (
        "module must register itself via @register — auto-discovery imports the sibling and "
        "the registry test pins it, so a missing entry is visible")


def test_exposes_name_and_valid_limits():
    cls = _cls()
    assert cls.name == NAME
    assert isinstance(cls.limits, RiskLimits)
    cls.limits.validate()


# ------------------------------------------------------------------ (2) the z-score


def test_zscore_helper_is_correct_on_a_hand_built_series():
    z = _module().zscore
    # mean 3, population sd sqrt(2), last value 5 -> (5 - 3) / sqrt(2) = sqrt(2)
    assert abs(z([1.0, 2.0, 3.0, 4.0, 5.0]) - math.sqrt(2.0)) < 1e-9
    # a mirrored series puts the last value as far BELOW the mean as above it
    assert abs(z([1.0, 2.0, 3.0, 4.0, 5.0]) + z([5.0, 4.0, 3.0, 2.0, 1.0])) < 1e-9
    # a zero-dispersion series carries no information: z is defined as 0.0, not a crash
    assert z([7.0, 7.0, 7.0]) == 0.0
    assert z([]) == 0.0


# ------------------------------------------------------------------ (3) the reversion (thesis)


def test_a_rich_spread_is_sold_and_a_cheap_spread_is_bought():
    """z above +entry_z SELLS the spread; z below -entry_z BUYS it. The whole strategy."""
    s = _strategy(lookback=5, entry_z=1.5, exit_z=0.5, stop_z=3.0)
    hist = _spread_history([100.0, 100.0, 100.0, 100.0])

    rich = _bar(110.0, t=4)
    d_sell = s.on_bar(rich, hist, _account())
    assert d_sell.action == "sell", (
        "a spread at z=+2.0 (above +entry_z) must be SOLD, got %r" % d_sell.action)
    assert d_sell.stop is not None and d_sell.stop > rich.close, (
        "a short-of-spread stop must sit ABOVE the entry")

    cheap = _bar(90.0, t=4)
    d_buy = s.on_bar(cheap, hist, _account())
    assert d_buy.action == "buy", (
        "a spread at z=-2.0 (below -entry_z) must be BOUGHT, got %r" % d_buy.action)
    assert d_buy.stop is not None and d_buy.stop < cheap.close, (
        "a long-of-spread stop must sit BELOW the entry")


def test_a_z_inside_the_band_holds():
    s = _strategy(lookback=5, entry_z=2.0, exit_z=0.5)
    hist = _spread_history([100.0, 104.0, 96.0, 102.0])
    d = s.on_bar(_bar(100.0, t=4), hist, _account())
    assert d.action == "hold", "no reversion signal means no trade, got %r" % d.action


def test_fails_closed_while_warming_up():
    s = _strategy(lookback=10, entry_z=1.5, exit_z=0.5)
    d = s.on_bar(_bar(110.0, t=2), _spread_history([100.0, 100.0]), _account())
    assert d.action == "hold", "fewer than `lookback` spreads must fail closed, got %r" % d.action


# ------------------------------------------------------------------ (4) config


def test_rejects_entry_z_not_greater_than_exit_z():
    with pytest.raises(ConfigError):
        _strategy(entry_z=1.0, exit_z=1.0)
    with pytest.raises(ConfigError):
        _strategy(entry_z=0.5, exit_z=1.0)
    with pytest.raises(ConfigError):
        _strategy(entry_z=1.0, exit_z=0.0)
    with pytest.raises(ConfigError):
        _strategy(entry_z=1.0, exit_z=-0.5)


# ------------------------------------------------------------------ (5) R3 / R4


def test_size_is_never_above_max_lot():
    limits = RiskLimits(max_risk_per_trade=0.05, max_lot=0.05)
    s = _strategy(lookback=5, entry_z=1.5, exit_z=0.5, stop_z=3.0, limits=limits)
    hist = _spread_history([100.0, 100.0, 100.0, 100.0])
    rich = _bar(110.0, t=4)

    # Equity so large the raw risk size is millions of lots -> the clamp to max_lot binds.
    d = s.on_bar(rich, hist, _account(equity=1_000_000_000.0))
    assert d.action == "sell"
    assert d.lots <= limits.max_lot, (
        "size %.4f exceeded max_lot %.4f" % (d.lots, limits.max_lot))
    assert d.lots == 0.05

    # And it is a min(), not a constant: a tiny account proposes strictly less than max_lot.
    d2 = s.on_bar(rich, hist, _account(equity=10.0))
    assert d2.action == "sell"
    assert d2.lots < limits.max_lot, "tiny account should size below max_lot, got %r" % d2.lots
    assert 0.0 < d2.lots <= d.lots


def test_never_returns_a_naked_entry_over_every_fixture_bar():
    s = _strategy()
    bars = make_bars(n=200, seed=7006, regime="chop")
    hist: List[Bar] = []
    for b in bars:
        d = s.on_bar(b, hist, _account())
        assert isinstance(d, Decision)
        if d.action in ("buy", "sell"):
            assert d.stop is not None, "naked entry at %r" % (b,)
            assert d.lots > 0
        d.validate()
        hist.append(b)


# ------------------------------------------------------------------ (6) the gate


def test_hard_gate_is_consulted_first_and_returned_unchanged():
    from mql5bots.gate import hard_gate
    s = _strategy(lookback=5, entry_z=1.5, exit_z=0.5)
    hist = _spread_history([100.0, 100.0, 100.0, 100.0])
    rich = _bar(110.0, t=4)
    acct = _account(equity=7_000.0)
    acct.peak_equity = 10_000.0            # 30% drawdown -> the gate must fire
    expected = hard_gate(acct, s.limits)
    assert expected is not None, "fixture must breach a limit"
    assert s.on_bar(rich, hist, acct) == expected, (
        "on_bar must return the gate's Decision unchanged when a limit is breached")


# ------------------------------------------------------------------ (7) determinism


def test_is_deterministic():
    bars = make_bars(n=120, seed=7006, regime="chop")
    a = _strategy(lookback=15, entry_z=2.0, exit_z=0.5, stop_z=3.0)
    b = _strategy(lookback=15, entry_z=2.0, exit_z=0.5, stop_z=3.0)
    for i in range(20, len(bars)):
        da = a.on_bar(bars[i], bars[:i], _account())
        db = b.on_bar(bars[i], bars[:i], _account())
        assert da == db, "same inputs diverged at bar %d" % i


# ------------------------------------------------------------------ (8) params


def test_params_are_a_non_empty_search_space_and_roundtrip():
    s = _strategy()
    p = dict(s.params())
    assert p, "params() must expose a search space for the evolution harness"
    for k, v in p.items():
        assert isinstance(k, str) and isinstance(v, float)
    s.set_params(p)
    assert s.params() == p


def test_set_params_rejects_unknown_keys_and_out_of_range_values():
    s = _strategy()
    with pytest.raises(ConfigError):
        s.set_params({"__no_such_param__": 1.0})
    with pytest.raises(ConfigError):
        s.set_params({"exit_z": 5.0})       # would invert exit_z < entry_z
    with pytest.raises(ConfigError):
        s.set_params({"lookback": 1.0})


# ------------------------------------------------------------------ (9) e2e through the fleet


def test_runs_clean_end_to_end_and_breaches_nothing():
    from harness.evaluate import run_e2e
    bars = make_bars(n=200, seed=7006, regime="chop")
    res = run_e2e(_cls(), bars)
    assert res.bars == 200
    assert res.errors == [], "strategy raised during e2e: %s" % res.errors[:3]
    assert res.risk_breaches == 0, "risk gate failed %d time(s)" % res.risk_breaches
