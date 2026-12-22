# 1-minute-OHLC verdicts — Wave 1 & 2 ports (6 bots, none passes the gate)

> **Feed correction.** This file's NAME is historical. Every backtest here is MT5 `Model=1` — **1 minute OHLC**, not real ticks. See `docs/FEED_MODEL_CORRECTION.md`.


All numbers are read from MetaQuotes tester `.htm` reports on this host. EURUSD/GBPJPY/
XAUUSD 1-minute-OHLC bars, **leverage 1:1**, deposit 10,000 USD, `Optimization=0` (no parameter search
was run). Reproduce with `tools/report_grid.py`.

**Headline: 6 bots now have 1-minute-OHLC verdicts, and none satisfies the acceptance gate.** The
fleet's failure mode has changed shape and got worse: Wave 1 (`FadeExtreme`) was *diversified and
losing*; Wave 2 is *profitable-sometimes and 100% concentrated*.

## Wave 2 results

### Apex_GoldTrend — XAUUSD H4 (spec instrument AND timeframe)

| Year | Trades | Net | PF | Conc | MaxDD |
|---|---:|---:|---:|---:|---:|
| 2020 | 17 | +946.23 | 2.73 | 100% | 5.46% |
| 2021 | 7 | −254.33 | 0.32 | 100% | 3.74% |
| 2022 | 65 | −1,792.94 | 0.00 | — | **17.93%** |
| 2023 | 7 | +312.53 | 1.71 | 100% | 4.42% |
| 2024 | 46 | +1,624.87 | 3.90 | 100% | 5.61% |

**Σ +836.36 · 3/5 positive · 2019 produced NO report** (history did not extend to 2019).
Gate 1 **FAIL** (needs 4/6) · Gate 3 **FAIL** (100%).

### Apex_VolExpansion — GBPJPY H1 (spec instrument)

| Year | Trades | Net | PF | Conc | MaxDD |
|---|---:|---:|---:|---:|---:|
| 2019 | 11 | +473.73 | 2.63 | 100% | 2.91% |
| 2020 | 52 | −1,432.69 | 0.00 | — | 14.33% |
| 2021 | 1 | +592.93 | 0.00 | 100% | 0.00% |
| 2022 | 25 | −671.50 | 0.13 | 100% | 7.73% |
| 2023 | 6 | +793.55 | 4.08 | 100% | 2.58% |
| 2024 | 12 | +316.77 | 2.24 | 100% | 2.55% |

**Σ +72.79 · 4/6 positive** — the only Gate 1 pass in the fleet. But **+72.79 on 10,000 over six
years is +0.73% total (~0.12%/yr)**, i.e. indistinguishable from zero, and 2021 was **one trade**.
Gate 1 **PASS** · Gate 3 **FAIL** (100%).

### Apex_SessionBreak — EURUSD H1 (**spec says M15 — UNAVAILABLE, this is a deviation**)

| Year | Trades | Net | PF | Conc | MaxDD |
|---|---:|---:|---:|---:|---:|
| 2019 | 2 | −136.54 | 0.00 | — | 1.37% |
| 2020 | 2 | +860.37 | 54.24 | 100% | 0.16% |
| 2021 | 2 | +633.92 | 43.92 | 100% | 0.15% |
| 2022 | 10 | −628.32 | 0.00 | — | 6.28% |
| 2023 | 3 | +333.59 | 8.43 | 100% | 0.45% |
| 2024 | 2 | −487.50 | 0.00 | — | 4.88% |

**Σ +575.52 · 3/6 positive · 1–3 trades per year.** A year with **two** trades is not a strategy;
it is two events. Gate 1 **FAIL** · Gate 3 **FAIL** (100%). The spec timeframe (M15) could not be
exercised on this host — this is **NOT** the designed experiment and must not be reported as one.

## The mechanism: the wins are SINGLE TRADES (verified, not inferred)

Read from each report's own counters:

| EA | Year | Trades | Winners | Gross profit | Largest winner |
|---|---|---:|---:|---:|---:|
| GoldTrend | 2020 | 17 | **1** (5.88%) | 1,492.09 | 1,492.09 |
| GoldTrend | 2024 | 46 | **1** (2.17%) | 2,185.65 | 2,185.65 |
| VolExpansion | 2023 | 6 | **1** (16.67%) | 1,051.17 | 1,051.17 |
| VolExpansion | 2024 | 12 | **1** (8.33%) | 571.41 | 571.41 |
| SessionBreak | 2020 | 2 | **1** (50.00%) | 876.53 | 876.53 |
| SessionBreak | 2021 | 2 | **1** (50.00%) | 648.69 | 648.69 |
| SessionBreak | 2023 | 3 | **1** (33.33%) | 378.47 | 378.47 |

In **every** profitable year, **exactly one trade produced 100% of gross profit**. GoldTrend 2024
made 46 trades with a **2.17% hit rate** and was profitable only because one trade covered the
other 45. A profit-factor of 3.90 built on one trade is a lottery ticket with good presentation.

This is precisely the statistic `harness/evaluate.py` `concentration` was added to catch, and it
is catching a real, repeated pattern — the fix was justified by exactly this failure.

## Fleet-wide verdict (all six)

| Bot | Instrument | Σ net | Positive | Gate 1 | Gate 3 | Concentration |
|---|---|---:|---:|---|---|---|
| FadeExtreme | EURUSD H1 | −1,236.28 | 1/6 | FAIL | **PASS** | 3–5% |
| GoldTrend | XAUUSD H4 | +836.36 | 3/5 | FAIL | FAIL | 100% |
| VolExpansion | GBPJPY H1 | +72.79 | 4/6 | PASS | FAIL | 100% |
| SessionBreak | EURUSD H1* | +575.52 | 3/6 | FAIL | FAIL | 100% |

**Not one passes both gates.** Wave 1 failed on *expectancy*; Wave 2 fails on *concentration*.
The two failure modes are complementary, which is the strongest argument yet that Gate 3 belongs
in the acceptance criteria rather than being treated as a nice-to-have.

## What this does NOT claim

- **No parameter search was run** (`Optimization=0`). These are single pre-registered
 configurations, not searched optima.
- **SessionBreak is not the designed experiment** — its spec timeframe (M15) is unavailable here;
 the row above is EURUSD H1 and is labelled a deviation.
- **GoldTrend's 2019 produced no report** — its history did not reach 2019; the table is 5 years,
 so the ≥4/6 gate cannot even be evaluated on the intended window.
- **1:1 leverage, 10,000 USD, 1-min OHLC model.** No live trading, no live data, no latency claim.
- **A positive cumulative net is not an edge.** Three of these are positive and all three are
 single-trade artefacts; the concentration column is the finding, not the P&L.

## Consequence for the programme

Six of the eight spec bots are now measured, and the honest state is that **none is shippable**.
The next step is not to tune these on the same six years — that is the overfitting defect the
programme exists to avoid. It is to re-specify against the measured mechanism:

1. **Hit rate is the binding constraint**, not sizing or risk. Every bot here has a near-zero win
 rate and survives on one outlier; a strategy needs a repeatable edge, not a tail event.
2. **Gate 3 must be evaluated per YEAR, not per run** — an annual 100% concentration is invisible
 in a six-year aggregate and is exactly what the incumbents' marketing hides.
3. **Pre-register the re-spec, then validate out-of-sample** on instruments and years held back.


## Report encoding — measured, and restored

MT5 Strategy Tester `.htm` reports are **UTF-16LE** (BOM `\xff\xfe`). A byte-oriented parse, or a
plain `grep` over them, finds nothing at all — the text must be decoded as UTF-16 first. This was
measured when the first parse of the multi-year grid returned empty and the cause turned out to be
the encoding, not missing data.

**Restored note.** A later bulk edit removed the encoding token from the docs in this repository.
The fact itself was never lost — it is enforced in code (`tools/report_grid.py`,
`tools/mql5_concentration_fix.py` both decode UTF-16) — but the documentation lost it, so it is
stated again here.
