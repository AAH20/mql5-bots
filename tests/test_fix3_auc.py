"""M3 — `harness/feature_separation._auc` must be O(n log n) and return the SAME values.

The defect: `_auc` enumerated every win/loss pair, so one call on a 16,877-row book cost tens of
seconds and dominated every attribution that touched it.

The fix is a rank form. `_auc` is a Mann-Whitney U statistic — the probability a random winner
scores above a random loser, ties counting a half — and the midrank identity
`U = R_win - n_win*(n_win+1)/2` computes it in O(n log n).

This file does not ASSERT that the two agree. It keeps the ORIGINAL pairwise implementation
verbatim (below, as `_old_auc`), keeps the module's own copy of it (`_auc_pairwise`) and checks the
two are the same function, then asserts the fast path reproduces the reference EXACTLY — `==`, not
`approx` — on hand-computed cases, on randomised inputs with heavy ties, and on the unmeasurable
cases. A tie is pinned to 0.5 explicitly: not 0, not 1.

`None` is NOT MEASURED and is pinned to stay `None` (no variation, single class, empty side) —
never 0.0 and never 0.5.
"""
from __future__ import annotations

import os
import random
import sys
import time

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(_HERE)
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from harness.feature_separation import _auc, _auc_pairwise, separation


# ---------------------------------------------------------------------------
# the ORIGINAL implementation, verbatim — the specification the fast path must meet
# ---------------------------------------------------------------------------
def _old_auc(winners, losers):
    """P(winner > loser) over every win/loss pair. None when it cannot be measured."""
    if not winners or not losers:
        return None
    values = list(winners) + list(losers)
    if len(set(values)) == 1:
        return None                      # no variation: nothing to separate on
    wins = 0.0
    for a in winners:
        for b in losers:
            if a > b:
                wins += 1.0
            elif a == b:
                wins += 0.5
    return wins / (len(winners) * len(losers))


def test_the_module_still_carries_the_original_pairwise_reference():
    """The reference in the module must not drift from the original. Pin it on real inputs."""
    cases = [
        ([1.0, 2.0, 3.0], [0.0]),
        ([1.0, 1.0], [1.0, 2.0]),
        ([1.0, 2.0, 3.0], [2.0, 2.0]),
        ([3.0, 1.0, 2.0], [2.5, 0.5, 2.0]),
        ([1.0], [1.0]),
        ([1.0], []),
        ([], []),
        ([1.0, 1.0, 1.0], [1.0, 1.0]),
    ]
    for w, l in cases:
        assert _auc_pairwise(w, l) == _old_auc(w, l)


# ---------------------------------------------------------------------------
# hand-computed cases — the arithmetic written out, not read off the implementation
# ---------------------------------------------------------------------------
# (winners, losers, expected) where expected is computed by hand from the definition:
#   expected = (pairs with winner > loser + 0.5 * tied pairs) / (n_win * n_loss)
HAND_CASES = [
    ([1.0, 2.0, 3.0], [0.0], 1.0),          # 3 wins / 3 pairs
    ([1.0], [2.0], 0.0),                    # 0 wins / 1 pair
    ([1.0, 2.0], [1.0], 0.75),              # one tied pair (.5) + one win (1.0) / 2
    ([1.0, 1.0], [1.0, 2.0], 0.25),         # (.5 + 0 + .5 + 0) / 4
    ([0.0, 2.0], [1.0, 1.0], 0.5),          # (0 + 0 + 1 + 1) / 4
    ([1.0, 2.0, 3.0], [2.0, 2.0], 0.5),     # (0 + 0 + .5 + .5 + 1 + 1) / 6
    ([5.0, 5.0], [5.0, 3.0], 0.75),         # (.5 + 1 + .5 + 1) / 4
    ([1.0, 2.0], [1.0, 0.0], 0.875),        # (.5 + 1 + 1 + 1) / 4
    ([2.0, 2.0, 2.0], [2.0, 1.0, 3.0], 0.5),  # 3 tied + 3 above + 3 below -> 4.5 / 9
]


@pytest.mark.parametrize("winners,losers,expected", HAND_CASES)
def test_hand_computed_cases_match_the_definition(winners, losers, expected):
    assert _auc(winners, losers) == expected
    assert _auc(winners, losers) == _old_auc(winners, losers)


def test_a_tie_counts_a_half_not_zero_and_not_one():
    """w=[2,3], l=[2]: one tied pair plus one win over two pairs.

    Half credit makes the numerator 1.5, so the result is 0.75. Were the tie counted as a loss the
    result would be 0.5; were it counted as a win it would be 1.0. Pin both exclusions.
    """
    got = _auc([2.0, 3.0], [2.0])
    assert got == 1.5 / 2
    assert got == 0.75
    assert got != 0.5                     # tie counted as 0
    assert got != 1.0                     # tie counted as 1


def test_ties_are_worth_half_a_pair_each_inside_a_mixed_sample():
    """w=[1,2], l=[1,0]: one tied pair (.5) plus three wins (3.0) over four pairs."""
    assert _auc([1.0, 2.0], [1.0, 0.0]) == 3.5 / 4


def test_winners_and_losers_all_on_one_value_is_not_measured():
    """Every cross pair ties AND nothing varies: the variation check wins, so it is None."""
    assert _auc([2.0, 2.0], [2.0, 2.0]) is None


def test_a_mass_of_ties_inside_a_varying_sample_is_measured():
    """w=[2,2], l=[2,2,1]: four tied pairs (.5 each) plus two wins (1.0 each) over six."""
    assert _auc([2.0, 2.0], [2.0, 2.0, 1.0]) == 4.0 / 6


# ---------------------------------------------------------------------------
# randomised equality against the reference — INCLUDING ties, EXACT
# ---------------------------------------------------------------------------
def _random_case(rng, kind):
    n_win = rng.randint(1, 60)
    n_loss = rng.randint(1, 60)
    if kind == "tiny_int_pool":
        pool = [float(rng.randint(0, 4)) for _ in range(6)]
        w = [rng.choice(pool) for _ in range(n_win)]
        l = [rng.choice(pool) for _ in range(n_loss)]
    elif kind == "coarse_floats":
        w = [round(rng.uniform(-3.0, 3.0), 1) for _ in range(n_win)]
        l = [round(rng.uniform(-3.0, 3.0), 1) for _ in range(n_loss)]
    elif kind == "continuous":
        w = [rng.uniform(-1e4, 1e4) for _ in range(n_win)]
        l = [rng.uniform(-1e4, 1e4) for _ in range(n_loss)]
    elif kind == "constant_then_noise":
        c = round(rng.uniform(-5.0, 5.0), 1)
        w = [c] * n_win + [round(rng.uniform(-5.0, 5.0), 1) for _ in range(rng.randint(0, 5))]
        l = [c] * n_loss + [round(rng.uniform(-5.0, 5.0), 1) for _ in range(rng.randint(0, 5))]
    elif kind == "signed_zero":
        w = [rng.choice([0.0, -0.0, 1.0]) for _ in range(n_win)]
        l = [rng.choice([0.0, -0.0, -1.0]) for _ in range(n_loss)]
    else:  # "extremes"
        pool = [-1e308, 0.0, -0.0, 1e-323, 1e308, 0.5]
        w = [rng.choice(pool) for _ in range(n_win)]
        l = [rng.choice(pool) for _ in range(n_loss)]
    return w, l


KINDS = ("tiny_int_pool", "coarse_floats", "continuous", "constant_then_noise",
         "signed_zero", "extremes")


@pytest.mark.parametrize("kind", KINDS)
def test_randomised_equality_is_exact_for_every_kind(kind):
    rng = random.Random(20261014 + KINDS.index(kind))
    for _ in range(200):
        w, l = _random_case(rng, kind)
        expected = _old_auc(w, l)
        got = _auc(w, l)
        assert got == expected, (kind, w, l, got, expected)
        assert (got is None) == (expected is None)


def test_randomised_equality_with_a_heavy_tie_rate():
    """A small integer pool makes ties the common case, not the exception."""
    rng = random.Random(7)
    tied = 0
    for _ in range(300):
        w = [float(rng.randint(0, 2)) for _ in range(rng.randint(1, 80))]
        l = [float(rng.randint(0, 2)) for _ in range(rng.randint(1, 80))]
        if len(set(w + l)) == 1:
            continue
        tied += 1
        assert _auc(w, l) == _old_auc(w, l)
    assert tied > 250                      # the sample really was tie-heavy


def test_randomised_equality_on_int_inputs():
    """Callers may hand ints through; float() is applied upstream, but pin the raw path too."""
    rng = random.Random(11)
    for _ in range(200):
        w = [rng.randint(-3, 3) for _ in range(rng.randint(1, 40))]
        l = [rng.randint(-3, 3) for _ in range(rng.randint(1, 40))]
        assert _auc(w, l) == _old_auc(w, l)


def test_exhaustive_over_every_small_input_from_a_tiny_domain():
    """Not a sample: EVERY winners/losers list of length 0..4 over {0,1,2} — 14,641 pairs.

    Randomised testing can miss a corner. This covers the whole space at small n, so the
    equality (including the None cases and every tie pattern) is established, not sampled.
    """
    domain = (0.0, 1.0, 2.0)
    lists = [[]]
    frontier = [[]]
    for _ in range(4):
        frontier = [xs + [v] for xs in frontier for v in domain]
        lists.extend(frontier)
    assert len(lists) == 121                # 1 + 3 + 9 + 27 + 81
    checked = 0
    for w in lists:
        for l in lists:
            got = _auc(w, l)
            expected = _old_auc(w, l)
            assert got == expected, (w, l, got, expected)
            assert (got is None) == (expected is None)
            checked += 1
    assert checked == 121 * 121


def test_exhaustive_tie_patterns_are_the_half_credit_ones():
    """Same exhaustive sweep, but assert the TIED pairs are what the definition says.

    For every pair of small lists, recompute the numerator by hand from the definition and check
    the fast path's value equals it exactly — the tie credit is verified, not inferred.
    """
    domain = (0.0, 1.0, 2.0)
    lists = [[]]
    frontier = [[]]
    for _ in range(3):
        frontier = [xs + [v] for xs in frontier for v in domain]
        lists.extend(frontier)
    tied_pairs_seen = 0
    for w in lists:
        for l in lists:
            if not w or not l or len(set(w + l)) == 1:
                continue
            hand = 0.0
            for a in w:
                for b in l:
                    if a > b:
                        hand += 1.0
                    elif a == b:
                        hand += 0.5
                        tied_pairs_seen += 1
            hand /= (len(w) * len(l))
            assert _auc(w, l) == hand
    assert tied_pairs_seen > 0              # the sweep really did exercise ties


# ---------------------------------------------------------------------------
# None is NOT MEASURED — never 0.0, never 0.5
# ---------------------------------------------------------------------------
def test_an_empty_side_is_not_measured():
    assert _auc([], [1.0]) is None
    assert _auc([1.0], []) is None
    assert _auc([], []) is None


def test_no_variation_is_not_measured():
    assert _auc([1.0, 1.0, 1.0], [1.0, 1.0]) is None
    assert _auc([-0.0, 0.0], [0.0]) is None


def test_not_measured_is_never_zero_and_never_one_half():
    """The defect class: `None` must not be silently reported as 0.0 or 0.5."""
    for auc in (_auc([1.0], []), _auc([], [2.0]), _auc([3.0, 3.0], [3.0])):
        assert auc is None
        assert auc != 0.0
        assert auc != 0.5


def test_a_lone_tied_pair_is_not_measured_not_one_half():
    """One winner and one loser on the same value has NO variation: `None`, not 0.5.

    This is the subtlest corner of the rule: the pair would tie, but with nothing else in the
    sample there is nothing to separate on, so the answer is NOT MEASURED.
    """
    assert _auc([1.0], [1.0]) is None


def test_separation_reports_none_for_a_single_class_sample():
    feats = [{"x": 1.0}, {"x": 2.0}]
    wins = [True, True]
    assert separation(feats, wins)["x"].auc is None


def test_separation_reports_none_for_a_constant_feature():
    feats = [{"c": 1.0}, {"c": 1.0}, {"c": 1.0}]
    wins = [True, False, True]
    assert separation(feats, wins)["c"].auc is None


# ---------------------------------------------------------------------------
# NaN — incomparable, so the pair scores 0; the reference keeps the value exact
# ---------------------------------------------------------------------------
def test_nan_results_match_the_reference_exactly():
    nan = float("nan")
    cases = [
        ([nan, 1.0], [0.0, 2.0]),
        ([1.0, 2.0], [nan, 0.0]),
        ([nan, 1.0, 2.0], [nan, 1.0]),
        ([float("nan")], [float("nan")]),   # two DISTINCT nan objects: set() sees two values
    ]
    for w, l in cases:
        assert _auc(w, l) == _old_auc(w, l)


def test_a_lone_nan_is_still_not_measured():
    """A single distinct value (one nan object) has no variation: None, as before."""
    one = float("nan")
    assert _auc([one], [one]) is None


# ---------------------------------------------------------------------------
# the public contract is unchanged
# ---------------------------------------------------------------------------
def test_the_public_separation_values_are_unchanged():
    feats = [{"trend": 1.0, "coin": 1.0}, {"trend": 1.1, "coin": 0.0},
             {"trend": 0.0, "coin": 1.0}, {"trend": 0.1, "coin": 0.0}]
    wins = [True, True, False, False]
    report = separation(feats, wins)
    assert report["trend"].auc == 1.0
    assert report["trend"].n_win == 2 and report["trend"].n_loss == 2
    # coin varies but does not separate: (0.5 + 1 + 0 + 0.5) / 4
    assert report["coin"].auc == 0.5
    assert report.ranked()[0][0] == "trend"


def test_a_mismatched_length_is_still_a_caller_bug():
    with pytest.raises(ValueError):
        separation([{"x": 1.0}], [True, False])


# ---------------------------------------------------------------------------
# the complexity fix, on a real-sized book
# ---------------------------------------------------------------------------
def test_a_real_sized_book_is_scored_in_well_under_a_second():
    """16,877 rows is the size the defect was measured on. The pairwise form cost tens of
    seconds there; the rank form must finish with room to spare. The bound is deliberately loose
    so the test cannot flake on a loaded host — it is a complexity guard, not a benchmark."""
    rng = random.Random(16877)
    n = 16877
    w = [round(rng.gauss(0.0, 1.0), 3) for _ in range(n // 2)]
    l = [round(rng.gauss(0.0, 1.0), 3) for _ in range(n - n // 2)]
    t0 = time.perf_counter()
    got = _auc(w, l)
    elapsed = time.perf_counter() - t0
    assert got is not None and 0.0 <= got <= 1.0
    assert elapsed < 3.0, "16,877 rows took %.3fs — the O(n log n) path regressed" % elapsed
