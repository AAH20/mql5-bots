"""TDD contract for WAVE_FIX3 unit M1 — the gate must be able to say "beat the alternative".

WHY THIS EXISTS (the measured defect)
-------------------------------------
The programme's gate tests PROFITABILITY: positive net after cost, >=4 positive years, concentration
below 100%. It does **not** test whether the rule beats simply holding the basket. So a rule that
loses to buy-and-hold passes it.

C3 is the measured case. On the same window and the same date axis
(``dcc-phase-signals/docs/FIX_C3_supply_procurement.md``):

* TEST total return **+98.47%** at 5 bps, **+62.14%** at the measured 22.2 bps cost;
* the brief's 3-condition gate **PASSES** on TEST;
* buy-and-hold, same basket, same axis: **+1212.48%**;
* **strategy - buy-and-hold = -1150.35 pp** (derived, same doc).

A gate that certifies a rule which loses to buy-and-hold by 1150 pp certifies nothing. The decisive
condition therefore belongs **in** the gate, not in a note beside it.

THE CONSTRAINT THIS FILE PINS
-----------------------------
Five sibling units (and every respec module in the wave) read ``verdict()`` and pin its tokens:
``fixed``, ``improved-not-passing``, ``still-losing``, ``passes-gate-unverified``, ``not-measured``.
So the new condition is **OPT-IN**: ``verdict(require_beating_alternative=True)``. The default
``verdict()`` must return exactly the strings it returned before, and the refusal branches
(``test_result()`` before pre-registration, the overlapping window, the un-frozen record) must be
untouched.

``None`` means NOT MEASURED, never 0.0.
"""
from __future__ import annotations

import pytest

from harness.fix_contract import (
    NotPreRegistered,
    ReSpec,
    WindowOverlap,
)

DEV = ("2010-01-01", "2020-10-13")
TEST = ("2020-10-14", "2026-10-13")

#: A verdict that asserts a gate pass. The decisive condition must be able to keep a record OUT of
#: this set; anything else is a note beside the gate, not a condition in it.
PASSING_TOKENS = ("fixed", "passes-gate-unverified")

#: C3's own measured numbers, same window, same axis (FIX_C3_supply_procurement.md).
C3_TEST_NET_MEASURED_COST = 0.6214      # +62.14% at 22.2 bps
C3_BUY_AND_HOLD = 12.1248               # +1212.48%
C3_GAP_PP = -1150.34                    # derived: 62.14 - 1212.48, in pp


# ---------------------------------------------------------------------------------------------
# THE DECISIVE TEST — this is the defect. It must fail before the condition exists.
# ---------------------------------------------------------------------------------------------

def test_a_rule_that_loses_to_the_alternative_cannot_pass_the_gate():
    """C3's measured case: the literal 3-condition gate PASSES, and the rule still loses to
    buy-and-hold by 1150 pp. With the decisive condition opted in, that record must not be
    reported as a pass."""
    r = ReSpec(bot_id="C3", dev=DEV, test=TEST)
    r.pre_register(rule="long/flat, 200d trend filter, no short leg", params={"lookback": 200})
    r.record_alternative_test(total_return=C3_BUY_AND_HOLD)          # buy-and-hold, same axis
    r.record_test(total_return=C3_TEST_NET_MEASURED_COST, sharpe=0.587, gate_passed=True)

    # the literal gate passes — that is the trap ...
    assert r.test_result().gate_passed is True

    # ... and the decisive condition refuses it anyway.
    got = r.verdict(require_beating_alternative=True)
    assert got == "loses-to-alternative"
    assert got not in PASSING_TOKENS, (
        "a rule losing to buy-and-hold by %d pp must not carry a passing token" % C3_GAP_PP)


def test_a_tie_with_the_alternative_is_not_beating_it():
    """Decisive means decisive: matching buy-and-hold is not beating it."""
    r = ReSpec(bot_id="X", dev=DEV, test=TEST)
    r.pre_register(rule="r", params={})
    r.record_alternative_test(total_return=0.25)
    r.record_test(total_return=0.25, gate_passed=True)
    assert r.verdict(require_beating_alternative=True) == "loses-to-alternative"


def test_a_gate_pass_with_no_measured_alternative_cannot_claim_a_pass():
    """The alternative is what makes a pass meaningful. If it was never measured, the record cannot
    be certified — a decisive refusal, not a silent pass."""
    r = ReSpec(bot_id="X", dev=DEV, test=TEST)
    r.pre_register(rule="r", params={})
    r.record_baseline_test(total_return=0.10, sharpe=0.2, gate_passed=False)
    r.record_test(total_return=0.25, sharpe=0.8, gate_passed=True)
    got = r.verdict(require_beating_alternative=True)
    assert got == "alternative-not-measured"
    assert got not in PASSING_TOKENS


def test_a_rule_that_beats_the_alternative_and_the_baseline_is_fixed():
    """The condition is decisive in BOTH directions: beating it still admits the old `fixed`."""
    r = ReSpec(bot_id="Y", dev=DEV, test=TEST)
    r.pre_register(rule="r", params={})
    r.record_alternative_test(total_return=0.20)
    r.record_baseline_test(total_return=0.10, sharpe=0.2, gate_passed=False)
    r.record_test(total_return=0.25, sharpe=0.8, gate_passed=True)
    assert r.verdict(require_beating_alternative=True) == "fixed"


def test_a_rule_that_beats_the_alternative_but_has_no_baseline_is_unverified():
    """Beating the alternative does NOT supply the baseline `fixed` requires."""
    r = ReSpec(bot_id="Y", dev=DEV, test=TEST)
    r.pre_register(rule="r", params={})
    r.record_alternative_test(total_return=0.20)
    r.record_test(total_return=0.25, sharpe=0.8, gate_passed=True)
    assert r.verdict(require_beating_alternative=True) == "passes-gate-unverified"


def test_the_flag_does_not_touch_a_record_that_never_cleared_the_gate():
    """A record the gate already refused is not re-labelled by the new condition: the existing
    tokens are the honest ones there."""
    losing = ReSpec(bot_id="Z", dev=DEV, test=TEST)
    losing.pre_register(rule="r", params={})
    losing.record_alternative_test(total_return=0.30)
    losing.record_test(total_return=-0.05, sharpe=-0.1, gate_passed=False)
    assert losing.verdict() == "still-losing"
    assert losing.verdict(require_beating_alternative=True) == "still-losing"

    improved = ReSpec(bot_id="Z", dev=DEV, test=TEST)
    improved.pre_register(rule="r", params={})
    improved.record_alternative_test(total_return=0.30)
    improved.record_test(total_return=0.10, sharpe=0.3, gate_passed=False)
    assert improved.verdict() == "improved-not-passing"
    assert improved.verdict(require_beating_alternative=True) == "improved-not-passing"


# ---------------------------------------------------------------------------------------------
# NO BEHAVIOUR CHANGE — the five pinned tokens, through the DEFAULT path.
# ---------------------------------------------------------------------------------------------

def test_the_decisive_condition_is_opt_in_and_the_default_verdict_is_unchanged():
    """Five sibling units pin these five strings. The default path must return exactly them, and
    the new condition must be unreachable unless it is asked for."""
    # not-measured — no frozen rule (must be a value, NOT an exception)
    unfrozen = ReSpec(bot_id="X", dev=DEV, test=TEST)
    assert unfrozen.verdict() == "not-measured"

    # not-measured — frozen, nothing measured
    empty = ReSpec(bot_id="X", dev=DEV, test=TEST)
    empty.pre_register(rule="r", params={})
    assert empty.verdict() == "not-measured"

    # still-losing
    losing = ReSpec(bot_id="X", dev=DEV, test=TEST)
    losing.pre_register(rule="r", params={})
    losing.record_dev(total_return=0.30, sharpe=0.9, gate_passed=True)
    losing.record_test(total_return=-0.05, sharpe=-0.1, gate_passed=False)
    assert losing.verdict() == "still-losing"

    # fixed — gate cleared AND the baseline beaten
    fixed = ReSpec(bot_id="Y", dev=DEV, test=TEST)
    fixed.pre_register(rule="r", params={})
    fixed.record_dev(total_return=0.30, sharpe=0.9, gate_passed=True)
    fixed.record_baseline_test(total_return=0.10, sharpe=0.2, gate_passed=False)
    fixed.record_test(total_return=0.25, sharpe=0.8, gate_passed=True)
    assert fixed.verdict() == "fixed"

    # improved-not-passing
    part = ReSpec(bot_id="Z", dev=DEV, test=TEST)
    part.pre_register(rule="r", params={})
    part.record_dev(total_return=0.30, sharpe=0.9, gate_passed=True)
    part.record_test(total_return=0.10, sharpe=0.3, gate_passed=False)
    assert part.verdict() == "improved-not-passing"

    # passes-gate-unverified
    unverified = ReSpec(bot_id="Y", dev=DEV, test=TEST)
    unverified.pre_register(rule="r", params={})
    unverified.record_test(total_return=0.25, sharpe=0.8, gate_passed=True)
    assert unverified.verdict() == "passes-gate-unverified"

    # a no-op re-spec cannot derive `fixed` (the C5 case)
    noop = ReSpec(bot_id="C5", dev=DEV, test=TEST)
    noop.pre_register(rule="gate new entries on trend", params={"t": 0.008267})
    noop.record_baseline_test(total_return=0.5823, sharpe=0.63, gate_passed=True)
    noop.record_test(total_return=0.5817, sharpe=0.63, gate_passed=True)
    assert noop.verdict() != "fixed"


def test_the_c3_record_keeps_its_old_default_token_verbatim():
    """The record the defect is about: the DEFAULT verdict is unchanged (the trap still reads as a
    pass on the literal gate), and only the opt-in path refuses it. This is the pin that keeps the
    five sibling units green."""
    r = ReSpec(bot_id="C3", dev=DEV, test=TEST)
    r.pre_register(rule="long/flat, 200d trend filter, no short leg", params={"lookback": 200})
    r.record_alternative_test(total_return=C3_BUY_AND_HOLD)
    r.record_test(total_return=C3_TEST_NET_MEASURED_COST, sharpe=0.587, gate_passed=True)
    assert r.verdict() == "passes-gate-unverified"           # unchanged: gate pass, no baseline
    assert r.verdict(require_beating_alternative=False) == "passes-gate-unverified"
    assert r.verdict(require_beating_alternative=True) == "loses-to-alternative"


# ---------------------------------------------------------------------------------------------
# THE GAP IS REPORTED, not just gated on.
# ---------------------------------------------------------------------------------------------

def test_the_gap_to_the_alternative_is_reported_in_pp():
    r = ReSpec(bot_id="C3", dev=DEV, test=TEST)
    r.pre_register(rule="r", params={})
    r.record_alternative_test(total_return=C3_BUY_AND_HOLD)
    r.record_test(total_return=C3_TEST_NET_MEASURED_COST, gate_passed=True)
    gap = r.alternative_gap_pp()
    assert gap is not None
    assert round(gap, 2) == C3_GAP_PP
    assert r.beats_alternative() is False


def test_the_gap_is_none_when_the_alternative_was_not_measured():
    """`None` = NOT MEASURED, never 0.0 — the programme's iron rule."""
    r = ReSpec(bot_id="X", dev=DEV, test=TEST)
    r.pre_register(rule="r", params={})
    r.record_test(total_return=0.25, gate_passed=True)
    assert r.alternative_gap_pp() is None
    assert r.beats_alternative() is None
    assert r.alternative_result().total_return is None


def test_strict_verdict_is_the_opt_in_flag_spelled_out():
    r = ReSpec(bot_id="X", dev=DEV, test=TEST)
    r.pre_register(rule="r", params={})
    r.record_alternative_test(total_return=0.20)
    r.record_test(total_return=0.10, gate_passed=True)
    assert r.strict_verdict() == r.verdict(require_beating_alternative=True)
    assert r.strict_verdict() == "loses-to-alternative"


# ---------------------------------------------------------------------------------------------
# NO REFUSAL BRANCH IS WEAKENED.
# ---------------------------------------------------------------------------------------------

def test_the_existing_refusal_branches_are_not_weakened():
    """The anti-fabrication guards must still fire, with the new condition on or off."""
    # 1. test_result() refuses before pre-registration
    r = ReSpec(bot_id="X", dev=DEV, test=TEST)
    with pytest.raises(NotPreRegistered):
        r.test_result()

    # 2. the alternative cannot be read before pre-registration either
    with pytest.raises(NotPreRegistered):
        r.record_alternative_test(total_return=0.20)

    # 3. an overlapping window still raises at construction
    with pytest.raises(WindowOverlap):
        ReSpec(bot_id="X", dev=("2010-01-01", "2020-10-13"), test=("2019-01-01", "2026-01-01"))

    # 4. an un-frozen record derives `not-measured` — a value, not an exception — under BOTH paths
    unfrozen = ReSpec(bot_id="X", dev=DEV, test=TEST)
    assert unfrozen.verdict() == "not-measured"
    assert unfrozen.verdict(require_beating_alternative=True) == "not-measured"

    # 5. attribution with no measured separation is still refused
    att = ReSpec(bot_id="X", dev=DEV, test=TEST)
    att.pre_register(rule="r", params={})
    with pytest.raises(NotPreRegistered):
        att.record_test(total_return=0.1, sharpe=0.1, gate_passed=True,
                        attribution={"separation": None})
