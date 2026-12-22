# FIX2_Apex_VolExpansion — the missing profit exit, re-measured

**Unit:** G3 of WAVE_FIX2 · **Bot:** `Apex_VolExpansion` (GBPJPY H1)
**Owned files:** `mql5/Apex_VolExpansion.mq5`, `src/mql5bots/respec/g3_vol_expansion.py`,
`docs/FIX2_Apex_VolExpansion.md`, `tests/test_fix2_vol_expansion.py`, `out/wave_fix2/G3.json`
**Frozen contracts used, not rebuilt:** `harness/fix_contract.py` (`ReSpec`,
`record_baseline_test`), `harness/feature_separation.py`.
**Reuses:** `src/mql5bots/respec/data/gbpjpy_h1_bars.csv` — 49,713 real GBPJPY H1 bars (the same
history the Strategy Tester ran on), exported by the earlier unit F3.
**Grounding:** every number below came from a command run on this host; the commands are in §8.

---

## 0. Bottom line

1. **The defect is fixed.** The EA shipped **only a stop**, so the only way a position could leave
   the book on strategy logic was a stop-out. The archived realised book is **107 trades, 102
   realised, 0 realised winners, −3,009.06 USD**, and **all 102 realised trades closed by an `sl`
   comment**; the five "winners" are exactly the positions the *tester* force-closed at the window
   boundary. A profit exit — a **take-profit at `InpTakeProfitAtrMult × ATR`**, the mirror of the
   stop — is now in the shipped source and **a realised win is POSSIBLE**.
2. **It is possible and it happens.** On the same history, the shipped exit realises **242 winners
   out of 474 realised trades (win rate 0.511)** — against **0 winners out of 80** on the unmodified
   logic. This is the question the unit was asked, and the answer is yes.
3. **The bot is nevertheless still losing.** The shipped fix takes the TEST window to **188 realised
   trades, 91 winners, realised net −498.04** — and **−4,433.14 after the programme's measured
   22.2 bps cost**. Gate: **0 of 2 years positive** → `ReSpec.verdict() == "still-losing"`.
4. **The reason is turnover, and it is a cost finding, not a tuning gap.** The take-profit closes
   trades far sooner, so the same entry signal fires ~6× more often (85 → 475 trades). The **raw**
   realised book improves strongly (baseline −2,631.67 → −457.14; **3 of 6 years positive**, and
   **+40.90 on DEV**), but the **cost of the extra churn swamps it**: the baseline pays −4,007.78 in
   cost, the fixed book −9,147.78. **On net after cost the UNMODIFIED baseline is the least bad of
   all four variants** (−4,007.78, against −6,734.92 / −9,147.78 / −9,758.98 for the three fixes).
   **A structural lever here improves the raw headline while making the net measure worse** — the
   same trap the wave brief flags in its consolidation check.
5. **The fix is the artifact that shipped.** The interrupted run also implemented a *signal* exit
   (close when the expansion ends); it is **not in the shipped EA** (removed in the repair). It is
   measured here as a **separate lever and rejected** (see §4) — and the verdict is
   **freeze-invariant**: freezing the take-profit alone and freezing take-profit+signal exit both
   derive `still-losing`, so the verdict is not a product of which rule was frozen.
6. **NOT delivered, and not claimed away:** the **close-before-window-boundary flatten**. The
   fleet's static gate permits **exactly one `OrderSend(` call site**, and a `FlattenAll` helper
   needs a second; routing a CLOSE through the entry-only `SendEntry` would be unsound. It cannot be
   added inside that constraint, so it is not added. See §7.

**Measured defect, source at `docs/multi_year_volexpansion/`:**

| | archive (unmodified tester) |
|---|---:|
| trades | 107 |
| realised trades | 102 |
| **realised winners** | **0** |
| realised net | **−3,009.06 USD** |
| reported net (boundary carry included) | +72.79 USD |
| realised exit reasons | `sl` × 102 |

---

## 1. What was changed, and where

`mql5/Apex_VolExpansion.mq5` — the **entry signal and the stop distance are untouched**:

| element | source |
|---|---|
| the input | `input double InpTakeProfitAtrMult = 1.5;` (default = the stop multiple `InpAtrMult`) |
| its bound | `OnInit()` rejects `InpTakeProfitAtrMult` outside `[TP_MULT_MIN, TP_MULT_MAX] = [0.05, 20.0]` |
| the distance | `double takeDistance = InpTakeProfitAtrMult * currentAtr;` with a `takeDistance <= 0` guard |
| long | `double tp = close + takeDistance;` → `SendEntry(ORDER_TYPE_BUY, lots, ask, sl, tp)` |
| short | `double tp = close - takeDistance;` → `SendEntry(ORDER_TYPE_SELL, lots, bid, sl, tp)` |
| the wire | `SendEntry(..., const double takePrice)` → `req.tp = takePrice;` |

The take-profit is the **mirror of the stop on the profit side, at the same declared ATR multiple**.
That is a **structural symmetry, not a fitted threshold**: the EA already declares how far a trade
is *wrong*; the fix declares the same distance as *right enough to bank*. No parameter was searched.

**Reachability.** `InpTakeProfitAtrMult` → `takeDistance` → `tp` → `SendEntry(..., takePrice)` →
`req.tp`. One path, one call site, bounded in `OnInit`, guarded against a zero distance, and reached
on both the BUY and the SELL branch. `tests/test_fix2_vol_expansion.py` asserts the whole chain
against the source text, so it cannot rot.

**Compile (mandatory):**

```
bash ~/knowledge/mt5-install/compile_mql5.sh mql5/Apex_VolExpansion.mq5
   Result: 0 errors, 0 warnings, 1027 ms elapsed, cpu='X64 Regular'
 ok  compiled: 0 errors, 0 warnings -> Apex_VolExpansion.ex5 ( 24K)
```

The fleet's static gates also pass: `tests/test_vol_expansion_ea.py` is **30 passed**, including
`test_ea_routes_every_order_send_through_sendentry` (exactly one `OrderSend(` call site) and
`harness/mq5_lint.lint_mq5 == []`.

---

## 2. Measurement path — a PORT, not a Strategy Tester run

**This is a faithful Python port of the fixed EA's signal-and-exit structure over the real GBPJPY H1
bars the tester itself ran on.** It is **not** a Strategy Tester run and is never presented as one.
The MT5 tester was not driven for this unit; the brief admits a port over the real history as a
measurement provided it is labelled as such — this is that label.

The port models the exit fills honestly, so it cannot manufacture unit G6's stop-fill phantom:

* a stop that **gaps** fills at the bar's **OPEN** on the wrong side — never at the stop price;
* a take-profit is a **limit** order and fills **at** the take-profit;
* when both levels sit inside one bar the **stop** is taken (the unfavourable assumption).

**Scope.** The port models the **signal and the exit structure at a fixed lot size**. It does **not**
model the EA's risk gate, its margin cap, or the tester's tick-level fill sequence, so its trade
counts and absolute P&L are a port's, not the tester's (85 trades here vs the tester's 107).

### 2a. The port is trusted only because it REPRODUCES the defect

| | trades | realised | carried | **realised winners** | realised net | exit reasons |
|---|---:|---:|---:|---:|---:|---|
| archive (tester) | 107 | 102 | 5 | **0** | −3,009.06 | `sl` × 102 |
| **port, profit exit DISABLED** | 85 | 80 | 5 | **0** | −2,631.67 | `sl` × 80 |

The defect signature — **zero realised winners, every realised exit a stop** — is reproduced. A port
that found a winner on the unmodified logic would be measuring itself, and would be discarded.

### 2b. Documented assumptions, both MEASURED rather than assumed

* **Lot size 0.06** — the modal size in the archived grid (78 of 107 trades; 0.07 is second at 25).
* **JPY→USD divisor 118.3416** — measured by reconciling the archive's own realised P&L with the
  modelled JPY move (`sum(JPY move) / sum(reported realised net) = −356,097.0 / −3,009.06`). The
  earlier provisional 150.0 was a guess and is replaced by this measured value.

Both are **scale** assumptions, and the verdict is **scale-invariant**: P&L and cost are *both*
linear in the lot size and in `1/divisor`, so the sign of net-after-cost — the gate's binding term —
cannot be changed by either.

---

## 3. The realised book, baseline vs the shipped fix

Windows: **DEV 2019-2022** (design) · **TEST 2023-2024** (read once) · all = 2019-2024.
"realised" excludes positions carried to the window boundary. Cost = the programme's measured
**22.2 bps** round trip on traded notional.

| book | trades | realised | **winners** | win rate | realised net | cost | **net after cost** | +years |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| BASELINE all | 85 | 80 | **0** | 0.000 | −2,631.67 | — | — | 0/6 |
| **FIXED all** | 475 | 474 | **242** | **0.511** | −457.14 | −8,690.64 | −9,147.78 | 3/6 |
| BASELINE DEV | 65 | 62 | **0** | 0.000 | −2,094.58 | — | — | 0/4 |
| **FIXED DEV** | 287 | 286 | **151** | **0.528** | **+40.90** | −4,755.53 | −4,714.63 | 3/4 |
| BASELINE TEST | 20 | 18 | **0** | 0.000 | −537.09 | — | — | 0/2 |
| **FIXED TEST** | 188 | 188 | **91** | **0.484** | −498.04 | −3,935.11 | **−4,433.14** | **0/2** |

**Reading it honestly.** The fix does exactly what it was designed to do: a realised win is now not
merely possible but common (242 of 474). It also improves the **raw** realised book a lot — DEV goes
from −2,094.58 to **+40.90**, and 3 of 6 years turn positive. But the **TEST window stays negative in
both measured years**, and once the programme's own cost is charged the book is far worse than the
baseline's, because the take-profit multiplies turnover by ~6×. The defect is gone; the edge is not
there.

**Gate (TEST):** need ≥ 1 of 2 years positive, concentration < 1.0, net-after-cost > 0.
`positive_years = 0/2` → **`gate_passed = False`** → **`ReSpec.verdict() = "still-losing"`**.

`record_baseline_test` was called with the **unmodified bot's realised net on the same TEST window
(−537.09)** — required, and present in the record.

---

## 4. Which exit did what — every lever measured SEPARATELY

Same entry signal, same stop, same window (2019-2024); only the exit differs.

| variant | trades | realised | **winners** | win rate | realised net | net after cost | +years | TEST net after cost |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| stop only (baseline) | 85 | 80 | **0** | 0.000 | −2,631.67 | **−4,007.78** | 0/6 | **−904.82** |
| **take-profit (SHIPPED)** | 475 | 474 | **242** | **0.511** | −457.14 | −9,147.78 | **3/6** | −4,433.14 |
| signal exit (rejected) | 352 | 351 | 158 | 0.450 | **−346.63** | −6,734.92 | 2/6 | −2,706.98 |
| both (rejected) | 495 | 494 | 235 | 0.476 | −704.05 | −9,758.98 | 0/6 | −4,384.02 |

**Read honestly, the four variants do not rank the same way on every measure — and the ranking
reverses exactly where it matters.**

* On the **raw realised net** — the measure that ignores what the trading costs — the fixes win:
  signal exit alone **−346.63**, shipped take-profit **−457.14**, both **−704.05**, baseline last at
  **−2,631.67**. This is the improvement the fix was for.
* On **positive years**, the shipped take-profit leads (**3/6**; signal exit 2/6; baseline and the
  combination 0/6).
* On the **net after cost** — the only measure that charges for the turnover the fix creates — **the
  ordering inverts and the UNMODIFIED baseline is the least bad of all four (−4,007.78)**. Every fix
  is worse: signal exit −6,734.92, shipped take-profit −9,147.78, both −9,758.98. The same inversion
  holds on TEST (−904.82 for the baseline, against −2,706.98 / −4,433.14 / −4,384.02).
* **Combining the take-profit with the signal exit is the worst of the four on every cost-adjusted
  measure** — which is why the signal exit is not shipped, and it is reported here rather than
  quietly dropped.
* **Freeze-invariance.** The interrupted run's freeze (take-profit **and** signal exit) derives the
  **same** `still-losing` verdict as the shipped freeze. The record carries both.

**The honest consequence:** the fix makes the bot's *book* better and its *P&L after cost* worse. It
removed a reason the bot could not win; it did not supply an edge, and the extra turnover the exit
creates costs more than the wins it banks.

---

## 5. Why the raw book improves while the net gets worse

The take-profit cuts winners at ~1.5×ATR but does not lengthen the losers' life much, so trades
resolve faster and the "one position at a time" rule lets the same signal re-fire repeatedly:
**85 → 475 trades**. Cost scales with turnover, not with the headline:

| | trades | cost (22.2 bps) |
|---|---:|---:|
| baseline | 85 | −4,007.78 |
| **shipped fix** | **475** | **−9,147.78** |

This is the wave brief's consolidation trap in an FX instance: **a structural lever that improves the
raw return while worsening the net/risk-adjusted measure is not an improvement.** Any downstream
summary must quote the **fixed book's −9,147.78, not its −457.14.**

---

## 6. Disclosure (required)

**No window in this programme is virgin.** Both DEV (2019-2022) and TEST (2023-2024) have been read
by earlier waves — the F3 unit designed its re-spec on DEV and evaluated TEST, and the archived
tester grid itself spans 2019-2024. The take-profit multiple is **1.5, the EA's own declared STOP
multiple**, not a value chosen on either window, but that does not make the split clean. The
protocol is a **discipline** — freeze the rule before reading the test window — it is **not** a claim
of uncontaminated out-of-sample data. The **unmodified bot's result on the same TEST window is
recorded as the baseline** (−537.09), so nothing here rests on comparing across different data.

---

## 7. What is NOT delivered

**The close-before-window-boundary flatten.** The interrupted run added a boundary-flatten call and a
gate-revert exit, then deleted the block defining `FlattenAll`/`GateReverted`/`InpExitOnGateRevert`
while leaving the call sites, so the EA did not compile (7 errors). It was repaired by removing the
orphaned calls, not by restoring the helper, because the fleet's static gate permits **exactly one
`OrderSend(` call site** (`test_ea_routes_every_order_send_through_sendentry`) and `FlattenAll`
needs a second; routing a CLOSE through `SendEntry` is unsound, since `SendEntry` is an ENTRY helper
that mandates a stop. **It cannot be added inside that constraint, and so it is not added.** It is
recorded in the source (`OnDeinit`) and here, not claimed away.

The consequence is bounded and visible: a position open at a window boundary is still **carried** and
excluded from the realised book (5 carried on 2019-2024, 2 on TEST). This is exactly the boundary
behaviour the original defect was measured on, so the baseline and the fix are compared on the same
footing.

---

## 8. Commands behind every number

```bash
# the defect, re-derived from the six archived reports
python3 -c "import sys; sys.path[:0]=['src','.']; from mql5bots.respec import vol_expansion as ve;
ts=ve.load_all_trades(); r=[t for t in ts if t.realised];
print(len(ts), len(r), sum(1 for t in r if t.pnl>0), round(sum(t.pnl for t in r),2))"
#  -> 107 102 0 -3009.06

# the measured divisor
python3 -c "import sys; sys.path[:0]=['src','.']; from mql5bots.respec import vol_expansion as ve;
ts=[t for t in ve.load_all_trades() if t.realised];
print(sum((1 if t.side=='buy' else -1)*(t.exit_price-t.entry_price)*t.lots*1e5 for t in ts)
      / sum(t.pnl for t in ts))"
#  -> 118.3416

# the whole G3 protocol: calibration, freeze, measurement, verdict, and out/wave_fix2/G3.json
python3 -c "import sys; sys.path[:0]=['src','.']; from mql5bots.respec import g3_vol_expansion as g;
raise SystemExit(g.main())"

# the EA must compile: 0 errors (the log is the signal; exit code is 1 even on success)
bash ~/knowledge/mt5-install/compile_mql5.sh mql5/Apex_VolExpansion.mq5

# the fleet's static gates
python3 -m pytest tests/test_vol_expansion_ea.py -ra
python3 -m pytest tests/test_fix2_vol_expansion.py -ra
```

---

## 9. Verdict

| question | answer |
|---|---|
| was the defect fixed? | **YES** — a realised win is POSSIBLE, and happens 242 times in 474 (was 0 in 80) |
| does the fixed bot clear the gate on TEST? | **NO** — 0 of 2 years positive; net after cost −4,433.14 |
| `ReSpec.verdict()` | **`still-losing`** (freeze-invariant) |
| launchable? | **NO — WITHHELD.** A real defect fix removed a reason the bot could not win; it did not supply an edge, and the fix's extra turnover costs more than the wins it books. |
| boundary flatten delivered? | **NO** — cannot be done within the one-`OrderSend` constraint (§7), recorded not claimed |
