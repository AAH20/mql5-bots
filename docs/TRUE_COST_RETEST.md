# A2 — the 6 FX bots at TRUE cost

**Unit A2, WAVE_ALPHA.** The measured fact this unit exists for: every fleet backtest was swept at a
**flat 5 bps** cost, while the programme's measured cost model returns a **mean of 22.185 bps** of
traded notional per position change — **4.44× optimistic**. Nobody had asked which of the 6 FX bots,
if any, survives at the true cost. This unit asks that question over the **full served horizon**.

This is **not a new strategy** and it **tunes nothing**. It is the same strategies asked a harder
question. No bot's logic was modified, and no re-spec is run or proposed.

Machine-readable record: `out/wave_alpha/A2.json`. Reproduction: `python tools/true_cost_retest.py`.

---

## 1. The model (every number below is arithmetic on this)

- **Gross book.** The bot's measured net over the full served horizon, read from
  `out/wave_30y/Y1.json` — the per-year Strategy Tester reports (Model=1, 1-minute OHLC, deposit
  10 000 USD, leverage 1:1). These nets already carry the broker's modelled spread in every fill;
  the bps overlay below is an **additional stress**, applied exactly as the wave convention requires
  and exactly as the sibling FX respec units document (`respec/g1_fade_extreme.py`). It is never a
  claim that the tester charged nothing.
- **Cost overlay.** `cost(c) = turnover_notional × (c / 10 000)`, and a round trip is **two**
  position changes, so a round trip charges `2 × c` bps. Charged per year on that year's own trades.
- **Turnover notional.** `median_trade_notional(bot)` is **measured** from the bot's archived 6-year
  Strategy Tester grid (the entry deal's `lots × contract_size × price`), then scaled by the full
  horizon's trade count. This is the one input the aggregate Y1 record does not carry; it is
  measured, not assumed. (GBPJPY's notional is converted to USD at the measured median GBPUSD
  1.2757.)
- **Information ratio.** Annual returns on the 10 000 USD deposit, aligned to the **buy-and-hold of
  the bot's own symbol** on the SAME date axis and SAME window, from the terminal's own `.hcc`
  history. `IR_own` = mean/sd of the bot's annual returns; `IR_vs_bh` = mean/sd of the **active**
  returns (bot minus buy-and-hold). Both are **annual-frequency** ratios (Y1 records annually); they
  are reported as such, never annualised to a monthly convention they were not measured at.
- **Required turnover.** The gross edge per round trip in bps of notional is
  `gross / turnover_notional × 10 000`. It survives cost `c` iff that edge ≥ `2 × c`. The maximum
  affordable round-trip **count** is `N*(c) = gross / (2 × c / 10 000 × median_notional)`. When the
  gross is not positive, `N* ≤ 0` — **no viable turnover exists** — and that is reported as a result,
  not a number.

**`None` means NOT MEASURED, never 0.** `Apex_QuoteLadder` opened **0 trades in all 28 measured
years**: its net is `None` (an EMPTY BOOK is not a P&L of zero) and every costed figure for it is
`None`. `Apex_GoldTrend`'s 1999–2003 are **MISSING** (gold history begins 2004), excluded, never
read as flat years.

---

## 2. The table (cost overlay applied to the raw tester net)

| Bot | Symbol | TF | Years | Gross USD | Trades | **Net @5 bps** | **Net @22.185 bps** | IR_own @5 | IR_own @22.185 | IR vs B&H @5 | IR vs B&H @22.185 |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Apex_FadeExtreme | EURUSD | H1 | 28 | −14,235.04 | 11,721 | −106,439.46 | **−423,346.05** | −4.82 | −6.80 | −2.77 | −6.18 |
| Apex_GoldTrend | XAUUSD | H4 | 23 | +2,011.35 | 2,767 | −18,849.27 | **−90,547.22** | −1.08 | −5.25 | −1.47 | −2.96 |
| Apex_VolExpansion | GBPJPY | H1 | 28 | +1,418.37 | 433 | −1,895.90 | **−13,287.04** | −0.06 | −0.34 | −0.10 | −0.29 |
| Apex_SessionBreak | EURUSD | H1 | 28 | −6,204.83 | 5,922 | −53,638.98 | **−216,670.17** | −7.26 | −13.92 | −1.96 | −7.65 |
| Apex_ExecutionAC | EURUSD | H1 | 28 | +1,459.98 | 3,386 | −6,617.66 | **−34,380.52** | −0.22 | −0.72 | −1.19 | −1.41 |
| Apex_QuoteLadder | EURUSD | H1 | 28 | NOT MEASURED | 0 | NOT MEASURED | **NOT MEASURED** | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED |

**IR beside the net at every level.** Cost only ever reduces the net, and at every level here it
also **worsens** the information ratio — no bot's net rises while its IR falls. The gate's rule is
therefore not even reached: nothing improved.

**Buy-and-hold over the same window:** EURUSD **−4.61%** (1999–2026), GBPJPY **+12.98%**,
XAUUSD **+291.06%** (2004–2026). Four of the five costed bots were *already* behind their own
buy-and-hold at zero cost (only ExecutionAC was ahead, IR +0.19); the overlay turns all five
negative in absolute terms.

---

## 3. The required turnover — the useful output

`REQ_RT` = the **maximum affordable round-trip count** at the measured cost. `CUT` = the reduction
from the bot's actual count that would be required to reach it.

| Bot | Trades (actual) | Gross edge bps/round-trip | REQ_RT @5 bps | CUT @5 bps | **REQ_RT @22.185** | **CUT @22.185** | Viable? |
|---|---:|---:|---:|---:|---:|---:|:--:|
| Apex_FadeExtreme | 11,721 | **−1.54** | none | none | **none** | **none** | **NO** |
| Apex_GoldTrend | 2,767 | +0.96 | 266.79 | 90.36% | **60.13** | **97.83%** | **NO** |
| Apex_VolExpansion | 433 | +4.28 | 185.31 | 57.20% | **41.76** | **90.35%** | **NO** |
| Apex_SessionBreak | 5,922 | **−1.31** | none | none | **none** | **none** | **NO** |
| Apex_ExecutionAC | 3,386 | +1.81 | 612.00 | 81.93% | **137.93** | **95.93%** | **NO** |
| Apex_QuoteLadder | 0 | NOT MEASURED | NOT MEASURED | NOT MEASURED | **NOT MEASURED** | **NOT MEASURED** | **NO** |

Reading the table:

- **FadeExtreme and SessionBreak have a NEGATIVE gross edge per round trip (−1.54 and −1.31 bps).**
  No turnover, however small, makes them viable — `N*` is undefined. They lose money *before* the
  overlay, so there is no viable turnover to reach. That is the strongest form of the answer.
- **GoldTrend, VolExpansion and ExecutionAC have a small positive edge per round trip** (+0.96,
  +4.28, +1.81 bps) — but the measured cost charges **44.37 bps** per round trip. They would have to
  cut their round-trip counts by **97.8%, 90.4% and 95.9%** respectively (to 60, 42 and 138 round
  trips over 23–28 years, i.e. ~1–6 trades a year) just to break even. A bot that trades that little
  is not the bot that was backtested, and the reduction itself is a re-spec — which would have to be
  **pre-registered through `harness/fix_contract.py` before it is run**. None is proposed here.
- **QuoteLadder** has no book to cost. NOT MEASURED, not zero.

The gross edges are so far below 44.37 bps that the exact turnover notional convention does not
change the sign: even a **ten-fold** smaller notional per trade would leave every costed net
negative.

---

## 4. Cost basis — reported both ways, same verdict

The programme's cost basis for the FX fleet is ambiguous in one place: the recorded fleet nets may
*already be* the 5 bps result, or they may be the raw tester net (broker spread only). Both are
reported so neither is hidden.

- **Reading B (above):** the 5 bps and 22.185 bps overlays are applied to the raw tester net.
- **Reading A:** the recorded Y1 net **is** the 5 bps result, so the re-test charges only the
  **marginal 17.185 bps**.

| Bot | Net @22.185 (reading A) | IR vs B&H @22.185 (A) | REQ_RT @22.185 (A) | Viable? |
|---|---:|---:|---:|:--:|
| Apex_FadeExtreme | −331,141.63 | −5.76 | none | NO |
| Apex_GoldTrend | −69,686.60 | −2.58 | 77.62 | NO |
| Apex_VolExpansion | −9,972.77 | −0.24 | 53.92 | NO |
| Apex_SessionBreak | −169,236.02 | −6.20 | none | NO |
| Apex_ExecutionAC | −26,302.87 | −1.40 | 178.06 | NO |
| Apex_QuoteLadder | NOT MEASURED | NOT MEASURED | NOT MEASURED | NO |

**The verdict is identical under both bases.** No bot's costed net is positive and no bot's IR
against buy-and-hold is positive at the measured cost.

---

## 5. Verdict

**NONE of the 6 FX bots survives at the measured 22.185 bps cost.**

- Every costed net is negative at the measured cost, under both cost bases.
- Every bot's information ratio against buy-and-hold is negative at the measured cost.
- Two bots (FadeExtreme, SessionBreak) lose money before the overlay at all, so **no viable turnover
  exists** for them.
- The three that carry a small positive gross edge would need a **90–98% turnover cut** to break
  even — a change to the bot, not a measurement of it.

This is a **complete result**, and the brief's expected one. The withheld verdict is **not touched**:
no bot genuinely passes the gate, so nothing is promoted.

---

## 6. What this does and does not say

- **Does:** put every one of the 6 FX bots on its full served horizon and score it at the measured
  cost against the 5 bps convention — net, information ratio against buy-and-hold, and the turnover
  each would need to survive.
- **Does not:** re-tune, re-spec, or modify any bot's logic. This unit **measures**. A re-spec is
  admissible only if pre-registered through `harness/fix_contract.py` before it is run; none is run
  or proposed.
- **Does not:** claim any horizon is virgin. 2019–2024 were read by earlier waves; 1999–2018 and
  2025–2026 are the newly measured span from `out/wave_30y/Y1.json`.
- **One modelling input is measured, not assumed:** the median per-trade notional, from the archived
  6-year grid. Its sensitivity is stated in §3 — the sign does not move.

**Evidence boundary.** RUN: the `out/wave_30y/Y1.json` read, the archived-report entry-deal parse,
the `.hcc` history decode and the buy-and-hold construction, and the cost/IR/turnover arithmetic.
READ, NOT RE-RUN: the Strategy Tester reports and the terminal history. No EA was run, no MQL5 was
compiled, no bot's logic was changed.
