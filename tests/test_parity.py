"""
TDD contract for the cross-cutting .mq5 <-> Python parity harness.

Written before the implementation. With MetaEditor absent, parity is the ONLY mechanism that
keeps each .mq5 and its Python reference honest about the same invariants. The suite is
parametrized over discovered EAs — a hardcoded list would silently stop covering new files.

NOTE: every fixture file is written inside a `with` block. The first version used
`open(...).write(...)` and pytest.ini's `filterwarnings = error` correctly failed the suite on
the resulting ResourceWarning — strict warnings caught sloppy test code, which is the point.
"""
from __future__ import annotations

import os
import tempfile

import pytest

from harness.parity import (RiskLimitMismatch, check_ea, discover_eas, reference_for)

MQL5_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mql5")

BARE_EA = """#property strict
void OnTick(){}
"""

BYPASS_EA = """#property strict
input double InpMaxRiskPerTrade = 0.01;
void OnTick(){ MqlTradeRequest r; MqlTradeResult s; OrderSend(r,s); }
"""

WIDE_RISK_EA = """#property strict
input double InpMaxRiskPerTrade = 0.50;   // far wider than the fleet allows
void OnTick(){}
"""


def _write(directory: str, name: str, content: str) -> str:
    path = os.path.join(directory, name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(content)
    return path


def test_discovery_finds_eas_and_excludes_the_template():
    eas = discover_eas(MQL5_DIR)
    names = [os.path.basename(p) for p in eas]
    assert all(not n.startswith("_") for n in names), "template must be excluded"
    assert isinstance(eas, list)


def test_discovery_is_not_a_hardcoded_list():
    """Adding a file to mql5/ must change the discovered set without editing this test."""
    with tempfile.TemporaryDirectory() as d:
        _write(d, "Some_EA.mq5", "void OnTick(){}")
        assert len(discover_eas(d)) == 1


def test_every_discovered_ea_passes_the_static_conformance_gate():
    problems = {}
    for path in discover_eas(MQL5_DIR):
        issues = check_ea(path)
        if issues:
            problems[os.path.basename(path)] = issues
    assert problems == {}, "parity gate failed: %s" % problems


def test_sendeentry_bypass_is_detected():
    """An EA that calls OrderSend outside the SendEntry wrapper must be caught."""
    with tempfile.TemporaryDirectory() as d:
        path = _write(d, "Bad_EA.mq5", BYPASS_EA)
        issues = check_ea(path)
        assert any("SendEntry" in i for i in issues)


def test_missing_invariant_marker_is_detected():
    with tempfile.TemporaryDirectory() as d:
        path = _write(d, "Bare_EA.mq5", BARE_EA)
        issues = check_ea(path)
        assert any("INVARIANT" in i for i in issues)


def test_reference_for_maps_ea_to_python_module():
    """The parity contract: every EA has a named Python reference, or is reported as unmapped."""
    mapping = reference_for("Apex_ONNXBridge.mq5")
    assert mapping in ("onnx_bridge", None)


def test_risk_limits_are_compared_between_ea_inputs_and_python_reference():
    """If the .mq5 declares a wider risk cap than the Python reference, that is a mismatch."""
    with tempfile.TemporaryDirectory() as d:
        path = _write(d, "Wide_EA.mq5", WIDE_RISK_EA)
        with pytest.raises(RiskLimitMismatch):
            check_ea(path, reference_limits={"max_risk_per_trade": 0.01})


def test_the_real_ea_declares_a_cap_the_reference_accepts():
    """The shipped EA's declared cap must pass the same comparison, not just fail it."""
    real = os.path.join(MQL5_DIR, "Apex_RiskGovernor.mq5")
    if not os.path.exists(real):
        pytest.skip("no shipped EA yet")
    assert check_ea(real, reference_limits={"max_risk_per_trade": 0.01}) == []
