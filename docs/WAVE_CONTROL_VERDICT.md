# WAVE_CONTROL verdict: the artefact-free candidate failed its own bar, and the pass the controls cleared was not a pass

**Wave:** WAVE_CONTROL. **Unit:** C3 (the verdict).
**Written:** 2026-10-20.
**Records behind every figure:** `out/wave_control/C1.json` (sha256 prefix `e329293179cc`),
`out/wave_control/C2.json` (`572ce038d4cd`), `out/wave_integrity/W1.json`,
`out/wave_integrity/W2.json`, `out/wave_integrity/W3.json`, `out/wave_shape/S2_SUPERSEDED.json`,
`docs/WAVE_CONTROL_BRIEF.md`, and the commands named beside each table.
**Labels:** FETCHED (read from a record, or produced by the command named beside it), MEASURED
(computed by this unit with the repository's own functions on inputs named here), INFERRED (an
arithmetic or causal reading of FETCHED values), UNVERIFIED.

This document makes no performance claim and no superlative. No candidate passed. The 14 bots are
**WITHHELD**.

**State of the two siblings.** C1 landed at 03:14 local and has not moved since. C2 landed at 03:08
and rewrote its own record twice while this unit worked: to `2026-10-20T00:19:16.829971+00:00` (adds
the units finding of section 2b) and to `2026-10-20T00:26:52.896806+00:00` (adds the splice-repaired
panel of section 2). Both rewrites were the unit's own generator, not the suite; the suite read the
records and wrote none of them (section 5). Every figure below was read from the third version, sha256
prefix `e86def17e5e8`. FETCHED, both files.

---

## 1. What the artefact-free candidate reached

The candidate is `xs_spliced_lk252_ns10_rb21`, declared at 2026-10-19T23:00:00+00:00 with the
corpus rule, the split point and both benchmarks fixed before the run. It is the retired
cross-sectional rule with one declared change, the corpus input, and it carries S2's parameters
unchanged rather than claiming a new region on them. FETCHED, `C1.json :: pre_registration`.

### 1a. The full window

Window 1988-10-13..2026-10-12, 9569 sessions, 670 rebalances, `n_trials` 26 (25 inherited plus this
one candidate, derived from the registry). FETCHED, `C1.json :: evaluation`,
`C1.json :: pre_registration.n_trials_convention`.

| quantity | value | source |
|---|---|---|
| net total return | 0.37490203622891993 | FETCHED, `C1.json :: evaluation.net_total_return` |
| gross total return | 1.0438928058759998 | FETCHED, same block |
| cost drag | 0.3964459499999998, i.e. 0.37977649406953784 of gross | FETCHED, same block |
| turnover | 178.7 | FETCHED, same block |
| annualized Sharpe | 0.12963059890332906 | FETCHED, same block |
| max drawdown (peak to trough of compounded equity, as a positive fraction) | 0.7975751471029149 | FETCHED, same block; definition at `src/mql5bots/shape/spliced_book.py :: _max_drawdown` |
| skew | -0.21583050972972398 | FETCHED, same block |
| raw kurtosis | 7.357648027361522 | FETCHED, same block |
| largest absolute weight sum | 1.3877787807814457e-17 | FETCHED, same block |
| deflated Sharpe Phi(z) | 0.7008927151713181 | FETCHED, `C1.json :: gate` |
| PBO, declared intersection alignment | 0.3006993006993007 | FETCHED, `C1.json :: pbo` |
| PBO, first-rows truncation | 0.923951048951049 | FETCHED, same block |
| PBO for the candidate alone | None, NOT MEASURED (one rule has no selection to overfit) | FETCHED, same block |

The weights sum to zero to 1.4e-17, so the book carries no net market exposure and cash is the
exposure-matched benchmark. The net total is NOT gross minus drag: 1.0438928058759998 minus
0.3964459499999998 is 0.6474468558759999 against a measured net of 0.37490203622891993, because the
charge accrues on running equity at each rebalance and the total compounds. INFERRED. The drag is
therefore a statement about the charge, not an additive deduction from the total.

### 1b. Both benchmarks

| benchmark | information ratio | source |
|---|---|---|
| cash (declared primary, exposure-matched) | 0.12963059890332906 | FETCHED, `C1.json :: benchmarks` |
| equal-weight buy-and-hold of the same 48 symbols | -0.9261864575113763 | FETCHED, same block |
| buy-and-hold total return, same window | 5658.343206728626 | FETCHED, `C1.json :: evaluation.buyhold_total_return` |

The book clears the benchmark that matches its exposure and loses to the one it does not hold. The
whole gate re-applied with buy-and-hold in the information-ratio slot also fails. FETCHED,
`C1.json :: gate_secondary_benchmark.gate_passed` is false, with `deflated_sharpe_ge_0.97` false and
`positive_information_ratio` false. The 48 names are the ones that survived to today, so that
buy-and-hold is hindsight-selected and the rule's gap to it is understated rather than flattered.
INFERRED, and it is the standing rule on a survivorship-selected universe.

### 1c. The cost sweep

Gross total return is identical at every level (1.0438928058759998), so the sweep measures the
charge and nothing else. FETCHED, `C1.json :: cost_sweep.blocks`.

| cost, bps | annualized Sharpe | Sharpe over the gate-convention bar | net total return | held-out TEST half, annualized | IR vs buy-and-hold |
|---|---|---|---|---|---|
| 0.0 | 0.21273620762236492 | 1.4780387544246294 | 1.0438928058759998 | -0.010215255043332538 | -0.8851239090257796 |
| 5.0 | 0.19401645988881736 | 1.347978559535985 | 0.8692490196564098 | -0.012878700688131128 | -0.894391191196646 |
| 22.185 (measured) | 0.12963059890332906 | 0.9006414614596733 | 0.37490203622891993 | -0.02198361040228547 | -0.9261864575113763 |

The Sharpe column is FETCHED. The ratios are this unit's division of each Sharpe by
0.14393141383168861 and are INFERRED. The crossing sits between 5 and 22.185 bps, so it is
bracketed rather than located. Two qualifications belong beside it. The bar those ratios use is
computed from a trial-Sharpe variance measured on the net series at 22.185 bps, so the 0.0 and 5.0
rows compare a Sharpe from one series to a bar whose nuisance input came from another, which is why
they are not a clearance. And the held-out TEST half is negative at all three levels, so the
full-window crossing does not carry out of sample at any cost in the sweep.

### 1d. The held-out split, both halves separately

Split rule `chronological_halves_of_the_fixed_rules_own_measured_sessions_v1`, split point
2007-10-04, declared before the run, halves disjoint and never averaged. FETCHED,
`C1.json :: held_out`.

| half | window | sessions | annualized return | annualized Sharpe | IR vs cash | IR vs buy-and-hold | max drawdown | net total |
|---|---|---|---|---|---|---|---|---|
| DEV | 1988-10-13..2007-10-03 | 4784 | 0.03977514276919969 | 0.3667140009741883 | 0.36671400097418827 | -0.9250657927565299 | 0.47199444532737894 | 1.0969124865818922 |
| TEST | 2007-10-04..2026-10-12 | 4785 | -0.02198361040228547 | -0.1208886152888752 | -0.12088861528887519 | -0.9290797065128464 | 0.6551920872478684 | -0.3443207358309428 |

FETCHED, every cell. The full-window positive is a first-half result. Read as two findings, the
rule worked on the half it was developed against and lost money on the half it did not see. The
information ratio against buy-and-hold is between -0.925 and -0.929 in both halves, which is the
one number that does not move.

### 1e. The gate, and the disposition

Three of four conditions read true: positive net at the measured cost, positive information ratio
against cash, PBO below 0.5. `deflated_sharpe_ge_0.97` reads false at Phi(z) 0.7008927151713181.
The gate is conjunctive, so three of four is a fail. FETCHED, `C1.json :: gate.checks`,
`C1.json :: disposition`. The candidate is retired with its reason and the region
`splice_repaired_cross_sectional_lookback_sessions_252` eliminated. FETCHED,
`C1.json :: disposition.status` is `retired`.

---

## 2. Did the controls falsify it?

**No.** Neither control passes, on either of the two panels C2 measured, so neither falsifies the
reading it was run against, and neither falsifies the candidate. The verdict is `NOT_FALSIFIED` on
both panels. Per the rule, that is not corroboration: it means the two cheapest ways to manufacture
a pass were tried on this data and neither reproduced the pass.

C2 measured both panels through one function, with C1's readings never reused. Panel A is the
corpus as it stands. Panel B is C1's splice-repaired panel, which is the one the wave's candidate is
measured on.

**Panel A, the corpus as it stands.**

| reading | annualized Sharpe | net total return | IR vs cash | IR vs buy-and-hold | Phi(z) | PBO | gate |
|---|---|---|---|---|---|---|---|
| primary (the rule) | 0.19312265646915852 | 0.9869750082061213 | 0.1931226564691585 | -0.9212490942015856 | 0.9995192509072118 | 0.3006993006993007 | **PASS** |
| reversed series | -0.16893046364780556 | -0.602439125538313 | -0.1689304636478056 | 0.29841550932941013 | 0.0 | 0.40064102564102566 | fail |
| zero-drift random walk | -0.2757947858890378 | -0.7628607841771892 | -0.2757947858890377 | -0.15127033431189535 | 0.0 | 0.9181235431235432 | fail |

**Panel B, the splice-repaired corpus.**

| reading | annualized Sharpe | net total return | IR vs cash | IR vs buy-and-hold | Phi(z) | PBO | gate |
|---|---|---|---|---|---|---|---|
| primary (the candidate's rule) | 0.12963059890332906 | 0.37490203622891993 | 0.12963059890332906 | -0.9261864575113763 | 0.7337950534801172 | 0.3006993006993007 | fail |
| reversed series | -0.1703594200324576 | -0.6048866745687528 | -0.1703594200324576 | 0.29247235909580377 | 0.0 | 0.34061771561771564 | fail |
| zero-drift random walk | -0.3391996907921386 | -0.771439993589488 | -0.3391996907921385 | -0.2112117331543543 | 0.0 | 0.5725524475524476 | fail |

FETCHED, `C2.json :: primary`, `C2.json :: controls`, `C2.json :: splice_repaired_corpus`.
Both controls lost money on both panels, so they fail the net and the information ratio as well as
the deflation condition, and no choice of bar could have rescued either. On both panels the
reversed series fails three of four (its PBO passes) and the zero-drift walk fails all four.

The constructions are stated in the record and both are the ones the brief asked for. The zero-drift
walk rebuilds each symbol on its own sessions with simple returns whose mean is exactly zero
(largest absolute generated mean 2.442377711853409e-18) and whose sample standard deviation equals
the symbol's own (largest absolute difference 5.898059818321144e-17), from seed 20261020, and it
preserves the 14316-session union axis. The reversed series reverses each symbol's closes on the
original timestamps, so the log-return sum is the exact negation of the original's (largest absolute
sum 6.750155989720952e-14) and no value is invented. FETCHED, `C2.json :: controls.*.construction`,
`C2.json :: controls.*.structure`, `C2.json :: splice_repaired_corpus.controls`. Every reading sits
on 9569 observations, at 22.185 bps, under the same four gate conditions. FETCHED,
`C2.json :: identical_conditions`.

### 2a. What the two panels establish

On both panels the rule's reading is the only one of the four gate readings with a positive net
total return, and both controls lose money. So neither construction reproduced the artefact-in pass on panel A, and neither
reproduced the candidate's positive net on panel B. That is the whole content of `NOT_FALSIFIED`:
the engine does not manufacture this P&L out of a driftless walk or out of the sample's own drift.
It is evidence about the engine, and it is not evidence of an edge.

The panel B measurement is also a corroboration of C1's book, which is a separate and useful thing.
C2 built the repaired panel itself and reports Sharpe 0.12963059890332906 and net
0.37490203622891993, matching C1's figures to the digits both records carry. Its Phi(z) differs
(0.7337950534801172 against C1's 0.7008927151713181) for one stated reason: C2 declares the
inherited registry at 25 trials and C1 counts the wave's own candidate at 26. Both counts fail the
bar, 0.1429027642872433 and 0.14393141383168861, so the difference is a sensitivity and not a
disagreement. I reproduced both pairs from the one trial-Sharpe variance
0.0037977227980718047 and the candidate's own moments, which is how I know the divergence is the
trial count alone. FETCHED for the readings, MEASURED for the reproduction:
`C2.json :: splice_repaired_corpus.cross_check_against_c1` and `n_trials_sensitivity`.

So the controls do not stand in the way of anything. The candidate is retired on its own gate, and
the one pass in the wave fails for a reason the controls could not have found, which is the units
its statistic is fed in.

### 2b. The pass the controls left standing does not survive its own statistic's units

C2 measured the deflated Sharpe under the units `signalterm` documents, and the panel A pass does
not survive them. Panel B fails under either convention, so the finding changes the reasoning behind
the verdict rather than its direction.

The documented convention is FETCHED from the statistic's own docstring
(`signalterm/backtest/metrics/deflated.py`): `sharpe` is "the observed Sharpe of the *selected*
strategy, per period", `sample_length` is "T, the number of return observations behind `sharpe`",
and the z-score is `(SR - SR0) * sqrt(T - 1) / sqrt(1 - skew*SR + ((kurtosis - 1)/4)*SR^2)`. The
programme feeds an ANNUALIZED Sharpe with T = 9569 sessions, so `sqrt(T - 1)` multiplies an
annualized figure as though each session were an independent annual observation.

| reading | Phi(z) as the gate reads it | Phi(z) under the documented units | bar, gate convention | bar, documented units (per session, then annualized) |
|---|---|---|---|---|
| primary (artefact in), n=25 | 0.9995192509072118 | 0.6777939676688332 | 0.15501132292528974 | 0.024859217733810342 (0.39462784746761304) |
| candidate (artefact out), n=26 | 0.7008927151713181 | 0.5135852604197528 | 0.14393141383168861 | 0.027112648257233328 (0.430399948038049) |

The primary's two Phi values, both bars and the candidate's gate-convention Phi are FETCHED
(`C2.json :: units_finding`, `C1.json :: gate`). I reproduced the primary's matched-units Phi, its
per-session Sharpe and its per-session bar exactly with `mql5bots.loop.deflator` on the record's own
inputs (Sharpe 0.19312265646915852 / sqrt(252) = 0.01216558384641792, trial variance
0.0037977227980718047 / 252, T 9569, skew 12.15664658312109, kurtosis 607.4504118791879), and
applied the same conversion to the candidate. MEASURED here. The candidate's matched-units Phi and
both annualized-equivalent bars are INFERRED from FETCHED inputs by that conversion.

So the one gate pass in this wave is an artefact of the units rather than evidence, and the
candidate's fail does not depend on the choice: 0.12963059890332906 is 0.90 times the
gate-convention bar and 0.30 times the bar on the documented scale. C2's own panel B reading puts
the candidate's matched-units Phi at 0.5160939860193711 on its 25-trial count, which is the same
fail. FETCHED, `C2.json :: splice_repaired_corpus.survival_verdict`. The control verdict is
unaffected; both controls fail the deflation condition under either convention. FETCHED,
`C2.json :: units_finding.controls_phi_z_matched_units` (0.0006110423402795776 and
0.0037863942931781426).

Two habits of the statistic are worth carrying, because they decide how far this finding reaches.
The correction term is a function of the Sharpe itself, so the pairing is not a cosmetic choice.
And the other consistent pairing (annualized Sharpe with T in years, 37.97 here) gives a still
higher bar, 0.5046599046337026 at n=26 for the artefact-free moments. MEASURED here. The candidate
fails under every one of the three pairings, so nothing in the disposition turns on which one you
prefer.

### 2c. One control reading has a positive secondary information ratio while losing money

The reversed series returns -0.602439125538313 net on panel A and carries an information ratio of
0.29841550932941013 against buy-and-hold, because buy-and-hold of that reversed panel loses
0.9106516507657401. On panel B the same reading gives -0.6048866745687528 net with an information
ratio of 0.29247235909580377, against a buy-and-hold that loses 0.9083028412222922. FETCHED, both
panels. Quoting that ratio without the net would read as a partial pass. The gate reads the
conditions conjunctively and the net fails, so this is a fail, and it is the clearest local example
of why the conjunction matters.

---

## 3. The bar arithmetic, both regimes

Every bar in this section is computed with `mql5bots.loop.deflator`, the module the gate calls, on
`sample_length` 9569 and the two nuisances named in each row. The gate convention is the one the
programme uses: an annualized Sharpe with T = the session count.

### 3a. What sets the bar, with the moments and the ladder separated

| regime | trial-Sharpe variance | bar, normal moments | bar, the corpus's own moments | moments term |
|---|---|---|---|---|
| artefact in (skew 12.15664658312109, kurt 607.4504118791879), n=25 | 0.0037977227980718047 | 0.142400765460034 | 0.15501132292528974 | +0.012610557465255745 |
| artefact in, n=25 | 0.010562869681059992 | 0.22472781522051505 | 0.25992580598826354 | +0.03519799076774849 |
| artefact out (skew -0.21583050972972398, kurt 7.357648027361522), n=25 | 0.010562869681059992 | 0.22472781522051505 | 0.22569525006755686 | +0.0009674348470418148 |
| artefact out, n=26 | 0.0037977227980718047 | 0.14342437311945477 | 0.14393141383168861 | +0.0005070407122338416 |

The artefact-in row at the recorded variance reproduces `0.2598`, the figure the brief quotes: at
S2's recorded moments (skew 12.13308180402353, kurtosis 605.6798654955682) it is
`0.2598219681525721` exactly, and at the corrected moments used throughout this table it is
`0.25992580598826354`, the difference being the corrected kurtosis. The artefact-out row at the same
variance gives `0.22569525006755686`, and the artefact-out row at n=26 is C1's own bar. FETCHED for
the two bars C1 and C2 state and for the recorded `0.2598219681525721`; MEASURED here for the rest,
with the nuisances above. The moments term is the difference between the two bar columns in each row
and is INFERRED.

| breadth, normal moments | ladder | span | average per trial | marginal, last trial |
|---|---|---|---|---|
| at the recorded variance | 0.10693041101607378 (n=3) to 0.22472781522051505 (n=25) | 22 trials | +0.00535442746383824 | +0.001708 |
| at the corpus's own variance | 0.07180725827933554 (n=3) to 0.14342437311945477 (n=26) | 23 trials | +0.0031137876017443143 | +0.001023 |

The n=3, n=7, n=13 and n=25 rungs at both variances are FETCHED, `C1.json :: bar.ladder_*`; the
n=26 rung and the per-trial figures are MEASURED and INFERRED here.

### 3b. Both prior claims were true in their own regime

With the artefact in, the moments term is 12.3 times what one more trial adds at the corpus's own
variance and 20.6 times at the recorded variance. Put against the ladder's average, it is worth 4.0
trials at the corpus's own variance and 6.6 at the recorded one. That is what "the moments set the
bar" means: one implausible session is worth several trials of search, and the lever that removes it
is a data repair rather than a better construction. The claim holds. INFERRED from the two tables.

Without it, the moments term is 0.5 of one marginal trial, and the bar's level is the ladder's sum.
That is what "the search size sets the bar" means. The claim holds. INFERRED.

Both are true, and both were stated with a denominator that hid something:

- The brief's `+0.0054` per trial is the average across the 3-to-25 ladder at the recorded variance,
  not the marginal cost of one more trial, which is +0.001708 at that variance and +0.001023 at the
  corpus's own. INFERRED.
- The `+0.30` moments term quoted in the skill and in W3 belongs to V1's construction at n=26
  (0.5316324914560677 measured against 0.2315781317411597 normal), not to this book, where the term
  is +0.035198 at the recorded variance. FETCHED, `V1.json` via W3 section 3. Quoting the two books'
  figures in one breath attributes a property of one construction to the other.
- In neither regime is the moments term the largest part of the bar in aggregate. The ladder from 3
  to 25 contributes 0.117798 at the recorded variance against a moments term of 0.035198, and from 3
  to 26 contributes 0.071617 at the corpus's own against 0.000507. The moments term dominates the
  margin and not the level. INFERRED.

### 3c. Correction: the brief's ladder sits on the defective nuisance

C1 found this and I reproduced it. The ladder `0.1069 / 0.1619 / 0.1945 / 0.2247` reproduces
exactly at trial-Sharpe variance 0.010562869681059992, the value W2 recorded as defective and which
the turnover-read defect had inflated by 2.781369321221395. It does not reproduce at the variance
the repaired corpus measures, 0.0037977227980718047, where the same rungs are
0.07180725827933554 / 0.10474140716816796 / 0.1242710004950506 / 0.142400765460034. FETCHED,
`C1.json :: bar.the_correction` and `C1.json :: bar.ladder_at_the_corpus_own_variance`; I recomputed
both ladders with the deflator and got the same numbers. MEASURED here.

So the artefact-free bar the brief quotes, 0.2247 at 25 trials, is computed at a nuisance the
programme has since corrected. At the corrected nuisance it is 0.142400765460034 at 25 trials and
0.14342437311945477 at 26.

### 3d. Which bar binds now

The search size sets the level of the artefact-free bar: the moments contribute 0.000507 against a
ladder of 0.071617, so at 26 trials the bar is what the family's breadth makes it. INFERRED from
section 3a.

The charge sets the candidate's shortfall, not the search: at zero cost its Sharpe is
0.21273620762236492, above the gate-convention bar, and at the measured 22.185 bps it is
0.12963059890332906, below it. FETCHED for the Sharpes, INFERRED for the reading.

The units convention decides whether either of those numbers is the bar the statistic defines, and
under the documented convention the candidate is further from clearing rather than nearer. The
candidate fails under all three pairings, so the disposition does not depend on which one is right.
INFERRED.

---

## 4. The honest paragraph

Nothing in this wave is closer to an alpha, and the arithmetic says why in one line: the repair
moved the book's own Sharpe down by more than it moved the bar.

The raw kurtosis fell from 607.4504118791879 to 7.357648027361522 and the moments term from
0.012610 to 0.000507. The bar at the candidate's own `n_trials` fell from 0.15629230347227885 (the
same book, artefact in, at 26 trials) to 0.14393141383168861. The Sharpe fell from
0.19312265646915852 to 0.12963059890332906, a drop of 0.06349205756582946 against the bar's drop of
0.012360889640590234, a ratio of 5.136528147402641. So the reading went from 1.24 times its bar to
0.90 times it. The one session was holding the book up, not the bar.

What the candidate reached is a book that is positive over the full window (0.37490203622891993),
clears cash, loses to buy-and-hold by an information ratio of -0.9261864575113763, carries a
drawdown of 0.7975751471029149, and loses money in the second half
(-0.02198361040228547). It fails the condition its predecessor failed on,
`deflated_sharpe_ge_0.97`, at Phi(z) 0.7008927151713181 as the gate reads it and 0.5135852604197528
under the units the statistic documents. The controls were run on its own panel and did not
falsify it, which is a fact about the engine and not about the rule's edge.

The finding that matters most is not about this candidate. The programme's deflated Sharpe has been
fed an annualized Sharpe with a session count as its sample length, which is a units mismatch
against the statistic's own documentation, and the one reading in this programme that passed the
gate passes only because of it. That is an engine defect, and it is the larger of the two in its
effect on the gate: the units mismatch takes the one passing reading's Phi from 0.9995192509072118
to 0.6777939676688332, below the 0.97 threshold, where the corpus repair moves the candidate's
Sharpe by 0.06349205756582946. It invalidates the pass rather than the fail. It also means the bar
figures this
programme has been quoting, including the 0.2598 that section 3 of the last verdict built its
structural claim on, are computed inside the defective convention, and the structural claim about
what sets the bar changes sign under the documented one: with the artefact in, kurtosis 607 lowers
the bar by 0.033736 rather than raising it, because the fat-tailed standard error widens. MEASURED
here. That claim should not be carried forward as a property of the book.

Removing the artefact removed a reason the reading could not be trusted. It did not supply an edge,
and the case did not get better when the defect went: the Sharpe fell 5.1 times as far as the bar
did, and the ratio to the bar fell from 1.24 to 0.90. Fixing the units does not supply one either.
The 14 bots stay WITHHELD.

What would change the answer, stated as a lever rather than a hope: a construction with a higher raw
Sharpe, since the charge is what the candidate loses to and the zero-cost Sharpe is above the bar,
or an execution cost below roughly 5 bps. Neither is available now, and the negative held-out half
at every cost in the sweep means a cheaper charge alone would not change the out-of-sample sign.

---

## 5. Not measured, not done, and the gate

**NOT MEASURED.** A trial-Sharpe variance for the repaired family produced by a second method. C1
carries 0.0037977227980718047 and C2's panel B carries the same value, both derived from the
12-variant family on the repaired corpus, so this unit re-used it rather than re-deriving it. I
confirmed it is the value behind both Phi readings by reproducing C2's 0.7337950534801172 and
0.1429027642872433 exactly at 25 trials and C1's 0.7008927151713181 and 0.14393141383168861 at 26.
A walk-forward efficiency for the candidate; C1 does not report one.
A PBO for the candidate alone, which is undefined for one rule. Any other record's turnover read.
Any fleet bot re-run. Any MQL5 compile. Any live or paper trading. Each is an absence with a stated
cause, not a zero.

**NOT DONE, listed rather than implied.** The cost sweep has three levels, so the crossing is
bracketed between 5 and 22.185 bps and not located. The candidate's matched-units bar is computed by
converting the trial variance by 252, the same conversion that reproduced C2's matched-units Phi
exactly; it is a conversion, not a re-measurement of the family in per-session units. The two
consistent pairings of the deflated Sharpe disagree, and this document reports that rather than
resolving it. The gate has not been changed and the call sites have not been repaired; that is S2's
code and not this unit's path.

**Contamination.** Every window in this programme has been read by earlier waves. C1 discloses it,
and the protocol is a discipline (constants frozen before the evaluation) rather than a claim of
uncontaminated out-of-sample data.

**The canonical gate.** `env -u PYTHONPATH /usr/bin/python3 -m pytest` was run twice. The final run,
with this document in the tree, returned **3129 passed, 11 skipped, 1 xfailed, 0 failed in 368.83s**.
The run before it returned 3118 passed, the difference being tests the sibling units landed in
between. The brief's 3050 is stale. FETCHED, the command above, run in the background and read from
its output. The records under `out/` were read and not written during either run: `out/wave_shape/S2.json`
held sha256 `a5135f2261593942eca90f8183fc2d2919a3e7683ef1d82e2fc5a6c4b38eb8c4` before and after, and
`S2_SUPERSEDED.json` held `d5e2717eb4e1384be91f52b1f8b6d81b9e878ed06212644c2a52b1fa4ecc106a`. C1 and
C2 were rewritten by their own generators at 03:17, 03:19 and 03:26, outside both runs; the suite
wrote neither. FETCHED, hashes taken either side.

**Disk.** 2349060 KB available on `/System/Volumes/Data` at the time of writing. FETCHED,
`df -k`.

---

## 6. Labels, reproduce, and what this document does not say

**MEASURED here:** both bar ladders at both variances; the moments terms; the breadth averages and
marginals; the per-session bars and the matched-units Phi for the primary and the candidate; the
ratio of the Sharpe drop to the bar drop; and the sign of the moments term under the documented
units. Every one uses `mql5bots.loop.deflator`, the module the gate itself calls, on inputs named in
the tables.

**INFERRED:** every ratio, factor, percentage and per-trial figure, each a division of FETCHED or
MEASURED values. The reading of the control gap in section 2a. The statement that the moments term
dominates the margin and not the level. The reading that the charge rather than the search sets the
candidate's shortfall.

**UNVERIFIED:** nothing in this document. The one item that would be UNVERIFIED if stated is
whether a control on the repaired corpus would pass or fail, and it is stated as NOT MEASURED
instead.

**Reproduce.**

```bash
env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -m mql5bots.shape.spliced_book   # rewrites C1.json
env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -m mql5bots.shape.controls       # rewrites C2.json
env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_spliced_book.py tests/test_controls.py -ra
env -u PYTHONPATH /usr/bin/python3 -m pytest
```

Both module entry points regenerate their own record, so read the record before running one. The
bar arithmetic in section 3 is reproduced with `mql5bots.loop.deflator.deflation_bar` and
`deflated_sharpe_probability` at the nuisances named in each row, and the shadow record
`out/wave_control/C3.json` carries every input of every bar this unit computed.

**What this document does not say.** It does not say the rule has no edge. It says the candidate
did not clear the bar it faced, under any of the three pairings of the statistic, and that the one
pass in the wave does not survive the units the statistic documents. It does not revise any sibling
record, and it does not re-measure the candidate. It does not claim the corpus is clean: one splice
was repaired, eight flagged moves were left in place with the reason recorded, and the true
pre-splice price of HUBB was never independently sourced.

This document was generated by AI agents. All claims should be verified before external use.
