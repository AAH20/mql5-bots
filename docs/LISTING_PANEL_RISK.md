# Listing — `Panel_Risk` — the on-chart risk read-out that refuses to lie

**Category:** risk management — the highest-volume category measured in this programme.

**One line:** a read-only on-chart panel for MetaTrader 5 that renders the account's own risk in
six rows, including the money at the stop and the live unrealised result — named `LOSS` when it is
one.

**Not a signal. Not an EA. Not a strategy.** It makes no performance claim of any kind.

---

## What you see in the first 60 seconds

Attach it to any chart and it draws immediately — no configuration, nothing to set up. Six rows
appear over the account's own state: `Risk amount`, `Position size`, `Exposure`, `Margin estimate`,
`Money at stop`, and `Unrealised P/L`.

- **READ-ONLY: it places no trade.** There is no order path in it — no `OrderSend`, no
  `PositionOpen`, no `TRADE_ACTION_DEAL`, no `CTrade`. It cannot open, close or modify anything.
- **Look first at the `Unrealised P/L` row.** It names the losing state — `Unrealised P/L: LOSS
  -123.45` — instead of hiding it behind a bare negative a reader has to interpret.
- A row it cannot compute says the literal `NOT MEASURED`; it never shows a made-up `0.00`.

---

## The register (read this first)

- **It never opens a trade.** There is no order path in it — no `OrderSend`, no `PositionOpen`, no
  `TRADE_ACTION_DEAL`, no `CTrade`.
- **No strategy. No opinion on direction.** It does not know, and does not say, where price is going.
- **One rule, no exceptions:** a value it cannot compute renders the literal `NOT MEASURED`. It is
  never a fabricated `0.00`.
- **It sizes nothing on the account and holds no risk budget.** The `Position size` row is
  arithmetic on the user's own input, not a pending order.
- **It shows the losing state.** A position down on its stop is rendered, named and coloured — not
  hidden.

A reader of this listing should come away knowing what the panel **refuses**, not what it earns.
It earns nothing. It is plumbing and presentation, and every statement it makes is checkable.

---

## Title

**`Panel_Risk` — Risk Read-Out with Live Unrealised Loss (MT5)**

## Short description

An on-chart panel for MetaTrader 5 that reads the account's own state and draws six rows: the risk
budget the user's input implies, the risk-first lot size, exposure, the margin estimate, the money
at the stop, and the live unrealised result — named `LOSS` when it is a loss. Read-only: it places
no order, sizes nothing on the account and holds no risk budget. A row it cannot compute says
`NOT MEASURED`; it never shows a made-up zero.

---

## What it draws — the six rows

| # | Row | What it shows | Where the figure comes from |
|---|---|---|---|
| 1 | `Risk amount` | equity × risk% — the currency budget the user's own risk input implies | `ACCOUNT_EQUITY` × the input |
| 2 | `Position size` | the risk-first lot size: equity × risk% ÷ (stop distance × tick value) | the input plus `SYMBOL_TRADE_TICK_VALUE` |
| 3 | `Exposure` | Σ(lots × current price) over the open positions | the positions themselves |
| 4 | `Margin estimate` | Σ `OrderCalcMargin` over the open positions | the terminal's own margin model |
| 5 | `Money at stop` | the currency result if **every** open position's own stop is hit — a loss by construction | each position's `POSITION_SL` + the broker's tick value and tick size |
| 6 | `Unrealised P/L` | the **live** result, named `LOSS` when it is one | the terminal's own `POSITION_PROFIT` + `POSITION_SWAP` |

Nothing here is invented. Every row reads the terminal or the account; the panel predicts nothing.

---

## What it refuses — the mechanism

**Row 6 is the product.** The category's top-listed experts show no drawdown, no stop and no losing
state. This panel renders the honest losing one: a position down on its stop is shown as

 Unrealised P/L: LOSS -123.45

— named rather than left as a bare negative a reader has to interpret, and coloured as a loss.

**`Money at stop` is all-or-nothing, on purpose.** The row is the currency result if every open
position's own stop is hit. It is computed per leg as

 direction × ((stop − entry) ÷ tickSize) × tickValue × lots

and summed. A leg with **no stop**, or a leg whose tick data cannot be read, **voids the whole
row** — it is not skipped. Skipping it and reporting the rest would present a *partial sum* as the
total, which is a fabricated figure — and a fabricated figure is the one thing this panel exists to
refuse. With nothing open, the row is `NOT MEASURED`, never `0.00`.

Both money rows are rendered through the same loss renderer, so neither can quietly drop the `LOSS`
naming.

## The `NOT MEASURED` contract

A row the panel **cannot** compute renders the literal token

 NOT MEASURED

It is never a fabricated `0.00` a reader would take for a measurement. A genuinely measured zero
still renders `0.00`, so the two stay distinguishable on screen. This is machine-checked: the
renderer's uncomputable branch is asserted in `tests/test_panel_risk_product.py`, and the shared
fixed-width renderer is asserted to render `NOT MEASURED` for a missing metric while a real `0.0`
renders `0.00`.

## Read-only is the product, not a limitation

The panel contains **no order path**: no `OrderSend`, no `PositionOpen`, no `TRADE_ACTION_DEAL`, no
`CTrade`. It sizes no position on the account and holds no risk budget. The invariant is declared in
the source as `INVARIANT: read-only-account`, and **no order path may be added to this panel.** A
surface that cannot act cannot be talked into acting. That is the product.

---

## The record — where this listing sits

Two tiers of this category were measured:

- **Tier A — volume utilities ($39–$149).** The demand is here: the leaders carry hundreds of
  reviews and **12,946–38,712** demo downloads, and every top one is an on-chart GUI panel. None of
  them carries an enforcement record.
- **Tier B — risk-enforcement guards ($59–$950).** The mechanism is here, but the tier's maximum is
  **~35** demo downloads, and no entry offers a tamper-evident record that the guard fired.

This listing sits at the intersection: **Tier A's shape** — the on-chart panel, where the demand
actually is — carrying a surface that shows the enforcement level (the stop) and the honest live
result. What the panel itself does is render the account's real state, including the losing one, and
refuse to fabricate a number; **it does not itself write a record.** The programme's tamper-evident
record is the append-only SHA-256 audit chain — measured `chain_ok=true seal_ok=true` over **1.46M**
ticks — a sibling artifact, not something this panel emits. The listing says which is which rather
than blurring them.

The category's leaders show no risk figure at all; this panel's whole surface is risk, priced
honestly, with a visible gap (`NOT MEASURED`) where a value cannot be computed.

---

## Category and comparator

- **Category:** risk management — the highest-volume category measured in this programme.
- **Comparators** (the sellers' published listing figures — structural context only, never our
  results, and we have no reviews of our own to quote):
  - Forex Trade Manager **$99 / 687 rev** — the volume leader in the category, and the band the *(counts move: 686 recorded at the earlier fetch, 687 at 2026-10-15)*
    price is anchored to.
  - Trade Assistant **$100 / 216 rev** — feature-comparable, and itself a panel rather than an EA.
- **The disclosure gap:** **0 of 4** of the category's top listings disclose a risk metric — no
  drawdown, no stop, no balance. That omission is the gap this panel's surface fills, and it is an
  observation about *their* listings, never a claim about our performance.

## Price band

Enter the **cleared band $49–$99**, bounded by measured cleared listings: **Local Trade Copier
$50 / 149 rev** at the lower edge; **Forex Trade Manager $99 / 687 rev** and **Trade Assistant
$100 / 216 rev** at the upper edge. Do not price into the upper tier: its only may-use occupant is
**Gold Reaper $949 / 109 rev**, a thinner review base than the cleared band. A new listing has no
reviews; enter where the volume is and earn upward.

---

## Evidence boundary

**Implemented and built.** The six-row panel source at `mql5/Panel_Risk.mq5`, the `NOT MEASURED`
renderer contract, the read-only boundary (no order path), and the shared fixed-width renderer used
to display the rows. The panel **was compiled** with the bundled Wine + MetaEditor toolchain:
**0 errors, 0 warnings**, and an `.ex5` is produced. The `.ex5` is **not byte-reproducible** — four
compiles of the same unchanged source produced four different artifacts, so a byte count or a
SHA-256 identifies one build, not the source.

**Stub / not exercised.** The panel was **not attached to a chart** and **not run**; no Strategy
Tester pass was made, so the runtime arithmetic of the two money rows is **not exercised**. **No
live account was traded**, and no demo account was traded — no order was ever sent, because the panel
has no order path. No screenshot or session capture of the panel was produced. The Python reference
model covers the four account rows only; the two money rows are implemented in the MQL5 source only.

**MT5 build: 6259** — measured from the terminal's own log.

**No performance claim is made for this panel, or for any of the programme's 14 bots.** The bots are
measured losers and are withheld; this listing sells a read-out, not a return. A competitor's review
count measures *their* market, never ours.

---

## May use

Every figure below was measured this session, or is another seller's published listing figure
labelled as such. Nothing outside this list may appear as a claim in listing copy for this product.

- the panel renders **six** rows and the literal `NOT MEASURED` token
- the panel is **read-only** with **no order path**
- the compile: **0 errors, 0 warnings**, an `.ex5` produced
- the `.ex5` is **not byte-reproducible**: four compiles of identical source gave 17928 / 18128 /
  17902 / 18664 bytes with four distinct SHA-256 values
- **MT5 build 6259** — measured from the terminal's own log
- the tamper-evident record: audit chain `chain_ok=true seal_ok=true` over **1.46M** ticks
- published listing figures of other sellers (structural, not our results): **$99 / 687 rev**
  (Forex Trade Manager); **$100 / 216 rev** (Trade Assistant); **$50 / 149 rev** (Local Trade
  Copier); **$949 / 109 rev** (Gold Reaper)
- the cleared price band **$49–$99**; the zero-review **$700–$950** tier is avoided
- the measured disclosure gap: **0 of 4** listings disclose a risk metric
- the brief's measured market shape (category traction, not our results): Tier A leaders
  **12,946–38,712** demo downloads; Tier B maximum **~35**

## May not use

Named here only in order to forbid them. Do not write any of these as a measured fact:

- any performance claim for this panel or for any of the programme's **14** bots — no return, no
  Sharpe, no drawdown improvement, no edge. The bots are measured losers and are withheld.
- `profitable`, `winner`, `outperforms`, `faster than`, `sub-millisecond`, `zero-latency`,
  `institutional-grade`, `AI-driven` — never as a claim about this product. The panel is
  deterministic plumbing; there is no model in it.
- any latency figure — none was measured for this panel, and the compile's elapsed time is a compile
  time, not a trading latency.
- any commercial figure for us — no customers, no subscribers, no revenue, no AUM. We have none, and
  no figure may imply otherwise.
- any claim that this panel places an order, sizes a position on the account, or holds a risk budget.
  It does none of these.
- any claim that this panel emits the audit chain or writes a record. It does not; the chain is a
  sibling artifact of the same programme.
