"""
TDD contract for bot #8 — the Portfolio Governor.

Written BEFORE the implementation. On first run every behavioural test here failed against a
deliberate stub that returned a plausible-but-wrong answer (``hold`` for every bar, an empty
``allocations()`` dict, a no-op ``set_params``), so each assertion is known to be able to fail
for the RIGHT reason rather than a ModuleNotFoundError.

The governor is a PORTFOLIO-level risk layer, not a strategy: it wraps N child strategies and
enforces the limits no single strategy can see —
  (a) a per-child drawdown budget,
  (b) a total-open-risk cap summed across children,
  (c) a kill-switch that halts ALL children once portfolio drawdown exceeds a threshold,
  (d) a correlation-aware exposure cap: two children whose injected pairwise correlation
      exceeds ``corr_threshold`` may not both hold a position simultaneously.

This is the SHIPPABLE component, so it carries the heaviest suite in the wave.
"""
from __future__ import annotations

import pytest

from harness.evaluate import run_e2e
from harness.market import golden_bars, make_bars
from mql5bots import registry
from mql5bots.core import (AccountState, Bar, ConfigError, Decision, Position, RiskLimits)
from mql5bots.portfolio_governor import PortfolioGovernor

T0 = 1_760_000_000


# --------------------------------------------------------------------------- fixtures

class _GreedyChild:
    """Always wants to buy 99 lots with a tight stop. The governor must tame it."""

    def __init__(self, name="greedy", lots=99.0, stop_delta=10.0):
        self.name = name
        self._lots = lots
        self._stop_delta = stop_delta
        self.calls = 0

    def on_bar(self, bar, history, account):
        self.calls += 1
        return Decision(action="buy", lots=self._lots, stop=bar.close - self._stop_delta,
                        take=bar.close + 2.0 * self._stop_delta, reason="greedy")

    def params(self):
        return {"unused": 0.0}

    def set_params(self, params):
        return None


class _HoldChild:
    """A child that never wants to trade — useful for isolating the governor's own gates."""

    def __init__(self, name="holder"):
        self.name = name

    def on_bar(self, bar, history, account):
        return Decision(action="hold", reason="idle")

    def params(self):
        return {"unused": 0.0}

    def set_params(self, params):
        return None


class _NakedChild:
    """Proposes an entry with NO stop — the fleet's iron invariant forbids it."""

    def __init__(self, name="naked"):
        self.name = name

    def on_bar(self, bar, history, account):
        return Decision(action="buy", lots=1.0, stop=None, reason="no stop")

    def params(self):
        return {"unused": 0.0}

    def set_params(self, params):
        return None


def _acct(equity, balance=None, positions=(), day_start=None, peak=None):
    return AccountState(balance=balance if balance is not None else equity,
                        equity=equity,
                        day_start_equity=day_start if day_start is not None else equity,
                        positions=list(positions), peak_equity=peak)


def _bar(price=2000.0, t=T0):
    return Bar(time=t, open=price, high=price + 1.0, low=price - 1.0, close=price,
               tick_volume=100.0)


def _holding_from(decision, ticket=1):
    """An open Position mirroring the last admitted entry, for the next bar's AccountState."""
    return Position(symbol="FIXTURE", side=decision.action, lots=decision.lots,
                    entry=2000.0, stop=decision.stop, take=decision.take, ticket=ticket)


# --------------------------------------------------------------------------- R1: shape

def test_registers_with_name_and_valid_limits():
    assert PortfolioGovernor.name == "portfolio_governor"
    assert isinstance(PortfolioGovernor.limits, RiskLimits)
    PortfolioGovernor.limits.validate()
    assert "portfolio_governor" in registry.all_strategies()


def test_add_registers_a_child_and_allocations_report_a_scale():
    gov = PortfolioGovernor()
    gov.add("child_a", _HoldChild("child_a"))
    alloc = gov.allocations()
    assert "child_a" in alloc, "an added child must appear in allocations()"
    assert 0.0 <= alloc["child_a"] <= 1.0
    assert alloc["child_a"] == pytest.approx(1.0, abs=1e-9)


def test_add_rejects_a_duplicate_name():
    gov = PortfolioGovernor()
    gov.add("dup", _HoldChild("dup"))
    with pytest.raises(ConfigError):
        gov.add("dup", _HoldChild("dup"))


def test_allocations_report_the_builtin_default_when_no_children_added():
    gov = PortfolioGovernor()
    alloc = gov.allocations()
    assert alloc, "a bare governor must still expose its built-in child"
    assert all(0.0 <= v <= 1.0 for v in alloc.values())


# --------------------------------------------------------------------------- kill-switch

def test_kill_switch_halts_all_children_on_portfolio_drawdown():
    gov = PortfolioGovernor(portfolio_max_drawdown=0.15,
                            limits=RiskLimits(max_drawdown=0.50))
    gov.add("a", _GreedyChild("a"))
    gov.add("b", _GreedyChild("b"))

    d = gov.on_bar(_bar(), [], _acct(equity=8_000.0, balance=10_000.0))   # 20% drawdown
    assert d.action in ("hold", "close")
    assert "kill" in d.reason.lower()
    assert gov.stats()["killed"] == 1
    assert all(v == 0.0 for v in gov.allocations().values()), \
        "the kill-switch must halt EVERY child, not just the offender"

    # A kill-switch that silently resets is not a kill-switch: a recovered account stays halted.
    d2 = gov.on_bar(_bar(), [], _acct(equity=10_000.0, balance=10_000.0))
    assert d2.action in ("hold", "close")
    assert gov.stats()["killed"] == 1
    assert all(v == 0.0 for v in gov.allocations().values())


# --------------------------------------------------------------------------- correlation cap

def test_correlation_cap_blocks_a_correlated_child_and_allows_an_uncorrelated_one():
    gov = PortfolioGovernor(correlations={("a", "b"): 0.9, ("a", "c"): 0.05,
                                          ("b", "c"): 0.05},
                            corr_threshold=0.7,
                            limits=RiskLimits(max_risk_per_trade=0.01, max_lot=50.0))
    gov.add("a", _GreedyChild("a"))
    gov.add("b", _GreedyChild("b"))
    gov.add("c", _GreedyChild("c"))

    first = gov.on_bar(_bar(), [], _acct(equity=10_000.0))
    assert first.action == "buy"
    alloc = gov.allocations()
    assert alloc["b"] == 0.0, "b correlates 0.9 with the holder a and must be shut out"
    assert alloc["c"] == pytest.approx(1.0), "c uncorrelated (0.05) must remain permitted"

    # Next bar: a already holds (no pyramiding), b is vetoed by correlation, c is admitted.
    holding = [_holding_from(first)]
    second = gov.on_bar(_bar(), [], _acct(equity=10_000.0, positions=holding))
    assert second.action == "buy"
    assert gov.stats()["blocked_correlation"] == 1


# --------------------------------------------------------------------------- total risk cap

def test_total_open_risk_cap_binds_across_children():
    gov = PortfolioGovernor(max_total_risk=0.015, corr_threshold=1.0,
                            limits=RiskLimits(max_risk_per_trade=0.01, max_lot=50.0))
    gov.add("a", _GreedyChild("a"))
    gov.add("b", _GreedyChild("b"))

    first = gov.on_bar(_bar(), [], _acct(equity=10_000.0))
    assert first.action == "buy"
    assert gov.allocations()["b"] < 1.0, \
        "the first child consumed part of the shared risk budget, so b's scale must shrink"

    holding = [_holding_from(first)]
    second = gov.on_bar(_bar(), [], _acct(equity=10_000.0, positions=holding))
    assert second.action == "hold", "the total-open-risk cap must bind the second entry"
    assert gov.stats()["blocked_total_risk"] == 1


# --------------------------------------------------------------------------- per-child dd

def test_per_child_drawdown_budget_binds_only_the_offending_child():
    gov = PortfolioGovernor(child_drawdowns={"a": 0.20}, per_child_dd_budget=0.10,
                            corr_threshold=1.0,
                            limits=RiskLimits(max_risk_per_trade=0.01, max_lot=50.0))
    gov.add("a", _GreedyChild("a"))
    gov.add("b", _GreedyChild("b"))

    alloc = gov.allocations()
    assert alloc["a"] == 0.0, "a is over its per-child drawdown budget and must be stood down"
    assert alloc["b"] == pytest.approx(1.0), "b is unaffected — the budget is per child"

    d = gov.on_bar(_bar(), [], _acct(equity=10_000.0))
    assert d.action == "buy", "b must still be able to trade while a is stood down"
    assert gov.stats()["blocked_child_dd"] == 1


def test_observed_drawdown_stands_a_holder_down_and_forces_a_close():
    gov = PortfolioGovernor(per_child_dd_budget=0.10, portfolio_max_drawdown=0.90,
                            corr_threshold=1.0,
                            limits=RiskLimits(max_risk_per_trade=0.01, max_lot=50.0,
                                              max_drawdown=0.90))
    gov.add("a", _GreedyChild("a"))

    first = gov.on_bar(_bar(), [], _acct(equity=10_000.0))
    assert first.action == "buy"

    # Same child now holds while the portfolio is 25% down: its own 10% budget is blown.
    holding = [_holding_from(first)]
    d = gov.on_bar(_bar(), [],
                   _acct(equity=7_500.0, positions=holding, peak=10_000.0))
    assert d.action == "close", "a child past its drawdown budget must be flattened"
    assert "child" in d.reason.lower()
    assert gov.stats()["child_dd_close"] == 1


# --------------------------------------------------------------------------- gate first

def test_hard_gate_takes_precedence_over_children():
    gov = PortfolioGovernor(limits=RiskLimits(max_drawdown=0.10))
    child = _GreedyChild("a")
    gov.add("a", child)

    d = gov.on_bar(_bar(), [], _acct(equity=8_000.0, balance=10_000.0))    # 20% drawdown
    assert d.action in ("hold", "close")
    assert "drawdown" in d.reason
    assert child.calls == 0, "no child may be consulted once the shared hard gate has fired"
    assert gov.stats()["accepted"] == 0


# --------------------------------------------------------------------------- R3: sizing

def test_sizing_routes_through_position_size_and_respects_the_budget():
    """equity 10k, risk 1% -> budget 100. entry 2000, stop 1990 -> 10 pts -> 10 lots.
    max_lot 20 lets the risk budget bind, so the governor must return exactly 10.0."""
    gov = PortfolioGovernor(limits=RiskLimits(max_risk_per_trade=0.01, max_lot=20.0))
    gov.add("a", _GreedyChild("a", stop_delta=10.0))
    d = gov.on_bar(_bar(2000.0), [], _acct(equity=10_000.0))
    assert d.action == "buy"
    assert d.lots == pytest.approx(10.0, rel=1e-9)
    assert gov.stats()["accepted"] == 1


def test_lots_never_exceed_max_lot():
    gov = PortfolioGovernor(limits=RiskLimits(max_risk_per_trade=0.05, max_lot=1.5))
    gov.add("a", _GreedyChild("a", stop_delta=10.0))
    d = gov.on_bar(_bar(2000.0), [], _acct(equity=100_000.0))
    assert d.action == "buy"
    assert d.lots <= 1.5
    assert d.lots == pytest.approx(1.5, rel=1e-9)


# --------------------------------------------------------------------------- R4: no naked entry

def test_no_naked_entry_on_every_fixture_bar():
    gov = PortfolioGovernor()
    gov.add("naked", _NakedChild("naked"))
    gov.add("a", _GreedyChild("a"))

    acct = _acct(equity=10_000.0)
    hist = []
    bars = make_bars(n=120, seed=99, regime="mixed")
    for b in bars:
        d = gov.on_bar(b, hist, acct)
        assert isinstance(d, Decision)
        if d.action in ("buy", "sell"):
            assert d.stop is not None, "naked entry emitted on bar %r" % (b,)
            assert d.lots > 0
        d.validate()
        hist.append(b)
    assert gov.stats()["blocked_no_stop"] == len(bars), \
        "every stopless proposal must be converted to a block"


# --------------------------------------------------------------------------- R5: determinism

def test_is_deterministic_across_two_e2e_runs():
    bars = make_bars(n=200, seed=1234, regime="mixed")
    a = run_e2e(PortfolioGovernor, bars)
    b = run_e2e(PortfolioGovernor, bars)
    assert a.metrics == b.metrics
    assert a.pnls == b.pnls


def test_two_instances_emit_identical_decision_sequences():
    bars = make_bars(n=80, seed=77, regime="chop")

    def _run():
        gov = PortfolioGovernor()
        gov.add("a", _GreedyChild("a"))
        out = []
        hist = []
        for b in bars:
            out.append(gov.on_bar(b, hist, _acct(10_000.0)))
            hist.append(b)
        return out

    assert _run() == _run()


# --------------------------------------------------------------------------- R6: params

def test_params_are_a_non_empty_search_space_and_roundtrip():
    gov = PortfolioGovernor()
    p = gov.params()
    assert p and all(isinstance(v, float) for v in p.values())
    assert set(p) == {"portfolio_max_drawdown", "max_total_risk",
                      "corr_threshold", "per_child_dd_budget"}
    gov.set_params(p)
    assert gov.params() == p
    with pytest.raises(ConfigError):
        gov.set_params({"nope": 1.0})


def test_set_params_rejects_out_of_range_values():
    gov = PortfolioGovernor()
    for bad in ({"portfolio_max_drawdown": 0.0}, {"portfolio_max_drawdown": 1.5},
                {"max_total_risk": 0.0}, {"max_total_risk": 2.0},
                {"corr_threshold": 1.5}, {"per_child_dd_budget": 0.0}):
        with pytest.raises(ConfigError):
            gov.set_params(bad)


def test_constructor_validates_bounds():
    for kwargs in ({"portfolio_max_drawdown": 0.0}, {"max_total_risk": 2.0},
                   {"corr_threshold": -0.1}, {"per_child_dd_budget": 0.0}):
        with pytest.raises(ConfigError):
            PortfolioGovernor(**kwargs)


# --------------------------------------------------------------------------- e2e / integrity

def test_allocations_are_always_in_the_unit_interval():
    gov = PortfolioGovernor(max_total_risk=0.02,
                            limits=RiskLimits(max_risk_per_trade=0.01, max_lot=50.0))
    gov.add("a", _GreedyChild("a"))
    gov.add("b", _GreedyChild("b"))
    gov.on_bar(_bar(), [], _acct(equity=10_000.0))
    alloc = gov.allocations()
    assert alloc and all(0.0 <= v <= 1.0 for v in alloc.values())


def test_run_e2e_on_the_chop_fixture_is_clean():
    res = run_e2e(PortfolioGovernor, make_bars(n=200, seed=7007, regime="chop"))
    assert res.errors == []
    assert res.risk_breaches == 0


def test_the_governor_with_no_children_is_still_a_working_strategy():
    """A bare governor must not be a no-op — it delegates to a deterministic built-in child."""
    res = run_e2e(PortfolioGovernor, make_bars(n=400, seed=5, regime="trend"),
                  params={"per_child_dd_budget": 0.9, "portfolio_max_drawdown": 0.9})
    assert res.errors == []
    assert res.trades >= 1, "the portfolio governor opened no trades on a clean trend"


def test_golden_fixture_runs_clean():
    res = run_e2e(PortfolioGovernor, golden_bars()[:200])
    assert res.errors == []
    assert res.risk_breaches == 0
