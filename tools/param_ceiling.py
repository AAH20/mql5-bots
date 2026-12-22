#!/usr/bin/env python3
"""WAVE_PARAMS / R2 -- can ANY parameter reach the edge the gate requires?

R1 says what each book needs: a gross edge of >= 22.185 bps per round trip (one-leg cost
reading) or >= 44.37 bps (two-leg reading, which is A2's stated model).

R2 measures whether that edge exists inside the rule's own parameter space. On the bot that
came closest (Apex_VolExpansion, 4.28 bps measured), it sweeps the two parameters that set
the shape of every trade:

    gate multiplier  -- how extreme a volatility expansion must be to enter
    take-profit      -- how far a winner is allowed to run (x ATR)

and reports, for every cell, the GROSS edge per round trip against the requirement, plus the
trade count the cell leaves behind. The trade count is the second half of the answer: an edge
reached by taking 2 trades a year cannot be certified by any significance test in this
programme's gate.

Measurement path: the repo's own faithful Python port over the real GBPJPY H1 bars the tester
ran on (data/gbpjpy_h1_bars.csv). NOT a Strategy Tester run, and not presented as one.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/param_ceiling.py [--write]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any, Dict, List, Optional

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
_SRC = os.path.join(_ROOT, "src")
for p in (_SRC, _ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)

from mql5bots.respec import g3_vol_expansion as g3  # noqa: E402
from mql5bots.respec.vol_expansion import load_bars      # noqa: E402

OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R2_ceiling.json")

YEARS = list(range(2019, 2025))
GATES = [1.5, 2.0, 2.5, 3.0]
TPS = [1.5, 2.0, 3.0, 4.5, 6.0, 8.0, 12.0, 16.0, 20.0, 24.0]
COST_ONE_LEG = 22.185
COST_TWO_LEG = 2 * COST_ONE_LEG


def _notional(p: Any) -> float:
    return p.lots * g3.CONTRACT_SIZE_GBP * p.entry_price / g3.USDJPY_DIVISOR


def _cell(bars: List[Any], gate: float, tp: float) -> Dict[str, Any]:
    old = g3.VOL_GATE_MULT
    try:
        g3.VOL_GATE_MULT = gate
        positions = g3.simulate_years(bars, YEARS, take_profit_atr_mult=tp)
    finally:
        g3.VOL_GATE_MULT = old

    realised = [p for p in positions if p.realised]
    if not realised:
        return {"gate_mult": gate, "tp_atr_mult": tp, "trades": 0,
                "gross_usd": None, "turnover_usd": None, "gross_bps_per_round_trip": None,
                "net_usd_at_one_leg": None, "net_usd_at_two_legs": None,
                "status": "NO TRADES -- not measured"}
    gross = sum(g3.pnl_usd(p) or 0.0 for p in realised)
    turnover = sum(_notional(p) for p in realised)
    edge_bps = gross / turnover * 1e4 if turnover else None
    return {
        "gate_mult": gate,
        "tp_atr_mult": tp,
        "trades": len(realised),
        "gross_usd": gross,
        "turnover_usd": turnover,
        "gross_bps_per_round_trip": edge_bps,
        "net_usd_at_one_leg": gross - turnover * COST_ONE_LEG / 1e4,
        "net_usd_at_two_legs": gross - turnover * COST_TWO_LEG / 1e4,
        "status": "MEASURED",
    }


def _detail(bars: List[Any], gate: float, tp: float) -> Dict[str, Any]:
    """How much of the cell's gross edge is one trade?  A 14-trade cell is a sample, not an edge."""
    old = g3.VOL_GATE_MULT
    try:
        g3.VOL_GATE_MULT = gate
        positions = g3.simulate_years(bars, YEARS, take_profit_atr_mult=tp)
    finally:
        g3.VOL_GATE_MULT = old
    realised = [p for p in positions if p.realised]
    # sort on the VALUE only: two trades with identical P&L would otherwise compare Position
    # objects and raise TypeError -- measured on gate 1.5 / tp 16.0
    pnls = sorted([(g3.pnl_usd(p) or 0.0, p) for p in realised], key=lambda t: t[0])
    vals = [v for v, _ in pnls]
    n = len(vals)
    if n < 2:
        return {"trades": n, "note": "fewer than 2 realised trades -- no dispersion to measure"}
    mean = sum(vals) / n
    var = sum((v - mean) ** 2 for v in vals) / (n - 1)
    sd = var ** 0.5
    t = mean / (sd / n ** 0.5) if sd else None
    total = sum(vals)
    biggest = vals[-1]
    worst = vals[0]
    winners = [v for v in vals if v > 0]
    # leave-one-out: drop the single best trade and re-measure
    loo = (total - biggest) / (n - 1)
    return {
        "trades": n,
        "mean_usd": mean,
        "sd_usd": sd,
        "t_stat": t,
        "gross_usd": total,
        "biggest_trade_usd": biggest,
        "worst_trade_usd": worst,
        "winners": len(winners),
        "biggest_share_of_gross": (biggest / total) if total else None,
        "mean_without_the_biggest_usd": loo,
        "trades_per_year": n / float(len(YEARS)),
        "note": (
            "a cell whose gross is carried by one trade has no measurable edge; the leave-one-out "
            "mean is the number that would have to survive a held-out window"
        ),
    }



def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)

    bars = list(load_bars())
    cells: List[Dict[str, Any]] = []
    for gate in GATES:
        for tp in TPS:
            cells.append(_cell(bars, gate, tp))

    measured = [c for c in cells if c["status"] == "MEASURED"]
    best = max(measured, key=lambda c: c["gross_bps_per_round_trip"]) if measured else None
    clears_one = [c for c in measured if (c["gross_bps_per_round_trip"] or -1e9) >= COST_ONE_LEG]
    clears_two = [c for c in measured if (c["gross_bps_per_round_trip"] or -1e9) >= COST_TWO_LEG]

    # a cell that clears on 14 trades is a candidate, not a result: measure what carries it
    details = []
    for c in clears_one[:5]:
        d = _detail(bars, c["gate_mult"], c["tp_atr_mult"])
        d["gate_mult"] = c["gate_mult"]
        d["tp_atr_mult"] = c["tp_atr_mult"]
        details.append(d)

    record = {
        "unit": "R2",
        "wave": "WAVE_PARAMS",
        "purpose": "does the gross edge the gate requires exist inside the rule's own parameter space?",
        "instrument": "GBPJPY",
        "window": [str(YEARS[0]), str(YEARS[-1])],
        "n_bars": len(bars),
        "measurement_path": (
            "faithful Python port (src/mql5bots/respec/g3_vol_expansion.simulate_years) over the "
            "real GBPJPY H1 bars the tester ran on. NOT a Strategy Tester run."
        ),
        "params": {"gate_mult": GATES, "tp_atr_mult": TPS},
        "cost_readings_bps_per_round_trip": {
            "one_leg": COST_ONE_LEG,
            "two_legs": COST_TWO_LEG,
            "why_two_readings": (
                "A2 states round_trip = TWO position changes -> 2 x 22.185 bps and its arithmetic "
                "reproduces the recorded books exactly. K2 charges 22.2 bps for the round trip. The "
                "two readings differ by a factor of two and the programme has not reconciled them, "
                "so every verdict below is stated against BOTH."
            ),
        },
        "best_cell": best,
        "cells_clearing_one_leg": len(clears_one),
        "cells_clearing_two_legs": len(clears_two),
        "clearing_cells_detail": details,
        "cells": cells,
        "verdict": (
            "no measured cell reaches the requirement" if not clears_one else
            "some cells reach the one-leg reading; see cells_clearing_one_leg"
        ),
        "not_measured_rule": "a cell with 0 trades has no edge, no turnover and no net: None, never 0",
    }

    print("gate  tp     trades   gross bps/RT   net@22.19   net@44.37")
    print("-" * 62)
    for c in cells:
        def f(x, spec="%.2f"):
            return spec % x if isinstance(x, (int, float)) else "  None"
        print("%-5.1f %-5.1f %7d %13s %11s %11s" % (
            c["gate_mult"], c["tp_atr_mult"], c["trades"],
            f(c["gross_bps_per_round_trip"], "%.4f"),
            f(c["net_usd_at_one_leg"], "%.0f"), f(c["net_usd_at_two_legs"], "%.0f")))
    print()
    if best:
        print("best cell: gate %.1f  tp %.1f x ATR  ->  %.4f bps/RT over %d trades"
              % (best["gate_mult"], best["tp_atr_mult"],
                 best["gross_bps_per_round_trip"], best["trades"]))
        print("requirement 22.185 -> %.2fx short ; 44.37 -> %.2fx short"
              % (COST_ONE_LEG / best["gross_bps_per_round_trip"]
                 if best["gross_bps_per_round_trip"] > 0 else -1,
                 COST_TWO_LEG / best["gross_bps_per_round_trip"]
                 if best["gross_bps_per_round_trip"] > 0 else -1))
    print("cells clearing 22.185 bps: %d ; clearing 44.37 bps: %d" % (len(clears_one), len(clears_two)))

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
