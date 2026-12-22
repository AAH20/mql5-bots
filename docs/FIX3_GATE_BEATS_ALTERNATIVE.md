# FIX3 / M1 — beating the alternative is now a DECISIVE condition of the gate

**Unit:** M1 (WAVE_FIX3, Track B — the instrument)
**Owns:** `harness/fix_contract.py`, `tests/test_fix3_gate.py`, this doc, `out/wave_fix3/M1.json`
**Status:** implemented, tested, both suites green.

---

## 1. The defect, measured

The gate tests **profitability**: positive net after cost, enough positive years, concentration below
100%. It does not test whether the rule beats simply **holding the basket**. So a rule that loses to
buy-and-hold passes it.

That is not a hypothetical. It is C3's measured record
(`dcc-phase-signals/docs/FIX_C3_supply_procurement.md`, same window, same date axis):

| Fact | Value | Source |
|---|---|---|
| TEST total return, 5 bps | **+98.47%** | `c3.evaluate(TEST, 5.0)` |
| TEST total return at the measured 22.2 bps cost | **+62.14%** | `c3.evaluate(TEST, 22.2)` |
| The brief's 3-condition gate on TEST | **PASSES** | `c3.evaluate(...)` gate conditions |
| Buy-and-hold, same basket, same axis | **+1212.48%** | `validation.buyhold_series` |
| **Strategy − buy-and-hold** | **−1150.35 pp** | derived |

A gate that certifies a rule which loses to buy-and-hold by **1150 pp** certifies nothing. The
condition therefore belongs **in** the gate, not in a note beside it.

## 2. What was added

Three additions to `harness/fix_contract.py`, all **new surface** — nothing existing was re-specified.

| Addition | Signature | Purpose |
|---|---|---|
| `record_alternative_test()` | `(total_return=None, sharpe=None, gate_passed=None)` | Records the **alternative** (buy-and-hold) measured on the **same** test window and date axis. Refuses before pre-registration, like `record_test()`. |
| `alternative_result()` | `() -> Result` | The alternative's measurement. An empty `Result` = NOT MEASURED, never 0.0. |
| `beats_alternative()` | `() -> Optional[bool]` | `None` when either side is NOT MEASURED. A **tie is not beating it**. |
| `alternative_gap_pp()` | `() -> Optional[float]` | `(test − alternative) × 100`, in pp. `None` when either side is NOT MEASURED. |
| `verdict()` | `(require_beating_alternative=False) -> str` | The **opt-in** flag. Default `False` = the old behaviour, unchanged. |
| `strict_verdict()` | `() -> str` | `verdict(require_beating_alternative=True)`, spelled out for the fan-in. |

The decisive ladder, **only** when the flag is on and **only** where a pass could otherwise be
claimed (i.e. `gate_passed is True`):

* the alternative was never measured → **`alternative-not-measured`** — a pass against an unmeasured
  alternative cannot be certified, so it is refused, not silently granted;
* the rule did not beat it (`<=`, so a tie counts as a loss) → **`loses-to-alternative`** — not a
  pass, whatever the baseline says;
* the rule beat it → the **existing** ladder applies unchanged, so `fixed` still additionally
  requires the recorded baseline.

A record whose gate never passed is not re-labelled: `still-losing` / `improved-not-passing` are the
honest tokens there, with the flag on or off.

## 3. Why it is opt-in — and the proof that nothing else moved

Five sibling units pin `verdict()`'s tokens (`fixed`, `improved-not-passing`, `still-losing`,
`passes-gate-unverified`, `not-measured`), and every respec module in the wave reads it. The new
condition is therefore reachable **only** when asked for. Two independent proofs:

**(a) Exhaustive cross-product.** The pre-M1 ladder was copied verbatim into a checker and compared
against the new default path over every state in
`pre_registered × gate_passed × total_return × baseline_return × alternative_return`:

```
$ /usr/bin/python3 ~/.hermes/cache/scratch/m1_prove_default_unchanged.py
compared 720 states; divergences: 0
decisive check on 120 gate-passing states; leaks: 0
```

720 states, **0 divergences** on the default path. 120 gate-passing states, **0 leaks** past the
decisive condition.

**(b) The pinned tokens, as tests.** `tests/test_fix3_gate.py` asserts all five existing tokens
through the default path, and asserts that **C3's own record keeps its old default token verbatim**
(`passes-gate-unverified` — the trap still reads as a pass on the literal gate) while the opt-in path
refuses it (`loses-to-alternative`).

## 4. No refusal branch was weakened

Unchanged and re-asserted in the new test file, under **both** paths:

* `test_result()` still raises `NotPreRegistered` before pre-registration;
* the new `record_alternative_test()` refuses before pre-registration too (added guard, not a
  relaxation);
* an overlapping test window still raises `WindowOverlap` at construction;
* `verdict()` on an un-frozen record still returns **`not-measured`** — a value, not an exception —
  with the flag on and off;
* attribution with no measured separation is still refused.

## 5. Evidence (every number above has a command behind it)

```
# TDD — RED first, and it failed for the RIGHT reason (the capability is absent, not an ImportError)
$ /usr/bin/python3 -m pytest tests/test_fix3_gate.py
E       AttributeError: 'ReSpec' object has no attribute 'record_alternative_test'
========================= 11 failed, 1 passed in 0.21s =========================
# (the 1 pass is the regression pin: the default path is unchanged BEFORE the fix as well)

# GREEN after implementing
$ /usr/bin/python3 -m pytest tests/test_fix3_gate.py tests/test_fix_contract.py
21 passed in 0.22s

# The two suites
$ cd ~/knowledge/mql5-bots       && /usr/bin/python3 -m pytest
1846 passed, 6 skipped, 1 xfailed in 80.39s     # 0 failed (baseline before this unit: 1823 passed)
$ cd ~/knowledge/dcc-phase-signals && /usr/bin/python3 -m pytest
735 passed in 685.84s                           # 0 failed, exit 0 (baseline: 735 passed)
```

The FX figure includes the 12 new M1 tests plus tests added concurrently by sibling units in the same
repo; the pre-existing 1823 are all still green, and the DCC suite — which imports this module from
`~/knowledge/mql5-bots` (verified: `harness.fix_contract.__file__` resolves there) — is unchanged at
735 passed / 0 failed.

## 6. Required disclosure

**No window in this programme is virgin.** The DEV and TEST windows were read by earlier waves, and
for the DCC clusters the lever was chosen *on* the test window. The protocol is a **discipline**, not
a claim of uncontaminated out-of-sample data.

## 7. Evidence boundary

IMPLEMENTED: the contract change and its tests. **M1 computes no performance figure of its own.** The
C3 numbers above are **cited** from `dcc-phase-signals/docs/FIX_C3_supply_procurement.md`, which is
the record that measured them; they are used here as the documented motivating case, and they are
reproduced in the test file as constants so the decisive condition is pinned to a real measured
loss — not to a made-up one. No market data, no strategy, no backtest was run by this unit.
