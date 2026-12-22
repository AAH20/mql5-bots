# Solved, and what we learned

The instruction was to show how the losers were turned into alpha winners. They were not. The gate was applied and it returned no, twice, on independent axes, on held-out data. Everything below is written against that result. The 14 bots stay withheld, none of them is launchable, and no sentence here should be read as claiming otherwise.

Three things are demonstrable, and they are worth more than a claimed win. We solved the losers, in the sense that the reason each one loses is now a measured fact rather than a mystery; four of those reasons were real defects and all four are fixed. We built the product line that ships, which is the governance layer rather than the signals. And we extracted three findings that did not exist before this programme.

Every number below cites the record file it came from. Each claim carries one of three labels: FETCHED (read from a record), INFERRED (derived from records but not stated by any one of them), or UNVERIFIED (not carried by any record I could fetch).

## The four defects that were solved

Each was a real defect, each was measured before and after, and each is fixed. No strategy arithmetic changed.

**1. Every order asked for a filling mode the symbol did not offer.** `SendEntry()` built its request with `ZeroMemory()` and never set `req.type_filling`, so the field kept the zero value `ORDER_FILLING_FOK`. On a symbol that does not advertise FOK the server refused every entry with retcode 10030. Measured before the fix: 963,809 refusals at retcode 10030 in one pass, final balance 10,000.00, 0 trades (FETCHED: out/wave_polish/H1.json). The A/B proof is on Apex_FadeExtreme, run on US500, which advertises IOC only: unfixed, 87,052 refusals at 10030 and 0 trades; fixed, 0 refusals at 10030 and 694 trades (FETCHED: out/wave_polish/H4.json). The fix is `SupportedFillingMode()` reading `SYMBOL_FILLING_MODE`, applied at 13 order-request sites across the nine EAs in H4's blast radius (FETCHED: out/wave_polish/H4.json), plus the entry site H1 fixed in Apex_QuoteLadder (FETCHED: out/wave_polish/H1.json). The brief states this as 13 sites across 10 EAs; the records carry 13 sites across nine EAs, and one further site in the tenth.

**2. QuoteLadder was measured on the wrong instrument for 28 years.** Its quoted ladder is an absolute price-unit constant (spread = 1.290770), so it is a sane fraction of price only on the price scale its reference data has. On EURUSD that spread is 5,867 bps of price and the touch test never fires: 0 touches on both sides over 364,214 ticks, so no entry was ever attempted (FETCHED: out/wave_polish/H1.json). Run on US500 Daily, the price scale the ladder is calibrated to, the same EA filled 529 trades (FETCHED: out/wave_polish/H1.json). The claim in three docs that the bot is untestable in MT5's tester was refuted by that measurement and corrected (FETCHED: out/wave_polish/H2.json). The bot's own reference is still a measured loser (395 trades, -20.0%, profit factor 0.0354), and the 529 is a count of whether it can trade at all, not a result (FETCHED: out/wave_polish/H2.json).

**3. Two render defects compiled clean and drew wrong.** Panel_News drew no row text at all: MT5 paints chart objects in creation order, and its frame was created after its row labels, so the frame painted over them (FETCHED: out/wave_polish/H2.json). An `OBJ_LABEL` whose text is the empty string rendered the literal word "Label" over the row text (FETCHED: out/wave_polish/H2.json). Both were fixed, and both are now caught by a runtime guard that measures pixels rather than reading source (FETCHED: out/wave_polish/H6.json).

**4. The feed was mislabelled fleet-wide.** Every config writes `Model=1` (1-minute OHLC), and the reports agree independently at about 3.9 ticks per M1 bar, which is the four O/H/L/C prices per minute (FETCHED: docs/FEED_MODEL_CORRECTION.md). 21 documentation files described a tick-by-tick feed (FETCHED: tests/test_feed_model_fact.py, whose docstring states the count and whose body forbids the phrase outside four allowed files). The correction is docs/FEED_MODEL_CORRECTION.md and a test pins it. The brief's figure of 40 phrases across those files is not carried by a record I could fetch (UNVERIFIED).

## The three findings

**F1. Alpha decay, measured on the only signal that ever looked real.** The yield-curve regime (FRED T10Y2Y as a risk dial) earned an information ratio of +0.167 against buy-and-hold on the DEV window 1976-2004, and -0.354 on the held-out TEST window 2005-2026, a gap of -469.7 pp (FETCHED: out/wave_alpha/A1.json). Across the full window the information ratio is -0.012, a 50-year tie (FETCHED: out/wave_alpha/A1.json). The strategy's own Sharpe is fine: CPCV gives 45 paths with 93.3% positive and purged K-fold gives 90% positive, both of which describe the strategy's own Sharpe and not the beat-the-market bar the gate requires (FETCHED: out/wave_alpha/A1.json). It cuts the maximum drawdown from -77.9% to -61.0% and gives up more return than the drawdown saves (FETCHED: out/wave_alpha/A1.json). No MQL5 EA was built for it, because the gate did not pass (FETCHED: out/wave_alpha/A1.json).

**F2. The true-cost answer nobody had computed.** Every fleet backtest swept a flat 5.0 bps of cost; the measured mean is 22.185 bps, an optimism ratio of 4.437 (FETCHED: out/wave_alpha/A2.json). At the measured cost none of the six FX bots survives: every costed net is negative and every information ratio against buy-and-hold is negative (FETCHED: out/wave_alpha/A2.json). FadeExtreme and SessionBreak lose before any overlay, at -1.5439 and -1.3081 bps per round trip, so no turnover reduction rescues them (FETCHED: out/wave_alpha/A2.json). The others would need turnover cuts of 90.35% (VolExpansion), 95.93% (ExecutionAC) and 97.83% (GoldTrend) (FETCHED: out/wave_alpha/A2.json). Raising the cost lowers the net and worsens the information ratio together, at every level (FETCHED: out/wave_alpha/A2.json).

**F3. A look-ahead-controlled macro methodology.** ALFRED vintages of the signal's own input, `T10Y2Y`, differ from the final series in 0 of 10,892 observations at the 2020-01-01 vintage and 0 of 12,143 at the 2025-01-01 vintage (FETCHED: out/wave_alpha/data/alfred_vintage_evidence.json). A threshold shift of plus or minus 2 bps moves at most 0.63% of regime days (FETCHED: out/wave_alpha/A1.json). The residual limit is stated: ALFRED archives no `T10Y2Y` vintage before roughly 2019, so the equality is verified for 2020-2026 and inferred for 1976-2019 (FETCHED: out/wave_alpha/A1.json). The result is admissible and fails on its own merits rather than on contamination.

## The deep insights, each with its number

1. **A bot that never trades is an execution bug, not a strategy that found no setup.** 963,809 refusals at retcode 10030 in one pass, and an A/B where the unfixed build filled 0 trades and the fixed build filled 694 (FETCHED: out/wave_polish/H1.json, out/wave_polish/H4.json).

2. **A fleet can hide an execution bug for years when the default test symbol advertises the filling mode it wrongly assumes.** EURUSD advertises FOK, so the zero-valued default was accepted there; nine EAs carried `type_filling` 0 times before the fix, and the defect stayed latent until a symbol that does not offer FOK was used (FETCHED: out/wave_polish/H4.json).

3. **Testing a strategy on the wrong instrument is indistinguishable from testing a broken one.** 28 years of 0 trades on EURUSD was a 5,867-bps quoted spread and 0 touches over 364,214 ticks; the same EA filled 529 trades on the scale its ladder is calibrated to (FETCHED: out/wave_polish/H1.json).

4. **A cost assumption 4.44x too kind is enough to make an entire fleet look like a coin flip instead of a loss.** The swept cost was 5.0 bps against a measured mean of 22.185 bps, a ratio of 4.437 (FETCHED: out/wave_alpha/A2.json).

5. **The information ratio is the metric that catches a fake improvement.** At every cost level the net falls and the information ratio falls with it; for Apex_ExecutionAC the information ratio against buy-and-hold goes from -1.186 at 5 bps to -1.406 at 22.185 bps (FETCHED: out/wave_alpha/A2.json).

6. **A signal that worked for 28 years and stopped is not a bug, it is alpha decay, and only a held-out split can show it.** The yield-curve regime went from +0.167 on DEV to -0.354 on TEST, and the full-window figure is -0.012 (FETCHED: out/wave_alpha/A1.json).

7. **A strategy whose own Sharpe is good can still be worthless if it does not beat holding.** On TEST the net was 6.883 against buy-and-hold at 11.580, a gap of -469.7 pp, with a strategy Sharpe of 0.569 and 93.3% of CPCV paths positive: the paths describe the strategy's own Sharpe, not the market it failed to beat (FETCHED: out/wave_alpha/A1.json).

8. **Vision can hallucinate content that is not in the pixels.** On a pre-fix Panel_News capture, vision reported a full set of rows with values while the panel held about 30 value-tone pixels and no row text at all (FETCHED: out/wave_polish/H2.json).

9. **A guard that has never failed is not a guard.** The render guard was broken on purpose (Panel_News's unused slots set back to the empty string), re-rendered through MT5, and watched to fail (1 failed, 4 passed); the source was then restored byte-for-byte with the same sha256 (858ecdeb3028df82b8ed1c16d721f51202282de54ccce4789dd415a331b13f17) and the guard watched to pass (5 passed) (FETCHED: out/wave_polish/H6.json).

10. **A generator that silently deletes what it does not recognise will undo a wave's work, and it did, three times.** One rebuild wiped 15 logo PNGs from unit S6, five screenshots from unit T1 and five QUICKSTART.txt from unit T2; the fix removes the deletion for every file type, not just one (FETCHED: out/wave_ship/T3.json).

11. **A missing year is MISSING, never a loss, and an unmeasurable value is None, never 0.00.** Apex_GoldTrend serves 23 years because 1999-2003 are MISSING (FETCHED: out/wave_alpha/A2.json); Apex_QuoteLadder opened 0 trades in every measured year, so its net is None and an empty book is not a P&L of zero (FETCHED: out/wave_alpha/A2.json, out/wave_polish/H1.json).

12. **A green bar that depends on which interpreter you invoke is not a green bar.** `/usr/bin/python3` is 3.9.6 and crashed at pytest startup under the exported PYTHONPATH, while the repo venv python is 3.12.14 with pytest 9.1.1 (FETCHED: out/wave_ttv/R1.json); the canonical gate now pins both, running `env -u PYTHONPATH /usr/bin/python3 -m pytest` (FETCHED: out/wave_ttv/R2.json).

13. **A defect reported from a transcript is measured on the transcript.** Vision read a panel header as "mq15-bots panel" while the source says "mql5-bots panel" (FETCHED: out/wave_ship/T1.json, out/wave_polish/H2.json), and a vision pass read a different hex string from the enforcement record while the computed sha256 is the authority (FETCHED: docs/RUNTIME_EVIDENCE.md). The brief states that four such phantom defects were filed and refuted; only two are carried by a record I could fetch (UNVERIFIED).

## What ships, and what does not

What ships is the governance layer: four panels (Panel_Risk, Panel_Journal, Panel_News and the Panel_Core shell) that compile clean and render read-only, with no order path (FETCHED: docs/WITHHELD_AND_WHY.md). What is withheld is the signals: 14 bots, the 6 FX EAs and the 8 DCC phase signals, every one a measured loser (FETCHED: out/wave_verify30/Z2.json). The panels carry no performance claim, no customer, no testimonial, no revenue, no assets-under-management figure and no latency figure, because none of those exist (FETCHED: docs/WITHHELD_AND_WHY.md).

Two rules run through all of this. A value that was not measured is `None`, which is NOT MEASURED, never a zero. A year with no report is MISSING, never a loss. The QuoteLadder's empty book on EURUSD is the worked example of both: it stays NOT MEASURED rather than becoming a 0.00% performance.

## Sources

Record files and commands cited above, by key:

- `out/wave_alpha/A1.json` (F1, F3, insights 6, 7)
- `out/wave_alpha/A2.json` (F2, insights 4, 5, 11)
- `out/wave_alpha/data/alfred_vintage_evidence.json` (F3)
- `out/wave_polish/H1.json` (defects 1, 2; insights 1, 3, 11)
- `out/wave_polish/H2.json` (defects 2, 3; insights 8, 13)
- `out/wave_polish/H4.json` (defect 1; insights 1, 2)
- `out/wave_polish/H6.json` (defect 3; insight 9)
- `out/wave_ship/T1.json` (insight 13)
- `out/wave_ship/T3.json` (insight 10)
- `out/wave_ttv/R1.json`, `out/wave_ttv/R2.json` (insight 12)
- `out/wave_verify30/Z2.json` (the 14 withheld bots)
- `docs/FEED_MODEL_CORRECTION.md`, `tests/test_feed_model_fact.py` (defect 4)
- `docs/RUNTIME_EVIDENCE.md` (insight 13)
- `docs/WITHHELD_AND_WHY.md` (what ships and what is withheld)
- Gate command: `env -u PYTHONPATH /usr/bin/python3 -m pytest` (see out/wave_demo_final/D1.json for the run)
