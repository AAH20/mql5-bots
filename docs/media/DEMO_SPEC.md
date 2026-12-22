# DEMO_SPEC — the demo artifact the MQL5 Market category rewards

**Status: the capture specified here is NOT PRODUCED.** Nothing in this document is a
description of an artifact that exists. It is the specification of the artifact that must be
produced, plus the acceptance list a produced artifact has to satisfy. See
[Evidence boundary](#8-evidence-boundary) for exactly what is implemented, what is a stub, and
what is not exercised.

This is a spec for the **System A** panel ("Verifiable Risk Governance for MT5") — the one
listable product. It is **not** a spec for any bot. The 14 bots are measured losers and carry
**no performance claim** anywhere in this programme; the demo must not imply one.

## 1. Why this artifact exists

The category is won on one image. The top-listed MT5 utility's hero image is a **real session
capture** — a live EURUSD M15 candlestick chart with an open position drawn on it, and
right-edge labels carrying real money. Measured 2026-10-13 from the listing's own marketing
screenshot (downloaded from `c.mql5.com`, not described from memory), those labels read:

```
TP 377 | 271.44 USD | 3.03% | 1.16692
Buy | 0.72 | -15.84 USD | 1.16315
SL 123 | -88.56 USD | 0.99% | 1.16192
```

The single most instructive detail is the middle line: **the position is in a small loss
(−15.84 USD) and the marketing image does not hide it.** The listing still sells, because the
loss is bounded and legible — the stop is visible, and the money at the stop is visible.

**A metrics table is not a demo, and a reader can tell.** A table of win rate, profit factor and
expectancy is the *opposite* of this artifact: it is an assertion about the past with no
position, no stop and no legible downside. This spec exists so that when the capture is made it
is made to the standard the category actually rewards, and so that the honesty of a losing state
is a requirement rather than an afterthought.

## 2. The artifact

| Property | Value |
|---|---|
| Path | `docs/media/session_capture.gif` |
| What it is | A **real session capture**: pixels of a running MT5 terminal window, taken from the screen — not a rendering, not an SVG, not a hand-laid-out HTML page |
| Format | Animated GIF, lossless enough to read the level labels |
| Canvas | Same as the current rendered demo, so the two are directly comparable: **1800 × 1040** |
| Frames | 3–6, one per required state (see §3) |
| Frame delay | Long enough to read the money labels without pausing — 120 (1.2 s) is the current demo's delay and is the floor |
| Provenance | A sidecar block (below) is mandatory; an unprovenanced image is a reject |

The current `docs/media/panel_demo.gif` is **not** this artifact. It is 364,833 bytes of
1800 × 1040 rendering, 5 frames, produced by `tools/build_panel_demo.py` from
`mql5bots.panel.risk_view` / `journal_view`. It is a faithful rendering of what the panel code
computes, and it is honest about that in its own footer — but it is a **rendering**, and the
category's benchmark is a **real session**. Both files may ship; only one of them is the demo.

### Provenance sidecar (mandatory)

The produced capture must be accompanied by a text block naming, at minimum:

- the MT5 terminal **build number** and the platform it ran on;
- the **symbol** and **timeframe** shown;
- the **account type** (demo) and an explicit statement that **no live account was traded**;
- the **date** of the capture and the command or config that drove the session;
- the panel build the capture shows, so a reader can match the image to a compiled artifact.

## 3. What MUST appear on the capture

Every row is a requirement, not a suggestion. A capture missing any row is a reject.

| # | Element | Must appear | Why |
|---|---|---|---|
| 1 | **Entry level** | A horizontal line at the position's entry price, labelled with the price | The entry is the reference every other number is measured from |
| 2 | **Stop level** | A horizontal line at the stop price, labelled with the price | The whole promise is that the downside is visible before it happens |
| 3 | **Target level** | A horizontal line at the take-profit price, labelled with the price | The reward has to be as legible as the risk |
| 4 | **Money per level** | The cash figure **at each level, individually** — money at the target, money at the stop, and the current open P/L — each also as a percentage of equity | "Per level" is the requirement. One aggregate risk figure does not satisfy it, because it hides which level costs what |
| 5 | **Profit and loss zones** | A shaded profit zone between entry and target, a shaded loss zone between entry and stop | Makes the bounded-loss claim visible in one glance, the way the benchmark image does |
| 6 | **Panel read-out** | The panel's four rows, on the chart: **Risk amount**, **Position size**, **Exposure**, **Margin estimate** | The capture must show the product, not just a chart. These are the rows `Panel_Risk.mq5` draws |
| 7 | **A position** | An actually-open position with the levels above drawn from **its own** entry / stop / target values | Drawn from a real position, never typed in. A drawn rectangle that does not correspond to a position is a fabrication |
| 8 | **Window chrome** | Enough of the terminal window — title bar, symbol and timeframe in the window — that a reader can see this is a running terminal and not a mock-up | The category's benchmark is recognisably a terminal. A borderless layout reads as a mock-up |
| 9 | **The honest losing state** | See §4 | The product's entire differentiating claim |

### The money figures the capture must reproduce

For the worked example the panel code already computes — equity 10,000.00, risk 1.00%,
stop 10.0 points, one 0.50-lot position at 1.10000 — the shipped Python model returns:

```
Risk amount 100.00 USD
Position size 10.00 lots
Exposure 0.55 USD
Margin estimate 0.01 USD
```

These are the **model's** output for a declared worked example, produced by
`mql5bots.panel.risk_view.risk_rows`, not by a broker. A capture that shows these four rows
must show figures consistent with its own declared inputs — if it shows different inputs, the
figures differ, and that is correct.

Two honest caveats the capture must not contradict:

- **Exposure is not an FX notional.** The module computes `sum(lots * entry)`; 0.50 lots of
 EURUSD is on the order of 55,000 of notional exposure, not `0.55`. The value is the module's
 declared convention, and the capture's caption must not present it as a currency notional.
- **`Margin estimate` comes from the terminal's own model** (`OrderCalcMargin`), so it is a
 terminal figure, not the Python model's. If the capture shows the terminal's number, it must
 say so.

## 4. The honest losing state (non-negotiable)

At least one frame must show a position **in loss**, and it must satisfy all of:

1. **The open P/L is negative and shown as a number.** A loss arrow, a red candle or the word
 "drawdown" is not a number.
2. **The stop is still on the chart**, with the money at the stop still labelled — the loss is
 shown *with its boundary*, which is what makes it legible rather than alarming.
3. **The panel shows the unrealised loss.** The live unrealised loss is the product. The
 marketplace's top listings show no drawdown, no stop and no balance; that omission is the
 gap this product fills, and the capture is where it is filled.
4. **The loss is not staged.** It is the position's actual state at capture time. Moving the
 entry to manufacture a red number is a fabrication and is rejected by the same rule that
 rejects a fabricated metric.
5. **No value is invented to fill the frame.** Where the panel genuinely cannot compute a row
 — no position open, no stop, nothing to size against — the row shows the literal token
 `NOT MEASURED`. `NOT MEASURED` is a correct, shippable state; a fabricated `0.00` is not.
 An empty book is an absence of trades, not a win rate of 0.00%.

A capture containing only winning frames is a **reject**, regardless of image quality. The
losing frame is the artifact's reason to exist.

## 5. What must NOT appear

- **No performance claim for any bot.** The measured position of this programme is that the
 fleet's reported net was `+16,405.81` carried on a `−19,684.62` realised loss, and that the
 DCC clusters' held-out information ratio is negative for all eight. An image that implies a
 profitable system is a false claim in picture form.
- **No equity curve or track record.** An equity curve is a metrics table with a slope.
- **No fabricated metric**, in any cell, at any size.
- **No identifying account data.** No account number, no server name, no real balance.
- **No claim about speed, latency or comparison to another vendor.** Nothing in this artifact
 asserts either.

## 6. How the capture is made (conditions to satisfy)

The session is driven **by configuration, not by clicking**, because synthetic GUI input does
not reach a Wine-hosted terminal: the only input that lands is a real-pointer click with the
terminal frontmost, and that hijacks the operator's cursor. So:

- **Terminal.** MT5 runs under Wine on macOS. The `/Applications/MetaTrader 5.app` bundle on
 this host is the **iPhoneOS** build and can never compile or run MQL5; the usable install is
 `~/Applications/MetaTrader 5.app`, whose Wine prefix carries `terminal64.exe`. Any capture
 must come from the latter.
- **Headless session.** The Strategy Tester runs headlessly under Wine and is the proven way to
 get a real session without driving a GUI. Its config must carry `/portable`, a numeric
 `Period`, `Model=1`, an `Expert=` with the `.ex5` extension, and `ShutdownTerminal=1`; a
 missing one of those produces a silent no-op that looks like a success.
- **One-time human step.** The terminal needs a logged-in account once (`accounts.dat`); a
 `[Common] Login=/Password=/Server=` section in the config does not substitute. This is a
 ~30-second human action and must not be automated by stealing focus.
- **Pixels.** Capture the terminal **window's pixels** with the OS-level capture facility
 (`computer_use capture` reads a Wine window's pixels correctly). The tester's own report
 writes **zero-byte PNG companions** — those are not a capture and must not be shipped as one.
- **One terminal at a time.** A second Wine terminal instance makes the tester silently not
 start.

## 7. Acceptance checklist

A produced capture is accepted only when every line below is yes. The checks are written so
most can be run by a machine; the rest are one human glance.

| # | Check | How it is checked |
|---|---|---|
| 1 | The file exists at `docs/media/session_capture.gif` | `os.path.exists` |
| 2 | It is a real capture, not a rendering | A human glance: window chrome and terminal text rendering are present |
| 3 | Entry, stop and target lines are all visible with prices | Human glance against §3 rows 1–3 |
| 4 | Money is labelled **per level**, not once in aggregate | Read the labels: three distinct cash figures |
| 5 | At least one frame shows a negative open P/L as a number | Read the frame |
| 6 | The stop and its money are visible **in that same losing frame** | Read the frame |
| 7 | The panel's four rows are legible | Read the frame |
| 8 | Every cell is either a figure or the literal `NOT MEASURED` | Read the frame; no blank or invented cell |
| 9 | The provenance sidecar exists and names build, symbol, timeframe, account type and date | `os.path.exists` on the sidecar, then read it |
| 10 | The prose in this spec and the filesystem agree that the capture is `NOT PRODUCED` | Machine-checked by `tests/test_demo_spec.py` |

## 8. Evidence boundary

In the house style — what is implemented, what is a stub, and what is **not exercised**.

**Implemented (verified this session).**

- The panel's four read-out rows exist as MQL5: `mql5/Panel_Risk.mq5` (276 lines) draws
 `Risk amount`, `Position size`, `Exposure`, `Margin estimate` as chart labels, and its whole
 contract is that a value it cannot compute renders as the literal token `NOT MEASURED`
 rather than a fabricated `0.00`.
- The panel's row values are reproducible from shipped Python:
 `mql5bots.panel.risk_view.risk_rows` returns the four figures quoted in §3.
- The rendered comparison artifact exists and is reproducible by one command:
 `tools/build_panel_demo.py` → `docs/media/panel_demo.gif`, 1800 × 1040, 5 frames, 364,833
 bytes, every value computed from the shipped code.

**NOT IMPLEMENTED in the shipped MQL5 — the on-chart level overlay (price lines).**

The entry / stop / target **lines drawn on the chart**, and the money-per-level labels attached to
them, are **not implemented in the shipped MQL5**. Measured by walking every `.mq5` and `.mqh`
under `mql5/`: there are **zero** occurrences of the price-line objects
(`OBJ_HLINE`, `OBJ_TREND`, `OBJ_ARROW`). The panels draw text rows and `OBJ_LABEL` /
`OBJ_RECTANGLE_LABEL` elements; **nothing draws a price line**.

**SUPERSEDED — corrected here, with the mechanism.** An earlier version of this boundary also
claimed *"zero reads of the position's own levels"* (`POSITION_TP`, `POSITION_SL`,
`POSITION_PRICE_OPEN`). **That is no longer true.** `mql5/panel/RiskGovernancePanel.mq5` reads
`POSITION_PRICE_OPEN`, `POSITION_SL`, `POSITION_TP`, `POSITION_PROFIT` and `POSITION_SWAP`, and
**displays** them as text rows carrying money per level. The stale claim is recorded rather than
deleted because the distinction is the whole point: **reading a level and drawing a price line are
different claims**, and conflating them is what made the guard below trip on the panel. The guard
now pins the price-line construct only, and a second test pins the reads, so neither half can go
stale silently.

The overlay exists **only** as SVG geometry inside `tools/build_panel_demo.py`'s HTML. That is
the stub: a layout that shows what the overlay would look like, in a page, not in the terminal.
`tests/test_demo_spec.py::test_the_on_chart_overlay_is_still_not_implemented_in_mql5` pins this
against the tree and fails the moment the overlay is implemented, so this boundary cannot go
stale silently.

**A stub.**

- `tools/build_panel_demo.py` — a rendering pipeline, and it says so in its own footer. It is
 not a capture and must never be listed as one.
- The level overlay in the terminal — specified here, not written.

**NOT EXERCISED.**

- **The capture itself. It is NOT PRODUCED.** No `docs/media/session_capture.gif` exists, and
 no `session_capture` sidecar exists.
- **No live or demo account was traded** for any artifact in this repository.
- The Strategy Tester's *config path* is proven headlessly on this host by the project's own
 earlier work; a tester pass producing the position this spec wants to capture was **not** run
 for this unit.
- No performance figure for any bot was measured here, and none is claimed.

**Why the capture is not produced, stated plainly.** It is a separate step by the manifest's own
terms, and the step that remains is the GUI-side capture of a running terminal window. The
terminal is present and the headless session path is proven, but driving and capturing the
window needs the OS-level capture/foreground path, which is approval-gated on this host, and
synthetic input does not reach Wine. That is a **blocked capture**, not a failed one, and it is
reported as `NOT PRODUCED` rather than papered over with a rendering.

## 9. What producing this changes, and what it does not

**Changes:** the category's first question — "does the product exist and can I see what I stand
to lose?" — becomes answerable with pixels instead of prose.

**Does not change:** it is evidence that the panel exists and shows the loss. It is **not** a
performance claim, not a track record, and not evidence that any bot is worth listing. The
listable artifact remains the governance chassis; this demo is how a discretionary reader
verifies that the chassis does what it says.

## 10. Open items this spec creates

1. **The overlay must be written in MQL5** before a real capture can contain rows 1–3 of §3.
 That is the prerequisite defect this spec surfaces, and it is a code change, not a doc
 change.
2. **The capture and its sidecar** remain to be produced.
3. **The `Exposure` convention** (`sum(lots * entry)`) is a declared convention that reads as a
 currency notional. Either the capture's caption carries the caveat, or the convention is
 changed — with its tests — before the capture is made.
