# FIX — Apex_GoldTrend (XAUUSD H4): the boundary artifact, the attribution, and a re-spec that fails

**Unit:** F2 of `WAVE_FIX`.
**Owns:** `mql5/Apex_GoldTrend.mq5` · `src/mql5bots/respec/gold_trend.py` · `docs/FIX_Apex_GoldTrend.md` ·
`tests/test_fix_gold_trend.py`. (The package file `src/mql5bots/respec/__init__.py` already existed,
written by a sibling unit; it is used as-is, not modified.)
**Frozen contracts used, never rebuilt:** `harness/fix_contract.py` (`ReSpec`),
`harness/feature_separation.py` (`separation`), `harness/evaluate.py` (`run_e2e`, the gate).
**Grounding:** every number below came from a command run on this host. Reproduce with §8.
`None` means NOT MEASURED, never `0.0`.

---

## 1. The reported profit was a boundary artifact — and the fix already applied

The bot's archived grid reported **+836.36** over 2020–2024. Scored on the **realised** book
(a deal the *strategy* closed) with boundary-closed deals (comment `end of test`) treated as
**carried, never profit**, the same grid is a **−3 715.18 realised loss**:

```
report                    grid                  year  decl realisd carried  realised$  carried$  reported$
Apex_GoldTrend_2020.htm   multi_year_goldtrend  2020    17     16      1     -545.86   1492.09    946.23
Apex_GoldTrend_2021.htm   multi_year_goldtrend  2021     7      6      1     -374.05    119.72   -254.33
Apex_GoldTrend_2022.htm   multi_year_goldtrend  2022    65     65      0    -1792.94      0.00  -1792.94
Apex_GoldTrend_2023.htm   multi_year_goldtrend  2023     7      6      1     -441.55    754.08    312.53
Apex_GoldTrend_2024.htm   multi_year_goldtrend  2024    46     45      1     -560.78   2185.65   1624.87
Apex_GoldTrend_2024.htm   f4_exit_fix           2024   157    156      1     -140.79      2.40   -138.39
```

The 2024 line is the whole story. **Pre-fix** the year reports **+1 624.87** on a realised
**−560.78** — the difference is one position the *tester* closed at the calendar boundary.
**After the F4 boundary-exit fix** (already in the EA — this unit builds on it and does **not**
revert it) the same year reports **−138.39** on a realised **−140.79**: a realised loss, and no
material carry. The fix converted a manufactured winner into an honest loser.

**Every realised trade in 2020–2024, pre-fix, lost money. All 138 of them. Zero winners.** The
reported profit existed only as carried mark-to-market.

## 2. Attribution — does any entry feature separate the winners from the losers?

Features are computed from the archived reports (per-trade rows) **joined to the real XAUUSD H4
entry bar**, read from the MT5 terminal history (`.hcc` M1 blocks resampled to H4; validated — the
2024-01-03 16:00 bar opens at **2041.01**, the report's own entry price). `separation()` is the
frozen contract, run on `(features, win/loss)`.

### 2a. The DEV window's realised book is SINGLE-CLASS — nothing separates

DEV = 2019–2022 (the protocol window). The only GoldTrend reports on file for DEV are the pre-fix
2020–2022 runs.

| feature | AUC | win | loss |
|---|---|---|---|
| hour, weekday, session, direction, holding_bars | **NOT MEASURED** | 0 | 87 |
| atr20, atr20_bps, breakout_atr | **NOT MEASURED** | 0 | 87 |
| stop_dist_bar, stop_dist_bar_bps | **NOT MEASURED** | 0 | 87 |
| trend_align, trend_above | **NOT MEASURED** | 0 | 87 |

**87 realised trades, 0 winners.** `separation()` returns `None` for every feature: a single-class
sample has no separation to measure, and `None` is a refusal, not `0.5`. **No DEV-window evidence
can motivate a re-spec.** This is the cleanest finding in the unit.

### 2b. Pooled archived realised book — features DO separate, but only on the TEST years

Pooling *all* archived reports as instructed (`docs/multi_year*/` + `docs/f4_exit_fix/`) — n=294
realised trades, **17 winners**:

| feature | AUC | \|AUC−0.5\| | win | loss |
|---|---|---|---|---|
| holding_bars † | 0.943 | 0.443 | 17 | 277 |
| **trend_align** | **0.730** | 0.230 | 17 | 277 |
| **direction** | **0.719** | 0.219 | 17 | 277 |
| hour | 0.300 | 0.200 | 17 | 277 |
| session | 0.313 | 0.187 | 17 | 277 |
| weekday | 0.671 | 0.171 | 17 | 277 |
| atr20 | 0.657 | 0.157 | 17 | 277 |
| stop_dist_bar | 0.657 | 0.157 | 17 | 277 |
| trend_above | 0.636 | 0.136 | 17 | 277 |
| breakout_atr | 0.628 | 0.128 | 17 | 277 |
| stop_dist_bar_bps | 0.565 | 0.065 | 17 | 277 |
| atr20_bps | 0.561 | 0.061 | 17 | 277 |

† `holding_bars` is **excluded** from any pre-registration: it is a *consequence* of the outcome
(a winner is a trade that was not stopped out early), not knowable at entry.

**Every one of the 17 winners is from the F4-fixed 2024 report — i.e. from the TEST window.** The
separation is real but it is measured on data that includes the evaluation window. That is a
defect in the *evidence*, not in the statistic, and it is stated plainly in §6 rather than hidden.

## 3. The pre-registered re-spec

`ReSpec(bot_id="Apex_GoldTrend", dev=("2019-01-01","2022-12-31"), test=("2023-01-01","2024-12-31"))`.
The contract refuses a test window that overlaps DEV and refuses any test result before the rule is
frozen; `verdict()` is derived, never declared.

| field | value |
|---|---|
| **rule** | Donchian breakout taken **ONLY with the 200-period trend** (buy above the SMA200, sell below it); stop = 1.5·ATR; F4 maximum-holding exit at 24 bars; one position. |
| **params** | `{lookback: 20, atr_mult: 1.5, trend_period: 200, max_holding_bars: 24, cost_bps_per_side: 22.2}` |
| **attribution** | the §2b separation dict; motivating features `trend_align` (0.730) and `direction` (0.719); `holding_bars` recorded as excluded |

The rule changes **nothing but the entry filter** — the Donchian entry, the ATR stop and the F4
holding exit are the frozen mechanism. It is the direct reading of the two strongest
entry-knowable separators: *the winners were the trades taken with the 200-period trend.*

## 4. Out-of-sample evaluation — the realised net, at the measured cost

Cost: **22.2 bps of traded notional per side** (the measured model's mean, `dccsignals/costs_impl.py`;
`bps` is the cost of ONE position change — **not** the flat 5 bps). Mapped to `run_e2e`'s `spread` as
`spread = mean_price × bps / 10000`, so each side pays 22.2 bps of notional. The harness's final
mark-to-market is split out as CARRIED by a mirror of `run_e2e` (parity-verified, §8).

**DEV (2019–2022), read first:**

| year | realised net | trades | wins |
|---|---|---|---|
| 2019 | +33.26 | 13 | 5 |
| 2020 | +39.87 | 14 | 5 |
| 2021 | −122.35 | 8 | 1 |
| 2022 | −229.43 | 11 | 0 |
| **total** | **−278.65** | 46 | 11 |

Gate: **2 of 4 years positive (need 3), net not positive → FAIL.** (Sharpe −1.202.)

**TEST (2023–2024), read ONCE:**

| year | realised net | trades | wins |
|---|---|---|---|
| 2023 | −12.10 | 11 | 5 |
| 2024 | −179.38 | 11 | 2 |
| **total** | **−191.48** | 22 | 7 |

Gate: **0 of 2 years positive (need 2), net not positive → FAIL.** (Sharpe −1.591, PSR 0.010.)
Carried net = 0.00 (no position open at the boundary).

The re-spec loses at **every** cost level, including **zero** — so this is not a cost artefact, it is
negative alpha:

```
bps/side |  DEV realised_net  DEV yrs+ |  TEST realised_net  TEST yrs+
     0.0 |          -105.89          2 |            -85.65          1
     5.0 |          -144.80          2 |           -109.48          1
    11.1 |          -192.27          2 |           -138.56          1
    22.2 |          -278.65          2 |           -191.48          0
```

## 5. Derived verdict

```
ReSpec.verdict() -> "still-losing"
```

Derived from the recorded TEST measurement (`gate_passed=False`, `total_return<0`), not declared.
The trend filter — the only entry-knowable separation the data offered — does **not** turn this
signal into a positive-alpha one, on either window. The fleet brief's expectation holds: a signal
with a negative information ratio is not re-specced into a winner by adding the filter the
evaluation window likes.

## 6. Disclosure (required)

**No window here is virgin.** Both the DEV (2019–2022) and TEST (2023–2024) windows have been read
before, by earlier waves. The DEV/TEST split is a **discipline** — the rule is frozen before the
TEST window is read once — **not** a claim of uncontaminated data. Two specific limitations, stated
plainly rather than left for a reader to infer:

1. The DEV realised book (§2a) is **single-class**, so the separation that motivated the re-spec
   (§2b) is measured on a pool that **includes the TEST years**. The re-spec's attribution evidence
   is therefore **not** clean out-of-sample.
2. The evaluation is the **Python reference** mechanism on real XAUUSD H4 bars through the frozen
   harness — **not** the compiled `.ex5` inside MT5's Strategy Tester. It is a reference simulation,
   not a broker-fill measurement.

## 7. Evidence boundary — what was RUN vs what was READ

- **RUN:** parsed the MT5 terminal `.hcc` M1 history and resampled to H4; parsed the archived
  report Deals tables; executed `separation()` and `run_e2e()` (the frozen contracts); evaluated the
  re-spec on real bars at DEV then TEST; ran a parity-checked mirror of `run_e2e` to split realised
  from carried.
- **READ:** the archived reports' numbers (as data) and the MT5 `.hcc` history (as data). No report
  was re-run; no Strategy Tester grid was launched.
- **CLAIM:** the realised/carried table (§1), the AUC tables (§2), and the re-spec's DEV/TEST
  realised nets and derived verdict (§4–5).
- **NOT CLAIMED:** any broker-fill measurement, any live-trading result, a virgin split, or that the
  re-spec works.
- `None` is NOT MEASURED, never `0.0`.

## 8. Reproduce

```bash
cd ~/knowledge/mql5-bots

# the full attribution + evaluation report (every number in this document)
PYTHONPATH=src:. python3 -m mql5bots.respec.gold_trend

# the frozen contract's own tests + this unit's tests
python3 -m pytest tests/test_fix_gold_trend.py tests/test_fix_contract.py \
                  tests/test_feature_separation.py tests/test_gold_trend_ea.py

# the pre-existing measurement tool, for the §1 realised/carried split (independent cross-check)
python3 tools/mql5_concentration_fix.py "docs/multi_year_goldtrend/*.htm" "docs/f4_exit_fix/*.htm"
```

The `.hcc` history path is `~/Library/Application Support/net.metaquotes.wine.metatrader5/drive_c/
Program Files/MetaTrader 5/Bases/MetaQuotes-Demo/history/XAUUSD` (override with `history_dir=`).

## 9. Why there is no MQL5 port

The brief ports a re-spec to MQL5 **only if it clears the gate**, and then it must compile 0 errors.
This re-spec **fails** the gate on the TEST window (0 of 2 years positive, realised net −191.48), so
**no port is made** — and `mql5/Apex_GoldTrend.mq5` is left **unmodified**, preserving the F4
boundary-exit fix this unit was told to build on and not revert. Manufacturing a port here would be
exactly the defect the programme exists to prevent.

## 10. Corpus notes (reported, not repaired — not owned here)

- **Filename collision.** `docs/multi_year_goldtrend/Apex_GoldTrend_2024.htm` (pre-fix) and
  `docs/f4_exit_fix/Apex_GoldTrend_2024.htm` (post-fix) share a basename and differ only by grid:
  **+1 624.87 reported / −560.78 realised** versus **−138.39 reported / −140.79 realised**. Any tool
  that keys a cell on the basename alone merges the two. `tools/mql5_concentration_fix.py` keys on
  the grid and additionally reports them as `1 duplicate (bot, year) cell from overlapping grids`
  (verified: passing both files yields two distinct rows and the duplicate note), and
  `tools/report_realised.py` renders per-report, so neither is silently wrong — but the collision is
  a live corpus hazard, recorded here rather than left implicit. This module keys on the grid too.
- **Reader scope.** `tools/mql5_concentration_fix.parse_report` exposes per-trade profit/commission/
  swap/comment but not the entry time/price or the `in`/`out` pairing, so this unit re-parses the
  Deals table locally rather than editing a tool it does not own.
- **Data gap.** There is no GoldTrend **2019** report and no **F4-fixed** report for any DEV year, so
  the DEV window cannot be evaluated on the current (F4-fixed) mechanism from archived evidence. That
  gap is why §2a is single-class.
