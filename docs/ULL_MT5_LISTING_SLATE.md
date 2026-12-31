# ULL → MT5 premium listing slate (BUILT — NOT READY TO UPLOAD)

Generated: 2026-12-31 | Grounding: derived from `docs/ULL_MT5_PORTFOLIO_AUDIT.md` and pinned source commits.

**Status: all three pure-MQL5 products are built and compile with MetaEditor: 0 errors, 0 warnings.**

| product | source | compiled `.ex5` | bytes |
|---|---|---|---:|
| Apex Execution Control Desk | `mql5/Apex_ExecutionControlDesk.mq5` | `mql5/Apex_ExecutionControlDesk.ex5` | 32,886 |
| Apex Optimal Execution Scheduler | `mql5/Apex_OptimalExecutionScheduler.mq5` | `mql5/Apex_OptimalExecutionScheduler.ex5` | 38,040 |
| Apex Execution Quality Audit | `mql5/Apex_ExecutionQualityAudit.mq5` | `mql5/Apex_ExecutionQualityAudit.ex5` | 47,128 |

**Not done yet:** no MT5 screenshot, no MQL5 product id, no upload. Do not create a MQL5 product record until the screenshot, runtime screenshot check and listing self-check are complete. The descriptions below match the current implementation; re-check them if the code changes.

## 1. Apex Execution Control Desk

- **Proposed title:** Apex Execution Control Desk (27 characters)
- **Type / categories:** Utilities; Utility types **Risk management** + **Order management**
- **Proposed price:** 950 USD (top observed utility listing in the 2026-12-31 live sample; MQL5 minimum 30 USD, 20% commission)
- **Source lead:** Apex_ULL `03743ac708` pre-trade check set; ApexAMM `73d00116b5` collar/size/position checks
- **Status:** BUILT / compiled; not the existing read-only Panel_Risk

**Short description (<=100 chars):**
Order-entry desk with pre-trade price, size, notional and position checks.

**Full description (draft):**

Apex Execution Control Desk is an order-entry and pre-trade risk control utility for MetaTrader 5. One chart panel submits manual market orders and checks each order against your limits before the order is sent.

The desk checks a price collar around the previous daily close, a maximum order volume, a maximum notional value per order, a position limit for the symbol, the current spread, account drawdown, the position count and a manual kill switch. Every order carries a configured protective stop. An order is sent only when every check passes. If a check fails, the desk leaves the order unsent and records the reason.

The panel shows the risk amount, the risk-based position size, current spread, collar distance, order notional, open position count and lots, live floating result and the last decision. Each decision is written to `MQL5/Files/ApexECD_decisions.csv` with the time, symbol, side, volume, price, stop distance, result and reason.

The desk does not choose a trade direction, does not run a strategy and does not promise any result. It places an order only after you press its BUY or SELL button. It is implemented in pure MQL5 with no DLLs, external services or links.

**Implemented in source:** `CheckPreTrade`, `RiskLots`, `SendEntry`, `LogDecision`, busy kill-switch toggle; `tools/check_mql5.py` passes; compile: 0 errors, 0 warnings.

## 2. Apex Optimal Execution Scheduler

- **Proposed title:** Apex Optimal Execution Scheduler (32 characters)
- **Type / categories:** Utilities; Utility type **Order management**
- **Proposed price:** 799 USD
- **Source lead:** hft-microstructure-kernel `d4d92726bc` Almgren-Chriss liquidation model; ApexAMM `73d00116b5`; Apex_ULL `03743ac708`
- **Status:** BUILT / compiled

**Short description (<=100 chars):**
Work one parent order over time with a disciplined Almgren-Chriss schedule.

**Full description (draft):**

Apex Optimal Execution Scheduler is an execution utility for working one user-approved parent order over a chosen time window. It divides the parent volume into child orders using a hyperbolic Almgren-Chriss schedule.

You set the symbol, side, total volume, start delay, duration, number of slices, urgency parameter, maximum slice size, stop distance and allowed price move. PREVIEW builds the plan and writes every slice time and volume to `MQL5/Files/ApexOES_plan.csv`. START begins the confirmed schedule; STOP ends it. The panel shows state, side, parent volume, slice count, urgency, sent and skipped volume, next slice time and the last result.

At each scheduled time the utility checks the price limit and the risk gate before sending the child order. A child order carries a configured protective stop. A slice is skipped when the price has moved beyond the configured limit. The scheduler does not select a direction, run a prediction strategy or guarantee fills; broker execution, spread, gaps and liquidity can change the result.

The utility is implemented in pure MQL5 with no DLLs, external services or links.

**Implemented in source:** `BuildSchedule`, `LogPlan`, `ProcessSchedule`, `RiskGateOpen`, `SendEntry`; `tools/check_mql5.py` passes; compile: 0 errors, 0 warnings.

## 3. Apex Execution Quality Audit

- **Proposed title:** Apex Execution Quality Audit (28 characters)
- **Type / categories:** Utilities; Utility types **Analyzers** + **Data export**
- **Proposed price:** 399 USD
- **Source lead:** apex-exec-audit `35b9765990` (43 tests passed locally); apex-quant `657e5ce99c` cost-ceiling method (negative results retained)
- **Status:** BUILT / compiled

**Short description (<=100 chars):**
Read-only execution cost and fill audit for MT5 account history.

**Full description (draft):**

Apex Execution Quality Audit is a read-only history-analysis utility for MetaTrader 5. It rebuilds completed trades from account deals and separates gross result, commission, swap and fees into an auditable cost breakdown.

The audit has five pages: Summary, By symbol (top eight symbols), By session, By hour and By weekday, using the selected history window. A group with no trades and any metric the terminal cannot compute is displayed as NOT MEASURED, never as a zero that looks measured.

The EXPORT button writes `MQL5/Files/execution_audit_<timestamp>.csv` with one row per closed trade (symbol, side, volume, open/close time, entry/exit price, gross, commission, swap, fee) and writes a self-contained HTML report. An input can point the utility at a CSV file in MQL5/Files using the same column layout instead of reading account history.

The utility does not place, change or close orders and does not use DLLs or external services. It reports what the selected data contains; it does not claim that any strategy is profitable and does not provide investment advice.

**Implemented in source:** `LoadHistory`, `LoadCsv`, `AddTrade`, `ExportCsv`, `ExportHtml`, five render pages; `tools/check_mql5.py` passes; compile: 0 errors, 0 warnings.

## 4. Pre-upload gates for all three

- [x] Pure MQL5 build; compiled `.ex5` under MetaEditor with 0 errors, 0 warnings; no DLL/WebRequest/network calls.
- [ ] Real 1280x720 MT5 screenshot of each product (no mockup/render), readable English, <= 2 MB.
- [ ] Runtime screenshot check that every claimed control is visible.
- [ ] No profit claim, no performance promise, no external link, no missing-value zeros.
- [ ] Name uniqueness checked against the live MQL5 Market on submission day.
- [ ] Fresh capability review against the MQL5 Rules before pressing Submit for review.
- [ ] Listing price and activation count set explicitly; unlimited option the only paid mode; rental boxes off unless consciously priced.

Generated: 2026-12-31 | Grounding: built sources and compile artifacts in this repo; no MQL5 product exists for these titles yet.
This document was generated by AI agents. All claims should be verified before external use. Financial projections are illustrative and based on hypothetical assumptions. No revenue or customer data exists unless explicitly stated.
