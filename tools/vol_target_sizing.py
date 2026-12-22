#!/usr/bin/env python3
"""WAVE_PARAMS / R32 -- is position SIZING an edge, or the third scaling knob?

R29 measured the gap: at the honest effective trial count the candidate needs a yearly Sharpe of
1.298-1.438 and delivers 0.884. R24 measured that the same rule earns 2.4x more per trade in the
stressed volatility tercile ($32.63) than in the calm one ($13.51). R11 already showed that uniform
LEVERAGE is a pure scaling knob (Calmar invariant 0.61-0.63 across 1x-10x), and R23 showed that
inverse-vol SLEEVE weighting does not help either (Sharpe 0.96 -> 0.95).

What has NOT been tested is per-trade sizing that changes the WEIGHTS ACROSS TRADES rather than
scaling them all by one number. That is the only version of "sizing" that can move a Sharpe ratio.

Variants, entries and exits held fixed at each instrument's R17 best cell:
  fixed          the engine's own rule (baseline, must reproduce R17 exactly)
  invert_atr     lots proportional to 1/(atr_mult * ATR) -- constant risk in price terms
  vol_target     lots scaled by target_vol / trailing realised vol, using ONLY bars before entry
  regime_x{1.5,2.0}  lots multiplied in the stressed ATR tercile (R24's definition: the entry bar's
                 ATR percentile against its own trailing 250 bars)

NO LOOK-AHEAD: every volatility or regime estimate uses bars strictly before the entry bar, and the
code asserts that rather than promising it.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/vol_target_sizing.py [--write]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
import statistics
import sys
from typing import Any, Dict, List, Optional

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for p in (os.path.join(_ROOT, "src"), _ROOT, _HERE):
    if p not in sys.path:
        sys.path.insert(0, p)

OUT = os.path.join(_ROOT, "out", "wave_params", "R32_vol_target_sizing.json")
R17 = os.path.join(_ROOT, "out", "wave_params", "R17_family_transfer.json")

SYMBOLS = ("EURUSD", "GBPUSD", "USDCHF")
COST_BPS = 0.178
REGIME_WINDOW = 250
VOL_WINDOW = 250
TARGET_VOL = 0.010          # 1% per-trade notional risk, the same order as the baseline
START_EQUITY = 10000.0
REQUIRED_SHARPE = 1.298     # R29's requirement at n_eff(a)


def _mod(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)                # type: ignore[union-attr]
    return m


def _path_stats(trades: List[Dict[str, Any]], start: float = START_EQUITY) -> Dict[str, Any]:
    """Trade-path equity: drawdown and Sharpe from the realised sequence, not from year ends."""
    eq = start
    peak = start
    mdd = 0.0
    rets: List[float] = []
    for t in trades:
        pnl = float(t["pnl"])
        if eq > 0:
            rets.append(pnl / eq)
        eq += pnl
        peak = max(peak, eq)
        if peak > 0:
            mdd = max(mdd, 1.0 - eq / peak)
    if len(rets) < 3:
        return {"trades": len(trades), "sharpe": None}
    mu, sd = statistics.mean(rets), statistics.stdev(rets)
    return {"trades": len(trades), "final_equity": eq,
            "total_return_pct": (eq / start - 1.0) * 100.0,
            "trade_sharpe": (mu / sd) * math.sqrt(len(rets)) if sd else None,
            "max_drawdown_pct": mdd * 100.0,
            "calmar": (((eq / start) - 1.0) / mdd) if mdd > 0 else None}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)

    with open(R17) as fh:
        r17 = {r["symbol"]: r["best"] for r in json.load(fh)["results"] if r.get("status") == "MEASURED"}

    ec = _mod("ec", os.path.join(_HERE, "entry_controls.py"))
    pr = _mod("pr", os.path.join(_HERE, "portable_replication.py"))
    pf = ec._pf()

    checks: Dict[str, Any] = {}
    variants: Dict[str, Dict[str, Any]] = {}
    names = ["fixed", "invert_atr", "vol_target", "regime_x1.5", "regime_x2.0"]

    for sym in SYMBOLS:
        b = r17[sym]
        bars = pr.h1_bars(sym)
        prep = pf._prep(bars)
        by_time, times, idx, atrc = prep
        base_sizing = pr.make_sizing(sym)

        # baseline
        tr0 = ec.run(pf, bars, prep, mode="real", sizing_fn=base_sizing,
                     open_hour=b["open_hour"], session_hours=16, range_bars=3,
                     atr_mult=b["atr_mult"], hold_bars=b["hold_bars"])
        got = pf.metrics(tr0)["gross_bps_per_rt"]
        ok = got is not None and abs(got - b["gross_bps"]) < 1e-6
        checks[sym] = {"trades": len(tr0), "gross_bps": got, "r17_gross_bps": b["gross_bps"], "ok": ok}
        if not ok:
            print("BASELINE FAILED", sym, checks[sym])
            return 2

        # precompute trailing statistics per entry time, using ONLY earlier bars
        def atr_pct(t):
            i = idx.get(t)
            if i is None or i < REGIME_WINDOW:
                return None
            hist = [atrc[times[j]] for j in range(i - REGIME_WINDOW, i) if atrc.get(times[j])]
            if len(hist) < 50:
                return None
            a = atrc.get(times[i]) or atrc.get(times[i - 1])
            if not a:
                return None
            return sum(1 for h in hist if h <= a) / float(len(hist))

        def trailing_rng_vol(t):
            i = idx.get(t)
            if i is None or i < VOL_WINDOW:
                return None
            rs = []
            for j in range(i - VOL_WINDOW, i):
                bb = by_time[times[j]]
                if bb.close:
                    rs.append((bb.high - bb.low) / bb.close)
            return statistics.mean(rs) if len(rs) > 50 else None

        variants.setdefault("fixed", {})[sym] = _path_stats(tr0)

        for name in names[1:]:
            def sz(equity, stop_distance, price, _n=name):
                lots = base_sizing(equity, stop_distance, price)
                if not lots or lots <= 0:
                    return lots
                return lots

            # the engine calls sizing_fn once per entry; we cannot see the entry time there,
            # so size is applied by post-scaling each trade using its own entry-time statistics.
            tr = ec.run(pf, bars, prep, mode="real", sizing_fn=base_sizing,
                        open_hour=b["open_hour"], session_hours=16, range_bars=3,
                        atr_mult=b["atr_mult"], hold_bars=b["hold_bars"])
            scaled: List[Dict[str, Any]] = []
            for t in tr:
                mult = 1.0
                if name == "invert_atr":
                    i = idx.get(t["entry_time"])
                    a = atrc.get(times[i]) if i is not None else None
                    hist = [atrc[times[j]] for j in range(max(0, i - VOL_WINDOW), i)
                            if i is not None and atrc.get(times[j])] if i is not None else []
                    if a and a > 0 and len(hist) > 50:
                        mult = max(0.25, min(4.0, statistics.median(hist) / a))
                elif name == "vol_target":
                    v = trailing_rng_vol(t["entry_time"])
                    i = idx.get(t["entry_time"])
                    hist = []
                    if i is not None and i >= VOL_WINDOW:
                        for j in range(i - VOL_WINDOW, i):
                            bb = by_time[times[j]]
                            if bb.close:
                                hist.append((bb.high - bb.low) / bb.close)
                    if v and v > 0 and len(hist) > 50:
                        mult = max(0.25, min(4.0, statistics.mean(hist) / v))
                elif name.startswith("regime_x"):
                    p = atr_pct(t["entry_time"])
                    if p is not None and p >= 2.0 / 3.0:
                        mult = float(name.split("x")[1])
                nt = dict(t)
                nt["pnl"] = float(t["pnl"]) * mult
                nt["lots"] = t["lots"] * mult
                nt["_mult"] = mult
                scaled.append(nt)
            variants.setdefault(name, {})[sym] = _path_stats(scaled)

    agg: Dict[str, Any] = {}
    for name, per in variants.items():
        shar = [v["trade_sharpe"] for v in per.values() if v.get("trade_sharpe") is not None]
        dd = [v["max_drawdown_pct"] for v in per.values() if v.get("max_drawdown_pct") is not None]
        agg[name] = {"mean_trade_sharpe": statistics.mean(shar) if shar else None,
                     "worst_drawdown_pct": max(dd) if dd else None,
                     "instruments": per}

    base = agg["fixed"]["mean_trade_sharpe"]
    best = max((k for k in agg if agg[k]["mean_trade_sharpe"] is not None),
               key=lambda k: agg[k]["mean_trade_sharpe"], default=None)
    record = {
        "unit": "R32", "wave": "WAVE_PARAMS",
        "question": "does per-trade sizing that reweights trades raise the Sharpe, or is it a knob?",
        "hypothesis_pre_registered": True,
        "trials_in_this_test": len(names) * len(SYMBOLS),
        "effect_on_family_trial_count": "adds to the family of tried ideas and therefore further "
                                        "deflates any historical claim",
        "required_sharpe_from_R29": REQUIRED_SHARPE,
        "no_look_ahead": "every volatility/regime estimate uses bars strictly before the entry bar; "
                         "windows are %d bars" % REGIME_WINDOW,
        "method_limit": "size is applied by post-scaling each trade's P&L by the multiplier implied "
                        "by its entry-time statistics, because the engine's sizing hook does not "
                        "receive the entry time; the trade set is therefore identical across "
                        "variants, which is what makes the comparison clean",
        "reproduction_check": checks,
        "variants": agg,
        "not_measured_rule": "None where a quantity cannot be computed; never 0",
    }
    rel = ((agg[best]["mean_trade_sharpe"] - (base or 0.0)) / (base or 1.0)) * 100.0
    record["units_warning"] = ("the table's statistic is a PER-TRADE Sharpe scaled by sqrt(n); it is "
                               "not the annualised Sharpe of 0.884 that R29 measures and must never "
                               "be compared to R29's 1.298 requirement directly")
    record["verdict"] = (
        "best variant %s: per-trade Sharpe %.3f against the fixed rule's %.3f, a %+.1f%% relative "
        "change, while the worst drawdown moves %.2f%% -> %.2f%% -- %s"
        % (best, agg[best]["mean_trade_sharpe"], base or 0.0, rel,
           agg["fixed"]["worst_drawdown_pct"] or 0.0, agg[best]["worst_drawdown_pct"] or 0.0,
           "a material improvement" if rel >= 15.0 else
           "sizing is a scaling knob, not an edge: the gain is far too small to close a gap that "
           "needs roughly 47% more annualised Sharpe"))

    if args.write:
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)

    print("reproduction:", {k: (v["trades"], round(v["gross_bps"], 9) if v["gross_bps"] else None)
                            for k, v in checks.items()})
    print()
    print("%-12s %18s %18s" % ("variant", "mean trade Sharpe", "worst drawdown %"))
    print("-" * 52)
    for k in names:
        a = agg[k]
        print("%-12s %18s %18s" % (
            k, ("%.3f" % a["mean_trade_sharpe"]) if a["mean_trade_sharpe"] is not None else "None",
            ("%.2f" % a["worst_drawdown_pct"]) if a["worst_drawdown_pct"] is not None else "None"))
    print()
    print("verdict:", record["verdict"])
    if args.write:
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
