#!/usr/bin/env python3
"""WAVE_PARAMS / R62 -- does the SURVIVING compression edge hold on a period declared before the measurement?

WHAT IS BEING TESTED
    R58 left one rule standing. Under the symmetric defer treatment (T1) the compression rule earns
    2.263 bps net on compressed days (t 5.22) and -1.275 bps on uncompressed days (t -1.62), a
    difference of 3.538 bps (t 3.94). That is the number after the ambiguity skip was resolved
    instead of assumed, and 75.5% of R54's 9.216 bps headline was shown to be the exclusion.

    A surviving number measured on the same 30 years that produced it is still a fitted number.
    This unit asks the only question that can demote it: does the rule, UNCHANGED, still pay in a
    period that played no part in the measurement?

THE SPLIT -- DECLARED BEFORE ANY BAR IS READ
    IN-SAMPLE  1995-01-01 .. 2010-12-31
    HOLDOUT    2011-01-01 .. 2026-12-31

    The two boundaries are module-level constants below. They are fixed before the run, are not a
    function of any result, and nothing in this file searches for a better cut. A trade is assigned
    to a period by the timestamp of the day the position is HELD (the entry day), never by the day
    whose range produced the label. One rule, applied to each period separately.

    WHAT THE HOLDOUT IS AND IS NOT. This is a temporal holdout of the MEASUREMENT, not a clean
    out-of-sample CONSTRUCTION. R54 chose the 250-day lookback and the 167-of-250 tercile cut with
    the whole history in view, and R56/R58 chose the defer treatment on the whole history too. The
    holdout therefore tests whether the measured edge is stable across time; it cannot test whether
    the rule's constants were fitted to the period they are measured on, because they were. That
    limit is stated in the record rather than papered over.

BASELINE GATE -- BEFORE ANY SPLIT NUMBER IS TRUSTED
    The full-sample run of the T1 defer treatment must reproduce R58's recorded figures to 1e-6:
    14,002 compressed trades at 2.262501812603381 net, 10,382 control trades at -1.2754474416888895,
    a difference of 3.53794925429227 at t 3.9442725009393933, plus the gross means and standard
    errors. If any check misses, this tool writes only the failed gate and stops. Nothing downstream
    is reported, because a split of numbers that do not reproduce the record measures a different
    rule than the one under test.

    The loader, the tercile labeller and the simulator are IMPORTED from compression_break and
    compression_ambiguity -- the defer switch is theirs, unmodified -- so the only thing this unit
    adds is the partition.

REPORTED
    For each period separately and for the pooled full sample: trades, gross and net bps at the
    declared 0.178 bps round trip, standard error, t, win rate, and the compressed-minus-control
    difference with its Welch t and degrees of freedom. Year-clustered differences too, because
    adjacent breakout days share a volatility regime.

    Then the holdout's per-YEAR Sharpe of the DIFFERENCE and its deflated probability, on a basis
    that is declared in the record rather than implied: one period = one calendar year, T = the
    number of holdout years in which BOTH arms produced at least one trade, Sharpe = mean/sd of the
    per-year difference of the arms' mean net bps, moments from that same series (raw/population,
    matching R57's basis A), trial-Sharpe variance taken from R57's declared value (itself R6's
    measured 4,785-cell variance). Phi is called through tools/effective_trials.py::_phi, so the
    deflation is the workspace's one implementation and not a second copy.

ACCOUNTING
    trials_in_this_test = 0 and effect_on_family_trial_count = 0. No constant is searched, no cell
    is added: the split boundaries are not a parameter of the rule, and both periods are reported
    whichever way they fall. The hypothesis (the surviving edge persists) and the split were fixed
    before the run.

    None is NOT MEASURED, never 0.0. A year in which an arm has no trade has no difference and is
    excluded from the Sharpe with its own count, not entered as a zero return.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/compression_holdout.py [--write]
       [--symbols EURUSD,US500] [--cache-file PATH]
"""
from __future__ import annotations

import argparse
import datetime
import json
import math
import os
import pickle
import statistics
import sys
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for _p in (_HERE, os.path.join(_ROOT, "src"), _ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import compression_break as cb                                   # noqa: E402
import compression_ambiguity as ca                               # noqa: E402
import effective_trials as et                                    # noqa: E402

OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R62_compression_holdout.json")
R57 = os.path.join(OUT_DIR, "R57_compression_deflation.json")
R58 = os.path.join(OUT_DIR, "R58_compression_ambiguity.json")

BPS = cb.BPS
COST_BPS = cb.COST_BPS
ARMS: Tuple[str, str] = ("COMPRESSED", "UNCOMPRESSED")
DAY = 86400

# --------------------------------------------------------------------------- THE DECLARED SPLIT
# Fixed here, before a single bar is read. Not derived from any measurement.
IN_SAMPLE_DECLARED: Tuple[str, str] = ("1995-01-01", "2010-12-31")
HOLDOUT_DECLARED: Tuple[str, str] = ("2011-01-01", "2026-12-31")
PERIODS: Tuple[str, str] = ("IN_SAMPLE", "HOLDOUT")


def _utc_ts(text: str) -> int:
    return int(datetime.datetime.strptime(text, "%Y-%m-%d")
               .replace(tzinfo=datetime.timezone.utc).timestamp())


IS_START, IS_END = _utc_ts(IN_SAMPLE_DECLARED[0]), _utc_ts(IN_SAMPLE_DECLARED[1]) + DAY - 1
HO_START, HO_END = _utc_ts(HOLDOUT_DECLARED[0]), _utc_ts(HOLDOUT_DECLARED[1]) + DAY - 1

#: R58 :: treatments.T1_defer -- the record this run must reproduce before anything is split.
GATE_TARGET: Dict[str, float] = {
    "compressed_trades": 14002.0,
    "compressed_gross_bps": 2.4405018126033795,
    "compressed_net_bps": 2.262501812603381,
    "compressed_net_t": 5.22482183301458,
    "compressed_net_se_bps": 0.4330294668245135,
    "control_trades": 10382.0,
    "control_gross_bps": -1.0974474416888906,
    "control_net_bps": -1.2754474416888895,
    "control_net_t": -1.6236665659920961,
    "difference_bps": 3.53794925429227,
    "difference_t": 3.9442725009393933,
    "difference_se_bps": 0.8969839820777215,
}
GATE_TOL = 1e-6

#: Phi's n_trials ladder, as required by the record: 1 is "this rule was the only trial", 180 is
#: R57's honest family count for the compression claim.
N_TRIALS_LADDER: Tuple[int, ...] = (1, 2, 3, 180)

SHARPE_BASIS: Dict[str, Any] = {
    "units": "per_period",
    "period": "one calendar year",
    "series": ("per-year difference of the arms' MEAN NET bps: mean(net_bps | COMPRESSED, year) "
               "minus mean(net_bps | UNCOMPRESSED, year)"),
    "sharpe": "mean(series) / sample stdev(series) (ddof=1)",
    "T": "count of years in the period in which BOTH arms produced at least one trade",
    "moments": "raw/population skew and kurtosis of the same series, matching R57 basis A",
    "trial_variance_source": ("R57 :: declared_sharpe_basis.trial_sharpe_variance_used, which is "
                              "R6's measured 4,785-cell per-year trial-Sharpe variance"),
    "why_one_year": ("R57 already declared one year and T = the number of yearly observations for "
                     "this rule; re-picking the period now would move both the Sharpe and V[SR] "
                     "after seeing the answer"),
    "phi_inputs_are_a_difference": ("the deflated probability is applied to the arms' difference, "
                                    "which is the quantity being claimed; the trial-variance "
                                    "correction was measured on single-strategy Sharpes, so this "
                                    "is a conservative borrow of V[SR], not a claim that a "
                                    "difference has the same trial distribution"),
}


# --------------------------------------------------------------------------- helpers
def period_of(day_ts: int) -> str:
    """Which declared window a trade day falls in. OUTSIDE is counted, never folded into a period."""
    if IS_START <= day_ts <= IS_END:
        return "IN_SAMPLE"
    if HO_START <= day_ts <= HO_END:
        return "HOLDOUT"
    return "OUTSIDE"


def moments(values: Sequence[float]) -> Dict[str, Optional[float]]:
    """Population skew and kurtosis (normal kurtosis = 3). Null when the sample cannot support one."""
    n = len(values)
    if n < 3:
        return {"skew": None, "kurtosis": None}
    mu = statistics.mean(values)
    m2 = sum((v - mu) ** 2 for v in values) / float(n)
    if m2 <= 0:
        return {"skew": None, "kurtosis": None}
    m3 = sum((v - mu) ** 3 for v in values) / float(n)
    m4 = sum((v - mu) ** 4 for v in values) / float(n)
    return {"skew": m3 / (m2 ** 1.5), "kurtosis": m4 / (m2 * m2)}


def yearly_diff_series(c_trades: Sequence[Dict[str, Any]],
                       u_trades: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Per-year difference of the arms' mean net bps. A year missing either arm has no difference."""
    buckets: Dict[int, Dict[str, List[float]]] = {}
    for arm, trades in ((ARMS[0], c_trades), (ARMS[1], u_trades)):
        for t in trades:
            buckets.setdefault(int(t["year"]), {ARMS[0]: [], ARMS[1]: []})[arm].append(
                float(t["net_bps"]))
    years: List[int] = []
    series: List[float] = []
    incomplete: List[int] = []
    for y in sorted(buckets):
        c_vals = buckets[y][ARMS[0]]
        u_vals = buckets[y][ARMS[1]]
        if not c_vals or not u_vals:
            incomplete.append(y)
            continue
        years.append(y)
        series.append(statistics.mean(c_vals) - statistics.mean(u_vals))
    return {"years": years, "series_bps": series, "years_missing_an_arm": incomplete}


def sharpe_block(period_trades: Dict[str, List[Dict[str, Any]]],
                 trial_var: Optional[float]) -> Dict[str, Any]:
    """Per-year Sharpe of the arm difference, its moments, and Phi at the declared n_trials ladder."""
    ys = yearly_diff_series(period_trades[ARMS[0]], period_trades[ARMS[1]])
    series = ys["series_bps"]
    out: Dict[str, Any] = {
        "basis": SHARPE_BASIS,
        "T": len(series),
        "years_in_series": ys["years"],
        "years_missing_an_arm": ys["years_missing_an_arm"],
        "series_bps": series,
        "mean_bps": statistics.mean(series) if series else None,
        "sd_bps": (statistics.stdev(series) if len(series) > 1 else None),
        "sharpe": None,
        "skew": None,
        "kurtosis": None,
        "trial_sharpe_variance_used": trial_var,
        "phi_at_n_trials": {str(n): None for n in N_TRIALS_LADDER},
        "phi_status": "NOT MEASURED",
    }
    if len(series) < 3:
        out["phi_status"] = ("NOT MEASURED -- %d yearly observations; a Sharpe and a deflation "
                             "need at least 3" % len(series))
        return out
    sd = statistics.stdev(series)
    mom = moments(series)
    out["skew"] = mom["skew"]
    out["kurtosis"] = mom["kurtosis"]
    if sd > 0:
        out["sharpe"] = statistics.mean(series) / sd
    if out["sharpe"] is None or trial_var is None or out["skew"] is None or out["kurtosis"] is None:
        out["phi_status"] = "NOT MEASURED -- a deflation input is missing"
        return out
    for n in N_TRIALS_LADDER:
        out["phi_at_n_trials"][str(n)] = et._phi(out["sharpe"], float(n), float(trial_var),
                                                 float(len(series)), out["skew"], out["kurtosis"])
    out["phi_status"] = "MEASURED"
    return out


def arm_table(trades: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """One arm in one period: trades, gross and net bps at the declared cost, se, t, win rate."""
    gross = cb.stats([float(t["gross_bps"]) for t in trades])
    net = cb.stats([float(t["net_bps"]) for t in trades])
    deferred = [t for t in trades if t.get("deferred_bars")]
    return {
        "trades": len(trades),
        "gross": gross,
        "net": net,
        "net_bps_cost": COST_BPS,
        "deferred_trades": len(deferred),
        "deferred_share": (len(deferred) / float(len(trades))) if trades else None,
        "deferred_net_bps": (cb.stats([float(t["net_bps"]) for t in deferred])["mean_bps"]
                             if deferred else None),
        "stop_exits": sum(1 for t in trades if t.get("exit_kind") == "stop"),
        "gap_entries": sum(1 for t in trades if t.get("gap_entry")),
    }


def period_block(period_trades: Dict[str, List[Dict[str, Any]]]) -> Dict[str, Any]:
    c, u = period_trades[ARMS[0]], period_trades[ARMS[1]]
    diff = ca.diff_block(c, u)
    yc = ca.year_clustered_diff(c, u)
    arms = {ARMS[0]: arm_table(c), ARMS[1]: arm_table(u)}
    return {
        "arms": arms,
        "difference": diff,
        "year_clustered_difference": yc,
        "clears_1_96": {
            "compressed_net": bool((arms[ARMS[0]]["net"]["t_stat"] or 0.0) >= 1.96),
            "control_net": bool((arms[ARMS[1]]["net"]["t_stat"] or 0.0) <= -1.96),
            "difference": bool(abs(diff.get("t_net") or 0.0) >= 1.96),
        },
    }


def _load_trial_variance() -> Dict[str, Any]:
    """R57's declared trial variance, read from the record rather than retyped."""
    try:
        with open(R57, "r") as fh:
            rec = json.load(fh)
        basis = rec.get("declared_sharpe_basis", {})
        fam = rec.get("deflation", {}).get("trial_sharpe_variance_candidates", {})
        return {"status": "MEASURED",
                "primary": basis.get("trial_sharpe_variance_used"),
                "primary_source": "R57 :: declared_sharpe_basis.trial_sharpe_variance_used",
                "family_sensitivity": fam.get("compression_family_14_cell_variance"),
                "family_source": ("R57 :: deflation.trial_sharpe_variance_candidates."
                                  "compression_family_14_cell_variance")}
    except Exception as exc:                                     # unreadable record: named, not zero
        return {"status": "NOT MEASURED -- %s: %s" % (R57, exc),
                "primary": None, "primary_source": R57,
                "family_sensitivity": None, "family_source": R57}


# --------------------------------------------------------------------------- main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--symbols", default="", help="comma list, for a smoke run only")
    ap.add_argument("--cache-file", default="",
                    help="dev accelerator: pickle of the loaded days, written by this tool")
    ap.add_argument("--out", default=OUT)
    args = ap.parse_args(argv)
    wanted = [s.strip().upper() for s in args.symbols.split(",") if s.strip()] or list(cb.SYMBOLS)

    t_start = time.time()
    # SAFETY: the pickle is a local development cache of M1-derived daily bars, written by THIS
    # script and read back from a path the operator passes in. It never crosses a trust boundary.
    cache: Dict[str, Any] = {}
    cache_used = False
    if args.cache_file and os.path.exists(args.cache_file):
        with open(args.cache_file, "rb") as fh:
            cache = pickle.load(fh)
        cache_used = True
        print("loaded day cache from", args.cache_file)

    pooled: Dict[str, List[Dict[str, Any]]] = {a: [] for a in ARMS}
    by_period: Dict[str, Dict[str, List[Dict[str, Any]]]] = {
        p: {a: [] for a in ARMS} for p in PERIODS + ("OUTSIDE",)}
    per_instrument: Dict[str, Any] = {}
    measured: List[str] = []
    outside_days = 0

    for sym in wanted:
        t0 = time.time()
        if sym in cache:
            days, prov = cache[sym]
        else:
            days, prov = cb.load_days(sym)
            cache[sym] = (days, prov)
        if prov.get("status") != "MEASURED" or len(days) <= cb.LOOKBACK + 1:
            per_instrument[sym] = {"status": prov.get("status", "NOT MEASURED"),
                                   "provenance": prov,
                                   "why": "needs > %d daily bars; got %d"
                                          % (cb.LOOKBACK + 1, len(days))}
            print("%-7s NOT MEASURED (%s)" % (sym, per_instrument[sym]["status"]))
            continue
        measured.append(sym)
        labels = cb.label_days(days)
        dfr = {a: ca.run_arm(days, labels, a, True) for a in ARMS}

        per_period_counts = {p: {a: 0 for a in ARMS} for p in PERIODS + ("OUTSIDE",)}
        for a in ARMS:
            for t in dfr[a]["trades"]:
                per = period_of(int(t["day"]))
                if per == "OUTSIDE":
                    outside_days += 1
                by_period[per][a].append(t)
                if per in per_period_counts:
                    per_period_counts[per][a] += 1
                pooled[a].append(t)

        per_instrument[sym] = {
            "status": "MEASURED",
            "provenance": prov,
            "elapsed_seconds": round(time.time() - t0, 1),
            "T1_defer_trades": per_period_counts,
            "counts": {a: dfr[a]["counts"] for a in ARMS},
            "difference_T1_by_period": {
                p: {k: v for k, v in ca.diff_block(
                    by_period[p][ARMS[0]][-per_period_counts[p][ARMS[0]]:]
                    if per_period_counts[p][ARMS[0]] else [],
                    by_period[p][ARMS[1]][-per_period_counts[p][ARMS[1]]:]
                    if per_period_counts[p][ARMS[1]] else [])["gross"].items()} for p in PERIODS},
        }
        print("%-7s COMP %5d UNCOMP %5d | IS %5d/%5d HO %5d/%5d | %.1fs"
              % (sym, per_period_counts["IN_SAMPLE"][ARMS[0]], per_period_counts["IN_SAMPLE"][ARMS[1]],
                 per_period_counts["IN_SAMPLE"][ARMS[0]], per_period_counts["IN_SAMPLE"][ARMS[1]],
                 per_period_counts["HOLDOUT"][ARMS[0]], per_period_counts["HOLDOUT"][ARMS[1]],
                 time.time() - t0))

    if args.cache_file:
        try:
            os.makedirs(os.path.dirname(os.path.abspath(args.cache_file)), exist_ok=True)
            with open(args.cache_file, "wb") as fh:
                pickle.dump(cache, fh)
        except Exception as exc:
            print("cache write skipped:", exc)

    # ---------------------------------------------------------------- gate: reproduce R58 T1
    full = {a: arm_table(pooled[a]) for a in ARMS}
    full_diff = ca.diff_block(pooled[ARMS[0]], pooled[ARMS[1]])
    got = {
        "compressed_trades": float(full[ARMS[0]]["trades"]),
        "compressed_gross_bps": full[ARMS[0]]["gross"]["mean_bps"],
        "compressed_net_bps": full[ARMS[0]]["net"]["mean_bps"],
        "compressed_net_t": full[ARMS[0]]["net"]["t_stat"],
        "compressed_net_se_bps": full[ARMS[0]]["net"]["se_bps"],
        "control_trades": float(full[ARMS[1]]["trades"]),
        "control_gross_bps": full[ARMS[1]]["gross"]["mean_bps"],
        "control_net_bps": full[ARMS[1]]["net"]["mean_bps"],
        "control_net_t": full[ARMS[1]]["net"]["t_stat"],
        "difference_bps": full_diff.get("mean_net_diff_bps"),
        "difference_t": full_diff.get("t_net"),
        "difference_se_bps": full_diff.get("se_net_diff_bps"),
    }
    checks: List[Dict[str, Any]] = []
    for field, target in GATE_TARGET.items():
        value = got.get(field)
        delta = None if value is None else abs(float(value) - target)
        checks.append({"field": field, "recorded_R58": target, "recomputed": value,
                       "delta": delta,
                       "passed": bool(delta is not None and delta <= GATE_TOL)})
    gate_passed = all(x["passed"] for x in checks) and len(measured) == len(list(cb.SYMBOLS))
    print("")
    print("BASELINE GATE (R58 T1 defer, full sample, %d instruments): %s (%d/%d checks <= %g)"
          % (len(measured), "PASSED" if gate_passed else "FAILED",
             sum(1 for x in checks if x["passed"]), len(checks), GATE_TOL))

    if not gate_passed:
        rec_fail = {
            "unit": "R62", "wave": "WAVE_PARAMS",
            "status": "BASELINE GATE FAILED -- nothing else is reported",
            "declared_split": {"in_sample": list(IN_SAMPLE_DECLARED),
                               "holdout": list(HOLDOUT_DECLARED),
                               "recorded_as": "declared-before-result"},
            "hypothesis_pre_registered": True,
            "trials_in_this_test": 0,
            "effect_on_family_trial_count": 0,
            "baseline_gate": {"passed": False, "tolerance": GATE_TOL, "checks": checks,
                              "instruments_measured": measured},
            "not_measured_rule": "None wherever a statistic cannot be computed; never 0",
        }
        if args.write:
            os.makedirs(OUT_DIR, exist_ok=True)
            with open(args.out, "w") as fh:
                json.dump(rec_fail, fh, indent=2, sort_keys=True)
            print("wrote", args.out)
        return 1

    # ---------------------------------------------------------------- the split
    tvar = _load_trial_variance()
    periods: Dict[str, Any] = {}
    for p in PERIODS + ("OUTSIDE",):
        blk = period_block(by_period[p])
        blk["trades_total"] = len(by_period[p][ARMS[0]]) + len(by_period[p][ARMS[1]])
        periods[p] = blk

    sh_ho = sharpe_block(by_period["HOLDOUT"], tvar["primary"])
    sh_is = sharpe_block(by_period["IN_SAMPLE"], tvar["primary"])
    sh_full = sharpe_block(pooled, tvar["primary"])
    sh_ho_family = sharpe_block(by_period["HOLDOUT"], tvar["family_sensitivity"])

    is_d, ho_d = periods["IN_SAMPLE"]["difference"], periods["HOLDOUT"]["difference"]
    is_c = periods["IN_SAMPLE"]["arms"][ARMS[0]]["net"]
    is_u = periods["IN_SAMPLE"]["arms"][ARMS[1]]["net"]
    ho_c = periods["HOLDOUT"]["arms"][ARMS[0]]["net"]
    ho_u = periods["HOLDOUT"]["arms"][ARMS[1]]["net"]

    def _r(key: str) -> Optional[float]:
        a, b = is_d.get(key), ho_d.get(key)
        if a in (None, 0) or b is None:
            return None
        return b / a

    retention = {
        "difference_net_bps": _r("mean_net_diff_bps"),
        "difference_t": _r("t_net"),
        "compressed_net_bps": (ho_c["mean_bps"] / is_c["mean_bps"]
                               if is_c["mean_bps"] not in (None, 0) else None),
        "note": ("holdout / in-sample. A value near 1 says the edge is the same size in the "
                 "untouched period; a value near 0 says it was the in-sample period"),
    }

    holds = bool(ho_d.get("mean_net_diff_bps") is not None
                 and ho_d["mean_net_diff_bps"] > 0
                 and (ho_d.get("t_net") or 0.0) >= 1.96)
    same_sign = bool(ho_c["mean_bps"] is not None and ho_c["mean_bps"] > 0
                     and ho_u["mean_bps"] is not None)
    verdict_kind = ("HOLDS IN THE HOLDOUT" if holds else
                    "DOES NOT CLEAR 1.96 IN THE HOLDOUT")
    verdict = (
        "In-sample (1995-2010) the deferred rule pays %.3f bps net on compressed days (t %.2f, "
        "%d trades) against %.3f bps on uncompressed days (t %.2f, %d trades): a difference of "
        "%.3f bps, t %.2f. In the holdout (2011-2026), never used to declare the rule, the same "
        "unchanged rule pays %.3f bps net (t %.2f, %d trades) against %.3f bps (t %.2f, %d "
        "trades): a difference of %.3f bps, Welch t %.2f. Retention of the in-sample difference "
        "is %s. Per-year Sharpe of the holdout difference is %s at T = %d, Phi(z) %s at 1 trial, "
        "%s at 2, %s at 3 and %s at 180. %s"
        % (is_c["mean_bps"], is_c["t_stat"] or 0.0, is_c["n"],
           is_u["mean_bps"], is_u["t_stat"] or 0.0, is_u["n"],
           is_d.get("mean_net_diff_bps"), is_d.get("t_net") or 0.0,
           ho_c["mean_bps"], ho_c["t_stat"] or 0.0, ho_c["n"],
           ho_u["mean_bps"], ho_u["t_stat"] or 0.0, ho_u["n"],
           ho_d.get("mean_net_diff_bps"), ho_d.get("t_net") or 0.0,
           ("%.3f" % retention["difference_net_bps"]
            if retention["difference_net_bps"] is not None else "NOT MEASURED"),
           ("%.4f" % sh_ho["sharpe"] if sh_ho["sharpe"] is not None else "NOT MEASURED"),
           sh_ho["T"],
           _fmt(sh_ho["phi_at_n_trials"]["1"]), _fmt(sh_ho["phi_at_n_trials"]["2"]),
           _fmt(sh_ho["phi_at_n_trials"]["3"]), _fmt(sh_ho["phi_at_n_trials"]["180"]),
           ("The surviving edge is present in the untouched period at comparable magnitude and "
            "the rule is not a property of 1999-2010 alone."
            if holds and same_sign else
            "The edge does not survive the holdout at 1.96 -- whatever R58 measured is not a "
            "stable property of the rule and should be treated as period-specific.")))

    caveats = [
        ("the holdout is a temporal holdout of the MEASUREMENT, not of the CONSTRUCTION: the "
         "250-day lookback, the 167-of-250 tercile cut and the defer treatment were all chosen "
         "with 2011-2026 data in view, so this cannot test constant-fitting -- it tests whether "
         "the measured edge is stable over time"),
        ("both periods are reported whichever way they fall, the split boundaries are module "
         "constants fixed before the run, and no alternative cut was tried"),
        ("a trade is assigned to a period by the entry day's timestamp, not by the label day's; "
         "the last label of 2010 therefore trades into 2011, which is the declared convention and "
         "is 1 day of overlap at most"),
        ("per-trade t overstates the sample because adjacent breakout days share a volatility "
         "regime; the year-clustered difference is reported beside every per-trade one"),
        ("the holdout Sharpe is a difference of two arms, so deflating it with a trial-Sharpe "
         "variance measured on single-strategy Sharpes borrows a nuisance parameter it was not "
         "measured for; the family-variance sensitivity is reported so the reading is not one "
         "number deep"),
        ("fills stay exact-level at the declared 0.178 bps round trip, so this measures the rule "
         "as R54/R58 declared it, not as a broker would fill it"),
    ]

    record: Dict[str, Any] = {
        "unit": "R62",
        "wave": "WAVE_PARAMS",
        "status": "MEASURED",
        "question": ("R58 left the deferred compression rule standing at 2.263 bps net against "
                     "-1.275 on the days it does not trade. Does that difference still pay in a "
                     "period that played no part in measuring it?"),
        "declared_split": {
            "in_sample": list(IN_SAMPLE_DECLARED),
            "holdout": list(HOLDOUT_DECLARED),
            "recorded_as": "declared-before-result",
            "assignment_rule": ("a trade belongs to the period of the day the position is HELD "
                                "(the entry day), not the day whose range produced the label"),
            "declared_in": "tools/compression_holdout.py :: IN_SAMPLE_DECLARED / HOLDOUT_DECLARED",
        },
        "hypothesis_pre_registered": True,
        "hypothesis": ("the T1-defer compression edge measured on 1999-2010 persists on "
                       "2011-2026 at comparable magnitude and sign"),
        "trials_in_this_test": 0,
        "effect_on_family_trial_count": 0,
        "trials_definition": ("zero. No constant is searched, no cell is added and no alternative "
                             "split is tried: this partitions one already-declared rule by two "
                             "fixed dates and reports both halves"),
        "declared_rule": dict(cb.DEFINITION),
        "treatment": {
            "name": "T1_defer",
            "definition": ca.TREATMENT_DEFINITION["T1_DEFER"],
            "reused_from": "tools/compression_ambiguity.py :: run_arm(..., defer=True), unmodified",
        },
        "cost_bps_round_trip": COST_BPS,
        "instrument_set": measured,
        "baseline_gate": {
            "passed": True,
            "tolerance": GATE_TOL,
            "checks": checks,
            "reproduces": "R58 :: treatments.T1_defer (pooled, 7 instruments)",
            "rule_reuse": ("loader, tercile labeller and simulator are imported from "
                           "compression_break / compression_ambiguity; this unit adds only the "
                           "partition, so a failure here would mean the partition changed the rule"),
        },
        "full_sample_T1_defer": {
            "arms": full,
            "difference": full_diff,
            "year_clustered_difference": ca.year_clustered_diff(pooled[ARMS[0]], pooled[ARMS[1]]),
            "note": "the R58 record, re-derived here and gated; the split below partitions it",
        },
        "by_period": periods,
        "sharpe_of_difference": {
            "holdout": sh_ho,
            "in_sample": sh_is,
            "full_sample": sh_full,
            "holdout_sensitivity_family_trial_variance": sh_ho_family,
            "trial_variance_record": tvar,
            "n_trials_ladder": list(N_TRIALS_LADDER),
        },
        "retention_holdout_over_in_sample": retention,
        "per_instrument": per_instrument,
        "trades_outside_declared_windows": outside_days,
        "verdict_kind": verdict_kind,
        "verdict": verdict,
        "verdict_numbers": {
            "in_sample_compressed_net_bps": is_c["mean_bps"],
            "in_sample_compressed_net_t": is_c["t_stat"],
            "in_sample_compressed_trades": is_c["n"],
            "in_sample_control_net_bps": is_u["mean_bps"],
            "in_sample_control_net_t": is_u["t_stat"],
            "in_sample_control_trades": is_u["n"],
            "in_sample_difference_bps": is_d.get("mean_net_diff_bps"),
            "in_sample_difference_t": is_d.get("t_net"),
            "holdout_compressed_net_bps": ho_c["mean_bps"],
            "holdout_compressed_gross_bps":
                periods["HOLDOUT"]["arms"][ARMS[0]]["gross"]["mean_bps"],
            "holdout_compressed_net_t": ho_c["t_stat"],
            "holdout_compressed_trades": ho_c["n"],
            "holdout_compressed_win_rate": ho_c["win_rate"],
            "holdout_control_net_bps": ho_u["mean_bps"],
            "holdout_control_gross_bps":
                periods["HOLDOUT"]["arms"][ARMS[1]]["gross"]["mean_bps"],
            "holdout_control_net_t": ho_u["t_stat"],
            "holdout_control_trades": ho_u["n"],
            "holdout_control_win_rate": ho_u["win_rate"],
            "holdout_difference_bps": ho_d.get("mean_net_diff_bps"),
            "holdout_difference_t": ho_d.get("t_net"),
            "holdout_difference_se_bps": ho_d.get("se_net_diff_bps"),
            "holdout_difference_t_year_clustered":
                periods["HOLDOUT"]["year_clustered_difference"].get("t_years"),
            "holdout_difference_sharpe": sh_ho["sharpe"],
            "holdout_difference_sharpe_T": sh_ho["T"],
            "holdout_phi_at_1": sh_ho["phi_at_n_trials"]["1"],
            "holdout_phi_at_2": sh_ho["phi_at_n_trials"]["2"],
            "holdout_phi_at_3": sh_ho["phi_at_n_trials"]["3"],
            "holdout_phi_at_180": sh_ho["phi_at_n_trials"]["180"],
            "retention_difference": retention["difference_net_bps"],
            "holdout_clears_1_96": holds,
        },
        "caveats": caveats,
        "not_measured_rule": "None wherever a statistic cannot be computed; never 0",
        "not_measured": [k for k, v in sh_ho["phi_at_n_trials"].items() if v is None],
        "day_cache": {"used": cache_used, "path": args.cache_file or None,
                      "content": "this tool's own pickle of compression_break.load_days output"},
        "elapsed_seconds": round(time.time() - t_start, 1),
    }

    print("")
    print("IN-SAMPLE  1995-2010: COMP %6d net %+7.3f t %6s | UNCOMP %6d net %+7.3f t %6s | "
          "diff %+7.3f t %6s"
          % (is_c["n"], is_c["mean_bps"], _fmt(is_c["t_stat"]),
             is_u["n"], is_u["mean_bps"], _fmt(is_u["t_stat"]),
             is_d.get("mean_net_diff_bps") or 0.0, _fmt(is_d.get("t_net"))))
    print("HOLDOUT    2011-2026: COMP %6d net %+7.3f t %6s | UNCOMP %6d net %+7.3f t %6s | "
          "diff %+7.3f t %6s"
          % (ho_c["n"], ho_c["mean_bps"], _fmt(ho_c["t_stat"]),
             ho_u["n"], ho_u["mean_bps"], _fmt(ho_u["t_stat"]),
             ho_d.get("mean_net_diff_bps") or 0.0, _fmt(ho_d.get("t_net"))))
    print("HOLDOUT difference Sharpe %s (per year, T = %d); Phi 1/2/3/180 = %s / %s / %s / %s"
          % (_fmt(sh_ho["sharpe"], 4), sh_ho["T"],
             _fmt(sh_ho["phi_at_n_trials"]["1"], 6), _fmt(sh_ho["phi_at_n_trials"]["2"], 6),
             _fmt(sh_ho["phi_at_n_trials"]["3"], 6), _fmt(sh_ho["phi_at_n_trials"]["180"], 6)))
    print("VERDICT: %s" % verdict_kind)

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(args.out, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)
        print("wrote", args.out)
    return 0


def _fmt(v: Optional[float], places: int = 3) -> str:
    return "NOT MEASURED" if v is None else ("%+.*f" % (places, v))


if __name__ == "__main__":
    sys.exit(main())
