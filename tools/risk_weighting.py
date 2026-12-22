#!/usr/bin/env python3
"""WAVE_PARAMS / R23 -- does inverse-volatility weighting beat equal weight?

The book's members have very different volatilities (USDCHF ~9.8% a year against EURUSD ~2.9%) at
broadly similar per-instrument Sharpe. Equal weight therefore gives the noisiest sleeve the same
capital as the steadiest one. Classic risk weighting -- inverse trailing volatility, rebalanced
monthly -- should raise the book's Sharpe if that imbalance is real.

NO LOOK-AHEAD: each month's weights use only the previous 12 monthly returns of each sleeve. The
first 12 months are equal-weighted because no trailing estimate exists yet, and that warm-up is
reported rather than hidden.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/risk_weighting.py [--write]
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
OUT = os.path.join(OUT_DIR, "R23_risk_weighting.json")
R17 = os.path.join(OUT_DIR, "R17_family_transfer.json")
R20 = os.path.join(OUT_DIR, "R20_cost_filtered_book.json")

START = 10000.0
COST_BPS = 0.178
LOOKBACK = 12
UTC = datetime.timezone.utc


def _mod(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)                # type: ignore[union-attr]
    return m


def _monthly_equity(trades: List[Dict[str, Any]]) -> Dict[str, float]:
    """month -> equity after every trade that exited in that month."""
    by_month: Dict[str, List[Tuple[int, float]]] = {}
    for t in trades:
        k = datetime.datetime.utcfromtimestamp(t["exit_time"]).strftime("%Y-%m")
        by_month.setdefault(k, []).append((t["exit_time"], t["pnl"]))
    eq = START
    out: Dict[str, float] = {}
    for k in sorted(by_month):
        for _, pnl in sorted(by_month[k]):
            eq += pnl
        out[k] = eq
    return out


def _stats(rets: List[float]) -> Dict[str, Any]:
    if len(rets) < 3:
        return {"months": len(rets)}
    eq, peak, mdd = 1.0, 1.0, 0.0
    for r in rets:
        eq *= (1.0 + r)
        peak = max(peak, eq)
        mdd = max(mdd, 1.0 - eq / peak)
    mu, sd = statistics.mean(rets), statistics.stdev(rets)
    return {"months": len(rets), "total_return_pct": (eq - 1.0) * 100.0,
            "cagr_pct": ((eq ** (12.0 / len(rets))) - 1.0) * 100.0 if eq > 0 else None,
            "vol_annual_pct": sd * (12 ** 0.5) * 100.0,
            "sharpe": (mu / sd) * (12 ** 0.5) if sd else None,
            "max_drawdown_pct": mdd * 100.0}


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

    curves: Dict[str, Dict[str, float]] = {}
    for sym in members:
        b = best[sym]
        bars = pr.h1_bars(sym)
        prep = pf._prep(bars)
        sf = pr.make_sizing(sym)
        tr = run(pf, bars, prep, mode="real", sizing_fn=sf, compound=True,
                 cost_bps_round_trip=COST_BPS, open_hour=b["open_hour"], session_hours=16,
                 range_bars=3, atr_mult=b["atr_mult"], hold_bars=b["hold_bars"])
        curves[sym] = _monthly_equity(tr)

    months = sorted(set.union(*[set(c) for c in curves.values()]))
    # per-sleeve monthly returns on months where the sleeve has a mark; carry-forward otherwise
    rets: Dict[str, Dict[str, float]] = {}
    for sym, c in curves.items():
        r: Dict[str, float] = {}
        prev = START
        for m in months:
            if m in c:
                r[m] = (c[m] / prev - 1.0) if prev > 0 else 0.0
                prev = c[m]
            else:
                r[m] = 0.0
        rets[sym] = r

    ew = [statistics.mean([rets[s][m] for s in members]) for m in months]

    iv = []
    warm = 0
    for i, m in enumerate(months):
        if i < LOOKBACK:
            iv.append(statistics.mean([rets[s][m] for s in members]))
            warm += 1
            continue
        vols = {}
        for s in members:
            hist = [rets[s][months[j]] for j in range(i - LOOKBACK, i)]
            vols[s] = statistics.stdev(hist) if len(hist) > 1 else 0.0
        inv = {s: (1.0 / v if v > 0 else 0.0) for s, v in vols.items()}
        tot = sum(inv.values())
        w = {s: (inv[s] / tot if tot else 1.0 / len(members)) for s in members}
        iv.append(sum(w[s] * rets[s][m] for s in members))

    record = {
        "unit": "R23",
        "wave": "WAVE_PARAMS",
        "question": "does inverse-trailing-volatility weighting beat equal weight?",
        "members": members,
        "lookback_months": LOOKBACK,
        "warmup_months_equal_weighted": warm,
        "window": [months[0], months[-1]] if months else None,
        "equal_weight": _stats(ew),
        "inverse_vol": _stats(iv),
        "no_look_ahead": "each month's weights use only the previous %d monthly returns" % LOOKBACK,
        "not_measured_rule": "None where a quantity cannot be computed; never 0",
    }
    a, b_ = record["equal_weight"], record["inverse_vol"]
    record["verdict"] = (
        "inverse-volatility weights %s the book's Sharpe (%s -> %s) with drawdown %s -> %s"
        % ("improve" if (b_.get("sharpe") or 0) > (a.get("sharpe") or 0) else "do not improve",
           ("%.2f" % a["sharpe"]) if a.get("sharpe") else "None",
           ("%.2f" % b_["sharpe"]) if b_.get("sharpe") else "None",
           ("%.2f%%" % a["max_drawdown_pct"]) if a.get("max_drawdown_pct") is not None else "None",
           ("%.2f%%" % b_["max_drawdown_pct"]) if b_.get("max_drawdown_pct") is not None else "None"))

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)

    print("%-14s %7s %12s %10s %9s %9s" % ("weighting", "months", "total %", "CAGR %", "Sharpe", "MaxDD %"))
    print("-" * 66)
    for label, st in (("equal", a), ("inverse-vol", b_)):
        if not st.get("sharpe"):
            print("%-14s %s" % (label, st))
            continue
        print("%-14s %7d %12.1f %10.2f %9.2f %9.2f" % (
            label, st["months"], st["total_return_pct"], st["cagr_pct"] or 0.0,
            st["sharpe"], st["max_drawdown_pct"]))
    print()
    print("window:", record["window"], "| warm-up months equal-weighted:", warm)
    print("verdict:", record["verdict"])
    if args.write:
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
