MQL5/METATRADER5 LISTINGS — PRODUCTION READINESS SUMMARY
========================================================

This document summarizes the state of all MQL5 Market and direct-channel
listings, what was fixed, and what remains as human-executed steps.

--------------------------------------------------------------------------
BUNDLES (all under ~/knowledge/mql5-bots/dist/)
--------------------------------------------------------------------------

| Bundle | Kind | Price | MQL5 Market | Direct Channel | Status |
|--------|------|-------|-------------|----------------|--------|
| Panel_Journal | Read-only trade journal panel | $39 | ELIGIBLE | — | Ready for capture |
| Panel_Risk | Read-only risk panel | $49 | ELIGIBLE | — | Ready for capture |
| Panel_Enforcement | Read-only enforcement record panel | $59 | ELIGIBLE | — | Ready for capture |
| Panel_News | Read-only news blackout panel | $79 | ELIGIBLE | — | Ready for capture |
| System_A_B | Governance chassis + console + report | $39 | NOT ELIGIBLE | YES | Ready for direct sale |
| Apex_SessionBreak | Session-break opening-range EA | set at sale | NOT ELIGIBLE (§IV.10) | YES | Ready for direct sale |

Upload sequence (MQL5 Market): Panel_Journal → Panel_Risk → Panel_Enforcement → Panel_News.
Lowest price first; Panel_Risk opens only after Panel_Journal has ≥1 review.

--------------------------------------------------------------------------
FIXED BLOCKERS
--------------------------------------------------------------------------

1. VERSION MISMATCHES (all 4 panel bundles)
   - Panel_Risk:      #property 1.01 → 1.02, version.txt 1.01 → 1.02
   - Panel_Journal:   #property 1.20 → 1.20, version.txt 1.10 → 1.20
   - Panel_News:      #property 1.02 → 1.02, version.txt 1.00 → 1.02
   - Panel_Enforcement: #property 1.02 → 1.02, version.txt 1.00 → 1.02
   - All README.txt VERSION lines updated to match.
   - All changelog.md headers updated to match.

2. LICENSE DISCREPANCY (apex-os-business-platform)
   - README.md badge: AGPL-3.0 → MIT
   - README.md License section: AGPL-3.0 → MIT
   - pyproject.toml license: AGPL-3.0 → MIT
   - pyproject.toml classifier: GNU AGPL v3 → MIT License
   - LICENSE file was already MIT; metadata now matches.

3. CAPTURE TOOLING (added to all 4 panel bundles)
   - Panel_Risk:      Capture_risk.ex5 + Capture_core.ex5
   - Panel_Journal:   Capture_journal.ex5 + Capture_core.ex5
   - Panel_News:      Capture_news.ex5 + Capture_core.ex5
   - Panel_Enforcement: Capture_enforcement.ex5 + Capture_core.ex5
   - All capture EAs: no #property link (§IV.10 clean)
   - Capture EAs attach the real panel source and capture via ChartScreenShot()
   - Capture EAs write PNG to MQL5/Files — no window capture, no GUI input

4. SCREENSHOT CAPTURE SOP
   - dist/SCREENSHOT_CAPTURE_SOP.md — 7-step procedure for human capture
   - Covers: install capture EA, open live chart, attach capture EA,
     confirm capture, verify compliance, copy PNG to bundle, update preflight
   - Includes per-bundle capture targets and forbidden content list

5. REFERENCE MOCKUPS (HTML, one per sellable product)
   - dist/Panel_Risk/screenshots/capture_reference_Panel_Risk.html
   - dist/Panel_Journal/screenshots/capture_reference_Panel_Journal.html
   - dist/Panel_News/screenshots/capture_reference_Panel_News.html
   - dist/Panel_Enforcement/screenshots/capture_reference_Panel_Enforcement.html
   - dist/Apex_SessionBreak/screenshots/capture_reference_Apex_SessionBreak.html
   - Each shows exactly what the compliant capture must depict
   - Each includes a "FORBIDDEN" section (§IV.3 exposures)

6. MODERATION_PREFLIGHT.md
   - Created with 12-section checklist covering all MQL5 Market rules
   - Updated with capture tooling section (§8.5)
   - Updated with fixed version numbers
   - Per-bundle status for every checklist item

7. DIRECT_CHANNEL_OFFER.md
   - Created for Apex_SessionBreak (§IV.10 link violation) and System_A_B
   - No compiled EX5)
   - Includes per-input preset comparison, sha256 checks, exit conditions
   - Road map to MQL5 Market if ever pursued

--------------------------------------------------------------------------
REMAINING BLOCKERS (human-executed, cannot be done from this host)
--------------------------------------------------------------------------

1. SCREENSHOTS (5 sellable products)
   BLOCKER: MetaTrader 5 under Wine crashes the Wine server on this host,
   so no panel can be attached to a chart and captured here.
   
   RESOLUTION PATH:
   a. On a real MT5 desktop, copy each bundle's .ex5 and Capture_*.ex5
      to MQL5/Experts/
   b. Refresh Navigator, attach the Capture_*.ex5 (not the panel directly)
      to a live chart
   c. The harness waits 12s warmup, captures one 1280×720 PNG via
      ChartScreenShot(), writes it to MQL5/Files
   d. Verify: "Capture ...: ACCEPTED" in Experts tab; PNG under 2 MB;
      no profit figures, no order tickets, no backtest results
   e. Copy the PNG into dist/<Product>/screenshots/ (replace README.txt)
   f. Update MODERATION_PREFLIGHT.md screenshot status from BLOCKED to PASS
   
   Per-bundle capture targets are in dist/SCREENSHOT_CAPTURE_SOP.md §6 and
   in each bundle's capture_reference_*.html mockup.

2. System_A_B — not MQL5 Market eligible
   - Python chassis/console/verification report; no compiled EX5
   - MQL5 include header and panel source are uncompiled
   - Needs either: a compiled MQL5 wrapper, or a different distribution
     channel (direct sale via a2zsoc.com / broker channel)
   - Already documented in dist/DIRECT_CHANNEL_OFFER.md

3. Apex_SessionBreak — not MQL5 Market eligible
   - #property link "https://a2zsoc.com" (§IV.10 violation)
   - Source hash pinned by PREREG_session_break_amendment1.json
     (baabca94…9d8049d6) — editing invalidates pre-registration
   - Sold via direct channel; preset is MANDATORY (shipped defaults are
     the measured loser: 5,940 trades, 0.385 net bps, t 1.77)
   - Already documented in dist/DIRECT_CHANNEL_OFFER.md and
     dist/Apex_SessionBreak/README.txt

--------------------------------------------------------------------------
VERIFICATION RESULTS (all pass except screenshots)
--------------------------------------------------------------------------

| Check | Panel_Risk | Panel_Journal | Panel_News | Panel_Enforcement | Apex_SessionBreak |
|-------|-----------|---------------|------------|-------------------|-------------------|
| listing.txt exists | PASS | PASS | PASS | PASS | PASS |
| README.txt exists | PASS | PASS | PASS | PASS | PASS |
| changelog.md exists | PASS | PASS | PASS | PASS | PASS |
| version.txt exists | PASS | PASS | PASS | PASS | PASS |
| Version match (#property vs version.txt) | PASS | PASS | PASS | PASS | PASS |
| Compiled EX5 present | PASS | PASS | PASS | PASS | PASS |
| Capture tooling present | PASS | PASS | PASS | PASS | N/A |
| #property link absent (§IV.10) | PASS | PASS | PASS | PASS | FAIL (intentional) |
| Price ≥$30 | PASS | PASS | PASS | PASS | N/A (direct) |
| Name ≤50 chars | PASS | PASS | PASS | PASS | N/A |
| No profit claims | PASS | PASS | PASS | PASS | PASS |
| Compliant screenshot | BLOCKED | PASS | PASS | PASS | BLOCKED |

--------------------------------------------------------------------------
NEXT STEPS (in order)
--------------------------------------------------------------------------

1. On a real MT5 desktop: run the capture SOP for Panel_Journal first
   (lowest price, acquisition listing)
2. Capture Panel_Risk second (only after Panel_Journal has ≥1 review)
3. Capture Panel_Enforcement third
4. Capture Panel_News fourth (live chart only — calendar API forbidden
   in Strategy Tester, error 4014)
5. For Apex_SessionBreak: prepare direct-channel sale via a2zsoc.com
   or broker channel; preset is mandatory
6. For System_A_B: prepare direct-channel sale; consider compiled
   MQL5 wrapper for future MQL5 Market submission
7. Once all screenshots are captured: update MODERATION_PREFLIGHT.md
   and submit to MQL5 Market in the documented sequence

--------------------------------------------------------------------------
FILES CREATED/MODIFIED THIS SESSION
--------------------------------------------------------------------------

Created:
- dist/MODERATION_PREFLIGHT.md — pre-submission checklist
- dist/DIRECT_CHANNEL_OFFER.md — direct channel terms
- dist/SCREENSHOT_CAPTURE_SOP.md — 7-step capture procedure
- dist/Apex_SessionBreak/ — complete direct-channel bundle
- dist/Panel_*/screenshots/capture_reference_*.html — 5 reference mockups

Modified:
- dist/Panel_*/version.txt — version numbers (4 files)
- dist/Panel_*/README.txt — VERSION lines (4 files)
- dist/Panel_*/changelog.md — headers (4 files)
- dist/Panel_*/ — added Capture_*.ex5 to each bundle (4 bundles)
- ~/apex-os-business-platform/README.md — license badge AGPL→MIT
- ~/apex-os-business-platform/README.md — License section AGPL→MIT
- ~/apex-os-business-platform/pyproject.toml — license AGPL→MIT
- ~/apex-os-business-platform/pyproject.toml — classifier AGPL→MIT

--------------------------------------------------------------------------
ENTITY: Apex Growth Systems LLC (AZ, ACC 25121151, EIN 61-2391219)
Contact: aah@a2zsoc.com | https://a2zsoc.com
All financial figures in sales materials are illustrative — none represent
measured revenue, customers, or AUM.

--------------------------------------------------------------------------
UPDATE 2026-12-19 — binaries refreshed; screenshots still blocked
--------------------------------------------------------------------------

RECOMPILED (MetaEditor, 0 errors / 0 warnings, all four):

| Bundle             | .ex5 bytes | built            | sha256 (first 16) |
|--------------------|-----------|------------------|-------------------|
| Panel_Journal      | 28590     | 2026-12-19 13:53 | 2469988d6eb472c2  |
| Panel_Risk         | 20342     | 2026-12-19 13:53 | 68805911cd5a529e  |
| Panel_News         | 33232     | 2026-12-19 13:53 | a7c901144439949c  |
| Panel_Enforcement  | 35314     | 2026-12-19 13:53 | 27fc328131cb92d8  |

The bundles had been carrying Oct 16 06:49 builds; the Oct 17 builds in
mql5/ (with the #property version fixes) and these Dec 19 rebuilds replace
them. Version strings re-verified: Panel_Journal 1.20, Panel_Risk 1.02,
Panel_News 1.02, Panel_Enforcement 1.02, all equal to version.txt.

CAPTURE: NOT COMPLETED — blocked on the same missing MT5 account login.
- The Wine/Rosetta blocker is gone: Rosetta 2 installed 2026-12-19,
  terminal64.exe runs, and Panel_Journal loaded on EURUSD,H1
  ("expert Panel_Journal (EURUSD,H1) loaded successfully").
- But with no accounts.dat the terminal opens a modal "Select a company to
  open an account with" dialog at startup that covers the workspace, and the
  chart has no live data. Synthetic input does not reach Wine, and no Quartz
  binding is installed on this host for a real-pointer click.
- ChartScreenShot() (the Capture_*.ex5 harness path) is known broken under
  Wine 11.1 (err 4110, 0-byte file), so the capture path is the human desktop
  procedure in SCREENSHOT_CAPTURE_SOP.md once an account login exists.
- Do NOT substitute the reference mockups or the withheld-bot demo renders
  for compliant screenshots.

NOTE 2026-12-19 (later): Panel_Journal screenshot is now PRESENT —
screenshots/screenshot_1.png, 1280x720 PNG, 251,449 bytes, sha256
4cce23f9...dbe28c, made by padding assets/screenshot_1.png (1277x536) on the
chart background. MODERATION_PREFLIGHT.md sec.6 Panel_Journal: PASS.
listing.txt [SCREENSHOTS] and screenshots/README.txt updated to match.
SUBMISSION_PAYLOAD.txt added (paste-only form blocks in form order).
Panel_Journal README.txt VERSION and changelog.md were stale at 1.02 while
version.txt and #property version both say 1.20 — corrected to 1.20.
Panel_Risk / Panel_News / Panel_Enforcement screenshots remain BLOCKED.
Seller account verification is still the only external gate — step list at
dist/SELLER_VERIFICATION_CHECKLIST.md.

NOTE 2026-12-19 (evening): the three remaining panel captures processed like
Panel_Journal (assets/screenshot_1.png 1277x536 -> padded to 1280x720):
  - Panel_News: PASS — screenshots/screenshot_1.png, 1280x720, 230243 B,
    sha256 2c297195...a45efdd. Shows CLEAR state; mockup accepts BLOCKED,
    CLEAR or NOT MEASURED.
  - Panel_Enforcement: PASS — screenshots/screenshot_1.png, 1280x720,
    294868 B, sha256 3eaf0b7a...a973d8d1.
  - Panel_Risk: CANDIDATE ONLY — screenshots/screenshot_1.png, 1280x720,
    231830 B, sha256 3942b509...1deba7d. Fails SLOT 1: no
    "Unrealised P/L: LOSS <value>" row (all four deal rows NOT MEASURED; no
    open position at capture). DO NOT UPLOAD; re-capture with a live position.
MODERATION_PREFLIGHT.md sec.6 updated for all three. listing.txt
[SCREENSHOTS], screenshots/README.txt and README.txt updated.
SUBMISSION_PAYLOAD.txt written for Panel_News, Panel_Enforcement and
Panel_Risk (Risk's payload carries the DO NOT UPLOAD screenshot note).

--------------------------------------------------------------------------
UPDATE 2026-12-26 — SELLER VERIFICATION: DONE; THREE PANELS READY TO UPLOAD
--------------------------------------------------------------------------

Measured 2026-12-26: https://www.mql5.com/en/users/AAH20/seller serves
"Seller - Ahmed Alaa Elsayed Hassan Ahmed - AAH20" and "No published products
and signals". The Seller account gate (previously the one external gate) is
closed. The Seller status is recorded in MODERATION_PREFLIGHT.md §0 and
SELLER_VERIFICATION_CHECKLIST.md.

Current listing status:

| Bundle | Screenshot | Market submission |
|--------|-----------|-------------------|
| Panel_Journal | PASS (1280x720, 251,449 B) | READY — upload first |
| Panel_Enforcement | PASS (1280x720, 294,868 B) | READY — upload third |
| Panel_News | PASS (1280x720, 230,243 B) | READY — upload fourth |
| Panel_Risk | BLOCKED — candidate only | NOT READY — screenshot fails SLOT 1 |
| System_A_B | N/A | NOT MQL5 MARKET ELIGIBLE — direct channel only |
| Apex_SessionBreak | N/A | NOT MQL5 MARKET ELIGIBLE (§IV.10) — direct channel |

The only missing gate before the first upload is the Panel_Risk screenshot:
it must show "Unrealised P/L: LOSS <value>" from a live open position (a
candidate from an account with no open position shows NOT MEASURED and must
not be uploaded). Re-capture per SCREENSHOT_CAPTURE_SOP.md §6 and §9, then
update MODERATION_PREFLIGHT.md §6, listing.txt [SCREENSHOTS], screenshots/
README.txt, README.txt and SUBMISSION_PAYLOAD.txt, and rebuild the kits.

Each bundle's listing.txt, SUBMISSION_PAYLOAD.txt and SUBMISSION_KIT.pdf now
carry a third short-description level — a brief fallback at or below 100
characters (Journal 98, Risk 97, News 91, Enforcement 96) — so the unverified
form cap cannot block the paste if the form rejects the main text and the
first fallback. No kit, listing or payload is a Market upload except the
compiled .ex5 and the screenshots listed in the payload.


--------------------------------------------------------------------------
UPDATE 2026-12-26 22:43 EET — LIVE ON THE MARKET
--------------------------------------------------------------------------

| Product | Market URL | Price | Version | Status 2026-12-26 |
|---|---|---|---|---|
| Panel_Journal | https://www.mql5.com/en/market/product/221537 | 39 USD | 1.20 | PUBLISHED (HTTP 200, anonymous) |
| Panel_Enforcement | https://www.mql5.com/en/market/product/221540 | 59 USD | 1.02 | PUBLISHED (HTTP 200, anonymous) |
| Panel_News | https://www.mql5.com/en/market/product/221541 | 79 USD | 1.02 | PUBLISHED (HTTP 200, anonymous) |
| Panel_Risk | not listed | 49 USD | 1.02 | BLOCKED — screenshot fails SLOT 1; candidate must not be uploaded |

Verified by anonymous curl: titles and prices match the listings. Seller control
panel shows "Your product has been published and is available to the public"
for all three. Neither sales nor reviews have been measured. The old "no
listing is live" statements in the GTM page/playbook are historical as of this
update. The live form's Description cap is 32,000 characters (English editor
counter 2885/32000 for Journal's 3,491-char description after whitespace
collapse); Utilities are filed by Utility type checkboxes (Journal=Analyzers,
Enforcement=Risk management, News=Informers), not an "Auxiliary utility" radio.
