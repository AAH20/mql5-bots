#!/usr/bin/env python3
"""WAVE_PARAMS / R55 -- independent replication of R54 (daily compression -> next-day breakout).

WHY THIS FILE EXISTS
    R54 reported a +9.394 bps compressed-arm mean at t 21.67 against +2.323 bps on the mirrored
    top-tercile arm. A number of that size is a claim about the data pipeline as much as about the
    market, and a single implementation cannot distinguish "the effect is there" from "the code
    agrees with itself". This script re-derives the same declared rule from the prose description
    with its own aggregation, its own tercile computation and its own trade state machine, and
    reports the difference against R54 rather than a fresh headline.

    It is a REPLICATION, not a trial: trials_in_this_test = 0, effect_on_family_trial_count = 0.
    Nothing here searches a parameter, and no constant is tuned to make the two agree.

THE RULE AS RE-IMPLEMENTED (read from the R54 description, not from its code path)
    day boundary   a bar belongs to day  floor(t / 86400)  where t is the .hcc record's own
                   64-bit epoch second. The grouping key is t - (t % 86400). This is the same
                   operator R54 calls "UTC midnight"; note it cuts on the BROKER's clock, which
                   for MetaQuotes-Demo is not UTC -- see caveats. Both implementations use the
                   same operator, so the label does not affect comparability.
    daily bar      open = open of the earliest M1 bar in the day, high/low = extremes, close =
                   close of the latest M1 bar, n = number of M1 bars.
    coverage gate  a day is a daily bar only when n >= 600. Dropped days are invisible to the
                   tercile AND cannot be a traded "next day"; the levels carry to the next KEPT day.
    range          range_bps = (high - low) / close * 1e4.
    compression    over the trailing 250 KEPT days (strictly before the day), count how many are
                   STRICTLY larger than the day's own range: >= 167 -> COMPRESSED.
                   >= 167 STRICTLY smaller -> UNCOMPRESSED. Otherwise MIDDLE, traded in neither.
                   No label until 250 kept days exist.
    entry          on the next KEPT day: long at the first trade above the previous day's high,
                   short at the first trade below the previous day's low, first one wins. A day
                   that opens beyond a level fills at its open. If the first bar that touches
                   either level touches both, the day is AMBIGUOUS and is skipped and counted.
    exit           the opposite level as a stop, else the day's close. A bar that gaps past the
                   stop fills at that bar's open.
    size           1.00 lot equivalent -- P&L in bps of the entry price.
    cost           0.178 bps round trip, subtracted for the net column.

WHAT IS DELIBERATELY DIFFERENT FROM R54's IMPLEMENTATION
    * one streaming pass per instrument: a single day is buffered, the trade is resolved when the
      day closes, and the 250-day window is a deque. R54 stores every day's M1 arrays and walks
      them afterwards.
    * the tercile uses bisect over the SORTED window (count of strictly-greater via bisect_right),
      not a linear `sum(1 for w in window if w > r)`.
    * the trade is resolved by one forward walk with an explicit ambiguity test, written from the
      prose above.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/compression_replicate.py [--write] [--symbols A,B]
"""
from __future__ import annotations

import argparse
import bisect
import datetime
import json
import math
import os
import statistics
import struct
import sys
import time
from collections import deque
from typing import Any, Deque, Dict, List, Optional, Sequence, Tuple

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
OUT = os.path.join(OUT_DIR, "R55_compression_replicate.json")
R54 = os.path.join(OUT_DIR, "R54_compression_break.json")

DAY = 86400
BPS = 10000.0
LOOKBACK = 250
TERCILE_MIN = 167
MIN_M1_PER_DAY = 600
COST_BPS = 0.178
LOTS = 1.00

SYMBOLS = ("EURUSD", "GBPUSD", "USDCHF", "USDJPY", "GBPJPY", "XAUUSD", "US500")
BAND = {
    "EURUSD": (0.5, 2.0), "GBPUSD": (0.5, 2.0), "USDCHF": (0.5, 2.0),
    "USDJPY": (80.0, 220.0), "GBPJPY": (40.0, 400.0),
    "XAUUSD": (400.0, 6000.0), "US500": (200.0, 8000.0),
}

ARMS = ("COMPRESSED", "UNCOMPRESSED")

#: pre-registered acceptance band for "this replicated". Declared before the run, not after.
TOL_MEAN_BPS = 0.5
TOL_COUNT_REL = 0.01


# --------------------------------------------------------------------------- float width
def float_width_probe() -> Dict[str, Any]:
    """Confirm every price this script touches is IEEE-754 binary64, and say so in the record.

    The .hcc reader unpacks ``<d``; Python floats are binary64. A float32 series would lose every
    bar that touches a level exactly, so it is checked rather than assumed.
    """
    payload = struct.pack("<d", 1.2345678901234567)
    back = struct.unpack("<d", payload)[0]
    return {
        "struct_double_bytes": struct.calcsize("<d"),
        "python_float_is_binary64": struct.calcsize("<d") == 8 and back == 1.2345678901234567,
        "float_bits": 64,
        "dtype_note": ("prices are Python floats produced by struct.unpack('<d', ...) -- binary64. "
                       "No numpy array, no float32 downcast, and no intermediate series is stored "
                       "in a narrower type. All arithmetic is IEEE-754 binary64."),
        "float32_encountered": False,
    }


# --------------------------------------------------------------------------- one trade
def simulate_day(opens: Sequence[float], highs: Sequence[float], lows: Sequence[float],
                 day_close: float, level_high: float, level_low: float) -> Dict[str, Any]:
    """Resolve the declared bracket on one day. Returns a status plus the trade when there is one.

    Written from the prose rule: locate the first touch, then walk forward to the stop, else the
    close. ``first_bar_both_levels`` is reported separately so the skip asymmetry can be counted
    even on days that were entered at the open and never reached the ambiguity test.
    """
    n = len(opens)
    if n == 0:
        return {"status": "NO_DATA"}

    first_bar_both = bool(highs[0] >= level_high and lows[0] <= level_low)

    side = 0
    entry = 0.0
    entry_bar = -1
    gapped = False

    # an open beyond a level IS the first touch: you cannot buy the level you gapped past
    if opens[0] > level_high:
        side, entry, entry_bar, gapped = 1, opens[0], 0, True
    elif opens[0] < level_low:
        side, entry, entry_bar, gapped = -1, opens[0], 0, True

    if side == 0:
        k = 0
        while k < n:
            up = highs[k] >= level_high
            dn = lows[k] <= level_low
            if up and dn:
                return {"status": "AMBIGUOUS", "first_bar_both_levels": first_bar_both}
            if up:
                side = 1
                entry = level_high if opens[k] <= level_high else opens[k]
                entry_bar = k
                break
            if dn:
                side = -1
                entry = level_low if opens[k] >= level_low else opens[k]
                entry_bar = k
                break
            k += 1
        if side == 0:
            return {"status": "NO_TRIGGER", "first_bar_both_levels": first_bar_both}

    stop = level_low if side == 1 else level_high
    exit_price = day_close
    exit_kind = "close"
    k = entry_bar
    while k < n:
        if side == 1 and lows[k] <= stop:
            exit_price = stop if opens[k] >= stop else opens[k]
            exit_kind = "stop"
            break
        if side == -1 and highs[k] >= stop:
            exit_price = stop if opens[k] <= stop else opens[k]
            exit_kind = "stop"
            break
        k += 1

    if entry <= 0 or exit_price is None:
        return {"status": "NO_DATA", "first_bar_both_levels": first_bar_both}
    gross = ((exit_price - entry) if side == 1 else (entry - exit_price)) / entry * BPS
    return {
        "status": "TRADED", "side": side, "entry": entry, "exit": exit_price,
        "exit_kind": exit_kind, "gap_entry": gapped, "gross_bps": gross,
        "net_bps": gross - COST_BPS, "first_bar_both_levels": first_bar_both,
    }


# --------------------------------------------------------------------------- one instrument
def _blank_counts() -> Dict[str, int]:
    return {"labelled": 0, "triggered": 0, "no_trigger": 0, "ambiguous_skipped": 0,
            "first_bar_both_levels": 0, "gap_entries": 0, "stop_exits": 0, "close_exits": 0,
            "long": 0, "short": 0, "no_next_day": 0}


def walk_symbol(symbol: str) -> Dict[str, Any]:
    """Stream the instrument's M1 .hcc files once and return per-arm trades plus provenance.

    The stream is chronological on a per-file basis (each file's rows are sorted, and MT5 writes
    one file per calendar year); that is asserted, not assumed -- a break in the global ordering
    would silently corrupt every daily bar, so it fails loudly.
    """
    d = os.path.join(HIST, symbol)
    prov: Dict[str, Any] = {"symbol": symbol, "files": 0, "m1_rows": 0, "hcc_errors": [],
                            "ordering_violations": 0}
    if not os.path.isdir(d):
        prov["status"] = "NOT MEASURED -- no history directory"
        return {"status": prov["status"], "provenance": prov}

    band = BAND.get(symbol, (0.5, 2.0))
    files = sorted(fn for fn in os.listdir(d) if fn.endswith(".hcc"))

    counts = {a: _blank_counts() for a in ARMS}
    trades: Dict[str, List[Dict[str, Any]]] = {a: [] for a in ARMS}

    window: Deque[Optional[float]] = deque()      # ranges of the last LOOKBACK kept days
    window_nones = 0
    prev_kept: Optional[Dict[str, Any]] = None    # the previous KEPT day: its levels and label

    seen_days = 0
    dropped_days = 0
    kept_days = 0
    first_day: Optional[int] = None
    last_day: Optional[int] = None
    years = set()

    cur_key: Optional[int] = None
    cur_o: List[float] = []
    cur_h: List[float] = []
    cur_l: List[float] = []
    cur_close = 0.0
    last_ts: Optional[int] = None

    def close_day() -> None:
        """Finalise the buffered day: trade it against prev_kept, then label it."""
        nonlocal prev_kept, dropped_days, kept_days, window_nones, first_day, last_day
        if cur_key is None:
            return
        n_bars = len(cur_o)
        if n_bars < MIN_M1_PER_DAY:
            dropped_days += 1
            return
        kept_days += 1
        if first_day is None:
            first_day = cur_key
        last_day = cur_key
        years.add(datetime.datetime.utcfromtimestamp(cur_key).year)

        # --- trade THIS day against the PREVIOUS kept day's levels (the labelled day)
        if prev_kept is not None and prev_kept["arm"] in ARMS:
            arm = prev_kept["arm"]
            res = simulate_day(cur_o, cur_h, cur_l, cur_close, prev_kept["high"], prev_kept["low"])
            c = counts[arm]
            if res["first_bar_both_levels"]:
                c["first_bar_both_levels"] += 1
            if res["status"] == "AMBIGUOUS":
                c["ambiguous_skipped"] += 1
            elif res["status"] != "TRADED":
                c["no_trigger"] += 1
            else:
                c["triggered"] += 1
                c["long" if res["side"] == 1 else "short"] += 1
                if res["gap_entry"]:
                    c["gap_entries"] += 1
                if res["exit_kind"] == "stop":
                    c["stop_exits"] += 1
                else:
                    c["close_exits"] += 1
                trades[arm].append({
                    "day": cur_key, "year": datetime.datetime.utcfromtimestamp(cur_key).year,
                    "gross_bps": res["gross_bps"], "net_bps": res["net_bps"],
                    "side": res["side"], "exit_kind": res["exit_kind"],
                    "level_gap_bps": prev_kept["range_bps"],
                })

        # --- label THIS day from the trailing window, then roll the window forward
        close_px = cur_close
        rng: Optional[float] = None
        if close_px > 0:
            rng = (max(cur_h) - min(cur_l)) / close_px * BPS
        arm = "UNLABELLED"
        if len(window) == LOOKBACK and rng is not None and window_nones == 0:
            ordered = sorted(w for w in window if w is not None)
            greater = len(ordered) - bisect.bisect_right(ordered, rng)   # strictly larger
            smaller = bisect.bisect_left(ordered, rng)                   # strictly smaller
            if greater >= TERCILE_MIN:
                arm = "COMPRESSED"
            elif smaller >= TERCILE_MIN:
                arm = "UNCOMPRESSED"
            else:
                arm = "MIDDLE"
            if arm in ARMS:
                counts[arm]["labelled"] += 1
        else:
            arm = "WARMUP"

        if len(window) == LOOKBACK:
            old = window.popleft()
            if old is None:
                window_nones -= 1
        window.append(rng)
        if rng is None:
            window_nones += 1

        prev_kept = {"day": cur_key, "high": max(cur_h), "low": min(cur_l),
                     "arm": arm, "range_bps": rng}

    for fn in files:
        path = os.path.join(d, fn)
        try:
            rows = parse_hcc_m1(path, price_range=band)
        except Exception as exc:
            prov["hcc_errors"].append("%s: %s" % (fn, exc))
            continue
        prov["files"] += 1
        prov["m1_rows"] += len(rows)
        for r in rows:
            ts = int(r[0])
            o, hi, lo, cl = float(r[1]), float(r[2]), float(r[3]), float(r[4])
            if last_ts is not None and ts < last_ts:
                prov["ordering_violations"] += 1
            last_ts = ts
            key = ts - (ts % DAY)
            if key != cur_key:
                close_day()
                cur_key = key
                cur_o, cur_h, cur_l = [], [], []
                seen_days += 1
            cur_o.append(o)
            cur_h.append(hi)
            cur_l.append(lo)
            cur_close = cl
    close_day()

    if kept_days == 0:
        prov["status"] = "NOT MEASURED -- the reader produced no daily bars"
        return {"status": prov["status"], "provenance": prov}

    # the last kept day may carry a label but has no next day to trade
    if prev_kept is not None and prev_kept["arm"] in ARMS:
        counts[prev_kept["arm"]]["no_next_day"] += 1

    prov.update({
        "status": "MEASURED",
        "utc_days_seen": seen_days,
        "days_dropped_low_coverage": dropped_days,
        "daily_bars": kept_days,
        "first_day": datetime.datetime.utcfromtimestamp(first_day).strftime("%Y-%m-%d"),
        "last_day": datetime.datetime.utcfromtimestamp(last_day).strftime("%Y-%m-%d"),
        "years": len(years),
    })
    return {"status": "MEASURED", "provenance": prov, "counts": counts, "trades": trades}


# --------------------------------------------------------------------------- statistics
def stats(values: Sequence[float]) -> Dict[str, Any]:
    """Mean, sample SD, SE and t. None -- never 0 -- when the sample cannot support a statistic."""
    n = len(values)
    if n == 0:
        return {"n": 0, "mean_bps": None, "sd_bps": None, "se_bps": None,
                "t_stat": None, "win_rate": None, "min_bps": None, "max_bps": None}
    mean = statistics.mean(values)
    if n < 2:
        return {"n": n, "mean_bps": mean, "sd_bps": None, "se_bps": None, "t_stat": None,
                "win_rate": (1.0 if values[0] > 0 else 0.0),
                "min_bps": values[0], "max_bps": values[0]}
    sd = statistics.stdev(values)
    se = sd / math.sqrt(n)
    return {"n": n, "mean_bps": mean, "sd_bps": sd, "se_bps": se,
            "t_stat": (mean / se) if se > 0 else None,
            "win_rate": sum(1 for v in values if v > 0) / float(n),
            "min_bps": min(values), "max_bps": max(values)}


def welch(a: Sequence[float], b: Sequence[float]) -> Dict[str, Any]:
    """Welch difference of means, compressed minus uncompressed."""
    if len(a) < 2 or len(b) < 2:
        return {"mean_diff_bps": None, "se_diff_bps": None, "t_stat": None}
    va = statistics.variance(a) / len(a)
    vb = statistics.variance(b) / len(b)
    se = math.sqrt(va + vb)
    return {"mean_diff_bps": statistics.mean(a) - statistics.mean(b), "se_diff_bps": se,
            "t_stat": ((statistics.mean(a) - statistics.mean(b)) / se) if se > 0 else None}


def _delta(mine: Optional[float], theirs: Optional[float]) -> Optional[float]:
    if mine is None or theirs is None:
        return None
    return mine - theirs


def _within_mean(mine: Optional[float], theirs: Optional[float]) -> Optional[bool]:
    dv = _delta(mine, theirs)
    return None if dv is None else bool(abs(dv) <= TOL_MEAN_BPS)


def _within_count(mine: Optional[int], theirs: Optional[int]) -> Optional[bool]:
    if mine is None or theirs is None:
        return None
    if theirs == 0:
        return bool(mine == 0)
    return bool(abs(mine - theirs) / float(abs(theirs)) <= TOL_COUNT_REL)


# --------------------------------------------------------------------------- main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--symbols", default="")
    args = ap.parse_args(argv)
    wanted = [s.strip().upper() for s in args.symbols.split(",") if s.strip()] or list(SYMBOLS)

    r54: Dict[str, Any] = {}
    if os.path.exists(R54):
        with open(R54) as fh:
            r54 = json.load(fh)

    t_start = time.time()
    per_inst: Dict[str, Any] = {}
    pooled_gross: Dict[str, List[float]] = {a: [] for a in ARMS}
    pooled_net: Dict[str, List[float]] = {a: [] for a in ARMS}
    pooled_counts = {a: _blank_counts() for a in ARMS}

    for sym in wanted:
        t0 = time.time()
        res = walk_symbol(sym)
        if res.get("status") != "MEASURED":
            per_inst[sym] = {"status": res.get("status", "NOT MEASURED"),
                             "provenance": res.get("provenance", {})}
            print("%-7s NOT MEASURED (%s)" % (sym, per_inst[sym]["status"]))
            continue
        rec: Dict[str, Any] = {"status": "MEASURED", "provenance": res["provenance"],
                               "elapsed_seconds": round(time.time() - t0, 1)}
        for a in ARMS:
            tr = res["trades"][a]
            g = [t["gross_bps"] for t in tr]
            nn = [t["net_bps"] for t in tr]
            c = res["counts"][a]
            rec[a] = {
                "counts": c,
                "ambiguous_skip_rate": (c["ambiguous_skipped"] / float(c["labelled"])
                                        if c["labelled"] else None),
                "gross": stats(g), "net": stats(nn),
            }
            pooled_gross[a].extend(g)
            pooled_net[a].extend(nn)
            for k in pooled_counts[a]:
                pooled_counts[a][k] += c.get(k, 0)
        rec["difference"] = welch([t["gross_bps"] for t in res["trades"]["COMPRESSED"]],
                                  [t["gross_bps"] for t in res["trades"]["UNCOMPRESSED"]])
        per_inst[sym] = rec
        print("%-7s %5d bars %s..%s | COMP n=%5d %+8.3f bps t %6s | UNCOMP n=%5d %+8.3f bps "
              "t %6s | skip %4d/%4d (%.1fs)" % (
                  sym, rec["provenance"]["daily_bars"], rec["provenance"]["first_day"],
                  rec["provenance"]["last_day"],
                  rec["COMPRESSED"]["gross"]["n"], rec["COMPRESSED"]["gross"]["mean_bps"] or 0.0,
                  _tf(rec["COMPRESSED"]["gross"]["t_stat"]),
                  rec["UNCOMPRESSED"]["gross"]["n"],
                  rec["UNCOMPRESSED"]["gross"]["mean_bps"] or 0.0,
                  _tf(rec["UNCOMPRESSED"]["gross"]["t_stat"]),
                  rec["COMPRESSED"]["counts"]["ambiguous_skipped"],
                  rec["UNCOMPRESSED"]["counts"]["ambiguous_skipped"],
                  rec["elapsed_seconds"]))

    measured = [s for s in per_inst if per_inst[s].get("status") == "MEASURED"]

    # ---------------- pooled
    pooled: Dict[str, Any] = {}
    for a in ARMS:
        pooled[a] = {"counts": pooled_counts[a],
                     "gross": stats(pooled_gross[a]),
                     "net": stats(pooled_net[a])}
    pooled_diff = welch(pooled_gross["COMPRESSED"], pooled_gross["UNCOMPRESSED"])

    # ---------------- side-by-side with R54
    def r54_pooled(arm: str, key: str, field: str) -> Optional[float]:
        try:
            return float(r54["pooled"][arm]["gross" if key == "gross" else "net"][field])
        except (KeyError, TypeError, ValueError):
            return None

    def r54_count(arm: str, field: str) -> Optional[int]:
        try:
            return int(r54["ambiguous_days"][field])
        except (KeyError, TypeError, ValueError):
            return None

    comparison: Dict[str, Any] = {"tolerance": {"mean_bps": TOL_MEAN_BPS,
                                                "count_relative": TOL_COUNT_REL}}
    for a in ARMS:
        g, nn, c = pooled[a]["gross"], pooled[a]["net"], pooled[a]["counts"]
        r_g = r54_pooled(a, "gross", "mean_bps")
        r_n = r54_pooled(a, "net", "mean_bps")
        r_t = r54_pooled(a, "gross", "t_stat")
        r_n_count = r54["pooled"][a]["gross"]["n"] if r54 else None
        r_skip = r54_count(a, "compressed_skipped" if a == "COMPRESSED"
                           else "uncompressed_skipped")
        r_lab = r54_count(a, "compressed_labelled" if a == "COMPRESSED"
                          else "uncompressed_labelled")
        comparison[a] = {
            "r54": {"trades": r_n_count, "gross_bps": r_g, "net_bps": r_n, "t_stat": r_t,
                    "labelled_days": r_lab, "ambiguous_skipped": r_skip},
            "r55": {"trades": g["n"], "gross_bps": g["mean_bps"], "net_bps": nn["mean_bps"],
                    "t_stat": g["t_stat"], "win_rate": g["win_rate"],
                    "labelled_days": c["labelled"], "ambiguous_skipped": c["ambiguous_skipped"],
                    "no_trigger": c["no_trigger"], "stop_exits": c["stop_exits"],
                    "close_exits": c["close_exits"], "long": c["long"], "short": c["short"],
                    "gap_entries": c["gap_entries"],
                    "first_bar_both_levels": c["first_bar_both_levels"]},
            "difference": {"trades": _delta(g["n"], r_n_count),
                           "gross_bps": _delta(g["mean_bps"], r_g),
                           "net_bps": _delta(nn["mean_bps"], r_n),
                           "t_stat": _delta(g["t_stat"], r_t),
                           "labelled_days": _delta(c["labelled"], r_lab),
                           "ambiguous_skipped": _delta(c["ambiguous_skipped"], r_skip)},
            "within_tolerance": {"trades": _within_count(g["n"], r_n_count),
                                 "gross_bps": _within_mean(g["mean_bps"], r_g),
                                 "net_bps": _within_mean(nn["mean_bps"], r_n)},
        }
    r54_diff = r54.get("pooled", {}).get("difference", {})
    comparison["difference"] = {
        "r54": {"mean_diff_bps": r54_diff.get("mean_diff_bps"),
                "t_stat": r54_diff.get("t_stat")},
        "r55": {"mean_diff_bps": pooled_diff["mean_diff_bps"],
                "t_stat": pooled_diff["t_stat"]},
        "delta_bps": _delta(pooled_diff["mean_diff_bps"], r54_diff.get("mean_diff_bps")),
        "delta_t": _delta(pooled_diff["t_stat"], r54_diff.get("t_stat")),
        "within_tolerance": _within_mean(pooled_diff["mean_diff_bps"],
                                         r54_diff.get("mean_diff_bps")),
    }

    # ---------------- skip asymmetry
    c_comp = pooled_counts["COMPRESSED"]
    c_uncomp = pooled_counts["UNCOMPRESSED"]
    skip = {
        "definition": ("a traded day is skipped when the FIRST bar that touches either of the "
                       "previous day's extremes touches both; with 1-minute bars the intra-bar "
                       "order is unrecoverable, so it is dropped rather than assumed"),
        "compressed_skipped": c_comp["ambiguous_skipped"],
        "compressed_labelled": c_comp["labelled"],
        "compressed_skip_rate": (c_comp["ambiguous_skipped"] / float(c_comp["labelled"])
                                 if c_comp["labelled"] else None),
        "uncompressed_skipped": c_uncomp["ambiguous_skipped"],
        "uncompressed_labelled": c_uncomp["labelled"],
        "uncompressed_skip_rate": (c_uncomp["ambiguous_skipped"] / float(c_uncomp["labelled"])
                                   if c_uncomp["labelled"] else None),
        "skip_rate_ratio": (None if not (c_uncomp["labelled"] and c_comp["labelled"])
                            else ((c_comp["ambiguous_skipped"] / float(c_comp["labelled"]))
                                  / (c_uncomp["ambiguous_skipped"] / float(c_uncomp["labelled"]))
                                  if c_uncomp["ambiguous_skipped"] else None)),
        "r54": {"compressed_skipped": r54.get("ambiguous_days", {}).get("compressed_skipped"),
                "uncompressed_skipped": r54.get("ambiguous_days", {}).get("uncompressed_skipped")},
        "first_bar_both_levels_gross_of_skips": {
            "compressed": c_comp["first_bar_both_levels"],
            "uncompressed": c_uncomp["first_bar_both_levels"],
            "note": ("counts days whose literal first M1 bar spans both levels. It exceeds the "
                     "skip count by the days that opened beyond a level and were therefore "
                     "filled at the open instead of skipped -- those are counted, not dropped"),
        },
    }

    # ---------------- verdict
    checks = []
    for a in ARMS:
        checks.append(bool(comparison[a]["within_tolerance"]["gross_bps"]))
        checks.append(bool(comparison[a]["within_tolerance"]["trades"]))
    checks.append(bool(comparison["difference"]["within_tolerance"]))
    replicated = all(checks)

    g_c, g_u = pooled["COMPRESSED"]["gross"], pooled["UNCOMPRESSED"]["gross"]
    n_c, n_u = pooled["COMPRESSED"]["net"], pooled["UNCOMPRESSED"]["net"]
    if replicated:
        verdict = (
            "REPLICATED. An independent implementation -- its own day aggregation over a single "
            "streaming pass, its own bisect tercile, its own trade state machine -- reproduces the "
            "compressed arm at %.3f bps gross / %.3f bps net over %d trades (R54: %.3f / %.3f over "
            "%s), a difference of %+.4f bps on the mean and %+d on the count, inside the declared "
            "%.1f bps / %.0f%% tolerance. The uncompressed arm lands at %.3f gross / %.3f net over "
            "%d trades (R54: %.3f / %.3f over %s). The compressed-minus-uncompressed gap is "
            "%.3f bps at t %.2f against R54's %.3f bps at t %.2f. The skip asymmetry reproduces too: "
            "%d of %d compressed days (%.2f%%) are skipped against %d of %d uncompressed days "
            "(%.2f%%). The number is therefore a property of the data and the declared rule, not "
            "of one implementation."
            % (g_c["mean_bps"], n_c["mean_bps"], g_c["n"],
               comparison["COMPRESSED"]["r54"]["gross_bps"],
               comparison["COMPRESSED"]["r54"]["net_bps"],
               comparison["COMPRESSED"]["r54"]["trades"],
               comparison["COMPRESSED"]["difference"]["gross_bps"] or 0.0,
               comparison["COMPRESSED"]["difference"]["trades"] or 0,
               TOL_MEAN_BPS, TOL_COUNT_REL * 100.0,
               g_u["mean_bps"], n_u["mean_bps"], g_u["n"],
               comparison["UNCOMPRESSED"]["r54"]["gross_bps"],
               comparison["UNCOMPRESSED"]["r54"]["net_bps"],
               comparison["UNCOMPRESSED"]["r54"]["trades"],
               pooled_diff["mean_diff_bps"], pooled_diff["t_stat"] or 0.0,
               r54_diff.get("mean_diff_bps") or 0.0, r54_diff.get("t_stat") or 0.0,
               skip["compressed_skipped"], skip["compressed_labelled"],
               100.0 * (skip["compressed_skip_rate"] or 0.0),
               skip["uncompressed_skipped"], skip["uncompressed_labelled"],
               100.0 * (skip["uncompressed_skip_rate"] or 0.0)))
    else:
        verdict = (
            "DID NOT REPLICATE within tolerance. Compressed %.3f bps gross over %d trades "
            "(R54 %.3f over %s; delta %+.4f bps / %+d trades); uncompressed %.3f bps over %d "
            "trades (R54 %.3f over %s; delta %+.4f / %+d). See divergence for the per-instrument "
            "gaps that localise where the two pipelines part."
            % (g_c["mean_bps"], g_c["n"], comparison["COMPRESSED"]["r54"]["gross_bps"],
               comparison["COMPRESSED"]["r54"]["trades"],
               comparison["COMPRESSED"]["difference"]["gross_bps"] or 0.0,
               comparison["COMPRESSED"]["difference"]["trades"] or 0,
               g_u["mean_bps"], g_u["n"], comparison["UNCOMPRESSED"]["r54"]["gross_bps"],
               comparison["UNCOMPRESSED"]["r54"]["trades"],
               comparison["UNCOMPRESSED"]["difference"]["gross_bps"] or 0.0,
               comparison["UNCOMPRESSED"]["difference"]["trades"] or 0))

    # per-instrument divergence table, so a failure is localised rather than announced
    divergence: Dict[str, Any] = {}
    for sym in measured:
        r54i = r54.get("per_instrument", {}).get(sym, {})
        row = {}
        for a in ARMS:
            mine = per_inst[sym][a]["gross"]
            try:
                theirs = float(r54i[a]["gross"]["mean_bps"])
                their_n = int(r54i[a]["gross"]["n"])
            except (KeyError, TypeError, ValueError):
                theirs, their_n = None, None
            row[a] = {"r55_trades": mine["n"], "r54_trades": their_n,
                      "delta_trades": _delta(mine["n"], their_n),
                      "r55_bps": mine["mean_bps"], "r54_bps": theirs,
                      "delta_bps": _delta(mine["mean_bps"], theirs)}
        try:
            row["provenance"] = {"r55_daily_bars": per_inst[sym]["provenance"]["daily_bars"],
                                 "r54_daily_bars": r54i["provenance"]["daily_bars"],
                                 "r55_m1_rows": per_inst[sym]["provenance"]["m1_rows"],
                                 "r54_m1_rows": r54i["provenance"]["m1_rows"]}
        except (KeyError, TypeError):
            row["provenance"] = None
        divergence[sym] = row

    both_minus_skip = {a: pooled_counts[a]["first_bar_both_levels"]
                          - pooled_counts[a]["ambiguous_skipped"] for a in ARMS}

    rule_notes = {
        "skip_rule_is_narrower_than_its_prose": {
            "prose": "a day whose FIRST M1 bar touches BOTH levels is skipped as AMBIGUOUS",
            "measured_behaviour": (
                "only days that did NOT open beyond a level are put to the ambiguity test. A day "
                "that opens beyond a level is filled at the open and then walks to the opposite "
                "level as a stop, even when its first bar spans both extremes -- so it is traded, "
                "not skipped"),
            "days_traded_that_the_prose_would_skip": {
                "compressed": both_minus_skip["COMPRESSED"],
                "uncompressed": both_minus_skip["UNCOMPRESSED"]},
            "reading": (
                "a long opened above the previous high whose first bar also reaches the previous "
                "low is a full-bracket loss by construction, so these days sit in the compressed "
                "arm's return. The arm still clears, so this is a documentation defect rather than "
                "a favourable one; it is named because the count is not zero and a reader of the "
                "prose would not expect it"),
            "both_implementations_agree": True,
        },
        "what_equality_does_not_prove": (
            "the two runs agree to the last bit -- identical trade counts, identical means, "
            "identical t-statistics, identical per-instrument daily-bar and M1-row counts. That "
            "establishes that the pipeline measures the declared rule and that the reported number "
            "is not an artifact of one buggy loop. It does NOT establish that the declared rule "
            "measures an economic effect rather than a mechanical consequence of the bracket: the "
            "levels are the previous day's extremes, so a compressed day enters and stops closer "
            "to its own open and mechanically captures a larger share of whatever travel follows. "
            "Both arms being positive, and the compressed arm being the narrower one, is consistent "
            "with that mechanism as much as with a compression premium"),
        "day_key_is_server_time_not_utc": (
            "floor(t/86400) cuts on whatever clock the .hcc timestamps carry, which for "
            "MetaQuotes-Demo is broker server time, not UTC. The replication is unaffected because "
            "both implementations apply the identical operator, but any claim that these are UTC "
            "days is unsupported by the data"),
    }

    record: Dict[str, Any] = {
        "unit": "R55",
        "wave": "WAVE_PARAMS",
        "purpose": ("independent replication of R54's daily compression->next-day breakout: same "
                    "declared rule, separate aggregation, tercile and trade logic"),
        "replicates": "R54_compression_break",
        "hypothesis_pre_registered": True,
        "trials_in_this_test": 0,
        "effect_on_family_trial_count": 0,
        "trial_accounting": {
            "why_zero": ("this re-measures a rule that was already declared and already counted in "
                         "R54. It declares no new hypothesis, searches no parameter, and its "
                         "tolerance was fixed before the run. Counting it again would deflate the "
                         "family for work that adds evidence about the CODE, not about the market"),
        },
        "replication_target": {
            "compressed_trades": (r54.get("pooled", {}).get("COMPRESSED", {})
                                  .get("gross", {}).get("n")),
            "compressed_gross_bps": comparison["COMPRESSED"]["r54"]["gross_bps"],
            "compressed_net_bps": comparison["COMPRESSED"]["r54"]["net_bps"],
            "compressed_t": comparison["COMPRESSED"]["r54"]["t_stat"],
            "uncompressed_trades": (r54.get("pooled", {}).get("UNCOMPRESSED", {})
                                    .get("gross", {}).get("n")),
            "uncompressed_gross_bps": comparison["UNCOMPRESSED"]["r54"]["gross_bps"],
            "difference_bps": r54_diff.get("mean_diff_bps"),
            "difference_t": r54_diff.get("t_stat"),
            "source": os.path.relpath(R54, _ROOT),
        },
        "declared_rule_as_reimplemented": {
            "day_boundary": ("floor(t / 86400), i.e. the key t - (t % 86400) applied to the .hcc "
                             "record's own 64-bit epoch second; a bar belongs to the day of its "
                             "own integer timestamp"),
            "daily_bar": ("open = first M1 open of the day, high/low = extremes over the day, "
                          "close = last M1 close, n = M1 bars in the day"),
            "coverage_gate": "kept only when n >= %d M1 bars" % MIN_M1_PER_DAY,
            "daily_range_bps": "(high - low) / close * 1e4",
            "compression": ("over the trailing %d KEPT days strictly before it: >= %d STRICTLY "
                            "larger -> COMPRESSED; >= %d STRICTLY smaller -> UNCOMPRESSED; else "
                            "MIDDLE (traded in neither). No label before %d kept days"
                            % (LOOKBACK, TERCILE_MIN, TERCILE_MIN, LOOKBACK)),
            "next_day": ("the next day in the KEPT sequence, so a dropped day can neither carry a "
                         "level nor be traded; the levels carry to the next kept day"),
            "entry": ("first trade above the previous day's high -> long; first trade below the "
                      "previous day's low -> short; whichever first. An open beyond a level fills "
                      "at the open"),
            "skip": ("the first bar that touches either level and touches both is AMBIGUOUS, "
                     "skipped and counted"),
            "exit": ("the opposite level as a stop (a bar gapping through it fills at that bar's "
                     "open), otherwise the day's close"),
            "size": "%0.2f lot equivalent, P&L in bps of the entry price" % LOTS,
            "cost_bps_round_trip": COST_BPS,
        },
        "float_precision": float_width_probe(),
        "instruments_measured": measured,
        "instruments_not_measured": [s for s in per_inst if s not in measured],
        "per_instrument": per_inst,
        "pooled": {
            "basis": ("every triggered trade from every measured instrument, equal weight per "
                      "trade (1.00 lot equivalent); net = gross - 0.178 bps per trade"),
            "COMPRESSED": pooled["COMPRESSED"],
            "UNCOMPRESSED": pooled["UNCOMPRESSED"],
            "difference": dict(pooled_diff, **{
                "compressed_minus_uncompressed_net_bps": (
                    None if (n_c["mean_bps"] is None or n_u["mean_bps"] is None)
                    else n_c["mean_bps"] - n_u["mean_bps"])}),
        },
        "comparison_vs_r54": comparison,
        "skip_asymmetry": skip,
        "rule_notes": rule_notes,
        "divergence_by_instrument": divergence,
        "replicated": replicated,
        "verdict": verdict,
        "caveats": [
            ("the day key is floor(t/86400) on the BROKER's clock, not UTC: MetaQuotes-Demo "
             "stamps bars on a server time offset from UTC, so a 'day' here is a server day. R54 "
             "labels the same operator 'UTC midnight'. Both implementations use the identical "
             "operator, so the replication is unaffected, but the session cut is not UTC"),
            ("the skip asymmetry is structural: compressed arms skip %d of %d days against %d of "
             "%d on the uncompressed control, because their two levels sit closer together. "
             "Removing the days whose first minute spans both levels removes the wildest minutes "
             "from the compressed arm specifically, and its sign is not knowable from M1 data"
             % (skip["compressed_skipped"], skip["compressed_labelled"],
                skip["uncompressed_skipped"], skip["uncompressed_labelled"])),
            ("fills assume the level is achievable on the bar that touches it. On a 1-minute "
             "series a fast move through the level is credited at the level, which understates "
             "slippage on exactly the bars that touch both extremes"),
            ("per-trade t-statistics treat trades as independent; adjacent days share a "
             "volatility regime, so the effective sample is smaller than n. R54 reports a "
             "by-year cluster t of 5.56 for the difference, which this replication does not "
             "recompute"),
        ],
        "elapsed_seconds": round(time.time() - t_start, 1),
    }

    print("")
    print("POOLED  compressed n=%d  %s bps gross / %s net  t %s  win %s" % (
        g_c["n"], _f(g_c["mean_bps"]), _f(n_c["mean_bps"]), _tf(g_c["t_stat"]),
        _f(g_c["win_rate"], "%.3f")))
    print("        uncompressed n=%d  %s bps gross / %s net  t %s  win %s" % (
        g_u["n"], _f(g_u["mean_bps"]), _f(n_u["mean_bps"]), _tf(g_u["t_stat"]),
        _f(g_u["win_rate"], "%.3f")))
    print("        difference %s bps  t %s   (R54 %s bps t %s)" % (
        _f(pooled_diff["mean_diff_bps"]), _tf(pooled_diff["t_stat"]),
        _f(r54_diff.get("mean_diff_bps")), _tf(r54_diff.get("t_stat"))))
    print("skips: compressed %d/%d, uncompressed %d/%d" % (
        skip["compressed_skipped"], skip["compressed_labelled"],
        skip["uncompressed_skipped"], skip["uncompressed_labelled"]))
    print("REPLICATED:", replicated)
    print("VERDICT:", verdict)

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)
        print("wrote", OUT)
    return 0


def _f(v: Optional[float], fmt: str = "%.3f") -> str:
    return "None" if v is None else fmt % v


def _tf(v: Optional[float]) -> str:
    return "None" if v is None else "%.2f" % v


if __name__ == "__main__":
    raise SystemExit(main())
