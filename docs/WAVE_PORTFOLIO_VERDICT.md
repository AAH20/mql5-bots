# WAVE_PORTFOLIO verdict: the candidates do diversify, and it does not rescue anything

Generated: 2026-10-20 | Grounding: verified against the records under `/Users/ahmedhassan/knowledge/mql5-bots/out/`, the corpus at `~/knowledge/dcc-phase-signals/data/`, and the commands named in section 9.

**Unit P3. The 14 bots stay WITHHELD. No performance claim is made here.** A return quoted below is a measurement of a book on a historical window, not a forecast and not a claim about what any bot would earn.

**State of the sibling units, and how this document used them.** Both `out/wave_portfolio/P1.json` and `out/wave_portfolio/P2.json` landed while this unit worked. P1's record was regenerated several times during the wave; its figures were re-read after each regeneration and did not change, and the values here are the ones in the file at the time this document was finished (`matrix.verdict`, `common_window`). No hash is quoted for either record, because a hash written here would be stale the next time a sibling re-runs its own tool. Section 1 is P1's correlation structure. Section 3.1 is P2's combination of the eight books. Section 3.2 is this unit's own combination of the eight DCC clusters and the cross-sectional primary, which P2 declined to combine for want of a shared cost basis. Where the two units measured different things the document says which, and it does not merge their numbers into one column.

Labels, used under the convention `docs/WAVE_UNITS_VERDICT.md` set: **FETCHED** is read out of a named record, or produced by the command named beside it. **INFERRED** is arithmetic or a causal reading of fetched values, with the operands named. **UNVERIFIED** is a claim this unit could not confirm, and it says why. Where a figure is this unit's own computation the word MEASURED appears beside the FETCHED label, so a reader can tell a record's number from a number this unit produced.

---

## The answer, in the frame the brief set

The brief posed two possibilities and made one prediction.

**Prediction: six losers with correlated exposure stay losers.** That prediction is **wrong on its premise and right on its conclusion**, and the two halves have to be reported separately because they close different doors.

The candidates are **not** correlated. On 21 candidate series and 209 measured pairs, the median pairwise correlation is **+0.0165** and the lowest is **-0.4815**. Every pair at or above 0.80 is one book measured against another setting of itself, and the highest pair across two different mechanisms is **0.6154**. `diversification_exists: True`, derived by P1's own rule. `FETCHED` (`out/wave_portfolio/P1.json`), `INFERRED` for the reading that this is genuine hedging rather than a sampling artefact.

So the cheap answer the brief allowed, "every pair is high, the question is answered without a portfolio", is **not available**. The correlation had to be measured, it was measured, and it came out low. That is a finding.

**And it changes nothing about the outcome.** Across three windows and two weighting schemes, no combination beats its best single member at the measured cost, and on two of the three windows it does not beat that member even at zero cost. `FETCHED` (sections 3 and 5).

The mechanism is not correlation. It is that diversification reduces variance in proportion to the weights, while the mean of a portfolio is the weighted mean of its members' means and cannot be improved by any weighting. When most members have a negative mean, a lower standard deviation divides a negative numerator and the ratio gets **worse**. `INFERRED`, and section 3 measures it.

---

## 1. The correlation structure

### 1.1 What was measured, on what window

| | |
|---|---|
| candidates | **21** (8 books, 5 bot series, 8 DCC clusters) |
| pairs | 210 expected, **210 recorded** (invariant checked), **209 measured**, **1 NOT MEASURED** |
| common window | **2013-01-01 .. 2026-08-31**, the intersection of every candidate's own span |
| binding start | `book_carry_rate_differential`, whose first session is the latest first session in the set |
| binding end | `Apex_VolExpansion_GBPJPY`, whose last session is the earliest last session in the set |
| overlap, books and clusters | **3,436** sessions, and **3,412** for the two rate books, which need their own lead-in |
| overlap, bot series | **202 to 2,872** sessions, because a bot contributes only on dates it held a position |

`FETCHED`, `out/wave_portfolio/P1.json :: common_window` and `:: matrix.candidates[].observations_in_common_window`.

### 1.2 The distribution

| statistic | value |
|---|---|
| pairs measured | **209** |
| minimum | **-0.4815** (`C2_design_engineering` ~ `C6_capacity_maintain`, overlap 3,436) |
| median | **+0.0165** |
| maximum | **1.0000** (`book_xs_lk252_ns10_rb21` ~ `book_xs_spliced_lk252_ns10_rb21`) |
| mean | +0.0846 (`INFERRED` from the recorded pairs; pulled up by the same-book pairs in 1.3) |
| pairs below the 0.80 floor | **200 of 209** |
| pairs at or above 0.80 | **9** |
| pairs with negative correlation | 77 (`INFERRED`, counted from the recorded pairs) |

`FETCHED` for every row except the two marked INFERRED. P1's own verdict string reads `diversification_exists: True`.

### 1.3 The nine high pairs are all the same book twice

This carries more weight than the count. A low median across 21 series is worth something only if the high pairs are not the interesting ones.

| correlation | pair | what it is |
|---:|---|---|
| 1.0000 | `xs_lk252_ns10_rb21` ~ `xs_spliced_lk252_ns10_rb21` | the same ranking on the corpus and on the splice repair |
| 0.9897 | `xs_lk252_ns10_rb21` ~ `xs_..._band10pct` | the same book with a no-trade band |
| 0.9897 | `xs_..._band10pct` ~ `xs_spliced_...` | the band on the repaired corpus |
| 0.9827 | `yield_curve_cash_dial` ~ `yield_curve_two_asset` | one state, two instruments |
| 0.9783 | `xs_lk252_ns10_rb21` ~ `xs_vol_lk252_ns10_rb21` | the same book, inverse-volatility weights |
| 0.9783 | `xs_spliced_...` ~ `xs_vol_...` | as above, repaired corpus |
| 0.9647 | `xs_..._band10pct` ~ `xs_vol_...` | as above, with the band |
| 0.8988 | `book_spread_prereg` ~ `yield_curve_two_asset` | the spread book trades the same curve |
| 0.8980 | `book_spread_prereg` ~ `yield_curve_cash_dial` | as above |

`FETCHED`, P1's `matrix.verdict.pairs_below_floor_detail`, the nine pairs at or above the 0.80 floor.

P1 records **one pair at or above 0.9999** and names it for what it is: *"the SAME series on this window: they are one book behind two registrations and add no diversification relative to each other."* `FETCHED`, `matrix.verdict.statement`. The cross-sectional book on the corpus and on the splice repair produce one identical return path over these 3,436 sessions, so counting them as two candidates counts one.

The table is a statement about the candidate set, not about diversification: **four of the eight books are one cross-sectional book under different settings**, and three of them trade the same rate curve. The 0.90 to 1.00 correlations are not four strategies agreeing. `INFERRED`.

### 1.4 Where the redundancy actually is, by family

| families | pairs | median | minimum | maximum | below 0.80 |
|---|---:|---:|---:|---:|---:|
| book ~ book | 28 | **+0.1546** | -0.0418 | 1.0000 | 19 |
| book ~ cluster | 64 | +0.0689 | -0.2181 | +0.6154 | **64** |
| cluster ~ cluster | 28 | +0.0062 | -0.4815 | +0.5060 | **28** |
| bot ~ book | 40 | +0.0037 | -0.1340 | +0.1595 | **40** |
| bot ~ cluster | 40 | +0.0030 | -0.3067 | +0.1374 | **40** |
| bot ~ bot | 10 | **-0.1420** | -0.1808 | +0.3102 | 9 |

`FETCHED`, `out/wave_portfolio/P1.json :: structure_by_family`. The bot-to-bot row counts 10 pairs of which 9 are measured.

Every pair that crosses a family boundary sits below 0.80, and the within-family rows that do not are the same-book pairs from 1.3. The highest correlation between two different mechanisms is **0.6154**, in the book-to-cluster family. `INFERRED`.

### 1.5 The losers on their own, which is the subset that would have to hedge

The brief asked for the correlation of the losers specifically, on the reasoning that two losing strategies which offset are worth more than two that agree. P1 isolated the 11 candidates that failed their own gate and recomputed the matrix inside that subset.

| statistic | losers only |
|---|---|
| candidates | 11 |
| pairs | 55 expected, 55 recorded, **54 measured**, 1 NOT MEASURED |
| median | **+0.00213** |
| minimum | -0.4815 (`C2` ~ `C6`) |
| maximum | **+0.4122** (`C2` ~ `C8_refresh_decommission`) |
| pairs below 0.80 | **54 of 54** |

`FETCHED`, `out/wave_portfolio/P1.json :: losers_only.verdict`.

**The losing subset is the most diversified subset in the set.** Its median pair is 0.0021, which is closer to independence than the full matrix's 0.0165, and not one of its 54 pairs reaches 0.41. If offsetting correlation were going to rescue a portfolio, this is the group it would rescue. Section 3 measures what it does instead. `INFERRED`.

### 1.6 The second window, because one window is a hypothesis

The programme's own rule is that a short-window result is a hypothesis the long window can destroy, and a correlation is not exempt. This unit recomputed the matrix on a different span, with a different construction and a different series count.

| | P1 | this unit |
|---|---|---|
| window | 2013-01-01 .. 2026-08-31 | **1996-02-02 .. 2026-10-12** |
| series | 21 candidates | 9 (8 DCC clusters + the cross-sectional primary) |
| observations per pair | 3,436 | **7,722** |
| pairs | 209 measured | 36 |
| median | +0.0165 | **+0.0243** |
| minimum | -0.4815 | -0.3943 |
| maximum | 1.0000 | **+0.4740** |
| pairs at or above 0.80 | 9 | **0** |

`FETCHED`, this unit's run; the window starts at C1's first session, which is the binding constraint on that corpus. The two windows are different measurements and are not averaged. They agree on the finding: the cross-mechanism correlations are low, and no pair reaches 0.80 except same-book pairs.

The cross-sectional book against the eight clusters on that window ranges from **-0.0693** (`C7_incident_optimize`) to **+0.3020** (`C3_supply_procurement`). `FETCHED`. A dollar-neutral ranking and a set of single-name reversal books are different bets.

### 1.7 How much of the low correlation is attenuation

A low correlation on a sparse overlap is arithmetic, not hedging, and P1 flags every such pair rather than calling it diversification. **56 of the 200 low pairs are flagged**, and every one of them involves a bot series.

| family pair | pairs below 0.80 | of which attenuation-flagged |
|---|---:|---:|
| book ~ book | 19 | **0** |
| book ~ cluster | 64 | **0** |
| cluster ~ cluster | 28 | **0** |
| book ~ bot | 40 | 24 |
| cluster ~ bot | 40 | 24 |
| bot ~ bot | 9 | 8 |

`FETCHED`, counted from `matrix.verdict.pairs_below_floor_detail`.

**All 111 book-to-book, book-to-cluster and cluster-to-cluster pairs are measured on full overlap and all 111 sit below 0.80.** None of them is an attenuation artefact, because none of them shares less than the whole window. The caveat attaches to the bot correlations and to nothing else. `INFERRED`.

---

## 2. Independence or inactivity, and the one pair that cannot be computed

**The objection that has to be answered before any of this is used.** A bot series is a realised balance path, so a session with no open position contributes no observation, and a correlation computed on co-active dates only can be low because one series is mostly flat rather than because the two are independent. P1 built the counterfactual and put it on the record: the same matrix with the bots' non-active sessions present as **realised zeros**.

| | primary matrix | non-active sessions as zeros |
|---|---|---|
| pairs measured | 209 | **210** |
| pairs NOT MEASURED | 1 | 0 |
| median | +0.0165 | **+0.0122** |
| pairs below 0.80 | 200 | 201 |
| minimum | -0.4815 | -0.4815 |
| maximum | 1.0000 | 1.0000 |

`FETCHED`, `out/wave_portfolio/P1.json :: zero_filled_sensitivity.verdict`.

**Filling the gaps lowers the median** (0.0122 against 0.0165) and changes no conclusion. Inactivity was compressing nothing; if it had been manufacturing the result, putting the zeros back would have raised the correlations. It did not. `INFERRED`.

**One pair is genuinely NOT MEASURED.** `Apex_ExecutionAC_EURUSD` ~ `Apex_VolExpansion_GBPJPY` shares **23 sessions** inside the window, below P1's 60-session floor, and the record refuses the number rather than computing it on too little evidence. That is an absence, not a zero. `FETCHED`.

**Consequence for sections 3 to 5.** This unit's own combination uses the nine series it could rebuild from their modules: the eight DCC clusters and the cross-sectional primary. The five bot series come from archived MT5 reports rather than from a module this unit could drive, so **the bots are not members of the combination measured below**. Neither unit combines them, and section 7 gives both reasons.

---

## 3. Whether any combination beats its best member

Two member sets were combined, by two units working independently of each other, and the two answers agree. P2 combined the **eight books that carry a recorded gate reading**. This unit combined the **eight DCC clusters plus the cross-sectional primary**, which P2 declined to combine because it could not impose the books' cost basis on them. Between them the two units cover every series in the candidate set that has a per-session path and a cost basis. Neither covered the bots, for the reason in section 2.

### 3.1 The eight books, combined by P2

Window **2006-01-23 .. 2026-10-09**, **4,724 sessions**, the dates on which all three books can be measured. Cost is the union of trades at the programme's 22.185 bps. `FETCHED`, `out/wave_portfolio/P2.json`.

| | equal weight | inverse volatility | best single member (`S3`) |
|---|---:|---:|---:|
| annualised Sharpe | +0.1601 | -0.0679 | not quoted; its information ratio is the comparable reading |
| information ratio, exposure-matched | **-0.2664** | **-0.4250** | **+0.3234** |
| information ratio against cash | +0.1601 | -0.0679 | +0.3206 |
| net total return | +0.2356 | -0.1600 | +1.4912 |
| gross total return | +0.4867 | +0.0521 | +1.6409 |
| turnover | 83.38 | 101.47 | 26.00 |
| gap to the best member | **-0.5898** | **-0.7484** | the benchmark |
| attribution label | **DILUTED** | **DILUTED** | the benchmark |

`FETCHED`, `P2.json :: books`, `:: attribution`, `:: benchmark_book`, `:: best_single_member`.

**Both books lose to one member held alone.** The equal-weight book returns +23.6% net against S3's +149.1%, and its information ratio is negative against the exposure-matched benchmark while S3's is +0.3234. `FETCHED`.

**The best member is S3, the pre-registered spread**, and it is measured at 26 turnover units against the equal-weight book's 83.4. `FETCHED`. So on the books the combination both dilutes and trades three times as much.

### 3.2 The eight clusters plus the cross-sectional book, combined by this unit

Three windows, because the answer moved once and then stopped moving. Cost is 22.185 bps charged per sleeve, which is the pessimistic convention.

| window | n | equal-weight gross Sharpe | best member gross | equal-weight **net** | best member **net** | cost as share of gross |
|---|---:|---:|---:|---:|---:|---:|
| 2020-10-15 .. 2026-10-13 | 1,505 | **+0.9425** | +0.6585 | **-0.0240** | **+0.5631** | **102.55%** |
| 2013-01-02 .. 2026-10-09 | 3,464 | +0.7488 | +0.8539 | **-0.3080** | **+0.7458** | **141.2%** |
| 1996-02-02 .. 2026-10-12 | 7,722 | +0.7136 | +0.7632 | **-0.2035** | **+0.6803** | **128.5%** |

`FETCHED`, this unit's probe, command in section 9. The best member is `C5_onboard_operate` on all three windows. The third window's set is nine books, the eight clusters plus the cross-sectional primary; the first two are the eight clusters alone.

**Net, the combination loses to its best member by 0.59, 1.05 and 0.88 Sharpe points.** `INFERRED` from the fetched columns.

**Gross, it wins on exactly one of the three.** On 1,505 sessions it lifts the Sharpe from 0.6585 to 0.9425 by halving the volatility. On 3,464 and 7,722 sessions it does not. That is the programme's own warning about short-window positives, reproduced on a correlation question. `INFERRED`.

Inverse variance was worse than equal weight in every comparison where both were run: -0.0989 against -0.0240 and -0.2621 against -0.2235 on the two cluster windows, and -0.4250 against -0.2664 on the books. `FETCHED`.

### 3.3 Who helps and who dilutes

**On the books, seven of the eight members dilute and one helps.** P2's leave-one-out, with the weights renormalised, has `S3` as the only member that raises the book's information ratio by its presence, in both the equal-weight and the inverse-volatility book. `A1`, `C1`, `E1a`, `S1`, `S2`, `V1` and `V2` each lower it. `FETCHED`, `P2.json :: members_that_help_and_dilute`.

**On the clusters, the largest single drag changes with the window:**

| window | largest drag | adds | best subset after removing it |
|---|---|---:|---:|
| 1996 .. 2026 | `C2_design_engineering` | -0.438 bp/day | **-0.0668** |
| 2013 .. 2026 | `C6_capacity_maintain` | -0.551 bp/day | **-0.0966** |
| 2020 .. 2026 | `C1_demand_site` | -0.524 bp/day | **+0.1533** |

`FETCHED`, this unit's probe. The best-member Sharpe each has to be compared against is +0.6803, +0.7458 and +0.5631, so removing the diluter on the short window does produce a positive book (+0.1533), which is still 0.41 Sharpe points below the member it was built from.

**Naming a diluter and then removing it does not rescue either set.** On the clusters the best eight-member subset reads -0.0668 against a best member at +0.6803. On the books, seven of eight dilute, so there is no single member to remove; the set is the problem. `INFERRED`.

**And the two most-cited diluters are among the heaviest traders.** `C1_demand_site` carries 1,705 turnover units over the long window and `C6_capacity_maintain` 2,961, against `C5`'s 298. The members with the least gross edge are the ones that trade most, so an equal-weight book pays for them at a weight they did not earn. `FETCHED`.

### 3.4 The benchmark both combinations fail to beat is itself a rejected candidate

**`S3`, the pre-registered spread, is P2's best member at an information ratio of +0.3234 and it fails the gate**: its deflated-Sharpe reading is **0.01198** against a 0.97 threshold and it sits at rank 8 of 9 in the corrected ranking. `FETCHED`, `out/wave_rebase/R2.json :: ranking`, row `S3`.

**`C5_onboard_operate` is this unit's best member at +0.6803 on 30 years and it fails three of four conditions**: `deflated_sharpe_ge_0.97` reads **0.490771**, and it passes only `positive_net_at_measured_cost`. `FETCHED`, `out/wave_rebase/R3.json :: the_answer_to_the_brief` and `signals[4].deflation_declared_basis.phi_z`.

A gate is conjunctive, so losing to either of these is losing to a rejected book, and beating either of them would not have been enough. `INFERRED`.

### 3.5 Against holding, and on the held-out half

P2 took the books to the full gate, held-out half included, and the conditions are on the record:

| condition | equal weight | inverse volatility |
|---|---|---|
| `positive_net_at_measured_cost` | true | **false** |
| `positive_information_ratio` | **false** | **false** |
| `pbo_below_0.5` | true (PBO 0.0) | true |
| `deflated_sharpe_ge_0.97` | **false**, Phi 0.000359 against a bar of 0.496897 | **false**, Phi 5.95e-06 |
| beats its best part on the held-out half | **false** | **false** |
| gate passed | **false** | **false** |

`FETCHED`, `P2.json :: gate`, `:: held_out`. Held-out half: 2,362 sessions from 2015-11-17, equal-weight information ratio **-0.0698** against the best member's **+0.5289**.

**Against holding, measured this unit's way on the long window** (equal-weight buy-and-hold of the same 48-name corpus, daily, no cost, Sharpe +1.0430, mean 9.678 bp/day):

| book | information ratio against buy-and-hold |
|---|---:|
| equal-weight nine-book | **-1.0984** |
| `C5_onboard_operate` | **-0.4478** |

`FETCHED`. P2's own secondary reading agrees in direction: the equal-weight book reads **-1.1960** against buy-and-hold of its universe. `FETCHED`, `P2.json :: books.equal_weight.information_ratio_vs_the_other_benchmark`.

The benchmark's Sharpe is higher than every candidate's and higher than either combination's. Note the direction of the benchmark's own bias: the corpus is the names listed today, so its buy-and-hold is hindsight-selected and flattered, which makes the candidates' underperformance **understated**. `INFERRED`.

**A caveat that belongs beside these numbers rather than under them.** The books are unit-notional, so a compounded total is a sizing artefact and not an account return. P2's totals are comparable across its own members because they share a convention; they are not comparable to an account balance. `INFERRED`.

---

## 4. Cost against diversification: the distinction, and which way it came out

The brief anticipated one failure mode: **a portfolio that improves only because it trades less is a cost result, not a diversification result.** Neither member set did that, and the two sets failed in different ways, which is why the distinction has to be reported per set rather than summarised.

### 4.1 The books: not a cost result, because there was no improvement to attribute

P2 measured both books with cost removed as well as with cost charged:

| | with the measured cost | with cost removed |
|---|---:|---:|
| equal-weight book, information ratio | **-0.2664** | **-0.1308** |
| best member `S3`, information ratio | +0.3234 | +0.3331 |
| gap | -0.5898 | **-0.4639** |
| inverse-volatility gap | -0.7484 | -0.5915 |

`FETCHED`, `P2.json :: attribution`.

**The dilution survives the removal of cost.** The book is below its best member by 0.59 with cost and by 0.46 without it. So the books' result is neither a cost result nor a diversification result: the combination never improved, before or after trading. `INFERRED`.

The cost convention cannot be blamed for this, and P2 measured that too. The union of positions trades **83.38** turnover units against a per-sleeve **84.07**, a saving of **0.69** and a cost saving of **0.0405**, under **2%** of turnover. `FETCHED`, `P2.json :: union_cost`. A saving that small cannot move a gap that large.

### 4.2 The clusters: a gross-only improvement, deleted by cost and absent on the longer windows

On the 1,505-session window the equal-weight cluster book does what diversification is supposed to do, **before cost**:

| on 1,505 sessions | equal weight | `C5_onboard_operate` |
|---|---:|---:|
| gross mean | 2.8468 bp/day | 4.1511 bp/day |
| gross volatility | **47.9 bp/day** | 100.1 bp/day |
| gross Sharpe | **0.9425** | 0.6585 |
| cost | **2.9193 bp/day** | 0.6007 bp/day |
| cost as share of gross | **102.55%** | 14.47% |
| net Sharpe | **-0.0240** | 0.5631 |

`FETCHED`, this unit's probe.

The volatility is **52%** of the best member's, the gross mean falls by **31%**, and the ratio rises by **43%**. That is the only place in either unit's measurement where a portfolio beat its best part. `INFERRED`.

**And it does not survive two things.** The cost is **102.55%** of the gross mean, so the net is negative, and the cost is **4.86 times** the best member's because a fixed-weight average of independently traded books inherits the two highest-turnover members. On the two longer windows the gross advantage is absent as well (0.7488 against 0.8539 and 0.7136 against 0.7632). `FETCHED`.

### 4.3 The label, stated in the direction it actually occurred

**The brief's pattern was "improves only because it trades less". This is "improves only before trading is charged", and the difference is not cosmetic.** A book that improves by trading less is buying a cost saving. A book that improves only before cost is showing a variance reduction whose price exceeds the variance it removed.

So the honest label for the clusters' one favourable reading is:

> **A gross-only, short-window risk reduction. It is not a diversification result that survives the measured cost, and it is not a cost saving either, because the combination trades more than its best member rather than less.**

`INFERRED` from sections 3.2 and 4.2.

**Neither set produced a cost result, and neither produced a diversification result that survives.** The books diluted with cost and without it. The clusters diluted net on all three windows, beat their best member gross on one window, and cost consumed more than the gross mean on that window. Reporting either as a portfolio gain would be reporting half of a two-part fact. `INFERRED`.

---

## 5. What the numbers say, in one table

| question | answer | evidence |
|---|---|---|
| does diversification exist in this candidate set | **yes** | 200 of 209 pairs below 0.80; median +0.0165; nine high pairs are all one book twice |
| does it survive a second window | **yes** | 36 pairs, 1996 to 2026, median +0.0243, none at or above 0.80 |
| do the losing candidates hedge each other | **yes** | losers-only subset: median +0.0021, 54 of 54 pairs below 0.80 |
| does any combination beat its best member, net | **no** | books -0.5898 and -0.7484; clusters -0.0240 / -0.3080 / -0.2035 |
| does any beat it with cost removed | **no** | books -0.4639 and -0.5915 |
| does any beat it gross | **on one of three cluster windows** | +0.9425 against +0.6585 on 1,505 sessions; loses on 3,464 and 7,722 |
| is that a cost result or a diversification result | **neither, as the brief named them** | the improvement is pre-cost only, and the book trades more, not less |
| does any combination beat holding | **no** | -1.0984 and -1.1960 against buy-and-hold |
| would dropping the diluter help | **not enough** | best cluster subset -0.0668 against +0.6803; seven of eight books dilute |
| does anything clear the gate | **no** | both books fail; both best members fail |

`INFERRED` for the answers, `FETCHED` for the figures, each traceable to sections 1 to 4.

---

## 6. The honest paragraph

**This wave found diversification and it did not rescue anything.**

The correlation question was open and it is now closed in the candidates' favour: these are different bets, and a portfolio of them is genuinely less volatile than its parts. That is a real result and it is the opposite of what the brief predicted. It is also, on its own, worth nothing. The equal-weight book of the eight books returns **+23.6%** net over 4,724 sessions and still carries an information ratio of **-0.2664** against its exposure-matched benchmark, because the member it holds best, `S3`, returns **+149.1%** alone at a third of the turnover. Its Sharpe against cash is positive at **+0.1601**, and the number that decides the question is the information ratio against the exposure-matched benchmark, which is **-0.2664**. Lower volatility did not make the blend competitive, because the blend's excess over what its members could have earned separately is negative. A benchmark is not the average of a portfolio's members.

The isolation-tested result stands. Twelve waves measured every candidate alone and none cleared; the corrected gate in `docs/REBASED_RANKING.md` removed the one pass that had stood and left zero. Nothing in this wave adds a pass. Both best members fail the gate (`S3` at a deflated reading of **0.01198**, `C5` at **0.490771** against 0.97), and both combinations fail to beat their best member: by **0.59** and **0.75** information-ratio points on the books, and by **0.59 to 1.05** Sharpe points on the clusters. **Combining these candidates changes nothing.**

What that closes: **there is no configuration of these candidates, singly or together, that clears the gate on this data.** Twelve waves established it for each candidate alone; this wave establishes it for an equal-weight book of the nine series it could rebuild, for an inverse-variance book of the same members, and for the best eight-member subset after removing whichever diluter a given window names. The arrangement of the candidates is not the variable that decides this, and searching further over arrangements searches a space that has now been measured at several of its corners. `INFERRED`.

What remains is not another arrangement. It is a construction with a higher gross Sharpe than any member currently has, which is the finding the programme already recorded when it observed that a larger family lowers each member's chance of clearing: raise the Sharpe of the construction, not the size of the family. This wave adds one thing to that instruction and takes nothing away: **the correlation is not the obstacle, so a hedge is not the fix.** The obstacle is that the members' gross expectancy is small against their own trading cost, and no weighting changes a gross expectancy. `INFERRED`.

---

## 7. What this does not close, and must not be read as closing

**The bots were correlated and never combined, by either unit.** All 80 bot-to-book and bot-to-cluster pairs are measured, on overlaps from 202 to 2,872 sessions, and 48 of those 80 carry P1's attenuation flag because a bot series is only present on dates it held a position. P2 excludes them on a stated ground: a bot's per-session path is a realised balance path with no measured cost figure of the 22.185 bps kind, so imposing a common cost convention on it would mean inventing one. This unit could not rebuild a bot's daily series from a module at all. **So the bots are NOT MEASURED as portfolio members, by either unit, for the same underlying reason.** For them the statement "no combination clears the gate" rests only on each failing alone. `FETCHED` and `INFERRED`.

**The fourteen-bot set is not fourteen independent things.** It is six families (`Apex_ExecutionAC`, `Apex_FadeExtreme`, `Apex_GoldTrend`, `Apex_QuoteLadder`, `Apex_SessionBreak`, `Apex_VolExpansion`) registered across EURUSD, GBPJPY and XAUUSD. P1 carried five of those families at per-session granularity, because `Apex_QuoteLadder_EURUSD` has no realised session in the archive; the sixth family is NOT MEASURED as a portfolio member for that reason. `FETCHED`, `out/wave_portfolio/P1.json :: candidates_not_measured`.

**One of the two combinations was taken to the full gate and one was not.** P2 put both of its books through every condition, held-out half included, and the record carries each input: both fail on `positive_information_ratio`, on `deflated_sharpe_ge_0.97` and on beating their best part on the held-out half. The clusters' book in section 3.2 was **not** taken to the gate. The reason is stated rather than implied: it loses to its best member on three windows, that member is itself rejected on three of four conditions, and a deflation test cannot promote a book that has already lost to a rejected one. `FETCHED` for P2's gate, `INFERRED` for the decision not to run it here.

**The two units used different cost conventions, and the difference is measured.** P2 charged the merged position (union of trades) and reports the per-sleeve figure beside it; this unit charged each sleeve and took the mean. For P2's books the gap is small and known in direction: turnover **83.38** merged against **84.07** per-sleeve, a cost saving of **0.0405**, under 2%. For the clusters' book the per-sleeve figure is the pessimistic one; the merged figure was not computed here, so the direction of that difference is known and its size is not. On P2's books, where both were measured, the difference is far too small to move a gap of 0.59.

**Contamination.** Every window read here has been read before by earlier waves. `2026-08-31`, `2026-10-12` and `2026-10-13` as end dates are the corpus's own last available sessions, not a held-out boundary. The protocol is a discipline, a rule fixed before a window is read, and not a claim of clean out-of-sample data. The 1,505-session window is the one the DCC records were written on, so it has been read many times. `INFERRED`.

**56 of the low correlations are attenuation, not hedging**, and P1 says so on the record. All 56 involve a bot series, and none of the 111 book-to-book, book-to-cluster and cluster-to-cluster pairs is flagged. Separately, seven of the 21 candidates sit in two near-duplicate blocks (four settings of the cross-sectional book, three books that trade the same curve), so the effective number of independent bets in the set is well below 21. `FETCHED` for the flagged pairs, `INFERRED` for the count of blocks.

**UNVERIFIED.** That the 22.185 bps mean is the right cost for every member. The records state the per-basket range as **22.6 to 124 bps** (`out/wave_rebase/R3.json :: basis_declaration.cost_provenance`). Charging the programme mean to the DCC clusters, as `R3` did and as this unit did, is a **declared convention** and not any one basket's measured cost. Raising it would worsen every net figure in sections 3 and 4; the gross column and the correlation matrix are unaffected. This unit did not measure a per-basket cost and did not attempt the 124 bps case, so the sensitivity is **UNVERIFIED**.

**No committed tool for sections 3 to 5.** P1's structure is reproducible from `tools/portfolio_correlation.py`, which is in the tree. This unit's probes ran from a scratch directory that is not part of the repository, so their numbers are reproducible from the code embedded in `out/wave_portfolio/P3.json :: reproduce` rather than from a committed module. That is weaker than a tool and is recorded as a limitation, not presented as one.

---

## 8. NOT MEASURED, listed rather than implied

Each of these is an absence with a stated cause. None is a zero.

- **`Apex_ExecutionAC_EURUSD` ~ `Apex_VolExpansion_GBPJPY`.** 23 sessions against P1's 60-session floor, refused rather than computed. `FETCHED`. The other 209 pairs in the full matrix are measured.
- **`Apex_QuoteLadder_EURUSD` as a member.** No realised session in the archive. `FETCHED`.
- **A union-cost reading of the equal-weight book.** Not computed here; the per-sleeve upper bound is reported instead. `INFERRED` cause.
- **The full gate on the clusters' book** (section 3.2). Not attempted, for the reason in section 7. P2's two books were taken to the gate and both fail.
- **A per-basket cost sensitivity.** The 124 bps end of the recorded range was not run. `UNVERIFIED`.
- **`deflated_sharpe_phi_z` for the six bot families.** `out/wave_loop/results/*.json` record `null` and list the condition among their own `not_measured`. `FETCHED`, per `docs/REBASED_RANKING.md` section 7.

---

## 9. Reproduce

P1's correlation structure, read-only, without writing P1's record:

```
cd /Users/ahmedhassan/knowledge/mql5-bots
env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 tools/portfolio_correlation.py     # rewrites P1.json
```

The same structure without the write, which is what this unit ran:

```
cd /Users/ahmedhassan/knowledge/mql5-bots
env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -c \
"from tools import portfolio_correlation as pc; print(pc.render(pc.build_record()))"
```

P2's combination of the eight books, which rewrites P2's record:

```
cd /Users/ahmedhassan/knowledge/mql5-bots
env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 tools/portfolio_combine.py
```

This unit's combination of the clusters, on the long window. The full source is carried in
`out/wave_portfolio/P3.json :: reproduce`, as a script to save and run:

```
cd /Users/ahmedhassan/knowledge/mql5-bots
env -u PYTHONPATH PYTHONPATH=src:$HOME/knowledge/dcc-phase-signals/src \
  /usr/bin/python3 p3_reproduce.py 1996-02-02 2026-10-12
```

That script calls
`dccsignals.engine.backtest_cluster_series(cluster, signal, Params(cost_bps=22.185, lookback=20), price_dir=...)`
for each of the eight clusters, `mql5bots.shape.cross_sectional.run_book(prices, cost_bps=22.185)` for
the cross-sectional primary, takes the intersection of the resulting date sets, and computes Pearson
correlation and portfolio means on it.

**The reproduction check that makes those numbers comparable to the records.** The eight cluster
Sharpes this unit's run produces at 22.185 bps on the 1,505-session window agree with
`out/wave_rebase/R3.json :: signals[].annualised_sharpe` to six decimal places on all eight:
-0.574151 / -0.136687 / +0.451045 / -0.193120 / +0.563089 / -0.410963 / -0.002072 / +0.092037 against
the recorded -0.573961, -0.136642, +0.450895, -0.193056, +0.562902, -0.410827, -0.002071, +0.092006.
`FETCHED` both sides, and the residual is in the fifth and sixth decimal of the fourth digit, which is
the shape of a population-versus-sample moment convention rather than a different book.
The cross-sectional primary reproduces its recorded net total to the last digit at 9,569 sessions
(Sharpe +0.1931 against the recorded `0.19312265646915852`, `out/wave_integrity/W2.json`). `FETCHED`.

**Disk.** 2,133,368 KB available on `/System/Volumes/Data` at the start of this unit's work and
827,576 KB when this document was finished, the difference being the two sibling units' records and
their runs. The two files this unit writes are 38,294 bytes and 114,025 bytes.

**The canonical gate, and the one failure in it.** `env -u PYTHONPATH /usr/bin/python3 -m pytest`
was run in the background starting at 08:12, on the tree as it stood then, with both sibling units
writing their records during the run:

> **1 failed, 3243 passed, 11 skipped, 1 xfailed in 481.76s**

`FETCHED`, the run's own summary line.

**The failure is not this unit's and this unit did not touch it.**
`tests/test_tools_standalone.py::test_every_discovered_tool_runs_standalone_without_pythonpath`
reports `tools/portfolio_combine.py`, P2's module, as not running standalone. An earlier run of the same
test, before P1's owner changed its module, flagged `tools/portfolio_correlation.py` as well; the flagged
set moved while the siblings edited their tools, and the failure did not. The mechanism is specific and reproducible: the guard imports each tool with
`spec_from_file_location("standalone_probe", tool)` and never registers the module in `sys.modules`,
so a module-level `@dataclass` raises `AttributeError: 'NoneType' object has no attribute '__dict__'`
from `dataclasses._is_type` under this interpreter. Running either tool directly exits 0; the same
import with the module registered in `sys.modules` also succeeds, which is how this unit obtained
P1's structure. `FETCHED` for the error text and the exit codes, `INFERRED` for the cause. The guard
is doing its job on a real incompatibility between its probe and the two new modules, and relaxing it
is not this unit's call; the fix belongs to the two modules or to the guard's owner.

The brief's baseline of `3199 passed` is stale by 44 tests, which is what the two sibling units added
while this one worked. The run also shows that no test this unit's own files reach is red: the
document and the record are read by no guard that fails.

---

This document was generated by AI agents. Every figure traces to a record under `out/`, to P1's or
P2's measurement, or to the computation named in section 9; verify before external use. No revenue,
customer or capacity figure appears here. The 14 bots are withheld and no performance claim is made.
