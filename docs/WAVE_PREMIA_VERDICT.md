# WAVE_PREMIA verdict: what this corpus could reproduce, what it could not, and what that decides

Generated: 2026-10-20 | Grounding: verified against the records at `/Users/ahmedhassan/knowledge/mql5-bots/out/wave_premia/`, the corpus at `~/knowledge/dcc-phase-signals/data/long_history/`, and the commands in section 8.

**Unit M3. The 14 bots stay WITHHELD. Nothing in this document is promoted and no performance claim is made.** A return quoted here is a measurement of a book on a historical window. It is not a forecast, and it is not a claim about what any bot would earn.

Labels follow the convention `docs/WAVE_UNITS_VERDICT.md` set. **FETCHED** is read out of a named record. **INFERRED** is arithmetic or a causal reading of fetched values, with the operands named. **UNVERIFIED** is a claim this unit could not confirm at the primary, with the reason. Where a figure is this unit's own computation the word **MEASURED** appears beside it.

---

## The answer, in one table

| documented premium | testable here | what this corpus showed | source |
|---|---|---|---|
| **momentum** (Jegadeesh & Titman 1993; McLean & Pontiff 2016) | the construction, yes. The **anomaly**, no | the 12-month ranking book earned a net Sharpe of **0.1931** on the corpus as it stands and **0.1296** on the splice-repaired corpus, with an information ratio of **-0.9212** and **-0.9262** against buy-and-hold respectively. Momentum, as constructed, failed on both. The breadth rescue was tested and is not supported: the pooled information ratio is **+0.0658 at 10 names and -0.1040 at 48**, and the paired difference has a 95% interval containing zero, so **neither signal nor breadth is established** | `FETCHED`, `out/wave_control/C2.json :: primary`, `out/wave_control/C1.json :: evaluation`, `out/wave_premia/M1.json :: verdict` |
| **low-risk / betting-against-beta** (Frazzini & Pedersen 2014) | yes | **FALSIFIED.** The low-volatility end lost to the high-volatility end: net spread **-0.00047364 per session**, t **-4.1121**, and the loss is in the signal rather than in the cost | `FETCHED`, `out/wave_premia/M2.json` |
| **seasonality** (same-calendar-month sort; the pre-CRSP study's out-of-sample survivor) | yes, on 499 months | **partly reproduced.** Gross spread **+0.8405%/month**, permutation **p = 0.0050** over 200 shuffles, so the calendar alignment carries information. Net of the measured cost, **+0.498%/month**, Sharpe **0.4172**, and an information ratio of **-0.7719** against buy-and-hold. The effect is carried by 1985-2005 and is **+0.096%/month net** from 2006 | `MEASURED`, `out/wave_premia/M3.json` |
| **value** (Fama & French 1992; the pre-CRSP study) | **no** | the corpus carries adjusted closes and nothing else. No book value, no earnings, no fundamentals, so no HML-style sort can be formed | `FETCHED`, `out/wave_premia/M3.json :: not_measured` |
| **size, short-term reversal, long-term reversal** | partly | the pre-CRSP study already reports these as weak in its own out-of-sample period. This corpus has no market capitalisation, so size is untestable; reversal at 1 and 36 months is testable and **NOT MEASURED** by this wave | `UNVERIFIED` for the paper's finding; `FETCHED` for the corpus's fields |
| **illiquidity, high idiosyncratic risk** | **no**, and this is the one that matters | these are where McLean & Pontiff locate the returns that survive publication. The corpus carries no turnover, no spread and no float history, and a retail MT5 account cannot hold the names such a sort would select | `FETCHED` for the quote; `INFERRED` for the platform consequence |

The rest of the document is the evidence for each row, and the reasons the untestable rows cannot be repaired by more work on the same data.

---

## 1. Seasonality: a gross spread that beats its null, and does not survive its cost

### 1.1 The construction, and why it is the literature's

A symbol's seasonal score for a calendar month is the mean of its own returns in that same calendar month over prior years only. The book holds the top 5 scores equal long against the bottom 5 equal short, dollar-neutral at gross 1.0, rebalanced monthly, charged the programme's measured **22.185 bps** on `sum |w_new - w_old|`. The score for March 2015 uses March 2014 and earlier. It never sees March 2015.

That is the same-calendar-month sort the seasonality literature uses (Heston & Sadka 2008, "Seasonality in the Cross-Section of Stock Returns", *Journal of Financial Economics*; the brief does not name a seasonality paper, and this unit did not read Heston & Sadka at the primary. **UNVERIFIED** as to that paper's exact construction, and the construction here is declared in full in `src/mql5bots/premia/seasonality.py` so it can be checked on its own terms).

### 1.2 The measurement

Window **1985-04 .. 2026-10**, **499 months**, the months on which at least ten names had both a score and a return. The corpus's own first session is 1970-01-02, and the book cannot start before enough names have five prior observations of the same month, which is a property of the panel's breadth rather than of the longest file's start date. `MEASURED`.

| | gross | net (22.185 bps) |
|---|---:|---:|
| mean monthly return | **+0.8405%** | **+0.4980%** |
| monthly volatility | 4.134% | 4.134% |
| annualised return | +9.478% | +5.090% |
| annualised Sharpe | **0.7043** | **0.4172** |
| information ratio vs cash (declared primary) | | **+0.4172** |
| information ratio vs equal-weight of the same 48 | | **-0.7719** |
| t on the monthly mean, no overlap correction | 4.54 | 2.69 |

`MEASURED`, `out/wave_premia/M3.json :: primary`. Cash is the declared primary benchmark because the book is dollar-neutral and holds no net market exposure, and the equal-weight average of the same symbols on the same months is reported beside it as the harder one. Both are on the record and neither was chosen after the result.

**The cost is not a rounding item.** Turnover averages **1.5443** units per rebalance, so the monthly charge is 0.3426%, and over 499 months the charges sum to **1.7096**, which is **40.76%** of the gross spread. A monthly dollar-neutral book replaces almost all of itself every month, and the spread is not large enough for that to be free.

**The legs, because a dollar-neutral book is not a beta-neutral one.** The long leg averaged **+3.09%/month**, the short leg **+1.41%**, and the equal-weight benchmark **+2.09%**. Both legs contribute: the long leg beat the market by **1.00%/month** and the market beat the short leg by **0.68%/month**. Against the benchmark the book's beta is **+0.075** gross and its alpha **+0.685%/month**, so beta explains about 0.16 pp of the 0.84 pp spread and the rest is not market exposure. That is a regression on 499 monthly observations of a book built from five against five, and a five-a-side book's beta is not a stable quantity. `MEASURED`.

### 1.3 The null: shuffled calendars, identical code

A t-statistic on 499 overlapping monthly observations is not the right instrument, because the score at month m is built from the previous five years, so consecutive months share four fifths of their inputs. The permutation test is:

1. take each symbol's twelve monthly returns within each year and shuffle them, which destroys the cross-year alignment of one calendar month and nothing else;
2. re-run the identical book function on the shuffled panel;
3. repeat 200 times and count how often a shuffled panel matches or beats the observed spread.

| | value |
|---|---:|
| observed gross mean | **+0.8405%/month** |
| null mean | +0.0078% |
| null 95th percentile | +0.2891% |
| largest absolute null reading, 200 draws | 0.5830% |
| draws at or above the observation | **0 of 200** |
| p-value, `(1 + exceedances) / (1 + n)` | **0.004975** |

`MEASURED`, `out/wave_premia/M3.json :: permutation`. The statistic tested is the GROSS mean. Cost is a function of turnover and not of the seasonal signal, so charging it inside the null would weaken the test without changing what it tests.

**The control that decides what the spread is.** The same book, the same cost, the same rebalance, ranked on each symbol's **unconditional** prior mean return over all months instead of its same-month return:

| book | gross mean monthly |
|---|---:|
| same-calendar-month score | **+0.8405%** |
| unconditional-drift score (the calendar removed) | **+0.1104%** |

`MEASURED`, `out/wave_premia/M3.json :: drift_control`. The drift book earns **13.1% of what the seasonal book earns**, so most of the spread is not the drift a survivor panel supplies for free. That is a comparison of two means from two books that hold different names, not a causal decomposition of one book, and it is reported that way: the control removes the calendar and leaves the same construction, the same cost and the same history requirement.

This control also justifies the permutation. A score built from each year's whole set of monthly returns is **invariant** under the within-year shuffle, so the null cannot manufacture or destroy a drift tilt by construction. The permutation isolates the calendar alignment, and this control measures how much of the gross spread would have been earned without it.

The corpus therefore contains measurable same-calendar-month persistence in the cross-section. That is a finding about the table, not a claim that a premium has been harvested: sections 1.4 to 1.6 measure what cost, a second window and the breadth of the family do to the same spread, and none of them leaves it intact.

### 1.4 Two halves, because a pooled number hides a decay

The months split at the midpoint into two disjoint windows. Each is a slice of the ONE running book, not a book restarted from cash, so neither pays a second initial position.

| | 1985-04 .. 2005-12 | 2006-01 .. 2026-10 |
|---|---:|---:|
| months | 249 | 250 |
| gross mean monthly | **+1.2133%** | **+0.4693%** |
| net mean monthly | **+0.9016%** | **+0.0959%** |
| annualised Sharpe, net | **0.6616** | **0.0972** |
| information ratio vs cash | +0.6616 | +0.0972 |
| information ratio vs equal-weight | -0.6458 | **-0.9200** |
| permutation p, gross | 0.004975 | **0.029851** |

`MEASURED`, `out/wave_premia/M3.json :: held_out`. Two findings, and they are not the same finding:

- **The calendar alignment is still detectable in the second half.** A gross mean of 0.4693%/month clears its own permutation null at p = 0.030. The signal did not disappear.
- **The net spread did.** Cost takes 0.373 pp of the 0.469 pp the second half earns, leaving 0.096%/month, a Sharpe of 0.097 and an information ratio of -0.92 against holding. The second half is 250 months, so it is not a short window that a longer one might overturn; it is 21 years of the 41.

The pooled figures in 1.2 are the average of a strong first half and a flat second half, and averaging them is what makes the whole thing look like a moderate result rather than two different ones.

### 1.5 Why 30 years per month cannot settle a single calendar month

This is the question the brief asked to be answered honestly, and it has a measured answer.

| sample | observations | monthly sigma | minimum detectable effect | as an annualised Sharpe |
|---|---:|---:|---:|---:|
| pooled months | 499 | 4.134% | **0.518%** | 0.434 |
| one calendar month | **42** | 4.134% | **1.786%** | **1.497** |

`MEASURED`, `out/wave_premia/M3.json :: power`. The detectable effect is `(1.96 + 0.84) * sigma / sqrt(n)` at 80% power.

Read the second row as the binding one for a per-month claim. To establish that a single calendar month carries an effect, that month's effect would have to be about **0.43 of the book's monthly standard deviation**, which is **1.79% a month** on this book. **So the brief's expectation is confirmed: at roughly 40 observations per calendar month, most individual month effects would not be detectable, and a failure to reject one is not evidence that it is absent.** Whether any documented seasonal effect is large enough to clear that bar is a question this unit did not measure, and it does not assert an answer: **UNVERIFIED** for the size of the published effects.

The twelve-month table is consistent with that and should be read with it:

| month | mean net | t | n |
|---|---:|---:|---:|
| Jan | +2.119% | 2.24 | 41 |
| Feb | +1.534% | 2.01 | 41 |
| Mar | +0.148% | 0.32 | 41 |
| Apr | -0.000% | -0.00 | 42 |
| May | +0.570% | 0.97 | 42 |
| Jun | +0.790% | 1.29 | 42 |
| Jul | -0.144% | -0.26 | 42 |
| Aug | +0.492% | 0.82 | 42 |
| Sep | +0.942% | 1.80 | 42 |
| Oct | -0.150% | -0.21 | 42 |
| Nov | +0.687% | 0.89 | 41 |
| Dec | -0.988% | -2.13 | 41 |

`MEASURED`, `out/wave_premia/M3.json :: per_calendar_month`. Three months clear |t| = 2. Twelve independent tests at 5% produce at least one such month **45.96%** of the time when nothing is there, so three is higher than chance but is not twelve separate findings either. January and February carry the same sign and the same rough magnitude, December carries the opposite sign, and the honest statement is that this is a pattern this unit can describe and cannot attribute. **NOT MEASURED** is which calendar months, if any, carry a real effect.

**The resolution of the apparent contradiction with 1.3.** The pooled test detects something the per-month tests cannot localise. That is not a contradiction: pooling 499 months is 499 observations of one relation, and splitting them into twelve piles of 42 leaves each test with about 8% of the observations and a detectable effect 3.4 times larger. The permutation test in 1.3 is the reading with the power to answer "is there same-month persistence", and the per-month table is the reading that shows a single month's effect would have to be very large to be seen.

### 1.6 The gate, and the one condition that decided it

| condition | value | result |
|---|---|---|
| positive net at the measured cost | +0.4980%/month | **true** |
| positive information ratio vs the declared primary (cash) | +0.4172 | **true** |
| deflated Sharpe Phi(z) >= 0.97 | **0.9521** | **false** |
| PBO < 0.5 | **0.8052** | **false** |
| gate passed | | **false** |

`MEASURED`, `out/wave_premia/M3.json :: gate`, `:: deflation`, `:: pbo`. A gate is conjunctive, so 3 of 4 is a fail. Two qualifications belong beside it.

The deflated Sharpe reads 0.9521 against a 0.97 bar at a **declared family of three** book depths, and its trial-Sharpe variance rests on two degrees of freedom. The record's `bar_annualised` is `null` rather than a number: the deflator could not invert a 0.97 target for a book with this Sharpe, this trial variance and 499 monthly observations, so the bar at this target is **NOT MEASURED** and the reading to use is Phi against the threshold, not a Sharpe against a bar. The PBO of **0.8052** is the more informative of the two: the family's own members range from a net Sharpe of 0.3029 to 0.4172, and selecting the best of three in-sample is bad out-of-sample four times in five. A family that cannot be ordered by its own results is a family with no ordering to find. `FETCHED` for the members, `INFERRED` for the reading.

---

## 2. Low-risk: falsified on this universe, and falsified in the signal rather than the cost

Unit M2 sorted the same 48 names by trailing volatility and held the low end long against the high end short, with the prediction stated before the run. The result is a clean negative and it is not a cost artefact.

| | value |
|---|---:|
| window | 1984-12-17 .. 2026-10-12, 10,535 sessions |
| net spread, per session | **-0.00047364** (annualised -11.936%) |
| t on the net spread | **-4.1121** |
| gross spread, per session | -0.00046246 |
| information ratio vs cash (declared primary) | **-0.63598** |
| information ratio vs buy-and-hold of the long leg (declared secondary) | **-1.10669** |
| variants with a negative net spread, of 12 declared | **12 of 12**, t from -4.11 to -2.83 |
| in-sample vs out-of-sample annualised | -0.11696 vs -0.13737 |

`FETCHED`, `out/wave_premia/M2.json :: measurement`, `:: spread_table`, `:: held_out`.

Three things make this a finding rather than a failed run. The **gross** spread is negative before any charge, so removing cost would not change the sign. All twelve declared variants are negative, so the verdict does not turn on the specification. And the mechanism is named on the record: the high-volatility leg of THIS universe is the surviving growth complex, so the short leg carried the sample's drift, which is the risk M2 stated before it ran.

What it does not establish is that betting against beta fails in a real cross-section. It establishes that a 48-name survivor panel cannot demonstrate it, and the reason is the panel rather than the anomaly.

---

## 3. Momentum: the construction failed, and the panel cannot say what that failure means

### 3.1 The recorded readings, and the one the brief mis-points at

The momentum construction is the 12-month ranking book: rank the 48 by trailing 252-session return, hold the top 10 long against the bottom 10 short, dollar-neutral, rebalance every 21 sessions. It failed on both readings of the same rule.

| | corpus as delivered (turnover read corrected) | splice-repaired corpus |
|---|---:|---:|
| window | 1988-10-13 .. 2026-10-12, 9,569 sessions | same |
| net annualised Sharpe | **0.1931** | **0.1296** |
| information ratio vs cash | +0.1931 | +0.1296 |
| information ratio vs equal-weight buy-and-hold | **-0.9212** | **-0.9262** |
| deflated Sharpe Phi(z), corrected gate | **0.6778** against 0.97 | **0.5136** against 0.97 |
| rank in the re-based ranking | 3 of 9 | 4 of 9 |
| record | `out/wave_control/C2.json :: primary` | `out/wave_control/C1.json :: evaluation` |

`FETCHED`. The brief's figures, Sharpe 0.1296 and information ratio -0.9262, are the splice-repaired column. Its pointer sends a reader to `out/wave_shape/S2.json`, which holds 0.0815 and -0.9847 and is a superseded reading of the same book before two measurement defects were fixed. Unit M1 verified both figures and corrected the pointer (`out/wave_premia/M1.json :: baseline.brief_check`). The numbers in the brief are right; the file it names is not the file they came from.

The first column carries the project's only recorded gate pass, and the corrected gate removed it: its Phi moved from **0.9995** to **0.6778** when an annualised Sharpe stopped being fed to a statistic that documents a per-period one. `FETCHED`, `docs/REBASED_RANKING.md` section 5.

### 3.2 What unit M1 measured, and it is not the answer the brief hoped for

M1 landed its record (`out/wave_premia/M1.json`). It reproduces the C1 reading to full precision, then tests the breadth rescue hypothesis rather than assuming it. Four results, and the second one is the important one.

**The panel cannot test the anomaly, and M1 says so in its own words.** "A panel of 48 names that are all still listed today, ranked against each other, is not a cross-section of the market. It can measure a rule's behaviour on those names; it cannot test the documented anomaly, and a failure on it is not evidence against the anomaly." `FETCHED`, `M1.json :: verdict`.

**The breadth hypothesis is not supported in the direction it was stated.** Across five declared orderings of the 48 names, with the rule held fixed at a constant side fraction, the pooled information ratio against cash is **+0.0658 at 10 names and -0.1040 at 48 names**, and the full universe is worse than the 10-name universe in **3 of 5** orderings. On this panel, adding names did not add signal. `FETCHED`, `M1.json :: verdict.the_breadth_hypothesis_was_tested_and_is_not_supported`.

**And the sweep cannot establish the opposite either, which is the stronger finding.** At 10 names the choice of WHICH names moves the information ratio across a range of **0.6469**, while the entire size axis moves the pooled mean by **0.1698**. Composition dominates size, and the small-size range is itself the sampling distribution of a book holding two positions per side. A paired moving-block bootstrap of the 10-name against the 48-name reading puts the difference at **+0.3014** with a 95% interval of **[-0.0330, +0.6593]**, which contains zero. `FETCHED`, `M1.json :: breadth.paired_difference_ten_minus_forty_eight`. So "the breadth caused the failure" is **NOT MEASURED**, in either direction, and the honest state is M1's own phrase: `signal_or_breadth: "neither is established"`.

**The best-powered test M1 could build has a positive point estimate and an interval containing zero.** The rank information coefficient between the trailing 252-session return and the next 21 sessions is **+0.02128** over **562** non-overlapping windows, with mean 31.1 names per window, standard error 0.01295, **t = 1.643**, and a 95% interval of **[-0.00411, +0.04667]**. `FETCHED`, `M1.json :: rank_ic`. This is the reading with the overlap taken out and the portfolio construction taken out, and it does not resolve the relation on this panel.

Two further facts from M1 belong in the momentum row and both narrow what the failure means. The gross spread of **+0.0267 a year** decomposes into a long leg of **+0.1471** and a short leg contribution of **-0.1204**, so the short leg subtracted and the names ranked as losers went on winning; the whole gross spread came from the long leg net of that drag. And the recorded cost takes the gross Sharpe from **0.2127** to a net **0.1296**, while equal-weight buy-and-hold of the same basket returned 25.2% a year at 22.0% volatility against the book's 12.6%. `FETCHED`, `M1.json :: spread_decomposition`, `:: verdict.the_signal_finding`.

**M1's survivorship audit is the finding the brief's own framing depends on.** The corpus has **0 exits in 48 symbols**: every one of the 48 is still listed at the panel end, 28 of them were not yet present at the book's first date in 1988, and 9 start after 2010. The bias is therefore observable as an absence and **not measurable as a magnitude**, because a delisted name contributes no bar and no delisting return. M1 states the direction it can defend: a momentum book's short leg is the recent losers, and recent losers are disproportionately the firms that go on to delist, so a survivor-only panel omits short-leg observations whose return was poor for a holder of the stock, which removes measured gains from a book short that stock. The omission is therefore **downward** on a long/short reading, which makes the measured gross spread a lower bound and is not a claim that momentum is profitable. `FETCHED` for the counts, `INFERRED` for the direction, **NOT MEASURED** for the magnitude.

**So the momentum row reads: the construction failed on this panel, the panel cannot test the anomaly, the breadth rescue is not supported, and the survivorship omission pushes the measured spread downward rather than upward.** That is a more useful sentence than either "momentum failed" or "momentum was never tested", and it is the one the evidence supports. `INFERRED` from 3.1 and 3.2.

---

## 4. What cannot be tested here, and why no amount of work on this data fixes it

### 4.1 Value needs fundamentals the corpus does not carry

The corpus is 48 files of `date` and `close_adj`. A value sort needs book equity, earnings, or cash flow, and there is no field for any of them. This is not a data-quality problem to be repaired by cleaning: the information does not exist in the files. **NOT MEASURED**, and not a zero.

### 4.2 The cross-section is thinner than the file count, and two units measured it two ways

Both units that ranked this panel measured how many names were actually available to rank, and the numbers differ because the requirements differ.

| | what it requires | measurement |
|---|---|---|
| M1, at each of 670 rebalances | a full 252-session trailing return | median **27.5** rankable names, minimum 2, maximum 48; all 48 available at only **6.6%** of rebalances (the first being 2023-02-14); the 10-a-side book held **72.7%** of the panel at the median |
| M3, at each of 681 candidate months | five prior observations of that calendar month | **499** months usable, median **32** rankable names, minimum 14, maximum 47; **182** months excluded, 171 of them for thin breadth |

`FETCHED`, `M1.json :: effective_cross_section` and `M3.json :: primary.breadth`.

The two medians are close and they say the same thing: this is a panel of roughly 28 to 32 rankable names for most of its history, not 48. M1's sharper observation is that a 10-a-side book held **73%** of the panel rather than the 42% a "top against bottom quintile" description implies, so the rule that ran was more concentrated than its own description. `FETCHED`.

That matters for every cross-sectional claim in this document. The tails a 30-name book sorts into are not the tails a 3,000-name book sorts into, and the extreme deciles where a documented anomaly is strongest are exactly what the panel does not contain. A spread measured here is a measurement of this panel, and the number of names in it is a measured quantity rather than a file count.

### 4.3 The surviving premia live where this platform cannot reach

McLean & Pontiff state the mechanism in their own words: **"Returns are higher for portfolios concentrated in stocks with high idiosyncratic risk and low liquidity."** (`FETCHED` from the brief's quotation of McLean & Pontiff 2016; this unit did not read the paper at the primary, so the exact page is **UNVERIFIED**.)

Each of the following is structural.

**The corpus cannot form that sort.** It carries no turnover, no quoted spread, no bid-ask and no float. A liquidity sort needs a liquidity measure; a 48-name large-cap survivor panel would not have dispersion in one even if the field existed.

**A retail MT5 account cannot hold the resulting book.** The instruments a high-idiosyncratic-risk, low-liquidity sort selects are, by construction, the ones with wide spreads, thin depth and restricted borrow. A retail contract for difference offers none of the short book such a sort needs, and the wide spread is charged to the strategy rather than to the anomaly.

**The cost measured here is already the binding term at 48 names.** The seasonality book pays 0.3426% a month to hold a dollar-neutral position in 10 of the largest, most liquid names on the panel, and that charge is 40.76% of its gross spread. A book of illiquid names pays more, not less. The premium is documented to be larger there, and so is the cost of reaching it, and this programme has measured only the second half of that sentence.

---

## 5. The decay finding, cited

Three independent measurements say the published cross-section has weakened. Each is quoted to its source, and none of them is a result of this wave.

| finding | source |
|---|---|
| 97 predictors: mean return falls **26%** out-of-sample and **58%** after publication | McLean & Pontiff, *Journal of Finance* 71(1), 2016, pp. 5-32, doi:10.1111/jofi.12365 |
| 212 predictors, 173,302 anomaly-months, 1926-2024: **0.61%/month** in the original sample, **0.42%** out-of-sample, **0.30%** post-publication, a **-51%** within-anomaly decline, paired t **-7.6** | the 2026 replication on the Open Source Asset Pricing library, as cited in `docs/WAVE_PREMIA_BRIEF.md` |
| 447 published factors: **46** replicate at t > 1.96, **13** at t > 3 | Hou, Xue & Zhang (2020), "Replicating Anomalies", *Review of Financial Studies* |

**Evidence level.** The McLean & Pontiff figures and the Hou, Xue & Zhang counts are quoted from the wave brief, which is this unit's only source for them. This unit did not open either paper. The 2026 replication is named in the brief without a journal, an author list or a link, so its **-51%** and its **t = -7.6** are **UNVERIFIED** as to provenance, and a reader who needs them should find the paper rather than cite this document. The direction of all three is consistent, and the direction is what the rest of this section uses.

**What the three findings mean together.** The average published predictor keeps 42% of its return after publication (McLean & Pontiff's -58%), the OSAP panel keeps 49% (0.61 to 0.30), and 13 of 447 factors clear a t of 3. A programme that tests a published construction on a thin panel should therefore expect to find nothing, and finding nothing is the base rate rather than evidence of a defect in the test.

**And this wave's own result fits the pattern without being an instance of it.** Seasonality showed a gross spread that its own permutation null rejects, in the first half. In the second half the gross spread still clears its null at p = 0.030 while the net spread is 0.096%/month. The decay here is a **cost** decay rather than a signal decay: the alignment is still measurable in 2006-2026 and the charge is what removes it. That is a different mechanism from McLean & Pontiff's, and reporting it as the same finding would be wrong. `INFERRED` from `out/wave_premia/M3.json :: held_out` and `:: primary`.

---

## 6. The honest paragraph

**Of the documented premia, momentum failed as constructed, low-risk inverted, seasonality beat its own null and not its cost, and the two that would matter most, value and illiquidity, cannot be addressed on this corpus at all.**

Low-risk is a clean falsification: the gross spread is negative before any charge, and all twelve declared variants are negative. That is what a falsification looks like, and the mechanism is named, which is that the high-volatility leg of a survivor panel is the surviving growth complex and shorting it costs the sample's drift.

Seasonality is the one to be careful with. The calendar alignment is measurably there: 0.8405%/month gross against a null whose 200 draws never exceeded 0.583%, and a control that removes the calendar and keeps the drift leaves only 13.1% of the spread. That is a real finding about the table. It is also not tradable at this account size on this data. Cost takes 40.76% of it, the net information ratio against holding the same names is -0.7719, the second half nets 0.096%/month, and the family's own members cannot be ordered (PBO 0.8052). A book that earns a spread and loses to holding its own universe has not been shown to be worth running, and a book whose best in-sample parameter is bad out-of-sample four times in five has not been shown to have a parameter.

Momentum failed as a construction, and the unit that tested whether the panel could have shown it came back with "neither signal nor breadth". The breadth rescue is not supported: adding names did not add signal, the panel is too thin for the size axis to be resolvable, and the survivorship omission pushes the measured spread down rather than up. So the momentum row stays open in the specific sense that this panel cannot close it, and closed in the sense that the construction as specified did not work here.

What this yields is a measurement rather than a strategy: on a 48-name survivor panel, a documented anomaly that does live in the cross-section (low-risk) inverts, and one that does not depend on breadth (seasonality) is present, decays, and is eaten by a cost that 10 of the largest names on the panel already make binding. Neither result licenses a bot, and the 14 bots stay withheld.

**The constraint is the platform.** The returns McLean & Pontiff find surviving publication are in stocks with high idiosyncratic risk and low liquidity. That is not an accident of their sample; it is the reason the returns survive, because arbitrage is expensive exactly there and cheap in large caps, so the large caps are where it has been competed away. The seasonality book measured here trades 10 of the largest, most liquid names available and still pays 0.3426% a month to hold a dollar-neutral position. A retail MT5 account can hold EURUSD, an index CFD and a handful of metals and large-cap single-name CFDs. It cannot hold a 3,000-stock cross-section, it cannot short illiquid names, and it cannot borrow. So the premia that survive are precisely the ones the account cannot reach, and the ones it can reach are precisely the ones that have been arbitraged.

No amount of strategy work on FX or on an index changes that. A currency pair has no cross-section, so a cross-sectional sort has nothing to sort. An index CFD is one instrument, so a long-short book built on it is a timing bet wearing a spread's clothes. Of the two things this corpus measured, the cross-sectional spread cannot exist without many instruments, and the cost that eats it is paid on every one of them.

That is a finding about the platform and it is the one thing in this document that more data cannot overturn. `INFERRED` from sections 1, 2 and 4, and from McLean & Pontiff's own stated mechanism.

---

## 7. NOT MEASURED, listed rather than implied

Each is an absence with a stated cause. None is a zero.

- **The magnitude of the survivorship bias.** The corpus has 0 exits in 48 symbols, so a delisted name contributes no bar and no delisting return. The exclusion is observable as a structural fact; its size and direction-adjusted effect are **NOT MEASURED**. `FETCHED`, `M1.json :: survivorship`. M1 states the direction as `INFERRED`: downward on a long/short reading.
- **Whether breadth caused the momentum failure.** M1's size sweep moves the pooled information ratio from +0.0658 at 10 names to -0.1040 at 48, and its paired bootstrap difference of +0.3014 has a 95% interval of **[-0.0330, +0.6593]** that contains zero. `signal_or_breadth: "neither is established"`. **NOT MEASURED**, in either direction. `FETCHED`.
- **A survivor-inclusive universe.** None was available to any unit of this wave. The breadth hypothesis cannot be tested in the direction it was stated.
- **Which calendar months carry a real effect.** Three of twelve clear |t| = 2 and the familywise false-positive rate is 45.96%. Forty-two observations cannot separate them. **NOT MEASURED.**
- **Value, size, illiquidity, high-idiosyncratic-risk sorts.** The corpus carries adjusted closes only. No fundamentals, no market capitalisation, no turnover, no spread, no float. **NOT MEASURED**, and not repairable from these files.
- **Short-term and long-term reversal.** Testable on this corpus and not run by this wave. **NOT MEASURED.**
- **The seasonality book on a cost lower than 22.185 bps.** The measured cost is a declared programme constant; the record's own per-basket range runs 22.6 to 124 bps (`out/wave_rebase/R3.json`). Charging less would raise every net figure and this unit did not compute it, because a cost below the measured one is not the book's cost. **UNVERIFIED** for the programme-wide 22.185 as the right charge on this basket specifically.
- **A Newey-West correction on the seasonality t-statistics.** The t values quoted in 1.2 are naive and overlapping, which makes them upper bounds. The permutation test in 1.3 is the reading that does not need the correction, and it is why the section leads with it. **NOT MEASURED** for the corrected t.
- **The deflated Sharpe's stability.** It reads 0.9521 at a declared family of three, with a trial variance estimated from two degrees of freedom. Reported, not relied on. **UNVERIFIED** as a stable estimate.

---

## 8. Reproduce, and the state of the tree

```
cd /Users/ahmedhassan/knowledge/mql5-bots
env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -m mql5bots.premia.seasonality --print   # table, no write
env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -m mql5bots.premia.seasonality           # writes M3.json
env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_premia_seasonality.py -ra
```

The module refuses to write outside `out/wave_premia/`, so a unit cannot overwrite another unit's record by accident or by a default path. That refusal is a test, not a convention (`tests/test_premia_seasonality.py::test_write_record_refuses_to_write_outside_its_own_directory`).

**Disk.** 2,875,428 KB available on `/System/Volumes/Data` before this unit's record was written; the figure at the end of the work is in the closing paragraph of this section. `M3.json` is 15,988 bytes and this document is the second file this unit delivers. The three suite logs it wrote into `out/` are scratch.

**One defect in this unit's own code, found by the programme's guard and fixed.** `tests/test_deflator_call_sites.py` scans every deflated-Sharpe call site for a declared basis, and it flagged `src/mql5bots/premia/seasonality.py` calling `deflator.deflation_bar` with no `units=`. That call was taking the statistic's per-period default implicitly, which is the exact defect the guard exists for. The fix declares `units=SHARPE_UNITS_PER_PERIOD` at the call site rather than exempting it, and the test passes. The record's numbers did not move, because the bar it inverts came back `null` both before and after: the target was unreachable either way. The defect is recorded here rather than quietly repaired, because a guard catching its own author's omission is evidence the guard works.

**The suite.** `tests/test_premia_seasonality.py` reports **32 passed** on its own. The canonical gate was then run twice on the settled tree, with both sibling records final and no other pytest process alive:

> **3372 passed, 11 skipped, 1 xfailed in 556.34s (0:09:16)**

`FETCHED`, `out/m3_suite_final.txt`, the run's own summary line, with no `FAILED` and no `ERROR` line anywhere in its output. The earlier of the two runs (`out/m3_suite_clean.txt`) reported the identical counts in 544.25s. The brief's baseline was 3257 passed; the 115 come from the three units of this wave.

**One earlier gate run is on the record too, and it is not the number.** An attempt made while both siblings were still regenerating their records, and while a second pytest process of this unit's own was alive for a single file, came back **2 failed, 3147 passed, 11 skipped, 1 xfailed, 220 errors**. All 220 errors were `FileNotFoundError` on pytest's own `tmp_path` base directory, which a concurrent run deletes on its way out; one failure was the delivered-record byte snapshot observing M1's and M2's records being rewritten at 10:44 and 10:46; and the second was the deflator call-site defect described above, which is real and was fixed. Both logs are kept rather than deleted: a run that fails on a coordination race and a run that fails on a defect print the same summary line, and only the log says which happened.

**Disk at the end.** 3,922,844 KB available on `/System/Volumes/Data`, so nothing here approached the pressure the brief warned about. The suite logs sit in `out/` as scratch: they are this unit's evidence of its own runs and no other unit reads them.

**Contamination.** Every window read here has been read before by earlier waves. 2026-10-12 and 2026-10-13 as end dates are the corpus's own last sessions and not held-out boundaries. The protocol is a discipline, a rule fixed before a window is read, and not a claim of clean out-of-sample data.

---

This document was generated by AI agents. Every figure traces to a record under `out/`, to a computation in `src/mql5bots/premia/seasonality.py`, or to a citation named beside it. The paper claims in section 5 rest on the wave brief rather than on the primary sources, and are labelled that way. No revenue, customer or capacity figure appears here. The 14 bots are withheld and no performance claim is made.
