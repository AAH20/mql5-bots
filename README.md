## Publisher

**Apex Growth Systems LLC** — U.S. registered company (Arizona, ACC 25121151,
formed 2026-09-14; EIN 61-2391219). Founder: Ahmed Hassan, AI Infrastructure &
Multi-Cloud Architect, CISO/GRC specialist.

This project can be incorporated in any other country around the globe when needed.

Contact: aah@a2zsoc.com | https://a2zsoc.com

# mql5-bots

An evidence programme that took four FX trading mechanisms to their statistical and economic
limits and closed all four. No certifiable alpha was found. What survives is the measurement
framework, the cost model it produced, and 63 records that each state one measurement and one
verdict.

## What this repository is

This is not a trading product and it does not claim an edge. It is an evidence programme: a set of
runnable tools, each of which answers one pre-declared question with numbers computed from real
market history, writes the answer to `out/wave_params/`, and refuses to report a quantity it could
not measure (`None` means not measured, never zero). Four mechanisms were investigated in that
frame: a session-break opening-range breakout, a daily volatility-compression breakout, the weekend
gap, and the overnight drift. Each was pushed until it either cleared a deflation bar and a cost
model, or failed one of them on its own measured numbers. All four failed, and the failure modes
are specific: a real edge capped by a statistical bound, a real edge that is too small to pay for
its own risk, a hypothesis that reversed, and a hypothesis that produced nothing. The deliverable is
the record set and the machinery that produces it, including a cost framework measured on the venue
itself rather than assumed.

## The four mechanisms, and how far each got

| Mechanism | Measured edge | How far it missed | Record |
|---|---|---|---|
| Session-break opening-range breakout | 13.375 bps net per round trip over 2,835 trades, t 5.04; 28-year book Sharpe 1.0117 net of the venue spread | Needs a per-year Sharpe of 1.2979 to 1.4380 to clear Phi 0.97; perfect decorrelation of the measured book caps at 1.1405, so the binding bar is 0.2975 out of reach | R17, R21, R44, R51 |
| Compression breakout on daily bars | 9.216 bps net headline fell to 2.263 bps (t 5.22) once 1,598 ambiguous days were deferred instead of dropped; difference 3.538 bps (t 3.94) | Phi 0.0255 against the 0.97 bar at 180 trials, 0.9445 short; in money 1.70% CAGR with Calmar 0.47 against a 2.11% break-even cash rate | R54, R58, R61, R63 |
| Weekend gap | Continuation -5.109 bps, clustered t -5.69 | The declared direction is falsified. The fade pays 4.931 bps net, which is a new hypothesis, not this one | R52 |
| Overnight drift | -0.270 bps per leg over 35,337 legs, -0.349 bps net of the venue's 0.079 bps per night, t -2.18 | Wrong sign, no bar cleared. The intraday leg of the same cycles pays +0.441 bps, so the overnight leg is the weaker half | R53 |

Both live mechanisms cleared their cost model, and neither is certifiable. The session-break edge is
closed by statistics: R51 shows the Sharpe it needs is beyond anything the programme measured on its
own window, and no amount of decorrelation closes the gap. The compression edge is closed by
economics: 2.263 bps a trade becomes 1.70% a year, below cash. One reached a bound it cannot cross,
the other reached a return it cannot spend.

## The cost framework, which is the part that transfers

Costs were measured on this venue, not imported from a model of a different asset class. Every
figure below is a measurement except where it is labelled an assumption.

| Component | Measured value | How it was measured | Record |
|---|---|---|---|
| Venue quoted spread, route 1 | EURUSD max 0.0890 bps, median 0.0 bps over 548 ticks in a 6.9-minute window | parsed from the terminal's own tick cache | R8 |
| Venue quoted spread, route 2 | EURUSD 0.7145 bps for 2019, 0.0844 bps for 2021, 0.0923 bps for 2024 | recovered from the tester's own fills by a buy-minus-sell delta estimator; 2 samples refused because the estimate came out negative | R9 |
| Overnight swap | 0.0680 bps per night on buys (304 pairs) and 0.0905 on sells (313 pairs), the 617 EURUSD pairs inside the 968 the venue logged | the venue's booked charges in its own tester deal logs, EURUSD only | R46 |
| Break-even financing | 1.6202 bps per night, 5.91% annualised, on 8.26 notional-weighted nights per round trip | nights counted from each position's own open and close timestamps | R46 |
| Slippage budget | 7.54 pips per leg pooled, 6.07 (USDCHF) to 16.15 (EURUSD) per instrument | the fractional-bar-range curve's zero crossing, converted with the programme's own unit rules | R48 |
| Context for that budget | 75x the venue's 0.11 pip quoted spread, and 28% of the 23.7 bps median fill bar | the same conversion, stated against two reference distributions | R48 |

Two properties of this framework matter more than any single number. First, the spread is small:
0.089 bps to 0.7145 bps on the instrument the programme traded most, against a measured budget in
whole pips. Any future strategy on this venue inherits a cost floor of that order, and can be
screened against it before a single backtest is run. Second, the per-leg budget is exactly half the
net round-trip edge (6.687 x 2 = 13.375 bps) because the slippage axis is linear in the per-leg
charge. The budget and the edge are one measurement in two units, not two independent
confirmations, and R48 says so in its own verdict. The same bookkeeping discipline applies to the
22.185 bps figure the early records inherited: R7 shows it is a US-equity spread and impact model
at USD 1M notional across 48 symbols, 125x to 419x the size the FX books trade, so it is a stress
bound for FX and not a measurement of FX cost.

## How a record is written

Every file in `out/wave_params/` is one unit of evidence. Each carries `unit` and `wave`; most
carry `question`, `trials_in_this_test` and `hypothesis_pre_registered`; 49 of the 63 carry an
explicit `verdict` or `verdict_kind` string, and the remaining 14 are pre-registrations, cost
conversions and gate summaries that state their result in a required-value block, a `summary` or a
`tally` instead. Four records carry `verdict_correction`: the original verdict is left in place,
the correction states what the first reading got wrong and why, and no number is changed. R25,
R31, R32 and R33 are the four, and in three of them the conclusion reverses.

The numbering has gaps at R59, R60 and R62; those identifiers were never written. R20 re-uses the
`unit` label R18 because it is the same construction on a longer window. R64 is a deployment
preflight that produces no new measurement.

## Index of records

Grouped by theme, 63 records at the time of writing, 2026-10-29. Every line is generated from the
record it names.

### Requirements and the gate (8 records)

| Record | What it measured | Verdict |
|---|---|---|
| PREREG_session_break | froze six inputs (open hour 6, 16-hour session, 3-bar range, ATR 15, 480-hour hold, no mirrored target) and the acceptance bar before any forward data existed | hypothesis: a positive gross edge per round trip on EURUSD H1 that survives an uncontaminated forward test; declared trials at registration: 1 |
| PREREG_session_break_amendment1 | added a forward journal to the EA and recorded what did not change | no frozen input, rule or `.set` file changed; forward data starts 2026-10-21 and no forward fill existed, so nothing could have been fitted |
| R1_required | the inverse question: the gross edge each of six books needed to clear the gate | 44.37 bps required; the highest measured was 4.2796 bps on VolExpansion, a 10.37x gap |
| R2_ceiling | 40 GBPJPY vol-expansion cells priced at both 22.185 and 44.37 bps | 1 cell clears the one-leg reading, 0 clear two legs, and that cell has t 0.63 with 91.4% of its gross from a single trade |
| R3_dcc_required | the annualised Sharpe eight DCC phase clusters needed for Phi 0.97 | required 1.328 to 1.423 against measured -0.574 to 0.563; the best Phi in the set is 0.4908 |
| R4_boundary_marks | how much winning P&L is booked at the tester's year boundary rather than by a strategy exit | VolExpansion 71.4% and ExecutionAC 64.4% of winning deals; SessionBreak 0.0%, the only book whose gross is intraday |
| R5_required_guarded | R1 recomputed behind a guard that refuses a book whose winners are 50% or more year-end marks | intraday-clean ceiling 0.9642 bps on GoldTrend, a 46.0x gap to 44.37 |
| R6_candidate_gate | five gate conditions on the one candidate | 3 of 5 pass, among them PBO 0.0571, IR 0.9477 and a one-leg net of +1,286.50 USD; the deflated Sharpe is 2.4e-07 at 4,785 trials and the two-leg cost condition fails at -3,920.69 USD |

### Cost (5 records)

| Record | What it measured | Verdict |
|---|---|---|
| R7_cost_size_scaling | what the inherited 22.185 bps per position change actually describes | a US-equity spread and impact model at USD 1,000,000 notional on 48 symbols, 125x to 419x the size these books trade: a stress bound for FX, not a measurement |
| R8_venue_spread | the venue's quoted bid/ask spread from its own tick cache | EURUSD max 0.0890 bps and median 0.0 bps over 548 ticks; the candidate breaks even at 27.67 bps round trip, so even 20x the widest tick observed stays positive |
| R9_tester_spread | the spread the tester applied, recovered from its own fill prices | EURUSD 0.7145 bps for 2019, 0.0844 for 2021, 0.0923 for 2024; 2 samples refused because the estimate was negative |
| R46_swap_cost | overnight financing charged against the identical trade set | venue booked 0.0680 bps per night on buys (304 pairs) and 0.0905 on sells (313 pairs), part of the 968 deal pairs the venue logged, 617 of them EURUSD; the edge survives every level tested up to a break-even of 1.6202 bps per night (5.91% a year) |
| R48_native_cost | the same budget in pips and dollars per lot | 7.54 pips per leg pooled, 6.07 (USDCHF) to 16.15 (EURUSD) per instrument, 75x the 0.11 pip quoted spread and 28% of the 23.7 bps median fill bar |

### Replication across instruments and timeframes (8 records)

| Record | What it measured | Verdict |
|---|---|---|
| R13_replication | the frozen vector on instruments it was never fitted to | 1 of 1 expressible instrument gross-positive; 4 are NOT MEASURED because EURUSD-calibrated point constants floor the size below the minimum lot |
| R16_portable_replication | the same question after removing that sizing defect | 3 of 6 instruments gross-positive, 3 positive after excluding year-end marks |
| R17_family_transfer | whether the session-break family is EURUSD-only | 3 of 7 instruments clear the pooled 3.542 bar and survive leave-one-out: EURUSD 27.67 bps at t 3.71, USDCHF 11.48 at t 3.72, USDJPY |
| R28_instrument_expansion | how many untouched instruments exist on disk to test generality | zero new instruments qualify: intraday history exists for exactly the 7 already used, so generality is untested rather than supported |
| R37_timeframe_m15 | the same rule on M15 with parameters held constant in time | 4,483 trades at 6.622 bps net (t 4.00), interval width 8.347 bps against H1's 9.993 |
| R38_timeframe_m5 | the same rule on M5 | 6,470 trades (2.28x), the interval narrows below the per-leg budget but still does not clear the 13.375 bps round-trip budget |
| R39_timeframe_h4 | H4 against the measured slippage budget | not tradeable: 2.688 bps net with break-even at 0.0247 of a fill bar's range, 0.14x of the 0.177 budget, so the edge is thinner than the slippage already assumed |
| R47_ea_parity | the deployed EA's shipped defaults against the researched rule, on identical entries | the mirrored target costs 2.332 bps, under the 5.0 bps materiality bar; the shipped parameter vector costs 26.877 bps and leaves 0.385 net bps, so the vector is the material defect |

### Entries, exits and geometry (13 records)

| Record | What it measured | Verdict |
|---|---|---|
| R14_exposure_clip | whether a shorter hold keeps the edge | no: shorter holds fall to -0.07 to 5.02 bps while staying in the market 85% to 94% of the time, so the 24.90 bps full-hold edge is time in market |
| R15_entry_controls | whether the entry or the stop-and-hold carries the edge | the entry: 27.67 bps against coinflip -1.48 and random entry 1.58, with a 20-day momentum benchmark at 8.74 |
| R19_hold_boundary | whether the best hold is an interior optimum | boundary: USDCHF and USDJPY peak at the grid maximum of 1,920 bars, so the hold axis is measuring exposure |
| R27_fill_stress | how much edge survives not getting the bar's open | the net edge crosses zero at 0.177x of a fill bar's range, 6.69 bps of extra slippage per leg, against fill bars of 23.7 bps median and a 13.55 bps gross edge |
| R30_passive_entry | whether a passive limit entry widens the slippage budget | no viable variant beats the market entry: the best is 12.001 bps at an 82.5% fill rate against 13.375 at 100%, and the response is non-monotone in delta |
| R31_exit_redesign | whether a wider stop or longer hold helps | no redesign beats the 17.63 bps baseline; the best of 16 shared variants is 16.17 bps and the stop response is non-monotone |
| R34_confirmation | whether 2-of-3 or 3-of-3 cross-instrument confirmation raises the per-trade edge | yes at the pre-registered bar: confirmed_2 gives 19.297 bps net over 775 trades (27.3% kept, t 3.390) against 13.375 unconfirmed |
| R35_range_width | whether the edge concentrates in narrow opening ranges | pooled narrow minus wide is 6.577 bps and monotone, but it reproduces in only 1 of 3 instruments: compositional, not a mechanism |
| R40_no_carry | whether the edge survives with all overnight carry removed | carry, not a tradable intraday signal: 41.0% of gross bps is overnight-only, and the generous truncation keeps 59.0% (7.891 net) which still fails 13.375 |
| R41_hold_decay | where inside the 480-hour hold the money is made | mixed: 31.5% of the 11.352 bps accrues in the entry hour, 70.1% by hour 24, and 29.9% across hours 25 to 480 at t 1.37 |
| R42_cost_filter | whether a pre-trade range filter raises net bps | pass: 15.0331 bps against 13.3745 with 86.6% of net USD kept, but it is a 1.01-sigma effect in one instrument and a modest tilt, not a fix |
| R43_entry_only | whether the entry forecasts or the exit harvests | the record reports two cells that disagree: on the runnable stripped book the entry alone gives -0.627 bps net over 1,446 trades, while on R17's exact entries held a fixed 480 hours it gives 13.404 bps net, 100.2% of the edge |
| R44_exit_attribution | one exit component at a time on an identical entry set | the 58% of trades the ATR stop closes supply -32.00 bps between them and the 39% closed at hour 480 supply +42.91 bps |

### Portfolio construction and sizing (11 records)

| Record | What it measured | Verdict |
|---|---|---|
| R11_compounding | whether leverage improves the result | no: Calmar runs 0.615 to 0.627 from 1x to 10x; at 1x the CAGR is 2.29% on a 3.64% year-end drawdown |
| R18_multi_instrument_book | whether seven calibrated instruments beat the best single one | yes on 10 years: Sharpe 1.80 against 1.15, mean pairwise correlation -0.03 |
| R20_cost_filtered_book | the same book on the 28-year window | Sharpe 1.03 against 0.80, mean pairwise correlation -0.07 |
| R21_net_book | the book net of the venue spread | Sharpe 1.0117 over 28 years (gross 1.03), with H1 0.887 and H2 2.126 |
| R22_book_drawdown | drawdown on the trade path rather than at year ends | 6.20% over 55 days against 2.02% on year ends, so the yearly figure understated it by 3.1x; monthly Sharpe 0.84 over 333 months |
| R23_risk_weighting | whether inverse-volatility weights beat equal weight | no: Sharpe 0.96 to 0.95 and drawdown 3.73% to 3.44% |
| R24_regime_split | whether the edge is regime-dependent | positive in 3 of 3 regimes (+13,237, +14,750, +29,399 USD) |
| R32_vol_target_sizing | whether per-trade sizing raises the Sharpe | a scaling knob: +3.9% relative per-trade Sharpe (3.145 against 3.028) while drawdown moves 7.64% to 10.06% |
| R33_concurrency | whether the three sleeves diversify or are one bet | one bet: the sleeves are open at the same time 99.4% of the time and their common-hours P&L correlates 0.234 to 0.377, positive not negative |
| R49_session_portfolio | 21 declared session open hours at equal weight | lowers per-year Sharpe 0.96 to 0.59 and Calmar 0.67 to 0.25, so variance reduction does not reach the gate |
| R50_horizon_portfolio | several declared holds at equal weight | beats the single hold (0.481 against 0.470 per-year Sharpe, Calmar 0.221 against 0.170) and still sits far below 1.298 |

### Deflation, trials and verification (9 records)

| Record | What it measured | Verdict |
|---|---|---|
| R10_triangular_at_venue_cost | whether any triangular residual survives cost | not viable in any year: 105,146 persistent runs exist, but every year's median residual, -0.1851 to 0.0303 bps, sits inside a 0.267 bps cost and the deviations are one-sided |
| R12_battery | seventeen accumulated validation instruments on the one candidate | 10 pass, 3 fail and 4 are not measurable here; the binding constraint is the search (Phi 0.000 at 4,785 trials, t 3.71 against a 4.41 bar) |
| R25_walk_forward | whether re-selecting parameters out of sample beats freezing them | no: 0.68 against 0.65 Sharpe, but Calmar 0.32 against 0.67 and drawdown 10.63% against 5.65%; the first verdict was corrected |
| R26_forward_gate | the forward test | refused: there are no forward trades to evaluate |
| R29_effective_trials | how many independent trials the 4,785-cell search is worth | 14.90 by participation ratio and 26.08 by spectral entropy; Phi 0.4708 and 0.2369 against 0.97, so it clears only at 3 trials or fewer |
| R36_edge_ci | how precise the 13.375 bps per round trip is | a 28-block interval of +8.694 to +18.686 bps, width 9.993; it excludes zero and the 6.687 per-leg budget and includes the 13.375 round-trip budget, with 50.5% of the mass below |
| R45_signal_ic | whether the breakout carries information about forward returns | 0 of 24 instrument-by-horizon cells clears the 3.133 bar; the strongest is USDCHF at H4 with an absolute t of 2.95 |
| R51_breadth_deflation | what Sharpe the deflation gate requires and whether variance reduction can reach it | requires 1.2979 to 1.4380; the candidate is 0.8835, the best measured 28-year net Sharpe is 1.0117, and the decorrelation ceiling is 1.1405, so the binding bar is 0.2975 beyond anything measured |
| R64_ea_preflight | an external preflight of the EA source and preset before deployment | deployable as files: the preset hash matches and carries all 6 frozen inputs; without the `.set` loaded the same tree trades 5,940 trades at 0.385 net bps |

### New hypotheses, one trial each (2 records)

| Record | What it measured | Verdict |
|---|---|---|
| R52_weekend_gap | whether the Friday close to Monday open move continues through Monday | it reverses: continuation is -5.109 bps at clustered t -5.69, and the fade pays 4.931 bps net, which would be a new hypothesis rather than this one |
| R53_overnight_drift | whether the close-to-open leg pays a drift that survives the venue's charge | null: -0.270 bps per leg over 35,337 legs, -0.349 bps net of the 0.079 bps per night (t -2.18); the intraday control on the same cycles pays +0.441 bps |

### Compression (7 records)

| Record | What it measured | Verdict |
|---|---|---|
| R54_compression_break | whether daily range compression predicts a tradeable next-day expansion | return only: 9.216 bps net at t 21.67 against 2.323 on uncompressed days, but the next day's range is 0.779x its trailing 250-day mean, so it contracts and the declared mechanism is wrong |
| R55_compression_replicate | an independent reimplementation with its own aggregation, tercile and trade logic | replicated: 9.394 gross and 9.216 net over 12,615 trades, to +0.0000 bps on the mean |
| R56_compression_robustness | halves, per year, leave-one-instrument-out, equal weight and the skip-asymmetry bound | does not survive intact: halves give 12.388 then 7.176 bps, equal weight 11.006, and the skip bound fails |
| R57_compression_deflation | the trial count the rule honestly cost | 180 trials is the defensible count; Phi 0.7489 against 0.97, break-even at 40.4 trials, PBO 0.629 |
| R58_compression_ambiguity | what survives when 1,598 ambiguous days are deferred and measured instead of dropped | survives both treatments at 2.263 bps net (t 5.22) against -1.275 on the control, difference 3.538 (t 3.94), which is 24.5% of the headline |
| R61_compression_diff_deflation | whether the difference rather than the level survives deflation | no: Sharpe 0.8645, a mean of 4.834 bps a year on a 5.591 bps year-to-year sd, gives Phi 0.0255 at 180 trials, 0.9445 short |
| R63_compression_economics | what 2.263 bps per trade is worth in money | not worth building: 1.70% CAGR, Calmar 0.47 and a 3.64% drawdown, so USD 17,125 a year against cash at USD 30,933 on the same capital, with a break-even cash rate of 2.11% |

## The funnel

```mermaid
flowchart TD
    A["8,875 swept cells<br/>4,785 session-break, 3,780 gold trend,<br/>162 fade, 108 execution, 40 ceiling"]
    B["4 mechanisms<br/>session-break, compression,<br/>weekend gap, overnight drift"]
    C["1 survivor<br/>session-break, 13.375 bps net, t 5.04"]
    D["capped by the bound<br/>decorrelation ceiling 1.1405<br/>against a 1.4380 bar"]
    E["63 records<br/>one measurement, one verdict each"]
    A --> B
    B --> C
    C --> D
    D --> E
    classDef plain fill:none,stroke:#444444,stroke-width:1px
    class A,B,C,D,E plain
```

Every swept cell the programme ever measured feeds four mechanisms, exactly one of which cleared
its own cost, and that one sits 0.2975 Sharpe below the bar it has to clear.

## What is not claimed

- No live trading. No order has reached a live account from this repository. `mql5/` holds
  compiled expert advisors and one preset; nothing here has run on a funded account.
- No customers, no revenue, no AUM, and no subscriber, and no commercial arrangement of any kind
  is represented by this work.
- No certification of an edge. Every mechanism in this repository is closed, and R51 shows the one
  that survived cannot be certified at the trial count the programme actually spent.
- Every backtest is 1-minute OHLC bar-modelled data from the Strategy Tester (`Model=1`), not real
  ticks. Bar-modelled fills cannot represent queue position, partial fills, requotes or
  size-dependent impact.
- No tick-level fill log exists. There is no broker fill report, statement reconciliation or
  execution record anywhere in this tree, so slippage is a modelled quantity (R27 declares 2.0 bps
  per leg as an assumption) and the venue's swap is a demo feed's schedule, not a prime broker's.
- The venue spread is a snapshot of minutes to hours of ticks, not a distribution across news,
  rollover or the Sunday open. R8 states this in its own caveats.
- R64 certifies files, not a terminal. It cannot observe whether the preset was actually loaded,
  and a deployment that skips that step still passes the preflight.
- The 4.0% cash rate used in R63 is an assumption, declared as one. The comparison is made
  rate-insensitive by reporting the 2.11% break-even rate, which is the strategy's own CAGR.

## Reproducing a record

The canonical gate is one command, and it is not a wrapper:

```
make test
# which is exactly
env -u PYTHONPATH /usr/bin/python3 -m pytest
```

Both parts are load-bearing. `env -u PYTHONPATH` strips a Python 3.14 site-packages path that the
host session exports; with it inherited, `/usr/bin/python3` (3.9.6) crashes at pytest startup.
The repo venv is 3.12, where `filterwarnings = error` promotes a `utcfromtimestamp` deprecation to
a failure. `docs/TESTING.md` records the measured difference between the three invocations, and the
bar for this tree is 2,304 passed, 6 skipped, 1 xfailed.

Runtime is roughly 550 to 1,200 seconds of wall clock on the development host, depending on
whether the tests marked `integration` are included, since those read the MQL5 corpus from disk.
The three guard suites this document must satisfy are far quicker: run them alone with

```
env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_claim_audit.py tests/test_grounding_guard.py tests/test_python39_compat.py -q
```

To re-run one record, run the tool that wrote it. Each tool in `tools/` answers one question,
refuses to write unless it reproduces its own baseline gate, and rewrites its file in
`out/wave_params/`:

```
env -u PYTHONPATH /usr/bin/python3 tools/compression_economics.py
env -u PYTHONPATH /usr/bin/python3 tools/breadth_deflation.py
```

Tools name their output file in the docstring; `out/wave_params/R63_compression_economics.json`
is written by `tools/compression_economics.py`, and so on by number. The tools touch no file under
`mql5/` and never launch MT5. A record that cannot reproduce its own baseline exits non-zero and
leaves the previous file in place rather than writing a partial one.

## Repository layout

| Path | Contents |
|---|---|
| `out/wave_params/` | 63 evidence records, one JSON file per measurement, plus `sweeps/` with the four raw parameter sweeps that R4 indexes |
| `tools/` | 96 runnable scripts, one per record, each with the question, the pre-registration and the gate in its docstring |
| `tests/` | the suite that pins the arithmetic and the guards, including `test_claim_audit.py` and `test_grounding_guard.py` which scan this file |
| `src/mql5bots/` | the shared library: engine ports, cost model, deflation, unit conversion, evidence writer |
| `src/mql5bots/gtm/` | GTM layer: ICP attraction index, time-to-parallel-contracts model, growth-rate model, `robust.py` (rank robustness under a declared ±1 factor jitter, squads-needed deadline inverse, growth scenarios, one-at-a-time sensitivity, required-growth solve; pipeline scenarios and one-at-a-time day-swing sensitivity) and `allocate.py` (desk plan: the 12 squads apportioned across the 8 ICPs by attraction and by value per slot-day) plus `listing_copy.py` (the listing-safe "Who this is for" block added to each panel's FULL DESCRIPTION; the illustrative page itself is never uploaded) and `channels.py` (channel coverage: the ICPs each declared channel reaches and its attraction mass) (`python3 -m mql5bots.gtm.cli playbook --out docs/GTM.md`); self-contained HTML page `dist/ICP_ATTRACTION.html` and its PDF print `dist/ICP_ATTRACTION.pdf` (`... page --out dist/ICP_ATTRACTION.html --pdf dist/ICP_ATTRACTION.pdf`), appended as an internal ILLUSTRATIVE appendix in each `dist/<Panel>/<Panel>_SUBMISSION_KIT.pdf` (`python3 dist/_generator/build_submission_kits.py`); all commercial figures are ILLUSTRATIVE |
| `mql5/` | expert advisor sources and compiled `.ex5` binaries, plus the one preset the pre-registration pins |
| `harness/` | the claim auditor and the grounding guard |
| `docs/` | design notes, including `TESTING.md`, `GTM.md` and the record conventions; `docs/index.html` is the GitHub Pages copy of the ICP attraction page |
| `dist/` | packaged indicator and panel bundles, unrelated to the alpha work |

Nothing in `dist/` is claimed as a product with users. It is a set of build outputs.
