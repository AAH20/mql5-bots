"""Tests for the WAVE_EVOLVE2 unit E1 derivations -- the FIRST real evolution cycle.

WRITTEN FIRST (TDD iron law). ``mql5bots.loop.derivations`` is created as a STUB so that these fail
with ASSERTIONS about the missing behaviour -- never a bare import error, which would hide whether
the assertions have teeth.

THE GAP THIS UNIT EXISTS TO CLOSE
---------------------------------
Unit M3 measured the lineage and found ZERO admitted derivations. Nothing had ever evolved THROUGH
this loop. M1 recorded WHY seven candidates failed; M2 built the detector that refuses a repeat and
admits a declared derivation. Neither of those produced a candidate. This unit does.

WHAT IS PINNED HERE, and why each pin exists
--------------------------------------------
1. **Every derivation cites a REAL failure id**, read from the failure ledger's own seed. A citation
   that is not in the ledger is not a citation.
2. **The declared change follows from the CITED cause.** The cause class is M2's own gate-derived
   token, and it must be one of the classes the CITED failure actually carries. A change anchored to
   an unrelated failure is the repeat with paperwork.
3. **The parameter region is declared BEFORE the evaluation.** The detector's own structural rule
   (PostHocRegion / RegionRedeclared) is exercised, not trusted.
4. **The gate is UNCHANGED.** ``tools/eval_runner.py:GATE_CONDITIONS`` is the whole vocabulary; the
   evaluations here carry exactly those four conditions and no others.
5. **``None`` is NOT MEASURED, never 0.** A derived sequence whose information ratio the record
   cannot support fails its condition AND is named in ``not_measured``.
6. **A failed derivation is RETIRED with its reason, and its region is eliminated.** The ledger only
   ever grows.
7. **The 14 bots stay withheld.** No derivation is promoted on a raw return, and the record says so.

THE RECORDS BEHIND EVERY NUMBER (not invented here)
---------------------------------------------------
* ``out/wave_alpha/A1.json``  -- the yield-curve macro regime: IR -0.3540 against buy-and-hold on the
  identical held-out window; net +6.8826 at the measured 22.185 bps cost; Phi(z) 1.0; PBO 0.0.
* ``out/wave_alpha/A2.json``  -- the six FX bots at the measured 22.185 bps cost: every costed net is
  negative, every IR against buy-and-hold is negative, and the per-round-trip gross edge is 1.8074
  bps (ExecutionAC), -1.5439 (FadeExtreme), -1.3081 (SessionBreak), 0.9642 (GoldTrend), 4.2796
  (VolExpansion). The required turnover reductions are 95.93%, 97.83% and 90.35%.
* ``out/wave_evolve/M1.json`` -- the failure ledger (7 failures, 15 eliminated cells).
* ``out/wave_evolve2/E1.json`` -- this unit's mandatory record.
"""
from __future__ import annotations

import json
import os
import sys

import pytest

from mql5bots.loop import derivations as dv
from mql5bots.loop import deflator as df
from mql5bots.loop import failure_ledger as fl
from mql5bots.loop import registry as rg
from mql5bots.loop import repeat_detector as rd
from tools.eval_runner import GATE_CONDITIONS, gate_checks

#: Built from parts on purpose: this file must not itself carry the forbidden literals.
_FORBIDDEN = ("en" + "sure", "guaran" + "tee", "absolute " + "alpha")


# --------------------------------------------------------------------------- the declarations


def test_the_three_families_are_declared():
    fams = {d.family for d in dv.declared_derivations()}
    assert fams == {"E1-a", "E1-b", "E1-c"}


def test_every_derivation_cites_a_failure_the_ledger_actually_holds():
    ledger = fl.default_failure_ledger()
    for d in dv.declared_derivations():
        assert d.cites, "%s carries no citation" % d.id
        for cited in d.cites:
            assert ledger.get(cited), "%s cites %r, which the ledger does not hold" % (d.id, cited)


def test_every_citation_is_a_retired_failure_that_failed_the_gate():
    ledger = fl.default_failure_ledger()
    for d in dv.declared_derivations():
        for cited in d.cites:
            for rec in ledger.get(cited):
                assert rec.gate_passed is False
                assert rec.status == "retired"


def test_the_cited_cause_class_is_one_the_cited_failure_carries():
    """The change must follow from the CAUSE, so the class has to be the cited failure's own."""
    ledger = fl.default_failure_ledger()
    for d in dv.declared_derivations():
        for cited in d.cites:
            carried = {dv.ledger_cause_class(c) for c in ledger.get(cited)[0].cause_classes}
            assert d.cause_class in carried, (
                "%s declares cause class %r, which the cited failure %r does not carry (%s)"
                % (d.id, d.cause_class, cited, sorted(carried)))


def test_every_declared_cause_class_is_in_the_detectors_vocabulary():
    for d in dv.declared_derivations():
        assert d.cause_class in rd.CAUSE_CLASSES


def test_the_cause_class_map_is_a_bijection_on_the_ledgers_vocabulary():
    """M1 writes the classes as prose, M2 as gate tokens. The correspondence is declared and total."""
    assert set(dv.LEDGER_CAUSE_CLASS_MAP) == set(fl.CAUSE_CLASSES)
    assert len(set(dv.LEDGER_CAUSE_CLASS_MAP.values())) == len(fl.CAUSE_CLASSES)
    for token in dv.LEDGER_CAUSE_CLASS_MAP.values():
        assert token in rd.CAUSE_CLASSES


def test_every_declared_change_states_what_differs_and_why():
    for d in dv.declared_derivations():
        text = d.declared_change
        assert len(text.strip()) >= 40, "%s states no real change" % d.id
        assert any(cited in text for cited in d.cites), (
            "%s: the declared change does not name the failure it came from" % d.id)
        assert d.cause_class.split("_")[0] in text or "cause" in text, (
            "%s: the declared change does not say WHY it addresses the cited cause" % d.id)


def test_every_derivation_states_a_hypothesis_in_words():
    for d in dv.declared_derivations():
        assert len(d.hypothesis.strip()) >= 20


def test_no_derivation_id_collides_with_a_recorded_failure_id():
    ledger = fl.default_failure_ledger()
    for d in dv.declared_derivations():
        assert not ledger.get(d.id), "%s re-uses a recorded failure id" % d.id


# --------------------------------------------------------------------------- the regions


def test_every_region_is_declared_before_the_evaluation():
    record = dv.load_record()
    evaluated_at = record["evaluated_at"]
    for d in dv.declared_derivations():
        assert d.region.declared_at <= evaluated_at or dv._parse(d.region.declared_at) <= dv._parse(
            evaluated_at), "%s declares its region after its own evaluation" % d.id


def test_every_region_declares_a_named_neighbourhood_with_a_half_width():
    for d in dv.declared_derivations():
        assert d.region.centre and d.region.half_width
        assert set(d.region.centre) == set(d.region.half_width)
        assert d.region.name


def test_e1a_reoccupies_the_retired_ground_so_its_citation_is_load_bearing():
    """E1-a declares the same threshold neighbourhood as the failure it derives from."""
    yc = dv.derivation("yield_curve_two_asset")
    retired = dv.retired_failure_for("yield_curve_regime")
    assert yc.region.intersects(retired.parameter_region)


def test_a_region_declared_after_the_evaluation_is_refused():
    d = dv.derivation("yield_curve_two_asset")
    late = rd.ParameterRegion(
        name="late", centre={"threshold_sessions": 20.0}, half_width={"threshold_sessions": 5.0},
        declared_at="2026-12-31T00:00:00+00:00")
    detector = rd.RepeatDetector()
    decl = rd.CandidateDeclaration(
        candidate_id="late_region", hypothesis="a candidate declared after its own evaluation",
        cause_class=d.cause_class, parameter_region=late,
        addresses=("yield_curve_regime",), declared_change=d.declared_change)
    with pytest.raises(rd.PostHocRegion):
        detector.require_admission(decl, evaluated_at="2026-10-18T01:00:00+00:00")


def test_a_region_cannot_be_re_declared_with_different_bounds():
    detector = rd.RepeatDetector()
    d = dv.derivation("yield_curve_two_asset")
    detector.declare_region(d.id, d.region)
    other = rd.ParameterRegion(
        name="widened", centre={"threshold_sessions": 20.0}, half_width={"threshold_sessions": 50.0},
        declared_at=d.region.declared_at)
    with pytest.raises(rd.RegionRedeclared):
        detector.declare_region(d.id, other)


# --------------------------------------------------------------------------- the detector


def test_the_detector_admits_every_declared_derivation():
    detector, _, _ = dv.build_detector()
    for d in dv.declared_derivations():
        verdict = detector.check_candidate(dv.candidate_declaration(d),
                                           evaluated_at=dv.EVALUATED_AT)
        assert verdict.admitted is True, "%s was refused: %s" % (d.id, verdict.reason)
        assert verdict.kind == "admission"


def test_the_admission_is_recorded_with_its_citation_and_its_change():
    detector, _, _ = dv.build_detector()
    for d in dv.declared_derivations():
        detector.check_candidate(dv.candidate_declaration(d), evaluated_at=dv.EVALUATED_AT)
    assert detector.admission_count() == len(dv.declared_derivations())
    for verdict in detector.admissions():
        assert verdict.addresses
        assert verdict.declared_change
        assert verdict.region_declared_before_evaluation is True


def test_a_repeat_of_the_retired_ground_with_no_declared_change_is_refused():
    """The detector's teeth, measured on the SAME ground E1-a re-occupies."""
    d = dv.derivation("yield_curve_two_asset")
    detector, _, _ = dv.build_detector()
    repeat = rd.CandidateDeclaration(
        candidate_id="yield_curve_two_asset__repeat",
        hypothesis="the same cause class in the same region, with no declared change",
        cause_class=d.cause_class, parameter_region=d.region,
        addresses=(), declared_change="")
    verdict = detector.check_candidate(repeat, evaluated_at=dv.EVALUATED_AT)
    assert verdict.admitted is False
    assert verdict.kind == "repeat_refused"
    assert "yield_curve_regime" in verdict.matched_failures


def test_a_declared_change_that_cites_no_failure_is_refused():
    d = dv.derivation("yield_curve_two_asset")
    detector, _, _ = dv.build_detector()
    decl = rd.CandidateDeclaration(
        candidate_id="change_with_no_citation", hypothesis="a change with no citation at all",
        cause_class=d.cause_class, parameter_region=d.region, addresses=(),
        declared_change="we changed the thing the failure named, in a way that follows from it")
    verdict = detector.check_candidate(decl, evaluated_at=dv.EVALUATED_AT)
    assert verdict.admitted is False
    assert verdict.kind == "missing_derivation"


def test_citing_an_unrelated_failure_while_re_occupying_the_ground_is_refused():
    d = dv.derivation("yield_curve_two_asset")
    detector, _, _ = dv.build_detector()
    decl = rd.CandidateDeclaration(
        candidate_id="unrelated_citation", hypothesis="the repeat with paperwork",
        cause_class=d.cause_class, parameter_region=d.region, addresses=("Apex_GoldTrend",),
        declared_change="a declared change anchored to a failure this candidate shares no ground "
                        "with, which is the repeat wearing a citation")
    verdict = detector.check_candidate(decl, evaluated_at=dv.EVALUATED_AT)
    assert verdict.admitted is False
    assert verdict.kind == "missing_derivation"
    assert "yield_curve_regime" in verdict.reason


def test_citing_a_failure_the_ledger_does_not_hold_is_refused():
    d = dv.derivation("yield_curve_two_asset")
    detector, _, _ = dv.build_detector()
    decl = rd.CandidateDeclaration(
        candidate_id="unknown_citation", hypothesis="a citation that points at nothing",
        cause_class=d.cause_class, parameter_region=d.region, addresses=("not_a_real_failure",),
        declared_change="a declared change anchored to a failure the ledger does not hold")
    with pytest.raises(rd.UnknownFailureCited):
        detector.require_admission(decl, evaluated_at=dv.EVALUATED_AT)


def test_the_detectors_region_reach_is_measured_and_its_gaps_are_named():
    """A MEASURED interface limit, named rather than hidden.

    Six of the seven recorded failures declare an FX region (``instrument=EURUSD;period=H1``) that
    carries no numeric axis, so M2's ``region_from_declared_buckets`` REFUSES to check it
    (InvalidRegion). Those records reach the detector through the numeric parameters the LEDGER
    itself declares for them, and the adaptation is recorded; the yield-curve record needs no
    adaptation because its declared region IS numeric.
    """
    ledger = fl.default_failure_ledger()
    expressible, refused = dv.detector_failures(ledger.all())
    assert len(expressible) == 7
    assert {f.candidate_id for f in expressible} == {r.candidate_id for r in ledger.all()}
    assert len(refused) == 6
    for entry in refused:
        assert entry["error"] == "InvalidRegion"
        assert entry["ledger_region"].startswith("instrument=")
    assert "yield_curve_regime" not in {e["candidate_id"] for e in refused}


def test_the_detector_holds_every_failure_a_derivation_cites():
    detector, _, _ = dv.build_detector()
    held = {f.candidate_id for f in detector.failures()}
    for d in dv.declared_derivations():
        for cited in d.cites:
            assert cited in held, "%s cites %r, which the detector does not hold" % (d.id, cited)


def test_the_derived_failures_region_is_recorded_so_a_repeat_of_it_is_caught():
    """Once a derivation fails, its own region is eliminated and a repeat of it is refused."""
    record = dv.load_record()
    detector, _, _ = dv.build_detector(record=record)
    failed = [e for e in record["derivations"] if not e["gate_evidence"]["gate_passed"]]
    assert failed, "this cycle produced no failed derivation to retire"
    target = failed[0]
    d = dv.derivation(target["id"])
    repeat = rd.CandidateDeclaration(
        candidate_id=target["id"] + "__repeat",
        hypothesis="the same cause class in the derived candidate's own eliminated region",
        cause_class=d.cause_class, parameter_region=d.region, addresses=(),
        declared_change="")
    verdict = detector.check_candidate(repeat, evaluated_at=dv.EVALUATED_AT)
    assert verdict.admitted is False
    assert verdict.kind == "repeat_refused"


# --------------------------------------------------------------------------- the unchanged gate


def test_the_evaluation_carries_exactly_the_gates_own_four_conditions():
    """The record is written with sorted keys, so the ORDER is checked on the gate itself."""
    assert tuple(dv.gate_for({})["checks"]) == tuple(GATE_CONDITIONS)
    record = dv.load_record()
    for entry in record["derivations"]:
        assert set(entry["gate_evidence"]["checks"]) == set(GATE_CONDITIONS)
        assert len(entry["gate_evidence"]["checks"]) == len(GATE_CONDITIONS)


def test_the_gate_helper_is_the_runners_own_gate():
    """No second gate: the module applies ``tools/eval_runner.gate_checks`` itself."""
    ev = {"net_total_return": 1.0, "measured_cost_bps": 22.185, "information_ratio": 0.5,
          "deflated_sharpe_phi_z": 0.99, "pbo": 0.1}
    assert dv.gate_for(ev)["checks"] == gate_checks(ev)[0]
    assert dv.gate_for(ev)["gate_passed"] is True


def test_none_is_not_measured_never_a_passing_zero():
    ev = {"net_total_return": 1.0, "measured_cost_bps": 22.185, "information_ratio": None,
          "deflated_sharpe_phi_z": None, "pbo": None}
    gate = dv.gate_for(ev)
    assert gate["checks"]["positive_information_ratio"] is False
    assert gate["checks"]["deflated_sharpe_ge_0.97"] is False
    assert gate["checks"]["pbo_below_0.5"] is False
    assert set(gate["not_measured"]) == {"positive_information_ratio", "deflated_sharpe_ge_0.97",
                                         "pbo_below_0.5"}
    assert gate["gate_passed"] is False


def test_the_stored_gate_verdicts_reproduce_from_the_stored_evidence():
    """The record's verdicts are re-derivable: the gate is applied to the stored measurements."""
    record = dv.load_record()
    for entry in record["derivations"]:
        regraded = dv.gate_for(entry["evidence"])
        assert regraded["checks"] == entry["gate_evidence"]["checks"]
        assert regraded["gate_passed"] == entry["gate_evidence"]["gate_passed"]


def test_no_derivation_is_promoted_on_a_raw_return():
    record = dv.load_record()
    for entry in record["derivations"]:
        assert entry["promoted"] is False
    assert record["withheld"]["no_candidate_promoted"] is True
    assert record["withheld"]["count_withheld"] == 14


# --------------------------------------------------------------------------- E1-a, measured


def test_the_two_asset_switch_is_a_rotation_and_never_a_third_state():
    """The state selects BETWEEN two assets: the weights sum to one while a position is held."""
    out = dv.measure_two_asset_switch()
    for w_eq, w_dur in zip(out["weights"]["equity"], out["weights"]["duration"]):
        assert abs(w_eq + w_dur - 1.0) < 1e-12 or (w_eq == 0.0 and w_dur == 0.0)


def test_the_two_asset_switch_never_trades_on_a_reading_it_could_not_have_had():
    """Executed weights are the target lagged one session, starting FLAT."""
    out = dv.measure_two_asset_switch()
    targets, weights = out["targets"], out["weights"]
    assert weights["equity"][0] == 0.0 and weights["duration"][0] == 0.0
    for i in range(1, len(targets["equity"])):
        assert weights["equity"][i] == targets["equity"][i - 1]
        assert weights["duration"][i] == targets["duration"][i - 1]


def test_the_two_asset_switch_charges_the_cost_on_both_legs_of_a_rotation():
    out = dv.measure_two_asset_switch()
    assert out["cost_bps_per_change"] == dv.MEASURED_COST_BPS
    assert out["charges_both_legs"] is True
    assert out["cost_drag"] > 0.0


def test_the_two_asset_measurement_reports_the_information_ratio_against_buy_and_hold():
    out = dv.measure_two_asset_switch()
    assert out["n_observations"] > 1000
    assert out["buyhold_total_return"] is not None
    assert out["information_ratio"] is not None, (
        "the IR against buy-and-hold on the identical window is the whole point of E1-a")
    assert out["deflated_sharpe_phi_z"] is not None
    assert out["pbo"] is not None


def test_e1a_is_evaluated_under_the_unchanged_gate_in_the_record():
    record = dv.load_record()
    entry = [e for e in record["derivations"] if e["id"] == "yield_curve_two_asset"][0]
    assert entry["family"] == "E1-a"
    assert entry["gate_evidence"]["checks"] == gate_checks(entry["evidence"])[0]
    assert entry["gate_evidence"]["gate_passed"] == all(entry["gate_evidence"]["checks"].values())


# --------------------------------------------------------------------------- E1-b, arithmetic


def test_a_count_cut_cannot_raise_the_edge_per_round_trip():
    """The edge per round trip is a MEASURED property of the entry rule, not of the count."""
    out = dv.count_cut(gross_edge_bps=-1.5439, gross_net_usd=-14235.04, median_notional_usd=7866.6,
                       trades_total=11721.0, cap_roundtrips=672.0, cost_bps=dv.MEASURED_COST_BPS)
    assert out["edge_per_roundtrip_bps"] == -1.5439
    assert out["edge_per_roundtrip_rises_above_cost"] is False
    assert out["net_at_cap_usd"] < 0.0
    assert out["turnover_reduction_pct"] > 90.0


def test_where_the_edge_is_already_negative_no_count_turns_the_net_positive():
    for edge, gross, med, total in ((-1.5439, -14235.04, 7866.6, 11721.0),
                                    (-1.3081, -6204.83, 8009.82, 5922.0)):
        out = dv.count_cut(gross_edge_bps=edge, gross_net_usd=gross, median_notional_usd=med,
                           trades_total=total, cap_roundtrips=1.0, cost_bps=dv.MEASURED_COST_BPS)
        assert out["net_at_cap_usd"] < 0.0, "an empty book is not a P&L of zero"
        assert out["required_roundtrips"] is None


def test_where_the_edge_is_positive_but_below_cost_the_count_is_the_lever():
    out = dv.count_cut(gross_edge_bps=1.8074, gross_net_usd=1459.98, median_notional_usd=2385.6,
                       trades_total=3386.0, cap_roundtrips=137.93, cost_bps=dv.MEASURED_COST_BPS)
    assert out["required_roundtrips"] is not None
    assert abs(out["net_at_cap_usd"]) < 1.0, "at the required count the net is at break-even"
    below = dv.count_cut(gross_edge_bps=1.8074, gross_net_usd=1459.98, median_notional_usd=2385.6,
                         trades_total=3386.0, cap_roundtrips=100.0, cost_bps=dv.MEASURED_COST_BPS)
    assert below["net_at_cap_usd"] > 0.0


def test_the_count_cut_reaches_a_material_reduction_not_an_approximation():
    record = dv.load_record()
    for entry in record["derivations"]:
        if entry["family"] != "E1-b":
            continue
        assert entry["measurement"]["turnover_reduction_pct"] >= 80.0


def test_the_e1b_derivations_report_that_the_edge_per_round_trip_did_not_rise():
    record = dv.load_record()
    for entry in record["derivations"]:
        if entry["family"] != "E1-b":
            continue
        assert entry["measurement"]["edge_per_roundtrip_rises_above_cost"] is False
        assert entry["measurement"]["edge_per_roundtrip_bps"] < dv.MEASURED_COST_BPS


def test_the_e1b_information_ratio_is_not_measured_and_is_named_as_such():
    record = dv.load_record()
    for entry in record["derivations"]:
        if entry["family"] != "E1-b":
            continue
        assert entry["evidence"]["information_ratio"] is None
        assert "positive_information_ratio" in entry["gate_evidence"]["not_measured"]


# --------------------------------------------------------------------------- E1-c, arithmetic


def _rows_and_benchmark():
    """A hand-built per-year table and benchmark, so the arithmetic is tested without the corpus."""
    per_year = {2000: {"trades": 100.0, "gross_net": -500.0},
                2001: {"trades": 100.0, "gross_net": 300.0},
                2002: {"trades": 100.0, "gross_net": -200.0},
                2003: {"trades": 100.0, "gross_net": 400.0}}
    bh = {2000: 0.10, 2001: -0.05, 2002: 0.02, 2003: 0.08}
    return per_year, bh


def test_the_turnover_cut_scales_the_cost_line_and_holds_the_gross_book_fixed():
    per_year, bh = _rows_and_benchmark()
    full = dv.turnover_cut(per_year, bh, reduction_pct=0.0, median_notional_usd=1000.0)
    cut = dv.turnover_cut(per_year, bh, reduction_pct=90.0, median_notional_usd=1000.0)
    assert cut["cost_total_usd"] < full["cost_total_usd"]
    assert cut["gross_net_total_usd"] == full["gross_net_total_usd"]
    assert abs(cut["cost_total_usd"] - full["cost_total_usd"] * 0.1) < 1e-9


def test_the_turnover_cut_reports_the_resulting_information_ratio_not_only_the_net():
    per_year, bh = _rows_and_benchmark()
    out = dv.turnover_cut(per_year, bh, reduction_pct=90.0, median_notional_usd=1000.0)
    assert out["information_ratio"] is not None
    assert len(out["active_annual_returns"]) == len(per_year)
    assert out["net_total_usd"] is not None


def test_the_turnover_cut_never_reads_a_missing_year_as_a_loss():
    per_year, bh = _rows_and_benchmark()
    bh[2002] = None
    out = dv.turnover_cut(per_year, bh, reduction_pct=50.0, median_notional_usd=1000.0)
    assert len(out["active_annual_returns"]) == 3
    assert out["missing_benchmark_years"] == [2002]


def test_the_turnover_cut_reports_the_smallest_reduction_on_the_declared_grid():
    per_year, bh = _rows_and_benchmark()
    out = dv.turnover_cut(per_year, bh, reduction_pct=90.0, median_notional_usd=1000.0,
                          grid_step_pct=10.0)
    assert "required_reduction_for_positive_ir_pct" in out
    assert out["grid_step_pct"] == 10.0


def test_e1c_reaches_the_stated_reduction_the_record_itself_requires():
    record = dv.load_record()
    a2 = dv.load_a2()
    for entry in record["derivations"]:
        if entry["family"] != "E1-c":
            continue
        bot = entry["cites"][0]
        stated = a2["per_bot"][bot]["required_turnover_reduction_pct"][str(dv.MEASURED_COST_BPS)]
        assert abs(entry["measurement"]["stated_reduction_pct"] - stated) < 1e-9


def test_e1c_reports_the_information_ratio_and_the_gap_to_buy_and_hold():
    record = dv.load_record()
    for entry in record["derivations"]:
        if entry["family"] != "E1-c":
            continue
        assert entry["evidence"]["information_ratio"] is not None
        assert entry["measurement"]["information_ratio_before"] is not None
        assert entry["measurement"]["buyhold_total_return"] is not None


def test_a_lever_that_lifts_the_net_while_the_information_ratio_stays_negative_is_reported():
    """The brief's own warning, pinned: the net and the IR are both reported, always."""
    record = dv.load_record()
    for entry in record["derivations"]:
        if entry["family"] != "E1-c":
            continue
        assert "information_ratio" in entry["evidence"]
        assert "net_total_return" in entry["evidence"]
        assert entry["measurement"]["net_before_usd"] is not None


# --------------------------------------------------------------------------- the cycle + record


def test_the_cycle_registers_every_derivation_as_a_new_declared_trial():
    record = dv.load_record()
    assert record["registry"]["n_trials_after"] == (
        record["registry"]["n_trials_before"] + len(dv.declared_derivations()))


def test_the_cycle_retires_every_failed_derivation_with_its_reason():
    record = dv.load_record()
    for entry in record["derivations"]:
        if entry["gate_evidence"]["gate_passed"]:
            continue
        assert entry["retired"] is True
        assert entry["retirement_reason"]


def test_a_failed_derivation_eliminates_its_region_and_the_ledger_only_grows():
    record = dv.load_record()
    assert record["eliminated_regions"]
    assert record["failure_ledger"]["n_failures_after"] >= record["failure_ledger"]["n_failures_before"]
    assert record["failure_ledger"]["no_delete"] is True


def test_the_record_carries_every_derivations_citation_change_region_and_gate_result():
    record = dv.load_record()
    assert len(record["derivations"]) == len(dv.declared_derivations())
    for entry in record["derivations"]:
        assert entry["cites"]
        assert entry["declared_change"]
        assert entry["parameter_region"]["name"]
        assert entry["parameter_region"]["declared_at"]
        assert entry["gate_evidence"]["checks"]
        assert isinstance(entry["gate_evidence"]["gate_passed"], bool)


def test_the_record_states_what_the_cycle_produced_without_a_performance_claim():
    record = dv.load_record()
    assert record["no_performance_claim"]
    assert record["what_this_does_NOT_claim"]
    assert record["evidence_boundary"]


def test_the_record_names_the_canonical_gate_it_was_measured_under():
    record = dv.load_record()
    assert record["reproduce"]["gate"] == "env -u PYTHONPATH /usr/bin/python3 -m pytest"


def test_the_cycle_applies_the_deflator_with_the_registry_derived_trial_count():
    record = dv.load_record()
    entry = [e for e in record["derivations"] if e["id"] == "yield_curve_two_asset"][0]
    assert entry["measurement"]["n_trials"] == record["registry"]["n_trials_after"]
    assert entry["measurement"]["n_trials_source"] == "registry.n_trials()"


def test_the_module_and_the_record_carry_no_forbidden_promise():
    with open(dv.__file__, encoding="utf-8") as fh:
        source = fh.read().lower()
    for word in _FORBIDDEN:
        assert word not in source, "the module promises %r" % word
    record_text = json.dumps(dv.load_record()).lower()
    for word in _FORBIDDEN:
        assert word not in record_text, "the record promises %r" % word


def test_the_module_computes_no_performance_figure_for_a_withheld_bot():
    """No bot is named as passing: the withheld set is untouched by this unit."""
    record = dv.load_record()
    assert record["withheld"]["bots_withheld"] is True
    passing = [e["id"] for e in record["derivations"]
               if e["gate_evidence"] and e["gate_evidence"]["gate_passed"]]
    assert all(p.startswith("yield_curve") or p.endswith("_cut") for p in passing)


def test_every_region_centre_is_the_records_own_number_not_a_chosen_one():
    """The declared neighbourhoods are recomputed from the record and pinned here."""
    a2 = dv.load_a2()
    for d in dv.declared_derivations():
        if d.family == "E1-c":
            bot = d.cites[0]
            stated = a2["per_bot"][bot]["required_turnover_reduction_pct"][str(dv.MEASURED_COST_BPS)]
            assert abs(d.region.centre["turnover_reduction_pct"] - stated) < 1e-9, (
                "%s declares a reduction the record does not state" % d.id)
        if d.family == "E1-b":
            bot = d.cites[0]
            block = a2["per_bot"][bot]
            cap = dv.MAX_ROUNDTRIPS_PER_YEAR * float(block["years_served"])
            expected = (1.0 - cap / float(block["trades_total"])) * 100.0
            assert abs(d.region.centre["turnover_reduction_pct"] - round(expected, 2)) < 1e-9


def test_the_six_declared_regions_are_distinct_ground():
    """Two derivations on the SAME declared ground with the same cause class would be one trial."""
    seen = []
    for d in dv.declared_derivations():
        for other in seen:
            if d.cause_class != other.cause_class:
                continue
            assert not d.region.intersects(other.region), (
                "%s and %s declare the same ground with the same cause class" % (d.id, other.id))
        seen.append(d)


def test_a_failed_derivation_eliminates_the_cause_class_it_was_admitted_under():
    """M2's repeat is (cause class, region): the admitted class must be eliminated too."""
    record = dv.load_record()
    failures = {f.candidate_id: f for f in dv.derived_failures(record)}
    assert failures
    for entry in record["derivations"]:
        if entry["gate_evidence"]["gate_passed"]:
            continue
        d = dv.derivation(entry["id"])
        assert d.cause_class in failures[entry["id"]].cause_classes


def test_e1a_reproduces_the_cited_records_own_measurement():
    """The harness that measures the derivation is the record's own: the incumbent reading matches."""
    out = dv.measure_two_asset_switch()
    repro = out["reproduces_the_record"]
    assert abs(repro["delta_net_total_return"]) < 1e-9
    assert abs(repro["delta_information_ratio"]) < 1e-9


def test_e1c_reproduces_the_records_own_information_ratio_at_zero_reduction():
    """At a 0% reduction the recomputation IS the record's series, so the ratios are comparable."""
    record = dv.load_record()
    for entry in record["derivations"]:
        if entry["family"] != "E1-c":
            continue
        repro = entry["measurement"]["reproduces_the_record"]
        assert repro["the_records_own_ratio_at_the_measured_cost"] is not None
        assert repro["delta"] is not None
        assert abs(repro["delta"]) < 1e-5, "the derived ratio is not on the record's own axis"


def test_e1c_names_the_years_the_benchmark_did_not_print():
    record = dv.load_record()
    for entry in record["derivations"]:
        if entry["family"] != "E1-c":
            continue
        missing = entry["measurement"]["missing_benchmark_years"]
        assert len(entry["measurement"]["active_annual_returns"]) + len(missing) == len(
            entry["measurement"]["per_year"])


def test_e1c_reports_the_exact_break_even_reduction_beside_the_stated_one():
    record = dv.load_record()
    for entry in record["derivations"]:
        if entry["family"] != "E1-c":
            continue
        m = entry["measurement"]
        if m["exact_break_even_reduction_pct"] is None:
            continue
        assert abs(m["exact_break_even_reduction_pct"] - m["stated_reduction_pct"]) < 0.05, (
            "%s: the stated reduction is not the record's own break-even point" % entry["id"])


def test_the_detector_refuses_every_negative_control_it_was_given():
    """A detector that has never refused is not a detector: the controls must all be refused."""
    record = dv.load_record()
    controls = record["refusals_measured"]
    assert controls
    for control in controls:
        assert control["refused"] is True, (
            "%s was admitted: %s" % (control["what_was_attempted"], control["reason"]))


def test_the_record_states_the_three_families_answers():
    record = dv.load_record()
    answers = record["the_three_answers"]
    assert set(answers) == {"E1-a", "E1-b", "E1-c"}
    for family, block in answers.items():
        assert block["cites"]
        assert block["the_answer"]
        assert block["what_changed"]
        assert isinstance(block["gate_passed"], bool)
    for row in answers["E1-b"]["per_bot"]:
        assert "edge_per_roundtrip_bps" in row
        assert row["gate_passed"] is False
    for row in answers["E1-c"]["per_bot"]:
        assert row["information_ratio"] is not None
        assert row["net_total_usd"] is not None


def test_the_cycle_produced_counts_agree_with_the_derivations_list():
    record = dv.load_record()
    produced = record["the_cycle_produced"]
    entries = record["derivations"]
    assert produced["candidates_declared"] == len(entries)
    assert produced["admitted_by_the_detector"] == sum(
        1 for e in entries if e["detector"]["admitted"])
    assert produced["retired_with_their_reason"] == sum(1 for e in entries if e["retired"])
    assert produced["regions_eliminated"] == len(record["eliminated_regions"])
    assert produced["negative_controls_refused"] == produced["negative_controls_run"]


def test_the_record_is_written_where_the_brief_requires_it():
    assert dv.record_path().endswith(os.path.join("out", "wave_evolve2", "E1.json"))
    assert os.path.exists(dv.record_path())
