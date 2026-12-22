# WAVE_PARAMS — the exact parameters each book would have needed

**Generated:** 2026-10-21 · **Repo:** `/Users/ahmedhassan/knowledge/mql5-bots`
**Records:** `out/wave_params/{R1_required,R2_ceiling,R3_dcc_required}.json`
**Tools:** `tools/{required_parameters,param_ceiling,required_dcc}.py`

The question was: *find the exact needed parameters that turn all of them into real evolving
alphas.* This document states those parameters exactly — as arithmetic on measurements already
taken — and then states which of them exist.

---

## CORRECTION — the fleet's "best edge" was a year-end mark

Filed later on 2026-10-21, after a deal-level audit of all 168 per-year tester reports
(`out/wave_params/R4_boundary_marks.json`). **Two corrections, both to figures stated below.**

**1. `Apex_VolExpansion`'s 4.2796 bps — the fleet ceiling this document builds on — is not an
edge.** Its winning trades are booked at `23:59:59` on the last trading day of the year, where the
Strategy Tester closes an open position at its year boundary and marks it to market. Decomposed by
booking time, including commission and swap:

| book | net at the year boundary | net intraday | book total | reading |
|---|---|---|---|---|
| VolExpansion | **+$11,901.61** | **−$10,483.24** | +$1,418.37 | the positive gross is the mark; the trading loses |
| ExecutionAC | **+$14,841.40** | **−$13,381.42** | +$1,459.98 | same |
| GoldTrend | −$52.17 | **+$2,063.52** | +$2,011.35 | a genuine intraday result |
| FadeExtreme | +$33.18 | −$14,268.22 | −$14,235.04 | negative either way |
| SessionBreak | $0.00 | −$6,204.83 | −$6,204.83 | no boundary marks at all |

Both suspect books have winners capped by their own position limit, never exceeded in 28 years:
VolExpansion **max 1 winner per year**, ExecutionAC **max 3 per year** (`InpMaxPositions = 3`).
A trading edge does not stop at the position cap.

**Corrected ceiling: GoldTrend's +0.9642 bps** — the only book whose positive gross is intraday.
Against the 44.37 bps requirement that is **46× short**, not 10.4×. The verdict below is
unchanged and stronger; the *number* it rests on changes.

**2. The gold buy-and-hold figure in §2 was measured on the wrong window.** A2 records
`buyhold_total_return = 2.9106` (+291.06%), which spans **2016–2026** — the floor of the repo's
own bar loader — while the GoldTrend book spans **2004–2026**. Measured across the book's own
window, buy-and-hold is **+976.67%**. The record and the wider measurement disagree; the
discrepancy is recorded here as **UNRESOLVED**, not silently reconciled.

---

## The answer, in one paragraph

Every FX bot in the fleet needs a **gross edge of 44.37 bps per round trip** (or 22.185 bps
under the one-leg cost reading) to net zero at the programme's measured cost. The best gross
edge any of them has ever measured is **4.28 bps** — a **10.4× shortfall**. Sweeping the two
parameters that shape every trade on the closest bot (entry gate × take-profit) produces **one
cell in forty** that clears the one-leg reading, and that cell carries **91.4% of its gross on a
single trade**: remove it and the edge falls from 40.25 bps to **3.48 bps**. The highest edge
anywhere on the sweep that survives dropping its best trade is **9.41 bps** — still **2.4×**
short. The eight DCC signals each need a per-period Sharpe of **0.084–0.090** (annualised
**1.33–1.42**) to sit on the `Φ(z) = 0.97` contour; three are positive and the best is **+0.0355**.

So the parameters are known exactly. With three exceptions noted below, they do not exist inside
these rules' own parameter spaces.

---

## 1. What "needed" means, exactly

The programme's cost model charges **22.185 bps per position change** at $1M notional (A2). A
round trip is **two** changes, so the charge is **44.37 bps of round-trip notional**, and

```
net = turnover × (gross_edge_bps − 44.37) / 10 000
```

Verified against the delivered record rather than asserted: Apex_FadeExtreme, edge −1.5439 bps
on $92,204,418.60 of turnover → **−$423,346.45** predicted, **−$423,346.05** recorded. The
forty-cent gap is the record's own rounding of `edge`.

**Two cost readings are live in this programme and they differ by a factor of two.** A2 charges
2 × 22.185 per round trip; `K2` charges 22.2 per round trip. Every threshold below is therefore
stated against **both** — 22.185 and 44.37 — and the verdict holds under each.

## 2. Per bot — the exact values

`out/wave_params/R1_required.json`. Win rate and payoff are aggregated from the **168 per-year
tester reports** in `out/wave_30y/reports`, read through `parse_report_checked` so a report whose
deal table names another instrument cannot enter a book (the `Apex_GoldTrend` defect).

| bot | symbol | trades | gross edge bps/RT | **needs** | break-even cost bps/leg | win rate | **needs** | payoff | **needs** |
|---|---|---|---|---|---|---|---|---|---|
| FadeExtreme | EURUSD | 11,721 | −1.5439 | 44.37 | −0.7720 | 34.14% | **impossible** | 1.592 | 11.629 |
| SessionBreak | EURUSD | 5,922 | −1.3081 | 44.37 | −0.6541 | 48.11% | **impossible** | 0.940 | 5.789 |
| GoldTrend | XAUUSD | 2,767 | 0.9642 | 44.37 | 0.4821 | 54.32% | 78.28% | 0.859 | 1.679 |
| VolExpansion | GBPJPY | 433 | 4.2796 | 44.37 | 2.1398 | 4.85% | 8.67% | 21.511 | 39.230 |
| ExecutionAC | EURUSD | 3,386 | 1.8074 | 44.37 | 0.9037 | 2.16% | 5.47% | 48.618 | 124.792 |
| QuoteLadder | EURUSD | 0 | **None** | 44.37 | **None** | — | — | — | — |

Read the "needs" columns as **necessary conditions, not a plan**:

- **FadeExtreme and SessionBreak have negative gross edges.** `required_win_rate` returns
  `None` because the answer is not a probability — even a 100% win rate cannot pay the cost.
  No multiple of a losing edge reaches a positive requirement.
- **GoldTrend** must roughly **double its payoff** (0.859 → 1.679) or win **1.44×** as often
  (54.32% → 78.28%). It also fails the benchmark independent of cost: measured across the book's
  own 2004–2026 window, XAUUSD buy-and-hold is **+976.67%** (A2's +291.06% is 2016-floored — see
  the correction above), so the book must return more than **+$97,667 on $10,000** to post a
  positive information ratio. It measured **+$2,011**.
- **ExecutionAC and VolExpansion are listed in this table for completeness only.** Their measured
  win rates and payoffs describe year-end marks, not trading outcomes (see the correction above);
  the required win-rate column for those two is arithmetic on an artefact and should not be read
  as a target.
- **VolExpansion and ExecutionAC** measure as stop-dominated books (4.85% and 2.16% win rates
  against 21.5:1 and 48.6:1 payoffs) — but those statistics are computed on year-end marks, so
  neither the win rate nor the payoff describes a trading outcome. §3 tested VolExpansion anyway,
  because it carried the fleet's highest nominal gross; the test result stands on its own
  arithmetic regardless of what the gross meant.
- **QuoteLadder** is an empty book. 0 trades in 28 years, every derived field `None`. Its 28
  reports were offered to the parser and all 28 were refused as `NO_DEAL_EVIDENCE` — correctly:
  there are no deals.

## 3. The space — does the required edge exist inside the rule?

`out/wave_params/R2_ceiling.json`. The closest bot (VolExpansion) swept on its two shape
parameters over GBPJPY H1, 2019–2024, 49,713 bars: **4 entry-gate multipliers × 10 take-profit
multiples = 40 cells**, measured on the repo's own port of the EA (not a Strategy Tester run).

| gate | TP ×ATR | trades | gross bps/RT | edge without its best trade | t | one trade's share |
|---|---|---|---|---|---|---|
| **1.5** (shipped) | **1.5** (shipped) | 474 | **−1.17** | −1.49 | −0.52 | — |
| 1.5 | 16.0 | 190 | 15.25 | **9.41** | 1.20 | 38.3% |
| 2.0 | 8.0 | 66 | 21.49 | 8.84 | 0.90 | 58.9% |
| 3.0 | 8.0 | **14** | **40.25** | **3.48** | 0.63 | **91.4%** |

**One cell in forty clears 22.185 bps. None clears 44.37 bps.** And the one that clears does so
on **three winners in fourteen trades**, with a single trade worth **$435.05** of a **$476.20**
gross. With that trade removed the cell's mean falls from $34.01 to **$3.17 per trade** and its
edge to **3.48 bps** — below the fleet's own best.

The pattern across the surface is the finding: **as the sample shrinks the edge estimate rises
and its leave-one-out value falls.** That is the signature of noise, not of an edge being
unlocked. The surface also sign-flips between adjacent cells (+21.49 → −14.85 at TP 8 → 16 on the
same gate), which no real edge does.

**The exact parameters, if you want them named:** `InpVolGateMult = 3.0`,
`InpTakeProfitAtrMult = 8.0`. They are not a recommendation — on a 14-trade sample, selected as
the maximum of 40 cells, they are a data-mined artefact. The programme's own rule applies: a
search manufactures false positives, and the bar **rises** with every trial.

## 4. The DCC eight — the exact Sharpe each needed

`out/wave_params/R3_dcc_required.json`. The gate's condition is `Φ(z) ≥ 0.97`. Φ is monotone in
the Sharpe, so for each signal's own recorded (N, trial variance, sample length, skew, raw
kurtosis) there is exactly one Sharpe on that contour — solved by bisection on signalterm's own
deflated Sharpe, not an approximation of it.

| cluster | Φ(z) recorded | measured Sharpe (per period) | **required for 0.97** | required annualised |
|---|---|---|---|---|
| C5 onboard_operate | 0.4908 | +0.0355 | 0.0846 | 1.3424 |
| C3 supply_procurement | 0.3838 | +0.0284 | 0.0855 | 1.3578 |
| C8 refresh_decommission | 0.1207 | +0.0058 | 0.0864 | 1.3714 |
| C7 incident_optimize | 0.0803 | −0.0001 | 0.0840 | 1.3341 |
| C2 design_engineering | 0.0411 | −0.0086 | 0.0868 | 1.3772 |
| C4 build_commission | 0.0293 | −0.0122 | 0.0897 | 1.4235 |
| C1 demand_site | 0.0026 | −0.0362 | 0.0847 | 1.3443 |
| C6 capacity_maintain | 0.0087 | −0.0259 | 0.0836 | 1.3279 |

**Five of the eight are negative.** The best (C5) must improve **2.38×**; and the bar is not a
constant — it rises with the number of trials the programme has run.

## 5. What this rules out, and what it does not

**Ruled out, on measurement:**

- Any claim that these six FX books are one parameter change from profitability. The requirement
  is a **10.4×** edge improvement over the fleet's best, and the best cell found in a 40-cell
  search collapses to **3.48 bps** without its single best trade.
- Any claim that raising the win rate alone fixes them. Two books need win rates that do not
  exist as probabilities; the other two need 1.4–2.5× their current rate *and* a matching
  payoff, and §3 shows what buying payoff with a wider target does to the sample.

**Not ruled out / not measured:**

- **Whether some parameter vector outside this grid reaches 44.37 bps.** The grid is 4 × 10 on
  one instrument. It is evidence, not a proof of absence.
- **The tester itself could not be re-run** — `accounts.dat` is absent, every launch returns
  `rc=191`. Every number here is a **port** measurement or a **record** reading, never a fresh
  Strategy Tester run.
- **US500 and the three-pair grid are not swept here.** Their recorded results are already
  negative (U1, T3); a sweep would test the same question on the same rules.
- **Cross-venue or latency arbitrage** remains unmeasurable on this host (one feed, no
  stale-quote model).

## 6. The one lever that would change the answer

Not a parameter — a **cost**. Every required value in this document is linear in the cost
assumption. At **4.28 bps per round trip** (the fleet's best measured edge), VolExpansion and
ExecutionAC clear; at 22.185 nothing does. The break-even figures in §2 are the precise price of
admission for each book: **−0.77, −0.65, 0.48, 0.90, 2.14 bps per leg**. Three of the six need a
negative cost, which is another way of saying the signal itself is the problem, not the
execution.

The honest summary: **the fleet does not need better parameters, it needs an edge that is not in
the data.** Fourteen books, 30 cells, six structural shapes and one 40-cell sweep have all
measured the same thing — the rules capture 1–4 bps of a market that charges 22.
