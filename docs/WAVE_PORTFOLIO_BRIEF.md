# WAVE_PORTFOLIO — the one structural question never asked

## What has been exhausted, and what has not

**Twelve waves have tested every candidate in isolation.** Fourteen bots, eight DCC signals, three candidate families, two controls, a corrected gate. **Zero passes.** That question is closed.

**The question that has never been asked: what do they do together?**

Two facts make this more than a formality:

1. **A set of negative-expectancy strategies can have positive combined expectancy only if they hedge each other** — and that is a claim about **correlation**, which has never been measured.
2. **The information ratio of a portfolio is not the average of its members'.** It depends on the covariance structure, and a book of individually-unbeatable strategies can beat its benchmark if their tracking errors offset. That is precisely how multi-strategy funds are built.

**The honest prior is that this fails too.** Six losers with correlated exposure stay losers. But **correlation has never been measured**, so "it will fail" is currently an assumption, not a result — and this programme's entire method is that an assumption is not a finding.

## The measurements that decide it

| measurement | why it decides |
|---|---|
| **the correlation matrix** of the candidates' return series | if every pair is above ~0.8, there is nothing to diversify and the question is answered without a portfolio |
| **the combined equity curve** at the measured cost | a portfolio pays cost on the union of its trades; a combination can lose to its best member on cost alone |
| **the combined IR against the appropriate benchmark** | the only number that answers "does the whole beat holding", and it is not the average of the parts |
| **the contribution decomposition** | which member HELPS and which DILUTES — a portfolio is not a democracy, and one bad member can sink a good one |
| **the correlation of the losers specifically** | two losing strategies that offset are worth more than two that agree |

## What counts as a legitimate finding

- **A correlation matrix where every pair is high** → **the question is answered**: there is no diversification, and no portfolio is needed to see it. **That is a complete result.**
- **A combined IR that beats the best member** → worth examining, and it must then face the **full gate**, not a shortcut.
- **A combined IR below the best member** → the combination **diluted**, and the member that did it is named.
- **A portfolio that only improves because it trades less** → that is a **cost** result, not a diversification result, and must be labelled as such.

## Units

| id | deliverable |
|---|---|
| **P1** | **The correlation structure.** The pairwise correlation of every candidate's return series on a **common window**, with the window stated, the overlap size given, and any pair that cannot be computed recorded `NOT MEASURED` with the reason. Report whether any diversification exists at all. |
| **P2** | **The combinations.** The equal-weight book, the inverse-volatility book, and the best-single-member benchmark, each at the **measured cost** and each measured against the exposure-matched benchmark. Report the combined IR, the contribution of each member, and whether the whole beats its best part. |
| **P3** | **The verdict.** Whether diversification rescues anything, and the honest statement of what the answer closes. |

## Iron rules

- **The common window is stated and the overlap size given.** Comparing series over different windows is the defect this programme has found four times.
- **A pair that cannot be computed is `NOT MEASURED` with the reason** — never dropped silently and never filled with zero.
- **A combination that improves only by trading less is a COST result**, and saying so is part of the finding.
- **The full gate applies to any combination that looks promising** — deflation, PBO, held-out, both benchmarks. No shortcut for a portfolio.
- **Deploying more capital into a losing combination is not an enhancement.** Name the direction honestly.
- **No unit writes "ultimate", "guarantee", "ensure", "absolute alpha", or any promise of a positive result.**
- **The 14 bots stay withheld**, and so do the 8 DCC signals, unless a combination clears the full gate on held-out data.
- **`None` = NOT MEASURED, never 0.** A missing year is MISSING.
- **No performance claim, no superlative, no customer/revenue/AUM/latency figure.**
- **Label every claim FETCHED, INFERRED or UNVERIFIED.**
- **Records under `out/` are immutable against the suite** — read, never write.
- **Load the skills `strategy-backtesting` and `swarm-grounding` before starting.**
- Canonical gate: `env -u PYTHONPATH /usr/bin/python3 -m pytest` — **3199 passed, 11 skipped, 1 xfailed, 0 failed.** Keep it at 0 failed. **Background only** — a foreground run hits the 420 s tool cap and takes the unit with it.
- **Disk is tight (~880 MB, and it has fallen mid-run before).** Check `df -k /System/Volumes/Data` before writing; keep your own footprint to kilobytes.
- **Record path MANDATORY:** `out/wave_portfolio/<ID>.json`.

## Owned paths

- P1: `tools/portfolio_correlation.py`, `tests/test_portfolio_correlation.py`, `out/wave_portfolio/P1.json`
- P2: `tools/portfolio_combine.py`, `tests/test_portfolio_combine.py`, `out/wave_portfolio/P2.json`
- P3: `docs/WAVE_PORTFOLIO_VERDICT.md`, `out/wave_portfolio/P3.json`
