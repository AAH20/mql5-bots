# FIX3 — Apex_SessionBreak (unit K4): the profit that could only arrive at the clock

**Bot:** `Apex_SessionBreak` · **Unit:** K4 of WAVE_FIX3 · **Record:** `out/wave_fix3/K4.json`
**Verdict (derived by the frozen `ReSpec` contract, `strict_verdict`): `still-losing`** — the exit
asymmetry is FIXED and the realised book improves by **+355.84 USD**, but the bot does not beat its
recorded baseline and it does not beat the alternative. Both halves are reported.

> **TIMEFRAME DEVIATION — read this before any number below.**
> The bot's spec timeframe is **M15**. M15 history is **UNAVAILABLE on this host**, so every
> measurement in this unit is **EURUSD H1** with the 1-minute-OHLC tester. This is a **LABELLED
> DEVIATION**: it is *not* the designed experiment, and no H1 result here may be reported as one.

> **DISCLOSURE — no window here is virgin.** DEV (2019–2022) and TEST (2023–2024) were both read by
> earlier waves, and the WAVE_FIX2 grids this unit compares against were read by unit G4. The split
> is a **discipline** (freeze the rule before reading TEST), not a claim of uncontaminated
> out-of-sample data. `None` is NOT MEASURED, never 0.

---

## 0. What was already fixed — and is NOT touched here

WAVE_FIX2 unit G4 found that the time stop's close order **named no position**. On this tester's
**hedging** account an opposite `TRADE_ACTION_DEAL` with no `req.position` is a **NEW POSITION**, not
a close, so the time stop opened a naked hedged position instead of flattening anything: time stops
**0 of 21**, trades **21**, boundary carry **6**. After the G4 fix: time stops **0 → 583**, trades
**21 → 1,401**, carried **6 → 0**, realised **−221.12 → −720.54**.

**The G4 fix is kept verbatim and is re-asserted as a test.** So is the one-`OrderSend`-call-site
rule, the stop-side guard, and the fleet parity contract.

---

## 1. The next defect, measured from the REALISED book

Read off the pre-K4 book's own Orders/Deals tables — 1,401 trades, this unit's own re-derivation,
nothing taken on trust (`k4.exit_geometry`):

| Exit leg | Count | Share | Mean | Winners |
|---|---|---|---|---|
| **the stop** (`sl …`) | **818** | **58.4 %** | **−15.28 pips** | **0** |
| **the clock** (the EA's own comment) | 583 | 41.6 % | **+19.84 pips** | **485** |
| carried at the boundary | 0 | — | — | — |

* **Every winner in the book is a clock exit.** The bot shipped **ONE price exit — the stop — and one
  CLOCK exit**: a profit could only arrive when the clock ran out. The market was never *asked* for it.
* **Every one of the 583 clock exits is stamped at exactly 5.00 h** (min = max = median = 5.0). That
  is `InpHoldBars − 1`, because the EA stamps `g_entryTime` with the **signal bar**, not the entry bar
  — measured, and left alone here: it is a separate defect and the port says changing it makes the
  book worse (see §6).
* **Win rate 34.6 % against a break-even 36.3 %** at the realised payoff of 1.75:1 — a **1.7 pp
  shortfall**. The book is a coin flip that is one bad tail away from zero, and it pays a spread.

**A profit that can only arrive at the clock is not a profit exit.** That is the defect, and it is
the churn reading the brief asks for — stated the way the book measures it rather than the way it was
hypothesised.

## 2. The churn hypothesis, TESTED (not assumed)

The brief's prime suspect is that 1,401 trades is *excess* churn. It is not, and that is a finding:

| Test | Measured | Reading |
|---|---|---|
| trades / trading day | **1.08** (1,401 over 1,296 days) | the contract's ceiling is **2/day** (one breakout per session *direction*) |
| days with 2 trades | 105 | both sides of one session's range — allowed |
| days with **>2** | **0** | — |
| same-day **same-direction** duplicates | **0** | the one-per-direction rule is intact |
| entries opened while a position was already open | **0** | `CountOwnPositions() > 0` holds |
| entries outside the declared session `[8, 16)` | **198** (hour 16) | a real gate defect (the session is tested on the *signal* bar) — and the port measures that gating the *entry* bar makes the book **much worse** (`−22.04 → −392.96`), so it is reported, not "fixed" |

**The bot trades at its design's own ceiling.** The churn is not excess; the *exit geometry* is what
was broken.

## 3. The cost of the round trips — measured off the fills

The tester fills a stop **exactly at the stop level** (measured: **0.00 pips** on all 818 stop exits),
and a **BUY** enters at the ASK while its reference (the signal bar's close) is a **BID** — so the
spread is read straight off the two entry gaps rather than assumed:

```
BUY entry gap (ask vs the bid reference)  +0.293 pips
SELL entry gap (bid vs the bid reference) −0.003 pips
=> measured spread                         0.296 pips
```

| | pips | USD @ 0.07–0.08 lots |
|---|---|---|
| realised, whole book | **−934.4** | **−720.54** |
| spread paid on 1,401 round trips | **+415.3** | ≈ **+332** |
| **gross, ex-spread** | **−519.1** | ≈ **−389** |

**The spread is 44.5 % of the realised loss; the other 55.5 % is a gross edge that is slightly
negative.** So this bot is *not* a pure cost-burn: it is a near-zero-edge coin flip that also pays a
spread. Both are reported.

## 4. What separates winners from losers (DEV read first, TEST beside it)

`harness.feature_separation.separation`, per-trade, on the pre-K4 book:

| Feature | AUC DEV (n=923) | AUC TEST (n=478) |
|---|---|---|
| `atr_at_entry_bps` | 0.5676 | 0.5865 |
| `range_width_pips` | 0.5249 | 0.5478 |
| `opening_range_width_bps` | 0.5241 | 0.5475 |
| `hour_of_entry` | 0.4902 | 0.4833 |
| `trend_alignment` | 0.5030 | 0.5271 |

Nothing separates strongly. The one feature that is *consistent* on both windows — higher volatility
at entry → more likely to win — is a **volatility filter**, i.e. a new threshold, i.e. a tuned
parameter. **It is not taken.** (The hour lever was already spent by an earlier wave:
`MIN_ENTRY_HOUR = 16` in `respec/session_break.py`.) The rule this unit pre-registers is motivated by
the **exit census of §1**, which is a measured separation between two exit classes, not a feature AUC.

---

## 5. The fix

`mql5/Apex_SessionBreak.mq5`, **one structural change, nothing tuned**:

> **The entry carries the fleet's MIRRORED take-profit.** `SendDeal` takes a `takePrice` and writes
> `req.tp`; `SendEntry` requires it and refuses a target on the wrong side of the fill exactly as it
> refuses a wrong-side stop; both entry sites pass `close ± stopDistance` — **the SAME
> `InpAtrMult × ATR` distance the stop already uses, mirrored about the SAME reference** (the signal
> bar's close).

Why this and not something else:

* **No new parameter.** The target reuses `stopDistance`. `InpAtrMult`, `InpHoldBars`,
  `InpRangeBars` and the entry rule all keep their reference values; no threshold was searched. The
  geometry is the fleet's own: `Apex_GoldTrend`'s G2 take-profit is `atr_mult = take_profit_atr_mult
  = 1.5`, and K5's fix for this fleet was "take-profit at the STOP DISTANCE".
* **The stop's own measured geometry is untouched**, so the change cannot confound the thing it is
  compared against.
* **One `OrderSend(` call site is preserved** — the target is an ORDER FIELD, not a second order. The
  close path still reads `SendDeal(opposite, vol, px, 0.0, ticket);` verbatim, because `takePrice`
  has a default.

**Compile — mandatory, and clean:**

```
$ bash ~/knowledge/mt5-install/compile_mql5.sh mql5/Apex_SessionBreak.mq5
   Result: 0 errors, 0 warnings, 1239 ms elapsed, cpu='X64 Regular'
 ok  compiled: 0 errors, 0 warnings -> Apex_SessionBreak.ex5 ( 20K)
```

## 6. The labelled Python port — WHY the churn cost does not apply here

The port is **explicitly not a tester run** (no spread, no swap, acts at each H1 bar's open). It is
used for STRUCTURE only, and its job here is to answer the question K2's take-profit raised:
*does the target multiply turnover?*

| Port (no spread) | round trips | stop | target | clock | realised | winners |
|---|---|---|---|---|---|---|
| without the target | **1,405** | 614 | 0 | 791 | −22.04 | 606 |
| **with the target** | **1,405** | 576 | 536 | 293 | **+160.42** | 687 |

**Round trips: 1,405 → 1,405 (delta 0).** The target is an order field on the *same* entry, and the
entry count is fixed by the one-per-session-direction rule — so the target **cannot** add the round
trip that made VolExpansion's take-profit lose. It only converts clock exits into price exits. That
is measured, not asserted.

**Two changes the port says NOT to make** (so they were not made): the clock's off-by-one
(`g_entryTime = signalTime` → 5 bars instead of `InpHoldBars` = 6) takes the port from **−22.04 to
−79.20**, and gating the session on the *entry* bar takes it to **−392.96**. Both are real defects;
both make the book worse; both are reported here as such.

---

## 7. The measurement — same window, same config, three books

MT5 Strategy Tester, EURUSD, **H1**, 1-minute-OHLC (Model=1) model, 1:1 leverage, 10,000 USD, one pass per
calendar year, serialized under `~/knowledge/mt5-install/tester_lock.sh`. Four years were first
**OOM-killed** (`NO REPORT`) and were re-run until all six were present — a `NO REPORT` year is a
crashed process, never a losing year.

| Year | UNMODIFIED (baseline) | pre-K4 (G4-fixed) | **K4 (mirrored target)** | K4 vs pre-K4 |
|---|---|---|---|---|
| 2019 | −22.47 | −134.20 | **−143.29** | −9.09 |
| 2020 | −16.16 | +126.07 | **+371.13** | **+245.06** |
| 2021 | −14.77 | −208.04 | **+3.09** | **+211.13** |
| 2022 | −89.32 | −391.09 | **−292.33** | **+98.76** |
| 2023 | −44.88 | +259.12 | **−53.84** | −312.96 |
| 2024 | −33.52 | −372.40 | **−249.46** | **+122.94** |
| **ALL** | **−221.12** | **−720.54** | **−364.70** | **+355.84** |
| DEV 2019–22 | — | −607.26 | **−61.40** | **+545.86** |
| TEST 2023–24 | **−78.40** | −113.28 | **−303.30** | **−190.02** |

The baseline grid is the **unmodified** pre-G4 `.ex5` on the same window/config; it reproduces the
archived 1-minute-OHLC reports exactly (21 trades, 15 stop exits, 0 time stops, 6 carried, realised
−221.12, reported +575.52), so the baseline is measured, not borrowed.

**The exit mix moved exactly as the port said it would:**

| | stop | target | clock | win rate | payoff | winners |
|---|---|---|---|---|---|---|
| pre-K4 | 818 | 0 | 583 | 34.6 % | 1.75 | 485 |
| **K4** | **667** | **646** | **88** | **49.1 %** | **0.99** | **688** |

**646 target fills, every one of them a winner** (mean +15.33 pips = the target distance, as a limit
fill should be). The clock leg collapses from 583 exits to **88**, and its mean falls to −0.32 pips:
it is no longer the only way to win, it is now a rare residual.

**The book is still short of its own break-even — but by LESS.** Break-even win rate 50.25 %, achieved
**49.11 %** → a **1.14 pp** shortfall, down from 1.7 pp.

## 8. Return, information ratio and the alternative — TOGETHER

The brief: *a lever that improves the raw return while worsening the NET or the INFORMATION RATIO is
not an improvement.*

| | pre-K4 | **K4** | Direction |
|---|---|---|---|
| realised net, all years | −720.54 | **−364.70** | **improves +355.84** |
| realised net, DEV | −607.26 | **−61.40** | **improves +545.86** |
| realised net, TEST | −113.28 | **−303.30** | **worsens −190.02** |
| IR — pooled per-trade Sharpe | −0.4378 | **−0.3146** | **improves** |
| tester's own `Sharpe Ratio`, K4 per year | 2019 −3.75 · 2020 +5.41 · 2021 +0.06 · 2022 −3.85 · 2023 −0.89 · 2024 −5.00 (pre-K4 2019 was −2.09) | | mixed |
| alternative — hold EURUSD, TEST | −2.97 % | −3.03 % | **gap −0.06 pp** |

**Honest reading.** The change improves the net *and* the information ratio over the whole six years
and over DEV, and it removes the structural asymmetry the unit was asked to find. It **worsens TEST
by 190.02**, so it does not beat the recorded baseline, and it ties/loses the alternative by
**0.06 pp** (`beats_alternative = False`). Both halves are on the record; neither is buried.

## 9. The derived verdict

| Window | Gate | Why |
|---|---|---|
| DEV 2019–2022 | **False** | −61.40 realised; 2 of 4 years positive, 3 required |
| TEST 2023–2024 | **False** | −303.30 realised; 0 of 2 years positive, 2 required |

`ReSpec.verdict()` → **`still-losing`**; `strict_verdict()` → **`still-losing`** (M1's decisive
condition is only consulted where a pass could otherwise be claimed). `record_baseline_test` was
recorded (**−78.40 TEST realised**, gate False) as the brief requires; `record_alternative_test`
was recorded (−2.97 %).

**Fixing a defect removes a *reason* the bot could not win; it does not supply an edge.** This bot is
now honest, symmetric and measurable — and still unprofitable.

## 10. What is NOT measured / not claimed

* **M15** — the spec timeframe — is **NOT MEASURED**; every number is H1 (labelled deviation).
* **No year is missing from any of the three books**; had one been absent it would be reported
  MISSING, never as a losing year.
* **No Sharpe from the tester's bar-by-bar equity** — the `.htm` carries no equity curve. The
  tester's own per-year `Sharpe Ratio` is quoted where available; the pooled per-trade figure is
  **this unit's own definition** and is labelled as such.
* The `atr_at_entry_bps` separation (AUC 0.568 DEV / 0.587 TEST) is **reported and NOT used** — it
  would be a tuned threshold.
* The clock's off-by-one and the out-of-session hour-16 entry are **real defects reported, not fixed**,
  because the port measures both as making the book worse.
* This unit does **not** recommend the bot for launch. `still-losing` stands.

## 11. Reproduce

```bash
cd ~/knowledge/mql5-bots
bash ~/knowledge/mt5-install/compile_mql5.sh mql5/Apex_SessionBreak.mq5   # Result: 0 errors
PYTHONPATH=src:. /usr/bin/python3 -m mql5bots.respec.k4_session_break          # full report
PYTHONPATH=src:. /usr/bin/python3 -m mql5bots.respec.k4_session_break --json   # write the record
/usr/bin/python3 -m pytest tests/test_fix3_session_break.py                    # 25 tests
```

The module **degrades honestly**: with the MT5 history absent it still writes the record from the
tester grids, marking the port's and the cost's fields **NOT MEASURED** rather than inventing numbers.

## 12. Evidence on disk

| Path | What it is |
|---|---|
| `mql5/Apex_SessionBreak.mq5` | the modified EA (compiles `Result: 0 errors, 0 warnings`) |
| `out/wave_fix3/K4.json` | the MANDATORY machine-readable record |
| `out/wave_fix3/k4_reports/modified/` | this unit's 6 tester reports of the MODIFIED `.ex5` |
| `out/wave_fix2/g4_reports/{fixed,baseline}/` | the pre-K4 and UNMODIFIED books (read, never rewritten) |
| `docs/multi_year_sessionbreak/` | the archived pre-G4 1-minute-OHLC reports (read only) |

No file outside this unit's ownership list was modified. `mql5/Apex_SessionBreak.ex5` and the
tester's deployed copy carry the same md5 (`d130376ef2332a2597db9a3cfa3f5c2b`) — the recompile that
produced this build reported `Result: 0 errors, 0 warnings, 1005 ms` (MetaEditor stamps a build time
into the `.ex5`, so the md5 identifies this build, not the source in the abstract).
