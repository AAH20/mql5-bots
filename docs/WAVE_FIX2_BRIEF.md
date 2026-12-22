# WAVE_FIX2 — fix the DEFECTS in all 14 bots, then re-measure

## What "fix" means this time

WAVE_FIX established that **tuning an entry gate cannot rescue a rule with no edge** — all 14
re-specs failed out-of-sample. It also established something more useful: **several of the failures
are not strategic, they are structural defects**, and a defect is fixable.

> **A bot that cannot produce a realised win is not a losing strategy — it is a broken one.**
> `VolExpansion` carries only a stop and no take-profit, so **all 102** of its strategy-closed trades
> are losses. `SessionBreak` ships a time stop that **never fired** (0 of 21 exits). Those are bugs.

So this wave fixes the **defects**, then re-measures. It does **not** tune.

## The two fix classes

### FX — the logic layer (units G1–G6)

Each unit fixes its bot's **exit/structure defect** in the MQL5 source, **compiles it (0 errors is
mandatory)**, and re-measures the **REALISED** book — never the tester's reported net, which is
boundary carry.

| Unit | The measured defect to fix |
|---|---|
| G1 | re-enters after every stop-out **inside the same hour**, at a price already on the stop |
| G2 | DEV realised book is **87 trades, 0 winners** — the exit structure cannot produce a win |
| G3 | **stop only, no take-profit** → all 102 strategy-closed trades are losses |
| G4 | the time stop (`InpHoldBars=6`) **never fired**, and the un-closed position blocks `OnTick` for the rest of the year |
| G5 | it is a **scheduler, not a strategy** — decide what it is and make it honest |
| G6 | the **harness** stop-fill phantom: a stop is filled on the wrong side, so gaps are *paid* |

### DCC — the structural layer (units H1–H8)

The signals have **no logic defect** — they are measured negative-alpha rules. What they *do* have is
a **structural** problem, and it is the same one in most of them:

1. **The short leg destroys value** — a symmetric long/short rule applied to a secular bull market
   loses **27–219 pp in 7 of 8** clusters. Long/flat is the fix where it applies (it does **not**
   apply to C5, which is already long/flat — its long-only delta was exactly `0.00`).
2. **Turnover** — cost scales with position changes, not with one flat number.
3. **Cost is per-basket** — one wave measured 22.6 / 26.5 / 28.1 / 30.3 / 47 / **54–124 bps**
   depending on the universe. Charge the basket's own measured mean, not the programme constant.

**Measure each lever SEPARATELY, not together** — otherwise you cannot say which one did anything.
And every variant must be shown against **buy-and-hold on the identical window and date axis**. A
variant that beats the previous variant but not buy-and-hold is **`improved-not-passing`**, not a fix.

## Iron rules (all binding)

- **No fabrication.** Every number needs a command behind it. `None` = NOT MEASURED, never `0`.
- **Do not tune.** No parameter search. A pre-registered, structurally-motivated change only.
- **The gate must test IMPROVEMENT, not just profitability.** Record the unmodified bot's result on
  the same window as the baseline (`ReSpec.record_baseline_test`); `fixed` requires **beating** it.
  A no-op derives `passes-gate-unverified`, never `fixed`.
- **Run suites with `/usr/bin/python3`**, never bare `python` (3.14 has no pytest on this host).
- **Compile every modified `.mq5`** and quote the log's `Result: N errors` line. This MetaEditor
  returns exit 1 **even on success** — the log is the signal.
- **Report honestly even when the answer is "still broken".** A bot that stays broken after a real
  defect fix is a valid, publishable result and must not be papered over.
- **Do not touch a file you do not own.** A cross-module lead is a valuable result, not a failure.
- **Do not run `cua-driver update`.** Do not click macOS permission dialogs.

## The record path is MANDATORY (fixing a WAVE_FIX defect)

**Every unit writes `out/wave_fix2/<ID>.json`** — the machine-readable ReSpec record. In WAVE_FIX only
2 of 14 units wrote a record, so the verdict unit had nothing uniform to read and the consolidation
had to be done by hand. **A missing record FAILS the unit.** W1 re-derives every result by running the
unit's module; it does not trust a summary.

## Measurement path for the FX units

The MT5 tester is the standard, and it is config-driven and headless on this host. Where the grid
infrastructure runs, use it. Where it does not, a **faithful Python port of the fixed logic over the
real M1 history the tester itself used** (the `.hcc` readers already exist — see the
`mt5-hcc-history-decode` skill) is an acceptable measurement **provided it is labelled as a port over
real history and not presented as a tester run**. Either way: **the `.mq5` must compile.**

## Required disclosure in every report

**No window in this programme is virgin.** Both DEV and TEST have been read by earlier waves, and for
C8 the long/flat rule was chosen **on** the TEST window. The protocol is a **discipline** — freeze the
rule before reading the test window — it is **not** a claim of uncontaminated out-of-sample data.
State this plainly; do not let a reader infer a clean split.

## The honest expectation

Fixing a defect removes a *reason* the bot could not win; it does not supply an edge. **Some bots may
become viable; most probably will not.** Report what the fixed bot measures, whatever that is.

## Consolidation check (the parent runs this — recorded so it is not lost)

**A structural lever can improve the RAW headline while making the RISK-ADJUSTED measure WORSE.**
Unit H8's in-flight probe shows exactly that on C8: the long/flat variant lifts the raw return but its
information ratio goes from **−1.049 to −1.349** — *worse* — and it still loses to buy-and-hold by
**893.61 pp**. Its banded variant is worse again (IR **−1.4116**, −909.89 pp).

So the consolidation must **never** report a lever as an improvement on the strength of the raw return
alone. For every variant, report the **information ratio and the gap to buy-and-hold together with the
return**, and treat a lever that improves return while worsening IR as **not an improvement** — it
took on more active risk and was paid less for it.

The same probe also shows the **cost lever is large**: C8's banded long/flat is **+125.36% at zero
cost but +59.63% at its own measured mean (30.904 bps)**. A result quoted at flat 5 bps is not a
result — quote the basket's own measured cost, and say which you charged.
