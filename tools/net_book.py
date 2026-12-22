#!/usr/bin/env python3
"""WAVE_PARAMS / R21 -- the investable book, NET of the venue's spread, split across its two halves.

R20 showed three instruments (EURUSD, GBPUSD, USDCHF) compounding to Sharpe 1.03 over 28 years.
Those returns were GROSS: the engine never charged the spread. This re-measures the identical book
with the venue's measured cost deducted inside the engine (0.178 bps per round trip = two legs x the
quoted 0.089), and splits the equity path into the two halves of the window.

The halves matter more than the total. The per-instrument cells were selected on the whole history,
so a book whose entire result sits in one half is a selection artefact wearing a three-decade span.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/net_book.py [--write]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import statistics
import sys
from typing import Any, Dict, List

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for p in (os.path.join(_ROOT, "src"), _ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)

OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R21_net_book.json")
R17 = os.path.join(OUT_DIR, "R17_family_transfer.json")
R20 = os.path.join(OUT_DIR, "R20_cost_filtered_book.json")
START = 10000.0
COST_BPS = 0.178          # two legs x the venue's quoted 0.089 bps
SPLIT = 2012              # H1 = ..2012, H2 = 2013..


def _mod(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)                # type: ignore[union-attr]
    return m


def _stats(rets: List[float], label: str) -> Dict[str, Any]:
    if len(rets) < 2:
        return {"label": label, "years": len(rets)}
    eq, peak, mdd = 1.0, 1.0, 0.0
    for r in rets:
        eq *= (1.0 + r)
        peak = max(peak, eq)
        mdd = max(mdd, 1.0 - eq / peak)
    mu, sd = statistics.mean(rets), statistics.stdev(rets)
    return {"label": label, "years": len(rets), "total_return_pct": (eq - 1.0) * 100.0,
            "cagr_pct": ((eq ** (1.0 / len(rets))) - 1.0) * 100.0 if eq > 0 else None,
            "vol_pct": sd * 100.0, "sharpe": (mu / sd) if sd else None,
            "max_drawdown_pct": mdd * 100.0}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)

    with open(R17) as fh:
        r17 = json.load(fh)
    best = {r["symbol"]: r["best"] for r in r17["results"] if r.get("status") == "MEASURED"}
    members = [s for s in json.load(open(R20))["instruments_in_book"] if s in best]

    ec = _mod("_ec", os.path.join(_HERE, "entry_controls.py"))
    pr = _mod("_pr", os.path.join(_HERE, "portable_replication.py"))
    pf = ec._pf()
    run = ec.run

    out: Dict[str, Any] = {"members": members, "cost_bps_round_trip": COST_BPS}
    per_cost: Dict[str, Dict[str, Dict[int, float]]] = {}
    for cost in (0.0, COST_BPS):
        series: Dict[str, Dict[int, float]] = {}
        for sym in members:
            b = best[sym]
            bars = pr.h1_bars(sym)
            prep = pf._prep(bars)
            sf = pr.make_sizing(sym)
            tr = run(pf, bars, prep, mode="real", sizing_fn=sf, compound=True,
                     cost_bps_round_trip=cost, open_hour=b["open_hour"], session_hours=16,
                     range_bars=3, atr_mult=b["atr_mult"], hold_bars=b["hold_bars"])
            year_net: Dict[int, float] = {}
            for t in tr:
                year_net[t["year"]] = year_net.get(t["year"], 0.0) + t["pnl"]
            eq = START
            rets: Dict[int, float] = {}
            for y in sorted(year_net):
                if eq <= 0:
                    break
                rets[y] = year_net[y] / eq
                eq += year_net[y]
            series[sym] = rets
        per_cost[str(cost)] = series

    for cost, series in per_cost.items():
        syms = [s for s in members if series.get(s)]
        common = sorted(set.intersection(*[set(series[s]) for s in syms])) if syms else []
        book = [statistics.mean([series[s][y] for s in syms]) for y in common] if common else []
        h1 = [r for y, r in zip(common, book) if y <= SPLIT]
        h2 = [r for y, r in zip(common, book) if y > SPLIT]
        label = "gross" if cost == "0.0" else "net"
        out[label] = {
            "instances": {s: _stats([series[s][y] for y in sorted(series[s])], s) for s in syms},
            "book_full": _stats(book, "full"),
            "book_h1": _stats(h1, "h1_1999_%d" % SPLIT),
            "book_h2": _stats(h2, "h2_%d_2026" % (SPLIT + 1)),
            "window": [common[0], common[-1]] if common else None,
        }

    n = out.get("net", {})
    g = out.get("gross", {})
    out["verdict"] = (
        "NET of the venue spread the book earns Sharpe %.2f over %d years (gross %.2f), with "
        "H1 Sharpe %.2f and H2 Sharpe %.2f"
        % (n["book_full"].get("sharpe") or 0.0, n["book_full"].get("years") or 0,
           g["book_full"].get("sharpe") or 0.0,
           n["book_h1"].get("sharpe") or 0.0, n["book_h2"].get("sharpe") or 0.0)
        if n.get("book_full", {}).get("sharpe") else
        "the net book could not be measured")
    out["caveat"] = ("cells were selected on the whole history; the halves are reported to show "
                     "whether the result is spread across the window or concentrated in one half")
    out["not_measured_rule"] = "None where a quantity cannot be computed; never 0"

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(out, fh, indent=2, sort_keys=True)

    for label in ("gross", "net"):
        d = out.get(label)
        if not d:
            continue
        print("== %s ==" % label.upper())
        for k in ("book_full", "book_h1", "book_h2"):
            s = d[k]
            if not s.get("sharpe"):
                print("  %-12s %s" % (k, s.get("years", 0)))
                continue
            print("  %-12s %2d yrs  total %8.1f%%  CAGR %5.2f%%  vol %5.2f%%  Sharpe %5.2f  MaxDD %5.2f%%"
                  % (k, s["years"], s["total_return_pct"], s["cagr_pct"] or 0.0, s["vol_pct"],
                     s["sharpe"], s["max_drawdown_pct"]))
    print()
    print("verdict:", out["verdict"])
    if args.write:
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
