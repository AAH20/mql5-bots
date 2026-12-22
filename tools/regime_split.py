#!/usr/bin/env python3
"""WAVE_PARAMS / R24 -- is the edge regime-dependent? The last structural question.

Everything measured so far is an average over 28 years. A session-break rule that only pays in calm
markets is a fair-weather strategy, and an average hides that. This buckets every trade by the
volatility regime at its entry -- the entry bar's ATR against its own trailing 250-bar distribution,
so the classification uses no future information -- and reports the edge in each tercile.

A strategy that is positive in all three terciles is robust to the regime it is trading in. One that
earns everything in the calm tercile is a short-volatility position wearing a breakout entry.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/regime_split.py [--write]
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
OUT = os.path.join(OUT_DIR, "R24_regime_split.json")
R17 = os.path.join(OUT_DIR, "R17_family_transfer.json")
R20 = os.path.join(OUT_DIR, "R20_cost_filtered_book.json")
COST_BPS = 0.178
PCT_WINDOW = 250
TERCILE = ("calm", "normal", "stressed")


def _mod(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)                # type: ignore[union-attr]
    return m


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

    per: Dict[str, Any] = {}
    pooled: Dict[str, List[float]] = {t: [] for t in TERCILE}
    for sym in members:
        b = best[sym]
        bars = pr.h1_bars(sym)
        prep = pf._prep(bars)
        by_time, times, idx, atr = prep
        sf = pr.make_sizing(sym)
        tr = run(pf, bars, prep, mode="real", sizing_fn=sf, compound=True,
                 cost_bps_round_trip=COST_BPS, open_hour=b["open_hour"], session_hours=16,
                 range_bars=3, atr_mult=b["atr_mult"], hold_bars=b["hold_bars"])

        buckets: Dict[str, List[float]] = {t: [] for t in TERCILE}
        unclassified = 0
        for t in tr:
            et = t["entry_time"]
            i = idx.get(et)
            a = atr.get(et)
            if i is None or a is None or i < PCT_WINDOW:
                unclassified += 1
                continue
            hist = [atr[times[j]] for j in range(i - PCT_WINDOW, i)]
            hist = [h for h in hist if h is not None]
            if len(hist) < 50:
                unclassified += 1
                continue
            pct = sum(1 for h in hist if h <= a) / float(len(hist))
            k = 0 if pct < 1 / 3 else (1 if pct < 2 / 3 else 2)
            buckets[TERCILE[k]].append(t["pnl"])
            pooled[TERCILE[k]].append(t["pnl"])

        notional = sum(t["lots"] * t.get("unit", pf.CONTRACT) * t["entry_price"] for t in tr if True)
        per[sym] = {
            "unclassified": unclassified,
            "buckets": {
                k: {"trades": len(v), "net_usd": sum(v),
                    "mean_usd": (statistics.mean(v) if v else None),
                    "positive": (sum(v) > 0) if v else None}
                for k, v in buckets.items()
            },
        }

    pooled_stats = {
        k: {"trades": len(v), "net_usd": sum(v),
            "mean_usd": (statistics.mean(v) if v else None),
            "share_of_trades_pct": None}
        for k, v in pooled.items()
    }
    tot = sum(s["trades"] for s in pooled_stats.values())
    for k in pooled_stats:
        pooled_stats[k]["share_of_trades_pct"] = (100.0 * pooled_stats[k]["trades"] / tot) if tot else None

    pos = [k for k in TERCILE if (pooled_stats[k]["net_usd"] or 0) > 0]
    record = {
        "unit": "R24",
        "wave": "WAVE_PARAMS",
        "question": "is the book's edge stable across volatility regimes, or concentrated in calm ones?",
        "regime_definition": "entry bar's ATR(14) percentile against its own trailing %d bars; "
                             "terciles calm/normal/stressed; no future information" % PCT_WINDOW,
        "cost_bps_round_trip": COST_BPS,
        "per_instrument": per,
        "pooled": pooled_stats,
        "verdict": (
            "the edge is POSITIVE in %d of 3 regimes (%s) -- %s"
            % (len(pos), ", ".join("%s %+.0f USD" % (k, pooled_stats[k]["net_usd"]) for k in TERCILE),
               "regime-robust" if len(pos) == 3 else "REGIME-DEPENDENT"),
        ),
        "not_measured_rule": "None where a quantity cannot be computed; never 0",
    }

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)

    print("regime  = ATR percentile of the entry bar vs its own trailing %d bars" % PCT_WINDOW)
    print("%-10s %8s %10s %14s %12s" % ("regime", "trades", "share %", "net USD", "mean USD"))
    print("-" * 58)
    for k in TERCILE:
        s = pooled_stats[k]
        print("%-10s %8d %10.1f %14.0f %12s" % (
            k, s["trades"], s["share_of_trades_pct"] or 0.0, s["net_usd"],
            ("%.2f" % s["mean_usd"]) if s["mean_usd"] is not None else "None"))
    print()
    for sym in members:
        d = per[sym]["buckets"]
        print("%-8s " % sym + "  ".join(
            "%s %+7.0f" % (k, d[k]["net_usd"]) for k in TERCILE))
    print()
    print("verdict:", record["verdict"])
    if args.write:
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
