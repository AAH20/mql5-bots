# WAVE_LOOP — the continuous evaluation and evolution loop

## The one thing this loop cannot do, stated before it is built

**It cannot manufacture alpha.** It can find an edge, or it can falsify one. A loop that "ensures" a positive result is a p-hacking machine, and the measured evidence for that is already in this repo: **PBO 0.657/0.699** and **MinBTL 33.1 years against 6.0 observed**. Every candidate that failed this programme failed because a gate was applied honestly.

**So the loop's job is the opposite of guaranteeing a winner.** It is to make the alpha claim **continuously falsifiable** — to keep searching, keep evaluating, and keep killing what does not pass. That is what governance can actually deliver, and it is the only version of "continuous exponential evolution" that survives a knowledgeable reader.

## What IS buildable, and is genuinely missing

Right now the evaluation is **manual**: a wave runs, a gate is applied, a verdict is written. Nothing re-evaluates. Nothing accumulates. There is no mechanism that keeps testing candidates as new data arrives, and no record of what was tried.

**The loop closes that gap.** Four components, each with a measured precedent in this repo:

| component | what it does | the precedent |
|---|---|---|
| **Candidate registry** | a declared, versioned set of candidate specifications, each with its hypothesis stated **before** it is run | `harness/fix_contract.py` (pre-registration is already structural) |
| **The gate** | every candidate evaluated under the same conditions: positive net at the **measured** cost, positive IR against buy-and-hold on the identical window, deflated Sharpe, PBO | `tools/verification_report.py`, the A1/A2 gate runs |
| **The deflator** | `n_trials` counted and **reported on every run**, so a family that grows does not silently inflate its own significance | the deflated-Sharpe module wired from `signalterm` |
| **The record** | every evaluation appended to a tamper-evident log: what was tried, what it scored, what was promoted, what was retired, and why | `tools/enforcement_record.py` (the SHA-256 chain already exists) |

## The design constraint that makes it honest rather than dangerous

**A search loop without multiple-testing correction is a false-positive factory.** Three rules are therefore structural, not advisory:

1. **A budget.** The registry may not grow without bound. Every addition is declared, and the total trial count is visible. A family that quietly doubles its size halves the meaning of each result.
2. **The deflation is automatic.** `n_trials` is read from the registry, never entered by hand, so a new candidate cannot be tested against an un-deflated bar.
3. **A kill rule.** A candidate that fails is **retired with its reason recorded**, not quietly re-parameterised until it passes. Re-entry requires a **new pre-registered hypothesis** that says what changed and why.

## Units

| id | deliverable |
|---|---|
| **L1** | **The candidate registry and the runner.** A declared set of candidate specs (each with its hypothesis, its parameters, and its registration timestamp), and a runner that evaluates one or all of them under the gate and writes a machine-readable result per candidate. TDD. |
| **L2** | **The deflator and the kill rule.** `n_trials` derived from the registry and fed to the deflated Sharpe automatically; a candidate that fails is retired with its reason in the record; re-entry requires a new registered hypothesis. Prove the deflation is live: add a candidate, show the bar move. |
| **L3** | **The continuous schedule.** A scheduled job that re-evaluates the live registry on new data and appends to the tamper-evident log, so the loop runs without a human in the path. It must be **idempotent** (a re-run on unchanged data writes nothing new) and it must **never** promote on a raw return. |
| **L4** | **Verdict.** What the loop does, what it provably cannot do, and the current registry state: every candidate, its score, and its disposition. |

## Iron rules

- **The loop does not create alpha.** No unit may write that it does. Its deliverable is a **falsification machine**.
- **A candidate is evaluated under the gate or not at all.** No raw-return promotion, ever.
- **`n_trials` is derived, never hand-entered.**
- **A failed candidate is retired with its reason.** Re-parameterising a failure until it passes is the exact defect this programme exists to prevent.
- **The 14 bots stay withheld** unless a candidate genuinely passes the gate on held-out data. If one does, name it and show the evidence.
- **`None` = NOT MEASURED, never 0.** A missing year is MISSING.
- **No performance claim, no superlative.**
- **Every number cites the record or command behind it.**
- Canonical gate: `env -u PYTHONPATH /usr/bin/python3 -m pytest` — **2460 passed, 11 skipped, 1 xfailed, 0 failed.** Keep it at 0 failed.
- Check `df -k /System/Volumes/Data` before writing anything large.
- **Record path MANDATORY:** `out/wave_loop/<ID>.json`.

## Owned paths

- L1: `src/mql5bots/loop/registry.py`, `tools/eval_runner.py`, `tests/test_loop_registry.py`, `out/wave_loop/L1.json`
- L2: `src/mql5bots/loop/deflator.py`, `tests/test_loop_deflator.py`, `out/wave_loop/L2.json`
- L3: `tools/loop_schedule.py`, `docs/LOOP_SCHEDULE.md`, `out/wave_loop/L3.json`
- L4: `docs/WAVE_LOOP_VERDICT.md`, `out/wave_loop/L4.json`
