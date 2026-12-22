# WAVE_US500 verdict: the instrument is not the constraint

Generated: 2026-10-20 | Grounding: verified against `out/wave_us500/U1.json` (written 10:42), `out/wave_us500/U2.json` (written 09:50, `comparison_status: BLOCKED ON U1`), `out/wave_30y/Y1.json`, `out/wave_alpha/A2.json`, `out/wave_loop/results/*.json`, `out/wave_polish/H1.json`, `out/wave_polish/H4.json`, the MT5 history under `~/Library/Application Support/net.metaquotes.wine.metatrader5/drive_c/Program Files/MetaTrader 5/`, and the six EAs in `mql5/`.

**Unit U3. The 14 bots stay WITHHELD. No performance claim is made here.** A net quoted below is a measurement of a book on a historical window at a declared cost. It is not a forecast and not a statement about what any bot would earn.

Labels used throughout: `FETCHED` is read out of a named record unmodified. `INFERRED` is arithmetic on fetched values, with the operands named. `UNVERIFIED` is a claim this unit could not confirm, and it says why.

---

## The answer

**The constraint is the rule.** Four bots have an information ratio on both instruments, and **every US500 reading is negative**. On the closest available like-for-like cost footing, US500 is worse than the bot's own FX instrument for all four, by between 0.65 and 1.01 in the ratio. Three bots appear to improve on the index at the cost conventions each record applies, and section 3.3 decomposes that move to the charge: the FX record's own cost ladder shifts these ratios by more than the cross-instrument gap does. Of the eight readings those four bots form, the only positive cell is `Apex_ExecutionAC`'s FX ratio at zero overlay (`+0.1876`), on a 3,386-trade book that reads `-1.4059` at the measured charge; nothing on the index is positive at any charge. No bot clears the gate on US500, and none reaches the first condition the gate tests.

What US500 did change is real and it is not profitability:

- **It made one rule measurable for the first time.** `Apex_QuoteLadder` opened **0 trades on EURUSD in 28 years** and **34,411 on US500 in 9**, because its quoted ladder sits **5,867 bps of price away** on a 1.10 instrument and its reference scale of roughly 2,000 to 6,900 is the range the index traded (2,045.60 at the first served bar, 7,705.60 at the last). Measured where it can fire, the rule loses **3,687.63 USD** at the recorded charge. `FETCHED` (`out/wave_polish/H1.json :: instrument_finding`, `U1.json :: bots.Apex_QuoteLadder`, and this unit's read of the index's own M1 bars).
- **It changed the firing rate of every rule, between 0.008x and infinity.** `Apex_ExecutionAC` makes 3,386 trades in 28 years on EURUSD and **9 in 9 years** on US500. `Apex_VolExpansion` makes 433 in 28 years on GBPJPY and **2,108 in 9** on US500. `INFERRED` from the two trade counts per bot, each fetched.
- **One bot could not be moved at all.** `Apex_GoldTrend` binds its instrument in source (`InpSymbol = "XAUUSD"`), so a US500 chart still traded gold. U1 refused the resulting number and was right to.

The count of gate passes in this programme is zero before this wave and zero after it. `FETCHED`.

---

## 1. What US500 changed, per bot

### 1.1 The instrument's measured horizon, which fixes the window every figure below is quoted on

| | |
|---|---|
| first year that returned bars **and** M1 data | **2018** |
| years measured | **2018..2026**, 9 years |
| median bars per year | **5,880** |
| ticks per bar-minute | **3.46 to 3.98** on every measured year |
| 2017 | **MISSING**, the tester returned no report |
| 2015, 2016 | **NOT MEASURED as US500**: 258 and 5,693 bars at **0.0667** and **0.0657** ticks per bar-minute, i.e. generated bars with no M1 data behind them |
| 2025 history quality | **84%**, the lowest in the set; the other years read 98% or 99% |

`FETCHED`, `out/wave_us500/U1.json :: measured_horizon_US500`.

The ticks-per-bar-minute figure is the model check, not a decoration: about 4 means a one-minute bar model with its four prices per minute, and every measured year sits at 3.5 to 4.0. So every number here is a bar-modelled measurement, which agrees with the runner's own `Model=1` line in `out/wave_us500/run_pass_us500.sh`. `FETCHED` for the density, `INFERRED` for the mode.

**The window is nine years against EURUSD's twenty-eight, and it must be carried beside every comparison.** 2018-01-01 to 2026-10-20 is a period in which US500 buy-and-hold returned **+187.91%**. The FX comparison window, 1999-2026, is one in which EURUSD buy-and-hold returned **-4.61%** and GBPJPY **+12.98%**. `FETCHED`: the first from `U1.json :: bots[].totals.buyhold_total_pct_over_window`, the others from `out/wave_loop/results/*.json :: gate_evidence.buyhold_total_return`.

This is the most important fact about the wave and it runs against the hypothesis. US500 is not a neutral substitute for a currency pair. It is an instrument whose passive alternative tripled during the measurement, so a rule that stands aside part of the time has to be right about when, not merely present. A rule measured against it starts from a harder comparison than any FX bot in this programme faced. `INFERRED`, arithmetic on the two benchmark returns.

### 1.2 The information ratio, instrument by instrument, with the cost footing named

Both columns are the same statistic built the same way: the mean of annual active returns divided by their sample standard deviation. `FETCHED`, `tools/true_cost_retest.py:34-36` for the FX side and `tools/run_us500.py:331-337` for the US500 side. What differs is the window, the number of annual observations, and the charge applied.

| bot | FX window | FX IR at 22.185 bps | FX IR at 5 bps | FX IR at 0 bps | US500 IR at recorded charge | US500 IR at charge removed |
|---|---|---:|---:|---:|---:|---:|
| `Apex_ExecutionAC` | EURUSD, 1999-2026 | -1.4059 | -1.1864 | **+0.1876** | **-0.8221** | -0.8219 |
| `Apex_FadeExtreme` | EURUSD, 1999-2026 | **-6.1766** | -2.7737 | -0.4031 | **-1.3056** | -1.0762 |
| `Apex_SessionBreak` | EURUSD, 1999-2026 | **-7.6467** | -1.9597 | -0.2396 | **-0.9506** | -0.8885 |
| `Apex_VolExpansion` | GBPJPY, 1999-2026 | -0.2901 | -0.1037 | -0.0435 | **-0.9681** | -0.8984 |
| `Apex_QuoteLadder` | EURUSD, 1999-2026 | **NOT MEASURED** | NOT MEASURED | NOT MEASURED | **-1.0981** | **+0.1463** |
| `Apex_GoldTrend` | XAUUSD, 2004-2026 | -2.9617 | -1.4681 | -0.9130 | **NOT MEASURED** | NOT MEASURED |

`FETCHED` for both recorded columns: FX from `out/wave_alpha/A2.json :: per_bot[].ir_vs_buyhold` at each of its three declared cost levels, reproduced identically in `out/wave_loop/results/*.json :: gate_evidence.information_ratio` and in `out/wave_us500/U2.json :: rows[].fx.extra.ir_at_other_cost_levels`; US500 at the recorded charge from `out/wave_us500/U1.json :: bots[].totals.ir_vs_buyhold_annual`.

The last column is **this unit's arithmetic, not a record**: U1's charge subtracted back out and spread evenly across the measured years, which is the closest available proxy for the tester's own fills. It is an approximation that also moves the standard deviation, so read it as a magnitude and not as a measurement. `INFERRED`, operands in section 8.

Three readings of that table, in order of how much they can bear.

**On the same footing, the index is worse for every bot that has both.** Compare the `FX IR at 0 bps` column with `US500 IR at charge removed`: `+0.1876` against `-0.8219`, `-0.4031` against `-1.0762`, `-0.2396` against `-0.8885`, `-0.0435` against `-0.8984`. Both sides there are "tester fills only, no added overlay". The gap runs from 0.65 to 1.01 in the ratio, and it does not change sign anywhere in the bots' favour. `INFERRED`.

**At the cost conventions each record applies, three bots look better and one looks worse.** FadeExtreme `-6.1766` to `-1.3056`, SessionBreak `-7.6467` to `-0.9506`, ExecutionAC `-1.4059` to `-0.8221`, while VolExpansion goes `-0.2901` to `-0.9681`. Section 3.3 decomposes that movement and attributes it to the overlay rather than to the instrument. `INFERRED`.

**Two cells in the table are positive, both of them at zero overlay.** `+0.1876` for ExecutionAC on EURUSD and `+0.1463` for QuoteLadder on US500. Neither is positive at any charge the programme actually applies: ExecutionAC reads `-1.4059` at 22.185 bps, and QuoteLadder's `+0.1463` comes from removing a 1.15 bps round-trip charge from a book that trades 3,823 times a year, so any charge near the FX basket's puts it deeply negative. `INFERRED`.

### 1.3 The net, the drawdown and the positive-year count, which answer a different question

US500, 2018-2026, deposit 10,000 USD, 1:1, at U1's recorded charge:

| bot | years | trades | net USD | positive years | worst balance DD | worst equity DD |
|---|---:|---:|---:|---:|---:|---:|
| `Apex_FadeExtreme` | 9 | 5,313 | **-2,615.86** | 4/9 | 2,051.86 (**19.84%**) | 2,100.96 (20.22%) |
| `Apex_VolExpansion` | 9 | 2,108 | **-2,665.89** | 1/9 | 1,127.13 (11.08%) | 1,151.07 (11.29%) |
| `Apex_SessionBreak` | 9 | 1,942 | **-1,973.47** | 1/9 | 573.84 (5.74%) | 581.12 (5.81%) |
| `Apex_QuoteLadder` | 9 | 34,411 | **-3,687.63** | 1/9 | 1,045.24 (9.90%) | 1,046.74 (9.91%) |
| `Apex_ExecutionAC` | 9 | 9 | **-28.85** | 0/9 | 12.54 (0.13%) | 209.07 (2.05%) |

`FETCHED`, `out/wave_us500/U1.json :: bots`. The at-cost column for the same bots, which subtracts the charge: `-5,241.74`, `-3,746.29`, `-2,907.88`, `-21,834.10`, `-32.85`. `FETCHED`, `:: bots[].cost.net_usd_at_measured_cost`.

Two rows need a qualification the number does not carry.

**`Apex_ExecutionAC` is not a strategy measurement on US500.** Nine trades in nine years, one per year, worst balance drawdown 0.13%. That is the "1 to 3 trades a year" case: the ratio computed from it is arithmetic on noise, not a reading of a rule. On EURUSD the same code made 3,386 trades. The label is **NOT MEASURED as a strategy on this instrument, with 9 trades recorded**, and none of the conclusions below lean on its `-0.8221`. `FETCHED` for the counts, `INFERRED` for the label.

**`Apex_QuoteLadder` is the case where the instrument decided whether a rule could be measured at all.** 34,411 trades, net `-3,687.63` at the recorded charge, and `-21,834.10` at cost because the charge alone is **18,146.47 USD** on a median entry notional of 4,588.80. Its gross profit is 110,816.41 and its largest winner is 0.08% of it, so this is not a concentration artefact: it is a book that trades itself to a loss. `FETCHED`, `U1.json :: bots.Apex_QuoteLadder.cost` and `:: concentration`.

### 1.4 The bot that could not be placed, which is a finding rather than a gap

`Apex_GoldTrend` names its own instrument in source: `input string InpSymbol = "XAUUSD";` at `mql5/Apex_GoldTrend.mq5:99`. A US500 chart therefore did not put it on US500, and the 971 trades it produced are gold trades.

U1 recorded this and refused the number:

> `"performance": "NOT MEASURED ON US500 -- the EA names its own instrument, so a US500 chart did not place it on US500"`, with `"hybrid_net_profit_usd_not_a_us500_measurement": 1171.49`.

`FETCHED`, `out/wave_us500/U1.json :: bots.Apex_GoldTrend.totals`.

So the run exists and its `+1,171.49` must not be quoted as a US500 result. It is a XAUUSD book scored against a US500 benchmark, which is two instruments inside one ratio. `INFERRED`.

No other EA in the six binds a symbol: `grep -ohE 'InpSymbol *= *"[^"]*"' mql5/Apex_*.mq5` returns one hit, in `Apex_GoldTrend.mq5`, and the other five use `_Symbol`. `FETCHED`, this unit's command.

The consequence is direct. The bot built for the instrument class the brief contrasts with FX is the one bot that cannot be moved to a third class without changing the parameter the brief forbids changing. Its gold reading is already on the record: XAUUSD H4, 2004-2026, buy-and-hold **+291.06%**, IR **-2.9617**. `FETCHED`, `out/wave_loop/results/Apex_GoldTrend.json`.

### 1.5 Two bots had already been run on US500, and the brief says otherwise

The brief states that US500 "appeared exactly once in this programme" and that "no bot has ever been measured on it". The records show two prior scored runs, and they matter because they agree with this wave.

| prior run | bot | window | trades | net USD | drawdown |
|---|---|---|---:|---:|---|
| `out/wave_polish/H4.json` | `Apex_FadeExtreme` | US500 D1, 2024 | **694** | **+683.47** | 506.26 (4.68%) |
| `out/wave_polish/H1.json` | `Apex_QuoteLadder` | US500 D1, 2024-2025 | **529** | **+691.02** | 1,312.59 (12.08%) |

`FETCHED`, both records. Neither carried an information ratio, both were one to two year windows, and both were run to verify a fill-mode fix rather than to measure a strategy, so neither is a candidate result.

Two things follow. **The reproduction is exact**: U1's 2024 reading for FadeExtreme is 694 trades and +683.47, identical to H4's independent pass, which is evidence the grid is faithful rather than a second measurement that happens to agree. **And the shape was already visible**: +683.47 on a 10,000 deposit is +6.83% in a year when the index rose **25.17%** (this unit's read of the M1 bars), a shortfall of 18.3 points. That is one year and the two books were not run at a common exposure, so it is not an information ratio; it is the same sign the nine-year panel reports, visible in the prior run that nobody had scored. `INFERRED`.

---

## 2. What the comparison can and cannot carry

**The statistic matches; the sample size does not.** Both sides are annual ratios over 28 and 9 observations respectively. An annual ratio on nine points has a wide interval, and it is a weaker reading than the same number on twenty-eight. That is a difference in evidence, not in definition, and it is why no ranking is offered here between a 9-point and a 28-point number. `INFERRED`.

**The charges differ by a factor of 19 to 39, and one side carries an impact term the other does not.** The FX figure of 22.185 bps per position change is spread plus impact at 1M notional. US500's 0.5746 bps is the spread field of its own M1 history with no impact term, and `Model=1` cannot simulate intrabar slippage either. U1's own words: `"cost is PER BASKET. 22.185 bps is the FX basket's measured figure ... US500's is a different instrument and is charged here from its own feed"`. `FETCHED`, `U1.json :: cost.comparison`.

**The recorded US500 at-cost figures appear to charge the spread twice, and this is flagged rather than used.** U1 measures the charge from the same history the tester ran on, and the FX programme's own convention states that `"the tester's own spread is ALREADY in those fills, so this overlay is an ADDITIONAL stress"` (`out/wave_alpha/A2.json :: cost_model.applied_to`). If that convention holds for US500, then `net_usd_at_measured_cost` subtracts a spread the fills already paid. That would make those figures a stress case rather than the instrument's true charge. This unit could not resolve it from the records, and it matters for exactly one bot (`QuoteLadder`, whose gross reading crosses zero). `UNVERIFIED`, and the reason the `charge removed` column exists in 1.2 rather than being assumed away.

**The windows are different markets.** 28 years of a pair that ended where it started against 9 years of an index that tripled. `FETCHED`.

**The comparison supports sign, and gaps larger than the confounds.** It does not support a claim that one instrument is better by a measured margin, and none is made. `INFERRED`.

---

## 3. Whether the instrument is the constraint

### 3.1 What would have settled it, and what was found

The hypothesis was that an instrument with a different session structure, different volatility behaviour and a different price scale might suit rules built on a mean-reverting pair. That predicts one of: a sign flip in the information ratio, a bot that clears the gate, or an improvement that survives a fair cost footing.

| what the hypothesis predicted | what was measured |
|---|---|
| at least one US500 IR becomes positive | **none at a usable charge**: `QuoteLadder` reads `+0.1463` only with a 1.15 bps round-trip charge removed from 34,411 trades, and `-1.0981` at the charge |
| a bot clears the gate | **none**: `positive_information_ratio` fails first and the gate is conjunctive |
| the best bot improves on a fair footing | **the opposite**: on tester fills only, US500 is worse for all four bots with both readings |
| rules built for a trending instrument do better on one | **`GoldTrend` is already on a trending instrument** (XAUUSD, benchmark +291.06%) and reads **-2.9617**; it could not be moved to the index at all |

`FETCHED` for every cell, `INFERRED` for the summary.

### 3.2 The instrument moves the firing rate, not the sign

This part is new, and it is worth stating precisely because it is the opposite of "nothing happened".

| bot | trades on its FX instrument | per year | trades on US500 | per year | ratio |
|---|---:|---:|---:|---:|---:|
| `Apex_ExecutionAC` | 3,386 over 28y | 121 | 9 over 9y | 1 | **0.008x** |
| `Apex_VolExpansion` | 433 over 28y | 15 | 2,108 over 9y | 234 | **15.1x** |
| `Apex_SessionBreak` | 5,922 over 28y | 212 | 1,942 over 9y | 216 | 1.02x |
| `Apex_FadeExtreme` | 11,721 over 28y | 419 | 5,313 over 9y | 590 | 1.41x |
| `Apex_QuoteLadder` | 0 over 28y | 0 | 34,411 over 9y | 3,823 | **undefined** |
| `Apex_GoldTrend` | 2,767 over 23y | 120 | not placeable | n/a | n/a |

`INFERRED` from the per-bot trade totals in `out/wave_30y/Y1.json :: bots[].totals.trades_sum_over_measured_years` and `out/wave_us500/U1.json :: bots[].totals.trades`.

Five rules, five different responses to the same change of instrument, spanning three orders of magnitude and one case that goes from never firing to firing 3,823 times a year. The instrument is not inert with respect to these rules: it decides whether they act. It does not decide whether acting pays. Every one of the five books is negative on US500, including the one that only became measurable there. `INFERRED`.

The answer to the brief's question in one sentence: **the instrument is a constraint on which of these rules can be measured and how often they trade, and it is not a constraint on whether they beat holding.**

### 3.3 The apparent improvement is the cost overlay

The three bots that "improve" in 1.2 are being compared at two different charges. FadeExtreme's FX reading is charged 22.185 bps per position change; its US500 reading is charged 0.5746. The FX record carries the same statistic at three charges, so the decomposition can be done on measured numbers rather than argued.

| bot | FX at 22.185 | FX at 5 | FX at 0 | move from 22.185 to 0 | US500 at 0.5746 |
|---|---:|---:|---:|---:|---:|
| `Apex_FadeExtreme` | -6.1766 | -2.7737 | -0.4031 | **+5.7735** | -1.3056 |
| `Apex_SessionBreak` | -7.6467 | -1.9597 | -0.2396 | **+7.4071** | -0.9506 |
| `Apex_ExecutionAC` | -1.4059 | -1.1864 | +0.1876 | **+1.5935** | -0.8221 |
| `Apex_VolExpansion` | -0.2901 | -0.1037 | -0.0435 | +0.2466 | -0.9681 |

`FETCHED`, `out/wave_alpha/A2.json :: per_bot[].ir_vs_buyhold`.

The cost overlay alone moves FadeExtreme's ratio by 5.77 and SessionBreak's by 7.41, which is the same order as, and larger than, every "improvement" the cross-instrument table appears to show. So the movement between the FX column and the US500 column is not evidence about the venue. What survives the decomposition is the comparison in the previous section, on tester fills only, where US500 is worse for all four. `INFERRED`.

This is the same defect the programme recorded on a construction change, in a different place: a lever that improves one number while another degrades has not improved the rule, and here the lever is the charge rather than the instrument. `INFERRED`.

### 3.4 What a positive number would have been worth, and the one that exists

Within the five US500 measurements there is no positive net, and there is one positive-year count above half (`FadeExtreme`, 4/9) on a book that still loses 2,615.86, because its four positive years are smaller than its five negative ones. `FETCHED`.

A positive net would not have been a pass in any case. A book that returns less than the index over the window has a negative mean active return, and therefore a negative information ratio, which is the condition the gate tests. The programme recorded the same shape on the books (`docs/WAVE_PORTFOLIO_VERDICT.md` section 3.5: an information ratio of `-0.2664` on a `+23.6%` net). This wave adds a bot-level instance of that arithmetic and no exception to it. `INFERRED`.

---

## 4. The honest paragraph

**The instrument changes the size of the failure and not its direction, and that closes the last class of configuration on this host.**

The fleet has now been measured on every instrument class the terminal holds history for: currency pairs (EURUSD, GBPJPY), a metal (XAUUSD), and an equity index (US500). No bot's US500 information ratio is positive at any charge, and the one FX reading that is positive at zero overlay (`ExecutionAC`, `+0.1876`) reads `-1.4059` at the charge the programme applies. On the closest like-for-like footing available, US500 is worse than the bot's own instrument for all four bots that have both readings, by between 0.65 and 1.01 in the ratio, and the three apparent improvements are the difference between a 22.185 bps impact overlay and a 0.5746 bps spread charge. There is no instrument this host holds, outside the currency pairs already traded, on which these rules produce a positive information ratio or a gate pass. The three symbols the fleet has not traded (GBPUSD, USDCHF, USDJPY) are currency pairs, the class two of these bots have already been measured on twice, so running them would measure that class again rather than test it.

What that closes is the instrument axis, on the same terms as the earlier waves closed construction and arrangement: not by argument, but by measuring it and finding the same sign at the end. Twelve waves measured every candidate alone and none cleared, the corrected gate in `docs/REBASED_RANKING.md` removed the one pass that had stood, the portfolio wave found no arrangement that beats its best member, and this one finds no venue that flips a sign. `docs/WAVE_PORTFOLIO_VERDICT.md` section 6 carries that count.

What it does not close is the rule. These books lose to holding on a mean-reverting pair, on a trending metal, and on an index that tripled, and the one book whose gross reading is near zero against the index pays 20 percentage points a year in spread to discover it. That is a finding about construction, repeated across three instruments. The next lever is data the host does not have: a feed that prices the intrabar path and market impact, so the cost term stops being a declared overlay and starts being a measurement, and index history deeper than 2018 so the window stops being nine years of a rising market. Neither is on this machine. Until one is, substituting another instrument on this host measures the same thing again.

---

## 5. What this closes, and what must not be read as closing

**Closes: the instrument-class axis, for the classes the host can price.** `FETCHED` for the class list, from the terminal's own history directory: `EURUSD`, `GBPJPY`, `GBPUSD`, `USDCHF`, `USDJPY`, `XAUUSD`, `US500` (seven symbol directories under `.../MetaTrader 5/Bases/MetaQuotes-Demo/history/`; the tester's own base carries six, without `USDCHF`). Four of the seven have now been traded by the fleet.

**Does not close: the server's full instrument catalogue.** The terminal's symbol table (`Bases/MetaQuotes-Demo/symbols/symbols-10013122864.dat`, 5.5 MB) is not readable as text and this unit could not decode it, so whether the demo server lists instruments beyond these seven is **UNVERIFIED**. The claim this document supports is about the symbols the host holds history for, not everything the server could serve.

**Does not close: a cost model that is measurement rather than convention.** Every number is `Model=1`, 1-minute OHLC, bar-modelled, confirmed independently by the tick density in 1.1. The FX side carries an impact overlay estimated at 1M notional; the US500 side carries a spread charge and no impact term; the two may double-charge the spread relative to the tester's fills (section 2). Every negative total is therefore a lower bound under a stated convention, and the cost comparison between the two instruments is a comparison of conventions as much as of venues. `FETCHED` for the conventions, `INFERRED` for the direction.

**Does not close: the deflation and PBO conditions on US500.** U1 measured net, drawdown and the information ratio. No deflated Sharpe and no PBO were computed for any US500 run, so those two conditions are **NOT MEASURED** on this instrument, not failed. The gate cannot pass because `positive_information_ratio` fails and the gate is conjunctive, but the reason it fails here is one condition, not four. `FETCHED`, `U1.json` carries no deflation or PBO field.

**Does not close: a held-out split on US500.** The run is a contiguous full-window read, 2018-2026. No rule was frozen before it and no DEV/TEST boundary was declared. No window is virgin: `out/wave_polish/H1.json` and `H4.json` both ran bots on US500 in 2024, and this wave read the same instrument again. The protocol is a discipline, not a claim of clean out-of-sample data. `FETCHED` for the prior runs, `INFERRED` for the reading.

**Does not close: `Apex_ExecutionAC` as a strategy.** Nine trades in nine years is not a measurement of an entry rule. It is recorded as **NOT MEASURED as a strategy on US500**, and its `-0.8221` is not used in any conclusion above. `FETCHED` for the count, `INFERRED` for the exclusion.

---

## 6. NOT MEASURED, listed rather than implied

Each of these is an absence with a stated cause. None is a zero.

- **`Apex_GoldTrend` on US500.** The EA binds `InpSymbol = "XAUUSD"` at `mql5/Apex_GoldTrend.mq5:99`; a US500 chart still traded gold. The 971 trades and +1,171.49 are a gold book and are not scored. `FETCHED`, `U1.json :: bots.Apex_GoldTrend.totals`.
- **`Apex_QuoteLadder`'s FX information ratio.** Zero trades in 28 years, so no costed figure exists. `None` here is NOT MEASURED, never 0. `FETCHED`, `out/wave_30y/Y1.json :: bots.Apex_QuoteLadder.totals`.
- **US500's 2017.** The tester returned no report, so 2017 is MISSING in every bot's record. The host does hold M1 bars for 2017 (`2017.hcc`, 183,208 M1 bars with a spread field per `U1.json :: cost.per_year`), so this is an absence in the tester's served history, not an absence of price data. `FETCHED` both sides, `INFERRED` the distinction.
- **US500 before 2018.** 2015 and 2016 returned 258 and 5,693 bars at 0.0667 and 0.0657 ticks per bar-minute: bars without M1 data behind them. Excluded as NOT MEASURED rather than used as years. `FETCHED`.
- **`Apex_ExecutionAC` as a strategy on US500.** 9 trades over 9 years. `FETCHED`.
- **Deflated Sharpe and PBO on US500, all bots.** Not computed by any unit. `FETCHED` (absent from `U1.json`).
- **An impact term for US500.** The charge is the spread field plus nothing. No market-impact estimate exists for the index at any notional. `UNVERIFIED`.
- **`out/wave_us500/U2.json` as a cross-instrument comparison.** The record this unit read, at 09:50, carries `comparison_status: "BLOCKED ON U1"` and every US500 cell set to `null`. U1 landed at 10:42, after that write. Section 1.2 is therefore **this unit's** comparison of the two records, not U2's. `FETCHED` for U2's state, `INFERRED` for the table.

---

## 7. Limits

**The US500 panel is five bots, and the usable overlap is three.** `Apex_GoldTrend` cannot be placed on another instrument, so it has no US500 reading. Of the five that do, `Apex_ExecutionAC` is not measurable as a strategy there (9 trades) and `Apex_QuoteLadder` has no FX counterpart (0 trades). That leaves three bots with a usable reading on both sides: FadeExtreme, SessionBreak, VolExpansion. `INFERRED` from 1.2 and 1.3.

**Nine years against twenty-eight, in a rising market.** The US500 window begins in 2018 because the tester serves nothing usable before it, and buy-and-hold over it returned +187.91%. That is a harder alternative than any FX benchmark here, and it is also a different market regime. `FETCHED` for the figures, `INFERRED` for the asymmetry.

**Bar-modelled throughout, so every loss is a lower bound.** `Model=1` on every pass, confirmed at 3.46 to 3.98 ticks per bar-minute. `FETCHED`.

**One instrument, one window, one cost convention, per bot.** That is the programme's standing warning and it applies here: one instrument and one window support no claim about an edge, and in this case they do not support a positive return either.

**The three-symbol tail is untested.** GBPUSD, USDCHF and USDJPY are held by the host and have not been run through the fleet. This document argues they are the class already measured twice, which is a claim about class, not a measurement of those symbols. `INFERRED`.

**The charge-removed column is an approximation.** It redistributes U1's total charge evenly across nine years and recomputes the ratio, which moves the standard deviation as well as the mean. Its purpose is to show that the gaps in section 3.3 are larger than the confound, not to supply a corrected reading. `INFERRED`.

**`UNVERIFIED`.** That the spread field in the US500 M1 history is the spread the fills actually paid. It is the broker's own recorded spread on the same history the tester ran on, but no unit compared it against a decoded deal list, and the direction of a bar-model error is known while its size is not. The same applies to whether U1's charge double-counts it.

---

## 8. Reproduce

U1's instrument probe and the six-bot grid:

```
cd /Users/ahmedhassan/knowledge/mql5-bots
env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 tools/run_us500.py
bash ~/knowledge/mt5-install/tester_lock.sh bash out/wave_us500/run_pass_us500.sh <EA> US500 <minutes> <from> <to> <out.htm>
```

One bot-year read back from the report rather than from the record:

```
env -u PYTHONPATH /usr/bin/python3 -c "
import re
s=open('out/wave_us500/reports/Apex_FadeExtreme_US500_2024.htm','rb').read().decode('utf-16')
t=re.sub('<[^>]+>',' ',s); print(re.sub(r'\s+',' ',t)[:400])"
```

The benchmark, from the instrument's own M1 history rather than from a report:

```
env -u PYTHONPATH /usr/bin/python3 ~/.hermes/cache/scratch/u3/bh3.py
# 2018-01-01..2026-10-20: +187.88%   (U1's own figure: +187.91%)
```

The two agree to 0.03 percentage points, which is the year-end convention rather than a different series.

The charge-removed column is one calculation per bot, and this is the whole of it:

```
# annual active return = net_profit/10000 + (charge/measured_years)/10000 - buyhold_pct/100
# IR = mean(active)/stdev(active), the same construction the two records use
env -u PYTHONPATH /usr/bin/python3 -c "
import json,statistics as st
u=json.load(open('out/wave_us500/U1.json'))['bots']
for b,v in u.items():
    g=v['per_year']; n=len(g); ch=v['cost']['charge_usd']
    if not ch: continue
    a=[r['net_profit']/1e4+(ch/n)/1e4-r['buyhold_pct']/100 for r in g.values()]
    print(b, round(st.mean(a)/st.stdev(a),4))"
```

The activity ratios in 3.2 are `trades_per_year_us500 / trades_per_year_fx` on the fetched trade counts, and nothing else.

**Disk.** 1,058,504 KB available on `/System/Volumes/Data` when this unit started and 4,901,796 KB when the document was finalised, the difference being a sibling's reclamation of the tester log directory mid-wave. The low point observed during the run was **268,352 KB**, at which point the tester was writing 7 MB reports; a sibling freed the space before it became binding. `FETCHED` from `df -k` at four points during the work.

**The canonical gate.** `env -u PYTHONPATH /usr/bin/python3 -m pytest`, on the tree as delivered with the siblings' files present and no unit writing during the run:

> **3372 passed, 11 skipped, 1 xfailed in 554.58s (0:09:14)**, exit 0

`FETCHED`, the run's own summary line, recorded verbatim in `out/wave_us500/U3.json :: suite`.

Two earlier runs of the same command are recorded because both went red and both are instructive. The first reported **1 failed, 3370 passed** at 10:36 to 10:52 on `tests/test_deflator_call_sites.py`, naming `src/mql5bots/premia/seasonality.py:932`; that file's mtime is **10:48**, inside the run, and the settled file passes `units=df.SHARPE_UNITS_PER_PERIOD` at that line, with the module at **15 passed** on a re-run. The second reported **1 failed, 3371 passed** and named exactly one changed record, `out/wave_us500/U3.json`, which was written by this unit while that run was in flight. Both are the guards doing their job on a shared tree: one caught a half-written source file, the other caught a record written under it. The clean run is the third, started after this unit's last write, which is why it is the one quoted as the gate state and the other two are kept rather than dropped. `FETCHED` for all three summary lines, the mtime and the re-runs; `INFERRED` for the attribution.

**The brief's baseline of 3257 passed is stale by 115 tests**, which is what the sibling units added while this wave ran. `INFERRED` from the two summary lines.

---

This document was generated by AI agents. Every figure traces to a record under `out/`, to a report under `out/wave_us500/reports/`, or to the computation named in section 8; verify before external use. No revenue, customer or capacity figure appears here. The 14 bots are withheld and no performance claim is made.
