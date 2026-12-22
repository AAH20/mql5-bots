# WAVE_EVOLVE — failures as inputs, and the refusal to repeat one

## The design change this wave makes

**L2 retires a failed candidate. That is only half the job.** A retirement that is not *learned from* means the same failure can be re-purchased next week under a new name — which is exactly the p-hacking failure mode this programme exists to prevent, arriving by the back door.

**The owner's requirement, and it is the right one:** the loop must **keep improving and evolving, not abandon the failures, while ensuring it never repeats the same failure twice.**

Those are three separate properties and each needs its own mechanism:

| property | the mechanism |
|---|---|
| **do not abandon the failures** | a **failure ledger**: every failure kept with its cause, its parameters and its diagnosis. A failure is an asset, not a deletion. |
| **do not repeat the same failure** | a **repeat detector**: a new candidate whose cause class AND parameter region match a retired failure is **refused** unless it declares what changed. |
| **keep improving and evolving** | a **derivation requirement**: a candidate that addresses a failure must **cite it** and state what changed, so failures *generate* the next generation rather than just accumulating. |

## Why this is the honest form of "exponential evolution"

**The eliminated space grows monotonically.** Every failure permanently removes a region from the search. A loop that forgets its failures explores the same ground forever and reports the same disappointment under different names. A loop that remembers them **converges on what is left** — and what is left is the only place an edge could still be hiding.

**What this does NOT claim:** eliminating failures does not guarantee a winner. It guarantees the search stops paying twice for the same information. That is a real and measurable improvement, and it is not the same thing as alpha.

## The definition that has to be precise, or the detector is useless

**A repeat is (cause class, parameter region) — not the exact parameters.** A near-duplicate is the actual threat; an exact duplicate is trivial to catch. The detector must therefore define:

- **Cause class** — derived from the gate's own failing checks, not invented. The classes already exist in the records: information ratio insufficient, cost exceeds edge, turnover excessive, not measured, sample insufficient, no trade. Each maps to a specific check that failed.
- **Parameter region** — a declared neighbourhood, so `k=20` and `k=21` are the same region rather than two independent trials. The neighbourhood is **declared in advance**, because a region defined after seeing the result is how a repeat is smuggled through.

## Units

| id | deliverable |
|---|---|
| **M1** | **The failure ledger.** Every failure recorded with: the candidate id, the cause class derived from the gate's failing checks, the parameters, the diagnosis, and the record it came from. Seeded from the **real** failures already in `out/wave_alpha/A1.json`, `A2.json` and `out/wave_loop/results/` — not invented. TDD. |
| **M2** | **The repeat detector and the derivation requirement.** A candidate is refused when its cause class and parameter region match a retired failure, unless it carries a **declared change** stating what differs and why. A candidate that addresses a failure must cite it. Prove it: attempt a repeat and show the refusal; attempt a declared derivation and show it admitted. |
| **M3** | **The evolution report.** The lineage: which failures produced which candidates, which cause classes are exhausted, and what the elimination has actually removed from the search space. Include the honest statement of what this does not guarantee. |

## Iron rules

- **A failure is never deleted.** Retired means recorded and retained.
- **The cause class comes from the gate's own failing checks.** Do not invent a taxonomy the records do not support.
- **The parameter region is declared in advance**, never fitted after seeing the result.
- **A refused repeat is recorded as a refusal**, not silently dropped — the refusal is evidence the loop learned.
- **No promotion on a raw return. Ever.** The gate is unchanged.
- **`None` = NOT MEASURED, never 0.** A missing year is MISSING.
- **No performance claim, no superlative.** The 14 bots stay withheld.
- **No unit may write that eliminating failures produces alpha.** It produces convergence, which is different.
- Canonical gate: `env -u PYTHONPATH /usr/bin/python3 -m pytest` — **2544 passed, 11 skipped, 1 xfailed, 0 failed.** Keep it at 0 failed.
- Check `df -k /System/Volumes/Data` before writing anything large.
- **Record path MANDATORY:** `out/wave_evolve/<ID>.json`.

## Owned paths

- M1: `src/mql5bots/loop/failure_ledger.py`, `tests/test_failure_ledger.py`, `out/wave_evolve/M1.json`
- M2: `src/mql5bots/loop/repeat_detector.py`, `tests/test_repeat_detector.py`, `out/wave_evolve/M2.json`
- M3: `tools/evolution_report.py`, `docs/WAVE_EVOLVE_VERDICT.md`, `out/wave_evolve/M3.json`
