# WAVE_EVOLVE2: the verdict

The first cycle drove six candidates out of the recorded failures. Each cites a failure the ledger
holds, states what changed and why that change follows from the cited cause, and declares its
parameter region before evaluation. Each was admitted by the repeat detector and put to the
unchanged gate.

The short answer: none of the six passed. All six failed the gate and were retired with their
reasons. No declared derivation was refused by the detector this cycle; its refusals were the eight
negative controls it ran. The cycle's output is a larger eliminated region.

Nothing here is a performance claim. The 14 bots stay withheld.

## The cycle, counted

| quantity | value | source |
|---|---|---|
| derivations declared | 6 | `out/wave_evolve2/E1.json :: the_cycle_produced.candidates_declared` |
| families | 3 (`E1-a`, `E1-b`, `E1-c`) | `out/wave_evolve2/E1.json :: derivations[*].family` |
| admitted by the detector | 6 | `out/wave_evolve2/E1.json :: the_cycle_produced.admitted_by_the_detector` |
| refused by the detector | 0 | `out/wave_evolve2/E1.json :: the_cycle_produced.refused_by_the_detector` |
| passed the gate | 0 | `out/wave_evolve2/E1.json :: gate_passed_by = []` |
| retired with their reason | 6 | `out/wave_evolve2/E1.json :: the_cycle_produced.retired_with_their_reason` |
| promoted | 0 | `out/wave_evolve2/E1.json :: promoted = []` |
| negative controls run | 8 | `out/wave_evolve2/E1.json :: the_cycle_produced.negative_controls_run` |
| negative controls refused | 8 | `out/wave_evolve2/E1.json :: the_cycle_produced.negative_controls_refused` |
| registry `n_trials` | 7 to 13 | `out/wave_evolve2/E1.json :: registry` |
| withheld | 14 | `out/wave_evolve2/E1.json :: withheld` |

Every number below comes from the derivation's own entry in `out/wave_evolve2/E1.json`. The gate
verdict is the four conditions `tools/eval_runner.py` applies: positive net at the measured cost, a
positive information ratio against buy-and-hold on the identical window, deflated Sharpe `Phi(z) >=
0.97`, and PBO below 0.5. The measured cost is 22.185 bps. The window is the one the cited failure
was measured on. At the cycle's registry-derived `n_trials = 13`, the raw Sharpe needed for
`Phi(z) >= 0.97` is 0.19698927367047453, computed by `mql5bots.loop.deflator.deflation_bar` on the
nuisance inputs in `out/wave_alpha/A1.json :: gate_evidence.deflated_sharpe_inputs`. For comparison
the same bar is 0.16499844737783087 at 7 trials and 0.17229346254086703 at 8, both recorded in
`out/wave_evolve2/E2.json :: the_surface.deflation`.

## The derivations, with their numbers

### E1-a, `yield_curve_two_asset`

Cites `yield_curve_regime`, cause class `information_ratio_insufficient`. The change keeps the
yield-curve state and the threshold neighbourhood and changes what is held: the state selects
between the equity index and a 10Y duration position instead of dialling the equity index against
cash.

| measure | value |
|---|---|
| net at the measured cost | +6.909964584274704 |
| buy-and-hold, identical window | +11.57960228735328 |
| gap to buy-and-hold | -4.6696377030785765 |
| information ratio vs buy-and-hold | -0.3378564371634332 |
| information ratio of the cited failure | -0.35400809628144414 |
| information ratio moved by | +0.01615165911801092 |
| deflated Sharpe `Phi(z)` | 1.0 |
| PBO | 1.0 |
| `n_trials` used | 13 |

Gate: positive net passes, deflated Sharpe passes, information ratio fails, PBO fails. Retired.
Region `yield_curve_threshold_sessions_20` eliminated.

The change moved the ratio the failure named in the right direction and left it below zero. The
candidate it derives from measured -0.3540 on this window; the two-asset rotation measures -0.3379.
A move of 0.016 on a number that stays negative does not beat buy-and-hold.

### E1-b, `fade_extreme_count_cut`

Cites `Apex_FadeExtreme`, cause class `cost_exceeds_edge`. It caps the book at 24 round trips a
year, cutting 11,721 measured round trips by 94.27%, and holds the measured gross book fixed.

| measure | value |
|---|---|
| edge per round trip | -1.5439 bps (the record's own measured value; the count cut does not change it) |
| implied edge per round trip at the cap | -26.92789164072819 bps |
| measured cost per round trip | 22.185 bps |
| net at the measured cost | -3.769059802240001 |
| net before the cut (USD) | -423346.0453282 |
| net at the cap (USD) | -37690.59802240001 |
| turnover reduction reached | 94.26670079344765% |
| information ratio vs buy-and-hold | NOT MEASURED |
| deflated Sharpe `Phi(z)` | NOT MEASURED |
| PBO | NOT MEASURED |

Gate: positive net fails; the information ratio, the deflated Sharpe and PBO are NOT MEASURED and
are named in `not_measured`, never read as passing zeros. Retired. Region
`fade_extreme_turnover_reduction_pct_94_27` eliminated.

### E1-b, `session_break_count_cut`

Cites `Apex_SessionBreak`, cause class `cost_exceeds_edge`. It caps the book at 24 round trips a
year, cutting 5,922 measured round trips by 88.65%.

| measure | value |
|---|---|
| edge per round trip | -1.3081 bps (the record's own measured value; the count cut does not change it) |
| implied edge per round trip at the cap | -11.527572375147601 bps |
| net at the measured cost | -3.008742194047999 |
| net before the cut (USD) | -216670.17147548 |
| net at the cap (USD) | -30087.421940479988 |
| turnover reduction reached | 88.65248226950355% |
| information ratio vs buy-and-hold | NOT MEASURED |
| deflated Sharpe `Phi(z)` | NOT MEASURED |
| PBO | NOT MEASURED |

Gate: positive net fails; the information ratio, the deflated Sharpe and PBO are NOT MEASURED.
Retired. Region `session_break_turnover_reduction_pct_88_65` eliminated.

Both E1-b books have a gross edge that is already negative before cost is charged. A count cut
removes cost, and it cannot raise the edge per round trip, because that edge belongs to the entry
rule and not to how often the rule is used. On both books the net is negative at every count, and
the record states this by reporting no viable turnover for either.

### E1-c, `gold_trend_turnover_cut`

Cites `Apex_GoldTrend`, cause class `turnover_excessive`. It reaches the 97.83% turnover reduction
the record itself states (the exact break-even reduction is 97.8269421589978%).

| measure | value |
|---|---|
| stated reduction reached | 97.83% |
| net before the cut (USD) | -90547.16188353 |
| net at the measured cost (USD) | +2.8302921273937045 |
| buy-and-hold, identical window | +2.9105579431430257 |
| information ratio before the cut | -2.9617194683198287 |
| information ratio vs buy-and-hold | -0.9692423591023973 |
| years measured | 11 |
| years MISSING from the benchmark | 2004 to 2015 |
| deflated Sharpe `Phi(z)` | NOT MEASURED |
| PBO | NOT MEASURED |

Gate: net passes, information ratio fails, deflated Sharpe and PBO are NOT MEASURED. Retired.
Region `gold_trend_turnover_reduction_pct_97_83` eliminated.

The ratio is measured over 11 years. The benchmark is MISSING for 2004 through 2015
(`out/wave_evolve2/E1.json :: derivations[gold_trend_turnover_cut].measurement.missing_benchmark_years`),
and a year with no benchmark is MISSING, never a zero and never a loss. The 11 measured years carry
the -0.9692.

### E1-c, `vol_expansion_turnover_cut`

Cites `Apex_VolExpansion`, cause class `turnover_excessive`. It reaches the stated 90.35% reduction
(exact break-even 90.35477404986933%).

| measure | value |
|---|---|
| stated reduction reached | 90.35% |
| net before the cut (USD) | -13287.039778199996 |
| net at the measured cost (USD) | -0.7020435963015643 |
| buy-and-hold, identical window | +0.1298034993270527 |
| information ratio before the cut | -0.290148123256522 |
| information ratio vs buy-and-hold | -0.06957299627053855 |
| years measured | 28 |
| deflated Sharpe `Phi(z)` | NOT MEASURED |
| PBO | NOT MEASURED |

Gate: net fails, information ratio fails, deflated Sharpe and PBO are NOT MEASURED. Retired.
Region `vol_expansion_turnover_reduction_pct_90_35` eliminated.

### E1-c, `execution_ac_turnover_cut`

Cites `Apex_ExecutionAC`, cause class `turnover_excessive`. It reaches the stated 95.93% reduction
(exact break-even 95.92645143919215%).

| measure | value |
|---|---|
| stated reduction reached | 95.93% |
| net before the cut (USD) | -34380.5157792 |
| net at the measured cost (USD) | +1.2718217865613042 |
| buy-and-hold, identical window | -0.04606178916992065 |
| information ratio before the cut | -1.405894404779432 |
| information ratio vs buy-and-hold | -0.19536301927279529 |
| reduction needed for a positive ratio | 98.0% |
| years measured | 28 |
| deflated Sharpe `Phi(z)` | NOT MEASURED |
| PBO | NOT MEASURED |

Gate: net passes, information ratio fails, deflated Sharpe and PBO are NOT MEASURED. Retired.
Region `execution_ac_turnover_reduction_pct_95_93` eliminated.

The three E1-c derivations share a shape. Each reaches the reduction its record asked for, each
moves its net to roughly break-even, and none moves the information ratio above zero.
`execution_ac_turnover_cut` is the clearest case: the cut lifts the net from -34380.52 USD to +1.27
USD while the ratio sits at -0.1954, and the record's own grid puts the reduction needed for a
positive ratio at 98.0%, above the 95.93% it was asked to reach. That is the point the brief made
before any of this ran: a lever that lifts the net while the ratio stays negative has not improved
the candidate.

## What the detector refused, and why

No declared derivation was refused. All six were admitted on their citation and declared change,
then measured, then failed the gate. The detector's refusals this cycle are the negative controls
it ran, and all eight were refused (`out/wave_evolve2/E1.json :: refusals_measured`).

| control | outcome | kind | matched failures |
|---|---|---|---|
| a repeat of the retired ground, no change | REFUSED | `repeat_refused` | `yield_curve_regime`, `yield_curve_two_asset` |
| a declared change with no citation | REFUSED | `missing_derivation` | `yield_curve_regime`, `yield_curve_two_asset` |
| a repeat of `yield_curve_two_asset`'s own region | REFUSED | `repeat_refused` | `yield_curve_regime`, `yield_curve_two_asset` |
| a repeat of `fade_extreme_count_cut`'s own region | REFUSED | `repeat_refused` | `fade_extreme_count_cut` |
| a repeat of `session_break_count_cut`'s own region | REFUSED | `repeat_refused` | `session_break_count_cut` |
| a repeat of `gold_trend_turnover_cut`'s own region | REFUSED | `repeat_refused` | `gold_trend_turnover_cut` |
| a repeat of `vol_expansion_turnover_cut`'s own region | REFUSED | `repeat_refused` | `vol_expansion_turnover_cut` |
| a repeat of `execution_ac_turnover_cut`'s own region | REFUSED | `repeat_refused` | `execution_ac_turnover_cut` |

Two of these are the cases the detector exists for. The first re-enters retired ground with no
declared change and is stopped as a repeat of `(information_ratio_insufficient,
yield_curve_threshold_sessions_20)`. The second carries a declared change that cites nothing, and
is stopped as a claim rather than a derivation. The remaining six re-enter a region the cycle had
just retired, each with no declared change, and each is stopped against the failure it shares
ground with.

The measured point worth keeping is the last six. A derivation that fails is retired, and a repeat
of its own region is refused on the next pass. That is the property the cycle was built to
demonstrate, and it is measured here rather than asserted.

## The elimination accounting

The cycle retired 6 derivations and eliminated 6 regions and 6 cells. A cell is one (parameter
region, cause class) pair with a recorded failure.

| quantity | this cycle | cumulative | source |
|---|---|---|---|
| failures recorded | +6 (7 to 13) | 13 | `out/wave_evolve2/E1.json :: failure_ledger` |
| regions eliminated | +6 | 10 | `out/wave_evolve2/E1.json :: eliminated_regions`; `out/wave_evolve/M1.json :: ledger_meta.regions_eliminated` |
| cells eliminated | +6 | 21 | `out/wave_evolve2/E1.json :: eliminated_regions`; `out/wave_evolve/M1.json :: ledger_meta.cells_eliminated` |

The cycle's six new regions, each with the cause class its failure carried:

- `yield_curve_threshold_sessions_20`, `information_ratio_insufficient`
- `fade_extreme_turnover_reduction_pct_94_27`, `cost_exceeds_edge`
- `session_break_turnover_reduction_pct_88_65`, `cost_exceeds_edge`
- `gold_trend_turnover_reduction_pct_97_83`, `turnover_excessive`
- `vol_expansion_turnover_reduction_pct_90_35`, `turnover_excessive`
- `execution_ac_turnover_reduction_pct_95_93`, `turnover_excessive`

Two measured caveats on the cumulative counts. The loop's persisted ledger,
`out/wave_evolve/M1.json`, still reads 7 failures, 4 regions and 15 cells, because the cycle's new
retirements are recorded in `out/wave_evolve2/E1.json` and the ledger is rebuilt from the records
on disk; the surface in `out/wave_evolve2/E2.json` reads that same persisted ledger and reports 7
failures and 15 cells. The "only grows" property holds across the two records, and this cycle's
addition is 6 regions and 6 cells on top of the 4 and 15 already there. And one of the six new
regions overlaps ground an earlier wave eliminated: `yield_curve_threshold_sessions_20` and the
dial region `direction=dial;threshold_sessions=20-29;scale=0.0` are one neighbourhood to the
detector, which is why E1-a's citation was the one that carried weight. Counting the declared
region strings gives ten; two of them are one neighbourhood the detector cannot tell apart.

## What the cycle produced

The cycle produced a larger eliminated region. It did not produce a candidate that passes on
held-out data. Six derivations were declared, all six were admitted and measured, all six failed
the unchanged gate, and all six were retired with their reasons. Nothing was promoted and the 14
bots stay withheld.

The failures are specific. E1-a changed what is held, which is what the brief asked for, and it
still lost to buy-and-hold: its information ratio is -0.3379, against -0.3540 for the candidate it
derives from, a move of 0.016 that leaves the number below zero, and the PBO check fails as well.
The three E1-c cuts reach the turnover reductions their records demanded, and lifting the net to
break-even leaves every information ratio negative; `execution_ac_turnover_cut` needs a 98.0%
reduction to reach a positive ratio and the 95.93% it was asked for does not get there. The two
E1-b count cuts cannot raise the edge per round trip, because that edge belongs to the entry rule
and not to the trade count, and both books lose before cost is charged at all.

What the loop holds now is six more regions it will not re-enter without a declared change, and a
detector that refused all eight of its negative controls, including six repeats of regions this
same cycle had just retired. That is convergence on what is left. It says nothing about whether an
edge is in what is left, and the measured evidence here is consistent with there being none: every
derivation that reached the gate failed it. A search can converge on a region that holds no edge.

Eliminating failures does not produce alpha. It produces convergence on what is left.

## Scope

MEASURED HERE: the derivations read from `out/wave_evolve2/E1.json`, the negative controls the
repeat detector refused in the same cycle, the deflated-Sharpe bar computed at the cycle's
`n_trials` of 13, and the eliminated regions and cells counted from `out/wave_evolve2/E1.json`
against `out/wave_evolve/M1.json`. The packaged surface is `out/wave_evolve2/E2.json`, which reads
the loop's own artifacts and is wired into `tools/verification_report.py` as the `--evolution`
section. NOT MEASURED HERE: no fleet bot was re-run, no strategy logic was modified, no MQL5 was
compiled, and no candidate is promoted. Every backtest in this programme is MT5 Model=1 (1-minute
OHLC), a bar-modelled feed that understates cost. No number in this document is a performance
figure.

## Reproduce

```
env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -m mql5bots.loop.derivations
env -u PYTHONPATH /usr/bin/python3 tools/verification_report.py --evolution
env -u PYTHONPATH /usr/bin/python3 -m pytest
```

The first command runs the cycle and writes `out/wave_evolve2/E1.json`. The second renders the
evolution surface. The third is the canonical gate; it reports 0 failed.
