#!/usr/bin/env python3
"""WAVE_PARAMS / R19 -- is the "best cell" a boundary, or an optimum?

R17 found that all seven instruments' best cells sit at hold_bars = 480, the MAXIMUM of the declared
grid. That is the tell the audit rules warn about: when the winning cells sit on the boundary of the
hold axis, the ranking is measuring exposure, not signal. A real optimum is INTERIOR -- extending the
axis past it makes the answer worse.

This re-sweeps the hold axis well past the old maximum on the two instruments that cleared the
family-wide bar, holding every other parameter at that instrument's R17 best. If the edge keeps
rising toward the new maximum, R17's ranking was the grid boundary and the "seed" is exposure.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/hold_boundary.py [--write]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
from typing import Any, Dict, List

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for p in (os.path.join(_ROOT, "src"), _ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)

OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R19_hold_boundary.json")
R17 = os.path.join(OUT_DIR, "R17_family_transfer.json")

HOLDS = [120, 240, 480, 960, 1920]
TARGETS = ["EURUSD", "USDCHF", "USDJPY"]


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

    ec = _mod("_ec", os.path.join(_HERE, "entry_controls.py"))
    pr = _mod("_pr", os.path.join(_HERE, "portable_replication.py"))
    pf = ec._pf()
    run = ec.run

    usdjpy_map = None
    out: List[Dict[str, Any]] = []
    for sym in TARGETS:
        if sym not in best:
            out.append({"symbol": sym, "status": "NOT MEASURED -- no R17 best"})
            continue
        b = best[sym]
        bars = pr.h1_bars(sym)
        if len(bars) < 5000:
            out.append({"symbol": sym, "status": "NOT MEASURED -- %d bars" % len(bars)})
            continue
        if sym == "GBPJPY" and usdjpy_map is None:
            usdjpy_map = {x.time: x.close for x in pr.h1_bars("USDJPY")}
        prepped = pf._prep(bars)
        sf = pr.make_sizing(sym, usdjpy_map if sym == "GBPJPY" else None)
        rows = []
        for hb in HOLDS:
            tr = run(pf, bars, prepped, mode="real", sizing_fn=sf,
                     open_hour=b["open_hour"], session_hours=16, range_bars=3,
                     atr_mult=b["atr_mult"], hold_bars=hb)
            if not tr:
                rows.append({"hold_bars": hb, "gross_bps": None})
                continue
            m = pf.metrics(tr)
            real = [t for t in tr if not t.get("carried")]
            mr = pf.metrics(real) if real else {}
            rows.append({"hold_bars": hb, "trades": m.get("trades"),
                         "gross_bps": m.get("gross_bps_per_rt"),
                         "realised_bps": mr.get("gross_bps_per_rt") if mr else None,
                         "loo_bps": m.get("loo_gross_bps_per_rt"),
                         "t_stat": m.get("t_stat")})
        vals = [(r["hold_bars"], r["gross_bps"]) for r in rows if r.get("gross_bps") is not None]
        peak = max(vals, key=lambda x: x[1]) if vals else None
        at_top = bool(peak and peak[0] == max(HOLDS))
        out.append({
            "symbol": sym, "status": "MEASURED",
            "fixed": {"open_hour": b["open_hour"], "atr_mult": b["atr_mult"], "range_bars": 3},
            "rows": rows, "peak_hold": peak[0] if peak else None,
            "peak_bps": peak[1] if peak else None,
            "peak_at_new_maximum": at_top,
        })

    measured = [r for r in out if r.get("status") == "MEASURED"]
    boundary = [r["symbol"] for r in measured if r["peak_at_new_maximum"]]
    record = {
        "unit": "R19",
        "wave": "WAVE_PARAMS",
        "question": "is R17's best hold a boundary or an interior optimum?",
        "holds_swept": HOLDS,
        "note": "R17's grid topped out at hold_bars = 480; every one of the seven best cells sat there",
        "results": out,
        "verdict": (
            "BOUNDARY, NOT OPTIMUM: on %s the edge peaks at the NEW maximum (%d bars), so the hold "
            "axis is measuring exposure and R17's ranking was the edge of the grid"
            % (", ".join(boundary), max(HOLDS)) if boundary else
            "INTERIOR OPTIMUM: the peak does not sit at the new maximum, so the hold axis has a real "
            "best value rather than being monotone in exposure"),
        "not_measured_rule": "None where a cell cannot be computed; never 0",
    }

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)

    for r in out:
        if r.get("status") != "MEASURED":
            print("%-7s %s" % (r["symbol"], r["status"]))
            continue
        print("%-7s fixed open %d atr %g" % (r["symbol"], r["fixed"]["open_hour"], r["fixed"]["atr_mult"]))
        for row in r["rows"]:
            f = lambda v, s="%.3f": (s % v) if isinstance(v, (int, float)) else "None"
            print("   hold %4d  trades %5s  gross %9s  realised %9s  LOO %9s  t %6s" % (
                row["hold_bars"], f(row.get("trades"), "%d"), f(row.get("gross_bps")),
                f(row.get("realised_bps")), f(row.get("loo_bps")), f(row.get("t_stat"), "%.2f")))
        print("   peak hold %s (%s bps) at new maximum: %s\n" % (
            r["peak_hold"], f(r["peak_bps"]), r["peak_at_new_maximum"]))
    print("verdict:", record["verdict"])
    if args.write:
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
