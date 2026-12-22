"""End-to-end test of the ladder's evaluation path: registry -> harness.evaluate.run_e2e.

WHAT THIS PINS
--------------
The ladder is only worth anything if its evaluation path is real end to end:

  * the fleet registry must actually carry a fleet (>= 4 strategies), so "every strategy
    was tested" is not vacuously true over an empty or one-element registry;
  * `run_e2e` must return a structured `E2EResult` with a `metrics` dict for EVERY
    registered strategy — not a bare number, not a silent None;
  * a strategy that DECLARES it needs intrabar range, run over a FLAT (close-only) series,
    must report NOT MEASURED (`total_return is None`, `measurable is False`) with a reason —
    never `0.0`, which would read as "broke even" when the truth is "never exercised";
  * bar frequency must be INFERRED from the series: DAILY-spaced bars annualise at 252,
    HOURLY-spaced bars at 6048. Assuming hourly inflates a daily Sharpe by sqrt(24);
  * two runs over the same bars must agree exactly (hermetic, no wall-clock or RNG drift).

Everything here uses the existing public API only, and reuses harness.market.make_bars'
deterministic generator — no fabricated market data.
"""
from __future__ import annotations

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(_HERE)
for _p in (REPO_ROOT, os.path.join(REPO_ROOT, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from mql5bots.core import Bar  # noqa: E402
from mql5bots import registry  # noqa: E402
from harness import evaluate as ev  # noqa: E402
from harness.market import make_bars  # noqa: E402

HOUR = 3_600
DAY = 86_400
TRADING_DAYS = 252
HOURLY_BARS_PER_YEAR = 252 * 24  # 6048 — the historical hourly default


# --------------------------------------------------------------------------- helpers


def _strategies():
    """Every registered strategy class, keyed by name (discovery is idempotent)."""
    return registry.all_strategies()


def _golden_bars():
    """The canonical deterministic series, straight from the generator."""
    return make_bars(n=500, seed=20261011, regime="mixed")


def _flat_bars(n: int = 300, seed: int = 20261011):
    """A close-only series (high == low on every bar), derived deterministically.

    Flattening the generator's bars to their closes reproduces a one-value-per-bar feed
    (FRED-style daily closes) while keeping the series reproducible.
    """
    return [Bar(time=b.time, open=b.close, high=b.close, low=b.close, close=b.close,
                tick_volume=b.tick_volume)
            for b in make_bars(n=n, seed=seed, regime="mixed")]


def _respace(bars, step):
    """Same OHLC, re-timed at a fixed spacing.

    The only way to move a series between bar frequencies without inventing prices:
    the generator emits hourly-spaced bars, so DAILY-spaced bars are those bars at a
    86400s spacing.
    """
    t0 = bars[0].time
    return [Bar(time=t0 + i * step, open=b.open, high=b.high, low=b.low, close=b.close,
                tick_volume=b.tick_volume)
            for i, b in enumerate(bars)]


# --------------------------------------------------------------------------- (1) non-vacuity


def test_registry_carries_at_least_four_strategies():
    """The fleet must be non-trivial, or "every strategy passed" means nothing."""
    strat = _strategies()
    assert len(strat) >= 4, (
        "registry must expose a real fleet, got %d: %r" % (len(strat), sorted(strat)))
    assert all(isinstance(name, str) and name for name in strat), (
        "every registered strategy must have a non-empty name: %r" % sorted(strat))


# --------------------------------------------------------------------------- (2) every strategy


def test_run_e2e_returns_an_e2e_result_with_metrics_for_every_strategy():
    """One deterministic series, every registered strategy, a structured result each."""
    bars = _golden_bars()
    strat = _strategies()
    assert strat, "non-vacuity: no registered strategies to evaluate"

    for name, cls in sorted(strat.items()):
        res = ev.run_e2e(cls, bars)
        assert isinstance(res, ev.E2EResult), "%s did not return an E2EResult" % name
        assert isinstance(res.metrics, dict), "%s returned metrics %r" % (name, type(res.metrics))
        assert res.metrics, "%s returned an empty metrics dict" % name
        for key in ("total_return", "sharpe", "max_drawdown", "trades", "measurable"):
            assert key in res.metrics, "%s is missing metric %r" % (name, key)
        assert res.bars == len(bars), "%s reported bars=%r" % (name, res.bars)
        assert res.strategy, "%s produced an unnamed result" % name


# --------------------------------------------------------------------------- (3) flat series


def test_range_dependent_strategy_over_a_flat_series_is_not_measured():
    """A strategy that cannot fire on flat bars says NOT MEASURED, never 0.0."""
    ranged = {name: cls for name, cls in _strategies().items()
              if getattr(cls, "requires_intrabar_range", False)}
    assert ranged, (
        "no registered strategy declares requires_intrabar_range; "
        "the guard cannot be exercised")

    flat = _flat_bars()
    assert ev.series_has_intrabar_range(flat) is False, "the fixture must be flat"

    for name, cls in sorted(ranged.items()):
        res = ev.run_e2e(cls, flat)
        total_return = res.metrics["total_return"]
        assert total_return is None, (
            "%s cannot fill on a flat series, so total_return must be None "
            "(NOT MEASURED); got %r" % (name, total_return))
        # The whole point: an unexercised run is never rendered as a break-even 0.0.
        assert total_return != 0.0, (
            "%s reported 0.0 for an unexercised run — that reads as 'broke even'" % name)
        assert res.metrics.get("measurable") is False, (
            "%s must be flagged measurable=False on flat bars" % name)
        reason = res.metrics.get("not_measured_reason")
        assert reason, "%s must record WHY it was not measured" % name


# --------------------------------------------------------------------------- (4) frequency


def test_run_e2e_infers_daily_252_and_hourly_6048_bars_per_year():
    """Bar frequency is derived from the timestamps, not assumed hourly."""
    hourly = make_bars(n=200, seed=7, regime="trend")  # the generator is hourly-spaced
    daily = _respace(hourly, DAY)

    strat = _strategies()
    assert strat, "non-vacuity: no registered strategies to evaluate"

    for name, cls in sorted(strat.items()):
        assert ev.run_e2e(cls, daily).metrics["bars_per_year"] == TRADING_DAYS, (
            "%s over daily bars must annualise at 252" % name)
        assert ev.run_e2e(cls, hourly).metrics["bars_per_year"] == HOURLY_BARS_PER_YEAR, (
            "%s over hourly bars must annualise at 6048" % name)


# --------------------------------------------------------------------------- (5) determinism


def test_results_are_deterministic_across_two_runs():
    """Same bars, same code -> identical result. No RNG, no wall-clock, no drift."""
    bars = _golden_bars()
    strat = _strategies()
    assert strat, "non-vacuity: no registered strategies to evaluate"

    for name, cls in sorted(strat.items()):
        first = ev.run_e2e(cls, bars)
        second = ev.run_e2e(cls, bars)
        assert first.metrics == second.metrics, "%s: metrics differ between runs" % name
        assert first.equity == second.equity, "%s: equity curve differs between runs" % name
        assert first.pnls == second.pnls, "%s: trade P&Ls differ between runs" % name
        assert first.trades == second.trades, "%s: trade count differs between runs" % name
        assert first == second, "%s: E2EResult differs between runs" % name
