"""Tests for the deflated-Sharpe inverse: what Sharpe clears Phi(z) >= 0.97?

The property under test is an IDENTITY on the real statistic: feed the solver the deflator
configured with a live signal's own recorded moments, then confirm the deflator returns the
target probability at the Sharpe the solver chose. Nothing is fitted to the answer.
"""
import json
import os

import pytest

from mql5bots.analysis.required_dcc import solve_required_sharpe
from mql5bots.loop.deflator import deflated_sharpe_probability

R3 = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                  "out", "wave_rebase", "R3.json")


def _load_r3():
    with open(R3) as fh:          # a bare json.load(open(...)) leaks a handle and pytest reports it
        return json.load(fh)


def _phi_for(sig):
    b = sig["deflation_declared_basis"]
    def phi(s):
        return deflated_sharpe_probability(
            s, n_trials=b["n_trials"], trial_sharpe_variance=b["trial_sharpe_variance"],
            sample_length=b["sample_length"], skew=b["skew"], kurtosis=b["raw_kurtosis"])
    return phi, b


@pytest.mark.skipif(not os.path.exists(R3), reason="R3 record not present")
def test_the_solved_sharpe_reproduces_the_target_probability():
    sig = _load_r3()["signals"][0]
    phi, basis = _phi_for(sig)
    s = solve_required_sharpe(phi, target=0.97)
    assert s is not None
    assert phi(s) == pytest.approx(0.97, abs=1e-6)


@pytest.mark.skipif(not os.path.exists(R3), reason="R3 record not present")
def test_the_solved_sharpe_sits_above_the_recorded_one():
    sig = _load_r3()["signals"][0]
    phi, basis = _phi_for(sig)
    s = solve_required_sharpe(phi, target=0.97)
    assert s > basis["per_period_sharpe"]


def test_an_unreachable_target_is_not_measured():
    # a probability that never exceeds 0.5 cannot be pushed to 0.97 by any Sharpe
    assert solve_required_sharpe(lambda s: 0.5, target=0.97) is None


def test_a_missing_probability_is_not_measured():
    # the deflator returns None for an unsupportable input; the solver must not invent a root
    assert solve_required_sharpe(lambda s: None if s < 0 else 1.0, target=0.97) is None


def test_the_solver_is_monotone_insensitive_to_the_bracket():
    a = solve_required_sharpe(lambda s: 1.0 / (1.0 + pow(2.718281828, -s)), target=0.75,
                              lo=-50, hi=50)
    b = solve_required_sharpe(lambda s: 1.0 / (1.0 + pow(2.718281828, -s)), target=0.75,
                              lo=-5, hi=5)
    assert a == pytest.approx(b, abs=1e-6)
