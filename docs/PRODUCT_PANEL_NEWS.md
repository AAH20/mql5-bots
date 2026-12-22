# Panel_News — the economic-calendar blackout window

**Not a signal. Not an EA. A read-only on-chart panel whose one product is the BLOCKED state.**

`mql5/Panel_News.mq5` is the **news / calendar** product of the panel suite. It reads the
terminal's economic calendar, draws the window around the current moment, and answers the three
questions a blocked trader actually has — not one:

| Row | What it shows |
|---|---|
| `status` | `BLOCKED`, `CLEAR`, or the literal `NOT MEASURED` |
| `detail` | the holding events and their currencies, or the nearest scheduled event |
| `window` | the look-ahead (`+/-N min`) and the panel's current time |
| `blackout lifts in N min` | **when the blackout ends** — the product's headline row |
| `blackout events: N` | how many HIGH-impact events are holding the block (a measured count) |
| `blocked currencies: USD EUR` | which currencies are holding the block |
| `book` | the live book from the DOM subscription, or `NOT MEASURED` |
| `calendar changes since poll: N` | calendar revisions seen since the last poll |

Every one of the blackout rows is written through its own renderer, so each carries its own
honest unknown path rather than inheriting one from a neighbour.

## The blackout, stated exactly

A HIGH-importance event at time `t` holds the blackout while the panel's clock `now` is inside
`[t − InpWindowMinutes, t + InpBlackoutMinutes]`. It opens the window ahead of the release and
stays shut for the cooldown after it. `InpBlackoutMinutes` is an **input**, not a constant, so
the cooldown is declared rather than implied.

`NOT MEASURED` is a value, not a failure. When the calendar cannot be read — disabled by input,
a failed `CalendarValueHistory`, or `ERR_CALENDAR_TIMEOUT` — every blackout row renders the
literal `NOT MEASURED`. It is never a fabricated `0`, because a genuinely measured zero
(`blackout events: 0` in a quiet window) has to stay distinguishable from an unknown. The
blocked currencies come from each event's own country record
(`CalendarCountryById` → `country.currency`), never guessed from the chart's symbol.

## The tradeoff, stated honestly

This is the part the listing must not paper over. The category's proven listing — **News Trade EA
($347, 272 reviews)** — **TRADES** the news event: it takes a position into the release. This
product **BLOCKS** around it: it holds the trader out of the window and shows when the block
lifts. The two are **not the same product**, and the listing says so.

- **Blocking is the safer product.** It removes the trader from the window where spread widens
 and fills slip, and it makes no claim about the direction of the release.
- **Blocking is the harder sell.** A trader who wants the release is not the buyer; a trader who
 has been stopped out by one is. The listing sells the veto, not a return.

## Read-only on the account

The panel **places no orders**, sizes no position, and holds no risk budget. It has **no order
path**: it opens nothing, modifies nothing and closes nothing. `NewsBlocked` exposes the veto
as a value an EA may consult before it sizes an entry, but the panel itself only reads and draws.

## Evidence boundary

**Implemented.** The panel source at `mql5/Panel_News.mq5`, its source-level contract at
`tests/test_panel_news_source.py`, and this document.

**Stub / not exercised by this unit.**

- No `.mq5` was compiled by this unit, and the panel was **not** attached to a chart. The
 compile is reported separately by the wave's compile unit.
- **No live account was traded**, and no demo account was traded. No order was ever sent — the
 panel has no order path.
- The calendar path is **not exercised**: the calendar API is FORBIDDEN in the Strategy Tester
 (`FUNCTION_NOT_ALLOWED` 4014), so the panel runs on a live chart only. No screenshot or
 session capture was produced here.
- No performance figure is claimed for the panel, because none was measured.

**MT5 build: `6259`** — read from the terminal's own log. An earlier revision of this document said NOT MEASURED; that was wrong — the number is in the terminal log, and it is corrected here. The toolchain is separately measured: MetaTrader 5 is installed as the macOS `net.metaquotes.wine.MetaTrader5` bundle and driven under Wine.

## How the panel is checked

Static, without a compiler. `tests/test_panel_news_source.py` asserts, over the source text,
that the panel declares its handlers, that its object prefix is `ChartID`-derived, that
teardown deletes what it created, that subscriptions are symmetric, and that the calendar is read
via `CalendarValueHistory` / `CalendarValueLast`. It then pins the deepened BLOCKED state: the
`InpBlackoutMinutes` cooldown is declared; the lift row, the holding-event count and the
blocked-currency set are each rendered through a named renderer; and **every one of those
renderers carries the literal `NOT MEASURED` for the unreadable path** — checked by a helper that
is itself proven against a deliberately leaky fixture. `harness.mq5_lint.lint_mq5` reports zero
problems for the file.

**This document claims no compile and no Strategy Tester pass.** What is proven is structure and
static conformance; what is not is runtime behaviour on a chart.
