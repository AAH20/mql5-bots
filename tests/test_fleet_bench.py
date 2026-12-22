"""
Tests for the fleet benchmark (harness/fleet_bench.py).

Written FIRST (TDD iron law): the module does not exist yet, so the import fails RED.

DEFINING PROPERTY
-----------------
A benchmark that runs EVERY registered strategy must never launder an unexercised strategy
into a measured zero. A strategy that DECLARES `requires_intrabar_range` and is handed a FLAT
series (open == high == low == close) was never exercised; its metrics must surface as
NOT MEASURED (None) end to end — from `evaluate.run_e2e`, through `bench_fleet`, into
`to_markdown` — and never as `0`, which would read as "broke even".

The suite is deliberately registry-driven: it discovers the strategies under test rather than
hardcoding a list, so a strategy added in a sibling module is covered automatically.
"""
from __future__ import annotations

import pytest

from mql5bots import registry
from mql5bots.core import Bar

from harness.fleet_bench import NOT_MEASURED, bench_fleet, to_markdown

DAY = 86_400


def _flat_bars(n: int = 300, start: float = 2000.0, drift: float = 0.0015):
    """One value per bar: open == high == low == close, exactly as a close-only feed arrives.

    Deliberately NON-constant (it drifts) so a strategy that does not need intrabar range can
    still be measured — the series is flat in RANGE, not in price.
    """
    out, px, t0 = [], start, 1_600_000_000
    for i in range(n):
        px = px * (1.0 + drift * (1 if i % 3 else -1))
        out.append(Bar(time=t0 + i * DAY, open=px, high=px, low=px, close=px,
                       tick_volume=100.0))
    return out


def _range_dependent():
    """Registered strategies that declare they fill on intrabar range."""
    return sorted(n for n, cls in registry.all_strategies().items()
                  if getattr(cls, "requires_intrabar_range", False))


@pytest.fixture(scope="module")
def golden():
    from harness.market import golden_bars
    return golden_bars()


# --------------------------------------------------------------------------- non-vacuity


def test_registry_is_not_vacuous():
    """A fleet benchmark over fewer than four strategies proves nothing."""
    found = registry.all_strategies()
    assert len(found) >= 4, (
        "a fleet benchmark over fewer than 4 strategies is vacuous; got %d: %s"
        % (len(found), sorted(found)))


def test_at_least_one_strategy_declares_the_intrabar_requirement():
    """Without a range-dependent strategy the flat-series test below would be vacuous."""
    assert _range_dependent(), (
        "no registered strategy declares requires_intrabar_range — the NOT MEASURED path "
        "would never be exercised by these tests")


# --------------------------------------------------------------------------- coverage


@pytest.mark.e2e
def test_bench_covers_every_registered_strategy(golden):
    results = bench_fleet(golden)
    assert set(results) == set(registry.all_strategies()), (
        "the benchmark must run EVERY registered strategy; missing: %s"
        % sorted(set(registry.all_strategies()) - set(results)))


@pytest.mark.e2e
def test_each_result_is_a_metrics_mapping(golden):
    for name, metrics in bench_fleet(golden).items():
        assert isinstance(metrics, dict), "%s: metrics must be a dict" % name
        assert "total_return" in metrics
        assert "measurable" in metrics


@pytest.mark.e2e
def test_a_normal_series_measures_at_least_some_strategies(golden):
    """Guard against the whole fleet being reported NOT MEASURED on a healthy series."""
    results = bench_fleet(golden)
    measured = [n for n, m in results.items() if m.get("total_return") is not None]
    assert len(measured) >= 4, "only %d strategies measured on a ranged series: %s" % (
        len(measured), measured)


# --------------------------------------------------------------------------- the defect


@pytest.mark.e2e
def test_flat_series_makes_range_dependent_strategies_report_not_measured():
    """DEFINING ASSERTION: unexercised != broke even. Never a 0.0."""
    range_dep = _range_dependent()
    results = bench_fleet(_flat_bars())
    for name in range_dep:
        m = results[name]
        assert m["total_return"] is None, (
            "%s fills on intrabar range and was handed flat bars — it must report "
            "NOT MEASURED, not %r" % (name, m["total_return"]))
        assert m["sharpe"] is None
        assert m["psr"] is None
        assert m.get("measurable") is False
        assert m.get("not_measured_reason"), "%s must record a reason" % name


@pytest.mark.e2e
def test_flat_series_still_measures_strategies_that_do_not_need_range():
    """The NOT MEASURED rule must not become a blanket excuse for never measuring."""
    results = bench_fleet(_flat_bars())
    plain = [n for n, cls in registry.all_strategies().items()
             if not getattr(cls, "requires_intrabar_range", False)]
    measured = [n for n in plain if results[n].get("total_return") is not None]
    assert measured, "no range-independent strategy was measured on a flat series"


# --------------------------------------------------------------------------- rendering


def test_to_markdown_never_prints_zero_for_a_none_metric():
    """A None metric renders as NOT MEASURED; a genuinely measured 0.0 still prints as 0."""
    results = {
        "phantom": {"trades": None, "total_return": None, "sharpe": None,
                    "max_drawdown": None, "profit_factor": None, "psr": None,
                    "measurable": False, "not_measured_reason": "flat bar series"},
        "real": {"trades": 5.0, "total_return": 0.0, "sharpe": 1.2345,
                 "max_drawdown": 0.1, "profit_factor": 2.0, "psr": 0.9,
                 "measurable": True, "not_measured_reason": None},
    }
    md = to_markdown(results)
    assert md.count(NOT_MEASURED) >= 6, "every None metric must render NOT MEASURED:\n" + md

    rows = [ln for ln in md.splitlines() if ln.startswith("|")]
    phantom = [ln for ln in rows if ln.split("|")[1].strip() == "phantom"]
    assert phantom, "phantom row missing from:\n" + md
    cells = [c.strip() for c in phantom[0].strip().strip("|").split("|")]
    # No cell in a NOT MEASURED row may be a numeric zero.
    for c in cells:
        assert c not in ("0", "0.0", "0.00", "0.0000"), \
            "a None metric was rendered as a zero: %r in %r" % (c, phantom[0])
    assert NOT_MEASURED in cells

    # The distinction that matters: a real 0.0 is allowed; None is not.
    real = [ln for ln in rows if ln.split("|")[1].strip() == "real"][0]
    assert "0.0000" in real, "a measured 0.0 must still render as a number: " + real
    assert NOT_MEASURED not in real


@pytest.mark.e2e
def test_markdown_of_a_flat_run_surfaces_not_measured_in_the_table():
    range_dep = _range_dependent()
    md = to_markdown(bench_fleet(_flat_bars()))
    for name in range_dep:
        row = [ln for ln in md.splitlines() if ln.split("|")[1].strip() == name]
        assert row, "row for %s missing from the table" % name
        assert NOT_MEASURED in row[0], (
            "%s was never exercised on flat bars — its row must read NOT MEASURED:\n%s"
            % (name, row[0]))
