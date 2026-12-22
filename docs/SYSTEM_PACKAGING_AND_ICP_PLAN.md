# Enhancement → Packaging → ICPs → MT5 Domination → the HFT/ULL/AMM bridge

**The constraint that shapes every line below.** All 14 bots are *measured failures*:
the 6 MQL5 FX bots' reported profit decomposes into **+16,405.81 USD of tester-boundary-closed
positions on a realised loss of −19,684.62**; the 8 DCC phase signals have **negative information
ratio against their own basket (all 8), PBO 0.66–0.70, and a MinBTL of 33 years against 6 available**.

`marketplace-product-positioning` is unambiguous: a **measured loser is listed as nothing, at any
price**, and a product is **withheld when its evidence is absent even if the code is finished**.
So this plan does not sell bots. It sells the **verified machinery**, and it earns the right to
sell a bot later by producing a held-out track record first.

---

## 1. Enhancement — what "enhance" can honestly mean

Three tiers, in strict order. Tier 2 is the trap.

### Tier 0 — the held-out test (mandatory, blocks everything else)
You cannot enhance what you have not validated out-of-sample. **This is now possible for the first
time**: E1 took the data from 71,970 to **392,321 bars**, with **44 of 48 symbols reaching 10 years**.

Procedure: freeze the v2 rules (they already carry `PREREG_SHA256=1da6be13…`), then evaluate on
**years and symbols never inspected** — and publish the result whatever it is. Everything below is
provisional until this runs.

### Tier 1 — fix the defects the measurements actually found
| Defect | Measured | Fix |
|---|---|---|
| FX fleet profit is a **tester artifact** | +16,405.81 carried on −19,684.62 realised | Fix the EA so positions exit on strategy logic, not `end of test`; re-run the grid. **Reported NOT TESTABLE until that grid exists.** |
| Cost was **4.44× too optimistic** | flat 5 bps vs measured **mean 22.2 bps** at $1M (max 77.1) | Score every bot on the measured model. At 22 bps C1/C2/C4/C6 are already dead. |
| Turnover | hysteresis cuts 12.1% but **bites in only 3 of 8** clusters | Apply it only where the signal is not saturated at the ±1 clamp. |
| DCC short leg destroys value | 27–219 pp in 7 of 8 | Already removed in v2 — but **in-sample**, so Tier 0 re-validates it. |

### Tier 2 — what NOT to do
**Do not tune lookbacks, bands or thresholds to the 2020–2026 window.** That is fitting to the
sample, it is the defect this whole programme exists to prevent, and it is why the v2 jump
(+231 pp on C3) is currently **unquotable**.

---

## 2. Packaging them as systems

The unit of sale is **not a signal**. Three systems, each anchored in evidence that exists today.

### System A — "Verifiable Risk Governance for MT5" (a tool + plumbing, never a signal)
The assembled surface, all of it already measured:

| Component | Evidence it carries |
|---|---|
| **Publication gate** (`gate.py`) | REFUSES a report missing IR / PBO / MinBTL / cost sweep; treats `None` as a refusal, not a pass |
| **Concentration + boundary-artifact detector** | Found **5× carried profit** the reports hid; rejects all 7 fleet bots |
| **Audit chain** | SHA-256 chain verified `chain_ok=true seal_ok=true` over **1.46M ticks** |
| **Cost model** | Mean **22.2 bps** at $1M notional, per-symbol, returns `None` when it cannot price |
| **Validation adapter** | PBO / deflated Sharpe / MinBTL / IR via `signalterm`, not reimplemented |

**Shape matters more than features.** The skill is explicit that the *shape* is often why one
product sells and another does not: a **panel a discretionary user clicks** outsells a library an
engine imports. So System A ships **both** — a GUI panel for ICP A/B and an importable library for
ICP C — over one shared core.

### System B — "The Verification Report" (positioning, not a product)
Publish the measured grid: the realised loss, the 33-year MinBTL, the PBO, the carried-profit
decomposition. This is the moat, not a giveaway — **no competitor publishes a disappointing
result**, and every top expert's hero image omits drawdown entirely. Being the only vendor whose
numbers survive re-running is the differentiator. It is what earns the right to sell System A.

### System C — "The Institutional Bridge" (NOT a retail product)
The HFT/ULL/AMM demonstration. It exists to **prove the retail ceiling**, and to route serious
capital to the institutional tier. Never listed on MQL5 as a retail strategy.

---

## 3. ICPs

| ICP | Who | What they actually need | System | Evidence we hold |
|---|---|---|---|---|
| **A — Prop-firm constrained trader** | Must obey daily-loss / max-drawdown caps or lose the account | **Enforcement**, not signals | A (panel) | Gate refusals, concentration detector, margin cap proven on 1-minute-OHLC bars |
| **B — Risk-averse discretionary trader** | Wants to see the loss before it happens | **Risk legibility** | A (panel) | The category gap: top experts show no drawdown, no stop, no balance |
| **C — MQL5 EA author / small vendor** | Needs their own EA verified before listing | **Verification as plumbing** | A (library) | Gate + validation adapter, 343 tests |
| **D — Quant / institutional desk** | Needs the factor space and the latency truth | **The bridge** | C + the SNR space | Θ₁–Θ₇ spec, the ceiling demonstration |
| **NOT an ICP** | Anyone wanting a profitable bot | We have none to sell | — | — |

**Why A is first:** the enforcement tier is **real and empty** — The Patch $950 and Floor Watch $700
carry **zero reviews**, while the volume tier clears at **$39–149 with thousands of downloads**
(Trade Assistant: 4.43 / 216 reviews / $100 / **38,712 downloads**). A category with a live
asking price and no reviews is an **unvalidated** tier. Enter at the volume band and earn upward.

---

## 4. Dominating the MT5 Market — the only defensible route

**You cannot dominate on returns.** No measured edge exists in 14 attempts. Any claim otherwise is
fabrication and would not survive a reader re-running it.

**You can own the category that is empty.** No listed product carries verifiable risk governance —
the top experts' demos show no drawdown at all. Category creation, not category entry:

1. **Name the category**: "Verifiable risk governance for MT5."
2. **Price into the volume band** ($39–149) — the band with transactions in it — not the aspirational
 $700–950 enforcement tier, and never the $30,000 anchor (whose rent is $139–249; the buy price is
 a sticker, not a price).
3. **Ship the panel shape** the category rewards.
4. **Distribute through the broker channel** — the standing 12-squad / 330-agent-slot GTM motion,
 which is a distribution asset no competitor listing has.
5. **Publish the negative results** as the proof of integrity.

Domination here means *being the reference implementation of the category*, not outselling
Quantum Emperor on a return figure we do not have.

---

## 5. Correlating with the Quant / HFT / ULL domination and the AMMs

The honest correlation is a **ceiling demonstration**, not a performance claim. The chain:

```
Retail bots (System A/B) → the ceiling proof (System C) → Quant/HFT/ULL repos → SNR factor space
 governance why retail is capped institutional tier Θ₁–Θ₇
```

**The mechanism, stated precisely:** a retail trader on the best rented MT5 VPS is **milliseconds**
away from the exchange; colocated participants are **microseconds** away. AMMs and market makers
set the price the retail order is filled at. So retail is capped by **architecture, not by
strategy skill** — which is why selling a *faster* retail bot is a losing pitch and selling
*governance* is not.

**The bridge is the demonstration, not a boast:** show the same strategy at retail latency vs.
colocated latency, and show the AMM spread capture. That converts a frustrated retail trader into
an institutional conversation. It also **correlates the existing repos** — `agentic-graph-swarm-kernel`,
`apex-swarm-orchestrator-kernel`, the SNR Θ₅.₂ sensor-fusion/collapse stages, Θ₄ microstructure —
as the institutional tier that retail cannot reach.

**What must never be said:** that the retail bots beat HFT, that any latency figure was measured
on this host (it was not — there is no live feed and no measured latency here), or that the AMM
effect was measured rather than reasoned from architecture.

---

## 6. May use / may not use

**May use (every one measured this session):** 343 tests; 392,321 bars across 48 symbols;
+16,405.81 carried on −19,684.62 realised; 5.0× carried/reported ratio; 22.2 bps mean cost at $1M
(4.44× the flat assumption); PBO 0.657/0.699; MinBTL 33.1 y vs 6.0 y; IR −0.47 to −1.05 on all 8;
+11.62 pp inclusion bias, [+11.62, +407.26] interval; SHA-256 chain verified over 1.46M ticks;
the gate refuses an unmeasured statistic.

**May NOT use:** any performance claim for any of the 14 bots; "outperforms"; "faster than";
"institutional-grade"; revenue, customers, subscribers, AUM; "real-time SEC holdings" (13F is
quarterly, ≤45 days, and **62,399 rows arrived later than that**); "AI-driven"; anything implying
we beat Bloomberg/Refinitiv; any latency figure.

---

## 7. The single highest-leverage build

**Run the held-out test, then list System A.** It is the only route that satisfies both constraints
at once: the governance chassis is the one artifact whose evidence is *already* measured and
defensible, **and** the category it occupies is currently empty. Everything else — the bots, the
returns, the bridge — becomes sellable only after a held-out track record exists, and none of it
becomes sellable by asserting one.
