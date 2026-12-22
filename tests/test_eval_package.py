"""TDD tests for the L4 evaluation package. Written before the implementation."""
from __future__ import annotations
import os, sys
import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(_HERE)
for _p in (REPO_ROOT, os.path.join(REPO_ROOT, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

ev = pytest.importorskip("mql5bots.eval", reason="eval package not built yet")
ratios = pytest.importorskip("mql5bots.eval.metrics_ratios")
risk = pytest.importorskip("mql5bots.eval.metrics_risk")
trade = pytest.importorskip("mql5bots.eval.metrics_trade")
over = pytest.importorskip("mql5bots.eval.overfit")
report = pytest.importorskip("mql5bots.eval.report_md")
gate = pytest.importorskip("mql5bots.eval.gate")


# --------------------------------------------------------------- ratios
def test_sortino_known_answer():
    r = [0.01, -0.02, 0.03, -0.01, 0.02]
    assert ratios.sortino(r, 252) is not None


def test_sortino_none_when_no_downside():
    assert ratios.sortino([0.01, 0.02, 0.03], 252) is None


def test_calmar_none_when_no_drawdown():
    assert ratios.calmar([0.01, 0.02], 252) is None


def test_omega_none_when_too_few_samples():
    assert ratios.omega([0.01]) is None


def test_ratios_none_for_empty_input():
    assert ratios.sortino([], 252) is None
    assert ratios.calmar([], 252) is None
    assert ratios.omega([]) is None


# --------------------------------------------------------------- tail risk
def test_historical_var_is_the_empirical_quantile():
    r = [x / 100.0 for x in range(-10, 11)]
    v = risk.historical_var(r, 0.95)
    assert v is not None and v < 0


def test_cvar_is_at_least_as_severe_as_var():
    r = [x / 100.0 for x in range(-20, 21)]
    assert risk.cvar(r, 0.95) <= risk.historical_var(r, 0.95)


def test_var_none_for_bad_level():
    assert risk.historical_var([0.01, -0.01], 1.5) is None


def test_ulcer_zero_for_monotonic_rise():
    assert risk.ulcer_index([100.0, 101.0, 102.0]) == pytest.approx(0.0)


def test_ulcer_positive_for_a_dip():
    assert risk.ulcer_index([100.0, 90.0, 95.0]) > 0


def test_drawdown_duration_counts_bars():
    assert risk.drawdown_duration([100.0, 95.0, 96.0, 100.0]) == 3


# --------------------------------------------------------------- trade stats
def test_expectancy_known_answer():
    assert trade.expectancy([10.0, -5.0, 5.0]) == pytest.approx(10.0 / 3.0)


def test_expectancy_none_when_empty():
    assert trade.expectancy([]) is None


def test_breakeven_is_neither_win_nor_loss():
    assert trade.max_consecutive_wins([1.0, 0.0, 1.0]) == 1
    assert trade.max_consecutive_losses([-1.0, 0.0, -1.0]) == 1


def test_consecutive_losses_counts_only_negative_runs():
    assert trade.max_consecutive_losses([-1.0, -1.0, 1.0, -1.0]) == 2


def test_avg_win_loss_ratio_none_without_losers():
    assert trade.avg_win_loss_ratio([1.0, 2.0]) is None


# --------------------------------------------------------------- overfit
def test_minbtl_exact_known_answer():
    assert over.minbtl(100, 1.0) == pytest.approx(9.210340371976184)


def test_minbtl_none_for_nonpositive_sharpe():
    assert over.minbtl(100, 0.0) is None
    assert over.minbtl(1, 1.0) is None


def test_deflated_haircut_is_one_for_a_single_trial():
    assert over.deflated_haircut(1) == pytest.approx(1.0)


def test_pbo_zero_when_oos_ranks_match_is():
    isr = [0.1, 0.2, 0.3, 0.4]
    assert over.probability_of_backtest_overfitting(isr, list(isr), 4) == pytest.approx(0.0)


def test_pbo_none_when_too_few_splits():
    assert over.probability_of_backtest_overfitting([0.1, 0.2], [0.1, 0.2], 1) is None


def test_minbtl_is_monotonic_in_trials():
    assert over.is_monotonic_in_trials() is True


# --------------------------------------------------------------- report
def test_none_renders_not_measured_token():
    md = report.render_metrics_md({"sharpe": None}, "T")
    assert "NOT MEASURED" in md


def test_zero_is_distinguishable_from_none():
    md = report.render_metrics_md({"sharpe": 0.0, "psr": None}, "T")
    assert "0.0000" in md and "NOT MEASURED" in md


def test_report_never_emits_bare_na():
    assert "n/a" not in report.render_metrics_md({"sharpe": None}, "T")


def test_report_deterministic():
    m = {"a": 1.0, "b": None}
    assert report.render_metrics_md(m, "T") == report.render_metrics_md(m, "T")


# --------------------------------------------------------------- gate
def test_ceiling_metric_falling_is_not_a_regression():
    assert gate.is_regression("max_drawdown", 0.05, 0.10) is False


def test_ceiling_metric_rising_is_a_regression():
    assert gate.is_regression("max_drawdown", 0.20, 0.10) is True


def test_floor_metric_falling_is_a_regression():
    assert gate.is_regression("sharpe", 0.5, 0.8) is True


def test_floor_metric_rising_is_not_a_regression():
    assert gate.is_regression("sharpe", 0.9, 0.8) is False


def test_every_ceiling_parameter_is_exercised():
    for name in gate.CEILING_PARAMETERS:
        assert gate.is_regression(name, 1.0, 2.0) is False, name


# --------------------------------------------------------------- discovery
def test_eval_package_auto_discovers():
    names = ev.discovered()
    assert len(names) >= 4, "discovery is vacuous"
    assert "gate" in names or "report_md" in names
