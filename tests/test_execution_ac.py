"""
TDD contract for bot #3 — Execution Scheduling (Almgren-Chriss).

Written before the implementation. This is an execution tool, not a signal: it slices a large
order across a horizon to reduce market impact, under a participation cap.
"""
from __future__ import annotations

import pytest

from harness.market import golden_bars
from mql5bots.core import ConfigError
from mql5bots.execution_almgren_chriss import ExecutionScheduler


def test_schedule_sums_to_the_total_order_size():
    s = ExecutionScheduler()
    plan = s.schedule(total_lots=10.0, horizon_bars=5, sigma=0.02, avg_bar_volume=1000.0)
    assert len(plan) == 5
    assert sum(plan) == pytest.approx(10.0, rel=1e-6)


def test_every_slice_respects_the_participation_cap():
    s = ExecutionScheduler(participation_cap=0.05)      # <=5% of bar volume per slice
    # order is FILLABLE: cap*volume*horizon = 0.05*100*4 = 20 lots >= 10
    plan = s.schedule(total_lots=10.0, horizon_bars=4, sigma=0.01, avg_bar_volume=100.0)
    assert max(plan) <= 0.05 * 100.0 + 1e-9


def test_higher_volatility_front_loads_the_schedule():
    """Almgren-Chriss: impact risk grows with volatility, so trade sooner."""
    s = ExecutionScheduler()
    calm = s.schedule(10.0, 6, sigma=0.005, avg_bar_volume=1e9)
    wild = s.schedule(10.0, 6, sigma=0.05, avg_bar_volume=1e9)
    assert wild[0] > calm[0]
    assert sum(wild) == pytest.approx(sum(calm), rel=1e-6)


def test_lower_risk_aversion_spreads_the_schedule_more_evenly():
    aggressive = ExecutionScheduler(risk_aversion=1.0).schedule(10.0, 5, 0.02, 1e9)
    passive = ExecutionScheduler(risk_aversion=0.01).schedule(10.0, 5, 0.02, 1e9)
    spread_aggressive = max(aggressive) - min(aggressive)
    spread_passive = max(passive) - min(passive)
    assert spread_aggressive > spread_passive


def test_rejects_a_non_positive_total_size():
    with pytest.raises(ConfigError):
        ExecutionScheduler().schedule(total_lots=0.0, horizon_bars=5, sigma=0.02,
                                      avg_bar_volume=100.0)


def test_rejects_a_non_positive_horizon():
    with pytest.raises(ConfigError):
        ExecutionScheduler().schedule(total_lots=1.0, horizon_bars=0, sigma=0.02,
                                      avg_bar_volume=100.0)


def test_rejects_non_positive_volatility():
    with pytest.raises(ConfigError):
        ExecutionScheduler().schedule(total_lots=1.0, horizon_bars=5, sigma=0.0,
                                      avg_bar_volume=100.0)


def test_rejects_a_cap_that_makes_the_order_unfillable():
    """If the participation cap cannot absorb the order in the horizon, say so — do not silently overfill."""
    with pytest.raises(ConfigError):
        ExecutionScheduler(participation_cap=0.001).schedule(
            total_lots=1000.0, horizon_bars=2, sigma=0.02, avg_bar_volume=100.0)


def test_is_deterministic():
    s = ExecutionScheduler()
    a = s.schedule(7.0, 5, 0.02, 500.0)
    b = s.schedule(7.0, 5, 0.02, 500.0)
    assert a == b


def test_progress_never_decreases():
    """A schedule must be a monotone release, never negative slices."""
    plan = ExecutionScheduler().schedule(10.0, 8, 0.03, 1e9)
    assert all(x >= 0.0 for x in plan)
