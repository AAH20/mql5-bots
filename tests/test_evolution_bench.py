"""
Tests for the multi-fixture evolution benchmark (harness/evolution_bench.py).

Written FIRST (TDD iron law): the module does not exist yet, so the import fails RED.

These tests pin the defining property of an honest evolution benchmark: it must discount its
own search effort. `deflated_haircut_score() < raw_objective()` is asserted as a STRICT
inequality on a real run, and a deterministic detector test proves the assertion has teeth
(a run with no effective trials is flagged as broken).
"""
from __future__ import annotations

import pytest

from mql5bots.core import ConfigError
from mql5bots.registry import get

from harness.evaluate import EvolutionResult, deflated_haircut
from harness.market import golden_bars, split_regimes, stress_bars
from harness.evolution_bench import (
    EvolutionBenchResult,
    FixtureEvolution,
    deflated_score,
    penalises_search_effort,
    run_evolution_bench,
)

# Search space kept inside RiskGovernor.set_params() bounds so no ConfigError can escape
# run_e2e before the try block.
SPACE = {"risk_frac": (0.002, 0.010), "lookback": (5.0, 40.0), "atr_mult": (0.5, 3.0)}

GENERATIONS = 6
POPULATION = 12
SEED = 20261011


def _fixtures():
    """Three DISTINCT fixtures: different regimes and different lengths."""
    trend, _chop, _shock = split_regimes()
    return [
        ("golden_mixed", golden_bars()),   # 500 bars, mixed regime
        ("crash_shock", stress_bars()),    # 400 bars, shock regime
        ("trend", trend),                  # 300 bars, trend regime
    ]


@pytest.fixture(scope="module")
def bench():
    return run_evolution_bench(get("risk_governor"), _fixtures(), space=SPACE,
                               generations=GENERATIONS, population=POPULATION, seed=SEED)


@pytest.mark.e2e
def test_bench_runs_evolve_once_per_distinct_fixture(bench):
    assert isinstance(bench, EvolutionBenchResult)
    assert len(bench.per_fixture) == 3
    assert [fe.fixture for fe in bench.per_fixture] == ["golden_mixed", "crash_shock", "trend"]
    for fe in bench.per_fixture:
        assert isinstance(fe, FixtureEvolution)
        assert isinstance(fe.result, EvolutionResult)
        assert fe.result.trials > 0


@pytest.mark.e2e
def test_fixtures_are_genuinely_distinct(bench):
    # A benchmark that relabels one series N times is not multi-fixture.
    prints = {fe.fingerprint for fe in bench.per_fixture}
    assert len(prints) == len(bench.per_fixture)
    lengths = {fe.bars_len for fe in bench.per_fixture}
    assert len(lengths) == len(bench.per_fixture)


@pytest.mark.e2e
def test_reported_trials_are_the_real_sum_of_search_effort(bench):
    assert bench.trials == sum(fe.result.trials for fe in bench.per_fixture)
    # More than one evaluation per fixture -> the count reflects real search, not a claim.
    assert bench.trials > len(bench.per_fixture)
    # evolve() counts exactly one trial per individual per generation.
    assert bench.trials == GENERATIONS * POPULATION * len(bench.per_fixture)


@pytest.mark.e2e
def test_deflated_haircut_is_strictly_below_raw_objective(bench):
    # DEFINING ASSERTION: an evolution that does not penalise its own search effort is broken.
    assert bench.raw_objective > 0.0
    assert bench.trials > 1
    assert bench.deflated_haircut_score() < bench.raw_objective
    assert bench.penalises_search_effort() is True
    # And the deflated score is exactly the raw objective divided by the documented haircut.
    assert bench.deflated_haircut_score() == pytest.approx(
        bench.raw_objective / deflated_haircut(bench.trials))


def test_evolution_that_does_not_penalise_search_effort_is_detected():
    # A "haircut" of 1.0 (no effective trials) leaves the score equal to the raw objective,
    # which must be reported as NOT penalised -> the strict assertion above would fail.
    raw = 21.19
    assert deflated_haircut(1) == 1.0
    assert penalises_search_effort(raw, 1) is False
    assert penalises_search_effort(raw, 0) is False
    # With real effort the penalty is real and strictly below the raw objective.
    assert penalises_search_effort(raw, 72) is True
    assert deflated_score(raw, 72) < raw


@pytest.mark.e2e
def test_bench_is_deterministic():
    a = run_evolution_bench(get("risk_governor"), _fixtures(), space=SPACE,
                            generations=3, population=6, seed=7)
    b = run_evolution_bench(get("risk_governor"), _fixtures(), space=SPACE,
                            generations=3, population=6, seed=7)
    assert [fe.result.best_params for fe in a.per_fixture] == \
           [fe.result.best_params for fe in b.per_fixture]
    assert a.raw_objective == b.raw_objective
    assert a.trials == b.trials


def test_empty_fixture_list_is_rejected():
    with pytest.raises(ConfigError):
        run_evolution_bench(get("risk_governor"), [], space=SPACE)
