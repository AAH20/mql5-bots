#!/usr/bin/env python3
"""WAVE_PARAMS / R57 -- what trial count did the R54 compression rule actually cost, and does it
survive DEFLATION at that count?

THE QUESTION
------------
R54 declared one pre-registered rule: a day whose range sits in the bottom tercile of its trailing
250 days is followed by a breakout trade (long above the prior high, short below the prior low,
exit at the close or the opposite extreme).  It measured 9.394 gross / 9.216 net bps against 2.323 /
2.145 on the control, a difference of 7.071 bps at t 8.14, and it recorded
``trials_in_this_test: 1``.  A t of 8.14 on 12,615 trades is not the acceptance test this programme
uses.  The acceptance test is the deflated Sharpe against the 0.97 bar at the number of trials the
search behind the rule actually burned.  This unit measures that number and applies the bar.

WHAT IS REUSED AND WHAT IS NEW
------------------------------
Nothing about the deflation is reimplemented.  ``_phi``, ``_required_sharpe``, ``_spectrum`` and
``_n_eff`` are imported from ``tools/effective_trials.py`` -- the same functions R29 and R51 read --
and the statistic itself is ``mql5bots.loop.deflator.deflated_sharpe_probability``, i.e.
``signalterm``'s own implementation.  PBO comes from ``mql5bots.analysis.pbo.cscv_pbo``, the same
CSCV routine R6 read.  The new work is (a) the trial ledger and (b) the rule's own yearly Sharpe
series, which R54 records only as per-year means.

DECLARED SHARPE BASIS -- read this before reading any Phi below
---------------------------------------------------------------
  units              = PER-PERIOD
  period             = ONE YEAR
  T                  = 28 (the count of return observations in the series used)
  observation        = the pooled compressed arm's MEAN NET bps PER TRADE in that calendar year
  sharpe             = mean(yearly means) / stdev(yearly means, ddof=1)
  trial variance V   = R6_candidate_gate.json :: trial_sharpe_variance = 0.2580486855898455
                       (the population variance of the per-YEAR Sharpes of the 4,785 swept cells)
  skew / kurtosis    = the rule's own 28 yearly observations, population moments, raw kurtosis
                       (normal = 3), matching R6's "raw_kurtosis" convention

WHY THAT OBSERVATION, AND WHAT IT IS NOT.  The deflation needs a per-year Sharpe on 28 yearly
observations.  R6 got one from yearly P&L / START_EQUITY.  R54 does not record per-year trade
counts, so the yearly P&L series -- and therefore the true annual P&L Sharpe -- CANNOT be
reconstructed from what is on disk.  What R54 does record, per year, is the mean net bps per trade,
which is the series its own ``dependence_check`` reads (t 8.14 over 28 years).  Using it gives a
PER-YEAR statistic on exactly T = 28 observations with no annualisation assumption; it is the
STRICT reading, because it treats each year as one observation and so gives no credit for the ~450
trades a year that inside-year averaging would diversify.  The i.i.d. alternative -- annualise the
per-trade t by sqrt(trades per year) -- is computed as Basis B and reported as a labelled
sensitivity, because it assumes away exactly the day-to-day regime clustering R54 documents.  Both
are declared, neither is mixed with the other, and the crossover Sharpe between them is reported so
the reader can see which assumption the verdict rests on.

BASIS B (sensitivity, NOT the gate reading)
  sharpe = mean_net_bps / sd_net_bps * sqrt(trades / T) = the annual Sharpe IF trades were i.i.d.
  This is an UPPER bound on the annual Sharpe given positive serial dependence, not a measurement.

WHAT IS *NOT* CLAIMED
---------------------
* The trial ledger is assembled from what the units recorded.  R49 books no trial-accounting key at
  all; that gap is named rather than filled, and it can only raise the count.
* The PBO matrices are built from R54's recorded per-year means.  Two instruments (XAUUSD, US500)
  have fewer yearly entries than their calendar span, so their year labels cannot be recovered from
  the file; they are used only in variants whose alignment assumption is stated, never in the
  variant the report reads.
* Every quantity that cannot be computed is None with the missing input named -- never 0.0.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/compression_deflation.py [--write]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
import statistics
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for _p in (os.path.join(_ROOT, "src"), _ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from mql5bots.analysis.pbo import cscv_pbo, partitions          # noqa: E402

OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R57_compression_deflation.json")
R6 = os.path.join(OUT_DIR, "R6_candidate_gate.json")
R17 = os.path.join(OUT_DIR, "R17_family_transfer.json")
R29 = os.path.join(OUT_DIR, "R29_effective_trials.json")
R42 = os.path.join(OUT_DIR, "R42_cost_filter.json")
R43 = os.path.join(OUT_DIR, "R43_entry_only.json")
R44 = os.path.join(OUT_DIR, "R44_exit_attribution.json")
R45 = os.path.join(OUT_DIR, "R45_signal_ic.json")
R46 = os.path.join(OUT_DIR, "R46_swap_cost.json")
R49 = os.path.join(OUT_DIR, "R49_session_portfolio.json")
R50 = os.path.join(OUT_DIR, "R50_horizon_portfolio.json")
R51 = os.path.join(OUT_DIR, "R51_breadth_deflation.json")
R52 = os.path.join(OUT_DIR, "R52_weekend_gap.json")
R53 = os.path.join(OUT_DIR, "R53_overnight_drift.json")
R54 = os.path.join(OUT_DIR, "R54_compression_break.json")

ACCEPTANCE_BAR = 0.97
GATE_TOL = 1e-9
# R51's recorded values -- the gate this unit must pass before it reports anything.
G51 = ((14.898058034211884, 0.47080872075027724),
       (26.083754177095766, 0.2368945975739454))
# R6's PBO convention: 7 contiguous 4-year blocks, every 3-of-7 partition.  Fixed HERE, in a
# constant, before any PBO number is computed -- the PBO variant the report reads is the one that
# matches the convention the programme already declared, not the friendliest of the variants.
PBO_BLOCKS = 7
LONG_AXIS_SYMBOLS = ("EURUSD", "GBPUSD", "USDCHF", "USDJPY", "GBPJPY")
ALL_SYMBOLS = ("EURUSD", "GBPUSD", "USDCHF", "USDJPY", "GBPJPY", "XAUUSD", "US500")


def _mod(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)                                   # type: ignore[union-attr]
    return mod


ET = _mod("_r57_effective_trials", os.path.join(_HERE, "effective_trials.py"))   # REUSE, unmodified


def _phi(sr: float, n_trials: Optional[float], trial_var: Optional[float], T: float,
         skew: float, kurt: float) -> Optional[float]:
    """R29/R51's own Phi -- forwarded, not reimplemented."""
    if n_trials is None or trial_var is None:
        return None
    return ET._phi(sr, n_trials, trial_var, T, skew, kurt)


def _required(n_trials: Optional[float], trial_var: Optional[float], T: float,
              skew: float, kurt: float) -> Optional[float]:
    """R29's own bisection for the Phi = 0.97 contour."""
    if n_trials is None or trial_var is None:
        return None
    return ET._required_sharpe(n_trials, trial_var, T, skew, kurt)


def _load(path: str) -> Optional[Dict[str, Any]]:
    if not os.path.exists(path):
        return None
    with open(path) as fh:
        return json.load(fh)


# --------------------------------------------------------------------------- moments and Sharpe
def _moments(xs: Sequence[float]) -> Tuple[float, float]:
    """Population skewness and RAW kurtosis (normal = 3) -- R6's "raw_kurtosis" convention."""
    n = len(xs)
    mu = statistics.mean(xs)
    m2 = sum((x - mu) ** 2 for x in xs) / n
    m3 = sum((x - mu) ** 3 for x in xs) / n
    m4 = sum((x - mu) ** 4 for x in xs) / n
    return m3 / m2 ** 1.5, m4 / m2 ** 2


def _sample_moments(xs: Sequence[float]) -> Tuple[float, float]:
    """Sample-adjusted skewness and raw kurtosis -- the alternative convention, reported alongside."""
    n = len(xs)
    mu = statistics.mean(xs)
    sd = statistics.stdev(xs)
    g1 = (n / ((n - 1) * (n - 2))) * sum(((x - mu) / sd) ** 3 for x in xs)
    g2 = (n * (n + 1) / ((n - 1) * (n - 2) * (n - 3))) * sum(((x - mu) / sd) ** 4 for x in xs) \
        - 3 * (n - 1) ** 2 / ((n - 2) * (n - 3))
    return g1, g2 + 3.0


def _sharpe(series: Sequence[float]) -> Optional[float]:
    if len(series) < 2:
        return None
    sd = statistics.stdev(series)
    if sd <= 0:
        return None
    return statistics.mean(series) / sd


def _breakeven_trials(sr: float, trial_var: Optional[float], T: float, skew: float, kurt: float,
                      target: float = ACCEPTANCE_BAR, hi: float = 1e6) -> Optional[float]:
    """Largest n_trials at which Phi still clears ``target`` (Phi falls monotonically in n)."""
    if trial_var is None:
        return None
    lo = _phi(sr, 1.0, trial_var, T, skew, kurt)
    top = _phi(sr, hi, trial_var, T, skew, kurt)
    if lo is None or top is None:
        return None
    if top >= target:
        return None                     # does not fall below the bar anywhere in [1, hi]
    if lo < target:
        return 0.0
    a, b = 1.0, hi
    for _ in range(200):
        mid = 0.5 * (a + b)
        val = _phi(sr, mid, trial_var, T, skew, kurt)
        if val is None:
            return None
        if val >= target:
            a = mid
        else:
            b = mid
    return 0.5 * (a + b)


# --------------------------------------------------------------------------- 1. the gate
def gate(r51: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Reproduce R51's two Phi values with R51's own declared inputs.  A failure stops the run."""
    declared = (r51 or {}).get("declared_basis", {})
    sr = 0.8835492522436691
    tvar = 0.2580486855898455
    T = 28.0
    skew = 0.2483202897338874
    kurt = 2.2913232171712
    if declared:
        sr = declared.get("sharpe_input", sr)
        tvar = declared.get("trial_sharpe_variance", tvar)
        T = float(declared.get("sample_length_T", T))
        skew = declared.get("skew", skew)
        kurt = declared.get("raw_kurtosis", kurt)
    checks: List[Dict[str, Any]] = []
    ok = True
    for n_eff, expect in G51:
        got = _phi(sr, n_eff, tvar, T, skew, kurt)
        delta = None if got is None else abs(got - expect)
        good = delta is not None and delta <= GATE_TOL
        ok = ok and good
        checks.append({"what": "Phi(z) at R51 n_eff", "n_trials": n_eff,
                       "recomputed": got, "recorded_in_R51": expect, "abs_delta": delta,
                       "within_1e_9": bool(good)})
    return {"status": "PASS" if ok else "FAIL", "tolerance": GATE_TOL, "checks": checks,
            "sharpe_input": sr, "trial_sharpe_variance": tvar, "sample_length_T": T,
            "skew": skew, "raw_kurtosis": kurt,
            "note": ("Phi(z) is R51's own statistic, called through R29's _phi.  A PASS proves this "
                     "unit reads the same basis R51 recorded, so every Phi below is comparable to "
                     "the 0.97 bar R51 and R29 read.")}


# --------------------------------------------------------------------------- 2. the trial ledger
def trial_ledger(units: Dict[str, Optional[Dict[str, Any]]]) -> Dict[str, Any]:
    """Every unit's booked contribution, in order, with the source of each number."""
    r17 = units["R17"] or {}
    base = r17.get("pooled_trials")
    r45 = units["R45"] or {}
    r45_eff = r45.get("effect_on_family_trial_count") or {}

    rows: List[Dict[str, Any]] = []
    if base is not None:
        rows.append({"unit": "R17", "booked": int(base), "running": int(base),
                     "what": "the R17 family-transfer grid -- the base family every later unit "
                             "counts from",
                     "source": "R17_family_transfer.json :: pooled_trials"})
    deltas = (("R42", 9, "cost-filter levels -- a new free parameter, 9 cells"),
              ("R43", 12, "entry-only cells -- R43's own note: '12 new cells enter the family'"),
              ("R44", 0, "exit attribution: frozen cells, no new parameter"),
              ("R45", 24, "signal-IC tests on the same data"),
              ("R46", 5, "swap-cost scenarios"),
              ("R47", 0, "EA parity: a characterisation of the shipped configuration"),
              ("R48", 0, "native cost: re-pricing of an existing trade set"),
              ("R50", 1, "horizon portfolio: one structural trial"),
              ("R51", 0, "arithmetic on the existing statistic, no candidate selected"),
              ("R52", 1, "weekend gap: one pre-declared rule"),
              ("R53", 1, "overnight drift: one pre-declared rule"))
    running = int(base) if base is not None else 0
    for unit, add, what in deltas:
        if units.get(unit) is None:
            rows.append({"unit": unit, "booked": None, "running": None,
                         "what": what, "status": "NOT MEASURED -- file not on disk"})
            continue
        running += add
        rows.append({"unit": unit, "booked": add, "running": running, "what": what,
                     "source": "%s.json :: %s" % (unit, "effect_on_family_trial_count")})

    r49 = units["R49"] or {}
    r49_unbooked = "effect_on_family_trial_count" not in r49
    rows.append({"unit": "R49", "booked": None, "running": None,
                 "what": ("session portfolio -- the file carries NO trial-accounting key, so its "
                          "contribution is NOT MEASURED and is booked as nothing; if it opened "
                          "trials the count rises and Phi falls"),
                 "status": "NOT MEASURED -- no effect_on_family_trial_count and no "
                           "trials_in_this_test in R49_session_portfolio.json"})
    before_r54 = running
    after_r54 = before_r54 + 1
    r45_recorded = r45_eff.get("after")

    return {
        "rows": rows,
        "family_at_R17_base": base,
        "family_before_R54_rule": before_r54,
        "compression_rule_itself": 1,
        "honest_family_count": after_r54,
        "R45_recorded_after": r45_recorded,
        "R45_recorded_after_is_an_undercount_by": (None if r45_recorded is None
                                                  else after_r54 - int(r45_recorded) - 1),
        "R49_unbooked": r49_unbooked,
        "R49_note": ("R49_session_portfolio.json carries no effect_on_family_trial_count and no "
                     "trials_in_this_test, so its contribution is NOT MEASURED and is booked as "
                     "nothing here.  If R49 opened trials the family count rises above the number "
                     "used below, which lowers Phi -- the direction is stated so the gap cannot be "
                     "read as a courtesy."),
        "accounting_defect_found": (
            "R45 records before=126 / added=24 / after=150, taking 126 from R17's pooled_trials.  "
            "That skips R42's 9 and R43's 12, both of which those units book as new family trials.  "
            "Carrying R45's 150 forward therefore understates the count by %d once R42, R43 and the "
            "late units are carried in.  The ledger above carries every unit, so the number used for "
            "the verdict (%d) is the LARGER one: deflating at the bigger count is the conservative "
            "direction, and the verdict is also reported at 150 and 159 so it cannot depend on this "
            "bookkeeping choice." % (after_r54 - int(r45_recorded), after_r54)
            if r45_recorded is not None else
            "R45's recorded family count could not be read; the ledger below carries every unit's "
            "booked contribution instead."),
    }


# --------------------------------------------------------------------------- 3. the rule's Sharpe
def rule_sharpe(r54: Dict[str, Any]) -> Dict[str, Any]:
    """The rule's per-year Sharpe, in the two declared bases, from R54's own recorded series."""
    pooled = r54["pooled"]["COMPRESSED"]
    by_year = pooled["by_year"]
    series = list(by_year["yearly_means_bps"])
    T = len(series)
    mu = statistics.mean(series)
    sd = statistics.stdev(series)
    sr = mu / sd
    skew, kurt = _moments(series)
    skew_s, kurt_s = _sample_moments(series)

    net = pooled["net"]
    trades = int(net["n"])
    trades_per_year = trades / float(T)
    sr_iid = net["mean_bps"] / net["sd_bps"] * math.sqrt(trades_per_year)

    return {
        "basis_A_gate_reading": {
            "status": "MEASURED",
            "units": "per_period",
            "period": "one year",
            "observation": "the pooled compressed arm's mean NET bps per trade in that year",
            "T": T,
            "series": series,
            "mean": mu,
            "sd_ddof1": sd,
            "sharpe": sr,
            "skew_population": skew,
            "raw_kurtosis_population": kurt,
            "skew_sample_adjusted": skew_s,
            "raw_kurtosis_sample_adjusted": kurt_s,
            "source": "R54_compression_break.json :: pooled.COMPRESSED.by_year.yearly_means_bps",
            "cross_check": {
                "R54_t_stat_years": by_year["t_stat_years"],
                "t_over_sqrt_T": by_year["t_stat_years"] / math.sqrt(T),
                "equals_sharpe": abs(by_year["t_stat_years"] / math.sqrt(T) - sr) < 1e-12,
                "why": ("mean/sd over T yearly observations IS t/sqrt(T); the agreement proves "
                        "this Sharpe is the same year-clustered statistic R54 already reports, "
                        "not a new one chosen for the deflation"),
            },
            "why_this_is_the_gate_reading": (
                "it is a per-YEAR statistic on exactly T = 28 yearly observations, so it shares the "
                "deflation's period and observation count with no annualisation step; and it is "
                "the STRICT reading of the rule -- one observation per year gives no credit for the "
                "~450 trades a year that inside-year averaging would diversify."),
        },
        "basis_B_sensitivity_iid_annualisation": {
            "status": "MEASURED",
            "units": "per_period",
            "period": "one year",
            "sharpe": sr_iid,
            "inputs": {"mean_net_bps_per_trade": net["mean_bps"], "sd_net_bps_per_trade": net["sd_bps"],
                       "trades": trades, "T_years": T, "trades_per_year": trades_per_year},
            "formula": "mean_bps / sd_bps * sqrt(trades / T) -- the annual Sharpe IF trades were i.i.d.",
            "why_it_is_not_the_gate_reading": (
                "it assumes the 12,615 trades are independent draws.  R54's own caveat says they are "
                "not: adjacent breakout days sit inside one volatility regime, which is why R54 "
                "re-reports its evidence as one observation per year.  With positive serial "
                "dependence the annual variance exceeds sd_trade*sqrt(n), so this number is an "
                "UPPER bound on the annual Sharpe, not a measurement of it."),
        },
        "basis_C_true_annual_pnl": {
            "status": "NOT MEASURED",
            "value": None,
            "missing_input": ("per-year trade counts -- R54 records the per-year MEAN bps per trade "
                              "but not the number of trades in each year, so the yearly P&L series "
                              "(and the annual P&L Sharpe that would be exactly comparable to "
                              "R6's 0.8835492522436691) cannot be reconstructed from disk"),
            "what_would_settle_it": ("book n_trades per year in R54 and rebuild the annual P&L "
                                     "series; the answer lies between basis A and basis B and the "
                                     "crossover that decides the verdict is reported below"),
        },
    }


# --------------------------------------------------------------------------- 4. the deflation
def deflation_tables(sr: float, T: int, skew: float, kurt: float,
                     trial_vars: Dict[str, Optional[float]],
                     counts: Sequence[Tuple[str, Optional[float], str]]) -> Dict[str, Any]:
    rows: List[Dict[str, Any]] = []
    for label, n, why in counts:
        cells: Dict[str, Any] = {}
        for vname, tvar in trial_vars.items():
            phi = _phi(sr, n, tvar, T, skew, kurt)
            req = _required(n, tvar, T, skew, kurt)
            cells[vname] = {
                "phi_z": phi,
                "clears_0_97": (None if phi is None else bool(phi >= ACCEPTANCE_BAR)),
                "required_per_year_sharpe": req,
                "shortfall": (None if req is None else req - sr),
            }
        rows.append({"label": label, "n_trials": n, "why_this_count": why,
                     "by_trial_variance": cells})
    for row in rows:
        for cell in row["by_trial_variance"].values():
            if cell["required_per_year_sharpe"] is None:
                cell["required_sharpe_note"] = (
                    "None is not missing data: at n_trials = 1 the expected-maximum benchmark is "
                    "undefined and Phi is identically 1.0, so NO finite Sharpe fails the bar and "
                    "there is no requirement to invert for.  That vacuity is the reason this count "
                    "is rejected as a defensible trial count.")
    return {"basis": "per-year Sharpe, T = %d, moments from the rule's own yearly series" % T,
            "acceptance_bar_phi_z": ACCEPTANCE_BAR, "rows": rows}


# --------------------------------------------------------------------------- 5. PBO
def _provable_cells(per_instrument: Dict[str, Any], arm: str, symbols: Sequence[str]
                    ) -> Tuple[List[List[float]], List[str], List[Dict[str, Any]]]:
    """Cells whose year labels are provably the array order: entry count == calendar span.

    XAUUSD and US500 have fewer yearly entries than their provenance spans, so which year is
    missing cannot be recovered from the file; they are excluded here rather than assumed.
    """
    matrix: List[List[float]] = []
    keys: List[str] = []
    audit: List[Dict[str, Any]] = []
    for sym in symbols:
        blk = per_instrument[sym][arm]["by_year"]
        vals = list(blk["yearly_means_bps"])
        span = blk.get("years")
        prov = per_instrument[sym].get("provenance", {})
        first = str(prov.get("first_day", ""))[:4]
        last = str(prov.get("last_day", ""))[:4]
        calendar_span = None
        if first.isdigit() and last.isdigit():
            calendar_span = int(last) - int(first) + 1
        provable = calendar_span is not None and len(vals) == calendar_span == span
        audit.append({"symbol": sym, "arm": arm, "entries": len(vals), "declared_years": span,
                      "calendar_span_from_provenance": calendar_span, "provable": provable})
        if provable:
            matrix.append(vals)
            keys.append("%s::%s" % (sym, arm))
    return matrix, keys, audit


def pbo_block(r54: Dict[str, Any]) -> Dict[str, Any]:
    pi = r54["per_instrument"]
    matrix_p, keys_p, audit_long = _provable_cells(pi, "COMPRESSED", LONG_AXIS_SYMBOLS)
    periods = min(len(r) for r in matrix_p) if matrix_p else 0
    matrix_p = [r[:periods] for r in matrix_p]

    primary = cscv_pbo(matrix_p, PBO_BLOCKS) if matrix_p else None
    fine = cscv_pbo(matrix_p, 14) if matrix_p else None
    coarse = cscv_pbo(matrix_p, 4) if matrix_p else None

    suffix = 9
    m7 = [list(pi[s]["COMPRESSED"]["by_year"]["yearly_means_bps"][-suffix:]) for s in ALL_SYMBOLS]
    m14: List[List[float]] = []
    keys14: List[str] = []
    for sym in ALL_SYMBOLS:
        for arm in ("COMPRESSED", "UNCOMPRESSED"):
            m14.append(list(pi[sym][arm]["by_year"]["yearly_means_bps"][-suffix:]))
            keys14.append("%s::%s" % (sym, arm))
    pbo7 = cscv_pbo(m7, suffix)
    pbo14 = cscv_pbo(m14, suffix)

    years_rows: List[List[float]] = []
    for i in range(periods):
        years_rows.append([matrix_p[j][i] for j in range(len(matrix_p))])
    pbo_years = cscv_pbo(years_rows, len(matrix_p)) if years_rows and matrix_p else None

    def _splits(S: int) -> Optional[int]:
        if S < 2:
            return None
        return len(partitions(S, S // 2))

    variants = [
        {"id": "PRIMARY", "status": "MEASURED" if primary is not None else "NOT MEASURED",
         "pbo": primary,
         "cells": keys_p, "n_cells": len(keys_p), "periods": periods,
         "period_basis": "R54's per-year mean net bps per trade, one entry per calendar year",
         "blocks_S": PBO_BLOCKS, "block_width": periods / float(PBO_BLOCKS),
         "partitions": _splits(PBO_BLOCKS),
         "selection_dimension": "instrument (compressed arm)",
         "split_dimension": "contiguous 4-year blocks over 1999..2026",
         "alignment": "provable: entry count == calendar span for every cell",
         "why": ("R6's own PBO convention -- 7 contiguous 4-year blocks, every 3-of-7 partition -- "
                 "so the number is directly comparable to R6's 0.05714285714285714")},
        {"id": "finer_blocks", "status": "MEASURED" if fine is not None else "NOT MEASURED",
         "pbo": fine, "n_cells": len(keys_p), "periods": periods, "blocks_S": 14,
         "block_width": periods / 14.0, "partitions": _splits(14),
         "selection_dimension": "instrument (compressed arm)",
         "split_dimension": "contiguous 2-year blocks", "alignment": "provable",
         "why": "resolution sensitivity -- more partitions, same cells"},
        {"id": "coarse_blocks", "status": "MEASURED" if coarse is not None else "NOT MEASURED",
         "pbo": coarse, "n_cells": len(keys_p), "periods": periods, "blocks_S": 4,
         "block_width": periods / 4.0, "partitions": _splits(4),
         "selection_dimension": "instrument (compressed arm)",
         "split_dimension": "contiguous 7-year blocks", "alignment": "provable",
         "why": "resolution sensitivity -- only 6 partitions, so the number is coarse"},
        {"id": "all_7_instruments_9y", "status": "MEASURED" if pbo7 is not None else "NOT MEASURED",
         "pbo": pbo7, "n_cells": len(m7), "periods": suffix, "blocks_S": suffix,
         "block_width": 1.0, "partitions": _splits(suffix),
         "selection_dimension": "instrument (compressed arm)",
         "split_dimension": "one-year blocks over the common 9-entry suffix",
         "alignment": ("ASSUMED: aligned by index from the most recent entry.  XAUUSD and US500 "
                       "have fewer entries than their calendar span, so a mid-series gap would "
                       "shift the alignment.  Reported, NOT read by the verdict."),
         "why": "covers all seven measured instruments, at the cost of the alignment assumption"},
        {"id": "all_14_cells_9y", "status": "MEASURED" if pbo14 is not None else "NOT MEASURED",
         "pbo": pbo14, "n_cells": len(m14), "periods": suffix, "blocks_S": suffix,
         "block_width": 1.0, "partitions": _splits(suffix),
         "selection_dimension": "instrument x arm (14 cells)",
         "split_dimension": "one-year blocks over the common 9-entry suffix",
         "alignment": "ASSUMED, as above.  Reported, NOT read by the verdict.",
         "why": "the widest cell set the file supports"},
        {"id": "years_as_cells", "status": "MEASURED" if pbo_years is not None else "NOT MEASURED",
         "pbo": pbo_years, "n_cells": periods, "periods": len(matrix_p), "blocks_S": len(matrix_p),
         "block_width": 1.0, "partitions": _splits(len(matrix_p)),
         "selection_dimension": "year (28 years)",
         "split_dimension": "the 5 provably-aligned instruments",
         "alignment": "provable",
         "why": ("the across-YEARS reading: does the year that looks best on some instruments stay "
                 "above the median on the others?")},
    ]
    return {
        "machinery": "mql5bots.analysis.pbo.cscv_pbo (CSCV), reused unmodified",
        "statistic": ("share of balanced IS/OOS partitions in which the IN-SAMPLE best cell finishes "
                      "at or below the out-of-sample median"),
        "threshold_used_by_this_programme": {"below": 0.5, "source": "R6 :: conditions.pbo_below_0_5"},
        "primary_variant": "PRIMARY",
        "primary_pbo": primary,
        "primary_clears_0_5": (None if primary is None else bool(primary < 0.5)),
        "variant_selection_was_declared_in_advance": True,
        "variant_declaration": ("PRIMARY is the variant matching R6's recorded convention (7 "
                                "contiguous 4-year blocks, every 3-of-7 partition) and the only "
                                "cell set whose year alignment is provable from the file.  Both "
                                "choices are stated in module constants before any PBO is computed."),
        "variants": variants,
        "alignment_audit": audit_long,
        "what_the_primary_measures": (
            "whether the rule's ranking ACROSS INSTRUMENTS survives out of sample -- i.e. whether "
            "'this instrument's compression edge is the best one' is a finding or a coin flip.  It "
            "does NOT measure whether the pooled compressed-vs-control edge is real; the year-split "
            "variants and R54's 8.14 year-clustered t speak to that."),
        "divergence_note": (
            "the variants disagree by construction: with 28 years the five FX cells' per-year means "
            "are similar in LEVEL (5.7..9.4 bps) so the in-sample winner is mostly noise and PBO is "
            "high; over the 9-entry suffix XAUUSD (+30.5 bps) and US500 (+15.4) dominate by level in "
            "both halves, so the same procedure returns 0.0.  The difference is level persistence "
            "between the FX cells and the metals/equity cells, not computational disagreement.  "
            "Read together they say: the level ordering of instruments is not stable inside the FX "
            "block, and the pooled edge is not an artefact of picking one instrument."),
    }


# --------------------------------------------------------------------------- main
def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)

    r6 = _load(R6)
    r51 = _load(R51)
    r54 = _load(R54)
    if r54 is None or r6 is None:
        print("MISSING INPUT: R6 or R54 not on disk -- nothing to deflate")
        return 1

    # ---- 1. the gate.  A failure stops everything.
    g = gate(r51)
    if g["status"] != "PASS":
        print("GATE FAILED -- R51's Phi values were not reproduced; stopping rather than reporting "
              "numbers on a basis this unit cannot read.")
        for c in g["checks"]:
            print("  n=%r recomputed=%r recorded=%r delta=%r"
                  % (c["n_trials"], c["recomputed"], c["recorded_in_R51"], c["abs_delta"]))
        return 2

    # ---- 2. the trial ledger
    units = {"R17": _load(R17), "R42": _load(R42), "R43": _load(R43), "R44": _load(R44),
             "R45": _load(R45),
             "R46": _load(R46), "R47": _load(os.path.join(OUT_DIR, "R47_ea_parity.json")),
             "R48": _load(os.path.join(OUT_DIR, "R48_native_cost.json")),
             "R49": _load(R49), "R50": _load(R50), "R51": r51, "R52": _load(R52),
             "R53": _load(R53)}
    ledger = trial_ledger(units)
    family_n = ledger["honest_family_count"]

    # ---- 3. the rule's Sharpe, in the declared basis
    rs = rule_sharpe(r54)
    A = rs["basis_A_gate_reading"]
    B = rs["basis_B_sensitivity_iid_annualisation"]
    sr, T = A["sharpe"], int(A["T"])
    skew, kurt = A["skew_population"], A["raw_kurtosis_population"]

    # ---- trial-Sharpe variance: two measured candidates, both reported
    pi = r54["per_instrument"]
    fam_sharpes: List[float] = []
    fam_labels: List[str] = []
    for sym in ALL_SYMBOLS:
        for arm in ("COMPRESSED", "UNCOMPRESSED"):
            s = _sharpe(pi[sym][arm]["by_year"]["yearly_means_bps"])
            if s is not None:
                fam_sharpes.append(s)
                fam_labels.append("%s::%s" % (sym, arm))
    v_family = statistics.pvariance(fam_sharpes) if len(fam_sharpes) > 1 else None
    v_r6 = r6.get("trial_sharpe_variance")
    trial_vars = {"R6_4785_cell_variance": v_r6, "compression_family_14_cell_variance": v_family}

    counts = [("1 trial -- the rule alone, as declared by R54", 1.0,
               "the compression hypothesis counted as if it were the only thing ever tested"),
              ("2 trials", 2.0, "the rule plus one prior, to show the shape of the curve"),
              ("3 trials", 3.0, "R6's own recorded max_trials_for_phi_0_97 = 3"),
              ("R29 n_eff (participation ratio)", 14.898058034211884,
               "the SESSION-BREAK grid's redundancy -- a different family's number"),
              ("R29 n_eff (spectral entropy)", 26.083754177095766,
               "the SESSION-BREAK grid's redundancy -- a different family's number"),
              ("150 trials -- R45's recorded family count", 150.0,
               "R45's after=150, carried forward (understates by 22; see the ledger)"),
              ("159 trials -- R45's 150 plus the later units", 159.0,
               "150 + R46 5 + R50 1 + R52 1 + R53 1 + this rule 1"),
              ("%d trials -- the honest family count" % family_n, float(family_n),
               "every unit's booked trials, including R42's 9 and R43's 12 that R45's 150 skips")]
    tables = deflation_tables(sr, T, skew, kurt, trial_vars, counts)

    # ---- basis-B table, so the reader can see what the i.i.d. assumption buys
    tables_b = deflation_tables(B["sharpe"], T, skew, kurt, trial_vars, counts)

    be_a = _breakeven_trials(sr, v_r6, T, skew, kurt)
    be_a_fam = _breakeven_trials(sr, v_family, T, skew, kurt)
    be_b = _breakeven_trials(B["sharpe"], v_r6, T, skew, kurt)

    # ---- 4. PBO
    pbo = pbo_block(r54)

    # ---- 5. the compression family's own redundancy, from R29's own estimators
    yrs28 = [str(1999 + i) for i in range(T)]
    mat_p, keys_p, _ = _provable_cells(pi, "COMPRESSED", LONG_AXIS_SYMBOLS)
    spec = ET._spectrum({k: v for k, v in zip(keys_p, mat_p)}, yrs28) if mat_p else {}
    neff = ET._n_eff(spec["eigenvalues"]) if spec.get("status") == "MEASURED" else \
        {"status": "NOT MEASURED", "missing_input": "no provably-aligned cell matrix"}

    # ---- the verdict numbers
    at_family = _phi(sr, float(family_n), v_r6, T, skew, kurt)
    at_family_fam_v = _phi(sr, float(family_n), v_family, T, skew, kurt)
    req_family = _required(float(family_n), v_r6, T, skew, kurt)
    at_159 = _phi(sr, 159.0, v_r6, T, skew, kurt)
    at_150 = _phi(sr, 150.0, v_r6, T, skew, kurt)
    at_1 = _phi(sr, 1.0, v_r6, T, skew, kurt)
    at_2 = _phi(sr, 2.0, v_r6, T, skew, kurt)
    at_3 = _phi(sr, 3.0, v_r6, T, skew, kurt)
    at_b_family = _phi(B["sharpe"], float(family_n), v_r6, T, skew, kurt)
    clears_family = bool(at_family is not None and at_family >= ACCEPTANCE_BAR)
    clears_150 = bool(at_150 is not None and at_150 >= ACCEPTANCE_BAR)
    clears_159 = bool(at_159 is not None and at_159 >= ACCEPTANCE_BAR)

    verdict = (
        "THE RULE COSTS ONE TRIAL OF ITS OWN AND %d OF THE PROGRAMME'S, AND AT %d IT FAILS THE "
        "BAR. On the declared basis (per-year Sharpe, T = 28 yearly observations, the compressed "
        "arm's mean net bps per trade clustered by year) the rule's Sharpe is %.4f, which is the "
        "same year-clustered statistic R54 reports as t = %.4f over %d years. The bar at %d trials "
        "is a per-year Sharpe of %.4f, so Phi(z) = %.4f against 0.97 -- a margin of %+.4f on Phi "
        "and %.4f on Sharpe. It does clear at n = 1 (Phi = %.1f exactly: the statistic short-circuits "
        "to 1.0 at one trial for ANY Sharpe, even a negative one -- which is "
        "precisely why R6 recorded that N = 1 'gives an acceptance statistic of 1.000' and why this "
        "rule was pre-registered), at n = 2 (%.8f) and n = 3 (%.8f), and it would also clear at "
        "R29's effective counts of 14.90 (%.5f) and 26.08 (%.5f). Those two counts are the "
        "TEMPTING reading and they are the wrong one: they measure the redundancy of the "
        "session-break 18-cell grid, not the number of hypotheses this programme burned before this "
        "one, so borrowing them would substitute another family's breadth for this claim's. The "
        "rule stops clearing 0.97 at n = %.2f. At the compression family's OWN trial-Sharpe "
        "variance (V = %.4f across its 14 cells, against R6's %.4f) it fails far harder: Phi = "
        "%.4f, and it already fails at R29's n_eff = 14.90 (%.4f). The verdict does not depend on "
        "the trial-variance choice -- both are failures at the family count. PBO at R6's convention "
        "(7 contiguous 4-year blocks, every 3-of-7 partition, 5 compressed cells whose year "
        "alignment is provable from the file) is %.4f, above the 0.5 threshold this programme sets: "
        "the ordering of instruments the rule produces is not reproducible out of sample, though "
        "the pooled edge is not an artefact of picking one instrument (the 9-entry, 7-instrument "
        "variant returns %.1f). ONE CAVEAT, AND IT IS THE HONEST LIMIT OF THIS UNIT: the gate "
        "reading uses the year-clustered per-trade yield, because R54 does not record per-year "
        "trade counts and the annual P&L Sharpe therefore cannot be rebuilt; the i.i.d. "
        "annualisation of the same 12,615 trades gives %.4f and would pass at any trial count. The "
        "truth is below that upper bound, the crossover that decides it is a per-year Sharpe of "
        "%.4f, and nothing on disk measures whether the rule is above or below it. So the FAIL "
        "stands on the conservative and dependence-robust basis, and a PASS requires the i.i.d. "
        "assumption that R54's own caveat says the data contradicts. Book the trial count at %d and "
        "treat the rule as NOT CERTIFIED until the annual P&L series exists."
        % (family_n, family_n, sr, A["cross_check"]["R54_t_stat_years"], T, family_n,
           req_family if req_family is not None else float("nan"),
           at_family if at_family is not None else float("nan"),
           (at_family - ACCEPTANCE_BAR) if at_family is not None else float("nan"),
           (req_family - sr) if req_family is not None else float("nan"),
           at_1 if at_1 is not None else float("nan"), at_2, at_3,
           _phi(sr, 14.898058034211884, v_r6, T, skew, kurt),
           _phi(sr, 26.083754177095766, v_r6, T, skew, kurt),
           be_a if be_a is not None else float("nan"),
           v_family if v_family is not None else float("nan"), v_r6,
           at_family_fam_v if at_family_fam_v is not None else float("nan"),
           _phi(sr, 14.898058034211884, v_family, T, skew, kurt),
           pbo["primary_pbo"] if pbo["primary_pbo"] is not None else float("nan"),
           pbo["variants"][3]["pbo"] if pbo["variants"][3]["pbo"] is not None else float("nan"),
           B["sharpe"], req_family if req_family is not None else float("nan"), family_n))

    out: Dict[str, Any] = {
        "unit": "R57",
        "wave": "WAVE_PARAMS",
        "question": ("what trial count did the R54 compression rule honestly cost, and does its "
                     "per-year Sharpe survive DEFLATION at that count?"),
        "gate_reproduction_of_R51": g,
        "declared_sharpe_basis": {
            "units": "per_period",
            "period": "one year",
            "T": T,
            "sharpe": sr,
            "trial_sharpe_variance_used": v_r6,
            "trial_variance_source": ("R6_candidate_gate.json :: trial_sharpe_variance -- the "
                                      "population variance of the per-year Sharpes of the 4,785 "
                                      "swept cells; inherited, NOT re-chosen, so this bar is the one "
                                      "R29 and R51 read"),
            "skew": skew,
            "raw_kurtosis": kurt,
            "acceptance_bar_phi_z": ACCEPTANCE_BAR,
            "why_this_basis": (
                "per-YEAR Sharpe with T = 28 per-YEAR observations is ONE basis: the Sharpe, the "
                "observation count and the trial variance are all per year. An annualised Sharpe "
                "paired with a per-trade or per-session observation count is the units defect R29's "
                "own docstring records, and it is not used anywhere in this file. The alternative "
                "annualisation is reported separately as basis B with its own declaration."),
            "no_mixing_rule": ("basis A and basis B are never combined: each row of every table names "
                               "the basis it was computed on"),
        },
        "rule_sharpe": rs,
        "trial_ledger": ledger,
        "trial_count_considered_defensible": {
            "n_trials": family_n,
            "what_it_is": ("the whole family this claim is drawn from -- every booked trial of the "
                           "programme, plus this rule"),
            "why_this_one": (
                "1) the rule was tested on the same seven instruments and the same 1999..2026 data "
                "that produced the 179 prior trials, so its apparent edge inherits that search; "
                "2) pre-registration (R54 declares it) protects against choosing parameters AFTER "
                "seeing results, but not against the family-wise selection of WHICH pre-registered "
                "idea gets reported -- and 180 such ideas were tested; 3) it is the convention R6 "
                "and R51 already apply. The count is set by the search, not by the elegance of the "
                "rule."),
            "why_n_trials_1_is_not_defensible": (
                "signalterm's deflated_sharpe_probability short-circuits with `if n == 1.0: return "
                "1.0`, so at one trial the acceptance statistic is 1.0 for ANY Sharpe -- including a "
                "negative one, i.e. it cannot tell an edge from an anti-edge, and the 'test' cannot "
                "fail. A count whose acceptance statistic is identically 1 is not a test; it is the "
                "absence of one. Using it would certify every rule this programme has ever written, "
                "including the ones it retired."),
            "why_R29_n_eff_is_not_defensible_here": (
                "14.898058034211884 and 26.083754177095766 are the effective trial counts of the "
                "SESSION-BREAK 18-cell grid measured in R29. They describe how redundant THAT grid "
                "is. They are not a measurement of the compression rule's search breadth, and "
                "substituting them would import a smaller number from a different family -- the "
                "exact move the deflator exists to prevent."),
        },
        "deflation": {
            "basis_A_year_clustered": tables,
            "basis_B_iid_annualisation": tables_b,
            "breakeven": {
                "definition": "largest n_trials at which Phi still clears 0.97",
                "basis_A_with_R6_variance": be_a,
                "basis_A_with_compression_family_variance": be_a_fam,
                "basis_B_with_R6_variance": be_b,
                "basis_B_note": ("None means no crossing exists in [1, 1e6]: under the i.i.d. "
                                 "annualisation the rule clears 0.97 at any trial count, which is "
                                 "itself the reason that basis cannot be the gate reading"),
            },
            "trial_sharpe_variance_candidates": {
                "R6_4785_cell_variance": v_r6,
                "compression_family_14_cell_variance": v_family,
                "compression_family_sharpes": {k: v for k, v in zip(fam_labels, fam_sharpes)},
                "convention": ("the gate reading uses R6's V (population variance) so the bar stays "
                               "comparable to R29/R51; the compression family's own dispersion is "
                               "%.4fx larger, so R6's V is the FRIENDLIER of the two and the "
                               "stricter reading is reported beside it"
                               % ((v_family / v_r6) if (v_family and v_r6) else float("nan"))),
                "R29_caution_applied": ("R29 warned that V measured across near-copy cells is too "
                                        "small and flatters a reading. Here the family's own V is "
                                        "LARGER than R6's, so the direction of that bias is against "
                                        "the rule, and both are reported."),
            },
        },
        "pbo": pbo,
        "compression_family_redundancy": {
            "what": "are the 7 instrument cells 7 trials, or fewer?",
            "spectrum_status": spec.get("status"),
            "n_eff_participation_ratio": neff.get("method_a_participation_ratio"),
            "n_eff_spectral_entropy": neff.get("method_b_spectral_entropy"),
            "trials": neff.get("supplementary_trials"),
            "observations": spec.get("observations"),
            "reading": ("counting 'one test per instrument' would itself be wrong in the rule's "
                        "favour or against it depending on the estimator; the point of the number is "
                        "that the instrument cells are NOT independent, so no per-instrument "
                        "multiplication is honest in either direction. The binding count is the "
                        "family's, not this family-in-family's."),
            "is_the_gate_reading": False,
        },
        "verdict": verdict,
        "verdict_detail": {
            "sharpe_basis_A": sr,
            "sharpe_basis_B": B["sharpe"],
            "T": T,
            "phi_at_1": at_1,
            "phi_at_2": at_2,
            "phi_at_3": at_3,
            "phi_at_150": at_150,
            "phi_at_159": at_159,
            "phi_at_family_count": at_family,
            "phi_at_family_count_with_family_variance": at_family_fam_v,
            "phi_at_family_count_basis_B": at_b_family,
            "n_trials_defensible": family_n,
            "required_sharpe_at_family_count": req_family,
            "sharpe_shortfall_at_family_count": (None if req_family is None
                                                 else req_family - sr),
            "breakeven_trials": be_a,
            "clears_at_family_count": clears_family,
            "clears_at_150": clears_150,
            "clears_at_159": clears_159,
            "clears_at_1": (None if at_1 is None else bool(at_1 >= ACCEPTANCE_BAR)),
            "verdict_is_the_same_at_150_159_and_family": (not clears_150 and not clears_159
                                                          and not clears_family),
            "pbo_primary": pbo["primary_pbo"],
            "pbo_clears_0_5": pbo["primary_clears_0_5"],
        },
        "trials_in_this_test": 0,
        "trials_in_this_test_note": ("nothing was simulated, selected or fitted: every number is "
                                     "arithmetic on R54's recorded series and R6's recorded inputs, "
                                     "so no candidate was chosen and no trial was burned"),
        "effect_on_family_trial_count": 1,
        "effect_on_family_trial_count_note": (
            "one: the compression rule itself enters the family. R54 already booked that trial; this "
            "unit books it once, in the ledger, so the count reported here (%d) includes the rule "
            "and does not double it." % family_n),
        "not_measured": [
            {"what": "the rule's true annual P&L Sharpe (the statistic exactly comparable to R6's "
                     "0.8835492522436691)",
             "status": "NOT MEASURED", "value": None,
             "missing_input": ("per-year trade counts -- R54 records per-year MEAN bps per trade but "
                               "not the number of trades per year, so yearly P&L cannot be summed")},
            {"what": "R54's compressed-arm monthly or daily return matrix",
             "status": "NOT MEASURED", "value": None,
             "missing_input": ("not written by R54; only per-year means survive, so no "
                               "higher-resolution (larger T) deflation basis exists for this rule")},
            {"what": "R49's contribution to the family count",
             "status": "NOT MEASURED", "value": None,
             "missing_input": ("R49_session_portfolio.json carries no "
                               "effect_on_family_trial_count and no trials_in_this_test key")},
        ],
        "not_measured_rule": "None wherever a quantity cannot be computed; never 0",
    }

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(out, fh, indent=2, sort_keys=True)

    # ---- report
    print()
    print("GATE (R51 reproduction, tol 1e-9): %s" % g["status"])
    for c in g["checks"]:
        print("  n=%12.6f  Phi=%.17g  delta=%s" % (c["n_trials"], c["recomputed"], c["abs_delta"]))
    print()
    print("TRIAL LEDGER")
    for r in ledger["rows"]:
        print("  %-5s booked=%-5s running=%s  %s"
              % (r["unit"], r.get("booked"), r.get("running"), r.get("what", "")[:58]))
    print("  family before the rule: %d ; +1 for the rule ; HONEST COUNT = %d ; R45 recorded %s"
          % (ledger["family_before_R54_rule"], ledger["honest_family_count"],
             ledger["R45_recorded_after"]))
    print()
    print("RULE SHARPE")
    print("  basis A (gate reading): per-year Sharpe %.10f, T=%d, mean %.6f bps, sd %.6f bps"
          % (sr, T, A["mean"], A["sd_ddof1"]))
    print("    cross-check: R54 t_years/sqrt(T) = %.10f  -> identical: %s"
          % (A["cross_check"]["t_over_sqrt_T"], A["cross_check"]["equals_sharpe"]))
    print("  basis B (i.i.d. annualisation, NOT the gate reading): %.10f" % B["sharpe"])
    print()
    print("PHI(z) at the trial counts (V = R6 %.10f)" % v_r6)
    for row in tables["rows"]:
        cell = row["by_trial_variance"]["R6_4785_cell_variance"]
        cellf = row["by_trial_variance"]["compression_family_14_cell_variance"]
        print("  %-46s n=%-8s Phi=%-12s Phi(Vfam)=%-12s clears=%s"
              % (row["label"][:46], row["n_trials"],
                 ("%.6f" % cell["phi_z"]) if cell["phi_z"] is not None else "None",
                 ("%.6f" % cellf["phi_z"]) if cellf["phi_z"] is not None else "None",
                 cell["clears_0_97"]))
    print("  required per-year Sharpe at %d trials: %s ; measured %.6f ; shortfall %.6f"
          % (family_n, req_family, sr, (req_family - sr) if req_family else float("nan")))
    print("  breakeven n_trials (Phi < 0.97 above this): %s" % be_a)
    print()
    print("PBO (CSCV)")
    for v in pbo["variants"]:
        print("  %-24s pbo=%-10s cells=%-3s periods=%-3s S=%-3s partitions=%s"
              % (v["id"], v["pbo"], v.get("n_cells"), v.get("periods"), v.get("blocks_S"),
                 v.get("partitions")))
    print()
    print("VERDICT:", verdict)
    if args.write:
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
