#!/usr/bin/env python3
"""
Measured fleet benchmark report generator.

WHY THIS EXISTS: docs/FLEET.md carries a benchmark table. A table maintained by hand drifts
into fabrication the moment someone types a number instead of running the harness. This tool
re-runs every registered strategy through harness.evaluate.run_e2e and renders ONLY what the
run produced, in one invocation.

THE IRON RULE (enforced here, and pinned by tests/test_report_benchmarks.py): the report may
state a metric only if it was measured in this invocation. When a metric is unavailable
(run_e2e returns None, or the key is absent from the result) the generator REFUSES — it raises
MetricNotMeasured by default. The caller may opt into marker mode, which writes the explicit
token "not measured". There is no code path that invents a number: no placeholder, no zero, no
estimate. This is why the source below contains no performance-shaped numeric literal at all.

PROVENANCE, STATED PLAINLY: the bars come from harness.market, a deterministic SYNTHETIC
fixture. These figures exercise the machinery; they are NOT evidence of live performance and
must never be quoted as such. Real-data validation needs the MT5 Strategy Tester, which is
unavailable on this host (see docs/FLEET.md).

Usage:
    python tools/report_benchmarks.py                 # golden + crash fixtures, marker mode
    python tools/report_benchmarks.py --strict        # refuse if any metric is unmeasured
"""
from __future__ import annotations

import argparse
import os
import sys
from typing import Dict, List, Optional, Sequence, Type

# Make the repo importable when this file is run directly (`python tools/report_benchmarks.py`),
# not only under pytest. conftest.py does the same for tests; this is idempotent with it.
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _path in (os.path.join(_ROOT, "src"), _ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from harness.evaluate import E2EResult, run_e2e
from harness.market import golden_bars, stress_bars
from mql5bots.registry import all_strategies

# The ONLY token this tool may emit in place of an unmeasured metric. Deliberately a phrase —
# not "n/a", not 0 — so an unmeasured cell can never be mistaken for a measurement.
NOT_MEASURED = "not measured"

BANNER = (
    "> **Synthetic fixture — not evidence of live performance.** Every figure below was "
    "produced by harness.evaluate.run_e2e on a deterministic synthetic bar series. Sharpe and "
    "annualisation figures are artifacts of the generator; real-data validation requires the "
    "MT5 Strategy Tester, which is unavailable on this host."
)

# Columns in the order docs/FLEET.md presents them. Each metric column maps 1:1 to a key in
# E2EResult.metrics, so a column can only ever be filled from a real measurement.
COLUMNS = ("strategy", "trades", "return", "sharpe", "maxDD", "PF", "PSR", "breaches")
_METRIC_COLUMNS = (
    ("return", "total_return"),
    ("sharpe", "sharpe"),
    ("maxDD", "max_drawdown"),
    ("PF", "profit_factor"),
    ("PSR", "psr"),
)


class MetricNotMeasured(Exception):
    """Raised when a report would have to state a metric that was never measured.

    This is the refusal: an explicit error beats a plausible-looking number.
    """


def _fmt(value: float) -> str:
    return "%.4f" % value


def _cell(strategy: str, label: str, value: Optional[float], on_missing: str) -> str:
    """Render one metric cell. An unavailable metric can never become a number here."""
    if value is not None:
        return _fmt(value)
    if on_missing == "raise":
        raise MetricNotMeasured(
            "%s: metric %r was not measured (run_e2e returned None); refusing to emit a "
            "placeholder, zero, or estimate" % (strategy, label))
    if on_missing == "mark":
        return NOT_MEASURED
    raise MetricNotMeasured(
        "%s: metric %r unavailable and on_missing=%r is not a known mode"
        % (strategy, label, on_missing))


def run_fleet(bars: Optional[Sequence] = None,
              strategies: Optional[Dict[str, Type]] = None) -> List[E2EResult]:
    """Run every registered strategy through run_e2e on `bars`.

    Same invocation, same process: the numbers the report shows are the numbers this call
    returned, never anything cached or typed.
    """
    series = golden_bars() if bars is None else bars
    fleet = all_strategies() if strategies is None else dict(strategies)
    return [run_e2e(fleet[name], series) for name in sorted(fleet)]


def build_report(results: Sequence[E2EResult], on_missing: str = "raise",
                 title: str = "Measured fleet benchmark") -> str:
    """Render a markdown table from real run results.

    on_missing="raise" (default) refuses if any metric is unavailable; "mark" writes the
    explicit NOT_MEASURED token. There is no mode that fabricates a value.
    """
    lines = [title, "", BANNER, "",
             "| " + " | ".join(COLUMNS) + " |",
             "|" + "|".join(["---"] * len(COLUMNS)) + "|"]
    for result in results:
        cells = [result.strategy, str(result.trades)]
        for label, key in _METRIC_COLUMNS:
            cells.append(_cell(result.strategy, label, result.metrics.get(key), on_missing))
        cells.append(str(result.risk_breaches))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def build_document(on_missing: str = "mark") -> str:
    """Full report: golden and crash fixtures, each from its own live run."""
    parts = ["# Measured fleet benchmark report",
             "",
             "Generated by `tools/report_benchmarks.py`; every cell traces to a "
             "`harness.evaluate.run_e2e` call made in the same invocation.",
             ""]
    for label, bars in (("golden fixture", golden_bars()),
                        ("crash fixture (drawdown behaviour)", stress_bars())):
        parts.append(build_report(run_fleet(bars), on_missing=on_missing, title="## " + label))
        parts.append("")
    return "\n".join(parts)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Generate the measured fleet benchmark report.")
    parser.add_argument("--strict", action="store_true",
                        help="refuse (non-zero exit) if any metric was not measured")
    parser.add_argument("--out", default=None, help="write the report to this path instead of stdout")
    args = parser.parse_args(argv)
    mode = "raise" if args.strict else "mark"
    try:
        document = build_document(on_missing=mode)
    except MetricNotMeasured as exc:
        print("REFUSED: %s" % exc, file=sys.stderr)
        return 1
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(document + "\n")
        print("wrote %s" % args.out)
    else:
        print(document)
    return 0


if __name__ == "__main__":
    sys.exit(main())
