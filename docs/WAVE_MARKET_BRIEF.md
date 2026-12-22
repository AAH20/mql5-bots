# WAVE_MARKET — building the listings that can win

## The honest boundary, stated first

**The 14 bots stay withheld.** Four waves have measured them: no edge, negative information ratio,
and on a 1-minute-OHLC feed that *understates* cost. Polishing a refuted strategy toward listability
does not make it listable — it makes the collapse worse, because the one thing a buyer does is
re-run the grid. **No unit in this wave may write a performance claim for any bot.**

What this wave builds is the **listings for the components** — and a specific, evidence-backed play
for winning the category.

## The measured opportunity (from `marketplace-product-positioning`, re-verified live)

| tier | price | traction | shape | the gap |
|---|---|---|---|---|
| **A — volume utilities** | **$39–$149** | 686 / 216 / 170 / 149 reviews; **12,946–38,712 demo downloads** | *every top one is an on-chart GUI panel* | **no enforcement record** |
| **B — risk-enforcement guards** | **$59–$950** | **max demo downloads ~35**; the $700 and $950 entries have **zero reviews** | guard, no GUI | **no tamper-evident record that the guard FIRED** |

Re-verified live on the category page: Forex Trade Manager **4.98 (687) $99**, Trade Assistant
**4.43 (216) $100**, Local Trade Copier **4.94 (149) $50**, Telegram Copier **4.65 (20) $129.99**.

**The position nobody holds is the intersection:** Tier A's shape (an on-chart panel, where the
demand actually is) carrying Tier B's unclaimed asset (a tamper-evident record of the enforcement
having fired). Every Tier-A leader lacks the record; every Tier-B guard lacks the demand *and* the
record. That intersection is what these listings sell.

**And the experts' opening:** every top expert's hero image is a backtest curve or a poster, and
**discloses no drawdown**. The omission is the argument for a risk-legibility product — stated as an
observation about *their* listings, never as a claim about our performance.

## Units

| id | deliverable |
|---|---|
| **M1** | **`Panel_Risk` listing — the flagship.** Full listing: title, short description, feature bullets, the register, the "may use / may not use" number list. Written in the enforcement register the tier already uses (*"it never opens a trade"*, *"no strategy, no opinion on direction"*) — **never a return claim**. |
| **M2** | **`Panel_Journal` + `Panel_News` listings.** Include the honest inversion: the category's leading news product ($347, 272 reviews) **TRADES** the release; ours **BLOCKS**. Safer, harder sell — say so. |
| **M3** | **The system + verification listings** (System A chassis, System B verification report) and the **evidence-boundary differentiator**: quote, verbatim, what each artifact declares about itself, and correlate with the institutional work. |
| **M4** | **The enforcement-record artifact — the unclaimed position.** A demonstrable, tamper-evident record that the guard **fired**: the SHA-256 audit chain over a governed run, showing refusals and their reasons. This is the thing no Tier-A or Tier-B listing has. Must be reproducible by a stranger. |
| **M5** | **The demo artifact.** A faithful render from **measured** levels — the position drawn, entry/TP/SL, money at each level, **and at least one honest losing state**. A metrics table is not a demo. Label it as a render from measured data, never as a live session capture (the live capture is blocked on this host: Wine crashes `wineserver`). |
| **M6** | **The pricing decision** from the live band data: place inside Tier A deliberately, state the modal price, and do the MQL5 commission maths (20%, $30 minimum). One price per product with its reason. |
| **V1** | **The positioning report** in the skill's 3-section shape + the may-use / may-not-use list. |

## Iron rules

- **No performance claim for any bot.** No `outperforms`, `profitable`, `faster than`,
  `sub-millisecond`, `institutional-grade`, `AI-driven` as a measured fact. The bots are withheld and
  the listings say which artifacts ship and which do not.
- **No commercial claim we cannot evidence:** no customers, subscribers, revenue, AUM, or a review
  count presented as our own traction. A competitor's review count measures *their* market, never ours.
- **Compare structurally, never on performance.** You have not run the competitor's code.
- **Verify every price on the product's own page** before it enters any table.
- **Quote the enforcement register, don't invent capability.** If we did not build or run it, say so.
- **Record path MANDATORY:** `out/wave_market/<ID>.json`. A missing record FAILS the unit.
- **`/usr/bin/python3`**, never bare `python`. Suite must stay green at **2186 passed / 0 failed**.
- Do NOT reword or weaken `tests/test_feed_model_fact.py`, `test_grounding_guard.py`, or
  `test_listings_panel_suite.py`'s traceability guard. If your doc needs a new figure, add it to the
  may-use list **and say why** in your record.

## The gate that would change the answer

A bot becomes listable as a strategy when it clears a held-out test that is **positive AND carries a
positive information ratio**, on a feed that does not understate cost. That is a condition, not a
verdict — and it is the only thing that moves a bot out of `withheld`.
