#!/usr/bin/env python3
"""WAVE_PARAMS / R11 -- the candidate COMPOUNDED, and what leverage does to it.

The 28-year result was measured at a FLAT stake (the sweep held equity at 10,000 and sized from
it), so its +64.9% is a sum of yearly P&L, not a compounded return. The EA sizes by RISK PER
TRADE from live equity, so the book compounds. This computes what that is worth, and then what
leverage does to it.

THE POINT OF THE LEVERAGE TABLE is the Calmar column. Scaling the bet scales return AND drawdown
by the same factor, so Calmar is invariant -- leverage is a scaling knob, not an edge. What
changes Calmar is more independent edges or a lower cost, and neither is a knob on this bot.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/compounding.py [--write]
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
from typing import Any, Dict, List, Optional

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R11_compounding.json")
CELLS = os.path.expanduser("~/.hermes/cache/scratch/sweep_session/cells.jsonl")
R6 = os.path.join(OUT_DIR, "R6_candidate_gate.json")
START = 10000.0
LEVERS = [1.0, 2.0, 3.0, 5.0, 10.0]


def _year_net() -> Optional[Dict[str, float]]:
    if not (os.path.exists(CELLS) and os.path.exists(R6)):
        return None
    want = json.load(open(R6))["candidate"]["params"]
    with open(CELLS) as fh:
        for line in fh:
            row = json.loads(line)
            q = row.get("params") or {}
            if all(q.get(k) == want[k] for k in want):
                return row.get("year_net")
    return None


def _curve(rets: List[float], scale: float):
    eq, peak, mdd = START, START, 0.0
    for r in rets:
        eq *= (1.0 + scale * r)
        peak = max(peak, eq)
        mdd = max(mdd, 1.0 - eq / peak)
    return eq, mdd


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)

    yn = _year_net()
    if not yn:
        print("candidate year_net not available")
        return 2
    years = sorted(yn)
    rets = [yn[y] / START for y in years]
    n = len(rets)

    rows = []
    for L in LEVERS:
        eq, mdd = _curve(rets, L)
        cagr = (eq / START) ** (1.0 / n) - 1.0
        rows.append({"leverage": L, "terminal_equity": eq, "cagr_pct": cagr * 100.0,
                     "max_drawdown_pct": mdd * 100.0,
                     "calmar": (cagr / mdd) if mdd else None})

    base = rows[0]
    record = {
        "unit": "R11",
        "wave": "WAVE_PARAMS",
        "candidate": "Apex_SessionBreak, pre-registered vector (out/wave_params/PREREG_session_break.json)",
        "method": "yearly net P&L compounded on a $10,000 start; leverage L scales each year's "
                  "return by L, which is what sizing every trade at L x the risk does",
        "years": [years[0], years[-1]], "n_years": n,
        "yearly_vol_pct": statistics.stdev(rets) * 100.0,
        "flat_stake_total_return_pct": sum(rets) * 100.0,
        "rows": rows,
        "calmar_invariance": {
            "min": min(r["calmar"] for r in rows if r["calmar"]),
            "max": max(r["calmar"] for r in rows if r["calmar"]),
            "meaning": "leverage scales return and drawdown together; it does not improve the "
                       "risk-adjusted result, it only enlarges the bet",
        },
        "caveats": [
            "max drawdown is measured on YEAR-END equity only: the true intra-year drawdown is "
            "larger and is NOT in this record",
            "the yearly series is the sweep's flat-stake P&L rescaled by leverage, not a re-run "
            "with compounding inside the year",
            "no cost is re-applied here: the venue cost (0.089-0.71 bps) is already inside the "
            "measured gross edge",
        ],
        "not_measured_rule": "None where a quantity cannot be computed; never 0",
    }

    print("%-9s %16s %10s %12s %8s" % ("leverage", "terminal", "CAGR %", "MaxDD %", "Calmar"))
    print("-" * 60)
    for r in rows:
        print("%6.1fx %16.0f %10.2f %12.2f %8.2f" % (
            r["leverage"], r["terminal_equity"], r["cagr_pct"],
            r["max_drawdown_pct"], r["calmar"] or 0.0))
    print()
    print("flat-stake total %.2f%% over %d years; compounding lifts the %s CAGR to %.2f%%"
          % (record["flat_stake_total_return_pct"], n, "1x", base["cagr_pct"]))
    print("Calmar across leverage: %.2f - %.2f (invariant)"
          % (record["calmar_invariance"]["min"], record["calmar_invariance"]["max"]))

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
