# Pricing decision — WAVE_MARKET (M6)

**One price per product, read off the category band the live listings establish — never off the
effort in the product.** A buyer compares within a category, so the band is the category's, not
ours. This file is the pricing decision; it makes **no performance claim** for any bot and **no
commercial claim** for the programme.

## The decision, in one line

| Product | Category | Entry price | Band | Why it enters here |
|---|---|---:|---|---|
| **`Panel_Risk`** (flagship) | risk management | **$49** | $49–$99 | Highest-volume category; enters at the cleared **floor** because a zero-review listing cannot take the $99–$100 modal |
| **`Panel_Journal`** | journal / dashboard | **$39** | $39–$99 | Lowest-volume category; the acquisition surface takes the **Tier A floor** |
| **`Panel_News`** | news / calendar | **$79** | $79–$347 | High anchor ($347) but the harder sell (blocks, not trades); capped **below the modal** |
| **System A + System B** (chassis + verification) | utilities (developer tool) | **$39** | $39–$99 | Tool/plumbing for the EA author; no track record, so the **Tier A floor** |

Every entry sits **below the $99–$100 modal**. That is the point of the decision, not an accident
of it — see §2.

---

## 1 — The band, read off the live listings

Re-verified live on the MQL5 utility category page, **Tier A — volume utilities: $39–$149**:

| listing | rating (reviews) | price |
|---|---|---:|
| Forex Trade Manager MT5 | 4.98 (687) | **$99** | *(counts move: 686 recorded at the earlier fetch, 687 at 2026-10-15)*
| Trade Assistant MT5 | 4.43 (216) | **$100** |
| Local Trade Copier EA MT5 | 4.94 (149) | **$50** |
| Telegram to MT5 MultiChannel Copier | 4.65 (20) | **$129.99** |

These are the **sellers' published listing figures** — structural context for the category, **not
our results**. The programme has **zero** reviews of its own.

Read off those figures:

- the **modal price among the top-reviewed** is **$99–$100** (Forex Trade Manager at 687 reviews,
  Trade Assistant at 216);
- the **cleared floor** is **$49–$50** (Local Trade Copier at 149 reviews sits at $50);
- **$39** is the Tier A band floor;
- **$129.99** (Telegram Copier, only 20 reviews) already sits above the modal — a *thin* listing
  asking more than the leaders. It is not a destination.

**Tier B is not an entry band.** Its enforcement guards run $59–$950 with a **maximum of ~35 demo
downloads**, and its two most expensive entries (**$700, $950**) carry **zero reviews** — asking
prices, not cleared ones. Pricing into that tier would price a zero-review product at the top of a
band nothing in it has cleared. We do not.

---

## 2 — The zero-review rule (the hard part, and the point)

**A new listing has zero reviews. It cannot price at the top of the band on day one**, because the
top of the band is exactly what the **top-reviewed** listings clear at. The modal ($99–$100) is the
price a listing **earns toward**, not the price it **opens at**.

So every entry above is deliberately **below** the modal, and each product carries a **ladder** — a
rule for when it moves up. The ladder is gated on the marketplace's own traction signal, in order of
strength:

1. **demo-download count** — where the listing shows one, it is the strongest signal (a download is
   intent; a review is sentiment);
2. **review count** — the published proxy for units moved;
3. rating — the weakest on its own; a high rating over a thin base is *less* evidence, not more.

The ladder rungs below are **decision rules, not measurements**: they name the review base at which a
price moves, and they reference the comparators' published counts only as the scale to move against.
No rung assumes traction we have not measured.

---

## 3 — Commission maths

From the marketplace's own rules, re-verified live on the rules page:

- **§VII.4** — *"the 20% commission fee from the payment is charged automatically"* on each sale.
  The commission is a **flat 20%**: **$100 → $80**.
- **§IV.13** — *"The minimum price of a paid Product that can be offered through the Market service
  is $30."* This is the **minimum PRICE of a paid product**, **not** a minimum commission.
- **§IV.12** — a product may also be distributed **at no cost (free)**.

**The correction, stated plainly.** The brief writes *"20% with a $30 minimum (100 → 80)"*. Those two
clauses look contradictory if the $30 is read as a minimum *fee* — `max(20%, $30)` would give **$70**
at $100, not $80. It is not a minimum fee: **$30 is the minimum price of a paid product** (§IV.13).
The commission is a flat 20%, so **$100 nets $80**, exactly as the brief states.

Net to the seller at each candidate price (flat 20%):

| list price | commission | **net to seller** |
|---:|---:|---:|
| $30 (the minimum paid price) | $6.00 | **$24.00** |
| $39 | $7.80 | **$31.20** |
| $49 | $9.80 | **$39.20** |
| $79 | $15.80 | **$63.20** |
| $99 | $19.80 | **$79.20** |
| $100 | $20.00 | **$80.00** |
| $149 | $29.80 | **$119.20** |
| $347 | $69.40 | **$277.60** |

Marginal cost per unit is ~$0. One further rule to note, not to price on: **§VII.5** — the payment is
frozen for a week for approval before it can be withdrawn.

---

## 4 — Product by product

### `Panel_Risk` — entry **$49** (band $49–$99)

- **Category:** risk management — the **highest-volume category measured** (687 reviews at $99).
- **Nearest comparators (theirs, published):** `Forex Trade Manager $99 / 687 rev`,
  `Trade Assistant $100 / 216 rev`, `Local Trade Copier $50 / 149 rev`.
- **Why $49:** the cleared band is $49–$99. The floor is the measured `Local Trade Copier $50 / 149
  rev`; the top is the $99–$100 modal. A listing with **zero reviews** has no traction to justify the
  modal, so it enters at the cleared **floor** — the bottom of the band that has transactions in it —
  and earns upward. $49 sits just under the measured $50 floor, inside the cleared band.
- **What moves it up:** review count and demo downloads, and the **enforcement-record artifact** — a
  tamper-evident record that the guard **fired**, which no Tier A or Tier B listing carries. That
  differentiator is what shortens the climb toward the modal.
- **Ladder:** $49 → $79 (review base reaches the low tens) → **$99** (review base approaches the
  smaller incumbent, Local Trade Copier's 149).

### `Panel_Journal` — entry **$39** (band $39–$99)

- **Category:** journal / dashboard — the **lowest-volume** of the three (~$50–$100 band; the brief
  publishes **no** review count for its comparator).
- **Why $39:** it is the **acquisition surface**, so it takes the **Tier A floor** — the lowest paid
  point above the $30 minimum price — to buy the trial that pulls a user toward the paid tiers.
- **A documented alternative, and why it is not chosen here:** a $0 listing is permitted (§IV.12) and
  maximises acquisition. The floor price is chosen instead because a paid listing accrues reviews a
  $0 listing cannot ladder from, and the journal band clears at ~$50–$100 — pricing at $0 leaves both
  the price signal and the ladder on the table. If the sole goal were acquisition, free is the lever.
- **What moves it up:** review count.
- **Ladder:** $39 → $49 (low tens) → $79 (mid tens).

### `Panel_News` — entry **$79** (band $79–$347)

- **Category:** news / calendar — the **highest-anchored** category measured.
- **Nearest comparator (theirs, published):** `News Trade EA $347 / 272 rev`.
- **The honest inversion:** the comparator **TRADES** the release; ours **BLOCKS** around it. Blocking
  is the safer product and the **harder sell**, and the price reflects that rather than hiding it.
- **Why $79:** the category anchors high ($347), so it enters **above** the cleared floor ($49); but
  **zero reviews plus a harder sell** cap it **below** the $99–$100 modal. $79 is above the cleared
  floor, below the modal, and well under the $347 anchor. It does **not** enter at $99: with no
  reviews, that would be the modal — the price the leaders clear at — and the zero-review rule forbids
  it.
- **What moves it up:** review count and the honest-inversion copy. The $347 anchor is a
  **destination, not an opening price**.
- **Ladder:** $79 → $99 (low tens) → $149 (mid tens) → **$347** (review base approaching the
  comparator's 272).

### System A + System B — entry **$39** (band $39–$99)

- **Category:** utilities — a **tool / plumbing** listing for the EA author, not a signal.
- **Why $39:** it carries no track record, so it enters at the **Tier A floor** — the lowest paid point
  above the $30 minimum price — and earns up as its review base builds. It is the credibility layer a
  later product listing would lean on, so the floor price is a deliberate acquisition point.
- **Ladder:** $39 → $49 (low tens) → $99 (mid tens).

---

## 5 — The band is not a forecast

A competitor's review count measures **their** market, never our sales. The band above is a **pricing
input** — the category's cleared price range — and **not** a revenue projection. We have **no
customers, no subscribers, no revenue, no AUM**; nothing here implies otherwise. The ladder rungs are
**decision rules**, not promises: they say at what review base a price would move, and they assume no
traction we have not measured.

---

## 6 — May use / may not use

**May use** (the band's measured figures, quoted as the sellers' published listing figures):

- `Forex Trade Manager MT5 4.98 (687) $99`
- `Trade Assistant MT5 4.43 (216) $100`
- `Local Trade Copier EA MT5 4.94 (149) $50`
- `Telegram to MT5 MultiChannel Copier 4.65 (20) $129.99`
- the Tier A band **$39–$149**, the modal **$99–$100**, the cleared floor **$49–$50**
- Tier B runs **$59–$950** with a **~35** demo-download maximum; **$700** and **$950** carry **zero**
  reviews (asking prices)
- the marketplace rules: flat **20%** commission (§VII.4); **$30** minimum **price** of a paid product
  (§IV.13); free distribution allowed (§IV.12); a week's payment hold (§VII.5)
- the entry prices decided here: **$49 / $39 / $79 / $39**

**May not use:**

- any performance claim for any bot — no return, no edge, no drawdown improvement
- a competitor's review count as our traction; there are none of ours to quote
- `outperforms`, `faster than`, `institutional-grade`, `sub-millisecond`, `zero-latency` — never as a
  measured fact about any product here
- `AI-driven` — the components are deterministic plumbing; there is no model here
- any latency figure; none was measured on this host
- the band presented as a revenue forecast, or any customer / revenue / AUM figure

---

## 7 — Evidence boundary and provenance

**Measured this unit.** The entry prices and ladders are this unit's **decision**; the commission
figures are computed from the marketplace's own rule (flat 20%, §VII.4). The band figures are the
sellers' **published listing figures**, re-verified live and labelled as theirs.

**The one correction this unit makes.** The brief's *"$30 minimum"* is the **minimum price of a paid
product** (§IV.13), **not** a minimum commission. Reading it as a minimum fee would give $70 at $100
and contradict the brief's own `100 → 80`; reading it as a minimum price gives $80 and agrees with it.
The rule is quoted verbatim above.

**Not exercised.** No listing has been published, and no sale has occurred — so no commission has been
charged to this programme, and none of the net figures above is a realised amount. No live account was
traded. No panel was attached to a live terminal.

**Provenance of the rules.** `https://www.mql5.com/en/market/rules`, sections IV.12, IV.13, VII.4 and
VII.5, re-verified live for this decision.

*This file is a NEW file, deliberately not `docs/LISTINGS_PANEL_SUITE.md`, which carries a strict
may-use traceability guard. Nothing here edits that file.*

---

## 8 — `Panel_Enforcement` — entry **$59** (band $59–$99)

*Appended by unit X2. This is an added section, not a rewrite: the four entries in §4 stand exactly
as M6 decided them. It applies the same rule (§2, the zero-review rule) to the product that carries
the enforcement record on the chart.*

- **Category:** risk management / enforcement — the intersection of the volume tier (Tier A,
  $39–$149) and the mechanism tier (Tier B, $59–$950).
- **Nearest comparators (theirs, published):** `Forex Trade Manager $99 / 687 rev`,
  `Trade Assistant $100 / 216 rev`, `Local Trade Copier $50 / 149 rev`; the Tier B enforcement
  guards run **$59–$950** with a **~35** demo-download maximum.
- **Why $59:** the zero-review rule (§2) caps every entry **below** the $99–$100 modal. **$59** sits
  **above** the volume tier's cleared floor ($49–$50, where `Panel_Risk` and Local Trade Copier sit)
  so it does not undercut the sibling product, and it equals the **measured floor of the enforcement
  tier** ($59) — the tier whose unclaimed asset, a tamper-evident record that the guard **fired**,
  this product is the first to carry on a Tier A-shaped panel. It does not price into Tier B's thin
  top ($700 / $950, zero reviews).
- **What moves it up:** review count and demo downloads — the marketplace's own traction signals —
  and the intersection asset itself: the record drawn on the chart is the differentiator no Tier A
  or Tier B listing carries, and it shortens the climb toward the modal.
- **Ladder:** $59 → $79 (review base reaches the low tens) → **$99** (review base approaches the
  smaller incumbent, Local Trade Copier's 149).
- **Commission (flat 20%, §VII.4):** $59 nets **$47.20**.

**No commercial claim.** The band is a pricing input, never a revenue forecast; no customer,
subscriber, revenue or AUM figure is asserted.
