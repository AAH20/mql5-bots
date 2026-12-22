# ASSET_SPEC — the Name field, the logo set and the screenshot spec

> **Unit S6, WAVE_SHIP · generated 2026-10-16 06:51 EEST (`date` on this host).**
> Owned paths: `dist/*/listing.txt` (the Name and Screenshot fields only), `dist/*/assets/**`,
> `docs/ASSET_SPEC.md`, `out/wave_ship/S6.json`.
>
> Every marketplace requirement below is **quoted from a page fetched live this unit**. Where two
> live pages disagree, both are shown and the conflict is stated — it is not resolved by guessing.
> Nothing here asserts a moderation pass: only MetaQuotes Ltd can pass Market moderation.

---

## 1. The Name field

### 1.1 The rule, verified live (not taken from the brief)

Source (fetched this unit): **MetaTrader 5 Help → Market App Store → How to Become a Seller**,
`https://www.metatrader5.com/en/terminal/help/market/market_sell`, section **Name** — verbatim:

> *"A product name should start with a capital letter and be clear for non-professionals. Only Latin
> characters and numbers are allowed. The length should not exceed 50 characters. Please do not use
> unreadable or short names. Also, do not insert the version number into the name and do not overuse
> abbreviations and acronyms."*

**Read strictly**, the admissible characters are Latin letters, digits — and the spaces that separate
words (every published product name uses spaces). Punctuation is **not** admissible: an underscore,
a hyphen, an em-dash, a comma, a full stop or a bracket is not a Latin character or a number.

### 1.2 What was wrong

Unit S2 measured the six proposed titles and every one exceeded the field (`docs/MODERATION_PREFLIGHT.md`
§3.3, rule R26):

| product | title as proposed (S2) | length | non-Latin/number chars |
|---|---|---:|---|
| Panel_Risk | `Panel_Risk — Risk Read-Out with Live Unrealised Loss (MT5)` | 58 | `_ — ( )` |
| Panel_Journal | `Panel_Journal — the trade journal that is a record, not a dashboard.` | 68 | `_ — , .` |
| Panel_News | `Panel_News — the news blackout window. It blocks the release; it does not trade it.` | 83 | `_ — . ;` |
| Panel_Enforcement | `Panel_Enforcement — the Enforcement Record on the Chart (MT5)` | 61 | `_ — ( )` |
| System A | `Verifiable Risk Governance for MT5 — one gate … every refusal.` | 146 | `— , .` |
| System B | `The Verification Report — one command, any bot, an honest report. …` | 98 | `— , .` |

A second defect was found in the bundle's own shortened names: `Panel Risk Read-Out with Live Loss MT5`
carries a **hyphen** in `Read-Out`, which the rule does not admit. It is fixed below.

### 1.3 The Names chosen (one per bundle)

Each is ≤50 characters, starts with a capital, uses **only Latin letters, digits and spaces**, carries
**no version number**, **no underscore**, **no superlative** and **no profit hint**. Character counts
were computed, not estimated (`env -u PYTHONPATH /usr/bin/python3`).

| bundle | Name (paste into the Name field) | chars | start | charset | version | underscore |
|---|---|---:|---|---|---|---|
| Panel_Risk | `MT5 Read Only Risk Panel with Live Loss` | 39 | capital | Latin+digits+space | no | no |
| Panel_Journal | `MT5 Read Only Trade Journal Panel` | 33 | capital | Latin+digits+space | no | no |
| Panel_News | `MT5 Read Only News Blackout Panel` | 33 | capital | Latin+digits+space | no | no |
| Panel_Enforcement | `MT5 Read Only Enforcement Record Panel` | 38 | capital | Latin+digits+space | no | no |
| System_A_B | `Verifiable Risk Governance for MT5` | 34 | capital | Latin+digits+space | no | no |

Notes:

- **"Read Only" is a statement of fact, not a marketing claim.** The panels contain no order path
  (verified: 0 order-path lines; `read_only_violations() == {}`). Naming it is honest and it is the
  selling point; it is not a superlative.
- **"Loss" / "Unrealised"** describe what the panel *reads out* (it names the losing state). Naming a
  loss is the opposite of a profit hint.
- The long, punctuated titles remain the **description** titles; they are not valid Name fields.
- **Uniqueness is not proven here.** MetaQuotes requires names to be unique across the Market
  (article 557: *"Products with the same name are not allowed"*). The operator must confirm each Name
  is free at submit time. These five names were chosen to be distinctive, but the Market is not
  queryable from this host.
- `System_A_B` has **no compiled EX5/EX4** and cannot be uploaded as assembled (rules I.1, IV.1); its
  Name is recorded for completeness only.

---

## 2. The logo set

### 2.1 The rule, verified live — and the brief's size figure is WRONG

Source (fetched this unit): **MetaTrader 5 Help → How to Become a Seller**, section **Logo and
Description** — verbatim:

> *"You will need images with three different sizes: 200x200, 140x140 and 60x60. This requirement
> provides proper logo display in all showcases. If you only have one image sized 200x200, you can
> select the automated generation of other sizes."*

The same three sizes appear in **MQL5 article 385** (`https://www.mql5.com/en/articles/385`,
*"How to publish a product on the Market"*) and **MQL5 article 999**
(`https://www.mql5.com/en/articles/999`, *"Tips for an Effective Product Presentation"*, which adds:
*"A large logo for the Market section must be 200x200 pixels … A small logo presented in the Client
Terminal must be 60x60 pixels"*).

**Correction of the brief.** The S6 task text said the logo set is *"200x140, 140x100 and 60x60"*.
**No page fetched this unit states those sizes.** The live requirement is **200x200, 140x140 and
60x60**. The brief's figure is not used.

Other live logo facts used:
- **Format:** PNG recommended; GIF/JPG/JPEG allowed but not desirable (articles 999, 385).
- **Background:** *"Products on the Market showcases are displayed on a white background, so it is
  recommended to use a contrasting logo background"* (article 385).
- **Content:** *"The logo must not contain images of money or valuables in any form"* (article 385);
  §IV.3 forbids *"images of money or valuables in any form"* and *"pictures of non-aesthetic nature"*
  (`https://www.mql5.com/en/market/rules`).

### 2.2 What was produced (real raster files, not a mock-up)

Fifteen PNGs — three sizes × five bundles — generated programmatically with Pillow 11.3.0 on this host
(`env -u PYTHONPATH /usr/bin/python3`; Arial Bold from `/System/Library/Fonts/Supplemental/`).
Written to `dist/<Product>/assets/`.

| bundle | file | px | bytes | sha256 |
|---|---|---:|---:|---|
| Panel_Risk | `assets/logo_200x200.png` | 200×200 | 2900 | `65fb7e74f2d8a4d1f6f66cb66237f3457dd1b29bf770c34ef2033b658e50a3c3` |
| Panel_Risk | `assets/logo_140x140.png` | 140×140 | 1920 | `c93402dd459a5931c11d7272a8d921dbae2e9388fefe3eada5df4d63df799a21` |
| Panel_Risk | `assets/logo_60x60.png` | 60×60 | 390 | `8a24f5fb1290d50aefcc9dfb89ec44efed0cd996057a2e7d146e1bdb0367757d` |
| Panel_Journal | `assets/logo_200x200.png` | 200×200 | 3522 | `cb76db1b5338d8078b0c816c6a5586741fa7c5a0750451e50b38b913ac2a8b7f` |
| Panel_Journal | `assets/logo_140x140.png` | 140×140 | 2429 | `d9c163f4c1f6babed09e9d166fc5bad290e2f0abc055ef5ff58e60c045322cba` |
| Panel_Journal | `assets/logo_60x60.png` | 60×60 | 394 | `bf9ff6d0b5f215f49c81d9712d49f9b58f35d67a6bb7e3a423fdf85a3c46c33e` |
| Panel_News | `assets/logo_200x200.png` | 200×200 | 3009 | `9b8341f4af783dd944a9c32864d02d37ebe0a80c7801f26fce60677b5968b8db` |
| Panel_News | `assets/logo_140x140.png` | 140×140 | 2056 | `9a31e19850e8e94e9849727a785f8a57ca18938a9c775be3a9012a942378eea8` |
| Panel_News | `assets/logo_60x60.png` | 60×60 | 394 | `bc34e26dfe803261cee0752b841e631ee7181b8451071b35a7ce1170ecce3e7d` |
| Panel_Enforcement | `assets/logo_200x200.png` | 200×200 | 3379 | `16e3448181f76062027be6938b5fdcd29f67a0048b5ebf84e87e116f2cfdccac` |
| Panel_Enforcement | `assets/logo_140x140.png` | 140×140 | 2291 | `9e525538a5d3cfb98e0c396df999ef42f8913e652f37dbc610a92b28626c2e96` |
| Panel_Enforcement | `assets/logo_60x60.png` | 60×60 | 390 | `3a48cc0f0b88f5eef66e74c79a60d6e4a9e560ad3094ad5b5b465cd2a06bb0b6` |
| System_A_B | `assets/logo_200x200.png` | 200×200 | 4230 | `dc2acf3b55bd8a67035f35e23d05cf49cb700ebed30dc473f7f53853059e93f5` |
| System_A_B | `assets/logo_140x140.png` | 140×140 | 2968 | `61369884fca1115b5722c834b0bc94cde6fbf691c25af07687ba19347389852b` |
| System_A_B | `assets/logo_60x60.png` | 60×60 | 391 | `17be6843d3932ce5a8558ccd344982e2c12105e35df863e76d553973cf591912` |

**Design (one family, five marks):** a rounded-square, dark-slate background (contrasting on the
Market's white showcase) carrying a simple **read-out panel** motif — a white rounded-rectangle frame
with three horizontal bars, the top bar in the product's single accent colour — and, at 140 and 200 px,
the product's short label in white uppercase: `RISK`, `JOURNAL`, `NEWS`, `ENFORCEMENT`, `GOVERNANCE`.
The 60 px mark is the motif alone (the small size carries no text, matching the article's guidance to
avoid fine detail). The mark is the product's own subject — an on-chart panel of rows.

**Honesty constraints held (verified with `vision_analyze` on the 200 px marks):** no dollar sign, no
currency symbol, no coin, no upward arrow, no candlestick, no rising chart, no performance or profit
imagery of any kind; text is plain uppercase Latin ASCII; few coordinated colours; nothing implying a
return, a win rate, or an edge. **No stock image, no third-party brand, no claim of a brand that does
not exist.**

### 2.3 What a designer would need (if a hand-made logo is preferred over this mark)

The produced set is compliant and honest, but it is deliberately plain. If the principal commissions a
logo, the brief a designer needs is exactly:

- **Deliverables:** `logo_200x200.png`, `logo_140x140.png`, `logo_60x60.png` (PNG; prepare each size by
  hand rather than letting the system downscale, per article 385).
- **Background:** solid or near-solid contrasting colour, because the showcase is white.
- **Colour:** 3–4 coordinated colours; no gradients or glare.
- **Content:** a simple mark that describes the product (a panel / rows / a read-out), plus the
  product's short label. No fine detail (it is illegible at 60 px).
- **Forbidden:** any image of money or valuables; any performance or profit symbol; any third-party
  brand or stock image; any emoji or special character.
- **The five labels to use:** RISK · JOURNAL · NEWS · ENFORCEMENT · GOVERNANCE.

---

## 3. The screenshot spec

### 3.1 The requirement — two live pages disagree, and this is settled as far as it can be

**Source A — MetaTrader 5 Help → How to Become a Seller** (fetched live this unit), section
*Screenshots and Product File*:

> *"Text in the screenshots should be in English. The required screenshot size is 640 \* 480 pixels.
> You can upload up to 12 images. Try not to scale the screenshots to preserve the readability of
> text."*

**Source B — MQL5 articles 385 and 999** (MetaQuotes' own publishing guides, fetched live this unit):

> *"Minimum size: 720 pixels at least on one side. Maximum size: 1920x1080 pixels. Maximum file size:
> 2 MB. Format: GIF, PNG, JPG, JPEG. All text in the screenshots should be in English and well
> readable. Maximum number of screenshots: 12."*

**Which is current.** Source B. The MQL5 community forum thread `https://www.mql5.com/en/forum/446528`
(2023) records a moderator's statement of the change: *"It used to be that it had to be 640x480 (no
more and no less). However, now it seems to have different rules for screenshots"*, followed by the
720-minimum list above. The 640×480 figure on the Help page is the **older** form and the Help page
text has not been updated to match. The two are mutually exclusive (640×480 has neither side ≥720).

**Because the conflict is real and the Help page is still live, the honest position is:**
- Capture to **Source B** (the current spec): **≥720 px on at least one side, ≤1920×1080, ≤2 MB, PNG,
  English text, ≤12 images.**
- **Recommended capture size: 1280×720** (16:9, within the 1920×1080 maximum, ≥720 on both sides).
  A 1920×1080 capture is also compliant.
- **Flag for the operator:** if the live form still hard-requires exactly 640×480, re-capture at that
  size. This is a conflict that can only be closed against the live form at submit time; it is stated,
  not guessed.

### 3.2 The existing renders are the WRONG SUBJECT and must not be uploaded

The only image assets on disk are `docs/demo/position_render_buy.png`, `position_render_sell.png` and
`levels_and_money_card.png` (copied into `dist/Panel_Risk/screenshots/` and
`dist/System_A_B/screenshots/`). Read with `vision_analyze` (S2's finding, re-stated here):

- All three show **a single recorded trade of `Apex_FadeExtreme` — a withheld bot** — with **positive
  currency figures** (`+$54.81`, `+$48.48` at the target levels).
- They are **not** a capture of the product being sold, and **none shows the panel**.

A screenshot of a strategy's backtest trade, carrying plus-dollar figures, on a listing for a
read-only panel is exactly the shape §IV.3 describes (*"present trading strategy backtest results as
real trading results"*; *"hint at profits … through the Product name, logo, screenshots or
description"*). **They are not reused here, and the listing's Screenshot field now says so.** The
image files themselves remain in `dist/*/screenshots/` (a path this unit does not own); they must be
**removed from any submission bundle** by whoever owns that path.

### 3.3 Status: BLOCKED on this host — the capture brief per product

A compliant screenshot **cannot be produced on this host**: MetaTrader 5 runs under Wine and launching
the terminal crashes the Wine server, so no panel can be attached to a chart and captured. The capture
is **not faked and not substituted with an unrelated image**. It is a human step on a real desktop.

Per product, the exact capture required (also written into each `dist/<Product>/listing.txt` Screenshot
field):

| bundle | required Slot 1 capture |
|---|---|
| **Panel_Risk** | A live MT5 chart with Panel_Risk attached, drawing its six rows. Must include the `Unrealised P/L: LOSS <value>` row and at least one `NOT MEASURED` row. No order ticket, no position-opening control, no profit figure. |
| **Panel_Journal** | A live MT5 chart with Panel_Journal attached, drawing its four pages × eight rows over the account's own closed deals, with the Prev/Next buttons visible; show at least one full page. No order ticket, no profit claim. |
| **Panel_News** | A live MT5 chart with Panel_News attached, showing the `BLOCKED` state, the `blackout lifts in N min` row and the blocked currencies. **Live chart only** — the calendar API is forbidden in the Strategy Tester (FUNCTION_NOT_ALLOWED 4014), so a tester capture is impossible. |
| **Panel_Enforcement** | A live MT5 chart with Panel_Enforcement attached, a record file present in the terminal's `MQL5/Files`, and the refusals row with the gate's own reason strings plus the record identity (chain length, head, seal). |
| **System_A_B** | Not applicable yet — no compiled EX5/EX4 exists, so the product cannot be uploaded as assembled (rules I.1, IV.1). If it ever gets a compiled form, capture the read-only operator console as for the panels. |

---

## 4. Evidence boundary — what this unit did and did not do

- **Did:** fetched the live pages (MetaTrader 5 Help *How to Become a Seller*; MQL5 articles 385, 999;
  the Market rules §IV; the forum thread 446528) and quoted the Name, Logo and Screenshot rules from
  them; verified the Name limit and the Latin+number rule **from the page, not from the brief**;
  corrected the brief's logo-size figure against the page; produced 15 real logo PNGs at the verified
  sizes; wrote the per-product capture brief; edited the Name and Screenshot fields of the five
  `listing.txt` files; wrote this spec and `out/wave_ship/S6.json`.
- **Did not:** pass moderation (only MetaQuotes can); publish, upload or submit anything; run or attach
  any panel; produce a screenshot (blocked — MT5/Wine crashes on this host); claim a screenshot exists;
  invent a marketplace requirement; put any revenue, CAC, LTV or retention figure anywhere; use a stock
  image or claim a brand; put a profit or performance symbol in a logo; re-use the withheld-bot renders.
- **Coordination hazard (recorded, not hidden):** the bundle generator
  `dist/_generator/build_ship_bundles.py` (unit S1's path) hard-codes the **old** product names — e.g.
  line 51 `name="Panel Risk Read-Out with Live Loss MT5"` — and rebuilds `dist/` from scratch. It was
  re-run at 06:50 this unit and overwrote `dist/` (deleting `assets/`, reverting `listing.txt`). The
  Name/Screenshot edits and the `assets/` logos were re-applied afterwards. **If that generator is run
  again it will revert the Name/Screenshot fields and delete the logo set.** The generator's hard-coded
  names must be aligned to §1.3 (or the generator must not be re-run) for these fields to hold.
