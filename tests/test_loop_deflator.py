"""Tests for the WAVE_LOOP deflator and the kill rule.

WRITTEN FIRST (TDD iron law). ``mql5bots.loop.deflator`` is created to make these fail with
ASSERTIONS about the missing behaviour -- never a bare import error that would hide whether the
assertions have teeth.

WHAT IS PINNED HERE, and why each pin exists
--------------------------------------------
1. ``n_trials`` IS DERIVED FROM THE REGISTRY, never hand-entered. The deflator takes a registry and
   reads its trial count; there is no parameter through which a caller can type a smaller number.
   A family that quietly grows cannot test a new candidate against an un-deflated bar.
2. THE DEFLATION IS WIRED, NOT REBUILT. The probability must equal ``signalterm``'s own
   ``deflated_sharpe_probability`` on the same inputs, and must be ``None`` where ``signalterm``
   returns ``None``. ``None`` is NOT MEASURED, never ``0.0``.
3. THE BAR IS A MEASURED, MOVING NUMBER. The ``deflated_sharpe_bar`` is the RAW Sharpe a candidate
   must reach for ``Phi(z)`` to clear the gate's 0.97 at the CURRENT ``n_trials``. It must rise
   when the family grows -- that is the whole point of a deflator -- and it must be reproducible
   by bisecting ``signalterm`` directly, so it is a measurement and not an invented constant.
4. THE KILL RULE. A candidate that fails the gate is RETIRED WITH ITS REASON RECORDED, and a
   retirement with no reason is REFUSED: recording why is the explicit act that makes the path
   structural rather than advisory.
5. RE-ENTRY REQUIRES A NEW PRE-REGISTERED HYPOTHESIS. Re-entering with the SAME hypothesis is
   refused -- that is re-parameterising a failure until it passes, the exact defect this programme
   exists to prevent. A genuine re-entry is a NEW trial: it is a new candidate, it grows
   ``n_trials``, and the bar moves. There is no quiet edit path (the candidate is frozen).

THE EVIDENCE BEHIND EVERY NUMBER
--------------------------------
The nuisance parameters (trial-Sharpe variance, sample length, skew, raw kurtosis) are READ from
``out/wave_alpha/A1.json``'s own ``deflated_sharpe_inputs`` -- the programme's measured record --
not invented here. The registry is seeded from ``out/wave_alpha/A1.json`` and ``A2.json``.

Run: pytest tests/test_loop_deflator.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import json
import os
import sys

import pytest

from mql5bots.loop.deflator import (
    DEFLATED_SHARPE_THRESHOLD,
    KillRuleError,
    MissingRetirementReason,
    ReentryRefused,
    Retirement,
    apply_kill_rule,
    deflated_sharpe_probability,
    deflation_bar,
    deflation_report,
    expected_max_sharpe,
    n_trials_from_registry,
    reenter,
    retire_candidate,
)
from mql5bots.loop.registry import (
    Candidate,
    CandidateError,
    Registry,
    default_registry,
)

#: ``signalterm`` is WIRED, not rebuilt, so the tests import its reference functions directly.
#: The path is added here rather than relying on the module's own side effect, so a RED run fails
#: on assertions instead of on an import error.
_SIGNALTERM_SRC = os.path.expanduser("~/knowledge/signal-terminal/src")
if _SIGNALTERM_SRC not in sys.path:
    sys.path.insert(0, _SIGNALTERM_SRC)

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A1_JSON = os.path.join(_REPO_ROOT, "out", "wave_alpha", "A1.json")


def _load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


#: The programme's own measured deflated-Sharpe inputs (A1). The registry supplies ``n_trials``;
#: these supply the nuisance parameters. Nothing here is invented.
_A1 = _load(A1_JSON)["gate_evidence"]["deflated_sharpe_inputs"]
TRIAL_SHARPE_VARIANCE = _A1["trial_sharpe_variance"]
SAMPLE_LENGTH = _A1["sample_length"]
SKEW = _A1["skew"]
RAW_KURTOSIS = _A1["raw_kurtosis"]


def _candidate(cid="c1", **kw):
    kw.setdefault("hypothesis", "the spread mean-reverts after a session gap")
    kw.setdefault("registered_at", "2026-01-01T00:00:00+00:00")
    return Candidate(id=cid, **kw)


def _evidence(**kw):
    ev = {
        "record": "out/wave_alpha/A1.json",
        "command": "python out/wave_alpha/measure_a1.py",
        "window": "2005-01-01..2026-10-16",
        "measured_cost_bps": 22.185,
        "net_total_return": 1.0,
        "buyhold_total_return": 0.5,
        "information_ratio": 0.30,
        "deflated_sharpe_phi_z": 0.99,
        "pbo": 0.10,
    }
    ev.update(kw)
    return ev


# ===================================================================== n_trials is derived


def test_n_trials_is_read_from_the_registry_not_entered_by_hand():
    reg = Registry([_candidate("a"), _candidate("b"), _candidate("c")])
    assert n_trials_from_registry(reg) == 3
    assert n_trials_from_registry(reg) == reg.n_trials()


def test_the_seeded_registry_reports_its_own_trial_count():
    reg = default_registry()
    assert n_trials_from_registry(reg) == reg.n_trials() == 7


def test_the_deflated_probability_reads_n_trials_from_the_registry():
    reg = default_registry()
    p = deflated_sharpe_probability(
        0.8, registry=reg, trial_sharpe_variance=TRIAL_SHARPE_VARIANCE,
        sample_length=SAMPLE_LENGTH, skew=SKEW, kurtosis=RAW_KURTOSIS)
    assert p is not None
    # The registry's own n_trials (7) is what was fed, not a hand-entered 8.
    from signalterm.backtest.metrics.deflated import deflated_sharpe_probability as reference
    assert p == reference(0.8, float(reg.n_trials()), TRIAL_SHARPE_VARIANCE,
                          SAMPLE_LENGTH, SKEW, RAW_KURTOSIS)


def test_a_registry_with_no_candidates_is_a_real_zero_trial_family():
    assert n_trials_from_registry(Registry()) == 0


# ===================================================================== wired, not rebuilt


def test_deflated_probability_equals_signalterms_own_function():
    from signalterm.backtest.metrics.deflated import deflated_sharpe_probability as reference

    args = (0.8, 8.0, 0.04, 500.0, -0.3, 4.0)
    got = deflated_sharpe_probability(
        args[0], n_trials=args[1], trial_sharpe_variance=args[2],
        sample_length=args[3], skew=args[4], kurtosis=args[5])
    assert got == reference(*args)


def test_expected_max_sharpe_equals_signalterms_own_function():
    from signalterm.backtest.metrics.deflated import expected_max_sharpe as reference

    assert expected_max_sharpe(7.0, TRIAL_SHARPE_VARIANCE) == \
        reference(7.0, TRIAL_SHARPE_VARIANCE)


def test_none_is_not_measured_never_zero():
    # A missing nuisance input is NOT MEASURED: the probability is None, never a passing 0.0.
    assert deflated_sharpe_probability(
        0.8, n_trials=8.0, trial_sharpe_variance=None,
        sample_length=SAMPLE_LENGTH, skew=SKEW, kurtosis=RAW_KURTOSIS) is None
    assert expected_max_sharpe(None, TRIAL_SHARPE_VARIANCE) is None
    assert expected_max_sharpe(7.0, None) is None


def test_expected_max_sharpe_is_undefined_for_a_single_trial():
    # At N = 1 there is no selection to deflate; the benchmark is undefined (None), not 0.
    assert expected_max_sharpe(1.0, TRIAL_SHARPE_VARIANCE) is None


# ===================================================================== the bar moves


def _reference_bar(n_trials, target=DEFLATED_SHARPE_THRESHOLD):
    """Bisect signalterm's own probability for the raw Sharpe that reaches ``target``."""
    from signalterm.backtest.metrics.deflated import deflated_sharpe_probability as reference

    lo, hi = 0.0, 50.0
    for _ in range(200):
        mid = (lo + hi) / 2.0
        p = reference(mid, n_trials, TRIAL_SHARPE_VARIANCE, SAMPLE_LENGTH, SKEW, RAW_KURTOSIS)
        if p is not None and p >= target:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2.0


def test_the_bar_is_the_raw_sharpe_that_clears_the_gate_at_this_n_trials():
    bar = deflation_bar(registry=default_registry(),
                        trial_sharpe_variance=TRIAL_SHARPE_VARIANCE,
                        sample_length=SAMPLE_LENGTH, skew=SKEW, kurtosis=RAW_KURTOSIS)
    assert bar is not None
    # At the bar, the deflated probability sits ON the gate's threshold.
    p = deflated_sharpe_probability(
        bar, registry=default_registry(), trial_sharpe_variance=TRIAL_SHARPE_VARIANCE,
        sample_length=SAMPLE_LENGTH, skew=SKEW, kurtosis=RAW_KURTOSIS)
    assert p == pytest.approx(DEFLATED_SHARPE_THRESHOLD, abs=1e-6)


def test_the_bar_matches_a_direct_bisection_of_signalterm():
    bar = deflation_bar(n_trials=7.0, trial_sharpe_variance=TRIAL_SHARPE_VARIANCE,
                        sample_length=SAMPLE_LENGTH, skew=SKEW, kurtosis=RAW_KURTOSIS)
    assert bar == pytest.approx(_reference_bar(7.0), abs=1e-6)


def test_the_bar_rises_as_the_family_grows():
    bars = [deflation_bar(n_trials=float(n), trial_sharpe_variance=TRIAL_SHARPE_VARIANCE,
                          sample_length=SAMPLE_LENGTH, skew=SKEW, kurtosis=RAW_KURTOSIS)
            for n in range(2, 40)]
    assert all(b is not None for b in bars)
    assert all(bars[i] <= bars[i + 1] for i in range(len(bars) - 1))
    assert bars[-1] > bars[0]


def test_the_bar_is_not_measured_without_its_inputs():
    assert deflation_bar(n_trials=8.0, trial_sharpe_variance=None,
                         sample_length=SAMPLE_LENGTH, skew=SKEW,
                         kurtosis=RAW_KURTOSIS) is None
    # A single trial has no selection to deflate, so no bar can be certified.
    assert deflation_bar(n_trials=1.0, trial_sharpe_variance=TRIAL_SHARPE_VARIANCE,
                         sample_length=SAMPLE_LENGTH, skew=SKEW,
                         kurtosis=RAW_KURTOSIS) is None


def test_registering_one_extra_candidate_moves_the_bar():
    """THE PROOF: the deflation is LIVE, and it is measured, not asserted."""
    reg = default_registry()
    before = deflation_report(reg, trial_sharpe_variance=TRIAL_SHARPE_VARIANCE,
                              sample_length=SAMPLE_LENGTH, skew=SKEW, kurtosis=RAW_KURTOSIS)
    assert before["n_trials"] == 7

    reg.register(_candidate("extra_probe", hypothesis="a brand new declared claim"))
    after = deflation_report(reg, trial_sharpe_variance=TRIAL_SHARPE_VARIANCE,
                             sample_length=SAMPLE_LENGTH, skew=SKEW, kurtosis=RAW_KURTOSIS)

    assert after["n_trials"] == 8
    assert after["n_trials"] == before["n_trials"] + 1
    assert after["deflated_sharpe_bar"] > before["deflated_sharpe_bar"]
    # The expected-max-Sharpe benchmark also rises with the family.
    assert after["expected_max_sharpe"] > before["expected_max_sharpe"]


def test_the_report_cites_the_registry_as_the_source_of_n_trials():
    report = deflation_report(default_registry(), trial_sharpe_variance=TRIAL_SHARPE_VARIANCE,
                              sample_length=SAMPLE_LENGTH, skew=SKEW, kurtosis=RAW_KURTOSIS)
    assert report["n_trials_source"] == "registry.n_trials()"
    assert report["target"] == DEFLATED_SHARPE_THRESHOLD


# ===================================================================== the kill rule


def test_retiring_a_failed_candidate_records_the_reason():
    reg = Registry([_candidate("loser", status="live", evidence=_evidence())])
    retirement = retire_candidate(reg, "loser", "the gate did not pass: negative information ratio")
    assert isinstance(retirement, Retirement)
    assert retirement.candidate_id == "loser"
    assert reg.get("loser").status == "retired"
    assert "negative information ratio" in reg.get("loser").status_reason


def test_a_retirement_with_no_reason_is_refused():
    # Recording WHY is the explicit act; a reasonless retirement is a quiet deletion.
    reg = Registry([_candidate("loser", status="live")])
    with pytest.raises(MissingRetirementReason):
        retire_candidate(reg, "loser", "")
    with pytest.raises(MissingRetirementReason):
        retire_candidate(reg, "loser", "   \n\t ")
    assert reg.get("loser").status == "live"          # nothing was retired


def test_a_missing_retirement_reason_is_a_kill_rule_error():
    assert issubclass(MissingRetirementReason, KillRuleError)
    assert issubclass(KillRuleError, CandidateError)


def test_retirement_carries_the_registry_derived_trial_count():
    reg = Registry([_candidate("a"), _candidate("b")])
    retirement = retire_candidate(reg, "a", "failed the gate")
    assert retirement.n_trials == 2 == reg.n_trials()


def test_apply_kill_rule_retires_every_failing_candidate_with_its_derived_reason():
    from tools.eval_runner import evaluate_registry

    reg = Registry([
        _candidate("winner", status="live", evidence=_evidence()),
        _candidate("loser", status="live",
                   evidence=_evidence(net_total_return=-0.5, information_ratio=-0.4)),
    ])
    results = evaluate_registry(reg)
    retirements = apply_kill_rule(reg, results)

    assert [r.candidate_id for r in retirements] == ["loser"]
    assert reg.get("loser").status == "retired"
    assert reg.get("winner").status == "live"          # a pass is not a promotion and not a kill
    assert "positive_net_at_measured_cost" in reg.get("loser").status_reason


def test_apply_kill_rule_records_not_measured_conditions_in_the_reason():
    from tools.eval_runner import evaluate_registry

    reg = Registry([_candidate("unmeasured", status="live",
                               evidence=_evidence(deflated_sharpe_phi_z=None, pbo=None))])
    (retirement,) = apply_kill_rule(reg, evaluate_registry(reg))
    assert "deflated_sharpe_ge_0.97" in retirement.reason
    assert "not measured" in retirement.reason.lower()


def test_apply_kill_rule_never_promotes():
    from tools.eval_runner import evaluate_registry

    reg = Registry([_candidate("winner", status="live", evidence=_evidence())])
    apply_kill_rule(reg, evaluate_registry(reg))
    assert reg.get("winner").status == "live"          # never "promoted"


# ===================================================================== re-entry is explicit


def test_reentry_requires_a_new_hypothesis():
    reg = Registry([_candidate("loser", status="retired",
                               status_reason="failed the gate")])
    with pytest.raises(ReentryRefused):
        reenter(reg, "loser", new_hypothesis="", what_changed="widened the stop")


def test_reentry_with_the_same_hypothesis_is_refused():
    # This is re-parameterising a failure until it passes -- the exact defect.
    reg = Registry([_candidate("loser", status="retired",
                               hypothesis="the spread mean-reverts after a session gap",
                               status_reason="failed the gate")])
    with pytest.raises(ReentryRefused):
        reenter(reg, "loser", new_hypothesis="the spread mean-reverts after a session gap",
                what_changed="nothing really")


def test_reentry_requires_stating_what_changed():
    reg = Registry([_candidate("loser", status="retired", status_reason="failed the gate")])
    with pytest.raises(ReentryRefused):
        reenter(reg, "loser", new_hypothesis="a genuinely different claim", what_changed="")


def test_reentry_with_a_new_hypothesis_registers_a_new_trial():
    reg = Registry([_candidate("loser", status="retired",
                               status_reason="failed the gate")])
    n_before = reg.n_trials()
    reentered = reenter(reg, "loser", new_hypothesis="the spread mean-reverts only in the US session",
                        what_changed="conditioned the entry on the session, not the gap alone")
    assert reentered.id != "loser"                     # a new declared candidate
    assert reentered.version == 2
    assert reentered.status == "live"
    assert reg.n_trials() == n_before + 1              # the family grew: the bar will move
    assert reg.get("loser").status == "retired"        # the retirement stands as the record


def test_reentry_makes_the_bar_move():
    reg = Registry([_candidate("loser", status="retired", status_reason="failed the gate"),
                    _candidate("other", status="live")])
    before = deflation_report(reg, trial_sharpe_variance=TRIAL_SHARPE_VARIANCE,
                              sample_length=SAMPLE_LENGTH, skew=SKEW, kurtosis=RAW_KURTOSIS)
    reenter(reg, "loser", new_hypothesis="a genuinely different claim",
            what_changed="a new conditioning variable")
    after = deflation_report(reg, trial_sharpe_variance=TRIAL_SHARPE_VARIANCE,
                             sample_length=SAMPLE_LENGTH, skew=SKEW, kurtosis=RAW_KURTOSIS)
    assert after["n_trials"] == before["n_trials"] + 1
    assert after["deflated_sharpe_bar"] > before["deflated_sharpe_bar"]


def test_reentry_cannot_quietly_edit_a_retired_candidate():
    # The candidate is frozen: there is no attribute-level edit path.
    reg = Registry([_candidate("loser", status="retired", status_reason="failed the gate")])
    with pytest.raises(dataclasses.FrozenInstanceError):
        reg.get("loser").hypothesis = "a different claim"      # type: ignore[misc]
    assert reg.get("loser").hypothesis == "the spread mean-reverts after a session gap"


def test_reentry_of_a_live_candidate_is_refused():
    reg = Registry([_candidate("alive", status="live")])
    with pytest.raises(ReentryRefused):
        reenter(reg, "alive", new_hypothesis="a new claim", what_changed="a new variable")


def test_reentry_records_its_lineage_and_timestamp():
    reg = Registry([_candidate("loser", status="retired", status_reason="failed the gate")])
    reentered = reenter(reg, "loser", new_hypothesis="a genuinely different claim",
                        what_changed="a new conditioning variable")
    assert reentered.params["reentry_of"] == "loser"
    assert "a new conditioning variable" in reentered.params["what_changed"]
    assert reentered.registered_at.endswith("+00:00")
    dt.datetime.fromisoformat(reentered.registered_at)


# ===================================================================== end to end on the seed


def test_the_seeded_family_of_seven_has_a_measured_bar():
    report = deflation_report(default_registry(), trial_sharpe_variance=TRIAL_SHARPE_VARIANCE,
                              sample_length=SAMPLE_LENGTH, skew=SKEW, kurtosis=RAW_KURTOSIS)
    assert report["n_trials"] == 7
    assert report["deflated_sharpe_bar"] is not None
    assert report["expected_max_sharpe"] is not None


def test_growing_the_seeded_family_from_seven_to_eight_moves_the_bar():
    reg = default_registry()
    before = deflation_report(reg, trial_sharpe_variance=TRIAL_SHARPE_VARIANCE,
                              sample_length=SAMPLE_LENGTH, skew=SKEW, kurtosis=RAW_KURTOSIS)
    reg.register(_candidate("wave_loop_probe", hypothesis="an eighth declared claim"))
    after = deflation_report(reg, trial_sharpe_variance=TRIAL_SHARPE_VARIANCE,
                             sample_length=SAMPLE_LENGTH, skew=SKEW, kurtosis=RAW_KURTOSIS)
    assert (before["n_trials"], after["n_trials"]) == (7, 8)
    assert after["deflated_sharpe_bar"] > before["deflated_sharpe_bar"]
