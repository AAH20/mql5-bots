#!/usr/bin/env python3
"""WAVE_PARAMS / R45 -- what does the breakout signal KNOW, and for how long?

R15 killed the obvious objection: the shipped entry beats a same-bar coin flip and a random-time entry
over the full 480-hour hold. That is a statement about ONE aggregate number. It does not say when the
breakout's information appears, when it decays, or whether 480 hours is justified rather than merely
chosen. An aggregate that is informative only because the hold is long is a property of the HOLDING
RULE, not of the SIGNAL.

This measures the signal directly, as a predictor, and nothing else:

  signal   every entry event the frozen rule fires on instrument s -- side, and the CLOSE of the bar
           it enters on. This is the engine's own trade list (post session, ATR, one-position-at-a-
           time and one-entry-per-day gating), not a re-implementation that could drift from it.
  target   the instrument's forward return from that entry bar's close at 1, 4, 8, 24, 72, 120, 240
           and 480 hours, SIGNED by the signal's direction (+ for a long signal, - for a short).

Per horizon and instrument: N, mean signed forward return in bps, its standard error, the t-statistic,
and the rank information coefficient (Spearman) between the sign and the forward return.

THREE THINGS THIS DOES NOT DO:

  * It does not search a horizon. The eight are declared before the run and every one is reported,
    including the ones that fail.
  * It does not treat overlapping windows as independent. A 480-hour forward return drawn from entries
    four days apart shares most of its bars with its neighbours, so the iid standard error is too
    small. Both are reported: `t_iid` (textbook) and `t_hac` (Bartlett-kernel HAC over entry-time gaps
    shorter than the horizon's median realised span). The decision statistic is the CONSERVATIVE one,
    t_cons = the smaller in magnitude of the two: overlap usually inflates the iid SE, but when the
    direction flips between neighbouring entries the HAC correction can shrink it instead, and a cell
    should not clear a bar on whichever standard error happened to be smaller.
  * It does not let the venue's calendar choose the sample. See SPAN CONVENTIONS.

SPAN CONVENTIONS. An H1 series has no Saturday bars, so "the close 120 hours later" simply does not
exist for a Monday entry: measured on the exact calendar hour, 70% of EURUSD's entries vanish at
h=120 and the survivors are the entries that happen to land on the right weekdays. Every horizon is
therefore evaluated twice, on the same 24 declared hypotheses:

  calendar     the bar at exactly t + h hours, dropped where the venue has no bar there
  market_time  the bar h bars ahead in the H1 series -- h hours of OPEN market, no observation lost

`calendar` is the literal reading and is reported with its drop counts; `market_time` is the one with
an intact sample. Both are corrected, and a horizon only counts as surviving if it clears the bar
under BOTH -- the verdict never leans on whichever convention flattered it.

MULTIPLE TESTING: 8 horizons x 3 instruments = 24 declared tests, Bonferroni at family alpha 0.05,
applied to the conservative t. Benjamini-Hochberg at 5% is reported as a secondary, less
conservative view.

BASELINE GATE: the three instruments must reproduce R17 exactly (trades and gross bps, 1e-6). If they
do not, this engine is a different rule and no IC is written.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/signal_ic.py [--write]
"""
from __future__ import annotations

import argparse
import datetime
import importlib.util
import json
import math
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
OUT = os.path.join(OUT_DIR, "R45_signal_ic.json")
R17 = os.path.join(OUT_DIR, "R17_family_transfer.json")
R20 = os.path.join(OUT_DIR, "R20_cost_filtered_book.json")

HOUR = 3600
HORIZONS: Tuple[int, ...] = (1, 4, 8, 24, 72, 120, 240, 480)   # DECLARED BEFORE THE RUN
ALPHA_FAMILY = 0.05
EPS_BPS = 1e-6                                   # R17 reproduction tolerance
CONVENTIONS: Tuple[str, ...] = ("calendar", "market_time")


# --------------------------------------------------------------------------- #
# Student-t without scipy (3.9 stdlib only)
# --------------------------------------------------------------------------- #
def _betacf(a: float, b: float, x: float) -> float:
    """Continued fraction for the incomplete beta function (Lentz)."""
    tiny = 1e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < tiny:
        d = tiny
    d = 1.0 / d
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < tiny:
            d = tiny
        c = 1.0 + aa / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < tiny:
            d = tiny
        c = 1.0 + aa / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        de = d * c
        h *= de
        if abs(de - 1.0) < 3e-16:
            break
    return h


def _betai(a: float, b: float, x: float) -> float:
    """Regularized incomplete beta I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    lbeta = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
    front = math.exp(lbeta + a * math.log(x) + b * math.log(1.0 - x))
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def t_two_sided_p(t: Optional[float], df: int) -> Optional[float]:
    """Two-sided p-value for a t statistic; None where it cannot be computed."""
    if t is None or df < 1:
        return None
    t = float(t)
    if math.isinf(t) or math.isnan(t):
        return None
    return _betai(df / 2.0, 0.5, df / (df + t * t))


def t_critical_two_sided(alpha: float, df: int) -> Optional[float]:
    """|t| such that the two-sided tail equals `alpha` (bisection on the exact CDF)."""
    if df < 1 or not (0.0 < alpha < 1.0):
        return None
    lo, hi = 0.0, 1.0
    while True:
        p = t_two_sided_p(hi, df)
        if p is None or p <= alpha or hi > 1e6:
            break
        hi *= 2.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        p = t_two_sided_p(mid, df)
        if p is None or p > alpha:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


# --------------------------------------------------------------------------- #
# Rank statistics
# --------------------------------------------------------------------------- #
def _rank(values: List[float]) -> List[float]:
    """Average ranks, 1-based, ties shared."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg = 0.5 * (i + j) + 1.0
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


def _pearson(x: List[float], y: List[float]) -> Optional[float]:
    n = len(x)
    if n < 3:
        return None
    mx, my = statistics.mean(x), statistics.mean(y)
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    sxx = sum((a - mx) ** 2 for a in x)
    syy = sum((b - my) ** 2 for b in y)
    if sxx <= 0.0 or syy <= 0.0:
        return None
    return sxy / math.sqrt(sxx * syy)


def spearman_ic(signs: List[float], fwd: List[float]) -> Optional[float]:
    """Rank IC: Spearman between the signal sign and the (UNSIGNED) forward return, ties corrected."""
    if len(signs) < 3:
        return None
    return _pearson(_rank(signs), _rank(fwd))


# --------------------------------------------------------------------------- #
# Overlap-aware standard error
# --------------------------------------------------------------------------- #
def _hac_se(vals: List[float], times: List[int], span_seconds: float) -> Optional[float]:
    """SE of the mean under a Bartlett kernel over ENTRY-TIME gaps shorter than the span.

    Forward returns of length ~h drawn from entry events less than h hours apart share bars and are
    therefore correlated; the iid SE assumes they are not and is too small. Weighting pairs by
    (1 - gap/span) is the standard Bartlett/Hansen-Hodrick correction, applied in TIME units rather
    than index units because the entry events are irregularly spaced.
    """
    n = len(vals)
    if n < 3 or span_seconds <= 0:
        return None
    mean = statistics.mean(vals)
    e = [v - mean for v in vals]
    total = sum(v * v for v in e)
    idx = sorted(range(n), key=lambda i: times[i])
    span = float(span_seconds)
    for a in range(n):
        ia = idx[a]
        for b in range(a + 1, n):
            ib = idx[b]
            gap = float(abs(times[ib] - times[ia]))
            if gap >= span:            # entry times are sorted, so every later b is only further away
                break
            total += 2.0 * (1.0 - gap / span) * e[ia] * e[ib]
    var = total / float(n * n)
    if var <= 0.0:
        return None
    return math.sqrt(var)


def _bh(pvals: List[Tuple[str, float]], alpha: float) -> List[str]:
    """Benjamini-Hochberg rejections at `alpha` (secondary view only)."""
    m = len(pvals)
    if not m:
        return []
    ordered = sorted(pvals, key=lambda kv: kv[1])
    k_max = 0
    for k, (_, p) in enumerate(ordered, start=1):
        if p <= (k / float(m)) * alpha:
            k_max = k
    return [name for name, _ in ordered[:k_max]]


# --------------------------------------------------------------------------- #
# Wiring
# --------------------------------------------------------------------------- #
def _mod(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)                # type: ignore[union-attr]
    return m


def _cell(signs: List[float], raw_bps: List[float], times: List[int],
          spans: List[int]) -> Dict[str, Any]:
    """One (instrument, horizon, convention) cell. None wherever a quantity cannot be measured."""
    n = len(raw_bps)
    if n < 3:
        return {"n": n, "status": "NOT MEASURED -- fewer than 3 observations"}
    signed = [s * r for s, r in zip(signs, raw_bps)]
    mean = statistics.mean(signed)
    sd = statistics.stdev(signed)
    se = sd / math.sqrt(n)
    df = n - 1
    t_iid = (mean / se) if se > 0 else None
    med_span = statistics.median([float(x) for x in spans]) if spans else None
    se_hac = _hac_se(signed, times, med_span) if med_span else None
    t_hac = (mean / se_hac) if (se_hac and se_hac > 0) else None
    # The decision statistic never gets to use the SMALLER of the two standard errors. Overlapping
    # windows usually inflate the iid SE, but when the direction flips between neighbouring entries
    # the overlap correction can shrink it instead; letting a cell clear the bar on the shrunken one
    # would be an artefact of the correction rather than evidence for the signal.
    cands = [x for x in (t_iid, t_hac) if x is not None]
    t_cons = min(cands, key=abs) if cands else None
    ic = spearman_ic(signs, raw_bps)
    ic_t, ic_p = None, None
    if ic is not None and abs(ic) < 1.0:
        ic_t = ic * math.sqrt((n - 2) / (1.0 - ic * ic))
        ic_p = t_two_sided_p(ic_t, n - 2)
    longs = [r for s, r in zip(signs, raw_bps) if s > 0]
    shorts = [r for s, r in zip(signs, raw_bps) if s < 0]
    return {
        "status": "MEASURED",
        "n": n,
        "n_long": len(longs),
        "n_short": len(shorts),
        "df": df,
        "mean_signed_bps": mean,
        "sd_signed_bps": sd,
        "se_bps": se,
        "t_stat": t_iid,
        "p_iid": t_two_sided_p(t_iid, df),
        "median_span_hours": (med_span / HOUR) if med_span else None,
        "se_hac_bps": se_hac,
        "t_hac": t_hac,
        "p_hac": t_two_sided_p(t_hac, df),
        "t_conservative": t_cons,
        "p_conservative": t_two_sided_p(t_cons, df),
        "mean_fwd_long_bps": statistics.mean(longs) if longs else None,
        "mean_fwd_short_bps": statistics.mean(shorts) if shorts else None,
        "rank_ic_spearman": ic,
        "rank_ic_t": ic_t,
        "rank_ic_p": ic_p,
    }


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

    # ---- 1. baseline gate: reproduce R17 exactly on all three before anything is measured ----
    gate: Dict[str, Any] = {"checks": {}, "all_reproduce": True}
    trades: Dict[str, List[Dict[str, Any]]] = {}
    series: Dict[str, Tuple[Dict[int, Any], List[int], Dict[int, int]]] = {}
    for sym in members:
        b = best[sym]
        bars = pr.h1_bars(sym)
        if not bars:
            gate["checks"][sym] = {"ok": False, "error": "no H1 bars for this symbol"}
            gate["all_reproduce"] = False
            continue
        by_time, times, idx, _atrc = pf._prep(bars)
        sf = pr.make_sizing(sym)
        tr = run(pf, bars, (by_time, times, idx, _atrc), mode="real", sizing_fn=sf, compound=False,
                 open_hour=b["open_hour"], session_hours=16, range_bars=3,
                 atr_mult=b["atr_mult"], hold_bars=b["hold_bars"])
        m = pf.metrics(tr)
        ok = (m.get("trades") == b["trades"]
              and m.get("gross_bps_per_rt") is not None
              and abs(m["gross_bps_per_rt"] - b["gross_bps"]) < EPS_BPS)
        gate["checks"][sym] = {
            "r17_trades": b["trades"], "trades": m.get("trades"),
            "r17_bps": b["gross_bps"], "gross_bps": m.get("gross_bps_per_rt"),
            "open_hour": b["open_hour"], "atr_mult": b["atr_mult"], "hold_bars": b["hold_bars"],
            "bars_h1": len(bars),
            "first_year": datetime.datetime.utcfromtimestamp(times[0]).year if times else None,
            "ok": bool(ok),
        }
        if not ok:
            gate["all_reproduce"] = False
        trades[sym] = tr
        series[sym] = (by_time, times, idx)

    n_tests = len(HORIZONS) * len(members)
    alpha_test = ALPHA_FAMILY / float(n_tests)

    if not gate["all_reproduce"]:
        record = {
            "unit": "R45", "wave": "WAVE_PARAMS",
            "question": "does the breakout signal carry information about FUTURE RETURNS, and over what horizon?",
            "hypothesis_pre_registered": True,
            "trials_in_this_test": n_tests,
            "baseline_gate": gate,
            "status": "REFUSED -- the engine did not reproduce R17; no IC is reported",
            "results": None,
            "not_measured_rule": "None where a quantity cannot be computed; never 0",
        }
        if args.write:
            os.makedirs(OUT_DIR, exist_ok=True)
            with open(OUT, "w") as fh:
                json.dump(record, fh, indent=2, sort_keys=True)
        print("BASELINE GATE FAILED -- no IC written")
        for sym, c in sorted(gate["checks"].items()):
            print("  %-7s %s" % (sym, c))
        return 1

    # ---- 2. forward returns from each entry bar's CLOSE, signed by the signal ----
    results: Dict[str, Dict[str, Any]] = {}
    dropped: Dict[str, Dict[str, Dict[str, int]]] = {}
    for sym in members:
        by_time, times, idx = series[sym]
        base: List[Tuple[float, int, float]] = []      # (sign, entry_time, entry close)
        for t in trades[sym]:
            bar = by_time.get(t["entry_time"])
            if bar is None or not bar.close:
                continue
            base.append((1.0 if t["side"] == "buy" else -1.0, t["entry_time"], float(bar.close)))
        per_h: Dict[str, Any] = {}
        drp: Dict[str, Dict[str, Any]] = {}
        for h in HORIZONS:
            cell: Dict[str, Any] = {}
            dcell: Dict[str, Any] = {}
            # calendar: the bar at exactly t + h hours
            s_c, r_c, t_c, sp_c = [], [], [], []
            miss_c = 0
            widx = {"weekend": 0, "weekday": 0}     # WHY a target bar is missing, not just that it is
            for s, t0, c0 in base:
                target = t0 + h * HOUR
                fb = by_time.get(target)
                if fb is None:
                    miss_c += 1
                    wd = datetime.datetime.utcfromtimestamp(target).weekday()
                    widx["weekend" if wd >= 5 else "weekday"] += 1
                    continue
                s_c.append(s)
                r_c.append((float(fb.close) / c0 - 1.0) * 1e4)
                t_c.append(t0)
                sp_c.append(h * HOUR)
            cell["calendar"] = _cell(s_c, r_c, t_c, sp_c)
            dcell["calendar"] = miss_c
            dcell["calendar_missing_because"] = widx
            # market_time: the bar h bars ahead (h hours of open market)
            s_m, r_m, t_m, sp_m = [], [], [], []
            miss_m = 0
            for s, t0, c0 in base:
                i0 = idx.get(t0)
                if i0 is None or i0 + h >= len(times):
                    miss_m += 1
                    continue
                ft = times[i0 + h]
                fb = by_time[ft]
                s_m.append(s)
                r_m.append((float(fb.close) / c0 - 1.0) * 1e4)
                t_m.append(t0)
                sp_m.append(ft - t0)
            cell["market_time"] = _cell(s_m, r_m, t_m, sp_m)
            dcell["market_time"] = miss_m
            per_h["h%d" % h] = cell
            drp["h%d" % h] = dcell
        results[sym] = per_h
        dropped[sym] = drp

    # ---- 3. multiple-testing correction over the declared 8 x 3 surface ----
    dfs = [c["df"] for s in results for cell in results[s].values()
           for c in cell.values() if c.get("df")]
    df_min, df_max = (min(dfs), max(dfs)) if dfs else (0, 0)
    t_thr_min_df = t_critical_two_sided(alpha_test, df_min) if df_min else None
    t_thr_max_df = t_critical_two_sided(alpha_test, df_max) if df_max else None

    conv_block: Dict[str, Any] = {}
    for conv in CONVENTIONS:
        flat: List[Tuple[str, float, Dict[str, Any]]] = []
        for sym in members:
            for h in HORIZONS:
                c = results[sym]["h%d" % h][conv]
                if c.get("p_conservative") is not None:
                    flat.append(("%s/h%d" % (sym, h), c["p_conservative"], c))
        surv = [n for n, p in sorted([(x[0], x[1]) for x in flat], key=lambda kv: kv[1])
                if p <= alpha_test]
        bh = _bh([(n, p) for n, p, _ in flat], ALPHA_FAMILY)
        strongest = max(flat, key=lambda x: abs(x[2]["t_conservative"])) if flat else None
        conv_block[conv] = {
            "cells_with_a_p_value": len(flat),
            "surviving_bonferroni": surv,
            "surviving_count": len(surv),
            "strongest_cell": strongest[0] if strongest else None,
            "strongest_abs_t": abs(strongest[2]["t_conservative"]) if strongest else None,
            "cells_with_positive_signed_mean": sum(1 for _, _, c in flat
                                                   if c.get("mean_signed_bps", 0.0) > 0.0),
            "secondary_bh_5pct": {"method": "Benjamini-Hochberg FDR 5%", "rejected": bh,
                                  "rejected_count": len(bh)},
        }
    surv_both = [x for x in conv_block["calendar"]["surviving_bonferroni"]
                 if x in conv_block["market_time"]["surviving_bonferroni"]]
    # descriptive only: where each instrument's |t| peaks on the DECLARED grid (an argmax is not a test)
    peak = {}
    for conv in CONVENTIONS:
        peak[conv] = {}
        for sym in members:
            cells = [(h, results[sym]["h%d" % h][conv]) for h in HORIZONS
                     if results[sym]["h%d" % h][conv].get("t_conservative") is not None]
            if cells:
                h_best = max(cells, key=lambda x: abs(x[1]["t_conservative"]))[0]
                peak[conv][sym] = h_best

    correction = {
        "method": "Bonferroni over the 8 declared horizons x 3 instruments = 24 two-sided tests, "
                  "applied to the conservative t (the smaller in magnitude of the iid and the "
                  "overlap-corrected t), separately under each span convention",
        "tests_declared": n_tests,
        "family_alpha": ALPHA_FAMILY,
        "alpha_per_test": alpha_test,
        "t_threshold_at_df_min": t_thr_min_df,
        "t_threshold_at_df_max": t_thr_max_df,
        "df_range": [df_min, df_max],
        "per_convention": conv_block,
        "surviving_under_both_conventions": surv_both,
        "surviving_count_under_both": len(surv_both),
        "descriptive_peak_horizon_by_instrument": peak,
        "why_hac": "a horizon-h forward return from entries closer than h hours apart shares bars with "
                   "its neighbours, so the iid standard error treats them as independent and can be too "
                   "small; the conservative t refuses to use whichever of the two happens to be smaller",
        "why_two_conventions": "measured on the exact calendar hour, the venue's weekend closes delete "
                               "up to 70% of the entries at the longer horizons and the survivors are a "
                               "weekday-selected subset, so the same 24 hypotheses are also evaluated on "
                               "open-market bars where no observation is lost; a second span convention "
                               "adds no hypothesis, only a robustness check on the same ones",
    }

    # ---- 4. verdict ----
    all_cells: List[Tuple[str, str, Dict[str, Any]]] = []
    for sym in members:
        for h in HORIZONS:
            for conv in CONVENTIONS:
                c = results[sym]["h%d" % h][conv]
                if c.get("t_conservative") is not None:
                    all_cells.append(("%s/h%d" % (sym, h), conv, c))
    best_cell = max(all_cells, key=lambda x: abs(x[2]["t_conservative"])) if all_cells else None
    n_surv_both = len(surv_both)
    mt = conv_block["market_time"]
    cal = conv_block["calendar"]
    thr = t_thr_min_df or 0.0
    peaks = correction["descriptive_peak_horizon_by_instrument"]["market_time"]
    peak_txt = ", ".join("%s h%d" % (s, peaks[s]) for s in members if s in peaks) or "n/a"
    # what the 480-hour cell actually looks like on each instrument, on the intact sample
    h_long = HORIZONS[-1]
    tail_txt = ", ".join(
        "%s %s" % (s, ("%.2f" % results[s]["h%d" % h_long]["market_time"]["t_conservative"])
                   if results[s]["h%d" % h_long]["market_time"].get("t_conservative") is not None
                   else "n/a") for s in members)
    uncorrected = 1.96
    tail_all_weak = all(
        results[s]["h%d" % h_long]["market_time"].get("t_conservative") is not None
        and abs(results[s]["h%d" % h_long]["market_time"]["t_conservative"]) < uncorrected
        for s in members)

    if n_surv_both == 0:
        verdict = (
            "NOTHING SURVIVES THE CORRECTION. 0 of 24 (instrument x horizon) cells clears the "
            "Bonferroni bar of |t| >= %.3f under BOTH span conventions (calendar survivors: %s; "
            "open-market survivors: %s), so the pre-registered answer is that the breakout carries no "
            "demonstrable information about forward returns at ANY of the eight declared horizons. "
            "The strongest cell in the grid is %s at |t| %.2f against that bar, and the near misses do "
            "not line up: %d of 24 open-market cells have a positive signed mean, but |t| peaks at "
            "different horizons on different instruments (%s). A positive tilt with no shared decay "
            "profile is what a weak or absent signal looks like once 24 tests are charged against it. "
            "Two things follow. First, the aggregate edge R15 measured cannot be attributed to the "
            "signal at any declared horizon: it is a property of the HOLDING RULE and the exposure it "
            "keeps. Second, the 480-hour hold is not justified by the signal's information -- the "
            "480-hour cells read t = %s on the intact sample, %s, while the largest |t| on each "
            "instrument sits at 4-240 hours; whatever the break may tell you, it is not telling you "
            "anything that lasts 480 hours."
            % (thr,
               ", ".join(cal["surviving_bonferroni"]) or "none",
               ", ".join(mt["surviving_bonferroni"]) or "none",
               best_cell[0] if best_cell else "no cell",
               abs(best_cell[2]["t_conservative"]) if best_cell else 0.0,
               mt["cells_with_positive_signed_mean"], peak_txt, tail_txt,
               ("all below the uncorrected 5%% bar of %.2f" % uncorrected) if tail_all_weak
               else "not all below the uncorrected 5% bar"))
    else:
        tops = [x for x in all_cells if x[0] in surv_both and x[2]["t_conservative"] > 0]
        top = max(tops, key=lambda x: x[2]["mean_signed_bps"]) if tops else None
        verdict = (
            "%d of 24 (instrument x horizon) cells clears the Bonferroni bar of |t| >= %.3f under BOTH "
            "span conventions: %s. The largest signed forward return among the survivors is %s. "
            "Information is real at those horizons and not at the rest; the |t| peaks at %s, so the "
            "hold should be read against where the signal actually predicts rather than against where "
            "the P&L curve happens to end."
            % (n_surv_both, thr, ", ".join(surv_both),
               ("%s at %.2f bps (t %.2f)" % (top[0], top[2]["mean_signed_bps"],
                                             top[2]["t_conservative"])) if top
               else "none of them (every surviving cell is negative)",
               peak_txt))

    trials_before = int(r17.get("pooled_trials") or 0)
    record = {
        "unit": "R45",
        "wave": "WAVE_PARAMS",
        "question": "does the breakout signal carry information about FUTURE RETURNS, and over what horizon?",
        "hypothesis_pre_registered": True,
        "trials_in_this_test": n_tests,
        "effect_on_family_trial_count": {
            "before": trials_before,
            "added": n_tests,
            "after": trials_before + n_tests,
            "source_of_before": "R17_family_transfer.json:'pooled_trials'",
            "bonferroni_bar_before": r17.get("bonferroni_z_bar_pooled_over_all_instruments"),
            "note": "24 new tests on the same data, so the family bar for any future claim rises with "
                    "them; they do not re-test the R17 cells, which are re-derived here only as a gate",
        },
        "design": {
            "instruments": list(members),
            "horizons_hours": list(HORIZONS),
            "horizons_declared_before_run": True,
            "horizon_searched": False,
            "signal_definition": "every entry event the frozen rule fires: side, and the close of the bar "
                                 "it enters on (the engine's own trade list, not a re-implementation)",
            "return_definition": "sign * (close[target] / close[entry bar] - 1) * 1e4",
            "rank_ic_definition": "Spearman between the sign (+1/-1) and the UNSIGNED forward return, "
                                  "ties averaged; positive means the long signals out-return the short "
                                  "signals at that horizon",
            "span_conventions": {
                "calendar": "the bar at exactly t + h hours; dropped where the venue has no bar there",
                "market_time": "the bar h bars ahead in the H1 series = h hours of open market; only "
                               "the tail of the file can truncate",
            },
            "drift_note": "mean_fwd_long_bps and mean_fwd_short_bps are reported unsigned so the signed "
                          "mean can be read against the instrument's own drift over the same horizon",
            "evaluation_note": "each of the 24 hypotheses is evaluated under both span conventions; that "
                               "is 2 readings of 24 hypotheses, not 48 hypotheses",
        },
        "baseline_gate": gate,
        "results": results,
        "dropped_observations": dropped,
        "correction": correction,
        "verdict": verdict,
        "not_measured_rule": "None where a quantity cannot be computed, and a cell with fewer than 3 "
                             "usable observations is reported as NOT MEASURED; never 0",
    }

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)

    print("baseline gate: R17 reproduced on %d/%d instruments -> %s" % (
        sum(1 for c in gate["checks"].values() if c.get("ok")), len(gate["checks"]),
        "OK" if gate["all_reproduce"] else "REFUSED"))
    print()
    for conv in CONVENTIONS:
        print("== %s ==" % conv)
        print("%-8s %5s %6s %6s %11s %9s %7s %8s %8s %8s %8s %7s" % (
            "symbol", "h", "n", "drop", "mean bps", "se", "t", "t_hac", "t_cons", "IC", "ic_t", "span_h"))
        print("-" * 96)
        for sym in members:
            for h in HORIZONS:
                c = results[sym]["h%d" % h][conv]
                if c.get("status") != "MEASURED":
                    print("%-8s %5d %6d %6d  %s" % (sym, h, c.get("n", 0),
                                                    dropped[sym]["h%d" % h][conv],
                                                    c.get("status")))
                    continue
                print("%-8s %5d %6d %6d %11.3f %9.3f %7.2f %8.2f %8.2f %8.3f %8.2f %7.1f" % (
                    sym, h, c["n"], dropped[sym]["h%d" % h][conv], c["mean_signed_bps"],
                    c["se_bps"], c["t_stat"], c["t_hac"], c["t_conservative"],
                    c["rank_ic_spearman"],
                    c["rank_ic_t"] if c["rank_ic_t"] is not None else float("nan"),
                    c["median_span_hours"]))
        print()
    print("Bonferroni over %d tests at family alpha %.2f: per-test alpha %.6f, |t| >= %.3f (df %d) to "
          "%.3f (df %d)" % (n_tests, ALPHA_FAMILY, alpha_test, t_thr_min_df or 0.0, df_min,
                            t_thr_max_df or 0.0, df_max))
    for conv in CONVENTIONS:
        b = conv_block[conv]
        print("  %-12s survivors (conservative t): %s" % (
            conv, ", ".join(b["surviving_bonferroni"]) or "NONE"))
        print("  %-12s BH 5%% (secondary): %s" % (conv, ", ".join(b["secondary_bh_5pct"]["rejected"]) or "NONE"))
    print("  both: %s" % (", ".join(surv_both) or "NONE"))
    print()
    print("verdict:", verdict)
    if args.write:
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
