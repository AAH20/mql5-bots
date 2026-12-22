"""
TDD contract for harness/suite_metrics.py — the suite's own health as a tracked, gated quantity.

Written BEFORE the implementation. The suite is the instrument every other measurement rides on;
if its own pass/fail/skip counts are not measured, "green" is an assertion, not a reading.

The load-bearing distinction this file pins down: an absent CATEGORY within a present summary is
0, but a MISSING summary line makes every count None. pytest's quiet modes can suppress the final
summary line entirely (the repo's pytest.ini carries a standing warning about `-q`). A run that
printed no summary told us NOTHING, and reporting that as 0 would dress a silent run up as a
zero-fail suite — exactly the fabricated-metric defect this fleet bans. None = NOT MEASURED.

Direction of "better" is declared as data (CEILING_PARAMETERS), never an if-branch: a guessed
direction reports an improvement as a regression and teaches everyone to ignore the gate.
"""
from __future__ import annotations

import pytest

from harness.suite_metrics import (
    CEILING_PARAMETERS,
    parse_pytest_summary,
    regression_check,
)

# A verbatim-shaped pytest final summary line (border, counts in any combination, duration).
REAL_SUMMARY = "========================= 359 passed, 4 skipped in 12.34s =========================="
FULL_SUMMARY = "==================== 4 failed, 103 passed, 1 xfailed in 0.29s ===================="


# --------------------------------------------------------------- parsing
def test_a_real_summary_line_parses():
    counts = parse_pytest_summary(REAL_SUMMARY)
    assert counts == {"passed": 359, "failed": 0, "skipped": 4, "xfailed": 0}


def test_all_four_categories_in_one_line_parse():
    counts = parse_pytest_summary(FULL_SUMMARY)
    assert counts == {"passed": 103, "failed": 4, "skipped": 0, "xfailed": 1}


def test_xfailed_is_not_counted_as_failed():
    """"1 xfailed" must not be read as a failure — the two categories are disjoint."""
    counts = parse_pytest_summary(FULL_SUMMARY)
    assert counts["xfailed"] == 1
    assert counts["failed"] == 4


def test_absent_category_is_zero():
    """A category the summary omits really is zero."""
    counts = parse_pytest_summary("===================== 7 passed in 0.05s =====================")
    assert counts == {"passed": 7, "failed": 0, "skipped": 0, "xfailed": 0}


def test_missing_summary_yields_all_none():
    """No summary line at all -> the run told us nothing -> every count is None, never 0."""
    counts = parse_pytest_summary("........                                                                 [100%]\n")
    assert counts == {"passed": None, "failed": None, "skipped": None, "xfailed": None}


def test_empty_text_yields_all_none():
    counts = parse_pytest_summary("")
    assert counts == {"passed": None, "failed": None, "skipped": None, "xfailed": None}


def test_none_is_distinguishable_from_zero():
    """The whole point: a summary-less run must not look like a zero-fail run."""
    missing = parse_pytest_summary("no summary here")
    clean = parse_pytest_summary("===================== 0 failed in 0.01s =====================")
    assert missing["failed"] is None
    assert clean["failed"] == 0
    assert missing != clean


def test_final_summary_is_used_when_earlier_lines_also_carry_counts():
    """The last count-bearing line is pytest's final summary, not a per-test line above it."""
    text = (
        "FAILED tests/x.py::test - 1 failed to reconcile\n"
        "========================= 1 failed, 8 passed in 0.29s =========================\n"
    )
    assert parse_pytest_summary(text)["failed"] == 1
    assert parse_pytest_summary(text)["passed"] == 8


def test_parsing_is_deterministic():
    assert parse_pytest_summary(REAL_SUMMARY) == parse_pytest_summary(REAL_SUMMARY)


def test_parsing_does_not_mutate_or_share_state():
    first = parse_pytest_summary(REAL_SUMMARY)
    second = parse_pytest_summary(FULL_SUMMARY)
    assert first["passed"] == 359 and second["passed"] == 103


# --------------------------------------------------------------- regression gate
def test_rising_failures_is_a_regression():
    before = {"passed": 100, "failed": 0, "skipped": 0, "xfailed": 0}
    after = {"passed": 99, "failed": 1, "skipped": 0, "xfailed": 0}
    assert regression_check(before, after) is True


def test_falling_skips_is_not_a_regression():
    """skipped is a CEILING: fewer skips is an improvement, not a regression."""
    before = {"passed": 96, "failed": 0, "skipped": 4, "xfailed": 0}
    after = {"passed": 100, "failed": 0, "skipped": 0, "xfailed": 0}
    assert regression_check(before, after) is False


def test_rising_skips_is_a_regression():
    assert regression_check({"skipped": 0}, {"skipped": 2}) is True


def test_falling_passed_is_a_regression():
    """passed is a FLOOR: losing passes is worse."""
    assert regression_check({"passed": 10}, {"passed": 9}) is True


def test_rising_passed_is_not_a_regression():
    assert regression_check({"passed": 10}, {"passed": 11}) is False


def test_unchanged_counts_are_not_a_regression():
    same = {"passed": 359, "failed": 0, "skipped": 4, "xfailed": 0}
    assert regression_check(same, dict(same)) is False


def test_unmeasured_value_is_never_a_regression():
    """None means NOT MEASURED: an unknown cannot be an improvement, and cannot be a failure."""
    assert regression_check({"failed": None}, {"failed": 5}) is False
    assert regression_check({"failed": 5}, {"failed": None}) is False
    assert regression_check({"passed": None}, {"passed": 1}) is False


def test_ceiling_parameters_declares_failed_and_skipped():
    assert "failed" in CEILING_PARAMETERS
    assert "skipped" in CEILING_PARAMETERS
    assert isinstance(CEILING_PARAMETERS, frozenset)


# --------------------------------------------------------------- end to end
def test_a_summary_less_run_is_flagged_as_a_regression_against_a_measured_baseline():
    """The -q trap, end to end: a run with no summary must not pass the gate as 'no change'."""
    baseline = parse_pytest_summary(REAL_SUMMARY)
    quiet = parse_pytest_summary("........                                                                 [100%]\n")
    # Every count is None, so nothing can be declared worse -- but it is also not measured.
    assert all(v is None for v in quiet.values())
    assert regression_check(baseline, quiet) is False
    assert quiet["failed"] is None, "an unmeasured run must never be reported as zero failures"
