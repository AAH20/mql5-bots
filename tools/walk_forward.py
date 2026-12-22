#!/usr/bin/env python3
"""WAVE_PARAMS / R25 -- does an EVOLVING parameter set beat a frozen one, out of sample?

Every measurement so far is a static vector: one cell, chosen once, evaluated over the whole history.
"Evolving alpha" means the parameters move. This tests the only honest version of that: a walk-forward
that re-selects the cell on trailing data and trades the next block forward.

Two policies, identical data, identical grid, identical OOS window:

  STATIC   -- choose the best cell once from 1999-2001, then never change it.
  ADAPTIVE -- every 3 years, choose the best cell on the trailing 3 years and trade the next 3.

Both are measured on 2002-2026, which neither policy could have used to make its 2002 choice. If
ADAPTIVE beats STATIC, the parameters carry information over time. If it loses, re-selection is
chasing noise -- and the frozen vector is the correct answer.

GRID (declared before the run, 18 cells per instrument):
  open_hour {6, 8} x atr_mult {2, 5, 15} x hold_bars {48, 120, 480}

Each cell is simulated ONCE over the full history; the per-year returns are then sliced for every
selection window, so the walk-forward costs no extra re-runs and every policy sees identical fills.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/walk_forward.py [--write]
"""
from __future__ import annotations

import argparse
import importlib.util
import itertools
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
OUT = os.path.join(OUT_DIR, "R25_walk_forward.json")
R20 = os.path.join(OUT_DIR, "R20_cost_filtered_book.json")

COST_BPS = 0.178
OPEN_HOURS = (6, 8)
ATR_MULTS = (2, 5, 15)
HOLDS = (48, 120, 480)
FIRST_YEAR = 1999
SELECT_FROM = 2002          # first tradable year of the OOS window
BLOCK = 3                   # re-selection cadence, years
WARM = 3                    # trailing years used to choose


def _mod(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)                # type: ignore[union-attr]
    return m


def _stats(rets: List[float]) -> Dict[str, Any]:
    if len(rets) < 3:
        return {"years": len(rets)}
    eq, peak, mdd = 1.0, 1.0, 0.0
    for r in rets:
        eq *= (1.0 + r)
        peak = max(peak, eq)
        mdd = max(mdd, 1.0 - eq / peak)
    mu, sd = statistics.mean(rets), statistics.stdev(rets)
    return {"years": len(rets), "total_return_pct": (eq - 1.0) * 100.0,
            "cagr_pct": ((eq ** (1.0 / len(rets))) - 1.0) * 100.0 if eq > 0 else None,
            "vol_pct": sd * 100.0, "sharpe": (mu / sd) if sd else None,
            "max_drawdown_pct": mdd * 100.0}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)

    with open(R20) as fh:
        members = json.load(fh)["instruments_in_book"]

    ec = _mod("_ec", os.path.join(_HERE, "entry_controls.py"))
    pr = _mod("_pr", os.path.join(_HERE, "portable_replication.py"))
    pf = ec._pf()
    run = ec.run

    grid = list(itertools.product(OPEN_HOURS, ATR_MULTS, HOLDS))
    cell_rets: Dict[str, Dict[Tuple[int, int, int], Dict[int, float]]] = {}
    for sym in members:
        bars = pr.h1_bars(sym)
        prep = pf._prep(bars)
        sf = pr.make_sizing(sym)
        per_cell: Dict[Tuple[int, int, int], Dict[int, float]] = {}
        for (oh, am, hb) in grid:
            tr = run(pf, bars, prep, mode="real", sizing_fn=sf, compound=True,
                     cost_bps_round_trip=COST_BPS, open_hour=oh, session_hours=16,
                     range_bars=3, atr_mult=am, hold_bars=hb)
            by_year: Dict[int, float] = {}
            for t in tr:
                by_year[t["year"]] = by_year.get(t["year"], 0.0) + t["pnl"]
            eq = 10000.0
            rets: Dict[int, float] = {}
            for y in sorted(by_year):
                if eq <= 0:
                    break
                rets[y] = by_year[y] / eq
                eq += by_year[y]
            per_cell[(oh, am, hb)] = rets
        cell_rets[sym] = per_cell
        print("swept", sym, len(grid), "cells")

    def _cum(rets: Dict[int, float], a: int, b: int) -> float:
        c = 1.0
        for y in range(a, b + 1):
            c *= (1.0 + rets.get(y, 0.0))
        return c

    def _pick(sym: str, a: int, b: int):
        best, best_v = None, None
        for cell in grid:
            v = _cum(cell_rets[sym][cell], a, b)
            if best_v is None or v > best_v:
                best, best_v = cell, v
        return best

    last_year = max(max(r) for c in cell_rets.values() for r in c.values())
    policies: Dict[str, Dict[str, Dict[int, float]]] = {"static": {}, "adaptive": {}}
    chosen: Dict[str, Dict[str, Any]] = {"static": {}, "adaptive": {}}

    for sym in members:
        # STATIC: one choice from 1999-2001, held for the whole OOS window
        fixed = _pick(sym, FIRST_YEAR, SELECT_FROM - 1)
        chosen["static"][sym] = list(fixed)
        policies["static"][sym] = {y: cell_rets[sym][fixed].get(y, 0.0)
                                   for y in range(SELECT_FROM, last_year + 1)}
        # ADAPTIVE: re-select every BLOCK years on the trailing WARM years
        series: Dict[int, float] = {}
        log: List[Dict[str, Any]] = []
        y = SELECT_FROM
        while y <= last_year:
            cell = _pick(sym, y - WARM, y - 1)
            log.append({"from": y, "to": min(y + BLOCK - 1, last_year), "cell": list(cell)})
            for yy in range(y, min(y + BLOCK, last_year + 1)):
                series[yy] = cell_rets[sym][cell].get(yy, 0.0)
            y += BLOCK
        policies["adaptive"][sym] = series
        chosen["adaptive"][sym] = log

    out: Dict[str, Any] = {"unit": "R25", "wave": "WAVE_PARAMS",
                           "question": "does re-selecting parameters out of sample beat freezing them?",
                           "grid": {"open_hours": list(OPEN_HOURS), "atr_mults": list(ATR_MULTS),
                                    "hold_bars": list(HOLDS), "cells_per_instrument": len(grid)},
                           "policies": {}, "chosen": chosen,
                           "oos_window": [SELECT_FROM, last_year],
                           "cost_bps_round_trip": COST_BPS,
                           "note": "both policies see identical fills; the OOS window excludes the "
                                   "years each policy used to choose",
                           "not_measured_rule": "None where a quantity cannot be computed; never 0"}

    for name, per_sym in policies.items():
        years = sorted(set.intersection(*[set(s) for s in per_sym.values()]))
        book = [statistics.mean([per_sym[s][y] for s in members]) for y in years]
        out["policies"][name] = {"book": _stats(book),
                                 "instruments": {s: _stats([per_sym[s][y] for y in years])
                                                 for s in members}}
        # how often the adaptive choice actually changed
    changes = {}
    for sym in members:
        seq = [tuple(e["cell"]) for e in chosen["adaptive"][sym]]
        changes[sym] = {"blocks": len(seq), "distinct_cells": len(set(seq)),
                        "changed_blocks": sum(1 for i in range(1, len(seq)) if seq[i] != seq[i - 1])}
    out["adaptation_behaviour"] = changes

    a = out["policies"]["adaptive"]["book"]
    s = out["policies"]["static"]["book"]

    def _calmar(x):
        c, dd = x.get("cagr_pct"), x.get("max_drawdown_pct")
        return (c / dd) if (c is not None and dd) else None

    ca, cs = _calmar(a), _calmar(s)
    # Value added requires the whole picture to improve, not one metric: a Sharpe gain that comes
    # with a materially deeper drawdown or a lower Calmar is churn, not evolution.
    adds = ((a.get("sharpe") or 0) >= (s.get("sharpe") or 0) + 0.10
            and (cs is None or ca is None or ca >= cs * 0.95))
    out["policies"]["static"]["book"]["calmar"] = cs
    out["policies"]["adaptive"]["book"]["calmar"] = ca
    out["verdict"] = (
        "on %d-%d OOS ADAPTIVE earns Sharpe %s vs STATIC %s (Calmar %s vs %s, drawdown %s vs %s) -- %s"
        % (SELECT_FROM, last_year,
           ("%.2f" % a["sharpe"]) if a.get("sharpe") else "None",
           ("%.2f" % s["sharpe"]) if s.get("sharpe") else "None",
           ("%.2f" % ca) if ca is not None else "None",
           ("%.2f" % cs) if cs is not None else "None",
           ("%.2f%%" % a["max_drawdown_pct"]) if a.get("max_drawdown_pct") is not None else "None",
           ("%.2f%%" % s["max_drawdown_pct"]) if s.get("max_drawdown_pct") is not None else "None",
           "re-selection adds value" if adds else
           "re-selection does NOT add value; the frozen vector is correct"))

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(out, fh, indent=2, sort_keys=True)

    print()
    print("%-10s %6s %10s %10s %9s %9s" % ("policy", "years", "total %", "CAGR %", "Sharpe", "MaxDD %"))
    print("-" * 58)
    for name in ("static", "adaptive"):
        st = out["policies"][name]["book"]
        if not st.get("sharpe"):
            print("%-10s %s" % (name, st))
            continue
        print("%-10s %6d %10.1f %10.2f %9.2f %9.2f" % (
            name, st["years"], st["total_return_pct"], st["cagr_pct"] or 0.0,
            st["sharpe"], st["max_drawdown_pct"]))
    print()
    print("adaptation:", changes)
    print("verdict:", out["verdict"])
    if args.write:
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
