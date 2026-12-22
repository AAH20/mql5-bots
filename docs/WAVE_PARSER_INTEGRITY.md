# Parser integrity: three defects, one of them mine

Continuation of WAVE_PAIRS, 2026-10-20. No strategy was re-tuned and no window was re-opened.
Every change here is to the code that READS a result, not to the rule that produced it.

---

## 1. The symbol guard existed and nothing called it — my own defect

`parse_report_checked()` was written, tested against the real fixtures, and demonstrated refusing
both GoldTrend reports. It then did nothing, because **every scored call site still called the
unchecked `parse_report`**:

```
265: def parse_report_checked(...)      <- the guard
439:     parse_report(p)                <- unchecked
484:     r.update(parse_report(...))    <- unchecked
910:     rec.update(parse_report(...))  <- unchecked
970:     rec.update(parse_report(...))  <- unchecked
```

This is the same shape as the other three defects in this session — `_deal_symbols`'s unused
docstring, the dropped `wineserver` teardown, the immutability guard filed instead of fixed — and
**this time I was the author of it.** Writing a guard and not wiring it is indistinguishable from
not having one, except that it looks like coverage.

**Fixed at the scored boundary.** `_checked_refresh()` re-reads a report through the guard and
labels a refusal:

| guard verdict | record status | `net_profit` |
|---|---|---|
| `OK` | `REPORT` | kept |
| `SYMBOL_MISMATCH` | `NOT_MEASURED_SYMBOL_MISMATCH` | **`None`** |
| `NO_DEAL_EVIDENCE` | `NOT_MEASURED_NO_DEAL_EVIDENCE` | **`None`** |

**A name collision surfaced during the fix.** The guard originally set `status = "OK"` — the same
key the record uses for `REPORT` / `NOT_MEASURED_*`. Wiring it in silently renamed a delivered
record's state from `REPORT` to `OK`. The guard now owns `symbol_check` and the caller maps it.
*A guard that overwrites the field it is judging is worse than no guard.*

Pinned by `tests/test_pair_report_symbol_match.py` (9 tests), including a static assertion that
`parse_report(` does not appear inside `aggregate()`.

---

## 2. The `.hcc` reader returned every day twice — and the duplicate was the DAY TOTAL

`parse_hcc_m1` scans for 60-byte records and keeps every run it finds. **The `.hcc` carries a
DAY-AGGREGATE record beside the M1 records** — at 00:00 it writes open, *session high*, *session
low*, close — and the reader treated that day total as a one-minute bar.

`2015-01-15` from `USDCHF/2015.hcc` shows both records at the same timestamp:

```
1421280000  o=1.01853 h=1.02197 l=0.81889 c=0.89031   <- the DAY: open, session high/low, close
1421280000  o=1.01853 h=1.01853 l=1.01841 c=1.01853   <- the real 00:00 M1 bar
```

**Measured on `USDCHF/2015.hcc`:**

| quantity | value |
|---|---:|
| rows returned | **735,878** |
| unique timestamps | **367,764** |
| duplicates | **368,114 — exactly half** |
| 2015-01-15 bars | **2,378** (a trading day holds ~1,188) |
| largest "bar" | **2,030.8 pips at 00:00** — the day total read as one minute |
| the real bar | **694.9 pips at 11:56** |

**Fix: one record per timestamp, keeping the TIGHTER range** — which is what identifies the
day-aggregate, since the day always spans more than any minute inside it. After the fix the reader
returns **1,188** bars for 2015-01-15 with a largest bar of **694.9 pips at 11:56**, reproducing
T3's independent measurement exactly.

**The tiebreak is load-bearing and was justified, not chosen for a nicer number.** It alone swings
the Python port by 637 points, so it was tested against the only ground truth available — the
terminal's own H1 export:

| variant | disagreeing with the terminal's H1 | port OFF | port ON |
|---|---:|---:|---:|
| raw (pre-dedupe) | **1,222** | −22.04 | +160.42 |
| dedupe, first-seen | **1,221** — corruption remains | −22.04 | +158.20 |
| **dedupe, tightest** | **0** | **+115.67** | **−477.21** |

**First-seen keeps the day-aggregate; tightest removes it.** The rule is the one that reproduces
the terminal's own series bar for bar, and the large move in the port's numbers is the correction
working.

**BLAST RADIUS, measured rather than assumed:**

| symbol | year | rows | unique | duplicates |
|---|---|---:|---:|---:|
| EURUSD | 2004 | 373,281 | 373,281 | **0** |
| EURUSD | 2015 | 371,145 | 370,971 | 174 (0.05 %) |
| EURUSD | 2024 | 376,663 | 373,249 | 3,414 (0.9 %) |
| USDCHF | 2004 | 371,052 | 371,052 | **0** |
| USDCHF | 2015 | 735,878 | 367,764 | **50 %** |
| USDCHF | 2024 | 388,420 | 373,086 | 15,334 (4.1 %) |

**Prior results are not invalidated but were not clean:** EURUSD ran with 0–0.9 % duplicated
bars. The error is small enough not to move a verdict built on a 28-year window, and it is stated
rather than smoothed over. Any future run is exact.

**The band's lower bound was doing alignment work, not just filtering data.** Widening it from
2016-01-01 to 1985-01-01 let pre-2016 byte offsets qualify as record starts and made the
duplication *worse*; deduplication, not a wider window, is the fix that works.

---

## 3. A symbol the reader cannot read returned an empty series

The price band is EURUSD's (`0.5 .. 2.0`). **GBPJPY trades at ~100–150**, so every GBPJPY `.hcc`
parsed to **zero rows on a 3 MB file** — and the caller received `[]`.

An empty series reads downstream as *"this symbol has no history"* when the truth is *"this reader
cannot read this file."* The module's own docstring already promised the opposite: *"never an
empty series pretending to be data."*

**Fix:** `HccUnreadable(ValueError)` is raised when a file over 1 MB parses to zero records,
naming the price band as the reason. Silence is replaced with a statement.

---

## 4. The consequence: a 39 % ATR inflation across every port

The duplication was not a bookkeeping bug. `session_break.load_h1_bars` resamples the M1 `.hcc`
into H1, and **every Python port in this fleet reads its ATR from that series.** The terminal's own
H1 chart is exported to `respec/data/eurusd_h1_bars.csv`, so the two can be compared bar for bar —
and `f3_session_break.bar_series_finding()` exists to make exactly that comparison.

| measure | before the dedupe | after |
|---|---:|---:|
| bars disagreeing with the terminal's own H1 export | **1,222 of 37,320** | **0 of 43,524** |
| hours of the disagreeing bars | `{0}` — every one at midnight | `{}` |
| worst single-bar disagreement | **248.1 pips** | **0.0** |
| port's 14-bar ATR vs the EA's own ATR | **1.39×** | **1.0757×** |
| trimmed-window correction | 1.00 (reproduced the EA to 0.6 %) | **0.9213 — now OVER-corrects** |

**The 39 % ATR inflation was the parser defect, not a modelling difference.**
The misaligned record's high and low were taken from the whole session, so the 00:00 bar injected a
spurious true range into every ATR window that contained one — and the "trim the largest true
range" correction that reproduced the EA's ATR was compensating for that artefact.

**After the fix there is nothing to trim**, so that correction now over-corrects to 0.9213. Both
readings are recorded rather than retuned: the honest statement is that the port's ATR sits 7.6 %
above the EA's for reasons unrelated to corruption, and the trim is no longer the right instrument.

### Blast radius, verified field by field — and it is NARROWER than it looks

I first claimed this invalidated every recorded result. **It does not, and here is the measurement
that says so:**

| record field | source | affected? |
|---|---|---|
| `windows_net`, `per_year`, `decomposition`, `transition`, `gates` | **tester report directories** (`PRE_SUBDIR`/`POST_SUBDIR`) | **NO** — the tester read its own M1 history, not this parser |
| `path_analysis` | bars | **NO, measured bit-identical** — it uses only hours 08–21, and the corruption was entirely at hour 00 |
| `volatility_mechanism`, `matched_volatility_control` | `pairs` only | **NO** |
| `tester_evidence` | the reports' own tick/bar counts | **NO** |
| `bar_series_finding` | bars | **YES — the stored field is now STALE** |
| `port_simulate` variants (`defect_recheck`, `k4_reproduction`) | bars | **YES — and one conclusion reverses** |

**The reversal, with the record's own numbers reproduced first as a control:**

| variant | recorded (pre-dedupe) | corrected parser |
|---|---:|---:|
| shipped, mirrored target **off** | **−22.04** ✓ reproduced exactly | **+115.67** |
| shipped, mirrored target **on** | **+160.42** ✓ reproduced exactly | **−477.21** |

**In the record the mirrored target reads as +182.46 and is credited with the improvement. On bars
that reproduce the terminal's own H1 export exactly, the same target measures −592.88.** The port's
conclusion about the mirrored target does not survive the corrected input.

**The limit belongs beside the finding:** `port_simulate` is explicitly **not a tester run** — no
spread, no swap, no commission, acting at each H1 bar's open. **The tester-derived book still
records k4 −364.70 against pre_k4 −720.54, and nothing here overturns it.** What is true is that
**the port and the tester now disagree about the mirrored target**, and that is a question for a
tester re-run, not a verdict.

**The test was re-pointed, not relaxed.** `test_the_resampled_h1_series_is_corrupt_at_the_day_
boundary_only` asserted `bars_disagreeing_over_5_pips > 1000` and `ratio_full_over_implied > 1.3`;
it now asserts **`== 0`** and **`1.0 < ratio < 1.15`**. Zero disagreements in 43,524 bars is a
**stronger** claim than "more than a thousand, all at midnight". Deleting it or loosening it would
have thrown away the only test of the resampler.

---

## 5. The reader could only read EURUSD

The price band `0.5 .. 2.0` is both a **record-alignment test** and an **instrument test**. That
made `parse_hcc_m1` a EURUSD reader: **GBPJPY trades at ~178–208 and XAUUSD at ~1985–2790 in 2024**,
so both parsed to **zero rows on multi-megabyte files**. Tier 3 replaced the silent `[]` with
`HccUnreadable`, which is honest but still cannot read them.

**The band is now a declared parameter, defaulting to the existing value** so no caller moves:

```python
PRICE_BAND = (0.5, 2.0)
parse_hcc_m1(path, price_range=(40.0, 400.0))     # GBPJPY
parse_hcc_m1(path, price_range=(400.0, 6000.0))   # XAUUSD
```

**A wider band risks admitting garbage as a bar, so the output was checked for physical plausibility
rather than row count:**

| symbol | rows (2024) | price range | median 1-min move | moves > 200 pips | largest |
|---|---:|---|---:|---:|---:|
| GBPJPY | **373,189** | 178.7510 … 208.1040 | 1.4 pips | **9** | 343.0 pips |
| XAUUSD | **355,913** | 1985.14 … 2789.91 | $0.20 | 0 | $89.9 |
| EURUSD | 373,249 | 1.0340 … 1.1212 | 0.4 pips | 0 | 79.5 pips |

**All nine GBPJPY jumps land at 00:00–00:03** — the session boundary, which is where a gap can
occur — **and 2024-08-05 is the yen carry unwind.** Real market events, not misaligned records. The
widened band admits no garbage.

Output is also **unique and monotonic** on all three, which is what the dedupe guarantees.

---

## Verification

- **SNB, re-measured through the fixed reader** — open 1.01853 → low 0.81889 = **−19.60 %**;
  close **−12.59 %**; the 11:30 bar **278.1 pips**; **18 minutes missing** inside 11:33–11:54;
  **2015-01-16 absent**; largest bar **694.9 pips at 11:56**. Every figure matches T3.
- `tests/test_hcc_band.py` — 6 tests, RED first, all green.
- `tests/test_pair_report_symbol_match.py` — 9 tests, RED first, all green.
- Full gate re-run clean after the last change.

## What is still blocked

**The MT5 login.** `accounts.dat` is absent, so the tester returns `rc=191` and the USDCHF span
and the SNB backtest remain `NOT MEASURED`. Everything in this document was measurable without it.
