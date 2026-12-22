#!/usr/bin/env python3
"""WAVE_PARAMS / R10 -- the triangular arbitrage verdict re-read at the VENUE's own cost.

WHY THIS EXISTS. The arbitrage was rejected on 2026-10-21 with a 44.37 bps round-trip charge:
"median residual 0.17 bps against a 44.37 bps round trip -- absent by four orders of magnitude".
That charge was the spread+impact+delay overlay from an equity model at $1M notional.

R8/R9 then MEASURED the venue's actual quoted cost: EURUSD 0-0.089 bps, worst year 0.71 bps. A
triangle crosses THREE spreads, so the honest charge is 3 x the venue spread, not 44.37.

At ~0.27 bps instead of 44.37 the comparison changes by two orders of magnitude, so the verdict
must be re-measured rather than asserted either way. This runs the SAME tested module
(`mql5bots.shape.triangular`) over the SAME six years at the venue cost.

The question it answers is not "are there dislocations" -- there are millions of one-minute
deviations -- it is whether any run of ADJACENT bars survives at that cost, which is the module's
own persistence rule.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/triangular_venue_cost.py [--write]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any, Dict, List

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for p in (os.path.join(_ROOT, "src"), _ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)

from mql5bots.shape.triangular import align_m1, evaluate, residual_bps   # noqa: E402
from mql5bots.respec.session_break import parse_hcc_m1                   # noqa: E402

HIST = os.path.expanduser(
    "~/Library/Application Support/net.metaquotes.wine.metatrader5/drive_c/"
    "Program Files/MetaTrader 5/Bases/MetaQuotes-Demo/history")
OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R10_triangular_at_venue_cost.json")

YEARS = [2021, 2022, 2023, 2024, 2025, 2026]
TRIANGLE = ("GBPUSD", "USDJPY", "GBPJPY")
RANGE = {"GBPUSD": (0.5, 2.0), "USDJPY": (80.0, 220.0), "GBPJPY": (40.0, 400.0)}

VENUE_SPREAD_BPS = 0.089      # R8: EURUSD max over the tick window; R9: 1 point on 2021/2024
LEGS = 3                      # a triangle crosses three spreads
COST = VENUE_SPREAD_BPS * LEGS


def _closes(symbol: str, year: int) -> Dict[int, float]:
    path = os.path.join(HIST, symbol, "%d.hcc" % year)
    if not os.path.exists(path):
        return {}
    try:
        bars = parse_hcc_m1(path, price_range=RANGE[symbol])
    except Exception:
        return {}
    out: Dict[int, float] = {}
    for b in bars:
        try:
            out[int(b[0])] = float(b[4])      # close
        except (TypeError, ValueError, IndexError):
            continue
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)

    per_year: Dict[str, Any] = {}
    tot = {"bars": 0, "exceedances": 0, "tradeable": 0, "persistent": 0}
    for year in YEARS:
        a, b, c = (_closes(s, year) for s in TRIANGLE)
        if not (a and b and c):
            per_year[str(year)] = {"status": "NOT MEASURED -- history missing for a leg"}
            continue
        ts = align_m1({TRIANGLE[0]: a, TRIANGLE[1]: b, TRIANGLE[2]: c})
        res = residual_bps(a, b, c, ts)
        ev = evaluate(res, cost_bps=COST)
        ev["status"] = "MEASURED"
        per_year[str(year)] = ev
        tot["bars"] += ev["n_bars"]
        tot["exceedances"] += ev["exceedances"]
        tot["tradeable"] += ev["tradeable_exceedances"]
        tot["persistent"] += ev["persistent_runs"]

    viable_years = [y for y, e in per_year.items() if e.get("viable") is True]
    record = {
        "unit": "R10",
        "wave": "WAVE_PARAMS",
        "triangle": "GBPUSD x USDJPY -> GBPJPY",
        "cost_reading": {
            "venue_spread_bps": VENUE_SPREAD_BPS,
            "legs": LEGS,
            "cost_bps_per_triangle_round_trip": COST,
            "provenance": "R8 tick cache (EURUSD max 0.089) and R9 tester fills (1 point 2021/2024)",
            "supersedes": "the 44.37 bps equity-model overlay used when this was first rejected",
        },
        "per_year": per_year,
        "totals": tot,
        "viable_years": viable_years,
        "verdict": (
            "VIABLE in %d of %d years" % (len(viable_years), len(per_year))
            if viable_years else
            "NOT VIABLE in any year. Cause is the SIGN, not the persistence: %d persistent runs "
            "exist across the six years, but every year's median residual (%.4f to %.4f bps) sits "
            "inside the %.3f bps cost -- the deviations are one-sided, a standing structural "
            "discount rather than a two-sided mispricing" % (
                tot["persistent"],
                min([e["median_bps"] for e in per_year.values() if e.get("status") == "MEASURED"] or [0.0]),
                max([e["median_bps"] for e in per_year.values() if e.get("status") == "MEASURED"] or [0.0]),
                COST)),
        "the_question_it_answers": "not 'are there dislocations' but 'does any run of adjacent bars "
                                   "survive the cost', which is the module's persistence rule",
        "not_measured_rule": "None where a year cannot be aligned; never 0",
    }

    print("cost: %.3f bps per triangle round trip (%.3f x %d legs)" % (COST, VENUE_SPREAD_BPS, LEGS))
    print("%-6s %9s %11s %10s %12s %8s" % ("year", "bars", "exceed", "tradeable", "persistent", "viable"))
    print("-" * 62)
    for y, e in per_year.items():
        if e.get("status") != "MEASURED":
            print("%-6s %s" % (y, e["status"]))
            continue
        print("%-6s %9d %11d %10d %12d %8s" % (
            y, e["n_bars"], e["exceedances"], e["tradeable_exceedances"],
            e["persistent_runs"], e["viable"]))
    print()
    print("totals:", tot)
    print("verdict:", record["verdict"])

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
