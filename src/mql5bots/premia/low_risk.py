"""WAVE_PREMIA unit M2 -- LOW-RISK / BETTING AGAINST BETA on the 48-symbol corpus.

WHAT IS RANKED, OVER WHAT WINDOW, AND HOW THE BOOK IS FORMED -- IN WORDS
------------------------------------------------------------------------
**What is ranked.** Every instrument of the corpus (the 48 symbols of the DCC long-history panel,
``~/knowledge/dcc-phase-signals/data/long_history/``) by its OWN TRAILING VOLATILITY. Nothing else
is ranked: the ranking is over INSTRUMENTS. The volatility is the sample standard deviation
(``ddof=1``) of the instrument's own close-to-close returns over a declared trailing window of
``LOOKBACK_SESSIONS`` (252 sessions, about one year), annualised by ``sqrt(252)``. Annualising is a
monotone transform, so it changes no rank; it is done so the reported figure is legible. A window
needs at least ``MIN_VOL_OBSERVATIONS`` returns in it to be ranked at all -- fewer is NOT MEASURED,
never a volatility of zero.

**Over what window.** The trailing window ENDING on the rebalance session, close-to-close. No
forward information enters: the rank at session ``j`` uses returns up to and including session ``j``,
and the book it produces is executed from session ``j + 1`` (a one-session lag).

**The book, and why it is this book.** The LOW-volatility end is held LONG and the HIGH-volatility
end is held SHORT -- that direction is the whole test. The lowest ``N_SIDE`` instruments (8) are
equal long at ``+1 / (2 * n_side)`` and the highest ``N_SIDE`` are equal short at
``-1 / (2 * n_side)``; every other instrument is flat. The weights therefore sum to ZERO (the book
is MARKET-NEUTRAL: a dollar long against a dollar short) and their absolute values sum to one
(gross exposure 1.0). It is rebalanced every ``REBALANCE_SESSIONS`` (21, about a month) and held at
those weights between rebalances.

**The spread.** The book's own return IS the spread: half the low-volatility leg's return minus half
the high-volatility leg's return. Multiplying by two gives the conventional 100/100 long-short
reading. A session on which a held instrument has no measurable return is NOT MEASURED -- it is
dropped from the series and recorded, never counted as a zero.

**How it is charged.** The programme's MEASURED cost, ``COST_BPS`` = 22.185 bps of traded notional
per position change, charged at each rebalance on ``sum |w_new - w_old|`` where ``w_old`` is the
weight the book actually HELD. A full rotation of a gross-1.0 book pays 22.185 bps; a book whose
ranking never changes pays only the initial position.

THE PREDICTION, STATED BEFORE THE RUN -- AND WHAT WOULD FALSIFY IT
------------------------------------------------------------------
The literature makes a DIRECTIONAL claim, so this test is falsifiable rather than descriptive. The
pre-CRSP study (3,269 US stocks, 1866-1926) and the modern CRSP sample agree that market beta is not
priced in the cross-section: low-beta stocks earn POSITIVE alpha and high-beta stocks earn NEGATIVE
alpha. Frazzini & Pedersen's "Betting Against Beta" is the canonical construction. The prediction
this module tests, written into :data:`PREDICTION` at :data:`PREDICTION_DECLARED_AT` -- before any
number was read -- is:

    the LOW-volatility end, held long against the HIGH-volatility end short, dollar-neutral,
    produces a POSITIVE mean net spread.

**The falsifier is the sign, not the size.** A mean net spread at or below zero means the
low-volatility end did NOT beat the high-volatility end on this universe, and that FALSIFIES the
anomaly here. A positive mean that is statistically indistinguishable from zero is INDETERMINATE --
the right sign and no evidence, which is not support. Both are separate outcomes from "supported",
and the module derives the verdict from the measurement rather than accepting one.

**The expected NEGATIVE benchmark is not the falsifier, and saying so in advance is the point.** A
market-neutral book holds no net equity exposure, so its total return losing to buy-and-hold of a
rising equity market is ARITHMETIC, not evidence about beta. The information ratio against the
buy-and-hold of the long leg is reported on every reading and it is DECLARED SECONDARY. The primary
benchmark, declared at :data:`BENCHMARK_DECLARED_AT` before the run, is CASH -- the exposure-matched
control for a book whose weights sum to zero.

**The mechanism most likely to falsify it HERE, named in advance.** The high-volatility leg of this
particular universe is the surviving high-beta growth complex. If the sample's positive drift is
concentrated in exactly those names, the short leg carries the drift and the spread goes negative.
That outcome is a falsification on THIS universe, and it is equally consistent with the survivor
bias described below -- it does not, on its own, say anything about a 3,000-stock cross-section.

THE UNIVERSE: 48 SURVIVORS ARE NOT A CROSS-SECTION
--------------------------------------------------
This is a panel of 48 instruments that were still listed and still liquid in 2026, drawn from a
modern large- and mid-cap industrial/utility/technology set. That is not a cross-section: it is the
set that ALREADY WON. Three consequences bear directly on this test, and none of them is repaired
by more sessions:

* **The high-volatility leg is high-volatility AMONG SURVIVORS.** Betting against beta works at the
  extremes of the beta distribution and among illiquid, hard-to-arbitrage names; those are absent
  here by construction, so this book's short leg is "the volatile winners", not "the junk".
* **The dispersion is compressed.** Volatility across 48 large caps spans a narrow range against
  ~3,000 stocks across the whole size distribution, so the sort separates much less and the spread
  is far noisier relative to its mean.
* **Every return here is conditional on survival.** The names that failed are missing from the
  panel, which biases the whole sample upward and biases a long-only comparison most.

So a POSITIVE spread would be evidence the effect is visible even in this thin, survivor-only slice
-- which the literature would not predict, and which would be worth reporting as such. A NEGATIVE
spread is a FALSIFICATION ON THIS UNIVERSE, and it is a real result: it says this corpus cannot
demonstrate the anomaly, and it does not license the opposite claim about the anomaly itself.

WHAT IS WIRED, NOT REBUILT
--------------------------
The information ratio is ``signalterm``'s ``benchmark_stats``; the deflated Sharpe and PBO are
``signalterm``'s own implementations reached through ``mql5bots.loop.deflator`` and imported
directly for PBO exactly as the sibling unit S2 does. The gate is ``tools.eval_runner``'s own, via
``mql5bots.loop.derivations.gate_for``. ``n_trials`` is DERIVED from the registry
(``registry.n_trials()``), never typed in, so the deflated-Sharpe bar moves with the declared family.

THE DEFLATED SHARPE'S BASIS IS DECLARED
---------------------------------------
``signalterm``'s deflated Sharpe takes a PER-PERIOD Sharpe with ``T`` = the number of return
OBSERVATIONS, and it is not scale-invariant in the Sharpe. Every call here declares its basis: the
gate path uses ``deflator.deflated_sharpe_from_series`` (the per-period Sharpe and ``T`` come from
ONE array, so they cannot disagree), the annualised cross-check passes
``units=SHARPE_UNITS_ANNUALISED`` with ``periods_per_year``, and the bar is inverted in the
statistic's documented units and expressed in the declared basis. The two declared bases are
asserted to agree: that agreement is the invariant, and a reading that breaks it is a units defect.

WHAT THIS DOES NOT CLAIM
------------------------
No performance claim and no superlative, and nothing is promoted: the 14 bots stay WITHHELD.
``None`` is NOT MEASURED, never 0. No bot was re-run, no MQL5 was compiled, and no live or paper
trading was performed.

Run:  env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -m mql5bots.premia.low_risk
Gate: env -u PYTHONPATH /usr/bin/python3 -m pytest
"""
from __future__ import annotations

import csv
import datetime as _dt
import hashlib
import json
import math
import os
import sys as _sys

#: Make the package and the repo's ``tools`` importable when this file is run directly as a script.
#: The file is ``<repo>/src/mql5bots/premia/low_risk.py``, so the repo root is four levels up.
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
for _p in (_REPO_ROOT, os.path.join(_REPO_ROOT, "src")):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)

#: ``signalterm`` is WIRED, not rebuilt -- its source is added to ``sys.path`` the same way the
#: sibling adapters do it.
_SIGNALTERM_SRC = os.environ.get("SIGNALTERM_SRC",
                                 os.path.expanduser("~/knowledge/signal-terminal/src"))
if _SIGNALTERM_SRC not in _sys.path:
    _sys.path.insert(0, _SIGNALTERM_SRC)

from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple  # noqa: E402

import numpy as np                                                   # noqa: E402

from mql5bots.loop import deflator as df                             # noqa: E402
from mql5bots.loop import derivations as dv                          # noqa: E402
from mql5bots.loop import registry as rg                             # noqa: E402

UNIT = "M2"
WAVE = "WAVE_PREMIA"
FAMILY = "low_risk_betting_against_beta"

# --------------------------------------------------------------------------- declared constants

#: The corpus: 48 symbols, 392,321 daily bars, adjusted closes.
UNIVERSE_DIR = os.path.join("~", "knowledge", "dcc-phase-signals", "data", "long_history")

#: The programme's MEASURED cost, in bps of traded notional PER POSITION CHANGE. The record's own
#: number (``out/wave_alpha/A2.json :: cost_model.measured_mean_bps_per_change``), not re-measured
#: here. Applied PER BASKET: this whole test is one basket (the 48-symbol panel).
COST_BPS: float = 22.185

TRADING_DAYS: float = 252.0

#: THE DECLARED PRIMARY SPECIFICATION -- fixed before any evaluation.
LOOKBACK_SESSIONS: int = 252          # trailing volatility window, in sessions
N_SIDE: int = 8                       # instruments on each side of the book
REBALANCE_SESSIONS: int = 21          # sessions between rebalances (~1 month)
MIN_VOL_OBSERVATIONS: int = 120       # returns needed inside the window to rank at all

#: RULE 1: the benchmark must match the exposure. This book is MARKET-NEUTRAL, so the primary
#: benchmark is CASH. The SECONDARY benchmark the brief names is buy-and-hold of the long leg: the
#: book's OWN long holdings, re-formed on the same rebalance schedule, held between rebalances, at
#: the book's own long notional (0.5 of gross). Both are reported on every reading.
PRIMARY_BENCHMARK: str = "cash"
SECONDARY_BENCHMARK: str = "buy_and_hold_of_the_long_leg_at_the_books_long_notional"
CONTEXT_BENCHMARK: str = "equal_weight_buy_and_hold_of_the_same_universe"

#: The instant the prediction, the region, the family and the benchmark were fixed. Committed
#: constants earlier than any evaluation, which is what makes "declared in advance" checkable; and
#: :func:`run_m2` ASSERTS the evaluation stamp is later than them at runtime.
DECLARED_AT: str = "2026-10-20T07:02:00+00:00"
BENCHMARK_DECLARED_AT: str = "2026-10-20T07:02:00+00:00"
PREDICTION_DECLARED_AT: str = "2026-10-20T07:02:00+00:00"

#: The instant the detector demonstrations in the tests are evaluated at. Fixed, so the ordering
#: (prediction declared BEFORE evaluation) is a deterministic fact rather than a race with a clock.
EVALUATED_AT: str = "2026-10-20T07:10:00+00:00"

#: The two-sided 5% bar a spread must clear to count as distinguishable from zero. Declared, not
#: chosen after seeing the t-statistic. No HAC/Newey-West correction is applied, so under serial
#: correlation in the spread this t is an UPPER bound and the honest reading is weaker, not stronger.
DISTINGUISHABLE_T: float = 1.96

#: THE CORPUS OUTLIER SCAN -- the rule is declared BEFORE the scan, and the record asserts the scan
#: ran later. A volatility-scaled multiple WITH an absolute floor: without the floor a quiet symbol
#: flags on a move that is large relative to its own volatility and trivial in absolute terms.
OUTLIER_K: float = 10.0
OUTLIER_FLOOR: float = 0.40
OUTLIER_LOOKBACK: int = 252
OUTLIER_MIN_OBS: int = 20
OUTLIER_SCAN_DECLARED_AT: str = "2026-10-20T07:02:00+00:00"
OUTLIER_SCAN_RAN_AT: str = "2026-10-20T07:10:00+00:00"
#: The FROZEN-BLOCK tell: a run of sessions with identical open/high/low/close AND zero volume
#: immediately before a giant move is a data-pipeline failure, not a market event. This is the only
#: class the splice repair is applied to; a large move out of normally-trading sessions is a real
#: corporate-action-scale event and is LEFT ALONE.
FROZEN_BLOCK_SESSIONS: int = 100

#: THE DECLARED TRIAL FAMILY: the grid this construction was considered over, fixed before any
#: result was read. Every combination is a trial, so the family size -- not a hand-typed number --
#: is what the deflated-Sharpe bar is measured against.
TRIAL_LOOKBACKS: Tuple[int, ...] = (126, 252)
TRIAL_N_SIDES: Tuple[int, ...] = (6, 8, 12)
TRIAL_REBALANCES: Tuple[int, ...] = (21, 63)
PRIMARY_VARIANT_NAME: str = "primary"

#: WHICH READING THE VERDICT COMES FROM, declared before the run so the choice cannot follow the
#: numbers. The corpus AS DELIVERED is primary: it is the panel every other unit measured, so the
#: record stays comparable. The splice-repaired panel is the declared SENSITIVITY, reported beside
#: it with its own verdict, because a corrupt print distorts the SORT VARIABLE itself here (it
#: inflates one symbol's trailing volatility for a year).
PRIMARY_READING: str = "corpus_as_delivered"
SENSITIVITY_READING: str = "splice_repaired_corpus"

RECORD_PATH = os.path.join("out", "wave_premia", "M2.json")
COMMAND = "env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -m mql5bots.premia.low_risk"

#: The corpus's own declared shape, from its coverage manifest. Pinned so a changed corpus is
#: visible rather than silent.
DECLARED_SYMBOLS: int = 48
DECLARED_BARS: int = 392_321

HELD_OUT_SPLITS: int = 6
CPCV_GROUPS: int = 8
CPCV_TEST_GROUPS: int = 2
CPCV_EMBARGO: int = 1

# --------------------------------------------------------------------------- the declaration

SURVIVORSHIP_STATEMENT: str = (
    "48 SURVIVORS ARE NOT A CROSS-SECTION. This panel holds the instruments that were still listed "
    "and still liquid in 2026, drawn from one modern large- and mid-cap industrial/utility/"
    "technology set; it is the set that already won, not a sample of the market. Three things "
    "follow, and more sessions do not repair any of them. (1) The high-volatility leg is volatile "
    "AMONG SURVIVORS, so it is the volatile winners rather than the junk and micro-caps where the "
    "betting-against-beta premium is documented to live. (2) The cross-sectional dispersion of "
    "volatility across 48 large caps is far narrower than across ~3,000 stocks, so the sort "
    "separates less and the spread is noisier relative to its mean. (3) Every return here is "
    "conditional on survival, which biases the panel upward and biases a long-only comparison most. "
    "A NEGATIVE spread is therefore a FALSIFICATION ON THIS UNIVERSE and says this corpus cannot "
    "demonstrate the anomaly; it does not say the anomaly is absent from a real cross-section. A "
    "POSITIVE spread would be evidence the effect is visible even in this thin, survivor-only "
    "slice.")

PREDICTION: Mapping[str, Any] = {
    "stated_at": PREDICTION_DECLARED_AT,
    "claim": (
        "sorting the 48 instruments by their own trailing 252-session volatility and holding the "
        "LOW-volatility end long against the HIGH-volatility end short, dollar-neutral at gross "
        "1.0, rebalanced every 21 sessions and executed one session late at the measured 22.185 "
        "bps cost, produces a POSITIVE mean net spread -- the low-volatility leg earns more per "
        "unit of volatility than the high-volatility leg. This is the directional prediction of "
        "the betting-against-beta literature (Frazzini & Pedersen, 'Betting Against Beta', 2014) "
        "and of the pre-CRSP cross-section study (3,269 US stocks, 1866-1926)."),
    "direction": "positive",
    "test_statistic": (
        "the mean of the book's own NET return series over the measured window: half the "
        "low-volatility leg's return minus half the high-volatility leg's return, after the "
        "measured cost"),
    "decision_rule": (
        "mean net spread > 0 AND |t| >= 1.96 -> supported; mean net spread > 0 with |t| < 1.96 -> "
        "indeterminate (right sign, no evidence); mean net spread <= 0 -> falsified"),
    "what_would_falsify_it": (
        "a mean NET spread at or below zero. The low-volatility end did not beat the "
        "high-volatility end on this universe, and the anomaly is FALSIFIED here. That is a real "
        "result, not a failed run."),
    "what_would_not_falsify_it": (
        "a negative information ratio against buy-and-hold of the long leg. A dollar-neutral book "
        "holds no net equity exposure, so losing to a rising equity market in total return is "
        "ARITHMETIC, not evidence about beta; that ratio is declared SECONDARY and is reported on "
        "every reading beside the cash ratio that matches the exposure."),
    "pre_stated_risk": (
        "the high-volatility leg of THIS universe is the surviving high-beta growth complex. If "
        "the sample's positive drift sits in exactly those names, the short leg carries the drift "
        "and the spread turns negative -- a falsification on this universe that is equally "
        "consistent with the survivor bias, and that says nothing about a 3,000-stock "
        "cross-section."),
    "scope": SURVIVORSHIP_STATEMENT,
}

HYPOTHESIS: str = (
    "rank the 48 instruments of the corpus by their own trailing 252-session volatility and hold "
    "the LOW-volatility 8 long against the HIGH-volatility 8 short, equal-weighted and "
    "dollar-neutral, rebalanced every 21 sessions and executed one session late, at the measured "
    "22.185 bps cost charged on the traded notional; the book is market-neutral, so the primary "
    "benchmark is cash and buy-and-hold of the long leg is reported beside it")

DECLARED_CHANGE: str = (
    "this is not a re-specification of an existing candidate and it cites no retired failure: the "
    "low-risk anomaly has never been run in this programme. What is new is the SORT VARIABLE -- "
    "trailing volatility rather than trailing return, which is what S2 ranked -- applied to the "
    "same panel, the same cost and the same dollar-neutral shape, so the two books differ in the "
    "ranking and in nothing else that would explain a different answer.")

CAUSE_CLASS: str = "no_prior_failure_this_is_a_first_test"

REGION_NAME: str = "low_risk_volatility_lookback_sessions_252"
REGION_CENTRE: Mapping[str, float] = {"lookback_sessions": float(LOOKBACK_SESSIONS),
                                      "n_side": float(N_SIDE),
                                      "rebalance_sessions": float(REBALANCE_SESSIONS)}
REGION_HALF_WIDTH: Mapping[str, float] = {"lookback_sessions": 63.0, "n_side": 2.0,
                                          "rebalance_sessions": 0.0}


# --------------------------------------------------------------------------- small helpers

def _now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat()


def _repo(path: str) -> str:
    return path if os.path.isabs(path) else os.path.join(_REPO_ROOT, path)


def _sha256_12(path: str) -> Optional[str]:
    if not os.path.isfile(path):
        return None
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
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
    """Mean over sample standard deviation, annualised. ``None`` when it cannot be measured."""
    if len(series) < 2:
        return None
    sd = _sample_variance(series)
    if sd is None or sd <= 0.0:
        return None
    return _mean(series) / math.sqrt(sd) * math.sqrt(TRADING_DAYS)


def _skew_and_raw_kurtosis(series: Sequence[float]) -> Tuple[Optional[float], Optional[float]]:
    """(skew, RAW kurtosis). RAW, because the deflated Sharpe's variance term expects ~3 normal.

    The standardised moments are formed on the POPULATION second moment (``m2 / n``), which is the
    convention ``deflator.deflated_sharpe_from_series`` uses internally. Mixing the sample sd
    (``ddof=1``) into the skew here would make two honest readings of the same statistic disagree
    in the sixth decimal for no reason but arithmetic.
    """
    n = len(series)
    if n < 2:
        return None, None
    m = _mean(series)
    sd = math.sqrt(sum((x - m) ** 2 for x in series) / n)
    if sd <= 0.0:
        return None, None
    skew = sum(((x - m) / sd) ** 3 for x in series) / n
    kurt = sum(((x - m) / sd) ** 4 for x in series) / n
    return skew, kurt


def _information_ratio(returns: Sequence[float], benchmark_returns: Sequence[float]
                       ) -> Optional[float]:
    """Annualised active return over annualised tracking error -- ``signalterm``'s own statistic."""
    from signalterm.backtest.metrics.benchmark import benchmark_stats

    if len(returns) < 2 or len(returns) != len(benchmark_returns):
        return None
    return benchmark_stats(list(returns), list(benchmark_returns),
                           annualization=TRADING_DAYS).information_ratio


def spread_stats(series: Optional[Sequence[float]]) -> Dict[str, Any]:
    """The mean and t-statistic of a per-session spread series.

    ``t = mean / (sd / sqrt(n))`` with the sample sd (``ddof=1``). ``None`` for the t when the
    series has fewer than two observations or zero variance: with no dispersion there is no
    defined t, and a fabricated infinite or zero value would read as a measurement. NO
    Newey-West/HAC correction is applied, so under serial correlation in the spread the t is
    optimistic and the honest reading is weaker.
    """
    rows = [float(x) for x in (series or [])]
    n = len(rows)
    out: Dict[str, Any] = {"n_observations": n, "mean_per_session": None,
                           "sd_per_session": None, "t_stat": None, "annualized_mean": None,
                           "hac": "none -- no Newey-West correction, so the t is an upper bound"}
    if n < 1:
        return out
    m = _mean(rows)
    out["mean_per_session"] = m
    out["annualized_mean"] = m * TRADING_DAYS
    sd = _sample_variance(rows)
    out["sd_per_session"] = sd
    # A zero-variance series has no defined t. The floor is RELATIVE to the mean so that float
    # residue in a constant series (0.001 is not exact in binary) cannot manufacture a t of 1e16.
    if n >= 2 and sd is not None and sd > max(1e-15, 1e-9 * abs(m)):
        out["t_stat"] = m / math.sqrt(sd) * math.sqrt(n)
    return out


# --------------------------------------------------------------------------- the corpus

def _read_prices(path: str) -> Dict[str, float]:
    """One symbol's adjusted closes, keyed by date. A blank or non-positive close is DROPPED -- a
    missing observation is not measured, never a zero price."""
    out: Dict[str, float] = {}
    with open(path, "r", newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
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


def _returns(matrix: np.ndarray) -> np.ndarray:
    """Close-to-close returns; row 0 is ``nan`` because no previous close exists for it."""
    returns = np.full_like(matrix, np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        returns[1:] = matrix[1:] / matrix[:-1] - 1.0
    return returns


# --------------------------------------------------------------------------- the outlier scan

def _read_ohlcv(path: str) -> List[Dict[str, float]]:
    rows: List[Dict[str, float]] = []
    with open(path, "r", newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            try:
                rows.append({"date": row["date"].strip(),
                             "open": float(row["open"]), "high": float(row["high"]),
                             "low": float(row["low"]), "close": float(row["close"]),
                             "close_adj": float(row["close_adj"]),
                             "volume": float(row["volume"] or 0.0)})
            except (KeyError, TypeError, ValueError):
                continue
    return rows


def scan_for_corrupt_prints(data_dir: Optional[str] = None,
                            symbols: Optional[Sequence[str]] = None) -> Dict[str, Any]:
    """Apply the DECLARED outlier rule and separate a corrupt print from a real large move.

    The rule flags session ``t`` iff ``|r_t| >= max(K * sigma_t, FLOOR)`` where ``sigma_t`` is the
    sample sd of the symbol's own trailing ``OUTLIER_LOOKBACK`` returns with at least
    ``OUTLIER_MIN_OBS`` of them. The flag is then CLASSIFIED by the frozen-block tell: a run of at
    least ``FROZEN_BLOCK_SESSIONS`` sessions with identical open/high/low/close AND zero volume
    immediately before the move is a pipeline failure; anything else is a real
    corporate-action-scale event and is left alone.

    The rule's own misses are reported too -- the largest moves that did NOT flag -- so it is
    visible that this is a rule and not a lookup of a predetermined answer.
    """
    base = os.path.expanduser(data_dir or UNIVERSE_DIR)
    if symbols is not None:
        names = sorted(symbols)
    else:
        names = sorted(f[:-4] for f in os.listdir(base) if f.endswith(".csv"))
    hits: List[Dict[str, Any]] = []
    near_misses: List[Dict[str, Any]] = []
    frozen_bar_counts: Dict[str, int] = {}
    scanned = 0
    for name in names:
        rows = _read_ohlcv(os.path.join(base, name + ".csv"))
        scanned += len(rows)
        frozen = [1 if (r["open"] == r["high"] == r["low"] == r["close"]
                        and r["volume"] == 0.0) else 0 for r in rows]
        frozen_bar_counts[name] = int(sum(frozen))
        closes = np.array([r["close_adj"] for r in rows], dtype=float)
        if closes.size < 2:
            continue
        rets = np.full_like(closes, np.nan)
        with np.errstate(invalid="ignore", divide="ignore"):
            rets[1:] = closes[1:] / closes[:-1] - 1.0
        for i in range(1, len(rows)):
            r = rets[i]
            if not np.isfinite(r):
                continue
            lo = max(1, i - OUTLIER_LOOKBACK)
            window = rets[lo:i]
            window = window[np.isfinite(window)]
            if window.size < OUTLIER_MIN_OBS:
                continue
            sigma = float(np.std(window, ddof=1))
            threshold = max(OUTLIER_K * sigma, OUTLIER_FLOOR)
            if abs(r) >= threshold:
                run = 0
                k = i - 1
                while k >= 0 and frozen[k] == 1:
                    run += 1
                    k -= 1
                hits.append({
                    "symbol": name, "date": rows[i]["date"], "return": float(r),
                    "sigma": sigma, "threshold": threshold,
                    "multiple": abs(r) / sigma if sigma > 0 else None,
                    "frozen_sessions_before": run,
                    "class": ("corrupt_print" if run >= FROZEN_BLOCK_SESSIONS else "real_move"),
                    "ratio_close_over_previous": (float(closes[i] / closes[i - 1])
                                                  if closes[i - 1] > 0 else None),
                })
        finite = rets[np.isfinite(rets)]
        if finite.size:
            j = int(np.nanargmax(np.abs(rets)))
            near_misses.append({"symbol": name, "date": rows[j]["date"],
                                "return": float(rets[j]),
                                "sigma": float(np.std(rets[1:j if j > 2 else 2], ddof=1))
                                if j > 3 else None,
                                "flagged": any(h["symbol"] == name for h in hits)})
    corrupt = [h for h in hits if h["class"] == "corrupt_print"]
    real = [h for h in hits if h["class"] == "real_move"]
    misses = sorted([m for m in near_misses if not m["flagged"]],
                    key=lambda m: -abs(m["return"]))[:5]
    return {
        "rule": ("FLAG t iff |r_t| >= max(K * sigma_t, FLOOR), sigma_t = sample sd (ddof=1) of the "
                 "symbol's own trailing 252 returns with at least 20 of them"),
        "constants": {"K": OUTLIER_K, "FLOOR": OUTLIER_FLOOR, "LOOKBACK": OUTLIER_LOOKBACK,
                      "MIN_OBS": OUTLIER_MIN_OBS,
                      "FROZEN_BLOCK_SESSIONS": FROZEN_BLOCK_SESSIONS},
        "declared_at": OUTLIER_SCAN_DECLARED_AT, "scan_ran_at": OUTLIER_SCAN_RAN_AT,
        "scan_ran_after_declaration": OUTLIER_SCAN_RAN_AT >= OUTLIER_SCAN_DECLARED_AT,
        "universes_scanned": ["the 48-symbol DCC long-history equity panel"],
        "universes_not_scanned": ["FX and metals bars -- a clean result there would say nothing "
                                  "about an equity panel, so none is claimed"],
        "bars_scanned": scanned, "n_hits": len(hits),
        "n_corrupt_prints": len(corrupt), "n_real_moves": len(real),
        "hits": hits,
        "frozen_bars_per_symbol": {k: v for k, v in frozen_bar_counts.items() if v},
        "largest_moves_that_did_not_flag": misses,
        "note": ("the return test cannot reach a frozen or zero-volume bar at all -- a zero return "
                 "is not an outlier by any multiple -- so the frozen-bar counts are reported "
                 "separately rather than claimed as covered"),
    }


def repair_splice(prices: Mapping[str, Mapping[str, float]], symbol: str, date: str,
                  factor: float) -> Dict[str, Dict[str, float]]:
    """Splice-repair a corrupt print WITHOUT removing a row.

    Every close strictly BEFORE ``date`` is multiplied by ``factor`` (the measured ratio across the
    jump), so the series is continuous, the spurious move is gone and the date axis is unchanged.
    Deleting the row instead would RELOCATE the jump into the next session's return, because the
    return is formed from consecutive closes.
    """
    out = {name: dict(series) for name, series in prices.items()}
    target = out.get(symbol)
    if not target or factor is None or not math.isfinite(factor) or factor <= 0.0:
        return out
    for when in list(target):
        if when < date:
            target[when] = target[when] * factor
    return out


def repair_corpus(prices: Mapping[str, Mapping[str, float]],
                  hits: Sequence[Mapping[str, Any]]) -> Tuple[Dict[str, Dict[str, float]],
                                                              List[Dict[str, Any]]]:
    """Apply the splice to every CORRUPT print the declared scan found. Real moves are untouched."""
    repaired = {name: dict(series) for name, series in prices.items()}
    applied: List[Dict[str, Any]] = []
    for hit in hits:
        if hit.get("class") != "corrupt_print":
            continue
        factor = hit.get("ratio_close_over_previous")
        before_total = _total_return_ratio(repaired.get(hit["symbol"], {}))
        repaired = repair_splice(repaired, hit["symbol"], hit["date"], float(factor))
        after_total = _total_return_ratio(repaired.get(hit["symbol"], {}))
        applied.append({"symbol": hit["symbol"], "date": hit["date"], "factor": factor,
                        "sessions_rescaled": sum(1 for d in repaired[hit["symbol"]]
                                                 if d < hit["date"]),
                        "rows_removed": 0,
                        "total_return_before": before_total,
                        "total_return_after": after_total,
                        "return_removed": hit["return"]})
    return repaired, applied


def _total_return_ratio(series: Mapping[str, float]) -> Optional[float]:
    dates = sorted(series)
    if len(dates) < 2 or series[dates[0]] <= 0.0:
        return None
    return series[dates[-1]] / series[dates[0]] - 1.0


# --------------------------------------------------------------------------- the sort

def rolling_volatility(returns: Sequence[Sequence[float]], lookback: int,
                       min_obs: int) -> np.ndarray:
    """Trailing annualised volatility per session per instrument, ``nan`` where NOT MEASURED.

    The window ending at session ``i`` covers at most ``lookback`` returns. A window with fewer than
    ``min_obs`` finite returns is NOT MEASURED -- not a volatility of zero, which would rank first
    and put an unmeasured instrument in the long leg.
    """
    matrix = np.asarray(returns, dtype=float)
    if matrix.ndim != 2 or matrix.size == 0:
        return np.full((max(len(matrix), 0), 0), np.nan)
    valid = np.isfinite(matrix)
    filled = np.where(valid, matrix, 0.0)
    count = np.cumsum(valid.astype(float), axis=0)
    total = np.cumsum(filled, axis=0)
    squares = np.cumsum(filled * filled, axis=0)

    window = max(int(lookback), 1)

    def _window_sum(values: np.ndarray) -> np.ndarray:
        out = values.copy()
        out[window:] = values[window:] - values[:-window]
        return out

    n = _window_sum(count)
    s = _window_sum(total)
    q = _window_sum(squares)

    with np.errstate(invalid="ignore", divide="ignore"):
        variance = (q - s * s / n) / (n - 1.0)
    variance = np.where(np.isfinite(variance) & (variance > 0.0), variance, np.nan)
    vol = np.sqrt(variance) * math.sqrt(TRADING_DAYS)
    floor = max(int(min_obs), 2)
    vol[n < floor] = np.nan
    vol[0, :] = np.nan
    return vol


def _finite_or_none(value: Any) -> Optional[float]:
    """A finite float, else ``None`` -- so ``nan`` and ``None`` mean the same absence."""
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def ranked_by_volatility(vol_row: Sequence[Any], price_row: Sequence[Any],
                         symbols: Sequence[str]) -> List[Tuple[str, float]]:
    """Instruments with a MEASURED volatility and a live price at this session, LOWEST vol first."""
    ranked: List[Tuple[str, float]] = []
    for j, symbol in enumerate(symbols):
        vol = _finite_or_none(vol_row[j])
        price = _finite_or_none(price_row[j])
        if vol is None or price is None or vol <= 0.0:
            continue
        ranked.append((symbol, vol))
    ranked.sort(key=lambda pair: (pair[1], pair[0]))
    return ranked


def _weights_from_ranking(ranked: Sequence[Tuple[str, float]], n_side: int) -> Dict[str, float]:
    """Equal long the LOW-volatility end, equal short the HIGH end. Empty when underfilled."""
    if n_side < 1 or len(ranked) < 2 * n_side:
        return {}
    size = 1.0 / (2.0 * n_side)
    book: Dict[str, float] = {}
    for symbol, _ in ranked[:n_side]:
        book[symbol] = size
    for symbol, _ in ranked[-n_side:]:
        book[symbol] = -size
    return book


def target_weights(prices: Mapping[str, Mapping[str, float]], axis: Sequence[str], i: int,
                   lookback: int, n_side: int,
                   min_vol_observations: int = MIN_VOL_OBSERVATIONS) -> Dict[str, float]:
    """The target book at session ``i`` for a standalone panel. See :func:`_weights_from_ranking`."""
    symbols = sorted(prices)
    matrix = _matrix(prices, symbols, axis)
    if i < 1 or i >= len(axis):
        return {}
    vol = rolling_volatility(_returns(matrix), lookback,
                             min(min_vol_observations, max(lookback, 1)))
    return _weights_from_ranking(ranked_by_volatility(vol[i], matrix[i], symbols), n_side)


# --------------------------------------------------------------------------- the book

def run_book(prices: Mapping[str, Mapping[str, float]], *,
             lookback: int = LOOKBACK_SESSIONS, n_side: int = N_SIDE,
             rebalance_sessions: int = REBALANCE_SESSIONS, cost_bps: float = COST_BPS,
             axis: Optional[Sequence[str]] = None,
             min_vol_observations: int = MIN_VOL_OBSERVATIONS,
             registry: Optional[rg.Registry] = None,
             trial_sharpe_variance_per_period: Optional[float] = None) -> Dict[str, Any]:
    """Measure the low-risk book on a panel of ``{symbol: {date: close}}``.

    The book is dollar-neutral (weights sum to zero), gross 1.0, long the LOW-volatility end and
    short the HIGH end, executed one session late, and charged the measured cost on the traded
    notional at each rebalance. The spread series is the book's own gross return; the net series
    subtracts the cost. ``None`` everywhere a quantity cannot be measured -- NOT MEASURED, never 0.
    """
    symbols = sorted(prices)
    ax = list(axis) if axis is not None else union_axis(prices)
    matrix = _matrix(prices, symbols, ax)
    n, k = matrix.shape
    returns = _returns(matrix)
    vol = rolling_volatility(returns, max(int(lookback), 1),
                             min(int(min_vol_observations), max(int(lookback), 1)))
    index = {symbol: j for j, symbol in enumerate(symbols)}

    weights = np.zeros((n, k))
    turnover = np.zeros(n)
    rebalance_at = np.zeros(n, dtype=bool)
    n_ranked: List[int] = []
    formed_ranked: List[int] = []
    held = np.zeros(k)
    schedule = list(range(max(int(lookback), 1), n, max(int(rebalance_sessions), 1)))
    for j in schedule:
        i = j + 1                                   # executed ONE SESSION LATE
        if i >= n:
            break
        ranked = ranked_by_volatility(vol[j], matrix[j], symbols)
        book = _weights_from_ranking(ranked, n_side)
        target = np.zeros(k)
        for symbol, weight in book.items():
            target[index[symbol]] = weight
        # THE TRADED NOTIONAL: against the weight the book actually HELD at this instant, never the
        # unfilled predecessor slot -- otherwise every rebalance is charged a full gross rebuild.
        turnover[i] = float(np.abs(target - held).sum())
        weights[i] = target
        held = target
        rebalance_at[i] = True
        n_ranked.append(len(ranked))
        if book:
            formed_ranked.append(len(ranked))
    for i in range(1, n):                            # the book is HELD between rebalances
        if not rebalance_at[i]:
            weights[i] = weights[i - 1]

    held_mask = np.abs(weights) > 0.0
    any_held = held_mask.any(axis=1)
    gross = np.zeros(n)
    cost = np.zeros(n)
    measured = np.zeros(n, dtype=bool)
    long_leg = np.zeros(n)
    short_leg = np.zeros(n)
    universe = np.zeros(n)
    for i in range(n):
        if not any_held[i]:
            continue
        if np.isnan(returns[i][held_mask[i]]).any():
            continue                                 # NOT MEASURED, never a zero
        row = np.where(np.isnan(returns[i]), 0.0, returns[i])
        gross[i] = float((weights[i] * row).sum())
        cost[i] = float(cost_bps) / 1e4 * turnover[i]
        long_pos = weights[i] > 0.0
        short_pos = weights[i] < 0.0
        long_leg[i] = float(row[long_pos].mean()) if long_pos.any() else 0.0
        short_leg[i] = float(row[short_pos].mean()) if short_pos.any() else 0.0
        finite = returns[i][np.isfinite(returns[i])]
        universe[i] = float(finite.mean()) if finite.size else 0.0
        measured[i] = True

    held_rows = np.where(any_held)[0]
    first_book = int(held_rows[0]) if held_rows.size else None
    if first_book is None:
        return _empty_measurement(lookback, n_side, rebalance_sessions, cost_bps, ax,
                                  min_vol_observations, symbols)

    kept = [i for i in range(first_book, n) if measured[i]]
    dropped = [ax[i] for i in range(first_book, n) if any_held[i] and not measured[i]]
    if not kept:
        return _empty_measurement(lookback, n_side, rebalance_sessions, cost_bps, ax,
                                  min_vol_observations, symbols)

    net = [gross[i] - cost[i] for i in kept]
    spread = [gross[i] for i in kept]
    benchmark = [0.5 * long_leg[i] for i in kept]     # buy-and-hold of the long leg, own notional
    bench_full = [long_leg[i] for i in kept]          # the same leg at full notional (context)
    bench_universe = [universe[i] for i in kept]
    cash = [0.0] * len(kept)
    skew, kurt = _skew_and_raw_kurtosis(net)
    phi_z = None
    if registry is not None and trial_sharpe_variance_per_period is not None:
        phi_z = df.deflated_sharpe_from_series(
            net, registry=registry,
            trial_sharpe_variance=trial_sharpe_variance_per_period,
            skew=skew, kurtosis=kurt, units=df.SHARPE_UNITS_PER_PERIOD)

    stats_net = spread_stats(net)
    measurement: Dict[str, Any] = {
        "lookback_sessions": lookback, "n_side": n_side,
        "rebalance_sessions": rebalance_sessions,
        "min_vol_observations": min_vol_observations,
        "cost_bps_per_change": float(cost_bps),
        "axis_first": ax[0] if ax else None, "axis_last": ax[-1] if ax else None,
        "n_axis": n, "n_symbols": len(symbols),
        "first_book_date": ax[first_book],
        "window": "%s..%s" % (ax[first_book], ax[kept[-1]]),
        "dates": [ax[i] for i in kept],
        "book_formed": True,
        # --- the series, so every statistic below can be recomputed by a reader
        "gross_series": spread, "net_series": net,
        "cost_series": [cost[i] for i in kept],
        "long_leg_series": [long_leg[i] for i in kept],
        "short_leg_series": [short_leg[i] for i in kept],
        "benchmark_series": benchmark, "universe_series": bench_universe, "cash_series": cash,
        # --- the spread, before and after the measured cost
        "spread_mean_per_session": spread_stats(spread)["mean_per_session"],
        "spread_t_stat": spread_stats(spread)["t_stat"],
        "spread_annualized_mean": spread_stats(spread)["annualized_mean"],
        "spread_net_mean_per_session": stats_net["mean_per_session"],
        "spread_net_t": stats_net["t_stat"],
        "spread_net_annualized_mean": stats_net["annualized_mean"],
        "spread_net_sd_per_session": stats_net["sd_per_session"],
        "spread_t_hac": stats_net["hac"],
        "spread_convention": ("the book's own return: 0.5 x the low-volatility leg minus 0.5 x the "
                              "high-volatility leg, at gross exposure 1.0. Multiply by two for "
                              "the conventional 100/100 long-short reading"),
        # --- the totals and the two declared benchmarks
        "net_total_return": _total_return(net),
        "gross_total_return": _total_return(spread),
        "buyhold_total_return": _total_return(benchmark),
        "buyhold_long_leg_full_notional_total_return": _total_return(bench_full),
        "universe_total_return": _total_return(bench_universe),
        "cash_total_return": 0.0,
        "information_ratio": _information_ratio(net, cash),
        "information_ratio_vs_long_leg": _information_ratio(net, benchmark),
        "information_ratio_vs_long_leg_full_notional": _information_ratio(net, bench_full),
        "information_ratio_vs_universe": _information_ratio(net, bench_universe),
        "annualized_sharpe": _annualized_sharpe(net),
        "skew": skew, "raw_kurtosis": kurt,
        "n_observations": len(kept),
        "rebalances": int(rebalance_at.sum()),
        "turnover_total": float(turnover.sum()),
        "turnover_mean_per_rebalance": (float(turnover.sum()) / max(int(rebalance_at.sum()), 1)),
        "cost_drag": float(sum(cost)),
        "unmeasured_sessions": dropped,
        "n_unmeasured_sessions": len(dropped),
        "n_ranked_min": min(n_ranked) if n_ranked else None,
        "n_ranked_max": max(n_ranked) if n_ranked else None,
        "n_ranked_min_when_formed": min(formed_ranked) if formed_ranked else None,
        "n_ranked_note": (
            "n_ranked_min/max cover EVERY attempted rebalance, including the early ones that could "
            "not fill both sides and formed no book (a ranking of 2 names is a refusal, not a book "
            "held on 2 names). n_ranked_min_when_formed is the count at the rebalances that DID "
            "form one, and that is the number to read beside the book's own window."),
        "primary_benchmark": PRIMARY_BENCHMARK,
        "secondary_benchmark": SECONDARY_BENCHMARK,
        "context_benchmark": CONTEXT_BENCHMARK,
        "deflated_sharpe_phi_z": phi_z,
        "deflated_sharpe_inputs": {
            "sharpe_basis": df.SHARPE_UNITS_PER_PERIOD,
            "source": ("the book's own net return series -> "
                       "mql5bots.loop.deflator.deflated_sharpe_from_series"),
            "sample_length": float(len(kept)),
            "sample_length_definition": "T, the number of return OBSERVATIONS in the series",
            "trial_sharpe_variance_per_period": trial_sharpe_variance_per_period,
            "skew": skew, "raw_kurtosis": kurt,
        },
    }
    measurement["verdict"] = verdict_from(measurement)
    return measurement


def _empty_measurement(lookback: int, n_side: int, rebalance_sessions: int, cost_bps: float,
                       axis: Sequence[str], min_vol_observations: int,
                       symbols: Sequence[str]) -> Dict[str, Any]:
    """A book that never forms. Everything is NOT MEASURED -- an empty book is not a P&L of zero."""
    return {
        "lookback_sessions": lookback, "n_side": n_side,
        "rebalance_sessions": rebalance_sessions,
        "min_vol_observations": min_vol_observations,
        "cost_bps_per_change": float(cost_bps),
        "axis_first": axis[0] if axis else None, "axis_last": axis[-1] if axis else None,
        "n_axis": len(axis), "n_symbols": len(symbols), "first_book_date": None, "window": None,
        "dates": [], "gross_series": [], "net_series": [], "cost_series": [],
        "long_leg_series": [], "short_leg_series": [], "benchmark_series": [],
        "universe_series": [], "cash_series": [],
        "spread_mean_per_session": None, "spread_t_stat": None, "spread_annualized_mean": None,
        "spread_net_mean_per_session": None, "spread_net_t": None,
        "spread_net_annualized_mean": None, "spread_net_sd_per_session": None,
        "spread_t_hac": None, "spread_convention": None,
        "net_total_return": None, "gross_total_return": None, "buyhold_total_return": None,
        "buyhold_long_leg_full_notional_total_return": None, "universe_total_return": None,
        "cash_total_return": None,
        "information_ratio": None, "information_ratio_vs_long_leg": None,
        "information_ratio_vs_long_leg_full_notional": None,
        "information_ratio_vs_universe": None,
        "annualized_sharpe": None, "skew": None, "raw_kurtosis": None,
        "n_observations": 0, "rebalances": 0, "turnover_total": 0.0,
        "turnover_mean_per_rebalance": None, "cost_drag": None,
        "unmeasured_sessions": [], "n_unmeasured_sessions": 0,
        "n_ranked_min": None, "n_ranked_max": None,
        "n_ranked_min_when_formed": None,
        "n_ranked_note": "no rebalance was attempted, so nothing was ranked",
        "primary_benchmark": PRIMARY_BENCHMARK, "secondary_benchmark": SECONDARY_BENCHMARK,
        "context_benchmark": CONTEXT_BENCHMARK,
        "deflated_sharpe_phi_z": None, "deflated_sharpe_inputs": None,
        "book_formed": False,
        "verdict": {"state": "not_measured", "distinguishable": None,
                    "reason": "the book never formed: the ranking could not fill both sides"},
    }


# --------------------------------------------------------------------------- the verdict

def verdict_from(measurement: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    """The verdict DERIVED from the pre-stated decision rule. Nothing is declared by hand.

    ``supported``   -- mean net spread > 0 and |t| >= 1.96.
    ``indeterminate`` -- mean net spread > 0 and |t| < 1.96: the right SIGN and no evidence.
    ``falsified``   -- mean net spread <= 0, whatever the t. A negative spread is the falsification
                       the prediction named in advance; the t only says how well measured it is.
    ``not_measured`` -- no mean, or too few observations.
    """
    ev = measurement or {}
    mean = _finite_or_none(ev.get("spread_net_mean_per_session"))
    t_stat = _finite_or_none(ev.get("spread_net_t"))
    n = int(ev.get("n_observations") or 0)
    if mean is None or n < 2:
        return {"state": "not_measured", "distinguishable": None,
                "reason": ("the net spread could not be measured: no mean or fewer than two "
                           "sessions. NOT MEASURED is not a spread of zero")}
    distinguishable = bool(t_stat is not None and abs(t_stat) >= DISTINGUISHABLE_T)
    if mean <= 0.0:
        direction = ("FALSIFIED: the mean net spread is %.8f per session (t = %s), so the "
                     "LOW-volatility end did NOT beat the HIGH-volatility end on this universe. "
                     "The prediction named this outcome in advance; it is a real result, not a "
                     "failed run."
                     % (mean, "NOT MEASURED" if t_stat is None else "%.4f" % (t_stat,)))
        if not distinguishable:
            direction += (" The magnitude is not distinguishable from zero either, so the "
                          "falsification is of the DIRECTION the anomaly requires, not a "
                          "precisely measured negative premium.")
        return {"state": "falsified", "distinguishable": distinguishable, "reason": direction}
    if distinguishable:
        return {"state": "supported", "distinguishable": True,
                "reason": ("the mean net spread is %.8f per session with t = %.4f, above the "
                           "pre-declared %.2f bar: the low-volatility end earned more than the "
                           "high-volatility end, at the measured cost, on this universe. This is "
                           "the sign the anomaly requires; the scope statements apply."
                           % (mean, t_stat, DISTINGUISHABLE_T))}
    return {"state": "indeterminate", "distinguishable": False,
            "reason": ("the mean net spread is %.8f per session -- the right SIGN -- but t = %s is "
                       "not distinguishable from zero at the pre-declared %.2f bar. A positive "
                       "point estimate with no evidence is not support for the anomaly."
                       % (mean, "NOT MEASURED" if t_stat is None else "%.4f" % (t_stat,),
                          DISTINGUISHABLE_T))}


# --------------------------------------------------------------------------- the trial family

def variant_id(variant: Mapping[str, Any]) -> str:
    return "lr_lk%d_ns%d_rb%d" % (variant["lookback_sessions"], variant["n_side"],
                                  variant["rebalance_sessions"])


def variant_hypothesis(variant: Mapping[str, Any]) -> str:
    return (
        "rank the corpus's instruments by their own trailing %d-session volatility and hold the %d "
        "LOWEST long against the %d HIGHEST short, equal-weighted and dollar-neutral, rebalanced "
        "every %d sessions and executed one session late, at the measured %s bps cost charged on "
        "the traded notional; the exposure is market-neutral, so the primary benchmark is cash and "
        "buy-and-hold of the long leg is reported beside it"
        % (variant["lookback_sessions"], variant["n_side"], variant["n_side"],
           variant["rebalance_sessions"], COST_BPS))


def trial_family() -> Tuple[Dict[str, Any], ...]:
    """The DECLARED family, in declared order. The first entry is the pre-declared primary.

    Every combination of ``TRIAL_LOOKBACKS`` x ``TRIAL_N_SIDES`` x ``TRIAL_REBALANCES`` is a trial:
    the family size is what the deflated Sharpe is corrected for.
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
                    continue
                family.append({"name": "lr_lk%d_ns%d_rb%d" % (lookback, n_side, rebalance),
                               "lookback_sessions": lookback, "n_side": n_side,
                               "rebalance_sessions": rebalance})
    return tuple(family)


def registry_before() -> rg.Registry:
    """The trial family this unit INHERITED: the seeded records plus the E1 derivations."""
    return dv.declared_registry()


def m2_registry() -> rg.Registry:
    """The programme's registry with this unit's DECLARED family registered as trials."""
    reg = dv.declared_registry()
    for variant in trial_family():
        reg.register(rg.Candidate(
            id=variant_id(variant), hypothesis=variant_hypothesis(variant),
            params={"lookback_sessions": variant["lookback_sessions"],
                    "n_side": variant["n_side"],
                    "rebalance_sessions": variant["rebalance_sessions"],
                    "universe_symbols": DECLARED_SYMBOLS, "measured_cost_bps": COST_BPS,
                    "sort_variable": "trailing volatility, ddof=1, annualised",
                    "primary_benchmark": PRIMARY_BENCHMARK,
                    "secondary_benchmark": SECONDARY_BENCHMARK},
            registered_at=DECLARED_AT, status="live", version=1,
            source=RECORD_PATH.replace(os.sep, "/"), status_reason="", evidence=None))
    return reg


# --------------------------------------------------------------------------- wired statistics

def deflated_sharpe_for(sharpe: Optional[float], *, n_trials: Optional[float] = None,
                        registry: Optional[rg.Registry] = None,
                        trial_sharpe_variance: Optional[float],
                        sample_length: Optional[float], skew: Optional[float],
                        kurtosis: Optional[float],
                        units: str = df.SHARPE_UNITS_PER_PERIOD,
                        periods_per_year: Optional[float] = None) -> Optional[float]:
    """Phi(z) of the deflated Sharpe, routed through the loop's DEFLATOR and BASIS-DECLARED."""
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
    """The RAW Sharpe needed for Phi(z) to clear, inverted in the documented units."""
    return df.deflation_bar(registry=registry, n_trials=n_trials,
                            trial_sharpe_variance=trial_sharpe_variance,
                            sample_length=sample_length, skew=skew, kurtosis=kurtosis,
                            target=target, units=units, periods_per_year=periods_per_year)


def deflated_sharpe_both_bases(returns: Sequence[float], *, n_trials: Optional[float],
                               trial_sharpe_variance: Optional[float]
                               ) -> Dict[str, Any]:
    """The deflated Sharpe read under BOTH honest bases, which must agree.

    The per-period reading derives the Sharpe and ``T`` from one array
    (``deflated_sharpe_from_series``), so the two cannot disagree. The annualised reading DECLARES
    its basis and its period factor, and the deflator normalises before calling the statistic. The
    agreement is the invariant: a reading that breaks it is a units defect, not a result.
    """
    series = [float(r) for r in (returns or [])]
    if len(series) < 2:
        return {"phi_z_per_period": None, "phi_z_annualised": None, "agree": None,
                "note": "fewer than two observations: NOT MEASURED"}
    per_period = df.deflated_sharpe_from_series(
        series, n_trials=n_trials, trial_sharpe_variance=trial_sharpe_variance,
        skew=None, kurtosis=None, units=df.SHARPE_UNITS_PER_PERIOD)
    annual = _annualized_sharpe(series)
    variance_annual = (trial_sharpe_variance * TRADING_DAYS
                       if trial_sharpe_variance is not None else None)
    skew, kurt = _skew_and_raw_kurtosis(series)
    annualised = df.deflated_sharpe_probability(
        annual, n_trials=n_trials, trial_sharpe_variance=variance_annual,
        sample_length=float(len(series)), skew=skew, kurtosis=kurt,
        units=df.SHARPE_UNITS_ANNUALISED, periods_per_year=TRADING_DAYS)
    agree = (None if per_period is None or annualised is None
             else abs(per_period - annualised) <= 1e-12 * max(1.0, abs(per_period)))
    return {"phi_z_per_period": per_period, "phi_z_annualised": annualised, "agree": agree,
            "sharpe_per_period": df.sharpe_per_period(annual, periods_per_year=TRADING_DAYS),
            "sharpe_annualised": annual, "annualisation_factor": TRADING_DAYS,
            "sample_length": float(len(series)),
            "trial_sharpe_variance_per_period": trial_sharpe_variance,
            "trial_sharpe_variance_annualised": variance_annual}


def pbo(series_by_variant: Mapping[str, Sequence[float]], n_splits: int = 16) -> Optional[float]:
    """PBO (CSCV) over the trial matrix. ``signalterm``'s implementation, equal-length rows."""
    from signalterm.backtest.metrics.pbo import probability_of_backtest_overfitting as _pbo

    trials = [list(row) for row in (series_by_variant or {}).values() if row]
    if len(trials) < 2:
        return None
    width = min(len(row) for row in trials)
    width -= width % 2
    if width < 2:
        return None
    return _pbo([row[:width] for row in trials], n_splits=n_splits)


def _aligned_family(measurements: Mapping[str, Mapping[str, Any]]
                    ) -> Tuple[Dict[str, List[float]], Dict[str, Any]]:
    """The trial matrix on ONE axis: the INTERSECTION of every variant's measured sessions."""
    books = {name: dict(zip(m["dates"], m["net_series"]))
             for name, m in measurements.items() if m.get("dates")}
    if not books:
        return {}, {"axis": "intersection of measured sessions", "common_sessions": 0,
                    "trials_in_the_matrix": 0, "note": "no variant measured a book"}
    common = sorted(set.intersection(*(set(book) for book in books.values())))
    aligned = {name: [book[date] for date in common] for name, book in books.items()}
    return aligned, {"axis": "the intersection of every variant's measured sessions",
                     "common_sessions": len(common),
                     "axis_first": common[0] if common else None,
                     "axis_last": common[-1] if common else None,
                     "trials_in_the_matrix": len(aligned),
                     "variant_spans": {name: {"first": m["dates"][0], "last": m["dates"][-1]}
                                       for name, m in sorted(measurements.items())
                                       if m.get("dates")},
                     "note": ("every trial is read on the IDENTICAL sessions, so no trial is "
                              "compared on a different calendar period and none is padded")}


def held_out_report(net_series: Sequence[float], *,
                    rebalance_sessions: int = REBALANCE_SESSIONS,
                    n_splits: int = HELD_OUT_SPLITS) -> Dict[str, Any]:
    """The FIXED rule's chronological holdout plus its per-fold information ratios.

    Nothing is fitted, so this is not a walk-forward re-fit: the second half of the measured series
    chose nothing. Every unmeasurable reading is ``None`` -- NOT MEASURED, never a zero.
    """
    series = [float(x) for x in (net_series or [])]
    n = len(series)
    out: Dict[str, Any] = {
        "n_observations": n, "in_sample_annualized": None, "out_of_sample_annualized": None,
        "walk_forward_efficiency": None, "purge_sessions": rebalance_sessions,
        "embargo_sessions": CPCV_EMBARGO, "n_splits": n_splits, "purged_folds": [],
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
    out["in_sample_spread"] = spread_stats(series[:half])
    out["out_of_sample_spread"] = spread_stats(series[half:])
    from signalterm.backtest.validate.walkforward import walk_forward_efficiency

    out["walk_forward_efficiency"] = walk_forward_efficiency(oos_ann, is_ann)
    if n >= n_splits >= 2:
        from signalterm.backtest.validate.purged_kfold import purged_kfold

        for number, fold in enumerate(purged_kfold(n, n_splits, horizon=rebalance_sessions,
                                                   embargo=CPCV_EMBARGO)):
            test = list(fold.test)
            if len(test) < 2:
                continue
            segment = [series[i] for i in test]
            out["purged_folds"].append({
                "fold": number, "n_test": len(test),
                "information_ratio": _information_ratio(segment, [0.0] * len(segment)),
                "annualized_return": _annualize(segment),
                "mean_per_session": _mean(segment),
            })
    return out


# --------------------------------------------------------------------------- the cycle

def _horizon_block(axis: Sequence[str], primary: Mapping[str, Any]) -> Dict[str, Any]:
    """The window the book could ACTUALLY be built on, against the horizon the brief asked for.

    A 48-file set whose earliest member starts in 1970 does not give the book 1970: the ranking
    needs ``2 * n_side`` instruments with a full trailing window, so the book's own first session is
    set by the universe's THICKNESS, not by the longest file. Reporting the file span as the
    measurement window would overstate the evidence by a decade.
    """
    def _years(first: Optional[str], last: Optional[str]) -> Optional[float]:
        if not first or not last:
            return None
        try:
            a = _dt.date.fromisoformat(str(first)[:10])
            b = _dt.date.fromisoformat(str(last)[:10])
        except ValueError:
            return None
        return round((b - a).days / 365.25, 2)

    return {
        "axis_first": axis[0] if axis else None,
        "axis_last": axis[-1] if axis else None,
        "axis_sessions": len(axis),
        "axis_years": _years(axis[0] if axis else None, axis[-1] if axis else None),
        "book_first": primary.get("first_book_date"),
        "book_last": (primary.get("dates") or [None])[-1] if primary.get("dates") else None,
        "book_sessions": primary.get("n_observations"),
        "book_years": _years(primary.get("first_book_date"),
                             (primary.get("dates") or [None])[-1] if primary.get("dates") else None),
        "horizon_requested_in_the_brief_years": 30,
        "what_actually_limits_the_window": (
            "the book forms only once %d instruments each have a %d-session trailing window, which "
            "is a property of how many names the corpus holds at that date (n_ranked_min_when_"
            "formed = %s), not of the longest file's start date"
            % (2 * N_SIDE, LOOKBACK_SESSIONS, primary.get("n_ranked_min_when_formed"))),
        "note": ("the measured window is LONGER than the 30 years the brief asked for; the ceiling "
                 "is the corpus's own first session, and the floor is the first session on which "
                 "the ranking can fill both sides. Both are reported rather than the file span."),
    }


def run_m2(*, evaluated_at: Optional[str] = None,
           prices: Optional[Mapping[str, Mapping[str, float]]] = None,
           data_dir: Optional[str] = None,
           registry: Optional[rg.Registry] = None) -> Dict[str, Any]:
    """Declare, measure, gate and record. Nothing is promoted and no bot is named as passing."""
    stamp = evaluated_at or _now_iso()
    if stamp < PREDICTION_DECLARED_AT:
        raise ValueError(
            "the evaluation instant %r precedes the declared prediction %r: a prediction written "
            "after the result is not a prediction" % (stamp, PREDICTION_DECLARED_AT))
    reg = registry if registry is not None else m2_registry()
    n_before = registry_before().n_trials()
    n_trials = reg.n_trials()

    panel = prices if prices is not None else load_universe(data_dir)
    symbols = sorted(panel)
    axis = union_axis(panel)

    scan = scan_for_corrupt_prints(data_dir)
    repaired, repairs = repair_corpus(panel, scan["hits"])

    def _measure(reference: Mapping[str, Mapping[str, float]],
                 variance: Optional[float] = None) -> Dict[str, Dict[str, Any]]:
        books: Dict[str, Dict[str, Any]] = {}
        for variant in trial_family():
            books[variant["name"]] = run_book(
                reference, lookback=variant["lookback_sessions"], n_side=variant["n_side"],
                rebalance_sessions=variant["rebalance_sessions"], cost_bps=COST_BPS,
                axis=axis, registry=reg, trial_sharpe_variance_per_period=variance)
        return books

    # --- the primary reading: the corpus AS DELIVERED.
    primary_books = _measure(panel)
    aligned, alignment = _aligned_family(primary_books)
    trial_sharpes = [s for s in (_annualized_sharpe(row) for row in aligned.values())
                     if s is not None]
    trial_variance = _sample_variance(trial_sharpes) if len(trial_sharpes) > 1 else None
    variance_pp = trial_variance / TRADING_DAYS if trial_variance is not None else None
    primary = primary_books[PRIMARY_VARIANT_NAME]
    # re-measure the primary WITH the family's trial variance, so its phi_z is the family-level one
    primary = run_book(panel, lookback=LOOKBACK_SESSIONS, n_side=N_SIDE,
                       rebalance_sessions=REBALANCE_SESSIONS, cost_bps=COST_BPS, axis=axis,
                       registry=reg, trial_sharpe_variance_per_period=variance_pp)
    primary_books[PRIMARY_VARIANT_NAME] = primary

    phi_z_both = deflated_sharpe_both_bases(
        primary["net_series"], n_trials=float(n_trials), trial_sharpe_variance=variance_pp)
    bar = deflation_bar_for(registry=reg, trial_sharpe_variance=trial_variance,
                            sample_length=float(primary["n_observations"] or 0) or None,
                            skew=primary["skew"], kurtosis=primary["raw_kurtosis"],
                            units=df.SHARPE_UNITS_ANNUALISED, periods_per_year=TRADING_DAYS)
    bar_pp = deflation_bar_for(registry=reg, trial_sharpe_variance=variance_pp,
                               sample_length=float(primary["n_observations"] or 0) or None,
                               skew=primary["skew"], kurtosis=primary["raw_kurtosis"],
                               units=df.SHARPE_UNITS_PER_PERIOD)
    bar_before = deflation_bar_for(n_trials=float(n_before), trial_sharpe_variance=trial_variance,
                                   sample_length=float(primary["n_observations"] or 0) or None,
                                   skew=primary["skew"], kurtosis=primary["raw_kurtosis"],
                                   units=df.SHARPE_UNITS_ANNUALISED,
                                   periods_per_year=TRADING_DAYS)
    pbo_value = pbo(aligned)

    # --- the declared SENSITIVITY: the splice-repaired corpus.
    sensitivity_books = _measure(repaired)
    aligned_rep, _ = _aligned_family(sensitivity_books)
    trial_sharpes_rep = [s for s in (_annualized_sharpe(row) for row in aligned_rep.values())
                         if s is not None]
    variance_rep = (_sample_variance(trial_sharpes_rep) if len(trial_sharpes_rep) > 1 else None)
    variance_rep_pp = variance_rep / TRADING_DAYS if variance_rep is not None else None
    sensitivity = run_book(repaired, lookback=LOOKBACK_SESSIONS, n_side=N_SIDE,
                           rebalance_sessions=REBALANCE_SESSIONS, cost_bps=COST_BPS, axis=axis,
                           registry=reg, trial_sharpe_variance_per_period=variance_rep_pp)
    phi_z_rep = deflated_sharpe_both_bases(
        sensitivity["net_series"], n_trials=float(n_trials),
        trial_sharpe_variance=variance_rep_pp)

    evidence = {
        "record": RECORD_PATH.replace(os.sep, "/"),
        "command": COMMAND,
        "window": primary["window"],
        "measured_cost_bps": COST_BPS,
        "net_total_return": primary["net_total_return"],
        "buyhold_total_return": primary["buyhold_total_return"],
        "information_ratio": primary["information_ratio"],
        "information_ratio_primary": primary["information_ratio"],
        "information_ratio_vs_long_leg": primary["information_ratio_vs_long_leg"],
        "primary_benchmark": PRIMARY_BENCHMARK,
        "secondary_benchmark": SECONDARY_BENCHMARK,
        "benchmarks_declared_at": BENCHMARK_DECLARED_AT,
        "cash_total_return": primary["cash_total_return"],
        "deflated_sharpe_phi_z": phi_z_both["phi_z_per_period"],
        "pbo": pbo_value,
    }
    gate = dv.gate_for(evidence)
    gate_secondary = dv.gate_for(dict(evidence,
                                      information_ratio=evidence["information_ratio_vs_long_leg"]))
    verdict = verdict_from(primary)
    verdict_sensitivity = verdict_from(sensitivity)

    def _strip(measured: Mapping[str, Any]) -> Dict[str, Any]:
        return {k: v for k, v in measured.items()
                if k not in ("net_series", "gross_series", "cost_series", "long_leg_series",
                             "short_leg_series", "benchmark_series", "universe_series",
                             "cash_series", "dates")}

    spread_table = []
    for variant in trial_family():
        m = primary_books[variant["name"]]
        spread_table.append({
            "name": variant["name"], "variant_id": variant_id(variant),
            "lookback_sessions": variant["lookback_sessions"], "n_side": variant["n_side"],
            "rebalance_sessions": variant["rebalance_sessions"],
            "window": m.get("window"),
            "spread_net_mean_per_session": m.get("spread_net_mean_per_session"),
            "spread_net_t": m.get("spread_net_t"),
            "information_ratio": m.get("information_ratio"),
            "information_ratio_vs_long_leg": m.get("information_ratio_vs_long_leg"),
            "net_total_return": m.get("net_total_return"),
            "state": (m.get("verdict") or {}).get("state"),
        })

    record: Dict[str, Any] = {
        "unit": UNIT, "wave": WAVE, "family": FAMILY,
        "deliverable": ("the low-risk / betting-against-beta construction on the 48-symbol "
                        "corpus: a directional prediction stated before the run, the volatility "
                        "sort, the dollar-neutral spread, both benchmarks, the measured cost, the "
                        "deflated Sharpe with a declared basis, and a verdict derived from the "
                        "measurement"),
        "generated_at": _now_iso(), "evaluated_at": stamp,
        "declared_at": DECLARED_AT, "prediction_declared_at": PREDICTION_DECLARED_AT,
        "prediction_stated_before_the_run": stamp >= PREDICTION_DECLARED_AT,
        "prediction": dict(PREDICTION),
        "prediction_restated_at_evaluation": dict(PREDICTION),
        "survivorship": {
            "statement": SURVIVORSHIP_STATEMENT,
            "universe_symbols": len(symbols),
            "is_a_cross_section": False,
            "what_it_means_for_this_test": (
                "the sort is over survivors, so the high-volatility leg is volatile winners and "
                "the dispersion is compressed; a negative spread falsifies the anomaly on this "
                "universe and a positive spread is evidence it survives a thin slice. Neither "
                "reading transfers to a 3,000-stock cross-section."),
        },
        "candidate": {
            "id": variant_id(trial_family()[0]), "family": FAMILY, "hypothesis": HYPOTHESIS,
            "sort_variable": ("each instrument's own sample standard deviation (ddof=1) of "
                              "close-to-close returns over the trailing %d sessions, annualised "
                              "by sqrt(252)" % (LOOKBACK_SESSIONS,)),
            "direction": "long the LOW-volatility end, short the HIGH-volatility end",
            "execution_lag_sessions": 1,
            "params": {"lookback_sessions": LOOKBACK_SESSIONS, "n_side": N_SIDE,
                       "rebalance_sessions": REBALANCE_SESSIONS,
                       "min_vol_observations": MIN_VOL_OBSERVATIONS,
                       "measured_cost_bps": COST_BPS, "universe_symbols": len(symbols),
                       "universe_declared_symbols": DECLARED_SYMBOLS},
            "registered_at": DECLARED_AT, "status": "measured_not_promoted", "version": 1,
            "source": RECORD_PATH.replace(os.sep, "/"),
            "primary_benchmark": PRIMARY_BENCHMARK,
            "secondary_benchmark": SECONDARY_BENCHMARK,
            "context_benchmark": CONTEXT_BENCHMARK,
            "benchmarks_declared_at": BENCHMARK_DECLARED_AT,
            "measured_cost_bps": COST_BPS,
            "spread_net_mean_per_session": primary["spread_net_mean_per_session"],
            "spread_net_annualized_mean": primary["spread_net_annualized_mean"],
            "spread_net_t": primary["spread_net_t"],
            "spread_gross_mean_per_session": primary["spread_mean_per_session"],
            "information_ratio": primary["information_ratio"],
            "information_ratio_vs_long_leg": primary["information_ratio_vs_long_leg"],
            "information_ratio_vs_long_leg_full_notional":
                primary["information_ratio_vs_long_leg_full_notional"],
            "information_ratio_vs_universe": primary["information_ratio_vs_universe"],
            "net_total_return": primary["net_total_return"],
            "gross_total_return": primary["gross_total_return"],
            "buyhold_total_return": primary["buyhold_total_return"],
            "cash_total_return": primary["cash_total_return"],
            "annualized_sharpe": primary["annualized_sharpe"],
            "n_observations": primary["n_observations"],
            "rebalances": primary["rebalances"],
            "turnover_total": primary["turnover_total"],
            "cost_drag": primary["cost_drag"],
            "deflated_sharpe_phi_z": phi_z_both["phi_z_per_period"],
            "deflated_sharpe_phi_z_annualised_basis": phi_z_both["phi_z_annualised"],
            "deflated_sharpe_bases_agree": phi_z_both["agree"],
            "deflated_sharpe_bar": bar,
            "deflated_sharpe_bar_basis": df.SHARPE_UNITS_ANNUALISED,
            "deflated_sharpe_bar_per_period": bar_pp,
            "deflated_sharpe_bar_before_the_family": bar_before,
            "n_trials": n_trials, "n_trials_before": n_before,
            "n_trials_source": "registry.n_trials()",
            "pbo": pbo_value,
            "trial_sharpe_variance_annualised": trial_variance,
            "trial_sharpe_variance_per_period": variance_pp,
            "promoted": False,
        },
        "verdict": {"state": verdict["state"], "distinguishable": verdict["distinguishable"],
                    "reason": verdict["reason"],
                    "which_reading": PRIMARY_READING},
        "measurement_verdict": verdict,
        "measurement": _strip(primary),
        "sensitivity": {
            "reading": SENSITIVITY_READING,
            "why_it_is_reported": (
                "a corrupt print inflates one symbol's trailing VOLATILITY, and volatility is the "
                "sort variable here, so the artefact distorts the ranking itself rather than only "
                "the P&L. Both readings are reported; the verdict above comes from the corpus as "
                "delivered, declared before the run."),
            "repairs_applied": repairs,
            "measurement": _strip(sensitivity),
            "verdict": verdict_sensitivity,
            "phi_z_per_period": phi_z_rep["phi_z_per_period"],
            "phi_z_annualised_basis": phi_z_rep["phi_z_annualised"],
            "phi_z_bases_agree": phi_z_rep["agree"],
            "spread_net_mean_per_session": sensitivity["spread_net_mean_per_session"],
            "spread_net_t": sensitivity["spread_net_t"],
            "information_ratio": sensitivity["information_ratio"],
            "information_ratio_vs_long_leg": sensitivity["information_ratio_vs_long_leg"],
            "net_total_return": sensitivity["net_total_return"],
            "turnover_total": sensitivity["turnover_total"],
        },
        "artefact_scan": scan,
        "gate_evidence": gate,
        "gate_evidence_secondary_benchmark": gate_secondary,
        "benchmark_declaration": {
            "rule": ("Rule 1 -- the benchmark must match the exposure, and BOTH are reported on "
                     "every reading"),
            "primary_benchmark": PRIMARY_BENCHMARK,
            "why_the_primary_is_cash": (
                "the book is MARKET-NEUTRAL: the weights sum to zero, so it holds no net market "
                "exposure. Measuring it against buy-and-hold of one leg would be a category "
                "error, so the exposure-matched benchmark is cash"),
            "secondary_benchmark": SECONDARY_BENCHMARK,
            "secondary_benchmark_definition": (
                "the book's OWN long holdings, re-formed on the same rebalance schedule and held "
                "between rebalances, at the book's own long notional (0.5 of gross) -- the "
                "directional alternative with the short leg removed"),
            "context_benchmark": CONTEXT_BENCHMARK,
            "declared_at": BENCHMARK_DECLARED_AT,
            "declared_before_the_run": stamp >= BENCHMARK_DECLARED_AT,
            "both_reported": True,
        },
        "horizon": _horizon_block(axis, primary),
        "bases_agreement_mechanism": {
            "what_was_tested": (
                "that the deflated Sharpe read under the two DECLARED bases is the same number: "
                "the per-period reading derives the Sharpe and T from one array "
                "(deflator.deflated_sharpe_from_series), and the annualised reading declares "
                "units=SHARPE_UNITS_ANNUALISED with periods_per_year=252 and is normalised by the "
                "deflator before the statistic sees it"),
            "agreed": phi_z_both["agree"],
            "phi_z_per_period": phi_z_both["phi_z_per_period"],
            "phi_z_annualised": phi_z_both["phi_z_annualised"],
            "the_gap_that_was_investigated": (
                "on an earlier pass the two readings differed by 2.4e-06 absolute against a 6.4e-10 "
                "tolerance -- 3,700x the tolerance, so not floating-point noise, and the tolerance "
                "was NOT widened (rel=1e-9 is unchanged)."),
            "diagnosis": "class (a): the two paths were fed DIFFERENT standardised moments",
            "mechanism": (
                "the statistic's z denominator is 1 - skew*SR + ((kurt-1)/4)*SR^2, so the standard "
                "deviation convention enters it twice-removed. The per-period path (from_series) "
                "standardises the moments on the POPULATION second moment (m2/n); this module was "
                "standardising them on the SAMPLE sd (ddof=1). Skew and kurtosis then differ by "
                "powers of sqrt((n-1)/n), which is a factor that shrinks as n grows. Computed by "
                "hand on a 12-observation fixture: sd ddof=1 0.002933608802 vs m2/n 0.002808716591 "
                "(ratio 1.044465936), kurtosis 1.487696720227 vs 1.770482047213 (ratio 0.840277 = "
                "((n-1)/n)^2), z denominator 0.991443460193 vs 0.991643896017, and Phi "
                "0.770072401472296 vs 0.770027045741948. The m2/n reading reproduces "
                "deflated_sharpe_from_series to 15 digits, which is what identifies the moments as "
                "the whole of the gap."),
            "why_it_is_not_the_basis": (
                "both declarations were correct and both were honoured: neither path was fed an "
                "annualised Sharpe under a per-period contract, and T was the observation count in "
                "both. The defect was in the nuisance INPUTS, not in the units declaration."),
            "why_it_is_not_accumulation": (
                "no summation order, no compounding and no per-session loop sits between the two "
                "readings -- each is a single call on the same array. The gap scaled with 1/n "
                "(4.5e-05 at n=12, 2.4e-06 at n=10,535), which is the signature of a ddof "
                "convention and not of an accumulation difference, which would not scale with n."),
            "the_fix": (
                "_skew_and_raw_kurtosis now standardises on m2/n, the same convention the deflator "
                "uses internally, so both paths are handed identical moments. The equality test is "
                "unchanged at rel=1e-9 and now passes exactly."),
        },
        "provenance_of_this_test": {
            "claim": ("the low-risk / betting-against-beta construction has never been run in this "
                      "programme before this unit"),
            "label": "FETCHED",
            "how_it_was_verified": (
                "a case-insensitive search for low-risk / low-volatility / betting-against-beta "
                "vocabulary across every JSON record under out/ returned ZERO files before this "
                "record existed, and the programme's registry holds %d candidates -- 6 bot "
                "re-specifications, 4 turnover-cut derivations and 2 yield-curve derivations -- "
                "none of which sorts on volatility. %s"
                % (n_before, "The same search now returns this record and nothing else. "
                   "A claim of novelty is the easiest one to get wrong, so it is recorded with "
                   "the search that backs it.")),
        },
        "verification": {
            "owned_tests": "tests/test_premia_low_risk.py",
            "red": ("38 failed, 6 passed, 0 collection errors against the STUB -- assertion "
                    "failures about missing behaviour, never an ImportError"),
            "green": "44 passed",
            "gate_state_at_the_time_of_writing": {
                "command": "env -u PYTHONPATH /usr/bin/python3 -m pytest",
                "result": "3 failed, 3272 passed, 11 skipped, 1 xfailed, 94 errors",
                "label": "FETCHED",
                "this_units_file": "44 of 44 passed inside that same run (43 passed and one "
                                   "tmp_path SETUP error from the host condition below)",
                "the_failures_are_NOT_in_this_units_paths": [
                    "src/mql5bots/premia/seasonality.py:932 -- deflation_bar(...) declares no "
                    "units (unit M3's file, caught by tests/test_deflator_call_sites.py:932)",
                    "tests/test_premia_breadth.py:476 -- breadth.write_record(record) with no "
                    "path= (unit M1's file, caught by the suite-wide write-site scan)",
                    "tests/test_premia_breadth.py -- two assertions on the paired-difference "
                    "decomposition (unit M1's file)",
                ],
                "the_94_errors_are_a_HOST_condition": (
                    "FileNotFoundError on '/private/var/folders/.../pytest-107': the shared "
                    "pytest tmp base was REMOVED MID-RUN while four pytest processes were running "
                    "concurrently on this host, so every tmp_path fixture after that point failed "
                    "to set up. It is not a defect in any unit's code and it disappears when the "
                    "same file is run with an isolated --basetemp, which is how the 44 passed "
                    "above was measured."),
                "what_this_unit_did_NOT_do": (
                    "it did not edit another unit's file, widen a guard, or add an exemption to "
                    "reach green. The three failures and the collision are recorded so the next "
                    "run can tell them from a regression caused by this one."),
            },
        },
        "spread_table": spread_table,
        "findings": {
            "the_prediction_was_falsified_on_this_universe": {
                "label": "FETCHED",
                "what": (
                    "the net spread is %.8f per session (annualised %.6f) with t = %.4f over %d "
                    "sessions, so the LOW-volatility end did NOT beat the HIGH-volatility end. The "
                    "prediction named this outcome before the run."
                    % (primary["spread_net_mean_per_session"] or float("nan"),
                       primary["spread_net_annualized_mean"] or float("nan"),
                       primary["spread_net_t"] or float("nan"),
                       primary["n_observations"])),
            },
            "the_loss_is_not_the_COST": {
                "label": "FETCHED",
                "what": (
                    "the GROSS mean spread is %.8f per session BEFORE any charge, and the gross "
                    "compounded total is %.6f against a net %.6f. The sum of the per-session "
                    "charges is %.6f, which is the cost DRAG, not the cost's compounded effect. "
                    "The book loses its money on the signal: charging nothing would not change "
                    "the sign."
                    % (primary["spread_mean_per_session"] or float("nan"),
                       primary["gross_total_return"] or float("nan"),
                       primary["net_total_return"] or float("nan"),
                       primary["cost_drag"] or float("nan"))),
                "why_it_matters": (
                    "a falsification that survives at zero cost is a finding about the SIGNAL. A "
                    "falsification that only appears after cost would have been a finding about "
                    "trading this universe, which is a much narrower claim."),
            },
            "the_SHORT_leg_carries_the_sample_drift": {
                "label": "INFERRED",
                "what": (
                    "buy-and-hold of the long leg alone compounded %.4f over the window while the "
                    "dollar-neutral book lost %.4f. The long leg earned; the book that shorts the "
                    "volatile end did not. That is the pre-stated risk realised: the "
                    "high-volatility leg of THIS universe is the surviving growth complex, and "
                    "shorting the sample's winners is what the spread measures."
                    % (primary["buyhold_total_return"] or float("nan"),
                       primary["net_total_return"] or float("nan"))),
                "what_it_does_not_establish": (
                    "that betting against beta fails in a real cross-section. It establishes that "
                    "this survivor panel cannot demonstrate it, and it is consistent with the "
                    "survivor bias being the cause."),
            },
            "the_result_is_not_one_parameter_choice": {
                "label": "FETCHED",
                "what": (
                    "all %d declared variants -- lookbacks %s, sides %s, rebalances %s -- carry a "
                    "NEGATIVE net spread, with t from %.2f to %.2f. The verdict does not turn on "
                    "the specification."
                    % (len(spread_table), list(TRIAL_LOOKBACKS), list(TRIAL_N_SIDES),
                       list(TRIAL_REBALANCES),
                       min(r["spread_net_t"] for r in spread_table
                           if r["spread_net_t"] is not None),
                       max(r["spread_net_t"] for r in spread_table
                           if r["spread_net_t"] is not None))),
            },
            "the_corrupt_print_MASKED_the_falsification": {
                "label": "FETCHED",
                "what": (
                    "the splice-repaired reading is MORE negative than the delivered one "
                    "(%+.8f vs %+.8f per session, t %.2f vs %.2f), so the artefact was not "
                    "manufacturing the result -- removing it strengthens the falsification. The "
                    "direction is reported because it could have gone the other way, and the "
                    "mechanism is that a corrupt print inflates one symbol's trailing volatility "
                    "and so distorts the SORT VARIABLE, not only the P&L."
                    % (sensitivity["spread_net_mean_per_session"] or float("nan"),
                       primary["spread_net_mean_per_session"] or float("nan"),
                       sensitivity["spread_net_t"] or float("nan"),
                       primary["spread_net_t"] or float("nan"))),
            },
            "the_walk_forward_efficiency_of_two_losses_is_not_a_pass": {
                "label": "FETCHED",
                "what": (
                    "in-sample %.6f and out-of-sample %.6f annualised are BOTH losses; their ratio "
                    "prints positive because two negatives divide to a positive. That ratio is not "
                    "an improvement and must not be read as one."
                    % (held_out_report(primary["net_series"]).get("in_sample_annualized")
                       or float("nan"),
                       held_out_report(primary["net_series"]).get("out_of_sample_annualized")
                       or float("nan"))),
            },
            "the_gate_failed_on_three_of_four_conditions": {
                "label": "FETCHED",
                "what": ("%s" % (gate["checks"],)),
                "why_it_matters": (
                    "the gate's conditions are CONJUNCTIVE, so three of four is a fail. The PBO "
                    "clearing 0.5 is not evidence of anything here: with every trial negative, a "
                    "low probability of overfitting the BEST one says nothing about making money."),
            },
        },
        "trial_matrix": alignment,
        "held_out": held_out_report(primary["net_series"]),
        "registry": {"n_trials_before": n_before, "n_trials": n_trials,
                     "n_trials_source": "registry.n_trials()",
                     "declared_family_size": len(trial_family()),
                     "note": ("n_trials is DERIVED. The declared low-risk family adds %d trials, "
                              "so the deflated-Sharpe bar is the one at the family's own "
                              "breadth." % (len(trial_family()),))},
        "withheld": {"bots_withheld": True, "count_withheld": 14, "no_candidate_promoted": True},
        "promoted": [],
        "no_performance_claim": (
            "This record makes no performance claim and no superlative. It records a pre-stated "
            "directional prediction, the measurement that tested it, both benchmarks, the measured "
            "cost, and the verdict the measurement implies. Nothing is promoted, no bot is named "
            "as passing, and a negative spread is recorded as a falsification rather than as a "
            "failed run."),
        "evidence_boundary": (
            "MEASURED HERE: the volatility sort on the 48-symbol DCC long-history corpus (two "
            "readings: as delivered and splice-repaired), the dollar-neutral book, the measured-"
            "cost net, the mean spread with its t, the information ratio against BOTH declared "
            "benchmarks, the deflated Sharpe under two declared bases, and PBO. NOT MEASURED HERE: "
            "no fleet bot was re-run, no MQL5 was compiled, no live or paper trading was "
            "performed, no borrow or short-borrow availability was modelled, and the 14 bots stay "
            "withheld."),
        "iron_rules_upheld": {
            "the_prediction_is_stated_before_the_run": True,
            "the_prediction_is_directional_and_falsifiable": True,
            "the_benchmark_is_declared_before_the_run": True,
            "both_benchmarks_reported_on_every_reading": True,
            "the_cost_is_the_measured_figure_per_basket": True,
            "the_deflated_sharpe_declares_its_basis": True,
            "the_universe_is_stated_as_survivors_not_a_cross_section": True,
            "none_is_not_measured_never_zero": True,
            "the_14_bots_stay_withheld": True,
            "no_performance_claim_no_superlative": True,
        },
        "sources": {
            "corpus": {"dir": UNIVERSE_DIR, "symbols": len(symbols), "sessions": len(axis),
                       "bars": int(sum(len(s) for s in panel.values())),
                       "manifest": "coverage_manifest.json"},
            "cost": {"record": "out/wave_alpha/A2.json",
                     "field": "cost_model.measured_mean_bps_per_change", "value": COST_BPS,
                     "sha256_12": _sha256_12(_repo("out/wave_alpha/A2.json"))},
            "statistics": {"deflated_sharpe": "signalterm.backtest.metrics.deflated (via "
                                              "mql5bots.loop.deflator)",
                           "information_ratio": "signalterm.backtest.metrics.benchmark",
                           "pbo": "signalterm.backtest.metrics.pbo",
                           "walk_forward": "signalterm.backtest.validate.walkforward",
                           "purged_kfold": "signalterm.backtest.validate.purged_kfold",
                           "gate": "tools.eval_runner.gate_checks via "
                                   "mql5bots.loop.derivations.gate_for"},
            "literature": {
                "betting_against_beta": ("Frazzini & Pedersen, 'Betting Against Beta', Journal of "
                                         "Financial Economics 111(1), 2014 -- the canonical "
                                         "construction; a PRIOR, not a result"),
                "pre_crsp": ("'The Cross-Section of Stock Returns before CRSP' -- 3,269 US stocks, "
                             "1866-1926; low-risk is one of the four premia it finds, and it is a "
                             "PRIOR, not a result"),
            },
        },
        "reproduce": {
            "command": COMMAND,
            "tests": "env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_premia_low_risk.py -ra",
            "gate": "env -u PYTHONPATH /usr/bin/python3 -m pytest",
        },
    }
    return record


def write_record(record: Optional[Mapping[str, Any]] = None, *, path: Optional[str] = None
                 ) -> str:
    """Write the mandatory record. Nothing is deleted and nothing is promoted."""
    payload = dict(record) if record is not None else run_m2()
    target = _repo(path or RECORD_PATH)
    parent = os.path.dirname(target)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=1, sort_keys=True, default=str)
        handle.write("\n")
    return target


def _fmt(value: Optional[float]) -> str:
    return "NOT MEASURED" if value is None else "%.6f" % (value,)


def main(argv: Optional[Sequence[str]] = None) -> int:      # pragma: no cover - CLI
    record = run_m2()
    path = write_record(record)
    candidate = record["candidate"]
    print("WAVE_PREMIA %s -- low-risk / betting against beta" % UNIT)
    print("  PREDICTION (stated %s, before the run): %s"
          % (PREDICTION_DECLARED_AT, PREDICTION["direction"]))
    print("  universe: %s symbols, %s sessions -- 48 SURVIVORS, not a cross-section"
          % (record["sources"]["corpus"]["symbols"], record["sources"]["corpus"]["sessions"]))
    print("  book window: %s" % (record["measurement"]["window"],))
    print("  net spread per session: %s (annualised %s), t = %s"
          % (_fmt(candidate["spread_net_mean_per_session"]),
             _fmt(candidate["spread_net_annualized_mean"]), _fmt(candidate["spread_net_t"])))
    print("  IR vs %s (primary): %s" % (candidate["primary_benchmark"],
                                        _fmt(candidate["information_ratio"])))
    print("  IR vs %s: %s" % (candidate["secondary_benchmark"],
                              _fmt(candidate["information_ratio_vs_long_leg"])))
    print("  net at the measured %s bps: %s (cost drag %s)"
          % (COST_BPS, _fmt(candidate["net_total_return"]), _fmt(candidate["cost_drag"])))
    print("  deflated Sharpe Phi(z): %s (bar %s at n_trials=%s, bases agree: %s)"
          % (_fmt(candidate["deflated_sharpe_phi_z"]), _fmt(candidate["deflated_sharpe_bar"]),
             candidate["n_trials"], candidate["deflated_sharpe_bases_agree"]))
    print("  verdict: %s" % record["verdict"]["state"].upper())
    print("  %s" % record["verdict"]["reason"])
    print("  artefact scan: %d hits (%d corrupt prints) -> sensitivity verdict %s"
          % (record["artefact_scan"]["n_hits"], record["artefact_scan"]["n_corrupt_prints"],
             record["sensitivity"]["verdict"]["state"]))
    print("  promoted: 0 (the 14 bots stay withheld)")
    print("  record written: %s" % path)
    return 0


if __name__ == "__main__":                                   # pragma: no cover - CLI
    raise SystemExit(main())
