# FIX3_Apex_VolExpansion — the TURNOVER defect, re-measured net of cost

**Unit:** K2 of WAVE_FIX3 · **Bot:** `Apex_VolExpansion` (GBPJPY H1)
**Owned files:** `mql5/Apex_VolExpansion.mq5`, `src/mql5bots/respec/k2_vol_expansion.py`,
`docs/FIX3_Apex_VolExpansion.md`, `tests/test_fix3_vol_expansion.py`, `out/wave_fix3/K2.json`
**Frozen contracts used, not rebuilt:** `harness/fix_contract.py` (`ReSpec`, `record_baseline_test`).
**Reuses:** G3's port (`src/mql5bots/respec/g3_vol_expansion.py`) and
`src/mql5bots/respec/data/gbpjpy_h1_bars.csv` — 49,713 real GBPJPY H1 bars (the same history the
Strategy Tester ran on).
**Grounding:** every number below came from a command run on this host; the commands are in §9.

---

## 0. Bottom line

1. **The defect under investigation is TURNOVER, and it is real.** G3's take-profit (1R) removed the
   "no profit exit" defect — a realised win became possible (0 → 242) — but it closes trades fast,
   so the same signal re-fires: **round trips 85 → 475 (×5.59)**. At the programme's measured
   **22.2 bps** cost the extra churn swamps the wins, and the **unmodified baseline is the
   least-bad variant net of cost**.
2. **Two exits were pre-registered and measured SEPARATELY, each net of cost** — a **wider
   take-profit at 2R (3.0 × ATR)** and a **signal-based exit** (close when the expansion ends).
   **Neither beats the unmodified baseline net of cost.** The verdict is **`still-losing`**.
3. **K2-A (wider 2R take-profit) is the raw-vs-net trap the brief names, in its purest form.** It
   lifts the **raw** realised net from −2,631.67 to **+1,521.04** and turns **5 of 6 years
   positive** — a striking headline — yet it is **worse NET OF COST (−5,160.33 vs −4,007.78)** and
   **worse on the information ratio (−1.905 vs −1.144)**. A lever that improves the raw return while
   worsening the net *and* the IR is **not an improvement**, and it is not shipped.
4. **K2-B (signal exit) confirms G3's rejection, exactly.** Measured alone it reproduces G3's own
   recorded numbers to the cent (all-book net after cost **−6,734.92**, TEST **−2,706.98**), worse
   than the baseline on both the net and the IR. G3's rejection is **verified, not assumed**.
5. **The mechanism is an ENTRY problem, not an exit problem.** The gate *oscillates* around its own
   threshold (ATR crosses back below, then above), so **any** exit that closes a trade frees the
   signal to re-fire inside the *same* expansion. No exit removes the churn — a diagnostic
   entry-guard (one trade per expansion) is what actually cuts it (§5), and it is reported, not
   shipped, because it was designed after the TEST window was read.
6. **Nothing is shipped.** G3's take-profit survives at its declared 1R default; there is no signal
   exit in the code and no wider default. The finding is recorded in the EA source and in
   `out/wave_fix3/K2.json`. **DO NOT REVERT** G3's fix — this unit widens *and rejects*, it does not
   remove.

---

## 1. The measured lead, re-derived

| | baseline (unmodified) | G3 take-profit 1R |
|---|---:|---:|
| round trips | 85 | **475** (×5.59) |
| realised winners | **0** | 242 |
| raw realised net | −2,631.67 | −457.14 |
| cost @ 22.2 bps | −1,376.11 | −8,690.64 |
| **net after cost** | **−4,007.78** | **−9,147.78** |
| information ratio | −1.144 | −2.380 |

The take-profit multiplies turnover ×5.59 and the cost line multiplies with it. On the only measure
that charges for the churn the fix creates, the unmodified bot wins. **That is the defect.**

---

## 2. The two pre-registered variants — measured SEPARATELY, never bundled

Frozen **before** the test window was read (the `ReSpec` contract refuses a test result for an
unfrozen rule):

* **K2-A — a WIDER take-profit at `3.0 × ATR` = 2 × the stop distance (a 2R target).** The stop
  declares 1.5 × ATR of "wrong"; G3's 1R take-profit banks at *exactly* the distance the stop
  tolerates — a target inside the 22.2 bps cost band, which forces the signal to re-fire. A 2R
  target is the standard structural minimum for a cost-bearing expansion strategy. It touches
  neither the entry signal nor the stop distance, and the shipped EA already exposes
  `InpTakeProfitAtrMult` (bounded `[0.05, 20.0]`), so it needs no new mechanism. **The multiple is
  fixed at 2R by that structural rule — it is NOT a value picked from the width curve.**
* **K2-B — a SIGNAL-BASED exit:** close when the volatility expansion ends (ATR ≤ the EA's own gate
  threshold). **No take-profit**, exactly as G3 measured and rejected it, so the rejection is
  verified or refuted on the same footing.

Same entry signal, same stop, same window (2019-2024), same measured cost; **only the exit differs.**

---

## 3. The variant table — every number NET OF THE BASKET'S OWN MEASURED COST (22.2 bps)

| variant | trades | ×turn | winners | win rate | raw net | cost | **net after cost** | IR | +yrs |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **baseline (unmodified, stop only)** | 85 | 1.00 | **0** | 0.000 | −2,631.67 | −1,376.11 | **−4,007.78** | **−1.144** | 0/6 |
| g3_tp_1.5R (G3 SHIPPED — context) | 475 | 5.59 | 242 | 0.511 | −457.14 | −8,690.64 | −9,147.78 | −2.380 | 3/6 |
| **K2-A wider_tp_2R** | 366 | 4.31 | 138 | 0.378 | **+1,521.04** | −6,681.37 | **−5,160.33** | **−1.905** | **5/6** |
| **K2-B signal_exit** | 352 | 4.14 | 158 | 0.450 | −346.63 | −6,388.29 | **−6,734.92** | **−3.941** | 2/6 |

TEST window (2023-2024), net after cost:

| variant | TEST winners | TEST raw net | TEST cost | **TEST net after cost** | TEST IR |
|---|---:|---:|---:|---:|---:|
| baseline | 0 | −537.09 | −367.73 | **−904.82** | −2.279 |
| g3_tp_1.5R | 91 | −498.04 | −3,935.11 | −4,433.14 | −4.452 |
| **K2-A wider_tp_2R** | 52 | **+549.75** | −2,979.85 | **−2,430.10** | −3.214 |
| **K2-B signal_exit** | 60 | −7.58 | −2,699.40 | **−2,706.98** | −9.604 |

**The comparison against the recorded baseline (the alternative), net of cost:**

| variant | net after cost | gap to baseline | beats baseline? | ×turnover |
|---|---:|---:|---|---:|
| **K2-A wider_tp_2R** | −5,160.33 | **−1,152.55** | **No** | 4.31 |
| **K2-B signal_exit** | −6,734.92 | **−2,727.14** | **No** | 4.14 |

**The best variant net of cost is the UNMODIFIED baseline.** `any_k2_variant_beats_baseline_net_of_cost
= False`.

---

## 4. Reading each variant honestly

**K2-A is the trap, measured.** On the **raw** book the wider take-profit looks like a triumph: the
realised net goes **positive (+1,521.04)** and **5 of 6 years** turn positive — better than the
baseline and better than G3's shipped exit on those measures. But the exit still closes trades ~4.3×
as often as the baseline, so cost scales with turnover, and once the programme's own **22.2 bps** is
charged the book is **−5,160.33 — worse than doing nothing (−4,007.78)** — and the **information
ratio is worse too (−1.905 vs −1.144)**. This is the wave brief's consolidation rule in an FX
instance: *a structural lever that improves the raw return while worsening the net or the IR is not
an improvement.* **K2-A is not shipped.** On TEST it is the same shape — a positive raw book
(+549.75, 2/2 years) that is **−2,430.10 net of cost**.

**K2-B refutes nothing and confirms everything.** The signal exit measured alone lands on **exactly**
G3's recorded numbers (all-book **−6,734.92**, TEST **−2,706.98**), worse than the baseline on both
the net and the IR (the IR is the worst of all four variants, **−3.941**). **G3's rejection is
verified on the same footing, not assumed.** The signal exit re-fires even more than the take-profit
because the gate oscillates: closing when the expansion ends is followed by a re-entry when it
restarts, so it cannot deliver the low turnover the baseline enjoys.

**A precision on the premise being verified.** The manifest describes the signal exit as G3's
"worst of four" cost-adjusted variant. G3's own record shows that is **not quite right on the net**:
on net after cost the signal exit (**−6,734.92**) was *better* than the shipped take-profit
(−9,147.78) and the take-profit+signal combination (−9,758.98) — the combination was the worst. What
G3 actually rejected was the signal exit **as worse than doing nothing**, and **that is exactly what
K2 confirms** (baseline −4,007.78). On the **information ratio** the signal exit *is* the worst of
the four (−3.941). So: the rejection stands, the stated reason is corrected.

**Neither exit fixes the turnover defect.** Both keep the bot above ~4× the baseline's round trips,
and both are worse than the baseline once the churn is priced.

---

## 5. Why no EXIT fixes it — the mechanism, measured

The churn is not caused by the exit *choice*; it is caused by the **entry re-firing inside an ongoing
expansion**. The gate compares ATR against `1.5 × median(ATR)`; that statistic **oscillates** around
its own threshold (crosses below, then above), so the moment any exit closes a trade the signal is
free to fire again in the *same* episode. An exit can only change *when* the re-fire happens, not
whether it happens.

**Diagnostic 1 — the width curve.** Widening the target does reduce turnover, but only slowly, and
**not monotonically**:

| target | trades | net after cost | IR | concentration |
|---|---:|---:|---:|---:|
| 0.7R (1.0×ATR) | 580 | −11,154.96 | −2.890 | 0.011 |
| 1.0R (1.5×ATR) | 475 | −9,147.78 | −2.380 | 0.015 |
| 1.3R (2.0×ATR) | 417 | −7,633.51 | −2.680 | 0.020 |
| **2.0R (3.0×ATR) — pre-registered** | 366 | −5,160.33 | −1.905 | 0.020 |
| 3.0R (4.5×ATR) | 335 | −5,200.05 | −1.918 | 0.031 |
| 4.0R (6.0×ATR) | 308 | −3,759.04 | −1.025 | 0.038 |
| 5.3R (8.0×ATR) | 266 | −3,435.42 | −1.204 | 0.058 |
| 8.0R (12.0×ATR) | 214 | −1,416.96 | −0.316 | 0.092 |

**This is a DIAGNOSTIC and it is reported in full, including the parts that flatter a story I did
not ship.** The curve is **non-monotone** (2R is *worse* than the baseline; 3R is worse again; 8R is
the best), so there is **no structural reason to pick one width over another** — picking the best of
these eight points on the same window the bot is evaluated on is *exactly* the defect the programme
exists to prevent (**no parameter search**). The far tail is not even stable: as the target → ∞ a
take-profit that is never reached *is* the stop-only bot, so the curve must return to the baseline
(−4,007.78), which makes the 8R point a **transient spike, not a structural improvement**. The
pre-registered 2R is **provably not** the curve's best point — asserted in the tests — which is the
point: the honest, pre-registered, structurally-motivated widening **fails**, and only a *searched*
widening appears to help.

**Diagnostic 2 — an ENTRY guard (one trade per expansion).** If the exits cannot fix it, the lever
must be the entry. A diagnostic that refuses a new entry until the gate has gone quiet and a *new*
expansion begins (structural — one trade per episode — not a fitted parameter):

| diagnostic | trades | winners | net after cost | IR | +yrs |
|---|---:|---:|---:|---:|---:|
| episodic + no TP | 74 | 0 | −3,233.26 | −1.013 | 0/6 |
| episodic + TP 1.5R | 248 | 133 | −4,298.58 | −3.360 | 3/6 |
| episodic + TP 2R | 243 | 93 | −3,335.97 | −1.858 | 5/6 |

This is the lever that moves the right way: the entry guard cuts round trips (85 → 74 without a
take-profit; 366 → 243 with 2R) and improves the **net** *and* the **IR** over the baseline
(`episodic + no TP`: −3,233.26 and −1.013 vs −4,007.78 and −1.144) — the opposite of K2-A's trap. But
it still books **0 of 6 positive years** without a profit exit, it is **post-hoc** (designed after the
TEST window had been read for the two mandated exit variants, so it is **not admissible as a
pre-registered fix**), and it is **not shipped**. It is recorded because it is the honest answer to
*why* the exits cannot fix a turnover defect: **the fix belongs on the entry side, and a future unit
should pre-register it.**

---

## 6. The alternative, and the gap

* **The recorded alternative — the unmodified bot on the same TEST window:** realised net **−537.09**
  (recorded via `ReSpec.record_baseline_test`). Both K2 variants are worse than it net of cost.
* **The market alternative — GBPJPY buy-and-hold** over the same history: **+41.13%** (2019-2024),
  **+24.34%** (2023-2024), from the real bars. The bot's book is negative in USD at a fixed lot size;
  it does not beat holding the instrument on any comparable basis. (The two are not in the same unit
  — a fixed-lot P&L versus a percentage — so this is context, not a like-for-like gate.)

**Return, IR and the gap are reported together, as the brief requires:**

| | raw net | net after cost | IR | gap to baseline (net) |
|---|---:|---:|---:|---:|
| baseline | −2,631.67 | −4,007.78 | −1.144 | — |
| K2-A | **+1,521.04** | −5,160.33 | −1.905 | **−1,152.55** |
| K2-B | −346.63 | −6,734.92 | −3.941 | **−2,727.14** |

---

## 7. What was changed in the EA — and what was NOT

`mql5/Apex_VolExpansion.mq5` gains a **K2 FINDING** block in its header recording this measurement.
**No logic changed and no default changed:**

* G3's take-profit **survives at its declared 1R default** (`InpTakeProfitAtrMult = 1.5` == `InpAtrMult`)
  — **not reverted**;
* **no signal exit** is in the code (no call site, no input);
* **no wider default** is shipped — the pre-registered wider target **failed the net-of-cost test**,
  so shipping it would be the exact raw-vs-net trap the brief forbids;
* exactly **one `OrderSend(`** call site remains (the fleet's static gate).

**Compile (mandatory):**

```
bash ~/knowledge/mt5-install/compile_mql5.sh mql5/Apex_VolExpansion.mq5
   Result: 0 errors, 0 warnings, 1093 ms elapsed, cpu='X64 Regular'
 ok  compiled: 0 errors, 0 warnings -> Apex_VolExpansion.ex5 ( 24K)
```

The fleet's static gates pass: `tests/test_vol_expansion_ea.py` (30 passed),
`tests/test_fix2_vol_expansion.py` (all passed), and `harness/mq5_lint.lint_mq5 == []`.

---

## 8. Disclosure (required)

**No window in this programme is virgin.** Both DEV (2019-2022) and TEST (2023-2024) have been read
by earlier waves; the archived tester grid itself spans 2019-2024. The wider take-profit multiple
(**2R**) is a **structural rule** (twice the EA's own declared stop multiple), not a value fitted to
a window — but that does not make the split clean. The protocol is a **discipline** — freeze the rule
before reading the test window — it is **not** a claim of uncontaminated out-of-sample data. The
**unmodified bot's result on the same TEST window is recorded as the baseline** (−537.09), so nothing
here rests on comparing across different data. The width curve and the entry-guard diagnostic are
explicitly **post-hoc** and are labelled as such in the record.

**Cost basis.** The 22.2 bps round trip is the programme's **measured** mean (as G3 applied it, and
consistent with the fleet's `COST_BPS_PER_SIDE = 22.2` / `MEASURED_COST_BPS = 22.185`) — **not** the
flat 5 bps. It is charged on traded notional via G3's `cost_usd`, one charge per realised round trip.

**Measurement path.** A faithful Python port (reused from G3) of the EA's signal-and-exit structure
over the real GBPJPY H1 bars the tester ran on. It is **not** a Strategy Tester run and is never
presented as one. The port is trusted because it **reproduces the archived defect** (0 realised
winners on the unmodified logic — asserted in the tests).

---

## 9. Commands behind every number

```bash
cd ~/knowledge/mql5-bots

# the whole K2 protocol: freeze the two variants, measure each net of cost, record the baseline,
# write out/wave_fix3/K2.json
PYTHONPATH=".:src" /usr/bin/python3 -m mql5bots.respec.k2_vol_expansion

# the EA must compile: 0 errors (the log is the signal; exit code is 1 even on success)
bash ~/knowledge/mt5-install/compile_mql5.sh mql5/Apex_VolExpansion.mq5

# the K2 tests (24)
/usr/bin/python3 -m pytest tests/test_fix3_vol_expansion.py -ra

# the fleet's static gates and the whole FX suite
/usr/bin/python3 -m pytest tests/test_vol_expansion_ea.py tests/test_fix2_vol_expansion.py -q
/usr/bin/python3 -m pytest tests/ -q
```

---

## 10. Verdict

| question | answer |
|---|---|
| is the turnover defect real? | **YES** — the 1R take-profit multiplies round trips 85 → 475 (×5.59) |
| does a WIDER take-profit (2R) fix it? | **NO** — raw net improves to **+1,521** (5/6 years) but net after cost is **−5,160** (worse than −4,007.78) and the IR is **−1.905** (worse than −1.144). The raw-vs-net trap |
| does a SIGNAL exit fix it? | **NO** — net after cost **−6,734.92**, IR **−3.941**; G3's rejection **CONFIRMED** (reproduced to the cent) |
| does anything beat the baseline net of cost? | **NO** — the unmodified baseline is the least-bad of all variants |
| `ReSpec.verdict()` | **`still-losing`** |
| launchable? | **NO — WITHHELD.** No exit removes the churn; the mechanism is an entry-side re-fire, and the one lever that helps (an entry guard) is post-hoc and not shippable under the protocol |
| boundary flatten delivered? | **NO** — unchanged from G3: it cannot be done within the one-`OrderSend` constraint |
