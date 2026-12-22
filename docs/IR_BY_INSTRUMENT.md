# IR BY INSTRUMENT — each bot's information ratio on FX beside its information ratio on US500

**Generated: 2026-10-20 | Grounding: verified against the repo at `/Users/ahmedhassan/knowledge/mql5-bots/`**

**Unit U2, WAVE_US500.** This unit compares. It runs no backtest and measures nothing new; every
information ratio below is read out of a record that already holds it, and each figure names that
record.

---

## 0. The answer to the question, stated first

**The comparison is BLOCKED on U1. No bot has a US500 information ratio, so no bot can be said to
improve or to get worse on that instrument, and no gap exists for any of the six.**

`out/wave_us500/U1.json` did not exist when this unit ran. That is an **ABSENCE OF A MEASUREMENT**
— not a zero, not a bot failure, and not evidence about US500 either way. Every US500 cell in
§3 is `NOT MEASURED` and every gap is `None` (`-`, never `0.0000`).

**U1 is in flight, and that is not a measurement either.** At the time of this run
`out/wave_us500/probe/` held **6 one-year US500 H1 probe reports** (`FadeExtreme_US500_H1_2010`,
`2015`, `2016`, `2017`, `2018`, `2020`) and no `U1.json` (FETCHED: directory listing, 09:48).
Those probe runs carry **no buy-and-hold comparator on their window**, so they supply no
information ratio and **none of them is used in any table here**. They are recorded so the absence
is read as *"not yet measured"* rather than as *"measured and empty"*.

What is complete and recorded here is the **FX side**: six bots, three symbols, **28 measured years
on EURUSD and GBPJPY and 23 on XAUUSD**, with every bot's IR against buy-and-hold on the identical
window (FETCHED: `out/wave_alpha/A2.json`; horizon FETCHED: `out/wave_30y/Y1.json`).

The comparison becomes answerable the moment U1 lands a per-bot IR **whose window can be matched to
the FX one**. `tools/ir_by_instrument.py` will fill both columns and compute the gaps on its next
run; until then the cross-instrument answer is NOT MEASURED.

---

## 1. What is being compared, and on what

| property | value | label |
|---|---|---|
| FX feed | MT5 Strategy Tester `Model=1` — 1-minute OHLC, **bar-modelled, not a tick feed** | FETCHED (`out/wave_30y/Y1.json`) |
| FX leverage / deposit | 1:1, 10,000 USD, `Optimization=0` (no parameter search) | FETCHED (`out/wave_30y/Y1.json`) |
| FX cost charged | **22.185 bps** per position change (`SpreadImpactModel @ $1M notional`) | FETCHED (`out/wave_alpha/A2.json: cost_model`) |
| FX cost, note | the tester's own spread is already inside the fills, so the 22.185 bps overlay is an **additional** stress, not the total cost | FETCHED (`A2.json: cost_model.applied_to`) |
| FX IR definition | active return against **buy-and-hold of the bot's own symbol on the identical window** | FETCHED (`A2.json: ir_vs_buyhold`) |
| FX window | EURUSD 1999..2026, GBPJPY 1999..2026, XAUUSD 2004..2026 — the record holds **year bounds** | FETCHED (`A2.json: per_bot.*.first_year/last_year`), cross-checked against `Y1.json` |
| US500 feed / cost / window | — | **NOT MEASURED** (U1 absent) |

**Bar modelling understates cost, so every FX figure below is optimistic in the direction that
flatters the bot** — the honest feed would make the negative IRs more negative, not less.

### The two axes of comparability, and which one blocks

An information ratio is comparable only to another IR measured on:

1. **the same window** — and this is a **hard blocker** in this unit's tooling;
2. **the same cost basis** — a soft blocker: recorded as a `CONFOUND` on the row, because a gap
   across 22.185 bps and, say, 41 bps mixes an instrument effect with a cost effect and a reader
   has to be told which one is inside the number.

The guard against axis 1 is a **raising function**, not a note in this document:

```
ir_gap(fx, us500)  ->  raises IncomparableWindowError when the two windows differ
```

A mismatch therefore cannot produce a number at a call site. The report records the pair as
`NOT COMPARABLE` with both windows named and the length ratio given. This is §5's defect, and it is
structural here because a documentary rule has already failed five times in this programme.

---

## 2. The FX side, per bot (FETCHED)

Per-bot, never averaged across bots. The cost columns are three overlays on the same 28/23-year
run, so they are the same measurement re-priced — not three different windows.

| bot | symbol / TF | window (year bounds) | IR vs buy-and-hold @ **22.185 bps** | IR @ 5 bps | IR @ 0 bps overlay | net @ 22.185 bps | buy-and-hold return | positive years |
|---|---|---|---|---|---:|---:|---:|---:|
| `Apex_ExecutionAC` | EURUSD H1 | 1999..2026 | **-1.4059** | -1.1864 | +0.1876 | -34,380.52 | -4.61% | 12/28 |
| `Apex_FadeExtreme` | EURUSD H1 | 1999..2026 | **-6.1766** | -2.7737 | -0.4031 | -423,346.05 | -4.61% | 5/28 |
| `Apex_GoldTrend` | XAUUSD H4 | **2004..2026** | **-2.9617** | -1.4681 | -0.9130 | -90,547.22 | +291.06% | 11/23 |
| `Apex_QuoteLadder` | EURUSD H1 | 1999..2026 | **NOT MEASURED** | — | — | NOT MEASURED | — | 0/28 |
| `Apex_SessionBreak` | EURUSD H1 | 1999..2026 | **-7.6467** | -1.9597 | -0.2396 | -216,670.17 | -4.61% | 7/28 |
| `Apex_VolExpansion` | GBPJPY H1 | 1999..2026 | **-0.2901** | -0.1037 | -0.0435 | -13,287.04 | +12.98% | 14/28 |

FETCHED: `out/wave_alpha/A2.json` (`ir_vs_buyhold`, `net_usd`, `buyhold_total_return`),
`out/wave_30y/Y1.json` (`positive_year_ratio`).

**`Apex_QuoteLadder` is NOT MEASURED, and it is the row most likely to be misread.** The EA opened
**0 trades in all 28 measured years**, with full data present (6,151 bars in 1999). An empty book is
not a P&L of zero and it is not an IR of zero: there is no return series to form a ratio from. Its
US500 IR would be equally absent unless U1 reports trades (FETCHED: `A2.json: not_measured_rule`;
`Y1.json: exclusions.zero_trades_is_NOT_MEASURED`).

### Three facts in that table that matter more than the ranking

- **The benchmark on EURUSD was flat, and the bots still lost to it.** Buy-and-hold of EURUSD over
  1999-2026 returned **-4.61%**. Three bots measured IR of -1.41, -6.18 and -7.65 against a control
  that went nowhere. On that symbol the usual defence — "buy-and-hold in a bull market is
  unbeatable" — does not apply, because there was no bull market to be beaten by.
- **Removing the entire cost overlay does not produce a positive IR for four of the five bots that
  have a return series.** At the **0 bps overlay** — the tester's own fills only, no additional cost
  stress — the IRs are -0.4031, -0.9130, -0.2396 and -0.0435, with one positive at **+0.1876**
  (ExecutionAC). (`Apex_QuoteLadder` has no value at any overlay: 0 trades, NOT MEASURED.) So cost is
  not what turns these ratios negative; it widens a negative that is already there.
- **The fleet already spans three instruments and one of them trends.** XAUUSD is a metal with fat
  tails and a trend, not a mean-reverting FX major. `Apex_GoldTrend` is a Donchian breakout and it
  measured **-2.9617 over 23 years** there. Coarse, but it is the closest prior this programme has
  to the US500 hypothesis, and it is not encouraging.

---

## 3. Per-bot comparison: FX against US500

One table per bot, as required. The FX row is FETCHED; the US500 row is NOT MEASURED; the gap is
`-`. **No bot is named as improving, because no bot has a US500 measurement to improve on.**

### 3.1 `Apex_ExecutionAC` — EURUSD H1 on FX

| side | instrument | IR vs buy-and-hold | window measured | cost basis | label |
|---|---|---:|---|---:|---|
| FX | EURUSD H1 | **-1.4059** | 1999..2026 (year bounds, 28 y) | 22.185 bps | FETCHED `out/wave_alpha/A2.json` |
| US500 | — | **NOT MEASURED** | NOT MEASURED | — | NOT MEASURED — U1 absent |
| **gap (US500 - FX)** | — | **-** | — | — | NOT COMPARABLE |

**Comparability: NOT MEASURED.** The US500 side carries no information ratio, so no gap exists.

### 3.2 `Apex_FadeExtreme` — EURUSD H1 on FX

| side | instrument | IR vs buy-and-hold | window measured | cost basis | label |
|---|---|---:|---|---:|---|
| FX | EURUSD H1 | **-6.1766** | 1999..2026 (year bounds, 28 y) | 22.185 bps | FETCHED `out/wave_alpha/A2.json` |
| US500 | — | **NOT MEASURED** | NOT MEASURED | — | NOT MEASURED — U1 absent |
| **gap (US500 - FX)** | — | **-** | — | — | NOT COMPARABLE |

**Comparability: NOT MEASURED.** No US500 IR exists. Note for the reader who reaches for the one
existing US500 run of this bot (§4): that run is **one year**, and a one-year window against a
28-year one is **14x apart** — `NOT COMPARABLE`, gap `-`.

### 3.3 `Apex_GoldTrend` — XAUUSD H4 on FX

| side | instrument | IR vs buy-and-hold | window measured | cost basis | label |
|---|---|---:|---|---:|---|
| FX | XAUUSD H4 | **-2.9617** | **2004..2026** (year bounds, 23 y) | 22.185 bps | FETCHED `out/wave_alpha/A2.json` |
| US500 | — | **NOT MEASURED** | NOT MEASURED | — | NOT MEASURED — U1 absent |
| **gap (US500 - FX)** | — | **-** | — | — | NOT COMPARABLE |

**Comparability: NOT MEASURED.** This is the one bot whose FX window is **23 years, not 28** — gold's
history begins in 2004. Any US500 window shorter than 2004..2026 is a second mismatch on top of the
instrument change.

### 3.4 `Apex_QuoteLadder` — EURUSD H1 on FX

| side | instrument | IR vs buy-and-hold | window measured | cost basis | label |
|---|---|---:|---|---:|---|
| FX | EURUSD H1 | **NOT MEASURED** | 1999..2026 (year bounds) — 0 trades in all 28 | 22.185 bps | NOT MEASURED — empty book |
| US500 | — | **NOT MEASURED** | NOT MEASURED | — | NOT MEASURED — U1 absent |
| **gap (US500 - FX)** | — | **-** | — | — | NOT COMPARABLE, twice over |

**Comparability: NOT MEASURED on both sides.** This row has **no ratio on either instrument**. The
0 trades figure is the finding: the EA's quoted ladder is an absolute price-unit constant
(`spread = 1.290770`), which is a sane fraction of price only on the price scale its reference data
has, and on EURUSD the touch test never fires (FETCHED: `out/wave_polish/H1.json`;
`docs/SOLVED_AND_WHAT_WE_LEARNED.md` item 2). It did fill **529 trades** on US500 D1 (§4) — a trade
count, which is not a result and carries no IR.

### 3.5 `Apex_SessionBreak` — EURUSD H1 on FX

| side | instrument | IR vs buy-and-hold | window measured | cost basis | label |
|---|---|---:|---|---:|---|
| FX | EURUSD H1 | **-7.6467** | 1999..2026 (year bounds, 28 y) | 22.185 bps | FETCHED `out/wave_alpha/A2.json` |
| US500 | — | **NOT MEASURED** | NOT MEASURED | — | NOT MEASURED — U1 absent |
| **gap (US500 - FX)** | — | **-** | — | — | NOT COMPARABLE |

**Comparability: NOT MEASURED.** This bot's premise is the **session open**, which is the single
premise most exposed to a change of instrument: an equity index has a cash session and an overnight
gap, while EURUSD is 24x5 continuous. Whether that premise survives is exactly what U1 would
measure, and it is NOT MEASURED.

### 3.6 `Apex_VolExpansion` — GBPJPY H1 on FX

| side | instrument | IR vs buy-and-hold | window measured | cost basis | label |
|---|---|---:|---|---:|---|
| FX | GBPJPY H1 | **-0.2901** | 1999..2026 (year bounds, 28 y) | 22.185 bps | FETCHED `out/wave_alpha/A2.json` |
| US500 | — | **NOT MEASURED** | NOT MEASURED | — | NOT MEASURED — U1 absent |
| **gap (US500 - FX)** | — | **-** | — | — | NOT COMPARABLE |

**Comparability: NOT MEASURED.** This is the closest to zero of the six (-0.2901), so it is the bot
whose sign a different instrument could most plausibly flip — and it is also the bot with the
**fewest trades (433 over 28 years)**. A ratio that near zero on that few trades is a coin flip with
a spread against it, and it must not be read as "nearly an edge".

---

## 4. What the existing US500 runs do and do not supply

US500 has been **run** before in this programme. It has never been **measured for IR**. Both
existing runs are below so that nobody quotes one of them as if this question were already
answered.

| run | bot | symbol / TF | window | trades | tester net | IR recorded | buy-and-hold comparator |
|---|---|---|---|---:|---:|---|---|
| `out/wave_polish/H1.json` | `Apex_QuoteLadder` | US500 D1 | **2024.01.01..2025.12.31 (2 y)** | 529 | +691.02 | **none** | **none** |
| `out/wave_polish/H4.json` | `Apex_FadeExtreme` | US500 D1 | **2024.01.01..2024.12.31 (1 y)** | 694 (fixed) / 0 (unfixed) | +683.47 (fixed) | **none** | **none** |

FETCHED: `out/wave_polish/H1.json`, `out/wave_polish/H4.json`, and the report itself
`out/wave_polish/H1_us500_d1_2024_2025.htm` (`Bars: 479`, `Ticks: 2495459`,
`History Quality: 91%`).

**Neither can be turned into an information ratio by this unit, for three independent reasons:**

1. **No buy-and-hold series was recorded** for either window. An IR against buy-and-hold needs the
   benchmark's return on the identical window; subtracting an invented benchmark return would be
   fabrication, not measurement.
2. **The windows are 1 and 2 years against a 28-year FX window** — a 14x and 28x mismatch. Even with
   a comparator, those pairs would be `NOT COMPARABLE` and would get no gap.
3. **They are D1 runs; the FX fleet ran H1/H4.** Different bar granularity is a third difference, on
   a series where the annualisation factor has to be derived from the bars.

Both records say so themselves: H4 carries `no_performance_claim` stating the 683.47 is the tester's
raw output and that the evidence the unit needed was the **trade count** (0 → 694) and the retcode
(10030: 87,052 → 0), not a return.

**These runs do tell U1 one useful thing:** US500 serves ~479 D1 bars over 2024-2025 at **91%
history quality**, which is a shallower quality figure than EURUSD's 100%. The full history probe is
U1's job; this unit does not extend it.

---

## 5. The defect this unit is built around

The programme has shipped the same defect — **comparing IRs from different windows** — five times.
The repo holds a live demonstration of how easy it is:

`out/wave_fix3/K3.json` (`Apex_FadeExtreme`) carries `information_ratio: {k3: 0.1768, pre_k3:
-0.1924}`. Those are measured on **DEV 2019-2022 / TEST 2023-2024** — a **two-year** test window. The
28-year FX record for the same bot is **-6.1766**. Reading `0.1768` beside `-6.1766` would look like
a rescue, and it is not the same bot on the same window: it is a **re-specified** rule on a **2-year**
window. (FETCHED: `out/wave_fix3/K3.json`, `K4.json`, `K2.json` — all three units record DEV
2019-2022 / TEST 2023-2024.)

**Those fix3 measurements are excluded from this document entirely**, for two separate reasons the
brief makes binding — the rule was changed (no re-parameterisation), and the window differs (no
cross-window comparison). They are named here only so a later reader does not lift one into the
US500 column.

---

## 6. Is the instrument the binding constraint, or the rule?

**On the evidence that exists: the rule. On the evidence that does not exist yet: the instrument is
untested, not excluded.** Both halves of that sentence are load-bearing, and the first is INFERRED
while the second is a plain NOT MEASURED.

**Why the instrument is not the binding constraint (INFERRED, from FETCHED numbers):**

1. **Three instruments, one verdict.** The six bots already span EURUSD, GBPJPY and XAUUSD across 28,
   28 and 23 measured years. Every bot that produced a return series measured a **negative** IR
   against buy-and-hold on its own instrument. The failure is not confined to one symbol's character.
2. **The control was flat where the loss was largest.** On EURUSD, buy-and-hold returned **-4.61%**
   over 28 years. ExecutionAC, FadeExtreme and SessionBreak lost to *that*. There is no bull market
   in that comparison to explain the shortfall.
3. **Cost is not the cause either.** Strip the whole 22.185 bps overlay — leave only the tester's own
   fills — and **four of the five bots with a return series are still negative**, the best being
   +0.1876. So the sign is not a cost artefact, and removing cost would not have rescued the fleet.
4. **The closest existing analogue to the US500 hypothesis failed.** `Apex_GoldTrend` is a Donchian
   breakout — the "breakout rule on an instrument that trends" of the brief's own table — and gold is
   a trending, fat-tailed metal. Its measured IR over 23 years is **-2.9617**.

**Why the instrument is nonetheless not excluded (NOT MEASURED):** an equity index is not gold. US500
has a cash session, overnight gaps and an index-level drift that no FX pair has, and
`Apex_SessionBreak`'s premise is specifically about a session open. Nothing in the FX record bears
on that, and this unit will not pretend otherwise.

**The decision rule, so the answer is not a matter of taste once U1 lands:**

| US500 outcome on a window matched to the FX one | what it would establish |
|---|---|
| IR > 0 for a bot, on a matched window, at that instrument's measured cost | the instrument was a real constraint for **that bot** — and the bot still faces the full gate (deflation, PBO, held-out, both benchmarks) before any promotion |
| IR < 0 for every bot even on US500 | the rules are the constraint, and the instrument hypothesis is closed for this fleet as shipped |
| IR improved but still < 0 | **both facts are reported**: the change moved the ratio and the bot still lost to holding. A bot that goes from -0.35 to -0.20 has improved and has still failed |
| gaps invalid because the windows differ | nothing is concluded, and the pair is reported `NOT COMPARABLE` with both windows named |

---

## 7. Withholding

**The 14 bots stay WITHHELD.** Nothing in this document promotes a bot, and nothing here is a
performance claim or a profit hint. Six bots are compared across instruments; five of them carry a
negative information ratio on the only instrument they were measured on, and the sixth was never
measured on either.

`None` is NOT MEASURED, never 0 — in the tables above that is written `NOT MEASURED` and `-`, never
`0.0000`.

---

## 8. Labels used in this document

| label | meaning |
|---|---|
| **FETCHED** | read off a named record or report on this host; the path is given beside it |
| **INFERRED** | reasoned from FETCHED numbers; carries no measurement of its own |
| **UNVERIFIED** | asserted by a brief or a task note and not confirmed against a record |
| **NOT MEASURED** | no measurement exists; an absence, never a zero |

Every US500 figure in §3 is **NOT MEASURED**. Every FX figure is **FETCHED**. Every gap is
**NOT COMPUTED**, because a gap needs two measurements. The one INFERRED block is §6 and it is
labelled as such twice.

---

## 9. NOT DONE

- **No US500 information ratio exists.** `out/wave_us500/U1.json` was absent at run time. This is
  the unit's blocked dependency, not a result.
- **No gap is computed for any bot.** An absent measurement is not a zero and was not substituted.
- **No bot was run, re-priced, or re-parameterised** by this unit. The FX IRs are read at the
  22.185 bps cost A2 already charged; re-pricing them per instrument would be a new measurement and
  belongs to a unit that declares it.
- **The US500 cost basis is unknown**, so the second comparability axis cannot be checked either. If
  U1's measured US500 cost differs from 22.185 bps, the tool will label every matched pair
  `COMPARABLE (cost-basis confound)` and print the bps difference inside the gap.
- **Window bounds are year-granular on both sides of the FX record.** Both FX and (likely) US500
  windows are recorded as `first_year`/`last_year`, so the tool compares them at **year granularity**
  and states that a sub-year difference inside the boundary years cannot be excluded by these
  records.
- **Every FX figure sits on a bar-modelled (`Model=1`) feed** and is therefore optimistic; the honest
  direction makes the negative IRs more negative.

---

## 10. Reproduce

```
cd /Users/ahmedhassan/knowledge/mql5-bots
env -u PYTHONPATH /usr/bin/python3 tools/ir_by_instrument.py --print          # table, no write
env -u PYTHONPATH /usr/bin/python3 tools/ir_by_instrument.py                  # writes out/wave_us500/U2.json
env -u PYTHONPATH /usr/bin/python3 tools/ir_by_instrument.py --us500 <path>   # against a landed U1
```

The tool exits 0 whether or not U1 has landed: a blocked comparison is an outcome, not a crash. Its
records are `out/wave_alpha/A2.json` (FX IR), `out/wave_30y/Y1.json` (FX horizon) and
`out/wave_us500/U1.json` (US500, absent). It writes only its own record.

---

*This document was generated by an AI agent as part of a measured-evidence programme. Every number
is traceable to the named record; nothing here is a promise about any result.*
