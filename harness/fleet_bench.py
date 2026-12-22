"""
Fleet benchmark: run EVERY registered strategy over one bar series and tabulate the results.

WHY THIS EXISTS: the fleet ships several strategies in parallel, and a benchmark that hardcodes
the list goes stale the moment a sibling module adds one. This module discovers strategies from
`mql5bots.registry` and executes each through `harness.evaluate.run_e2e`, so a newly registered
strategy is covered automatically and a missing one is visible.

THE HONESTY RULE, enforced end to end
-------------------------------------
`None` means NOT MEASURED and is never rendered as `0`. `run_e2e` already returns `None` for a
strategy that DECLARES `requires_intrabar_range` when the series is FLAT (open == high == low ==
close): it was never exercised, and `0.0` would read as "broke even". `bench_fleet` preserves
those `None`s and `to_markdown` renders them as the literal `NOT MEASURED`. A strategy that
raises before it can be measured is likewise reported NOT MEASURED with a reason, never dropped
and never zeroed.

Every figure is a synthetic-fixture artifact of the simulation, not a performance claim.
"""
from __future__ import annotations

from typing import Dict, Mapping, Optional, Sequence

from mql5bots.core import Bar, RiskLimits
from mql5bots import registry

from harness.evaluate import run_e2e

#: The exact string a not-measured metric renders as. Never a number.
NOT_MEASURED = "NOT MEASURED"

#: Columns of the markdown table, in order. `strategy` is the row key, not a metric.
_METRIC_COLUMNS = ("trades", "total_return", "sharpe", "max_drawdown",
                   "profit_factor", "psr")

#: Canonical metric keys a NOT MEASURED result carries, so every row has the same schema.
_METRIC_KEYS = ("trades", "total_return", "sharpe", "psr", "max_drawdown",
                "profit_factor", "hit_rate", "final_equity", "bars_per_year",
                "bars_per_day")


def _not_measured(reason: str) -> Dict[str, Optional[float]]:
    """A schema-complete metrics mapping for a strategy that could not be measured at all."""
    metrics: Dict[str, Optional[float]] = {k: None for k in _METRIC_KEYS}
    metrics["measurable"] = False          # type: ignore[assignment]
    metrics["not_measured_reason"] = reason  # type: ignore[assignment]
    return metrics


def bench_fleet(bars: Sequence[Bar],
                limits: Optional[RiskLimits] = None) -> Dict[str, Dict[str, Optional[float]]]:
    """Run EVERY registered strategy through `run_e2e` over `bars`.

    Returns `{strategy_name: metrics}`, ordered by strategy name for a stable report. A strategy
    that raises before `run_e2e` can produce a result (bad limits, a broken constructor) is
    recorded as NOT MEASURED with the failure as its reason — the fleet report stays complete
    and one bad strategy cannot hide the rest.
    """
    series = list(bars)
    results: Dict[str, Dict[str, Optional[float]]] = {}
    for name, cls in sorted(registry.all_strategies().items()):
        try:
            res = run_e2e(cls, series, limits=limits)
        except Exception as exc:                     # noqa: BLE001 - reported, not hidden
            results[name] = _not_measured(
                "run_e2e raised %s: %s" % (type(exc).__name__, exc))
            continue
        results[name] = dict(res.metrics)
    return results


def _cell(key: str, value: Optional[float]) -> str:
    """One table cell. A `None` metric is NOT MEASURED — never `0`."""
    if value is None:
        return NOT_MEASURED
    if key == "trades":
        return "%d" % int(round(value))
    return "%.4f" % value


def _measured_cell(metrics: Mapping[str, Optional[float]]) -> str:
    """`no` only when a run explicitly reports itself unmeasurable; otherwise `yes`."""
    return "no" if metrics.get("measurable") is False else "yes"


def to_markdown(results: Mapping[str, Mapping[str, Optional[float]]]) -> str:
    """Render `{strategy: metrics}` (from `bench_fleet`) as a markdown table.

    Any metric whose value is `None` prints as the literal `NOT MEASURED`. A genuinely measured
    `0.0` still prints as a number, so "not measured" and "measured zero" are never confused.
    """
    header = "| strategy | " + " | ".join(_METRIC_COLUMNS) + " | measured |"
    rule = "|" + "---|" * (len(_METRIC_COLUMNS) + 2)
    lines = [header, rule]
    for name in results:
        metrics = results[name]
        cells = [_cell(k, metrics.get(k)) for k in _METRIC_COLUMNS]
        lines.append("| %s | %s | %s |" % (name, " | ".join(cells), _measured_cell(metrics)))
    return "\n".join(lines)
