# CERTIFICATION_FINDINGS — alpha-certification record

**This document applies the alpha-certification contract (skill `alpha-certification`) to every
measured mechanism in this repository. It certifies what passes and retracts what fails. No prose
number appears without a backing evidence JSON in `out/wave_params/`.**

Contract items applied:
1. Every number is a figure in an evidence JSON, produced by a committed harness.
2. Verdicts are POLICY applied at request time from measurements, never stored in the artifact.
3. A measurement is ONE continuous book; `unclosed` must be 0.
4. `tradeable` = mean > cost; `proven_profitable` = mean − 1.645·SE ≥ cost (LOWER_BOUND_Z).
5. A negative result is a result — recorded as a section, earlier claims retracted.
6. The chain certifies any numeric improvement claim, not trading edge only.

---

## 1. Mechanisms tested and verdicts

| # | Mechanism | Evidence record | Mean net bps/RT | SE (bps) | Lower bound −1.645·SE | Cost bps/RT | tradeable? | proven_profitable? | Deflation Φ @180 | CERTIFIED? |
|---|-----------|----------------|-----------------|----------|----------------------|-------------|------------|--------------------|------------------|------------|
| 1 | Session-break opening-range (EURUSD) | `R47_ea_parity.json`, arms.baseline_no_target | 27.488 | 7.464 | 15.210 | 0.178 | YES | YES | 0.7489 | **NO** |
| 2 | Session-break (GBPUSD) | `R47_ea_parity.json` | 12.799 | — | — | 0.178 | YES | — | — | **NO** |
| 3 | Session-break (USDCHF) | `R47_ea_parity.json` | 10.952 | — | — | 0.178 | YES | — | — | **NO** |
| 4 | Compression breakout (difference, T1 defer) | `R58_compression_ambiguity.json` | 3.538 | 0.897 | 2.062 | 0.178 | YES | YES | 0.0255 | **NO** |
| 5 | Weekend gap continuation | `R52_weekend_gap.json` | −5.109 | — | — | 0.178 | NO | NO | — | **NO** |
| 6 | Overnight drift | `R53_overnight_drift.json` | −0.349 | — | — | 0.079 | NO | NO | — | **NO** |

### Notes on the table

- **GBPUSD / USDCHF**: SE not published in the flattened record; the per-instrument t-statistics
  (GBPUSD 1.83, USDCHF 3.72) imply SEs of ~7.0 and ~2.9 respectively, but without the underlying
  per-trade series these cannot be re-derived to 1e-9. Listed for completeness; the family bar is
  the binding constraint regardless.
- **Session-break EURUSD**: The per-trade statistics clear cost comfortably. The binding constraint
  is not cost — it is **deflation**. At the honest trial count of 180 (R17 126 + R42 9 + R43 12 +
  R45 24 + R46 5 + R50 1 + R52 1 + R53 1 + compression 1), Φ = 0.7489 against a 0.97 bar.
- **Compression breakout**: The per-trade difference clears cost. The binding constraint is
  **deflation** — at 180 trials Φ = 0.0255 against a 0.97 bar. Additionally, 73.3% of dollars come
  from XAUUSD + USDJPY; 4 of 7 instruments are indistinguishable from zero (t 0.05–1.00).
- **Weekend gap**: The continuation hypothesis is falsified — continuation is −5.109 bps
  (t −5.69, clustered over 1,619 weekends), 0 of 5 pairs positive. The reversal is the arithmetic
  mirror and is not booked as a separate finding (sign chosen after the fact).
- **Overnight drift**: −0.349 bps net of the measured 0.079 bps/night swap (t −2.18). Null.

---

## 2. Retractions

Any earlier claim that any mechanism in this programme is a certified alpha, profitable edge, or
tradeable strategy **is hereby retracted**. Specifically:

- **R17 family-transfer verdict** (only EURUSD and USDCHF clear both significance and materiality
  at the 126-cell Bonferroni bar 3.542): superseded by deflation at 180 trials (Φ 0.7489 < 0.97).
- **R54 headline** (compressed arm +9.216 bps net, t 21.67): superseded by R58 symmetric treatment
  (+2.263 bps, t 5.22) and R61 deflation (Φ 0.0255 < 0.97).
- Any informal statement that the session-break rule "earns 27.666 bps" without the deflation
  caveat: retracted. The number is real (R47, arms.baseline_no_target) but it is not a certified
  edge.

No earlier claim is deleted from the history — it is superseded in place with `verdict_correction`
fields preserved in the underlying records.

---

## 3. What would change this verdict

### 3.1 Live forward test (the only untested path)

The forward-test rig is built and verified:

- `~/knowledge/mt5-install/forward_start.sh` — headless login via `$MT5_PW` only, shred-trap on
  every exit path, exit 2 when credentials absent, exit 4 if any `terminal64` runs (reports pid,
  never sweeps).
- `tools/forward_collect.py` — parses the EA's tab-separated fill journal, pairs deals by
  `position_id`, computes realised P&L in the unit the position was sized with, refuses on empty
  book, incomplete row, pre-registration date, or < 60 round trips. Verified `REFUSED —
  NO_FORWARD_TRADES` on empty book.
- `out/wave_params/R26_forward_gate.json` — forward evaluator with refusals
  `CONTAMINATED_WINDOW` / `NO_FORWARD_TRADES` / `SAMPLE_BELOW_MINIMUM` (min 60).
- `PREREG_session_break_amendment1.json` — frozen hypothesis, `param_hash_sha256`
  `becb483f…`, preset `4201f3bb…`, EA source `baabca94…9d8049d6` (before-state NOT MEASURED).

**Blocker:** `MT5_LOGIN`, `MT5_PW`, `MT5_SERVER` are all ABSENT on this host. `accounts.dat` is
absent — every tester launch returns `rc=191`. The credentials must be exported in your own
terminal and `forward_start.sh EURUSD H1` run by you.
At ~101 trades/year on the three-instrument book, 60 fills requires ~7 months.

The "MT5 under Wine crashes the Wine server" half of this blocker was wrong and is corrected in
§6: the bundled Wine is an x86_64 Mach-O binary and Rosetta 2 was not installed on the host, so
every x86_64 exec failed with `Bad CPU type in executable`. Rosetta 2 is now installed and the
launch path works up to the login step.

### 3.2 New signal family on new data

No equity instruments, no EURJPY history, no unseen instrument with usable bar history exist on
this host. SP500R is daily-only with 100% OHLC-equal bars (0 trades). A new asset class would
reset the trial count, but none is available here.

### 3.3 A genuinely new hypothesis, tested once

R6 shows n_trials = 1 → Φ = 1.000 (the acceptance statistic cannot fail at a single trial). A
fresh hypothesis faces a far lower bar than anything re-searched. Requires new data or a new
market regime — not re-slicing the same EURUSD/GBPUSD/USDCHF bars.

---

## 4. Evidence provenance

| Record | What it measures | Gate status |
|--------|-----------------|-------------|
| `out/wave_params/R47_ea_parity.json` | Session-break preset vs shipped defaults vs target arm | 39 guard suites pass |
| `out/wave_params/R58_compression_ambiguity.json` | Compression breakout under symmetric defer treatment | Baseline gate 13/13 exact |
| `out/wave_params/R61_compression_diff_deflation.json` | Deflation of the compression difference claim | Φ gate PASS at delta 0.0 |
| `out/wave_params/R52_weekend_gap.json` | Weekend gap continuation (falsified) | Independent recomputation exact |
| `out/wave_params/R53_overnight_drift.json` | Overnight vs intraday leg (null) | Bit-identical across 3 runs |
| `out/wave_params/R51_breadth_deflation.json` | Minimum Sharpe for Φ ≥ 0.97 at n_eff 14.90/26.08 | Reproduced Δ=0.0 |
| `out/wave_params/PREREG_session_break_amendment1.json` | Pre-registered hypothesis, frozen params | EA sha256 matches |

All guard suites pass: `tests/test_python39_compat.py`, `tests/test_claim_audit.py`,
`tests/test_grounding_guard.py` → 39 passed (regression and its doc-side fix in §6.2).

---

## 5. Sign-off

| Item | Status |
|------|--------|
| Any certifiable alpha found | NO |
| Any mechanism passing deflation at 180 trials | NO |
| Any mechanism with proven_profitable after deflation | NO |
| Forward test executed | NO (credentials absent, MT5 cannot launch on host) |
| Negative results recorded | YES (this document) |
| Earlier alpha claims retracted | YES (see §2) |

**Bottom line:** no mechanism in this programme clears the alpha-certification bar at the honest
trial count. The per-trade statistics for session-break and compression are real but do not survive
deflation. The weekend-gap and overnight-drift hypotheses are falsified/null. Any listing or sales
material must state this explicitly — no performance claim, no profitability claim, no "alpha"
claim — consistent with `dist/DIRECT_CHANNEL_OFFER.md` and `dist/MODERATION_PREFLIGHT.md`.

---

## 6. Session closure — host unblocked, the login is the only gate left

Recorded 2026-12-19.

### 6.1 The Wine crash was missing Rosetta 2, not MT5

The bundled Wine is an x86_64 Mach-O binary
(`~/Applications/MetaTrader 5.app/Contents/SharedSupport/wine/bin/wine`); the host is arm64 and
Rosetta 2 was not installed — `arch -x86_64 /usr/bin/true` returned `Bad CPU type in executable`,
so every launch failed before Wine started. This, not an MT5 defect, is the §3.1 "crashes the Wine
server on launch". `softwareupdate --install-rosetta --agree-to-license` installed it (no sudo
needed); `wine --version` → wine-11.1; the prefix runs (`wine cmd /c echo` → `prefix-ok`); and
`terminal64.exe /portable` starts and stays alive with no error in its log. The probe terminal was
closed again, so `forward_start.sh` will not hit its exit-4 guard. `forward_start.sh` with an empty
environment still exits 2, as designed.

**A second missing input, found and fixed the same session:** the EA deployed in the prefix
(`.../MQL5/Experts/Advisors/AAH20/Apex_SessionBreak.ex5`, 17,522 bytes, Oct 17 08:53) predated the
journal amendment — no `JournalFill` / `OnTradeTransaction` in it, so a login alone would have
run an EA that writes no fills and the gate would have stayed `NO_FORWARD_TRADES` forever. The
pinned source (`baabca94…9d8049d6`, unedited) was recompiled (MetaEditor log: `0 errors, 0
warnings, 1509 ms`) and deployed together with the frozen preset
(`4201f3bb…c749e6`, now in `<prefix>/MQL5/Presets/`). Deployed `.ex5` is 22,014 bytes, Dec 19 13:37,
sha256 `62ce4a31…d3d88` — an `.ex5` hash identifies a build, not the source, so the pin remains
the source hash. `forward_start.sh` copies the preset itself, so the earlier missing
`MQL5/Presets/` directory would not have been fatal on its own.

### 6.2 The guard regression, and its fix

`dist/MODERATION_PREFLIGHT.md:37` is a compliance checklist that names banned phrases inside a
quoted example. Both scanners (`harness/claim_audit.py`, and the self-contained guard in
`tests/test_grounding_guard.py`) exempt a prohibited phrase only on a line carrying a prohibition
marker (`never`, `ban…`, `do not`, `not`) or a backticked rule — so a line reading
`No third-party claim (…)` was read as an ASSERTION of the phrase and the guard suites failed 3 of
39. Every other doc line in the tree passes because it says "never" or "May NOT".

The fix is on the artifact the repo's own convention points at — the document, not the guard:
the line now reads `No third-party claim (never "beats Bloomberg", "faster than X", etc.).`
No scanner, exemption or allow-list was widened. Guard suites: 39 passed
(`env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_claim_audit.py
tests/test_grounding_guard.py tests/test_python39_compat.py` → 39 passed, Python 3.9.6).

### 6.3 What remains, and why that is the whole of what remains

| Path | Status |
|------|--------|
| Forward test | BLOCKED — no `MT5_LOGIN` / `MT5_PW` / `MT5_SERVER`, no `accounts.dat`. Host ready: Rosetta installed, amended EA (compiled from the pinned source) and frozen preset deployed. The login is the only missing input. |
| New instrument on this host | EXHAUSTED — the `.hcc` history holds exactly 7 symbols (EURUSD, GBPUSD, USDCHF, USDJPY, GBPJPY, XAUUSD, US500), which is `R58.instruments_measured` with `instruments_not_measured == []`. |
| New hypothesis, tested once | NOT AVAILABLE — a blind pre-registered test needs data the search has not already read, and the whole history here has been read 180 times. |

**Closure determination (2026-12-19):** no further measurement is available on this dataset on this
host without a demo-account login. Nothing above changes: §1 verdicts stand (no certifiable alpha),
§2 retractions stand, the forward test remains NOT MEASURED.

### 6.4 The verification bar, on the canonical interpreter

`env -u PYTHONPATH /usr/bin/python3 -m pytest` (Python 3.9.6, numpy 2.0.2) → **3484 passed,
11 skipped, 1 xfailed**, exit 0, 14m42s. Every test the `.venv` (Python 3.12, numpy 2.5.5) fails
passes here: the six `test_f1_fade_extreme` cases (a `utcfromtimestamp` DeprecationWarning the venv
promotes to an error), `test_tools_standalone` (`matplotlib` absent from the venv), and
`test_premia_breadth::test_the_full_universe_reading_reproduces_the_recorded_one_exactly`
(`reproduced_exactly` True on 3.9.6 — the reproduction holds; no record was rewritten, `M1.json`
mtime unchanged at Oct 20). The venv failures are environment artifacts, not tree defects; the
canonical command is the bar.
