# FIX3 — `_auc` made O(n log n), value-for-value

**Unit M3.** Owns `harness/feature_separation.py`, this document, `tests/test_fix3_auc.py` and
`out/wave_fix3/M3.json`.

## The defect

`harness/feature_separation._auc` enumerated every win/loss pair:

```python
for a in winners:
    for b in losers:
        if a > b:    wins += 1.0
        elif a == b: wins += 0.5
```

That is O(n_win · n_loss). The brief records **34.9 s for one call on 16,877 rows**, and it
dominated a sibling unit's runtime. Every future attribution inherits the cost until it is fixed.

## The fix — the same statistic, by rank

`auc` is a **Mann-Whitney U statistic**: the probability a randomly chosen winner scores above a
randomly chosen loser, ties counting a half. With tie-averaged (mid)ranks the identical quantity is

```
U    = R_win - n_win*(n_win+1)/2          R_win = sum of the winners' midranks
auc  = U / (n_win * n_loss)
```

A tie shares the **average** of the ranks it spans, so a tied win/loss pair is credited exactly
**0.5** — the same half credit the pairwise form gives it. Sorting the pooled values and walking the
tie groups once is O(n log n).

### Why the returned float is bit-identical, not merely close

The numerator is accumulated as the **integer `2U`** (`twice_rank_sum - n_win*(n_win+1)`, where each
winner contributes `2 × midrank = i + j + 2` for the tie group it sits in `[i, j]`), then halved
before the division:

```python
wins = twice_u / 2.0
return wins / (n_win * n_loss)
```

`twice_u` is an integer; `twice_u / 2.0` is exact (a multiple of 0.5, magnitudes here are far inside
float precision); and the final expression is the **same single division** the pairwise form
performs, on the **same exactly-representable value**. So the result is the identical float, not a
value that agrees to some tolerance.

## Measured — before and after, on a real-sized book

Sample: **16,877 rows**, built from this repository's own real EURUSD H1 bars
(`src/mql5bots/respec/data/eurusd_h1_bars.csv`) — momentum, realised-volatility and level features,
label = the next bar closed up. Split **n_win = 8,503 / n_loss = 8,374**, i.e.
**71,204,122 pairs**. `/usr/bin/python3` 3.9.6, Apple M3, macOS.

| call | before (pairwise) | after (rank) |
|---|---|---|
| one `_auc` | **1.9057 s** | **0.009140 s** |
| full `separation()` over a 7-feature table | **13.4693 s** | **0.077935 s** |
| tie-heavy 16,877-row book (values rounded to 2 dp) | **1.9579 s** | **0.006065 s** |

Every one of the three pairs returned **the identical value**:

* `_auc` → `0.4865165460505222` (before == after)
* `separation()` → identical `auc`, `n_win`, `n_loss` on **all seven** features
* tie-heavy → `0.4932405317770789` (before == after)

**These absolute times are load-sensitive and the ratio is the stable quantity.** The host was
running three sibling units' suites concurrently during this wave, and the same 71.2 M-pair loop
measured **1.91 s, 2.64 s and 2.76 s** across three runs — a ~45 % spread. The *values* were
identical in every run; only the clock moved. The figures above are the run whose full output is
kept at `out/wave_fix3/M3_verify.txt`.

Commands (durable copies; the same scripts also live in the scratch dir):

```
/usr/bin/python3 out/wave_fix3/M3_verify.py     # before/after timings + equality on the real book
/usr/bin/python3 out/wave_fix3/M3_diagnose.py   # the live-suite-failure diagnosis
```

The "before" figure for `separation()` is taken by pointing the module-global `_auc` at the retained
pairwise reference for the duration of that call, so the comparison is the real old code path.

### Finding: the brief's 34.9 s is not reproduced here

On this host a **single** `_auc` call on a 16,877-row book (71.2 M pairs) measured **2.76 s**, not
34.9 s — a factor of ~13. The nearest figure of that magnitude is the **full 7-feature
`separation()` call, 20.73 s**, which is the same order. Either the brief's "one call" was the whole
table rather than one feature, or it was taken on a materially slower host. Reported, not smoothed
over: the number in `WAVE_FIX3_BRIEF.md` is an earlier wave's measurement and did not reproduce
exactly here. The defect it names is real in either reading — 71.2 M Python-level pair iterations is
a cost the rank form removes entirely.

## Proof of equality

`tests/test_fix3_auc.py` keeps the **original implementation verbatim** as the oracle (`_old_auc`),
pins the module's own retained copy (`_auc_pairwise`) against it, and then asserts equality with
`==` — exact, never `approx`:

* **Hand-computed cases** — nine, with the numerator written out from the definition.
* **Randomised, six input kinds × 200 trials** — tiny integer pools (tie-dense), coarse floats,
  continuous, constant-then-noise, signed zeros, and extremes (`±1e308`, subnormals).
* **A dedicated heavy-tie campaign** — 300 trials over `{0,1,2}`; asserts > 250 of them actually
  varied (so the sample really was tie-heavy).
* **Exhaustive** — **every** winners/losers list of length 0–4 over `{0,1,2}`, all **121 × 121 =
  14,641** pairs, including every `None` case and every tie pattern. This is not a sample.
* **Exhaustive tie arithmetic** — for every small case, the numerator is recomputed by hand from the
  definition and compared exactly.
* **The real 16,877-row book** — equality checked per feature.

### Tie behaviour, pinned explicitly

* `_auc([2.0, 3.0], [2.0]) == 1.5 / 2 == 0.75` — the tied pair is worth a half. Were it counted 0
  the value would be 0.5; were it counted 1 it would be 1.0. **Both exclusions are asserted.**
* `_auc([1.0, 2.0], [1.0, 0.0]) == 3.5 / 4` — one tie plus three wins over four pairs.
* `_auc([2.0, 2.0], [2.0, 2.0, 1.0]) == 4.0 / 6` — a mass of ties inside a varying sample.

### `None` semantics are unchanged — never 0.5, never 0

* an **empty side** → `None`
* **no variation** (every pooled value identical) → `None`
* **single class** → `None`
* the subtle corner: a **lone tied pair**, `_auc([1.0], [1.0])`, has no variation and is therefore
  `None` — **not** 0.5. Pinned, because it looks like a tie and is not measured.
* `test_not_measured_is_never_zero_and_never_one_half` asserts `is None` and `!= 0.0` and `!= 0.5`.

### The NaN corner

`a > b` and `a == b` are both `False` for NaN, so a NaN-involving pair scores 0 — and that is **not
a total order** (a NaN can be neither below nor above another value), so no rank form can express it.
`_auc` detects a NaN in the pooled values and hands that call to the retained pairwise reference, so
a NaN result is exactly what it always was. Tested against the oracle for four NaN shapes, including
two *distinct* NaN objects (where `set()` sees two values and the variation check does not fire).

## The live-suite failure, and what it actually was

While the suite was being run by a sibling unit, `test_the_public_separation_values_are_unchanged`
failed (`1 failed, 1922 passed`). It is worth recording precisely, because the failure was **in the
test, not in the implementation**, and it is proven rather than asserted.

The assertion as first written was `separation(feats, wins)["noise"].auc == 0.5`, where the `noise`
feature was the **constant 0.5** on all four rows. A constant feature has **no variation**, so the
rule that was never touched makes it `None`. Run that exact input through the original pairwise
implementation:

```
OLD (pairwise oracle) _auc([0.5,0.5],[0.5,0.5]) = None
NEW fast path          _auc([0.5,0.5],[0.5,0.5]) = None
old == new : True
```

Command: `/usr/bin/python3 out/wave_fix3/M3_diagnose.py`

**The old code returned `None` too.** No value changed; the expectation of 0.5 was wrong — it
conflated "does not separate" with "is measurable". The test was corrected to use a feature that
**varies** but does not separate (`[1.0, 0.0]` on both sides → exactly `0.5`), which is the case the
assertion was actually trying to pin. The equality checks were **not** weakened: they remain exact
`==` against the verbatim old implementation, and the exhaustive sweep was added at the same time.

## Suites

* **FX suite** (`/usr/bin/python3 -m pytest` in this repo): **1994 passed, 6 skipped, 1 xfailed,
  0 failed** — the final run, log at `out/wave_fix3/M3_fx_suite_green.txt`. (The count has risen
  from the 1823 baseline as sibling units land their own tests.) An earlier run of mine was green at
  1941 passed / 0 failed; in between, units K3 and K4 had two transient failures in their own
  in-flight files, proven not to reach this module (a probe that makes `_auc` raise recorded **zero**
  calls from either file — `out/wave_fix3/M3_independence_probe.py`), and both resolved them.
* **DCC suite** (`/usr/bin/python3 -m pytest` in `dcc-phase-signals`): **735 passed in 901.88 s,
  0 failed** — identical to the 735 baseline. The DCC units import this module through
  `MQL5BOTS_ROOT` (`src/dccsignals/respec/h1.py`, `c3.py`, `h8.py`), so this change is on their
  path — the value-identity proof above is what keeps them green. The runtime exceeds unit M1's
  890.78 s only because three units were running the suite concurrently on this 8-core host.
* `tests/test_grounding_guard.py`, `tests/test_no_network.py`, `tests/test_python39_compat.py`:
  **20 passed** with the new files in place.

## Evidence boundary and disclosure

* This is an **instrument** unit. It changes no bot, no gate and no measurement protocol.
* The timing sample is built from this repository's **own real EURUSD H1 bars**; no synthetic price
  series was invented for the numbers above. The two synthetic parts are the tie-heavy sample
  (explicitly labelled) and the randomised equality inputs, which are test fixtures.
* **No window in this programme is virgin.** DEV and TEST were read by earlier waves. This unit
  reads neither; it changes the cost of a statistic, not the basis of any window.
* `None` is **NOT MEASURED**, never 0 and never 0.5. That rule is unchanged and is pinned by test.
