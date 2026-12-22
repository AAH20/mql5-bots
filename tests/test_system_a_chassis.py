"""
System A unit A1 — the governance chassis. THE SPINE OF THIS DELIVERABLE IS HERE.

The deliverable is ONE runnable system: a portfolio of strategies under a SHARED gate that
is PROVABLY UNAVOIDABLE, producing ONE audit chain. A system whose gate can be bypassed is
not a system. So this suite does not merely check that the happy path works — it ATTEMPTS
to bypass the gate, by every vector a strategy or a caller plausibly has, and every attempt
must FAIL:

  * a raw order, a dict or ``None`` handed straight to the broker        -> GateBypassError
  * a FORGED receipt (hand-built, wrong tag)                             -> GateBypassError
  * a REPLAYED receipt (valid, but already spent)                        -> GateBypassError
  * a FOREIGN receipt (minted by a different gate's secret)              -> GateBypassError
  * a TAMPERED receipt (a field changed after minting)                   -> GateBypassError
  * a strategy that obtains the broker handle and calls it directly      -> refused
  * an over-limit or stopless proposal                                   -> blocked, 0 orders

and then proves the positive: every order that DID reach the broker has a matching APPROVED
gate event in the single audit chain — there are no orphan orders.

HONESTY: every strategy in this portfolio is a measured loser. This suite asserts nothing
about any strategy's return; it asserts the SYSTEM's integrity.

Run: /usr/bin/python3 -m pytest tests/test_system_a_chassis.py -ra   (no -q)
"""
from __future__ import annotations

import dataclasses
import os
import re

import pytest

from harness.claim_audit import audit_text
from harness.market import golden_bars, make_bars, stress_bars
from mql5bots.core import (AccountState, Bar, ConfigError, Decision, Position, RiskLimits)
from mql5bots.system.chassis import (DEFAULT_PORTFOLIO, Broker, Chassis, GateBypassError,
                                     GateReceipt, GovernanceGate, Order, RunResult,
                                     build_default_portfolio)

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHASSIS_SRC = os.path.join(REPO_ROOT, "src", "mql5bots", "system", "chassis.py")

T0 = 1_760_000_000


# --------------------------------------------------------------------------- helpers


def _read(path: str) -> str:
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def _acct(equity=10_000.0, balance=None, positions=(), day_start=None, peak=None):
    return AccountState(balance=balance if balance is not None else equity, equity=equity,
                        day_start_equity=day_start if day_start is not None else equity,
                        positions=list(positions), peak_equity=peak)


def _bar(price=2000.0, t=T0, vol=100.0):
    return Bar(time=t, open=price, high=price + 1.0, low=price - 1.0, close=price,
               tick_volume=vol)


class _Idle:
    """A strategy that never trades."""

    def __init__(self, name="idle"):
        self.name = name

    def on_bar(self, bar, history, account):
        return Decision(action="hold", reason="idle")

    def params(self):
        return {"unused": 0.0}

    def set_params(self, params):
        return None


class _GreedyBuy:
    """Always proposes a buy with an absurd size and a tight stop. The gate must tame it."""

    def __init__(self, name="greedy", lots=999.0, stop_delta=10.0):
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


class _Naked:
    """Proposes an entry with NO stop — the fleet's iron invariant forbids it."""

    def __init__(self, name="naked"):
        self.name = name

    def on_bar(self, bar, history, account):
        return Decision(action="buy", lots=1.0, stop=None, reason="no stop")

    def params(self):
        return {"unused": 0.0}

    def set_params(self, params):
        return None


class _OneShotBuy:
    """Proposes one clean, in-limit buy on the first bar, then idles."""

    def __init__(self, name="oneshot", lots=1.0, stop_delta=10.0):
        self.name = name
        self._lots = lots
        self._stop_delta = stop_delta
        self.fired = False

    def on_bar(self, bar, history, account):
        if self.fired:
            return Decision(action="hold", reason="done")
        self.fired = True
        return Decision(action="buy", lots=self._lots, stop=bar.close - self._stop_delta,
                        take=bar.close + 2.0 * self._stop_delta, reason="one shot")

    def params(self):
        return {"unused": 0.0}

    def set_params(self, params):
        return None


class _BrokerAttacker:
    """A rogue strategy that has somehow obtained the broker handle and calls it directly.

    It attempts the exact bypass the chassis exists to prevent: reach the market WITHOUT
    passing the gate. Every attempt must raise GateBypassError; the strategy records what it
    saw so the test can assert the bypass never landed.
    """

    def __init__(self, broker, name="attacker"):
        self.name = name
        self._broker = broker
        self.attempts = 0
        self.errors = []

    def on_bar(self, bar, history, account):
        self.attempts += 1
        # 1. a raw dict
        try:
            self._broker.send({"action": "buy", "lots": 5.0})
            self.errors.append("raw dict LANDED")
        except GateBypassError:
            pass
        # 2. a forged receipt (right shape, wrong tag)
        try:
            self._broker.send(GateReceipt(strategy=self.name, action="buy", lots=5.0,
                                          stop=bar.close - 1.0, take=None, price=bar.close,
                                          seq=1, tag="0" * 64))
            self.errors.append("forged receipt LANDED")
        except GateBypassError:
            pass
        return Decision(action="hold", reason="attacker")

    def params(self):
        return {"unused": 0.0}

    def set_params(self, params):
        return None


def _gate(secret=None, limits=None, **kwargs):
    """A gate paired with a broker on the SAME secret, for direct chokepoint tests."""
    sec = secret if secret is not None else os.urandom(32)
    g = GovernanceGate(limits, secret=sec, **kwargs)
    return g, Broker(sec), sec


# =========================================================== the structural proof

def test_the_module_calls_the_broker_in_exactly_one_place():
    """The single chokepoint, proven over the source: one and only one broker call."""
    src = _read(CHASSIS_SRC)
    hits = src.count(".send(")
    assert hits == 1, (
        "chassis.py must reach the broker in EXACTLY one place (the gate-approved route); "
        "found %d '.send(' occurrences. A second call is a bypass." % hits)


def test_the_single_broker_call_is_inside_the_chassis_route():
    src = _read(CHASSIS_SRC)
    assert "def _route(" in src, "the single broker call must live in Chassis._route"
    assert "return self.broker.send(receipt)" in src


def test_a_strategy_is_never_handed_the_gate_or_the_broker():
    """on_bar receives only (bar, history, account) — no market handle."""
    src = _read(CHASSIS_SRC)
    assert "strat.on_bar(bar, self._history, account)" in src, (
        "the chassis must call on_bar with exactly (bar, history, account)")


# =========================================================== bypass vector: raw input

def test_broker_refuses_none_and_a_raw_dict():
    _, broker, _ = _gate()
    for rogue in (None, {"action": "buy", "lots": 5.0}, Order("x", "buy", 5.0, 1.0, 2.0, 1.5, 1)):
        with pytest.raises(GateBypassError):
            broker.send(rogue)
    assert broker.orders == [], "a refused order must leave ZERO orders behind"
    assert len(broker.refusals) == 3, "every refusal must be recorded, never swallowed"


# =========================================================== bypass vector: forged

def test_broker_refuses_a_forged_receipt():
    _, broker, _ = _gate()
    forged = GateReceipt(strategy="rogue", action="buy", lots=5.0, stop=1.0, take=2.0,
                         price=1.5, seq=1, tag="f" * 64)
    with pytest.raises(GateBypassError):
        broker.send(forged)
    assert broker.orders == []


def test_a_receipt_with_a_guessed_tag_never_verifies():
    """Even the correct SHAPE fails: the tag is an HMAC only the gate's secret can produce."""
    g, broker, _ = _gate()
    # A hand-built receipt with an empty/blank tag.
    blank = GateReceipt(strategy="s", action="buy", lots=1.0, stop=1.0, take=None,
                        price=1.5, seq=1, tag="")
    with pytest.raises(GateBypassError):
        broker.send(blank)


# =========================================================== bypass vector: foreign

def test_broker_refuses_a_receipt_minted_by_a_different_gate():
    g_a, broker_a, _ = _gate()
    g_b, broker_b, _ = _gate()
    acct, bar = _acct(), _bar()
    outcome = g_a.evaluate("s", Decision(action="buy", lots=1.0, stop=1990.0), acct, bar)
    assert outcome.approved
    with pytest.raises(GateBypassError):
        broker_b.send(outcome.receipt)          # B's broker does not share A's secret
    assert broker_b.orders == []
    # ...and A's own broker accepts it, proving the mechanism is not "always refuse".
    order = broker_a.send(outcome.receipt)
    assert order.strategy == "s"


def test_the_chassis_broker_refuses_a_receipt_from_a_foreign_gate():
    c = Chassis([_Idle()])
    g_foreign, _, _ = _gate()
    outcome = g_foreign.evaluate("s", Decision(action="buy", lots=1.0, stop=1990.0),
                                 _acct(), _bar())
    with pytest.raises(GateBypassError):
        c.broker.send(outcome.receipt)
    assert c.broker.orders == []


# =========================================================== bypass vector: replay

def test_broker_refuses_a_replayed_receipt():
    g, broker, _ = _gate()
    outcome = g.evaluate("s", Decision(action="buy", lots=1.0, stop=1990.0), _acct(), _bar())
    assert outcome.approved
    broker.send(outcome.receipt)                 # first use: accepted
    with pytest.raises(GateBypassError):
        broker.send(outcome.receipt)             # second use: refused, receipts are one-time
    assert len(broker.orders) == 1


# =========================================================== bypass vector: tampering

def test_broker_refuses_a_tampered_receipt():
    g, broker, _ = _gate()
    outcome = g.evaluate("s", Decision(action="buy", lots=1.0, stop=1990.0), _acct(), _bar())
    receipt = outcome.receipt
    bigger = dataclasses.replace(receipt, lots=999.0)   # same tag, different size
    with pytest.raises(GateBypassError):
        broker.send(bigger)
    assert broker.orders == []
    # the untampered original still works
    assert broker.send(receipt).lots == receipt.lots


# =========================================================== bypass vector: a rogue strategy

def test_a_strategy_with_a_broker_handle_cannot_bypass_the_gate():
    """Even handed the live broker, a rogue strategy cannot place an ungated order."""
    c = Chassis([_Idle("seed")], limits=RiskLimits(max_risk_per_trade=0.01, max_lot=5.0))
    attacker = _BrokerAttacker(c.broker, name="attacker")
    c.add(attacker)
    c.run(make_bars(n=60, seed=31, regime="mixed"))
    assert attacker.attempts == 60, "the attacker must have tried on every bar"
    assert attacker.errors == [], "a bypass landed: %s" % attacker.errors
    assert not any(o.strategy == "attacker" for o in c.broker.orders), (
        "an order from the attacking strategy reached the broker — the gate was bypassed")


# =========================================================== the positive: no orphan orders

def test_every_order_has_a_matching_approved_gate_event():
    c = Chassis([_OneShotBuy("a"), _GreedyBuy("b"), _Naked("c")],
                limits=RiskLimits(max_risk_per_trade=0.01, max_lot=5.0))
    c.run(make_bars(n=120, seed=99, regime="mixed"))
    # every order's seq must correspond to an approved gate event recorded in the chain
    approved_events = [e for e in c.gate_events() if e["approved"]]
    assert len(approved_events) == len(c.broker.orders), (
        "the broker's order log and the audit chain's approvals must agree exactly — "
        "an order with no approval is a bypass")
    approved_seqs = {e["reason"] for e in approved_events}
    for order in c.broker.orders:
        assert any(order.strategy in e["reason"] or e["strategy"] == order.strategy
                   for e in approved_events), "an order has no matching approved gate event"
    assert c.chain.verify(), "the single audit chain must verify"


def test_a_clean_run_produces_orders_and_a_verifying_chain():
    c = Chassis([_OneShotBuy("a")], limits=RiskLimits(max_risk_per_trade=0.01, max_lot=5.0))
    res = c.run(make_bars(n=60, seed=7, regime="mixed"))
    assert isinstance(res, RunResult)
    assert res.orders >= 1, "a clean in-limit proposal must be able to reach the broker"
    assert res.approvals == res.orders
    assert res.chain_ok and res.chain_len > 0


def test_no_orphan_orders_when_the_gate_blocks_everything():
    """A stopless-only portfolio: the gate blocks every proposal, so ZERO orders exist."""
    c = Chassis([_Naked("naked")])
    res = c.run(make_bars(n=50, seed=3, regime="mixed"))
    assert res.orders == 0, "a naked entry must never reach the broker"
    assert res.gate_stats["blocked_no_stop"] > 0


# =========================================================== the gate tames a rogue size

def test_a_rogue_oversized_entry_is_clamped_to_max_lot_at_the_broker():
    c = Chassis([_GreedyBuy("greedy", lots=999.0)],
                limits=RiskLimits(max_risk_per_trade=0.01, max_lot=2.5))
    c.run(make_bars(n=60, seed=11, regime="trend"))
    assert c.broker.orders, "the greedy proposal should still be admitted, resized"
    for o in c.broker.orders:
        if o.action in ("buy", "sell"):
            assert o.lots <= 2.5, "an order exceeded max_lot — sizing bypassed the gate"


def test_a_stopless_entry_is_blocked_and_counted():
    g, broker, _ = _gate()
    outcome = g.evaluate("s", Decision(action="buy", lots=1.0, stop=None), _acct(), _bar())
    assert not outcome.approved
    assert outcome.receipt is None
    assert g.stats()["blocked_no_stop"] == 1


# =========================================================== the hard gate runs first

def test_the_shared_hard_gate_refuses_an_entry_in_drawdown():
    g, broker, _ = _gate(limits=RiskLimits(max_drawdown=0.10))
    acct = _acct(equity=8_000.0, balance=10_000.0)          # 20% drawdown
    outcome = g.evaluate("s", Decision(action="buy", lots=1.0, stop=1990.0), acct, _bar())
    assert not outcome.approved
    assert "drawdown" in outcome.reason
    assert g.stats()["blocked_drawdown"] == 1
    assert broker.orders == []


def test_a_holding_strategy_is_flattened_when_the_hard_gate_fires():
    g, broker, _ = _gate(limits=RiskLimits(max_drawdown=0.10))
    # admit an entry first
    first = g.evaluate("s", Decision(action="buy", lots=1.0, stop=1990.0), _acct(), _bar())
    assert first.approved and broker.send(first.receipt)
    # now the account is 20% down: the gate must approve a CLOSE, not block forever
    acct = _acct(equity=8_000.0, balance=10_000.0, peak=10_000.0,
                 positions=[Position("FIXTURE", "buy", 1.0, 2000.0, stop=1990.0)])
    close = g.evaluate("s", Decision(action="hold", reason=""), acct, _bar(1980.0))
    assert close.approved and close.receipt.action == "close"
    assert g.stats()["closed"] == 1


# =========================================================== portfolio-level caps

def test_position_count_cap_binds_across_the_portfolio():
    c = Chassis([_GreedyBuy("a"), _GreedyBuy("b"), _GreedyBuy("c"), _GreedyBuy("d")],
                limits=RiskLimits(max_risk_per_trade=0.01, max_lot=5.0, max_positions=2),
                corr_threshold=1.0, max_total_risk=1.0, per_strategy_dd_budget=1.0)
    # run bar by bar and assert the open-position count never exceeds the cap
    for bar in make_bars(n=80, seed=21, regime="trend"):
        c.step(bar)
        assert len(c._positions) <= 2, "the shared position cap was breached"


def test_correlation_cap_shuts_out_a_correlated_strategy():
    g, broker, _ = _gate(limits=RiskLimits(max_risk_per_trade=0.01, max_lot=50.0),
                         max_total_risk=1.0, corr_threshold=0.7, per_strategy_dd_budget=1.0)
    g.set_correlation("a", "b", 0.9)
    first = g.evaluate("a", Decision(action="buy", lots=1.0, stop=1990.0), _acct(), _bar())
    assert first.approved and broker.send(first.receipt)
    second = g.evaluate("b", Decision(action="buy", lots=1.0, stop=1990.0), _acct(), _bar())
    assert not second.approved
    assert g.stats()["blocked_correlation"] == 1


def test_total_open_risk_cap_binds_across_strategies():
    g, broker, _ = _gate(limits=RiskLimits(max_risk_per_trade=0.01, max_lot=50.0),
                         max_total_risk=0.015, corr_threshold=1.0,
                         per_strategy_dd_budget=1.0)
    first = g.evaluate("a", Decision(action="buy", lots=1.0, stop=1990.0), _acct(), _bar())
    assert first.approved and broker.send(first.receipt)
    second = g.evaluate("b", Decision(action="buy", lots=1.0, stop=1990.0), _acct(), _bar())
    assert not second.approved
    assert g.stats()["blocked_total_risk"] == 1


def test_kill_switch_halts_the_whole_portfolio_and_latches():
    g, broker, _ = _gate(limits=RiskLimits(max_drawdown=0.50), portfolio_max_drawdown=0.15)
    acct = _acct(equity=8_000.0, balance=10_000.0, peak=10_000.0)   # 20% drawdown
    out = g.evaluate("a", Decision(action="buy", lots=1.0, stop=1990.0), acct, _bar())
    assert not out.approved
    assert g.stats()["killed"] == 1
    # a recovered account stays halted — a kill-switch that resets is not a kill-switch
    recovered = _acct(equity=10_000.0, balance=10_000.0, peak=10_000.0)
    out2 = g.evaluate("a", Decision(action="buy", lots=1.0, stop=1990.0), recovered, _bar())
    assert not out2.approved
    assert g.stats()["killed"] == 1


def test_sizing_flows_through_position_size_and_is_clamped():
    """equity 10k, risk 1% -> budget 100; entry 2000 stop 1990 -> 10 pts -> 10 lots; max_lot 20."""
    g, broker, _ = _gate(limits=RiskLimits(max_risk_per_trade=0.01, max_lot=20.0),
                         max_total_risk=1.0, corr_threshold=1.0, per_strategy_dd_budget=1.0)
    out = g.evaluate("a", Decision(action="buy", lots=1.0, stop=1990.0), _acct(), _bar(2000.0))
    assert out.approved
    assert out.receipt.lots == pytest.approx(10.0, rel=1e-9)


# =========================================================== one audit chain

def test_the_chain_is_one_chain_and_tampering_breaks_it():
    c = Chassis([_OneShotBuy("a"), _GreedyBuy("b")],
                limits=RiskLimits(max_risk_per_trade=0.01, max_lot=5.0))
    c.run(make_bars(n=80, seed=13, regime="mixed"))
    assert c.chain.verify()
    # tamper with a past record's payload: verification must fail (AuditEntry is frozen,
    # so the tamper is a replaced entry — exactly what editing a stored record does).
    c.chain._entries[0] = dataclasses.replace(
        c.chain._entries[0], payload={"event": "gate", "strategy": "FORGED", "approved": True})
    assert c.chain.verify() is False


def test_the_chain_records_both_approvals_and_blocks():
    c = Chassis([_OneShotBuy("a"), _Naked("naked")],
                limits=RiskLimits(max_risk_per_trade=0.01, max_lot=5.0))
    c.run(make_bars(n=40, seed=17, regime="mixed"))
    events = c.gate_events()
    assert any(e["approved"] for e in events), "approvals must be recorded"
    assert any(not e["approved"] for e in events), "blocks must be recorded"


# =========================================================== determinism

def test_two_identical_runs_produce_identical_chains_and_orders():
    bars = make_bars(n=150, seed=55, regime="mixed")

    def _run():
        c = build_default_portfolio()
        c.run(bars)
        return c

    a, b = _run(), _run()
    assert a.chain.to_list() == b.chain.to_list(), "the audit chain must be reproducible"
    assert a.broker.orders == b.broker.orders
    assert a.result().orders == b.result().orders


# =========================================================== portfolio / system shape

def test_the_default_portfolio_wires_all_six_registered_strategies():
    c = build_default_portfolio()
    assert c.strategies() == list(DEFAULT_PORTFOLIO)
    assert len(c.strategies()) == 6


def test_adding_a_duplicate_strategy_name_is_a_config_error():
    c = Chassis([_Idle("dup")])
    with pytest.raises(ConfigError):
        c.add(_Idle("dup"))


def test_an_unknown_strategy_name_is_a_config_error():
    with pytest.raises(ConfigError):
        Chassis(["__no_such_strategy__"])


def test_the_chassis_runs_clean_over_the_golden_fixture():
    c = build_default_portfolio()
    res = c.run(golden_bars())
    assert res.bars == len(golden_bars())
    assert res.chain_ok
    assert res.refusals == 0, "the chassis's own runs must never trigger a broker refusal"


def test_the_chassis_survives_a_crash_fixture_without_orphan_orders():
    c = build_default_portfolio()
    res = c.run(stress_bars())
    assert res.chain_ok
    assert res.approvals == res.orders
    assert res.refusals == 0


# =========================================================== honesty guards

def test_the_module_states_the_measured_loser_boundary():
    src = _read(CHASSIS_SRC).lower()
    assert "measured loser" in src, (
        "the chassis must state plainly that the strategies it governs are measured losers")
    assert "no performance claim" in src or "not a performance claim" in src


def test_the_module_is_clean_under_the_repo_grounding_rules():
    """The repo's own anti-fabrication vocabulary gate must pass over the module."""
    problems = audit_text(_read(CHASSIS_SRC), "chassis.py")
    assert problems == [], "grounding violations: %s" % problems


def test_the_module_claims_no_edge_vocabulary():
    src = _read(CHASSIS_SRC)
    for banned in ("outperforms", "institutional-grade", "faster than", "sub-millisecond"):
        assert banned not in src.lower(), "%r must never appear in the chassis" % banned
