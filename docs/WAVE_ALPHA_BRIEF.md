# WAVE_ALPHA — a pre-registered search for an edge that survives the gate

## The one condition

**The gate decides, not the brief.** This wave is a search for alpha, and a search is exactly the process that manufactures false positives. The measured evidence for that is already in this repo:

- **PBO 0.657 / 0.699** — a 66–70% probability the existing backtests are overfit.
- **MinBTL 33.1 years against 6.0 observed** — the sample is far too short to distinguish signal from noise by backtest alone.

So every candidate is tested under the **pre-registered** protocol (`harness/fix_contract.py`) and the enhanced statistics (`signalterm`'s CPCV, purged K-fold, PBO, deflated Sharpe — **wired in, never rebuilt**). A candidate that fails is **a result**, and reporting one as a winner is the single worst outcome available to this wave.

**"Alpha winner" has a definition here, and it is not negotiable:** a positive net return at the **measured** cost, a **positive information ratio** against buy-and-hold on the identical window, on a **held-out** period, with **deflated Sharpe Φ(z) ≥ 0.97** and **PBO below 0.5**. Anything less is a curve.

## The two untested candidates

### A1 — the yield-curve macro regime (the strongest lead in the project)

**The measured fact:** the yield curve signal achieved **6/6 recall and 9/10 precision over 50 years** (recorded in the repo's own research). It is the only signal here that has ever measured real, and **no bot in the fleet uses it** — every one of the 14 is intraday FX. This is the candidate most likely to produce a genuine edge, because it is the only one whose input is a **documented macro relationship** rather than a price pattern.

Why it could work where the others cannot:
- **Horizon:** months, not minutes — so the 64.59 ms retail latency is irrelevant.
- **Turnover:** a handful of trades a year — so the 22.185 bps cost is small against a move measured in hundreds of pips.
- **Input:** FRED macro series, not OHLC.

**Its known handicap, which must be handled and stated:** every held FRED value is a **final revised** number, so the backtest sees data the live trader would not have had. That is **look-ahead**, and a yield-curve result that ignores it is worthless. The unit must either control it (vintage data if obtainable) or **state plainly that the result is contaminated and therefore inadmissible as evidence**.

### A2 — the true-cost re-test of the existing fleet

Every fleet backtest swept **5 bps**; the **measured** mean is **22.185 bps** — 4.44× optimistic. Nobody has asked which of the 14, if any, survives at the **measured** cost with **low turnover**. This is not a new strategy; it is the same strategies asked a harder question.

A candidate here is legitimate **only** if the change is a **reduction in turnover or cost**, never a re-parameterisation toward a better backtest. A re-spec is admissible only if PRE-REGISTERED.

## Units

| id | deliverable |
|---|---|
| **A1** | The yield-curve macro EA, built and measured under the gate: full horizon, measured cost, IR vs buy-and-hold, deflated Sharpe, PBO. **Handle the FRED look-ahead or declare the result inadmissible.** |
| **A2** | The fleet at true cost: for each of the 6 FX bots, the net and IR at **22.185 bps** against the 5 bps convention, and the turnover that would be required to make each viable. Name any that survives — or state that none does. |
| **A3** | **Verdict.** What passed the gate, what failed, and the deflated-Sharpe / PBO evidence for each. A pass is a pass and a fail is a fail; no candidate is promoted on a raw return. |

## Iron rules

- **The gate decides.** `fixed` requires a strict improvement over a recorded baseline AND beating the alternative on the identical window.
- **A lever that improves raw return while worsening the information ratio is NOT an improvement.**
- **Pre-registration is structural.** No candidate may be tuned after seeing its result; a re-spec is admissible only if registered before the run.
- **A `NO REPORT` year is MISSING, never a loss.** A missing baseline is MISSING, never 0.
- **`None` = NOT MEASURED, never 0.**
- **Report the FRED look-ahead honestly.** A contaminated result is inadmissible; say so rather than publishing it.
- **Do not touch the withheld verdict** unless a candidate genuinely passes the gate. If one does, say exactly which and on what evidence.
- **Wire in `signalterm`'s validated modules; do not rebuild them.**
- Canonical gate: `env -u PYTHONPATH /usr/bin/python3 -m pytest` — currently **2431 passed, 11 skipped, 1 xfailed, 0 failed**. Keep it at 0 failed.
- **DISK has filled twice today.** Check `df -k /System/Volumes/Data` before writing anything large.
- **Record path MANDATORY:** `out/wave_alpha/<ID>.json`.

## Owned paths

- A1: `src/mql5bots/alpha/yield_curve_regime.py`, `mql5/Apex_YieldCurve.mq5`, `tests/test_yield_curve_regime.py`, `out/wave_alpha/A1.json`
- A2: `tools/true_cost_retest.py`, `docs/TRUE_COST_RETEST.md`, `out/wave_alpha/A2.json`
- A3: `docs/WAVE_ALPHA_VERDICT.md`, `out/wave_alpha/A3.json`
