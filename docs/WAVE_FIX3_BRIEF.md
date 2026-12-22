# WAVE_FIX3 — the measured leads, and the instrument defects

Two waves have now measured all 14 bots. The verdict is stable: **they have no edge.** So this wave
does not re-open the question "can the entry be tuned?" — WAVE_FIX answered that, and the answer was no.
It does two things the previous waves *earned*:

1. **Acts on the measured leads** WAVE_FIX2 located — each unit's next defect is a number, not a guess.
2. **Repairs the INSTRUMENT**, because the waves found real defects in the gate, the harness and the
   protocol — and every future evaluation inherits them until they are fixed.

## The honest expectation

Fixing a defect removes a *reason* a bot could not win. It does not supply an edge, and two waves have
now shown that the FX fleet's realised book is negative **by construction, not by luck**. **Some bots
may improve; most will not become winners.** Report what each measures, whatever it is. A unit that
reports `improved-not-passing` or `still-losing` with its numbers behind it has done its job.

## Track A — the bots, each with a MEASURED lead

| Unit | The lead (from WAVE_FIX2's own record) |
|---|---|
| K1 `GoldTrend` | median holding **3 minutes**, **18 entries in one hour** — this is the *same churn class* G1 fixed in FadeExtreme, where the fix took same-hour stop-outs 2,599 → 0. 762 realised winners, payoff only 1.082. |
| K2 `VolExpansion` | the take-profit **multiplied turnover 85 → 475**, so cost kills it and the *unmodified* baseline is the least-bad variant. The exit needs to bank the win **without** 5.6× the turnover. |
| K3 `FadeExtreme` | realised **−421.21**, **3/6 positive years**, TEST gate **PASS** (+603.72, 2/2). Closest to viable in the fleet. Find the remaining defect. |
| K4 `SessionBreak` | fixed bot: **1,401 trades**, realised **−720.54**. The structural defect is gone; find what is left. |
| K5 `QuoteLadder` | re-measure on the **corrected** harness — the stop-fill phantom is fixed, so its previous number is not comparable. |

## Track B — the instrument (defects the waves found in MY work)

| Unit | The defect |
|---|---|
| M1 | **The gate lacks "beat the alternative".** A rule losing to buy-and-hold by **1150 pp** passes the literal 3-condition gate. Make beating the alternative a **decisive** condition, not a note beside the gate. |
| M2 | **`harness/evaluate.py::run_e2e` cannot score FX.** No contract multiplier, so EURUSD P&L is ~**100,000× too small**; the default flat `spread=0.30` produces the entire −8.8%. |
| M3 | **`harness/feature_separation._auc` is O(n_win·n_loss)** — 34.9 s for one call on 16,877 rows. |
| M4 | **The DEV and TEST windows are not the same series.** DEV prices carry `close = close_adj` (total return); TEST carries the raw close. Same rule scores −14.27% on a total-return view vs −11.50% raw. Align them, or state the basis in every record. |

## Track C — the gaps

| Unit | The gap |
|---|---|
| N1 | **7 per-unit reports were never written** (6 DCC + `QuoteLadder`). Write them from the records already on disk — the records are the evidence, the docs are the readable form. |
| N2 | **The verdict** — fan-in on K1–K5 and the M units. Re-derive every result by running the module; do not trust a summary. |

## Iron rules (all binding — unchanged from WAVE_FIX2)

- **No fabrication.** Every number needs a command behind it. `None` = NOT MEASURED, never `0`.
- **Do not tune.** No parameter search. Pre-registered, structurally-motivated changes only.
- **`fixed` requires BEATING a recorded baseline** (`record_baseline_test`). A gate pass without one is
  `passes-gate-unverified`.
- **A lever that improves the RAW return while worsening the NET or the INFORMATION RATIO is not an
  improvement.** Report return, IR and the gap to the alternative **together**.
- **The record path is MANDATORY:** `out/wave_fix3/<ID>.json`. A missing record FAILS the unit.
- **Run suites with `/usr/bin/python3`**, never bare `python`.
- **Serialize every MT5 tester run** behind `bash ~/knowledge/mt5-install/tester_lock.sh <cmd>`. A
  `Killed: 9` / `NO REPORT` year is an **OOM kill, not a result** — never read it as a losing year.
- **Do not weaken an anti-fabrication guard to make your own file pass.** If a guard is a false
  positive, rename your identifier and report the guard's breadth as a cross-module finding.
- **Compile every modified `.mq5`** and quote the log's `Result: N errors` line.

## Required disclosure

**No window in this programme is virgin.** Both DEV and TEST were read by earlier waves, and for C6/C8
the long/flat lever was chosen *on* the test window. The protocol is a **discipline**, not a claim of
uncontaminated out-of-sample data. State it plainly in every report.
