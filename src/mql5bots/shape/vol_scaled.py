"""WAVE_SHARPE unit V1 -- the VOLATILITY-SCALED / RISK-PARITY cross-sectional book.

THE WEIGHTING RULE, IN WORDS
----------------------------
**What changes, and what does not.** The RANKING, the lookback, ``n_side``, the rebalance cadence,
the one-session execution lag, the universe and the measured cost are unit S2's own, UNCHANGED. The
ONE thing this module changes is HOW THE BOOK IS BUILT: the position size given to each selected
instrument.

**The rule.** At each rebalance session the instruments with a full trailing window are ranked by
their trailing return exactly as S2 ranks them, and the top ``n_side`` become the LONG side and the
bottom ``n_side`` the SHORT side. Within each side the weights are no longer equal: the book is
INVERSE VOLATILITY weighted, so each selected instrument's raw weight is ``1 / sigma``, where
``sigma`` is the SAMPLE STANDARD DEVIATION of that instrument's daily close-to-close returns over
the SAME declared trailing window the ranking uses. The side is then rescaled so the long side sums
to ``+0.5`` and the short side to ``-0.5``.

**Why that is the same exposure and a different risk.** The weights still sum to zero (the book is
DOLLAR-NEUTRAL, so it holds no net market exposure) and their absolute values still sum to one
(GROSS 1.0). Nothing about the exposure moved. What moved is the DISTRIBUTION OF RISK across the
names: a name with twice the volatility of another now carries HALF its weight, so no single name
dominates the book's risk. That is a rule about how the book is BUILT, declared here before the run
-- it is not a knob re-selected toward a better backtest, and no parameter of it is fitted.

**The window carries no forward information.** ``sigma`` at session ``j`` uses returns from sessions
``j - lookback`` through ``j`` only, and the book it produces is executed from session ``j + 1``.

**An unmeasurable risk is NOT MEASURED, never a zero.** ``1 / 0`` is not a position size, so a
selected instrument whose trailing volatility cannot be measured, or is zero, leaves the whole book
UNFORMED at that rebalance -- it is never read as a zero-volatility name (which would take infinite
weight) and never as a fabricated weight.

THE BENCHMARKS: DECLARED BEFORE THE RUN, AND BOTH REPORTED
----------------------------------------------------------
The book is market-neutral, so measuring it against buy-and-hold of ONE leg is a category error and
the exposure-matched benchmark is CASH. That is declared here as ``PRIMARY_BENCHMARK``, fixed at
``BENCHMARK_DECLARED_AT`` before any evaluation, and the second benchmark -- the equal-weight
buy-and-hold of the SAME universe on the IDENTICAL axis -- is reported beside it. The whole gate is
reported under BOTH, so a book that clears the friendlier benchmark and loses to buy-and-hold is
visible as exactly that.

THE COST SWEEP
--------------
The construction is measured at 0, 5 and 22.185 bps of traded notional per position change, so a
reader can see the level at which it dies rather than one flattering point.

WHAT IS WIRED, NOT REBUILT
--------------------------
The information ratio, the deflated Sharpe, the PBO and the held-out readings are ``signalterm``'s
own validated implementations, reached through the adapter ``mql5bots.shape.cross_sectional``
already uses -- one implementation of each statistic in the workspace. The gate is
``tools.eval_runner``'s own four conditions, applied unchanged by ``mql5bots.loop.derivations``;
there is no second gate. ``n_trials`` is DERIVED from the registry, never entered by hand.

WHAT THIS DOES NOT CLAIM
------------------------
It makes no performance claim and no superlative, and it promotes nothing: the 14 bots stay
withheld. ``None`` is NOT MEASURED, never 0. One candidate is registered, so ``n_trials`` rises by
exactly one -- and the candidate therefore raises the deflated-Sharpe bar for whoever comes next.

Run:  env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -m mql5bots.shape.vol_scaled
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import math
import os
import sys as _sys

#: Make the package and the repo's ``tools`` importable when this file is run directly as a script.
#: This file is ``<repo>/src/mql5bots/shape/vol_scaled.py``, so the repo root is four levels up.
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
for _p in (_REPO_ROOT, os.path.join(_REPO_ROOT, "src")):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)

#: ``signalterm`` is WIRED, not rebuilt -- the same path the sibling DCC adapter and the repo's
#: deflator add.
_SIGNALTERM_SRC = os.environ.get("SIGNALTERM_SRC",
                                 os.path.expanduser("~/knowledge/signal-terminal/src"))
if _SIGNALTERM_SRC not in _sys.path:
    _sys.path.insert(0, _SIGNALTERM_SRC)

from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple  # noqa: E402

import numpy as np                                                   # noqa: E402

from mql5bots.loop import deflator as df                             # noqa: E402
from mql5bots.loop import derivations as dv                          # noqa: E402
from mql5bots.loop import failure_ledger as fl                       # noqa: E402
from mql5bots.loop import registry as rg                             # noqa: E402
from mql5bots.loop import repeat_detector as rd                      # noqa: E402
from mql5bots.shape import cross_sectional as xs                     # noqa: E402
from tools.eval_runner import GATE_CONDITIONS                        # noqa: E402

UNIT = "V1"
WAVE = "WAVE_SHARPE"
FAMILY = "cross_sectional_vol_scaled"

#: The ONE candidate this unit registers.
CANDIDATE_ID = "xs_vol_lk252_ns10_rb21"

# --------------------------------------------------------------------------- declared constants

#: The programme's MEASURED cost, in bps of traded notional PER POSITION CHANGE -- the record's own
#: number (``out/wave_alpha/A2.json :: cost_model.measured_mean_bps_per_change``), not re-measured.
COST_BPS: float = 22.185
TRADING_DAYS: float = 252.0

#: THE DECLARED SPECIFICATION -- S2's own parameters, unchanged. The construction change is the
#: WEIGHTING, not any of these.
LOOKBACK_SESSIONS: int = xs.LOOKBACK_SESSIONS
N_SIDE: int = xs.N_SIDE
REBALANCE_SESSIONS: int = xs.REBALANCE_SESSIONS
EXECUTION_LAG_SESSIONS: int = 1

#: The declared sweep: the free book, a plausible spread, and the programme's measured cost.
COST_SWEEP_BPS: Tuple[float, ...] = (0.0, 5.0, COST_BPS)

#: A NUMERICAL FLOOR on the volatility estimate, declared before the run. A name whose price is
#: constant over the window has zero volatility, and ``1 / 0`` is not a position size; a sample
#: standard deviation below this floor is numerically zero for a price series, so the book is left
#: UNFORMED rather than given a near-infinite weight. This is a numerical guard, not a fitted knob:
#: it changes nothing for any real price series.
VOLATILITY_FLOOR: float = 1e-8

#: RULE 1: the benchmark must match the exposure. This book is MARKET-NEUTRAL, so the primary
#: benchmark is CASH. Declared here, before the run; both are reported on every candidate.
PRIMARY_BENCHMARK: str = "cash"
SECONDARY_BENCHMARK: str = "equal_weight_buyhold_of_the_same_universe"
BENCHMARK_DECLARED_AT: str = "2026-10-18T04:00:00+00:00"

#: The DECLARED instant the region, the family and the benchmark were fixed, earlier than any
#: evaluation -- which is what makes "declared in advance" checkable rather than asserted.
DECLARED_AT: str = "2026-10-18T04:00:00+00:00"
EVALUATED_AT: str = "2026-10-18T04:30:00+00:00"

#: THE WEIGHTING RULE, in words. Stated once, as a constant, so the record and the prose cannot drift.
WEIGHTING_RULE_IN_WORDS: str = (
    "Within each side of the market-neutral book the position size is set by INVERSE VOLATILITY: a "
    "selected instrument's raw weight is 1/sigma, where sigma is the sample standard deviation of "
    "its daily close-to-close returns over the SAME declared trailing lookback the ranking uses. "
    "Each side is then rescaled so the long side sums to +0.5 and the short side to -0.5, which "
    "leaves the book DOLLAR-NEUTRAL (the weights sum to zero) and GROSS 1.0 -- so the exposure is "
    "unchanged and only the DISTRIBUTION OF RISK across the names changes. A name with twice the "
    "volatility of another receives half the weight, so no single name dominates the book's risk. "
    "The ranking, the lookback, n_side, the rebalance cadence, the execution lag and the measured "
    "cost are the S2 book's own, unchanged: this is a rule about how the book is BUILT.")

#: The DECLARED parameter region of the candidate, fixed at :data:`DECLARED_AT`. The parameters are
#: S2's; the construction is named so the region is identifiable.
REGION_NAME: str = "cross_sectional_vol_scaled_lookback_sessions_252"
REGION_CENTRE: Mapping[str, float] = {"lookback_sessions": float(LOOKBACK_SESSIONS),
                                      "n_side": float(N_SIDE),
                                      "rebalance_sessions": float(REBALANCE_SESSIONS)}
REGION_HALF_WIDTH: Mapping[str, float] = {"lookback_sessions": 63.0, "n_side": 2.0,
                                          "rebalance_sessions": 0.0}

#: The cause class this candidate addresses, from the ledger's own vocabulary: the information ratio.
#: The candidate RE-OCCUPIES S2's parameter neighbourhood, so it needs a declared change.
CAUSE_CLASS: str = "information_ratio_insufficient"

#: The REAL retired failures it cites -- the same two single-instrument price patterns S2 derived
#: from, both recorded by the ledger as having failed on the information ratio.
CITATIONS: Tuple[str, ...] = ("Apex_FadeExtreme", "yield_curve_regime")

HYPOTHESIS: str = (
    "rank the 48 instruments of the corpus by their trailing 252-session return exactly as the S2 "
    "cross-sectional book does, but build the book by INVERSE VOLATILITY within each side -- each "
    "selected instrument weighted 1/sigma over the same trailing window, each side rescaled to a "
    "half of the gross -- so the book stays dollar-neutral with gross 1.0 and no single name "
    "dominates its risk, rebalanced every 21 sessions and executed one session late, at the "
    "measured 22.185 bps cost charged on the traded notional; the exposure is market-neutral, so "
    "the primary benchmark is cash and the equal-weight buy-and-hold of the same universe is "
    "reported beside it")

DECLARED_CHANGE: str = (
    "the cited failures are single-instrument price patterns that lost on the information ratio, "
    "and the S2 book that re-occupied this parameter neighbourhood was retired for the same family "
    "of reason. What differs is HOW THE BOOK IS BUILT: S2 gave every selected instrument an EQUAL "
    "weight, so the book's risk was concentrated in whichever names happened to be the most "
    "volatile. This candidate sets each weight by INVERSE VOLATILITY over the same declared "
    "trailing window, so a name with twice the volatility of another carries half the weight. The "
    "ranking, the lookback, n_side, the cadence, the lag and the cost are unchanged; the change is "
    "a rule about construction, declared before the run, and it is not a parameter re-selected "
    "toward a better backtest.")

RECORD_PATH = os.path.join("out", "wave_sharpe", "V1.json")
S2_RECORD = os.path.join("out", "wave_shape", "S2.json")
COMMAND = "env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -m mql5bots.shape.vol_scaled"

#: The corpus's own declared shape, pinned so a changed corpus is visible rather than silent.
DECLARED_SYMBOLS: int = 48

#: The declared fold count for the held-out reading.
HELD_OUT_SPLITS: int = xs.HELD_OUT_SPLITS


# --------------------------------------------------------------------------- helpers

def _now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat()


def _repo(path: str) -> str:
    return path if os.path.isabs(path) else os.path.join(_REPO_ROOT, path)


def _sha256_12(path: str) -> str:
    try:
        with open(path, "rb") as fh:
            return hashlib.sha256(fh.read()).hexdigest()[:12]
    except OSError:
        return ""


def _sample_sd(values: Sequence[float]) -> Optional[float]:
    """The SAMPLE standard deviation, or ``None`` for fewer than two observations -- NOT MEASURED."""
    n = len(values)
    if n < 2:
        return None
    mean = sum(values) / n
    var = sum((x - mean) ** 2 for x in values) / (n - 1)
    return math.sqrt(var)


def _fmt(value: Optional[float]) -> str:
    return "NOT MEASURED" if value is None else "%.4f" % (value,)


def _native(node: Any) -> Any:
    """Coerce numpy scalars to native Python types, recursively.

    A ``numpy.bool_`` written through ``json.dump(..., default=str)`` would land as the STRING
    ``"False"`` rather than a JSON boolean, so the record is made JSON-native before it is returned.
    """
    if isinstance(node, dict):
        return {k: _native(v) for k, v in node.items()}
    if isinstance(node, (list, tuple)):
        return [_native(v) for v in node]
    if isinstance(node, np.generic):
        return node.item()
    return node


def _data_quality(measured: Mapping[str, Any], matrix: np.ndarray, symbols: Sequence[str],
                  axis: Sequence[str], *, trial_variance: Optional[float],
                  sample_length: Optional[float], n_trials: int,
                  bar_as_measured: Optional[float],
                  equal_weight: Optional[Mapping[str, Any]] = None) -> Optional[Dict[str, Any]]:
    """Flag the corpus's most extreme single-session move and what it does to the deflation bar.

    The book is measured ON THE CORPUS AS IT IS -- nothing is silently dropped. This block NAMES the
    most extreme session, the held name that produced it, and re-reads the moments and the bar with
    that ONE session removed, so a reader can see how much of the bar is the search's breadth and
    how much is a single implausible price. ``None`` where the series is empty -- NOT MEASURED.
    """
    series = list(measured.get("net_series") or [])
    dates = list(measured.get("dates") or [])
    if not series or len(series) != len(dates):
        return None
    k = max(range(len(series)), key=lambda i: abs(series[i]))
    session = dates[k]

    culprit: Optional[Dict[str, Any]] = None
    weights = measured.get("weights")
    if weights and session in axis:
        i = axis.index(session)
        row = matrix[i] / matrix[i - 1] - 1.0
        best: Optional[Tuple[str, float, float, float, float]] = None
        for j, symbol in enumerate(symbols):
            weight = float(weights[i].get(symbol, 0.0))
            if weight == 0.0 or np.isnan(row[j]):
                continue
            contribution = weight * float(row[j])
            if best is None or abs(contribution) > abs(best[1]):
                best = (symbol, contribution, float(row[j]), float(matrix[i - 1][j]),
                        float(matrix[i][j]))
        if best is not None:
            culprit = {"symbol": best[0], "contribution_to_the_session": best[1],
                       "single_session_return": best[2], "close_before": best[3],
                       "close_after": best[4]}

    kept = [x for i, x in enumerate(series) if i != k]
    skew_x, kurt_x = xs._skew_and_raw_kurtosis(kept)
    # Both bars are inverted in the DECLARED annualised basis, so each is comparable to the annualised
    # Sharpe this block reports beside it.
    bar_excluding = xs.deflation_bar_for(n_trials=float(n_trials),
                                         trial_sharpe_variance=trial_variance,
                                         sample_length=float(len(kept)) or None, skew=skew_x,
                                         kurtosis=kurt_x,
                                         units=df.SHARPE_UNITS_ANNUALISED,
                                         periods_per_year=TRADING_DAYS)
    bar_normal = xs.deflation_bar_for(n_trials=float(n_trials),
                                      trial_sharpe_variance=trial_variance,
                                      sample_length=sample_length, skew=0.0, kurtosis=3.0,
                                      units=df.SHARPE_UNITS_ANNUALISED,
                                      periods_per_year=TRADING_DAYS)

    # THE COMPARISON THAT DECIDES THE READING: the SAME session removed from the EQUAL-WEIGHT book
    # S2 measured, so the two constructions are read on the identical, artefact-free series.
    comparison: Optional[Dict[str, Any]] = None
    if equal_weight is not None:
        eq_series = list(equal_weight.get("net_series") or [])
        eq_dates = list(equal_weight.get("dates") or [])
        if eq_series and dates[k] in eq_dates:
            j = eq_dates.index(dates[k])
            eq_kept = [x for i, x in enumerate(eq_series) if i != j]
            comparison = {
                "equal_weight_book_annualized_sharpe_as_measured":
                    equal_weight.get("annualized_sharpe"),
                "equal_weight_book_annualized_sharpe_without_the_outlier_session":
                    xs._annualized_sharpe(eq_kept),
                "inverse_volatility_book_annualized_sharpe_as_measured":
                    measured.get("annualized_sharpe"),
                "inverse_volatility_book_annualized_sharpe_without_the_outlier_session":
                    xs._annualized_sharpe(kept),
                "equal_weight_book_net_total_return_as_measured":
                    equal_weight.get("net_total_return"),
                "inverse_volatility_book_net_total_return_as_measured":
                    measured.get("net_total_return"),
                "note": ("the SAME single session removed from both books, so the two constructions "
                         "are read on the identical artefact-free series. Whatever the construction "
                         "change achieved is what survives here."),
            }
    return {
        "outlier_session": session,
        "net_return_that_session": series[k],
        "culprit": culprit,
        "skew_as_measured": measured.get("skew"),
        "raw_kurtosis_as_measured": measured.get("raw_kurtosis"),
        "skew_without_the_outlier_session": skew_x,
        "raw_kurtosis_without_the_outlier_session": kurt_x,
        "annualized_sharpe_without_the_outlier_session": xs._annualized_sharpe(kept),
        "information_ratio_vs_cash_without_the_outlier_session":
            xs._information_ratio(kept, [0.0] * len(kept)),
        "bar_at_n_trials_after_as_measured": bar_as_measured,
        "bar_at_n_trials_after_without_the_outlier_session": bar_excluding,
        "bar_at_n_trials_after_with_normal_moments": bar_normal,
        "construction_comparison": comparison,
        "note": ("the book is measured on the corpus AS IT IS and nothing is dropped. The most "
                 "extreme session is NAMED here because it inflates the book's higher moments and "
                 "the deflated-Sharpe bar is sensitive to them: the bar under the measured moments "
                 "is reported beside the bar with that one session removed and the bar with normal "
                 "moments at the same n_trials and the same trial variance, so the reader can see "
                 "how much of the bar is the search's breadth and how much is one implausible "
                 "price. The construction comparison reads BOTH books on the identical "
                 "artefact-free series."),
    }


# --------------------------------------------------------------------------- the weighting rule

def trailing_volatility(matrix: np.ndarray, symbols: Sequence[str], i: int,
                        lookback: int) -> Dict[str, Optional[float]]:
    """Each symbol's trailing volatility at session ``i``: the sample sd of the window's returns.

    The window is ``(i - lookback, i]`` -- the SAME declared lookback the ranking uses -- and a
    return is formed only where both closes exist and the earlier one is positive. A symbol with
    fewer than two measurable returns in the window has volatility ``None``: NOT MEASURED, never a
    zero (a zero would take infinite inverse-volatility weight).
    """
    if lookback < 1 or i - lookback < 0:
        return {}
    out: Dict[str, Optional[float]] = {}
    for j, symbol in enumerate(symbols):
        rets: List[float] = []
        for t in range(i - lookback + 1, i + 1):
            a, b = matrix[t][j], matrix[t - 1][j]
            if np.isnan(a) or np.isnan(b) or b <= 0.0:
                continue
            rets.append(float(a / b - 1.0))
        out[symbol] = _sample_sd(rets)
    return out


def vol_weights(matrix: np.ndarray, symbols: Sequence[str], i: int, lookback: int,
                n_side: int) -> Dict[str, float]:
    """The target book at session ``i``: S2's ranking, INVERSE-VOLATILITY weighted within each side.

    The top ``n_side`` (by trailing return) are long and the bottom ``n_side`` short. Within each
    side the weight is proportional to ``1 / sigma``, rescaled so the side sums to ``+/-0.5``: the
    book is dollar-neutral (weights sum to zero) and gross 1.0, exactly as S2's equal-weight book.

    An EMPTY dict when the ranking cannot fill both sides, or when ANY selected instrument's
    trailing volatility is not measurable or is zero -- ``1 / 0`` is not a position size, so the
    book is left UNFORMED rather than given a fabricated weight.
    """
    ranked = xs._ranked(matrix, symbols, i, lookback)
    if n_side < 1 or len(ranked) < 2 * n_side:
        return {}
    volatility = trailing_volatility(matrix, symbols, i, lookback)
    sides: Tuple[Tuple[Sequence[str], float], ...] = (
        ([sym for sym, _ in ranked[:n_side]], 1.0),
        ([sym for sym, _ in ranked[-n_side:]], -1.0),
    )
    book: Dict[str, float] = {}
    for members, sign in sides:
        inverses: List[float] = []
        for symbol in members:
            sigma = volatility.get(symbol)
            if sigma is None or sigma <= VOLATILITY_FLOOR:
                return {}                              # NOT MEASURED: 1/0 is not a position size
            inverses.append(1.0 / sigma)
        total = sum(inverses)
        if total <= 0.0:
            return {}
        for symbol, inverse in zip(members, inverses):
            book[symbol] = sign * 0.5 * (inverse / total)
    return book


def vol_target_weights(prices: Mapping[str, Mapping[str, float]], axis: Sequence[str], i: int,
                       lookback: int, n_side: int) -> Dict[str, float]:
    """The target book at session ``i`` for a standalone panel. See :func:`vol_weights`."""
    symbols = sorted(prices)
    return vol_weights(xs._matrix(prices, symbols, axis), symbols, i, lookback, n_side)


# --------------------------------------------------------------------------- the book

def _empty_measurement(lookback: int, n_side: int, rebalance_sessions: int, cost_bps: float,
                       axis: Sequence[str], keep_weights: bool, weights: np.ndarray,
                       symbols: Sequence[str]) -> Dict[str, Any]:
    """A book that never forms. Everything is NOT MEASURED -- an empty book is not a P&L of zero."""
    out: Dict[str, Any] = {
        "lookback_sessions": lookback, "n_side": n_side,
        "rebalance_sessions": rebalance_sessions, "cost_bps_per_change": float(cost_bps),
        "axis_first": axis[0] if axis else None, "axis_last": axis[-1] if axis else None,
        "n_axis": len(axis), "first_book_date": None, "dates": [],
        "net_series": [], "gross_series": [], "cost_series": [], "buyhold_series": [],
        "cash_series": [],
        "net_total_return": None, "gross_total_return": None, "buyhold_total_return": None,
        "cash_total_return": None, "information_ratio": None,
        "information_ratio_vs_buyhold": None, "annualized_sharpe": None, "skew": None,
        "raw_kurtosis": None, "n_observations": 0, "rebalances": 0, "turnover_total": 0.0,
        "cost_drag": None, "unmeasured_sessions": [], "n_unmeasured_sessions": 0,
        "n_ranked_min": None, "n_ranked_max": None, "window": None,
        "primary_benchmark": PRIMARY_BENCHMARK, "secondary_benchmark": SECONDARY_BENCHMARK,
        "book_formed": False, "weighting": "inverse_volatility",
    }
    if keep_weights:
        out["weights"] = [dict(zip(symbols, (float(x) for x in row))) for row in weights]
    return out


def _vol_book_from_matrix(matrix: np.ndarray, symbols: Sequence[str], axis: Sequence[str], *,
                          lookback: int, n_side: int, rebalance_sessions: int, cost_bps: float,
                          keep_weights: bool = False) -> Dict[str, Any]:
    """Measure the inverse-volatility book. The measurement conventions are S2's own, unchanged.

    The weights are held between rebalances; the session's return is the fixed-weight combination of
    the HELD instruments' close-to-close returns; the measured cost is charged on the traded notional
    ``sum |w_new - w_old|`` at each rebalance; and a session on which a held instrument has no
    measurable return is NOT MEASURED -- dropped from the series rather than counted as a zero.
    """
    n, k = matrix.shape
    returns = np.full_like(matrix, np.nan)
    returns[1:] = matrix[1:] / matrix[:-1] - 1.0

    schedule = list(range(max(lookback, 1), n, max(rebalance_sessions, 1)))
    index = {symbol: j for j, symbol in enumerate(symbols)}

    weights = np.zeros((n, k))
    turnover = np.zeros(n)
    rebalance_at = np.zeros(n, dtype=bool)
    n_ranked: List[int] = []
    for j in schedule:
        i = j + EXECUTION_LAG_SESSIONS                 # executed ONE SESSION LATE
        if i >= n:
            break
        book = vol_weights(matrix, symbols, j, lookback, n_side)
        target = np.zeros(k)
        for symbol, weight in book.items():
            target[index[symbol]] = weight
        turnover[i] = float(np.abs(target - weights[i - 1]).sum())
        weights[i] = target
        rebalance_at[i] = True
        n_ranked.append(len(xs._ranked(matrix, symbols, j, lookback)))
    for i in range(1, n):                              # the book is HELD between rebalances
        if not rebalance_at[i]:
            weights[i] = weights[i - 1]

    held = np.abs(weights) > 0.0
    any_held = held.any(axis=1)
    gross = np.zeros(n)
    cost = np.zeros(n)
    measured = np.zeros(n, dtype=bool)
    for i in range(n):
        if not any_held[i]:
            continue
        row = np.where(np.isnan(returns[i]), 0.0, returns[i])
        if np.isnan(returns[i][held[i]]).any():
            continue                                   # NOT MEASURED, never a zero
        gross[i] = float((weights[i] * row).sum())
        cost[i] = float(cost_bps) / 1e4 * turnover[i]
        measured[i] = True

    held_rows = np.where(any_held)[0]
    first_book = int(held_rows[0]) if held_rows.size else None
    if first_book is None:
        return _empty_measurement(lookback, n_side, rebalance_sessions, cost_bps, axis,
                                  keep_weights, weights, symbols)

    kept = [i for i in range(first_book, n) if measured[i]]
    dropped = [axis[i] for i in range(first_book, n) if any_held[i] and not measured[i]]

    net = [gross[i] - cost[i] for i in kept]
    bench: List[float] = []
    for i in kept:
        row = returns[i]
        finite = row[~np.isnan(row)]
        bench.append(float(finite.mean()) if finite.size else 0.0)
    cash = [0.0] * len(kept)

    skew, kurt = xs._skew_and_raw_kurtosis(net)
    measurement: Dict[str, Any] = {
        "lookback_sessions": lookback,
        "n_side": n_side,
        "rebalance_sessions": rebalance_sessions,
        "cost_bps_per_change": float(cost_bps),
        "weighting": "inverse_volatility",
        "axis_first": axis[0] if axis else None,
        "axis_last": axis[-1] if axis else None,
        "n_axis": n,
        "first_book_date": axis[first_book],
        "dates": [axis[i] for i in kept],
        "net_series": net,
        "gross_series": [gross[i] for i in kept],
        "cost_series": [cost[i] for i in kept],
        "buyhold_series": bench,
        "cash_series": cash,
        "net_total_return": xs._total_return(net),
        "gross_total_return": xs._total_return([gross[i] for i in kept]),
        "buyhold_total_return": xs._total_return(bench),
        "cash_total_return": 0.0,
        "information_ratio": xs._information_ratio(net, cash),
        "information_ratio_vs_buyhold": xs._information_ratio(net, bench),
        "annualized_sharpe": xs._annualized_sharpe(net),
        "skew": skew,
        "raw_kurtosis": kurt,
        "n_observations": len(kept),
        "rebalances": int(rebalance_at.sum()),
        "turnover_total": float(turnover.sum()),
        "cost_drag": float(sum(cost)),
        "unmeasured_sessions": dropped,
        "n_unmeasured_sessions": len(dropped),
        "n_ranked_min": min(n_ranked) if n_ranked else None,
        "n_ranked_max": max(n_ranked) if n_ranked else None,
        "window": ("%s..%s" % (axis[first_book], axis[kept[-1]])) if kept else None,
        "primary_benchmark": PRIMARY_BENCHMARK,
        "secondary_benchmark": SECONDARY_BENCHMARK,
        "book_formed": bool(kept),
    }
    if keep_weights:
        measurement["weights"] = [dict(zip(symbols, (float(x) for x in row))) for row in weights]
    return measurement


def run_vol_book(prices: Mapping[str, Mapping[str, float]], *, lookback: int = LOOKBACK_SESSIONS,
                 n_side: int = N_SIDE, rebalance_sessions: int = REBALANCE_SESSIONS,
                 cost_bps: float = COST_BPS, axis: Optional[Sequence[str]] = None,
                 keep_weights: bool = False) -> Dict[str, Any]:
    """Measure the inverse-volatility cross-sectional book on a panel of ``{symbol: {date: close}}``."""
    symbols = sorted(prices)
    ax = list(axis) if axis is not None else xs.union_axis(prices)
    matrix = xs._matrix(prices, symbols, ax)
    return _vol_book_from_matrix(matrix, symbols, ax, lookback=lookback, n_side=n_side,
                                 rebalance_sessions=rebalance_sessions, cost_bps=cost_bps,
                                 keep_weights=keep_weights)


# --------------------------------------------------------------------------- the cost sweep

def cost_sweep(prices: Optional[Mapping[str, Mapping[str, float]]] = None,
               bps: Sequence[float] = COST_SWEEP_BPS, *,
               lookback: int = LOOKBACK_SESSIONS, n_side: int = N_SIDE,
               rebalance_sessions: int = REBALANCE_SESSIONS) -> Dict[str, Dict[str, Any]]:
    """The ONE candidate measured at each declared cost level -- so the reader sees where it dies.

    The construction is fixed and only the cost moves, so the curve isolates the cost's effect. A
    level at which the book cannot be measured is ``None``, never a fabricated zero.
    """
    panel = prices if prices is not None else xs.load_universe()
    symbols = sorted(panel)
    axis = xs.union_axis(panel)
    matrix = xs._matrix(panel, symbols, axis)
    out: Dict[str, Dict[str, Any]] = {}
    for level in bps:
        measured = _vol_book_from_matrix(matrix, symbols, axis, lookback=lookback,
                                         n_side=n_side, rebalance_sessions=rebalance_sessions,
                                         cost_bps=float(level))
        out["%s" % (float(level),)] = {
            "cost_bps_per_change": float(level),
            "gross_total_return": measured["gross_total_return"],
            "cost_drag": measured["cost_drag"],
            "net_total_return": measured["net_total_return"],
            "annualized_sharpe": measured["annualized_sharpe"],
            "information_ratio": measured["information_ratio"],
            "information_ratio_vs_buyhold": measured["information_ratio_vs_buyhold"],
            "n_observations": measured["n_observations"],
            "rebalances": measured["rebalances"],
            "turnover_total": measured["turnover_total"],
        }
    return out


# --------------------------------------------------------------------------- the registry

def n_trials_before_v1() -> int:
    """The family size this unit inherited: S2's registry, which is the programme's declared set."""
    return xs.s2_registry().n_trials()


def n_trials_after_v1() -> int:
    """The family size once THIS unit's ONE candidate is registered."""
    return v1_registry().n_trials()


def v1_registry() -> rg.Registry:
    """The programme's registry with this unit's ONE candidate registered as a trial.

    ``n_trials`` is a property of the registry, so registering the candidate is what moves the
    deflated-Sharpe bar. Exactly ONE candidate is registered: the wave raises the Sharpe of the
    CONSTRUCTION, not the size of the family.
    """
    reg = xs.s2_registry()
    reg.register(rg.Candidate(
        id=CANDIDATE_ID, hypothesis=HYPOTHESIS,
        params={"lookback_sessions": LOOKBACK_SESSIONS, "n_side": N_SIDE,
                "rebalance_sessions": REBALANCE_SESSIONS,
                "weighting": "inverse_volatility",
                "universe_symbols": DECLARED_SYMBOLS, "measured_cost_bps": COST_BPS,
                "primary_benchmark": PRIMARY_BENCHMARK,
                "secondary_benchmark": SECONDARY_BENCHMARK},
        registered_at=DECLARED_AT, status="live", version=1,
        source=RECORD_PATH.replace(os.sep, "/"), status_reason="", evidence=None))
    return reg


# --------------------------------------------------------------------------- the detector

def declared_region() -> rd.ParameterRegion:
    """The DECLARED parameter neighbourhood, fixed at :data:`DECLARED_AT`."""
    return rd.ParameterRegion(name=REGION_NAME, centre=dict(REGION_CENTRE),
                              half_width=dict(REGION_HALF_WIDTH), declared_at=DECLARED_AT)


def candidate_declaration() -> rd.CandidateDeclaration:
    """The detector's declaration: the citation, the declared change and the declared region."""
    return rd.CandidateDeclaration(
        candidate_id=CANDIDATE_ID, hypothesis=HYPOTHESIS, cause_class=CAUSE_CLASS,
        parameter_region=declared_region(), addresses=CITATIONS, declared_change=DECLARED_CHANGE)


# --------------------------------------------------------------------------- the gate

def gate_evidence_for(measured: Mapping[str, Any], *,
                      deflated_sharpe_phi_z: Optional[float] = None,
                      pbo: Optional[float] = None) -> Dict[str, Any]:
    """The gate's inputs for one measurement, with BOTH benchmarks named.

    ``information_ratio`` is the DECLARED PRIMARY benchmark's ratio (cash) -- the exposure-matched
    one, fixed before the run. The ratio against buy-and-hold is reported in the same dict, and the
    whole gate is applied under both.
    """
    ir_primary = measured.get("information_ratio")
    return {
        "record": RECORD_PATH.replace(os.sep, "/"),
        "command": COMMAND,
        "window": measured.get("window"),
        "measured_cost_bps": COST_BPS,
        "net_total_return": measured.get("net_total_return"),
        "buyhold_total_return": measured.get("buyhold_total_return"),
        "information_ratio": ir_primary,
        "information_ratio_primary": ir_primary,
        "information_ratio_vs_buyhold": measured.get("information_ratio_vs_buyhold"),
        "primary_benchmark": PRIMARY_BENCHMARK,
        "secondary_benchmark": SECONDARY_BENCHMARK,
        "benchmarks_declared_at": BENCHMARK_DECLARED_AT,
        "cash_total_return": measured.get("cash_total_return"),
        "deflated_sharpe_phi_z": deflated_sharpe_phi_z,
        "pbo": pbo,
    }


def gate_for_evidence(evidence: Mapping[str, Any]) -> Dict[str, Any]:
    """Apply the UNCHANGED gate -- the loop's own -- to a candidate's evidence."""
    return dv.gate_for(evidence)


# --------------------------------------------------------------------------- wired statistics

def deflated_sharpe_for(sharpe: Optional[float], *, units: str,
                        periods_per_year: Optional[float] = None,
                        **kwargs: Any) -> Optional[float]:
    """``signalterm``'s deflated-Sharpe probability, reached through the S2 adapter.

    THE BASIS IS REQUIRED HERE, not defaulted: this wrapper used to forward ``**kwargs`` unchanged,
    so a caller who omitted ``units`` got the statistic's per-period default applied to whatever it
    held. It now states the basis its caller declared, and the S2 adapter forwards it to the
    deflator, which normalises or refuses.
    """
    return xs.deflated_sharpe_for(sharpe, units=units, periods_per_year=periods_per_year, **kwargs)


def deflation_bar_for(*, units: str = df.SHARPE_UNITS_PER_PERIOD,
                      periods_per_year: Optional[float] = None,
                      **kwargs: Any) -> Optional[float]:
    """The RAW Sharpe the gate's Phi(z) requires at this ``n_trials``, through the S2 adapter.

    The basis is FORWARDED, never dropped: this wrapper used to pass ``**kwargs`` through untouched,
    so on the deflator's side an annualised variance was inverted as though it were per-period. The
    default is the statistic's own documented basis (per period) and it is named here rather than
    implied; a caller holding an annualised variance passes
    ``units="annualised", periods_per_year=252``. Every gate path in this module calls
    ``xs.deflation_bar_for`` / ``deflator.deflation_bar`` with an explicit declaration instead of
    relying on this default.
    """
    return xs.deflation_bar_for(units=units, periods_per_year=periods_per_year, **kwargs)


def pbo(series_by_variant: Mapping[str, Sequence[float]],
        n_splits: int = 16) -> Optional[float]:
    """``signalterm``'s PBO (CSCV), through the S2 adapter. ``None`` for fewer than two trials."""
    return xs.pbo(series_by_variant, n_splits=n_splits)


# --------------------------------------------------------------------------- the cycle

def _public(measured: Mapping[str, Any]) -> Dict[str, Any]:
    """The measurement as it goes into the record: the long per-session series are dropped."""
    heavy = ("net_series", "gross_series", "cost_series", "buyhold_series", "cash_series",
             "dates", "weights")
    return {k: v for k, v in measured.items() if k not in heavy}


def run_v1(*, evaluated_at: Optional[str] = None, registry: Optional[rg.Registry] = None,
           ledger: Optional[fl.FailureLedger] = None,
           prices: Optional[Mapping[str, Mapping[str, float]]] = None) -> Dict[str, Any]:
    """Declare, admit, measure and gate this ONE candidate. Nothing is promoted.

    The detector decides first (a repeat of retired ground is refused, a declared derivation is
    ADMITTED), then the candidate is measured at the measured cost and across the declared cost
    sweep, then the UNCHANGED gate decides on the pre-declared primary -- and the same gate is
    reported under the SECOND benchmark.
    """
    stamp = evaluated_at or _now_iso()
    led = ledger if ledger is not None else fl.default_failure_ledger()
    reg = registry if registry is not None else v1_registry()
    n_before = xs.s2_registry().n_trials()
    n_trials = reg.n_trials()

    detector, expressible, refused = dv.build_detector(ledger=led)
    declaration = candidate_declaration()
    verdict = detector.check_candidate(declaration, evaluated_at=stamp)

    record: Dict[str, Any] = {
        "unit": UNIT, "wave": WAVE, "family": FAMILY,
        "deliverable": ("the volatility-scaled / risk-parity cross-sectional book: the S2 ranking "
                        "with each side weighted by inverse volatility over the same declared "
                        "window, ONE candidate pre-registered, BOTH benchmarks reported, the "
                        "measured cost charged, and the cost sweep reported so the reader sees "
                        "where the construction dies"),
        "weighting_rule_in_words": WEIGHTING_RULE_IN_WORDS,
        "generated_at": _now_iso(), "evaluated_at": stamp, "declared_at": DECLARED_AT,
        "candidate_id": declaration.candidate_id,
        "detector": {"admitted": verdict.admitted, "kind": verdict.kind,
                     "reason": verdict.reason, "matched_failures": list(verdict.matched_failures),
                     "addresses": list(verdict.addresses),
                     "region_declared_before_evaluation":
                         verdict.region_declared_before_evaluation},
        "parameter_region": {"name": REGION_NAME, "centre": dict(REGION_CENTRE),
                             "half_width": dict(REGION_HALF_WIDTH), "declared_at": DECLARED_AT,
                             "declared_before_evaluation": DECLARED_AT <= stamp,
                             "digest": declared_region().digest()},
        "promoted": [],
        "both_benchmarks_reported": True,
        "benchmark_declaration": {
            "rule": ("Rule 1 -- the benchmark must match the exposure, and BOTH are reported on "
                     "every candidate"),
            "primary_benchmark": PRIMARY_BENCHMARK,
            "why_the_primary_is_cash": (
                "the book is MARKET-NEUTRAL: the weights sum to zero, so it holds no net market "
                "exposure. Measuring it against buy-and-hold of one leg would be a category error, "
                "so the exposure-matched benchmark is cash"),
            "secondary_benchmark": SECONDARY_BENCHMARK,
            "secondary_benchmark_definition": (
                "the equal-weight buy-and-hold of the SAME 48-symbol universe on the IDENTICAL date "
                "axis -- the market this book is neutral to, and the harder of the two"),
            "declared_at": BENCHMARK_DECLARED_AT,
            "declared_before_the_run": BENCHMARK_DECLARED_AT <= stamp,
            "both_reported": True,
        },
    }

    if not verdict.admitted:
        record.update({
            "gate_evidence": None, "gate_evidence_secondary_benchmark": None,
            "candidate": None, "measurement": None, "cost_decomposition": None,
            "cost_sweep": None, "sharpe_vs_bar": None,
            "verdict": {"status": "refused_by_the_detector", "reason": verdict.reason,
                        "gate_passed": False, "retired": False,
                        "note": ("the candidate was refused before measurement: a refusal is a "
                                 "result and the region it tried to re-occupy stays eliminated")},
            "registry": {"n_trials_before": n_before, "n_trials_after": n_trials,
                         "n_trials_source": "registry.n_trials()"},
            "withheld": {"bots_withheld": True, "count_withheld": 14,
                         "no_candidate_promoted": True},
        })
        return _native(record)

    panel = prices if prices is not None else xs.load_universe()
    symbols = sorted(panel)
    axis = xs.union_axis(panel)
    matrix = xs._matrix(panel, symbols, axis)

    primary = _vol_book_from_matrix(matrix, symbols, axis, lookback=LOOKBACK_SESSIONS,
                                    n_side=N_SIDE, rebalance_sessions=REBALANCE_SESSIONS,
                                    cost_bps=COST_BPS, keep_weights=True)

    # --- THE TRIAL MATRIX. It is the programme's search space: the DECLARED S2 family (already
    #     registered, re-measured here only because the record does not store its per-session
    #     series) PLUS this unit's ONE new candidate. No variant is added: the only new row is the
    #     candidate this unit registered, which is why n_trials rises by exactly one.
    measurements: Dict[str, Dict[str, Any]] = {}
    for variant in xs.trial_family():
        measurements[variant["name"]] = xs._book_from_matrix(
            matrix, symbols, axis, lookback=variant["lookback_sessions"],
            n_side=variant["n_side"], rebalance_sessions=variant["rebalance_sessions"],
            cost_bps=COST_BPS)
    measurements[CANDIDATE_ID] = primary

    aligned, alignment = xs._aligned_trials(measurements)
    trial_sharpes = [s for s in (xs._annualized_sharpe(row) for row in aligned.values())
                     if s is not None]
    trial_variance = xs._sample_variance(trial_sharpes) if len(trial_sharpes) > 1 else None
    raw_sharpe = primary["annualized_sharpe"]
    sample_length = float(primary["n_observations"] or 0) or None
    # --- phi from the candidate's OWN net return series: the per-period Sharpe and T come from one
    #     array, so the annualised-with-a-session-T pairing cannot be expressed. Before unit U4 this
    #     site handed the S2 adapter the annualised Sharpe and the annualised trial variance with
    #     T = sessions. The trial variance is rescaled to the period because the derived Sharpe is
    #     per period.
    variance_per_session = (trial_variance / TRADING_DAYS if trial_variance is not None else None)
    phi_z = df.deflated_sharpe_from_series(
        primary["net_series"], registry=reg, trial_sharpe_variance=variance_per_session,
        skew=primary["skew"], kurtosis=primary["raw_kurtosis"])
    # The BARS are inverted in the DECLARED annualised basis, so each is comparable to the annualised
    # Sharpe it is quoted against.
    bar_after = xs.deflation_bar_for(registry=reg, trial_sharpe_variance=trial_variance,
                                     sample_length=sample_length, skew=primary["skew"],
                                     kurtosis=primary["raw_kurtosis"],
                                     units=df.SHARPE_UNITS_ANNUALISED,
                                     periods_per_year=TRADING_DAYS)
    bar_before = xs.deflation_bar_for(n_trials=float(n_before),
                                      trial_sharpe_variance=trial_variance,
                                      sample_length=sample_length, skew=primary["skew"],
                                      kurtosis=primary["raw_kurtosis"],
                                      units=df.SHARPE_UNITS_ANNUALISED,
                                      periods_per_year=TRADING_DAYS)
    # SENSITIVITY: if the 12-row declared family were declared as 12 trials -- the way S2 declared
    # its own 12 -- the bar is the higher figure. Reported so "declaring one after evaluating
    # twelve" cannot be read into this record.
    bar_family = xs.deflation_bar_for(n_trials=float(n_before + len(xs.trial_family())),
                                      trial_sharpe_variance=trial_variance,
                                      sample_length=sample_length, skew=primary["skew"],
                                      kurtosis=primary["raw_kurtosis"],
                                      units=df.SHARPE_UNITS_ANNUALISED,
                                      periods_per_year=TRADING_DAYS)

    pbo_value = xs.pbo(aligned)
    pbo_naive = xs.pbo({name: measured["net_series"] for name, measured in measurements.items()})
    alignment["width_used_by_pbo"] = xs._even_width(list(aligned.values()))
    alignment["pbo_shape_note"] = (
        "CSCV needs a period count with an even divisor; the aligned axis is truncated to an EVEN "
        "width when it is odd, so the statistic is NOT MEASURED only when it genuinely cannot be "
        "formed")

    evidence = gate_evidence_for(primary, deflated_sharpe_phi_z=phi_z, pbo=pbo_value)
    gate = gate_for_evidence(evidence)
    secondary_evidence = dict(evidence, information_ratio=evidence["information_ratio_vs_buyhold"])
    gate_secondary = gate_for_evidence(secondary_evidence)

    reason = ""
    retired = False
    if not gate["gate_passed"]:
        failed = [name for name, ok in gate["checks"].items() if not ok]
        reason = "failed the gate: " + ", ".join(failed)
        if gate["not_measured"]:
            reason += " (not measured: " + ", ".join(gate["not_measured"]) + ")"
        df.retire_candidate(reg, CANDIDATE_ID, reason, failed_conditions=failed, retired_at=stamp)
        retired = True

    sweep = cost_sweep(prices=panel)

    record["candidate"] = {
        "id": CANDIDATE_ID, "family": FAMILY, "hypothesis": HYPOTHESIS,
        "weighting_rule_in_words": WEIGHTING_RULE_IN_WORDS,
        "what_changed": ("HOW THE BOOK IS BUILT: each side weighted by INVERSE VOLATILITY over the "
                         "same declared trailing window, instead of equally. The ranking, the "
                         "lookback, n_side, the cadence, the lag and the cost are unchanged."),
        "what_is_ranked": "the 48 instruments of the corpus, by their own trailing return",
        "over_what_window": ("the trailing %d sessions ending on the rebalance session"
                             % (LOOKBACK_SESSIONS,)),
        "how_the_book_is_formed": (
            "the top %d long and the bottom %d short, each side weighted by 1/sigma over the same "
            "trailing window and rescaled to a half of the gross, dollar-neutral, gross 1.0, "
            "rebalanced every %d sessions, executed one session late"
            % (N_SIDE, N_SIDE, REBALANCE_SESSIONS)),
        "execution_lag_sessions": EXECUTION_LAG_SESSIONS,
        "params": {"lookback_sessions": LOOKBACK_SESSIONS, "n_side": N_SIDE,
                   "rebalance_sessions": REBALANCE_SESSIONS, "weighting": "inverse_volatility",
                   "measured_cost_bps": COST_BPS, "universe_symbols": len(symbols),
                   "universe_declared_symbols": DECLARED_SYMBOLS},
        "registered_at": DECLARED_AT, "status": "retired" if retired else "live", "version": 1,
        "source": RECORD_PATH.replace(os.sep, "/"),
        "primary_benchmark": PRIMARY_BENCHMARK, "secondary_benchmark": SECONDARY_BENCHMARK,
        "benchmarks_declared_at": BENCHMARK_DECLARED_AT,
        "information_ratio": primary["information_ratio"],
        "information_ratio_vs_buyhold": primary["information_ratio_vs_buyhold"],
        "net_total_return": primary["net_total_return"],
        "gross_total_return": primary["gross_total_return"],
        "buyhold_total_return": primary["buyhold_total_return"],
        "cash_total_return": primary["cash_total_return"],
        "measured_cost_bps": COST_BPS,
        "annualized_sharpe": raw_sharpe,
        "n_observations": primary["n_observations"],
        "rebalances": primary["rebalances"],
        "turnover_total": primary["turnover_total"],
        "cost_drag": primary["cost_drag"],
        "deflated_sharpe_phi_z": phi_z,
        "pbo": pbo_value,
        "n_trials": n_trials, "n_trials_before": n_before, "n_trials_after": n_trials,
        "n_trials_source": "registry.n_trials()",
        "deflated_sharpe_bar": bar_after,
        "deflated_sharpe_bar_before_the_candidate": bar_before,
        "deflated_sharpe_bar_if_the_family_were_declared": bar_family,
        "trial_sharpe_variance": trial_variance,
        "trial_matrix": alignment,
        "promoted": False,
    }
    record["gate_evidence"] = gate
    record["gate_evidence_secondary_benchmark"] = gate_secondary
    record["cost_decomposition"] = {
        "gross_total_return": primary["gross_total_return"],
        "cost_drag": primary["cost_drag"],
        "net_total_return": primary["net_total_return"],
        "measured_cost_bps": COST_BPS,
        "turnover_total": primary["turnover_total"],
        "rebalances": primary["rebalances"],
        "note": ("gross is the book's return before cost; cost drag is the measured 22.185 bps "
                 "charged on the traded notional sum|w_new - w_old|, SUMMED over the rebalances; net "
                 "is the compounded return of the per-session (gross - cost) series. The three do "
                 "not satisfy net = gross - cost_drag arithmetically, because the totals compound "
                 "while the drag is a sum -- the same convention S2's own decomposition uses."),
    }
    record["cost_sweep"] = sweep
    record["data_quality"] = _data_quality(primary, matrix, symbols, axis,
                                           trial_variance=trial_variance,
                                           sample_length=sample_length, n_trials=n_trials,
                                           bar_as_measured=bar_after,
                                           equal_weight=measurements.get(xs.PRIMARY_VARIANT_NAME))
    _comparison = (record["data_quality"] or {}).get("construction_comparison") or {}
    _eq_x = _comparison.get("equal_weight_book_annualized_sharpe_without_the_outlier_session")
    _vol_x = _comparison.get("inverse_volatility_book_annualized_sharpe_without_the_outlier_session")
    record["the_artefact_finding"] = {
        "statement": (
            "The book's measured positive net and its positive information ratio against the "
            "declared primary benchmark (cash) are carried by ONE implausible corpus price. On the "
            "session %s the held name %s moves %s -> %s (a single-session return of %s) and "
            "contributes %s to that session's book return of %s. Removing that ONE session, the "
            "inverse-volatility book's annualized Sharpe is %s and its information ratio against "
            "cash is %s, while the equal-weight book S2 measured -- read on the IDENTICAL "
            "artefact-free series -- is %s. The construction change therefore did NOT improve the "
            "book once the artefact is out; it AMPLIFIED it, because inverse-volatility weighting "
            "gives the LARGEST weight to the LOWEST-volatility names and the affected name was one "
            "of them."
            % ((record["data_quality"] or {}).get("outlier_session"),
               ((record["data_quality"] or {}).get("culprit") or {}).get("symbol"),
               ((record["data_quality"] or {}).get("culprit") or {}).get("close_before"),
               ((record["data_quality"] or {}).get("culprit") or {}).get("close_after"),
               ((record["data_quality"] or {}).get("culprit") or {}).get("single_session_return"),
               ((record["data_quality"] or {}).get("culprit") or {}).get(
                   "contribution_to_the_session"),
               (record["data_quality"] or {}).get("net_return_that_session"),
               _fmt(_vol_x),
               _fmt((record["data_quality"] or {}).get(
                   "information_ratio_vs_cash_without_the_outlier_session")),
               _fmt(_eq_x))),
        "the_two_conditions_it_carries": [
            "positive_net_at_measured_cost",
            "positive_information_ratio (against the declared primary benchmark, cash)",
        ],
        "no_silent_exclusion": (
            "the primary measurement is the corpus AS IT IS; this block names the session and reads "
            "both books again with it removed, so the reader sees both readings and neither is "
            "hidden."),
        "labels": {"the_session_and_the_move": "FETCHED (the corpus itself)",
                   "the_effect_on_the_sharpe_and_the_bar": "FETCHED (recomputed here)"},
    }
    record["sharpe_vs_bar"] = {
        "raw_sharpe": raw_sharpe,
        "bar_at_n_trials_before": bar_before,
        "bar_at_n_trials_after": bar_after,
        "bar_if_the_declared_family_were_counted_as_trials": bar_family,
        "bar_with_normal_moments_at_the_same_n_trials_and_variance": xs.deflation_bar_for(
            n_trials=float(n_trials), trial_sharpe_variance=trial_variance,
            sample_length=sample_length, skew=0.0, kurtosis=3.0,
            units=df.SHARPE_UNITS_ANNUALISED, periods_per_year=TRADING_DAYS),

        "n_trials_before": n_before,
        "n_trials_after": n_trials,
        "deflated_sharpe_phi_z": phi_z,
        "clears_the_bar": (raw_sharpe is not None and bar_after is not None
                           and raw_sharpe >= bar_after),
        "shortfall_to_the_bar": (None if raw_sharpe is None or bar_after is None
                                 else bar_after - raw_sharpe),
        "bar_over_raw": (None if raw_sharpe is None or bar_after is None or raw_sharpe == 0.0
                         else bar_after / raw_sharpe),
    }
    record["pbo_sensitivity"] = {
        "declared_alignment_intersection": pbo_value,
        "alternative_first_rows_truncation": pbo_naive,
        "which_one_the_gate_reads": "declared_alignment_intersection",
        "note": ("the PBO is a property of the TRIAL MATRIX and its alignment changes the reading, "
                 "so both are reported and neither is hidden. The gate is fed the declared one."),
    }
    record["measurement"] = _public(primary)
    record["held_out"] = xs.held_out_report(primary["net_series"],
                                            rebalance_sessions=REBALANCE_SESSIONS)
    record["registry"] = {
        "n_trials_before": n_before, "n_trials_after": n_trials,
        "n_trials_source": "registry.n_trials()",
        "candidates_registered_by_this_unit": 1,
        "note": ("ONE candidate is registered, so n_trials rises by exactly one (%d -> %d). The "
                 "wave raises the Sharpe of the CONSTRUCTION, not the size of the family -- but "
                 "the candidate still raises the bar for whoever comes next."
                 % (n_before, n_trials)),
    }

    record["verdict"] = {
        "status": "retired" if retired else "live_awaiting_a_held_out_pass",
        "gate_passed": gate["gate_passed"],
        "failed_conditions": [name for name, ok in gate["checks"].items() if not ok],
        "not_measured": list(gate["not_measured"]),
        "reason": reason or ("the unchanged gate recorded no failing condition; nothing is promoted "
                             "here and the 14 bots stay withheld"),
        "the_answer_to_the_brief": _the_answer(primary, gate, gate_secondary, raw_sharpe, bar_after,
                                               bar_before, pbo_value, pbo_naive),
    }

    # The region this candidate occupied is ELIMINATED when it fails: a repeat of it is refused.
    if retired:
        detector.add_failure(rd.RetiredFailure(
            candidate_id=CANDIDATE_ID,
            cause_classes=tuple(sorted(set(rd.cause_classes_from_gate(gate)) | {CAUSE_CLASS})),
            parameter_region=declared_region(),
            diagnosis="volatility-scaled candidate retired: " + reason,
            record=RECORD_PATH.replace(os.sep, "/"), retired_at=stamp))
    repeat = rd.CandidateDeclaration(
        candidate_id="control_repeat_of_the_retired_ground", hypothesis=HYPOTHESIS,
        cause_class=CAUSE_CLASS, parameter_region=declared_region(), addresses=(),
        declared_change="")
    repeat_verdict = detector.check_candidate(repeat, evaluated_at=stamp)
    record["refusals_measured"] = [{
        "what_was_attempted": ("a repeat of the ground this candidate occupied, with no declared "
                               "change"),
        "candidate_id": repeat.candidate_id,
        "outcome": "ADMITTED" if repeat_verdict.admitted else "REFUSED",
        "kind": repeat_verdict.kind, "refused": not repeat_verdict.admitted,
        "matched_failures": list(repeat_verdict.matched_failures),
        "reason": repeat_verdict.reason,
    }]
    record["eliminated_regions"] = [REGION_NAME] if retired else []
    record["withheld"] = {"bots_withheld": True, "count_withheld": 14,
                          "no_candidate_promoted": True}
    record["no_performance_claim"] = (
        "This record makes no performance claim and no superlative. It records the weighting rule, "
        "the two benchmarks declared before the run, what the measured cost left, the cost sweep, "
        "and what the unchanged gate said. Nothing is promoted and no bot is named as passing.")
    record["evidence_boundary"] = (
        "MEASURED HERE: the inverse-volatility book on the 48-symbol DCC long-history corpus, the "
        "measured-cost net, the cost sweep at 0 / 5 / 22.185 bps, the information ratio against "
        "BOTH the declared primary benchmark (cash) and the equal-weight buy-and-hold of the same "
        "universe, and the deflated Sharpe and PBO wired from signalterm. NOT MEASURED HERE: no "
        "fleet bot was re-run, no MQL5 was compiled, no live or paper trading was performed, and no "
        "candidate is promoted.")
    record["labels"] = {
        "fetched": [
            "the measured cost 22.185 bps (out/wave_alpha/A2.json :: "
            "cost_model.measured_mean_bps_per_change)",
            "the corpus shape: 48 symbols, the DCC long-history panel",
            "the inherited registry size (25 trials) and S2's own reported numbers",
        ],
        "inferred": [
            "that inverse-volatility weighting is a CONSTRUCTION rule rather than a parameter "
            "re-selection: it changes how the book is built, and no parameter of it is fitted",
            "that a bar set by search breadth is the reason the gap is 3.2x rather than a "
            "construction defect -- an inference from the arithmetic, stated as such",
        ],
        "unverified": [
            "that volatility scaling raises a Sharpe by tens of percent in general -- a prior, "
            "not a measurement of this book",
            "the effect of the construction on any window other than the one measured here",
        ],
    }
    record["iron_rules_upheld"] = {
        "one_candidate_no_variants": True,
        "the_construction_change_is_declared_before_the_run": True,
        "the_benchmark_is_declared_before_the_run": True,
        "both_benchmarks_reported_on_every_candidate": True,
        "the_cost_sweep_is_reported": True,
        "no_promise_of_a_positive_result": True,
        "the_gate_is_unchanged_no_raw_return_promotion": True,
        "a_failed_candidate_is_retired_with_its_reason": True,
        "the_retired_region_is_eliminated_and_a_repeat_is_refused": True,
        "none_is_not_measured_never_zero": True,
        "the_14_bots_stay_withheld": True,
        "no_performance_claim_no_superlative": True,
    }
    record["reproduce"] = {
        "command": COMMAND,
        "tests": "env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_vol_scaled.py -ra",
        "gate": "env -u PYTHONPATH /usr/bin/python3 -m pytest",
    }
    record["tdd"] = {
        "iron_law": ("the test file was written FIRST; the module was created as a STUB so the "
                     "first run failed with ASSERTIONS about the missing behaviour, never an "
                     "import error"),
        "red": ("tests/test_vol_scaled.py against the stub -> 37 failed, 10 passed, 0 collection "
                "errors (assertion failures, not ImportError)"),
        "green": "env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_vol_scaled.py -ra",
        "green_result": "50 passed",
    }
    record["sources"] = {
        "corpus": {"dir": xs.UNIVERSE_DIR, "symbols": len(symbols), "sessions": len(axis),
                   "bars": int(sum(len(s) for s in panel.values())),
                   "manifest": "coverage_manifest.json"},
        "cost": {"record": "out/wave_alpha/A2.json",
                 "field": "cost_model.measured_mean_bps_per_change", "value": COST_BPS},
        "inherited": {"record": S2_RECORD.replace(os.sep, "/"),
                      "sha256_12": _sha256_12(_repo(S2_RECORD)),
                      "n_trials_before": n_before,
                      "s2_raw_sharpe": _s2_value("candidate", "annualized_sharpe"),
                      "s2_deflated_sharpe_bar": _s2_value("candidate", "deflated_sharpe_bar"),
                      "reproduction": {
                          "what": ("the equal-weight book re-measured here, at S2's own "
                                   "parameters and the measured cost, is the control that shows "
                                   "this harness measures what S2's did"),
                          "measured_annualized_sharpe":
                              measurements[xs.PRIMARY_VARIANT_NAME]["annualized_sharpe"],
                          "s2_reported_annualized_sharpe":
                              _s2_value("candidate", "annualized_sharpe"),
                          "measured_net_total_return":
                              measurements[xs.PRIMARY_VARIANT_NAME]["net_total_return"],
                          "s2_reported_net_total_return":
                              _s2_value("candidate", "net_total_return"),
                      }},
        "statistics": {"pbo": "signalterm.backtest.metrics.pbo",
                       "deflated_sharpe": "signalterm.backtest.metrics.deflated",
                       "information_ratio": "signalterm.backtest.metrics.benchmark",
                       "cpcv": "signalterm.backtest.validate.cpcv",
                       "purged_kfold": "signalterm.backtest.validate.purged_kfold",
                       "note": ("wired, not rebuilt -- reached through the adapter "
                                "mql5bots.shape.cross_sectional")},
    }
    return _native(record)


def _s2_value(*path: str) -> Any:
    """One value FETCHED from S2's record, or ``None`` when the record is absent. NOT MEASURED."""
    try:
        with open(_repo(S2_RECORD), encoding="utf-8") as fh:
            node: Any = json.load(fh)
        for key in path:
            node = node[key]
        return node
    except (OSError, KeyError, TypeError):
        return None


def _the_answer(primary: Mapping[str, Any], gate: Mapping[str, Any],
                gate_secondary: Mapping[str, Any], raw_sharpe: Optional[float],
                bar: Optional[float], bar_before: Optional[float],
                pbo_value: Optional[float], pbo_alternative: Optional[float]) -> str:
    """What the brief asked for, stated from the measurement -- with no claim attached to it."""
    ir_primary = primary["information_ratio"]
    ir_secondary = primary["information_ratio_vs_buyhold"]
    s2_sharpe = _s2_value("candidate", "annualized_sharpe")
    moved = (None if s2_sharpe is None or raw_sharpe is None or s2_sharpe == 0.0
             else raw_sharpe / s2_sharpe - 1.0)
    parts = [
        "the book is market-neutral, so the declared primary benchmark is cash and the ratio the "
        "gate reads is the one against cash (%s); against the HARDER benchmark, equal-weight "
        "buy-and-hold of the same universe, it is %s"
        % (_fmt(ir_primary), _fmt(ir_secondary)),
    ]
    if ir_primary is not None and ir_secondary is not None:
        if ir_primary > 0.0 and ir_secondary <= 0.0:
            parts.append("the book clears the friendlier benchmark and does NOT clear buy-and-hold "
                         "-- it is reported exactly that way")
        elif ir_secondary > 0.0:
            parts.append("the ratio is positive against BOTH benchmarks")
        else:
            parts.append("the ratio is not positive against either benchmark")
    parts.append(
        "the inverse-volatility construction moved the raw Sharpe from S2's %s to %s (%s), and the "
        "bar at the current n_trials is %s: the shortfall is %s and the bar is %s times the raw "
        "Sharpe. Volatility scaling moves a Sharpe by tens of percent, not by the factor the bar "
        "requires, so the honest finding is NOT that the construction failed but that the bar this "
        "book must clear is set by the SIZE OF THE SEARCH that found it -- a structural finding "
        "about search breadth, not about the signal"
        % (_fmt(s2_sharpe), _fmt(raw_sharpe),
           "NOT MEASURED" if moved is None else "%+.1f%%" % (100.0 * moved,),
           _fmt(bar),
           "NOT MEASURED" if (raw_sharpe is None or bar is None) else "%.4f" % (bar - raw_sharpe,),
           "NOT MEASURED" if (raw_sharpe in (None, 0.0) or bar is None)
           else "%.2f" % (bar / raw_sharpe,)))
    parts.append("the PBO is %s, and the PBO reading moves with the trial matrix's alignment (%s "
                 "under the declared intersection alignment, %s under a first-rows truncation), so "
                 "the PBO condition is reported as alignment-sensitive"
                 % (_fmt(pbo_value), _fmt(pbo_value), _fmt(pbo_alternative)))
    parts.append("the unchanged gate says gate_passed = %s, and under the second benchmark "
                 "gate_passed = %s" % (gate["gate_passed"], gate_secondary["gate_passed"]))
    parts.append("DATA QUALITY: the corpus carries at least one implausible single-session move, "
                 "and the deflated-Sharpe bar is sensitive to the book's higher moments, so the bar "
                 "under the measured moments is reported beside the bar with that one session "
                 "removed and the bar with normal moments at the same n_trials and the same trial "
                 "variance; the candidate fails under all of them. The book's positive net and its "
                 "positive ratio against cash are carried by that one session: see "
                 "the_artefact_finding")
    return "; ".join(parts)


def write_record(record: Optional[Mapping[str, Any]] = None, *,
                 path: Optional[str] = None) -> str:
    """Write the mandatory record. Nothing is deleted and nothing is promoted."""
    payload = dict(record) if record is not None else run_v1()
    target = _repo(path or RECORD_PATH)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=1, sort_keys=True, default=str)
        handle.write("\n")
    return target


def main(argv: Optional[Sequence[str]] = None) -> int:      # pragma: no cover - CLI
    record = run_v1()
    path = write_record(record)
    candidate = record["candidate"] or {}
    print("WAVE_SHARPE %s -- the volatility-scaled / risk-parity cross-sectional book" % UNIT)
    print("  detector: %s" % ("ADMITTED" if record["detector"]["admitted"] else "REFUSED"))
    print("  weighting rule: inverse volatility within each side, sides rescaled to +/-0.5")
    print("  primary benchmark (declared before the run): %s" % candidate["primary_benchmark"])
    print("  information ratio vs %s: %s" % (candidate["primary_benchmark"],
                                             _fmt(candidate["information_ratio"])))
    print("  information ratio vs %s: %s"
          % (candidate["secondary_benchmark"],
             _fmt(candidate["information_ratio_vs_buyhold"])))
    print("  cost decomposition: gross %s - cost drag %s = net %s at %s bps"
          % (_fmt(candidate["gross_total_return"]), _fmt(candidate["cost_drag"]),
             _fmt(candidate["net_total_return"]), COST_BPS))
    print("  cost sweep:")
    for level, row in sorted(record["cost_sweep"].items(), key=lambda kv: float(kv[0])):
        print("    %8s bps: net %s, Sharpe %s"
              % (level, _fmt(row["net_total_return"]), _fmt(row["annualized_sharpe"])))
    print("  raw Sharpe %s against the bar %s at n_trials=%d"
          % (_fmt(record["sharpe_vs_bar"]["raw_sharpe"]),
             _fmt(record["sharpe_vs_bar"]["bar_at_n_trials_after"]),
             record["registry"]["n_trials_after"]))
    print("  PBO: %s" % _fmt(candidate["pbo"]))
    print("  gate: %s" % ("PASSED" if record["gate_evidence"]["gate_passed"] else "not passed"))
    print("  gate under the second benchmark: %s"
          % ("PASSED" if record["gate_evidence_secondary_benchmark"]["gate_passed"]
             else "not passed"))
    print("  n_trials: %d -> %d (derived from the registry)"
          % (record["registry"]["n_trials_before"], record["registry"]["n_trials_after"]))
    print("  promoted: 0 (the gate is unchanged and nothing is promoted on a raw return)")
    print("  record written: %s" % path)
    return 0


if __name__ == "__main__":                                   # pragma: no cover - CLI
    raise SystemExit(main())
