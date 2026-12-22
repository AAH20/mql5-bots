"""Trade-level statistics. None means NOT MEASURED and is never 0.0."""
from __future__ import annotations
from typing import Any, Dict, Optional, Sequence, Tuple


def expectancy(pnls: Sequence[float]) -> Optional[float]:
    if not pnls:
        return None
    return sum(pnls) / len(pnls)


def mae_mfe(trades: Sequence[Dict[str, Any]]) -> Optional[Tuple[float, float]]:
    """Mean adverse and favourable excursion across trades."""
    if not trades:
        return None
    maes = [t["mae"] for t in trades]
    mfes = [t["mfe"] for t in trades]
    return (sum(maes) / len(maes), sum(mfes) / len(mfes))


def max_consecutive_wins(pnls: Sequence[float]) -> Optional[int]:
    """A break-even trade (exactly 0.0) is NOT a win."""
    if not pnls:
        return None
    best = cur = 0
    for p in pnls:
        cur = cur + 1 if p > 0 else 0
        best = max(best, cur)
    return best


def max_consecutive_losses(pnls: Sequence[float]) -> Optional[int]:
    """A break-even trade (exactly 0.0) is NOT a loss."""
    if not pnls:
        return None
    best = cur = 0
    for p in pnls:
        cur = cur + 1 if p < 0 else 0
        best = max(best, cur)
    return best


def avg_win_loss_ratio(pnls: Sequence[float]) -> Optional[float]:
    if not pnls:
        return None
    wins = [p for p in pnls if p > 0]
    losses = [-p for p in pnls if p < 0]
    if not wins or not losses:
        return None
    return (sum(wins) / len(wins)) / (sum(losses) / len(losses))
