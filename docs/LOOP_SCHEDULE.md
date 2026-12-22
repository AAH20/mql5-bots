# LOOP_SCHEDULE — the continuous loop, without a human in the path

**Unit L3 of WAVE_LOOP.** Deliverable: `tools/loop_schedule.py`. Binding brief:
`docs/WAVE_LOOP_BRIEF.md`. Record: `out/wave_loop/L3.json`.

## What this is, and what it is not

One **tick** re-reads the live candidate registry, re-derives the input identity, and — only when
that identity has changed — appends the evaluations to the tamper-evident log. A scheduler can run
the tick on any cadence, so the loop keeps evaluating as new data arrives and keeps a record of what
was tried.

**It is a falsification machine, not an alpha generator.** It cannot manufacture alpha. It evaluates
candidates under the gate and retires what fails, with the gate's own reasons in the record. On the
registry as it stands today, every candidate is retired. Nothing is promoted, and no bot is released.

## There is ONE audit mechanism, and this tool reuses it

Two sources of truth for the record is the defect this repo has already been bitten by, so this tool
defines **no hashing, no linking and no seal of its own**. It imports all three from the existing
implementation:

| what | where it comes from |
|---|---|
| the chain class | `mql5bots.evidence.audit_chain.AuditChain` (the same class `tools/enforcement_record.py` links with) |
| canonical serialisation | `tools/enforcement_record.py:_canon` / `_sha256_hex` |
| the seal | `tools/enforcement_record.py:seal_commitment` |

What the tool adds is a **payload schema for evaluation ticks** — data inside the existing chain, not
a second chain. The log's top-level `second_audit_mechanism_built` field is `false`, and `verify`
fails the log if it is ever anything else.

## How to run it

Every command below is the exact command that produced the numbers in this document.

```bash
# one scheduled cycle (the default subcommand)
env -u PYTHONPATH /usr/bin/python3 tools/loop_schedule.py tick

# the chain state and the last tick's dispositions
env -u PYTHONPATH /usr/bin/python3 tools/loop_schedule.py status

# verify the log by recomputation (exit 3 on failure)
env -u PYTHONPATH /usr/bin/python3 tools/loop_schedule.py verify

# measure idempotence: run twice, compare the log's SHA-256
env -u PYTHONPATH /usr/bin/python3 tools/loop_schedule.py prove-idempotence --fresh \
    --log /tmp/loop_proof.json

# measure the raw-return and tamper guards
env -u PYTHONPATH /usr/bin/python3 tools/loop_schedule.py guards

# run the whole proof battery and write the unit record
env -u PYTHONPATH /usr/bin/python3 tools/loop_schedule.py record --out out/wave_loop/L3.json
```

Options: `--log PATH` (default `out/wave_loop/loop_log.json`), `--registry PATH`, `--data PATH`,
`--at ISO8601`, `--json`. Options may be given before or after the subcommand.

Exit codes: `0` success (a tick that appended and verified, or a no-op); `2` a refused destructive
`--fresh`; `3` a failed verification or a failed proof.

`prove-idempotence --fresh` **refuses to discard a log that carries committed ticks** (exit 2, log
untouched). This log is an audit trail and a measurement must not be able to destroy one — point
`--log` at a scratch path for the from-scratch case, or pass `--force` to discard the history
deliberately. `record` never touches the canonical log for its from-scratch proof; it uses a
temporary directory.

## How to schedule it

The tick is a plain command with no interactive input and no environment requirement beyond
`PYTHONPATH` being unset, so any scheduler works.

### launchd (macOS) — every 6 hours

Write `~/Library/LaunchAgents/com.mql5bots.loopschedule.plist`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>com.mql5bots.loopschedule</string>
  <key>ProgramArguments</key>
  <array>
    <string>/usr/bin/env</string>
    <string>-u</string><string>PYTHONPATH</string>
    <string>/usr/bin/python3</string>
    <string>/Users/ahmedhassan/knowledge/mql5-bots/tools/loop_schedule.py</string>
    <string>tick</string>
  </array>
  <key>StartInterval</key><integer>21600</integer>
  <key>WorkingDirectory</key><string>/Users/ahmedhassan/knowledge/mql5-bots</string>
  <key>StandardOutPath</key><string>/Users/ahmedhassan/knowledge/mql5-bots/out/wave_loop/loop_tick.log</string>
  <key>StandardErrorPath</key><string>/Users/ahmedhassan/knowledge/mql5-bots/out/wave_loop/loop_tick.err</string>
</dict>
</plist>
```

Then:

```bash
launchctl load  ~/Library/LaunchAgents/com.mql5bots.loopschedule.plist   # enable
launchctl start com.mql5bots.loopschedule                               # run one tick now
launchctl unload ~/Library/LaunchAgents/com.mql5bots.loopschedule.plist  # disable
```

### cron — hourly

```cron
0 * * * * cd /Users/ahmedhassan/knowledge/mql5-bots && env -u PYTHONPATH /usr/bin/python3 tools/loop_schedule.py tick >> out/wave_loop/loop_tick.log 2>&1
```

**The cadence is free.** Running the tick more often cannot corrupt the log, because a tick on
unchanged inputs writes nothing (proved below). A daily schedule and an hourly schedule produce the
same log; only the wall-clock interval at which a change is *noticed* differs.

## What it writes

One file, `out/wave_loop/loop_log.json`, written **only** when the input digest changes:

```
log_format, produced_by, schedule_version, audit_chain_module, chain_reused_from,
second_audit_mechanism_built, purpose, evidence_boundary,
chain  : {algorithm, genesis, length, head}
ticks  : N                          the number of committed ticks
last_input_digest : <sha256>        the idempotence key of the last committed tick
entries: [ {index, payload, prev_hash, entry_hash}, ... ]   the chain itself
seal   : {algorithm, covers, chain_length, head, commitment}
```

Two payload kinds are appended per tick — one `tick` entry, then one `evaluation` entry per
candidate:

* **`tick`** — `tick` number, `at`, `input_digest`, `registry_source` (+ a note saying which loader
  was used), `registry_digest`, `registry_provisional`, `n_trials` (**derived from the registry on
  every run, never hand-entered**), the data identity, `gate_spec_digest`, the evaluator, and the
  candidate ids.
* **`evaluation`** — `candidate`, the declared `hypothesis` and its SHA-256, `registered_at`,
  `registered_status`, the normalised `gate` block (`applied`, `passed`, `reasons`, `source`), the
  runner's `evidence` verbatim, the runner's own `disposition` and `promoted` flag, `score`,
  the schedule's `disposition`, and the `reason`.

The file bytes **are** the canonical serialisation, so the file's SHA-256 equals
`sha256(_canon(log))` — a second, independent check a stranger can reproduce without this tool.

### Registry resolution, in order

1. `--registry PATH` (a JSON document with a `candidates` list).
2. the `mql5bots.loop.registry` module (unit L1) — via `load_registry()` / `load()` /
   `default_registry()` / `seed_from_records()`, or a `Registry` object exposing `all()`/`live()`,
   whose own `n_trials()` is used as the trial count. A module that declares itself a TDD-RED stub
   and yields no candidates is **not** treated as the live registry; the schedule falls through and
   records why.
3. `out/wave_loop/registry.json`, then `out/wave_loop/loop_registry.json`.
4. a built-in declared placeholder (three candidates, hypotheses only, no results) so the schedule
   is runnable before L1 lands.

The source and its note are part of the input digest, so a change of source is recorded as a change
of input rather than silently absorbed.

## The idempotence guarantee, and its proof

**Guarantee.** A tick whose input digest equals the digest of the last committed tick **returns
before any write**. The log file is not rewritten, not re-serialised, and not touched. A scheduled
job that appended a duplicate entry every tick would corrupt its own audit trail and make the chain
unreadable; this one cannot.

**The input digest** is a SHA-256 over the canonical form of: log format, schedule version, gate
specification, registry source, registry digest, `n_trials`, and the data identity. Deliberately
**excluded**: timestamps, hostnames, paths, environment. A timestamp in the key would make every
tick a new tick.

**The proof, measured not asserted.** `prove-idempotence` runs the tick twice on unchanged inputs and
compares the log file's SHA-256 before and after the second run. `record` takes three measurements:

| measurement | run actions | log SHA-256 before / after the final run | identical |
|---|---|---|---|
| **fresh log** (from scratch) | `appended` → `noop` | `f6e990d9471d17eac078818b8d7c326682edabe27d7887c64a7ae9134bb8d124` / `f6e990d9471d17eac078818b8d7c326682edabe27d7887c64a7ae9134bb8d124` | **true** |
| **canonical log** (steady state) | `noop` → `noop` | `2ffe8153820b7a01a485698f1e9ab4d6eab39c914fe6771bf5e724843606a7f4` / `2ffe8153820b7a01a485698f1e9ab4d6eab39c914fe6771bf5e724843606a7f4` | **true** |
| **changed data** (idempotence ≠ never ticking) | `appended` → `noop` → *change the data file* → `appended` → `noop` | `d6d05cdb2accf8cf777e7434d5212978129bad5e33a8f0be130b2de245e158d9` / `d6d05cdb2accf8cf777e7434d5212978129bad5e33a8f0be130b2de245e158d9` | **true** |

The three rows are three different logs, so the three hashes differ (the entry timestamps differ);
each row's own pair of hashes is what must be — and is — identical. The two proof runs are also
recorded with their chain lengths, byte counts, and `file_hash_equals_canonical_hash` in
`out/wave_loop/L3.json`.

Read the third row carefully: the second run **after a genuine change** also writes nothing. The
schedule ticks when the inputs change and stays silent when they do not — both directions measured,
with the chain length and byte counts recorded alongside in `out/wave_loop/L3.json`.

`record` exits non-zero unless all three hold, so the proof is a gate, not a paragraph.

## It never promotes on a raw return

Promotion requires the gate, exactly as the manual path does. `disposition_for()` is the only path to
a `promoted` disposition, and it raises `RawReturnPromotionRefused` for anything that is not an
applied gate verdict. `guards` measures it (13 cases, all holding):

* a bare number (`0.42`) → **REFUSED**;
* a dict with `net_return` / `return` and no gate → **REFUSED**;
* a dict claiming `promoted: True` with **empty** gate evidence → **REFUSED**;
* no verdict at all → `not_evaluated`;
* gate applied, `passed = None` (NOT MEASURED) → `blocked` — an unmeasured gate is not a pass;
* gate applied, `passed = False` → `retired`, with the gate's reasons;
* **mirror**: gate applied and `passed = True` → `promoted` (so the guard is not "always refuse");
* **tamper**: a rewritten disposition in the chain → verification **fails**;
* **tamper**: dropping the last entry → verification **fails** (the seal commits to the chain length
  and head, which a bare chain would not catch).

A refusal is *recorded* as a `blocked` entry with the refusal text, never swallowed.

Two verdict shapes are accepted, because unit L1's runner is a parallel deliverable: the
`{"gate": {"applied", "passed", "reasons"}}` shape the brief describes, and L1's
`{"gate_evidence": {...}, "disposition": "passes-gate"|"fails-gate", "promoted": false}` shape, where
`gate_evidence["gate_passed"]` is the pass signal. In both, the gate must be **applied** for anything
to promote — empty evidence is not evidence, and a missing pass signal is `None`, which promotes
nothing.

## `None` is NOT MEASURED, never 0

A candidate the evaluator cannot score is recorded `not_evaluated` with `score: null` and the reason.
The tool never synthesises a score: an invented number in an audit log is worse than a gap. When the
evaluator raises, the exception text is recorded as the reason rather than lost.

## The current state of the log

As committed by `record` (see `out/wave_loop/L3.json` for the machine-readable version):

* `log`: `out/wave_loop/loop_log.json`, `verified: true`
* chain length **8** (1 tick entry + 7 evaluation entries), head
  `8c6fa1572f0837b7613f9d9d041aae5eef4f258873f432fba97e3bbcafbe574a`
* seal commitment `c111337a22f0cecc81555b5940a6ace2df153d3968d62d685cf34d4c2d191cb2`
* log SHA-256 `2ffe8153820b7a01a485698f1e9ab4d6eab39c914fe6771bf5e724843606a7f4`
* `n_trials` **7**, derived from the registry, not entered by hand
* registry source `module:mql5bots.loop.registry` (via `default_registry()`); evaluator
  `tools/eval_runner.py`
* dispositions: **7 retired, 0 promoted, 0 blocked, 0 not_evaluated**

Each of the seven carries the gate's own reasons in the record — the failed checks
(`positive_net_at_measured_cost`, `positive_information_ratio`, `deflated_sharpe_ge_0.97`,
`pbo_below_0.5`) and, separately, the conditions the record does **not** measure
(`deflated_sharpe_ge_0.97`, `pbo_below_0.5` are `null` in the evidence). A not-measured condition is
a reason, not a pass.

## Evidence boundary

**MEASURED HERE:** the SHA-256 linkage of every entry this schedule appended (recomputable from the
log alone with the repo's own `AuditChain`); the byte-identity of the log across a re-run on
unchanged inputs; that a changed input produces exactly one new tick; and the refusal of a
raw-return promotion.

**NOT MEASURED HERE:** no market data is fetched, no backtest is run, no bot is executed, and no
performance figure is computed. The tick reads the candidates' measured evidence **from the registry
records** (L1's seed) and applies the gate to it — it does not re-run any strategy. The 14 bots stay
withheld. This document makes no performance claim and no superlative about anything.
