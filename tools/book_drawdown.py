#!/usr/bin/env python3
"""WAVE_PARAMS / R22 -- the book's TRUE drawdown and monthly Sharpe.

R21 reported a 2.02% maximum drawdown and a Sharpe of 1.01, both computed on YEARLY equity marks.
A yearly mark cannot see an intra-year drawdown, and 28 annual observations is a very coarse base for
a Sharpe. This measures the same book on the trade-resolution equity path:

  * max drawdown peak-to-trough on the merged curve (not on year ends);
  * the longest underwater period;
  * monthly returns from the merged path, and the Sharpe computed from them;
  * the worst month and the share of months positive.

METHOD. Each instrument is run independently on 10,000 with equity feedback, then its trade P&L is
scaled by 1/3 (equal weight on a 30,000 book) and merged by exit time into ONE curve. This is a
buy-and-hold-of-three-books construction: no rebalancing between the sleeves is modelled, which
slightly overstates the winner's weight late in the sample and is stated rather than corrected.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/book_drawdown.py [--write]
"""
from __future__ import annotations

import argparse
import datetime
import importlib.util
import json
import os
import statistics
import sys
from typing import Any, Dict, List, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for p in (os.path.join(_ROOT, "src"), _ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)

OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R22_book_drawdown.json")
R17 = os.path.join(OUT_DIR, "R17_family_transfer.json")
R20 = os.path.join(OUT_DIR, "R20_cost_filtered_book.json")

START = 10000.0
COST_BPS = 0.178
UTC = datetime.timezone.utc


def _mod(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)                # type: ignore[union-attr]
    return m


def _dd(curve: List[Tuple[int, float]]) -> Dict[str, Any]:
    peak = curve[0][1]
    peak_t = curve[0][0]
    worst = 0.0
    worst_span = (peak_t, peak_t)
    for t, eq in curve:
        if eq > peak:
            peak, peak_t = eq, t
        dd = 1.0 - eq / peak if peak > 0 else 1.0
        if dd > worst:
            worst, worst_span = dd, (peak_t, t)
    return {"max_drawdown_pct": worst * 100.0,
            "peak_at": worst_span[0], "trough_at": worst_span[1],
            "underwater_days": (worst_span[1] - worst_span[0]) / 86400.0}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)

    with open(R17) as fh:
        r17 = json.load(fh)
    best = {r["symbol"]: r["best"] for r in r17["results"] if r.get("status") == "MEASURED"}
    with open(R20) as fh:
        members = [s for s in json.load(fh)["instruments_in_book"] if s in best]

    ec = _mod("_ec", os.path.join(_HERE, "entry_controls.py"))
    pr = _mod("_pr", os.path.join(_HERE, "portable_replication.py"))
    pf = ec._pf()
    run = ec.run

    w = 1.0 / len(members)
    merged: List[Tuple[int, float]] = []
    per_sym: Dict[str, Any] = {}
    for sym in members:
        b = best[sym]
        bars = pr.h1_bars(sym)
        prep = pf._prep(bars)
        sf = pr.make_sizing(sym)
        tr = run(pf, bars, prep, mode="real", sizing_fn=sf, compound=True,
                 cost_bps_round_trip=COST_BPS, open_hour=b["open_hour"], session_hours=16,
                 range_bars=3, atr_mult=b["atr_mult"], hold_bars=b["hold_bars"])
        for t in tr:
            merged.append((t["exit_time"], t["pnl"] * w))
        per_sym[sym] = {"trades": len(tr), "weight": w}

    merged.sort(key=lambda x: x[0])
    curve: List[Tuple[int, float]] = [(merged[0][0], START)] if merged else []
    eq = START
    for t, pnl in merged:
        eq += pnl
        curve.append((t, eq))

    d = _dd(curve)

    # monthly marks
    monthly: Dict[str, float] = {}
    for t, e in curve:
        monthly[datetime.datetime.utcfromtimestamp(t).strftime("%Y-%m")] = e
    keys = sorted(monthly)
    rets: List[float] = []
    for i in range(1, len(keys)):
        prev, cur = monthly[keys[i - 1]], monthly[keys[i]]
        if prev > 0:
            rets.append(cur / prev - 1.0)
    mu, sd = (statistics.mean(rets), statistics.stdev(rets)) if len(rets) > 2 else (None, None)
    sharpe_m = (mu / sd) * (12 ** 0.5) if (mu is not None and sd) else None

    twins = [k for k in ("peak_at", "trough_at") if k in d]
    for k in twins:
        d[k] = datetime.datetime.utcfromtimestamp(d[k]).strftime("%Y-%m-%d")

    record = {
        "unit": "R22",
        "wave": "WAVE_PARAMS",
        "question": "what is the book's drawdown on the TRADE path, not on year ends?",
        "members": per_sym,
        "cost_bps_round_trip": COST_BPS,
        "construction": "each instrument on 10,000 with equity feedback, scaled 1/3, merged by exit "
                        "time into one curve; no inter-sleeve rebalancing",
        "drawdown": d,
        "monthly": {
            "n_months": len(rets),
            "mean_pct": (mu * 100.0) if mu is not None else None,
            "sd_pct": (sd * 100.0) if sd is not None else None,
            "annualised_sharpe": sharpe_m,
            "months_positive": sum(1 for r in rets if r > 0),
            "worst_month_pct": (min(rets) * 100.0) if rets else None,
            "best_month_pct": (max(rets) * 100.0) if rets else None,
        },
        "final_equity": curve[-1][1] if curve else None,
        "total_return_pct": ((curve[-1][1] / START) - 1.0) * 100.0 if curve else None,
        "caveat": "trade-resolution drawdown is path-dependent on exit ordering within the same "
                  "hour; ties are broken by list order",
        "not_measured_rule": "None where a quantity cannot be computed; never 0",
    }
    rd, rm = record["drawdown"], record["monthly"]
    record["verdict"] = (
        "on the trade path the book draws down %.2f%% (%s to %s, %.0f days) -- the yearly figure of "
        "2.02%% understated it by %.1fx -- with a monthly Sharpe of %s over %d months"
        % (rd["max_drawdown_pct"], rd["peak_at"], rd["trough_at"], rd["underwater_days"],
           (rd["max_drawdown_pct"] / 2.02) if rd["max_drawdown_pct"] else 0.0,
           ("%.2f" % sharpe_m) if sharpe_m is not None else "None", rm["n_months"]))

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)

    print("members:", {s: per_sym[s] for s in per_sym})
    print("trades merged:", len(merged))
    print("final equity %.0f  total %.1f%%" % (record["final_equity"] or 0.0,
                                               record["total_return_pct"] or 0.0))
    print("MAX DRAWDOWN (trade path): %.2f%%  %s -> %s  (%.0f days underwater)" % (
        rd["max_drawdown_pct"], rd["peak_at"], rd["trough_at"], rd["underwater_days"]))
    print("monthly: n=%d  mean %.3f%%  sd %.3f%%  annualised Sharpe %s  positive %d/%d  worst %.2f%%" % (
        rm["n_months"], rm["mean_pct"] or 0.0, rm["sd_pct"] or 0.0,
        ("%.2f" % sharpe_m) if sharpe_m is not None else "None",
        rm["months_positive"], rm["n_months"], rm["worst_month_pct"] or 0.0))
    print()
    print("verdict:", record["verdict"])
    if args.write:
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
