"""Software-path latency MEASUREMENT harness.

SCOPE — READ THIS BEFORE TRUSTING ANY NUMBER THIS MODULE PRODUCES
==============================================================
This module measures the SOFTWARE PATH ONLY: in-process / CPU time captured
around a code block (for example ``time.perf_counter_ns()`` deltas). It is
**not wire** latency, it is **not** NIC / kernel / queueing latency, and it is
**not** tick-to-trade or exchange latency. Nothing here crosses a socket, a
market-data feed, a broker gateway or an exchange match engine, so do NOT cite
these figures as round-trip, colocation or order-acknowledgement latency.

BATCHES ARE NOT TAILS
---------------------
The samples fed to :func:`percentile` and :func:`summarise` are frequently the
duration of a *batch* of N operations divided down to a per-operation figure by
:func:`batch_to_per_op`. A batch duration is NOT an individual-operation tail:
amortising a batch cannot recover the worst single call, and reporting the
per-op mean of a batch as a p99 would understate the true tail. Callers MUST
check :func:`is_batch_measurement` — it returns ``True`` precisely so a batch
figure cannot be silently promoted to a per-operation latency claim.

GROUNDING — None MEANS NOT MEASURED
-----------------------------------
Percentiles of an empty sample set are ``None`` (NOT MEASURED) and are NEVER
``0``. ``0`` is a real, measured zero; ``None`` is the absence of a measurement.
Never coalesce the two.

Hermetic and stdlib-only: ``math`` and ``time`` are the only imports.
"""
from __future__ import annotations

import math
import time
from typing import Optional, Sequence

__all__ = ["percentile", "summarise", "batch_to_per_op", "is_batch_measurement"]


def percentile(samples_ns: Sequence[int], p: float) -> Optional[float]:
    """Linear-interpolated percentile of ``samples_ns`` at fraction ``p`` in [0, 1].

    ``p`` is a fraction (0.5 == the median, 0.99 == the 99th percentile), NOT a
    percentage. Interpolation is the standard ``rank = p * (n - 1)`` method:
    the value is interpolated between the two nearest ranks.

    Returns ``None`` (NOT MEASURED) for an empty sample set or for ``p`` outside
    [0, 1]. It never returns ``0`` to mean "no data". These are software-path
    (in-process/CPU) timings — not wire, NIC, tick-to-trade or exchange latency.
    """
    if not samples_ns:
        return None
    if p < 0.0 or p > 1.0:
        return None
    xs = sorted(samples_ns)
    n = len(xs)
    if n == 1:
        return float(xs[0])
    rank = p * (n - 1)
    lo = int(math.floor(rank))
    hi = int(math.ceil(rank))
    if lo == hi:
        return float(xs[lo])
    frac = rank - lo
    return float(xs[lo]) + (float(xs[hi]) - float(xs[lo])) * frac


def summarise(samples_ns: Sequence[int]) -> dict:
    """Software-path latency summary: ``count`` / ``p50`` / ``p90`` / ``p99`` / ``max``.

    ``count`` is always an ``int``. The percentile and max fields are ``int``
    nanoseconds when measured. For an EMPTY sample set, ``count`` is ``0`` and
    every other field is ``None`` (NOT MEASURED) — never ``0``.

    These are software-path (in-process/CPU) figures: not wire, NIC,
    tick-to-trade or exchange latency. If the samples are a batch duration
    rather than individual operations, the tail fields are NOT an
    individual-operation tail — see :func:`is_batch_measurement`.
    """
    count = len(samples_ns)
    if count == 0:
        return {"count": 0, "p50": None, "p90": None, "p99": None, "max": None}

    def _as_int(value: Optional[float]) -> Optional[int]:
        return None if value is None else int(round(value))

    return {
        "count": count,
        "p50": _as_int(percentile(samples_ns, 0.5)),
        "p90": _as_int(percentile(samples_ns, 0.9)),
        "p99": _as_int(percentile(samples_ns, 0.99)),
        "max": int(max(samples_ns)),
    }


def batch_to_per_op(batch_ns: int, batch_size: int) -> Optional[float]:
    """Amortise a batch duration into a per-operation figure.

    Divides ``batch_ns`` by ``batch_size``. Returns ``None`` (NOT MEASURED) when
    ``batch_size`` is not a positive count, since the division is undefined.

    WARNING: the result is a MEAN over the batch. It is a software-path
    (in-process/CPU) figure, not wire/NIC/tick-to-trade/exchange latency, and a
    batch duration is NOT an individual-operation tail — never report this as a
    p99.
    """
    if batch_size <= 0:
        return None
    return batch_ns / batch_size


def is_batch_measurement() -> bool:
    """Return ``True``: this harness records BATCH measurements of the software path.

    It exists so a caller cannot confuse a batch duration (or its amortised
    per-op mean) with an individual-operation tail, nor with wire/NIC/
    tick-to-trade/exchange latency. Always ``True`` for this module.
    """
    return True
