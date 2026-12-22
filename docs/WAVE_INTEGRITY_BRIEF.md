# WAVE_INTEGRITY — fix the two measured defects, then re-measure

## Why this wave exists

The last wave measured three things, and two of them are **defects rather than strategy questions**. A defect that has been measured is the cheapest thing in the programme to fix, and every number computed on top of one is a number computed on sand.

| # | the defect | the measurement |
|---|---|---|
| 1 | **A corpus price artefact** | `HUBB` on **1994-10-31** moves **1.1621681451797485 -> 11.458181381225586** (+885.9%), contributing **1.0345** of that session's return. Remove it and the equal-weight book's Sharpe falls **0.0815 -> 0.0002** and the inverse-vol book's **0.0852 -> −0.0830**. It also drives the book's **kurtosis to 605.7** and doubles the deflated-Sharpe bar (**0.2331 -> 0.5316**). |
| 2 | **A turnover read defect** | The engine reads `weights[i-1]` **before** the hold pass fills it, so every rebalance is charged a full gross-1.0 rebuild: `turnover_total` **456.0** (= 456 rebalances x gross 1.0) against a true traded notional of **178.8**. Cost drag **1.0116 (51.76%) -> 0.3966678 (20.30%)**. Corrected, S2 reads net **0.9870**, Sharpe **0.1931** — a gap of **1.35x**, not the **3.19x** the brief asserted. |

**And the finding that governs the rest:** the binding constraint is the **raw Sharpe of the signal itself**. V2's candidate reached **0.2332 at ZERO cost** against a **0.2598** bar. Cost is not the lever. Construction is not the lever. **Breadth is not the lever** (measured: **+0.0022 per trial** versus **+0.30** from the distribution's moments). So this wave fixes the defects and then asks the only question left.

## The corpus sweep must cover the DCC signals too

**The artefact sits in the corpus the 8 DCC signals are measured on.** A +886% single-session move in a 48-symbol panel is the kind of price that changes a backtest's sign, and the DCC layer's 30.69-year results were computed on that same data. **The sweep is not only for the cross-sectional book.**

## Rule: the cleaning rule is declared BEFORE the scan

This is the constraint that keeps the wave honest. A threshold chosen after seeing which prices it removes is the same defect as a parameter tuned after seeing the result.

1. **Declare the detection rule in writing, in the record, before the scan runs.** A single-session move beyond a stated multiple of the symbol's own trailing volatility, plus an absolute floor.
2. **Report every hit with its price pair, its date and its symbol** — including any the rule misses and a human eye catches. A rule that finds only the one artefact already known is a rule that was written for it.
3. **Do not silently drop.** A cleaned series is a **different series**; every re-measured number is reported **beside** its artefact-included value, both labelled, so a reader sees the size of the effect.
4. **A clean corpus is not a licence to re-search.** The candidates already retired stay retired. Re-measuring a retired candidate on cleaner data is **a new candidate** and enters the registry as one, with its own pre-registration and its own region.

## Units

| id | deliverable |
|---|---|
| **W1** | **The corpus integrity sweep.** Scan the 48-symbol DCC panel (and the FX/XAU series the 6 bots use) under a rule declared before the run. Report every hit, the rule's own misses, and the measured effect on S2's book and on the 8 DCC signals. TDD where code is written. |
| **W2** | **The turnover read defect.** Fix the engine's convention behind a **test that pins the correct one**, and re-measure S2 with both readings reported side by side. **Do not edit S2.json** — supersede it in place with a labelled record. |
| **W3** | **The re-measured verdict.** What changes when both defects are removed, what does not, and the honest statement of what the remaining constraint is. |

## Iron rules

- **The detection rule is declared before the scan.** A threshold chosen after seeing the hits is refused.
- **Both readings reported** — artefact-included and artefact-free — labelled, never one alone.
- **Never silently drop a price.** Name it, date it, and report the effect of removing it.
- **A retired candidate stays retired.** Re-measuring on cleaner data is a NEW pre-registered candidate, not a resurrection.
- **Do not edit a record that delivered results.** Supersede in place with the mechanism that made it wrong, explicitly labelled (`strategy-backtesting`: a labelled supersession is not a fabrication; an unmarked old claim left standing is).
- **No unit writes "ensure", "guarantee", "absolute alpha", or any promise of a positive result.**
- **The gate is unchanged. No raw-return promotion.**
- **Label every claim FETCHED, INFERRED or UNVERIFIED.** Do not fabricate a refutation — refute only on same-layer evidence.
- **`None` = NOT MEASURED, never 0.** A missing year is MISSING.
- **The 14 bots stay withheld unless a candidate passes on held-out data.**
- **No performance claim, no superlative, no customer/revenue/AUM/latency figure.**
- **Load the skills `strategy-backtesting` and `swarm-grounding` before starting.**
- Canonical gate: `env -u PYTHONPATH /usr/bin/python3 -m pytest` — **3005 passed, 11 skipped, 1 xfailed, 0 failed.** Keep it at 0 failed.
- **Disk ~2069 MB** — check `df -k /System/Volumes/Data` before writing; prefer appending to records over large new artifacts.
- **Record path MANDATORY:** `out/wave_integrity/<ID>.json`.

## Owned paths

- W1: `tools/corpus_integrity.py`, `tests/test_corpus_integrity.py`, `out/wave_integrity/W1.json`
- W2: `src/mql5bots/shape/cross_sectional.py` (the one read, plus its test), `tests/test_turnover_convention.py`, `out/wave_integrity/W2.json`
- W3: `docs/WAVE_INTEGRITY_VERDICT.md`, `out/wave_integrity/W3.json`
