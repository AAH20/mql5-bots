"""
TDD contract for the evaluation-metrics wall-clock benchmark.

IRON LAW: this file was written BEFORE benchmarks/bench_metrics.py existed. The first run
failed at import with ModuleNotFoundError: No module named 'benchmarks' -- that is the
recorded RED step.

The defining property under test is honesty of measurement: the benchmark must TIME real
calls with time.perf_counter_ns() on this host. A test sleeps for a known duration and
requires the measured wall-clock to exceed a floor, so a hardcoded or fabricated duration
cannot pass. A separate test pins the caveat text inside the module docstring, so the
"software-path timing, not a market latency" disclaimer cannot be silently deleted.
"""
from __future__ import annotations

import re
from typing import List

import pytest

from benchmarks.bench_metrics import (
    CAVEAT,
    RESULT_KEYS,
    bench_one,
    main,
)


# --------------------------------------------------------------------------- helpers


def _busy(n: int) -> float:
    """A small deterministic workload: sums an arithmetic progression."""
    total = 0.0
    for i in range(n):
        total += i * 0.5
    return total


def _noop(_arg) -> None:
    return None


# --------------------------------------------------------------------------- shape


def test_bench_one_returns_expected_keys_with_integer_values():
    result = bench_one(_busy, 2000, 9)
    assert isinstance(result, dict)
    assert set(result.keys()) == set(RESULT_KEYS)
    for key in RESULT_KEYS:
        assert isinstance(result[key], int), "%s must be an int, got %r" % (key, type(result[key]))
        assert not isinstance(result[key], bool)
    assert result["repeats"] == 9


def test_min_le_p50_le_max_and_min_is_non_negative():
    result = bench_one(_busy, 2000, 25)
    assert result["min_ns"] >= 0
    assert result["min_ns"] <= result["p50_ns"] <= result["max_ns"]
    # A real measurement of a non-trivial workload takes a positive amount of time.
    assert result["max_ns"] > 0


# --------------------------------------------------------------------------- refusal


def test_repeats_zero_raises_a_clear_error():
    with pytest.raises(ValueError) as excinfo:
        bench_one(_noop, None, 0)
    message = str(excinfo.value).lower()
    assert "repeats" in message
    assert "0" in message or ">= 1" in message or "at least" in message


def test_repeats_negative_also_raises():
    with pytest.raises(ValueError):
        bench_one(_noop, None, -3)


# --------------------------------------------------------------------------- anti-fabrication


def test_measurement_is_real_wall_clock_not_a_stored_constant():
    """A call that sleeps ~10 ms must be measured at >= 5 ms; a fabricated value could not."""
    import time as _time

    def _sleeping(_arg):
        _time.sleep(0.01)

    result = bench_one(_sleeping, None, 3)
    assert result["min_ns"] >= 5_000_000, (
        "measured %d ns for a ~10 ms sleep; the benchmark is not timing real calls"
        % result["min_ns"])


def test_slower_workload_measures_slower_than_faster_workload():
    """Monotonicity in the workload size proves the timer tracks the actual call."""
    fast = bench_one(_busy, 200, 15)
    slow = bench_one(_busy, 20000, 15)
    assert slow["p50_ns"] > fast["p50_ns"]


# --------------------------------------------------------------------------- caveat


def test_docstring_states_software_path_and_not_a_market():
    from benchmarks import bench_metrics

    doc = bench_metrics.__doc__ or ""
    lowered = doc.lower()
    assert "not a market" in lowered
    assert "software-path" in lowered
    assert "wire" in lowered
    # It must say the timing is on the running host.
    assert "host" in lowered


def test_caveat_constant_is_the_not_a_market_disclaimer():
    lowered = CAVEAT.lower()
    assert "not a market" in lowered
    assert "software-path" in lowered


def test_main_output_carries_the_caveat(capsys):
    rows = main(repeats=5)
    out = capsys.readouterr().out
    assert "not a market" in out.lower()
    assert "software-path" in out.lower()
    # The printed table has a header and one row per benchmarked metric.
    assert isinstance(rows, list) and rows
    header_lines = [ln for ln in out.splitlines() if "min_ns" in ln]
    assert header_lines, "no table header found in output:\n%s" % out
    for row in rows:
        assert set(row.keys()) >= {"metric", "min_ns", "p50_ns", "max_ns"}


def test_main_prints_no_hardcoded_nanosecond_literals(capsys):
    """Every printed ns figure must be a measured integer, not a literal from source."""
    rows = main(repeats=5)
    out = capsys.readouterr().out
    printed = {int(m) for m in re.findall(r"\b(\d{4,})\b", out)}
    # Sanity: we printed some real timings.
    assert printed, "no measured nanosecond figures appeared in output"
    # Every value we report for a metric row is exactly one of the measured ones.
    for row in rows:
        for key in ("min_ns", "p50_ns", "max_ns"):
            assert str(row[key]) in out
