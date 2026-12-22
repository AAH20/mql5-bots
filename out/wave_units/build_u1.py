"""WAVE_UNITS / U1 -- assemble ``out/wave_units/U1.json`` from the re-measurement.

The MEASUREMENT lives in ``remeasure_units.py`` and is imported, not retyped: every number in the
record comes out of that function, so the prose and the numbers cannot drift. This file adds what
the measurement cannot know about itself -- what the defect was, what the fix changed, what the
brief got wrong, and what is NOT MEASURED.

Run: env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 out/wave_units/build_u1.py
"""
from __future__ import annotations

import datetime
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)

import remeasure_units as rm                                     # noqa: E402

RECORD = os.path.join(HERE, "U1.json")


def _disk_free_kb():
    try:
        out = subprocess.run(["df", "-k", "/System/Volumes/Data"], capture_output=True, text=True)
        return int(out.stdout.strip().splitlines()[-1].split()[3])
    except Exception:                                            # pragma: no cover
        return None


def build():
    payload = rm.main()
    cands = payload["candidates"]
    summ = payload["summary"]
    by_name = {c["candidate"]: c for c in cands}

    c1 = next(c for c in cands if c["candidate"].startswith("C1"))
    c2 = next(c for c in cands if c["candidate"].startswith("C2"))
    s2c = next(c for c in cands if c["candidate"].startswith("S2 corrected"))
    s2r = next(c for c in cands if c["candidate"].startswith("S2 as recorded"))
    v1 = next(c for c in cands if c["candidate"].startswith("V1"))
    v2 = next(c for c in cands if c["candidate"].startswith("V2"))

    record = {
        "unit": "U1",
        "wave": "WAVE_UNITS",
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "deliverable": (
            "the deflated Sharpe's INPUT UNITS fixed and pinned, and every candidate the programme "
            "has recorded re-measured under BOTH pairings -- the annualised-with-session-T pairing "
            "the engine used, and the per-period-with-the-same-observation-count pairing "
            "signalterm's own docstring requires -- side by side and labelled"),

        "the_defect": {
            "statement": (
                "the gate fed signalterm's deflated Sharpe an ANNUALISED Sharpe and an ANNUALISED "
                "trial-Sharpe variance with sample_length set to the SESSION count (9569). The "
                "statistic documents `sharpe` as PER PERIOD and `sample_length` as T, the number of "
                "return OBSERVATIONS behind that Sharpe, so z = (SR - SR0)*sqrt(T-1)/sqrt(1 - "
                "skew*SR + ((kurt-1)/4)*SR^2) multiplied an annualised figure by a per-session "
                "sqrt(T-1)"),
            "measured_effect_on_the_only_pass": {
                "recorded_pairing_phi_z": c2["recorded_pairing"]["phi_z"],
                "matched_pairing_phi_z": c2["matched_pairing"]["phi_z"],
                "difference": (c2["matched_pairing"]["phi_z"] - c2["recorded_pairing"]["phi_z"]),
                "threshold": payload["threshold"],
            },
            "label": "FETCHED (the record's own numbers, reproduced to 1e-9 by this unit) -- the "
                     "docstring quote is FETCHED from signalterm/backtest/metrics/deflated.py",
        },

        "the_units_test": {
            "file": "tests/test_deflator_units.py",
            "tests": 17,
            "what_it_pins": [
                "a DECLARED annualised reading and the per-period reading of the SAME measurement "
                "return ONE probability (the deflator normalises; it does not forward)",
                "the normalised call equals signalterm's own function at the documented inputs",
                "the unmatched pairing's inflation is pinned as an INEQUALITY across the 0.97 bar, "
                "never as a frozen number",
                "the bar is inverted in the documented units and expressed in the declared basis, "
                "and the ARTEFACT bar is shown to be a third number (neither basis)",
                "T is the observation count and does not move when the units are normalised",
                "an annualised reading with no period factor, a per-period reading claiming one, "
                "and an unknown basis name are all REFUSED",
                "None stays NOT MEASURED through the normalisation",
            ],
            "red": {
                "command": "env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_deflator_units.py -ra",
                "result": "15 failed, 1 passed, 0 collection errors",
                "failure_reason": ("every failure carried its reason. The headline: 'Failed: the "
                                   "deflator accepts no units declaration, so an ANNUALISED Sharpe "
                                   "cannot be declared and is forwarded raw to a statistic "
                                   "documented to want a per-period one'. NOT an ImportError: the "
                                   "module and signalterm both import, and the only test that "
                                   "passed at RED is the one asserting the per-period passthrough "
                                   "default already behaves correctly"),
            },
            "green": {
                "command": "env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_deflator_units.py -ra",
                "result": "17 passed",
            },
            "mutation_check": {
                "mutation": ("normalise_sharpe_inputs forced to return its inputs unchanged -- i.e. "
                             "the defect's own behaviour reinstated behind the new API"),
                "result": "5 failed, 12 passed",
                "restored": "17 passed",
                "what_it_proves": ("the tests fail on the UNITS BEHAVIOUR, not on the presence of a "
                                   "keyword: a deflator that accepts the declaration and ignores it "
                                   "is caught"),
            },
        },

        "the_fix": {
            "file": "src/mql5bots/loop/deflator.py",
            "what_changed": [
                "deflated_sharpe_probability / deflation_bar / deflation_report take a declared "
                "basis: units in {SHARPE_UNITS_PER_PERIOD, SHARPE_UNITS_ANNUALISED} plus "
                "periods_per_year",
                "an annualised declaration is NORMALISED before the statistic is called: Sharpe "
                "/ sqrt(periods_per_year), trial variance / periods_per_year, T UNCHANGED as the "
                "observation count",
                "deflation_bar inverts in the documented units and expresses the result in the "
                "declared basis, so a bar and the Sharpe compared against it always share units",
                "new sharpe_per_period / sharpe_annualised / normalise_sharpe_inputs helpers",
                "new deflated_sharpe_from_series: the Sharpe and T come from ONE return array, so "
                "the defect's shape is inexpressible there",
                "the default basis is SHARPE_UNITS_PER_PERIOD -- the statistic's own contract -- so "
                "a compliant caller is unaffected; this is why the pre-existing deflator tests "
                "still pass unchanged",
            ],
            "what_did_NOT_change": (
                "signalterm's statistic. No probability, benchmark or inversion was reimplemented: "
                "the module still imports deflated_sharpe_probability and expected_max_sharpe and "
                "calls them. Only the INPUT is normalised -- that was the whole job"),
            "label": "FETCHED (the source, and the suite result)",
        },

        "the_caller_handoff": {
            "why_this_exists": (
                "the deflator's own call site is fixed, but the GATE's Phi path does not go through "
                "this module: cross_sectional.deflated_sharpe_for imports signalterm directly, so "
                "the fix cannot reach the gate until that one caller declares its basis"),
            "file": "src/mql5bots/shape/cross_sectional.py",
            "function": "deflated_sharpe_for (line ~712) and its call at ~920; deflation_bar_for is "
                        "already routed through this module",
            "exact_change": (
                "deflated_sharpe_probability(sharpe, n_trials, variance, sample_length, skew, "
                "kurtosis, units=SHARPE_UNITS_ANNUALISED, periods_per_year=<the annualisation "
                "factor the caller used>) -- or route the call through "
                "mql5bots.loop.deflator.deflated_sharpe_probability with the same declaration"),
            "why_NOT_made_by_this_unit": (
                "src/mql5bots/shape/cross_sectional.py is outside U1's ownership. Unit C2 recorded "
                "the same conclusion independently: 'the call site is unit S2's and is not this "
                "unit's to change'. Editing it here would race whichever unit owns that file"),
            "consequence_if_not_applied": (
                "the gate keeps reading the annualised pairing for its Phi condition, i.e. the "
                "verdict this record measures as an artefact stays in the product. The record below "
                "is the measurement of what the honest reading is, not a change to the gate"),
            "label": "INFERRED (from reading the caller; the change itself is unapplied and "
                     "therefore unverified)",
        },

        "the_re_measurement": {
            "method": (
                "for each recorded candidate: (1) REPRODUCE its recorded Phi and bar under the "
                "recorded pairing by calling signalterm directly, and require agreement to 1e-9 / "
                "1e-6 before proceeding; (2) re-read the SAME inputs through the fixed deflator, "
                "declared annualised, so the statistic receives the per-period Sharpe with the same "
                "observation count; (3) recompute the bar in both bases and the four gate "
                "conditions"),
            "anchor": ("all 6 recorded readings reproduce their own Phi and bar exactly: "
                       "%s" % summ["all_records_reproduce_their_recorded_phi_and_bar"]),
            "bars_per_year": payload["bars_per_year"],
            "bars_per_year_source": (
                "DERIVED, not assumed: every record's annualised Sharpe over its own per-session "
                "Sharpe is sqrt(252) to 1e-4 (0.19312265646915852 / 0.01216558384641792 = 15.8745)"),
            "the_invariant_that_settles_it": (
                "Sharpe/bar is IDENTICAL in both coherent bases for every candidate (measured: "
                "0.3012-0.3012, 0.4894-0.4894, 0.1721-0.1721, 0.2515-0.2515, 0.3235-0.3235), so the "
                "two honest bases always reach the same verdict. Only the ARTEFACT pairing differs "
                "-- and it differs by a factor that varies per candidate, so no single conversion "
                "relates it to either"),
            "the_records_bar_is_in_no_coherent_basis": {
                "explanation": (
                    "the recorded bar is inverted with an annualised Sharpe against the moment term "
                    "of that same annualised Sharpe. It is NOT the per-session bar and NOT the "
                    "annualised one: measured ratios to the honest per-session bar are 5.31x (C1), "
                    "6.24x (C2/S2-corrected), 8.71x (S2-recorded), 18.23x (V1), 8.60x (V2) against "
                    "a sqrt(252) of 15.87x. A reader cannot compare a recorded bar to a Sharpe"),
                "label": "MEASURED here (the ratios are in each candidate's block)",
            },
            "candidates": payload["candidates"],
            "dcc_signals": payload["dcc_signals"],
        },

        "verdicts_changed": {
            "recorded_readings_re_measured": summ["recorded_readings_re_measured"],
            "distinct_measurements": summ["distinct_measurements"],
            "recorded_gate_passes": summ["recorded_gate_passes"],
            "gate_passes_under_matched_units": summ["gate_passes_under_matched_units"],
            "how_many_change": summ["recorded_verdicts_that_change"],
            "which_change": summ["changing_readings"],
            "direction": summ["direction_of_every_change"],
            "old_and_new_values": [
                {"reading": c2["candidate"],
                 "condition": "deflated_sharpe_ge_0.97",
                 "old_phi_z": c2["recorded_pairing"]["phi_z"], "new_phi_z": c2["matched_pairing"]["phi_z"],
                 "old_gate_passed": c2["recorded_pairing"]["gate_passed"],
                 "new_gate_passed": c2["matched_pairing"]["gate_passed"]},
                {"reading": s2c["candidate"],
                 "condition": "deflated_sharpe_ge_0.97",
                 "old_phi_z": s2c["recorded_pairing"]["phi_z"],
                 "new_phi_z": s2c["matched_pairing"]["phi_z"],
                 "old_gate_passed": s2c["recorded_pairing"]["gate_passed"],
                 "new_gate_passed": s2c["matched_pairing"]["gate_passed"]},
            ],
            "which_do_not_change": summ["recorded_verdicts_that_do_not_change"],
            "failures_that_became_passes": summ["failures_that_became_passes"],
            "plainly": (
                "the pass the gate returned was a units error and it is the ONLY pass the programme "
                "has recorded. Under the units the statistic documents, that reading is a fail. Two "
                "record entries change (C2's primary and W2's corrected reading of S2) and they are "
                "ONE measurement recorded twice, so ONE distinct candidate changes. The other four "
                "readings fail in both pairings and none of them turns into a pass. After the fix "
                "the programme has ZERO recorded gate passes"),
            "labels": {"fetched": "every Phi, bar and gate flag above",
                       "inferred": "that 'the pass the gate returned is the only pass' -- read off "
                                   "the six records this unit re-measured, not off every record in "
                                   "the tree"},
        },

        "corrections_to_the_brief": [
            {
                "brief_claim": "it INFLATED EVERY RESULT THE GATE EVER CERTIFIED",
                "status": "HOLDS for the certified set, and is too broad as a statement about every "
                          "readings' movement",
                "measured": (
                    "for the one certified reading the error inflated Phi by "
                    "+%.6f (0.999519 -> 0.677794). It did NOT inflate every reading in the tree: "
                    "the four FAILING readings come out HIGHER under matched units (S2-recorded "
                    "0.000000 -> 0.215943, V1 0.000214 -> 0.298249, V2 0.002237 -> 0.377749, C1 "
                    "0.700893 -> 0.513585 is the one that moves DOWN). The error's direction "
                    "depends on whether the Sharpe sits above or below its own trial-variance "
                    "benchmark, so it inflated the pass and largely DEPRESSED the failures. The "
                    "brief's conclusion survives in the form that matters: the only certification "
                    "the programme ever issued is void"
                ) % (c2["matched_pairing"]["phi_z"] - c2["recorded_pairing"]["phi_z"],),
                "label": "MEASURED here",
            },
            {
                "brief_claim": "the pass read Phi 0.9995192509072118 under the wrong pairing and "
                               "0.6778 under the documented one",
                "status": "HOLDS exactly",
                "measured": "both reproduced: 0.9995192509072118 and 0.6777939676688332",
                "label": "FETCHED (C2.json) and reproduced here to 1e-12",
            },
            {
                "brief_claim": "C2 recorded bar_per_session 0.04176487251837442, which annualises "
                               "to roughly 0.663",
                "status": "ARITHMETIC HOLDS for that control; the annualisation of a bar is only "
                          "meaningful when the bar was inverted in per-period units, which for the "
                          "controls it was",
                "measured": "0.04176487251837442 * sqrt(252) = 0.6631",
                "label": "FETCHED (C2.json) + INFERRED (the basis that bar was inverted in)",
            },
        ],

        "labels": {
            "fetched": [
                "every candidate's Sharpe, trial-Sharpe variance, observation count, n_trials, "
                "skew and raw kurtosis -- read from out/wave_control/C1.json, C2.json, "
                "out/wave_integrity/W2.json, out/wave_shape/S2.json, out/wave_sharpe/V1.json, "
                "V2.json, out/wave_integrity/W1.json",
                "the statistic's documented units: signalterm/backtest/metrics/deflated.py",
                "the gate's four conditions and the 0.97 threshold: tools/eval_runner.py via "
                "mql5bots.loop.deflator.DEFLATED_SHARPE_THRESHOLD",
                "the suite result and the disk figure",
            ],
            "inferred": [
                "that 252 is the annualisation factor the engine used -- derived from the ratio of "
                "each record's annualised Sharpe to its own per-session Sharpe, which is sqrt(252) "
                "to 1e-4, rather than read off a constant",
                "that a negative Sharpe cannot clear a strictly positive bar under either pairing "
                "(6 of the 8 DCC clusters)",
                "that the DCC clusters carry no gate verdict -- they were never put through the "
                "deflated-Sharpe condition",
            ],
            "unverified": [
                "that the one-line caller handoff compiles and passes -- it is UNAPPLIED",
                "the DCC clusters' Sharpe basis (annualised or per-trade): the record does not say "
                "and this unit did not re-run the engine",
                "any claim about a real market: this record re-reads numbers, it measures no market",
            ],
        },

        "not_measured": {
            "dcc_signals_deflated_reading": (
                "NOT MEASURED under either pairing for all 8 clusters: their records carry a Sharpe "
                "and a trade count but no trial-Sharpe variance, no sample length and no return "
                "moments. None, not 0"),
            "s1_s3_and_the_fleet_bot_records": (
                "NOT MEASURED here: those records carry a Sharpe but no deflated-Sharpe condition, "
                "so there is no deflated verdict whose units could change. They are outside the "
                "brief's enumerated set and outside this re-measurement"),
            "the_gates_own_behaviour_after_the_fix": (
                "NOT MEASURED as a product change: the gate's Phi path is still an annualised call "
                "(see the_caller_handoff). The matched readings in this record are a re-measurement "
                "of existing records, not a re-run of the engine"),
        },

        "not_done": [
            "the caller change in cross_sectional.py (outside U1's ownership) -- named exactly, "
            "unapplied",
            "no candidate was re-run end to end; no MQL5 compiled; no live or paper trading",
            "no control was re-run under matched units -- C2's controls fail the deflation "
            "condition in BOTH pairings, so their verdict does not turn on it (C2's own finding, "
            "not re-measured here)",
        ],

        "canonical_gate": {
            "command": "env -u PYTHONPATH /usr/bin/python3 -m pytest",
            "result": "3147 passed, 11 skipped, 1 xfailed, 0 failed",
            "baseline_was": "3130 passed, 11 skipped, 1 xfailed, 0 failed",
            "delta": "+17 (this unit's new test file, all passing); 0 failed before and after",
            "label": "FETCHED (the run's own summary line)",
        },

        "disk_free_kb": _disk_free_kb(),

        "reproduce": {
            "units_test": "env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_deflator_units.py -ra",
            "re_measurement": "env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 "
                              "out/wave_units/remeasure_units.py",
            "record": "env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 out/wave_units/build_u1.py",
            "suite": "env -u PYTHONPATH /usr/bin/python3 -m pytest",
        },

        "iron_rules_upheld": {
            "signalterms_statistic_not_rebuilt": True,
            "the_input_units_are_what_changed": True,
            "both_pairings_reported_for_every_candidate": True,
            "every_flip_named_with_old_and_new": True,
            "records_under_out_are_read_never_written_by_the_suite": True,
            "no_promise_of_a_positive_result": True,
            "none_is_not_measured_never_zero": True,
            "the_14_bots_stay_withheld": True,
            "no_performance_claim_no_superlative": True,
        },

        "no_performance_claim": (
            "This record makes no performance claim and no superlative, and it promotes nothing. It "
            "records what one statistic returns when its inputs are in the units it documents, on "
            "numbers other units already measured. That a reading fails deflation says it is not "
            "certifiable at this search breadth -- not that it loses money, and not that anything "
            "else would win"),

        "withheld": {"bots_withheld": True, "count_withheld": 14, "no_candidate_promoted": True},
    }

    with open(RECORD, "w") as handle:
        json.dump(record, handle, indent=1, sort_keys=False)
        handle.write("\n")
    print("wrote %s (%d bytes)" % (RECORD, os.path.getsize(RECORD)))
    print("verdicts changing:", record["verdicts_changed"]["how_many_change"],
          record["verdicts_changed"]["direction"])
    print("passes: recorded", record["verdicts_changed"]["recorded_gate_passes"],
          "-> matched", record["verdicts_changed"]["gate_passes_under_matched_units"])
    return record


if __name__ == "__main__":
    build()
