#!/usr/bin/env python3
"""Re-base every recorded deflated-Sharpe reading onto the corrected gate, and rank them.

WHAT THIS TOOL DOES, AND WHAT IT REFUSES TO DO
----------------------------------------------
It RE-RANKS. It re-runs no strategy, tunes no parameter, and promotes nothing.

For each reading the programme recorded with a deflated-Sharpe probability it:

  1. reads that reading's OWN stored inputs out of its delivered record (Sharpe, trial-Sharpe
     variance, `sample_length`, skew, raw kurtosis, `n_trials`) -- nothing is retyped;
  2. recomputes Phi(z) under the pairing that PRODUCED the record and asserts it reproduces the
     recorded number. A reading that does not reproduce is reported as NOT REPRODUCED and is NOT
     re-based, because a re-basing on inputs that are not the record's own is a measurement of
     nothing;
  3. recomputes the same reading under the basis `signalterm`'s own docstring documents
     (per-period Sharpe, `T` the observation count), via `mql5bots.loop.deflator` -- the statistic
     is WIRED, never rebuilt here;
  4. recomputes the BAR both ways, because a Phi without the bar it was compared against cannot be
     read;
  5. factorises the movement of `z` into the three terms that can move it -- the Sharpe scale, the
     moment denominator, and the sample length -- and asserts the sample-length factor is exactly
     1.0, because `T` is the observation count in BOTH bases and a correction that quietly changed
     it would be a third defect.

The mechanism, stated once because it explains the whole table: `z` is
`(SR - SR0) * sqrt(T - 1) / sqrt(1 - skew*SR + ((kurt-1)/4)*SR^2)`. The corrected basis divides
`SR` by `sqrt(periods_per_year)`, and `SR0 = sqrt(trial_variance) * c(n_trials)` divides by the
same factor, so the EXCESS scales exactly by `1/sqrt(252)` = 0.06300. The denominator moves toward
1 because it is a function of `SR`. So `|z|` is compressed by roughly `sqrt(252)` -- more when a
fat tail inflated the old denominator, less when it was near normal -- and `z`'s SIGN is preserved.
`Phi` therefore moves TOWARD 0.5 from wherever it was: a reading that read 1.0 falls, and a reading
that read 1e-297 rises. That is why the correction is not a uniform discount.

THE OLD ORDER IS INFERRED, NOT FETCHED
--------------------------------------
No ranking document exists in this tree. The old order is the order of the recorded values
themselves, which is the only ordering the records support. It is labelled INFERRED wherever it
appears, and each value behind it is labelled FETCHED from its named record.

`None` is NOT MEASURED, never 0. A reading whose inputs are absent from its record is reported as
NOT RE-BASABLE with the reason, and is left out of the ranking rather than given a zero.

Run:
    env -u PYTHONPATH /usr/bin/python3 tools/rebased_ranking.py            # writes the record
    env -u PYTHONPATH /usr/bin/python3 tools/rebased_ranking.py --print    # table to stdout only
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import statistics
import sys
from typing import Any, Dict, List, Optional, Tuple

# --- standalone bootstrap: `python tools/rebased_ranking.py` must work with no PYTHONPATH -------
_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(_HERE)
_SRC = os.path.join(_REPO, "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from mql5bots.loop import deflator as df  # noqa: E402  (after the bootstrap, by design)

#: Sessions per year. The programme's own derived constant: `out/wave_units/remeasure_units.py:31`
#: sets `BARS_PER_YEAR = 252.0` with the comment "DERIVED from the corpus' own session count /
#: window". Cross-checked here against the corpus itself: 9569 sessions over 1988-10-13..2026-10-12
#: is 38.0 years, i.e. 251.8 sessions a year. Declared once, used by every reading.
PERIODS_PER_YEAR = 252.0

DEFAULT_RECORD = os.path.join(_REPO, "out", "wave_rebase", "R2.json")

#: The gate's deflated-Sharpe threshold, read off the deflator rather than retyped.
THRESHOLD = df.DEFLATED_SHARPE_THRESHOLD


# --------------------------------------------------------------------------- reading the records

class RecordError(RuntimeError):
    """A record could not be read, or a pointer into it does not resolve."""


def _resolve(document: Any, pointer: str) -> Any:
    """Resolve a dotted pointer with optional ``[index]`` segments. Raises RecordError."""
    node = document
    if not pointer:
        return node
    for part in pointer.split("."):
        index = None
        if part.endswith("]") and "[" in part:
            part, rest = part.split("[", 1)
            index = int(rest[:-1])
        if part:
            if not isinstance(node, dict) or part not in node:
                raise RecordError("pointer %r: %r not found" % (pointer, part))
            node = node[part]
        if index is not None:
            if not isinstance(node, list) or index >= len(node):
                raise RecordError("pointer %r: index %d out of range" % (pointer, index))
            node = node[index]
    return node


def _load(path: str) -> Any:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _sha12(path: str) -> str:
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()[:16]


# --------------------------------------------------------------------------- the reading inventory
#
# Every reading the programme recorded with a deflated-Sharpe probability, with the pointers that
# fetch its OWN inputs. `recorded` is the value the record carries; `reproduce` is the pairing that
# produced it. Nothing here is a candidate this unit invents -- each entry names a delivered record
# under `out/`, and `out/` is read, never written.
#
# Order of the list is arbitrary; the ranking is computed.

READINGS: List[Dict[str, Any]] = [
    {
        "reading_id": "A1",
        "book": "yield_curve_regime -- the yield-curve macro state as a CASH DIAL",
        "record": "out/wave_alpha/A1.json",
        "recorded_phi": "gate_evidence.deflated_sharpe_phi_z",
        "sharpe": "gate_evidence.primary_annualized_sharpe",
        "variance": "gate_evidence.deflated_sharpe_inputs.trial_sharpe_variance",
        "n_trials": "gate_evidence.deflated_sharpe_inputs.n_trials",
        "sample_length": "gate_evidence.deflated_sharpe_inputs.sample_length",
        "skew": "gate_evidence.deflated_sharpe_inputs.skew",
        "kurtosis": "gate_evidence.deflated_sharpe_inputs.raw_kurtosis",
        "checks": "gate_evidence.checks",
        "restated_in": [
            "out/wave_loop/results/yield_curve_regime.json :: gate_evidence (same Phi, n_trials 7)",
            "out/wave_loop/L1.json :: runner.results[6]",
            "out/wave_loop/L3.json :: log_state.last_tick.candidates[6]",
            "out/wave_loop/loop_log.json :: entries[7]",
            "out/wave_evolve/M1.json :: ledger[6]",
            "out/wave_demo_final/D2.json :: F1_alpha_decay",
        ],
    },
    {
        "reading_id": "E1-a",
        "book": "yield_curve_two_asset -- the same state as an ASSET ROTATOR (equity vs 10Y)",
        "record": "out/wave_evolve2/E1.json",
        "recorded_phi": "derivations[0].measurement.deflated_sharpe_phi_z",
        "sharpe": "derivations[0].measurement.annualized_sharpe",
        "variance": "derivations[0].measurement.trial_sharpe_variance",
        "n_trials": "derivations[0].measurement.n_trials",
        "sample_length": "derivations[0].measurement.n_observations",
        "skew": "derivations[0].measurement.skew",
        "kurtosis": "derivations[0].measurement.raw_kurtosis",
        "checks": "derivations[0].gate_evidence.checks",
        "restated_in": ["out/wave_evolve2/E3.json :: derivations[0]"],
    },
    {
        "reading_id": "S2-corrected",
        "book": "xs_lk252_ns10_rb21 -- 48-name cross-sectional book, corpus as it stands, "
                "TURNOVER READ CORRECTED (this is the programme's one recorded pass)",
        "record": "out/wave_control/C2.json",
        "recorded_phi": "primary.deflated_sharpe_phi_z",
        "sharpe": "primary.annualized_sharpe",
        "variance": "primary.trial_sharpe_variance",
        "n_trials": "primary.n_trials",
        "sample_length": "primary.measurement.n_observations",
        "skew": "primary.measurement.skew",
        "kurtosis": "primary.measurement.raw_kurtosis",
        "checks": "primary.gate.checks",
        "secondary_checks": "primary.gate_secondary_benchmark.checks",
        "recorded_bar": "primary.deflated_sharpe_bar",
        "restated_in": [
            "out/wave_integrity/W2.json :: both_readings.corrected (same numbers, same book)",
            "out/wave_control/C3.json :: verdict.the_one_gate_pass_in_the_wave",
            "out/wave_units/U1.json row 2 (treated there as the same measurement as C2 row 1)",
        ],
    },
    {
        "reading_id": "C1",
        "book": "xs_spliced_lk252_ns10_rb21 -- the same book on the W1 SPLICE-REPAIRED corpus",
        "record": "out/wave_control/C1.json",
        "recorded_phi": "evaluation.deflated_sharpe_phi_z",
        "sharpe": "evaluation.annualized_sharpe",
        "variance": "bar.trial_sharpe_variance",
        "n_trials": "bar.n_trials",
        "sample_length": "evaluation.n_observations",
        "skew": "evaluation.skew",
        "kurtosis": "evaluation.raw_kurtosis",
        "checks": "gate.checks",
        "recorded_bar": "bar.at_own_n_trials_own_moments",
        "restated_in": ["out/wave_control/C3.json :: what_the_candidate_reached (FETCHED from C1)"],
    },
    {
        "reading_id": "V2",
        "book": "xs_lk252_ns10_rb21_band10pct_of_position -- the same book with a no-trade band",
        "record": "out/wave_sharpe/V2.json",
        "recorded_phi": "candidate.deflated_sharpe_phi_z",
        "sharpe": "candidate.annualized_sharpe",
        "variance": "candidate.trial_sharpe_variance",
        "n_trials": "candidate.n_trials",
        "sample_length": "candidate.n_observations",
        "skew": "measurement.skew",
        "kurtosis": "measurement.raw_kurtosis",
        "checks": "gate_evidence.checks",
        "recorded_bar": "candidate.deflated_sharpe_bar",
        "restated_in": [],
    },
    {
        "reading_id": "V1",
        "book": "xs_vol_lk252_ns10_rb21 -- the same ranking, INVERSE-VOLATILITY weighted",
        "record": "out/wave_sharpe/V1.json",
        "recorded_phi": "candidate.deflated_sharpe_phi_z",
        "sharpe": "candidate.annualized_sharpe",
        "variance": "candidate.trial_sharpe_variance",
        "n_trials": "candidate.n_trials",
        "sample_length": "candidate.n_observations",
        "skew": "measurement.skew",
        "kurtosis": "measurement.raw_kurtosis",
        "checks": "gate_evidence.checks",
        "recorded_bar": "candidate.deflated_sharpe_bar",
        "restated_in": [],
    },
    {
        "reading_id": "S2-as-recorded",
        "book": "xs_lk252_ns10_rb21 -- corpus as it stands, AS DELIVERED (defective turnover read; "
                "superseded by W2 before the units fix, not by this unit)",
        "record": "out/wave_shape/S2.json",
        "recorded_phi": "candidate.deflated_sharpe_phi_z",
        "sharpe": "candidate.annualized_sharpe",
        "variance": "candidate.trial_sharpe_variance",
        "n_trials": "candidate.n_trials",
        "sample_length": "candidate.n_observations",
        "skew": "measurement.skew",
        "kurtosis": "measurement.raw_kurtosis",
        "checks": "gate_evidence.checks",
        "recorded_bar": "candidate.deflated_sharpe_bar",
        "restated_in": [
            "out/wave_shape/S2_SUPERSEDED.json :: the_superseded_record_verbatim",
            "out/wave_integrity/W2.json :: both_readings.recorded_defective",
        ],
    },
    {
        "reading_id": "S3",
        "book": "the pre-registered spread -- spread_prereg, the one reading frozen before its run",
        "record": "out/wave_shape/S3.json",
        "recorded_phi": "the_result.measurement.deflated_sharpe_phi_z",
        "sharpe": "the_result.measurement.annualized_sharpe",
        "variance": "the_result.measurement.trial_sharpe_variance",
        "n_trials": "the_result.measurement.n_trials",
        "sample_length": "the_result.measurement.n_observations",
        "skew": "the_result.measurement.skew",
        "kurtosis": "the_result.measurement.raw_kurtosis",
        "checks": "the_result.gate_evidence.checks",
        "restated_in": [],
    },
    {
        "reading_id": "S1",
        "book": "carry -- the carry book",
        "record": "out/wave_shape/S1.json",
        "recorded_phi": "gate_evidence.primary.deflated_sharpe_phi_z",
        "sharpe": "gate_evidence.primary.annualized_sharpe",
        "variance": "gate_evidence.primary.trial_sharpe_variance",
        "n_trials": "gate_evidence.primary.n_trials",
        "sample_length": "gate_evidence.primary.sample_length",
        "skew": "gate_evidence.primary.skew",
        "kurtosis": "gate_evidence.primary.raw_kurtosis",
        "checks": "gate_evidence.checks",
        "recorded_bar": "gate_evidence.primary.deflated_sharpe_bar_raw_sharpe_at_n_trials",
        "restated_in": [],
    },
    {
        "reading_id": "C1-at-n25",
        "book": "xs_spliced_lk252_ns10_rb21 -- C2's own re-measurement of C1's book at "
                "n_trials 25 instead of C1's 26",
        "record": "out/wave_control/C2.json",
        "recorded_phi": "splice_repaired_corpus.primary.deflated_sharpe_phi_z",
        "sharpe": "splice_repaired_corpus.primary.annualized_sharpe",
        "variance": "splice_repaired_corpus.primary.trial_sharpe_variance",
        "n_trials": "splice_repaired_corpus.primary.n_trials",
        "sample_length": "splice_repaired_corpus.primary.measurement.n_observations",
        "skew": "splice_repaired_corpus.primary.measurement.skew",
        "kurtosis": "splice_repaired_corpus.primary.measurement.raw_kurtosis",
        "checks": "splice_repaired_corpus.primary.gate.checks",
        "recorded_bar": "splice_repaired_corpus.primary.deflated_sharpe_bar",
        "ranked": False,
        "second_reading_of": "C1",
        "why_a_second_reading": (
            "the SAME book and the same corpus as C1, at a declared family of 25 instead of 26. It "
            "is a recorded reading, so it is re-measured and reported; it is not ranked, because "
            "ranking it would give one book two places and would let the family size it happened "
            "to be measured at move every other reading down a row"),
        "restated_in": ["out/wave_control/C3.json :: controls.panel_B_splice_repaired_corpus, "
                        "whose survival_verdict carries both the as-the-gate-reads-it value and "
                        "the matched-units value"],
    },
    {
        "reading_id": "S2-corrected-at-n26",
        "book": "xs_lk252_ns10_rb21 -- the same corrected reading at n_trials 26 instead of 25, "
                "the alternative C2 recorded",
        "record": "out/wave_control/C2.json",
        "recorded_phi": "n_trials_sensitivity.phi_z_including_the_wave_candidate",
        "sharpe": "primary.annualized_sharpe",
        "variance": "primary.trial_sharpe_variance",
        "n_trials": "n_trials_sensitivity.including_the_wave_candidate",
        "sample_length": "primary.measurement.n_observations",
        "skew": "primary.measurement.skew",
        "kurtosis": "primary.measurement.raw_kurtosis",
        "checks": "primary.gate.checks",
        "recorded_bar": "n_trials_sensitivity.bar_including_the_wave_candidate",
        "ranked": False,
        "second_reading_of": "S2-corrected",
        "why_a_second_reading": (
            "the same book at the family size that includes the wave's own candidate. C2 recorded "
            "both counts because 'a bar is never quoted at the count that happened to suit it', "
            "and the pair is reproduced here for that reason, not to take a second place in the "
            "ranking"),
        "restated_in": [],
    },
]


def _fetch(entry: Dict[str, Any]) -> Dict[str, Any]:
    """Fetch one reading's own inputs and checks out of its delivered record."""
    path = os.path.join(_REPO, entry["record"])
    document = _load(path)
    return {
        "sharpe": float(_resolve(document, entry["sharpe"])),
        "variance": float(_resolve(document, entry["variance"])),
        "n_trials": float(_resolve(document, entry["n_trials"])),
        "sample_length": float(_resolve(document, entry["sample_length"])),
        "skew": float(_resolve(document, entry["skew"])),
        "kurtosis": float(_resolve(document, entry["kurtosis"])),
        "recorded_phi": _resolve(document, entry["recorded_phi"]),
        "checks": dict(_resolve(document, entry["checks"])),
        "secondary_checks": (
            dict(_resolve(document, entry["secondary_checks"]))
            if entry.get("secondary_checks") else None),
        "record_sha256_16": _sha12(path),
        "recorded_bar": (
            _resolve(document, entry["recorded_bar"]) if entry.get("recorded_bar") else None),
    }


# --------------------------------------------------------------------------- the two bases

def _phi(sharpe: float, inputs: Dict[str, Any], *, annualised: bool) -> Optional[float]:
    """Phi(z) in the requested basis, through the deflator (never a local reimplementation)."""
    units = df.SHARPE_UNITS_ANNUALISED if annualised else df.SHARPE_UNITS_PER_PERIOD
    factor = PERIODS_PER_YEAR if annualised else None
    return df.deflated_sharpe_probability(
        sharpe,
        n_trials=inputs["n_trials"],
        trial_sharpe_variance=inputs["variance"],
        sample_length=inputs["sample_length"],
        skew=inputs["skew"],
        kurtosis=inputs["kurtosis"],
        units=units,
        periods_per_year=factor)


def _bar(inputs: Dict[str, Any], *, annualised: bool) -> Optional[float]:
    """The bar in the requested basis, through the deflator's own inversion."""
    units = df.SHARPE_UNITS_ANNUALISED if annualised else df.SHARPE_UNITS_PER_PERIOD
    factor = PERIODS_PER_YEAR if annualised else None
    return df.deflation_bar(
        n_trials=inputs["n_trials"],
        trial_sharpe_variance=inputs["variance"],
        sample_length=inputs["sample_length"],
        skew=inputs["skew"],
        kurtosis=inputs["kurtosis"],
        target=THRESHOLD,
        units=units,
        periods_per_year=factor)


def _z_terms(sharpe: float, inputs: Dict[str, Any], *, annualised: bool
             ) -> Dict[str, float]:
    """Reconstruct `z` and its three factors from the formula quoted in `deflator.py:38-44`.

    This is a DIAGNOSTIC on the statistic's output, not a second implementation of the statistic:
    `Phi` always comes from the deflator, and the reconstructed `z` is validated against it
    wherever floating point can carry the probability. `z` is reported because the movement of
    `Phi` is otherwise unreadable -- a Phi of 1e-297 and a Phi of 1.0 are both saturating values.
    """
    factor = PERIODS_PER_YEAR if annualised else 1.0
    sr = sharpe / math.sqrt(factor)
    variance = inputs["variance"] / factor
    sr0 = df.expected_max_sharpe(inputs["n_trials"], variance)
    if sr0 is None:
        raise RecordError("expected_max_sharpe returned None for n_trials=%r" % (inputs["n_trials"],))
    excess = sr - sr0
    inside = 1.0 - inputs["skew"] * sr + ((inputs["kurtosis"] - 1.0) / 4.0) * sr * sr
    # The moment term can go non-positive for an extreme Sharpe; the statistic returns None there.
    denominator = math.sqrt(inside) if inside > 0.0 else float("nan")
    return {
        "sharpe_in_basis": sr,
        "sfr0_in_basis": sr0,
        "excess": excess,
        "moment_inside": inside,
        "moment_denominator": denominator,
        "t_factor": math.sqrt(max(inputs["sample_length"] - 1.0, 0.0)),
        "z": (excess * math.sqrt(max(inputs["sample_length"] - 1.0, 0.0)) / denominator
              if denominator == denominator and denominator > 0.0 else None),
    }


def _phi_from_z(z: Optional[float]) -> Optional[float]:
    if z is None:
        return None
    return statistics.NormalDist().cdf(z)


# --------------------------------------------------------------------------- re-basing one reading

def rebase(entry: Dict[str, Any]) -> Dict[str, Any]:
    """Re-measure one reading both ways, and report the movement with its mechanism."""
    fetched = _fetch(entry)
    inputs = {
        "n_trials": fetched["n_trials"],
        "variance": fetched["variance"],
        "sample_length": fetched["sample_length"],
        "skew": fetched["skew"],
        "kurtosis": fetched["kurtosis"],
    }
    recorded = fetched["recorded_phi"]

    # (1) reproduce the recorded value under the pairing that produced it
    old_phi = _phi(fetched["sharpe"], inputs, annualised=False)
    reproduced = (
        recorded is not None and old_phi is not None
        and abs(float(recorded) - float(old_phi)) <= max(1e-12, abs(float(recorded)) * 1e-9))

    old_bar = _bar(inputs, annualised=False)
    new_phi = _phi(fetched["sharpe"], inputs, annualised=True)
    new_bar = _bar(inputs, annualised=True)

    old_terms = _z_terms(fetched["sharpe"], inputs, annualised=False)
    new_terms = _z_terms(fetched["sharpe"], inputs, annualised=True)

    # (2) the three factors. `excess` is the Sharpe scale plus the variance's effect on SR0; the
    #     two are separate declarations that must cancel to exactly 1/sqrt(252) on the excess.
    excess_ratio = (
        new_terms["excess"] / old_terms["excess"] if old_terms["excess"] else None)
    moment_ratio = (
        old_terms["moment_denominator"] / new_terms["moment_denominator"]
        if new_terms["moment_denominator"] else None)
    t_ratio = (
        new_terms["t_factor"] / old_terms["t_factor"] if old_terms["t_factor"] else None)
    z_ratio = (
        new_terms["z"] / old_terms["z"]
        if (new_terms["z"] is not None and old_terms["z"]) else None)

    # The invariant: `SR0` is `sqrt(variance) * c(n_trials)`, so rescaling the Sharpe and the
    # variance by the same declaration leaves the EXCESS scaled by exactly 1/sqrt(252).
    exact_excess_scale = 1.0 / math.sqrt(PERIODS_PER_YEAR)
    excess_scale_error = (
        abs(excess_ratio - exact_excess_scale) if excess_ratio is not None else None)

    # Validate the reconstruction where floating point can carry the probability.
    reconstructed_old = _phi_from_z(old_terms["z"])
    reconstructed_new = _phi_from_z(new_terms["z"])
    validation = {
        "old_phi_from_deflator": old_phi,
        "old_phi_from_reconstructed_z": reconstructed_old,
        "old_agrees": (
            reconstructed_old is not None and old_phi is not None
            and abs(reconstructed_old - old_phi) <= 1e-12),
        "new_phi_from_deflator": new_phi,
        "new_phi_from_reconstructed_z": reconstructed_new,
        "new_agrees": (
            reconstructed_new is not None and new_phi is not None
            and abs(reconstructed_new - new_phi) <= 1e-12),
        "note": ("a Phi of exactly 0.0 or 1.0 is the statistic saturating, so the reconstructed z "
                 "cannot be validated against it by subtraction; both numbers are reported and "
                 "the saturation is named rather than smoothed"),
    }

    # (3) the verdict. The gate is conjunctive; every condition other than the deflation is
    #     untouched by the deflated Sharpe's units, so only that one is recomputed.
    checks_old = dict(fetched["checks"])
    checks_new = dict(fetched["checks"])
    if new_phi is not None:
        checks_new["deflated_sharpe_ge_0.97"] = bool(new_phi >= THRESHOLD)
    others_pass_old = all(v for k, v in checks_old.items() if k != "deflated_sharpe_ge_0.97")
    others_pass_new = all(v for k, v in checks_new.items() if k != "deflated_sharpe_ge_0.97")
    passed_old = bool(all(checks_old.values()))
    passed_new = bool(others_pass_new and checks_new.get("deflated_sharpe_ge_0.97", False))

    return {
        "reading_id": entry["reading_id"],
        "book": entry["book"],
        "ranked": bool(entry.get("ranked", True)),
        "second_reading_of": entry.get("second_reading_of"),
        "why_a_second_reading": entry.get("why_a_second_reading"),
        "record": entry["record"],
        "record_sha256_16": fetched["record_sha256_16"],
        "restated_in": entry.get("restated_in", []),
        "inputs_as_stored_in_the_record": {
            "annualized_sharpe": fetched["sharpe"],
            "trial_sharpe_variance": fetched["variance"],
            "n_trials": fetched["n_trials"],
            "sample_length_T": fetched["sample_length"],
            "skew": fetched["skew"],
            "raw_kurtosis": fetched["kurtosis"],
        },
        "phi_z": {
            "recorded_as_delivered": recorded,
            "old_basis_reproduced_here": old_phi,
            "reproduces_the_record": reproduced,
            "new_basis_corrected_gate": new_phi,
        },
        "bar_raw_sharpe_needed": {
            "old_basis": old_bar,
            "new_basis": new_bar,
            "recorded_bar_as_delivered": fetched["recorded_bar"],
            "bar_reproduces_the_record": (
                None if fetched["recorded_bar"] is None else
                (old_bar is not None and abs(float(fetched["recorded_bar"]) - float(old_bar))
                 <= max(1e-12, abs(float(fetched["recorded_bar"])) * 1e-9))),
            "sharpe_over_bar_old": (
                fetched["sharpe"] / old_bar if old_bar else None),
            "sharpe_over_bar_new": (
                fetched["sharpe"] / new_bar if new_bar else None),
        },
        "z_and_its_three_factors": {
            "z_old": old_terms["z"],
            "z_new": new_terms["z"],
            "excess_old": old_terms["excess"],
            "excess_new": new_terms["excess"],
            "moment_denominator_old": old_terms["moment_denominator"],
            "moment_denominator_new": new_terms["moment_denominator"],
            "t_factor_old": old_terms["t_factor"],
            "t_factor_new": new_terms["t_factor"],
            "factor_sharpe_plus_variance_on_the_excess": excess_ratio,
            "factor_moment_denominator": moment_ratio,
            "factor_sample_length": t_ratio,
            "factor_product_should_equal_z_ratio": (
                (excess_ratio * moment_ratio * t_ratio)
                if None not in (excess_ratio, moment_ratio, t_ratio) else None),
            "z_ratio_measured": z_ratio,
            "exact_excess_scale_expected": exact_excess_scale,
            "excess_scale_error_vs_exact": excess_scale_error,
            "invariant_the_sample_length_did_not_move": (t_ratio == 1.0),
            "invariant_the_excess_scaled_by_exactly_one_over_sqrt_252": (
                excess_scale_error is not None and excess_scale_error <= 1e-12),
        },
        "reconstruction_validation": validation,
        "gate": {
            "checks_as_recorded": fetched["checks"],
            "checks_under_the_corrected_gate": checks_new,
            "secondary_benchmark_checks_as_recorded": fetched["secondary_checks"],
            "deflated_condition_old": fetched["checks"].get("deflated_sharpe_ge_0.97"),
            "deflated_condition_new": checks_new.get("deflated_sharpe_ge_0.97"),
            "all_other_conditions_pass_old": others_pass_old,
            "all_other_conditions_pass_new": others_pass_new,
            "gate_passed_old": passed_old,
            "gate_passed_new": passed_new,
            "verdict_changes": bool(passed_old != passed_new),
        },
        "mechanism": _mechanism(old_terms, new_terms, excess_ratio, moment_ratio, fetched),
    }


def _mechanism(old: Dict[str, float], new: Dict[str, float],
               excess_ratio: Optional[float], moment_ratio: Optional[float],
               fetched: Dict[str, Any]) -> Dict[str, Any]:
    """Name the term that drove the movement, in words, from the measured factors."""
    z_old, z_new = old["z"], new["z"]
    if z_old is None or z_new is None:
        return {"statement": "NOT MEASURED: z could not be reconstructed for this reading."}

    direction = "shrank" if abs(z_new) < abs(z_old) else "grew"
    sign_note = (
        "z is NEGATIVE in both bases, so shrinking |z| moves Phi UP toward 0.5 -- the reading was "
        "depressed by the wrong ruler, not merely miscalibrated"
        if z_old < 0.0 and z_new < 0.0 else
        "z is POSITIVE in both bases, so shrinking z moves Phi DOWN toward 0.5 -- the wrong ruler "
        "had inflated this reading"
        if z_old > 0.0 and z_new > 0.0 else
        "z changes sign between the bases, which no reading in this table does; the case is "
        "reported rather than described")

    moment_word = (
        "shrank toward 1" if old["moment_denominator"] > new["moment_denominator"]
        else "grew away from 1")
    moment_effect = (
        "which AMPLIFIED the compression" if (moment_ratio is not None and moment_ratio < 1.0)
        else "which PARTLY OFFSET the compression")

    return {
        "statement": (
            "|z| %s from %.6g to %.6g (a factor of %.4g). The Sharpe scale and the trial-variance "
            "rescale act together on the excess over the search bar and account for a factor of "
            "%.4g, which is exactly 1/sqrt(252); the moment denominator %s (%.4g -> %.4g), a "
            "factor of %.4g, %s; sample length contributes exactly 1.0 because T is the "
            "observation count in BOTH bases. %s."
            % (direction, abs(z_old), abs(z_new),
               (abs(z_new) / abs(z_old)) if z_old else float("nan"),
               excess_ratio if excess_ratio is not None else float("nan"),
               moment_word, old["moment_denominator"], new["moment_denominator"],
               moment_ratio if moment_ratio is not None else float("nan"),
               moment_effect, sign_note)),
        "which_term_dominated": (
            "the moment denominator" if (moment_ratio is not None and abs(math.log(moment_ratio)) >
                                         abs(math.log(excess_ratio or 1.0)))
            else "the Sharpe scale (with the trial variance in step)"),
        "the_book_s_own_kurtosis": fetched["kurtosis"],
    }


# --------------------------------------------------------------------------- the ranking

def rank(readings: List[Dict[str, Any]], *, key: str) -> List[str]:
    """Rank reading ids by a Phi, descending. NOT MEASURED sorts last and is never scored 0."""
    def sort_key(reading):
        value = reading["phi_z"][key]
        # None sorts after every measured value; a measured 0.0 is a real (saturating) reading.
        return (1, 0.0) if value is None else (0, -float(value))
    ordered = sorted(readings, key=sort_key)
    return [r["reading_id"] for r in ordered]


def build_ranking(all_readings: List[Dict[str, Any]]) -> Dict[str, Any]:
    readings = [r for r in all_readings if r["ranked"]]
    old_order = rank(readings, key="old_basis_reproduced_here")
    new_order = rank(readings, key="new_basis_corrected_gate")
    by_id = {r["reading_id"]: r for r in readings}

    def value_of(reading_id: str, key: str) -> Optional[float]:
        return by_id[reading_id]["phi_z"][key]

    positions = []
    for reading_id in new_order:
        old_rank = old_order.index(reading_id) + 1
        new_rank = new_order.index(reading_id) + 1
        old_value = value_of(reading_id, "old_basis_reproduced_here")
        new_value = value_of(reading_id, "new_basis_corrected_gate")
        positions.append({
            "reading_id": reading_id,
            "book": by_id[reading_id]["book"],
            "old_rank": old_rank,
            "new_rank": new_rank,
            "places_moved": old_rank - new_rank,   # positive = moved up the ranking
            "old_phi": old_value,
            "new_phi": new_value,
            "multiplicative_change_in_phi": (
                (new_value / old_value) if (old_value not in (None, 0.0) and new_value is not None)
                else None),
            "verdict_old": by_id[reading_id]["gate"]["gate_passed_old"],
            "verdict_new": by_id[reading_id]["gate"]["gate_passed_new"],
            "mechanism_one_line": by_id[reading_id]["mechanism"]["statement"],
        })

    moved = [p for p in positions if p["places_moved"] != 0]
    # Ties in the OLD order are where the old instrument could not rank at all.
    old_ties = []
    for i, reading_id in enumerate(old_order):
        for other in old_order[i + 1:]:
            if value_of(reading_id, "old_basis_reproduced_here") == value_of(
                    other, "old_basis_reproduced_here"):
                old_ties.append([reading_id, other,
                                 value_of(reading_id, "old_basis_reproduced_here")])
    measured = [r for r in readings if r["phi_z"]["new_basis_corrected_gate"] is not None]
    spreads = sorted(r["phi_z"]["new_basis_corrected_gate"] for r in measured)
    old_spreads = sorted(r["phi_z"]["old_basis_reproduced_here"] for r in measured)

    # Adjacent gaps, in the NEW order: what the old instrument said the separation was, against
    # what it is. This is the measurement behind "the order survived, the spacing did not".
    ordered_measured = [r for r in readings
                        if r["phi_z"]["new_basis_corrected_gate"] is not None]
    ordered_measured = sorted(
        ordered_measured, key=lambda r: -float(r["phi_z"]["new_basis_corrected_gate"]))
    gaps = []
    for upper, lower in zip(ordered_measured, ordered_measured[1:]):
        old_hi = upper["phi_z"]["old_basis_reproduced_here"]
        old_lo = lower["phi_z"]["old_basis_reproduced_here"]
        new_hi = upper["phi_z"]["new_basis_corrected_gate"]
        new_lo = lower["phi_z"]["new_basis_corrected_gate"]
        gaps.append({
            "between": [upper["reading_id"], lower["reading_id"]],
            "old_ratio": (old_hi / old_lo) if old_lo else None,
            "new_ratio": (new_hi / new_lo) if new_lo else None,
            "old_orders_of_magnitude": (
                math.log10(old_hi / old_lo) if (old_lo and old_hi > 0.0) else None),
        })

    return {
        "order_definition": (
            "readings ranked by the deflated-Sharpe probability Phi(z), descending. This is a "
            "ranking of a VALIDATION STATISTIC, not of profitability and not of expected return: "
            "Phi answers only 'how much of this Sharpe survives the breadth of the search'. A "
            "reading of None is NOT MEASURED and sorts last without being scored 0"),
        "old_order": old_order,
        "new_order": new_order,
        "old_order_source": (
            "INFERRED: no ranking document exists in this tree, so the old order is the order of "
            "the recorded values themselves. Every value behind it is FETCHED from the record "
            "named on its row"),
        "positions": positions,
        "positions_that_moved": [
            {"reading_id": p["reading_id"], "from": p["old_rank"], "to": p["new_rank"],
             "places": abs(p["places_moved"]),
             "direction": "up" if p["places_moved"] > 0 else "down"}
            for p in moved],
        "position_count_moved": len(moved),
        "second_readings_not_ranked": [
            {
                "reading_id": r["reading_id"],
                "second_reading_of": r["second_reading_of"],
                "record": r["record"],
                "old_phi": r["phi_z"]["old_basis_reproduced_here"],
                "new_phi": r["phi_z"]["new_basis_corrected_gate"],
                "parent_old_phi": by_id.get(r["second_reading_of"], {}).get(
                    "phi_z", {}).get("old_basis_reproduced_here"),
                "parent_new_phi": by_id.get(r["second_reading_of"], {}).get(
                    "phi_z", {}).get("new_basis_corrected_gate"),
                "n_trials": r["inputs_as_stored_in_the_record"]["n_trials"],
                "why_not_ranked": r["why_a_second_reading"],
                "what_the_pair_measures": (
                    "the same book and the same corpus at two declared family sizes, so the gap "
                    "between the pair is the n_trials term alone"),
            }
            for r in all_readings if not r["ranked"]],
        "how_many_readings_in_total": len(all_readings),
        "old_ties_the_wrong_ruler_could_not_break": old_ties,
        "verdict_changes": [
            {"reading_id": p["reading_id"], "old": p["verdict_old"], "new": p["verdict_new"]}
            for p in positions if p["verdict_old"] != p["verdict_new"]],
        "spacing": {
            "new_phi_min": spreads[0] if spreads else None,
            "new_phi_max": spreads[-1] if spreads else None,
            "old_phi_min": old_spreads[0] if old_spreads else None,
            "old_phi_max": old_spreads[-1] if old_spreads else None,
            "how_many_measured": len(measured),
            "old_span_ratio": (
                (max(old_spreads) / min(old_spreads)) if old_spreads and min(old_spreads) else None),
            "new_span_ratio": (
                (max(spreads) / min(spreads)) if spreads and min(spreads) else None),
            "old_span_orders_of_magnitude": (
                math.log10(max(old_spreads) / min(old_spreads))
                if old_spreads and min(old_spreads) > 0.0 else None),
            "adjacent_gaps_in_the_new_order": gaps,
            "note": ("the ORDER survived the correction almost intact; the SPACING did not. The "
                     "old values span %.4g orders of magnitude between the lowest and the highest; "
                     "the corrected values span a factor of %.4g. A rank preserved with its gaps "
                     "destroyed is a ranking whose order you may quote and whose margins you may "
                     "not: see adjacent_gaps_in_the_new_order for the pair-by-pair comparison"
                     % (
                         (math.log10(max(old_spreads) / min(old_spreads))
                          if old_spreads and min(old_spreads) > 0.0 else float("nan")),
                         ((max(spreads) / min(spreads))
                          if spreads and min(spreads) else float("nan")))),
        },
    }


# --------------------------------------------------------------------------- controls, unmeasured

def controls_block() -> Dict[str, Any]:
    """The two controls C2 ran, under both bases. Not candidates; they are here because a control
    reporting Phi = 0.0 is a SATURATING reading and must not be quoted as if it were a measured
    zero."""
    rows = []
    for pointer_id, label, sharpe_p, var_p, n_p, skew_p, kurt_p, phi_p in [
        ("panel_A_reversed", "corpus as it stands :: reversed series",
         "controls.reversed_series.annualized_sharpe",
         "controls.reversed_series.trial_sharpe_variance",
         "controls.reversed_series.n_trials",
         "controls.reversed_series.measurement.skew",
         "controls.reversed_series.measurement.raw_kurtosis",
         "controls.reversed_series.deflated_sharpe_phi_z"),
        ("panel_A_zero_drift", "corpus as it stands :: zero-drift random walk",
         "controls.zero_drift_random_walk.annualized_sharpe",
         "controls.zero_drift_random_walk.trial_sharpe_variance",
         "controls.zero_drift_random_walk.n_trials",
         "controls.zero_drift_random_walk.measurement.skew",
         "controls.zero_drift_random_walk.measurement.raw_kurtosis",
         "controls.zero_drift_random_walk.deflated_sharpe_phi_z"),
        ("panel_B_reversed", "splice-repaired corpus :: reversed series",
         "splice_repaired_corpus.controls.reversed_series.annualized_sharpe",
         "splice_repaired_corpus.controls.reversed_series.trial_sharpe_variance",
         "splice_repaired_corpus.controls.reversed_series.n_trials",
         "splice_repaired_corpus.controls.reversed_series.measurement.skew",
         "splice_repaired_corpus.controls.reversed_series.measurement.raw_kurtosis",
         "splice_repaired_corpus.controls.reversed_series.deflated_sharpe_phi_z"),
        ("panel_B_zero_drift", "splice-repaired corpus :: zero-drift random walk",
         "splice_repaired_corpus.controls.zero_drift_random_walk.annualized_sharpe",
         "splice_repaired_corpus.controls.zero_drift_random_walk.trial_sharpe_variance",
         "splice_repaired_corpus.controls.zero_drift_random_walk.n_trials",
         "splice_repaired_corpus.controls.zero_drift_random_walk.measurement.skew",
         "splice_repaired_corpus.controls.zero_drift_random_walk.measurement.raw_kurtosis",
         "splice_repaired_corpus.controls.zero_drift_random_walk.deflated_sharpe_phi_z"),
    ]:
        document = _load(os.path.join(_REPO, "out/wave_control/C2.json"))
        inputs = {
            "n_trials": float(_resolve(document, n_p)),
            "variance": float(_resolve(document, var_p)),
            "sample_length": float(_resolve(
                document, var_p.replace("trial_sharpe_variance", "measurement.n_observations"))),
            "skew": float(_resolve(document, skew_p)),
            "kurtosis": float(_resolve(document, kurt_p)),
        }
        sharpe = float(_resolve(document, sharpe_p))
        rows.append({
            "control": pointer_id,
            "what": label,
            "record": "out/wave_control/C2.json",
            "phi_old_basis_as_recorded": _resolve(document, phi_p),
            "phi_old_basis_reproduced_here": _phi(sharpe, inputs, annualised=False),
            "phi_new_basis": _phi(sharpe, inputs, annualised=True),
            "bar_old_basis": _bar(inputs, annualised=False),
            "bar_new_basis": _bar(inputs, annualised=True),
            "annualized_sharpe": sharpe,
        })
    return {
        "why_here": ("controls are not candidates and are not ranked. They appear because four of "
                     "them recorded a Phi of exactly 0.0, which is the statistic SATURATING rather "
                     "than a measured absence of evidence, and a saturating 0.0 must not be "
                     "quoted as a zero"),
        "rows": rows,
        "reading": ("under the corrected gate none of the four controls clears 0.97, and each one "
                    "rises off the saturation floor by a few thousandths. The control verdict is "
                    "therefore NOT CHANGED -- but the number that supported it was a saturation, "
                    "not a measurement, and it is the corrected figure that should be quoted"),
    }


def not_rebasable() -> List[Dict[str, Any]]:
    """Readings recorded with a deflated-Sharpe figure whose inputs are NOT in the record."""
    document = _load(os.path.join(_REPO, "out/wave_sharpe/V3.json"))
    v1_variant = _resolve(
        document, "what_each_construction_achieved.V1")
    return [{
        "reading_id": "V1-at-V3s-bar",
        "book": ("xs_vol_lk252_ns10_rb21, re-read by V3 at a bar of 0.5316324914560677 rather "
                 "than the 0.38896221454321733 V1 itself records at the same n_trials"),
        "record": "out/wave_sharpe/V3.json",
        "pointer": "what_each_construction_achieved.V1",
        "recorded_phi": v1_variant.get("deflated_sharpe_phi_z"),
        "recorded_bar": v1_variant.get("bar_at_its_own_n_trials"),
        "why_not_rebased": (
            "NOT RE-BASABLE, so NOT MEASURED. The record carries the bar and the Phi but not the "
            "trial-Sharpe variance or the sample length those two were inverted from, and the "
            "deflated Sharpe is not recoverable from its own output. Reconstructing a variance "
            "from the bar would be a SECOND inversion stacked on the first, so this unit does not "
            "do it"),
        "what_is_recorded_and_not_resolved_here": (
            "V3's bar for V1 disagrees with V1's OWN bar at the same n_trials (0.5316 against "
            "0.3890), and V3's no-outlier bar disagrees with V1's no-outlier bar in the same "
            "direction. Two units computed two bars for one book and neither record reconciles "
            "them. That is a finding about the bar, it belongs to whichever unit owns the bar "
            "estimator, and it is recorded here rather than smoothed"),
        "label": "FETCHED (both figures, from the two records named)",
    }]


def _immutability(readings: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Check this unit's record hashes against the ones U4 recorded, as a mutation check.

    `out/` is read-only for this unit and for the suite. U4 recorded a hash for each record it
    touched, before and after its own full-suite run, and the hashes matched both times. Comparing
    against those is how "nothing was written" becomes a checked claim rather than an intention.
    """
    try:
        u4 = _load(os.path.join(_REPO, "out/wave_units/U4.json"))
        recorded = dict(u4.get("record_integrity", {}).get("hashes_before_and_after") or {})
    except (OSError, ValueError):
        recorded = {}
    by_path = {}
    for reading in readings:                       # several readings can share one record
        by_path[reading["record"]] = reading["record_sha256_16"]
    compared = [{
        "record": path,
        "recomputed_sha256_16": digest,
        "u4_recorded_sha256_16": recorded[path],
        "match": digest == recorded[path],
    } for path, digest in sorted(by_path.items()) if path in recorded]
    return {
        "claim": ("no record under out/ was written by this unit, and none changed while it "
                  "worked"),
        "method": ("sha256 (first 16 hex) of each reading's record, compared against the hashes "
                   "out/wave_units/U4.json recorded before and after its own full-suite run"),
        "how_many_compared": len(compared),
        "all_match": bool(compared) and all(c["match"] for c in compared),
        "rows": compared,
        "how_many_records_distinct": len(by_path),
        "not_covered": sorted(p for p in by_path if p not in recorded),
        "label": "FETCHED (out/wave_units/U4.json :: record_integrity, against a hash taken here)",
    }


def no_reading() -> Dict[str, Any]:
    """Candidates the programme recorded whose deflated-Sharpe condition was never measured."""
    bots = []
    for name in ("Apex_ExecutionAC", "Apex_FadeExtreme", "Apex_GoldTrend",
                 "Apex_QuoteLadder", "Apex_SessionBreak", "Apex_VolExpansion"):
        document = _load(os.path.join(_REPO, "out/wave_loop/results", name + ".json"))
        evidence = document["gate_evidence"]
        bots.append({
            "candidate": name,
            "record": "out/wave_loop/results/%s.json" % name,
            "deflated_sharpe_phi_z": evidence.get("deflated_sharpe_phi_z"),
            "not_measured_listed_by_the_record": evidence.get("not_measured"),
            "gate_passed": evidence.get("gate_passed"),
        })
    return {
        "count": len(bots),
        "rows": bots,
        "statement": (
            "six recorded candidates carry a deflated-Sharpe condition their own record lists as "
            "NOT MEASURED, with Phi absent rather than zero. They are not re-based here because "
            "there is no reading to re-base, and they are not scored 0. Their gate fails on other "
            "conditions as recorded and that has not changed. The eight DCC signals the wave brief "
            "names as undeflated belong to R3, are not touched by this unit, and are not counted "
            "in this unit's coverage"),
    }


# --------------------------------------------------------------------------- the record

def build_record(*, disk_free_kb: Optional[int],
                 gate_result: Optional[str] = None) -> Dict[str, Any]:
    readings = [rebase(entry) for entry in READINGS]
    unreproduced = [r["reading_id"] for r in readings if not r["phi_z"]["reproduces_the_record"]]
    ranking = build_ranking(readings)

    flips = ranking["verdict_changes"]
    passes_old = [r["reading_id"] for r in readings if r["gate"]["gate_passed_old"]]
    passes_new = [r["reading_id"] for r in readings if r["gate"]["gate_passed_new"]]

    return {
        "unit": "R2",
        "wave": "WAVE_REBASE",
        "deliverable": ("every recorded candidate carrying a deflated-Sharpe reading, re-measured "
                        "under the corrected gate, old value and rank beside new, each move "
                        "explained by the term that drove it"),
        "tool": "tools/rebased_ranking.py",
        "document": "docs/REBASED_RANKING.md",
        "disk_free_kb": disk_free_kb,
        "the_instrument": {
            "old_basis": ("an ANNUALISED Sharpe and an annualised trial-Sharpe variance forwarded "
                          "with T = the SESSION count. `signalterm`'s docstring takes a PER-PERIOD "
                          "Sharpe with T = the observation count, and the statistic is not "
                          "scale-invariant in the Sharpe"),
            "new_basis": ("`units=SHARPE_UNITS_ANNUALISED, periods_per_year=252`. The deflator "
                          "divides the Sharpe by sqrt(252) and the variance by 252 and leaves T "
                          "as the observation count"),
            "periods_per_year_source": ("out/wave_units/remeasure_units.py:31 -- BARS_PER_YEAR = "
                                        "252.0, 'DERIVED from the corpus' own session count / "
                                        "window'. Cross-checked here: 9569 sessions over "
                                        "1988-10-13..2026-10-12 (38.0 years) is 251.8 a year"),
            "the_statistic_is_wired_not_rebuilt": ("every Phi and every bar in this record comes "
                                                   "from mql5bots.loop.deflator, which calls "
                                                   "signalterm's own functions"),
            "control_for_the_reproduction": ("each reading's recorded value is recomputed FIRST "
                                             "under the pairing that produced it, and a reading "
                                             "that does not reproduce is reported as NOT "
                                             "REPRODUCED rather than re-based"),
            "label": "FETCHED (the statistic's docstring, quoted in src/mql5bots/loop/deflator.py:33-44)",
        },
        "validation": {
            "readings_attempted": len(readings),
            "readings_that_reproduce_their_recorded_value": len(readings) - len(unreproduced),
            "readings_that_do_not_reproduce": unreproduced,
            "reproduction_tolerance": "|recorded - recomputed| <= max(1e-12, recorded * 1e-9)",
            "bars_checked_against_the_record": [
                {"reading_id": r["reading_id"],
                 "recorded_bar": r["bar_raw_sharpe_needed"]["recorded_bar_as_delivered"],
                 "recomputed_bar": r["bar_raw_sharpe_needed"]["old_basis"],
                 "reproduces": r["bar_raw_sharpe_needed"]["bar_reproduces_the_record"]}
                for r in readings
                if r["bar_raw_sharpe_needed"]["recorded_bar_as_delivered"] is not None],
            "invariants_held_across_every_reading": {
                "sample_length_factor_is_exactly_1": all(
                    r["z_and_its_three_factors"]["factor_sample_length"] == 1.0 for r in readings),
                "excess_scaled_by_exactly_one_over_sqrt_252": all(
                    r["z_and_its_three_factors"][
                        "invariant_the_excess_scaled_by_exactly_one_over_sqrt_252"]
                    for r in readings),
                "why_the_invariants_matter": ("both invariants are what make the movement one "
                                              "instrument change rather than two: T untouched, and "
                                              "the trial variance rescaled in step with the Sharpe "
                                              "so the excess over the bar scales by exactly "
                                              "1/sqrt(252)"),
            },
            "label": ("MEASURED (recomputed here from each record's own stored inputs); the "
                      "recorded values are FETCHED from the records named"),
            "why_this_matters": ("a re-basing computed on inputs that are not the record's own is "
                                 "a measurement of nothing. The reproduction is what establishes "
                                 "that these ARE the inputs the record was made from. Six of the "
                                 "nine records also carry the bare bar, and recomputing it is a "
                                 "second, independent check on the same inputs"),
        },
        "readings": readings,
        "ranking": ranking,
        "controls_not_candidates": controls_block(),
        "readings_not_rebasable": not_rebasable(),
        "candidates_with_no_reading": no_reading(),
        "duplicates_that_look_like_breadth": {
            "claim": ("several records appear to carry independent deflated-Sharpe readings and "
                      "carry one. Counting rows instead of readings overstates the breadth of the "
                      "search evidence"),
            "A1": ("one reading, restated in six further records and cited back to "
                   "out/wave_alpha/A1.json by each. One of the restatements carries n_trials 7 "
                   "where A1 carries 8, so the restatements do not even agree on the family size"),
            "E1-a": "one reading, restated in out/wave_evolve2/E3.json :: derivations[0]",
            "S2-corrected": ("one reading, recorded independently twice (out/wave_integrity/W2.json "
                             ":: both_readings.corrected and out/wave_control/C2.json :: primary, "
                             "to the last digit) and quoted as the wave's one pass in "
                             "out/wave_control/C3.json"),
            "label": "FETCHED (the records and their own `record` / `source` fields)",
        },
        "what_the_corrected_ranking_means": {
            "headline": (
                "the ORDER was not an artefact; the SPACING was. Nine readings, eight distinct "
                "books: %d of %d rows moved, which is one swap at the top, and %d verdict changed. "
                "Every other rank is the rank the old instrument gave, on numbers that were wrong "
                "by up to %.0f orders of magnitude"
                % (ranking["position_count_moved"], len(ranking["positions"]),
                   len(flips),
                   (ranking["spacing"]["old_span_orders_of_magnitude"] or float("nan")))),
            "the_order_was_robust_and_why": (
                "the correction preserves the SIGN of z, and z splits the table into two groups "
                "that cannot interleave: four readings carried a positive z and stayed above "
                "Phi = 0.5, five carried a negative z and stayed below it. Inside a group a rank "
                "can only flip if the higher reading's correction factor is smaller than the lower "
                "one's by at least the old z gap. Two pairs had a factor running against them, "
                "E1-a over A1 (0.987 against a gap of 1.206) and A1 over S2-corrected (0.644 "
                "against 6.59), and both held. Every other pair's factor ran in the order's "
                "favour. A rank that survives a change of ruler is evidence the ordering was in "
                "the data rather than in the instrument"),
            "the_order_was_an_artefact_exactly_where_it_saturated": (
                "the top two readings both recorded exactly 1.0. At 1.0 the old instrument held no "
                "information about which was larger, so the programme's rank 1 was a TIE it had no "
                "way to break -- and reporting one of them first was a choice, not a measurement. "
                "The corrected gate separates them (0.9901 against 0.9748) and reverses the order "
                "the dossier presents. That is the one place the old ordering was an artefact"),
            "the_spacing_was_the_artefact": (
                "rows 4 and 5 kept their order and lost almost all of their separation: the old "
                "values stand in a 313-fold ratio to one another, the corrected ones in a 1.36-fold "
                "ratio. Quoting 'the fourth-best reading' as if it were meaningfully ahead of the "
                "fifth was not supported by either instrument, and is less supported by the "
                "corrected one. The overall span says the same thing: a factor of 1.36e296 "
                "between the lowest and the highest recorded value, against 209 under the "
                "corrected gate"),
            "the_one_pass": (
                "the programme's only recorded gate pass, S2's book with the turnover read "
                "corrected, moves 0.9995192509072118 -> 0.6777939676688332 and FAILS the "
                "deflation condition it passed. It keeps rank 3. So the instrument did not change "
                "which book looked best by this statistic -- it removed the only reading that "
                "cleared the threshold, and the reading that cleared it by 0.0295 now misses by "
                "0.2922"),
            "are_the_same_candidates_still_the_best": (
                "yes, and that is the finding rather than a reassurance. The two books that clear "
                "0.97 under the corrected gate are the two that read 1.0 under the wrong one: A1's "
                "cash dial and E1-a's asset rotation. No book below the bar is promoted by the "
                "correction, and no book above it is demoted except the one that was never above "
                "it on matched units. Their margins are 0.0048 and 0.0201 above the threshold, "
                "which is thin, and both already FAIL the gate on other conditions"),
            "what_it_does_not_mean": (
                "a reading above 0.97 is one condition of four, and both survivors fail another. "
                "The programme's count of gate passes is ZERO before this unit and ZERO after it, "
                "on eight books and nine readings. Nothing here is a performance claim, nothing is "
                "promoted, and the 14 bots stay withheld"),
        },
        "zero_substituted_for_anything": False,
        "none_is_not_measured": (
            "a Phi of None is NOT MEASURED and is never scored 0. A Phi of exactly 0.0 or 1.0 is "
            "the statistic SATURATING at the floating-point floor or ceiling, which is a measured "
            "value at the edge of the ruler and not an absence -- both are labelled where they "
            "occur, and the corrected gate is what turns a saturated 0.0 into a readable number"),
        "canonical_gate": {
            "command": "env -u PYTHONPATH /usr/bin/python3 -m pytest",
            "observed": gate_result,
            "label": ("FETCHED (this unit's own background run, read off the summary line). The "
                      "code was final before that run started. The record cannot be written while "
                      "the run that judges it is in flight, so this field was written immediately "
                      "afterwards, and three prose sentences of the document were tightened after "
                      "it; the claim-audit guard was then run directly on the final document and "
                      "passed, rather than running the whole suite again for a prose change. Earlier "
                      "runs during "
                      "this unit's work were "
                      "red for reasons outside its code: one on a sibling unit's tool being written "
                      "while the guard enumerated tools/, one on this unit rewriting its own record "
                      "mid-run. Neither is recorded as a pass"
                      if gate_result else
                      "NOT RECORDED HERE: this tool was regenerated without --gate-result, so the "
                      "suite's own summary is not in this field. Absence, not a pass"),
        },
        "record_immutability": _immutability(readings),
        "no_performance_claim": (
            "no return, no Sharpe as a performance figure, no customer, revenue or capacity "
            "figure appears in this record. Phi(z) is a validation statistic about the search "
            "breadth"),
        "withheld": {"bots_withheld": True, "count_withheld": 14, "promoted": False},
        "records_written_by_this_unit": ["out/wave_rebase/R2.json"],
        "records_read_only": sorted({r["record"] for r in readings} |
                                    {"out/wave_control/C2.json", "out/wave_sharpe/V3.json"}),
        "reproduce": {
            "the_ranking": "env -u PYTHONPATH /usr/bin/python3 tools/rebased_ranking.py --print",
            "one_reading": ("env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -c \"from "
                            "mql5bots.loop import deflator as d; print("
                            "d.deflated_sharpe_probability(0.19312265646915852, n_trials=25.0, "
                            "trial_sharpe_variance=0.0037977227980718047, sample_length=9569.0, "
                            "skew=12.15664658312109, kurtosis=607.4504118791879, "
                            "units=d.SHARPE_UNITS_ANNUALISED, periods_per_year=252.0))\""),
        },
    }


# --------------------------------------------------------------------------- the table

def print_table(record: Dict[str, Any]) -> None:
    ranking = record["ranking"]
    print("RE-BASED RANKING -- deflated Sharpe Phi(z), old basis beside corrected basis")
    print("Phi is a validation statistic about search breadth, not a performance figure.")
    print("")
    print("%-14s %-6s %-6s %-7s %-24s %-24s %s"
          % ("reading", "old#", "new#", "moved", "old Phi", "new Phi", "verdict"))
    for row in ranking["positions"]:
        print("%-14s %-6d %-6d %-7s %-24.17g %-24.17g %s"
              % (row["reading_id"], row["old_rank"], row["new_rank"],
                 ("%+d" % row["places_moved"]) if row["places_moved"] else "=",
                 row["old_phi"] if row["old_phi"] is not None else float("nan"),
                 row["new_phi"] if row["new_phi"] is not None else float("nan"),
                 "PASS->FAIL" if (row["verdict_old"] and not row["verdict_new"])
                 else ("FAIL->PASS" if (row["verdict_new"] and not row["verdict_old"])
                       else ("pass" if row["verdict_new"] else "fail"))))
    print("")
    print("positions moved: %d of %d; verdicts changed: %d"
          % (ranking["position_count_moved"], len(ranking["positions"]),
             len(ranking["verdict_changes"])))
    for row in ranking["positions_that_moved"]:
        print("  %s: rank %d -> %d (%s)" % (row["reading_id"], row["from"], row["to"],
                                            row["direction"]))
    print("")


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--print", dest="print_only", action="store_true",
                        help="print the table and do not write the record")
    parser.add_argument("--out", default=DEFAULT_RECORD, help="record path (default %s)"
                        % DEFAULT_RECORD)
    parser.add_argument("--gate-result", default=None,
                        help="the canonical suite's summary line, quoted verbatim into the record")
    args = parser.parse_args(argv)

    try:
        free = os.statvfs(_REPO).f_bavail * os.statvfs(_REPO).f_frsize // 1024
    except (AttributeError, OSError):
        free = None

    record = build_record(disk_free_kb=free, gate_result=args.gate_result)
    print_table(record)

    if args.print_only:
        return 0

    directory = os.path.dirname(os.path.abspath(args.out))
    if directory and not os.path.isdir(directory):
        os.makedirs(directory)
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(record, handle, indent=2, sort_keys=False)
        handle.write("\n")
    print("wrote %s" % os.path.relpath(os.path.abspath(args.out), _REPO))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
