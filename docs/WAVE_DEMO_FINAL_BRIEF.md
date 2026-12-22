# WAVE_DEMO_FINAL — the solved-losers demonstration, told honestly

## The correction this document must make, in its own first paragraph

**The instruction was to demonstrate how the losers were turned into alpha winners. They were not, and this document says so.** The gate was applied and it returned no — on two independent axes, on held-out data. A demonstration that claims otherwise would invalidate every honest artifact in this repository, including the ones that measurably work.

**What IS demonstrable, and is worth more:**

1. **We solved the losers** — in the sense that the *reason each one loses* is now a measured fact rather than a mystery. Every cause is identified, several are real defects that were fixed, and the remainder are properties of the strategy rather than bugs.
2. **We built the product line that ships** — the governance layer, which is where the actual differentiation lives.
3. **We extracted the findings** — the alpha-decay result, the true-cost answer, the look-ahead-controlled macro methodology. These are publishable and none of them existed before.

## The four things that were genuinely SOLVED (each a real defect, each fixed)

| # | what was wrong | the measurement | the fix |
|---|---|---|---|
| 1 | **`req.type_filling` never set** — every order kept `ORDER_FILLING_FOK` | **963,809 × retcode=10030** in one pass; A/B: unfixed 87,052 rejections / **0 trades**, fixed **0 rejections / 694 trades** | `SupportedFillingMode()` from `SYMBOL_FILLING_MODE`, at **13 request sites across 10 EAs** — the entry path *and* the close path |
| 2 | **`QuoteLadder` measured on the wrong instrument for 28 years** | on EURUSD the quoted spread is **5,867 bps of price**, so the touch test never fires: 0 touches, 0 entries | measured on **US500 D1** instead: **529 fills**; the "untestable in MT5's tester" claim in three docs was **refuted** and corrected |
| 3 | **Two render defects that compiled clean and drew wrong** | Panel_News drew **no row text** (MT5 paints in **creation order** — its frame painted over its labels); an `OBJ_LABEL` with **empty text renders the literal word "Label"** | frame created in `OnInit`; unused slots carry a space. Both now caught by a **pixel-level runtime guard** with mutation proof |
| 4 | **The feed was mislabelled fleet-wide** | ten-plus docs described a tick-by-tick feed; every config writes **`Model=1`** (1-min OHLC), and tick density agrees at **~3.9/M1** | 40 phrases across 21 docs corrected; pinned by a test |

## The three findings that are PUBLISHABLE (none existed before this programme)

**F1 — Alpha decay, measured on the only signal that ever looked real.** The yield-curve regime: **DEV 1976–2004 IR +0.167** (beats buy-and-hold) → **TEST 2005–2026 IR −0.354** (loses by −469.7 pp). Full-window IR **−0.012**: a 50-year **tie**. CPCV (45 paths, 93% positive) and purged K-fold (90% positive) confirm the strategy's **own Sharpe is fine** — it simply does not beat holding. It cuts drawdown (−61.0% vs −77.9%) and gives up more return.

**F2 — The true-cost answer nobody had computed.** Every fleet backtest swept **5 bps**; the measured mean is **22.185 bps**. At true cost: **none of the 6 survives.** FadeExtreme and SessionBreak lose **before** the overlay (−1.54 and −1.31 bps/round trip — no viable turnover exists); the others need turnover cuts of **90.4%, 95.9% and 97.8%**. Cost lowers net **and worsens IR at every level**.

**F3 — A look-ahead-controlled macro methodology.** ALFRED vintages: `T10Y2Y` **0 differences** vs final across 10,892 + 12,143 observations; a ±2 bp threshold shift moves **≤0.63%** of regime days; and the residual limit **stated** — no `T10Y2Y` vintage before ~2019, so equality is verified 2020–2026 and **inferred** 1976–2019. The result is **admissible and fails on its merits**, not on contamination.

## The deep insights, one per line, each with its number

1. **A bot that never trades is an execution bug, not a strategy that found no setup.** 963,809 refusals wore the costume of patience.
2. **A fleet can hide an execution bug for years** when the default test symbol happens to advertise the filling mode it wrongly assumes.
3. **Testing a strategy on the wrong instrument is indistinguishable from testing a broken one.** 28 years of "0 trades" was a 5,867-bps spread.
4. **A cost assumption 4.44× too kind is enough to make an entire fleet look like a coin flip instead of a loss.**
5. **The information ratio is the metric that catches a fake improvement.** Every cost increase lowered the net and worsened the IR together.
6. **A signal that worked for 28 years and stopped is not a bug — it is alpha decay**, and only a held-out split can show it.
7. **A strategy whose own Sharpe is good can still be worthless** if it does not beat holding. Beating the market is the bar, not being profitable.
8. **Vision can hallucinate content that is not in the pixels** — it described a full set of rows on a capture that provably had none.
9. **A guard that has never failed is not a guard.** The render guard was made to fail on a live render, then restored and hash-verified.
10. **A generator that silently deletes what it does not recognise will undo a wave's work**, and it did, three times.
11. **A missing year is MISSING, never a loss. An unmeasurable value is `None`, never `0.00`.** `QuoteLadder`'s empty book is not a P&L of zero.
12. **A green bar that depends on which interpreter you invoke is not a green bar.**
13. **A defect reported from a transcript is measured on the transcript.** Four phantom defects were filed this way and refuted by hexdump or pixel measurement.

## Units

| id | deliverable |
|---|---|
| **D1** | **`docs/SOLVED_AND_WHAT_WE_LEARNED.md`** — the demonstration, written to the rules below. Humanized prose (load `humanizer`): no superlatives, no significance inflation, no rule-of-three padding, no em dashes, no promotional vocabulary. Every number cites its record or command. |
| **D2** | **`docs/ALPHA_SEARCH_DOSSIER.md`** — the three findings in full, with the gate evidence, the held-out splits, the CPCV/PBO/deflated-Sharpe numbers, and the look-ahead disposition. This is the artifact a quant would read. |
| **D3** | **Verdict** — what is demonstrable, what is not, and the one-sentence statement of what the product actually is. |

## Iron rules

- **The first paragraph states that the bots were NOT turned into alpha winners.** A document that omits this is a fabrication regardless of what else it contains.
- **Every number cites its record file or the command that produced it.** No figure appears without a source.
- **The 14 stay withheld.** Do not write a sentence implying otherwise.
- **`None` = NOT MEASURED, never 0.** A missing year is MISSING.
- **No customer, testimonial, revenue, AUM, or latency claim.**
- **Load `grounded-citations` and apply it.** A claim that cannot be cited does not appear.
- Canonical gate: `env -u PYTHONPATH /usr/bin/python3 -m pytest` — **2460 passed, 11 skipped, 1 xfailed, 0 failed.** Keep it at 0 failed.
- Check `df -k /System/Volumes/Data` before writing anything large.
- **Record path MANDATORY:** `out/wave_demo_final/<ID>.json`.

## Owned paths

- D1: `docs/SOLVED_AND_WHAT_WE_LEARNED.md`, `out/wave_demo_final/D1.json`
- D2: `docs/ALPHA_SEARCH_DOSSIER.md`, `out/wave_demo_final/D2.json`
- D3: `docs/WAVE_DEMO_FINAL_VERDICT.md`, `out/wave_demo_final/D3.json`
