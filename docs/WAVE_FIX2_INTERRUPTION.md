# WAVE_FIX2 — interruption, repair, and where the work stands

`deleg_94f321da` **did not record a terminal result** — the delegation owner exited before writing one,
so the batch's outcomes are formally unknown. This file records what was verified on disk instead.

## The repo was left BROKEN, and is now repaired

The interruption caught unit G3 mid-edit: it had **deleted the block defining
`FlattenAll` / `GateReverted` / `InpExitOnGateRevert`** while leaving two call sites in place, so
`mql5/Apex_VolExpansion.mq5` **did not compile — 7 errors**.

**Repair (done, by the parent).** The orphaned call sites were removed rather than the helper
restored, because the fleet's static gate permits **exactly one `OrderSend(` call site**
(`test_ea_routes_every_order_send_through_sendentry`) and `FlattenAll` needs a second one; routing a
CLOSE through `SendEntry` is unsound, since `SendEntry` is an ENTRY helper that mandates a stop.

- **WHAT IS DELIVERED:** G3's take-profit (`InpTakeProfitAtrMult`, `SendEntry`'s `req.tp`) — the exit
  G3 chose.
- **WHAT IS NOT DELIVERED:** the close-before-boundary flatten. Recorded in the source, not claimed away.

**Verified after the repair:** all **six EAs compile 0 errors / 0 warnings**; suite **1708 passed,
6 skipped, 1 xfailed, 0 failed**.

## What the interrupted wave actually produced

### DCC — 7 of 8 units landed a record (`out/wave_fix2/`)

| Unit | Cluster | Contract verdict | Substantive | Notes |
|---|---|---|---|---|
| H1 | C1 | still-losing | still-losing | **all three levers** still-losing |
| H2 | C2 | improved-not-passing | — | buy-and-hold +594.36% |
| H3 | C3 | improved-not-passing | — | buy-and-hold +1212.48% |
| H4 | C4 | **no record** | — | module written, record missing |
| H5 | C5 | improved-not-passing | — | strongest candidate; gap not closed |
| H6 | C6 | **fixed** | **improved-not-passing** | see below — read carefully |
| H7 | C7 | improved-not-passing | — | — |
| H8 | C8 | improved-not-passing | — | long/flat lever flagged in-sample |

**H6 needs reading with care, not celebrating.** Its structural fix is real and large: TEST goes from
**−46.05% to +37.89%**, IR **−0.9645 → −0.8234**, turnover **1368 → 890 (−34.9%)**. It beat its
recorded baseline and cleared the gate, so `verdict()` returns `fixed` — correctly, under the corrected
contract. **But:** the unit's own `substantive_verdict` is `improved-not-passing`, `rule_beats_buyhold_test`
is **False**, it still loses to buy-and-hold by **145 pp**, its IR is still negative, and its own
disclosure states that the long/flat lever is **E7's rule, chosen ON the test window — in-sample**.
So: a genuine improvement, **not** a launchable strategy, and not out-of-sample.

### FX — the logic fixes partially landed but are UNMEASURED

| Unit | EA state on disk | Missing |
|---|---|---|
| G1 | `Apex_FadeExtreme.mq5` modified (churn fix) | measurement, report, record |
| G2 | `Apex_GoldTrend.mq5` modified (take-profit mirrors the stop) | measurement, report, record |
| G3 | `Apex_VolExpansion.mq5` modified (take-profit) — **repaired by the parent** | measurement, report, record |
| G4 | `Apex_SessionBreak.mq5` **NOT modified** — root cause found (the 20:00 BUY carries **no S/L** while the 15:00 SELL has one) | the fix itself, measurement, report, record |
| G5 | `Apex_ExecutionAC.mq5` **rewritten** as an honest execution benchmark (Path a) | measurement, report, record |
| G6 | `harness/evaluate.py` stop-fill phantom **fixed**, 12 tests green, `G6.json` written | report |

## The honest bottom line so far

**The DCC half is measured and the answer is no.** All eight clusters improve under some lever and
**none beats buy-and-hold**; the best (C6) closes most of its own deficit but remains 145 pp behind and
in-sample on the lever that did it.

**The FX half is unfinished.** Five EAs carry fixes that have never been measured, and one
(`SessionBreak`) carries no fix at all.
