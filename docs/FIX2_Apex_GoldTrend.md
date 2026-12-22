# FIX2 — Apex_GoldTrend: the missing profit exit

**Unit:** G2 of `WAVE_FIX2`. **Kind:** fx-logic (a DEFECT fix, not a re-spec — nothing is tuned).
**Owns:** `mql5/Apex_GoldTrend.mq5` · `src/mql5bots/respec/g2_gold_trend.py` ·
`docs/FIX2_Apex_GoldTrend.md` · `tests/test_fix2_gold_trend.py`.
**Grounding:** every number below came from a command run on this host. Reproduce with §10.

---

## 1. The defect, as it was measured

The EA had **no take-profit at all**. Both entry branches passed `takePrice = 0.0`, so the *only*
price-based exit it owned was the stop, and a stop is a loss by construction. Measured on the
archived **realised** book (deals the *strategy* closed; the Strategy Tester's `end of test` deals
excluded):

```
DEV 2020-2022   realised=87  winners=0  realised_net=-2712.85   closing comments: {'sl': 87}
                2020  16 realised  0 winners   -545.86
                2021   6 realised  0 winners   -374.05
                2022  65 realised  0 winners  -1792.94
```

**87 realised trades, zero winners, every one a stop.** The whole 2020-2024 archive is the same
story — and it is the programme's signature artifact, reported profit that is really boundary carry:

```
ARCHIVE 2020-2024, the unmodified bot
  declared=142  realised=138  carried=4
  realised_winners=0   realised_net=-3715.18
  carried_net=+4551.54   reported_net=+836.36
  exit_reasons={'sl': 138}
```

The bot *reported* **+836.36** on a **−3 715.18 realised loss**, and **zero** of its 138 realised
trades won. A book whose realised net is `≤ 0` for *every* possible entry rule cannot be rescued by
a better entry — which is why the whole entry-gate re-spec line on this bot was the wrong
instrument. The defect is structural: **a realised win was impossible.**

## 2. The fix (applied, and what it is not)

`mql5/Apex_GoldTrend.mq5` gives the EA the exit it never had — the take-profit **MIRRORS the stop**:

```c
double stopDistance = InpAtrMult * atr;
// long
double sl = close - stopDistance;             // stop BELOW the long
double tp = close + stopDistance;             // take-profit ABOVE the long
// short
double sl = close + stopDistance;             // stop ABOVE the short
double tp = close - stopDistance;             // take-profit BELOW the short
```

* **1:1 by construction.** The same distance on the opposite side of the same reference `close`;
  measured `reward:risk = 1.0000` for both branches.
* **No new parameter.** Nothing to tune: the EA already declares how far a trade is *wrong* and now
  declares the same distance as *right enough to bank*. There is no `InpTakeProfit*` input.
* **The entry signal is untouched** — still the unfiltered Donchian breakout — so the
  signal-vs-instrument experiment the bot exists to isolate is preserved.
* **F4 is intact and was not reverted:** `InpMaxHoldingBars`, `AnyOwnPositionOverdue`,
  `FlattenAll`, the `OnTick` ordering (exit before the entry gate) and the `OnInit` bound all stand.

### Is it reachable? Yes — and it fires

Structural check (the arithmetic the shipped source performs):

```
buy  @close=100, stopDistance=5 -> sl=95.00  tp=105.00  reward:risk=1.0000  reachable=True
sell @close=100, stopDistance=5 -> sl=105.00 tp=95.00   reward:risk=1.0000  reachable=True
```

Measured on the fixed book, and this is the load-bearing verification:

| on the FIXED book, 2020-2024 | count |
|---|---:|
| realised trades | 1 629 |
| **realised winners** | **762** |
| **take-profit exits** | **905** |
| take-profit exits that booked a **win** | **762** |
| take-profit exits that still lost (a gap filled beyond the mirrored level) | 143 (worst −1.64) |
| stop exits | 722 |
| **stop exits that won** | **0** |
| max-holding exits | 2 |

**Every one of the 762 realised wins is a take-profit exit.** The archive's zero becomes 762. The
exit fires, and it is the *only* thing producing wins — exactly as designed.

The 143 take-profit exits that still lost are real and worth stating: the EA sets the level off the
reference **close** but fills at the **market**, so a gap can fill beyond the mirrored level. That
is a fill-quality fact, not a defect in the mirror.

## 3. Compile (real MetaEditor under Wine)

```
$ bash ~/knowledge/mt5-install/compile_mql5.sh mql5/Apex_GoldTrend.mq5
== Apex_GoldTrend.mq5
   Result: 0 errors, 0 warnings, 973 ms elapsed, cpu='X64 Regular'
 ok  compiled: 0 errors, 0 warnings -> Apex_GoldTrend.ex5 ( 24K)
```

`sha256(mql5/Apex_GoldTrend.ex5)` is recorded in `out/wave_fix2/G2.json`; the binary was deployed to
the tester's expert path and the grid was run from there.

## 4. The realised book, re-measured

**Measurement path.** The FIXED book is **real Strategy Tester runs** — XAUUSD H4, **1-minute-OHLC bars**,
leverage 1:1, deposit 10 000 USD, one run per year 2020-2024 (`docs/g2_tp_fix/`). The BASELINE is
the **archived unmodified bot's own reports**, read from disk (`docs/multi_year_goldtrend/`,
`docs/f4_exit_fix/`) — see §7 for why it was not re-derived. **No cost overlay is charged on either
book: the tester's net already includes the broker's spread, commission and swap.** Charging one
would double-count.

### DEV 2020-2022 (the window the defect was measured on)

| realised book | trades | carried | winners | tp exits | realised net |
|---|---:|---:|---:|---:|---:|
| UNMODIFIED (archive) | 87 | 2 | **0** | 0 | **−2 712.85** |
| FIXED | 869 | 0 | **404** | 468 | **−829.55** |

Improvement **+1 883.30 USD**; 2020 **+57.22**, 2021 **−927.14**, 2022 **+40.37**.

### TEST 2023-2024 (read once)

| realised book | trades | carried | winners | tp exits | realised net |
|---|---:|---:|---:|---:|---:|
| UNMODIFIED (archive) | 51 | 2 | **0** | 0 | **−1 002.33** |
| FIXED | 760 | 1 | **358** | 437 | **−129.59** |

Improvement **+872.74 USD**; 2023 **−360.90** (356 trades, 186 winners, PF 0.89, 1-trade
concentration 3% — against the archive's 7 trades at 100%), 2024 **+231.31**.

### All years 2020-2024

| realised book | trades | winners | tp exits | realised net | carried net | **reported net** |
|---|---:|---:|---:|---:|---:|---:|
| UNMODIFIED (archive) | 138 | **0** | 0 | **−3 715.18** | +4 551.54 | **+836.36** |
| FIXED | 1 629 | **762** | 905 | **−959.14** | **+2.40** | −956.74 |

The fix improves the realised book by **+2 756.04** *and* collapses the boundary carry from
**+4 551.54 to +2.40** (one residual deal, the same one `docs/F4_EXIT_FIX.md` §6 already documented).
The report stops flattering the bot.

### Same-year, closest fix-state (the F4-only cell the archive holds)

2024 is the one year the archive has in the **F4** state, which is the state the G2 fix builds on:

| 2024, XAUUSD H4 | trades | realised | winners | winning exit | realised net |
|---|---:|---:|---:|---|---:|
| F4 only (archive `f4_exit_fix`) | 157 | 156 | 17 | all `maxhold` (incidental) | −140.79 |
| F4 **+ G2 take-profit** | 405 | 404 | 172 | all `tp` | **+231.31** |

**+372.10** in one year, and the winning exit changes from *incidental* (`maxhold`, an age exit that
happened to be ahead) to *intentional* (the profit rule). That is the cleanest single comparison in
this document.

## 5. The verdict — read the second line

```
ReSpec.verdict()      = fixed
substantive_verdict   = improved-not-passing
gate_passed           = True        improvement over the unmodified bot = +872.74 USD
```

The pre-registered gate tests **IMPROVEMENT, not profitability** (the brief's iron rule):

> FIXED, on the TEST realised book: (a) the take-profit FIRED at least once; (b) a take-profit exit
> booked a realised WIN; (c) the realised net BEATS the unmodified bot on the same window; (d) no
> single winner makes the book (concentration < 1.0).

All four hold, and `ReSpec.record_baseline_test` was recorded, so the contract derives `fixed`.

**`fixed` here means the DEFECT is fixed. It does not mean the bot is profitable, and it is not a
claim of a launchable strategy.** The substantive read is:

* TEST realised net is **still negative (−129.59)**;
* only **1 of 2** years is positive (the fleet rule wants 2 of 2 for a two-year window);
* win rate 47.1% at a 1:1 reward:risk, with a measured payoff ratio of only **1.082**
  (mean win +24.19, mean loss −22.36) — a 1:1 structure needs better than ~48% *after* costs, and
  it does not clear that;
* the median holding is **0.05 h (3 minutes)** with the busiest single hour taking **18 entries** —
  the EA still churns, re-entering on every tick at a level already on the stop (the same churn
  class unit G1 fixes in `FadeExtreme`). That churn is what generates the 1 629 trades.

Fixing a defect removes a *reason* the bot could not win. It did not supply an edge. Both facts are
the result.

## 6. What is NOT delivered

* **A re-measured baseline.** A second tester grid (`docs/g2_baseline`, the same source with only the
  two `takeDistance` terms neutralised — a compile-verified, 2-line probe build) was launched and
  **died with `Killed: 9` on `terminal64.exe`; every year returned NO REPORT.** The host is on
  ~23–65 MB of free RAM with swap near capacity and the wave was running several Wine testers at
  once. **A NO REPORT year is NOT a measurement** — it is not read as a losing year and no comparison
  is drawn against it. The archived reports are used as the baseline instead (§7), and the probe
  build is recorded here as **NOT MEASURED**.
* Any year other than 2020-2024; any instrument other than XAUUSD; any leverage other than 1:1.
* Any optimisation. This is a single pre-registered configuration.

## 7. The baseline, and exactly what it is

`out/wave_fix2/G2.json` records the baseline from the **archived unmodified bot's own Strategy
Tester reports, read from disk** (`docs/multi_year_goldtrend/` 2020-2024 and `docs/f4_exit_fix/`
2024). That is the unmodified bot's measured result on the identical windows — the archive *is* the
baseline, and the brief's rule is satisfied by `ReSpec.record_baseline_test`.

**One caveat, stated plainly:** the archive's 2020-2024 cells are the **pre-F4** bot, while the G2
fix sits **on top of F4**. So the archived baseline is the unmodified bot at an *earlier* fix state
and it still carries boundary deals the F4 bot would close. That is why §4 reports the **F4-only 2024
cell separately** — it is the one same-year, same-state comparison available, and it is the one to
trust. Nothing in §5 depends on the F4-state caveat: the fixed book beats the archived baseline on
wins, on net, and on carried exposure by a margin no fix-state difference can explain.

## 8. TDD

The contract in `tests/test_fix2_gold_trend.py` was written against the fixed source and the measured
reports. It pins the *structure* (the mirror, the 1:1 ratio, reachability, no new input, F4 intact,
`SendEntry` still mandating a stop), the *book arithmetic* (carried excluded, exit reasons, `None`
for an unmeasurable concentration, the gate and the substantive verdict), and the *record* (a
take-profit win and a beat over the baseline are required for `fixed`; a no-op derives
`passes-gate-unverified`). The integration tests read the real tester reports and skip cleanly when
the corpus is absent. See §10 for the run.

## 9. Disclosure (required)

**No window in this programme is virgin.** Both DEV (2020-2022) and TEST (2023-2024) were read by
earlier waves, and the archive quoted as the baseline *is* the unmodified bot's result on them. The
DEV/TEST split is a **discipline** — the rule is frozen before the TEST window is read once — and
**not** a claim of uncontaminated out-of-sample data.

**Measurement split, labelled exactly:** the **FIXED** book is real Strategy Tester runs over the
real M1 history the tester itself used (XAUUSD H4, 1-minute-OHLC bars, 1:1). The **BASELINE** is the
archived unmodified bot's own reports, **read from disk, not re-derived**. No Python port is used and
none is presented; in particular no bar-resolution port is offered here, because at bar resolution
this EA's same-tick re-entry churn cannot be reproduced and a port that dropped it would understate
the trade count by an order of magnitude — an earlier draft did exactly that and was discarded rather
than reported.

**No fabrication.** `None` / NOT MEASURED appears where a number does not exist (the failed baseline
grid, the Sharpe of a trade book). Nothing here is estimated.

## 10. Reproduce

```bash
cd ~/knowledge/mql5-bots

# the contract
/usr/bin/python3 -m pytest tests/test_fix2_gold_trend.py -q

# compile with the real MetaEditor under Wine
bash ~/knowledge/mt5-install/compile_mql5.sh mql5/Apex_GoldTrend.mq5

# the FIXED book: 1-minute-OHLC bars, XAUUSD H4, 1:1, per year
bash ~/knowledge/mt5-install/run_spec_grid.sh Apex_GoldTrend XAUUSD 240 g2_tp_fix 2020 2024

# the whole re-measurement (reads docs/g2_tp_fix + the archive)
PYTHONPATH=$PWD:$PWD/src /usr/bin/python3 -m mql5bots.respec.g2_gold_trend

# the machine-readable record
cat out/wave_fix2/G2.json
```

Measured on this host: `Result: 0 errors, 0 warnings`; fixed grid 2020/2021/2022/2024 on the first
run, 2023 on a single-year retry after a Wine crash; DEV realised `87 -> 869` trades and
`0 -> 404` winners; TEST realised `51 -> 760` trades, `0 -> 358` winners and `−1 002.33 -> −129.59`;
`ReSpec.verdict() = fixed`, `substantive_verdict = improved-not-passing`.
