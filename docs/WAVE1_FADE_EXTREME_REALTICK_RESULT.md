# Wave 1 — Apex_FadeExtreme: 1-minute-OHLC verdict

> **Feed correction.** This file's NAME is historical. Every backtest here is MT5 `Model=1` — **1 minute OHLC**, not real ticks. See `docs/FEED_MODEL_CORRECTION.md`.


**Status: REFUTED as a shippable strategy. Meets Gate 3. Fails Gate 1 and net-of-costs.**

This is the 1-minute-OHLC result for the first of the 8 spec bots (`docs/EIGHT_BOT_SPEC.md`), run on
the MetaQuotes-Demo tester under Wine on this host.

## Provenance (everything needed to reproduce)

| Item | Value |
|---|---|
| Source | `mql5/Apex_FadeExtreme.mq5` (13,264 B, 7 `INVARIANT:` markers, conformance gate `0 errors`) |
| Binary | `mql5/Apex_FadeExtreme.ex5`, 14,168 B, **SHA-256 `8e2cfc796d15f0a39d9da8f0a16b2462948b3e6fadeb80a2040c2e794d8f47c6`** |
| Compile | `Result: 0 errors, 0 warnings, 1449 ms, cpu='X64 Regular'` (MetaEditor under Wine) |
| Deployed | `MQL5/Experts/Advisors/AAH20/Apex_FadeExtreme.ex5` (SHA-256 identical to the build above) |
| Instrument | EURUSD |
| Period | H1 (`Period=16385`) |
| Model | 1-min OHLC (`Model=1`) — `bases/Default/ticks/` is empty, so every-tick is unavailable |
| Range | 2019-01-01 → 2024-12-31, one pass per calendar year |
| Deposit / Currency | 10,000 USD |
| **Leverage** | **1:1** (deliberate — no leverage, so the result is not flattered) |
| Optimization | 0 (no parameter search was run) |
| Runner | `~/knowledge/mt5-install/run_one_grid.sh Apex_FadeExtreme multi_year_fade` |

The runner's own console parser and an independent parser in this analysis produce the
same numbers — the table below is read from the six `.htm` reports, not from the runner's stdout.

## The 6-year grid

| Year | Trades | Net (USD) | Profit Factor | Sharpe | Max DD | Concentration |
|---|---:|---:|---:|---:|---:|---:|
| 2019 | 1,096 | **−297.59** | 0.86 | −1.68 | 5.07% | 3% |
| 2020 | 705 | **−678.19** | 0.77 | −2.59 | 8.69% | 5% |
| 2021 | 1,164 | **−171.47** | 0.93 | −0.81 | 3.72% | 3% |
| 2022 | 885 | **−323.85** | 0.92 | −0.90 | 5.95% | 4% |
| 2023 | 944 | **−93.83** | 0.97 | −0.33 | 5.35% | 3% |
| 2024 | 1,033 | **+328.65** | 1.14 | — | — | 3% |
| **Σ** | **5,827** | **−1,236.28** | — | — | — | — |

**Positive years: 1 of 6.** *Concentration* = largest single profit trade ÷ gross profit.

## Gate verdicts (`docs/EIGHT_BOT_SPEC.md`)

| Gate | Requirement | Result |
|---|---|---|
| 1 | ≥ 4 of 6 years positive | **FAIL** — 1 of 6 (2024 only) |
| 2 | ≥ 2 instruments | **NOT TESTED** — EURUSD only |
| 3 | Largest single trade < 30% of gross profit | **PASS** — 3–5% every year |
| 4 | Positive net of costs | **FAIL** — −1,236.28 USD |
| — | Walk-forward, pre-registration | not run |

## Why it loses — the mechanism, measured

Decomposing each year into average win, average loss and the hit rate they require:

| Year | Win rate | Avg win | Avg loss | Reward:Risk | Break-even hit rate | Gap (pp) |
|---|---:|---:|---:|---:|---:|---:|
| 2019 | 18.43% | 9.14 | 2.40 | 3.81 | 20.78% | **−2.35** |
| 2020 | 20.99% | 15.53 | 5.34 | 2.91 | 25.60% | **−4.61** |
| 2021 | 20.70% | 9.33 | 2.62 | 3.56 | 21.94% | **−1.24** |
| 2022 | 19.89% | 20.85 | 5.63 | 3.70 | 21.27% | **−1.38** |
| 2023 | 20.66% | 16.18 | 4.34 | 3.73 | 21.14% | **−0.48** |
| 2024 | 21.01% | 12.47 | 2.91 | 4.28 | 18.94% | **+2.07** |

Break-even hit rate = `1 / (1 + R:R)`.

**The strategy is not broken; it is marginally below break-even.** Five of six years sit within
~0.5–4.6 percentage points of the hit rate their own reward:risk demands, and 2024 clears it by
2.07 pp — which is why 2024, and only 2024, is profitable. There is no cliff, no blown account,
and no dependence on one trade: the risk chassis is doing exactly what it claims.

- **Risk containment works.** Max drawdown 3.7–8.7% against an `InpMaxDrawdown` cap of 20%; every
 entry carries a stop (`INVARIANT: stop-always`); no martingale or averaging-down.
- **Diversification works.** Concentration 3–5% — the largest single winner is a rounding error
 against gross profit in every year. This is the opposite of the incumbent pattern the audit
 found (100% of gross profit from one trade).
- **The signal has no edge.** `InpExitAtMean=true` takes profit at the rolling mean (small) while
 the stop sits `1.5 × ATR` away (larger). A ~20% hit rate demands R:R ≥ 4 to break even; the
 realised R:R is 2.9–4.3, so the book loses by a hair.

## Fixture vs. reality — a calibration point

| | Synthetic fixture (`chop`/`trend`/`shock`/`mixed`, seeds 1–6) | 1-minute-OHLC bars, 6 years |
|---|---|---|
| Positive periods | 0 of 6 | 1 of 6 |
| Sum of returns | −0.1073 | −1,236.28 USD |
| Concentration | 17–36% | **3–5%** |

The fixture **called the sign correctly** (a loss) and **overstated concentration** — 1-minute-OHLC bars
are *more* diversified than the generator predicted. The fixture is therefore conservative in the
direction that matters for Gate 3, and its refutation of the fade was right on real data.

## What this does NOT claim

- **No parameter search was run** (`Optimization=0`). This is a single pre-registered
 configuration, not a searched optimum.
- **One instrument.** Nothing here transfers to GBPJPY, XAUUSD or AUDJPY, which is why Gate 2 is
 marked NOT TESTED rather than passed or failed.
- **1:1 leverage, 10,000 USD, 1-min OHLC model.** No live trading, no live market data, no
 latency measurement. Nothing here is a claim about production performance.
- **The 2019–2023 rows were first produced by the pre-fix binary and reproduced exactly by the
 shipped binary** — an independent check that the added `retcode` verification in `SendEntry`
 and the guard clauses are behaviour-preserving on this data.

## Closure path (pre-registered, NOT a sweep on this data)

The mechanism says the lever is *selection*, not sizing or risk: the fade needs a hit rate ~1–2 pp
better than it currently achieves, or a wider reward:risk. Tuning σ / lookback / ATR-mult against
these same six years would be overfitting — the exact defect this programme exists to avoid.

The honest next step is a re-specification tested out-of-sample:

1. **Raise the entry bar** — require the extreme *and* a contraction condition (a volatility or
 range squeeze) so entries are selected for reversion probability, not mere distance from the
 mean. Pre-register the condition before any run.
2. **Decouple the exit from the mean** — the mean target caps the win; test a volatility-scaled
 target instead, and pre-register the ratio.
3. **Validate on held-out instruments and years** (Gate 2), and only then consider the multi-year
 grid again.

The mean-reversion hypothesis is **not** promoted. It is recorded as a measured loss with a
precise, falsifiable diagnosis — which is the deliverable that makes the next attempt evidence
rather than a guess.


## Report encoding — measured, and restored

MT5 Strategy Tester `.htm` reports are **UTF-16LE** (BOM `\xff\xfe`). A byte-oriented parse, or a
plain `grep` over them, finds nothing at all — the text must be decoded as UTF-16 first. This was
measured when the first parse of the multi-year grid returned empty and the cause turned out to be
the encoding, not missing data.

**Restored note.** A later bulk edit removed the encoding token from the docs in this repository.
The fact itself was never lost — it is enforced in code (`tools/report_grid.py`,
`tools/mql5_concentration_fix.py` both decode UTF-16) — but the documentation lost it, so it is
stated again here.
