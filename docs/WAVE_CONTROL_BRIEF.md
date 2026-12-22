# WAVE_CONTROL — the artefact-free re-test, with the controls that were never run

## Why this wave, in the measurements

The corrected engine **passes all four gate conditions on the full window**. It is not an alpha, for four measured reasons:

```
held_out_out_of_sample_annualized   -0.02198361040228547
held_out_walk_forward_efficiency    -0.36553874613783116
with the artefact:                  1.2459x the bar
without that one session:           0.90x the bar
secondary benchmark:                still fails
control:                            NOT RUN
```

**Two of those are now the whole question.** The pass **depends on a single +886% session**, and **no control has ever been run** — which `strategy-backtesting` calls the cheapest way to catch a manufactured pass, and which has already caught one in this programme (a gate said PASS on data where the zero-drift walk and the reversed series *also* passed).

## The bar arithmetic, which a previous wave got half right

Two different regimes, both measured, and the wave must state both:

| regime | what sets the bar | the ladder |
|---|---|---|
| **with the artefact** (kurtosis 605.7) | the **moments** | n=25 → **0.2598** measured / 0.2247 normal |
| **artefact-free** (kurtosis 7.37) | the **search size** | n=3 → 0.1069 · n=7 → 0.1619 · n=13 → 0.1945 · n=25 → **0.2247** |

**So both prior claims were true in their own regime**: with the artefact in, moments dominate (~+0.30); with it out, breadth dominates (**+0.0054/trial**, taking the normal-moments ladder from 0.107 to 0.225). The artefact-free Sharpe is **0.1284–0.1296** against a **~0.225** bar. **That is a fail, and this wave states it before the run rather than after.**

## The candidate

**One candidate, pre-registered, on the SPLICE-REPAIRED corpus.** W1 established that deleting a price row does not remove the artefact from an index-based return engine — it **relocates** it (35.65 → 35.81). **Splice repair is the convention that removes it.**

Declared before the run:
1. **The corpus** — splice-repaired, with the repair rule and the 9 flags stated.
2. **The held-out split** — declared rule, both halves reported separately, never averaged.
3. **Both benchmarks** — exposure-matched primary (cash), directional secondary (buy-and-hold). Both, always.
4. **The two controls** — see below.

## The controls are the point of this wave

**A gate pass is a hypothesis until a control falsifies it.** Two cheap ones, both computable from the same data:

| control | what it catches |
|---|---|
| **Zero-drift random walk** with the SAME realised volatility | a market-neutral or spread-capture rule must earn **nothing** there. If it profits, the profit is an artefact of the engine, not the market. |
| **The same series run backwards** — same timestamps, closes reversed | a rule that only wins forwards is a disguised directional bet on the sample's drift. |

**A control that also passes invalidates the primary result — it does not corroborate it.** That is the rule, and it is the reason this wave exists.

## Units

| id | deliverable |
|---|---|
| **C1** | **The artefact-free re-test.** One pre-registered candidate on the splice-repaired corpus: held-out split, both benchmarks, the full gate, and the bar at its own `n_trials`. TDD where code changes. |
| **C2** | **The controls.** The zero-drift random walk and the reversed series, run through the identical gate. Report whether the primary result survives them. |
| **C3** | **The verdict.** What the candidate reached, what bar it faced, whether the controls falsified it, and the honest disposition. |

## Iron rules

- **The split, the benchmarks and the control construction are declared BEFORE the run.** A choice made after seeing a result is the defect this programme exists to prevent.
- **A control that passes invalidates the primary result.** Do not report it as corroboration.
- **The retired candidates stay retired.** This is a NEW candidate with its own pre-registration and its own region — never a resurrection of S2 or V2.
- **A failed candidate is retired with its reason and its region eliminated.**
- **The gate is unchanged. No raw-return promotion.**
- **No unit writes "ensure", "guarantee", "absolute alpha", or any promise of a positive result.**
- **Label every claim FETCHED, INFERRED or UNVERIFIED.** Do not fabricate a refutation.
- **`None` = NOT MEASURED, never 0.** A missing year is MISSING.
- **The 14 bots stay withheld unless this candidate passes on held-out data AND survives both controls.**
- **No performance claim, no superlative, no customer/revenue/AUM/latency figure.**
- **Load the skills `strategy-backtesting` and `swarm-grounding` before starting.**
- Canonical gate: `env -u PYTHONPATH /usr/bin/python3 -m pytest` — **3050 passed, 11 skipped, 1 xfailed, 0 failed.** Keep it at 0 failed. Run it in the **background** (about 260 s).
- **Records under `out/` are now immutable against the suite** — a test may read them, never write them. Do not break that.
- **Disk ~2858 MB** — check `df -k /System/Volumes/Data` before writing.
- **Record path MANDATORY:** `out/wave_control/<ID>.json`.

## Owned paths

- C1: `src/mql5bots/shape/spliced_book.py`, `tests/test_spliced_book.py`, `out/wave_control/C1.json`
- C2: `src/mql5bots/shape/controls.py`, `tests/test_controls.py`, `out/wave_control/C2.json`
- C3: `docs/WAVE_CONTROL_VERDICT.md`, `out/wave_control/C3.json`
