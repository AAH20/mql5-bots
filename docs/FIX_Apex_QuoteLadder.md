# F6 — `Apex_QuoteLadder`: why it never fired, and what the re-spec actually measured

**Unit:** F6 of `WAVE_FIX`.
**Owns:** `mql5/Apex_QuoteLadder.mq5` · `src/mql5bots/respec/quote_ladder.py` ·
`docs/FIX_Apex_QuoteLadder.md` · `tests/test_fix_quote_ladder.py`.
**Also created (shared, needed to make the owned module importable):**
`src/mql5bots/respec/__init__.py` — docstring only, deliberately imports no strategy, so
`mql5bots.registry.discover()` cannot pick up a re-spec class and
`tests/test_conformance.py`'s pinned registry is unchanged (verified: 14 strategies registered,
`respec` importable, conformance green).
**Grounding:** every number below came from a command run on this host. Reproduce with §12.
Nothing here is estimated, and no number is invented. `None` = NOT MEASURED, never `0.0`.

## 0. Disclosure, stated first (required)

**No window in this programme is virgin.** Both the DEV (2019-2022) and the TEST (2023-2024)
windows have been read before, by earlier waves. The protocol here is a **discipline** — the rule
is frozen in writing before the TEST window is read, exactly once — and it is **not** a claim of
uncontaminated data. A reader must not infer a clean out-of-sample split from anything in this
document.

**Headline, up front, so it cannot be buried:** the zero-trade defect is real, proven and fixed.
The re-spec then **passes the fleet gate under the harness's own fill model (+11.56% on TEST) and
fails it under a realised fill model (−20.05%)**. Two controls — the same series run backwards,
and a zero-drift random walk — both "profit" under the harness's model and both lose under the
realised one. The harness's number is a **phantom** produced by a fill-model defect, so the
recorded verdict is `still-losing` and **the MQL5 port was not done**.

---

## 1. The defect, as measured

### 1.1 Reproduce the zero-trade result

```
QuoteLadder reference trades       : 0
reference total_return             : None
measurable / reason                : False / 'flat bar series (high == low on every bar):
                                     this strategy fills on intrabar range, so it was never
                                     exercised — result is NOT MEASURED'
```

Source data: FRED `SP500` daily close (REAL prices), 2,512 bars, 2016-10-14 → 2026-10-13, cached at
`out/data/sp500_fred.csv`. FRED carries **one value per day**, so every bar is FLAT
(`open == high == low == close`) — `flat_bars: 2512 / 2512`.

### 1.2 The cause is arithmetic, not market conditions

`QuoteLadder.on_bar()` quotes the ladder off the **current** bar's close and then tests the fill
against the **same** bar's low/high. Whenever an entry is considered the strategy holds nothing, so
`inventory == 0` and:

```
reservation = bar.close
bid         = bar.close - spread/2        ->  bid < close
ask         = bar.close + spread/2        ->  ask > close
fill bid if bar.low  <= bid               ->  close <= close - spread/2   -> FALSE
fill ask if bar.high >= ask               ->  close >= close + spread/2   -> FALSE
```

On a close-only series `low == high == close`, so **both branches are unsatisfiable on every bar**,
and `spread >= min_spread > 0` makes the inequality strict. The runnable check
(`ql.diagnose_zero_trades`) instruments the reference's own `quote()` on every bar:

```
bars where an entry was considered : 2511
bars where BOTH sides unsatisfiable: 2511  (1.0000)
  close=2126.50 low=2126.50 bid=2125.854615 bid-low=-0.645385 | high=2126.50 ask=2127.145385 high-ask=-0.645385
```

The gap is **exactly half the ladder spread** (0.645385 = `spread/2`), so it is a constant positive
number that no price move can close. `assert bid < low` and `assert ask > high` on 100% of bars, in
`tests/test_fix_quote_ladder.py::test_zero_trades_is_arithmetic_not_market_conditions`.

**This is zero trades, not few trades.** `run_e2e` reports it as NOT MEASURED (`total_return: None`)
rather than `0.00%`, which is correct — a bot that never ran has no return, and reporting `0.0`
would read as "broke even".

### 1.3 The same code is also a same-bar look-ahead

The ladder is quoted at a price that is only known at the bar's **close**, and then claimed to have
been filled **inside that same bar**. Even on a series with intrabar range that is not a fill model;
it is a look-ahead. This matters because it means the defect is a defect of the strategy's
sequencing, not merely a limitation of the data feed.

---

## 2. The fix — a logic fix, not a tuning

`QuoteLadderFixed` (`src/mql5bots/respec/quote_ladder.py`) changes **one thing**: the ladder is
quoted from the last **COMPLETED** bar (`history[-1].close`) and the fill is observed against the
**current** bar. That is the correct sequencing — quote at *t*, observe at *t+1* — and it removes the
look-ahead.

**No numeric parameter changes.** `inventory_cap=5.0`, `min_spread=0.10`, `gamma=0.10`, `k=1.5` keep
the reference's values, and `QuoteLadder().params() == QuoteLadderFixed().params()` is asserted in
`test_the_fix_changes_no_parameter`.

```
| strategy           | trades | return | sharpe | maxDD  | PF     | PSR    | breaches |
| quote_ladder       |      0 | n/a    | n/a    | n/a    | n/a    | n/a    |        0 |
| quote_ladder_fixed |   1580 | 1.9819 | 3.7743 | 0.0106 | 2.6003 | 1.0000 |        0 |
```

`quote_ladder_fixed` is deliberately **not registered** in the fleet registry: it is a re-spec
candidate, not a new fleet bot.

The fix is also declared honestly as a **proxy**: on a close-only feed the fill test degrades to
"did the close cross my quote?", which is measurable — it is *not* a verified intrabar touch against
real bid/ask. `requires_intrabar_range` is therefore `False` on the fixed class.

---

## 3. The extractor is the gate (or the attribution means nothing)

`simulate()` mirrors `run_e2e`'s execution model (fill at the NEXT bar's open, stops checked against
low/high, one position at a time) so that the per-trade features can be recorded. With the cost set
to the same flat `spread` `run_e2e` uses, it must reproduce `run_e2e` **exactly**:

```
extractor == run_e2e : trades 1580/1580 match=True | return 1.981892 vs 1.981892 match=True
```

Asserted in `test_extractor_reproduces_run_e2e_exactly`. Cost is the **measured** model's mean,
**22.185 bps/side** (dccsignals WAVE_ENHANCE unit E6: *"mean 22.185 bps, median 18.923, max 77.128
— 4.44× the flat 5 bps baseline"*), **not** the flat 5 bps. Provenance, not a fitted value.

---

## 4. Attribution

Winners and losers are split on the trade's **net after the measured cost**. `auc` is
P(winner > loser); `None` = NOT MEASURED.

### 4.1 DEV 2019-01-01 … 2022-12-31, under the harness's own fill model

DEV: 486 trades, net −0.1950, sharpe −1.1832, maxDD 0.2076.

| feature | AUC | \|AUC−0.5\| | n_win | n_loss |
|---|---|---|---|---|
| **touch_dist_bps** | **0.7213** | **0.2213** | 180 | 306 |
| stop_dist_bps | 0.5341 | 0.0341 | 180 | 306 |
| sigma | 0.5337 | 0.0337 | 180 | 306 |
| sigma_bps | 0.5337 | 0.0337 | 180 | 306 |
| spread | 0.5337 | 0.0337 | 180 | 306 |
| reward_risk | 0.4673 | 0.0327 | 180 | 306 |
| ref | 0.4778 | 0.0222 | 180 | 306 |
| spread_bps | 0.5222 | 0.0222 | 180 | 306 |
| take_dist_bps | 0.5222 | 0.0222 | 180 | 306 |
| bar_move_bps | 0.5096 | 0.0096 | 180 | 306 |
| inventory | NOT MEASURED | — | 180 | 306 |

Exactly **one** feature clears the 0.10 bar: `touch_dist_bps` — how far, in bps of the reference
close, the bar had to travel past the last completed bar's close before reaching the quoted level.
It is knowable at the decision bar (`bar.low`/`bar.high` against `history[-1].close`) — no
look-ahead. Every other feature is within 0.034 of 0.5, i.e. noise. `inventory` has **no variation**
(it is 0 at every entry, see §9) and is therefore NOT MEASURED, never 0.5.

### 4.2 Why this attribution is not admissible — see §7

The separation above is computed on a net that §7 shows is a phantom. Under the realised fill model
the same feature still separates, but on **6 winners against 121 losers**:

| feature | AUC | \|AUC−0.5\| | n_win | n_loss |
|---|---|---|---|---|
| touch_dist_bps | 0.6171 | 0.1171 | 6 | 121 |
| reward_risk | 0.4050 | 0.0950 | 6 | 121 |
| sigma / sigma_bps / spread / stop_dist_bps | 0.5813 | 0.0813 | 6 | 121 |
| bar_move_bps | 0.4697 | 0.0303 | 6 | 121 |
| ref | 0.5152 | 0.0152 | 6 | 121 |
| spread_bps / take_dist_bps | 0.4848 | 0.0152 | 6 | 121 |
| inventory | NOT MEASURED | — | 6 | 121 |

---

## 5. The pre-registered re-spec

**Rule (frozen before the TEST window was read):**

> quote the ladder from the last COMPLETED bar (`history[-1].close`) and observe the fill against
> the current bar; enter only when the touch distance to the quoted level is **≥ 68.95 bps** of the
> reference close.

`params = {"min_touch_bps": 68.95}`. The threshold was chosen on DEV, from a sweep of 8 thresholds
(the no-filter baseline plus the 20th…90th percentiles of DEV `touch_dist_bps`), **maximising the DEV
net under the realised fill model** — i.e. the sweep itself was run on the model §7 justifies, before
any TEST read. `ReSpec.test_result()` refuses to answer until the rule is frozen, and the DEV/TEST
windows are non-overlapping, so the banned defect cannot be expressed through this API.

DEV threshold sweep (realised model — note it is flat, which is itself a finding):

| min_touch_bps | trades | DEV net | DEV sharpe | maxDD |
|---|---|---|---|---|
| 0.00 | 127 | −0.2014 | −4.4506 | 0.2014 |
| 29.53 | 134 | −0.2015 | −4.5035 | 0.2015 |
| 60.67 | 118 | −0.2015 | −3.2717 | 0.2015 |
| **68.95** | **132** | **−0.2001** | **−2.9561** | **0.2001** |
| 81.62 | 126 | −0.2013 | −2.9531 | 0.2013 |
| 96.62 | 128 | −0.2003 | −3.1015 | 0.2003 |
| 121.06 | 125 | −0.2018 | −3.2286 | 0.2018 |
| 155.49 | 123 | −0.2012 | −3.0104 | 0.2012 |

No threshold escapes −20.0%: under the realised model the entry filter has **no effect on the
outcome**, because the loss is not driven by entry selection at all.

**Search effort:** 9 configurations scored on DEV (1 fix + 8 thresholds).
`deflated_haircut(9) = 1.6988` — a penalty on the DEV Sharpe, not a claim.

**Record on disk:** `out/wave_fix/F6_quote_ladder_respec.json` (also rebuildable via
`mql5bots.respec.quote_ladder.build_frozen_record()`), containing the rule, params, attribution,
DEV and TEST results under **both** fill models, the diagnosis, the controls, and this disclosure.

| | DEV 2019-2022 | TEST 2023-2024 |
|---|---|---|
| **realised model, frozen rule** — trades | 132 | 102 |
| realised model, net | −0.2001 | −0.2005 |
| realised model, sharpe | −2.9561 | −6.3837 |
| realised model, yearly | {2019: −983.42, 2020: −1017.85} | {2023: −1851.91, 2024: −153.21} |
| realised model, gate | False | **False** |
| harness fill model, frozen rule — trades | (not scored on DEV) | 169 |
| harness fill model, frozen rule — net | — | **+0.1156** |
| harness fill model, gate | — | **True** |
| harness fill model, **unfiltered** fixed ladder — net | −0.1950 (486 tr) | — |

---

## 6. The gate — both readings, and which one is recorded

The gate, per the brief: on TEST, at least 4 of 6 years positive (or the same fraction for a shorter
window — here `ceil(2 × 4/6) = 2` of 2), concentration below the fleet's 100%, and **a positive
realised net after the measured cost**.

**Reading A — the harness's own fill model (`harness.evaluate.run_e2e`, mirrored exactly):**

```
TEST trades=169 net=0.1156 sharpe=1.5406
yearly={2023: 671.61, 2024: 484.25} concentration=0.0614
gate: years 2/2 ok=True | conc<1 ok=True | net>0 ok=True -> PASSED=True
```

By this reading the re-spec **passes**. If that were the end of it, this unit would report a win and
port to MQL5.

**Reading B — the realised net:**

```
TEST trades=102 net=-0.2005 sharpe=-6.3837 maxDD=0.2005
yearly={2023: -1851.91, 2024: -153.21} concentration=0.2508
gate: years 0/2 (need 2) ok=False | conc<1 ok=True | net>0 ok=False -> PASSED=False
```

§7 shows Reading A is not a realised net. The gate's own wording requires a **realised** net, so
Reading B is what is recorded (`test_result().gate_passed is False`). Both readings are in the
record; the harness number is not hidden.

---

## 7. The falsification — why the passing reading is not admissible

### 7.1 A long cannot profit by hitting its stop

`run_e2e` exits at `pos.stop` whenever the bar's low/high reaches it, **without checking that the
fill was on the correct side of the stop**. When the fill gapped *past* the stop, the model books
`stop − entry` — a gain on a losing trade.

**Minimal reproducer** (`tests/test_fix_quote_ladder.py`, probe `_GapBuyProbe`): a 4-bar flat series
`100, 50, 50, 50`; the probe emits one long with `stop = 60.0`; `run_e2e` fills it at the next open
of `50.0`.

```
run_e2e        : 1 trade, pnl = +9.70   <- entered at 50, "stopped out at 60", booked a GAIN
strict model   : 1 trade, net = -0.60   <- stopped at the market: zero price move, both cost legs
```

### 7.2 The phantom is the whole of the harness-model profit on TEST

```
TEST harness model phantom-stop: stop_exits=138, stop_exits_that_won=85,
                                phantom_net=+2876.70, total_net=+1155.86,
                                phantom_share_of_net = 2.4888  (248.9%)
```

**85 of 138 "stop" exits are winners**, and the phantom gains (+2,876.70) exceed the entire reported
net (+1,155.86). The +11.56% is manufactured by the fill model.

### 7.3 Controls — a market-neutral rule must not beat a coin

| control (DEV) | trades | net | sharpe |
|---|---|---|---|
| loose (harness fill model) | 486 | −0.1950 | −1.1832 |
| REALISED (strict stop) | 127 | −0.2014 | −4.4506 |
| reversed series, loose | 624 | −0.1083 | −0.4658 |
| reversed series, REALISED | 93 | −0.2008 | −3.0335 |
| **zero-drift GBM, loose** | 640 | **+0.1435** | +1.1111 |
| zero-drift GBM, REALISED | 126 | −0.2003 | −3.9386 |

| control (TEST) | trades | net | sharpe |
|---|---|---|---|
| **reversed series, loose** | 174 | **+0.1404** | +1.7653 |
| reversed series, REALISED | 78 | −0.2016 | −5.2213 |
| **zero-drift GBM, loose** | 192 | **+0.0229** | +0.4429 |
| zero-drift GBM, REALISED | 107 | −0.2003 | −6.7164 |

The zero-drift GBM is a deterministic GBM series with the **same realised daily volatility** and
**no drift**. The reversed series is the same real SP500 series with time running backwards. A
spread-capture rule must earn nothing on either. Under the harness's model it earns money on both;
under the realised model it loses on both. **The harness-model profit is an artifact of the fill
model, not an edge.**

These controls were run on DEV **before** the freeze (§4-§5 of the run) and on TEST **after** the
single TEST read, where they are post-hoc falsification and are **never** used to re-tune anything.

### 7.4 The realised result is a ruin, not a full-horizon expectancy

Both realised runs are bounded by the fleet's **own** 20% drawdown limit:

```
DEV realised  : first bar at >= 20% drawdown = index 216 of 1008; min_equity 7985.78 of 10000
TEST realised : first bar at >= 20% drawdown = index 275 of 502;  min_equity 7994.89 of 10000
```

`gate.hard_gate()` returns `hold` once drawdown reaches `max_drawdown`, so trading **stops** and the
equity curve is flat thereafter. `−20.05%` on TEST is therefore a **ruin outcome**, not the
strategy's unconstrained expectancy — the bot breaches its own hard risk limit within the window.
That is a stronger statement against it than the raw number, and it is why every realised control run
lands at −20.0%.

---

## 8. Verdict

```
ReSpec VERDICT (derived, never declared): still-losing
dev =Result(total_return=-0.200127, sharpe=-2.956121, gate_passed=False)
test=Result(total_return=-0.200511, sharpe=-6.383654, gate_passed=False)
```

`ReSpec.verdict()` is derived from the measurements; the record cannot claim a win from a losing
out-of-sample result, and it does not. The zero-trade **logic defect is fixed** — the bot fires, on
the exact series it could not trade before — but the re-spec **does not clear the gate on the
realised net**, and the one admissible reading that did clear it is a fill-model artifact.

**`Apex_QuoteLadder` stays WITHHELD.** Its measured reason: *after the zero-trade logic defect is
fixed, the realised net is −20.05% on TEST, 0 of 2 years positive; the bot reaches its own 20%
drawdown limit and halts. The +11.56% the harness reports is a phantom: 85 of 138 stop exits are
winners, and a zero-drift random walk profits under the same model.*

**MQL5 port: NOT DONE.** The brief permits it only if the re-spec clears the gate. It does not.

---

## 9. Defects found elsewhere — reported, not repaired

I did not edit a file I do not own. Both of these are in the **frozen** harness, which this unit does
not own, and both are surfaced with a reproducer instead.

**9.1 `harness/evaluate.py` — the stop-fill model pays you for a gap (reproducer in §7.1).**
`run_e2e` lines ~206-222 exit at `pos.stop` on `bar.low <= pos.stop` (long) with no check that
`pos.stop < pos.entry`. Every fleet bot that enters after a move and places its stop off a
pre-move reference is therefore credited with phantom gains. On this unit's TEST window those
phantom gains are 248.9% of the reported net. **Suggested fix for whoever owns the file:** treat a
fill already beyond its stop as an immediate market exit at the fill (both cost legs paid), which is
what `simulate(..., strict_stop=True)` implements here.

**9.2 `src/mql5bots/quote_ladder.py` — the ladder's adverse-selection term is dimensionally
inconsistent.** `half = 0.5 * (gamma·sigma²·horizon + (2/gamma)·ln(1 + gamma/k))` adds a
**price-scale variance term** to a **dimensionless number**. With the reference defaults
`gamma=0.10, k=1.5` the second term is a constant **1.290770**, and it is added to dollars:

```
quoted spread (median, DEV realised run, price units) = 1.290773
(2/gamma)*ln(1+gamma/k)                               = 1.290770
same constant as a % of a EURUSD 1.10 price           = 117.3%
```

The quoted spread is **the dimensionless constant**, to six figures — the variance term
(`gamma·sigma²·horizon` ≈ 5e-6) contributes nothing at this scale. On SP500 at ~3,000 that is
4.47 bps and harmless; on EURUSD it would quote a **117% spread**. This is the "threshold compared
against the wrong units" candidate from the brief. It is **not** the cause of the zero trades
(§1.2 is), and correcting it changes the quoted spread — a design change that needs its own
pre-registration, so it is left alone here.

**Related geometry, measured on the DEV realised run (medians):** `take_dist = 2.2348 bps` against
`stop_dist = 76.1883 bps` — a reward:risk of **1 : 33.0**. The take sits at the opposite ladder side
(half the quoted spread) while the stop sits a full sigma away (`sigma = 73.8037 bps`). That
asymmetry is the mechanism behind the −20% ruin: a spread-sized target against a volatility-sized
stop.

**9.3 `mql5/Apex_QuoteLadder.mq5` — inconsistent bar indices in the fill test (observed, not
changed).** `OnTick` takes `high = iHigh(_Symbol, PERIOD_CURRENT, 1)` (last **closed** bar) but
`low = iLow(_Symbol, PERIOD_CURRENT, 0)` (the **forming** bar), while its own comment says "last
CLOSED bar: the forming bar is inside the range it is tested against". The two ends of the tested
range come from different bars. Not repaired: the port was not authorised (§8). The EA's
`MarginCapLots()` defect note in its header (risk-sized entries refused for want of margin → 0
trades) is a *different* zero-trade cause that belongs to the compiled artifact, not to the Python
reference measured here; it is documented in the EA and is not re-opened by this unit.

---

## 10. What this unit did NOT do

- **No MQL5 port.** The re-spec did not clear the gate.
- **No `.ex5` execution, no Strategy Tester run, no intrabar data.** No claim is made about how the
  EA behaves in the tester.
- **No edit to a tested/frozen module.** `harness/evaluate.py`, `harness/fix_contract.py`,
  `harness/feature_separation.py` and `src/mql5bots/quote_ladder.py` are untouched.
- **No tuning on the TEST window.** The TEST window was read once, after the freeze; the controls
  run afterwards were not used to change anything.
- **No invented result.** Where a measurement was impossible it is `None`, not `0.0`.

---

## 11. Evidence boundary — what was RUN vs what was READ

**RUN on this host:** the reference and the fixed strategy over 2,512 real FRED SP500 daily bars;
the zero-trade probe over all 2,511 entry-eligible bars; the per-trade extractor, cross-checked
against `run_e2e` to 1e-9; the DEV attribution and threshold sweep; the frozen rule on DEV then
TEST; four control runs (reversed series × 2 windows, zero-drift GBM × 2 windows) under two fill
models; 26 unit tests; the full repo suite (1653 passed, 6 skipped, 1 xfailed).

**READ, not run:** the FRED CSV is a *downloaded* real price series — it is real market data, but it
is a **one-value-per-day index close**, so every bar is flat and the fill model is a **close-cross
proxy**, not a verified intrabar touch. The measured cost is the **documented** mean (22.185 bps at
$1M notional) from the dccsignals cost model; that model's size-aware per-symbol path needs an ADV
that FRED's index series does not carry, so the mean is substituted as a **flat 22.185 bps/side**
and the substitution is stated rather than hidden.

**Known limits, stated not hidden:**
- The `touch_dist_bps` attribution is measured on a net §7 shows to be a phantom; under the realised
  model it rests on 6 winners.
- The realised nets (−20.0% everywhere) are bounded by the fleet's own 20% drawdown halt, so they
  measure *ruin*, not unconstrained expectancy.
- The GBM control is a synthetic lognormal series, not a market; it is a falsification instrument,
  not evidence about any instrument.
- FRED SP500 is an index close, not a tradable quote; no spread, no depth, no queue position.

---

## 12. Reproduce

```bash
cd ~/knowledge/mql5-bots
curl -sS 'https://fred.stlouisfed.org/graph/fredgraph.csv?id=SP500' -o out/data/sp500_fred.csv

# the whole protocol: diagnosis, fix, attribution, sweep, freeze, DEV, TEST, controls
PYTHONPATH="$PWD/src:$PWD" .venv/bin/python -m mql5bots.respec.quote_ladder

# the same, plus the record the fan-in unit (V1) reads
PYTHONPATH="$PWD/src:$PWD" .venv/bin/python -c \
  "from mql5bots.respec.quote_ladder import write_record_json; print(write_record_json())"

# the 26 contract tests for this unit
.venv/bin/python -m pytest tests/test_fix_quote_ladder.py

# the harness stop-fill reproducer alone
.venv/bin/python -m pytest tests/test_fix_quote_ladder.py \
  -k phantom_profit_when_the_fill_gaps
```

Artifacts: `out/wave_fix/F6_quote_ladder_respec.json` (the record),
`out/wave_fix/F6_quote_ladder_run.txt` (the full run transcript).
