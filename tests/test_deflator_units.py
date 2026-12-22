"""PIN THE UNITS of the deflated Sharpe: a PER-PERIOD Sharpe with T the OBSERVATION count.

WHY THIS FILE EXISTS
--------------------
Two units measured, independently, that the gate fed ``signalterm``'s deflated Sharpe an
ANNUALISED Sharpe with ``sample_length`` set to the SESSION count. The statistic's own contract
(``signalterm/backtest/metrics/deflated.py``) is explicit:

    * ``sharpe``        the observed Sharpe of the *selected* strategy, per period.
    * ``sample_length`` T, the number of return observations behind ``sharpe``.

The deflation is NOT scale-invariant in the Sharpe: with an annualised Sharpe and a per-session T,
``sqrt(T - 1)`` multiplies a figure that is already multiplied by ``sqrt(periods_per_year)``, so
``z`` is inflated by roughly that factor and ``Phi(z)`` is pushed toward 1. The only gate pass this
programme ever returned (out/wave_control/C2.json) is that pairing.

WHAT IS PINNED HERE
-------------------
1. THE DECLARED ANNUALISED READING EQUALS THE PER-PERIOD READING. Handing the deflator an
   annualised Sharpe and its period factor must produce the SAME probability as handing it the
   per-period Sharpe directly -- because the deflator normalises to the documented units before the
   statistic is called. Today the annualised figure is forwarded raw, so the two disagree.
2. THE BAR AND THE SHARPE SHARE A BASIS. A bar is only comparable to a Sharpe quoted in the same
   units, and the bar is inverted IN the declared basis (the deflation is not scale-invariant, so
   an annualised bar cannot be obtained by multiplying the per-period one by sqrt(ppy)).
3. AN UNDECLARED MISMATCH IS REFUSED, not silently forwarded: an annualised reading with no period
   factor, a per-period reading claiming a period factor, and an unknown basis name all raise.
4. T IS THE OBSERVATION COUNT and does not move when the units are normalised.
5. ``None`` stays NOT MEASURED through the normalisation (never 0.0).

RED FIRST, AND THE RED IS AN ASSERTION. This file was written against the UNFIXED call site, which
has no units declaration at all. ``_declared`` below converts the resulting ``TypeError`` into
``pytest.fail`` -- an AssertionError carrying the reason ("the deflator accepts no units
declaration, so an annualised Sharpe cannot be declared and is forwarded raw") -- so the RED names
the missing behaviour instead of stopping at a signature mismatch. Nothing is imported that does not
exist: the module and ``signalterm`` both import fine.

Run: env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_deflator_units.py -ra
"""
from __future__ import annotations

import math
from typing import Any, Dict

import pytest

from mql5bots.loop import deflator as df

#: The contract's own names. Asserted against the module in
#: ``test_the_module_exposes_the_basis_names_the_contract_uses`` so the two cannot drift.
SHARPE_UNITS_PER_PERIOD = "per_period"
SHARPE_UNITS_ANNUALISED = "annualised"

#: The programme's annualisation factor for DAILY bars, DERIVED from its own timestamps (252
#: trading days). FETCHED: C2's records imply exactly sqrt(252) -- 0.19312265646915852 /
#: 0.01216558384641792 = 15.8745...
BARS_PER_YEAR = 252.0
SQRT_YEAR = math.sqrt(BARS_PER_YEAR)

#: C2.json's own measured nuisance parameters for the reading that PASSED the gate, in both bases.
#: FETCHED from out/wave_control/C2.json :: primary.measurement and primary.matched_units_deflation
#: (read, never written).
N_TRIALS = 25.0
T_OBSERVATIONS = 9569.0
SKEW = 12.15664658312109
RAW_KURTOSIS = 607.4504118791879
SHARPE_ANNUALISED = 0.19312265646915852
SHARPE_PER_SESSION = 0.01216558384641792
TRIAL_VARIANCE_ANNUALISED = 0.0037977227980718047
TRIAL_VARIANCE_PER_SESSION = TRIAL_VARIANCE_ANNUALISED / BARS_PER_YEAR

#: The gate's own threshold, taken from the deflator rather than retyped.
THRESHOLD = df.DEFLATED_SHARPE_THRESHOLD


def _reference(inputs):
    """``signalterm``'s own function, called directly -- the deflator must not reimplement it."""
    from signalterm.backtest.metrics.deflated import deflated_sharpe_probability as reference

    return reference(*inputs)


def _declared(**kwargs: Any):
    """Call the deflator with a DECLARED basis, naming the absence as an assertion.

    Against the unfixed call site this raises ``TypeError`` (no ``units`` parameter exists). The
    contract failure is reported as ``pytest.fail`` -- an AssertionError with its reason -- because
    "the module cannot express a units declaration" IS the missing behaviour this file pins.
    """
    try:
        return df.deflated_sharpe_probability(**kwargs)
    except TypeError as exc:
        pytest.fail("the deflator accepts no units declaration, so an ANNUALISED Sharpe cannot be "
                    "declared and is forwarded raw to a statistic documented to want a per-period "
                    "one: %s" % (exc,))


def _bar_declared(**kwargs: Any):
    try:
        return df.deflation_bar(**kwargs)
    except TypeError as exc:
        pytest.fail("deflation_bar accepts no units declaration, so the bar cannot be inverted in "
                    "the basis the Sharpe it is compared against is quoted in: %s" % (exc,))


# ===================================================================== the contract's names


def test_the_module_exposes_the_basis_names_the_contract_uses():
    assert df.SHARPE_UNITS_PER_PERIOD == SHARPE_UNITS_PER_PERIOD
    assert df.SHARPE_UNITS_ANNUALISED == SHARPE_UNITS_ANNUALISED


# ===================================================================== 1. the normalisation


def test_the_declared_annualised_reading_equals_the_per_period_reading():
    """THE PIN. One measurement, two honest declarations of its units, ONE probability.

    Measured on C2's own inputs under the unfixed call site: 0.9995192509072118 (annualised Sharpe
    forwarded with T = 9569 sessions) against 0.6777939676688332 (per-session Sharpe, same T).
    """
    phi_annualised_declared = _declared(
        sharpe=SHARPE_ANNUALISED, n_trials=N_TRIALS,
        trial_sharpe_variance=TRIAL_VARIANCE_ANNUALISED,
        sample_length=T_OBSERVATIONS, skew=SKEW, kurtosis=RAW_KURTOSIS,
        units=SHARPE_UNITS_ANNUALISED, periods_per_year=BARS_PER_YEAR)
    phi_per_period = _declared(
        sharpe=SHARPE_PER_SESSION, n_trials=N_TRIALS,
        trial_sharpe_variance=TRIAL_VARIANCE_PER_SESSION,
        sample_length=T_OBSERVATIONS, skew=SKEW, kurtosis=RAW_KURTOSIS)

    assert phi_annualised_declared == pytest.approx(phi_per_period, abs=1e-12)


def test_the_normalised_call_is_signalterms_own_function_in_the_documented_units():
    """The deflator changes the INPUT, not the statistic."""
    phi = _declared(sharpe=SHARPE_ANNUALISED, n_trials=N_TRIALS,
                    trial_sharpe_variance=TRIAL_VARIANCE_ANNUALISED,
                    sample_length=T_OBSERVATIONS, skew=SKEW, kurtosis=RAW_KURTOSIS,
                    units=SHARPE_UNITS_ANNUALISED, periods_per_year=BARS_PER_YEAR)
    expected = _reference((SHARPE_PER_SESSION, N_TRIALS, TRIAL_VARIANCE_PER_SESSION,
                           T_OBSERVATIONS, SKEW, RAW_KURTOSIS))
    assert phi == pytest.approx(expected, abs=1e-12)


def test_the_units_error_is_the_difference_between_a_pass_and_a_fail():
    """The defect's SIGNATURE, pinned as a relationship rather than a frozen number.

    The matched reading does not clear the 0.97 bar; the unmatched one does. Asserted as an
    inequality on both sides -- never on today's exact value, which would go stale at the next
    correction.
    """
    phi_matched = _declared(sharpe=SHARPE_ANNUALISED, n_trials=N_TRIALS,
                            trial_sharpe_variance=TRIAL_VARIANCE_ANNUALISED,
                            sample_length=T_OBSERVATIONS, skew=SKEW, kurtosis=RAW_KURTOSIS,
                            units=SHARPE_UNITS_ANNUALISED, periods_per_year=BARS_PER_YEAR)
    phi_unmatched = _reference((SHARPE_ANNUALISED, N_TRIALS, TRIAL_VARIANCE_ANNUALISED,
                                T_OBSERVATIONS, SKEW, RAW_KURTOSIS))

    assert phi_unmatched > phi_matched
    assert phi_matched < THRESHOLD <= phi_unmatched


def test_the_units_conversion_helpers_are_exact_reciprocals():
    assert df.sharpe_per_period(SHARPE_ANNUALISED, periods_per_year=BARS_PER_YEAR) == \
        pytest.approx(SHARPE_PER_SESSION, rel=1e-12)
    assert df.sharpe_annualised(SHARPE_PER_SESSION, periods_per_year=BARS_PER_YEAR) == \
        pytest.approx(SHARPE_ANNUALISED, rel=1e-12)
    assert df.sharpe_per_period(0.0, periods_per_year=BARS_PER_YEAR) == 0.0


# ===================================================================== 4. T is the observations


def test_t_is_the_observation_count_and_does_not_move_with_the_units():
    """T is passed through unchanged in BOTH bases: only the Sharpe and its variance rescale."""
    var_pp, sharpe_pp = df.normalise_sharpe_inputs(
        SHARPE_ANNUALISED, TRIAL_VARIANCE_ANNUALISED,
        units=SHARPE_UNITS_ANNUALISED, periods_per_year=BARS_PER_YEAR)
    assert sharpe_pp == pytest.approx(SHARPE_PER_SESSION, rel=1e-12)
    assert var_pp == pytest.approx(TRIAL_VARIANCE_PER_SESSION, rel=1e-12)

    var_same, sharpe_same = df.normalise_sharpe_inputs(
        SHARPE_PER_SESSION, TRIAL_VARIANCE_PER_SESSION,
        units=SHARPE_UNITS_PER_PERIOD, periods_per_year=None)
    assert sharpe_same == SHARPE_PER_SESSION
    assert var_same == TRIAL_VARIANCE_PER_SESSION


def test_a_series_entry_point_derives_both_units_from_one_array():
    """``deflated_sharpe_from_series``: the Sharpe and T come from the SAME array, so the two
    cannot disagree -- the shape of the defect is inexpressible there."""
    returns = [0.001 * (1 if i % 3 else -1) for i in range(500)]
    phi = df.deflated_sharpe_from_series(
        returns, n_trials=N_TRIALS, trial_sharpe_variance=1e-4, skew=0.0, kurtosis=3.0)
    mean = sum(returns) / len(returns)
    var = sum((r - mean) ** 2 for r in returns) / (len(returns) - 1)
    per_period = mean / math.sqrt(var)
    assert phi == pytest.approx(
        _reference((per_period, N_TRIALS, 1e-4, float(len(returns)), 0.0, 3.0)), abs=1e-12)


def test_the_series_entry_point_refuses_a_series_too_short_to_measure():
    assert df.deflated_sharpe_from_series(
        [0.01], n_trials=N_TRIALS, trial_sharpe_variance=1e-4, skew=0.0, kurtosis=3.0) is None
    assert df.deflated_sharpe_from_series(
        None, n_trials=N_TRIALS, trial_sharpe_variance=1e-4, skew=0.0, kurtosis=3.0) is None


# ===================================================================== 2. the bar's basis


def test_the_bar_is_inverted_in_the_documented_units_and_expressed_in_the_declared_basis():
    """The bar and the Sharpe it is compared against always share a basis.

    The inversion happens in the statistic's documented units (per period, T observations) and the
    result is then EXPRESSED in the declared basis, so ``bar_annualised == bar_per_period *
    sqrt(periods_per_year)`` exactly and each sits on the gate's threshold in its own basis. That is
    the honest conversion. The ARTEFACT bar -- inverting with an annualised Sharpe and an
    annualised variance while T stays the session count -- is a different number, and it is the one
    the programme's records carry.
    """
    common: Dict[str, Any] = dict(n_trials=N_TRIALS, sample_length=T_OBSERVATIONS,
                                  skew=SKEW, kurtosis=RAW_KURTOSIS)
    bar_pp = _bar_declared(trial_sharpe_variance=TRIAL_VARIANCE_PER_SESSION, **common)
    bar_ann = _bar_declared(trial_sharpe_variance=TRIAL_VARIANCE_ANNUALISED,
                            units=SHARPE_UNITS_ANNUALISED, periods_per_year=BARS_PER_YEAR,
                            **common)

    assert bar_pp is not None and bar_ann is not None
    assert bar_ann == pytest.approx(bar_pp * SQRT_YEAR, rel=1e-12)

    # Each bar sits ON the gate's threshold in ITS OWN basis.
    on_bar_pp = _declared(sharpe=bar_pp, trial_sharpe_variance=TRIAL_VARIANCE_PER_SESSION,
                          **common)
    on_bar_ann = _declared(sharpe=bar_ann, trial_sharpe_variance=TRIAL_VARIANCE_ANNUALISED,
                           units=SHARPE_UNITS_ANNUALISED, periods_per_year=BARS_PER_YEAR,
                           **common)
    assert on_bar_pp == pytest.approx(THRESHOLD, abs=1e-6)
    assert on_bar_ann == pytest.approx(THRESHOLD, abs=1e-6)


def test_the_artefact_bar_is_not_a_unit_conversion_of_the_honest_one():
    """Why the units error is not a rescaling, pinned against signalterm directly.

    Inverting the statistic with an ANNUALISED Sharpe, an ANNUALISED trial variance and T = the
    session count gives a bar that is neither the per-period bar nor its annualised equivalent: the
    moment term is a function of the Sharpe, so the artefact bar and the honest annualised bar differ
    by a factor well below sqrt(periods_per_year). The programme's records carry the artefact one
    (C2: 0.15501132292528974 against a per-session bar of 0.024859217733810342).
    """
    common: Dict[str, Any] = dict(n_trials=N_TRIALS, sample_length=T_OBSERVATIONS,
                                  skew=SKEW, kurtosis=RAW_KURTOSIS)
    bar_pp = _bar_declared(trial_sharpe_variance=TRIAL_VARIANCE_PER_SESSION, **common)
    bar_ann = _bar_declared(trial_sharpe_variance=TRIAL_VARIANCE_ANNUALISED,
                            units=SHARPE_UNITS_ANNUALISED, periods_per_year=BARS_PER_YEAR,
                            **common)

    lo, hi = 0.0, 50.0
    for _ in range(200):
        mid = (lo + hi) / 2.0
        p = _reference((mid, N_TRIALS, TRIAL_VARIANCE_ANNUALISED, T_OBSERVATIONS,
                        SKEW, RAW_KURTOSIS))
        if p is not None and p >= THRESHOLD:
            hi = mid
        else:
            lo = mid
    bar_artefact = (lo + hi) / 2.0

    assert bar_artefact != pytest.approx(bar_pp, rel=1e-6)
    assert bar_artefact != pytest.approx(bar_ann, rel=1e-6)
    assert bar_artefact > bar_pp                      # it is larger in the same direction ...
    assert bar_artefact < bar_ann                     # ... but NOT the honest annualised bar
    # The honest conversion factor and the artefact's own ratio differ materially.
    assert (bar_artefact / bar_pp) < SQRT_YEAR / 2.0


def test_the_bar_rises_with_the_family_in_both_bases():
    common: Dict[str, Any] = dict(sample_length=T_OBSERVATIONS, skew=SKEW,
                                  kurtosis=RAW_KURTOSIS)
    for variance, units, ppy in ((TRIAL_VARIANCE_PER_SESSION, SHARPE_UNITS_PER_PERIOD, None),
                                 (TRIAL_VARIANCE_ANNUALISED, SHARPE_UNITS_ANNUALISED,
                                  BARS_PER_YEAR)):
        small = _bar_declared(n_trials=7.0, trial_sharpe_variance=variance, units=units,
                              periods_per_year=ppy, **common)
        large = _bar_declared(n_trials=25.0, trial_sharpe_variance=variance, units=units,
                              periods_per_year=ppy, **common)
        assert small < large


# ===================================================================== 3. refusals


def test_an_annualised_reading_without_a_period_factor_is_refused():
    with pytest.raises(ValueError):
        df.deflated_sharpe_probability(
            SHARPE_ANNUALISED, n_trials=N_TRIALS,
            trial_sharpe_variance=TRIAL_VARIANCE_ANNUALISED,
            sample_length=T_OBSERVATIONS, skew=SKEW, kurtosis=RAW_KURTOSIS,
            units=SHARPE_UNITS_ANNUALISED, periods_per_year=None)


def test_a_per_period_reading_claiming_a_period_factor_is_refused():
    with pytest.raises(ValueError):
        df.deflated_sharpe_probability(
            SHARPE_PER_SESSION, n_trials=N_TRIALS,
            trial_sharpe_variance=TRIAL_VARIANCE_PER_SESSION,
            sample_length=T_OBSERVATIONS, skew=SKEW, kurtosis=RAW_KURTOSIS,
            units=SHARPE_UNITS_PER_PERIOD, periods_per_year=BARS_PER_YEAR)


def test_an_unknown_basis_name_is_refused():
    with pytest.raises(ValueError):
        df.deflated_sharpe_probability(
            SHARPE_PER_SESSION, n_trials=N_TRIALS,
            trial_sharpe_variance=TRIAL_VARIANCE_PER_SESSION,
            sample_length=T_OBSERVATIONS, skew=SKEW, kurtosis=RAW_KURTOSIS,
            units="annualised_ish")


def test_a_non_positive_period_factor_is_refused():
    with pytest.raises(ValueError):
        df.sharpe_per_period(SHARPE_ANNUALISED, periods_per_year=0.0)
    with pytest.raises(ValueError):
        df.sharpe_per_period(SHARPE_ANNUALISED, periods_per_year=1.0)


# ===================================================================== 5. None stays None


def test_none_is_not_measured_through_the_normalisation():
    assert _declared(sharpe=None, n_trials=N_TRIALS,
                     trial_sharpe_variance=TRIAL_VARIANCE_ANNUALISED,
                     sample_length=T_OBSERVATIONS, skew=SKEW, kurtosis=RAW_KURTOSIS,
                     units=SHARPE_UNITS_ANNUALISED, periods_per_year=BARS_PER_YEAR) is None
    assert _declared(sharpe=SHARPE_ANNUALISED, n_trials=N_TRIALS, trial_sharpe_variance=None,
                     sample_length=T_OBSERVATIONS, skew=SKEW, kurtosis=RAW_KURTOSIS,
                     units=SHARPE_UNITS_ANNUALISED, periods_per_year=BARS_PER_YEAR) is None
    assert _bar_declared(n_trials=N_TRIALS, trial_sharpe_variance=None,
                         sample_length=T_OBSERVATIONS, skew=SKEW, kurtosis=RAW_KURTOSIS,
                         units=SHARPE_UNITS_ANNUALISED, periods_per_year=BARS_PER_YEAR) is None


def test_the_default_basis_is_per_period_and_is_a_passthrough():
    """The documented contract IS the default: a per-period Sharpe with T observations is forwarded
    unchanged. Callers that already comply cannot be broken by the fix."""
    got = df.deflated_sharpe_probability(
        SHARPE_PER_SESSION, n_trials=N_TRIALS,
        trial_sharpe_variance=TRIAL_VARIANCE_PER_SESSION,
        sample_length=T_OBSERVATIONS, skew=SKEW, kurtosis=RAW_KURTOSIS)
    assert got == _reference((SHARPE_PER_SESSION, N_TRIALS, TRIAL_VARIANCE_PER_SESSION,
                              T_OBSERVATIONS, SKEW, RAW_KURTOSIS))
