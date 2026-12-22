# FIX3 — `Apex_QuoteLadder` (unit K5): re-measured on the corrected harness, and the next defect

**Verdict: `still-losing`.** Substantive verdict: **`still-losing`** — the fix removes a reason the
bot could not win and does not make it win.

* Record: `out/wave_fix3/K5.json` (derived, never declared).
* Module: `src/mql5bots/respec/k5_quote_ladder.py` · Tests: `tests/test_fix3_quote_ladder.py`
  (15 passed).
* EA: `mql5/Apex_QuoteLadder.mq5` — **`Result: 0 errors, 0 warnings, 1633 ms elapsed,
  cpu='X64 Regular'`** (log `mql5/c_Apex_QuoteLadder.log`, `.ex5` regenerated).

---

## Step 1 — RE-MEASURE (the phantom is gone, so nothing earlier is comparable)

WAVE_FIX unit **G6** repaired `harness.evaluate.run_e2e`: a stop now fills at `min(stop, open)` for a
long and `max(stop, open)` for a short, so a stop can never fill **better** than the stop price.
Before that, a long that gapped past its stop was **paid** `stop − entry` — a phantom gain on a
loser. On the TEST window that made **85 of 138** stop exits "winners" worth **248.9% of the whole
reported net**, and the re-spec *passed* the gate at **+11.56%**. Every earlier `Apex_QuoteLadder`
number was taken under that phantom.

Re-measured on the corrected engine (FRED SP500 daily, cost 22.185 bps/side → **44.37 bps** round
trip; the F6 zero-trade fix is **not** reverted — the bot still trades):

| window | trades | net | maxDD | phantom stop wins | gate |
|---|---|---|---|---|---|
| DEV 2019–2022 | 109 | **−20.07%** | 20.07% | **0 of 75** | FAIL |
| TEST 2023–2024 | 70 | **−20.02%** | 20.02% | **0 of 38** | FAIL |

The re-spec's own corrected book (91 trades, −20.10%, Sharpe −6.32) was already recorded by G6. The
extractor used here is asserted **equal** to the corrected `run_e2e` (trades, pnl list and total
return) — an extractor that diverged from the gate would make the re-measurement meaningless.

**The discrepancy F6 found is now resolved on the record: the +11.56% PASS was the phantom. With the
phantom removed the bot is a RUIN in both windows.**

## Step 2 — THE NEXT DEFECT (measured, not guessed)

With the phantom gone, the corrected book exposes the bot's **exit geometry**:

| | DEV | TEST |
|---|---|---|
| take target (the opposite ladder quote) | **2.25 bps** | **1.59 bps** |
| stop (a full daily σ) | 73.74 bps | 99.39 bps |
| **reward:risk** | **1 : 32.8** | **1 : 62.5** |
| measured round-trip cost | 44.37 bps | 44.37 bps |
| take exits that LOST | 29 of 34 | **27 of 32** |
| take-leg net | −511.44 | **−1023.73** |
| stop exits that won | **0 of 75** | **0 of 38** |
| exits on the bar after entry | 70% | 79% |

**The take-profit is quoted at the opposite ladder level — a constant ~2 bps — which is under 4% of
the measured round-trip cost of 44.37 bps, while the risk is the full daily σ (~76–99 bps). A profit
target that cannot pay for the trade that reaches it is not a profit target.** At a 1:33–1:63
geometry the bot needs a ~97% hit rate; it realises ~7%, and **no stop exit wins at all**.

Root of the ~2 bps figure (reported, **not** this unit's to fix): the ladder's spread is dominated by
the adverse-selection term `(2/γ)·ln(1+γ/k)`, which is **dimensionless** (a constant **1.290770**)
and is added to dollar price units in `src/mql5bots/quote_ladder.py`. On SP500 that is ~4.47 bps —
harmless; on EURUSD at 1.10 it is a **117% spread**. It is recorded in `K5.json` as a cross-module
finding and the file is left untouched.

## Step 3 — THE FIX (pre-registered, structural, nothing tuned)

**Place the take-profit at the STOP DISTANCE from the entry reference (reward:risk ≈ 1:1) instead of
at the opposite ladder quote.** That is the accounting identity *"a target must be able to pay the
trade's own cost"*, expressed as geometry. It introduces **no new numeric parameter** — the ladder,
the reference (`history[-1].close`), the stop distance, the entry conditions and every reference
value are unchanged — so there is nothing to fit. The pre-registration carries the mandatory
**measured** separation from the corrected DEV book (`reward_risk` AUC 0.3923, `sigma`/`spread` AUC
0.6000, `touch_dist_bps` AUC 0.5519 on 5 winners / 104 losers).

The EA is changed to mirror it and, where the EA is *better placed*, to exceed it:

1. **take-profit added** at the stop distance, **anchored to the ENTRY price** (`req.tp`), which the
   Python reference cannot do — it does not know its own fill;
2. **sequencing fixed**: the ladder is quoted from the last **completed** bar (`iClose(…,1)`), not the
   live mid — quoting off the forming bar and testing the fill against that same bar is the same-bar
   look-ahead the Python reference was fixed for (0 trades on 2 511 of 2 511 bars);
3. **bar-index asymmetry fixed**: the touch test previously took `low` from the **forming** bar and
   `high` from the **last closed** bar, so the buy and sell branches were evaluated on two different
   ranges; both now come from the same bar.

## The measurement — including the part that does NOT improve

| TEST 2023–2024 | trades | gross | cost paid | **net** | gate |
|---|---|---|---|---|---|
| pre-K5 (F6 fix) | 70 | −743.61 | +1258.26 | **−20.02%** | FAIL |
| **fixed (K5)** | 100 | **−139.53** | +1878.71 | **−20.18%** | FAIL |

The fix multiplies the **gross** result on TEST ~**5.3×** and it does so by taking on **more
turnover**, so the **net does not improve** (it is marginally worse). That is exactly the pattern the
brief forbids calling an improvement — *a lever that improves the raw return while worsening the net
is not an improvement* — and it is reported as such, not spun. DEV behaves the same way
(−20.07% → −20.04%; gross −621.88 → −578.82; cost +1384.71 → +1424.79). **The bot is not
launchable.** Its gross is negative even before cost, i.e. the entries carry no edge; the geometry
fix removes a structural reason the bot could not win and supplies none.

**Controls (corrected engine, TEST):** time-reversed series 57 trades, net −20.02%; zero-drift GBM 93
trades, net −20.08% — neither profits, as a market-neutral rule must not.

**Baseline (`record_baseline_test`, same TEST window):** the **unmodified** `Apex_QuoteLadder`
produces **0 trades → NOT MEASURED (`None`, never 0.0)**, so a `fixed` verdict is unreachable from it.
The pre-K5 bot (post-F6, the state this unit modifies) is recorded beside it at −20.02% /
Sharpe −4.7183 so the improvement is testable.

## Required disclosure

**No window in this programme is virgin.** Both DEV (2019–2022) and TEST (2023–2024) were read by
earlier waves; F6 chose its re-spec rule **on** the DEV window. The protocol is a **discipline**, not
a claim of uncontaminated out-of-sample data. The fill test on a one-value-per-day FRED series is a
**close-cross proxy**, not a verified intrabar touch.

## Evidence boundary

RUN HERE: the corrected-engine re-measurement, the geometry diagnostic, the fixed strategy, the
extractor cross-checked against `run_e2e`, the DEV/TEST measurements, the controls, the frozen
`ReSpec` record, the verdict, the static MQL5 invariant check (`tools/check_mql5.py`: checked=1
failed=0) and the MetaEditor compile. **NOT** run here: any `.ex5` execution, any MT5 Strategy
Tester run, any intrabar data. No tester run was needed for this unit, so none is reported; had one
been needed it would have been serialized behind `tester_lock.sh`.
