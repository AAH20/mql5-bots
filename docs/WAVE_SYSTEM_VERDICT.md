# WAVE_SYSTEM — the verdict

**V1 fan-in.** This consolidates A1 (the chassis), A2 (the operator console), B1 (the verification
report), C1 (the bridge) and F1/F2/F3 (the three bots) into one honest verdict on **the system, the
products, and the measured state of all 14 bots**. Every load-bearing number below was **re-derived
by V1** — F1/F2/F3 were re-run, the system and product claims were probed live, and the other bots
were read from their measured records. No unit's claim of a fix survives here without its numbers.

**The boundary, stated first.** **No unit in this wave made a strategy profitable, and none claims
to.** All 14 bots remain **measured losers** and stay **WITHHELD**. What this wave built is a
**system** and a set of **packaged products** around them — never a retro-fitted edge.

**No commercial claim.** No customers, no subscribers, no revenue, no AUM. No performance claim for
any bot anywhere in this file.

---

## 1. What the SYSTEM is (A1 — the governance chassis)

`src/mql5bots/system/chassis.py` turns the fleet's **components** — strategies, the shared hard risk
gate, risk-based sizing, the tamper-evident audit chain — into **ONE runnable system**: a single entry
point (`Chassis.run`) that runs a **portfolio** of strategies under the **shared** governance,
records every gate verdict and every fill to **one** hash-chained audit log, and routes every order
through **one** gate.

**What it provably cannot do: place an order that bypasses the gate.**

An order reaches the broker **only** as a `GateReceipt` minted by `GovernanceGate`. The receipt **is**
the order: it carries `(strategy, action, lots, stop, take, price, seq)`, it is frozen (a changed field
is a new object), it is tagged with an **HMAC-SHA256** keyed by a per-chassis secret shared only by the
gate and the broker, and its `seq` is **spent on first use**, so it is one-time. A strategy is handed
only `(bar, history, account)` — never the gate, never the broker.

**The test that proves it** — `tests/test_system_a_chassis.py` (34 tests, all green) **attempts every
bypass vector and requires each to FAIL**:

| Bypass vector | Result |
|---|---|
| a raw dict, `None`, or an `Order` handed to the broker | `GateBypassError`; 0 orders recorded |
| a **forged** receipt (right shape, wrong tag) | `GateBypassError` — tag does not verify |
| a **replayed** receipt (valid, already spent) | `GateBypassError` — receipts are one-time |
| a **foreign** receipt (a different chassis's gate) | `GateBypassError` — wrong secret |
| a **tampered** receipt (a field changed after minting) | `GateBypassError` — tag no longer matches |
| a **rogue strategy** that obtained the broker handle and calls it directly | refused on every bar; 0 orders from the attacker |

Plus two **structural** proofs over the source: `src.count(".send(") == 1` (one and only one broker
call, inside `Chassis._route` — a second would be a bypass), and the chassis calls `on_bar` with
exactly `(bar, history, account)`.

**V1 re-derived this live:**

```
send_count = 1
all bypass vectors refused = True
positive: in-limit proposal admitted = True (lots minted = 1.0, receipt verifies)
governed portfolio run (synthetic): orders=23  approvals=23  blocks=1777  chain_ok=True
```

The **positive** matters as much as the refusals: the mechanism is not "always refuse". An in-limit
proposal is admitted, its receipt verifies, and on a governed run the number of broker orders
**equals** the number of approved gate events in the chain — **no orphan orders**.

**What it is NOT.** Not a signal, not an EA, not a strategy; it invents no direction. Not a
performance claim — the run is a governance counter over a **deterministic synthetic fixture**, and
every strategy in the default portfolio is a measured loser. Not a live path — the broker is an
in-process record; no order is transmitted anywhere, live or demo.

---

## 2. What the PRODUCTS are, and what is withheld

### 2.1 The operator console (A2)

`src/mql5bots/system/console.py` integrates the fleet's **four on-chart panels** — `Panel_Core`
(shell), `Panel_Journal`, `Panel_News`, `Panel_Risk` — as the system's **read-only** interface to a
human.

- **What the operator sees:** a bordered panel with tabs; the journal's four pages over the account's
  own closed deals; the news panel's status (`BLOCKED | CLEAR | NOT MEASURED`), window and blackout
  countdown; and the risk panel's per-position levels, the money at the stop, and the **live
  unrealised loss** rendered as a named `LOSS` (an uncomputable value renders the literal
  `NOT MEASURED` — never a fabricated `0.00`).
- **What the operator CANNOT do:** place an order from any panel; size a position on the account;
  hold or widen a risk budget; close, modify or delete a position; trade a news event (the news panel
  **BLOCKS** around it); or change any value the account holds.

**V1 re-derived the invariant:** `read_only_violations() == {}` and `console_is_read_only() is True`.
The console's order-path predicate is comment/string-aware, so a token merely *named* (e.g.
`Panel_News` names `OrderSend` once in an invariant comment) is not a false hit, and a real call
injected into a panel copy **is** flagged (`test_the_read_only_check_is_not_vacuous`). The four panels
compile clean — `Result: 0 errors, 0 warnings` each.

### 2.2 The verification report (B1)

`tools/verification_report.py` packages the measurement instrument three waves hardened as a product:
**one command, any bot, an honest report**. The bot is **data** (a JSON definition), so the tool runs
on a bot it has never seen. The five required sections: the **realised/carried split** (MT5
force-closes at the window boundary; that profit is CARRIED, never a trade the strategy chose to
exit), the **attribution** table (AUC; `None` = NOT MEASURED), the **cost model charged per basket**,
the **out-of-sample result**, and the **decisive gate** via `strict_verdict()` — a rule that loses to
buy-and-hold is `loses-to-alternative` whatever its own P&L says.

**V1 re-derived it live:**

```
$ /usr/bin/python3 tools/verification_report.py --fleet
fleet: 49 reports | carried 16405.81 | realised -19684.62 | reported -3278.81 | flagged 28
```

and the **C3 trap** on the tool's own synthetic example: `verdict()` (the old profitability gate)
returns `fixed`, while `strict_verdict()` refuses it as `loses-to-alternative` (gap **−27.30 pp**
against buy-and-hold) and the process **exits 3** — it tells the truth about a bot that does not beat
the alternative it could have been spent on instead.

### 2.3 The bridge and the positioning (C1)

`docs/SYSTEM_C_BRIDGE.md` states what the system **is**, who buys it, and what is withheld, with every
claim traced to a named source document or to another seller's **published listing figure** (labelled
as such). It makes **0 commercial claims and 0 performance claims**; it records a cross-document
discrepancy list rather than silently reconciling conflicting sources. The bridge argument is narrow:
a retail MT5 account cannot do ultra-low-latency execution or automated market making because the
venue distance is fixed and rented.

### 2.4 What is WITHHELD (a deliverable, not an omission)

- **The strategy signals.** All 14 bots are measured losers (see §3) and are listed as nothing, at
  any price. `Apex_ONNXBridge` — a **7th EA** — is withheld separately as **plumbing**: it is a
  deterministic, **untrained placeholder**, and selling it as a model would be a false claim.
- **The demo capture.** `NOT PRODUCED`: the OS-level pixel-capture path is approval-gated on this
  host and synthetic input does not reach Wine. A rendering is not a capture and is not substituted
  for one.

**The rule that governs the list:** a measured loser is listed as nothing, at any price; a product is
withheld when its evidence is absent **even if the code is finished**. What ships is the fleet's
**management components**; what is withheld is its **signals**.

---

## 3. The honest state of all 14 bots

The programme's **"14 bots"** = **6 MQL5 FX strategy bots + 8 DCC phase signals** (the WAVE_FIX /
WAVE_FIX2 manifests). *(Two adjacent counts are named to avoid conflation: a **7th EA**,
`Apex_ONNXBridge`, is withheld separately as plumbing; and the mql5-bots Python **registry** exposes
14 registered **strategies** — a different set that includes tooling.)*

**V1's finding: NONE of the 14 is launchable as a strategy. All 14 stay WITHHELD.**

### The six FX strategy bots

| Bot | Unit | Verdict | The measured state | Withheld because |
|---|---|---|---|---|
| **`Apex_FadeExtreme`** | F1 | `window-artefact over a coin-flip book` | 6-yr realised **+366.79**; **TEST gate PASS** (+599.52, 2/2 yrs, beats buy-and-hold by **+9.24 pp**); **DEV gate FAIL** (−232.73, 1/4 yrs, +4.21 pp) | **fails DEV while passing TEST.** The three positive years are exactly 2022-24; the DEV/TEST boundary cuts that winning run and DEV also carries the whole losing run. With only 3 of 6 years positive and TEST requiring 2/2, **every** TEST-passing split (3 of 15) leaves DEV at 1/4 — the disagreement is **forced by the gate's year-count clause**, not by any regime difference. Permutation **p = 0.1104** (not significant); the window is ~**3.3×** underpowered (needs ~**3,151** trades/window, TEST has **957**). |
| **`Apex_GoldTrend`** | F2 | `still-losing` | The residual churn (re-entry after a **take-profit** close in the same H4 bar) **589 → 0**; payoff **ROSE 0.5593 → 0.8846**; worst hour **18 → 2** entries — **but** the churn was **net-positive**, so blocking it took **TEST +54.49 → −294.30** and **DEV → −642.65** | **still-losing.** Removing a churn class removes a reason the bot could not win; it does not supply an edge. The payoff rising the *other* way is reported, not hidden. |
| **`Apex_VolExpansion`** | K2 | `still-losing` | The take-profit fixed the "no profit exit" defect but created a **turnover** defect (round trips **85 → 475**, ×5.6); baseline TEST **−537.09**; best variant net of cost **−4,007.78** | **no variant beats the unmodified baseline net of cost**; buy-and-hold on TEST returns **+24.34%**. Raw up / net down is not an improvement. |
| **`Apex_SessionBreak`** | F3 | `still-losing` | The mirrored target moved the 6-yr net **−720.54 → −364.70**, DEV **−607.26 → −61.40**, but TEST **−113.28 → −303.30** | **fails its gate on BOTH windows** (DEV −61.40, TEST −303.30). The two windows get the **same two jobs**; only the **weights** differ: the cap (clock→target) costs **−4.83 DEV vs −8.42 TEST** per trade while the rescue rate is ~equal (0.184 vs 0.186). Carried by **one year** — 2023 is **−312.96** while 2024 (also TEST) improved **+122.94**; sign test **p = 0.6875**. Volatility-mix is **refuted** (the cap costs more on TEST inside **every** tercile). **M15 is UNAVAILABLE**, so every number is EURUSD H1 — a labelled deviation. |
| **`Apex_ExecutionAC`** | G5 | `not-measured` | **Not a strategy.** Unconditional per-bar BUY, fixed 200-pt stop, no take-profit: **all 444** strategy-closed trades were stop-losses, **0 realised winners**. Realised net **−3,541.30**; carried **+2,858.49** | **withheld as a strategy — it is not one.** Re-made an honest **execution benchmark** with a declared **non-P&L** objective (schedule adherence, participation, implementation shortfall). A P&L gate is the wrong instrument and returns `not-measured` by construction. |
| **`Apex_QuoteLadder`** | K5 | `still-losing` | The unmodified bot places **0 trades on real daily data**; pre-fix TEST net **−20.02%**. The fix improves **gross ~5.3×** (−743.61 → −139.53) and leaves the **net** slightly worse (**−20.02% → −20.18%**) | **still-losing** — the fix took on more turnover. Measured round-trip cost **44.37 bps**; the take was quoted at ~**2.2 bps** (reward:risk ~1:33), so a take exit cannot be a profit. Raw up / net down is not an improvement. |

### The eight DCC phase signals

Frozen rules over a provably disjoint 10-year window; **a negative information ratio on all 8**; the
reported profit was a flat-5-bps artefact, and at each basket's **own** measured cost the sign
usually flips.

| Signal | Unit | Verdict | Buy-and-hold (TEST) | Beats it? |
|---|---|---|---|---|
| C1 demand & site | H1 | `still-losing` | +93.08% | No |
| C2 design & eng | H2 | `improved-not-passing` | +594.36% | No |
| C3 supply & proc | H3 | `improved-not-passing` | +1212.48% | No (gap −11.14 pp) |
| C4 build & comm | H4 | `still-losing` — no lever closes the gap | +318.08% | No |
| C5 onboard & operate | H5 | `improved-not-passing` | +190.62% | No |
| C6 capacity & maint | H6 | `fixed` (contract) / substantive `improved-not-passing` | +183.12% | No |
| C7 incident & optim | H7 | `improved-not-passing` | +158.96% | No (gap −111.55 pp) |
| C8 refresh & decomm | H8 | `improved-not-passing` | +969.52% | No |

Every one is **WITHHELD**. A signal with a negative information ratio is not made positive by
choosing a different entry gate; a Sharpe can survive deflation and still lose to the alternative.

**No bot moved.** The fleet's reported profit was **carried boundary-closed deals on a realised
loss** — the mechanism behind **+16,405.81 carried on a −19,684.62 realised loss**.

---

## 4. Two carried corrections (not re-litigated)

### 4.1 The feed

**Every backtest in this programme is MT5 Strategy Tester `Model=1` — 1-minute OHLC (a bar-modelled
feed), NOT a tick-level one.** This is pinned by `tests/test_feed_model_fact.py` (8 tests, green; two
independent lines of evidence — the grid scripts write `Model=1`, and every sampled report sits at
~3.9 ticks per M1 bar, the four O/H/L/C prices per minute).

**Consequence, and its direction:** bar modelling **understates cost**, so the already-negative
results are **optimistic** and an honest feed makes them **worse**. This **strengthens** the standing
conclusion.

**The one result most exposed is `Apex_FadeExtreme`.** Its measured edge is a **0.919-pip implied
spread** — smaller than a realistic EURUSD cost — so it is the bot whose sign is most sensitive to
exactly the cost a bar-modelled feed omits. **Its +366.79 must not be quoted without this caveat.**
Its DEV failure and its coin-flip statistics stand; its sign does not. Every **relative** comparison
(the before/after fixes, the DEV/TEST splits, the buy-and-hold gaps) is unaffected — the same feed was
used on both sides of each.

### 4.2 The misnomer guard

`k1_gold_trend.py` published a guard key `arms_only_on_stop_loss` while GoldTrend arms on **SL and
TP**; the guard returned `True` only because it grepped the stop-loss token. It is **renamed to
`arms_on_price_exit`**, with a regex that **requires both** (`DEAL_REASON_SL && reason !=
DEAL_REASON_TP` | `DEAL_REASON_TP`), and the old key no longer appears in the module. The two tests
that asserted the false claim were **re-pointed** (`tests/test_fix3_gold_trend.py`).

`g1_fade_extreme.py` keeps the name `arms_only_on_stop_loss`, and for **FadeExtreme the name is TRUE
and now provable at the source**: its arming path early-returns unless the deal reason is
`DEAL_REASON_SL`, so a take-profit arms nothing. **V1 re-derived both guards:** `k1` returns
`arms_on_price_exit = True` (old key absent); `g1` returns `arms_only_on_stop_loss = True` with
`applied_fix_matches_brief = True`.

**No guard was weakened.** The refusals are **additive** strictness; `tests/test_feed_model_fact.py`
was **not** reworded, and this document deliberately does not reintroduce the wrong feed phrase, so no
`ALLOWED`-set change was needed.

---

## 5. The suite and the evidence

**The mandatory green bar — re-run by V1:**

```
$ cd ~/knowledge/mql5-bots && /usr/bin/python3 -m pytest -p no:cacheprovider
2186 passed, 6 skipped, 1 xfailed in 107.19s   (0 failed)
```

**V1's re-derivation commands (every number above has one behind it):**

```
/usr/bin/python3 -m pytest tests/test_system_a_chassis.py        # 34 passed  (the bypass vectors)
/usr/bin/python3 -m pytest tests/test_system_a_console.py        # 40 passed  (the read-only invariant)
/usr/bin/python3 -m pytest tests/test_system_b_verification.py   # 24 passed
/usr/bin/python3 tools/verification_report.py --fleet            # carried 16405.81 / realised -19684.62
/usr/bin/python3 tools/wave_system_verdict.py                    # re-runs F1/F2/F3, writes V1.json
PYTHONPATH=src:. /usr/bin/python3 -m mql5bots.respec.f1_fade_extreme
PYTHONPATH=src:. /usr/bin/python3 -m mql5bots.respec.f2_gold_trend
PYTHONPATH=src:. /usr/bin/python3 -m mql5bots.respec.f3_session_break
```

F1/F2/F3 were **re-run** and reproduced their records exactly (F1: DEV −232.73 / TEST +599.52,
p = 0.1104; F2: tp-same-bar 589 → 0, payoff 0.5593 → 0.8846, TEST +54.49 → −294.30; F3: 6-yr
−720.54 → −364.70, cap −4.83 DEV vs −8.42 TEST, 2023 −312.96). The other bots' numbers are read from
their measured records, with the record path named in `out/wave_system/V1.json`. No `.mq5` was touched
by V1.

**Supporting:** the eight DCC phase signals' own suite (a separate repo,
`~/knowledge/dcc-phase-signals`) was re-run by V1: **744 passed, exit 0** (744 collected).

**Record:** `out/wave_system/V1.json` (machine-readable, valid JSON). **Tool:** `tools/wave_system_verdict.py`.

---

## 6. Disclosure

**No window in this programme is virgin.** Both DEV and TEST were read by earlier waves, and for some
clusters the long/flat lever was chosen **on** the test window. The protocol is a **discipline**
(freeze the rule before reading the test window), not a claim of uncontaminated out-of-sample data.
The tester was OOM-killed on this host until runs were serialized behind `tester_lock.sh`; a
`NO REPORT` year is a crashed process, never a losing year, and none was read as a result. `None`
means **NOT MEASURED**, never `0`.

**What launches is the fleet's management components — the panels, the governance chassis and the
verification instrument. What is withheld is its signals.** That is the honest form of "make the bots
launchable", and no bot in this fleet has earned a place on the list.
