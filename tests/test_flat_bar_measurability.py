"""A strategy that cannot operate on a series must say NOT MEASURED, not 0.00%.

THE DEFECT THIS PINS
--------------------
`QuoteLadder` quotes a bid and an ask around a reservation price and fills when the
bar's range reaches them:

    if bar.low  <= q["bid"]:  -> buy
    if bar.high >= q["ask"]:  -> sell

FRED's SP500 series carries ONE value per day, so every bar is FLAT
(open == high == low == close == mid). Then `mid <= mid - spread/2` is false for any
positive spread, and the bot can never fire.

The harness reported that as `total_return = 0.0` and `trades = 0`. Read at face value
that says "this strategy broke even over ten years". The truth is "this strategy was
never exercised". Those are different claims and only one is honest.

The rule, already enforced elsewhere in this portfolio: `None` means NOT MEASURED and is
never rendered as 0. A strategy that needs intrabar range, run on a series that has none,
must report NOT MEASURED with a reason.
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
from mql5bots.quote_ladder import QuoteLadder  # noqa: E402
from harness import evaluate as ev  # noqa: E402

HOUR = 3600
DAY = 86400


def _flat_bars(n: int = 300, start: float = 2000.0, drift: float = 0.0015):
    """One value per bar, exactly as FRED daily closes arrive."""
    out, px, t0 = [], start, 1_600_000_000
    for i in range(n):
        px = px * (1.0 + drift * (1 if i % 3 else -1))
        out.append(Bar(time=t0 + i * DAY, open=px, high=px, low=px, close=px,
                       tick_volume=100.0))
    return out


def _ranged_bars(n: int = 300, start: float = 2000.0, drift: float = 0.0015):
    """Same series but WITH intrabar range, as a real intraday feed would give."""
    out, px, t0 = [], start, 1_600_000_000
    for i in range(n):
        px = px * (1.0 + drift * (1 if i % 3 else -1))
        out.append(Bar(time=t0 + i * DAY, open=px, high=px * 1.02, low=px * 0.98,
                       close=px, tick_volume=100.0))
    return out


class _SimpleEntry:
    name = "simple_entry"
    limits = RiskLimits()

    def on_bar(self, bar, history, account):
        if account.positions:
            return Decision(action="hold")
        return Decision(action="buy", lots=0.1, stop=bar.close * 0.9, reason="t")

    def params(self):
        return {}

    def set_params(self, params):
        pass


# --------------------------------------------------------------------------- the defect


def test_quote_ladder_needs_intrabar_range_declared():
    """The requirement must be DECLARED, not inferred from a silent zero."""
    assert getattr(QuoteLadder, "requires_intrabar_range", False) is True


def test_flat_series_is_not_measured_for_a_range_dependent_strategy():
    res = ev.run_e2e(QuoteLadder, _flat_bars())
    assert res.metrics["total_return"] is None, (
        "a strategy that cannot fire on flat bars must report NOT MEASURED, "
        "not 0.0; got %r" % res.metrics["total_return"])
    assert res.metrics.get("measurable") is False
    assert res.metrics.get("not_measured_reason"), "a reason must be recorded"
    assert "flat" in res.metrics["not_measured_reason"].lower()


def test_flat_series_never_reports_a_sharpe_either():
    res = ev.run_e2e(QuoteLadder, _flat_bars())
    assert res.metrics["sharpe"] is None
    assert res.metrics["psr"] is None


def test_a_strategy_without_the_requirement_is_unaffected_on_flat_bars():
    """Regression guard: everything else must still measure normally."""
    res = ev.run_e2e(_SimpleEntry, _flat_bars())
    assert res.metrics["total_return"] is not None
    assert res.metrics.get("measurable") is not False


def test_range_dependent_strategy_measures_normally_when_range_exists():
    """The guard must not become a blanket excuse for never measuring."""
    res = ev.run_e2e(QuoteLadder, _ranged_bars())
    assert res.metrics.get("measurable") is not False
    assert res.metrics["total_return"] is not None


def test_flatness_is_detected_from_the_series_not_the_strategy_name():
    """Detection must be structural: compare high/low across the whole series."""
    assert ev.series_has_intrabar_range(_flat_bars()) is False
    assert ev.series_has_intrabar_range(_ranged_bars()) is True
    # a single ranged bar out of many is still a ranged series
    mostly_flat = _flat_bars()
    mostly_flat[10] = Bar(time=mostly_flat[10].time, open=2000.0, high=2100.0,
                          low=1900.0, close=2000.0, tick_volume=1.0)
    assert ev.series_has_intrabar_range(mostly_flat) is True
