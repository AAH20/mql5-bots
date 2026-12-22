"""Forward evaluation of a PRE-REGISTERED hypothesis. The trial count is 1, and that is the point.

`candidate_gate.py` priced the candidate's deflated Sharpe at the 4,785 trials the search cost:
0.000000. The same statistic is 1.000000 at one trial. The difference is not the strategy -- it is
the search -- so the only evaluation that can certify this book is one run against data that did
not exist when the parameters were frozen.

This module is that evaluator. It REFUSES, by design, in three cases:

  * the sample is smaller than the declared minimum (60 round trips);
  * any trade predates the registration date -- a contaminated window is not a forward test;
  * the required inputs are absent.

A refusal is the correct output. A gate that returns a verdict on contaminated data is the defect
this whole wave exists to catch.
"""
from typing import Any, Dict, List, Optional, Sequence

MIN_FORWARD_TRADES = 60
REGISTERED_AT = "2026-10-21"
TARGET_PHI = 0.97
__all__ = ["forward_verdict", "MIN_FORWARD_TRADES", "REGISTERED_AT"]


def _mean_sd(xs: Sequence[float]):
    n = len(xs)
    if n < 2:
        return None, None
    m = sum(xs) / n
    var = sum((x - m) ** 2 for x in xs) / (n - 1)
    return m, var ** 0.5


def forward_verdict(trades: Optional[Sequence[Dict[str, Any]]],
                    *, registered_at: str = REGISTERED_AT,
                    min_trades: int = MIN_FORWARD_TRADES,
                    phi_of_sharpe=None,
                    buyhold_total_return: Optional[float] = None) -> Dict[str, Any]:
    """Evaluate a forward book against the frozen bar. Refuses rather than guessing.

    ``phi_of_sharpe`` is injected so the caller supplies the statistic (signalterm's deflated
    Sharpe at n_trials = 1) rather than this module reimplementing it.
    """
    if not trades:
        return {"status": "REFUSED", "reason": "NO_FORWARD_TRADES",
                "detail": "nothing to evaluate; a forward test needs forward trades"}

    bad = [t for t in trades if not t.get("time") or t.get("pnl_usd") is None]
    if bad:
        return {"status": "REFUSED", "reason": "INCOMPLETE_TRADE_ROWS",
                "detail": "%d of %d rows carry no time or no P&L" % (len(bad), len(trades))}

    early = [t["time"] for t in trades if str(t["time"])[:10] < registered_at]
    if early:
        return {"status": "REFUSED", "reason": "CONTAMINATED_WINDOW",
                "detail": "%d of %d trades predate the registration (%s); the earliest is %s"
                          % (len(early), len(trades), registered_at, min(early))}

    if len(trades) < min_trades:
        return {"status": "REFUSED", "reason": "SAMPLE_BELOW_MINIMUM",
                "detail": "%d round trips against a declared minimum of %d"
                          % (len(trades), min_trades)}

    pnl = [float(t["pnl_usd"]) for t in trades]
    notionals = [float(t["notional_usd"]) for t in trades if t.get("notional_usd")]
    turnover = sum(notionals) if notionals else None
    net = sum(pnl)
    gross_bps = (net / turnover * 1e4) if turnover else None

    # period = one calendar month of the forward window; Sharpe on monthly sums
    by_month: Dict[str, float] = {}
    for t in trades:
        by_month.setdefault(str(t["time"])[:7], 0.0)
        by_month[str(t["time"])[:7]] += float(t["pnl_usd"])
    monthly = [by_month[k] for k in sorted(by_month)]
    m, sd = _mean_sd(monthly)
    sharpe = (m / sd) if (m is not None and sd) else None

    ir = None
    if buyhold_total_return is not None and monthly:
        bh = (1.0 + buyhold_total_return) ** (1.0 / max(1, len(monthly))) - 1.0
        excess = [(x / 10000.0) - bh for x in monthly]
        em, esd = _mean_sd(excess)
        ir = (em / esd) if (em is not None and esd) else None

    phi = None
    if phi_of_sharpe is not None and sharpe is not None:
        phi = phi_of_sharpe(sharpe)

    conditions = {
        "positive_net_at_venue_cost": {"value": net, "passed": net > 0},
        "positive_information_ratio": {"value": ir, "passed": bool(ir is not None and ir > 0)},
        "deflated_sharpe_ge_0_97_at_one_trial": {
            "value": phi, "passed": bool(phi is not None and phi >= TARGET_PHI)},
    }
    passed = sum(1 for c in conditions.values() if c["passed"])
    return {
        "status": "EVALUATED",
        "trades": len(trades),
        "window": [str(min(t["time"] for t in trades))[:10],
                   str(max(t["time"] for t in trades))[:10]],
        "net_usd": net,
        "turnover_usd": turnover,
        "gross_edge_bps_per_round_trip": gross_bps,
        "monthly_sharpe": sharpe,
        "months": len(monthly),
        "conditions": conditions,
        "conditions_passed": passed,
        "gate_passed": passed == len(conditions),
        "declared_trials": 1,
        "not_measured_rule": "None where a statistic cannot be computed; never 0",
    }
