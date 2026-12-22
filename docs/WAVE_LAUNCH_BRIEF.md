# WAVE_LAUNCH — binding brief (read this first)

**Goal.** Make the fleet's launchable parts launch-ready: the four on-chart PANELS as products, plus
the explicit withheld list. Nothing here asserts a strategy performance.

## The reframe this wave implements

The 14 bots **decompose**. Their strategy signals are measured losers and stay withheld, but their
**management components are real products** in proven marketplace categories:

| Product | Built from | Category | Comparator (measured) |
|---|---|---|---|
| `Panel_Risk` | `Risk_Governor` | risk management | Trade Assistant **$100 / 216 rev**; Forex Trade Manager **$99 / 686 rev** |
| `Panel_Journal` | `Audit_Trail` | journal / dashboard | Trade Journal & Dashboard **~$50–100** |
| `Panel_News` | `News_Guard` | news / calendar | News Trade EA **$347 / 272 rev** |
| `Panel_Core` | — | plumbing (shared shell) | not a product on its own |

**The components launch; the signals do not.** That is the honest form of "make the bots launchable".

## Known launch blockers (measured, not assumed)

- **`Panel_Journal` and `Panel_Risk` have NO `.ex5`** — never compiled. `Panel_Core` and
 `Panel_News` are compiled. `RiskGovernance.mqh` is a header and cannot compile alone.
- Compile with `~/knowledge/mt5-install/compile_mql5.sh` (the brief originally said `tools/compile_mql5.sh`, which does not exist - unit P8 caught it). A panel that does not compile is **NOT launchable** and must
 be reported as such, not described as ready.

## Rules (all binding)

1. **TDD iron law.** Failing test first, RUN it, confirm it fails FOR THE RIGHT REASON, then
 implement. A `ModuleNotFoundError` is not a behavioural RED — stub it so the RED is an assertion.
2. **`None` MEANS NOT MEASURED, never `0.0`.** A row the panel cannot compute must render the literal
 token `NOT MEASURED`, never a fabricated `0.00`.
3. **NO performance claim for any bot, anywhere.** No "profitable", "winner", "outperforms",
 "institutional-grade", "AI-driven", no revenue/customers/AUM, no latency figure.
4. **Declare the evidence boundary** in every product doc, in the house style your institutional
 repos already use: state what is implemented, what is a stub, what is NOT exercised, and the MT5
 build: cite **6259**, measured from the terminal's own log. An earlier revision of this brief said no build string exists; that was wrong.
5. **A panel is READ-ONLY on the account** unless it already places orders. If a panel has no order
 path, say so; do not add one.
6. **Python 3.9** where Python; `/usr/bin/python3 -m pytest`.
7. **Do NOT start a dev server.** Verify with the test runner, the linter and the compiler only.
8. **Every number comes from a command you ran**, quoted verbatim.

## Measured facts a unit MAY cite (nothing else)

`Forex Trade Manager $99 / 686 rev` · `Trade Assistant $100 / 216 rev` · `Local Trade Copier $50 /
149 rev` · `News Trade EA $347 / 272 rev` · `Gold Reaper $949 / 109 rev` · `Quantum Titan $1,299.99 /
43 rev` · carried/reported **4.80×** (see provenance below) · audit chain over **1.46M ticks** · cost mean **22.2 bps** ·
IR **−0.574..−0.978** · PBO 0.657/0.699 · MinBTL **33.1 y** · **0 of 4** listings disclose a risk
metric · 1431 + 396 tests.

## Report back exactly

(a) RED count + exact failure message; (b) GREEN count for your own file; (c) the full-suite count
you observed; (d) the real numbers, verbatim. If a value is `None`, say `None` and why. Report the
count you MEASURED, never one you expected.

**Provenance.** Two decompositions of the same fleet are in circulation: carried **+16,405.81** / realised **−19,684.62** / reported **−3,278.81** -> ratio **5.00×** (reproduced by `tools/verification_report.py --fleet`), and an earlier wave's carried **+16,408.21** / realised **−19,825.41** / reported **−3,417.20** -> ratio **4.80×**. Both are internally consistent; they are ~140 apart on realised. Quote the 5.00× figure and say which tool produced it.
