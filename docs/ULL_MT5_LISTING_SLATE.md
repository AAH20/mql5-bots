# ULL → MT5 premium listing slate (DRAFT — NOT READY TO UPLOAD)

Generated: 2026-12-31 | Grounding: derived from `docs/ULL_MT5_PORTFOLIO_AUDIT.md` and the pinned source commits named there.

**Status of every product below: spec only. No `.ex5` exists for these new titles, no screenshots exist, no MQL5 product id exists.** Do not create a MQL5 product record until the executable, screenshot and self-check are complete. The descriptions below describe the intended feature contract and must be edited to match the implementation before submission.

## 1. Apex Execution Control Desk

- **Proposed title:** Apex Execution Control Desk (27 characters)
- **Type / categories:** Utilities; Utility types **Risk management** + **Order management**
- **Proposed price:** 950 USD (top observed utility listing in the 2026-12-31 live sample; MQL5 minimum 30 USD, 20% commission)
- **Source lead:** Apex_ULL `03743ac708` tick-to-order probe pre-trade check set; ApexAMM `73d00116b5` collar/size/position checks
- **Status:** SPEC ONLY — requires new pure-MQL5 EX5; not the existing read-only Panel_Risk

**Short description (<=100 chars):**
Order-entry desk with pre-trade price, size, notional and position checks.

**Full description (draft):**

Apex Execution Control Desk is an order-entry and pre-trade risk control utility for MetaTrader 5. It provides one chart panel for manual market and pending orders, and it checks each order against your limits before the order is sent.

The desk checks:
- a price collar around the current reference price;
- a maximum order volume;
- a maximum notional value per order;
- a position limit for the symbol;
- a manual kill switch that blocks new orders while enabled.

An order is sent only when every enabled check passes. If a check fails, the desk keeps the order unsent and records the reason. The panel also shows the account's open positions and live floating result for the current symbol.

Each decision is written to a local CSV audit file under MQL5/Files with the time, symbol, side, volume, requested price, check results and send result. The desk does not choose a trade direction, does not run a strategy and does not promise any result. It places an order only after you press its own order button.

The utility is implemented in pure MQL5. It does not use DLLs, external services or links.

**Must be true in the build:** every check implemented and tested; CSV path documented; no automatic signal generation; no performance claim; screenshot must show the desk with checks visible; listing copy must not mention Apex_ULL/ApexAMM native latency numbers.

## 2. Apex Optimal Execution Scheduler

- **Proposed title:** Apex Optimal Execution Scheduler (32 characters)
- **Type / categories:** Utilities; Utility type **Order management**
- **Proposed price:** 799 USD
- **Source lead:** hft-microstructure-kernel `d4d92726bc` Almgren-Chriss liquidation model; ApexAMM `73d00116b5`; Apex_ULL `03743ac708`
- **Status:** SPEC ONLY — requires new pure-MQL5 EX5

**Short description (<=100 chars):**
Work one parent order over time with a disciplined Almgren-Chriss schedule.

**Full description (draft):**

Apex Optimal Execution Scheduler is an execution utility for working one user-approved order over a chosen time window. It divides the parent volume into child orders using a hyperbolic Almgren-Chriss schedule and shows the full plan before the first child order is sent.

You set the symbol, side, total volume, start time, duration, number of slices, urgency parameter, maximum slice size and an allowed price limit. The utility previews the planned time and volume of each slice. After you confirm the plan, the utility sends the child orders at their scheduled times while the account and the symbol are available. You can stop the schedule at any time with a chart button. A slice is not sent when it would breach the configured price limit.

The scheduler does not select a market direction, place an unconfirmed first order, run a prediction strategy or make a profit claim. It does not guarantee fills; broker execution, spread, gaps and liquidity can change the result. It is a manual execution tool for the user's own order.

The utility is implemented in pure MQL5. It does not use DLLs, external services or links.

**Must be true in the build:** schedule preview matches actual slices; cancel/stop path tested; slips, rejects and partial fills handled explicitly; no claim that the schedule improves profit; screenshot shows the preview and active schedule.

## 3. Apex Execution Quality Audit

- **Proposed title:** Apex Execution Quality Audit (28 characters)
- **Type / categories:** Utilities; Utility types **Analyzers** + **Data export**
- **Proposed price:** 399 USD
- **Source lead:** apex-exec-audit `35b9765990` (43 tests passed locally); apex-quant `657e5ce99c` cost-ceiling method (negative results retained)
- **Status:** SPEC ONLY — requires new pure-MQL5 EX5

**Short description (<=100 chars):**
Read-only execution cost and fill audit for MT5 account history.

**Full description (draft):**

Apex Execution Quality Audit is a read-only history-analysis utility for MetaTrader 5. It rebuilds completed trades from account deals and separates gross result, commission, swap and fees into an auditable cost breakdown.

The audit shows results by symbol, session, hour, weekday and time range. A value that the terminal cannot compute from available data is displayed as NOT MEASURED, never as zero. The utility can also read a CSV file of fills placed in MQL5/Files when its required columns are present; rows that lack a usable reference are marked NOT MEASURED.

You can export the audit as a CSV ledger and a self-contained HTML report under MQL5/Files. The utility does not place, change or close orders and it does not use DLLs or external services.

The audit reports what the account history contains. It does not claim that any trading strategy is profitable and it does not provide investment advice.

**Must be true in the build:** every displayed metric recomputed from deals/CSV with exact arithmetic; missing data shown as NOT MEASURED; read-only verified; export round-trip tested; screenshot shows a real audit view (no mock-up); no performance claim.

## 4. Pre-upload gates for all three

- [ ] Pure MQL5 build; compiled `.ex5` under MetaEditor with zero errors; no DLL/WebRequest/network calls.
- [ ] Every feature named in the listing is implemented and assigned a test or a recorded manual check.
- [ ] Real 1280x720 MT5 screenshot of the product (no mockup/render), readable English, <= 2 MB.
- [ ] No profit claim, no performance promise, no external link, no missing-value zeros.
- [ ] Name uniqueness checked against the live MQL5 Market on submission day.
- [ ] Fresh capability review against the MQL5 Rules before pressing Submit for review.
- [ ] Listing price and activation count set explicitly; unlimited option the only paid mode; rental boxes off unless consciously priced.

Generated: 2026-12-31 | Grounding: internal draft tied to the audit file; no product exists yet.
This document was generated by AI agents. All claims should be verified before external use. Financial projections are illustrative and based on hypothetical assumptions. No revenue or customer data exists unless explicitly stated.
