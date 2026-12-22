# WAVE_PREMIA — testing the documented alphas, and the breadth that decides whether they can be traded

## What the literature establishes, with citations

**The consistent alphas over the years are real and documented.** They are not folklore:

| finding | source |
|---|---|
| **97 predictors: returns −26% out-of-sample, −58% post-publication** | McLean & Pontiff, *Journal of Finance* 71(1), 2016, pp. 5–32, doi:10.1111/jofi.12365 |
| **212 predictors, 173,302 anomaly-months (1926–2024): 0.61%/mo → 0.42% → 0.30%, a −51% within-anomaly decline (paired t = −7.6)** | 2026 replication on the Open Source Asset Pricing library |
| **447 published factors: 46 replicate at t > 1.96; 13 at t > 3** | Hou, Xue & Zhang (2020) |
| **Momentum, value, low-risk and seasonality are sizable and significant in 1866–1926, before anyone could trade them** | "The Cross-Section of Stock Returns before CRSP" |
| **Size, short-term reversal and long-term reversal are weak in that same out-of-sample period** | same |
| **"Returns are higher for portfolios concentrated in stocks with high idiosyncratic risk and low liquidity"** | McLean & Pontiff, verbatim |

**The surviving four are momentum, value, low-risk and seasonality.** The rest of the zoo does not replicate. And **the survivors concentrate in illiquid, high-idiosyncratic-risk names — because arbitrage is expensive there.**

## The constraint that decides whether any of it is tradable here

**A retail MT5 account cannot hold the set where these premia live.** No 3,000-stock cross-section, no borrow, no illiquid names, no short book beyond a synthetic CFD. **The premia are real and structurally out of reach** — and that is a finding about the platform, not about the strategies.

**And one of them has already been measured here.** S2 ranks by 252-session trailing return — **that is 12-month momentum.** It failed: Sharpe **0.1296**, IR **−0.9262** against buy-and-hold. **But it ran on 48 large-cap survivors.** The literature's momentum uses ~3,000 stocks across the whole size distribution. **48 survivors is not a cross-section; it is the set that already won.**

## The two questions this wave answers

**Q1 — is the failure breadth or signal?** Re-run the documented momentum construction on the corpus, and measure how its result depends on **universe size and survivorship**. If momentum only works on a broad, survivor-inclusive cross-section, then this dataset cannot test it, and the earlier failure says nothing about momentum.

**Q2 — do the other two testable premia show up?** **Low-risk (betting-against-beta)** and **seasonality** are testable on 48 symbols over 30 years, and neither has been run. The literature finds low-beta earns positive alpha and the CAPM fails — that is a **directional** prediction this corpus can check.

## Units

| id | deliverable |
|---|---|
| **M1** | **Breadth and survivorship.** How the momentum result depends on how many names are in the book. Report the IR as a function of universe size, and state whether 48 survivors can test the anomaly at all. |
| **M2** | **Low-risk.** Sort by trailing volatility, hold the low-beta end against the high-beta end, and test whether the CAPM's prediction fails here as the literature says it does. |
| **M3** | **Seasonality**, and **the verdict**: which documented premia are reproducible on this corpus, which are untestable because of breadth or liquidity, and what that means for what can be shipped. |

## Iron rules

- **Cite every claim about the literature to its source.** A finding attributed to a paper must name the paper.
- **Do not claim a premium exists because a paper found one.** This wave tests; the papers are priors, not results.
- **Report IR beside every spread.** A long-short that earns without a positive IR against its benchmark has not earned.
- **A universe of 48 survivors cannot be presented as a cross-section.** Say it in the unit's own words.
- **No unit writes "ultimate", "guarantee", "ensure", "absolute alpha", or any promise of a positive result.**
- **The 14 bots stay withheld.** `None` = NOT MEASURED, never 0.
- **Both benchmarks on any long-short:** cash (market-neutral) and buy-and-hold of the long leg.
- **The measured cost applies**, per basket.
- **Label every claim FETCHED, INFERRED or UNVERIFIED.**
- **Records under `out/` are immutable against the suite** — read, never write.
- **Load the skills `strategy-backtesting`, `swarm-grounding`, `apex-project-manager` and `parallel-swarm-dispatch`.**
- Canonical gate: `env -u PYTHONPATH /usr/bin/python3 -m pytest` — **3257 passed, 11 skipped, 1 xfailed, 0 failed.** Background only.
- **Disk ~821 MB.** Check before writing.
- **Record path MANDATORY:** `out/wave_premia/<ID>.json`.

## Owned paths

- M1: `src/mql5bots/premia/breadth.py`, `tests/test_premia_breadth.py`, `out/wave_premia/M1.json`
- M2: `src/mql5bots/premia/low_risk.py`, `tests/test_premia_low_risk.py`, `out/wave_premia/M2.json`
- M3: `src/mql5bots/premia/seasonality.py`, `tests/test_premia_seasonality.py`, `docs/WAVE_PREMIA_VERDICT.md`, `out/wave_premia/M3.json`
