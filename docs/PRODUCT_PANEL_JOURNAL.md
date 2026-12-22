# Panel_Journal — the trade-journal statistics panel

**A read-only on-chart panel that renders a trade journal over the account's own closed deals.**
Four pages of eight rows, switched with the panel's own `Prev` / `Next` buttons. It places no
orders, sizes no position and holds no risk budget.

| | |
|---|---|
| **Product** | `mql5/Panel_Journal.mq5` → `Panel_Journal.ex5` |
| **Category** | journal / dashboard |
| **Comparator (measured)** | Trade Journal & Dashboard **~$50–100** |
| **Boundary** | READ-ONLY on the account. No order path. |

The comparator band is the measured figure this unit is allowed to cite. **No price is asserted
here and no listing copy is written here** — listing copy for the three panels is a separate
deliverable with its own may-use list, and duplicating it here would create two sources of truth
for the same claim.

## The four pages

Every row is computed at runtime from the account's own deal history
(`HistorySelect` → `HistoryDealGetTicket` → `HistoryDealGetDouble`), never from a stored figure.

**Performance** — `Win rate` · `Profit factor` · `Expectancy` · `Net realised` · `Gross profit` ·
`Gross loss` · `Payoff ratio` · `Closed trades`

**Distribution** — `Wins` · `Losses` · `Break-even` · `Average win` · `Average loss` ·
`Largest win` · `Largest loss` · `Median trade`

**Streaks and drawdown** — `Max consecutive wins` · `Max consecutive losses` ·
`Max realised drawdown` · `Recovery factor` · `Peak realised P&L` · `Trough realised P&L` ·
`Current streak` · `Closed trades`

**Timing** — `Average trade duration (s)` · `Average win duration (s)` · `Average loss duration (s)` ·
`Longest trade duration (s)` · `Shortest trade duration (s)` · `Trades timed` · `Trades untimed` ·
`Closed trades`

A trade's duration is the closing deal's `DEAL_TIME` minus the `DEAL_TIME` of the opening deal
that carries the same `DEAL_POSITION_ID`. A trade whose opening deal falls outside the selected
history window is counted as **untimed** rather than given an invented duration.

**What the drawdown row is, and is not.** It is the deepest fall below the high-water mark of the
cumulative **realised** curve — the running sum of closed-trade results. It is **not** an equity
drawdown and **not** an intrabar drawdown; the panel reads closed deals and nothing else. Stated
here so a reader does not assume a wider measurement than the one made.

## The honesty rule

A statistic the deal book genuinely cannot yield renders the literal token **`NOT MEASURED`**. It
is never a fabricated `0.00` a reader would take for a measurement. A genuinely measured zero still
renders `0.0000`, so the two cases remain distinguishable on screen:

| Book | `Profit factor` | `Max realised drawdown` | `Max consecutive losses` |
|---|---|---|---|
| no losers (all winners) | `NOT MEASURED` — the ratio does not exist | `0.0000` — a real measurement | `0.0000` — a real measurement |
| no winners (all losers) | `0.0000` — gross profit really is zero | measured | measured |
| empty book | `NOT MEASURED` | `NOT MEASURED` | `NOT MEASURED` |
| history unreadable | `NOT MEASURED` (every row) | `NOT MEASURED` | `NOT MEASURED` |

`Payoff ratio`, `Average loss` and `Largest loss` need at least one loser; `Average win` and
`Largest win` need at least one winner; `Recovery factor` needs a non-zero drawdown. Each of them
renders `NOT MEASURED` when its input is absent.

**The Timing page carries the same distinction one level down.** If the panel could not time a
single trade it shows `NOT MEASURED`. If it timed the book and every trade was untimed, that is a
measurement — `Trades timed: 0.0000` with `Trades untimed` showing the count it actually found.
Those two states are not the same claim and do not render the same way.

The rule is structural, not a comment: every row is written through `FormatMetric`, which is the
only function that can produce a row's value, and it returns the `NOT_MEASURED` constant for any
statistic whose `measured` flag is false.

## The read-only boundary

- The panel **has no order path**. It contains no `OrderSend`, `OrderClose`, `OrderModify`,
 `OrderDelete`, `PositionOpen`, `PositionClose`, `PositionModify` or `CTrade` — asserted by a test
 that reads the source, with a fixture proving the check can fail.
- It **sizes nothing** and **holds no risk budget**. Every number it shows is read from the
 account; the panel chooses none of them.
- It **cannot widen a risk envelope** it never touches, and there is no entry path in the file for a
 stop-loss rule to be violated by.
- Its only subscriptions are a refresh timer (`EventSetTimer` / `EventKillTimer`) and it creates no
 market-book subscription. Its chart objects are all prefixed from `ChartID`, and `OnDeinit`
 deletes exactly that prefix — so two copies on two charts cannot collide and teardown cannot
 touch another panel or the user's own drawings.

## Evidence boundary

**Implemented.**

- `mql5/Panel_Journal.mq5` — 895 lines. The panel: four pages, the deal-history read, the timing
 pass, and the page switch.
- `src/mql5bots/panel/journal_view.py` — the hermetic Python mirror:
 `journal_stats_extended` (the arithmetic the MQL5 `ComputeJournal` mirrors),
 `JOURNAL_PAGES`, `METRIC_LABELS`, `render_journal_pages_md`. Stdlib only.
- `tests/test_panel_journal_product.py` — 34 tests: the page contract, the honesty rule, the
 hand-verified statistics, the timing semantics, the read-only boundary, and the label parity
 between the mirror and the panel.

**Stub / not exercised by this unit.**

- The panel **has not been attached to a chart** on this host, and **no Strategy Tester run was
 made**. Its deal-history path has never executed against a real terminal: it is proven
 statically, and its arithmetic is proven by the Python mirror. The MQL5 arithmetic itself has
 not run.
- **No account was read and none was traded** — live or demo. No order was ever sent: the panel has
 no order path.
- **No screenshot or session capture was produced here.** A real capture with a losing state is a
 separate deliverable with its own blocking rules; this document does not substitute a rendering
 for one.
- The MQL5 page-switch behaviour (`Prev` / `Next` on a live chart) is unexercised.

**MT5 build: `6259`** — read from the terminal's own log. An earlier revision of this document said NOT MEASURED; that was wrong — the number is in the terminal log, and it is corrected here. The toolchain is separately measured: MetaTrader 5 is installed as the macOS `net.metaquotes.wine.MetaTrader5` bundle and driven under Wine.

## The compile (measured on this host)

```
$ bash ~/knowledge/mt5-install/compile_mql5.sh mql5/Panel_Journal.mq5
== Panel_Journal.mq5
 Z:\Users\ahmedhassan\knowledge\mql5-bots\mql5\Panel_Journal.mq5 : information: compiling ...
 Result: 0 errors, 0 warnings, 1094 ms elapsed, cpu='X64 Regular'
 ok compiled: 0 errors, 0 warnings -> Panel_Journal.ex5 ( 28K)
```

- **0 errors, 0 warnings** — the log's own `Result:` line, quoted verbatim.
- `Panel_Journal.ex5` — **26780 bytes**,
 SHA-256 `8614517d83ce825ac400d59b96535bb6f2fb450dc9cf79fc5c23b2acbd5ee30a`,
 mtime `2026-10-14 06:26`.
- This wrapper returns `0` when the log reports zero errors *and* the `.ex5` exists; the note that
 MetaEditor itself returns exit 1 even on success is why the log line, not the exit code, is the
 signal quoted here.

**The panel's first compile in this unit failed, and that is recorded rather than tidied away.**
MetaEditor reported `Panel_Journal.mq5(148,19) : error 203: invalid index value` — a fixed array
declared with a `const int` size, which MQL5 rejects. The array is now dynamic and sized from
`ROW_COUNT` at panel build time, and the second compile is the clean one above.

One correction to the wave's premise, from what was on disk: the brief records this panel as never
compiled, and an `.ex5` **was** present when this unit started — `mql5/Panel_Journal.ex5`, **19702
bytes**, mtime `2026-10-14 06:10`, built from the previous 18545-byte source by the wave's own
compile pass. What is true is that the **deepened** panel is what this unit compiled, and that the
error above was caught by that compile rather than shipped. The artifact is now **26780 bytes**.

## How it is checked

Every count below is from a command run on this host:

- `pytest tests/test_panel_journal_product.py -ra` → **34 passed**.
- `harness.mq5_lint.lint_mq5("mql5/Panel_Journal.mq5")` → **`[]`** (no problems: handlers present, no
 entry without a stop, no unbounded loop, no blocking `Sleep`, no hardcoded lot/stop/price).
- `python3 tools/check_mql5.py mql5/Panel_Journal.mq5` → `ok`, **`checked=1 failed=0`** (the fleet
 invariants, the `BOOK-REF` line, and the required handlers).
- Full suite, `pytest` → **1544 passed, 6 skipped, 1 xfailed**.

The suite cross-checks the panel against the Python mirror so the two cannot drift apart: the
panel's `PAGE_COUNT` and `ROW_COUNT` are asserted equal to the mirror's page count and rows per
page, and **every label the mirror declares is asserted to be the label the panel displays** —
a row renamed in one place and not the other fails the suite.

## What this panel is not

- It is **not** a signal, a strategy or an expert advisor. It makes **no performance claim** of any
 kind, and this document makes none for it: nothing here says the panel, or any bot, is
 profitable, a winner, or better than anything else.
- It does not predict, forecast or recommend.
- It reports what the account's own deal history already contains. Where that history cannot yield
 a figure, it says so.
