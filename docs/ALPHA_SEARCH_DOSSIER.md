# ALPHA_SEARCH_DOSSIER

**Unit D2, WAVE_DEMO_FINAL.** A research record of three measured findings, with the gate evidence
attached. This is not a marketing document and it is not a proposal: it reports what was measured,
including the failures, and names the record each number came from.

**The correction this record carries, stated first.** The instruction was to demonstrate how the
losing bots were turned into alpha winners. **They were not, and this record says so.** The
yield-curve candidate was run through the wave's own gate on a held-out window and the gate returned
**no**; the six FX bots were re-measured at the programme's own cost model and **none survives it**.
No bot was promoted, no re-spec was run, and the fleet's **14 bots remain WITHHELD** — the withheld
verdict was not touched by either source unit.

---

## 0. How to read this record

**Provenance tag on every claim.** Each number below carries one of three tags. A number without a
tag is a defect in this document, not a claim.

| tag | meaning |
|---|---|
| `FETCHED` | read directly from a named record or source file, unmodified |
| `INFERRED` | arithmetic performed on `FETCHED` values; the operands are named |
| `UNVERIFIED` | could not be confirmed from a record; the reason is stated |

**Sources.** `out/wave_alpha/A1.json` (the yield-curve gate measurement),
`out/wave_alpha/A2.json` (the true-cost re-test), `out/wave_alpha/data/alfred_vintage_evidence.json`
(the look-ahead vintages), `src/mql5bots/alpha/yield_curve_regime.py`,
`tests/test_yield_curve_regime.py`, `out/wave_alpha/measure_a1.py`, `tools/true_cost_retest.py`,
`harness/fix_contract.py`, `docs/TRUE_COST_RETEST.md`.

**`None` means NOT MEASURED, never `0`.** A missing year is MISSING. An empty book is not a P&L of
zero. This convention is pinned by `tests/test_yield_curve_regime.py` and by the A2 record, and it is
honoured throughout this document. `FETCHED` (`out/wave_alpha/A2.json`, key `not_measured_rule`;
`src/mql5bots/alpha/yield_curve_regime.py`, `curve_state`).

**One phrase is deliberately absent.** Every fleet backtest in this programme was run MT5
**Model=1 (1-minute OHLC, bar-modelled)**. This record says so and never uses the incorrect
tick-by-tick phrasing; the guard `tests/test_feed_model_fact.py` enforces that on every document in
`docs/`. `FETCHED` (`docs/FEED_MODEL_CORRECTION.md`; `tests/test_feed_model_fact.py`).

---

## 1. The gate, the pre-registration, and the search statistics — read these first

### 1.1 The candidate

The yield-curve macro regime: FRED `T10Y2Y` (10Y minus 2Y constant-maturity Treasury yield) used as a
**risk dial**, not a timing switch and never a short. `T10Y2Y < 0` is `inverted`; `>= 0` is `normal`;
a missing print (`"."`) is **NOT MEASURED** (`None`), never `0.0`. A **sustained inversion** is
`>= 20` consecutive **printed** sessions with `T10Y2Y < 0`; a `normal` print resets the run and a
holiday gap carries it. `regime` is `risk_off` iff a sustained inversion, else `risk_on`. Target
exposure is `0.0` in `risk_off` and `1.0` in `risk_on` (the pre-registered primary), executed with a
**1-session lag** and starting flat. `FETCHED` (`out/wave_alpha/A1.json`, `signal_definition`,
`decision_semantics`; `src/mql5bots/alpha/yield_curve_regime.py`).

The signal is **transcribed from the repo's own research, not invented and not fitted here**
(`macro-data/REGIME_LAYER.md`). The transcription is checked against the documented episode: the
`2022-07-06 -> 2024-08-27` inversion runs **exactly 537 sessions** under this rule; a reset-on-gap
reading yields only 69 and does not reproduce the documented signal. `FETCHED`
(`out/wave_alpha/A1.json`; `tests/test_yield_curve_regime.py::test_the_documented_episode_session_count_is_reproduced`).

### 1.2 The gate: four conditions, and the one that failed

The gate is: **positive net at the MEASURED cost; positive information ratio against buy-and-hold on
the IDENTICAL window; deflated Sharpe `Phi(z) >= 0.97`; PBO `< 0.5`.** Window: **HELD-OUT TEST
2005-01-01 .. 2026-10-16, n = 5438 sessions.** `FETCHED` (`out/wave_alpha/A1.json`,
`gate_evidence`; `out/wave_alpha/measure_a1.py`, `run()`).

| # | condition | measured | pass? | source |
|---|---|---|---|---|
| 1 | positive net at the measured cost | `net_total_return` = **+6.8826** (+688.26 %) | **PASS** | `FETCHED` A1.json |
| 2 | positive information ratio vs buy-and-hold, same window | IR = **-0.3540** | **FAIL** | `FETCHED` A1.json |
| 3 | deflated Sharpe `Phi(z) >= 0.97` | `Phi(z)` = **1.0** | **PASS** | `FETCHED` A1.json |
| 4 | PBO `< 0.5` | PBO = **0.0** | **PASS** | `FETCHED` A1.json |

**`gate_passed` = false.** Three of four conditions pass; the failure is exactly one condition, and it
is the one that decides whether the strategy is worth running instead of simply holding the
instrument. `FETCHED` (`out/wave_alpha/A1.json`, `gate_evidence.gate_passed`,
`gate_evidence.checks`).

The derived verdict from `harness/fix_contract.py` is **`improved-not-passing`** — the net is
positive, so the candidate is not "still-losing", but the gate did not pass. `FETCHED`
(`out/wave_alpha/A1.json`, `gate_evidence.fix_contract_verdict`). `INFERRED`: had the gate passed,
the contract's opt-in `require_beating_alternative=True` path would have returned
`loses-to-alternative`, because the candidate's test net (+6.8826) is below the alternative's
(+11.5796) on the same window and axis — the branch is not reached because the gate already failed
(`harness/fix_contract.py`, `verdict()`; `out/wave_alpha/measure_a1.py` calls it with the flag on).

### 1.3 The pre-registration

Pre-registration is **structural, not a promise**. `harness/fix_contract.py` is a frozen contract: a
rule must be frozen before the test window is read (`test_result()` raises `NotPreRegistered`
otherwise), a test window that overlaps the development window is refused at construction
(`WindowOverlap`), a rule cannot be re-written (`AlreadyPreRegistered`), and `verdict()` is
**derived** from the measurements so a failed out-of-sample result cannot be reported as a win.
`FETCHED` (`harness/fix_contract.py`).

What was declared **before** the run, from `out/wave_alpha/A1.json` `pre_registration` and pinned as
constants asserted by `tests/test_yield_curve_regime.py`:

| declared | value |
|---|---|
| primary rule | `threshold_sessions` = 20, `scale` = 0.0, `direction` = `dial` |
| trial family size | **8** |
| thresholds swept | 10, 20, 30 |
| scales swept | 0.0, 0.5 |
| DEV window | 1976-06-01 .. 2004-12-31 |
| TEST window | 2005-01-01 .. 2026-10-16 |
| measured cost | 22.185 bps |

`FETCHED` (`out/wave_alpha/A1.json`, `pre_registration`;
`src/mql5bots/alpha/yield_curve_regime.py`, `PRIMARY_THRESHOLD` / `PRIMARY_SCALE` /
`PRIMARY_DIRECTION` / `TRIAL_THRESHOLDS` / `TRIAL_SCALES` / `DEV_WINDOW` / `TEST_WINDOW` /
`MEASURED_COST_BPS`). The record states: *"the rule, the family, the windows and the cost are pinned
constants asserted by tests/test_yield_curve_regime.py; nothing was re-specified after the result was
seen."* `FETCHED` (`out/wave_alpha/A1.json`).

### 1.4 The trial family, and `n_trials`

The declared family is eight trials, in declared order: `primary`, `dial_k10_s00`, `dial_k10_s50`,
`dial_k20_s50`, `dial_k30_s00`, `dial_k30_s50`, `buyhold`, `flipped_k20_s0`. Six dial readings (the
`3 x 2` threshold/scale grid, with the primary removed because it duplicates `dial_k20_s00`), the
buy-and-hold alternative, and the refuted sign-flipped reading. `FETCHED` (`out/wave_alpha/A1.json`,
`pre_registration.trial_family`; `src/mql5bots/alpha/yield_curve_regime.py`, `trial_family()`).

**`n_trials` = 8.0.** It is the **declared family size**, not a convenience — declaring the breadth
up front is what makes the deflated-Sharpe correction honest, because the benchmark a selected Sharpe
must beat grows with the number of trials. `FETCHED` (`out/wave_alpha/A1.json`,
`deflated_sharpe_inputs.n_trials`; `out/wave_alpha/measure_a1.py`, `n_trials = float(len(family))`).

### 1.5 Deflated Sharpe and PBO — the exact figures, and what each means

**Deflated Sharpe ratio (Bailey & Lopez de Prado).** Reported as `Phi(z)`, the probability that the
observed Sharpe is **not** an artifact of the declared search breadth. It adjusts the benchmark
Sharpe upward for the number of trials (`n_trials`), the non-normality of the return distribution
(`skew`, raw `kurtosis`), and the sample length. `Phi(z)` = **1.0** — at the ceiling of the
probability range — with inputs `n_trials` = 8.0, `trial_sharpe_variance` = 0.009900264662162655
(over the family's TEST-window annualized Sharpes), `sample_length` = 5438.0, `skew` =
-0.2729400310846381, `raw_kurtosis` = 12.25936299080604. `FETCHED` (`out/wave_alpha/A1.json`,
`deflated_sharpe_phi_z`, `deflated_sharpe_inputs`). **What it means:** conditional on the eight-trial
family and this return distribution, the candidate's **own** annualized Sharpe (0.5692) clears the
multiplicity-adjusted benchmark. It is a statement about the strategy's own Sharpe. `INFERRED`
(reading of the statistic; `src/mql5bots/alpha/yield_curve_regime.py`,
`deflated_sharpe_probability` delegates to `signalterm`).

**PBO — probability of backtest overfitting (CSCV, Bailey et al. 2014).** The probability that the
trial selected as best in-sample underperforms the median out-of-sample across combinatorial splits.
PBO = **0.0**, computed over the trial matrix on the TEST window. `FETCHED` (`out/wave_alpha/A1.json`,
`pbo`; `out/wave_alpha/measure_a1.py`, `probability_of_backtest_overfitting([t["_net_series"] ...])`).
**What it means:** across the CSCV splits, the in-sample best member of the family did not flip to an
out-of-sample loser. The selection among these eight trials is not overfit. `INFERRED` (reading of
the statistic).

**Both of the statistical conditions pass, and the gate still fails.** Deflated Sharpe `1.0` and PBO
`0.0` say the strategy's own Sharpe is not a selection artifact. Neither statistic tests the
**active return against buy-and-hold**, which is the gate's remaining condition and the one that
failed (IR -0.354). That combination — a defensible standalone Sharpe with a negative information
ratio — is the subject of finding F1.

---

## 2. F1 — ALPHA DECAY, MEASURED

### 2.1 The three windows

The same pre-registered rule, scored on DEV, on the held-out TEST window, and over the full window.
Cost is the measured **22.185 bps charged per unit of exposure change**. `FETCHED`
(`out/wave_alpha/A1.json`; `out/wave_alpha/measure_a1.py`).

| window | sessions | net total return | buy-and-hold | information ratio | annualized Sharpe | switches | cost drag |
|---|---:|---:|---:|---:|---:|---:|---:|
| **DEV** 1976-06-01 .. 2004-12-31 | 7134 | **+44.0751** | +23.7744 | **+0.1672** | 0.8435 | 15 | 0.0332775 |
| **TEST** 2005-01-01 .. 2026-10-16 | 5438 | **+6.8826** | +11.5796 | **-0.3540** | 0.5692 | 6 | 0.013311 |
| **full** 1976-06-01 .. 2026-10-16 | 12572 | +354.3092 | +310.6521 | **-0.0125** | 0.7136 | 21 | 0.0465885 |

`FETCHED` (`out/wave_alpha/A1.json`, `dev_result`, `held_out_result`, `full_window_context`). The
full-window row is marked **DESCRIPTIVE ONLY — not the gate, and not a re-registration** in its own
record. `FETCHED` (`out/wave_alpha/A1.json`, `full_window_context.note`).

**In percentage points.** DEV: the dial beat holding by **+203.01 pp** `INFERRED` ((44.0751 −
23.7744) × 100). TEST: the dial **lost by -469.70 pp** `FETCHED` (`out/wave_alpha/A1.json`,
`alternative_gap_pp` = -469.6999930744544). Full window: +43.66 pp `INFERRED` ((354.3092 − 310.6521)
× 100).

**The finding, stated plainly.** A rule that beat buy-and-hold over a 28-year development window
(**IR +0.167**) lost to buy-and-hold over the following 21.6-year held-out window (**IR -0.354**),
and over the full 50 years its information ratio is **-0.012** — a tie. The full-window total return
is marginally ahead of holding (+43.66 pp over fifty years) while the information ratio is
indistinguishable from zero, i.e. no active return per unit of tracking error. That is **alpha decay
measured on the only signal in this programme whose input is a documented macro relationship rather
than a price pattern**: the signal worked and stopped. `FETCHED` for the three IRs and the three nets;
`INFERRED` for the reading.

### 2.2 The whole family decays, not just the primary

A decay that appeared only in the pre-registered primary would look like a parameter choice. It does
not. **Every dial variant beat holding on DEV and every dial variant lost to holding on TEST.**
`FETCHED` (`out/wave_alpha/A1.json`, `trial_family_results_dev`, `trial_family_results_test`).

| trial | DEV net | DEV IR | TEST net | TEST IR |
|---|---:|---:|---:|---:|
| `primary` | 44.0751 | **+0.1672** | 6.8826 | **-0.3540** |
| `dial_k10_s00` | 35.4575 | +0.0880 | 5.8284 | -0.4390 |
| `dial_k10_s50` | 30.0854 | +0.0872 | 8.3914 | -0.4390 |
| `dial_k20_s50` | 33.5317 | +0.1664 | 9.0812 | -0.3540 |
| `dial_k30_s00` | 40.1940 | +0.1389 | 7.5045 | -0.3062 |
| `dial_k30_s50` | 31.9724 | +0.1381 | 9.4670 | -0.3062 |
| `buyhold` (family trial) | 23.7197 | -0.1879 | 11.5796 | NOT MEASURED |
| `flipped_k20_s0` (refuted) | -0.4847 | -0.8562 | 0.5540 | -0.5753 |

`FETCHED` (`out/wave_alpha/A1.json`). Two notes a reader will want:

- On **DEV every dial IR is positive** (+0.087 to +0.167); on **TEST every dial IR is negative**
  (-0.306 to -0.439). No dial parameter escapes the decay. `FETCHED` + `INFERRED` (reading of the
  table).
- The family's `buyhold` trial is fully invested under the same 1-session lag, so on DEV it carries
  **one entry switch** (`cost_drag` 0.0022185) and its net is 23.7197 against the alternative's
  23.7744 — hence a non-null DEV IR of -0.1879. On TEST it carries **zero** switches and equals the
  alternative exactly, so its IR is **NOT MEASURED** (null), not zero. `FETCHED`
  (`out/wave_alpha/A1.json`; `src/mql5bots/alpha/yield_curve_regime.py`, `buyhold_returns`).
- The best TEST-window dial net is `dial_k30_s50` at **9.4670**, still **-211.26 pp** below holding
  `INFERRED` ((9.4670 − 11.5796) × 100).
- The refuted sign-flipped reading (`flipped_k20_s0`, long only during the inversion) **loses in both
  windows** (DEV net -0.4847, IR -0.8562; TEST net 0.5540, IR -0.5753). The record is explicit that
  treating the signal as a short signal is the documented way traders were "run over"; the reading
  exists only so it can be measured and reported. `FETCHED` (`out/wave_alpha/A1.json`;
  `src/mql5bots/alpha/yield_curve_regime.py`, module docstring).

### 2.3 CPCV and purged K-fold: the strategy's own Sharpe is fine

Two independent resampling validations were run on the primary held-out series. Both are wired to
`signalterm`'s own validated modules (thin delegating wrappers), not re-implemented here. `FETCHED`
(`out/wave_alpha/A1.json`, `robustness`; `src/mql5bots/alpha/yield_curve_regime.py`; A1's
`wired_not_rebuilt` list).

| validation | configuration | n | mean Sharpe | min | max | fraction positive |
|---|---|---:|---:|---:|---:|---:|
| **CPCV** (combinatorial purged CV) | 10 groups, 2 test groups, purge=5, embargo=5 | 45 paths | 0.6361 | -0.2026 | 1.3237 | **0.9333 (93 %)** |
| **purged K-fold** | 10 splits, horizon=20, embargo=5 | 10 folds | 0.6686 | -0.3118 | 1.3914 | **0.9000 (90 %)** |

`FETCHED` (`out/wave_alpha/A1.json`, `cpcv_on_primary_held_out.path_sharpe_distribution`,
`purged_kfold_on_primary_held_out.fold_sharpe_distribution`).

**What that combination means, and what it does not.** 93 % of purged CPCV paths and 90 % of purged
K-fold folds have a **positive Sharpe**: the strategy's own return series is not a few-lucky-paths
artifact, and the purge and embargo have removed the overlap leakage that would otherwise inflate it.
Both statistics measure the strategy's **own Sharpe** — they say nothing about the **active return
against holding**, which is the gate's bar. So the record holds two facts at once: a standalone
return stream with a defensible Sharpe, and a **negative information ratio against buy-and-hold**
(-0.354 on the identical window). `FETCHED` for the distributions; `INFERRED` for the reading. A1
states it in one line: *"93.3 % of purged paths have a positive Sharpe, but that is a statement about
the strategy's own Sharpe, NOT about beating buy-and-hold — which is what the gate requires and what
fails."* `FETCHED` (`out/wave_alpha/A1.json`, `cpcv_on_primary_held_out.reading`).

**Why a series can have both.** The dial sits in cash for **13.47 %** of sessions (11 `risk_off`
episodes over the full window; mean 153.9 sessions, median 104, max 517). Damping exposure damps the
return and the drawdown together, so on a rising instrument a de-risking overlay can have a
respectable standalone Sharpe while its excess over simply holding is negative. `FETCHED`
(`out/wave_alpha/A1.json`, `retail_scale_statement.holding_period`); `INFERRED` (the mechanism).

### 2.4 The drawdown comparison, and why it is not an improvement

| window | dial max drawdown | buy-and-hold max drawdown | difference |
|---|---:|---:|---:|
| DEV 1976-2004 | **-61.03 %** | **-77.93 %** | 16.90 pp shallower |
| full 1976-2026 | **-61.03 %** | **-77.93 %** | 16.90 pp shallower |
| **TEST 2005-2026 (held out)** | **-55.63 %** | **-55.63 %** | **0.00 pp** |

`FETCHED` for the six drawdowns (`out/wave_alpha/A1.json`: `dev_result.max_drawdown` =
-0.6103352394942552, `dev_result.buyhold_max_drawdown` = -0.7793238548355785,
`full_window_context` carries the same pair, `held_out_result.max_drawdown` =
-0.5562830521279276, `held_out_result.buyhold_max_drawdown` = -0.5562830521279284). `INFERRED` for
the 16.90 pp differences.

**Why a drawdown improvement that gives up more return is not an improvement.** The gate's bar is
the **information ratio**, not the drawdown: an overlay is only worth running if its risk-adjusted
active return is not worse than the alternative it replaces. Here the active return is negative
(IR -0.354 on TEST), so the overlay paid return for its risk reduction. On the held-out window it is
sharper than that: the dial gave up **469.70 pp** of return and reduced the worst drawdown by
**nothing** (-55.63 % for both series, identical to eight decimals). On DEV and over the full window
the drawdown was genuinely shallower (-61.03 % vs -77.93 %), but the same rule did not hold that
property out of sample. A shallower drawdown bought with a negative information ratio is a
reallocation of risk, not an improvement in it. `INFERRED` (reading, from the `FETCHED` numbers
above).

### 2.5 Robustness: the failure is not the equity instrument

The dial was also scored on a **secondary instrument**: a daily total-return proxy for a 10Y par bond
(`carry − 8.0 × dyield`, from FRED `DGS10`; duration 8.0 is a documented convention, not a fitted
parameter). It **loses to buy-and-hold on that instrument too** — held-out IR **-0.0628**, DEV IR
**-0.1548**. `FETCHED` (`out/wave_alpha/A1.json`, `robustness.secondary_instrument_10y_duration`).

| instrument | DEV IR | TEST IR |
|---|---:|---:|
| NASDAQCOM (equity index, the primary axis) | +0.1672 | -0.3540 |
| 10Y par-bond total-return proxy | -0.1548 | -0.0628 |

`FETCHED` (`out/wave_alpha/A1.json`). On the equity index the dial beat holding in DEV and lost in
TEST; on the bond proxy it lost in both windows. Either way the candidate does not beat holding, so
the failure is not an artifact of the instrument it was first measured on. `INFERRED` (reading).

### 2.6 Cost and turnover: not what fails this candidate

The cost objection to a macro dial is refuted by measurement, and reporting that is part of reporting
the failure honestly: this candidate does **not** fail because it trades too much.

| measure | value |
|---|---:|
| switches on the held-out window | 6 |
| held-out window length | 21.58 years |
| switches per year | **0.278** |
| total cost drag on the held-out window | 0.013311 |
| cost drag per year | **0.000617 (0.0617 % per year)** |

`FETCHED` (`out/wave_alpha/A1.json`, `retail_scale_statement.turnover`,
`retail_scale_statement.cost_survival.cost_drag_per_year` = 0.000617,
`held_out_result.cost_drag` = 0.013311). `INFERRED`: switches per year = 6 / 21.58 = 0.278; one
position change roughly every 3.6 years = 21.58 / 6.

**Reading:** the measured **22.185 bps** cost — 4.44x the 5 bps the fleet's backtests assumed — is
**negligible** for this signal at **0.0617 % per year**. The brief's cost hypothesis is confirmed and
is **not** what fails this candidate. What fails is the information ratio against holding. The record
draws the distinction itself: this is not a signal that works only at institutional cost — it does
not work at **any** cost, because its problem is the information ratio, not the execution.
`FETCHED` (`out/wave_alpha/A1.json`, `retail_scale_statement.cost_survival.reading`,
`retail_scale_statement.institutional_vs_retail`).

### 2.7 What F1 is not

No EA was built. `mql5/Apex_YieldCurve.mq5` was **not written**: the gate did not pass and a failed
candidate is a legitimate outcome while building the EA anyway is not. `FETCHED`
(`out/wave_alpha/A1.json`, `mql5_ea.built` = false).

---

## 3. F2 — THE TRUE-COST ANSWER

### 3.1 The model, and the number nobody had computed

Every fleet backtest in this programme was swept at a **flat 5 bps** cost. The programme's measured
cost model returns a **mean of 22.185 bps of traded notional per position change** — a round trip is
**two** position changes, so a round trip charges **44.37 bps**. The measured mean is **4.437x** the
flat assumption. `FETCHED` (`out/wave_alpha/A2.json`, `cost_model`: `measured_mean_bps_per_change`
= 22.185, `published_flat_bps` = 5.0, `optimism_ratio` = 4.437, `round_trip` = "TWO position changes
-> 2 * c bps"; `tools/true_cost_retest.py`).

Model: `dccsignals.costs_impl.SpreadImpactModel` at $1M notional (WAVE_ENHANCE E6). The overlay is
applied to the bot's measured net over the **full served horizon** from `out/wave_30y/Y1.json`; the
tester's own spread is **already in those fills**, so this is an **ADDITIONAL stress**, never a claim
that the tester charged nothing. `FETCHED` (`out/wave_alpha/A2.json`, `cost_model`).

### 3.2 The six FX bots at the measured cost

Net in USD, over the full served horizon, at 5 bps (the published convention) and at 22.185 bps (the
measured mean). IR is annual-frequency: `IR_own` is mean/sd of the bot's annual returns, `IR_vs_bh`
is mean/sd of the active returns against buy-and-hold of the bot's own symbol on the same date axis
and window. `FETCHED` (`out/wave_alpha/A2.json`, `per_bot`; `docs/TRUE_COST_RETEST.md` §2).

| bot | symbol | TF | yrs | gross USD | trades | net @5 bps | **net @22.185 bps** | IR_own @5 | IR_own @22.185 | IR_vs_bh @5 | IR_vs_bh @22.185 |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Apex_FadeExtreme | EURUSD | H1 | 28 | -14,235.04 | 11,721 | -106,439.46 | **-423,346.05** | -4.82 | -6.80 | -2.77 | -6.18 |
| Apex_GoldTrend | XAUUSD | H4 | 23 | +2,011.35 | 2,767 | -18,849.27 | **-90,547.22** | -1.08 | -5.25 | -1.47 | -2.96 |
| Apex_VolExpansion | GBPJPY | H1 | 28 | +1,418.37 | 433 | -1,895.90 | **-13,287.04** | -0.06 | -0.34 | -0.10 | -0.29 |
| Apex_SessionBreak | EURUSD | H1 | 28 | -6,204.83 | 5,922 | -53,638.98 | **-216,670.17** | -7.26 | -13.92 | -1.96 | -7.65 |
| Apex_ExecutionAC | EURUSD | H1 | 28 | +1,459.98 | 3,386 | -6,617.66 | **-34,380.52** | -0.22 | -0.72 | -1.19 | -1.41 |
| Apex_QuoteLadder | EURUSD | H1 | 28 | NOT MEASURED | 0 | NOT MEASURED | **NOT MEASURED** | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED |

`FETCHED` (`out/wave_alpha/A2.json`, `per_bot`; `docs/TRUE_COST_RETEST.md` §2).

**Buy-and-hold over the same windows:** EURUSD **-4.61 %** (1999-2026), GBPJPY **+12.98 %**, XAUUSD
**+291.06 %** (2004-2026). Four of the five costed bots were already behind their own buy-and-hold at
**zero** cost (only ExecutionAC was ahead, IR +0.19); the overlay turns all five negative in absolute
terms. `FETCHED` (`out/wave_alpha/A2.json`, `per_bot.*.buyhold_total_return`;
`docs/TRUE_COST_RETEST.md` §2).

**Cost lowers the net AND worsens the information ratio at every level.** No bot's net rises while
its IR falls, at any cost level. The gate's rule is therefore not even reached: nothing improved.
`FETCHED` (`out/wave_alpha/A2.json`, `per_bot.*.ir_own` / `ir_vs_buyhold` at 0.0 / 5.0 / 22.185;
`docs/TRUE_COST_RETEST.md` §2).

### 3.3 The required turnover — the useful output

`REQ_RT` = the maximum affordable round-trip count at the given cost. `CUT` = the reduction from the
bot's actual round-trip count required to reach it. The gross edge per round trip is
`gross / turnover_notional × 10 000`; a bot survives cost `c` iff that edge `>= 2 × c`. When the
gross is not positive, `N* <= 0` — **no viable turnover exists** — and that is reported as a result,
not a number. `FETCHED` (`out/wave_alpha/A2.json`, `per_bot`;
`tools/true_cost_retest.py`; `docs/TRUE_COST_RETEST.md` §3).

| bot | trades (actual) | gross edge bps/round trip | REQ_RT @5 | CUT @5 | **REQ_RT @22.185** | **CUT @22.185** | viable? |
|---|---:|---:|---:|---:|---:|---:|:--:|
| Apex_FadeExtreme | 11,721 | **-1.5439** | none | none | **none** | **none** | **NO** |
| Apex_GoldTrend | 2,767 | +0.9642 | 266.79 | 90.36 % | **60.13** | **97.83 %** | **NO** |
| Apex_VolExpansion | 433 | +4.2796 | 185.31 | 57.20 % | **41.76** | **90.35 %** | **NO** |
| Apex_SessionBreak | 5,922 | **-1.3081** | none | none | **none** | **none** | **NO** |
| Apex_ExecutionAC | 3,386 | +1.8074 | 612.00 | 81.93 % | **137.93** | **95.93 %** | **NO** |
| Apex_QuoteLadder | 0 | NOT MEASURED | NOT MEASURED | NOT MEASURED | **NOT MEASURED** | **NOT MEASURED** | **NO** |

`FETCHED` (`out/wave_alpha/A2.json`, `per_bot.*.gross_edge_bps_per_roundtrip`,
`required_roundtrips`, `required_turnover_reduction_pct`, `survives`).

Reading the table:

- **FadeExtreme and SessionBreak have a NEGATIVE gross edge per round trip (-1.54 and -1.31 bps).**
  No turnover, however small, makes them viable; `N*` is undefined. They lose money **before** the
  overlay, so there is no viable turnover to reach. `FETCHED` (`out/wave_alpha/A2.json`; `docs/TRUE_COST_RETEST.md` §3).
- **GoldTrend, VolExpansion and ExecutionAC** carry a small positive edge per round trip (+0.96,
  +4.28, +1.81 bps) against a measured **44.37 bps** per round trip. They would have to cut their
  round-trip counts by **97.83 %, 90.35 % and 95.93 %** respectively (to 60, 42 and 138 round trips
  over 23-28 years, roughly 1-6 trades a year) merely to break even. A bot that trades that little is
  not the bot that was backtested, and the reduction is itself a re-spec — which would have to be
  pre-registered through `harness/fix_contract.py` before it is run. **None is proposed here.**
  `FETCHED` + `INFERRED` (reading).
- The gross edges are so far below 44.37 bps that the exact turnover-notional convention does not
  change the sign: even a **ten-fold** smaller notional per trade would leave every costed net
  negative. `FETCHED` (`docs/TRUE_COST_RETEST.md` §3).

### 3.4 Both cost bases, same verdict

The recorded fleet nets may already be the 5 bps result (reading A) or the raw tester net (reading B,
the table above). Both are reported so neither is hidden. Under reading A only the **marginal
17.185 bps** is charged. `FETCHED` (`out/wave_alpha/A2.json`, `reading_A_y1_is_the_5bps_baseline`;
`docs/TRUE_COST_RETEST.md` §4).

| bot | net @22.185 (reading A) | IR_vs_bh @22.185 (A) | REQ_RT @22.185 (A) | viable? |
|---|---:|---:|---:|:--:|
| Apex_FadeExtreme | -331,141.63 | -5.76 | none | NO |
| Apex_GoldTrend | -69,686.60 | -2.58 | 77.62 | NO |
| Apex_VolExpansion | -9,972.77 | -0.24 | 53.92 | NO |
| Apex_SessionBreak | -169,236.02 | -6.20 | none | NO |
| Apex_ExecutionAC | -26,302.87 | -1.40 | 178.06 | NO |
| Apex_QuoteLadder | NOT MEASURED | NOT MEASURED | NOT MEASURED | NO |

`FETCHED` (`out/wave_alpha/A2.json`, `per_bot.*.reading_A_y1_is_the_5bps_baseline`;
`docs/TRUE_COST_RETEST.md` §4). **The verdict is identical under both bases**: no bot's costed net is
positive and no bot's IR against buy-and-hold is positive at the measured cost. `FETCHED`
(`out/wave_alpha/A2.json`, `verdict.survivors_at_measured_cost` = `[]`,
`verdict.survivors_under_reading_A` = `[]`).

### 3.5 QuoteLadder: NOT MEASURED, not zero

`Apex_QuoteLadder` opened **0 trades in all 28 measured years** on EURUSD. Its net is `None` — an
**EMPTY BOOK is not a P&L of zero** — and every costed figure for it is `None`. The record states the
cause is a measurement defect, not a strategy verdict: on EURUSD the quoted spread is **5,867 bps of
price**, so the touch test never fires (0 touches, 0 entries). `FETCHED` (`out/wave_alpha/A2.json`,
`per_bot.Apex_QuoteLadder.status`; `docs/TRUE_COST_RETEST.md` §1; the spread figure is in
`docs/WAVE_DEMO_FINAL_BRIEF.md`). `Apex_GoldTrend`'s 1999-2003 are **MISSING** (gold history begins
2004) and are excluded, never read as flat years. `FETCHED` (`out/wave_alpha/A2.json`,
`per_bot.Apex_GoldTrend.missing_years`).

### 3.6 F2 verdict

**NONE of the 6 FX bots survives at the measured 22.185 bps cost.** Every costed net is negative at
the measured cost under both cost bases; every bot's information ratio against buy-and-hold is
negative at the measured cost; two bots lose money before the overlay at all, so no viable turnover
exists for them; the three that carry a small positive gross edge would need a 90-98 % turnover cut
merely to break even. This unit **measures only**: no bot's logic was modified and no re-spec is run
or proposed. `FETCHED` (`out/wave_alpha/A2.json`, `verdict`;
`docs/TRUE_COST_RETEST.md` §5).

---

## 4. F3 — A LOOK-AHEAD-CONTROLLED MACRO METHODOLOGY

### 4.1 The problem

Every held FRED value is a **FINAL REVISED** number, so a backtest that reads today's CSV sees data
the live trader would not have had. That is look-ahead, and the disposition is controlled **by
measurement** rather than asserted away. `FETCHED`
(`src/mql5bots/alpha/yield_curve_regime.py`, module docstring; `out/wave_alpha/A1.json`,
`fred_look_ahead_disposition`).

### 4.2 ALFRED vintages, observation by observation

Method: `alfred.stlouisfed.org/graph/alfredgraph.csv?id=<series>&vintage_date=<date>`, compared
observation-by-observation against the final FRED series. `FETCHED` (`out/wave_alpha/A1.json`,
`fred_look_ahead_disposition.method`; raw evidence
`out/wave_alpha/data/alfred_vintage_evidence.json`).

**The signal input `T10Y2Y` is not revised over the archived vintage span:**

| vintage | common observations | differences |
|---|---:|---:|
| 2020-01-01 | **10,892** | **0** |
| 2025-01-01 | **12,143** | **0** |

`FETCHED` (`out/wave_alpha/data/alfred_vintage_evidence.json`, `T10Y2Y.vintages`;
`out/wave_alpha/A1.json`, `fred_look_ahead_disposition.signal_input_T10Y2Y`).

**Neighbouring series bound what a correction could do.** Where a correction does occur it is
**2 bps**:

| series | differences | max abs diff | example date |
|---|---:|---:|---|
| DGS10 | 1 | 0.02 | 1991-01-29 |
| DGS2 | 2 | 0.02 | 1990-11-21, 1995-11-29 |
| T10Y3M | 0 | 0.0 | — |

`FETCHED` (`out/wave_alpha/data/alfred_vintage_evidence.json`;
`out/wave_alpha/A1.json`, `fred_look_ahead_disposition.neighbouring_series_correction_ceiling`).

### 4.3 Revision robustness: how much could a 2 bps revision move the regime?

Method: shift the inversion threshold by ±1 and ±2 bps and count the regime days that change.
`FETCHED` (`out/wave_alpha/A1.json`, `fred_look_ahead_disposition.revision_robustness`).

| threshold shift | regime days differing | % of sessions |
|---:|---:|---:|
| -2 bps | 79 | **0.6283 %** |
| -1 bps | 49 | 0.3897 % |
| +1 bps | 20 | 0.1591 % |
| +2 bps | 69 | 0.5488 % |

**A ±2 bps revision moves at most ~0.63 % of regime days**, so the residual revision risk cannot
manufacture this result. `FETCHED` (`out/wave_alpha/A1.json`, `revision_robustness.conclusion`).

### 4.4 The residual limit, STATED

**ALFRED archives no `T10Y2Y` vintage before roughly 2019.** The vintage equality is therefore
**VERIFIED for 2020-2026** and **INFERRED for 1976-2019** (from the 2 bps correction ceiling above).
It is **NOT verified across the whole window, and this record does not claim it is.** `FETCHED`
(`out/wave_alpha/A1.json`, `fred_look_ahead_disposition.residual_limit_STATED`;
`out/wave_alpha/data/alfred_vintage_evidence.json`, where the 1990/2000/2010 vintages all carry
`vintage_n` = 0 — i.e. no archived vintage exists to compare).

### 4.5 The other look-ahead channels

- **Publication lag** is handled by the **1-session execution lag**, pinned by test: the position on
  session `t` is decided from data through `t-1`, and the series starts flat. `FETCHED`
  (`out/wave_alpha/A1.json`, `fred_look_ahead_disposition.other_look_ahead_channels.publication_lag`;
  `tests/test_yield_curve_regime.py::test_execution_lags_the_target_by_one_session_and_starts_flat`).
- **The revised NBER recession flag is deliberately NOT read** by the module. Using a label announced
  months after the fact as a trading input is the precise look-ahead the brief forbids; it appears
  nowhere in the decision path, and a test asserts the source never references it. `FETCHED`
  (`out/wave_alpha/A1.json`, `fred_look_ahead_disposition.revised_recession_label`;
  `tests/test_yield_curve_regime.py::test_the_decision_never_reads_a_recession_label`).
- **The instrument** (NASDAQCOM) is an observed index close, not a revised macro aggregate.
  `FETCHED` (`out/wave_alpha/A1.json`, `fred_look_ahead_disposition.other_look_ahead_channels.instrument`).

### 4.6 Why the result is admissible, and why it fails on its merits

**Admissible:** the signal's input carries **zero** differences against two ALFRED vintages across
10,892 and 12,143 common observations; a correction, where one exists in neighbouring series, is
bounded at 2 bps, which moves at most ~0.63 % of regime days; the decision path reads no revised
label; and the one residual limit — no vintage before roughly 2019 — is **stated** rather than
hidden. The result therefore stands as a measurement of the strategy, not as a contamination
artifact. `FETCHED` for each number; `INFERRED` for the reading.

**Fails on its merits:** the held-out information ratio against buy-and-hold on the identical window
is **-0.354**, with a gap of **-469.70 pp**. That is a performance outcome, and it is negative. The
look-ahead work removes the possibility that the *loss* is an artifact of using revised data; it does
not and cannot supply an edge that the strategy does not have. The disposition is exactly that: the
result is admissible, and it fails on its own merits rather than on contamination. `FETCHED`
(`out/wave_alpha/A1.json`, `fred_look_ahead_disposition.status`); `INFERRED` (reading).

---

## 5. Evidence boundary, reproduction, and what this record does not claim

**Reproduction.**

| what | command |
|---|---|
| the yield-curve gate | `python out/wave_alpha/measure_a1.py` → writes `out/wave_alpha/A1.json` |
| the true-cost re-test | `python tools/true_cost_retest.py` → writes `out/wave_alpha/A2.json` |
| the signal module's contract | `env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_yield_curve_regime.py -ra` (29 tests) |
| the canonical gate | `env -u PYTHONPATH /usr/bin/python3 -m pytest` → 2460 passed, 11 skipped, 1 xfailed, 0 failed |

`FETCHED` (`out/wave_alpha/A1.json`, `artifacts`; `tools/true_cost_retest.py` docstring;
`docs/WAVE_DEMO_FINAL_BRIEF.md`).

**RUN vs READ.** RUN: the A1 gate measurement, the A2 cost/IR/turnover arithmetic, the ALFRED vintage
comparison, the `.hcc` history decode and the buy-and-hold construction. READ, NOT RE-RUN: the
Strategy Tester reports and the terminal history. No EA was compiled and no bot's logic was changed
by either source unit. `FETCHED` (`docs/TRUE_COST_RETEST.md` §6; `out/wave_alpha/A1.json`,
`artifacts`).

**What this record does NOT claim.**

- It does **not** claim any bot was turned into an alpha winner. No bot passed the gate; none was
  promoted; the fleet's **14 bots remain WITHHELD** and the withheld verdict was not touched.
  `FETCHED` (`out/wave_alpha/A1.json`, `withheld_verdict`; `out/wave_alpha/A2.json`,
  `verdict.survivors_at_measured_cost`).
- It does **not** claim any horizon is virgin. 2019-2024 were read by earlier waves; 1999-2018 and
  2025-2026 are the newly measured span from `out/wave_30y/Y1.json`. `FETCHED`
  (`docs/TRUE_COST_RETEST.md` §6).
- It does **not** claim a re-spec. Any re-spec would have to be pre-registered through
  `harness/fix_contract.py` before it is run; none is run or proposed here. `FETCHED`
  (`harness/fix_contract.py`; `out/wave_alpha/A2.json`, `verdict.note`).
- It carries **no** customer, testimonial, revenue, AUM, or execution-latency figure. The holding
  period (median 104 sessions in `risk_off`) makes execution latency immaterial to this candidate,
  and no latency number is quoted or relied on. `FETCHED` for the holding period; the absence of a
  latency figure is this document's own constraint.
- It is **UNVERIFIED** on one point and says so: whether the recorded fleet nets in
  `out/wave_30y/Y1.json` already include the 5 bps convention or are raw tester nets. Both readings
  are reported in §3.4 and the verdict is identical under both, so nothing here rests on resolving
  it. `FETCHED` (`out/wave_alpha/A2.json`, `reading_A_y1_is_the_5bps_baseline.note`).

**The three findings, one line each.**

- **F1 — alpha decay, measured.** DEV IR **+0.167**, TEST IR **-0.354** (a **-469.70 pp** gap), full
  window IR **-0.012**; three of four gate conditions pass, and the information ratio is the one that
  fails. CPCV (45 paths, 93 % positive) and purged K-fold (90 % positive) say the strategy's own
  Sharpe is fine while it does not beat holding.
- **F2 — the true-cost answer.** At the measured **22.185 bps**, **none of the 6 FX bots survives**;
  FadeExtreme and SessionBreak lose before the overlay (no viable turnover exists), and GoldTrend,
  VolExpansion and ExecutionAC would need turnover cuts of **97.83 %**, **90.35 %** and **95.93 %**;
  cost lowers the net and worsens the IR at every level; QuoteLadder is **NOT MEASURED**.
- **F3 — a look-ahead-controlled macro methodology.** ALFRED vintages: `T10Y2Y` **0 differences**
  across 10,892 and 12,143 observations; a ±2 bps threshold shift moves at most **0.63 %** of regime
  days; the residual limit is **stated** (verified 2020-2026, inferred 1976-2019), which makes the
  result admissible and leaves it failing on its merits.

---

## Records

- `out/wave_alpha/A1.json` — the yield-curve gate measurement (F1, F3)
- `out/wave_alpha/A2.json` — the six FX bots at true cost (F2)
- `out/wave_alpha/data/alfred_vintage_evidence.json` — the ALFRED vintage comparison (F3)
- `out/wave_alpha/measure_a1.py`, `out/wave_alpha/data/NASDAQCOM.csv`, `out/wave_alpha/data/DGS10.csv`
- `src/mql5bots/alpha/yield_curve_regime.py`, `tests/test_yield_curve_regime.py`
- `tools/true_cost_retest.py`, `docs/TRUE_COST_RETEST.md`
- `harness/fix_contract.py` — the pre-registration contract
- `docs/WAVE_DEMO_FINAL_BRIEF.md` — the binding brief
