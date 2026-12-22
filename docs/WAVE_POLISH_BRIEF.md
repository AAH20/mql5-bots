# WAVE_POLISH — close the closable gaps, lift the UI, and build the marketing assets

## The rule that governs item one

**"Fix the NOT MEASURED" means closing every gap that is CLOSABLE, and keeping the ones that are not — with the reason stated.** The standing rule is unchanged: a value that genuinely cannot be computed stays `None`, and printing `0.00` for it is fabrication. So this wave **fixes causes**, never values.

## The measured inventory

| item | cause | closable? |
|---|---|---|
| `Apex_QuoteLadder` — `net=None`, 0 trades in 28 years | its own header says the **Python reference measures 395 trades / −20.0%**; the MQL5 sizing path returns `0.0` (`freeMargin` guard) so it never opens | **YES — a real defect** |
| `Panel_Risk` — `exposure` / `margin` / `atStop` / `live` = NOT MEASURED | **0 open positions** on the chart: there is nothing to measure | **YES** — capture with a position open |
| `Panel_News` — `book` = NOT MEASURED, `CalendarValueHistory failed err=4014` | the panel's own source: *"calendar functions are FORBIDDEN in the tester: FUNCTION_NOT_ALLOWED 4014"* — **by design** | **YES on a live chart**; not in the tester |
| `Apex_GoldTrend` — 1999–2003 MISSING | XAUUSD history begins 2004 | **NO — no data exists.** Stays MISSING |

**Never turn a MISSING year into a loss, and never turn an unmeasurable row into `0.00`.**

## Units

| id | deliverable |
|---|---|
| **H1** | **Fix `Apex_QuoteLadder` so it trades.** TDD: a failing test first, proving the EA's sizing path returns `0.0` where the Python reference sizes a position. Then fix the cause, recompile (quote the `Result: N errors` line), and re-run the tester. The measure of success is that the bot becomes **MEASURABLE** — not that it becomes profitable. It may well measure a loss; that is the honest outcome and it is worth more than `None`. Reconcile the new number against the Python reference's 395 trades / −20.0% and report the gap. |
| **H2** | **The UI/UX upgrade, to TradingView standard.** The panels currently render in MT5's default idiom. Lift the on-chart rendering: a real type scale, a restrained palette, aligned numeric columns, consistent row rhythm, and no element that overlaps at any panel width. Follow `ui-ux-quality`: no absolute positioning without a positioned parent, no animation on a high-frequency surface, contrast at 4.5:1 for text. **Motion budget: a panel redrawn every tick gets NONE.** Then recompile all five, re-capture, and vision-check that the new render is legible and unclipped. |
| **H3** | **The marketing assets, grounded.** From the delivered GIFs and the real records: a humanized product narrative (load `humanizer`; no superlatives, no profit hint, no significance inflation) and one `archify` architecture diagram of the system that reflects the real modules. **Every figure comes from a record or a command.** |

## The warning that must appear on every marketing asset

**A calibration mistake in the risk management turns a bot into a loser.** This is not a disclaimer bolted on; it is the measured finding, and the assets carry it with the evidence:

- The swept cost model was **5 bps**; the **measured mean is 22.185 bps — 4.44× optimistic**.
- `Apex_FadeExtreme` realised a **37.62% hit rate** against a **36.97% break-even** and a **39.71% geometric-fair** rate: a fair bet **minus 0.919 pips** of spread. The rules are uncompensated, not broken.
- A take-profit multiplied turnover **×5.59** and the net got worse.
- **A lever that improves raw return while worsening the information ratio is NOT an improvement.**
- **PBO 0.657 / 0.699** and **MinBTL 33.1 years against 6.0 observed** on the fleet.

The asset states the warning **with those numbers**, and says plainly that the same code with a mis-calibrated cost assumption or position size produces a losing book. That is the honest version of "results depend on calibration".

## Iron rules

- **No performance claim, no superlative, no profit hint.** §IV.3 makes an aggressive listing a removal.
- **A marketing asset may not state a number that is not in a record.** Every figure cites its file or command.
- **`None` stays `NOT MEASURED`; a measured zero stays `0.00`.** The distinction is the product.
- **Do not present the DCC run without its `PRICE-ONLY` label.**
- **The 14 bots are withheld.** An asset that implies otherwise is a fabrication.
- **DISK IS AT ~1000 MB FREE.** Keep artifacts small: no new multi-megabyte binaries, delete intermediates after use, and check `df -k /System/Volumes/Data` before writing anything large.
- Canonical gate: `env -u PYTHONPATH /usr/bin/python3 -m pytest`. Background any full-suite run.
- **Record path MANDATORY:** `out/wave_polish/<ID>.json`.

## Owned paths

- H1: `mql5/Apex_QuoteLadder.mq5`, `tests/test_quote_ladder_sizing.py`, `out/wave_polish/H1.json`
- H2: `mql5/Panel_*.mq5`, `tests/test_panel_ui_contract.py`, `dist/*/assets/screenshot_*.png`, `out/wave_polish/H2.json`
- H3: `docs/MARKETING_ASSETS.md`, `.archify/**`, `out/wave_polish/H3.json`
