"""Tests for the WAVE_EVOLVE repeat detector and the derivation requirement.

WRITTEN FIRST (TDD iron law). ``mql5bots.loop.repeat_detector`` is created to make these fail with
ASSERTIONS about the missing behaviour -- never a bare import error that would hide whether the
assertions have teeth.

WHAT IS PINNED HERE, and why each pin exists
--------------------------------------------
1. THE CAUSE CLASS IS DERIVED FROM THE GATE'S OWN FAILING CHECKS. Not declared, not invented: the
   four conditions in ``tools/eval_runner.py:GATE_CONDITIONS`` are the whole vocabulary the records
   carry. A check name the taxonomy does not know is REFUSED (``UnknownGateCheck``) rather than
   silently dropped, so the taxonomy cannot drift away from the gate.
2. THE PARAMETER REGION IS DECLARED IN ADVANCE, and that is STRUCTURAL, not advisory:
   * the region is a frozen declaration with its own ``declared_at``;
   * a region declared AFTER the candidate's own evaluation is REFUSED (``PostHocRegion``) -- a
     region fitted after seeing the result is exactly how a repeat gets smuggled through;
   * a region bound to a candidate cannot be re-declared with different bounds
     (``RegionRedeclared``), so a match cannot be dodged by widening or narrowing after the fact.
3. A REPEAT IS (cause class, parameter region), NOT THE EXACT PARAMETERS. ``k=20`` and ``k=21`` are
   the same region when their declared neighbourhoods overlap. An exact duplicate is the trivial
   case; the near-duplicate is the threat, and the near-duplicate is what these tests aim at.
4. A REPEAT IS REFUSED *AND THE REFUSAL IS RECORDED*. The refusal is evidence the loop learned, so
   it is kept: ``detector.refusals()`` holds it and nothing is ever deleted. A detector that has
   never refused is not a detector -- the same rule this repo already applies to the render guard.
5. THE DERIVATION REQUIREMENT. A candidate that addresses a failure must CITE it and state what
   changed, so failures GENERATE the next generation instead of just accumulating. A declared
   change that cites nothing is a claim, not a derivation.
6. NO PROMOTION. The gate is unchanged and this module promotes nothing; it refuses and records.

THE EVIDENCE BEHIND EVERY NUMBER
--------------------------------
The failures are read from the programme's REAL records -- ``out/wave_loop/results/*.json`` -- and
their regions are declared from the records' own pre-registered parameters. Nothing is invented.
``None`` is NOT MEASURED, never 0: a check value of ``None`` is not a failing ``False``.

Run: pytest tests/test_repeat_detector.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import dataclasses
import json
import os

import pytest

from mql5bots.loop.registry import MissingHypothesis
from mql5bots.loop.repeat_detector import (
    CAUSE_CLASSES,
    CHECK_CAUSE_CLASS,
    NOT_MEASURED_CAUSE_CLASS,
    RECORD_FIELD_CAUSE_CLASS,
    CandidateDeclaration,
    InvalidRegion,
    MissingDerivation,
    MissingRegion,
    NotAFailure,
    ParameterRegion,
    PostHocRegion,
    RegionRedeclared,
    RepeatDetector,
    RepeatDetectorError,
    RepeatRefused,
    RetiredFailure,
    UnattributableFailure,
    UnknownCauseClass,
    UnknownFailureCited,
    UnknownGateCheck,
    Verdict,
    cause_classes_from_gate,
    cause_classes_from_record,
    failures_from_ledger,
    failure_from_result,
    region_from_declared_buckets,
)

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS = os.path.join(_REPO_ROOT, "out", "wave_loop", "results")
A2_RECORD = os.path.join(_REPO_ROOT, "out", "wave_alpha", "A2.json")

#: The programme's REAL failures, read from the loop's own results directory.
YIELD_CURVE_RESULT = os.path.join(RESULTS, "yield_curve_regime.json")
GOLD_TREND_RESULT = os.path.join(RESULTS, "Apex_GoldTrend.json")

#: Two declared regions over the SAME axis, a declared neighbourhood apart. ``threshold_sessions``
#: 20 and 21 are the same region: that is the near-duplicate this detector exists to catch.
REGION_20 = ParameterRegion(
    name="yield_curve_threshold_sessions_near_20",
    centre={"threshold_sessions": 20.0},
    half_width={"threshold_sessions": 2.0},
    declared_at="2026-10-17T20:00:00+00:00",
)
REGION_21 = ParameterRegion(
    name="yield_curve_threshold_sessions_near_21",
    centre={"threshold_sessions": 21.0},
    half_width={"threshold_sessions": 2.0},
    declared_at="2026-10-18T01:00:00+00:00",
)
REGION_FAR = ParameterRegion(
    name="yield_curve_threshold_sessions_near_120",
    centre={"threshold_sessions": 120.0},
    half_width={"threshold_sessions": 2.0},
    declared_at="2026-10-18T01:00:00+00:00",
)

EVALUATED_AT = "2026-10-18T02:00:00+00:00"


def _load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _yield_curve_failure():
    """The REAL retired failure, with its cause class DERIVED from its own gate checks."""
    return failure_from_result(
        _load(YIELD_CURVE_RESULT), REGION_20,
        retired_at="2026-10-17T20:57:03+00:00")


def _declaration(**kw):
    kw.setdefault("candidate_id", "yield_curve_regime__v2")
    kw.setdefault("hypothesis", "the yield-curve dial, gated on a different risk-on trigger")
    kw.setdefault("cause_class", "information_ratio_insufficient")
    kw.setdefault("parameter_region", REGION_21)
    return CandidateDeclaration(**kw)


def _detector(**kw):
    kw.setdefault("failures", (_yield_curve_failure(),))
    return RepeatDetector(**kw)


# ======================================================= the cause class is DERIVED, not invented


def test_the_cause_class_vocabulary_is_exactly_the_gates_own_checks():
    # Every class in the vocabulary maps to a check name the gate itself declares. No class is
    # invented and no check is left without a class.
    assert set(CHECK_CAUSE_CLASS.values()) <= set(CAUSE_CLASSES)
    assert NOT_MEASURED_CAUSE_CLASS in CAUSE_CLASSES
    assert len(CAUSE_CLASSES) == len(set(CAUSE_CLASSES))
    assert "information_ratio_insufficient" in CAUSE_CLASSES
    assert "cost_exceeds_edge" in CAUSE_CLASSES
    assert NOT_MEASURED_CAUSE_CLASS == "not_measured"


def test_every_gate_condition_in_the_runner_has_a_cause_class():
    from tools.eval_runner import GATE_CONDITIONS

    assert set(GATE_CONDITIONS) == set(CHECK_CAUSE_CLASS), (
        "the taxonomy must cover exactly the gate's own conditions: a condition without a class "
        "would be a failure the loop cannot name")


def test_the_cause_class_comes_from_the_records_own_failing_check():
    # yield_curve_regime failed exactly one condition (positive_information_ratio).
    got = cause_classes_from_gate(_load(YIELD_CURVE_RESULT)["gate_evidence"])
    assert got == ("information_ratio_insufficient",)


def test_a_passing_check_contributes_no_cause_class():
    got = cause_classes_from_gate({"checks": {"positive_information_ratio": True,
                                              "pbo_below_0.5": True}, "not_measured": []})
    assert got == ()


def test_the_not_measured_list_is_its_own_cause_class():
    got = cause_classes_from_gate({"checks": {"positive_information_ratio": True},
                                   "not_measured": ["pbo_below_0.5"]})
    assert got == ("not_measured",)


def test_none_is_not_measured_never_a_failing_false():
    # A check value of None is NOT MEASURED. It is never read as a failing False, so it yields the
    # not_measured class and NOT the class of the check it belongs to.
    got = cause_classes_from_gate({"checks": {"positive_information_ratio": None},
                                   "not_measured": ["positive_information_ratio"]})
    assert got == ("not_measured",)
    assert "information_ratio_insufficient" not in got


def test_an_unknown_check_name_is_refused_rather_than_dropped():
    with pytest.raises(UnknownGateCheck):
        cause_classes_from_gate({"checks": {"some_brand_new_condition": False},
                                 "not_measured": []})


def test_the_real_bot_record_derives_all_four_classes_plus_not_measured():
    got = cause_classes_from_gate(_load(GOLD_TREND_RESULT)["gate_evidence"])
    assert got == ("cost_exceeds_edge", "deflated_sharpe_insufficient",
                   "information_ratio_insufficient", "not_measured", "pbo_above_threshold")


# ===================================== the classes the brief names that the gate's checks cannot name


def test_the_vocabulary_covers_the_classes_the_brief_names():
    # Every class the brief lists, and every class the gate's own checks require. A class with no
    # check AND no record field behind it is not in the vocabulary.
    assert {"information_ratio_insufficient", "cost_exceeds_edge", "turnover_excessive",
            "not_measured", "sample_insufficient", "no_trade"} <= set(CAUSE_CLASSES)
    assert set(CHECK_CAUSE_CLASS.values()) <= set(CAUSE_CLASSES)
    assert set(RECORD_FIELD_CAUSE_CLASS) <= set(CAUSE_CLASSES)
    assert len(CAUSE_CLASSES) == len(set(CAUSE_CLASSES))


def test_the_records_own_fields_name_the_classes_the_four_checks_cannot():
    a2 = _load(A2_RECORD)
    cost = a2["cost_model"]["measured_mean_bps_per_change"]

    gold = cause_classes_from_record(_load(GOLD_TREND_RESULT), a2_record=a2, cost_bps=cost)
    assert "sample_insufficient" in gold, "GoldTrend has missing years -- a real, measured field"

    quote = cause_classes_from_record(
        _load(os.path.join(RESULTS, "Apex_QuoteLadder.json")), a2_record=a2, cost_bps=cost)
    assert "no_trade" in quote, "QuoteLadder opened zero trades -- an EMPTY BOOK, not a zero P&L"

    execution = cause_classes_from_record(
        _load(os.path.join(RESULTS, "Apex_ExecutionAC.json")), a2_record=a2, cost_bps=cost)
    assert "turnover_excessive" in execution


def test_an_absent_record_field_contributes_nothing():
    # None is NOT MEASURED, never a failing zero: a bot with no record entry gains no field class.
    got = cause_classes_from_record(_load(YIELD_CURVE_RESULT), a2_record={"per_bot": {}},
                                    cost_bps=22.185)
    assert got == ("information_ratio_insufficient",)
    assert "no_trade" not in got
    assert "turnover_excessive" not in got


# ======================================================= the failure record keeps its own reason


def test_a_failure_is_built_from_a_real_record_with_its_derived_cause_classes():
    failure = _yield_curve_failure()
    assert failure.candidate_id == "yield_curve_regime"
    assert failure.cause_classes == ("information_ratio_insufficient",)
    # the record the GATE names, taken from the gate's own evidence rather than re-written here
    assert failure.record == _load(YIELD_CURVE_RESULT)["gate_evidence"]["record"]
    assert failure.parameter_region.name == REGION_20.name
    assert failure.diagnosis
    assert failure.retired_at == "2026-10-17T20:57:03+00:00"


def test_a_record_that_passed_the_gate_is_not_a_failure():
    result = _load(YIELD_CURVE_RESULT)
    result["gate_evidence"]["gate_passed"] = True
    with pytest.raises(NotAFailure):
        failure_from_result(result, REGION_20)


def test_a_failure_whose_cause_cannot_be_derived_is_refused():
    # A failed gate with no recorded failing check is NOT attributable: recording WHY is the
    # explicit act, and an invented cause class would be worse than no record.
    with pytest.raises(UnattributableFailure):
        failure_from_result(
            {"candidate_id": "x", "gate_evidence": {"gate_passed": False, "checks": {},
                                                    "not_measured": []}}, REGION_20)


def test_a_retired_failure_cannot_carry_a_cause_class_outside_the_gate_vocabulary():
    with pytest.raises(UnknownCauseClass):
        RetiredFailure(candidate_id="x", cause_classes=("invented_class",),
                       parameter_region=REGION_20, diagnosis="d", record="r",
                       retired_at="2026-10-17T00:00:00+00:00")


# ======================================================= the parameter region, declared in advance


def test_a_region_is_frozen_so_bounds_cannot_be_fitted_after_the_fact():
    assert dataclasses.is_dataclass(REGION_20)
    with pytest.raises(dataclasses.FrozenInstanceError):
        REGION_20.centre = {"threshold_sessions": 999.0}


def test_a_region_needs_a_declaration_time():
    with pytest.raises(InvalidRegion):
        ParameterRegion(name="r", centre={"k": 20.0}, half_width={"k": 1.0}, declared_at="")


def test_a_region_needs_bounds_on_exactly_the_axes_it_declares():
    with pytest.raises(InvalidRegion):
        ParameterRegion(name="r", centre={"k": 20.0}, half_width={},
                        declared_at="2026-10-17T20:00:00+00:00")
    with pytest.raises(InvalidRegion):
        ParameterRegion(name="r", centre={"k": 20.0}, half_width={"k": -1.0},
                        declared_at="2026-10-17T20:00:00+00:00")


def test_two_declared_neighbourhoods_a_step_apart_are_the_same_region():
    # k = 20 and k = 21 with a declared half-width of 2 are ONE region, not two independent trials.
    assert REGION_20.intersects(REGION_21)
    assert REGION_21.intersects(REGION_20)


def test_a_disjoint_neighbourhood_is_a_different_region():
    assert not REGION_20.intersects(REGION_FAR)


def test_a_point_declared_inside_a_retired_neighbourhood_still_matches():
    # Declaring a degenerate region is not a way to dodge: a point inside the retired neighbourhood
    # still shares ground with it.
    point = ParameterRegion(name="point", centre={"threshold_sessions": 21.5},
                            half_width={"threshold_sessions": 0.0},
                            declared_at="2026-10-18T01:00:00+00:00")
    assert REGION_20.intersects(point)


def test_a_region_that_omits_the_retired_axis_is_not_the_same_region():
    other = ParameterRegion(name="other", centre={"lookback": 5.0}, half_width={"lookback": 1.0},
                            declared_at="2026-10-18T01:00:00+00:00")
    assert not REGION_20.intersects(other)


def test_a_region_has_a_stable_digest_so_the_declaration_is_identifiable():
    assert REGION_20.digest() == REGION_20.digest()
    assert REGION_20.digest() != REGION_21.digest()
    assert len(REGION_20.digest()) == 64


def test_a_region_declared_after_the_evaluation_is_refused():
    # THE STRUCTURAL RULE: a region fitted after seeing the result is how a repeat is smuggled
    # through, so a region declared after the candidate's own evaluation is refused outright.
    late = ParameterRegion(name="fitted_after_the_fact", centre={"threshold_sessions": 120.0},
                           half_width={"threshold_sessions": 2.0},
                           declared_at="2026-10-19T00:00:00+00:00")
    detector = _detector()
    with pytest.raises(PostHocRegion):
        detector.check_candidate(
            _declaration(candidate_id="sneaky", parameter_region=late),
            evaluated_at=EVALUATED_AT)


def test_a_region_cannot_be_re_declared_with_different_bounds_for_the_same_candidate():
    detector = _detector()
    declaration = _declaration()
    detector.check_candidate(declaration, evaluated_at=EVALUATED_AT)
    with pytest.raises(RegionRedeclared):
        detector.check_candidate(
            _declaration(parameter_region=REGION_FAR), evaluated_at=EVALUATED_AT)


# ======================================================= MANDATORY: the repeat is REFUSED


def test_a_repeat_with_the_same_cause_class_and_region_and_no_declared_change_is_refused():
    detector = _detector()
    verdict = detector.check_candidate(_declaration(), evaluated_at=EVALUATED_AT)

    assert isinstance(verdict, Verdict)
    assert verdict.admitted is False
    assert verdict.kind == "repeat_refused"
    assert verdict.matched_failures == ("yield_curve_regime",)
    assert "yield_curve_regime" in verdict.reason


def test_the_refusal_is_recorded_as_a_refusal_and_never_silently_dropped():
    detector = _detector()
    detector.check_candidate(_declaration(), evaluated_at=EVALUATED_AT)

    assert detector.refusal_count() == 1
    assert detector.admission_count() == 0
    recorded = detector.refusals()[0]
    assert recorded.kind == "repeat_refused"
    assert recorded.matched_failures == ("yield_curve_regime",)
    assert detector.decisions() == (recorded,)


def test_a_refusal_does_not_delete_the_failure_it_matched():
    # The detector refuses and records. It never deletes: the failure is still in the ledger.
    detector = _detector()
    before = len(detector.failures())
    detector.check_candidate(_declaration(), evaluated_at=EVALUATED_AT)
    assert len(detector.failures()) == before == 1
    assert detector.failure("yield_curve_regime").cause_classes == ("information_ratio_insufficient",)


def test_an_exact_duplicate_is_refused_too():
    # The trivial case, pinned so the near-duplicate rule cannot regress past it.
    detector = _detector()
    verdict = detector.check_candidate(
        _declaration(candidate_id="exact_copy", parameter_region=REGION_20),
        evaluated_at=EVALUATED_AT)
    assert verdict.kind == "repeat_refused"


def test_a_different_cause_class_in_the_same_region_is_admitted():
    detector = _detector()
    verdict = detector.check_candidate(
        _declaration(cause_class="cost_exceeds_edge"), evaluated_at=EVALUATED_AT)
    assert verdict.admitted is True
    assert verdict.matched_failures == ()


def test_a_different_region_with_the_same_cause_class_is_admitted():
    detector = _detector()
    verdict = detector.check_candidate(
        _declaration(candidate_id="far_away", parameter_region=REGION_FAR),
        evaluated_at=EVALUATED_AT)
    assert verdict.admitted is True


def test_require_admission_raises_on_a_repeat_and_carries_the_verdict():
    detector = _detector()
    with pytest.raises(RepeatRefused) as excinfo:
        detector.require_admission(_declaration(), evaluated_at=EVALUATED_AT)
    assert excinfo.value.verdict.kind == "repeat_refused"
    assert detector.refusal_count() == 1, "the refusal is recorded even when it is raised"


# ======================================================= MANDATORY: the declared derivation


def test_a_declared_derivation_citing_the_failure_and_stating_what_changed_is_admitted():
    detector = _detector()
    verdict = detector.check_candidate(
        _declaration(
            addresses=("yield_curve_regime",),
            declared_change=("the dial keeps the yield-curve input but the risk-on trigger is a "
                             "different, measured series; the threshold neighbourhood is unchanged "
                             "because the failure was the trigger, not the threshold")),
        evaluated_at=EVALUATED_AT)

    assert verdict.admitted is True
    assert verdict.kind == "admission"
    assert verdict.matched_failures == ("yield_curve_regime",)
    assert verdict.addresses == ("yield_curve_regime",)
    assert verdict.declared_change


def test_an_admission_is_recorded_with_its_derivation():
    detector = _detector()
    detector.check_candidate(
        _declaration(addresses=("yield_curve_regime",), declared_change="a different trigger"),
        evaluated_at=EVALUATED_AT)

    assert detector.admission_count() == 1
    recorded = detector.admissions()[0]
    assert recorded.addresses == ("yield_curve_regime",)
    assert recorded.declared_change == "a different trigger"
    assert recorded.matched_failures == ("yield_curve_regime",)


def test_a_declared_change_that_cites_nothing_is_refused():
    # A change with no citation is a claim, not a derivation: failures must GENERATE the next
    # generation, which they cannot do if the candidate does not name the failure it came from.
    detector = _detector()
    verdict = detector.check_candidate(
        _declaration(declared_change="we changed some things"),
        evaluated_at=EVALUATED_AT)
    assert verdict.admitted is False
    assert verdict.kind == "missing_derivation"
    assert detector.refusal_count() == 1


def test_citing_a_failure_without_stating_what_changed_is_refused():
    detector = _detector()
    verdict = detector.check_candidate(
        _declaration(addresses=("yield_curve_regime",)), evaluated_at=EVALUATED_AT)
    assert verdict.admitted is False
    assert verdict.kind in ("repeat_refused", "missing_derivation")


def test_a_declared_change_that_cites_a_failure_it_does_not_actually_match_is_refused():
    # The change must be anchored to the failure it shares ground with. Citing an unrelated failure
    # while re-occupying the retired region is the repeat with paperwork.
    detector = _detector()
    other = failure_from_result(
        _load(GOLD_TREND_RESULT),
        ParameterRegion(name="gold_trend_donchian_near_20", centre={"donchian": 20.0},
                        half_width={"donchian": 2.0},
                        declared_at="2026-10-17T20:00:00+00:00"),
        retired_at="2026-10-17T20:47:04+00:00")
    detector.add_failure(other)

    verdict = detector.check_candidate(
        _declaration(addresses=("Apex_GoldTrend",), declared_change="a different trigger"),
        evaluated_at=EVALUATED_AT)
    assert verdict.admitted is False
    assert verdict.kind == "missing_derivation"
    assert verdict.matched_failures == ("yield_curve_regime",)


def test_citing_an_unknown_failure_is_refused():
    detector = _detector()
    with pytest.raises(UnknownFailureCited):
        detector.check_candidate(
            _declaration(addresses=("never_registered",), declared_change="something"),
            evaluated_at=EVALUATED_AT)


def test_require_admission_raises_missing_derivation_for_an_unanchored_change():
    detector = _detector()
    with pytest.raises(MissingDerivation):
        detector.require_admission(_declaration(declared_change="we changed some things"),
                                   evaluated_at=EVALUATED_AT)


# ======================================================= declaration defects cannot be expressed


def test_a_candidate_without_a_declared_region_cannot_be_checked():
    with pytest.raises(MissingRegion):
        _declaration(parameter_region=None)


def test_a_candidate_with_an_invented_cause_class_cannot_be_checked():
    with pytest.raises(UnknownCauseClass):
        _declaration(cause_class="we_feel_good_about_it")


def test_a_candidate_without_a_hypothesis_is_refused_by_the_registrys_own_rule():
    with pytest.raises(MissingHypothesis):
        _declaration(hypothesis="   ")


def test_every_refusal_is_a_repeat_detector_error():
    for exc in (RepeatRefused, MissingDerivation, UnknownCauseClass, MissingRegion, InvalidRegion,
                RegionRedeclared, PostHocRegion, UnknownFailureCited, UnknownGateCheck,
                NotAFailure, UnattributableFailure):
        assert issubclass(exc, RepeatDetectorError)


# ======================================================= nothing is deleted, nothing promoted


def test_the_decision_log_only_grows_and_is_digestible():
    detector = _detector()
    detector.check_candidate(_declaration(), evaluated_at=EVALUATED_AT)
    first = detector.decision_log_digest()
    detector.check_candidate(
        _declaration(candidate_id="v3", parameter_region=REGION_FAR), evaluated_at=EVALUATED_AT)
    second = detector.decision_log_digest()

    assert len(detector.decisions()) == 2
    assert first != second
    assert detector.refusal_count() + detector.admission_count() == len(detector.decisions())


def test_the_detector_promotes_nothing():
    import mql5bots.loop.repeat_detector as mod

    assert not any("promote" in name.lower() for name in dir(mod))
    assert "promoted" not in {f.name for f in dataclasses.fields(Verdict)}


def test_the_detector_takes_only_the_registrys_hypothesis_rule_and_holds_no_registry():
    # The detector reuses the registry's own hypothesis rule (wired, not rebuilt) and nothing else:
    # it holds no Registry and it has no path to register, retire or promote anything.
    import ast
    import mql5bots.loop.repeat_detector as mod

    with open(mod.__file__, encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)

    assert "MissingHypothesis" in imported
    assert not ({"Registry", "Candidate", "default_registry", "seed_from_records", "deflator"}
                & imported)
    detector = _detector()
    assert not hasattr(detector, "register")
    assert not hasattr(detector, "retire")


# ================================ the sibling ledger's declared region, read without importing it


class _LedgerRecord:
    """A stand-in for the sibling ledger's ``FailureRecord``: the same attributes, no import."""

    def __init__(self, candidate_id, cause_classes, region, diagnosis, record):
        self.candidate_id = candidate_id
        self.cause_classes = cause_classes
        self.region = region
        self.diagnosis = diagnosis
        self.record = record


#: The sibling ledger's DECLARED region string for the yield-curve candidate, with its declared
#: threshold decade. Nothing is fitted here: the bucket and the width are the declaration.
DECLARED_REGION = "direction=dial;threshold_sessions=20-29;scale=0.0"


def test_a_declared_bucket_becomes_the_declared_neighbourhood_it_is():
    region = region_from_declared_buckets(DECLARED_REGION, name="declared:yield_curve_regime",
                                          declared_at="2026-10-17T20:00:00+00:00",
                                          categorical_axes=("direction",))
    assert region.centre["threshold_sessions"] == 24.5
    assert region.half_width["threshold_sessions"] == 4.5
    assert region.centre["scale"] == 0.0
    assert "direction" not in region.axes(), "a categorical axis has no numeric neighbourhood"


def test_a_candidate_a_step_away_shares_ground_with_the_declared_bucket():
    region = region_from_declared_buckets(DECLARED_REGION, name="declared:yield_curve_regime",
                                          declared_at="2026-10-17T20:00:00+00:00",
                                          categorical_axes=("direction",))
    assert region.intersects(REGION_21), "k=21 is inside the declared 20-29 bucket"


def test_a_non_numeric_axis_is_refused_rather_than_silently_dropped():
    with pytest.raises(InvalidRegion):
        region_from_declared_buckets(DECLARED_REGION, name="declared:x",
                                     declared_at="2026-10-17T20:00:00+00:00")
    with pytest.raises(InvalidRegion):
        region_from_declared_buckets("direction=dial", name="declared:x",
                                     declared_at="2026-10-17T20:00:00+00:00",
                                     categorical_axes=("direction",))


def test_a_ledger_record_converts_into_a_failure_the_detector_refuses_a_repeat_against():
    records = [_LedgerRecord("yield_curve_regime", ("information_ratio_insufficient",),
                             DECLARED_REGION, "failed the gate on the information ratio",
                             "out/wave_alpha/A1.json")]
    failures = failures_from_ledger(records, declared_at="2026-10-17T20:00:00+00:00",
                                   categorical_axes=("direction",),
                                   retired_at="2026-10-17T20:57:03+00:00")
    assert len(failures) == 1
    assert failures[0].candidate_id == "yield_curve_regime"

    detector = RepeatDetector(failures)
    verdict = detector.check_candidate(_declaration(), evaluated_at=EVALUATED_AT)
    assert verdict.kind == "repeat_refused"
    assert verdict.matched_failures == ("yield_curve_regime",)


# ======================================================= the two demonstrations, end to end

def test_demonstration_one_the_repeat_is_refused_and_recorded():
    """Attempt a repeat: same cause class, same region, no declared change. SHOW THE REFUSAL."""
    detector = _detector()
    with pytest.raises(RepeatRefused) as excinfo:
        detector.require_admission(
            _declaration(candidate_id="yield_curve_regime__v2_repeat"),
            evaluated_at=EVALUATED_AT)

    verdict = excinfo.value.verdict
    assert verdict.admitted is False
    assert verdict.matched_failures == ("yield_curve_regime",)
    assert verdict.cause_class == "information_ratio_insufficient"
    assert verdict.declared_change == ""
    assert detector.refusal_count() == 1
    assert detector.refusals()[0].kind == "repeat_refused"
    assert len(detector.failures()) == 1, "the refusal deleted nothing"


def test_demonstration_two_the_declared_derivation_is_admitted():
    """Attempt a declared derivation: citing the failure, stating what changed. SHOW IT ADMITTED."""
    detector = _detector()
    verdict = detector.require_admission(
        _declaration(
            candidate_id="yield_curve_regime__v2_derived",
            addresses=("yield_curve_regime",),
            declared_change=("the yield-curve input is kept; the risk-on trigger is replaced by a "
                             "separately measured series. The threshold neighbourhood is unchanged "
                             "because the recorded failure was the information ratio, not the "
                             "threshold")),
        evaluated_at=EVALUATED_AT)

    assert verdict.admitted is True
    assert verdict.kind == "admission"
    assert verdict.matched_failures == ("yield_curve_regime",)
    assert detector.admission_count() == 1
    assert detector.refusal_count() == 0
    assert detector.admissions()[0].addresses == ("yield_curve_regime",)
