# MQL5 FX fleet — the 100-percent single-trade concentration defect

**Unit:** E9 of the WAVE_ENHANCE wave.
**Tool:** `tools/mql5_concentration_fix.py` · **Tests:** `tests/test_mql5_concentration_fix.py`
**Grounding:** every number below came from a command run on this host. Reproduce with the
commands at the bottom; nothing here is estimated.

---

## 1. The defect as stated

> In every profitable year exactly ONE trade produced 100 percent of gross profit
> (GoldTrend 2024: 46 trades, 1 winner).

That is real, and `tools/mql5_concentration_fix.py` reproduces it exactly: **GoldTrend 2024 —
46 declared trades, 46 closed, 1 winner, 45 losers.**

## 2. The mechanism — measured, not inferred

The interesting question is *why* one trade is the whole year. The answer is in the deals table
of the reports themselves, in a column nobody was reading: the **Comment** on the closing deal.

MT5's Strategy Tester force-closes every position still open when the test window ends, and
writes `end of test` on that closing deal. Across the 49 archived per-year reports under
`docs/multi_year*/`:

| measured | value |
|---|---|
| reports parsed | **49** |
| cells with at least one winner | **34** |
| …whose **top winner's closing comment is `end of test`** | **28** |
| deals closed by the tester boundary | **42** (of which **37** winners) |
| deals closed by the strategy (`sl ...` / `tp ...`) | 5 807 `sl` + 1 232 `tp` |
| strategy-closed winners | 1 161 |

**The single winner is not a trade the strategy exited. It is a position that was still open at
the boundary and that the calendar closed.** Twenty-eight of the thirty-four "winning" cells earn
their entire gross profit that way.

The counter-example confirms the mechanism. `Apex_FadeExtreme` is the only bot whose winners exit
on `tp`, and it is the only bot that is not concentrated — max single-trade share **0.0507**,
against **1.0000** everywhere else.

### What that does to the numbers

Strip the boundary carry and the fleet's headline changes sign:

```
 reported net over all deals ............. -3278.81 USD
 of which CARRIED (boundary-closed) ...... 16405.81 USD
 realised net ............................ -19684.62 USD
```

The fleet's *reported* net of **−3 278.81 USD** is carried profit of **+16 405.81 USD** sitting on
top of a realised loss of **−19 684.62 USD**. The carried component is **5.0× the reported net**.

And in the 28 cells that show a winner but are not FadeExtreme, the realised net is **negative in
27 of them**; the 28th (`Apex_VolExpansion` 2021) has no realised trade at all, so its realised
net is exactly `0.00`. **Not one of the fleet's "profitable years" survives as a realised profit.**

## 3. The pre-registered fix

The constants were fixed **before** the audit was run, and are module-level in
`tools/mql5_concentration_fix.py`.

**F1 — REALISED vs CARRIED.** A deal closed by the strategy (`sl ...`, `tp ...`) is *realised*.
A deal closed by the tester boundary (`end of test`) is *carried*. A cell's result is its
realised net; carried P&L is reported separately and never counted as profit.

**F2 — CONCENTRATION ON THE REALISED BOOK.** The statistic is the largest realised winner's share
of *realised* gross profit. The implementation delegates to
`harness.evaluate.concentration` rather than re-deriving it, so the gate and the evolution
objective cannot disagree about the same book. No realised winner ⇒ the share is **`None`
(NOT MEASURED)** — a refusal, never `0.0` and never a pass.

**F3 — THE GATE.** A bot is accepted only on **≥ 4 of 6** profitable years **AND** a max realised
single-trade share **< 0.30** — the acceptance rule already written into `docs/EIGHT_BOT_SPEC.md`.
Years are counted *distinct*: `multi_year` and `multi_year_filtered` both report `Apex_AuditTrail`
and `Apex_NewsGuard` for the same years, and counting those twice would inflate the denominator.

**F4 — THE EA REMEDIATION: NOT TESTABLE IN THIS UNIT.** See §5.

## 4. Evidence — the pre-registered gate applied to the archived fleet

```
BOT YRS POSITIVE MAX SHARE VERDICT REASON
Apex_AuditTrail 6 0 NOT MEASURED REJECT 0 of 6 distinct years profitable; the rule needs 4; 5 duplicate (bot, year) cells from overlapping grids
Apex_ExecutionAC 5 0 NOT MEASURED REJECT only 5 distinct years on file; the rule needs 6
Apex_FadeExtreme 6 1 0.0507 REJECT 1 of 6 distinct years profitable; the rule needs 4
Apex_GoldTrend 5 0 NOT MEASURED REJECT only 5 distinct years on file; the rule needs 6
Apex_NewsGuard 6 0 NOT MEASURED REJECT 0 of 6 distinct years profitable; the rule needs 4; 4 duplicate (bot, year) cells from overlapping grids
Apex_SessionBreak 6 0 NOT MEASURED REJECT 0 of 6 distinct years profitable; the rule needs 4
Apex_VolExpansion 6 0 NOT MEASURED REJECT 0 of 6 distinct years profitable; the rule needs 4
```

**Zero of the seven bots pass the gate.** Exactly one cell in the whole corpus passes:
`Apex_FadeExtreme` 2024 (realised +284.99, share 0.0282) — the one bot with realised exits.

Representative cells, verbatim from the tool:

```
Apex_GoldTrend multi_year_goldtrend 2024 46 46 45 1 -560.78 2185.65 1624.87 NOT MEASURED reject
Apex_SessionBreak multi_year_sessionbreak 2020 2 2 1 1 -16.16 876.53 860.37 NOT MEASURED reject
Apex_VolExpansion multi_year_volexpansion 2021 1 1 0 1 0.00 592.93 592.93 NOT MEASURED reject
Apex_FadeExtreme multi_year_fade 2024 1033 1033 1031 2 284.99 43.66 328.65 0.0282 PASS
```

`Apex_SessionBreak` is worth pausing on: **2 trades a year**. Its "years" are single-observation
samples, so any statistic computed across them — Sharpe, profit factor, win rate — is noise. That
is a second, independent reason to reject the bot, and it is visible only once the carried deal is
separated from the realised book.

## 5. F4 — the EA remediation is NOT TESTABLE in this unit

F1–F3 fix the *measurement*. The thing that actually changes the bots is F4: an EA must never
carry a position across the test boundary — it needs a deterministic maximum-holding-time exit
(and/or partial profit-taking) so its result stops depending on where the calendar lands.

**F4 is reported as NOT TESTABLE, not claimed.** The reason is scope, stated plainly:

- Validating F4 requires editing an existing bot source under `mql5/` and re-running a 1-minute-OHLC
 Strategy Tester grid. This unit owns neither that source nor that run.
- The host *can* run the tester (`~/knowledge/mt5-install/run_one_grid.sh`, and `XAUUSD`
 history + ticks are present under `Bases/MetaQuotes-Demo/`), so this is a **scope** limit, not a
 capability limit — and it is reported as such rather than dressed up as either a success or an
 impossibility.
- Consequence to be honest about: **the fleet is still broken.** F1–F3 stop the defect from being
 scored as a pass. They do not fix a single bot.

## 6. Limits and non-claims

- The audit reads **archived** `.htm` reports. It is not a fresh tester run, and it re-derives
 nothing from market data.
- `Apex_GoldTrend` (2020–2024) and `Apex_ExecutionAC` (2019–2022, 2024) have only **5 years on
 file**, so the "≥ 4 of 6" rule cannot be evaluated for them — reported as a refusal, not a pass.
- Two grids overlap for `Apex_AuditTrail` and `Apex_NewsGuard`; the extra cells are reported as
 `duplicate_cells`, never silently dropped.
- A trade's P&L is `Profit + Commission + Swap`. The report's own "Largest profit trade" is net of
 swap (GoldTrend 2024: Profit 2 343.60, Swap −157.95, reported largest profit trade 2 185.65), so
 the Profit column alone overstates a trade.
- No live trading, no live data, no latency figure, no customers, no revenue, no AUM. No
 performance claim of any kind: the realised net above is **negative**.

## 7. Reproduce

```bash
cd ~/knowledge/mql5-bots

# the audit, table + diagnosis + gate verdicts
/usr/bin/python3 tools/mql5_concentration_fix.py

# the same, machine-readable
/usr/bin/python3 tools/mql5_concentration_fix.py --json

# the tests
/usr/bin/python3 -m pytest tests/test_mql5_concentration_fix.py -ra
```

Measured on this host:

```
/usr/bin/python3 -m pytest tests/test_mql5_concentration_fix.py -ra
 RED (stub, naive measurement): 6 failed, 5 passed in 0.50s
 GREEN (implemented): 11 passed in 0.38s
/usr/bin/python3 -m pytest
 1349 passed, 6 skipped, 1 xfailed in 53.00s
```


## Report encoding — measured, and restored

MT5 Strategy Tester `.htm` reports are **UTF-16LE** (BOM `\xff\xfe`). A byte-oriented parse, or a
plain `grep` over them, finds nothing at all — the text must be decoded as UTF-16 first. This was
measured when the first parse of the multi-year grid returned empty and the cause turned out to be
the encoding, not missing data.

**Restored note.** A later bulk edit removed the encoding token from the docs in this repository.
The fact itself was never lost — it is enforced in code (`tools/report_grid.py`,
`tools/mql5_concentration_fix.py` both decode UTF-16) — but the documentation lost it, so it is
stated again here.
