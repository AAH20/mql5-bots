"""THE GATE READS THE DEFLATOR'S Phi, not a raw annualised passthrough (WAVE_UNITS unit U3).

THE DEFECT THIS PINS
--------------------
``cross_sectional.py``'s gate path fed ``signalterm``'s deflated Sharpe an ANNUALISED Sharpe and an
ANNUALISED trial variance while passing ``sample_length`` = the number of SESSIONS (9569). The
statistic documents a PER-PERIOD Sharpe with ``T`` = the observation count, so the ``sqrt(T - 1)``
in ``z`` multiplied an annual figure as though every session were an annual observation. Measured on
this book: the gate read ``Phi = 0.9995192509072118`` where the statistic's own contract gives
``0.6777939676688332``. The pass the gate returned was that pairing.

WHAT IS ASSERTED, AND WHY IT IS NOT A FROZEN NUMBER
---------------------------------------------------
The pin is an EQUALITY WITH THE DEFLATOR and an INEQUALITY WITH THE DEFECT, both computed live from
the book this run measures:

* the gate's ``Phi`` equals ``deflator.deflated_sharpe_from_series`` on the book's own net series
  (the shape in which the units defect is inexpressible -- Sharpe and T from one array);
* the gate's ``Phi`` also equals the DEFLATOR's declared-annualised adapter on the same summary, so
  the two honest bases agree exactly (the invariant the statistic's contract implies);
* the gate's ``Phi`` does NOT equal the raw annualised passthrough, and the two readings sit on
  OPPOSITE sides of the gate's 0.97 threshold -- the false pass is gone and is shown as gone.

No candidate is claimed to pass here. Removing a false pass is the point, and the honest reading is
BELOW the threshold: nothing is promoted and the 14 bots stay withheld.

Run: env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_gate_uses_the_deflator.py -ra
"""
from __future__ import annotations

import math
import os
import re

import pytest

from mql5bots.loop import deflator as df
from mql5bots.shape import cross_sectional as xs

TRADING_DAYS = xs.TRADING_DAYS
THRESHOLD = df.DEFLATED_SHARPE_THRESHOLD

_CACHE: dict = {}


def _corpus_available() -> bool:
    return os.path.isdir(os.path.expanduser(xs.UNIVERSE_DIR))


pytestmark = pytest.mark.skipif(not _corpus_available(),
                                reason="the DCC long-history corpus is not on disk")


def _cycle():
    """One full gate cycle and one primary book, measured ONCE for the module.

    ``run_s2`` is the PRODUCT's gate path -- it builds the record whose ``deflated_sharpe_phi_z``
    the gate decides on. ``run_book`` re-measures the primary variant alone so the DEFLATOR can be
    handed the same book's own return series; the two must agree on the Sharpe for the comparison
    to mean anything (asserted, not assumed).
    """
    if "record" not in _CACHE:
        _CACHE["record"] = xs.run_s2()
        _CACHE["book"] = xs.run_book(
            xs.load_universe(), lookback=xs.LOOKBACK_SESSIONS, n_side=xs.N_SIDE,
            rebalance_sessions=xs.REBALANCE_SESSIONS, cost_bps=xs.COST_BPS)
    return _CACHE["record"], _CACHE["book"]


def _inputs():
    """The gate's recorded inputs plus the book's series -- one bundle, read once."""
    record, book = _cycle()
    candidate = record["candidate"]
    return {
        "record": record,
        "book": book,
        "n_trials": float(candidate["n_trials"]),
        "sample_length": float(candidate["n_observations"]),
        "sharpe_annualised": float(candidate["annualized_sharpe"]),
        "trial_variance_annualised": float(candidate["trial_sharpe_variance"]),
        "skew": float(book["skew"]),
        "kurtosis": float(book["raw_kurtosis"]),
        "series": list(book["net_series"]),
        "phi_gate": candidate["deflated_sharpe_phi_z"],
        "bar_gate": candidate["deflated_sharpe_bar"],
    }


def _raw_annualised_passthrough(inputs) -> float:
    """THE DEFECT, reproduced from the same inputs: signalterm fed an annualised Sharpe with a

    session count as ``T``. Computed here ONLY as the thing the gate must NOT be equal to -- a test
    may measure the defect it is pinning.
    """
    from signalterm.backtest.metrics.deflated import deflated_sharpe_probability as _dsr

    return float(_dsr(inputs["sharpe_annualised"], inputs["n_trials"],
                      inputs["trial_variance_annualised"], inputs["sample_length"],
                      inputs["skew"], inputs["kurtosis"]))


# ===================================================================== THE PIN


def test_the_gate_phi_is_the_deflators_phi_for_the_books_own_series():
    """ONE measurement, ONE basis: the gate's Phi IS the deflator's Phi on the same series.

    ``deflated_sharpe_from_series`` derives the per-period Sharpe and ``T`` from ONE array, so the
    two halves of the statistic cannot disagree. If the gate reads anything else, its input basis
    and its ``T`` are not the ones the contract names.
    """
    inputs = _inputs()
    phi_deflator = df.deflated_sharpe_from_series(
        inputs["series"], n_trials=inputs["n_trials"],
        trial_sharpe_variance=inputs["trial_variance_annualised"] / TRADING_DAYS,
        skew=inputs["skew"], kurtosis=inputs["kurtosis"])

    assert phi_deflator is not None, "the deflator must measure this book, or nothing is pinned"
    assert inputs["phi_gate"] == pytest.approx(phi_deflator, rel=0, abs=1e-12), (
        "the gate's Phi is NOT the deflator's Phi for the book's own series.\n"
        "  gate reads:     %r\n"
        "  deflator reads: %r\n"
        "A gap here is the annualised-Sharpe-with-a-session-T pairing: the gate is bypassing the "
        "deflator's declared basis." % (inputs["phi_gate"], phi_deflator))


def test_the_two_honest_bases_agree_exactly():
    """The declared-annualised adapter and the series entry point are ONE reading.

    A Sharpe is not scale-invariant in this statistic, so the de-annualisation must happen BEFORE
    the statistic sees the input. Both honest routes agree exactly; the defect is the one reading
    that does not.
    """
    inputs = _inputs()
    phi_declared = df.deflated_sharpe_probability(
        inputs["sharpe_annualised"], n_trials=inputs["n_trials"],
        trial_sharpe_variance=inputs["trial_variance_annualised"],
        sample_length=inputs["sample_length"], skew=inputs["skew"],
        kurtosis=inputs["kurtosis"],
        units=df.SHARPE_UNITS_ANNUALISED, periods_per_year=TRADING_DAYS)
    phi_series = df.deflated_sharpe_from_series(
        inputs["series"], n_trials=inputs["n_trials"],
        trial_sharpe_variance=inputs["trial_variance_annualised"] / TRADING_DAYS,
        skew=inputs["skew"], kurtosis=inputs["kurtosis"])

    assert phi_declared == pytest.approx(phi_series, rel=0, abs=1e-12)
    assert inputs["phi_gate"] == pytest.approx(phi_declared, rel=0, abs=1e-12), (
        "the gate's Phi disagrees with the DEFLATOR's declared-annualised reading.\n"
        "  gate reads:     %r\n"
        "  declared reads: %r" % (inputs["phi_gate"], phi_declared))


def test_the_gate_phi_is_not_the_raw_annualised_passthrough():
    """THE DEFECT IS GONE, asserted as an INEQUALITY plus the two sides of the threshold.

    The raw pairing clears 0.97 on this book; the statistic's own contract does not. Both facts are
    asserted, so a later regression that restores the passthrough fails here rather than quietly
    certifying a pass.
    """
    inputs = _inputs()
    raw = _raw_annualised_passthrough(inputs)

    assert inputs["phi_gate"] != pytest.approx(raw, rel=0, abs=1e-9), (
        "the gate's Phi IS the raw annualised passthrough (%r): the annualised Sharpe is being "
        "forwarded with a session count as T, which is the defect this test exists to pin." % (raw,))
    assert raw >= THRESHOLD, (
        "the raw pairing reads %r, below the gate's %r threshold -- the defect's signature "
        "(it MANUFACTURED a pass) is not reproduced on this book, so this test would pass "
        "vacuously" % (raw, THRESHOLD))
    assert inputs["phi_gate"] < THRESHOLD, (
        "the honest reading is %r, which clears %r. If that is a real measurement it must be "
        "reported as a pass through the gate's own record, not asserted here -- and this test's "
        "premise (the false pass was the ONLY pass) no longer holds; re-derive it."
        % (inputs["phi_gate"], THRESHOLD))


# ===================================================================== the bar's basis


def test_the_bar_is_in_the_basis_the_sharpe_is_quoted_in():
    """A bar inverted in an incoherent basis is a THIRD number, comparable to nothing.

    The deflator inverts in the statistic's documented units and then EXPRESSES the bar in the
    declared basis, so ``bar_annualised / sqrt(periods_per_year) == bar_per_session`` exactly. The
    record must carry both, and the comparison it drives must be coherent: the annualised Sharpe
    clears the annualised bar exactly when Phi clears the threshold.
    """
    inputs = _inputs()
    bar_per_period = inputs["record"]["candidate"].get("deflated_sharpe_bar_per_period")
    assert bar_per_period is not None, (
        "the record carries no per-session bar, so a reader cannot see the basis the bar was "
        "inverted in")
    assert inputs["bar_gate"] is not None
    assert inputs["bar_gate"] / math.sqrt(TRADING_DAYS) == pytest.approx(bar_per_period,
                                                                        rel=1e-12)

    clears_bar = inputs["sharpe_annualised"] >= inputs["bar_gate"]
    clears_gate = inputs["phi_gate"] >= THRESHOLD
    assert clears_bar == clears_gate, (
        "the bar and the Phi disagree about the same book: Sharpe %r vs bar %r says %s, while "
        "Phi %r says %s. One of the two is quoted in a basis the other is not."
        % (inputs["sharpe_annualised"], inputs["bar_gate"], clears_bar,
           inputs["phi_gate"], clears_gate))


# ===================================================================== the bypass cannot recur


def test_the_module_holds_no_direct_signalterm_deflated_import():
    """The structural guard: the bypass is removed at its SOURCE, not merely at its call site.

    A wiring fix in a shared adapter cannot reach a call site that imports the statistic directly,
    so the IMPORT must be absent from this module. The pattern matches an import statement, not the
    provenance STRING the record carries (``sources.statistics`` names where the statistic comes
    from, which is a label, not a call site).
    """
    source_path = xs.__file__
    with open(source_path, encoding="utf-8") as handle:
        source = handle.read()
    offenders = [line.strip() for line in source.splitlines()
                 if re.search(r"(from|import)\s+signalterm\.backtest\.metrics\.deflated\b", line)]
    assert not offenders, (
        "%s still imports signalterm's deflated Sharpe directly, so a call site there can bypass "
        "the deflator's declared-basis contract again: %s" % (source_path, offenders))
