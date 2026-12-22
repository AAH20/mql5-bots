"""The WAVE_LOOP deflator and the kill rule — the mechanism that keeps the search honest.

WHY THIS EXISTS
---------------
A search loop without multiple-testing correction is a FALSE-POSITIVE FACTORY. The measured
evidence is already in this repo: PBO 0.657/0.699 and MinBTL 33.1 years against 6.0 observed. Every
candidate that failed this programme failed because a gate was applied honestly, and a loop that
grows its family without deflating would undo exactly that.

This module supplies the two structural rules the brief makes non-negotiable:

1. **The deflation is automatic.** ``n_trials`` is READ FROM THE REGISTRY — ``registry.n_trials()``
   — never entered by hand, and fed to the deflated Sharpe automatically. A new candidate moves the
   bar without anyone remembering to update it. There is no parameter through which a caller can
   type a smaller number while a registry is in hand.

2. **The kill rule.** A candidate that fails the gate is RETIRED WITH ITS REASON RECORDED. A
   retirement with no reason is refused: recording WHY is the explicit act. Re-entry requires a NEW
   pre-registered hypothesis that says what changed and why — re-entering with the SAME hypothesis
   is refused, because re-parameterising a failure until it passes is the exact defect this
   programme exists to prevent. A genuine re-entry is a NEW trial: it is a new candidate, it grows
   ``n_trials``, and the bar moves.

WHAT THE BAR IS
---------------
``deflated_sharpe_bar`` is the RAW Sharpe a candidate must reach for the gate's ``Phi(z) >= 0.97``
to hold at the CURRENT ``n_trials``, holding the measured nuisance parameters fixed. It is a
MEASUREMENT, not a constant: it is obtained by inverting ``signalterm``'s own deflated-Sharpe
probability, and it RISES as the family grows. That rise is the deflation being live.

THE UNITS, AND WHY THEY ARE ENFORCED HERE (the defect this module was fixed for)
-------------------------------------------------------------------------------
``signalterm``'s deflated Sharpe is documented in its own docstring as taking

    ``sharpe``        the observed Sharpe of the selected strategy, PER PERIOD
    ``sample_length`` T, the number of return OBSERVATIONS behind ``sharpe``

and the deflation is NOT scale-invariant in the Sharpe: ``z`` is
``(SR - SR0) * sqrt(T - 1) / sqrt(1 - skew*SR + ((kurtosis-1)/4)*SR^2)``, so a Sharpe quoted per
YEAR multiplied by a per-SESSION ``sqrt(T - 1)`` inflates ``z`` by roughly
``sqrt(periods_per_year)`` -- and the moment term is a function of the Sharpe, so the two halves of
the formula disagree as well. Measured on this programme's own book (``out/wave_control/C2.json``):
``Phi`` 0.9995192509072118 under the annualised-with-session-T pairing against 0.6777939676688332
in matched units. The pass the gate returned was that pairing, i.e. a units artefact.

Because the statistic itself is correct and stays untouched, the units are enforced on the INPUT:

* ``units=SHARPE_UNITS_PER_PERIOD`` (the DEFAULT, and the statistic's own contract) forwards the
  Sharpe unchanged -- an existing compliant caller cannot be broken by this;
* ``units=SHARPE_UNITS_ANNUALISED`` requires ``periods_per_year`` and rescales the Sharpe by
  ``1/sqrt(periods_per_year)`` and the trial-Sharpe variance by ``1/periods_per_year``, leaving T
  as the OBSERVATION count;
* an annualised reading with no period factor, a per-period reading claiming one, and an unknown
  basis name all RAISE. Nothing is silently forwarded under an undeclared basis;
* ``deflation_bar`` inverts IN THE DECLARED BASIS (T fixed), so the bar and the Sharpe it is
  compared against always share units. The bar cannot be converted after the fact by
  ``sqrt(periods_per_year)``: the moment term makes that wrong, and the difference is reported.

``deflated_sharpe_from_series`` is the entry point that cannot express the defect: the per-period
Sharpe and T are derived from ONE return array, so they cannot disagree.

WIRED, NOT REBUILT
------------------
The deflated-Sharpe probability and the expected-max-Sharpe benchmark are ``signalterm``'s own
functions, imported and called — never reimplemented here. Rebuilding the statistic would create a
second implementation to drift from the first.

``None`` is NOT MEASURED, never 0.0. A missing nuisance input yields ``None``, not a passing zero.

EVIDENCE BOUNDARY
-----------------
IMPLEMENTED: this deflator, the kill rule and the re-entry gate, and their tests. NOT IMPLEMENTED
HERE: any strategy, any backtest, any market data, and any promotion. This module computes no
performance figure and it promotes nothing — a candidate is evaluated under the gate or not at all.

Run: pytest tests/test_loop_deflator.py -ra
"""
from __future__ import annotations

import dataclasses
import datetime as _dt
import math
import os
import sys
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from mql5bots.loop.registry import Candidate, CandidateError, Registry

#: The gate's deflated-Sharpe threshold (``deflated_sharpe_phi_z >= 0.97``), taken from the wave's
#: own gate definition. Kept as a module constant so the bar and the gate cannot drift apart.
DEFLATED_SHARPE_THRESHOLD = 0.97

#: The two Sharpe bases this module accepts. ``signalterm``'s statistic documents the PER-PERIOD
#: one; ``annualised`` exists so a caller that computed an annualised figure can DECLARE it and have
#: it normalised, rather than forwarding it under a basis the statistic does not accept.
SHARPE_UNITS_PER_PERIOD = "per_period"
SHARPE_UNITS_ANNUALISED = "annualised"
_SHARPE_UNITS = (SHARPE_UNITS_PER_PERIOD, SHARPE_UNITS_ANNUALISED)

#: ``signalterm`` is WIRED, not rebuilt. Its source is added to ``sys.path`` the same way the
#: repo's other signalterm consumers do, so the metric is importable without an install step.
_SIGNALTERM_SRC = os.environ.get(
    "SIGNALTERM_SRC", os.path.expanduser("~/knowledge/signal-terminal/src"))


def _signalterm():
    """Return ``(deflated_sharpe_probability, expected_max_sharpe)`` from ``signalterm``.

    Lazy and path-tolerant: if ``signalterm`` is not already importable, its source directory is
    added to ``sys.path`` and the import retried. Nothing is reimplemented here.
    """
    try:
        from signalterm.backtest.metrics.deflated import (  # noqa: PLC0415
            deflated_sharpe_probability as _dsr,
            expected_max_sharpe as _ems,
        )
    except ModuleNotFoundError:
        if _SIGNALTERM_SRC not in sys.path:
            sys.path.insert(0, _SIGNALTERM_SRC)
        from signalterm.backtest.metrics.deflated import (  # noqa: PLC0415
            deflated_sharpe_probability as _dsr,
            expected_max_sharpe as _ems,
        )
    return _dsr, _ems


# --------------------------------------------------------------------------- errors


class KillRuleError(CandidateError):
    """Base class for every refusal raised by the kill rule."""


class MissingRetirementReason(KillRuleError):
    """Raised when a candidate is retired with no reason recorded.

    Recording WHY is the explicit act that makes retirement structural rather than advisory: a
    reasonless retirement is a quiet deletion, and a quiet deletion is how a failed candidate
    slips back in.
    """


class ReentryRefused(KillRuleError):
    """Raised when a re-entry does not carry a NEW pre-registered hypothesis.

    Re-entry requires a hypothesis that says what changed and why. The same hypothesis re-entered
    is re-parameterising a failure until it passes — the exact defect this programme exists to
    prevent.
    """


# --------------------------------------------------------------------------- n_trials: derived


def n_trials_from_registry(registry: Registry) -> int:
    """The trial count, DERIVED from the registry — never hand-entered.

    This is the number the deflated Sharpe is fed. Because it is a property of the registry, a
    family that grows cannot test a new candidate against an un-deflated bar.
    """
    return int(registry.n_trials())


def _resolve_n_trials(registry: Optional[Registry],
                      n_trials: Optional[float]) -> Optional[float]:
    """Resolve the trial count, preferring the registry and refusing a disagreeing hand entry.

    When a registry is supplied it is AUTHORITATIVE. A hand-entered ``n_trials`` that disagrees
    with it is refused rather than silently ignored, so the derived number cannot be overridden by
    a caller who forgot to update it.
    """
    if registry is not None:
        derived = float(n_trials_from_registry(registry))
        if n_trials is not None and float(n_trials) != derived:
            raise ValueError(
                "n_trials is DERIVED from the registry (%g), not hand-entered (got %g)"
                % (derived, float(n_trials)))
        return derived
    if n_trials is None:
        return None
    return float(n_trials)


# --------------------------------------------------------------------------- the deflated Sharpe

#: The absence of a measurement, spelled once so the units code below cannot invent a zero.
_NOT_MEASURED = None


def _finite(value: Any) -> Optional[float]:
    """A finite float, else ``None``. ``bool`` is not a measurement; NaN/inf are not measurements."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    out = float(value)
    if not math.isfinite(out):
        return None
    return out


def _check_basis(units: str, periods_per_year: Optional[float]) -> Optional[float]:
    """Validate a basis declaration and return the period factor, or raise.

    The three refusals are the whole point of the contract, so each has its own message: an
    annualised reading with no factor cannot be normalised, a per-period reading claiming a factor
    is a caller who has confused the two, and an unknown name is a basis this module cannot honour.
    """
    if units not in _SHARPE_UNITS:
        raise ValueError(
            "unknown Sharpe basis %r: expected one of %s" % (units, ", ".join(_SHARPE_UNITS)))
    factor = _finite(periods_per_year)
    if units == SHARPE_UNITS_ANNUALISED:
        if factor is None or factor <= 1.0:
            raise ValueError(
                "an ANNUALISED Sharpe needs periods_per_year > 1 to be normalised (got %r); "
                "the deflated Sharpe is documented to take a PER-PERIOD Sharpe"
                % (periods_per_year,))
        return factor
    if periods_per_year is not None:
        raise ValueError(
            "a PER-PERIOD Sharpe must not carry a periods_per_year factor (got %r): declare "
            "units=%r for an annualised reading" % (periods_per_year, SHARPE_UNITS_ANNUALISED))
    return None


def sharpe_per_period(sharpe: Optional[float], *, periods_per_year: Optional[float]
                      ) -> Optional[float]:
    """An ANNUALISED Sharpe expressed PER PERIOD: ``sharpe / sqrt(periods_per_year)``.

    ``None`` when the Sharpe is not measured. Raises when the period factor cannot be a year's
    worth of periods (``<= 1``), because a "factor" of 1 is a per-period figure mislabelled.
    """
    factor = _finite(periods_per_year)
    if factor is None or factor <= 1.0:
        raise ValueError("periods_per_year must be > 1 to de-annualise a Sharpe (got %r)"
                         % (periods_per_year,))
    value = _finite(sharpe)
    if value is None:
        return None if sharpe is None else _NOT_MEASURED
    return value / math.sqrt(factor)


def sharpe_annualised(sharpe: Optional[float], *, periods_per_year: Optional[float]
                      ) -> Optional[float]:
    """A PER-PERIOD Sharpe expressed ANNUALLY: ``sharpe * sqrt(periods_per_year)``."""
    factor = _finite(periods_per_year)
    if factor is None or factor <= 1.0:
        raise ValueError("periods_per_year must be > 1 to annualise a Sharpe (got %r)"
                         % (periods_per_year,))
    value = _finite(sharpe)
    if value is None:
        return None if sharpe is None else _NOT_MEASURED
    return value * math.sqrt(factor)


def normalise_sharpe_inputs(sharpe: Optional[float],
                            trial_sharpe_variance: Optional[float], *,
                            units: str = SHARPE_UNITS_PER_PERIOD,
                            periods_per_year: Optional[float] = None
                            ) -> Tuple[Optional[float], Optional[float]]:
    """Return ``(trial_sharpe_variance, sharpe)`` in the PER-PERIOD basis the statistic wants.

    A Sharpe scales with ``sqrt(periods_per_year)`` and a VARIANCE with ``periods_per_year``, so
    both are rescaled by the same declaration. ``T`` is not touched: it is the observation count in
    either basis, which is exactly the pairing the defect got wrong. ``None`` in, ``None`` out --
    NOT MEASURED, never 0.0. An undeclared or contradictory basis raises rather than being guessed.
    """
    factor = _check_basis(units, periods_per_year)
    if factor is None:
        return trial_sharpe_variance, sharpe

    out_sharpe = (None if sharpe is None else _finite(sharpe))
    if out_sharpe is not None:
        out_sharpe = out_sharpe / math.sqrt(factor)
    out_variance = (None if trial_sharpe_variance is None else _finite(trial_sharpe_variance))
    if out_variance is not None:
        out_variance = out_variance / factor
    return out_variance, out_sharpe


def deflated_sharpe_probability(sharpe: Optional[float],
                                registry: Optional[Registry] = None, *,
                                n_trials: Optional[float] = None,
                                trial_sharpe_variance: Optional[float],
                                sample_length: Optional[float],
                                skew: Optional[float],
                                kurtosis: Optional[float],
                                units: str = SHARPE_UNITS_PER_PERIOD,
                                periods_per_year: Optional[float] = None) -> Optional[float]:
    """``Phi(z)`` of the deflated excess Sharpe — ``signalterm``'s function, fed the registry's N.

    ``n_trials`` is taken from ``registry`` when one is given. ``kurtosis`` is RAW (a normal is 3),
    which is what the underlying implementation expects. ``None`` — NOT MEASURED — when any input
    is missing or unsupportable, never ``0.0``.

    THE INPUT UNITS ARE NORMALISED, not forwarded: ``units=SHARPE_UNITS_ANNUALISED`` with its
    ``periods_per_year`` de-annualises the Sharpe and its variance before the statistic is called,
    leaving ``sample_length`` as the OBSERVATION count. The default
    (``SHARPE_UNITS_PER_PERIOD``) is the statistic's own documented contract and is a passthrough.
    """
    factor = _check_basis(units, periods_per_year)   # refuse an undeclared/contradictory basis
    variance_pp, sharpe_pp = normalise_sharpe_inputs(
        sharpe, trial_sharpe_variance, units=units,
        periods_per_year=factor if units == SHARPE_UNITS_ANNUALISED else None)
    if sharpe_pp is None or variance_pp is None:
        return None
    n = _resolve_n_trials(registry, n_trials)
    dsr, _ = _signalterm()
    return dsr(sharpe_pp, n, variance_pp, sample_length, skew, kurtosis)


def deflated_sharpe_from_series(returns: Optional[Sequence[float]],
                                registry: Optional[Registry] = None, *,
                                n_trials: Optional[float] = None,
                                trial_sharpe_variance: Optional[float],
                                skew: Optional[float],
                                kurtosis: Optional[float],
                                units: str = SHARPE_UNITS_PER_PERIOD,
                                periods_per_year: Optional[float] = None) -> Optional[float]:
    """``Phi(z)`` computed from a RETURN SERIES, so the Sharpe and T cannot disagree.

    This is the entry point that makes the units defect INEXPRESSIBLE: the per-period Sharpe is the
    series' own mean over its own sample standard deviation (``ddof=1``) and ``sample_length`` is
    ``len(returns)`` — one array, one period. The series is therefore assumed PER PERIOD; a
    caller holding annualised returns must say so (``units``/``periods_per_year`` apply to the
    resulting Sharpe exactly as they do in :func:`deflated_sharpe_probability`).

    ``None`` — NOT MEASURED — for a missing series, fewer than two observations, or a zero-variance
    series (a Sharpe is undefined there, and a fabricated 0.0 would read as "no edge measured").
    """
    if returns is None:
        return None
    series = [r for r in (_finite(v) for v in returns) if r is not None]
    n = len(series)
    if n < 2:
        return None
    mean = sum(series) / n
    variance = sum((r - mean) ** 2 for r in series) / (n - 1)
    if variance <= 0.0:
        return None
    per_period = mean / math.sqrt(variance)
    m2 = 0.0
    m3 = 0.0
    for r in series:
        delta = r - mean
        m2 += delta * delta
        m3 += delta ** 3
    m2 /= n
    sd = math.sqrt(m2)
    measured_skew = (m3 / n) / (sd ** 3) if sd > 0.0 else None
    measured_kurtosis = (sum(((r - mean) / sd) ** 4 for r in series) / n) if sd > 0.0 else None
    return deflated_sharpe_probability(
        per_period, registry=registry, n_trials=n_trials,
        trial_sharpe_variance=trial_sharpe_variance, sample_length=float(n),
        skew=measured_skew if skew is None else skew,
        kurtosis=measured_kurtosis if kurtosis is None else kurtosis,
        units=units, periods_per_year=periods_per_year)


def expected_max_sharpe(n_trials: Optional[float],
                        trial_sharpe_variance: Optional[float]) -> Optional[float]:
    """The expected maximum Sharpe under the null of no skill — ``signalterm``'s own function.

    The benchmark a selected Sharpe must beat once the search's breadth is accounted for. ``None``
    when an input is missing or ``n_trials < 2`` (the formula is undefined at N = 1). The variance
    must be in the SAME basis as the Sharpe it is subtracted from; this function takes it as given
    because it is a direct wire to ``signalterm``, and the basis is enforced at
    :func:`deflated_sharpe_probability` / :func:`deflation_bar`.
    """
    _, ems = _signalterm()
    return ems(n_trials, trial_sharpe_variance)


def deflation_bar(registry: Optional[Registry] = None, *,
                  n_trials: Optional[float] = None,
                  trial_sharpe_variance: Optional[float],
                  sample_length: Optional[float],
                  skew: Optional[float],
                  kurtosis: Optional[float],
                  target: float = DEFLATED_SHARPE_THRESHOLD,
                  units: str = SHARPE_UNITS_PER_PERIOD,
                  periods_per_year: Optional[float] = None) -> Optional[float]:
    """The RAW Sharpe a candidate must reach for ``Phi(z) >= target`` at the current ``n_trials``.

    The nuisance parameters are held fixed and only ``n_trials`` varies, so the returned number
    isolates the deflation: it is the bar the family's breadth sets. Obtained by inverting
    ``signalterm``'s own probability (the probability is monotonic in the raw Sharpe), so it is a
    measurement, not an invented constant.

    THE BAR IS INVERTED IN THE STATISTIC'S OWN DOCUMENTED UNITS (per period, T observations) and
    then EXPRESSED in the declared basis, so it is always comparable to the Sharpe a caller quotes
    in that basis. Inverting in an annualised basis instead would reproduce the very artefact this
    module exists to prevent: the moment term ``1 - skew*SR + ((kurt-1)/4)*SR^2`` is a function of
    the Sharpe itself, so such a bar comes out at a different scale from the per-period one under
    any simple conversion (measured on this programme's book: ~6.2x against a ``sqrt(252)`` of
    15.87). That artefact bar is NOT returned.

    ``None`` — NOT MEASURED — when any input is missing, when ``n_trials < 2`` (no selection to
    deflate), or when the target is unreachable for the given parameters. An unknown or
    contradictory basis raises.
    """
    factor = _check_basis(units, periods_per_year)
    n = _resolve_n_trials(registry, n_trials)
    if (n is None or trial_sharpe_variance is None or sample_length is None
            or skew is None or kurtosis is None):
        return None
    if n < 2.0:
        return None

    variance = _finite(trial_sharpe_variance)
    if variance is None or variance < 0.0:
        return None
    if factor is not None:                      # declared annualised: invert on the per-period scale
        variance = variance / factor

    dsr, _ = _signalterm()

    def clears(sharpe: float) -> bool:
        p = dsr(sharpe, n, variance, sample_length, skew, kurtosis)
        return p is not None and p >= target

    # Bracket the bar: expand the upper end until the target is reached (a guard, not a guess).
    lo, hi = 0.0, 50.0
    if not clears(hi):
        while hi < 1e9 and not clears(hi):
            hi *= 2.0
        if not clears(hi):
            return None                       # the target is unreachable -> NOT MEASURED
    for _ in range(200):
        mid = (lo + hi) / 2.0
        if clears(mid):
            hi = mid
        else:
            lo = mid
    bar_per_period = (lo + hi) / 2.0
    if factor is None:
        return bar_per_period
    return bar_per_period * math.sqrt(factor)


def deflation_report(registry: Registry, *,
                     trial_sharpe_variance: Optional[float],
                     sample_length: Optional[float],
                     skew: Optional[float],
                     kurtosis: Optional[float],
                     target: float = DEFLATED_SHARPE_THRESHOLD,
                     units: str = SHARPE_UNITS_PER_PERIOD,
                     periods_per_year: Optional[float] = None) -> Dict[str, Any]:
    """The deflation picture for a registry: the derived N, the benchmark, and the moving bar.

    ``n_trials`` is read from the registry and its source is named, so a reader can see that the
    number was derived rather than entered. The BASIS is echoed beside the bar, because a bar
    without its units cannot be compared to anything. ``None`` where a quantity is NOT MEASURED.
    """
    _check_basis(units, periods_per_year)
    n = n_trials_from_registry(registry)
    return {
        "definition": ("the RAW Sharpe required for the deflated Sharpe Phi(z) to clear the gate "
                       "at this n_trials, holding the measured nuisance parameters fixed"),
        "sharpe_units": units,
        "periods_per_year": periods_per_year if units == SHARPE_UNITS_ANNUALISED else None,
        "sample_length_definition": "T, the number of return OBSERVATIONS behind the Sharpe",
        "n_trials": n,
        "n_trials_source": "registry.n_trials()",
        "target": target,
        "trial_sharpe_variance": trial_sharpe_variance,
        "sample_length": sample_length,
        "skew": skew,
        "raw_kurtosis": kurtosis,
        "expected_max_sharpe": expected_max_sharpe(
            float(n), (trial_sharpe_variance / periods_per_year)
            if (units == SHARPE_UNITS_ANNUALISED and _finite(periods_per_year) is not None)
            else trial_sharpe_variance),
        "deflated_sharpe_bar": deflation_bar(
            n_trials=float(n), trial_sharpe_variance=trial_sharpe_variance,
            sample_length=sample_length, skew=skew, kurtosis=kurtosis, target=target,
            units=units, periods_per_year=periods_per_year),
    }


# --------------------------------------------------------------------------- the kill rule


@dataclass(frozen=True)
class Retirement:
    """One candidate retired by the kill rule, WITH its reason recorded.

    ``failed_conditions`` are the gate conditions that failed (DERIVED from the evaluation result,
    not declared). ``n_trials`` is the registry-derived family size at the moment of retirement.
    ``deflated_sharpe_bar`` is the bar at that N when the nuisance parameters were supplied, else
    ``None`` (NOT MEASURED).
    """

    candidate_id: str
    reason: str
    failed_conditions: Tuple[str, ...] = ()
    n_trials: Optional[int] = None
    deflated_sharpe_bar: Optional[float] = None
    retired_at: str = ""


def _now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat()


def _store(registry: Registry, candidate: Candidate) -> None:
    """Write an updated candidate back into the registry.

    ``Candidate`` is frozen and ``Registry`` exposes no replace hook (the registry is a sibling
    unit's file), so the updated specification is written into the registry's own storage. If the
    registry grows a public ``replace``/``set`` method this is used in preference.
    """
    replace = getattr(registry, "replace", None)
    if callable(replace):
        replace(candidate)
        return
    by_id = getattr(registry, "_by_id", None)
    if isinstance(by_id, dict):
        by_id[candidate.id] = candidate
        return
    raise KillRuleError(
        "registry %r exposes no way to update a candidate; the kill rule cannot record a "
        "retirement" % (type(registry).__name__,))


def retire_candidate(registry: Registry, candidate_id: str, reason: str, *,
                     failed_conditions: Sequence[str] = (),
                     deflated_sharpe_bar: Optional[float] = None,
                     retired_at: Optional[str] = None) -> Retirement:
    """Retire a candidate WITH its reason recorded. A reasonless retirement is REFUSED.

    The reason is mandatory and must be stated in words: recording WHY is the explicit act, and a
    reasonless retirement would be a quiet deletion. The updated (frozen) candidate is written back
    with ``status="retired"`` and ``status_reason`` set, so the reason lives in the record.
    """
    if reason is None or not str(reason).strip():
        raise MissingRetirementReason(
            "candidate %r cannot be retired without a reason: recording WHY is the explicit act, "
            "and a reasonless retirement is a quiet deletion" % (candidate_id,))
    candidate = registry.get(candidate_id)                 # UnknownCandidate if absent
    updated = dataclasses.replace(candidate, status="retired", status_reason=str(reason))
    _store(registry, updated)
    return Retirement(
        candidate_id=candidate_id,
        reason=str(reason),
        failed_conditions=tuple(failed_conditions),
        n_trials=n_trials_from_registry(registry),
        deflated_sharpe_bar=deflated_sharpe_bar,
        retired_at=retired_at or _now_iso(),
    )


def apply_kill_rule(registry: Registry, results: Sequence[Mapping[str, Any]], *,
                    retired_at: Optional[str] = None,
                    nuisance: Optional[Mapping[str, Any]] = None,
                    units: str = SHARPE_UNITS_PER_PERIOD,
                    periods_per_year: Optional[float] = None) -> List[Retirement]:
    """Retire every candidate whose evaluation FAILED the gate, with its DERIVED reason.

    The reason is derived from the result's own ``checks`` and ``not_measured`` lists — the code
    names what failed, it does not ask a human to. A candidate that PASSED is left untouched: the
    kill rule retires failures, and it promotes nothing (``n_trials`` grows only when a new
    candidate is declared, never here).

    ``nuisance`` (``trial_sharpe_variance``/``sample_length``/``skew``/``kurtosis``) is optional; when
    supplied the deflated-Sharpe bar at the current N is recorded on each retirement.

    THE BASIS OF THE BAR IS DECLARED HERE, BY THE CALLER THAT SUPPLIES THE NUISANCE PARAMETERS — it
    cannot be derived from them. ``units`` names the basis those parameters and the bar are in, and
    it is forwarded to :func:`deflation_bar`, which inverts in the statistic's documented per-period
    units and expresses the result in the declared basis. The default restates that documented
    basis, so an undeclared call is not silently *wrong*; it is merely undeclared, which is why the
    static scan in ``tests/test_deflator_call_sites.py`` still requires an explicit ``units=`` at
    every call site. ``SHARPE_UNITS_ANNUALISED`` without ``periods_per_year`` RAISES rather than
    guessing a factor — the same refusal every other basis-taking entry point makes.
    """
    bar: Optional[float] = None
    if nuisance:
        bar = deflation_bar(
            n_trials=float(n_trials_from_registry(registry)),
            trial_sharpe_variance=nuisance.get("trial_sharpe_variance"),
            sample_length=nuisance.get("sample_length"),
            skew=nuisance.get("skew"),
            kurtosis=nuisance.get("kurtosis"),
            units=units, periods_per_year=periods_per_year)

    retirements: List[Retirement] = []
    for result in results:
        gate = result.get("gate_evidence") or {}
        if gate.get("gate_passed") is not False:
            continue                                       # a pass is not a kill (and not a promote)
        checks = gate.get("checks") or {}
        failed = [name for name, ok in checks.items() if not ok]
        not_measured = list(gate.get("not_measured") or [])
        reason = "failed the gate: " + (", ".join(failed) if failed else "no condition recorded")
        if not_measured:
            reason += " (not measured: " + ", ".join(not_measured) + ")"
        retirements.append(retire_candidate(
            registry, result["candidate"]["id"], reason,
            failed_conditions=failed, deflated_sharpe_bar=bar, retired_at=retired_at))
    return retirements


# --------------------------------------------------------------------------- re-entry


def reenter(registry: Registry, candidate_id: str, *,
            new_hypothesis: str,
            what_changed: str,
            registered_at: Optional[str] = None,
            new_id: Optional[str] = None) -> Candidate:
    """Re-enter a RETIRED candidate under a NEW pre-registered hypothesis.

    Refused unless the hypothesis is genuinely new AND the caller states what changed:

    * an empty hypothesis is refused — a candidate without a hypothesis is a parameter search,
    * the SAME hypothesis is refused — that is re-parameterising a failure until it passes,
    * an empty ``what_changed`` is refused — re-entry must say what changed and why,
    * a candidate that is not retired is refused — re-entry is a return from retirement.

    A genuine re-entry is a NEW trial: it registers a NEW declared candidate (a fresh id, the next
    version), so ``n_trials`` grows and the deflated-Sharpe bar moves. The retired candidate is left
    untouched: its retirement stands as the record of what was tried and why it failed.
    """
    if new_hypothesis is None or not str(new_hypothesis).strip():
        raise ReentryRefused(
            "re-entry of %r requires a NEW hypothesis stated in words" % (candidate_id,))
    if what_changed is None or not str(what_changed).strip():
        raise ReentryRefused(
            "re-entry of %r must state WHAT CHANGED and why" % (candidate_id,))

    retired = registry.get(candidate_id)                    # UnknownCandidate if absent
    if retired.status != "retired":
        raise ReentryRefused(
            "candidate %r is %s, not retired: re-entry is a return from retirement"
            % (candidate_id, retired.status))
    if str(new_hypothesis).strip() == str(retired.hypothesis).strip():
        raise ReentryRefused(
            "re-entry of %r carries the SAME hypothesis: that is re-parameterising a failure until "
            "it passes, which is the defect this programme exists to prevent" % (candidate_id,))

    version = int(retired.version) + 1
    reentry_id = new_id or "%s__v%d" % (candidate_id, version)
    if reentry_id in registry:
        raise ReentryRefused("re-entry id %r is already registered" % (reentry_id,))

    params: Dict[str, Any] = dict(retired.params)
    params["reentry_of"] = candidate_id
    params["supersedes_version"] = retired.version
    params["what_changed"] = str(what_changed)

    candidate = Candidate(
        id=reentry_id,
        hypothesis=str(new_hypothesis),
        params=params,
        registered_at=registered_at or _now_iso(),
        status="live",
        version=version,
        source=retired.source,
        status_reason="",
        evidence=None,
    )
    registry.register(candidate)
    return candidate
