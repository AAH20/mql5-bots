# Listings — `Panel_Journal` and `Panel_News`

Two listings, one per panel product. Each carries its own title, short description, feature bullets
and **its own may-use number list**. Nothing in either listing is a performance claim: the fleet's
strategy signals are measured losers and are withheld, and what launches is its **management
components** — the panels. A listing that borrowed a return figure from a signal would be selling
the thing this programme refuses to sell.

Both panels are **READ-ONLY on the account**: neither has an order path, neither sizes a position,
neither holds a risk budget. Every figure below is either a published figure of another seller's
listing (labelled as such and never our result), a structural fact about the panel verified against
its own source and product document, or the measured MT5 build string. Where a figure does not
exist it renders the literal token `NOT MEASURED` — never a fabricated zero a reader would take for
a measurement.

---

## What you see in the first 60 seconds

Both panels draw the moment they are attached to a chart — no configuration, nothing to set up.

- **`Panel_Journal`** draws four pages of eight rows over the account's own closed deals —
  `Performance`, `Distribution`, `Streaks and drawdown`, `Timing` — switched with its own `Prev` /
  `Next` buttons. **Look first at the `Performance` page**: `Win rate`, `Profit factor`,
  `Net realised` and `Gross profit`, recomputed from the account's own book, never a stored figure.
- **`Panel_News`** draws one thing — the blackout state: `BLOCKED`, `CLEAR`, or the literal
  `NOT MEASURED`. **Look first at the `blackout lifts in N min` row** when the state is `BLOCKED`.
- **READ-ONLY: neither panel places a trade — there is no order path in either.** No `OrderSend`,
  no `PositionOpen`, no `TRADE_ACTION_DEAL`, no `CTrade`. They read and draw; they open nothing.

---

## Listing — `Panel_Journal`

### Title

**Panel_Journal — the trade journal that is a record, not a dashboard.**

### Short description

A read-only on-chart panel that renders a trade journal over the account's own closed deals — four
pages of eight rows, switched with the panel's own `Prev` / `Next` buttons. Every row is recomputed
at runtime from the account's own deal history, never from a stored figure, and a statistic the book
cannot yield shows the literal token `NOT MEASURED` rather than a fabricated zero. It places no
orders, sizes no position and holds no risk budget.

### What it does — feature bullets

- **Four pages, eight rows each** — `Performance`, `Distribution`, `Streaks and drawdown`, `Timing`,
  switched with the panel's own `Prev` / `Next` buttons.
- **Performance** — `Win rate`, `Profit factor`, `Expectancy`, `Net realised`, `Gross profit`,
  `Gross loss`, `Payoff ratio`, `Closed trades`.
- **Distribution** — `Wins`, `Losses`, `Break-even`, `Average win`, `Average loss`, `Largest win`,
  `Largest loss`, `Median trade`.
- **Streaks and drawdown** — `Max consecutive wins`, `Max consecutive losses`,
  `Max realised drawdown`, `Recovery factor`, `Peak realised P&L`, `Trough realised P&L`,
  `Current streak`, `Closed trades`.
- **Timing** — `Average trade duration (s)`, `Average win duration (s)`, `Average loss duration (s)`,
  `Longest trade duration (s)`, `Shortest trade duration (s)`, `Trades timed`, `Trades untimed`,
  `Closed trades`.
- **Every figure is derived, not stored** — each row is computed at runtime from the account's own
  deal history (`HistorySelect` → `HistoryDealGetTicket` → `HistoryDealGetDouble`), over the
  account's own closed deals, never from a stored figure.
- **It refuses to fabricate** — a statistic the deal book genuinely cannot yield renders the literal
  token `NOT MEASURED`; a genuinely measured zero still renders `0.0000`. The two stay
  distinguishable on screen. The rule is structural: every row is written through one function, and
  that function returns the `NOT_MEASURED` constant for any statistic whose measured flag is false.
- **READ-ONLY: no order path.** The panel opens nothing, closes nothing and modifies nothing. It
  contains no `OrderSend`, `OrderClose`, `OrderModify`, `OrderDelete`, `PositionOpen`,
  `PositionClose`, `PositionModify` or `CTrade`. It sizes nothing and holds no risk budget.

### The record — why this panel exists

This panel's reason to exist is the **record**. A journal whose numbers are typed into a stored
figure can be edited to look better; a journal recomputed from the account's own deal book cannot.
That provenance is the product: every row traces to the account's own closed deals at the moment the
panel draws, and where the book cannot yield a figure the panel says so rather than printing a
number a reader would take for a measurement.

**Stated plainly, so it is not blurred.** The panel itself is read-only and writes no hash chain.
The programme ships a tamper-evident SHA-256 audit chain as plumbing (`mql5/include/AuditTrail.mqh`,
built on MQL5 §7.4 Cryptography), and that chain is the companion artifact for the enforcement
record — the thing the category's top utilities do not offer. This listing does not claim the panel
writes it. The panel's own claim is narrower and true: the record it shows is **derived from the
account's own book at runtime, and it refuses to fabricate**.

### Category

**journal / dashboard.**

### Comparator (measured)

**Trade Journal & Dashboard ~$50–100** — the comparator band the product document names. The
comparator's review count is **NOT MEASURED**: the wave briefs publish none, and this listing does
not borrow a review count from another category to fill the gap.

### Price band

**~$50–100** — the journal / dashboard band. The lower edge coincides with a measured cleared listing
(**Local Trade Copier $50 / 149 rev**); the upper edge with **Trade Assistant $100 / 216 rev**. The
final price is a separate deliverable; this listing states the band, not a price.

### The differentiator

The category's top utilities render a summary a user reads. This panel renders a **record derived
from the account's own book** — every figure recomputed at runtime, an unmeasurable statistic refused
rather than fabricated, and no stored snapshot the seller controls. That is a structural observation
about the comparators' listings, not a performance comparison: we have not run their code.

### Evidence boundary

**Implemented.** The panel source at `mql5/Panel_Journal.mq5` (four pages, the deal-history read, the
timing pass, and the page switch), its hermetic Python mirror at
`src/mql5bots/panel/journal_view.py`, and `tests/test_panel_journal_product.py`. The panel was
compiled on this host; `docs/PRODUCT_PANEL_JOURNAL.md` quotes the log line `Result: 0 errors,
0 warnings`.

**Stub / not exercised.** The panel has **not been attached to a chart** on this host, and **no
Strategy Tester run was made**. Its deal-history path has never executed against a real terminal; the
MQL5 arithmetic has not run. No live or demo account was traded, and no order was ever sent — the
panel has no order path. No screenshot or session capture was produced here.

**MT5 build: `6259`** — read from the terminal's own log. No performance figure is claimed for this
panel.

### May use

- the category band **~$50–100**
- `Local Trade Copier $50 / 149 rev` and `Trade Assistant $100 / 216 rev` as the band's measured edges
- the comparator's review count rendered as **NOT MEASURED**
- the panel's structure: **four pages of eight rows** (32 rows)
- the read-only boundary: reads deals, places no orders, sizes no position
- the `NOT MEASURED` versus measured-zero distinction
- `MT5 build 6259`

### May not use

- any performance claim for this panel or for any bot — no return, no Sharpe, no edge
- any review count for the journal comparator; none is published
- any claim that the panel writes or verifies a hash chain — it is read-only and does not
- `outperforms`, `faster than`, `institutional-grade`, `sub-millisecond`, `zero-latency`, `AI-driven`
  — never as a claim about this panel
- any latency figure; none was measured on this host
- any commercial figure for us — no customers, no revenue, no subscribers, no AUM

---

## Listing — `Panel_News`

### Title

**Panel_News — the news blackout window. It blocks the release; it does not trade it.**

### Short description

A read-only on-chart panel whose one product is the BLOCKED state. It reads the terminal's economic
calendar, holds the trader out of the window around a high-importance event, and answers the three
questions a blocked trader actually has — not one. It places no orders, sizes no position and holds
no risk budget.

### What it does — feature bullets

- **Three states** — `BLOCKED`, `CLEAR`, or the literal `NOT MEASURED`.
- **`blackout lifts in N min`** — when the blackout ends; the panel's headline row.
- **`blackout events: N`** — how many HIGH-impact events are holding the block (a measured count).
- **`blocked currencies: USD EUR`** — which currencies are holding the block, read from each event's
  own country record (`CalendarCountryById` → `country.currency`), never guessed from the chart's
  symbol.
- **`detail` / `window`** — the holding events and their currencies, the look-ahead (`+/-N min`) and
  the panel's current time.
- **`book`** — the live book from the DOM subscription, or `NOT MEASURED`.
- **`calendar changes since poll: N`** — calendar revisions seen since the last poll.
- **The cooldown is declared, not implied** — `InpBlackoutMinutes` is an input, so the window opens
  ahead of the release and stays shut for a declared cooldown after it.
- **READ-ONLY: no order path.** The panel opens nothing, modifies nothing and closes nothing. It
  only reads and draws.

### The honest inversion — stated, not hidden

The category's proven listing — **News Trade EA ($347, 272 reviews)** — **TRADES** the news event: it
takes a position into the release. **This product BLOCKS around it**: it holds the trader out of the
window and shows when the block lifts. The two are **not the same product**, and this listing says so
rather than pretending they are.

- **Ours is the safer product.** It removes the trader from the window where spread widens and fills
  slip, and it makes no claim about the direction of the release.
- **Ours is the harder sell.** A trader who wants the release is not the buyer; a trader who has been
  stopped out by one is. The listing sells the veto, not a return.

**A buyer who discovers the difference later is a refund; a buyer who reads it now is qualified.**
That is why the inversion is in the listing, in plain words, and not left for the small print.

### Category

**news / calendar** — the highest-priced category measured.

### Comparator (measured)

**News Trade EA $347 / 272 rev** — the category's high-price comparator, and the product that trades
the release. Quoted as another seller's published listing figure, not our result.

### Price band

The entry band is the cleared band the other panels sit in, **$49–99**; the comparator sits far above
it at **$347**. The final price is a separate deliverable; this listing states the band, not a price.

### Evidence boundary

**Implemented.** The panel source at `mql5/Panel_News.mq5`, its source-level contract at
`tests/test_panel_news_source.py`, and the product document. The deepened BLOCKED state, the
`InpBlackoutMinutes` cooldown, the lift row, the holding-event count and the blocked-currency set are
each rendered through a named renderer, and each carries the literal `NOT MEASURED` for the
unreadable path.

**Stub / not exercised.** No `.mq5` was compiled by this unit and the panel was **not attached to a
chart**. The calendar path is **not exercised**: the calendar API is forbidden in the Strategy Tester
(`FUNCTION_NOT_ALLOWED` 4014), so the panel runs on a live chart only. No live or demo account was
traded, and no order was ever sent — the panel has no order path. No screenshot or session capture
was produced here.

**MT5 build: `6259`** — read from the terminal's own log. No performance figure is claimed for this
panel.

### May use

- `News Trade EA $347 / 272 rev` as the published comparator
- the honest inversion: theirs trades the news, ours blocks around it — safer product, harder sell
- the cleared entry band **$49–99**
- the three states and the `NOT MEASURED` rule for an unreadable calendar
- the read-only boundary: places no orders
- `MT5 build 6259`

### May not use

- any performance claim for this panel or for any bot — no return, no edge
- any suggestion that this panel trades the news, or that it is the comparator's product
- `outperforms`, `faster than`, `institutional-grade`, `sub-millisecond`, `zero-latency`, `AI-driven`
  — never as a claim about this panel
- any latency figure; none was measured on this host
- any commercial figure for us — no customers, no revenue, no subscribers, no AUM

---

## The may-use numbers, in one place

- Journal band **~$50–100** — source: `docs/PRODUCT_PANEL_JOURNAL.md`, `docs/WAVE_LAUNCH_BRIEF.md`
- `Local Trade Copier $50 / 149 rev`, `Trade Assistant $100 / 216 rev` — source:
  `docs/WAVE_LAUNCH_BRIEF.md`
- Journal comparator review count: **NOT MEASURED** — no brief publishes one
- Journal structure: **four pages of eight rows** (32 rows) — source: `docs/PRODUCT_PANEL_JOURNAL.md`;
  `src/mql5bots/panel/journal_view.py` `JOURNAL_PAGES`
- `News Trade EA $347 / 272 rev` — source: `docs/WAVE_LAUNCH_BRIEF.md`, `docs/PRODUCT_PANEL_NEWS.md`
- News states: **three** — `BLOCKED`, `CLEAR`, `NOT MEASURED` — source: `docs/PRODUCT_PANEL_NEWS.md`
- Cleared entry band **$49–99** — source: `docs/WAVE_LAUNCH_BRIEF.md`
- `MT5 build 6259` — measured from the terminal's own log

The comparator figures are the **sellers' published listing figures**, structural context only, and
are not our results. We have no reviews of our own to quote.

## What this file does not claim

- No performance claim for any bot, anywhere. The 14 strategy bots are measured losers and are
  withheld; what launches is the panels.
- No commercial claim — no customers, no revenue, no subscribers, no AUM.
- No claim that either panel places an order. Neither has an order path.
- No latency figure. None was measured on this host.
- No price. The band is stated; the price is a separate deliverable.
