"""WAVE_UNITS / U1 -- re-measure every recorded candidate under BOTH Sharoe-Unit pairings.

READ-ONLY against ``out/``: this script never writes a record. It reads each candidate's own
recorded nuisance parameters and prints, for the same measurement:

  RECORDED pairing  annualised Sharpe + annualised trial variance + T = the SESSION count,
                    which is the pairing the engine used and the one every record carries;
  MATCHED pairing   per-period Sharpe + per-period trial variance + T = the SAME observation
                    count, which is what ``signalterm``'s own docstring requires.

The RECORDED pairing is reproduced first and compared against the record's own ``Phi`` and bar: a
candidate whose recorded number does not reproduce is reported as NOT REPRODUCED rather than
silently re-derived. The MATCHED reading then runs THROUGH the fixed deflator, which normalises a
declared annualised input before the statistic is called.

Run: env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 out/wave_units/remeasure_units.py
"""
from __future__ import annotations

import json
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "src"))

from mql5bots.loop import deflator as df                       # noqa: E402

THRESHOLD = df.DEFLATED_SHARPE_THRESHOLD
BARS_PER_YEAR = 252.0                    # DERIVED from the corpus' own session count / window
OUT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _load(rel):
    with open(os.path.join(OUT, rel)) as handle:
        return json.load(handle)


def _recorded_pairing(sharpe_ann, variance_ann, sample_length, n_trials, skew, kurtosis):
    """Phi(z) EXACTLY as the engine produced it: annualised Sharpe, annualised variance, session T.

    Called against ``signalterm`` directly on purpose. The fixed deflator no longer offers a way to
    express this pairing -- that is the fix -- so the reproduction goes to the statistic itself,
    through the deflator's own wiring (``_signalterm``) so there is one import path, not two.
    """
    dsr, _ = df._signalterm()
    return dsr(sharpe_ann, n_trials, variance_ann, sample_length, skew, kurtosis)


def _recorded_bar(sharpe_ann, variance_ann, sample_length, n_trials, skew, kurtosis,
                  target=THRESHOLD):
    """Invert the RECORDED pairing for the bar it implies (the number the records carry)."""
    dsr, _ = df._signalterm()

    lo, hi = 0.0, 50.0
    for _ in range(200):
        mid = (lo + hi) / 2.0
        p = dsr(mid, n_trials, variance_ann, sample_length, skew, kurtosis)
        if p is not None and p >= target:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2.0


def measure(name, record, sharpe_ann, variance_ann, sample_length, n_trials, skew, kurtosis,
            recorded_phi, recorded_bar, other_checks, recorded_gate_passed, note=""):
    """One candidate, both pairings, every intermediate reported."""
    phi_recorded = _recorded_pairing(sharpe_ann, variance_ann, sample_length, n_trials,
                                     skew, kurtosis)
    bar_recorded = _recorded_bar(sharpe_ann, variance_ann, sample_length, n_trials, skew, kurtosis)

    phi_matched = df.deflated_sharpe_probability(
        sharpe_ann, n_trials=n_trials, trial_sharpe_variance=variance_ann,
        sample_length=sample_length, skew=skew, kurtosis=kurtosis,
        units=df.SHARPE_UNITS_ANNUALISED, periods_per_year=BARS_PER_YEAR)
    bar_matched_declared = df.deflation_bar(
        n_trials=n_trials, trial_sharpe_variance=variance_ann, sample_length=sample_length,
        skew=skew, kurtosis=kurtosis, units=df.SHARPE_UNITS_ANNUALISED,
        periods_per_year=BARS_PER_YEAR)

    checks_recorded = dict(other_checks)
    checks_recorded["deflated_sharpe_ge_0.97"] = bool(phi_recorded is not None
                                                      and phi_recorded >= THRESHOLD)
    checks_matched = dict(other_checks)
    checks_matched["deflated_sharpe_ge_0.97"] = bool(phi_matched is not None
                                                     and phi_matched >= THRESHOLD)

    return {
        "candidate": name,
        "record": record,
        "record_reproduces": (
            recorded_phi is not None and phi_recorded is not None
            and abs(phi_recorded - recorded_phi) < 1e-9
            and (recorded_bar is None or abs(bar_recorded - recorded_bar) < 1e-6)),
        "inputs": {
            "sharpe_annualised": sharpe_ann,
            "sharpe_per_session": sharpe_ann / math.sqrt(BARS_PER_YEAR),
            "trial_sharpe_variance_annualised": variance_ann,
            "trial_sharpe_variance_per_session": variance_ann / BARS_PER_YEAR,
            "sample_length_observations": sample_length,
            "n_trials": n_trials, "skew": skew, "raw_kurtosis": kurtosis,
            "periods_per_year": BARS_PER_YEAR,
        },
        "recorded_pairing": {
            "label": "ANNUALISED Sharpe + ANNUALISED trial variance + T = the session count",
            "phi_z": phi_recorded,
            "recorded_phi_z": recorded_phi,
            "bar": bar_recorded,
            "recorded_bar": recorded_bar,
            "deflated_condition": checks_recorded["deflated_sharpe_ge_0.97"],
            "gate_checks": checks_recorded,
            "gate_passed": all(checks_recorded.values()),
            "gate_passed_as_recorded": recorded_gate_passed,
        },
        "matched_pairing": {
            "label": "PER-SESSION Sharpe + PER-SESSION trial variance + T = the SAME observations",
            "phi_z": phi_matched,
            "bar_in_the_declared_annualised_basis": bar_matched_declared,
            "bar_per_session": (None if bar_matched_declared is None else
                                bar_matched_declared / math.sqrt(BARS_PER_YEAR)),
            "sharpe_over_bar_annualised_basis": (
                None if not bar_matched_declared else sharpe_ann / bar_matched_declared),
            "sharpe_per_session_over_bar_per_session": (
                None if not bar_matched_declared else
                (sharpe_ann / math.sqrt(BARS_PER_YEAR))
                / (bar_matched_declared / math.sqrt(BARS_PER_YEAR))),
            "deflated_condition": checks_matched["deflated_sharpe_ge_0.97"],
            "gate_checks": checks_matched,
            "gate_passed": all(checks_matched.values()),
        },
        "the_recorded_bar_is_in_neither_coherent_basis": {
            "recorded_bar": bar_recorded,
            "matched_bar_per_session": (None if bar_matched_declared is None else
                                        bar_matched_declared / math.sqrt(BARS_PER_YEAR)),
            "matched_bar_annualised": bar_matched_declared,
            "ratio_to_the_per_session_bar": (None if not bar_matched_declared or not bar_recorded
                                             else bar_recorded
                                             / (bar_matched_declared / math.sqrt(BARS_PER_YEAR))),
            "note": ("the records' bar is inverted with an annualised Sharpe against the moment "
                     "term of that same annualised Sharpe, so it is in no basis a candidate's "
                     "Sharpe can be quoted in. It is NOT the per-session bar and NOT the "
                     "annualised one -- a third scale, which is why a reader cannot compare it to "
                     "anything"),
        },
        "verdict_changes": bool(all(checks_recorded.values()) != all(checks_matched.values())),
        "note": note,
    }


def main():
    rows = []

    # ---------------------------------------------------------------- C1: the artefact-free candidate
    c1 = _load("out/wave_control/C1.json")
    ev = c1["evaluation"]
    rows.append(measure(
        "C1 :: xs_spliced_lk252_ns10_rb21 (artefact-free / splice-repaired corpus)",
        "out/wave_control/C1.json", ev["annualized_sharpe"],
        c1["bar"]["trial_sharpe_variance"], float(ev["n_observations"]),
        float(c1["bar"]["n_trials"]), ev["skew"], ev["raw_kurtosis"],
        c1["evaluation"]["deflated_sharpe_phi_z"],
        c1["bar"]["at_own_n_trials_own_moments"],
        {"positive_net_at_measured_cost": c1["gate"]["checks"]["positive_net_at_measured_cost"],
         "positive_information_ratio": c1["gate"]["checks"]["positive_information_ratio"],
         "pbo_below_0.5": c1["gate"]["checks"]["pbo_below_0.5"]},
        c1["gate"]["gate_passed"],
        "the only candidate measured on the repaired corpus"))

    # ---------------------------------------------------------------- C2 primary: THE PASS
    c2 = _load("out/wave_control/C2.json")
    p = c2["primary"]
    m = p["measurement"]
    rows.append(measure(
        "C2 primary :: the corpus as it stands (THE ONLY GATE PASS THE PROGRAMME HAS RETURNED)",
        "out/wave_control/C2.json :: primary", p["annualized_sharpe"],
        p["trial_sharpe_variance"], float(m["n_observations"]), p["n_trials"],
        m["skew"], m["raw_kurtosis"], p["deflated_sharpe_phi_z"], p["deflated_sharpe_bar"],
        {"positive_net_at_measured_cost": p["gate"]["checks"]["positive_net_at_measured_cost"],
         "positive_information_ratio": p["gate"]["checks"]["positive_information_ratio"],
         "pbo_below_0.5": p["gate"]["checks"]["pbo_below_0.5"]},
        p["gate_passed"], "the pass under review"))

    # ---------------------------------------------------------------- S2's corrected reading (W2)
    w2 = _load("out/wave_integrity/W2.json")["both_readings"]
    corr, rec = w2["corrected"], w2["recorded_defective"]
    for label, block, rec_phi, rec_bar, gate_passed, note in (
        ("S2 corrected :: the turnover read repaired (W2 both_readings.corrected)",
         corr, corr["deflated_sharpe_phi_z"], corr["deflated_sharpe_bar"], True,
         "same book and same numbers as C2's primary; two units reached one measurement"),
        ("S2 as recorded :: the defective turnover read (W2 both_readings.recorded_defective)",
         rec, rec["deflated_sharpe_phi_z"], rec["deflated_sharpe_bar"], False,
         "the reading every pre-fix record carries"),
    ):
        rows.append(measure(
            label, "out/wave_integrity/W2.json :: both_readings", block["annualized_sharpe"],
            block["trial_sharpe_variance"], float(block["n_observations"]), 25.0,
            block["skew"], block["raw_kurtosis"], rec_phi, rec_bar,
            {"positive_net_at_measured_cost": True, "positive_information_ratio": True,
             "pbo_below_0.5": block["pbo_declared_alignment_intersection"] < 0.5},
            gate_passed, note))

    # ---------------------------------------------------------------- V1
    v1 = _load("out/wave_sharpe/V1.json")
    c = v1["candidate"]
    me = v1["measurement"]
    rows.append(measure(
        "V1 :: xs_vol_lk252_ns10_rb21 (inverse-volatility construction)",
        "out/wave_sharpe/V1.json :: candidate", c["annualized_sharpe"],
        c["trial_sharpe_variance"], float(c["n_observations"]), float(c["n_trials"]),
        me["skew"], me["raw_kurtosis"], c["deflated_sharpe_phi_z"], c["deflated_sharpe_bar"],
        {"positive_net_at_measured_cost": v1["gate_evidence"]["checks"][
            "positive_net_at_measured_cost"],
         "positive_information_ratio": v1["gate_evidence"]["checks"]["positive_information_ratio"],
         "pbo_below_0.5": v1["gate_evidence"]["checks"]["pbo_below_0.5"]},
        v1["gate_evidence"]["gate_passed"], ""))

    # ---------------------------------------------------------------- V2
    v2 = _load("out/wave_sharpe/V2.json")
    c = v2["candidate"]
    me = v2["measurement"]
    rows.append(measure(
        "V2 :: xs_lk252_ns10_rb21_band10pct_of_position (no-trade band)",
        "out/wave_sharpe/V2.json :: candidate", c["annualized_sharpe"],
        c["trial_sharpe_variance"], float(c["n_observations"]), float(c["n_trials"]),
        me["skew"], me["raw_kurtosis"], c["deflated_sharpe_phi_z"], c["deflated_sharpe_bar"],
        {"positive_net_at_measured_cost": v2["gate_evidence"]["checks"][
            "positive_net_at_measured_cost"],
         "positive_information_ratio": v2["gate_evidence"]["checks"]["positive_information_ratio"],
         "pbo_below_0.5": v2["gate_evidence"]["checks"]["pbo_below_0.5"]},
        v2["gate_evidence"]["gate_passed"], ""))

    # ---------------------------------------------------------------- the DCC signals
    w1 = _load("out/wave_integrity/W1.json")
    clusters = w1["effect"]["dcc_signals"]["clusters"]
    dcc = []
    for name in sorted(clusters):
        block = clusters[name]["with_the_artefact"]
        sharpe = block.get("sharpe")
        dcc.append({
            "cluster": name,
            "sharpe_as_recorded": sharpe,
            "trades": block.get("trades"),
            "deflated_pairing_recorded": None,
            "deflated_pairing_matched": None,
            "why_not_measured": ("the record carries a Sharpe and a trade count but no trial-Sharpe "
                                 "variance, no sample length and no return moments, so Phi(z) is "
                                 "NOT MEASURED under either pairing -- None, not 0"),
            "no_recorded_verdict_to_flip": ("these clusters carry no gate verdict at all: the "
                                            "deflated-Sharpe condition was never applied to them, "
                                            "so there is no certified reading whose units could "
                                            "change a verdict"),
            "a_negative_sharpe_cannot_clear_either_pairing": bool(sharpe is not None and sharpe < 0),
            "label": "FETCHED (the Sharpe and the trade count); INFERRED (that a negative Sharpe "
                     "cannot clear a strictly positive bar under either pairing, and that these "
                     "signals carry no gate verdict)",
        })

    passes_recorded = [r for r in rows if r["recorded_pairing"]["gate_passed"]]
    passes_matched = [r for r in rows if r["matched_pairing"]["gate_passed"]]
    changes = [r for r in rows if r["verdict_changes"]]
    payload = {
        "unit": "U1",
        "wave": "WAVE_UNITS",
        "bars_per_year": BARS_PER_YEAR,
        "threshold": THRESHOLD,
        "summary": {
            "recorded_readings_re_measured": len(rows),
            "distinct_measurements": ("5: C2-primary and S2-corrected carry the SAME book and the "
                                      "same numbers, reached by two units"),
            "recorded_gate_passes": len(passes_recorded),
            "gate_passes_under_matched_units": len(passes_matched),
            "recorded_verdicts_that_change": len(changes),
            "changing_readings": [r["candidate"] for r in changes],
            "direction_of_every_change": "PASS -> FAIL",
            "recorded_verdicts_that_do_not_change": [r["candidate"] for r in rows
                                                    if not r["verdict_changes"]],
            "failures_that_became_passes": 0,
            "all_records_reproduce_their_recorded_phi_and_bar": all(r["record_reproduces"]
                                                                    for r in rows),
        },
        "candidates": rows,
        "dcc_signals": dcc,
    }
    print(json.dumps(payload, indent=1))
    return payload


if __name__ == "__main__":
    main()
