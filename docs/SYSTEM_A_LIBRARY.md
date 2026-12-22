# System A — the library shape (`RiskGovernance.mqh`)

**This is plumbing, not a product with a return.** `mql5/include/RiskGovernance.mqh` is the
drop-in MQL5 header an EA author `#include`s to decide one thing: *may this Strategy-Tester report
be published as evidence?* It is the library half of System A ("Verifiable risk governance for
MT5"); the panel half is `docs/SYSTEM_A_PANEL.md`.

> **The one hard constraint, restated for this file.** The 14 fleet bots are **measured losers**.
> A measured loser is listed as nothing, at any price. This header therefore makes **no performance
> claim of any kind** and none may be read into it. It is governance/verification plumbing whose
> evidence is independent of any strategy's return.

---

## What the header is

A `.mqh` a developer copies into `MQL5/Include/` and pulls into their own EA with one line:

```mql5
#include "RiskGovernance.mqh"
```

It exposes two capabilities and nothing else:

| Capability | Entry points | What it does |
|---|---|---|
| **Publication gate** | `RiskGovMayPublish`, `RiskGovGateReason` | **REFUSES** to publish a report missing any required statistic (information ratio, PBO, MinBTL years, cost sweep). An unmeasured statistic is a refusal, never a pass. |
| **Concentration / boundary detector** | `RiskGovTopWinnerIsCarried`, `RiskGovIsBoundaryComment`, `RiskGovConcentration`, `RiskGovMeasureBook` | **FLAGS** a report whose largest winner was closed by the tester boundary (`end of test`) — an un-exited position, not a trade the strategy closed. |

No signal. No strategy. No AI. It decides nothing about markets; it decides whether a report may be
published as evidence.

### Entry points, in full

| Symbol | Signature | Meaning |
|---|---|---|
| `RISKGOV_BOUNDARY_COMMENT` | `"end of test"` | MT5's marker on a position the **tester** force-closed at the window boundary. |
| `RISKGOV_FREE_SHARE` | `0.30` | Pre-registered: at or above this largest-realised-winner share, a report is concentrated. |
| `RiskGovStat` | `struct { bool measured; double value; }` | A statistic that may not have been measured. |
| `RiskGovReport` | `struct { ... }` | The report the gate judges: four required stats + the book evidence. |
| `RiskGovGateReason(report)` | `string` | `""` when publishable; otherwise the **name** of the first unmeasured required statistic. |
| `RiskGovMayPublish(report)` | `bool` | True only when the gate raised no refusal. |
| `RiskGovTopWinnerIsCarried(report)` | `bool` | True when the largest winner was boundary-closed. |
| `RiskGovIsBoundaryComment(comment)` | `bool` | True when a deal's closing comment is the tester's boundary marker (trimmed, case-folded). |
| `RiskGovConcentration(report)` | `RiskGovStat` | Largest **realised** winner's share of realised gross profit; `measured=false` when there is no realised winner. |
| `RiskGovMeasureBook(report, pnl[], carried[])` | `void` | Fills the book evidence from two parallel arrays of the closed book. |
| `RiskGovLastReason` | `string` | The named reason of the most recent gate call. |

### `None` means NOT MEASURED — never `0.0`

The rule is structural, not a convention. A statistic carries an explicit `bool measured` flag;
`measured == false` is **NOT MEASURED**. The gate refuses on it, and `RiskGovConcentration` returns
`measured == false` — rather than `0.0` — when the realised book has no winner, because `0.0` would
read as "perfectly diversified" and pass a gate it must fail. There is no code path in which an
unmeasured value is read as a real number.

---

## Evidence boundary (what is implemented, what is a stub, what is NOT exercised)

Stated plainly, in the posture the institutional repos use:

- **Implemented:** the header source — the gate, the detector, the classifier, the concentration
 statistic, and the book measurement. Every symbol in the table above exists with the signature
 shown.
- **NOT compiled.** There is no MetaEditor on the authoring host and no Strategy Tester pass. The
 header has **never** been through `F7` or loaded by a terminal.
- **NOT executed.** No call in this header has run. There is no execution evidence of any kind. The
 `RiskGovMeasureBook` loop has not processed a single real report on this host.
- **Validated STRUCTURALLY only.** `tests/test_risk_governance_include.py` reads the header as
 source text and pins: the include guard, the exact signatures, the `measured`-flag semantics, the
 named refusals, the verbatim boundary marker, the absence of any performance-claim vocabulary, the
 declared evidence boundary, and zero problems from `harness.include_lint.lint_mqh`. Structural
 checks can prove a header has a guard and is lint-clean; they **cannot** prove it behaves
 correctly at runtime. That requires a compiler and a run, neither of which has happened here.
- **The required-statistics list mirrors the Python gate**, `dccsignals/gate.py`; the MQL5 copy has
 not been exercised against a live report on this host, so it is a **translation**, not a
 re-measurement.
- **The boundary marker is a copy of MT5's own string.** The measured evidence that the marker is
 meaningful comes from the Python concentration tool (below), not from this header.

---

## Evidence the header *may* cite (and the evidence it may not)

The detector's logic is the same defect the Python concentration tool measured; those numbers are
the header's justification, and they are measured, not asserted:

- The gate's refusal semantics: **the gate refuses an unmeasured statistic** (a zero-active-risk
 strategy's `information_ratio = None` was refused, not passed).
- The boundary artifact: **+16,405.81 carried (boundary-closed) on a −19,684.62 realised loss** —
 the fleet's reported net is carried profit sitting on top of a realised loss, **5.0×** the reported
 net. 28 of 34 winning report cells earn their whole profit from a boundary-closed position.

**May NOT be used anywhere near this header:** any performance claim for any bot; "outperforms";
"faster than"; "institutional-grade"; revenue, customers, subscribers, AUM; "AI-driven"; any latency
figure (none was measured on this host); anything implying we beat Bloomberg/Refinitiv.

---

## Install

1. Copy `mql5/include/RiskGovernance.mqh` into the terminal's `MQL5/Include/` (a subfolder is fine —
 the header is guarded, so nesting is safe).
2. `#include "RiskGovernance.mqh"` at the top of your EA.
3. Fill a `RiskGovReport` from your own tester output or accounting; call `RiskGovGateReason` /
 `RiskGovMayPublish` before publishing; call `RiskGovTopWinnerIsCarried` to flag a
 boundary-closed winner.
4. Compile your EA in MetaEditor (`F7`). The include guard makes double-inclusion safe.

## Run the conformance suite

```bash
cd ~/knowledge/mql5-bots
/usr/bin/python3 -m pytest tests/test_risk_governance_include.py -ra
```

This suite proves the header's **structure** (guard, signatures, refusal semantics, boundary
marker, lint-clean, no performance-claim vocabulary). It does **not** prove runtime behaviour: no
compiler and no run have touched the header on this host.

---

## NOT-YET-VERIFIED

- **No `.mqh` has been compiled or executed on this host.** The header is validated by reading its
 source text, nothing more.
- **No live report has passed through the gate.** The MQL5 gate is a translation of the measured
 Python gate; the translation itself is unmeasured.
- **No customer, sale, revenue, review, or live signal exists** at this tier or any other.
- **The conformance suite proves structure, not correctness.** It can prove the header has a guard,
 the right signatures and no forbidden vocabulary; it cannot prove the header behaves correctly at
 runtime. That transition — a compile and a run — is what would move any of the above from
 *unverified* to *verified*.
