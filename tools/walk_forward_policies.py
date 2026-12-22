#!/usr/bin/env python3
"""WAVE_EVOLVING_ALPHA / R65 -- does ANY declared adaptive walk-forward design beat the frozen vector?

R25 asked the question once: one adaptive policy (re-pick the best cell on the trailing 3 years,
re-select every 3 years, by cumulative return) against one frozen cell. Its verdict: ADAPTIVE
earned Sharpe 0.68 vs 0.65 but gave up return (153.4% -> 132.9%), nearly doubled max drawdown
(5.65% -> 10.63%) and halved Calmar (0.67 -> 0.32) -- re-selection did NOT add value. The frozen
vector was declared correct.

One design getting a negative is not the idea getting a negative. This rung declares FIVE more
adaptive designs IN ADVANCE, with the grid, the cost, the OOS window and the value-added rule
unchanged from R25, and reports every one of them, including any that lose:

  tr_b1_w3            re-select YEARLY (block 1) instead of every 3 years -- is the cadence the
                      problem?
  sharpe_b3_w3        select the cell by trailing annual Sharpe instead of cumulative return
  calmar_b3_w3        select the cell by trailing Calmar (geometric CAGR / max drawdown)
  hysteresis10_b3_w3  total-return selection, but switch only when the challenger beats the
                      incumbent's trailing value by >= 10% relative -- an anti-churn margin
  top3_b3_w3          hold the equal-weighted TOP 3 cells instead of one -- an ensemble

R25's adaptive policy is re-run as ``tr_b3_w3`` and R25's static baseline as ``static``. Both are
compared with the STORED R25 record and the comparison is recorded either way: the stored record
mismatches on the return/sharpe/drawdown fields because tools/entry_controls.py changed AFTER R25
was written, so this rung reports the drift (it does not edit R25) and takes the CURRENT tool's
static policy as its baseline. When the check passes it says so.

Everything is out-of-sample in the same sense as R25: each block's cell is chosen on TRAILING
years only, and the OOS window starts 2002, after the 1999-2001 window the static vector was
chosen on. Fills are identical across policies -- the 18-cell sweep runs ONCE per instrument and
every policy reads the same per-cell per-year returns.

No performance claim is made. A policy that "adds value" by the rule would be a first reading for
this design on 25 annual observations, under multiplicity (five new designs declared and counted),
not a certified edge: the record carries each variant's paired annual difference, its SE and t.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/walk_forward_policies.py [--write]
"""
from __future__ import annotations

import argparse
import importlib.util
import itertools
import json
import os
import statistics
import sys
from typing import Any, Dict, List, Optional, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for _p in (os.path.join(_ROOT, "src"), _ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R65_walk_forward_policies.json")
R25 = os.path.join(OUT_DIR, "R25_walk_forward.json")

UNIT = "R65"
WAVE = "EVOLVING_ALPHA"

#: R25's declared value-added rule, unchanged here: the Sharpe gain must reach 0.10 AND Calmar must
#: hold within 5% of the frozen baseline. One metric improving is not value added.
SHARPE_GAIN_MIN = 0.10
CALMAR_RETENTION_MIN = 0.95

HYSTERESIS_MARGIN = 0.10
TOP_K = 3

#: DECLARED BEFORE THE RUN. Order is the record's table order; static first as baseline.
POLICIES: Tuple[str, ...] = (
    "static",
    "tr_b3_w3",
    "tr_b1_w3",
    "sharpe_b3_w3",
    "calmar_b3_w3",
    "hysteresis10_b3_w3",
    "top3_b3_w3",
)
NEW_ADAPTIVE: Tuple[str, ...] = (
    "tr_b1_w3", "sharpe_b3_w3", "calmar_b3_w3", "hysteresis10_b3_w3", "top3_b3_w3",
)
POLICY_CONFIG: Dict[str, Dict[str, Any]] = {
    "tr_b3_w3": {"criterion": "total_return", "block": 3, "warm": 3, "mode": "argmax"},
    "tr_b1_w3": {"criterion": "total_return", "block": 1, "warm": 3, "mode": "argmax"},
    "sharpe_b3_w3": {"criterion": "sharpe", "block": 3, "warm": 3, "mode": "argmax"},
    "calmar_b3_w3": {"criterion": "calmar", "block": 3, "warm": 3, "mode": "argmax"},
    "hysteresis10_b3_w3": {"criterion": "total_return", "block": 3, "warm": 3, "mode": "hysteresis"},
    "top3_b3_w3": {"criterion": "total_return", "block": 3, "warm": 3, "mode": "top3"},
}
DESIGN_TEXT: Dict[str, str] = {
    "tr_b3_w3": "R25's adaptive policy, re-run as a reproduction check (block 3, warm 3, argmax cumulative return)",
    "tr_b1_w3": "re-select every year instead of every 3 years; same trailing 3-year window and criterion",
    "sharpe_b3_w3": "select the cell by trailing annual Sharpe (mean/sd of the window's yearly returns) instead of cumulative return",
    "calmar_b3_w3": "select the cell by trailing Calmar (geometric CAGR / max drawdown of the window) instead of cumulative return",
    "hysteresis10_b3_w3": "total-return selection but switch only when the challenger's trailing cumulative value is >= incumbent * 1.10; first block has no incumbent",
    "top3_b3_w3": "hold the equal-weighted top-3 cells by trailing cumulative return instead of the single best cell",
}


def _mod(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)                # type: ignore[union-attr]
    return m


def _max_drawdown(rets: List[float]) -> Optional[float]:
    eq, peak, mdd = 1.0, 1.0, 0.0
    for r in rets:
        eq *= (1.0 + r)
        peak = max(peak, eq)
        if peak > 0:
            mdd = max(mdd, 1.0 - eq / peak)
    return mdd


def _score(rets: List[float], criterion: str) -> Optional[float]:
    """The selection criterion on a trailing window of annual returns. None = not computable."""
    n = len(rets)
    if n == 0:
        return None
    cum = 1.0
    for r in rets:
        cum *= (1.0 + r)
    if criterion == "total_return":
        return cum
    if criterion == "sharpe":
        if n < 2:
            return None
        sd = statistics.stdev(rets)
        if sd == 0:
            return None
        return statistics.mean(rets) / sd
    if criterion == "calmar":
        if cum <= 0:
            return None
        mdd = _max_drawdown(rets)
        if not mdd:
            return None
        cagr = cum ** (1.0 / n) - 1.0
        return cagr / mdd
    raise ValueError("unknown criterion %r" % (criterion,))


def _window(cell: Dict[int, float], a: int, b: int) -> List[float]:
    return [float(cell.get(y, 0.0)) for y in range(a, b + 1)]


def _rank(cells: Dict[Tuple[int, int, int], Dict[int, float]], grid: List[Tuple[int, int, int]],
          a: int, b: int, criterion: str) -> List[Tuple[Tuple[int, int, int], Optional[float]]]:
    scored = [(cell, _score(_window(cells[cell], a, b), criterion)) for cell in grid]
    # None sorts last; ties keep the declared grid order (Python's sort is stable)
    scored.sort(key=lambda t: (t[1] is None, -(t[1] if t[1] is not None else 0.0)))
    return scored


def _beats(challenger: Optional[float], incumbent: Optional[float]) -> bool:
    """Hysteresis: a switch needs the challenger to clear the incumbent by the declared margin."""
    if incumbent is None:
        return challenger is not None
    if challenger is None:
        return False
    if incumbent > 0:
        return challenger >= incumbent * (1.0 + HYSTERESIS_MARGIN)
    return challenger > incumbent


def _policy_series(name: str, cells: Dict[Tuple[int, int, int], Dict[int, float]],
                   grid: List[Tuple[int, int, int]], last_year: int
                   ) -> Tuple[Dict[int, float], List[Dict[str, Any]]]:
    """Yearly OOS returns for one policy on one instrument, and the block log."""
    if name == "static":
        ranked = _rank(cells, grid, 1999, 2001, "total_return")
        cell = ranked[0][0]
        series = {y: float(cells[cell].get(y, 0.0))
                  for y in range(2002, last_year + 1)}
        return series, [{"from": 2002, "to": last_year, "cells": [list(cell)]}]

    cfg = POLICY_CONFIG[name]
    criterion, block, warm, mode = cfg["criterion"], cfg["block"], cfg["warm"], cfg["mode"]
    series: Dict[int, float] = {}
    log: List[Dict[str, Any]] = []
    incumbent = None
    y = 2002
    while y <= last_year:
        a, b = y - warm, y - 1
        ranked = _rank(cells, grid, a, b, criterion)
        if mode == "argmax":
            chosen = [ranked[0][0]]
        elif mode == "top3":
            chosen = [c for c, _v in ranked[:TOP_K]]
        elif mode == "hysteresis":
            challenger, chal_val = ranked[0]
            if incumbent is None:
                incumbent = challenger
            elif challenger != incumbent:
                inc_val = _score(_window(cells[incumbent], a, b), criterion)
                if _beats(chal_val, inc_val):
                    incumbent = challenger
            chosen = [incumbent]
        else:
            raise ValueError("unknown mode %r" % (mode,))
        end = min(y + block - 1, last_year)
        for yy in range(y, end + 1):
            if mode == "top3":
                series[yy] = sum(float(cells[c].get(yy, 0.0)) for c in chosen) / len(chosen)
            else:
                series[yy] = float(cells[chosen[0]].get(yy, 0.0))
        log.append({"from": y, "to": end, "cells": [list(c) for c in chosen]})
        y += block
    return series, log


def _calmar(stats: Dict[str, Any]) -> Optional[float]:
    c, dd = stats.get("cagr_pct"), stats.get("max_drawdown_pct")
    if c is None or not dd:
        return None
    return c / dd


def _sweep(members: List[str], wf: Any) -> Dict[str, Dict[Tuple[int, int, int], Dict[int, float]]]:
    ec = _mod("_ec", os.path.join(_HERE, "entry_controls.py"))
    pr = _mod("_pr", os.path.join(_HERE, "portable_replication.py"))
    pf = ec._pf()
    run = ec.run
    grid = list(itertools.product(wf.OPEN_HOURS, wf.ATR_MULTS, wf.HOLDS))
    cell_rets: Dict[str, Dict[Tuple[int, int, int], Dict[int, float]]] = {}
    for sym in members:
        bars = pr.h1_bars(sym)
        prep = pf._prep(bars)
        sf = pr.make_sizing(sym)
        per_cell: Dict[Tuple[int, int, int], Dict[int, float]] = {}
        for (oh, am, hb) in grid:
            tr = run(pf, bars, prep, mode="real", sizing_fn=sf, compound=True,
                     cost_bps_round_trip=wf.COST_BPS, open_hour=oh, session_hours=16,
                     range_bars=3, atr_mult=am, hold_bars=hb)
            by_year: Dict[int, float] = {}
            for t in tr:
                by_year[t["year"]] = by_year.get(t["year"], 0.0) + t["pnl"]
            eq = 10000.0
            rets: Dict[int, float] = {}
            for yy in sorted(by_year):
                if eq <= 0:
                    break
                rets[yy] = by_year[yy] / eq
                eq += by_year[yy]
            per_cell[(oh, am, hb)] = rets
        cell_rets[sym] = per_cell
        print("swept", sym, len(grid), "cells")
    return cell_rets


def _paired_diff(a: Dict[int, float], s: Dict[int, float], years: List[int]) -> Dict[str, Any]:
    diff = [a.get(y, 0.0) - s.get(y, 0.0) for y in years]
    n = len(diff)
    if n < 2:
        return {"n": n, "mean": None, "se": None, "t": None}
    mu = statistics.mean(diff)
    se = statistics.stdev(diff) / (n ** 0.5)
    return {"n": n, "mean": mu, "se": se, "t": (mu / se) if se else None}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--record", default=R25, help="R25 record to reproduce against")
    args = ap.parse_args(argv)

    wf = _mod("_wf", os.path.join(_HERE, "walk_forward.py"))
    with open(R20_FILE) as fh:
        members = json.load(fh)["instruments_in_book"]
    with open(args.record) as fh:
        r25 = json.load(fh)

    grid = list(itertools.product(wf.OPEN_HOURS, wf.ATR_MULTS, wf.HOLDS))
    cell_rets = _sweep(members, wf)
    last_year = max(max(r) for c in cell_rets.values() for r in c.values())

    out: Dict[str, Any] = {
        "unit": UNIT, "wave": WAVE,
        "question": "does ANY declared adaptive walk-forward policy design add value against the frozen vector?",
        "declared": {
            "policies": list(POLICIES),
            "new_adaptive_variants": list(NEW_ADAPTIVE),
            "designs": dict(DESIGN_TEXT),
            "value_added_rule": ("sharpe >= static sharpe + %.2f AND calmar >= %.2f * static calmar "
                                 "(R25's rule, unchanged)" % (SHARPE_GAIN_MIN, CALMAR_RETENTION_MIN)),
            "hysteresis_margin": HYSTERESIS_MARGIN,
            "top_k": TOP_K,
            "note": ("the five new designs and the two reproduction policies were fixed before the "
                     "sweep was run; all are reported including any that lose"),
        },
        "grid": {"open_hours": list(wf.OPEN_HOURS), "atr_mults": list(wf.ATR_MULTS),
                 "hold_bars": list(wf.HOLDS), "cells_per_instrument": len(grid)},
        "oos_window": [wf.SELECT_FROM, last_year],
        "cost_bps_round_trip": wf.COST_BPS,
        "policies": {}, "comparisons": {},
        "not_measured_rule": "None where a quantity cannot be computed; never 0",
        "no_performance_claim": ("a policy passing the value-added rule is one first reading on 25 "
                                 "annual returns under a declared 5-design multiplicity; the paired "
                                 "annual difference and its SE are recorded beside it and no edge "
                                 "is certified"),
    }

    books: Dict[str, Dict[int, float]] = {}
    for name in POLICIES:
        per_sym = {}
        logs = {}
        for sym in members:
            series, log = _policy_series(name, cell_rets[sym], grid, last_year)
            per_sym[sym] = series
            logs[sym] = log
        years = sorted(set.intersection(*[set(s) for s in per_sym.values()]))
        book = [statistics.mean([per_sym[s].get(y, 0.0) for s in members]) for y in years]
        books[name] = dict(zip(years, book))
        stats = wf._stats(book)
        stats["calmar"] = _calmar(stats)
        inst = {}
        for s in members:
            st = wf._stats([per_sym[s].get(y, 0.0) for y in years])
            st["calmar"] = _calmar(st)
            inst[s] = st
        behaviour = {}
        for sym in members:
            seq = [tuple(tuple(c) for c in e["cells"]) for e in logs[sym]]
            behaviour[sym] = {
                "blocks": len(seq), "distinct_choices": len(set(seq)),
                "changed_blocks": sum(1 for i in range(1, len(seq)) if seq[i] != seq[i - 1]),
            }
        out["policies"][name] = {
            "what_changed": DESIGN_TEXT.get(name, "frozen vector: best cell on 1999-2001 by cumulative return"),
            "book": stats, "instruments": inst, "adaptation_behaviour": behaviour,
            "chosen": {sym: logs[sym] for sym in members},
        }

    # --- reproduction check against the STORED R25 record (reported, never silently reconciled) --
    s_book = out["policies"]["static"]["book"]
    a_book = out["policies"]["tr_b3_w3"]["book"]
    mism: List[Dict[str, Any]] = []
    checked: List[str] = []
    for key, mine, theirs in (("static", s_book, r25["policies"]["static"]["book"]),
                              ("tr_b3_w3", a_book, r25["policies"]["adaptive"]["book"])):
        for field in ("years", "total_return_pct", "cagr_pct", "vol_pct", "sharpe",
                      "max_drawdown_pct", "calmar"):
            mv, tv = mine.get(field), theirs.get(field)
            checked.append("%s.%s" % (key, field))
            same = (mv is None and tv is None) or (
                mv is not None and tv is not None
                and abs(float(mv) - float(tv)) <= 1e-9 * max(1.0, abs(float(tv))))
            if not same:
                mism.append({"field": "%s.%s" % (key, field), "now": mv, "stored_R25": tv})
    out["reproduction"] = {
        "stored_record": os.path.relpath(args.record, _ROOT).replace(os.sep, "/"),
        "fields_checked": checked,
        "match": not mism,
        "mismatches": mism,
        "diagnosis": (
            "the stored R25 numbers are NOT reproduced by the current tool chain. "
            "tools/entry_controls.py was modified at 06:34 on 2026-10-23, after R25 was written at "
            "04:11, and the rebuilt walk-forward therefore runs on a moved cell sweep. This record "
            "does not edit R25; it reports the drift and takes its own baseline from the CURRENT "
            "tool's static policy."
            if mism else
            "static and tr_b3_w3 (R25's adaptive policy) reproduce the stored R25 record exactly"),
    }

    # --- comparisons against static ----------------------------------------------------------
    for name in NEW_ADAPTIVE:
        a, s = out["policies"][name]["book"], s_book
        sh_delta = (a["sharpe"] - s["sharpe"]) if (a.get("sharpe") is not None and s.get("sharpe") is not None) else None
        cal_ratio = (a["calmar"] / s["calmar"]) if (a.get("calmar") is not None and s.get("calmar")) else None
        adds = bool(sh_delta is not None and cal_ratio is not None
                    and sh_delta >= SHARPE_GAIN_MIN and cal_ratio >= CALMAR_RETENTION_MIN)
        years = sorted(books["static"])
        out_book = out["policies"][name]["book"]
        out["comparisons"][name] = {
            "sharpe": a.get("sharpe"), "static_sharpe": s.get("sharpe"), "sharpe_delta": sh_delta,
            "calmar": a.get("calmar"), "static_calmar": s.get("calmar"), "calmar_ratio": cal_ratio,
            "cagr_delta": (a["cagr_pct"] - s["cagr_pct"]) if (a.get("cagr_pct") is not None and s.get("cagr_pct") is not None) else None,
            "total_return_delta_pct": a["total_return_pct"] - s["total_return_pct"],
            "max_drawdown_delta_pct": a["max_drawdown_pct"] - s["max_drawdown_pct"],
            "paired_annual_difference": _paired_diff(books[name], books["static"], years),
            "adds_value_by_the_rule": adds,
            "book_years": out_book.get("years"),
        }

    added = [n for n in NEW_ADAPTIVE if out["comparisons"][n]["adds_value_by_the_rule"]]
    best = max(NEW_ADAPTIVE, key=lambda n: (out["policies"][n]["book"].get("sharpe") or -1e9))
    b = out["policies"][best]["book"]
    out["verdict"] = (
        "on %d-%d OOS, %d of %d new declared adaptive designs add value against the frozen vector "
        "(static Sharpe %.2f, Calmar %.2f): %s. Best new design: %s -- Sharpe %.2f, Calmar %.2f, "
        "max drawdown %.2f%%"
        % (wf.SELECT_FROM, last_year, len(added), len(NEW_ADAPTIVE),
           s_book["sharpe"] or float("nan"), s_book["calmar"] or float("nan"),
           (", ".join(added) if added else "none"),
           best, b.get("sharpe") or float("nan"), b.get("calmar") or float("nan"),
           b.get("max_drawdown_pct") or float("nan")))
    out["n_trials_declared"] = {"new_adaptive_designs": len(NEW_ADAPTIVE),
                                "reproduction_policies": 2, "cells_per_instrument": len(grid),
                                "instruments": len(members)}

    print()
    print("%-22s %8s %10s %9s %9s %9s" % ("policy", "Sharpe", "total %", "MaxDD %", "Calmar", "adds?"))
    print("-" * 76)
    for name in POLICIES:
        st = out["policies"][name]["book"]
        adds = out["comparisons"].get(name, {}).get("adds_value_by_the_rule")
        print("%-22s %8.2f %10.1f %9.2f %9.2f %9s"
              % (name, st["sharpe"], st["total_return_pct"], st["max_drawdown_pct"],
                 st["calmar"], ("-" if name == "static" else ("YES" if adds else "no"))))
    print()
    print("verdict:", out["verdict"])
    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(out, fh, indent=2, sort_keys=True)
        print("wrote", OUT)
    return 0


R20_FILE = os.path.join(OUT_DIR, "R20_cost_filtered_book.json")

if __name__ == "__main__":
    raise SystemExit(main())
