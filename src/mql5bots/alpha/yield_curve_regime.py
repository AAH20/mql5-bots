"""WAVE_ALPHA unit A1 — the YIELD-CURVE MACRO REGIME as a signal, with its decision semantics.

THE CANDIDATE, AND WHY IT IS THE STRONGEST LEAD IN THE PROJECT
  The repo's own research (`macro-data/REGIME_LAYER.md`) records a yield-curve signal measured at
  **6/6 recall and 9/10 precision over 50 years**, and NOT ONE of the 14 fleet bots uses it: every
  one is an intraday FX breakout or mean-reversion rule. This is the only candidate whose input is
  a documented MACRO RELATIONSHIP rather than a price pattern.

  The three handicaps the fleet's measured costs impose on an intraday price rule do not apply
  here, and each is a MEASURED number rather than a hope:
    * horizon is months, so the retail execution latency recorded in docs/WAVE_ALPHA_BRIEF.md is
      irrelevant (this unit does not restate the figure: it was not measured here, and a latency
      number whose layer is unattributed is exactly what harness/claim_audit.py refuses);
    * turnover is a handful of trades a year, so the measured 22.185 bps cost is small against a
      move of hundreds of pips;
    * the input is FRED macro data, not OHLC.

THE SIGNAL, TRANSCRIBED — NOT INVENTED
  `curve_state` reads the FRED spread ``T10Y2Y`` (10Y minus 2Y constant-maturity Treasury yield):
  ``< 0`` is ``inverted``, ``>= 0`` is ``normal``. A **sustained inversion** is the documented rule
  of **>= 20 consecutive sessions** with ``T10Y2Y < 0``. ``regime`` is ``risk_off`` iff a sustained
  inversion, else ``risk_on``.

  ONE SEMANTIC THAT HAD TO BE TRANSCRIBED, NOT ASSUMED: FRED's daily files carry holiday rows with
  no print, and "20 consecutive sessions" counts sessions that PRINTED. A missing reading therefore
  CARRIES the run rather than resetting it. This is verified, not asserted: under this rule the
  documented 2022-07-06 -> 2024-08-27 episode runs **537 sessions**, the exact count the research
  records — a reset-on-gap reading yields only 69 and does not reproduce the documented signal at
  all.

DECISION SEMANTICS — A DIAL, NOT A TIMING SWITCH, AND NEVER A SHORT
  The research is explicit and this module enforces it: the signal "says reduce exposure in this
  regime; it does not say a recession starts in month N", and treating it as a short signal is the
  documented way traders were "run over". So `target_exposure` returns a value in **[0, 1]** and
  can never be negative: ``scale`` is the exposure KEPT in the disfavoured regime, and a ``scale``
  outside [0, 1] is REFUSED rather than clamped. The `direction="flipped"` reading (long only
  during the inversion) exists solely so the refuted reading can be measured and reported as part
  of the trial family — it is not the pre-registered rule.

NO SAME-DAY LEAK
  `executed_exposure` lags the target by one session and starts FLAT, so the position on session
  ``t`` is decided from data through ``t - 1``. The strategy can never trade on a reading it would
  not have had.

THE FRED LOOK-AHEAD — CONTROLLED BY MEASUREMENT, AND ITS RESIDUAL LIMIT STATED
  Every held FRED value is a FINAL REVISED number, so a backtest that reads today's CSV sees data
  the live trader would not have had. That is LOOK-AHEAD, and this module does not quietly ignore
  it. The disposition, measured with ALFRED vintages:

    * The SIGNAL INPUT (``T10Y2Y``) is NOT REVISED over the archived vintage span: the 2020-01-01
      and 2025-01-01 ALFRED vintages reproduce the final series EXACTLY (0 differences over 10,892
      and 12,143 observations). ``T10Y3M`` likewise: 0 differences.
    * The neighbouring yield series DO carry rare, tiny corrections — ``DGS10`` one value by
      0.02 (2 bps) and ``DGS2`` two values by 0.02 — which bounds what a revision can do here at
      2 bps, far below the zero crossing the state depends on.
    * RESIDUAL LIMIT, STATED PLAINLY: ALFRED archives no ``T10Y2Y`` vintage before ~2019, so the
      vintage equality is VERIFIED for 2020-2026 and INFERRED (from the 2 bps correction ceiling
      above) for 1976-2019. It is not verified for the whole window, and this module does not
      claim it is.
    * The revised NBER recession flag is DELIBERATELY NOT READ anywhere in this module — using a
      label that is announced months after the fact as a trading input is the precise look-ahead
      the brief forbids. It appears only in the retrospective description recorded in A1.json.

PRE-REGISTRATION IS STRUCTURAL
  ``PRIMARY_THRESHOLD``, ``PRIMARY_SCALE``, ``PRIMARY_DIRECTION``, ``TRIAL_THRESHOLDS``,
  ``TRIAL_SCALES``, ``DEV_WINDOW``, ``TEST_WINDOW`` and ``MEASURED_COST_BPS`` are pinned constants
  and the test suite asserts them, so a candidate cannot be tuned after its result is seen.

SIGNALTERM IS WIRED, NOT REBUILT
  CPCV, purged K-fold, PBO and the deflated Sharpe are `signalterm`'s own validated modules
  (``~/knowledge/signal-terminal``), adapted here exactly as ``dccsignals/validation.py`` adapts
  them in the sibling workspace: thin delegating wrappers, so there is one implementation of each
  statistic and no second one to drift from it.

SCOPE / EVIDENCE BOUNDARY
  This module computes a signal, a position, and a return arithmetic. It holds NO market data and
  reads no file except through the explicit ``load_fred_csv`` helper. The gate measurement lives in
  ``out/wave_alpha/measure_a1.py`` and its record in ``out/wave_alpha/A1.json``.
"""
from __future__ import annotations

import csv
import os
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..core import ConfigError

# ------------------------------------------------------------------ pinned constants

#: The documented rule: ">= 20 consecutive sessions with T10Y2Y < 0". Transcribed, not fitted.
SUSTAINED_INVERSION_SESSIONS = 20

#: The repo's MEASURED mean round-trip cost (22.185 bps), 4.44x the 5 bps convention the fleet's
#: backtests swept. Costs are charged PER UNIT OF EXPOSURE CHANGE at this rate.
MEASURED_COST_BPS = 22.185

#: The PRE-REGISTERED primary rule. Frozen before the test window was read, exactly once.
PRIMARY_THRESHOLD = 20
PRIMARY_SCALE = 0.0
PRIMARY_DIRECTION = "dial"

#: The PRE-REGISTERED trial family, declared so the search breadth is honest rather than implied.
TRIAL_THRESHOLDS: Tuple[int, ...] = (10, 20, 30)
TRIAL_SCALES: Tuple[float, ...] = (0.0, 0.5)

#: DEV and TEST windows. ISO dates compare lexicographically == chronologically.
DEV_WINDOW: Tuple[str, str] = ("1976-06-01", "2004-12-31")
TEST_WINDOW: Tuple[str, str] = ("2005-01-01", "2026-10-16")

_TRADING_DAYS = 252.0
_DIRECTIONS = ("dial", "flipped")

_SIGNALTERM_SRC = os.path.expanduser("~/knowledge/signal-terminal/src")
if _SIGNALTERM_SRC not in sys.path:
    sys.path.insert(0, _SIGNALTERM_SRC)


# ------------------------------------------------------------------ 1. curve state

def curve_state(value: Any) -> Optional[str]:
    """The curve state implied by one ``T10Y2Y`` reading.

    ``"inverted"`` for a negative spread, ``"normal"`` for zero or positive. A reading that is
    missing — FRED's ``.``, an empty string, or ``None`` — is **NOT MEASURED** and returns ``None``;
    it is never coerced to ``0.0`` and never silently read as "not inverted".
    """
    if value is None:
        return None
    if isinstance(value, str):
        text = value.strip()
        if not text or text == ".":
            return None
        try:
            number = float(text)
        except ValueError:
            return None
    else:
        try:
            number = float(value)
        except (TypeError, ValueError):
            return None
    return "inverted" if number < 0.0 else "normal"


# ------------------------------------------------------------------ 2. sustained inversion

def _require_threshold(threshold: Any) -> int:
    if isinstance(threshold, bool) or not isinstance(threshold, int) or threshold < 1:
        raise ConfigError("threshold must be an integer >= 1, got %r" % (threshold,))
    return threshold


def sustained_inversion(values: Sequence[Any], threshold: int = SUSTAINED_INVERSION_SESSIONS
                        ) -> List[bool]:
    """Per-session flag: has the curve been inverted for the last ``threshold`` sessions?

    The run must be CONSECUTIVE *over sessions that printed*. A ``normal`` reading RESETS it. A
    MISSING reading — a holiday row, where FRED writes ``.`` — CARRIES it: a gap carries no
    information about the curve, so it neither resets the run nor adds a session to it, and the
    flag on the gap day is the state carried in. ``None`` remains NOT MEASURED at the *reading*
    level (see :func:`curve_state`); the REGIME is a state variable that persists until a print
    contradicts it.

    This is not a convenience: it is the documented rule's own semantics, and the module is
    checked against them — the 2022-07-06 -> 2024-08-27 episode runs **537 sessions** under this
    rule, the exact count the repo's research records.
    """
    threshold = _require_threshold(threshold)
    out: List[bool] = []
    run = 0
    for value in values:
        state = curve_state(value)
        if state == "inverted":
            run += 1
        elif state == "normal":
            run = 0
        # else: missing -> carry the run unchanged
        out.append(run >= threshold)
    return out


# ------------------------------------------------------------------ 3. decision semantics

def regime(values: Sequence[Any], threshold: int = SUSTAINED_INVERSION_SESSIONS) -> List[str]:
    """``"risk_off"`` iff a sustained inversion, else ``"risk_on"``. The documented decision rule."""
    return ["risk_off" if flag else "risk_on"
            for flag in sustained_inversion(values, threshold)]


def target_exposure(values: Sequence[Any], threshold: int = SUSTAINED_INVERSION_SESSIONS,
                    scale: float = PRIMARY_SCALE, direction: str = PRIMARY_DIRECTION
                    ) -> List[float]:
    """The exposure the regime asks for, in **[0, 1]** — a dial, never a short.

    ``scale`` is the exposure KEPT in the disfavoured regime, so it must lie in [0, 1]; anything
    else raises :class:`ConfigError` rather than being silently clamped. ``direction="dial"`` is
    the pre-registered reading (full exposure in ``risk_on``, ``scale`` in ``risk_off``);
    ``direction="flipped"`` is the REFUTED reading, present only so it can be measured and
    reported alongside the primary.
    """
    try:
        scale_f = float(scale)
    except (TypeError, ValueError):
        raise ConfigError("scale must be a number in [0, 1], got %r" % (scale,))
    if not (0.0 <= scale_f <= 1.0):
        raise ConfigError("scale must be in [0, 1], got %r" % (scale,))
    if direction not in _DIRECTIONS:
        raise ConfigError("direction must be one of %s, got %r" % (list(_DIRECTIONS), direction))

    out: List[float] = []
    for flag in sustained_inversion(values, threshold):
        if direction == "dial":
            out.append(scale_f if flag else 1.0)
        else:
            out.append(1.0 if flag else scale_f)
    return out


# ------------------------------------------------------------------ 4. execution lag

def executed_exposure(targets: Sequence[float], lag: int = 1) -> List[float]:
    """The exposure actually held, lagged by ``lag`` sessions and FLAT before the first signal.

    ``executed[t] == targets[t - lag]``, and ``0.0`` for every ``t < lag``. This is the no-same-day
    -leak rule: a signal computed from session ``t`` cannot be traded on session ``t``.
    """
    if isinstance(lag, bool) or not isinstance(lag, int) or lag < 0:
        raise ConfigError("lag must be an integer >= 0, got %r" % (lag,))
    out: List[float] = []
    for i in range(len(targets)):
        j = i - lag
        out.append(float(targets[j]) if j >= 0 else 0.0)
    return out


# ------------------------------------------------------------------ 5. backtest arithmetic

def instrument_returns(closes: Sequence[float]) -> List[Optional[float]]:
    """Close-to-close returns of the instrument. The first entry is ``None`` (NOT MEASURED)."""
    prices = _require_prices(closes)
    out: List[Optional[float]] = [None]
    for i in range(1, len(prices)):
        out.append(prices[i] / prices[i - 1] - 1.0)
    return out


def strategy_returns(closes: Sequence[float], exposure: Sequence[float],
                     cost_bps: float = 0.0) -> List[Optional[float]]:
    """Net returns: ``exposure[t] * r[t]`` less ``cost_bps`` charged on ``|d exposure|`` at ``t``.

    Cost is charged PER UNIT OF EXPOSURE CHANGE — the model the measured cost implies (a switch
    costs a switch, a hold costs nothing) — rather than one flat number per session.
    """
    prices = _require_prices(closes)
    if len(exposure) != len(prices):
        raise ConfigError("exposure has %d entries but closes has %d — refusing a ragged backtest"
                          % (len(exposure), len(prices)))
    rate = float(cost_bps) / 1e4
    gross = instrument_returns(prices)
    out: List[Optional[float]] = [None]
    for i in range(1, len(prices)):
        cost = rate * abs(float(exposure[i]) - float(exposure[i - 1]))
        out.append(float(exposure[i]) * gross[i] - cost)
    return out


def buyhold_returns(closes: Sequence[float]) -> List[Optional[float]]:
    """The ALTERNATIVE: fully invested, zero cost, on the identical window and axis."""
    return instrument_returns(closes)


def _require_prices(closes: Sequence[float]) -> List[float]:
    if closes is None or isinstance(closes, (str, bytes)):
        raise ConfigError("closes must be a sequence of numbers, got %r" % (closes,))
    prices: List[float] = []
    for i, value in enumerate(closes):
        try:
            price = float(value)
        except (TypeError, ValueError):
            raise ConfigError("closes[%d] must be a number, got %r" % (i, value))
        if price <= 0.0:
            raise ConfigError("closes[%d] must be positive, got %r" % (i, value))
        prices.append(price)
    return prices


# ------------------------------------------------------------------ 6. the trial family

def trial_family() -> List[Dict[str, Any]]:
    """The PRE-REGISTERED trial family, in declared order. The first entry is the primary.

    Six dial readings (``TRIAL_THRESHOLDS`` x ``TRIAL_SCALES``), the buy-and-hold alternative, and
    the refuted sign-flipped reading — eight trials. Declaring the breadth up front is what makes
    the deflated-Sharpe correction honest: the benchmark a selected Sharpe must beat grows with it.
    """
    family: List[Dict[str, Any]] = [{
        "name": "primary", "kind": "regime", "threshold": PRIMARY_THRESHOLD,
        "scale": PRIMARY_SCALE, "direction": PRIMARY_DIRECTION,
    }]
    for threshold in TRIAL_THRESHOLDS:
        for scale in TRIAL_SCALES:
            if threshold == PRIMARY_THRESHOLD and scale == PRIMARY_SCALE:
                continue                       # already named "primary"
            family.append({
                "name": "dial_k%d_s%02d" % (threshold, int(scale * 100)),
                "kind": "regime", "threshold": threshold, "scale": scale, "direction": "dial",
            })
    family.append({
        "name": "buyhold", "kind": "buyhold", "threshold": PRIMARY_THRESHOLD,
        "scale": PRIMARY_SCALE, "direction": PRIMARY_DIRECTION,
    })
    family.append({
        "name": "flipped_k20_s0", "kind": "regime", "threshold": PRIMARY_THRESHOLD,
        "scale": PRIMARY_SCALE, "direction": "flipped",
    })
    return family


# ------------------------------------------------------------------ 7. signalterm adapters

def information_ratio(returns: Sequence[float], benchmark_returns: Sequence[float],
                      annualization: float = _TRADING_DAYS) -> Optional[float]:
    """Annualized active return over annualized tracking error, vs an injected benchmark.

    Delegates to ``signalterm.backtest.metrics.benchmark.benchmark_stats``. ``None`` when the
    statistic cannot be measured — NOT MEASURED, never ``0.0``.
    """
    from signalterm.backtest.metrics.benchmark import benchmark_stats

    return benchmark_stats(list(returns), list(benchmark_returns),
                           annualization=annualization).information_ratio


def deflated_sharpe_probability(sharpe: Optional[float], n_trials: Optional[float],
                                trial_sharpe_variance: Optional[float],
                                sample_length: Optional[float], skew: Optional[float],
                                kurtosis: Optional[float], *,
                                units: str, periods_per_year: Optional[float] = None
                                ) -> Optional[float]:
    """``Phi(z)`` of the deflated excess Sharpe, routed through ``mql5bots.loop.deflator``.

    ``kurtosis`` is RAW (normal ~= 3), which is what the statistic expects.

    THE BASIS IS A REQUIRED ARGUMENT, AND IT IS FORWARDED TO THE DEFLATOR -- not assumed here.
    ``signalterm``'s statistic takes a PER-PERIOD Sharpe with ``T`` = the number of return
    OBSERVATIONS, and it is not scale-invariant in the Sharpe: ``z`` carries ``sqrt(T - 1)``, so an
    ANNUALISED Sharpe with a session count inflates ``z`` by roughly ``sqrt(periods_per_year)`` and
    the moment term disagrees as well. This function used to import the statistic directly and
    forward whatever it was given, which made the units defect invisible at its only live caller
    (``out/wave_alpha/measure_a1.py`` fed it an annualised Sharpe with a session count). A caller
    holding an annualised figure must now say so:

        units=deflator.SHARPE_UNITS_ANNUALISED, periods_per_year=252

    A caller holding the book's own return series should use
    ``mql5bots.loop.deflator.deflated_sharpe_from_series`` instead: the per-period Sharpe and ``T``
    are then derived from ONE array and cannot disagree. ``None`` -- NOT MEASURED -- for missing
    inputs; the deflator raises on an unknown or contradictory basis, which is the contract working.
    """
    from mql5bots.loop import deflator as _deflator

    return _deflator.deflated_sharpe_probability(
        sharpe, n_trials=n_trials, trial_sharpe_variance=trial_sharpe_variance,
        sample_length=sample_length, skew=skew, kurtosis=kurtosis,
        units=units, periods_per_year=periods_per_year)



def probability_of_backtest_overfitting(returns: Optional[Sequence[Sequence[float]]],
                                        n_splits: int = 16) -> Optional[float]:
    """PBO (CSCV, Bailey et al. 2014) over an EQUAL-LENGTH trial matrix. Delegates to ``signalterm``.

    ``None`` — NOT MEASURED — when fewer than two trials are supplied; a single trial has no
    selection to overfit and a fabricated ``0.0`` would be a false clearance.
    """
    from signalterm.backtest.metrics.pbo import probability_of_backtest_overfitting as _pbo

    trials = [list(row) for row in (returns or []) if row]
    if len(trials) < 2:
        return None
    width = min(len(row) for row in trials)
    if width < 2:
        return None
    return _pbo([row[:width] for row in trials], n_splits=n_splits)


def cpcv_paths(n_samples: int, n_groups: int, n_test_groups: int, purge: int = 0,
               embargo: int = 0):
    """Combinatorial purged CV path enumeration. Delegates to ``signalterm``."""
    from signalterm.backtest.validate.cpcv import combinatorial_purged_cv

    return combinatorial_purged_cv(n_samples, n_groups, n_test_groups, purge=purge, embargo=embargo)


def purged_kfold_splits(n_samples: int, n_splits: int, horizon: int = 0, embargo: int = 0):
    """Purged K-fold split. Delegates to ``signalterm``."""
    from signalterm.backtest.validate.purged_kfold import purged_kfold

    return purged_kfold(n_samples, n_splits, horizon=horizon, embargo=embargo)


# ------------------------------------------------------------------ 8. data loading

def load_fred_csv(path: str) -> Tuple[List[str], List[Optional[float]]]:
    """Read a FRED ``fredgraph.csv`` into ``(dates, values)``.

    FRED writes a missing observation as ``.``; that becomes ``None`` (NOT MEASURED), never ``0.0``.
    """
    dates: List[str] = []
    values: List[Optional[float]] = []
    with open(path, "r", newline="") as handle:
        reader = csv.reader(handle)
        next(reader, None)                     # header
        for row in reader:
            if len(row) < 2:
                continue
            text = row[1].strip()
            if not text or text == ".":
                value: Optional[float] = None
            else:
                try:
                    value = float(text)
                except ValueError:
                    value = None
            dates.append(row[0].strip())
            values.append(value)
    return dates, values


def align_on_dates(dates_a: Sequence[str], values_a: Sequence[Any],
                   dates_b: Sequence[str], values_b: Sequence[Any]
                   ) -> Tuple[List[str], List[Any], List[Any]]:
    """Inner-join two dated series on their common dates, in ascending date order.

    The strategy and its alternative must be scored on the IDENTICAL axis; this is the join that
    guarantees it rather than asserting it.
    """
    lookup_b = dict(zip(dates_b, values_b))
    common: List[str] = []
    left: List[Any] = []
    right: List[Any] = []
    for date, value in zip(dates_a, values_a):
        if date in lookup_b:
            common.append(date)
            left.append(value)
            right.append(lookup_b[date])
    return common, left, right
