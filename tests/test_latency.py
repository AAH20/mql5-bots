"""TDD tests for the software-path latency MEASUREMENT harness. Written first."""
from __future__ import annotations

import os
import sys

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(_HERE)
for _p in (REPO_ROOT, os.path.join(REPO_ROOT, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# Imported directly (not importorskip): a missing module must FAIL loudly, not skip.
import mql5bots.eval.latency as latency  # noqa: E402


# --------------------------------------------------------------- percentile
def test_percentile_of_a_known_sample_set():
    xs = [10, 20, 30, 40, 50]  # nanoseconds, already sorted for the reader
    assert latency.percentile(xs, 0.0) == pytest.approx(10.0)
    assert latency.percentile(xs, 0.5) == pytest.approx(30.0)
    assert latency.percentile(xs, 1.0) == pytest.approx(50.0)


def test_percentile_linear_interpolates_between_ranks():
    xs = [10, 20, 30, 40, 50]
    # rank = 0.9 * (5 - 1) = 3.6 -> 40 + (50 - 40) * 0.6
    assert latency.percentile(xs, 0.9) == pytest.approx(46.0)
    # rank = 0.99 * 4 = 3.96 -> 40 + 10 * 0.96
    assert latency.percentile(xs, 0.99) == pytest.approx(49.6)


def test_percentile_is_order_independent():
    assert latency.percentile([50, 10, 40, 20, 30], 0.5) == pytest.approx(30.0)


def test_percentile_single_sample_is_that_sample():
    assert latency.percentile([7], 0.5) == pytest.approx(7.0)


def test_percentile_empty_is_not_measured():
    assert latency.percentile([], 0.5) is None


def test_percentile_out_of_range_p_is_not_measured():
    assert latency.percentile([1, 2, 3], -0.1) is None
    assert latency.percentile([1, 2, 3], 1.1) is None


# --------------------------------------------------------------- summarise
def test_summarise_known_sample_set_returns_ints():
    s = latency.summarise([10, 20, 30, 40, 50])
    assert s["count"] == 5
    assert s["p50"] == 30
    assert s["p90"] == 46
    assert s["p99"] == 50
    assert s["max"] == 50
    for key in ("count", "p50", "p90", "p99", "max"):
        assert isinstance(s[key], int), key


def test_summarise_empty_returns_zero_count_and_none_percentiles():
    s = latency.summarise([])
    assert s["count"] == 0
    assert s["p50"] is None
    assert s["p90"] is None
    assert s["p99"] is None
    assert s["max"] is None
    # Never 0: 0 is a real measurement, None is NOT MEASURED.
    assert s["p50"] != 0
    assert s["max"] != 0


def test_summarise_single_sample():
    s = latency.summarise([123])
    assert s["count"] == 1
    assert s["p50"] == 123 and s["p90"] == 123 and s["p99"] == 123 and s["max"] == 123


# --------------------------------------------------------------- batch -> per-op
def test_batch_to_per_op_divides_correctly():
    assert latency.batch_to_per_op(1000, 4) == pytest.approx(250.0)
    assert latency.batch_to_per_op(300, 3) == pytest.approx(100.0)


def test_batch_to_per_op_zero_batch_is_a_real_zero_not_none():
    assert latency.batch_to_per_op(0, 4) == pytest.approx(0.0)


def test_batch_to_per_op_nonpositive_batch_size_is_not_measured():
    assert latency.batch_to_per_op(1000, 0) is None
    assert latency.batch_to_per_op(1000, -3) is None


# --------------------------------------------------------------- scope guards
def test_module_docstring_declares_software_path_scope():
    doc = (latency.__doc__ or "").lower()
    assert "not wire" in doc, "scope can be silently widened to wire latency"


def test_module_docstring_warns_batch_is_not_an_op_tail():
    doc = (latency.__doc__ or "").lower()
    assert "batch" in doc and "individual" in doc


def test_is_batch_measurement_flags_the_harness():
    assert latency.is_batch_measurement() is True
