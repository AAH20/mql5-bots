# WAVE_PAIRS — the three instruments that were always available

## What is left, and it is not an acquisition problem

The tester holds **seven symbols**. Four have been run: EURUSD, GBPJPY, XAUUSD, US500. **GBPUSD, USDCHF and USDJPY have never been tested** — and they need no new data, no new venue, no new licence. They have been on this host the whole time.

**That is twenty-one bot-instrument cells nobody has looked at**, and it closes the last untested instrument set available here.

## Why these three are not interchangeable with EURUSD

| pair | what is different | what it tests |
|---|---|---|
| **GBPUSD** | materially higher realised volatility than EURUSD, wider spreads | whether the rules survive a noisier series at a higher cost |
| **USDJPY** | a carry pair, long trending regimes, different session behaviour | whether a rule tuned on a range-bound pair survives a trending one |
| **USDCHF** | **2015-01-15: the SNB abandoned the EURCHF floor and USDCHF gapped roughly 30% in minutes** | **the risk management, against an event no prior test in this programme contains** |

**The third row is the reason this wave matters more than another parameter sweep.** Every risk gate in the fleet — the drawdown halt, the stop distance, the sizing cap — has been validated on instruments that never gapped 30% in a minute. **A stress test the data actually contains is worth more than a synthetic one**, and this is the only one available.

## The measurement order

1. **Measure each pair's served history.** Do not assume a floor — probe it and corroborate against the report's own `Bars:` count. `bars == 0` is **NOT MEASURED**, never a losing year.
2. **Charge each instrument's own cost**, read from its own records. Do not reuse EURUSD's 22.185 bps.
3. **Run the six bots unchanged.** No re-parameterisation — the question is whether the rules survive a different instrument, not whether a new rule can be fitted to one.
4. **Report IR against buy-and-hold on the identical window**, beside every net.
5. **The SNB event gets its own section.** What the bots did on 2015-01-15: the fill, the slippage implied, whether any gate fired, and whether the account survived.

## Units

| id | deliverable |
|---|---|
| **T1** | **GBPUSD and USDJPY.** Measure history, charge each instrument's cost, run the six bots unchanged, report IR and the positive-year ratio. |
| **T2** | **USDCHF, and the SNB event.** Same measurements, plus the 2015-01-15 section: fills, implied slippage, which gates fired, and whether the equity survived. |
| **T3** | **The verdict.** Whether any bot survives on any of the three, what the SNB test says about the risk layer, and whether the instrument set is now exhausted. |

## Iron rules

- **Do not re-parameterise.** The bots run as shipped. A fitted rule is a new candidate needing its own pre-registration.
- **Measure each history floor; never assume it.**
- **Cost is per-basket and per-instrument.** Report the figure actually charged.
- **Serialize the tester** via `tester_lock.sh`. Concurrent runs OOM-kill and produce `NO REPORT`, which is not a measurement. Exit 75 = `NOT MEASURED`, not a bot failure.
- **`Model=1`, 1-minute OHLC, stated.** It understates cost, so a negative result is a lower bound — and on the SNB gap that understatement is largest.
- **Watch `InpSymbol`.** `Apex_GoldTrend` carries a hard-coded symbol and produces a report whose deals name a different instrument. **Check every report's deal table matches the chart symbol before recording a number.**
- **No unit writes "ultimate", "guarantee", "ensure", "absolute alpha", or any promise of a positive result.**
- **The 14 bots stay withheld** unless a bot clears the full gate on held-out data.
- **`None` = NOT MEASURED, never 0.** A missing year is MISSING; `bars == 0` is not a loss.
- **Label every claim FETCHED, INFERRED or UNVERIFIED.**
- **Records under `out/` are immutable against the suite** — read, never write.
- **Load the skills `strategy-backtesting`, `swarm-grounding` and `mql5-headless-compile-macos`.**
- Canonical gate: `env -u PYTHONPATH /usr/bin/python3 -m pytest` — **3372 passed, 11 skipped, 1 xfailed, 0 failed.** Background only.
- **Disk: the US500 grid took it from 870 MB to 244 MB mid-run before recovering.** Check `df -k /System/Volumes/Data` before starting and between years.
- **Record path MANDATORY:** `out/wave_pairs/<ID>.json`.

## Owned paths

- T1: `tools/run_pairs.py`, `out/wave_pairs/T1.json`
- T2: `tools/run_usdchf.py`, `docs/SNB_STRESS_TEST.md`, `out/wave_pairs/T2.json`
- T3: `docs/WAVE_PAIRS_VERDICT.md`, `out/wave_pairs/T3.json`
