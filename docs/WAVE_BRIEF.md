# WAVE_BRIEF.md — binding rules for the MQL5 bot wave

**Read this first. It is binding. If anything here conflicts with your task text, this file wins
unless your task explicitly says otherwise.**

Repo root: `~/knowledge/mql5-bots` (activate with `source .venv/bin/activate`).

## 1. The iron law — TDD, no exceptions

```
NO PRODUCTION CODE WITHOUT A FAILING TEST FIRST
```

Write the test. **Run it. Watch it fail for the right reason.** Then write the minimum code to
pass. Code written before its test gets deleted, not "kept as reference".

This is the user's standing, non-negotiable requirement across all projects. A deliverable that
cannot show its own RED step is not accepted.

## 2. Read the authoritative files — do not restate them from memory

These are the frozen contracts. Read them; do not guess their contents:

| File | What it is |
|---|---|
| `src/mql5bots/core.py` | frozen interfaces: `AccountState`, `Bar`, `Tick`, `Decision`, `RiskLimits`, `Position`, `ConfigError`, `BotStrategy` |
| `src/mql5bots/gate.py` | `hard_gate(account, limits)` — every strategy calls this FIRST |
| `harness/parity.py` | the binding .mq5 contract: `REQUIRED_INVARIANTS`, `REQUIRED_HANDLERS`, `discover_eas`, `check_ea` |
| `tools/check_mql5.py` | static conformance gate |
| `mql5/_TEMPLATE.mq5` | the frozen EA skeleton — start from this |
| `mql5/Risk_Governor.mq5` | the one working reference EA; match its structure |
| `harness/evaluate.py` | the e2e framework: `run_e2e`, `evolve`, `fleet_report` |
| `docs/FLEET.md` | current verified state |

**Import lines** (use exactly these; Python 3.9-compatible):

```python
from mql5bots.core import AccountState, Bar, ConfigError, Decision, Position, RiskLimits
from mql5bots.gate import hard_gate
```

## 3. Scope is disjoint — do not touch another agent's files

You own the files listed in your task. **Do not edit any file you do not own.** If you find a
defect in someone else's file, REPORT it in your summary with a reproducer — do not fix it.
A cross-module lead is a valuable result, not a failure.

A cross-cutting/harness agent is **read-only on all sources** and owns only its own new test +
harness file.

## 4. The MQL5 contract

Every EA you write must:
- satisfy every name in `REQUIRED_INVARIANTS` and define every name in `REQUIRED_HANDLERS`
 (read `harness/parity.py` for the current lists — they are the contract, this brief is not);
- carry a `// INVARIANT: <name>` comment for each invariant it satisfies;
- route every entry through the risk gate and through a `SendEntry` wrapper (never call
 `OrderSend` outside it);
- include a provenance `// BOOK-REF:` line;
- implement `OnDeinit` cleanup.

Lines containing `INVARIANT:` are exempt from the "no banned word" scan (the policy line names
the banned word on purpose).

### Compiling (new — this is why this wave exists)

```bash
~/knowledge/mt5-install/compile_mql5.sh mql5/Your_EA.mq5
```

`metaeditor64.exe` was installed under Wine to make this possible. It prints MetaEditor's
 log decoded, and reports whether a `.ex5` was produced.

**A compile failure is a legitimate, reportable outcome — never fabricate a passing compile.**
If the installer is still running when you start, do your TDD + `.mq5` authoring first, then
compile at the end. Report the exact exit code and log text you observed.

## 5. Never fabricate a number

- No hardcoded performance constants. Every metric must be produced by a run.
- Measured values only. If you did not run it, say "not run", not an estimate.
- Synthetic-fixture metrics must be labelled as fixture artifacts, not performance.
- `quote_ladder` currently measures **−20.0%** on the fixture (395 trades). Do **not** tune it
 to look profitable — fitting to synthetic data is the exact defect this fleet bans. Document
 the loss honestly.

This rule exists because the portfolio audit confirmed fabricated constants in the user's other
repos (`base_pipeline_ns = 325.0`, a "compiler" that only hashes). Do not add another.

## 6. Report format (put this in your final summary)

1. **Files you own** — created/modified, with paths.
2. **RED evidence** — the exact test command and the failure text you saw BEFORE implementing.
3. **GREEN evidence** — the exact command and its result, un-piped (never read a truncator's
 exit code as the test's result).
4. **Compile evidence** — for `.mq5` work: the exit code and the MetaEditor log text.
5. **Mutation proof** — for harness work: what you deliberately broke, the failure it caused,
 and confirmation you restored the source byte-for-byte.
6. **Leads** — defects found in files you do not own, with reproducers.
7. **Honest gaps** — what you did NOT verify, stated plainly.

Do not report a summary you did not verify. A child's self-report is a claim; make it
reproducible.

## 7. Host facts

- `max_concurrent_children` is **50**; this wave is 10.
- The Wine prefix build (`install_headless.sh`) may still be running when you start — it is
 idempotent and writes `~/knowledge/mt5-install/INSTALLED.env` on success.
- The host is memory-constrained. Keep your test runs scoped (`pytest tests/test_yours.py`),
 and do not start long-running servers.
