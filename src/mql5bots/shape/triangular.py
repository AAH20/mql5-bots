"""Triangular arbitrage on one venue's own feed, with the boundary artefact made mechanical.

The candidate: `GBPJPY` must equal `GBPUSD * USDJPY`. A deviation beyond cost is a risk-free
round trip, so this is a genuine arbitrage search rather than another price-shape rule.

The hard part is not the arithmetic. Measured on 373,016 aligned 2024 bars, the median residual
is **-0.167 bps** against a **44.37 bps** round-trip cost, and the 23 bars that DO exceed cost
are all stamped `00:00:00` — at midnight one series carries the new day's open while another
still carries the previous close, which manufactures a 50-170 bps "deviation" out of a
timestamp mismatch. Nobody could have crossed at that difference, so counting it as an
opportunity would be the exact false positive this programme refuses.

So `classify_bar` splits every bar into TRADEABLE or BOUNDARY_ARTEFACT, `evaluate` reports them
separately, and a book whose only exceedances are boundary artefacts is NOT viable no matter
how large they look.
"""
import math
import statistics as st
import time
from typing import Dict, List, Optional, Sequence, Tuple

#: Two position changes x the programme's measured 22.185 bps per change (A2's own convention).
COST_BPS_PER_ROUND_TRIP = 44.37

#: A deviation stamped at the session boundary is a timestamp mismatch, never an opportunity.
BOUNDARY_HHMM = (0, 0)

#: A deviation must survive at least this many ADJACENT one-minute bars to be fillable. Measured:
#: both apparent opportunities in six years lasted exactly one bar and reverted to ~0 on the next,
#: which is a close-timestamp mismatch between the three series, not a spread anyone could cross.
MIN_PERSISTENT_BARS = 2

#: One M1 bar, in seconds. A gap larger than this breaks a run: the deviation was not observable
#: continuously.
BAR_SECONDS = 60

TRADEABLE = "TRADEABLE"
BOUNDARY = "BOUNDARY_ARTEFACT"


def align_m1(series: Dict[str, Dict[int, float]]) -> List[int]:
    """The timestamps ALL series share, ascending. A bar missing from any leg is not a triangle."""
    names = list(series)
    if not names:
        return []
    shared = set(series[names[0]])
    for name in names[1:]:
        shared = shared.intersection(series[name])
    return sorted(shared)


def residual_bps(a: Dict[int, float], b: Dict[int, float], c: Dict[int, float],
                 timestamps: Sequence[int]) -> List[Tuple[int, float]]:
    """`(timestamp, residual in bps)` where residual = (c - a*b) / (a*b).

    Positive means the cross (`c`) is RICH against its legs: buy the legs, sell the cross.
    Negative means it is CHEAP. The sign is kept because which side you trade depends on it.
    """
    out: List[Tuple[int, float]] = []
    for t in timestamps:
        pa, pb, pc = a.get(t), b.get(t), c.get(t)
        if not pa or not pb or not pc:
            continue
        implied = pa * pb
        if implied <= 0:
            continue
        out.append((t, (pc - implied) / implied * 1e4))
    return out


def classify_bar(ts: int) -> str:
    """TRADEABLE, or BOUNDARY_ARTEFACT if the bar sits at the session boundary.

    At `00:00` the three legs are not quoting the same instant, so the residual measures the
    timestamp gap rather than a price difference. It is not executable in principle.
    """
    if time.gmtime(ts)[3:5] == BOUNDARY_HHMM:
        return BOUNDARY
    return TRADEABLE


def evaluate(residuals: Sequence[Tuple[int, float]],
             cost_bps: float = COST_BPS_PER_ROUND_TRIP) -> dict:
    """Gate a residual book. `None` means NOT MEASURED; it never means zero."""
    if not residuals:
        return {"status": "NOT_MEASURED", "n_bars": 0, "median_bps": None, "mean_bps": None,
                "sd_bps": None, "exceedances": None, "tradeable_exceedances": None,
                "boundary_flagged": None, "longest_run_bars": None, "persistent_runs": None,
                "min_persistent_bars": MIN_PERSISTENT_BARS, "cost_bps": cost_bps,
                "shortfall_x": None,
                "viable": None, "why": "no aligned bars -- nothing was measured"}

    vals = [r for _, r in residuals]
    absvals = [abs(v) for v in vals]
    median = st.median(vals)
    exceed = [(t, v) for t, v in residuals if abs(v) > cost_bps]
    tradeable = [(t, v) for t, v in exceed if classify_bar(t) == TRADEABLE]
    boundary = [(t, v) for t, v in exceed if classify_bar(t) == BOUNDARY]

    if median is None or median == 0:
        shortfall = None
    else:
        shortfall = abs(cost_bps / median)

    # PERSISTENCE: group the tradeable exceedances into runs of ADJACENT one-minute bars. A single
    # bar is a timestamp mismatch between the three series; a run is a deviation that stayed
    # observable long enough to act on. Only a run can make the book viable.
    tradeable.sort()
    runs: List[int] = []
    cur = 0
    prev_t = None
    for t, _v in tradeable:
        if prev_t is not None and t - prev_t == BAR_SECONDS:
            cur += 1
        else:
            if cur:
                runs.append(cur)
            cur = 1
        prev_t = t
    if cur:
        runs.append(cur)
    longest_run = max(runs) if runs else 0
    persistent = [n for n in runs if n >= MIN_PERSISTENT_BARS]

    viable = bool(median > cost_bps and len(persistent) > 0)
    if viable:
        why = ("median residual exceeds cost and at least one TRADEABLE bar clears it"
               if tradeable else "not viable")
    elif tradeable and not persistent:
        why = ("%d TRADEABLE bar(s) cleared cost but the longest run is %d bar(s); a deviation must "
               "persist %d adjacent bars to be fillable" % (len(tradeable), longest_run,
                                                            MIN_PERSISTENT_BARS))
    elif exceed and not tradeable:
        why = ("every one of the %d cost-exceeding bars is a BOUNDARY ARTEFACT -- a timestamp "
               "mismatch at 00:00, not a price anyone could have crossed" % len(exceed))
    elif median <= cost_bps:
        why = ("median residual %.3f bps is inside the %.2f bps cost" % (median, cost_bps))
    else:
        why = "no tradeable exceedance"

    return {"status": "MEASURED", "n_bars": len(residuals),
            "median_bps": median, "mean_bps": st.mean(vals),
            "sd_bps": st.pstdev(vals) if len(vals) > 1 else 0.0,
            "exceedances": len(exceed), "tradeable_exceedances": len(tradeable),
            "boundary_flagged": len(boundary),
            "longest_run_bars": longest_run, "persistent_runs": len(persistent),
            "min_persistent_bars": MIN_PERSISTENT_BARS, "cost_bps": cost_bps,
            "shortfall_x": shortfall, "viable": viable, "why": why,
            "max_abs_bps": max(absvals) if absvals else None}
