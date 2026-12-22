#!/usr/bin/env python3
"""WAVE_PARAMS / R64 -- EA PREFLIGHT: refuse to certify a deployment that would run the loser.

THE DEFECT THIS CLOSES
R47 measured a launch-blocking fact and nothing in the shipped tree acts on it. `Apex_SessionBreak.mq5`
compiles with defaults that differ from the pre-registered frozen vector on 5 of its 6 frozen inputs:

    InpOpenHour 8 vs 6 | InpSessionHours 8 vs 16 | InpAtrMult 1.5 vs 15 | InpHoldBars 6 vs 480 |
    InpMirroredTarget true vs false

The sixth (InpRangeBars 3) already agrees, which is exactly what makes the mistake easy: attaching
the EA to a chart looks correct. What it actually trades -- measured on the identical history -- is
5,940 trades at 0.385 net bps with t 1.77, against the researched rule's 561 trades at 27.666 gross
bps with t 3.71. Loading `mql5/Apex_SessionBreak_WAVE_PARAMS.set` into the Inputs tab reproduces the
researched rule exactly. Nothing shipped prevented a deployment that skips that step.

WHAT THIS TOOL IS, AND WHAT IT IS NOT
This is an EXTERNAL preflight. It reads three artifacts (the EA source, the preset, the two records)
and refuses to certify unless the artifacts on disk are the artifacts the pre-registration froze. It
does not attach anything to anything -- it cannot see MT5 -- so its verdict is a statement about the
FILES, not about the terminal's state. Paired with `mql5/INSTALL_Apex_SessionBreak.md` it is the
control that makes "the preset is mandatory" checkable instead of advisory.

It is deliberately NOT an in-EA guard. A guard that runs on OnInit -- reading `MQLInfoInteger
(MQL_TESTER)`, comparing the six inputs to a compiled-in constant and returning INIT_PARAMETERS_
INCORRECT on mismatch -- is the better long-term fix, because it fails at the moment of the mistake
and cannot be bypassed by a human in a hurry. It is not what this record does: `PREREG_session_break_
amendment1.json` pins `ea_source_sha256_after = baabca949...` and editing the EA source to add a guard
would invalidate the pre-registration that makes the forward test worth one trial. The guard therefore
needs its own documented amendment, and until that amendment exists this external preflight is the
strongest control available without touching the pinned source.

WHAT IT CHECKS (all parsed, nothing hardcoded except the three published digests)
  C1  the preset's sha256 is 4201f3bb... (PREREG amendment 1 `preset_sha256`) -- checked FIRST, before
      any comparison is trusted: a .set that is not the frozen .set makes every row below meaningless.
  C2  the EA source's sha256 is baabca949... (PREREG amendment 1 `ea_source_sha256_after`). The
      defaults this tool compares against are a property of THAT source; a different source is a
      different premise.
  C3  every `input` declaration in the source (name, type, default, line, comment) is parsed, and the
      .set is parsed into name -> value with its own line numbers.
  C4  each input is reported as MATCH / DIFFERS / ABSENT_FROM_PRESET against the frozen vector (for
      the six frozen inputs) or against the EA default (for the rest). Also reported per row: whether
      the EA DEFAULT equals the frozen value, which is the R47 defect made visible one row at a time.
  C5  the pre-registration hashes to its own recorded `param_hash_sha256` -- recomputed with
      `tools.preregister.param_hash`, the same function that wrote it, never re-implemented here.

REFUSALS (non-zero exit; the record is still written when --write is given, marked NOT_DEPLOYABLE)
  2  the preset's sha256 is not the pre-registered one.
  4  a frozen input is ABSENT_FROM_PRESET. A missing key does not fail loudly -- MT5 keeps the compiled
     default, and for five of these six the compiled default IS the loser. This is the mandated
     refusal: absence is the silent failure mode, so it is the one that must be fatal.
  5  a frozen input is present but DIFFERS from the frozen vector. The same hazard as 4 by a different
     route (the EA receives a value the pre-registration never approved), so it is fatal too.
  3  the EA source's sha256 is not the pre-registered one.
  8  catch-all: a reported check the verdict rests on did not hold (PREREG self-hash, a preset key the
     EA does not declare, or a cross-record disagreement with R47). Reported rather than assumed.

  0  DEPLOYABLE. 1  an artifact is missing or unreadable, so nothing was measured.

A NOTE ON THE NON-FROZEN ABSENCES. InpForwardJournal and InpJournalFile are absent from the preset and
are NOT refusals: they are forward instrumentation with no research analog (R47 marks them NO ANALOG),
and their defaults are what the pre-registration intends. Only the six frozen inputs can make the
preflight refuse, because only those six have a researched value to violate.

Usage:
    env -u PYTHONPATH /usr/bin/python3 tools/ea_preflight.py            # check, print, no write
    env -u PYTHONPATH /usr/bin/python3 tools/ea_preflight.py --write    # also write R64 record
    env -u PYTHONPATH /usr/bin/python3 tools/ea_preflight.py --quiet    # exit code only (CI)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from typing import Any, Dict, List, Optional, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for _p in (os.path.join(_ROOT, "src"), _ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from tools.preregister import param_hash          # noqa: E402  (same digester that wrote PREREG)

EA = os.path.join(_ROOT, "mql5", "Apex_SessionBreak.mq5")
PRESET = os.path.join(_ROOT, "mql5", "Apex_SessionBreak_WAVE_PARAMS.set")
OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
PREREG = os.path.join(OUT_DIR, "PREREG_session_break.json")
AMENDMENT1 = os.path.join(OUT_DIR, "PREREG_session_break_amendment1.json")
R47 = os.path.join(OUT_DIR, "R47_ea_parity.json")
OUT = os.path.join(OUT_DIR, "R64_ea_preflight.json")

#: The two published digests. Each is quoted by a record in this repo, and each is checked against
#: that record at run time (C1/C2/C5) -- they are not typed in from memory.
PRESET_SHA256 = "4201f3bbff623e972ad3ace2dbb8b93484efe008001b77d10d4b3d6408c749e6"
EA_SHA256 = "baabca949a5f4b73b0d82b6337cc1a0ae2b22bd8c59c59150f22153c9d8049d6"

EXIT_OK = 0
EXIT_NOT_MEASURED = 1
EXIT_PRESET_SHA = 2
EXIT_EA_SHA = 3
EXIT_FROZEN_ABSENT = 4
EXIT_FROZEN_DIFFERS = 5
EXIT_CHECK_FAILED = 8

#: R47's snake_case view of the same six values, used only to prove the two records agree.
_FROZEN_SNAKE = {
    "InpOpenHour": "open_hour",
    "InpSessionHours": "session_hours",
    "InpRangeBars": "range_bars",
    "InpAtrMult": "atr_mult",
    "InpHoldBars": "hold_bars",
    "InpMirroredTarget": "mirrored_target",
}

INPUT_RE = re.compile(
    r"^[ \t]*input[ \t]+([A-Za-z_]\w*)[ \t]+([A-Za-z_]\w*)[ \t]*=[ \t]*([^;]+);"
    r"[ \t]*(?://[ \t]*(.*))?$",
    re.MULTILINE)


# ---------------------------------------------------------------------------------------------
# parsing
# ---------------------------------------------------------------------------------------------

def sha256_bytes(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def coerce(typ: str, raw: str) -> Any:
    """Turn a textual setting into the value MQL5 will hold for a declared input of `typ`.

    MT5 writes `true`/`false` for bools and quotes strings; `.set` files may append an optimiser
    tuple after `||`, which the caller strips before it gets here. A value that cannot be coerced
    raises ValueError and is reported as unparseable rather than silently skipped.
    """
    text = raw.strip()
    if len(text) >= 2 and text[0] == '"' and text[-1] == '"':
        text = text[1:-1]
    if typ == "bool":
        low = text.lower()
        if low in ("true", "1"):
            return True
        if low in ("false", "0"):
            return False
        raise ValueError("not a bool: %r" % raw)
    if typ in ("double", "float"):
        return float(text)
    if typ == "string":
        return text
    return int(float(text))          # int / uint / long / ulong / short / char


def _literal(typ: str, raw: str) -> Any:
    """A default as written in the source. Never invoked on a value it cannot read."""
    try:
        return coerce(typ, raw)
    except ValueError:
        return None


def parse_ea_inputs(src: str) -> List[Dict[str, Any]]:
    """Every `input <type> <name> = <default>;` in declaration order, with line and comment."""
    rows: List[Dict[str, Any]] = []
    for m in INPUT_RE.finditer(src):
        typ, name, raw = m.group(1), m.group(2), m.group(3).strip()
        rows.append({
            "input": name,
            "type": typ,
            "ea_default": _literal(typ, raw),
            "ea_default_repr": raw,
            "ea_source_line": src.count("\n", 0, m.start()) + 1,
            "ea_comment": (m.group(4) or "").strip(),
        })
    return rows


def parse_preset(text: str) -> Tuple[Dict[str, Dict[str, Any]], List[Dict[str, Any]]]:
    """Parse an MT5 `.set` into name -> {raw, line}, plus any line that was not a `name=value` pair.

    MT5 `.set` semantics that matter here: a line whose first non-space character is `;` is a
    comment; a value may be followed by `||start||step||stop||Y` optimiser metadata, of which only the
    first field is the value; and an unknown name is silently IGNORED by the terminal -- which is why
    a key the EA does not declare is reported rather than dropped (C8 in the docstring above).
    """
    values: Dict[str, Dict[str, Any]] = {}
    unparsed: List[Dict[str, Any]] = []
    for i, raw_line in enumerate(text.splitlines(), 1):
        line = raw_line.strip()
        if not line or line.startswith(";"):
            continue
        if "=" not in line:
            unparsed.append({"line": i, "text": raw_line.rstrip()})
            continue
        name, _, rest = line.partition("=")
        name = name.strip()
        value = rest.split("||")[0].strip()
        if not name:
            unparsed.append({"line": i, "text": raw_line.rstrip()})
            continue
        values[name] = {"raw": value, "line": i}
    return values, unparsed


def _read_bytes(path: str) -> Optional[bytes]:
    try:
        with open(path, "rb") as fh:
            return fh.read()
    except OSError:
        return None


def _load_json(path: str) -> Optional[Dict[str, Any]]:
    blob = _read_bytes(path)
    if blob is None:
        return None
    try:
        return json.loads(blob.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None


def _fmt(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return repr(value)
    if value is None:
        return "-"
    return str(value)


# ---------------------------------------------------------------------------------------------
# the comparison
# ---------------------------------------------------------------------------------------------

def build_table(inputs: List[Dict[str, Any]], preset: Dict[str, Dict[str, Any]],
                frozen: Dict[str, Any]) -> List[Dict[str, Any]]:
    """One row per EA input. `status` is the required vocabulary; every basis is stated per row."""
    rows: List[Dict[str, Any]] = []
    for decl in inputs:
        name = decl["input"]
        typ = decl["type"]
        is_frozen = name in frozen
        hit = preset.get(name)
        row: Dict[str, Any] = {
            "input": name,
            "type": typ,
            "frozen": is_frozen,
            "ea_default": decl["ea_default"],
            "ea_default_repr": decl["ea_default_repr"],
            "ea_source_line": decl["ea_source_line"],
            "ea_comment": decl["ea_comment"],
            "preset_raw": None,
            "preset_value": None,
            "preset_line": None,
            "frozen_value": frozen.get(name),
            "unparseable": None,
        }

        if hit is None:
            row["status"] = "ABSENT_FROM_PRESET"
            row["status_basis"] = ("frozen vector" if is_frozen
                                   else "EA default (this input is not in the frozen vector)")
            row["ea_default_vs_frozen_vector"] = ("DIFFERS" if is_frozen
                                                  and decl["ea_default"] != frozen[name]
                                                  else "MATCH" if is_frozen
                                                  else "NOT_IN_FROZEN_VECTOR")
            row["consequence"] = (
                "FATAL: a frozen input is missing from the preset, so MT5 keeps the compiled "
                "default %r -- the loser value" % (decl["ea_default"],)
                if is_frozen else
                "not frozen, not in the preset: the EA default stands and that is what the "
                "pre-registration intends for this input")
            rows.append(row)
            continue

        row["preset_raw"] = hit["raw"]
        row["preset_line"] = hit["line"]
        try:
            value = coerce(typ, hit["raw"])
        except ValueError:
            value = None
            row["unparseable"] = hit["raw"]
        row["preset_value"] = value

        if is_frozen:
            same = (value == frozen[name]) and row["unparseable"] is None
            row["status"] = "MATCH" if same else "DIFFERS"
            row["status_basis"] = "frozen vector"
        else:
            same = (value == decl["ea_default"]) and row["unparseable"] is None
            row["status"] = "MATCH" if same else "DIFFERS"
            row["status_basis"] = "EA default (this input is not in the frozen vector)"

        if is_frozen:
            row["ea_default_vs_frozen_vector"] = ("MATCH" if decl["ea_default"] == frozen[name]
                                                  else "DIFFERS")
        else:
            row["ea_default_vs_frozen_vector"] = "NOT_IN_FROZEN_VECTOR"

        if is_frozen and decl["ea_default"] != frozen[name]:
            row["consequence"] = ("the shipped default %r is the loser; the preset supplies %r"
                                  % (decl["ea_default"], frozen[name]))
        elif is_frozen:
            row["consequence"] = "the shipped default already equals the frozen value"
        else:
            row["consequence"] = ""
        rows.append(row)
    return rows


def _deployment_instruction(loser: Dict[str, Any], winner: Dict[str, Any]) -> str:
    """The one sentence a human needs, with its numbers pulled from R47 rather than retyped."""
    return (
        "Load mql5/Apex_SessionBreak_WAVE_PARAMS.set BEFORE the EA is attached. "
        "Strategy Tester: Inputs tab -> Load -> select the .set -> confirm the six frozen inputs read "
        "InpOpenHour 6 / InpSessionHours 16 / InpRangeBars 3 / InpAtrMult 15.0 / InpHoldBars 480 / "
        "InpMirroredTarget false -> THEN attach Apex_SessionBreak. Do not attach first and correct the "
        "inputs afterwards: every OnTick before the correction runs the shipped defaults. "
        "Live/demo chart: drag Apex_SessionBreak onto the chart, press Load in the Inputs tab, select "
        "the same .set, then OK. "
        "IF THE .SET IS NOT LOADED the EA runs its compiled defaults (InpOpenHour 8 / InpSessionHours "
        "8 / InpRangeBars 3 / InpAtrMult 1.5 / InpHoldBars 6 / InpMirroredTarget true) and trades the "
        "MEASURED LOSER: {trades} trades, {net:.3f} net bps, t {t:.2f} "
        "(out/wave_params/R47_ea_parity.json -> shipped_default_vector.mirrored_target). "
        "With the preset loaded it reproduces the researched rule: {w_trades} trades, {w_gross:.4f} "
        "gross bps, t {w_t:.2f} (R47_ea_parity.json -> arms.baseline_no_target)."
    ).format(trades=format(int(loser["trades"]), ","), net=float(loser["net_bps"]),
             t=float(loser["t_stat"]), w_trades=int(winner["trades"]),
             w_gross=float(winner["gross_bps"]), w_t=float(winner["t_stat"]))


# ---------------------------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------------------------

def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        description="R64 EA preflight: refuse to certify Apex_SessionBreak unless the frozen "
                    "preset is loaded. External check over EA source + .set + records; touches no "
                    "MT5 and writes nothing except out/wave_params/R64_ea_preflight.json (--write).")
    ap.add_argument("--write", action="store_true", help="write the R64 record")
    ap.add_argument("--quiet", action="store_true", help="print nothing except the verdict line")
    args = ap.parse_args(argv)

    ea_blob = _read_bytes(EA)
    preset_blob = _read_bytes(PRESET)
    prereg = _load_json(PREREG)
    amend = _load_json(AMENDMENT1)
    r47 = _load_json(R47)
    missing = [p for p, x in ((EA, ea_blob), (PRESET, preset_blob), (PREREG, prereg),
                              (AMENDMENT1, amend), (R47, r47)) if x is None]
    if missing:
        print("NOT MEASURED: missing or unreadable artifact(s): %s" % ", ".join(missing))
        return EXIT_NOT_MEASURED

    ea_src = ea_blob.decode("utf-8", "replace")        # type: ignore[union-attr]
    preset_text = preset_blob.decode("utf-8", "replace")  # type: ignore[union-attr]

    # ---- C1: the preset's bytes, checked before anything else is believed -------------------
    preset_sha = sha256_bytes(preset_blob)             # type: ignore[arg-type]
    expected_preset_sha = amend.get("preset_sha256")   # type: ignore[union-attr]
    preset_sha_ok = (preset_sha == PRESET_SHA256 == expected_preset_sha)

    # ---- C2: the EA source's bytes ---------------------------------------------------------
    ea_sha = sha256_bytes(ea_blob)                     # type: ignore[arg-type]
    expected_ea_sha = amend.get("ea_source_sha256_after")  # type: ignore[union-attr]
    ea_sha_ok = (ea_sha == EA_SHA256 == expected_ea_sha)

    # ---- C3: parse both sides ---------------------------------------------------------------
    inputs = parse_ea_inputs(ea_src)
    preset_values, unparsed = parse_preset(preset_text)
    frozen = dict(prereg.get("frozen_params") or {})   # type: ignore[union-attr]
    if not inputs or not preset_values or not frozen:
        print("NOT MEASURED: parsed %d EA inputs, %d preset keys, %d frozen inputs"
              % (len(inputs), len(preset_values), len(frozen)))
        return EXIT_NOT_MEASURED

    table = build_table(inputs, preset_values, frozen)

    row_by_name = {r["input"]: r for r in table}
    declared = set(row_by_name)
    frozen_absent = sorted(n for n in frozen if n not in preset_values)
    frozen_differing = sorted(n for n in frozen
                              if n in preset_values
                              and row_by_name.get(n, {}).get("status") != "MATCH")
    unknown_in_preset = sorted(n for n in preset_values if n not in declared)
    defaults_differing = sorted(n for n in frozen
                                if row_by_name.get(n, {}).get("ea_default_vs_frozen_vector")
                                == "DIFFERS")

    # ---- C4/C5: the checks that do not by themselves refuse ---------------------------------
    recorded_hash = prereg.get("param_hash_sha256")     # type: ignore[union-attr]
    recomputed_hash = param_hash(frozen)
    hash_ok = (recorded_hash == recomputed_hash)

    r47_frozen = ((r47 or {}).get("entry_set") or {}).get("frozen_vector") or {}
    frozen_snake = {_FROZEN_SNAKE[k]: frozen[k] for k in frozen if k in _FROZEN_SNAKE}
    r47_frozen_ok = bool(r47_frozen) and all(
        r47_frozen.get(k) == v for k, v in frozen_snake.items())

    r47_defaults = {r["input"]: r.get("shipped_default")
                    for r in (r47 or {}).get("input_parity_table") or []}
    r47_defaults_ok = bool(r47_defaults) and all(
        r47_defaults.get(r["input"]) == r["ea_default"] for r in table
        if r["input"] in r47_defaults and r["ea_default"] is not None)

    reported = [
        {"check": "prereg_self_hash", "ok": hash_ok,
         "recorded": recorded_hash, "recomputed": recomputed_hash,
         "why": ("tools.preregister.param_hash over PREREG frozen_params must equal PREREG "
                 "param_hash_sha256; if it does not, the frozen vector is not the frozen vector")},
        {"check": "r47_frozen_vector_agrees_with_prereg", "ok": r47_frozen_ok,
         "r47": r47_frozen, "prereg": frozen_snake,
         "why": "the two records must describe the same six values, or one of them is stale"},
        {"check": "r47_shipped_defaults_agree_with_source", "ok": r47_defaults_ok,
         "why": ("R47's input_parity_table quotes each EA default; a disagreement means the defect "
                 "table quoted in the records no longer describes this source")},
        {"check": "every_preset_key_is_declared_by_the_ea", "ok": not unknown_in_preset,
         "unknown_in_preset": unknown_in_preset,
         "why": ("MT5 ignores a .set key the EA does not declare, so a typo'd name silently sets "
                 "nothing -- the intended value never reaches the input")},
        {"check": "every_preset_line_parsed", "ok": not unparsed, "unparsed": unparsed,
         "why": "a line that is not `name=value` is a value that will not be applied"},
    ]
    reported_ok = all(c["ok"] for c in reported)

    refusals = [
        {"code": EXIT_PRESET_SHA, "condition": "preset sha256 != the pre-registered sha256",
         "fired": not preset_sha_ok,
         "detail": "actual %s / expected %s" % (preset_sha, PRESET_SHA256)},
        {"code": EXIT_EA_SHA, "condition": "EA source sha256 != PREREG amendment 1 ea_source_sha256_after",
         "fired": not ea_sha_ok,
         "detail": "actual %s / expected %s" % (ea_sha, EA_SHA256)},
        {"code": EXIT_FROZEN_ABSENT, "condition": "a frozen input is ABSENT_FROM_PRESET",
         "fired": bool(frozen_absent), "detail": ", ".join(frozen_absent) or "none"},
        {"code": EXIT_FROZEN_DIFFERS, "condition": "a frozen input DIFFERS from the frozen vector",
         "fired": bool(frozen_differing), "detail": ", ".join(frozen_differing) or "none"},
        {"code": EXIT_CHECK_FAILED, "condition": "a reported check did not hold",
         "fired": not reported_ok,
         "detail": ", ".join(c["check"] for c in reported if not c["ok"]) or "none"},
    ]
    exit_code = EXIT_OK
    for ref in refusals:
        if ref["fired"]:
            exit_code = ref["code"]
            break
    deployable = exit_code == EXIT_OK

    loser = dict(((r47 or {}).get("shipped_default_vector") or {}).get("mirrored_target") or {})
    winner = dict(((r47 or {}).get("arms") or {}).get("baseline_no_target") or {})
    if not loser or not winner:
        print("NOT MEASURED: R47 is missing shipped_default_vector.mirrored_target or "
              "arms.baseline_no_target; the consequence text cannot be grounded")
        return EXIT_NOT_MEASURED
    instruction = _deployment_instruction(loser, winner)

    frozen_default_vector = {n: row_by_name[n]["ea_default"] for n in frozen if n in row_by_name}
    frozen_differing_display = ", ".join("%s %s (default) vs %s (frozen)"
                                         % (n, _fmt(row_by_name[n]["ea_default"]),
                                            _fmt(frozen[n])) for n in defaults_differing)

    if deployable:
        verdict = (
            "DEPLOYABLE -- the preset is byte-identical to the pre-registered preset (sha256 %s), it "
            "carries all %d frozen inputs at their frozen values, and the EA source is the source the "
            "pre-registration pins (sha256 %s). The EA's own defaults still differ from the frozen "
            "vector on %d of those %d inputs (%s), so the certification is conditional on the .set "
            "being loaded BEFORE the EA is attached: without it this exact tree trades the measured "
            "loser, %s trades at %.3f net bps with t %.2f. The condition cannot be enforced from "
            "inside the EA while the pinned source is untouched, so it is enforced here and in "
            "mql5/INSTALL_Apex_SessionBreak.md."
            % (preset_sha, len(frozen), ea_sha, len(defaults_differing), len(frozen),
               frozen_differing_display or "none",
               format(int(loser["trades"]), ","), float(loser["net_bps"]), float(loser["t_stat"])))
    else:
        fired = [r for r in refusals if r["fired"]]
        verdict = (
            "NOT_DEPLOYABLE -- %s. Refused with exit %d (see exit_conditions). Nothing about the "
            "deployment is certified: with %d of %d frozen inputs absent from the preset and %d "
            "differing from it, the EA would run values the pre-registration never approved, and the "
            "shipped defaults are the measured loser (%s trades, %.3f net bps, t %.2f)."
            % ("; ".join("%s: %s" % (r["condition"], r["detail"]) for r in fired), exit_code,
               len(frozen_absent), len(frozen), len(frozen_differing),
               format(int(loser["trades"]), ","), float(loser["net_bps"]), float(loser["t_stat"])))

    record: Dict[str, Any] = {
        "unit": "R64",
        "wave": "WAVE_PARAMS",
        "purpose": ("external deployment preflight for mql5/Apex_SessionBreak.mq5: certify a "
                    "deployment ONLY when the frozen preset is on disk, unmodified, and complete"),
        "verdict": "DEPLOYABLE" if deployable else "NOT_DEPLOYABLE",
        "verdict_text": verdict,
        "verdict_reason": ("preset is the pre-registered preset and carries every frozen input at "
                           "its frozen value" if deployable
                           else "a refusal fired; see refusals"),
        "exit_code": exit_code,
        "exit_conditions": [
            {"code": EXIT_OK, "meaning": "DEPLOYABLE"},
            {"code": EXIT_NOT_MEASURED,
             "meaning": "an artifact is missing/unreadable/empty after parsing; nothing measured"},
            {"code": EXIT_PRESET_SHA,
             "meaning": "REFUSED: the preset's sha256 is not the pre-registered sha256"},
            {"code": EXIT_EA_SHA,
             "meaning": "REFUSED: the EA source's sha256 is not PREREG amendment 1's "
                        "ea_source_sha256_after"},
            {"code": EXIT_FROZEN_ABSENT,
             "meaning": "REFUSED: a frozen input is ABSENT_FROM_PRESET -- MT5 would keep the "
                        "compiled default, which for five of the six IS the loser"},
            {"code": EXIT_FROZEN_DIFFERS,
             "meaning": "REFUSED: a frozen input is present but DIFFERS from the frozen vector"},
            {"code": EXIT_CHECK_FAILED,
             "meaning": "REFUSED: a reported check the verdict rests on did not hold"},
        ],
        "refusals": refusals,
        "checks": {
            "preset_sha256": {"path": "mql5/Apex_SessionBreak_WAVE_PARAMS.set",
                              "actual": preset_sha, "expected": PRESET_SHA256,
                              "expected_source": "PREREG_session_break_amendment1.json preset_sha256",
                              "quoted_by_record": expected_preset_sha, "ok": preset_sha_ok},
            "ea_source_sha256": {"path": "mql5/Apex_SessionBreak.mq5", "actual": ea_sha,
                                 "expected": EA_SHA256,
                                 "expected_source": ("PREREG_session_break_amendment1.json "
                                                     "ea_source_sha256_after"),
                                 "quoted_by_record": expected_ea_sha, "ok": ea_sha_ok},
            "parsed": {"ea_inputs": len(inputs), "preset_keys": len(preset_values),
                       "frozen_inputs": len(frozen)},
        },
        "reported_checks": reported,
        "reported_checks_all_ok": reported_ok,
        "frozen_vector": frozen,
        "frozen_vector_source": "out/wave_params/PREREG_session_break.json frozen_params",
        "param_hash_sha256": recorded_hash,
        "ea_default_vector": frozen_default_vector,
        "frozen_inputs_absent_from_preset": frozen_absent,
        "frozen_inputs_differing_from_preset": frozen_differing,
        "frozen_inputs_where_the_ea_default_differs": defaults_differing,
        "frozen_inputs_matching_both": sorted(n for n in frozen if n in row_by_name
                                              and n not in defaults_differing),
        "counts": {"inputs_declared": len(inputs), "frozen": len(frozen),
                   "absent_from_preset": len(frozen_absent),
                   "differing_from_frozen": len(frozen_differing),
                   "ea_default_differs_from_frozen": len(defaults_differing),
                   "inputs_where_preset_matches_ea_default": sum(
                       1 for r in table if r["status"] == "MATCH" and not r["frozen"]),
                   "inputs_absent_from_preset_total": sum(
                       1 for r in table if r["status"] == "ABSENT_FROM_PRESET")},
        "per_input_table": table,
        "deployment_instruction": instruction,
        "measured_consequence_of_not_loading_the_preset": {
            "source": "out/wave_params/R47_ea_parity.json -> shipped_default_vector.mirrored_target",
            "vector": ((r47 or {}).get("shipped_default_vector") or {}).get("vector"),
            "trades": loser.get("trades"),
            "gross_bps": loser.get("gross_bps"),
            "net_bps": loser.get("net_bps"),
            "t_stat": loser.get("t_stat"),
            "t_stat_net": loser.get("t_stat_net"),
            "note": ("measured on the identical history the research used; t_stat is the GROSS "
                     "statistic -- t_stat_net is reported alongside it rather than conflated"),
        },
        "measured_consequence_of_loading_the_preset": {
            "source": "out/wave_params/R47_ea_parity.json -> arms.baseline_no_target",
            "trades": winner.get("trades"),
            "gross_bps": winner.get("gross_bps"),
            "net_bps": winner.get("net_bps"),
            "t_stat": winner.get("t_stat"),
            "t_stat_net": winner.get("t_stat_net"),
            "note": "the researched R17 rule; G1 of R47 reproduced it and every record describes it",
        },
        "why_this_is_external_not_in_ea": (
            "PREREG_session_break_amendment1.json pins ea_source_sha256_after = %s, so adding an "
            "OnInit guard to the EA would invalidate the pre-registration that makes the forward "
            "test worth one trial. The guard is the better long-term fix and needs its own "
            "documented amendment; until it exists this external preflight plus "
            "mql5/INSTALL_Apex_SessionBreak.md are the control." % EA_SHA256),
        "limits": [
            "This tool certifies FILES, not a running terminal: it cannot observe whether the .set "
            "was actually loaded, and a deployment that skips the step still passes this preflight.",
            "It reads the EA source and never modifies it, and it never runs MT5.",
            "Every measured number quoted here is copied from out/wave_params/R47_ea_parity.json; "
            "no new measurement is produced.",
        ],
        "not_measured_rule": "null where a quantity cannot be computed; never 0",
    }

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)
            fh.write("\n")

    # ---- console ---------------------------------------------------------------------------
    if not args.quiet:
        print("EA PREFLIGHT -- R64  (external; the EA source is NOT modified)")
        print()
        print("preset  mql5/Apex_SessionBreak_WAVE_PARAMS.set")
        print("        sha256 %s" % preset_sha)
        print("        expected %s  %s" % (PRESET_SHA256, "OK" if preset_sha_ok else "MISMATCH"))
        print("EA      mql5/Apex_SessionBreak.mq5")
        print("        sha256 %s" % ea_sha)
        print("        expected %s  %s" % (EA_SHA256, "OK" if ea_sha_ok else "MISMATCH"))
        print("frozen  param_hash %s  %s" % (recorded_hash, "OK" if hash_ok else "MISMATCH"))
        print()
        print("%-22s %-7s %-4s %-24s %-13s %-12s %s"
              % ("input", "type", "frz", "EA default", "preset", "frozen", "status"))
        print("-" * 104)
        for r in table:
            print("%-22s %-7s %-4s %-24s %-13s %-12s %s"
                  % (r["input"], r["type"], "yes" if r["frozen"] else "-",
                     _fmt(r["ea_default"]), _fmt(r["preset_value"]),
                     _fmt(r["frozen_value"]), r["status"]))
        print()
        print("%d inputs declared, %d frozen, %d absent from the preset, %d differing from the "
              "frozen vector." % (len(inputs), len(frozen), len(frozen_absent),
                                  len(frozen_differing)))
        print("%d of %d frozen inputs have an EA default that is NOT the frozen value: %s"
              % (len(defaults_differing), len(frozen), frozen_differing_display or "none"))
        if unknown_in_preset:
            print("UNKNOWN PRESET KEYS (the EA does not declare them): %s"
                  % ", ".join(unknown_in_preset))
        for ref in refusals:
            if ref["fired"]:
                print("REFUSAL %d: %s -- %s" % (ref["code"], ref["condition"], ref["detail"]))
        print()
        print("DEPLOYMENT INSTRUCTION")
        print("  " + instruction)
        print()
        print("verdict: %s   (exit %d)" % (record["verdict"], exit_code))
        if args.write:
            print("wrote %s" % OUT)
    else:
        print("%s exit %d" % (record["verdict"], exit_code))

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
