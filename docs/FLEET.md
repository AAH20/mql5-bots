# FLEET.md — mql5-bots build state

**Generated:** 2026-10-12 · **Grounding:** every number below came from a command run on this host.
Superseded details live in `docs/BOTS.md` (per-bot) and `docs/WAVE_BRIEF.md` (the wave contract).

## Headline

**Six bots, six MQL5 Expert Advisors, all six compiled, `280 passed / 4 skipped / 0 failed`.**

```
MQL5 end-to-end report
PASS mql5/Audit_Trail.mq5 [compiled -> Audit_Trail.ex5]
PASS mql5/Execution_AC.mq5 [compiled -> Execution_AC.ex5]
PASS mql5/News_Guard.mq5 [compiled -> News_Guard.ex5]
PASS mql5/ONNX_Bridge.mq5 [compiled -> ONNX_Bridge.ex5]
PASS mql5/Quote_Ladder.mq5 [compiled -> Quote_Ladder.ex5]
PASS mql5/Risk_Governor.mq5 [compiled -> Risk_Governor.ex5]
passed=6 failed=0 skipped=0 total=6
```

The earlier claim in this file — *"MQL5 cannot be compiled or executed on this host"* — is
**retired**. MetaEditor is installed under Wine; see `~/knowledge/mt5-install/README.md` and the
`mql5-headless-compile-macos` skill.

## What exists and is verified

| Item | State | Evidence |
|---|---|---|
| Frozen interfaces (`src/mql5bots/core.py`) | done | `Tick/Bar/RiskLimits/Position/AccountState/Decision/BookRef/BotStrategy`, `position_size` |
| Shared hard risk gate (`src/mql5bots/gate.py`) | done | every strategy calls it first, so limits are structural not remembered |
| Auto-discovery registry | done | bare `import mql5bots` → **6** registered strategies |
| **Bot #1 ONNX bridge** (`onnx_bridge.py`) | done | frozen feature spec, stored scaler, pure-Python scorer; + `harness/onnx_export.py` descriptor, parity bit-identical on the placeholder, 6-sig-digit floor on an entropic fixture |
| **Bot #2 Risk Governor** (`risk_governor.py`) | done | 12 tests |
| **Bot #3 Execution scheduler** (`execution_almgren_chriss.py`) | done | slice plan, participation cap, front-loading, unfillable-order path |
| **Bot #4 Audit trail** (`audit_trail.py`) | done | hash chain; **strategy now registered — the last xfail is cleared** |
| **Bot #5 Quote ladder** (`quote_ladder.py`) | done | measured as a loser — see findings |
| **Bot #6 News/calendar guard** (`news_guard.py`) | done | injected clock, fails closed on a missing calendar |
| Six EAs (`mql5/*.mq5`) | done | all six compile: `0 errors, 0 warnings` each, `.ex5` on disk |
| EA template (`mql5/_TEMPLATE.mq5`) | done | frozen skeleton; excluded from gates by design |
| Static gate (`tools/check_mql5.py`) | done | `checked=6 failed=0`; directory **and** file modes |
| Parity harness (`harness/parity.py`) | done | all five declared risk caps compared against the reference |
| MQL5 e2e harness (`harness/mql5_e2e.py`) | done | discover → compile → assert `.ex5` → parity → per-EA report |
| Evolution bench (`harness/evolution_bench.py`) | done | multi-fixture, reports trials + deflated haircut |
| Report generator (`tools/report_benchmarks.py`) | done | refuses to emit an unmeasured metric |
| Docs (`docs/BOTS.md`, `mql5/README.md`) | done | per-bot docs + honest-claim audit |

### Test evidence (real runs, un-piped)

```
python -m pytest tests/ -ra -> 280 passed, 4 skipped in 3.32s (exit 0)
python tools/check_mql5.py mql5/ -> checked=6 failed=0 (exit 0)
MQL5_E2E_REAL_COMPILE=1 pytest tests/test_mql5_e2e.py -> 24 passed in 9.19s
```

The 4 skips are all legitimate and each names its reason: real Wine compile opt-ins
(`MQL5_COMPILE_TESTS`, `MQL5_E2E_REAL_COMPILE`) and `onnxruntime` being absent by constraint.

## The wave: 10 agents, and what it actually produced

Ten agents ran with disjoint file scopes against a binding brief on disk. Beyond the artefacts,
the wave's highest-value output was **defects found in files the agents did not own** — reported
as leads with reproducers rather than fixed, which is exactly right.

### Two real defects, both confirmed and fixed (TDD, RED → GREEN)

**1. `tools/check_mql5.py` reported a silent FALSE GREEN on a file path.** Found independently by
**five** agents. `main` did `os.walk(root)`; over a regular file that yields nothing, so it
printed `checked=0 failed=0` and returned 0 — on the exact invocation the brief handed every
agent. One agent proved it against a file with 12 real violations: exit 0.

```
before: python tools/check_mql5.py mql5/Bad.mq5 -> checked=0 failed=0 exit 0
after: python tools/check_mql5.py mql5/Bad.mq5 -> checked=1 failed=1 exit 1
```

A non-existent path now returns 2 instead of a cheerful 0.

**2. `harness/parity.py` compared only `max_risk_per_trade`.** Its own docstring claimed it
verified "declared risk inputs" plural. A declared `InpMaxDrawdown = 0.99` (5× the fleet cap)
and `InpMaxLot = 500.0` (500×) **both passed the gate** — the four caps that actually bound loss
were unguarded. Now all five are compared, and only keys the caller supplies, so existing
callers keep their behaviour.

Both fixes have their own test files (`tests/test_check_mql5_cli.py`,
`tests/test_parity_risk_limits.py`) written before the fix and watched fail.

### Leads still open (not defects in the artefacts, real gaps)

| Lead | Where | Assessment |
|---|---|---|
| `max_positions` breach guard is dead code | `harness/evaluate.py:167` | reached only when `pos is None`, so it can never fire; the e2e runner holds ≤1 position |
| `set_params` called outside the `try` | `harness/evaluate.py:116` | an out-of-range param raises out of `run_e2e` instead of being recorded in `result.errors` |
| No-op ternary | `harness/evaluate.py:116` | both branches identical (cosmetic) |
| `REQUIRED_INVARIANTS` duplicated | `tools/check_mql5.py:21` vs `harness/parity.py:22` | two copies can silently diverge; the brief names parity as authoritative |
| Repo is **not** a git repository | repo root | `git status` → `fatal`; byte-for-byte restore discipline relies on hashes, not git |
| Real-data validation | — | no Strategy Tester run, no broker data. **Everything measured is synthetic.** |

## Measured fleet benchmark (synthetic fixture)

| strategy | trades | return | sharpe | maxDD | PF | PSR | breaches |
|---|---|---|---|---|---|---|---|
| risk_governor | 19 | +0.0434 | 6.3731 | 0.0157 | 2.7489 | 0.9887 | 0 |
| audit_trail | 19 | +0.0434 | 6.3731 | 0.0157 | 2.7489 | 0.9887 | 0 |
| onnx_bridge | 3 | +0.0311 | 3.1485 | 0.0032 | 10.9792 | 0.9483 | 0 |
| execution_almgren_chriss | 3 | +0.0119 | 2.8689 | 0.0024 | 5.9574 | 0.9141 | 0 |
| news_guard | 0 | 0.0000 | not measured | 0.0000 | not measured | not measured | 0 |
| **quote_ladder** | **395** | **−0.2002** | **−60.43** | **0.2002** | 0.0354 | 0.0000 | 0 |

Crash fixture: `quote_ladder` −0.1806 (DD 0.1806), `risk_governor` +0.0309, `onnx_bridge` −0.0163,
`execution_almgren_chriss` +0.0020. Zero risk-gate breaches in every run.

> **Sharpe figures are artifacts of the generator** (deterministic, low-noise, hourly, annualized
> ×6048). They demonstrate the machinery computes real metrics; they say nothing about live
> performance. `news_guard`'s `not measured` cells are the report generator refusing to invent a
> Sharpe for a strategy that never traded — the behaviour it was built to have.

Evolution, multi-fixture, reporting its own search effort:

```
3 fixtures (500/400/300 bars), 216 trials total
aggregate raw 18.428157 -> deflated haircut 1.223094 -> score 15.066832
penalises_search_effort = True
```

### Two findings worth more than a green suite

1. **`quote_ladder` loses money: 395 trades, −20.0%, drawdown pinned at its 20% limit.** It quotes
 symmetrically around a reservation price and pays the spread 395 times. The harness caught it.
 The strategy was deliberately **not** tuned to the fixture — tuning to synthetic data is the
 exact defect this fleet bans. A real edge needs real order-flow data no fixture can supply.
2. **`news_guard` trades zero times by default**: no calendar means fail closed. Correct for a veto
 layer, and a reminder that it is not a standalone bot.

## Honest-claim audit: CLEAN

An independent agent scanned every `.py` and `.mq5` for fabricated constants, unmeasured
performance claims, and placeholder metrics presented as real. Verdict: **free of the
fabricated-constant class** confirmed elsewhere in the portfolio (`apex-firmware`'s
`base_pipeline_ns = 325.0`, `tool-foundry`'s hash-as-compiler).

Every metric is computed by `harness/evaluate.py`, which returns `None` rather than inventing a
figure. The word "placeholder" appears only where the untrained MLP weights are labelled as such,
with an explicit disclaimer of any accuracy. The synthetic fixture is labelled synthetic.

Two docstrings were **stale** and have been corrected in this pass: `tools/check_mql5.py` and
`harness/parity.py` both still asserted "MetaEditor is absent on this host, so no .mq5 can be
compiled". They now describe the static gate as static and point at the real compiler.

## What still CANNOT be done — stated plainly

- **No Strategy Tester run, no broker data.** The `.ex5` files compile but have never traded.
 Every performance number above is a synthetic-fixture artifact.
- **No real `.onnx` graph** is produced or executed — `torch` and `onnxruntime` are absent by
 constraint, so the ONNX bridge ships a numeric descriptor + parity proof, not a model.
- **The MQL5 runtime behaviour is unverified.** Parity binds source to reference; it cannot prove
 the compiled EA does the right thing at runtime. That needs a terminal and a data feed.
- **Concurrent compiles contend on one wineserver.** Compiles must be serialized — this cost the
 wave real time before it was diagnosed.

## Next actions, in order

1. **Real-data validation** — attach a demo account and run the Strategy Tester. This is the only
 remaining gate that matters for the bots' actual claims.
2. Close the `harness/evaluate.py` leads (dead `max_positions` guard, `set_params` outside `try`).
3. De-duplicate `REQUIRED_INVARIANTS` so one contract has one home.
4. `git init` the repo — the byte-for-byte-restore discipline currently leans on hashes alone.
