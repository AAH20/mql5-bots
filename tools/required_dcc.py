#!/usr/bin/env python3
"""WAVE_PARAMS / R3 -- the exact Sharpe each DCC phase signal needed to clear Phi(z) >= 0.97.

Reads the SAME inputs R3 already derived (n_trials, trial variance, sample length, skew, raw
kurtosis) and solves the inverse of signalterm's deflated Sharpe by bisection. The statistic is
not reimplemented; the required value is the Sharpe that sits on the gate's own 0.97 contour.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/required_dcc.py [--write]
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from typing import Any, Dict, List, Optional

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
_SRC = os.path.join(_ROOT, "src")
for p in (_SRC, _ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)

from mql5bots.analysis.required_dcc import TARGET_PHI, solve_required_sharpe  # noqa: E402
from mql5bots.loop.deflator import deflated_sharpe_probability                # noqa: E402

R3 = os.path.join(_ROOT, "out", "wave_rebase", "R3.json")
OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R3_dcc_required.json")


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)

    with open(R3) as fh:
        src = json.load(fh)
    ppy = None
    rows: List[Dict[str, Any]] = []

    for sig in src["signals"]:
        b = sig["deflation_declared_basis"]
        ppy = b.get("periods_per_year") or 252.0

        def phi(s: float, b=b) -> Optional[float]:
            return deflated_sharpe_probability(
                s, n_trials=b["n_trials"], trial_sharpe_variance=b["trial_sharpe_variance"],
                sample_length=b["sample_length"], skew=b["skew"], kurtosis=b["raw_kurtosis"])

        req_pp = solve_required_sharpe(phi, target=TARGET_PHI)
        measured_pp = b["per_period_sharpe"]
        rows.append({
            "cluster": sig["cluster"],
            "n_observations": sig.get("n_observations"),
            "n_trials": b["n_trials"],
            "measured_per_period_sharpe": measured_pp,
            "measured_annualised_sharpe": sig.get("annualised_sharpe"),
            "recorded_phi_z": b.get("phi_z"),
            "deflation_bar_per_period": b.get("bar_per_period"),
            "required_per_period_sharpe_for_0_97": req_pp,
            "required_annualised_sharpe_for_0_97": (req_pp * math.sqrt(ppy)) if req_pp else None,
            "shortfall_per_period": (req_pp - measured_pp) if req_pp is not None else None,
            "multiple_of_measured": (req_pp / measured_pp) if (req_pp and measured_pp) else None,
            "target_phi": TARGET_PHI,
        })

    record = {
        "unit": "R3D",
        "wave": "WAVE_PARAMS",
        "purpose": "the exact per-period Sharpe each DCC phase signal needed to clear Phi(z) >= 0.97",
        "basis": "the signal's own recorded n_trials, trial-Sharpe variance, sample length, skew and "
                 "RAW kurtosis; period = one observation; annualised = per-period x sqrt(252)",
        "statistic": "signalterm deflated Sharpe, called through mql5bots.loop.deflator -- not reimplemented",
        "not_measured_rule": "None where the statistic could not be evaluated; never 0",
        "rows": rows,
    }

    print("%-24s %10s %10s %10s %10s %8s" % (
        "cluster", "phi(z)", "measured", "required", "req ann.", "x meas."))
    print("-" * 78)
    for r in rows:
        def f(x, spec="%.4f"):
            return spec % x if isinstance(x, (int, float)) else "   None"
        print("%-24s %10s %10s %10s %10s %8s" % (
            r["cluster"], f(r["recorded_phi_z"], "%.4f"), f(r["measured_per_period_sharpe"]),
            f(r["required_per_period_sharpe_for_0_97"]),
            f(r["required_annualised_sharpe_for_0_97"]),
            f(r["multiple_of_measured"], "%.2f")))

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
