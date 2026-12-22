"""Permanent home for the `pf` primitives the entry engine asks for.

WHY THIS FILE EXISTS
The original lived at `~/.hermes/cache/scratch/sweep_session/portfast.py`. The scratch pruner deleted
it, which silently broke every tool that called `entry_controls._pf()` -- the records they produced
became unreproducible the moment the cache rotated. A module a delivered record depends on cannot
live in a pruned cache.

Every definition here is pinned by EXACT reproduction of R17: EURUSD 561 trades / 27.6660734377 bps /
t 3.7066157198, GBPUSD 543 / 14.2792160038, USDCHF 1731 / 11.4764500100. If a change to this file
moves those numbers, the change is wrong.

`run()` decides every entry, stop, hold and size. This module only supplies the data plumbing.
"""
from __future__ import annotations

import statistics
from typing import Any, Dict, List, Optional, Sequence, Tuple

__all__ = ["CONTRACT", "ATR_LOOKBACK", "BOUNDARY_COMMENT", "PortFast", "prep", "metrics", "_prep"]

CONTRACT = 100000.0
BOUNDARY_COMMENT = "end of test"
ATR_LOOKBACK = 14                 # pinned: 14 reproduces R17's 561 trades / 27.6661 bps exactly


def prep(bars: Sequence[Any]) -> Tuple[Dict[int, Any], List[int], Dict[int, int], Dict[int, float]]:
    """(by_time, times, idx, atrc); atrc[t] = TR-ATR(14) over the 14 CLOSED bars before t."""
    by_time = {b.time: b for b in bars}
    times = sorted(by_time)
    m = len(times)
    trn = [0.0] * m
    for i in range(m):
        b = by_time[times[i]]
        if i == 0:
            trn[i] = b.high - b.low
        else:
            pc = by_time[times[i - 1]].close
            trn[i] = max(b.high - b.low, abs(b.high - pc), abs(b.low - pc))
    prefix = [0.0] * (m + 1)
    for i in range(m):
        prefix[i + 1] = prefix[i] + trn[i]
    atrc: Dict[int, float] = {}
    n = ATR_LOOKBACK
    for i, t in enumerate(times):
        if i < n:
            continue
        j = i - n
        b0 = by_time[times[j]]
        # the window's FIRST bar contributes its own high-low, not a prev-close range
        atrc[t] = ((prefix[i] - prefix[j]) - trn[j] + (b0.high - b0.low)) / n
    idx = {t: i for i, t in enumerate(times)}
    return by_time, times, idx, atrc


def metrics(tr: Sequence[Dict[str, Any]], contract: float = CONTRACT) -> Dict[str, Any]:
    """Per-round-trip statistics. Uses each trade's OWN `unit`, the same unit it was sized with."""
    if not tr:
        return {"trades": 0, "gross_bps_per_rt": None, "loo_gross_bps_per_rt": None,
                "t_stat": None, "win_rate": None}
    notion = [t["lots"] * t.get("unit", contract) * t["entry_price"] for t in tr]
    pnl = [float(t["pnl"]) for t in tr]
    tot = sum(notion)
    sd = statistics.stdev(pnl) if len(pnl) > 1 else None
    return {
        "trades": len(tr), "gross_usd": sum(pnl), "turnover_usd": tot,
        "gross_bps_per_rt": (sum(pnl) / tot * 1e4) if tot > 0 else None,
        "loo_gross_bps_per_rt": ((sum(pnl) - max(pnl)) / tot * 1e4) if tot > 0 else None,
        "t_stat": (statistics.mean(pnl) / sd * (len(pnl) ** 0.5)) if sd else None,
        "win_rate": sum(1 for p in pnl if p > 0) / len(pnl),
    }


_prep = prep            # the name the engine actually calls


class PortFast:
    """The `pf` object `entry_controls.run` expects."""

    CONTRACT = CONTRACT
    BOUNDARY_COMMENT = BOUNDARY_COMMENT

    def _prep(self, bars):
        return prep(bars)

    def sizing(self, equity, stop_distance, price):          # never called: sizing_fn is supplied
        return 0.0

    def metrics(self, tr):
        return metrics(tr, self.CONTRACT)
