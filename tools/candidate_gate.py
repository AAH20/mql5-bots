#!/usr/bin/env python3
"""WAVE_PARAMS / R6 -- the full alpha gate on the ONE cell that survived the sweeps.

8,875 swept cells produced exactly one candidate that clears every noise check short of the
multiple-testing bar: Apex_SessionBreak, open 06:00 / 16 h session / 3-bar range / ATR x15 /
hold 480 bars / signal gate / no take-profit. 561 trades, +27.67 bps gross per round trip,
leave-one-out +26.55, t 3.71, halves +27.27 and +27.89, 21 of 28 years positive.

It has never been put through the whole gate. This does that, on all four conditions:

  1. positive net at the measured cost -- under BOTH cost readings
  2. a positive information ratio against buy-and-hold on the identical window
  3. a deflated Sharpe Phi(z) >= 0.97 at the number of trials actually searched
  4. PBO < 0.5 by CSCV over the sweep's own cells x years matrix

Usage: env -u PYTHONPATH /usr/bin/python3 tools/candidate_gate.py [--write]
"""
from __future__ import annotations

import json
import math
import os
import statistics
import sys
from typing import Any, Dict, List, Optional

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
_SRC = os.path.join(_ROOT, "src")
for p in (_SRC, _ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)

from mql5bots.analysis.pbo import cscv_pbo                                  # noqa: E402
from mql5bots.loop.deflator import deflated_sharpe_probability             # noqa: E402

CELLS = os.path.expanduser("~/.hermes/cache/scratch/sweep_session/cells.jsonl")
OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R6_candidate_gate.json")

CANDIDATE = (6, 16, 3, 15.0, 480, "signal", False)
EURUSD_BH_TOTAL = -0.0461      # A2.buyhold_total_return for the EURUSD books
YEARS = 28
START_EQUITY = 10000.0


def _sharpe(xs: List[float]) -> Optional[float]:
    if len(xs) < 2:
        return None
    sd = statistics.stdev(xs)
    if sd == 0.0:
        return None
    return statistics.mean(xs) / sd


def _skew_kurt(xs: List[float]):
    n = len(xs)
    if n < 4:
        return None, None
    m = statistics.mean(xs)
    sd = statistics.pstdev(xs)
    if sd == 0.0:
        return None, None
    g3 = sum(((x - m) / sd) ** 3 for x in xs) / n
    g4 = sum(((x - m) / sd) ** 4 for x in xs) / n
    return g3, g4              # raw kurtosis (a normal is 3)


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)

    rows: List[Dict[str, Any]] = []
    with open(CELLS) as fh:
        for line in fh:
            rows.append(json.loads(line))
    measured = [r for r in rows if isinstance(r.get("gross_bps_per_rt"), (int, float))
                and r.get("year_net")]
    n_cells_searched = len(measured)

    cand = None
    for r in measured:
        q = r["params"]
        key = (q["open_hour"], q["session_hours"], q["range_bars"], q["atr_mult"],
               q["hold_bars"], q["session_gate"], q["mirrored_target"])
        if key == CANDIDATE:
            cand = r
            break
    if cand is None:
        print("candidate not found")
        return 2

    years = sorted(cand["year_net"])
    rets = [cand["year_net"][y] / START_EQUITY for y in years]      # yearly return, fraction

    # --- condition 1: net at the measured cost, both readings --------------------------------
    net_one = cand["net_usd_one_leg"]
    net_two = cand["net_usd_two_leg"]

    # --- condition 2: information ratio vs buy-and-hold on the identical window --------------
    bh_year = (1.0 + EURUSD_BH_TOTAL) ** (1.0 / YEARS) - 1.0
    excess = [r - bh_year for r in rets]
    ir = _sharpe(excess)
    ir_vs_cash = _sharpe(rets)

    # --- condition 3: deflated Sharpe at the number of trials actually searched --------------
    per_year_sharpes = []
    for r in measured:
        yn = r["year_net"]
        s = [yn[y] / START_EQUITY for y in sorted(yn)] if yn else []
        sh = _sharpe(s)
        if sh is not None:
            per_year_sharpes.append(sh)
    trial_var = statistics.pvariance(per_year_sharpes) if len(per_year_sharpes) > 1 else None
    sr = _sharpe(rets)
    skew, kurt = _skew_kurt(rets)
    phi = None
    if sr is not None and trial_var is not None and skew is not None:
        phi = deflated_sharpe_probability(sr, n_trials=n_cells_searched,
                                          trial_sharpe_variance=trial_var,
                                          sample_length=len(rets),
                                          skew=skew, kurtosis=kurt)

    # --- condition 4: PBO over the sweep's own cells x years matrix --------------------------
    matrix = [[r["year_net"][y] / START_EQUITY for y in sorted(r["year_net"])] for r in measured]
    pbo = cscv_pbo(matrix, n_blocks=7)

    # what it would take: the Sharpe that sits on the 0.97 contour at this trial count, and the
    # round-trip cost at which this book's own gross edge nets exactly zero
    from mql5bots.analysis.required_dcc import solve_required_sharpe
    required_sr = None
    if trial_var is not None:
        required_sr = solve_required_sharpe(
            lambda s: deflated_sharpe_probability(
                s, n_trials=n_cells_searched, trial_sharpe_variance=trial_var,
                sample_length=len(rets), skew=skew, kurtosis=kurt),
            target=0.97)
    gross_bps = cand["gross_bps_per_rt"]
    required_round_trip_cost_bps = gross_bps          # 2c = gross  ->  break even
    required_cost_per_leg_bps = gross_bps / 2.0

    conditions = {
        "positive_net_at_measured_cost": {
            "basis": "A2's stated model: TWO position changes per round trip",
            "value": net_two,
            "passed": bool(net_two is not None and net_two > 0),
        },
        "positive_net_under_one_leg_reading": {
            "basis": "the cheaper reading K2 uses: 22.185 bps per round trip",
            "value": net_one,
            "passed": bool(net_one is not None and net_one > 0),
        },
        "positive_information_ratio": {
            "basis": "yearly excess over a constant buy-and-hold rate implied by EURUSD -4.61% over 28y",
            "value": ir,
            "passed": bool(ir is not None and ir > 0),
        },
        "deflated_sharpe_ge_0_97": {
            "basis": "period = one year, n = %d, n_trials = %d searched cells, "
                     "trial variance from those cells' own yearly Sharpes" % (len(rets), n_cells_searched),
            "value": phi,
            "passed": bool(phi is not None and phi >= 0.97),
        },
        "pbo_below_0_5": {
            "basis": "CSCV, 7 contiguous 4-year blocks, every 3-of-7 partition",
            "value": pbo,
            "passed": bool(pbo is not None and pbo < 0.5),
        },
    }
    passed = sum(1 for c in conditions.values() if c["passed"])
    record = {
        "unit": "R6",
        "wave": "WAVE_PARAMS",
        "candidate": {"params": cand["params"], "trades": cand["trades"],
                      "gross_bps_per_round_trip": cand["gross_bps_per_rt"],
                      "loo_bps": cand["loo_gross_bps_per_rt"], "t_stat": cand["t_stat"],
                      "realised_only_bps": cand["gross_bps_per_rt_realised_only"],
                      "boundary_carried": cand.get("boundary_carried"),
                      "years_positive": cand.get("years_positive"), "years": cand.get("years")},
        "cells_searched": n_cells_searched,
        "conditions": conditions,
        "conditions_passed": passed,
        "gate_passed": passed == len(conditions),
        "ir_vs_cash": ir_vs_cash,
        "annualised_sharpe_per_year": sr,
        "skew": skew,
        "raw_kurtosis": kurt,
        "trial_sharpe_variance": trial_var,
        "required_sharpe_for_phi_0_97": required_sr,
        # THE DECISIVE SENSITIVITY: the same book, the same Sharpe, priced against the number of
        # trials the hypothesis is declared to have cost. It passes outright at 1-2 trials and
        # fails from 5 -- so what blocks certification is the SEARCH, not the strategy.
        "deflation_by_declared_trials": (
            None if (sr is None or trial_var is None or skew is None) else
            {str(n): deflated_sharpe_probability(
                sr, n_trials=n, trial_sharpe_variance=trial_var,
                sample_length=len(rets), skew=skew, kurtosis=kurt)
             for n in (1, 2, 5, 10, 50, 100, 500, n_cells_searched)}),
        "max_trials_for_phi_0_97": (
            None if (sr is None or trial_var is None or skew is None) else
            max([n for n in range(1, 200) if (
                deflated_sharpe_probability(sr, n_trials=n, trial_sharpe_variance=trial_var,
                                            sample_length=len(rets), skew=skew,
                                            kurtosis=kurt) or 0.0) >= 0.97] or [0])),
        "independent_edges_needed_at_measured_sharpe": (
            None if (sr is None or required_sr is None or sr <= 0) else (required_sr / sr) ** 2),
        "required_round_trip_cost_bps": required_round_trip_cost_bps,
        "required_cost_per_leg_bps": required_cost_per_leg_bps,
        "measured_round_trip_cost_bps": 44.37,
        "cost_reduction_needed_pct": (1.0 - required_round_trip_cost_bps / 44.37) * 100.0,
        "not_measured_rule": "None where a statistic cannot be computed; never 0",
    }

    print("candidate: Apex_SessionBreak %s" % (cand["params"],))
    print("  %d trades | %.4f bps gross | %.4f bps realised-only | LOO %.4f | t %.3f"
          % (cand["trades"], cand["gross_bps_per_rt"], cand["gross_bps_per_rt_realised_only"],
             cand["loo_gross_bps_per_rt"], cand["t_stat"]))
    print()
    for name, c in conditions.items():
        v = c["value"]
        print("  %-40s %-10s %s" % (name, "PASS" if c["passed"] else "FAIL",
                                    ("%.6f" % v) if isinstance(v, (int, float)) else "None"))
    print()
    print("  %d of %d conditions passed%s" % (passed, len(conditions),
                                              "  -- GATE PASSED" if passed == len(conditions) else ""))
    print("  PBO over %d cells: %s" % (n_cells_searched, pbo))
    if required_sr is not None:
        print("  required yearly Sharpe for Phi=0.97 at %d trials: %.4f  (measured %.4f)"
              % (n_cells_searched, required_sr, sr if sr is not None else float('nan')))
    print("  break-even round-trip cost: %.4f bps (measured 44.37) -> needs %.1f%% cheaper execution"
          % (required_round_trip_cost_bps,
             (1.0 - required_round_trip_cost_bps / 44.37) * 100.0))

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
