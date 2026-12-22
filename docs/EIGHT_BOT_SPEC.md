# Apex Growth Systems — 8-Bot Build Specification

**Author:** Apex Growth Systems LLC
**Basis:** everything measured this session. Every design decision below traces to a
specific result, and the results that REFUTED a design are recorded so the mistake is not
repeated.

---

## Part 0 — What the session established (the design constraints)

| Finding | Evidence | Consequence for design |
|---|---|---|
| **One year lies** | 2024 looked like `+207.84 / PF 1.70`; the 5-year grid showed 2 of 5 positive | No bot is accepted on <5 years |
| **Breakout is anti-predictive on EURUSD H1** | 2020: **0 winners from 23 trades** (p≈1.2e-7) | Donchian on mean-reverting FX is a *negative* template |
| **A trend filter helps but is insufficient** | AuditTrail 2/5 → 3/5; net still negative | Filter is mandatory, not sufficient |
| **Macro regime does NOT explain the losing years** | 2019/2020 losing but not inverted; 2022/2024 winning but inverted | **Do not build a losing-year fix on the regime layer** |
| **Losses cap at the drawdown stop** | 6 of 6 losing years land at ≈ −500 = 5% | Asymmetry is real; win:loss must exceed 2:1 |
| **1 trade = 100% of gross profit** | AuditTrail 100%, ExecutionAC 90%, NewsGuard 100% | **Concentration is the primary rejection criterion** |
| **Per-tick logging is fleet-wide** | 1,458,339 lines for one EA, 388 MB | Every bot ships the bar-throttle from birth |
| **EA31337's own README warns** | *"default parameters are optimized for EURUSD"* | No bot is EURUSD-only |

**The single most important design rule:** eight variants of one idea is one bot with eight
names. The eight below differ in **signal mechanism, instrument behaviour, and return
driver** — not in parameters.

---

## Part 1 — The shared chassis (frozen, inherited unchanged)

Every bot inherits these. They are **proven on 1-minute-OHLC bars** and must not be re-implemented:

| Component | Proven by | Rule |
|---|---|---|
| `Apex_RiskGovernor` gate | Bounded every loss at −5% across 6 years | Drawdown / daily-loss / position-count gate, evaluated before any entry |
| **Audit chain** | `chain_ok=true seal_ok=true`, SHA-256, 6,227 records in a live run | `AppendRecord` on **decision-significant events only** |
| Margin cap | `not enough money` 7,164,699 → **0** | `=(lots, MarginCapLots(equity))` — no exception, ever |
| Write-amplification guard | 20+ min → 58 s | Status print **once per bar**; no per-tick sink |
| Cost model | — | Spread + commission mandatory; gross results are not shippable |

**TDD gate on the chassis:** a conformance test parametrized over the registry asserts every
bot (a) calls the gate before its first `SendEntry`, (b) never sizes without `MarginCapLots`,
(c) contains no per-tick `PrintFormat`. Written **before** the bots exist, so it catches the
author's own first draft.

---

## Part 2 — The eight bots

### 1. `Apex_FadeExtreme` — mean reversion
- **Thesis:** directly exploits the measured failure of #4. EURUSD H1 mean-reverts; the
 breakout lost **0 of 23** in 2020 by buying strength.
- **Signal:** fade closes beyond 2.5σ of a 20-bar Bollinger band, exit at the mean.
- **Instrument:** EURUSD H1.
- **Why uncorrelated:** opposite sign to #4 and #3 on the same instrument — a natural hedge.
- **Falsification:** if the 5-year grid shows the *breakout* winning and this losing, the
 mean-reversion premise is wrong and both are deleted.
- **Acceptance:** ≥4 of 6 years positive **and** max single-trade share < 30%.

### 2. `Apex_CarryDifferential` — structural carry
- **Thesis:** return comes from the **interest-rate differential**, not price. Independent of
 every price-pattern bot.
- **Signal:** long the higher-yielding leg of a pair, rebalance monthly, gate on realized vol.
- **Instrument:** AUDJPY, USDTRY (EM leg for the MENA channel).
- **Why uncorrelated:** carry returns are earned via swap, uncorrelated with breakout/fade.
- **Falsification:** if returns vanish once swap costs are modelled, the edge was the
 broker's spread, not carry.
- **Acceptance:** positive **net of swap and commission** across ≥4 years.

### 3. `Apex_VolExpansion` — volatility regime
- **Thesis:** trade **expansion, not level**. A Donchian breakout waits for a price extreme;
 this waits for ATR to expand beyond its own 90th percentile.
- **Instrument:** GBPJPY (higher-vol, trends harder than EURUSD).
- **Why uncorrelated:** trigger is a volatility statistic, not a price extreme.
- **Falsification:** if it correlates >0.7 with #4's P&L series, it is #4 in disguise.

### 4. `Apex_SessionBreak` — time-based
- **Thesis:** the edge, if any, is in the **session open**, not in the price pattern.
- **Instrument:** EURUSD M15, London and NY opening ranges.
- **Why uncorrelated:** entries are clock-driven, so its trade times barely overlap #1/#3.
- **Falsification:** if shifting the session window by ±1h destroys it, it was fitted to
 the window, not the session.

### 5. `Apex_GoldTrend` — different asset behaviour
- **Thesis:** **gold trends where FX mean-reverts.** The same breakout that lost on EURUSD
 may be correct on XAUUSD — and that is a testable claim, not an assumption.
- **Instrument:** XAUUSD H4.
- **Why uncorrelated:** different asset class, different autocorrelation structure.
- **Falsification:** if the breakout loses on gold too, the "trending asset" premise is dead
 and this bot is deleted.
- **Note:** this is the cleanest test of whether the 2020 failure was *the signal* or *the
 instrument*.

### 6. `Apex_EMBasket` — macro allocation (the MENA thesis)
- **Thesis:** the `autonomous-hedge-fund` hypothesis — macro reasoning matters **more** in
 emerging markets. Directly aligned with the MENA GTM.
- **Role:** an **allocator**, not a signal. Weights the other bots by macro regime.
- **Uses** the validated regime layer (100% recall / 90% precision) **as an allocator** —
 never as the losing-year filter, because that was tested and refuted.
- **Falsification:** if macro-weighted allocation does not beat equal-weight **out of
 sample**, the macro input adds nothing and is removed.
- **Pre-registration required** before running (the repo that proposed the thesis ships a
 `PREREGISTRATION.md`; we adopt the practice).

### 7. `Apex_PairsNeutral` — cointegration arbitrage
- **Thesis:** market-neutral. EURUSD/GBPUSD spread reversion has no directional FX exposure.
- **Why uncorrelated by construction:** zero net market exposure — the only bot whose P&L
 should be flat when the others are flat.
- **Falsification:** if the ADF test on the spread fails at 5% on a rolling basis, cointegration
 has broken and the bot is disabled.

### 8. `Apex_PortfolioGovernor` — portfolio risk
- **Thesis:** the risk governor is the **proven** asset. Extend it from position to portfolio.
- **Role:** correlation-aware exposure caps, per-bot drawdown budget, kill-switch on
 portfolio drawdown.
- **Not a strategy.** Documented as such in-source, exactly like `Apex_RiskGovernor`.
- **This is the launch product**, not the bots.

---

## Part 3 — The acceptance gate (the anti-overfitting protocol)

A bot passes only if **all** hold. Any failure is a rejection, not a tuning target.

| # | Gate | Threshold |
|---|---|---|
| 1 | **Breadth** | ≥5 years **and** ≥2 instruments |
| 2 | **Year consistency** | ≥4 of 6 years positive |
| 3 | **Concentration** | largest single trade **< 30%** of gross profit |
| 4 | **Costs** | positive **net of spread + commission + swap** |
| 5 | **Walk-forward** | parameters fixed on years 1–3, verified on 4–6 |
| 6 | **Pre-registration** | parameters written down **before** the first run |
| 7 | **Audit** | `chain_ok=true` from the run itself |
| 8 | **Correlation** | <0.7 to every other accepted bot's P&L |

**Gate 3 is the one that rejects the current fleet.** Three EAs at 90–100% concentration all
fail it. Publishing this gate is the moat: a competitor can copy a strategy, not a
willingness to reject their own work.

---

## Part 4 — Build order (TDD, one tracer bullet at a time)

Per `test-driven-development`: **no horizontal slicing.** One RED→GREEN per behaviour.

```
Wave 0 chassis conformance test (RED first: no bot exists -> assert the rules)
Wave 1 Apex_FadeExtreme (highest information: tests the mean-reversion finding)
Wave 2 Apex_VolExpansion (vol trigger, reuses chassis)
Wave 3 Apex_GoldTrend (answers: signal vs instrument)
Wave 4 Apex_SessionBreak (time-based, independent)
Wave 5 Apex_PairsNeutral (market-neutral)
Wave 6 Apex_CarryDifferential (needs swap modelling)
Wave 7 Apex_EMBasket (needs 2+ accepted bots to allocate over)
Wave 8 Apex_PortfolioGovernor (last: it governs the others)
```

**Wave 1 first** because it carries the most information: if mean reversion works where the
breakout failed **0 of 23**, we have learned something structural. If it fails too, the
instrument is the problem and #5 becomes the priority.

**Every wave ends with the 5-year grid**, not a single year. The RED for a wave is a failing
conformance test; the GREEN is a passing **grid**, and the grid is what gets committed.

---

## Part 5 — The MT5 harness rules (learned the hard way)

| Rule | Why |
|---|---|
| `accounts.dat` must exist | One-time GUI login; a config `Login/Password` does **not** substitute |
| `Expert=` carries **`.ex5`** | Without it the tester never starts and logs nothing |
| `/config:` is a **Windows** path | `C:\windows\temp\tester.ini`. A Mac path is ignored |
| `/portable` mandatory | Without it the entire `[Tester]` section is ignored |
| `Period` numeric | `16385` = H1. `H1` is silently ignored |
| ASCII, no BOM | A BOM voids the file |
| One terminal per prefix | `pkill` and **wait** before the next launch |
| **Never `set -- $VAR` in zsh** | zsh does not word-split — use `${X%%|*}` / `${X##*|}` |
| MetaEditor needs **`Z:`** paths | A Mac path yields `- 3 errors` where the `Z:` path yields 0 |
| Check the `.ex5` exists | A zero exit code is never proof of a compile |

**CI:** `EA31337` runs its backtests in GitHub Actions. Our harness is headless now, so the
grid runs in CI and every published number is reproducible. That reproducibility **is** the
differentiator against a 6,245-star repo whose audit claim is "detailed logging".

---

## Part 6 — What is explicitly NOT in this plan

- **No parameter optimisation to lift a year.** The 2024 number was a mirage; tuning to it
 is the trap that produced it.
- **No regime gate as a losing-year fix.** Tested; refuted (2019/2020 lost while not
 inverted). Recorded here so it is not re-proposed.
- **No ship on one year, one symbol.** EA31337's own README warns against exactly this.
- **No bot shipped without its audit chain.** The chain is the provable asset; a bot without
 it is indistinguishable from the 6,245-star competition.
- **No "as profitable as possible".** The target is **robust**, and the gate defines it.
