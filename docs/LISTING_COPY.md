# Listing copy — System A: "Verifiable risk governance for MT5"

**The only listable artifact in this programme.** Every claim in this file is traceable to a number in
the *May use* list near the end. There is **no performance claim anywhere in it**, and that is a hard
constraint rather than a stylistic choice — the reason is stated under *What is withheld, and why*.

---

## What you see in the first 60 seconds

Run it and it answers immediately — no configuration, nothing to set up: it either **publishes a
report** or **refuses it**, and every verdict and every refusal is appended to one hash-chained
log. On the panel shape, the gate's refusal is drawn the moment the panel is attached to a chart.

- **It places no order of its own and transmits nothing to a broker.** An order reaches the broker
  only through the gate, in-process. The panel shape is **read-only** — it draws the verdict and
  the refusal and has no order path.
- **Look first at the refusal line** — the gate's own reason string. A refusal is the product: it
  tells you a report was stopped before its numbers could mislead you.
- Nothing on screen is a return. It shows verdicts and refusals, not profit.

---

## What this is

A **tool and a piece of plumbing for MT5**. Not a signal. Not an EA. Not a strategy. It does not tell
anyone what to trade, and it does not promise a return.

It is the publication gate and the concentration detector that an honest backtest has to pass before
its numbers are worth reading. Each component carries evidence that was measured this session:

| Component | What it does | Measured evidence it carries |
|---|---|---|
| **Publication gate** | REFUSES to publish a report that is missing a required statistic — information ratio, PBO, MinBTL, cost sweep. A missing statistic is a refusal reason, never a pass; `None` means not measured | the gate refuses an unmeasured statistic |
| **Concentration + boundary detector** | Flags a report whose largest winner is a position the tester closed at the end of the window, rather than one the strategy closed | found **+16,405.81** carried on a **−19,684.62** realised loss — a **5.0×** carried/reported ratio |
| **Audit chain** | Verifies an append-only SHA-256 hash chain over a recorded tick stream | `chain_ok=true seal_ok=true` over **1.46M** ticks |
| **Cost model** | Prices a trade at a measured per-symbol cost instead of one flat number | mean **22.2 bps** at $1M notional (max **77.1**), which is **4.44×** the flat **5** bps assumption |
| **Validation adapter** | Reports PBO, deflated Sharpe, MinBTL and information ratio by adapting an existing validation library — it is not reimplemented | PBO **0.657/0.699**; MinBTL **33.1** y; information ratio **−0.574** to **−0.978** on the held-out window |

It ships in two shapes over that one core, because shape is what a discretionary user buys: a **panel**
a trader clicks (for ICP A and ICP B), and an **importable include** an EA author drops into their own
code (for ICP C). Both are surfaces over the same measured core; the core is the part the evidence
covers.

## The category

**"Verifiable risk governance for MT5."**

This is a category-creating listing, not a category entry. The category currently exists on the
marketplace as an *asking price with nothing behind it*: the top-ranked experts' own demos show no
drawdown, no stop and no balance. No listed product carries verifiable risk governance. That omission
is the gap this product fills — and it is the one gap we can fill with evidence that survives
re-running.

## Who it is for (the ICPs)

| ICP | Who they are | What they actually need | What they get |
|---|---|---|---|
| **ICP A** | Prop-firm-constrained trader — must obey a daily-loss or max-drawdown cap or lose the account | enforcement, not signals | the gate's refusal log and the detector's boundary flag |
| **ICP B** | Risk-averse discretionary trader — wants to see the loss before it happens | risk legibility | per-position levels and the money at each level, including the live unrealised loss when there is one |
| **ICP C** | MQL5 EA author / small vendor — must verify their own EA before listing it | verification as plumbing | the gate and the validation adapter as an importable include |
| **NOT an ICP** | Anyone who wants a profitable bot | — | nothing: we have none to sell |

## Evidence boundary

Following the posture of the author's institutional repositories, this section states what is
implemented, what is a stub, and what is **not** exercised.

**Implemented and measured.** The publication gate; the concentration and boundary detector; the
SHA-256 audit-chain verifier; the measured cost model; the validation adapter over an existing
library. Each carries exactly the evidence named in the table above, and nothing more.

**Stub.** The marketplace demo capture — a real session with the position drawn, the entry, stop and
target labelled, and at least one honest losing state — is **required by the listing plan but NOT
produced** in this wave. The listing ships without it, and this line says so rather than implying a
screenshot that does not exist.

**Not exercised.** No live account was traded. No latency figure is quoted, because none was measured
on this host. The cost model was measured at $1M notional on daily bars; it is not a tick-level
execution model. The detector was validated against archived Strategy Tester reports, not against a
live book. The panel was not attached to a live terminal.

## Price and placement

- **Enter the volume band, 39–149.** That is the band with transactions in it: Trade Assistant MT5
 carries a published **216** reviews at **$100** — the seller's published figures, not our results.
- **Do not price into the 700–950 tier.** The listings there (The Patch at **$950**, Floor Watch at
 **$700**) carry **zero** reviews: an asking price, not a cleared one. A tier with a live asking
 price and no reviews is an unvalidated tier. Enter at the volume band and earn upward.
- **Distribution.** The broker channel is the one distribution asset no competitor listing has.

## May use

Every figure below was measured this session. Nothing outside this list may appear as a claim in
listing copy.

- **343** of **348** tests passing in the programme's Python suite.
- The measured data scale: **392,321** bars across **48** symbols, **44** of them at **10** years;
 **114,680** held-out bars over 2010-01-01..2020-10-13.
- **+16,405.81** carried (boundary-closed) on a **−19,684.62** realised loss — a **5.0×**
 carried/reported ratio.
- Cost model mean **22.2 bps** at $1M notional (max **77.1**), which is **4.44×** the flat **5** bps
 assumption.
- PBO **0.657/0.699**; MinBTL **33.1** y required against **6**–**10** y available.
- Information ratio **−0.574** to **−0.978** on the held-out window, negative for all **8** DCC
 clusters.
- Audit chain `chain_ok=true seal_ok=true` over **1.46M** ticks.
- The gate refuses an unmeasured statistic.
- Published listing figures of other sellers (structural, not our results): **216** reviews at **$100**
 inside the 39–149 band; zero reviews at the 700–950 tier.

## May not use

These are forbidden in any listing copy, and are named here only in order to forbid them. Do not write
any of them as a measured fact:

- Any performance claim for any of the **14** bots — no return, no Sharpe, no drawdown improvement, no
 edge. They are measured losers and are withheld; see below.
- `outperforms`, `faster than`, `sub-millisecond`, `zero-latency`, `institutional-grade` — never as a
 claim about this product.
- Revenue, customers, subscribers, clients or AUM — we have none, and no figure may imply otherwise.
- Any latency figure. None was measured on this host.
- `AI-driven`. The components are deterministic plumbing; there is no model here.
- Any claim to beat Bloomberg or Refinitiv.

## What is withheld, and why

The **14** bots are measured losers and are not listed, at any price. Measured this session:

- DCC phase signals: information ratio negative on all **8** clusters, **−0.574** to **−0.978**, on a
 frozen disjoint **10**-year window.
- The FX fleet: **+16,405.81** carried (boundary-closed) on a **−19,684.62** realised loss.
- Minimum backtest length: **33.1** y required against **6**–**10** y available.

A measured loser is listed as nothing, at any price. That is why this file lists a governance tool and
not a strategy — and why the negative results are published here rather than hidden. Being the only
vendor whose numbers survive re-running is the differentiator; it is what earns the right to be
believed, and it is the whole of the pitch.

---

*Traceability: every number above appears in the May use list. The competitor figures (216 reviews at
$100; the $950 and $700 tier) are the sellers' published listing figures, labelled as such, and are
not our results.*
