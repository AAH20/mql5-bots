# What launches, and what is withheld — with the measured reason

This list is a **deliverable, not an omission.** A launch that does not say what it withholds is the
thing this programme exists to avoid.

## What LAUNCHES (compiled, measured, defensible)

All four panels compile clean on this host (`~/knowledge/mt5-install/compile_mql5.sh`):

| Product | `.ex5` | Bytes | SHA-256 (16) | Category | Comparator (measured) |
|---|---|---:|---|---|---|
| **`Panel_Risk`** | ✅ | 14,794 | `eafb7537b66055b3` | risk management | **Forex Trade Manager $99 / 686 rev**; Trade Assistant $100 / 216 rev |
| **`Panel_Journal`** | ✅ | 26,780 (was 19,702 pre-recompile) | not pinned — `.ex5` is **not byte-reproducible** (4 compiles of identical source -> 4 sizes) | journal / dashboard | Trade Journal & Dashboard ~$50–100 |
| **`Panel_News`** | ✅ | 21,624 | `bded669fe548054f` | news / calendar | **News Trade EA $347 / 272 rev** |
| `Panel_Core` | ✅ | 16,276 | `a56d548a1b06a202` | plumbing (shared shell) | not a product alone |

Supporting libraries: `RiskGovernance.mqh` (gate + boundary detector), `RiskCalc.mqh` (sizing),
`AuditTrail.mqh` (hash chain). Headers do not compile standalone and are shipped as plumbing.

**Compiled clean: 0 errors, 0 warnings** for all four — the log is the evidence, because this
MetaEditor build returns exit 1 even on success.

## What is WITHHELD, and why

### The strategy EAs — measured losers

| Artifact | Why withheld | Measured evidence |
|---|---|---|
| `Apex_FadeExtreme` | **fails DEV** (the withheld reason changed) | post-fix 6-year realised **+366.79** (was −1,236.28 pre-fix) and it beats buy-and-hold on TEST by +9.24 pp — but DEV is 1 of 4, so it is withheld for **inconsistency across windows**, not for losing. See `docs/FIX_FadeExtreme_windows.md`. |
| `Apex_GoldTrend` | the profit was a tester artifact | before: reported **+1,624.87**, realised **−560.78** |
| `Apex_VolExpansion` | one trade per winning year | Σ +72.79 on 10,000 over 6 y (≈0.12 %/y); 100 % concentration |
| `Apex_SessionBreak` | 1–3 trades per year | Σ +575.52; 100 % concentration |
| `Apex_ExecutionAC` | no edge | 62 trades, net **−514.59**, PF 0.11 |
| `Apex_QuoteLadder` | measured loser | −20.02 %; **0 trades on real daily data** |
| `Apex_ONNXBridge` | **deterministic UNTRAINED placeholder** | selling it as AI would be fraud |

**The whole fleet's reported profit was a measurement artifact:** reported net −3,278.81 decomposes
into **+16,405.81 carried (boundary-closed by the tester) on a −19,684.62 realised loss** — a **4.80×**
carried/reported ratio, with **28 of 50 report cells** flagged as having their top winner carried.

### The 8 DCC phase signals — negative information ratio out-of-sample

Frozen rules (`prereg` SHA `92b89b98…`), provably disjoint 10-year window (2010-01-01 → 2020-10-13,
114,680 bars): **positive absolute returns but a NEGATIVE information ratio on all 8** (−0.574 to
−0.978). They lose to simply holding their own basket. **PBO 0.657/0.699; MinBTL 33.1 y vs 6–10
available.**

### The demo capture

**NOT PRODUCED** — the OS-level pixel-capture path is approval-gated on this host and synthetic input
does not reach Wine. A rendering is not a capture and is not substituted for one.

## The rule that governs this list

`marketplace-product-positioning`: **a measured loser is listed as nothing, at any price**, and a
product is withheld when its evidence is absent *even if the code is finished*.

**What launches is the fleet's management components. What is withheld is its signals.** That is the
honest form of "make the bots launchable" — and the components are not a consolation prize: the risk
panel's category is the **highest-volume** category measured, and the news panel's is the
**highest-priced** one.
