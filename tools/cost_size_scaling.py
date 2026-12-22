#!/usr/bin/env python3
"""WAVE_PARAMS / R7 -- what the cost model actually charges, and at what size it was measured.

FINDING THAT PROMPTED THIS. A2 charges `22.185 bps per position change` to every FX book and names
it `measured_mean_bps_per_change`. The model behind it is `dccsignals.costs_impl.SpreadImpactModel`,
constructed `@ $1M notional`, and its price corpus is the DCC basket: **48 US equity symbols and
no FX pair at all**. Two errors compound:

  1. ASSET CLASS  -- an equity spread/impact model applied to FX majors. Its `min_spread_bps = 2.0`
     floor is an equity convention; EURUSD's typical full spread is a small fraction of that.
  2. SIZE         -- measured at $1,000,000 of portfolio notional. The books it condemns trade a
     median of $2,385 to $8,010 per position, i.e. 125x to 419x smaller.

The model's impact term is `sigma * sqrt(participation)`, so cost scales with **sqrt(notional)**.
This tool measures that scaling on the corpus the model was built for, at both sizes, so the
size error is a measurement rather than an inference.

It does NOT claim the FX books are profitable at retail size: an equity cost model cannot price FX
at any size. It measures what the number actually is, and what size it describes.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/cost_size_scaling.py [--write]
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
from typing import Any, Dict, List, Optional

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
DCC_SRC = "/Users/ahmedhassan/knowledge/dcc-phase-signals/src"
DCC_PRICES = "/Users/ahmedhassan/knowledge/dcc-phase-signals/data/prices"

OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R7_cost_size_scaling.json")

MEASURED_AT = 1_000_000.0        # the notional A2's 22.185 bps was taken at
BOOK_MEDIAN_NOTIONALS = {        # A2 per_bot median_trade_notional_usd
    "Apex_ExecutionAC": 2385.60,
    "Apex_GoldTrend": 7539.07,
    "Apex_VolExpansion": 7654.20,
    "Apex_FadeExtreme": 7866.60,
    "Apex_SessionBreak": 8009.82,
}


def _load_model():
    if DCC_SRC not in sys.path:
        sys.path.insert(0, DCC_SRC)
    from dccsignals.costs_impl import SpreadImpactModel       # noqa: E402
    return SpreadImpactModel


def _symbols() -> List[str]:
    if not os.path.isdir(DCC_PRICES):
        return []
    return sorted(f[:-4] for f in os.listdir(DCC_PRICES) if f.endswith(".csv"))


def _mean_cost(model, symbols: List[str]) -> Optional[Dict[str, Any]]:
    vals: List[float] = []
    per_symbol: Dict[str, float] = {}
    for sym in symbols:
        try:
            bars = model._bars(sym)
        except Exception:
            continue
        if len(bars) < 30:
            continue
        local: List[float] = []
        for b in bars[-120:]:                 # the last ~120 sessions of each name
            v = model.bps(sym, b.date, 1.0)    # a full position change
            if v is not None:
                local.append(v)
        if local:
            per_symbol[sym] = statistics.mean(local)
            vals.extend(local)
    if not vals:
        return None
    return {"mean_bps": statistics.mean(vals),
            "median_bps": statistics.median(vals),
            "n_observations": len(vals),
            "n_symbols": len(per_symbol),
            "per_symbol_mean_bps": per_symbol}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)

    SpreadImpactModel = _load_model()
    syms = _symbols()
    if not syms:
        print("DCC price corpus not present")
        return 2

    at_measured = _mean_cost(SpreadImpactModel(portfolio_notional=MEASURED_AT,
                                               price_dir=DCC_PRICES), syms)
    if at_measured is None:
        print("cost model could not price the corpus")
        return 2

    scaled: Dict[str, Any] = {}
    for bot, notional in BOOK_MEDIAN_NOTIONALS.items():
        got = _mean_cost(SpreadImpactModel(portfolio_notional=notional,
                                           price_dir=DCC_PRICES), syms)
        if got is None:
            scaled[bot] = None
            continue
        scaled[bot] = {
            "portfolio_notional_usd": notional,
            "mean_bps": got["mean_bps"],
            "ratio_vs_1m": got["mean_bps"] / at_measured["mean_bps"],
            "size_multiple_smaller": MEASURED_AT / notional,
        }

    record = {
        "unit": "R7",
        "wave": "WAVE_PARAMS",
        "purpose": "what 22.185 bps per position change actually describes: which corpus, and at what size",
        "model": "dccsignals.costs_impl.SpreadImpactModel",
        "corpus": {"path": DCC_PRICES, "n_symbols": len(syms),
                   "asset_class": "US equities only -- MEASURED from the file listing",
                   "fx_pairs_present": [s for s in syms
                                        if s.upper() in ("EURUSD", "GBPUSD", "USDJPY",
                                                         "GBPJPY", "USDCHF", "XAUUSD")]},
        "at_measured_notional": dict(at_measured, portfolio_notional_usd=MEASURED_AT),
        "reproduces_a2_22_185": (abs(at_measured["mean_bps"] - 22.185) <= 2.0),
        "at_book_median_notional": scaled,
        "impact_scaling": "impact_bps = sigma * sqrt(participation); participation is linear in "
                          "notional, so the impact term scales with sqrt(notional). At 125x-419x "
                          "smaller size that term falls 11x-20x.",
        "what_this_does_not_claim": (
            "it does NOT show the FX books are profitable at retail size. An equity spread/impact "
            "model cannot price FX at any notional. It shows that the number A2 names "
            "`measured_mean_bps_per_change` was measured on a different asset class at 125x-419x "
            "the size the books trade, so it is a STRESS BOUND for FX, not a measurement."
        ),
        "not_measured_rule": "None where the model cannot price a case; never 0",
    }

    print("corpus: %d symbols, FX pairs present: %s" % (len(syms), record["corpus"]["fx_pairs_present"]))
    print("at $%s notional: mean %.4f bps per position change (%d obs, %d symbols)"
          % ("{:,}".format(int(MEASURED_AT)), at_measured["mean_bps"],
             at_measured["n_observations"], at_measured["n_symbols"]))
    print("  reproduces A2's 22.185 to within 2 bps: %s" % record["reproduces_a2_22_185"])
    print()
    print("%-20s %12s %10s %10s" % ("book", "notional", "mean bps", "vs $1M"))
    print("-" * 56)
    for bot, s in scaled.items():
        if s is None:
            print("%-20s %12s %10s %10s" % (bot, "None", "None", "None"))
            continue
        print("%-20s %12.0f %10.4f %9.3fx"
              % (bot, s["portfolio_notional_usd"], s["mean_bps"], s["ratio_vs_1m"]))

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
