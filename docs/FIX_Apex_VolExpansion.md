# FIX_Apex_VolExpansion — attribution, pre-registered re-spec, verdict

**Unit:** F3 of WAVE_FIX · **Bot:** `Apex_VolExpansion` (GBPJPY H1)
**Owned files:** `mql5/Apex_VolExpansion.mq5` (not modified — see §6), `src/mql5bots/respec/vol_expansion.py`,
`src/mql5bots/respec/data/{gbpjpy_h1_bars.csv,ExportBars.mq5}`, `docs/FIX_Apex_VolExpansion.md`,
`tests/test_fix_vol_expansion.py`
**Frozen contracts used, not rebuilt:** `harness/fix_contract.py` (`ReSpec`),
`harness/feature_separation.py` (`separation`), `harness/evaluate.py` (`concentration`).
**Grounding:** every number below came from a command run on this host; the commands are in §8.

---

## 0. Bottom line

1. **The Gate-1 pass is an artifact.** The bot's reported **+72.79 USD** over six years is **entirely
   tester-boundary carry**. Strip it and the realised book is **−3,009.06 USD** over **107 trades**:
   **0 of 6 years positive**, and **every one of the 102 strategy-closed trades is a loss**
   (largest realised trade P&L = **−0.50**).
2. **On the realised book there is nothing to separate.** Zero realised winners in any year makes
   `separation()` return **`auc = None` for every feature** — NOT MEASURED, never 0.5.
3. **On the reported book, features do "separate"** — but they separate *which position survived to
   the calendar boundary*, not profitability. The five "winners" are exactly the five boundary-carried
   positions; the separating features are all BUYs (AUC 0.7157) entered at a **mild** volatility
   expansion (vol_ratio AUC 0.3529).
4. **The frozen, DEV-motivated re-spec fails out-of-sample.** On TEST 2023-2024 the filtered book is
   **7 trades, 0 carried-realised winners, realised net −164.23 (−296.74 after the measured
   22.2 bps cost), 0/2 years positive, concentration still 100%.**
5. **Derived verdict:** `ReSpec.verdict() == "still-losing"`. **Diagnosis: `not-fixable-this-way`** —
   and not merely "no feature separates": the EA has **no exit that can realise a gain** (it carries
   only a stop), so its realised book is `≤ 0` **for any entry filter**. This is proved in §5.
6. **No MQL5 port.** The brief ports to MQL5 only if the re-spec clears the gate; it does not, so
   `mql5/Apex_VolExpansion.mq5` is untouched.

---

## 1. Method and data

| step | what was done |
|---|---|
| per-trade rows | parsed the six archived reports under `docs/multi_year_volexpansion/` (Deals + Orders tables), pairing each `in` deal with its `out` deal and joining the entry ORDER's **S/L** |
| entry bars | exported the **real GBPJPY H1 bars the tester itself ran on** from the same MT5 history (`bases/MetaQuotes-Demo/history/GBPJPY/`) via a headless MQL5 script — 49,713 bars, 2018-01-02 .. 2025-12-31, server time |
| join | each trade joined to the **last CLOSED bar strictly before the fill** (positional, so mid-bar re-entries and weekend gaps are handled) |
| features | hour, weekday, month, day-of-year fraction, direction, lots, ATR(14), ATR%, vol_ratio (the EA's own gate statistic), stop distance, implied ATR, realised-vol 24 & ratio, trend alignment, range expansion, body fraction, session |
| separation | `harness.feature_separation.separation(features, wins)` — the frozen statistic |
| re-spec | `harness.fix_contract.ReSpec`, frozen from the **DEV** attribution, evaluated **once** on TEST |
| cost | the programme's measured model, **mean 22.2 bps** on traded notional (not the flat 5 bps) |

**Windows (FX protocol):** DEV = **2019-2022** (design), TEST = **2023-2024** (evaluated once).

---

## 2. Attribution table

`AUC` = P(winner > loser), ties half. `None` = **NOT MEASURED** (a single-class sample), never 0.5.
Computed on **DEV 2019-2022**, which is the only admissible basis for designing the rule.

### 2a. DEV, REALISED-book labels (winner = strategy-closed exit with P&L > 0)

| feature | AUC | \|AUC−0.5\| | n_win | n_loss |
|---|---:|---:|---:|---:|
| *(every feature)* | **None** | — | **0** | 89 |

**There is no realised winner in the DEV window** — so no feature can separate one, and the honest
reading is *not measurable*, not *no separation*.

### 2b. DEV, REPORTED-book labels (winner = P&L > 0, boundary carry included)

| feature | AUC | \|AUC−0.5\| | n_win | n_loss |
|---|---:|---:|---:|---:|
| lots | 0.7771 | 0.2771 | 3 | 86 |
| vol_ratio | 0.2519 | 0.2481 | 3 | 86 |
| direction | 0.7151 | 0.2151 | 3 | 86 |
| rv_ratio | 0.3411 | 0.1589 | 3 | 86 |
| month | 0.6298 | 0.1298 | 3 | 86 |
| day_of_year_frac | 0.6279 | 0.1279 | 3 | 86 |
| hour | 0.6066 | 0.1066 | 3 | 86 |
| atr14 | 0.4031 | 0.0969 | 3 | 86 |
| trend_align | 0.5833 | 0.0833 | 3 | 86 |
| stop_distance | 0.5736 | 0.0736 | 3 | 86 |
| implied_atr | 0.5736 | 0.0736 | 3 | 86 |
| atr_pct | 0.4341 | 0.0659 | 3 | 86 |
| weekday | 0.4632 | 0.0368 | 3 | 86 |
| range_exp | 0.4690 | 0.0310 | 3 | 86 |
| session_code | 0.4767 | 0.0233 | 3 | 86 |
| body_frac | 0.4922 | 0.0078 | 3 | 86 |
| rv24 | 0.5039 | 0.0039 | 3 | 86 |

All three DEV "winners" are BUYs (direction = 1) entered at **mild** expansion (vol_ratio 1.515,
1.540, 1.559 — the gate floor is 1.5). Both facts are the **survival-to-boundary** signature: a
position entered into a *mild* expansion is less likely to be stopped out before the calendar closes
it, and is then reported as a winner. **It is not an edge; it is a calendar.**

### 2c. All six years, REPORTED-book labels (for completeness; TEST-inclusive — not the design basis)

| feature | AUC | \|AUC−0.5\| | n_win | n_loss |
|---|---:|---:|---:|---:|
| direction | 0.7157 | 0.2157 | 5 | 102 |
| lots | 0.7000 | 0.2000 | 5 | 102 |
| rv_ratio | 0.3431 | 0.1569 | 5 | 102 |
| stop_distance | 0.6529 | 0.1529 | 5 | 102 |
| implied_atr | 0.6529 | 0.1529 | 5 | 102 |
| vol_ratio | 0.3529 | 0.1471 | 5 | 102 |
| session_code | 0.3539 | 0.1461 | 5 | 102 |
| rv24 | 0.6275 | 0.1275 | 5 | 102 |
| range_exp | 0.6098 | 0.1098 | 5 | 102 |
| body_frac | 0.4020 | 0.0980 | 5 | 102 |
| month | 0.5922 | 0.0922 | 5 | 102 |
| day_of_year_frac | 0.5755 | 0.0755 | 5 | 102 |
| hour | 0.4284 | 0.0716 | 5 | 102 |
| atr_pct | 0.5608 | 0.0608 | 5 | 102 |
| weekday | 0.4549 | 0.0451 | 5 | 102 |
| atr14 | 0.5412 | 0.0412 | 5 | 102 |
| trend_align | 0.5402 | 0.0402 | 5 | 102 |

Same shape: the separating features are BUY-direction and mild-expansion, on **5** winners.

---

## 3. The mechanism — realised vs carried, measured

`python tools/mql5_concentration_fix.py "docs/multi_year_volexpansion/*.htm"`

| year | trades | realised | carried | realised net | carried net | reported net |
|---|---:|---:|---:|---:|---:|---:|
| 2019 | 11 | 10 | 1 | −291.05 | +764.78 | +473.73 |
| 2020 | 52 | 52 | 0 | −1432.69 | 0.00 | −1432.69 |
| 2021 | 1 | 0 | 1 | 0.00 | +592.93 | +592.93 |
| 2022 | 25 | 24 | 1 | −773.06 | +101.56 | −671.50 |
| 2023 | 6 | 5 | 1 | −257.62 | +1051.17 | +793.55 |
| 2024 | 12 | 11 | 1 | −254.64 | +571.41 | +316.77 |
| **total** | **107** | **102** | **5** | **−3009.06** | **+3081.85** | **+72.79** |

- The `multi_year*` audit reports `0 of 6 distinct years profitable` on the **realised** book, and
  `concentration NOT MEASURED` (no realised winner in any year) — a **refusal**, not a pass.
- Every carried trade is a winner (`5/5`); no realised trade is (`0/102`).
- **Largest realised trade P&L = −0.50**: the realised book is *all losses*.

The EA carries **only a stop loss**. There is no take-profit, no time exit and no close-on-signal, so
a position can leave the book in exactly two ways: it hits its stop (**a realised loss**), or the
tester force-closes it at the window boundary (**a carried mark**, written `end of test`). The
"4/6 positive years" and the "+72.79" are the second case.

---

## 4. The ReSpec record

Frozen from the **DEV** attribution (§2b) **before** the TEST window was read for the re-spec.

**Rule (frozen):**
> Enter only when the trade is **LONG (buy)** AND the volatility expansion is **mild**:
> `vol_ratio = ATR(14) / median(ATR(14) over the trailing 60 closed bars)` at or below the **DEV
> median** of `vol_ratio`. Uses ONLY the DEV-separating features `direction` and `vol_ratio`.

**Params (frozen):** `{direction: buy_only, vol_ratio_max: 1.577, lookback: 14, vol_window: 60,
vol_gate_mult: 1.5, atr_mult: 1.5}`

**Attribution that motivated it:** §2b — `direction` AUC 0.7151 and `vol_ratio` AUC 0.2519, the two
DEV-separating features a rule can act on. (The cut is the DEV **median**, a median split chosen as a
rule, not a threshold fitted to a winner.)

**Evaluation** — the frozen filter applied to the measured trade set:

| window | trades | carried | realised winners | realised net | cost @22.2 bps | net after cost | positive years | concentration (reported) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| DEV 2019-2022 | 24 | 3 | 0 | −560.88 | 414.45 | **−975.33** | 0/4 | 0.5241 |
| TEST 2023-2024 | 7 | 1 | 0 | −164.23 | 132.51 | **−296.74** | 0/2 | **1.0000** |

TEST per-year: 2023 → 1 trade, realised net −46.59; 2024 → 6 trades, realised net −117.64 (one
carried winner = 100% of that year's gross profit).

**Gate (TEST):** needs ≥ the 4-of-6 proportion positive, concentration below the fleet's 100%, and a
positive realised net after the measured cost → **`gate_passed = False`**.
**`ReSpec.verdict()` = `still-losing`** (derived, not declared).

---

## 5. Why no re-spec can clear the gate (structural)

The EA realises a trade **only** when its stop is hit. Therefore:

- every **realised** trade is a **stop-out** — measured: `max(realised P&L) = −0.50 < 0`, so all 102
  realised trades are losses;
- every **surviving** trade is **carried** to the boundary and contributes **0** to the realised book.

An entry filter only **removes** entries. Removing a loss improves the realised net toward zero, but
retained trades still exit only at their stops, so the realised net is `−Σ(retained stop-out losses)`,
which is **`≤ 0` for every possible filter**. The gate requires a realised net **`> 0`**. No filter
can produce one. A filter that retains nothing scores exactly 0 — still not a pass.

This is why the verdict is `not-fixable-this-way` rather than a claim that the separating features
were simply too weak: the separation that exists is real but **unharvestable by this EA's structure**.
A rule change that *could* address it would have to add an exit that realises a gain (take-profit /
time exit) — a new mechanism, not an entry filter, and therefore **outside this unit's pre-registered
re-spec** and not claimed here.

---

## 6. No MQL5 port

The brief ports a re-spec to MQL5 **only if it clears the gate**. It does not clear the gate, so
`mql5/Apex_VolExpansion.mq5` is **not modified** and no compile is claimed. (The bot's own header
already documents the fixture behaviour honestly; nothing here contradicts it.)

---

## 7. Disclosure (required)

**No window in this programme is virgin.** Both the DEV (2019-2022) and TEST (2023-2024) windows have
been read before, by earlier waves — the very reports used here were produced by an earlier wave and
were read during the concentration audit (`docs/MQL5_CONCENTRATION_FIX.md`). The protocol is a
**discipline** — freeze the rule from DEV before reading TEST — **not a claim of uncontaminated
data**. Do not read this document as a clean out-of-sample split.

Additionally, the re-spec evaluation is an **entry-removal** evaluation on the **measured** trade set:
it does not re-run the Strategy Tester. Removing an entry can change the timing of a later one (the
EA re-enters the same bar after a stop-out), so the filtered figures are an approximation, labelled
as such. This approximation can only flatter the result if anything, and the result still fails.

---

## 8. Evidence boundary — what was RUN vs what was READ

**RUN on this host**
- `tools/mql5_concentration_fix.py` over `docs/multi_year_volexpansion/*.htm` (§3 numbers).
- A headless MQL5 bar export (`src/mql5bots/respec/data/ExportBars.mq5`) through the bundled Wine +
  MetaEditor/terminal, producing `src/mql5bots/respec/data/gbpjpy_h1_bars.csv` (49,713 real H1 bars)
  from the same MT5 history the tester used.
- `src/mql5bots/respec/vol_expansion.py` — parse, join, features, separation, ReSpec (§2, §4).
- `tests/test_fix_vol_expansion.py` — 16 tests, all pass (§8 commands).

**READ, not run**
- The archived Strategy Tester reports themselves — **no new tester run was performed**; the trades
  are the earlier wave's measured output.
- The cost constant **22.2 bps** — applied as the programme's measured mean, not re-derived here.
- `GBPUSD = 1.27` — a documented conversion for the cost overlay only; the verdict is insensitive to
  it (the realised book is negative with **no** overlay at all).

**NOT MEASURED (explicit refusals)**
- Any realised winner: none exists in 107 trades over six years → every realised-book AUC is `None`.
- Realised-book concentration: `None` (no realised winner) — a refusal, never a pass.

---

## 9. Reproduce

```bash
cd ~/knowledge/mql5-bots

# 1. the concentration audit (realised vs carried), the §3 table
.venv/bin/python tools/mql5_concentration_fix.py "docs/multi_year_volexpansion/*.htm"

# 2. the attribution, the frozen ReSpec record and the derived verdict (§2, §4)
PYTHONPATH=".:src" .venv/bin/python -m mql5bots.respec.vol_expansion

# 3. the unit tests (16)
.venv/bin/python -m pytest tests/test_fix_vol_expansion.py -ra
```

**Cross-module note (reported, not fixed — not this unit's file):**
`tests/test_fix_gold_trend.py::test_the_gate_needs_both_positive_years_and_a_positive_realised_net`
fails on the current tree (`gate_verdict(...)["passed"] is False`, expected `True`). Reproduce with
`.venv/bin/python -m pytest tests/test_fix_gold_trend.py -ra`. That file belongs to unit F2.
