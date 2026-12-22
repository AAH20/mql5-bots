#!/usr/bin/env python3
"""WAVE_PARAMS / R41 -- WHERE inside the 480-hour hold is the money actually made?

R14/R19 established that the edge is monotone in HOLDING TIME and best at 480 H1 bars. R37/R38
established that it collapses on finer grids with shorter trades. Both are statements about the
FULL hold. Neither says anything about the SHAPE of the path: an edge that is a real breakout
signal should pay in the first hours after the break and then decay; an edge that is drift/carry
should accrue roughly linearly for as long as the position is held.

This tool reconstructs, for every trade, the mark-to-market P&L at each whole hour h = 1..480 after
entry from the H1 bar closes, and compares it with the final realised P&L. From that curve:

  * the cumulative bps and the INCREMENTAL bps earned in each hour,
  * how many trades are still open at each hour,
  * the entry hour, the first 24 hours and everything beyond hour 24, as separate blocks,
  * the share of the final realised edge accrued by hours 1, 2, 4, 8, 24, and the hour at which
    cumulative bps first reaches 90% of final.

HYPOTHESIS, REGISTERED BEFORE ANY CURVE WAS COMPUTED
  H_signal  the breakout is information that decays: the increments concentrate in the first hours
            after entry and the curve flattens; 90% of the final edge is on the books by hour 60 and
            less than 25% of it is earned after hour 24.
  H_carry   the breakout is not the earner: the position is paid for being held, so the increments
            are spread across the hold and the curve is close to linear; 90% is not reached until
            hour 240 or later, or 50%+ of the edge is earned after hour 24.

DECISION RULE, FIXED BEFORE THE RUN
  hour_90 <= 60  AND  share_after_24 <= 0.25   -> FRONT_LOADED_SIGNAL
  hour_90 >= 240 OR   share_after_24 >= 0.50   -> CARRY
  otherwise                                    -> MIXED
  Evaluated on the PRIMARY series only: the three R17 cells pooled, EXCLUDING the year-end marks.
  The exclusion is pre-registered because a trade force-closed at the year boundary is not a
  480-hour hold -- its "final" is a truncated number and its curve plateaus early by construction,
  which biases the ALL series toward looking front-loaded. Both series are reported; only the
  primary one decides.

ESTIMATOR
  bps are the SAME ratio estimator R17 reports (sum of P&L over sum of notional x 1e4), so the curve
  at the trade's exit must equal R17's recorded bps EXACTLY. That identity is the validation of the
  whole reconstruction and is asserted, not assumed. An unweighted mean bps per trade is reported
  alongside because the question asks for "mean bps per trade".

WHY THE CURVE RUNS PAST HOUR 480
  The hold is 480 wall-clock hours but the exit prints at the FIRST BAR at or after
  entry + 480h. When that instant falls in a weekend/holiday gap the position stays open and closes
  at the next available bar's open, so a small part of the P&L is not on the books at the 480-hour
  mark. The curve is therefore carried to the trade's own exit hour and the gap-settlement block is
  reported separately rather than folded into the hold. Without this the reconstruction stopped ~0.4%
  short of the realised number -- which is exactly what the identity gate caught.

TAPE GAPS
  GBPUSD's 2007 file has holes (1132h and 2169h with no bars). The 480-hour time stop can only fire
  at the first bar after entry+480h, so three trades ran to 805-2231 hours. Inside h<=480 the mark is
  carried flat across the hole and is unaffected; those trades are listed under
  `tape_gap_distorted_trades` rather than quietly averaged in.

TRADES STILL OPEN AT THE END OF THE SAMPLE
  `entry_controls.run` marks every position that is still open at the last bar of a calendar year
  ("end of test", `carried=True`). Nothing is left open at the end of the sample, but each of those
  marks is a TRUNCATED hold: it is counted, its bps and its hours held are reported, and every curve
  is recomputed without it. They are one entry per year, always the December entry, so they are also
  one repeated seasonal bet rather than N independent observations.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/hold_decay.py [--write] [--hours 480]
                                                              [--symbols EURUSD,GBPUSD,USDCHF]
"""
from __future__ import annotations

import argparse
import bisect
import importlib.util
import json
import math
import os
import statistics
import sys
from array import array
from typing import Any, Dict, List, Optional, Sequence

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for p in (os.path.join(_ROOT, "src"), _ROOT, _HERE):
    if p not in sys.path:
        sys.path.insert(0, p)

OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R41_hold_decay.json")
R17 = os.path.join(OUT_DIR, "R17_family_transfer.json")
SYMBOLS = ("EURUSD", "GBPUSD", "USDCHF")
HOUR = 3600
BPS = 1e4
MILESTONES = (1, 2, 4, 8, 24, 48, 120, 240, 480)
POOLED = "POOLED"


def _mod(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)                # type: ignore[union-attr]
    return m


def _r(v: Optional[float], nd: int = 6) -> Optional[float]:
    return None if v is None else round(float(v), nd)


def _mean_sd(xs: Sequence[float]):
    n = len(xs)
    if n < 2:
        return (xs[0] if n else None), None
    mu = sum(xs) / n
    var = sum((x - mu) ** 2 for x in xs) / (n - 1)
    return mu, math.sqrt(var)


def _tstat(xs: Sequence[float]) -> Optional[float]:
    mu, sd = _mean_sd(xs)
    if mu is None or sd is None or sd <= 0 or len(xs) < 3:
        return None
    return mu / (sd / (len(xs) ** 0.5))


# ---------------------------------------------------------------- mark-to-market paths

def exit_hour(entry_time: int, exit_time: int) -> int:
    """First whole hour h at which the trade is closed: mark(h) is the realised exit price."""
    return max(1, int(math.ceil((exit_time - entry_time) / float(HOUR))))


def mtm_paths(trades: Sequence[Dict[str, Any]], bars, times, idx, unit: float, hours: int):
    """Per-trade mark-to-market bps at h = 1..max(hours, own exit hour) after entry.

    mark(h) = close of the LAST H1 bar at or before `entry_time + h*HOUR`, so a weekend or holiday
    carries the last close flat -- what a live position would show. From the trade's own exit hour
    onward the mark is the realised exit price, which makes the path piecewise-exact and makes
    cum(final) equal the realised P&L by construction.
    """
    out = []
    for t in trades:
        e_t = int(t["entry_time"])
        x_t = int(t["exit_time"])
        jx = idx[x_t]
        ent = float(t["entry_price"])
        xp = float(t["exit_price"])
        lots = float(t["lots"])
        d = 1.0 if t["side"] == "buy" else -1.0
        notional = lots * unit * ent
        hx = exit_hour(e_t, x_t)
        n = max(hours, hx)
        path = array("d")
        for h in range(1, n + 1):
            if h >= hx:
                price = xp
            else:
                j = bisect.bisect_right(times, e_t + h * HOUR) - 1
                price = xp if j >= jx else float(bars[j].close)
            path.append(d * lots * unit * (price - ent) / notional * BPS if notional else 0.0)
        out.append({"bps": path, "notional": notional, "entry_time": e_t, "exit_time": x_t,
                    "exit_hour": hx, "hours_held": (x_t - e_t) / float(HOUR),
                    "carried": bool(t.get("carried")), "reason": t["reason"],
                    "side": t["side"], "year": int(t["year"]), "pnl": float(t["pnl"])})
    return out


def curve(paths: Sequence[Dict[str, Any]], hours_nominal: int) -> Dict[str, Any]:
    """Aggregate MTM curve. Primary bps = sum(bps_i * notional_i) / sum(notional_i) x 1e4."""
    tot_not = sum(p["notional"] for p in paths)
    n = len(paths)
    if not n or tot_not <= 0:
        return {"hours": [], "cumulative_bps": [], "incremental_bps": [],
                "cumulative_mean_bps_per_trade": [], "incremental_mean_bps_per_trade": [],
                "trades_open": [], "incremental_t_stat": [], "final_bps": None,
                "final_mean_bps": None, "trades": n, "notional": tot_not,
                "h_ext": hours_nominal, "paths": paths}
    w = [p["notional"] / tot_not for p in paths]
    lens = [len(p["bps"]) for p in paths]
    h_ext = max(lens)
    cum: List[Optional[float]] = []
    cum_mean: List[Optional[float]] = []
    inc: List[Optional[float]] = []
    inc_mean: List[Optional[float]] = []
    inc_t: List[Optional[float]] = []
    n_open: List[int] = []
    prev_agg = prev_mean = 0.0
    for h in range(1, h_ext + 1):
        k = h - 1
        agg = 0.0
        s = 0.0
        nopen = 0
        live: List[float] = []
        for j, pt in enumerate(paths):
            b = pt["bps"]
            ln = lens[j]
            v = b[k] if k < ln else b[ln - 1]
            agg += v * w[j]
            s += v
            if paths[j]["entry_time"] + h * HOUR < paths[j]["exit_time"]:
                nopen += 1
            # increment earned by the trades that were exposed DURING hour h
            if k == 0:
                live.append(v)                      # every trade is exposed in the entry hour
            elif paths[j]["entry_time"] + k * HOUR < paths[j]["exit_time"]:
                prev = b[k - 1] if (k - 1) < ln else b[ln - 1]
                live.append(v - prev)
        m = s / n
        cum.append(agg)
        cum_mean.append(m)
        inc.append(agg - prev_agg)
        inc_mean.append(m - prev_mean)
        inc_t.append(_tstat(live))
        prev_agg, prev_mean = agg, m
        n_open.append(nopen)
    return {"hours": list(range(1, h_ext + 1)), "cumulative_bps": cum, "incremental_bps": inc,
            "cumulative_mean_bps_per_trade": cum_mean, "incremental_mean_bps_per_trade": inc_mean,
            "trades_open": n_open, "incremental_t_stat": inc_t,
            "final_bps": cum[-1] if cum else None, "final_mean_bps": cum_mean[-1] if cum_mean else None,
            "trades": n, "notional": tot_not, "h_ext": h_ext, "paths": paths}


def _at(series: Sequence[Optional[float]], h: int) -> Optional[float]:
    if h < 1 or h > len(series):
        return None
    return series[h - 1]


def hour_to_frac(series: Sequence[Optional[float]], final: Optional[float], frac: float) -> Optional[int]:
    if final is None or final <= 0:
        return None
    for i, v in enumerate(series):
        if v is not None and v >= frac * final:
            return i + 1
    return None


def hour_to_frac_sustained(series: Sequence[Optional[float]], final: Optional[float],
                           frac: float) -> Optional[int]:
    """First hour after which the curve STAYS at or above `frac` of final (None if never)."""
    if final is None or final <= 0:
        return None
    thr = frac * final
    last_below = 0
    for i, v in enumerate(series):
        if v is None or v < thr:
            last_below = i + 1
    return (last_below + 1) if 0 < last_below < len(series) else (1 if last_below == 0 else None)


def summarise(c: Dict[str, Any], paths: Sequence[Dict[str, Any]], hours: int) -> Dict[str, Any]:
    cum, inc, final = c["cumulative_bps"], c["incremental_bps"], c["final_bps"]
    final_mean = c["final_mean_bps"]
    h_ext = c["h_ext"]
    held = [p["hours_held"] for p in paths]
    stops = [p for p in paths if p["reason"] == "stop"]
    timestops = [p for p in paths if p["reason"] == "time_stop"]
    carried = [p for p in paths if p["carried"]]

    def share(h):
        v = _at(cum, h)
        return (v / final) if (v is not None and final not in (None, 0)) else None

    def block(a: int, b: int) -> Dict[str, Any]:
        b = min(b, h_ext)
        if a > b or a < 1:
            return {"from_hour": a, "to_hour": b, "bps": None, "t_stat": None, "hours": 0,
                    "bps_per_hour": None, "share_of_final": None}
        va = _at(cum, a - 1) if a > 1 else 0.0
        vb = _at(cum, b)
        dels = []
        for pt in paths:
            ln = len(pt["bps"])
            hi = pt["bps"][b - 1] if b - 1 < ln else pt["bps"][ln - 1]
            lo = (pt["bps"][a - 2] if a > 1 and (a - 2) < ln else (pt["bps"][ln - 1] if a > 1 else 0.0))
            dels.append(hi - lo)
        return {"from_hour": a, "to_hour": b,
                "bps": None if (va is None or vb is None) else vb - va,
                "share_of_final": (None if (va is None or vb is None or not final) else (vb - va) / final),
                "t_stat": _tstat(dels), "hours": b - a + 1,
                "bps_per_hour": (None if (va is None or vb is None) else (vb - va) / (b - a + 1))}

    first24, beyond24 = block(1, 24), block(25, hours)
    settle = block(hours + 1, h_ext)
    buckets = ((1, 1), (2, 4), (5, 8), (9, 24), (25, 48), (49, 120), (121, 240), (241, hours))
    rate_ratio = None
    if first24["bps_per_hour"] is not None and beyond24["bps_per_hour"] not in (None, 0):
        rate_ratio = first24["bps_per_hour"] / beyond24["bps_per_hour"]

    return {
        "trades": c["trades"],
        "final_bps": _r(final),
        "final_mean_bps_per_trade": _r(final_mean),
        "final_usd": _r(sum(p["pnl"] for p in paths), 2),
        "milestones": [
            {"hour": h, "cumulative_bps": _r(_at(cum, h)), "incremental_bps": _r(_at(inc, h)),
             "cumulative_mean_bps_per_trade": _r(_at(c["cumulative_mean_bps_per_trade"], h)),
             "incremental_mean_bps_per_trade": _r(_at(c["incremental_mean_bps_per_trade"], h)),
             "share_of_final": _r(share(h)), "trades_open": _at(c["trades_open"], h),
             "incremental_t_stat": _r(_at(c["incremental_t_stat"], h))}
            for h in MILESTONES if h <= hours],
        "entry_hour": {"bps": _r(_at(inc, 1)),
                       "share_of_final": _r(share(1) if final else None),
                       "t_stat": _r(_at(c["incremental_t_stat"], 1)),
                       "cumulative_bps": _r(_at(cum, 1))},
        "first_24h": first24,
        "beyond_24h": beyond24,
        "rate_profile_bps_per_hour": [dict(block(a, b), bucket="%d-%d" % (a, b))
                                      for a, b in buckets if b <= hours],
        "post_hold_gap_settlement": settle,
        "per_hour_rate_ratio_first24_over_beyond24": _r(rate_ratio),
        "hours_to_90pct_of_final": hour_to_frac(cum, final, 0.90),
        "hours_to_90pct_of_final_sustained": hour_to_frac_sustained(cum, final, 0.90),
        "ninety_pct_first_crossing_is_durable": (hour_to_frac(cum, final, 0.90) is not None and
                                                 hour_to_frac_sustained(cum, final, 0.90) is not None and
                                                 hour_to_frac_sustained(cum, final, 0.90) <=
                                                 hour_to_frac(cum, final, 0.90)),
        "hours_to_90pct_of_mean_final": hour_to_frac(c["cumulative_mean_bps_per_trade"], final_mean, 0.90),
        "hours_to_50pct_of_final": hour_to_frac(cum, final, 0.50),
        "hours_to_50pct_of_final_sustained": hour_to_frac_sustained(cum, final, 0.50),
        "tape_gap_distorted_trades": {
            "rule": "exit hour > nominal hold + 72h, i.e. beyond any weekend/holiday gap: the 480-hour "
                    "time stop could only fire that late because the tape has no bars in between",
            "trades": [{"year": p["year"], "hours_held": _r(p["hours_held"], 1),
                        "bps": _r(p["pnl"] / p["notional"] * BPS if p["notional"] else None),
                        "reason": p["reason"]}
                       for p in paths if p["exit_hour"] > hours + 72],
            "count": sum(1 for p in paths if p["exit_hour"] > hours + 72),
            "bps": _r(sum(p["pnl"] for p in paths if p["exit_hour"] > hours + 72) /
                      sum(p["notional"] for p in paths if p["exit_hour"] > hours + 72) * BPS)
            if any(p["exit_hour"] > hours + 72 for p in paths) else None,
            "effect_on_curve": "none inside h<=480: the mark is carried flat across the missing bars; "
                               "these trades settle in the post-480 block",
        },
        "hours_to_100pct_of_final": hour_to_frac(cum, final, 1.00 - 1e-12),
        "share_of_final_after_24h": _r(None if not final else 1.0 - (share(24) or 0.0)),
        "share_of_final_at_480h": _r(share(hours)),
        "cumulative_bps_at_480h": _r(_at(cum, hours)),
        "max_cumulative_bps": _r(max(v for v in cum if v is not None)),
        "min_cumulative_bps": _r(min(v for v in cum if v is not None)),
        "share_of_hours_with_positive_increment": _r(
            sum(1 for v in inc if v is not None and v > 0) / float(len(inc))),
        "hold_hours": {"mean": _r(statistics.mean(held), 3),
                       "median": _r(statistics.median(held), 3),
                       "min": _r(min(held), 3), "max": _r(max(held), 3),
                       "share_reaching_480": _r(sum(1 for h in held if h >= hours - 0.5) / len(held)),
                       "share_exit_stop": _r(len(stops) / float(len(paths))),
                       "share_exit_time_stop": _r(len(timestops) / float(len(paths)))},
        "exits_after_the_480h_mark": {
            "note": "the position is still open at entry+480h when the market is shut at that instant, "
                    "so it closes at the next available bar's open -- a weekend, not a rule change",
            "trades": sum(1 for p in paths if 480 < p["exit_hour"] <= hours + 72),
            "share": _r(sum(1 for p in paths if 480 < p["exit_hour"] <= hours + 72) / float(len(paths))),
            "max_extra_hours_weekend_only": max([p["exit_hour"] - hours for p in paths
                                                 if p["exit_hour"] <= hours + 72] or [0]),
            "plus_tape_gap_distorted": sum(1 for p in paths if p["exit_hour"] > hours + 72),
            "bps_settling_after_480h": settle["bps"],
        },
        "carried": {"trades": len(carried),
                    "share": _r(len(carried) / float(len(paths))),
                    "bps": _r(sum(p["pnl"] for p in carried) /
                              sum(p["notional"] for p in carried) * BPS) if carried else None,
                    "mean_hours_held": _r(statistics.mean([p["hours_held"] for p in carried]), 3)
                    if carried else None,
                    "share_of_total_pnl": _r(sum(p["pnl"] for p in carried) /
                                             sum(p["pnl"] for p in paths)) if carried else None},
        "open_at_sample_end": 0,
        "open_at_sample_end_note": "the engine marks every position still open at a calendar-year "
                                   "boundary to that year's last close (reason 'end of test', "
                                   "carried=True), so no trade survives the sample; those marks are "
                                   "truncated holds and are reported as `carried`",
    }


def _curve_record(c: Dict[str, Any], hours: int) -> Dict[str, Any]:
    keep = hours
    return {"hours": c["hours"][:keep],
            "cumulative_bps": [_r(v) for v in c["cumulative_bps"][:keep]],
            "incremental_bps": [_r(v) for v in c["incremental_bps"][:keep]],
            "cumulative_mean_bps_per_trade": [_r(v) for v in c["cumulative_mean_bps_per_trade"][:keep]],
            "incremental_mean_bps_per_trade": [_r(v) for v in c["incremental_mean_bps_per_trade"][:keep]],
            "trades_open": c["trades_open"][:keep],
            "incremental_t_stat": [_r(v) for v in c["incremental_t_stat"][:keep]],
            "trades": c["trades"], "final_bps": _r(c["final_bps"]),
            "nominal_hold_hours": hours, "curve_extends_to_hour": c["h_ext"]}


# ---------------------------------------------------------------- main

def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--hours", type=int, default=480)
    ap.add_argument("--symbols", default=",".join(SYMBOLS))
    args = ap.parse_args(argv)
    H = args.hours
    syms = tuple(s.strip() for s in args.symbols.split(",") if s.strip())

    with open(R17) as fh:
        r17 = {r["symbol"]: r["best"] for r in json.load(fh)["results"]
               if r.get("status") == "MEASURED"}

    ec = _mod("ec", os.path.join(_HERE, "entry_controls.py"))
    pr = _mod("pr", os.path.join(_HERE, "portable_replication.py"))
    pf = ec._pf()

    record: Dict[str, Any] = {
        "unit": "R41", "wave": "WAVE_PARAMS",
        "question": "where inside the 480-hour hold is the money made -- the entry hour, the first "
                    "day, or steadily across the whole hold?",
        "hypothesis_pre_registered": True,
        "pre_registered_hypothesis": {
            "h_signal": "the breakout is information that decays: increments concentrate in the "
                        "first hours after entry and the curve flattens; 90% of the final edge on "
                        "the books by hour 60, less than 25% earned after hour 24",
            "h_carry": "the breakout is not the earner and the position is paid for being held: "
                       "increments spread across the hold, the curve close to linear, 90% not "
                       "reached until hour 240+ or 50%+ earned after hour 24",
            "decision_rule": "FRONT_LOADED_SIGNAL if hour_90 <= 60 and share_after_24 <= 0.25; "
                             "CARRY if hour_90 >= 240 or share_after_24 >= 0.50; else MIXED",
            "evaluated_on": "POOLED/ex_carried (the three R17 cells), pre-registered because a "
                            "year-end mark is not a 480-hour hold and its curve plateaus early by "
                            "construction, which biases the ALL series toward 'front-loaded'",
            "registered_before": "any mark-to-market curve was computed; this tool and its decision "
                                 "rule were written before the run",
        },
        "trials_in_this_test": 1,
        "cells_searched": 0,
        "parameters_optimised": False,
        "effect_on_family_trial_count": 0,
        "effect_on_family_trial_count_note":
            "no parameter cell is selected or searched: the three symbols, their frozen vectors and "
            "their 480-bar hold are R17's, unchanged, and the output is a descriptive decomposition "
            "of those exact trades. The family trial count is therefore unchanged. Using the curve "
            "to pick a DIFFERENT hold length would be a new trial and is deliberately not done.",
        "grid": {"resolution_hours": 1, "nominal_hold_hours": H,
                 "mark": "close of the last H1 bar at or before entry_time + h hours (flat through "
                         "weekend gaps); realised exit price from the trade's own exit hour onward",
                 "bps_estimator": "sum(bps_i * notional_i)/sum(notional_i), bps_i = pnl_i/notional_i"
                                  " x 1e4 -- R17's own estimator, so the curve must land on R17's "
                                  "recorded bps exactly at each trade's exit",
                 "cost": "gross (the R17 baseline); no spread is charged inside the curve"},
        "not_measured_rule": "null where a quantity cannot be computed; never 0",
        "results": {}, "curves": {},
    }

    # ---- 1. baseline gate: reproduce R17 exactly for all three, or stop
    checks: Dict[str, Any] = {}
    per_sym: Dict[str, Dict[str, Any]] = {}
    for sym in syms:
        b = r17[sym]
        bars = pr.h1_bars(sym)
        if not bars:
            checks[sym] = {"ok": False, "reason": "no H1 bars"}
            continue
        prepped = pf._prep(bars)
        sf = pr.make_sizing(sym)
        tr = ec.run(pf, bars, prepped, mode="real", sizing_fn=sf, open_hour=b["open_hour"],
                    session_hours=16, range_bars=3, atr_mult=b["atr_mult"],
                    hold_bars=b["hold_bars"])
        m = pf.metrics(tr)
        got, want_n, want_bps = m.get("gross_bps_per_rt"), int(b["trades"]), float(b["gross_bps"])
        ok = (m.get("trades") == want_n and got is not None and abs(got - want_bps) < 1e-6)
        checks[sym] = {"trades": m.get("trades"), "r17_trades": want_n,
                       "gross_bps": got, "r17_bps": want_bps,
                       "hours_hold": b["hold_bars"], "open_hour": b["open_hour"],
                       "atr_mult": b["atr_mult"], "ok": ok}
        if ok:
            unit = pr.SPEC[sym]["unit"] or pr.SPEC[sym]["contract"]
            paths = mtm_paths(tr, bars, prepped[1], prepped[2], unit, H)
            recon = (sum(p["bps"][-1] * p["notional"] for p in paths) /
                     sum(p["notional"] for p in paths))
            checks[sym]["mtm_at_exit_bps"] = recon
            checks[sym]["mtm_identity_ok"] = abs(recon - want_bps) < 1e-6
            checks[sym]["curve_extends_to_hour"] = max(p["exit_hour"] for p in paths)
            checks[sym]["trades_exiting_after_480h"] = sum(1 for p in paths if p["exit_hour"] > H)
            per_sym[sym] = paths
        del prepped, bars, tr

    record["baseline_gate"] = {"checks": checks,
                               "all_reproduce": all(v.get("ok") for v in checks.values()),
                               "all_mtm_identity": all(v.get("mtm_identity_ok") for v in checks.values())}
    if not record["baseline_gate"]["all_reproduce"]:
        record["status"] = "BASELINE_FAILED -- no decay curve is reported"
        if args.write:
            os.makedirs(OUT_DIR, exist_ok=True)
            with open(OUT, "w") as fh:
                json.dump(record, fh, indent=2, sort_keys=True)
        print("BASELINE FAILED:", json.dumps(checks, indent=2, default=str))
        return 2
    if not record["baseline_gate"]["all_mtm_identity"]:
        record["status"] = "MTM_IDENTITY_FAILED -- reconstruction does not land on the realised bps"
        if args.write:
            os.makedirs(OUT_DIR, exist_ok=True)
            with open(OUT, "w") as fh:
                json.dump(record, fh, indent=2, sort_keys=True)
        print("MTM IDENTITY FAILED:", json.dumps(checks, indent=2, default=str))
        return 3

    # ---- 2/3. curves and summaries
    pooled_all: List[Dict[str, Any]] = []
    pooled_clean: List[Dict[str, Any]] = []
    for sym in syms:
        paths = per_sym[sym]
        sets = (("all", paths),
                ("ex_carried", [p for p in paths if not p["carried"]]),
                ("carried", [p for p in paths if p["carried"]]))
        record["results"][sym] = {}
        for name, pset in sets:
            if not pset:
                record["results"][sym][name] = {"status": "NOT MEASURED -- empty subset"}
                continue
            c = curve(pset, H)
            record["results"][sym][name] = summarise(c, pset, H)
            record["curves"]["%s/%s" % (sym, name)] = _curve_record(c, H)
        pooled_all.extend(paths)
        pooled_clean.extend([p for p in paths if not p["carried"]])

    for name, pset in (("all", pooled_all), ("ex_carried", pooled_clean)):
        c = curve(pset, H)
        record["results"][POOLED + "/" + name] = summarise(c, pset, H)
        record["curves"][POOLED + "/" + name] = _curve_record(c, H)

    # ---- verdict on the pre-registered primary series
    def _label(hh: Optional[int], aa: Optional[float]) -> str:
        if hh is None or aa is None:
            return "NOT MEASURED"
        if hh <= 60 and aa <= 0.25:
            return "FRONT_LOADED_SIGNAL"
        if hh >= 240 or aa >= 0.50:
            return "CARRY"
        return "MIXED"

    record["per_symbol_verdict"] = {}
    for sym in syms:
        s = record["results"][sym]["ex_carried"]
        record["per_symbol_verdict"][sym] = {
            "label": _label(s["hours_to_90pct_of_final"], s["share_of_final_after_24h"]),
            "final_bps": s["final_bps"], "hour_90": s["hours_to_90pct_of_final"],
            "hour_90_sustained": s["hours_to_90pct_of_final_sustained"],
            "share_after_24h": s["share_of_final_after_24h"],
            "entry_hour_share": (s["entry_hour"] or {}).get("share_of_final"),
            "first_24h_share": (s["first_24h"] or {}).get("share_of_final"),
            "beyond_24h_t_stat": (s["beyond_24h"] or {}).get("t_stat"),
            "median_hold_hours": (s["hold_hours"] or {}).get("median"),
            "share_reaching_480h": (s["hold_hours"] or {}).get("share_reaching_480"),
            "share_exit_stop": (s["hold_hours"] or {}).get("share_exit_stop"),
        }

    key = POOLED + "/ex_carried"
    prim = record["results"][key]
    h90 = prim["hours_to_90pct_of_final"]
    h90s = prim["hours_to_90pct_of_final_sustained"]
    after = prim["share_of_final_after_24h"]
    lab = _label(h90, after)
    meaning = {"FRONT_LOADED_SIGNAL": "earned by the ENTRY: the money is made in the hours "
                                      "immediately after the break and the rest of the 480-hour "
                                      "hold is dead time",
               "CARRY": "NOT earned by the entry: it accrues across the hold, i.e. the position is "
                        "paid for being held (drift/carry), not for the breakout",
               "MIXED": "partly front-loaded and partly accrued across the hold; the entry hour and "
                        "the tail both contribute materially",
               "NOT MEASURED": "undetermined: the pooled curve has no positive final edge to take "
                               "90% of"}.get(lab, "")
    ratio = prim["per_hour_rate_ratio_first24_over_beyond24"]
    f24, b24 = prim["first_24h"], prim["beyond_24h"]
    caveat = ""
    if ratio is not None and ratio > 2.0 and lab == "CARRY":
        caveat = (" The early hours do earn at a higher per-hour rate (%.2f x), but they are only %.0f%% "
                  "of the exposure window and carry %.1f%% of the edge, so the aggregate is still "
                  "carried by the hold and not by the entry." % (ratio, 100.0 * 24.0 / H,
                                                                 100.0 * (f24["share_of_final"] or 0.0)))
    ps = record["per_symbol_verdict"]
    long_hold = [s for s in syms if (ps[s].get("median_hold_hours") or 0) >= 0.5 * H]
    short_hold = [s for s in syms if s not in long_hold]
    dispersion = ""
    if long_hold and short_hold:
        dispersion = (" The pool is a mixture of two different holds: %s reach hour 480 in %s of their "
                      "trades (median hold %s h) and read %s, while %s has a median hold of %s h with "
                      "%s of trades stopped out and reads %s. So the pooled label describes the blend: "
                      "the question 'is the 480-hour hold front-loaded' has to be answered by the cells "
                      "that actually hold for 480 hours."
                      % (" and ".join(long_hold),
                         "/".join("%.0f%%" % (100.0 * (ps[s]["share_reaching_480h"] or 0.0)) for s in long_hold),
                         "/".join("%.0f" % (ps[s]["median_hold_hours"] or 0.0) for s in long_hold),
                         "/".join(ps[s]["label"] for s in long_hold),
                         " and ".join(short_hold),
                         "/".join("%.0f" % (ps[s]["median_hold_hours"] or 0.0) for s in short_hold),
                         "/".join("%.0f%%" % (100.0 * (ps[s]["share_exit_stop"] or 0.0)) for s in short_hold),
                         "/".join(ps[s]["label"] for s in short_hold)))
    record["verdict_label"] = lab
    record["verdict_series"] = key
    record["verdict"] = (
        "%s -- on %d pooled clean trades the final %.3f bps accrues: %.3f bps in the entry hour "
        "(%.1f%% of final, t %s), %.3f bps across the first 24 hours (%.1f%% of final, t %s), and "
        "%.3f bps in hours 25-480 (%.1f%% of final, t %s) which is %.0f%% of the holding window. "
        "90%% of the final edge is first on the books at hour %s of 480%s. %s%s%s"
        % (lab, prim["trades"], prim["final_bps"] or 0.0,
           prim["entry_hour"]["bps"] or 0.0,
           100.0 * (prim["entry_hour"]["share_of_final"] or 0.0),
           ("%.2f" % prim["entry_hour"]["t_stat"]) if prim["entry_hour"]["t_stat"] is not None else "None",
           f24["bps"] or 0.0, 100.0 * (f24["share_of_final"] or 0.0),
           ("%.2f" % f24["t_stat"]) if f24["t_stat"] is not None else "None",
           b24["bps"] or 0.0, 100.0 * (after if after is not None else 0.0),
           ("%.2f" % b24["t_stat"]) if b24["t_stat"] is not None else "None",
           100.0 * (H - 24.0) / H,
           h90 if h90 is not None else "never reached",
           (", and only holds above 90%% from hour %d -- the first crossing is not durable"
            % h90s) if (h90s is not None and h90 is not None and h90s > h90) else "",
           meaning, caveat, dispersion))
    record["mixture_note"] = ("a pooled curve over cells with different median holds mixes EXIT RULES, "
                              "not just instruments: a cell whose stops fire in a day realises its P&L "
                              "early by construction and cannot look back-loaded")
    record["aggregates_all_series"] = {
        k: {"trades": v.get("trades"), "final_bps": v.get("final_bps"),
            "hour_90": v.get("hours_to_90pct_of_final"),
            "entry_hour_bps": (v.get("entry_hour") or {}).get("bps"),
            "first_24h_bps": (v.get("first_24h") or {}).get("bps"),
            "beyond_24h_bps": (v.get("beyond_24h") or {}).get("bps"),
            "share_after_24h": v.get("share_of_final_after_24h"),
            "rate_ratio": v.get("per_hour_rate_ratio_first24_over_beyond24")}
        for k, v in record["results"].items() if "final_bps" in v}

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)

    # ---- console
    print("baseline gate (R17 exact):")
    for k, v in checks.items():
        print("  %-7s trades %5s/%5s  bps %.10f/%.10f  ok=%s  mtm_at_exit %.10f  identity=%s"
              % (k, v.get("trades"), v.get("r17_trades"), v.get("gross_bps") or 0.0,
                 v.get("r17_bps") or 0.0, v.get("ok"), v.get("mtm_at_exit_bps") or 0.0,
                 v.get("mtm_identity_ok")))
    print()
    print("%-20s %7s %10s %9s %9s %9s %9s %7s %7s" % (
        "series", "trades", "final", "hour1", "cum8", "cum24", "after24", "h90", "ratex"))
    print("-" * 96)
    for k in record["results"]:
        s = record["results"][k]
        if "final_bps" not in s:
            continue
        ms = {m["hour"]: m for m in s["milestones"]}
        print("%-20s %7d %10.3f %9.3f %9.3f %9.3f %9.3f %7s %7s" % (
            k, s["trades"], s["final_bps"] or 0.0,
            (ms.get(1) or {}).get("cumulative_bps") or 0.0,
            (ms.get(8) or {}).get("cumulative_bps") or 0.0,
            (ms.get(24) or {}).get("cumulative_bps") or 0.0,
            (s["beyond_24h"] or {}).get("bps") or 0.0,
            s["hours_to_90pct_of_final"], s["per_hour_rate_ratio_first24_over_beyond24"]))
    print()
    print("%-8s %10s %8s %8s %9s %9s %10s  %s" % ("symbol", "final bps", "h90", "h90sus", "after24",
                                                 "med hold", "reach480", "label"))
    print("-" * 88)
    for s_, v in record["per_symbol_verdict"].items():
        print("%-8s %10.3f %8s %8s %8.1f%% %9.0f %9.0f%%  %s" % (
            s_, v["final_bps"] or 0.0, v["hour_90"], v["hour_90_sustained"],
            100.0 * (v["share_after_24h"] or 0.0), v["median_hold_hours"] or 0.0,
            100.0 * (v["share_reaching_480h"] or 0.0), v["label"]))
    print()
    for key in (POOLED + "/ex_carried", POOLED + "/all"):
        p = record["results"][key]
        print("== %s  (n=%d, final %.3f bps)" % (key, p["trades"], p["final_bps"]))
        print("%6s %12s %12s %9s %8s %8s" % ("hour", "cum bps", "incr bps", "share", "open", "inc t"))
        for m in p["milestones"]:
            print("%6d %12.3f %12.3f %8.1f%% %8d %8s" % (
                m["hour"], m["cumulative_bps"] or 0.0, m["incremental_bps"] or 0.0,
                100.0 * (m["share_of_final"] or 0.0), m["trades_open"],
                ("%.2f" % m["incremental_t_stat"]) if m["incremental_t_stat"] is not None else "None"))
        print("  rate profile (bps/hour by bucket):")
        for b in p["rate_profile_bps_per_hour"]:
            print("    %-9s %8.3f bps over %3d h  = %7.4f bps/h   t %6s"
                  % (b["bucket"], b["bps"] or 0.0, b["hours"], b["bps_per_hour"] or 0.0,
                     ("%.2f" % b["t_stat"]) if b["t_stat"] is not None else "None"))
        print()
    print("verdict:", record["verdict"])
    if args.write:
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
