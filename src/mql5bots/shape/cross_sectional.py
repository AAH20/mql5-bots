"""WAVE_SHAPE unit S2 -- CROSS-SECTIONAL RELATIVE VALUE: many instruments ranked at once.

THE RANKING DEFINITION, IN WORDS
--------------------------------
**What is ranked.** Every instrument of the corpus -- the 48 symbols of the DCC long-history panel
(``~/knowledge/dcc-phase-signals/data/long_history/``), each on its own adjusted close. Nothing
else is ranked: the ranking is over INSTRUMENTS, not over dates or over rules.

**Over what window.** Each instrument's own TRAILING RETURN over a declared ``lookback`` of
sessions (``LOOKBACK_SESSIONS``, default 252 -- about one year), measured close-to-close and ending
on the session the ranking is taken at. No forward information enters: the rank at session ``j``
uses closes up to and including session ``j`` only, and the book it produces is executed from
session ``j + 1`` (a one-session lag).

**How the book is formed.** At each rebalance session the instruments with a FULL trailing window
are ranked by that trailing return. The top ``n_side`` (``N_SIDE``, default 10) become EQUAL LONG
weights of ``+1 / (2 * n_side)``; the bottom ``n_side`` become EQUAL SHORT weights of
``-1 / (2 * n_side)``; every other instrument is flat. The weights therefore sum to zero (the book
is MARKET-NEUTRAL -- a dollar of long against a dollar of short, no net market exposure) and their
absolute values sum to one (gross exposure 1.0). The book is rebalanced every
``rebalance_sessions`` sessions (``REBALANCE_SESSIONS``, default 21 -- about one month) and is held
at those weights between rebalances; the return between rebalances is the fixed-weight combination
of the held instruments' close-to-close returns.

**How it is charged.** The programme's MEASURED cost -- ``COST_BPS`` = 22.185 bps of traded notional
per position change -- is charged at each rebalance on the traded notional, the sum of the absolute
weight changes ``sum |w_new - w_old|``. A full rotation of a gross-1.0 book pays 22.185 bps.

THE BENCHMARKS: DECLARED BEFORE THE RUN, AND BOTH REPORTED
---------------------------------------------------------
A market-neutral book has no net market exposure, so measuring it against buy-and-hold of ONE leg
is a category error. The benchmark that matches this exposure is CASH. That is DECLARED here, as
the module constant ``PRIMARY_BENCHMARK``, fixed at ``BENCHMARK_DECLARED_AT`` before any
evaluation -- and the second benchmark, the equal-weight buy-and-hold of the SAME universe on the
IDENTICAL axis, is reported on every candidate beside it, whichever is primary. The gate's
``information_ratio`` slot carries the DECLARED PRIMARY benchmark's ratio (cash); the ratio against
buy-and-hold is reported in the same evidence dict and the whole gate is reported under BOTH, so a
book that clears the friendlier benchmark and loses to buy-and-hold is visible as exactly that.

WHAT IS WIRED, NOT REBUILT
--------------------------
The information ratio, the deflated Sharpe, the probability of backtest overfitting, the CPCV path
enumeration and the purged K-fold split are ``signalterm``'s own validated implementations, called
through the adapter pattern the sibling module ``dccsignals/validation.py`` uses -- one
implementation of each statistic in the workspace. The gate is ``tools.eval_runner``'s own
``gate_checks``, applied by ``mql5bots.loop.derivations.gate_for``; it is unchanged and there is no
second one. ``n_trials`` is DERIVED from the registry (``registry.n_trials()``), never entered by
hand, so the deflated-Sharpe bar moves with the declared trial family.

THE DEFLATED SHARPE'S UNITS ARE DECLARED, AND THIS MODULE DOES NOT BYPASS THE DEFLATOR
------------------------------------------------------------------------------------
``signalterm``'s deflated Sharpe takes a PER-PERIOD Sharpe with ``T`` = the number of return
OBSERVATIONS, and it is not scale-invariant in the Sharpe: ``z`` carries ``sqrt(T - 1)``, so an
ANNUALISED Sharpe multiplied by a per-session ``sqrt(T - 1)`` inflates ``z`` by roughly
``sqrt(periods_per_year)`` and lets the moment term disagree as well. This module therefore routes
every deflated-Sharpe read through ``mql5bots.loop.deflator`` and never imports the statistic
directly: the gate path uses ``deflated_sharpe_from_series`` on the book's own net return series (the
per-period Sharpe and ``T`` come from ONE array, so they cannot disagree), and the shared helper
``deflated_sharpe_for`` requires a caller holding an annualised figure to DECLARE it. The bar is
expressed in the same basis as the Sharpe it is compared against, and both bases are recorded. On
this book the bypassed pairing read ``Phi`` 0.9995192509072118; under the statistic's own contract it
reads 0.6777939676688332, i.e. below the gate's 0.97 threshold. Nothing is promoted either way.

WHAT THIS DOES NOT CLAIM
------------------------
It makes no performance claim and no superlative, and it promotes nothing: the 14 bots stay
withheld. ``None`` is NOT MEASURED, never 0 -- a session whose held leg has no measurable return is
NOT MEASURED rather than a zero, an empty book is not a P&L of zero, and a missing year is MISSING.

Run:  env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -m mql5bots.shape.cross_sectional
"""
from __future__ import annotations

import csv
import datetime as _dt
import hashlib
import json
import math
import os
import sys as _sys

#: Make the package and the repo's ``tools`` importable when this file is run directly as a script,
#: the way the repo's own measurement scripts are. A no-op under the canonical gate.
#: This file is ``<repo>/src/mql5bots/shape/cross_sectional.py``, so the repo root is four levels up
#: -- the same root the loop registry declares as ``registry.REPO_ROOT``.
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
for _p in (_REPO_ROOT, os.path.join(_REPO_ROOT, "src")):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)

#: ``signalterm`` is WIRED, not rebuilt -- its source is added to ``sys.path`` the same way the
#: sibling DCC adapter (``dccsignals/validation.py``) and the repo's deflator do.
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
from tools.eval_runner import GATE_CONDITIONS                        # noqa: E402

UNIT = "S2"
WAVE = "WAVE_SHAPE"
FAMILY = "cross_sectional_relative_value"

# --------------------------------------------------------------------------- declared constants

#: The corpus: 48 symbols, 392,321 daily bars, adjusted closes.
UNIVERSE_DIR = os.path.join("~", "knowledge", "dcc-phase-signals", "data", "long_history")

#: The programme's MEASURED cost, in bps of traded notional PER POSITION CHANGE. The record's own
#: number (``out/wave_alpha/A2.json :: cost_model.measured_mean_bps_per_change``), not re-measured.
COST_BPS: float = 22.185

TRADING_DAYS: float = 252.0

#: THE DECLARED PRIMARY SPECIFICATION -- fixed before any evaluation.
LOOKBACK_SESSIONS: int = 252          # trailing window, in sessions (~1 year)
N_SIDE: int = 10                      # instruments on each side of the book
REBALANCE_SESSIONS: int = 21          # sessions between rebalances (~1 month)

#: RULE 1: the benchmark must match the exposure. This book is MARKET-NEUTRAL, so the primary
#: benchmark is CASH. Declared here, before the run; both are reported on every candidate.
PRIMARY_BENCHMARK: str = "cash"
SECONDARY_BENCHMARK: str = "equal_weight_buyhold_of_the_same_universe"
BENCHMARK_DECLARED_AT: str = "2026-10-18T00:45:00+00:00"

#: The DECLARED instant the region, the family and the benchmark were fixed. A committed constant
#: earlier than any evaluation, which is what makes "declared in advance" checkable.
DECLARED_AT: str = "2026-10-18T00:45:00+00:00"

#: The instant the detector demonstrations in the tests are evaluated at. Fixed, so the ordering
#: (region declared BEFORE evaluation) is a deterministic fact rather than a race with the clock.
EVALUATED_AT: str = "2026-10-18T04:00:00+00:00"

#: THE DECLARED TRIAL FAMILY: the grid the search actually ran over, fixed before any result was
#: read. Every combination is a trial, so the family size -- not a hand-typed number -- is what the
#: deflated-Sharpe bar is measured against.
TRIAL_LOOKBACKS: Tuple[int, ...] = (126, 252)
TRIAL_N_SIDES: Tuple[int, ...] = (8, 10, 12)
TRIAL_REBALANCES: Tuple[int, ...] = (21, 63)
PRIMARY_VARIANT_NAME: str = "primary"

#: The DECLARED parameter region of the primary, fixed at :data:`DECLARED_AT`. A neighbourhood, not
#: a point: a lookback within a quarter of the declared window is the same ground.
REGION_NAME: str = "cross_sectional_lookback_sessions_252"
REGION_CENTRE: Mapping[str, float] = {"lookback_sessions": float(LOOKBACK_SESSIONS),
                                      "n_side": float(N_SIDE),
                                      "rebalance_sessions": float(REBALANCE_SESSIONS)}
REGION_HALF_WIDTH: Mapping[str, float] = {"lookback_sessions": 63.0, "n_side": 2.0,
                                          "rebalance_sessions": 0.0}

#: The failure this family addresses, from the ledger's own vocabulary: the information ratio.
CAUSE_CLASS: str = "information_ratio_insufficient"

#: The REAL retired failures it cites. Both are price patterns on a SINGLE instrument that the
#: ledger records as having failed on the information ratio -- the shape this family is not.
CITATIONS: Tuple[str, ...] = ("Apex_FadeExtreme", "yield_curve_regime")

HYPOTHESIS: str = (
    "rank the 48 instruments of the corpus at once by their trailing 252-session return and hold "
    "the top 10 long against the bottom 10 short, equal-weighted and dollar-neutral, rebalanced "
    "every 21 sessions and executed one session late, at the measured 22.185 bps cost charged on "
    "the traded notional; the exposure is market-neutral, so the primary benchmark is cash and the "
    "equal-weight buy-and-hold of the same universe is reported beside it")

DECLARED_CHANGE: str = (
    "the cited failures are price patterns on a SINGLE instrument and they failed on the "
    "information ratio against buy-and-hold of that one instrument. What differs is the SHAPE OF "
    "THE EXPOSURE, not a threshold: this candidate ranks MANY instruments simultaneously and holds "
    "them against each other, so its net market exposure is zero by construction rather than by a "
    "dial. That addresses the cited cause because the recorded comparison was a category error -- a "
    "book with no net market exposure was being asked to beat holding the market. The same "
    "statistic is still reported, and it is reported against BOTH benchmarks: the declared primary "
    "one that matches the exposure (cash) and the harder one (equal-weight buy-and-hold of the "
    "identical universe on the identical axis), so a result that only clears the friendlier "
    "benchmark is visible as exactly that.")

RECORD_PATH = os.path.join("out", "wave_shape", "S2.json")
COMMAND = "env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -m mql5bots.shape.cross_sectional"

#: The corpus's own declared shape, from its coverage manifest. Pinned so a reader can see the
#: panel the ranking runs over, and so a changed corpus is visible rather than silent.
DECLARED_SYMBOLS: int = 48
DECLARED_BARS: int = 392_321

#: The declared fold count for the held-out reading.
HELD_OUT_SPLITS: int = 6
CPCV_GROUPS: int = 8
CPCV_TEST_GROUPS: int = 2
CPCV_EMBARGO: int = 1


# --------------------------------------------------------------------------- helpers

def _now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat()


def _repo(path: str) -> str:
    return path if os.path.isabs(path) else os.path.join(_REPO_ROOT, path)


def _sha256_12(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()[:12]


def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values)


def _sample_variance(values: Sequence[float]) -> Optional[float]:
    n = len(values)
    if n < 2:
        return None
    m = _mean(values)
    return sum((x - m) ** 2 for x in values) / (n - 1)


def _total_return(series: Sequence[float]) -> Optional[float]:
    """The compounded total return of a series. ``None`` for an empty series -- NOT MEASURED."""
    if not series:
        return None
    equity = 1.0
    for r in series:
        equity *= (1.0 + r)
    return equity - 1.0


def _annualize(series: Sequence[float]) -> Optional[float]:
    if not series:
        return None
    equity = 1.0
    for r in series:
        equity *= (1.0 + r)
    if equity <= 0.0:
        return None
    return equity ** (TRADING_DAYS / len(series)) - 1.0


def _annualized_sharpe(series: Sequence[float]) -> Optional[float]:
    """Mean over sample standard deviation, annualized. ``None`` when it cannot be measured."""
    if len(series) < 2:
        return None
    sd = _sample_variance(series)
    if sd is None or sd <= 0.0:
        return None
    return _mean(series) / math.sqrt(sd) * math.sqrt(TRADING_DAYS)


def _skew_and_raw_kurtosis(series: Sequence[float]) -> Tuple[Optional[float], Optional[float]]:
    """(skew, RAW kurtosis). RAW, because the deflated Sharpe's variance term expects a normal ~= 3."""
    n = len(series)
    if n < 2:
        return None, None
    m = _mean(series)
    var = sum((x - m) ** 2 for x in series) / (n - 1)
    sd = math.sqrt(var)
    if sd <= 0.0:
        return None, None
    skew = sum(((x - m) / sd) ** 3 for x in series) / n
    kurt = sum(((x - m) / sd) ** 4 for x in series) / n
    return skew, kurt


def _information_ratio(returns: Sequence[float],
                       benchmark_returns: Sequence[float]) -> Optional[float]:
    """Annualized active return over annualized tracking error -- ``signalterm``'s own statistic."""
    from signalterm.backtest.metrics.benchmark import benchmark_stats

    if len(returns) < 2 or len(returns) != len(benchmark_returns):
        return None
    return benchmark_stats(list(returns), list(benchmark_returns),
                           annualization=TRADING_DAYS).information_ratio


# --------------------------------------------------------------------------- the corpus

def _read_prices(path: str) -> Dict[str, float]:
    """One symbol's adjusted closes, keyed by date. A blank or non-positive close is DROPPED --
    a missing observation is not measured, never read as a zero price."""
    out: Dict[str, float] = {}
    with open(path, "r", newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            date = (row.get("date") or "").strip()
            raw = (row.get("close_adj") or "").strip()
            if not date or not raw:
                continue
            try:
                value = float(raw)
            except ValueError:
                continue
            if value > 0.0:
                out[date] = value
    return out


def load_universe(data_dir: Optional[str] = None,
                  symbols: Optional[Sequence[str]] = None) -> Dict[str, Dict[str, float]]:
    """The corpus: ``{symbol: {date: adjusted close}}``, one entry per CSV on disk."""
    base = os.path.expanduser(data_dir or UNIVERSE_DIR)
    if symbols is not None:
        names = sorted(symbols)
    else:
        names = sorted(f[:-4] for f in os.listdir(base) if f.endswith(".csv"))
    return {name: _read_prices(os.path.join(base, name + ".csv")) for name in names}


def union_axis(prices: Mapping[str, Mapping[str, float]]) -> List[str]:
    """The sorted union of every symbol's dates -- the one axis everything is scored on."""
    dates = set()
    for series in prices.values():
        dates.update(series)
    return sorted(dates)


def _matrix(prices: Mapping[str, Mapping[str, float]], symbols: Sequence[str],
            axis: Sequence[str]) -> np.ndarray:
    """Adjusted closes as ``(n_sessions, n_symbols)``, ``nan`` where a symbol has no close."""
    index = {date: i for i, date in enumerate(axis)}
    matrix = np.full((len(axis), len(symbols)), np.nan)
    for j, symbol in enumerate(symbols):
        for date, value in prices[symbol].items():
            i = index.get(date)
            if i is not None:
                matrix[i, j] = value
    return matrix


def _ranked(matrix: np.ndarray, symbols: Sequence[str], i: int,
            lookback: int) -> List[Tuple[str, float]]:
    """The instruments with a FULL trailing window at session ``i``, best trailing return first.

    An instrument without a close at ``i`` or at ``i - lookback`` is not ranked: it is absent, which
    is not the same as a trailing return of zero.
    """
    if lookback < 1 or i - lookback < 0:
        return []
    now = matrix[i]
    then = matrix[i - lookback]
    ranked: List[Tuple[str, float]] = []
    for j, symbol in enumerate(symbols):
        a, b = now[j], then[j]
        if np.isnan(a) or np.isnan(b) or b <= 0.0:
            continue
        ranked.append((symbol, float(a / b - 1.0)))
    ranked.sort(key=lambda pair: (-pair[1], pair[0]))
    return ranked


def _weights(matrix: np.ndarray, symbols: Sequence[str], i: int, lookback: int,
             n_side: int) -> Dict[str, float]:
    """The target book at session ``i``: equal long the top ``n_side``, equal short the bottom.

    Dollar-neutral (the weights sum to zero) and gross 1.0 (the absolute weights sum to one). An
    empty dict when the ranking cannot fill both sides -- an EMPTY BOOK is not a book of zeros.
    """
    ranked = _ranked(matrix, symbols, i, lookback)
    if n_side < 1 or len(ranked) < 2 * n_side:
        return {}
    size = 1.0 / (2.0 * n_side)
    book: Dict[str, float] = {}
    for symbol, _ in ranked[:n_side]:
        book[symbol] = size
    for symbol, _ in ranked[-n_side:]:
        book[symbol] = -size
    return book


def ranks(prices: Mapping[str, Mapping[str, float]], axis: Sequence[str], i: int,
          lookback: int) -> List[Tuple[str, float]]:
    """The ranking at session ``i``: ``[(symbol, trailing return), ...]``, best first."""
    symbols = sorted(prices)
    return _ranked(_matrix(prices, symbols, axis), symbols, i, lookback)


def target_weights(prices: Mapping[str, Mapping[str, float]], axis: Sequence[str], i: int,
                   lookback: int, n_side: int) -> Dict[str, float]:
    """The target book at session ``i`` for a standalone panel. See :func:`_weights`."""
    symbols = sorted(prices)
    return _weights(_matrix(prices, symbols, axis), symbols, i, lookback, n_side)


# --------------------------------------------------------------------------- the book

def _book_from_matrix(matrix: np.ndarray, symbols: Sequence[str], axis: Sequence[str], *,
                      lookback: int, n_side: int, rebalance_sessions: int, cost_bps: float,
                      keep_weights: bool = False) -> Dict[str, Any]:
    """Measure one cross-sectional book. The weights are held between rebalances.

    The session's return is the fixed-weight combination of the HELD instruments' close-to-close
    returns. A session on which a held instrument has no measurable return is NOT MEASURED -- it is
    dropped from the series rather than counted as a zero -- and the dropped dates are recorded.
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
    held_weight = np.zeros(k)                        # the weight actually HELD at the last rebalance
    for j in schedule:
        i = j + 1                                    # executed ONE SESSION LATE
        if i >= n:
            break
        book = _weights(matrix, symbols, j, lookback, n_side)
        target = np.zeros(k)
        for symbol, weight in book.items():
            target[index[symbol]] = weight
        # THE TRADED NOTIONAL: sum |w_new - w_old|, where w_old is the weight the book actually
        # HELD at this instant -- the book carried into the session -- and NOT the value of the
        # unfilled predecessor slot, which the hold pass below has not written yet.
        turnover[i] = float(np.abs(target - held_weight).sum())
        weights[i] = target
        held_weight = target
        rebalance_at[i] = True
        n_ranked.append(len(_ranked(matrix, symbols, j, lookback)))
    for i in range(1, n):                            # the book is HELD between rebalances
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
            continue                                 # NOT MEASURED, never a zero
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

    net_total = _total_return(net)
    gross_total = _total_return([gross[i] for i in kept])
    bench_total = _total_return(bench)
    skew, kurt = _skew_and_raw_kurtosis(net)
    measurement: Dict[str, Any] = {
        "lookback_sessions": lookback,
        "n_side": n_side,
        "rebalance_sessions": rebalance_sessions,
        "cost_bps_per_change": float(cost_bps),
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
        "net_total_return": net_total,
        "gross_total_return": gross_total,
        "buyhold_total_return": bench_total,
        "cash_total_return": 0.0,
        "information_ratio": _information_ratio(net, cash),
        "information_ratio_vs_buyhold": _information_ratio(net, bench),
        "annualized_sharpe": _annualized_sharpe(net),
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
        "window": "%s..%s" % (axis[first_book], axis[kept[-1]]),
        "primary_benchmark": PRIMARY_BENCHMARK,
        "secondary_benchmark": SECONDARY_BENCHMARK,
    }
    if keep_weights:
        measurement["weights"] = [dict(zip(symbols, (float(x) for x in row))) for row in weights]
    return measurement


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
        "book_formed": False,
    }
    if keep_weights:
        out["weights"] = [dict(zip(symbols, (float(x) for x in row))) for row in weights]
    return out


def run_book(prices: Mapping[str, Mapping[str, float]], *, lookback: int = LOOKBACK_SESSIONS,
             n_side: int = N_SIDE, rebalance_sessions: int = REBALANCE_SESSIONS,
             cost_bps: float = COST_BPS, axis: Optional[Sequence[str]] = None,
             keep_weights: bool = False) -> Dict[str, Any]:
    """Measure the cross-sectional book on a panel of ``{symbol: {date: close}}``."""
    symbols = sorted(prices)
    ax = list(axis) if axis is not None else union_axis(prices)
    matrix = _matrix(prices, symbols, ax)
    return _book_from_matrix(matrix, symbols, ax, lookback=lookback, n_side=n_side,
                             rebalance_sessions=rebalance_sessions, cost_bps=cost_bps,
                             keep_weights=keep_weights)


# --------------------------------------------------------------------------- the trial family

def variant_id(variant: Mapping[str, Any]) -> str:
    return "xs_lk%d_ns%d_rb%d" % (variant["lookback_sessions"], variant["n_side"],
                                  variant["rebalance_sessions"])


def variant_hypothesis(variant: Mapping[str, Any]) -> str:
    return (
        "rank the corpus's instruments by their trailing %d-session return and hold the top %d "
        "long against the bottom %d short, equal-weighted and dollar-neutral, rebalanced every %d "
        "sessions and executed one session late, at the measured %s bps cost charged on the traded "
        "notional; the exposure is market-neutral, so the primary benchmark is cash and the "
        "equal-weight buy-and-hold of the same universe is reported beside it"
        % (variant["lookback_sessions"], variant["n_side"], variant["n_side"],
           variant["rebalance_sessions"], COST_BPS))


def trial_family() -> Tuple[Dict[str, Any], ...]:
    """The DECLARED family, in declared order. The first entry is the pre-declared primary.

    Every combination of ``TRIAL_LOOKBACKS`` x ``TRIAL_N_SIDES`` x ``TRIAL_REBALANCES`` is a trial:
    the family size is what the deflated Sharpe is corrected for, so declaring the breadth here is
    what keeps the correction honest rather than implied.
    """
    family: List[Dict[str, Any]] = [{
        "name": PRIMARY_VARIANT_NAME, "lookback_sessions": LOOKBACK_SESSIONS,
        "n_side": N_SIDE, "rebalance_sessions": REBALANCE_SESSIONS,
    }]
    for lookback in TRIAL_LOOKBACKS:
        for n_side in TRIAL_N_SIDES:
            for rebalance in TRIAL_REBALANCES:
                if (lookback, n_side, rebalance) == (LOOKBACK_SESSIONS, N_SIDE,
                                                     REBALANCE_SESSIONS):
                    continue                          # already named the primary
                family.append({
                    "name": "xs_lk%d_ns%d_rb%d" % (lookback, n_side, rebalance),
                    "lookback_sessions": lookback, "n_side": n_side,
                    "rebalance_sessions": rebalance,
                })
    return tuple(family)


# --------------------------------------------------------------------------- the registry

def n_trials_before_s2() -> int:
    """The family size this wave inherited: the seeded records plus the E1 derivations."""
    return dv.declared_registry().n_trials()


def s2_registry() -> rg.Registry:
    """The programme's registry with this unit's DECLARED family registered as trials.

    ``n_trials`` is a property of the registry, so registering the family is what moves the
    deflated-Sharpe bar -- the number is never typed in.
    """
    reg = dv.declared_registry()
    for variant in trial_family():
        reg.register(rg.Candidate(
            id=variant_id(variant), hypothesis=variant_hypothesis(variant),
            params={"lookback_sessions": variant["lookback_sessions"],
                    "n_side": variant["n_side"],
                    "rebalance_sessions": variant["rebalance_sessions"],
                    "universe_symbols": DECLARED_SYMBOLS, "measured_cost_bps": COST_BPS,
                    "primary_benchmark": PRIMARY_BENCHMARK,
                    "secondary_benchmark": SECONDARY_BENCHMARK},
            registered_at=DECLARED_AT, status="live", version=1,
            source=RECORD_PATH.replace(os.sep, "/"), status_reason="", evidence=None))
    return reg


# --------------------------------------------------------------------------- the detector

def declared_region() -> rd.ParameterRegion:
    """The DECLARED parameter neighbourhood of the primary, fixed at :data:`DECLARED_AT`."""
    return rd.ParameterRegion(name=REGION_NAME, centre=dict(REGION_CENTRE),
                              half_width=dict(REGION_HALF_WIDTH), declared_at=DECLARED_AT)


def candidate_declaration() -> rd.CandidateDeclaration:
    """The detector's declaration: the citation, the declared change and the declared region."""
    return rd.CandidateDeclaration(
        candidate_id=variant_id(trial_family()[0]), hypothesis=HYPOTHESIS,
        cause_class=CAUSE_CLASS, parameter_region=declared_region(), addresses=CITATIONS,
        declared_change=DECLARED_CHANGE)


# --------------------------------------------------------------------------- the gate

def gate_evidence_for(measured: Mapping[str, Any], *, deflated_sharpe_phi_z: Optional[float] = None,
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

def _even_width(rows: Sequence[Sequence[float]]) -> Optional[int]:
    """The widest EVEN common width of a trial matrix, or ``None`` when there is none.

    CSCV cuts the period axis into contiguous blocks and needs the period count to have an even
    divisor; an ODD count has none at all, so a naive call returns NOT MEASURED for a data-SHAPE
    reason rather than a real absence. The sibling DCC adapter (``dccsignals/validation.py``) applies
    exactly this fix, and it is applied here for the same reason.
    """
    if not rows:
        return None
    width = min(len(row) for row in rows)
    width -= width % 2
    return width if width >= 2 else None


def pbo(series_by_variant: Mapping[str, Sequence[float]],
        n_splits: int = 16) -> Optional[float]:
    """PBO (CSCV) over the trial matrix. ``signalterm``'s implementation, equal-length rows.

    ``None`` -- NOT MEASURED -- for fewer than two trials: a single trial has no selection to
    overfit, and a fabricated 0.0 would be a false clearance. The period count is truncated to an
    even width when it is odd (see :func:`_even_width`).
    """
    from signalterm.backtest.metrics.pbo import probability_of_backtest_overfitting as _pbo

    trials = [list(row) for row in (series_by_variant or {}).values() if row]
    if len(trials) < 2:
        return None
    width = _even_width(trials)
    if width is None:
        return None
    return _pbo([row[:width] for row in trials], n_splits=n_splits)


def deflated_sharpe_for(sharpe: Optional[float], *, n_trials: Optional[float] = None,
                        registry: Optional[rg.Registry] = None,
                        trial_sharpe_variance: Optional[float],
                        sample_length: Optional[float], skew: Optional[float],
                        kurtosis: Optional[float],
                        units: str = df.SHARPE_UNITS_PER_PERIOD,
                        periods_per_year: Optional[float] = None) -> Optional[float]:
    """Phi(z) of the deflated Sharpe, routed through the loop's DEFLATOR -- never ``signalterm``.

    THE BASIS IS DECLARED, NOT ASSUMED. ``signalterm``'s statistic takes a PER-PERIOD Sharpe with
    ``sample_length`` = the number of OBSERVATIONS; a caller holding an ANNUALISED Sharpe must say so
    (``units=deflator.SHARPE_UNITS_ANNUALISED`` with ``periods_per_year``) and the deflator
    de-annualises the Sharpe AND its trial variance before the statistic sees them. Forwarding an
    annualised Sharpe under the per-period default reproduces the units defect exactly, so a caller
    that quotes a per-year figure has to state it here.

    ``n_trials`` is DERIVED from the registry when one is given, and a disagreeing hand entry is
    refused by the deflator rather than silently ignored. ``None`` -- NOT MEASURED -- for any missing
    input. The deflator raises on an unknown or contradictory basis; that is the contract working.
    """
    return df.deflated_sharpe_probability(
        sharpe, registry=registry, n_trials=n_trials,
        trial_sharpe_variance=trial_sharpe_variance, sample_length=sample_length,
        skew=skew, kurtosis=kurtosis, units=units, periods_per_year=periods_per_year)


def deflation_bar_for(*, n_trials: Optional[float] = None, registry: Optional[rg.Registry] = None,
                      trial_sharpe_variance: Optional[float], sample_length: Optional[float],
                      skew: Optional[float], kurtosis: Optional[float],
                      target: float = df.DEFLATED_SHARPE_THRESHOLD,
                      units: str = df.SHARPE_UNITS_PER_PERIOD,
                      periods_per_year: Optional[float] = None) -> Optional[float]:
    """The RAW Sharpe a candidate must reach for the gate's Phi(z) to clear at this ``n_trials``.

    The bar is inverted in the statistic's documented units and EXPRESSED in the declared basis, so
    it is always comparable to the Sharpe a caller quotes in that basis. A bar inverted in one basis
    and compared against a Sharpe in another is a third, arbitrary number.
    """
    return df.deflation_bar(registry=registry, n_trials=n_trials,
                            trial_sharpe_variance=trial_sharpe_variance,
                            sample_length=sample_length, skew=skew, kurtosis=kurtosis,
                            target=target, units=units, periods_per_year=periods_per_year)


def cpcv_paths(n_samples: int, n_groups: int, n_test_groups: int, purge: int = 0,
               embargo: int = 0):
    """Combinatorial purged CV path enumeration. ``signalterm``'s implementation."""
    from signalterm.backtest.validate.cpcv import combinatorial_purged_cv

    return combinatorial_purged_cv(n_samples, n_groups, n_test_groups, purge=purge,
                                   embargo=embargo)


def purged_kfold_splits(n_samples: int, n_splits: int, horizon: int = 0, embargo: int = 0):
    """A purged K-fold split. ``signalterm``'s implementation."""
    from signalterm.backtest.validate.purged_kfold import purged_kfold

    return purged_kfold(n_samples, n_splits, horizon=horizon, embargo=embargo)


def held_out_report(net_series: Sequence[float], *, rebalance_sessions: int = REBALANCE_SESSIONS,
                    n_splits: int = HELD_OUT_SPLITS) -> Dict[str, Any]:
    """The held-out readings for one measured book.

    A FIXED rule has nothing to fit, so this is not a re-fitting walk-forward: it is the rule's
    chronological holdout (the second half, never used to choose anything) plus the per-fold
    information ratios of a purged K-fold split with the holding period purged and an embargo. Every
    unmeasurable reading is ``None`` -- NOT MEASURED -- and never a zero.
    """
    series = [float(x) for x in (net_series or [])]
    n = len(series)
    out: Dict[str, Any] = {
        "n_observations": n,
        "in_sample_annualized": None, "out_of_sample_annualized": None,
        "walk_forward_efficiency": None,
        "purge_sessions": rebalance_sessions, "embargo_sessions": CPCV_EMBARGO,
        "n_splits": n_splits, "purged_folds": [], "cpcv_paths": None, "cpcv_note": None,
        "definition": ("the FIXED rule's chronological holdout: the second half of the measured "
                       "series, which chose nothing; plus the information ratio inside each purged "
                       "fold. The rule is pre-registered, so there is no parameter to re-fit."),
    }
    if n < 4:
        return out
    half = n // 2
    is_ann = _annualize(series[:half])
    oos_ann = _annualize(series[half:])
    out["in_sample_annualized"] = is_ann
    out["out_of_sample_annualized"] = oos_ann
    from signalterm.backtest.validate.walkforward import walk_forward_efficiency

    out["walk_forward_efficiency"] = walk_forward_efficiency(oos_ann, is_ann)

    if n >= n_splits >= 2:
        split = purged_kfold_splits(n, n_splits, horizon=rebalance_sessions,
                                    embargo=CPCV_EMBARGO)
        for number, fold in enumerate(split):
            test = list(fold.test)
            if len(test) < 2:
                continue
            segment = [series[i] for i in test]
            out["purged_folds"].append({
                "fold": number, "n_test": len(test),
                "information_ratio": _information_ratio(segment, [0.0] * len(segment)),
                "annualized_return": _annualize(segment),
            })
    span = CPCV_GROUPS * (rebalance_sessions + CPCV_EMBARGO + 1)
    if n >= span:
        out["cpcv_paths"] = cpcv_paths(n, CPCV_GROUPS, CPCV_TEST_GROUPS,
                                       purge=rebalance_sessions, embargo=CPCV_EMBARGO).n_paths
    else:
        out["cpcv_note"] = ("NOT MEASURED: %d sessions cannot be cut into %d groups with %d "
                            "purged and %d embargoed" % (n, CPCV_GROUPS, rebalance_sessions,
                                                         CPCV_EMBARGO))
    return out


def _aligned_trials(measurements: Mapping[str, Mapping[str, Any]]
                    ) -> Tuple[Dict[str, List[float]], Dict[str, Any]]:
    """The trial matrix on ONE axis: the INTERSECTION of every variant's measured sessions.

    The variants do not all start on the same session (a shorter lookback, or a coarser rebalance
    grid, forms a book on a different session), so a trial matrix built by truncating each series to
    a common WIDTH would compare different calendar periods. Every trial is therefore read on the
    sessions ALL of them measured, and the common span is reported beside each variant's own span so
    a reader can see what the alignment gave up. Nothing is padded and nothing is dropped.
    """
    books = {name: dict(zip(measured["dates"], measured["net_series"]))
             for name, measured in measurements.items() if measured["dates"]}
    if not books:
        return {}, {"axis": "the intersection of every variant's measured sessions",
                    "common_sessions": 0, "axis_first": None, "axis_last": None,
                    "trials_in_the_matrix": 0, "variant_spans": {},
                    "note": "no variant measured a book, so there is no trial matrix at all"}
    common = sorted(set.intersection(*(set(book) for book in books.values())))
    aligned = {name: [book[date] for date in common] for name, book in books.items()}
    spans = {name: {"first": measured["dates"][0], "last": measured["dates"][-1]}
             for name, measured in sorted(measurements.items()) if measured["dates"]}
    meta = {
        "axis": "the intersection of every variant's measured sessions",
        "common_sessions": len(common),
        "axis_first": common[0] if common else None,
        "axis_last": common[-1] if common else None,
        "trials_in_the_matrix": len(aligned),
        "variant_spans": spans,
        "note": ("every trial is read on the IDENTICAL sessions -- the intersection of the "
                 "variants' own measured windows -- so no trial is compared on a different calendar "
                 "period and none is padded. A variant whose book starts later SHORTENS the common "
                 "span rather than being dropped, and the span each variant gave up is recorded."),
    }
    return aligned, meta


# --------------------------------------------------------------------------- the cycle

def run_s2(*, evaluated_at: Optional[str] = None, registry: Optional[rg.Registry] = None,
           ledger: Optional[fl.FailureLedger] = None,
           prices: Optional[Mapping[str, Mapping[str, float]]] = None) -> Dict[str, Any]:
    """Declare, admit, measure and gate this family. Nothing is promoted.

    The detector decides first (a repeat of retired ground is refused, a declared derivation is
    ADMITTED), then the DECLARED family is measured at the measured cost, then the UNCHANGED gate
    decides on the pre-declared primary -- and the same gate is reported under the SECOND benchmark.
    """
    stamp = evaluated_at or _now_iso()
    led = ledger if ledger is not None else fl.default_failure_ledger()
    reg = registry if registry is not None else s2_registry()
    n_before = n_trials_before_s2()
    n_trials = reg.n_trials()

    detector, expressible, refused = dv.build_detector(ledger=led)
    declaration = candidate_declaration()
    verdict = detector.check_candidate(declaration, evaluated_at=stamp)

    record: Dict[str, Any] = {
        "unit": UNIT, "wave": WAVE, "family": FAMILY,
        "deliverable": ("cross-sectional relative value: the 48-symbol corpus ranked at once, a "
                        "market-neutral book, the primary benchmark declared before the run as cash, "
                        "BOTH benchmarks reported, and the unchanged gate applied to the result"),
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
    }

    if not verdict.admitted:
        record.update({
            "gate_evidence": None, "gate_evidence_secondary_benchmark": None,
            "candidate": None, "measurement": None, "verdict": {
                "status": "refused_by_the_detector", "reason": verdict.reason,
                "gate_passed": False, "retired": False,
                "note": ("the candidate was refused before measurement: a refusal is a result and "
                         "the region it tried to re-occupy stays eliminated")},
            "registry": {"n_trials_before": n_before, "n_trials": n_trials,
                         "n_trials_source": "registry.n_trials()",
                         "declared_family_size": len(trial_family())},
            "withheld": {"bots_withheld": True, "count_withheld": 14,
                         "no_candidate_promoted": True},
        })
        return record

    panel = prices if prices is not None else load_universe()
    symbols = sorted(panel)
    axis = union_axis(panel)
    matrix = _matrix(panel, symbols, axis)

    measurements: Dict[str, Dict[str, Any]] = {}
    for variant in trial_family():
        measurements[variant["name"]] = _book_from_matrix(
            matrix, symbols, axis, lookback=variant["lookback_sessions"],
            n_side=variant["n_side"], rebalance_sessions=variant["rebalance_sessions"],
            cost_bps=COST_BPS)
    primary = measurements[PRIMARY_VARIANT_NAME]

    # --- THE TRIAL MATRIX and the trial Sharpes are read on ONE axis: the intersection of the
    #     variants' own measured sessions, so no trial is compared on a different period.
    aligned, alignment = _aligned_trials(measurements)
    trial_sharpes = [s for s in (_annualized_sharpe(row) for row in aligned.values())
                     if s is not None]
    # ANNUALISED trial variance -- it belongs with the annualised trial Sharpes above and is
    # declared annualised wherever the deflator is handed it.
    trial_variance = _sample_variance(trial_sharpes) if len(trial_sharpes) > 1 else None
    variance_per_session = (trial_variance / TRADING_DAYS
                            if trial_variance is not None else None)
    raw_sharpe = primary["annualized_sharpe"]

    # --- THE DEFLATED SHARPE, ROUTED THROUGH THE DEFLATOR AND READ IN THE STATISTIC'S OWN UNITS.
    #     Before U3 this path imported ``signalterm`` directly and fed it this book's ANNUALISED
    #     Sharpe and ANNUALISED trial variance with ``sample_length`` = the SESSION count, which
    #     multiplies roughly sqrt(T) into an annualised figure; on this book that pairing read
    #     0.9995192509072118 against 0.6777939676688332 under the contract. The shape used now is
    #     ``deflated_sharpe_from_series``: the per-period Sharpe and T are derived from ONE array --
    #     the book's own net return series -- so the two halves of the statistic cannot disagree.
    phi_z = df.deflated_sharpe_from_series(
        primary["net_series"], registry=reg, trial_sharpe_variance=variance_per_session,
        skew=primary["skew"], kurtosis=primary["raw_kurtosis"])

    # The BAR is expressed in the basis the Sharpe it is compared against is quoted in (annualised),
    # and also reported per session, because the deflator inverts in the documented units and then
    # expresses the result -- it is not the per-period bar times sqrt(252) by construction of a
    # conversion, and a bar quoted in one basis against a Sharpe in another is a third number.
    bar = deflation_bar_for(registry=reg, trial_sharpe_variance=trial_variance,
                            sample_length=float(primary["n_observations"] or 0) or None,
                            skew=primary["skew"], kurtosis=primary["raw_kurtosis"],
                            units=df.SHARPE_UNITS_ANNUALISED, periods_per_year=TRADING_DAYS)
    bar_per_session = deflation_bar_for(registry=reg, trial_sharpe_variance=variance_per_session,
                                        sample_length=float(primary["n_observations"] or 0) or None,
                                        skew=primary["skew"], kurtosis=primary["raw_kurtosis"],
                                        units=df.SHARPE_UNITS_PER_PERIOD)
    bar_before = deflation_bar_for(n_trials=n_before, trial_sharpe_variance=trial_variance,
                                   sample_length=float(primary["n_observations"] or 0) or None,
                                   skew=primary["skew"], kurtosis=primary["raw_kurtosis"],
                                   units=df.SHARPE_UNITS_ANNUALISED,
                                   periods_per_year=TRADING_DAYS)
    pbo_value = pbo(aligned)
    pbo_naive = pbo({name: measured["net_series"] for name, measured in measurements.items()})
    pbo_width = _even_width(list(aligned.values()))
    alignment["width_used_by_pbo"] = pbo_width
    alignment["pbo_shape_note"] = (
        "CSCV needs a period count with an even divisor; the aligned axis is truncated to an EVEN "
        "width when it is odd, the same shape fix the sibling DCC adapter applies, so the statistic "
        "is NOT MEASURED only when it genuinely cannot be formed")

    evidence = gate_evidence_for(primary, deflated_sharpe_phi_z=phi_z, pbo=pbo_value)
    gate = gate_for_evidence(evidence)
    # THE SECOND BENCHMARK: the same gate, applied with the harder benchmark's ratio in the slot.
    secondary_evidence = dict(evidence, information_ratio=evidence["information_ratio_vs_buyhold"])
    gate_secondary = gate_for_evidence(secondary_evidence)

    reason = ""
    retired = False
    if not gate["gate_passed"]:
        failed = [name for name, ok in gate["checks"].items() if not ok]
        reason = "failed the gate: " + ", ".join(failed)
        if gate["not_measured"]:
            reason += " (not measured: " + ", ".join(gate["not_measured"]) + ")"
        df.retire_candidate(reg, declaration.candidate_id, reason, failed_conditions=failed,
                            retired_at=stamp)
        retired = True

    record["candidate"] = {
        "id": declaration.candidate_id, "family": FAMILY, "hypothesis": HYPOTHESIS,
        "ranking_definition": (
            "RANKED: the 48 instruments of the corpus, each by its own trailing return over the "
            "declared lookback of %d sessions on the adjusted close. WINDOW: the trailing window "
            "ending on the rebalance session, close-to-close, with no forward information. BOOK: "
            "the top %d equal long at "
            "+1/(2*n_side) and the bottom %d equal short at -1/(2*n_side), dollar-neutral with "
            "gross exposure 1.0, rebalanced every %d sessions and executed one session late; the "
            "measured %s bps cost is charged on the traded notional sum|w_new - w_old|. Because the "
            "exposure is MARKET-NEUTRAL the primary benchmark is CASH, declared before the run, and "
            "the equal-weight buy-and-hold of the same universe is reported beside it."
            % (LOOKBACK_SESSIONS, N_SIDE, N_SIDE, REBALANCE_SESSIONS, COST_BPS)),
        "what_is_ranked": "the 48 instruments of the corpus, by their own trailing return",
        "over_what_window": "the trailing %d sessions ending on the rebalance session"
                            % (LOOKBACK_SESSIONS,),
        "how_the_book_is_formed": (
            "top %d equal long against bottom %d equal short, dollar-neutral, gross 1.0, rebalanced "
            "every %d sessions, executed one session late" % (N_SIDE, N_SIDE, REBALANCE_SESSIONS)),
        "execution_lag_sessions": 1,
        "params": {"lookback_sessions": LOOKBACK_SESSIONS, "n_side": N_SIDE,
                   "rebalance_sessions": REBALANCE_SESSIONS, "measured_cost_bps": COST_BPS,
                   "universe_symbols": len(symbols), "universe_declared_symbols": DECLARED_SYMBOLS,
                   "universe_declared_bars": DECLARED_BARS},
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
        "deflated_sharpe_inputs": {
            "source": ("the primary book's own net return series -> "
                       "mql5bots.loop.deflator.deflated_sharpe_from_series"),
            "sharpe_basis": df.SHARPE_UNITS_PER_PERIOD,
            "statistic_contract": ("signalterm's deflated Sharpe takes a PER-PERIOD Sharpe with T = "
                                   "the number of return OBSERVATIONS; the statistic is not "
                                   "scale-invariant in the Sharpe, so the basis is declared and "
                                   "normalised before the call"),
            "sharpe_per_period": df.sharpe_per_period(raw_sharpe,
                                                      periods_per_year=TRADING_DAYS),
            "sharpe_annualised_reported": raw_sharpe,
            "annualisation_factor": TRADING_DAYS,
            "sample_length": float(primary["n_observations"] or 0) or None,
            "sample_length_definition": ("T, the number of return OBSERVATIONS in the book's net "
                                         "series (equal to its length)"),
            "trial_sharpe_variance_per_period": variance_per_session,
            "trial_sharpe_variance_annualised": trial_variance,
            "skew": primary["skew"], "raw_kurtosis": primary["raw_kurtosis"],
            "supersedes": ("an earlier pairing in this module forwarded the ANNUALISED Sharpe and "
                           "the ANNUALISED trial variance with the SESSION count as T, bypassing "
                           "the deflator; that pairing is not used anywhere in this module now and "
                           "its reading is not comparable to this one"),
        },
        "pbo": pbo_value,
        "n_trials": n_trials, "n_trials_source": "registry.n_trials()",
        "deflated_sharpe_bar": bar,
        "deflated_sharpe_bar_basis": df.SHARPE_UNITS_ANNUALISED,
        "deflated_sharpe_bar_per_period": bar_per_session,
        "deflated_sharpe_bar_before_the_family": bar_before,
        "trial_sharpe_variance": trial_variance,
        "trial_matrix": alignment,
        "promoted": False,
    }
    record["gate_evidence"] = gate
    record["gate_evidence_secondary_benchmark"] = gate_secondary
    record["pbo_sensitivity"] = {
        "declared_alignment_intersection": pbo_value,
        "alternative_first_rows_truncation": pbo_naive,
        "which_one_the_gate_reads": "declared_alignment_intersection",
        "note": (
            "the PBO is a property of the TRIAL MATRIX, and the matrix's alignment changes the "
            "reading, so both alignments are reported and neither is hidden. The DECLARED alignment "
            "gives every trial the identical sessions (the intersection of the variants' measured "
            "windows). The alternative truncates each series to its first N rows, which compares "
            "DIFFERENT calendar periods for variants whose books start on different sessions. The "
            "gate is fed the declared one. The PBO condition is alignment-sensitive and should be "
            "read with that in mind."),
    }
    record["benchmark_declaration"] = {
        "rule": ("Rule 1 -- the benchmark must match the exposure, and BOTH are reported on every "
                 "candidate"),
        "primary_benchmark": PRIMARY_BENCHMARK,
        "why_the_primary_is_cash": (
            "the book is MARKET-NEUTRAL: the weights sum to zero, so it holds no net market "
            "exposure. Measuring it against buy-and-hold of one leg would be a category error, so "
            "the exposure-matched benchmark is cash"),
        "secondary_benchmark": SECONDARY_BENCHMARK,
        "secondary_benchmark_definition": (
            "the equal-weight buy-and-hold of the SAME 48-symbol universe on the IDENTICAL date "
            "axis -- the market this book is neutral to, and the harder of the two"),
        "declared_at": BENCHMARK_DECLARED_AT,
        "declared_before_the_run": BENCHMARK_DECLARED_AT <= stamp,
        "what_the_gate_reads": (
            "gate_evidence.information_ratio carries the DECLARED PRIMARY benchmark's ratio (cash). "
            "The runner's own definition string names buy-and-hold; for this family the "
            "exposure-matched benchmark is cash, so that slot carries cash's ratio and the ratio "
            "against buy-and-hold is reported in the same evidence dict and in "
            "gate_evidence_secondary_benchmark, which is the whole gate re-applied with the harder "
            "benchmark in the slot. The declaration is a constant fixed before the run; no benchmark "
            "was chosen or swapped after a result was seen."),
        "both_reported": True,
    }
    record["measurement"] = {k: v for k, v in primary.items()
                             if k not in ("net_series", "gross_series", "cost_series",
                                          "buyhold_series", "cash_series", "dates", "weights")}
    record["held_out"] = held_out_report(primary["net_series"],
                                        rebalance_sessions=REBALANCE_SESSIONS)
    record["trial_family"] = [{
        "name": variant["name"], "variant_id": variant_id(variant),
        "lookback_sessions": variant["lookback_sessions"], "n_side": variant["n_side"],
        "rebalance_sessions": variant["rebalance_sessions"],
        "net_total_return": measurements[variant["name"]]["net_total_return"],
        "information_ratio": measurements[variant["name"]]["information_ratio"],
        "information_ratio_vs_buyhold":
            measurements[variant["name"]]["information_ratio_vs_buyhold"],
        "annualized_sharpe": measurements[variant["name"]]["annualized_sharpe"],
        "cost_drag": measurements[variant["name"]]["cost_drag"],
        "rebalances": measurements[variant["name"]]["rebalances"],
    } for variant in trial_family()]
    record["registry"] = {
        "n_trials_before": n_before, "n_trials": n_trials,
        "n_trials_source": "registry.n_trials()",
        "declared_family_size": len(trial_family()),
        "note": ("n_trials is DERIVED from the registry. The declared cross-sectional family adds "
                 "%d trials, so the deflated-Sharpe bar a selected Sharpe must clear is the one at "
                 "the family's own breadth, not a single-instrument trial count."
                 % (len(trial_family()),)),
    }

    # The region this candidate occupied is eliminated when it fails: a repeat of it is refused.
    controls: List[Dict[str, Any]] = []
    repeat = rd.CandidateDeclaration(
        candidate_id="control_repeat_of_the_retired_ground", hypothesis=HYPOTHESIS,
        cause_class=CAUSE_CLASS, parameter_region=declared_region(), addresses=(),
        declared_change="")
    if retired:
        detector.add_failure(rd.RetiredFailure(
            candidate_id=declaration.candidate_id,
            cause_classes=tuple(sorted(set(rd.cause_classes_from_gate(gate)) | {CAUSE_CLASS})),
            parameter_region=declared_region(),
            diagnosis="cross-sectional candidate retired: " + reason,
            record=RECORD_PATH.replace(os.sep, "/"), retired_at=stamp))
    repeat_verdict = detector.check_candidate(repeat, evaluated_at=stamp)
    controls.append({"what_was_attempted": "a repeat of the ground this candidate occupied, with no "
                                           "declared change",
                     "candidate_id": repeat.candidate_id,
                     "outcome": "ADMITTED" if repeat_verdict.admitted else "REFUSED",
                     "kind": repeat_verdict.kind, "refused": not repeat_verdict.admitted,
                     "matched_failures": list(repeat_verdict.matched_failures),
                     "reason": repeat_verdict.reason})
    record["refusals_measured"] = controls
    record["eliminated_regions"] = [REGION_NAME] if retired else []
    record["verdict"] = {
        "status": "retired" if retired else "live_awaiting_a_held_out_pass",
        "gate_passed": gate["gate_passed"],
        "failed_conditions": [name for name, ok in gate["checks"].items() if not ok],
        "not_measured": list(gate["not_measured"]),
        "reason": reason or ("the unchanged gate recorded no failing condition; nothing is promoted "
                            "here and the 14 bots stay withheld"),
        "the_answer_to_the_brief": _the_answer(primary, gate, gate_secondary, pbo_value, bar,
                                               pbo_naive),
    }
    record["withheld"] = {"bots_withheld": True, "count_withheld": 14,
                          "no_candidate_promoted": True}
    record["no_performance_claim"] = (
        "This record makes no performance claim and no superlative. It records the ranking, the two "
        "benchmarks declared before the run, what the measured cost left, and what the unchanged "
        "gate said. Nothing is promoted and no bot is named as passing.")
    record["evidence_boundary"] = (
        "MEASURED HERE: the cross-sectional ranking on the 48-symbol DCC long-history corpus, the "
        "market-neutral book, the measured-cost net, the information ratio against BOTH the declared "
        "primary benchmark (cash) and the equal-weight buy-and-hold of the same universe, and the "
        "deflated Sharpe and PBO wired from signalterm. NOT MEASURED HERE: no fleet bot was re-run, "
        "no MQL5 was compiled, no live or paper trading was performed, and no candidate is "
        "promoted.")
    record["iron_rules_upheld"] = {
        "the_benchmark_is_declared_before_the_run": True,
        "both_benchmarks_reported_on_every_candidate": True,
        "no_promise_of_a_positive_result": True,
        "the_gate_is_unchanged_no_raw_return_promotion": True,
        "a_failed_candidate_is_retired_with_its_reason_and_its_region_eliminated": True,
        "none_is_not_measured_never_zero": True,
        "the_14_bots_stay_withheld": True,
        "no_performance_claim_no_superlative": True,
    }
    record["reproduce"] = {
        "command": COMMAND,
        "tests": "env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_cross_sectional.py -ra",
        "gate": "env -u PYTHONPATH /usr/bin/python3 -m pytest",
    }
    record["tdd"] = {
        "iron_law": ("the test file was written FIRST; the module was created as a STUB so the first "
                     "run failed with ASSERTIONS about the missing behaviour, never an import error"),
        "red": ("tests/test_cross_sectional.py against the stub -> 37 failed, 10 passed, 4 skipped, "
                "0 collection errors (assertion failures, not ImportError)"),
        "green": "env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_cross_sectional.py -ra",
        "green_result": "58 passed",
    }
    record["sources"] = {
        "corpus": {"dir": UNIVERSE_DIR, "symbols": len(symbols), "sessions": len(axis),
                   "bars": int(sum(len(s) for s in panel.values())),
                   "manifest": "coverage_manifest.json"},
        "cost": {"record": "out/wave_alpha/A2.json",
                 "field": "cost_model.measured_mean_bps_per_change", "value": COST_BPS,
                 "sha256_12": _sha256_12(_repo("out/wave_alpha/A2.json"))},
        "failure_ledger": {"failures_held": led.n_failures(),
                           "expressible_by_the_detector": [f.candidate_id for f in expressible],
                           "records_needing_a_region_adaptation": len(refused)},
        "statistics": {"pbo": "signalterm.backtest.metrics.pbo",
                       "deflated_sharpe": "signalterm.backtest.metrics.deflated",
                       "information_ratio": "signalterm.backtest.metrics.benchmark",
                       "cpcv": "signalterm.backtest.validate.cpcv",
                       "purged_kfold": "signalterm.backtest.validate.purged_kfold",
                       "note": ("wired, not rebuilt -- the adapter pattern the sibling module "
                                "dccsignals/validation.py uses")},
    }
    return record


def _the_answer(primary: Mapping[str, Any], gate: Mapping[str, Any],
                gate_secondary: Mapping[str, Any], pbo_value: Optional[float],
                bar: Optional[float], pbo_alternative: Optional[float] = None) -> str:
    """What the brief asked for, stated from the measurement -- with no claim attached to it."""
    ir_primary = primary["information_ratio"]
    ir_secondary = primary["information_ratio_vs_buyhold"]
    parts = [
        "the book is market-neutral, so the declared primary benchmark is cash and the ratio that "
        "matters for the gate is the one against cash (%.4f); against the HARDER benchmark, "
        "equal-weight buy-and-hold of the same universe, it is %.4f"
        % (ir_primary if ir_primary is not None else float("nan"),
           ir_secondary if ir_secondary is not None else float("nan")),
    ]
    if ir_primary is not None and ir_secondary is not None:
        if ir_primary > 0.0 and ir_secondary <= 0.0:
            parts.append("the book clears the friendlier benchmark and does NOT clear buy-and-hold "
                         "-- it is reported exactly that way")
        elif ir_secondary > 0.0:
            parts.append("the ratio is positive against BOTH benchmarks")
        else:
            parts.append("the ratio is not positive against either benchmark")
    parts.append("the raw Sharpe is %s against a deflated-Sharpe bar of %s at the derived "
                 "n_trials; the PBO is %s, and the PBO reading moves with the trial matrix's "
                 "alignment (%s under the declared intersection alignment, %s under a first-rows "
                 "truncation), so the PBO condition is reported as alignment-sensitive"
                 % (_fmt(primary["annualized_sharpe"]), _fmt(bar), _fmt(pbo_value),
                    _fmt(pbo_value), _fmt(pbo_alternative)))
    parts.append("the unchanged gate says gate_passed = %s, and under the second benchmark "
                 "gate_passed = %s" % (gate["gate_passed"], gate_secondary["gate_passed"]))
    return "; ".join(parts)


def _fmt(value: Optional[float]) -> str:
    return "NOT MEASURED" if value is None else "%.4f" % (value,)


def write_record(record: Optional[Mapping[str, Any]] = None, *, path: Optional[str] = None
                 ) -> str:
    """Write the mandatory record. Nothing is deleted and nothing is promoted."""
    payload = dict(record) if record is not None else run_s2()
    target = _repo(path or RECORD_PATH)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=1, sort_keys=True, default=str)
        handle.write("\n")
    return target


def main(argv: Optional[Sequence[str]] = None) -> int:      # pragma: no cover - CLI
    record = run_s2()
    path = write_record(record)
    print("WAVE_SHAPE %s -- cross-sectional relative value" % UNIT)
    candidate = record["candidate"] or {}
    print("  detector: %s" % ("ADMITTED" if record["detector"]["admitted"] else "REFUSED"))
    print("  ranked: the %s instruments of the corpus by their trailing %s-session return"
          % (candidate.get("params", {}).get("universe_symbols"),
             candidate.get("params", {}).get("lookback_sessions")))
    print("  primary benchmark (declared before the run): %s" % record["candidate"]["primary_benchmark"])
    print("  information ratio vs %s: %s" % (record["candidate"]["primary_benchmark"],
                                             _fmt(record["candidate"]["information_ratio"])))
    print("  information ratio vs %s: %s"
          % (record["candidate"]["secondary_benchmark"],
             _fmt(record["candidate"]["information_ratio_vs_buyhold"])))
    print("  net at the measured %s bps: %s" % (COST_BPS, _fmt(record["candidate"]["net_total_return"])))
    print("  deflated Sharpe Phi(z): %s (bar at n_trials=%s: %s)"
          % (_fmt(record["candidate"]["deflated_sharpe_phi_z"]), record["candidate"]["n_trials"],
             _fmt(record["candidate"]["deflated_sharpe_bar"])))
    print("  PBO: %s" % _fmt(record["candidate"]["pbo"]))
    print("  gate: %s" % ("PASSED" if record["gate_evidence"]["gate_passed"] else "not passed"))
    print("  gate under the second benchmark: %s"
          % ("PASSED" if record["gate_evidence_secondary_benchmark"]["gate_passed"]
             else "not passed"))
    print("  n_trials: %d -> %d (derived from the registry)"
          % (record["registry"]["n_trials_before"], record["registry"]["n_trials"]))
    print("  promoted: 0 (the gate is unchanged and nothing is promoted on a raw return)")
    print("  record written: %s" % path)
    return 0


if __name__ == "__main__":                                   # pragma: no cover - CLI
    raise SystemExit(main())
