# The enforcement record — the unclaimed position

**One governed synthetic session, run through the repo's own chassis, produces a record of every
REFUSAL the risk gate made — each with the gate's own reason — sealed into a SHA-256 hash-chained
audit log. One command verifies it. If the record is tampered with, verification fails.**

This is the artifact neither marketplace tier sells. The measured gap, from
`docs/WAVE_MARKET_BRIEF.md`: Tier A (the high-traction on-chart utilities) has the demand and **no
enforcement record**; Tier B (the risk-enforcement guards) has the mechanism, near-zero traction,
and **no tamper-evident record that the guard FIRED** either. This tool fills that empty position
with a record a stranger can check by recomputation alone.

---

## The honest boundary, stated first

- **This is a synthetic exercise of the enforcement, not a strategy and not a backtest.** It runs a
  small portfolio of probe strategies over a deterministic bar fixture (a flat phase, then a crash
  phase). It asserts nothing about any bot's return. It demonstrates exactly one thing: that the
  guard refuses, with a named reason, and that the refusals are sealed in a chain a stranger can
  verify.
- **No live or demo account is traded.** The chassis's broker is an in-process list; no order is
  transmitted anywhere. No market data is fetched. No bot is run.
- **No performance claim and no commercial claim.** The record reports an enforcement event,
  including the honest fact that the enforcement refused.

---

## What it is

`tools/enforcement_record.py` runs one session through `src/mql5bots/system/chassis.py` — the
chassis is **reused, not rebuilt and not weakened**. Every gate verdict the chassis reaches
(approval or refusal) is appended to **one** `AuditChain`
(`src/mql5bots/evidence/audit_chain.py`), which is a real SHA-256 hash chain:

```
entry_hash = sha256( canonical_json({ "i": index, "p": payload, "h": prev_hash }) )
genesis    = sha256("") = e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
```

The record then:

1. **extracts the refusals** — every `gate` event whose `approved` is `false` — in chain order, each
   carrying the gate's own `reason` and the `entry_hash` that binds it to its position in the chain;
2. **classifies each refusal by the rule it names** (drawdown, stop-always, sizing, correlation,
   position cap, total-open-risk cap, …), separating the *enforcement firing* from a strategy that
   simply declined to propose an order;
3. **seals the whole record** with a top-level SHA-256 commitment over every field except the seal
   block.

The chain and the seal are two independent defences. The chain catches any change to a payload, any
reorder, and any dropped **interior** entry (its `index`/`prev_hash` links break). The seal catches
the one thing the chain alone cannot — **dropping the LAST entry** — because the remaining links are
still self-consistent, but the seal commits to the chain length and head.

---

## The session, exactly

Deterministic and hermetic — the same record on every machine. The scenario is stored in the record
itself (`session`), so a stranger can reproduce it byte-for-byte.

| field | value |
|---|---|
| bars | 40 flat, then 60 crash (a deterministic fixture; not market data) |
| limits | `max_risk_per_trade=0.01`, `max_positions=2`, `max_lot=1.0`, `max_drawdown=0.01`, `max_daily_loss=0.9` |
| chassis | `start_equity=10000.0`, `max_total_risk=0.011`, `corr_threshold=0.7`, `per_strategy_dd_budget=0.15` |
| correlation | `holder|corr = 0.9` |

Seven probe strategies each attempt one class of violation at a fixed bar index — a holder entry, a
stopless entry, a stop-at-entry entry, a correlated peer, an over-risk peer, a small-risk peer, and
an overflow entry past the position cap. The gate refuses each with its own reason string.

### What actually fired (from the sealed record)

Every number below is read off the record's own chain and is recomputable from it.

| quantity | value |
|---|---|
| bars | 100 |
| chain entries | 702 |
| gate events | 700 |
| approvals (orders that reached the broker) | 2 |
| refusals | 698 |
| — of which **enforcement firing** | 404 |
| — of which **strategy declined** (a hold / "no setup", not an enforcement event) | 294 |

| rule that fired | refusals |
|---|---|
| `hard_gate_drawdown` — *"drawdown limit 0.01 breached"* | 399 |
| `stop_always` — *"entry without stop rejected"* | 1 |
| `sizing_zero` — *"zero stop distance"* | 1 |
| `correlation_cap` — *"correlated above 0.70 with a holder"* | 1 |
| `position_count_cap` — *"position limit 2 reached"* | 1 |
| `total_open_risk_cap` — *"total open risk cap 0.0110"* | 1 |

Chain head: `f0774ab9926e8f5b18c83258b573d7d961fe30c37113531547d4837391da9094`
Seal commitment: `0068c2ef8fa9a40895f2041d601b0f6d0d6ed1267f25b99d847c91b96f3acfca`

---

## Verify it — one command in, a verdict out

```bash
cd ~/knowledge/mql5-bots

# run the session, seal a record, and self-verify (writes out/wave_market/enforcement_record.json)
/usr/bin/python3 tools/enforcement_record.py

# write the record somewhere else
/usr/bin/python3 tools/enforcement_record.py emit --out record.json

# a stranger's one command: verify a record they were handed
/usr/bin/python3 tools/enforcement_record.py verify record.json
```

`verify` prints every named check with PASS/FAIL and a final verdict, and exits:

- **0** — the record VERIFIES;
- **3** — the record does NOT verify (a tamper, or a bad seal);
- **2** — bad input (unreadable record).

`verify` recomputes, it does not trust the record's own claims. It rebuilds the audit chain with the
repo's `AuditChain` (reused) and re-derives the refusals, the reason tallies, the rule tallies, the
counts and the seal commitment from the chain entries, then compares each against the declared
value. It also cross-checks every rule count against the gate's **own** `stats()` counters, so the
record and the gate cannot silently disagree.

A stranger who trusts neither this tool nor its author can verify the chain by hand: recompute
`sha256` of `json.dumps({"i":index,"p":payload,"h":prev_hash}, sort_keys=True, separators=(",",":"))`
for each entry and check the links — the formula is stated above and used verbatim by the chain.

---

## The teeth — a verifier that passes a tampered record is worse than none

`tests/test_enforcement_record.py` mutates the record thirteen ways and requires verification to
**FAIL** on each: a flipped byte in a reason, a flipped entry hash, two entries reordered, an
interior entry dropped, the **last** entry dropped, a refusal dropped from the list, a refusal's
reason edited, a fabricated refusal added, the seal edited, the chain head edited, a count edited,
the session spec edited, and a payload field deleted. One test proves the seal's specific job:
dropping the last entry leaves a chain that `AuditChain.verify()` **still passes**, and the record
still fails — so the seal adds real teeth beyond the chain.

```bash
/usr/bin/python3 -m pytest tests/test_enforcement_record.py -ra     # 27 tests
```

---

## Evidence boundary — what this proves and what it does not

- **Proves:** the gate refused, with a named reason, in a specific, reproducible governed session;
  and the refusals are sealed in a SHA-256 hash chain that a stranger verifies by recomputation.
- **Does not prove:** anything about any bot's return (no bot is run); anything about a live
  account (nothing is transmitted); anything about a market (the bars are a fixture). The
  classification of a refusal into a *rule* is this tool's mapping from the gate's reason string —
  it is stated in the source (`_RULE_PATTERNS`) and cross-checked against the gate's own counters,
  but it is a mapping, not a second measurement.
- **No `.mq5` was touched.** This is Python only; nothing here compiles MQL5.

---

## May-use / may-not-use

**May use (all measured here, all recomputable from the sealed record):** 702 chain entries; 700
gate events; 2 approvals; 698 refusals; 404 enforcement-firing refusals; 294 declined refusals; the
per-rule counts in the table above; the chain head and the seal commitment.

**May not use:** any performance, return, or edge figure for any bot (none is measured here); any
customer, subscriber, revenue, or AUM figure (none exists); any claim that this record proves a bot
"works" — it proves the *guard* fired and that the record is tamper-evident.
