# System A — tiers, categories, and the fund-grade line

## Part 0 — the line I will not cross

The 14 bots are **not fund-grade and cannot be enhanced into it**. Measured this session:

| Finding | Value |
|---|---|
| Information ratio, frozen disjoint 10-year held-out window | **negative, all 8** (−0.574 to −0.978) |
| FX fleet profit decomposition | **+16,405.81 carried on a −19,684.62 realised loss** |
| PBO (CSCV) | 0.657 / 0.699 |
| MinBTL required vs available | **33.1 y vs 6–10 y** |
| Cost at which 6 of 8 die | measured mean **22.2 bps** |

**An edge is discovered, not polished.** Any "fund-grade winner" claim built on these would be
fabricated and would collapse the first time a buyer re-ran the grid — which is the one thing this
programme was built to survive. So the tiers below tier the **verification product**, not the bots.

### The fund-grade bar, criterion by criterion

| Requirement | Met? | Evidence |
|---|---|---|
| Documented edge + economic rationale | **NO** | negative IR out-of-sample, 8/8 |
| Out-of-sample validation | **NO (run, and failed)** | frozen `prereg` SHA, provably disjoint window, 114,680 bars |
| Survivorship-free universe | **NO** | basket picked in 2026; bias interval **[+11.62, +407.26] pp** |
| Realistic transaction costs | **PARTIAL** | measured 22.2 bps at $1M — at which C1/C2/C4/C6 are dead |
| Capacity / borrow / slippage-depth | **NO** | no ADV or borrow model |
| Risk limits + audit trail + reproducible reporting | **YES** | gate, boundary detector, SHA-256 chain over 1.46M ticks, 343+348 tests |

**Five of seven fail.** The last row is the product.

---

## Part 1 — the tier architecture

Three tiers, reusing the **existing** FREE / PREMIUM / DESK concept from `signal-terminal` rather
than inventing a second tiering scheme (no parallel rebuild).

| | **FREE** | **PREMIUM** | **DESK** |
|---|---|---|---|
| **What it is** | run your own report through the gate | the panel + the MQL5 library | the full verification service |
| **Gate** (refuses an unmeasured statistic) | ✅ | ✅ | ✅ |
| **Boundary/carried-profit detector** | ✅ (CLI) | ✅ | ✅ |
| **Cost model** (22.2 bps measured) | ❌ | ✅ | ✅ |
| **Panel** (levels + money + live unrealised loss) | ❌ | ✅ | ✅ |
| **`RiskGovernance.mqh` library** | ❌ | ✅ | ✅ |
| **Audit-chain verifier** | ❌ | ✅ | ✅ |
| **Held-out validation harness** | ❌ | ❌ | ✅ |
| **PBO / deflated Sharpe / MinBTL** | ❌ | ❌ | ✅ |
| **The bridge report** (institutional correlation) | ❌ | ❌ | ✅ |
| **Evidence it carries** | the gate's refusal semantics | + 1.46M-tick chain, panel rows | + the published refutation |
| **Price band** | free (acquisition) | **$39–149** | **$149–399** |

**Why the price bands:** the volume tier clears at **$39–149** with tens of thousands of downloads
(Trade Assistant: 216 reviews, **38,712 downloads** at $100). The **$700–950 enforcement tier carries
zero reviews** — an asking price, not a cleared one — so DESK is priced at the top of the *cleared*
band, not into the empty one.

**What is deliberately NOT for sale at any tier:** a performance claim for any bot.

---

## Part 2 — the category architecture (by ICP)

| Category | Who | Tier that fits | The one thing they buy |
|---|---|---|---|
| **A — Prop-firm constrained** | must obey daily-loss / max-drawdown caps or lose the account | **PREMIUM** | enforcement + the refusal log |
| **B — Risk-averse discretionary** | wants to see the loss before it happens | **PREMIUM** | the panel's live unrealised-loss row |
| **C — MQL5 EA author / small vendor** | needs their own EA verified before listing | **FREE → PREMIUM** | the library + the gate |
| **D — Quant / institutional** | needs the factor space and the latency truth | **DESK** | the bridge + the held-out harness |
| **NOT a category** | anyone wanting a profitable bot | — | nothing; we have none |

**The category is empty.** Measured: **0 of 4** marketplace top listings disclose a risk metric —
no drawdown, no stop, no balance. That is the gap System A closes, and it is why "Verifiable risk
governance for MT5" is **category creation**, not category entry.

---

## Part 3 — the honest path to a genuinely fund-grade artifact

If the goal is a fund-grade **strategy**, it needs something the current stack does not have, and
there are only three honest routes:

1. **A real edge from data nobody else has** — proprietary, point-in-time, or an unexploited
 structural feature. Free daily OHLC on a survivorship-selected basket is not that.
2. **The institutional repos** — `Apex_ULL` (queue/latency measurement), `Apex_Tick` (bounded FPGA
 acceleration), `Apex_QuantFabric` (the qualification gate). These are **infrastructure, not
 strategies**, and their own READMEs say so. They are the correct home for a fund-grade *system*.
3. **A held-out edge discovered on a survivorship-free universe with real costs** — the harness now
 exists (114,680 held-out bars, 392,321 total). A future rule can be tested properly. None has
 passed yet.

**What none of these routes permits:** relabelling a measured loser as a winner, at any tier, in any
category.

---

## May use / may not use

**May use:** gate refusal semantics · 28 of 50 reports flagged · carried/reported **4.80×** (see provenance below) ·
audit chain `chain_ok=true seal_ok=true` over **1.46M ticks** · cost mean **22.2 bps** · PBO
0.657/0.699 · MinBTL **33.1 y** · IR **−0.574..−0.978** · **0 of 4** listings disclose a risk metric ·
1431 + 388 tests *at that wave; the suite is now 2186*.

**May NOT use:** any performance claim for any bot · "fund grade" · "winner" · "outperforms" ·
"institutional-grade" · revenue · customers · AUM · latency · "AI-driven".

**Provenance.** Two decompositions of the same fleet are in circulation: carried **+16,405.81** / realised **−19,684.62** / reported **−3,278.81** -> ratio **5.00×** (reproduced by `tools/verification_report.py --fleet`), and an earlier wave's carried **+16,408.21** / realised **−19,825.41** / reported **−3,417.20** -> ratio **4.80×**. Both are internally consistent; they are ~140 apart on realised. Quote the 5.00× figure and say which tool produced it.
