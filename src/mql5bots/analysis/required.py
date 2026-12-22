"""Inverse (required-parameter) analysis.

The forward question — "what does this book earn?" — has been measured to exhaustion.
This module asks the inverse one: **what parameter values would the book have needed to
clear the gate?** Every answer is a closed-form inversion of a MEASURED quantity, so it
carries the measurement's own error and no fitting of its own.

Units, stated once:

* ``cost_bps_per_leg``      — one position change, in bps of traded notional.
* ``edge_bps_per_round_trip`` — gross P&L, in bps of traded notional, ALREADY net of the
  tester's own spread (the tester's fills carry it), and BEFORE the added cost model.
* a round trip is ``legs`` position changes (the fleet's default is 2).

``None`` means NOT MEASURED. It is never 0 and never silently substituted.
"""
from typing import Optional

__all__ = [
    "break_even_cost_bps",
    "cost_per_trade_usd",
    "edge_gap_multiple",
    "required_edge_bps",
    "required_payoff",
    "required_trade_count",
    "required_win_rate",
]


def _finite(x: Optional[float]) -> bool:
    return isinstance(x, (int, float)) and x == x and x not in (float("inf"), float("-inf"))


def cost_per_trade_usd(net_at_zero: Optional[float],
                       net_at_cost: Optional[float],
                       trades: Optional[int]) -> Optional[float]:
    """Dollars of added cost the model charges for ONE trade.

    Derived from the record's own two books rather than from notional arithmetic, so it
    absorbs whatever the record did with size and compounding. None when either book is
    unmeasured or no trade exists to divide by.
    """
    if not _finite(net_at_zero) or not _finite(net_at_cost):
        return None
    if not trades or trades <= 0:
        return None
    return (net_at_zero - net_at_cost) / float(trades)


def required_edge_bps(cost_bps_per_leg: Optional[float], legs: int = 2) -> Optional[float]:
    """Gross edge per ROUND TRIP a book must earn to break even at that cost.

    This is the exact threshold, not an estimate: net = turnover x (edge - legs x cost).
    """
    if not _finite(cost_bps_per_leg) or legs < 1:
        return None
    return cost_bps_per_leg * legs


def break_even_cost_bps(gross_edge_bps_per_round_trip: Optional[float],
                        legs: int = 2) -> Optional[float]:
    """The per-leg cost at which THIS book's measured gross edge nets exactly zero."""
    if not _finite(gross_edge_bps_per_round_trip) or legs < 1:
        return None
    return gross_edge_bps_per_round_trip / float(legs)


def edge_gap_multiple(required: Optional[float], observed: Optional[float]) -> Optional[float]:
    """How many times short the observed edge is, as a MULTIPLE.

    A multiple, because the magnitudes span four orders of magnitude across the fleet and a
    subtraction hides that. Undefined for an observed edge at or below zero: no multiple of
    a losing edge reaches a positive requirement.
    """
    if not _finite(required) or not _finite(observed):
        return None
    if observed <= 0.0:
        return None
    return required / observed


def required_win_rate(avg_win: Optional[float], avg_loss: Optional[float],
                      cost_per_trade: Optional[float]) -> Optional[float]:
    """Win rate that makes ``p*W - (1-p)*L = cost`` hold, with L a positive magnitude.

    None when even a certain winner cannot pay the cost — the answer would not be a
    probability, and returning 1.0 or 1.5 would be a fabricated number.
    """
    if not _finite(avg_win) or not _finite(avg_loss) or not _finite(cost_per_trade):
        return None
    if avg_win <= 0.0 or avg_loss <= 0.0:
        return None
    p = (avg_loss + cost_per_trade) / (avg_win + avg_loss)
    if p <= 0.0 or p > 1.0:
        return None
    return p


def required_payoff(win_rate: Optional[float], avg_loss: Optional[float],
                    cost_per_trade: Optional[float]) -> Optional[float]:
    """Payoff ratio (average win / average loss) that breaks even at the measured win rate."""
    if not _finite(win_rate) or not _finite(avg_loss) or not _finite(cost_per_trade):
        return None
    if not 0.0 < win_rate < 1.0 or avg_loss <= 0.0:
        return None
    return (cost_per_trade + (1.0 - win_rate) * avg_loss) / (win_rate * avg_loss)


def required_trade_count(gross_net_usd: Optional[float],
                         cost_per_trade: Optional[float]) -> Optional[float]:
    """How many trades the gross P&L can pay for at this cost — the turnover budget.

    A book with negative gross has a budget of nothing: None, not 0.
    """
    if not _finite(gross_net_usd) or not _finite(cost_per_trade):
        return None
    if cost_per_trade <= 0.0 or gross_net_usd <= 0.0:
        return None
    return gross_net_usd / cost_per_trade


# ------------------------------------------------------------------ boundary-aware requirements

#: A book whose winning trades are booked at the tester's year boundary has no realised edge, so
#: a required win rate computed on it is arithmetic on a mark. MEASURED shares: VolExpansion
#: 0.7143, ExecutionAC 0.6438, GoldTrend 0.0020, FadeExtreme 0.0010, SessionBreak 0.0000.
BOUNDARY_SHARE_REFUSAL = 0.5


def book_requirements(avg_win, avg_loss, measured_win_rate, cost_per_trade,
                      boundary_share):
    """The win-rate and payoff a book would need, REFUSED when its winners are year-end marks.

    A tester closes every open position at its run boundary and writes the mark as a closed
    trade. Where most winning trades are booked there, the measured win rate and payoff describe
    a valuation, not a strategy exit, and inverting them produces a "required win rate" for a
    book that never won a trade. MEASURED: `Apex_VolExpansion` 0.7143 and `Apex_ExecutionAC`
    0.6438 of their winners at the boundary; the other three fleet books 0.0000-0.0020.

    Returns win_rate / payoff_ratio (both None when the book is refused, or when the inputs
    genuinely cannot support them), plus `boundary_marked` and a `reason`.
    """
    marked = boundary_share is not None and boundary_share >= BOUNDARY_SHARE_REFUSAL
    if marked:
        return {
            "win_rate": None,
            "payoff_ratio": None,
            "boundary_marked": True,
            "reason": "BOUNDARY_MARKED",
        }
    return {
        "win_rate": required_win_rate(avg_win, avg_loss, cost_per_trade),
        "payoff_ratio": required_payoff(measured_win_rate, avg_loss, cost_per_trade),
        "boundary_marked": False,
        "reason": None,
    }

