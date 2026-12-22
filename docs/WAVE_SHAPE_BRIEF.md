# WAVE_SHAPE — the candidate families that have never been tested

## Why this wave exists, in one measured paragraph

Every strategy falsified in this programme is the **same shape**: a price pattern on a single instrument. Breakout, mean-reversion, a macro dial. **All seven failed on the information ratio**, because a single-instrument price pattern is being asked to beat holding that instrument, and it is a fair bet minus the spread (measured: **0.919 pips**).

**E1-c proved tuning cannot fix it:** three derivations reached break-even on the net (**+2.83, +1.27, −0.70**) and **every information ratio stayed negative.**
**E1-b proved the other half:** you cannot cut turnover out of an entry rule whose **gross edge is negative before cost** (−1.5439 bps/round trip).

**So this wave does not re-tune the falsified shape. It tests three shapes that have never been run.**

## Rule 1 — the benchmark must match the strategy's exposure, and BOTH are reported

A market-neutral strategy measured against buy-and-hold of one leg is a **category error**, and it is also the honest reason several results look worse than they are. But **changing a benchmark after seeing a result is how a fake is made.**

**The rule, binding on every unit:**
1. The benchmark is **declared before the run**, in the candidate's registration.
2. It must match the strategy's **exposure**: a directional strategy is measured against **buy-and-hold**; a market-neutral strategy against **cash**.
3. **Both are reported on every candidate**, always, whichever is primary. A candidate that only looks good against the friendlier one is reported that way.

**E1-a is the warning:** its PBO was **1.0** — the worst possible, meaning the selection was pure noise. A friendlier benchmark would have hidden that. Nothing in this wave may hide it.

## Rule 2 — three families, each structurally new

| id | family | the shape that is new | data already held |
|---|---|---|---|
| **S1** | **Carry** | the edge is a **rate differential**, not a price pattern. Documented and durable in FX; never tested in this programme. | FRED rates (`~/knowledge/macro-data/`); ALFRED vintages for look-ahead control |
| **S2** | **Cross-sectional relative value** | ranks across **many instruments simultaneously**; exposure is market-neutral, so the primary benchmark is **cash** | the DCC corpus: **48 symbols, 392,321 bars** |
| **S3** | **Pre-registered spread** | the E1-a direction, but the **selection rule fixed before the run** — E1-a's PBO 1.0 means it selected after seeing | FX pairs 1999–2026, `out/wave_30y/` |

**Each is registered through the loop**: a stated hypothesis, a citation to the failure it addresses where one exists, a parameter region **declared before evaluation**, and an evaluation under the **unchanged** gate.

## Rule 3 — close the detector's blind spot

E1 recorded the limitation honestly: **the detector cannot tell the EURUSD book from the GBPJPY book by region** — 6 of 7 regions carry no numeric axis, so the instrument is not in the key, and a repeat across instruments could slip through.

**Fix it by giving every region a declared numeric axis.** Do not loosen the detector; give it more to match on.

## Units

| id | deliverable |
|---|---|
| **S1** | **Carry.** The rate-differential signal, with its benchmark declared (directional vs buy-and-hold, neutral vs cash), evaluated under the gate. Look-ahead controlled with ALFRED vintages or the contamination stated. |
| **S2** | **Cross-sectional relative value.** Ranking across the 48-symbol corpus, market-neutral, primary benchmark cash, both benchmarks reported. |
| **S3** | **The pre-registered spread**, plus **the detector's numeric-axis fix** so cross-instrument repeats are catchable. |

## Iron rules

- **The benchmark is declared before the run.** A benchmark chosen after seeing the result is refused, structurally.
- **Both benchmarks are reported on every candidate.** Always.
- **No unit writes "ensure", "guarantee", "absolute alpha", or any promise of a positive result.**
- **The gate is unchanged.** No raw-return promotion. A failed candidate is retired with its reason and its region eliminated.
- **A candidate cites a real failure id where it addresses one, and states why the change follows from the cause.**
- **`None` = NOT MEASURED, never 0.** A missing year is MISSING.
- **The 14 bots stay withheld unless a candidate passes on held-out data.** If one does, name it and show the evidence without overstating it.
- **No performance claim, no superlative, no customer/revenue/AUM/latency figure.**
- Canonical gate: `env -u PYTHONPATH /usr/bin/python3 -m pytest` — **2748 passed, 11 skipped, 1 xfailed, 0 failed.** Keep it at 0 failed.
- **Disk is at 2565 MB and falling** — check `df -k /System/Volumes/Data` before writing, and prefer appending to records over large new artifacts.
- **Record path MANDATORY:** `out/wave_shape/<ID>.json`.

## Owned paths

- S1: `src/mql5bots/shape/carry.py`, `tests/test_carry.py`, `out/wave_shape/S1.json`
- S2: `src/mql5bots/shape/cross_sectional.py`, `tests/test_cross_sectional.py`, `out/wave_shape/S2.json`
- S3: `src/mql5bots/shape/spread_prereg.py`, `src/mql5bots/loop/region_axis.py`, `tests/test_spread_prereg.py`, `tests/test_region_axis.py`, `out/wave_shape/S3.json`
