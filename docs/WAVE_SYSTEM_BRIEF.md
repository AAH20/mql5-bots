# WAVE_SYSTEM — the system layer and the packaged products

## The honest boundary, stated first

Three waves have measured the same thing: **these strategies have no edge.** Re-specs fail
out-of-sample; the defects are structural and have been fixed; the fixed bots still lose. `FadeExtreme`
— the fleet's best — is a **fair bet minus the spread**: a 37.62% realised hit rate against a 36.97%
break-even, an implied spread of 0.919 pips.

**No unit in this wave may claim to have made a strategy profitable.** A unit that finds a defect and
fixes it reports `improved-not-passing` or `still-losing` and says so. A "winning product" here means a
**system and a packaged product**, never a retro-fitted edge.

## What IS missing, and what this wave builds

The fleet has the *components* — risk governance, execution, audit, four panels, and a measurement
instrument that three waves have hardened. What it does **not** have is the layer that makes them a
**system**, or the packaging that makes them **products**. That is the gap, and it is buildable.

### Track 1 — the algorithmic trading system (System A)

| Unit | Deliverable |
|---|---|
| **A1** | **The chassis as one runnable system.** Wire strategies → risk governance → execution → audit into a single orchestrator: one entry point that runs a *portfolio* of strategies under the shared governance, produces one audit chain, and cannot place an order that bypasses the gate. Read `docs/SYSTEM_A_PACKAGING_SPEC.md` and `docs/SYSTEM_A_PANEL.md` first. |
| **A2** | **The operator interface.** Integrate the four panels (`Panel_Core`, `Panel_Journal`, `Panel_News`, `Panel_Risk`) as the system's console, and state exactly what the operator sees and what they cannot do. |

### Track 2 — the packaged products

| Unit | Deliverable |
|---|---|
| **B1** | **System B — the verification report as a product.** One command, any bot, an honest report: the gate (including the new `strict_verdict` *beat-the-alternative* condition), the realised/carried split, the attribution, the cost model, the out-of-sample result. This is the instrument three waves hardened — package it so a stranger can run it. |
| **C1** | **System C — the bridge and the positioning.** Read `docs/THE_BRIDGE.md`, `docs/RETAIL_CEILING_AND_BRIDGE.md`, `docs/SYSTEM_PACKAGING_AND_ICP_PLAN.md`. State what the system *is*, who buys it, and what is withheld — with no commercial claim we cannot evidence. |

### Track 3 — the bots, on the measured leads only

| Unit | The lead |
|---|---|
| **F1** `FadeExtreme` | the closest to viable: **+366.79** over six years and it **beats buy-and-hold on TEST by +9.24 pp** — but **DEV fails (1/4)**. Find why the two windows disagree. If it is a window artefact, say so; do not tune it away. |
| **F2** `GoldTrend` | residual churn: the worst hour is now **18 `tp` re-entries at one price** — a *different* exit from the one already fixed. |
| **F3** `SessionBreak` | the fix improved six years and DEV but **worsened TEST** (−113.28 → −303.30). Find why the two windows disagree. |

### Track 4 — the verdict

| Unit | Deliverable |
|---|---|
| **V1** | Consolidate: the system, the products, and the bots' honest state. Re-derive by running the modules; do not trust a summary. |

## Iron rules

- **No fabrication.** Every number needs a command behind it. `None` = NOT MEASURED, never `0`.
- **No commercial claim we cannot evidence.** No customers, subscribers, revenue or AUM. No
  `outperforms` / `faster than` / `sub-millisecond` / `institutional-grade` as a measured fact.
- **`strict_verdict()` is the decisive gate** — a rule that loses to buy-and-hold is
  `loses-to-alternative`, whatever its own P&L says.
- **A lever that improves the RAW return while worsening the NET or the IR is not an improvement.**
- **Record path MANDATORY:** `out/wave_system/<ID>.json`. A missing record FAILS the unit.
- **`/usr/bin/python3`**, never bare `python`.
- **Serialize every MT5 tester run** behind `bash ~/knowledge/mt5-install/tester_lock.sh <cmd>`. A
  `Killed: 9` / `NO REPORT` year is an **OOM kill, not a result** — re-run it, never read it as a loss.
- **Do not weaken a guard or a test to make your own file pass.** Rename your identifier; report the
  guard's breadth as a cross-module finding.
- **Compile every modified `.mq5`** and quote the log's `Result: N errors` line.

## Disclosure

**No window in this programme is virgin.** Both DEV and TEST were read by earlier waves, and for C6/C8
the long/flat lever was chosen *on* the test window. The protocol is a discipline, not a claim of
uncontaminated out-of-sample data.
