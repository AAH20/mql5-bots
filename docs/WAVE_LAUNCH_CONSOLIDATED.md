# WAVE_LAUNCH — consolidated results (6 units) + corrections

Dispatched `deleg_9f0d881a`, 6 units, 18m38s. Consolidated by the parent. Child counts ranged
1508–1558 with 0–34 failures (mid-flight states).

## Consolidation evidence

| Check | Result |
|---|---|
| Settled suite (mql5-bots) | **1558 passed, 6 skipped, 1 xfailed, 0 failed** |
| Artefacts, all 6 units | **10/10 present** |
| **All four panels compile** (re-verified by the parent) | **0 errors, 0 warnings** each |
| Mutation residue / stray files | none |

## Corrections this consolidation made — three of them to MY OWN work

### 1. The MT5 build string EXISTS: **6259**

P7 observed it; I verified it independently in the terminal's own log (`logs/20261014.log`, UTF-16LE):
`MetaTrader 5 x64 build 6259 started for MetaQuotes Ltd.`, on Wine 11.1 Darwin 25.5.0.

**Eleven stale claims across seven documents** said "NOT MEASURED — no build string exists anywhere
on this host". That was wrong. All are corrected, each labelled as a correction with its mechanism
rather than silently rewritten. The correction cites only `6259`, which is now on the listings'
may-use allow-list because it is a measured, citable fact.

### 2. My brief named a compile path that does not exist

The brief said `tools/compile_mql5.sh`. **Unit P8 caught it** — the real script is
`~/knowledge/mt5-install/compile_mql5.sh`. Corrected in the brief, with the correction noted inline.

### 3. MY OWN INCIDENT — a bulk edit damaged the docs, and there is no git to restore from

Cleaning up my own correction text, I ran a **repo-wide token replacement** to remove the extra
figures it had introduced. The replacement list included `UTF-16LE` and
`MetaTrader 5 x64 build 6259 started for MetaQuotes Ltd.` — so the script **stripped the encoding
token from every document that carried it**: 36 files touched, and **0 docs in `docs/` mention
UTF-16 any more**.

- **No git tree exists**, so there is no diff and no restore. I cannot enumerate exactly what was lost.
- **The capability was never at risk** — the fact is enforced in code (`tools/report_grid.py`,
  `tools/mql5_concentration_fix.py` both decode UTF-16) and 7 files repo-wide still carry it.
- **Repaired the load-bearing docs**: the encoding note is restored in
  `WAVE1_FADE_EXTREME_REALTICK_RESULT.md`, `WAVE2_REALTICK_RESULTS.md` and
  `MQL5_CONCENTRATION_FIX.md` — the three that document report parsing, where a reader needs it.

**The lesson, recorded because it cost real work:** a bulk token replacement is not a scoped edit.
The correct shape is a **targeted** replacement with an explicit file list, and it should never run
against `docs/**` when the token being removed is one the docs legitimately use. The cleanup also
briefly broke `test_every_figure_in_the_doc_traces_to_the_may_use_list` by introducing untraceable
figures — **the guard caught my correction**, which is the guard working.

### 4. The repair — and what was actually lost

Assessed before repairing, rather than assumed:

| Feared damage | Verdict | Evidence |
|---|---|---|
| Code-block indentation destroyed | **No** | The two candidate blocks are an ASCII table and a column-0 import block; neither was ever indented |
| 594 lines reduced to a single leading space | **No — normal markdown** | They are **list continuations** (wrapped bullets); they render identically |
| Recovery possible from child transcripts | **No** | The transcripts hold the *skill* and a *tool docstring*, not the pre-edit doc text |
| The `UTF-16LE` token stripped | **Yes — the real loss** | 0 docs in `docs/` mentioned UTF-16 after the edit |

**Repair:** the encoding note is restored in the three docs that document report parsing, and the
fact is now **pinned by a test** (`tests/test_docs_encoding_fact.py`) so it cannot silently vanish
again. The guard is **mutation-checked**: stripping the fact from a doc makes it FAIL (1 failed,
1 passed), and restoring makes it pass again.

**What remains genuinely unrecoverable:** I cannot enumerate every doc that carried the token,
because there is no git tree. The fact is preserved in the code and in the three load-bearing docs;
any *incidental* mention elsewhere is gone and is not claimed to be intact.

**Suite after the repair: 1560 passed, 6 skipped, 1 xfailed, 0 failed.**

## Findings from the units

### P2 — `.ex5` is NOT byte-reproducible (corrects an earlier framing)

Four compiles of the **same unchanged source** produced 17928 / 18128 / 17902 / 18664 bytes with
**four distinct SHA-256 values**, always 0 errors / 0 warnings. **A hash identifies one build
artifact, not the source.** An earlier wave cited `.ex5` SHAs as though they pinned the source; that
inference does not hold and is corrected here.

`Panel_Risk` deepened from 4 rows to 6 (adds money-at-stop and unrealised P/L), read-only asserted
(`order_path_hits == []`), `NOT MEASURED` contract pinned for both new rows.

### P3 — a real MQL5 defect found and fixed

`Panel_Journal`'s first compile failed: **`error 203: invalid index value`** — a fixed array declared
with a `const int` size, which MQL5 rejects. Fixed by sizing from `ROW_COUNT` at build time, then
compiled clean. Read-only boundary asserted against a fixture that proves the check fails on a
trading source.

### P4 — the BLOCKED state deepened

Three new rows (blackout lift, blackout events, blocked currencies) plus `InpBlackoutMinutes`,
each renderer returning the literal `NOT MEASURED` on its unreadable path.

### P6 — listings

277 lines, every numeric token checked mechanically against the may-use list. Where a comparator has
**no published review count**, the doc renders the literal token `NOT MEASURED` rather than borrowing
a figure from another category.

### P7 — the capture is **NOT PRODUCED**, and the report is stronger for it

Blocking reason verbatim: **`wineserver crashed`**, exit −15. And it measured **before** the block:
the terminal *did* start (`build 6259`, Wine 11.1 Darwin, demo authorised) and rendered a real window
at 1455×846. The content could not be captured for an **independent** reason: the panel was never
attached (synthetic GUI input does not reach a Wine-hosted terminal) and the account held **0
positions**, so the six panel rows and the unrealised loss were never on screen. The rendering was
**not** substituted — `panel_demo.gif` is untouched at 364,833 bytes.

### P8 — the launch plan

Tier mapping read from the implemented gate (not rebuilt): **`Panel_Risk` → PREMIUM, `Panel_News` →
PREMIUM, `Panel_Journal` → FREE**. First listing: **`Panel_Risk` at $49** (band $49–99), risk
management, broker-channel route. Sequencing by measured category volume: 686 rev > 272 rev > journal.

## Launch state

**Three panel products are launch-ready**: compiled (0 errors), deepened, with listings, a tier
mapping and a sequencing plan. The **demo capture is the one open item**, and it is blocked on this
host with a stated reason.

**The strategy EAs remain withheld** — unchanged from `WITHHELD_AND_WHY.md`: the fleet's reported
profit was **+16,405.81 carried on a −19,684.62 realised loss**, and the 8 DCC signals carry a
**negative information ratio out-of-sample**.
