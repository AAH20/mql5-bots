# DEFECT: Audit_Trail has unbounded per-tick write amplification

Found by running the EA on REAL MetaQuotes tick data (the first time it ever ran on
real ticks). It never surfaced on the FRED close-only proxy because that series has
2,514 flat bars, not 1.46M ticks.

## Measured

| Quantity | Value |
|---|---|
| Records written by 2024.03.29 (day 89 of 366) | **362,702** |
| Extrapolated for the full year | **~1.46 million** — i.e. one record per tick |
| Agent log size at day 89 | **388 MB**, growing ~755 KB / 20 s |
| Projected full-year log | **~1.6 GB** |
| Wall time | still running after **20+ minutes** vs 5.5 s for Risk_Governor |

Verbatim from `Tester/Agent-127.0.0.1-3000/logs/<date>.log`:
```
Audit_Trail (EURUSD,H1) 2024.03.29 15:53:40 equity=10000.00 positions=0 records=362702
```

## Why it is a defect, not a slow test

The EA opens a handle once and calls `FileWrite` on **every tick** (`Audit_Trail.mq5:94`),
hashing each time. On a tick-dense symbol that is unbounded output: the record count
tracks the tick count 1:1. Consequences:

1. **Disk exhaustion.** It consumed 3.8 GB on a host with 7 GB free. On a VPS it fills
 the volume and takes the terminal down.
2. **Wall-clock blowout.** 20+ minutes and still in Q1; a full year is hours.
3. **The audit trail becomes unreadable.** 1.46M records is not an audit trail anyone
 can review — it is a firehose. An audit trail's value is a *small, complete* set of
 decision-significant events, not a tick dump.

## The fix to make

Write on **decision-significant events only** — order send/modify/close, risk-gate
refusals, drawdown-threshold crossings — not per tick. Add a bounded ring buffer with a
hard cap, and emit a periodic digest of the interval rather than every tick. Keep the
hash chain; change its cadence. Target: <1,000 records per year of backtest.

## Status

Test **killed deliberately** to protect the disk. Not a tester failure — the
infrastructure worked; the EA's I/O design is the finding.

---

# FIXED AND MEASURED

Two write-amplification sinks, both fixed, both proven on the same 2024 EURUSD tick data.

## Fix 1 -- the record file (`Audit_Trail.mq5:372`)

`OnTick` called `RecordDecision("hold", 0.0, "no setup")` **unconditionally on every
tick**, so record count tracked tick count 1:1.

Added `RecordIfChanged`, which appends only when the `(action, reason)` pair changes or
a new bar opens. The hash chain is untouched -- only its cadence changed.

| | Before | After |
|---|---|---|
| Records (full year) | ~1,460,000 projected | **117,311** |
| Wall time | 20+ min, still in Q1 (day 89) | **1 min 22 s, complete** |
| Verdict | killed (disk risk) | `successfully finished` |

## Fix 2 -- the status print (`ReportRuntimeStats`)

`PrintFormat("equity=...")` fired on **every tick** -- the same defect in a different sink,
producing a 441 MB tester agent log for one year.

Throttled to one line per bar via `g_lastStatsBar`.

| | Before | After |
|---|---|---|
| `equity=` lines in agent log | ~1,460,000 | **0** |

## What is NOT ours

A residual ~154 MB agent log remains. Its `equity=` and `records=` line counts are **0**,
so it is MetaTester's own agent verbosity, not EA output. That is a tester-level setting,
not a defect in the EA. Do not attribute it to the strategy.

## Compile note (learned the hard way)

MetaEditor under Wine silently no-ops with **macOS** path arguments. Use the `Z:` form:
```
metaeditor64.exe "/compile:Z:\\Users\\...\\Audit_Trail.mq5" "/log:Z:\\...\\compile.log"
```
A Mac path produced `- 3 errors`; the `Z:` path produced `0 errors, 0 warnings` and a
21,936-byte `.ex5`. Same class of bug as `/config:` needing a Windows path. A zero exit
code is never proof -- check for the `.ex5` on disk.
