#!/usr/bin/env python3
"""WAVE_PARAMS / R61 -- deflate the SURVIVING compression DIFFERENCE claim at 180 trials.

THE QUESTION
------------
R54 measured a compression edge as a LEVEL: the compressed arm's 9.216 net bps per trade.  R57
deflated that level at the programme's honest family count (180 trials) and it FAILED: per-year
Sharpe 1.5388 against a required 1.8710, Phi(z) 0.7489 against the 0.97 bar.

R58 then showed the level was partly a skip artefact.  A first 1-minute bar that touches both the
entry and the stop level cannot be sequenced from M1 data, and R54 dropped those days -- 6.12x more
often on the compressed arm (9.35%) than on the control (1.53%).  Resolving that ambiguity
SYMMETRICALLY, by DEFERRING the entry instead of dropping the day, leaves a much smaller level:
2.263 net bps on the compressed arm against -1.275 on the control.

So the claim that survived R58 is not the level.  It is the DIFFERENCE: compression adds return
over uncompressed days, and that difference is +3.538 bps at t 3.94.  The level has already been
deflated and failed.  The DIFFERENCE has never been deflated by anyone.  That is this unit's whole
job, and it is done on the DEFER treatment (R58's T1), not on the baseline skip (T2), because T1 is
the treatment R58's verdict rests on.

WHAT IS REUSED AND WHAT IS NEW
------------------------------
Nothing about the deflation is reimplemented.  ``_phi`` and ``_required_sharpe`` are imported
VERBATIM from ``tools/effective_trials.py`` -- the same functions R29, R51 and R57 call -- and the
statistic underneath them is ``mql5bots.loop.deflator.deflated_sharpe_probability``, i.e.
``signalterm``'s own implementation.  The new work is (a) the two gates, (b) the per-year paired
difference series, and (c) the comparison against the level.

DECLARED SHARPE BASIS -- read this before reading any Phi below
--------------------------------------------------------------
  units            = PER-PERIOD
  period           = ONE YEAR
  observation      = the compressed arm's MEAN NET bps PER TRADE in that calendar year MINUS the
                     control arm's MEAN NET bps PER TRADE in the SAME calendar year
  T                = 27 -- the count of calendar years in which BOTH arms have trades
  sharpe           = mean(per-year differences) / stdev(per-year differences, ddof=1)
  trial variance V = R6_candidate_gate.json :: trial_sharpe_variance = 0.2580486855898455
                     (the population variance of the per-YEAR Sharpes of the 4,785 swept cells --
                     the same V R29, R51 and R57 use, inherited and NOT re-chosen)
  skew / kurtosis  = this difference series' own 27 yearly observations, population moments,
                     raw kurtosis (normal = 3), matching R6's "raw_kurtosis" convention

WHAT THIS BASIS IS, AND WHAT IT IS NOT.  Every element is per YEAR: the statistic, the observation
count, and the trial variance.  A per-trade difference t of 3.944 over 24,384 trades is NOT a
Sharpe and is NOT annualised here: multiplying it by sqrt(trades / T) would inflate it by roughly
sqrt(900) = 30 and the resulting number is an artefact of assuming i.i.d. trades, which R54's own
caveat says the data contradicts (adjacent breakout days sit inside one volatility regime).  That
form is computed once below ONLY to show how large the artefact is, is labelled as not being a
Sharpe, and is used for nothing.

THE ONE THING THIS BASIS CANNOT SETTLE, STATED UP FRONT.  V is the dispersion of per-year Sharpes
of the LEVEL across the swept cells.  The dispersion of per-year DIFFERENCE Sharpes across trials
has never been measured by this programme and is not on disk, so it is NOT MEASURED here rather
than assumed.  R6's V is the friendlier of the two V's the programme has recorded (the compression
family's own V is 0.4886, 1.89x larger), so every Phi below is repeated at that larger V as a
labelled sensitivity and the verdict does not depend on the choice.

GATES -- the unit stops without writing if either fails
------------------------------------------------------
  1. Phi(z) at R29's two effective counts must reproduce R57's recorded gate to 1e-9:
     Phi(14.898058034211884) = 0.47080872075027724 and Phi(26.083754177095766) =
     0.2368945975739454, on R51's basis (Sharpe 0.8835492522436691, T 28, V 0.2580486855898455,
     skew 0.2483202897338874, raw kurtosis 2.2913232171712).
  2. R58's T1 DEFER figures must be recomputed from the recorded trades: compressed +2.263 net bps,
     control -1.275, difference +3.538, Welch t 3.944, on 14,002 and 10,382 trades.
  A PASS on both means the Phi tables below are read on R57's basis, so the difference's Phi is
  comparable to the same 0.97 bar the level was judged against.

WHAT IS *NOT* CLAIMED
---------------------
* No simulation, no re-selection, no fitting: every number is arithmetic on R58's recorded trade
  lists, R57's recorded basis constants and R6's recorded V.  ``trials_in_this_test`` is 0.
* Phi is NOT MEASURED on the open interval 1 < n < 2: ``expected_max_sharpe`` has no value at
  N < 2 because Phi^-1(1 - 1/N) is undefined there.  That gap is reported as a gap, never as 0.0.
* The paired per-year difference is NOT the same statistic R58 recorded as its year-clustered
  difference (4.4476 bps, t 3.5347).  R58 differenced two UNEQUAL year sets (28 compressed years
  against 27 control years, 1999 having no control trades).  This unit pairs WITHIN year and so
  has T = 27.  Both are reported; neither is presented as the other.
* Every quantity that cannot be computed is ``None`` with the missing input named -- never 0.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/compression_diff_deflation.py [--write]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
import statistics
import sys
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for _p in (os.path.join(_ROOT, "src"), _ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R61_compression_diff_deflation.json")
R6 = os.path.join(OUT_DIR, "R6_candidate_gate.json")
R57 = os.path.join(OUT_DIR, "R57_compression_deflation.json")
R58 = os.path.join(OUT_DIR, "R58_compression_ambiguity.json")

ACCEPTANCE_BAR = 0.97
GATE_TOL = 1e-9

# R29's / R51's / R57's recorded gate: (n_trials, Phi) on R51's candidate basis.  Fixed here, in a
# constant, before any Phi of this unit is computed.
GATE_N_EFF = ((14.898058034211884, 0.47080872075027724),
              (26.083754177095766, 0.2368945975739454))
R51_BASIS = {"sharpe": 0.8835492522436691, "T": 28.0, "trial_var": 0.2580486855898455,
             "skew": 0.2483202897338874, "kurt": 2.2913232171712}

# R58's T1 DEFER record -- the numbers the gate must rebuild from the trade lists.
R58_T1 = {"compressed_net_bps": 2.262501812603381,
          "control_net_bps": -1.2754474416888895,
          "difference_bps": 3.53794925429227,
          "difference_t": 3.9442725009393933,
          "compressed_trades": 14002,
          "control_trades": 10382}

# The trial counts R57 reads, plus the count this unit adds for the record (180 is the gate count).
TRIAL_COUNTS: Tuple[int, ...] = (1, 2, 3, 40, 159, 180)
FAMILY_TRIAL_COUNT = 180.0

# R57's recorded level deflation at 180 trials -- reproduced, never re-derived into a new reading.
R57_LEVEL = {"sharpe": 1.5387542098535834, "T": 28, "phi_at_180": 0.7488905007148379,
             "required_at_180": 1.870972943707824, "shortfall_sharpe": 0.3322187338542406,
             "sd_ddof1": 6.722387460393682, "skew": 0.5682285353507985,
             "kurt": 3.1128894081553327}


def _mod(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)                                   # type: ignore[union-attr]
    return mod


ET = _mod("_r61_effective_trials", os.path.join(_HERE, "effective_trials.py"))   # REUSE, unmodified


def _phi(sr: Optional[float], n_trials: Optional[float], trial_var: Optional[float],
         T: Optional[float], skew: Optional[float], kurt: Optional[float]) -> Optional[float]:
    """R29's own Phi -- forwarded from tools/effective_trials.py, not reimplemented."""
    if sr is None or n_trials is None or trial_var is None or T is None:
        return None
    if skew is None or kurt is None:
        return None
    return ET._phi(sr, n_trials, trial_var, T, skew, kurt)


def _required(n_trials: Optional[float], trial_var: Optional[float], T: Optional[float],
              skew: Optional[float], kurt: Optional[float]) -> Optional[float]:
    """R29's own bisection for the Phi = 0.97 contour -- forwarded, not reimplemented."""
    if n_trials is None or trial_var is None or T is None or skew is None or kurt is None:
        return None
    return ET._required_sharpe(n_trials, trial_var, T, skew, kurt)


def _load(path: str) -> Optional[Dict[str, Any]]:
    if not os.path.exists(path):
        return None
    with open(path) as fh:
        return json.load(fh)


# --------------------------------------------------------------------------- moments, Sharpe, t
def _moments(xs: Sequence[float]) -> Tuple[float, float]:
    """Population skewness and RAW kurtosis (normal = 3) -- R6's and R57's convention."""
    n = len(xs)
    mu = sum(xs) / n
    m2 = sum((x - mu) ** 2 for x in xs) / n
    m3 = sum((x - mu) ** 3 for x in xs) / n
    m4 = sum((x - mu) ** 4 for x in xs) / n
    if m2 <= 0:
        return (None, None)                                        # type: ignore[return-value]
    return m3 / m2 ** 1.5, m4 / m2 ** 2


def _sharpe(series: Sequence[float]) -> Optional[float]:
    """Per-period Sharpe: mean / stdev(ddof=1).  The period is declared by the caller."""
    if len(series) < 2:
        return None
    sd = statistics.stdev(series)
    if sd <= 0:
        return None
    return statistics.mean(series) / sd


def _arm_stats(trades: Sequence[Dict[str, Any]], key: str) -> Dict[str, Any]:
    xs = [t[key] for t in trades]
    n = len(xs)
    mu = statistics.mean(xs) if xs else None
    sd = statistics.stdev(xs) if n > 1 else None
    return {"n": n, "mean_bps": mu, "sd_bps": sd,
            "se_bps": (sd / math.sqrt(n)) if (sd is not None and n > 0) else None,
            "t_stat": (mu / (sd / math.sqrt(n))) if (sd and sd > 0 and mu is not None) else None}


def _welch(a: Sequence[float], b: Sequence[float]) -> Dict[str, Any]:
    """Difference of means with Welch's unequal-variance standard error -- R58's own test."""
    na, nb = len(a), len(b)
    if na < 2 or nb < 2:
        return {"mean_diff_bps": None, "se_diff_bps": None, "t": None, "welch_df": None}
    ma, mb = statistics.mean(a), statistics.mean(b)
    va, vb = statistics.variance(a), statistics.variance(b)
    se = math.sqrt(va / na + vb / nb)
    df_num = (va / na + vb / nb) ** 2
    df_den = (va / na) ** 2 / (na - 1) + (vb / nb) ** 2 / (nb - 1)
    return {"mean_diff_bps": ma - mb, "se_diff_bps": se,
            "t": (ma - mb) / se if se > 0 else None,
            "welch_df": df_num / df_den if df_den > 0 else None}


# --------------------------------------------------------------------------- gate 1: R57's Phi
def gate_1_r57_phi() -> Dict[str, Any]:
    checks: List[Dict[str, Any]] = []
    for n_trials, recorded in GATE_N_EFF:
        recomputed = _phi(R51_BASIS["sharpe"], n_trials, R51_BASIS["trial_var"], R51_BASIS["T"],
                          R51_BASIS["skew"], R51_BASIS["kurt"])
        delta = None if recomputed is None else abs(recomputed - recorded)
        checks.append({"what": "Phi(z) at R29 n_eff, on R51's candidate basis",
                       "n_trials": n_trials, "recorded_in_R57": recorded,
                       "recomputed": recomputed, "abs_delta": delta,
                       "within_1e_9": (delta is not None and delta <= GATE_TOL)})
    passed = all(c["within_1e_9"] for c in checks)
    return {"status": "PASS" if passed else "FAIL", "checks": checks,
            "basis": dict(R51_BASIS), "tolerance": GATE_TOL,
            "note": "Phi is R57's own statistic, called through R29's _phi.  A PASS proves this "
                    "unit reads the same basis the level was judged on, so every Phi below is "
                    "comparable to the same 0.97 bar."}


# --------------------------------------------------------------------------- gate 2: R58's T1
def gate_2_r58_defer(r58: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if r58 is None:
        return {"status": "FAIL", "checks": [], "missing_input": R58}
    t1 = (r58.get("treatments") or {}).get("T1_defer") or {}
    arms = t1.get("arms") or {}
    comp_trades = (arms.get("COMPRESSED") or {}).get("trades") or []
    ctrl_trades = (arms.get("UNCOMPRESSED") or {}).get("trades") or []
    if not comp_trades or not ctrl_trades:
        return {"status": "FAIL", "checks": [],
                "missing_input": "R58 :: treatments.T1_defer.arms[*].trades"}

    comp = _arm_stats(comp_trades, "net_bps")
    ctrl = _arm_stats(ctrl_trades, "net_bps")
    welch = _welch([t["net_bps"] for t in comp_trades], [t["net_bps"] for t in ctrl_trades])

    pairs = (("compressed_net_bps", comp["mean_bps"]),
             ("control_net_bps", ctrl["mean_bps"]),
             ("difference_bps", welch["mean_diff_bps"]),
             ("difference_t", welch["t"]),
             ("compressed_trades", float(comp["n"])),
             ("control_trades", float(ctrl["n"])))
    checks: List[Dict[str, Any]] = []
    for field, recomputed in pairs:
        recorded = R58_T1[field]
        delta = None if recomputed is None else abs(float(recomputed) - float(recorded))
        checks.append({"field": field, "recorded": recorded, "recomputed": recomputed,
                       "abs_delta": delta,
                       "within_1e_9": (delta is not None and delta <= GATE_TOL)})
    passed = all(c["within_1e_9"] for c in checks)
    return {"status": "PASS" if passed else "FAIL", "checks": checks, "tolerance": GATE_TOL,
            "treatment": "T1_defer -- the symmetric treatment R58's verdict rests on",
            "welch_df": welch["welch_df"], "se_net_diff_bps": welch["se_diff_bps"],
            "note": "recomputed from R58's recorded per-trade net_bps lists, unmodified; the "
                    "difference is Welch's unequal-variance test, the same test R58 used"}


# --------------------------------------------------------------------------- the year series
def year_series(comp_trades: Sequence[Dict[str, Any]],
                ctrl_trades: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Per calendar year: compressed mean net bps minus control mean net bps, both arms present."""
    def bucket(trades: Sequence[Dict[str, Any]]) -> Dict[int, List[float]]:
        out: Dict[int, List[float]] = {}
        for t in trades:
            out.setdefault(int(t["year"]), []).append(float(t["net_bps"]))
        return out

    bc, bu = bucket(comp_trades), bucket(ctrl_trades)
    comp_years, ctrl_years = sorted(bc), sorted(bu)
    both = sorted(set(comp_years) & set(ctrl_years))
    rows: List[Dict[str, Any]] = []
    for y in both:
        mc = statistics.mean(bc[y])
        mu = statistics.mean(bu[y])
        rows.append({"year": y, "compressed_mean_net_bps": mc, "control_mean_net_bps": mu,
                     "difference_bps": mc - mu,
                     "compressed_trades": len(bc[y]), "control_trades": len(bu[y])})
    return {"rows": rows, "T": len(both), "compressed_years": comp_years,
            "control_years": ctrl_years,
            "compressed_only_years": sorted(set(comp_years) - set(ctrl_years)),
            "control_only_years": sorted(set(ctrl_years) - set(comp_years))}


def difference_statistic(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    d = [float(r["difference_bps"]) for r in rows]
    if len(d) < 2:
        return {"status": "NOT MEASURED", "missing_input": "fewer than 2 paired years"}
    skew, kurt = _moments(d)
    sharpe = _sharpe(d)
    mu = statistics.mean(d)
    sd = statistics.stdev(d)
    return {"status": "MEASURED", "T": len(d), "mean_bps": mu, "sd_ddof1_bps": sd,
            "se_bps": sd / math.sqrt(len(d)),
            "sharpe_per_year": sharpe,
            "t_years": (sharpe * math.sqrt(len(d))) if sharpe is not None else None,
            "years_positive": sum(1 for x in d if x > 0),
            "years_negative": sum(1 for x in d if x < 0),
            "min_bps": min(d), "max_bps": max(d),
            "skew_population": skew, "raw_kurtosis_population": kurt,
            "units": "per_period", "period": "one year",
            "observation": "compressed arm mean net bps per trade that year MINUS control arm "
                           "mean net bps per trade the same year",
            "sharpe_formula": "mean(per-year differences) / stdev(per-year differences, ddof=1)"}


# --------------------------------------------------------------------------- the deflation table
def deflation_rows(sharpe: Optional[float], T: Optional[float], skew: Optional[float],
                   kurt: Optional[float], trial_var: Optional[float],
                   counts: Sequence[float]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for n in counts:
        phi = _phi(sharpe, n, trial_var, T, skew, kurt)
        req = _required(n, trial_var, T, skew, kurt)
        row: Dict[str, Any] = {"n_trials": float(n), "phi_z": phi,
                               "clears_0_97": (None if phi is None else phi >= ACCEPTANCE_BAR),
                               "required_sharpe_for_0_97": req,
                               "shortfall_sharpe": (None if (req is None or sharpe is None)
                                                    else req - sharpe)}
        if req is None:
            row["required_sharpe_note"] = (
                "None is not missing data: at n_trials = 1 the expected-maximum benchmark is "
                "undefined and Phi is identically 1.0, so no finite Sharpe fails the bar and there "
                "is nothing to invert for. Phi is NOT MEASURED for 1 < N < 2 (see not_measured).")
        if phi is None and not (1.0 < float(n) < 2.0):
            row["phi_note"] = "NOT MEASURED -- see not_measured"
        rows.append(row)
    return rows


def breakeven(sharpe: Optional[float], T: Optional[float], skew: Optional[float],
              kurt: Optional[float], trial_var: Optional[float]) -> Optional[float]:
    """Largest trial count at which Phi still clears 0.97.  None when even N = 2 fails.

    The search starts at N = 2 because Phi is undefined below it (``expected_max_sharpe`` has no
    value at N < 2).  None therefore means "does not clear at any definable count", which is a
    measurement, not a gap.
    """
    if sharpe is None or T is None or skew is None or kurt is None or trial_var is None:
        return None
    phi_two = _phi(sharpe, 2.0, trial_var, T, skew, kurt)
    if phi_two is None or phi_two < ACCEPTANCE_BAR:
        return None
    lo, hi = 2.0, 1e6
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        v = _phi(sharpe, mid, trial_var, T, skew, kurt)
        if v is None:
            return None
        if v >= ACCEPTANCE_BAR:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


# --------------------------------------------------------------------------- main
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    t0 = time.time()

    r6 = _load(R6)
    r57 = _load(R57)
    r58 = _load(R58)

    # ---- GATE 1 -----------------------------------------------------------------
    g1 = gate_1_r57_phi()
    print("GATE 1 (R57/R51 Phi reproduction):", g1["status"])
    for c in g1["checks"]:
        print("   n=%.6f recomputed=%.17g recorded=%.17g delta=%s"
              % (c["n_trials"], c["recomputed"], c["recorded_in_R57"], c["abs_delta"]))
    if g1["status"] != "PASS":
        print("STOP: gate 1 failed -- no output written.", file=sys.stderr)
        return 1

    # ---- GATE 2 -----------------------------------------------------------------
    g2 = gate_2_r58_defer(r58)
    print("GATE 2 (R58 T1 DEFER reproduction):", g2["status"])
    for c in g2["checks"]:
        print("   %-20s recorded=%.17g recomputed=%.17g delta=%s"
              % (c["field"], float(c["recorded"]), float(c["recomputed"]), c["abs_delta"]))
    if g2["status"] != "PASS":
        print("STOP: gate 2 failed -- no output written.", file=sys.stderr)
        return 1

    t1 = r58["treatments"]["T1_defer"]
    comp_trades = t1["arms"]["COMPRESSED"]["trades"]
    ctrl_trades = t1["arms"]["UNCOMPRESSED"]["trades"]

    # ---- the per-year paired difference ----------------------------------------
    ys = year_series(comp_trades, ctrl_trades)
    diff = difference_statistic(ys["rows"])
    sharpe = diff["sharpe_per_year"]
    T_years = float(diff["T"])
    skew, kurt = diff["skew_population"], diff["raw_kurtosis_population"]

    trial_var = (r6 or {}).get("trial_sharpe_variance")
    fam_var = None
    if r57 is not None:
        fam_var = ((((r57.get("deflation") or {}).get("trial_sharpe_variance_candidates") or {})
                    .get("compression_family_14_cell_variance")))
    if trial_var is None and r57 is not None:
        trial_var = ((r57.get("declared_sharpe_basis") or {}).get("trial_sharpe_variance_used"))

    rows_gate = deflation_rows(sharpe, T_years, skew, kurt, trial_var, TRIAL_COUNTS)
    rows_fam = deflation_rows(sharpe, T_years, skew, kurt, fam_var, TRIAL_COUNTS)

    sd_diff = diff["sd_ddof1_bps"]
    req_180 = _required(FAMILY_TRIAL_COUNT, trial_var, T_years, skew, kurt)
    short_180 = None if (req_180 is None or sharpe is None) else req_180 - sharpe
    req_180_bps = None if req_180 is None else req_180 * sd_diff
    short_180_bps = None if short_180 is None else short_180 * sd_diff

    phi_180 = _phi(sharpe, FAMILY_TRIAL_COUNT, trial_var, T_years, skew, kurt)
    be = breakeven(sharpe, T_years, skew, kurt, trial_var)

    # ---- the level, both ways, for the comparison ------------------------------
    # (a) as R57 deflated it -- reproduced here, on R57's recorded constants.
    lvl_r57_phi = _phi(R57_LEVEL["sharpe"], FAMILY_TRIAL_COUNT, trial_var, float(R57_LEVEL["T"]),
                       R57_LEVEL["skew"], R57_LEVEL["kurt"])
    lvl_r57_req = _required(FAMILY_TRIAL_COUNT, trial_var, float(R57_LEVEL["T"]),
                            R57_LEVEL["skew"], R57_LEVEL["kurt"])
    lvl_r57_short = (None if (lvl_r57_req is None) else lvl_r57_req - R57_LEVEL["sharpe"])
    lvl_r57_short_bps = (None if lvl_r57_short is None else lvl_r57_short * R57_LEVEL["sd_ddof1"])

    # (b) the level on the SAME T1 defer treatment -- compressed arm's per-year means, 28 years.
    by_comp: Dict[int, List[float]] = {}
    for t in comp_trades:
        by_comp.setdefault(int(t["year"]), []).append(float(t["net_bps"]))
    lvl_years = sorted(by_comp)
    lvl_series = [statistics.mean(by_comp[y]) for y in lvl_years]
    lvl_sharpe = _sharpe(lvl_series)
    lvl_skew, lvl_kurt = _moments(lvl_series)
    lvl_sd = statistics.stdev(lvl_series) if len(lvl_series) > 1 else None
    lvl_phi = _phi(lvl_sharpe, FAMILY_TRIAL_COUNT, trial_var, float(len(lvl_series)), lvl_skew,
                   lvl_kurt)
    lvl_req = _required(FAMILY_TRIAL_COUNT, trial_var, float(len(lvl_series)), lvl_skew, lvl_kurt)
    lvl_short = None if (lvl_req is None or lvl_sharpe is None) else lvl_req - lvl_sharpe
    lvl_short_bps = None if (lvl_short is None or lvl_sd is None) else lvl_short * lvl_sd
    lvl_be = breakeven(lvl_sharpe, float(len(lvl_series)), lvl_skew, lvl_kurt, trial_var)

    # ---- the units trap, computed once, labelled, used for nothing -------------
    n_trades_total = len(comp_trades) + len(ctrl_trades)
    artefact = (abs(diff["mean_bps"]) / diff["se_bps"] * math.sqrt(n_trades_total / T_years)
                if diff["se_bps"] else None)

    comp = _arm_stats(comp_trades, "net_bps")
    ctrl = _arm_stats(ctrl_trades, "net_bps")

    payload: Dict[str, Any] = {
        "unit": "R61",
        "wave": "WAVE_PARAMS",
        "question": "does the compression DIFFERENCE -- compressed minus control under R58's "
                    "symmetric DEFER treatment -- survive deflation at the programme's honest "
                    "180-trial count, and how does its failure compare with the level's?",
        "why_this_test": "R57 deflated the LEVEL (9.216 bps) at 180 trials and it failed "
                         "(Phi 0.7489). R58 then showed the level was partly a skip artefact and "
                         "that what survives is the DIFFERENCE (+3.538 bps, t 3.94). The level was "
                         "the wrong quantity, and the difference had never been deflated. This "
                         "unit deflates it on the treatment R58's verdict rests on.",
        "cost_bps_round_trip": (r58 or {}).get("cost_bps_round_trip"),
        "treatment": "R58 T1_defer -- an ambiguous first bar defers the entry instead of dropping "
                     "the day, applied to both arms identically",
        "gates": {"gate_1_R57_R51_phi": g1, "gate_2_R58_T1_defer": g2,
                  "both_passed": True, "rule": "the unit writes nothing if either gate fails"},
        "declared_sharpe_basis": {
            "units": "per_period",
            "period": "one year",
            "observation": "compressed arm mean net bps per trade in year y MINUS control arm "
                           "mean net bps per trade in the same year y",
            "T": diff["T"],
            "T_definition": "calendar years in which BOTH arms have at least one trade",
            "sharpe": sharpe,
            "sharpe_formula": "mean(per-year differences) / stdev(per-year differences, ddof=1)",
            "trial_sharpe_variance_used": trial_var,
            "trial_variance_source": "R6_candidate_gate.json :: trial_sharpe_variance -- the "
                                     "population variance of the per-YEAR Sharpes of the 4,785 "
                                     "swept cells; inherited from R29/R51/R57, NOT re-chosen, so "
                                     "this bar is the one the level was judged against",
            "skew_population": skew,
            "raw_kurtosis_population": kurt,
            "moment_convention": "this difference series' own 27 yearly observations, population "
                                 "moments, raw kurtosis (normal = 3), matching R6's convention",
            "acceptance_bar_phi_z": ACCEPTANCE_BAR,
            "why_this_basis": "every element -- the statistic, the observation count and the "
                              "trial variance -- is per YEAR, so no annualisation step exists and "
                              "none is implied. R57 used the identical basis for the level, which "
                              "is what makes the two failures comparable.",
            "no_mixing_rule": "the per-trade difference t is reported but never deflated: it is a "
                              "different basis and is not combined with this one anywhere",
        },
        "year_series": ys["rows"],
        "year_series_notes": {
            "T": diff["T"],
            "compressed_only_years_no_pair": ys["compressed_only_years"],
            "control_only_years_no_pair": ys["control_only_years"],
            "why_paired": "R58 differenced two UNEQUAL year sets (28 compressed years against 27 "
                          "control years). Pairing WITHIN year removes the between-year level "
                          "difference and makes T the count of years in which the comparison "
                          "exists at all, which is what a per-year Sharpe needs.",
            "r58_recorded_year_clustered": ((t1.get("year_clustered_difference")) or {}),
        },
        "difference_statistic": diff,
        "phi_by_trial_count": rows_gate,
        "phi_by_trial_count_sensitivity": {
            "trial_sharpe_variance": fam_var,
            "source": "R57 :: deflation.trial_sharpe_variance_candidates."
                      "compression_family_14_cell_variance -- the dispersion this rule's own "
                      "family actually shows, 1.89x larger than R6's V, i.e. the STRICTER reading",
            "rows": rows_fam,
            "why_reported": "V for a per-year LEVEL Sharpe dispersion is measured; V for a per-year "
                            "DIFFERENCE Sharpe dispersion is not. Both recorded V's are shown so "
                            "the verdict cannot hinge on an unmeasured choice.",
        },
        "not_measured": {
            "phi_between_1_and_2_trials": {
                "status": "NOT MEASURED", "value": None,
                "missing_input": "expected_max_sharpe is undefined at 1 < N < 2: the benchmark "
                                 "contains Phi^-1(1 - 1/N), which has no value there. Phi at "
                                 "N = 1 is 1.0 for ANY Sharpe by construction.",
                "what_would_settle_it": "nothing -- the statistic has no value on that interval, "
                                        "so no count between 1 and 2 can be used as a bar"},
            "trial_variance_of_the_difference": {
                "status": "NOT MEASURED", "value": None,
                "missing_input": "per-year difference Sharpes of the 179 prior trials -- the "
                                 "programme records per-year Sharpes of LEVELS (R6's V), never "
                                 "of compressed-minus-control differences",
                "what_would_settle_it": "rebuild every prior trial's per-year difference series "
                                        "and take its population variance",
                "direction_if_it_differed": "a difference of two noisy series has more dispersion "
                                            "than either level, so the measured V is if anything "
                                            "too kind to the difference claim; the family-V "
                                            "sensitivity bounds the size of that effect"},
        },
        "required_at_family_count": {
            "n_trials": FAMILY_TRIAL_COUNT,
            "required_difference_sharpe_for_phi_0_97": req_180,
            "required_difference_bps_per_year": req_180_bps,
            "observed_difference_sharpe": sharpe,
            "observed_difference_bps_per_year": diff["mean_bps"],
            "shortfall_sharpe": short_180,
            "shortfall_bps_per_year": short_180_bps,
            "sharpes_needed_as_a_multiple_of_observed": (None if (req_180 is None or not sharpe)
                                                         else req_180 / sharpe),
            "phi_at_family_count": phi_180,
        },
        "breakeven_trials": {
            "largest_n_trials_clearing_0_97": be,
            "clears_at_1": _phi(sharpe, 1.0, trial_var, T_years, skew, kurt),
            "clears_at_2": _phi(sharpe, 2.0, trial_var, T_years, skew, kurt),
            "clears_at_3": _phi(sharpe, 3.0, trial_var, T_years, skew, kurt),
            "definition": "largest n_trials at which Phi still clears 0.97; the search starts at "
                          "N = 2 because Phi is undefined below it. None means it does not clear "
                          "at ANY definable count.",
        },
        "level_comparison": {
            "level_as_R57_deflated_it": {
                "what": "the 9.216 net bps headline LEVEL on R54's baseline (skip) treatment",
                "sharpe_per_year": R57_LEVEL["sharpe"], "T": R57_LEVEL["T"],
                "sd_ddof1_bps": R57_LEVEL["sd_ddof1"],
                "phi_at_180": lvl_r57_phi,
                "phi_reproduced_matches_R57": (None if lvl_r57_phi is None else
                                               abs(lvl_r57_phi - R57_LEVEL["phi_at_180"])
                                               <= GATE_TOL),
                "required_sharpe_at_180": lvl_r57_req,
                "shortfall_sharpe": lvl_r57_short,
                "shortfall_bps_per_year": lvl_r57_short_bps,
                "verdict": "FAILED at 180 trials (R57's recorded conclusion, reproduced here)",
            },
            "level_under_the_same_T1_defer_treatment": {
                "what": "the compressed arm's per-year mean net bps on T1 DEFER -- the level the "
                        "difference claim is computed from",
                "years": len(lvl_series), "mean_bps": statistics.mean(lvl_series),
                "sd_ddof1_bps": lvl_sd, "sharpe_per_year": lvl_sharpe,
                "skew_population": lvl_skew, "raw_kurtosis_population": lvl_kurt,
                "phi_at_180": lvl_phi, "required_sharpe_at_180": lvl_req,
                "shortfall_sharpe": lvl_short, "shortfall_bps_per_year": lvl_short_bps,
                "breakeven_trials": lvl_be,
                "verdict": "FAILS even harder: it does not clear 0.97 at ANY count above 1",
            },
            "difference": {
                "sharpe_per_year": sharpe, "T": T_years, "sd_ddof1_bps": sd_diff,
                "phi_at_180": phi_180, "required_sharpe_at_180": req_180,
                "shortfall_sharpe": short_180, "shortfall_bps_per_year": short_180_bps,
                "breakeven_trials": be,
            },
        },
        "units_trap_declared_not_used": {
            "value": artefact,
            "is_a_sharpe": False,
            "form": "|mean diff bps| / Welch se * sqrt(total trades / T)",
            "why_not_used": "this is the per-trade difference t scaled by sqrt(n) and it is NOT an "
                            "annualised Sharpe; it assumes the 24,384 trades are independent "
                            "draws, which R54's own caveat contradicts. It is computed once so the "
                            "size of the artefact is visible (%s) and is used for no reading, no "
                            "bar and no verdict." % ("unavailable" if artefact is None
                                                     else "%.1f" % artefact),
        },
        "trials_in_this_test": 0,
        "trials_in_this_test_note": "nothing was simulated, selected or fitted: every number is "
                                    "arithmetic on R58's recorded trade lists, R57's recorded "
                                    "basis constants and R6's recorded V. No candidate was "
                                    "chosen and no trial was burned.",
        "effect_on_family_trial_count": 0,
        "effect_on_family_trial_count_note": "zero: this is a deflation of an already-booked "
                                             "claim, not a new hypothesis. The count stays at 180.",
        "arm_statistics_T1_defer": {"compressed": comp, "control": ctrl},
        "elapsed_seconds": round(time.time() - t0, 1),
    }

    # ---- verdict ---------------------------------------------------------------
    fails = phi_180 is not None and phi_180 < ACCEPTANCE_BAR
    ratio_r57 = (None if (short_180 is None or not lvl_r57_short) else short_180 / lvl_r57_short)
    ratio_t1 = (None if (short_180 is None or not lvl_short) else short_180 / lvl_short)
    ratio_bps_r57 = (None if (short_180_bps is None or not lvl_r57_short_bps)
                     else short_180_bps / lvl_r57_short_bps)
    ratio_bps_t1 = (None if (short_180_bps is None or not lvl_short_bps)
                    else short_180_bps / lvl_short_bps)

    payload["verdict_numbers"] = {
        "difference_sharpe_per_year": sharpe,
        "difference_T_years": T_years,
        "difference_mean_bps": diff["mean_bps"],
        "difference_sd_bps": sd_diff,
        "difference_t_years": diff["t_years"],
        "difference_t_per_trade_R58": R58_T1["difference_t"],
        "phi_at_1": rows_gate[0]["phi_z"], "phi_at_2": rows_gate[1]["phi_z"],
        "phi_at_3": rows_gate[2]["phi_z"], "phi_at_40": rows_gate[3]["phi_z"],
        "phi_at_159": rows_gate[4]["phi_z"], "phi_at_180": rows_gate[5]["phi_z"],
        "required_sharpe_at_180": req_180,
        "required_bps_at_180": req_180_bps,
        "shortfall_sharpe_at_180": short_180,
        "shortfall_bps_at_180": short_180_bps,
        "breakeven_trials": be,
        "level_R57_sharpe": R57_LEVEL["sharpe"],
        "level_R57_shortfall_sharpe": lvl_r57_short,
        "level_R57_shortfall_bps": lvl_r57_short_bps,
        "level_T1_sharpe": lvl_sharpe,
        "level_T1_phi_at_180": lvl_phi,
        "level_T1_shortfall_sharpe": lvl_short,
        "level_T1_shortfall_bps": lvl_short_bps,
        "level_T1_breakeven_trials": lvl_be,
        "difference_shortfall_over_R57_level_shortfall_sharpe": ratio_r57,
        "difference_shortfall_over_T1_level_shortfall_sharpe": ratio_t1,
        "difference_shortfall_over_R57_level_shortfall_bps": ratio_bps_r57,
        "difference_shortfall_over_T1_level_shortfall_bps": ratio_bps_t1,
    }

    if fails:
        payload["verdict_kind"] = "FAILS -- THE DIFFERENCE DOES NOT SURVIVE DEFLATION AT 180"
        payload["verdict"] = (
            "NO. The difference claim does not clear the bar at the honest 180-trial count, and it "
            "does not come close. On the declared basis (per-year, T = %d paired calendar years, "
            "observation = compressed mean net bps per trade minus control mean net bps per trade "
            "in the same year) the difference's Sharpe is %.4f: a mean of %.3f bps a year on a "
            "year-to-year sd of %.3f bps. Phi(z) at 180 trials is %.6f against the 0.97 bar, i.e. "
            "the claim is %.4f short. Clearing 0.97 at 180 trials needs a difference Sharpe of "
            "%.4f -- %.3f bps a year against the %.3f bps observed, a shortfall of %.4f Sharpe "
            "and %.3f bps. It clears only at the vacuous N = 1 (Phi 1.0 for any Sharpe at all, "
            "including a negative one) and at N = 2 (%.4f); it stops clearing at N = %.2f. The "
            "difference's per-trade t of %.2f over 24,384 trades is real and is not the question: "
            "clustered to one observation per year the same trades give t = %.2f, and the "
            "deflation reads the clustered series, not the trade count. "
            "THE COMPARISON, WHICH IS THE POINT: on the level R57 deflated (Sharpe %.4f), the "
            "failure was %.4f Sharpe / %.3f bps -- so the difference fails %.2fx harder in Sharpe "
            "and %.2fx harder in bps than the level did. That is the opposite of what a 'smaller "
            "but cleaner' claim would do: subtracting the skip artefact shrank the mean from 9.216 "
            "to 3.538 bps but left the year-to-year dispersion intact (%.3f bps), so the per-year "
            "Sharpe fell from %.4f to %.4f rather than rising. Against the level recomputed on the "
            "SAME defer treatment (compressed arm alone, Sharpe %.4f, Phi at 180 = %.6f) the "
            "difference fails slightly LESS in Sharpe (%.4f vs %.4f, ratio %.2f) and slightly MORE "
            "in bps (%.3f vs %.3f, ratio %.2f), because the difference series is the more volatile "
            "of the two (sd %.3f vs %.3f bps). Both are failures by an order of magnitude on Phi, "
            "and the level fails at every definable count while the difference survives to %.2f. "
            "So: the level was the wrong quantity, and the difference is the right one -- it is "
            "still not certifiable. The rule's remaining hope was never that the difference would "
            "deflate better; it is that the per-year basis is the STRICT reading, and the basis "
            "that would pass (a per-trade statistic scaled by sqrt(n)) is the units defect this "
            "programme has already ruled out. NOT CERTIFIED at 180 trials."
            % (diff["T"], sharpe, diff["mean_bps"], sd_diff, phi_180,
               ACCEPTANCE_BAR - (phi_180 if phi_180 is not None else 0.0), req_180,
               req_180_bps, diff["mean_bps"], short_180, short_180_bps,
               rows_gate[1]["phi_z"] or 0.0, be or 0.0,
               R58_T1["difference_t"], diff["t_years"], R57_LEVEL["sharpe"],
               lvl_r57_short, lvl_r57_short_bps, ratio_r57 or 0.0, ratio_bps_r57 or 0.0,
               sd_diff, R57_LEVEL["sharpe"], sharpe, lvl_sharpe, lvl_phi,
               short_180, lvl_short, ratio_t1 or 0.0, short_180_bps, lvl_short_bps,
               ratio_bps_t1 or 0.0, sd_diff, lvl_sd, be or 0.0))
    else:
        payload["verdict_kind"] = "SURVIVES AT 180 -- the difference clears the bar"
        payload["verdict"] = ("The difference clears 0.97 at 180 trials with Phi %.6f, a margin of "
                              "%.6f on Phi and %.4f on Sharpe."
                              % (phi_180, phi_180 - ACCEPTANCE_BAR,
                                 sharpe - (req_180 if req_180 is not None else sharpe)))

    print("T = %d, difference mean %.6f bps, sd %.6f, sharpe %.10f"
          % (diff["T"], diff["mean_bps"], sd_diff, sharpe))
    print("Phi at 180 = %.10f  required %.10f  shortfall %.10f Sharpe / %.6f bps"
          % (phi_180, req_180, short_180, short_180_bps))
    print("verdict:", payload["verdict_kind"])

    if args.write:
        with open(OUT, "w") as fh:
            json.dump(payload, fh, indent=1, sort_keys=True)
            fh.write("\n")
        print("wrote", OUT)
    else:
        print("(dry run -- pass --write to write %s)" % OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
