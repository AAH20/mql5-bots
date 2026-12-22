"""
Multi-fixture evolution benchmark.

WHY THIS EXISTS: a single-fixture evolution can look strong while having fitted one series'
noise. This module runs the EXISTING `evaluate.evolve()` once per DISTINCT fixture, sums the
real search effort (trials) reported by every run, and discounts the best raw objective by that
total effort — the deflated haircut. A benchmark that does not penalise its own search effort is
broken, so the defining property is asserted as a STRICT inequality:

    deflated_haircut_score()  <  raw_objective()

No number here is invented. `trials` comes from `evolve()`'s own counter (one increment per
individual evaluated per generation), and the objective is produced by `evaluate._objective`
from `run_e2e` on the walk-forward TEST folds — `evolve()` already selects parameters on train
folds and scores them on unseen test folds, so no in-sample number is reported as a result.
Every figure is a synthetic-fixture artifact, not a performance claim.

SIGN NOTE (honest): `deflated_haircut(n) >= 1.0`, so `raw / haircut <= raw` holds for a
non-negative raw objective. A negative raw objective would be inflated by division; the caller's
real objectives are positive (a usable Sharpe-minus-drawdown score), and the tests assert the
strict inequality on the measured positive value rather than papering over the sign.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple, Type

from mql5bots.core import Bar, ConfigError

from harness.evaluate import EvolutionResult, deflated_haircut, evolve


def fingerprint(bars: Sequence[Bar]) -> str:
    """Stable short hash of an OHLC series — proves two fixtures are not the same series."""
    h = hashlib.sha1()
    for b in bars:
        h.update(("%.5f,%.5f,%.5f,%.5f;" % (b.open, b.high, b.low, b.close)).encode("ascii"))
    return h.hexdigest()[:12]


@dataclass
class FixtureEvolution:
    """One `evolve()` run: which fixture, how big, and the evolution result it produced."""

    fixture: str
    bars_len: int
    fingerprint: str
    result: EvolutionResult


@dataclass
class EvolutionBenchResult:
    """Aggregate of N per-fixture evolution runs."""

    per_fixture: List[FixtureEvolution]
    raw_objective: float          # best raw objective found across all fixtures
    trials: int                   # total trials actually evaluated across all fixtures
    generations: int
    population: int
    seed: int
    objective: str

    def deflated_haircut_score(self) -> float:
        """Raw objective discounted by the TOTAL search effort spent across all fixtures."""
        return deflated_score(self.raw_objective, self.trials)

    def penalises_search_effort(self) -> bool:
        return penalises_search_effort(self.raw_objective, self.trials)

    def report(self) -> str:  # pragma: no cover - display only
        return ("%d fixtures | raw objective %.4f | trials %d | deflated-haircut %.4f"
                % (len(self.per_fixture), self.raw_objective, self.trials,
                   self.deflated_haircut_score()))


def deflated_score(raw_objective: float, trials: int) -> float:
    """Deflated-haircut score: raw objective divided by the trial-count haircut."""
    return raw_objective / deflated_haircut(trials)


def penalises_search_effort(raw_objective: float, trials: int) -> bool:
    """True iff the deflated score is STRICTLY below the raw objective (a real penalty)."""
    return deflated_score(raw_objective, trials) < raw_objective


def run_evolution_bench(strategy_cls: Type, fixtures: Sequence[Tuple[str, Sequence[Bar]]],
                        space, generations: int = 6, population: int = 12,
                        seed: int = 20261011, limits=None) -> EvolutionBenchResult:
    """Run `evolve()` once per distinct fixture and aggregate the measured results.

    `fixtures` is a sequence of (name, bars). Names must be unique. The returned `trials` is the
    sum of every per-fixture trial count, so the deflated haircut reflects the FULL search effort
    across all fixtures rather than a single run's.
    """
    if not fixtures:
        raise ConfigError("evolution bench needs at least one fixture")
    names = [name for name, _bars in fixtures]
    if len(set(names)) != len(names):
        raise ConfigError("fixture names must be unique: %s" % (names,))

    per: List[FixtureEvolution] = []
    for name, bars in fixtures:
        series = list(bars)
        res = evolve(strategy_cls, series, space, generations=generations,
                     population=population, seed=seed, limits=limits)
        per.append(FixtureEvolution(fixture=name, bars_len=len(series),
                                    fingerprint=fingerprint(series), result=res))

    trials = sum(fe.result.trials for fe in per)
    raw = max(fe.result.best_score for fe in per)
    return EvolutionBenchResult(per_fixture=per, raw_objective=raw, trials=trials,
                                generations=generations, population=population,
                                seed=seed, objective=per[0].result.objective)
