# Listing — the SYSTEM and the VERIFICATION layer, and the evidence-boundary differentiator

**Unit M3, WAVE_MARKET. Owns:** `docs/LISTING_SYSTEM_AND_VERIFICATION.md`, `out/wave_market/M3.json`.

**Apex Growth Systems LLC.** Two products are listed here — **System A** (the governance chassis) and
**System B** (the verification report). Both are **tools and plumbing**. Neither is a signal, neither is a
strategy, and neither is described as "AI". Neither one's numbers depend on any strategy having an edge —
which is exactly why they are listable while the 14 strategy bots are not.

**Every boundary statement quoted in this document is verbatim, and every one was machine-checked against
the file it is attributed to before it was relied on.** The ledger is `out/wave_market/M3.json`:
**39 quotes, 39 verified, 0 failed** (the quote ledger in `out/wave_market/M3.json` is the authority; this line previously read 36). Where a source hard-wraps its prose the quote is verified
whitespace-collapsed and the source line range is recorded, so a reader can go and look. If a quote had
not verified, it would not appear here.

---

## What you see in the first 60 seconds

No configuration, nothing to set up — each system shows its result the moment it runs.

- **System A (the governance chassis):** the moment a proposal is evaluated you see one of two
  verdicts — an approval, or a **refusal** carrying the gate's own reason — and every verdict lands
  in one hash-chained log. **Look first at the refusals**: they are the record, written with their
  reason, not dropped silently. **It places no order of its own and transmits nothing** — an order
  reaches the broker only through its own gate, in-process.
- **System B (the verification report):** one command prints five sections in a fixed order the
  moment it reads the bot definition. **It is read-only** — it reads the bot's own book and prints;
  it places no trade, runs no EA and starts no Strategy Tester grid. **Look first at the realised /
  carried split** — whether the profit is a realised trade or a position the tester force-closed at
  the window boundary.
- Where a value cannot be computed the literal token `NOT MEASURED` is printed; never a fabricated
  `0.00`.

---

## 0. Evidence boundary of this document (the house posture)

Following the convention the author's institutional repositories use — state what is implemented, what is
a stub, and what is **not** exercised:

- **Implemented here:** two listings (title, short description, feature bullets, the register, and the
  may-use / may-not-use number lists) and one differentiator — a **declared evidence boundary** where the
  category discloses nothing. Every quoted boundary is machine-verified against its source.
- **Stub here:** nothing. There is no code in this document.
- **NOT exercised here:** this unit ran no bot, re-measured no window, compiled no MQL5 source, fetched no
  marketplace listing, and built no institutional repository. It **read** the artifacts named below. The
  four institutional READMEs were **READ ONLY**: none was built, run or tested, and no benchmark in any of
  them was reproduced. Their numbers are *their* declared numbers.
- **No performance claim for any bot.** The 14 strategies are measured losers and stay withheld. Nothing
  here bridges a return. The only thing that bridges is **posture** — the discipline of declaring the
  boundary — and that posture is independent of any strategy's P&L.
- **No commercial claim.** No customers, no subscribers, no revenue and no AUM. None exist.

---

## 1. Classification, stated first: these are tools, not signals

The manifest's classification rule for this unit is that System A and System B are **TOOLS / PLUMBING** —
"never a signal and never 'AI'". The listings below are written inside that classification, not around it.

| | **System A** — the governance chassis | **System B** — the verification report |
|---|---|---|
| what it **is** | a runnable **system**: a portfolio of strategies under one gate, one audit chain | an **instrument**, packaged: one command, any bot, an honest report |
| what it **is not** | not a signal, not an EA, not "AI" | not a signal, not a strategy, not "AI" |
| does it predict direction? | **no** | **no** |
| does it place a trade? | only through its own gate, in-process; it transmits nothing | **no** — it reads a bot definition and prints |
| does its value depend on an edge? | **no** | **no** |
| shape | Python module; the panel and importable-include shapes are documented separately (`docs/SYSTEM_A_PANEL.md`, `docs/SYSTEM_A_LIBRARY.md`) and are **not** re-measured here | Python CLI: `/usr/bin/python3 tools/verification_report.py BOT.json` |
| evidence it carries | refusals recorded with their reason; **one** hash-chained audit log; a 34-test suite | the realised/carried split; the attribution table; a per-basket cost; the decisive gate; a 24-test suite |

The chassis states its own scope verbatim:

> **Every strategy this chassis runs is a measured loser.** *(P01 — `docs/SYSTEM_A_CHASSIS.md`)*

> An order reaches the broker **only** as a `GateReceipt` minted by the gate. *(P06)*

> There is no public path from a strategy to the market that does not pass through `GovernanceGate.evaluate`. *(P07)*

The instrument states its own scope verbatim:

> **MEASURED HERE:** the realised/carried split of a bot's own book *(P08 — `docs/SYSTEM_B_VERIFICATION.md`)*

> **NOT MEASURED HERE:** no EA is run, no Strategy Tester grid is started, no market data is fetched and no trade is placed; the book is read from the bot definition. *(P09)*

**That pairing — what it does, and what it does not do, in the artifact's own words — is the product.**

---

## 2. Listing — **System A: "Verifiable Risk Governance for MT5"**

### 2.1 Title

**Verifiable Risk Governance for MT5 — one gate your portfolio cannot walk around, and one audit chain
that records every verdict and every refusal.**

### 2.2 Short description

A governance chassis for MT5 portfolios. Strategies propose; a single gate decides; the broker accepts
nothing else. Every verdict — approved **and** blocked — and every fill lands in **one** SHA-256
hash-chained log, so the refusals are as inspectable as the trades. Six bypass vectors are attempted by
the test suite and refused. **It never opens a trade of its own, and it has no opinion on direction: it
does not say what to trade, it decides whether what you proposed is allowed.**

### 2.3 Feature bullets

- **One chokepoint, proven.** An order reaches the broker only as a `GateReceipt` minted by the gate. The
  receipt *is* the order — its fields (`strategy`, `action`, `lots`, `stop`, `take`, `price`, `seq`)
  describe exactly what was approved, so a receipt for a small order cannot be reused for a large one.
- **A receipt cannot be forged, replayed, borrowed or edited.** It carries an HMAC-SHA256 tag over those
  fields, keyed by a per-chassis secret the gate and the broker share and nothing else can read, and its
  `seq` is spent on first use. The broker refuses a raw dict, an `Order`, `None`, a forged receipt, a
  replayed receipt, a foreign receipt, a tampered receipt, and a strategy that grabs the broker handle and
  calls it directly — each with a recorded refusal, never a silent no-op.
- **The refusal is the record.** Blocked decisions are appended to the chain with their reason. A block is
  a first-class outcome, not a dropped call.
- **Structural proof, not a promise.** The suite asserts that **exactly one** broker call exists in the
  whole module, and that it lives inside the routing method — a second call would be a bypass. It also
  pins the `on_bar(bar, history, account)` signature: a strategy is never handed the gate or the broker.
- **The positive is proven too.** On a real run the number of orders equals the number of *approved* gate
  events in the chain — no orphan orders. The mechanism is not "always refuse": an in-limit proposal is
  admitted and its receipt verifies.
- **Portfolio-level caps no single strategy can see.** Position-count cap (shared), correlation cap (two
  strategies that are really one bet may not both hold), total-open-risk cap, per-strategy drawdown budget
  (one offender is stood down and flattened without punishing the rest), and a latched kill-switch that
  only an explicit `reset()` re-arms.
- **One chain, every verdict and every fill.** A single hash chain over the whole portfolio, not one log
  per strategy.
- **The suite has teeth, and the teeth are demonstrated.** Disabling the receipt tag check makes 6 tests
  fail; disabling the one-time `seq` check makes the replay test fail. Each mutation is detected and the
  source is restored byte-identically.
- **Python, and it does not need a compiler.** *(P02 — `docs/SYSTEM_A_CHASSIS.md`)*

> **No `.mq5` was touched by this unit.** *(P02)*

### 2.4 The register

Written in the register the enforcement tier already uses, quoted from this wave's own manifest
(`docs/WAVE_MARKET_MANIFEST.tsv`):

- **"it never opens a trade"** *(R01)*
- **"no strategy, no opinion on direction"** *(R02)*
- **"one rule. No exceptions."** *(R03)*

The tier sells the **mechanism**, never a return. System A is a mechanism. Its value is that the
governance is real, the audit chain is real, and the gate cannot be walked around.

### 2.5 Evidence boundary — System A

- **Implemented and measured on this host:** the chassis module, its 34-test suite, and
  `docs/SYSTEM_A_CHASSIS.md`.
- **No MQL5 source was touched, compiled, or run by the unit that built this.** There is no
  `Result: N errors` line to quote because no MQL5 source was modified — the chassis is Python.
- **No live or demo account was traded.** *(P03)* The broker is an in-process record, and no order is
  transmitted anywhere:

  > **No live or demo account was traded.** *(P03)*

  > The broker here is an **in-process record**, not a broker connection *(P04)*

- **No performance figure is claimed.** *(P05)* The run reports orders, approvals, blocks and a
  chain-verification flag — the governed state of a portfolio of losing rules.

  > **No performance figure is claimed.** *(P05)*

- **The portfolio it governs has no edge, and the listing says so.** `build_default_portfolio()` wires the
  six registered fleet strategies named in `DEFAULT_PORTFOLIO`. Listing them is a wiring choice, never an
  endorsement: every one is a measured loser, or — for the tooling entries — not a signal at all.
- **The panel and include shapes are documented elsewhere and are not re-measured here**
  (`docs/SYSTEM_A_PANEL.md`, `docs/SYSTEM_A_LIBRARY.md`).

### 2.6 May use / may not use — System A

**May use** (each a field of a named source):

- the six refused bypass vectors, each with its refusal reason — `docs/SYSTEM_A_CHASSIS.md`;
- **exactly one** broker call in the module, asserted over the source — same source;
- orders **equal** approvals, no orphan orders — same source;
- the mutation result: disabling the tag check fails **6** tests, disabling the one-time check fails the
  replay test — same source;
- the five portfolio-level caps and the latched kill-switch — same source;
- **34** tests green on the chassis suite — same source;
- the register lines **"it never opens a trade"**, **"no strategy, no opinion on direction"**,
  **"one rule. No exceptions."** — `docs/WAVE_MARKET_MANIFEST.tsv`;
- the self-declared boundaries P01–P07, verbatim.

**May not use** (named here only to forbid them — never as a measured fact about this system):

- any return, Sharpe, drawdown-improvement or win-rate figure for System A or for any bot it governs;
- the words `outperforms`, `faster than`, `profitable`, `sub-millisecond`, `zero-latency`,
  `institutional-grade`, `AI-driven` as a description of this system;
- any claim that the chassis makes a strategy better, or that governing a losing portfolio changes its
  outcome;
- any latency figure for this system — **none was measured on this host for this document**;
- customers, subscribers, revenue or AUM — none exist.

---

## 3. Listing — **System B: "The Verification Report"**

### 3.1 Title

**The Verification Report — one command, any bot, an honest report. Including when the answer is no.**

### 3.2 Short description

Point it at a bot definition and it prints five things, in a fixed order: where the profit came from
(realised trades, or positions the tester force-closed at the window boundary), whether any measurable
feature separates winners from losers, what cost was charged **for that basket**, what the bot did
out-of-sample after cost, and whether it beat simply holding the basket. The bot is **data**, not a
hard-coded id, so it runs on a bot it has never seen. **It does not run an EA, start a Strategy Tester
grid, fetch market data, or place a trade.** It reads the bot's own book. A report that loses says so and
exits non-zero — the instrument is useful precisely when the answer is "this bot does not beat the
alternative".

> The report's value is that it tells the truth about a bot — **including one that fails**, which is the usual outcome. *(P11 — `docs/SYSTEM_B_VERIFICATION.md`)*

### 3.3 Feature bullets

- **One command, any bot.** `/usr/bin/python3 tools/verification_report.py BOT.json`. The bot definition
  is data; the tool runs on a bot it has never seen.
- **The realised / carried split.** MT5's Strategy Tester force-closes every position still open when the
  window ends and writes `end of test` on that closing deal. That profit is **CARRIED** — an open position
  marked to market at an arbitrary calendar date — never a trade the strategy chose to exit. The report
  separates the two and asserts `reported = realised + carried` exactly.
- **The attribution table.** Per-feature separation of winners from losers. `auc` is the probability a
  random winner scores above a random loser; `0.5` is no separation. **`None` means NOT MEASURED** — a
  feature with no variation, or a sample with one class — and it is never printed as `0` or `0.5`.
- **The cost model, charged PER BASKET.** The cost is the bot's own measured mean, charged per position
  change in bps of traded notional (a round trip is two changes). One programme-wide constant is the defect
  the model exists to prevent. So the definition **must** declare `cost_bps`, and a definition that does
  not is **REFUSED** — there is no silent default.
- **The decisive gate — `strict_verdict()`.** Beating the alternative is a condition *in* the gate, not a
  note beside it: **`loses-to-alternative`** (the gate passed but the rule did not beat holding the basket
  — a tie is not beating it) and **`alternative-not-measured`** (the gate passed and no alternative was
  recorded; a pass against an unmeasured alternative is refused, not granted).
- **A non-zero exit is a feature.** It exits `0` only when the decisive gate certifies the bot, and `3`
  otherwise.
- **It tells you which run produced its number.** The cost decomposition in circulation is the one
  `tools/verification_report.py --fleet` prints — carried **+16,405.81** on realised **−19,684.62**,
  reported **−3,278.81**, ratio **5.00×**. An earlier wave's run is recorded as superseded so a reader is
  not misled.
- **The book arithmetic agrees exactly with the wave's frozen instrument.** A test asserts the tool's
  arithmetic matches `mql5bots.respec.fade_extreme.window_economics` / `gate_result` on a shared book, so
  the packaged product cannot drift from the instrument it packages.
- **It runs on a bot it has never seen** — a synthetic held-out bot (`HeldOut_Alpha_2026`) plus a book
  from a never-seen strategy, asserted in the suite.

### 3.4 The register

The same register: it does not say what to trade, it does not say a bot is good, and it does not sell a
return. It answers one question — *does this bot beat the alternative it could have been spent on?* — and
prints the reasons either way. Where a value cannot be computed, the literal token `NOT MEASURED` is
printed; never a fabricated `0.00` that reads as "broke even".

### 3.5 Evidence boundary — System B

> **NOT MEASURED HERE:** no EA is run, no Strategy Tester grid is started, no market data is fetched and no trade is placed; the book is read from the bot definition. *(P09)*

> **No window in this programme is virgin.** *(P10 — `docs/SYSTEM_B_VERIFICATION.md`)*

- **No window in this programme is virgin.** DEV and TEST were both read by earlier waves, and for some
  clusters the lever was chosen *on* the test window. The protocol is a **discipline**, not a claim of
  uncontaminated out-of-sample data.
- **It does not supply an edge, and does not claim one.** No bot in this fleet has an edge; a "winning
  product" here is a **system and a packaged product**, never a retro-fitted edge.
- **`None` is NOT MEASURED, never `0`.** An unmeasured AUC, an unpriceable cost, an empty window and an
  unrecorded alternative all stay `None` and print as `NOT MEASURED`; a zero-trade window yields
  `not-measured`, never a `0.00%`.
- **The instrument's own refutation case, quoted as a refutation.** The decisive gate exists because the
  old profitability gate does not test whether a rule beats holding the basket: one measured case cleared
  the literal gate on TEST and still lost to buy-and-hold on the same window and axis by **1150.35 pp**
  (`docs/SYSTEM_B_VERIFICATION.md` §2.5). That is a **measured failure**, quoted here as the reason the
  gate exists. It is **not** a claim about any bot's returns and may not be quoted as one.
- **24 tests green** on `tests/test_system_b_verification.py`.

### 3.6 May use / may not use — System B

**May use** (each a field of a named source):

- the five report sections and their fixed order — `docs/SYSTEM_B_VERIFICATION.md`;
- the realised/carried split, asserted exactly as `reported = realised + carried` — same source;
- the fleet decomposition: carried **+16,405.81**, realised **−19,684.62**, reported **−3,278.81**, ratio
  **5.00×**, from `tools/verification_report.py --fleet` — same source (§7 and the cost-decomposition
  table), with the tool named;
- **`None` = NOT MEASURED**, and a missing `cost_bps` is a **REFUSED** definition, not a default — same
  source;
- the two refusal verdicts **`loses-to-alternative`** and **`alternative-not-measured`** — same source;
- exit `0` certified / `3` otherwise — same source;
- the boundary quotes P08, P09, P10, P11, verbatim;
- **24** tests green — same source.

**May not use** (named here only to forbid them):

- any reading of System B's output as a performance claim for any bot;
- the refutation case's figures as a positive result — the source's own instruction is that it is a
  refusal, and it is quoted here as one;
- `outperforms`, `faster than`, `profitable`, `sub-millisecond`, `zero-latency`, `institutional-grade`,
  `AI-driven` as a description of this instrument;
- any claim that the report makes a bot profitable, or that passing the gate implies an edge;
- customers, subscribers, revenue or AUM — none exist.

---

## 4. The differentiator — a DECLARED EVIDENCE BOUNDARY, where the category discloses nothing

This is the part of the listing that no competitor listing contains, and it is the reason System A and
System B are sellable at all. It is **not a capability**. It is a **posture**, and the proof is the
author's own artifacts.

### 4.1 What the category discloses: **0 of 4**

The reading artifact `docs/RETAIL_CEILING_AND_BRIDGE.md` (listings fetched 2026-10-13) records, for each
of the category's top listings, `Risk metrics shown: **none**` *(C02 — `docs/THE_BRIDGE.md`)*, and
concludes verbatim:

> **The market-leading demonstrations do not disclose drawdown.** *(C01 — `docs/RETAIL_CEILING_AND_BRIDGE.md`)*

**0 of 4** of the category's top listings disclose a risk metric — no maximum drawdown, no stop drawn, no
account balance, no calendar dates, no modelled cost. That is an observation about **their** listings and
**their** disclosure, not a claim about their quality and not a claim about our performance. This unit did
not re-fetch those listings; the figures are quoted from the reading artifact on disk, which states its own
fetch date.

### 4.2 What the author's own artifacts disclose: **4 of 4**

**4 of 4** of the same author's institutional READMEs carry an explicit evidence boundary — a "stub", a
"not exercised", or a withdrawn-claim statement. `docs/THE_BRIDGE.md` transcribes **14** verbatim quotes
(5 + 3 + 3 + 3). This unit **re-verified them against the READMEs themselves, READ ONLY**, and verified
**15** distinct boundary lines from the same four files: the 15th is the withdrawn-comparison sentence,
which `docs/THE_BRIDGE.md` quotes in prose rather than as a blockquote (§8, below).

**`Apex_ULL/README.md`** — the house style:

> each implementation keeps its own evidence boundary. *(I01)*

> Component tests; feed DPDK port is explicitly a stub *(I02)*

> A pass is component correctness evidence under the executed conditions, not a production-readiness certificate. *(I03)*

> Synthetic network sends, risk examples and Python timings do not establish licensed benchmark compliance. *(I04)*

> Cross-family rankings, the overall STAC score and the mismatched competitive superiority comparison are withdrawn. *(I05)*

> Example revenue and costs are assumptions, not observed customer outcomes. *(I06)*

**`Apex_Tick/README.md`**:

> No FPGA board, exchange session or STAC benchmark is exercised by this release. *(I07)*

> This is finite simulation coverage, not a proof of all interleavings or a production safety claim. *(I08)*

> No physical timing, placement-and-route, formal proof, line-rate Ethernet or live trading result is claimed. *(I09)*

**`Apex_QuantFabric/README.md`**:

> It is not a live trading engine, an official STAC implementation, a profitability claim or an NVIDIA partnership. *(I10)*

> it is not a trained model or trading strategy *(I11)*

> No enterprise product or incorporated company is asserted by this release. *(I12)*

**`swarm-substrate/README.md`**:

> A reference implementation of the trust substrate underneath multi-agent swarm orchestration — proof that it composes, not a diagram of how it might. *(I13)*

> Consensus (both the flat quorum and the hierarchical committee version) is single-round, no network, no view changes — not a production BFT protocol like PBFT, Tendermint, or HotStuff. *(I14)*

> The Raft network transport is simulated in-process, not real sockets — the protocol logic is real and a real transport would plug in unchanged, but this repo doesn't ship one. *(I15)*

Each of those is a **refusal to overstate**: a table column named *Boundary*, a named stub, a withdrawn
comparison, a declined enterprise claim, a named simulation limit. That is the asset.

### 4.3 The correlation — retail product and institutional work, each quoting what it declares about itself

The correlation is the whole argument, and it is made by quotation, not by assertion. **Same author, two
postures:**

| | the author's own **retail/programme artifacts** (what they declare about themselves) | the author's own **institutional repositories** (what they declare about themselves) |
|---|---|---|
| the withheld list | > **The 14 bots stay withheld.** *(P16 — `docs/WAVE_MARKET_BRIEF.md`)* | > No enterprise product or incorporated company is asserted by this release. *(I12)* |
| the stub | > **NOT PRODUCED** — the OS-level pixel-capture path is approval-gated on this host and synthetic input does not reach Wine. *(P13 — `docs/WITHHELD_AND_WHY.md`)* | > Component tests; feed DPDK port is explicitly a stub *(I02)* |
| what is not exercised | > **NOT MEASURED HERE:** no EA is run, no Strategy Tester grid is started, no market data is fetched and no trade is placed *(P09 — `docs/SYSTEM_B_VERIFICATION.md`)* | > No FPGA board, exchange session or STAC benchmark is exercised by this release. *(I07)* |
| the withdrawn claim | > **No performance figure is claimed.** *(P05 — `docs/SYSTEM_A_CHASSIS.md`)* | > Cross-family rankings, the overall STAC score and the mismatched competitive superiority comparison are withdrawn. *(I05)* |
| the refused commercial claim | > **No performance claim for any bot.** The 14 strategies are **measured losers** and stay withheld. *(P15 — `docs/SYSTEM_C_BRIDGE.md`)* | > Example revenue and costs are assumptions, not observed customer outcomes. *(I06)* |
| the simulation, named as one | > A rendering is not a capture and is not substituted for one. *(P14 — `docs/WITHHELD_AND_WHY.md`)* | > This is finite simulation coverage, not a proof of all interleavings or a production safety claim. *(I08)* |

**The same convention appears on both sides of the retail line.** The institutional READMEs declare a
boundary; this programme's own retail artifacts declare theirs, in the same shape. The withheld list is
not a footnote to the retail product — it **is** one of its deliverables:

> This list is a **deliverable, not an omission.** *(P12 — `docs/WITHHELD_AND_WHY.md`)*

That is what the listing sells: a seller who tells you what the artifact does **not** do, on the same page
where he tells you what it does. The category's top listings disclose no risk metric at all; these
artifacts declare their boundary **in their own words**, and the declaration is verifiable by a stranger
because the artifacts are on disk.

### 4.4 What does NOT transfer — no capability is invented for any artifact

- The institutional repositories were **READ ONLY**. None was built, run or tested, and no benchmark in any
  of them was reproduced. Their numbers are *their* declared numbers.
- `Apex_ULL`'s low-latency host foundation does **not** make any MT5 bot low-latency. Its own README states
  what its baselines are and are not *(I03, I04)*.
- `Apex_Tick`'s RTL core is a **simulation**, not a shipped board — its own README says so *(I09)*.
- `Apex_QuantFabric` is a **synthetic workstation release gate**, not a live trading engine, and its toy
  predictor "is not a trained model or trading strategy" *(I11)*.
- `swarm-substrate`'s control plane replicates over an **in-process simulated transport**; a real socket
  transport "would plug in unchanged" but "this repo doesn't ship one" *(I15)*.
- **None of the four repos makes a profitability claim either.** They cannot be cited to support a return
  for any of the 14 bots. The bridge carries **discipline, not alpha**.
- **System A and System B are not "AI".** The components are deterministic plumbing; there is no model
  here. One fleet entry (`Apex_ONNXBridge`) is a **deterministic UNTRAINED placeholder**, and describing it
  as AI would be misrepresentation — it is withheld as plumbing, not sold as intelligence.
- **No institutional benchmark number is presented as this fleet's measurement.** No latency figure was
  measured on this host for this document, and none is presented as a project benchmark.

---

## 5. What is withheld — the deliverable

**All 14 bots are withheld, at any price.** The measured reason, in three parts:

1. **The feed understates cost.** Every fleet backtest is MT5 `Model=1` — a 1-minute-OHLC feed, quoted
   verbatim from the wave brief:

   > on a 1-minute-OHLC feed that *understates* cost *(P19 — `docs/WAVE_MARKET_BRIEF.md`)*

   A cost that is understated in the measurement cannot be corrected by polishing the strategy.
2. **The out-of-sample information ratio is negative.** The 8 DCC phase signals are **positive in absolute
   returns but carry a NEGATIVE information ratio on all 8** (−0.574 to −0.978) on a frozen, provably
   disjoint 10-year window (2010-01-01 → 2020-10-13, 114,680 bars). They lose to simply holding their own
   basket, with **PBO 0.657/0.699** and **MinBTL 33.1 y against 6–10 available**. Source:
   `docs/WITHHELD_AND_WHY.md`; `docs/SYSTEM_C_BRIDGE.md` §3.1.
3. **The fleet's reported profit is carried, not earned.** The *reported* net of **−3,278.81 USD** is
   carried profit of **+16,405.81 USD** — positions the tester force-closed at the window boundary —
   sitting on top of a realised loss of **−19,684.62 USD**, with **28 of 50** report cells flagged as
   having their top winner carried. Source: `docs/MQL5_CONCENTRATION_FIX.md`; re-derived by
   `tools/verification_report.py --fleet` (`docs/SYSTEM_B_VERIFICATION.md` §7).

The wave brief states the constraint on every unit in this wave, and this unit is inside it:

> **The 14 bots stay withheld.** *(P16 — `docs/WAVE_MARKET_BRIEF.md`)*

> **No unit in this wave may write a performance claim for any bot.** *(P17)*

> Polishing a refuted strategy toward listability does not make it listable — it makes the collapse worse, because the one thing a buyer does is re-run the grid. *(P18)*

**What launches is the management and governance layer. What is withheld is the signals.** The withheld
list is stated first because a launch that does not say what it withholds is the thing this programme
exists to avoid.

**The gate that would change this answer:** a bot becomes listable as a strategy when it clears a held-out
test that is **positive AND carries a positive information ratio**, on a feed that does not understate
cost. That is a condition, not a verdict — and it is the only thing that moves a bot out of `withheld`.

---

## 6. May use / may not use — the whole-document number list

**May use** (each a field of a named source document on disk, or a machine-verified quote):

- the 14 withheld bots, and the three measured reasons in §5 — `docs/WITHHELD_AND_WHY.md`,
  `docs/WAVE_MARKET_BRIEF.md`, `docs/MQL5_CONCENTRATION_FIX.md`;
- the decomposition **+16,405.81 carried / −19,684.62 realised / reported −3,278.81**, ratio **5.00×**,
  produced by `tools/verification_report.py --fleet` — `docs/SYSTEM_B_VERIFICATION.md`;
- the 8 DCC signals' information ratio **−0.574** to **−0.978**; **PBO 0.657/0.699**; **MinBTL 33.1 y**
  against **6–10** available — `docs/WITHHELD_AND_WHY.md`;
- **28 of 50** report cells flagged — `docs/MQL5_CONCENTRATION_FIX.md`;
- **0 of 4** top listings disclose a risk metric — `docs/RETAIL_CEILING_AND_BRIDGE.md`,
  `docs/THE_BRIDGE.md`;
- **4 of 4** institutional READMEs declare an evidence boundary; **14** verbatim quotes in
  `docs/THE_BRIDGE.md`, **15** verified by this unit — `docs/THE_BRIDGE.md` and the READMEs themselves;
- the register lines **"it never opens a trade"**, **"no strategy, no opinion on direction"**,
  **"one rule. No exceptions."** — `docs/WAVE_MARKET_MANIFEST.tsv`;
- **34** tests on the chassis suite; **24** tests on the verification suite;
- every verbatim boundary quote in this document (I01–I15, P01–P19, C01–C02, R01–R03), each verified
  against its source in `out/wave_market/M3.json`.

**May NOT use** (named here only to forbid them — never as a measured fact):

- any performance claim for any of the **14** bots — no return, no Sharpe, no drawdown improvement, no win
  rate;
- `outperforms`, `faster than`, `profitable`, `sub-millisecond`, `zero-latency`, `institutional-grade`,
  `AI-driven` as a measured fact about System A, System B, or any bot;
- any latency figure presented as measured on this host, or as an execution benchmark — none was measured
  here;
- revenue, customers, subscribers, clients or AUM — **none exist**;
- a competitor's review count or download count presented as our own traction;
- any capability for an institutional repository that its own README declares to be a stub, simulated, or
  not exercised;
- any claim that the governance chassis improves a strategy's outcome, or that the verification report
  confers an edge.

---

## 7. Numbers this document produced (each from a command run this session)

- Quote ledger: **39** quotes, **39** verified, **0** failed; **10** of the 36 required
  whitespace-collapsed matching because their source hard-wraps its prose (`out/wave_market/M3.json`
  records the mode and the source line range for every one).
- Institutional READMEs read (READ ONLY): **4**. Boundary lines verified in them: **15** (against the
  **14** blockquotes `docs/THE_BRIDGE.md` transcribes).
- Full suite baseline measured at the start of this unit with `/usr/bin/python3`: **2186 passed,
  6 skipped, 1 xfailed, 0 failed**.
- Bots re-run by this unit: **0**. Windows re-measured: **0**. MQL5 sources compiled: **0**. Listings
  fetched: **0**. Performance claims made for any bot: **0**. Commercial claims made: **0**.

---

## 8. Verification of the quotes, and the discrepancies found (stated, not hidden)

1. **Three of `docs/THE_BRIDGE.md`'s swarm-substrate quotes are continuous prose spanning hard-wrapped
   README lines.** They are **verbatim after whitespace collapse** and their source line ranges are
   `3–4`, `136–138` and `144–146` of `swarm-substrate/README.md`. They are quoted here in that collapsed
   form and flagged as such rather than silently presented as single lines. The other **12** of the 14
   verify as exact single-line substrings.
2. **Quote count: 14 or 15?** `docs/THE_BRIDGE.md` counts **14** verbatim quotes (**5 + 3 + 3 + 3**) and
   prints the withdrawn-comparison sentence (*I05*) inside its prose rather than as a blockquote. This
   unit verified **15** distinct boundary lines in the same four files. Both numbers are stated; the
   difference is a counting convention, not a missing quote.
3. **Carried/reported ratio.** `docs/WITHHELD_AND_WHY.md` records **4.80×**; `docs/MQL5_CONCENTRATION_FIX.md`,
   `docs/SYSTEM_A_PACKAGING_SPEC.md` and `tools/verification_report.py --fleet` record **5.00×** from a
   different run. `docs/SYSTEM_B_VERIFICATION.md` instructs a writer to quote the **5.00×** figure and name
   the tool that produced it; this document does that and records the **4.80×** figure here so a reader is
   not misled. The two decompositions are ~140 apart on realised. Source: `docs/SYSTEM_C_BRIDGE.md` §8.1.
4. **`Apex_FadeExtreme`'s six-year realised figure is in conflict across sources** — `+366.79` in the
   current brief versus `−1,236.28` in an earlier wave. **This document quotes neither**, because neither
   is needed for the differentiator and quoting a bot's figure here would invite a performance reading.
   The conflict is recorded as the source documents record it.

---

## 9. What this unit did NOT do

- It did not run any bot, re-measure any window, or re-derive any fleet figure.
- It did not compile, run or test any MQL5 source, and did not build, run or test any institutional
  repository.
- It did not fetch or re-fetch any marketplace listing.
- It did not write a performance claim for any bot, and did not write a commercial claim of any kind.
- It did not invent a capability for System A, System B, or any institutional repository: where an artifact
  was not built, run or re-measured, this document says so in the same sentence in which it is named.
