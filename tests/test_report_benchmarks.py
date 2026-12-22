"""
TDD contract for the measured fleet benchmark report generator.

IRON LAW: this file was written BEFORE tools/report_benchmarks.py existed. The first run
failed at import with ModuleNotFoundError — that is the recorded RED step.

The central, non-negotiable rule under test: the generator may state a metric ONLY if that
metric was measured in the same invocation. When a metric is unavailable it must either
REFUSE (raise MetricNotMeasured) or emit the explicit marker "not measured" — never a
placeholder, a zero, or an estimate. A second test proves the generator source stores no
performance-shaped constant, so there is nothing to leak into the output.
"""
from __future__ import annotations

import ast
import os
import re
from typing import Dict, List, Tuple

import pytest

from harness.evaluate import E2EResult
from harness.market import golden_bars, stress_bars
from mql5bots.registry import all_strategies

from tools.report_benchmarks import (
    NOT_MEASURED,
    MetricNotMeasured,
    build_report,
    run_fleet,
)

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GENERATOR_PATH = os.path.join(REPO_ROOT, "tools", "report_benchmarks.py")

EXPECTED_COLUMNS = ["strategy", "trades", "return", "sharpe", "maxDD", "PF", "PSR", "breaches"]
PERFORMANCE_COLUMNS = ("return", "sharpe", "maxDD", "PF", "PSR")
# A literal with this many significant digits is shaped like a reported metric
# (0.0434, 6.3731, 0.9887 ...). Structural constants (0, 1, 2, 4) are far below it.
PERFORMANCE_SIG_DIGITS = 3


# --------------------------------------------------------------------------- helpers


def _read(path: str) -> str:
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def _table(md: str) -> Tuple[List[str], List[Dict[str, str]]]:
    """Parse the FIRST markdown table in `md` into (header, rows-as-dicts)."""
    table_lines = [ln for ln in md.splitlines() if ln.strip().startswith("|")]
    assert table_lines, "no markdown table found in report:\n%s" % md
    header = [c.strip() for c in table_lines[0].strip().strip("|").split("|")]
    rows: List[Dict[str, str]] = []
    for line in table_lines[2:]:                 # [0]=header, [1]=separator
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        rows.append(dict(zip(header, cells)))
    return header, rows


def _numeric_literals(source: str) -> List[float]:
    """Every numeric literal in the code (int/float), bools excluded."""
    tree = ast.parse(source)
    out: List[float] = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Constant)
                and isinstance(node.value, (int, float))
                and not isinstance(node.value, bool)):
            out.append(float(node.value))
    return out


def _significant_digits(value: float) -> int:
    """Significant digits of a float: 0.0 -> 0, 0.0434 -> 3, 6.3731 -> 5."""
    text = format(abs(value), ".15g")
    mantissa = text.split("e")[0].split("E")[0]
    digits = re.sub(r"[^0-9]", "", mantissa).lstrip("0")
    return len(digits)


# --------------------------------------------------------------------------- shape


def test_report_reproduces_the_documented_fleet_shape():
    """The table must have docs/FLEET.md's columns and cover every registered strategy."""
    header, rows = _table(build_report(run_fleet(golden_bars()), on_missing="mark"))
    assert header == EXPECTED_COLUMNS
    assert sorted(r["strategy"] for r in rows) == sorted(all_strategies())


def test_metrics_are_run_derived_not_stored_constants():
    """Different fixtures must move the numbers — a stored constant could not do that."""
    golden = build_report(run_fleet(golden_bars()), on_missing="mark")
    stress = build_report(run_fleet(stress_bars()), on_missing="mark")
    assert golden != stress
    _, g = _table(golden)
    _, s = _table(stress)
    gd = {r["strategy"]: r for r in g}
    sd = {r["strategy"]: r for r in s}
    assert gd["risk_governor"]["return"] != sd["risk_governor"]["return"]


def test_report_is_deterministic_across_invocations():
    """Same fixture, same run -> byte-identical report (measured and reproducible)."""
    a = build_report(run_fleet(golden_bars()), on_missing="mark")
    b = build_report(run_fleet(golden_bars()), on_missing="mark")
    assert a == b


# --------------------------------------------------------------------------- refusal (central)


def test_generator_refuses_to_emit_a_metric_it_did_not_measure():
    """A real run with an unmeasurable metric must make the DEFAULT mode refuse."""
    results = run_fleet(golden_bars())
    news = [r for r in results if r.strategy == "news_guard"][0]
    # news_guard trades zero times on the fixture -> these metrics are genuinely None
    assert news.metrics["sharpe"] is None
    assert news.metrics["profit_factor"] is None
    # Any strategy that never traded has genuinely-None metrics; the refusal must name
    # ONE of THOSE. Do not pin a single name: the first offender depends on iteration
    # order, so the assertion would break every time a strategy is added or renamed.
    unmeasured = [r for r in results if r.metrics["sharpe"] is None]
    assert unmeasured, "the fixture must contain at least one untraded strategy"
    with pytest.raises(MetricNotMeasured) as excinfo:
        build_report(results)                     # strict is the DEFAULT
    message = str(excinfo.value)
    assert any(r.strategy in message for r in unmeasured), \
        "refusal must name a strategy whose metric was genuinely not measured"
    assert "sharpe" in message


def test_unavailable_metric_renders_as_explicit_not_measured_never_zero():
    """Marker mode writes the explicit token — never 0, 'n/a', or an estimate."""
    _, rows = _table(build_report(run_fleet(golden_bars()), on_missing="mark"))
    news = [r for r in rows if r["strategy"] == "news_guard"][0]
    for column in ("sharpe", "PF", "PSR"):
        assert news[column] == NOT_MEASURED, "unmeasured %s must carry the marker" % column
        assert news[column] not in ("0", "0.0000", "n/a", "")
        assert not re.fullmatch(r"[-+]?\d+(?:\.\d+)?", news[column]), "marker must not be a number"


def test_a_metric_absent_from_the_result_also_refuses():
    """A key that was never measured (not even None) must refuse too, not default to 0."""
    partial = E2EResult(strategy="ghost", bars=1, trades=0, equity=[10000.0],
                        returns=[], pnls=[], metrics={"total_return": 0.0})
    with pytest.raises(MetricNotMeasured):
        build_report([partial])


def test_strict_and_marker_modes_disagree_on_purpose():
    """Strict refuses; marker emits. They must not both silently do nothing."""
    results = run_fleet(golden_bars())
    with pytest.raises(MetricNotMeasured):
        build_report(results, on_missing="raise")
    marked = build_report(results, on_missing="mark")
    assert NOT_MEASURED in marked


# --------------------------------------------------------------------------- no hardcoded constant


def test_generator_source_contains_no_performance_shaped_literal():
    """No literal Sharpe/return/drawdown number may live in the generator source."""
    literals = _numeric_literals(_read(GENERATOR_PATH))
    suspicious = sorted({v for v in literals if _significant_digits(v) >= PERFORMANCE_SIG_DIGITS})
    assert suspicious == [], (
        "generator source holds performance-shaped numeric literal(s) %r; every metric must be "
        "computed from a run, never stored" % suspicious)


def test_no_measured_value_is_also_a_literal_in_the_source():
    """Cross-check: a value in the report must not also exist as a source literal."""
    source_numbers = {v for v in _numeric_literals(_read(GENERATOR_PATH))
                      if _significant_digits(v) >= PERFORMANCE_SIG_DIGITS}
    _, rows = _table(build_report(run_fleet(golden_bars()), on_missing="mark"))
    collisions = []
    for row in rows:
        for column in PERFORMANCE_COLUMNS:
            cell = row[column]
            if cell == NOT_MEASURED:
                continue
            value = float(cell)
            if _significant_digits(value) >= PERFORMANCE_SIG_DIGITS and value in source_numbers:
                collisions.append((row["strategy"], column, cell))
    assert collisions == [], "measured value(s) also present as source literals: %r" % collisions


# --------------------------------------------------------------------------- banner


def test_report_carries_the_synthetic_fixture_banner():
    md = build_report(run_fleet(golden_bars()), on_missing="mark").lower()
    assert "synthetic fixture" in md
    assert "not evidence of live performance" in md
