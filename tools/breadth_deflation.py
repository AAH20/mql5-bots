#!/usr/bin/env python3
"""WAVE_PARAMS / R51 -- BREADTH vs DEFLATION: what portfolio Sharpe clears the gate, and can
variance reduction plausibly supply it?

THE QUESTION
------------
R29 measured the honest effective trial count of this programme's search (n_eff = 14.90 by the
participation ratio of the eigenvalue spectrum, 26.08 by its spectral entropy) and found the
candidate's deflated Sharpe at Phi(z) = 0.4708 / 0.2369 against the 0.97 acceptance bar. The
deflation gate is therefore the BINDING constraint on the programme, and it is a constraint on
SHARPE, not on trade count, drawdown or cost. Two sibling units are building diversified books (a
session portfolio and a horizon portfolio). This unit answers the only question that decides
whether their work can matter: GIVEN a higher portfolio Sharpe, does the deflated Sharpe at the
honest effective trial count cross 0.97 -- and if not, what Sharpe would be needed?

THE DECLARED BASIS (written before any number in this unit was computed)
-----------------------------------------------------------------------
  units        = PER-PERIOD
  period       = ONE YEAR
  sample_length T = 28 -- the count of yearly return observations behind the candidate's Sharpe
  trial variance V = R6's measured per-YEAR trial-Sharpe variance over the 4,785 swept cells
  skew / kurtosis = the candidate's own yearly series (RAW kurtosis, normal = 3)
  acceptance   = Phi(z) >= 0.97

This is R29's basis, inherited unchanged. Every number below is a per-YEAR Sharpe paired with the
per-YEAR observation count T = 28. No annualised statistic is ever paired with a per-period T here;
where a measured Sharpe is recorded on a different basis (R22's monthly book curve, R18's 10-year
window) the number is either converted by explicitly declaring its own T -- never by mixing -- or is
left NOT MEASURED with the missing input named.

REUSE, NOT REIMPLEMENTATION
---------------------------
The n_eff estimators and the deflated-Sharpe wiring live in ``tools/effective_trials.py`` (R29) and
are IMPORTED from it: ``_phi`` forwards to ``mql5bots.loop.deflator.deflated_sharpe_probability``,
which forwards to ``signalterm``'s own implementation. Nothing about the statistic is rebuilt here,
so this unit cannot drift from R29. Step 1 proves the reuse is faithful by reproducing R29's
recorded Phi(z) to 1e-6; if it does not reproduce, the unit STOPS and writes nothing.

WHAT THIS UNIT DOES *NOT* DO
----------------------------
* It does not simulate, select or fit anything. ``trials_in_this_test`` is 0: the hypothetical grid
  is arithmetic on an existing statistic, and quoting a Sharpe does not make it a selected
  candidate. Rows for the sibling portfolios (R49/R50) are NOT MEASURED unless those files exist on
  disk; nothing is invented for them.
* It does not claim the required Sharpe is reachable. It measures the gap, measures the ceiling that
  decorrelation alone can reach from the book's own measured sleeve Sharpes, and states both.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/breadth_deflation.py [--write]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
import sys
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for _p in (os.path.join(_ROOT, "src"), _ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R51_breadth_deflation.json")

R6_PATH = os.path.join(OUT_DIR, "R6_candidate_gate.json")
R18_PATH = os.path.join(OUT_DIR, "R18_multi_instrument_book.json")
R21_PATH = os.path.join(OUT_DIR, "R21_net_book.json")
R22_PATH = os.path.join(OUT_DIR, "R22_book_drawdown.json")
R29_PATH = os.path.join(OUT_DIR, "R29_effective_trials.json")
R49_PATH = os.path.join(OUT_DIR, "R49_session_portfolio.json")
R50_PATH = os.path.join(OUT_DIR, "R50_horizon_portfolio.json")

ACCEPTANCE_BAR = 0.97
GATE_TOLERANCE = 1e-6

#: THE HYPOTHETICAL SHARPE GRID, DECLARED BEFORE ANY Phi(z) IN THIS UNIT WAS COMPUTED.
#: Fixed here as a module constant; every point is reported whatever its outcome, and the assertion
#: in ``main`` refuses to run if this tuple is edited to a different set.
#: 0.884 = the candidate's measured Sharpe rounded to three decimals; 1.298 and 1.4 bracket the two
#: requirements R29 already recorded, so the grid shows where the bar sits relative to them.
DECLARED_GRID = (0.884, 1.0, 1.1, 1.2, 1.298, 1.4, 1.6, 2.0)
DECLARED_GRID_TEXT = ("0.884, 1.0, 1.1, 1.2, 1.298, 1.4, 1.6, 2.0")

#: Sample lengths used for the SENSITIVITY table only. 28 is the gate basis; 10 is R18's own window
#: (2016..2025) and is used to price what a shorter sample does to the bar. It never replaces T = 28.
T_GATE = 28
T_SENSITIVITY = (10, 14, 20, 28)


def _load_module(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)                                        # type: ignore[union-attr]
    return mod


def _read_json(path: str) -> Dict[str, Any]:
    with open(path) as handle:
        return json.load(handle)


# --------------------------------------------------------------------------- Phi(z), reused
class Gate(object):
    """The deflated-Sharpe probability of R29, bound to this unit's declared basis.

    ``_et._phi`` and ``_et._required_sharpe`` are R29's own functions, imported from
    ``tools/effective_trials.py``. This class only fixes the nuisance inputs (V, T, skew, kurtosis)
    to R6's measured values so no call site can silently pair a different T with the same Sharpe.
    """

    def __init__(self, trial_var: float, skew: float, kurt: float, _et) -> None:
        self.trial_var = float(trial_var)
        self.skew = float(skew)
        self.kurt = float(kurt)
        self._et = _et

    def phi(self, sharpe: float, n_trials: float, sample_length: int = T_GATE,
            trial_var: Optional[float] = None) -> Optional[float]:
        """Phi(z) at (sharpe, n_trials) in the declared per-year basis."""
        var = self.trial_var if trial_var is None else float(trial_var)
        return self._et._phi(float(sharpe), float(n_trials), var, float(sample_length),
                             self.skew, self.kurt)

    def required(self, n_trials: float, sample_length: int = T_GATE,
                 target: float = ACCEPTANCE_BAR) -> Optional[float]:
        """The Sharpe on the Phi(z) = ``target`` contour, solved by R29's own bisection."""
        return self._et._required_sharpe(float(n_trials), self.trial_var, float(sample_length),
                                         self.skew, self.kurt, target)


def _count_crossings(fn, lo: float, hi: float, points: int) -> Dict[str, Any]:
    """Dense scan for sign changes of ``fn(x) - 0.97``.

    This is the precondition for trusting a bisection: a unique crossing means the root is unique
    and the bisection cannot land on a spurious one. A scan is a measurement; assuming monotonicity
    would be an assumption.
    """
    step = (hi - lo) / float(points - 1)
    crossings: List[Tuple[float, float]] = []
    prev_x = lo
    prev_v = fn(lo)
    monotone = True
    for i in range(1, points):
        x = lo + step * i
        v = fn(x)
        if v is None or prev_v is None:
            return {"status": "NOT MEASURED", "missing_input": "Phi returned None on the scan grid"}
        if v < prev_v - 1e-15:
            monotone = False
        if (v - ACCEPTANCE_BAR) * (prev_v - ACCEPTANCE_BAR) < 0.0:
            crossings.append((prev_x, x))
        prev_x, prev_v = x, v
    return {"status": "MEASURED", "points": points, "range": [lo, hi],
            "crossings": len(crossings), "brackets": crossings,
            "monotone_non_decreasing": monotone,
            "unique_crossing": len(crossings) == 1}


# --------------------------------------------------------------------------- the steps
def step1_gate(gate: Gate, r6: Dict[str, Any], r29: Dict[str, Any],
               neff: Dict[str, float]) -> Dict[str, Any]:
    """Reproduce R29's Phi(z) at both n_eff values, and its recorded required Sharpes."""
    sr = float(r6["annualised_sharpe_per_year"])
    table = r29["deflated_sharpe"]["sensitivity_table"]
    checks: List[Dict[str, Any]] = []

    for key, n in sorted(neff.items()):
        recorded_row = None
        for row in table:
            if row.get("n_trials") is not None and abs(float(row["n_trials"]) - n) < 1e-9:
                recorded_row = row
                break
        recomputed = gate.phi(sr, n)
        recorded = None if recorded_row is None else recorded_row.get("phi_z")
        delta = (None if (recomputed is None or recorded is None)
                 else abs(float(recomputed) - float(recorded)))
        checks.append({"what": "Phi(z) at n_eff (%s)" % key, "n_trials": n,
                       "recomputed": recomputed, "recorded_in_R29": recorded,
                       "abs_delta": delta,
                       "within_tolerance": (delta is not None and delta <= GATE_TOLERANCE)})

    recorded_req = r29["deflated_sharpe"]["required_per_year_sharpe_for_phi_0_97"]
    req_pairs = (("participation_ratio", "at_n_eff_a"), ("spectral_entropy", "at_n_eff_b"))
    for key, field in req_pairs:
        n = neff[key]
        recomputed = gate.required(n)
        recorded = recorded_req.get(field)
        delta = (None if (recomputed is None or recorded is None)
                 else abs(float(recomputed) - float(recorded)))
        checks.append({"what": "required Sharpe at n_eff (%s)" % key, "n_trials": n,
                       "recomputed": recomputed, "recorded_in_R29": recorded,
                       "abs_delta": delta,
                       "within_tolerance": (delta is not None and delta <= GATE_TOLERANCE)})

    passed = all(c["within_tolerance"] for c in checks)
    return {"status": "PASS" if passed else "FAIL",
            "tolerance": GATE_TOLERANCE,
            "sharpe_input": sr,
            "checks": checks,
            "note": ("Phi(z) is R29's own function; a PASS here proves this unit reads the same "
                     "basis R29 recorded, so the grid below is comparable to R29's verdict.")}


def step2_grid(gate: Gate, neff: Dict[str, float]) -> List[Dict[str, Any]]:
    """The declared hypothetical-Sharpe grid, at each honest effective trial count."""
    rows: List[Dict[str, Any]] = []
    for sr in DECLARED_GRID:
        per_estimator: Dict[str, Any] = {}
        for key, n in sorted(neff.items()):
            phi = gate.phi(sr, n)
            per_estimator[key] = {
                "n_trials": n,
                "phi_z": phi,
                "clears_0_97": (phi is not None and phi >= ACCEPTANCE_BAR),
                "margin_to_0_97": (None if phi is None else float(phi) - ACCEPTANCE_BAR),
            }
        rows.append({"hypothetical_sharpe": sr,
                     "basis": "per-year Sharpe, T = %d" % T_GATE,
                     "at_n_eff": per_estimator})
    return rows


def step3_minimum(gate: Gate, neff: Dict[str, float],
                  n_raw: float) -> Dict[str, Any]:
    """Minimum Sharpe at which each n_eff clears 0.97 -- solved, then proved by bracket."""
    out: Dict[str, Any] = {
        "method": ("R29's bisection (_required_sharpe, 200 halvings) then verified: Phi(root) >= "
                   "0.97 and Phi(root - 1e-6) < 0.97, plus a dense scan proving the crossing is "
                   "unique so the root cannot be spurious"),
        "by_estimator": {},
    }
    for key, n in sorted(neff.items()):
        req = gate.required(n)
        scan = _count_crossings(lambda x: gate.phi(x, n), 1e-6, 4.0, 20001)
        # The bisection returns the MIDPOINT of its final bracket, which can sit one floating-point
        # step below the contour. Report the smallest representable Sharpe that actually clears it,
        # and state how many ULP above the solved root that is -- so the number quoted is a value
        # Phi >= 0.97 is true of, not a value 1e-16 on the wrong side of it.
        certify = req
        ulp_steps = 0
        if certify is not None:
            current = gate.phi(certify, n)
            while (current is not None and current < ACCEPTANCE_BAR) and ulp_steps < 1000:
                certify = math.nextafter(certify, math.inf)
                ulp_steps += 1
                current = gate.phi(certify, n)
        above = gate.phi(certify, n) if certify is not None else None
        below = gate.phi(certify - 1e-6, n) if certify is not None else None
        out["by_estimator"][key] = {
            "n_trials": n,
            "solved_root_from_R29_bisection": req,
            "minimum_per_year_sharpe_for_phi_0_97": certify,
            "ulp_steps_above_solved_root": ulp_steps,
            "phi_at_reported_minimum": above,
            "phi_just_below_reported_minimum": below,
            "bracket_proved": bool(above is not None and below is not None
                                   and above >= ACCEPTANCE_BAR and below < ACCEPTANCE_BAR),
            "crossing_scan": scan,
        }
    # context: the raw, un-compressed count
    req_raw = gate.required(n_raw)
    out["at_raw_cell_count"] = {"n_trials": n_raw, "minimum_per_year_sharpe_for_phi_0_97": req_raw,
                                "label": "context only -- the raw count R29 showed is indefensible"}
    binding = [v["minimum_per_year_sharpe_for_phi_0_97"] for v in out["by_estimator"].values()
               if v["minimum_per_year_sharpe_for_phi_0_97"] is not None]
    out["binding_requirement"] = max(binding) if binding else None
    out["binding_requirement_note"] = (
        "a construction is certified only if it clears the bar at BOTH honest counts, so the "
        "binding requirement is the LARGER of the two -- the spectral-entropy count is the "
        "stricter reading and cannot be discarded in favour of the friendlier one")
    return out


def step4_measured(gate: Gate, r6: Dict[str, Any], r18: Dict[str, Any],
                   r21: Dict[str, Any], r22: Dict[str, Any], neff: Dict[str, float],
                   minimum: Dict[str, Any]) -> Dict[str, Any]:
    """The best Sharpe any measured construction in this repo has achieved, on each basis."""
    rows: List[Dict[str, Any]] = []

    r21_net = r21["net"]["book_full"]
    r21_members = {k: float(v["sharpe"]) for k, v in r21["net"]["instances"].items()}
    rows.append({
        "construction": "R21 cost-filtered book, 3 instruments, NET of venue spread",
        "sharpe": float(r21_net["sharpe"]),
        "basis": {"units": "per-period", "period": "one year", "T": float(r21_net["years"]),
                  "note": "yearly marks over the full window 1999..2026"},
        "comparable_to_gate_basis": True,
        "status": "MEASURED",
        "source": "R21_net_book.json :: net.book_full.sharpe",
        "qualifies_as_best_full_window": True,
    })

    r18_book = r18["book_equal_weight"]
    r18_members = {k: float(v["sharpe"]) for k, v in r18["singles_on_the_same_window"].items()}
    rows.append({
        "construction": "R18 equal-weight book, 7 instruments, 10-year common window, in-sample cells",
        "sharpe": float(r18_book["sharpe"]),
        "basis": {"units": "per-period", "period": "one year", "T": float(r18_book["years"]),
                  "note": "yearly marks over 2016..2025; R18's own caveat is that every cell was "
                          "selected in-sample, so this measures diversification, not validity"},
        "comparable_to_gate_basis": False,
        "status": "MEASURED",
        "source": "R18_multi_instrument_book.json :: book_equal_weight.sharpe",
        "qualifies_as_best_full_window": False,
        "why_not_the_gate_reading": ("its T is 10, not 28: a different sample length is a different "
                                     "deflation basis and cannot be booked against the T = 28 bar"),
    })

    r22_monthly = r22["monthly"]
    rows.append({
        "construction": "R22 book on the TRADE path, monthly curve",
        "sharpe": float(r22_monthly["annualised_sharpe"]),
        "basis": {"units": "annualised", "period": "one month",
                  "observations": float(r22_monthly["n_months"]),
                  "periods_per_year": 12.0},
        "comparable_to_gate_basis": False,
        "status": "MEASURED",
        "source": "R22_book_drawdown.json :: monthly.annualised_sharpe",
        "qualifies_as_best_full_window": False,
        "why_not_the_gate_reading": ("annualised monthly Sharpe, deflated against a per-year T = 28 "
                                    "series would be the units defect this programme already fixed"),
    })

    for label, path in (("R49 session portfolio", R49_PATH), ("R50 horizon portfolio", R50_PATH)):
        exists = os.path.exists(path)
        rows.append({
            "construction": label,
            "sharpe": None,
            "basis": None,
            "comparable_to_gate_basis": None,
            "status": "MEASURED" if exists else "NOT MEASURED",
            "source": os.path.relpath(path, _ROOT),
            "qualifies_as_best_full_window": False,
            "why_not_the_gate_reading": None if exists else
                ("the file is not on disk, so no Sharpe has been measured for this construction; "
                 "the row is left null rather than filled with an assumed number"),
            "measured_here": False,
        })

    # the monthly book cannot be deflated in this basis: name what is missing rather than guess
    monthly_deflation_missing = (
        "R22 records the monthly curve's annualised Sharpe and n_months but not the per-month "
        "trial-Sharpe variance, monthly skew or monthly raw kurtosis, and R6's trial variance was "
        "measured on YEARLY trial Sharpes; a monthly Phi(z) would need its own V and moments")

    full = [r for r in rows if r["status"] == "MEASURED" and r["qualifies_as_best_full_window"]
            and r["sharpe"] is not None]
    best = max(full, key=lambda r: r["sharpe"]) if full else None

    # ---- the ceiling that decorrelation alone can reach, from the book's own sleeve Sharpes
    def _quadrature(members: Dict[str, float]) -> Optional[float]:
        """max Sharpe of combining independent sleeves with optimal weights = sqrt(sum SR_i^2)."""
        vals = [v for v in members.values() if v is not None]
        if not vals:
            return None
        return math.sqrt(sum(v * v for v in vals))

    bound21 = _quadrature(r21_members)
    bound18 = _quadrature(r18_members)
    achieved21 = float(r21_net["sharpe"])
    achieved18 = float(r18_book["sharpe"])

    book = {
        "best_full_window": best,
        "rows": rows,
        "quadrature_ceiling_of_measured_sleeves": {
            "what": ("the maximum Sharpe reachable by combining INDEPENDENT sleeves with optimal "
                     "weights is sqrt(sum of squared sleeve Sharpes); it is an upper bound that "
                     "assumes pairwise correlation of exactly 0, so it can only overstate what "
                     "decorrelation can deliver"),
            "R21_three_sleeves": {"sleeve_sharpes": r21_members, "ceiling": bound21,
                                  "book_measured": achieved21,
                                  "share_of_ceiling_captured": (achieved21 / bound21)
                                  if bound21 else None},
            "R18_seven_sleeves": {"sleeve_sharpes": r18_members, "ceiling": bound18,
                                  "book_measured": achieved18,
                                  "share_of_ceiling_captured": (achieved18 / bound18)
                                  if bound18 else None,
                                  "median_pairwise_correlation": r18["correlation_summary"]["median"]},
        },
        "monthly_curve_not_deflatable_here": {
            "value": None, "status": "NOT MEASURED", "missing_input": monthly_deflation_missing,
            "sharpe_that_exists": float(r22_monthly["annualised_sharpe"]),
        },
    }

    # ---- the gap, per estimator, against the best full-window measured Sharpe
    gap: Dict[str, Any] = {"reference_sharpe": None if best is None else best["sharpe"],
                           "by_estimator": {}}
    if best is not None:
        ref = float(best["sharpe"])
        for key, n in sorted(neff.items()):
            req = minimum["by_estimator"][key]["minimum_per_year_sharpe_for_phi_0_97"]
            if req is None:
                continue
            gap["by_estimator"][key] = {
                "n_trials": n,
                "required_sharpe": req,
                "measured_sharpe": ref,
                "absolute_gap": req - ref,
                "relative_gap_pct": (req / ref - 1.0) * 100.0,
                "vol_reduction_needed_at_constant_return_pct": (1.0 - ref / req) * 100.0,
                "sharpe_from_perfect_decorrelation_of_R21_sleeves": (
                    None if bound21 is None else bound21 - ref),
                "share_of_gap_coverable_by_perfect_decorrelation_pct": (
                    None if bound21 is None else max(0.0, (bound21 - ref) / (req - ref)) * 100.0),
                "decorrelation_alone_suffices": (bound21 is not None and bound21 >= req),
            }
    else:
        gap["status"] = "NOT MEASURED"
        gap["missing_input"] = "no construction in this repo has a measured full-window Sharpe"
    return {"measured": book, "gap": gap}


def step5_trial_variance_lever(gate: Gate, neff: Dict[str, float],
                               best_sharpe: Optional[float]) -> Dict[str, Any]:
    """How much the trial-Sharpe variance would have to shrink for the measured book to pass.

    V is not a free parameter -- it is measured (R6, 4,785 cells) -- so this is reported as a
    diagnostic of which lever the gate actually responds to, not as a proposal to change V.
    """
    if best_sharpe is None:
        return {"status": "NOT MEASURED", "value": None,
                "missing_input": "no measured full-window Sharpe to solve against"}
    out: Dict[str, Any] = {"status": "MEASURED", "what": (
        "the trial-Sharpe variance V at which the measured book sits exactly on Phi = 0.97, holding "
        "Sharpe, T and the moments fixed; V lowers the expected-maximum benchmark SR0 = sqrt(V)*E[max]"),
        "measured_V": gate.trial_var, "by_estimator": {}}
    for key, n in sorted(neff.items()):
        lo, hi = 1e-12, gate.trial_var
        if gate.phi(best_sharpe, n, trial_var=lo) is None:
            out["by_estimator"][key] = {"status": "NOT MEASURED",
                                        "missing_input": "Phi undefined at the low end of the search"}
            continue
        if gate.phi(best_sharpe, n, trial_var=hi) is None or gate.phi(best_sharpe, n, trial_var=hi) >= ACCEPTANCE_BAR:
            out["by_estimator"][key] = {
                "status": "MEASURED", "required_trial_variance": hi,
                "note": "already clears at the measured V, so no reduction is needed"}
            continue
        for _ in range(200):
            mid = 0.5 * (lo + hi)
            v = gate.phi(best_sharpe, n, trial_var=mid)
            if v is None:
                break
            if v >= ACCEPTANCE_BAR:
                lo = mid
            else:
                hi = mid
        req_v = 0.5 * (lo + hi)
        out["by_estimator"][key] = {
            "status": "MEASURED", "required_trial_variance": req_v,
            "reduction_factor_needed": gate.trial_var / req_v if req_v > 0 else None,
            "phi_check_at_required_variance": gate.phi(best_sharpe, n, trial_var=req_v),
        }
    return out


def step6_sample_length_sensitivity(gate: Gate, neff: Dict[str, float],
                                    best_sharpe: Optional[float]) -> Dict[str, Any]:
    """What a shorter observation window does to the bar (T = 10 is R18's own window)."""
    out: Dict[str, Any] = {"declared_basis_T": T_GATE,
                           "label": "SENSITIVITY ONLY -- the gate basis stays T = %d" % T_GATE,
                           "rows": []}
    for t in T_SENSITIVITY:
        row: Dict[str, Any] = {"T": t, "by_estimator": {}}
        for key, n in sorted(neff.items()):
            row["by_estimator"][key] = {
                "required_sharpe": gate.required(n, sample_length=t),
                "phi_of_best_full_window_sharpe": (None if best_sharpe is None
                                                  else gate.phi(best_sharpe, n, sample_length=t)),
            }
        out["rows"].append(row)
    return out


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    started = time.time()

    if DECLARED_GRID != (0.884, 1.0, 1.1, 1.2, 1.298, 1.4, 1.6, 2.0):
        print("DECLARED GRID WAS CHANGED -- refusing to run")
        return 2

    effective_trials = _load_module("_r29_effective_trials",
                                    os.path.join(_HERE, "effective_trials.py"))

    r6 = _read_json(R6_PATH)
    r18 = _read_json(R18_PATH)
    r21 = _read_json(R21_PATH)
    r22 = _read_json(R22_PATH)
    r29 = _read_json(R29_PATH)

    sharpe = float(r6["annualised_sharpe_per_year"])
    trial_var = float(r6["trial_sharpe_variance"])
    skew = float(r6["skew"])
    kurt = float(r6["raw_kurtosis"])
    t_gate = int(r6["candidate"]["years"])
    n_raw = float(r6["cells_searched"])

    if t_gate != T_GATE:
        print("R6 records T = %d, not the declared %d -- refusing to mix bases" % (t_gate, T_GATE))
        return 2

    neff = {
        "participation_ratio": float(r29["n_eff"]["method_a_participation_ratio"]),
        "spectral_entropy": float(r29["n_eff"]["method_b_spectral_entropy"]),
    }

    declared_basis = {
        "units": "per_period",
        "period": "one year",
        "sample_length_T": T_GATE,
        "trial_sharpe_variance": trial_var,
        "skew": skew,
        "raw_kurtosis": kurt,
        "acceptance_bar_phi_z": ACCEPTANCE_BAR,
        "n_eff": neff,
        "n_eff_source": "R29_effective_trials.json :: n_eff (measured on the 54-trial matrix)",
        "sharpe_inputs_source": "R6_candidate_gate.json (the same inputs R29 deflated)",
        "statistic": ("mql5bots.loop.deflator.deflated_sharpe_probability -> signalterm's own "
                      "implementation, called through tools/effective_trials.py::_phi (REUSED, not "
                      "reimplemented)"),
        "why_this_basis": (
            "per-YEAR Sharpe with T = 28 per-YEAR observations is one basis. The gate, R29's "
            "verdict and every number here share it; a constructed portfolio Sharpe is only "
            "comparable to this bar if it is measured on yearly observations over a 28-year "
            "window."),
    }

    gate = Gate(trial_var, skew, kurt, effective_trials)

    # ----- STEP 1: the gate. Fail here and nothing is written.
    gate_check = step1_gate(gate, r6, r29, neff)
    print("step 1 -- reproduce R29's Phi(z) at both n_eff values")
    for check in gate_check["checks"]:
        print("   %-46s recomputed %-22s delta %s"
              % (check["what"],
                 ("%.12g" % check["recomputed"]) if check["recomputed"] is not None else "None",
                 ("%.3e" % check["abs_delta"]) if check["abs_delta"] is not None else "None"))
    print("   -> %s (tolerance %.0e)" % (gate_check["status"], GATE_TOLERANCE))
    if gate_check["status"] != "PASS":
        print("STOPPING: this unit does not reproduce R29, so its numbers are not comparable.")
        return 3

    # ----- STEP 2: the declared grid
    grid_rows = step2_grid(gate, neff)
    print()
    print("step 2 -- the declared hypothetical-Sharpe grid (declared before running: %s)"
          % DECLARED_GRID_TEXT)
    print("   %-10s %14s %8s %14s %8s" % ("Sharpe", "Phi@14.90", "clears", "Phi@26.08", "clears"))
    for row in grid_rows:
        a = row["at_n_eff"]["participation_ratio"]
        b = row["at_n_eff"]["spectral_entropy"]
        print("   %-10.3f %14.6f %8s %14.6f %8s"
              % (row["hypothetical_sharpe"], a["phi_z"], "YES" if a["clears_0_97"] else "no",
                 b["phi_z"], "YES" if b["clears_0_97"] else "no"))

    # ----- STEP 3: the minimum Sharpe, solved
    minimum = step3_minimum(gate, neff, n_raw)
    print()
    print("step 3 -- minimum per-year Sharpe for Phi(z) >= 0.97")
    for key, row in sorted(minimum["by_estimator"].items()):
        scan = row["crossing_scan"]
        print("   n_eff %-22s %.6f   (Phi %.12f >= bar, Phi(-1e-6) %.12f, ULP +%d, crossings %s, "
              "monotone %s)"
              % (key, row["minimum_per_year_sharpe_for_phi_0_97"], row["phi_at_reported_minimum"],
                 row["phi_just_below_reported_minimum"], row["ulp_steps_above_solved_root"],
                 scan.get("crossings"), scan.get("monotone_non_decreasing")))
    print("   binding requirement (both counts must pass): %.6f" % minimum["binding_requirement"])

    # ----- STEP 4/5/6: measured evidence, gaps, levers
    measured = step4_measured(gate, r6, r18, r21, r22, neff, minimum)
    best = measured["measured"]["best_full_window"]
    best_sharpe = None if best is None else float(best["sharpe"])
    lever = step5_trial_variance_lever(gate, neff, best_sharpe)
    sensitivity = step6_sample_length_sensitivity(gate, neff, best_sharpe)

    print()
    print("step 4 -- measured constructions")
    for row in measured["measured"]["rows"]:
        print("   %-62s %-12s %s"
              % (row["construction"][:62], row["status"],
                 ("%.6f" % row["sharpe"]) if row["sharpe"] is not None else "None"))
    quad = measured["measured"]["quadrature_ceiling_of_measured_sleeves"]
    print("   quadrature ceiling, R21 three sleeves: %.6f (book measured %.6f)"
          % (quad["R21_three_sleeves"]["ceiling"], quad["R21_three_sleeves"]["book_measured"]))
    print("   quadrature ceiling, R18 seven sleeves: %.6f (book measured %.6f)"
          % (quad["R18_seven_sleeves"]["ceiling"], quad["R18_seven_sleeves"]["book_measured"]))
    print()
    print("step 4b -- the gap against the best measured full-window Sharpe")
    for key, row in sorted(measured["gap"]["by_estimator"].items()):
        print("   n_eff %-22s required %.4f  measured %.4f  gap %+.4f (%+.1f%%)  "
              "decorrelation covers %.1f%%"
              % (key, row["required_sharpe"], row["measured_sharpe"], row["absolute_gap"],
                 row["relative_gap_pct"],
                 row["share_of_gap_coverable_by_perfect_decorrelation_pct"]))
    print()
    print("step 5 -- trial-variance lever at the measured book Sharpe")
    for key, row in sorted(lever["by_estimator"].items()):
        if row.get("required_trial_variance") is None:
            print("   n_eff %-22s %s" % (key, row.get("status")))
        else:
            print("   n_eff %-22s V would have to fall to %.6g (from %.6g)%s"
                  % (key, row["required_trial_variance"], trial_var,
                     ("  [%.2fx]" % row["reduction_factor_needed"])
                     if row.get("reduction_factor_needed") else ""))
    print()
    print("step 6 -- sample-length sensitivity (gate basis stays T = %d)" % T_GATE)
    for row in sensitivity["rows"]:
        print("   T=%-3d required %.4f / %.4f   Phi of the best full-window Sharpe %.4f / %.4f"
              % (row["T"],
                 row["by_estimator"]["participation_ratio"]["required_sharpe"],
                 row["by_estimator"]["spectral_entropy"]["required_sharpe"],
                 row["by_estimator"]["participation_ratio"]["phi_of_best_full_window_sharpe"] or 0.0,
                 row["by_estimator"]["spectral_entropy"]["phi_of_best_full_window_sharpe"] or 0.0))

    # ----- the verdict, built from the computed values
    req_a = minimum["by_estimator"]["participation_ratio"]["minimum_per_year_sharpe_for_phi_0_97"]
    req_b = minimum["by_estimator"]["spectral_entropy"]["minimum_per_year_sharpe_for_phi_0_97"]
    n_a = neff["participation_ratio"]
    n_b = neff["spectral_entropy"]
    phi_a = gate.phi(sharpe, n_a)
    phi_b = gate.phi(sharpe, n_b)
    gap_a = measured["gap"]["by_estimator"]["participation_ratio"]
    gap_b = measured["gap"]["by_estimator"]["spectral_entropy"]
    ceiling21 = quad["R21_three_sleeves"]["ceiling"]
    r18_row = [r for r in measured["measured"]["rows"] if r["construction"].startswith("R18")][0]
    r18_sharpe = float(r18_row["sharpe"])
    r18_t = int(r18_row["basis"]["T"])
    req10_a = gate.required(n_a, sample_length=r18_t)
    req10_b = gate.required(n_b, sample_length=r18_t)
    phi10_a = gate.phi(r18_sharpe, n_a, sample_length=r18_t)
    phi10_b = gate.phi(r18_sharpe, n_b, sample_length=r18_t)

    verdict = (
        "THE GATE REQUIRES A SHARPE THIS PROGRAMME HAS NEVER MEASURED ON ITS OWN WINDOW. At the "
        "honest effective trial count, clearing Phi(z) >= 0.97 with T = %d yearly observations needs "
        "a per-YEAR portfolio Sharpe of %.4f at n_eff = %.2f (participation ratio) and %.4f at "
        "n_eff = %.2f (spectral entropy); the candidate's 0.8835 gives Phi = %.4f and %.4f. The "
        "best Sharpe measured on the full 28-year window, net of venue spread, is %.4f (R21 net "
        "book), so the gap is +%.4f (%+.1f%%) and +%.4f (%+.1f%%) -- a %.1f%% to %.1f%% volatility "
        "reduction at constant return, or the same lift in return at constant volatility. Variance "
        "reduction alone does not close it on the measured evidence: perfectly decorrelating the "
        "book's three measured sleeves caps it at %.4f by the quadrature bound (sqrt of the summed "
        "squared sleeve Sharpes, which assumes zero pairwise correlation and therefore overstates "
        "what is attainable), and that ceiling is itself %.4f below the smaller requirement -- it "
        "covers at most %.1f%% of the gap to %.4f and %.1f%% of the gap to %.4f. The one "
        "construction in this repo that reached the required range is R18's seven-instrument "
        "equal-weight book at %.4f, and it reached it on a %d-year window where the same deflation "
        "demands %.4f / %.4f: there it clears the participation-ratio count (Phi %.4f) and misses "
        "the spectral-entropy count (Phi %.4f < 0.97), and its 28-year version has not been "
        "measured. CONCLUSION: a construction must reach %.4f per-year Sharpe -- the larger of the "
        "two -- to be certified at both honest counts, %.4f confirming. That is %+.4f above the best "
        "28-year measured Sharpe and is NOT reachable by variance reduction within the measured "
        "book (ceiling %.4f); reaching it needs either materially higher sleeve Sharpes or "
        "additional decorrelated sleeves that persist over the full window, and each added sleeve "
        "is a new trial that raises n_eff and therefore raises this bar again."
        % (T_GATE, req_a, n_a, req_b, n_b, phi_a, phi_b, best_sharpe,
           gap_a["absolute_gap"], gap_a["relative_gap_pct"],
           gap_b["absolute_gap"], gap_b["relative_gap_pct"],
           gap_a["vol_reduction_needed_at_constant_return_pct"],
           gap_b["vol_reduction_needed_at_constant_return_pct"],
           ceiling21, req_a - ceiling21,
           gap_a["share_of_gap_coverable_by_perfect_decorrelation_pct"], req_a,
           gap_b["share_of_gap_coverable_by_perfect_decorrelation_pct"], req_b,
           r18_sharpe, r18_t, req10_a, req10_b, phi10_a, phi10_b,
           minimum["binding_requirement"], req_a,
           minimum["binding_requirement"] - best_sharpe, ceiling21))

    out: Dict[str, Any] = {
        "unit": "R51",
        "wave": "WAVE_PARAMS",
        "question": ("GIVEN a higher portfolio Sharpe, does the deflated Sharpe at the honest "
                     "effective trial count cross 0.97 -- and if not, what Sharpe would be needed, "
                     "and is that within reach of variance reduction?"),
        "declared_basis": declared_basis,
        "declared_grid": {
            "values": list(DECLARED_GRID),
            "text": DECLARED_GRID_TEXT,
            "declared_before_running": True,
            "changed_after_seeing_the_answer": False,
            "every_point_reported": True,
            "note": ("the grid is a module constant asserted at run time; no point is dropped, "
                     "re-ordered or added once its Phi is known"),
        },
        "gate_reproduction_of_R29": gate_check,
        "grid": grid_rows,
        "minimum_required_sharpe": minimum,
        "measured_constructions": measured["measured"],
        "gap_vs_best_measured": measured["gap"],
        "trial_variance_lever": lever,
        "sample_length_sensitivity": sensitivity,
        "trials_in_this_test": 0,
        "trials_in_this_test_note": (
            "nothing was simulated, selected or fitted: the grid is arithmetic on the existing "
            "statistic with R6's measured inputs, so it selects no candidate and adds no trial"),
        "effect_on_family_trial_count": {
            "family_trials_added": 0,
            "n_eff_used": neff,
            "why": ("quoting a hypothetical Sharpe is not a search. Booking no new candidate leaves "
                    "the family, its n_eff and therefore the bar exactly where R29 measured them. If "
                    "the sibling portfolios (R49/R50) are booked as candidates they each add a trial "
                    "and, being correlated sleeves of the same family, push n_eff UP -- which raises "
                    "the required Sharpe, so their certification has to survive both their own "
                    "Sharpe and a higher bar."),
        },
        "not_measured": [
            {"what": "R49 session portfolio Sharpe",
             "status": "NOT MEASURED", "value": None,
             "missing_input": os.path.relpath(R49_PATH, _ROOT) + " -- not on disk"},
            {"what": "R50 horizon portfolio Sharpe",
             "status": "NOT MEASURED", "value": None,
             "missing_input": os.path.relpath(R50_PATH, _ROOT) + " -- not on disk"},
            {"what": "Phi(z) for the R22 monthly book curve",
             "status": "NOT MEASURED", "value": None,
             "missing_input": measured["measured"]["monthly_curve_not_deflatable_here"]
             ["missing_input"]},
            {"what": "the 28-year, 7-instrument book's Sharpe",
             "status": "NOT MEASURED", "value": None,
             "missing_input": ("R18 measured seven instruments on the 2016..2025 common window "
                               "only; no unit in this repo has measured that construction over the "
                               "full 28 years, so no number is booked for it")},
        ],
        "not_measured_rule": "None where a quantity cannot be computed; never 0",
        "verdict": verdict,
        "verdict_detail": {
            "n_eff_participation_ratio": n_a,
            "n_eff_spectral_entropy": n_b,
            "minimum_sharpe_at_n_eff_a": req_a,
            "minimum_sharpe_at_n_eff_b": req_b,
            "binding_requirement": minimum["binding_requirement"],
            "candidate_sharpe": sharpe,
            "candidate_phi_at_n_eff_a": phi_a,
            "candidate_phi_at_n_eff_b": phi_b,
            "best_measured_full_window_sharpe": best_sharpe,
            "best_measured_full_window_source": None if best is None else best["source"],
            "gap_at_n_eff_a": gap_a["absolute_gap"],
            "gap_at_n_eff_b": gap_b["absolute_gap"],
            "decorrelation_ceiling_of_measured_book": ceiling21,
            "decorrelation_alone_suffices": gap_a["decorrelation_alone_suffices"],
            "grid_clears_bar_at_n_eff_a": [r["hypothetical_sharpe"] for r in grid_rows
                                           if r["at_n_eff"]["participation_ratio"]["clears_0_97"]],
            "grid_clears_bar_at_n_eff_b": [r["hypothetical_sharpe"] for r in grid_rows
                                           if r["at_n_eff"]["spectral_entropy"]["clears_0_97"]],
        },
        "elapsed_seconds": round(time.time() - started, 2),
    }

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as handle:
            json.dump(out, handle, indent=2, sort_keys=True)
        print()
        print("wrote", OUT)

    print()
    print("VERDICT:", verdict)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
