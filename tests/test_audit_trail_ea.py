"""
TDD contract for bot #4's EA surface: mql5/Audit_Trail.mq5 and the registered `audit_trail`
strategy.

Written BEFORE the implementation (iron law). Two deliverables, two groups of assertions:

  1. the .mq5 must satisfy the SAME parity contract as every other fleet EA — every
     REQUIRED_INVARIANTS marker, every REQUIRED_HANDLERS handler, a BOOK-REF provenance line,
     and no OrderSend outside SendEntry();
  2. the Python reference must register under the name the conformance suite expects, expose
     RiskLimits, round-trip its params, never emit a naked entry, and record every decision
     into a hash chain that verifies — and detects tampering at the exact broken index.

Run: pytest tests/test_audit_trail_ea.py -ra
"""
from __future__ import annotations

import os

import pytest

from harness.parity import check_ea, discover_eas
from harness.market import make_bars
from mql5bots import registry
from mql5bots.audit_trail import AuditTrail
from mql5bots.core import AccountState, Decision, RiskLimits

MQL5_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mql5")
EA_PATH = os.path.join(MQL5_DIR, "Apex_AuditTrail.mq5")


def _strategy_cls():
    return registry.get("audit_trail")


def _account():
    return AccountState(balance=10_000.0, equity=10_000.0, day_start_equity=10_000.0)


# --------------------------------------------------------------------- (1) the .mq5 source


def test_ea_source_exists():
    assert os.path.exists(EA_PATH), "bot #4's EA source is missing: %s" % EA_PATH


def test_ea_is_discovered_by_the_parity_harness():
    """Discovery is never a hardcoded list — a new file must appear in it."""
    assert EA_PATH in discover_eas(MQL5_DIR)


def test_ea_passes_the_parity_gate():
    """Every INVARIANT marker, every handler, BOOK-REF, and SendEntry routing."""
    assert check_ea(EA_PATH) == []


def test_ea_declares_a_cap_the_reference_accepts():
    """The shipped EA's declared risk cap must survive the parity comparison."""
    assert check_ea(EA_PATH, reference_limits={"max_risk_per_trade": 0.01}) == []


# ------------------------------------------------------------- (2) the Python reference


def test_strategy_registers_under_the_expected_name():
    assert "audit_trail" in registry.all_strategies()


def test_strategy_exposes_valid_risk_limits():
    cls = _strategy_cls()
    assert cls.name == "audit_trail"
    assert isinstance(cls.limits, RiskLimits)
    cls.limits.validate()


def test_params_roundtrip():
    s = _strategy_cls()()
    original = dict(s.params())
    assert original, "params() must expose a non-empty search space"
    s.set_params(original)
    assert s.params() == original
    with pytest.raises(Exception):
        s.set_params({"__no_such_param__": 1.0})


def test_never_returns_a_naked_entry():
    s = _strategy_cls()()
    acct = _account()
    hist = []
    for b in make_bars(n=120, seed=99, regime="mixed"):
        d = s.on_bar(b, hist, acct)
        assert isinstance(d, Decision)
        if d.action in ("buy", "sell"):
            assert d.stop is not None, "naked entry on %r" % (b,)
            assert d.lots > 0
        d.validate()
        hist.append(b)


def test_every_decision_is_recorded_into_a_verifying_chain():
    """The whole point of bot #4: the chain it keeps must verify over its own decisions."""
    s = _strategy_cls()()
    acct = _account()
    hist = []
    seen = 0
    for b in make_bars(n=120, seed=7, regime="mixed"):
        s.on_bar(b, hist, acct)
        hist.append(b)
        seen += 1
    trail = s.trail
    assert isinstance(trail, AuditTrail)
    assert len(trail.records) == seen, "one record per decision expected"
    ok, broken = trail.verify()
    assert ok is True and broken == -1


def test_tampering_with_a_past_record_breaks_verification_at_that_index():
    s = _strategy_cls()()
    acct = _account()
    hist = []
    for b in make_bars(n=30, seed=3, regime="mixed"):
        s.on_bar(b, hist, acct)
        hist.append(b)
    trail = s.trail
    assert len(trail.records) >= 3
    # Edit the body of an early record without recomputing its digest.
    trail.records[1]["body"]["action"] = "forged"
    ok, broken = trail.verify()
    assert ok is False
    assert broken == 1, "verification must point at the edited record, got %r" % (broken,)


def test_truncation_is_detected_after_seal():
    s = _strategy_cls()()
    acct = _account()
    hist = []
    for b in make_bars(n=40, seed=11, regime="mixed"):
        s.on_bar(b, hist, acct)
        hist.append(b)
    trail = s.trail
    trail.seal()
    del trail.records[-1]
    ok, broken = trail.verify()
    assert ok is False


def test_the_trail_is_deterministic_across_fresh_instances():
    def run():
        s = _strategy_cls()()
        acct = _account()
        hist = []
        for b in make_bars(n=60, seed=5, regime="mixed"):
            s.on_bar(b, hist, acct)
            hist.append(b)
        return s.trail.to_json()

    assert run() == run()


# ---------------------------------------------------------------- compile gate (opt-in)

COMPILE_SCRIPT = os.path.expanduser("~/knowledge/mt5-install/compile_mql5.sh")


@pytest.mark.skipif(os.environ.get("MQL5_COMPILE_TESTS") != "1",
                    reason="set MQL5_COMPILE_TESTS=1 to run the Wine/MetaEditor compile")
def test_ea_compiles_with_metaeditor():
    """Opt-in: compiling needs the Wine prefix, which is slow and host-memory-bound.

    Not run in the default suite. As of this wave the prefix is wedged (a hung
    rundll32 InstallHinfSection blocks every Wine call), so this gate is deferred to the
    serialized fleet compile rather than claimed green.
    """
    import subprocess

    assert os.path.exists(COMPILE_SCRIPT), "compile helper missing: %s" % COMPILE_SCRIPT
    proc = subprocess.run([COMPILE_SCRIPT, EA_PATH], capture_output=True, text=True)
    combined = (proc.stdout or "") + (proc.stderr or "")
    assert proc.returncode == 0, "compile failed (exit %d):\n%s" % (proc.returncode, combined)
    assert ".ex5" in combined, "no .ex5 reported:\n%s" % combined
