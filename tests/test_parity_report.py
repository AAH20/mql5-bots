"""
TDD contract for harness/parity_report.py — the cross-side counterpart report.

IRON LAW: this file was written BEFORE harness/parity_report.py existed. The first run failed
at import with ModuleNotFoundError — that is the recorded RED step.

What is under test: for every non-template .mq5 under mql5/ and every registered Python
strategy, does a counterpart exist on the other side, and do the two declare the same
invariants? A .mq5 with no registered counterpart is an `orphan_mq5`; a registered strategy
with no .mq5 is an `orphan_py`. The fleet's documented exclusion convention applies: a file
whose name starts with `_` (the frozen `_TEMPLATE.mq5`) is never an EA, and discovery must not
reach into `__pycache__`.

NOTE: every fixture file is written inside a `with` block. pytest.ini sets
`filterwarnings = error`, so a leaked file handle fails the suite — strict warnings catch
sloppy test code, which is the point.
"""
from __future__ import annotations

import os
import tempfile
from typing import Dict, List

import pytest

from harness.parity import REQUIRED_INVARIANTS, discover_eas, reference_for
from harness.parity_report import build_report

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MQL5_DIR = os.path.join(REPO_ROOT, "mql5")

# An EA source carrying EVERY canonical invariant marker: a conformant fleet EA.
FULL_EA = "\n".join("// INVARIANT: %s - placeholder" % inv for inv in REQUIRED_INVARIANTS) + "\n"
# An EA that declares a single invariant: a narrower pair than the fleet contract.
PARTIAL_EA = "// INVARIANT: stop-always - only this one\n"


def _write(path: str, content: str) -> str:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(content)
    return path


class _GhostStrategy:
    """A registered-looking strategy with no .mq5 counterpart. `name` matches the dict key."""

    name = "ghost_strategy"


# --------------------------------------------------------------------------- shape


def test_report_has_the_three_required_keys():
    report = build_report(REPO_ROOT)
    assert set(report) >= {"matched", "orphan_mq5", "orphan_py"}


def test_report_lists_are_disjoint_and_typed():
    report = build_report(REPO_ROOT)
    assert isinstance(report["matched"], list)
    assert isinstance(report["orphan_mq5"], list)
    assert isinstance(report["orphan_py"], list)
    matched_eas = {m["ea"] for m in report["matched"]}
    matched_py = {m["strategy"] for m in report["matched"]}
    assert matched_eas.isdisjoint(report["orphan_mq5"])
    assert matched_py.isdisjoint(report["orphan_py"])


# --------------------------------------------------------------------------- exclusion


def test_the_frozen_template_is_excluded():
    report = build_report(REPO_ROOT)
    seen = [m["ea"] for m in report["matched"]] + list(report["orphan_mq5"])
    assert "_TEMPLATE.mq5" not in seen
    assert all(not os.path.basename(name).startswith("_") for name in seen)


def test_underscore_prefixed_file_is_excluded_even_when_it_would_map():
    """A `_`-prefixed .mq5 is not an EA, so it can neither match nor orphan."""
    with tempfile.TemporaryDirectory() as d:
        _write(os.path.join(d, "mql5", "_Risk_Governor.mq5"), FULL_EA)
        report = build_report(d, strategies={"risk_governor": _GhostStrategy})
        seen = [m["ea"] for m in report["matched"]] + list(report["orphan_mq5"])
        assert "_Risk_Governor.mq5" not in seen


def test_discovery_does_not_recurse_into_pycache():
    """A stray .mq5 under __pycache__ is build junk, never a discoverable EA."""
    with tempfile.TemporaryDirectory() as d:
        _write(os.path.join(d, "mql5", "__pycache__", "Ghost_EA.mq5"), FULL_EA)
        _write(os.path.join(d, "mql5", "Real_EA.mq5"), FULL_EA)
        report = build_report(d, strategies={})
        seen = [m["ea"] for m in report["matched"]] + list(report["orphan_mq5"])
        assert "Ghost_EA.mq5" not in seen
        assert "Real_EA.mq5" in seen


# --------------------------------------------------------------------------- orphans


def test_a_synthetic_orphan_mq5_is_detected():
    """A .mq5 with no registered counterpart must appear as orphan_mq5, not vanish."""
    with tempfile.TemporaryDirectory() as d:
        _write(os.path.join(d, "mql5", "Orphan_EA.mq5"), FULL_EA)
        report = build_report(d, strategies={"risk_governor": _GhostStrategy})
        assert "Orphan_EA.mq5" in report["orphan_mq5"]
        assert "Orphan_EA.mq5" not in [m["ea"] for m in report["matched"]]


def test_a_synthetic_orphan_py_is_detected():
    """A registered strategy with no .mq5 on disk must appear as orphan_py."""
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(os.path.join(d, "mql5"))
        report = build_report(d, strategies={"ghost_strategy": _GhostStrategy})
        assert "ghost_strategy" in report["orphan_py"]
        assert report["matched"] == []


# --------------------------------------------------------------------------- matched


def test_matched_pairs_are_listed():
    report = build_report(REPO_ROOT)
    pairs = {m["strategy"]: m["ea"] for m in report["matched"]}
    assert pairs.get("risk_governor") == "Apex_RiskGovernor.mq5"
    assert pairs.get("onnx_bridge") == "Apex_ONNXBridge.mq5"
    assert len(report["matched"]) >= 5


def test_a_synthetic_matched_pair_is_reported():
    """The mapping (REFERENCE_MAP) is what binds an EA to its Python counterpart."""
    with tempfile.TemporaryDirectory() as d:
        _write(os.path.join(d, "mql5", "Apex_RiskGovernor.mq5"), FULL_EA)
        report = build_report(d, strategies={"risk_governor": _GhostStrategy})
        assert len(report["matched"]) == 1
        entry = report["matched"][0]
        assert entry["ea"] == "Apex_RiskGovernor.mq5"
        assert entry["strategy"] == "risk_governor"


# --------------------------------------------------------------------------- invariants


def test_a_pair_that_declares_the_same_invariants_is_reported_as_matching():
    with tempfile.TemporaryDirectory() as d:
        _write(os.path.join(d, "mql5", "Apex_RiskGovernor.mq5"), FULL_EA)
        report = build_report(d, strategies={"risk_governor": _GhostStrategy})
        entry = report["matched"][0]
        assert entry["invariants_match"] is True
        assert set(entry["mq5_invariants"]) == set(REQUIRED_INVARIANTS)


def test_a_pair_that_declares_a_narrower_invariant_set_is_reported_as_mismatched():
    with tempfile.TemporaryDirectory() as d:
        _write(os.path.join(d, "mql5", "Apex_RiskGovernor.mq5"), PARTIAL_EA)
        report = build_report(d, strategies={"risk_governor": _GhostStrategy})
        entry = report["matched"][0]
        assert entry["invariants_match"] is False
        assert entry["mq5_invariants"] == ["stop-always"]


def test_a_strategy_may_declare_its_own_invariant_set():
    """A strategy carrying an explicit `invariants` attribute is compared against that set."""

    class _NarrowStrategy:
        name = "risk_governor"
        invariants = ("stop-always",)

    with tempfile.TemporaryDirectory() as d:
        _write(os.path.join(d, "mql5", "Apex_RiskGovernor.mq5"), PARTIAL_EA)
        report = build_report(d, strategies={"risk_governor": _NarrowStrategy})
        assert report["matched"][0]["invariants_match"] is True


def test_known_real_pairs_declare_the_same_invariants():
    """Every shipped EA carries the canonical markers, and each reference is bound to them."""
    report = build_report(REPO_ROOT)
    by_strategy = {m["strategy"]: m for m in report["matched"]}
    for name in ("risk_governor", "onnx_bridge", "news_guard", "quote_ladder"):
        assert name in by_strategy, "expected a matched pair for %r" % name
        assert by_strategy[name]["invariants_match"] is True, by_strategy[name]


# --------------------------------------------------------------------------- non-vacuity


def test_at_least_five_eas_are_discovered():
    """Guard against a report that 'passes' because it found nothing at all."""
    report = build_report(REPO_ROOT)
    total = len(report["matched"]) + len(report["orphan_mq5"])
    assert total >= 5
    # The report must account for every EA the shared discovery finds.
    assert total == len(discover_eas(MQL5_DIR))
