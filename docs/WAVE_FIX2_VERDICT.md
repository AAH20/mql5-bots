# WAVE_FIX2 — the verdict on all 14 bots

**Every bot is measured. None is launchable as a strategy.** But this wave is not a null result: it
found and fixed **four real logic defects** — one of which was silently corrupting its bot — verified
on 1-minute-OHLC bars, and it converted a fifth artifact into an honest one. The bots are fixed. **They still
lose.**

That distinction is the whole finding, and it is stated deliberately: *fixing the defect removes the
reason a bot could not win; it does not supply an edge.*

## The FX fleet — what was broken, and what the fix measured

| Bot | The defect found | The fix, verified | Realised, before → after | Verdict |
|---|---|---|---|---|
| `FadeExtreme` | re-entered after every stop-out **inside the same hour**, at a price already on the stop | same-hour stop-outs: **2,599 → 0** | **−1,284.10 → −421.21**; positive years **1/6 → 3/6**; hit rate 19.9% → 35.8% | `fixed` / substantive **`improved-not-passing`** |
| `GoldTrend` | **no profit exit at all** — 138 realised trades, **0 winners** | 905 take-profit exits, **762 wins**; every realised win is a `tp`; 722 stop exits, **0 wins**; boundary carry **+4,551.54 → +2.40** | **−3,715.18 → −959.14** | `fixed` / substantive **`improved-not-passing`** |
| `VolExpansion` | **no profit exit** — all 102 strategy-closed trades were losses | a realised win is now **POSSIBLE**: **0 → 242** realised winners | raw **−3,009.06 → −457.14** — **but after cost the unmodified baseline (−4,007.78) is the LEAST-BAD of all four variants** | **`still-losing`** |
| `SessionBreak` | **the close order named no position** — on a hedging account it **opened a new position instead of closing one**, so the time stop never fired (0/21) and the position blocked `OnTick` all year | time stops **0 → 583**; trades **21 → 1,401**; boundary carry **6 → 0** | **−221.12 → −720.54** (reported **+575.52**) | **`still-losing`** |
| `ExecutionAC` | it was an **Almgren-Chriss execution scheduler**, not a strategy — unconditional BUY, no take-profit, 444/444 stop-losses | made an honest **execution benchmark**: declares `*** THIS IS NOT A TRADING STRATEGY ***` | implementation shortfall **mean −0.0225 bp**, median +0.0322, sd 7.01, 49.6% favourable, **0.62 SE from zero**; schedule adherence **100.00%** | **`not-measured`** — a P&L gate is the wrong instrument for a benchmark |
| `QuoteLadder` | the **harness** stop-fill phantom — a stop filled on the wrong side *paid* gaps (85 of 138 stop exits "won"; phantom gains 248.9% of the net) | phantom removed, TDD; controls (zero-drift GBM, time-reversed series) no longer "profit" | — | **`still-losing`** |

## The DCC signals — the structural levers, measured separately

| Cluster | Verdict | Buy-and-hold (TEST) | Beats it? |
|---|---|---|---|
| C1 demand & site | `still-losing` | +93.08% | No — **all three levers** |
| C2 design & eng | `improved-not-passing` | +594.36% | No |
| C3 supply & proc | `improved-not-passing` | +1212.48% | No |
| C4 build & comm | `still-losing` — **no lever closes the gap** | +318.08% | No — **318.53 pp short** |
| C5 onboard & operate | `improved-not-passing` | +190.62% | No |
| C6 capacity & maint | **`fixed`** / substantive `improved-not-passing` | +183.12% | No — **145 pp short** |
| C7 incident & optim | `improved-not-passing` | +158.96% | No |
| C8 refresh & decomm | `improved-not-passing` | +969.52% | No |

**Two lever findings worth keeping.** On C4 the **hysteresis band is a proven NO-OP** — its positions
are discrete {−1,0,+1}, so no change is ever marginal — and the **per-basket cost is the lever that
matters most, and it makes the headline worse**: the recorded **−0.81% was a flat-5-bps artefact**;
at C4's own cost (**54.14 bps TEST / 124.44 bps DEV**) the same signal is **−37.98%**. On C6 the
structural fix is real and large (**−46.05% → +37.89%**, IR −0.9645 → −0.8234, turnover −34.9%) — and
its long/flat lever is **E7's rule, chosen ON the test window**, so it is in-sample.

## The pattern — measured three times, independently

**The reported profit was the artefact, and fixing the defect removes both.**

| Bot | Reported (the artefact) | Realised (the bot) |
|---|---|---|
| `SessionBreak` | +575.52 at **100% concentration**, 2–10 trades/yr | **−720.54** at 3–6% concentration, ~230 trades/yr |
| `GoldTrend` | boundary carry **+4,551.54** | carry collapses to **+2.40**; net **−959.14** |
| `VolExpansion` | 0 realised winners on 107 trades | 242 realised winners — **and a worse net after cost** |

**And two "fixes" made the bot worse on the measure that counts.** VolExpansion's take-profit
multiplies turnover 85 → 475, so the *unmodified* baseline beats every fixed variant net of cost. C6's
in-sample lever lifts the headline while leaving IR negative. **A structural lever that improves the
raw return while worsening the net or the information ratio is not an improvement** — it took on more
cost or more active risk and was paid less for it. That rule is now written into the brief.

## Defects found in the INSTRUMENT (all fixed here)

Four, and three were mine:

1. **`verdict()` raised on an un-frozen record**, leaving the brief's "if NOTHING separates" branch
   with no derivable verdict. → returns `not-measured`.
2. **The gate could not tell a fix from a no-op.** A re-spec that made C5 *worse* by 0.07 pp derived
   `fixed`, because unmodified C5 already cleared the gate. → `fixed` now requires **beating a recorded
   baseline**; without one it is `passes-gate-unverified`.
3. **The brief's gate lacked "beat the alternative"** — a rule losing to buy-and-hold by 1150 pp passed
   the literal gate.
4. **The grounding guard's `arr` false positive.** The anti-fabrication guard read the arrival-price
   variable `arr` as **ARR (annual recurring revenue)**. Fixed by **renaming the variable to
   `arrival_px`**, NOT by exempting it — a guard that gets relaxed whenever it is inconvenient is not a
   guard. The guard's pattern is broad but **correct**, and was left intact.

## What is launchable

**Still the governance chassis and panels. None of the 14 bots.** A bot whose six-year realised book is
negative, whose best case is "improved but still behind buy-and-hold", or which is honestly *not a
strategy at all*, is listed as nothing at any price.

## Honest gaps — recorded, not papered over

- **7 per-unit reports were never written** (6 DCC + `QuoteLadder`). The **records** (`out/wave_fix2/*.json`,
  14 of 14) and the **tests** exist and carry the substance; the human-readable docs are the gap.
- **G2's baseline was not re-derived** — its grid died `Killed: 9` under host memory pressure. The
  archived unmodified bot's own reports were used instead and **labelled as such**; the archive is the
  pre-F4 state and that is disclosed.
- **No window in this programme is virgin.** Both DEV and TEST were read by earlier waves, and for C6
  and C8 the long/flat lever was chosen *on* the test window. The protocol is a discipline, not a
  clean out-of-sample split.
- **The tester was OOM-killed** on this host until runs were serialized behind `tester_lock.sh`; a
  `NO REPORT` year is a crashed process, never a losing year, and none was read as a result.
