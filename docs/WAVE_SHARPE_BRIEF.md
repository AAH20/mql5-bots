# WAVE_SHARPE — raise the Sharpe of the construction, not the size of the family

## The measurement that sets this wave's target

S2's cross-sectional book passed **three of four** gate conditions and was killed by the fourth. The numbers that decide what to do next are its **cost decomposition**:

```
gross return       +1.9544
cost drag           1.0116      <- 52% of the gross went to cost
net at 22.185 bps  +0.0735
raw Sharpe          0.0815
deflated-Sharpe bar 0.2598      <- at n_trials = 25
```

**Two facts, and they point in opposite directions.**

**Fact 1: cost ate half the gross.** 670 rebalances, 21-session cadence, `sum|Δw|` charged at the measured 22.185 bps. The single largest identified drag on this book is turnover, not signal quality.

**Fact 2: the gap to the bar is 3.2x.** Even halving the cost drag does not close it. `0.0815` must reach `0.2598`.

**And the binding rule from the skill:** *raise the Sharpe of the CONSTRUCTION, not the size of the family* — because **`n_trials` is already 25 and every new candidate raises the bar further.** This wave adds **exactly two** candidates and declares them honestly.

## What counts as a CONSTRUCTION change, and what is just tuning

The distinction is the whole wave. **A parameter re-selected after seeing the result is the defect this programme exists to prevent.** So:

| legitimate (a rule that changes how the book is BUILT) | illegitimate (a knob re-selected toward a better backtest) |
|---|---|
| **Volatility-scaled / risk-parity weights** — position size set by inverse volatility, so no single name dominates the book's risk | lengthening the lookback until the number improves |
| **A no-trade band** — rebalance only when a weight has drifted past a declared threshold, which is a rule about *when* to trade, not *what* to hold | shortening the cadence until the net turns positive |
| **Volatility-adjusted ranking** — rank on risk-adjusted rather than raw trailing return | adding variants until one clears |

**Both legitimate changes must be declared before the run, and each is ONE candidate.**

## The honest arithmetic to state up front

**Volatility scaling typically raises a Sharpe by tens of percent, not by 3.2x.** So the expected outcome is that **neither construction closes the gap** — and the honest finding is then **not** "the construction failed" but the sharper statement:

**the bar this book must clear is set by the size of the search that found it, and no construction change of this kind reaches it.**

That is a structural finding about **search breadth**, not about the signal. State it that way if it is what the numbers say.

## Units

| id | deliverable |
|---|---|
| **V1** | **Volatility-scaled / risk-parity cross-sectional book.** One candidate, pre-registered, both benchmarks reported, cost charged at 22.185 bps. Report the Sharpe against the bar and the cost decomposition. |
| **V2** | **The no-trade band.** One candidate, declared threshold before the run, attacking the 52% cost drag directly. Report whether the cost drag actually falls and whether the Sharpe rises enough. |
| **V3** | **The verdict, and the Sharpe arithmetic.** What each construction achieved, what bar it faced, and the explicit statement of what would be needed to clear it. Include the cost sweep (0 / 5 / 22.185 bps) so the reader sees where each construction dies. |

## Iron rules

- **Two candidates. Not three, not ten.** The family size sets the bar, and this wave must not raise it more than it must.
- **The construction change is declared before the run.** A parameter re-selected after seeing a result is refused.
- **Both benchmarks on every candidate** — exposure-matched primary, directional secondary. A book that clears cash and loses to buy-and-hold is reported exactly that way.
- **Cost is charged per basket at the measured figure**, and the whole curve (0 / 5 / 22.185) is reported.
- **No unit writes "ensure", "guarantee", "absolute alpha", or any promise of a positive result.**
- **The gate is unchanged. No raw-return promotion.** A failed candidate is retired with its reason and its region eliminated.
- **Label every claim FETCHED, INFERRED or UNVERIFIED** (`swarm-grounding` §3a-ter). A figure with no backing record stays UNVERIFIED and says so.
- **Do not fabricate a refutation** (`swarm-grounding` §3a-bis). Refute only on same-layer evidence; a scoped claim is not a false claim.
- **`None` = NOT MEASURED, never 0.** A missing year is MISSING.
- **The 14 bots stay withheld unless a candidate passes on held-out data.**
- **No performance claim, no superlative, no customer/revenue/AUM/latency figure.**
- Canonical gate: `env -u PYTHONPATH /usr/bin/python3 -m pytest` — **2903 passed, 11 skipped, 1 xfailed, 0 failed.** Keep it at 0 failed.
- **Disk at 3004 MB** — check `df -k /System/Volumes/Data` before writing; prefer appending to records over large new artifacts.
- **Load the skills `strategy-backtesting` and `swarm-grounding` before starting.** The first owns the gate, the cost sweep and the construction-vs-family rule; the second owns the evidence labels.
- **Record path MANDATORY:** `out/wave_sharpe/<ID>.json`.

## Owned paths

- V1: `src/mql5bots/shape/vol_scaled.py`, `tests/test_vol_scaled.py`, `out/wave_sharpe/V1.json`
- V2: `src/mql5bots/shape/no_trade_band.py`, `tests/test_no_trade_band.py`, `out/wave_sharpe/V2.json`
- V3: `docs/WAVE_SHARPE_VERDICT.md`, `out/wave_sharpe/V3.json`
