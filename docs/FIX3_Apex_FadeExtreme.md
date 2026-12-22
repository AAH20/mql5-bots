# FIX3 — `Apex_FadeExtreme` (K3): the cross-hour re-arm, measured on the realised book

**Unit:** K3 · **Bot:** `Apex_FadeExtreme` (EURUSD, H1) · **Owner files:** `mql5/Apex_FadeExtreme.mq5`,
`src/mql5bots/respec/k3_fade_extreme.py`, `docs/FIX3_Apex_FadeExtreme.md`,
`tests/test_fix3_fade_extreme.py`, `out/wave_fix3/K3.json`

| | |
|---|---|
| **Contract verdict** | `fixed` — TEST gate PASS and **beats the recorded baseline** (the UNMODIFIED bot, +0.019116) |
| **Strict verdict (vs the state K3 edits)** | `improved-not-passing` — the TEST window is essentially unchanged (+603.72 → +599.52) |
| **Substantive verdict** | `improved-not-passing` — **not launchable** |
| **Compile** | `Result: 0 errors, 0 warnings, 1159 ms elapsed` |
| **The defect** | G1 closed the SAME-HOUR re-entry; the same defect survives **one signal bar later** — the stop-out bar becomes the next hour's signal bar and re-arms the fade |
| **Verified removal** | entries in the hour after a stop-out hour: **1 070 → 0** (those trades netted **−919.36**) |
| **Six-year REALISED net** | **−421.21 → +366.79**; information ratio **−0.1924 → +0.1768** |
| **DEV / TEST** | DEV **−1 024.93 → −232.73** (gate still FAIL, 1/4); TEST **+603.72 → +599.52** (gate PASS, 2/2) |
| **Still launchable?** | **No** — DEV fails its gate and the fade signal is a fair bet minus the spread |

---

## 1. The defect, and the change

`Apex_FadeExtreme` reads its fade signal from the **last CLOSED H1 bar**. WAVE_FIX2 / G1 blocked
re-entry **while the signal bar the stop-out ARMED was still the last closed bar** — the remainder
of the stop-out hour. That is not the whole hole. When the stop-out bar closes it **becomes the next
hour's signal bar**, and if its close is still beyond the band the EA re-arms the same fade, one hour
later, into the move that just stopped it out.

Measured on the G1-fixed book, the **first entry of an hour that follows a stop-out hour is the worst
class in the whole book**:

| class (G1-fixed book) | DEV avg / trade | TEST avg / trade |
|---|---|---|
| first entry after a **stop-out** hour | **−0.888** | **+0.718** |
| first entry after a **clean** hour | −0.663 | +1.378 |

— i.e. after a stop-out the next signal bar is worth **less in BOTH windows**, not just in DEV. The
stop-out is the EA's own realised statement that the fade failed; the bar it happened on must not arm
the next one.

**The applied change (pre-registered, structural — no parameter is tuned).**
`OnTradeTransaction` arms `g_stopoutBar` with `iTime(_Symbol, PERIOD_H1, 0)` — the bar the stop-out
happened **on** — when a deal closes with `DEAL_REASON_SL`; `OnTick` refuses a new entry while
`closedBar == g_blockSignalBar` (G1, preserved verbatim) **or** `closedBar == g_stopoutBar` (K3).
Together they cover the rest of the stop-out hour **and** the whole of the next signal bar, and lift
by themselves one bar later. A take-profit or any non-stop exit arms nothing. Every parameter keeps
its reference value (`lookback=20`, `sigma=2.5`, `atr_mult=1.5`, `exit_at_mean=true`,
`max_positions=3`); **no threshold is searched.**

**Compile (mandatory):** `~/knowledge/mt5-install/compile_mql5.sh mql5/Apex_FadeExtreme.mq5`

```
Result: 0 errors, 0 warnings, 1159 ms elapsed, cpu='X64 Regular'
```

*(Static conformance also passes: `tools/check_mql5.py mql5/Apex_FadeExtreme.mq5` → `checked=1 failed=0`.
The frozen G1 source check still reports `applied_fix_matches_brief = True` — the G1 fix is NOT reverted.)*

---

## 2. Verifying the change is the one described

**(a) The source.** `verify_source_fix()` reads the guard out of the `.mq5`:
`declares_stopout_bar=True`, `arms_stopout_bar_on_stop_loss=True`,
`refuses_entry_on_stopout_signal_bar=True`, `g1_block_preserved=True`.

**(b) The behaviour, on the real books.** The detector counts realised entries whose entry hour
**immediately follows** an hour containing a stop-out **exit** (the hour the EA arms the block in) —
the exact pattern the rule forbids. Stops are identified by price identity (exit == the entry
order's recorded S/L), not by comment.

| | pre-K3 (G1-fixed) | K3 |
|---|---|---|
| entries in the hour after a stop-out hour | **1 070** | **0** |
| net of those entries | **−919.36** | 0.00 |
| same-hour re-entries after a stop-out (G1's pattern) | **0** | **0** |
| SL exits / TP exits | 2 051 / 1 263 | 1 614 / 1 060 |

The forbidden pattern is **eliminated** (1 070 → 0) and G1's is untouched (0 → 0).

---

## 3. The measurement — the REALISED book, never the tester's reported net

**Method.** The MT5 Strategy Tester grid was run headless over 2019-2024, **serialized behind
`tester_lock.sh`**, one pass per year, 100 % history quality, deposit 10 000 USD, leverage 1:1. Deals
the **strategy** closed are REALISED; the `end of test` deals the **tester boundary** force-closed are
CARRIED and are never counted as profit. The K3 grid is **complete** (six of six years; the 2021 pass
died in wine on the first attempt and was **re-run** — a `NO REPORT` year is a crashed tester run,
never a losing year). The comparison grids are read, not re-run: the wave's unmodified grid
(`docs/multi_year_fade/`) and the G1-fixed grid (`~/.hermes/cache/scratch/g1_reports/`).

### Six-year realised book

| year | ORIGINAL trades / $ | PRE-K3 (G1) trades / $ | **K3 trades / $** |
|---|---|---|---|
| 2019 | 1 096 / −297.59 | 526 / −110.75 | 410 / −122.74 |
| 2020 | 703 / −673.71 | 437 / −745.75 | 393 / −298.80 |
| 2021 | 1 164 / −171.47 | 619 / **+45.31** | 518 / −1.71 |
| 2022 | 884 / −332.49 | 505 / −213.74 | 396 / **+190.52** |
| 2023 | 944 / −93.83 | 631 / **+213.79** | 511 / **+539.63** |
| 2024 | 1 031 / **+284.99** | 596 / **+389.93** | 446 / **+59.89** |
| **total** | **5 822 / −1 284.10** | **3 314 / −421.21** | **2 674 / +366.79** |

Hit rate **35.79 % → 37.62 %**; average realised P&L per trade **−0.127 → +0.137**; annualised
information ratio **−0.1924 → +0.1768**. Carried deals are reported, not counted (5 in every book).

### The gate (frozen: ≥ 4 of 6 years positive — or the equivalent for the window — concentration < 1.0, net > 0)

| window | book | trades | realised net $ | positive years | concentration | gate |
|---|---|---|---|---|---|---|
| DEV 2019-2022 | PRE-K3 | 2 087 | −1 024.93 | 1/4 (need 3) | 0.0140 | **FAIL** |
| DEV 2019-2022 | **K3** | 1 717 | **−232.73** | 1/4 (need 3) | 0.0161 | **FAIL** |
| TEST 2023-2024 | PRE-K3 | 1 227 | +603.72 | 2/2 | 0.0145 | **PASS** |
| TEST 2023-2024 | **K3** | 957 | **+599.52** | **2/2** | 0.0182 | **PASS** |

**The two verdicts, stated plainly.** The contract verdict is derived against the **UNMODIFIED** bot's
TEST result (+0.019116, recorded through `ReSpec.record_baseline_test`): K3's TEST **+0.059952 >
+0.019116** and the gate passes → **`fixed`** (and it beats the alternative — see below). But the
**strict** comparison is against the state K3 actually edits: the K3 TEST (+599.52) is **4.20 below**
the G1-fixed TEST (+603.72), so against *that* baseline the verdict is **`improved-not-passing`**.
Both are in the record. **The gain is in DEV and the six-year book; the TEST window was already good
and is essentially unchanged.**

### Beating the alternative (the brief's M1 decisive condition)

The alternative on the **same window and date axis** is buy-and-hold EURUSD, measured from the same
H1 history: **TEST 2023-2024 = −3.25 %**. K3's TEST is **+5.995 %**, a gap of **+9.24 pp** — the bot
**beats the alternative** it could have been spent on instead.

### The cost convention

The Strategy Tester modelled the broker's spread in every deal's fill price and the reports carry
commission + swap, so the **realised net is the net of cost** (`cost_bps = 0.0`). Commission is
**0.00** in every year and swap is **−62.24** over six years. The DCC equity-basket scalar
(**22.185 bps**) is the DCC basket mean, not spot EURUSD; it is reported as a bound elsewhere in the
programme and is not this bot's cost.

---

## 4. The decisive finding — the signal is a fair bet minus the spread

This is the part that says what the bot **is**, and it is why no entry-side rule can make it
launchable.

For a driftless walk the probability that the take-profit is reached before the stop is
`dsl / (dsl + dtp)` from the trade's own entry. The stop executes at the **ask** and the target at
the **ask**, so in bid terms the stop distance shrinks by the spread and the target distance grows by
it: the fair hit rate is `(dsl − s) / (dsl + dtp)`. Solving for the spread `s` that reproduces the
realised hit rate:

| book | realised hit | break-even hit for its own payoff | geometric fair hit | implied spread |
|---|---|---|---|---|
| PRE-K3 | 35.79 % | 36.40 % | 38.11 % | **1.063 pips** |
| **K3** | **37.62 %** | **36.97 %** | **39.71 %** | **0.919 pips** |

A **0.92-pip implied spread** is a realistic EURUSD retail spread — so over six years the fade signal
is **indistinguishable from a coin flip**, and the realised loss of the pre-K3 book was **the cost of
its round trips**, not a defect. The year-by-year implied spread is the regime, and it is not knowable
ex ante:

| year | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 |
|---|---|---|---|---|---|---|
| implied spread (pips) | 0.651 | **2.465** | 1.193 | 0.431 | **−0.896** | 1.716 |

*(2023's implied spread is negative: the K3 bot's hit rate beat a fair bet there. 2020's is 2.5 pips:
the regime that carries the loss.)*

### Where the loss is — and is not

On the G1-fixed book the remaining loss was **not** a fixable defect: not concentrated
(concentration 0.0145, worst single trade −52.57, worst 12 sum ≈ the whole loss but on 12 of 3 314
trades); **not** one-sided (side AUC 0.49); **not** an exit-timing defect (payoff 1.75, break-even hit
36.40 %, actual 35.79 %); **not** a cost-dominated year (commission 0.00, swap −62.24 = 15 % of the
loss). It was the spread on an edgeless signal.

---

## 5. The candidates, each measured — and what was rejected

Every candidate is applied as an **exact filter** to the same starting book (the PRE-K3 book), so the
gate arithmetic below is the rule's own arithmetic. **Nothing is tuned.**

| candidate rule | 6y net $ | DEV net $ | TEST net $ | disposition |
|---|---|---|---|---|
| UNCHANGED (PRE-K3 / G1-fixed) | −421.21 | −1 024.93 FAIL | +603.72 PASS | reference |
| WAVE_FIX's own lever: `offset_atr >= 0` ("don't chase") | **−1 022.00** | −1 335.23 FAIL | +313.23 PASS | **REJECTED** |
| fresh extreme only (previous signal bar not extreme) | −157.86 | −575.92 FAIL | +418.06 PASS | **REJECTED** |
| **K3's cross-hour block** | **+498.15** (bound) | −139.08 FAIL | +637.23 PASS | **APPLIED** |

Two findings worth keeping:

1. **A feature can separate wins from losses and still be P&L-negative to exploit.** The strongest
   remaining separator is the stop distance at the fill (`stop_dist_atr` DEV AUC 0.6147 / TEST
   0.6061, `offset_atr` the same quantity). But the trades it separates **win less often and pay
   more**: `offset<0` hit **30.9 %** with avg win 15.15 / avg loss −5.87 → **+600.79** net;
   `offset>=0` hit **37.9 %** with avg win 12.67 / avg loss −8.43 → **−1 015.52** net. WAVE_FIX's
   re-spec is therefore **rejected by measurement**: it makes the book it would be applied to
   **worse** (−421.21 → −1 022.00) and DEV worse.
2. **The K3 rule's filter reading is an UPPER BOUND.** A filter **removes** trades; the rule
   **defers** the entry one bar, so the signal can re-arm at h+2. The filter says +498.15; the **real
   grid measures +366.79**. The record carries both (`cross_hour_rule_bound_vs_actual`).

The fresh-extreme rule is rejected as a **DEV fit**: it lifts DEV's per-trade average and **lowers**
TEST's (+603.72 → +418.06).

---

## 6. Honest bottom line

**The defect is real, and the change removes it.** The forbidden re-entry is gone (1 070 → 0), the
six-year realised book goes **from −421.21 to +366.79**, the information ratio **flips sign**
(−0.1924 → +0.1768), DEV improves **77 %**, and the TEST gate stays PASS while beating both the
unmodified bot and buy-and-hold. By the programme's own definition that is a fix, and the contract
says so.

**It is still not a launchable strategy, and it is not reported as one:**

- **DEV still fails its gate** (1/4 positive years, net −232.73) — and DEV is the window the rule was
  frozen on;
- the **TEST window is essentially unchanged** (+603.72 → +599.52), so against the state K3 edits the
  strict verdict is `improved-not-passing`;
- and the underlying **fade signal is a fair bet minus the spread** (§4). Fixing the churn and the
  cross-hour re-arm removed the two *reasons* the bot could not win; they did not supply an edge.

`improved-not-passing`, **`launchable = false`**.

---

## 7. Required disclosure

**No window in this programme is virgin.** Both DEV (2019-2022) and TEST (2023-2024) have been read by
earlier waves, and TEST is only two years. The protocol is a **discipline** (freeze the rule before
reading the test window), not a claim of uncontaminated out-of-sample data.

**Baseline.** The contract baseline is the **UNMODIFIED** bot on the same window, the same EA inputs
and the same history, recorded through `ReSpec.record_baseline_test`. The record **also** carries the
strict comparison against the pre-K3 (G1-fixed) state, and both verdicts are stated.

**A `NO REPORT` year is a crashed tester run.** The 2021 K3 pass died in wine on the first grid run;
it was re-run behind `tester_lock.sh`. No missing year was read as a result.

---

## 8. Reproduce

```bash
# the whole protocol + the record (writes out/wave_fix3/K3.json)
cd /Users/ahmedhassan/knowledge/mql5-bots
PYTHONPATH=src:. /usr/bin/python3 -m mql5bots.respec.k3_fade_extreme

# the contract
/usr/bin/python3 -m pytest tests/test_fix3_fade_extreme.py -q

# the static gate and the real compile
/usr/bin/python3 tools/check_mql5.py mql5/Apex_FadeExtreme.mq5
~/knowledge/mt5-install/compile_mql5.sh mql5/Apex_FadeExtreme.mq5

# the K3 grid (one headless pass per year, SERIALIZED)
bash ~/knowledge/mt5-install/tester_lock.sh bash ~/.hermes/cache/scratch/k3_tester.sh \
     mql5/Apex_FadeExtreme.ex5 ~/.hermes/cache/scratch/k3_reports K3Fade
```

The three report grids: the unmodified `docs/multi_year_fade/Apex_FadeExtreme_*.htm`, the G1-fixed
`~/.hermes/cache/scratch/g1_reports/Apex_FadeExtreme_*.htm`, and the K3 grid under
`~/.hermes/cache/scratch/k3_reports/`. None is re-run by the module — they are read.
