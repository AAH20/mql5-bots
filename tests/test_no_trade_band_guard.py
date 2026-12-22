"""WAVE_INTEGRITY unit F3 -- the two NAMING defects in the no-trade band, pinned BEFORE they are fixed.

WRITTEN FIRST. Every test below is an ASSERTION about behaviour the module does not yet have; the
first run fails with ASSERTION failures, never with an import error.

THE RULE BEING APPLIED (``strategy-backtesting``, "a guard must validate the construct its NAME
claims"): **a guard whose name is false is worse than no guard, because it certifies the defect.**
Two constructs in ``mql5bots.shape.no_trade_band`` had names their values had stopped honouring:

  F-1  THE REPEAT GUARD DECLARED A FROZEN CAUSE CLASS. ``CAUSE_CLASS`` was pinned to
       ``deflated_sharpe_insufficient`` at declaration time, and that class was derivable from the
       cited record only while its recorded gate failed that check. While the cited record stood
       corrected, its gate reported NO failing check and the class its retirement actually carried
       was ``information_ratio_insufficient`` -- so the guard's value named a class no recorded
       failure carried, and a repeat of the band's own ground was ADMITTED (measured). The class must
       be DERIVED from what the detector actually holds on that ground: a pinned literal is correct
       for exactly ONE state of the cited record, and silently wrong for every other, so the tests
       below drive the derivation from detectors built to carry each state rather than from whatever
       the record happens to say today.

  F-2  A KEY NAMED ``as_recorded`` THAT HELD THE CORRECTED READING. ``defect_demonstration()`` and
       ``s2_corrected_reading()`` filled their ``*_as_recorded`` slots from the LIVE engine, so once
       the engine was corrected those slots returned the CORRECTED readings under names that promise
       the RECORDED ones. The minimal demonstration came to show 1.0 against 1.0 where it exists to
       show 3.0 against 1.0, and a reader seeing ``as_recorded`` could not tell it was not the
       recorded value. A key named ``as_recorded`` holds the RECORDED reading; the live engine's own
       readings travel under names that say they are the live engine's.

BOTH DIRECTIONS OF F-1 ARE MEASURED HERE. A guard that has never refused is not a guard, and a guard
that refuses everything is not one either: a genuine repeat of the band's own ground IS refused, and
a declaration on ground the band does not occupy is NOT.

The panels below are FIXTURES: they test the machinery and say nothing about a market. Nothing here
promotes anything, the 14 bots stay withheld, and no performance claim is made or implied.
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import random
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (os.path.join(ROOT, "src"), ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from mql5bots.loop import repeat_detector as rd          # noqa: E402
from mql5bots.shape import cross_sectional as xs         # noqa: E402
from mql5bots.shape import no_trade_band as nt           # noqa: E402

MODULE_PATH = os.path.join(ROOT, "src", "mql5bots", "shape", "no_trade_band.py")


# --------------------------------------------------------------------------- helpers

def _module_source():
    with open(MODULE_PATH, encoding="utf-8") as handle:
        return handle.read()


def _dates(n):
    d0 = _dt.date(2020, 1, 1)
    return [(d0 + _dt.timedelta(days=i)).isoformat() for i in range(n)]


def _fixture_panel(n_symbols=24, n_sessions=420, seed=20261018):
    """A SEEDED synthetic panel -- a test of the MACHINERY, never a market."""
    rng = random.Random(seed)
    dates = _dates(n_sessions)
    panel = {}
    for k in range(n_symbols):
        price = 100.0 + rng.random() * 20.0
        drift = (rng.random() - 0.5) * 0.001
        closes = []
        for _ in range(n_sessions):
            price *= (1.0 + drift + (rng.random() - 0.5) * 0.02)
            closes.append(price)
        panel["S%02d" % k] = {dates[i]: closes[i] for i in range(n_sessions)}
    return panel, dates


def _held_classes(detector):
    """The cause classes the DETECTOR holds on THIS candidate's declared ground.

    Read from the detector rather than from a module constant, because the class a retired failure
    carries is a property of THAT FAILURE: deriving it here is what keeps these tests about the
    guard's behaviour rather than about today's value of one literal.
    """
    region = nt.declared_region()
    held = set()
    for failure in detector.failures():
        if failure.parameter_region.intersects(region):
            held.update(failure.cause_classes)
    return held


def _unrelated_region():
    """A declared region that shares NO axis with the band's own -- ground it does not occupy."""
    return rd.ParameterRegion(
        name="control_ground_the_band_does_not_occupy",
        centre={"momentum_window": 12.0}, half_width={"momentum_window": 1.0},
        declared_at=nt.BAND_DECLARED_AT)


# --------------------------------------------------------------------------- F-1: the derived class

def test_the_class_the_guard_declares_is_one_the_detector_actually_holds_on_this_ground():
    """F-1. A declared class no recorded failure carries can never refuse a repeat of that ground."""
    detector, _ = nt.build_detector()
    held = _held_classes(detector)
    assert held, "the detector must hold at least one retirement on this candidate's ground"
    declaration = nt.candidate_declaration()
    assert declaration.cause_class in held, (
        "the guard declares cause class %r, which NO failure occupying this ground carries (%s): "
        "a repeat of this ground is then admitted, so the guard refuses nothing while still "
        "reading as a guard" % (declaration.cause_class, sorted(held)))


def test_the_module_pins_no_frozen_cause_class_literal():
    """F-1. The class is DERIVED. A module-level frozen constant is the defect, not the fix."""
    assert not hasattr(nt, "CAUSE_CLASS"), (
        "a module-level CAUSE_CLASS constant is a frozen literal: it stops matching the moment the "
        "record it was derived from changes, and the guard then refuses nothing while still "
        "reading as a guard")


def test_the_module_derives_the_class_set_from_the_detector():
    """F-1. The derivation must exist and must agree with what the detector actually holds."""
    derive = getattr(nt, "ground_cause_classes", None)
    assert derive is not None, (
        "the module must expose the DERIVED class set (ground_cause_classes) so the guard's value "
        "is read from the detector rather than typed in")
    detector, _ = nt.build_detector()
    assert set(derive(detector=detector)) == _held_classes(detector)


# --------------------------------------------------------------------------- F-1: both directions

def test_a_repeat_of_the_bands_own_ground_is_refused_on_the_class_the_guard_declares():
    """Direction 1: a GENUINE repeat of the band's own ground IS refused."""
    detector, _ = nt.build_detector()
    declaration = nt.candidate_declaration()
    repeat = rd.CandidateDeclaration(
        candidate_id="control_repeat_of_the_bands_own_ground", hypothesis=nt.HYPOTHESIS,
        cause_class=declaration.cause_class, parameter_region=nt.declared_region(),
        addresses=(), declared_change="")
    verdict = detector.check_candidate(repeat, evaluated_at=nt.EVALUATED_AT)
    assert verdict.admitted is False, verdict.reason
    assert verdict.kind == "repeat_refused"
    assert nt.S2_CANDIDATE_ID in verdict.matched_failures, verdict.matched_failures


def test_every_class_the_detector_holds_on_this_ground_refuses_a_repeat_of_it():
    """More to match on, never less: the guard matches EVERY class the ground carries."""
    detector, _ = nt.build_detector()
    held = sorted(_held_classes(detector))
    assert held
    for cause_class in held:
        repeat = rd.CandidateDeclaration(
            candidate_id="control_repeat_of_the_bands_own_ground", hypothesis=nt.HYPOTHESIS,
            cause_class=cause_class, parameter_region=nt.declared_region(),
            addresses=(), declared_change="")
        verdict = detector.check_candidate(repeat, evaluated_at=nt.EVALUATED_AT)
        assert verdict.admitted is False, cause_class
        assert verdict.kind == "repeat_refused", cause_class


def test_the_guard_does_not_fire_on_ground_the_candidate_does_not_occupy():
    """Direction 2: a guard that refuses everything is not a guard either.

    The SAME class that IS refused in the band's own region (the test above) is NOT refused on a
    region that shares no ground with any retired failure, so the refusal is region-sensitive
    rather than a blanket refusal on the class alone.
    """
    detector, _ = nt.build_detector()
    declaration = nt.candidate_declaration()
    elsewhere = _unrelated_region()
    assert elsewhere.intersects(nt.declared_region()) is False, (
        "the control region must share no ground with the band's own region")
    fresh = rd.CandidateDeclaration(
        candidate_id="control_ground_the_band_does_not_occupy", hypothesis=nt.HYPOTHESIS,
        cause_class=declaration.cause_class, parameter_region=elsewhere,
        addresses=(), declared_change="")
    verdict = detector.check_candidate(fresh, evaluated_at=nt.EVALUATED_AT)
    assert verdict.admitted is True, verdict.reason
    assert verdict.kind == "admission"


# --------------------------------------------------------------------------- F-1: the derivation

def test_the_guards_class_follows_the_detector_rather_than_a_fixed_value():
    """The class is DERIVED. A control retirement carrying a class this module never pinned must
    move the guard's value -- a frozen literal cannot follow it."""
    derive_classes = getattr(nt, "ground_cause_classes", None)
    derive_one = getattr(nt, "declared_cause_class", None)
    assert derive_classes is not None, "the module must derive the held class set"
    assert derive_one is not None, "the module must derive its declared cause class"
    region = nt.declared_region()
    control = rd.RetiredFailure(
        candidate_id="control_retirement_carrying_a_class_this_module_never_pinned",
        cause_classes=("cost_exceeds_edge",), parameter_region=region,
        diagnosis="a control retirement carrying a class this module never pinned",
        record="control", retired_at=nt.BAND_DECLARED_AT)
    detector = rd.RepeatDetector([control])
    assert set(derive_classes(detector=detector)) == {"cost_exceeds_edge"}
    assert derive_one(detector=detector) == "cost_exceeds_edge"
    repeat = rd.CandidateDeclaration(
        candidate_id="control_repeat_on_that_ground", hypothesis=nt.HYPOTHESIS,
        cause_class="cost_exceeds_edge", parameter_region=region, addresses=(),
        declared_change="")
    verdict = detector.check_candidate(repeat, evaluated_at=nt.EVALUATED_AT)
    assert verdict.admitted is False
    assert verdict.kind == "repeat_refused"


def test_the_guard_refuses_a_repeat_in_the_state_where_the_pinned_class_no_longer_exists():
    """THE MEASURED FAILURE, reproduced from its cause rather than from today's record.

    While the cited record stood corrected its gate reported NO failing check, so its retirement
    carried ``information_ratio_insufficient`` alone. The class this module used to pin was carried
    by nothing in that state, and a repeat declaring it was ADMITTED. The DERIVED value names a class
    that state DOES carry, so the same repeat is REFUSED.
    """
    region = nt.declared_region()
    derive_one = getattr(nt, "declared_cause_class", None)
    assert derive_one is not None, "the module must derive its declared cause class"
    corrected_era = rd.RetiredFailure(
        candidate_id="control_retirement_carrying_only_the_corrected_era_class",
        cause_classes=("information_ratio_insufficient",), parameter_region=region,
        diagnosis="the corrected-era retirement", record="control", retired_at=nt.BAND_DECLARED_AT)
    detector = rd.RepeatDetector([corrected_era])
    stale = rd.CandidateDeclaration(
        candidate_id="control_repeat_declaring_the_pinned_class", hypothesis=nt.HYPOTHESIS,
        cause_class="deflated_sharpe_insufficient", parameter_region=region, addresses=(),
        declared_change="")
    stale_verdict = detector.check_candidate(stale, evaluated_at=nt.EVALUATED_AT)
    assert stale_verdict.admitted is True, (
        "the pinned class is not carried by that state, so declaring it refuses nothing -- this is "
        "the defect the derivation removes")
    derived = derive_one(detector=detector)
    assert derived == "information_ratio_insufficient"
    refused = rd.CandidateDeclaration(
        candidate_id="control_repeat_declaring_the_derived_class", hypothesis=nt.HYPOTHESIS,
        cause_class=derived, parameter_region=region, addresses=(), declared_change="")
    verdict = detector.check_candidate(refused, evaluated_at=nt.EVALUATED_AT)
    assert verdict.admitted is False
    assert verdict.kind == "repeat_refused"


# --------------------------------------------------------------------------- F-1: in the record

def test_the_record_reports_the_derived_class_and_the_refusals_it_measured():
    """The record is the deliverable, so BOTH directions must be in it, measured."""
    panel, _ = _fixture_panel()
    record = nt.run_v2(prices=panel, evaluated_at=nt.EVALUATED_AT)
    block = record["detector"]
    assert block["cause_class_is_derived"] is True
    held = set(block["classes_the_detector_holds_on_this_ground"])
    assert held, "the record must name the classes the detector holds on this ground"
    assert block["declared_cause_class"] in held
    controls = record["refusals_measured"]
    refused = [c for c in controls if c["what_was_attempted"].startswith("a repeat")]
    assert refused, "the record must carry the refusal direction it measured"
    assert all(c["refused"] is True for c in refused), (
        "every class the ground carries must refuse a repeat of it: %s"
        % [(c["candidate_id"], c["outcome"]) for c in refused])
    not_fired = [c for c in controls if c["what_was_attempted"].startswith("ground the band")]
    assert not_fired, "the record must carry the direction that must NOT fire"
    assert all(c["refused"] is False for c in not_fired), (
        "the guard must not fire on ground the candidate does not occupy")


# --------------------------------------------------------------------------- F-2: the recorded read

def test_the_minimal_demonstration_reports_the_recorded_read_above_the_corrected_one():
    """F-2. The demonstration exists to show the defect, so its ``as_recorded`` slot is the
    RECORDED read -- one full gross-1.0 rebuild per rebalance -- not the corrected one.

    With a constant ranking the traded notional after the build is ZERO, so a recorded total ABOVE
    the single build is the defect and nothing else.
    """
    demonstration = nt.defect_demonstration()
    recorded = demonstration["turnover_total_as_recorded"]
    corrected = demonstration["turnover_total_with_the_previous_weights_held"]
    assert demonstration["rebalances"] == 3
    assert recorded > corrected, (
        "the slot named 'as_recorded' reads %r and the corrected reading is %r: a key named "
        "'as_recorded' must hold the RECORDED read, which is the defect this demonstration exists "
        "to name" % (recorded, corrected))
    assert recorded == pytest.approx(demonstration["rebalances"] * 1.0)
    assert corrected == pytest.approx(1.0)


def test_the_minimal_demonstration_names_the_live_engines_own_total():
    """F-2. The engine in the tree no longer charges the recorded read, so its own total travels
    under a key that says it is the live engine's."""
    demonstration = nt.defect_demonstration()
    assert "turnover_total_of_the_live_engine" in demonstration, (
        "the live engine's own turnover must be published under a key that names it as the engine's "
        "reading, not under 'as_recorded'")
    assert demonstration["turnover_total_of_the_live_engine"] == pytest.approx(
        demonstration["turnover_total_with_the_previous_weights_held"])


def test_the_recorded_slots_hold_the_recorded_read_and_the_engines_are_named_for_the_engine():
    """F-2, on the real corpus: every ``as_recorded`` slot holds the RECORDED reading, and the live
    engine's own readings are published under names that say so. The two are NOT the same quantity,
    which is exactly what the collapsed pair could no longer show."""
    panel = xs.load_universe()
    measured = nt.s2_corrected_reading(panel)
    rate = nt.COST_BPS / 1e4

    assert measured.get("as_recorded_is"), (
        "the 'as_recorded' slots must say WHAT the recorded reading is and where it comes from")

    recorded = measured["turnover_total_as_recorded"]
    corrected = measured["turnover_total_with_the_previous_weights_held"]
    assert recorded > corrected, (
        "the recorded read charges a rebuild per rebalance holding a book; the corrected one charges "
        "the traded notional -- so the recorded total must be strictly above it")
    assert measured["cost_drag_as_recorded"] == pytest.approx(rate * recorded)
    assert measured["cost_drag_as_recorded"] > measured["cost_drag_of_the_live_engine"]

    # the recorded read is the DEFECTIVE one: its cost line sits above the corrected line, and its
    # Sharpe below it. Both are reported; neither is hidden.
    assert measured["annualized_sharpe_as_recorded"] < measured[
        "annualized_sharpe_with_the_previous_weights_held"]

    # and the live engine's own readings are the corrected ones, under keys that say so
    assert measured["cost_drag_of_the_live_engine"] == pytest.approx(
        measured["cost_drag_with_the_previous_weights_held"])
    assert measured["turnover_total_of_the_live_engine"] == pytest.approx(corrected)


def test_the_recorded_read_reproduces_the_figures_the_superseded_record_carried():
    """F-2, the strongest form: the reconstructed recorded read IS the recorded reading.

    The record ``out/wave_sharpe/V2.json`` on disk was written BEFORE the turnover read was
    corrected, and it carries the readings the recorded read produced. The reconstruction of that
    read must reproduce them -- which is what makes ``as_recorded`` a name a reader can trust.
    """
    superseded_path = os.path.join(ROOT, "out", "wave_sharpe", "V2.json")
    if not os.path.exists(superseded_path):
        pytest.skip("the superseded V2 record is not on disk: the reproduction is NOT MEASURED here")

    with open(superseded_path, encoding="utf-8") as handle:
        superseded = json.load(handle)
    carried = superseded["the_before_figure_has_a_measured_defect"]["what_was_measured"]
    panel = xs.load_universe()
    measured = nt.s2_corrected_reading(panel)
    for key in ("turnover_total_as_recorded", "cost_drag_as_recorded", "net_total_return_as_recorded",
                "annualized_sharpe_as_recorded", "information_ratio_as_recorded"):
        assert measured[key] == pytest.approx(carried[key]), (
            "%s: the reconstructed recorded read must reproduce the figure the superseded record "
            "carried (%r vs %r)" % (key, measured[key], carried[key]))
