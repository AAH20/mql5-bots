"""Overfitting diagnostics. None means NOT MEASURED and is never 0.0."""
from __future__ import annotations
import math
from typing import Optional, Sequence


def minbtl(n_trials: int, sharpe: float) -> Optional[float]:
    """Minimum Backtest Length: MinBTL(N, sr) = 2*ln(N) / sr^2."""
    if n_trials < 2 or sharpe <= 0.0:
        return None
    return 2.0 * math.log(n_trials) / (sharpe * sharpe)


def deflated_haircut(n_trials: int) -> float:
    """Expected-max-Sharpe inflation for n trials -- a PENALTY, never a claim."""
    if n_trials <= 1:
        return 1.0
    return math.sqrt(2.0 * math.log(n_trials))


def probability_of_backtest_overfitting(in_sample_returns: Sequence[float],
                                        out_of_sample_returns: Sequence[float],
                                        splits: int) -> Optional[float]:
    """Fraction of rank positions where the in-sample ordering does not hold OOS.

    Deterministic. 0.0 means the OOS ranking matches the in-sample ranking exactly.
    """
    if splits < 2 or len(in_sample_returns) < 4 or len(out_of_sample_returns) < 4:
        return None
    n = min(len(in_sample_returns), len(out_of_sample_returns), splits)
    a = in_sample_returns[:n]
    b = out_of_sample_returns[:n]
    is_order = sorted(range(n), key=lambda i: (a[i], i), reverse=True)
    oos_order = sorted(range(n), key=lambda i: (b[i], i), reverse=True)
    displaced = sum(1 for k in range(n) if is_order[k] != oos_order[k])
    return displaced / float(n)


def is_monotonic_in_trials() -> bool:
    """Self-check: MinBTL must increase with the number of trials."""
    vals = [minbtl(n, 1.0) for n in range(2, 50)]
    return all(vals[i] <= vals[i + 1] for i in range(len(vals) - 1))
