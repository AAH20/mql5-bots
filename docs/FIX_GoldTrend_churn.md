# F2 — Apex_GoldTrend: the RESIDUAL (take-profit) churn, pre-registered and re-measured

**Unit F2, WAVE_SYSTEM. Owns `mql5/Apex_GoldTrend.mq5` and nothing else.**

**Result: `still-losing`.** The residual churn is a **different animal** from the one K1 fixed. K1's
churn was net-*negative* churn — small-magnitude losses — so removing it improved the net while the
payoff ratio fell. The residual **take-profit** churn is net-*positive* churn — small-magnitude wins —
so the same rule, applied to the opposite exit, **eliminates the forbidden pattern (589 → 0)** and
**worsens the six-year realised net (−324.43 → −936.95)** while the payoff ratio **rises**
(0.5593 → 0.8846). The gate fails; the verdict is `still-losing`. That is the result, reported as
measured. No bot is launchable; this fix does not change that.

---

## 1. The measured lead (re-derived, not restated)

From unit K1's own record (`out/wave_fix3/K1.json`) and its fixed grid (`docs/k1_churn_fix`), the
*unmodified-by-F2* book is the K1 state: the stop-driven churn is gone, but a **second** churn class
remains on the opposite exit. Re-derived here from the report deals table:

| residual-churn metric (K1 realised book, 2020–2024) | measured |
|---|---|
| realised trades / winners | 1 188 / 757 |
| realised net | **−324.43** |
| median holding | **51.2 minutes** |
| **max entries in one clock hour** | **18** — hour **2024-07-05 18:00**, *all 18 `buy`, all closed at the SAME take-profit **2385.07*** |
| entries after a **take-profit** close in the **same H4 signal bar** | **589** |
| entries after a **stop-out** close in the same H4 signal bar | 0 (K1 fixed this) |
| payoff ratio (mean win / \|mean loss\|) | **0.5593** |

Every one of those 18 entries closed at the *same* take-profit price. That is the same defect K1
fixed, on the opposite exit.

## 2. The structural cause (identical in form to K1's)

The signal is read from the last **CLOSED** H4 bar (`close = iClose(sym, H4, 1)`), so **both** the
stop (`close − stopDistance`) and the take-profit (`close + stopDistance`) are **constant for every
tick of the forming H4 bar**. After a take-profit close the EA re-arms the **same** level from the
**same** closed bar and re-enters at a price already sitting on it, so the price keeps touching the
same take-profit level and the EA farms many near-zero round trips at one price — for the rest of the
bar. Same class as the stop churn; the opposite exit.

## 3. The rule (pre-registered BEFORE the F2 book was read — nothing tuned)

Written and frozen in `src/mql5bots/respec/f2_gold_trend.py` **before** this unit's tester grid was
run, and enforced by the frozen contract (`ReSpec.pre_register` → `record_dev` →
`record_baseline_test` → `record_test`; a test result is refused before the rule is frozen — the
"right order"):

> A **take-profit** close (`DEAL_REASON_TP`) arms `g_blockSignalBar` with the current H4 signal bar,
> exactly as a stop-out does; `OnTick` refuses a **new entry** while `closedBar == g_blockSignalBar`.
> The **K1 stop arming is KEPT**. The F4 `maxhold` exit and the boundary exit arm nothing, and the
> block lifts by itself when the next H4 bar closes — at most one signal bar is ever skipped. **No
> parameter is introduced or tuned.** The G2 mirrored take-profit and the F4 boundary exit are KEPT;
> the entry signal (the unfiltered Donchian breakout) is untouched.

**Compile** (`bash ~/knowledge/mt5-install/compile_mql5.sh mql5/Apex_GoldTrend.mq5`):

```
Result: 0 errors, 0 warnings, 857 ms elapsed, cpu='X64 Regular'
```

(The script exits 1 even on success; the log's `Result:` line is the signal.)

## 4. The realised book (never the tester's reported net)

Both books are **real Strategy Tester runs** (XAUUSD H4, 1-minute-OHLC bars, leverage 1:1, deposit 10 000
USD, one run per year 2020–2024). The **F2 fixed** book is this unit's grid (`docs/f2_tp_churn_fix`,
2026-10-14); the **baseline** is the unmodified-by-F2 bot's own K1 grid (`docs/k1_churn_fix`), read
from disk. `end of test` deals are CARRIED, never counted as profit. **The 2022 year returned
`NO REPORT` on the first pass (an OOM kill, not a result) and was re-run until present.**

| window | baseline realised | baseline net | F2 realised | F2 net |
|---|---|---|---|---|
| DEV 2020–2022 | 639 | −378.92 | 363 | **−642.65** |
| TEST 2023–2024 | 549 | **+54.49** | 244 | **−294.30** |
| ALL 2020–2024 | 1 188 | −324.43 | 607 | **−936.95** |

Per year (realised net, baseline → F2): 2020 **+333.28 → +335.28**, 2021 **−760.28 → −938.78**,
2022 **+48.08 → −39.15**, 2023 **−237.18 → −465.53**, 2024 **+291.67 → +171.23**. Positive years
3/5 → 2/5. Exit mix stop **286 → 289**, take-profit **900 → 316**, maxhold **2 → 2**.

## 5. The churn, before and after

| churn metric | baseline (K1) | F2 fixed |
|---|---|---|
| entries after a **take-profit** close in the same H4 signal bar | **589** | **0** |
| entries after a **stop-out** in the same H4 signal bar (K1's rule) | 0 | **0** (kept) |
| entries after **any price close** in the same H4 signal bar | 589 | **0** |
| max entries in one clock hour | 18 (all `tp`) | **2** |
| the 2024-07-05 18:00 hour | 18 entries (all `tp`) | **0 entries** |
| median holding | 51.2 min | **844.7 min** |
| realised trades | 1 188 | 607 |
| win rate | 63.72% | 51.73% |
| payoff ratio | 0.5593 | **0.8846** |

**Three honest readings on that table.**

1. The **forbidden pattern is eliminated** (589 → 0), the K1 stop guard still holds (0), and the
   18-`tp` hour is gone.
2. **The payoff ratio RISES (0.5593 → 0.8846) while the net FALLS.** This is the **exact mirror** of
   the first fix. K1 removed *small-magnitude losses*, so its net rose and its payoff fell. F2 removes
   *small-magnitude wins*, so its payoff rises and its net falls. Both directions are the measurement.
3. **The net is the headline, and it is worse.** Six years: **−324.43 → −936.95**. TEST:
   **+54.49 → −294.30** (an improvement of **−348.79**). The residual churn was where a chunk of the
   book's (still insufficient) profit came from.

## 6. Gate, verdicts, and what is NOT claimed

The gate is pre-registered and tests **improvement**, not profitability:

> FIXED, on the TEST realised book: (a) the residual churn is eliminated — 0 entries after a
> take-profit close in the same H4 signal bar; (b) the F2 realised net BEATS the unmodified-by-F2 bot
> (the K1 state) on the SAME window; (c) no single winner makes the book (concentration < 1.0);
> (d) the F2 book still realises trades.

**Gate: FAIL** — condition (b) fails (the net is *worse* by −348.79 on TEST). The contract derives
**`still-losing`**, and the substantive reading is also **`still-losing`**. `fixed` is not claimed;
nor is any profitability. Launchable: **no.**

**What this establishes.** The residual take-profit churn is **not a defect of the same class** as
the stop-driven churn K1 fixed. It is the same *mechanism* (re-arming a constant, signal-bar-derived
level) but the opposite *sign*: the stop churn farmed losses, the take-profit churn farms (small)
wins. Blocking it is therefore **not an improvement** — it removes net-positive trades. Under the
brief's iron rule (*a lever that improves the RAW return while worsening the NET or the IR is not an
improvement*) the mirror also holds: a lever that removes churn while **worsening the net** is not an
improvement either, and it was **not shipped as one**.

## 7. Disclosure and evidence boundary

**No window in this programme is virgin.** Both DEV (2020–2022) and TEST (2023–2024) were read by
earlier waves — the **baseline here IS K1's own fixed-bot grid on them**. The protocol is a
**discipline** (freeze the rule before reading the F2 book), not a claim of uncontaminated
out-of-sample data. The baseline is the unmodified-by-F2 bot on the SAME symbol/period (XAUUSD H4),
SAME history, SAME leverage and deposit; its reports are **read from disk, not re-derived**.

RUN HERE: the report parse, the realised/carried split, the residual-churn counts, the source
verification, the frozen `ReSpec` record and the gate arithmetic. The Strategy Tester grids are read,
not re-run. `None` means NOT MEASURED, never 0.0. The record is `out/wave_system/F2.json`.

### Cross-module finding (the guard's breadth)

`src/mql5bots/respec/k1_gold_trend.py::verify_source_fix` exposes a boolean named
**`arms_only_on_stop_loss`**, and `tests/test_fix3_gold_trend.py` asserts it. That identifier is now
**a misnomer**: the guard arms on the take-profit too. The check still returns `True` only because it
searches the source for the *token* `DEAL_REASON_SL`, not for the *absence* of other reasons — so it
cannot detect that its own name is no longer true. K1's test was **not** weakened or edited; the
breadth is reported here as the finding. (A future unit should rename it to `arms_on_stop_loss` or
extend it to assert the exact reason set.)

### Evidence commands

```
bash ~/knowledge/mt5-install/compile_mql5.sh mql5/Apex_GoldTrend.mq5
bash ~/knowledge/mt5-install/tester_lock.sh bash ~/knowledge/mt5-install/run_spec_grid.sh \
     Apex_GoldTrend XAUUSD 240 f2_tp_churn_fix 2020 2024
PYTHONPATH=$PWD:$PWD/src /usr/bin/python3 -m mql5bots.respec.f2_gold_trend
/usr/bin/python3 -m pytest tests/test_f2_gold_trend.py
```
