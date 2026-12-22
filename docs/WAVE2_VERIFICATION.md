# Wave 2 — independent verification of the 7 delegated modules

The 7 modules were produced by delegated agents. **A child's summary is a self-report, not
evidence**, so each was re-checked here against the real modules and the real harness. Nothing in
this file is taken from a child's message.

## 1. Each module's own suite, re-run independently

| Module | Tests | Result |
|---|---:|---|
| `carry_differential` | 17 | pass |
| `vol_expansion` | 16 | pass |
| `session_break` | 14 | pass |
| `gold_trend` | 15 | pass |
| `em_basket` | 16 | pass |
| `pairs_neutral` | 14 | pass |
| `portfolio_governor` | 22 | pass |
| **Σ** | **114** | **114 pass, 0 fail** |

## 2. Contract conformance (static)

- **All 7** import the frozen contract — `from .core import`, `from .gate import`,
 `from .registry import`. **None** re-declares the strategy contract or a second `hard_gate`,
 so the fleet cannot grow a second source of truth for sizing or gating.
- **All 7** carry the `min(…, float(self.limits.max_lot))` clamp — the exact defect that bit
 `fade_extreme` (and, earlier, the MQL5 margin cap) is absent from every one of them.
- Registry exposes **14 strategies** (6 original + `fade_extreme` + these 7).

## 3. Behaviour on the fixture (independent probe, not the modules' own tests)

| Strategy | golden: trades / return / Sharpe / PF | stress: trades / return |
|---|---|---|
| `carry_differential` | 0 / 0.000000 / None / None | 0 / 0.000000 |
| `vol_expansion` | 0 / 0.000000 / None / None | **2 / +0.010753** |
| `session_break` | 12 / **+0.006909** / 2.22 / 1.59 | 11 / +0.000271 |
| `gold_trend` | 3 / **+0.035000** / 2.87 / 5.97 | 3 / +0.005666 |
| `em_basket` | 0 / 0.000000 / None / None | 0 / 0.000000 |
| `pairs_neutral` | 29 / **−0.063789** / −10.35 / 0.21 | 18 / −0.025915 |
| `portfolio_governor` | 19 / **+0.043402** / 6.37 / 2.75 | 12 / +0.030932 |

**5 of 7 place trades on the golden fixture.** This is SHAPE evidence only — no synthetic
result promotes or rejects a strategy (see `test-driven-development`).

### Two modules are inert on the fixture, by design

`carry_differential` and `em_basket` place **zero trades on both fixtures**. That is expected:
both consume inputs the generator does not contain (interest-rate differentials; a macro basket
of EM instruments). A synthetic FX fixture cannot exercise them at all.

**Consequence for the plan:** these two cannot be validated on synthetic data under any
circumstance — their only meaningful evidence is the MQL5 port against 1-minute-OHLC bars, where the
rate/macro inputs actually exist. Treat their fixture rows as NOT TESTED, not as a pass.

## 4. Integrity check against the "None means NOT MEASURED" contract

Checked whether a zero-trade module falsely claims a measured metric. It does not:
`sharpe` / `profit_factor` / `psr` are `None` (never `0`) for every zero-trade run.

One apparent violation was investigated and dismissed as a **false positive of the checker, not
a defect in the modules**: all runs report `measurable: True` regardless of trade count. Reading
the definition (`harness/evaluate.py:284`) shows `measurable` is a **capability** flag defaulting
to `True`, set `False` only when a run explicitly declares itself unmeasurable — it is not a
"did it trade" flag. The long-standing verified `news_guard` reports identically
(`measurable=True, trades=0, sharpe=None`). The modules match the fleet convention exactly.

## Verdict

**The 7 self-reports hold up.** No contract violation, no duplication of the frozen contract, no
missing sizing clamp. The remaining work on these seven is not correctness — it is the MQL5 port
and 1-minute-OHLC validation, with `carry_differential` and `em_basket` requiring the real rate/macro
inputs to be measurable at all.
