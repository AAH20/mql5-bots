# F3 — `Apex_SessionBreak`: WHY THE WINDOWS DISAGREE

**Bot:** `Apex_SessionBreak` · **Unit:** F3 of WAVE_SYSTEM · **Record:** `out/wave_system/F3.json`
**The question:** the mirrored take-profit improved six years (**−720.54 → −364.70**) and DEV
(**−607.26 → −61.40**) but **worsened TEST (−113.28 → −303.30)**. Why?

**The answer, in one line:** the two windows do **not** reward different *kinds* of exit — they reward
the **same two exits with different weights**. The mirrored target is a **fixed multiple of ATR**
(1.5 × ATR, the stop distance mirrored), while the profit a breakout offers is a **5-bar market
move**; on TEST the winners ran **further past that fixed target** (clock payoff / target distance
**1.77** vs DEV's **1.42**), so the cap cost **1.74× more per capped trade in USD (1.59× in pips) —
inside every volatility tercile**. The window verdict is then carried by **one year (2023)**.

> **TIMEFRAME DEVIATION — read this before any number below.**
> The bot's spec timeframe is **M15**. M15 history is **UNAVAILABLE on this host**, so every
> measurement here is **EURUSD H1**. This is a **LABELLED DEVIATION**: it is *not* the designed
> experiment, and no H1 result may be reported as one.

> **DISCLOSURE — no window here is virgin.** DEV (2019–2022) and TEST (2023–2024) were both read by
> earlier waves, and the baseline grid by WAVE_FIX2 unit G4. The split is a **discipline** (freeze the
> rule before reading TEST), not a claim of uncontaminated out-of-sample data. `None` = NOT
> MEASURED, never 0.

> **NO TESTER RUN WAS MADE BY THIS UNIT.** Every fill quoted here is read from two recorded grids:
> WAVE_FIX3 unit K4's grid of the mirrored-target bot (`out/wave_fix3/k4_reports/modified/`) and
> WAVE_FIX2 unit G4's grid of the pre-K4 bot (`out/wave_fix2/g4_reports/fixed/`). Both are on disk,
> both are unmodified, and this unit re-derives every number from their Orders/Deals tables.
> The two defects of §7 are re-checked in the LABELLED PORT, which is labelled as such.

---

## 1. The two books — same window, same config, one rule apart

| Year | pre-K4 (G4-fixed) | K4 (mirrored target) | delta |
|---|---|---|---|
| 2019 | −134.20 | −143.29 | **−9.09** |
| 2020 | +126.07 | **+371.13** | **+245.06** |
| 2021 | −208.04 | **+3.09** | **+211.13** |
| 2022 | −391.09 | **−292.33** | **+98.76** |
| 2023 | +259.12 | **−53.84** | **−312.96** |
| 2024 | −372.40 | **−249.46** | **+122.94** |
| **DEV** | −607.26 | **−61.40** | **+545.86** |
| **TEST** | −113.28 | **−303.30** | **−190.02** |
| **ALL** | −720.54 | **−364.70** | **+355.84** |

**Four of the six years improve; one (2023) carries the entire TEST loss; 2019 is −9.09.** So the
first honest statement is that the *window* is not the unit of disagreement — the *year* is. TEST is
two years, and one of them flipped.

## 2. The books are the SAME ENTRIES — the disagreement is exit geometry only

Paired trade-by-trade on `(year, entry bar, direction)`:

| | value |
|---|---|
| pre-K4 trades | **1,401** |
| K4 trades | **1,401** |
| paired | **1,401 (100.0 %)** |
| unmatched | **0 pre / 0 post** |

**This is the load-bearing measurement.** The mirrored target is an *order field on the same entry*,
so the entry set is identical and the two books differ **only in when positions close**: the same
1,401 decisions, the same **1,401 identical entry prices**, and **1,354 of 1,401 identical lot
sizes** (96.6 %; mean |Δvolume| **0.00034 lots**, max 0.010). Sizing is risk-based on an equity path
that the exits themselves move, so the tiny residual is expected and is reported rather than
assumed away. Everything below is therefore a statement about **exits**, and the pip figures quoted
alongside the USD ones are independent of sizing.

## 3. The transition matrix — the rule's two jobs, priced per window

Every paired trade carries its exit leg before (`stop` / `clock`) and after (`stop` / `target` /
`clock`). The rule can only produce four conversions, and all four are present on both windows:

| cell | DEV n / delta | TEST n / delta | ALL n / delta |
|---|---|---|---|
| **stop → target** (the RESCUE) | 96 / **+2,165.26** | 55 / **+1,180.80** | 151 / **+3,346.06** |
| **clock → target** (the CAP) | 332 / **−1,602.54** | 163 / **−1,372.24** | 495 / **−2,974.78** |
| stop → stop | 427 / −16.73 | 240 / +1.42 | 667 / −15.31 |
| clock → clock | 68 / −0.13 | 20 / 0.00 | 88 / −0.13 |
| **total** | **+545.86** | **−190.02** | **+355.84** |

The rule does two jobs at once, and they have opposite signs on **both** windows:

* it **RESCUES** trades that would have stopped out — each worth the stop distance **plus** the
  target distance (**+22.55** USD/trade on DEV, **+21.47** on TEST: nearly identical);
* it **CAPS** trades that would have run to the clock — each costing what the clock would have paid
  minus the target (**−4.83** USD/trade on DEV, **−8.42** on TEST).

**In pips, which is independent of the risk-based lot sizing:** the cap gives up **6.76 pips** per
capped trade on DEV and **10.75 pips** on TEST.

**The first candidate answer is REFUTED here.** "The clock exit was doing the work on TEST and
replacing it hurt there" is half-true and does not discriminate: the clock was the only winning leg
on **both** windows (DEV clock legs +5,708.25 against −6,315.51 of stops; TEST clock legs +3,172.16
against −3,285.44 of stops). And the rescue fires *at least as often* on TEST — measured rates:

| | DEV | TEST |
|---|---|---|
| rescued / stops | 96 / 523 = **0.184** | 55 / 295 = **0.186** |
| capped / clock exits | 332 / 400 = **0.830** | 163 / 183 = **0.891** |
| rescues per cap | 0.289 | **0.337** |

TEST did not lack rescues; its caps simply cost more.

## 4. THE ANSWER: it is not the volatility *mix* — it is the size of the move past a fixed target

The mirrored target is **1.5 × ATR**: it is denominated in **volatility**. The profit a breakout
offers is a **5-bar market move**. Two measurements settle the question.

**(a) The target tracks volatility; the clock payoff barely does.** Over the 495 capped trades, using
the EA's own geometry off the fills (`|stop − entry|` = 1.5 × ATR, so no bar-derived ATR is involved):

| correlation over the 495 capped trades | r |
|---|---|
| volatility vs **target distance** | **0.9958** (the target *is* volatility) |
| volatility vs **clock payoff** | **0.285** (spearman 0.246) |
| volatility vs **cap delta** | **−0.007** (spearman +0.011) |

and over the 151 rescued trades, **volatility vs rescue delta = 0.9765** — the rescue is worth
`stop + target` = **3 × ATR**, so it scales with volatility. So the rule's net is a
**volatility-proportional gain minus a roughly fixed pip toll**; the toll is what the cap is.

**(b) THE CONTROL — the window difference survives MATCHED volatility.** If TEST merely sat in a
quieter part of the distribution, the two windows would agree inside a volatility tercile. They do
not. Terciles of the EA's own volatility measure over the whole book:

| tercile (1.5 × ATR, pips) | window | n | delta / trade | **cap cost / trade** | cap rate | rescue rate |
|---|---|---|---|---|---|---|
| **low** 5.60–12.30 | DEV | 282 | −0.030 | **−4.82** | 0.923 | 0.180 |
| | **TEST** | 185 | **−0.527** | **−9.40** | 0.923 | 0.225 |
| **mid** 12.30–16.70 | DEV | 288 | **+0.862** | **−4.37** | 0.833 | 0.210 |
| | **TEST** | 179 | **−0.289** | **−7.44** | 0.913 | 0.164 |
| **high** 16.70–67.20 | DEV | 353 | **+0.867** | **−5.20** | 0.771 | 0.164 |
| | **TEST** | 114 | **−0.359** | **−8.49** | 0.816 | 0.154 |

**TEST loses inside every tercile, and the cap costs more per capped trade on TEST inside every
tercile.** The windows are not different because one was quieter — DEV's mean stop distance is
**16.63 pips** against TEST's **14.31**, a real difference that turns out *not* to be the cause.

What *is* different is how far a winner ran past the target:

| | DEV | TEST |
|---|---|---|
| mean target distance | 16.02 pips | **13.98 pips** |
| mean payoff the clock would have paid (capped trades) | 22.78 pips | **24.73 pips** |
| **clock payoff / target distance** | **1.42** | **1.77** |
| mean MFE of a capped trade (real H1 bars, pre-K4 holding window) | 40.52 pips | **40.79 pips** |
| upside forgone by the cap, mean | 24.15 pips | **26.58 pips** |

**The excursion is the same size in pips; the target is 2 pips closer on TEST; so the same rule
clips a bigger share of it.** That is the mechanism, and it is a property of the *market*, not of the
window label: a target that is a fixed fraction of volatility captures whatever fraction of the move
that regime happens to offer.

**So: the two windows reward the SAME exits, with different WEIGHTS.** Not a different exit doing the
work — the same cap, worth more or less depending on how far the breakout ran.

## 5. The one year that flipped — and the sample size

| year | rescued (gain/tr) | capped (cost/tr) | rescue/cap | **clock / target** | delta |
|---|---|---|---|---|---|
| 2019 | 24 (+15.94) | 78 (−4.90) | 0.308 | 1.650 | −9.09 |
| 2020 | 25 (+25.21) | 97 (−3.90) | 0.258 | 1.307 | +245.06 |
| 2021 | 23 (+17.33) | 86 (−2.18) | 0.267 | 1.258 | +211.13 |
| 2022 | 24 (+31.40) | 71 (−9.22) | 0.338 | 1.561 | +98.76 |
| **2023** | 29 (+24.09) | 86 (**−11.76**) | 0.337 | **1.954** | **−312.96** |
| 2024 | 26 (+18.55) | 77 (−4.68) | 0.338 | 1.501 | +122.94 |

**The two years with a negative delta are the two years with the highest clock/target ratio** (2023
at 1.954 and 2019 at 1.650); the four positive years are all ≤ 1.561. With **six** annual
observations that is a description, not a law — a descriptive sign test on the annual deltas gives
**4 of 6 positive, two-sided p = 0.6875**, i.e. **not significant at any conventional level**. The
honest reading of "the windows disagree" is that it is **within what six annual observations can
produce**, and the unit that carries it is **2023** — while **2024, also TEST, improved +122.94**.

## 6. What this is NOT

* **Not a claim that the fix is good.** The bot fails its gate on **both** windows (DEV −61.40, 2 of
  4 years positive against 3 required; TEST −303.30, 0 of 2 against 2 required). The verdict is
  `still-losing` and this unit does not change it.
* **Not a claim of an edge.** The K4 book's break-even win rate is 50.25 % against 49.11 % achieved.
* **Not a tuned result.** No threshold is proposed. The measurements above describe *why* the sign
  moves; acting on them (e.g. a target scaled to the *realised* excursion) would be a **new, tuned
  parameter** and is explicitly **not** taken. The one lever the earlier wave already spent
  (`MIN_ENTRY_HOUR = 16` in `respec/session_break.py`) stays spent.

## 7. K4's two defects, RE-CHECKED — and the answer is: do not change them

K4 measured two real defects and reported both as *worsening* the book, from its own LABELLED PORT:

1. the **clock's off-by-one** — `g_entryTime = signalTime` makes the bot hold `InpHoldBars − 1` = **5**
   bars, not the declared **6** (every clock exit is stamped at exactly 5.00 h: measured);
2. **198 entries stamped at hour 16** in a book whose declared session is `[8,16)` — the session is
   tested on the **signal** bar, not the entry bar (measured, §7b).

**7a. The re-check, per window, with K4's own instrument.** The port is re-implemented here with the
two defects as switches and **validated against K4's recorded port numbers first** — it reproduces
them exactly (`−22.04` target-off, `+160.42` target-on; gap **0.00** on both), so the switches are
the same defects K4 measured. Measured **per window**:

| variant (target ON = the shipped rule) | ALL | DEV | TEST |
|---|---|---|---|
| shipped (5 bars, signal-bar gate) | +160.42 | +23.15 | +137.26 |
| **clock corrected to the declared 6 bars** | **+191.83** | +20.10 | +171.73 |
| **session gated on the entry bar** | **+49.92** | −187.54 | +237.45 |
| both corrected | +161.07 | −110.98 | +272.05 |

| delta vs shipped | ALL | DEV | TEST |
|---|---|---|---|
| clock corrected | **+31.41** | −3.05 | **+34.47** |
| entry-bar session gate | **−110.50** | **−210.69** | **+100.19** |
| both corrected | +0.65 | −134.13 | +134.79 |

**K4's claim does not reproduce uniformly, and that is the finding.** With the target ON (the shipped
bot) the **clock correction IMPROVES the six years by +31.41 and TEST by +34.47**, and nudges DEV
down by 3.05 — K4's "worse" was measured in the **target-OFF** configuration (−22.04 → −79.20), which
is not the bot that ships. The **session gate is worse over six years and on DEV (−210.69) but better
on TEST (+100.19)**. Neither defect is uniformly worse, so **neither is "clearly right" to change,
and the EA is unchanged** — which is also what the mandate requires.

The port omits the spread and the risk governor, and its ATR is inflated (§8), so these are
**STRUCTURE**, not P&L: the tester grids remain the measurement.

**7b. The hour-16 entries, from the realised book (tester fills, not the port):**

| hour | n | in `[8,16)` | pre-K4 net | K4 net | delta | DEV | TEST |
|---|---|---|---|---|---|---|---|
| 12 | 551 | yes | +148.14 | −352.06 | **−500.20** | −116.42 | −383.78 |
| 13 | 278 | yes | −93.99 | +59.47 | +153.46 | +102.18 | +51.28 |
| 14 | 194 | yes | −463.83 | −107.36 | +356.47 | +210.39 | +146.08 |
| 15 | 180 | yes | −413.88 | −114.33 | +299.55 | +314.67 | −15.12 |
| **16** | **198** | **NO** | **+103.02** | **+149.58** | **+46.56** | +35.04 | +11.52 |

**The 198 out-of-session entries are real and they were PROFITABLE before the fix (+103.02) and after
it (+149.58).** They are a genuine gate defect — an entry the declared session forbids — but they are
not a *loss* the book is carrying, which is why removing them is not obviously right. Note also that
the hour-12 bucket, which *is* in session, is the one that costs the most (−500.20).

## 8. CROSS-MODULE FINDING — the H1 series every Python port resamples is corrupt at the day boundary

`session_break.load_h1_bars` resamples the terminal's M1 `.hcc` history into H1 bars; **every Python
port in this programme** (G4's, K4's, this unit's) takes its bars and its ATR from that series. The
terminal's **own** H1 chart is exported to `respec/data/eurusd_h1_bars.csv`, so the two can be
compared bar for bar:

| | measured |
|---|---|
| bars compared | 37,320 |
| bars disagreeing by more than 5 pips | **1,222** |
| **hours of those bars** | **{0: 1222} — every one at hour 00** |
| worst single-bar disagreement | **248.1 pips** (2020-03-19 00:00) |
| worst disagreement inside the trading window 08–21 | **0.000 pips** |
| the port's 14-bar ATR (mean) | **14.532 pips** |
| the port's ATR with the largest true range dropped | **10.432 pips** |
| the EA's own ATR, recovered from the recorded fills (`|stop − signal close| / 1.5`) | **10.464 pips** |
| ratios | **1.3888 / 0.9969** |

The resample carries, in the 00:00 bucket, a bar whose high/low span the whole day; the terminal's own
H1 chart does not. **Consequence: every port ATR is inflated ~1.39×**, which inflates the port's stop
and target distances and is why the port's *levels* sit away from the tester's. Dropping the single
largest true range reproduces the EA's own ATR to **0.6 %**.

**NOT FIXED HERE** — `session_break.py` belongs to another unit and every port number in the
programme reads from it. This unit's own volatility measure is taken from the **Orders table**
instead, and its path analysis uses **only hours 08–21**, where the discrepancy is measured at
**0.000 pips**. The tester grids — this unit's primary evidence — are unaffected.

## 9. What is NOT measured / not claimed

* **M15** — the spec timeframe — is **NOT MEASURED**; every number is H1 (labelled deviation).
* **What the book was run on is INFERRED, not read.** The reports carry no model field; what they do
  carry is **37,221 H1 bars and 8,783,606 ticks** across the six years — **236.0 ticks per H1 bar ≈
  3.93 ticks per M1 bar** — and the run scripts set `Model=1`. That density is the signature of a
  **bar-based** tester pass, not "every tick based on real ticks" (which on EURUSD would carry two
  orders of magnitude more ticks). This is **labelled as an inference from the report's own counts**
  and it is a correction to the phrase "real-tick model" used in the sibling K4 write-up. **No number
  in this unit depends on it** — every fill quoted is the tester's own either way.
* **No tester run was made by this unit.** All fills are read from the two recorded grids; the
  defect re-check is a labelled port.
* **No year is missing** from either grid; had one been absent it would be reported MISSING, never as
  a losing year.
* **The volatility mechanism is a description over 1,401 trades and 6 years** — the correlations are
  pinned, but no causal law is claimed and **no parameter is proposed**.
* **The sign test is descriptive**: 4 of 6, p = 0.6875. It is not evidence of a regime, only of how
  little six annual observations can establish.
* **`beats_alternative` is not re-litigated** — K4's TEST gap to buy-and-hold (−0.06 pp) is not this
  unit's question and is unchanged.
* The G4 **close-order fix is NOT reverted** (the close names its position) and is re-asserted as a
  test.

## 10. Reproduce

```bash
cd ~/knowledge/mql5-bots
bash ~/knowledge/mt5-install/compile_mql5.sh mql5/Apex_SessionBreak.mq5   # Result: 0 errors, 0 warnings
PYTHONPATH=src:. /usr/bin/python3 -m mql5bots.respec.f3_session_break        # full report
PYTHONPATH=src:. /usr/bin/python3 -m mql5bots.respec.f3_session_break --json # write out/wave_system/F3.json
/usr/bin/python3 -m pytest tests/test_f3_session_break.py                    # this unit's tests
/usr/bin/python3 -m pytest                                                   # the FX suite
```

**The FX suite stays green:** `2181 passed, 6 skipped, 1 xfailed, 0 failed` (log
`out/wave_system/F3_fx_suite.txt`). The pre-existing **1994** are green; the rise above it is this
unit's 41 tests plus sibling units' concurrent additions. **0 failed** either way.

**Compile (mandatory, clean) — the source is UNCHANGED by this unit:**

```
$ md5 mql5/Apex_SessionBreak.mq5
  ab6fa6f95a53bd0cf67ded20302f03aa      # mtime 2026-10-14 20:09 = the WAVE_FIX3 K4 build
$ bash ~/knowledge/mt5-install/compile_mql5.sh mql5/Apex_SessionBreak.mq5
   Result: 0 errors, 0 warnings, 882 ms elapsed, cpu='X64 Regular'
 ok  compiled: 0 errors, 0 warnings -> Apex_SessionBreak.ex5 ( 20K)
```

## 11. Evidence on disk

| Path | What it is |
|---|---|
| `src/mql5bots/respec/f3_session_break.py` | this unit's analysis: pairing, transition matrix, per-year decomposition, path, volatility mechanism, matched-volatility control, defect re-check, bar-series finding |
| `out/wave_system/F3.json` | the MANDATORY machine-readable record |
| `out/wave_system/f3_run.txt` | the full report as run |
| `out/wave_system/F3_fx_suite.txt` | the FX suite run, green |
| `tests/test_f3_session_break.py` | the unit's tests, every finding pinned (41 tests) |
| `mql5/Apex_SessionBreak.mq5` | **unchanged by this unit** — compiles `Result: 0 errors, 0 warnings` |
| `out/wave_fix3/k4_reports/modified/` · `out/wave_fix2/g4_reports/fixed/` | the two books, read and never rewritten |
| `src/mql5bots/respec/data/eurusd_h1_bars.csv` | the terminal's own H1 export, the reference for §8 |

**Verdict, unchanged: `still-losing`.** This unit explains the disagreement between the windows; it
does not make the bot launchable. DEV −61.40 (gate False) and TEST −303.30 (gate False) stand.
