# WAVE_LIST — consolidated results (8 units)

Dispatched `deleg_13270e7a`, 8 units, 18m32s. **Consolidated by the parent.** Child suite counts
disagreed (1429/1, 1428/2, 1406/24, 1375/30, 1349, 388) — all mid-flight states.

## Consolidation evidence

| Check | Result |
|---|---|
| Settled suite, mql5-bots (after the cross-unit fix) | **1431 passed, 6 skipped, 1 xfailed, 0 failed** |
| Settled suite, dcc-phase-signals | **388 passed, 0 failed** |
| Artefacts, all 8 units | **17/17 present** |
| Frozen contract (dcc) | newest frozen 03:25:07 < `governance.py` 05:05:15 — **untouched** |
| Mutation residue | none (`tools/dom_probe.py` predates the wave at 2026-10-13 02:48) |
| L7's quotes (self-report check) | **all 5 spot-checked quotes found verbatim** in the READMEs |
| Aggregate entry point (governance CLI) | **exit 0** `PUBLISHABLE…` on a complete report; **exit 1** with a named reason otherwise |

## The one cross-unit breakage, and its fix

L8 shipped a **deliberate tripwire** asserting the on-chart overlay was not implemented; L4's panel
then read `POSITION_SL/TP/PRICE_OPEN`, tripping it. The guard had conflated **two different claims**:
*reading a level* and *drawing a price line*.

Fixed as a **re-point, not a deletion**: the guard now pins only the price-line construct
(`OBJ_HLINE`/`OBJ_TREND`/`OBJ_ARROW` — genuinely still zero), and a **new** test pins the reads, so
neither half can go stale silently. `DEMO_SPEC.md` records the correction as a **labelled
supersession with its mechanism** rather than deleting the old claim.

## What each unit actually produced

### L1 — the boundary-exit fix (the one genuinely fixable defect)

The same year, before and after:

| | reported net | carried | **realised** | top winner carried |
|---|---:|---:|---:|---|
| **before** | **+1,624.87** | +2,185.65 | **−560.78** | yes |
| **after** | **−138.39** | +2.40 | **−140.79** | no |

**The fix turned a fake +1,624.87 into a truthful −138.39.** That is the honest result: the report
no longer overstates profit, and the strategy's realised year is a loss. Compiled clean (0 errors,
SHA-256 `7a6709ef…`, local == deployed).

**Residual, stated not hidden:** 1 deal is still boundary-closed (+2.40) — the last position, opened
one bar before the data ends; any max-holding-period leaves exactly one. `"no position is carried"`
is **NOT fully achieved** and is reported as such. The close-before-boundary alternative was tested
and does not fire (MT5 force-closes before `OnDeinit`).

**Observed, out of scope, NOT fixed:** pre-existing `failed market sell 0.03 XAUUSD sl: 2635.69
[Invalid stops]` / `retcode=10016` in the unchanged entry path.

### L2 — the realised/carried reporter

50 reports → **28 flagged** (top winner carried). Carried **+16,408.21** on realised **−19,825.41**;
reported −3,417.20; **carried/reported ratio 4.80×**. The CLI **exits 3** — it refuses a clean exit
while any report is flagged, so a report can no longer hide carried profit.

### L3 — `RiskGovernance.mqh` (plumbing, never a signal)

Publication gate + concentration/boundary detector, 24 tests green, `include_lint` clean. **No
runtime numbers: an MQL5 header is not compiled or executed on this host** — `None` means NOT
MEASURED. Contains no signal, no strategy, no AI, no performance claim.

### L4 — the panel

Reads a position's own `POSITION_PRICE_OPEN`/`SL`/`TP`/`PROFIT`/`SWAP` and renders **7 rows per
position** including **the live unrealised loss** as `LOSS -X.XX` when negative. 25 tests. Passes
`check_mql5.py` and `mq5_lint`. **MT5 build string: 6259** — measured from the terminal's own log ; an earlier revision said NOT MEASURED, which was wrong (no build string exists anywhere
on this host) — stated rather than guessed. No order path in the panel.

### L5 — the governance core + CLI

Composes the **already-measured** components (`gate`, `costs_impl`, `mql5_concentration_fix`, the
audit chain) rather than reimplementing them — the composition is pinned by a test asserting object
identity. 40 tests; 388 green in that repo. CLI verified both ways by the parent.

Two `None`s, both refusals not passes: `seal_ok=None` for an unsealed chain (truncation is
undetectable without a seal), and `concentration_of([]) is None` (no winner ⇒ no gross profit to be
a share of — never `0.0`, which would read as "perfectly diversified").

### L6 — listing copy

12/12 checks, `claim_audit` clean, every cited number traceable to the may-use list. Cites the
**frozen** brief figures (+16,405.81 / −19,684.62) rather than the later 50-report totals, because
the manifest bound it to the may-use list — the right call, and it said so.

### L7 — the bridge (**parent-verified**)

4/4 institutional READMEs declare an evidence boundary; **14 verbatim quotes**; and the finding:
**0 of 4 marketplace top listings disclose a risk metric.**

The correlation is structural, not rhetorical: **the same author's institutional repos declare what
is a stub and what is not exercised; the marketplace's top listings declare nothing and show no
drawdown.** The unit did not build or re-measure any institutional repo and said so.

### L8 — the demo spec

253 lines, `claim_audit` clean. It surfaced a real prerequisite: the on-chart level overlay **is not
written** (census: zero price-line objects). And it reported the capture as **NOT PRODUCED** with the
reason — the OS-level pixel-capture path is approval-gated on this host and synthetic input does not
reach Wine. **A blocked capture reported honestly, not papered over with a rendering.**

## Non-claims

No performance claim for any bot, anywhere. No revenue, customers, subscribers, AUM, latency, or
"outperforms". No "AI-driven". No "institutional-grade". No claim to beat Bloomberg/Refinitiv. The
14 bots remain **measured losers and unlisted**; what ships is the verification chassis.

## Consequence

**System A is complete as artifacts** — library (L3), panel (L4), Python core + CLI (L5), listing
copy (L6), the bridge (L7), and a demo spec (L8) whose capture is the one open, honestly-blocked
item. The published refutation from the held-out test remains the differentiator.

**Two open items, both stated rather than closed:** the demo capture (blocked on the OS capture
path) and the on-chart level overlay (not written; L4 displays the levels in the panel instead).
