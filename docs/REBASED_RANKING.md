# The re-based ranking

Generated: 2026-10-20 | Grounding: verified against the records at `/Users/ahmedhassan/knowledge/mql5-bots/out/` and the code at `src/mql5bots/loop/deflator.py`, by `tools/rebased_ranking.py`, whose output is `out/wave_rebase/R2.json`.

Every deflated-Sharpe reading this programme recorded was computed with an annualised Sharpe fed to a statistic that documents a per-period one. The gate has since been fixed. This document re-measures all eleven recorded readings under the fixed gate and sets the old order beside the new one.

The short answer, so the rest is read in the right frame: **the ranking's ORDER was not an artefact and its SPACING was. One swap at the top moved two rows, one verdict changed, and the verdict that changed is the programme's only recorded gate pass.**

| | old instrument | corrected gate |
|---|---|---|
| readings re-measured | 11 | 11 |
| readings ranked | 9 | 9 |
| distinct books | 8 | 8 |
| positions changed | — | **2 rows, one swap** |
| gate passes | 1 | **0** |
| lowest Phi | 7.4e-297 | 0.00474 |
| highest Phi | 1.0 | 0.99008 |

Labels used throughout: `FETCHED` is read out of a named record unmodified. `INFERRED` is arithmetic on fetched values, with the operands named. `UNVERIFIED` is a claim this unit could not confirm, and it says why.

---

## 1. What changed, and what did not

Two facts decide every number below.

**The statistic takes a per-period Sharpe.** `signalterm`'s own docstring, quoted at `src/mql5bots/loop/deflator.py:33-44`, documents `sharpe` as "the observed Sharpe of the selected strategy, per period" and `sample_length` as "T, the number of return OBSERVATIONS behind `sharpe`". The programme passed an ANNUALISED Sharpe with T equal to the session count. `FETCHED`.

**The statistic is not scale-invariant in the Sharpe.** Its deflation is `z = (SR - SR0) * sqrt(T - 1) / sqrt(1 - skew*SR + ((kurt-1)/4)*SR^2)`. Rescaling SR therefore moves `z` through the numerator and through the moment denominator at once. `FETCHED` (the formula, quoted in the same docstring).

The corrected call declares its basis: `units=SHARPE_UNITS_ANNUALISED, periods_per_year=252`. The deflator divides the Sharpe by `sqrt(252)` and the trial-Sharpe variance by `252`, and leaves T alone. `FETCHED` (`src/mql5bots/loop/deflator.py:256-309`).

The period factor is the programme's own, not this unit's choice: `out/wave_units/remeasure_units.py:31` sets `BARS_PER_YEAR = 252.0` with the comment "DERIVED from the corpus' own session count / window". Checked against the corpus directly, 9569 sessions over 1988-10-13..2026-10-12 is 38.0 years, or 251.8 sessions a year. `FETCHED`, and the cross-check is `INFERRED`.

### 1.1 What this unit did not do

It re-ran no strategy, tuned no parameter, and re-measured no cost. For each reading it takes the Sharpe, trial variance, sample length, skew, kurtosis and `n_trials` **out of that reading's own record**, recomputes Phi under the pairing that produced the record, and asserts the recomputation equals the recorded number. All eleven reproduce. Eight of the eleven records also carry the bare bar, and all eight bars reproduce as well. `MEASURED`, checks in `out/wave_rebase/R2.json :: validation`.

That reproduction is not ceremony. A re-basing computed on inputs that are not the record's own is a measurement of nothing, and the reproduction is the only thing that establishes these are the inputs the record was made from.

Nothing under `out/` was written. Nine distinct records back these eleven readings, and eight of the nine carry a hash in `out/wave_units/U4.json :: record_integrity`, taken before and after that unit's own full-suite run; all eight recomputed here to the same 16 hex digits. S2's record is not in that list, so its immutability rests on this unit having no write path to `out/` at all rather than on a comparison. `FETCHED`.

Two invariants held on every reading, and they are what make this one instrument change rather than two:

- **The sample-length factor is exactly 1.0.** T is the observation count in both bases, so a correction that quietly rescaled T would be a third defect wearing the fix's clothes.
- **The excess over the bar scaled by exactly 1/sqrt(252) = 0.0629941**, to within 1.4e-17. The bar `SR0` is `sqrt(trial_variance) * c(n_trials)`, so rescaling the Sharpe and the variance by the same declaration leaves the excess scaled by exactly the square root of that declaration. `MEASURED`.

---

## 2. The ranking, old beside new

Ranked by `Phi(z)`, descending. Phi is a validation statistic: it answers how much of a measured Sharpe survives the breadth of the search, and nothing else. It is not a return and not an expected return. `INFERRED` ordering over `FETCHED` values.

| new # | old # | reading | book | old Phi | new Phi | verdict |
|---:|---:|---|---|---|---|---|
| 1 | 2= | E1-a | `yield_curve_two_asset`, the yield-curve state as an asset rotator | 1.0 | **0.9900771646554444** | fail (unchanged) |
| 2 | 1= | A1 | `yield_curve_regime`, the same state as a cash dial | 1.0 | **0.9747988180747342** | fail (unchanged) |
| 3 | 3 | S2-corrected | `xs_lk252_ns10_rb21`, corpus as it stands, turnover read corrected | 0.9995192509072118 | **0.6777939676688332** | **PASS → fail** |
| 4 | 4 | C1 | `xs_spliced_lk252_ns10_rb21`, the same book on the splice-repaired corpus | 0.7008927151713181 | **0.5135852604197528** | fail (unchanged) |
| 5 | 5 | V2 | `xs_lk252_ns10_rb21_band10pct_of_position`, no-trade band | 0.002237308691775548 | **0.37774909754802805** | fail (unchanged) |
| 6 | 6 | V1 | `xs_vol_lk252_ns10_rb21`, inverse-volatility weighting | 0.0002136361672228827 | **0.2982490724037546** | fail (unchanged) |
| 7 | 7 | S2-as-recorded | `xs_lk252_ns10_rb21`, corpus as it stands, as delivered | 1.4287991156934089e-33 | **0.21594308124893566** | fail (unchanged) |
| 8 | 8 | S3 | the pre-registered spread | 1.4918427957514815e-227 | **0.01197962010642319** | fail (unchanged) |
| 9 | 9 | S1 | the carry book | 7.3638424721902409e-297 | **0.0047375654575301544** | fail (unchanged) |

Sources, one per row: `out/wave_evolve2/E1.json`, `out/wave_alpha/A1.json`, `out/wave_control/C2.json`, `out/wave_control/C1.json`, `out/wave_sharpe/V2.json`, `out/wave_sharpe/V1.json`, `out/wave_shape/S2.json`, `out/wave_shape/S3.json`, `out/wave_shape/S1.json`. `FETCHED` for every old value and every verdict; `MEASURED` for every new value.

There is no ranking document in this tree. The old order is the order of the recorded values themselves, which is the only ordering the records support, and every value behind it is fetched from the record named. `INFERRED` for the ordering, `FETCHED` for the values.

### 2.1 The positions that moved

One swap, at the top, between two rows that were tied.

| reading | from | to | places |
|---|---:|---:|---:|
| E1-a | 2= | 1 | +1 |
| A1 | 1= | 2 | −1 |

Seven rows kept their rank. Both tied rows carried a recorded Phi of exactly `1.0`, so the old instrument had no way to say which was larger: rank 1 was a tie, and presenting A1 as first was a rendering choice rather than a measurement. The corrected gate separates them, `0.9901` against `0.9748`, and puts the derivation ahead of the incumbent it was derived from.

Everything below rank 2 is unmoved, which is a finding in its own right and the subject of section 4.

### 2.2 Two more readings, not ranked, because they are the same books again

Two of the eleven recorded readings are a second measurement of a book already in the table at a different declared family size. Both are re-measured here, because leaving a recorded reading out is its own kind of distortion, and neither is ranked, because a book with two rows would take two places and the count it happened to be measured at would push every other reading down.

| reading | of | n_trials | old Phi | new Phi | its parent, new |
|---|---|---:|---|---|---|
| `C1-at-n25` | C1 | 25 | 0.7337950534801172 | **0.5160939860193711** | 0.5135852604197528 (C1, n 26) |
| `S2-corrected-at-n26` | S2-corrected | 26 | 0.9994297889717507 | **0.6753746991498285** | 0.6777939676688332 (n 25) |

Both come from `out/wave_control/C2.json`, which recorded the alternative count deliberately: its own note is that "a bar is never quoted at the count that happened to suit it". `FETCHED`.

What the pair isolates is the family-size term, and it is small next to the other two. C1 read at 25 trials gives `0.5161` against its 26-trial `0.5136`; S2's corrected reading at 26 trials gives `0.6754` against its 25-trial `0.6778`. The two gaps are `0.0025` and `0.0024`, and they run in opposite directions because one alternative count is below its parent and one is above. Against the `0.32` the units change moved S2-corrected, the family-size term is two orders of magnitude smaller. That is the same finding the programme recorded about the bar's decomposition, reproduced here on the corrected instrument rather than asserted. `MEASURED`.

Note the direction for C1: its 25-trial reading is *higher* than its 26-trial one, which is what a bar does when the family shrinks. Ranking C1 on the 25-trial reading would raise its value from `0.5136` to `0.5161` without changing its place, so on this pair the count is not neutral even where it does not reorder anything. The table uses each book's own record rather than picking the count.

---

## 3. Why each value moved, term by term

The movement decomposes exactly, because T did not change:

`z_new / z_old = (excess_new / excess_old) × (denominator_old / denominator_new) × 1.0`

The first factor is the Sharpe scale with the trial variance in step. It is `0.0629941` on all nine ranked readings, by the invariant in section 1.1. The second is the moment denominator, which is a function of the Sharpe and therefore differs by book. `MEASURED`, per-row factors in `out/wave_rebase/R2.json :: readings[].z_and_its_three_factors`.

| reading | z old | z new | Sharpe+variance factor | moment factor | T factor |
|---|---:|---:|---:|---:|---:|
| E1-a | 26.217 | 2.3293 | 0.0629941 | 1.4104 | 1.0 |
| A1 | 21.7456 | 1.9565 | 0.0629941 | 1.4283 | 1.0 |
| S2-corrected | 3.3016 | 0.4615 | 0.0629941 | 2.2192 | 1.0 |
| C1 | 0.5270 | 0.0341 | 0.0629941 | 1.0260 | 1.0 |
| V2 | −2.8426 | −0.3114 | 0.0629941 | 1.7390 | 1.0 |
| V1 | −3.5226 | −0.5294 | 0.0629941 | 2.3859 | 1.0 |
| S2-as-recorded | −12.018 | −0.7860 | 0.0629941 | 1.0382 | 1.0 |
| S3 | −32.184 | −2.2578 | 0.0629941 | 1.1136 | 1.0 |
| S1 | −36.806 | −2.5944 | 0.0629941 | 1.1190 | 1.0 |

Three statements follow, and they are the mechanism rather than a description of it.

**The Sharpe term set the size of every move.** It is the same 0.063 factor everywhere, so it compresses `|z|` fifteenfold before any book-specific effect is considered. No other term comes close: the largest moment factor is 2.39, worth 0.87 in logs against the Sharpe term's 2.76.

**The variance term's job was to stay in step, and it did.** Because `SR0` is `sqrt(trial_variance) * c(n_trials)`, dividing the Sharpe by `sqrt(252)` while leaving the variance annualised would have put the bar and the Sharpe in different units and produced a *third* number, neither the recorded one nor the corrected one. The exactness of the 0.0629941 factor on every reading is the evidence that it did not happen.

**The moment denominator modified, and always in the same direction here.** On all nine ranked readings it was larger under the old pairing than the corrected one, so the moment term partly offsets the compression rather than adding to it. The mechanism: the denominator contains `((kurt-1)/4) * SR²`, and the annualised SR² is 252 times the per-period one. For a book with raw kurtosis 4300 that term alone was `7.80` of the `4.24` inside the square root; per period it is `0.031`. High kurtosis therefore inflated the old denominator, which suppressed `|z|` under the old pairing, so the correction compresses those books *least*. V1, the most extreme, moved by a factor of 6.65 where a benign book moved by 15.9.

### 3.1 The direction is not uniform, and the reason is the sign of z

`|z|` shrank on every reading. Phi did not move the same way, because Phi is not monotone in `|z|`; it is monotone in `z`.

- **Four readings carried a POSITIVE z** (E1-a, A1, S2-corrected, C1), meaning each sat above the expected-maximum Sharpe its own search implies. Shrinking a positive z moves Phi *down*, toward 0.5. Those four fell. Three of them were above the 0.97 bar as well; C1 was above the expected maximum and still at `0.9006` of its bar, which is why it read `0.70` rather than above the threshold.
- **Five readings carried a NEGATIVE z** (V2, V1, S2-as-recorded, S3, S1): each sat below both the expected maximum and its bar. Shrinking the magnitude of a negative z moves Phi *up*, toward 0.5. Those five rose.

So the error pushed every reading AWAY from 0.5: it inflated the ones above their expected maximum toward 1.0 and depressed the ones below toward 0. It was not a uniform discount and it was not a uniform inflation. It was a magnification of whatever the sign already said, which is why `S1` travelled from `7.4e-297` to `0.00474` while `A1` fell from `1.0` to `0.9748`. `MEASURED`.

### 3.2 The five largest movements, individually

**S1, carry: 7.3638424721902409e-297 → 0.0047375654575301544.** `z` −36.81 → −2.59. Its annualised Sharpe is negative (`-0.5394`) and its bar under the corrected gate is `0.6985`, so it is far below its own search bar either way. The old number was not a probability estimate at all: at `z = −36.8` the normal CDF has underflowed, and `7.4e-297` is the arithmetic floor, not a measurement. The corrected figure is a readable probability and it still says the same thing.

**S3, the pre-registered spread: 1.4918427957514815e-227 → 0.01197962010642319.** `z` −32.18 → −2.26. Same underflow story, but S3 has the largest trial-Sharpe variance in the set (`0.1933`), which puts its corrected bar at `1.1757` against a Sharpe of `0.2770`. Its emerged ratio is `0.2356` of the bar.

**V1, inverse-volatility: 0.0002136361672228827 → 0.2982490724037546.** `z` −3.52 → −0.53. This is the reading whose bar *falls* under the correction, `0.38896221454321733 → 0.33871715289780235`, the only one of the nine that does. Its raw kurtosis is `4298.68` and its skew `53.59`, both carried by one session (1994-10-31, HUBB), so the old bar was inflated by the moment term far more than the old Sharpe was. Its Sharpe-over-bar ratio therefore *improves*, `0.2190 → 0.2515`, while its Phi rises for the separate reason that `z` is negative and shrinking. Two effects, opposite signs on the ratio and on the probability, both reported.

**V2, no-trade band: 0.002237308691775548 → 0.37774909754802805.** `z` −2.84 → −0.31. Its skew `12.43` and kurtosis `630.43` give it the second-largest moment factor, `1.739`, so it compresses less than a benign book. It sits at `0.32` of its corrected bar.

**S2-corrected: 0.9995192509072118 → 0.6777939676688332.** `z` 3.30 → 0.46. The bar rises `0.15501132292528974 → 0.39462784746761304` and the Sharpe-over-bar ratio falls `1.2459 → 0.4894`. This is the only reading that clears the old bar and fails the corrected one, and section 5 is about it.

---

## 4. Why the order survived when the numbers did not

Only one position moved, on values that changed by up to 296 orders of magnitude. The alternative reading, that the ranking was arbitrary, is not what the arithmetic says, and the reason is worth stating precisely.

The correction preserves the SIGN of `z`. Five readings were negative and four positive, and they stayed that way, so the table splits into two groups that cannot interleave: a positive `z` keeps its reading above `Phi = 0.5`, a negative one keeps it below. `MEASURED`.

Inside a group, a rank can only flip if the higher reading's correction factor is smaller than the lower one's by at least the old `z` gap, because `r_new = r_old × (f_high / f_low)`. Two pairs had a factor running against them. E1-a over A1: factor ratio `0.987` against a `z` gap of `1.206`, leaving `1.19`. A1 over S2-corrected: factor ratio `0.644` against a gap of `6.59`, leaving `4.24`. Both held. Every other pair's factor ran in the order's favour, so its gap widened. That is the whole reason the numbers moved so far and the order did not.

**The apparent near-tie was saturation, not measurement.** A1 recorded `1.0` and S2-corrected `0.99952`, a factor of `1.0005`, which reads as a dead heat. On `z` they were `21.75` against `3.30`, a factor of `6.59`. The normal CDF had erased a sixfold difference in the statistic underneath it, so the top of the old table was not a close contest between near-equal readings; it was readings the instrument had stopped resolving. The same applies to the three records at `1.0` or just below it: their order there is an artefact of the ceiling.

The order, then, was in the data. Two things about it were not.

**The ties could not be broken.** Three readings sat at `0.99952` or above. Nothing in the old instrument distinguished the two at exactly `1.0`, so any statement of the form "A1 is the programme's leading reading" rested on the order the rows happened to be printed in.

**The spacing was entirely the ruler.** Adjacent gaps, in the corrected order:

| pair | old ratio | new ratio |
|---|---:|---:|
| E1-a / A1 | 1.0 (tied) | 1.0157 |
| A1 / S2-corrected | 1.0005 | 1.4382 |
| S2-corrected / C1 | 1.4261 | 1.3197 |
| C1 / V2 | 313.27 | 1.3596 |
| V2 / V1 | 10.47 | 1.2666 |
| V1 / S2-as-recorded | 1.50e+29 | 1.3811 |
| S2-as-recorded / S3 | 9.58e+193 | 18.03 |
| S3 / S1 | 2.03e+69 | 2.5286 |

`INFERRED` from the two fetched columns of the table in section 2.

The fourth and fifth readings, C1 and V2, were 313 times apart under the old ruler and are 1.36 times apart under the corrected one. A sentence that leaned on one reading being meaningfully ahead of the next one down was unsupported by either instrument, and is less supported by the corrected one. The same holds at the bottom: `S3` at `0.0120` and `S1` at `0.00474` are both, in plain terms, no evidence, and ordering them is ordering underflow. The old values there span 69 orders of magnitude and describe the same claim.

The overall span makes the point in one line: `1.0` down to `7.4e-297` is a factor of `1.36e296`; corrected, `0.9901` down to `0.00474` is a factor of `209`.

---

## 5. The one verdict that changed

**`S2-corrected` was the programme's only recorded gate pass. It is now a fail.**

| | as recorded | corrected gate |
|---|---|---|
| Phi(z) | 0.9995192509072118 | 0.6777939676688332 |
| threshold | 0.97 | 0.97 |
| margin | +0.0295 | −0.2922 |
| bar | 0.15501132292528974 | 0.39462784746761304 |
| Sharpe over bar | 1.2459 | 0.4894 |
| `deflated_sharpe_ge_0.97` | true | **false** |
| gate | **PASS** | **fail** |

`FETCHED` from `out/wave_control/C2.json :: primary`; `MEASURED` for the new column.

Three qualifications belong beside it, and none of them softens it.

**It was already the friendlier of two benchmark gates.** The pass was on the declared primary benchmark, cash. Against equal-weight buy-and-hold of the same 48-name universe the recorded information ratio is `-0.9212490942015856` and that secondary gate was already false. The record says so in `out/wave_control/C2.json :: primary.gate_secondary_benchmark`. So the pass this unit removes was conditional before it was removed. `FETCHED`.

**The pass came from removing a measurement defect, not from finding an edge.** S2's own record carried a turnover read that charged a full rebuild at every rebalance; W2 corrected it and the reading moved from `0.0814780942001064` to `0.19312265646915852`, which took the book from 0.3136 of its bar to 1.2459 of it. That correction is a real improvement in measurement. It was never a claim of skill, and `out/wave_integrity/W2.json` says exactly that in its own words. `FETCHED`.

**The same book appears twice in the table, which is the cleanest way to separate the two corrections.** At rank 7 the as-delivered reading of `xs_lk252_ns10_rb21` reads `0.21594308124893566` under the corrected gate. At rank 3 the same book with the turnover read fixed reads `0.6777939676688332`. The `3.14`-fold difference between those two numbers is the cost correction's, and the units correction moved each of them by its own factor, `0.0629941 × 1.0382` and `0.0629941 × 2.2192` respectively. Two defects, two movements, and neither of them a change in the strategy. `MEASURED`.

**The reading keeps rank 3.** The correction cut its Phi by 32%, a larger proportional fall than C1's 27% directly below it, so its lead over C1 narrowed from a factor of `1.4261` to `1.3197`. It kept the place because it started further ahead, not because it held up better. What the corrected gate took away is not its standing against the other readings. It is the only threshold in the programme that it cleared.

---

## 6. What the corrected ranking means for the programme

**The same two books are still the best, and that is the finding rather than a comfort.** The only readings that clear `0.97` under the corrected gate are the two that read `1.0` under the wrong one: E1-a's asset rotation at `0.9900771646554444` and A1's cash dial at `0.9747988180747342`. Nothing below the bar was pushed above it. Nothing above the bar was pushed below it, except the one reading that had cleared it only because of the units. A re-ranking that had promoted a previously-failing candidate would have been the more suspicious result, because it would have meant the correction was doing work the strategies had not done.

**Both survivors clear on thin margins, and both fail the gate anyway.** `0.0048` above the threshold for A1, `0.0201` for E1-a. A1 fails `positive_information_ratio` at `-0.35400809628144414`; E1-a fails that and `pbo_below_0.5` at `1.0`. The deflation condition is one of four and a gate is conjunctive, so neither is a gate pass. `FETCHED`.

**The count of gate passes is zero before this unit and zero after it.** Nine readings, eight books: one pass stood, and it was the units artefact. No candidate is promoted. The 14 bots stay withheld. `FETCHED`.

**What the order was worth.** The order of rows 3 to 9 is the order the old ruler gave, and section 4 shows why that is evidence rather than luck. The programme may keep quoting the sequence. It may not keep quoting the margins.

**Where the old ranking was wrong in a way that mattered.** Only at the top, and only because of saturation. Two readings at exactly `1.0` cannot be ranked by the instrument that produced them, so the programme's statement of which candidate led was not measured. It is measured now, and it puts E1-a's rotation ahead of A1's cash dial. `docs/ALPHA_SEARCH_DOSSIER.md` is built around A1; on this statistic A1 is second.

---

## 7. What is not in this ranking, and why

**Six recorded bots have no deflated-Sharpe reading.** `Apex_ExecutionAC`, `Apex_FadeExtreme`, `Apex_GoldTrend`, `Apex_QuoteLadder`, `Apex_SessionBreak` and `Apex_VolExpansion` each carry `deflated_sharpe_phi_z: null` and list `deflated_sharpe_ge_0.97` among their own `not_measured` conditions (`out/wave_loop/results/*.json`). `None` is NOT MEASURED and is not scored 0. There is no reading to re-base. `FETCHED`.

**One recorded reading cannot be re-based.** V3 re-reads V1 at a bar of `0.5316324914560677` where V1 itself records `0.38896221454321733` at the same `n_trials`, and gives a Phi of `7.967124449576053e-10`. V3's record carries the bar and the Phi but not the trial variance or the sample length they were inverted from, and the deflated Sharpe is not recoverable from its own output. Reconstructing a variance from the bar would be a second inversion stacked on the first, so this unit does not do it. The reading is **NOT MEASURED** under the corrected gate, with that reason. `FETCHED`.

That disagreement is itself worth naming: two units computed two bars for one book at one `n_trials`, and neither record reconciles them. It belongs to whichever unit owns the bar estimator, and it is recorded in `out/wave_rebase/R2.json :: readings_not_rebasable` rather than smoothed over here.

**The eight DCC signals are not this unit's.** The wave brief names them as carrying no deflation at all. They belong to R3, they are not covered here, and this unit makes no claim about them.

**Four control readings are recorded and are not candidates.** C2 ran a reversed series and a zero-drift random walk on both corpora. All four recorded `Phi = 0.0`, which is the statistic saturating at the floating-point floor, not a measured absence of evidence. Under the corrected gate they read `0.0006110423402795776`, `0.0037863942931781426`, `0.0005539703983635677` and `0.00028037265263098574`. None clears `0.97`, so the control verdict is unchanged, but the number that supported it should be the corrected one. `MEASURED`.

**Several records look like more evidence than they are.** A1's reading is restated in six further records, each citing `out/wave_alpha/A1.json` back as its source; one of those restatements carries `n_trials` 7 where A1 carries 8, so the restatements do not even agree on the family size. E1-a's is restated in `out/wave_evolve2/E3.json`. S2's corrected reading is recorded independently twice, in `out/wave_integrity/W2.json` and `out/wave_control/C2.json`, to the last digit. Counting rows instead of readings would overstate the breadth of the search evidence. `FETCHED` from each record's own `record` and `source` fields.

---

## 8. Limits

**The trials are the same book at different parameters, and that is pre-existing.** The deflated Sharpe's null model treats the trial Sharpes as draws whose variance estimates the dispersion of the Sharpe estimator. Here the family is one book at a ladder of parameters, so the trials are correlated and their observed variance is the module's existing estimator rather than a fresh derivation. `out/wave_integrity/W2.json` records this qualification against its own reading and this unit does not introduce it. It matters here because the trial variance is one of the two inputs the correction rescales.

**Contamination.** Every window in this programme has been read before, by earlier waves. The protocol is a discipline, a rule fixed before a window is read, and not a claim of clean held-out data. Reading a re-based number is another read of the same window.

**Phi is one condition of four.** Nothing in this document speaks to whether any book beats an alternative, and the only benchmark comparison quoted is the one already in the records.

**The old order is inferred.** No ranking document exists. If one exists outside this tree, the old order here is not it, and the comparison should be redone against it.

**`UNVERIFIED`.** The claim that `periods_per_year = 252` matches the session convention every record used rests on the programme's own constant and a single cross-check on one corpus (9569 sessions over 38.0 years). The other records' windows were not independently counted by this unit. The reproduction of all eleven recorded values under the same declaration is consistent with it, and is not proof of it.

---

## 9. Reproduce

```
env -u PYTHONPATH /usr/bin/python3 tools/rebased_ranking.py --print   # table only
env -u PYTHONPATH /usr/bin/python3 tools/rebased_ranking.py           # writes out/wave_rebase/R2.json
```

One reading, by hand:

```
env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -c "from mql5bots.loop import deflator as d; \
print(d.deflated_sharpe_probability(0.19312265646915852, n_trials=25.0, \
trial_sharpe_variance=0.0037977227980718047, sample_length=9569.0, \
skew=12.15664658312109, kurtosis=607.4504118791879, \
units=d.SHARPE_UNITS_ANNUALISED, periods_per_year=252.0))"
```

Returns `0.6777939676688332`. The same call with `units` left at its default returns `0.9995192509072118`, which is the recorded value, and shows the record was made under the default.

The canonical suite was run five times while this unit worked. The last run, on the code as delivered, reported `3199 passed, 11 skipped, 1 xfailed`, with no `FAILED` or `ERROR` line anywhere in its output. pytest omits a zero count, so the failed total is 0. Two of the earlier runs were red, both for reasons outside this unit's code: one caught a sibling unit's tool being written while the guard enumerated `tools/`, and one caught this unit rewriting its own record while the run was in flight. Both are recorded rather than dropped, because a run that fails on a coordination race and a run that fails on a defect print the same summary line.

---

This document was generated by AI agents. Every figure traces to a record under `out/` or to a computation in `tools/rebased_ranking.py`; verify before external use. No revenue, customer or capacity figure appears here, and no performance claim is made.
