# The Fleet Over 10 Years of REAL Market Data

**Command:** `python tools/backtest_fleet_real.py` (EXIT=0)
**Data:** FRED series `SP500` — S&P 500 **daily close**, REAL prices
**Span:** 2016-10-10 → 2026-10-09 · **2,514 real bars** (96 unmeasured `.` correctly skipped, never filled)
**Evaluator:** `harness/evaluate.py` — *"the fleet's single source of truth for numbers"*

---

## Results — full period

**Sharpe corrected on 2026-10-13.** The harness annualised every series at `252 × 24`
(hourly) regardless of frequency, inflating daily Sharpe by **√24 = 4.899×**. Sharpe is
now derived from the bars' own timestamps. The old figures are kept alongside so the
correction is auditable rather than quietly rewritten.

| bot | trades | return | maxDD | PF | sharpe (corrected) | sharpe (old, inflated) |
|---|---|---|---|---|---|---|
| `audit_trail` | 266 | +23.73% | 6.66% | 1.4721 | **0.7677** | 3.7610 |
| `risk_governor` | 266 | +23.73% | 6.66% | 1.4721 | **0.7677** | 3.7610 |
| `onnx_bridge` | **1** | +56.71% | 0.00% | n/a | **0.3167** | 1.5513 |
| `execution_almgren_chriss` | **1** | +19.42% | 0.00% | n/a | **0.3167** | 1.5513 |
| `news_guard` | 0 | 0.00% | 0.00% | n/a | n/a | n/a |
| `quote_ladder` | 0 | **NOT MEASURED** | — | — | — | — |

`quote_ladder` reports **NOT MEASURED**, not 0.00%. It fills on intrabar range
(`bar.low <= bid`), and on flat bars `low == high == mid`, so it can never fire. Reporting
`0.00%` would have claimed "broke even"; the truth is "never exercised". The harness now
detects flatness structurally and returns `None` with a reason.

## Walk-forward — out-of-sample, 3 folds (70/30)

| bot | fold 1 | fold 2 | fold 3 |
|---|---|---|---|
| `audit_trail` / `risk_governor` | +4.25% (27tr) | +3.97% (23tr) | +3.70% (25tr) |
| `execution_almgren_chriss` | +0.69% (8tr) | −1.34% (9tr) | +2.33% (7tr) |
| `onnx_bridge` | +5.25% (5tr) | −3.13% (29tr) | +6.96% (8tr) |
| `news_guard` | 0 | 0 | 0 |
| `quote_ladder` | 0 | 0 | 0 |

---

## How to read this — the honest version

**1. `risk_governor` and `audit_trail` are IDENTICAL BY CONSTRUCTION.**
Both are *wrappers*. With no child injected they both delegate to the same built-in
`_BreakoutChild` signal (`risk_governor.py:30,87`). This is **two risk/audit layers around
ONE signal**, not two independent strategies agreeing. Counting them as two results is
double-counting.

**2. `onnx_bridge`'s +56.71% is ONE trade and means nothing.**
The ONNX model is a **deterministic untrained placeholder** (`onnx_bridge.py:64–71`) — there
is no trained graph. A single trade is not evidence of edge, and this bot must never be
marketed as a signal.

**3. `execution_almgren_chriss`'s +19.42% is also ONE trade.** Same caveat.

**4. `quote_ladder` makes ZERO trades here.**
On the synthetic fixture it lost **−20.02%** over 395 trades; on real *daily* bars it does
nothing at all, because its limit orders never fill on flat bars. This is a genuine finding:
**its behaviour depends entirely on intrabar range**, which daily closes cannot provide.

**5. `news_guard` makes zero trades — that is correct.** It is a blocker/plumbing component,
not a signal generator. 0 trades is the designed behaviour.

**6. `breaches = 0` for every bot.** The risk layer never breached `max_risk_per_trade`,
`max_drawdown`, `max_positions` or `max_daily_loss` across 10 years. **This is the single
most meaningful result in the table** — it is a statement about the risk governor, which is
what these components are actually for.

**7. The `sharpe` column is NOT meaningful at this frequency.**
The evaluator annualises at `252 × 24` (hourly). On **daily** bars that is wrong. Read the
column as unnormalised, or ignore it.

**8. These results are OPTIMISTIC relative to a real feed.**
FRED carries one value per day, so every bar is **flat** (`open == high == low == close`).
The evaluator checks stops against a bar's low/high, so **intrabar stop-outs cannot occur**
here. A real intraday feed would produce worse drawdowns.

---

## What this is NOT

- **Not `.ex5` execution.** MT5's Strategy Tester has still not run on this host. This tests
 the **Python reference** of each bot; the MQL5 ports are held to it by a parity contract
 (`harness/parity.py`), which is contract-tested — **not execution-identical**.
- **Not intraday.** Daily closes only. No ticks, no M1/M5.
- **Not cost-realistic.** The evaluator applies its own declared spread model; no broker
 commission schedule is used.
- **Not a product claim.** No customers, no subscribers, no revenue. One instrument, one
 window. The effective number of *independent* signals tested here is **one** (the shared
 breakout child) plus two one-trade artifacts.

---

## Reproduce

```bash
cd ~/knowledge/mql5-bots
python tools/backtest_fleet_real.py # EXIT=0
```

Data cached at `/tmp/sp500.csv` (48,941 bytes) from
`https://fred.stlouisfed.org/graph/fredgraph.csv?id=SP500`.
