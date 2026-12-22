# L3 — Drop-in Include Bundle

**Tier:** L3 · **ICP:** first-time MQL5 EA developer · **Price:** $69
**Grounding:** the two MetaQuotes books in `~/knowledge/mql5-books/`, cited by page; measured
results in `docs/FLEET_REAL_DATA.md`; positioning in `docs/PRODUCT_LADDER.md` and
`docs/LAUNCH_STRATEGY.md`.

> **Governing rule:** a level is sellable only when the artifact behind it exists and its claim is
> scoped to what was measured. This page states the product and — in the **NOT-YET-VERIFIED**
> section below — exactly what has *not* been proven.

---

## What a "drop-in include" is

An MQL5 **include** is a `.mqh` header a developer places in the terminal's `MQL5/Include/`
directory and pulls into their own Expert Advisor with a single line:

```mql5
#include "risk_governor.mqh"
```

"**Drop-in**" means the buyer changes nothing structural to adopt it: copy the `.mqh` into
`Include/`, add the `#include`, call the documented entry points. Two properties make a header
genuinely drop-in rather than merely a file:

1. **An include guard.** Every header opens with `#ifndef <NAME>_MQH` / `#define <NAME>_MQH` (or
 `#pragma once`), so a header that is reached twice through two different `#include` paths does
 not redefine its symbols and fail the compile. `tests/test_l3_includes_bundle.py` asserts this
 for every shipped `.mqh`.
2. **No structural defects.** Every header returns **zero problems** from
 `harness.include_lint.lint_mqh` — no missing guard, no empty function stub, no dangling quoted
 `#include`, and no magic number where a price / lot / stop value should come from an input.
 These are the invariants a compiler cannot see; the linter reads the source text and reports
 them without a toolchain.

The L3 artifact is therefore a **bundle of headers plus a conformance suite the buyer can run**
against their own EA, not a black-box `.ex5`.

---

## What it is sold as: the money-management / audit layer the books omit

The books teach a first-time developer to build an EA around a model — and then say, in the
Neural Networks book's own EA-template chapter, that the template has no money management at all.

> **Neural Networks for Algorithmic Trading with MQL5**, §7.2 "Developing an Expert Advisor
> template using MQL5", **p654**:
> *"In particular, the Expert Advisor **completely lacks a money management block**. For
> simplicity, we use a fixed `Lot`."*

That is the gap L3 is sold into. The MQL5 book gives the legal API for the missing maths —
§6.4.7 (p1178–1189), `OrderCalcMargin` — but neither book ships a complete, tested
money-management layer or an audit trail.

**We are the money-management block the template omits.** L3 packages the fleet's
`risk_governor` (risk-first position sizing, hard drawdown / daily-loss / position-count gates,
close-on-breach) and `audit_trail` (a tamper-evident hash chain over trade records) as **drop-in
`.mqh` includes**, so the developer writing the EA the books teach can drop in the layer the
books leave out.

**Proof offered — scoped to what was measured.** The Python reference implementations behind
these includes have the fleet's zero-breach record: **266 trades over 10 years, 0 risk-limit
breaches**, maxDD 6.66%, PF 1.4721, corrected Sharpe 0.7677 (`docs/LAUNCH_STRATEGY.md` Pillar B;
`docs/FLEET_REAL_DATA.md`). That is a *risk-tool* claim — "the gate never breached its limits" —
which is exactly what the buyer is paying for. It is **not** a return or win-rate claim, and this
page makes none.

---

## How a buyer installs it

The bundle is produced and verified by `tools/package_includes.py`. The workflow:

1. **Receive the bundle directory.** It contains the `.mqh` headers, a generated `README.md`, and
 a `manifest.json` mapping every file to its sha256 digest.
2. **Verify integrity before trusting it.** A drop-in include is only "drop-in" if the copy is
 provably unmodified:
 ```
 python tools/package_includes.py --verify manifest.json
 ```
 It prints `verify: OK (<path>)` only when every file still matches its recorded digest. Any
 bit-rot or hand-edit makes it print `FAILED` and exit non-zero. (The packager refuses to write
 into a non-empty destination without an explicit `--force`, so a hand-edited include directory
 is never silently clobbered.)
3. **Copy the `.mqh` files into the terminal.** In MetaEditor: *File → Open Data Folder → MQL5 →
 Include*, then copy the headers there (a subfolder is fine — the includes are guarded, so
 nesting is safe).
4. **Include them in your EA.** At the top of your `.mq5`:
 ```mql5
 #include "risk_governor.mqh"
 #include "audit_trail.mqh"
 ```
5. **Wire the calls.** Run the governor's gate **before every order send** (it passes, resizes, or
 blocks the entry, and closes on a breach); log each trade event through the audit chain so the
 record is tamper-evident. The generated `README.md` and each header's comments carry the exact
 entry points.
6. **Compile your EA** in MetaEditor (`F7`). The include guards make double-inclusion safe.
7. **Run the conformance suite against the tree you installed from:**
 ```
 pytest tests/test_l3_includes_bundle.py -ra
 ```
 It discovers every `.mqh` under `include/` and `mql5/` (no name is hardcoded), asserts each has
 an include guard and is lint-clean, and requires the bundle to be non-vacuous (at least two
 headers — the `risk_governor` + `audit_trail` pair).

The packager itself is covered by `tests/test_package_includes.py`, which pins that a fresh
bundle self-verifies, that flipping one byte makes verification fail, and that the tool runs
standalone with no `PYTHONPATH`.

---

## NOT-YET-VERIFIED

This section is deliberately explicit. As of the writing of this page, the following are **not
true**, and nothing above should be read as claiming otherwise:

- **No `.mqh` has been compiled on this host.** The headers are being written by sibling agents
 in parallel with this document. `tests/test_l3_includes_bundle.py` **skips with a named reason**
 when no `.mqh` exists yet, so it currently reports a skip, not a pass — there is no green to
 misread.
- **No `.mqh` has been executed on this host.** No header has been loaded by MetaEditor, run in a
 Strategy Tester, or attached to a live chart. There is no execution evidence of any kind.
- **The exact header filenames and entry-point signatures are unconfirmed.** Because the files do
 not exist yet, the names used above (`risk_governor.mqh`, `audit_trail.mqh`) are the planned
 names; the install steps describe the **intended** workflow and have not been performed by any
 buyer or on any terminal.
- **The zero-breach record belongs to the Python reference, not to a compiled include.** The
 measured 266 trades / 10 years / 0 breaches are the fleet's `risk_governor` reference
 implementation; no compiled `.mqh` has reproduced them.
- **No customer, sale, revenue, review, or live signal exists** at this tier or any other. The
 price ($69) is a listing decision, not a realised number.
- **The conformance suite proves structure, not correctness.** It reads source text: it can prove
 a header has a guard and is lint-clean, and it cannot prove the header behaves correctly at
 runtime. That requires a compiler and a run, neither of which has happened here.

When the first `.mqh` lands, the suite stops skipping and starts enforcing the guard and
lint-clean gates on the real files; that transition — not this page — is what would move any of
the above from *unverified* to *verified*.
