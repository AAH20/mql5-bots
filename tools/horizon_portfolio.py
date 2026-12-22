#!/usr/bin/env python3
"""WAVE_PARAMS / R50 -- a HORIZON PORTFOLIO: one entry rule held at four lengths at once.

THE QUESTION
R14/R19 showed the edge rises with holding length and peaks at 480 hours -- and 480 is the value
that was SELECTED on out of a sweep. A single best hold is therefore one selection sitting inside
the equity path. This asks whether holding the same rule at SEVERAL horizons simultaneously, at
fixed equal weights, is a book with a better risk profile than the one selected hold: less variance
for the same average edge, and no hold chosen after the fact.

PRE-REGISTRATION
The hold set {48, 120, 480, 960} and the weights (1/4 within an instrument, 1/12 per sleeve in the
book) are declared here BEFORE any cell is run, and no hold is picked on the result. The single-480
book is the 480 subset of the SAME runs, so the two books differ only in the hold mix.

BASELINE GATE
The engine must reproduce R17 per instrument exactly (trade count and gross bps per round trip,
flat-stake, cost-free -- R17's own convention). If any instrument fails, nothing is reported.

TWO BLOCKS, BOTH REPORTED
  primary      the declared entries: open_hour 6, session_hours 16, range_bars 3, atr_mult = that
               instrument's R17 best. open_hour 6 is EURUSD's recorded best but NOT GBPUSD's or
               USDCHF's (theirs is 8), so this block is deliberately uniform rather than tuned.
  robustness   the same four holds with each instrument at its own R17 open_hour (6/8/8). The
               single-480 book in this block is what R20 measured, which is also used as the
               pipeline reconciliation: its yearly-book stats must land on R20's record.

Neither block selects a hold. Reporting both means the entry hour cannot be chosen on the answer.

WHAT "IDENTICAL ENTRIES" DOES AND DOES NOT MEAN
Within an instrument every sleeve uses the same entry rule and parameters. But the engine holds ONE
position at a time, so a 48h time stop frees the slot for an entry a 480h hold would still be
blocking. The entry rule is identical across sleeves; the realised trade SET is not, and cannot be,
under a one-position cap. The measured entry overlap is reported rather than assumed away.

BOOK CONSTRUCTION
Each (instrument x hold) sleeve is its own equity path: compound=True (every trade is sized on
current equity) and the venue's measured 0.178 bps per round trip -- the settings R20/R21/R23 used.
Per sleeve monthly returns; the book is the equal-weight mean of sleeve monthly returns (fixed
weights, no look-ahead, monthly rebalance). A sleeve's unstruck months carry a zero return, as in
R23. Drawdown is measured on the book's month-end equity marks (strictly more marks than R20's
year-end basis, so it will read larger than R20's number).

Usage: env -u PYTHONPATH /usr/bin/python3 tools/horizon_portfolio.py [--write]
"""
from __future__ import annotations

import argparse
import datetime
import importlib.util
import json
import os
import statistics
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for p in (os.path.join(_ROOT, "src"), _ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)

OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R50_horizon_portfolio.json")
R17 = os.path.join(OUT_DIR, "R17_family_transfer.json")
R20 = os.path.join(OUT_DIR, "R20_cost_filtered_book.json")

START = 10000.0
COST_BPS = 0.178                  # two legs x the venue's quoted 0.089 bps (R21/R23)
HOLDS = (48, 120, 480, 960)       # DECLARED BEFORE THE RUN -- never chosen on the result
ENTRY_OPEN_HOUR = 6               # declared; also R17's open_hour for EURUSD
SESSION_HOURS = 16
RANGE_BARS = 3
SHARPE_BAR = 1.298                # R29's yearly-Sharpe bar, quoted for the verdict
SPLIT = 2012                      # H1 = ..2012, H2 = 2013.. (R21's halves)
UTC = datetime.timezone.utc


def _mod(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)                # type: ignore[union-attr]
    return m


def _monthly_equity(trades: List[Dict[str, Any]]) -> Dict[str, float]:
    """month -> equity after every trade that exited in that month (the compound path)."""
    by_month: Dict[str, List[Tuple[int, float]]] = {}
    for t in trades:
        k = datetime.datetime.utcfromtimestamp(t["exit_time"]).strftime("%Y-%m")
        by_month.setdefault(k, []).append((t["exit_time"], t["pnl"]))
    eq = START
    out: Dict[str, float] = {}
    for k in sorted(by_month):
        for _, pnl in sorted(by_month[k]):
            eq += pnl
        out[k] = eq
    return out


def _monthly_returns(curve: Dict[str, float], months: List[str]) -> List[float]:
    """Sleeve monthly returns on the book's calendar; a month with no mark carries 0.0."""
    rets: List[float] = []
    prev = START
    for m in months:
        if m in curve:
            rets.append((curve[m] / prev - 1.0) if prev > 0 else 0.0)
            prev = curve[m]
        else:
            rets.append(0.0)
    return rets


def _drawdown(rets: List[float]) -> float:
    eq, peak, mdd = 1.0, 1.0, 0.0
    for r in rets:
        eq *= (1.0 + r)
        peak = max(peak, eq)
        mdd = max(mdd, 1.0 - eq / peak)
    return mdd


def _compounded(rets: List[float]) -> float:
    eq = 1.0
    for r in rets:
        eq *= (1.0 + r)
    return eq


def _yearly(months: List[str], rets: List[float]) -> List[float]:
    """Compound the monthly returns inside each calendar year."""
    buckets: Dict[int, float] = {}
    order: List[int] = []
    for m, r in zip(months, rets):
        y = int(m[:4])
        if y not in buckets:
            buckets[y] = 1.0
            order.append(y)
        buckets[y] *= (1.0 + r)
    return [buckets[y] - 1.0 for y in sorted(order)]


def _stats(months: List[str], rets: List[float], label: str) -> Dict[str, Any]:
    """Both Sharpe bases reported; None where a quantity cannot be computed."""
    n = len(rets)
    if n < 3:
        return {"label": label, "months": n, "status": "NOT MEASURED -- fewer than 3 months"}
    mdd = _drawdown(rets)
    eq = _compounded(rets)
    mu, sd = statistics.mean(rets), statistics.stdev(rets)
    cagr = ((eq ** (12.0 / n)) - 1.0) * 100.0 if eq > 0 else None
    yr = _yearly(months, rets)
    y_mu = statistics.mean(yr) if len(yr) > 1 else None
    y_sd = statistics.stdev(yr) if len(yr) > 1 else None
    return {
        "label": label, "status": "MEASURED", "months": n,
        "window": [months[0], months[-1]],
        "total_return_pct": (eq - 1.0) * 100.0,
        "cagr_pct": cagr,
        "vol_annual_pct": sd * (12 ** 0.5) * 100.0,
        "sharpe_monthly_annualised": ((mu / sd) * (12 ** 0.5)) if sd else None,
        "max_drawdown_pct": mdd * 100.0,
        "calmar": (cagr / (mdd * 100.0)) if (cagr is not None and mdd > 0) else None,
        "drawdown_basis": "month-end equity marks of the book's trade path",
        "years": len(yr),
        "sharpe_yearly": (y_mu / y_sd) if (y_sd and y_mu is not None) else None,
        "yearly_vol_pct": (y_sd * 100.0) if y_sd else None,
        "sharpe_yearly_note": "mean/sd of calendar-year returns -- one period = one year, NOT "
                              "annualised: the basis of R29's 0.8835 and R20's book Sharpe",
    }


def _stats_yearly(years: List[float], label: str) -> Dict[str, Any]:
    """R20's own basis: statistics on the yearly returns, drawdown on YEAR-end marks."""
    n = len(years)
    if n < 3:
        return {"label": label, "years": n, "status": "NOT MEASURED -- fewer than 3 years"}
    eq = _compounded(years)
    mu, sd = statistics.mean(years), statistics.stdev(years)
    cagr = ((eq ** (1.0 / n)) - 1.0) * 100.0 if eq > 0 else None
    mdd = _drawdown(years)
    return {
        "label": label, "status": "MEASURED", "years": n,
        "total_return_pct": (eq - 1.0) * 100.0,
        "cagr_pct": cagr, "vol_pct": sd * 100.0,
        "sharpe": (mu / sd) if sd else None,
        "max_drawdown_pct": mdd * 100.0,
        "calmar": (cagr / (mdd * 100.0)) if (cagr is not None and mdd > 0) else None,
        "drawdown_basis": "year-end equity marks (R20's basis)",
    }


def _pearson(a: List[float], b: List[float]) -> Optional[float]:
    if len(a) != len(b) or len(a) < 3:
        return None
    ma, mb = statistics.mean(a), statistics.mean(b)
    va = sum((x - ma) ** 2 for x in a)
    vb = sum((y - mb) ** 2 for y in b)
    if va <= 0 or vb <= 0:
        return None
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / ((va * vb) ** 0.5)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)

    t_start = time.time()
    with open(R17) as fh:
        r17 = json.load(fh)
    best = {r["symbol"]: r["best"] for r in r17["results"] if r.get("status") == "MEASURED"}
    with open(R20) as fh:
        r20 = json.load(fh)
    members = [s for s in r20["instruments_in_book"] if s in best]

    ec = _mod("_ec", os.path.join(_HERE, "entry_controls.py"))
    pr = _mod("_pr", os.path.join(_HERE, "portable_replication.py"))
    pf = ec._pf()
    run = ec.run

    record: Dict[str, Any] = {
        "unit": "R50",
        "wave": "WAVE_PARAMS",
        "question": ("does an equal-weight book of the SAME entries held at several declared "
                     "horizons beat the single 480-hour hold on Sharpe and Calmar, with no hold "
                     "selected on the result?"),
        "hypothesis_pre_registered": True,
        "pre_registration": (
            "hold set %s and weights 1/4 within an instrument / 1/12 per sleeve were declared in "
            "the module header before any cell ran; no hold is chosen on the result; the single-480 "
            "book is the 480 subset of the same runs; both entry-hour blocks are reported so the "
            "entry hour cannot be chosen on the answer" % (list(HOLDS),)),
        "declared_entries": {
            "primary": {"open_hour": ENTRY_OPEN_HOUR, "session_hours": SESSION_HOURS,
                        "range_bars": RANGE_BARS, "mode": "real"},
            "robustness": {"open_hour": {s: best[s]["open_hour"] for s in members},
                           "session_hours": SESSION_HOURS, "range_bars": RANGE_BARS,
                           "mode": "real"},
            "atr_mult": {s: best[s]["atr_mult"] for s in members},
            "atr_mult_source": "each instrument's R17 best cell",
            "holds": list(HOLDS),
            "hold_weights": {str(h): 1.0 / len(HOLDS) for h in HOLDS},
        },
        "book_construction": {
            "sleeve": "one (instrument x hold) equity path, compound=True, 0.178 bps per round trip",
            "aggregation": "equal-weight mean of sleeve MONTHLY returns, fixed weights, monthly "
                           "rebalance, no look-ahead",
            "missing_month_convention": "a sleeve's month without a trade mark carries a 0.0 return "
                                        "(R23's convention), not a dropped month",
            "sleeves_primary": len(members) * len(HOLDS),
        },
        "not_measured_rule": "None where a quantity cannot be computed; never 0",
        "sharpe_bar_quoted": SHARPE_BAR,
    }

    # ---- bars parsed ONCE; every block below reuses them -------------------------------------
    bars_by: Dict[str, Any] = {}
    prep_by: Dict[str, Any] = {}
    sizing_by: Dict[str, Any] = {}
    for sym in members:
        bars_by[sym] = pr.h1_bars(sym)
        prep_by[sym] = pf._prep(bars_by[sym])
        sizing_by[sym] = pr.make_sizing(sym)
    record["bars_h1"] = {s: len(bars_by[s]) for s in members}

    # ---- 1. BASELINE GATE: reproduce R17 exactly, instrument by instrument -------------------
    gate: Dict[str, Any] = {}
    gate_ok = True
    for sym in members:
        b = best[sym]
        tr = run(pf, bars_by[sym], prep_by[sym], mode="real", sizing_fn=sizing_by[sym],
                 compound=False, open_hour=b["open_hour"], session_hours=16, range_bars=3,
                 atr_mult=b["atr_mult"], hold_bars=b["hold_bars"])
        m = pf.metrics(tr)
        ok = (m.get("trades") == b["trades"] and m.get("gross_bps_per_rt") is not None
              and abs(m["gross_bps_per_rt"] - b["gross_bps"]) < 1e-6)
        gate_ok = gate_ok and ok
        gate[sym] = {
            "status": "MEASURED" if m.get("trades") else "NOT MEASURED -- no trades",
            "recorded": {"trades": b["trades"], "gross_bps": b["gross_bps"],
                         "t_stat": b["t_stat"], "open_hour": b["open_hour"],
                         "atr_mult": b["atr_mult"], "hold_bars": b["hold_bars"]},
            "measured": {"trades": m.get("trades"), "gross_bps": m.get("gross_bps_per_rt"),
                         "t_stat": m.get("t_stat")},
            "reproduced": bool(ok),
        }
        print("gate %-7s trades %s/%s  bps %.6f/%.6f  t %.4f/%.4f -> %s"
              % (sym, m.get("trades"), b["trades"], m.get("gross_bps_per_rt") or 0.0,
                 b["gross_bps"], m.get("t_stat") or 0.0, b["t_stat"], "OK" if ok else "FAILED"))

    record["baseline_gate"] = {"per_instrument": gate, "validated": bool(gate_ok),
                               "convention": "R17's own: flat-stake (compound=False), no cost"}
    if not gate_ok:
        record["status"] = "REFUSED -- the engine did not reproduce R17, so no book is reported"
        record["verdict"] = ("REFUSED: the engine is not R17's rule, so a horizon book measured "
                            "with it would describe a different strategy")
        if args.write:
            os.makedirs(OUT_DIR, exist_ok=True)
            with open(OUT, "w") as fh:
                json.dump(record, fh, indent=2, sort_keys=True)
        print("\nENGINE DID NOT REPRODUCE R17 -- nothing reported")
        return 1

    # ---- 2. the sleeve grid, run per entry-hour block ----------------------------------------
    def run_block(open_hour_of) -> Dict[str, Any]:
        curves: Dict[str, Dict[str, float]] = {}
        cells: Dict[str, Dict[str, Any]] = {}
        entries: Dict[str, List[int]] = {}
        for sym in members:
            b = best[sym]
            oh = open_hour_of(sym)
            cells[sym] = {}
            for hb in HOLDS:
                tr = run(pf, bars_by[sym], prep_by[sym], mode="real", sizing_fn=sizing_by[sym],
                         compound=True, cost_bps_round_trip=COST_BPS, open_hour=oh,
                         session_hours=SESSION_HOURS, range_bars=RANGE_BARS,
                         atr_mult=float(b["atr_mult"]), hold_bars=hb)
                key = "%s@%d" % (sym, hb)
                if not tr:
                    cells[sym][str(hb)] = {"status": "NOT MEASURED -- no trades"}
                    continue
                m = pf.metrics(tr)
                curves[key] = _monthly_equity(tr)
                entries[key] = [t["entry_time"] for t in tr]
                cells[sym][str(hb)] = {
                    "status": "MEASURED", "trades": m.get("trades"),
                    "gross_bps_per_rt": m.get("gross_bps_per_rt"),
                    "t_stat": m.get("t_stat"), "win_rate": m.get("win_rate"),
                    "pnl_usd": m.get("gross_usd"),
                }
            print("ran %s @ open_hour %d, holds %s (%d s)"
                  % (sym, oh, list(HOLDS), int(time.time() - t_start)))
        return {"curves": curves, "cells": cells, "entries": entries}

    def assemble(block: Dict[str, Any], label: str) -> Dict[str, Any]:
        curves = block["curves"]
        if not curves:
            return {"status": "NOT MEASURED -- no sleeve ran"}
        months = sorted(set().union(*[set(c) for c in curves.values()]))
        rets = {k: _monthly_returns(c, months) for k, c in curves.items()}
        marked = {k: sorted(c) for k, c in curves.items()}
        detail = {k: {"stats": _stats(months, rets[k], k), "trades": len(block["entries"][k]),
                      "months_marked": len(curves[k])} for k in rets}
        keys = ["%s@%d" % (s, h) for s in members for h in HOLDS if "%s@%d" % (s, h) in rets]
        single = ["%s@480" % s for s in members if "%s@480" % s in rets]
        if not keys or not single:
            return {"status": "NOT MEASURED -- sleeves missing", "detail": detail}

        def avg(ks: List[str]) -> List[float]:
            return [statistics.mean([rets[k][i] for k in ks]) for i in range(len(months))]

        port = _stats(months, avg(keys), "%s_portfolio" % label)
        one = _stats(months, avg(single), "single_480_%s" % label)
        for st, ks in ((port, keys), (one, single)):
            st["sleeve_count"] = len(ks)
            st["trades_total"] = sum(detail[k]["trades"] for k in ks)
            st["trades_per_sleeve"] = {k: detail[k]["trades"] for k in ks}
            st["sleeve_sharpe_yearly_mean"] = statistics.mean(
                [detail[k]["stats"]["sharpe_yearly"] for k in ks
                 if detail[k]["stats"].get("sharpe_yearly") is not None])

        idx = {m: i for i, m in enumerate(months)}
        halves: Dict[str, Any] = {}
        for hl, sel in (("h1", [m for m in months if int(m[:4]) <= SPLIT]),
                        ("h2", [m for m in months if int(m[:4]) > SPLIT])):
            halves[hl] = {
                "portfolio": _stats(sel, [avg(keys)[idx[m]] for m in sel], "portfolio_%s" % hl),
                "single_480": _stats(sel, [avg(single)[idx[m]] for m in sel],
                                     "single_480_%s" % hl),
            }
        return {"status": "MEASURED", "window": [months[0], months[-1]], "months": months,
                "returns": rets, "marked": marked, "detail": detail, "portfolio": port,
                "single_480": one, "halves": halves, "sleeve_keys": keys, "single_keys": single,
                "cells": block["cells"], "entries": block["entries"]}

    primary = assemble(run_block(lambda sym: ENTRY_OPEN_HOUR), "primary")
    robustness = assemble(run_block(lambda sym: int(best[sym]["open_hour"])), "robustness")

    if primary.get("status") != "MEASURED":
        record["status"] = "NOT MEASURED -- the primary book series could not be built"
        record["verdict"] = "NOT MEASURED: the primary sleeve grid produced no usable series"
        if args.write:
            os.makedirs(OUT_DIR, exist_ok=True)
            with open(OUT, "w") as fh:
                json.dump(record, fh, indent=2, sort_keys=True)
        print("\n" + record["verdict"])
        return 1

    record["instrument_hold_cells"] = {
        "primary_open_hour_%d" % ENTRY_OPEN_HOUR: primary["cells"],
        "robustness_r17_open_hours": robustness.get("cells"),
    }
    record["sleeves"] = {k: primary["detail"][k] for k in sorted(primary["detail"])}
    record["horizon_portfolio"] = primary["portfolio"]
    record["single_480"] = primary["single_480"]

    # ---- 3. correlations between sleeves (primary block) ------------------------------------
    months = primary["months"]
    rets = primary["returns"]
    idx = {m: i for i, m in enumerate(months)}
    keys = sorted(primary["sleeve_keys"])
    pairs: List[Dict[str, Any]] = []
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            r = _pearson(rets[keys[i]], rets[keys[j]])
            if r is None:
                continue
            ov = sorted(set(primary["marked"][keys[i]]) & set(primary["marked"][keys[j]]))
            oi = [idx[m] for m in ov]
            r_ov = (_pearson([rets[keys[i]][k] for k in oi], [rets[keys[j]][k] for k in oi])
                    if len(oi) >= 3 else None)
            pairs.append({"a": keys[i], "b": keys[j], "r": r, "r_overlapping_months": r_ov,
                          "same_instrument": keys[i].split("@")[0] == keys[j].split("@")[0],
                          "overlap_months": len(ov)})
    vals = [p["r"] for p in pairs]
    ovs = [p["r_overlapping_months"] for p in pairs if p["r_overlapping_months"] is not None]
    within = [p["r"] for p in pairs if p["same_instrument"]]
    cross = [p["r"] for p in pairs if not p["same_instrument"]]

    corr: Dict[str, Any] = {
        "n_pairs": len(pairs),
        "median": statistics.median(vals) if vals else None,
        "mean": statistics.mean(vals) if vals else None,
        "min": min(vals) if vals else None,
        "max": max(vals) if vals else None,
        "median_within_instrument_across_holds": statistics.median(within) if within else None,
        "median_cross_instrument": statistics.median(cross) if cross else None,
        "median_overlapping_months_only": statistics.median(ovs) if ovs else None,
        "basis": "Pearson on sleeve MONTHLY returns over the book calendar (unstruck months 0.0); "
                 "the overlapping-months variant uses only months where both sleeves mark an exit",
        "matrix": {k: {k2: (_pearson(rets[k], rets[k2]) if k != k2 else 1.0) for k2 in keys}
                   for k in keys},
        "pairs": pairs,
    }
    record["correlations"] = corr

    # ---- 4. entry overlap: how much of one sleeve's entries the other also takes -------------
    def overlap_share(a: str, b: str) -> Optional[float]:
        ea = set(primary["entries"].get(a) or [])
        eb = set(primary["entries"].get(b) or [])
        if not ea or not eb:
            return None
        return len(ea & eb) / float(min(len(ea), len(eb)))

    record["entry_overlap"] = {
        "%s|%d" % (s, h): overlap_share("%s@480" % s, "%s@%d" % (s, h))
        for s in members for h in HOLDS if h != 480 and "%s@%d" % (s, h) in primary["returns"]}
    record["entry_overlap_against"] = "the same instrument's 480h sleeve"
    record["entry_overlap_note"] = (
        "share of the shorter sleeve's distinct entry hours that the 480h sleeve of the SAME "
        "instrument also enters; one position at a time means a shorter time stop frees the slot "
        "for entries the longer hold blocks, so the trade sets cannot be identical")
    record["entry_overlap_source"] = "measured on the primary block's trade lists"

    # ---- 5. reconciliation: does the 480 book at R17 open hours reproduce R20? --------------
    recon: Dict[str, Any] = {}
    if robustness.get("status") == "MEASURED":
        rmonths = robustness["months"]
        rrets = robustness["returns"]
        sk = robustness["single_keys"]
        book = [statistics.mean([rrets[k][i] for k in sk]) for i in range(len(rmonths))]
        mine_y = _stats_yearly(_yearly(rmonths, book), "portfolio_480_r17_hours")
        rec = r20.get("book_equal_weight", {})
        recon = {
            "status": "MEASURED",
            "mine": mine_y,
            "r20": {"sharpe": rec.get("sharpe"), "cagr_pct": rec.get("cagr_pct"),
                    "vol_pct": rec.get("vol_pct"),
                    "max_drawdown_pct": rec.get("max_drawdown_pct"), "calmar": rec.get("calmar"),
                    "years": rec.get("years")},
            "basis": "yearly returns, equal weight across the three instruments, year-end drawdown "
                     "marks -- R20's own basis",
            "note": ("a reconstruction of R20's book from the same engine and the same cells; it "
                     "validates this tool's aggregation, it is not an independent result"),
        }
        d = None
        if mine_y.get("sharpe") is not None and rec.get("sharpe"):
            d = abs(mine_y["sharpe"] - rec["sharpe"])
        recon["abs_sharpe_gap"] = d
        recon["agrees_within_0_15"] = bool(d is not None and d <= 0.15)
    record["r20_reconciliation"] = recon

    # ---- 6. robustness block (R17 open hours), reported beside the primary -------------------
    if robustness.get("status") == "MEASURED":
        record["robustness_block"] = {
            "open_hour": {s: best[s]["open_hour"] for s in members},
            "horizon_portfolio": robustness["portfolio"],
            "single_480": robustness["single_480"],
            "halves": robustness["halves"],
        }

    # ---- 7. verdict -------------------------------------------------------------------------
    port = primary["portfolio"]
    one = primary["single_480"]
    p_sy, s_sy = port.get("sharpe_yearly"), one.get("sharpe_yearly")
    p_sm, s_sm = port.get("sharpe_monthly_annualised"), one.get("sharpe_monthly_annualised")
    p_cal, s_cal = port.get("calmar"), one.get("calmar")
    p_dd, s_dd = port.get("max_drawdown_pct"), one.get("max_drawdown_pct")
    med = corr["median"]
    beats_sharpe = bool(p_sy is not None and s_sy is not None and p_sy > s_sy)
    beats_calmar = bool(p_cal is not None and s_cal is not None and p_cal > s_cal)
    reaches = bool(p_sy is not None and p_sy >= SHARPE_BAR)
    corr_high = bool(med is not None and med >= 0.90)
    h1p, h1s = primary["halves"]["h1"]["portfolio"], primary["halves"]["h1"]["single_480"]
    h2p, h2s = primary["halves"]["h2"]["portfolio"], primary["halves"]["h2"]["single_480"]
    h2_loses = bool((h2p.get("sharpe_yearly") or 0) < (h2s.get("sharpe_yearly") or 0))
    rb = record.get("robustness_block") or {}
    rp_sy = (rb.get("horizon_portfolio") or {}).get("sharpe_yearly")
    rs_sy = (rb.get("single_480") or {}).get("sharpe_yearly")

    verdict = (
        "At the declared entries (open_hour %d) the horizon book %s the single 480-hour hold on "
        "Sharpe: %s vs %s per-year (%.3f vs %.3f monthly annualised), Calmar %.3f vs %.3f, max "
        "drawdown %.2f%% vs %.2f%%, and %s the 1.298 yearly-Sharpe bar at %.3f. The median "
        "inter-sleeve correlation is %.3f (within-instrument across holds %.3f), so the "
        "cross-horizon diversification is %s. The gain is NOT uniform through the window: H1 Sharpe "
        "%.3f vs %.3f but H2 %.3f vs %.3f. At each instrument's R17 open_hour the same comparison "
        "reads %.3f vs %.3f."
        % (ENTRY_OPEN_HOUR, "BEATS" if beats_sharpe else "DOES NOT BEAT",
           "%.3f" % p_sy if p_sy is not None else "None",
           "%.3f" % s_sy if s_sy is not None else "None",
           p_sm or 0.0, s_sm or 0.0,
           p_cal or 0.0, s_cal or 0.0, p_dd or 0.0, s_dd or 0.0,
           "REACHES" if reaches else "does not reach", p_sy or 0.0,
           med if med is not None else -1.0,
           corr["median_within_instrument_across_holds"] or 0.0,
           "ILLUSORY -- the sleeves are effectively one position" if corr_high
           else ("real: the sleeves are separate bets" if med is not None and med < 0.70
                 else "largely illusory"),
           h1p.get("sharpe_yearly") or 0.0, h1s.get("sharpe_yearly") or 0.0,
           h2p.get("sharpe_yearly") or 0.0, h2s.get("sharpe_yearly") or 0.0,
           rp_sy if rp_sy is not None else -1.0, rs_sy if rs_sy is not None else -1.0))
    if h2_loses:
        verdict += (" The book's advantage is a first-half effect and it reverses in the second "
                    "half, so the improvement is not established.")
    record["verdict"] = verdict
    record["verdict_numbers"] = {
        "portfolio_sharpe_yearly": p_sy, "single_480_sharpe_yearly": s_sy,
        "portfolio_sharpe_monthly_annualised": p_sm, "single_480_sharpe_monthly_annualised": s_sm,
        "portfolio_calmar": p_cal, "single_480_calmar": s_cal,
        "portfolio_max_drawdown_pct": p_dd, "single_480_max_drawdown_pct": s_dd,
        "portfolio_cagr_pct": port.get("cagr_pct"), "single_480_cagr_pct": one.get("cagr_pct"),
        "portfolio_total_return_pct": port.get("total_return_pct"),
        "single_480_total_return_pct": one.get("total_return_pct"),
        "portfolio_vol_pct": port.get("vol_annual_pct"),
        "single_480_vol_pct": one.get("vol_annual_pct"),
        "median_sleeve_correlation": med,
        "beats_on_sharpe_yearly": beats_sharpe, "beats_on_calmar": beats_calmar,
        "reaches_1_298": reaches, "h2_reverses": h2_loses,
        "robustness_portfolio_sharpe_yearly": rp_sy,
        "robustness_single_480_sharpe_yearly": rs_sy,
    }

    record["trials_in_this_test"] = len(members) * len(HOLDS) * 2
    record["effect_on_family_trial_count"] = 2
    record["effect_on_family_trial_count_note"] = (
        "the %d sleeve measurements are not a search: every declared (instrument x hold x entry "
        "hour) cell is HELD at a fixed weight and none is chosen on its result, so the test "
        "contributes TWO structural trials -- the primary horizon book and the same book at each "
        "instrument's recorded open_hour, both reported. The hold values were already in the "
        "family (48/120/480 in R17's grid, 960 in R19's sweep), so no new cell is opened."
        % (len(members) * len(HOLDS) * 2))
    record["selection_caveat"] = (
        "480 was the SELECTED hold in R14/R19 (edge rising in holding, peak at 480). Holding all "
        "four declared horizons at once removes the selection on the HOLD axis, but this test "
        "inherits two known problems: atr_mult and open_hour are each instrument's R17 in-sample "
        "best, and the hold values were seen in earlier sweeps. A horizon book is not out-of-sample "
        "evidence of an edge -- it is a variance question about a rule that was already selected.")
    record["defects"] = {
        "identical_entries": (
            "same entry rule and parameters in every sleeve, but the engine holds one position at a "
            "time, so a shorter time stop takes entries the longer hold blocks; the realised trade "
            "sets differ and the measured entry overlap is reported"),
        "open_hour_mismatch": (
            "the primary block uses open_hour 6 for all three instruments; that is EURUSD's R17 "
            "best, not GBPUSD's or USDCHF's (both 8), so the primary book is deliberately unhoused "
            "from the per-instrument selection -- the robustness block measures the same comparison "
            "at each instrument's recorded hour"),
        "cost": ("0.178 bps per round trip, the venue's measured spread; no swap, no slippage "
                 "beyond the spread, no commission"),
        "cost_basis_note": ("the shorter holds turn over more often, so they pay the round-trip "
                           "cost more times per unit of time"),
        "drawdown_basis": ("month-end marks, so the drawdowns read larger than R20's year-end "
                          "figures for the same book"),
    }
    record["elapsed_seconds"] = round(time.time() - t_start, 1)

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)

    hdr = ("%-30s %6s %8s %9s %8s %9s %8s %7s"
           % ("book", "months", "total %", "CAGR %", "vol %", "Shrp(yr)", "MaxDD %", "Calmar"))
    print()
    print(hdr)
    print("-" * len(hdr))
    for label, st in (("horizon 48-120-480-960", port), ("single 480", one)):
        print("%-30s %6d %8.1f %9.2f %8.2f %9.3f %8.2f %7.3f"
              % (label, st["months"], st["total_return_pct"], st["cagr_pct"] or 0.0,
                 st["vol_annual_pct"], st["sharpe_yearly"] or 0.0,
                 st["max_drawdown_pct"], st["calmar"] or 0.0))
    print("monthly-annualised Sharpe: portfolio %.3f, single 480 %.3f" % (p_sm or 0.0, s_sm or 0.0))
    print("median inter-sleeve correlation %.3f (within-instrument %.3f, cross-instrument %.3f, "
          "overlapping months only %.3f)"
          % (med or 0.0, corr["median_within_instrument_across_holds"] or 0.0,
             corr["median_cross_instrument"] or 0.0,
             corr["median_overlapping_months_only"] or 0.0))
    if recon:
        print("R20 reconciliation (480 book at R17 hours, yearly basis): Sharpe %s vs recorded %s"
              % (("%.3f" % recon["mine"]["sharpe"]) if recon["mine"].get("sharpe") else "None",
                 ("%.3f" % recon["r20"]["sharpe"]) if recon["r20"].get("sharpe") else "None"))
    if rb:
        print("robustness (R17 open hours): portfolio Sharpe %.3f vs single 480 %.3f"
              % (rp_sy or 0.0, rs_sy or 0.0))
    print()
    print("verdict:", verdict)
    if args.write:
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
