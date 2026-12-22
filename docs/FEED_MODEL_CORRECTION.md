# The feed model — a fleet-wide correction

## What is true

**Every backtest in this programme is MT5 Strategy Tester `Model=1` — "1 minute OHLC".** It is **not**
a real-tick pass. The phrase "real ticks", "real-tick model" and "REALTICK" used across this
programme's documentation is **wrong**, and this note is the correction.

## The evidence (two independent lines, both reproducible)

1. **The grid scripts write it themselves.** Every runner emits `Model=1`:
   - `run_spec_grid.sh:40`, `run_pass.sh:22`, `run_one_grid.sh:36`, `run_filtered_grid.sh:40`,
     `run_fleet_grid.sh:102`, `run_fleet_tester.sh:53`, `run_multi.sh:50`, `run_multi_eur.sh:50`,
     `run_remaining_tester.sh:46` → all `printf 'Model=1\n'`.
   - `run_fleet_tester.sh:36` echoes it in its own banner: `(Model=1, 1-min OHLC)`.
   - `provision_ubuntu_mt5.sh:123` documents the choice and why:
     `MODEL="${8:-1}"  # 1 = 1-min OHLC. Model=4 (real ticks) times out over long ranges.`
   - The `.ini` left on disk after the last run reads `Model=1`.
   - `run_tester.sh:63` is the single `Model=0` (Every tick, **generated**) — also not real ticks.

2. **The tick density agrees, independently of the config.** A report states its own `Bars:` and
   `Ticks:`. Every report sampled sits at **~3.9 ticks per M1 bar** — the four O/H/L/C prices per
   minute. Measured examples: `Apex_SessionBreak_2019` `Bars: 6173 / Ticks: 1442793` → 233.7 per H1
   bar → **3.90/M1**; `Apex_FadeExtreme_2024` → **3.92/M1**; `Apex_FadeExtreme_2023` → **3.93/M1**.
   A true real-tick EURUSD pass carries hundreds to thousands of ticks per minute.

`Model` in the MT5 `[Tester]` section: **0** = Every tick (generated) · **1** = 1 minute OHLC ·
**2** = Open prices only · **3** = Math calculations · **4** = Every tick based on real ticks.
The programme used **1**.

## Why it matters — and in which direction

**Bar modelling understates cost.** Within a bar the tester cannot simulate the spread, the tick
path, or intrabar slippage; it fills at the bar's prices. So every realised figure in this programme
is measured on a feed that is **optimistic about cost**.

The fleet's results are **already negative** on that optimistic feed — which means the honest feed
would make them **worse**, not better. This **strengthens** the standing conclusion rather than
undermining it.

**The one result most exposed is `FadeExtreme`.** Its measured edge is a **0.919-pip implied
spread** — smaller than a realistic EURUSD cost — so it is the bot whose sign is most sensitive to
exactly the cost a bar-modelled feed omits. **`FadeExtreme`'s +366.79 must not be quoted without
this caveat.** Its DEV failure and its coin-flip statistics stand; its sign does not.

## What this does NOT change

- Every **relative** comparison is unaffected: the same feed was used on both sides of every
  before/after, every DEV/TEST split and every buy-and-hold comparison. The fixes, the window
  disagreements, the attribution and the gate verdicts all hold as measured.
- **No number is retracted.** The measurements are real measurements of a bar-modelled feed. What is
  corrected is the **label**, not the arithmetic.

## The rule

Write **"1-minute OHLC (Model=1)"**, or **"bar-modelled"**, or state the mode explicitly. Never
write "real ticks", "real-tick" or "REALTICK" for a run produced by these scripts. Where a
pre-existing document or filename carries the wrong phrase, this note is its correction — the
filename is kept for link stability and is **not** evidence of the feed.

This fact is pinned by `tests/test_feed_model_fact.py`; a document that reintroduces the claim fails
the suite.
