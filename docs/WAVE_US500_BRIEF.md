# WAVE_US500 — the one instrument the bots have never traded

## Why this and not another construction

**Every failure in this programme is an information-ratio failure.** A1 sits at Φ **0.9748** with PBO **0.0** and fails only `positive_information_ratio` at **−0.354**. E1-a fails it too. S2, S3, V1, V2 fail it. All six FX bots fail it.

**And IR is scale-invariant at equal risk** — levering a rule raises its return and its tracking error together. That is why eleven waves of construction changes did not move the one number that binds. **No further re-parameterisation of an FX rule is going to change a comparison against a benchmark it is structurally unable to beat.**

**What has not been tried is a different instrument.** The tester carries EURUSD, GBPJPY, XAUUSD — and **US500**, which appeared exactly once in this programme, in H4's fill-mode A/B test, where one line of code was changed and **694 trades** were produced. **No bot has ever been measured on it.**

## What makes this a real test rather than a variation

| property | FX majors | US500 |
|---|---|---|
| session structure | 24x5, continuous | cash session, gaps, overnight |
| volatility regime | mean-reverting intraday | trending, with fat tails |
| the bots' edge assumptions | breakout/mean-reversion on a mean-reverting pair | **untested** |
| available history | 1999 (EURUSD, GBPJPY) | **measure it, do not assume** |

**A breakout rule on an instrument that trends is a different hypothesis, not a re-parameterisation.** If the bots fail there too, the failure is a property of the rules rather than of FX. If a rule survives, that is a genuine candidate and it faces the full gate.

## The measurement order, and it matters

1. **Measure the available history first.** Do not assume a start year — probe it, then corroborate against the report's own `Bars:` count. A run with `bars == 0` is a measurement of nothing and is **NOT MEASURED**, never a losing year.
2. **Run the bots as they are.** No re-parameterisation. The point is whether the existing rules work on a different instrument, not whether a new rule can be fitted to one.
3. **Charge the measured cost for that instrument**, not the FX figure. Cost is per-basket; US500's spread is not EURUSD's.
4. **Report the information ratio against buy-and-hold on the identical window**, alongside the net. A rule that sits flat part of the time must beat always-long.
5. **Bars before ticks, and say so.** Every fleet backtest here is `Model=1`, 1-minute OHLC. That understates cost, so a negative result is a lower bound.

## Units

| id | deliverable |
|---|---|
| **U1** | **The instrument probe and the run.** Measure US500's served history, then run the six bots unchanged on it, at that instrument's measured cost, with drawdown and the positive-year ratio. |
| **U2** | **The IR comparison across instruments.** For each bot: its IR on FX versus its IR on US500, side by side, with the window each was measured on. Name any bot whose IR improves and by how much. |
| **U3** | **The verdict.** Whether the instrument changes anything, and what it closes if it does not. |

## Iron rules

- **Do not re-parameterise.** The bots run as shipped. A fitted rule is a new candidate and would need its own pre-registration.
- **Measure the history, never assume it.** `bars == 0` is NOT MEASURED, not a loss.
- **Serialize the tester** — one Wine tester at a time via `tester_lock.sh`. Concurrent runs OOM-kill each other and produce `NO REPORT`, which is not a measurement.
- **Cost is per-basket.** Report the figure actually charged.
- **Report IR beside every net.** A positive return with a negative IR is a rule that lost to holding.
- **No unit writes "ultimate", "guarantee", "ensure", "absolute alpha", or any promise of a positive result.**
- **The 14 bots stay withheld** unless a bot clears the full gate on held-out data.
- **`None` = NOT MEASURED, never 0.** A missing year is MISSING.
- **Every fleet backtest is `Model=1`.** Do not describe it as anything else.
- **Label every claim FETCHED, INFERRED or UNVERIFIED.**
- **Records under `out/` are immutable against the suite** — read, never write.
- **Load the skills `strategy-backtesting`, `swarm-grounding` and `mql5-headless-compile-macos`.**
- Canonical gate: `env -u PYTHONPATH /usr/bin/python3 -m pytest` — **3257 passed, 11 skipped, 1 xfailed, 0 failed.** Keep it at 0 failed. Background only.
- **Disk ~821 MB** — check `df -k /System/Volumes/Data` before writing; the tester writes large logs.
- **Record path MANDATORY:** `out/wave_us500/<ID>.json`.

## Owned paths

- U1: `tools/run_us500.py`, `out/wave_us500/U1.json`
- U2: `tools/ir_by_instrument.py`, `docs/IR_BY_INSTRUMENT.md`, `out/wave_us500/U2.json`
- U3: `docs/WAVE_US500_VERDICT.md`, `out/wave_us500/U3.json`
