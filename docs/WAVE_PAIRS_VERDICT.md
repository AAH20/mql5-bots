# WAVE_PAIRS verdict

Generated: 2026-10-20 | Unit T3 | Grounding: the records at `/Users/ahmedhassan/knowledge/mql5-bots/out/`, the served MT5 history at `.../bases/MetaQuotes-Demo/history/`, and the commands in section 7.

**The 14 bots stay WITHHELD. This document promotes nothing and makes no performance claim.** A net or an information ratio quoted here is a measurement of a book on a historical window. It is not a forecast.

Labels: **FETCHED** is read out of a named record unmodified. **MEASURED** is this unit's own computation, with the command given. **INFERRED** is arithmetic or a causal reading of fetched values, with the operands named. **UNVERIFIED** is a claim this unit could not confirm, with the reason. `None` is NOT MEASURED, never 0.

---

## 0. What landed, and what did not

The sibling records `out/wave_pairs/T1.json` (GBPUSD, USDJPY) and `out/wave_pairs/T2.json` (USDCHF, SNB) are **absent at the time of writing**. Their runners exist and launched at 20:45 (`out/wave_pairs/run_pass_pairs.sh`, `out/wave_pairs/run_pass_usdchf.sh`). At 20:59 the directory holds five probe cells in `T1_progress.jsonl` and four `.htm` reports, all for the 2026 calendar year, and no delivered record for either unit. `FETCHED` (directory listings at 20:44, 20:45, 20:58 and 20:59).

So the answer to the question this wave was built to answer is:

> **GBPUSD, USDJPY and USDCHF changed nothing that can be stated, because no full-window measurement of them exists.** Eighteen bot-instrument cells are unwritten. Five single-year probe cells exist and section 1.4 reports them with the limits they carry. `NOT MEASURED` for every window reading, with the reason being an absent record and not an absent instrument.

That distinction carries the rest of the document, so it is worth being exact about it. Section 3 shows the data for all three pairs is on this host and, for the SNB year, is dense M1. The missing thing is a run, not an input. What follows is therefore the verdict on what the records support today, with every row that waits on a sibling marked as waiting.

---

## 1. What the three pairs changed, per bot

### 1.1 The row that exists, and the row that does not

| bot | FX instrument, window | FX IR at 22.185 bps | US500 IR, 2018-2026 | US500 IR, tester fills only | GBPUSD / USDJPY / USDCHF |
|---|---|---:|---:|---:|---|
| Apex_FadeExtreme | EURUSD, 1999-2026 (28y) | -6.1766 | -1.3056 | -1.0762 | NOT MEASURED |
| Apex_GoldTrend | XAUUSD, 2004-2026 (23y) | -2.9617 | none (unplaceable) | none | NOT MEASURED |
| Apex_VolExpansion | GBPJPY, 1999-2026 (28y) | -0.2901 | -0.9681 | -0.8984 | NOT MEASURED |
| Apex_SessionBreak | EURUSD, 1999-2026 (28y) | -7.6467 | -0.9506 | -0.8885 | NOT MEASURED |
| Apex_ExecutionAC | EURUSD, 1999-2026 (28y) | -1.4059 | -0.8221 (9 trades) | -0.8219 | NOT MEASURED |
| Apex_QuoteLadder | EURUSD, 1999-2026 (28y) | None (0 trades) | -1.0981 (34,411 trades) | +0.1463 | NOT MEASURED |

`FETCHED`: the FX column is `out/wave_alpha/A2.json :: per_bot[].ir_vs_buyhold` at the programme's declared FX charge of 22.185 bps per position change, with the windows from `out/wave_30y/Y1.json`. The US500 column is `out/wave_us500/U1.json :: summary_table`. The like-for-like column is `out/wave_us500/U3.json :: per_bot[].us500.ir_at_charge_removed`, which is U3's arithmetic on U1's charge of 0.5746 bps per change, and is `INFERRED`.

The two cost figures are not comparable and the middle columns say so. The FX reading carries a 22.185 bps overlay that `out/wave_alpha/A2.json` itself describes as an ADDITIONAL stress applied on top of tester fills which already contain the spread; the US500 reading carries a 0.5746 bps spread charge with no impact term. U3 records that pairing as a possible double charge on the FX side. A cross-instrument comparison at those recorded charges compares two cost models, not two instruments, which is why the like-for-like column exists: it is the same tester fills on both sides with neither overlay.

### 1.2 What the one measured instrument changed, and what that answers

Instrument change was measured once in this programme, on US500. Three things moved, and only one of them is a change in kind. `FETCHED` (U1, U3).

**Measurability moved.** `Apex_QuoteLadder` fires 0 times in 28 years on EURUSD and 34,411 times in 9 years on US500, because its ladder sits 5,867 bps away from price on a 1.10 instrument. That is the only case where a new instrument turned an unmeasurable rule into a measurable one. `FETCHED` (U3 `per_bot`).

**The benchmark moved, and it moved against the bots.** US500 buy-and-hold returned +187.91% over the 2018-2026 window; EURUSD buy-and-hold returned -4.61% over 1999-2026. A rule that sits flat part of the time has an easier comparator on EURUSD than on an index that quadrupled, so an identical rule scores worse on US500 for a reason that has nothing to do with the rule. `FETCHED` (U1 `buyhold_control`, U3 `per_bot[].fx.buyhold_total_return`).

**The sign did not move.** On the like-for-like footing, four of the four bots with both readings are worse on US500 than on their own FX instrument. None of the five placeable bots produced a positive information ratio there. `FETCHED` (U3 `per_bot[].comparison.gap_on_tester_fills_only`).

So for US500 the honest sentence is: **nothing changed in kind, and one thing changed in measurability.** The instrument did not rescue a rule and did not turn a loser into a winner. It made one rule testable and it raised the bar every other rule had to clear.

That is the answer this unit can defend for GBPUSD, USDJPY and USDCHF by inference from the same mechanism, and it is labelled as inference because it is not a measurement:

- GBPUSD and USDJPY are the same asset class as EURUSD and GBPJPY, whose readings are above. A class that produced no positive information ratio twice does not become a different class by changing the pair. `INFERRED`.
- USDCHF carries the one property none of the measured instruments has: a single day on which the price path left the range a stop can operate in. That is a fact about the risk layer and not about the signal, and section 2 treats it as such. `INFERRED`, and it is the reason a USDCHF row would be worth more than a fourth currency pair.

An inference from class is not a measurement of the pair, and this document does not upgrade it. If GBPUSD behaves differently in kind from EURUSD, nothing here would show it.

### 1.3 One thing the FX column already settles

At 0 bps only `Apex_ExecutionAC` turns positive (+0.1876), and it loses that on any charge above zero. The four others that have a reading are negative gross of cost: -0.4031, -0.9130, -0.0435, -0.2396. `Apex_QuoteLadder` has no reading at all because it never traded. `FETCHED` (U3 `per_bot[].fx.ir_at_0_bps`).

So the sign of the fleet's FX result is not a cost artefact. Removing cost entirely does not produce a positive reading for five of six bots. A new pair cannot change that by being cheaper, because the cost is already zero in that column.

### 1.4 The only cells that exist, and what they can and cannot say

T1's probe phase wrote five cells to `out/wave_pairs/T1_progress.jsonl` and four reports to `out/wave_pairs/reports/` before this document closed. They are reproduced here because they are the only measurement of the three pairs that exists, and they are bounded on every side that matters. `FETCHED` (the progress file and the four `.htm` reports, 20:59).

| bot | pair | year | trades | net USD | bars | ticks per bar-minute |
|---|---|---|---:|---:|---:|---:|
| Apex_FadeExtreme | GBPUSD | 2026 | 358 | -112.03 | 4,959 | 3.9761 |
| Apex_FadeExtreme | USDJPY | 2026 | 274 | -160.50 | 4,960 | 3.9709 |
| Apex_VolExpansion | GBPUSD | 2026 | 120 | -267.75 | 4,959 | 3.9761 |
| Apex_QuoteLadder | GBPUSD | 2026 | 0 | 0.00 | 4,959 | 3.9761 |
| Apex_QuoteLadder | USDJPY | 2026 | MISSING | MISSING | none | none |

What they show, and no more: both bots that fired lost money on both pairs in that one year, and `Apex_QuoteLadder` did not fire on GBPUSD, which is the same behaviour it shows on EURUSD and is the reason its FX reading is `None`. `Apex_QuoteLadder` on USDJPY returned NO REPORT, which is MISSING and not a loss.

What they cannot say. One calendar year is not a window, so there is no information ratio, no positive-year ratio and no comparison to buy-and-hold. No per-instrument cost is charged on these cells. They are a progress file written by a running unit, not a delivered record, so a later revision of T1's own record supersedes every number in the table. A five-row sample of one year cannot establish anything about a pair, and nothing in section 3 or section 4 rests on it. `INFERRED` as to the class reading, `UNVERIFIED` as to finality.

---

## 2. The SNB stress test, and what it says about the risk layer

No bot was run on USDCHF, so **no fill, no gate firing and no account survival is measured here.** Those are `NOT MEASURED` and `out/wave_pairs/T2.json` is the only path to them. What follows is the price path the served history holds, and the arithmetic of the risk layer that path runs into. The path is a fact about the data. The arithmetic is a fact about the code. Neither is a measurement of a fill, and the difference is the point of this section.

### 2.1 The path, as the served M1 history holds it

Read from `USDCHF/2015.hcc` (44,234,388 bytes, served 20:46 today) with a reader that does not impose a start-date band, command in section 7. `MEASURED`.

| quantity | value |
|---|---|
| unique M1 bars, 2015 | 367,506 |
| trading days in the file, 2015 | 258 (EURUSD's 2015 file holds 259) |
| 2015-01-15 bars | 1,187 |
| day open | 1.01853 |
| day high | 1.02197 |
| day low | 0.81889 at 12:01 server |
| day close | 0.89031 |
| open to low | -1,996.4 pips, -19.60% |
| open to close | -1,282.2 pips, -12.59% |
| largest single M1 range | 694.9 pips at 11:56 server |
| the 11:30 bar | O 1.02175, H 1.02189, L 0.99408, C 0.99408, 278.1 pips |
| largest close-to-close one-bar move | -678.6 pips, 11:33 to 11:38 |

The last pre-announcement bar (11:29) has a 1.2-pip range and closes at 1.02174. The 11:30 bar opens at 1.02175 and closes at its own low, 0.99408. The floor broke inside that minute on the server's clock.

**Two holes sit inside the event.** Between 11:33 and 11:54 there are 18 missing minutes, in three runs (11:34 to 11:37, 11:39 to 11:42, 11:44 to 11:53), and the largest close-to-close one-bar move on the day is the 678.6-pip step across the first of them. The served day also ends at 20:06 instead of 23:59. And **2015-01-16, the following trading day, is absent from the file entirely**: EURUSD holds 1,440 bars for that Friday and USDCHF holds none. `MEASURED`.

That the data is here matters for the verdict. The binding constraint on an SNB test is not the host's history: 367,506 M1 bars for the year, a full pre-event baseline, and 258 days. It is the run that has not been written.

### 2.2 A brief figure this measurement corrects

The wave brief states that USDCHF "gapped roughly 30% in minutes". The served history does not support that figure for USDCHF. Measured, USDCHF fell 19.60% from the day's open to its low and closed 12.59% lower. `MEASURED`.

The 30% figure is the magnitude of the CHF shock at the pegged cross the brief itself names, EURCHF. **EURCHF is not one of the seven symbols this host carries** (`FETCHED`, history directory listing), so this unit cannot measure it and does not put a number on it. What can be said from the measurements here is that the pair the host does carry moved about two thirds as far as the figure the brief quotes. The brief's 30% is therefore `UNVERIFIED` as to USDCHF and `NOT MEASURED` as to EURCHF, and attaching it to USDCHF is not supported by the data on this host.

This does not weaken the test. A 19.60% move in one session on a pair whose stops are 30 pips is enough to break every gate in the fleet. It changes what the test is evidence about: USDCHF measures the dollar leg of a franc shock, not the collapse of a peg.

### 2.3 The risk layer, and why the fill is its finding

Every protection in the fleet is one of two kinds: a price-distance instruction, or an observation taken after the loss. `FETCHED` (`src/mql5bots/risk_governor.py`, `src/mql5bots/portfolio_governor.py`, `src/mql5bots/core.py`).

- `RiskLimits` sets `max_risk_per_trade = 0.01`, `max_drawdown = 0.20`, `max_daily_loss = 0.05`, `max_lot = 1.0`. `FETCHED`.
- Sizing is `lots = equity * risk_per_trade / (stop_distance * lot_value_per_point)` (`core.position_size`, line 231-232). The position is INVERSE in the stop distance: a tighter stop buys a larger position. `FETCHED`.
- The drawdown gate closes an open position when the limit trips (`risk_governor` docstring, "CLOSES an open position when the drawdown gate trips"). It acts on a breach that has already been realised in equity. `FETCHED`.
- `portfolio_governor` adds a kill-switch that latches on portfolio drawdown, and a cap on summed open risk. Both are evaluated against observed equity, not against a gap that has not printed yet. `FETCHED`.
- The MQL5 EAs that produced every tested result do not call `core.position_size`. They hand-roll an equivalent (`RiskBasedLots` plus `MarginCapLots`) capped at 90% of free margin with a floor at `SYMBOL_VOLUME_MIN`. `FETCHED` (the xfail text of `tests/test_chassis_contract.py::test_every_entering_ea_routes_its_size_through_the_shared_header`, read out of this unit's own gate run). The 10% free-margin allowance is a commission, swap and gap buffer, and 10% of free margin is not a bound on a 19.60% intraday move. The arithmetic below uses the Python helper's rule because it is the one stated as a contract; the EA's version differs in the cap and not in the exposure.

The arithmetic that follows, on the measured path, at a $10,000 deposit and a 30-pip stop. `INFERRED`, operands named:

| quantity | value |
|---|---|
| lots at 1% risk, 30-pip stop | 0.33 |
| loss on that position across the measured 1,996.4-pip move | $6,588, 65.9% of equity |
| loss at `max_lot` 1.0 for the same move | $19,964, 199.6% of equity |
| the 20% drawdown limit in cash | $2,000 |
| the day's move as a multiple of a 30-pip stop | 66.5x |
| largest single M1 range as a multiple of a 30-pip stop | 23.2x |
| the 11:30 bar as a multiple of a 30-pip stop | 9.3x |

(The lot value is taken at 100,000 USD per 1.0 of price per lot and ignores the CHF conversion, which would raise the dollar loss slightly. The figure is therefore conservative in the direction that flatters the risk layer.)

A stop at 1.01874, 30 pips under the pre-event price, is a stop inside a bar whose range is 278.1 pips. Under the broker's fill convention the stop triggers at 1.01874 and fills at the next available price, which the M1 record bounds at 0.99408 and then 0.93651. That is a skip of 246.6 pips (8.2x the stop distance) at best and 822.3 pips (27.4x) at the next bar. `INFERRED` from the measured bars and the standard stop-order convention.

**Three consequences, and they are about the machinery.**

1. **Risk per trade is 1% only if the stop is honoured at its price.** The stop is an instruction to the broker. It is not a bound on the loss, and nothing in the fleet treats it as one: there is no size cap computed from a worst-case gap, and no instrument-level limit that anticipates one.
2. **The sizing rule is largest exactly where the risk is largest.** Because lots scale as 1/stop_distance, the pair on which a 30-pip stop is plausible is the pair that gets a 0.33-lot position, and the same 1% budget on a 5-pip stop would propose a 2-lot position that `max_lot` then truncates at 1.0, which is 199.6% of equity at risk on the measured move. The cap that binds is `max_lot`, and `max_lot` is a notional convention rather than a risk limit.
3. **Every gate in the layer is downstream of the loss.** The drawdown halt, the daily-loss halt and the kill-switch all read equity after the fill. A gap that clears the drawdown limit in one fill is therefore recorded as a breach, not prevented as one.

So a stop that fills hundreds of pips away is a measurement of the risk layer. It says nothing about any signal. The bot's entry rule, its exit rule and its parameters are identical in the two cases where the stop fills at its price and where it does not, and the difference in the P&L between those two cases is produced entirely by the gap, the stop distance and `max_lot`, none of which the signal chooses. `INFERRED` from the code above.

### 2.4 Whether any gate fired, and whether any account survived

`NOT MEASURED`, both, with the reason being the absent `out/wave_pairs/T2.json`. This unit ran no tester pass on USDCHF, and section 2.3 is arithmetic on the measured path, not a run. A reader who wants those two answers needs the run, not a stronger argument.

### 2.5 What `Model=1` prevents concluding

Every tester run in this programme is `Model=1`, 1-minute OHLC, bar-modelled. `FETCHED` (the feed line of `out/wave_us500/U1.json`, `out/wave_30y/Y1.json`, and the brief's own iron rule).

Within a minute the model has four numbers, O, H, L and C. It has no sequence. The 694.9-pip bar at 11:56 is four numbers, and the tick path that produced them is not in the feed. So a modelled fill inside that bar is a choice the engine makes among the bar's prices, and the record above shows how wide the choice is: the same stop, one bar apart, 246.6 pips of skip or 822.3, depending on which price the engine fills at.

**A fill produced under `Model=1` is therefore a modelled fill and must never be presented as the measured gap.** What that prevents concluding, in both directions:

- It cannot establish the real slippage magnitude. The data does not contain the path, so any number read off a modelled fill is a statement about the engine's fill convention, not about the market.
- It cannot establish that an account survived, and it cannot establish that one failed. A modelled fill that happens to land inside the drawdown limit proves nothing about a real fill, and a modelled fill that lands outside it proves nothing either.
- It cannot be used to compare the SNB day against an ordinary day's slippage, because on an ordinary day the choice inside the bar is one or two pips wide and on this day it is hundreds. The model's error is a function of the bar's range, so it is largest exactly where the test is trying to look.

What `Model=1` does not prevent concluding: that the price path contained a bar whose range was 23.2x a 30-pip stop, that 18 minutes of the event window are missing from the served history, and that the following trading day is absent. Those are properties of the data and they are measured. They are enough to say the risk layer's stop discipline cannot hold on that day, and not enough to say what it cost.

---

## 3. Is the instrument set exhausted

### 3.1 Seven symbols, seven rows

The host carries seven symbols. `FETCHED`, history directory listing.

| symbol | class | history on disk | measured | window | source |
|---|---|---|---|---|---|
| EURUSD | pair | 1997-2026 | yes | 1999-2026, 28y | `out/wave_30y/Y1.json` |
| GBPJPY | pair | 1995-2026 | yes | 1999-2026, 28y | `out/wave_30y/Y1.json` |
| XAUUSD | metal | 2004-2026 | yes | 2004-2026, 23y | `out/wave_30y/Y1.json` |
| US500 | index | 2012-2026, M1-dense from 2018 | yes | 2018-2026, 9y | `out/wave_us500/U1.json` |
| GBPUSD | pair | 1995-2026 | **NOT MEASURED** | none | `out/wave_pairs/T1.json` absent |
| USDJPY | pair | 1997-2026 | **NOT MEASURED** | none | `out/wave_pairs/T1.json` absent |
| USDCHF | pair | 2015-2026 | **NOT MEASURED** | none | `out/wave_pairs/T2.json` absent |

Four measured, three not measured. The reason for the three is uniform and it is not the data: each of the three has files on disk covering the years a test would use, and USDCHF's 2015 file was measured here at 367,506 M1 bars (section 2.1). The missing item is a record.

One distinction the table keeps and the argument depends on: **a file on disk is not usable M1 history.** US500 holds files back to 2012, and U1 measured its usable window as starting 2018 because 2015 and 2016 hold 258 and 5,693 bars at 0.0667 and 0.0657 ticks per bar-minute, which is bars without M1 data. `FETCHED` (U3 `not_measured`). This unit probed M1 density for USDCHF 2015 only, and did not probe it for GBPUSD or USDJPY. So the claim for those two is that the files exist, not that their years are dense.

### 3.2 The class axis is exhausted; the symbol axis is not

This is the distinction the exhaustion claim rests on, and it survives the three unwritten rows.

**By class, every class the host holds has been measured**: currency pairs (EURUSD, GBPJPY), a metal (XAUUSD), an equity index (US500). No class is unmeasured. `FETCHED`, section 3.1.

**By symbol, three rows are open**, and they are all currency pairs. A fourth currency pair is the same class as two measured pairs. So the three open rows cannot open a new class, and no result on them would answer a question the EURUSD and GBPJPY readings left open, unless the pair differs in kind rather than in degree. Section 1.2 names the one case where that could be true and it is not a pair property: USDCHF's 2015 day, which is a fact about the risk layer. `INFERRED`.

The honest form of the claim is therefore narrower than "the instrument set is exhausted":

> **The class axis is exhausted. The symbol axis has three unwritten rows, all inside the one class that has already been measured twice, and the one of the three that could differ in kind does so through its 2015 price path rather than through its pair identity.**

That is an inference about class, and it is the strongest statement the records support while T1 and T2 are absent. If either of them lands and shows a bot with a positive information ratio on GBPUSD or USDJPY, this paragraph is wrong and the record is right. `INFERRED`.

### 3.3 What remains, and it is data the host does not have

Three items, and no run on this host produces any of them.

**A survivor-inclusive cross-section large enough to test a rank IC.** M1 measured the rank information coefficient between trailing 252-session return and the next 21 sessions at **+0.02128** over 562 non-overlapping windows, mean 31.1 names per window, standard error 0.01295, t = 1.643, 95% interval **[-0.00411, +0.04667]**. The panel it ran on has **0 exits in 48 symbols** and a median of 27.5 rankable names. `FETCHED`, `out/wave_premia/M1.json :: rank_ic`, `:: survivorship`. The interval contains zero, and no amount of work on 48 survivors narrows it, because the names that would widen the cross-section are the ones that delisted and are not in the file.

**Intraday granularity.** `Model=1` on every run in the programme. The host serves M1 bars, which is coarser than the event that matters and, on the SNB day, has 18 minutes missing across the move itself. Section 2.5 states what the missing path costs.

**Options.** The seven symbols are five spot currency pairs, a metal and an index CFD (`FETCHED`, history listing). No option contract is among them and no implied volatility surface is served for any of them. Any premium defined on an option surface is `NOT MEASURED` here, and it is not a data-cleaning problem: the contracts are not on the host.

---

## 4. The honest paragraph

Across every instrument this host carries and every premium the literature documents, **what is left that can be tested here is nothing.**

The instrument axis is answered. Four symbols measured across three classes; the three unmeasured symbols are the same class as two of the measured ones and their data is on disk awaiting a run. The one instrument that was added to the measured set this programme did not change the sign of anything; it made one rule measurable and it raised the benchmark every rule had to clear (`FETCHED`, section 1.2).

The premium axis is answered, and it was answered on the only cross-section the host has. Momentum failed as a construction, with a rank IC whose interval contains zero and a breadth sweep that could not resolve its own size axis. Low-risk inverted, and it inverted before cost, so no charge explains it. Seasonality beat its own permutation null at p = 0.0050 and then lost to its own turnover and to holding the same names, with a second half that nets 0.096% a month. Value has no fundamentals to sort on. Illiquidity and high idiosyncratic risk, which are where the surviving returns are documented to sit, have no turnover field, no spread field and no borrow, and a retail MT5 account cannot hold the book such a sort selects. `FETCHED`, `docs/WAVE_PREMIA_VERDICT.md` sections 1 to 4.

What that closes is not "the strategies have no edge". It is narrower and it is checkable: **a different instrument will not rescue these rules, and a documented premium is not reachable from this account.** Both were open questions when this wave started, both are now measured or argued from class, and neither has a run left in it on this host.

What it does not close, and cannot: whether these rules would work on a venue with a priced intrabar path and market impact, and whether the documented premia still exist in a cross-section that includes the names that died. The first needs a feed that prices the path, which this host's tester does not have under `Model=1`. The second needs a survivorship-free panel, which this corpus is not and cannot be made into. Neither is a strategy to try. Both are data to buy. `INFERRED`.

One limit on this paragraph sits in section 0 and it does not go away: three symbols are unmeasured. The class argument is what carries the verdict past them, and a class argument is an inference. If GBPUSD, USDJPY or USDCHF produces a positive information ratio when T1 or T2 lands, section 4 is wrong on its own terms and the record supersedes it. That is the correct relationship between a verdict and a record.

---

## 5. NOT MEASURED, listed rather than implied

- **Every full-window cell of GBPUSD and USDJPY.** `out/wave_pairs/T1.json` absent at 20:59. Five single-year probe cells exist and are tabulated in section 1.4; none of them carries an information ratio, a cost or a window.
- **Every cell of USDCHF, and the SNB run.** `out/wave_pairs/T2.json` absent at 20:59, and `out/wave_pairs/snb/` is empty. The 2015 data is on disk and was measured here at 367,506 M1 bars.
- **Whether any risk gate fired on 2015-01-15, and whether any account survived it.** Both need the run. Section 2.3 is arithmetic on the path, not a fill.
- **The real slippage on the SNB day.** `Model=1` has no path inside a minute, and 18 minutes of the event window are missing from the served history regardless of the model.
- **USDCHF, 2015-01-16.** The following trading day is absent from the served file. This is MISSING, not a flat day and not a loss.
- **EURCHF on any date.** Not one of the seven symbols. This is why the brief's 30% figure is `UNVERIFIED` here rather than corrected to a measured number.
- **Deflated Sharpe and PBO on US500** for all bots. `FETCHED`, `out/wave_us500/U3.json :: not_measured`.
- **`Apex_QuoteLadder`'s FX information ratio.** 0 trades in 28 years. `None`, not 0.
- **`Apex_GoldTrend` on US500.** The EA binds `InpSymbol="XAUUSD"` at `mql5/Apex_GoldTrend.mq5:99`, so a US500 chart did not place it on US500. `FETCHED`.
- **A market-impact term on any instrument.** US500's charge is the spread field with no impact term; the FX figure is one declared constant for the basket.

---

## 6. Brief corrections

Three claims in `docs/WAVE_PAIRS_BRIEF.md` do not survive the records.

| brief claim | what the records show | label |
|---|---|---|
| USDCHF "gapped roughly 30% in minutes" | measured 19.60% from the day's open to its low and 12.59% open to close. the 30% figure is the CHF shock at the pegged cross the brief names, EURCHF, which is not one of the seven symbols and is not measured here. | MEASURED for USDCHF, UNVERIFIED for EURCHF |
| "twenty-one bot-instrument cells nobody has looked at" | the FX harness holds six bots (`out/wave_30y/Y1.json :: bots`, six entries), so three pairs is eighteen cells. Twenty-one would need seven bots. | FETCHED |
| "a stop that fills thousands of pips away" | the day moved 1,996.4 pips and the largest single M1 bar is 694.9 pips. A single fill of thousands of pips requires a tick path that is not in the feed. The 1,996-pip figure is the day's move and presenting it as one fill would be the same error as presenting a modelled fill as the gap. | MEASURED for the bars, INFERRED for the fill bound |

The third correction is the one that changes the argument. The risk-layer finding does not need a thousand-pip fill. A 30-pip stop inside a 278.1-pip bar is 9.3x the stop distance on the first bar that contains it, and the sizing rule that produced the position is inverse in that stop distance. That is enough to break the layer, and it is measured rather than assumed.

Two further facts worth carrying, both `FETCHED`:

- The brief's `Model=1` direction statement is right and it was not exercised in this unit: a bar-modelled feed understates cost, so a negative is a lower bound. Section 2 adds the qualification that the understatement scales with the bar's range, so on the one day where it matters most the model is least able to answer.
- The brief asked each unit to check the brief's own figures. All three of the brief's figures this unit checked did not survive the records. A brief treated as authoritative is how a wave inherits its author's errors.

---

## 7. Reproduce

```
cd /Users/ahmedhassan/knowledge/mql5-bots

# the USDCHF 2015 M1 path, with no start-date band
env -u PYTHONPATH /usr/bin/python3 ~/.hermes/cache/scratch/t3/hcc1990.py \
  "/Users/ahmedhassan/Library/Application Support/net.metaquotes.wine.metatrader5/drive_c/Program Files/MetaTrader 5/bases/MetaQuotes-Demo/history/USDCHF/2015.hcc" 0.4 2.5 2015-01-15

# the risk layer's own constants and sizing
env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -c \
 "from mql5bots.core import RiskLimits, position_size; \
  print(RiskLimits()); print(position_size(10000.0, 0.01, 0.0030, 100000.0))"
```

**A note on the reader, and it is a defect worth carrying.** The tree's own `.hcc` reader for currency pairs is `src/mql5bots/respec/session_break.py::parse_hcc_m1`, and its record test rejects every timestamp before `1_451_606_400`, which is 2016-01-01. That band is in the code and in its docstring. Run against `USDCHF/2015.hcc` it returns **0 rows** on a 44 MB file that holds 367,506 genuine M1 bars. `MEASURED`. So a unit that measured the SNB window through this reader would record `NOT MEASURED` and be reporting its own band as an absence of data. The scratch reader named in section 7 is the same parser with the band removed, and it is what produced the numbers in 2.1.

**Disk.** `df -k /System/Volumes/Data` reported 3,376,428 KB available at the start of this unit's work and 3,413,432 KB at 20:55, while two sibling units were downloading history. Nothing here approached the pressure the brief warns about. `FETCHED`.

**The suite.** `env -u PYTHONPATH /usr/bin/python3 -m pytest` on the tree as delivered, run to completion during this unit's session while two sibling units were downloading history, exited 0 with **3372 passed, 11 skipped, 1 xfailed in 613.29s**. That is the brief's baseline to the test. This unit added no test and owns two files. `FETCHED` (the run's own summary line).

**Contamination.** Every window read here has been read before by earlier waves. 2015-01-15 and the US500 window are not held-out boundaries. The protocol is a discipline, a rule fixed before a window is read, and not a claim of clean out-of-sample data.

---

This document was generated by AI agents. Every figure traces to a record under `out/`, to the served `.hcc` history, or to a command in section 7. The 14 bots are withheld and no performance claim is made.
