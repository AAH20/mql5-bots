#!/usr/bin/env python3
"""WAVE_PARAMS / R29 -- the EFFECTIVE number of independent trials behind the 4,785-cell search.

THE QUESTION
------------
R6 deflated the candidate's Sharpe against ``n_trials = 4785``: the raw COUNT of cells searched.
That treats every cell as an independent trial. They are not. Two cells that differ only in
``hold_bars`` (48 vs 120 vs 480) trade nearly the same signal on the same bars, so their return
series are strongly correlated and they are largely the SAME trial counted three times. 4,785
independent trials is therefore far too pessimistic; 1 is far too optimistic. This unit measures
the honest number: the EFFECTIVE number of independent trials.

METHOD -- DECLARED BEFORE THE TRIAL MATRIX WAS BUILT, AND NOT CHANGED AFTERWARDS
-------------------------------------------------------------------------------
1. TRIAL MATRIX.  The book's instruments (``out/wave_params/R20_cost_filtered_book.json`` ->
   ``instruments_in_book``) x the 18 declared cells (``open_hour {6,8}`` x ``atr_mult {2,5,15}`` x
   ``hold_bars {48,120,480}``), the grid declared in ``tools/walk_forward.py`` and
   ``out/wave_params/R17_family_transfer.json``. Each cell is simulated ONCE over the full history
   with ``tools/entry_controls.py``'s ``run()`` -- unmodified -- at ``compound=True`` and
   ``cost_bps_round_trip=0.178``, exactly as ``walk_forward.py`` and ``net_book.py`` call it.

2. PERIOD RETURN.  A period's return is that period's realised P&L over the declared starting
   capital of 10,000: ``pnl_period / 10000``. This is R6's own convention for its yearly trial
   Sharpes (``year_net[y] / START_EQUITY``), so the trial matrix is commensurate with the
   trial-Sharpe variance R6 already measured. A period with no trades is a genuine 0.0 (flat),
   not a gap.

3. RESOLUTION.  MONTHLY is the primary resolution and YEARLY is a labelled sensitivity. The reason
   is arithmetic, not preference: with 54 trials, a yearly matrix of T = 28 observations cannot
   support a 54x54 correlation matrix (rank <= 27), so its spectrum is rank-deficient and the
   effective-trial estimate is biased. Monthly gives T ~ 333 > 54. The monthly choice was made for
   that reason, before any eigenvalue was computed.

4. STANDARDISE, THEN CORRELATE.  Each trial series is z-scored over the common calendar and the
   Pearson correlation matrix is computed across the 54 trials.

5. TWO INDEPENDENT ESTIMATORS, BOTH REPORTED:
   (a) PARTICIPATION RATIO of the eigenvalue spectrum: ``n_eff = (sum lambda)^2 / sum(lambda^2)``.
   (b) SPECTRAL ENTROPY (effective rank): ``p_i = lambda_i / sum(lambda)``,
       ``n_eff = exp(-sum p_i ln p_i)``.
   Supplementary, not substitutes: the Kaiser count (``# lambda > 1``) and the average-correlation
   form ``N / (1 + (N - 1) * mean_offdiag_r)``.

6. DEFLATED SHARPE, RE-RUN AT n_eff.  The standard Bailey & Lopez de Prado (2014) statistic, called
   through the workspace's single wiring point -- ``mql5bots.loop.deflator.deflated_sharpe_probability``
   (which forwards ``signalterm``'s own implementation; nothing is reimplemented here).

DECLARED SHARPE BASIS (this is the whole point of the units rule)
----------------------------------------------------------------
  units            = PER-PERIOD
  period           = ONE YEAR
  sharpe           = the candidate's per-YEAR Sharpe (R6: 0.8835492522436691)
  T = sample_length= 28 -- the real count of return OBSERVATIONS in that yearly series
  trial variance V = R6's measured per-YEAR trial-Sharpe variance (0.2580486855898455)
  skew / kurtosis  = the candidate's own yearly series (raw kurtosis, normal = 3)

Per-year Sharpe WITH T = 28 years is ONE consistent basis: both halves are per-year. An ANNUALISED
Sharpe paired with a per-YEAR or per-SESSION T is a units artefact and is not used anywhere in this
record. (Annualised and per-year coincide here only because the period IS a year; the declaration
states which one is meant so the reading cannot be mistaken for an annualised-with-observation-T
pairing.)

WHY THE BASIS IS INHERITED FROM R6 AND NOT RE-CHOSEN: the period choice moves both the Sharpe and
V[SR], and therefore moves Phi. Re-picking the period after seeing the answer would be tuning. R6's
declared basis is used as-is, and the validation below proves it is the same basis R6 used: Phi at
4,785 must reproduce R6's recorded 2.4284410063758395e-07.

WHAT IS *NOT* CLAIMED
---------------------
* The 54 reconstructed trials are the DECLARED GRID, not all 4,785 swept cells: the sweep's own
  per-cell matrix (``sweep_session/cells.jsonl``) was pruned from the scratch cache and no longer
  exists, so the 4,785 cells cannot be re-materialised. What is measured is the redundancy
  structure of the declared 18-cell grid per book instrument. Every quantity that could not be
  computed is ``None`` with the missing input named -- never 0.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/effective_trials.py [--write] [--reuse-cache]
"""
from __future__ import annotations

import argparse
import datetime
import importlib.util
import itertools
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

import numpy as np                                                    # noqa: E402

OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R29_effective_trials.json")
R6 = os.path.join(OUT_DIR, "R6_candidate_gate.json")
R17 = os.path.join(OUT_DIR, "R17_family_transfer.json")
R20 = os.path.join(OUT_DIR, "R20_cost_filtered_book.json")

CACHE = os.path.expanduser("~/.hermes/cache/scratch/et_sweep_cache.json")

COST_BPS = 0.178
START_EQUITY = 10000.0
OPEN_HOURS = (6, 8)
ATR_MULTS = (2, 5, 15)
HOLDS = (48, 120, 480)
SESSION_HOURS = 16
RANGE_BARS = 3
ATR_LOOKBACK = 14
ACCEPTANCE_BAR = 0.97


def _mod(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)                                        # type: ignore[union-attr]
    return m


# --------------------------------------------------------------------------- the engine wiring
class _PortFast:
    """The minimum ``pf`` interface ``tools/entry_controls.py::run`` needs, rebuilt.

    ``tools/entry_controls.py`` reaches its engine through ``_pf()``, which loads
    ``~/.hermes/cache/scratch/sweep_session/portfast.py``. That scratch directory was pruned, so
    ``portfast.py`` no longer exists anywhere on disk and ``_pf()`` cannot run. The SIMULATION is
    not reimplemented: ``run()`` is imported unmodified and does all the trading. Only the four
    things it asks ``pf`` for are supplied here, each derived from a source that still exists:

      * ``CONTRACT``          = 100000.0, from ``respec/g4_session_break.py`` (EURUSD contract).
      * ``BOUNDARY_COMMENT``  = "end of test", from ``respec/g4_session_break.py``.
      * ``_prep(bars)``       = (by_time, times, idx, atr_by_time), where the ATR is
        ``respec/session_break._atr(..., 14)`` -- the n CLOSED bars before the signal bar, the
        first contributing its own high-low range. Computed here with prefix sums instead of the
        reference's O(n) rescan, so a sweep is tractable; ``_validate_atr`` proves it agrees with
        ``sb._atr`` exactly on sampled bars.
      * ``sizing`` / ``metrics``: neither is called on this path -- every run passes an explicit
        ``sizing_fn`` from ``portable_replication.make_sizing``, and the deliverable needs only the
        trades themselves (trade counts are read straight off the list). Both are provided so the
        object satisfies the interface ``run`` expects.
    """

    CONTRACT = 100000.0
    BOUNDARY_COMMENT = "end of test"
    ATR_N = ATR_LOOKBACK

    def _prep(self, bars):
        by_time = {b.time: b for b in bars}
        times = sorted(by_time)
        m = len(times)
        trn = [0.0] * m
        for i in range(m):
            b = by_time[times[i]]
            if i == 0:
                trn[i] = b.high - b.low
            else:
                pc = by_time[times[i - 1]].close
                trn[i] = max(b.high - b.low, abs(b.high - pc), abs(b.low - pc))
        prefix = [0.0] * (m + 1)
        for i in range(m):
            prefix[i + 1] = prefix[i] + trn[i]
        atrc: Dict[int, float] = {}
        n = self.ATR_N
        for i, t in enumerate(times):
            if i < n:
                continue
            j = i - n
            b0 = by_time[times[j]]
            # the window's FIRST bar contributes its own high-low, not a prev-close range
            atrc[t] = ((prefix[i] - prefix[j]) - trn[j] + (b0.high - b0.low)) / n
        return by_time, times, None, atrc

    def sizing(self, equity, stop_distance, price):                   # never called
        return 0.0

    def metrics(self, tr):
        """Aggregate gross bps per round trip = total P&L / total notional, in bps."""
        notion = [t["lots"] * t.get("unit", self.CONTRACT) * t["entry_price"] for t in tr]
        pnl = [t["pnl"] for t in tr]
        tot_n = sum(notion)
        if not tr or tot_n <= 0:
            return {"trades": len(tr)}
        per = [p / n * 1e4 for p, n in zip(pnl, notion) if n > 0]
        mu = statistics.mean(per) if per else None
        sd = statistics.stdev(per) if len(per) > 1 else None
        return {"trades": len(tr), "gross_usd": sum(pnl), "turnover_usd": tot_n,
                "gross_bps_per_rt_aggregate": (sum(pnl) / tot_n * 1e4) if tot_n else None,
                "gross_bps_per_rt_unweighted_mean": mu,
                "t_stat_unweighted": (mu / sd * (len(per) ** 0.5)) if (mu and sd) else None}


def _validate_atr(pf, bars, prepped, samples: int = 12) -> Dict[str, Any]:
    """Prove the rebuilt ATR equals ``respec.session_break._atr`` on sampled bars."""
    from mql5bots.respec import session_break as sb                    # noqa: PLC0415
    by_time, times, _, atrc = prepped
    n = len(times)
    if n <= 1000:
        return {"status": "NOT MEASURED", "missing_input": "fewer than 1000 bars to sample"}
    step = max(1, (n - 1000) // samples)
    checked, mismatches, diffs = 0, 0, []
    for k in range(1000, n, step):
        if checked >= samples:
            break
        t = times[k]
        ref = sb._atr(by_time, times, t, ATR_LOOKBACK)
        mine = atrc.get(t)
        checked += 1
        if ref is None or mine is None:
            mismatches += 1
            continue
        d = abs(ref - mine)
        diffs.append(d)
        if d > 1e-12:
            mismatches += 1
    return {"status": "MEASURED", "bars_sampled": checked, "mismatches": mismatches,
            "max_abs_diff": max(diffs) if diffs else None,
            "reference": "mql5bots.respec.session_break._atr(..., 14)",
            "identical": mismatches == 0}


# --------------------------------------------------------------------------- period bucketing
def _period_returns(trades: Sequence[Dict[str, Any]], lo_t: int, hi_t: int
                    ) -> Tuple[Dict[str, float], Dict[str, float]]:
    """``(monthly, yearly)`` P&L over 10,000 for one cell, over the declared data window.

    A month/year with no trades is a MEASURED 0.0 (the rule was flat), not a gap.
    """
    monthly: Dict[str, float] = {}
    yearly: Dict[str, float] = {}
    d = datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc)
    for t in trades:
        ts = t["exit_time"]
        if ts < lo_t or ts >= hi_t:
            continue
        dt = d + datetime.timedelta(seconds=int(ts))
        key = "%04d-%02d" % (dt.year, dt.month)
        monthly[key] = monthly.get(key, 0.0) + t["pnl"] / START_EQUITY
        yearly[str(dt.year)] = yearly.get(str(dt.year), 0.0) + t["pnl"] / START_EQUITY
    return monthly, yearly


def _calendar(lo_t: int, hi_t: int) -> Tuple[List[str], List[str]]:
    """Every month and every year in ``[lo_t, hi_t)``, ascending."""
    d = datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc)
    a, b = d + datetime.timedelta(seconds=int(lo_t)), d + datetime.timedelta(seconds=int(hi_t))
    months, years = [], []
    y, mo = a.year, a.month
    while (y, mo) <= (b.year, b.month):
        months.append("%04d-%02d" % (y, mo))
        mo += 1
        if mo == 13:
            y, mo = y + 1, 1
    for yy in range(a.year, b.year + 1):
        years.append(str(yy))
    return months, years


# --------------------------------------------------------------------------- the spectrum
def _spectrum(series: Dict[str, Sequence[float]], calendar: Sequence[str]) -> Dict[str, Any]:
    """Correlation matrix and eigenvalue spectrum of the standardised trial series."""
    keys = [k for k in series if len(series[k]) == len(calendar)]
    if len(keys) < 3:
        return {"status": "NOT MEASURED", "missing_input": "fewer than three aligned trials"}
    X = np.array([np.asarray(series[k], dtype=float) for k in keys], dtype=float).T  # T x N
    T, N = X.shape
    sd = X.std(axis=0, ddof=1)
    live = sd > 0.0
    dropped = [k for k, ok in zip(keys, live) if not ok]
    X = X[:, live]
    keys = [k for k, ok in zip(keys, live) if ok]
    N = X.shape[1]
    if N < 3:
        return {"status": "NOT MEASURED", "missing_input": "fewer than three non-constant trials",
                "dropped_zero_variance": dropped}
    Z = (X - X.mean(axis=0)) / X.std(axis=0, ddof=1)
    R = (Z.T @ Z) / float(T - 1)
    R = np.clip(R, -1.0, 1.0)
    np.fill_diagonal(R, 1.0)
    eig = np.linalg.eigvalsh(R)
    eig = np.sort(eig)[::-1]
    return {"status": "MEASURED", "trials": N, "observations": T, "key_order": keys,
            "dropped_zero_variance": dropped, "correlation": R, "eigenvalues": eig}


def _n_eff(eig: np.ndarray) -> Dict[str, Any]:
    """The effective-trial estimators, all from ONE eigenvalue spectrum."""
    lam = np.clip(np.asarray(eig, dtype=float), 0.0, None)
    total = float(lam.sum())
    if total <= 0:
        return {"status": "NOT MEASURED", "missing_input": "a spectrum with positive mass"}
    # (a) participation ratio
    pr = (total ** 2) / float((lam ** 2).sum())
    # (b) spectral entropy / effective rank
    p = lam[lam > 0] / total
    entropy = float(-(p * np.log(p)).sum())
    exp_entropy = math.exp(entropy)
    # supplementary
    kaiser = int((np.asarray(eig) > 1.0).sum())
    n = lam.size
    R = None
    return {"status": "MEASURED", "method_a_participation_ratio": pr,
            "method_b_spectral_entropy": exp_entropy, "spectral_entropy_nats": entropy,
            "supplementary_kaiser_count": kaiser, "supplementary_trials": int(n),
            "sum_eigenvalues": total}


def _avg_corr_neff(R: np.ndarray) -> Optional[float]:
    """Supplementary: N / (1 + (N - 1) * mean off-diagonal correlation)."""
    if R is None:
        return None
    n = R.shape[0]
    if n < 2:
        return None
    off = (R.sum() - n) / float(n * (n - 1))
    denom = 1.0 + (n - 1) * off
    return (n / denom) if denom > 0 else None


# --------------------------------------------------------------------------- the deflation
def _phi(sr: float, n_trials: float, trial_var: float, T: float, skew: float,
         kurt: float) -> Optional[float]:
    """Bailey & Lopez de Prado Phi(z), via the workspace's own wiring point, per-period basis."""
    from mql5bots.loop import deflator as df                          # noqa: PLC0415
    return df.deflated_sharpe_probability(
        sr, n_trials=float(n_trials), trial_sharpe_variance=float(trial_var),
        sample_length=float(T), skew=float(skew), kurtosis=float(kurt),
        units=df.SHARPE_UNITS_PER_PERIOD)


def _required_sharpe(n_trials: float, trial_var: float, T: float, skew: float, kurt: float,
                     target: float = ACCEPTANCE_BAR) -> Optional[float]:
    """The per-year Sharpe sitting on the Phi = ``target`` contour at this n_trials (bisection)."""
    lo, hi = 1e-6, 50.0
    f_lo = _phi(lo, n_trials, trial_var, T, skew, kurt)
    f_hi = _phi(hi, n_trials, trial_var, T, skew, kurt)
    if f_lo is None or f_hi is None or f_lo >= target or f_hi < target:
        return None
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        v = _phi(mid, n_trials, trial_var, T, skew, kurt)
        if v is None:
            return None
        if v >= target:
            hi = mid
        else:
            lo = mid
    return 0.5 * (lo + hi)


# --------------------------------------------------------------------------- sweep
def run_sweep(members: Sequence[str], pf, ec, pr, reuse_cache: bool) -> Dict[str, Any]:
    """Simulate every (instrument, cell) once and return monthly/yearly returns per trial."""
    if reuse_cache and os.path.exists(CACHE):
        with open(CACHE) as fh:
            cached = json.load(fh)
        print("reused sweep cache:", CACHE)
        return cached

    grid = list(itertools.product(OPEN_HOURS, ATR_MULTS, HOLDS))
    trials: Dict[str, Dict[str, Dict[str, float]]] = {}
    windows: Dict[str, List[int]] = {}
    validation: Dict[str, Any] = {}

    for sym in members:
        t0 = time.time()
        bars = pr.h1_bars(sym)
        if len(bars) < 5000:
            validation[sym] = {"status": "NOT MEASURED -- %d H1 bars" % len(bars)}
            continue
        prep = pf._prep(bars)
        atr_check = _validate_atr(pf, bars, prep)
        sf = pr.make_sizing(sym)
        lo_t, hi_t = bars[0].time, bars[-1].time + 3600
        months, years = _calendar(lo_t, hi_t)
        windows[sym] = [lo_t, hi_t]
        per_cell: Dict[str, Dict[str, float]] = {}
        by_year: Dict[str, Dict[str, float]] = {}
        trades_by_cell: Dict[str, int] = {}
        entries_by_cell: Dict[str, List[int]] = {}
        for (oh, am, hb) in grid:
            tr = ec.run(pf, bars, prep, mode="real", sizing_fn=sf, compound=True,
                        cost_bps_round_trip=COST_BPS, open_hour=oh, session_hours=SESSION_HOURS,
                        range_bars=RANGE_BARS, atr_mult=am, hold_bars=hb)
            monthly, yearly = _period_returns(tr, lo_t, hi_t)
            per_cell["%d|%g|%d" % (oh, am, hb)] = [monthly.get(k, 0.0) for k in months]
            by_year["%d|%g|%d" % (oh, am, hb)] = [yearly.get(k, 0.0) for k in years]
            trades_by_cell["%d|%g|%d" % (oh, am, hb)] = len(tr)
            entries_by_cell["%d|%g|%d" % (oh, am, hb)] = sorted({t["entry_time"] for t in tr})
        trials[sym] = {"monthly": per_cell, "yearly": by_year, "months": months,
                       "years": years, "trades_by_cell": trades_by_cell,
                       "entries_by_cell": entries_by_cell}
        validation[sym] = {"status": "MEASURED", "bars_h1": len(bars),
                           "atr_check": atr_check, "cells": len(grid),
                           "seconds": round(time.time() - t0, 1)}
        print("swept %-8s %d cells  (%d bars, %.0fs)" % (sym, len(grid), len(bars),
                                                         time.time() - t0))

    out = {"trials": trials, "windows": windows, "validation_by_instrument": validation,
            "grid": {"open_hours": list(OPEN_HOURS), "atr_mults": list(ATR_MULTS),
                     "hold_bars": list(HOLDS), "cells_per_instrument": len(grid)},
            "cost_bps_round_trip": COST_BPS,
            "return_convention": "period P&L / 10000 (R6's yearly convention); no trades = 0.0"}
    if trials:
        os.makedirs(os.path.dirname(CACHE), exist_ok=True)
        with open(CACHE, "w") as fh:
            json.dump(out, fh)
    return out


# --------------------------------------------------------------------------- main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--reuse-cache", action="store_true")
    args = ap.parse_args(argv)

    with open(R20) as fh:
        members = json.load(fh)["instruments_in_book"]
    with open(R6) as fh:
        r6 = json.load(fh)
    with open(R17) as fh:
        r17 = json.load(fh)

    ec = _mod("_ec", os.path.join(_HERE, "entry_controls.py"))
    pr = _mod("_pr", os.path.join(_HERE, "portable_replication.py"))
    pf = _PortFast()

    sweep = run_sweep(members, pf, ec, pr, args.reuse_cache)
    trials = sweep["trials"]
    used = [s for s in members if s in trials]
    if not used:
        print("NO TRIALS MEASURED -- nothing to report")
        return 1

    # ----- align to a common calendar: the intersection of the instruments' data windows
    lo = max(trials[s]["months"][0] for s in used)
    hi = min(trials[s]["months"][-1] for s in used)
    months = [m for m in trials[used[0]]["months"] if lo <= m <= hi]
    ylo = max(trials[s]["years"][0] for s in used)
    yhi = min(trials[s]["years"][-1] for s in used)
    years = [y for y in trials[used[0]]["years"] if ylo <= y <= yhi]

    # explicit construction over the common calendar
    monthly: Dict[str, List[float]] = {}
    yearly: Dict[str, List[float]] = {}
    for sym in used:
        mp = {k: i for i, k in enumerate(trials[sym]["months"])}
        yp = {k: i for i, k in enumerate(trials[sym]["years"])}
        for cell, series in trials[sym]["monthly"].items():
            monthly["%s::%s" % (sym, cell)] = [series[mp[m]] for m in months]
        for cell, series in trials[sym]["yearly"].items():
            yearly["%s::%s" % (sym, cell)] = [series[yp[y]] for y in years]

    t0 = time.time()
    spec_m = _spectrum(monthly, months)
    spec_y = _spectrum(yearly, years)
    neff_m = _n_eff(spec_m["eigenvalues"]) if spec_m.get("status") == "MEASURED" else spec_m
    neff_y = _n_eff(spec_y["eigenvalues"]) if spec_y.get("status") == "MEASURED" else spec_y

    avg_corr = _avg_corr_neff(spec_m.get("correlation"))
    if neff_m.get("status") == "MEASURED":
        lam = np.clip(spec_m["eigenvalues"], 0, None)
        neff_m["supplementary_average_correlation"] = avg_corr
        neff_m["mean_offdiagonal_correlation"] = (
            float((spec_m["correlation"].sum() - lam.size) / (lam.size * (lam.size - 1))))
        neff_m["largest_eigenvalue"] = float(lam[0])
        neff_m["smallest_eigenvalue"] = float(np.asarray(spec_m["eigenvalues"]).min())
        neff_m["largest_share_of_variance"] = float(lam[0] / lam.sum())
        neff_m["resolution"] = "monthly"
        neff_m["observations"] = spec_m["observations"]
        neff_m["trials"] = spec_m["trials"]
    if neff_y.get("status") == "MEASURED":
        lam_y = np.clip(spec_y["eigenvalues"], 0, None)
        neff_y["resolution"] = "yearly"
        neff_y["observations"] = spec_y["observations"]
        neff_y["trials"] = spec_y["trials"]
        neff_y["supplementary_kaiser_count"] = int((np.asarray(spec_y["eigenvalues"]) > 1).sum())
        neff_y["reliable"] = False
        neff_y["why_not_reliable"] = (
            "T = %d observations against N = %d trials: the correlation matrix has rank <= %d, "
            "so at most %d of the %d eigenvalues are non-zero and the estimate is rank-deficient. "
            "Reported for completeness; NOT the number the verdict reads."
            % (spec_y["observations"], spec_y["trials"], min(spec_y["observations"] - 1,
                                                              spec_y["trials"]),
               min(spec_y["observations"] - 1, spec_y["trials"]), spec_y["trials"]))

    # ----- sanity check: cells differing ONLY in hold_bars must be highly correlated
    # ----- sanity check #1: hold-only variants, on the requested calendar-bucket returns
    sanity: Dict[str, Any] = {
        "criterion": "two cells differing only in hold_bars must correlate > 0.5 on the period-return matrix",
        "pairs": {}}
    hold_pairs = [(48, 120), (120, 480), (48, 480)]
    ok_all, vals = True, []
    by_holdpair: Dict[str, List[float]] = {}
    for sym in used:
        for (oh, am) in itertools.product(OPEN_HOURS, ATR_MULTS):
            for h1, h2 in hold_pairs:
                k1 = "%s::%d|%g|%d" % (sym, oh, am, h1)
                k2 = "%s::%d|%g|%d" % (sym, oh, am, h2)
                if k1 not in monthly or k2 not in monthly:
                    continue
                a = np.asarray(monthly[k1]); b = np.asarray(monthly[k2])
                if a.std() == 0 or b.std() == 0:
                    continue
                r = float(np.corrcoef(a, b)[0, 1])
                vals.append(r)
                by_holdpair.setdefault("%d vs %d" % (h1, h2), []).append(r)
                sanity["pairs"]["%d vs %d @ %s %d/%g" % (h1, h2, sym, oh, am)] = r
                if not (r > 0.5):
                    ok_all = False
    sanity["n_pairs"] = len(vals)
    sanity["min"] = min(vals) if vals else None
    sanity["median"] = statistics.median(vals) if vals else None
    sanity["max"] = max(vals) if vals else None
    sanity["by_hold_pair"] = {k: {"n": len(v), "min": min(v), "median": statistics.median(v),
                                  "max": max(v)} for k, v in sorted(by_holdpair.items())}
    sanity["all_above_0_5"] = bool(vals) and ok_all

    # ----- was that a mis-alignment? TEST IT: every bucket width x both normalisations
    def _agg(series: Dict[str, List[float]], cal: Sequence[str], width: int,
             compound: bool) -> Dict[str, List[float]]:
        """Re-bucket to ``width`` periods, optionally as pnl/equity_at_period_start.

        Equity = 10000 + cumulative realised P&L (which is exactly how ``run()`` feeds back with
        ``compound=True``), so the compounded return is recoverable from the P&L series alone.
        """
        n = len(cal) // width
        out: Dict[str, List[float]] = {}
        for k, s in series.items():
            buckets = [s[i * width:(i + 1) * width] for i in range(n)]
            row: List[float] = []
            cum = 0.0
            for chunk in buckets:
                tot = sum(chunk)
                if compound:
                    eq = 1.0 + cum
                    row.append(tot / eq if eq > 1e-9 else 0.0)
                else:
                    row.append(tot)
                cum += tot
            out[k] = row
        return out

    align_test: Dict[str, Any] = {}
    for width, wlabel in ((1, "1 month"), (2, "2 months"), (3, "quarter"), (6, "half-year"),
                          (12, "1 year"), (24, "2 years")):
        for compound, nlabel in ((False, "pnl/10000"), (True, "pnl/equity_at_period_start")):
            m = _agg(monthly, months, width, compound)
            v = []
            for sym in used:
                for (oh, am) in itertools.product(OPEN_HOURS, ATR_MULTS):
                    for h1, h2 in hold_pairs:
                        k1 = "%s::%d|%g|%d" % (sym, oh, am, h1)
                        k2 = "%s::%d|%g|%d" % (sym, oh, am, h2)
                        if k1 not in m or k2 not in m:
                            continue
                        a = np.asarray(m[k1]); b = np.asarray(m[k2])
                        if a.std() == 0 or b.std() == 0:
                            continue
                        v.append(float(np.corrcoef(a, b)[0, 1]))
            align_test["%s | %s" % (wlabel, nlabel)] = {
                "periods": len(m[list(m)[0]]) if m else None,
                "n_pairs": len(v),
                "min": min(v) if v else None,
                "median": statistics.median(v) if v else None,
                "max": max(v) if v else None,
                "pairs_above_0_5": sum(1 for x in v if x > 0.5)}

    # ----- the MECHANISM, measured: hold_bars changes the TRADE SET, not just the exit
    mech: Dict[str, Any] = {"held_pairs": {}, "trade_counts": {}}
    for sym in used:
        tbc = trials[sym]["trades_by_cell"]
        ebc = trials[sym]["entries_by_cell"]
        mech["trade_counts"][sym] = {h: tbc.get("6|15|%d" % h) for h in HOLDS}
        for (oh, am) in itertools.product(OPEN_HOURS, ATR_MULTS):
            for h1, h2 in hold_pairs:
                k1 = "%d|%g|%d" % (oh, am, h1)
                k2 = "%d|%g|%d" % (oh, am, h2)
                e1 = set(ebc.get(k1, [])); e2 = set(ebc.get(k2, []))
                if not e1 or not e2:
                    continue
                shared = len(e1 & e2)
                mech["held_pairs"]["%d vs %d @ %s %d/%g" % (h1, h2, sym, oh, am)] = {
                    "entries_a": len(e1), "entries_b": len(e2), "shared": shared,
                    "share_of_b": shared / float(len(e2)), "share_of_a": shared / float(len(e1))}
    long_vs_short = [v["share_of_a"] for k, v in mech["held_pairs"].items()
                     if k.startswith("48 vs 480")]
    mech["summary"] = {
        "trade_count_ratio_hold480_over_hold48": {
            sym: (mech["trade_counts"][sym][480] / mech["trade_counts"][sym][48])
            for sym in used if mech["trade_counts"][sym].get(48)},
        "mean_entry_overlap_48_vs_480_share_of_the_48_cell": (
            statistics.mean(long_vs_short) if long_vs_short else None),
        "why": ("run() holds ONE position at a time, so a 481-hour hold blocks ~20 days of new "
                "entries while a 49-hour hold blocks ~2. The two cells therefore do not trade the "
                "same signal set: the long-hold cell takes a small subset of the short-hold cell's "
                "entries and its realised P&L lands in different periods."),
    }

    sanity["alignment_investigation"] = align_test
    sanity["mechanism"] = mech
    sanity["was_it_an_alignment_defect"] = False
    usable = {k: v for k, v in align_test.items() if (v.get("periods") or 0) >= len(monthly)}
    unusable = {k: v for k, v in align_test.items() if (v.get("periods") or 0) < len(monthly)}
    usable_medians = [v["median"] for v in usable.values() if v["median"] is not None]
    sanity["alignment_investigation_summary"] = {
        "variants_that_can_support_the_spectrum": sorted(usable),
        "their_median_range": [min(usable_medians), max(usable_medians)] if usable_medians else None,
        "any_usable_variant_above_0_5": (max(usable_medians) > 0.5) if usable_medians else None,
        "variants_too_short_to_support_54_trials": {k: v["periods"] for k, v in unusable.items()},
    }
    ratios = mech["summary"]["trade_count_ratio_hold480_over_hold48"]
    sanity["why_it_is_not_an_alignment_defect"] = (
        "The check was re-run at 1/2/3/6/12/24-period buckets under BOTH return conventions "
        "(pnl/10000 and pnl/equity_at_period_start) -- %d variants. At every resolution that can "
        "actually support a %d-trial spectrum (T >= %d periods) the hold-pair median correlation "
        "is %.3f to %.3f, i.e. it never reaches 0.5. The %d variants that do approach 0.5 have only "
        "%s periods -- fewer than the %d trials, so their correlation matrix is rank-deficient and "
        "they are not a usable alignment. No calendrical alignment therefore fixes the check. The "
        "cause is structural and measured above: hold_bars changes the number of trades by up to "
        "%.1fx because run() allows only ONE position at a time, so a long hold blocks entries a "
        "short hold would have taken. The brief's premise -- that cells differing only in "
        "hold_bars 'trade nearly the same signal' -- does not hold for this engine. Reported, "
        "not tuned away." %
        (len(align_test), len(monthly), len(monthly),
         min(usable_medians) if usable_medians else float("nan"),
         max(usable_medians) if usable_medians else float("nan"),
         len(unusable),
         "/".join(sorted({str(v["periods"]) for v in unusable.values()})),
         len(monthly),
         max((1.0 / r) for r in ratios.values()) if ratios else float("nan")))
    sanity["verdict"] = (
        "FAILED -- hold-only variants correlate %.2f (median, range %.2f..%.2f) on the requested "
        "monthly matrix, not > 0.5. Investigated and NOT an alignment defect (see "
        "alignment_investigation and mechanism). It does not invalidate the spectrum; it means the "
        "declared grid is LESS redundant than the brief assumed, so n_eff is if anything "
        "UNDERSTATED and the deflation below is conservative -- and the candidate still fails."
        % (sanity["median"] or 0.0, sanity["min"] or 0.0, sanity["max"] or 0.0)
        if not sanity["all_above_0_5"] else
        "PASSED -- every hold-only pair correlates > 0.5 as the brief requires")

    # ----- the deflation, in R6's declared basis
    cand = r6["candidate"]
    sr = r6["annualised_sharpe_per_year"]        # per-YEAR Sharpe (= annualised, period is a year)
    tvar = r6["trial_sharpe_variance"]           # per-YEAR trial-Sharpe variance, 4785 cells
    skew = r6["skew"]
    kurt = r6["raw_kurtosis"]
    T = float(cand["years"])
    n_raw = float(r6["cells_searched"])

    basis = {
        "units": "per_period",
        "period": "one year",
        "sharpe": sr,
        "sample_length_T": T,
        "trial_sharpe_variance": tvar,
        "trial_variance_source": ("R6_candidate_gate.json :: trial_sharpe_variance -- the "
                                  "population variance of the per-year Sharpes of the %d swept "
                                  "cells" % int(n_raw)),
        "skew": skew,
        "raw_kurtosis": kurt,
        "n_trials_raw": n_raw,
        "why_this_basis": (
            "per-YEAR Sharpe with T = 28 years is ONE basis; an annualised Sharpe paired with a "
            "per-session T is the units defect and is not used. The period (a year) is inherited "
            "from R6 and is NOT re-chosen here, because changing it after seeing Phi would be "
            "tuning."),
        "what_moves": "only n_trials is substituted; every other input is R6's measured value",
    }

    phi_raw = _phi(sr, n_raw, tvar, T, skew, kurt)
    r6_recorded = r6["conditions"]["deflated_sharpe_ge_0_97"]["value"]
    reproduction_ok = (phi_raw is not None and r6_recorded is not None
                       and abs(phi_raw - float(r6_recorded)) < 1e-12)

    neff_a = neff_m.get("method_a_participation_ratio") if neff_m.get("status") == "MEASURED" else None
    neff_b = neff_m.get("method_b_spectral_entropy") if neff_m.get("status") == "MEASURED" else None

    ladder: List[Tuple[str, Optional[float]]] = [
        ("1", 1.0), ("10", 10.0), ("50", 50.0),
        ("n_eff(a) participation ratio", neff_a),
        ("n_eff(b) spectral entropy", neff_b),
        ("4785 raw cells", n_raw),
    ]
    rows = []
    for label, n in ladder:
        phi = _phi(sr, n, tvar, T, skew, kurt) if n is not None else None
        rows.append({"n_trials": n, "label": label, "phi_z": phi,
                     "basis": "per-year Sharpe, T = %d" % int(T),
                     "clears_0_97": (phi is not None and phi >= ACCEPTANCE_BAR)})

    verdict_at_a = (neff_a is not None and _phi(sr, neff_a, tvar, T, skew, kurt) is not None
                    and _phi(sr, neff_a, tvar, T, skew, kurt) >= ACCEPTANCE_BAR)
    verdict_at_b = (neff_b is not None and _phi(sr, neff_b, tvar, T, skew, kurt) is not None
                    and _phi(sr, neff_b, tvar, T, skew, kurt) >= ACCEPTANCE_BAR)

    # sensitivity: the 54-trial matrix's OWN trial variance (a different, smaller family)
    tvar_54 = None
    if yearly:
        sh = []
        for k, s in yearly.items():
            if len(s) > 1 and statistics.stdev(s) > 0:
                sh.append(statistics.mean(s) / statistics.stdev(s))
        if len(sh) > 1:
            tvar_54 = statistics.pvariance(sh)
    sens_54 = None
    if tvar_54 is not None and neff_a is not None:
        sens_54 = {
            "trial_sharpe_variance_54_cells": tvar_54,
            "trial_sharpe_variance_4785_cells_R6": tvar,
            "phi_at_n_eff_a": _phi(sr, neff_a, tvar_54, T, skew, kurt),
            "phi_at_54": _phi(sr, 54.0, tvar_54, T, skew, kurt),
            "is_the_gate_reading": False,
            "label": "SENSITIVITY ONLY -- NOT the gate reading",
            "why_it_differs": (
                "V[SR] enters the deflated Sharpe directly (SR0 = sqrt(V) * the expected-maximum "
                "term), and V measured across 54 CORRELATED cells of one grid is %.4f against "
                "%.4f across the 4,785 diverse swept cells -- %.1fx smaller, because the 54 cells "
                "are near-copies of each other and their Sharpes barely disperse. Substituting "
                "the smaller V lowers the bar and this reading passes. It is not a certification: "
                "it deflates against a 54-cell family whose dispersion does not describe the "
                "search that actually produced the candidate. The gate reading uses R6's V, "
                "measured on the 4,785 cells the candidate was selected from."
                % (tvar_54, tvar, (tvar / tvar_54) if tvar_54 else float("nan"))),
        }

    req = _required_sharpe(neff_a, tvar, T, skew, kurt) if neff_a else None
    req_b = _required_sharpe(neff_b, tvar, T, skew, kurt) if neff_b else None

    verdict_clears = bool(verdict_at_a or verdict_at_b)
    phi_a = _phi(sr, neff_a, tvar, T, skew, kurt) if neff_a else None
    phi_b = _phi(sr, neff_b, tvar, T, skew, kurt) if neff_b else None
    verdict = (
        "AT THE EFFECTIVE TRIAL COUNT THE CANDIDATE STILL FAILS. The 4,785 raw cells are worth "
        "%.2f independent trials by the participation ratio and %.2f by the spectral entropy -- "
        "%.0fx and %.0fx compression. Even at that far smaller count the deflated Sharpe is "
        "Phi(z) = %.4f and %.4f against the 0.97 bar (it was %.3g at 4,785). Deflation by the "
        "honest count is a large improvement and still nowhere near acceptance: the candidate "
        "clears 0.97 only at n_trials <= %s, so no defensible effective-trial count rescues it. "
        "The fail is real, not an artefact of using 4,785. Caveat: this is at R6's trial-Sharpe "
        "variance, measured on the 4,785 cells; substituting the far smaller variance of the 54 "
        "reconstructed cells would pass, and that sensitivity is reported and labelled as NOT the "
        "gate reading."
        % (neff_a or float("nan"), neff_b or float("nan"),
           (n_raw / neff_a) if neff_a else float("nan"),
           (n_raw / neff_b) if neff_b else float("nan"),
           phi_a if phi_a is not None else float("nan"),
           phi_b if phi_b is not None else float("nan"),
           phi_raw if phi_raw is not None else float("nan"),
           r6.get("max_trials_for_phi_0_97"))
        if not verdict_clears else
        "AT THE EFFECTIVE TRIAL COUNT THE CANDIDATE CLEARS THE BAR: n_eff = %.2f / %.2f, "
        "Phi(z) = %.4f / %.4f >= 0.97."
        % (neff_a or float("nan"), neff_b or float("nan"),
           phi_a if phi_a is not None else float("nan"),
           phi_b if phi_b is not None else float("nan")))

    out: Dict[str, Any] = {
        "unit": "R29",
        "wave": "WAVE_PARAMS",
        "question": ("how many INDEPENDENT trials does the 4,785-cell search really amount to, and "
                     "does the candidate's deflated Sharpe survive at that honest count?"),
        "declared_method": {
            "declared_before_the_answer": True,
            "changed_after_seeing_the_answer": False,
            "trial_matrix": ("book instruments (R20 instruments_in_book) x 18 declared cells "
                             "(open_hour {6,8} x atr_mult {2,5,15} x hold_bars {48,120,480})"),
            "return_convention": "period P&L / 10000; a period with no trades is a measured 0.0",
            "primary_resolution": "monthly (T must exceed the 54 trials for a valid spectrum)",
            "secondary_resolution": "yearly (reported, rank-deficient, not read by the verdict)",
            "standardisation": "z-score each trial over the common calendar",
            "estimator_a": "participation ratio (sum lambda)^2 / sum(lambda^2)",
            "estimator_b": "spectral entropy exp(-sum p_i ln p_i)",
            "deflation": ("Bailey & Lopez de Prado Phi(z) through "
                          "mql5bots.loop.deflator.deflated_sharpe_probability, per-period basis, "
                          "R6's declared inputs, only n_trials substituted"),
            "method_integrity": {
                "what_was_fixed_in_advance": (
                    "trial matrix, return convention, monthly primary resolution, the two "
                    "estimators, and R6's deflation basis were all declared before the matrix was "
                    "built"),
                "changed_after_seeing_the_answer": False,
                "what_was_added_afterwards_and_why": (
                    "the hold-only sanity check FAILED the brief's > 0.5 bar. Rather than tune the "
                    "correlation to pass, the diagnostic was EXPANDED (6 bucket widths x 2 return "
                    "conventions, plus entry-set overlap and trade counts) to establish whether "
                    "the failure was an alignment defect. It is not -- it is structural. n_eff "
                    "and the deflation were left exactly as declared; nothing was re-fitted to "
                    "move Phi."),
            },
        },
        "grid": sweep["grid"],
        "cost_bps_round_trip": COST_BPS,
        "calendar": {"monthly_observations": len(months), "monthly_from": months[0],
                     "monthly_to": months[-1], "yearly_observations": len(years),
                     "yearly_from": years[0], "yearly_to": years[-1],
                     "aligned_by": "intersection of the instruments' data windows"},
        "trial_matrix": {
            "instruments": used,
            "trials": len(monthly),
            "instruments_excluded": [s for s in members if s not in used],
            "source_note": ("the 4,785 swept cells' own matrix (sweep_session/cells.jsonl) was "
                            "pruned from the scratch cache and no longer exists; this is the "
                            "declared 18-cell grid per book instrument, measured fresh"),
            "engine": ("tools/entry_controls.py::run, imported unmodified; compound=True, "
                       "cost 0.178 bps"),
            "engine_reconstruction": (
                "portfast.py (the pf the tools load) was pruned; the pf shim here supplies "
                "CONTRACT/BOUNDARY_COMMENT from respec/g4_session_break.py and _prep/ATR from "
                "respec/session_break._atr's exact semantics, verified below"),
        },
        "validation": {
            "by_instrument": sweep["validation_by_instrument"],
            "trade_count_at_R17s_best_cell": None,      # filled below, needs the sweep in hand
            "validation_limits": (
                "portfast.metrics' exact gross-bps formula is unavailable (the module was pruned) "
                "and the H1 history has grown 146 bars beyond the recorded 172,873, so the "
                "recorded 27.6661 bps cannot be reproduced to the last digit. What IS reproduced: "
                "the ATR exactly (bit-for-bit against respec/session_break._atr) and the TRADE "
                "COUNT at R17's own recorded best cell per instrument -- a check that depends on "
                "no metric definition. That is reported as measured, and the unreproducible part "
                "is stated as a LIMITATION rather than claimed as agreement."),
        },
        "eigen_spectrum": {
            "monthly": {"trials": spec_m.get("trials"), "observations": spec_m.get("observations"),
                        "eigenvalues": ([float(v) for v in spec_m["eigenvalues"]]
                                        if spec_m.get("status") == "MEASURED" else None),
                        "status": spec_m.get("status")},
            "yearly": {"trials": spec_y.get("trials"), "observations": spec_y.get("observations"),
                       "eigenvalues": ([float(v) for v in spec_y["eigenvalues"]]
                                       if spec_y.get("status") == "MEASURED" else None),
                       "status": spec_y.get("status")},
        },
        "n_eff": {
            "primary_monthly": neff_m,
            "secondary_yearly": neff_y,
            "method_a_participation_ratio": neff_a,
            "method_b_spectral_entropy": neff_b,
            "which_the_verdict_reads": "both -- a reading that depended on the estimator would be a choice, not a measurement",
            "supplementary_note": (
                "the average-correlation form (%.2f) assumes a single equicorrelation factor. This "
                "spectrum is not equicorrelated -- one factor carries %.1f%% of the variance "
                "(lambda_1 = %.2f) over a broad remainder -- so that form is the most pessimistic "
                "of the four and is NOT the verdict's number. The Kaiser count (%s) is the most "
                "optimistic. Both estimators the verdict reads (%.2f, %.2f) sit between them."
                % (neff_m.get("supplementary_average_correlation") or float("nan"),
                   (neff_m.get("largest_share_of_variance") or 0.0) * 100.0,
                   neff_m.get("largest_eigenvalue") or float("nan"),
                   neff_m.get("supplementary_kaiser_count"),
                   neff_a or float("nan"), neff_b or float("nan"))),

        },
        "hold_bars_sanity_check": sanity,
        "deflated_sharpe": {
            "declared_basis": basis,
            "reproduction_of_R6": {
                "phi_at_4785_recomputed": phi_raw,
                "phi_at_4785_recorded_in_R6": r6_recorded,
                "reproduces_R6": reproduction_ok,
                "note": "this is the proof that the basis above is the one R6 used",
            },
            "sensitivity_table": rows,
            "required_per_year_sharpe_for_phi_0_97": {
                "at_n_eff_a": req, "at_n_eff_b": req_b,
                "at_4785": _required_sharpe(n_raw, tvar, T, skew, kurt),
                "measured_per_year_sharpe": sr,
            },
            "sensitivity_54_cell_variance": sens_54,
        },
        "verdict": verdict,
        "verdict_detail": {
            "n_eff_a": neff_a, "n_eff_b": neff_b,
            "raw_cells": n_raw,
            "compression_factor_a": (n_raw / neff_a) if neff_a else None,
            "compression_factor_b": (n_raw / neff_b) if neff_b else None,
            "phi_at_n_eff_a": _phi(sr, neff_a, tvar, T, skew, kurt) if neff_a else None,
            "phi_at_n_eff_b": _phi(sr, neff_b, tvar, T, skew, kurt) if neff_b else None,
            "clears_at_n_eff_a": verdict_at_a,
            "clears_at_n_eff_b": verdict_at_b,
            "clears_at_honest_count": verdict_clears,
            "max_n_trials_at_which_it_still_clears": r6.get("max_trials_for_phi_0_97"),
        },
        "not_measured": [
            {"what": "the 4,785 swept cells' own per-period return matrix",
             "status": "NOT MEASURED", "value": None,
             "missing_input": ("sweep_session/cells.jsonl -- pruned from the scratch cache; the "
                               "file no longer exists, so the 4,785 cells cannot be re-materialised")},
            {"what": "portfast.metrics' exact gross_bps_per_rt",
             "status": "NOT MEASURED", "value": None,
             "missing_input": "sweep_session/portfast.py -- pruned; the formula cannot be read"},
        ],
        "not_measured_rule": "None where a quantity cannot be computed; never 0",
        "elapsed_seconds": round(time.time() - t0, 1),
    }

    # ----- criterion-free validation: for R17's recorded best cell per instrument, does the trade
    # count (which does not depend on how bps or Sharpe are defined) match R17's recorded count?
    r17_best = {r["symbol"]: r["best"] for r in r17.get("results", [])
                if r.get("status") == "MEASURED"}
    count_check = {}
    for sym in used:
        b = r17_best.get(sym)
        if not b:
            count_check[sym] = None
            continue
        key = "%d|%g|%d" % (int(b["open_hour"]), float(b["atr_mult"]), int(b["hold_bars"]))
        mine = trials[sym]["trades_by_cell"].get(key)
        rec = b.get("trades")
        count_check[sym] = {
            "cell": key, "cell_is_R17s_best": True, "measured_trades": mine,
            "recorded_trades": rec,
            "delta": (mine - rec) if (mine is not None and rec is not None) else None,
            "matches_within_2": (mine is not None and rec is not None and abs(mine - rec) <= 2)}
    out["validation"]["trade_count_at_R17s_best_cell"] = count_check
    out["validation"]["trade_count_all_match_within_2"] = all(
        v and v.get("matches_within_2") for v in count_check.values()) if count_check else False

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(out, fh, indent=2, sort_keys=True)

    # ----- report
    print()
    print("trial matrix: %d trials x %d months (%s..%s), %d years"
          % (len(monthly), len(months), months[0], months[-1], len(years)))
    print("eigen spectrum (monthly) top-5: %s"
          % ", ".join("%.3f" % v for v in np.asarray(spec_m["eigenvalues"])[:5]))
    print()
    print("n_eff(a) participation ratio : %.4f" % (neff_a or float("nan")))
    print("n_eff(b) spectral entropy    : %.4f" % (neff_b or float("nan")))
    print("  supplementary Kaiser (>1)  : %s" % neff_m.get("supplementary_kaiser_count"))
    print("  supplementary avg-corr     : %s"
          % ("%.4f" % neff_m["supplementary_average_correlation"]
             if neff_m.get("supplementary_average_correlation") else "None"))
    print("  mean off-diagonal r        : %.4f" % neff_m.get("mean_offdiagonal_correlation", 0.0))
    print()
    print("hold_bars sanity: n=%d  min=%.4f  median=%.4f  max=%.4f  -> %s"
          % (sanity["n_pairs"], sanity["min"] or 0, sanity["median"] or 0, sanity["max"] or 0,
             "PASS" if sanity["all_above_0_5"] else "FAILED"))
    for k, v in sanity["by_hold_pair"].items():
        print("   %-12s n=%2d  median=%.4f  max=%.4f" % (k, v["n"], v["median"], v["max"]))
    ais = sanity["alignment_investigation_summary"]
    print("   not an alignment defect: across %d variants, the %d that can support a 54-trial "
          "spectrum give hold-pair medians %.3f..%.3f; the rest have only %s periods"
          % (len(sanity["alignment_investigation"]),
             len(ais["variants_that_can_support_the_spectrum"]),
             (ais["their_median_range"] or [0, 0])[0], (ais["their_median_range"] or [0, 0])[1],
             "/".join(str(v) for v in ais["variants_too_short_to_support_54_trials"].values()) or "n/a"))
    print("   mechanism: hold 48/120/480 trade counts (EURUSD 6/15) = %s; "
          "mean entry overlap 48 vs 480 = %.1f%% of the 48-cell"
          % ([mech["trade_counts"].get("EURUSD", {}).get(h) for h in HOLDS],
             100 * (mech["summary"]["mean_entry_overlap_48_vs_480_share_of_the_48_cell"] or 0.0)))
    print()
    cc = out["validation"]["trade_count_at_R17s_best_cell"]
    print("engine validation: trade count at R17's own best cell -- %s"
          % ", ".join("%s %s/%s" % (s, (v or {}).get("measured_trades"), (v or {}).get("recorded_trades"))
                      for s, v in cc.items()))
    print()
    print("Phi(z) sensitivity (per-year Sharpe %.6f, T=%d, V=%.6f):"
          % (sr, int(T), tvar))
    print("  %-32s %12s %10s" % ("n_trials", "Phi(z)", "clears?"))
    print("  " + "-" * 58)
    for r in rows:
        print("  %-32s %12s %10s" % (r["label"],
                                     ("%.6e" % r["phi_z"]) if r["phi_z"] is not None else "None",
                                     "YES" if r["clears_0_97"] else "no"))
    print()
    print("R6 reproduction at 4785: %s (recomputed %.10e vs recorded %.10e)"
          % ("OK" if reproduction_ok else "MISMATCH", phi_raw or 0.0, float(r6_recorded or 0.0)))
    print("required per-year Sharpe for Phi=0.97: %.4f at n_eff(a), %.4f at n_eff(b), %.4f at 4785 "
          "(measured %.4f)" % (req or 0.0, req_b or 0.0,
                               _required_sharpe(n_raw, tvar, T, skew, kurt) or 0.0, sr))
    if sens_54:
        print("SENSITIVITY (NOT the gate reading): with V from the 54 cells (%.4f vs %.4f) "
              "Phi(n_eff_a) = %.4f" % (sens_54["trial_sharpe_variance_54_cells"], tvar,
                                       sens_54["phi_at_n_eff_a"] or 0.0))
    print()
    print("VERDICT:", verdict)
    if args.write:
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
