# WAVE_VERIFY30 — bring the 30-year evidence inside the product boundary

## Why this wave exists

The 14 bots are settled: measured losers over the longest horizon the data supports (FX 28y, DCC 30.69y). What ships is the **governance chassis, the four panels, the console, and the verification instrument** — so the new long-horizon evidence must be *inside* those products, or the product is certifying a book it cannot see.

**Measured gap (grep, this turn):** `tools/verification_report.py` contains **no reference** to `wave_30y` (or `wave_fix3` / `wave_system` / `wave_market`); `src/mql5bots/system/*.py` contains **no** occurrence of `horizon`. The instrument has a `reports_glob` mechanism (it parses MT5 `.htm` reports) — so it can read `out/wave_30y/reports/`, but nothing points it there.

## TDD iron law — binding

**NO PRODUCTION CODE WITHOUT A FAILING TEST FIRST.** A `ModuleNotFoundError` is not a RED; the stubs must exist so the RED is an **assertion failure**. Run the test, confirm it fails for the RIGHT reason, and if the spec is wrong, **fix the spec and say so**.

## Units

| id | deliverable |
|---|---|
| **Z1** | **Test the instrument against the 30-year evidence.** Write the failing test first: the verification instrument must be able to consume a 30-year book (the `out/wave_30y/reports/` corpus, and/or `Y1.json`). Run it RED, show the assertion, then make it pass — or, if it genuinely cannot, **report the gap honestly and stop** rather than weakening the test. |
| **Z2** | **The long-horizon verdict inside the product.** TDD: the chassis/console must expose the 14 withheld **with their long-horizon reasons** (FadeExtreme −14,235.04 over 28y, 5/28; QuoteLadder 0 trades in 28y; the DCC 8 negative IR over 30.69y, price-only). RED first. |
| **Z3** | **Verdict.** What the instrument now verifies, what it still cannot, and the final product state. |

## Iron rules

- **`None` = NOT MEASURED, never 0.** `QuoteLadder`'s record stores `None`; a reader that coerces it to `0` is a **defect**, and the test must catch it.
- **Never present the DCC run as filing-driven.** The record says `labelling.variant = "PRICE-ONLY"`; anything that reports it must carry that label.
- **A `NO REPORT` / `bars=0` year is MISSING, not a loss.** `GoldTrend`'s 1999–2003 are MISSING; a summary that divides by 28 instead of 23 is wrong.
- **Do not re-tune any bot.** This wave wires evidence into products; it does not search for an edge.
- **No performance claim.** The 14 stay withheld.
- `/usr/bin/python3`; the suite is green at **2248 passed / 0 failed** and must stay green.
- **Record path MANDATORY:** `out/wave_verify30/<ID>.json`.
- **Never run the full pytest suite in a foreground call** — it can exceed the tool timeout and kill the unit (this happened to Y2's first attempt). Use a background process and read the log.

## Owned paths

- Z1: `tests/test_verification_30y.py`, `tools/verification_report.py`, `out/wave_verify30/Z1.json`
- Z2: `tests/test_chassis_30y.py`, `src/mql5bots/system/{chassis.py,console.py}`, `out/wave_verify30/Z2.json`
- Z3: `docs/WAVE_VERIFY30_VERDICT.md`, `out/wave_verify30/Z3.json`
