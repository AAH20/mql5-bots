# FIX — Apex_SessionBreak (EURUSD): attribution, pre-registered re-spec, honest verdict

**Unit:** F4 of `WAVE_FIX`.
**Owns:** `mql5/Apex_SessionBreak.mq5` · `src/mql5bots/respec/session_break.py` ·
`docs/FIX_Apex_SessionBreak.md` · `tests/test_fix_session_break.py`.
**Grounding:** every number below came from a command run on this host; §10 lists them. Nothing is
estimated, and `NOT MEASURED` is never rendered as `0.0`.

---

## 0. The timeframe deviation — stated first, never buried

The bot's **spec timeframe is M15**. **M15 history is UNAVAILABLE on this host.** The archived
grid — and therefore every number in this report — is **EURUSD H1**.

> **This is a LABELLED DEVIATION. It is NOT the designed experiment, and no result below may be
> reported as one.** An H1 opening-range breakout is not the M15 construction the spec describes:
> a 3-bar opening range is 3 hours here and 45 minutes in the design.

The EA source on disk is itself H1 (`CopyHigh(_Symbol, PERIOD_H1, …)`, `iTime(_Symbol, PERIOD_H1,
1)`), so the deviation is baked into the artifact as well as the test.

---

## 1. What was measured — the mechanism, counted from the deals

21 deals over 6 years, read from the archived reports' own Deals tables:

| | count | net (USD) |
|---|---:|---:|
| entries (`in` deals) | 21 | — |
| exits by **stop** (`sl …`) | 15 | **−221.12** (realised) |
| exits by **time stop** (strategy) | **0** | — |
| exits at the **tester boundary** (`end of test`) | 6 | **+796.64** (carried) |
| **reported** net (what the grid prints) | | **+575.52** |

**+575.52 is a boundary carry sitting on a −221.12 realised loss.** The fleet headline is real as a
number and false as a result.

### 1.1 The logic defect that produces the tiny sample

`mql5/Apex_SessionBreak.mq5` ships a time stop — `InpHoldBars = 6` — and its own comment says the
time stop "must be able to fire WHILE positioned". **It never fired: 0 of 21 exits are a
strategy close.** Every exit is either a stop-loss hit (15) or the tester closing the position at
the window boundary (6).

The consequence is mechanical, and it is why the bot makes **1–3 trades a year**:

1. A position opens in the **first two weeks of January** and its stop is not hit.
2. Nothing else closes it — no time stop, no take profit, no opposite signal.
3. While it is open, `OnTick` returns at `if(CountOwnPositions() > 0)`, so **no further signal is
   ever evaluated**.
4. The position is carried to `end of test` in December, and the year's P&L is a mark-to-market at
   an arbitrary calendar date.

This is fix class 1 of the brief — *a bot that does not fire is broken, not unlucky* — and it is the
root cause of the sample being too small to attribute. **A re-spec of this bot measures the broken
exit, not the entry.**

### 1.2 The winners are not trades the strategy won

All 21 entries are in early January. Exactly **3 are winners**, and all three are the
**boundary-carried** position, all three entered **outside the EA's own session window `[8, 16)`**:

| year | entry | hour | exit | P&L | outcome |
|---|---|---:|---|---:|---|
| 2020 | 01-02 17:00 | 17 | `end of test` | **+876.53** | WIN (carried) |
| 2021 | 01-04 17:00 | 17 | `end of test` | **+648.69** | WIN (carried) |
| 2023 | 01-05 21:00 | 21 | `end of test` | **+378.47** | WIN (carried) |

The 13 entries **inside** the session window `[8, 16)` are **13 losses**. The bot's entire reported
profit comes from entries its own clock contract says should not exist.

---

## 2. The attribution table

`separation()` is the frozen `harness/feature_separation.separation` — never re-implemented. `auc`
is P(winner > loser); **`NOT MEASURED` means the statistic is undefined (a single-class sample or a
feature with no variation), and is never rendered as 0.5.**

### 2.1 DEV 2019–2022, **realised book** (the measurement rule in force: carried ≠ profit)

**n = 12, winners = 0.** The sample is single-class, so **every feature is `NOT MEASURED`**:

| feature | AUC | n_win | n_loss |
|---|---|---:|---:|
| hour_of_entry | NOT MEASURED | 0 | 12 |
| weekday | NOT MEASURED | 0 | 12 |
| session_offset | NOT MEASURED | 0 | 12 |
| atr_at_entry_bps | NOT MEASURED | 0 | 11 |
| opening_range_width_bps | NOT MEASURED | 0 | 12 |
| trend_alignment | NOT MEASURED | 0 | 11 |
| entry_price | NOT MEASURED | 0 | 12 |
| is_long | NOT MEASURED | 0 | 12 |

**On the realised book the bot has no winners to separate on.** That is the honest headline of the
attribution.

### 2.2 DEV 2019–2022, full book (boundary carries counted as "wins" — for comparison only)

**n = 16, winners = 2** (both are carries):

| feature | AUC | n_win | n_loss |
|---|---|---:|---:|
| hour_of_entry | **0.893** | 2 | 14 |
| session_offset | **0.893** | 2 | 14 |
| atr_at_entry_bps | 0.577 | 2 | 13 |
| is_long | 0.500 | 2 | 14 |
| entry_price | 0.464 | 2 | 14 |
| trend_alignment | 0.458 | 2 | 12 |
| opening_range_width_bps | 0.429 | 2 | 14 |
| weekday | 0.411 | 2 | 14 |

### 2.3 TEST 2023–2024, full book

**n = 5, winners = 1.** Every AUC here is computed from **one** winner:

| feature | AUC | n_win | n_loss |
|---|---|---:|---:|
| hour_of_entry | 1.000 | 1 | 4 |
| session_offset | 1.000 | 1 | 4 |
| weekday | 0.875 | 1 | 4 |
| is_long | 0.875 | 1 | 4 |
| atr_at_entry_bps | 0.750 | 1 | 4 |
| opening_range_width_bps | 0.625 | 1 | 4 |
| trend_alignment | 0.125 | 1 | 4 |
| entry_price | 0.000 | 1 | 4 |

### 2.4 The power caveat, stated plainly

The full-book sample is **16 trades with 2 winners (DEV)** and **5 trades with 1 winner (TEST)**. An
AUC on **n_win = 1 or 2** carries essentially **no power**: `0.893` is 2 winners out of 16, and
`1.000` is 1 winner out of 5. The programme's own rule is that a feature which "separates" on
`n < 30` should not be trusted, and both books are far below that.

---

## 3. Why the only apparent separation is an artifact

`hour_of_entry` clears the `|AUC − 0.5| ≥ 0.10` trigger on the DEV full book (0.893). It is not
edge, and three independent facts say so:

1. **The winners are the carries.** All 3 winners are `end of test` positions. The feature
   separates *carried* from *stopped* trades, not *profitable* from *unprofitable* ones — and under
   the programme's own F1 rule a carried deal is not profit.
2. **It separates by *not stopping*.** The mechanism in §1.1 is what makes a position carried, and
   the entry hour is a proxy for it. A rule that "predicts" which position the broken exit will
   carry is fitting the exit defect.
3. **`atr_at_entry` can never separate by construction.** The EA's stop distance is
   `InpAtrMult × ATR`, and a carried position has **no stop** — so ATR is unmeasurable for exactly
   the winners. The feature and the label are mechanically linked.

On the **realised** book — the book the brief requires — the separation is `NOT MEASURED` for every
feature, because there are no winners.

---

## 4. The pre-registered re-spec (the ReSpec record)

`harness/fix_contract.ReSpec` was used, never re-implemented. The rule was **frozen before the test
window was read**; `test_result()` refuses to return anything for an unfrozen rule, and the windows
do not overlap.

```
bot_id      : Apex_SessionBreak
dev         : 2019-01-01 .. 2022-12-31
test        : 2023-01-01 .. 2024-12-31
rule        : enter only when the entry bar's hour-of-day >= 16
              (motivated by the ONE feature that separates on DEV: hour_of_entry, AUC 0.893)
params      : {"min_entry_hour": 16.0}
attribution : {"separation": {hour_of_entry: {auc: 0.893, n_win: 2, n_loss: 14}, ...},
               "n_dev_trades": 16, "realized_only": true}
```

The rule is a **clock filter on entries** — the only kind of re-spec a separation in
`hour_of_entry` can motivate. It was fixed at `16` before TEST was read, and TEST was read **once**.

| window | kept | realised | realised net | positive realised years | concentration | gate |
|---|---:|---:|---:|---|---|---|
| DEV | 5 | 1 | **−9.80** | 0 / 4 (need 3) | NOT MEASURED | **FAIL** |
| TEST | 3 | 1 | **−19.68** | 0 / 2 (need 2) | NOT MEASURED | **FAIL** |

**`ReSpec.verdict()` (derived, never declared): `still-losing`.**

The re-spec keeps the *right* trades (it selects the carried winners on DEV) and still **fails**: on
the realised book the filter retains **one** realised trade per window, both losses, with **no
realised winner anywhere** — so concentration is a **refusal**, not a pass. There is nothing here to
pass a gate with.

---

## 5. The gate

WAVE_FIX_BRIEF: a re-spec clears the gate only if, on the TEST window, (a) ≥ 4 of 6 years positive —
or the equivalent, here `ceil(4/6 × 2) = 2` of 2 — **and** (b) concentration below the fleet's 100%,
**and** (c) a positive realised net after cost.

| condition | TEST | result |
|---|---|---|
| positive realised years | 0 of 2 (need 2) | **FAIL** |
| concentration | NOT MEASURED — no realised winner | **REFUSAL** (not a pass) |
| realised net | −19.68 USD | **FAIL** |

**Gate: FAIL on every condition.** The bot as archived also fails all three (TEST realised −78.40,
0 of 2 positive years, no realised winner).

**MQL5 port: NOT DONE.** The brief ports the EA only if the re-spec clears the gate; it does not.
`mql5/Apex_SessionBreak.mq5` is unchanged by this unit.

### 5.1 Cost model

The archived reports are **1-minute-OHLC** (`Ticks: ~1.46M/year`), so the broker's spread is **already
in every fill**; adding the measured model on top would double-count. It is therefore applied as a
labelled **stress** only, at the measured mean **22.2 bps per side** on traded notional:

| window | realised net (as archived) | realised net @ 22.2 bps/side |
|---|---:|---:|
| DEV | −142.72 | −573.41 |
| TEST | −78.40 | −192.45 |

The conclusion is unchanged, and the realised book is negative under both conventions.

---

## 6. Defects and leads reported elsewhere (not repaired — not my files)

1. **`tools/mql5_concentration_fix.parse_report` reads only `out` rows.** It therefore cannot expose
   any entry-side field, and a caller needing entry time/price/side must re-parse the table. F4
   parses the `in` rows locally. *Reproducer:* `parse_report(...).trades` carries
   `profit/commission/swap/comment` and nothing about the entry deal.
2. **The EA's time stop is dead code in the artifact.** `InpHoldBars` exists in the source and in
   every report's Inputs line, and 0 of 21 exits is a time stop. The unit that owns the EA should
   determine why (the early `return` under `CountOwnPositions() > 0` is the prime suspect, but the
   root cause was **not** established here and is **not** claimed).
3. **The bar-derived ATR does not reproduce the EA's own stop distance.** Implied
   `ATR = |signal_close − stop| / InpAtrMult` matches a bar-derived `ATR(14)` in only **2 of 15**
   realized trades, so `atr_at_entry_bps` in §2 is a **volatility PROXY at entry, not the EA's
   value**. Reported, not hidden.
4. **Deal-table lead: two entries before the first exit in 5 of 6 years.** The 2019 deals are
   `sell in 15:00`, `buy in 20:00`, `buy out` (Jan 7), `sell out` (Dec 30) — two positions open at
   once. The EA source returns early whenever an own position is open, and the report's own minimum
   **Margin Level 121.54%** is consistent with a **single** 0.07-lot position, not two. The source
   as written does not predict this table. **A lead requiring a tester re-run; it does not change
   any verdict above.**

---

## 7. Evidence boundary — what was RUN vs what was READ

- **RUN on this host:** the `.hcc` M1 reader and H1 resampling over the real EURUSD history; the
  report/Deal parser over the 6 archived reports; the feature join; the frozen `separation()`,
  `ReSpec` and `concentration()`; the filter evaluation; the 14-test contract
  (`tests/test_fix_session_break.py`, all pass).
- **NOT RUN:** no EA was compiled, no Strategy Tester grid was started, no M15 data was read
  (unavailable), and **no market data was fetched** — the bars are the terminal's own history.
- **VALIDATED:** the H1 bars reproduce the report's fills to the tick
  (`2022-01-03 12:00` bar opens at **1.13518**; the report's own buy entry is **1.13519**), so the
  entry-bar join is anchored on real prices, not inferred.
- **NOT ESTABLISHED:** why the time stop never fires; why 5 of 6 years show two concurrent entries;
  the M15 behaviour. Each is named above as a lead, not a finding.

## 8. Disclosure (required)

**No window here is virgin.** Both the DEV window (2019–2022) and the TEST window (2023–2024) have
been read before, by earlier waves; the archived reports and the fleet's headline `+575.52` were
already published in `docs/WAVE2_REALTICK_RESULTS.md`. The DEV/TEST split is therefore a
**discipline** — freeze the rule before reading TEST, then read TEST once — and **not** a claim of
uncontaminated out-of-sample data. A reader must not infer a clean split.

## 9. Verdict

> **`not-fixable-this-way`.**
>
> 1. On the realised book — the book the brief requires — DEV has **0 winners in 12 trades**, so
>    **no feature separates anything** (`NOT MEASURED`, never 0.5).
> 2. The one full-book "separation" (`hour_of_entry`, AUC 0.893) is an artifact: the winners are the
>    **boundary carries**, and they are carried because the EA's **time stop never fires**.
> 3. The pre-registered re-spec that the trigger demands was still **frozen and evaluated once**;
>    it fails the gate on every condition and the derived verdict is **`still-losing`**.
> 4. No MQL5 port: the gate is not cleared.
>
> The honest conclusion is that this bot cannot be fixed by re-speccing an entry feature, because
> **the exit is broken and the sample is too small to attribute**. Fix the exit first; only then is
> an entry re-spec measurable at all.

## 10. Reproduce

```bash
cd ~/knowledge/mql5-bots

# the attribution + re-spec report (needs the MT5 terminal history + the archived reports)
PYTHONPATH=src:. /usr/bin/python3 -m mql5bots.respec.session_break
PYTHONPATH=src:. /usr/bin/python3 -m mql5bots.respec.session_break --json

# the exit-comment census (15 sl / 6 end of test / 0 time stop)
python3 - <<'PY'
import re, html, glob
for f in sorted(glob.glob('docs/multi_year_sessionbreak/*.htm')):
    raw = open(f, 'rb').read()
    t = raw.decode('utf-16') if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else raw.decode('utf-8','replace')
    d = t.find('>Deals<')
    for row in re.findall(r'<tr[^>]*align=right>(.*?)</tr>', t[d:], re.S):
        c = [html.unescape(re.sub(r'<[^>]+>', '', x)).strip() for x in re.findall(r'<td[^>]*>(.*?)</td>', row, re.S)]
        if len(c) >= 13 and c[4] == 'out':
            print(f.split('/')[-1], c[0], repr(c[12]))
PY

# the contract
/usr/bin/python3 -m pytest tests/test_fix_session_break.py
```
