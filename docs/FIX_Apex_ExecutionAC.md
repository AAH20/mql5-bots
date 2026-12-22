# F5 — Apex_ExecutionAC: attribution, a pre-registered re-spec, and why it is **not-fixable-this-way**

**Unit:** F5 of `WAVE_FIX`.
**Owns (and only touches):** `mql5/Apex_ExecutionAC.mq5` · `src/mql5bots/respec/execution_ac.py` ·
`docs/FIX_Apex_ExecutionAC.md` · `tests/test_fix_execution_ac.py`.
**Grounding:** every number below came from a command run on this host (§8 reproduces them).
Nothing here is estimated. `None` means NOT MEASURED, never `0.0`.

---

## 0. The verdict, up front

**`not-fixable-this-way`.** Not because the AUC table is empty — it is not — but because the AUC
table has nothing *tradeable* in it, and the reason is structural:

> `Apex_ExecutionAC` is the fleet's Almgren-Chriss **execution scheduler**, not a signal. Its
> `OnTick` unconditionally sends `ORDER_TYPE_BUY` with a fixed 200-point protective stop and **no
> take-profit**. Across all five archived 1-minute-OHLC years it closed **444 trades by strategy
> logic, every single one of them a stop-loss** (`sl ...`). It has **zero realised winners** —
> in every year. The eleven "winning" deals on disk are positions the **Strategy Tester
> force-closed at the window boundary** (`end of test`), i.e. carried marks, not strategy exits.

With no realised winner there is no winning behaviour to select for, so no entry-feature filter
can create one — a proof, not an experiment (§4). The frozen `ReSpec` was still built and
evaluated (a NULL re-spec, the unchanged bot, carried as a control), and its **derived** verdict
is `still-losing` (§5). **No MQL5 port was made**, because the brief permits a port only when the
re-spec clears the gate, and it does not.

---

## 1. What was read, and the realised/carried split

The archived per-year reports on disk for this bot are **five files** — 2019, 2020, 2021, 2022 and
2024 under `docs/multi_year/`. There is **no 2023 report** for this bot anywhere in the corpus.

The deal rows are paired (FIFO) into trades: an `out` deal is a closed trade, its entry is the
volume-weighted `in` deal(s) that opened it. A deal the **strategy** closed is **REALIZED**; a deal
the **tester boundary** closed (`end of test`) is **CARRIED** and is never counted as profit
(rule F1 of `tools/mql5_concentration_fix.py`, reused, not rebuilt).

| year | closed | realized | carried | realised winners | carried winners | realised $ | carried $ | reported $ |
|---|---|---|---|---|---|---|---|---|
| 2019 | 55 | 53 | 2 | **0** | 2 | −416.68 | +241.03 | −175.65 |
| 2020 | 56 | 54 | 2 | **0** | 2 | −490.98 | +1 444.30 | +953.32 |
| 2021 | 138 | 135 | 3 | **0** | 3 | −720.09 | +95.31 | −624.78 |
| 2022 | 144 | 142 | 2 | **0** | 2 | −1 338.06 | +1 016.95 | −321.11 |
| 2024 | 62 | 60 | 2 | **0** | 2 | −575.49 | +60.90 | −514.59 |
| **all** | **455** | **444** | **11** | **0** | **11** | **−3 541.30** | **+2 858.49** | **−682.81** |

The manifest's headline for this bot — **62 trades, net −514.59, PF 0.11** — is the **2024** cell's
*reported* net (report header: 62 trades, 62 long, 2 profit trades = 3.23% hit rate, Profit Factor
0.11, Sharpe −0.86). Its **realised** net is **−575.49**; the +60.90 difference is a carried mark.

Every carried deal is a "winner" (11 of 11); every realised deal is a loss (444 of 444). The
comment class histogram over all 455 trades is exactly two values: `sl` × 444, `end of test` × 11.

---

## 2. The attribution table

Candidate features are the ones the method names — hour, weekday, session, **ATR at entry**, **trend
alignment vs the 200-period mean**, and the **volatility regime** — plus a size and a calendar
feature. Regime features are joined from a **daily EURUSD OHLC series** (the free feed on this
host, 2003-12-01…2024-05-24) using only bars **strictly before** the entry day, so there is no
look-ahead. The bot traded **H1**; the regime features are therefore a **daily-frequency proxy for
the entry bar** — stated, never hidden.

`auc` is P(winner > loser) from the frozen `harness.feature_separation.separation`. `None` is
NOT MEASURED — a single-class sample or a feature with no variation — never 0.5.

### Panel A — REALIZED book (the outcome definition: carried P&L is not profit)

| feature | family | AUC | n_win | n_loss |
|---|---|---|---|---|
| entry_hour | session_clock | **None** | 0 | 444 |
| entry_weekday | session_clock | **None** | 0 | 444 |
| session | session_clock | **None** | 0 | 444 |
| dist_ma200 | trend_alignment | **None** | 0 | 444 |
| atr14 | volatility_regime | **None** | 0 | 444 |
| atr_pct | volatility_regime | **None** | 0 | 444 |
| realised_vol20 | volatility_regime | **None** | 0 | 444 |
| entry_day_of_year | calendar | **None** | 0 | 444 |
| volume | size | **None** | 0 | 444 |
| hold_minutes | outcome_diagnostic | **None** | 0 | 444 |

**Every AUC is `None`.** The realised book is single-class (444 losses, **0 winners**), so the
Mann-Whitney statistic is undefined for every feature. This is a **refusal**, not a finding of
"no separation at 0.5" — there is nothing on the winner side to separate from.

### Panel B — FULL book (carried deals included; this is what exposes the mechanism)

| feature | family | AUC | n_win | n_loss |
|---|---|---|---|---|
| hold_minutes | outcome_diagnostic | 0.9758 | 11 | 444 |
| entry_day_of_year | calendar | 0.8799 | 11 | 444 |
| session | session_clock | 0.3295 | 11 | 444 |
| entry_hour | session_clock | 0.3362 | 11 | 444 |
| dist_ma200 | trend_alignment | 0.3719 | 11 | 444 |
| realised_vol20 | volatility_regime | 0.6094 | 11 | 444 |
| entry_weekday | session_clock | 0.4472 | 11 | 444 |
| atr_pct | volatility_regime | 0.5372 | 11 | 444 |
| volume | size | 0.4827 | 11 | 444 |
| atr14 | volatility_regime | 0.4911 | 11 | 444 |

The two strong separators are **both artefacts of the boundary**, not edges:

* **`hold_minutes` = 0.9758** — this is the **outcome**, not a feature. It is `exit_time −
  entry_time`, i.e. it is derived from the very event being predicted, and a boundary-carried
  trade is *by definition* held to the window end. It is **excluded from the candidate set** as a
  look-ahead leak (it is not one of the features the brief names, either).
* **`entry_day_of_year` = 0.8799** — the carried winners were all opened **late in the year**
  (held 36–245 days to a 30 December boundary). A feature that "predicts" a year-end mark by
  measuring calendar proximity to the year-end is not a strategy.

The remaining full-book separators (`session` 0.33, `entry_hour` 0.34, `dist_ma200` 0.37,
`realised_vol20` 0.61) each clear the 0.10 threshold only marginally, are inconsistent in sign
across the named feature set, and rest on **11 boundary marks against 444 stop-outs**. They are
noise around the artefact, not signal.

---

## 3. The ReSpec record (pre-registered)

`src/mql5bots/respec/execution_ac.py::build_respec()` builds the record through the frozen
`harness/fix_contract.py` contract. The contract makes the order structural: `record_test()`
raises `NotPreRegistered` unless the rule was frozen first, and an overlapping test window is
refused at construction (`DEV 2019-2022` / `TEST 2023-2024` do not overlap).

| field | value |
|---|---|
| `bot_id` | `Apex_ExecutionAC` |
| `dev` | `("2019-01-01", "2022-12-31")` |
| `test` | `("2023-01-01", "2024-12-31")` |
| `rule` (frozen) | *"NULL re-spec (no candidate feature separates on the REALIZED book — which has zero winners): the UNCHANGED Apex_ExecutionAC, carried as a control"* |
| `params` | `{"directional_view": "none (unchanged, always long)", "tuned": False, "cost_bps": 22.2, "features_used": []}` |
| `attribution` | the full AUC table (§2), win/loss counts, both separating-feature lists, `max_abs_auc_minus_half_realized = None` |
| `dev_result` | `total_return = −1.0053`, `sharpe = None`, `gate_passed = False` |
| `test_result` | `total_return = −0.1895`, `sharpe = None`, `gate_passed = False` |
| `verdict()` | **`still-losing`** |
| pre-registration SHA-256 | `e4df6a4fd817c8a7b5d8a943c3efebfd542129630eb8f29d960bd7b1a36f183f` |

**Why a NULL re-spec and not a motivated one.** The brief's step (4) pre-registers a re-spec only
*if a feature separates*. On the **realised** book — the correct outcome, per F1 — nothing
separates (every AUC is `None`). The only features that separate anything do so on the **full**
book, and both are the boundary mechanism. A rule built from them would be a guess dressed as a
measurement, which is the defect this programme exists to prevent. So the frozen rule is the NULL
re-spec (the unchanged bot), evaluated on DEV and TEST exactly once as a **control** — the same
pattern unit D3 uses when its features do not separate. Nothing was tuned; no parameter search was
run and none will be.

`verdict()` is **derived** by the contract from the measurements, not declared: a losing
out-of-sample result cannot be reported as a pass.

---

## 4. The derived verdict and the proof behind it

**The gate (brief):** on the TEST window, ≥ 4 of 6 years positive (or the window's equivalent),
concentration below the fleet's 100%, and a positive realised net after the measured cost.

| window | years | positive | conc | realised net | cost (22.2 bps) | net after cost | gate |
|---|---|---|---|---|---|---|---|
| DEV 2019-2022 | 4 | **0** | **None** | −2 965.81 | −7 087.21 | **−10 053.02** | **FAIL** |
| TEST 2023-2024 (= 2024) | 1 | **0** | **None** | −575.49 | −1 319.49 | **−1 894.98** | **FAIL** |

All three conditions fail on both windows. Concentration is `None` on the realised book (no
winner) — an **unmeasured** statistic is a **refusal**, never a pass, exactly as the frozen
concentration rule states. The DEV net after the measured cost is **−100.5%** of the 10 000 deposit
— the loss exceeds the entire starting deposit.

**The proof that no entry filter can help.** The strategy's *only* realised exit in 455 trades is
the stop-loss; there is no take-profit, no time exit, no opposite signal. Filtering *entries* can
only remove trades — it cannot convert a stop-out into a winner, and it cannot manufacture a
realised winner where none exists. Therefore **any** re-spec built from entry features leaves the
realised book with zero winners and a negative net. This is why the honest answer is
`not-fixable-this-way`: it is not a tuning problem. The bot has **no directional view at all** —
it is a plumbing/execution component that was measured as if it were a strategy.

---

## 5. The measured cost model (22.2 bps), not a flat 5 bps

`dccsignals.costs_impl.SpreadImpactModel` charges cost in **bps of traded notional per position
change**. It **cannot price EURUSD** on this host: it needs a trailing average **daily volume**,
and the free FX feed carries `volume == 0` for every bar, so `bps()` returns `None`. The model's own
**measured mean (22.2 bps at $1M notional)** is therefore applied as a disclosed scalar per
position change — the same fallback convention unit D3 uses — and **both** readings are reported:

* round trip = **2 position changes** → `2 × 22.2 = 44.4` bps of traded notional (the conservative
  reading of the model's per-change semantics);
* one-way = **22.2** bps.

Notional per trade = `lots × 100 000 × entry price`. A 0.08-lot EURUSD trade at 1.10 is ~$8 800
notional, so the round-trip cost is ~$39 against a stop worth $16 — **the measured cost is larger
than the trade's whole risk budget**. That is the quantitative reason a 62-trade, PF-0.11 book is
dead: the cost overlay turns a −575.49 realised loss into a −1 894.98 net loss.

*Extrapolation, stated plainly:* the 22.2 bps mean was measured on a **US large-cap equity basket at
$1M notional**. Applying it to retail FX is an extrapolation. It is used here because the brief
requires the fleet's measured mean rather than a flat 5 bps, and because it is conservative.

---

## 6. Disclosure (required)

**No window in this programme is virgin.** Both the DEV (2019-2022) and TEST (2023-2024) windows
have been read before, by earlier waves; the per-year reports are archived artifacts, not a fresh
run. The protocol followed here — freeze the rule, then read TEST **once** — is a **discipline**,
**not** a claim of uncontaminated data. Do not infer a clean out-of-sample split.

Two further honest limits on this unit:

1. **The TEST window is 2024 alone.** There is no 2023 report for `Apex_ExecutionAC` on disk, so
   "2023-2024" is, in measurement, one year. The gate's "equivalent for the window" is therefore
   `1 of 1`, and it fails.
2. **The regime features are a daily-frequency proxy** for an H1 entry bar, joined from a free
   daily EURUSD feed that ends 2024-05-24 (so late-2024 regime features are `None`). The clock
   features (hour, weekday, session, day-of-year, hold-minutes) are exact, read from the report
   deal timestamps.

---

## 7. Evidence boundary — what was run vs what was read

**RUN on this host:**
* the archived report parser and the FIFO deal pairing (`src/mql5bots/respec/execution_ac.py`);
* the frozen `harness.feature_separation.separation` on both books;
* the frozen `harness.fix_contract.ReSpec` (pre-registration → DEV → TEST once → `verdict()`);
* the frozen `harness.evaluate.concentration` and `profit_factor`;
* the 17 tests in `tests/test_fix_execution_ac.py`; the full suite: **1589 passed, 6 skipped,
  1 xfailed**.

**READ, not re-run:** the per-year Strategy Tester reports under `docs/multi_year/` (numbers read
from disk, not produced by a new backtest); the daily EURUSD csv (local file).

**NOT done, and why:**
* **No MQL5 port.** `mql5/Apex_ExecutionAC.mq5` is **unchanged** — the brief permits a port only
  when the re-spec clears the gate, and `verdict() == still-losing`.
* **No Strategy Tester grid, no H1 bar series.** The re-spec's effect is evaluated on the archived
  per-trade book (a filter's effect on a fixed trade set is exact), not by re-running the EA.
* **No `cua-driver update`; no permission dialogs clicked.**

**No cross-module defect was found** in the frozen contracts; they behaved as documented.

---

## 8. Reproducer

```bash
cd /Users/ahmedhassan/knowledge/mql5-bots

# the full attribution table + ReSpec record + verdict
PYTHONPATH=.:src python -c "from mql5bots.respec import execution_ac as m; print(m.report_text())"

# the realised/carried split, straight from the frozen parser (independent cross-check)
python tools/mql5_concentration_fix.py | grep Apex_ExecutionAC

# the tests
.venv/bin/python -m pytest tests/test_fix_execution_ac.py -ra
```

The report text and the numbers in this document were produced by the first command; the
`mql5_concentration_fix` row for 2019-2022/2024 reproduces the realised/carried split above
(2019 realised −416.68 / carried +241.03, etc.).
