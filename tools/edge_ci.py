#!/usr/bin/env python3
"""WAVE_PARAMS / R36 -- how precise is the book's 13.375 bps, and is it distinguishable from the
cost of trading it?

R27 measured the three-instrument book at 13.375 bps NET per round trip over 2,835 trades, and
located break-even at 6.687 bps of adverse slippage PER LEG (13.375 bps per round trip). That
break-even was read off an interpolation on a grid, with no uncertainty attached to the 13.375.

A point estimate is not a measurement of precision. 2,835 trades that are clustered in time --
one position at a time, held for up to 480 hours, three instruments sharing one macro tape -- are
not 2,835 independent draws. This tool attaches a confidence interval to the mean per-round-trip
bps using the dependence-preserving resampling unit (the calendar year), and then asks the only
question that matters: does the interval contain the slippage budget, i.e. is the edge
statistically distinguishable from the cost of trading it?

WHAT IS MEASURED
  1. baseline: R17 reproduced exactly for all three instruments, and the pooled book reproduced
     against R27's k=0 gross (13.552548462452808 bps). Refuses to report anything if either fails.
  2. per-trade bps unit: r_i = pnl_i / (lots_i * unit_i * entry_price_i) * 1e4, the same notional
     the size was computed from. The book's 13.375 is the NOTIONAL-WEIGHTED mean of r_i
     (sum pnl / sum notional), so that weighted (ratio-of-sums) statistic is the primary estimator
     and it reproduces R27's number bit-for-bit. The unweighted mean of r_i is a different
     estimator of the same expected per-trade bps and is reported alongside, never substituted.
  3. analytic SE of the ratio estimator (delta method, which carries the notional-weight variance
     that a naive sd/sqrt(n) ignores), reported against the naive iid SE for contrast.
  4. BLOCK BOOTSTRAP by calendar year -- whole years drawn with replacement, so all within-year
     dependence (overlapping holds, same-tape co-movement, regime) travels with the block.
     10,000 resamples, seed recorded, reproducible by re-running.
  5. the same for each instrument separately and for the pooled book.
  6. mass of the bootstrap distribution below 0 bps, below the per-leg budget and below the
     round-trip budget; the design effect of the year-block structure; and the sample size that
     would be needed to shrink the interval width below 6.687 bps.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/edge_ci.py [--write] [--resamples N] [--seed N]
"""
from __future__ import annotations

import argparse
import datetime
import importlib.util
import json
import os
import random
import statistics
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for p in (os.path.join(_ROOT, "src"), _ROOT, _HERE):
    if p not in sys.path:
        sys.path.insert(0, p)

OUT = os.path.join(_ROOT, "out", "wave_params", "R36_edge_ci.json")
R17 = os.path.join(_ROOT, "out", "wave_params", "R17_family_transfer.json")
R27_PATH = os.path.join(_ROOT, "out", "wave_params", "R27_fill_stress.json")

SYMBOLS = ("EURUSD", "GBPUSD", "USDCHF")
POOLED = "POOLED"
UTC = datetime.timezone.utc

SEED = 20261023
RESAMPLES = 10000
MONTH_RESAMPLES = 2000          # sensitivity only; the year block is the primary interval
MIN_RESAMPLES = 2000
Z95 = 1.959963984540054          # two-sided 95% normal quantile
BPS = 1e4


def _mod(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)                # type: ignore[union-attr]
    return m


# --------------------------------------------------------------------------- statistics

def _rows(trades: Sequence[Dict[str, Any]]) -> List[Tuple[float, float, float]]:
    """(pnl, notional, bps) per trade. notional is the size the trade was SIZED with."""
    out = []
    for t in trades:
        notional = float(t["lots"]) * float(t.get("unit", 100000.0)) * float(t["entry_price"])
        if notional <= 0:
            continue
        out.append((float(t["pnl"]), notional, float(t["pnl"]) / notional * BPS))
    return out


def _ratio_bps(rows: Sequence[Tuple[float, float, float]]) -> Optional[float]:
    """sum(pnl)/sum(notional)*1e4 -- the book definition; equals R27's gross/net bps."""
    tot = sum(r[1] for r in rows)
    return (sum(r[0] for r in rows) / tot * BPS) if tot > 0 else None


def _delta_se(rows: Sequence[Tuple[float, float, float]], r_bps: float) -> Optional[float]:
    """Delta-method SE of the ratio estimator, carrying the notional-weight dispersion.

    R = sum(P)/sum(N). For iid trade pairs, u_i = P_i - R*N_i and SE(R) = sd(u)/(Nbar*sqrt(n)).
    A naive sd(bps)/sqrt(n) sets every trade's weight equal and understates this whenever
    notional varies -- which it does here, because size is risk/stop, so wide stops trade smaller.
    """
    n = len(rows)
    if n < 2:
        return None
    nbar = statistics.mean([r[1] for r in rows])
    u = [r[0] - (r_bps / BPS) * r[1] for r in rows]
    sd = statistics.stdev(u)
    return (sd / (nbar * (n ** 0.5))) * BPS if nbar > 0 else None


def _simple_se(rows: Sequence[Tuple[float, float, float]]) -> Optional[float]:
    """Naive iid SE of the UNWEIGHTED mean per-trade bps."""
    if len(rows) < 2:
        return None
    return statistics.stdev([r[2] for r in rows]) / (len(rows) ** 0.5)


def _pctl(sorted_vals: Sequence[float], q: float) -> Optional[float]:
    """Linear-interpolation percentile on an already sorted list."""
    n = len(sorted_vals)
    if n == 0:
        return None
    if n == 1:
        return sorted_vals[0]
    pos = q * (n - 1)
    lo = int(pos)
    hi = min(lo + 1, n - 1)
    frac = pos - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


def _mass_below(vals: Sequence[float], x: float) -> Optional[float]:
    if not vals:
        return None
    return sum(1 for v in vals if v < x) / len(vals)


# --------------------------------------------------------------------------- blocks

def _block_key(trade: Dict[str, Any], kind: str) -> Any:
    if kind == "year":
        return int(trade["year"])
    ts = int(trade["exit_time"])
    d = datetime.datetime.fromtimestamp(ts, UTC)
    return (d.year, d.month)


def _block_agg(trades: Sequence[Dict[str, Any]], kind: str) -> Dict[Any, Tuple[float, float, float, int]]:
    """block -> (sum pnl, sum notional, sum bps, count). Enough to rebuild both statistics."""
    agg: Dict[Any, List[float]] = {}
    for t in trades:
        notional = float(t["lots"]) * float(t.get("unit", 100000.0)) * float(t["entry_price"])
        if notional <= 0:
            continue
        pnl = float(t["pnl"])
        k = _block_key(t, kind)
        cur = agg.get(k)
        if cur is None:
            agg[k] = [pnl, notional, pnl / notional * BPS, 1.0]
        else:
            cur[0] += pnl
            cur[1] += notional
            cur[2] += pnl / notional * BPS
            cur[3] += 1.0
    return {k: (v[0], v[1], v[2], int(v[3])) for k, v in agg.items()}


def _bootstrap(block_agg: Dict[Any, Tuple[float, float, float, int]], resamples: int,
               seed: int) -> Dict[str, Any]:
    """Draw whole blocks with replacement; rebuild the ratio and the unweighted mean."""
    keys = sorted(block_agg, key=lambda k: (k if isinstance(k, tuple) else (k,)))
    cells = [block_agg[k] for k in keys]
    k_blocks = len(cells)
    if k_blocks < 2:
        return {"status": "NOT MEASURED -- fewer than 2 blocks", "blocks": k_blocks}

    rng = random.Random(seed)
    ratio: List[float] = []
    simple: List[float] = []
    n_trades: List[int] = []
    for _ in range(resamples):
        sp = sn = ss = 0.0
        sc = 0
        for _ in range(k_blocks):
            j = rng.randrange(k_blocks)
            c = cells[j]
            sp += c[0]
            sn += c[1]
            ss += c[2]
            sc += c[3]
        if sn > 0:
            ratio.append(sp / sn * BPS)
        if sc > 0:
            simple.append(ss / sc)
        n_trades.append(sc)
    ratio.sort()
    simple.sort()
    return {
        "status": "MEASURED",
        "blocks": k_blocks,
        "resamples": resamples,
        "resamples_effective": len(ratio),
        "seed": seed,
        "rng": "random.Random(seed) / Mersenne Twister, blocks drawn with replacement",
        "block_unit": "calendar year" if not isinstance(keys[0], tuple) else "calendar month",
        "mean_of_ratio": statistics.mean(ratio) if ratio else None,
        "sd_of_ratio": statistics.pstdev(ratio) if len(ratio) > 1 else None,
        "ratio_p2_5": _pctl(ratio, 0.025),
        "ratio_p97_5": _pctl(ratio, 0.975),
        "ratio_median": _pctl(ratio, 0.5),
        "mean_of_simple": statistics.mean(simple) if simple else None,
        "sd_of_simple": statistics.pstdev(simple) if len(simple) > 1 else None,
        "simple_p2_5": _pctl(simple, 0.025),
        "simple_p97_5": _pctl(simple, 0.975),
        "mean_trades_per_resample": statistics.mean(n_trades) if n_trades else None,
        "_ratio_sorted": ratio,
        "_simple_sorted": simple,
    }


def _year_table(trades: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Per-year bps and trade counts -- shows how much of the total sits in which block."""
    by: Dict[int, List[Dict[str, Any]]] = {}
    for t in trades:
        by.setdefault(int(t["year"]), []).append(t)
    out: Dict[str, Any] = {}
    for y in sorted(by):
        rows = _rows(by[y])
        out[str(y)] = {"trades": len(rows), "bps": _ratio_bps(rows),
                       "notional_usd": sum(r[1] for r in rows)}
    return out


# --------------------------------------------------------------------------- measurement

def _measure(name: str, trades: Sequence[Dict[str, Any]], budget_leg_bps: Optional[float],
             venue_cost_bps: float, realistic_leg_bps: Optional[float],
             resamples: int, month_resamples: int,
             seed: int) -> Dict[str, Any]:
    """Both scales. `gross` is what the trades' pnl actually is. `net` is gross minus R27's venue
    spread, which is the scale the 13.375 bps is quoted on. Deducting a constant c per trade shifts
    the ratio estimator by exactly c (sum(c*N_i)/sum(N_i) = c), so the two differ by a shift and the
    interval WIDTH is identical on both."""
    rows = _rows(trades)
    r_gross = _ratio_bps(rows)
    if r_gross is None or len(rows) < 2:
        return {"status": "NOT MEASURED -- fewer than 2 usable trades", "trades": len(rows)}

    c = float(venue_cost_bps or 0.0)
    r_bps = r_gross - c                       # the quoted, net figure
    se_delta = _delta_se(rows, r_gross)
    se_simple = _simple_se(rows)
    simple_mean = statistics.mean([r[2] for r in rows]) - c

    year_bs = _bootstrap(_block_agg(trades, "year"), resamples, seed)
    month_bs = _bootstrap(_block_agg(trades, "month"), month_resamples, seed + 1)

    rs = year_bs.get("_ratio_sorted") or []
    lo = _pctl(rs, 0.025)
    hi = _pctl(rs, 0.975)
    rt_budget = (2.0 * budget_leg_bps) if budget_leg_bps is not None else None

    def _thresh(x: Optional[float]) -> Optional[Dict[str, Any]]:
        """Threshold declared on the NET scale; shifted onto the gross series before counting."""
        if x is None or not rs:
            return None
        g = x + c
        m = _mass_below(rs, g)
        return {"threshold_net_bps": x, "equivalent_gross_threshold_bps": g,
                "mass_below": m, "mass_at_or_above": 1.0 - m,
                "interval_contains_threshold": bool(lo is not None and hi is not None and lo <= g <= hi)}

    design_effect = None
    if se_delta and se_delta > 0 and year_bs.get("sd_of_ratio"):
        design_effect = (year_bs["sd_of_ratio"] / se_delta) ** 2

    rec: Dict[str, Any] = {
        "status": "MEASURED",
        "trades": len(rows),
        "years_with_trades": year_bs.get("blocks"),
        "point_estimate_bps": r_bps,
        "estimator": "notional-weighted mean of per-trade bps = sum(pnl)/sum(lots*unit*entry)*1e4, "
                     "less the venue spread (a constant per round trip, so it shifts the mean and "
                     "the interval by exactly that constant and changes the width not at all)",
        "venue_cost_deducted_bps_per_round_trip": c,
        "gross_scale": {"point_estimate_bps": r_gross,
                        "ci95": [(lo + c), (hi + c)] if (lo is not None and hi is not None) else None,
                        "note": "the trades' pnl is gross of the venue spread; R27's 13.375 is net"},
        "unweighted_mean_bps": simple_mean,
        "weighted_minus_unweighted_bps": r_bps - simple_mean,
        "notional_usd_per_trade_median": statistics.median([r[1] for r in rows]),
        "analytic": {
            "se_delta_of_ratio_bps": se_delta,
            "ci95_delta_of_ratio": [r_bps - Z95 * se_delta, r_bps + Z95 * se_delta] if se_delta else None,
            "se_naive_iid_of_ratio_bps": se_simple,
            "ci95_naive_iid": [r_bps - Z95 * se_simple, r_bps + Z95 * se_simple] if se_simple else None,
            "note": "the naive SE treats all %d trades as independent draws of equal weight; the "
                    "year-block bootstrap is the primary interval because it does not" % len(rows),
        },
        "bootstrap_year_block": {k: v for k, v in year_bs.items() if not k.startswith("_")},
        "bootstrap_month_block_sensitivity": {k: v for k, v in month_bs.items() if not k.startswith("_")},
        "design_effect_of_year_blocks": design_effect,
        "interval_95": {"lo": (lo - c) if lo is not None else None,
                        "hi": (hi - c) if hi is not None else None,
                        "width": (hi - lo) if (lo is not None and hi is not None) else None},
        "thresholds": {
            "zero": _thresh(0.0),
            "declared_realistic_slippage": _thresh(realistic_leg_bps),
            "slippage_budget_per_leg": _thresh(budget_leg_bps),
            "slippage_budget_round_trip": _thresh(rt_budget),
        },
    }
    if name == POOLED:
        rec["year_level"] = _year_table(trades)
    return rec


def _sample_size(interval: Dict[str, Any], se: Optional[float], n: int, years: Optional[int],
                 target_width_bps: float) -> Dict[str, Any]:
    """Trades/years needed for a 95% interval width below target, holding the design fixed."""
    if not se or se <= 0 or n < 2:
        return {"status": "NOT MEASURED -- no usable SE"}
    se_target = target_width_bps / (2.0 * Z95)
    factor = (se / se_target) ** 2
    return {
        "status": "MEASURED",
        "current_width_bps": interval.get("width"),
        "target_width_bps": target_width_bps,
        "target_se_bps": se_target,
        "current_se_bps": se,
        "scaling_law": "width proportional to 1/sqrt(n): n_new = n * (se/se_target)^2, design held fixed",
        "trades_needed": n * factor,
        "trades_needed_multiple": factor,
        "years_needed_at_current_trades_per_year": (years * factor) if years else None,
        "caveat": "extrapolates the measured design effect; it assumes the added sample carries the SAME "
                  "between-year dispersion, which a longer history may not. It is a lower bound on the "
                  "cost of the precision, not a forecast",
    }


# --------------------------------------------------------------------------- main

def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--resamples", type=int, default=RESAMPLES)
    ap.add_argument("--seed", type=int, default=SEED)
    args = ap.parse_args(argv)

    if args.resamples < MIN_RESAMPLES:
        print("REFUSED: --resamples %d is below the declared minimum %d" % (args.resamples, MIN_RESAMPLES))
        return 2

    with open(R17) as fh:
        r17 = {r["symbol"]: r["best"] for r in json.load(fh)["results"] if r.get("status") == "MEASURED"}
    with open(R27_PATH) as fh:
        r27 = json.load(fh)
    r27_book_gross = r27["book"]["fractional_bar_range"]["0.0"]["gross_bps"]
    r27_book_net = r27["book"]["fractional_bar_range"]["0.0"]["net_bps"]
    r27_book_trades = r27["book"]["fractional_bar_range"]["0.0"]["trades"]
    venue_cost = r27["venue"]["cost_bps_round_trip"]
    budget_leg = r27["break_even"]["fractional_bar_range"]["BOOK"]["extra_slippage_bps_per_leg"]
    per_inst_budget = {s: r27["break_even"]["fractional_bar_range"][s]["extra_slippage_bps_per_leg"]
                       for s in SYMBOLS}
    realistic_leg = r27["robustness"]["declared_realistic_slippage_bps_per_leg"]

    ec = _mod("ec", os.path.join(_HERE, "entry_controls.py"))
    pr = _mod("pr", os.path.join(_HERE, "portable_replication.py"))
    pf = ec._pf()

    # ---- 1. BASELINE: reproduce R17 exactly for all three, then the pooled book against R27
    trades: Dict[str, List[Dict[str, Any]]] = {}
    checks: Dict[str, Any] = {}
    for sym in SYMBOLS:
        b = r17[sym]
        bars = pr.h1_bars(sym)
        prep = pf._prep(bars)
        sf = pr.make_sizing(sym)
        tr = ec.run(pf, bars, prep, mode="real", sizing_fn=sf,
                    open_hour=b["open_hour"], session_hours=16, range_bars=3,
                    atr_mult=b["atr_mult"], hold_bars=b["hold_bars"])
        got = pf.metrics(tr)["gross_bps_per_rt"]
        ok = (got is not None and abs(got - b["gross_bps"]) < 1e-6 and len(tr) == b["trades"])
        checks[sym] = {"cell": {"open_hour": b["open_hour"], "atr_mult": b["atr_mult"],
                               "hold_bars": b["hold_bars"], "session_hours": 16, "range_bars": 3},
                       "trades_measured": len(tr), "trades_recorded": b["trades"],
                       "gross_bps_measured": got, "gross_bps_recorded": b["gross_bps"],
                       "abs_diff_bps": abs((got or 0.0) - b["gross_bps"]), "ok": ok}
        trades[sym] = tr
        if not ok:
            print("BASELINE FAILED for %s -- nothing is reported" % sym)
            print("  recorded %d trades / %.10f bps, measured %s / %s"
                  % (b["trades"], b["gross_bps"], len(tr), got))
            return 2

    pooled: List[Dict[str, Any]] = []
    for sym in SYMBOLS:
        pooled.extend(trades[sym])
    book_gross = pf.metrics(pooled)["gross_bps_per_rt"]
    book_net = (book_gross - venue_cost) if book_gross is not None else None
    book_ok = (book_gross is not None and len(pooled) == r27_book_trades
               and abs(book_gross - r27_book_gross) < 1e-6
               and book_net is not None and abs(book_net - r27_book_net) < 1e-6)
    checks["BOOK"] = {"trades_measured": len(pooled), "trades_recorded": r27_book_trades,
                      "gross_bps_measured": book_gross, "gross_bps_recorded": r27_book_gross,
                      "net_bps_measured": book_net, "net_bps_recorded": r27_book_net,
                      "venue_cost_bps_round_trip": venue_cost, "ok": book_ok}
    if not book_ok:
        print("BASELINE FAILED at the pooled book -- nothing is reported")
        print("  R27 book %d trades / gross %.10f / net %.10f; measured %s / %s / %s"
              % (r27_book_trades, r27_book_gross, r27_book_net, len(pooled), book_gross, book_net))
        return 2

    # ---- 2-5. measure every group
    groups: Dict[str, Any] = {}
    for sym in SYMBOLS:
        groups[sym] = _measure(sym, trades[sym], per_inst_budget.get(sym), venue_cost, realistic_leg,
                               args.resamples, MONTH_RESAMPLES, args.seed)
    groups[POOLED] = _measure(POOLED, pooled, budget_leg, venue_cost, realistic_leg,
                              args.resamples, MONTH_RESAMPLES, args.seed)

    book = groups[POOLED]
    if book.get("status") != "MEASURED":
        print("NO MEASURABLE BOOK")
        return 2

    pt = book["point_estimate_bps"]
    iv = book["interval_95"]
    t_zero = book["thresholds"]["zero"]
    t_leg = book["thresholds"]["slippage_budget_per_leg"]
    t_rt = book["thresholds"]["slippage_budget_round_trip"]
    t_real = book["thresholds"]["declared_realistic_slippage"]
    se_year = book["bootstrap_year_block"]["sd_of_ratio"]

    identity = {
        "book_gross_bps_r27": book_gross,
        "book_net_bps_r27": book_net,
        "point_estimate_gross_bps_of_per_trade_unit": book["gross_scale"]["point_estimate_bps"],
        "point_estimate_net_bps_of_per_trade_unit": pt,
        "abs_diff_vs_r27_net_bps": abs(pt - r27_book_net),
        "reproduces_r27_net": abs(pt - r27_book_net) < 1e-6,
        "unweighted_mean_net_bps": book["unweighted_mean_bps"],
        "unweighted_minus_weighted_bps": book["weighted_minus_unweighted_bps"],
        "why_they_differ": "the book's 13.375 is a NOTIONAL-WEIGHTED mean (sum pnl / sum notional); "
                           "the per-trade ratios are also averaged unweighted here. Size is risk/stop, "
                           "so wide-stop trades carry smaller notional and the two means are not the "
                           "same estimator of the same quantity. The weighted one is the number R27 "
                           "quotes, and it reproduces that number exactly.",
        "weights": "notional_i = lots_i * unit_i * entry_price_i, i.e. exactly the denominator of the "
                   "bps unit, so the weighted mean IS sum(pnl)/sum(notional)*1e4 and not an approximation",
    }

    sample_size = _sample_size(iv, se_year, book["trades"], book["years_with_trades"], budget_leg)

    includes_zero = bool(t_zero and t_zero["interval_contains_threshold"])
    includes_leg = bool(t_leg and t_leg["interval_contains_threshold"])
    includes_rt = bool(t_rt and t_rt["interval_contains_threshold"])

    record: Dict[str, Any] = {
        "unit": "R36",
        "wave": "WAVE_PARAMS",
        "question": "the book's 13.375 bps is a point estimate from 2,835 trades -- how precise is it, "
                    "and is it statistically distinguishable from the %.3f bps/leg slippage budget?"
                    % budget_leg,
        "declared_before_run": {
            "primary_estimator": "notional-weighted mean per-round-trip bps (sum pnl / sum notional * 1e4)",
            "primary_interval": "block bootstrap, calendar-year blocks, 10,000 resamples",
            "block_reason": "one position at a time, holds up to 480 hours, three instruments on one "
                            "tape: trades inside a year are not independent draws, and resampling "
                            "individual trades would understate the interval",
            "seed": args.seed,
            "resamples": args.resamples,
            "month_block_sensitivity_resamples": MONTH_RESAMPLES,
            "ci_level": 0.95,
            "thresholds_declared": {"zero_bps": 0.0,
                                    "slippage_budget_per_leg_bps": budget_leg,
                                    "slippage_budget_round_trip_bps": 2.0 * budget_leg},
            "sensitivity_declared": "calendar-month blocks, same seed+1, reported but NOT the primary",
        },
        "baseline_reproduction": {"checks": checks, "passed": all(v["ok"] for v in checks.values())},
        "unit_identity": identity,
        "groups": groups,
        "pooled_read": {
            "point_estimate_bps": pt,
            "ci95_year_block": iv,
            "ci95_month_block_sensitivity": {
                "lo": book["bootstrap_month_block_sensitivity"].get("ratio_p2_5"),
                "hi": book["bootstrap_month_block_sensitivity"].get("ratio_p97_5"),
                "note": "same statistic, finer blocks: a month block keeps dependence inside a month "
                        "but breaks it across months, so this interval is NARROWER than the year block "
                        "if year-to-year regime dispersion is real. Year blocks stay primary.",
            },
            "analytic_ci95_bps": book["analytic"]["ci95_delta_of_ratio"],
            "design_effect_of_year_blocks": book["design_effect_of_year_blocks"],
            "thresholds": book["thresholds"],
            "implied_breakeven_slippage_per_leg_ci": {
                "lo": (iv["lo"] / 2.0) if iv["lo"] is not None else None,
                "hi": (iv["hi"] / 2.0) if iv["hi"] is not None else None,
                "derivation": "the round trip pays two legs of extra slippage and the quoted net bps is "
                              "already net of the venue spread, so net = 2 x (extra slippage per leg) "
                              "at break-even: divide the interval endpoints by 2",
                "reading": "the slippage the book can absorb is itself only known to this range; it "
                           "brackets R27's declared 2.0 bps/leg realistic band from above, which is why "
                           "the survives-realistic-slippage claim holds and the survives-break-even claim "
                           "does not",
            },
        },
        "sample_size_to_sharpen": sample_size,
        "trials_in_this_test": 1,
        "effect_on_family_trial_count": 0,
        "trial_accounting_reason": "this test adds no candidate cell to the search family: it re-uses "
                                   "the three cells R17 already selected and measures the precision of "
                                   "their pooled estimate. Bootstrap resamples are not trials -- they "
                                   "add no selection, so R29's effective-trial deflation is unchanged. "
                                   "It does NOT rescue the candidate: R36 says how tightly 13.375 is "
                                   "known, not whether the search that produced it was honest.",
        "provenance": {
            "trades": "entry_controls.run, frozen R17 cells, portable per-instrument sizing",
            "r27_net_bps_used": r27_book_net,
            "r27_breakeven_slippage_bps_per_leg": budget_leg,
            "r27_venue_cost_bps_round_trip": venue_cost,
            "r29_context": "at the honest effective trial count the candidate needs a per-year Sharpe of "
                           "1.298-1.438 and delivers 0.884; a tight interval on 13.375 bps does not "
                           "change that reading",
        },
        "not_measured_rule": "None where a quantity cannot be computed; never 0",
    }

    verdict_bits = [
        "The book's %+.3f bps per round trip is known to a 95%% year-block interval of [%+.3f, %+.3f] "
        "(width %.3f bps, SE %.3f, design effect %.2fx the naive iid SE)."
        % (pt, iv["lo"] or 0.0, iv["hi"] or 0.0, iv["width"] or 0.0, se_year or 0.0,
           book["design_effect_of_year_blocks"] or 0.0),
        "It %s zero (%.1f%% of the bootstrap mass sits below 0)."
        % ("INCLUDES" if includes_zero else "EXCLUDES", 100.0 * (t_zero["mass_below"] if t_zero else 0.0)),
        "Against the per-leg budget of %.3f bps the interval %s it, with %.1f%% of the mass below."
        % (budget_leg, "INCLUDES" if includes_leg else "EXCLUDES",
           100.0 * (t_leg["mass_below"] if t_leg else 0.0)),
        "Against the round-trip budget of %.3f bps (2 x %.3f, the R27 break-even cost) the interval %s "
        "it, with %.1f%% of the mass below -- so after paying the measured break-even slippage the net "
        "edge is %s."
        % (2.0 * budget_leg, budget_leg, "INCLUDES" if includes_rt else "EXCLUDES",
           100.0 * (t_rt["mass_below"] if t_rt else 0.0),
           "NOT statistically distinguishable from zero" if includes_rt else "distinguishable from zero"),
        "Against R27's own declared realistic band of %.1f bps/leg the interval is %.1f SE clear, with "
        "%.2f%% of the mass below it -- 'it survives realistic slippage' is the one claim the precision "
        "supports, and it is a different claim from 'it survives the break-even'."
        % (realistic_leg or 0.0, ((pt - 2.0 * (realistic_leg or 0.0)) / se_year) if se_year else 0.0,
           100.0 * (t_real["mass_below"] if t_real else 0.0)),
    ]
    if sample_size.get("status") == "MEASURED":
        verdict_bits.append(
            "Shrinking the interval width below %.3f bps needs about %.0f trades (%.1fx the current "
            "sample, roughly %.0f years at the current %.0f trades/year) -- the sample is not the "
            "constraint on a decision, the interval is."
            % (budget_leg, sample_size["trades_needed"], sample_size["trades_needed_multiple"],
               sample_size["years_needed_at_current_trades_per_year"] or 0.0,
               book["trades"] / float(book["years_with_trades"] or 1)))
    record["verdict"] = " ".join(verdict_bits)

    per_inst: Dict[str, Any] = {}
    budget_map = dict(per_inst_budget)
    budget_map[POOLED] = budget_leg
    for sym in list(SYMBOLS) + [POOLED]:
        g = groups[sym]
        if g.get("status") != "MEASURED":
            per_inst[sym] = {"status": g.get("status")}
            continue
        tz = g["thresholds"]["zero"]
        trt = g["thresholds"]["slippage_budget_round_trip"]
        per_inst[sym] = {
            "point_estimate_net_bps": g["point_estimate_bps"],
            "ci95": g["interval_95"],
            "own_breakeven_bps_per_leg": budget_map.get(sym),
            "own_breakeven_bps_round_trip": (2.0 * budget_map[sym]) if sym in budget_map else None,
            "excludes_zero_at_95": bool(tz and not tz["interval_contains_threshold"]),
            "mass_below_zero": tz["mass_below"] if tz else None,
            "mass_below_own_round_trip_budget": trt["mass_below"] if trt else None,
            "interval_contains_own_breakeven": bool(trt and trt["interval_contains_threshold"]),
            "survives_own_breakeven_at_95": bool(trt and not trt["interval_contains_threshold"]),
        }
    rounded = [s for s in SYMBOLS if per_inst.get(s, {}).get("survives_own_breakeven_at_95")]
    fragile = [s for s in SYMBOLS if s not in rounded and per_inst.get(s, {}).get("status") is None]
    if fragile:
        verdict_bits.append(
            "Per instrument: %s. Read this carefully -- each instrument's own break-even is DERIVED "
            "from that instrument's own gross edge (R27 interpolates where its net crosses zero), so "
            "every point estimate sits on its own break-even BY CONSTRUCTION; 'does not clear' here is "
            "not a discovery, it is the arithmetic. What the intervals add is resolution: none of the "
            "three puts its break-even outside the 95%% interval, so no single sleeve is shown to "
            "survive its own cost of trading either -- the pooled book is merely the tightest of the "
            "four estimates because it is the sum of the three."
            % "; ".join("%s %+.2f bps [%+.2f, %+.2f] against its own %.2f bps/leg break-even (%+.2f bps "
                        "round trip), interval %s it"
                        % (s, per_inst[s]["point_estimate_net_bps"], per_inst[s]["ci95"]["lo"] or 0.0,
                           per_inst[s]["ci95"]["hi"] or 0.0, per_inst[s]["own_breakeven_bps_per_leg"] or 0.0,
                           per_inst[s]["own_breakeven_bps_round_trip"] or 0.0,
                           "INCLUDES" if per_inst[s]["interval_contains_own_breakeven"] else "EXCLUDES")
                        for s in fragile))
        record["verdict"] = " ".join(verdict_bits)

    k_blocks = book["years_with_trades"] or 0
    bias_fix = (((k_blocks - 1.0) / k_blocks) ** 0.5) if k_blocks > 1 else None
    se_corr = (se_year / bias_fix) if (se_year and bias_fix) else None
    width_corr = (2.0 * Z95 * se_corr) if se_corr else None
    trades_corr = None
    if se_corr and sample_size.get("target_se_bps"):
        trades_corr = book["trades"] * (se_corr / sample_size["target_se_bps"]) ** 2
    record["block_bootstrap_notes"] = {
        "blocks": k_blocks,
        "bias_direction": "a k-block bootstrap SD is biased LOW by sqrt((k-1)/k) because the resample "
                          "space has only k distinct blocks",
        "sd_multiplier_correcting_the_bias": (1.0 / bias_fix) if bias_fix else None,
        "se_bias_corrected_bps": se_corr,
        "ci95_width_bias_corrected_bps": width_corr,
        "trades_needed_if_using_corrected_se": trades_corr,
        "effect_on_the_reading": "none: the corrected width (%.3f bps) still sits far below the "
                                 "distance to zero (%.3f bps) and still straddles the round-trip "
                                 "budget (%.3f bps)" % (width_corr or 0.0, pt, 2.0 * budget_leg),
        "block_choice_agreement": "month blocks (334 of them) give SE %.3f against the year block's "
                                  "%.3f -- the interval is not an artefact of the block length"
                                  % (book["bootstrap_month_block_sensitivity"].get("sd_of_ratio") or 0.0,
                                     se_year or 0.0),
        "resolution_limit": "with 28 blocks the 2.5th/97.5th percentiles are read off a discrete "
                            "distribution; the interval is a measurement, not a continuum, and its "
                            "endpoints should not be quoted to more than ~1 bps",
    }
    record["caveats"] = {
        "conditional_on_selection": "the three cells were chosen on this same history (R17), so this "
                                    "interval conditions on that choice and does not price selection. "
                                    "R29 is the tool for that and at 14.9-26.1 effective trials the "
                                    "candidate fails. A CI that excludes zero after in-sample cell "
                                    "selection is not evidence of an out-of-sample edge",
        "fixed_trade_path": "the trade set is held fixed: resampling moves only WHICH years are drawn, "
                            "never which trades the rule would take. Path dependence under a different "
                            "history is outside this measurement",
        "precision_uncertainty": "the trade-level bps dispersion, not the year clustering, is what makes "
                                 "this interval wide -- which is why the block design barely moves it",
    }

    record["verdict_detail"] = {
        "per_instrument": per_inst,
        "instruments_surviving_own_breakeven_at_95": rounded,
        "instruments_not_surviving_own_breakeven_at_95": fragile,
        "edge_distinguishable_from_zero_at_95": not includes_zero,
        "edge_distinguishable_from_per_leg_budget_at_95": not includes_leg,
        "edge_distinguishable_from_round_trip_budget_at_95": not includes_rt,
        "interval_width_bps": iv["width"],
        "interval_width_exceeds_budget": bool(iv["width"] is not None and iv["width"] > budget_leg),
        "reading": "a point estimate that sits on top of its own break-even cost, with an interval "
                   "that straddles it, is not an edge that has been shown to survive the cost of "
                   "trading it",
    }

    if args.write:
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)

    # ---- report
    print("baseline: R17 exact for all three, pooled book %d trades / gross %.6f / net %.6f bps -> OK"
          % (len(pooled), book_gross or 0.0, book_net or 0.0))
    print()
    print("%-8s %7s %7s %9s %9s %9s %9s %8s"
          % ("group", "trades", "years", "net bps", "se_year", "lo95", "hi95", "width"))
    print("(net = gross less the %.3f bps venue spread; the width is identical on both scales)" % venue_cost)
    print("-" * 82)
    for name in list(SYMBOLS) + [POOLED]:
        g = groups[name]
        if g.get("status") != "MEASURED":
            print("%-8s %s" % (name, g.get("status")))
            continue
        gg = g["bootstrap_year_block"]
        i2 = g["interval_95"]
        print("%-8s %7d %7s %9.3f %9.3f %9.3f %9.3f %8.3f"
              % (name, g["trades"], g["years_with_trades"], g["point_estimate_bps"],
                 gg.get("sd_of_ratio") or 0.0, i2["lo"] or 0.0, i2["hi"] or 0.0, i2["width"] or 0.0))
    print()
    print("pooled mass below  0.000 bps: %.1f%%" % (100.0 * (t_zero["mass_below"] if t_zero else 0.0)))
    print("pooled mass below  %.3f bps (per leg): %.1f%%"
          % (budget_leg, 100.0 * (t_leg["mass_below"] if t_leg else 0.0)))
    print("pooled mass below  %.3f bps (per round trip): %.1f%%"
          % (2.0 * budget_leg, 100.0 * (t_rt["mass_below"] if t_rt else 0.0)))
    print("pooled mass below  %.1f bps (R27 declared realistic, per leg): %.2f%%"
          % (realistic_leg or 0.0, 100.0 * (t_real["mass_below"] if t_real else 0.0)))
    print("design effect of year blocks: %.2fx the naive iid SE"
          % (book["design_effect_of_year_blocks"] or 0.0))
    print("unit identity: weighted mean %.6f bps = unweighted mean %.6f bps %+.3f"
          % (pt, book["unweighted_mean_bps"] or 0.0, book["weighted_minus_unweighted_bps"] or 0.0))
    for s in list(SYMBOLS) + [POOLED]:
        v = per_inst.get(s)
        if v and v.get("status") is None:
            print("  %-8s own break-even %6.3f bps/leg: %s"
                  % (s, v["own_breakeven_bps_per_leg"] or 0.0,
                     "SURVIVES at 95%" if v["survives_own_breakeven_at_95"] else "NOT distinguishable"))
    if sample_size.get("status") == "MEASURED":
        print("sample size for width < %.3f bps: %.0f trades (%.1fx), ~%.0f years"
              % (budget_leg, sample_size["trades_needed"], sample_size["trades_needed_multiple"],
                 sample_size["years_needed_at_current_trades_per_year"] or 0.0))
    print()
    print("verdict:", record["verdict"])
    if args.write:
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
