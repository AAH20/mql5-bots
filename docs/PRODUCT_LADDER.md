# The 8-Level Product Ladder — MT5 Quant Academy

**Generated:** 2026-10-13 · **Grounding:** measured results in `docs/FLEET_REAL_DATA.md`,
marketplace listings fetched 2026-10-13, books cited by page from `~/knowledge/mql5-books/`.

**Governing rule:** a level is *sellable* only when the artifact behind it exists and its claim
is scoped to what was measured. Levels 7–8 are **roadmap with an explicit gate** — not products.
Nothing here claims a customer, a live signal, revenue or latency.

---

## The ladder at a glance

| L | ICP | Product | Price | Sellable? |
|---|---|---|---|---|
| 1 | Absolute newbie | Risk panel (free tier) | **FREE** | ✅ build first |
| 2 | Discretionary retail | Full panel (risk+audit+news) | **$39** | ✅ |
| 3 | First-time EA dev | Risk/audit `.mqh` + conformance suite | **$69** | ✅ |
| 4 | Systematic algo trader | **Evaluation Harness** | **$129** | ✅ |
| 5 | Multi-strategy operator | Fleet risk + evidence format | **$249** | ✅ |
| 6 | Execution-focused / small prop | Slippage attribution + DOM recorder | **$399** | ⚠️ needs the recorder built |
| 7 | Whales / family office | Infra assessment + bespoke | **consulting** | ⛔ gate |
| 8 | Automated market makers | `quote_ladder` + DOM licensing | **bespoke** | ⛔ gate |

---

## L1 — Absolute Newbie · FREE · *land*

- **ICP:** has never traded; no code; terrified of blowing up.
- **Product:** a **free panel** — position-size calculator, mandatory stop placement, trade journal.
 Teaches sizing before it teaches anything else.
- **Land:** free tier on MQL5 Market (`Utilities`). Zero friction, zero risk to us.
- **Proof offered:** *"the panel works"* — **no performance claim at all.**
- **Book anchor:** §6.4.7 `OrderCalcMargin` (p1178) — the sizing maths; §7.1.10 (p1616) — the panel.
- **Expand trigger:** the journal shows them their manual sizing is inconsistent → they want it enforced.

## L2 — Discretionary Retail Trader · $39 · *expand*

- **ICP:** trades manually, has a method, lacks discipline.
- **Product:** the **full panel** — `risk_governor` + `audit_trail` + `news_guard` (blocking).
- **Land:** `Utilities` at $39 — deliberately **below** Trade Assistant ($100/216 rev) and
 Forex Trade Manager ($99/686 rev).
- **Proof:** **266 trades · 10 years · 0 risk-limit breaches** · maxDD 6.66% · PF 1.4721.
 That is a *risk-tool* claim, which is exactly what they are buying.
- **Market anchor:** every top-reviewed utility is a panel. This is the category with the most reviews.
- **Expand trigger:** the audit trail proves their *discretion* is the problem → they want automation.

## L3 — First-Time EA Developer · $69

- **ICP:** writing their first MQL5 EA. **This is the books' audience.**
- **Product:** `risk_governor` + `audit_trail` as **drop-in `.mqh` includes**, plus a conformance
 suite they run against their own EA.
- **Positioning hook — the book names this gap itself** (`nn` p654): *"the Expert Advisor
 **completely lacks a money management block**. For simplicity, we use a fixed Lot."*
 **We are the money-management block the template omits.**
- **Proof:** the conformance tests are runnable by the buyer; the zero-breach record is the
 reference implementation.
- **Expand trigger:** they now have an EA and no idea if it's real → L4.

## L4 — Systematic Algo Trader · $129 · *the wedge*

- **ICP:** has an EA, is profitable on one backtest, doesn't know it's overfit.
- **Product:** the **Evaluation Harness** — walk-forward (the books endorse it, `nn` p654),
 PSR, PBO, MinBTL, **Sharpe annualisation by inferred bar frequency**, **flat-bar NOT-MEASURED
 detection**.
- **The killer feature is our own defect history:** the harness found a **4.9× Sharpe inflation**
 and a strategy reporting a **fake 0.00%** instead of NOT MEASURED. *"Our harness caught these in
 our own bots — run it on yours."* That is an unfalsifiable credibility play.
- **Proof:** `None` = NOT MEASURED enforced in the type system; every metric carries its annualisation.
- **Expand trigger:** their portfolio outgrows single-strategy testing → L5.

## L5 — Multi-Strategy Operator · $249

- **ICP:** runs several EAs, no aggregate risk view, no audit chain.
- **Product:** fleet risk aggregation + **hash-chained audit trail** + the **evidence format**
 (`claim_kind`, `provenance`, `limitations`, sha256) borrowed from Apex_ULL's Atlas contract.
- **Proof:** every number ships with its scope. A claim without a `claim_kind` is rejected.
- **Expand trigger:** aggregate risk is clean but fills are bad → L6.

## L6 — Execution-Focused / Small Prop · $399 · ⚠️ *build required*

- **ICP:** cares about slippage, fills and impact; runs real size.
- **Product:** `execution_almgren_chriss` + **slippage attribution** + a **DOM recorder**.
- **The recorder is the product that fixes our own blocker.** Book §6.2.1 (p1136):
 *"the Depth of Market is only broadcast online and is **not available in the tester**... To
 emulate the behavior of the order book in the tester, **you should collect the Depth of Market
 history online**... You can find ready-made products in the MQL5 Market."*
 Building it (a) makes `quote_ladder` testable at all, and (b) is itself a sellable utility.
- **Proof:** **measured slippage attribution** — never a latency claim. Retail has no queue position.
- **Gate:** not sellable until the recorder exists and has been exercised on real DOM data.

## L7 — Whales / Family Office · consulting · ⛔ GATE

- **ICP:** capital, custom requirements, will pay for engineering.
- **Product (roadmap):** bespoke — FIX connectivity, broker colocation assessment, software-path
 optimization using **Apex_ULL**'s measured work.
- **What we CAN sell today:** the **assessment and planning layer** (`Data Center Commander` +
 `datacenter_np_hard_kernel`) — *where should your compute go, what does it cost.* This makes **no
 latency claim** and is shippable now.
- **Gate:** colocation, wire latency, tick-to-trade and a live track record. **None exist.**
 Apex_ULL's own docs are explicit: *"FPGA... and **colocation discussions remain research or
 candidate architecture**"*, and *"a board datasheet, clock-cycle calculation or simulation
 **cannot establish end-to-end wire latency**."*
- **Rule:** the moment this level makes an unscoped latency claim, the entire ladder's credibility
 collapses with it. Cite Apex_ULL's *scoped* numbers with their declared boundary, or say nothing.

## L8 — Automated Market Makers · bespoke · ⛔ GATE

- **ICP:** venues, market-making desks.
- **Product (roadmap):** licensing of `quote_ladder` + DOM infrastructure.
- **Honest status — do not soften:** `quote_ladder` is a **measured loser** on the fixture
  (−20.02%, 395 trades) and produces **zero trades** on close-only data because it fills on
  intrabar range. It **IS testable in MT5's tester** — measured: it filled **529 trades** on
  US500 Daily 2024–2025 (Model=1, unit H1); a trade count is not a result. The gap that remains
  is that we have **no DOM history** (book §6.2.1); and on **EURUSD the ladder's quoted spread is
  5,867 bps of price**, so the touch test never fires and the book is empty there.
- **Gate:** DOM history + queue-position semantics + real MM infrastructure. **None exist.**
- **What we can sell now: nothing.** Listing this as a strategy would be the single most damaging
 thing on this list.

---

## The evaluation spine — what every level shares

Per the invoked skills, each level ships the same four things:

| component | mechanism | source |
|---|---|---|
| **Benchmarks** | every claim carries `claim_kind` + `limitations` + sha256 provenance | Apex_ULL Atlas contract |
| **Backtesting** | `walk_forward(3, 70/30)` — the books' forward-testing discipline (`nn` p654) | `harness/evaluate.py` |
| **E2E testing** | TDD: no production code without a failing test; conformance test parametrized over the registry | `test-driven-development` |
| **Evolution parameters** | `params`/`set_params` as the declared search space; unknown keys raise | `mql5bots.core` |
| **Regression gate** | comparator direction declared **as data** (`CEILING_PARAMETERS`), never an if-branch | `agent-eval-harness` |

**The comparator rule matters at every level:** a metric whose direction is guessed reports an
improvement as a regression and teaches buyers to ignore the gate.

---

## Land-and-expand: the mechanism, not the wish

Expansion is **mechanical**, not aspirational — each product produces the artifact that reveals the
next need:

```
L1 panel → journal shows inconsistent sizing → L2 enforces it
L2 panel → audit trail shows discretion is the leak → L3 automates it
L3 includes → they now own an EA with no validation → L4 validates it
L4 harness → one strategy proven, portfolio isn't → L5 aggregates it
L5 fleet → risk clean, fills still bad → L6 measures execution
L6 execution → infra becomes the constraint → L7 assesses it
```

## What is NOT on this ladder, deliberately

- **No signal product at any level.** The shared breakout child has no live signal; `onnx_bridge`
 is an untrained placeholder whose +56.71% is **one trade**.
- **No performance comparison to a named competitor.** We may cite their *listing facts* (price,
 rating, review count) with the listing as source. Never their results.
- **No latency claim, at any tier, until L7's gate is cleared.**
- **No customers, revenue, AUM or live signal** stated anywhere, because none exist.

## Sequencing

1. **L1+L2 — build the panel.** Book §7.1.10 / §5.8 give the recipe. Highest-value artifact.
2. **Wire sizing through `OrderCalcMargin`** (§6.4.7) so the maths is broker-correct.
3. **L3 — package the includes** with the conformance suite.
4. **L4 — productize the harness.** Its own defect history is the marketing.
5. **L5 — the evidence format**, borrowed from Apex_ULL rather than reinvented.
6. **L6 — build the DOM recorder**, which is also `quote_ladder`'s only path to validation.
7. **L7/L8 — do not open until the gates clear.**
