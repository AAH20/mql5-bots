"""TDD contract for FEATURE SEPARATION (distinct from `mql5bots.eval.attribution`, which reconciles
declared COSTS). This asks a different question:

    does any measurable feature separate the winning trades from the losing ones?

A re-spec must be motivated by a feature that measurably separates. If nothing separates, the bot
cannot be fixed by re-speccing it, and the honest answer is "not fixable this way" rather than a
new parameter.

`auc` is the probability a randomly chosen winner scores above a randomly chosen loser
(Mann-Whitney U / n_win*n_loss). 0.5 is no separation; 1.0 or 0.0 is perfect.
"""
from __future__ import annotations

import os
import sys

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(_HERE)
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from harness.feature_separation import separation


def test_a_feature_that_separates_scores_auc_one():
    feats = [{"trend": 1.0}, {"trend": 1.1}, {"trend": 0.0}, {"trend": 0.1}]
    wins = [True, True, False, False]
    s = separation(feats, wins)["trend"]
    assert s.auc == 1.0
    assert s.n_win == 2 and s.n_loss == 2


def test_a_useless_feature_scores_auc_one_half():
    feats = [{"x": 1.0}, {"x": 0.0}, {"x": 1.0}, {"x": 0.0}]
    wins = [True, True, False, False]
    assert abs(separation(feats, wins)["x"].auc - 0.5) < 1e-9


def test_a_feature_with_no_variation_is_not_measured_never_zero():
    feats = [{"c": 1.0}, {"c": 1.0}, {"c": 1.0}]
    wins = [True, False, True]
    assert separation(feats, wins)["c"].auc is None


def test_a_single_class_sample_yields_no_measurement():
    feats = [{"x": 1.0}, {"x": 2.0}]
    wins = [True, True]
    assert separation(feats, wins)["x"].auc is None


def test_mismatched_lengths_are_a_caller_bug_and_are_refused():
    with pytest.raises(ValueError):
        separation([{"x": 1.0}], [True, False])


def test_the_ranking_puts_the_best_separator_first():
    feats = [{"good": 1.0, "noise": 0.5}, {"good": 1.1, "noise": 0.5},
             {"good": 0.0, "noise": 0.5}, {"good": 0.1, "noise": 0.5}]
    wins = [True, True, False, False]
    ranked = separation(feats, wins).ranked()
    assert ranked[0][0] == "good"
    assert ranked[0][1].auc == 1.0
