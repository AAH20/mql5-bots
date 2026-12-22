# BOTS.md — per-bot documentation and measured status

**Grounding rule for this file:** every number below was produced by a run on this host and is
reproduced from `out/fleet_bench.txt` (the fleet benchmark) and `docs/FLEET.md` (verified state).
Nothing here is an estimate. Where a value was not measured it says **not measured**. Where a
value is a synthetic-fixture artifact it says so.

> **CORRECTION (supersedes the compile claims below).** This file was written during a wave when
> MetaEditor was absent, and it says so in three places. **That is no longer true.** MetaTrader 5
> and MetaEditor are now installed under Wine, and **all six bots compile**: `mql5/*.mq5` exists
> for every bot and a fresh `mql5/*.ex5` has been produced for each (`Audit_Trail` 21816 B,
> `Execution_AC` 14560 B, `News_Guard` 17162 B, `ONNX_Bridge` 16644 B, `Quote_Ladder` 15912 B,
> `Risk_Governor` 10580 B). `tools/check_mql5.py` remains **static conformance only — it does not
> compile**. What is still **not** true is any claim of *trading performance*: no bot has been run
> in a Strategy Tester against broker data and no live signal exists for any of them. Every number
> in the tables below is a **synthetic-fixture artifact**.
>
> **Status of the per-bot ".mq5 not present yet" notes below:** they are wave-time snapshots.
> All six `.mq5` files are now present and compiled; `_TEMPLATE.mq5` is a template with no `.ex5`.

The fleet's single source of truth for numbers is `harness/evaluate.py`; it returns `None` (printed
`n/a`) rather than inventing a figure when a metric cannot be computed.

**Live-tree snapshot.** This wave is multi-agent and the tree moved while this document was being
written. The state below was observed at my final verification run: **6 strategies registered**
(`audit_trail`, `execution_almgren_chriss`, `news_guard`, `onnx_bridge`, `quote_ladder`,
`risk_governor`) and **3 of the 6 `.mq5` files present** (`Risk_Governor.mq5`, `Execution_AC.mq5`,
`ONNX_Bridge.mq5`). `Quote_Ladder.mq5`, `Audit_Trail.mq5` and `News_Guard.mq5` are still being
written by sibling agents. Where a per-bot status differs from `docs/FLEET.md` (frozen 2026-10-11),
the per-bot note says so explicitly rather than silently diverging.

---

## Measured fleet benchmark (synthetic golden fixture, 500 bars)

Reproduced from `out/fleet_bench.txt` lines 4–10 (identical to `docs/FLEET.md` lines 53–59):

| strategy | trades | return | sharpe | maxDD | PF | PSR | breaches |
|---|---|---|---|---|---|---|---|
| risk_governor | 19 | +0.0434 | 6.3731 | 0.0157 | 2.7489 | 0.9887 | 0 |
| onnx_bridge | 3 | +0.0311 | 3.1485 | 0.0032 | 10.9792 | 0.9483 | 0 |
| execution_almgren_chriss | 3 | +0.0119 | 2.8689 | 0.0024 | 5.9574 | 0.9141 | 0 |
| news_guard | 0 | 0.0000 | n/a | 0.0000 | n/a | n/a | 0 |
| **quote_ladder** | **395** | **−0.2002** | **−60.4304** | **0.2002** | 0.0354 | 0.0000 | 0 |

> The Sharpe column is an artifact of the generator (deterministic, low-noise, hourly bars,
> annualized ×6048). It proves the machinery computes real metrics; it says nothing about live
> performance. Using it externally would repeat the exact defect the portfolio audit confirmed
> in `apex-firmware` (`base_pipeline_ns = 325.0`) and `tool-foundry` (a "compiler" that only
> hashes its input). See `docs/FLEET.md` lines 64–68.

Crash fixture (`out/fleet_bench.txt` lines 13–19): `quote_ladder` −0.1806 (maxDD 0.1806),
`risk_governor` +0.0309, `onnx_bridge` −0.0163, `execution_almgren_chriss` +0.0020, `news_guard`
0 trades. Zero risk-gate breaches in every run.

---

## Bot #1 — ONNX bridge (neural signal EA)

- **What it does.** Consumes a frozen, ordered feature vector, standardises it with a **stored**
 scaler, and scores it through a pure-Python MLP (softmax over two logits). Emits a `buy`/`sell`
 when confidence clears `min_confidence`, else `hold`. The point of the bot is the ONNX
 train/serve plumbing: the feature order and scaler ship with the model so serving normalises
 exactly as training did.
- **Invariants.** Feature order is a frozen contract (`FEATURES`, pinned by test); the scaler is a
 pure function of its stored parameters (no live-window recomputation — the classic train/serve
 skew bug); a non-finite feature vector yields `hold`, never a guess; every entry carries a
 stop; `decide` routes through `hard_gate` first.
- **Python module.** `src/mql5bots/onnx_bridge.py` (`OnnxBridge`, registered as `onnx_bridge`).
- **.mq5 counterpart.** `mql5/ONNX_Bridge.mq5` — **present** (written by a sibling agent during this
 wave; mapped in `harness/parity.py` `REFERENCE_MAP`). `discover_eas` finds it.
- **MEASURED status.** Golden fixture: 3 trades, return +0.0311, Sharpe 3.1485, maxDD 0.0032,
 PF 10.9792, PSR 0.9483, 0 breaches (`out/fleet_bench.txt` line 8). Crash fixture: 4 trades,
 −0.0163 (`line 17`). **The model is a deterministic, untrained placeholder** (`onnx_bridge.py:15`
 and `_default_weights` at `:64–71`); **no accuracy was measured and none is claimed**
 (`onnx_bridge.py:16`). `torch`/`onnxruntime` are not installed, so no ONNX graph was exported or
 executed — the export path is described and tested for shape only.

## Bot #2 — Risk Governor

- **What it does.** The risk overlay every other bot runs behind. Takes a child strategy's proposed
 `Decision` and passes it, resizes it, or blocks it — it never invents a signal. Blocks new
 entries on drawdown / daily-loss / position-count / no-stop; **closes** an open position when the
 drawdown or daily-loss gate trips (blocking entries alone still lets an open loser run past the
 limit); sizes every entry risk-first (`lots = equity * risk_frac / stop_distance`, capped by
 `max_lot`); counts every action for the audit bot.
- **Invariants.** Hard limits are structural, not remembered; a naked entry becomes a `hold`; a
 zero stop-distance sizes to zero and is blocked rather than dividing by zero; `risk_frac` may
 never be tuned above the hard `max_risk_per_trade` limit; deterministic (no clock, no RNG).
- **Python module.** `src/mql5bots/risk_governor.py` (`RiskGovernor`, registered as `risk_governor`;
 built-in `_BreakoutChild` signal when none is injected).
- **.mq5 counterpart.** `mql5/Risk_Governor.mq5` — **the one working reference EA** in the tree.
 7 INVARIANT markers, 2 `BOOK-REF` lines, `SendEntry` wrapper, `OnDeinit` cleanup.
- **MEASURED status.** Golden fixture: 19 trades, +0.0434, Sharpe 6.3731, maxDD 0.0157, PF 2.7489,
 PSR 0.9887, 0 breaches (`out/fleet_bench.txt` line 10). Crash fixture: 12 trades, +0.0309
 (`line 19`). Evolution best on this bot: `risk_frac=0.0043 lookback=5.0 atr_mult=1.0967`,
 raw objective 21.190 → deflated-haircut 15.758 over **72 trials actually evaluated**
 (`out/fleet_bench.txt` line 22). Sabotage proof (drawdown gate disabled → `assert 'buy' == 'hold'`;
 risk resizing disabled → `assert 99.0 == 10.0`) is captured in `out/sab1.txt` and `out/sab2.txt`.

## Bot #3 — Execution scheduler (Almgren–Chriss)

- **What it does.** An execution **tool**, not a signal: it slices a large order across a horizon
 to limit market impact, under a participation cap. Slices are front-loaded as volatility and
 risk-aversion rise. The schedule always sums exactly to the order size.
- **Invariants.** An order the participation cap cannot absorb inside the horizon raises
 `ConfigError` rather than being silently overfilled; every slice respects the cap and the
 remainder is redistributed to slices with room; slices are non-negative; deterministic.
- **Python module.** `src/mql5bots/execution_almgren_chriss.py` (`ExecutionEA` +
 `ExecutionScheduler`, registered as `execution_almgren_chriss`).
- **.mq5 counterpart.** `mql5/Execution_AC.mq5` — **present** (written by a sibling agent during this
 wave; mapped in `REFERENCE_MAP`).
- **MEASURED status.** Golden fixture: 3 trades, +0.0119, Sharpe 2.8689, maxDD 0.0024, PF 5.9574,
 PSR 0.9141, 0 breaches (`out/fleet_bench.txt` line 6). Crash fixture: 3 trades, +0.0020
 (`line 15`).

## Bot #4 — Audit trail (tamper-evident hash chain)

- **What it does.** An append-only hash chain over trade records: each record commits to the
 previous record's digest, so editing any past record breaks verification **at that index**.
 Truncation (which internal links alone cannot catch) is caught by `seal` snapshotting
 `(length, head)` and `verify` comparing against it. The chain is a pure function of its content
 (no timestamps, no object identity), so two fresh trails built from the same records hash
 identically — anyone can recompute it.
- **Invariants.** Editing a past record is detected at the exact first-broken index; truncation
 after a seal is detected; appending after a seal invalidates the seal; an empty record is
 rejected; JSON round-trip still verifies.
- **Python module.** `src/mql5bots/audit_trail.py` (`AuditTrail` + `canonical_json`) — **the
 hash-chain component.**
- **.mq5 counterpart.** `mql5/Audit_Trail.mq5` — **not present yet** (mapped in `REFERENCE_MAP`).
- **MEASURED status.** Component: 11 tests pass (`tests/test_audit_trail.py`). Sabotage proof
 (tamper detection disabled → `assert True is False`) is in `out/sabB.txt`. **No benchmark row:
 this bot records decisions, it does not trade**, so `fleet_report` emits no line for it.
 **Status caveat — live tree:** `docs/FLEET.md` line 15 recorded the `audit_trail` **EA wrapper as
 not registered (the one xfail)**. That xfail is now **cleared**: `audit_trail` is a registered
 strategy (confirmed by `registry.all_strategies` and a clean `tests/test_conformance.py`). The
 `.mq5` file itself (`mql5/Audit_Trail.mq5`) is still **not present** — the sibling agent added the
 registered reference first. This document states the observed state rather than assuming an
 outcome.

## Bot #5 — Quote ladder (inventory-controlled market making)

- **What it does.** Quotes a bid and an ask around a reservation price that skews against current
 inventory (Avellaneda–Stoikov style): hold too much and the whole ladder shifts down to encourage
 selling; hold too little and it shifts up. It is **spread capture with hard inventory limits** —
 it is **not** a latency product and makes **no speed claim** of any kind.
- **Invariants.** Quotes skew down when long and up when short; reservation price is monotonic in
 inventory; spread is positive and widens with volatility; the inventory cap is hard and doubles
 as the stop, so the fleet's stop-always invariant holds; the source is asserted (by test) to
 contain no `microsecond`/`nanosecond`/`ultra-low-latency`/`hft`/`colocation` claim.
- **Python module.** `src/mql5bots/quote_ladder.py` (`QuoteLadder`, registered as `quote_ladder`).
- **.mq5 counterpart.** `mql5/Quote_Ladder.mq5` — **not present yet** (mapped in `REFERENCE_MAP`;
 being written by a sibling agent).
- **MEASURED status — a loser, stated plainly.** Golden fixture: **395 trades, return −0.2002
 (−20.0%), Sharpe −60.4304, maxDD 0.2002 (pinned at the 20% hard limit), PF 0.0354, PSR 0.0000**,
 0 breaches (`out/fleet_bench.txt` line 9; `docs/FLEET.md` lines 59 and 79–83). Crash fixture:
 394 trades, −0.1806. It quotes symmetrically around a reservation price and pays the spread 395
 times. **The strategy was deliberately NOT tuned to the fixture** — fitting to synthetic data is
 the exact defect this fleet bans. A real edge needs real order-flow data that no fixture can
 supply. Documented as a loss, not hidden and not "fixed".

## Bot #6 — News / calendar guard

- **What it does.** A **veto layer**: wraps a child strategy and blocks entries inside a window
 around scheduled events. It is not a standalone bot.
- **Invariants.** The clock is **injected** (default is a frozen constant `0.0`, never `now`) so
 the guard is reproducible and testable; a **missing calendar fails closed** — it blocks and
 counts, because failing open would silently trade straight into an event.
- **Python module.** `src/mql5bots/news_guard.py` (`NewsGuard`, registered as `news_guard`; built-in
 `_BreakoutChild` when no child is injected).
- **.mq5 counterpart.** `mql5/News_Guard.mq5` — **not present yet** (mapped in `REFERENCE_MAP`;
 being written by a sibling agent).
- **MEASURED status.** Golden and crash fixtures: **0 trades by default** (`out/fleet_bench.txt`
 lines 7 and 16) — with no calendar supplied the guard fails closed, so it opens nothing. Correct
 for a veto layer; a reminder it is not a standalone bot (`docs/FLEET.md` line 84). Sabotage proof
 (guard made to FAIL OPEN → `assert 'buy' == 'hold'`) is in `out/sabA.txt`.

---

## Honest constraints that apply to every bot

1. **Synthetic data only.** All numbers come from `harness/market.py`'s seeded generator
 (`golden_bars`, `stress_bars`) — a fixture that exercises logic, **never** market data
 (`harness/market.py:6–8`). Real-data validation is an open, unmet gate.
2. **Compilation is now possible and done.** MetaTrader 5 + MetaEditor are installed under Wine and
 all six bots have a fresh `.ex5` (see the CORRECTION note at the top). What remains unmet is
 **execution evidence**: no Strategy Tester run against broker data, and no live signal for any
 bot. `tools/check_mql5.py` is **static conformance only — it does not compile and must not be
 described as compiling** (`tools/check_mql5.py:5–8`).
3. **No fabricated metrics.** No bot hardcodes a latency, win-rate, Sharpe or return constant.
 Every figure is produced by a run of `harness/evaluate.py`, which returns `None` rather than a
 plausible number when a metric is undefined.
4. **The remaining `.mq5` files and the onnx_export parity harness are the open work items** — as
 of my final run, `Quote_Ladder.mq5`, `Audit_Trail.mq5` and `News_Guard.mq5` are unwritten, and
 `harness/onnx_export.py` has failing tests (`tests/test_onnx_export.py`). This document states
 their status rather than assuming it done. `docs/FLEET.md` lines 148–150 lists the plan.
