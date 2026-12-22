# Moderation pre-flight — a SELF-CHECK against MQL5 Market's published rules

> **THIS IS A SELF-CHECK, NOT A MODERATION PASS.** Only MetaQuotes Ltd can pass a product
> through Market moderation. Nothing in this document asserts, implies or predicts that any
> product *will* be published. It is the seller checking the seller's own work against the
> rules the seller can read, before submitting.

**Unit:** S2, WAVE_SHIP · **Generated:** 2026-10-16 06:34 EEST (`date` on this host)
**Owns:** `docs/MODERATION_PREFLIGHT.md`, `out/wave_ship/S2.json` · **Repo:** `/Users/ahmedhassan/knowledge/mql5-bots`

---

## 0. Evidence boundary — what was fetched, how, and what could not be

**Fetched live this unit (2026-10-16), HTTP extractor, full page text read:**

| # | source | URL |
|---|---|---|
| F1 | **Rules of Using the Market Service** — the primary rules page (§I–§IX) | `https://www.mql5.com/en/market/rules` |
| F2 | **How to Become a Seller** — MetaTrader 5 terminal help, the publish form's own requirements (Name, Price, Logo, Screenshots, Product file, Automatic Validation) | `https://www.metatrader5.com/en/terminal/help/market/market_sell` |
| F3 | The checks a trading robot must pass before publication in the Market (MetaQuotes, 2016-08-01) | `https://www.mql5.com/en/articles/2555` |
| F4 | How to publish a product on the Market (MetaQuotes, 2012-04-19) | `https://www.mql5.com/en/articles/385` |
| F5 | Tips for an Effective Product Presentation on the Market (MetaQuotes, 2014-08-08) | `https://www.mql5.com/en/articles/999` |
| F6 | How to Write a Good Description for a Market Product (MetaQuotes) | `https://www.mql5.com/en/articles/557` |

**A browser-driven re-fetch was attempted and FAILED.** `browser_exec` returned, on both
attempts: *"browser.use_real_profile is on, but brave is running and holds the profile's
Login Data … write lock"*. No browser session could be opened without quitting the user's
Brave. **The pages above were fetched and read in full via the HTTP extractor instead.** They
are the live pages; the failure was in the headless-browser path, not in the fetch.

**What could NOT be verified, and is therefore stated as such rather than guessed:**

- **No rule about MQL5 Market requiring source code (`.mq5`) to be uploaded was found.** The
  opposite is stated: §IV.1 requires a **compiled** file, and the publish form (F2) accepts
  **only one compiled EX5 file**. The WAVE_SHIP brief's open question *"MQL5 Market requires
  source for some categories — verify which"* therefore resolves to **none**: no category
  requires source. (See R02.)
- **No published requirement for the exact "full description" field length** was found.
- **Moderation judgement items** (icon aesthetics, "calm manner", "flashy titles") are
  explicitly discretionary — the rules say the Administration *"may remove any Product … without
  explaining which recommendations have been violated"* (§IV.11). Those are marked
  **CANNOT-VERIFY**, never PASS.

---

## 1. Product inventory (the things this pre-flight evaluates)

Established by enumerating the compiled artefacts and the listing documents — not assumed:

| id | product | what it is | listing source | compiled artefact |
|---|---|---|---|---|
| **P1** | `Panel_Core` | the shared on-chart panel **shell** — plumbing, **not a product alone** | *(none)* — `docs/LAUNCH_PLAN.md` L21, `docs/WITHHELD_AND_WHY.md` L15 | `mql5/Panel_Core.ex5` (15,224 B) |
| **P2** | `Panel_Risk` | on-chart risk read-out, six rows, read-only | `docs/LISTING_PANEL_RISK.md` | `mql5/Panel_Risk.ex5` (18,354 B) |
| **P3** | `Panel_Journal` | on-chart trade journal, four pages × eight rows | `docs/LISTING_PANEL_JOURNAL_NEWS.md` | `mql5/Panel_Journal.ex5` (26,550 B) |
| **P4** | `Panel_News` | on-chart news blackout window | `docs/LISTING_PANEL_JOURNAL_NEWS.md` | `mql5/Panel_News.ex5` (25,482 B) |
| **P5** | `Panel_Enforcement` | the sealed enforcement record drawn on the chart | `docs/LISTING_PANEL_ENFORCEMENT.md` | `mql5/Panel_Enforcement.ex5` (32,856 B) |
| **P6** | **System A** — "Verifiable Risk Governance for MT5" | governance chassis. **Shipped shapes:** an MQL5 **panel** (`mql5/panel/RiskGovernancePanel.mq5`, **no `.ex5`**) and an MQL5 **include** (`mql5/include/RiskGovernance.mqh`); the chassis itself is a **Python** module (`src/mql5bots/system/chassis.py`) | `docs/LISTING_SYSTEM_AND_VERIFICATION.md` §2, `docs/LISTING_COPY.md` | **none** |
| **P7** | **System B** — "The Verification Report" (**the verification instrument**) | a **Python CLI**: `/usr/bin/python3 tools/verification_report.py BOT.json` | `docs/LISTING_SYSTEM_AND_VERIFICATION.md` §3 | **none — there is no MQL5 form of System B anywhere in `mql5/`** |
| **P8** | **System A + System B bundle** | the two sold together at $39 (`docs/PRICING_DECISION.md` §4) | the two above | **none** |

**The "five panels" = P1–P5** (the five `Panel_*.ex5` on disk). **P1 is the shared shell** and
is carried through the matrix for completeness, but the repo's own documents say it is *not a
product on its own* — a fact that itself has a §IV.8 consequence (R13).

---

## 2. The rule set — verbatim, with source

Every rule below is quoted from a fetched page (F1–F6). `R##` ids are used in the matrix.

| id | § | rule (verbatim) | source |
|---|---|---|---|
| **R01** | §I.1 | *"a service for safe purchasing and selling of **programs written in the MQL5/MQL4 language**"* | F1 |
| **R02** | §IV.1 | *"The Product offered through the Market service can be provided **only as a compiled file with the EX5/EX4 extension**."* + F2: *"You can upload only one compiled EX5 file."* | F1, F2 |
| **R03** | §IV.2 | *"Products must not contain calls to any DLL, including Microsoft Windows system libraries."* | F1 |
| **R04** | §IV.3 | must not *"**guarantee, promise or hint at profits** through the Product name, logo, screenshots or description"* | F1 |
| **R05** | §IV.3 | must not *"contain words and expressions in **superlative degree** relating to Product features or the underlying concept"* | F1 |
| **R06** | §IV.3 | must not *"**present trading strategy backtest results as real trading results**, whether expressly or implicitly"* | F1 |
| **R07** | §IV.3 | must not *"contain **links to external resources** to be used as a description"* | F1 |
| **R08** | §IV.3 | must not *"contain **flashy/immodest titles** of description sections or Product names"* | F1 |
| **R09** | §IV.3 | must not *"use **images of money or valuables** in any form"* | F1 |
| **R10** | §IV.3 | must not *"use any pictures of **non-aesthetic nature** as a Product icon or screenshots"* | F1 |
| **R11** | §IV.3 | must not *"use links or images of **awards, certificates or testimonials** related to any trading achievements from brokerage firms or other third-party companies"* | F1 |
| **R12** | §IV.3 | *"The Product shall be described in a **calm manner using simple clear sentences without slang and abbreviations**."* | F1 |
| **R13** | §IV.8 | *"shall not publish multiple copies of Products, which are based on the **same idea and differ only in input parameter settings, symbols, and/or timeframes** … considered as spam"* | F1 |
| **R14** | §IV.9 | shall not *"limit Product functionality under separate demo versions"*; spam list includes *"products having words **Demo, Free, Trial, Light** or similar in their name"* and *"products with **functional restrictions**"* | F1 |
| **R15** | §IV.10 | must not *"Include **links to third-party resources**"*, *"Include links to **Telegram-groups or other messengers**"*, or *"Use intrusive features and ads … **Custom panels with links to third-party resources**, broker affiliate links"* | F1 |
| **R16** | §IV.11 | **not recommended** (lowers rating/placement): *"excessive links"*, *"excessive text styles"*, *"long lists"*, *"Do not use **special characters, icons or emojis**"* | F1 |
| **R17** | §IV.12 | *"The Seller can distribute Products through the Market service **at no cost (free of charge)**."* | F1 |
| **R18** | §IV.13 | *"The minimum **price** of a paid Product that can be offered through the Market service is **$30**."* (F2: *"The minimum price for all the Market products is 30 USD."*) | F1, F2 |
| **R19** | §IV.21 | *"All input parameters names, output messages and **screenshots** in the product description must be in **English**."* | F1 |
| **R20** | §V.1, §V.8 | *"Products offered through the Market service are subject to **automatic pre-testing**"*; EAs/indicators *"undergo automatic test in the Strategy Tester on the historical price data"* | F1, F3 |
| **R21** | §V.5 | *"Products must not contain deliberate operation restrictions or change their functionality depending on the type of account, account number, name of a trading server and other similar conditions"* | F1 |
| **R22** | §V.6 | demo-version limits: *"A demo version of an Expert Advisor **cannot be run on an online chart**"*; *"A demo version of an indicator **cannot be run and seen on an online chart**"* | F1 |
| **R23** | §VII.4 | *"the **20% commission** fee from the payment is charged automatically"* — **flat**: $100 → $80 (F2 states it outright: *"100 USD - 20% = 80 USD"*) | F1, F2 |
| **R24** | §VII.5 | *"The payment … shall be **frozen for a week** for approval."* | F1 |
| **R25** | §VII.6 | *"In case of any fraudulent activities and/or **misleading Product description**, the Seller's account will be **blocked** and funds … returned to the buyers."* | F1 |
| **R26** | Name field (F2) | *"A product name should start with a capital letter … **Only Latin characters and numbers are allowed. The length should not exceed 50 characters.** … do not insert the version number"* (F6: *"Products with the same name are not allowed"*) | F2, F6 |
| **R27** | Logo (F2, F4, F5) | *"images with three different sizes: **200x200, 140x140 and 60x60**"*; PNG recommended, GIF/JPG/JPEG allowed but not desirable | F2, F4, F5 |
| **R28** | Screenshots (F2, F4, F5) | F2: *"required screenshot size is **640 × 480**"*; F4/F5: *"**720 pixels at least on one side**"*; *"up to 12 images"*; F2: *"Text in the screenshots should be in English."* | F2, F4, F5 |
| **R29** | §I.2 | Market *"available for use only to mql5.com registered Users **aged 18 and older**"* | F1 |
| **R30** | §II.1–II.4 | Seller registration + **identity-document photographs** (passport / ID / licence), colour, uncut, >50% of frame, unedited | F1 |
| **R31** | §II.7 | *"When registering as a Seller, all information should be submitted in **English**."* | F1 |
| **R32** | §IV.18 | activations: *"minimum … is **5** … The maximum number is **20**."* | F1 |
| **R33** | §IV.7 | shall not *"collect users' personal data … or implement additional custom limitations on the functionality"* | F1 |
| **R34** | §IV.6 | shall not *"integrate and apply any third-party sales, accounting, license control and update management systems (including the ones using **WebRequest**)"* | F1 |

*The machine record `out/wave_ship/S2.json` additionally carries the secondary publish-form (F2)
quotes under the same rule ids (`R02b`, `R18b`, `R23b`, `R26b`) — e.g. the help page's own
"100 USD - 20% = 80 USD" and "Only Latin characters and numbers are allowed". They are quotes of
an existing rule, not separate rules.*

**The commission correction, re-verified live (R23 vs R18).** The brief's *"20% with a $30
minimum (100 → 80)"* is **not** `max(20%, $30)`. §VII.4 is a **flat 20%** and §IV.13's $30 is
the **minimum price of a paid product**, not a minimum fee. F2 confirms the arithmetic in the
platform's own words: *"The Market service commission of 20% is charged on purchases. If the
sold product price is 100 USD, the Seller receives 100 USD - 20% = 80 USD."* Reading $30 as a
fee would give **$70** at $100; the correct reading gives **$80**. **$100 → $80.**

---

## 3. Per-product × per-rule verdict

Verdicts: **PASS** · **FAIL** · **CANNOT-VERIFY** (discretionary or not exercised here) · **N/A**.
Every PASS/FAIL is backed by a command or a URL — see §6.

### 3.1 The removal-cause checks first (the ones that get a listing REMOVED, not ranked lower)

| check | rule | P1 Core | P2 Risk | P3 Journal | P4 News | P5 Enf | P6 SysA | P7 SysB | P8 bundle |
|---|---|---|---|---|---|---|---|---|---|
| **superlative-degree words** | R05 | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| **profit hint / guarantee / promise** | R04 | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| **screenshot implies performance** | R04/R06/R28 | N/A | **FAIL** | **FAIL** | **FAIL** | **FAIL** | **FAIL** | **FAIL** | **FAIL** |
| **misleading name or logo** | R08/R26/R27 | **FAIL** | **FAIL** | **FAIL** | **FAIL** | **FAIL** | **FAIL** | **FAIL** | **FAIL** |
| **unsupported claim about what it does** | R25/R12 | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY |

**Why "screenshot implies performance" is FAIL for every product.** The only visual assets that
exist are `docs/demo/position_render_buy.png`, `position_render_sell.png` and
`levels_and_money_card.png`. Read this unit with `vision_analyze`, **all three show a single
recorded trade of `Apex_FadeExtreme` — a withheld bot — and all three carry positive money
figures** (`TAKE PROFIT … +$54.81`, `Reward at target +$48.48`). They are honestly labelled
(`RENDER FROM MEASURED DATA · NOT A LIVE SESSION CAPTURE`, `NO PERFORMANCE CLAIM`) and each
shows a **losing** state (`POSITION IN THE RED`, realised at exit −$42.42 / −$33.36), which is
the right instinct. But **a screenshot of a strategy's backtest trade, carrying +$ figures, on
a listing for a read-only panel, is exactly the shape §IV.3's second bullet describes.** None
of the three is a screenshot of the product being sold, and none shows the panel. This needs a
human fix (a real capture of the panel) — see §5.

### 3.2 Full matrix

| rule | P1 Core | P2 Risk | P3 Journal | P4 News | P5 Enf | P6 SysA | P7 SysB | P8 bundle |
|---|---|---|---|---|---|---|---|---|
| R01 MQL5/MQL4 program | PASS | PASS | PASS | PASS | PASS | **FAIL** | **FAIL** | **FAIL** |
| R02 compiled EX5 only | PASS | PASS | PASS | PASS | PASS | **FAIL** | **FAIL** | **FAIL** |
| R03 no DLL | PASS | PASS | PASS | PASS | PASS | PASS | N/A | PASS |
| R04 no profit hint | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| R05 no superlatives | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| R06 no backtest-as-real | PASS | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | PASS | PASS | PASS |
| R07 no external links as description | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| R08 no flashy/immodest titles | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| R09 no images of money | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| R10 icon/screenshot aesthetics | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY |
| R11 no awards/certificates | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| R12 calm manner, no slang/abbrev. | PASS | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY |
| R13 §IV.8 spam / variant family | **FAIL** | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| R14 no Demo/Free/Trial/Light in name | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| R14 functional restrictions | N/A | PASS | PASS | **CANNOT-VERIFY** | **CANNOT-VERIFY** | N/A | N/A | N/A |
| R15 no third-party links in product | **FAIL** | **FAIL** | **FAIL** | **FAIL** | **FAIL** | **FAIL** | N/A | **FAIL** |
| R16 no special chars/emoji (rec.) | PASS | PASS | **FAIL** | **FAIL** | PASS | PASS | PASS | **FAIL** |
| R17 free distribution allowed | N/A | N/A | N/A | N/A | N/A | N/A | N/A | N/A |
| R18 ≥ $30 minimum price | N/A | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| R19 English (names/messages/screens) | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| R20 auto pre-test in tester | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | **FAIL** | **FAIL** | **FAIL** |
| R21 no account/server conditionals | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| R22 demo-version limits (§V.6) | N/A | **CANNOT-VERIFY** | **CANNOT-VERIFY** | **FAIL** | **CANNOT-VERIFY** | N/A | N/A | N/A |
| R23 flat 20% commission | N/A | N/A | N/A | N/A | N/A | N/A | N/A | N/A |
| R24 week payment hold | N/A | N/A | N/A | N/A | N/A | N/A | N/A | N/A |
| R25 misleading description → block | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| R26 Name ≤50, Latin+numbers | N/A | **FAIL** | **FAIL** | **FAIL** | **FAIL** | **FAIL** | **FAIL** | **FAIL** |
| R27 logo 200/140/60 | N/A | **FAIL** | **FAIL** | **FAIL** | **FAIL** | **FAIL** | **FAIL** | **FAIL** |
| R28 screenshot format/content | N/A | **FAIL** | **FAIL** | **FAIL** | **FAIL** | **FAIL** | **FAIL** | **FAIL** |
| R29 seller ≥ 18 | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY |
| R30 seller KYC / ID photos | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY |
| R31 registration in English | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY |
| R32 activations 5–20 | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY | CANNOT-VERIFY |
| R33 no personal-data collection | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| R34 no third-party licence/WebRequest | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |

### 3.3 The load-bearing verdicts, explained

**R01/R02 — System A and System B cannot be MQL5 Market products as they stand.**
§I.1 restricts the Market to *programs written in MQL5/MQL4*; §IV.1 requires a **compiled EX5**.
- **System B is a Python CLI** (`tools/verification_report.py`). `grep -rln "verification_report" mql5/`
  returns **nothing** — there is no MQL5 form of it anywhere in the repo. It **cannot** be
  submitted. This is not a packaging gap; it is a missing artefact.
- **System A's listed shape is a Python module** (`src/mql5bots/system/chassis.py`). Its MQL5
  shapes are a **`.mqh` include** (`mql5/include/RiskGovernance.mqh` — a header, not a program,
  and not a compiled EX5) and a **panel** (`mql5/panel/RiskGovernancePanel.mq5`) that
  **has no `.ex5`** — `find` returns the `.mq5` only. Uncompiled ⇒ not submittable.
- **Consequence:** the "System A + System B" **bundle (P8) has no submittable member.**

**R15 — every panel embeds an external link.** `grep "#property link" mql5/Panel_*.mq5` shows
`#property link "https://a2zsoc.com"` in **Panel_Core, Panel_Risk, Panel_Journal, Panel_News,
Panel_Enforcement** (and `mql5/panel/RiskGovernancePanel.mq5`). §IV.10 forbids links to
third-party resources and specifically *"Custom panels with links to third-party resources"*.
The fix is a code change plus a recompile, and the compliant target is the product's own
mql5.com page — article F4's own example is `#property link "https://www.mql5.com/en/market/product/41"`.

**R13 — `Panel_Core` is a §IV.8 spam risk.** §IV.8 forbids *"multiple copies of Products …
based on the same idea and differ only in input parameter settings"*. The repo's own documents
say `Panel_Core` is *"the shared shell the three draw on; it is plumbing and is not a product
alone"* (`docs/LAUNCH_PLAN.md` L21). **Publishing the shell as its own listing would be the
variant-family pattern.** The five `Panel_*.ex5` are, by their own docs, one shell plus four
distinct tabs — so the listing set must be the four distinct panels, and **never the shell**.

**R16 — arrow glyphs in the paste-ready bullets.** `Panel_Journal` and `Panel_News` carry `→`
inside their feature bullets (`HistorySelect → HistoryDealGetTicket → HistoryDealGetDouble`;
`CalendarCountryById → country.currency`). §IV.11 names *"special characters, icons or emojis"*
as not-recommended. It lowers placement rather than removing the listing, but it is a one-line
fix (`→` → `then`).

**R26 — every proposed title exceeds the Name field.** The publish form's Name allows **Latin
characters and numbers only, ≤50 characters** (F2). Measured (`env -u PYTHONPATH /usr/bin/python3`):

| product | title as written | length | non-Latin/num characters |
|---|---|---:|---|
| Panel_Risk | `Panel_Risk — Risk Read-Out with Live Unrealised Loss (MT5)` | 58 | `_ — ( )` |
| Panel_Journal | `Panel_Journal — the trade journal that is a record, not a dashboard.` | 68 | `_ — , .` |
| Panel_News | `Panel_News — the news blackout window. It blocks the release; it does not trade it.` | 83 | `_ — . ;` |
| Panel_Enforcement | `Panel_Enforcement — the Enforcement Record on the Chart (MT5)` | 61 | `_ — ( )` |
| System A | `Verifiable Risk Governance for MT5 — one gate … every refusal.` | 146 | `— , .` |
| System B | `The Verification Report — one command, any bot, an honest report. …` | 98 | `— , .` |

The long, punctuated strings are excellent **description** titles; they are **not** valid Name
fields. A short Latin+digit Name must be chosen for each, and each must be unique (F6).

**R27/R28 — no logo, and the screenshots are the wrong subject.** `find … -iname "*logo*"`
returns **nothing** — no logo asset exists at any of the three required sizes. The three demo
PNGs measure **768×768, 1650×990, 1650×990** (all ≥720 on one side, so the size requirement of
F4/F5 is met; F2's older `640×480` figure is met by two of the three), all text is English, and
all three are **renders of a withheld bot's trade, not the panel**. Content, not format, is the
problem.

**R22 — `Panel_News` has an unusable demo.** §V.6: a demo EA cannot run on an online chart and
a demo indicator cannot be run or seen on an online chart — the Market's auto-generated demo is
**tester-only**. `Panel_News`'s own document states the calendar API is forbidden in the tester
(`FUNCTION_NOT_ALLOWED` 4014), so the panel *"runs on a live chart only"*. A tester-only demo of
a product that only works live is a demo that demonstrates nothing. **This is a structural
conflict between the product and §V.6 that packaging cannot remove.**

**R18 — every entry price clears the $30 floor.** Panel_Risk $49, Panel_Journal $39, Panel_News
$79, Panel_Enforcement $59, System A+B $39 (`docs/PRICING_DECISION.md`). All ≥ $30. PASS.

---

## 4. The five common removal causes, checked explicitly

| removal cause | how it was checked | result |
|---|---|---|
| **superlative degree** | regex over the paste-ready copy of all 7 listings, 24 superlative stems (`best, greatest, ultimate, most powerful, dominating, unbeatable, unrivalled, world-class, superior, premier, leading, #1, finest, perfect, revolutionary, cutting-edge, state-of-the-art, fastest, strongest, safest, smartest, …`) | **0 hits — CLEAN** |
| **profit hint** | regex `profit, profitable, guarantee(d), promise(s), earn(ings), income, returns?, roi, yield, win-rate, winner, make money, double your, risk-free, surefire` | **19 hits, all benign** — every one is either a **row label the panel displays** (`Win rate`, `Profit factor`, `Gross profit`), a **negation** (`never a return`, `not a promise`), a **function description** (`where the profit came from`), or ordinary English (`the book cannot yield`). **No claim of profit in any copy. CLEAN.** |
| **screenshot implies performance** | 3 PNGs read with `vision_analyze` | **FAIL** — all three show a withheld bot's trade with `+$54.81` / `+$48.48` target figures. Labelled as a render and showing a loss, but the wrong subject. |
| **misleading name or logo** | Name field rules (F2) + logo asset search | **FAIL** — all six titles exceed 50 chars and use non-Latin characters; **no logo exists**. |
| **unsupported claim about what the software does** | every listing carries a *May use / May not use* list; the repo's own guards (`tests/test_listings_panel_suite.py`) enforce traceability | **CANNOT-VERIFY** — the copy is unusually disciplined (it states what the product *refuses*), but "is this claim supported" is a moderator's judgement. The one concrete exposure is §3.3 R22/R15 above. |

---

## 5. What CANNOT be satisfied by packaging — the human steps

These are **not** things a bundle, a `listing.txt` or a reworded description can fix. They need
a person, a terminal, a design tool, or MetaQuotes.

1. **Seller status, KYC and the 18+ requirement (R29, R30, R31).** Identity photographs of an
   acceptable document, submitted in English, and approval. **Only the principal can do this** —
   it is a fact about the person, not about the product. *(`swarm-grounding`: a gate that
   depends on a fact about the principal must be asked, not researched.)*
2. **A short, valid, unique Name per product (R26).** A human must choose ≤50 Latin+digit
   characters, check uniqueness on the Market, and keep the long title for the description body.
3. **The logo set, 200×200 / 140×140 / 60×60 (R27).** No asset exists; it is a design task.
4. **A real screenshot of the product (R28/R04/R06).** The current assets render a **withheld
   bot's backtest trade**. What the listings need is a capture of **the panel on a chart**. The
   repo's own documents state the blocker: live capture is *"BLOCKED on this host (MT5 under
   Wine crashes `wineserver`)"*. **This needs a working terminal on a real desktop.**
5. **Attaching and running each panel (R20).** Every listing's own evidence boundary says the
   panel *"was not attached to a chart and not run"*. §V.1/§V.8 pre-testing runs the product in
   the Strategy Tester; an unrun product's runtime behaviour is unproven. A human with a
   terminal must attach, run and capture.
6. **Removing the `#property link` external link and recompiling (R15).** A code edit plus a
   MetaEditor recompile of all five panels, then a re-read of the `Result: N errors` log and the
   new `.ex5`. (Scriptable, but it is a source change, not packaging.)
7. **Giving System A and System B an MQL5, compiled form — or not listing them (R01/R02).**
   System B has **no MQL5 source at all**; System A's panel shape is **uncompiled** and its
   library shape is a **header**. This is an engineering decision: build a compiled EX5
   deliverable, or drop the bundle from the upload set. **No amount of packaging fixes it.**
8. **Uploading, the automatic validation pass, and moderation itself (R20).** Only MetaQuotes
   can pass moderation. This pre-flight is a self-check and cannot substitute for it.

---

## 6. The command or URL behind every claim

| claim | command / URL |
|---|---|
| the rules text (§I–§IX) | `web_extract https://www.mql5.com/en/market/rules` (F1) |
| Name/Price/Logo/Screenshot/upload rules, the `100 - 20% = 80` line | `web_extract https://www.metatrader5.com/en/terminal/help/market/market_sell` (F2) |
| auto pre-publication checks | `web_extract https://www.mql5.com/en/articles/2555` (F3) |
| logo sizes 200/140/60, screenshots ≥720px, max 12 | `web_extract https://www.mql5.com/en/articles/385` (F4), `.../999` (F5) |
| unique name, ~100-char brief description | `web_extract https://www.mql5.com/en/articles/557` (F6) |
| browser re-fetch blocked | `browser_exec new_tab("https://www.mql5.com/en/market/rules")` → *"brave is running and holds the profile's … write lock"* |
| superlative / profit-hint / emoji scan | `env -u PYTHONPATH /usr/bin/python3 /Users/ahmedhassan/.hermes/cache/scratch/s2_scan.py` (0 superlatives; 19 benign profit-word hits; 3 `→` glyphs) |
| no DLL / no `#import` | `grep -rniE "#import\|DllImport\|\.dll" mql5/Panel_*.mq5 mql5/panel/*.mq5 mql5/include/*.mqh` → **NO DLL/IMPORT FOUND** |
| no WebRequest / licence control | `grep -rniE "WebRequest\|license\|licence\|activation" …` → **NONE** |
| `#property link` external link | `grep -rn "#property link" mql5/Panel_*.mq5 mql5/panel/*.mq5` → `https://a2zsoc.com` ×6 |
| no account/server conditionals | `grep -rniE "AccountNumber\|IsDemo\|ACCOUNT_SERVER\|SERVER_NAME" …` → **NONE** |
| System B has no MQL5 form | `grep -rln "verification_report" mql5/` → **no output** |
| System A panel uncompiled | `find . -name "RiskGovernancePanel*"` → `./mql5/panel/RiskGovernancePanel.mq5` only (no `.ex5`) |
| the five `.ex5` exist | `ls -la mql5/Panel_*.ex5` → Core 15,224 B · Risk 18,354 B · Journal 26,550 B · News 25,482 B · Enforcement 32,856 B |
| no logo asset | `find . -iname "*logo*" -not -path "*/.venv/*"` → **nothing** |
| screenshot dimensions | PNG IHDR read: `768x768`, `1650x990`, `1650x990` |
| screenshot content | `vision_analyze docs/demo/position_render_buy.png` / `_sell.png` / `levels_and_money_card.png` |
| Name-field lengths | `env -u PYTHONPATH /usr/bin/python3` length/character check → 58/68/83/61/146/98 chars |
| `Panel_Core` is not a product alone | `docs/LAUNCH_PLAN.md` L21; `docs/WITHHELD_AND_WHY.md` L15 |
| entry prices ≥ $30 | `docs/PRICING_DECISION.md` §4 and §8 |

---

## 7. What this self-check did NOT do

- It did **not** pass moderation, and cannot. Only MetaQuotes can.
- It did **not** publish, upload or submit any product, and made no sale — so no commission has
  been charged and no net figure here is realised.
- It did **not** compile, run or attach any MQL5 source; it did **not** re-measure any bot, and
  it wrote **no** performance claim for any product or bot.
- It did **not** fabricate a marketplace requirement. Every rule in §2 is quoted from a fetched
  page; where a rule could not be found or could not be tested, this document says
  **CANNOT-VERIFY** rather than PASS.
- It did **not** compare our product to any competitor whose code it has not run. The only
  competitor facts used are **listing facts** (price, category, review count) quoted from
  `docs/PRICING_DECISION.md` and `docs/WAVE_MARKET_POSITIONING.md`, each with its listing as
  the source.
- It wrote **no** revenue, CAC, LTV or retention figure — uncomputable at zero customers.
- It did **not** edit any other file. Owned paths only: `docs/MODERATION_PREFLIGHT.md`,
  `out/wave_ship/S2.json`.
