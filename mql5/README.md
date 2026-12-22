# mql5/ — the MQL5 layer

This directory holds the fleet's Expert Advisor sources. It is the **only** place `.mq5` code
lives, and every file here is bound to a tested Python reference by the parity harness
(`harness/parity.py`). Nothing here has been compiled on this host — see "Compiling" below.

## How the layer is organised

| File | Role |
|---|---|
| `_TEMPLATE.mq5` | The **frozen skeleton** every EA is generated from. Do not edit its invariant markers. Excluded from the conformance gate by design (leading `_`). |
| `Risk_Governor.mq5` | The **one working reference EA** (fleet bot #2). Match its structure. |
| `Execution_AC.mq5`, `ONNX_Bridge.mq5` | Present as of this wave (bots #3 and #1). Each is mapped to a Python reference in `harness/parity.py` `REFERENCE_MAP` (lines 43–50). |
| `Quote_Ladder.mq5`, `Audit_Trail.mq5`, `News_Guard.mq5` | **Not present yet** (bots #5, #4, #6) — being written by sibling agents in this wave. Mapped in `REFERENCE_MAP`. Discovery is by directory walk, not a hardcoded list, so each appears the moment it lands. |

Every EA must satisfy the fleet contract:

- carry a `// INVARIANT: <name>` comment for **every** name in `REQUIRED_INVARIANTS`;
- define **every** handler in `REQUIRED_HANDLERS`;
- route every entry through the risk gate **and** through the `SendEntry()` wrapper (never call
  `OrderSend` outside it, so stop-always holds structurally);
- include a provenance `// BOOK-REF:` line citing the book section it implements;
- implement `OnDeinit` cleanup.

The two lists (`REQUIRED_INVARIANTS`, `REQUIRED_HANDLERS`) live in `harness/parity.py:22–32` and
are **the contract**. They are duplicated verbatim in `tools/check_mql5.py:21–29`; the brief names
`parity.py` as authoritative, so treat `check_mql5.py`'s copy as a mirror that must be kept in step.

## The parity contract

MetaEditor is absent on this host (`docs/FLEET.md` lines 89–103), so a `.mq5` can never be compiled
or run here. **Parity is the only mechanism available that binds MQL5 source to tested behaviour.**
It does **not** compile anything and makes no claim to (`harness/parity.py:4–7`).

`harness/parity.py` answers three questions per EA:

1. **Static conformance** — does it carry every mandatory `INVARIANT:` marker and a `BOOK-REF:`
   line, and define every required handler? (`check_ea()`)
2. **SendEntry routing** — does every `OrderSend(` sit inside a `SendEntry()` wrapper?
3. **Risk-limit agreement** — does its declared `InpMaxRiskPerTrade` agree with the Python
   reference's `RiskLimits.max_risk_per_trade`? A wider EA cap raises `RiskLimitMismatch`.

Key entry points: `discover_eas(directory)` (walks the directory, excludes `_`-prefixed templates),
`check_ea(path, reference_limits=None)` (returns a list of violations; empty = conforms),
`reference_for(ea_basename)` (maps an EA to its Python module). `tests/test_parity.py` is
parametrized over discovered EAs, so a new `.mq5` is covered automatically.

`tools/check_mql5.py` is the command-line **static** conformance gate:

```bash
python tools/check_mql5.py mql5/
# prints one `ok`/`FAIL` line per EA and a `checked=N failed=M` summary; exit 0 = all conform
```

**This is a static check. It is not a compiler.** Describing it as compiling is the defect it was
written to avoid (`tools/check_mql5.py:5–8`).

## Compiling

The headless compile path was set up in this wave by installing `metaeditor64.exe` under Wine:

```bash
~/knowledge/mt5-install/compile_mql5.sh mql5/Your_EA.mq5
```

What it does (`~/knowledge/mt5-install/compile_mql5.sh`):

- requires `~/knowledge/mt5-install/INSTALLED.env` (written by `install_headless.sh`) and sources
  it for `$MT5_WINE_BIN` / `$MT5_METAEDITOR`;
- converts the file to a Windows path with `winepath -w` (Wine maps `Z:` to the Mac root);
- runs `metaeditor64.exe /compile:<file.mq5> /log:<file.log>`;
- decodes MetaEditor's **UTF-16LE** log with `iconv` and prints it;
- reports whether a `.ex5` was produced and sets the exit code (`0` only when a `.ex5` exists).

**Honest status:** the script is labelled `STATUS: UNTESTED` (`compile_mql5.sh:4`). `docs/FLEET.md`
(dated 2026-10-11) records MetaEditor as **absent** on this host, so at that time no `.mq5` could be
compiled; `docs/WAVE_BRIEF.md` §4 records that the Wine install was added later in the wave to make
this possible. **I did not run the compiler** (out of this document's scope, and the installer may
still be running). A compile failure is a legitimate, reportable outcome — **never fabricate a
passing compile.** Report the exact exit code and the decoded MetaEditor log text you observed.

## Adding an EA

1. Copy `_TEMPLATE.mq5`; keep every `INVARIANT:` marker and the `SendEntry()` wrapper.
2. Add a `// BOOK-REF:` line for the section implemented.
3. Map the basename to its Python reference in `harness/parity.py` `REFERENCE_MAP` (report, do not
   edit, if it is not yours).
4. `python tools/check_mql5.py mql5/` must print `checked=N failed=0`.
5. Compile with `compile_mql5.sh` and record the real exit code and log.
