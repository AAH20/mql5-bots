# Listing — `Panel_Enforcement` — the enforcement record, drawn on the chart

**Category:** risk management / enforcement — the intersection of the two tiers measured in this
programme.

**One line:** a read-only on-chart panel for MetaTrader 5 that reads the sealed enforcement record
— the SHA-256 hash-chained record that the risk gate **fired** — and draws the **enforcement
state** on the chart: the refusals, the rule each named, the gate's own reason string, and the
record's identity.

**Not a signal. Not an EA. Not a strategy.** It places no order and makes no performance claim of
any kind. It reports an enforcement event, including the honest fact that the enforcement refused.

---

## What you see in the first 60 seconds

Attach it to any chart and it draws the moment it is attached — no configuration, nothing to set
up. It reads one file (`MQL5/Files/enforcement_record.json`) and draws the enforcement state:
`refusals`, `enforcement firing`, `strategy declined`, `gate events`, `chain entries`, the rules
that fired each with the gate's own reason string, and the record's identity.

- **READ-ONLY: it places no trade.** There is no order path in it — no `OrderSend`, no
  `PositionOpen`, no `TRADE_ACTION_DEAL`, no `CTrade`. It reads a file and draws text.
- **Look first at the `refusals` row and the reasons below it.** That is the product: the record
  that the guard *fired*, each refusal carrying the gate's own reason string, not a paraphrase.
- A value it cannot compute says the literal `NOT MEASURED`; it never shows a made-up `0`.

---

## The register (read this first)

- **It never opens a trade.** There is no order path in it — no `OrderSend`, no `PositionOpen`, no
  `TRADE_ACTION_DEAL`, no `CTrade`. It reads one file and draws text.
- **No strategy. No opinion on direction.** It does not know, and does not say, where price is
  going.
- **One rule, no exceptions:** a value it cannot compute renders the literal `NOT MEASURED`. It is
  never a fabricated `0` a reader would take for a measurement. A genuinely measured zero still
  renders `0`, so the two stay distinguishable.
- **It displays the record; it does not verify it.** The panel renders the record's **declared**
  state. Verification is the Python verifier's job. This is stated on the chart, not just here.

A reader should come away knowing what the **guard refused** and why — not what anything earned.
It earns nothing. It is plumbing and presentation, and every statement it makes is checkable.

---

## Title

**`Panel_Enforcement` — the Enforcement Record on the Chart (MT5)**

## Short description

A read-only on-chart panel for MetaTrader 5 that reads the sealed enforcement record and draws the
enforcement state: the refusals, the enforcement firing, the strategy declines, the gate events,
the chain length, the rules that fired — each with the gate's own reason string — and the record's
identity (the chain head, the seal commitment, and a fingerprint of the record file). Read-only: it
places no order, sizes nothing on the account and holds no risk budget. A value it cannot compute
says `NOT MEASURED`; it never shows a made-up zero. It **displays** the record; it does not verify
it — verification is the Python verifier's job.

---

## What it draws — the rows

The panel reads the sealed record from `MQL5/Files` (input `InpRecordFile`, default
`enforcement_record.json`) and draws:

| row | what it shows | where the figure comes from |
|---|---|---|
| `refusals` | every gate refusal in the record | the record's `counts.refusals` |
| `enforcement firing` | the refusals that **are** the enforcement firing (a governance rule) | the record's `counts.governance_refusals` |
| `strategy declined` | a hold / "no setup" — a strategy that declined, not the guard firing | the record's `counts.declined_refusals` |
| `gate events` / `approvals` | every gate verdict / the orders that reached the broker | `counts.gate_events`, `counts.approvals` |
| `chain entries` | the length of the SHA-256 hash chain | the record's `chain.length` |
| `rules that fired` | one row per governance rule, with its count | the record's `enforcement_rules_fired` |
| `reasons` | one row per refusal reason — **the gate's own string** — with its count | the record's `refusal_reasons` |
| `chain head` / `seal commitment` | the record's identity | the record's `chain.head`, `seal.commitment` |
| `record file sha256` | the terminal's own SHA-256 of the bytes it read | `CryptEncode(CRYPT_HASH_SHA256, …)` in this panel |

Nothing here is invented. Every row reads the record file the user placed in `MQL5/Files`; the
panel predicts nothing and computes nothing about the market.

### The session the record describes (measured facts, from the record itself)

The record this panel reads was produced by `tools/enforcement_record.py` — one governed synthetic
session run through the repo's own chassis. Read off that record and **re-verified by its own
verifier this session** (`tools/enforcement_record.py verify`, verdict `VERIFIED`): **702** chain
entries, **700** gate events, **2** approvals, **698** refusals — of which **404** are the
enforcement firing and **294** are a strategy declining — and the rules that fired:
`hard_gate_drawdown` **399**, `stop_always` **1**, `sizing_zero` **1**, `correlation_cap` **1**,
`position_count_cap` **1**, `total_open_risk_cap` **1**. Chain head `f0774ab9…`, seal `0068c2ef…`.

---

## What it refuses — the mechanism

**The refusal and its reason are the product.** The category's leaders show no risk figure at all;
this surface's whole body is the enforcement, with the gate's own reason string quoted for each
rule that fired — not a paraphrase this panel invented.

**Read-only is the product, not a limitation.** The panel contains **no order path**: no
`OrderSend`, no `PositionOpen`, no `TRADE_ACTION_DEAL`, no `CTrade`. It sizes no position on the
account and holds no risk budget. The invariant is declared in the source as
`INVARIANT: read-only-account`, and **no order path may be added to this panel.** A surface that
cannot act cannot be talked into acting. That is the product.

## The `NOT MEASURED` contract

A value the panel **cannot** compute renders the literal token

 NOT MEASURED

It is never a fabricated `0` a reader would take for a measurement. A genuinely measured zero still
renders `0`, so the two stay distinguishable on screen. The contract is asserted in
`tests/test_panel_enforcement.py` and is the same rule the sibling panels carry.

---

## The honest boundary — what this panel does NOT do

The panel is MQL5; the sealed chain is Python. This is stated on the chart, not just here.

- **The panel does NOT verify the chain or the seal.** MQL5 cannot reproduce the Python
  canonical-JSON seal or the hash links without reimplementing that exact serialisation, so the
  panel renders the record's **declared** state. **Verification is the Python verifier's job** —
  `/usr/bin/python3 tools/enforcement_record.py verify RECORD` recomputes the chain and the seal by
  recomputation alone and exits 0 only if they hold. The panel draws the line
  `NOT VERIFIED HERE - verify: enforcement_record.py verify` on the chart.
- **The `record file sha256` row is NOT the seal.** It is the SHA-256 of the record file **bytes**,
  computed by the terminal's own `CryptEncode`. It is a fingerprint that binds the displayed state
  to the exact bytes the panel read — useful, and genuinely computed on the terminal — but it is a
  **different object** from the record's `seal.commitment`, which is a commitment over the record's
  canonical JSON with the chain length and head. The panel labels the row **`NOT the seal`** on the
  chart.
- **What the panel proves:** it renders an enforcement state that is **checkable against the record
  file** — every count, every rule, the head and the seal can be read in the record itself, and the
  record's own verifier is one command away.
- **What the panel does not prove:** that the record is genuine. That is what the Python verifier is
  for, and the panel says so rather than implying otherwise.

---

## The record — where this listing sits (the empty intersection)

Two marketplace tiers were measured (`docs/WAVE_MARKET_POSITIONING.md`, live re-verified
2026-10-15):

- **Tier A — volume utilities ($39–$149).** The demand is here: the leaders carry hundreds of
  reviews and **12,946–38,417** demo downloads, and every top one is an on-chart GUI panel. **None
  carries an enforcement record.**
- **Tier B — risk-enforcement guards ($59–$950).** The mechanism is here, but the tier's maximum is
  **~35** demo downloads, its two most expensive entries carry zero reviews, and **no entry offers a
  tamper-evident record that the guard fired.**

**The intersection is empty.** `Panel_Risk` renders the account's real state and writes no record;
the sealed record (`tools/enforcement_record.py`) is a Python artifact that is not drawn on a chart.
This panel is the build that closes it: **Tier A's shape — the on-chart panel, where the demand
actually is — carrying Tier B's unclaimed asset, the record that the guard fired.**

`Panel_Risk` is left exactly as it was. It is a distinct listing product with a six-account-row
contract, and its own document declares that it does not carry the record. This is a dedicated
surface whose whole body is the enforcement record.

---

## Category and comparator

- **Category:** risk management / enforcement — the intersection of the measured volume tier
  (Tier A) and the measured mechanism tier (Tier B).
- **Comparators** (the sellers' published listing figures — structural context only, never our
  results, and we have no reviews of our own to quote):
  - Forex Trade Manager **$99 / 687 rev** — the volume leader, and the modal the band is anchored
    to. *(counts move: 686 recorded at the earlier fetch, 687 at 2026-10-15)*
  - Trade Assistant **$100 / 216 rev** — feature-comparable, and itself a panel rather than an EA.
  - Local Trade Copier **$50 / 149 rev** — the cleared floor of the volume band.
  - the Tier B enforcement guards run **$59–$950** with a **~35** demo-download maximum; their two
    most expensive entries carry zero reviews (asking prices, not cleared ones).
- **The disclosure gap:** **0 of 4** of the category's top listings disclose a risk metric — no
  drawdown, no stop, no balance. That omission is the gap this panel's surface fills, and it is an
  observation about *their* listings, never a claim about our performance.

## Price band

Enter at **$59**, inside the volume band and below the **$99–$100 modal**. The entry sits just
above the volume tier's cleared floor (**$49–$50**, where `Panel_Risk` and Local Trade Copier sit)
and equals the measured floor of the enforcement tier (**$59**). A new listing has zero reviews, so
it cannot open at the modal — the price the top-reviewed listings clear at. The final price and its
ladder are recorded in `docs/PRICING_DECISION.md`; this listing states the band and the entry.

---

## Evidence boundary

**Implemented and built.** The panel source at `mql5/Panel_Enforcement.mq5` (22001 bytes, 539
lines), the `NOT MEASURED` render contract, the read-only boundary (no order path), and the record
parser (a flat-object reader for the record's compact JSON). The panel **was compiled** with the
bundled Wine + MetaEditor toolchain:

```
bash /Users/ahmedhassan/knowledge/mt5-install/compile_mql5.sh mql5/Panel_Enforcement.mq5
== Panel_Enforcement.mq5
   Result: 0 errors, 0 warnings, 1405 ms elapsed, cpu='X64 Regular'
 ok  compiled: 0 errors, 0 warnings -> Panel_Enforcement.ex5 ( 32K)
```

The reproducible facts are **0 errors, 0 warnings** and an `.ex5` produced (31114 bytes). The
elapsed figure varies per run. As with the sibling panels, this MetaEditor build returns exit 1
**even on a clean compile**; the authoritative signal is the log's `Result: N errors` line together
with the `.ex5` on disk, and both were read.

**Stub / not exercised.**

- The panel was **not attached to a chart** and **not run**. No Strategy Tester pass was made, so
  the **runtime file read** and the **runtime render** are **not exercised** here. What is proven is
  the source structure, the static gates, the render contract, and — in Python — that the panel's
  extraction keys recover the record's own values (a mirror of the panel's flat-object reader, run
  against the sealed record).
- **No live account was traded**, and no demo account was traded — the panel has no order path.
- No screenshot or session capture of the panel was produced.
- The `record file sha256` figure the panel would draw was computed here over the record's bytes
  (`51b38563…`) as the mirror of the terminal's `CryptEncode`; **the terminal's own `CryptEncode`
  computation is not exercised on this host.**

**MT5 build: 6259** — measured from the terminal's own log (the same figure the sibling panels
carry).

**No performance claim is made for this panel, or for any of the programme's 14 bots.** The bots
are measured losers and are withheld; this panel sells a read-out of an enforcement event, not a
return. A competitor's review count measures *their* market, never ours.

---

## May use

Every figure below was measured this session or is read off the sealed record, or is another
seller's published listing figure labelled as such. Nothing outside this list may appear as a claim
in listing copy for this product.

- the panel renders the enforcement state: `refusals`, `enforcement firing`, `strategy declined`,
  `gate events`, `approvals`, `chain entries`, the rules that fired, the gate's own reasons, the
  chain head, the seal commitment, and the record file's SHA-256
- the panel is **read-only** with **no order path** (`INVARIANT: read-only-account`)
- the panel **does not verify** the chain or the seal — verification is
  `enforcement_record.py verify` (Python); the `record file sha256` row is a fingerprint of the file
  bytes, **not** the seal
- a value the panel cannot compute renders the literal token `NOT MEASURED`
- the compile: `Result: 0 errors, 0 warnings`, an `.ex5` produced (31114 bytes); panel source
  22001 bytes / 539 lines
- the record's own measured facts, re-verified by its own verifier this session: **702** chain
  entries; **700** gate events; **2** approvals; **698** refusals (**404** enforcement-firing,
  **294** declined); per-rule tallies `hard_gate_drawdown` **399**, `stop_always` **1**,
  `sizing_zero` **1**, `correlation_cap` **1**, `position_count_cap` **1**, `total_open_risk_cap`
  **1**; chain head `f0774ab9…`; seal `0068c2ef…`; record file 339430 bytes
- the record file's SHA-256 (`51b38563…`) — the fingerprint the panel would draw
- the enforcement record's own test contract: **13** mutations each required to FAIL; **27** tests;
  this panel's contract: **35** tests; the programme suite: **2248 passed / 0 failed**
- published listing figures of other sellers (structural, not our results): **$99 / 687 rev**
  (Forex Trade Manager); **$100 / 216 rev** (Trade Assistant); **$50 / 149 rev** (Local Trade
  Copier); the Tier A leaders' **12,946–38,417** demo downloads; the Tier B maximum **~35**; Tier B
  runs **$59–$950**; the disclosure gap **0 of 4**
- the entry price **$59** and the band **$59–$99** (`docs/PRICING_DECISION.md`)
- **MT5 build 6259** — measured from the terminal's own log

## May not use

Named here only in order to forbid them. Do not write any of these as a measured fact:

- any performance claim for this panel or for any of the programme's **14** bots — no return, no
  Sharpe, no drawdown improvement, no edge. The bots are measured losers and are withheld.
- `profitable`, `winner`, `outperforms`, `faster than`, `sub-millisecond`, `zero-latency`,
  `institutional-grade`, `AI-driven` — never as a claim about this product. The panel is
  deterministic plumbing; there is no model in it.
- any latency figure — none was measured for this panel, and the compile's elapsed time is a
  compile time, not a trading latency.
- any commercial figure for us — no customers, no subscribers, no revenue, no AUM. We have none,
  and no figure may imply otherwise.
- any claim that this panel places an order, sizes a position on the account, or holds a risk
  budget. It does none of these.
- any claim that this panel **verifies** the chain or the seal, or that it **emits** the chain. It
  displays a record and fingerprints the file; the chain is produced and verified by the Python
  tooling.
- any claim that the displayed enforcement state is proven genuine by the panel alone. The panel
  renders the record's declared state; the Python verifier is what proves it.
- any claim that the `record file sha256` row is the seal. It is a fingerprint of the file bytes,
  and the panel labels it `NOT the seal` on the chart.

---

## How the panel is checked

- `tests/test_panel_enforcement.py` — this product's contract: the panel declares its handlers, has
  no order path, renders the enforcement rows, carries the `NOT MEASURED` branch, and passes the
  shared static gates; the doc declares its evidence boundary; and a Python **mirror** of the
  panel's flat-object reader is run against the sealed record, so the panel's extraction keys cannot
  silently drift from the record.
- `tests/test_mq5_panel_conformance.py` — discovers `Panel*.mq5` by name and enforces the panel
  contract: handlers, symmetric subscriptions, no blocking `Sleep(`, at least one `#property`.
- `harness.mq5_lint.lint_mq5` and `harness.parity.check_ea` — the fleet's compiler-free static
  gates: the mandatory `INVARIANT` markers, a `BOOK-REF` provenance line, no entry without a stop,
  no unbounded loop, no hardcoded lot/stop/price constant. Both return `[]` (zero problems) for
  this panel.

Every check above is compiler-free and hermetic. The compile is the one non-hermetic gate, and it
is quoted verbatim rather than summarised.

*This file is a NEW listing document. It does not edit `docs/LISTINGS_PANEL_SUITE.md`, which carries
a strict may-use traceability guard, and it does not edit any test.*
