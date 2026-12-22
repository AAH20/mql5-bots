# FIX3 M2 — `harness/evaluate.py::run_e2e` could not score FX

**Unit:** M2 (instrument). **Owns:** `harness/evaluate.py`, this doc, `tests/test_fix3_run_e2e.py`,
`out/wave_fix3/M2.json`.

**Suite (both green, 0 failed):**

| suite | command | result |
|---|---|---|
| FX (`mql5-bots`) | `/usr/bin/python3 -m pytest` | **1941 passed, 6 skipped, 1 xfailed** |
| DCC (`dcc-phase-signals`) | `/usr/bin/python3 -m pytest` | **735 passed** |

The FX count was 1823 when WAVE_FIX3 opened and grows as sibling units add tests to this shared
repo; **0 failed** is the invariant, and the run above is the final tree state.

## The defect (found by WAVE_FIX3 unit F1)

`run_e2e` booked

```
pnl = direction * (price - entry) * lots
```

— a bare **price** difference. That is only correct for an instrument whose price *is* account
currency (an index future at $1/point, or a unit-multiplier synthetic). For a 5-digit FX major one
lot is **100,000 units**, so a 100-pip EURUSD move (1.0800 → 1.0900) is **$1,000**, not $0.01.

Two consequences, and the second is the worse one:

1. **Every FX number was ~100,000× too small.** The measured symptom: EURUSD at `spread=0.00`
   booked **−$0.13 over 1,470 trades**.
2. **The flat `spread=0.30` default silently BECAME the result.** With the price term collapsed to
   nothing, the only term left with a magnitude was the spread — so a "cost model" that had never
   been sized to the instrument decided the sign and size of the book. F1 measured the same 1,470
   trades at **−8.8%** with the default spread. The spread *was* the −8.8%.

A harness that cannot price the instrument cannot score it, and cannot fail a bot for the right
reason either.

## The fix

**1. `contract_size` — units per lot, so P&L lands in account currency.**

```python
pnl  = pos.unrealized(hit) * contract_size - spread * pos.lots * contract_size
equity -= spread * d.lots * contract_size          # the entry leg is charged the same way
```

The multiplier applies to **both** the price term and the spread leg, so a lot's cost is
`spread * contract_size` in account currency. It defaults to **1.0**, which is byte-identical to the
old arithmetic — no existing measurement moves and no mirror loses parity (see *Backward
compatibility*).

**2. Declared constants — no magic numbers.**

| constant | value | meaning |
|---|---|---|
| `FX_CONTRACT_SIZE` | `100_000.0` | units per standard lot, EURUSD and every 5-digit FX major |
| `FX_PIP_SIZE` | `0.0001` | one pip in price units; × `FX_CONTRACT_SIZE` = **$10 per lot** |
| `LEGACY_FLAT_SPREAD` | `0.30` | the historical default, retained **only** for unit-multiplier runs |

**3. The spread default is no longer silent when a real instrument is declared.**

`spread` is now `Optional[float] = None`, resolved by `_resolve_spread`:

* `None` + `contract_size == 1.0` → the legacy flat `0.30`. Existing callers do not move.
* `None` + `contract_size != 1.0` → **`ConfigError`**. A silent flat `0.30` on EURUSD is a
  **3,000-pip spread**; the caller must declare the spread in price units. A default that generates
  the result is not a cost model, so it is refused rather than guessed.
* negative spread → `ConfigError`; non-positive `contract_size` → `ConfigError`.

**4. The result carries its own pricing basis.** `metrics` now exposes `contract_size`, `spread`
(price units), `cost_per_lot_per_side` and `total_cost`, so a P&L can never be read without the
pricing it was scored on.

## Backward compatibility — the reason this is safe in a shared module

The default `contract_size=1.0` reproduces the old arithmetic exactly, and `spread=None` still
resolves to the legacy `0.30` for those runs. Every mirror that asserts parity with `run_e2e`
(`mql5bots.respec.quote_ladder.simulate`, `g6_quote_ladder.simulate_corrected`,
`gold_trend.simulate_realised`) keeps its exact figures, and the tests that pin raw probe P&L
(`-0.30`, `-50.30`, `-10.30`) are untouched. **No test was deleted, re-pointed or weakened.**

## Evidence

### (a) TDD — the failing test was written first, and failed for the right reason

```
$ /usr/bin/python3 -m pytest tests/test_fix3_run_e2e.py -x -q      # BEFORE the fix
E   ImportError: cannot import name 'FX_CONTRACT_SIZE' from 'harness.evaluate'
1 error in 0.25s

$ /usr/bin/python3 -m pytest tests/test_fix3_run_e2e.py -q         # AFTER the fix
11 passed in 0.26s
```

The 11 tests pin the defect and the fix, not prose:

| test | what it pins |
|---|---|
| `..._multiplied_by_the_contract_size_into_account_currency` | the same −5.0 price move is **−500,000** at ×100,000 — the ratio is exactly `FX_CONTRACT_SIZE` |
| `..._default_contract_size_is_one_unit_so_no_existing_measurement_moves` | default 1.0 ⇒ `pnls` and `final_equity` identical to an explicit 1.0 |
| `..._fx_contract_size_is_the_declared_constant` | `100_000.0`; `× 0.0001 == $10`/lot/pip |
| `..._eurusd_take_profit_is_priced_in_account_currency` | a 100-pip EURUSD winner = **$1,000** gross, **$12**/lot/side at 1.2 pips, final equity **$10,976** |
| `..._old_price_only_model_understates_the_same_trade_by_100_000x` | same bars, same trade: **$0.01** vs **$1,000** |
| `..._cost_leg_is_in_account_currency_too` | `cost_per_lot_per_side == 12.0`, `total_cost == 24.0` (both legs) |
| `..._silent_flat_spread_is_refused_when_fx_pricing_is_declared` | `ConfigError` when the spread is omitted with FX pricing |
| `..._legacy_flat_default_is_unchanged_for_unit_multiplier_runs` | no spread + ×1.0 still books `−5.30` |
| `..._flat_default_alone_turns_a_winner_into_a_loser_on_eurusd` | the +0.01 gross move cannot survive a 0.30 flat "cost" (30×) |
| `..._result_records_the_pricing_basis_it_was_scored_on` | the four pricing keys |
| `..._non_positive_contract_size_is_refused` | `0.0` and negative are refused, never rounded |

### (b) The measurement — the same FX book, priced four ways

```
$ cd ~/knowledge/mql5-bots && /usr/bin/python3 ~/.hermes/cache/scratch/m2_fx_pricing_probe.py
  (raw log: out/wave_fix3/M2_run.txt ; machine-readable: out/wave_fix3/M2_run.json)
```

Series: `harness.market.make_bars(n=2000, seed=20261014, start=1.0800, tick=0.00001)` — a
**deterministic synthetic** EURUSD-scale series (low 0.98831, high 1.69313). It is a fixture for
exercising the arithmetic and is **not market data**. Variants:

| | contract_size | spread |
|---|---|---|
| **A** legacy default | 1 | implicit 0.30 |
| **B** legacy gross | 1 | 0.00 |
| **C** FX declared | 100,000 | 0.00012 (1.2 pips) |
| **D** FX gross | 100,000 | 0.00 |

| strategy | A trades / ret | B trades / ret | C trades / ret | D trades / ret |
|---|---|---|---|---|
| audit_trail | 44 / −0.2606% | 44 / **+0.0034%** | 2 / −35.3940% | 2 / −34.9140% |
| fade_extreme | 93 / −0.5575% | 93 / **+0.0005%** | 3 / −24.3960% | 3 / −23.6760% |
| gold_trend | 5 / −0.0292% | 5 / **+0.0008%** | 2 / −35.3940% | 2 / −34.9140% |
| pairs_neutral | 117 / −0.7060% | 117 / −0.0040% | 4 / −19.6893% | 4 / −18.7293% |
| session_break | 40 / −0.2404% | 40 / −0.0004% | 6 / −19.1920% | 6 / −17.7520% |
| vol_expansion | 5 / −0.0306% | 5 / −0.0006% | 2 / −11.0218% | 2 / −10.5418% |
| onnx_bridge | 4 / −0.0245% | 4 / −0.0005% | 2 / −38.0550% | 2 / −37.5750% |
| execution_almgren_chriss | 5 / −0.0099% | 5 / +0.0003% | 4 / +26.7969% | 4 / +27.1227% |

**Finding 1 — the flat spread WAS the legacy result.** `audit_trail`, 44 trades: gross price-move
P&L (B) **+$0.336073**; the flat 0.30 spread (A) charges **$26.40** and the reported net is
**−$12.863926**. The entire −0.26% is cost; the strategies contributed **+0.0034%**, i.e. noise.
F1's "the default spread produces the entire −8.8%" is reproduced in shape.

**Finding 2 — the missing multiplier was also switching the risk logic off.** This is the part F1's
number could not show. With `contract_size=100,000` the same signal takes **far fewer trades**
(audit_trail 44 → 2, fade_extreme 93 → 3, pairs_neutral 117 → 4, session_break 40 → 6) because the
now-real P&L trips the bots' own drawdown / daily-loss gates, which could never fire while the
equity curve was ~100,000× too small. **The bots were not merely mispriced; they were running with
their risk logic disabled and accumulating ~20× the trades.**

The pure-scale identity is checked separately, because B → D is *not* a clean ×100,000 ratio for an
equity-dependent strategy — the decision sequence itself changes. The check asks: is every trade
that survives at ×100,000 an exact ×100,000 scale of a trade the legacy run took?

```
PURE-SCALE CHECK (a surviving FX trade == its legacy counterpart x 100000):
  audit_trail              legacy=44   fx=2   exact_scales=2   all_match=True
  fade_extreme             legacy=93   fx=3   exact_scales=3   all_match=True
  gold_trend               legacy=5    fx=2   exact_scales=2   all_match=True
  pairs_neutral            legacy=117  fx=4   exact_scales=4   all_match=True
  risk_governor            legacy=44   fx=2   exact_scales=2   all_match=True
  session_break            legacy=40   fx=6   exact_scales=6   all_match=True
  execution_almgren_chriss legacy=5    fx=4   exact_scales=3   all_match=False
  onnx_bridge              legacy=4    fx=2   exact_scales=1   all_match=False
  portfolio_governor       legacy=44   fx=2   exact_scales=1   all_match=False
  vol_expansion            legacy=5    fx=2   exact_scales=1   all_match=False
```

Where every surviving trade is a legacy trade, the scale is **exact**: `audit_trail`'s two FX trades
are −$1,737.5 and −$1,753.9, each equal to its legacy counterpart × 100,000 to 1e-9. Where
`all_match=False` the FX run entered at *different bars* — the equity-dependent gates re-ordered
the decisions — which is Finding 2 restated, not a pricing error.

**Finding 3 — the correct number is much worse, not better.** The legacy harness reported
−0.26% for `audit_trail` and −0.71% for `pairs_neutral`; priced correctly the same signals measure
**−34.9%** and **−18.7%**. Fixing the instrument did not make the fleet look better — it removed a
reason the numbers were unreadable. That is the honest direction for a defect fix.

## Boundary — what this does NOT fix

* It does not give any bot an edge, and it changes no strategy parameter.
* `contract_size` is a caller-declared input. `run_e2e` does not sniff the instrument from the price
  series: a caller who omits it still gets the ×1.0 arithmetic. The refusal in `_resolve_spread`
  protects the declared-FX path, not the un-declared one.
* `lot_value_per_point` in `core.position_size` is a **separate** multiplier (it sizes a stop-out in
  account currency). The fleet's strategies pass the default `1.0`, so their *sizing* is still
  unit-multiplier. That is a different defect in a module this unit does not own; it is reported
  here as a cross-module finding, not silently repaired.
* All measurement above is on deterministic synthetic bars. No real EURUSD feed exists on this host
  (MT5 Strategy Tester needs MetaEditor, absent) and the FRED SP500 cache is close-only.

## Required disclosure

**No window in this programme is virgin.** Both DEV and TEST were read by earlier waves; the
protocol is a **discipline**, not a claim of uncontaminated out-of-sample data. The series used here
is synthetic and deterministic, and makes no market claim.
