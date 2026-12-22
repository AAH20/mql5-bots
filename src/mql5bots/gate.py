"""
Shared hard risk gate.

Every strategy in the fleet calls this FIRST, so the drawdown and daily-loss limits are
enforced structurally instead of by each strategy remembering to check. Returns a Decision
when a limit is breached, or None to continue.

Closing (not just blocking entries) matters: a strategy that only refuses new entries still
lets an open loser travel past the limit.
"""
from __future__ import annotations

from typing import Optional

from .core import AccountState, Decision, RiskLimits


def hard_gate(account: AccountState, limits: RiskLimits) -> Optional[Decision]:
    """Return a close/hold Decision when a hard limit is breached, else None."""
    if account.drawdown >= limits.max_drawdown:
        if account.position_count() > 0:
            return Decision(action="close",
                            reason="drawdown limit %.2f breached" % limits.max_drawdown)
        return Decision(action="hold",
                        reason="drawdown limit %.2f breached" % limits.max_drawdown)

    if account.daily_loss >= limits.max_daily_loss:
        if account.position_count() > 0:
            return Decision(action="close",
                            reason="daily loss limit %.2f breached" % limits.max_daily_loss)
        return Decision(action="hold",
                        reason="daily loss limit %.2f breached" % limits.max_daily_loss)
    return None
