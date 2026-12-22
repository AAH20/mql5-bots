# F1 — Apex_FadeExtreme: attribution, a pre-registered re-spec, and the derived verdict

**Unit:** F1 of `WAVE_FIX`.
**Owns (and only touches):** `mql5/Apex_FadeExtreme.mq5` · `src/mql5bots/respec/fade_extreme.py` ·
`docs/FIX_Apex_FadeExtreme.md` · `tests/test_fix_fade_extreme.py`.
**Grounding:** every number below came from a command run on this host (§8 reproduces them).
Nothing here is estimated. `None` means NOT MEASURED, never `0.0`.

---

## 0. The verdict, up front

**Derived verdict: `still-losing`** — the frozen `ReSpec.verdict()` returned it from the
measurements, not by declaration. Two further findings matter more than the label:

1. **A feature does separate.** On DEV (2019-2022) exactly two candidate features clear the
   |AUC − 0.5| ≥ 0.10 bar, and they are the **same quantity seen two ways**: `stop_dist_atr`
   (AUC **0.8229**) and `offset_atr` (AUC **0.8037**). So a motivated re-spec *was* admissible and
   was pre-registered (§3).
2. **The separation is the EA's own churn, not an edge.** Restricted to the **first entry of each
   signal hour** — i.e. with the EA's within-bar re-entries removed — the same features fall to
   AUC **0.6042** and **0.5499**, inside the threshold. `Apex_FadeExtreme` fires up to three
   positions on one signal and **re-enters repeatedly after each stop-out inside the same hour**,
   each time at a price already sitting on the stop; those re-entries are near-certain tiny
   losses, and they are what the AUC is mostly measuring. That is reported here, not hidden — and
   it is why the honest reading of this bot is closer to **`not-fixable-this-way`** than to
   "improved, needs more work".

Under the wave's measured cost model the re-spec fails the gate on **both** windows (§4). **No
MQL5 port was made**, because the brief permits a port only when the re-spec clears the gate.

---

## 1. What was read, and the realised/carried split

Six archived per-year reports exist for this bot — 2019…2024 under `docs/multi_year_fade/`. The
trade rows are read through the **frozen** parser `tools.mql5_concentration_fix.parse_report`
(reused, never rebuilt). A deal the **strategy** closed is REALISED; a deal the **tester boundary**
closed (`end of test`) is CARRIED and is never counted as profit.

| year | closed | realised | carried | realised winners | realised $ | carried $ | reported $ | max realised share |
|---|---|---|---|---|---|---|---|---|
| 2019 | 1 096 | 1 096 | 0 | 201 | −297.59 | 0.00 | −297.59 | 0.0341 |
| 2020 | 705 | 703 | 2 | 147 | −673.71 | −4.48 | −678.19 | 0.0507 |
| 2021 | 1 164 | 1 164 | 0 | 235 | −171.47 | 0.00 | −171.47 | 0.0258 |
| 2022 | 885 | 884 | 1 | 173 | −332.49 | +8.64 | −323.85 | 0.0372 |
| 2023 | 944 | 944 | 0 | 192 | −93.83 | 0.00 | −93.83 | 0.0275 |
| 2024 | 1 033 | 1 031 | 2 | 213 | **+284.99** | +43.66 | +328.65 | 0.0282 |
| **all** | **5 827** | **5 822** | **5** | **1 161** | **−1 284.10** | **+47.82** | **−1 236.28** | **0.0507** |

* The manifest's headline **Σ net −1 236.28** is the **reported** figure. The **realised** figure is
  **−1 284.10**; the +47.82 difference is boundary carry, which is not profit. This bot carries
  almost nothing (5 deals in six years), which is exactly why it is the fleet's *diversified*
  loser — **Gate 1 FAILS (1 of 6 years positive: 2024)**, **Gate 3 PASSES** (largest realised
  winner 2.6–5.1% of gross profit, against the 30% bar). This is the opposite failure mode to its
  siblings.
* The parser's exit-deal count equals its own declared trade count in **every** year (5 827 =
  5 827), so the corpus is readable and the realised split is measurable.

### The entry join

Each closed trade is joined to the deal that **opened** it, so its features can be read off the
real bar. The join is exact rather than positional-by-luck: an entry order's recorded **S/L and
T/P** (Orders table) are matched against the exit deal's fill price, which matters because this EA
holds up to three positions at once. **5 822 of 5 827 (99.91%)** entry deals were identified; the
5 that were not are counted and excluded from the feature sample, never silently dropped.

The bars are **real EURUSD H1 bars**, decoded from the terminal's own M1 history
(`bases/MetaQuotes-Demo/history/EURUSD/<year>.hcc`) — the same feed the Strategy Tester consumed —
and resampled to H1 in broker server time. **37 315 H1 bars, 2019-01-02 06:00 → 2024-12-31 23:00.**
The join is validated by price: the 2024-01-02 14:00 trade's reported entry of **1.09694** sits on
that bar's open of **1.09693**.

---

## 2. The attribution table

Candidate features are the ones the method names — **hour of day**, **weekday**, **ATR at entry**,
**trend alignment vs a 200-period mean**, the **signal's own strength** — plus the two quantities
the measurement forced into view (`offset_atr`, `stop_dist_atr`), a range ratio and the size.

Of the 5 827 closed trades, **5 776 carry features**: 5 have no identifiable entry deal and 46
lack the 200 bars of warm-up the trend feature needs. Both exclusions are counted and disclosed,
never silently dropped.

All are computed at the **DECISION bar** — the last **CLOSED** bar before the fill, which is the
bar the reference actually reads (`iClose(_Symbol, PERIOD_H1, 1)`) — so nothing below reads a bar
the EA could not have seen. `auc` is P(winner > loser) from the frozen
`harness.feature_separation.separation`; `None` is NOT MEASURED — a single-class sample or a
feature with no variation — never 0.5.

### Panel A — DEV 2019-2022, realised book (n = 3 801; 745 winners / 3 056 losers)

| feature | family | AUC | n_win | n_loss | separates? |
|---|---|---|---|---|---|
| stop_dist_atr | entry_timing | **0.8229** | 745 | 3 056 | **YES** |
| offset_atr | entry_timing | **0.8037** | 745 | 3 056 | **YES** |
| trend200_pct | trend_alignment | 0.5880 | 745 | 3 056 | – |
| zscore | signal_strength | 0.5338 | 745 | 3 056 | – |
| atr_pct | volatility_regime | 0.5244 | 745 | 3 056 | – |
| trend_align | trend_alignment | 0.5211 | 745 | 3 056 | – |
| weekday | session_clock | 0.4957 | 745 | 3 056 | – |
| side | direction | 0.4879 | 745 | 3 056 | – |
| hour | session_clock | 0.4761 | 745 | 3 056 | – |
| lots | size | 0.4654 | 745 | 3 056 | – |
| range_atr | volatility_regime | 0.4427 | 745 | 3 056 | – |

**The two separators are one mechanism.** The reference sets its stop from the **signal bar's
close**, not from the fill price:

```
stop_distance = atr_mult * ATR(20)      sl = signal_close -/+ stop_distance     (constant for the whole hour)
```

so at the moment of the fill the stop sits `1.5*ATR + (signal_close − fill)` away, and

```
stop_dist_atr = 1.5 + offset_atr ,   offset_atr = side_sign * (fill − signal_close) / ATR(20)
```

`offset_atr` is positive when the price has already come back toward the mean since the signal bar
closed, and strongly negative when the entry is **chasing** the extreme. The quartile gradient on
DEV is monotone and steep:

| DEV offset_atr quartile | n | win rate | mean realised $ |
|---|---|---|---|
| Q1 (most negative, −1.63…−1.23) | 951 | **0.014** | −0.2137 |
| Q2 (−1.23…−0.50) | 951 | 0.047 | −0.5176 |
| Q3 (−0.50…0.01) | 951 | 0.322 | −0.3582 |
| Q4 (0.01…4.59) | 951 | **0.401** | −0.4612 |

### Panel B — the artefact check (this is the load-bearing panel)

The EA re-enters on **every tick** while the signal persists and the position count is below
`InpMaxPositions = 3`, so after a stop-out it re-enters **inside the same hour** at a price already
at the stop. Restricting the DEV sample to the **first entry of each signal hour** (n = 1 073):

| feature | AUC (all DEV) | AUC (first entry per hour) |
|---|---|---|
| stop_dist_atr | 0.8229 | **0.6042** |
| offset_atr | 0.8037 | **0.5499** |
| trend200_pct | 0.5880 | 0.5572 |
| atr_pct | 0.5244 | 0.4993 |

On the clean subsample **neither separator clears the 0.10 threshold**. The measured separation is
therefore overwhelmingly a property of the EA's **within-bar churn**, not of the market. A re-spec
built on it can at best stop the churn; it cannot create an edge the signal does not have.

### Panel C — the separation is not a year proxy

AUC is stable inside every one of the six years (realised labels), so it is not a regime or
calendar artefact:

| year | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 |
|---|---|---|---|---|---|---|
| offset_atr AUC | 0.8098 | 0.7768 | 0.8195 | 0.7960 | 0.8220 | 0.7935 |
| stop_dist_atr AUC | 0.8346 | 0.8029 | 0.8324 | 0.8115 | 0.8489 | 0.7978 |

---

## 3. The ReSpec record (pre-registered)

`src/mql5bots/respec/fade_extreme.py::build_respec()` builds the record through the frozen
`harness/fix_contract.py`. The contract makes the order **structural**: `record_test()` raises
`NotPreRegistered` unless the rule was frozen first, and an overlapping test window is refused at
construction (DEV 2019-2022 / TEST 2023-2024 do not overlap).

| field | value |
|---|---|
| `bot_id` | `Apex_FadeExtreme` |
| `dev` | `("2019-01-01", "2022-12-31")` |
| `test` | `("2023-01-01", "2024-12-31")` |
| `rule` (frozen) | *"…ONE entry filter: enter only when `offset_atr >= 0.00`, where `offset_atr = side_sign * (fill − signal_bar_close) / ATR(20)` at the signal bar. The fill must be at or beyond the signal bar's close in the reversion direction — the EA may not CHASE the extreme, and may not re-enter after a stop-out that has already run past that close. EVERY other parameter keeps the reference value (lookback=20, sigma=2.5, atr_mult=1.5); nothing is tuned."* |
| `params` | `{"lookback": 20, "sigma": 2.5, "atr_mult": 1.5, "min_offset_atr": 0.0, "cost_bps": 22.185, "cost_round_trip": True, "features_used": ["offset_atr"]}` |
| `attribution` | the DEV AUC table above, win/loss counts, and the separating list `["stop_dist_atr", "offset_atr"]` |
| `dev_result` | `total_return = −3.2409`, `sharpe = None`, `gate_passed = False` |
| `test_result` | `total_return = −1.8786`, `sharpe = None`, `gate_passed = False` |
| `verdict()` | **`still-losing`** |

**Why the threshold is 0.0 and not a swept number.** `offset_atr >= 0` is a **structural** choice —
the fill must be at or beyond the signal bar's close in the reversion direction — so it requires no
fitting at all and cannot be the "tuned until the curve looks better" defect the programme exists
to prevent. The feature used is the one the measurement named; the parameters of the bot are
untouched. The DEV quartile table was read to *understand* the mechanism, and the threshold was
fixed at the structural zero **before** the TEST window was read.

**Why `sharpe` is `None`.** The archived book is a per-trade list, not a bar-by-bar equity curve.
A Sharpe computed from 1 324 trade P&L points would be an annualisation claim this unit cannot
ground, so it is reported NOT MEASURED rather than invented.

**Nothing was tuned.** No parameter search was run, and none will be. The three reference
parameters keep their shipped values.

---

## 4. The derived verdict and the gate

**The gate (brief):** on the TEST window, ≥ 4 of 6 years positive (or the window's equivalent),
concentration below the fleet's 100%, and a **positive realised net after the measured cost**.
Failing any one is not passing. Years are counted on the **net after cost**, and the window's
equivalent is `ceil(n_years * 4/6)`.

| window | trades | gross (report basis) | cost (22.185 bps) | **net after cost** | years net-positive | concentration | gate |
|---|---|---|---|---|---|---|---|
| DEV 2019-2022, filtered | 1 324 | −1 050.03 | −31 358.50 | **−32 408.53** | **0 / 4** (need 3) | 0.1652 | **FAIL** |
| TEST 2023-2024, filtered | 710 | +141.25 | −18 926.77 | **−18 785.52** | **0 / 2** (need 2) | 0.1840 | **FAIL** |
| DEV, unfiltered | 3 801 | −1 452.93 | −89 617.17 | −91 070.10 | 0 / 4 | 0.0766 | FAIL |
| TEST, unfiltered | 1 975 | +191.16 | −51 140.72 | −50 949.56 | 0 / 2 | 0.1061 | FAIL |

Per-year net after cost (filtered): DEV `{2019: −7 690.16, 2020: −7 976.42, 2021: −9 328.28,
2022: −7 413.66}` · TEST `{2023: −9 521.83, 2024: −9 263.69}`.

**The number that settles it.** On the TEST window the filtered book earns **+141.25 gross over
710 trades = +$0.199 per trade**, and the measured cost is **−$26.66 per trade** — the cost is
**~134× the per-trade gross edge**. No entry filter can close a gap of that size: a filter can only
remove trades, and every trade it keeps still pays the same ~$26.66. This is not a selection
problem and it is not a tuning problem.

**What the filter does do, stated plainly.** On the reports' own basis (no cost overlay) the filter
improves the DEV book (−1 452.93 → −1 050.03) and moves the TEST book from 1 of 2 net-positive
years to **2 of 2** (2023 +132.19, 2024 +9.06, total +141.25). So the selection is not worthless —
it removes real churn — but it is worth ~$0.2/trade against a $26.66/trade cost, and on the clean
first-entry subsample the underlying feature does not separate at all (§2 Panel B). Reporting the
raw improvement without the cost overlay would be the exact defect this wave exists to prevent.

---

## 5. The measured cost model (22.2 bps), not a flat 5 bps

`dccsignals.costs_impl.SpreadImpactModel` charges cost in **bps of traded notional per position
change**. Unlike the sibling FX units, this unit's feed **can** price EURUSD: the terminal's
`.hcc` M1 bars carry real **tick volume**, so daily bars with a usable ADV can be built. That was
measured rather than assumed, and it is reported because it bounds the choice of convention:

| `portfolio_notional` the model is run at | mean bps per position change | round trip on the median trade |
|---|---|---|
| $1 000 000 (the model's own documented basis) | **145.83** | **$229.44** |
| $7 867 (this book's own median trade notional) | **16.81** | **$26.44** |
| $10 000 | 18.41 | $28.96 |

The two readings differ by 8.7×, because the model's square-root **impact** term is driven by
`order_notional / ADV` — and for an FX tick-volume feed "units vs ADV" is not a quantity with a
market meaning. At the documented $1M the impact term dominates and the model reports ~6.6× the
mean the wave cites; at the book's own ~$8 000 it reports ~0.76× of it. Neither is obviously
"right" for retail FX.

**The convention used here is therefore the wave's own documented mean — 22.185 bps at $1M notional**
(`dcc-phase-signals/docs/WAVE_ENHANCE_CONSOLIDATED.md`: *"mean 22.185 bps, median 18.923, max
77.128 — 4.44× the flat 5 bps baseline"*), applied as a disclosed scalar per position change — the
same fallback the sibling FX units (F4/F5) use, so the 14 units remain comparable. It sits **between**
the two size-aware readings, which is the other reason to prefer it here.

* round trip = **2 position changes** → `2 × 22.185 = 44.37` bps of traded notional (the
  conservative reading of the model's per-change semantics; used everywhere above);
* one-way = **22.185** bps — TEST cost −25 570.36, net −25 379.20, still FAIL.

*The conclusion is robust to the choice.* At the most **favourable** reading (the book's own
notional, $26.44 per round trip) the TEST cost would still be ~**130×** the per-trade gross edge of
**+$0.199**; at the documented scalar it is ~134×; at $1M notional it is ~1 150×. Every reading
fails the gate.

Notional per trade = `lots × 100 000 × entry price`. **Contract size 100 000 is verified, not
assumed**: `direction × (exit − entry) × lots × 100 000` reproduces every deal's reported Profit
exactly (2024-01-02, buy 0.08 @1.09694 → 1.09471 = **−17.84**, the report's own figure). A
0.09-lot EURUSD trade at 1.10 is ~$9 900 notional, so a round trip costs **~$44** against a
per-trade gross edge of **~$0.2**.

*Extrapolation, stated plainly:* the 22.185 bps mean was measured on a **US large-cap equity basket
at $1M notional**. Applying it to a retail FX book of ~$10 000 positions is an extrapolation. It is
used because the brief requires the fleet's measured mean rather than a flat 5 bps.

**Cross-unit lead (reported, not fixed).** Applied at the documented scalar, this cost is large
enough that **no FX re-spec in this wave can clear the gate** — the per-trade cost exceeds every FX
bot's per-trade gross edge by two orders of magnitude. The brief's own consolidation check
(§"Cost semantics must be identical across all 14 units") flags exactly this risk. The measurement
above gives the parent the missing input: on **this** feed the size-aware `bps()` is computable, and
it swings by **8.7×** depending on the `portfolio_notional` it is run at — so a canonical re-score
must fix that parameter, not merely the model. Until it does, every FX verdict in this wave — mine
included — is conditional on the scalar fallback. **F1's own verdict does not depend on the
choice** (see the robustness line above).

---

## 6. Disclosure (required)

**No window in this programme is virgin.** Both the DEV (2019-2022) and TEST (2023-2024) windows
have been read before, by earlier waves; the per-year reports are **archived artifacts**, not a
fresh run, and the `.hcc` history on disk has been read by earlier work too. The protocol followed
here — **freeze the rule, then read TEST once** — is a **discipline**, **not** a claim of
uncontaminated data. Do not infer a clean out-of-sample split.

Three further honest limits on this unit:

1. **The measurement is the archived book, not a re-run.** The re-spec's effect is evaluated as a
   **filter on a fixed trade set**, which is exact for a filter, but it is not a new Strategy
   Tester pass. No EA was re-run and no tester grid was started.
2. **The regime/timing features are read from the terminal's own M1-derived H1 bars**, which is the
   same history the tester consumed but not the tester's internal tick stream. Bar-derived features
   are therefore an H1 proxy for a fill that happened at an arbitrary tick.
3. **`offset_atr` uses the fill price**, which is knowable at the decision (the EA knows the current
   quote, the signal bar's close and ATR) — but it is a *microstructure* feature, and Panel B shows
   it carries almost no signal once the EA's churn is removed.

---

## 7. Evidence boundary — what was run vs what was read

**RUN on this host:**
* the `.hcc` decoder and the M1→H1 resample (`src/mql5bots/respec/fade_extreme.py`);
* the report→entry join, with its alignment assertion against the frozen parser;
* the frozen `harness.feature_separation.separation` on the DEV book, the first-entry subsample and
  each year separately;
* the frozen `harness.fix_contract.ReSpec` (pre-registration → DEV → TEST once → `verdict()`);
* the frozen `harness.evaluate.concentration`;
* the 25 tests in `tests/test_fix_fade_extreme.py`; the full suite: **1692 passed, 6 skipped,
  1 xfailed**.

**READ, not re-run:** the six per-year Strategy Tester reports under `docs/multi_year_fade/`; the
terminal's `bases/MetaQuotes-Demo/history/EURUSD/*.hcc` M1 history.

**NOT done, and why:**
* **No MQL5 port.** `mql5/Apex_FadeExtreme.mq5` is **UNCHANGED** — the brief permits a port only
  when the re-spec clears the gate, and `verdict() == still-losing`.
* **No Strategy Tester grid, no EA re-run, no new report.**
* **No `cua-driver update`; no permission dialogs clicked.**

**Cross-module defect found (reported, not repaired).** The frozen evaluator
`harness/evaluate.py::run_e2e` treats `price × lots` as USD and has no contract-size multiplier, so
it **cannot score an FX book**. Measured on this bot's real DEV bars (2019-2022, 1 470 trades):

```
run_e2e(FadeExtreme, dev, spread=0.00) -> total_return = -0.000013   (final equity 9 999.87)
run_e2e(FadeExtreme, dev, spread=0.30) -> total_return = -0.088213   (final equity 9 117.87)
```

The price P&L over four years and 1 470 trades is **−$0.13** on a $10 000 deposit — ~100 000× too
small — and the entire reported −8.8% is produced by the evaluator's default flat `spread=0.30`
parameter. For an equity-style instrument (1 lot = 1 unit) that model is coherent; for FX it is
not. This is why F1 (like the sibling FX unit F5) evaluates the re-spec on the **archived per-trade
book** rather than by re-simulation. **Not repaired here** — `harness/evaluate.py` is a frozen,
tested module and this unit does not own it.

---

## 8. Reproducer

```bash
cd /Users/ahmedhassan/knowledge/mql5-bots

# the realised/carried split, straight from the frozen parser (independent cross-check)
python tools/mql5_concentration_fix.py | grep Apex_FadeExtreme

# the full report: attribution + artefact check + ReSpec record + gate + cost scan + verdict
PYTHONPATH=.:src .venv/bin/python -c \
  "from mql5bots.respec import fade_extreme as m; print(m.report_text())"

# the tests
.venv/bin/python -m pytest tests/test_fix_fade_extreme.py -ra
```

The report text and every number in this document were produced by the second command; the
`mql5_concentration_fix` row reproduces the realised/carried split of §1 (2019 realised −297.59 /
carried 0.00, 2024 realised +284.99 / carried +43.66, etc.).
