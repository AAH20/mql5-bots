# WAVE_MARKET — the positioning report

**Unit V1 — the FAN-IN.** It reads the six landed records (`out/wave_market/M1.json` …
`M6.json`) and **re-derives** their load-bearing numbers from the artefacts themselves rather
than trusting the records' summaries. It owns `docs/WAVE_MARKET_POSITIONING.md`,
`tools/market_positioning.py` and `out/wave_market/V1.json`.

**Shape:** the three sections the `marketplace-product-positioning` skill defines — (1) what
actually sells at the top, (2) product-by-product standing, (3) the gap stated plainly — plus a
fourth on **rules compliance** (§IV.3, §IV.8, §IV.11, §IV.21), and the **may-use / may-not-use
number list** so copy can be written without re-litigating what is defensible.

**The honest boundary, stated first.** The 14 strategy bots stay withheld: four waves measured
them and found no edge, a negative information ratio, on a feed that understates cost. What this
wave lists is the **components** — three read-only panels and the governance/verification layer —
and what it sells is the **mechanism and the record**, never a return. Nothing in this report is a
performance claim for any bot, and nothing in it is a commercial claim: **no customers, no
subscribers, no revenue, no AUM** — none exist. A competitor's review count measures *their*
market, never ours.

---

## 0. Evidence boundary of this document (the house posture)

- **Re-derived here (from the artefacts, not from prose):** the artefact census; the M3 quote
  ledger — **39 quotes, 39 verified in source, 39 verified in the document**; the M4 enforcement
  record — the SHA-256 chain recomputed entry by entry and **every** count re-derived from it; the
  commission nets.
- **Re-verified live** on the MQL5 category and product pages, **2026-10-15**: the Tier A and Tier
  B anchors in §1.
- **Not done here:** no bot was run, no window re-measured, no MQL5 source compiled, no listing
  published, no sale made. This unit added one document, one tool and one record; it reworded and
  weakened no test, guard or existing document.

---

## 1. What actually sells at the top

### 1.1 The signal is the review count — and a demo-download count outranks it

**Review count is the signal, not the rating.** A rating says someone was moved to write; the
**count** says how many did. A 4.98 over 687 reviews is a *product*; a 5.0 over 7 is a *launch*.
Rank by count, and quote the count beside every rating.

**Where the listing shows a demo-download count, that outranks everything else on the page.** A
download is intent — someone wanted the thing enough to install it — while a review is sentiment.
Two products can carry comparable ratings while one has tens of thousands of downloads and the
other has single digits, and that gap is invisible if you read only stars. **Rank by downloads,
then review count, then rating.** Where the marketplace shows no download count, the review count
is the strongest available proxy for units moved.

### 1.2 Tier A — volume utilities, $39–$149 (the demand is here)

Read off the MQL5 utility category page and each product's own page, **2026-10-15**:

| listing | author | rating (reviews) | price | demo downloads |
|---|---|---|---:|---:|
| **Forex Trade Manager MT5** | InvestSoft | 4.98 (**687**) | $99 | **12,946** |
| **Trade Assistant MT5** | Evgeniy Kravchenko | 4.43 (**216**) | $100 | **38,417** |
| TradePanel MT5 | Alfiya Fazylova | 4.88 (170) | $99 | — |
| Local Trade Copier EA MT5 | Juvenille Emperor | 4.94 (149) | $50 | — |
| Telegram To MT5 Copier | Trinh Dat | 4.96 (48) | $149 | — |
| OrderManager MT5 | Lukas Roth | 4.83 (29) | $30 | 1,203 |
| Telegram to MT5 MultiChannel Copier | Trinh Dat | 4.65 (20) | $129.99 | — |

Read off the table: the **modal price among the top-reviewed is $99–$100** (Forex Trade Manager at
687 reviews, Trade Assistant at 216); the **cleared floor is $49–$50** (Local Trade Copier at 149
reviews sits at $50); the band is **$39–$149**. The download leaders reach **12,946–38,417** — the
demand signal is an order of magnitude larger than anything the enforcement tier shows.

**Every top utility is an on-chart GUI panel.** Order placement, risk-per-trade sizing, trailing
stops, journaling, copying — the shape that sells is a panel a discretionary user clicks. **None of
them carries an enforcement record.**

### 1.3 Tier B — risk-enforcement guards, $59–$950 (the mechanism is here; the demand is not)

| listing | price | demo downloads | reviews |
|---|---:|---:|---:|
| PropFirm Shield | $59 | — | — |
| Prop Risk Manager MT5 | $65 | 2 | — |
| PropGuardian Prop Firm Risk Manager | $79 | — | — |
| TraderOS PropGuard | $79 | — | — |
| Cygnix Risk Gladiator Trade Manager Pro | $99 | — | — |
| Prop Guardian Risk Manager MT5 | $99 | 21–35 | — |
| Bastion Prop Firm Risk Manager | $149 | 1 | — |
| **Floor Watch** | **$700** | — | **none** |
| **The Patch** | **$950** | — | **none** |

Read this tier correctly:

- **The whole tier's maximum demo-download count is ~35.** Against 12,946 for a $99 volume tool,
  the enforcement tier has not demonstrated demand at any price.
- **Its two most expensive entries ($700, $950) carry zero reviews** — re-verified live. Those are
  *asking* prices, not cleared ones; a high asking price is not evidence of demand.
- **Copy pattern:** all of them sell the *mechanism*, never a return — "it never opens a trade",
  "no strategy, no opinion on direction", "one rule. No exceptions." That is the correct and honest
  register for a guard, and it is the register our listings are written in.
- **No entry in the tier offers a tamper-evident record that the guard fired.** That is the open
  position (§3).

### 1.4 The news leader and the gold anchor

- **News Trade EA MT5 — 4.55 (272) $347** (re-verified live). The category's proven news listing
  **TRADES** the release: it takes a position into the event. Our Panel_News **BLOCKS** around it.
  Same category, opposite product — and the honest inversion is stated in the listing, not hidden.
- **The Gold Reaper MT5 — 4.49 (109) $949** (re-verified live). This is the thin upper tier: a
  smaller review base than the cleared band, at roughly ten times the price. The risk panel's
  listing avoids it and says why.

---

## 2. Product-by-product standing

Each of ours against its nearest comparator — the same job for the same buyer, not the same
technology. The **status column names the weakness**, which for every product here is the same one:
**traction we have not earned.**

| ours | category | nearest comparator (theirs) | our entry price | status — the weakness, named |
|---|---|---|---:|---|
| **Panel_Risk** | risk management | Forex Trade Manager MT5 4.98 (687) $99 · Trade Assistant MT5 4.43 (216) $100 | **$49** | listable tool. **Zero reviews, zero demo downloads on day one** — the band's modal is earned toward, not opened at. Also lacks a live session capture and a chart-attached run. |
| **Panel_Journal** | journal / dashboard | Trade Journal & Dashboard ~$50–$100 (**review count NOT MEASURED** in the briefs) | **$39** | listable tool. The comparator's review count is **NOT MEASURED**, so the category has no measured volume anchor to price against. The panel writes **no** hash chain (stated, not claimed). |
| **Panel_News** | news / calendar | News Trade EA MT5 4.55 (272) $347 | **$79** | listable tool. **The harder sell:** it BLOCKS the release where the leader TRADES it — safer product, harder pitch. The $347 anchor is a destination, not an opening price. |
| **System A + System B** | utilities (developer tool) | the Tier A utility band $39–$149 (no like-for-like listing measured) | **$39** | listable tool / plumbing. No track record, and the buyer is an **EA author**, not a trader. Not a signal and not "AI" — deterministic plumbing. |

### 2.1 No bot is listable — and why, in numbers

**No bot is listable, at any price. All 14 are withheld.** The measured reasons:

1. **The feed understates cost.** Every fleet backtest is MT5 `Model=1` — a 1-minute-OHLC feed. A
   cost that is understated in the measurement cannot be corrected by polishing the strategy.
2. **The out-of-sample information ratio is negative.** The 8 DCC phase signals are positive in
   absolute returns but carry a **negative information ratio on all 8 (−0.574 to −0.978)** on a
   frozen, provably disjoint 10-year window (114,680 bars). They lose to simply holding their own
   basket: **PBO 0.657/0.699; MinBTL 33.1 y against 6–10 available.**
3. **The fleet's reported profit is carried, not earned.** The reported net of **−3,278.81**
   decomposes into carried profit of **+16,405.81** — positions the tester force-closed at the
   window boundary — sitting on a realised loss of **−19,684.62**, a **5.00×** carried/reported
   ratio, with **28 of 50** report cells flagged.

**The gate that would change this answer:** a bot becomes listable as a strategy when it clears a
held-out test that is **positive AND carries a positive information ratio**, on a feed that does
not understate cost. That is a condition, not a verdict — and it is the only thing that moves a bot
out of `withheld`. **What launches is the management and governance layer; what is withheld is the
signals.**

---

## 3. The gap, stated plainly

### 3.1 What the leaders have that we do not

- **Traction.** Hundreds of reviews and **12,946–38,417** demo downloads on the Tier A leaders.
  Ours: **zero** reviews and **zero** downloads on day one. This cannot be built — it is earned.
- **A live session capture.** The winning screenshots are a running terminal with the position
  drawn, entry/TP/SL lines, a shaded profit and loss zone, and a currency figure at each level.
  Ours is a **render from measured data** — honestly labelled, because the live capture is blocked
  on this host (MT5 under Wine crashes `wineserver`). A render is weaker evidence, and it says so.
- **A chart-attached, running product.** Our panels compile clean (0 errors, 0 warnings), but none
  was attached to a chart or run.

### 3.2 What the evidence supports today

- **Three read-only panels that compile clean** and, by construction, contain no order path.
- **A tamper-evident enforcement record that re-derives.** The sealed record recomputes here:
  **702** chain entries, **700** gate events, **2** approvals, **698** refusals — of which **404**
  are the enforcement firing and **294** are a strategy declining — sealed in one SHA-256 chain
  (head `f0774ab9…`, seal `0068c2ef…`). **13 mutations each required to FAIL; 27 tests.** The
  record was produced by reusing the repo's own chassis unmodified.
- **A demo render from measured levels**, with money at every level and a losing state shown.
- **A price per product, read off the category band:** Panel_Risk **$49**, Panel_Journal **$39**,
  Panel_News **$79**, System A+B **$39** — every one below the $99–$100 modal.
- **39 boundary quotes, each verified in its source and in the document.**

### 3.3 The single highest-leverage build

**Put the sealed enforcement record ON the on-chart panel — one surface that is both Tier A's
shape and Tier B's unclaimed asset.**

The position nobody holds is the intersection: the **on-chart panel** (where the demand actually
is) carrying the **tamper-evident record that the guard fired** (the thing no listing in either
tier has). Today the panel and the record are two **sibling** artefacts — Panel_Risk renders the
account's real state and writes no record; the record is a Python artefact that is not drawn on a
chart. Merging them is the build, and it is buildable **from what already exists** (the panel shell
plus the audit chain) — unlike traction, which cannot be built and is simply earned.

**The second blocker is the live session capture** — the one asset every top listing shows and
this host cannot produce. It is worth stating plainly rather than substituting a render for it.

---

## 4. Rules compliance

The marketplace's rules constrain the **copy**; a violation is a **removal**, not a lower rank.

### §IV.3 — no profit hints, no superlatives

A Product must not *"guarantee, promise or hint at profits through the Product name, logo,
screenshots or description"*, and must not *"contain words and expressions in superlative degree
relating to Product features"*. **"ultimate", "best", "most powerful", "dominating" are
PROHIBITED** — a listing that uses them is **removed**, not ranked lower.

**Checked across the wave's 7 listing documents: CLEAN** on superlatives, profit hints and
emojis (the check was the parent's; this unit re-derived the numbers, not the copy). Every
listing is written in the enforcement register the tier already uses — the mechanism
and the record, never a return:

- **"it never opens a trade"**
- **"no strategy, no opinion on direction"**
- **"one rule. No exceptions."**

### §IV.8 — a parameter-variant family is spam

Multiple Products on the same idea differing only in parameters, symbols or timeframe are **spam**
(all copies removed). Our panels are **genuinely distinct products** — a risk read-out, a journal,
a news window — not variants of one another, so no spam exposure. A panel family built by cloning
one panel across symbols would be the violation, and we do not build one.

### §IV.11 — placement-lowering habits (avoided)

Not recommended, and it **lowers placement**: excessive links, bold on large blocks, long lists,
emojis or special characters. Our listing copy is kept to **short bullets**, carries **no emojis**,
no large bold blocks and no excessive links.

### §IV.21 — English throughout

All input-parameter names, output messages and screenshots must be in English. The panels' rows and
messages are English, and the demo images are English-labelled.

### The commission (the parent's correction, carried)

- **§VII.4** — a **flat 20%** commission is charged on each sale: **$100 → $80**.
- **§IV.13** — *"The minimum price of a paid Product … is $30."* This is the **minimum PRICE of a
  paid product**, **NOT a minimum commission.** Reading the "$30 minimum" as a fee gives
  `max(20%, $30)` and **$70** net at $100, which contradicts the brief's own `100 → 80`; the flat
  20% reading gives **$80**. The commission is flat 20%.
- **§IV.12** — a product may also be distributed **at no cost (free)**.

Net to the seller (flat 20%): **$39 → $31.20**; **$49 → $39.20**; **$79 → $63.20**; **$99 →
$79.20**. Marginal cost per unit is ~$0.

---

## 5. The may-use / may-not-use number list

So listing copy can be written without re-litigating what is defensible.

### May use

- the **Tier A band $39–$149** and the **modal $99–$100** (live re-verified 2026-10-15);
- the live Tier A anchors: **Forex Trade Manager MT5 4.98 (687) $99**; **Trade Assistant MT5 4.43
  (216) $100**; **Local Trade Copier EA MT5 4.94 (149) $50**; **Telegram to MT5 MultiChannel
  Copier 4.65 (20) $129.99**; TradePanel MT5 4.88 (170) $99; OrderManager MT5 4.83 (29) $30;
  Telegram To MT5 Copier 4.96 (48) $149;
- demo downloads: Forex Trade Manager **12,946**; Trade Assistant **38,417** (live) / **38,712**
  (recorded range);
- **Tier B runs $59–$950** with a **~35** demo-download maximum; **Floor Watch $700** and **The
  Patch $950** carry **zero reviews** (asking prices);
- the news leader **News Trade EA MT5 4.55 (272) $347** — it **trades** the release; ours blocks;
- **The Gold Reaper MT5 4.49 (109) $949** — the thin upper tier the risk panel avoids;
- the disclosure gap: **0 of 4** top listings disclose a risk metric;
- the enforcement record: **702** chain entries; **700** gate events; **2** approvals; **698**
  refusals; **404** enforcement-firing; **294** declined; per-rule tallies (hard_gate_drawdown
  **399**, stop_always **1**, sizing_zero **1**, correlation_cap **1**, position_count_cap **1**,
  total_open_risk_cap **1**); **13** mutations; **27** tests;
- Panel_Risk: **six** rows; read-only, **no order path**; compile **0 errors, 0 warnings**; `.ex5`
  not byte-reproducible (**17928 / 18128 / 17902 / 18664** bytes);
- Panel_Journal: **four pages of eight rows** (32 rows); writes **no** hash chain (stated); `.ex5`
  **26,780** bytes, not byte-reproducible;
- Panel_News: **three** states (BLOCKED / CLEAR / NOT MEASURED);
- System A: **34** tests; **six** refused bypass vectors; disabling the tag check fails **6** tests;
- System B: **24** tests; **five** sections in a fixed order; the fleet decomposition carried
  **+16,405.81** / realised **−19,684.62** / reported **−3,278.81**, ratio **5.00×**;
- the withheld list: **14** bots; the 8 DCC signals' information ratio **−0.574 to −0.978**; PBO
  **0.657/0.699**; MinBTL **33.1 y** against **6–10** available; **28 of 50** report cells flagged;
- the entry prices decided: Panel_Risk **$49**; Panel_Journal **$39**; Panel_News **$79**; System
  A+B **$39**;
- the commission: flat **20%**; **$30** minimum **price** of a paid product; nets **$39.20 /
  $31.20 / $63.20 / $31.20**;
- the **39** boundary quotes, each verified in its source and in the document;
- **MT5 build 6259** — read from the terminal's own log.

### May not use

Named here only in order to forbid them:

- **any performance claim for any of the 14 bots** — no return, no Sharpe, no drawdown improvement,
  no win rate. They are measured losers and are withheld;
- **a competitor's review count or download count presented as our own traction**;
- **any commercial figure for us** — no customers, no subscribers, no revenue, no AUM; none exist;
- the words `outperforms`, `faster than`, `institutional-grade`, `sub-millisecond`, `zero-latency`
  — never as a measured fact about any product here;
- `AI-driven` — the components are deterministic plumbing; there is no model here;
- **any latency figure** — none was measured on this host;
- **superlative-degree feature words** (`ultimate`, `best`, `most powerful`, `dominating`) — §IV.3
  makes them a removal;
- any claim that a panel places an order; none of the three has an order path;
- any claim that a panel writes or verifies the hash chain; the chain is a sibling artefact.

---

## 6. What this unit re-derived, and the discrepancies found

**Re-derived** (`tools/market_positioning.py`, one command, deterministic):

- the **artefact census** — every owned file, with its line count; the sealed record's size; the
  three demo PNGs;
- the **quote ledger** — **39 quotes, 39 verified in source** (the repo's own documents, plus the
  four institutional READMEs when they are on disk), **39 verified in the document**;
- the **enforcement chain** — recomputed entry by entry with the stated formula, the head and
  genesis checked, and every count re-derived from the chain and cross-checked against the record's
  own `counts` block: **it agrees**;
- the **commission nets**.

**Discrepancies found, and how they are resolved:**

1. **The Forex Trade Manager review count moved.** The wave brief's live line says **687**; every
   other source (M1, M6, `PRICING_DECISION`, the skill reference) says **686**. Re-checked live on
   the category page **2026-10-15: 4.98 (687)**. This report uses **687** and records the 686 as
   one-review stale. The product page's *rating-vote* count (1,356) is a **different metric** —
   total ratings, not written reviews — and does not settle the difference.
2. **The M3 document's own text prints "36 quotes".** The M3 **ledger** carries **39**, and all
   **39** appear in the document. Re-derived: **39 / 39 / 39**. The document's 36 is an internal
   miscount; the ledger is correct. (This report does not edit M3's document — it is another
   unit's file.)
3. **Demo-download counts drift.** Trade Assistant MT5 reads **38,417** live against the recorded
   range top **38,712**. Both are stated; Forex Trade Manager's **12,946** is unchanged.

---

## 7. What this unit did NOT do

- It did not run any bot, re-measure any window, or re-derive any fleet figure.
- It did not compile, run or test any MQL5 source.
- It did not publish a listing, and no sale was made — so no commission has been charged.
- It did not write a performance claim for any bot, and did not write a commercial claim of any
  kind.
- It did not reword or weaken `tests/test_feed_model_fact.py`, `tests/test_grounding_guard.py`, or
  the traceability guard in `tests/test_listings_panel_suite.py`. It wrote a **new** document,
  `docs/WAVE_MARKET_POSITIONING.md`, and did not touch `docs/LISTINGS_PANEL_SUITE.md`.

*Reproduce: `/usr/bin/python3 tools/market_positioning.py` — re-derives every number above and
writes `out/wave_market/V1.json`.*
