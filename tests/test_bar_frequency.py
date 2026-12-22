"""Bar-frequency awareness in the evaluation harness.

THE DEFECT THIS PINS
--------------------
`harness/evaluate.py` assumed every bar series was HOURLY:

  * `sharpe(rets)` defaulted to `periods_per_year = TRADING_DAYS * BARS_PER_DAY`
    = 252 * 24 = 6048.
  * `if i % BARS_PER_DAY == 0: day_start = equity` reset the daily-loss window
    every 24 bars.

Run that over DAILY bars and both go wrong:

  * Sharpe is inflated by sqrt(6048 / 252) = sqrt(24) = 4.899x. The real-data fleet
    run reported `audit_trail sharpe=3.7610`; at daily frequency the honest figure is
    about 0.77. A 4.9x overstatement in a metric shown to buyers is exactly the kind
    of number that must never leave the building.
  * The `max_daily_loss` gate spanned 24 DAYS instead of one, so the risk limit that
    the risk governor exists to enforce was effectively 24x looser than documented.

Both are the same root cause: the bar frequency was never inferred, it was assumed.
These tests fail against the current code and pass once the frequency is derived from
the bars' own timestamps.
"""
from __future__ import annotations

import os
import sys

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(_HERE)
for _p in (REPO_ROOT, os.path.join(REPO_ROOT, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from mql5bots.core import Bar, Decision, RiskLimits  # noqa: E402
from harness import evaluate as ev  # noqa: E402

HOUR = 3600
DAY = 86400
WEEK = 7 * DAY


# --------------------------------------------------------------------------- helpers


def _bars(n: int, spacing: int, start: float = 2000.0, drift: float = 0.0015):
    """Deterministic bars with a fixed time spacing and a mild upward drift."""
    out = []
    px = start
    t0 = 1_600_000_000
    for i in range(n):
        px = px * (1.0 + drift * (1 if i % 3 else -1))
        out.append(Bar(time=t0 + i * spacing, open=px, high=px * 1.001,
                       low=px * 0.999, close=px, tick_volume=100.0))
    return out


class _EveryEntry:
    """Enters whenever flat, with a mandatory stop. Deterministic, no tuning."""

    name = "every_entry"
    limits = RiskLimits()

    def on_bar(self, bar, history, account):
        if account.positions:
            return Decision(action="hold")
        return Decision(action="buy", lots=0.1, stop=bar.close * 0.90,
                        take=bar.close * 1.30, reason="test-entry")

    def params(self):
        return {}

    def set_params(self, params):
        if params:
            raise ValueError("no params")


# --------------------------------------------------------------------------- inference


def test_infer_periods_per_year_for_hourly_bars_is_6048():
    """Hourly is the harness's historical assumption and must not regress."""
    assert ev.infer_periods_per_year(_bars(80, HOUR)) == 252 * 24


def test_infer_periods_per_year_for_daily_bars_is_252():
    assert ev.infer_periods_per_year(_bars(80, DAY)) == 252


def test_infer_periods_per_year_for_weekly_bars_is_52():
    assert ev.infer_periods_per_year(_bars(80, WEEK)) == 52


def test_infer_periods_per_year_for_four_hour_bars_is_1512():
    assert ev.infer_periods_per_year(_bars(80, 4 * HOUR)) == 252 * 6


def test_infer_periods_per_year_needs_at_least_two_bars():
    assert ev.infer_periods_per_year([]) is None
    assert ev.infer_periods_per_year(_bars(1, DAY)) is None


# --------------------------------------------------------------------------- the bug


def test_daily_bars_annualise_sharpe_at_252_not_6048():
    """The whole point: daily Sharpe must use 252, not the hourly 6048."""
    bars = _bars(500, DAY)
    res = ev.run_e2e(_EveryEntry, bars)

    assert res.metrics["sharpe"] is not None, "need a non-degenerate return series"
    honest = ev.sharpe(res.returns, periods_per_year=252)
    inflated = ev.sharpe(res.returns, periods_per_year=252 * 24)

    assert res.metrics["sharpe"] == pytest.approx(honest, rel=1e-9), (
        "daily bars must annualise at 252; got %r" % res.metrics["sharpe"])
    # and prove the two are genuinely different, so the test has teeth
    assert abs(inflated - honest) > 1e-6
    assert inflated / honest == pytest.approx(24 ** 0.5, rel=1e-6)


def test_hourly_bars_keep_the_historical_6048_annualisation():
    """Regression guard: the synthetic fixture must behave exactly as before."""
    bars = _bars(500, HOUR)
    res = ev.run_e2e(_EveryEntry, bars)
    assert res.metrics["sharpe"] == pytest.approx(
        ev.sharpe(res.returns, periods_per_year=252 * 24), rel=1e-9)


def test_daily_bars_reset_the_daily_loss_window_every_bar():
    """On daily bars the daily-loss window spans ONE bar, not 24."""
    assert ev.infer_bars_per_day(_bars(80, DAY)) == 1
    assert ev.infer_bars_per_day(_bars(80, HOUR)) == 24
    # A weekly bar is 1/7 of a day, not 0.2 — the spec here was wrong first time round.
    assert ev.infer_bars_per_day(_bars(80, WEEK)) == pytest.approx(1.0 / 7.0, rel=1e-6)


def test_weekly_bars_annualise_on_the_calendar_not_on_trading_days():
    """252 trading days / 7 = 36, but there are 52 WEEKS in a year.

    Bars longer than a day must annualise on the calendar; intraday and daily bars on
    trading days. Using one formula for both is how 52 silently becomes 36.
    """
    assert ev.infer_periods_per_year(_bars(80, WEEK)) == 52
    # a 30-day bar is ~12 per year, again calendar-based
    assert ev.infer_periods_per_year(_bars(80, 30 * DAY)) == 12


def test_run_e2e_reports_the_frequency_it_used():
    """The frequency must be visible on the result, never implicit."""
    res = ev.run_e2e(_EveryEntry, _bars(300, DAY))
    assert res.metrics.get("bars_per_year") == 252
    assert res.metrics.get("bars_per_day") == pytest.approx(1.0, rel=1e-6)


def test_irregular_timestamps_use_the_median_spacing():
    """Real feeds have gaps (weekends, holidays). The median must decide."""
    bars = _bars(120, DAY)
    # punch in a few long gaps, as a holiday/weekend feed would
    for i in (30, 60, 90):
        for j in range(i, len(bars)):
            bars[j] = Bar(time=bars[j].time + 5 * DAY, open=bars[j].open,
                          high=bars[j].high, low=bars[j].low, close=bars[j].close,
                          tick_volume=bars[j].tick_volume)
    assert ev.infer_bars_per_day(bars) == 1
