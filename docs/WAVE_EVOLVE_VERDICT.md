# WAVE_EVOLVE: the verdict

The loop keeps its failures now, and it refuses to buy the same one twice. This document reports the
lineage from failure to candidate, the cause classes the loop has recorded failures for, what the
elimination has removed from the search space, and what the mechanism does not guarantee.

Every number below is re-derived from the records on disk by `tools/evolution_report.py`, and each
one names the record field behind it. The ledger counts come from unit M1's own API and are trusted
only because an independent re-derivation from the records reproduces them. The 14 bots stay withheld.
Nothing here is a performance claim.

## The lineage

An edge from a failure to a candidate is written in two places. A re-entry writes `params.reentry_of`,
naming the failure it returns from (`src/mql5bots/loop/deflator.py:reenter`). The repeat detector
writes the failures a candidate matched onto its refusal record, and the failures a candidate
addresses onto its admission record (`src/mql5bots/loop/repeat_detector.py`).

**Registry citation edges: 0. Detector edges: 2, both refusals. Admitted derivations: 0.**

The registry's 7 candidates were all seeded from records that predate the ledger, so none of them
could cite it, and the registry's live set is empty
(`out/wave_loop/L1.json :: registry.live_count = 0`). The first generation runs the other way: the
cause classes were derived from these candidates, not from candidates derived from them.

Both edges that exist leave `yield_curve_regime`.

| from | to | outcome | how |
|---|---|---|---|
| `yield_curve_regime` | `repeat_attempt_1` | REFUSED | cause class `information_ratio_insufficient`, declared region `yield_curve_threshold_sessions_21`, no declared change |
| `yield_curve_regime` | `change_with_no_citation_2` | REFUSED | the declared change cites no failure |

Both are recorded in `out/wave_evolve/M2.json :: refusal_records`. The first is the case the wave
exists for. The refusal declared a region centred on `threshold_sessions=21` with a half-width of 5,
and the retired failure's region is centred on `threshold_sessions=20` with the same half-width
(`out/wave_evolve/M2.json :: demonstration_1_the_repeat_is_refused`). The two neighbourhoods overlap,
so the detector reads them as one region, and the attempt was stopped as a near-duplicate rather than
run as a new trial. The second was stopped for carrying a change with no citation, which is a claim
rather than a derivation.

One candidate was admitted: `genuinely_new_ground`, on ground the ledger does not hold. It cites no
failure, so it contributes no edge
(`out/wave_evolve/M2.json :: admission_records[0].addresses = []`).

No candidate has yet been admitted as a derivation of a failure. The mechanism is exercised and its
refusals are kept; the first derivation is still ahead of the loop.

The ledger's own 7 candidates, with the classes each one records:

| candidate | region | cause classes recorded | record |
|---|---|---|---|
| `Apex_ExecutionAC` | EURUSD / H1 | information ratio insufficient, cost exceeds edge, turnover excessive, not measured | `out/wave_loop/results/Apex_ExecutionAC.json` |
| `Apex_FadeExtreme` | EURUSD / H1 | information ratio insufficient, cost exceeds edge, not measured | `out/wave_loop/results/Apex_FadeExtreme.json` |
| `Apex_GoldTrend` | XAUUSD / H4 | information ratio insufficient, cost exceeds edge, turnover excessive, not measured, sample insufficient | `out/wave_loop/results/Apex_GoldTrend.json` |
| `Apex_QuoteLadder` | EURUSD / H1 | information ratio insufficient, not measured, no trade | `out/wave_loop/results/Apex_QuoteLadder.json` |
| `Apex_SessionBreak` | EURUSD / H1 | information ratio insufficient, cost exceeds edge, not measured | `out/wave_loop/results/Apex_SessionBreak.json` |
| `Apex_VolExpansion` | GBPJPY / H1 | information ratio insufficient, cost exceeds edge, turnover excessive, not measured | `out/wave_loop/results/Apex_VolExpansion.json` |
| `yield_curve_regime` | dial / threshold_sessions 20-29 / scale 0.0 | information ratio insufficient | `out/wave_loop/results/yield_curve_regime.json` |

The region is the declared neighbourhood the candidate occupies: an FX candidate's `(symbol, period)`,
a threshold candidate's `direction`, its `threshold_sessions` decade and its `scale`. The decade width
of 10 is declared in `src/mql5bots/loop/failure_ledger.py` before any result is read, so
`threshold_sessions=20` and `threshold_sessions=21` land in one region rather than two independent
trials.

One candidate names a failure in words. `Apex_FadeExtreme`'s hypothesis reads "The deliberate inverse
of the measured loser" (`out/wave_loop/results/Apex_FadeExtreme.json :: candidate.hypothesis`). It
carries no failure id, so it is a prose reference and not a ledger edge, and it is recorded as a prose
reference.

## Which cause classes the loop has recorded

The taxonomy is read from the records. Each class maps to a field that already exists, and a class
that cannot be read from one of those fields is not counted.

| cause class | read from | candidates | cells |
|---|---|---|---|
| information ratio insufficient | `gate_evidence.checks.positive_information_ratio is false` | 7 | 4 |
| cost exceeds edge | `per_bot.<id>.gross_edge_bps_per_roundtrip` below the measured 22.185 bps cost | 5 | 3 |
| turnover excessive | `per_bot.<id>.required_turnover_reduction_pct[22.185]` is not None | 3 | 3 |
| not measured | `gate_evidence.not_measured` is non-empty | 6 | 3 |
| sample insufficient | `per_bot.<id>.missing_years` is non-empty | 1 | 1 |
| no trade | `per_bot.<id>.trades_total == 0` | 1 | 1 |

The cost class carries a distinction the records make. Three candidates have a positive gross edge
that the measured cost exceeds: `Apex_ExecutionAC` at +1.8074 bps per round trip, `Apex_GoldTrend` at
+0.9642 and `Apex_VolExpansion` at +4.2796
(`out/wave_alpha/A2.json :: per_bot.<id>.gross_edge_bps_per_roundtrip`). Two have a gross edge that is
already negative before cost is charged: `Apex_FadeExtreme` at -1.5439 and `Apex_SessionBreak` at
-1.3081. Both readings are recorded, because a rule that loses before cost is not the same failure as
a rule the cost kills.

`turnover excessive` is the class where the required reduction is finite. `Apex_ExecutionAC` would
need 95.93% of its turnover removed, `Apex_GoldTrend` 97.83%, `Apex_VolExpansion` 90.35%
(`out/wave_alpha/A2.json :: per_bot.<id>.required_turnover_reduction_pct`). For `Apex_FadeExtreme` and
`Apex_SessionBreak` that field is None, because no reduction of turnover rescues a rule whose gross
edge is already negative.

`sample insufficient` is one candidate. `Apex_GoldTrend` served 23 of the fleet's 28 measured years;
1999 through 2003 are MISSING (`out/wave_alpha/A2.json :: per_bot.Apex_GoldTrend.missing_years`). A
year with no report is MISSING, never a loss.

`no trade` is one candidate. `Apex_QuoteLadder` opened 0 trades in all 28 measured years, so its net
is None. An empty book is not a P&L of zero, and it is not a loss either.

`yield_curve_regime` is the one candidate with a single recorded cause. Its own record refutes the
cost and turnover objections and names what failed instead: the information ratio, -0.354 against
buy-and-hold on the identical held-out window, with a net of 6.882602356608736 against buy-and-hold's
11.57960228735328, a deflated Sharpe of 1.0 and a PBO of 0.0
(`out/wave_alpha/A1.json`, command `python out/wave_alpha/measure_a1.py`).

## The taxonomy the detector enforces

Unit M2's detector names 8 cause classes, imported here rather than restated
(`src/mql5bots/loop/repeat_detector.py :: CAUSE_CLASSES`): the four gate checks
(`cost_exceeds_edge`, `deflated_sharpe_insufficient`, `information_ratio_insufficient`,
`pbo_above_threshold`), `not_measured`, and the three the A2 records carry (`turnover_excessive`,
`sample_insufficient`, `no_trade`).

The six the ledger records map onto those names directly once the separator is normalised, so a
candidate the detector refuses is refused on a class the ledger already holds. The detector can also
name two classes the ledger's six do not carry: `deflated_sharpe_insufficient` and
`pbo_above_threshold`. Both are recorded here rather than smoothed over, because a reader comparing
the two vocabularies should see the difference.

## What the elimination removed

Counted from the ledger, with the counts re-derived independently as a check:

| quantity | value | source |
|---|---|---|
| failures recorded | 7 | `out/wave_evolve/M1.json :: ledger_meta.failure_count` |
| retired / live / promoted | 7 / 0 / 0 | `out/wave_evolve/M3.json :: elimination` |
| candidates that passed the gate | 0 of 7 | `out/wave_loop/L1.json :: runner.run.gate_passed` |
| parameter regions eliminated | 4 | `out/wave_evolve/M1.json :: ledger_meta.regions_eliminated` |
| cells eliminated | 15 | `out/wave_evolve/M1.json :: ledger_meta.cells_eliminated` |
| distinct cause classes recorded | 6 | `out/wave_evolve/M1.json :: ledger_meta.cause_class_count` |
| independent recheck | agrees | `out/wave_evolve/M3.json :: recheck_agreement.agrees` |

A cell is one (parameter region, cause class) pair with a recorded failure. The 15 cells break down by
region as EURUSD / H1 with 5, XAUUSD / H4 with 5, GBPJPY / H1 with 4, and the dial region with 1. The
ledger exposes no delete path and its `record()` only appends, so this set only grows.

## Refusals

Refusals are counted by which mechanism produced them.

| mechanism | refusals | admissions | source |
|---|---|---|---|
| the repeat detector | 2 | 1 | `out/wave_evolve/M2.json :: the_refusals_are_recorded` |
| the landed re-entry guard | 3 | 1 | `out/wave_evolve/M3.json :: refusals.landed_reentry_guard` |

The detector's two refusals are the two edges in the lineage table above. Its one admission entered
ground the ledger does not hold and cited nothing.

The re-entry guard was exercised live, and it refused an empty declared change, the identical
hypothesis, and an empty hypothesis. It admitted a declared change naming the reduction its own record
asked for, registering a candidate at version 2 with `params.reentry_of = Apex_VolExpansion` and
raising `n_trials` from 7 to 8. That admitted candidate is in memory only; nothing was written to the
registry.

The counts are as of the record's own `generated_at`. `tools/evolution_report.py` re-reads
`out/wave_evolve/M1.json` and `out/wave_evolve/M2.json` on every run, so a later refusal appears here
on the next run rather than needing this document to be rewritten by hand.

## What this does not guarantee

The eliminated space grows monotonically. Each recorded failure removes one cell, a cause class inside
a parameter region, and no failure is deleted, so the removed set only accumulates: 4 regions entered,
15 cells eliminated, 7 failures retained. A loop that remembers its failures stops paying twice for
the same information, and it cannot re-buy a retired cell without declaring what changed. What that
buys is convergence, not alpha. Convergence describes the shape of what is left; it is silent on
whether an edge is in it. A search can converge on a region that holds no edge, and the measured
evidence here is consistent with exactly that: 0 of 7 candidates passed the gate, the six FX bots are
retired at the measured 22.185 bps cost, and the yield-curve regime is retired on an information ratio
of -0.354. Nothing in this report says the remaining search space contains a winner, and no candidate
here was promoted.

## Scope

MEASURED HERE: the ledger read through unit M1's own API and independently re-derived from the records
on disk, the taxonomy imported from unit M2's detector, the lineage read from the registry and the
detector's refusal and admission records, and the refusals produced by the landed re-entry guard. NOT
MEASURED HERE: no market data is fetched, no backtest is run, no bot is executed, no performance
figure is computed, and no candidate is promoted. Every backtest in this programme is MT5 Model=1
(1-minute OHLC), a bar-modelled feed that understates cost.

## Reproduce

```
env -u PYTHONPATH /usr/bin/python3 tools/evolution_report.py
env -u PYTHONPATH /usr/bin/python3 tools/evolution_report.py --no-write
```

The first command writes `out/wave_evolve/M3.json`. The second prints the same verdict without
writing. The canonical gate is `env -u PYTHONPATH /usr/bin/python3 -m pytest`.
