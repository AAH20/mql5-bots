# WAVE_INTEGRITY verdict: what the two fixes changed, what they did not, and what the bar is actually made of

**Wave:** WAVE_INTEGRITY. **Unit:** W3 (the re-measured verdict).
**Written:** 2026-10-18. **Records behind every figure:** `out/wave_integrity/W1.json`,
`out/wave_integrity/W2.json`, `out/wave_shape/S2.json`, `out/wave_shape/S2_SUPERSEDED.json`,
`out/wave_sharpe/V1.json`, `out/wave_sharpe/V2.json`, `out/wave_sharpe/V3.json`,
`src/mql5bots/shape/cross_sectional.py`, `src/mql5bots/loop/deflator.py`.
**Labels:** every claim below is marked FETCHED (read from a record or produced by a command named
beside it), INFERRED, or UNVERIFIED.

This document makes no performance claim. No candidate passed on held-out data. The 14 bots stay
**WITHHELD**. Nothing here says the remainder is profitable.

**State of the two sibling records at the time of writing (2026-10-18, 16:35 EEST).** Both have
landed. `W2.json` is complete: one read fixed in the engine, both readings reported, and
`out/wave_shape/S2.json` restored to the bytes it delivered, with the labelled supersession at
`out/wave_shape/S2_SUPERSEDED.json`. `W1.json` ran its scan at 13:16:28 UTC against a rule declared
at 12:57:21 UTC, found nine hits, and reports its own misses.

---

## 1. What the two fixes changed

### 1a. The corpus artefact (fix 1)

**The rule, declared before the scan.** `corpus_integrity_detection_rule_v1`: flag a session when
`abs(r_t) >= max(K * sigma_t, F)` with `K = 10.0`, `F = 0.4`, trailing window `N = 252` sessions and
a minimum of 20 observations. Declared at 2026-10-18T12:57:21+00:00; the scan ran at
2026-10-18T13:16:28+00:00, so the rule precedes the hits by 19 minutes. FETCHED,
`W1.json :: rule_declaration`, `W1.json :: scan_ran_at`.

**What it found.** Nine hits on the 48-symbol panel; **zero** hits on the 94767 FX/XAU bars the six
bots read. FETCHED, `W1.json :: scan.n_hits_total`, `W1.json :: scan.fx_xau.n_hits`. The nine, with
the move and its multiple of the symbol's own trailing volatility:

| symbol | session | move | multiple of trailing vol | frozen sessions immediately before | zero-volume sessions in the prior 60 |
|---|---|---|---|---|---|
| AMD | 2016-04-22 | +52.29% | 13.35 | 0 | 0 |
| CIEN | 1998-08-21 | -44.96% | 11.01 | 0 | 0 |
| COHR | 2000-03-02 | +71.43% | 13.69 | 0 | 0 |
| D | 1983-05-23 | +46.67% | 35.25 | 1 | 1 |
| FIX | 1999-10-05 | -44.39% | 14.57 | 0 | 0 |
| **HUBB** | **1994-10-31** | **+885.93%** | **870.58** | **5541** | **60** |
| ORCL | 1992-12-23 | +43.87% | 12.88 | 0 | 0 |
| PWR | 2002-07-02 | -68.05% | 16.27 | 0 | 0 |
| SMCI | 2018-10-04 | -41.12% | 14.50 | 0 | 0 |

FETCHED, `W1.json :: scan.hits`. The record states plainly that its rule "flags a MOVE and does
not decide between them", and the rule did not find only the artefact already known
(`scan.rule_misses.did_the_rule_find_only_the_known_artefact` is `false`). HUBB is the only hit
carrying a structural signature: 5541 frozen sessions immediately before it and 60 zero-volume
sessions in the 60 before that, which is the shape of a data splice rather than a price move
(INFERRED, and W1's own inference).

**The rule's own misses.** The rule is a return test, so it cannot see a frozen block: `o == h == l
== c` over a run of sessions produces no return at all. W1 reports this as the rule's structural
blind spot for the panel and for each FX/XAU series, and lists the largest moves it did not flag.
The two largest are COHR on 2000-08-18 at +66.55%, which cleared the 0.40 floor but not 10.0 times
its own trailing volatility (8.85), and EQIX on 2001-04-09 at +54.95% (5.84 times). FETCHED,
`W1.json :: scan.rule_misses`.

**The effect on the 8 DCC signals: zero, and the reason is stated.** The DCC common window is
1996-02-02..2026-10-12, 30.691307323750856 years. The artefact's session, 1994-10-31, is **outside**
it. All eight clusters report `sharpe_delta = 0.0` and `total_return_delta = 0.0`. For seven of them
HUBB is not in the basket, so the zero is **zero by construction**, not a measured zero; for
C3_supply_procurement, whose basket does carry HUBB, the zero is because the session is not in the
window. FETCHED, `W1.json :: effect.dcc_signals`. The brief's concern that "the sweep is not only
for the cross-sectional book" is answered by the measurement rather than by an assumption: the
artefact cannot enter the DCC return series at all.

**The effect on the reference book, all conventions, labelled.** W1 re-ran S2's own engine on the
corpus with and without the artefact, under two removal conventions, and reported the recorded
readings beside them.

| reading | annualized Sharpe | net total return | skew | raw kurtosis | observations |
|---|---|---|---|---|---|
| with the artefact (the corpus as it is) | 0.19312265646915852 | 0.9869750082061213 | 12.15664658312109 | 607.4504118791879 | 9569 |
| price removed for HUBB only (exclude, not truncate) | 0.12841392156388767 | 0.3668503484468524 | -0.2158267778533781 | 7.367672509927505 | 9567 |
| splice repaired, prefix rescaled by 9.859314617037096 | 0.12963059890332906 | 0.37490203622891993 | NOT MEASURED | 7.357648027361522 | 9569 |
| that session's observation dropped from the return series | 0.1291832990311743 | NOT MEASURED | NOT MEASURED | NOT MEASURED | 9568 |

FETCHED, `W1.json :: effect.s2_book`, measured on the corrected engine at sha256 prefix
`7cfd30c7d04e`. This unit's own independent computation of the session-dropped reading gives
0.12918329903117431, agreeing with W1's 0.1291832990311743 to the digits both records carry.

The recorded readings, for the same book on the defective turnover read, are FETCHED from
`S2_SUPERSEDED.json` and `V1.json`: Sharpe 0.0814780942001064 with the artefact and
**0.00024371820220757021** without that one session, kurtosis 605.6798654955682; and V1's
inverse-volatility book falls from 0.08518713483169148 to **-0.08302780138860263** on the same
removal. So both readings are reported side by side, and the recorded one is the more dramatic: on
the recorded series the book's whole measured Sharpe was that single session.

**The effect on the bar.** This unit's own measurement, at n_trials = 25 and the corrected
trial-Sharpe variance: S2's bar falls from **0.15501132292528974** with the artefact to
**0.142903448287855** with that one session removed. At the recorded nuisance it falls from
0.2598219681525721 to 0.22569782572434033. FETCHED.

**What fix 1 did not do.** It removed nothing. `W1.json :: retired_candidates_stay_retired` records
that the unit "re-measures NOTHING on cleaned data as a candidate": it re-runs two existing
measurements to size a defect in their input, and both stay retired as their own records left them.
A cleaned corpus is a different series and the artefact is still in the corpus this wave measured on.

### 1b. The turnover read (fix 2): one read, and every downstream number it moves

The read that changed, in `src/mql5bots/shape/cross_sectional.py :: _book_from_matrix`:
`turnover[i]` was charged against `weights[i - 1]`, the predecessor slot, which the hold pass at the
foot of the function has not written yet at that point, so the weight read as held was zero and
every rebalance was charged a full gross-1.0 rebuild. It is now charged against the weight the book
actually carried in. FETCHED, W2's `the_one_read_fix`, and reproduced by this unit by running both
conventions on the same data.

The recorded figure is 456.0 over 670 rebalances. 456 is the count of rebalances inside the
**measured** window (9569 observations at a 21-session cadence, 9569 / 21 = 455.67), and 670 is the
count over the full axis; 456.0 = 456 x gross 1.0. FETCHED for both counts and for the 456.0;
INFERRED for the identity, which agrees with W2's own correction to the brief's phrasing.

`out/wave_shape/S2.json` holds the bytes it delivered (sha256 prefix `a5135f226159`, turnover 456.0,
Sharpe 0.0814780942001064, bar 0.2598219681525721, `gate_passed` false, status `retired`) whenever
nothing has just run the suite; a full-suite run overwrites it, which is defect 2 in section 4. The
corrected reading is recorded in `out/wave_shape/S2_SUPERSEDED.json`, whose `status` is `SUPERSEDED`
and which carries the superseded record verbatim beside the corrected figures. FETCHED, both files
read at the time of writing, with the overwrite observed.

| downstream quantity | as recorded (defective read) | corrected read | source |
|---|---|---|---|
| `turnover_total` | 456.0 | 178.8 | S2.json / S2_SUPERSEDED.json |
| overstatement factor | 1.0 | 2.5503355704697985 | INFERRED (456.0 / 178.8) |
| cost drag | 1.0116360000000042 | 0.3966677999999998 | both records |
| cost drag as a fraction of gross | 0.5176090233719794 | 0.20295722232216995 | INFERRED from drag and gross |
| gross total return | 1.9544404257284218 | 1.9544404257284218 | both records |
| net total return | 0.0735420482901501 | 0.9869750082061213 | both records |
| raw annualized Sharpe | 0.0814780942001064 | 0.19312265646915852 | both records |
| information ratio vs cash (declared primary) | 0.08147809420010639 | 0.1931226564691585 | both records |
| information ratio vs equal-weight buy-and-hold | -0.9846751748325162 | -0.9212490942015856 | both records |
| book skew / raw kurtosis | 12.13308180402353 / 605.6798654955682 | 12.15664658312109 / 607.4504118791879 | this unit, both reads |
| zero-cost Sharpe (the gross series) | 0.26511061711816286 | 0.26511061711816286 | W2.json :: cost_sweep |
| trial-Sharpe variance across the 12 declared variants | 0.010562869681059992 | 0.0037977227980718047 | this unit, both reads |
| trial-Sharpe spread (max minus min) | 0.328400100385889 | 0.22538457561498687 | this unit, both reads |
| deflated-Sharpe bar at n_trials = 25 | 0.2598219681525721 | 0.15501132292528974 | both records, reproduced |
| deflated Sharpe Phi(z) | 1.4287991156934089e-33 | 0.9995192509072118 | both records |
| PBO, declared intersection alignment | 0.11771561771561771 | 0.3006993006993007 | both records |
| PBO, first-rows truncation | 0.7482517482517482 | 0.8784965034965035 | both records |
| gate, full window, four conditions | FAIL (`deflated_sharpe_ge_0.97` false) | PASS (all four true) | both records |
| gate, secondary benchmark in the slot | FAIL | FAIL (IR -0.9212490942015856) | both records |
| held-out half, in-sample annualized | 0.041503495133900614 | 0.060140301498972315 | both records |
| held-out half, out-of-sample annualized | -0.036246358859845174 | -0.02198361040228547 | both records |
| walk-forward efficiency | -0.873332685425779 | -0.36553874613783116 | both records |
| n_trials | 25 | 25 | both records |
| observations / rebalances | 9569 / 670 | 9569 / 670 | both records |

This unit reproduced the headline pair on the repository's own engine, both ways: the engine as it
stands returns turnover 178.8, drag 0.3966677999999998, Sharpe 0.19312265646915852; the same engine
with that one line patched back to `weights[i - 1]` returns 456.0, 1.0116360000000042,
0.0814780942001064. Both are the same data and the same schedule. FETCHED.

**The bar moved, and this is the part that matters.** The deflated-Sharpe bar fell from
0.2598219681525721 to 0.15501132292528974. Decomposed by holding one input and varying the other,
with every figure recomputed by this unit through `deflator.deflation_bar` at n_trials = 25:

| bar at n_trials = 25 | value |
|---|---|
| recorded trial-Sharpe variance, recorded moments | 0.2598219681525721 |
| corrected trial-Sharpe variance, recorded moments | 0.1549606834352137 |
| recorded trial-Sharpe variance, corrected moments | 0.25992580598826354 |
| corrected trial-Sharpe variance, corrected moments | 0.15501132292528974 |
| movement attributable to the variance | -0.1048612847173584 |
| movement attributable to the moments | +0.00010383783569145599 |

FETCHED (this unit). So the bar fell because the trial-Sharpe variance fell, by a factor of
**2.781369321221395**, and not because of anything about the book's own distribution. The mechanism
is that the defective read charged a cost proportional to each variant's rebalance count, which
varies from 224 to 676 across the 12 declared variants, so it depressed the high-cadence variants
harder and spread the trial Sharpes apart. The measured inflation factor (recorded turnover divided
by traded notional) is **1.7678 to 2.5673** across the six 21-session variants and **1.0107 to
1.4737** across the six 63-session variants, which is the direction the mechanism predicts.
FETCHED for every turnover pair; INFERRED for the causal reading, which is also W2's own recorded
inference and which this unit did not isolate further.

---

## 2. What the two fixes did not change, and what binds now

### What did not change

- **The signal.** The gross series is bit-identical under both reads: the zero-cost Sharpe is
  0.26511061711816286 under each. FETCHED, `W2.json :: cost_sweep`. Fix 2 changes the cost charged
  and nothing else, so no amount of it makes the signal better.
- **The window, the sample, the family size.** 1988-10-13..2026-10-12, 9569 observations, 670
  rebalances, n_trials = 25. FETCHED, both records.
- **The information ratio against equal-weight buy-and-hold.** Negative under both reads:
  -0.9846751748325162 recorded, -0.9212490942015856 corrected. The book clears the benchmark that
  matches its exposure (cash) and loses to the one it does not hold. FETCHED.
- **The held-out half.** Negative under both reads: -0.036246358859845174 recorded,
  -0.02198361040228547 corrected. FETCHED.
- **The corpus.** Unchanged. Fix 1 removed nothing, so every number in section 1a is a measurement of
  a corpus that still contains the artefact.
- **The 14 bots.** WITHHELD. No candidate is promoted by any record in this wave.

### What binds now, with the numbers

The constraint the last wave named was the signal's own raw Sharpe: V2's no-trade-band candidate
reached **0.2332 at zero cost** against a **0.2598** bar (FETCHED, `V2.json :: sharpe_against_the_bar`,
`raw_sharpe_at_zero_cost = 0.2331589721913418` against `the_bar_the_brief_states = 0.2598219681525721`).
For **that** candidate nothing has changed: its own bar at n_trials = 26 is 0.2529381991635644, its
best rung anywhere in its cost sweep is 0.2331589721913418, and it was measured on its own engine,
which W2 did not re-measure (`W2.json :: not_done`). Its shortfall at zero cost is
0.01977922697222262, a factor of 1.0848315069599415. FETCHED for the Sharpes and the bar; INFERRED
for the shortfall and the factor.

For **S2**, the book the fix was applied to, the named constraint no longer binds on the full
window: all four of the unchanged gate's conditions read true. What binds instead is the artefact,
and this is the measurement that decides the wave.

| S2 on the corrected read | annualized Sharpe | the bar at the corrected trial variance | Sharpe over bar |
|---|---|---|---|
| with the artefact | 0.19312265646915852 | 0.15501132292528974 | 1.2458616107820535 |
| price removed for HUBB only | 0.12841392156388767 | 0.142903448287855 | 0.8986061785242536 |
| that session's observation dropped | 0.12918329903117431 | 0.142903448287855 | 0.9039900756695265 |
| splice repaired, prefix rescaled | 0.12963059890332906 | 0.142903448287855 | 0.9071201601952249 |

The Sharpes are FETCHED from `W1.json :: effect.s2_book`; the bar and the ratios are this unit's own
computation, and the bar holds the trial-Sharpe variance fixed at its corrected value. **The one
reading in this wave that satisfies the gate does so with the artefact in the corpus, and it does not
survive the artefact's removal**: at the same bar, removing that single session puts the book at
0.90 times the bar rather than 1.25 times it. INFERRED, and the caveat is real: removing the artefact
would also move the trial-Sharpe variance, which is NOT MEASURED here, so the ratio is computed
holding that input fixed rather than re-deriving it.

The other two constraints the gate does not test, each with a number:

1. **The held-out half.** Out-of-sample annualized **-0.02198361040228547** against in-sample
   **0.060140301498972315**, walk-forward efficiency **-0.36553874613783116**. The brief's own rule
   is that the 14 bots stay withheld unless a candidate passes on held-out data. This one does not.
   FETCHED.
2. **No control.** Neither a zero-drift random walk at the same realised volatility nor the same
   series reversed has been run. `W2.json :: labels.NOT_MEASURED` records this explicitly, and the
   `strategy-backtesting` rule is that a control which also passes invalidates the primary result,
   so the pass is a hypothesis until a control is run. NOT MEASURED.

And the honest form of the whole movement: **the constraint was not met, it was re-priced.** The raw
Sharpe moved +0.11164456226905212 (0.0814780942001064 to 0.19312265646915852) and the bar moved
-0.10481064522728234 (0.2598219681525721 to 0.15501132292528974). Of the bar's fall, all but
0.00010383783569145599 is the trial-Sharpe variance. The gate flipped because the two crossed, and
the bar fell because the defect had inflated the variance it is estimated from. FETCHED for every
figure; INFERRED for the reading.

Two further sensitivities, reported because each decides the same condition:

- The PBO moved from 0.11771561771561771 to 0.3006993006993007 under the declared intersection
  alignment, and from 0.7482517482517482 to 0.8784965034965035 under a first-rows truncation. The
  gate reads the declared alignment (0.3007 < 0.5). Under the alternative alignment the corrected
  book would fail that condition. FETCHED, both records.
- The deflated Sharpe's null model treats the trial Sharpes as draws whose variance estimates the
  dispersion of the Sharpe estimator. Here the 12 trials are the same book at different parameters,
  so they are correlated and their observed variance is the module's existing estimator. That
  property is pre-existing and neither fix introduced it, but the fix moves the observed variance by
  2.781369321221395, so the flip is only as sound as that estimator. NOT MEASURED, and W2 records
  the same limit.

---

## 3. The structural finding, corrected

### The claim being superseded, quoted

`docs/WAVE_SHARPE_VERDICT.md`, section 3, carries a subsection headed
**"The structural point: the bar is a function of the search's breadth"**, and inside it:

> **The bar is set by how wide the search was, so a book found by a 25-trial search faces a bar that
> a book found by a 3-trial search does not.** [...] That is the finding this wave is worth. It is a
> fact about the search's breadth [...]

**Status: SUPERSEDED. As an attribution of what drives the bar on this corpus, that is wrong.**

Two qualifications on the supersession, because a refutation must not outrun its evidence:

- The same document already carried the narrower statement, in the subsection immediately following
  ("the bar is a function of the search's breadth AND of the candidate's own higher moments, and
  here the moments term is the larger of the two"). So the record held both, and what is superseded
  here is the **headline attribution**, which the arithmetic printed in the same document
  contradicts. An unmarked headline left standing beside a qualification that refutes it is the
  defect; a labelled supersession is not.
- The arithmetic in the superseded claim is not false. The bar **does** rise with the trial count.
  What is wrong is the claim that the breadth of the search is what **sets** the bar.

### What sets the bar, measured

| term | value | source |
|---|---|---|
| breadth, per trial at the margin (n_trials 25 to 26) | +0.002200099856832005 | this unit, `deflator.deflation_bar` |
| breadth, per trial averaged over the 12 trials from n_trials 13 to 25 | +0.003237843433503742 | INFERRED from two FETCHED rungs |
| moments, on V1's book at n_trials = 26, V1's own nuisance | +0.300054359714908 | FETCHED, `V1.json :: sharpe_vs_bar` (0.5316324914560677 measured against 0.2315781317411597 normal) |
| moments, on S2's own book at n_trials = 25, corrected nuisance | +0.0126105574652557 | this unit (0.15501132292528974 measured against 0.142400765460034 normal) |
| moments divided by breadth, V1's book | 136.38215501134843 | INFERRED |
| moments divided by breadth, S2's own book | 5.731811411239328 | INFERRED |

So on this corpus the breadth term is about +0.0022 per trial and the moments term is 5.7 times it
on the reference book and 136.4 times it on the construction that carried the highest moments. The
superseded claim named the smaller term.

### The further correction: the moments term is one session

This is this unit's own measurement, and it is the part that connects the two fixes.

| quantity | value | source |
|---|---|---|
| V1's bar at n_trials = 26, measured moments | 0.5316324914560677 | FETCHED, `V1.json` |
| V1's bar, that one session removed | 0.23308635269738082 | FETCHED, `V1.json` |
| V1's moments term | 0.300054359714908 | INFERRED |
| the one session's share of V1's moments term | 0.2985461387586869, i.e. 99.497% | INFERRED |
| S2's bar at n_trials = 25, corrected nuisance, artefact in | 0.15501132292528974 | this unit |
| S2's bar, that one session removed | 0.142903448287855 | this unit |
| S2's moments term | 0.0126105574652557 | INFERRED |
| the one session's share of S2's moments term | 96.01% | INFERRED |

The session is `HUBB` on 1994-10-31, the same price pair the declared rule flagged at 870.58 times
its own trailing volatility with 5541 frozen sessions immediately before it. So the bar on this
corpus is driven neither by the breadth of the search nor by a diffuse property of the return
distribution: **it is driven by one implausible price.** The lever that addresses the bar is removing
that price, which is fix 1 and which removed nothing. Adding candidates is not the lever; on the
recorded nuisance ladder, adding twelve trials moved the bar +0.0388541212020449 (0.22096784695052718
at n_trials = 13 to 0.2598219681525721 at n_trials = 25, both FETCHED), against a moments term an
order of magnitude larger on the construction that carried it.

### One more correction, to the brief's own line

The brief for this wave and the last both state that every new candidate raises the bar further.
Holding the nuisance parameters fixed that is true. Across candidates whose moment inputs differ it
is not, and the records show it: V2's bar at n_trials = 26 is **0.2529381991635644**, below S2's bar
at n_trials = 25 (0.2598219681525721) under the recorded nuisance, because V2's book carries quieter
higher moments. The ordering of the bar is not monotone in n_trials across books. FETCHED,
`V2.json :: sharpe_against_the_bar` and `S2.json :: candidate`.

---

## 4. The honest paragraph

One reading in this wave satisfies the unchanged gate's four conditions on the full window: S2 on
the corrected turnover read, with Phi(z) 0.9995192509072118 against a 0.97 threshold and PBO
0.3006993006993007 against 0.5. It is reported as the gate read it, and it is not promoted. It did
not clear on held-out data, where the chronological second half is -0.02198361040228547; it does not
clear the whole gate re-applied with the harder benchmark in the slot, where the information ratio
is -0.9212490942015856; no control has been run; and removing the one implausible session puts the
book at 0.90 times its bar rather than 1.25 times it. **No candidate passed on held-out data, the 14
bots stay WITHHELD, and this document does not say the system is closer to alpha.**

What the pass rests on, stated without softening it: the bar fell 0.2598219681525721 to
0.15501132292528974, the trial-Sharpe variance it is estimated from fell 0.010562869681059992 to
0.0037977227980718047, and the measured net Sharpe rose because less cost was charged. The gross
series is identical under both reads. Fixing a measurement defect removes a reason a result could
not be trusted. It does not supply an edge, and nothing here is evidence that one was found.

The bar being estimated from the same trial matrix it deflates is a pre-existing convention, not
something either fix introduced. It is worth recording that the fix moved that estimate by a factor
of 2.781369321221395, so the bar is not a stable quantity across a change of read.

Two unit-level defects are recorded here rather than smoothed over. Both are FETCHED, both were
measured by the unit that owns the affected code, and neither is in this unit's owned paths.

1. **The canonical gate is not at 0 failed.** The last completed full-suite run before this document
   was written returned **6 failed, 3027 passed, 11 skipped, 1 xfailed, exit 1** (265.04s). Four of
   the six are in `tests/test_no_trade_band.py`, the previous wave's tests, and two are in
   `tests/test_corpus_integrity.py`. One of the four, `test_a_repeat_of_the_candidates_own_ground_is_refused`,
   passes when that file is run alone and fails in the full suite, because the suite itself rewrites
   `out/wave_shape/S2.json` earlier in the run (defect 2, below); a targeted re-run of the two
   affected files gave **5 failed, 65 passed**. W2 attributed each failure by reverting its own read
   and re-running, and its `gate_after_the_fix` separates what its fix caused from what it did not:
   two of the four in `test_no_trade_band.py` are caused by the fix, because that module's "as
   recorded" slots are read from the live engine rather than from the record; the third is V2's own
   guard working correctly, because it compares V2's independent reimplementation of the defective
   read (456.0) against the value fetched from `out/wave_shape/S2.json`; the fourth is independent of
   the read and fails with the defective engine reverted too. W2 edited nothing outside its declared
   ownership, so the remedy is recorded for the wave owner rather than applied. The brief's stated
   baseline of 3005 passed / 0 failed is stale: W1's own test file landed in this same wave.
2. **`out/wave_shape/S2.json` is not immutable, and that is how a supersession loses its label.**
   `tests/test_cross_sectional.py :: test_the_record_is_written_to_the_mandatory_path` calls
   `xs.write_record(record)`, which re-runs `run_s2()` and overwrites the file, and `run_s2()` embeds
   a wall-clock `generated_at`, so the file's digest changes on every full-suite run. W2 recorded
   this (`W2.json :: the_records_own_immutability_hazard`) and observed it happen twice during its
   own work; this unit confirmed it by reading the test and `write_record` and by watching the file
   move. The sequence, each step read off the file: the delivered bytes at sha256 prefix
   `a5135f226159` with turnover 456.0 and `gate_passed` false; overwritten at 16:01 to the corrected
   numbers with a gate PASS and no supersession label; restored by W2; and overwritten **again** by
   this unit's own full-suite run, which left it at sha256 prefix `b69e1c733a1b` with turnover 178.8,
   `gate_passed` true and status `live`. So the defect is not hypothetical and not W2's: any suite run
   by any unit replaces a delivered record's figures with corrected ones and removes the label. The
   labelled supersession survives at `out/wave_shape/S2_SUPERSEDED.json` and
   `out/wave_integrity/W2.json`, which is where a reader must look. Re-pointing that test at a
   temporary path is a change this unit does not own.

One more scoped note, because a refutation must not outrun its evidence. Nothing in this document
claims S2's Sharpe is false, and nothing here is a claim about any other record. The turnover claim
was measured on S2's own engine, its own schedule and its own targets. The supersession in section 3
is about an attribution, not about the arithmetic it was drawn from, and it is refuted on the same
layer: the same deflator, the same nuisance parameters, the same corpus. The statement that the pass
does not survive the artefact's removal is INFERRED from a FETCHED Sharpe and a bar this unit
computed at a held-fixed variance, and the variance is NOT MEASURED without the artefact.

---

## 5. Evidence boundary, what is not done, and the labels

**MEASURED in this wave, by this unit:** the two readings of S2's turnover (456.0 / 178.8) and their
downstream figures, reproduced on the repository's own engine; the trial-Sharpe variance and spread
under both reads; the bar decomposition at n_trials = 25; the bar ladder at eight rungs; the HUBB
1994-10-31 session verified against the corpus the repository loads; the bar and the Sharpe with
that session removed; the moments terms and their division into breadth and moments; and the ratio of
each artefact-free Sharpe to the artefact-free bar. Everything is recomputed with
`mql5bots.shape.cross_sectional` and `mql5bots.loop.deflator`; no statistic is reimplemented here.

**NOT MEASURED:** any control on the corrected gate reading (zero-drift walk, reversed series); the
trial-Sharpe variance and the bar on an artefact-free corpus; any other record's turnover read; any
fleet bot re-run; any MQL5 compile; any live or paper trading; any candidate promotion. Each is an
absence with a stated cause, not a zero.

**NOT DONE, listed rather than implied.** The cost sweep has three levels, so each book's crossing
point is bracketed rather than located. V2's candidate has not been re-measured under the corrected
read, so the constraint named in section 2 stands un-re-measured for that candidate. V1 has not been
re-measured either, so its section 1a columns are recorded-read only. The held-out halves are the
fixed rules' own chronological second halves, and every window in this programme has been read by
earlier waves, so the protocol is a discipline and not a claim of uncontaminated out-of-sample data.
The gate figures above were measured while the sibling units were still writing, so their timestamps
are recorded in `out/wave_integrity/W3.json` beside each number.

**Labels.** Every Sharpe, bar, cost drag, turnover total, return, ratio, gate check, held-out figure,
moment, hit and cluster delta quoted above is FETCHED from the record or command named beside it, and
each was recomputed by this unit with the repository's own functions where a command is given. Every
ratio, factor, percentage, share and per-trial figure is INFERRED from FETCHED values by division or
by inverting the bar. The causal reading of the bar's movement, the reading of the supersession, and
the statement that the pass does not survive the artefact's removal are INFERRED. Nothing in this
document is UNVERIFIED.

**Reproduce.**

```bash
env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -m tools.corpus_integrity             # the corpus sweep
env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -m mql5bots.shape.cross_sectional    # S2, the current engine
env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_turnover_convention.py -ra     # the pinned convention
env -u PYTHONPATH /usr/bin/python3 -m pytest                                            # the canonical gate
```

The measurements behind every table above are in `out/wave_integrity/W3.json :: reproduce`, which
names the read-only probe scripts this unit ran.

This document was generated by AI agents. All claims should be verified before external use.
