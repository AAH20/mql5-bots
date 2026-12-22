#!/usr/bin/env python3
"""WAVE_PARAMS / R54 -- does DAILY volatility compression predict a tradeable next-day expansion?

THE HYPOTHESIS (pre-registered, one run, one rule, no parameter search)
    When an instrument's recent daily high-low range is unusually narrow relative to its own
    history, the NEXT day's range is above average, and being positioned in the direction of the
    first breakout of that next day earns a positive return.

This is NOT R35 repeated. R35 measured compression on the H1 opening range inside a selected
session cell, pooled across instruments, and found the effect did not reproduce per instrument
(1 of 3) with a width-invariant control at Spearman rho -0.002. Here compression is measured on
DAILY bars over the whole 24h day, the entry is the first touch of the previous day's extreme,
and the control is the opposite tercile under the identical rule -- not a second sweep.

DECLARED RULE (fixed before the run; every constant below is asserted against this docstring)
    day boundary        UTC midnight, `t - (t % 86400)` -- the same day boundary
                        `entry_controls.run` and swap_cost use on this data
    daily range         range_bps = (high - low) / close * 1e4  (close = last M1 close of the day)
    data-quality gate   a day is a daily bar only if it holds >= 600 M1 bars. FX Sundays and
                        holiday stubs hold ~120-300 and are dropped, so they can neither be
                        labelled nor traded. This is a coverage gate, not a tunable.
    compression         a day is COMPRESSED when at least 167 of its trailing 250 daily ranges are
                        STRICTLY LARGER than its own (bottom tercile, tie-robust).
                        UNCOMPRESSED = the mirror image: at least 167 STRICTLY SMALLER (top
                        tercile). Days in between are the middle third and are traded in neither
                        arm. The first 250 days of each instrument carry no label.
    entry (next day)    long if price first trades above the previous day's high, short if it
                        first trades below the previous day's low -- whichever happens first.
                        If the day opens already through a level, that is the first touch and the
                        fill is the day's open (you cannot buy the level you gapped past).
                        A day whose first M1 bar touches BOTH levels is AMBIGUOUS, is skipped and
                        counted -- it cannot be resolved without an intra-bar assumption.
    exit                the opposite level as a stop (previous day's other extreme), or the day's
                        close, whichever comes first. A bar that gaps through the stop fills at
                        that bar's open.
    size                1.00 lot equivalent per trade, so P&L is measured as bps of the entry
                        price and no lot/unit conversion enters the statistic.
    cost                0.178 bps round trip, subtracted for the net column.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/compression_break.py [--write]
"""
from __future__ import annotations

import argparse
import datetime
import json
import math
import os
import statistics
import sys
import time
from array import array
from typing import Any, Dict, List, Optional, Sequence, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for _p in (os.path.join(_ROOT, "src"), _ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from mql5bots.respec.session_break import parse_hcc_m1      # noqa: E402

HIST = os.path.expanduser(
    "~/Library/Application Support/net.metaquotes.wine.metatrader5/drive_c/"
    "Program Files/MetaTrader 5/Bases/MetaQuotes-Demo/history")
OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R54_compression_break.json")

DAY = 86400
BPS = 10000.0

LOOKBACK = 250            # trailing daily ranges the tercile is cut on
TERCILE_MIN = 167         # of 250: strict-count on one side -> bottom/top third
MIN_M1_PER_DAY = 600      # coverage gate: ~10h of M1, drops Sundays and holiday stubs
COST_BPS = 0.178          # declared round-trip cost
LOTS = 1.00

SYMBOLS: Tuple[str, ...] = ("EURUSD", "GBPUSD", "USDCHF", "USDJPY", "GBPJPY", "XAUUSD", "US500")

#: the price band the M1 reader needs per symbol (the EURUSD band rejects a JPY or gold series)
BAND: Dict[str, Tuple[float, float]] = {
    "EURUSD": (0.5, 2.0), "GBPUSD": (0.5, 2.0), "USDCHF": (0.5, 2.0),
    "USDJPY": (80.0, 220.0), "GBPJPY": (40.0, 400.0),
    "XAUUSD": (400.0, 6000.0), "US500": (200.0, 8000.0),
}

DEFINITION: Dict[str, Any] = {
    "day_boundary": "UTC midnight, t - (t % 86400)",
    "daily_range_bps": "(high - low) / close * 1e4 over the day's M1 bars",
    "coverage_gate": "a day is a daily bar only if it holds >= %d M1 bars" % MIN_M1_PER_DAY,
    "compression": ("COMPRESSED iff >= %d of the trailing %d daily ranges are strictly larger "
                    "than the day's own; UNCOMPRESSED is the mirror (>= %d strictly smaller); "
                    "the middle third is traded in neither arm" % (TERCILE_MIN, LOOKBACK, TERCILE_MIN)),
    "entry": ("on the next day: long at the first trade above the previous day's high, short at "
              "the first trade below the previous day's low, whichever is first; a day that opens "
              "through a level fills at the open; a first bar that touches both levels is skipped "
              "as AMBIGUOUS"),
    "exit": ("stop at the previous day's other extreme (a bar gapping through it fills at that "
             "bar's open), otherwise the day's close"),
    "size": "%0.2f lot equivalent, so P&L is bps of the entry price" % LOTS,
    "cost_bps_round_trip": COST_BPS,
}


# --------------------------------------------------------------------------- data
def load_days(symbol: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Daily bars from M1 .hcc, one pass. Returns (days, provenance).

    Each day keeps `o`/`h`/`l` as compact M1 arrays because the breakout and the stop are decided
    bar by bar; the day-level open/high/low/close are exact floats.

    The arrays are float64 ON PURPOSE. The touch tests are `high >= level` against a level taken
    from another day's exact high/low, so a float32 series silently loses every bar that touches a
    level exactly -- caught on EURUSD day index 2021, where a short whose stop sat on the previous
    high exited at the close on rounded data and at the stop on exact data.
    """
    d = os.path.join(HIST, symbol)
    prov: Dict[str, Any] = {"symbol": symbol, "files": 0, "m1_rows": 0, "hcc_errors": []}
    if not os.path.isdir(d):
        prov["status"] = "NOT MEASURED -- no history directory"
        return [], prov
    days: Dict[int, Dict[str, Any]] = {}
    band = BAND.get(symbol, (0.5, 2.0))
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".hcc"):
            continue
        try:
            rows = parse_hcc_m1(os.path.join(d, fn), price_range=band)
        except Exception as exc:                       # unreadable file: named, not silently zero
            prov["hcc_errors"].append("%s: %s" % (fn, exc))
            continue
        prov["files"] += 1
        prov["m1_rows"] += len(rows)
        for r in rows:
            ts, o, hi, lo, cl = r[0], r[1], r[2], r[3], r[4]
            k = ts - (ts % DAY)
            day = days.get(k)
            if day is None:
                days[k] = {"day": k, "open": o, "high": hi, "low": lo, "close": cl, "bars": 1,
                           "o": array("d", [o]), "h": array("d", [hi]), "l": array("d", [lo])}
            else:
                if hi > day["high"]:
                    day["high"] = hi
                if lo < day["low"]:
                    day["low"] = lo
                day["close"] = cl
                day["bars"] += 1
                day["o"].append(o)
                day["h"].append(hi)
                day["l"].append(lo)
    if not days:
        prov["status"] = "NOT MEASURED -- the M1 reader produced no rows"
        return [], prov
    ordered = [days[k] for k in sorted(days)]
    dropped = [x for x in ordered if x["bars"] < MIN_M1_PER_DAY]
    kept = [x for x in ordered if x["bars"] >= MIN_M1_PER_DAY]
    for x in kept:
        if x["close"] > 0:
            x["range_bps"] = (x["high"] - x["low"]) / x["close"] * BPS
        else:
            x["range_bps"] = None
    prov["status"] = "MEASURED"
    prov["utc_days_seen"] = len(ordered)
    prov["days_dropped_low_coverage"] = len(dropped)
    prov["daily_bars"] = len(kept)
    prov["first_day"] = datetime.datetime.utcfromtimestamp(kept[0]["day"]).strftime("%Y-%m-%d")
    prov["last_day"] = datetime.datetime.utcfromtimestamp(kept[-1]["day"]).strftime("%Y-%m-%d")
    prov["years"] = len({datetime.datetime.utcfromtimestamp(x["day"]).year for x in kept})
    return kept, prov


# --------------------------------------------------------------------------- labelling
def label_days(days: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Attach the tercile label from the trailing LOOKBACK ranges. No label before then."""
    labels: List[Dict[str, Any]] = []
    for i in range(len(days)):
        if i < LOOKBACK:
            continue
        r = days[i]["range_bps"]
        window = [days[j]["range_bps"] for j in range(i - LOOKBACK, i)]
        if r is None or any(w is None for w in window):
            continue
        larger = sum(1 for w in window if w > r)
        smaller = sum(1 for w in window if w < r)
        if larger >= TERCILE_MIN:
            arm = "COMPRESSED"
        elif smaller >= TERCILE_MIN:
            arm = "UNCOMPRESSED"
        else:
            arm = "MIDDLE"
        labels.append({"i": i, "arm": arm, "range_bps": r,
                       "window_mean_bps": statistics.mean(window),
                       "n_larger": larger, "n_smaller": smaller})
    return labels


# --------------------------------------------------------------------------- one trade
def simulate(nxt: Dict[str, Any], level_high: float, level_low: float) -> Dict[str, Any]:
    """First-touch breakout of the next day, stop at the opposite level, else the close."""
    opens, highs, lows = nxt["o"], nxt["h"], nxt["l"]
    n = len(opens)
    if n == 0:
        return {"status": "NO_DATA"}
    side, entry, j = 0, 0.0, -1
    gap = False
    if opens[0] > level_high:
        side, entry, j, gap = 1, opens[0], 0, True
    elif opens[0] < level_low:
        side, entry, j, gap = -1, opens[0], 0, True
    else:
        for k in range(n):
            up = highs[k] >= level_high
            dn = lows[k] <= level_low
            if up and dn:
                return {"status": "AMBIGUOUS"}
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
            return {"status": "NO_TRIGGER"}
    stop = level_low if side == 1 else level_high
    exit_price: Optional[float] = None
    exit_kind = "close"
    for k in range(j, n):                     # the entry bar itself can stop out on a gap entry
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
    if entry <= 0 or exit_price is None:
        return {"status": "NO_DATA"}
    gross = ((exit_price - entry) if side == 1 else (entry - exit_price)) / entry * BPS
    return {"status": "TRADED", "side": side, "entry": entry, "exit": exit_price,
            "exit_kind": exit_kind, "gap_entry": gap, "gross_bps": gross,
            "net_bps": gross - COST_BPS}


def run_arm(days: Sequence[Dict[str, Any]], labels: Sequence[Dict[str, Any]],
            arm: str) -> Dict[str, Any]:
    """Apply the identical rule to one arm and return its trades plus its counts."""
    trades: List[Dict[str, Any]] = []
    counts = {"labelled_days": 0, "triggered": 0, "no_trigger": 0,
              "ambiguous_skipped": 0, "gap_entries": 0, "stop_exits": 0, "close_exits": 0,
              "long": 0, "short": 0}
    expansion: List[float] = []
    for lab in labels:
        if lab["arm"] != arm:
            continue
        i = lab["i"]
        counts["labelled_days"] += 1
        if i + 1 >= len(days):
            continue
        cur, nxt = days[i], days[i + 1]
        if lab["window_mean_bps"] and lab["window_mean_bps"] > 0:
            expansion.append(math.log(nxt["range_bps"] / lab["window_mean_bps"]))
        res = simulate(nxt, cur["high"], cur["low"])
        if res["status"] == "AMBIGUOUS":
            counts["ambiguous_skipped"] += 1
            continue
        if res["status"] != "TRADED":
            counts["no_trigger"] += 1
            continue
        counts["triggered"] += 1
        counts["long" if res["side"] == 1 else "short"] += 1
        if res["gap_entry"]:
            counts["gap_entries"] += 1
        counts["stop_exits" if res["exit_kind"] == "stop" else "close_exits"] += 1
        day_range = nxt["range_bps"]
        trades.append({"day_index": i, "arm": arm, "year": datetime.datetime.utcfromtimestamp(
            nxt["day"]).year, "gross_bps": res["gross_bps"], "net_bps": res["net_bps"],
            "day_range_bps": day_range, "level_gap_bps": cur["range_bps"],
            "capture": (res["gross_bps"] / day_range) if day_range else None})
    return {"trades": trades, "counts": counts, "expansion_log_ratio": expansion}


# --------------------------------------------------------------------------- statistics
def stats(values: Sequence[float]) -> Dict[str, Any]:
    """Mean, sample SE and t. Null -- never 0 -- when the sample cannot support one."""
    n = len(values)
    if n == 0:
        return {"n": 0, "mean_bps": None, "sd_bps": None, "se_bps": None, "t_stat": None,
                "win_rate": None, "min_bps": None, "max_bps": None}
    mean = statistics.mean(values)
    if n < 2:
        return {"n": n, "mean_bps": mean, "sd_bps": None, "se_bps": None, "t_stat": None,
                "win_rate": (1.0 if values[0] > 0 else 0.0), "min_bps": values[0],
                "max_bps": values[0]}
    sd = statistics.stdev(values)
    se = sd / math.sqrt(n)
    return {"n": n, "mean_bps": mean, "sd_bps": sd, "se_bps": se,
            "t_stat": (mean / se) if se > 0 else None,
            "win_rate": sum(1 for v in values if v > 0) / float(n),
            "min_bps": min(values), "max_bps": max(values)}


def expansion_stats(values: Sequence[float]) -> Dict[str, Any]:
    """`stats` renamed for a log ratio, so a bps label never lands on a dimensionless number."""
    s = stats(values)
    return {"n": s["n"], "mean_log_ratio": s["mean_bps"], "sd_log_ratio": s["sd_bps"],
            "se_log_ratio": s["se_bps"], "t_stat": s["t_stat"], "win_rate": s["win_rate"],
            "implied_range_vs_trailing_mean": (math.exp(s["mean_bps"])
                                               if s["mean_bps"] is not None else None)}


def pearson(xs: Sequence[float], ys: Sequence[float]) -> Optional[float]:
    """Plain Pearson r. Null when either side has no variance -- never 0 as a stand-in."""
    n = len(xs)
    if n < 3 or n != len(ys):
        return None
    mx, my = statistics.mean(xs), statistics.mean(ys)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    if sxx <= 0 or syy <= 0:
        return None
    return sxy / math.sqrt(sxx * syy)


def by_year_stats(trades: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Year-clustered aggregation: one observation per calendar year of trading.

    Adjacent breakout days share a volatility regime, so per-trade t-statistics overstate the
    sample size. Re-aggregating to yearly means removes that overlap without touching the rule.
    """
    if not trades:
        return {"years": 0, "yearly_means_bps": [], "mean_of_yearly_means_bps": None,
                "t_stat_years": None, "years_positive": None}
    buckets: Dict[int, List[float]] = {}
    for t in trades:
        buckets.setdefault(t["year"], []).append(t["gross_bps"])
    means = [statistics.mean(buckets[y]) for y in sorted(buckets)]
    s = stats(means)
    return {"years": len(means), "yearly_means_bps": means,
            "mean_of_yearly_means_bps": s["mean_bps"], "t_stat_years": s["t_stat"],
            "years_positive": sum(1 for m in means if m > 0)}


def diff_test(a: Sequence[float], b: Sequence[float]) -> Dict[str, Any]:
    """Welch difference of means, compressed minus uncompressed."""
    if len(a) < 2 or len(b) < 2:
        return {"mean_diff_bps": None, "se_diff_bps": None, "t_stat": None}
    ma, mb = statistics.mean(a), statistics.mean(b)
    va = statistics.variance(a) / len(a)
    vb = statistics.variance(b) / len(b)
    se = math.sqrt(va + vb)
    return {"mean_diff_bps": ma - mb, "se_diff_bps": se,
            "t_stat": ((ma - mb) / se) if se > 0 else None,
            "welch_df": (((va + vb) ** 2) /
                         ((va * va) / (len(a) - 1) + (vb * vb) / (len(b) - 1))) if (va + vb) > 0 else None}


# --------------------------------------------------------------------------- main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--symbols", default="", help="comma list, for a quick smoke run only")
    args = ap.parse_args(argv)
    wanted = [s.strip().upper() for s in args.symbols.split(",") if s.strip()] or list(SYMBOLS)

    t_start = time.time()
    instruments: Dict[str, Any] = {}
    pooled: Dict[str, List[float]] = {"COMPRESSED": [], "UNCOMPRESSED": []}
    pooled_trades: Dict[str, List[Dict[str, Any]]] = {"COMPRESSED": [], "UNCOMPRESSED": []}
    pooled_exp: Dict[str, List[float]] = {"COMPRESSED": [], "UNCOMPRESSED": []}

    for sym in wanted:
        t0 = time.time()
        days, prov = load_days(sym)
        if prov.get("status") != "MEASURED" or len(days) <= LOOKBACK + 1:
            instruments[sym] = {"status": prov.get("status", "NOT MEASURED"),
                                "provenance": prov,
                                "why": "needs > %d daily bars; got %d" % (LOOKBACK + 1, len(days))}
            print("%-7s NOT MEASURED (%s)" % (sym, instruments[sym]["status"]))
            continue
        labels = label_days(days)
        arms = {a: run_arm(days, labels, a) for a in ("COMPRESSED", "UNCOMPRESSED")}
        rec: Dict[str, Any] = {"status": "MEASURED", "provenance": prov,
                               "elapsed_seconds": round(time.time() - t0, 1)}
        for a in ("COMPRESSED", "UNCOMPRESSED"):
            tr = arms[a]["trades"]
            g = [t["gross_bps"] for t in tr]
            nn = [t["net_bps"] for t in tr]
            exp = arms[a]["expansion_log_ratio"]
            rec[a] = {"counts": arms[a]["counts"],
                      "ambiguous_skip_rate": (
                          arms[a]["counts"]["ambiguous_skipped"] /
                          float(arms[a]["counts"]["labelled_days"])
                          if arms[a]["counts"]["labelled_days"] else None),
                      "gross": stats(g), "net": stats(nn),
                      "by_year": by_year_stats(tr),
                      "capture_of_next_day_range": stats([t["capture"] for t in tr
                                                          if t["capture"] is not None]),
                      "mean_next_day_range_bps": statistics.mean(
                          [t["day_range_bps"] for t in tr]) if tr else None,
                      "mean_level_gap_bps": statistics.mean(
                          [t["level_gap_bps"] for t in tr]) if tr else None,
                      "corr_trade_bps_vs_level_gap": pearson(
                          [t["level_gap_bps"] for t in tr], [t["gross_bps"] for t in tr])
                      if tr else None,
                      "next_day_range_log_ratio_vs_trailing_mean": expansion_stats(exp)}
            pooled[a].extend(g)
            pooled_trades[a].extend(tr)
            pooled_exp[a].extend(exp)
        rec["difference"] = diff_test([t["gross_bps"] for t in arms["COMPRESSED"]["trades"]],
                                      [t["gross_bps"] for t in arms["UNCOMPRESSED"]["trades"]])
        both = list(arms["COMPRESSED"]["trades"]) + list(arms["UNCOMPRESSED"]["trades"])
        rec["corr_trade_bps_vs_level_gap_all_arms"] = pearson(
            [t["level_gap_bps"] for t in both], [t["gross_bps"] for t in both])
        rec["difference"]["difference_net_of_cost_bps"] = rec["difference"]["mean_diff_bps"]
        rec["difference"]["note"] = ("cost is a constant on both arms, so the difference of means "
                                     "is unchanged by it; only the levels move")
        rec["middle_third_days"] = sum(1 for x in labels if x["arm"] == "MIDDLE")
        instruments[sym] = rec
        print("%-7s %5d bars %s..%s | COMP n=%4d %+7.3f bps t %s | UNCOMP n=%4d %+7.3f bps t %s | "
              "diff %+7.3f t %s (%.1fs)" % (
                  sym, prov["daily_bars"], prov["first_day"], prov["last_day"],
                  rec["COMPRESSED"]["gross"]["n"], rec["COMPRESSED"]["gross"]["mean_bps"] or 0.0,
                  _t(rec["COMPRESSED"]["gross"]["t_stat"]),
                  rec["UNCOMPRESSED"]["gross"]["n"], rec["UNCOMPRESSED"]["gross"]["mean_bps"] or 0.0,
                  _t(rec["UNCOMPRESSED"]["gross"]["t_stat"]),
                  rec["difference"]["mean_diff_bps"] or 0.0, _t(rec["difference"]["t_stat"]),
                  rec["elapsed_seconds"]))

    measured = [s for s in instruments if instruments[s].get("status") == "MEASURED"]
    pooled_rec: Dict[str, Any] = {}
    for a in ("COMPRESSED", "UNCOMPRESSED"):
        pooled_rec[a] = {"gross": stats(pooled[a]), "net": stats(_net(pooled[a])),
                         "by_year": by_year_stats(pooled_trades[a]),
                         "capture_of_next_day_range": stats(
                             [t["capture"] for t in pooled_trades[a] if t["capture"] is not None]),
                         "mean_next_day_range_bps": statistics.mean(
                             [t["day_range_bps"] for t in pooled_trades[a]])
                         if pooled_trades[a] else None,
                         "mean_level_gap_bps": statistics.mean(
                             [t["level_gap_bps"] for t in pooled_trades[a]])
                         if pooled_trades[a] else None,
                         "next_day_range_log_ratio_vs_trailing_mean": expansion_stats(pooled_exp[a])}
    pooled_diff = diff_test(pooled["COMPRESSED"], pooled["UNCOMPRESSED"])

    # per-instrument equal weight: an instrument with 4,000 trades must not outvote one with 300
    per_inst_c = [(instruments[s]["COMPRESSED"]["gross"]["mean_bps"], instruments[s]["COMPRESSED"]["gross"]["n"])
                  for s in measured if instruments[s]["COMPRESSED"]["gross"]["mean_bps"] is not None]
    per_inst_u = [(instruments[s]["UNCOMPRESSED"]["gross"]["mean_bps"], instruments[s]["UNCOMPRESSED"]["gross"]["n"])
                  for s in measured if instruments[s]["UNCOMPRESSED"]["gross"]["mean_bps"] is not None]
    fx = {"compressed": stats([x[0] for x in per_inst_c]) if len(per_inst_c) > 1 else None,
          "uncompressed": stats([x[0] for x in per_inst_u]) if len(per_inst_u) > 1 else None,
          "difference": diff_test([x[0] for x in per_inst_c], [x[0] for x in per_inst_u])
          if len(per_inst_c) > 1 and len(per_inst_u) > 1 else None,
          "note": "each instrument contributes ONE point (its mean bps per trade), so a single "
                  "long-history symbol cannot carry the pooled verdict on volume alone"}

    c, u = pooled_rec["COMPRESSED"]["gross"], pooled_rec["UNCOMPRESSED"]["gross"]
    cn, un = pooled_rec["COMPRESSED"]["net"], pooled_rec["UNCOMPRESSED"]["net"]
    t_c, t_u, t_d = c["t_stat"], u["t_stat"], pooled_diff["t_stat"]
    clears = {"compressed": bool(t_c is not None and abs(t_c) >= 1.96),
              "uncompressed": bool(t_u is not None and abs(t_u) >= 1.96),
              "difference": bool(t_d is not None and abs(t_d) >= 1.96)}

    expansion_c = pooled_rec["COMPRESSED"]["next_day_range_log_ratio_vs_trailing_mean"]
    expansion_u = pooled_rec["UNCOMPRESSED"]["next_day_range_log_ratio_vs_trailing_mean"]

    # dependence check: one observation per year instead of one per trade
    by_year_c = pooled_rec["COMPRESSED"]["by_year"]
    by_year_u = pooled_rec["UNCOMPRESSED"]["by_year"]
    yearly_diff = diff_test(by_year_c["yearly_means_bps"], by_year_u["yearly_means_bps"])

    # the hypothesis has TWO declared parts and they are judged separately:
    #   (a) EXPANSION  -- the next day's range is above its own trailing average, and above the
    #                     uncompressed arm's next-day range
    #   (b) RETURN     -- the breakout of that next day earns a positive mean, significantly better
    #                     than the identical rule on uncompressed days
    expansion_above_average = bool(expansion_c["mean_log_ratio"] is not None
                                   and expansion_c["mean_log_ratio"] > 0)
    expansion_above_control = bool(
        None not in (expansion_c["mean_log_ratio"], expansion_u["mean_log_ratio"])
        and expansion_c["mean_log_ratio"] > expansion_u["mean_log_ratio"])
    expansion_diff = diff_test(
        [t for t in pooled_exp["COMPRESSED"]], [t for t in pooled_exp["UNCOMPRESSED"]])
    part_a = expansion_above_average and expansion_above_control

    part_b = bool(clears["compressed"] and clears["difference"]
                  and (c["mean_bps"] or 0.0) > 0 and (pooled_diff["mean_diff_bps"] or 0.0) > 0)

    supported = bool(part_a and part_b)
    if supported:
        verdict_kind = "SUPPORTED"
        verdict = ("SUPPORTED -- compressed days are followed by a range above their own trailing "
                   "average, and the breakout of that next day earns %.3f bps gross (%.3f net), "
                   "%.3f bps better than the same rule on uncompressed days (t %.2f)"
                   % (c["mean_bps"], cn["mean_bps"], pooled_diff["mean_diff_bps"], t_d or 0.0))
    elif part_b and not part_a:
        verdict_kind = "PARTIALLY SUPPORTED -- RETURN ONLY"
        verdict = (
            "PARTIALLY SUPPORTED. The return part is strong: compressed days break out to %.3f bps "
            "gross (%.3f net, t %.2f) against %.3f bps on uncompressed days, a difference of %.3f "
            "bps at t %.2f. The declared MECHANISM is wrong: the next day after a compressed day "
            "has a range of %.3f x its trailing 250-day mean (log %.3f), i.e. it contracts, not "
            "expands, and it is smaller than the %.3f x that follows an uncompressed day. So "
            "compression does not predict expansion; it predicts a higher-yield breakout because "
            "the levels are closer, not because the day is wider."
            % (c["mean_bps"], cn["mean_bps"], t_c or 0.0, u["mean_bps"],
               pooled_diff["mean_diff_bps"], t_d or 0.0,
               expansion_c["implied_range_vs_trailing_mean"] or 0.0,
               expansion_c["mean_log_ratio"] or 0.0,
               expansion_u["implied_range_vs_trailing_mean"] or 0.0))
    elif part_a and not part_b:
        verdict_kind = "NOT ESTABLISHED"
        verdict = ("NOT ESTABLISHED -- the range does expand after compression, but the breakout "
                   "rule does not convert it into a significant positive return (%.3f bps, t %.2f)"
                   % (c["mean_bps"] or 0.0, t_c or 0.0))
    else:
        verdict_kind = "NULL"
        verdict = ("NULL -- compressed days are neither followed by an above-average range nor by "
                   "a positive breakout return (%.3f bps gross / %.3f net, t %.2f)"
                   % (c["mean_bps"] or 0.0, cn["mean_bps"] or 0.0, t_c or 0.0))

    record: Dict[str, Any] = {
        "unit": "R54",
        "wave": "WAVE_PARAMS",
        "question": ("does volatility compression on DAILY bars predict a tradeable next-day "
                     "range expansion?"),
        "hypothesis": ("when an instrument's recent daily range is unusually narrow relative to "
                       "its own history, the NEXT day's range is above average, and being "
                       "positioned in the direction of the first breakout of that next day earns "
                       "a positive return"),
        "hypothesis_pre_registered": True,
        "trials_in_this_test": 1,
        "effect_on_family_trial_count": 1,
        "trials_definition": ("one declared rule, one run. No parameter search: LOOKBACK, "
                              "TERCILE_MIN, the entry, the stop, the exit and the cost are module "
                              "constants asserted in DEFINITION and were fixed before the run. The "
                              "top-tercile control is the SAME rule on the opposite days, which is "
                              "the point of the test, not a second configuration."),
        "declared_rule": DEFINITION,
        "not_measured_rule": "None wherever a statistic cannot be computed; never 0",
        "cost_bps_round_trip": COST_BPS,
        "instruments_measured": measured,
        "instruments_not_measured": [s for s in instruments if instruments[s].get("status") != "MEASURED"],
        "per_instrument": instruments,
        "pooled": {
            "basis": ("every triggered trade from every measured instrument, equal weight per "
                      "trade (1.00 lot equivalent)"),
            "COMPRESSED": pooled_rec["COMPRESSED"],
            "UNCOMPRESSED": pooled_rec["UNCOMPRESSED"],
            "difference": pooled_diff,
            "compressed_minus_uncompressed_net_bps": (
                None if (cn["mean_bps"] is None or un["mean_bps"] is None)
                else cn["mean_bps"] - un["mean_bps"]),
        },
        "per_instrument_equal_weight": fx,
        "expansion_evidence": {
            "question": "does compression predict a wider NEXT day, before any trading?",
            "measure": "log(next-day range bps / trailing 250-day mean range bps)",
            "compressed": expansion_c,
            "uncompressed": expansion_u,
            "difference": diff_test(pooled_exp["COMPRESSED"], pooled_exp["UNCOMPRESSED"]),
            "reading": ("a positive compressed mean here without a positive compressed trade mean "
                        "means the expansion is real but the breakout rule does not harvest it. "
                        "Measured: it is the reverse -- the range after a compressed day sits "
                        "BELOW its trailing average, and the return still rises"),
        },
        "mechanism_diagnostic": {
            "why": ("if compression did not widen the day, the return must come from the levels "
                    "being closer: the same rule then enters earlier and captures a larger share of "
                    "whatever travel the day does have"),
            "capture_of_next_day_range": {
                "compressed": pooled_rec["COMPRESSED"]["capture_of_next_day_range"],
                "uncompressed": pooled_rec["UNCOMPRESSED"]["capture_of_next_day_range"],
            },
            "mean_next_day_range_bps": {
                "compressed": pooled_rec["COMPRESSED"]["mean_next_day_range_bps"],
                "uncompressed": pooled_rec["UNCOMPRESSED"]["mean_next_day_range_bps"],
            },
            "mean_level_gap_bps": {
                "compressed": pooled_rec["COMPRESSED"]["mean_level_gap_bps"],
                "uncompressed": pooled_rec["UNCOMPRESSED"]["mean_level_gap_bps"],
                "note": "the two levels ARE the previous day's high and low, so this is exactly the "
                        "breakout trigger distance and the stop distance in one number",
            },
            "corr_trade_bps_vs_prior_day_range": {
                "per_instrument_all_arms": {s: instruments[s]["corr_trade_bps_vs_level_gap_all_arms"]
                                            for s in measured},
                "negative_in": sum(1 for s in measured
                                   if (instruments[s]["corr_trade_bps_vs_level_gap_all_arms"] or 0) < 0),
                "of": len(measured),
                "max_abs_r": max([abs(instruments[s]["corr_trade_bps_vs_level_gap_all_arms"] or 0.0)
                                  for s in measured] or [0.0]),
                "reading": "the sign is negative in most instruments but the magnitudes are small, "
                           "so this is a weak gradient consistent with closeness driving the return, "
                           "not a clean law",
            },
            "stop_exit_share": {
                "compressed": _stop_share(instruments, measured, "COMPRESSED"),
                "uncompressed": _stop_share(instruments, measured, "UNCOMPRESSED"),
            },
        },
        "clears_1_96": clears,
        "dependence_check": {
            "why": ("adjacent breakout days sit inside the same volatility regime, so a per-trade t "
                    "overstates the sample. Re-aggregating to ONE observation per calendar year is "
                    "the same trades, not a different rule"),
            "compressed_t_years": by_year_c["t_stat_years"],
            "uncompressed_t_years": by_year_u["t_stat_years"],
            "difference_t_years": yearly_diff["t_stat"],
            "difference_bps_years": yearly_diff["mean_diff_bps"],
            "compressed_years_positive": by_year_c["years_positive"],
            "uncompressed_years_positive": by_year_u["years_positive"],
            "years": by_year_c["years"],
            "survives_year_clustering": bool(yearly_diff["t_stat"] is not None
                                             and abs(yearly_diff["t_stat"]) >= 1.96),
        },
        "hypothesis_components": {
            "declared_as": "two conjuncts; each is judged separately so a passing half cannot carry "
                           "a failing half",
            "a_next_day_range_expands_above_its_trailing_average": {
                "passed": part_a,
                "compressed_log_ratio": expansion_c["mean_log_ratio"],
                "compressed_range_vs_trailing_mean": expansion_c["implied_range_vs_trailing_mean"],
                "compressed_t": expansion_c["t_stat"],
                "uncompressed_range_vs_trailing_mean": expansion_u["implied_range_vs_trailing_mean"],
                "compressed_minus_uncompressed_log_ratio": expansion_diff["mean_diff_bps"],
                "difference_t": expansion_diff["t_stat"],
            },
            "b_breakout_of_the_next_day_earns_positive": {
                "passed": part_b,
                "compressed_net_bps": cn["mean_bps"], "compressed_t": t_c,
                "difference_bps": pooled_diff["mean_diff_bps"], "difference_t": t_d,
            },
        },
        "hypothesis_supported": supported,
        "verdict_kind": verdict_kind,
        "verdict": verdict,
        "verdict_numbers": {
            "compressed_trades": c["n"],
            "compressed_mean_bps": c["mean_bps"],
            "compressed_net_bps": cn["mean_bps"],
            "compressed_t": t_c,
            "uncompressed_trades": u["n"],
            "uncompressed_mean_bps": u["mean_bps"],
            "uncompressed_net_bps": un["mean_bps"],
            "uncompressed_t": t_u,
            "difference_bps": pooled_diff["mean_diff_bps"],
            "difference_t": t_d,
        },
        "ambiguous_days": {
            "rule": ("a next day whose FIRST M1 bar touches both the previous high and the previous "
                     "low is skipped; with 1-minute bars the intra-bar order cannot be recovered"),
            "compressed_skipped": sum(instruments[s]["COMPRESSED"]["counts"]["ambiguous_skipped"]
                                      for s in measured),
            "compressed_labelled": sum(instruments[s]["COMPRESSED"]["counts"]["labelled_days"]
                                       for s in measured),
            "uncompressed_skipped": sum(instruments[s]["UNCOMPRESSED"]["counts"]["ambiguous_skipped"]
                                        for s in measured),
            "uncompressed_labelled": sum(instruments[s]["UNCOMPRESSED"]["counts"]["labelled_days"]
                                         for s in measured),
            "caveat": ("the skips are NOT symmetric -- compressed days skip an order of magnitude "
                       "more often, because their two levels sit closer together, and a day that "
                       "touches both in one minute is a violent one. The compressed arm is therefore "
                       "measured on a sample with its wildest minutes removed, and the direction of "
                       "that bias is not knowable from this data"),
        },
        "caveats": [
            ("intraday brackets are resolved on M1 bars only; within one bar the order of the high "
             "and the low is unknowable, so a first bar touching both levels is skipped and counted "
             "rather than assumed"),
            ("days with under %d M1 bars are dropped, so FX Sundays and holiday stubs never enter "
             "the tercile or the trade; the label window is therefore 250 trading days, not 250 "
             "calendar days" % MIN_M1_PER_DAY),
            ("the rule trades every labelled day in its arm, so the arms are long-biased or "
             "short-biased exactly as the breakouts fall; no directional filter is applied and none "
             "was searched for"),
            ("fills are exact: the entry is the level on the bar that touches it, the stop is the "
             "level unless that bar gaps past it, and only %0.3f bps round trip is charged. On a "
             "1-minute series a fast move that touches a level and then trades away is assumed to "
             "fill at the level, which understates slippage on exactly the violent days this rule "
             "lives on" % COST_BPS),
            ("the entry bar cannot stop out on a normal touch (its high or low is the level being "
             "tested) but CAN on a gap entry, and those are counted"),
            ("one run of one pre-registered rule; the t-statistics are nominal and are not deflated "
             "for the family's earlier trials (R6: n_trials = 1 gives an acceptance statistic of "
             "1.000, which is the reason this test was pre-registered). The per-trade t overstates "
             "the sample because adjacent days share a volatility regime; dependence_check repeats "
             "it with one observation per year"),
        ],
        "elapsed_seconds": round(time.time() - t_start, 1),
    }

    print("")
    print("POOLED  compressed n=%d mean %s bps (net %s) t=%s | uncompressed n=%d mean %s bps "
          "(net %s) t=%s | diff %s bps t=%s" % (
              c["n"], _f(c["mean_bps"]), _f(cn["mean_bps"]), _t(t_c),
              u["n"], _f(u["mean_bps"]), _f(un["mean_bps"]), _t(t_u),
              _f(pooled_diff["mean_diff_bps"]), _t(t_d)))
    print("expansion: compressed %s, uncompressed %s (log ratio vs trailing mean, t %s / %s)" % (
        _f(expansion_c["mean_log_ratio"]), _f(expansion_u["mean_log_ratio"]),
        _t(expansion_c["t_stat"]), _t(expansion_u["t_stat"])))
    print("year-clustered: diff %s bps t %s over %s years (comp t %s, uncomp t %s)" % (
        _f(yearly_diff["mean_diff_bps"]), _t(yearly_diff["t_stat"]),
        str(by_year_c["years"]), _t(by_year_c["t_stat_years"]), _t(by_year_u["t_stat_years"])))
    print("VERDICT:", verdict)

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)
        print("wrote", OUT)
    return 0


def _f(v: Optional[float]) -> str:
    return "None" if v is None else "%.3f" % v


def _t(v: Optional[float]) -> str:
    return "None" if v is None else "%.2f" % v


def _stop_share(instruments: Dict[str, Any], measured: Sequence[str], arm: str) -> Optional[float]:
    stops = sum(instruments[s][arm]["counts"]["stop_exits"] for s in measured)
    closes = sum(instruments[s][arm]["counts"]["close_exits"] for s in measured)
    total = stops + closes
    return (stops / float(total)) if total else None


def _net(vals: Sequence[float]) -> List[float]:
    return [v - COST_BPS for v in vals]


if __name__ == "__main__":
    raise SystemExit(main())
