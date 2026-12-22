# FIX2 — `Apex_QuoteLadder` (G6): the stop-fill phantom, fixed and re-measured

**Unit:** G6 · **Bot:** `Apex_QuoteLadder` (EURUSD, H1) · **Owner files:** `harness/evaluate.py`,
`mql5/Apex_QuoteLadder.mq5`, `src/mql5bots/respec/g6_quote_ladder.py`, this doc,
`tests/test_fix2_quote_ladder.py`, `out/wave_fix2/G6.json`.

| | |
|---|---|
| **Contract verdict** | **`still-losing`** |
| **Substantive verdict** | **`still-losing`** — the corrected book loses on both windows |
| **Compile** | referenced as `docs/FIX2_Apex_QuoteLadder.md` in the record (`mql5_compile`); the compile log lives in that doc |
| **The defect** | `harness/evaluate.py::run_e2e` exited at `pos.stop` **without checking the fill was on the correct side**, so a long that GAPPED PAST its stop was PAID `stop − entry` — a **phantom gain on a loser** |
| **The fix** | a stop now fills at `min(pos.stop, bar.open)` for a long and `max(pos.stop, bar.open)` for a short — a stop can never fill better than the stop price; a gap fills at the bar's OPEN |
| **Rule under test** | the **F6** pre-registered re-spec (`min_touch_bps = 68.9534`), re-measured on the **corrected** harness |
| **Baseline** | **NOT MEASURABLE** — the unmodified bot produced **0 trades** (`measurable = false`, `total_return = null`) |
| **Buy-and-hold** | **NOT MEASURED** — the record carries no buy-and-hold series for this unit |

---

## 1. The defect, and why every earlier QuoteLadder number is not comparable

The shared harness `run_e2e` closed a position when the bar's range touched `pos.stop`, but it never
checked **which side** the fill should be on. A long that **gapped below** its stop therefore booked
`stop − entry` — a *profit* on a position that in fact lost. The record carries a one-trade
reproducer:

| | old model | corrected |
|---|---|---|
| booked a gain on a gapped stop? | **True** | **False** |
| net P&L on the reproducer trade | **+9.40** | **−0.60** |
| total return | +0.00094 | −0.00006 |

So the phantom is not cosmetic: on the TEST window it accounted for **2.489× the entire net** in the
old model (below). **This is why G6's earlier QuoteLadder numbers cannot be compared to anything here**
— the instrument that produced them was wrong. The fix is the **lever** this unit measures.

## 2. The lever table — the corrected harness, on the identical windows

The record measures four runs on the **same** windows: DEV `2019-01-01..2022-12-31`, TEST
`2023-01-01..2024-12-31`. "old" = the phantom harness; "corrected" = the fixed harness. The re-spec
rows apply the F6 rule (`min_touch_bps = 68.9534`) on each harness.

| run | window | harness | trades | net | Sharpe | concentration | max DD | gate |
|---|---|---|---|---|---|---|---|---|
| DEV | 2019–2022 | old | 486 | **−19.50%** | −1.183 | NOT MEASURED | NOT MEASURED | FAIL |
| **DEV** | 2019–2022 | **corrected** | 109 | **−20.07%** | **−3.974** | 0.495 | 0.201 | **FAIL** |
| DEV re-spec | 2019–2022 | old | 409 | **+30.63%** | +1.551 | NOT MEASURED | NOT MEASURED | — |
| **DEV re-spec** | 2019–2022 | **corrected** | 98 | **−20.95%** | **−2.310** | 0.296 | 0.209 | **FAIL** |
| TEST | 2023–2024 | old | 244 | **−20.19%** | −2.860 | NOT MEASURED | NOT MEASURED | — |
| **TEST** | 2023–2024 | **corrected** | 70 | **−20.02%** | **−4.718** | 0.242 | 0.200 | **FAIL** |
| TEST re-spec | 2023–2024 | old | 169 | **+11.56%** | +1.541 | NOT MEASURED | NOT MEASURED | — |
| **TEST re-spec** | 2023–2024 | **corrected** | 91 | **−20.10%** | **−6.318** | 0.256 | 0.201 | **FAIL** |

(All runs use the record's `dev_window` `2019-01-01..2022-12-31` and `test_window`
`2023-01-01..2024-12-31`. The corrected `gate.yearly` buckets — `{2019}` for DEV, `{2019, 2020}` for
DEV re-spec, `{2023}` for TEST and TEST re-spec — reflect that the drawdown halt stops trading inside
the window, not a different window.)

The **corrected** `test_result` / `dev_result` (the through-`ReSpec` summary) are:

| | total return | Sharpe | gate |
|---|---|---|---|
| DEV (corrected) | **−20.95%** | −2.310 | **FAIL** |
| TEST (corrected) | **−20.10%** | −6.318 | **FAIL** |

The single most important row: the **TEST re-spec flips from +11.56% (old model) to −20.10%
(corrected)** — the old +11.56% was **phantom**. The corrected book is **negative on both windows**,
and the corrected Sharpe is far worse than the old model's on every run.

### Why the corrected books are more negative than the old ones (measured)

| window / run | stop exits | stop exits that "won" | phantom net | phantom share of net | total net |
|---|---|---|---|---|---|
| DEV (baseline) | 323 → **75** | 147 → **0** | 4 772.54 → **0** | −2.448 → **−0.0** | −1 949.59 → **−2 006.59** |
| DEV re-spec | 310 → **80** | 182 → **0** | 7 551.32 → **0** | 2.466 → **−0.0** | +3 062.70 → **−2 094.91** |
| TEST (baseline) | 144 → **38** | 77 → **0** | 1 993.43 → **0** | −0.987 → **−0.0** | −2 019.29 → **−2 001.87** |
| TEST re-spec | 138 → **72** | 85 → **0** | 2 876.70 → **0** | **2.489** → **−0.0** | +1 155.86 → **−2 010.49** |

After the fix, **no stop exit ever books a win** (`stop_exits_that_won = 0` on all four runs) and the
phantom net is **0** — the mechanism the defect describes is gone. The corrected `by_reason` breakdown
(e.g. TEST re-spec) is **72 stop exits, net −1 599.63, 0 wins** and **19 take exits, net −410.86, 6
wins**, on a hit rate of **6.59%**.

### Drawdown halt

The corrected engine **halts** on all four runs (min equity between **7 905.09** and **7 998.13** on a
10 000 deposit):

| run | halted | bars | halt index | min equity |
|---|---|---|---|---|
| DEV | True | 1008 | 186 | 7 993.41 |
| DEV re-spec | True | 1008 | 308 | 7 905.09 |
| TEST | True | 502 | 103 | 7 998.13 |
| TEST re-spec | True | 502 | 225 | 7 989.51 |

## 3. Controls — the phantom was not "the market"

The record runs two null controls through both harnesses; on the corrected harness both are negative,
on the old one both were (spuriously) positive:

| control | old net | old trades | corrected net | corrected trades |
|---|---|---|---|---|
| reversed series | **+14.04%** | 174 | **−20.13%** | 69 |
| zero-drift GBM | **+2.29%** | 192 | **−20.15%** | 78 |

A rule that "wins" on a reversed series and a driftless random walk is a rule measuring the phantom,
not the market. On the corrected harness both controls lose, as they should.

## 4. The extractor check (harness ↔ simulator parity)

The record confirms the corrected `run_e2e` and the simulator agree, so the reported numbers are the
simulated book and not an extraction artefact:

| | `e2e` | `sim` | match |
|---|---|---|---|
| total return | −20.0024% | −20.0024% | **True** |
| trades | 386 | 386 | **True** |
| P&Ls | — | — | **True** |

## 5. Buy-and-hold on the identical window — NOT MEASURED

**The record carries no buy-and-hold series for G6.** `G6.json` has no `buy_and_hold` block, so the
comparison against the alternative is **NOT MEASURED** here — it is **not** 0 and it is **not**
assumed. (The DCC units H1–H8 carry an explicit always-long benchmark; this FX unit does not.)

## 6. Baseline and the gate

**There is no measurable baseline.** `baseline_unmodified` is `{measurable: false, total_return: null,
trades: 0}` — the unmodified bot produced **zero trades**, so `fixed` **cannot** be claimed (the
programme requires beating a recorded baseline via `record_baseline_test`, and there is none here).
Consistently, the record's verdict is **`still-losing`**, and every corrected run's gate is **FAIL**:

```
TEST re-spec  gate_passed = False   (years_positive 0 of 1 required; net -20.10%)
DEV  re-spec  gate_passed = False   (years_positive 0 of 2 required; net -20.95%)
```

Cost convention: `cost_bps_per_side = 22.185` is recorded for the unit (the wave's documented
scalar), reported as the record's cost figure.

## 7. Disclosure

**No window in this programme is virgin.** DEV and TEST have both been read before by earlier waves,
and **F6 chose the re-spec rule ON the DEV window** — so the re-spec is **in-sample for DEV**. The
protocol is a **discipline**, not a claim of uncontaminated data. The record states this plainly:
*"no window in this programme is virgin; DEV and TEST have both been read before by earlier waves, and
F6 chose the re-spec rule ON the DEV window. The protocol is a discipline, not a claim of
uncontaminated data."*

`None` means NOT MEASURED, never 0.

## 8. Evidence boundary — what was RUN vs what was READ

- **RUN** (per the record): the module `src/mql5bots/respec/g6_quote_ladder.py` produced
  `out/wave_fix2/G6.json`; it read the two report grids named in the FIX2 QuoteLadder doc. **This unit
  did not re-run the MT5 tester.**
- **READ**: this report was written by reading **`out/wave_fix2/G6.json`** only. No measurement was
  re-run and no result was recomputed. Decimal returns are shown ×100 as percentages (unit
  conversion); `phantom_share_of_net` and the `net` / `phantom_net` values are the record's own fields;
  any other cell labelled **delta** is the arithmetic difference of the two recorded values named on
  that row — no new measurement.

## 9. Verdict

**`still-losing`** (contract and substantive).

The stop-fill phantom is **fixed and verified gone** (stop exits that book a win: **→ 0** on all four
runs; phantom net **→ 0**; both null controls now lose). With the instrument corrected, the F6
re-spec measures **−20.95% (DEV)** and **−20.10% (TEST)** with **negative Sharpe** and **gate FAIL** on
both, and there is **no measurable baseline** to beat. **`Apex_QuoteLadder` stays WITHHELD.**
