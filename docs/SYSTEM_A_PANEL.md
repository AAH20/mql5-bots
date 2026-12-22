# System A — the panel: a per-position risk read-out

**Not a signal. Not an EA. Plumbing plus presentation whose every statement is checkable.**

`mql5/panel/RiskGovernancePanel.mq5` is the **panel shape** of System A. For every open position
on the account it draws one block:

| Row | What it shows |
|---|---|
| `entry` | the position's fill price |
| `stop` | the protective level (or `NOT MEASURED` when the position carries none) |
| `take-profit` | the target level (or `NOT MEASURED`) |
| `money at stop` | the currency result if the stop is hit — the loss |
| `money at take-profit` | the currency result if the target is hit — the gain |
| `unrealised` | the **live** result, named `LOSS` when it is one |

The **`unrealised` row is the whole product.** The marketplace's top-listed experts show no
drawdown, no stop and no balance; the omission is the gap. This panel's job is to render the
honest, losing state — a position down on its stop is shown as `LOSS -123.45`, not hidden and
not left as a bare negative a reader has to interpret.

A value the panel **cannot** compute renders the literal token `NOT MEASURED`. It is never a
fabricated `0.00` a reader would take for a measurement, and a genuinely measured zero still
renders `0.00` so the two are distinguishable.

## What the panel is, and is not

- It **is** read-only: it opens nothing, sizes nothing, and predicts nothing. It reports what the
 account already holds.
- It **is not** a signal, an EA, or a strategy. It makes **no performance claim** of any kind.
- Its unrealised figure comes from the terminal's own `POSITION_PROFIT` (+ `POSITION_SWAP`); the
 money at each level is derived from the position and the broker's `SYMBOL_TRADE_TICK_VALUE` /
 `SYMBOL_TRADE_TICK_SIZE`. Nothing here is invented.

## Evidence boundary

**Implemented.** The panel source at `mql5/panel/RiskGovernancePanel.mq5`, and this document.

**Stub / not exercised by this unit.**

- No `.mq5` was compiled or run by this unit. The panel has **not** been loaded by MetaEditor and
 **has not** been attached to a chart.
- **No live account was traded**, and no demo account was traded. No order was ever sent — the
 panel has no order path.
- No screenshot or session capture of the panel was produced here.

**MT5 build: `6259`** — read from the terminal's own log. An earlier revision of this document said NOT MEASURED and reported that the install prefix carried no build string; that was wrong — the number is in the terminal log, and it is corrected here. The toolchain is separately measured: MetaTrader 5 is installed as the macOS `net.metaquotes.wine.MetaTrader5` bundle and driven under Wine, and the only compile artifact on this host reports the CPU target `cpu='X64 Regular'`, which is not a build number.

## How the panel is checked

The panel is verified **statically**, without a compiler, by `tests/test_system_a_panel.py` over
the source text, and by the fleet's shared static gates that walk `mql5/` recursively:

- `harness.mq5_lint.lint_mq5` — required handlers, no entry-without-stop, no unbounded loop, no
 blocking `Sleep`, no hardcoded lot/stop/price constant;
- `tools/check_mql5.py` and `harness/parity.py` — the mandatory `INVARIANT` markers, the
 `BOOK-REF` provenance line, and the required handlers.

The suite asserts, per the task: the six per-position rows are rendered; a value the panel cannot
compute is the literal `NOT MEASURED`; the live figure is the terminal's `POSITION_PROFIT`; the
unrealised renderer names a negative value as a `LOSS`; the object prefix is `ChartID`-derived
and teardown deletes exactly what it created. It also proves its own checks have teeth by mutating
a copy of the source and confirming the linter complains.

**This document claims no compile and no Strategy Tester pass.** What is proven is structure and
static conformance; what is not is runtime behaviour on a chart.
