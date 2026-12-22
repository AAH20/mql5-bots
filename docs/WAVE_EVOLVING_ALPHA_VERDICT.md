# WAVE_EVOLVING_ALPHA — does ANY adaptive parameter design beat the frozen vector?

**Rungs:** R65 · R66 · **Records:** `out/wave_params/R65_walk_forward_policies.json`,
`out/wave_params/R66_walk_forward_ensemble.json` ·
**Tools:** `tools/walk_forward_policies.py`, `tools/walk_forward_ensemble.py` ·
**Tests:** `tests/test_walk_forward_policies.py`, `tests/test_walk_forward_ensemble.py` ·
**Run:** 2026-12-20

*"Evolving alpha" means the parameters move* (`tools/walk_forward.py`). R25 tested that once: one
adaptive policy against one frozen vector. Its verdict was negative — re-selection did not add
value. **One design losing is not the idea losing.** This rung declares five more adaptive designs
in advance, re-uses R25's grid, cost, window and value-added rule unchanged, and reports all of
them — including any that lose.

---

## 1. What was already measured (R25), and a drift this rung found

R25's stored record (`out/wave_params/R25_walk_forward.json`, written 2026-10-23 04:11) reports, on
2002–2026 out-of-sample: ADAPTIVE Sharpe **0.68** vs STATIC **0.65**, Calmar 0.32 vs 0.67, max
drawdown 10.63% vs 5.65% → **re-selection does NOT add value; the frozen vector is correct**.

**The stored R25 numbers are not reproduced by the current tool chain.** `tools/entry_controls.py`
was modified at 06:34 the same day, after R25 was written at 04:11. Re-running
`tools/walk_forward.py` today gives static total return **151.2%** (stored 153.4%), max drawdown
**5.48%** (stored 5.65%), Sharpe **0.65** (unchanged to 3 dp); adaptive **130.7%** (stored 132.9%),
drawdown **10.62%**. The drift is small and the verdict is unchanged.

R65 records the drift as a **refusal to claim reproduction** (`reproduction.match = false`, 12
mismatched fields listed with both values) instead of rewriting R25. R25's record is not edited.
R65's baseline is therefore the CURRENT tool's static policy, and its `tr_b3_w3` policy reproduces
that tool's adaptive policy (the two rows agree with the live `tools/walk_forward.py` output).

---

## 2. The five designs, declared before the run

Same 18-cell grid (`open_hour {6,8} × atr_mult {2,5,15} × hold_bars {48,120,480}`), same 3 pairs
(EURUSD, GBPUSD, USDCHF from R20's book), same 0.178 bps round-trip cost, same OOS window
(2002–2026, blocks chosen on trailing years only), same value-added rule as R25:

> **adds value** = Sharpe ≥ static Sharpe + 0.10 **AND** Calmar ≥ 0.95 × static Calmar.

| policy | what changes vs R25's adaptive |
|---|---|
| `static` | frozen vector: best cell on 1999–2001 held to 2026 (the baseline) |
| `tr_b3_w3` | R25's adaptive policy exactly (reproduction) |
| `tr_b1_w3` | re-select **yearly** (block 1) instead of every 3 years — is the cadence the problem? |
| `sharpe_b3_w3` | select the cell by trailing annual **Sharpe** instead of cumulative return |
| `calmar_b3_w3` | select the cell by trailing **Calmar** (geometric CAGR / max drawdown) |
| `hysteresis10_b3_w3` | total-return selection, but switch only when the challenger beats the incumbent's trailing value by **≥ 10% relative** (an anti-churn margin) |
| `top3_b3_w3` | hold the **equal-weighted top-3 cells** instead of the single best (an ensemble) |

Trial accounting: **5 new adaptive designs** (plus 2 reproduction rows that are not new trials) on
the same 18-cell grid, 3 instruments.

---

## 3. The result

Book stats, 25 out-of-sample years (2002–2026):

| policy | Sharpe | total % | CAGR % | vol % | max DD % | Calmar | ΔSharpe | Calmar ratio | adds value? |
|---|---:|---:|---:|---:|---:|---:|---:|---:|:--:|
| `static` | 0.6483 | 151.20 | 3.753 | 6.04 | 5.48 | 0.6855 | — | — | — |
| `tr_b3_w3` (R25 adaptive) | 0.6823 | 130.71 | 3.401 | 5.17 | 10.62 | 0.3201 | +0.0340 | 0.47 | no |
| `tr_b1_w3` | 0.7222 | 159.35 | 3.886 | 5.58 | 7.03 | 0.5528 | +0.0740 | 0.81 | no |
| `sharpe_b3_w3` | 0.6543 | 131.86 | 3.421 | 5.44 | 6.06 | 0.5642 | +0.0060 | 0.82 | no |
| `calmar_b3_w3` | 0.6054 | 100.22 | 2.816 | 4.83 | 6.26 | 0.4501 | −0.0428 | 0.66 | no |
| `hysteresis10_b3_w3` | 0.6632 | 147.59 | 3.693 | 5.80 | 10.62 | 0.3476 | +0.0149 | 0.51 | no |
| `top3_b3_w3` | 0.9392 | 153.18 | 3.786 | 4.11 | 5.97 | 0.6342 | +0.2910 | 0.93 | no |

**Verdict: 0 of 5 new declared adaptive designs add value against the frozen vector.** The
best new design by Sharpe, `top3_b3_w3`, misses the untouched rule on Calmar retention (0.93 of
static, needs 0.95) — it fails by 2.5 percentage points of retention, and its Sharpe gain comes
from lower volatility (4.11% vs 6.04%), not from a higher mean: the paired annual book difference
is −0.05 pp per year (SE 0.73 pp, t −0.07).

| policy | paired annual difference vs static | SE | t |
|---|---:|---:|---:|
| `tr_b1_w3` | +0.11 pp | 0.95 pp | +0.12 |
| `sharpe_b3_w3` | −0.36 pp | 0.79 pp | −0.45 |
| `calmar_b3_w3` | −0.99 pp | 1.07 pp | −0.92 |
| `hysteresis10_b3_w3` | −0.07 pp | 0.85 pp | −0.08 |
| `top3_b3_w3` | −0.05 pp | 0.73 pp | −0.07 |

Reading the five, one by one:

- **`tr_b1_w3` (yearly re-selection)** is the only design that improves both Sharpe (+0.074) and
  total return (+8.2 pp over 25 years) over static, and it stays inside the 0.10 Sharpe threshold —
  but it also deepens the max drawdown from 5.48% to 7.03% (Calmar 0.55 vs 0.69), so it fails the
  rule. A faster cadence does not rescue the idea.
- **`sharpe_b3_w3`** and **`calmar_b3_w3`** lose: selecting on a risk-adjusted trailing measure
  changes almost nothing (Sharpe) or makes it worse (Calmar). They are not value-add designs.
- **`hysteresis10_b3_w3`** leaves the drawdown at the R25-adaptive level (10.62%) — a 10% relative
  margin is not enough to stop the churn, since the window-to-window winner changes anyway.
- **`top3_b3_w3`** (equal-weight top-3) is the strongest reading in the table and the one worth
  naming: Sharpe 0.94 vs 0.65, total return 153.2% vs 151.2%, drawdown 5.97% vs 5.48%. It still
  fails the declared rule because Calmar retention is 0.925 (< 0.95). **It is a near miss, not a
  pass, and it is not promoted.**

---

## 4. What the rung says

On this grid, this cost, this window and this book, parameter evolution still does not add value:
the frozen vector chosen on 1999–2001 remains the only policy that clears the declared rule. Five
more designs were tried; none is adopted. That is the same direction R25 measured, now measured
across six adaptive designs rather than one.

## 5. What this does NOT claim or establish

- **No trading edge is certified.** This is the same walk-forward cell return grid R25 used
  (same 3 pairs, same 18 cells, same 0.178 bps cost, same 2002–2026 window), re-sliced into six
  selection rules. It adds no new backtest on unseen data; the 25 annual observations per design
  cannot support a certified edge and the closure determination in `docs/CERTIFICATION_FINDINGS.md`
  (no certifiable alpha) is unchanged.
- **Five designs were declared and counted.** The value-added rule was fixed before the run and
  is unchanged from R25. The table reports all five, including the four losers. No threshold was
  re-chosen after seeing the results, even though `top3_b3_w3` sits close to it.
- **The stored R25 record is stale against the current tool** — recorded here, not edited there.

## 6. Reproduce

```bash
# re-run the sweep and policy table (~2 min), write out/wave_params/R65_walk_forward_policies.json
env -u PYTHONPATH /usr/bin/python3 tools/walk_forward_policies.py --write

# the pinned findings
env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_walk_forward_policies.py -q

# the current R25 tool for comparison (does not write)
env -u PYTHONPATH /usr/bin/python3 tools/walk_forward.py
```

Files: `tools/walk_forward_policies.py` (20,079 B),
`out/wave_params/R65_walk_forward_policies.json` (69,716 B),
`tests/test_walk_forward_policies.py` (4,988 B).

---

## 7. R66 — the ensemble-size ladder: selection or diversification?

**Rung R66.** **Record:** `out/wave_params/R66_walk_forward_ensemble.json` ·
**Tool:** `tools/walk_forward_ensemble.py` · **Tests:** `tests/test_walk_forward_ensemble.py`.

R65 left one design near the line: `top3_b3_w3` (equal-weight the top-3 cells) earned Sharpe 0.94
vs the frozen 0.65 and total 153.2% vs 151.2%, but failed the Calmar leg (0.93 of static; needs
0.95). That result has two rival readings:

- **selection** — choosing the top-3 of 18 cells on trailing data is what earns the Sharpe; and
- **diversification** — averaging several cells lowers volatility whatever the ranking.

R66 declares a ladder in advance, at block 1 (yearly re-selection, 3-year trailing window):
equal-weight the top-k cells of the 18-cell grid for **k = 1, 2, 3, 5, 9, 18**. `k=1` is R65's
`tr_b1_w3`; **`k=18` is the equal-weight average of ALL 18 cells — no selection at all** — the
control that separates the two readings. The four R65 rows (`static`, `tr_b3_w3`, `tr_b1_w3`,
`top3_b3_w3`) are re-run as reproduction rows and match the stored R65 record on all 28 checked
fields.

| k | policy | Sharpe | total % | vol % | max DD % | Calmar | adds value? |
|---|---|---|---:|---:|---:|---:|:--:|
| — | `static` (frozen) | 0.65 | 151.2 | 6.04 | 5.48 | 0.69 | baseline |
| 1 | `tr_b1_w3` (R65) | 0.72 | 159.4 | 5.58 | 7.03 | 0.55 | no (R65) |
| 2 | `top2_b1_w3` | 0.89 | 180.9 | 4.83 | 4.11 | 1.03 | YES |
| 3 | `top3_b1_w3` | 0.96 | 174.7 | 4.38 | 3.87 | 1.07 | YES |
| 5 | `top5_b1_w3` | 1.02 | 156.3 | 3.83 | 2.47 | 1.55 | YES |
| 9 | `top9_b1_w3` | 0.98 | 132.5 | 3.57 | 1.69 | 2.04 | YES |
| 18 | `top18_b1_w3` (no selection) | 1.04 | 92.5 | 2.57 | 1.35 | 1.97 | YES |

**Verdict: 5 of 5 new declared designs clear R25's value-added rule — and the ladder says why.**
Volatility falls monotonically with k (5.58 → 2.57%); the highest Sharpe is at **k=18, the
average of every cell, which performs no selection at all**; and k=1 (the only "evolving" row) is
below every k≥2 row on both Sharpe and Calmar. Total return falls with k (159.4% at k=1 to 92.5%
at k=18) while the max drawdown falls further (7.03% → 1.35%). The paired annual difference
against static is small and insignificant for every design (largest |t| = 1.40, at k=18:
mean −1.23 pp/yr, SE 0.88 pp) — the Sharpe gain is a volatility effect, not a higher mean return.

**Reading: the top-k gain is diversification across the grid, not selection among it.** The
"evolving" ingredient contributes nothing on this evidence; the control that picks nothing sits at
the top of the ladder. The k=18 row is the equal-weight average of the 18 cells' yearly returns —
a declared construction, not a literal allocation — and it is a first reading on 25 annual
observations, with five new designs declared and counted.

**What this does NOT establish:** the same history, fills and 18-cell grid as R25/R65, re-sliced;
no new data, no new backtest; nothing is promoted; no edge is certified; the closure in
`docs/CERTIFICATION_FINDINGS.md` is unchanged.

```bash
# re-run the ladder (~4 min), write out/wave_params/R66_walk_forward_ensemble.json
env -u PYTHONPATH /usr/bin/python3 tools/walk_forward_ensemble.py --write

# the pinned findings
env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_walk_forward_ensemble.py -q
```

Files: `tools/walk_forward_ensemble.py` (19,456 B),
`out/wave_params/R66_walk_forward_ensemble.json` (353,982 B),
`tests/test_walk_forward_ensemble.py` (5,380 B).
