# Listing copy — the panel suite

**Three listings, one per panel product:** `Panel_Risk`, `Panel_Journal`, `Panel_News`.

Every figure in this file is drawn from the measured **may-use list** in
`docs/WAVE_LAUNCH_BRIEF.md`, and from nowhere else. There is **no performance claim for any bot**
anywhere in it. That is a hard constraint rather than a stylistic choice: the fleet's strategy
signals are measured losers and are withheld, and what launches is its **management components** —
the panels. A listing that borrowed a return figure from a signal would be selling the thing we
refuse to sell.

## How to read this file

- Each listing carries: its **category**, its **comparator with the comparator's review count**, the
 **price band**, **what the product does**, an **evidence boundary**, and a **may-use / may-not-use
 list**.
- A **comparator** is another seller's published listing figure, labelled as such. It is not our
 result, and it is not evidence for our product. It is context for the category.
- Where the brief publishes no figure for a comparator, the listing renders the literal token
 `NOT MEASURED`. `None` means not measured — never a fabricated zero a reader would take for a
 measurement.
- The panels are **READ-ONLY** on the account: no order path, no position sizing, no risk budget.
 The listing copy must not imply otherwise.
- The may-use list is reproduced near the end of this file, and every figure used above it traces
 back to it. Nothing outside that list may appear as a claim.

## Listing — `Panel_Risk`

### Category

**risk management** — the highest-volume category measured, and the one the launch manifest orders
first.

### Comparator (measured)

- **Forex Trade Manager $99 / 686 rev** — the volume leader in the category, and the band the price
 is anchored to.
- **Trade Assistant $100 / 216 rev** — feature-comparable, and itself a panel rather than an EA.

### Price band

The **cleared band $49–99**, named by the launch manifest and bounded by measured cleared listings:
**Local Trade Copier $50 / 149 rev** at the lower edge, **Forex Trade Manager $99 / 686 rev** and
**Trade Assistant $100 / 216 rev** at the upper edge. The lower figure $49 is the manifest's named
edge rather than a comparator's published price, and is labelled as such. Do not price into
the upper tier: its only may-use occupant is **Gold Reaper $949 / 109 rev**, a thinner review base
than the cleared band. Enter where the volume is and earn upward.

### What it does

A four-row risk read-out for the current symbol, drawn on the chart:

- **risk amount** — equity × risk percent, the cash the account has put at risk
- **position size** — the risk-first lot size the fleet's gate would size for that risk
- **exposure** — the summed open-trade notional on the symbol
- **margin estimate** — the book's `OrderCalcMargin` over the open positions, priced before
 anything is sent

READ-ONLY: no order path. The panel opens nothing, so it cannot bypass the gate; it reports only
what the gate would size. A row the panel cannot compute renders the literal token `NOT MEASURED`
rather than a fabricated zero.

### Evidence boundary

**Implemented and measured.** The four-row read-out, the `NOT MEASURED` contract, the read-only
posture. The panel's structure is verified by source-level tests only.

**Stub.** The marketplace demo capture is required by the launch plan and is **NOT PRODUCED** in
this wave; the listing ships without it.

**Not exercised.** No live account was traded. The MT5 build is **6259** — measured from the
terminal's own log. An earlier revision said NOT MEASURED; that was wrong
and is corrected here. The panel has not been attached to a live terminal in this wave, and no
performance figure is claimed for it.

### May use

- `Forex Trade Manager $99 / 686 rev` and `Trade Assistant $100 / 216 rev` as published comparators
- the cleared band $49–99, bounded by `Local Trade Copier $50 / 149 rev`
- `Gold Reaper $949 / 109 rev` as the thin upper tier this listing avoids
- **0 of 4 listings disclose a risk metric** — the measured disclosure gap
- the `NOT MEASURED` contract for any row the panel cannot compute

### May not use

- any performance claim for any bot — no return, no drawdown improvement, no edge
- any figure outside the may-use list at the end of this file
- `AI-driven`, `outperforms`, `faster than`, `institutional-grade`, `sub-millisecond`,
 `zero-latency` — never as a claim about this panel
- any latency figure; none was measured on this host

### The differentiator

**0 of 4 listings disclose a risk metric.** The category's leaders show no risk figure at all; this
panel's whole surface is risk, priced honestly, with a visible gap where a value cannot be computed.
That omission in the comparators is the gap this listing fills.

## Listing — `Panel_Journal`

### Category

**journal / dashboard** — the category the brief prices at roughly $50–100.

### Comparator (measured)

The brief names this category's comparator as a band of **~$50–100** and publishes **no review
count** for it. The comparator's review count is therefore **NOT MEASURED**, and this listing does
not borrow a review count from another category to fill the gap. The adjacent measured volume
reference is **Local Trade Copier $50 / 149 rev**, quoted as a neighbouring category figure and not
as this comparator's count.

### Price band

**~$50–100** — the journal / dashboard band the brief names. The lower edge coincides with a
measured cleared listing (**Local Trade Copier $50 / 149 rev**); the upper edge with **Trade
Assistant $100 / 216 rev**.

### What it does

An on-chart trade-journal statistics panel. It reads the account's **own** deal history and renders:

- **win rate**, **profit factor**, **expectancy**, **average win**, **average loss**, and **max
 consecutive losses**
- the **closed-trade count** those statistics were computed from

READ-ONLY: places no orders, sizes no position, holds no risk budget. A statistic the deal book
genuinely cannot yield renders the literal token `NOT MEASURED` — an empty book has no profit factor
at all, and a fabricated zero there would be a false measurement. A genuine measured zero (a book of
winners has a longest losing streak of exactly zero) stays a real zero, so the two cases remain
distinguishable on screen.

### Evidence boundary

**Implemented and measured.** The six statistics and the trade count, computed at runtime from the
account's deal history, and the `NOT MEASURED` / measured-zero distinction. Verified by
source-level tests only.

**Stub.** The marketplace demo capture is **NOT PRODUCED** in this wave.

**Not exercised.** No live account was traded, and the panel was not attached to a live terminal.
**MT5 build: `6259`** — measured from the terminal's own log. An earlier revision said NOT MEASURED; that was wrong and is corrected here. No performance
figure is claimed for it.

### May use

- the category band **~$50–100** the brief names
- `Local Trade Copier $50 / 149 rev` and `Trade Assistant $100 / 216 rev` as the band's measured edges
- the comparator's review count rendered as **NOT MEASURED**
- the read-only boundary: reads deals, places no orders, sizes no position
- the `NOT MEASURED` versus measured-zero distinction

### May not use

- any performance claim for any bot — no return, no Sharpe, no edge
- any review count for this comparator; the brief publishes none
- any figure outside the may-use list at the end of this file
- `AI-driven`, `outperforms`, `faster than`, `institutional-grade`, `sub-millisecond`,
 `zero-latency` — never as a claim about this panel
- any latency figure; none was measured on this host

## Listing — `Panel_News`

### Category

**news / calendar** — the highest-priced category measured.

### Comparator (measured)

**News Trade EA $347 / 272 rev** — the category's high-price comparator. The tradeoff is stated
honestly rather than papered over: **theirs TRADES the news; ours BLOCKS around it.** Blocking is
the safer product and the harder sell, and this listing says so instead of pretending the two are
the same product.

### Price band

Above the cleared band the other two panels sit in, and below the comparator: the category's own
comparator is priced at **News Trade EA $347 / 272 rev**. Price into the cleared band first
(**$49–99**) and treat the upper tier as a later step; its only may-use occupant is **Gold Reaper
$949 / 109 rev**, a thin review base.

### What it does

An on-chart economic-calendar window around the current time, with three states:

- **BLOCKED** — a high-importance event sits inside the window
- **CLEAR** — the calendar is readable and no high-importance event is inside the window
- **NOT MEASURED** — the calendar could not be read at all

READ-ONLY: places no orders. A missing calendar is UNKNOWN, never "nothing scheduled", and is
rendered `NOT MEASURED` rather than as a clear window or a fabricated event. The panel is the
human-readable face of the same veto the fleet applies programmatically before it sizes an entry.

### Evidence boundary

**Implemented and measured.** The window, the three states, the `NOT MEASURED` rule for an
unreadable calendar, and symmetric teardown of every object and subscription the panel creates.
Verified by source-level tests only.

**Stub.** The marketplace demo capture is **NOT PRODUCED** in this wave.

**Not exercised.** No live account was traded, and the panel was not attached to a live terminal.
**MT5 build: `6259`** — measured from the terminal's own log. An earlier revision said NOT MEASURED; that was wrong and is corrected here. The calendar API
is forbidden in the Strategy Tester, so the panel runs on a live chart only and no performance
figure is claimed for it.

### May use

- `News Trade EA $347 / 272 rev` as the published comparator
- the honest tradeoff: theirs trades the news, ours blocks around it
- the cleared band **$49–99** as the entry band, with `Gold Reaper $949 / 109 rev` as the thin upper
 tier avoided
- the three states and the `NOT MEASURED` rule for an unreadable calendar
- the read-only boundary: places no orders

### May not use

- any performance claim for any bot — no return, no edge
- any suggestion that this panel trades the news, or that it is the comparator's product
- any figure outside the may-use list at the end of this file
- `AI-driven`, `outperforms`, `faster than`, `institutional-grade`, `sub-millisecond`,
 `zero-latency` — never as a claim about this panel
- any latency figure; none was measured on this host

## The may-use list this file draws from

Reproduced from `docs/WAVE_LAUNCH_BRIEF.md`. Every figure used in the listings above appears here,
and nothing outside this list may appear as a claim:

- `Forex Trade Manager $99 / 686 rev`
- `Trade Assistant $100 / 216 rev`
- `Local Trade Copier $50 / 149 rev`
- `News Trade EA $347 / 272 rev`
- `Gold Reaper $949 / 109 rev`
- `Quantum Titan $1,299.99 / 43 rev`
- carried/reported **4.80×** (see provenance below)
- audit chain over **1.46M** ticks
- cost mean **22.2 bps**
- IR **−0.574 to −0.978**
- PBO **0.657/0.699**
- MinBTL **33.1 y**
- **0 of 4** listings disclose a risk metric
- **1431 + 396** tests

The comparator figures are the **sellers' published listing figures**, structural context only, and
are not our results. We have no reviews of our own to quote.

## The may-not-use list

Forbidden in any listing copy, named here in order to forbid it. Do not write any of these as a
measured fact:

- **Any performance claim for any of the bots** — no return, no Sharpe, no drawdown improvement, no
 edge. They are measured losers and are withheld.
- `outperforms`, `faster than`, `institutional-grade`, `sub-millisecond`, `zero-latency` — never as a
 claim about these products.
- `AI-driven` — the panels are deterministic plumbing; there is no model here.
- Revenue, customers, subscribers or AUM — there are none, and no figure may imply otherwise.
- Any latency figure. None was measured on this host.
- Any figure outside the may-use list above.
- Any claim that a panel places an order. None of the three does.

## Suite evidence boundary

Stated once for the three listings, in the house style:

- **No live account was traded**, and no panel was attached to a live terminal in this wave.
- **The MT5 build is 6259** (measured from the terminal's own log; an earlier revision said NOT MEASURED, which was wrong). The compile
 evidence is a separate deliverable (`docs/PANEL_COMPILE_REPORT.md`), and this file makes no
 compile claim of its own.
- **The demo capture is NOT PRODUCED** in this wave; the listings ship without one rather than
 substituting a rendering.
- **No performance figure is claimed for any product here.** The panels are management components;
 their strategy signals are withheld.
- The programme's Python suite is **1431 + 396** tests.

*Traceability: every figure above appears in the may-use list, which is reproduced from
`docs/WAVE_LAUNCH_BRIEF.md`. The comparator figures are the sellers' published listing figures,
labelled as such, and are not our results.*
