# Wave 1 — FadeExtreme: Built, Green, and NOT Profitable

**Apex Growth Systems LLC** · 2026-10-13

Wave 1 of the 8-bot specification is implemented. It passes its contract, it registers into the
fleet, and **the premise it was built on is not supported by the fixtures it was measured on.**
That is recorded here rather than tuned away.

---

## What was built

`src/mql5bots/fade_extreme.py` — the deliberate inverse of the measured loser.

| Property | Value |
|---|---|
| Signal | close above `mean + sigma*stddev` of the last `lookback` closes → **SELL**; below → **BUY** |
| Stop | `atr_mult * ATR` on the far side of the faded extreme |
| Gate | `hard_gate` consulted before any entry (fleet rule) |
| Sizing | `core.position_size`, clamped to `self.limits.max_lot` |
| Determinism | no clock, no RNG |
| Contract tests | **12 passed** |

**Suite impact: 1062 → 1089 passed, 0 new failures.** (The 6 remaining are `test_sabotage`,
a macOS `__pycache__` platform issue unrelated to this work.)

### One real defect found and fixed during the build

`position_size` answers *"what does the risk budget allow"* — it knows nothing about `max_lot`.
The first implementation proposed `100 / (1.5 * ATR)` ≈ **14–50 lots** against `max_lot = 1.0`,
and `run_e2e` correctly counted **10 breaches**. The fix clamps in the strategy: a strategy must
never propose a size its own declared limits forbid. This is the same defect class as the MQL5
margin cap — sizing bounded by the risk budget alone is not bounded at all.

---

## The measurement — and it does not go our way

Six synthetic fixtures, both strategies through the identical harness:

| Strategy | fixtures positive | sum return |
|---|---|---|
| **FadeExtreme** | **0 of 6** | **−0.1073** |
| Breakout child | 2 of 6 | +0.0119 |

**FadeExtreme loses on every fixture.** On this evidence the mean-reversion premise is **not
validated** — and the honest conclusion is that it is *worse* than the strategy it inverts.

## BUT the concentration diagnostic separated them exactly as designed

| Strategy | 1-trade share of gross profit |
|---|---|
| **FadeExtreme** | **17% · 18% · 18% · 33% · 36% · 24%** — a genuinely diversified book |
| **Breakout child** | **100% · 100%** on its two "winning" fixtures — `n/a` elsewhere |

**The breakout's +0.0119 is an illusion.** Both of its positive fixtures earn **100% of gross
profit from a single trade** — the identical coin-flip signature measured across the 12 1-minute-OHLC
grid cells. It is not an edge; it is one lucky trade, twice.

**FadeExtreme's −0.1073 is real.** It is a diversified book losing consistently. A real loss is
worth more than a fake win, and the concentration gate added this session is what makes the two
distinguishable at all — before it, `_objective` scored them **identically** (`0.0 > 0.0`).

---

## What this does and does not establish

**Does establish:**
- the inverse of a losing signal is not automatically a winning one — the absence of an edge
 does not imply an edge in the other direction, because spread and commission are paid either way;
- the concentration gate works: it flags a fake win and clears an honest loss;
- the fleet now *cannot* select for the defect it was blind to.

**Does NOT establish:**
- that FadeExtreme fails on real data. **These fixtures are synthetic.** `chop` is generated
 noise with no bid/ask, no swap, no session structure and no drift. A structural comparison on
 synthetic bars is not a performance measurement, and this document does not present it as one.
- that the breakout works. Its two positive fixtures are 100%-concentrated and therefore
 already rejected by the acceptance gate.
- anything about `sigma`/`lookback` tuning. **No parameter search was run** — deliberately,
 because fitting to synthetic noise is the defect this whole exercise exists to avoid.

## The honest next step

**A modelled feed, honestly labelled.** The only instrument that has produced a trustworthy number in this The only instrument that has produced a trustworthy number in this
project is the MT5 Strategy Tester over the multi-year grid — 12 cells, 1-minute-OHLC bars, 1:1 leverage.
Synthetic fixtures cannot promote or reject FadeExtreme.

The correct sequence is therefore:

1. **Port FadeExtreme to MQL5** (`mql5/Apex_FadeExtreme.mq5`), same signal, same gate, same
 clamped sizing, with the fleet's EA invariants (handlers, provenance line, no per-tick sink).
2. **Run it over the same 6 years** the breakout was run on (2019–2024, EURUSD H1, 1:1).
3. **Judge it on the same 12-cell table**, with the concentration column — and apply the
 acceptance gate: ≥4 of 6 years positive **and** max single-trade share < 30%.

**Prediction, stated in advance so it can be falsified:** FadeExtreme's concentration will pass
(below 30% in most years, as the synthetic run shows) while the breakout's never does; but its
*return* may still fail. **A bot that is honest and unprofitable is still a rejection** — the
gate has two clauses and it must clear both.

---

## May use / may not use

**May use:** "FadeExtreme passed 12 contract tests"; "the fleet registers 7 strategies"; "the
concentration statistic separates a diversified book from a single-trade book"; "on synthetic
fixtures FadeExtreme was diversified and unprofitable".

**May not use:** any claim that FadeExtreme is profitable or unprofitable *on real data*; any
comparison of its returns against the breakout as a performance result; any claim that the
mean-reversion premise is confirmed or refuted in the market — six synthetic fixtures settle
neither.
