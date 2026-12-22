# PANEL_CAPTURE — the demo capture, and why it is NOT PRODUCED

**Status of the artifact this document is about: `NOT PRODUCED`.**

The artifact is `docs/media/session_capture.gif` — a **real session capture**: pixels of a
running MT5 terminal window, with the PANEL visible and at least one honest **losing state**
shown as a number. It does not exist on this host. No capture was produced for this unit.

This document is the unit's deliverable either way. It records the state, the blocking reason
**verbatim**, the exact command that produced that reason and its exit code, what the capture
would have contained, and the one thing that was NOT done: **a rendering was not substituted
for a capture.**

## 1. The state, stated plainly

| Question | Answer |
|---|---|
| Does `docs/media/session_capture.gif` exist? | **No** |
| Was any session captured? | **No** |
| Is the state `NOT PRODUCED` or `failed`? | **`NOT PRODUCED`** — blocked, not failed |
| Was a rendering shipped in its place? | **No** |

`os.path.exists("docs/media/session_capture.gif")` is `False`. That is the whole of the claim:
nothing in this document describes an artifact that exists.

## 2. The blocking reason, verbatim

The capture session was driven by configuration, not by clicking, per the spec's own rule. The
exact command run was:

```
export WINEPREFIX="$HOME/Library/Application Support/net.metaquotes.wine.metatrader5"
export WINEDEBUG=-all
export PATH="$HOME/Applications/MetaTrader 5.app/Contents/SharedSupport/wine/bin:$PATH"
exec "$HOME/Applications/MetaTrader 5.app/Contents/SharedSupport/wine/bin/wine" \
 "$WINEPREFIX/drive_c/Program Files/MetaTrader 5/terminal64.exe" \
 '/config:C:\windows\temp\p7probe.ini'
```

The tracked process's own output ends with, **verbatim**:

```
wineserver crashed, please enable coredumps (ulimit -c unlimited) and restart.
```

The observed exit code was **-15** (SIGTERM) after **489 s** of uptime. A Wine prefix that
reports this cannot be driven further for a capture session, and no further `terminal64.exe`
launches are permitted for this unit.

### What was measured, in order — so the reason is not overstated

1. The launch **started**: the terminal's own log records
 `successfully initialized from start config "C:\windows\temp\p7probe.ini"`,
 `` and
 `Windows Server 2008 R2 Service Pack 1 build 7601 `.
2. A **real window rendered** and its pixels were readable: a window capture returned
 **1455 × 846**, titled
 `[account] - MetaQuotes-Demo: Demo Account - Hedge - MetaQuotes Ltd. - [EURUSD,H1]`.
3. The run was then **terminated with `pkill -f terminal64.exe`** (SIGTERM) to free the prefix
 for the compile step — which is when the output above appeared and the process exited
 **-15**.
4. One final, clean launch attempt (the single retry permitted) **also started and rendered a
 window**, but the required content described in §3 was still not on screen, and no further
 launches are permitted.

So: the Wine session is blocked for capture purposes — the prefix reports
`wineserver crashed` and cannot be driven further — and, independently of that, the content
the capture requires was never produced. Both facts are stated here rather than one being used
to hide the other.

## 3. What the capture WOULD have contained

This is the specification the artifact had to meet. It is recorded so a later attempt is
checkable, and so this document is not an omission dressed as a report.

| # | Element | Requirement |
|---|---|---|
| 1 | **Panel rows** | The panel's own rows, on the chart: **Risk amount**, **Position size**, **Exposure**, **Margin estimate**, **Money at stop**, **Unrealised P/L** — the six rows `mql5/Panel_Risk.mq5` draws |
| 2 | **The honest losing state** | At least one frame with the open result **negative and shown as a NEGATIVE NUMBER** — the panel renders it as `LOSS -12.34`, never as an arrow, a red candle or the word "drawdown" |
| 3 | **The boundary of the loss** | The stop and the **money at the stop** visible in that same losing frame, so the loss is legible rather than alarming |
| 4 | **Window chrome** | Enough of the terminal window — **window chrome** proving a *running terminal*: title bar carrying account/server/symbol/timeframe, the menu bar, Market Watch, the Navigator and the status bar. A borderless layout reads as a mock-up and is a reject |
| 5 | **`NOT MEASURED` where it applies** | Any row the panel genuinely cannot compute renders the literal token `NOT MEASURED`. A fabricated `0.00` is a reject; an empty book is an absence of trades, not a measured zero |
| 6 | **Provenance** | A sidecar naming the terminal **build**, the **symbol** and **timeframe**, the **account type (demo)**, the capture **date**, and the **panel build** shown |

The capture had to be a **real session**, driven by configuration, with the position drawn from
its own live values — never a hand-laid-out page, and never a level typed in to manufacture a
red number.

## 4. What was actually measured on this host (the near miss, recorded honestly)

The infrastructure is real and was exercised; the *content* was not achieved. Both halves:

- `terminal64.exe` is present at
 `~/Library/Application Support/net.metaquotes.wine.metatrader5/drive_c/Program Files/MetaTrader 5/terminal64.exe`,
 and the prefix carries a saved demo login (`config/accounts.dat`).
- The terminal **authorized on a MetaQuotes demo account** and logged
 `trading has been enabled, demo account - hedging mode` and
 `balance management has been disabled - demo account`. **No live account was traded** — the
 only account reachable here is a demo, and no order was sent by anything in this unit.
- The same synchronization line records **`0 positions, 0 orders`**. An account holding no
 position has no unrealised result, so the panel's `Unrealised P/L` row would have read
 `NOT MEASURED` — a correct, shippable state, but **not** the losing state this artifact
 requires.
- **The panel was never attached to any chart.** Attaching an EA is a GUI action, and synthetic
 GUI input does not reach a Wine-hosted terminal on this host (the OS-level *capture* of a Wine
 window's pixels works — that is how the window in §2 was read — but *input* does not land).
 No config-driven attach was established in this unit. With no panel on the chart there were no
 panel rows to photograph, which is the second, independent reason the capture could not be
 made.

Account number and server name are deliberately masked above, matching the capture's own rule
that no identifying account data may appear.

## 5. A rendering was NOT substituted for a capture

`docs/media/panel_demo.gif` exists: **364,833 bytes**, 1800 × 1040, 5 frames, produced by
`tools/build_panel_demo.py` from the shipped panel code. It is a **rendering** — a faithful
picture of what the panel computes, drawn in a page — and it is **not** a capture. It was not
renamed, not copied to `docs/media/session_capture.gif`, and not presented as a session.
Substituting it would be the same class of defect as a fabricated metric: a plausible artifact
standing in for a measurement that was never made. It stays where it is, labelled for what it
is.

## 6. Evidence boundary

In the house style — what is implemented, what is a stub, and what is **not exercised**.

**Implemented / measured this session.**

- The panel's six rows exist as MQL5 in `mql5/Panel_Risk.mq5`, including the live unrealised
 result, which it renders as `LOSS <negative number>` and otherwise as `NOT MEASURED`.
- A real MT5 terminal runs under Wine on this host and a real terminal window rendered; its
 pixels were readable by the OS-level window capture.
- The config-driven launch path works: the terminal initialized from a start config, authorized
 on the demo account, and wrote its own log lines quoted in §2 and §4.

**A stub.**

- `tools/build_panel_demo.py` → `docs/media/panel_demo.gif` — a rendering pipeline, and it says
 so in its own footer. It is not a capture and must never be listed as one.

**NOT EXERCISED.**

- **The capture itself. It is `NOT PRODUCED`.** No `docs/media/session_capture.gif` and no
 capture sidecar exist.
- **No panel was attached to a chart** in this unit, and therefore no panel row was ever
 photographed.
- **No order was sent** by this unit and no position was open at any point; the losing state was
 never produced, and it is not staged anywhere.
- No performance figure for any bot was measured here, and none is claimed.

## 7. What the capture must NOT contain

- **No performance claim for any bot.** This programme's position is that the fleet's reported
 net was carried on a realised loss; an image implying a profitable system is a false claim in
 picture form. The rule is absolute: **no performance claim** of any kind, in any frame.
- **No equity curve or track record** — a metrics table with a slope.
- **No fabricated metric**, at any size, in any cell.
- **No identifying account data** — no account number, no server name, no real balance.
- **No invented row**: every cell is either a measured figure or the literal `NOT MEASURED`.

## 8. Open items this document creates

1. **The capture remains to be produced**, and it needs a session in which (a) the panel is
 attached to a chart and (b) the account holds a position whose live result is negative. A
 position opened at market shows the spread as an immediate loss, which is an honest
 negative number — but it must come from the position's own live state, never from a typed-in
 level.
2. **The panel must be attachable by configuration**, or the capture needs a human to attach it
 once: synthetic input does not reach the Wine-hosted terminal, and a GUI-driven attach is
 therefore not reproducible.
3. **The Wine prefix must be stable across a launch → compile → relaunch cycle.** A prefix that
 reports `wineserver crashed` after the terminal is terminated cannot host the session a
 capture needs.

## 9. Verification of this document

Run from the repository root, on Python 3.9:

```
/usr/bin/python3 -m pytest tests/test_panel_capture.py
```

The tests were written **before** this document existed and were RUN in that state: **14 failed,
0 passed**, every one of them for the right reason —

```
AssertionError: docs/media/PANEL_CAPTURE.md has not been written
```

— an assertion about the missing document, not an import error that would have proved nothing.
`tests/test_panel_capture.py` also cross-checks the prose against the filesystem, so this
document cannot silently keep claiming `NOT PRODUCED` after a capture is produced, and it runs
the repository's own claim auditor over this file to prove it carries no performance claim.
