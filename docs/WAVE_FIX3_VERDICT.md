# WAVE_FIX3 — the verdict

**This wave moved the bots for the first time — materially — and it repaired four defects in the
instrument that had been distorting every number.** No bot is launchable yet, and the reason is now
stated precisely rather than inferred.

## The bots

| Bot | The defect, measured | The fix | Realised before → after | Verdict |
|---|---|---|---|---|
| **`FadeExtreme`** | the G1 fix closed the same-hour re-entry, but **the defect survived one signal bar later** — the stop-out bar becomes the next hour's signal bar and re-arms the fade into the move that just stopped it out | guard extended to the stop-out bar | **−421.21 → +366.79** · IR **−0.1924 → +0.1768** · forbidden pattern **1,070 → 0** | `fixed` (TEST gate PASS, beats baseline, **beats buy-and-hold by +9.24 pp**) — **but DEV fails (1/4), so not launchable** |
| `GoldTrend` | median hold **3.0 min**; one clock hour with **18 entries all stopped at the identical price**; **444** re-entries inside the same H4 signal bar a stop-out just happened on | block re-entry while the closed bar is the stop-out bar | **−959.14 → −324.43** · TEST **−129.59 → +54.49** · same-bar re-entries **444 → 0** · median hold **3.0 → 51.2 min** | `fixed` / substantive `improved-not-passing` |
| `SessionBreak` | **one price exit and one clock exit**: 818 of 1,401 exits were full stops with **ZERO winners**; the 583 clock exits were the only winners, all stamped at exactly 5.00 h | the mirrored take-profit on the same single `OrderSend` | **−720.54 → −364.70** · exit mix stop 818/target **0**/clock 583 → stop 667/target **646**/clock 88 · **all 646 target fills winners** · win rate 34.6% → **49.1%** | `still-losing` (fails TEST; ties/loses buy-and-hold by −0.06 pp) |
| `VolExpansion` | the 1R take-profit multiplies round trips **85 → 475 (×5.59)** | *none admissible* | raw net **+1,521.04** — **and net-after-cost −5,160.33 vs the baseline's −4,007.78**, IR **−1.905** | **`still-losing`** |
| `QuoteLadder` | on the corrected harness it is a **RUIN**: −20.07% DEV / −20.02% TEST. The old **+11.56% PASS was the phantom** | take-profit moved to the stop distance | gross improves **5.3×** (−743.61 → −139.53), **net does not** (−20.02% → −20.18%) | **`still-losing`** |

### Two traps caught by the rules, both on real numbers

**`VolExpansion` is the raw-vs-net trap in pure form.** Its wider take-profit turns the raw net
**positive** (+1,521.04, 5/6 years positive) while making the net *after cost* **worse** than doing
nothing (−5,160.33 vs −4,007.78) and the IR worse still (−1.905). Under the brief's own rule that is
**not an improvement**, and it was **not shipped**. The mechanism is measured: the gate oscillates
around its own threshold, so *any* exit re-fires the signal inside the same expansion. **No exit fixes
this bot.**

**`QuoteLadder` repeats it.** The take-profit improves gross P&L 5.3× and leaves the net unchanged —
turnover absorbs it.

## The decisive finding of the wave

**`FadeExtreme` is a fair bet minus the spread.** Its realised hit rate is **37.62%** against a
**36.97%** break-even and a **39.71%** geometric-fair rate; the implied spread is **0.919 pips** — a
realistic EURUSD spread.

That is the cleanest statement of what this fleet *is*. The rules are not broken and they are not
wrong; they are **uncompensated**. The edge is zero and the cost is real. Fixing the churn and the
cross-hour re-arm removed the *reasons the bot could not win* — and the bot still has no edge, because
there was none to remove.

## The instrument — four defects, all fixed and verified

| Unit | Defect | Result |
|---|---|---|
| **M1** | the gate lacked **"beat the alternative"** — a rule losing by 1150 pp passed it | `strict_verdict()` / `require_beating_alternative` added; **the default path is proven identical** over a 720-state cross-product (0 divergences), so five sibling units' verdicts are untouched |
| **M2** | `run_e2e` **could not price FX** | now books `direction × (price − entry) × lots × contract_size`; `contract_size` defaults to 1.0 = **byte-identical** to the old arithmetic; a silent flat spread now **raises** instead of inventing the result |
| **M3** | `_auc` was **O(n_win·n_loss)** | now **O(n log n)**, **bit-identical** — proved exhaustively over all **14,641** winner/loser pairs of length 0–4, plus randomised tie-dense campaigns and the real 16,877-row book. Measured **208×** faster on one call (1.9057 s → 0.009140 s), **173×** on a full 7-feature separation |
| **M4** | DEV is **total return**, TEST is **raw close** — two different series | aligned view written to a new path; **originals byte-identical** (sha256 of all 95 files asserted). **3 of 16 cluster-window verdicts change SIGN**: C2/TEST (+1.13% PASS → −0.27% FAIL), C4/TEST (−2.43% → +4.46%), C7/DEV (+11.95% PASS → −7.19% FAIL) |

**Two findings inside the fixes are worth more than the fixes.**

1. **M2 found the missing multiplier was switching the bots' risk logic OFF.** Equity never moved, so
   the drawdown and daily-loss gates never fired and the bots took ~**20× the trades**. Corrected
   numbers are **worse**, not better (−0.26% → −34.9%). *The instrument had been hiding a defect by
   mispricing it.*
2. **M3's live-suite failure was the TEST, not the code** — and it was proved rather than assumed. The
   assertion used a **constant** feature and expected `0.5`; the *old* implementation returned `None`
   for a constant too. **No value changed.** The expectation had conflated "does not separate" with
   "is measurable". Corrected to a varying-but-non-separating feature — **no equality check was
   weakened**, and the exhaustive sweep was *added* at the same time.

## What is launchable

**Still the panels and the governance chassis — no bot.** `FadeExtreme` is the closest this fleet has
come: positive over six years, beats buy-and-hold on TEST by **+9.24 pp**, forbidden pattern
eliminated — **and it still fails DEV (1 of 4 years)**, so it stays withheld. That is the honest line:
a bot that passes on one window and fails on the other is not a product.

## Honest gaps

- **`GoldTrend`'s payoff ratio DROPS** 1.0815 → 0.5593 — the trades the churn fix removed were
  small-magnitude losses. The net is the headline; the ratio moves the other way and is reported.
- **Residual churn, not fixed:** the fixed book's worst hour is now 18 `tp` re-entries at one price —
  a *different* exit, and arming on it would be a second, un-pre-registered change.
- **K1's baseline was read from disk** (G2's grid), not re-derived — same symbol, period, history and
  leverage, and labelled.
- **No window is virgin.** Both DEV and TEST were read by earlier waves, and for C6/C8 the long/flat
  lever was chosen *on* the test window.
- **The host OOM-killed tester runs** throughout; every `NO REPORT` year was re-run until present and
  **none was ever read as a result.**
