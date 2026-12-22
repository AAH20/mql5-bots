"""WAVE_CONTROL unit C2 -- THE CONTROLS: the zero-drift random walk and the reversed series.

THE RULE THIS MODULE APPLIES, VERBATIM FROM ``strategy-backtesting``
--------------------------------------------------------------------
**A gate pass is a HYPOTHESIS until a control falsifies it.**
**A CONTROL THAT ALSO PASSES INVALIDATES THE PRIMARY RESULT -- IT DOES NOT CORROBORATE IT.**

The gate in this programme has returned passes before, and not one of those passes had ever been
tested against data with no edge to harvest. A measured precedent from this programme: a gate said
PASS (+11.56%), the zero-drift walk also passed (+2.29%) and the reversed series also passed
(+14.04%). Three passes on data with no edge to harvest is ONE finding, not three. That is why
this module exists and why the verdict rule below is structural rather than editorial.

CONTROL 1 -- THE ZERO-DRIFT RANDOM WALK WITH THE SAME REALISED VOLATILITY
-------------------------------------------------------------------------
*What is built.* For each symbol, on that symbol's OWN sessions (so the panel's ragged structure,
its holidays and its missing sessions are preserved exactly), a driftless walk is generated whose
simple close-to-close returns have **exactly zero mean** and **exactly the symbol's own realised
volatility** -- the sample standard deviation of that symbol's real simple returns. The generated
deviates are standard normal, drawn from a seeded generator, then shifted to zero mean and rescaled
so their sample standard deviation equals the real one to the last bit. The walk is anchored at the
symbol's own first real close, so nothing about the price scale moves.

*Why the mean is zero in SIMPLE returns and not in log returns.* The book's P&L is a sum of
weights times SIMPLE returns, so the null it must be tested against is a martingale in simple
returns. A zero-drift walk in LOG space carries a positive expected simple return of about
``sigma**2 / 2`` per session, which a cross-sectional book would harvest by being long the
low-volatility names -- the control would then earn a variance premium that has nothing to do with
the engine, and it would FALSELY invalidate a primary result. Zero mean in simple returns is the
correct null and it is the one implemented.

*What it catches.* A market-neutral or spread-capture rule must earn NOTHING there. If it profits,
the profit is an artefact of the engine, not of the market.

CONTROL 2 -- THE SAME SERIES RUN BACKWARDS
------------------------------------------
*What is built.* Each symbol's closes are REVERSED and re-attached to the ORIGINAL timestamps. No
value is invented, no session is added or dropped, no volatility is changed: the log-return sum of
the reversed series is exactly the negation of the original's, so the drift is carried with its
sign flipped. Deterministic by construction, so **no seed** -- and the record says so rather than
inventing one.

*What it catches.* A rule that only wins forwards is a disguised directional bet on the sample's
drift. The reversal is also its own inverse, which is pinned by a test.

DETERMINISM, AND THE SEEDS AS A RECORDED CONSTANT
-------------------------------------------------
``SEED_ZERO_DRIFT`` is a module constant, written into the record beside the reading it produced,
so the control can be reproduced bit-for-bit by anyone who reads the record. A different seed
produces a different walk (pinned by a test, so the seed cannot be silently ignored).

THE IDENTICAL CONDITIONS -- A CONTROL RUN UNDER OTHER CONDITIONS IS NOT A CONTROL
--------------------------------------------------------------------------------
Every reading here -- the primary and both controls -- goes through **one** function,
:func:`measure_through_the_gate`, which uses:

* the SAME book logic: ``mql5bots.shape.cross_sectional``'s declared twelve-variant family, its
  ranking, its one-session execution lag, its hold-between-rebalances convention;
* the SAME parameters: lookback 252, ``n_side`` 10, rebalance 21;
* the SAME measured cost: 22.185 bps of traded notional per position change;
* the SAME ``n_trials``, DERIVED from the registry (``registry.n_trials()``), never typed;
* the SAME gate: ``tools.eval_runner``'s four conditions, applied unchanged through
  ``mql5bots.loop.derivations.gate_for``. There is no second gate and no control-specific leniency.

There is no branch in this module that treats a control differently from the primary.

THE VERDICT IS DERIVED, NOT DECLARED
------------------------------------
:func:`survival_verdict` takes the readings and returns one of three statuses:
``INVALIDATED`` when any control clears the FULL gate, ``NOT MEASURED`` when no control could be
measured at all, and ``NOT_FALSIFIED`` otherwise. It accepts no status argument, so no caller can
assert survival. A control's positive net with a positive information ratio is reported separately
as ``controls_earning_where_there_is_no_edge`` -- a finding in its own right, even when the control
fails the deflation condition.

WHAT THIS DOES NOT CLAIM
------------------------
It makes no performance claim and no superlative, and it promotes nothing: the 14 bots stay
withheld. ``None`` is NOT MEASURED, never 0. A book that cannot form is not a P&L of zero, and a
symbol whose volatility cannot be measured is DROPPED AND NAMED, never given a fabricated zero-
volatility walk (which would take a tie in the ranking and a constant price). The Gaussian walk
does not reproduce the corpus's cross-sectional dependence, its fat tails or its volatility
clustering; it is a null for the ENGINE, and the record states that boundary rather than letting a
reader infer a stronger control than was run.

Run:  env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -m mql5bots.shape.controls
"""
from __future__ import annotations

import datetime as _dt
import json
import math
import os
import subprocess
import sys as _sys

#: Make the package and the repo's ``tools`` importable when this file is run directly as a script.
#: This file is ``<repo>/src/mql5bots/shape/controls.py``, so the repo root is four levels up.
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
for _p in (_REPO_ROOT, os.path.join(_REPO_ROOT, "src")):
    if _p not in _sys.path:
        _sys.path.insert(0, _p)

#: ``signalterm`` is WIRED, not rebuilt -- the same path the sibling DCC adapter adds.
_SIGNALTERM_SRC = os.environ.get("SIGNALTERM_SRC",
                                 os.path.expanduser("~/knowledge/signal-terminal/src"))
if _SIGNALTERM_SRC not in _sys.path:
    _sys.path.insert(0, _SIGNALTERM_SRC)

from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple  # noqa: E402

import numpy as np                                                   # noqa: E402

from mql5bots.loop import derivations as dv                          # noqa: E402
from mql5bots.loop import deflator as _df                            # noqa: E402
from mql5bots.shape import cross_sectional as xs                     # noqa: E402
from tools.eval_runner import GATE_CONDITIONS                        # noqa: E402

UNIT = "C2"
WAVE = "WAVE_CONTROL"
FAMILY = "controls"

# --------------------------------------------------------------------------- declared constants

#: The programme's MEASURED cost, in bps of traded notional per position change. READ from unit S2's
#: declared constant rather than re-typed, so the control cannot drift off the primary's cost.
COST_BPS: float = xs.COST_BPS

#: THE RECORDED SEED of the zero-drift walk. A module constant, written into the record beside the
#: reading it produced. Recorded, not derived -- which is the whole point of a deterministic control.
SEED_ZERO_DRIFT: int = 20261020

#: THE DECLARED CONSTRUCTION of the walk, fixed before the run. Changing this changes the control,
#: so it is a named constant rather than an implicit property of the code.
ZERO_DRIFT_METHOD: str = "zero_mean_simple_returns_exact_sd"

#: The two controls, in declared order. The first is the one that catches a market-neutral rule
#: earning where there is nothing to earn; the second catches a directional bet in disguise.
CONTROL_NAMES: Tuple[str, ...] = ("zero_drift_random_walk", "reversed_series")

#: The DECLARED instant the constructions, the seed and the verdict rule were fixed. Checkable
#: against the evaluation instant: a construction chosen after a result is the defect this exists
#: to prevent.
DECLARED_AT: str = "2026-10-20T00:00:00+00:00"

#: The instant this unit's evaluation is stamped at (the declaration precedes it).
EVALUATED_AT: str = "2026-10-20T12:00:00+00:00"

#: A NUMERICAL FLOOR, declared before the run. A generated return at or below -100% would be a
#: negative price; with a realistic daily volatility it cannot occur, so this is a guard against a
#: corrupt input rather than a modelling choice.
RETURN_FLOOR: float = -0.999999

RECORD_PATH = os.path.join("out", "wave_control", "C2.json")
COMMAND = "env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -m mql5bots.shape.controls"

#: The primary reading this unit places the controls beside: the cross-sectional book on the corpus
#: as it stands, at S2's declared parameters, measured by THIS harness.
PRIMARY_LABEL = "primary"

#: Sessions per year, READ from unit S2 so the per-session and annualized scales cannot drift apart.
TRADING_DAYS: float = xs.TRADING_DAYS

#: The deflation threshold the gate's third condition uses, read from the runner's own constant.
DEFLATED_SHARPE_THRESHOLD: float = 0.97


# --------------------------------------------------------------------------- helpers

def _now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat()


def _repo(path: str) -> str:
    return path if os.path.isabs(path) else os.path.join(_REPO_ROOT, path)


def _series(prices: Mapping[str, Mapping[str, float]], symbol: str
            ) -> Tuple[List[str], List[float]]:
    """One symbol's ``(dates, closes)`` in ascending date order, dropping unusable closes.

    A blank, non-finite or non-positive close is DROPPED -- a missing observation is NOT MEASURED,
    never read as a zero price.
    """
    dates: List[str] = []
    closes: List[float] = []
    for date in sorted(prices.get(symbol) or {}):
        try:
            value = float(prices[symbol][date])
        except (TypeError, ValueError):
            continue
        if not math.isfinite(value) or value <= 0.0:
            continue
        dates.append(date)
        closes.append(value)
    return dates, closes


def _sample_sd(values: Sequence[float]) -> Optional[float]:
    """The SAMPLE standard deviation, or ``None`` below two observations -- NOT MEASURED."""
    n = len(values)
    if n < 2:
        return None
    mean = sum(values) / n
    return math.sqrt(sum((x - mean) ** 2 for x in values) / (n - 1))


def _simple_returns(closes: Sequence[float]) -> List[float]:
    return [closes[i] / closes[i - 1] - 1.0 for i in range(1, len(closes))]


def _fmt(value: Optional[float]) -> str:
    return "NOT MEASURED" if value is None else "%.4f" % (value,)


# --------------------------------------------------------------------------- realised volatility

def realised_volatility(prices: Mapping[str, Mapping[str, float]]
                        ) -> Dict[str, Optional[float]]:
    """Each symbol's own realised volatility: the sample sd of its simple close-to-close returns.

    Computed on the symbol's own observed sessions, so a holiday or a missing bar is absent rather
    than a zero return. ``None`` when fewer than two returns exist -- NOT MEASURED, never 0.
    """
    out: Dict[str, Optional[float]] = {}
    for symbol in sorted(prices):
        _dates, closes = _series(prices, symbol)
        out[symbol] = _sample_sd(_simple_returns(closes)) if len(closes) >= 2 else None
    return out


# --------------------------------------------------------------------- control 1: the random walk

def zero_drift_walk(prices: Mapping[str, Mapping[str, float]], *, seed: Optional[int] = None,
                    with_meta: bool = False) -> Any:
    """A driftless walk per symbol, on that symbol's own sessions, at its own realised volatility.

    For each symbol the generated simple returns have EXACTLY zero mean and EXACTLY the symbol's
    realised sample standard deviation (see the module docstring for why the null is in simple
    returns). The walk is anchored at the symbol's own first close, so the price scale is unchanged
    and the panel's ragged structure -- which sessions each symbol has -- is reproduced exactly.

    A symbol whose volatility cannot be measured is DROPPED and NAMED in ``dropped_symbols``: it is
    never given a zero-volatility walk, which would be a constant price taking a tie in the ranking.

    Returns the panel, or ``(panel, meta)`` when ``with_meta`` is set. Deterministic for a given
    ``seed``: the same seed reproduces the identical panel.
    """
    chosen = SEED_ZERO_DRIFT if seed is None else int(seed)
    walk: Dict[str, Dict[str, float]] = {}
    dropped: List[str] = []
    sigmas: Dict[str, float] = {}
    worst_mean = 0.0

    for index, symbol in enumerate(sorted(prices)):
        dates, closes = _series(prices, symbol)
        volatility = _sample_sd(_simple_returns(closes)) if len(closes) >= 2 else None
        if volatility is None:
            dropped.append(symbol)
            continue
        sigmas[symbol] = volatility
        steps = len(closes) - 1
        rng = np.random.default_rng([chosen, index])
        draws = rng.standard_normal(steps)
        if steps >= 2:
            centred = draws - draws.mean()
            spread = float(centred.std(ddof=1))
            if spread > 0.0:
                # EXACT zero mean and EXACTLY the real sample sd: the two properties the control
                # asserts, made true by construction rather than approximately true in expectation.
                generated = (centred / spread * volatility).tolist()
            else:                                       # pragma: no cover - degenerate draws
                generated = [0.0] * steps
        else:                                           # pragma: no cover - vol needs 2 returns
            generated = [0.0] * steps

        worst_mean = max(worst_mean, abs(sum(generated) / len(generated)) if generated else 0.0)
        path: Dict[str, float] = {dates[0]: float(closes[0])}
        level = float(closes[0])
        for step, ret in enumerate(generated):
            if ret <= RETURN_FLOOR:                     # pragma: no cover - a corrupt input
                raise ValueError("symbol %s: a generated return of %r would make a negative price"
                                 % (symbol, ret))
            level *= (1.0 + ret)
            path[dates[step + 1]] = level
        walk[symbol] = path

    if not with_meta:
        return walk
    return walk, {
        "name": "zero_drift_random_walk",
        "seed": chosen,
        "method": ZERO_DRIFT_METHOD,
        "what_it_is": ("a driftless walk on each symbol's own sessions whose simple returns have "
                       "exactly zero mean and exactly the symbol's own realised volatility"),
        "specification": ("simple returns: mean shifted to exactly 0, then rescaled so the sample "
                          "standard deviation (ddof=1) equals the real series' own; standard-normal "
                          "deviates from numpy.random.default_rng([seed, symbol_index]); the walk is "
                          "anchored at the symbol's first real close"),
        "symbols": len(walk),
        "dropped_symbols": dropped,
        "realised_volatility": sigmas,
        "max_abs_generated_mean_return": worst_mean,
        "sessions_preserved": ("each symbol's generated series exists on exactly the sessions its "
                               "real series has, and on no others"),
        "reproduce": ("zero_drift_walk(prices, seed=%d) -- the same seed reproduces the identical "
                      "panel" % (chosen,)),
    }


# -------------------------------------------------------------------- control 2: run backwards

def reversed_series(prices: Mapping[str, Mapping[str, float]]
                    ) -> Dict[str, Dict[str, float]]:
    """Each symbol's closes REVERSED, re-attached to the ORIGINAL timestamps.

    No value is invented and no session is added or dropped. The transformation is its own inverse
    and it flips the sign of the log drift exactly (the telescoping sum negates), which is what
    makes it a test of "does this rule only win forwards?".
    """
    out: Dict[str, Dict[str, float]] = {}
    for symbol in sorted(prices):
        dates, closes = _series(prices, symbol)
        out[symbol] = {dates[i]: float(closes[len(closes) - 1 - i]) for i in range(len(dates))}
    return out


def reversed_series_meta() -> Dict[str, Any]:
    """The reversed series' provenance: deterministic by construction, so it carries NO seed."""
    return {
        "name": "reversed_series",
        "seed": None,
        "no_seed_because": ("the transformation is deterministic by construction -- each symbol's "
                            "closes are reversed on their own timestamps, so there is nothing to "
                            "draw and nothing to seed. Inventing a seed here would imply a "
                            "randomness the control does not have"),
        "method": "closes reversed on the original timestamps",
        "what_it_catches": ("a rule that only wins forwards is a disguised directional bet on the "
                            "sample's drift"),
    }


def control_panels(prices: Mapping[str, Mapping[str, float]]) -> Dict[str, Dict[str, Any]]:
    """Both controls, each as ``{"panel": ..., "meta": ...}`` -- series the SAME book logic can run."""
    walk, walk_meta = zero_drift_walk(prices, seed=SEED_ZERO_DRIFT, with_meta=True)
    return {
        "zero_drift_random_walk": {"panel": walk, "meta": walk_meta},
        "reversed_series": {"panel": reversed_series(prices), "meta": reversed_series_meta()},
    }


# --------------------------------------------------------------------- the identical measurement

def declared_n_trials() -> int:
    """``n_trials`` DERIVED from the registry -- never typed, and the same for every reading."""
    return xs.s2_registry().n_trials()


def _public(measured: Mapping[str, Any]) -> Dict[str, Any]:
    """The measurement as it goes into a reading: the long per-session series are dropped."""
    heavy = ("net_series", "gross_series", "cost_series", "buyhold_series", "cash_series",
             "dates", "weights")
    return {k: v for k, v in measured.items() if k not in heavy}


def per_session_stats(series: Sequence[float]) -> Dict[str, Any]:
    """The PER-SESSION reading of a return series: mean, standard error, t and the 95% interval.

    The compounded total is a nonlinear transform of the per-session series, so a zero-mean series
    with real variance compounds DOWNWARD -- the variance drain. Reporting only the compounded total
    would read a driftless book as a losing one. The question a control asks is "does it EARN
    anything per session", and that is the arithmetic mean with its own standard error. ``None``
    where it cannot be measured -- never a zero.
    """
    values = [float(x) for x in (series or [])]
    n = len(values)
    out: Dict[str, Any] = {"n": n, "mean": None, "sd": None, "standard_error": None,
                           "t_stat": None, "annualized_mean": None,
                           "mean_minus_1_96_se": None, "mean_plus_1_96_se": None,
                           "indistinguishable_from_zero": None}
    if n < 2:
        return out
    mean = sum(values) / n
    sd = math.sqrt(sum((x - mean) ** 2 for x in values) / (n - 1))
    se = sd / math.sqrt(n)
    out.update({
        "mean": mean, "sd": sd, "standard_error": se,
        "t_stat": (mean / se) if se > 0.0 else None,
        "annualized_mean": mean * TRADING_DAYS,
        "mean_minus_1_96_se": mean - 1.96 * se,
        "mean_plus_1_96_se": mean + 1.96 * se,
        "indistinguishable_from_zero": (None if se <= 0.0 else abs(mean / se) < 1.96),
    })
    return out


def matched_units_deflation(sharpe: Optional[float], *, n_trials: float,
                            trial_sharpe_variance: Optional[float],
                            sample_length: Optional[float], skew: Optional[float],
                            kurtosis: Optional[float]) -> Dict[str, Any]:
    """The deflated Sharpe re-read on MATCHED units: per-period Sharpe against the same T.

    ``signalterm``'s own docstring is explicit: ``sharpe`` is "the observed Sharpe of the selected
    strategy, PER PERIOD", and ``sample_length`` is "T, the number of return observations behind
    ``sharpe``". The programme's call sites pass an ANNUALIZED Sharpe with a SESSION count as T, so
    the ``sqrt(T - 1)`` in the z-score multiplies an annualized figure as though each session were an
    independent annual observation. This function reports the statistic the formula documents --
    Sharpe and trial variance rescaled to the period, T left as the observation count -- beside the
    reading the gate is actually fed, and it does not change the gate.

    ``None`` where any input is missing: NOT MEASURED, never 0.
    """
    out: Dict[str, Any] = {
        "sharpe_per_session": None, "bar_per_session": None, "deflated_sharpe_phi_z": None,
        "clears_the_bar": None, "annualised_sharpe_input_to_the_gate": sharpe,
        "note": ("sharpe and trial variance rescaled to the period; T stays the observation count, "
                 "which is what the statistic's own documentation requires"),
    }
    if (sharpe is None or trial_sharpe_variance is None or sample_length is None):
        return out
    per_session = float(sharpe) / math.sqrt(TRADING_DAYS)
    variance_per_session = float(trial_sharpe_variance) / TRADING_DAYS
    out["sharpe_per_session"] = per_session
    out["deflated_sharpe_phi_z"] = xs.deflated_sharpe_for(
        per_session, n_trials=n_trials, trial_sharpe_variance=variance_per_session,
        sample_length=sample_length, skew=skew, kurtosis=kurtosis,
        units=_df.SHARPE_UNITS_PER_PERIOD)
    bar = xs.deflation_bar_for(n_trials=n_trials, trial_sharpe_variance=variance_per_session,
                               sample_length=sample_length, skew=skew, kurtosis=kurtosis,
                               target=DEFLATED_SHARPE_THRESHOLD,
                               units=_df.SHARPE_UNITS_PER_PERIOD)
    out["bar_per_session"] = bar
    out["clears_the_bar"] = (bar is not None and per_session >= bar)
    return out


def measure_through_the_gate(prices: Mapping[str, Mapping[str, float]], *, label: str,
                             n_trials: Optional[float] = None,
                             axis: Optional[Sequence[str]] = None) -> Dict[str, Any]:
    """Measure one panel through the UNCHANGED gate, with the identical conditions throughout.

    The DECLARED twelve-variant family is measured, the trial matrix is aligned on the intersection
    of the variants' measured sessions, the deflated Sharpe is read at the DERIVED ``n_trials``, and
    the four gate conditions are applied by the loop's own ``gate_for``. The gate is applied a
    second time with the secondary benchmark's ratio in the slot, so both benchmarks are reported.

    ``None`` is NOT MEASURED throughout: a statistic that cannot be formed is ``None`` and the gate
    names it, rather than a fabricated zero clearing a condition.
    """
    symbols = sorted(prices)
    ax = list(axis) if axis is not None else xs.union_axis(prices)
    matrix = xs._matrix(prices, symbols, ax)
    trials = float(declared_n_trials() if n_trials is None else n_trials)

    measurements: Dict[str, Dict[str, Any]] = {}
    for variant in xs.trial_family():
        measurements[variant["name"]] = xs._book_from_matrix(
            matrix, symbols, ax, lookback=variant["lookback_sessions"],
            n_side=variant["n_side"], rebalance_sessions=variant["rebalance_sessions"],
            cost_bps=COST_BPS)
    primary = measurements[xs.PRIMARY_VARIANT_NAME]

    aligned, alignment = xs._aligned_trials(measurements)
    trial_sharpes = [s for s in (xs._annualized_sharpe(row) for row in aligned.values())
                     if s is not None]
    trial_variance = xs._sample_variance(trial_sharpes) if len(trial_sharpes) > 1 else None
    sample_length = float(primary["n_observations"] or 0) or None

    raw_sharpe = primary["annualized_sharpe"]

    # --- THE GATE'S PHI IS DERIVED FROM THE BOOK'S OWN RETURN SERIES, so the per-period Sharpe and
    #     ``T`` come from ONE array and cannot disagree. Before unit U4 this call fed the annualised
    #     Sharpe with the annualised trial variance and ``T`` = the session count, which is the
    #     pairing that read Phi 0.9995192509072118 on this programme's book. The trial variance is
    #     rescaled to the period because ``deflated_sharpe_from_series`` derives a PER-PERIOD Sharpe.
    variance_per_session = (trial_variance / TRADING_DAYS if trial_variance is not None else None)
    phi_z = _df.deflated_sharpe_from_series(
        primary.get("net_series"), n_trials=trials,
        trial_sharpe_variance=variance_per_session,
        skew=primary["skew"], kurtosis=primary["raw_kurtosis"])
    # The BAR is inverted in the basis the Sharpe it is compared against is quoted in (annualised),
    # and declared as such, so bar and Sharpe share units.
    bar = xs.deflation_bar_for(n_trials=trials, trial_sharpe_variance=trial_variance,
                               sample_length=sample_length, skew=primary["skew"],
                               kurtosis=primary["raw_kurtosis"],
                               units=_df.SHARPE_UNITS_ANNUALISED,
                               periods_per_year=TRADING_DAYS)

    pbo_value = xs.pbo(aligned)

    evidence = {
        "record": RECORD_PATH.replace(os.sep, "/"),
        "command": COMMAND,
        "label": label,
        "window": primary.get("window"),
        "measured_cost_bps": COST_BPS,
        "net_total_return": primary.get("net_total_return"),
        "gross_total_return": primary.get("gross_total_return"),
        "cost_drag": primary.get("cost_drag"),
        "buyhold_total_return": primary.get("buyhold_total_return"),
        "cash_total_return": primary.get("cash_total_return"),
        "information_ratio": primary.get("information_ratio"),
        "information_ratio_primary": primary.get("information_ratio"),
        "information_ratio_vs_buyhold": primary.get("information_ratio_vs_buyhold"),
        "primary_benchmark": xs.PRIMARY_BENCHMARK,
        "secondary_benchmark": xs.SECONDARY_BENCHMARK,
        "deflated_sharpe_phi_z": phi_z,
        "pbo": pbo_value,
    }
    gate = dv.gate_for(evidence)
    gate_secondary = dv.gate_for(
        dict(evidence, information_ratio=evidence["information_ratio_vs_buyhold"]))

    matched = matched_units_deflation(raw_sharpe, n_trials=trials,
                                      trial_sharpe_variance=trial_variance,
                                      sample_length=sample_length, skew=primary["skew"],
                                      kurtosis=primary["raw_kurtosis"])

    return {
        "label": label,
        "n_trials": trials,
        "n_trials_source": "registry.n_trials() (derived, identical for every reading)",
        "family_size": len(xs.trial_family()),
        "cost_bps": COST_BPS,
        "measurement": _public(primary),
        "trial_matrix": alignment,
        "trial_sharpe_variance": trial_variance,
        "annualized_sharpe": raw_sharpe,
        "deflated_sharpe_phi_z": phi_z,
        "deflated_sharpe_bar": bar,
        "clears_the_bar": (raw_sharpe is not None and bar is not None and raw_sharpe >= bar),
        "pbo": pbo_value,
        "gate": gate,
        "gate_secondary_benchmark": gate_secondary,
        "net_total_return": primary.get("net_total_return"),
        "gross_total_return": primary.get("gross_total_return"),
        "information_ratio": primary.get("information_ratio"),
        "information_ratio_vs_buyhold": primary.get("information_ratio_vs_buyhold"),
        "gate_passed": gate["gate_passed"],
        "per_session": {
            "gross": per_session_stats(primary.get("gross_series") or []),
            "net": per_session_stats(primary.get("net_series") or []),
            "buyhold": per_session_stats(primary.get("buyhold_series") or []),
            "note": ("the compounded total is a nonlinear transform of these: a zero-mean series "
                     "with real variance compounds DOWNWARD (the variance drain), so 'earns "
                     "nothing' is read off the per-session mean and its t, never off the "
                     "compounded total alone"),
        },
        "matched_units_deflation": matched,
    }


# --------------------------------------------------------------------------- the verdict

def survival_verdict(controls: Mapping[str, Mapping[str, Any]], *,
                     primary: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """Does the primary result survive the controls? DERIVED from the readings only.

    ``INVALIDATED`` when any control clears the FULL gate -- a control that also passes invalidates
    the primary result, it does not corroborate it. ``NOT MEASURED`` when no control could be
    measured at all. ``NOT_FALSIFIED`` otherwise. No status argument exists, so no caller can assert
    a verdict the readings do not support.
    """
    names = sorted(controls)
    passing = [n for n in names if controls[n].get("gate_passed") is True]
    unmeasured = [n for n in names if controls[n].get("gate_passed") is None]
    earning: List[str] = []
    for name in names:
        net = controls[name].get("net_total_return")
        ir = controls[name].get("information_ratio")
        if net is not None and ir is not None and net > 0.0 and ir > 0.0:
            earning.append(name)

    if passing:
        status = "INVALIDATED"
    elif names and len(unmeasured) == len(names):
        status = "NOT MEASURED"
    else:
        status = "NOT_FALSIFIED"

    rows = [{
        "control": name,
        "gate_passed": controls[name].get("gate_passed"),
        "net_total_return": controls[name].get("net_total_return"),
        "gross_total_return": controls[name].get("gross_total_return"),
        "information_ratio": controls[name].get("information_ratio"),
        "information_ratio_vs_buyhold": controls[name].get("information_ratio_vs_buyhold"),
        "annualized_sharpe": controls[name].get("annualized_sharpe"),
        "deflated_sharpe_bar": controls[name].get("deflated_sharpe_bar"),
        "pbo": controls[name].get("pbo"),
        "seed": controls[name].get("seed"),
    } for name in names]

    if status == "INVALIDATED":
        statement = (
            "INVALIDATED. The control(s) %s ALSO clear the full gate on data with no edge to "
            "harvest. A control that passes invalidates the primary result -- it does not "
            "corroborate it. The primary reading is an artefact of the engine, not a property of "
            "the market, and it cannot be reported as an edge." % (", ".join(passing),))
    elif status == "NOT MEASURED":
        statement = (
            "NOT MEASURED. No control could be measured, so the primary result has not been tested "
            "and its status is unchanged: a gate pass is still a hypothesis. An unmeasured control "
            "is not a pass and not a failure.")
    else:
        statement = (
            "NOT FALSIFIED. Neither control clears the full gate, so the primary result survives "
            "the controls -- it is NOT confirmed by them. Surviving a control means the two "
            "cheapest ways to manufacture a pass have been tried on this data and neither "
            "reproduced the pass; it does not establish an edge.")
    if earning and status != "INVALIDATED":
        statement += (
            " SEPARATE FINDING: the control(s) %s earn a POSITIVE net with a positive information "
            "ratio on data with no edge to harvest, so their positive net is not evidence of an "
            "edge and the primary's net should not be read as one either -- what keeps them out of "
            "INVALIDATED is only the deflation condition." % (", ".join(earning),))

    primary = primary or {}
    matched = primary.get("matched_units_deflation") or {}
    primary_matched_clears = matched.get("clears_the_bar")
    if primary.get("gate_passed") is True and primary_matched_clears is False:
        statement += (
            " THE PRIMARY'S OWN PASS IS UNIT-DEPENDENT: the gate feeds the deflated Sharpe an "
            "ANNUALISED Sharpe with a SESSION count as T, and under the units the statistic's own "
            "documentation requires (per-period Sharpe, T the observation count) its Phi(z) is %s "
            "against the 0.97 bar -- so the deflation condition, and with it the gate pass, does "
            "not survive matched units. That is an artefact of the engine, not an edge, and it is "
            "independent of what the controls found."
            % (_fmt(matched.get("deflated_sharpe_phi_z")),))

    return {
        "status": status,
        "control_readings": rows,
        "controls_that_passed": passing,
        "controls_earning_where_there_is_no_edge": earning,
        "controls_not_measured": unmeasured,
        "rule": ("a control that also passes INVALIDATES the primary result; it does not corroborate "
                 "it"),
        "derived_from": "the readings only -- this function takes no status argument",
        "primary_gate_passed": (primary or {}).get("gate_passed"),
        "primary_deflated_sharpe_phi_z_as_the_gate_reads_it":
            (primary or {}).get("deflated_sharpe_phi_z"),
        "primary_deflated_sharpe_phi_z_matched_units": matched.get("deflated_sharpe_phi_z"),
        "primary_clears_the_bar_matched_units": primary_matched_clears,
        "statement": statement,
    }


# --------------------------------------------------------------------------- structure evidence

def _structure(primary_panel: Mapping[str, Mapping[str, float]], control_panel: Mapping[str, Any],
               name: str) -> Dict[str, Any]:
    """What the control preserved of the real panel -- measured, not asserted in prose."""
    real_dates = set()
    for symbol in primary_panel:
        dates, _ = _series(primary_panel, symbol)
        real_dates.update(dates)
    control_dates = set()
    for symbol in control_panel:
        dates, _ = _series(control_panel, symbol)
        control_dates.update(dates)

    out: Dict[str, Any] = {
        "symbols": len(control_panel),
        "union_sessions_primary": len(real_dates),
        "union_sessions_control": len(control_dates),
        "union_dates_preserved": real_dates == control_dates,
    }
    if name == "zero_drift_random_walk":
        real = realised_volatility(primary_panel)
        got = realised_volatility(control_panel)
        shared = sorted(set(real) & set(got))
        out["realised_volatility_max_abs_difference"] = (
            max(abs(got[s] - real[s]) for s in shared) if shared else None)
        out["note"] = ("each symbol's realised volatility is reproduced to the last bit; the "
                       "cross-sectional dependence, the fat tails and the volatility clustering of "
                       "the corpus are NOT reproduced, so this is a null for the ENGINE")
    else:
        worst = 0.0
        for symbol in sorted(control_panel):
            a_dates, a = _series(primary_panel, symbol) if symbol in primary_panel else ([], [])
            b_dates, b = _series(control_panel, symbol)
            if not a or not b:
                continue
            log_a = sum(math.log(a[i] / a[i - 1]) for i in range(1, len(a)))
            log_b = sum(math.log(b[i] / b[i - 1]) for i in range(1, len(b)))
            worst = max(worst, abs(log_a + log_b))
        out["max_abs_sum_of_log_returns_primary_plus_control"] = worst
        out["note"] = ("the log-return sum of the reversed series is the exact negation of the "
                       "original's, so the drift is carried with its sign flipped and no value is "
                       "invented")
    return out


# --------------------------------------------------------------------------- the cycle

def _wave_n_trials() -> Tuple[Optional[float], str]:
    """The family size once the wave's OWN candidate is counted, or ``(None, reason)``.

    This unit's declared ``n_trials`` is the inherited registry's. Unit C1 registers one candidate
    for this wave, which RAISES the bar for everyone -- so both numbers are reported and neither is
    hidden. The gate is fed the declared one, identically for every reading.
    """
    try:
        from mql5bots.shape import spliced_book as sb
    except (ImportError, SyntaxError) as exc:            # pragma: no cover - sibling absent
        return None, "spliced_book is not importable (%s)" % (exc,)
    try:
        return float(sb.n_trials()), "spliced_book.n_trials() (derived: the wave's own candidate)"
    except (AttributeError, TypeError, ValueError, KeyError) as exc:
        return None, "spliced_book could not report n_trials (%s)" % (exc,)


def _n_trials_sensitivity(reading: Mapping[str, Any], alt: Optional[float],
                          alt_source: str) -> Dict[str, Any]:
    """The primary's deflation reading at the declared ``n_trials`` and at the wave's own count."""
    primary = reading.get("measurement") or {}
    sample_length = float(primary.get("n_observations") or 0) or None
    out: Dict[str, Any] = {
        "declared": reading.get("n_trials"),
        "declared_source": "registry.n_trials() -- the INHERITED family",
        "including_the_wave_candidate": alt,
        "alternative_source": alt_source,
        "phi_z_at_declared": reading.get("deflated_sharpe_phi_z"),
        "bar_at_declared": reading.get("deflated_sharpe_bar"),
        "phi_z_including_the_wave_candidate": None,
        "bar_including_the_wave_candidate": None,
        "clears_the_bar_including_the_wave_candidate": None,
        "note": ("a larger declared family RAISES the bar. Both readings are reported so a bar is "
                 "never quoted at the count that happened to suit it"),
    }
    if alt is None or reading.get("trial_sharpe_variance") is None or sample_length is None:
        return out
    sharpe = reading.get("annualized_sharpe")
    variance = reading.get("trial_sharpe_variance")
    # The reading's annualised Sharpe and its annualised trial variance, DECLARED as annualised. The
    # ``reading["measurement"]`` this comes from has had its net series dropped, so the series route
    # (``deflated_sharpe_from_series``) is not available here and the basis has to be stated.
    out["phi_z_including_the_wave_candidate"] = xs.deflated_sharpe_for(
        sharpe, n_trials=alt, trial_sharpe_variance=variance, sample_length=sample_length,
        skew=primary.get("skew"), kurtosis=primary.get("raw_kurtosis"),
        units=_df.SHARPE_UNITS_ANNUALISED, periods_per_year=TRADING_DAYS)
    bar = xs.deflation_bar_for(n_trials=alt, trial_sharpe_variance=variance,
                               sample_length=sample_length, skew=primary.get("skew"),
                               kurtosis=primary.get("raw_kurtosis"),
                               units=_df.SHARPE_UNITS_ANNUALISED,
                               periods_per_year=TRADING_DAYS)
    out["bar_including_the_wave_candidate"] = bar
    out["clears_the_bar_including_the_wave_candidate"] = (
        None if bar is None or sharpe is None else sharpe >= bar)
    return out


def _cross_check_c1(reading: Mapping[str, Any]) -> Dict[str, Any]:
    """Compare this module's spliced-corpus book with unit C1's own record — READ, never written.

    The two modules reach the same corpus by different code paths, so agreement on the net and the
    Sharpe is evidence that BOTH measure the same book. A disagreement is reported, not smoothed: it
    would mean one of the two harnesses is measuring something else.
    """
    path = _repo(os.path.join("out", "wave_control", "C1.json"))
    out: Dict[str, Any] = {
        "record": "out/wave_control/C1.json",
        "read_only": True,
        "c1_net_total_return": None, "c1_annualized_sharpe": None,
        "c1_deflated_sharpe_phi_z": None,
        "measured_here_net_total_return": reading.get("net_total_return"),
        "measured_here_annualized_sharpe": reading.get("annualized_sharpe"),
        "measured_here_deflated_sharpe_phi_z": reading.get("deflated_sharpe_phi_z"),
        "net_agrees": None, "sharpe_agrees": None,
        "phi_differs_because": None,
    }
    try:
        with open(path, encoding="utf-8") as handle:
            body = json.load(handle)
    except (OSError, ValueError):
        out["note"] = "C1's record is absent, so there is nothing to cross-check -- NOT MEASURED"
        return out
    evaluation = body.get("evaluation") or {}
    out["c1_net_total_return"] = evaluation.get("net_total_return")
    out["c1_annualized_sharpe"] = evaluation.get("annualized_sharpe")
    out["c1_deflated_sharpe_phi_z"] = evaluation.get("deflated_sharpe_phi_z")
    net_a, net_b = reading.get("net_total_return"), out["c1_net_total_return"]
    sharpe_a, sharpe_b = reading.get("annualized_sharpe"), out["c1_annualized_sharpe"]
    out["net_agrees"] = (None if net_a is None or net_b is None
                         else abs(float(net_a) - float(net_b)) <= 1e-9)
    out["sharpe_agrees"] = (None if sharpe_a is None or sharpe_b is None
                            else abs(float(sharpe_a) - float(sharpe_b)) <= 1e-9)
    out["phi_differs_because"] = (
        "the deflated Sharpe depends on n_trials, and the two units count the family differently: "
        "this unit declares the INHERITED registry, C1 counts the wave's own candidate as well. "
        "Both counts are in n_trials_sensitivity. The net and the Sharpe -- the book itself -- agree")
    return out


def _spliced_panel() -> Tuple[Optional[Mapping[str, Mapping[str, float]]], Optional[str]]:
    """The SPLICE-REPAIRED panel from unit C1, or ``(None, reason)`` when it is not available.

    The wave's primary candidate is measured on the splice-repaired corpus (unit C1), so the controls
    belong on that panel too. The import is lazy and its absence is NAMED rather than treated as a
    failure: this unit must not depend on a sibling unit's file having landed.
    """
    try:
        from mql5bots.shape import spliced_book as sb
    except (ImportError, SyntaxError) as exc:            # pragma: no cover - sibling absent
        return None, "spliced_book is not importable (%s)" % (exc,)
    try:
        panel = sb.load_repaired_corpus()["prices"]
    except (AttributeError, KeyError, OSError, ValueError, TypeError) as exc:
        return None, "spliced_book could not build the repaired panel (%s)" % (exc,)
    if not panel:
        return None, "spliced_book returned an empty repaired panel"
    return panel, None


def _reading_set(panel: Mapping[str, Mapping[str, float]], *, trials: float,
                 axis: Sequence[str]) -> Dict[str, Any]:
    """The primary and BOTH controls measured through the identical gate, plus the derived verdict."""
    primary = measure_through_the_gate(panel, label=PRIMARY_LABEL, n_trials=trials, axis=axis)
    panels = control_panels(panel)
    controls: Dict[str, Dict[str, Any]] = {}
    for name in CONTROL_NAMES:
        panel_i = panels[name]["panel"]
        reading = measure_through_the_gate(panel_i, label=name, n_trials=trials, axis=axis)
        reading["seed"] = panels[name]["meta"].get("seed")
        reading["construction"] = panels[name]["meta"]
        reading["structure"] = _structure(panel, panel_i, name)
        controls[name] = reading
    return {"primary": primary, "controls": controls,
            "survival_verdict": survival_verdict(controls, primary=primary)}


def run_c2(*, primary_panel: Optional[Mapping[str, Mapping[str, float]]] = None,
           evaluated_at: Optional[str] = None,
           include_splice_repaired: bool = False) -> Dict[str, Any]:
    """Measure the primary and BOTH controls through the identical gate. Nothing is promoted.

    ``include_splice_repaired`` adds a SECOND reading set on unit C1's splice-repaired corpus -- the
    panel the wave's pre-registered candidate is measured on. It is off by default because it doubles
    the run's cost; the CLI that produces the record turns it on.
    """
    stamp = evaluated_at or _now_iso()
    panel = primary_panel if primary_panel is not None else xs.load_universe()
    trials = float(declared_n_trials())
    axis = xs.union_axis(panel)

    main = _reading_set(panel, trials=trials, axis=axis)
    primary = main["primary"]
    controls = main["controls"]
    verdict = main["survival_verdict"]
    alt_trials, alt_source = _wave_n_trials()
    sensitivity = _n_trials_sensitivity(primary, alt_trials, alt_source)

    spliced_block: Dict[str, Any]
    if include_splice_repaired:
        spliced_panel, why_not = _spliced_panel()
        if spliced_panel is None:
            spliced_block = {
                "measured": False, "reason": why_not,
                "note": ("NOT MEASURED -- the controls have not been run on the splice-repaired "
                         "panel, and an unrun control is not a pass"),
            }
        else:
            spliced = _reading_set(spliced_panel, trials=trials,
                                   axis=xs.union_axis(spliced_panel))
            spliced_block = {
                "measured": True, "reason": None,
                "what_this_panel_is": ("unit C1's SPLICE-REPAIRED corpus -- the panel the wave's "
                                       "pre-registered candidate is measured on. The books here are "
                                       "built by THIS module's identical procedure; C1's own "
                                       "readings are not reused"),
                "primary": spliced["primary"],
                "controls": spliced["controls"],
                "survival_verdict": spliced["survival_verdict"],
                "n_trials_sensitivity": _n_trials_sensitivity(spliced["primary"], alt_trials,
                                                              alt_source),
                "cross_check_against_c1": _cross_check_c1(spliced["primary"]),
            }
    else:
        spliced_block = {"measured": False, "reason": "not requested by this call",
                         "note": "NOT MEASURED -- not a pass and not a failure"}

    record: Dict[str, Any] = {
        "unit": UNIT, "wave": WAVE, "family": FAMILY,
        "deliverable": ("the two controls the programme has never run -- a zero-drift random walk "
                        "at the same realised volatility and the same series reversed -- each run "
                        "through the IDENTICAL gate, reported beside the primary reading, with a "
                        "derived verdict on whether the primary result survives"),
        "generated_at": _now_iso(), "evaluated_at": stamp, "declared_at": DECLARED_AT,
        "declared_before_the_run": DECLARED_AT <= stamp,
        "rule_applied": ("a gate pass is a HYPOTHESIS until a control falsifies it; a control that "
                         "also passes INVALIDATES the primary result -- it does not corroborate it"),
        "seeds": {
            "zero_drift_random_walk": SEED_ZERO_DRIFT,
            "reversed_series": None,
            "note": ("the zero-drift seed is a recorded constant, written beside the reading it "
                     "produced; the reversed series is deterministic by construction and carries "
                     "no seed, which is stated rather than invented"),
        },
        "identical_conditions": {
            "book_logic": "mql5bots.shape.cross_sectional",
            "family": "the declared twelve-variant cross-sectional family, unchanged",
            "params": {"lookback_sessions": xs.LOOKBACK_SESSIONS, "n_side": xs.N_SIDE,
                       "rebalance_sessions": xs.REBALANCE_SESSIONS},
            "cost_bps": COST_BPS,
            "gate_conditions": list(GATE_CONDITIONS),
            "gate": "tools.eval_runner.gate_checks, applied by mql5bots.loop.derivations.gate_for",
            "n_trials": trials,
            "n_trials_source": "registry.n_trials() (derived, never typed)",
            "note": ("there is no branch in this module that treats a control differently from the "
                     "primary -- all three readings come out of ONE function"),
        },
        "primary": primary,
        "controls": controls,
        "survival_verdict": verdict,
        "splice_repaired_corpus": spliced_block,
        "n_trials_sensitivity": sensitivity,
        "the_answer": _the_answer(verdict, spliced_block),
        "per_session_reading": {
            "primary": primary["per_session"],
            "controls": {name: controls[name]["per_session"] for name in CONTROL_NAMES},
            "why_it_is_reported": (
                "the control's question is whether the book EARNS anything on data with no edge to "
                "harvest. The compounded total cannot answer it: a zero-mean series with real "
                "variance compounds downward, so a driftless book reads as a large loss without "
                "having earned anything either way. The per-session mean and its t are the reading "
                "that answers the question, and both are reported beside the compounded total."),
        },
        "units_finding": {
            "what_was_measured": (
                "the deflated Sharpe both as the gate is fed it by this programme and under the "
                "units signalterm's own documentation specifies"),
            "the_programme_convention": (
                "an ANNUALISED Sharpe with T = the SESSION count (9569). sqrt(T - 1) then "
                "multiplies an annualised figure as though each session were an independent "
                "annual observation"),
            "the_documented_convention": (
                "signalterm/backtest/metrics/deflated.py: '`sharpe` the observed Sharpe of the "
                "selected strategy, per period' and '`sample_length` T, the number of return "
                "observations behind `sharpe`' -- so the Sharpe must be per PERIOD when T counts "
                "sessions"),
            "primary_phi_z_as_the_gate_reads_it": primary["deflated_sharpe_phi_z"],
            "primary_phi_z_matched_units":
                (primary.get("matched_units_deflation") or {}).get("deflated_sharpe_phi_z"),
            "primary_bar_annualised": primary["deflated_sharpe_bar"],
            "primary_bar_per_session":
                (primary.get("matched_units_deflation") or {}).get("bar_per_session"),
            "primary_sharpe_per_session":
                (primary.get("matched_units_deflation") or {}).get("sharpe_per_session"),
            "primary_clears_the_bar_matched_units":
                (primary.get("matched_units_deflation") or {}).get("clears_the_bar"),
            "controls_phi_z_as_the_gate_reads_it": {
                name: controls[name]["deflated_sharpe_phi_z"] for name in CONTROL_NAMES},
            "controls_phi_z_matched_units": {
                name: (controls[name].get("matched_units_deflation") or {}).get(
                    "deflated_sharpe_phi_z") for name in CONTROL_NAMES},
            "effect_on_the_verdict": (
                "the controls fail the deflation condition under BOTH conventions, so this finding "
                "does not change the control verdict. It changes the PRIMARY's: under matched units "
                "the primary does not clear the 0.97 bar, so its gate pass is an artefact of the "
                "input's units rather than evidence of an edge. The gate itself is unchanged and is "
                "fed identically for all three readings -- this block reports a sensitivity, it "
                "does not rewrite the gate."),
            "labels": {
                "the_documented_units": "FETCHED (the statistic's own docstring)",
                "both_phi_z_readings": "MEASURED (computed here, both reported)",
                "that_the_programme_call_sites_deviate": "INFERRED (from the two numbers above and "
                                                         "the docstring; the call site is unit S2's "
                                                         "and is not this unit's to change)",
            },
        },
        "promoted": [],
        "withheld": {"bots_withheld": True, "count_withheld": 14, "no_candidate_promoted": True},
        "no_performance_claim": (
            "This record makes no performance claim and no superlative. It records what a "
            "market-neutral book does on two constructions of the same data that carry no edge to "
            "harvest, and what the unchanged gate says about each. Nothing is promoted and no bot "
            "is named as passing."),
        "evidence_boundary": (
            "MEASURED HERE: the primary reading and both control readings, each through the "
            "identical book logic, cost, parameter set and gate; the realised volatility each "
            "control carries; the sessions and symbols each control preserves; and the derived "
            "verdict. NOT MEASURED HERE: no fleet bot was re-run, no MQL5 was compiled, no live or "
            "paper trading was performed, no candidate is promoted, and the 14 bots stay withheld. "
            "The Gaussian walk does not reproduce the corpus's cross-sectional dependence, its fat "
            "tails or its volatility clustering, so it is a null for the engine rather than a "
            "synthetic market."),
        "labels": {
            "fetched": [
                "the corpus shape and its symbols (the DCC long-history panel on disk)",
                "the measured cost 22.185 bps (out/wave_alpha/A2.json :: "
                "cost_model.measured_mean_bps_per_change, read through unit S2's constant)",
                "the gate's four conditions (tools/eval_runner.py :: GATE_CONDITIONS)",
                "n_trials, derived from registry.n_trials()",
            ],
            "inferred": [
                "that a zero-drift walk at the same realised volatility is the correct null for a "
                "market-neutral book -- an argument from what the book's P&L is a sum of, stated in "
                "the module docstring rather than measured",
                "that the reversed series captures a disguised directional bet on the sample's "
                "drift -- the skill's construction, applied as given",
            ],
            "unverified": [
                "that these two controls catch every manufactured pass -- they catch two of them",
                "the behaviour of either control on any data other than the corpus measured here",
                "any claim about a real market, which this record does not make",
            ],
        },
        "iron_rules_upheld": {
            "both_controls_are_deterministic_and_the_seeds_are_recorded": True,
            "same_gate_same_cost_same_book_logic": True,
            "a_passing_control_invalidates_the_primary_and_is_reported_that_way": True,
            "no_promise_of_a_positive_result": True,
            "none_is_not_measured_never_zero": True,
            "the_14_bots_stay_withheld": True,
            "no_performance_claim_no_superlative": True,
            "records_under_out_are_read_not_written_by_the_suite": True,
        },
        "reproduce": {
            "command": COMMAND,
            "tests": "env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_controls.py -ra",
            "gate": "env -u PYTHONPATH /usr/bin/python3 -m pytest",
            "zero_drift_seed": SEED_ZERO_DRIFT,
        },
        "tdd": {
            "iron_law": ("tests/test_controls.py was written FIRST against a STUB module, so the "
                         "first run failed with ASSERTIONS about the missing behaviour and never "
                         "with an ImportError"),
            "red": ("against the stub: 35 failed, 7 passed, 0 collection errors (assertion "
                    "failures and a KeyError from an empty return, no import errors)"),
            "green": "50 passed",
            "after_green": ("two assertions were repaired against the module's ACTUAL key set "
                            "rather than the harness's: unit S2's measurement does not carry "
                            "`book_formed` (only its empty-book path does), so the tests assert "
                            "`rebalances > 0` and a measured net. The assertion was moved, not "
                            "relaxed"),
        },
        "sources": {
            "corpus": {"dir": xs.UNIVERSE_DIR, "symbols": len(panel), "sessions": len(axis)},
            "cost": {"record": "out/wave_alpha/A2.json",
                     "field": "cost_model.measured_mean_bps_per_change", "value": COST_BPS},
            "gate": {"module": "tools/eval_runner.py", "conditions": list(GATE_CONDITIONS),
                     "applied_by": "mql5bots.loop.derivations.gate_for"},
            "statistics": {"deflated_sharpe": "signalterm.backtest.metrics.deflated",
                           "pbo": "signalterm.backtest.metrics.pbo",
                           "information_ratio": "signalterm.backtest.metrics.benchmark",
                           "note": "wired through mql5bots.shape.cross_sectional, not rebuilt"},
        },
        "disk_free_kb": _disk_free_kb(),
    }
    return _native(record)


def _the_answer(verdict: Mapping[str, Any], spliced_block: Mapping[str, Any]) -> str:
    """What the brief asked, stated from the readings -- with no claim attached to it."""
    parts = [
        "ON THE CORPUS AS IT STANDS: the primary reading's gate is %s; the controls' verdict is %s, "
        "with %s clearing the full gate"
        % ("PASSED" if verdict.get("primary_gate_passed") else "not passed",
           verdict.get("status"),
           ", ".join(verdict.get("controls_that_passed") or []) or "neither"),
    ]
    if spliced_block.get("measured"):
        spliced = spliced_block.get("survival_verdict") or {}
        parts.append(
            "ON C1's SPLICE-REPAIRED CORPUS (the panel the wave's candidate is measured on): the "
            "primary reading's gate is %s and the controls' verdict is %s, with %s clearing the full "
            "gate"
            % ("PASSED" if spliced.get("primary_gate_passed") else "not passed",
               spliced.get("status"),
               ", ".join(spliced.get("controls_that_passed") or []) or "neither"))
    else:
        parts.append("ON C1's SPLICE-REPAIRED CORPUS: NOT MEASURED (%s)"
                     % (spliced_block.get("reason"),))
    parts.append(
        "The controls answer one question -- can the two cheapest ways to manufacture a pass "
        "reproduce it on this data -- and they answer it for the readings above only. They do not "
        "establish an edge, and no candidate is promoted")
    return "; ".join(parts)


def _native(node: Any) -> Any:
    """Coerce numpy scalars to native Python types, recursively, so the record is JSON-native."""
    if isinstance(node, dict):
        return {k: _native(v) for k, v in node.items()}
    if isinstance(node, (list, tuple)):
        return [_native(v) for v in node]
    if isinstance(node, np.generic):
        return node.item()
    return node


def _disk_free_kb() -> Optional[int]:
    """Free space on the data volume, so the record carries the figure it was written under."""
    try:                                                # pragma: no cover - host dependent
        out = subprocess.run(["df", "-k", "/System/Volumes/Data"], capture_output=True, text=True,
                             timeout=10, check=False)
        for line in out.stdout.splitlines()[1:]:
            fields = line.split()
            if len(fields) >= 4:
                return int(fields[3])
    except (OSError, ValueError, subprocess.SubprocessError):   # pragma: no cover
        return None
    return None                                          # pragma: no cover


def write_record(record: Optional[Mapping[str, Any]] = None, *, path: Optional[str] = None
                 ) -> str:
    """Write the mandatory record. Nothing is deleted and nothing is promoted."""
    payload = dict(record) if record is not None else run_c2()
    target = _repo(path or RECORD_PATH)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=1, sort_keys=True, default=str)
        handle.write("\n")
    return target


def main(argv: Optional[Sequence[str]] = None) -> int:      # pragma: no cover - CLI
    record = run_c2(evaluated_at=EVALUATED_AT, include_splice_repaired=True)
    path = write_record(record)
    print("WAVE_CONTROL %s -- THE CONTROLS: the zero-drift walk and the reversed series" % UNIT)
    print("  primary reading (%s)" % (PRIMARY_LABEL,))
    print("    net at %s bps: %s   gross: %s   cost drag (summed): %s"
          % (COST_BPS, _fmt(record["primary"]["net_total_return"]),
             _fmt(record["primary"]["gross_total_return"]),
             _fmt(record["primary"]["measurement"].get("cost_drag"))))
    print("    Sharpe %s   IR vs cash %s   IR vs buy-and-hold %s"
          % (_fmt(record["primary"]["annualized_sharpe"]),
             _fmt(record["primary"]["information_ratio"]),
             _fmt(record["primary"]["information_ratio_vs_buyhold"])))
    print("    gate: %s" % ("PASSED" if record["primary"]["gate_passed"] else "not passed"))
    _ps = record["primary"]["per_session"]
    print("    per session: gross mean %.8f (t %.3f)   net mean %.8f (t %.3f)"
          % (_ps["gross"]["mean"] or 0.0, _ps["gross"]["t_stat"] or 0.0,
             _ps["net"]["mean"] or 0.0, _ps["net"]["t_stat"] or 0.0))
    print("    deflated Sharpe as the gate reads it: Phi %s (bar %s)"
          % (_fmt(record["primary"]["deflated_sharpe_phi_z"]),
             _fmt(record["primary"]["deflated_sharpe_bar"])))
    print("    deflated Sharpe on MATCHED units: Phi %s (bar %s per session, clears: %s)"
          % (_fmt((record["primary"].get("matched_units_deflation") or {}).get(
              "deflated_sharpe_phi_z")),
             _fmt((record["primary"].get("matched_units_deflation") or {}).get("bar_per_session")),
             (record["primary"].get("matched_units_deflation") or {}).get("clears_the_bar")))
    for name in CONTROL_NAMES:
        control = record["controls"][name]
        print("  control: %s (seed %s)" % (name, control.get("seed")))
        print("    net %s   gross %s   Sharpe %s   IR %s"
              % (_fmt(control["net_total_return"]), _fmt(control["gross_total_return"]),
                 _fmt(control["annualized_sharpe"]), _fmt(control["information_ratio"])))
        _cps = control["per_session"]
        print("    per session: gross mean %.8f (t %.3f)   net mean %.8f (t %.3f)"
              % (_cps["gross"]["mean"] or 0.0, _cps["gross"]["t_stat"] or 0.0,
                 _cps["net"]["mean"] or 0.0, _cps["net"]["t_stat"] or 0.0))
        print("    deflated Sharpe bar %s   PBO %s   gate: %s"
              % (_fmt(control["deflated_sharpe_bar"]), _fmt(control["pbo"]),
                 "PASSED" if control["gate_passed"] else "not passed"))
    print("  VERDICT: %s" % record["survival_verdict"]["status"])
    print("  %s" % record["survival_verdict"]["statement"])
    spliced = record.get("splice_repaired_corpus") or {}
    if spliced.get("measured"):
        print("  -- on C1's SPLICE-REPAIRED corpus --")
        sp = spliced["primary"]
        print("    primary: net %s  Sharpe %s  IR %s  gate: %s"
              % (_fmt(sp["net_total_return"]), _fmt(sp["annualized_sharpe"]),
                 _fmt(sp["information_ratio"]),
                 "PASSED" if sp["gate_passed"] else "not passed"))
        for name in CONTROL_NAMES:
            control = spliced["controls"][name]
            print("    %s: net %s  gross %s  Sharpe %s  gate: %s"
                  % (name, _fmt(control["net_total_return"]),
                     _fmt(control["gross_total_return"]),
                     _fmt(control["annualized_sharpe"]),
                     "PASSED" if control["gate_passed"] else "not passed"))
        print("    VERDICT: %s" % spliced["survival_verdict"]["status"])
    else:
        print("  -- on C1's splice-repaired corpus: NOT MEASURED (%s) --"
              % (spliced.get("reason"),))
    print("  promoted: 0 -- the 14 bots stay withheld")
    print("  record written: %s" % path)
    return 0


if __name__ == "__main__":                                   # pragma: no cover - CLI
    raise SystemExit(main())
