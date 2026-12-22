# SYSTEM B — the verification report, packaged as a product

**Unit B1 (WAVE_SYSTEM, Track 2 — the packaged products)**
**Owns:** `tools/verification_report.py`, this doc, `tests/test_system_b_verification.py`,
`out/wave_system/B1.json`.

---

## 1. What this is

Three waves (WAVE_FIX, WAVE_FIX2, WAVE_FIX3) hardened a measurement instrument. This unit is that
instrument **packaged so a stranger can run it**: one command, any bot, an honest report.

```
/usr/bin/python3 tools/verification_report.py BOT.json
```

`BOT.json` is a **bot definition** — the bot's own measured book, its DEV/TEST windows, its own
per-basket cost, and the alternative (buy-and-hold) it could have been spent on instead. The bot is
**DATA**, never a hard-coded id, so the tool runs on a bot it has never seen.

The honest boundary is stated first, because it is the point: **no bot in this fleet has an edge**,
and this product does not supply one. A "winning product" here is a **system and a packaged
product**, never a retro-fitted edge. The report's value is that it tells the truth about a bot —
**including one that fails**, which is the usual outcome. The tool exits `0` only when the decisive
gate certifies the bot, and `3` otherwise.

---

## 2. The five things every report contains

The report is not configurable. It always prints, in this order:

| # | Section | What it answers |
|---|---|---|
| 1 | **Realised / carried split** | is the profit a trade outcome, or a boundary close? |
| 2 | **Attribution** | does any measurable feature separate winners from losers? |
| 3 | **Cost model** | what was charged, and was it *this basket's* cost? |
| 4 | **Out-of-sample result** | what did the bot do on TEST, after cost? |
| 5 | **Decisive gate** | does it beat the alternative it could have been spent on? |

A test pins the five names and their order (`REQUIRED_SECTIONS`).

### 2.1 The realised / carried split

MT5's Strategy Tester **force-closes every position still open when the window ends** and writes
`end of test` on that closing deal. That profit is **CARRIED** — an open position marked to market
at an arbitrary calendar date — never a trade the strategy chose to exit. Across the fleet's 49
archived 1-minute-OHLC per-year reports, that boundary carry was **+16,405.81 USD of profit sitting on
top of a REALISED loss of -19,684.62 USD**; the reported net of -3,278.81 USD was **carry, not
edge**. A report that prints only the reported net hides where the profit came from.

The split reuses the hardened `tools/report_realised.py` path; a deal is REALISED when the strategy
closed it and CARRIED when the boundary did. `reported = realised + carried` is asserted exactly.

### 2.2 The attribution table

The per-feature separation of winners from losers, via the frozen
`harness/feature_separation.separation()`. `auc` is the probability a random winner scores above a
random loser; `0.5` is no separation. **`None` means NOT MEASURED** — a feature with no variation,
or a sample with one class — and it is never printed as `0` or `0.5`.

### 2.3 The cost model, charged PER BASKET

The cost is **the bot's own measured mean**, charged per position change in bps of traded notional
(a round trip is two changes). One programme-wide constant is the defect the cost model exists to
prevent: the fleet's measured means **ranged 22.6 to 124 bps by universe** depending on the basket.
So the definition must declare `cost_bps`, and a definition that does not is **REFUSED** — there is
no silent default. The report prints the charged bps, its basis, the USD charged on TEST, a
round-trip / one-way / gross sensitivity, and the measured reference range to pick from.

### 2.4 The out-of-sample result

The TEST window's book on the REALISED trades, after this basket's cost: trades, gross, cost, net,
total return, positive years against the gate's requirement, concentration, hit rate and the gate.

### 2.5 The decisive gate — `strict_verdict()`

The gate the instrument has always had tests **profitability**: positive net after cost, enough
positive years, concentration below 100%. It does **not** test whether the rule beats simply
**holding the basket** — so a rule that loses to buy-and-hold passes it. That is measured, not
hypothetical: **C3** cleared the literal gate on TEST (**+62.14%** at its measured 22.2 bps cost)
and lost to buy-and-hold on the same window and axis (**+1212.48%**) by **1150.35 pp**.

Beating the alternative is therefore a condition **in** the gate, not a note beside it.
`strict_verdict()` (the frozen `verdict(require_beating_alternative=True)`) refuses a gate pass that
does not beat the alternative:

* **`loses-to-alternative`** — the gate passed, but the rule did not beat the alternative (a tie is
  not beating it). Not a pass, whatever its own P&L says.
* **`alternative-not-measured`** — the gate passed and no alternative was recorded. A pass against
  an unmeasured alternative is refused, not granted.
* otherwise the existing ladder applies unchanged (`fixed` additionally requires the baseline).

---

## 3. The bot definition (the product's input contract)

```json
{
  "bot_id": "HeldOut_Alpha_2026",
  "symbol": "EURUSD",
  "dev":  ["2019-01-01", "2020-12-31"],
  "test": ["2021-01-01", "2022-12-31"],
  "start_equity": 10000.0,
  "contract_size": 100000.0,
  "cost_bps": 30.0,
  "cost_basis": "this basket's own measured mean",
  "cost_round_trip": true,
  "rule": "the bot as defined (no re-specification applied)",
  "trades": [
    {"year": 2021, "side": "buy", "lots": 0.10,
     "entry_time": "2021.06.15 10:00:00", "entry_price": 1.10,
     "exit_time": "2021.06.15 12:00:00",  "exit_price": 1.101,
     "stop_price": 1.095, "take_price": 1.11,
     "profit": 400.0, "commission": 0.0, "swap": 0.0, "comment": "tp 1.11000",
     "features": {"edge": 1.0, "flat": 1.0}}
  ],
  "baseline_test": {"total_return": 0.05, "gate_passed": true},
  "alternative_test_total_return": 0.30
}
```

* **Two book sources.** `trades` is an inline book (a JSON list of deals) — the generic,
  fully-featured path. `reports_glob` points at archived MT5 Strategy Tester `.htm` reports and
  reuses the hardened parser and split (a `.htm` Deals table carries no entry bar, so the cost is
  then NOT MEASURED for those trades, never 0).
* **`features`** per trade drives the attribution; omit it and every feature is NOT MEASURED.
* **`alternative_test_total_return`** is buy-and-hold on the SAME window and date axis. Omit it and
  a gate pass is refused as `alternative-not-measured`.
* **`cost_bps` is required.** A missing cost is a refused definition, not a default.

Run `/usr/bin/python3 tools/verification_report.py --example` for a runnable definition.

---

## 4. A worked example — a bot that passes the old gate and still fails

The `--example` bot **clears** the profitability gate on TEST (net +269.80 after cost, 2/2 years
positive, concentration 0.3007) and still **loses to buy-and-hold** (TEST +2.698% vs +30% on the
same window and axis). The report is honest about it:

```
$ /usr/bin/python3 tools/verification_report.py --example > bot.json
$ /usr/bin/python3 tools/verification_report.py bot.json ; echo "exit=$?"

4. OUT-OF-SAMPLE RESULT (TEST 2023-01-01..2024-12-31)
  trades=6  gross=580.00  cost=310.20  NET=269.80  total_return=0.026980
  years 2/2 positive (need 2)  concentration=0.3007  hit_rate=0.6667
  gate: net>0 yes | years yes | concentration yes -> PASS

5. DECISIVE GATE — strict_verdict() (beat the alternative, or it is not a pass)
  TEST total_return ........ 0.026980
  ALTERNATIVE (buy-and-hold) 0.300000   on the SAME window and axis
  gap vs alternative ....... -27.30 pp
  beats the alternative .... no

  verdict()          : fixed   (profitability gate, back-compatible)
  strict_verdict()   : loses-to-alternative   <-- DECISIVE
  NOT CERTIFIED: the decisive gate did not return 'fixed'.

exit=3
```

`verdict()` — the old, back-compatible gate — certifies this bot as `fixed`. `strict_verdict()`
refuses it as `loses-to-alternative`. That gap is the whole reason the decisive condition exists.

---

## 5. It runs on a bot it has never seen

The bot is data, so the proof is a definition the tool has never seen. `tests/test_system_b_verification.py`
builds a synthetic held-out bot (`HeldOut_Alpha_2026`), plus a book produced by the frozen
`harness.evaluate.run_e2e` from a never-seen strategy, and asserts:

* the realised/carried split is exact (14 closed, 12 realised, 2 carried, realised net 1800.00);
* a constant feature has `auc is None` (NOT MEASURED), a separating one is flagged;
* the cost is this basket's (30 bps), `programme_wide_constant_used` is `False`, and a missing cost
  raises;
* the decisive gate returns `loses-to-alternative`, and a tie is refused too;
* the book arithmetic **agrees exactly** with the wave's frozen
  `mql5bots.respec.fade_extreme.window_economics` / `gate_result` — so the tool cannot drift from
  the instrument it packages.

```
$ /usr/bin/python3 -m pytest tests/test_system_b_verification.py -ra
24 passed in 0.66s
```

---

## 6. The frozen contracts — reused, never rebuilt

| Module | What the product takes from it |
|---|---|
| `harness/fix_contract.py` | `ReSpec`, `strict_verdict`, `record_alternative_test`, `record_baseline_test` — the contract layer and the gate |
| `harness/feature_separation.py` | `separation()` — the AUC, `None` = NOT MEASURED |
| `harness/evaluate.py` | `concentration()` — the gate's concentration term; `run_e2e` measures a never-seen strategy |
| `tools/report_realised.py` | the hardened realised/carried split over MT5 `.htm` reports |
| `tools/mql5_concentration_fix.py` | `BOUNDARY_COMMENT`, `parse_report` — the boundary marker and the parser |

The book arithmetic mirrors `fade_extreme.window_economics` / `gate_result` exactly, and a test
asserts the two agree on a shared book. Nothing frozen was re-specified.

---

## 7. Reproducing the fleet's measured case

The MT5-reports source reproduces the fleet's own books through the hardened split. On
`Apex_FadeExtreme` (2019-2024) it re-derives the manifest's **-1,236.28 reported / -1,284.10
realised** — the measured figure in `docs/FIX_Apex_FadeExtreme.md` — and the `--fleet` mode
re-derives the whole-corpus **+16,405.81 carried on -19,684.62 realised**:

```
$ /usr/bin/python3 tools/verification_report.py --fleet
fleet: 49 reports | carried 16405.81 | realised -19684.62 | reported -3278.81 | flagged 28
```

---

## 8. Honesty rules enforced here

* **`None` = NOT MEASURED, never `0`.** An unmeasured AUC, an unpriceable cost, an empty window and
  an unrecorded alternative all stay `None` and print as `NOT MEASURED`; a zero-trade window yields
  `not-measured`, never a `0.00%` that reads as "broke even".
* **No commercial claim.** No customers, no subscribers, no revenue and no AUM; and the forbidden
  claim vocabulary is never asserted as a measured fact. The rendered report is checked against the
  repo's own claim auditor in a test.
* **A report that loses says so** and exits non-zero. The instrument is useful precisely when the
  answer is "this bot does not beat the alternative".

---

## 9. Disclosure

**No window in this programme is virgin.** DEV and TEST were both read by earlier waves, and for
some clusters the lever was chosen *on* the test window. The protocol is a **discipline**, not a
claim of uncontaminated out-of-sample data. This unit packages the instrument; it makes no claim
that any bot is profitable.

---

## 10. Evidence boundary and commands

**MEASURED HERE:** the realised/carried split of a bot's own book, the per-feature separation of
winners from losers, the per-basket cost overlay, the DEV/TEST gate, and the decisive
`strict_verdict()`. **NOT MEASURED HERE:** no EA is run, no Strategy Tester grid is started, no
market data is fetched and no trade is placed; the book is read from the bot definition.

```
/usr/bin/python3 tools/verification_report.py BOT.json          # the report (exit 0 certified, 3 not)
/usr/bin/python3 tools/verification_report.py BOT.json --json    # the structured report
/usr/bin/python3 tools/verification_report.py --example          # a runnable definition
/usr/bin/python3 tools/verification_report.py --fleet            # the fleet's realised/carried split
/usr/bin/python3 -m pytest tests/test_system_b_verification.py -ra   # 24 passed
```

## Cost decomposition - provenance

Two decompositions of the same fleet are in circulation. Both are internally consistent; they
are ~140 apart on realised, so a reader must know which is which.

| carried | realised | reported | ratio | source |
|---:|---:|---:|---:|---|
| +16,405.81 | -19,684.62 | -3,278.81 | **5.00x** | `tools/verification_report.py --fleet` (current) |
| +16,408.21 | -19,825.41 | -3,417.20 | **4.80x** | an earlier wave (superseded) |

Quote the **5.00x** figure and say which tool produced it.
