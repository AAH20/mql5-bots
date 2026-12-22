#!/usr/bin/env python3
"""WAVE_PARAMS / R58 -- remove the ambiguity asymmetry from the R54 compression rule and re-measure.

WHAT IS BEING TESTED
    R54 declared a daily compression rule (bottom tercile of the trailing 250 daily ranges) and
    traded the NEXT day's first breakout of the previous day's extreme, stop at the opposite
    extreme, exit at the close. It produced 12,615 compressed trades at 9.394 bps gross / 9.216
    net (t 21.67) against 10,173 control trades at 2.323 bps, a difference of 7.071 bps (t 8.14).

    R56 then found the one defect that can undo it. When the FIRST M1 bar of the day touches BOTH
    the trigger and the stop, the intra-bar order is unknowable, and R54 skipped the day. That
    skip fires on 1,389 of 14,858 compressed days (9.35%) against 209 of 13,673 control days
    (1.53%) -- 6.12x more often on the treated side, because compressed days have their two
    levels 60.58 bps apart against 167.45 bps in the control. R56 bounded the damage: assume
    every skipped day loses its level distance (a hard floor -- the bar touched both levels, so
    the stop filled there) and the compressed arm falls to 2.454 gross, the difference to 3.548
    (t 3.96). Assume they all win and it rises. A bound is not a measurement.

    This test removes the asymmetry instead of bounding it. Two treatments, applied to BOTH arms
    with no other change to the rule:

      T1 DEFER              an ambiguous first bar is not a skip. The decision is deferred: the
                            day is entered on the first SUBSEQUENT bar that touches exactly one
                            level (a bar whose range straddles both is ambiguous again and is
                            deferred again), stop still at the opposite level, exit still the
                            close. Every previously-skipped day now produces a measured trade
                            instead of an assumption. No day is excluded from either arm.

      T2 SYMMETRIC EXCLUSION drop ambiguous days from BOTH arms. This is what R54/R55 already did
                            (the skip lives inside the shared arm runner, so it fired in both
                            arms), which is itself the finding: the asymmetry was never in the
                            application of the rule, it is in the RATE. T2 is reported with its
                            counts so that claim is on the record and checkable, and the residual
                            asymmetry it leaves behind is quantified.

    The question is not "is 9.2 bps positive" but "how much of 9.2 bps is a property of the rule
    and how much is a property of an exclusion that removes, six times more often on the treated
    side, the violent days the rule lives on".

BASELINE GATE
    Before any treatment runs, the pooled baseline must reproduce R54/R55 to the digit: 12,615
    trades at 9.393997271622258 gross / 9.215997271622259 net, t 21.67491711282092, control
    10,173 at 2.32349456814553, difference 7.070502703476728. The rule, the loader and the
    labeller are IMPORTED from compression_break, never re-typed, so the only thing that varies
    between arms and treatments is the ambiguity handling. A second gate checks the local
    simulator: with deferring disabled it must reproduce the imported simulator trade for trade
    (same day, side, entry, exit, gross bps) on every instrument.

ACCOUNTING
    trials_in_this_test = 0 and effect_on_family_trial_count = 0: this is a sensitivity analysis
    of an already-declared rule, run once. No constant is searched, no new cell is created, and
    the two treatments are the two ways to handle a known defect, both reported -- not the better
    of two tried.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/compression_ambiguity.py [--write]
       [--symbols EURUSD,US500] [--cache-file PATH] [--no-cache]
"""
from __future__ import annotations

import argparse
import datetime
import json
import math
import os
import pickle
import statistics
import sys
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for _p in (_HERE, os.path.join(_ROOT, "src"), _ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import compression_break as cb                                  # noqa: E402

OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R58_compression_ambiguity.json")

COST_BPS = cb.COST_BPS          # 0.178 bps round trip, the declared cost of R54
BPS = cb.BPS
ARMS: Tuple[str, str] = ("COMPRESSED", "UNCOMPRESSED")

#: R54/R55 pooled baseline, the gate. Exact floats, compared at 1e-9.
TARGET: Dict[str, float] = {
    "compressed_trades": 12615.0,
    "compressed_gross_bps": 9.393997271622258,
    "compressed_net_bps": 9.215997271622259,
    "compressed_t": 21.67491711282092,
    "control_trades": 10173.0,
    "control_gross_bps": 2.32349456814553,
    "control_net_bps": 2.145494568145531,
    "difference_bps": 7.070502703476728,
    "difference_t": 8.138379996227503,
    "compressed_skipped": 1389.0,
    "control_skipped": 209.0,
    "compressed_labelled": 14858.0,
    "control_labelled": 13673.0,
}
GATE_TOL = 1e-9

TREATMENT_DEFINITION: Dict[str, str] = {
    "T1_DEFER": (
        "an ambiguous first bar is deferred, not skipped: the day is entered on the first bar "
        "AFTER it that touches exactly one of the two levels, at that level (or at that bar's "
        "open when the bar gaps past it), stop still at the opposite level, exit still the day's "
        "close. A later bar that again straddles both levels is ambiguous again and is deferred "
        "again. A day that never produces an unambiguous touch before the close is reported as "
        "deferred_unresolved and counted, never assumed. Applied identically to both arms; no "
        "day is excluded from either arm."),
    "T2_SYMMETRIC_EXCLUSION": (
        "ambiguous days are dropped from BOTH arms. Reported with counts because R54/R55 already "
        "did exactly this -- the skip sits inside the shared arm runner -- so the treatment "
        "reproduces the baseline and the point is the accounting, not a new number: the exclusion "
        "is symmetric in application and asymmetric in rate."),
}


# --------------------------------------------------------------------------- simulator
def simulate_amb(nxt: Dict[str, Any], level_high: float, level_low: float,
                 defer: bool) -> Dict[str, Any]:
    """First-touch breakout with the ambiguous-minute rule as a switch.

    defer=False reproduces compression_break.simulate exactly (gate 2). defer=True continues
    scanning past a bar that straddles both levels instead of abandoning the day.

    Everything else is the declared rule and is untouched: the entry is the level on a normal
    touch and the bar's open on a gap, the stop is the opposite level (or that bar's open if it
    gaps past), and the exit is the day's close when the stop is never hit.
    """
    opens, highs, lows = nxt["o"], nxt["h"], nxt["l"]
    n = len(opens)
    if n == 0:
        return {"status": "NO_DATA"}
    side, entry, j = 0, 0.0, -1
    gap = False
    both_bars = 0
    stop_level_touched_before_entry = False
    if opens[0] > level_high:
        side, entry, j, gap = 1, opens[0], 0, True
    elif opens[0] < level_low:
        side, entry, j, gap = -1, opens[0], 0, True
    else:
        for k in range(n):
            up = highs[k] >= level_high
            dn = lows[k] <= level_low
            if up and dn:
                if not defer:
                    return {"status": "AMBIGUOUS"}
                both_bars += 1
                continue
            if up:
                side = 1
                entry = level_high if opens[k] <= level_high else opens[k]
                j = k
                break
            if dn:
                side = -1
                entry = level_low if opens[k] >= level_low else opens[k]
                j = k
                break
        if side == 0:
            # nothing touched at all, or (deferring) only double-straddling bars all day
            return {"status": "NO_TRIGGER_DEFERRED" if both_bars else "NO_TRIGGER",
                    "both_bars": both_bars}
    stop = level_low if side == 1 else level_high
    if j > 0:
        for k in range(j):
            if side == 1 and lows[k] <= stop:
                stop_level_touched_before_entry = True
                break
            if side == -1 and highs[k] >= stop:
                stop_level_touched_before_entry = True
                break
    exit_price: Optional[float] = None
    exit_kind = "close"
    for k in range(j, n):
        if side == 1 and lows[k] <= stop:
            exit_price = stop if opens[k] >= stop else opens[k]
            exit_kind = "stop"
            break
        if side == -1 and highs[k] >= stop:
            exit_price = stop if opens[k] <= stop else opens[k]
            exit_kind = "stop"
            break
    if exit_price is None:
        exit_price = nxt["close"]
        exit_kind = "close"
    if entry <= 0:
        return {"status": "NO_DATA"}
    gross = ((exit_price - entry) if side == 1 else (entry - exit_price)) / entry * BPS
    return {"status": "TRADED", "side": side, "entry": entry, "exit": exit_price,
            "exit_kind": exit_kind, "gap_entry": gap, "entry_bar": j,
            "deferred_bars": both_bars,
            "stop_level_touched_before_entry": stop_level_touched_before_entry,
            "gross_bps": gross, "net_bps": gross - COST_BPS}


def run_arm(days: Sequence[Dict[str, Any]], labels: Sequence[Dict[str, Any]], arm: str,
            defer: bool) -> Dict[str, Any]:
    """The declared rule on one arm, with the ambiguity rule as a switch."""
    trades: List[Dict[str, Any]] = []
    counts: Dict[str, int] = {"labelled_days": 0, "triggered": 0, "no_trigger": 0,
                              "ambiguous_skipped": 0, "deferred_unresolved": 0,
                              "no_next_day": 0, "gap_entries": 0, "stop_exits": 0,
                              "close_exits": 0, "long": 0, "short": 0,
                              "deferred_trades": 0, "entry_after_bar0": 0}
    for lab in labels:
        if lab["arm"] != arm:
            continue
        i = lab["i"]
        counts["labelled_days"] += 1
        if i + 1 >= len(days):
            counts["no_next_day"] += 1
            continue
        cur, nxt = days[i], days[i + 1]
        res = simulate_amb(nxt, cur["high"], cur["low"], defer)
        if res["status"] == "AMBIGUOUS":
            counts["ambiguous_skipped"] += 1
            continue
        if res["status"] == "NO_TRIGGER_DEFERRED":
            counts["deferred_unresolved"] += 1
            continue
        if res["status"] != "TRADED":
            counts["no_trigger"] += 1
            continue
        counts["triggered"] += 1
        counts["long" if res["side"] == 1 else "short"] += 1
        if res["gap_entry"]:
            counts["gap_entries"] += 1
        if res["deferred_bars"]:
            counts["deferred_trades"] += 1
        if res["entry_bar"] > 0:
            counts["entry_after_bar0"] += 1
        counts["stop_exits" if res["exit_kind"] == "stop" else "close_exits"] += 1
        trades.append({"day_index": i, "arm": arm,
                       "year": datetime.datetime.utcfromtimestamp(nxt["day"]).year,
                       "day": nxt["day"],
                       "gross_bps": res["gross_bps"], "net_bps": res["net_bps"],
                       "side": res["side"], "entry": res["entry"], "exit": res["exit"],
                       "exit_kind": res["exit_kind"], "gap_entry": res["gap_entry"],
                       "entry_bar": res["entry_bar"], "deferred_bars": res["deferred_bars"],
                       "stop_level_touched_before_entry":
                           res["stop_level_touched_before_entry"],
                       "day_range_bps": nxt["range_bps"],
                       "level_gap_bps": cur["range_bps"]})
    return {"trades": trades, "counts": counts}


# --------------------------------------------------------------------------- statistics
def gross_list(trades: Sequence[Dict[str, Any]]) -> List[float]:
    return [t["gross_bps"] for t in trades]


def net_list(trades: Sequence[Dict[str, Any]]) -> List[float]:
    return [t["net_bps"] for t in trades]


def pair(trades: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Gross and net of one arm. Net SE equals gross SE because the cost is a constant."""
    g = cb.stats(gross_list(trades))
    nn = cb.stats(net_list(trades))
    return {"trades": len(trades), "gross": g, "net": nn}


def weld(a: Sequence[float], b: Sequence[float]) -> Dict[str, Any]:
    """Welch difference of means with the t on the same quantities the arms report."""
    d = cb.diff_test(a, b)
    return {"mean_gross_diff_bps": d.get("mean_diff_bps"),
            "se_gross_diff_bps": d.get("se_diff_bps"),
            "t_gross": d.get("t_stat"),
            "welch_df": d.get("welch_df")}


def diff_block(c_trades: Sequence[Dict[str, Any]],
               u_trades: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    g = weld(gross_list(c_trades), gross_list(u_trades))
    nn = weld(net_list(c_trades), net_list(u_trades))
    c_net = cb.stats(net_list(c_trades))["mean_bps"]
    u_net = cb.stats(net_list(u_trades))["mean_bps"]
    out = {"gross": g, "t_gross": g["t_gross"],
           "mean_net_diff_bps": nn["mean_gross_diff_bps"],
           "se_net_diff_bps": nn["se_gross_diff_bps"],
           "t_net": nn["t_gross"],
           "note": ("the cost is a constant on both arms, so the difference of means and its "
                    "standard error are identical gross and net; only the levels move")}
    out["mean_net_diff_bps_from_levels"] = (None if None in (c_net, u_net) else c_net - u_net)
    return out


def by_year(trades: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    if not trades:
        return {"years": 0, "mean_of_yearly_means_bps": None, "t_years": None,
                "yearly_means_bps": []}
    buckets: Dict[int, List[float]] = {}
    for t in trades:
        buckets.setdefault(t["year"], []).append(t["gross_bps"])
    means = [statistics.mean(buckets[y]) for y in sorted(buckets)]
    s = cb.stats(means)
    return {"years": len(means), "mean_of_yearly_means_bps": s["mean_bps"],
            "t_years": s["t_stat"], "years_positive": sum(1 for m in means if m > 0),
            "yearly_means_bps": means}


def year_clustered_diff(c_trades: Sequence[Dict[str, Any]],
                        u_trades: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    bc, bu = by_year(c_trades), by_year(u_trades)
    d = cb.diff_test(bc["yearly_means_bps"], bu["yearly_means_bps"])
    return {"compressed_years": bc["years"], "control_years": bu["years"],
            "compressed_mean_of_yearly_means_bps": bc["mean_of_yearly_means_bps"],
            "control_mean_of_yearly_means_bps": bu["mean_of_yearly_means_bps"],
            "compressed_years_positive": bc.get("years_positive"),
            "control_years_positive": bu.get("years_positive"),
            "diff_bps": d.get("mean_diff_bps"), "t_years": d.get("t_stat"),
            "clears_1_96": bool(d.get("t_stat") is not None and abs(d["t_stat"]) >= 1.96),
            "why": ("adjacent breakout days sit in the same volatility regime, so a per-trade t "
                    "overstates the sample. One observation per calendar year is the same trades, "
                    "not a different rule")}


def treatment_block(name: str, per_arm: Dict[str, Dict[str, Any]],
                    counts: Dict[str, Dict[str, int]],
                    extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    c, u = per_arm["COMPRESSED"], per_arm["UNCOMPRESSED"]
    block: Dict[str, Any] = {
        "treatment": name,
        "definition": TREATMENT_DEFINITION.get(name, ""),
        "counts": counts,
        "arms": {"COMPRESSED": {"trades": c["trades"], "gross": c["gross"], "net": c["net"]},
                 "UNCOMPRESSED": {"trades": u["trades"], "gross": u["gross"], "net": u["net"]}},
        "difference": diff_block(c["trades_list"], u["trades_list"]),
        "clears_1_96": {
            "compressed_net": bool(c["net"]["t_stat"] is not None
                                   and abs(c["net"]["t_stat"]) >= 1.96),
            "difference": bool(abs(diff_block(c["trades_list"],
                                              u["trades_list"])["t_gross"] or 0.0) >= 1.96),
        },
    }
    block["compressed_net_bps"] = c["net"]["mean_bps"]
    if extra:
        block.update(extra)
    return block


def pct(part: Optional[float], whole: Optional[float]) -> Optional[float]:
    if part is None or whole is None or whole == 0:
        return None
    return part / whole


# --------------------------------------------------------------------------- main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--symbols", default="", help="comma list, for a smoke run only")
    ap.add_argument("--cache-file", default="", help="dev accelerator: pickle of the loaded days")
    ap.add_argument("--out", default=OUT)
    args = ap.parse_args(argv)
    wanted = [s.strip().upper() for s in args.symbols.split(",") if s.strip()] or list(cb.SYMBOLS)

    t_start = time.time()
    # SAFETY: the pickle is a local development cache of M1-derived daily bars, written by THIS
    # script (bottom of main) and read back on the next run from a path the operator passes in.
    # It never crosses a trust boundary and is disabled by default; the delivered record is
    # produced by a run with no --cache-file at all.
    cache: Dict[str, Any] = {}
    if args.cache_file and os.path.exists(args.cache_file):
        with open(args.cache_file, "rb") as fh:
            cache = pickle.load(fh)
        print("loaded day cache from", args.cache_file)

    per_instrument: Dict[str, Any] = {}
    pooled: Dict[str, Dict[str, List[Dict[str, Any]]]] = {
        "T0_baseline_skip": {a: [] for a in ARMS},
        "T1_defer": {a: [] for a in ARMS},
        "T2_symmetric_exclusion": {a: [] for a in ARMS},
    }
    counts: Dict[str, Dict[str, Dict[str, int]]] = {
        "T0_baseline_skip": {a: {} for a in ARMS},
        "T1_defer": {a: {} for a in ARMS},
        "T2_symmetric_exclusion": {a: {} for a in ARMS},
    }
    both_bars: Dict[str, Dict[str, int]] = {a: {} for a in ARMS}
    cross_mismatches: List[Dict[str, Any]] = []
    measured: List[str] = []

    for sym in wanted:
        t0 = time.time()
        if sym in cache:
            days, prov = cache[sym]
        else:
            days, prov = cb.load_days(sym)
            cache[sym] = (days, prov)
        if prov.get("status") != "MEASURED" or len(days) <= cb.LOOKBACK + 1:
            per_instrument[sym] = {"status": prov.get("status", "NOT MEASURED"),
                                   "provenance": prov,
                                   "why": "needs > %d daily bars; got %d"
                                          % (cb.LOOKBACK + 1, len(days))}
            print("%-7s NOT MEASURED (%s)" % (sym, per_instrument[sym]["status"]))
            continue
        measured.append(sym)
        labels = cb.label_days(days)

        # gate 1 inputs: the declared rule, imported
        base = {a: cb.run_arm(days, labels, a) for a in ARMS}
        # gate 2 inputs: the local simulator with deferring off must be the same rule
        mine = {a: run_arm(days, labels, a, False) for a in ARMS}
        # treatment 1
        dfr = {a: run_arm(days, labels, a, True) for a in ARMS}

        mism = {"symbol": sym, "per_arm": {}}
        for a in ARMS:
            tb = base[a]["trades"]
            tm = mine[a]["trades"]
            bad = 0
            if len(tb) != len(tm):
                bad = abs(len(tb) - len(tm))
                cross_mismatches.append({"symbol": sym, "arm": a, "reason": "trade count",
                                         "imported": len(tb), "local": len(tm)})
            for x, y in zip(tb, tm):
                if x["day_index"] != y["day_index"] or x["gross_bps"] != y["gross_bps"]:
                    bad += 1
            mism["per_arm"][a] = bad
            if bad:
                cross_mismatches.append({"symbol": sym, "arm": a, "mismatched": bad})
        both_bars["COMPRESSED"][sym] = (base["COMPRESSED"]["counts"].get(
            "ambiguous_skipped", 0))
        both_bars["UNCOMPRESSED"][sym] = (base["UNCOMPRESSED"]["counts"].get(
            "ambiguous_skipped", 0))

        for a in ARMS:
            pooled["T0_baseline_skip"][a].extend(base[a]["trades"])
            pooled["T2_symmetric_exclusion"][a].extend(base[a]["trades"])
            pooled["T1_defer"][a].extend(dfr[a]["trades"])
            counts["T0_baseline_skip"][a][sym] = base[a]["counts"]
            counts["T1_defer"][a][sym] = dfr[a]["counts"]
            counts["T2_symmetric_exclusion"][a][sym] = base[a]["counts"]

        deferred_c = [t for t in dfr["COMPRESSED"]["trades"] if t["deferred_bars"]]
        resolved_c = [t for t in dfr["COMPRESSED"]["trades"] if not t["deferred_bars"]]
        deferred_u = [t for t in dfr["UNCOMPRESSED"]["trades"] if t["deferred_bars"]]
        resolved_u = [t for t in dfr["UNCOMPRESSED"]["trades"] if not t["deferred_bars"]]
        rec: Dict[str, Any] = {
            "status": "MEASURED", "provenance": prov,
            "elapsed_seconds": round(time.time() - t0, 1),
            "simulator_cross_check_mismatches": mism,
            "baseline": {a: {"counts": base[a]["counts"],
                             "gross": cb.stats(gross_list(base[a]["trades"])),
                             "net": cb.stats(net_list(base[a]["trades"]))} for a in ARMS},
            "T1_defer": {a: {"counts": dfr[a]["counts"],
                             "gross": cb.stats(gross_list(dfr[a]["trades"])),
                             "net": cb.stats(net_list(dfr[a]["trades"]))} for a in ARMS},
            "T1_previously_skipped_days_now_measured": {
                "compressed": {"n": len(deferred_c),
                               "gross": cb.stats(gross_list(deferred_c)),
                               "net": cb.stats(net_list(deferred_c)),
                               "mean_entry_bar": statistics.mean([t["entry_bar"] for t in deferred_c])
                               if deferred_c else None,
                               "share_entered_after_bar_0": pct(
                                   sum(1 for t in deferred_c if t["entry_bar"] > 0), len(deferred_c)),
                               "share_stopped": pct(
                                   sum(1 for t in deferred_c if t["exit_kind"] == "stop"),
                                   len(deferred_c)),
                               "mean_level_gap_bps": statistics.mean(
                                   [t["level_gap_bps"] for t in deferred_c]) if deferred_c else None},
                "control": {"n": len(deferred_u),
                            "gross": cb.stats(gross_list(deferred_u)),
                            "net": cb.stats(net_list(deferred_u)),
                            "mean_entry_bar": statistics.mean([t["entry_bar"] for t in deferred_u])
                            if deferred_u else None,
                            "share_entered_after_bar_0": pct(
                                sum(1 for t in deferred_u if t["entry_bar"] > 0), len(deferred_u)),
                            "share_stopped": pct(
                                sum(1 for t in deferred_u if t["exit_kind"] == "stop"),
                                len(deferred_u)),
                            "mean_level_gap_bps": statistics.mean(
                                [t["level_gap_bps"] for t in deferred_u]) if deferred_u else None},
            },
            "T1_previously_traded_days": {
                "compressed": {"n": len(resolved_c),
                               "gross": cb.stats(gross_list(resolved_c)),
                               "net": cb.stats(net_list(resolved_c))},
                "control": {"n": len(resolved_u),
                            "gross": cb.stats(gross_list(resolved_u)),
                            "net": cb.stats(net_list(resolved_u))},
            },
            "difference_T1_gross": diff_block(dfr["COMPRESSED"]["trades"],
                                              dfr["UNCOMPRESSED"]["trades"])["gross"],
        }
        per_instrument[sym] = rec
        print("%-7s COMP n=%5d net %+7.3f t %s | UNCOMP n=%5d net %+7.3f t %s | "
              "defer: COMP net %+7.3f | skipped-now-measured %d days @ net %s | %.1fs"
              % (sym, len(base["COMPRESSED"]["trades"]),
                 cb.stats(net_list(base["COMPRESSED"]["trades"]))["mean_bps"] or 0.0,
                 _t(cb.stats(net_list(base["COMPRESSED"]["trades"]))["t_stat"]),
                 len(base["UNCOMPRESSED"]["trades"]),
                 cb.stats(net_list(base["UNCOMPRESSED"]["trades"]))["mean_bps"] or 0.0,
                 _t(cb.stats(net_list(base["UNCOMPRESSED"]["trades"]))["t_stat"]),
                 cb.stats(net_list(dfr["COMPRESSED"]["trades"]))["mean_bps"] or 0.0,
                 len(deferred_c),
                 _f(cb.stats(net_list(deferred_c))["mean_bps"]),
                 rec["elapsed_seconds"]))

    # ---------------------------------------------------------------- gate
    base_c = pooled["T0_baseline_skip"]["COMPRESSED"]
    base_u = pooled["T0_baseline_skip"]["UNCOMPRESSED"]
    bc_net = cb.stats(net_list(base_c))
    bu_net = cb.stats(net_list(base_u))
    bc_g = cb.stats(gross_list(base_c))
    d0 = diff_block(base_c, base_u)
    measured_vals = {
        "compressed_trades": float(len(base_c)),
        "compressed_gross_bps": bc_g["mean_bps"],
        "compressed_net_bps": bc_net["mean_bps"],
        "compressed_t": bc_g["t_stat"],
        "control_trades": float(len(base_u)),
        "control_gross_bps": cb.stats(gross_list(base_u))["mean_bps"],
        "control_net_bps": bu_net["mean_bps"],
        "difference_bps": d0["gross"]["mean_gross_diff_bps"],
        "difference_t": d0["t_gross"],
        "compressed_skipped": float(sum(counts["T0_baseline_skip"]["COMPRESSED"][s]
                                        ["ambiguous_skipped"] for s in measured)),
        "control_skipped": float(sum(counts["T0_baseline_skip"]["UNCOMPRESSED"][s]
                                     ["ambiguous_skipped"] for s in measured)),
        "compressed_labelled": float(sum(counts["T0_baseline_skip"]["COMPRESSED"][s]
                                         ["labelled_days"] for s in measured)),
        "control_labelled": float(sum(counts["T0_baseline_skip"]["UNCOMPRESSED"][s]
                                      ["labelled_days"] for s in measured)),
    }
    checks: List[Dict[str, Any]] = []
    for field, target in TARGET.items():
        got = measured_vals.get(field)
        delta = None if got is None else abs(got - target)
        checks.append({"field": field, "recorded": target, "recomputed": got,
                       "delta": delta, "passed": bool(delta is not None and delta <= GATE_TOL)})
    gate_passed = all(x["passed"] for x in checks) and not cross_mismatches
    print("")
    print("BASELINE GATE: %s (%d/%d checks exact, %d simulator mismatches)"
          % ("PASSED" if gate_passed else "FAILED",
             sum(1 for x in checks if x["passed"]), len(checks), len(cross_mismatches)))
    if not gate_passed:
        rec_fail: Dict[str, Any] = {
            "unit": "R58", "wave": "WAVE_PARAMS",
            "status": "BASELINE GATE FAILED -- nothing else is reported",
            "trials_in_this_test": 0, "effect_on_family_trial_count": 0,
            "baseline_gate": {"passed": False, "checks": checks,
                              "simulator_cross_check_mismatches": cross_mismatches},
            "measured": measured_vals,
        }
        if args.write:
            os.makedirs(OUT_DIR, exist_ok=True)
            with open(args.out, "w") as fh:
                json.dump(rec_fail, fh, indent=2, sort_keys=True)
            print("wrote", args.out)
        return 1

    # ---------------------------------------------------------------- treatments
    blocks: Dict[str, Dict[str, Any]] = {}
    for name in ("T0_baseline_skip", "T1_defer", "T2_symmetric_exclusion"):
        per_arm: Dict[str, Dict[str, Any]] = {}
        cnt: Dict[str, Dict[str, int]] = {}
        for a in ARMS:
            tr = pooled[name][a]
            per_arm[a] = {"trades": tr, "trades_list": tr,
                          "gross": cb.stats(gross_list(tr)),
                          "net": cb.stats(net_list(tr))}
            agg: Dict[str, int] = {}
            for sym in measured:
                for k, v in counts[name][a][sym].items():
                    agg[k] = agg.get(k, 0) + v
            agg["trades"] = len(tr)
            cnt[a] = agg
        blocks[name] = treatment_block(name, per_arm, cnt,
                                       {"year_clustered_difference":
                                        year_clustered_diff(pooled[name]["COMPRESSED"],
                                                            pooled[name]["UNCOMPRESSED"])})
        blocks[name]["retention_of_baseline_net"] = pct(
            per_arm["COMPRESSED"]["net"]["mean_bps"], bc_net["mean_bps"])
        blocks[name]["retention_of_baseline_difference"] = pct(
            blocks[name]["difference"]["mean_net_diff_bps"],
            d0["mean_net_diff_bps"])

    # ---------------------------------------------------------------- the deferred days themselves
    def subset(name: str, arm: str, keep_deferred: bool) -> List[Dict[str, Any]]:
        return [t for t in pooled[name][arm] if bool(t["deferred_bars"]) == keep_deferred]

    t1_def_c = subset("T1_defer", "COMPRESSED", True)
    t1_def_u = subset("T1_defer", "UNCOMPRESSED", True)
    t1_res_c = subset("T1_defer", "COMPRESSED", False)
    t1_res_u = subset("T1_defer", "UNCOMPRESSED", False)

    def describe(ts: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
        s = cb.stats(net_list(ts))
        return {"n": len(ts), "net": s,
                "gross": cb.stats(gross_list(ts)),
                "mean_level_gap_bps": statistics.mean([t["level_gap_bps"] for t in ts]) if ts else None,
                "mean_entry_bar": statistics.mean([t["entry_bar"] for t in ts]) if ts else None,
                "share_stopped": pct(sum(1 for t in ts if t["exit_kind"] == "stop"), len(ts)),
                "share_gap_entry": pct(sum(1 for t in ts if t["gap_entry"]), len(ts))}

    deferred_block = {
        "question": ("the 1,598 days R54 never measured -- what do they actually pay when the "
                     "decision is deferred instead of dropped?"),
        "compressed": describe(t1_def_c),
        "control": describe(t1_def_u),
        "compressed_days_that_were_already_traded": describe(t1_res_c),
        "control_days_that_were_already_traded": describe(t1_res_u),
        "difference_on_deferred_days_only": diff_block(t1_def_c, t1_def_u),
        "difference_on_always_traded_days_only": diff_block(t1_res_c, t1_res_u),
        "reading": ("if the deferred days pay less than the days they replaced, the skip was "
                    "hiding losers and R56's floor was the right instinct; if they pay as much, "
                    "the skip was hiding the rule's own edge. Either way it is now measured, not "
                    "assumed"),
    }

    # ---------------------------------------------------------------- mechanism of the skip
    def skip_rate(n_skipped: int, n_labelled: int) -> Optional[float]:
        return (n_skipped / float(n_labelled)) if n_labelled else None

    c_sk = int(measured_vals["compressed_skipped"])
    c_lab = int(measured_vals["compressed_labelled"])
    u_sk = int(measured_vals["control_skipped"])
    u_lab = int(measured_vals["control_labelled"])
    c_gap = statistics.mean([t["level_gap_bps"] for t in base_c])
    u_gap = statistics.mean([t["level_gap_bps"] for t in base_u])
    short_u = [t for t in base_u if t["level_gap_bps"] <= c_gap]
    long_u = [t for t in base_u if t["level_gap_bps"] > c_gap]
    mech = {
        "skip_rate": {"compressed": skip_rate(c_sk, c_lab), "control": skip_rate(u_sk, u_lab),
                      "multiple": (skip_rate(c_sk, c_lab) / skip_rate(u_sk, u_lab))
                      if skip_rate(u_sk, u_lab) else None,
                      "compressed_skipped": c_sk, "compressed_labelled": c_lab,
                      "control_skipped": u_sk, "control_labelled": u_lab,
                      "days_unresolved_by_the_skip": c_sk + u_sk},
        "level_distance": {
            "compressed_mean_bps": c_gap, "control_mean_bps": u_gap,
            "why": ("the two levels ARE the trigger and the stop, so a narrower distance makes a "
                    "same-minute double touch mechanically more likely. The skip is therefore a "
                    "function of level distance, which is the variable the edge is made of"),
        },
        "control_split_at_the_compressed_mean_level_distance": {
            "threshold_bps": c_gap,
            "at_or_below": {"trades": len(short_u),
                            "net": cb.stats(net_list(short_u)),
                            "mean_level_gap_bps": statistics.mean(
                                [t["level_gap_bps"] for t in short_u]) if short_u else None},
            "above": {"trades": len(long_u), "net": cb.stats(net_list(long_u)),
                      "mean_level_gap_bps": statistics.mean(
                          [t["level_gap_bps"] for t in long_u]) if long_u else None},
            "descriptive_only": ("one fixed cut at an observed mean, not a parameter; it shows "
                                 "whether the survival of the control arm after the skip leaves "
                                 "the arms differing in level distance"),
        },
    }

    # ---------------------------------------------------------------- verdict
    t1 = blocks["T1_defer"]
    t1_net = t1["arms"]["COMPRESSED"]["net"]["mean_bps"]
    t1_diff = t1["difference"]["mean_net_diff_bps"]
    t1_t = t1["difference"]["t_gross"]
    t1_ct = t1["arms"]["COMPRESSED"]["net"]["t_stat"]
    t1_years = t1["year_clustered_difference"]
    def_c_net = cb.stats(net_list(t1_def_c))["mean_bps"]

    survives = bool(t1_net is not None and t1_net > 0 and t1_ct is not None
                    and abs(t1_ct) >= 1.96 and t1_t is not None and abs(t1_t) >= 1.96
                    and t1_diff is not None and t1_diff > 0)

    if survives and t1_years["clears_1_96"]:
        verdict_kind = "SURVIVES BOTH TREATMENTS"
        verdict = (
            "SURVIVES. Resolving the ambiguity instead of dropping it leaves the rule intact: "
            "with every ambiguous day deferred and measured, the compressed arm pays %.3f bps net "
            "(t %.2f) against %.3f bps on the control, a difference of %.3f bps (t %.2f) that "
            "still clears 1.96, and the year-clustered difference of %.3f bps (t %.2f over %d "
            "years) agrees. %.1f%% of the 9.216 bps headline survives. The 1,598 previously "
            "skipped days pay %.3f bps net when deferred -- not the %.3f bps loss R56's floor "
            "assumed -- so the skip was hiding days roughly as good as the days it kept."
            % (t1_net, t1_ct or 0.0, t1["arms"]["UNCOMPRESSED"]["net"]["mean_bps"], t1_diff,
               t1_t or 0.0, t1_years["diff_bps"] or 0.0, t1_years["t_years"] or 0.0,
               t1_years["compressed_years"], 100.0 * (t1["retention_of_baseline_net"] or 0.0),
               def_c_net or 0.0, -60.58))
    elif survives:
        verdict_kind = "SURVIVES PER-TRADE, NOT YEAR-CLUSTERED"
        verdict = (
            "SURVIVES ONLY ON THE PER-TRADE TEST. Under defer the compressed arm pays %.3f bps net "
            "(t %.2f) and beats the control by %.3f bps (t %.2f, clears 1.96), but re-aggregating "
            "to one observation per year gives a difference of %.3f bps at t %.2f over %d years, "
            "which does not clear 1.96. %.1f%% of the headline survives the ambiguity treatment; "
            "the remainder of the fragility is regime clustering, not the skip."
            % (t1_net, t1_ct or 0.0, t1_diff, t1_t or 0.0, t1_years["diff_bps"] or 0.0,
               t1_years["t_years"] or 0.0, t1_years["compressed_years"],
               100.0 * (t1["retention_of_baseline_net"] or 0.0)))
    elif t1_net is not None and t1_net > 0:
        verdict_kind = "POSITIVE BUT NOT SIGNIFICANT"
        verdict = (
            "COLLAPSES TO A NON-SIGNIFICANT EDGE. Deferring the ambiguous days costs the "
            "compressed arm %.3f bps of its %.3f bps net headline (%.1f%% survives, now %.3f bps "
            "net at t %.2f) and the compressed-minus-control difference falls from %.3f to %.3f "
            "bps at t %.2f, below 1.96. The days that were skipped are the expensive ones: "
            "deferred they pay %.3f bps net against %.3f bps for the days already traded. Most of "
            "the headline was the exclusion, not the rule."
            % (bc_net["mean_bps"] - t1_net, bc_net["mean_bps"],
               100.0 * (t1["retention_of_baseline_net"] or 0.0), t1_net, t1_ct or 0.0,
               d0["mean_net_diff_bps"], t1_diff or 0.0, t1_t or 0.0, def_c_net or 0.0,
               cb.stats(net_list(t1_res_c))["mean_bps"] or 0.0))
    else:
        verdict_kind = "COLLAPSES"
        verdict = (
            "COLLAPSES. With the ambiguous days deferred and measured rather than dropped, the "
            "compressed arm pays %.3f bps net (t %.2f) -- not positive -- and the difference to "
            "the control is %.3f bps at t %.2f. The 9.216 bps headline was a property of an "
            "exclusion that removed 9.35%% of the treated days against 1.53%% of the control, not "
            "a property of the rule."
            % (t1_net or 0.0, t1_ct or 0.0, t1_diff or 0.0, t1_t or 0.0))

    t2 = blocks["T2_symmetric_exclusion"]
    t2_identical = (abs((t2["arms"]["COMPRESSED"]["net"]["mean_bps"] or 0.0)
                        - (bc_net["mean_bps"] or 0.0)) <= GATE_TOL)

    record: Dict[str, Any] = {
        "unit": "R58",
        "wave": "WAVE_PARAMS",
        "question": ("how much of the R54 compression edge survives when the 9.35%-vs-1.53% "
                     "ambiguous-day skip asymmetry is removed by a symmetric treatment?"),
        "why_this_test": (
            "R56 established that the skip fires 6.12x more often on the treated arm and bracketed "
            "the consequence between 2.454 and 14.471 bps gross. A bracket is not a measurement. "
            "This resolves the 1,598 unmeasured days with real bars by deferring the decision "
            "instead of assuming it, and reports the exclusion alternative for the record."),
        "trials_in_this_test": 0,
        "effect_on_family_trial_count": 0,
        "trials_definition": (
            "zero. This is a sensitivity analysis of an already-declared rule: no constant is "
            "searched, no cell is added to the family, and the two ambiguity treatments are both "
            "reported rather than one being selected after the fact."),
        "declared_rule": cb.DEFINITION,
        "cost_bps_round_trip": COST_BPS,
        "not_measured_rule": "None wherever a statistic cannot be computed; never 0",
        "baseline_gate": {
            "passed": gate_passed,
            "tolerance": GATE_TOL,
            "checks": checks,
            "simulator_cross_check_mismatches": cross_mismatches,
            "rule_reuse": ("the loader, the tercile labeller and the baseline simulator are "
                           "imported from compression_break, so the baseline is the same rule by "
                           "construction; the local simulator is separately checked against it "
                           "with deferring disabled and mismatches are listed, not tolerated"),
        },
        "treatments": blocks,
        "deferred_days_measured": deferred_block,
        "skip_mechanism": mech,
        "t2_reproduces_baseline": t2_identical,
        "instruments_measured": measured,
        "instruments_not_measured": [s for s in per_instrument
                                     if per_instrument[s].get("status") != "MEASURED"],
        "per_instrument": per_instrument,
        "verdict_kind": verdict_kind,
        "verdict": verdict,
        "verdict_numbers": {
            "baseline_compressed_net_bps": bc_net["mean_bps"],
            "baseline_compressed_t": bc_net["t_stat"],
            "baseline_difference_bps": d0["mean_net_diff_bps"],
            "baseline_difference_t": d0["t_gross"],
            "T1_compressed_trades": t1["arms"]["COMPRESSED"]["trades"],
            "T1_compressed_net_bps": t1_net,
            "T1_compressed_net_t": t1_ct,
            "T1_control_trades": t1["arms"]["UNCOMPRESSED"]["trades"],
            "T1_control_net_bps": t1["arms"]["UNCOMPRESSED"]["net"]["mean_bps"],
            "T1_difference_bps": t1_diff,
            "T1_difference_t": t1_t,
            "T1_difference_t_year_clustered": t1_years["t_years"],
            "T1_share_of_headline_surviving": t1["retention_of_baseline_net"],
            "T1_share_of_difference_surviving": t1["retention_of_baseline_difference"],
            "T2_compressed_net_bps": t2["arms"]["COMPRESSED"]["net"]["mean_bps"],
            "T2_difference_bps": t2["difference"]["mean_net_diff_bps"],
            "T2_difference_t": t2["difference"]["t_gross"],
            "T2_identical_to_baseline": t2_identical,
            "deferred_days_compressed_net_bps": def_c_net,
            "deferred_days_control_net_bps": cb.stats(net_list(t1_def_u))["mean_bps"],
        },
        "answer": {
            "headline_net_bps": bc_net["mean_bps"],
            "net_bps_after_defer": t1_net,
            "bps_lost_to_the_ambiguity": (None if None in (bc_net["mean_bps"], t1_net)
                                          else bc_net["mean_bps"] - t1_net),
            "difference_after_defer_bps": t1_diff,
            "difference_after_defer_t": t1_t,
            "difference_still_clears_1_96": t1["clears_1_96"]["difference"],
            "compressed_still_clears_1_96": t1["clears_1_96"]["compressed_net"],
        },
        "caveats": [
            ("deferring changes WHICH bar is the entry, so the deferred subset is not the same "
             "trade the skip threw away -- it is the trade the rule can actually take once the "
             "first minute is declared uninformative. The baseline days are untouched: deferring "
             "only fires on days the baseline never entered"),
            ("a deferred entry can be filled at a level the day already visited on the stop side, "
             "so the distance to the stop is wider than the level distance at that moment. Those "
             "trades are counted and their exit kinds are reported, not smoothed"),
            ("the ambiguity is a 1-minute-bar artefact, not a market property: with tick data "
             "the intra-bar order would be known and neither treatment would be needed. Deferring "
             "is the conservative reading of an unknowable bar, not a reconstruction of it"),
            ("fills remain exact-level: the entry is the level on the touching bar, the stop the "
             "level unless that bar gaps past it, and only %0.3f bps round trip is charged, so a "
             "fast move that touches and leaves is assumed to fill at the level" % COST_BPS),
            ("per-trade t-statistics overstate the sample because adjacent days share a "
             "volatility regime; every treatment is also reported year-clustered, one observation "
             "per calendar year"),
            ("the control split at the compressed mean level distance is descriptive: one fixed "
             "cut at an observed mean, used to show that the surviving control days are the wide "
             "ones, not to choose a threshold"),
        ],
        "elapsed_seconds": round(time.time() - t_start, 1),
    }

    def _n(v):
        return len(v) if isinstance(v, list) else int(v)

    print("")
    print("T1 DEFER   COMP n=%d net %.3f (se %.3f, t %.2f) | UNCOMP n=%d net %.3f (t %.2f) | "
          "diff %.3f (se %.3f, t %.2f)"
          % (_n(t1["arms"]["COMPRESSED"]["trades"]), t1_net,
             t1["arms"]["COMPRESSED"]["net"]["se_bps"] or 0.0, t1_ct or 0.0,
             _n(t1["arms"]["UNCOMPRESSED"]["trades"]),
             t1["arms"]["UNCOMPRESSED"]["net"]["mean_bps"] or 0.0,
             t1["arms"]["UNCOMPRESSED"]["net"]["t_stat"] or 0.0, t1_diff or 0.0,
             t1["difference"]["se_net_diff_bps"] or 0.0, t1_t or 0.0))
    print("T2 EXCL    COMP n=%d net %.3f | UNCOMP n=%d net %.3f | diff %.3f (t %.2f)"
          % (_n(t2["arms"]["COMPRESSED"]["trades"]),
             t2["arms"]["COMPRESSED"]["net"]["mean_bps"] or 0.0,
             _n(t2["arms"]["UNCOMPRESSED"]["trades"]),
             t2["arms"]["UNCOMPRESSED"]["net"]["mean_bps"] or 0.0,
             t2["difference"]["mean_net_diff_bps"] or 0.0,
             t2["difference"]["t_gross"] or 0.0))
    print("deferred days: compressed n=%d net %s | control n=%d net %s"
          % (len(t1_def_c), _f(def_c_net), len(t1_def_u),
             _f(cb.stats(net_list(t1_def_u))["mean_bps"])))
    print("VERDICT:", verdict)

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(args.out, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)
        print("wrote", args.out)
        if args.cache_file:
            with open(args.cache_file, "wb") as fh:
                pickle.dump(cache, fh, protocol=pickle.HIGHEST_PROTOCOL)
    return 0


def _f(v: Optional[float]) -> str:
    return "None" if v is None else "%.3f" % v


def _t(v: Optional[float]) -> str:
    return "None" if v is None else "%.2f" % v


if __name__ == "__main__":
    raise SystemExit(main())
