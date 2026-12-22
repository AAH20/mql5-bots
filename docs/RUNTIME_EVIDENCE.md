# Runtime evidence — the panels on a real chart

**This file closes the last open evidence class.** For five waves the panels had compile proof,
static-gate proof and test proof — but had **never been run**. This records the runtime run, what it
proved, what it did not, and how to reproduce it.

## The evidence

`docs/runtime_evidence/panel_render_with_record.png` — the Strategy Tester's own visual window:

```
Strategy Tester Visualization : Panel_Enforcement on EURUSD,H1 from 2024.01.08 to 2024.01.19
```

with the panel drawn on the chart:

```
ENFORCEMENT RECORD:
read-only: no order path. it displays a record.
source=enforcement_record.json
refusals 698 · enforcement firing 404 · strategy declined 294
gate events 700 · approvals 2 · chain entries 702
chain head <hash> · seal commitment <hash>
rules that fired: hard_gate_drawdown x399, stop_always x1, sizing_zero x1,
                  correlation_cap x1, position_count_cap x1, total_open_risk_cap x1
reasons (the gate's own string): drawdown limit 0.01 breached x399, no setup x252, holding 42, ...
record file sha256: 51b38563bff7ef8ff5886af1e6d6aa553320951f...
NOT the seal: a fingerprint of the file bytes
NOT VERIFIED HERE -- verify: enforcement_record.py verify
```

### Every count reconciles with the sealed record

| shown on the chart | the record's own value | |
|---|---|---|
| refusals **698** | 698 | ✅ |
| enforcement firing **404** | 404 | ✅ |
| strategy declined **294** | 294 | ✅ (404 + 294 = 698) |
| gate events **700** | 700 | ✅ |
| approvals **2** | 2 | ✅ |
| chain entries **702** | 702 | ✅ |
| rules + counts | `{'hard_gate_drawdown': 399, 'stop_always': 1, 'sizing_zero': 1, 'correlation_cap': 1, 'position_count_cap': 1, 'total_open_risk_cap': 1}` | ✅ |
| `record file sha256` | `51b38563bff7ef8ff5886af1e6d6aa553320951f…` | ✅ |

**The fingerprint was verified against a computed value**, not against the screen: `shasum -a 256`
of the record file equals the string the panel rendered. A vision pass on the screenshot appeared to
read a different hex string; it was a transcription artifact of a long hex run, and the computed
value is the authority.

## What this proves — and what it does not

| class | status |
|---|---|
| compiles | ✅ `Result: 0 errors, 0 warnings` |
| static gates | ✅ `lint_mq5`, `parity.check_ea` → `[]` |
| unit tests | ✅ `tests/test_panel_enforcement.py` (35) |
| **loads as an EA in the Strategy Tester** | ✅ log: `visual testing of Experts\Advisors\AAH20\Panel_Enforcement.ex5` |
| **draws on a live chart** | ✅ captured |
| **finds and renders its sealed input** | ✅ every count reconciles |
| **states its own boundary on the chart** | ✅ `NOT VERIFIED HERE` and `NOT the seal` |
| **refuses to fabricate** | ✅ renders `record: NOT MEASURED` when the input is absent |
| **is read-only** | ✅ no order path in executable code |
| runs on a **live broker feed** | ❌ **never** — the tester is a simulation |
| has a **chart-attached capture of a real session** | ❌ the tester's visual window is not a live session |

**The panels have never touched a live account.** This is a Strategy Tester run against historical
data. The demo artifact is a *render*; this is a *tester* run. Neither is a live session capture, and
no listing may imply otherwise.

## The defect this run found, and the fix

The first run rendered **`record: NOT MEASURED`** — correctly, because MT5's Strategy Tester
**isolates the EA's `MQL5/Files`** from the terminal's. A reader that only looks locally can never
find its input under test, so a buyer running this in the tester would have seen an empty panel.

**Fix:** `ReadTextFile` now tries the local `MQL5/Files` first and **falls back to `FILE_COMMON`**,
the folder the tester shares with the terminal. That is the difference between the first capture
(`NOT MEASURED`) and this one (the full record).

## Reproducing it

```bash
# 1. the EA goes where the config resolves it - Experts\Advisors\AAH20\
cp mql5/Panel_Enforcement.ex5 "$MP/MQL5/Experts/Advisors/AAH20/"

# 2. the record goes where the tester can read it - the COMMON folder
cp out/wave_market/enforcement_record.json "$COMMON/enforcement_record.json"

# 3. one terminal per prefix; sweep orphans first (see the skill)
#    Visual=1 renders the chart; Model=2 and a SHORT range reach it fast
#    (Model=1 over six months spends minutes before the first bar)
"$WINE" terminal64.exe /portable "/config:C:\\windows\\temp\\visual_fast.ini"

# 4. read the window: the Wine process reports as app name "wine", not "MetaTrader 5"
```

**Two traps, both now in the skill:** the EA path (`Experts/Advisors/AAH20/`, not `Experts/AAH20/`
— this has bitten twice), and the tester's file isolation.
