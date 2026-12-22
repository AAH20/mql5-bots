#!/usr/bin/env python3
"""WAVE_PARAMS / R14 -- can the edge be separated from the exposure?

R12 found the candidate carries a time-in-market signature: across the SessionBreak grid the median
edge rises with maximum holding (Spearman rho 0.895). Every one of the candidate's exits is either a
stop (112) or a clock exit at 480 H1 bars (421), and there are ZERO target exits -- the exit is, in
effect, deleted. That is the shape of a bet on the trend, not of a session break.

This asks the question that decides it: with the SAME frozen vector and every other parameter
untouched, how much of the edge survives when the hold is shortened?

  * if the edge is roughly flat in holding, the long hold is a convenience and the alpha is separate
    from the exposure;
  * if the edge collapses toward the 44.37 bps requirement -- or toward zero -- as holding shortens,
    then the edge IS time in market, and the honest description of this book is trend exposure with
    a stop.

It is a SMALL new search (one axis, six values) and the trial count is declared in the record.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/exposure_clip.py [--write]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import statistics
import sys
from typing import Any, Dict, List, Optional

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for p in (os.path.join(_ROOT, "src"), _ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)

from mql5bots.core import Bar   # noqa: E402

SWEEP = os.path.expanduser("~/.hermes/cache/scratch/sweep_session")
OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R14_exposure_clip.json")
R6 = os.path.join(OUT_DIR, "R6_candidate_gate.json")
HOLDS = [24, 48, 96, 120, 240, 480]
TRIALS = len(HOLDS)
VENUE_COST_BPS = 0.089


def _load(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)              # type: ignore[union-attr]
    return mod


def _bars() -> List[Bar]:
    import csv
    out = []
    with open(os.path.join(SWEEP, "h1_bars.csv")) as fh:
        for r in csv.DictReader(fh):
            out.append(Bar(time=int(r["time"]), open=float(r["open"]), high=float(r["high"]),
                           low=float(r["low"]), close=float(r["close"]),
                           tick_volume=float(r.get("tick_volume") or 1.0)))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)

    if not os.path.exists(R6):
        print("R6 missing")
        return 2
    with open(R6) as fh:
        frozen = json.load(fh)["candidate"]

    pf = _load("_pf", os.path.join(SWEEP, "portfast.py"))
    bars = _bars()
    prep = pf._prep(bars)
    years = list(range(1999, 2027))
    span = bars[-1].time - bars[0].time

    # buy-and-hold yearly returns, on the book's own series
    import datetime
    yr_close: Dict[int, float] = {}
    yr_open: Dict[int, float] = {}
    for b in bars:
        y = datetime.datetime.utcfromtimestamp(b.time).year
        yr_open.setdefault(y, b.open)
        yr_close[y] = b.close
    bh_ret = {y: (yr_close[y] / yr_open[y] - 1.0) for y in yr_close if y in yr_open}

    rows = []
    for hold in HOLDS:
        cfg = dict(frozen["params"])
        cfg["hold_bars"] = hold
        sim = pf.simulate(bars, years, prepped=prep, **cfg)
        tr = sim["trades"]
        if not tr:
            rows.append({"hold_bars": hold, "status": "NOT MEASURED -- no trades"})
            continue
        m = pf.metrics(tr)
        real = [t for t in tr if not t.get("carried")]
        mr = pf.metrics(real) if real else {}
        year_net: Dict[int, float] = {}
        for t in tr:
            year_net[t["year"]] = year_net.get(t["year"], 0.0) + t["pnl"]
        book = {y: year_net.get(y, 0.0) / 10000.0 for y in years}
        active = [book[y] - bh_ret.get(y, 0.0) for y in years if y in bh_ret]
        ir = (statistics.mean(active) / statistics.stdev(active)) if len(active) > 2 and statistics.stdev(active) else None
        held = 0
        have_times = True
        for t in tr:
            et, xt = t.get("entry_time"), t.get("exit_time")
            if et is None or xt is None:
                have_times = False
                break
            held += max(0, xt - et)
        rows.append({
            "hold_bars": hold, "status": "MEASURED",
            "trades": m.get("trades"),
            "gross_bps_per_rt": m.get("gross_bps_per_rt"),
            "realised_only_bps": mr.get("gross_bps_per_rt") if mr else None,
            "t_stat": m.get("t_stat"),
            "win_rate": m.get("win_rate"),
            "ir_vs_buy_and_hold": ir,
            "years_positive": None,
            "time_in_market_pct": (100.0 * held / span) if (have_times and span) else None,
            "net_at_venue_cost_usd": (m.get("turnover_usd") or 0) *
                                     ((mr.get("gross_bps_per_rt") or 0) - VENUE_COST_BPS) / 1e4
                                     if mr.get("gross_bps_per_rt") is not None else None,
        })

    measured = [r for r in rows if r["status"] == "MEASURED"]
    full = max(measured, key=lambda r: r["hold_bars"]) if measured else None
    material = 0.5 * (full["realised_only_bps"] or 0.0) if full else None
    ok = [r for r in measured
          if (full is None or r["hold_bars"] < full["hold_bars"])
          and (r["realised_only_bps"] or -1) > VENUE_COST_BPS
          and material is not None and (r["realised_only_bps"] or 0.0) >= material
          and (r["ir_vs_buy_and_hold"] or 0.0) >= 0.10]
    best_short = min(ok, key=lambda r: r["hold_bars"], default=None) if ok else None
    record = {
        "unit": "R14",
        "wave": "WAVE_PARAMS",
        "question": "does the frozen vector's edge survive a shorter hold, or is it time in market?",
        "declared_trials": TRIALS,
        "frozen_vector": frozen["params"],
        "varying_axis": "hold_bars only; every other parameter is the pre-registered value",
        "venue_cost_bps_used": VENUE_COST_BPS,
        "rows": rows,
        "materiality_bar_bps": material,
        "verdict": (
            "the edge survives at hold %d bars (%.2f bps realised-only, IR %.3f) -- the long hold is "
            "not what produces it" % (best_short["hold_bars"], best_short["realised_only_bps"],
                                      best_short["ir_vs_buy_and_hold"])
            if best_short else
            "NO shorter hold retains a material fraction (>= 50%% of the %.2f bps full-hold edge and "
            "IR >= 0.10). Every shorter hold falls to %.2f-%.2f bps with IR <= %.3f while remaining in "
            "the market %.0f-%.0f%% of the time. On this axis the edge IS time in market, which makes "
            "the book a trend-exposure position with a stop, not a session-break alpha"
            % (full["realised_only_bps"] if full else 0.0,
               min(r["realised_only_bps"] for r in measured),
               max(r["realised_only_bps"] for r in measured if r is not full),
               max((r["ir_vs_buy_and_hold"] or -9) for r in measured if r is not full),
               min(r["time_in_market_pct"] or 0 for r in measured),
               max(r["time_in_market_pct"] or 0 for r in measured))),
        "not_measured_rule": "None where a quantity cannot be computed; never 0",
    }

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)

    print("%6s %7s %11s %11s %8s %9s %9s %12s" % (
        "hold", "trades", "gross bps", "realised", "t", "IR vs BH", "time-in-mkt", "net@cost USD"))
    print("-" * 82)
    for r in rows:
        if r["status"] != "MEASURED":
            print("%6d %s" % (r["hold_bars"], r["status"]))
            continue
        f = lambda v, s="%.3f": (s % v) if isinstance(v, (int, float)) else "None"
        print("%6d %7s %11s %11s %8s %9s %9s %12s" % (
            r["hold_bars"], f(r["trades"], "%d"), f(r["gross_bps_per_rt"]), f(r["realised_only_bps"]),
            f(r["t_stat"], "%.2f"), f(r["ir_vs_buy_and_hold"]), f(r["time_in_market_pct"], "%.1f"),
            f(r["net_at_venue_cost_usd"], "%.0f")))
    print()
    print("declared trials for this axis:", TRIALS)
    print("verdict:", record["verdict"])
    if args.write:
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
