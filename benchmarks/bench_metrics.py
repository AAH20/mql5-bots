"""
Wall-clock micro-benchmark for the L4 evaluation metrics over a synthetic series.

WHAT THIS MEASURES
------------------
This script times the CPU cost of the pure-Python evaluation metrics in
``mql5bots.eval`` on a synthetic (deterministic, generated-in-process) price series.
Every number it prints is produced by ``time.perf_counter_ns()`` around real calls in the
same process that prints them. Nothing is stored, estimated, or fabricated.

WHAT THIS IS NOT
----------------
These are SOFTWARE-PATH timings on the running host. They are the cost of the Python code
executing on this machine's CPU, at this load, in this interpreter. They are NOT a market
latency, NOT a wire latency, NOT an execution or fill latency, and NOT a broker round-trip
figure. They must never be quoted as a trading-latency claim. A metric taking 40
microseconds to compute here says nothing about how long an order takes to reach a venue.

Running it::

    python benchmarks/bench_metrics.py

The printed table carries the same caveat, so the numbers can never travel without it.
"""
from __future__ import annotations

import os
import random
import sys
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

# --------------------------------------------------------------------------- bootstrap
# Allow `python benchmarks/bench_metrics.py` to import the project metrics without an
# install step. Under pytest, conftest.py already puts src/ and the repo root on the path.
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (os.path.join(_REPO_ROOT, "src"), _REPO_ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from mql5bots.eval.metrics_ratios import calmar, omega, sortino
from mql5bots.eval.metrics_risk import cvar, drawdown_duration, historical_var, ulcer_index
from mql5bots.eval.metrics_trade import expectancy, max_consecutive_losses, max_consecutive_wins

__all__ = ["CAVEAT", "RESULT_KEYS", "bench_one", "main", "synthetic_series"]

# The keys bench_one() always returns, all integer nanosecond counts plus the repeat count.
RESULT_KEYS: Tuple[str, ...] = ("min_ns", "p50_ns", "max_ns", "repeats")

# The disclaimer, printed with every table so a figure cannot be read without it.
CAVEAT = (
    "SOFTWARE-PATH timings on the running host (CPU cost of the Python code), "
    "NOT a market or wire latency figure."
)

_DEFAULT_REPEATS = 200
_DEFAULT_SEED = 20261013
_DEFAULT_LENGTH = 5000


# --------------------------------------------------------------------------- measurement


def bench_one(fn: Callable[[Any], Any], arg: Any, repeats: int) -> Dict[str, int]:
    """Time ``repeats`` calls of ``fn(arg)`` and return nanosecond order statistics.

    Each call is bracketed by ``time.perf_counter_ns()`` on this host. Returns a dict with
    keys ``RESULT_KEYS``: ``min_ns``, ``p50_ns`` (median), ``max_ns`` and ``repeats``, all
    integers. ``p50_ns`` is the upper-middle order statistic for even repeat counts, so it
    is always an int.

    Raises ValueError when ``repeats`` is not a positive integer.
    """
    if isinstance(repeats, bool) or not isinstance(repeats, int):
        raise ValueError("repeats must be a positive integer, got %r" % (repeats,))
    if repeats < 1:
        raise ValueError(
            "repeats must be >= 1 (need at least one timed call), got %d" % repeats)

    samples: List[int] = []
    for _ in range(repeats):
        start = time.perf_counter_ns()
        fn(arg)
        end = time.perf_counter_ns()
        samples.append(end - start)

    ordered = sorted(samples)
    return {
        "min_ns": ordered[0],
        "p50_ns": ordered[len(ordered) // 2],
        "max_ns": ordered[-1],
        "repeats": repeats,
    }


# --------------------------------------------------------------------------- synthetic data


def synthetic_series(length: int = _DEFAULT_LENGTH, seed: int = _DEFAULT_SEED
                     ) -> Dict[str, Any]:
    """A deterministic synthetic series set: returns, equity curve, pnls and trades.

    Generated in-process from a fixed seed, so two runs benchmark identical inputs. This is
    a synthetic fixture, not market data and not evidence of live performance.
    """
    rng = random.Random(seed)
    returns = [rng.gauss(0.0004, 0.011) for _ in range(length)]

    equity = [1.0]
    for r in returns:
        equity.append(equity[-1] * (1.0 + r))

    pnls = [rng.gauss(1.5, 40.0) for _ in range(length // 10)]
    trades = [{"mae": -abs(rng.gauss(0.0, 12.0)), "mfe": abs(rng.gauss(0.0, 20.0))}
              for _ in range(length // 10)]

    return {"returns": returns, "equity": equity, "pnls": pnls, "trades": trades}


# --------------------------------------------------------------------------- main


def _cases(series: Dict[str, Any]) -> List[Tuple[str, Callable[[Any], Any], Any]]:
    """(label, single-arg callable, arg) for each metric under benchmark."""
    returns = series["returns"]
    equity = series["equity"]
    pnls = series["pnls"]
    trades = series["trades"]
    return [
        ("sortino", lambda r: sortino(r, 252), returns),
        ("calmar", lambda r: calmar(r, 252), returns),
        ("omega", omega, returns),
        ("historical_var", historical_var, returns),
        ("cvar", cvar, returns),
        ("ulcer_index", ulcer_index, equity),
        ("drawdown_duration", drawdown_duration, equity),
        ("expectancy", expectancy, pnls),
        ("max_consecutive_wins", max_consecutive_wins, pnls),
        ("max_consecutive_losses", max_consecutive_losses, pnls),
    ]


def main(repeats: int = _DEFAULT_REPEATS,
         length: int = _DEFAULT_LENGTH,
         seed: int = _DEFAULT_SEED,
         stream: Optional[Any] = None) -> List[Dict[str, Any]]:
    """Benchmark every metric and print a table; return the measured rows.

    Prints the caveat with the table: these are software-path timings on the running host,
    not a market or wire latency figure.
    """
    out = stream if stream is not None else sys.stdout
    series = synthetic_series(length=length, seed=seed)

    header = ("metric", "repeats", "min_ns", "p50_ns", "max_ns")
    widths = (20, 8, 12, 12, 12)

    def _line(cells: Sequence[Any]) -> str:
        return "  ".join(str(c).ljust(w) for c, w in zip(cells, widths))

    out.write("Evaluation-metrics wall-clock benchmark\n")
    out.write(CAVEAT + "\n")
    out.write("synthetic series: %d bars, seed=%d\n\n" % (length, seed))
    out.write(_line(header) + "\n")
    out.write(_line(["-" * w for w in widths]) + "\n")

    rows: List[Dict[str, Any]] = []
    for label, fn, arg in _cases(series):
        result = bench_one(fn, arg, repeats)
        row: Dict[str, Any] = {"metric": label}
        row.update(result)
        rows.append(row)
        out.write(_line((label, repeats, result["min_ns"], result["p50_ns"],
                         result["max_ns"])) + "\n")

    out.write("\n" + CAVEAT + "\n")
    return rows


if __name__ == "__main__":
    main()
