# WAVE_FIX — fix the 14 bots, honestly

## What "fix" means here

Four fix classes, in order of certainty. A unit does all four for its bot, in this order.

1. **Logic defects.** A bot that never fires is broken, not unlucky (`Apex_QuoteLadder`: 0 trades on
   real daily data). An untrained placeholder is not a model. Find these first — a re-spec of a
   broken bot measures nothing.
2. **Measurement defects.** Score the **realised** net, not the tester's reported net: MT5
   force-closes open positions at the window boundary and writes `end of test`, so the fleet's
   reported profit was **+16,405.81 carried on a −19,684.62 realised loss**. Use the measured cost
   model (mean **22.2 bps**, `4.44×` the flat 5 bps swept), not the flat rate.
3. **Re-spec against the MEASURED mechanism.** This is the real work. The binding constraint is
   **hit rate**, not sizing: every profitable year in the fleet was **one trade** covering the rest
   (GoldTrend 2024: 46 trades, 1 winner, 2.17% hit rate).
4. **Out-of-sample evaluation.** Evaluate the frozen rule **once** on the test window. Report
   whatever it says.

## What "fix" does NOT mean

- **Tuning a parameter on the window it is evaluated on.** This is the defect the programme exists
  to prevent. The frozen contract makes it structurally impossible: `test_result()` raises
  `NotPreRegistered` unless the rule was frozen first, and an overlapping test window is refused.
- **Reporting a re-spec as a win before it is validated.** `ReSpec.verdict()` is **derived** from
  the measurements. A re-spec that fails out-of-sample returns `still-losing` and cannot claim
  otherwise.
- **Inventing a feature that separates.** If no feature separates the winners from the losers, the
  honest answer is **`not-fixable-this-way`**, with the AUC table behind it. Do not tune until the
  equity curve looks better and call it a fix.
- **`None` means NOT MEASURED, never 0.0.** A single-class sample, a feature with no variation, an
  unreadable deal — all `None`.

## The frozen contracts — already on disk, do not rebuild

| Module | What it gives you |
|---|---|
| `harness/fix_contract.py` | `ReSpec` — the pre-registered record. Cannot read a test window before the rule is frozen; refuses overlapping windows; `verdict()` is derived |
| `harness/feature_separation.py` | `separation(features, wins)` → per-feature `auc` (P(winner > loser)), `.ranked()`, `.measured()`. `auc is None` = NOT MEASURED |
| `harness/evaluate.py` | the gate: Sharpe, PSR, concentration, max drawdown, `run_e2e(strategy_cls, bars, limits)` |
| `dccsignals/costs_impl.py` | the measured per-symbol cost model (mean 22.2 bps at $1M notional) |

`mql5bots.eval.attribution` is a DIFFERENT thing — it reconciles declared **costs**. Do not confuse
it with feature separation.

## The protocol

- **DEV window** — attribute and design here. FX: **2019-2022**. DCC: **2010-01-01 → 2020-10-13**.
- **TEST window** — evaluate **once** here. FX: **2023-2024**. DCC: **2020-10-14 → 2026-10-13**.
- **DISCLOSURE, required in every report:** no window in this programme is virgin. Both windows have
  been read before, by earlier waves. The protocol is a **discipline** (freeze the rule before
  reading the test window) — it is **not** a claim of uncontaminated data. Say this plainly; do not
  let a reader infer a clean out-of-sample split.

## The gate

A re-spec clears the gate only if, **on the TEST window**: at least 4 of 6 years positive (or the
equivalent for the window), concentration below the fleet's 100%, and a positive realised net after
the measured cost. Failing any one → not passing. Report the numbers either way.

## The honest expectation

A signal with a **negative information ratio** cannot be re-specced into a positive-alpha one by
construction. Some bots may improve; **most are expected to still fail**, and several may be
`not-fixable-this-way`. **That is a valid, publishable result** — the programme's whole method is
that a measured negative is worth more than an unmeasured positive. Do not manufacture a pass.

## Deliverable per unit

1. The attribution table — every candidate feature with its AUC and its win/loss counts.
2. A `ReSpec` record: the frozen rule, its params, the attribution that motivated it, the DEV
   result, the TEST result, the derived verdict.
3. The report `docs/FIX_<bot>.md` — the numbers, the disclosure, and the evidence boundary
   (what was run vs what was read).
4. The MQL5 port **only if the re-spec clears the gate** — and then it must compile 0 errors.

## Rules that bind every unit

- **No fabrication.** Every number needs a command behind it.
- **Run suites with `/usr/bin/python3`, never bare `python`.** On this host `python` resolves to the
  Hermes interpreter (3.14.7), which has **no pytest** — `python -m pytest` fails with
  `No module named pytest`, which reads like a broken repo and is not. `/usr/bin/python3` is 3.9 and
  has pytest. A unit hit this in flight (D8). The repo's own suite is green under the right
  interpreter; verify with `/usr/bin/python3 -m pytest -q`.
- **Do not edit a tested module to fit your caller.** Surface a defect, do not silently repair it.
- **Do not touch a file you do not own.** A cross-module lead is a valuable result, not a failure.
- **Do not run `cua-driver update`.** Do not click macOS permission dialogs.
- **Report honestly even when the answer is "cannot be fixed".**

## Consolidation checks (the parent runs these — recorded here so they are not lost)

Two comparability risks were measured while the wave was in flight. Both must be closed before any
verdict is published.

1. **Cost semantics must be identical across all 14 units.** There is **no shared scorer**: each unit
   applies `costs_impl` itself, and the frozen `engine.py` uses a *flat* `cost_bps` scaled by
   `|change|` — different semantics from the size-aware model, which returns bps *of traded
   notional*. A first probe from unit D8 reported a **realised mean cost of 31.6 bps (TEST) /
   48.5 bps (DEV)**, against the **22.2 bps at $1M notional** cited in the docs. These are different
   quantities and are not necessarily in conflict — but the consolidation must confirm every unit
   charged cost the same way (same model, same sign convention, same per-change application) before
   comparing any two results. If they diverge, re-score all 14 with one canonical application.

   **Partially resolved in flight.** Unit D4 ran its own rule at a FLAT 5 bps and reproduced the
   published baseline **exactly** — `C4 @ 5 bps flat: totret = −0.81%`, which is the figure in
   `WAVE_DCC_RESULTS.md`. A unit that reproduces the baseline under the baseline's own cost semantics
   is charging cost the same way the original analysis did. D4 also swept it: `@22 bps = −19.76%`,
   `@50 bps = −43.44%`. The check is not fully closed (the other 13 units still need the same
   confirmation), but the semantics are consistent at least for D4.

2. **A re-spec that "passes" on TEST must still be compared to buy-and-hold on the same axis.**
   D8's probe shows a long/flat variant at **−36.46% on DEV but +59.62% on TEST**. The TEST window
   (2020-10-14 → 2026-10-13) is a **secular bull market** in exactly these names, so a long/flat
   variant passing there may be **beta, not edge** — the original analysis found all 8 clusters
   lagged their own basket on that same axis. **Every re-spec that appears to clear the gate must be
   shown against buy-and-hold over the identical window and date axis.** A pass without that
   comparison is not a pass.
