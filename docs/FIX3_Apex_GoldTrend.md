# FIX3 — Apex_GoldTrend (K1): the CHURN defect, fixed and re-measured

**Unit K1, WAVE_FIX3. Owns `mql5/Apex_GoldTrend.mq5` and nothing else.**

**Result: `fixed` (contract) / `improved-not-passing` (substantive).** The measured churn class is
eliminated — entries after a stop-out inside the SAME H4 signal bar go **444 → 0** — the realised
six-year loss shrinks **−959.14 → −324.43**, and the TEST realised book flips from **−129.59** to
**+54.49**. The bot is **still not profitable** on DEV and still fails its DEV gate. Fixing a defect
removes a reason the bot could not win; it does not supply an edge.

---

## 1. The measured lead (re-derived, not restated)

From unit G2's own record (`out/wave_fix2/G2.json`) and its tester grid (`docs/g2_tp_fix`), the
*unmodified-by-K1* book is a churn book. Re-derived here from the report deals table:

| churn metric (realised book, 2020–2024) | measured |
|---|---|
| realised trades / winners | 1 629 / 762 |
| realised net | **−959.14** |
| **median holding** | **3.0 minutes** |
| max entries in one clock hour | **18** — hour **2023-04-12 18:00**, *all 18 stopped out at the same price 2007.66* |
| entries after a stop-out in the **same H4 signal bar** | **444** |
| payoff ratio (mean win / |mean loss|) | **1.0815** (24.19 / 22.36) |

Every one of those 18 entries closed at the *same* price. That is not a strategy trading; it is an
EA re-arming the same level.

## 2. The structural cause

The signal is read from the last **CLOSED** H4 bar (`close = iClose(sym, H4, 1)`,
`close > highestHigh`), so the armed condition is **constant for every tick of the forming H4 bar**.
After a stop-out at `close − stopDistance` the EA re-arms the **same** level from the **same** closed
bar and re-enters at a price already sitting on it, so the next wiggle stops it out again — for the
rest of the bar. This is the **same churn class unit G1 fixed in `Apex_FadeExtreme`** (same-hour
stop-outs 2 599 → 0).

## 3. The fix (pre-registered, nothing tuned)

`OnTradeTransaction` arms `g_blockSignalBar` with the current H4 signal bar when a deal closes with
`DEAL_REASON_SL`. `OnTick` refuses a **new entry** while `closedBar == g_blockSignalBar`.

- A **take-profit** or the **F4 `maxhold`** exit arms nothing.
- The block lifts by itself when the next H4 bar closes, so **at most one signal bar is ever skipped**.
- **No parameter is introduced or tuned.** The G2 mirrored take-profit and the F4 boundary exit are
  kept; the entry signal (the unfiltered Donchian breakout) is untouched.

**Compile** (`bash ~/knowledge/mt5-install/compile_mql5.sh mql5/Apex_GoldTrend.mq5`):

```
Result: 0 errors, 0 warnings, 1249 ms elapsed, cpu='X64 Regular'
```

(The script exits 1 even on success; the log's `Result:` line is the signal.)

## 4. The realised book (never the tester's reported net)

Both books are **real Strategy Tester runs** (XAUUSD H4, 1-minute-OHLC bars, leverage 1:1, deposit 10 000
USD, one run per year 2020–2024). The **fixed** book is this unit's grid (`docs/k1_churn_fix`); the
**baseline** is the unmodified-by-K1 bot's own G2 grid (`docs/g2_tp_fix`), read from disk. `end of
test` deals are CARRIED, never counted as profit.

| window | baseline realised | baseline net | fixed realised | fixed net |
|---|---|---|---|---|
| DEV 2020–2022 | 869 | −829.55 | 639 | −378.92 |
| TEST 2023–2024 | 760 | −129.59 | 549 | **+54.49** |
| ALL 2020–2024 | 1 629 | −959.14 | 1 188 | −324.43 |

Per year (realised net, baseline → fixed): 2020 **+57.22 → +333.28**, 2021 **−927.14 → −760.28**,
2022 **+40.37 → +48.08**, 2023 **−360.90 → −237.18**, 2024 **+231.31 → +291.67**. Positive years
3/5 both. Stop exits **722 → 286**; take-profit exits **900 → 905**; maxhold **2 → 2**.

## 5. The churn, before and after

| churn metric | baseline | fixed |
|---|---|---|
| median holding | 3.0 min | **51.2 min** |
| entries after a stop-out in the same H4 signal bar | **444** | **0** |
| signal bars with more than one entry | 122 | 73 |
| the 2023-04-12 18:00 hour | 18 entries (all `sl`) | **0 entries** |
| max entries in one clock hour | 18 (all `sl`) | 18 (all `tp`) |
| payoff ratio | 1.0815 | 0.5593 |

**Two honest readings on that table.**

1. The **forbidden pattern is eliminated** (444 → 0), and the specific 18-stop-out hour is gone.
2. The **payoff ratio DROPS** (1.0815 → 0.5593). This is not a regression in disguise: the trades
   the guard removes are *small-magnitude losses* (mean loss 22.36 → 42.48), so removing them raises
   the average loss while raising the net. The headline is the **net**: −959.14 → −324.43.
3. **Residual churn, disclosed.** The fixed book's worst clock hour is now **2024-07-05 18:00: 18
   entries, all `tp`**, all at the same price 2385.07, holds 1–480 s, P&L ±0.03…3.75. That is a
   *different* exit (take-profit, not stop) and the pre-registered rule **deliberately does not arm
   on it** — arming on TP would be a second, un-pre-registered change. It is recorded here as a
   finding for a future unit, not fixed.

## 6. Gate, verdicts, and what is NOT claimed

The gate is pre-registered and tests **improvement**, not profitability:

> FIXED, on the TEST realised book: (a) the churn is eliminated — 0 entries after a stop-out in the
> same H4 signal bar; (b) the fixed realised net BEATS the unmodified-by-K1 bot on the SAME window;
> (c) no single winner makes the book (concentration < 1.0); (d) the fixed book still realises trades.

**Gate: PASS.** The baseline was recorded through `ReSpec.record_baseline_test`, so the contract
derives **`fixed`** (improvement **+184.08 USD** on TEST). The **substantive** reading is
**`improved-not-passing`**: the full six-year realised book is **still negative** (−324.43), DEV still
fails its gate (−378.92), and only 1 of 2 TEST years is positive. **`fixed` is not a profitability
claim.** Launchable: **no.**

## 7. Disclosure and evidence boundary

**No window in this programme is virgin.** Both DEV (2020–2022) and TEST (2023–2024) were read by
earlier waves — the **baseline here IS G2's own grid on them**. The protocol is a **discipline**
(freeze the rule before reading the fixed book), not a claim of uncontaminated out-of-sample data.
The baseline is the unmodified-by-K1 bot on the SAME symbol/period (XAUUSD H4), SAME history, SAME
leverage and deposit; its reports are **read from disk, not re-derived**.

RUN HERE: the report parse, the realised/carried split, the churn counts, the source verification,
the frozen `ReSpec` record and the gate arithmetic. The Strategy Tester grids are read, not re-run.
`None` means NOT MEASURED, never 0.0. The record is `out/wave_fix3/K1.json`.

### Evidence commands

```
bash ~/knowledge/mt5-install/compile_mql5.sh mql5/Apex_GoldTrend.mq5
bash ~/knowledge/mt5-install/tester_lock.sh bash ~/knowledge/mt5-install/run_spec_grid.sh \
     Apex_GoldTrend XAUUSD 240 k1_churn_fix 2020 2024
PYTHONPATH=$PWD:$PWD/src /usr/bin/python3 -m mql5bots.respec.k1_gold_trend
/usr/bin/python3 -m pytest tests/test_fix3_gold_trend.py
```
