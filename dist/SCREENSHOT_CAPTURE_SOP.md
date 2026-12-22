SCREENSHOT CAPTURE SOP — MQL5 Market compliant captures
=======================================================

This document is the standard operating procedure for producing the compliant
screenshots required by the MQL5 Market submission form. It is written to be
executed on a real desktop running MetaTrader 5 natively (not under Wine).

Blocker on this host: MetaTrader 5 runs under Wine and launching the terminal
crashes the Wine server, so no panel can be attached and captured here. The
capture tooling exists; it cannot execute on this host.

--------------------------------------------------------------------------
1. WHY SCREENSHOTS ARE REQUIRED
--------------------------------------------------------------------------
The MQL5 Market submission form requires at least one screenshot per listing
(up to 12 images). Rule §IV.3 forbids:
  - presenting trading strategy backtest results as real trading results
  - hinting at profits through the Product name, logo, screenshots or description

The three demo renders (position_render_buy.png, position_render_sell.png,
levels_and_money_card.png) show a withheld bot's recorded backtest trade with
positive currency figures — they are the WRONG SUBJECT and must NOT be uploaded.

--------------------------------------------------------------------------
2. CAPTURE TOOLING (already compiled, in each bundle)
--------------------------------------------------------------------------
Each panel bundle contains a Capture_*.ex5 harness that attaches the real
panel to a chart and captures a compliant PNG via ChartScreenShot():

  Panel_Risk:          Capture_risk.ex5        → captures Panel_Risk.mq5
  Panel_Journal:       Capture_journal.ex5     → captures Panel_Journal.mq5
  Panel_News:          Capture_news.ex5        → captures Panel_News.mq5
  Panel_Enforcement:   Capture_enforcement.ex5 → captures Panel_Enforcement.mq5
  All bundles:         Capture_core.ex5        → shared panel shell

Each capture EA:
  - Includes the real panel source verbatim (handlers renamed by preprocessor)
  - Draws nothing itself; every pixel comes from the panel's own rendering
  - Writes the PNG to MQL5/Files (no window capture, no GUI input, no window raise)
  - Runs on a LIVE chart (calendar API forbidden in Strategy Tester, error 4014)
  - Is bounded: one accepted capture, then stops (no per-tick log spam)
  - Writes a plain-text diagnostic report to MQL5/Files

--------------------------------------------------------------------------
3. CAPTURE PROCEDURE (execute on real MT5 desktop)
--------------------------------------------------------------------------

STEP 1 — Install the capture EA
  a. Copy the panel .ex5 and its Capture_*.ex5 into MQL5/Experts/
     (File > Open Data Folder → MQL5 → Experts).
  b. In MT5 Navigator, right-click Expert Advisors → Refresh.
  c. Verify the capture EA appears in the list.

STEP 2 — Open a live chart
  a. File > New Chart → pick a symbol (EURUSD for panels).
  b. For Panel_News: must be a LIVE chart (calendar data unavailable in tester).

STEP 3 — Attach the capture EA (NOT the panel directly)
  a. Drag the Capture_*.ex5 onto the chart, or double-click it in Navigator.
  b. The capture EA includes and initialises the real panel automatically.
  c. Verify the EA name appears in the chart's top-right corner.

STEP 4 — Confirm the capture
  a. The harness waits 12s warmup, then takes one 1280×720 screenshot.
  b. Check the Experts tab (Ctrl+T) for "Capture ...: ACCEPTED".
  c. The PNG lands in MQL5/Files (File > Open Data Folder → MQL5 → Files).
  d. A plain-text report also lands in MQL5/Files (t1_*_report.txt).

STEP 5 — Verify the capture is compliant
  - PNG, 1280×720 (within 1920×1080 max, ≥720 px on at least one side)
  - Under 2 MB
  - English text, readable
  - Shows ONLY the panel's read-out (no order ticket, no profit figure,
    no backtest result, no "+" currency figure)
  - Panel_Risk: must include "Unrealised P/L: LOSS <value>" row and at least
    one "NOT MEASURED" row
  - Panel_News: must show BLOCKED / CLEAR / NOT MEASURED state

STEP 6 — Copy the PNG into the bundle
  - Replace dist/<Product>/screenshots/README.txt with the actual PNG file.
  - Name it screenshot_1.png (matching the assets/ naming convention).

STEP 7 — Update the preflight
  - Change the product's screenshot status from BLOCKED to PASS in
    dist/MODERATION_PREFLIGHT.md.

--------------------------------------------------------------------------
4. CAPTURE EA INPUT PARAMETERS (editable before attaching)
--------------------------------------------------------------------------

  InpCaptureFile   = "t1_risk.png"     # PNG output filename in MQL5/Files
  InpReportFile    = "t1_risk_report.txt"  # plain-text diagnostic report
  InpCaptureWidth  = 1280              # spec: ≥720 on at least one side
  InpCaptureHeight = 720               # spec: ≤1920×1080
  InpWarmupMs      = 12000             # let chart paint before capture
  InpMaxTries      = 6                 # bounded retries
  InpRetryGapMs    = 4000              # gap between attempts

--------------------------------------------------------------------------
5. DIAGNOSTIC FILES (not deliverables)
--------------------------------------------------------------------------
First attempt also writes diagnostic probes (never upload these):
  t1_diag_native.png, t1_diag_800x600.bmp, t1_diag_800x600.gif,
  t1_diag_png_200x200.png, t1_diag_left.png, t1_diag_other.png

--------------------------------------------------------------------------
6. PER-BUNDLE CAPTURE TARGETS
--------------------------------------------------------------------------

Panel_Risk (capture_reference_Panel_Risk.html):
  Panel attached, six rows: risk amount, position size, exposure, margin
  estimate, money at stop, Unrealised P/L: LOSS <value>. At least one row
  reading "NOT MEASURED". No order ticket, no profit figure.

Panel_Journal (capture_reference_Panel_Journal.html):
  Panel attached, trade journal over account's own closed deals, four pages
  of eight rows, Prev/Next buttons visible, at least one full page shown.
  Metric names are row labels, not performance claims.

Panel_News (capture_reference_Panel_News.html):
  Panel attached on LIVE chart, showing BLOCKED / CLEAR / NOT MEASURED state.
  "Blackout lifts in N min" row and blocked currencies visible when BLOCKED.

Panel_Enforcement (capture_reference_Panel_Enforcement.html):
  Panel attached, record file present in MQL5/Files, refusals row with gate's
  own reason strings, record identity (chain length, head, seal) visible.

--------------------------------------------------------------------------
7. WHAT MUST NOT APPEAR IN ANY CAPTURE
--------------------------------------------------------------------------
  - Order ticket or position-opening control
  - Profit figure or "+" currency amount
  - Backtest result or equity curve
  - Any strategy's recorded trade
  - The demo renders (position_render_buy/sell.png, levels_and_money_card.png)

--------------------------------------------------------------------------
8. SIGN-OFF
--------------------------------------------------------------------------
Product captured: ____________________    PNG file: ____________________
Captured by: ____________________         Date: ____________________
Compliant (size, format, no profit figures): PASS / FAIL
Copied to dist/<Product>/screenshots/: YES / NO
