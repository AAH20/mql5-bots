"""
TDD contract for the Risk Governor (fleet bot #2 in the strategy doc).

Written BEFORE the implementation. Every test here failed on first run against a stub that
returned a plausible-but-wrong answer, so each assertion is known to be able to fail.

The governor is a risk OVERLAY: it takes a child strategy's proposed decision and passes it
through, resizes it, or blocks it. It never invents a signal of its own.
"""
from __future__ import annotations

import pytest

from harness.evaluate import run_e2e
from harness.market import golden_bars, make_bars, stress_bars
from mql5bots.core import AccountState, Bar, ConfigError, Decision, Position, RiskLimits
from mql5bots.risk_governor import RiskGovernor

BARS = golden_bars()


class _GreedyChild:
    """Always wants to buy 99 lots with a 10-point stop. The governor must tame it."""

    name = "greedy_child"

    def on_bar(self, bar, history, account):
        return Decision(action="buy", lots=99.0, stop=bar.close - 10.0,
                        take=bar.close + 20.0, reason="greedy")

    def params(self):
        return {"unused": 0.0}

    def set_params(self, params):
        return None


class _NakedChild:
    """Proposes an entry with NO stop — the fleet's iron invariant forbids it."""

    name = "naked_child"

    def on_bar(self, bar, history, account):
        return Decision(action="buy", lots=1.0, stop=None, reason="no stop")

    def params(self):
        return {"unused": 0.0}

    def set_params(self, params):
        return None


def _acct(equity, balance=None, positions=(), day_start=None):
    return AccountState(balance=balance if balance is not None else equity,
                        equity=equity,
                        day_start_equity=day_start if day_start is not None else equity,
                        positions=list(positions))


def _bar(price=2000.0):
    return Bar(time=1_760_000_000, open=price, high=price + 1.0, low=price - 1.0,
               close=price, tick_volume=100.0)


def test_blocks_entry_when_drawdown_limit_is_breached():
    gov = RiskGovernor(child=_GreedyChild(), limits=RiskLimits(max_drawdown=0.10))
    d = gov.on_bar(_bar(), [], _acct(equity=8_000.0, balance=10_000.0))
    assert d.action == "hold"
    assert "drawdown" in d.reason
    assert gov.stats()["blocked_drawdown"] == 1


def test_blocks_entry_when_daily_loss_limit_is_breached():
    gov = RiskGovernor(child=_GreedyChild(), limits=RiskLimits(max_daily_loss=0.05))
    d = gov.on_bar(_bar(), [], _acct(equity=9_000.0, day_start=10_000.0))
    assert d.action == "hold"
    assert "daily" in d.reason
    assert gov.stats()["blocked_daily_loss"] == 1


def test_blocks_new_entry_when_position_limit_is_reached():
    gov = RiskGovernor(child=_GreedyChild(), limits=RiskLimits(max_positions=2))
    open_positions = [Position(symbol="FIXTURE", side="buy", lots=0.1, entry=2000.0,
                               stop=1990.0, ticket=i) for i in (1, 2)]
    d = gov.on_bar(_bar(), [], _acct(equity=10_000.0, positions=open_positions))
    assert d.action == "hold"
    assert gov.stats()["blocked_max_positions"] == 1


def test_resizes_lots_down_to_the_risk_budget():
    """equity 10k, risk 1% -> budget 100. entry 2000, stop 1990 -> 10 pts -> 10 lots.
    max_lot 20 lets the budget bind, so the governor must return exactly 10.0."""
    gov = RiskGovernor(child=_GreedyChild(),
                       limits=RiskLimits(max_risk_per_trade=0.01, max_lot=20.0))
    d = gov.on_bar(_bar(2000.0), [], _acct(equity=10_000.0))
    assert d.action == "buy"
    assert d.lots == pytest.approx(10.0, rel=1e-6)
    assert gov.stats()["resized"] == 1


def test_never_exceeds_max_lot():
    gov = RiskGovernor(child=_GreedyChild(),
                       limits=RiskLimits(max_risk_per_trade=0.05, max_lot=1.5))
    d = gov.on_bar(_bar(2000.0), [], _acct(equity=100_000.0))
    assert d.lots <= 1.5
    assert d.lots == pytest.approx(1.5, rel=1e-6)


def test_converts_a_naked_entry_into_a_hold_and_counts_it():
    gov = RiskGovernor(child=_NakedChild(), limits=RiskLimits())
    d = gov.on_bar(_bar(), [], _acct(equity=10_000.0))
    assert d.action == "hold"
    assert gov.stats()["blocked_no_stop"] == 1


def test_passes_a_compliant_decision_through_unchanged():
    gov = RiskGovernor(child=_GreedyChild(), limits=RiskLimits(max_lot=20.0))
    d = gov.on_bar(_bar(2000.0), [], _acct(equity=1_000.0))   # budget 10 -> 1.0 lot
    assert d.action == "buy"
    assert d.stop is not None and d.take is not None
    assert gov.stats()["accepted"] == 1


def test_params_are_a_non_empty_search_space_and_roundtrip():
    gov = RiskGovernor(child=_GreedyChild(), limits=RiskLimits())
    p = gov.params()
    assert p and all(isinstance(v, float) for v in p.values())
    gov.set_params(p)
    assert gov.params() == p
    with pytest.raises(ConfigError):
        gov.set_params({"nope": 1.0})


def test_params_cannot_exceed_the_hard_limits():
    """A tuner must not be able to widen the risk cap past the governor's own limit."""
    gov = RiskGovernor(child=_GreedyChild(), limits=RiskLimits(max_risk_per_trade=0.01))
    with pytest.raises(ConfigError):
        gov.set_params({"risk_frac": 0.09})


def test_is_deterministic_on_the_golden_fixture():
    a = run_e2e(RiskGovernor, BARS[:200])
    b = run_e2e(RiskGovernor, BARS[:200])
    assert a.metrics == b.metrics


def test_survives_the_crash_fixture_within_the_drawdown_budget():
    gov_limits = RiskLimits(max_drawdown=0.20)
    res = run_e2e(RiskGovernor, stress_bars(), limits=gov_limits)
    assert res.errors == []
    assert res.risk_breaches == 0
    assert res.metrics["max_drawdown"] <= 0.30


def test_standalone_governor_trades_on_a_trending_fixture():
    """With no child injected it must still be a working strategy, not a no-op."""
    res = run_e2e(RiskGovernor, make_bars(n=400, seed=5, regime="trend"))
    assert res.errors == []
    assert res.trades >= 1, "governor opened no trades on a clean trend"
