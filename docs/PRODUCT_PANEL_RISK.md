# Product — `Panel_Risk`: the risk read-out, the money at the stop, and the live unrealised loss

**A read-only on-chart risk read-out for MT5. Not a signal. Not an EA. Not a strategy.**

`mql5/Panel_Risk.mq5` draws one block of six rows on the chart the user attaches it to. It opens
nothing, sizes nothing on the account and predicts nothing; it reports what the account already
holds and what the user's own risk input would size. It makes **no performance claim** of any kind.

---

## The six rows

| # | Row | What it shows | Source of the figure |
|---|---|---|---|
| 1 | `Risk amount` | equity × risk% — the currency budget the user's risk input implies | `ACCOUNT_EQUITY` × the input |
| 2 | `Position size` | the risk-first lot size: equity × risk% ÷ (stop distance × tick value) | the input plus `SYMBOL_TRADE_TICK_VALUE` |
| 3 | `Exposure` | Σ(lots × current price) over the open positions | the positions themselves |
| 4 | `Margin estimate` | Σ `OrderCalcMargin` over the open positions | the terminal's own margin model |
| 5 | `Money at stop` | the currency result if **every** open position's own stop is hit — a loss by construction | each position's `POSITION_SL` + the broker's tick value and tick size |
| 6 | `Unrealised P/L` | the **live** result, named `LOSS` when it is one | the terminal's own `POSITION_PROFIT` + `POSITION_SWAP` |

Rows 1–4 are the risk read-out the panel already carried. Rows 5 and 6 are this unit's deliverable.

**Row 6 is the product.** The category's top-listed experts show no drawdown, no stop and no losing
state. This panel renders the honest losing one — a position down on its stop is shown as
`Unrealised P/L: LOSS -123.45`, named rather than left as a bare negative a reader has to interpret,
and coloured as a loss.

## `Money at stop` is all-or-nothing, on purpose

The row is the currency result if every open position's stop is hit. It is computed per leg as

 direction × ((stop − entry) ÷ tickSize) × tickValue × lots

and summed. It is **all-or-nothing**: a leg with **no stop**, or a leg whose tick data cannot be
read, voids the **whole row** — it does not get skipped. Skipping it and reporting the rest would
present a *partial sum* as the total, which is a fabricated figure, and a fabricated figure is the
one thing this panel exists to refuse. With nothing open, the row is `NOT MEASURED`, never `0.00`.

`Money at stop` and `Unrealised P/L` are both rendered through the same loss renderer, so neither
row can quietly drop the `LOSS` naming.

## The `NOT MEASURED` contract

A row the panel **cannot** compute renders the literal token

 NOT MEASURED

It is never a fabricated `0.00` a reader would take for a measurement. A genuinely measured zero
still renders `0.00`, so the two stay distinguishable. This is machine-checked: the renderer's
uncomputable branch is asserted in `tests/test_panel_risk_product.py`, and the shared fixed-width
renderer is asserted to render `NOT MEASURED` for a missing metric while a real `0.0` renders
`0.00`.

## Read-only on the account — no order path

The panel is **read-only**. It contains **no order path**: no `OrderSend`, no `PositionOpen`, no
`TRADE_ACTION_DEAL`, no `CTrade`. It sizes no position on the account and holds no risk budget; the
`Position size` row is an arithmetic read-out of the user's own input, not a pending order. This is
asserted over the source text, and the invariant is declared in the source as
`INVARIANT: read-only-account`. **No order path may be added to this panel.**

## Where it ships

Two shapes over the same read-only idea:

- `mql5/Panel_Risk.mq5` — **this product**: the six account-level rows above.
- `mql5/panel/RiskGovernancePanel.mq5` — the per-position shape: one block per open position
 (entry, stop, take-profit, money at each level, unrealised), documented in
 `docs/SYSTEM_A_PANEL.md`. Neither shape draws price lines; both read a position's own levels to
 display them as text.

A Python reference model for the four account rows exists at
`src/mql5bots/panel/risk_view.py` and is exercised by `tests/test_risk_view.py`. **The two money
rows are implemented in the MQL5 source only** — the Python reference model does not compute them.

## Category and comparator (measured figures, not our results)

- **Category:** risk management — the highest-volume category measured in this programme.
- **Comparators (published listing figures of other sellers, structural, not our results):**
 Forex Trade Manager **$99 / 686 rev**; Trade Assistant **$100 / 216 rev**, which is
 feature-comparable but a panel.
- **Price band:** the cleared volume band, **$49–99**. Not the zero-review $700–950 tier. Listing
 copy and the final price are unit P6's deliverable.

## What is implemented, and what was built

**Implemented and built on this host.** The six-row panel source at `mql5/Panel_Risk.mq5`, and this
document. The panel **was compiled** with the bundled Wine + MetaEditor toolchain:

 bash /Users/ahmedhassan/knowledge/mt5-install/compile_mql5.sh mql5/Panel_Risk.mq5
 == Panel_Risk.mq5
 Result: 0 errors, 0 warnings, 1004 ms elapsed, cpu='X64 Regular'
 ok compiled: 0 errors, 0 warnings -> Panel_Risk.ex5 ( 20K)

The reproducible facts are the two that matter: **0 errors, 0 warnings**, and an `.ex5` is produced.
The elapsed figure varies per run (four compiles measured 1004–1472 ms).

**The `.ex5` is NOT byte-reproducible, and this is measured rather than assumed.** The source at
`mql5/Panel_Risk.mq5` (386 lines, 17316 bytes, unchanged at mtime `2026-10-14 06:20:29`) was
compiled four times and produced four different artifacts:

| compile | `.ex5` bytes | SHA-256 |
|---|---|---|
| 1 | 17928 | `499f45fee4e122eb6e9f89e2cc02bead14f5ca114fba263ad0b6be874e75a5d8` |
| 2 | 18128 | `6bf6b049a52d8a1d0470ad8aec21a579083a08a2ea426a21f482b6a2ba2e1c1e` |
| 3 | 17902 | `983084ddfa7b9afdfec22810bfd76e9d1b5964672599586d598fa430bdb159c0` |
| 4 | 18664 | `bd2ec82990622f59303fa97b7cb8de78510cbc8857caa0ba74f2240cec8b5d4e` |

So a byte count or a SHA-256 of this artifact identifies **one build, not the source**. Any hash
recorded for this panel elsewhere must be re-taken against the artifact actually shipped.

Note on the toolchain: this MetaEditor build returns exit 1 **even on a clean compile**. The
authoritative signal is the log's `Result: N errors` line together with the `.ex5` on disk, and both
were read; the log is the source of the numbers above.

## Evidence boundary

**Implemented.** The six-row MQL5 panel; the `NOT MEASURED` renderer contract; the read-only
boundary (no order path); the shared fixed-width renderer used to display the rows.

**Stub / not exercised by this unit.**

- The panel was **not attached to a chart** and **not run**. No Strategy Tester pass was made, so
 the runtime arithmetic of rows 5 and 6 is **not exercised** here — what is proven is the source
 structure, the static gates, and the render contract.
- **No live account was traded**, and no demo account was traded. No order was ever sent — the panel
 has no order path.
- No screenshot or session capture of the panel was produced by this unit. The demo capture is unit
 P7's deliverable.
- The Python reference model covers the four account rows only; it does not compute the two money
 rows.

**MT5 build: `6259`** — measured from the terminal's own log. An earlier revision said NOT MEASURED; that was wrong and is corrected here. **Where the number comes from.** The MetaEditor compile log reports only the CPU target `cpu='X64 Regular'`, which is not a build number; the build number itself is read from the terminal's own log. The toolchain is separately measured: MetaTrader 5 is installed as the macOS `net.metaquotes.wine.MetaTrader5` bundle and driven under Wine.

**Numbers.** Every figure in this document came from a command run on this host, quoted verbatim
above or named as another seller's published listing figure. Nothing else is claimed.

## How the panel is checked

- `tests/test_panel_risk_product.py` — this unit's contract: both product rows are rendered; the
 money-at-stop row reads the position's own stop and is all-or-nothing (a `continue` that would
 skip a leg fails the suite); the live row comes from `POSITION_PROFIT`; a negative value is named
 a `LOSS`; an uncomputable row is the literal `NOT MEASURED`; there is no order path; the doc
 carries the evidence boundary.
- `tests/test_panel_risk_source.py` — the four-row read-out, the `ChartID` object prefix, teardown
 and timer symmetry, the book anchors, the linter gate.
- `tests/test_mq5_panel_conformance.py` — the panel contract: handlers, symmetric subscriptions, no
 blocking `Sleep(`.
- `harness.mq5_lint.lint_mq5`, `harness.parity.check_ea` and `tools/check_mql5.py` — the fleet's
 compiler-free static gates: mandatory `INVARIANT` markers, a `BOOK-REF` provenance line, no
 entry without a stop, no unbounded loop, no hardcoded lot/stop/price constant.

Every check above is compiler-free and hermetic. The compile above is the one non-hermetic gate, and
it is quoted verbatim rather than summarised.

## May use

Every figure below was measured this session. Nothing outside this list may appear as a claim in
listing copy for this product.

- `Result: 0 errors, 0 warnings` — the MetaEditor compile of `mql5/Panel_Risk.mq5`, reproduced on
 four consecutive compiles of the same unchanged source.
- The `.ex5` is produced, and is **not byte-reproducible**: four compiles of identical source gave
 17928 / 18128 / 17902 / 18664 bytes with four distinct SHA-256 values.
- The panel renders **six** rows and the `NOT MEASURED` token.
- The panel is read-only with **no order path**.
- Published listing figures of other sellers (structural, not our results): **$99 / 686 rev**
 (Forex Trade Manager); **$100 / 216 rev** (Trade Assistant).
- The cleared price band **$49–99**; the zero-review **$700–950** tier is to be avoided.

## May not use

Named here only in order to forbid them. Do not write any of these as a measured fact:

- Any performance claim for this panel or for any of the **14** bots — no return, no Sharpe, no
 drawdown improvement, no edge. The bots are measured losers and are withheld; see
 `docs/WITHHELD_AND_WHY.md`.
- `profitable`, `winner`, `outperforms`, `faster than`, `sub-millisecond`, `zero-latency`,
 `institutional-grade`, `AI-driven` — never as a claim about this product. The panel is
 deterministic plumbing; there is no model in it.
- Any latency figure is banned for this product — none was measured for this panel, and the
 compile's elapsed time is a compile time, not a trading latency.
- Any commercial figure for us — revenue, customers, subscribers, clients or AUM. We have none, and
 no figure may imply otherwise.
