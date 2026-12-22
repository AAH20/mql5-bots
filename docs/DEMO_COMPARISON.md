# Demo comparison — our panel vs. the top MT5 Market listings

Measured 2026-10-13 against live MQL5 Market listing pages and their **actual marketing
screenshots** (downloaded from `c.mql5.com`, not described from memory).

## The listings we compared against

| Listing | Rating | Reviews | Price | Demo downloads |
|---|---|---|---|---|
| Trade Assistant MT5 (Kravchenko) | 4.43 | 282 | $100 | **38,712** |
| Trade Journal and Dashboard (Pham) | — | 2 | $30 | **3** |
| Forex Trade Manager MT5 (InvestSoft) | 4.98 | 686 | $99 | — |
| Local Trade Copier EA MT5 | 4.94 | 149 | $50 | — |

**Read the demo-download count, not the rating.** Trade Assistant and Trade Journal both
carry a rating; one has 38,712 demo downloads and the other has 3. Rating is cheap to
accumulate, downloads are not.

## What the top listing actually shows

The Trade Assistant screenshot is a **real MT5 session capture** — a live EURUSD M15
candlestick chart with an open position drawn on it:

- entry / take-profit / stop-loss lines
- a shaded **green profit zone** above entry and a **red loss zone** below
- right-edge labels carrying real money: `TP 377 | 271.44 USD | 3.03% | 1.16692`,
 `Buy | 0.72 | -15.84 USD | 1.16315`, `SL 123 | -88.56 USD | 0.99% | 1.16192`

The single most instructive detail: **the position is currently in a small loss
(−15.84 USD) and the marketing screenshot does not hide it.** The listing still sells,
because the loss is *bounded and legible* — the stop is visible, the money at the stop is
visible. That is the whole product promise in one image: *you can see exactly what you
stand to lose.*

## What we now ship

`docs/media/panel_demo.gif` — 5 frames, 1800×1040, built by
`tools/build_panel_demo.py`, which **computes every value from the shipped code**
(`mql5bots.panel.risk_view`, `journal_view`). Nothing on the image is hand-typed.

| Frame | Shows | Numbers |
|---|---|---|
| `chart_trade` | On-chart view: entry/TP/SL lines, green + red zones, panel | Risk at stop **885.60 USD**, reward **2,714.40 USD**, **3.07 : 1**, 8.86% of equity |
| `risk_configured` | Risk tab with a real position | Risk amount **100.00 USD**, position size **10.00 lots** |
| `risk_uncomputable` | Risk tab with nothing to size against | **NOT MEASURED** — correct |
| `journal_populated` | Journal over 5 closed trades | win rate, profit factor, expectancy, avg win/loss, max consecutive losses |
| `journal_empty` | Journal on an empty book | **NOT MEASURED** — an absence, not a 0.00% |

## Where we match the leader

| Dimension | Trade Assistant | Us |
|---|---|---|
| On-chart trade levels | yes | yes |
| Money at each level | yes | yes |
| Green/red risk zones | yes | yes |
| Shows a losing position honestly | yes | yes (`Open P/L −15.84 USD`) |
| Values computed from real code | not verifiable from the listing | yes, reproducible by one command |

## Where we are behind, stated plainly

1. **It is a rendered layout, not a screen capture.** Theirs is a live MT5 session. Ours
 is a faithful rendering of what `Panel_Risk.mq5` draws, and the frame says so in its
 own footer. Closing this needs MT5 driven, which is blocked (below).
2. **No free demo listed yet.** Trade Assistant has 38,712 demo downloads; that is its
 demand engine. We have no listing at all.
3. **No review history.** 686 and 282 reviews are years of accumulation we cannot buy.
4. **No track record on a real broker feed.** Our numbers are FRED close-only SP500 —
 gross, no spread, no slippage.

## What "fix everything NOT MEASURED" can and cannot mean

Two of the five frames show `NOT MEASURED`, and that is the **correct** output, not a bug
to be papered over:

- **Risk tab with no position:** there is no stop distance and nothing open, so position
 size, exposure and margin are genuinely uncomputable. A `0.00` there would be a
 fabricated measurement.
- **Empty journal:** an empty book is an *absence of trades*, not a win rate of 0.00%.
 Printing `0.00%` would say "you lost every trade" about a book that never traded.

The thing that **was** genuinely broken and is now fixed: the demo passed `risk_pct = 1.0`
where `risk_view` expects a **fraction** (`0.01 == 1%`), so the panel showed `10,000.00`
at risk and `1,000 lots`. It now shows `100.00` and `10.00 lots`.

## Open defect, surfaced not hidden

`risk_view._exposure` computes `sum(lots * entry)`. For FX that is not a currency
notional: 10 lots of EURUSD is roughly **1.1 million USD** of exposure, not `0.55`. The
module's own tests pin the `lots * entry` convention, so this is a **design decision to
make**, not a silent edit — changing it would require updating the tests that define the
contract. `risk_rows` has no consumers outside its own tests, so the change is safe when
you want it.

## Blocked

A real screen capture needs MT5 driven through the Strategy Tester. That remains blocked:
`computer_use focus_app` is approval-gated (`"The user has NOT consented to this action"`),
and the demo account password was exposed in-transcript and should be rotated before use.
