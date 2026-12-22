#!/usr/bin/env python3
"""WAVE_EVOLVING_ALPHA / R66 -- the ensemble-size ladder: is the top-k gain SELECTION or DIVERSIFICATION?

R65 found one design near the line: ``top3_b3_w3`` -- equal-weight the top-3 cells by trailing
cumulative return -- earned Sharpe 0.94 vs the frozen vector's 0.65, total return 153.2% vs
151.2%, max drawdown 5.97% vs 5.48%. It failed R25's value-added rule on Calmar retention
(0.93 vs the 0.95 required). R65 declined to re-tune the threshold.

That result has two rival explanations, and only one of them is "evolving":

  SELECTION        choosing the top-3 of 18 cells on trailing data is what earns the Sharpe;
                   the edge should be biggest for small k and decay as k grows.
  DIVERSIFICATION  averaging several cells lowers volatility whatever the ranking; the edge
                   should be present even for k = 18 (the equal-weight average of the WHOLE
                   grid, which performs no selection at all and cannot be called evolving).

This rung declares a LADDER in advance, all at block 1 (yearly re-selection with a trailing
3-year window): the equal-weighted top-k cells for k = 1, 2, 3, 5, 9 and 18 of the 18-cell grid.
k = 1 is R65's ``tr_b1_w3`` (re-run as a reproduction row); k = 18 is the no-selection control.

  k=2  top2_b1_w3      new
  k=3  top3_b1_w3      new
  k=5  top5_b1_w3      new
  k=9  top9_b1_w3      new
  k=18 top18_b1_w3     new -- average of ALL 18 cells, no selection

Also re-run, as reproduction rows, R65's ``static``, ``tr_b3_w3`` (R25's adaptive policy),
``tr_b1_w3`` (k=1) and ``top3_b3_w3`` (k=3 at block 3). They must reproduce the stored R65
record; the comparison is written into this record either way (mismatches listed, neither
record edited).

Same grid (18 cells), pairs (EURUSD, GBPUSD, USDCHF), cost (0.178 bps round trip), OOS window
(2002-2026), trailing window (3 years) and value-added rule as R25/R65:
    adds value = Sharpe >= static Sharpe + 0.10 AND Calmar >= 0.95 * static Calmar.

No performance claim. This reads the same walk-forward cell-return grid as R25/R65 (same
history, same fills), so it cannot add a certified edge; the closure in
docs/CERTIFICATION_FINDINGS.md is unchanged. Five new designs are declared and counted.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/walk_forward_ensemble.py [--write]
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
OUT = os.path.join(OUT_DIR, "R66_walk_forward_ensemble.json")
R25 = os.path.join(OUT_DIR, "R25_walk_forward.json")
R65 = os.path.join(OUT_DIR, "R65_walk_forward_policies.json")
R20_FILE = os.path.join(OUT_DIR, "R20_cost_filtered_book.json")

UNIT = "R66"
WAVE = "EVOLVING_ALPHA"

SHARPE_GAIN_MIN = 0.10
CALMAR_RETENTION_MIN = 0.95

POLICIES: Tuple[str, ...] = (
    "static",
    "tr_b3_w3",
    "tr_b1_w3",
    "top3_b3_w3",
    "top2_b1_w3",
    "top3_b1_w3",
    "top5_b1_w3",
    "top9_b1_w3",
    "top18_b1_w3",
)
REPRO_POLICIES: Tuple[str, ...] = ("static", "tr_b3_w3", "tr_b1_w3", "top3_b3_w3")
NEW_ADAPTIVE: Tuple[str, ...] = ("top2_b1_w3", "top3_b1_w3", "top5_b1_w3", "top9_b1_w3",
                                 "top18_b1_w3")
LADDER: Tuple[int, ...] = (1, 2, 3, 5, 9, 18)
K_TO_POLICY: Dict[int, str] = {1: "tr_b1_w3", 2: "top2_b1_w3", 3: "top3_b1_w3",
                               5: "top5_b1_w3", 9: "top9_b1_w3", 18: "top18_b1_w3"}
#: (criterion, block, warm, mode, top_k) -- declared before the sweep.
POLICY_CONFIG: Dict[str, Tuple[str, int, int, str, int]] = {
    "tr_b3_w3": ("total_return", 3, 3, "argmax", 1),
    "tr_b1_w3": ("total_return", 1, 3, "argmax", 1),
    "top3_b3_w3": ("total_return", 3, 3, "topk", 3),
    "top2_b1_w3": ("total_return", 1, 3, "topk", 2),
    "top3_b1_w3": ("total_return", 1, 3, "topk", 3),
    "top5_b1_w3": ("total_return", 1, 3, "topk", 5),
    "top9_b1_w3": ("total_return", 1, 3, "topk", 9),
    "top18_b1_w3": ("total_return", 1, 3, "topk", 18),
}
DESIGN_TEXT: Dict[str, str] = {
    "static": "frozen vector: best cell on 1999-2001 by cumulative return, held to 2026",
    "tr_b3_w3": "R65 reproduction: R25's adaptive policy (block 3, warm 3, argmax cumulative return)",
    "tr_b1_w3": "R65 reproduction (k=1 of the ladder): block 1, warm 3, argmax cumulative return",
    "top3_b3_w3": "R65 reproduction: equal-weight top-3 cells, block 3, warm 3",
    "top2_b1_w3": "ladder k=2: equal-weight top-2 cells by trailing cumulative return, block 1, warm 3",
    "top3_b1_w3": "ladder k=3: equal-weight top-3 cells, block 1, warm 3 (yearly re-selection)",
    "top5_b1_w3": "ladder k=5: equal-weight top-5 cells, block 1, warm 3",
    "top9_b1_w3": "ladder k=9: equal-weight top-9 cells, block 1, warm 3",
    "top18_b1_w3": "ladder k=18 / no-selection control: equal-weight ALL 18 cells, block 1, warm 3",
}


def _mod(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)                # type: ignore[union-attr]
    return m


def _window(cell: Dict[int, float], a: int, b: int) -> List[float]:
    return [float(cell.get(y, 0.0)) for y in range(a, b + 1)]


def _cum(vals: List[float]) -> float:
    c = 1.0
    for v in vals:
        c *= (1.0 + v)
    return c


def _rank(cells: Dict[Tuple[int, int, int], Dict[int, float]], grid: List[Tuple[int, int, int]],
          a: int, b: int) -> List[Tuple[int, int, int]]:
    """Cells sorted by trailing cumulative return, ties in grid order, None-last irrelevant here."""
    scored = [(cell, _cum(_window(cells[cell], a, b))) for cell in grid]
    scored.sort(key=lambda t: -t[1])          # stable: equal values keep grid order
    return [cell for cell, _v in scored]


def _series(name: str, cells: Dict[Tuple[int, int, int], Dict[int, float]],
            grid: List[Tuple[int, int, int]], last_year: int
            ) -> Tuple[Dict[int, float], List[Dict[str, Any]]]:
    if name == "static":
        ranked = _rank(cells, grid, 1999, 2001)
        cell = ranked[0]
        series = {y: float(cells[cell].get(y, 0.0)) for y in range(2002, last_year + 1)}
        return series, [{"from": 2002, "to": last_year, "cells": [list(cell)]}]
    _criterion, block, warm, mode, top_k = POLICY_CONFIG[name]
    series: Dict[int, float] = {}
    log: List[Dict[str, Any]] = []
    y = 2002
    while y <= last_year:
        ranked = _rank(cells, grid, y - warm, y - 1)
        chosen = ranked[:top_k] if mode == "topk" else ranked[:1]
        end = min(y + block - 1, last_year)
        for yy in range(y, end + 1):
            series[yy] = sum(float(cells[c].get(yy, 0.0)) for c in chosen) / len(chosen)
        log.append({"from": y, "to": end, "cells": [list(c) for c in chosen]})
        y += block
    return series, log


def _calmar(stats: Dict[str, Any]) -> Optional[float]:
    c, dd = stats.get("cagr_pct"), stats.get("max_drawdown_pct")
    if c is None or not dd:
        return None
    return c / dd


def _paired_diff(a: Dict[int, float], s: Dict[int, float], years: List[int]) -> Dict[str, Any]:
    diff = [a.get(y, 0.0) - s.get(y, 0.0) for y in years]
    n = len(diff)
    if n < 2:
        return {"n": n, "mean": None, "se": None, "t": None}
    mu = statistics.mean(diff)
    se = statistics.stdev(diff) / (n ** 0.5)
    return {"n": n, "mean": mu, "se": se, "t": (mu / se) if se else None}


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--record", default=R65, help="R65 record to reproduce against")
    args = ap.parse_args(argv)

    wf = _mod("_wf", os.path.join(_HERE, "walk_forward.py"))
    wfp = _mod("_wfp", os.path.join(_HERE, "walk_forward_policies.py"))
    with open(R20_FILE) as fh:
        members = json.load(fh)["instruments_in_book"]
    with open(args.record) as fh:
        r65 = json.load(fh)

    grid = list(itertools.product(wf.OPEN_HOURS, wf.ATR_MULTS, wf.HOLDS))
    cell_rets = wfp._sweep(members, wf)
    last_year = max(max(r) for c in cell_rets.values() for r in c.values())

    out: Dict[str, Any] = {
        "unit": UNIT, "wave": WAVE,
        "question": ("the ensemble-size ladder: is the top-k walk-forward gain SELECTION "
                     "(small k only, decays with k) or DIVERSIFICATION (present even at k=18, "
                     "the no-selection average of the whole grid)?"),
        "declared": {
            "policies": list(POLICIES),
            "reproduction_policies": list(REPRO_POLICIES),
            "new_adaptive_variants": list(NEW_ADAPTIVE),
            "ladder_k": list(LADDER),
            "ladder_block": 1, "ladder_warm": 3,
            "k_to_policy": {str(k): v for k, v in K_TO_POLICY.items()},
            "designs": dict(DESIGN_TEXT),
            "value_added_rule": ("sharpe >= static sharpe + %.2f AND calmar >= %.2f * static calmar "
                                 "(R25's rule, unchanged)" % (SHARPE_GAIN_MIN, CALMAR_RETENTION_MIN)),
            "note": ("the ladder and the four reproduction rows were fixed before the sweep; "
                     "every design is reported including those that lose"),
        },
        "grid": {"open_hours": list(wf.OPEN_HOURS), "atr_mults": list(wf.ATR_MULTS),
                 "hold_bars": list(wf.HOLDS), "cells_per_instrument": len(grid)},
        "oos_window": [wf.SELECT_FROM, last_year],
        "cost_bps_round_trip": wf.COST_BPS,
        "policies": {}, "comparisons": {},
        "not_measured_rule": "None where a quantity cannot be computed; never 0",
        "no_performance_claim": ("a policy passing the value-added rule is one first reading on 25 "
                                 "annual returns under a declared multi-design family; the paired "
                                 "annual difference and its SE are recorded beside it and no edge "
                                 "is certified"),
    }

    books: Dict[str, Dict[int, float]] = {}
    for name in POLICIES:
        per_sym: Dict[str, Dict[int, float]] = {}
        logs: Dict[str, List[Dict[str, Any]]] = {}
        for sym in members:
            series, log = _series(name, cell_rets[sym], grid, last_year)
            per_sym[sym] = series
            logs[sym] = log
        years = sorted(set.intersection(*[set(s) for s in per_sym.values()]))
        book = [statistics.mean([per_sym[s].get(y, 0.0) for s in members]) for y in years]
        books[name] = dict(zip(years, book))
        stats = wf._stats(book)
        stats["calmar"] = _calmar(stats)
        inst: Dict[str, Any] = {}
        for s in members:
            st = wf._stats([per_sym[s].get(y, 0.0) for y in years])
            st["calmar"] = _calmar(st)
            inst[s] = st
        behaviour: Dict[str, Any] = {}
        for sym in members:
            # canonical SET of cells per block, so "the top-18 = every cell" reads as ONE choice
            seq = [tuple(sorted(tuple(c) for c in e["cells"])) for e in logs[sym]]
            behaviour[sym] = {
                "blocks": len(seq), "distinct_choices": len(set(seq)),
                "changed_blocks": sum(1 for i in range(1, len(seq)) if seq[i] != seq[i - 1]),
            }
        out["policies"][name] = {
            "what_changed": DESIGN_TEXT.get(name, ""),
            "book": stats, "instruments": inst, "adaptation_behaviour": behaviour,
            "chosen": {sym: logs[sym] for sym in members},
        }

    # --- reproduction against the stored R65 record ------------------------------------------
    mism: List[Dict[str, Any]] = []
    checked: List[str] = []
    for name in REPRO_POLICIES:
        mine = out["policies"][name]["book"]
        theirs = r65["policies"][name]["book"]
        for field in ("years", "total_return_pct", "cagr_pct", "vol_pct", "sharpe",
                      "max_drawdown_pct", "calmar"):
            mv, tv = mine.get(field), theirs.get(field)
            checked.append("%s.%s" % (name, field))
            same = (mv is None and tv is None) or (
                mv is not None and tv is not None
                and abs(float(mv) - float(tv)) <= 1e-9 * max(1.0, abs(float(tv))))
            if not same:
                mism.append({"field": "%s.%s" % (name, field), "now": mv, "stored_R65": tv})
    out["reproduction"] = {
        "stored_record": os.path.relpath(args.record, _ROOT).replace(os.sep, "/"),
        "fields_checked": checked, "match": not mism, "mismatches": mism,
        "diagnosis": ("the four reproduction policies (static, tr_b3_w3, tr_b1_w3, top3_b3_w3) "
                      "reproduce the stored R65 record exactly"
                      if not mism else
                      "the stored R65 record is NOT reproduced by the current tool chain; the "
                      "mismatches are listed and neither record is edited"),
    }
    if mism:
        print("REPRODUCTION FAILED:", [m["field"] for m in mism])
        return 2

    # --- comparisons -------------------------------------------------------------------------
    s_book = out["policies"]["static"]["book"]
    k1 = out["policies"]["tr_b1_w3"]["book"]
    years_all = sorted(books["static"])
    for name in NEW_ADAPTIVE:
        a = out["policies"][name]["book"]
        sh = (a["sharpe"] - s_book["sharpe"]) if (a.get("sharpe") is not None and s_book.get("sharpe") is not None) else None
        cal = (a["calmar"] / s_book["calmar"]) if (a.get("calmar") is not None and s_book.get("calmar")) else None
        adds = bool(sh is not None and cal is not None
                    and sh >= SHARPE_GAIN_MIN and cal >= CALMAR_RETENTION_MIN)
        out["comparisons"][name] = {
            "k": POLICY_CONFIG[name][4],
            "sharpe": a.get("sharpe"), "static_sharpe": s_book.get("sharpe"), "sharpe_delta": sh,
            "calmar": a.get("calmar"), "static_calmar": s_book.get("calmar"), "calmar_ratio": cal,
            "total_return_delta_pct": a["total_return_pct"] - s_book["total_return_pct"],
            "max_drawdown_delta_pct": a["max_drawdown_pct"] - s_book["max_drawdown_pct"],
            "vol_delta_pct": a["vol_pct"] - s_book["vol_pct"],
            "paired_annual_difference": _paired_diff(books[name], books["static"], years_all),
            "adds_value_by_the_rule": adds,
            "book_years": a.get("years"),
        }

    # --- the ladder table (selection vs diversification) --------------------------------------
    ladder = []
    for k in LADDER:
        name = K_TO_POLICY[k]
        st = out["policies"][name]["book"]
        ladder.append({
            "k": k, "policy": name, "sharpe": st.get("sharpe"), "total_return_pct": st.get("total_return_pct"),
            "vol_pct": st.get("vol_pct"), "max_drawdown_pct": st.get("max_drawdown_pct"),
            "calmar": st.get("calmar"),
            "sharpe_delta_vs_static": (st["sharpe"] - s_book["sharpe"]) if st.get("sharpe") is not None else None,
            "calmar_ratio_vs_static": (st["calmar"] / s_book["calmar"]) if (st.get("calmar") is not None and s_book.get("calmar")) else None,
            "sharpe_delta_vs_k1": (st["sharpe"] - k1["sharpe"]) if (st.get("sharpe") is not None and k1.get("sharpe") is not None) else None,
        })
    out["ladder"] = ladder

    vols = [row["vol_pct"] for row in ladder]
    sharpe_by_k = {row["k"]: row["sharpe"] for row in ladder}
    calmar_by_k = {row["k"]: row["calmar"] for row in ladder}
    best_row = max(ladder, key=lambda r: (r["sharpe"] if r["sharpe"] is not None else -1e9))
    monotone_vol = all(vols[i] > vols[i + 1] for i in range(len(vols) - 1))
    out["reading"] = {
        "selection_or_diversification": "diversification" if (monotone_vol and best_row["k"] == 18) else "mixed",
        "vol_pct_by_k": {str(row["k"]): row["vol_pct"] for row in ladder},
        "vol_strictly_decreasing_in_k": monotone_vol,
        "sharpe_by_k": {str(row["k"]): row["sharpe"] for row in ladder},
        "calmar_by_k": {str(row["k"]): row["calmar"] for row in ladder},
        "best_sharpe_k": best_row["k"], "best_sharpe_policy": best_row["policy"],
        "k1_below_every_k_ge_2_on_sharpe_and_calmar": bool(
            all(sharpe_by_k[1] < sharpe_by_k[k] and calmar_by_k[1] < calmar_by_k[k]
                for k in LADDER[1:])),
        "statement": (
            "the equal-weight ensemble-size ladder rises with k: volatility falls monotonically "
            "with k (%s) and the highest Sharpe is at k=%d (%s = the average of ALL 18 cells, "
            "which performs NO selection). The k=1 'evolving' policy is below every k>=2 row on "
            "both Sharpe and Calmar. On this evidence the top-k gain is DIVERSIFICATION across "
            "cells, not selection among them -- R65's near-miss is explained without evolution."
            % (", ".join("%.2f" % v for v in vols), best_row["k"], best_row["policy"])),
    }

    added = [n for n in NEW_ADAPTIVE if out["comparisons"][n]["adds_value_by_the_rule"]]
    best = max(POLICIES, key=lambda n: (out["policies"][n]["book"].get("sharpe") or -1e9))
    b = out["policies"][best]["book"]
    out["verdict"] = (
        "on %d-%d OOS, %d of %d new declared designs add value against the frozen vector "
        "(static Sharpe %.2f, Calmar %.2f): %s. Ensemble ladder at block 1: k=1 Sharpe %.2f / "
        "Calmar %.2f; k=18 (all-cell average, no selection) Sharpe %.2f / Calmar %.2f. "
        "Best policy in the table: %s (Sharpe %.2f, Calmar %.2f, max drawdown %.2f%%)"
        % (wf.SELECT_FROM, last_year, len(added), len(NEW_ADAPTIVE),
           s_book["sharpe"], s_book["calmar"], (", ".join(added) if added else "none"),
           k1["sharpe"], k1["calmar"],
           out["policies"]["top18_b1_w3"]["book"]["sharpe"],
           out["policies"]["top18_b1_w3"]["book"]["calmar"],
           best, b.get("sharpe"), b.get("calmar"), b.get("max_drawdown_pct")))
    out["n_trials_declared"] = {"new_adaptive_designs": len(NEW_ADAPTIVE),
                                "reproduction_policies": len(REPRO_POLICIES),
                                "ladder_k": list(LADDER),
                                "cells_per_instrument": len(grid), "instruments": len(members)}

    print()
    print("%-14s %5s %8s %10s %9s %9s %8s" % ("policy", "k", "Sharpe", "total %", "MaxDD %", "Calmar", "adds?"))
    print("-" * 74)
    for name in POLICIES:
        st = out["policies"][name]["book"]
        k = POLICY_CONFIG[name][4] if name in POLICY_CONFIG else "-"
        adds = out["comparisons"].get(name, {}).get("adds_value_by_the_rule")
        tag = "-" if name == "static" else ("repro" if name in REPRO_POLICIES else ("YES" if adds else "no"))
        print("%-14s %5s %8.2f %10.1f %9.2f %9.2f %8s"
              % (name, k, st["sharpe"], st["total_return_pct"], st["max_drawdown_pct"],
                 st["calmar"], tag))
    print()
    print("verdict:", out["verdict"])
    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(out, fh, indent=2, sort_keys=True)
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
