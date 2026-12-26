SCREENSHOT CAPTURE SOP — MQL5 Market compliant captures
=======================================================

This document is the standard operating procedure for producing the compliant
screenshots required by the MQL5 Market submission form. It is written to be
executed on a real desktop running MetaTrader 5 natively (not under Wine).

HOST STATE (2026-12-26): MetaTrader 5 runs under Wine and Rosetta 2; a terminal
with no accounts.dat opens the modal "select a company" wizard, no symbol
synchronises and no panel renders. ChartScreenShot() returns error 4110 under
this Wine build. No trading account is logged in on this host, so no live
capture is possible here; on a native MT5 desktop the ChartScreenShot() path in
section 2 is the procedure, and on this host a background pixel read of the
terminal window is the alternative once an account is logged in.

PANEL_RISK IS THE ONE OPEN SCREENSHOT GATE — see section 9.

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

--------------------------------------------------------------------------
9. PANEL_RISK GATE — the only open screenshot gate (as of 2026-12-26)
--------------------------------------------------------------------------
Status: BLOCKED. The existing candidate (screenshots/screenshot_1.png,
1280x720, 231,830 B, sha256 3942b509...1deba7d) was captured with no open
position: it shows "Unrealised P/L: NOT MEASURED" and fails SLOT 1. DO NOT
UPLOAD IT. The other three panels' screenshots PASS.

What the recapture must contain (SLOT 1):
  [ ] MT5 logged in to an account (demo is sufficient), live chart, EURUSD H1
  [ ] at least one open position in floating loss (the loss must be real on the
      terminal, not edited)
  [ ] Panel_Risk attached: the "Unrealised P/L: LOSS <value>" row is visible
  [ ] at least one row reads "NOT MEASURED" (e.g. leave the stop empty so the
      money-at-stop row is NOT MEASURED)
  [ ] no order ticket, no profit/positive currency figure, no backtest result
  [ ] PNG, 1280x720 (or within the 720-min / 1920x1080 spec), <= 2 MB, English

Capture route (native MT5 desktop): install Panel_Risk.ex5 + Capture_risk.ex5 +
Capture_core.ex5 into MQL5/Experts, attach Capture_risk on the live chart that
holds the losing position, wait for "Capture ...: ACCEPTED", collect the PNG
from MQL5/Files. On this Wine host ChartScreenShot() returns 4110: use a
background pixel capture of the terminal window with the position and panel on
screen after an account is logged in (never raise/steal focus).

After a compliant PNG exists, update ALL of:
  1. dist/Panel_Risk/screenshots/screenshot_1.png (new 1280x720 PNG)
  2. dist/Panel_Risk/screenshots/README.txt (bytes, sha256, content note)
  3. dist/Panel_Risk/listing.txt [SCREENSHOTS]
  4. dist/Panel_Risk/SUBMISSION_PAYLOAD.txt (screenshot check + pending list)
  5. dist/Panel_Risk/README.txt (screenshot line)
  6. dist/MODERATION_PREFLIGHT.md section 6 (BLOCKED -> PASS)
  7. dist/MODERATION_PREFLIGHT.md section 11 upload sequence (Panel_Risk opens
     after Panel_Journal has at least one review)
  8. dist/FINAL_PRODUCTION_READINESS.md (append an update)
  9. dist/_generator/build_submission_kits.py META['Panel_Risk'] (shot,
     shot_bytes, shot_sha, shot_note, pin, ready=True) and rebuild the kits
     with: env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 dist/_generator/build_submission_kits.py
Then run the listing/GTM guards:
  env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_gtm.py \
    tests/test_listing_icp_section.py tests/test_grounding_guard.py \
    tests/test_claim_audit.py tests/test_listings_panel_suite.py \
    tests/test_panel_journal_product.py tests/test_panel_properties.py \
    tests/test_python39_compat.py tests/test_docs_encoding_fact.py
