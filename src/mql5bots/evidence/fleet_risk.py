"""Aggregate risk across strategies. None is NOT MEASURED and is never coerced to 0."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence


@dataclass(frozen=True)
class StrategyRisk:
    name: str
    max_drawdown: Optional[float]
    risk_breaches: int
    trades: int
    sharpe: Optional[float]


def aggregate(risks: Sequence[StrategyRisk]) -> Dict[str, Any]:
    drawdowns = [r.max_drawdown for r in risks if r.max_drawdown is not None]
    return {
        "total_trades": sum(r.trades for r in risks),
        "total_breaches": sum(r.risk_breaches for r in risks),
        # None when nothing was measurable -- never 0.0, which would read as
        # "no drawdown" when the truth is "no measurement".
        "worst_drawdown": max(drawdowns) if drawdowns else None,
        "count_measured": len(drawdowns),
    }


def breach_summary(risks: Sequence[StrategyRisk]) -> Dict[str, int]:
    return {r.name: r.risk_breaches for r in risks}
