# FIX2 — Apex_SessionBreak (unit G4): the close that never closed

**Bot:** `Apex_SessionBreak` · **Unit:** G4 of WAVE_FIX2 · **Record:** `out/wave_fix2/G4.json`
**Verdict (derived by the frozen `ReSpec` contract): `still-losing`** — the DEFECT is fixed; the
STRATEGY is still a loser, and that is reported as the result, not papered over.

> **TIMEFRAME DEVIATION — read this before any number below.**
> The bot's spec timeframe is **M15**. M15 history is **UNAVAILABLE on this host**, so every
> measurement in this unit is **EURUSD H1** with the 1-minute-OHLC tester. This is a **LABELLED
> DEVIATION**: it is *not* the designed experiment, and no H1 result here may be reported as one.

> **DISCLOSURE — no window here is virgin.** DEV (2019–2022) and TEST (2023–2024) have both been
> read by earlier waves. The split is a **discipline** (freeze the rule before reading TEST), not a
> claim of uncontaminated out-of-sample data. The BASELINE is the **unmodified** bot on the **same**
> window, re-derived here from its deals — not trusted as a summary.

---

## 1. The root cause, REPRODUCED (not taken on trust)

**The time stop's close order named no position.** `CloseOwnPositions()` sent an
`ORDER_TYPE_DEAL` in the opposite direction **without `req.position`**. This tester's account is a
**hedging** account (the reports hold two opposite positions at once and close each one separately
— netting makes that impossible), and on a hedging account an opposite market order that names no
position is a **NEW POSITION**, not a close. So the time stop did not flatten anything: it opened a
**naked hedged position** and left the original one running.

Read off the archived 1-minute-OHLC reports (`docs/multi_year_sessionbreak/`, 6 files, 2019–2024) —
`defect_reproducer()` in `src/mql5bots/respec/g4_session_break.py`, printed in
`out/wave_fix2/G4_run.txt`:

| Census (21 trades) | Count |
|---|---|
| Entries | 21 |
| … carrying a **STOP** | **15** |
| … carrying **NO STOP** | **6** ← an ENTRY-side position with no stop, violating `stop-always` |
| Exits by stop (`sl …`) | 15 |
| Exits by **TIME STOP** (strategy) | **0** ← the EA ships one; it never fired |
| Exits at the test boundary (`end of test`) | 6 |
| Realised net | **−221.12 USD** |
| Reported net | **+575.52 USD** — the difference *is* the boundary carry |

Four independent proofs, all from the two tables:

* **P1 — 6/6.** Every order that carries no stop loss is an **`in`** deal: it *opened* a position.
  Every order the EA sent as an *entry* carries one. A closing deal passes `stopPrice = 0.0` — which
  is why the mis-executed closes are the only stop-less orders in the entire archive.
* **P2 — 6/6.** Each of those 6 orders is stamped **exactly `InpHoldBars − 1` = 5 hours after the
  SIGNAL BAR** of the still-open position it hedges, opens the **opposite** side at **that
  position's own volume**, and carries no stop. That is the fingerprint of `CloseOwnPositions()`.

  | Year | The mis-executed close | Hedges | Due (= entry signal bar + 6 h) | Fired |
  |---|---|---|---|---|
  | 2019 | order 3 `buy` 0.07 @ 20:00 | order 2 `sell` (15:00) | 2019-01-02 20:00 | **MATCH** |
  | 2020 | order 3 `buy` 0.08 @ 17:00 | order 2 `sell` (12:00) | 2020-01-02 17:00 | **MATCH** |
  | 2021 | order 3 `sell` 0.07 @ 17:00 | order 2 `buy` (12:00) | 2021-01-04 17:00 | **MATCH** |
  | 2022 | order 19 `buy` 0.07 @ 17:00 | order 18 `sell` (12:00) | 2022-01-14 17:00 | **MATCH** |
  | 2023 | order 5 `buy` 0.08 @ 21:00 | order 4 `sell` (16:00) | 2023-01-05 21:00 | **MATCH** |
  | 2024 | order 3 `buy` 0.08 @ 18:00 | order 2 `sell` (13:00) | 2024-01-02 18:00 | **MATCH** |

* **P3 — 6 witnesses.** Two opposite positions are open simultaneously in every year and each is
  closed by its own `out` deal ⇒ the account is **hedging**.
* **P4.** `time_stop_exits == 0` across all 21 trades.

**Why this produced 1–3 trades a year.** After the mis-close the EA holds **two** positions, so
`CountOwnPositions() > 0` makes `OnTick` return early on every subsequent tick: no further entry is
ever considered, and the year's headline P&L is one accidental position marked to market at an
arbitrary calendar boundary. Also visible in the archive: **the unmodified bot has ZERO realised
winners in all six years** (`tester_baseline.per_year[*].realised_winners == 0`) — every realised
trade it ever closed was a stop-loss.

### The "out-of-session winners" — investigated and answered

The brief flagged that the winners were all entered outside the EA's own `[8, 16)` session window
while the in-session entries all lost. Reproduced exactly:

* **13 in-session entries — 13 losses.**
* **8 out-of-session entries**, of which **6 are the carried legs** (the mis-executed closes) and
  **3 of those 6 belong to a winning year** — 2020 (+876.53), 2021 (+648.69), 2023 (+378.47), all
  carried to the boundary.

**This is not a session edge, and it is not a finding about sessions at all: it is the bug's
fingerprint.** `CloseOwnPositions()` has **no session gate**, so a position it creates *cannot* have
passed the EA's entry filter. The "winners" are the *time stop's own accidental positions*, held
across a favourable FX trend until the calendar boundary. There is nothing to promote here, and the
fix removes the phenomenon entirely (below).

---

## 2. The fix

`mql5/Apex_SessionBreak.mq5`, two structural changes — no parameter was tuned:

1. **A close names the position it closes.** `SendDeal(...)` takes the position ticket and writes
   `req.position`; `CloseOwnPositions()` passes `PositionGetTicket(i)`. On a hedging account this is
   what makes a close a close. **One `OrderSend(` call site is preserved**, so the fleet's static
   gate (`test_ea_routes_every_order_send_through_sendentry`) still holds.
2. **An entry's stop must be on the correct side of the market** (BUY: `stop < price`; SELL:
   `stop > price`), else the entry is refused. "Every entry carries a stop" is now true of the
   **order that is sent**, not merely of the request. The zero-stop refusal is unchanged.

**Compile — mandatory, and clean:**

```
$ bash ~/knowledge/mt5-install/compile_mql5.sh mql5/Apex_SessionBreak.mq5
   Result: 0 errors, 0 warnings, 976 ms elapsed, cpu='X64 Regular'
 ok  compiled: 0 errors, 0 warnings -> Apex_SessionBreak.ex5 ( 20K)
```

(This MetaEditor returns exit 1 even on success — the log's `Result:` line is the signal.)

---

## 3. The measurement — the fixed bot on the SAME window and config

Both grids are **this unit's own runs**, read back from their own reports
(`out/wave_fix2/g4_reports/{baseline,fixed}/`): MT5 Strategy Tester, EURUSD, **H1**, 1-minute-OHLC bars,
1:1 leverage, 10 000 USD, one pass per calendar year, serialized under
`~/knowledge/mt5-install/tester_lock.sh` (the host is OOM-prone with the whole wave running).

| Year | BASELINE trades | BASE time-stops | BASE carried | BASE net | **FIXED trades** | **FIXED time-stops** | **FIXED carried** | **FIXED net** |
|---|---|---|---|---|---|---|---|---|
| 2019 | 2 | 0 | 1 | −136.54 | **229** | **93** | **0** | **−134.20** |
| 2020 | 2 | 0 | 1 | +860.37 | **227** | **114** | **0** | **+126.07** |
| 2021 | 2 | 0 | 1 | +633.92 | **246** | **107** | **0** | **−208.04** |
| 2022 | 10 | 0 | 1 | −628.32 | **221** | **86** | **0** | **−391.09** |
| 2023 | 3 | 0 | 1 | +333.59 | **237** | **90** | **0** | **+259.12** |
| 2024 | 2 | 0 | 1 | −487.50 | **241** | **93** | **0** | **−372.40** |
| **All** | **21** | **0** | **6** | **−221.12 realised / +575.52 reported** | **1401** | **583** | **0** | **−720.54** |

**The baseline grid is a fresh run of the UNMODIFIED `.ex5`** (restored from a byte copy of the
pre-fix build, `md5 2b365f219fe0da259c930e5980ed708c`) and it **reproduces the archived reports
exactly** — 21 trades, 15 stop exits, **0** time-stop exits, 6 boundary carries, realised −221.12,
reported +575.52, and the same per-year nets. The baseline is therefore measured, not borrowed.

**What the fix did, in one line each:**

* **The time stop fires: 0 → 583 exits** (41.6% of all exits). The defect is gone.
* **Nothing is carried at the boundary: 6 → 0.** Realised net now *equals* reported net (−720.54),
  so there is no boundary-carry illusion left to quote.
* **The OnTick block is gone: 21 trades → 1401.** The bot now trades all year instead of dying in
  early January.
* **Every entry carries a stop**, and 818 of the 1401 exits are stop-outs. Realised winners appear
  for the first time: 74–95 per year (the unmodified bot had **0**, in every year).

**And it still loses.** The gate tests **IMPROVEMENT on the REALISED book**:

| Window | Unmodified (realised) | Fixed (realised) | Gate |
|---|---|---|---|
| DEV 2019–2022 | — | **−607.26** | **False** (1 of 4 years positive, need 3) |
| TEST 2023–2024 | **−78.40** | **−113.28** | **False** (1 of 2 positive, need 2) |

The fixed bot is **34.88 USD *worse* than the unmodified bot on the TEST realised book**, and it
only *looked* better on the reported basis (−113.28 vs −153.91) because the unmodified bot's
reported number was itself inflated by its boundary carry. On the honest measure the fix does not
beat its own baseline. `ReSpec.verdict()` therefore derives **`still-losing`**, and it is right:
2 of 6 years positive, information-free concentration (3.5–6.5%), a net loss.

**Fixing a defect removes a *reason* the bot could not win; it does not supply an edge.** This bot
is now honest, measurable, and unprofitable.

---

## 4. The labelled Python port (a cross-check, NOT the measurement)

`port_simulate()` in the unit module is a **faithful Python port** of the EA's logic over the real
H1 bars **resampled from the terminal's own M1 `.hcc`** — the same history the tester used. It is
**explicitly not a tester run**: no spread, swap or commission, and it acts at each H1 bar's open
rather than tick-by-tick. The TESTER grid above is this unit's authoritative measurement; the
port is here to expose *structure* and to cross-check.

* **Validated on the BUG side first** (a port that cannot reproduce the defect cannot be trusted to
  measure the fix): in `buggy` mode it reproduces the archived deal stream in **5 of 6 years
  exactly on entry times and deal counts**, with per-year nets within 1–7% (spread/swap).
* **The one divergence is diagnosed, not waved away.** The port's stop distances come from a bar
  ATR, and the `.hcc` history carries **spike bars the tester's own bars do not**: measured, the
  port's ATR runs **1.455× the ATR implied by the EA's own stops** (mean over 15 archived stops),
  and the worst case is a spike bar at **2022-01-07 00:00 with a 10.4× the median range**. A wider
  stop can move a stop fill by one bar and so create a time-stop hedge the archive does not have —
  which is precisely 2022 (port 4 trades vs archive 10). `atr_spike_diagnosis()` puts the numbers on
  the record.
* **Fixed-mode cross-check:** 1405 trades, **791** time-stop exits, **0** boundary carries, and
  per-year trade counts within 1 of the tester's (230/228/247/221/237/242 vs 229/227/246/221/237/241).
  The two instruments agree on the **sign of all six years**. Pooled bar-to-bar Sharpe
  **−0.0064** (the port's own definition, disclosed).

---

## 5. What is NOT measured / not claimed

* **M15** — the spec timeframe — is **not measured**; every number is H1 (labelled deviation).
* **No year is missing from either grid**, so no `NOT MEASURED` year is present. Had a year been
  absent it would be reported as **MISSING**, never as a losing year — a `NO REPORT` is not a
  measurement.
* The **Sharpe on the record is `None` (NOT MEASURED)**: the tester's `.htm` carries no bar-by-bar
  equity curve. The port's pooled Sharpe is reported **beside** it, labelled.
* The fix is **not** a claim of profitability, and this unit does **not** recommend the bot for
  launch. `still-losing` stands.
* No window in this programme is virgin (see the disclosure at the top).

## 6. Reproduce

```bash
cd ~/knowledge/mql5-bots
PYTHONPATH=src:. /usr/bin/python3 -m mql5bots.respec.g4_session_break        # full report
PYTHONPATH=src:. /usr/bin/python3 -m mql5bots.respec.g4_session_break --json # write the record
/usr/bin/python3 -m pytest tests/test_fix2_session_break.py                  # 23 tests
bash ~/knowledge/mt5-install/compile_mql5.sh mql5/Apex_SessionBreak.mq5      # Result: 0 errors
```

The module **degrades honestly**: with the MT5 history absent it still writes the record from the
tester grids and the archived baseline, marking the port's fields `NOT MEASURED` rather than
failing or inventing a number.

## 7. Evidence on disk

| Path | What it is |
|---|---|
| `mql5/Apex_SessionBreak.mq5` | the fixed EA (compiles `Result: 0 errors, 0 warnings`) |
| `out/wave_fix2/G4.json` | the MANDATORY machine-readable record for the fan-in unit W1 |
| `out/wave_fix2/G4_run.txt` | this unit's full printed report |
| `out/wave_fix2/g4_reports/fixed/` | the 6 tester reports of the **compiled fixed** `.ex5` |
| `out/wave_fix2/g4_reports/baseline/` | the 6 tester reports of the **UNMODIFIED** `.ex5` on the same window |
| `docs/multi_year_sessionbreak/` | the pre-existing archived reports (read, never modified) |

The `g4_reports/` and `G4_run.txt` entries are this unit's own evidence, written inside its own
`out/wave_fix2/` directory; no other unit's file was touched. `docs/multi_year_sessionbreak/` was
read only.
