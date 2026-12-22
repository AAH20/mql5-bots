# Free-tier options — an options paper, not a decision

**Unit T2, WAVE_SHIP2 · generated 2026-10-17 03:18 EEST (`date` on this host).**
Owned paths: `docs/FREE_TIER_OPTIONS.md`, `out/wave_ship/T2.json` ·
Repo: `/Users/ahmedhassan/knowledge/mql5-bots`.

**What this is.** An options paper. It lays out the lawful shapes a free tier can take on the
MQL5 Market, the rule each shape relies on, what each costs in work, what each risks, and how the
shapes rank by **time to first invoice**. **The decision is the owner's.** Nothing here is a
decision, a commitment or a prediction.

**No commercial figure.** No revenue, customer, retention or acquisition-cost figure appears
anywhere in this paper, and none is asserted. There are none to state.

---

## 1. The rules that constrain the free tier

Every rule below is quoted from the live Market rules page
(`https://www.mql5.com/en/market/rules`) as read and recorded by unit S2
(`docs/MODERATION_PREFLIGHT.md` §2). Where a rule could not be found, this paper says so rather
than inventing one.

| id | § | rule (verbatim, from S2's reading) |
|---|---|---|
| **R17** | §IV.12 | *"The Seller can distribute Products through the Market service **at no cost (free of charge)**."* |
| **R14** | §IV.9 | shall not *"limit Product functionality under separate demo versions"*; the spam list includes *"products having words **Demo, Free, Trial, Light** or similar in their name"* and *"products with **functional restrictions**"*. |
| **R22** | §V.6 | *"A demo version of an Expert Advisor **cannot be run on an online chart**"*; *"A demo version of an indicator **cannot be run and seen on an online chart**"*. |
| **R18** | §IV.13 | *"The minimum **price** of a paid Product that can be offered through the Market service is **$30**."* |
| **R13** | §IV.8 | shall not *"publish multiple copies of Products, which are based on the **same idea and differ only in input parameter settings, symbols, and/or timeframes**"* — treated as spam. |
| **R23** | §VII.4 | *"the **20% commission** fee from the payment is charged automatically"* (flat: $100 → $80). |
| **R24** | §VII.5 | *"The payment … shall be **frozen for a week** for approval."* |
| **R01 / R02** | §I.1, §IV.1 | the Market is for *"programs written in the **MQL5/MQL4** language"*; a Product *"can be provided **only as a compiled file with the EX5/EX4 extension**"*. |

### 1.1 The three constraints that decide the shape

**(1) §IV.12 permits free distribution.** A free product is allowed. That permission is the whole
basis of the question.

**(2) §IV.9 forbids the obvious names and the obvious form.** A product whose *name* contains
Demo, Free, Trial or Light, or a product carrying *functional restrictions*, sits on the spam list.
So a free tier cannot be named "Free …" and cannot be a cut-down build.

**(3) §V.6 makes a demo of a panel unusable, because the panels are Expert Advisors.** Each panel
is submitted with `Type: Expert Advisor` — the [CATEGORY] block of each `listing.txt` records this.
§V.6 says a demo version of an Expert Advisor **cannot be run on an online chart**. The panels are
on-chart programs; what they are is what they draw on a chart. A demo of a panel therefore cannot
do the one thing a panel is for. The same section also makes a demo *indicator* un-runnable and
un-viewable online, so submitting a panel as an indicator does not escape the constraint.

**The consequence, stated plainly.** The only lawful free tier is a **separately-named,
fully-functional free product** — never a demo, never a restricted build, never a name containing
Free or Demo or Trial or Light.

---

## 2. The free product is a rank instrument, not only a giveaway

**Measured, this programme.** The positioning report (`docs/WAVE_MARKET_POSITIONING.md` §1.1,
re-verified live 2026-10-15) ranks the marketplace's visible demand signals in this order:
**demo downloads first, then review count, then rating** — *"a download is intent … while a review
is sentiment"*. The Tier A leaders display **12,946** (Forex Trade Manager) and **38,417** (Trade
Assistant) demo downloads; the whole Tier B enforcement tier's maximum is **~35**. The download
count is what the page shows and what a buyer sees beside the listing.

**The honest boundary on this.** No rule on the Market rules page states that the marketplace's own
ranking algorithm uses demo downloads. **That was not verified and is not asserted here.** What is
measured is the *demand signal the page displays*, and the programme's decision rule to rank by it.
On that basis a free product is a **rank instrument** — it puts a download count and a review base
in front of buyers — and not only a giveaway.

**And the compliant form of that instrument is the fully-functional free product**, for the §IV.9
and §V.6 reasons in §1.1: a demo could not run on a chart (§V.6) and would be spam-named (§IV.9),
and a restricted build would be spam-listed for its restrictions (§IV.9). Only a separately-named,
fully-functional free product is lawful.

---

## 3. The options

Three lawful shapes. Each is stated with the rule it relies on, what it costs in work, what it
risks, and what it relies on — the things outside this programme that must be true. "Cost" is
stated as **work and dependencies**, never as a money figure.

**A gate common to all three, stated once.** Every upload — free or paid — inherits the same human
steps S2 and S6 recorded and left open: a seller account with KYC (§II, R30), a unique compliant
Name (R26), the logo set (R27, produced by S6), a real capture of the product on a chart (R28,
**blocked on this host**), and a chart-attached run (§V.1 / §V.8, R20). A free product removes none
of these; it adds its own Name, logo and screenshot to the set. So none of the three is
"upload tomorrow" — the ranking in §4 is *relative*, and this shared gate sits under all of them.

### Option A — a fully-functional free product under a compliant name, with the paid tiers above it

- **The shape.** One product is offered free, fully functional, under a Name that contains no
  Free/Demo/Trial/Light and is at most 50 Latin characters and digits. The paid panels sit above it.
- **The compliant build that needs no new engine.** Take the product already built as the
  acquisition surface — the lowest-priced panel — and offer it at no cost, or build a small new
  free panel. No new engine is required: the panel is already compiled.
- **Relies on.** §IV.12 (free distribution is permitted). It must also clear §IV.9 (compliant name,
  no functional restriction) and §IV.8 (it must not be a second copy of a paid product differing
  only in parameters — so a product given away free is not also sold).
- **What it costs (work).** Build or repackage one product as free; give it a compliant Name, a logo
  and a real screenshot; upload and pass moderation. The paid tiers must then still convert.
- **What it risks.** It competes with a paid sibling if it is the same product in the same category;
  it carries §IV.8 exposure if it looks like a parameter variant of a paid product; and it raises
  **no invoice itself** — the invoice still comes from a paid listing, after the free product has
  accrued the downloads and reviews that make the paid listing visible.

### Option B — the lowest-priced listing as the acquisition surface, with no free tier at all

- **The shape.** No free product. The lowest-priced paid listing is the entry point; the paid tiers
  sit above it.
- **Relies on.** §IV.13 (a paid product's minimum price is $30) and §IV.12 read the other way — the
  free option is *permitted*, not *required*. This option simply does not take it.
- **What it costs (work).** Nothing new to build. The listing already exists in a bundle
  (`dist/Panel_Journal`, $39) and needs only the shared human steps (Name, logo, screenshot, KYC)
  and an upload.
- **What it risks.** It gives up the rank instrument in §2: no free download count accrues, and a
  zero-review paid listing opens with the least visibility. It gives up the free tier's acquisition
  pull entirely.

### Option C — a free product from a DIFFERENT category than the paid ones

- **The shape.** A free product in a category the paid products do not occupy, so it draws its own
  downloads and reviews without competing with the paid listings for the same buyer.
- **Relies on.** §IV.12 (free distribution) plus §IV.8 read conservatively — a genuinely different
  category is a direct answer to the "same idea, different parameters" spam rule, because the
  products are not variants of one another at all.
- **What it costs (work).** It needs a product built for a category this programme has not built
  for, with its own Name, logo, screenshot and run — a new build, not a repackaging.
- **What it risks.** The free product's downloads do not sit in the paid products' category, so its
  rank value does not transfer to the paid listings; the path from the free product to a paid one is
  longer; and the new build is the least certain of the three.

---

## 4. The ranking — by time to first invoice

The house criterion (WAVE_SHIP_BRIEF; `apex-project-manager` §5b; `DIRECT_CHANNEL_OFFER.md` §4.1)
is **time to first invoice**, ordered by **how many things outside this programme must be true
before an invoice can be raised** — fewest first. No duration is measured and none is promised; the
ranking is this unit's decision, ordered by that dependency count.

| rank | option | what must be true before the first invoice | why it ranks here |
|---|---|---|---|
| **1** | **B — no free tier; the lowest-priced listing is the acquisition surface** | the shared human steps (Name, logo, screenshot, KYC) + one upload + moderation, then a paid sale | fewest dependencies: the paid listing already exists in a bundle; nothing new is built; the free product — which raises no invoice — is skipped entirely |
| **2** | **A — a fully-functional free product, paid tiers above it** | all of B's steps **plus** a free product to repackage or build, **plus** its own Name/logo/screenshot, **plus** the downloads-and-reviews cycle that makes the paid listing visible | one more thing to build than B, and the free product itself raises no invoice — the invoice still comes from a paid listing, later |
| **3** | **C — a free product from a different category** | all of A's steps **plus** a build for a category this programme has not built for, and a longer path from the free product to a paid one | the largest build of the three, and the free product's traction does not sit in the paid products' category |

**Which one I would choose, and why.** **Option B, first.** It is the path with the fewest
dependencies to a first invoice: the $39 listing already exists, nothing new is built, and the free
product — which raises no invoice at all — is not on the critical path. The free tier is a **rank
instrument**, and a rank instrument pays off only after downloads and reviews accrue, which is a
longer cycle than simply listing the paid product. So the free tier is the **second** move, not the
first: once B has produced a first invoice and a first review base, Option A is the way the rules
allow the free tier to widen visibility, because a fully-functional free product is the only
compliant form of that instrument (§1.1).

**The decision is the owner's.** This paper names a preference and the reasoning behind it; it does
not decide.

---

## 5. Shapes considered and not offered

- **A demo or trial build.** Unlawful for these products: §V.6 says a demo Expert Advisor cannot run
  on an online chart, and the panels are on-chart Expert Advisors, so a demo would demonstrate
  nothing; and §IV.9 spam-lists a product with functional restrictions.
- **A product named "Free …" / "Demo …" / "Trial …" / "Light …".** §IV.9 spam-lists those names.
- **A free product that is a parameter variant of a paid one.** §IV.8 treats same-idea copies that
  differ only in parameters, symbols or timeframes as spam.
- **A tester-only demo.** §V.6 confines a demo to the tester; for a panel whose whole product is what
  it draws on a chart, a tester-only demo shows the wrong thing. `Panel_News` compounds this: its
  calendar path does not exist in the Strategy Tester (FUNCTION_NOT_ALLOWED 4014), so a tester demo
  of it could not run at all.

---

## 6. What this paper did not do

- It did **not** decide anything; the decision is the owner's.
- It did **not** publish, upload or submit any product, and made no sale — so no commission has been
  charged and no net figure here is realised.
- It did **not** invent a marketplace requirement. Every rule is quoted from the rules page as read
  by S2; where a rule (a published ranking rule for demo downloads) could not be found, this paper
  says so rather than guessing.
- It wrote **no** performance claim for any product or bot, and asserts **no** revenue, customer,
  retention or acquisition-cost figure. There are none to assert.
