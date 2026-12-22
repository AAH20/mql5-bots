"""Time-to-parallel-contracts planning model (ILLUSTRATIVE arithmetic).

A contract is one paid licence sale (a Market purchase or a direct-channel sale).
Deterministic expectation: squads hold parallel_per_squad active conversations
each, a conversation takes cycle_days median from first touch to paid, and a
win_rate share of conversations pay. No verified pipeline exists yet.
"""
from __future__ import annotations

import math
from typing import Any, Dict, Iterable, List

DEFAULTS: Dict[str, Any] = {
    "squads": 12,                # GTM motion: 12 squads
    "parallel_per_squad": 1.0,   # concurrent active conversations per squad
    "cycle_days": 14,            # median first touch -> paid (illustrative)
    "win_rate": 0.08,            # share of conversations that pay (illustrative)
    "ramp_days": 7,              # lead -> conversation entry (illustrative)
}


def time_to_contracts(n: int, squads: int = 12, parallel_per_squad: float = 1.0,
                      cycle_days: int = 14, win_rate: float = 0.08,
                      ramp_days: int = 7) -> Dict[str, Any]:
    """Expected calendar days to reach ``n`` paid licences (deterministic expectation)."""
    n = int(n)
    slots = squads * parallel_per_squad
    if n <= 0:
        return {"n": 0, "active_slots": slots, "cycles": 0, "days": 0, "months": 0.0}
    if slots <= 0:
        return {"n": n, "active_slots": slots, "wins_per_cycle": 0.0, "cycles": None,
                "days": None, "months": None,
                "note": "no capacity (squads / parallelism is zero) — no contracts projected"}
    wins_per_cycle = slots * win_rate
    if wins_per_cycle <= 0:
        return {"n": n, "active_slots": slots, "wins_per_cycle": wins_per_cycle,
                "cycles": None, "days": None, "months": None,
                "note": "win rate / capacity is zero — no contracts projected"}
    cycles = int(math.ceil(n / wins_per_cycle))
    days = ramp_days + cycles * cycle_days
    return {
        "n": n,
        "active_slots": round(slots, 2),
        "wins_per_cycle": round(wins_per_cycle, 3),
        "cycles": cycles,
        "days": days,
        "months": round(days / 30.44, 1),
    }


def parallel_vs_serial(n: int = 12, squads: int = 12, cycle_days: int = 14,
                       win_rate: float = 0.08, ramp_days: int = 7,
                       parallels: Iterable[float] = (1, 2, 3)) -> List[Dict[str, Any]]:
    """Time to ``n`` contracts across parallel-conversations-per-squad settings."""
    rows = []
    for p in parallels:
        r = time_to_contracts(n, squads=squads, parallel_per_squad=p, cycle_days=cycle_days,
                              win_rate=win_rate, ramp_days=ramp_days)
        rows.append({"parallel_per_squad": p, "active_slots": r["active_slots"],
                     "cycles": r["cycles"], "days": r["days"], "months": r["months"]})
    base = rows[0]["days"] if rows else None
    for row in rows:
        row["days_saved_vs_1x"] = ((base - row["days"])
                                   if base is not None and row["days"] is not None else None)
    return rows


def capacity_table(ns: Iterable[int] = (1, 2, 4, 8, 12), squads_list: Iterable[int] = (3, 6, 12),
                   parallel: float = 2.0, **kw) -> List[Dict[str, Any]]:
    """Months to N contracts for a grid of squad counts at a parallel setting."""
    out = []
    for s in squads_list:
        for n in ns:
            r = time_to_contracts(n, squads=s, parallel_per_squad=parallel, **kw)
            out.append({"squads": s, "n": n, "parallel_per_squad": parallel,
                        "months": r["months"], "days": r["days"], "cycles": r["cycles"]})
    return out
