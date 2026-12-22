# WAVE_SHARPE verdict: what each construction reached, what bar it faced, and what the gap means

**Wave:** WAVE_SHARPE. **Unit:** V3 (the verdict and the Sharpe arithmetic).
**Written:** 2026-10-18. **Records behind every figure:** `out/wave_shape/S2.json`, `out/wave_sharpe/V1.json`,
`out/wave_sharpe/V2.json`, `out/wave_alpha/A2.json`, `src/mql5bots/loop/deflator.py`.
**Labels:** each claim below is marked FETCHED (read from a record), INFERRED, or UNVERIFIED.

This document makes no performance claim. No candidate cleared the gate. The 14 bots stay **WITHHELD**.
Nothing here says the remainder is profitable, and nothing here is a promise that a later construction will be.

---

## 1. The headline, before the arithmetic

Two constructions were declared, run once, and scored against the unchanged gate. **Both were retired on the
same single condition.** V1 (inverse-volatility weighting) and V2 (a no-trade band) each passed three of the
gate's four checks and failed `deflated_sharpe_ge_0.97`. A gate's conditions are conjunctive, so three of four
is a fail, and quoting the three would read as a pass. FETCHED, `V1.json :: verdict.failed_conditions`,
`V2.json :: verdict.failed_conditions`.

The gap did not close. **FETCHED.**

---

## 2. What each construction achieved, against the bar it faced

### The book both constructions were built on (S2, the reference)

| quantity | value | source |
|---|---|---|
| gross total return | 1.9544404257284218 | FETCHED, `S2.json :: measurement.gross_total_return` |
| cost drag as recorded | 1.0116360000000042 (51.76% of gross) | FETCHED, `S2.json :: measurement.cost_drag` |
| net total return at 22.185 bps | 0.0735420482901501 | FETCHED, `S2.json :: measurement.net_total_return` |
| raw annualized Sharpe | 0.0814780942001064 | FETCHED, `S2.json :: measurement.annualized_sharpe` |
| deflated-Sharpe bar at n_trials = 25 | 0.2598219681525721 | FETCHED, `S2.json :: candidate.deflated_sharpe_bar` |
| information ratio against cash (declared primary) | 0.08147809420010639 | FETCHED, `S2.json :: measurement.information_ratio` |
| information ratio against equal-weight buy-and-hold (secondary) | -0.9846751748325162 | FETCHED, `S2.json :: measurement.information_ratio_vs_buyhold` |
| rebalances / turnover / observations | 670 / 456.0 / 9569 | FETCHED, `S2.json :: measurement` |
| window | 1988-10-13..2026-10-12 | FETCHED, `S2.json :: measurement.window` |

### V1: volatility-scaled (inverse-volatility) book

The declared change is how the book is built: each side weighted by `1/sigma` over the same trailing window and
rescaled to half the gross, so the exposure is unchanged and only the distribution of risk across names changes.
FETCHED, `V1.json :: what_changed`.

| quantity | value | source |
|---|---|---|
| n_trials before / after | 25 / 26 | FETCHED, `V1.json :: registry` |
| gross total return | 1.9620795696772575 | FETCHED, `V1.json :: measurement.gross_total_return` |
| cost drag | 1.0116360000000042 | FETCHED, `V1.json :: measurement.cost_drag` |
| net total return at 22.185 bps | 0.07620192273486581 | FETCHED, `V1.json :: measurement.net_total_return` |
| raw annualized Sharpe | 0.08518713483169148 | FETCHED, `V1.json :: measurement.annualized_sharpe` |
| bar at n_trials = 26, V1's own measured moments | 0.5316324914560677 | FETCHED, `V1.json :: sharpe_vs_bar.bar_at_n_trials_after` |
| shortfall to the bar | 0.44644535662437623 | FETCHED, `V1.json :: sharpe_vs_bar.shortfall_to_the_bar` |
| bar / raw Sharpe | 6.240760327324553 | FETCHED, `V1.json :: sharpe_vs_bar.bar_over_raw` |
| bar at n_trials = 26 with normal moments | 0.2315781317411597 | FETCHED, `V1.json :: sharpe_vs_bar.bar_with_normal_moments_at_the_same_n_trials_and_variance` |
| bar at n_trials = 26 without the outlier session | 0.23308635269738082 | FETCHED, `V1.json :: data_quality.bar_at_n_trials_after_without_the_outlier_session` |
| information ratio against cash (declared primary) | 0.08518713483169148 | FETCHED, `V1.json :: measurement.information_ratio` |
| information ratio against equal-weight buy-and-hold (secondary) | -0.8988842862573299 | FETCHED, `V1.json :: measurement.information_ratio_vs_buyhold` |
| deflated Sharpe Phi(z) | 7.967124449576053e-10 | FETCHED, `V1.json :: gate_evidence.deflated_sharpe_phi_z` |
| PBO, declared alignment / first-rows truncation | 0.11771561771561771 / 0.7951631701631702 | FETCHED, `V1.json :: pbo_sensitivity` |
| held-out half, in-sample / out-of-sample annualized | 0.04255464403597542 / -0.03709237274313437 | FETCHED, `V1.json :: held_out` |

**V1 improved the Sharpe by 4.55% and left the cost drag unchanged.** The raw Sharpe moved 0.0814780942001064 to
0.08518713483169148 (FETCHED, both records). The cost drag is identical to S2's at the full 16 digits, because
turnover is identical at 456.0 (FETCHED, both records). So the small Sharpe gain comes from the gross side, not
from the drag this wave set out to attack.

**And at zero cost V1 is worse than the book it modified.** V1's zero-cost Sharpe is 0.21460541292719035 against
S2's 0.26511061711816286 (FETCHED, `V1.json :: cost_sweep`, and V3's own re-run of
`mql5bots.shape.cross_sectional.run_book` at `cost_bps=0.0`, which reproduces S2's series). Inverse-volatility
weighting raised the gross total return (1.9544404257284218 to 1.9620795696772575) and lowered the risk-adjusted
return of that gross series. At the measured cost it lands marginally above the equal-weight book only because
the drag is unchanged and the gross is a little higher. That is a construction that changed the book's risk
distribution and did not raise its risk-adjusted return.

### V2: no-trade band, threshold 0.005 (10% of one position)

The declared change is when the book trades, not what it holds: at each scheduled 21-session rebalance a name is
traded back to target only when the held weight has drifted past 0.005 of gross exposure. FETCHED,
`V2.json :: the_construction`, `V2.json :: candidate.params.band_threshold`.

| quantity | value | source |
|---|---|---|
| n_trials before / after | 25 / 26 | FETCHED, `V2.json :: registry` |
| gross total return | 1.510272990480403 | FETCHED, `V2.json :: measurement.gross_total_return` |
| cost drag | 0.46573943788333616 | FETCHED, `V2.json :: measurement.cost_drag` |
| cost drag, same engine with no band (control) | 0.48215089137913253 | FETCHED, `V2.json :: control_no_band.cost_drag` |
| cost drag, S2 as recorded (the brief's before figure) | 1.0116360000000042 | FETCHED, `S2.json` |
| net total return at 22.185 bps | 0.5789218564915655 | FETCHED, `V2.json :: measurement.net_total_return` |
| raw annualized Sharpe | 0.1509774300458018 | FETCHED, `V2.json :: measurement.annualized_sharpe` |
| bar at n_trials = 26, V2's own measured moments | 0.2529381991635644 | FETCHED, `V2.json :: sharpe_against_the_bar.the_bar_at_the_registrys_n_trials` |
| bar the brief states, n_trials = 25 | 0.2598219681525721 | FETCHED, `V2.json :: sharpe_against_the_bar.the_bar_the_brief_states` |
| raw Sharpe as a fraction of its own bar | 0.5968945400301957 | FETCHED, `V2.json :: sharpe_against_the_bar.raw_sharpe_over_bar` |
| turnover before / control / after | 456.0 / 217.33193210688898 / 209.9343871459708 | FETCHED, `V2.json :: cost_decomposition` |
| information ratio against cash (declared primary) | 0.15097743004580177 | FETCHED, `V2.json :: measurement.information_ratio` |
| information ratio against equal-weight buy-and-hold (secondary) | -0.9394096484643437 | FETCHED, `V2.json :: measurement.information_ratio_vs_buyhold` |
| deflated Sharpe Phi(z) | 0.002237308691775548 | FETCHED, `V2.json :: gate_evidence.deflated_sharpe_phi_z` |
| PBO, declared alignment / first-rows truncation | 0.0 / 0.95 | FETCHED, `V2.json :: pbo_sensitivity` |
| held-out half, in-sample / out-of-sample annualized | 0.05088510153093284 / -0.02524936322828719 | FETCHED, `V2.json :: held_out` |

**V2 lowered the cost drag and still sits below its bar.** Against the like-for-like control (the same engine at
band = 0) the drag moved 0.48215089137913253 to 0.46573943788333616, a cut of 3.40% (FETCHED, both figures in
`V2.json :: cost_decomposition`; the percentage is INFERRED from the two FETCHED figures). Against S2's recorded
figure the cut is 53.96%, and most of that is the accounting difference V2 measured, not the band. The raw Sharpe
reached 0.1509774300458018, which is 59.69% of the bar at its own n_trials.

### The brief's own figures, checked

| brief claim | status |
|---|---|
| gross return +1.9544 | FETCHED, matches `S2.json` exactly |
| cost drag 1.0116, 52% of the gross went to cost | FETCHED as recorded (1.0116360000000042, 51.76%). **The read behind it is defective; see section 5.** |
| net at 22.185 bps +0.0735 | FETCHED, matches `S2.json` exactly |
| raw Sharpe 0.0815 | FETCHED, matches `S2.json` exactly |
| deflated-Sharpe bar 0.2598 at n_trials = 25 | FETCHED and independently reproduced with `deflator.deflation_bar` at the same nuisance parameters |
| the gap to the bar is 3.2x | FETCHED as recorded (3.1888567191380472). **On the corrected turnover read it is 1.3453727952114483.** |
| 670 rebalances, 21-session cadence, charged on `sum|w_new - w_old|` | FETCHED for the rebalance count and the cadence. The `sum|w_new - w_old|` charge is **not** what the engine computes; see section 5. |
| n_trials is already 25 | FETCHED, `S2.json :: registry.n_trials` = 25, derived from `registry.n_trials()` |

A unit that corrects the brief is doing its job. Three of the brief's figures need a correction and one needs a
qualification, all recorded above.

---

## 3. The Sharpe arithmetic, explicitly

### What was needed, what was reached, and the factor between them

At the current family size the gate's `Phi(z) >= 0.97` condition requires a raw Sharpe of **0.2598219681525721**
(n_trials = 25, S2's own nuisance parameters: trial Sharpe variance 0.010562869681059992, 9569 observations,
skew 12.13308180402353, raw kurtosis 605.6798654955682). FETCHED and independently recomputed by V3 with
`mql5bots.loop.deflator.deflation_bar`, which reproduces the recorded figure exactly.

| book | raw Sharpe reached | bar faced | factor short | n_trials at which that Sharpe would clear |
|---|---|---|---|---|
| S2 as recorded | 0.0814780942001064 | 0.2598219681525721 | **3.1888567191380472** | ~2.20 (INFERRED, by inverting the bar) |
| S2 with the turnover read corrected | 0.19312265646915852 | 0.2598219681525721 | **1.3453727952114483** | ~8.51 (INFERRED, by inverting the bar) |
| V1, inverse volatility | 0.08518713483169148 | 0.2598219681525721 (brief) / 0.5316324914560677 (its own n = 26, own moments) | **3.050014167819066** / **6.240760327324553** | ~2.28 (INFERRED, by inverting the bar) |
| V2, no-trade band | 0.1509774300458018 | 0.2598219681525721 (brief) / 0.2529381991635644 (its own n = 26, own moments) | **1.7209325133813065** / **1.6753378242485046** | ~4.79 (INFERRED, by inverting the bar) |

Every ratio in the table is INFERRED from the two FETCHED Sharpe figures either side of it; the underlying
Sharpes and bars are FETCHED from the records named in section 2.

**The ceiling that cost alone can reach.** S2's gross series (the book at zero cost) carries a Sharpe of
0.26511061711816286 (FETCHED, V3's re-run of the repo's own engine at `cost_bps = 0.0`; `V2.json :: cost_sweep.before_s2` carries the same figure).
That clears the n_trials = 25 bar by 0.005288648965590781 and the n_trials = 27 bar by 0.0009839317656880064.
**Zero cost is the only reading in this wave that clears the bar, and zero cost is not an assumption anyone can
trade.** Every construction here dies at the measured cost, and two of them die at zero cost as well.

### The structural point: the bar is a function of the search's breadth

Holding the nuisance parameters fixed and varying only n_trials, `deflator.deflation_bar` returns:

| n_trials | bar (S2's nuisance, measured moments) | bar (same, normal moments) |
|---|---|---|
| 2 | 0.071736 | not measured |
| 3 | 0.111385 | 0.106930 |
| 5 | 0.154327 | not measured |
| 7 | 0.179470 | 0.161880 |
| 13 | 0.220968 | 0.194470 |
| 25 | 0.259822 | 0.224728 |
| 26 | 0.262022 | 0.226436 |
| 27 | 0.264127 | 0.228070 |

FETCHED, recomputed by V3 with the repo's own deflator at the nuisance parameters S2 recorded. The `n = 7` and
`n = 8` rungs of the same ladder with the loop's own nuisance parameters are recorded in
`out/wave_loop/L2.json :: bar_movement` and reproduced in `docs/EVOLUTION_SURFACE.md` (0.16499844737783087 and
0.17229346254086703).

**The bar is set by how wide the search was, so a book found by a 25-trial search faces a bar that a book found
by a 3-trial search does not.** A 3-trial search faces 0.111385; a 25-trial search faces 0.259822; that is
2.33 times the requirement (INFERRED from the two FETCHED rungs). S2's book, as recorded, reaches a Sharpe that
would clear a bar of its own size only at n_trials of about 2.20. The search that produced it was 25 trials
wide. Nothing about the signal changed between those two numbers; only the size of the family did.

That is the finding this wave is worth. It is a fact about the search's breadth, and it is worth more than
either failed candidate, because it says what to do next: **raise the Sharpe of the construction, or declare a
smaller family, and do not add another variant.** Adding one candidate moves the bar by +0.0022 on this corpus
(0.259822 to 0.262022, FETCHED, both recomputed). Adding twelve, as WAVE_SHAPE did, moved it from 0.220968 to
0.259822, which is +0.038854.

### A qualification the numbers force on that framing

The brief attributes the 3.2x gap to search breadth alone. The records show the bar has a second and larger
input on this corpus, and it is not breadth.

V1's bar at n_trials = 26 is **0.5316324914560677**, which is 2.05 times S2's bar at n_trials = 25
(0.2598219681525721). One extra trial cannot explain a doubling. The same n_trials and the same trial variance
with normal moments give 0.2315781317411597 (FETCHED, `V1.json :: sharpe_vs_bar`, reproduced by V3). The
difference is the moments of V1's own book: skew 53.59276167113557 and raw kurtosis 4298.682835347784 (FETCHED,
`V1.json :: measurement`), against S2's 12.13308180402353 and 605.6798654955682.

So on this corpus the breadth term is about +0.0022 per trial and the moments term is about +0.30. The brief's
structural point stands and the arithmetic above proves it, but the honest statement of it is narrower than the
brief's: **the bar is a function of the search's breadth AND of the candidate's own higher moments, and here the
moments term is the larger of the two.**

There is a second consequence, and it contradicts a line in the brief. The brief says every new candidate raises
the bar further. Holding the nuisance parameters fixed, that is true. Across candidates whose moment inputs
differ, it is not: V2's bar at n_trials = 26 is 0.2529381991635644, which is **lower** than S2's bar at
n_trials = 25. V2's book has quieter higher moments, so its bar sits below the one the book it was built on
faced, despite the larger family. FETCHED, `V2.json :: sharpe_against_the_bar` and `S2.json :: candidate`.

### The data quality behind V1's bar

V1's bar is sensitive to a single session. The corpus carries a single-session move in HUBB on 1994-10-31 from
1.1621681451797485 to 11.458181381225586, a return of 8.859314617037096 on the session (FETCHED, verified by V3
against the corpus the repo loads, and reported by V1 at `V1.json :: data_quality.culprit`). With that session
removed, V1's book carries skew -0.34992618119296887 and raw kurtosis 9.116998040068689, and the bar at the same
n_trials and the same trial variance is 0.23308635269738082 (FETCHED, `V1.json`; V3's independent recomputation
gives 0.23308524300698874, agreeing to about 1e-6).

**V1 fails under all three bars**: 0.5316324914560677 measured, 0.23308635269738082 without the outlier,
0.2315781317411597 with normal moments. The candidate's own raw Sharpe is 0.08518713483169148, below every one
of them. FETCHED. The corpus is measured as it is and nothing was dropped, which is the correct treatment; the
three bars are reported so a reader can see how much of V1's bar is the search and how much is one implausible
price.

The same session carries most of the reference book's measured Sharpe. With it removed, the equal-weight book's
annualized Sharpe is 0.00024371820220757021 rather than 0.0814780942001064 (FETCHED,
`V1.json :: data_quality.construction_comparison`). So the 0.0815 the brief quotes as the raw Sharpe is carried
almost entirely by one session of the corpus. That does not change the verdict, which is a failure either way,
and it is recorded here because a reader comparing 0.0815 against a bar of 0.2598 should know what the 0.0815
is made of.

---

## 4. The cost sweep, and where each construction dies

All figures FETCHED. S2's rungs are V3's re-run of `mql5bots.shape.cross_sectional.run_book` at each cost level,
which reproduces S2's recorded series exactly at 22.185 bps. V1's rungs are `V1.json :: cost_sweep`, reproduced
by V3 through `mql5bots.shape.vol_scaled.cost_sweep`. V2's rungs are `V2.json :: cost_sweep`, and the candidate's
22.185 rung was reproduced by V3 through `mql5bots.shape.no_trade_band.cost_sweep`.

| book | 0 bps | 5 bps | 22.185 bps | bar it faces |
|---|---|---|---|---|
| S2, the reference, as recorded | 0.26511061711816286 | 0.22374563443585252 | 0.0814780942001064 | 0.2598219681525721 |
| V1, inverse volatility | 0.21460541292719035 | 0.18544631775360762 | 0.08518713483169148 | 0.5316324914560677 |
| V2, no band (control) | 0.22620157893775478 | 0.20674687926296728 | 0.13983890226009862 | 0.2529381991635644 |
| V2, band at 0.005 | 0.2331589721913418 | 0.21464635441491403 | 0.1509774300458018 | 0.2529381991635644 |

Cost drag at the measured 22.185 bps, for the same four books: S2 as recorded 1.0116360000000042; V1
1.0116360000000042; V2 control 0.48215089137913253; V2 candidate 0.46573943788333616. FETCHED, all four.

**Where each one dies.**

- **S2 as recorded** clears the n_trials = 25 bar only at 0 bps, by 0.005288648965590781. At 5 bps it is
  0.22374563443585252 against 0.2598219681525721, already short. It dies between 0 and 5 bps. FETCHED rungs,
  INFERRED for the crossing point.
- **V1 dies at every level in the sweep, including zero cost.** Its best rung is 0.21460541292719035 at 0 bps,
  below both the bar at its own n_trials (0.5316324914560677) and the bar at S2's n_trials with normal moments
  (0.2315781317411597). A construction that does not clear the bar at zero cost cannot be rescued by any cost
  assumption, because zero cost is the floor of the sweep. FETCHED.
- **V2 dies at every level in the sweep, including zero cost.** Its best rung is 0.2331589721913418 at 0 bps
  against its own bar of 0.2529381991635644. FETCHED.
- **S2 with the turnover read corrected** carries a Sharpe of 0.19312265646915852 at the measured cost (V3's
  independent reproduction, section 5). That is still below 0.2598219681525721, so the corrected baseline also
  dies at the measured cost, and would clear a bar of its own size only at n_trials of about 8.51.

So the answer to "where does it die" is the same shape for all four books: at or below the first non-zero cost
level. The one reading anywhere in this wave that clears the bar is S2's gross series at exactly zero cost.

---

## 5. A measured defect in the figure this wave was aimed at

V2 measured that S2's recorded turnover is not the traded notional S2's own docstring declares. **V3 reproduced
the measurement independently and it holds.**

S2's book loop reads `weights[i - 1]` while it writes `weights` only at the rebalance indices, and it fills the
held book in a second pass that runs after the first. At a rebalance whose predecessor is not itself a rebalance,
that predecessor slot has not been written yet, so the weight the turnover is measured against is zero and what
is charged is a full gross-1.0 rebuild. On the declared 21-session cadence that is every rebalance. FETCHED,
read from `src/mql5bots/shape/cross_sectional.py :: _book_from_matrix`.

The minimal demonstration V2 recorded: on a fixture panel whose ranking never changes, 3 rebalances with a
2-session cadence produce a recorded turnover of 3.0, where the traded notional after the single build is 0.0 and
the total with the previous weights held is 1.0. FETCHED, reproduced by V3 through
`mql5bots.shape.no_trade_band.defect_demonstration`.

V3 re-ran S2's own engine and schedule with only that one read corrected:

| quantity | S2 as recorded | with the predecessor read as the weight held | source |
|---|---|---|---|
| turnover total | 456.0 | 178.8 | FETCHED, V3 re-run; matches `V2.json :: the_before_figure_has_a_measured_defect` |
| turnover overstatement factor | 1.0 | 2.5503355704697985 | FETCHED (456.0 / 178.8) |
| cost drag | 1.0116360000000042 | 0.3966677999999998 | FETCHED |
| cost drag as a fraction of gross | 0.5176090233719794 | 0.202957 (20.30%) | FETCHED, INFERRED for the percentage |
| net total return | 0.0735420482901501 | 0.9869750082061213 | FETCHED |
| raw annualized Sharpe | 0.0814780942001064 | 0.19312265646915852 | FETCHED |
| information ratio against buy-and-hold | -0.9846751748325162 | -0.9212490942015856 | FETCHED |

Every figure in the right-hand column reproduces V2's recorded corrected reading to the full precision both
records carry.

**What this does and does not mean.** It means the brief's Fact 1, that 52% of the gross went to cost, is a
statement about the accounting rather than about the traded notional; the traded notional the docstring declares
costs 20.30% of gross. It does **not** mean S2's book has an edge: with the corrected read its Sharpe is
0.19312265646915852 against a bar of 0.2598219681525721, still short, and its information ratio against
equal-weight buy-and-hold is still -0.9212490942015856. Removing a measurement defect is not adding skill, and
this document reports the two as separate claims. `out/wave_shape/S2.json` was not modified, and this document
does not modify it. The unit that owns that record owns its correction.

A scoped note, because a refutation must not outrun its evidence: the claim above is that the turnover READ does
not compute the quantity the record's docstring names. It is not a claim that S2's Sharpe is false, and it is not
a claim about any other record. It was measured on S2's own engine, its own schedule and its own targets, which
is same-layer evidence.

---

## 6. The honest paragraph

**The gap did not close.** V1 reached a raw Sharpe of 0.08518713483169148 against a bar of 0.5316324914560677 at
its own n_trials, and V2 reached 0.1509774300458018 against 0.2529381991635644. Both failed the same single
condition, `deflated_sharpe_ge_0.97`, and both were retired with their reasons recorded and their regions
eliminated. No candidate cleared the gate on the whole window and none cleared it on the held-out half. The 14
bots stay WITHHELD. Nothing here is closer to alpha, and this document does not say the system is closer to
alpha, because no candidate cleared the gate.

What the wave did produce is three measured facts, and each is worth more than either candidate.

1. **The bar is a function of the search's breadth and of the candidate's own higher moments.** On this corpus
   the moments term is the larger. A 25-trial search faces 0.259822 where a 3-trial search faces 0.111385. The
   right response is a higher-Sharpe construction or a smaller declared family, not another variant.
2. **The cost drag this wave was aimed at is partly an accounting read.** S2's recorded turnover is a full gross
   rebuild per rebalance, not the traded notional its docstring declares. The corrected drag is 20.30% of gross
   rather than 51.76%, and the corrected baseline Sharpe is 0.19312265646915852 rather than 0.0814780942001064.
   The corrected book still fails, so this is a correction to the size of the problem and not a solution to it.
3. **Neither construction change of the kind the brief allowed reaches the bar.** Volatility scaling moved the
   raw Sharpe by 4.55% and left the cost drag unchanged. The no-trade band cut the drag by 3.40% against its own
   like-for-like control and left the Sharpe at 59.69% of its bar. A change of this class moves a Sharpe by tens
   of percent, not by the factor the bar requires.

One consequence deserves stating plainly, because it is the part that invites over-reading. The failure ledger,
the refusals and the eliminated regions all grew during this wave, and that growth is real and measurable.
**Eliminating failures produces convergence on what is left. It does not produce alpha.** The eliminated space
growing monotonically is the improvement this programme can actually point at, and it is a different claim from
the one a reader might want. No unit in this wave wrote, and no figure here supports, the claim that narrowing
the search to what survives makes the remainder profitable.

---

## 7. Evidence boundary and what is not claimed

**MEASURED in this wave:** the cross-sectional book and two declared construction changes on the 48-symbol DCC
long-history corpus, on the S2 window 1988-10-13..2026-10-12; the measured-cost net at 22.185 bps; the cost
sweep at 0 / 5 / 22.185 bps; the information ratio against both declared benchmarks; the deflated Sharpe and the
PBO wired from `signalterm`; and one measured defect in S2's turnover read.

**NOT MEASURED:** no fleet bot was re-run, no MQL5 was compiled, no live or paper trading was performed, and no
candidate is promoted. The 14 bots stay WITHHELD. The numbers here are measurements of a corpus and a set of
constructions, and they say nothing about any bot's live behaviour.

**NOT DONE, listed rather than implied:** the sweep has three levels, so the cost at which each book crosses its
bar is bracketed rather than located; no cost level between 0 and 5 bps was run. V1's bar is reported at three
moment conventions and not at every convention a reader might prefer. The corrected turnover read was measured on
S2's engine and is not applied to any other record. The held-out halves are the fixed rules' own chronological
second halves, and every window in this programme has been read before by earlier waves, so the protocol here is
a discipline (rules frozen and hashed before the reading) and not a claim of uncontaminated out-of-sample data.

**Labels.** The Sharpe figures, bars, drags, turnover totals, benchmarks, gate checks and held-out figures quoted
in this document are FETCHED from the records named beside them, and the S2 sweep, V1's sweep, V2's candidate
sweep, the corrected turnover read, the HUBB session and the bar ladder were each independently recomputed by
this unit with the repository's own functions. The ratios, factors, percentages and the n_trials values at which
a given Sharpe would clear a bar of its own size are INFERRED from those FETCHED figures by inverting the bar.
Nothing in this document is UNVERIFIED, and no figure appears here without a record or a command behind it.

**Reproduce.**

```bash
env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -m mql5bots.shape.cross_sectional   # S2, the reference
env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -m mql5bots.shape.vol_scaled        # V1
env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -m mql5bots.shape.no_trade_band     # V2
env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_cross_sectional.py tests/test_vol_scaled.py tests/test_no_trade_band.py -ra
env -u PYTHONPATH /usr/bin/python3 -m pytest                                          # the canonical gate
```

This document was generated by AI agents. All claims should be verified before external use.
