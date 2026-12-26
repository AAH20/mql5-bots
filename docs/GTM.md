# GTM — ICP attraction, time to parallel contracts, growth rate

> **ILLUSTRATIVE planning model — NOT verified buyers, pricing, demand or signed contracts; ranges are assumptions to be replaced by measured data.**

## Measured state on disk (not a model)

- Three listings live 2026-12-26: Panel_Journal (221537, $39), Panel_Enforcement (221540, $59), Panel_News (221541, $79); Seller profile verified. No sales or reviews measured yet.
- Four panel `.ex5` files compiled 0 errors, 0 warnings on 2026-12-19 13:53.
- Listing screenshots: PASS for Panel_Journal, Panel_News, Panel_Enforcement; Panel_Risk is a candidate only (BLOCKED — see dist/MODERATION_PREFLIGHT.md).
- No sales and no reviews exist: there is no listing to measure. Every number below is planning arithmetic.
- Open gates: Panel_Risk screenshot (BLOCKED - fails SLOT 1); confirm the short-description cap and screenshot spec on the live form: dist/MODERATION_PREFLIGHT.md.

## Product ladder (on-disk list prices)

| Panel | Name | Price USD | Category | Job |
|---|---|---|---|---|
| Panel_Journal | MT5 Read Only Trade Journal Panel | 39 | Market > MetaTrader 5 > Utilities > Analyzers | Trade journal over the account's own closed deals: four pages of eight rows |
| Panel_Risk | MT5 Read Only Risk Panel with Live Loss | 49 | Market > MetaTrader 5 > Utilities > Risk management | Six risk rows: risk amount, position size, exposure, margin estimate, money at stop, live unrealised result named LOSS when it is a loss |
| Panel_Enforcement | MT5 Read Only Enforcement Record Panel | 59 | Market > MetaTrader 5 > Utilities > Risk management | Draws a sealed enforcement record: refusals, the rule each names, the gate's own reason string and the record identity |
| Panel_News | MT5 Read Only News Blackout Panel | 79 | Market > MetaTrader 5 > Utilities > Informers | News-window state from the terminal's economic calendar: blackout, when it lifts and which currencies hold it |

## ICP registry (8 profiles)

| ID | Profile | Segment | Who | Core pain | First product |
|---|---|---|---|---|---|
| ICP-01 | Journal-less discretionary trader | retail_discretionary | Manual MT5 trader (one account, discretionary) who keeps results in a spreadsheet or not at all | No record of the account's own closed deals: win rate, expectancy, drawdown streaks | Panel_Journal |
| ICP-02 | Prop-firm challenge trader (risk-capped) | prop_challenge | Trader on a prop-firm evaluation or funded account with daily-loss and max-drawdown caps | Cannot see risk amount, position size, exposure, margin estimate and money at stop; oversizing ends challenges | Panel_Risk |
| ICP-03 | News-window-averse systematic trader | systematic_news | EA user or systematic trader whose plan says no trading around high-importance economic events | No in-terminal view of the economic-calendar blackout window, when it lifts or which currencies hold it | Panel_News |
| ICP-04 | Signal seller / EA vendor who must show refusals | vendor_evidence | MQL5 signal provider, EA seller or trading-room operator answering 'why was there no trade?' | No on-chart record of refusals: the rule, the gate's own reason string and the record identity | Panel_Enforcement |
| ICP-05 | Trading educator / coach / community owner | educator | Mentor or community owner who reviews students' trades and enforces a risk rule | Students arrive with no recorded numbers and oversize; the coach has no read-only chart window to point at | Panel_Journal |
| ICP-06 | MT5 utility collector / panel power-user | utility_collector | Trader who already buys Market utilities and keeps several panels on one chart | Wants a complete read-only read-out set: journal, risk, news and enforcement | Panel_Journal |
| ICP-07 | Small prop desk / funded-account operator | prop_desk | Small funded-account operation that needs a visible risk and refusal read-out for its traders | No daily risk numbers per trader and no refusal record the desk can point to | Panel_Risk |
| ICP-08 | Broker or academy distribution partner | broker_partner | Broker or trading academy that wants to hand its traders a read-only risk and journal panel | Wants a client engagement and retention tool without building one | Panel_Journal |

## Attraction index (0-100; tier A >= 75, B >= 55, C below)

Weights: pain=20, reach=20, fit=15, urgency=15, price_headroom=15, audience=15

| Rank | ICP | Profile | Score | Tier | First product | Factor scores (0-10) |
|---|---|---|---|---|---|---|
| 1 | ICP-02 | Prop-firm challenge trader (risk-capped) | 82 | A | Panel_Risk | pain 10, reach 8, fit 9, urgency 8, price_headroom 9, audience 5 |
| 2 | ICP-01 | Journal-less discretionary trader | 78 | A | Panel_Journal | pain 9, reach 8, fit 9, urgency 6, price_headroom 9, audience 5 |
| 3 | ICP-04 | Signal seller / EA vendor who must show refusals | 73 | B | Panel_Enforcement | pain 8, reach 6, fit 8, urgency 6, price_headroom 8, audience 8 |
| 4 | ICP-05 | Trading educator / coach / community owner | 70 | B | Panel_Journal | pain 7, reach 5, fit 8, urgency 5, price_headroom 8, audience 10 |
| 5 | ICP-03 | News-window-averse systematic trader | 69 | B | Panel_News | pain 8, reach 7, fit 8, urgency 6, price_headroom 7, audience 5 |
| 6 | ICP-07 | Small prop desk / funded-account operator | 66 | B | Panel_Risk | pain 8, reach 5, fit 7, urgency 6, price_headroom 7, audience 7 |
| 7 | ICP-08 | Broker or academy distribution partner | 60 | B | Panel_Journal | pain 6, reach 4, fit 6, urgency 4, price_headroom 8, audience 9 |
| 8 | ICP-06 | MT5 utility collector / panel power-user | 57 | B | Panel_Journal | pain 5, reach 7, fit 7, urgency 4, price_headroom 8, audience 3 |

### Rank robustness (declared band)

declared uncertainty band: each 0-10 factor score is shifted by an independent integer in [-1, +1] (clipped to 0..10) per draw; these are planning scores, not measured data

| ICP | base rank | median | p10 | p90 | worst | P(#1) | P(top 3) |
|---|---|---|---|---|---|---|---|
| ICP-02 | 1 | 1 | 1 | 2 | 4 | 0.796 | 1.000 |
| ICP-01 | 2 | 2 | 1 | 3 | 6 | 0.185 | 0.962 |
| ICP-04 | 3 | 3 | 2 | 5 | 7 | 0.018 | 0.635 |
| ICP-05 | 4 | 4 | 3 | 6 | 7 | 0.000 | 0.212 |
| ICP-03 | 5 | 5 | 3 | 6 | 8 | 0.001 | 0.151 |
| ICP-07 | 6 | 6 | 4 | 7 | 8 | 0.001 | 0.039 |
| ICP-08 | 7 | 7 | 6 | 8 | 8 | 0.000 | 0.000 |
| ICP-06 | 8 | 8 | 7 | 8 | 8 | 0.000 | 0.000 |

Most likely #1 in the declared band: **ICP-02**.

## Attraction play, in rank order (trigger -> keyword -> entry offer -> proof)

### 1. ICP-02 — Prop-firm challenge trader (risk-capped) — 82 (A)
- **Who:** Trader on a prop-firm evaluation or funded account with daily-loss and max-drawdown caps
- **Products:** Panel_Risk — price anchor $49, 5-day cycle (illustrative)
- **Pain:** Cannot see risk amount, position size, exposure, margin estimate and money at stop; oversizing ends challenges
- **Triggers:** a failed challenge after an oversized lot; a new challenge or account reset; a stop-out larger than planned
- **Market keywords:** risk management, position size, money at stop, exposure, margin estimate, risk panel
- **Channels:** MQL5 Market search: risk panel / position size; prop-firm community channels; broker channel (12 squads)
- **Entry offer:** Free Strategy-Tester trial; Panel_Risk at $49; names the losing state LOSS
- **Proof assets:** dist/Panel_Risk/assets/screenshot_1.png (six rows; NOT MEASURED where uncomputable); dist/Panel_Risk/listing.txt
- **Disqualifiers:** wants an auto-close or trade manager (the panel is read-only); wants a profit forecast

### 2. ICP-01 — Journal-less discretionary trader — 78 (A)
- **Who:** Manual MT5 trader (one account, discretionary) who keeps results in a spreadsheet or not at all
- **Products:** Panel_Journal — price anchor $39, 7-day cycle (illustrative)
- **Pain:** No record of the account's own closed deals: win rate, expectancy, drawdown streaks
- **Triggers:** a losing month with no record to review; starting a trading plan or journal habit; a challenge or tax-season review
- **Market keywords:** trade journal, win rate, profit factor, expectancy, drawdown, deal history
- **Channels:** MQL5 Market search: journal; MQL5 blog / CodeBase article; WhatsApp and Facebook trading groups (MENA)
- **Entry offer:** Free Strategy-Tester trial; Panel_Journal at $39 for unlimited use
- **Proof assets:** dist/Panel_Journal/screenshots/screenshot_1.png (real MT5 chart; rows NOT MEASURED); dist/Panel_Journal/listing.txt
- **Disqualifiers:** wants signals or EA recommendations; trades on MT4 only; wants the panel to place orders

### 3. ICP-04 — Signal seller / EA vendor who must show refusals — 73 (B)
- **Who:** MQL5 signal provider, EA seller or trading-room operator answering 'why was there no trade?'
- **Products:** Panel_Enforcement — price anchor $59, 14-day cycle (illustrative)
- **Pain:** No on-chart record of refusals: the rule, the gate's own reason string and the record identity
- **Triggers:** a buyer asking why no trade during a drawdown; a pre-sale due-diligence question; a post-incident review
- **Market keywords:** enforcement record, audit trail, trading refusals, seal, hash chain
- **Channels:** MQL5 blog / CodeBase article; MQL5 Market search: enforcement / audit record; broker channel
- **Entry offer:** Free Strategy-Tester trial; Panel_Enforcement at $59 for unlimited use
- **Proof assets:** dist/Panel_Enforcement/screenshots/screenshot_1.png (refusals, reasons, chain head, seal); docs/ENFORCEMENT_RECORD.md
- **Disqualifiers:** wants a certification or regulator attestation; wants the panel to verify the seal itself (it shows the verify line only)

### 4. ICP-05 — Trading educator / coach / community owner — 70 (B)
- **Who:** Mentor or community owner who reviews students' trades and enforces a risk rule
- **Products:** Panel_Journal, Panel_Risk — price anchor $88, 21-day cycle (illustrative)
- **Pain:** Students arrive with no recorded numbers and oversize; the coach has no read-only chart window to point at
- **Triggers:** a new cohort intake; a student blowing an account; a 'journal every trade' rule not followed
- **Market keywords:** trade journal, risk panel, accountability
- **Channels:** educator referrals (Market licence is per buyer); WhatsApp and Facebook (MENA); broker channel
- **Entry offer:** Panel_Journal $39 + Panel_Risk $49 = $88; no group licence exists
- **Proof assets:** the two panel screenshots; dist/Panel_Journal, dist/Panel_Risk bundles
- **Disqualifiers:** wants a private licence key or white label (Market licences are per buyer)

### 5. ICP-03 — News-window-averse systematic trader — 69 (B)
- **Who:** EA user or systematic trader whose plan says no trading around high-importance economic events
- **Products:** Panel_News — price anchor $79, 9-day cycle (illustrative)
- **Pain:** No in-terminal view of the economic-calendar blackout window, when it lifts or which currencies hold it
- **Triggers:** a stop-out around NFP or CPI; a rule that says 'no trading around news'; a new calendar-driven strategy
- **Market keywords:** news blackout, economic calendar, high-importance news, calendar filter
- **Channels:** MQL5 Market search: news calendar / blackout; MQL5 blog; systematic-trading communities
- **Entry offer:** Free Strategy-Tester trial; Panel_News at $79 for unlimited use
- **Proof assets:** dist/Panel_News/screenshots/screenshot_1.png (CLEAR state); dist/Panel_News/listing.txt
- **Disqualifiers:** wants an EA news filter that blocks orders (the panel is read-only)

### 6. ICP-07 — Small prop desk / funded-account operator — 66 (B)
- **Who:** Small funded-account operation that needs a visible risk and refusal read-out for its traders
- **Products:** Panel_Risk, Panel_Enforcement — price anchor $59, 30-day cycle (illustrative)
- **Pain:** No daily risk numbers per trader and no refusal record the desk can point to
- **Triggers:** a new desk policy on maximum exposure; a trader breach review; a risk-audit request
- **Market keywords:** risk panel, enforcement record, trading desk
- **Channels:** broker channel (12 squads / 330 agent slots); prop networks; direct channel
- **Entry offer:** Direct-channel conversation; a Market licence is per buyer
- **Proof assets:** read-only posture: no order path; two panel screenshots
- **Disqualifiers:** wants an order-blocking engine (out of scope of the listed panel)

### 7. ICP-08 — Broker or academy distribution partner — 60 (B)
- **Who:** Broker or trading academy that wants to hand its traders a read-only risk and journal panel
- **Products:** Panel_Journal, Panel_Risk, Panel_Enforcement, Panel_News — price anchor $226, 60-day cycle (illustrative)
- **Pain:** Wants a client engagement and retention tool without building one
- **Triggers:** a client-retention initiative; a new academy intake; a partnership review
- **Market keywords:** client retention, broker partner, academy
- **Channels:** broker channel (12 squads / 330 agent slots); WhatsApp (MENA)
- **Entry offer:** Direct-channel distribution conversation; no Market listing links (rule IV.10)
- **Proof assets:** read-only posture; evidence boundary
- **Disqualifiers:** wants us to run a signal or manage money; wants exclusivity

### 8. ICP-06 — MT5 utility collector / panel power-user — 57 (B)
- **Who:** Trader who already buys Market utilities and keeps several panels on one chart
- **Products:** Panel_Journal, Panel_Risk, Panel_Enforcement, Panel_News — price anchor $226, 3-day cycle (illustrative)
- **Pain:** Wants a complete read-only read-out set: journal, risk, news and enforcement
- **Triggers:** browsing the Market new-products feed; finding one panel and looking for the rest; a price change on a watched utility
- **Market keywords:** MT5 panel, chart panel, utility panel, account panel
- **Channels:** MQL5 Market search and the seller's other products; terminal showcase
- **Entry offer:** Start at Panel_Journal $39; all four = $226
- **Proof assets:** the four screenshots
- **Disqualifiers:** wants one all-in-one panel

## Time to parallel contracts (illustrative)

A contract = one paid licence (a Market purchase or a direct-channel sale). Model: `cycles = ceil(n / (squads x parallel x win_rate))`, `days = ramp + cycles x cycle_days` (deterministic expectation).

| parallel conversations / squad | active slots | cycles | days | months | days saved vs 1x |
|---|---|---|---|---|---|
| 1 | 12 | 13 | 189 | 6.2 | 0 |
| 2 | 24 | 7 | 105 | 3.4 | 84 |
| 3 | 36 | 5 | 77 | 2.5 | 112 |

### Capacity grid — months to N contracts (parallel = 2.0, illustrative)

| squads | N=1 | N=2 | N=4 | N=8 | N=12 |
|---|---|---|---|---|---|
| 3 | 1.6 | 2.5 | 4.4 | 8.0 | 11.7 |
| 6 | 1.1 | 1.6 | 2.5 | 4.4 | 6.2 |
| 12 | 0.7 | 1.1 | 1.6 | 2.5 | 3.4 |

### Squads needed for a deadline (parallel = 2.0, 12 squads available)

| Deadline (months) | cycles available | N=12 | N=25 | N=50 |
|---|---|---|---|---|
| 3 | 6 | 13 (short 1) | 27 (short 15) | 53 (short 41) |
| 6 | 12 | 7 | 14 (short 2) | 27 (short 15) |
| 9 | 19 | 4 | 9 | 17 (short 5) |
| 12 | 25 | 3 | 7 | 13 (short 1) |

### Parallel-contract scenarios — months to N contracts (squads 12, parallel 1.0)

declared before the run: conservative = win_rate 0.04, cycle 21 d, ramp 14 d; base = pipeline.DEFAULTS (0.08, 14 d, 7 d); upside = win_rate 0.12, cycle 10 d, ramp 7 d; squads and parallel unchanged

| N | conservative | base | upside |
|---|---|---|---|
| 12 | 17.7 mo (539 d) | 6.2 mo (189 d) | 3.2 mo (97 d) |
| 25 | 37.0 mo (1127 d) | 12.6 mo (385 d) | 6.1 mo (187 d) |
| 50 | 72.9 mo (2219 d) | 24.6 mo (749 d) | 11.7 mo (357 d) |

### What moves days to 12 contracts (one-at-a-time swing)

| Parameter | low | high | days at low | days at high | swing days | share of max |
|---|---|---|---|---|---|---|
| win_rate | 0.04 | 0.12 | 357 | 133 | 224 | 100.0% |
| cycle_days | 7 | 21 | 98 | 280 | 182 | 81.2% |
| parallel_per_squad | 1 | 3 | 189 | 77 | 112 | 50.0% |
| ramp_days | 3 | 14 | 185 | 196 | 11 | 4.9% |

## Desk plan — 12 squads across the 8 ICPs (illustrative)

Two declared apportionments of the same 12 squads: weight = attraction score (attraction); weight = attraction score / 100 x net per slot-day (value). Largest-remainder (Hamilton). Expected contracts/month = squads x parallel x win_rate x (30.44 / cycle_days); net/month = contracts x price anchor x (1 - commission); first win = ramp + the ICP's cycle.

| ICP | Attraction | Net/sale $ | Cycle d | $/slot-day | Squads (attraction) | Squads (value) | Contracts/month | Net/month $ | First win d |
|---|---|---|---|---|---|---|---|---|---|
| ICP-02 | 82 | 39.20 | 5 | 7.84 | 2 | 1 | 0.97 | 38.18 | 12 |
| ICP-01 | 78 | 31.20 | 7 | 4.46 | 2 | 1 | 0.70 | 21.71 | 14 |
| ICP-04 | 73 | 47.20 | 14 | 3.37 | 2 | 1 | 0.35 | 16.42 | 21 |
| ICP-05 | 70 | 70.40 | 21 | 3.35 | 2 | 1 | 0.23 | 16.33 | 28 |
| ICP-03 | 69 | 63.20 | 9 | 7.02 | 1 | 1 | 0.27 | 17.10 | 16 |
| ICP-07 | 66 | 47.20 | 30 | 1.57 | 1 | 0 | 0.08 | 3.83 | 37 |
| ICP-08 | 60 | 180.80 | 60 | 3.01 | 1 | 0 | 0.04 | 7.34 | 67 |
| ICP-06 | 57 | 180.80 | 3 | 60.27 | 1 | 7 | 0.81 | 146.76 | 10 |

Totals — attraction-weighted: **3.45 contracts/month**, **$267.67 net/month**; value-weighted: **7.08 contracts/month**, **$1090.75 net/month**. First possible paid contract: **ICP-06** in **10 days** (ramp + that ICP's cycle).

## Channel coverage — where the 8 ICPs are reachable (illustrative)

Derived from the declared channels on each ICP record; attraction mass = sum of the attraction scores a channel reaches, and share is of the summed ICP score (555), so shares sum above 100% where channels overlap.

| Channel | ICPs | Count | Attraction mass | Mass share | Tier A ICPs |
|---|---|---|---|---|---|
| MQL5 Market search | ICP-01, ICP-02, ICP-03, ICP-04, ICP-06 | 5 | 359 | 64.7% | ICP-01, ICP-02 |
| Broker channel | ICP-02, ICP-04, ICP-05, ICP-07, ICP-08 | 5 | 351 | 63.2% | ICP-02 |
| MQL5 blog / CodeBase | ICP-01, ICP-03, ICP-04 | 3 | 220 | 39.6% | ICP-01 |
| WhatsApp / Facebook (MENA) | ICP-01, ICP-05, ICP-08 | 3 | 208 | 37.5% | ICP-01 |
| Prop-firm communities | ICP-02 | 1 | 82 | 14.8% | ICP-02 |
| Educator referrals | ICP-05 | 1 | 70 | 12.6% | - |
| Systematic-trading communities | ICP-03 | 1 | 69 | 12.4% | - |
| Direct channel | ICP-07 | 1 | 66 | 11.9% | - |
| Prop networks | ICP-07 | 1 | 66 | 11.9% | - |
| Terminal showcase | ICP-06 | 1 | 57 | 10.3% | - |

Totals: 8 ICPs across 10 channels, 22 memberships (mean 2.75 per ICP; max overlap 3; single-channel ICPs: none). Largest mass: **MQL5 Market search**.

## Growth-rate model (monthly compounding, illustrative)

Assumptions: new buyers/month **8.0**, monthly growth in new buyers **0.03**, panels per buyer **1.25**, average list price **$56.5**, commission **0.2**, horizon **36 months**.

- buyers at month 36: **506.21**
- units at month 36: **632.76**
- net proceeds, cumulative: **$28600.73** (month 36 alone: **$1271.87**)
- last-month growth: **0.03** · annualised growth of monthly net proceeds: **0.4258**
- milestones: first sale month **1**, $1,000 net month **28**, $5,000 net month **None**, $10,000 net month **None**

### Scenarios (declared assumption sets)

declared before the run: conservative = 0.5x new buyers, 0 growth, 0.8x panels; base = growth.DEFAULTS; upside = 1.5x new buyers, growth 0.06, 1.2x panels; price and commission unchanged

| Scenario | new buyers/mo | growth/mo | panels/buyer | buyers month 36 | net cumulative | annualised growth |
|---|---|---|---|---|---|---|
| conservative | 4.0 | 0.00% | 1.0 | 144.0 | $6508.8 | 0.0 |
| base | 8.0 | 3.00% | 1.25 | 506.21 | $28600.73 | 0.4258 |
| upside | 12.0 | 6.00% | 1.5 | 1429.45 | $96916.74 | 1.0122 |

### One-at-a-time swing in month-36 cumulative net

one-at-a-time over 36 months; other assumptions held at growth.DEFAULTS; bands are declared planning ranges, not confidence intervals

| Parameter | low | high | net at low | net at high | swing | share of max |
|---|---|---|---|---|---|---|
| new_buyers_growth_monthly | 0.0 | 0.06 | $16272.0 | $53842.63 | $37570.63 | 1.0 |
| new_buyers_month | 6.0 | 10.0 | $21450.55 | $35750.91 | $14300.36 | 0.381 |
| panels_per_buyer | 1.0 | 1.5 | $22880.58 | $34320.87 | $11440.29 | 0.305 |
| avg_price_usd | 45.2 | 67.8 | $22880.58 | $34320.87 | $11440.29 | 0.305 |

Growth needed for **$50,000** cumulative net by month 36: **0.0566** per month in new buyers (base assumption 0.03; reachable: True).

## Replace every assumption with measured data

| Assumption | Where the measured number will come from |
|---|---|
| new buyers per month | MQL5 Seller Statistics: sales per product per day |
| panels per buyer | product-level sales split per buyer, same statistics page |
| price mix | share of each panel in the sales statistics |
| win rate, cycle days | mailbox: first touch date to purchase notification |
| reach | Market view and download counters per listing |
| review demand | reviews and rating on the product page (none today) |

A visual, self-contained version of this playbook is `dist/ICP_ATTRACTION.html` (rebuild: `python3 -m mql5bots.gtm.cli page --out dist/ICP_ATTRACTION.html`). A PDF print of it is `dist/ICP_ATTRACTION.pdf` (same command plus `--pdf dist/ICP_ATTRACTION.pdf`; needs a local Chrome/Chromium). Each panel submission kit (`dist/<Panel>/<Panel>_SUBMISSION_KIT.pdf`) carries the attraction ranking as an internal, ILLUSTRATIVE appendix page and appends those PDF pages after the kit pages (rebuild: `python3 dist/_generator/build_submission_kits.py`).

## Listing bridge (compliant, no figures)

The internal page itself is not uploaded to MQL5 Market: rule IV.3 forbids money and profit figures and IV.10 forbids external links. The listing carries a buyer-facing "Who this is for" block instead (`src/mql5bots/gtm/listing_copy.py`, mapping in `LEAD_ICP`), appended to each panel's FULL DESCRIPTION in `dist/<Panel>/listing.txt` and `SUBMISSION_PAYLOAD.txt` FIELD 3, and copied into the kit paste pages by the kit generator. The kit appendix stays marked NOT PART OF THE MQL5 MARKET SUBMISSION AND NOT UPLOADED.

_Replace every assumption with measured pipeline data before using any figure externally._
