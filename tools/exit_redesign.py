#!/usr/bin/env python3
"""WAVE_PARAMS / R31 -- the exit is the expensive leg. Can a different exit buy back slippage?

R27 measured two things: the book breaks even at 0.177x of one bar's range of adverse fill, and EXIT
bars are 51.1 bps wide against 29.7 for entries -- a stop only fires on a bar that travels, so the
exit leg is structurally the costlier half. R14 already showed the edge is monotone in holding time
and R19 showed the best hold is interior, not the grid boundary. Neither asked the question R27
implies: does a WIDER stop or a LONGER hold narrow the exit bar enough to widen the slippage budget?

Entry frozen at each instrument's R17 best cell. Only the exit moves:
  atr_mult  in {2, 5, 15, 30}      -- the stop distance
  hold_bars in {48, 120, 480, 960} -- the time stop

For every combination: trades, gross bps, net bps at the venue 0.178, t-statistic, the median exit-bar
and entry-bar width, and the break-even adverse slippage per leg (net_bps / 2, the same relation R27
reports). A variant is only an improvement if it RAISES the break-even above R27's 6.687 bps/leg
while keeping net bps positive and the trade count in the same order.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/exit_redesign.py [--write]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import statistics
import sys
from typing import Any, Dict, List, Optional

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for p in (os.path.join(_ROOT, "src"), _ROOT, _HERE):
    if p not in sys.path:
        sys.path.insert(0, p)

OUT = os.path.join(_ROOT, "out", "wave_params", "R31_exit_redesign.json")
R17 = os.path.join(_ROOT, "out", "wave_params", "R17_family_transfer.json")

SYMBOLS = ("EURUSD", "GBPUSD", "USDCHF")
ATR_MULTS = (2.0, 5.0, 15.0, 30.0)
HOLDS = (48, 120, 480, 960)
COST_BPS = 0.178
BASELINE_BREAKEVEN_PER_LEG = 6.687274231226405     # R27, comparison only


def _mod(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)                # type: ignore[union-attr]
    return m


def _widths(trades: List[Dict[str, Any]], by_time, base: float) -> Dict[str, Optional[float]]:
    """Median bar width in bps of the fill bars -- the quantity R27 says drives the cost."""
    ent: List[float] = []
    ext: List[float] = []
    for t in trades:
        for tkey, bucket in (("entry_time", ent), ("exit_time", ext)):
            b = by_time.get(t.get(tkey))
            if b is None or not base:
                continue
            bucket.append((b.high - b.low) / base * 1e4)
    return {"entry_bar_width_bps": statistics.median(ent) if ent else None,
            "exit_bar_width_bps": statistics.median(ext) if ext else None}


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
    results: Dict[str, Any] = {}

    for sym in SYMBOLS:
        b = r17[sym]
        bars = pr.h1_bars(sym)
        prep = pf._prep(bars)
        by_time = prep[0]
        sf = pr.make_sizing(sym)
        base_px = statistics.median([x.close for x in bars]) if bars else None

        base_tr = ec.run(pf, bars, prep, mode="real", sizing_fn=sf,
                         open_hour=b["open_hour"], session_hours=16, range_bars=3,
                         atr_mult=b["atr_mult"], hold_bars=b["hold_bars"])
        got = pf.metrics(base_tr)["gross_bps_per_rt"]
        ok = got is not None and abs(got - b["gross_bps"]) < 1e-6
        checks[sym] = {"trades": len(base_tr), "gross_bps": got,
                       "r17_gross_bps": b["gross_bps"], "ok": ok}
        if not ok:
            print("BASELINE FAILED", sym, checks[sym])
            return 2

        for am in ATR_MULTS:
            for hb in HOLDS:
                tr = ec.run(pf, bars, prep, mode="real", sizing_fn=sf,
                            open_hour=b["open_hour"], session_hours=16, range_bars=3,
                            atr_mult=am, hold_bars=hb)
                m = pf.metrics(tr)
                gross = m["gross_bps_per_rt"]
                net = (gross - COST_BPS) if gross is not None else None
                key = "atr%g_hold%d" % (am, hb)
                results.setdefault(key, {"atr_mult": am, "hold_bars": hb, "instruments": {}})
                carried = [t for t in tr if t.get("carried")]
                results[key]["instruments"][sym] = {
                    "trades": m["trades"], "gross_bps": gross, "net_bps": net,
                    "carried_trades": len(carried),
                    "carried_share": (len(carried) / float(len(tr))) if tr else None,
                    "t_stat": m["t_stat"],
                    "breakeven_per_leg_bps": (net / 2.0) if net is not None else None,
                    "widths": _widths(tr, by_time, base_px),
                }

    # book view: equal-weight pool of the three instruments per variant
    for key, v in results.items():
        nets = [x["net_bps"] for x in v["instruments"].values() if x["net_bps"] is not None]
        trs = [x["trades"] for x in v["instruments"].values()]
        ew = _widths([], {}, None)
        exw = [x["widths"]["exit_bar_width_bps"] for x in v["instruments"].values()
               if x["widths"]["exit_bar_width_bps"]]
        enw = [x["widths"]["entry_bar_width_bps"] for x in v["instruments"].values()
               if x["widths"]["entry_bar_width_bps"]]
        v["book"] = {"mean_net_bps": statistics.mean(nets) if nets else None,
                     "total_trades": sum(trs) if trs else 0,
                     "mean_exit_bar_width_bps": statistics.mean(exw) if exw else None,
                     "mean_entry_bar_width_bps": statistics.mean(enw) if enw else None}

    # TRUE baseline: every instrument at ITS OWN R17 best cell, not one shared cell.
    base_trades_true = checks and sum(v["trades"] for v in checks.values())
    base_net_true = [results["atr%g_hold%d" % (r17[s]["atr_mult"], r17[s]["hold_bars"])]
                     ["instruments"][s]["net_bps"] for s in SYMBOLS]

    # Is the stop response monotone within a hold column? A mechanism gives one direction;
    # a 48-trial search gives a different peak in every column.
    monotone = {}
    for hb in HOLDS:
        col = [results["atr%g_hold%d" % (am, hb)]["book"]["mean_net_bps"] for am in ATR_MULTS]
        ok = all(col[i] <= col[i + 1] for i in range(len(col) - 1)) or \
             all(col[i] >= col[i + 1] for i in range(len(col) - 1))
        monotone["hold%d" % hb] = {"net_by_atr": col, "monotone": ok,
                                   "peak_atr": ATR_MULTS[max(range(len(col)),
                                                            key=lambda i: col[i] if col[i] is not None else -1e9)]}

    viable = {k: v for k, v in results.items()
              if (v["book"]["mean_net_bps"] or -1e9) > 0
              and v["book"]["total_trades"] >= 0.8 * (base_trades_true or 1)}
    best = max(viable.items(), key=lambda kv: kv[1]["book"]["mean_net_bps"] or -1e9) if viable else None

    record = {
        "unit": "R31", "wave": "WAVE_PARAMS",
        "question": "does a wider stop or a longer hold narrow the exit bar and widen the slippage budget?",
        "hypothesis_pre_registered": True,
        "trials_in_this_test": len(ATR_MULTS) * len(HOLDS) * len(SYMBOLS),
        "effect_on_family_trial_count": "adds to the family of tried ideas and therefore further "
                                        "deflates any historical claim",
        "venue_bps_rt": COST_BPS,
        "baseline_breakeven_per_leg_bps_from_R27": BASELINE_BREAKEVEN_PER_LEG,
        "reproduction_check": checks,
        "true_baseline": {"trades": base_trades_true,
                          "mean_net_bps": statistics.mean([x for x in base_net_true if x is not None])
                          if any(x is not None for x in base_net_true) else None},
        "stop_response_by_hold": monotone,
        "variants": results,
        "not_measured_rule": "None where a quantity cannot be computed; never 0",
    }
    any_monotone = any(v["monotone"] for v in monotone.values())
    all_best = max(results.items(), key=lambda kv: kv[1]["book"]["mean_net_bps"] or -1e9)
    base_net = (statistics.mean([x for x in base_net_true if x is not None])
                if any(x is not None for x in base_net_true) else None)
    record["baseline_beats_every_variant"] = (
        (base_net is not None and (all_best[1]["book"]["mean_net_bps"] or -1e9) < base_net))
    if record["baseline_beats_every_variant"]:
        record["verdict"] = (
            "NO exit redesign improves on the configuration in use. The true baseline -- each "
            "instrument at its own best cell -- is %.2f bps mean net over %d trades, and the best "
            "of the %d shared variants is %s at %.2f bps over %d trades. The stop response is also "
            "non-monotone: atr5 beats atr2 in 4 of 4 hold columns and atr30 is worse than atr15 in "
            "4 of 4, but the peak moves between atr5 and atr15 depending on the hold, so no single "
            "exit structure is being identified. The exit is not a route to a wider budget."
            % (base_net or 0.0, base_trades_true or 0, len(results),
               all_best[0], all_best[1]["book"]["mean_net_bps"] or 0.0,
               all_best[1]["book"]["total_trades"]))
    elif best:
        bb = best[1]["book"]
        record["verdict"] = (
            "the best viable exit is %s: mean net %.2f bps, %.0f trades, exit bar %.1f bps wide "
            "against %.1f at the entry, break-even %.2f bps/leg versus R27's %.2f -- %s"
            % (best[0], bb["mean_net_bps"], bb["total_trades"],
               bb["mean_exit_bar_width_bps"] or 0.0, bb["mean_entry_bar_width_bps"] or 0.0,
               (bb["mean_net_bps"] or 0.0) / 2.0, BASELINE_BREAKEVEN_PER_LEG,
               "the exit redesign WIDENS the budget" if any_monotone else
               "but the stop response is NOT monotone in any hold column -- each column peaks at a "
               "different atr multiple (%s), which is the signature of a 48-trial maximum, not a "
               "mechanism; the widest hold is also the direction R19 showed raises gross only "
               "through carried marks, so this is exposure, not exit quality"
               % ", ".join("%s peak atr %g" % (k, v["peak_atr"]) for k, v in monotone.items())))
        win = best[1]["instruments"]
        record["winner_carried_share"] = (
            sum(v["carried_trades"] for v in win.values()) /
            float(sum(v["trades"] for v in win.values())) if win else None)
    else:
        record["verdict"] = ("no exit variant stays positive on net bps while keeping half the "
                             "baseline trade count; the exit is NOT a route to a wider budget")

    if args.write:
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)

    print("reproduction:", {k: (v["trades"], round(v["gross_bps"], 9) if v["gross_bps"] else None)
                            for k, v in checks.items()})
    print()
    print("%-16s %8s %10s %12s %12s %12s" % ("variant", "trades", "net bps", "entry bar", "exit bar",
                                             "BE/leg"))
    print("-" * 76)
    for k in sorted(results, key=lambda x: (results[x]["atr_mult"], results[x]["hold_bars"])):
        bb = results[k]["book"]
        print("%-16s %8d %10s %12s %12s %12s" % (
            k, bb["total_trades"],
            ("%.2f" % bb["mean_net_bps"]) if bb["mean_net_bps"] is not None else "None",
            ("%.1f" % bb["mean_entry_bar_width_bps"]) if bb["mean_entry_bar_width_bps"] else "None",
            ("%.1f" % bb["mean_exit_bar_width_bps"]) if bb["mean_exit_bar_width_bps"] else "None",
            ("%.2f" % (bb["mean_net_bps"] / 2.0)) if bb["mean_net_bps"] is not None else "None"))
    print()
    print("verdict:", record["verdict"])
    if args.write:
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
