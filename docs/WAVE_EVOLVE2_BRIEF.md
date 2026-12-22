# WAVE_EVOLVE2 — the first real evolution cycle, driven by the recorded failures

## The word this wave does not use

**"Ensure absolute alpha" is not a deliverable and no unit may write it.** A mechanism that ensures a positive result cannot detect a real one. What this wave does instead is the thing the loop was built for and has not yet done: **derive candidates FROM the recorded failures, and let the gate decide.**

The ledger now says what is wrong. That is the input. The output is either a candidate that passes on held-out data, or a larger eliminated region. Both are results.

## The failures are the specification

From `out/wave_evolve/M1.json`, six cause classes with the check behind each. Three of them **name the work**:

| cause class | candidates | what a derivation must address |
|---|---|---|
| **information ratio insufficient** | 7 | the strategy does not beat buy-and-hold on the identical window. A derivation must change **what is held**, not how fast it is traded. |
| **cost exceeds edge** | 5 | the gross edge per round trip is **below** the measured cost. A derivation must either **raise the edge per trade** or **cut the number of trades**. |
| **turnover excessive** | 3 | a specific turnover reduction is required (up to 97.8%). A derivation must **actually reach it**, not approximate it. |

**These are not suggestions. They are the reasons each candidate failed, and a derivation that does not address its cited cause is a re-parameterisation wearing a hypothesis.** The repeat detector will refuse it anyway — that is what it is for.

## What a legitimate derivation looks like

Every candidate must carry:

1. **A citation** — the exact failure id it addresses, from the ledger.
2. **A declared change** — what differs, in words, and **why that change addresses the cited cause**. A change that does not follow from the cause is refused by the detector.
3. **A declared parameter region** — set **before** evaluation, never fitted after.
4. **An evaluation under the unchanged gate.** Positive net at the measured cost, positive information ratio against buy-and-hold on the identical window, deflated Sharpe, PBO. No exceptions, no raw-return promotion.

## The specific derivations to attempt

| id | cites | the change to test |
|---|---|---|
| **E1-a** | `information_ratio_insufficient` (the yield curve) | the failure says the dial loses to holding. Test a derivation that changes **what is held** — the yield-curve state selecting between the risky asset and cash is what failed; test the state selecting **between two assets**, so the comparison to buy-and-hold is no longer the same shape. |
| **E1-b** | `cost_exceeds_edge` (FadeExtreme, SessionBreak) | the gross edge is below cost per round trip. Test a derivation that **cuts the trade count materially** — fewer, larger-horizon entries — and report whether the edge per round trip rises above the measured 22.185 bps. |
| **E1-c** | `turnover_excessive` (GoldTrend, VolExpansion, ExecutionAC) | each has a required reduction (97.8%, 90.4%, 95.9%). Test a derivation that **reaches the stated reduction** and report the resulting IR, not only the net. |

**A derivation that fails is retired with its reason and the region is eliminated.** That is the loop working.

## Units

| id | deliverable |
|---|---|
| **E1** | **The derivations.** The three families above, each registered through the loop with its citation and declared change, each evaluated under the gate. TDD where code changes; measurement where only the evaluation changes. |
| **E2** | **The packaged systems carry the evolution.** The verification instrument and the panels surface the loop: the failure ledger, the refusals, the lineage, and the eliminated regions. A governance product that cannot show its own evolution is missing the thing it sells. |
| **E3** | **Verdict.** Which derivations passed, which were refused by the detector and why, which were eliminated, and the honest statement of what the cycle produced. |

## Iron rules

- **No unit writes "ensure", "guarantee", "absolute alpha", or any promise of a positive result.**
- **A derivation cites a real failure id and states a change that follows from the cited cause.** No citation, no admission.
- **The parameter region is declared before evaluation.** Post-hoc regions are refused structurally.
- **The gate is unchanged.** No raw-return promotion.
- **A failed derivation is retired with its reason; the region is eliminated permanently.**
- **`None` = NOT MEASURED, never 0.** A missing year is MISSING.
- **The 14 bots stay withheld unless a derivation passes on held-out data.** If one does, name it, show the evidence, and do not overstate it.
- **No performance claim, no superlative, no customer/revenue/AUM/latency figure.**
- Canonical gate: `env -u PYTHONPATH /usr/bin/python3 -m pytest` — **2632 passed, 11 skipped, 1 xfailed, 0 failed.** Keep it at 0 failed.
- Check `df -k /System/Volumes/Data` before writing anything large.
- **Record path MANDATORY:** `out/wave_evolve2/<ID>.json`.

## Owned paths

- E1: `src/mql5bots/loop/derivations.py`, `tests/test_derivations.py`, `out/wave_evolve2/E1.json`
- E2: `tools/evolution_surface.py`, `tests/test_evolution_surface.py`, `docs/EVOLUTION_SURFACE.md`, `out/wave_evolve2/E2.json`
- E3: `docs/WAVE_EVOLVE2_VERDICT.md`, `out/wave_evolve2/E3.json`
