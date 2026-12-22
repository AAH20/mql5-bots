# WAVE_FIX — the verdict on the 14 bots

**Not one of the 14 is fixed.** Every pre-registered re-spec failed out-of-sample. But the wave
changed *what we know*: it moved the finding from "these strategies lose" to **"these strategies
cannot be fixed by re-speccing them — and here is the structural reason"**.

Every number below traces to a command in the unit's own report. No MQL5 port was made anywhere,
because a port is authorised only on a gate pass and none passed; all six EA files are unmodified
(verified by mtime).

## The result, all 14

### The six FX bots

| Bot | Derived verdict | The measured reason |
|---|---|---|
| `Apex_FadeExtreme` | `still-losing` | The only separating features are the EA's **own churn** (`stop_dist_atr` 0.8229, `offset_atr` 0.8037 — but they collapse to 0.60/0.55 on first entries, i.e. the AUC measures re-entries after a stop *inside the same hour*). Re-spec on TEST: gross **+141.25** over 710 trades against cost **−$18,926.77** — the cost is **~134× the edge** |
| `Apex_GoldTrend` | `still-losing` | DEV is **single-class** (87 trades, **0 winners**) → nothing to separate. Re-spec DEV **−278.65**, TEST **−191.48**, and it loses at **every** cost level **including zero** → negative alpha, not a cost artifact |
| `Apex_VolExpansion` | `not-fixable-this-way` (**structurally proved**) | Realised book **−3,009.06** over 107 trades, **0/6 years positive**, and **all 102 strategy-closed trades are losses**. Every carried trade wins (5/5); **no realised trade does (0/102)**. The EA carries only a stop → realised net is **≤ 0 for ANY entry filter** |
| `Apex_SessionBreak` | `not-fixable-this-way` | **Root cause is a logic defect**: the time stop (`InpHoldBars=6`) **never fired — 0 of 21 exits**. The un-closed January position then blocks `OnTick` for the rest of the year. All 3 winners are boundary-carried **and entered outside the EA's own `[8,16)` session window**; the 13 in-session entries are 13 losses |
| `Apex_ExecutionAC` | `not-fixable-this-way` | It is an **execution scheduler, not a signal**: unconditional BUY, fixed 200-pt stop, **no take-profit** → **444 strategy-closed trades, every one a stop-loss**. Zero realised winners in every year; all 11 "wins" on disk are boundary marks |
| `Apex_QuoteLadder` | `still-losing` — **but the bug is fixed** | The zero-trade defect is **real, proven and fixed** (0 → **1,580 trades**): it quoted the ladder off the *current* bar's close then tested the fill against *that same bar*, making both branches unsatisfiable on **2511/2511** bars. Re-spec still fails on the **realised** fill model (−20.05%) |

### The eight DCC signals

| Signal | Derived verdict | The measured reason |
|---|---|---|
| C1 demand & site | `not-fixable-this-way` | No feature clears 0.10 under **any of four cost conventions**. Cost confirmed but not sufficient: TEST **−51.91%** at the measured rate, **0/7 years positive**. Cutting turnover 1222 → 935 buys back part of the cost, none of the edge |
| C2 design & eng | `not-fixable-this-way` | Max \|AUC−0.5\| = **0.0978**. At the measured cost the rule is **−28.99%** — **the cost flips the sign** of the +0.47% headline |
| C3 supply & proc | `not-fixable-this-way` | Every feature AUC in **[0.492, 0.528]**. **The brief's 3-condition gate PASSES on TEST** — that is the trap, it would have marked C3 `fixed`. The decisive test fails: IR **−0.925**, buy-and-hold **+1212.48%** |
| C4 build & comm | `still-losing` | Nothing separates at the instructed unit (max 0.0538). The re-spec improves materially (TEST −37.98% → **−27.95%**) but **IR stays negative** (−1.174 → −1.105) |
| C5 onboard & operate | `improved-not-passing` | **The strongest candidate — and the re-spec made it WORSE**: TEST +58.23% → **+58.17%** (**−0.0654 pp**). IR unmoved (−0.659 → −0.657). The DEV separation **reversed** out-of-sample (TEST AUC **0.3947**) |
| C6 capacity & maint | `not-fixable-this-way` | Nothing separates. **At flat 5 bps the rule PASSES the gate (5/7 years, +8.09%); at the measured cost it is −46.05%, 1/7.** The cost model *is* the verdict |
| C7 incident & optim | `not-fixable-this-way` | At the measured cost the headline **flips sign**: +32.74% → **−2.87%**, IR −0.706 |
| C8 refresh & decomm | `improved-not-passing` | Nothing separates; the one crossing is a **flat-bar construction artifact** (a flat bar has `signal_value=0.0` and net ≤0 by construction — 10,511 of 24,907 periods). The long/flat re-spec clears the literal gate on TEST (+75.91%) but it is **E7's rule chosen ON the TEST window** → in-sample; IR **−1.35**, *worse* than v1 |

## The structural finding — the most important result of the wave

**The FX fleet's realised book is negative by construction, not by bad luck.**

- `VolExpansion`: carries only a stop, no take-profit → **every** strategy-closed trade is a loss.
- `ExecutionAC`: unconditional entries, fixed stop, **no take-profit** → **444 of 444** stop-losses.
- `SessionBreak`: the time stop **never fires** → the position is held to the window boundary.

So the fleet's reported profit was **never strategy profit**. It was the tester's boundary carry —
which is the mechanism behind **+16,405.81 carried on a −19,684.62 realised loss**. The bots were
not unlucky; they were **structurally incapable of a realised win** in the configurations tested.

## Defects found in MY OWN frozen contract (both fixed here, TDD, mutation-probed)

The units found real defects in the instrument I gave them. Both are corrected, with tests:

1. **`verdict()` raised on an un-frozen record.** Units D1 and D4 showed this left the brief's
   "if NOTHING separates, report `not-fixable-this-way`" branch with **no derivable verdict at all**.
   An absent result is `not-measured`, not an exception. → now returns `not-measured`.
2. **The gate could not tell a fix from a no-op.** Unit D5 showed a re-spec that made C5 **worse by
   0.07 pp** derived **`fixed`**, because the gate tests *profitability* and unmodified C5 already
   cleared it. `fixed` now requires **beating a recorded baseline**; without one →
   `passes-gate-unverified`. Two child tests that pinned the old behaviour were re-pointed, with the
   reason written into them.
3. **The brief's 3-condition gate lacked "beat the alternative"** (units D3, D8). A rule that loses
   to buy-and-hold by 1150 pp passes the literal gate. The decisive condition must be in the gate,
   not beside it.

## Harness defects found (reported, not repaired)

1. **`harness/evaluate.py::run_e2e` cannot score FX** — no contract multiplier, so EURUSD P&L is
   ~100,000× too small; the default flat `spread=0.30` produces the entire −8.8%.
2. **The stop-fill phantom** — `run_e2e` exits at `pos.stop` without checking the fill was on the
   correct side, so a long that gaps past its stop is *paid*: **85 of 138 stop exits are "winners"**,
   phantom gains **248.9% of the reported net**. Controls (zero-drift GBM, time-reversed series)
   both "profit" under this model and both lose under a realised one.
3. **`src/mql5bots/quote_ladder.py`** — the adverse-selection term is **dimensionless** (constant
   1.290770) added to dollars: harmless on SP500 (4.47 bps), a **117% spread** on EURUSD.
4. **`_auc` is O(n_win·n_loss)** — 34.9 s for a single call on 16,877 rows.
5. **The "22.2 bps" cost figure does not reproduce.** Units measured 22.6 / 26.45 / 28.08 / 30.34 /
   47 / **54–124 bps** depending on the basket — C4's illiquid basket is the outlier. A single
   programme-wide constant is not supported; the cost must be per-basket.
6. **DEV is total-return, TEST is raw close** (5 units). The two windows are **not the same series** —
   a protocol-level basis mismatch, disclosed but not yet fixed.

## Verdict

**The 14 bots are not fixed, and the measurement says they cannot be fixed by re-speccing them.**
A signal with a negative information ratio is not made positive by choosing a different entry gate —
and 13 of 14 units confirmed it empirically, several of them *structurally*.

What **is** fixable is the **logic layer**, and `QuoteLadder` proved it: a real bug, correctly
diagnosed, fixed, **0 → 1,580 trades**. That layer must be fixed **before** any further re-spec,
because a bot whose time stop never fires is **not being measured fairly** — its result says more
about the defect than about the idea.

**Next honest step:** fix the logic defects (`SessionBreak`'s never-firing time stop, the missing
take-profit in `VolExpansion`/`ExecutionAC`), then re-measure. **Do not tune.** The one thing this
wave establishes beyond doubt is that tuning an entry gate cannot rescue a rule that has no edge.

## Verification — what the parent checked, and what it did NOT

| Check | Result |
|---|---|
| FX suite (mql5-bots) | **1696 passed, 6 skipped, 1 xfailed, 0 failed** |
| DCC suite (dcc-phase-signals) | **582 passed, exit 0** |
| All six EA files unmodified (no unauthorised port) | **confirmed by mtime** — none postdates the wave |
| 14 reports + 14 re-spec modules on disk | **confirmed** |
| Contract defect 1 (`verdict()` raised) | **confirmed, then fixed, then re-probed** |
| Contract defect 2 (no-op derived `fixed`) | **confirmed, then fixed, then re-probed on real data** |
| C5's real verdict after the fix | **re-derived by running the module**: base +58.2337% vs re-spec +58.1683% → `improved-not-passing` |

**What was NOT independently verified, stated plainly.** The per-unit *numbers* rest on each unit's
own report and its own integration tests (which pass and read the real corpus) — the parent did not
re-run all 14 modules, several of which take minutes. Two attempts to spot-check the load-bearing
structural claim (that the FX fleet cannot produce a realised win) from the raw reports were
**inconclusive**: a whole-file regex matched tokens in prose (2,464 spurious "take-profits" — the
same substring trap as the earlier `ica`→`critical` miscount), and the shared parser's API did not
expose the deals table as assumed. **The claim therefore rests on the units' own pinned tests, not
on an independent re-derivation.** A `V1` fan-in that re-derives all 14 records from the modules is
the correct next step if this verdict is going to be published externally.

**Only 2 of 14 units wrote a machine-readable record** (D3, F6 — `out/wave_fix/*.json`). The other
12 delivered the `docs/FIX_*.md` report but no JSON, so there was nothing uniform for a fan-in to
read. That is a **brief defect** (the deliverable list did not mandate the record path), and it is
the reason this consolidation was done by hand.
