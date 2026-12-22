"""TDD contract for the bot-fix wave — the re-spec RECORD.

WHY THIS EXISTS
---------------
Every bot in this programme is a measured loser, and the defect that would "fix" them is the one
this programme exists to prevent: selecting the rule that looks best on the same window it is
evaluated on. A re-spec is therefore only admissible if it is PRE-REGISTERED — the rule is frozen
in writing BEFORE the test window is read, once.

This module makes that structural rather than a promise: the API cannot return a test-window
result for a rule that was not frozen first, and the test window may not overlap the development
window. A `None` result means NOT MEASURED, never 0.0.
"""
from __future__ import annotations

import pytest

from harness.fix_contract import (
    AlreadyPreRegistered,
    NotPreRegistered,
    ReSpec,
    WindowOverlap,
)

DEV = ("2010-01-01", "2020-10-13")
TEST = ("2020-10-14", "2026-10-13")


def test_a_respec_cannot_read_its_test_window_before_pre_registering():
    """The banned defect, made impossible: no frozen rule, no test result."""
    r = ReSpec(bot_id="C5", dev=DEV, test=TEST)
    assert r.is_pre_registered() is False
    with pytest.raises(NotPreRegistered):
        r.test_result()


def test_pre_registering_freezes_the_rule_and_cannot_be_repeated():
    r = ReSpec(bot_id="C5", dev=DEV, test=TEST)
    r.pre_register(rule="long/flat, 200d trend filter, no short leg", params={"lookback": 200})
    assert r.is_pre_registered() is True
    with pytest.raises(AlreadyPreRegistered):
        r.pre_register(rule="something better", params={"lookback": 50})


def test_a_test_window_overlapping_the_dev_window_is_refused():
    with pytest.raises(WindowOverlap):
        ReSpec(bot_id="X", dev=("2010-01-01", "2020-10-13"), test=("2019-01-01", "2026-01-01"))


def test_an_unmeasured_result_stays_none_and_is_never_coerced_to_zero():
    r = ReSpec(bot_id="X", dev=DEV, test=TEST)
    r.pre_register(rule="r", params={})
    r.record_test(total_return=None, sharpe=None, gate_passed=None)
    got = r.test_result()
    assert got.total_return is None and got.sharpe is None and got.gate_passed is None


def test_the_verdict_is_derived_from_the_measurements_not_declared():
    """A re-spec that fails out-of-sample must NOT be able to claim success."""
    r = ReSpec(bot_id="X", dev=DEV, test=TEST)
    r.pre_register(rule="r", params={})
    r.record_dev(total_return=0.30, sharpe=0.9, gate_passed=True)
    r.record_test(total_return=-0.05, sharpe=-0.1, gate_passed=False)
    assert r.verdict() == "still-losing"

    ok = ReSpec(bot_id="Y", dev=DEV, test=TEST)
    ok.pre_register(rule="r", params={})
    ok.record_dev(total_return=0.30, sharpe=0.9, gate_passed=True)
    ok.record_baseline_test(total_return=0.10, sharpe=0.2, gate_passed=False)
    ok.record_test(total_return=0.25, sharpe=0.8, gate_passed=True)
    assert ok.verdict() == "fixed"

    part = ReSpec(bot_id="Z", dev=DEV, test=TEST)
    part.pre_register(rule="r", params={})
    part.record_dev(total_return=0.30, sharpe=0.9, gate_passed=True)
    part.record_test(total_return=0.10, sharpe=0.3, gate_passed=False)
    assert part.verdict() == "improved-not-passing"


# ---------------------------------------------------------------------------------------------
# Two defects in this contract, found by units D1, D4 and D5 while the wave ran. Both are FIXED
# here. They are recorded as tests because each one silently mislabelled a real result.
# ---------------------------------------------------------------------------------------------

def test_verdict_on_a_never_pre_registered_record_is_not_measured_not_an_exception():
    """D1/D4: `verdict()` RAISED `NotPreRegistered` on an un-frozen record, so the brief's
    'if NOTHING separates, report not-fixable-this-way' branch had no derivable verdict at all.
    An un-frozen record has no result; that is `not-measured`, not an exception."""
    r = ReSpec(bot_id="X", dev=DEV, test=TEST)
    assert r.verdict() == "not-measured"


def test_a_no_op_respec_cannot_derive_fixed():
    """D5: C5's re-spec moved TEST from +58.23% to +58.17% — it made the bot WORSE by 0.07pp — and
    the gate derived `fixed`, because the gate tests PROFITABILITY and unmodified C5 already cleared
    it. A gate that cannot tell a fix from a no-op certifies nothing. With the baseline recorded,
    `fixed` requires actually beating it."""
    r = ReSpec(bot_id="C5", dev=DEV, test=TEST)
    r.pre_register(rule="gate new entries on trend", params={"t": 0.008267})
    r.record_baseline_test(total_return=0.5823, sharpe=0.63, gate_passed=True)
    r.record_test(total_return=0.5817, sharpe=0.63, gate_passed=True)
    assert r.verdict() != "fixed"


def test_a_re_spec_that_clears_the_gate_without_a_baseline_cannot_claim_fixed():
    """The baseline is what makes `fixed` mean 'improved', so it is REQUIRED for that verdict."""
    r = ReSpec(bot_id="Y", dev=DEV, test=TEST)
    r.pre_register(rule="r", params={})
    r.record_test(total_return=0.25, sharpe=0.8, gate_passed=True)
    assert r.verdict() == "passes-gate-unverified"


def test_a_respec_with_no_attribution_evidence_is_refused():
    """A re-spec must say WHICH measured feature motivated it, or it is a guess."""
    r = ReSpec(bot_id="X", dev=DEV, test=TEST)
    r.pre_register(rule="r", params={})
    with pytest.raises(NotPreRegistered):
        r.record_test(total_return=0.1, sharpe=0.1, gate_passed=True,
                      attribution={"separation": None})
