"""
Tests for the evolution objective (src/mql5bots/evolution/objective.py).

Written FIRST (TDD iron law): the module does not exist yet, so the import below fails RED
with ModuleNotFoundError before any implementation is written.

Defining property pinned here: an UNMEASURABLE candidate scores None -- never 0.0 -- and
rank_candidates() sorts such candidates LAST rather than silently treating them as a zero
score. A zero would make a candidate that was never measured look like a candidate that
measured badly, which is exactly the dishonesty this objective exists to prevent.
"""
from __future__ import annotations

import math

import pytest

from mql5bots.evolution.objective import SHARPE_WEIGHT, objective, rank_candidates

# A fully measured, healthy candidate. Every metric present and finite.
GOOD = {"return": 0.10, "sharpe": 1.5, "max_drawdown": 0.20}


def _expected(metrics, dd_penalty=1.0):
    """The documented formula, restated independently of the implementation."""
    return (metrics["return"]
            + SHARPE_WEIGHT * metrics["sharpe"]
            - dd_penalty * metrics["max_drawdown"])


# ---------------------------------------------------------------------------
# objective(): measurability contract
# ---------------------------------------------------------------------------

def test_fully_measured_candidate_returns_the_documented_score():
    score = objective(GOOD)
    assert isinstance(score, float)
    assert score == pytest.approx(_expected(GOOD))


def test_missing_required_metric_scores_none():
    # 'sharpe' is required and absent -> NOT MEASURED, not a zero.
    partial = {"return": 0.10, "max_drawdown": 0.20}
    assert objective(partial) is None


def test_each_required_metric_is_actually_required():
    for key in ("return", "sharpe", "max_drawdown"):
        partial = dict(GOOD)
        del partial[key]
        assert objective(partial) is None, "missing %r must be unmeasurable" % key


def test_explicit_none_metric_scores_none():
    for key in ("return", "sharpe", "max_drawdown"):
        partial = dict(GOOD)
        partial[key] = None
        assert objective(partial) is None


def test_unmeasurable_candidate_never_scores_zero():
    # The sharpest case: every present metric is 0.0, so a naive implementation that
    # substitutes 0.0 for the missing drawdown would return exactly 0.0. It must be None.
    trap = {"return": 0.0, "sharpe": 0.0, "max_drawdown": None}
    assert objective(trap) is None
    assert objective(trap) != 0.0

    for metrics in ({},
                    {"return": 0.1},
                    {"return": None, "sharpe": None, "max_drawdown": None},
                    {"return": 0.0, "sharpe": 0.0}):
        score = objective(metrics)
        assert score is None
        assert score != 0.0


def test_non_finite_metric_is_not_measured():
    # NaN/inf are not measurements; they must not leak into a ranking as numbers.
    for bad in (float("nan"), float("inf"), float("-inf")):
        metrics = dict(GOOD)
        metrics["sharpe"] = bad
        assert objective(metrics) is None


def test_non_mapping_metrics_is_a_programming_error():
    with pytest.raises(TypeError):
        objective(None)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# objective(): the three components actually move the score
# ---------------------------------------------------------------------------

def test_higher_sharpe_raises_the_score_with_equal_drawdown():
    low = {"return": 0.10, "sharpe": 0.5, "max_drawdown": 0.20}
    high = {"return": 0.10, "sharpe": 2.0, "max_drawdown": 0.20}
    assert objective(high) > objective(low)


def test_larger_drawdown_lowers_the_score():
    small_dd = {"return": 0.10, "sharpe": 1.5, "max_drawdown": 0.05}
    large_dd = {"return": 0.10, "sharpe": 1.5, "max_drawdown": 0.50}
    assert objective(large_dd) < objective(small_dd)


def test_drawdown_penalty_scales_the_drawdown_charge():
    loose = objective(GOOD, dd_penalty=0.0)
    strict = objective(GOOD, dd_penalty=2.0)
    assert loose == pytest.approx(GOOD["return"] + SHARPE_WEIGHT * GOOD["sharpe"])
    assert strict < objective(GOOD) < loose


def test_higher_return_raises_the_score():
    low = {"return": 0.01, "sharpe": 1.5, "max_drawdown": 0.20}
    high = {"return": 0.50, "sharpe": 1.5, "max_drawdown": 0.20}
    assert objective(high) > objective(low)


# ---------------------------------------------------------------------------
# rank_candidates(): best-first, unmeasurable LAST, never zero-filled
# ---------------------------------------------------------------------------

def test_rank_sorts_best_first():
    cands = [
        ("low", {"return": 0.10, "sharpe": 0.5, "max_drawdown": 0.20}),
        ("high", {"return": 0.10, "sharpe": 2.0, "max_drawdown": 0.20}),
        ("mid", {"return": 0.10, "sharpe": 1.0, "max_drawdown": 0.20}),
    ]
    assert [name for name, _ in rank_candidates(cands)] == ["high", "mid", "low"]


def test_higher_sharpe_candidate_ranks_above_lower_with_equal_drawdown():
    cands = [
        ("low_sharpe", {"return": 0.10, "sharpe": 0.5, "max_drawdown": 0.20}),
        ("high_sharpe", {"return": 0.10, "sharpe": 2.0, "max_drawdown": 0.20}),
    ]
    assert [name for name, _ in rank_candidates(cands)] == ["high_sharpe", "low_sharpe"]


def test_none_scoring_candidates_sort_last_and_keep_input_order():
    cands = [
        ("missing_sharpe", {"return": 0.10, "max_drawdown": 0.20}),
        ("low", {"return": 0.10, "sharpe": 0.5, "max_drawdown": 0.20}),
        ("none_value", {"return": 0.10, "sharpe": None, "max_drawdown": 0.20}),
        ("high", {"return": 0.10, "sharpe": 2.0, "max_drawdown": 0.20}),
    ]
    names = [name for name, _ in rank_candidates(cands)]
    assert names[0] == "high"
    assert names[1] == "low"
    assert names[2:] == ["missing_sharpe", "none_value"]


def test_none_candidates_are_never_treated_as_zero():
    # A measurable candidate with a NEGATIVE score must outrank an unmeasurable one. If None
    # were coerced to 0.0 the unmeasurable candidate would sort first -- this test has teeth.
    negative = ("negative", {"return": -1.0, "sharpe": -3.0, "max_drawdown": 0.90})
    unmeasured = ("unmeasured", {"return": 0.50})
    assert objective(negative[1]) < 0.0
    ordered = rank_candidates([unmeasured, negative])
    assert [name for name, _ in ordered] == ["negative", "unmeasured"]


def test_rank_returns_every_candidate_exactly_once():
    cands = [
        ("a", {"return": 0.1, "sharpe": 1.0, "max_drawdown": 0.1}),
        ("b", {"return": 0.2}),
        ("c", {"return": -0.2, "sharpe": -1.0, "max_drawdown": 0.4}),
    ]
    ordered = rank_candidates(cands)
    assert sorted(name for name, _ in ordered) == ["a", "b", "c"]
    assert len(ordered) == len(cands)


def test_rank_preserves_the_candidate_objects():
    cands = [
        ("a", {"return": 0.1, "sharpe": 1.0, "max_drawdown": 0.1}),
        ("b", {"return": 0.2}),
    ]
    ordered = rank_candidates(cands)
    assert ordered[0] is cands[0]
    assert ordered[-1] is cands[1]


def test_rank_accepts_bare_metric_mappings():
    healthy = {"return": 0.10, "sharpe": 1.5, "max_drawdown": 0.20}
    broken = {"return": 0.10}  # unmeasurable
    ordered = rank_candidates([broken, healthy])
    assert ordered[0] is healthy
    assert ordered[1] is broken


def test_rank_of_empty_input_is_empty():
    assert rank_candidates([]) == []


def test_rank_all_unmeasurable_is_stable_and_not_scored_zero():
    cands = [("a", {"return": 0.1}), ("b", {}), ("c", {"sharpe": None})]
    ordered = rank_candidates(cands)
    assert [name for name, _ in ordered] == ["a", "b", "c"]
    for _name, metrics in ordered:
        assert objective(metrics) is None


def test_rank_is_deterministic_and_order_independent_of_input_for_distinct_scores():
    cands = [
        ("low", {"return": 0.10, "sharpe": 0.5, "max_drawdown": 0.20}),
        ("high", {"return": 0.10, "sharpe": 2.0, "max_drawdown": 0.20}),
        ("mid", {"return": 0.10, "sharpe": 1.0, "max_drawdown": 0.20}),
    ]
    first = [name for name, _ in rank_candidates(cands)]
    second = [name for name, _ in rank_candidates(list(reversed(cands)))]
    assert first == second == ["high", "mid", "low"]


def test_sharpe_weight_is_a_positive_finite_constant():
    assert math.isfinite(SHARPE_WEIGHT)
    assert SHARPE_WEIGHT > 0.0
