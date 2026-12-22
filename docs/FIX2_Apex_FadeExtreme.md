# FIX2 — `Apex_FadeExtreme` (G1): the same-hour churn, verified and measured

**Unit:** G1 · **Bot:** `Apex_FadeExtreme` (EURUSD, H1) · **Owner files:** `mql5/Apex_FadeExtreme.mq5`,
`src/mql5bots/respec/g1_fade_extreme.py`, `tests/test_fix2_fade_extreme.py`, `out/wave_fix2/G1.json`

| | |
|---|---|
| **Contract verdict** | `fixed` |
| **Substantive verdict** | `improved-not-passing` — **not launchable** |
| **Compile** | `Result: 0 errors, 0 warnings` |
| **The defect** | re-entered after every stop-out **inside the same signal hour**, at a price already on the stop |
| **Verified removal** | entries after a stop-out in the same hour: **2 599 → 0** |
| **Six-year REALISED net** | **−1 284.10 → −421.21** (positive years **1/6 → 3/6**) |
| **Still broken?** | **Yes** — the six-year realised book is still negative and DEV still fails its gate |

---

## 1. The defect, and the fix that was applied

The EA reads its fade signal from the **last CLOSED H1 bar** (`iClose(_Symbol, PERIOD_H1, 1)`), so the
armed condition is **constant for every tick of the forming hour**. When a stop-out closed a
position the condition that armed it was *still true*, so the EA re-entered immediately — inside the
same hour, at a price already sitting on the stop.

WAVE_FIX measured that this churn was the **only** thing separating this bot's winners from its
losers, and that the separation was an artefact of the re-entry, not an edge:

| feature (DEV 2019-2022) | all entries | FIRST entry of each hour |
|---|---|---|
| `stop_dist_atr` | **0.8229** | 0.6042 |
| `offset_atr` | **0.8037** | 0.5499 |

*(re-derived here by `g1_fade_extreme.dev_separation()`; every other named feature is within 0.10 of
0.5. Reproduce with `/usr/bin/python3 -m mql5bots.respec.g1_fade_extreme`.)*

**The applied fix (pre-registered, structural — no parameter is tuned).** `OnTradeTransaction`
arms `g_blockSignalBar` with the current signal bar when a deal closes with `DEAL_REASON_SL`;
`OnTick` refuses a new entry while `closedBar == g_blockSignalBar`. A take-profit or any non-stop
exit arms **nothing**, and the block lifts by itself when the next H1 bar closes — so at most one
signal hour is ever skipped. Every parameter keeps its reference value (`lookback=20`, `sigma=2.5`,
`atr_mult=1.5`, `exit_at_mean=true`, `max_positions=3`).

**Compile (mandatory):** `~/knowledge/mt5-install/compile_mql5.sh mql5/Apex_FadeExtreme.mq5`

```
Result: 0 errors, 0 warnings, 853 ms elapsed, cpu='X64 Regular'
```

(Static conformance also passes: `tools/check_mql5.py mql5/Apex_FadeExtreme.mq5` → `checked=1 failed=0`.)

---

## 2. Verifying the fix is the one the brief describes

Two independent checks, both in `out/wave_fix2/G1.json`:

**(a) The source.** `verify_source_fix()` reads the guard out of the `.mq5`:
`declares_block_var=True`, `arms_only_on_stop_loss=True`, `refuses_entry_on_blocked_signal_bar=True`.

**(b) The behaviour, on the real books.** The detector counts realised entries that fall in a signal
hour where an **earlier trade exited at its stop** — the exact pattern the rule forbids. Stops are
identified by price identity (exit == the entry order's recorded S/L), not by comment.

| | baseline (unmodified) | fixed |
|---|---|---|
| entries after a stop-out in the same hour | **2 599** | **0** |
| extra entries in multi-entry hours | 4 187 | 1 584 |
| SL exits / TP exits | 4 590 / 1 232 | 2 051 / 1 263 |

The forbidden pattern is **eliminated** (2 599 → 0). The residual 1 584 extra entries are *not*
stop-driven: they are the initial up-to-`InpMaxPositions` burst on the first tick of an hour and
take-profit re-entries — both outside the pre-registered rule (the detector's unit tests pin this:
a TP close in the same hour is not flagged).

---

## 3. The measurement — the REALISED book, never the tester's reported net

**Method.** The MT5 Strategy Tester grid was run headless over 2019-2024; the deals the **strategy
closed** are REALISED, and the `end of test` deals the **tester boundary** force-closed are CARRIED
and are never counted as profit. The unmodified baseline is the same bot's archived grid.
Configuration parity was checked on the report headers: identical Expert, EURUSD H1, identical
inputs, `MetaQuotes-Demo build 6259`, 100% history quality, deposit 10 000 USD, leverage 1:1, same
bar/tick counts — so the only difference between the two grids is the fix.

### Six-year realised book

| year | baseline trades | baseline realised $ | fixed trades | fixed realised $ | fixed wins |
|---|---|---|---|---|---|
| 2019 | 1 096 | −297.59 | 526 | −110.75 | 182 |
| 2020 | 703 | −673.71 | 437 | −745.75 | 142 |
| 2021 | 1 164 | −171.47 | 619 | **+45.31** | 237 |
| 2022 | 884 | −332.49 | 505 | −213.74 | 168 |
| 2023 | 944 | −93.83 | 631 | **+213.79** | 232 |
| 2024 | 1 031 | **+284.99** | 596 | **+389.93** | 225 |
| **total** | **5 822** | **−1 284.10** | **3 314** | **−421.21** | **1 186** |

Hit rate **19.9% → 35.8%**; average realised P&L per trade **−0.221 → −0.127**. Carried deals are
reported, not counted: 5 baseline, 5 fixed (e.g. fixed 2024 carries +33.19, which is *not* profit).

### The gate (frozen: ≥ 4 of 6 years positive — or the equivalent for the window — concentration < 1.0, net > 0)

| window | book | trades | realised net $ | positive years | concentration | gate |
|---|---|---|---|---|---|---|
| DEV 2019-2022 | baseline | 3 847 | −1 475.26 | 0/4 (need 3) | 0.0135 | **FAIL** |
| DEV 2019-2022 | **fixed** | 2 087 | −1 024.93 | 1/4 (need 3) | 0.0140 | **FAIL** |
| TEST 2023-2024 | baseline | 1 975 | +191.16 | 1/2 (need 2) | 0.0149 | **FAIL** |
| TEST 2023-2024 | **fixed** | 1 227 | **+603.72** | **2/2** | 0.0145 | **PASS** |

The baseline's TEST result is recorded through `ReSpec.record_baseline_test` (+0.019116), so the
verdict tests **improvement**: fixed TEST **+0.060372 > +0.019116** and the gate now passes →
contract verdict **`fixed`**. (Drop the recorded baseline and the identical result degrades to
`passes-gate-unverified` — a test pins this, so `fixed` is earned by the baseline, not the gate.)

### The cost convention, and why the DCC scalar is a bound here

The Strategy Tester modelled the broker's spread in every deal's fill price and the reports carry
commission + swap, so the **realised net is the net of cost** (`cost_bps = 0.0`). The wave's
documented scalar — **22.185 bps** — is the **DCC equity-basket mean**, and applying it to spot
EURUSD charges **≈24.6 pips per side / ≈49 pips round trip** (median entry ≈1.1101) against the
broker's own ~1-2 pip EURUSD spread. Under it every reading fails the gate (TEST fixed: cost
+27 818, net −27 214). It is reported in the record as a **sensitivity bound**, never as this bot's
cost. Reproduce the arithmetic with `cost_sensitivity()` in the unit module.

---

## 4. Honest bottom line

**The defect is real and it is fixed.** The forbidden re-entry is gone (2 599 → 0), the six-year
realised loss shrinks **67%**, the hit rate nearly doubles, and TEST goes from gate-FAIL to gate-PASS
while beating the unmodified bot by **+412.56** on the identical window. By the programme's own
definition that is a fix, and the contract says so — **but it is not a launchable strategy, and it
is not reported as one:**

- the **six-year realised book is still negative** (−421.21) and the bot has **not** been made to win;
- **DEV still fails its gate** (1/4 years positive), and DEV is the window the rule was frozen on;
- TEST is **two years only**; the improvement on it is **+191.16 → +603.72**, i.e. the unmodified bot
  was *already* positive there.

Fixing a defect removes a *reason* the bot could not win; it does not supply an edge. This bot is
**improved and still losing** — `improved-not-passing`, `launchable = false`.

---

## 5. Required disclosure

**No window in this programme is virgin.** Both DEV (2019-2022) and TEST (2023-2024) have been read
by earlier waves — this bot's archived reports feed WAVE_FIX unit F1 — and TEST is only two years.
The protocol is a **discipline** (freeze the rule before reading the test window); it is **not** a
claim of uncontaminated out-of-sample data.

**Baseline.** The comparison is the **unmodified bot on the same window**, the same EA inputs and the
same history, recorded through `ReSpec.record_baseline_test` — not a re-derived or proxied figure.

---

## 6. Reproduce

```bash
# the whole protocol + the record (writes out/wave_fix2/G1.json)
/usr/bin/python3 -m mql5bots.respec.g1_fade_extreme
# or from the repo root
/usr/bin/python3 -c "import sys; sys.path[:0]=['src','.']; \
  from mql5bots.respec import g1_fade_extreme as g; print(g.report_text())"

# the contract
/usr/bin/python3 -m pytest tests/test_fix2_fade_extreme.py -q      # 20 passed
# the static gate and the real compile
/usr/bin/python3 tools/check_mql5.py mql5/Apex_FadeExtreme.mq5
~/knowledge/mt5-install/compile_mql5.sh mql5/Apex_FadeExtreme.mq5
```

The two report grids: `docs/multi_year_fade/Apex_FadeExtreme_*.htm` (unmodified) and the fixed grid
under `~/.hermes/cache/scratch/g1_reports/` (driven by `g1_tester.sh`, one config-driven headless
run per year). Neither is re-run by the module — they are read.
