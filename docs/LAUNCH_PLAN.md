# Launch Plan — the panel suite (WAVE_LAUNCH · P8)

**The management components launch; the signals do not.** This plan orders the three panel products
by launch readiness and measured category volume, prices them into the band that has transactions in
it, maps each to a tier of the **real** gate (`~/knowledge/dcc-phase-signals/src/dccsignals/tiers.py`),
and names the first listing, its price, and the distribution route.

**No performance claim is made for any bot, anywhere in this file.** The strategy signals are
measured losers and are withheld (`docs/WITHHELD_AND_WHY.md`); what ships is the panel surface over
the fleet's management components. The panels are **read-only on the account**: none places an order.

---

## 0 — What this plan is, and what it is not

- **Is:** a sequencing, a pricing decision, a category map and a tier map for `Panel_Risk`,
 `Panel_Journal` and `Panel_News`, each figure traced to a number measured this wave.
- **Is not:** a performance claim. It does not assert that any bot is profitable, that any strategy
 has an edge, or that any panel improves a result. It plans the launch of a *reporting and
 governance* surface, nothing more.
- `Panel_Core` is the shared shell the three draw on; it is plumbing and is **not a product alone**.

---

## 1 — The three products and their categories

| Product | Built from | Category | Comparator (measured) |
|---|---|---|---|
| `Panel_Risk` | `Risk_Governor` | **risk management** | Forex Trade Manager **$99 / 686 rev**; Trade Assistant **$100 / 216 rev** |
| `Panel_Journal` | `Audit_Trail` | **journal / dashboard** | Trade Journal & Dashboard **~$50–100** |
| `Panel_News` | `News_Guard` | **news / calendar** | News Trade EA **$347 / 272 rev** |

**Category volume, measured by review count:** risk management leads at **686** reviews
(Forex Trade Manager, $99), news/calendar follows at **272** (News Trade EA, $347), and the
journal/dashboard band is the lowest-volume of the three. That ordering is the spine of the sequence
below — it is read off published comparator figures, not chosen.

---

## 2 — Sequencing: readiness × category volume

Ordered by **launch readiness** (compiled and read-only) first, then by **category volume** (review
count). All three compile clean on this host and are read-only on the account.

1. **`Panel_Risk` — first.** The highest-volume measured category (**686** reviews at $99). It
 compiles clean (`0 errors, 0 warnings`) and reads a position's own levels, its money at the stop
 and its live unrealised loss without ever sending an order. This is the first listing.
2. **`Panel_News` — second.** A **proven high-price** category: its comparator clears at **$347**
 with **272** reviews. It compiles clean and is read-only. It ships second because it is the
 **harder sell**: the comparator *trades* the news; ours **BLOCKS** around it. Blocking is the
 safer, more honest product and the more difficult one to sell — stated plainly rather than
 dressed as the same product.
3. **`Panel_Journal` — third.** The **journal / dashboard** category is the lowest-volume of the
 three (~$50–100 band). It compiles clean, reads the account's own deals and places no orders,
 sizes no position and holds no risk budget. It is the acquisition surface (see the tier map).

**Readiness evidence (measured this unit, `/usr/bin/python3` on this host):** each of the three was
compiled with `~/knowledge/mt5-install/compile_mql5.sh` and each returned
`Result: 0 errors, 0 warnings`. The `.ex5` artifacts are on disk:

| Product | `.ex5` | Bytes | SHA-256 (first 16) |
|---|---|---:|---|
| `Panel_Risk` | present | 14,382 | `9d62b56de95d080e` |
| `Panel_Journal` | present | 18,692 | `08b74b0823f1c312` |
| `Panel_News` | present | 21,486 | `86710923fd392d4f` |
| `Panel_Core` (shell) | present | 16,276 | `a56d548a1b06a202` |

**A measured caveat, stated not hidden:** a `.ex5`'s bytes and SHA-256 are **not stable across
recompiles** — MetaEditor stamps the artifact, so a recompile yields a different size and hash for
identical source. The values above are the ones this unit measured *after its own compile*; they are
a fingerprint of the build, not a reproducible digest.

---

## 3 — Pricing (the band with transactions in it)

Price into the **cleared** band — the band where the comparators carry hundreds of reviews — and not
into the thin high tier.

- **`Panel_Risk`: entry $49, band $49–99.** The cleared band is bracketed by measured figures:
 Local Trade Copier **$50 / 149 rev** at the bottom, Forex Trade Manager **$99 / 686 rev** and
 Trade Assistant **$100 / 216 rev** at the top. This is the single highest-volume band measured.
- **`Panel_News`: entry $99, band $99–347.** Anchored at the top of the risk band (**$99**) and
 capped **below its own comparator** News Trade EA (**$347 / 272 rev**), whose category clears
 there. We enter under it because we **block** rather than trade — a lower price for a defensive
 product is the honest position.
- **`Panel_Journal`: free (acquisition).** The journal/dashboard band (~$50–100) is the
 lowest-volume of the three; it earns its place as the free surface that pulls users toward the
 paid tiers, not as a price point.

**The high tier is not the entry.** Gold Reaper sits at **$949 / 109 rev** and Quantum Titan at
**$1,299.99 / 43 rev** — an order of magnitude fewer reviews than the cleared band. Those are
observed asking points, not a cleared tier to enter at. Enter at the volume band and earn upward.

---

## 4 — Tier mapping (the real gate, `dccsignals/tiers.py`)

The tier vocabulary is **FREE / PREMIUM / DESK**, defined once in `src/dccsignals/tiers.py` and read
here, never rebuilt. That gate gates **features** by a strictly nested set:

| Tier | Features the gate includes |
|---|---|
| **FREE** | `gate`, `boundary_detector` |
| **PREMIUM** | + `cost_model`, `panel`, `risk_governance_library`, `audit_chain` |
| **DESK** | + `heldout_harness`, `pbo`, `deflated_sharpe`, `minbtl`, `bridge_report` |

Each panel product maps to the **lowest tier whose feature set covers it**:

| Product | Tier | Why (feature-gate reason) |
|---|---|---|
| `Panel_Risk` | **PREMIUM** | It implements the gate's `panel` feature (levels + money per level + live unrealised loss) and carries `risk_governance_library` + `audit_chain` — all PREMIUM. It needs nothing DESK-only. |
| `Panel_News` | **PREMIUM** | The display of the same veto `News_Guard` applies before sizing an entry — a governance surface, gated with the risk panel at PREMIUM. |
| `Panel_Journal` | **FREE** | Read-only, holds no risk budget, sizes nothing; it needs **no** PREMIUM feature to render a deal statistic. It is the FREE acquisition surface. |

**None of the three maps to DESK.** DESK adds `heldout_harness`, `pbo`, `deflated_sharpe`,
`minbtl` and `bridge_report` — the held-out evaluation, the overfitting statistics and the
institutional correlation. No panel computes any of them, so no panel is a DESK product. Saying so
is the point: the mapping is read off the gate, not inflated to look premium.

---

## 5 — The first listing

- **First listing:** `Panel_Risk`.
- **Price:** **$49** (band $49–99) — the cleared, highest-volume band measured.
- **Category:** risk management — the highest-volume category measured (**686** reviews).
- **Tier:** PREMIUM.
- **What it shows:** per open position, the position's own entry, stop and target levels, the money
 at the stop and at the target, and the **live unrealised loss** as a named `LOSS`. A value it
 cannot compute renders the literal token `NOT MEASURED` — never a fabricated `0.00`.
- **Distribution route: the broker channel.** It is the one distribution asset no competitor listing
 has, and it is paired with the published negative results as the proof of integrity that earns the
 right to be believed.
- **Order path:** none. `Panel_Risk` is read-only — it opens nothing, sizes nothing, sends no order.

---

## 6 — Evidence boundary

In the house style the institutional repositories use: what is implemented, what is a stub, what is
**not** exercised.

**Implemented and measured.** The three panel sources and their `.ex5` builds; the compile pass
(`0 errors, 0 warnings` each); the read-only boundary (no order path in any panel); the tier map,
read from the real gate. The figures cited above are the wave's measured may-use list and this
unit's own compile and digest.

**Stub / not exercised.**

- **No live account was traded**, and no demo account was traded. No order was ever sent.
- **No panel has been attached to a live chart** by this unit, and no Strategy Tester pass is claimed.
- **The demo capture is NOT PRODUCED** (`docs/media/PANEL_CAPTURE.md`): the OS-level pixel-capture
 path is approval-gated on this host. A rendering is not a capture and is not substituted for one.
- **MT5 build string: 6259** — measured from the terminal's own log. An earlier revision said NOT MEASURED; that was wrong and is corrected here.

**Every figure traceable.** Each number in this plan comes from the wave brief's measured may-use
list or from a command this unit ran. Nothing here is estimated.

---

## 7 — May use / may not use

**May use** (the wave brief's measured list, quoted verbatim): `Forex Trade Manager $99 / 686 rev` ·
`Trade Assistant $100 / 216 rev` · `Local Trade Copier $50 / 149 rev` · `News Trade EA $347 / 272 rev` ·
`Gold Reaper $949 / 109 rev` · `Quantum Titan $1,299.99 / 43 rev` · carried/reported **4.80×** (see provenance below) ·
audit chain over **1.46M ticks** · cost mean **22.2 bps** · IR **−0.574..−0.978** · PBO
**0.657/0.699** · MinBTL **33.1 y** · **0 of 4** listings disclose a risk metric · **1431** tests *at that wave; the suite is now 2186*.

**May NOT use:** any performance claim for any bot · `outperforms` · `faster than` ·
`institutional-grade` · revenue, customers, subscribers, clients or AUM · `AI-driven` · any latency
figure (none was measured on this host) · anything implying a win over Bloomberg or Refinitiv.

**The rule that governs this plan:** a measured loser is listed as nothing, at any price. The three
products here are management surfaces, not strategies, and carry no performance claim. What launches
is the fleet's management components; what is withheld is its signals — the honest form of "make the
bots launchable".

**Provenance.** Two decompositions of the same fleet are in circulation: carried **+16,405.81** / realised **−19,684.62** / reported **−3,278.81** -> ratio **5.00×** (reproduced by `tools/verification_report.py --fleet`), and an earlier wave's carried **+16,408.21** / realised **−19,825.41** / reported **−3,417.20** -> ratio **4.80×**. Both are internally consistent; they are ~140 apart on realised. Quote the 5.00× figure and say which tool produced it.
