"""
The objective function must be BLIND to luck and SENSITIVE to concentration.

MEASURED BASIS (12 real-tick grid cells, 2019-2024, EURUSD H1):
  every profitable year — 6 of 6 — earned 100% of its gross profit from a SINGLE trade.
  A fitness function without a concentration term cannot see that. It will rank a
  one-lucky-trade parameter set equal to a genuinely diversified one, because the two
  can share a Sharpe and a drawdown. `evolve()` then selects for the lucky set.

WHAT THIS PINS
  1. `concentration(pnls)` — the largest single winner's share of gross profit.
  2. `_objective()` must be STRICTLY WORSE for a concentrated P&L than for a diversified
     one with the SAME total profit and the SAME loss side. If it is not, evolution is
     optimising the defect this session spent six grid years measuring.
  3. A single-trade P&L is the degenerate case at 1.0 and must be heavily penalised.

The tests use synthetic P&L series and call `_objective` on a hand-built E2EResult, so the
comparison isolates the concentration term from every other metric.

Run: pytest tests/test_objective_concentration.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

from typing import List, Optional

from harness.evaluate import E2EResult, _objective, concentration


def _result(pnls: List[float], sharpe: float = 1.0, max_dd: float = 0.10) -> E2EResult:
    """A minimal E2EResult carrying only what `_objective` reads, plus pnls.

    `_objective` reads metrics['sharpe'], metrics['max_drawdown'] and risk_breaches.
    Concentration is derived from `pnls`, which `run_e2e` also populates.
    """
    return E2EResult(
        strategy="probe",
        bars=len(pnls),
        trades=len(pnls),
        equity=[0.0],
        returns=[],
        pnls=list(pnls),
        metrics={"sharpe": sharpe, "max_drawdown": max_dd},
        risk_breaches=0,
        errors=[],
    )


# --------------------------------------------------------------- the pure statistic

def test_concentration_of_a_single_winner_is_one():
    """One trade is the whole gross profit — the degenerate case."""
    assert concentration([100.0]) == 1.0


def test_concentration_of_even_winners_is_one_over_n():
    """Four equal winners: the largest is a quarter of gross profit."""
    assert abs(concentration([25.0, 25.0, 25.0, 25.0]) - 0.25) < 1e-12


def test_concentration_ignores_losers_and_is_none_when_there_is_no_gross_profit():
    """No winners -> undefined, reported as None (NOT 0.0 — that would read as 'diversified')."""
    assert concentration([-10.0, -20.0]) is None
    assert concentration([]) is None


def test_concentration_of_the_measured_shape_is_high():
    """The measured shape: many small trades, one that is the entire gross profit."""
    pnls = [227.21] + [0.0] * 20
    assert concentration(pnls) == 1.0


# --------------------------------------------------------------- the objective must see it

def test_objective_penalises_a_lucky_single_trade_against_a_diversified_peer():
    """Same total profit, same loss side, same sharpe/dd — only the DISTRIBUTION differs.

    Diversified must score STRICTLY better. If this fails, evolution cannot tell the two
    apart and will select the version that this session proved is a coin flip.
    """
    diversified = _result([25.0, 25.0, 25.0, 25.0, -20.0, -20.0])   # max winner = 25%
    lucky = _result([100.0, 0.0, 0.0, 0.0, -20.0, -20.0])           # max winner = 100%

    s_div = _objective(diversified)
    s_lucky = _objective(lucky)

    assert s_div > s_lucky, (
        "a 100 percent concentrated P&L must score strictly worse than a diversified one "
        "with the same total profit; got diversified=%.6f lucky=%.6f" % (s_div, s_lucky))


def test_objective_penalty_is_proportional_not_a_flat_reject():
    """A mildly concentrated book must NOT be scored as badly as a fully concentrated one."""
    mild = _result([60.0, 40.0, -20.0])     # max winner = 60%
    total = _result([100.0, 0.0, -20.0])    # max winner = 100%

    assert _objective(mild) > _objective(total)


def test_objective_is_unchanged_when_concentration_is_undefined():
    """An all-losing run has no gross profit; the term must not crash or invent a value.

    `risk_breaches=0` and sharpe present, so the run is 'usable' by the existing rules and
    the concentration term simply does not apply.
    """
    r = _result([-10.0, -20.0])
    s = _objective(r)
    assert s != float("-inf"), "an all-losing but breach-free run is still scoreable"
    assert isinstance(s, float)


def test_objective_still_rejects_a_breaching_run():
    """Pre-existing contract must survive: a breach makes the run unusable."""
    r = _result([10.0, -5.0])
    r.risk_breaches = 1
    assert _objective(r) == float("-inf")


def test_objective_still_rejects_a_run_with_no_sharpe():
    """Pre-existing contract: an unmeasured Sharpe is None, and None is not a number."""
    r = _result([10.0, -5.0], sharpe=None)  # type: ignore[arg-type]
    assert _objective(r) == float("-inf")
