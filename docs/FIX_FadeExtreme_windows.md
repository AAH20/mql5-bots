# F1 — `Apex_FadeExtreme`: why do DEV and TEST DISAGREE?

**Unit:** F1 · **Bot:** `Apex_FadeExtreme` (EURUSD, H1) · **Owner files:**
`mql5/Apex_FadeExtreme.mq5` *(unchanged)*, `src/mql5bots/respec/f1_fade_extreme.py`,
`docs/FIX_FadeExtreme_windows.md`, `tests/test_f1_fade_extreme.py`, `out/wave_system/F1.json`

| | |
|---|---|
| **The question** | it beats buy-and-hold on TEST by **+9.24 pp** with the TEST gate PASSING, but DEV **fails** (1/4 years, −232.73). Why do the two windows disagree? |
| **The answer** | **a WINDOW ARTEFACT over a book whose yearly sign is a coin flip** — the gate's year-count clause turns the placement of the boundary into a guaranteed disagreement |
| **Is it a regime difference?** | **No** — the independent regime measures do not separate the winning years from the losing years |
| **Is it a coin flip near break-even?** | **Yes** — the window difference is not statistically significant (permutation **p = 0.11**) |
| **Is it a fixable defect?** | **No** — nothing is tuned; no `.mq5` is changed |
| **Compile (of the UNCHANGED EA)** | `Result: 0 errors, 0 warnings, 1107 ms elapsed, cpu='X64 Regular'` |
| **Frozen fixes** | G1 same-hour block **preserved**; K3 cross-hour block **present** — neither is reverted |

---

## 1. The disagreement, restated exactly

The book under analysis is the **K3-fixed realised book** (the state that ships with the G1 and K3
fixes; both are preserved verbatim here). Per year:

| year | trades | realised net $ | avg/trade | hit % | break-even hit % | geometric-fair hit % | implied spread (pips) | mean ATR (pips) |
|---|---|---|---|---|---|---|---|---|
| 2019 | 410 | −122.74 | −0.2994 | 35.12 | 37.00 | 37.01 | 0.651 | 10.01 |
| 2020 | 393 | −298.80 | −0.7603 | 34.86 | 37.98 | 39.74 | **2.465** | 15.80 |
| 2021 | 518 | −1.71 | −0.0033 | 39.77 | 39.79 | 42.72 | 1.193 | 11.69 |
| 2022 | 396 | **+190.52** | 0.4811 | 37.63 | 36.19 | 38.26 | 0.431 | 18.97 |
| 2023 | 511 | **+539.63** | 1.0560 | 40.70 | 35.92 | 38.87 | **−0.896** | 13.77 |
| 2024 | 446 | **+59.89** | 0.1343 | 36.32 | 35.56 | 40.93 | 1.716 | 10.99 |
| **6y** | **2 674** | **+366.79** | 0.1371 | 37.62 | 36.97 | 39.71 | 0.919 | — |

| window | trades | realised net $ | positive years | gate |
|---|---|---|---|---|
| **DEV 2019-2022** | 1 717 | **−232.73** | **1/4** (need 3) | **FAIL** |
| **TEST 2023-2024** | 957 | **+599.52** | **2/2** | **PASS** |

Both windows **beat buy-and-hold** on their own axis (DEV −2.33 % vs B&H −6.53 %, **+4.21 pp**;
TEST +6.00 % vs B&H −3.25 %, **+9.24 pp**). So DEV "fails" is **only** the gate's *years-positive*
clause and a net of −232.73 — not a loss to the alternative.

---

## 2. The answer: the boundary cuts a winning run, and the gate forces the rest

**The positive years are exactly the last three — 2022, 2023, 2024.** The sign sequence is
`− − − + + +`: the whole three-year losing run (2019-2021) then a three-year winning run
(2022-2024). The DEV/TEST boundary is at **2022/2023** — *inside* the winning run. It does **not**
separate two regimes; it splits one winning run:

- **DEV (2019-2022)** = the whole losing run **+ the first winning year** → **1 of 4** positive.
- **TEST (2023-2024)** = the last two winning years → **2 of 2** positive.

Because only **3 of 6** years are positive and TEST requires **2/2**, **every** placement of the
boundary that passes TEST leaves DEV with exactly 1 of 4. Enumerating all **C(6,4) = 15** ways to
place the boundary against the observed yearly nets:

> **3 of 15** boundaries pass TEST — and **all 3** fail DEV. They are exactly the 3 whose TEST takes
> two of the three positive years (TEST ∈ {{2022,2023},{2022,2024},{2023,2024}}).

**The disagreement is arithmetic, not a difference between the windows.** It is a property of (a)
the book having exactly three positive years, (b) those three years being contiguous and last, and
(c) the boundary falling inside that run.

*(The same disagreement is present one wave earlier: the **pre-K3 / G1-fixed** book is also
DEV-fail / TEST-pass. The **unmodified** book failed **both** gates. So the K3 fix moved which years
are positive but did not create the disagreement — it is a property of the book and the boundary.)*

---

## 3. The difference is not statistically significant

| test | result | reading |
|---|---|---|
| per-trade mean, DEV | −0.1355 USD, **t = −0.35** | indistinguishable from zero |
| per-trade mean, TEST | +0.6265 USD, **t = +1.35** | indistinguishable from zero |
| difference of means | 0.7620 USD, se 0.6016, **t = 1.27** | a ~1.3σ event |
| **two-sample permutation** (2 674 realised trades, 20 000 draws) | observed net gap **832.25**, **p = 0.1104** | **not significant at 5 %** |
| **year bootstrap** (resample the 6 yearly nets) | P(TEST 2/2) = **0.255**; P(DEV fail **and** TEST pass) = **0.176** | the disagreement is a *common* outcome of one coin-flip book |

The yearly net is itself a coin flip: mean **+61.13** on sd **280.0** = **0.22 σ** from zero.

**And the window is underpowered.** Resolving the observed 0.7620 USD/trade gap at 2 σ needs
**≈ 3 151** trades per window; TEST has **957** — about **3.3×** too few. Neither window can decide
whether the bot has an edge, because on six years it does not have one to decide.

**Two single years carry the whole picture.** Drop 2020 (the one clearly adverse year: implied
spread **2.465 pips**) and **DEV is +66.07**, not −232.73. TEST's +599.52 is **90.0 %** the single
year 2023 (implied spread **−0.896 pips**, the only year the fade beat a fair bet). The two most
extreme years straddle the boundary.

---

## 4. The candidates, each tested — and what was rejected

### (a) A persistent regime difference — **REJECTED**

The regime is measured **on the bars**, independently of the book, so it cannot be circular: H1
return volatility, lag-1 autocorrelation, the Lo-MacKinlay variance ratio, and the mean
reversion-favourable move after an `|z|>2.5` extreme bar.

| | winning years (2022-2024) | losing years (2019-2021) |
|---|---|---|
| sd H1 return (bp) | **10.40** | 8.03 |
| lag-1 autocorrelation | **−0.0253** | −0.0182 |
| variance ratio VR(24) | **0.917** | 0.901 |
| 48 h reversion-favourable move (pips) | +2.91 | −1.42 |

The regime measures **do not separate the years with the right sign**. The bot's **best** year (2023)
is the **most trending** year by VR(24) — the only year **> 1** — and the only year with a
**non-negative** lag-1 autocorrelation; a fade should *dis*favour both. The winning years are the
*higher*-volatility years. The one field leaning the right way (the 48 h reversion move) differs by
4.3 pips, well inside the same field's between-year spread (sd ≈ 7.9 pips). **No regime separates
the winning window from the losing one — the signature of a zero-edge book.**

### (b) A spread/volatility shift — **REJECTED**

The **recorded** EURUSD spread (from the same `.hcc` M1 history the tester ran on) versus the
**implied** spread the realised hit rate needs to be a fair bet:

| year | recorded spread (pips) | implied spread (pips) |
|---|---|---|
| 2019 | **0.599** (highest recorded) | **0.651** (lowest implied) |
| 2020 | 0.298 | **2.465** (highest implied) |
| 2021 | 0.160 | 1.193 |
| 2022 | 0.217 | 0.431 |
| 2023 | 0.212 | −0.896 |
| 2024 | 0.339 | 1.716 |

The recorded spread is **roughly flat** — range **0.44 pips** — and **does not track** the implied
spread, whose range is **3.36 pips**. 2019 has the *highest* recorded spread and the *lowest*
implied; 2020 a *lower* recorded spread and the *highest* implied. **The variation is the SIGNAL's
realised deviation from a fair bet, not a cost change** — the spread/volatility ratio is not the
driver.

### (c) A small-sample effect — **ACCEPTED, and it is the mechanism**

DEV's gate needs **3 of 4** positive years; TEST's needs **2 of 2**. Both are coin-flip detectors on
a book whose per-year sign is a coin flip. Resampling the six observed yearly nets: **P(TEST passes)
= 0.255** and **P(DEV fails while TEST passes) = 0.176** — the observed disagreement is the common
case. And with only 957 trades in a 2-year window against a ~3 151-trade requirement, the window
cannot resolve the question either way.

### (d) A genuinely marginal edge straddling break-even — **ACCEPTED, and it is the ground truth**

The bot's own measured identity is **a fair bet minus the spread** (K3, §4): realised hit rate
**37.62 %** against a **36.97 %** break-even and a **39.71 %** geometric-fair rate — implied spread
**0.919 pips**, a realistic EURUSD retail spread. With a ~zero edge and a ~1.5-σ-per-window noise
band, the two windows *must* be expected to land on opposite sides of break-even roughly as often as
they did.

---

## 5. What this is NOT

- **Not tuned away.** No parameter and no rule is changed; this unit modifies **no `.mq5`** and
  searches no threshold. The G1 and K3 fixes are preserved verbatim.
- **Not a claim of profitability.** The verdict is `window-artefact over a coin-flip book`; the bot
  is **not** launchable and is not reported as one.
- **Not a claim that TEST is the truth.** TEST is two years and 90 % of its net is one year (2023);
  the DEV-fail/TEST-pass pattern is present one wave earlier and the unmodified book failed both
  gates. The window is a boundary, not an oracle.

---

## 6. The honest bottom line

**DEV and TEST disagree because the window boundary lands inside a three-year winning run in a book
whose yearly sign is a coin flip, and the gate's year-count clause converts that placement into a
forced disagreement — not because the two windows contain different regimes or different costs.**
The window difference is not statistically significant (p = 0.11); DEV's failure is a single adverse
year (2020) away from a positive net; TEST's pass is 90 % one year (2023); and neither window is
large enough to resolve the bot's ~zero edge. That is a publishable finding, and it is stated as one.

---

## 7. Required disclosure

**No window in this programme is virgin.** DEV (2019-2022) and TEST (2023-2024) have both been read
by earlier waves, and TEST is only **two years** — which is exactly the small-sample problem this
unit measures. The protocol is a **discipline**, not a claim of uncontaminated out-of-sample data.
The book is the K3-fixed realised book; no window is re-run and no EA is modified.

**`None` means NOT MEASURED, never 0.** No Strategy Tester grid was started by this unit — the K3,
pre-K3 (G1) and unmodified grids are **read**, not re-run.

---

## 8. Reproduce

```bash
cd /Users/ahmedhassan/knowledge/mql5-bots
# the whole analysis + the record (writes out/wave_system/F1.json)
PYTHONPATH=src:. /usr/bin/python3 -m mql5bots.respec.f1_fade_extreme

# the contract
/usr/bin/python3 -m pytest tests/test_f1_fade_extreme.py -ra

# the UNCHANGED EA still compiles (F1 changes no .mq5)
bash ~/knowledge/mt5-install/compile_mql5.sh mql5/Apex_FadeExtreme.mq5
```
