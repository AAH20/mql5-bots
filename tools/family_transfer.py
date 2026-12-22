#!/usr/bin/env python3
"""WAVE_PARAMS / R17 -- does the session-break FAMILY work anywhere, with its OWN parameters?

R16 showed the one frozen vector earns 2.87 bps (t 1.01) across six instruments it was not fitted to.
That has two very different readings and they are distinguishable:

  (a) the FAMILY is EURUSD-specific -- no parameterisation of it works elsewhere;
  (b) the MECHANISM is general but the VECTOR is EURUSD-tuned -- each instrument needs its own
      numbers, which is exactly what "evolving" means in practice.

This sweeps a small, declared grid on every instrument and reports the best cell with its
leave-one-out edge, its t-statistic, and the trial count it cost. A best cell that cannot clear the
Bonferroni bar for the cells searched is not evidence of an edge -- it is the maximum of noise.

GRID (declared before the run): open_hour {6, 8} x atr_mult {2, 5, 15} x hold_bars {48, 120, 480},
range_bars fixed at 3, session_hours at 16 => 18 cells per instrument.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/family_transfer.py [--write]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
import sys
from typing import Any, Dict, List, Optional

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for p in (os.path.join(_ROOT, "src"), _ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)

OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R17_family_transfer.json")
R6 = os.path.join(OUT_DIR, "R6_candidate_gate.json")

SYMBOLS = ["EURUSD", "GBPUSD", "USDCHF", "USDJPY", "GBPJPY", "XAUUSD", "US500"]
OPEN_HOURS = [6, 8]
ATR_MULTS = [2.0, 5.0, 15.0]
HOLDS = [48, 120, 480]
CELLS = len(OPEN_HOURS) * len(ATR_MULTS) * len(HOLDS)


def _mod(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)                # type: ignore[union-attr]
    return m


def bonferroni_z(n_trials: int, alpha: float = 0.05) -> Optional[float]:
    """Two-sided normal bar for `n_trials` independent tests at family-wise alpha."""
    if n_trials <= 1:
        return None
    p = alpha / n_trials
    # inverse normal CDF by bisection on erf
    lo, hi = 0.0, 10.0
    for _ in range(200):
        mid = (lo + hi) / 2.0
        cdf = 0.5 * (1.0 + math.erf(mid / math.sqrt(2.0)))
        if cdf < 1.0 - p / 2.0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)

    ec = _mod("_ec", os.path.join(_HERE, "entry_controls.py"))
    pr = _mod("_pr", os.path.join(_HERE, "portable_replication.py"))
    pf = ec._pf()
    run = ec.run

    with open(R6) as fh:
        frozen = json.load(fh)["candidate"]

    bar = bonferroni_z(CELLS)
    # the programme searched every instrument, so the honest family is every cell it ran
    pooled_bar = bonferroni_z(CELLS * len(SYMBOLS))
    usdjpy_map = None
    results: List[Dict[str, Any]] = []

    for sym in SYMBOLS:
        bars = pr.h1_bars(sym)
        if len(bars) < 5000:
            results.append({"symbol": sym, "status": "NOT MEASURED -- %d H1 bars" % len(bars)})
            continue
        if sym == "GBPJPY" and usdjpy_map is None:
            usdjpy_map = {b.time: b.close for b in pr.h1_bars("USDJPY")}
        prepped = pf._prep(bars)
        sf = pr.make_sizing(sym, usdjpy_map if sym == "GBPJPY" else None)
        cells = []
        for oh in OPEN_HOURS:
            for am in ATR_MULTS:
                for hb in HOLDS:
                    tr = run(pf, bars, prepped, mode="real", sizing_fn=sf,
                             open_hour=oh, session_hours=16, range_bars=3,
                             atr_mult=am, hold_bars=hb)
                    if not tr:
                        continue
                    m = pf.metrics(tr)
                    real = [t for t in tr if not t.get("carried")]
                    mr = pf.metrics(real) if real else {}
                    cells.append({
                        "open_hour": oh, "atr_mult": am, "hold_bars": hb,
                        "trades": m.get("trades"),
                        "gross_bps": m.get("gross_bps_per_rt"),
                        "realised_bps": mr.get("gross_bps_per_rt") if mr else None,
                        "loo_bps": m.get("loo_gross_bps_per_rt"),
                        "t_stat": m.get("t_stat"),
                    })
        measured = [c for c in cells if c["gross_bps"] is not None]
        if not measured:
            results.append({"symbol": sym, "status": "NOT MEASURED -- no cell produced trades"})
            continue
        best = max(measured, key=lambda c: c["gross_bps"])
        results.append({
            "symbol": sym, "status": "MEASURED", "cells_measured": len(measured),
            "best": best,
            "cells_positive": sum(1 for c in measured if c["gross_bps"] > 0),
            "best_clears_bonferroni": bool(best["t_stat"] is not None and bar is not None
                                           and abs(best["t_stat"]) >= bar),
            "best_clears_pooled_bar": bool(best["t_stat"] is not None and pooled_bar is not None
                                           and abs(best["t_stat"]) >= pooled_bar),
            "best_holds_up_loo": bool(best["loo_bps"] is not None and best["loo_bps"] > 0),
            "frozen_vector_on_this_symbol_bps": next(
                (c["gross_bps"] for c in measured
                 if c["open_hour"] == 6 and c["atr_mult"] == 15.0 and c["hold_bars"] == 480), None),
        })

    good = [r for r in results if r.get("status") == "MEASURED"
            and r["best_clears_bonferroni"] and r["best_holds_up_loo"]]
    record = {
        "unit": "R17",
        "wave": "WAVE_PARAMS",
        "question": "is the session-break family EURUSD-only, or does each instrument need its own vector?",
        "grid_declared_before_run": {"open_hour": OPEN_HOURS, "atr_mult": ATR_MULTS,
                                     "hold_bars": HOLDS, "range_bars": 3, "session_hours": 16},
        "cells_per_instrument": CELLS,
        "bonferroni_z_bar": bar,
        "bonferroni_z_bar_pooled_over_all_instruments": pooled_bar,
        "pooled_trials": CELLS * len(SYMBOLS),
        "clearing_the_pooled_bar": [r["symbol"] for r in results
                                    if r.get("status") == "MEASURED" and r.get("best_clears_pooled_bar")],
        "results": results,
        "instruments_clearing_the_bar": [r["symbol"] for r in good],
        "verdict": (
            "%d of %d instruments produce a best cell that clears the Bonferroni bar for %d trials "
            "AND survives leave-one-out: %s -- the family is general and the vector was EURUSD-tuned"
            % (len(good), len(results), CELLS, ", ".join(r["symbol"] for r in good))
            if good else
            "no instrument outside EURUSD produces a best cell that clears the Bonferroni bar for "
            "%d trials with a positive leave-one-out edge -- the best cells elsewhere are the "
            "maximum of noise" % CELLS),
        "not_measured_rule": "None where a cell cannot be computed; never 0",
    }

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)

    print("grid: %d cells/instrument; Bonferroni |t| bar = %.2f per instrument, %.2f pooled over %d\n"
          % (CELLS, bar or 0.0, pooled_bar or 0.0, CELLS * len(SYMBOLS)))
    print("%-8s %7s %9s %9s %8s %8s %10s %8s" % (
        "symbol", "cells", "best bps", "LOO bps", "t", "clears?", "frozen bps", "pos"))
    print("-" * 74)
    for r in results:
        if r.get("status") != "MEASURED":
            print("%-8s %s" % (r["symbol"], r["status"]))
            continue
        b = r["best"]
        f = lambda v, s="%.3f": (s % v) if isinstance(v, (int, float)) else "None"
        print("%-8s %7d %9s %9s %8s %8s %10s %8s" % (
            r["symbol"], r["cells_measured"], f(b["gross_bps"]), f(b["loo_bps"]),
            f(b["t_stat"], "%.2f"), "YES" if r["best_clears_bonferroni"] else "no",
            f(r["frozen_vector_on_this_symbol_bps"], "%.1f"),
            "%d/%d" % (r["cells_positive"], r["cells_measured"])))
    print()
    print("verdict:", record["verdict"])
    if args.write:
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
