# F4 — the boundary-exit fix for Apex_GoldTrend (and what it re-measured)

**Unit:** L1 of the `WAVE_LIST` wave.
**Owns:** `mql5/Apex_GoldTrend.mq5` · `docs/F4_EXIT_FIX.md`.
**Supporting test change:** `tests/test_gold_trend_ea.py` (the fleet's existing per-EA contract for
this bot; the manifest allocates no *new* test file to L1).
**Grounding:** every number below came from a command run on this host. Reproduce with the commands
in §9. Nothing here is estimated.

---

## 1. The defect, as it was measured

Unit E9 (`tools/mql5_concentration_fix.py`) found that in **28 of the 34 winning report cells** the
year's *top winner* was a deal the **Strategy Tester** closed at the end of the test window — the
deal's closing comment is `end of test` — not a trade the strategy exited. Those are *carried*
mark-to-market positions, not realised trades.

For `Apex_GoldTrend` on the archived 2020–2024 grid the effect is the whole story:

```
BOT GRID YEAR DECL CLOSED REAL CARR REALISED$ CARRIED$ REPORTED$ SHARE
Apex_GoldTrend multi_year_goldtrend 2020 17 17 16 1 -545.86 1492.09 946.23 NOT MEASURED
Apex_GoldTrend multi_year_goldtrend 2021 7 7 6 1 -374.05 119.72 -254.33 NOT MEASURED
Apex_GoldTrend multi_year_goldtrend 2022 65 65 65 0 -1792.94 0.00 -1792.94 NOT MEASURED
Apex_GoldTrend multi_year_goldtrend 2023 7 7 6 1 -441.55 754.08 312.53 NOT MEASURED
Apex_GoldTrend multi_year_goldtrend 2024 46 46 45 1 -560.78 2185.65 1624.87 NOT MEASURED
```

2024 is the clearest case: the report shows a **+1 624.87** net, but **+2 185.65 of that is a single
carried position** the calendar closed, sitting on a **−560.78 realised loss**. The year looks
profitable; it is not.

The cause is mechanical, not stochastic: the unfiltered Donchian breakout has **no exit that fires**
— it holds until an opposite breakout or the stop. A position that never reaches either is still open
when the window ends, and MT5 force-closes it. The exit that "closes" the trade is the tester, not
the strategy.

## 2. The fix (F4)

`mql5/Apex_GoldTrend.mq5` gains **one deterministic exit**, added without touching the entry signal:

| Added | What it does |
|---|---|
| `input int InpMaxHoldingBars = 24;` | A **maximum holding period**. A position held ≥ 24 H4 bars is closed on strategy logic. |
| `bool AnyOwnPositionOverdue` | Age is measured in **closed bars** since `POSITION_TIME` (`iBarShift`), so the exit is deterministic and calendar-independent — never wall-clock seconds. |
| `void FlattenAll(const string reason)` | The **close-only path** (mirrors `Risk_Governor.mq5` / `News_Guard.mq5`). A close is not an entry, so it does not go through the stop-requiring `SendEntry` wrapper and sets no new stop. It writes a **strategy comment** on the deal. |
| `OnTick` call | Runs **before** the entry gate: a tripped hard limit blocks entries, it must never block an exit. |
| `OnInit` bound | `InpMaxHoldingBars < 1` is rejected (`INIT_PARAMETERS_INCORRECT`). |
| `OnDeinit` close | Best-effort *close-before-boundary* (`FlattenAll("boundary")` when `MQL_TESTER`). **Measured not to preempt the tester boundary — see §6.** |

This is a **hold-rule** change, **not a signal filter**: the entry condition (the unfiltered Donchian
breakout) is untouched, so the signal-vs-instrument experiment the bot exists to isolate is preserved.
The header comment now says so explicitly.

## 3. TDD — the RED, then the GREEN

The fleet's per-EA contract (`tests/test_gold_trend_ea.py`) was extended **first**, then run against
the unmodified EA:

```
$ /usr/bin/python3 -m pytest tests/test_gold_trend_ea.py -ra
FAILED tests/test_gold_trend_ea.py::test_order_send_is_confined_to_the_entry_and_flatten_paths
FAILED tests/test_gold_trend_ea.py::test_the_ea_declares_a_maximum_holding_period_input
FAILED tests/test_gold_trend_ea.py::test_the_ea_has_a_close_only_flatten_path
FAILED tests/test_gold_trend_ea.py::test_the_holding_period_is_measured_in_bars_since_entry
FAILED tests/test_gold_trend_ea.py::test_on_tick_closes_an_overdue_position_before_it_can_be_carried
FAILED tests/test_gold_trend_ea.py::test_the_holding_period_bound_is_validated_in_oninit
6 failed, 29 passed, 1 skipped in 0.24s
```

Every RED is an `AssertionError` for the right reason (missing input, missing `FlattenAll`, missing
`POSITION_TIME`/`iBarShift`, `OnTick` not calling the close path, no `OnInit` bound) — no import error
and no missing-file error. After the implementation:

```
$ /usr/bin/python3 -m pytest tests/test_gold_trend_ea.py -ra
35 passed, 1 skipped in 0.14s
```

The one skip is the opt-in Wine/MetaEditor compile test; the compile was run directly (§4).

## 4. Compile (real MetaEditor under Wine)

```
$ bash ~/knowledge/mt5-install/compile_mql5.sh mql5/Apex_GoldTrend.mq5
== Apex_GoldTrend.mq5
 Result: 0 errors, 0 warnings, 939 ms elapsed, cpu='X64 Regular'
 ok compiled: 0 errors, 0 warnings -> Apex_GoldTrend.ex5 ( 20K)

$ shasum -a 256 mql5/Apex_GoldTrend.ex5
7a6709ef3221ed634529bbe8e53486ec0d04d79bd8c3da81bcf127802a7a4ec5
```

The binary was deployed to the tester's expert path and run from there.

## 5. Re-measurement — ONE grid year, XAUUSD H4, 1-minute-OHLC bars, 1:1

```
$ bash ~/knowledge/mt5-install/run_spec_grid.sh Apex_GoldTrend XAUUSD 240 f4_exit_fix 2024 2024
 Apex_GoldTrend -- XAUUSD, period=240min, 1-minute-OHLC bars, leverage 1:1, 2024-2024
 YEAR TRADES NET PF 1-TRADE%
 2024 157 -138.39 0.95 17%
```

Parsed from the `.htm` report itself (`tools/mql5_concentration_fix.py`):

```
BOT GRID YEAR DECL CLOSED REAL CARR REALISED$ CARRIED$ REPORTED$ SHARE VERDICT
Apex_GoldTrend f4_exit_fix 2024 157 157 156 1 -140.79 2.40 -138.39 0.1719 reject

 cells with a winner ..................... 1
 ...whose TOP winner is CARRIED .......... 0
 boundary-closed deals ('end of test') ... 1 (winners: 1)
 strategy-closed winners ................. 17
 reported net over all deals ............. -138.39 USD
 of which CARRIED (boundary-closed) ...... 2.40 USD
 realised net ............................ -140.79 USD
```

### Before / after (same instrument, same year)

| 2024, XAUUSD H4 | reported net | carried | realised net | top winner carried? |
|---|---:|---:|---:|---|
| **before** (archived, `multi_year_goldtrend`) | **+1 624.87** | +2 185.65 | −560.78 | **yes** |
| **after** (`f4_exit_fix`) | **−138.39** | +2.40 | **−140.79** | **no** |

The exit fires: **156 of 157 deals are now closed by the strategy** (the `maxhold` comment on the
closing deals proves it), the top winner is **no longer carried** (share 0.1719, realised), and the
year is reported as the **loss it actually is**. The report stops overstating profit.

## 6. The residual carry — measured, explained, not hidden

**One** deal is still boundary-closed: `+2.40`, a 0.03-lot sell opened `2024.12.30 16:00` and
force-closed by the tester at `2024.12.30 23:58:59`. It is the *last* position, opened **one bar
before the data ends**. This is not a bug in the fix; it is a boundary the EA cannot see:

- With a maximum holding period of **N** bars, any position opened in the **final N bars** of the
 window is still open when the window ends. Here the final position is **one bar old** at the
 boundary, so **any N ≥ 2 leaves exactly one carried deal.** Only N = 1 (hold a single bar) would
 clear it — a different strategy, not a fix.
- The *close-before-boundary* alternative was **tested and does not fire**: the tester's journal shows
 `deinit reason=1` at the boundary and **no close attempt was logged**, i.e. MT5 force-closes the
 position **before** `OnDeinit` runs. The EA is given no test-end boundary and no post-boundary tick,
 so it cannot act on one. This is reported as a **measured negative result**, not papered over.

The residual is `+2.40` on 157 trades and is **not** the year's top winner — the defect that mattered
(a boundary deal being the year's winner and flipping its sign) is gone. But "no position is carried"
is **not fully achieved**, and that is stated here rather than claimed.

## 7. Evidence boundary

**Implemented and exercised (real tester run):** the maximum-holding-period exit, the close-only
`FlattenAll` path, the `OnTick` ordering (exit before the entry gate), and the `OnInit` bound — all
compiled and run on XAUUSD H4 1-minute-OHLC bars for 2024.

**Implemented but NOT exercised:** the `OnDeinit` close-before-boundary. It is dead on this host's
tester (the force-close wins the race, §6). It is retained only as a live/visual-mode removal safety
close, and it makes **no** claim about the tester boundary.

**NOT exercised:** any year other than 2024; any instrument other than XAUUSD; leverage other than
1:1; any optimisation (the run is a single pre-registered configuration). One grid year is one cell,
not a grid — the `f4_exit_fix` grid has **1 distinct year**, so the E9 gate (`≥ 4 of 6` years) is
**NOT MEASURED** for it.

**Observed, out of scope, not fixed:** the run's journal shows repeated
`failed market sell 0.03 XAUUSD sl: 2635.69 [Invalid stops]` / `entry send failed retcode=10016` on
2024.12.06 — a **pre-existing** edge case in the entry path (a sell whose `close + stopDistance` stop
goes invalid when price moves before the fill). It predates this change and is reported, not repaired.

## 8. Non-claims

- **No performance claim of any kind.** The realised net is **negative** (−140.79). This bot is a
 measured loser and is not listable as a strategy.
- No revenue, no customers, no AUM, no latency figure, no "outperforms", no "institutional-grade".
- The one grid year is a single cell. Nothing here transfers to other years or instruments.

## 9. Reproduce

```bash
cd ~/knowledge/mql5-bots

# the contract (RED before the fix, GREEN after)
/usr/bin/python3 -m pytest tests/test_gold_trend_ea.py -ra

# compile with the real MetaEditor under Wine
bash ~/knowledge/mt5-install/compile_mql5.sh mql5/Apex_GoldTrend.mq5

# one grid year: XAUUSD H4 1-minute-OHLC bars, 2024, leverage 1:1
bash ~/knowledge/mt5-install/run_spec_grid.sh Apex_GoldTrend XAUUSD 240 f4_exit_fix 2024 2024

# realised vs carried, read from the .htm report
/usr/bin/python3 tools/mql5_concentration_fix.py "docs/f4_exit_fix/*.htm"
```

Measured on this host:

```
/usr/bin/python3 -m pytest tests/test_gold_trend_ea.py -ra
 RED (before the fix): 6 failed, 29 passed, 1 skipped in 0.24s
 GREEN (after): 35 passed, 1 skipped in 0.14s
/usr/bin/python3 -m pytest
 1 failed, 1429 passed, 6 skipped, 1 xfailed in 29.87s
```

The single full-suite failure is **not** in this unit's paths: it is
`tests/test_demo_spec.py::test_the_on_chart_overlay_is_still_not_implemented_in_mql5`, caused by
`mql5/panel/RiskGovernancePanel.mq5` (unit L4's file), which declares `POSITION_SL`/`POSITION_TP`/
`POSITION_PRICE_OPEN` while L8's spec still says the overlay is not implemented.
