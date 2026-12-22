"""Tests for the WAVE_EVOLVE failure ledger.

WRITTEN FIRST (TDD iron law). ``mql5bots.loop.failure_ledger`` is created as a STUB so that these
fail with ASSERTIONS about the missing behaviour -- never a bare import error, which would hide
whether the assertions have teeth.

WHY THIS MODULE EXISTS
----------------------
L2 RETIRES a failed candidate. That is only half the job. A retirement nobody learns from means the
same failure can be re-purchased next week under a new name -- the p-hacking failure mode arriving
by the back door. A failure must be an ASSET: kept, categorised, and available to prevent its own
repeat.

WHAT IS PINNED HERE, and why each pin exists
--------------------------------------------
1. **A failure is NEVER deleted.** The ledger has no prune/remove/delete method and a re-record
   appends. The eliminated space grows monotonically; forgetting is how a loop pays twice.
2. **The cause class comes from the gate's OWN failing checks, not from imagination.** Every class
   names the record field that produced it, and every class in the vocabulary is grounded in a
   record that actually exists. A class with no failing check behind it does not exist.
3. **The seed is the REAL failures**, read from ``out/wave_alpha/A1.json``, ``out/wave_alpha/A2.json``
   and ``out/wave_loop/results/``. A ledger that starts empty and claims coverage is worse than none.
4. **``None`` is NOT MEASURED, never 0.** Apex_QuoteLadder opened 0 trades: an EMPTY BOOK is not a
   P&L of zero, and its missing year is MISSING, never a loss.
5. **The query is by cause class AND parameter region**, because M2 builds the repeat detector on it.
   The region is DECLARED IN ADVANCE (a fixed width), never fitted after seeing the result.

THE RECORDS BEHIND EVERY NUMBER (not invented here)
---------------------------------------------------
* ``out/wave_alpha/A1.json`` -- the yield-curve macro regime; passes 3 of 4, fails the information
  ratio at -0.354.
* ``out/wave_alpha/A2.json`` -- the six FX bots re-tested at the measured 22.185 bps cost.
* ``out/wave_loop/results/<id>.json`` -- the runner's per-candidate gate result.

Run: pytest tests/test_failure_ledger.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import hashlib
import json
import os

import pytest

from mql5bots.loop.registry import REPO_ROOT

from mql5bots.loop.failure_ledger import (
    CAUSE_CLASSES,
    CAUSE_CLASS_DERIVATION,
    REGION_WIDTH,
    Citation,
    FailureLedger,
    FailureRecord,
    build_failure_record,
    derive_cause_classes,
    parameter_region,
    seed_failure_ledger,
)

A1_JSON = os.path.join(REPO_ROOT, "out", "wave_alpha", "A1.json")
A2_JSON = os.path.join(REPO_ROOT, "out", "wave_alpha", "A2.json")
RESULTS_DIR = os.path.join(REPO_ROOT, "out", "wave_loop", "results")

#: The seven failures the programme has ACTUALLY produced: A1's yield-curve regime and A2's six FX
#: bots. Pinned as ids so a seed that drops one is a deliberate, reviewable change.
SEEDED_IDS = frozenset({
    "yield_curve_regime",
    "Apex_ExecutionAC",
    "Apex_FadeExtreme",
    "Apex_GoldTrend",
    "Apex_QuoteLadder",
    "Apex_SessionBreak",
    "Apex_VolExpansion",
})

#: The six declared cause classes, in the declared order. Each is grounded in a record field.
EXPECTED_CAUSE_CLASSES = (
    "information ratio insufficient",
    "cost exceeds edge",
    "turnover excessive",
    "not measured",
    "sample insufficient",
    "no trade",
)

EURUSD_H1 = "instrument=EURUSD;period=H1"
GBPJPY_H1 = "instrument=GBPJPY;period=H1"
XAUUSD_H4 = "instrument=XAUUSD;period=H4"
YIELD_REGION = "direction=dial;threshold_sessions=20-29;scale=0.0"


# --------------------------------------------------------------------------- fixtures


@pytest.fixture(scope="module")
def ledger() -> FailureLedger:
    """The ledger seeded from the programme's own records -- the state under test."""
    return seed_failure_ledger()


@pytest.fixture(scope="module")
def by_id(ledger: FailureLedger):
    return {r.candidate_id: r for r in ledger.all()}


# --------------------------------------------------------------------------- the vocabulary


def test_cause_classes_are_the_declared_six_in_order():
    """The vocabulary is DECLARED and stable: M2 matches on these exact strings."""
    assert CAUSE_CLASSES == EXPECTED_CAUSE_CLASSES


def test_every_cause_class_names_the_record_field_it_came_from():
    """The cause class comes from the gate's failing checks. No class may lack its grounding."""
    for cause in CAUSE_CLASSES:
        assert cause in CAUSE_CLASS_DERIVATION, "%r has no declared grounding" % (cause,)
        grounding = CAUSE_CLASS_DERIVATION[cause]
        assert grounding and isinstance(grounding, str)
        # each grounding names a record and a field path, so it can be audited by hand
        assert ".json" in grounding, "%r does not name a record: %r" % (cause, grounding)
        assert "." in grounding.split(".json", 1)[1], \
            "%r does not name a field: %r" % (cause, grounding)


def test_the_region_width_is_declared_in_advance():
    """The neighbourhood is DECLARED, never fitted after seeing the result."""
    assert REGION_WIDTH == 10


# --------------------------------------------------------------------------- never deleted


def test_the_ledger_exposes_no_prune_or_delete_method():
    """A failure is NEVER deleted. No method may remove a record."""
    for banned in ("prune", "remove", "delete", "discard", "drop", "clear", "pop"):
        assert not hasattr(FailureLedger, banned), \
            "the ledger must not expose %r: a failure is never deleted" % (banned,)


def test_re_recording_appends_and_never_replaces(by_id):
    """Re-recording the same candidate keeps BOTH records: the ledger only grows."""
    led = FailureLedger()
    rec = by_id["yield_curve_regime"]
    led.record(rec)
    led.record(rec)
    assert len(led) == 2
    assert len(led.get("yield_curve_regime")) == 2


# --------------------------------------------------------------------------- the seed is real


def test_seed_covers_exactly_the_real_failures(ledger, by_id):
    """The ledger starts from the failures that HAPPENED, not from an empty claim of coverage."""
    assert len(ledger) == 7
    assert set(by_id) == SEEDED_IDS
    assert ledger.n_failures() == 7


def test_every_seeded_record_is_retired_and_failed_the_gate(ledger):
    for rec in ledger.all():
        assert rec.status == "retired"
        assert rec.gate_passed is False


def test_every_record_cites_the_record_it_came_from(ledger):
    """Each failure says WHERE it came from, with a hash a reader can re-check."""
    for rec in ledger.all():
        assert rec.citations, "%s carries no citation" % (rec.candidate_id,)
        for cite in rec.citations:
            assert cite.record.endswith(".json")
            assert len(cite.sha256_12) == 12
            path = os.path.join(REPO_ROOT, cite.record.replace("/", os.sep))
            assert os.path.exists(path), "%s cites a missing record %s" % (
                rec.candidate_id, cite.record)
            with open(path, "rb") as fh:
                digest = hashlib.sha256(fh.read()).hexdigest()[:12]
            assert cite.sha256_12 == digest, \
                "%s cites %s at %s, on disk %s" % (
                    rec.candidate_id, cite.record, cite.sha256_12, digest)


def test_every_record_carries_its_parameters_and_a_stated_diagnosis(ledger):
    """The brief requires: candidate id, cause class, parameters, diagnosis, and the record."""
    for rec in ledger.all():
        assert rec.candidate_id
        assert rec.cause_classes
        assert rec.parameters, "%s carries no parameters" % (rec.candidate_id,)
        assert rec.diagnosis and str(rec.diagnosis).strip(), \
            "%s carries no stated diagnosis" % (rec.candidate_id,)
        assert rec.record.endswith(".json")


# --------------------------------------------------------------------------- A1: the yield curve


def test_yield_curve_fails_on_the_information_ratio_and_nothing_else(by_id):
    """A1 passes 3 of 4 and fails ONLY the information ratio. Its cause class is that one check."""
    rec = by_id["yield_curve_regime"]
    assert rec.cause_classes == ("information ratio insufficient",)


def test_yield_curve_cause_is_grounded_in_the_failing_check(by_id):
    """The class points at the check that actually failed, in the runner's own result record."""
    rec = by_id["yield_curve_regime"]
    fields = {c.field for c in rec.citations}
    assert "gate_evidence.checks.positive_information_ratio" in fields
    ir_cites = [c for c in rec.citations
                if c.field == "gate_evidence.checks.positive_information_ratio"]
    assert all(c.record == "out/wave_loop/results/yield_curve_regime.json" for c in ir_cites)


def test_yield_curve_region_is_the_declared_threshold_neighbourhood(by_id):
    assert by_id["yield_curve_regime"].region == YIELD_REGION


# --------------------------------------------------------------------------- A2: cost and turnover


def test_executionac_carries_the_four_grounded_classes(by_id):
    rec = by_id["Apex_ExecutionAC"]
    assert rec.cause_classes == (
        "information ratio insufficient", "cost exceeds edge",
        "turnover excessive", "not measured")


def test_cost_exceeds_edge_is_grounded_in_the_measured_gross_edge(by_id):
    """A2 measures the gross edge per round trip; 1.8074 bps is below the 22.185 bps cost."""
    rec = by_id["Apex_ExecutionAC"]
    fields = {c.field for c in rec.citations}
    assert "per_bot.Apex_ExecutionAC.gross_edge_bps_per_roundtrip" in fields
    assert rec.cause_sub_kind == "gross edge positive but below the measured cost"


def test_turnover_excessive_is_grounded_in_the_required_turnover_reduction(by_id):
    """A2 states the turnover cut each bot would need; a stated cut is a turnover failure."""
    rec = by_id["Apex_ExecutionAC"]
    fields = {c.field for c in rec.citations}
    assert any(f.startswith("per_bot.Apex_ExecutionAC.required_turnover_reduction_pct")
               for f in fields)


def test_fadeextreme_is_cost_exceeds_edge_not_turnover_excessive(by_id):
    """FadeExtreme's gross edge is ALREADY negative: no viable turnover exists, so no turnover
    class. Its sub-kind is the record's own reading, not an invented one."""
    rec = by_id["Apex_FadeExtreme"]
    assert "cost exceeds edge" in rec.cause_classes
    assert "turnover excessive" not in rec.cause_classes
    assert rec.cause_sub_kind == "gross edge already negative before cost"


def test_the_five_measured_a2_bots_all_carry_cost_exceeds_edge(ledger):
    """The class is grounded in a measured gross edge below the measured cost: five bots have one."""
    carriers = {r.candidate_id for r in ledger.by_cause_class("cost exceeds edge")}
    assert carriers == {
        "Apex_ExecutionAC", "Apex_FadeExtreme", "Apex_GoldTrend",
        "Apex_SessionBreak", "Apex_VolExpansion"}


def test_the_three_positive_edge_bots_carry_turnover_excessive(ledger):
    """A stated turnover reduction exists only where the gross edge is positive."""
    carriers = {r.candidate_id for r in ledger.by_cause_class("turnover excessive")}
    assert carriers == {"Apex_ExecutionAC", "Apex_GoldTrend", "Apex_VolExpansion"}


# --------------------------------------------------------------------------- sample and not-measured


def test_goldtrend_sample_insufficient_is_grounded_in_the_missing_years(by_id):
    """GoldTrend 1999-2003 is a NO REPORT year: MISSING, never a loss."""
    rec = by_id["Apex_GoldTrend"]
    assert "sample insufficient" in rec.cause_classes
    fields = {c.field for c in rec.citations}
    assert "per_bot.Apex_GoldTrend.missing_years" in fields
    assert list(rec.parameters["missing_years"]) == [1999, 2000, 2001, 2002, 2003]


def test_only_goldtrend_carries_sample_insufficient(ledger):
    carriers = {r.candidate_id for r in ledger.by_cause_class("sample insufficient")}
    assert carriers == {"Apex_GoldTrend"}


def test_not_measured_is_grounded_in_the_runners_not_measured_list(ledger):
    """The six A2 bots have NO deflated Sharpe and NO PBO: NOT MEASURED, never a passing 0."""
    carriers = {r.candidate_id for r in ledger.by_cause_class("not measured")}
    assert carriers == SEEDED_IDS - {"yield_curve_regime"}
    for rec in ledger.by_cause_class("not measured"):
        assert "deflated_sharpe_ge_0.97" in rec.not_measured
        assert "pbo_below_0.5" in rec.not_measured


def test_yield_curve_is_not_carrying_not_measured(by_id):
    """A1 measured every one of its four inputs: its not_measured list is empty."""
    assert by_id["yield_curve_regime"].not_measured == ()
    assert "not measured" not in by_id["yield_curve_regime"].cause_classes


# --------------------------------------------------------------------------- no trade


def test_quoteladder_no_trade_is_grounded_in_zero_trades(by_id):
    """An EMPTY BOOK is not a P&L of zero: 0 trades in all 28 measured years."""
    rec = by_id["Apex_QuoteLadder"]
    assert "no trade" in rec.cause_classes
    fields = {c.field for c in rec.citations}
    assert "per_bot.Apex_QuoteLadder.trades_total" in fields


def test_quoteladder_net_is_not_measured_never_zero(by_id):
    """None = NOT MEASURED. The ledger must not coerce the empty book into a 0.0."""
    rec = by_id["Apex_QuoteLadder"]
    assert rec.evidence["net_total_return"] is None
    assert rec.evidence["information_ratio"] is None


def test_only_quoteladder_carries_no_trade(ledger):
    carriers = {r.candidate_id for r in ledger.by_cause_class("no trade")}
    assert carriers == {"Apex_QuoteLadder"}


# --------------------------------------------------------------------------- the query interface


def test_query_by_cause_class_returns_every_carrier(ledger):
    assert len(ledger.by_cause_class("information ratio insufficient")) == 7
    assert len(ledger.by_cause_class("no trade")) == 1
    assert ledger.by_cause_class("cost exceeds edge") == ledger.query(
        cause_class="cost exceeds edge")


def test_query_by_cause_class_refuses_an_undeclared_class(ledger):
    """A class outside the vocabulary does not exist; querying it is a refusal, not a silent []."""
    with pytest.raises(ValueError):
        ledger.by_cause_class("made up class")


def test_query_by_parameter_region_returns_the_region(ledger):
    """The region is the DECLARED neighbourhood: four EURUSD H1 bots share one."""
    carriers = {r.candidate_id for r in ledger.by_parameter_region(EURUSD_H1)}
    assert carriers == {
        "Apex_ExecutionAC", "Apex_FadeExtreme", "Apex_SessionBreak", "Apex_QuoteLadder"}
    assert {r.candidate_id for r in ledger.by_parameter_region(GBPJPY_H1)} == {"Apex_VolExpansion"}
    assert {r.candidate_id for r in ledger.by_parameter_region(XAUUSD_H4)} == {"Apex_GoldTrend"}
    assert {r.candidate_id for r in ledger.by_parameter_region(YIELD_REGION)} == {
        "yield_curve_regime"}


def test_query_by_cause_class_AND_parameter_region(ledger):
    """M2's detector asks this exact question: which failures are (class, region)?"""
    got = {r.candidate_id for r in ledger.query(
        cause_class="cost exceeds edge", region=EURUSD_H1)}
    assert got == {"Apex_ExecutionAC", "Apex_FadeExtreme", "Apex_SessionBreak"}
    got2 = {r.candidate_id for r in ledger.query(
        cause_class="turnover excessive", region=XAUUSD_H4)}
    assert got2 == {"Apex_GoldTrend"}
    assert ledger.query(cause_class="no trade", region=XAUUSD_H4) == []


def test_the_query_returns_the_distinct_eliminated_cells(ledger):
    """The eliminated set is (cause class, region) pairs -- the unit M2 refuses a repeat against."""
    cells = ledger.cells()
    assert len(cells) == 15
    assert ("cost exceeds edge", EURUSD_H1) in cells
    assert ("sample insufficient", XAUUSD_H4) in cells
    assert ("no trade", EURUSD_H1) in cells
    assert len({c for c in cells}) == 15


# --------------------------------------------------------------------------- the region rule


def test_parameter_region_for_an_fx_candidate_is_symbol_and_period():
    assert parameter_region({"symbol": "EURUSD", "period": "H1"}) == EURUSD_H1
    assert parameter_region({"symbol": "XAUUSD", "period": "H4"}) == XAUUSD_H4


def test_parameter_region_buckets_a_threshold_by_the_declared_width():
    """k=20 and k=21 are the SAME region: a near-duplicate is the actual threat."""
    assert parameter_region(
        {"direction": "dial", "threshold_sessions": 20, "scale": 0.0}) == YIELD_REGION
    assert parameter_region(
        {"direction": "dial", "threshold_sessions": 21, "scale": 0.0}) == YIELD_REGION
    assert parameter_region(
        {"direction": "dial", "threshold_sessions": 29, "scale": 0.0}) == YIELD_REGION
    assert parameter_region(
        {"direction": "dial", "threshold_sessions": 30, "scale": 0.0}
    ) == "direction=dial;threshold_sessions=30-39;scale=0.0"


# --------------------------------------------------------------------------- the derivation, unit-level


def test_derive_cause_classes_reads_the_checks_not_the_imagination():
    """A hand-built result with one failing check yields exactly that check's class."""
    result = {
        "candidate_id": "probe",
        "gate_evidence": {
            "checks": {
                "positive_net_at_measured_cost": True,
                "positive_information_ratio": False,
                "deflated_sharpe_ge_0.97": True,
                "pbo_below_0.5": True,
            },
            "not_measured": [],
            "net_total_return": 1.0,
            "information_ratio": -0.5,
            "deflated_sharpe_phi_z": 1.0,
            "pbo": 0.0,
            "measured_cost_bps": 22.185,
        },
    }
    assert derive_cause_classes(result) == ("information ratio insufficient",)


def test_build_failure_record_refuses_a_result_that_passed_the_gate():
    """The ledger holds FAILURES. A passing result has no cause and must be refused."""
    result = {
        "candidate_id": "probe",
        "gate_evidence": {
            "checks": {
                "positive_net_at_measured_cost": True,
                "positive_information_ratio": True,
                "deflated_sharpe_ge_0.97": True,
                "pbo_below_0.5": True,
            },
            "not_measured": [],
            "gate_passed": True,
        },
    }
    with pytest.raises(ValueError):
        build_failure_record(result)


def test_the_ledger_never_promotes(ledger):
    """The ledger records failures; it has no promotion path."""
    for banned in ("promote", "promotion"):
        assert not hasattr(FailureLedger, banned)


def test_failure_record_is_frozen():
    """A recorded failure is immutable: the record cannot be quietly edited after the fact."""
    rec = FailureRecord(
        candidate_id="x", cause_classes=("no trade",), parameters={},
        diagnosis="an empty book", record="out/wave_alpha/A2.json",
        result_record="out/wave_loop/results/x.json", region="instrument=X;period=H1")
    with pytest.raises(Exception):
        rec.candidate_id = "y"  # type: ignore[misc]
