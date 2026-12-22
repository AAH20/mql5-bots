# WAVE_LIST — binding brief (read this first)

**Goal.** Produce the artifacts that CAN honestly be listed, fix the one defect that is genuinely
fixable, and state the bridge to the institutional repos — without making a single performance claim
the measurements do not support.

## The hard constraint (violating it fails the unit)

**The 14 bots are measured losers and are NOT listable as strategies.** Measured this session:

| Finding | Value |
|---|---|
| DCC clusters, information ratio on a frozen disjoint 10-year window | **negative for all 8** (−0.574 to −0.978) |
| FX fleet profit | **+16,405.81 carried (boundary-closed) on a −19,684.62 realised loss** |
| MinBTL required vs available | **33.1 y vs 6–10 y** |

`marketplace-product-positioning`: *a measured loser is listed as nothing, at any price.*

**So no unit may write, imply or hint a performance claim for any bot.** The listable artifact is the
**governance/verification chassis** (System A), whose evidence is measured and independent of any
strategy's return. A unit that finds itself needing a performance claim has found a defect in the
plan — report it, do not paper over it.

## Rules (all binding)

1. **TDD iron law.** Failing test first, RUN it, confirm it fails FOR THE RIGHT REASON, then
 implement. A `ModuleNotFoundError` is not a behavioural RED — stub it so the RED is an assertion.
2. **`None` MEANS NOT MEASURED, never `0.0`.**
3. **No performance claim, no revenue, no customers, no "AI-driven", no "institutional-grade", no
 latency figure, no "outperforms".** No claim to beat Bloomberg/Refinitiv.
4. **Declare the evidence boundary** in every artifact, in the style your own repos already use:
 state what is implemented, what is a stub, and what is NOT exercised. `Apex_ULL`'s README is the
 house style — copy its posture, not just its content.
5. **Python 3.9** where Python; `typing.Optional/Sequence/Tuple`, never `X | None`.
6. **Free/public only.** No proprietary subscription, no paid feed.
7. **Do NOT start a dev server.** Verify with the test runner and the linter only.
8. **Every number comes from a command you ran**, quoted verbatim.
9. Run tests with `/usr/bin/python3 -m pytest`.

## Repos and roots

- MQL5 fleet: `/Users/ahmedhassan/knowledge/mql5-bots` (tests: `/usr/bin/python3 -m pytest`)
- DCC signal layer: `/Users/ahmedhassan/knowledge/dcc-phase-signals`
- Institutional repos (READ ONLY, for the bridge unit): `~/Downloads/a2z-soc-main 2/{Apex_ULL,Apex_Tick,Apex_QuantFabric,swarm-substrate}`

## Measured facts a unit MAY cite (nothing else)

343/348 tests passing · 392,321 bars / 48 symbols (44 at 10y) · 114,680 held-out bars over
2010-01-01..2020-10-13 · +16,405.81 carried on −19,684.62 realised (5.0× ratio) · cost model mean
**22.2 bps** at $1M (max 77.1), 4.44× the flat 5 bps assumption · PBO 0.657/0.699 · MinBTL 33.1 y ·
IR −0.574..−0.978 held-out · audit chain `chain_ok=true seal_ok=true` over 1.46M ticks ·
gate refuses an unmeasured statistic · 13F mean filing lag 43.52 days.

## Report back exactly

(a) RED count + the exact failure message; (b) GREEN count for your own file; (c) the full-suite
count you observed; (d) the real numbers your deliverable produced, verbatim. If a value is `None`,
say `None` and why. Report the count you MEASURED, never one you expected.
