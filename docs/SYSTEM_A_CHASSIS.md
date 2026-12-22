# System A — the governance chassis

**One runnable algorithmic-trading SYSTEM: a portfolio of strategies under a shared gate
that is provably unavoidable, producing one audit chain.**

`src/mql5bots/system/chassis.py` is the layer that turns the fleet's *components* —
strategies, the hard risk gate, risk-based sizing, the tamper-evident audit chain — into one
*system*. It is the entry point the programme was missing: one object that runs a portfolio
of strategies under one governance regime, records everything to one hash-chained audit log,
and cannot place an order that bypasses the gate.

---

## The honest boundary, stated first

**Every strategy this chassis runs is a measured loser.** Three waves measured the same
thing: these rules have no edge out of sample. The chassis builds the SYSTEM AROUND them; it
does **not** claim an edge for any of them, and no number in it or in this document is a
performance claim.

A system that governs losing strategies is still a real system. That is exactly what this
is. The value here is not a return — it is that the governance is real, the audit chain is
real, and the gate cannot be walked around.

---

## What the chassis is

A `Chassis` owns three things and hands a strategy none of them:

| Owned | Role |
|---|---|
| `GovernanceGate` | the **only** object that may mint a `GateReceipt` |
| `Broker` | the execution sink; refuses anything but a valid receipt |
| `AuditChain` | **one** hash chain over every gate verdict and every fill |

`Chassis.run(bars)` walks the series. On each bar it settles open positions, then asks every
strategy in the portfolio for a `Decision`, runs that decision through the shared gate, and —
only on approval — routes the resulting receipt to the broker.

The wiring, in one line:

```
strategy.on_bar(bar, history, account)  ->  Decision
Decision  ->  GovernanceGate.evaluate   ->  GateOutcome(approved, receipt | block)
GateOutcome.receipt  ->  Broker.send    ->  Order        (the ONLY path to the market)
both the verdict and the fill  ->  AuditChain.append
```

---

## The central guarantee: the gate is unavoidable

An order reaches the broker **only** as a `GateReceipt` minted by the gate. The receipt:

- **is the order** — its fields (`strategy`, `action`, `lots`, `stop`, `take`, `price`,
  `seq`) describe exactly what was approved, so a receipt for a small order cannot be reused
  for a large one;
- **carries an HMAC-SHA256 tag** over those fields, keyed by a per-chassis secret that the
  gate and the broker share and nothing else can read;
- **is one-time** — its `seq` is spent on first use.

The broker refuses, with a recorded `GateBypassError` (never a silent no-op):

| Bypass attempt | Result |
|---|---|
| a raw dict, an `Order`, or `None` handed to the broker | refused — not a `GateReceipt` |
| a **forged** receipt (right shape, wrong tag) | refused — the tag does not verify |
| a **replayed** receipt (valid, already spent) | refused — receipts are one-time |
| a **foreign** receipt (a different chassis's gate) | refused — wrong secret |
| a **tampered** receipt (a field changed after minting) | refused — the tag no longer matches |
| a strategy that obtains the broker handle and calls it directly | refused — it holds no valid receipt |

Strategies are never given the gate or the broker: `on_bar` is handed `(bar, history,
account)` and returns a `Decision`. There is no public path from a strategy to the market
that does not pass through `GovernanceGate.evaluate`.

### How that is *proven*

`tests/test_system_a_chassis.py` **attempts every bypass vector above** and asserts each one
fails — plus two structural proofs over the source:

- **exactly one** broker call exists in the whole module (`src.count(".send(") == 1`), and it
  lives inside `Chassis._route`; a second call would be a bypass;
- `on_bar` is invoked with exactly `(bar, history, account)`.

And the **positive** is proven too: on a real run, the number of orders in the broker's log
equals the number of *approved* gate events in the audit chain — there are **no orphan
orders**. The mechanism is not "always refuse": an in-limit proposal is admitted, and its
receipt verifies.

The suite's teeth are demonstrated with the repo's own `harness.sabotage`: disabling the tag
check makes **6** tests fail; disabling the one-time check makes the replay test fail. Each
mutation is DETECTED and the source is restored byte-identically.

---

## Shared governance, across the whole portfolio

The gate runs the fleet's `hard_gate` **first**, then the portfolio-level caps that no single
strategy can see — mirroring `mql5bots.portfolio_governor`:

- **position-count cap** — shared across the portfolio;
- **correlation cap** — two strategies that are really one bet may not both hold;
- **total-open-risk cap** — N strategies may not each size as if they were alone;
- **per-strategy drawdown budget** — one offender is stood down and flattened without
  punishing the rest;
- **latched kill-switch** — once portfolio drawdown trips it, every strategy is halted and
  only an explicit `reset()` re-arms it.

Entries are sized through the fleet's only sizing helper, `core.position_size`, and clamped
to `max_lot`. A stopless entry is a counted block, never a naked fill.

---

## Run it

```bash
cd ~/knowledge/mql5-bots
/usr/bin/python3 -m pytest tests/test_system_a_chassis.py -ra      # 34 tests
```

```python
import sys; sys.path.insert(0, "src")
from mql5bots.system.chassis import build_default_portfolio
from harness.market import make_bars

chassis = build_default_portfolio()            # the six registered fleet strategies
result = chassis.run(make_bars(n=300, seed=20261011, regime="mixed"))
print(result.summary())                        # orders, approvals, blocks, chain_ok
print(chassis.chain.verify())                  # True — one verifying audit chain
```

`build_default_portfolio()` wires the six registered strategies named in `DEFAULT_PORTFOLIO`
(`risk_governor`, `onnx_bridge`, `execution_almgren_chriss`, `audit_trail`, `news_guard`,
`quote_ladder`). Listing them is a wiring choice, never an endorsement: every one is a
measured loser, or — for the tooling entries — not a signal at all.

---

## Evidence boundary — what is implemented, what is not

Stated plainly, in the posture the other System A documents use.

- **Implemented:** the chassis module, its 34-test suite, and this document.
- **No `.mq5` was touched by this unit.** Nothing here compiles MQL5; there is no
  `Result: N errors` line because no MQL5 source was modified. The chassis is Python.
- **No live or demo account was traded.** The broker here is an **in-process record**, not a
  broker connection; `Broker.send` appends to a list. No order is ever transmitted anywhere.
- **No performance figure is claimed.** The run reports orders, approvals, blocks and a
  chain-verification flag — the honest governed state of a portfolio of losing rules.
- **Structural, not runtime, proof of the MQL5 side.** The chassis proves the *system*'s
  gate is unavoidable in Python. The MQL5 library and panel (`RiskGovernance.mqh`,
  `RiskGovernancePanel.mq5`) are validated elsewhere, structurally, without a compiler; this
  unit neither compiles nor runs them.

---

## Cross-module finding (reported, not fixed)

This unit does not own, and did not edit, another unit's files. Two failures in the full
suite belong to **unit A2**, whose `tests/test_system_a_console.py` was added concurrently:

- `tests/test_grounding_guard.py::test_real_tree_passes` fails on
  `tests/test_system_a_console.py:384–385`, which contain the literal phrase
  `institutional-grade` inside a red-path fixture. The tree-wide grounding guard reads it as
  a banned claim; the fixture needs the phrase quarantined (a prohibition/backtick context,
  or an explicit exclusion) rather than left bare.
- `tests/test_system_a_console.py::test_every_panel_states_its_read_only_boundary_in_words`
  fails on its own assertion.

Reproducer:

```bash
cd ~/knowledge/mql5-bots
/usr/bin/python3 -m pytest tests/test_grounding_guard.py tests/test_system_a_console.py -ra
```

Zero grounding violations are attributable to this unit's files.
