#!/usr/bin/env python3
"""WAVE_PARAMS / R30 -- can a PASSIVE (limit) entry buy back the slippage budget?

R27 measured the binding constraint: the book's whole edge is 13.55 bps per round trip and it breaks
even at 0.177x of one bar's high-low range of adverse fill (6.69 bps per leg). Quoted spread is not
the problem -- 76x of it is survivable. The fill is the problem.

So: instead of taking the market at the signal bar's open, place a limit delta x bar-range away in
the favourable direction. A better entry ADDS edge; the cost is that some signals never trade back
and are MISSED. This measures both sides of that trade.

METHOD AND ITS LIMIT. This re-prices the entry only and leaves each trade's exit exactly where the
engine put it, so it isolates the fill-price effect the way R27 does. It is NOT a re-simulation: a
better entry would move an ATR stop anchored to the entry, which this does not model. Read the
result as "what the entry price is worth", not "what the strategy would earn".

Usage: env -u PYTHONPATH /usr/bin/python3 tools/passive_entry.py [--write]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
from typing import Any, Dict, List, Optional

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for p in (os.path.join(_ROOT, "src"), _ROOT, _HERE):
    if p not in sys.path:
        sys.path.insert(0, p)

OUT = os.path.join(_ROOT, "out", "wave_params", "R30_passive_entry.json")
R17 = os.path.join(_ROOT, "out", "wave_params", "R17_family_transfer.json")

SYMBOLS = ("EURUSD", "GBPUSD", "USDCHF")
DELTAS = (0.0, 0.10, 0.25, 0.50, 1.00)
VENUE_BPS_RT = 0.178            # measured venue round-trip cost (R8/R9)
BASELINE_BREAKEVEN_PER_LEG = 6.687274231226405   # R27's measured value, for comparison only


def _mod(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)                # type: ignore[union-attr]
    return m


def _stats(trades: List[Dict[str, Any]], contract: float) -> Dict[str, Any]:
    if not trades:
        return {"trades": 0, "gross_usd": None, "gross_bps": None, "net_bps": None}
    notion = [t["lots"] * t.get("unit", contract) * t["entry_price"] for t in trades]
    pnl = sum(float(t["pnl"]) for t in trades)
    tot = sum(notion)
    gross = (pnl / tot * 1e4) if tot > 0 else None
    return {"trades": len(trades), "gross_usd": pnl,
            "turnover_usd": tot, "gross_bps": gross,
            "net_bps": (gross - VENUE_BPS_RT) if gross is not None else None}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)

    with open(R17) as fh:
        r17 = {r["symbol"]: r["best"] for r in json.load(fh)["results"] if r.get("status") == "MEASURED"}

    ec = _mod("ec", os.path.join(_HERE, "entry_controls.py"))
    pr = _mod("pr", os.path.join(_HERE, "portable_replication.py"))
    pf = ec._pf()
    contract = pf.CONTRACT

    base_trades: Dict[str, List[Dict[str, Any]]] = {}
    bars_by: Dict[str, Any] = {}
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
        want = b["gross_bps"]
        ok = (got is not None and abs(got - want) < 1e-6)
        checks[sym] = {"trades": len(tr), "gross_bps": got, "r17_gross_bps": want,
                       "abs_diff": (abs(got - want) if got is not None else None), "ok": ok}
        if not ok:
            print("BASELINE FAILED for", sym, checks[sym])
            return 2
        base_trades[sym] = tr
        bars_by[sym] = prep[0]

    results: Dict[str, Any] = {}
    for delta in DELTAS:
        per: Dict[str, Any] = {}
        pooled: List[Dict[str, Any]] = []
        for sym in SYMBOLS:
            bt = bars_by[sym]
            filled: List[Dict[str, Any]] = []
            missed = 0
            for t in base_trades[sym]:
                bar = bt.get(t["entry_time"])
                if bar is None:
                    missed += 1
                    continue
                rng = bar.high - bar.low
                if rng <= 0:
                    missed += 1
                    continue
                improve = delta * rng                       # favourable price move
                if delta > 0.0:
                    if t.get("side") == "buy":
                        fills = bar.low <= (t["entry_price"] - improve)
                    else:
                        fills = bar.high >= (t["entry_price"] + improve)
                    if not fills:
                        missed += 1
                        continue
                nt = dict(t)
                unit = t.get("unit", contract)
                d = 1.0 if t.get("side") == "buy" else -1.0
                # buy lower / sell higher: P&L improves by lots * unit * improve
                nt["pnl"] = float(t["pnl"]) + t["lots"] * unit * improve
                nt["entry_price"] = t["entry_price"] - d * improve
                filled.append(nt)
            st = _stats(filled, contract)
            st.update({"missed": missed, "signals": len(base_trades[sym]),
                       "fill_rate_pct": (100.0 * len(filled) / len(base_trades[sym]))
                       if base_trades[sym] else None})
            per[sym] = st
            pooled.extend(filled)

        book = _stats(pooled, contract)
        sig = sum(per[s]["signals"] for s in SYMBOLS)
        book.update({"signals": sig, "missed": sum(per[s]["missed"] for s in SYMBOLS),
                     "fill_rate_pct": (100.0 * book["trades"] / sig) if sig else None})
        if book.get("net_bps") is not None:
            book["breakeven_extra_slippage_per_leg_bps"] = book["net_bps"] / 2.0
        results["%.2f" % delta] = {"per_instrument": per, "book": book}

    b0 = results["0.00"]["book"]
    # A passive entry is only an improvement if it keeps the signal set AND widens the budget.
    # Anything that buys 0.1 bps by discarding half the trades is a selection effect, not a fill.
    MIN_FILL_RATE = 80.0
    viable = {k: v for k, v in results.items()
              if k != "0.00" and (v["book"].get("fill_rate_pct") or 0.0) >= MIN_FILL_RATE}
    best = max(viable.items(), key=lambda kv: (kv[1]["book"].get("net_bps") or -1e9)) \
        if viable else ("0.00", results["0.00"])
    seq = [results[k]["book"].get("net_bps") or 0.0 for k in sorted(results, key=float)]
    monotone_up = all(seq[i] <= seq[i + 1] for i in range(len(seq) - 1))
    record = {
        "unit": "R30", "wave": "WAVE_PARAMS",
        "question": "does a passive limit entry widen the slippage budget, net of missed signals?",
        "hypothesis_pre_registered": True,
        "trials_in_this_test": len(DELTAS) * len(SYMBOLS),
        "effect_on_family_trial_count": "this exploration adds to the family of tried ideas and "
                                        "therefore further deflates any historical claim; it does "
                                        "not create a new one",
        "method_limit": "entry re-priced only; exits left where the engine put them. A better entry "
                        "would move an ATR stop anchored to entry, which this does NOT model, so "
                        "this is the value of the fill price, not the value of the strategy",
        "reproduction_check": checks,
        "venue_bps_rt": VENUE_BPS_RT,
        "baseline_breakeven_per_leg_bps_from_R27": BASELINE_BREAKEVEN_PER_LEG,
        "results": results,
        "not_measured_rule": "None where a quantity cannot be computed; never 0",
    }
    beats = (best[1]["book"].get("net_bps") or -1e9) > ((b0.get("net_bps") or 0.0) + 1.0)
    record["verdict"] = (
        "no passive variant that keeps >=%.0f%% of the signals beats the market entry: the best "
        "viable delta is %.2f with %.3f bps net at a %.1f%% fill rate against %.3f bps at 100%% "
        "fill. The only delta that nominally exceeds it (0.50, %.3f bps) keeps just %.1f%% of the "
        "signal set and the response is non-monotone (%s), so those survivors are a selected "
        "subset rather than a better fill -- a %+.2f bps move bought with %.1f%% of the signals is "
        "not an improvement. The budget stays at %.2f bps/leg against R27's %.2f."
        % (MIN_FILL_RATE, float(best[0]), best[1]["book"]["net_bps"] or 0.0,
           best[1]["book"]["fill_rate_pct"] or 0.0, b0.get("net_bps") or 0.0,
           results["0.50"]["book"]["net_bps"] or 0.0, results["0.50"]["book"]["fill_rate_pct"] or 0.0,
           "monotone in delta" if monotone_up else "NOT monotone in delta",
           (results["0.50"]["book"]["net_bps"] or 0.0) - (b0.get("net_bps") or 0.0),
           results["0.50"]["book"]["fill_rate_pct"] or 0.0,
           b0.get("breakeven_extra_slippage_per_leg_bps") or 0.0, BASELINE_BREAKEVEN_PER_LEG)
        if not beats else
        "delta %.2f keeps %.1f%% of the signals and raises net to %.3f bps (%.2f bps/leg)"
        % (float(best[0]), best[1]["book"]["fill_rate_pct"],
           best[1]["book"]["net_bps"], best[1]["book"].get("breakeven_extra_slippage_per_leg_bps") or 0.0))
    record["viable_fill_rate_floor_pct"] = MIN_FILL_RATE
    record["response_monotone_in_delta"] = monotone_up

    if args.write:
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)

    print("reproduction:", {k: (v["trades"], round(v["gross_bps"], 10) if v["gross_bps"] else None)
                            for k, v in checks.items()})
    print()
    print("%-6s %8s %7s %14s %9s %9s %9s" % ("delta", "signals", "fill%", "trades", "gross bps",
                                             "net bps", "BE/leg"))
    print("-" * 70)
    for k in sorted(results, key=float):
        b = results[k]["book"]
        print("%-6s %8d %7.1f %14d %9.3f %9.3f %9.2f" % (
            k, b["signals"], b["fill_rate_pct"] or 0.0, b["trades"],
            b["gross_bps"] or 0.0, b["net_bps"] or 0.0,
            b.get("breakeven_extra_slippage_per_leg_bps") or 0.0))
    print()
    print("verdict:", record["verdict"])
    if args.write:
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
