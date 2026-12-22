# WAVE_REBASE — close the last three gaps, then re-rank everything under the correct instrument

## The word this wave does not use

**"Ultimate" is a superlative and no unit may write it.** The MQL5 listing rules ban superlatives outright (§IV.3), and more importantly the programme has just spent ten waves proving that a confident adjective is what a defect hides behind. **Nothing here claims to be ultimate. Everything here is measured.**

## What is left, and why it is the whole story

The gate now computes the deflated Sharpe in the statistic's documented units. **Every ranking in this programme was computed before that fix.** Which means:

- The **order** of the candidates may change. A reading that was **depressed** by the wrong ruler can move up; one that was **inflated** can move down.
- **Three open items** remain, all named by units that did not own them.

**A ranking computed with a broken instrument is not a ranking.** Re-basing all of them is the only "enhancement" that is currently justified.

## The three open items

| item | what is wrong | measured by |
|---|---|---|
| **`loop/deflator.py:568`** | an undeclared bar call inside the deflator itself | U4's scanner, asserted set |
| **`shape/cross_sectional.py:966`** | an undeclared bar call on the gate path | U4's scanner, asserted set |
| **`out/wave_alpha/measure_a1.py:206`** | feeds an annualised Sharpe with a session count — **now raises** | U4, by design |

**The scanner already fails if one of these is fixed without the asserted-list entry being removed** — so they cannot be closed and then forgotten.

## The gap nobody has closed: the DCC signals were never deflated

**Eight DCC signals have no deflated Sharpe at all.** Their records carry no trial variance, no observation count and no moments, so the statistic **cannot** be computed on them — and their verdicts rest on the information ratio alone. That is **NOT MEASURED**, not zero, and it means **one of the gate's four conditions has never been applied to them.**

## Units

| id | deliverable |
|---|---|
| **R1** | **The three open items.** Declare the basis at both sites, fix the A1 caller, remove the corresponding asserted-list entries, and prove the scanner still has teeth. |
| **R2** | **The re-baseline.** Re-measure **every recorded candidate** under the corrected gate and produce the **ranking**, old order beside new order. Name every position that moved and by how much. |
| **R3** | **The DCC deflation.** Compute the deflated Sharpe for the 8 DCC signals, or record `NOT MEASURED` with the reason. Then state what their verdicts look like with all four conditions instead of three. |

## Iron rules

- **No unit writes "ultimate", "guarantee", "ensure", or "absolute alpha".**
- **Old and new side by side, always.** A re-ranking that shows only the new order hides whether the instrument mattered.
- **A reading that moves UP is as much a finding as one that moves down.** The error was not a uniform discount.
- **A position that changes must be explained by the mechanism, not just reported.**
- **`NOT MEASURED` is not zero.** Eight DCC signals with no deflation is a fact about their records, not a failure of their strategies.
- **No promotion.** Closing a defect removes a false pass; it does not create a true one. The programme has zero gate passes and this wave must not manufacture one.
- **The gate is unchanged. No raw-return promotion.**
- **Label every claim FETCHED, INFERRED or UNVERIFIED.**
- **The 14 bots stay withheld** unless a candidate passes on held-out data **and** survives controls **and** clears the corrected deflation.
- **No performance claim, no customer/revenue/AUM/latency figure.**
- **Records under `out/` are immutable against the suite** — read, never write.
- **Load the skills `strategy-backtesting` and `swarm-grounding` before starting.**
- Canonical gate: `env -u PYTHONPATH /usr/bin/python3 -m pytest` — **3163 passed, 11 skipped, 1 xfailed, 0 failed.** Keep it at 0 failed. Background only.
- **Disk ~3259 MB.**
- **Record path MANDATORY:** `out/wave_rebase/<ID>.json`.

## Owned paths

- R1: `src/mql5bots/loop/deflator.py`, `src/mql5bots/shape/cross_sectional.py`, `out/wave_alpha/measure_a1.py`, `tests/test_deflator_call_sites.py`, `out/wave_rebase/R1.json`
- R2: `tools/rebased_ranking.py`, `docs/REBASED_RANKING.md`, `out/wave_rebase/R2.json`
- R3: `tools/dcc_deflation.py`, `tests/test_dcc_deflation.py`, `out/wave_rebase/R3.json`
