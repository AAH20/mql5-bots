"""
TDD contract for parity's risk-limit comparison.

Found by wave agents 06 and 07: `check_ea()` compared ONLY `max_risk_per_trade`. Its own
docstring claims it answers "do its declared risk inputs agree with the Python reference's
RiskLimits?" — but a declared `InpMaxDrawdown = 0.99` (5x the fleet cap) and `InpMaxLot = 500.0`
(500x) both passed the gate.

The parity module exists so that a .mq5 cannot declare a WIDER risk envelope than the tested
Python reference. Comparing one field out of five leaves the other four unguarded — and those
four are the ones that actually bound loss.

These tests fail before the fix.
"""
from __future__ import annotations

import os
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from harness.parity import RiskLimitMismatch, check_ea  # noqa: E402

INVARIANTS = (
    "risk-limits-inputs", "no-martingale", "risk-gate", "stop-always",
    "no-fabricated-metrics", "deinit-cleanup", "provenance",
)

HEADER = (
    "#property strict\n"
    + "".join("// INVARIANT: %s\n" % i for i in INVARIANTS)
    + "// BOOK-REF: mql5 p1\n"
    + "input double InpMaxRiskPerTrade = 0.01;\n"
)

FOOTER = "int OnInit(){return 0;}\nvoid OnTick(){}\nvoid OnDeinit(const int r){}\n"

# The fleet envelope a reference would actually declare.
# NOTE: max_daily_loss MUST be present here. The first version of this test omitted it, so the
# fixed comparison correctly skipped the key and the test failed for the wrong reason — a test
# bug, not a code bug. Only keys present in the reference are compared, by design.
REF = {"max_risk_per_trade": 0.01, "max_drawdown": 0.20,
       "max_lot": 1.00, "max_daily_loss": 0.05}


def _ea(tmp_path, name, extra_inputs):
    p = tmp_path / name
    p.write_text(HEADER + extra_inputs + FOOTER)
    return str(p)


def test_a_wide_drawdown_cap_is_rejected(tmp_path):
    """0.99 drawdown vs a 0.20 reference: a 5x wider envelope must not pass silently."""
    ea = _ea(tmp_path, "WideDD.mq5", "input double InpMaxDrawdown = 0.99;\n")
    with pytest.raises(RiskLimitMismatch):
        check_ea(ea, reference_limits=REF)


def test_a_wide_lot_cap_is_rejected(tmp_path):
    """500 lots vs a 1.0 reference cap."""
    ea = _ea(tmp_path, "WideLot.mq5", "input double InpMaxLot = 500.0;\n")
    with pytest.raises(RiskLimitMismatch):
        check_ea(ea, reference_limits=REF)


def test_a_wide_daily_loss_cap_is_rejected(tmp_path):
    ea = _ea(tmp_path, "WideDaily.mq5", "input double InpMaxDailyLoss = 0.90;\n")
    with pytest.raises(RiskLimitMismatch):
        check_ea(ea, reference_limits=REF)


def test_a_conformant_ea_passes_its_own_declared_envelope(tmp_path):
    """Mirror case: equal-to-reference must PASS, so the fix is a <= comparison, not a
    blanket rejection of any EA that declares these inputs."""
    ea = _ea(tmp_path, "Ok.mq5",
             "input double InpMaxDrawdown = 0.20;\n"
             "input double InpMaxLot = 1.00;\n"
             "input double InpMaxDailyLoss = 0.05;\n")
    assert check_ea(ea, reference_limits={**REF, "max_daily_loss": 0.05}) == []


def test_uncompared_fields_stay_uncompared_when_absent_from_the_reference(tmp_path):
    """Backward compatibility: callers passing only max_risk_per_trade (the old API) must
    not suddenly start failing on the other inputs."""
    ea = _ea(tmp_path, "OnlyRisk.mq5", "input double InpMaxDrawdown = 0.99;\n")
    assert check_ea(ea, reference_limits={"max_risk_per_trade": 0.01}) == []


def test_the_shipped_eas_pass_with_the_real_fleet_envelope():
    """The fix must not turn the real fleet red — a gate that always fails is as useless as
    one that never does. Real .mq5 files, real declared values."""
    from harness.parity import discover_eas
    real = discover_eas(os.path.join(REPO, "mql5"))
    assert len(real) >= 6, "expected the shipped fleet, found %d" % len(real)
    for ea in real:
        # Risk_Governor/Audit_Trail declare the fleet envelope; the others declare the
        # risk cap only. Supply the envelope and require no exception either way.
        check_ea(ea, reference_limits={"max_risk_per_trade": 0.01,
                                       "max_drawdown": 0.20,
                                       "max_lot": 1.00,
                                       "max_daily_loss": 0.05})
