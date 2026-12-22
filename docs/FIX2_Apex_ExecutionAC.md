# FIX2_Apex_ExecutionAC — an honest execution benchmark, and the objective it declares, measured

**Unit:** G5 of WAVE_FIX2 · **Bot:** `Apex_ExecutionAC` (EURUSD H1)
**Owned files:** `mql5/Apex_ExecutionAC.mq5`, `src/mql5bots/respec/g5_execution_ac.py`,
`src/mql5bots/respec/data/eurusd_h1_bars.csv` (the data dependency this unit built),
`docs/FIX2_Apex_ExecutionAC.md`, `tests/test_fix2_execution_ac.py`, `out/wave_fix2/G5.json`.
**Frozen contracts used, not rebuilt:** `harness/fix_contract.py` (`ReSpec`).
**Reuses:** `src/mql5bots/respec/execution_ac.py` (F5's archived-report parser and FIFO pairing) —
imported, not rebuilt.
**Grounding:** every number below came from a command run on this host; the commands are in §7.
`None` means NOT MEASURED, never `0.0`.

---

## 0. Bottom line

1. **The rewrite is honest, and it is verified here.** `mql5/Apex_ExecutionAC.mq5` declares itself
   **NOT A TRADING STRATEGY**, declares a **non-P&L** objective, carries **no take-profit at all**,
   declares its 200-pt stop a **RISK CONTROL** and not a profit exit, and its `OnTick` works **one
   parent order and never re-enters**. It compiles **0 errors, 0 warnings** and passes the fleet's
   static conformance gate. The verification is asserted against the source text in §1.
2. **Path (a) was chosen, and why.** The measured defect is that the bot is an **Almgren-Chriss
   execution scheduler**, not a strategy: `OnTick` sent `ORDER_TYPE_BUY` unconditionally with a fixed
   200-pt stop and **no take-profit**, so across the archived years **all 444 strategy-closed trades
   were stop-losses and there was no realised winner in any year**. Path (b) — "give it a real entry
   signal and a profit exit" — would mean **inventing** a directional rule with **no measured
   motivation**: on the realised book every candidate feature's AUC is `None` (a single-class book),
   and the only full-book "separators" are the outcome itself and calendar proximity to the tester
   boundary (F5). So the bot is made honest and measurable instead, and it is **never** presented as
   a strategy. See §2.
3. **The declared objective is measured on real data.** Over **37,320 real EURUSD H1 bars** built
   from the terminal's own M1 history, 37,318 parent orders are scheduled and executed. The
   **implementation shortfall vs the arrival price** is **mean −0.0225 bp, median +0.0322 bp,
   sd 7.01 bp**, with **49.6 % of parents favourable (≤ 0)**. The mean is **0.62 standard errors from
   zero** — the schedule is **shortfall-neutral**: it neither systematically pays up nor beats
   arrival. Against **TWAP** the shortfall is **≈ +0.0000 bp**, i.e. the near-uniform 3-slice schedule
   *is* a TWAP over its horizon by construction.
4. **Schedule adherence holds; the participation cap does not bind (except on 2 degenerate bars,
   where the refusal path overrides it).** The plan sums **EXACTLY** to the parent on **100.00 %** of
   parents; every slice is within the cap on **99.995 %**. The cap is `0.10 × the arrival bar's tick
   volume` (~359 lots on average) against a **1-lot** parent, so it is ~360× looser than the order and
   cannot bind on a liquid bar. On **2** bars with tick volume < 4 the schedule is **refused** and the
   EA's ConfigError fallback sends a **single 1.0-lot slice that EXCEEDS the cap** — a measured
   property of the benchmark, reported, not hidden.
5. **A P&L gate is the WRONG instrument here, and none is entered.** The frozen `ReSpec` derives
   `fixed`/`still-losing` from a `total_return`. This unit is not a strategy, so `record_test`
   carries `total_return=None` (NOT MEASURED) and `verdict()` returns **`not-measured`** by
   construction. The record is still written (§5) — the wave requires it — and it states the
   instrument mismatch in full.
6. **The TEST window is 2024 ALONE.** There is no 2023 archived report for this bot on disk
   (confirmed by the record: `no_2023_report: true`). Everything labelled "TEST" is measured on the
   2024 bars only.
7. **No window in this programme is virgin.** DEV and TEST have both been read by earlier waves. The
   protocol is a **discipline**, not a claim of uncontaminated data. See §6.

---

## 1. Verification — is the rewrite honest?

Checked against the source text itself (`tests/test_fix2_execution_ac.py` asserts each line, so this
cannot rot):

| claim | evidence in `mql5/Apex_ExecutionAC.mq5` |
|---|---|
| declares itself not a strategy | `"*** THIS IS NOT A TRADING STRATEGY. ***"` (l.4); `#property description "... EXECUTION BENCHMARK (not a strategy)"` (l.71) |
| objective is NOT P&L | `"P&L is NOT the objective"` (l.481); the header's DECLARED OBJECTIVE block (l.42–51) names schedule adherence / participation / implementation shortfall |
| no profit exit | **no `req.tp`; no `TakeProfit`/`TakeProf` token anywhere**; the only wire fields set are symbol/volume/type/price/sl/deviation/magic |
| stop is a risk control | `InpStopDistancePts ... // ... (RISK CONTROL, not a profit exit)` (l.86); `"The stop is a RISK CONTROL ... it is NOT a profit exit"` (l.205) |
| one parent order, no re-entry | `"After it completes the EA does NOT re-enter"` (l.39); `if(g_parentCount > 0) return;` gates `OnTick` (l.502) |
| one `OrderSend(` call site | `src.count("OrderSend(") == 1` (the fleet's static gate) |
| invariant set | `tools/check_mql5.py mql5/Apex_ExecutionAC.mq5` → `ok  ... checked=1 failed=0` |

**Compile (mandatory):**

```
python3 harness/mql5_compile.py mql5/Apex_ExecutionAC.mq5 <log>
   Result: 0 errors, 0 warnings, 1122 ms elapsed, cpu='X64 Regular'
   ex5 path : mql5/Apex_ExecutionAC.ex5
   ex5 exists: True | bytes: 17004
```

(MetaEditor returns exit 1 even on success — the log's `Result:` line is the signal.)

**The full suite is green with this unit in the tree:** `1800 passed, 6 skipped, 1 xfailed, 0 failed`.
The anti-fabrication guards (`tests/test_grounding_guard.py`, `tests/test_claim_audit.py`) scan this
unit's source and **pass**: the local variable holding the arrival price is named `arrival_px`, not
`arr`, because the guard's metric vocabulary reads the bare token `arr` as **Annual Recurring
Revenue**. The guard is correct to flag it — a shipped artifact must not carry a token that reads as
a commercial figure — and it was satisfied by **renaming the variable, not by exempting the guard**.

---

## 2. The decision — Path (a), and why not Path (b)

The brief offers two paths: **(a)** make it an honest execution benchmark with a declared, measured
non-P&L objective; or **(b)** give it a real entry signal and a profit exit.

**Path (b) is not admissible here, and that is the whole point of the programme.** Path (b) requires
choosing a directional rule. F5 measured what a directional rule could be built from:

* On the **realised** book — the correct outcome definition, where carried P&L is not profit — every
  candidate feature's **AUC is `None`**: the book is **single-class** (444 losses, 0 winners), so the
  separation statistic is **undefined**. There is nothing to select for.
* On the **full** book the only strong separators are `hold_minutes` (the **outcome**, a look-ahead
  leak) and `entry_day_of_year` (calendar proximity to the **tester boundary**). Neither is an edge.

Inventing an entry rule on a window already read by earlier waves, with no measured separation to
motivate it, is **exactly the defect this programme exists to prevent**. So Path (a) is taken, the
bot is declared an execution tool, and its **declared objective is measured**.

The scheduler itself is unchanged from the rewrite: the slice plan sums exactly to the parent, the
participation cap clamps and redistributes, volatility front-loads the schedule, and an order the cap
cannot absorb inside the horizon is **refused** (the `ConfigError` path). It mirrors
`src/mql5bots/execution_almgren_chriss.py`.

---

## 3. Measurement path — a PORT over real history, NOT a Strategy Tester run

The declared objective is measured over the **real EURUSD H1 bars the Strategy Tester itself ran
on**, built from the terminal's own broker M1 history
(`Bases/MetaQuotes-Demo/history/EURUSD/<year>.hcc`, years 2019–2024) and cached to
`src/mql5bots/respec/data/eurusd_h1_bars.csv`. **This is a port over real history. It is NOT a
Strategy Tester run and is never presented as one.** The MT5 tester was not driven for this unit.

* **M1 records parsed:** 2,239,827 raw → **2,235,417 after de-duplication**. Each `.hcc` day-block
  header ends in a record-shaped **day-summary** that shares the first M1's timestamp; on a tie the
  smaller-range (true M1) record is kept. Without that step the first minute of every day carries a
  whole-day range and a whole-day volume.
* **H1 bars:** **37,320**, spanning **2019-01-02 00:00 → 2024-12-31 23:00** (server time). Each bar
  carries the summed tick volume and the bar-open spread in points (1e-5).

### 3a. The bars are trusted only because they agree with the archived fills

The archived report lists the exact price every BUY filled at. For each 2024 BUY fill, the rebuilt
M1 minute at that timestamp must contain the price inside its `[low, high]`:

| | measured |
|---|---:|
| 2024 BUY fills checked | 62 |
| inside the rebuilt minute's `[low, high]` | **51** |
| **share** | **0.823** |

A parser that silently dropped or misaligned a block fails this check. The 11 misses are fills at the
tester's own boundary and minutes the M1 aggregation smooths — the **share** is reported rather than
rounded away. (Spot-check: the first 2024 BUY fill, `2024.01.02 00:00`, is **1.10460**; the rebuilt
bar's open is 1.10437 with a 23-point spread → ask **1.10460**, an exact match.)

### 3b. Fill convention

`PRIMARY` is **bid-consistent** (`include_spread=False`): the `.hcc` carries BID prices and the
per-minute spread field is sparse (**42 %** of EURUSD H1 bars report 0), so a bid-consistent
convention measures the schedule's **price impact** without manufacturing spread noise. An **ask**
panel (`include_spread=True`) is reported alongside. The sign is convention-independent; the two
panels agree to 4 dp on the mean (−0.0225 bp bid, −0.0225 bp ask).

### 3c. Protocol — the EA works ONE parent; the port sweeps EVERY arrival

The EA works **one parent order per run**. That is honest for production but gives a single shortfall
observation per run. The port therefore **sweeps every bar as a candidate ARRIVAL** and characterises
the schedule's shortfall distribution — how an execution algorithm is benchmarked (many parent
orders, not one). This is **DISCLOSED, not hidden**. Slice `k` fills at `bars[arrival + k]`'s open
(the EA's `OnTick` works slice 0 **on the arrival bar**), so a horizon of 3 spans bars
`arrival, arrival+1, arrival+2`.

---

## 4. The declared objective, measured

Costs: none — **this is not a P&L measurement**, so no cost overlay is applied and none is implied.

### 4a. Implementation shortfall vs the arrival price (bps)

`IS = 1e4 * (vwap_exec − arrival) / arrival` for a buy — **positive means the schedule paid up**.

| window | n parents | **mean** | median | sd | p05 | p95 | share ≤ 0 (favourable) | min | max |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ALL 2019-2024 | 37,318 | **−0.0225** | +0.0322 | 7.0146 | −10.4723 | +10.2591 | 0.4956 | −93.09 | +129.74 |
| DEV 2019-2022 | 24,886 | **−0.0226** | +0.0297 | 7.2431 | −10.7018 | +10.6195 | 0.4972 | — | — |
| **TEST 2024** | 12,432 | **−0.0225** | +0.0610 | 6.5333 | −9.9747 | +9.5964 | 0.4923 | — | — |

**Reading it honestly.** The shortfall is **two-sided and centred on zero**. The standard error is
`sd / √n = 7.0146 / √37318 = 0.0363 bp`, so the mean of −0.0225 bp is **0.62 SE from zero** — not
distinguishable from no shortfall. The schedule does **not** systematically pay up against arrival,
and it does **not** systematically beat arrival either. The distribution is wide (≈ ±10 bp at the
5/95 tails) because the outcome is dominated by the market's own 1–2 hour drift, not by the schedule.

### 4b. Against the TWAP benchmark

| window | mean IS vs TWAP (bps) | median |
|---|---:|---:|
| ALL | **+0.0000** | −0.0001 |
| TEST 2024 | **+0.0001** | −0.0001 |

The Almgren-Chriss front-weighting `exp(−k i / (H−1))` with `k = risk_aversion × sigma × 10 ≈ 4e-3`
is **numerically indistinguishable from uniform**, so the plan ≈ [1/3, 1/3, 1/3] and the schedule's
VWAP **is** the horizon TWAP. `IS_vs_TWAP ≈ 0` is therefore a **correctness check on the port**, not
a result: a schedule that tracked anything but TWAP here would be a bug.

### 4c. Schedule adherence (deterministic property)

| | ALL | DEV | TEST |
|---|---:|---:|---:|
| parents where slices sum EXACTLY to the parent | **1.00000** | 1.00000 | **1.00000** |
| parents where every slice is within the cap | 0.99995 | 0.99995 | **1.00000** |
| fill % | 100.00 | 100.00 | 100.00 |
| refusals (cap could not absorb inside the horizon) | 2 | 2 | **0** |

The plan sums exactly on **every** admissible parent. The **2** cap violations are the two bars with
tick volume < 4: the schedule is **refused** there (`cap × horizon = 0.1 × v × 3 < 1.0`), and the
EA's ConfigError fallback then sends a **single 1.0-lot slice — which exceeds the cap**. That is a
measured property of the shipped fallback, reported here rather than smoothed over.

### 4d. Participation rate vs the cap

| | ALL | TEST |
|---|---:|---:|
| mean participation (slice lots / bar tick volume) | 2.3658e-4 | 2.3700e-4 |
| max participation | 1.0 (a refusal bar) | 0.0186 |
| mean cap (`0.10 × arrival-bar tick volume`) | 359.51 lots | 360.1 lots |
| cap binds? | **only on the 2 degenerate bars** | **no** |

**The participation cap as implemented cannot bind on a liquid bar.** `cap = 0.10 × the arrival bar's
TICK volume` is ~360 lots against a **1-lot** parent — roughly **360× looser** than the order — so
the schedule is admissible essentially everywhere and the cap is not a live constraint. This is an
honest property of the benchmark: its binding constraints are the **horizon** and the **arrival
price**, not participation. (It is also why the slice plan is uniform rather than cap-shaped.)

---

## 5. The instrument mismatch — the P&L gate is the wrong instrument

The frozen `harness/fix_contract.py` `ReSpec` is a **P&L instrument**: `verdict()` derives
`fixed` / `still-losing` from a `total_return`. **This unit is not a strategy, so a P&L verdict on it
is the wrong instrument**, and none is entered. The record is still written — the wave requires it —
and it says so:

| field | value |
|---|---|
| `bot_id` | `Apex_ExecutionAC` |
| `dev` / `test` | `("2019-01-01","2022-12-31")` / `("2023-01-01","2024-12-31")` |
| `rule` (frozen) | make it the honest EXECUTION BENCHMARK (Path (a)); no directional signal invented |
| `params` | `horizon_bars=3, target_lots=1.0, participation_cap=0.10, risk_aversion=1.0, stop_distance_pts=200.0, objective=implementation_shortfall_bps` |
| `attribution.separation` | `realised_trades=444, realised_winners=0, realised_stop_share=1.0` (the measured defect that motivates the decision) |
| `dev_result` / `test_result` | `total_return = None` (NOT MEASURED — there is no P&L) |
| `verdict()` | **`not-measured`** (by construction) |
| declared objective | recorded **above** in §4 and in `out/wave_fix2/G5.json` under `objective_measurement` |

The honest reading: **there is no P&L to judge, so no P&L verdict is claimed.** The measurement that
*is* claimed is the declared objective in §4.

---

## 6. Disclosure (required)

**No window in this programme is virgin.** DEV (2019-2022) and TEST (2024) have both been read by
earlier waves (F5 read both; the archived tester grid itself spans 2019-2024). The protocol is a
**discipline** — freeze the rule before reading the test window — it is **not** a claim of
uncontaminated out-of-sample data. Do not infer a clean split.

Three further honest limits:

1. **The TEST window is 2024 ALONE.** There is no 2023 archived report for `Apex_ExecutionAC` on
   disk, so the protocol's "2023-2024" is one year in measurement.
2. **This is a port, not a tester run.** The bars are the terminal's real M1 history resampled to H1;
   the fills are modelled at the bar open (bid) or bar open + spread (ask). The tester's own
   tick-level fill sequence is not reproduced.
3. **The arrival-sweep is a benchmarking protocol, not the EA's runtime behaviour.** The EA works one
   parent per run; the port sweeps every bar as an arrival to characterise the schedule. Stated, not
   hidden.

---

## 7. Commands behind every number

```bash
cd /Users/ahmedhassan/knowledge/mql5-bots

# the whole G5 protocol: defect, objective on ALL/DEV/TEST, data validation, record
PYTHONPATH=$PWD:$PWD/src /usr/bin/python3 -m mql5bots.respec.g5_execution_ac
#  -> MEASURED DEFECT closed=455 realised=444 carried=11 realised_winners=0 realised_stops=444
#  -> ALL   IS mean=-0.0225 median=+0.0322 sd=7.0146  sums_exactly=1.0000
#  -> TEST  IS mean=-0.0225 median=+0.0610 sd=6.5333  refused=0
#  -> DATA VALIDATION (2024): 51 of 62 archived BUY fills land inside the rebuilt minute range

# the EA must compile: 0 errors (the log is the signal; the exit code is 1 even on success)
/usr/bin/python3 harness/mql5_compile.py mql5/Apex_ExecutionAC.mq5 /tmp/g5_compile.log

# the fleet's static conformance gate
/usr/bin/python3 tools/check_mql5.py mql5/Apex_ExecutionAC.mq5

# the tests
/usr/bin/python3 -m pytest tests/test_fix2_execution_ac.py -ra
```

The M1 history the bars come from: `~/Library/Application Support/net.metaquotes.wine.metatrader5/
drive_c/Program Files/MetaTrader 5/Bases/MetaQuotes-Demo/history/EURUSD/<year>.hcc` (2019-2024).

---

## 8. Verdict

| question | answer |
|---|---|
| is the rewrite honest? | **YES** — declares itself not a strategy, declares a non-P&L objective, has no profit exit, stop declared a risk control, one `OrderSend(`, no re-entry |
| does it compile? | **YES — 0 errors, 0 warnings**; static conformance `ok` |
| what IS it? | an **Almgren-Chriss execution scheduler** (Path (a)) — **NOT a strategy** |
| declared objective, measured | **implementation shortfall vs arrival: mean −0.0225 bp (0.62 SE from zero), sd 7.01 bp, 49.6 % favourable** over 37,318 parents on real EURUSD H1 2019-2024; vs TWAP ≈ 0.0000 bp |
| schedule adherence | **slices sum EXACTLY to the parent on 100.00 %** of parents; cap respected on 99.995 % (2 degenerate-bar refusals override it) |
| participation cap | **does not bind** on liquid bars (~360× looser than the 1-lot parent) |
| P&L reported? | **NO** — this is not a strategy; no P&L is reported or implied |
| `ReSpec.verdict()` | **`not-measured`** — the P&L gate is the WRONG instrument for an execution benchmark |
| launchable as a strategy? | **N/A — it is not a strategy.** As an execution tool it is honest, measured, and shortfall-neutral vs arrival. |
