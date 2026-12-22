**MANDATORY: `mql5/Apex_SessionBreak_WAVE_PARAMS.set` must be loaded into the Inputs tab BEFORE `Apex_SessionBreak` is attached — without it the EA runs its compiled defaults, which are the measured loser at 5,940 trades, 0.385 net bps, t 1.77 (established by `out/wave_params/R47_ea_parity.json`, `shipped_default_vector.mirrored_target`), not the 561-trade, 27.666 gross bps rule that every record in this programme describes.**

# Installing Apex_SessionBreak

## Why the preset is not optional

The EA's compiled defaults differ from the frozen vector on **5 of its 6** pre-registered inputs:

| input | shipped default | frozen | |
|---|---|---|---|
| `InpOpenHour` | 8 | 6 | **differs** |
| `InpSessionHours` | 8 | 16 | **differs** |
| `InpRangeBars` | 3 | 3 | same |
| `InpAtrMult` | 1.5 | 15.0 | **differs** |
| `InpHoldBars` | 6 | 480 | **differs** |
| `InpMirroredTarget` | true | false | **differs** |

`InpRangeBars` agreeing is what makes the mistake easy: after attaching, five of the six inputs
read plausibly and nothing on screen is red. Measured on the identical history the research used:

| | trades | gross bps | net bps | t (gross) | t (net) |
|---|---|---|---|---|---|
| shipped defaults (no preset) | 5,940 | 0.563 | **0.385** | 1.77 | 1.21 |
| preset loaded | 561 | **27.666** | 27.488 | 3.71 | 3.68 |

Source: `out/wave_params/R47_ea_parity.json` — `shipped_default_vector.mirrored_target` and
`arms.baseline_no_target`. The difference is -27.103 net bps, direction downward (worse) —
`verdict_net_bps_delta` in the same record. R47 decomposes it
(`decomposition_of_the_divergence`): the parameter **vector** costs -26.877 bps
(`axis_2_vector_only_target_off`), and the mirrored **target** costs a further -0.226 bps at that
vector (`axis_1_on_the_shipped_vector`); arming the target at the R17 vector instead costs -2.332 bps
(`axis_1_target_only_same_r17_vector`). So the vector is the reason, not the target.

## Install

Do it in this order. Loading the preset first is the whole point — attaching first and correcting the
inputs afterwards runs the shipped defaults for every tick in between.

1. **Strategy Tester.** Open the Inputs tab → **Load** → select `mql5/Apex_SessionBreak_WAVE_PARAMS.set`
   → confirm the six frozen inputs read `InpOpenHour 6`, `InpSessionHours 16`, `InpRangeBars 3`,
   `InpAtrMult 15.0`, `InpHoldBars 480`, `InpMirroredTarget false` → **then** attach
   `Apex_SessionBreak`.
2. **Live / demo chart.** Drag `Apex_SessionBreak` onto the chart, in the Inputs tab press **Load**,
   select the same `.set`, then **OK**.
3. Copy the `.set` to `MQL5/Presets/` in the terminal's data folder if the Load dialog cannot see it;
   the file must be the one in this repository, byte for byte.

## Verify before you walk away

```bash
env -u PYTHONPATH /usr/bin/python3 tools/ea_preflight.py
```

Exit `0` and `verdict: DEPLOYABLE` means: the preset on disk is the pre-registered preset (sha256
`4201f3bb…c749e6`), it carries all six frozen inputs at their frozen values, and the EA source is the
source the pre-registration pins (sha256 `baabca94…9d8049d6`). The record is
`out/wave_params/R64_ea_preflight.json`, with a per-input MATCH / DIFFERS / ABSENT_FROM_PRESET table.

It refuses, non-zero, when:

| exit | condition |
|---|---|
| 2 | the preset's sha256 is not the pre-registered sha256 |
| 4 | a frozen input is missing from the preset — MT5 keeps the compiled default, which is the loser for five of the six |
| 5 | a frozen input is there but differs from the frozen vector |
| 3 | the EA source's sha256 is not the one the pre-registration pins |
| 8 | a supporting check failed (pre-registration self-hash, a preset key the EA does not declare, or a disagreement with R47) |

## What the preflight cannot do

It certifies **files**, not a running terminal. It never talks to MT5, so it cannot see whether the
`.set` was actually loaded — a deployment that skips step 1 still passes it. The control that would
catch that is an `OnInit` guard inside the EA; it is not in this source, because
`out/wave_params/PREREG_session_break_amendment1.json` pins `ea_source_sha256_after`, and editing the
EA to add a guard would invalidate the pre-registration. That guard needs its own documented
amendment; until it exists, this note and the preflight are what stands between a hurry and 5,940
trades of a rule nobody measured as good.

## Do not "fix" the defaults

Changing the EA's defaults to the frozen vector is the other tempting shortcut and it is also wrong:
`test_the_shipped_defaults_are_not_the_candidate` (`tests/test_prereg_session_break.py`) asserts the
shipped defaults stay the loser, and the pre-registration records them as unchanged. The preset is
the deployment mechanism. `mql5/Apex_SessionBreak.mq5` is not to be edited.
