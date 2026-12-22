# The direct / broker channel — the systems offer

**Apex Growth Systems LLC.** What is sold here, to whom, and the evidence it produces.

This is the **direct-channel half** of the programme's two channels. The **panels** (`Panel_Risk`,
`Panel_Journal`, `Panel_News`, `Panel_Core`) go to the MQL5 marketplace; the **systems** go to a
**direct / broker channel**. There is no marketplace listing in this document, and none is planned
for the artifacts named here.

**House posture, stated first.** Every claim below is either a field of a named source file on disk
or a command run by this unit; each is listed with its command in §7 and in `out/wave_ship/S4.json`.
Where a figure was not measured it is **NOT MEASURED**, never `0`. No customer, revenue, AUM or
performance claim appears anywhere in this offer — none exists to make.

---

## 1. What is sold, and to whom

### 1.1 The buyer — named, and the job they need done

The buyer is a **broker, a prop firm, a fund, or a regulated entity that must PROVE its risk controls
operated.** The buyer is **not** a retail trader: a retail trader wants a signal, and this programme
has none to sell (all 14 strategy bots are measured losers and stay withheld — §1.3).

The job the buyer needs done, in their own words:

> *"Show me, in a form my risk committee / auditor / regulator can check without having to trust
> you, that the risk gate refused when it should have refused — and that the record of the refusal
> cannot be edited after the fact."*

That is not a request for a return. It is a request for **evidence of enforcement**: a record of the
controls having *fired*, that a third party can verify by recomputation rather than by trusting the
vendor.

### 1.2 What is sold — four artifacts, all Python, all already built and tested

| # | artifact | source | what it is |
|---|---|---|---|
| **A** | **the governance chassis** | `src/mql5bots/system/chassis.py` | one runnable system: a portfolio of strategies under **one** gate that cannot be bypassed, producing **one** SHA-256 hash-chained audit log |
| **A′** | **the read-only operator console** | `src/mql5bots/system/console.py` | the human interface — four read-only panels integrated; it has no order path |
| **B** | **the verification instrument** | `tools/verification_report.py` | takes a **bot definition** and reports where the profit came from, including the tester-boundary **"carried"** profit disclosure |
| **E** | **the enforcement record** | `tools/enforcement_record.py` | a tamper-evident record that the gate **FIRED** — refusals with the gate's own reason, sealed into a SHA-256 hash chain a stranger verifies by recomputation alone |

The **enforcement record (E) is the asset this offer turns on.** It is the artifact neither
marketplace tier sells (§3.1).

The chassis (A) is the thing that makes the record possible: an order reaches its in-process broker
**only** as a `GateReceipt` minted by the gate. The receipt **is** the order — its fields
(`strategy`, `action`, `lots`, `stop`, `take`, `price`, `seq`) describe exactly what was approved —
it carries an HMAC-SHA256 tag keyed by a per-chassis secret, and its `seq` is spent on first use, so
it is one-time. A forged, replayed, foreign, tampered, or hand-rolled order is refused with a
recorded error, never a silent no-op.

### 1.3 What is NOT sold — the withheld signals

**The 14 strategy bots are measured losers and are withheld, at any price**
(`docs/WITHHELD_AND_WHY.md`; `docs/WAVE_SYSTEM_VERDICT.md` §3). Every strategy the chassis governs
is a measured loser; the chassis builds the **system around** them and claims no edge for any of
them.

The value sold here is therefore not a return. It is that **the governance is real, the audit chain
is real, and the gate cannot be walked around** — a system that governs losing strategies is still a
real system, and it is exactly what this is.

---

## 2. The deliverable, in the buyer's terms

### 2.1 What they receive

| artifact | delivered as | test suite that ships with it |
|---|---|---|
| System A — the governance chassis | source, `src/mql5bots/system/chassis.py` | `tests/test_system_a_chassis.py` — **34 tests** |
| System A′ — the operator console | source, `src/mql5bots/system/console.py` | `tests/test_system_a_console.py` (included in the **125** tests run in §7) |
| System B — the verification instrument | source, `tools/verification_report.py` | `tests/test_system_b_verification.py` — **24 tests** |
| E — the enforcement record tool | source, `tools/enforcement_record.py` | `tests/test_enforcement_record.py` — **27 tests** |

The buyer also receives the **one-command verifier**: `tools/enforcement_record.py verify RECORD.json`
recomputes the record rather than trusting it (§2.4).

### 2.2 What it runs on

- **Python, standard library only** (`/usr/bin/python3`). **No compiler, no MQL5 build, no DLL, no
  venue connection.** The systems are Python; nothing here compiles MQL5.
- **In-process.** The chassis's "broker" is an **in-process record** (`Broker.send` appends to a
  list), not a broker connection. The bar series the chassis runs over is a **deterministic
  fixture**, the same bytes on every machine.
- **The verification instrument reads a file.** System B's input is a **bot definition** (JSON): the
  bot's own measured book, its DEV/TEST windows, its own per-basket cost, and the alternative it
  could have been spent on instead. The bot is **data**, never a hard-coded id, so the tool runs on a
  bot it has never seen.

### 2.3 What it does NOT do — the boundary, stated as a deliverable

- **No facility actuation.** It does not place, route, amend or cancel any order at any venue. **No
  live or demo account is traded.** The broker is an in-process list; no order is transmitted
  anywhere, and no market data is fetched.
- **No order path of its own.** The systems have no order path to any venue. Inside the chassis, an
  order reaches the in-process broker only as a gate-minted receipt; the console and the panels it
  integrates have **no** order path at all (asserted by `read_only_violations()` — §7). The chassis
  module contains **exactly one** broker call (`.send(`), asserted structurally over the source.
- **No market data of its own.** The chassis fetches no market data — the bars are a fixture. System
  B fetches no market data — it reads the bot's own book. Nothing here is a feed, a bridge to a
  venue, or an execution model.
- **No regulatory certification.** Nothing here is certified, accredited or assessed by any
  regulator or standards body (§5).
- **No AI.** The components are deterministic plumbing; there is no model here. (One fleet entry,
  `Apex_ONNXBridge`, is a deterministic **untrained placeholder** and is withheld as plumbing.)

### 2.4 The evidence it produces

**(E) The enforcement record — the asset.** Running `tools/enforcement_record.py` over one governed
synthetic session through the repo's own chassis produces a sealed record. Every number below was
read off the record's own chain by this unit (§7) and is recomputable from it:

| quantity | value |
|---|---|
| bars | 100 |
| chain entries | **702** |
| gate events | **700** |
| approvals (orders that reached the in-process broker) | **2** |
| refusals | **698** |
| — of which **enforcement firing** | **404** |
| — of which **strategy declined** (a hold / "no setup", not an enforcement event) | **294** |

| rule that fired | refusals |
|---|---|
| `hard_gate_drawdown` — *"drawdown limit 0.01 breached"* | **399** |
| `stop_always` — *"entry without stop rejected"* | 1 |
| `sizing_zero` — *"zero stop distance"* | 1 |
| `correlation_cap` — *"correlated above 0.70 with a holder"* | 1 |
| `position_count_cap` — *"position limit 2 reached"* | 1 |
| `total_open_risk_cap` — *"total open risk cap 0.0110"* | 1 |

Chain head: `f0774ab9926e8f5b18c83258b573d7d961fe30c37113531547d4837391da9094`
Seal commitment: `0068c2ef8fa9a40895f2041d601b0f6d0d6ed1267f25b99d847c91b96f3acfca`

**Why the record is tamper-evident, and how the buyer checks it without trusting the seller.** Two
independent defences:

1. **The chain.** `entry_hash = sha256( canonical_json({ "i": index, "p": payload, "h": prev_hash }) )`,
   with the genesis link `sha256("")`. Change any payload and its entry hash stops matching; reorder
   or drop an interior entry and the `index`/`prev_hash` links break. The buyer recomputes the
   formula above — it is stated verbatim and used by the chain — and trusts no one.
2. **The seal.** A top-level SHA-256 commitment over every field except the seal block, which commits
   to the chain **length and head**. This catches the one tamper the chain alone cannot — **dropping
   the LAST entry** — because the remaining links are still self-consistent but the seal fails.

`verify` recomputes, it does not trust: it rebuilds the chain with the repo's own `AuditChain`, re-derives
the refusals, the reason and rule tallies, the counts and the seal commitment from the chain entries,
and cross-checks every rule count against the gate's **own** `stats()` counters — so the record and the
gate cannot silently disagree. Exit codes: **0** the record VERIFIES; **3** it does not (a tamper or a
bad seal); **2** bad input.

**The teeth.** `tests/test_enforcement_record.py` mutates the record **thirteen ways** and requires
verification to **FAIL** on each — a flipped byte in a reason, a flipped entry hash, two entries
reordered, an interior entry dropped, the last entry dropped, a refusal dropped, a reason edited, a
fabricated refusal added, the seal edited, the chain head edited, a count edited, the session spec
edited, a payload field deleted. One test proves the seal's specific job: dropping the last entry
leaves a chain that `AuditChain.verify()` **still passes**, and the record still fails.

**(B) The verification report.** `tools/verification_report.py BOT.json` prints five sections in a
fixed order, the moment it reads the bot definition:

| # | section | what it answers |
|---|---|---|
| 1 | **realised / carried split** | is the profit a trade outcome, or a boundary close? |
| 2 | **attribution** | does any measurable feature separate winners from losers? |
| 3 | **cost model** | what was charged, and was it *this basket's* cost? |
| 4 | **out-of-sample result** | what did the bot do on TEST, after cost? |
| 5 | **decisive gate** | does it beat the alternative it could have been spent on? |

The realised/carried split is the load-bearing disclosure. MT5's Strategy Tester force-closes every
position still open when the window ends and writes `end of test` on that closing deal. That profit
is **CARRIED** — an open position marked to market at an arbitrary calendar date — never a trade the
strategy chose to exit. The split reuses the hardened `tools/report_realised.py` path and asserts
`reported = realised + carried` exactly. `None` is **NOT MEASURED**, never `0`. The process exits
**0** only when the decisive gate certifies the bot, and **3** otherwise — a non-zero exit is a
feature: the instrument is useful precisely when the answer is "this bot does not beat the
alternative".

**(A) The chassis.** One run over the six-strategy default portfolio produces **one** hash-chained
audit log; the number of orders in the broker's log equals the number of *approved* gate events in
the chain — **no orphan orders**. Every bypass vector is attempted by the suite and **refused** (a
raw dict, an `Order`, `None`, a forged receipt, a replayed receipt, a foreign receipt, a tampered
receipt, and a rogue strategy that grabbed the broker handle). The mechanism is not "always refuse":
an in-limit proposal is admitted and its receipt verifies.

---

## 3. The differentiation — stated structurally, not as a superlative

### 3.1 The empty position, measured on the marketplace's own listings

The programme's own reading artifact (`docs/WAVE_MARKET_BRIEF.md`, re-verified live on the category
page) records the marketplace as two tiers, each missing the same thing:

| tier | price | traction | shape | the gap |
|---|---|---|---|---|
| **A — volume utilities** | **$39–$149** | 686 / 216 / 170 / 149 reviews; **12,946–38,712 demo downloads** | *every top one is an on-chart GUI panel* | **no enforcement record** |
| **B — risk-enforcement guards** | **$59–$950** | **max demo downloads ~35**; the $700 and $950 entries have **zero reviews** | guard, no GUI | **no tamper-evident record that the guard FIRED** |

Those are the **sellers' published listing figures**, read off their own pages, labelled as theirs —
structural context for a category, **not** this programme's results and **not** a comparison of
product quality. The programme has zero reviews of its own.

The observation is structural: the tier with the demand has no enforcement record, and the tier with
the mechanism has no *record that the guard fired*. The direct-channel offer does not sell into that
marketplace; it sells the artifact the gap describes — to a buyer whose job is to **prove** the
control operated, not to browse a store.

### 3.2 The differentiator is the record, and the record is a different kind of artifact

The differentiation is **not** "our guard is better". It is that the deliverable is a **recomputable
refusal record** rather than a claim:

- A screenshot, a metric table or a backtest curve is **asserted**; a reader has to believe the
  author.
- The enforcement record is **recomputed**; a reader recomputes the SHA-256 chain from the record's
  own bytes and either it verifies or it does not. The seal catches the tamper the chain alone
  cannot (dropping the last entry).

That is a structural difference in the **kind** of evidence, not a superlative about a product. It is
also the reason the artifact is sellable at all: **the buyer does not have to trust the seller.**

### 3.3 What is NOT claimed about competitors

**No named competitor is claimed to be beaten.** No competitor's code was run by this unit or by the
programme. A competitor is cited **only** from their own published listing figure, and always
labelled as such (§3.1). No invented competitor metric appears anywhere in this document, and no
fabricated benchmark appears anywhere in it.

---

## 4. The engagement shape, and the first paid step

### 4.1 The ranking criterion — stated, so it is not a wish

The rungs below are ranked by **time to first invoice**, and the criterion is explicit: ordered by
**how many things outside this programme must be true before an invoice can be raised** — fewest
first. The dependencies are, in increasing order of count: (i) the buyer supplies one input file;
(ii) the buyer supplies their strategy set and limits; (iii) the buyer completes procurement,
security review and integration.

**No duration was measured and none is promised.** The ranking is this unit's **decision**, ordered
by that dependency count; it is a sequencing decision, not a measured calendar figure.

### 4.2 The ladder, fastest to slowest

| rank | engagement | what the buyer supplies | what they get back | external dependencies before invoice |
|---|---|---|---|---|
| **1 — the first paid step** | **Bot Verification + Reference Enforcement Record** (fixed fee) | **one bot definition file** | the five-section verification report + its structured JSON; a **sealed reference enforcement record** + the one-command verifier | **one** (one input file) |
| 2 | **Governance pilot** — run System A over the buyer's strategy set | their strategies and their declared limits | one hash-chained audit log over their portfolio; the refusal record with reasons; the bypass-attempt test evidence | **two** (strategy set + limits) |
| 3 | **Embedded licence / integration** — the chassis and verification instrument delivered into the buyer's environment | procurement, security review, integration | the systems in their environment, with an integration engagement | **three or more** |

### 4.3 The first paid step, named

**Rung 1 — the fixed-fee "Bot Verification + Reference Enforcement Record".**

This is the smallest thing the buyer can buy that produces a result, because it is **one input file
and one command**:

1. The buyer supplies **one bot definition** (their own book, their DEV/TEST windows, their own
   per-basket cost, and the alternative they could have been spent on instead).
2. This programme runs `tools/verification_report.py BOT.json` and delivers the **five-section
   report** and its structured JSON. This is the one piece of the pack that consumes the buyer's
   **own data**, and the tool runs on a bot it has never seen.
3. Alongside it, the pack delivers a **sealed reference enforcement record** produced by
   `tools/enforcement_record.py`, plus the **one-command verifier** the buyer runs themselves — so
   their auditor verifies by recomputation, without trusting the vendor.

**The honest scope of the record, stated in the offer and not buried.** The enforcement record is a
record of a **governed synthetic session** through the chassis — a deterministic fixture, an
in-process broker, no live market. It **proves the guard fired, with a named reason, and that the
record is tamper-evident**. It does **not** prove anything about the buyer's live account, their live
venue, or their live enforcement; and it makes no claim about any bot's return. The buyer can
configure the session's limits and probe strategies, so the record is a governed session under
**their declared** limits — never a record of their production enforcement. Saying this in the offer
is what makes the pack sellable rather than a liability.

**Rung 2 (governance pilot)** and **Rung 3 (embedded licence)** are described for completeness; the
first paid step is Rung 1.

---

## 5. What is NOT claimed

Stated plainly, because the offer is worth nothing if these are implied rather than excluded.

- **No customer, no reference, no testimonial, no case study, no logo.** **No customer, subscriber or
  user exists for anything built here.** There are none to name, and none is named.
- **No revenue, no AUM, no sales figure.** None exists.
- **No performance claim, no profit hint, for any bot.** All 14 strategy bots are measured losers and
  stay withheld.
- **No measured latency figure.** No latency figure was measured on this host, and none is presented
  as an execution benchmark. (Any future latency figure would have to name its layer — software-path,
  wire, or tick-to-trade — and would still be a figure about a specific machine, not a capability.)
- **No benchmark against a named product.** No competitor's code was run.
- **No regulatory certification.** The artifact's shape is relevant to obligations that name risk
  controls and record-keeping — MiFID II **RTS 6** (algorithmic-trading risk controls and record
  keeping), **DORA** (operational-resilience evidence), **ISO/IEC 42001** (AI management systems) and
  the **EU AI Act** (record-keeping and human-oversight provisions). The systems are **DESIGNED TO
  SUPPORT** an evidence obligation of that kind. They are **not certified, not achieved and not
  compliant** with any of them, and no regulator or standards body has assessed them. "Designed to
  support" is the whole of the claim; anything stronger is not made.
- **Zero customers makes CAC, LTV and retention uncomputable.** With no customers there is no
  acquisition cost, no lifetime value and no retention to compute — they are **uncomputable**, not
  small. This offer states that rather than filling the gap with a projection.

**The forbidden vocabulary**, named here only to forbid it — never as a measured fact about this
system or any bot: `outperforms`, `faster than`, `sub-millisecond`, `zero-latency`,
`institutional-grade`, `AI-driven`, `profitable`. None is asserted anywhere above.

---

## 6. Evidence boundary — what this proves and what it does not

- **Proves:** the gate refused, with a named reason, in a specific, reproducible governed session;
  and the refusals are sealed in a SHA-256 hash chain that a stranger verifies by recomputation
  alone. The verification instrument tells the truth about a bot — including one that fails.
- **Does not prove:** anything about any bot's return (no bot is run); anything about a live account
  (nothing is transmitted); anything about a market (the bars are a fixture); anything about the
  buyer's production enforcement (the record is a governed synthetic session).
- **No `.mq5` was touched** by the systems. This is Python only; nothing here compiles MQL5.
- **The classification of a refusal into a *rule*** is the tool's mapping from the gate's reason
  string (stated in `_RULE_PATTERNS` in the source and cross-checked against the gate's own
  counters) — it is a mapping, not a second measurement.

---

## 7. Commands behind every claim

Each number in this document has a command behind it; the machine-readable ledger is
`out/wave_ship/S4.json`.

```
# the enforcement record — run, seal, self-verify (writes out/wave_market/enforcement_record.json)
/usr/bin/python3 tools/enforcement_record.py
# 702 chain entries / 700 gate events / 2 approvals / 698 refusals (404 firing, 294 declined)
# rules: hard_gate_drawdown 399, stop_always 1, sizing_zero 1, correlation_cap 1,
#        position_count_cap 1, total_open_risk_cap 1
# chain head f0774ab9…, seal 0068c2ef…  ->  VERDICT: VERIFIED (every check passed)

# a stranger's one command — verify a record by recomputation
/usr/bin/python3 tools/enforcement_record.py verify out/wave_market/enforcement_record.json
# -> VERDICT: VERIFIED

# the enforcement-record teeth
/usr/bin/python3 -m pytest tests/test_enforcement_record.py -ra     # 27 tests

# the four suites that ship with the artifacts
env -u PYTHONPATH /usr/bin/python3 -m pytest \
  tests/test_system_a_chassis.py tests/test_system_a_console.py \
  tests/test_system_b_verification.py tests/test_enforcement_record.py -q
# -> 125 passed

# the chassis structural proof (exactly one broker call) + the read-only console invariant
/usr/bin/python3 -c 'src=open("src/mql5bots/system/chassis.py").read(); print(src.count(".send("))'
# -> 1
/usr/bin/python3 -c 'import sys; sys.path.insert(0,"src"); from mql5bots.system.console import read_only_violations, console_is_read_only; print(read_only_violations(), console_is_read_only())'
# -> {} True

# one governed run of the default portfolio (deterministic fixture; in-process broker)
/usr/bin/python3 -c 'import sys; sys.path.insert(0,"src"); sys.path.insert(0,"."); from mql5bots.system.chassis import build_default_portfolio; from harness.market import make_bars; c=build_default_portfolio(); r=c.run(make_bars(n=300, seed=20261011, regime="mixed")); print(r.summary()); print(c.chain.verify())'
# -> strategies=6 orders=25 approvals=25 blocks=1775 chain_ok=True chain_len=1825 ; True

# the verification instrument — the fleet decomposition and the decisive-gate exit code
/usr/bin/python3 tools/verification_report.py --fleet
# -> fleet: 49 reports | carried 16405.81 | realised -19684.62 | reported -3278.81 | flagged 28
/usr/bin/python3 tools/verification_report.py --example > bot.json
/usr/bin/python3 tools/verification_report.py bot.json ; echo "exit=$?"
# -> strict_verdict() = loses-to-alternative ; exit=3

# the canonical test gate (background a full-suite run; it exceeds a foreground timeout)
env -u PYTHONPATH /usr/bin/python3 -m pytest
```

---

## 8. May use / may not use

**May use** (each a field of a named source on disk, or a command this unit ran):

- the enforcement record's measured figures: **702** chain entries, **700** gate events, **2**
  approvals, **698** refusals (**404** enforcement-firing, **294** declined), the six per-rule counts,
  the chain head and the seal commitment — `tools/enforcement_record.py` (this unit's run);
- the two tamper defences (the chain formula and the seal over length and head), and the **13**-way
  mutation set that verification must fail — `tests/test_enforcement_record.py`;
- the chassis's **exactly one** broker call, the bypass refusals, and **no orphan orders** —
  `src/mql5bots/system/chassis.py`, `tests/test_system_a_chassis.py`;
- the read-only console invariant (`read_only_violations() == {}`) — `src/mql5bots/system/console.py`;
- the verification report's five sections and its exit `0`/`3` — `tools/verification_report.py`;
- **34** chassis tests, **24** verification tests, **27** enforcement-record tests, **125** across the
  four suites (this unit's run);
- the Tier A / Tier B listing figures in §3.1, as the **sellers' published listing figures**, labelled
  as theirs — `docs/WAVE_MARKET_BRIEF.md`;
- the withheld-signals fact: all 14 bots measured losers — `docs/WITHHELD_AND_WHY.md`,
  `docs/WAVE_SYSTEM_VERDICT.md`.

**May NOT use** (named here only to forbid them — never as a measured fact about this system or any
bot):

- any performance claim for any of the **14** bots — no return, no Sharpe, no drawdown improvement;
- `outperforms`, `faster than`, `sub-millisecond`, `zero-latency`, `institutional-grade`, `AI-driven`,
  `profitable` as a measured fact;
- revenue, customers, subscribers, clients or AUM — **none exist**;
- any latency figure presented as measured on this host or as an execution benchmark — none was
  measured here;
- a competitor's review count or download count presented as this programme's traction;
- any claim that the systems are certified, achieved or compliant with MiFID II RTS 6, DORA,
  ISO/IEC 42001 or the EU AI Act — they are **designed to support**, nothing more;
- any claim that the enforcement record proves anything about a live account or a live venue — it
  proves the guard fired in a governed synthetic session and that the record is tamper-evident;
- any claim that the governance chassis improves a strategy's outcome, or that the verification
  report confers an edge.
