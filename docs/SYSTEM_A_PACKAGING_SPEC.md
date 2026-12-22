# System A — "Verifiable Risk Governance for MT5" (packaging spec)

**Not a signal. Not an EA. A tool + plumbing whose every claim is already measured.**

This is the first listable product, and it is deliberately the *only* one, because it is the one
artifact in the programme whose evidence survives re-running. The 14 bots are withheld:
`marketplace-product-positioning` lists a **measured loser as nothing, at any price**.

## Component inventory — with the evidence each carries

| Component | Source | Measured evidence (this session) |
|---|---|---|
| **Publication gate** | `dccsignals/gate.py` | REFUSES a report missing IR / PBO / MinBTL / cost sweep. Treats `None` as a refusal, not a pass: a zero-active-risk strategy's `information_ratio=None` was refused, not passed |
| **Concentration + boundary-artifact detector** | `mql5-bots/tools/mql5_concentration_fix.py` | Found **+16,405.81 carried on a −19,684.62 realised loss** (5.0× the reported net) that the reports hid; rejects all 7 fleet bots |
| **Audit chain** | `mql5-bots/mql5/include/AuditTrail.mqh` | SHA-256 chain verified `chain_ok=true seal_ok=true` over **1.46M ticks** |
| **Cost model** | `dccsignals/costs_impl.py` | Mean **22.2 bps** at $1M notional (max 77.1), per-symbol, returns `None` when it cannot price — **4.44× the flat 5 bps assumption** |
| **Validation adapter** | `dccsignals/validation.py` | PBO / deflated Sharpe / MinBTL / IR via `signalterm`; **343 tests** green |

## Two shapes over one core (shape is why a product sells)

The skill is explicit that shape decides: a **panel a discretionary user clicks** outsells a
library an engine imports. Ship both.

- **Panel shape** (ICP A, B): a GUI that shows, per open position — entry, stop, take-profit, money
 at each level, **and the current unrealised loss when there is one**. That last item is the whole
 product: the top experts' hero images show **no drawdown, no stop, no balance**, and that omission
 is the gap.
- **Library shape** (ICP C): `#include <RiskGovernance.mqh>` exposing the gate + detector as
 plumbing an EA author imports. Described as plumbing, **never as a signal and never as "AI"**.

## ICP fit

| ICP | Need | What they get | Evidence they can check |
|---|---|---|---|
| **A — prop-firm constrained trader** | enforce daily-loss / max-drawdown caps | the panel's cap enforcement + refusal log | margin cap proven on 1-minute-OHLC bars; gate refusals |
| **B — risk-averse discretionary trader** | see the loss before it happens | levels + money per level + live unrealised loss | the category's own omission |
| **C — MQL5 EA author / small vendor** | verify their own EA pre-listing | the library + the validation report | 343 tests; the gate's refusal semantics |
| **NOT an ICP** | wants a profitable bot | nothing — we have none | — |

## Pricing and placement

- **Enter the volume band ($39–149)** — the band with transactions in it (Trade Assistant:
 216 reviews, **38,712 downloads** at $100).
- **Do not price into the $700–950 enforcement tier.** The Patch ($950) and Floor Watch ($700) both
 carry **zero reviews** — an asking price, not a cleared one.
- **Never quote the $30,000 anchor as a price.** Its rent is $139–249; the buy figure is a sticker.

## Distribution

The **broker channel** — the standing 12-squad / 330-agent-slot GTM motion — is an asset no
competitor listing has. Pair it with the published negative results (System B) as the proof of
integrity that earns the right to be believed.

## May use / may not use in listing copy

**May use:** the gate refuses an unmeasured statistic; the detector found a 5.0× carried-profit
gap; the audit chain verified over 1.46M ticks; the cost model's measured 22.2 bps mean; 343 tests;
`chain_ok=true seal_ok=true`.

**May NOT use:** any performance claim for any bot; "outperforms"; "faster than";
"institutional-grade"; revenue, customers, subscribers, AUM; "AI-driven"; any latency figure
(none was measured on this host); anything implying we beat Bloomberg/Refinitiv.

## Open item that gates a FUTURE listing (not this one)

System A can ship now. A **bot** listing cannot, and the gate for it is the held-out test now
running: the v2 rules scored on 2010-01-01..2020-10-13, a window provably disjoint from the one
that motivated them. Until that number is in and positive, no bot is listable — and if it is
negative, the honest listing remains System A alone.
