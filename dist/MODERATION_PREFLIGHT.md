MQL5 MARKET MODERATION PREFLIGHT — pre-submission checklist
============================================================

This document is the gate a listing must pass before it is uploaded to the
MQL5 Market service. It is a self-check, not a moderation pass: only the
marketplace operator can pass moderation. Every item below must be checked
against the actual bundle on disk before any file is uploaded.

Rules cited are from MetaTrader 5 Help "How to Become a Seller" and the
Rules of Using the Market Service, as verified on this host 2026-10-16.

--------------------------------------------------------------------------
0. SELLER ACCOUNT (external gate)
--------------------------------------------------------------------------
DONE — verified 2026-12-26. https://www.mql5.com/en/users/AAH20/seller serves
"Seller - Ahmed Alaa Elsayed Hassan Ahmed - AAH20" ("No published products and
signals"). No Seller-approval step remains for any listing; the rules and the
earlier pending-state record are in dist/SELLER_VERIFICATION_CHECKLIST.md.

--------------------------------------------------------------------------
1. PRODUCT NAME (form field: Name)
--------------------------------------------------------------------------
[ ] Name is 50 characters or fewer (published maximum).
[ ] Name starts with a capital letter.
[ ] Name uses only Latin characters and numbers (spaces allowed; underscore
    is written as a space in the published name, the product id keeps it).
[ ] Name does NOT contain a version number.
[ ] Name is clear for non-professionals (no jargon-only abbreviations).
[ ] Product id (bundle directory name) may differ from the published name.

Checked against each bundle:
- Panel_Risk:        "MT5 Read Only Risk Panel with Live Loss"   = 39 chars  PASS
- Panel_Journal:     "MT5 Read Only Trade Journal Panel"           = 33 chars  PASS
- Panel_News:        "MT5 Read Only News Blackout Panel"           = 36 chars  PASS
- Panel_Enforcement: "MT5 Read Only Enforcement Record Panel"      = 40 chars  PASS
- System_A_B:        "Verifiable Risk Governance for MT5"          = 34 chars  PASS

--------------------------------------------------------------------------
2. SHORT DESCRIPTION (form field: Description)
--------------------------------------------------------------------------
[ ] ASCII only, no markdown.
[ ] No superlative (no "best", "most accurate", "ultimate", "top", etc.).
[ ] No profit hint (no "earns", "profitable", "high return", "make money",
    "alpha", "edge", "win rate as a claim", etc.).
[ ] No third-party claim (never "beats Bloomberg", "faster than X", etc.).
[ ] Character count verified against the live form limit (UNVERIFIED on
    mql5.com; seen cited as 100/150/160/250/255/300 on third-party drafts).
[ ] Fallback short description prepared in case the form caps below the
    main text length.
[ ] Brief fallback at or below 100 characters prepared as the last resort
    (all four panel bundles carry main + fallback + brief in listing.txt,
    SUBMISSION_PAYLOAD.txt and the kits).

--------------------------------------------------------------------------
3. FULL DESCRIPTION (form field: Description)
--------------------------------------------------------------------------
[ ] ASCII only, no markdown.
[ ] No superlative, no profit hint, no competitor comparison.
[ ] No moderation claim ("moderation-approved", "passed review", etc.).
[ ] No commercial claim (no revenue, customer, MRR, AUM figure).
[ ] No latency claim (none measured).
[ ] Read-only claim is structurally true (no OrderSend/OrderClose/etc. in
    the product; verified by reading the source).
[ ] NOT MEASURED contract honoured (no fabricated 0.00 where nothing was
    measured).
[ ] Evidence boundary stated (compiled but not run on authoring host,
    no Strategy Tester pass, no live/demo account traded).
[ ] #property description in the .mq5 matches the short description text.

--------------------------------------------------------------------------
4. #PROPERTY DIRECTIVES (source-level, checked in the .mq5 before compile)
--------------------------------------------------------------------------
[ ] #property link is ABSENT — rule §IV.10 forbids third-party links in
    #property link. PRESENT = automatic rejection risk.
[ ] #property version is present and matches version.txt in the bundle.
[ ] #property copyright is present (company name).
[ ] #property strict is present.
[ ] #property description is present and matches the listing short
    description.

Per-bundle #property link check:
- Panel_Risk:        ABSENT  PASS
- Panel_Journal:     ABSENT  PASS
- Panel_News:        ABSENT  PASS
- Panel_Enforcement: ABSENT  PASS
- System_A_B:        N/A (no compiled EX5; MQL5 include header only)
- Apex_SessionBreak: PRESENT — line 29: #property link "https://a2zsoc.com"
    §IV.10 VIOLATION. Cannot be submitted to MQL5 Market as-is.
    See DIRECT_CHANNEL_OFFER.md for the direct-sale path.

--------------------------------------------------------------------------
5. PRICE (form field: Price)
--------------------------------------------------------------------------
[ ] Price is 30 USD or more (published minimum).
[ ] Price is stated "for unlimited use" (not per-month unless that is the
    model; the Market model is one-time purchase with activations).
[ ] Market commission of 20% is understood (seller receives 80% of price).

Checked:
- Panel_Journal:   39 USD  PASS (≥30)
- Panel_Risk:      49 USD  PASS
- Panel_Enforcement: 59 USD PASS
- Panel_News:      79 USD  PASS
- System_A_B:      39 USD  PASS (but not submit-able to Market — see §9)

--------------------------------------------------------------------------
6. SCREENSHOTS (form field: Screenshots, up to 12 images)
--------------------------------------------------------------------------
[ ] At least ONE compliant screenshot is required before upload.
[ ] Each screenshot is PNG/GIF/JPG, max 2 MB, English text, readable.
[ ] Current spec (MQL5 articles 385 and 999): min 720 px on at least one
    side, max 1920x1080.
[ ] MetaTrader 5 Help page states 640x480 — the two specs conflict;
    640x480 fails the 720-minimum reading. Confirm at submit time which
    the live form enforces.
[ ] Recommended capture: 1280x720, under 2 MB.
[ ] No profit figure, no backtest result, no "+" currency figure may
    appear — rule §IV.3 ("present trading strategy backtest results as
    real trading results", "hint at profits through ... screenshots").
[ ] The three demo renders (position_render_buy/sell.png,
    levels_and_money_card.png) show a withheld bot's recorded trade with
    positive currency figures — they are the WRONG SUBJECT and must NOT
    be uploaded. They are left in screenshots/ only as programme assets,
    never as submission assets.
[ ] No screenshot is faked or substituted with an unrelated image.
[ ] Capture is a human step on a real desktop. NOTE 2026-12-19: the earlier
    "Wine crashes" wording was a missing-Rosetta symptom, corrected in
    docs/CERTIFICATION_FINDINGS.md 6.1. On this host the remaining blocker is
    a logged-in MT5 account: without accounts.dat the panel EA fails with
    symbol synchronization timeout. Panel_Journal's screenshot_1.png is a real
    MT5 chart capture of this panel (see §6).
[ ] Reference mockups exist in each bundle's screenshots/ directory
    (capture_reference_*.html) showing exactly what each capture must
    depict. They are NOT compliant screenshots — they are visual
    specifications for the human capture.

Per-bundle screenshot status:
- Panel_Risk:        BLOCKED — candidate only. screenshots/screenshot_1.png
                      (1280x720 PNG, 231830 bytes, sha256 3942b509...1deba7d) is a
                      real MT5 chart capture from assets/screenshot_1.png
                      (1277x536, 2026-10-17 21:30) but shows Unrealised P/L
                      NOT MEASURED and lacks the "Unrealised P/L: LOSS
                      <value>" row the SLOT 1 spec requires. DO NOT UPLOAD.
                      Re-capture needed with a live open position. Reference
                      mockup: screenshots/capture_reference_Panel_Risk.html
- Panel_Journal:     PASS — screenshots/screenshot_1.png, 1280x720 PNG,
                      251449 bytes, sha256 4cce23f9...dbe28c. Source image:
                      assets/screenshot_1.png (1277x536, file date
                      2026-10-17 09:42), MetaTrader 5 build 6259 chart on
                      EURUSD H1 with the Panel_Journal EA attached, padded to
                      1280x720 on the chart background. Content check: panel
                      fully visible and readable, all eight rows NOT MEASURED,
                      no currency figure, no order ticket, no backtest result.
                      Reference mockup: screenshots/capture_reference_Panel_Journal.html
- Panel_News:        PASS — screenshots/screenshot_1.png, 1280x720 PNG,
                      230243 bytes, sha256 2c297195...a45efdd. Source
                      assets/screenshot_1.png (1277x536, file date
                      2026-10-17 09:39), MT5 build 6259 EURUSD H1 with
                      Panel_News attached. Shows CLEAR state ("no events in
                      +/-30 min", "no blackout", blocked currencies none,
                      book-status NOT MEASURED); mockup accepts BLOCKED, CLEAR
                      or NOT MEASURED. No currency figure, ticket or backtest
                      result. Live chart capture (calendar API forbidden in
                      Strategy Tester, 4014). Reference mockup:
                      screenshots/capture_reference_Panel_News.html
- Panel_Enforcement: PASS — screenshots/screenshot_1.png, 1280x720 PNG,
                      294868 bytes, sha256 3eaf0b7a...a973d8d1. Source
                      assets/screenshot_1.png (1277x536, file date
                      2026-10-17 09:40), MT5 build 6259 EURUSD H1 with
                      Panel_Enforcement attached; source enforcement_record.json,
                      refusals 698, chain entries 702, head/seal shown, reasons
                      from the gate's own strings. No currency figure, ticket or
                      backtest result. Reference mockup:
                      screenshots/capture_reference_Panel_Enforcement.html
- System_A_B:        N/A — no compiled EX5, not submit-able to Market

--------------------------------------------------------------------------
7. CATEGORY / TYPE / UTILITY FILTER
--------------------------------------------------------------------------
[ ] Category path is exact (Market > MetaTrader 5 > Utilities > <subtype>).
[ ] Product category radio matches the published utility type.
[ ] Type is Expert Advisor / Indicator / Library (as applicable).
[ ] Closest alternative filter is named for reference at submit time.

Checked:
- Panel_Risk:        Risk management / Auxiliary utility / Expert Advisor / Panels
- Panel_Journal:     Analyzers / Auxiliary utility / Expert Advisor / Panels
- Panel_News:        Informers / Auxiliary utility / Expert Advisor / Risk management
- Panel_Enforcement: Risk management / Auxiliary utility / Expert Advisor / Panels
- System_A_B:        Libraries / Library / Library / Utilities > Risk management (alt)

--------------------------------------------------------------------------
8. COMPILED PRODUCT FILE (EX5)
--------------------------------------------------------------------------
[ ] The bundle contains exactly one compiled .ex5 file as the product.
[ ] No .mq5 source is included (Rule IV.1: product provided only as compiled
    EX5/EX4; no category requires source).
[ ] The .ex5 matches the .mq5 source in the repo (same version).
[ ] Compile log shows 0 errors, 0 warnings (if a compile was performed).
[ ] Compile is NOT byte-reproducible (four compiles of unchanged source
    produced four artifacts) — a hash identifies one build, not the source.

Checked:
- Panel_Risk:        Panel_Risk.ex5 present, version 1.02; Capture_risk.ex5 + Capture_core.ex5 included
- Panel_Journal:     Panel_Journal.ex5 present, version 1.20; Capture_journal.ex5 + Capture_core.ex5 included
- Panel_News:        Panel_News.ex5 present, version 1.02; Capture_news.ex5 + Capture_core.ex5 included
- Panel_Enforcement: Panel_Enforcement.ex5 present, version 1.02; Capture_enforcement.ex5 + Capture_core.ex5 included
- System_A_B:        NO .ex5 for the product itself — NOT submit-able (see §9)

--------------------------------------------------------------------------
8.5. CAPTURE TOOLING (screenshot harness, per bundle)
--------------------------------------------------------------------------
[ ] Each panel bundle includes its Capture_*.ex5 harness:
    - Panel_Risk: Capture_risk.ex5 + Capture_core.ex5
    - Panel_Journal: Capture_journal.ex5 + Capture_core.ex5
    - Panel_News: Capture_news.ex5 + Capture_core.ex5
    - Panel_Enforcement: Capture_enforcement.ex5 + Capture_core.ex5
[ ] Capture EAs have no #property link (§IV.10 clean).
[ ] Capture EAs attach the real panel source and capture via ChartScreenShot()
    to MQL5/Files — no window capture, no GUI input, no window raise.
[ ] Screenshot capture SOP: dist/SCREENSHOT_CAPTURE_SOP.md — human step on
    real MT5 desktop (MT5/Wine crashes on this host).
[ ] Reference mockups: dist/<Product>/screenshots/capture_reference_*.html
    — visual specifications for the human capture, NOT deliverable images.

--------------------------------------------------------------------------
9. MARKETPLACE ADMISSION (Rules of Using the Market Service)
--------------------------------------------------------------------------
[ ] Section I.1: product is written in MQL5/MQL4 (Python products are NOT
    eligible for the Market service).
[ ] Section IV.1: product is provided as a compiled EX5/EX4 file.
[ ] If either fails, the product needs a different distribution channel
    (direct sale via a2zsoc.com, broker channel, etc.) and cannot be
    uploaded to MQL5 Market.

Checked:
- Panel_Risk / Journal / News / Enforcement: ELIGIBLE (MQL5, compiled EX5)
- System_A_B: NOT ELIGIBLE (Python chassis/console/report; no EX5 for the
    product itself). See System_A_B/README.txt and its listing.txt
    [UPLOAD ORDER] block.

--------------------------------------------------------------------------
10. APEX_SESSIONBREAK EA — DIRECT CHANNEL ONLY
--------------------------------------------------------------------------
[ ] mql5/Apex_SessionBreak.mq5 line 29: #property link "https://a2zsoc.com"
    — §IV.10 violation. Cannot be submitted to MQL5 Market as-is.
[ ] EA source hash is pinned by PREREG_session_break_amendment1.json
    (ea_source_sha256_after = baabca94…9d8049d6). Editing the source to
    remove the link invalidates the pre-registration.
[ ] The EA is a trading Expert Advisor, not a read-only panel. The
    researched rule (preset loaded) earns 27.666 gross bps over 561 trades
    but does NOT clear the programme's cost barrier (44.37 bps gross edge
    per round trip required). The listing must make NO performance claim.
[ ] Shipped defaults (no preset) are the measured loser: 5,940 trades,
    0.385 net bps, t 1.77. The preset is MANDATORY and must be loaded
    before the EA is attached (see mql5/INSTALL_Apex_SessionBreak.md).
[ ] Path: direct channel via a2zsoc.com / broker channel, NOT MQL5 Market.
    See DIRECT_CHANNEL_OFFER.md.

--------------------------------------------------------------------------
11. UPLOAD SEQUENCE (not a form field)
--------------------------------------------------------------------------
[ ] MQL5 sequence: Panel_Journal (39 USD, first), then Panel_Risk (49 USD),
    then Panel_Enforcement (59 USD), then Panel_News (79 USD).
[ ] Lowest price first — least purchase friction, fastest path to first
    sale, first reviews seed the account's review base.
[ ] Panel_Risk opens only after Panel_Journal has at least one review
    (avoids zero-review profile across the account).
[ ] System_A_B is NOT in the MQL5 upload sequence.

--------------------------------------------------------------------------
12. FILES IN EACH BUNDLE (before upload)
--------------------------------------------------------------------------
[ ] listing.txt        — one labelled block per form field, paste-ready
[ ] changelog.md       — version record, no invented history
[ ] version.txt        — product version number
[ ] README.txt         — bundle description
[ ] <product>.ex5      — the compiled product file (the only upload)
[ ] assets/logo_*.png  — logo set (200x200, 140x140, 60x60)
[ ] screenshots/       — README.txt + capture_reference_*.html; Panel_Journal,
                          Panel_News and Panel_Enforcement carry a PASS
                          screenshot_1.png (see §6). Panel_Risk has a candidate
                          only (fails SLOT 1: no LOSS row; do not upload)

--------------------------------------------------------------------------
SIGN-OFF
--------------------------------------------------------------------------
Bundle checked: ____________________    Checked by: ____________________
Date: ____________________              Result:  PASS / BLOCKED
Blocker (if any): ______________________________________________________
Next step: ____________________________________________________________
