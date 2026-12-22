"""Return/risk ratios. None means NOT MEASURED and is never 0.0."""
from __future__ import annotations
import math
from typing import Optional, Sequence

__all__ = ["sortino", "calmar", "omega"]


def _mean(xs: Sequence[float]) -> float:
    return sum(xs) / len(xs)


def sortino(returns: Sequence[float], periods_per_year: int,
            target: float = 0.0) -> Optional[float]:
    """Excess return over downside deviation only."""
    if len(returns) < 2:
        return None
    downside = [min(0.0, r - target) for r in returns]
    dd = math.sqrt(sum(d * d for d in downside) / len(downside))
    if dd == 0.0:
        return None                      # no downside at all: ratio is undefined
    return (_mean(returns) - target) / dd * math.sqrt(periods_per_year)


def calmar(returns: Sequence[float], periods_per_year: int) -> Optional[float]:
    """Annualised return divided by maximum drawdown."""
    if len(returns) < 2:
        return None
    equity = [1.0]
    for r in returns:
        equity.append(equity[-1] * (1.0 + r))
    peak, worst = -float("inf"), 0.0
    for e in equity:
        peak = max(peak, e)
        if peak > 0:
            worst = max(worst, (peak - e) / peak)
    if worst == 0.0:
        return None                      # no drawdown: ratio is undefined
    return (_mean(returns) * periods_per_year) / worst


def omega(returns: Sequence[float], threshold: float = 0.0) -> Optional[float]:
    """Gains above the threshold divided by losses below it."""
    if len(returns) < 2:
        return None
    gains = sum(max(0.0, r - threshold) for r in returns)
    losses = sum(max(0.0, threshold - r) for r in returns)
    if losses == 0.0:
        return None
    return gains / losses
