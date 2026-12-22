#!/usr/bin/env python3
"""WAVE_PARAMS / R18 -- does calibrating per instrument produce a BOOK that beats the best single?

R17 found that the session-break family is positive on all seven instruments with its own parameters,
and significant on three. The obvious next question is the commercial one: seven calibrated books are
worth more than one only if they are not the same bet.

This takes each instrument's best cell FROM R17 (declared as in-sample -- it was selected on the same
history it is now measured on), rebuilds its yearly P&L, and reports:

  * the pairwise correlation of yearly returns across instruments;
  * the equal-weight book's return, volatility, Sharpe and drawdown on the window where all of them
    exist;
  * the same statistics for the best single instrument on that identical window.

The comparison is like-for-like: same window, same weighting of years, no re-selection.

WHAT THIS CANNOT SHOW: the per-instrument cells were chosen in-sample, so both the single and the
book inherit that selection. This measures DIVERSIFICATION, not the edge's validity.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/multi_instrument_book.py [--write]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import statistics
import sys
from typing import Any, Dict, List, Optional, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for p in (os.path.join(_ROOT, "src"), _ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)

OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT_ALL = os.path.join(OUT_DIR, "R18_multi_instrument_book.json")
OUT_FILTERED = os.path.join(OUT_DIR, "R20_cost_filtered_book.json")
R17 = os.path.join(OUT_DIR, "R17_family_transfer.json")
START = 10000.0


def _mod(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)                # type: ignore[union-attr]
    return m


def _pearson(a: List[float], b: List[float]) -> Optional[float]:
    n = len(a)
    if n < 3:
        return None
    ma, mb = statistics.mean(a), statistics.mean(b)
    num = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    da = sum((x - ma) ** 2 for x in a) ** 0.5
    db = sum((y - mb) ** 2 for y in b) ** 0.5
    return (num / (da * db)) if da and db else None


def _book_stats(series: List[float]) -> Dict[str, Any]:
    """series = yearly fractional returns."""
    if len(series) < 3:
        return {"years": len(series)}
    eq, peak, mdd = 1.0, 1.0, 0.0
    wiped = None
    for i, r in enumerate(series):
        eq *= (1.0 + r)
        if eq <= 0.0:
            wiped = i
            break
        peak = max(peak, eq)
        mdd = max(mdd, 1.0 - eq / peak)
    mu = statistics.mean(series)
    sd = statistics.stdev(series)
    cagr = ((eq ** (1.0 / len(series))) - 1.0) * 100.0 if eq > 0 else None
    return {
        "years": len(series),
        "total_return_pct": (eq - 1.0) * 100.0,
        "wiped_out": wiped is not None,
        "wiped_out_at_series_index": wiped,
        "cagr_pct": cagr,
        "vol_pct": sd * 100.0,
        "sharpe": (mu / sd) if sd else None,
        "max_drawdown_pct": mdd * 100.0,
        "calmar": (cagr / 100.0 / mdd) if (cagr is not None and mdd) else None,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--min-bps", type=float, default=None,
                    help="drop instruments whose best-cell GROSS edge does not clear this bar "
                         "(e.g. 0.178 = the venue's two-leg cost), because a book built on "
                         "instruments that cannot pay the spread is not investable")
    args = ap.parse_args(argv)

    if not os.path.exists(R17):
        print("R17 missing")
        return 2
    with open(R17) as fh:
        r17 = json.load(fh)

    ec = _mod("_ec", os.path.join(_HERE, "entry_controls.py"))
    pr = _mod("_pr", os.path.join(_HERE, "portable_replication.py"))
    pf = ec._pf()
    run = ec.run

    per: Dict[str, Dict[int, float]] = {}
    params: Dict[str, Dict[str, Any]] = {}
    usdjpy_map = None

    for r in r17["results"]:
        if r.get("status") != "MEASURED":
            continue
        sym = r["symbol"]
        b = r["best"]
        if args.min_bps is not None and (b.get("gross_bps") or 0.0) < args.min_bps:
            continue
        bars = pr.h1_bars(sym)
        if len(bars) < 5000:
            continue
        if sym == "GBPJPY" and usdjpy_map is None:
            usdjpy_map = {bb.time: bb.close for bb in pr.h1_bars("USDJPY")}
        prepped = pf._prep(bars)
        sf = pr.make_sizing(sym, usdjpy_map if sym == "GBPJPY" else None)
        # compound=True: the engine sizes each trade off CURRENT equity, as the EA does. The yearly
        # return is then that year's P&L over the equity it started the year with -- not flat-stake
        # P&L divided by a fixed 10,000, which is what produced impossible sub -100% years.
        tr = run(pf, bars, prepped, mode="real", sizing_fn=sf, compound=True,
                 open_hour=b["open_hour"], session_hours=16, range_bars=3,
                 atr_mult=b["atr_mult"], hold_bars=b["hold_bars"])
        if not tr:
            continue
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
        per[sym] = rets
        params[sym] = {"open_hour": b["open_hour"], "atr_mult": b["atr_mult"],
                       "hold_bars": b["hold_bars"], "gross_bps": b["gross_bps"],
                       "t_stat": b["t_stat"]}

    syms = list(per)
    if len(syms) < 3:
        print("fewer than three instruments measured")
        return 2

    # each instrument on its own window -- a compounded book that goes bust stops having years
    own = {s: _book_stats([per[s][y] for y in sorted(per[s])]) for s in syms}
    years_by_sym = {s: len(per[s]) for s in syms}

    # the book runs on the largest overlapping set that still has a usable window
    cands = [s for s in syms if len(per[s]) >= 5]
    common = sorted(set.intersection(*[set(per[s]) for s in cands])) if cands else []
    if len(common) < 5:
        cands = [s for s in syms if len(per[s]) >= 10]
        common = sorted(set.intersection(*[set(per[s]) for s in cands])) if cands else []
    syms = cands or syms
    pair = {}
    for i in range(len(syms)):
        for j in range(i + 1, len(syms)):
            a, b_ = per[syms[i]], per[syms[j]]
            yrs = sorted(set(a) & set(b_))
            pair["%s/%s" % (syms[i], syms[j])] = _pearson([a[y] for y in yrs], [b_[y] for y in yrs])
    vals = [v for v in pair.values() if v is not None]

    book = [statistics.mean([per[s][y] for s in syms]) for y in common] if common else []
    singles = {s: _book_stats([per[s][y] for y in common]) for s in syms}
    best_single = max(singles, key=lambda s: singles[s].get("sharpe") or -9)

    record = {
        "unit": "R18",
        "wave": "WAVE_PARAMS",
        "question": "do seven calibrated instruments make a book that beats the best single one?",
        "min_gross_bps_filter": args.min_bps,
        "per_instrument_parameters": params,
        "years_measured_per_instrument": years_by_sym,
        "own_window_stats": own,
        "instruments_in_book": syms,
        "common_window": [common[0], common[-1]] if common else None,
        "correlations_yearly_returns": pair,
        "correlation_summary": {
            "n_pairs": len(vals), "min": min(vals) if vals else None,
            "median": statistics.median(vals) if vals else None,
            "max": max(vals) if vals else None,
        },
        "book_equal_weight": _book_stats(book),
        "singles_on_the_same_window": singles,
        "best_single_by_sharpe": best_single,
        "verdict": None,
        "sizing_model": "compounding: every trade is sized on current equity, and the yearly return "
                        "is that year's P&L over the equity at its start (NOT flat-stake P&L / 10,000)",
        "caveat": "every cell was selected in-sample; this measures DIVERSIFICATION, not validity",
        "not_measured_rule": "None where a quantity cannot be computed; never 0",
    }
    bk = record["book_equal_weight"]
    bs = singles[best_single] if best_single else {}
    if not common:
        record["verdict"] = ("NO COMMON WINDOW: with equity feedback the instruments do not share "
                             "five measurable years; per-instrument windows are in "
                             "own_window_stats")
    wiped = [s for s in syms if singles[s].get("wiped_out")]
    record["wiped_out_instruments"] = wiped
    if common:
        record["verdict"] = (
        "the book earns Sharpe %s against %s for the best single (%s) on the identical %d-year "
        "window, with mean pairwise correlation %s%s"
        % (("%.2f" % bk["sharpe"]) if bk.get("sharpe") else "None",
           ("%.2f" % bs["sharpe"]) if bs.get("sharpe") else "None",
           best_single, len(common),
           ("%.2f" % statistics.median(vals)) if vals else "None",
           (". COMPOUNDED, %d of %d single-instrument series are WIPED OUT on this window: %s"
            % (len(wiped), len(syms), ", ".join(wiped))) if wiped else ""))

    out_path = OUT_FILTERED if args.min_bps is not None else OUT_ALL
    record["record_path"] = os.path.basename(out_path)
    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(out_path, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)

    print("%-8s %6s %10s %9s %8s %9s %8s %s" % ("book", "years", "total %", "CAGR %", "vol %", "Sharpe", "MaxDD %", ""))
    print("-" * 66)
    def _f(v, s="%.2f"):
        return (s % v) if isinstance(v, (int, float)) else "None"
    for label, st in [("BOOK(EW)", bk)] + [(s, singles[s]) for s in syms]:
        if not st.get("sharpe"):
            continue
        print("%-8s %6d %10.1f %9s %8.2f %9.2f %8.2f %s" % (
            label, st["years"], st["total_return_pct"], _f(st["cagr_pct"]), st["vol_pct"],
            st["sharpe"], st["max_drawdown_pct"],
            "WIPED OUT" if st.get("wiped_out") else ""))
    print()
    cs = record["correlation_summary"]
    print("pairwise yearly correlation: min %.2f  median %.2f  max %.2f over %d pairs" % (
        cs["min"] or 0.0, cs["median"] or 0.0, cs["max"] or 0.0, cs["n_pairs"]))
    print("verdict:", record["verdict"])
    if args.write:
        print("wrote", out_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
