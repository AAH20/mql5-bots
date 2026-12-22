"""Tail-risk metrics. None means NOT MEASURED and is never 0.0."""
from __future__ import annotations
import math
from typing import Optional, Sequence


def historical_var(returns: Sequence[float], level: float = 0.95) -> Optional[float]:
    """The EMPIRICAL quantile. No normal-distribution assumption is made."""
    if not returns or not 0.0 < level < 1.0:
        return None
    ordered = sorted(returns)
    idx = int(math.floor((1.0 - level) * len(ordered)))
    idx = max(0, min(idx, len(ordered) - 1))
    return ordered[idx]


def cvar(returns: Sequence[float], level: float = 0.95) -> Optional[float]:
    """Mean loss in the tail beyond VaR."""
    var = historical_var(returns, level)
    if var is None:
        return None
    tail = [r for r in returns if r <= var]
    if not tail:
        return None
    return sum(tail) / len(tail)


def ulcer_index(equity_curve: Sequence[float]) -> Optional[float]:
    """Root-mean-square drawdown, in percent."""
    if len(equity_curve) < 2:
        return None
    peak = -float("inf")
    squares = []
    for e in equity_curve:
        peak = max(peak, e)
        dd = ((peak - e) / peak * 100.0) if peak > 0 else 0.0
        squares.append(dd * dd)
    return math.sqrt(sum(squares) / len(squares))


def drawdown_duration(equity_curve: Sequence[float]) -> Optional[int]:
    """Longest peak-to-recovery span, in bars."""
    if len(equity_curve) < 2:
        return None
    peak, peak_i, longest = equity_curve[0], 0, 0
    for i in range(1, len(equity_curve)):
        if equity_curve[i] >= peak:
            longest = max(longest, i - peak_i)
            peak, peak_i = equity_curve[i], i
    longest = max(longest, len(equity_curve) - 1 - peak_i)
    return longest
