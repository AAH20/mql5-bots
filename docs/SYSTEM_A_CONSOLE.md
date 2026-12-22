# System A — the operator console

**Four read-only on-chart panels, integrated as the system's interface to a human.
Not a signal. Not an EA. Not a strategy. Not a control surface.**

`src/mql5bots/system/console.py` integrates the four panels (`Panel_Core`, `Panel_Journal`,
`Panel_News`, `Panel_Risk`) into one console. It names them, states exactly what each one puts
in front of the operator, states exactly what the operator **cannot** do, and asserts the
read-only boundary over the source of all four panels and of the console itself.

The console is the system's interface to a human. It is **not** a control surface: it places no
order, sizes nothing on the account, and holds no risk budget. It renders the account's real
state, including the losing one.

---

## What the operator sees

| Panel | Role | What it shows |
|---|---|---|
| `Panel_Core` | the shell | the bordered panel, its title, the tab buttons, and a status line (`chart=… tabs=…`) |
| `Panel_Journal` | tab | four pages of eight rows over the account's own closed deals — **Performance**, **Distribution**, **Streaks and drawdown**, **Timing** |
| `Panel_News` | tab | the economic-calendar window: `status` (`BLOCKED` / `CLEAR` / `NOT MEASURED`), `detail`, `window`, `blackout lifts in N min`, `blackout events: N`, `blocked currencies`, `book`, `calendar changes since poll: N` |
| `Panel_Risk` | tab | six rows: `Risk amount`, `Position size`, `Exposure`, `Margin estimate`, `Money at stop`, and the live `Unrealised P/L` |

Every figure is read from the terminal at runtime — the account's own positions, its own deal
history, and the terminal's own economic calendar. Nothing on a panel is invented.

### The two rows that are the point

The category's top-listed experts show no drawdown, no stop and no losing state. These panels
render the honest losing one:

- `Unrealised P/L` — the **live** result, named `LOSS` when it is one: a position down on its
  stop is drawn as `LOSS -123.45`, not hidden and not left as a bare negative a reader has to
  interpret.
- `Money at stop` — the currency result if **every** open position's own stop is hit; a loss by
  construction. It is all-or-nothing: a leg with no stop voids the **whole row**, because a
  partial sum presented as the total would be a fabricated figure.

### The `NOT MEASURED` contract

A value a panel **cannot** compute renders the literal token

    NOT MEASURED

It is never a fabricated `0.00` a reader would take for a measurement. A genuinely measured zero
still renders `0.00`, so the two stay distinguishable on screen. The console's own shared
renderer (`loss_cell`) holds the same contract: `None` → `NOT MEASURED`, a negative → `LOSS -N`,
a real `0.0` → `0.00`.

---

## What the operator CANNOT do

This is a deliverable, not a disclaimer. It is the boundary that separates a console from a
control surface. `WHAT_THE_OPERATOR_CANNOT_DO` in the module is this list:

- **Place an order** from any panel — no panel has an order path.
- **Size a position on the account** — the `Position size` row is an arithmetic read-out of the
  user's own input, not a pending order.
- **Hold or widen a risk budget** — the panels hold none; the risk caps live in the trading EAs,
  never in a panel.
- **Close, modify or delete a position** — the panels have no order path at all.
- **Trade a news event** — the News panel **BLOCKS** around it; the veto is shown as a value,
  never sent as a position.
- **Change any value the account holds** — the panels render the account's state; they do not
  control it.

The invariant is declared in the source as `INVARIANT: read-only-console` and is asserted over
the source of the console and of all four panels: a token **used as code** (`OrderSend(`,
`CTrade`, a `trade.Buy(` call, …) is an order path; a token merely **named** — in a comment, or
in the console's own `ORDER_PATH` list — is not. **No order path may be added to the console or
to any panel it integrates.**

---

## The tradeoff this console does not paper over (`Panel_News`)

The category's proven listing — **News Trade EA ($347, 272 reviews)** — **TRADES** the news
event: it takes a position into the release. This system **BLOCKS** around it: `Panel_News` holds
the operator out of the window and shows when the block lifts. The two are **not the same
product**, and the console says so.

- **Blocking is the safer product.** It removes the operator from the window where spread widens
  and fills slip, and it makes no claim about the direction of the release.
- **Blocking is the harder sell.** A trader who wants the release is not the buyer; a trader who
  has been stopped out by one is. The console sells the veto, not a return.

---

## Evidence boundary

**Implemented.** `src/mql5bots/system/console.py` (the panel registry, the read-only check, the
shared `NOT MEASURED` / `LOSS` renderer, and the console view), `docs/SYSTEM_A_CONSOLE.md`, and
`tests/test_system_a_console.py`.

**The four panels compile 0 errors, 0 warnings** — measured on this host with the bundled Wine +
MetaEditor toolchain, serialized one file at a time:

```
$ bash ~/knowledge/mt5-install/compile_mql5.sh mql5/Panel_Core.mq5
   Result: 0 errors, 0 warnings, 886 ms elapsed, cpu='X64 Regular'
 ok  compiled: 0 errors, 0 warnings -> Panel_Core.ex5 ( 16K)
$ bash ~/knowledge/mt5-install/compile_mql5.sh mql5/Panel_Journal.mq5
   Result: 0 errors, 0 warnings, 1069 ms elapsed, cpu='X64 Regular'
 ok  compiled: 0 errors, 0 warnings -> Panel_Journal.ex5 ( 28K)
$ bash ~/knowledge/mt5-install/compile_mql5.sh mql5/Panel_News.mq5
   Result: 0 errors, 0 warnings, 1084 ms elapsed, cpu='X64 Regular'
 ok  compiled: 0 errors, 0 warnings -> Panel_News.ex5 ( 28K)
$ bash ~/knowledge/mt5-install/compile_mql5.sh mql5/Panel_Risk.mq5
   Result: 0 errors, 0 warnings, 926 ms elapsed, cpu='X64 Regular'
 ok  compiled: 0 errors, 0 warnings -> Panel_Risk.ex5 ( 20K)
```

The reproducible facts are the two that matter: **0 errors, 0 warnings**, and an `.ex5` produced
for each panel. The elapsed figure varies per run. Note the toolchain returns exit 1 even on a
clean compile, so the log's `Result:` line together with the `.ex5` on disk is the signal, not
the exit code.

**Stub / not exercised by this unit.**

- **No panel was attached to a chart**, and **no Strategy Tester pass was made**. The console's
  read-only boundary and its presentation contract are proven statically over the source; the
  panels' runtime behaviour on a chart is not exercised here.
- **No live account was traded**, and no demo account was traded. **No order was ever sent** —
  no panel, and not the console, has an order path.
- No screenshot or session capture of the console was produced here.
- The `Panel_News` calendar path cannot run in the Strategy Tester at all: the calendar API is
  FORBIDDEN in the tester (`FUNCTION_NOT_ALLOWED` 4014), so that panel runs on a live chart only.
- The two money rows of `Panel_Risk` (`Money at stop`, `Unrealised P/L`) are implemented in the
  MQL5 source only; the Python reference model does not compute them, so the console renders them
  from caller-supplied values and never invents them.

**MT5 build: `6259`** — read from the terminal's own log.

---

## How the console is checked

Every check is compiler-free and hermetic; the compile above is the one non-hermetic gate.

- `tests/test_system_a_console.py` — this unit's contract: the console integrates exactly the
  four panels and each panel's source exists; **no panel has an order path and the console itself
  has none**; the read-only predicate has teeth both ways (a real call is flagged, a token named
  in a comment or a string is not, and a call injected into a panel copy is caught); the declared
  "what the operator sees" is backed by the panel source; the `NOT MEASURED` / `LOSS` renderer
  contract; the panel renderers; the console view; and the doc's evidence boundary.
- The four panels keep their own source-level contracts: `tests/test_system_a_panel.py`,
  `tests/test_panel_risk_source.py`, `tests/test_panel_risk_product.py`,
  `tests/test_panel_news_source.py`, `tests/test_panel_journal_product.py`.
- The fleet's compiler-free static gates (`harness.mq5_lint.lint_mq5`, `harness.parity.check_ea`,
  `tools/check_mql5.py`) walk `mql5/` and report the four panels clean.

**The full FX suite is green.** `/usr/bin/python3 -m pytest` in this repo: **2140 passed,
6 skipped, 1 xfailed, 0 failed** (log at `out/wave_system/A2_fx_suite.txt`). The count is a
snapshot — sibling units land their own tests in parallel — and the invariant is the **0 failed**.
The grounding guard (`tests/test_grounding_guard.py`) scans this document and the console module
clean.

**This document claims no Strategy Tester pass and no live trading.** What is proven is the
panels' structure and compile, the console's read-only boundary, and its presentation contract.

---

## May not use

Named here only in order to forbid them. Do not write any of these as a measured fact:

- Any performance claim for the console, for any panel, or for any of the **14** bots — no
  return, no Sharpe, no drawdown improvement, no edge. The bots are measured losers and are
  withheld.
- `profitable`, `winner`, `outperforms`, `faster than`, `sub-millisecond`, `zero-latency`,
  `institutional-grade`, `AI-driven` — never as a claim about this console or its panels. They
  are deterministic plumbing; there is no model in them.
- Any commercial figure for us — revenue, customers, subscribers, clients or AUM. We have none,
  and no figure may imply otherwise.
- Any latency figure — none was measured for the panels, and a compile's elapsed time is a
  compile time, not a trading latency.
