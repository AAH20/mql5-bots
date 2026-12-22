#!/usr/bin/env python3
"""
Static conformance checker for fleet .mq5 sources.

WHAT IT IS: a STATIC conformance checker. It verifies that each EA carries the fleet's
mandatory invariants and none of its forbidden patterns. It does NOT compile MQL5 — for that,
run ~/knowledge/mt5-install/compile_mql5.sh, which drives the real MetaEditor installed under
Wine. Compilation and static conformance are two separate gates; this file is only the second.

Exit codes: 0 = all files conform; 1 = at least one violation; 2 = the path does not exist.

Usage: python tools/check_mql5.py mql5/            # a directory
       python tools/check_mql5.py mql5/Some.mq5    # a single file
"""
from __future__ import annotations

import os
import re
import sys
from typing import Dict, List, Tuple

REQUIRED_INVARIANTS = [
    "risk-limits-inputs",
    "no-martingale",
    "risk-gate",
    "stop-always",
    "no-fabricated-metrics",
    "deinit-cleanup",
    "provenance",
]

# forbidden: (pattern, why, scan_blanked). `scan_blanked=True` matches the comment/string
# -stripped source (offsets preserved), so the rule targets CODE while an EA's own comment may
# still name the trap it guards against. Per-rule on purpose: the "hardcoded performance
# constant" rule below REQUIRES a trailing `//` comment to match, so blanking globally would
# silently disable it.
FORBIDDEN: List[Tuple[str, str, bool]] = [
    (r"\b(?:martingale|doubl(?:e|ing)\s+the\s+lot|averag(?:e|ing)\s+down|recovery\s+lot)",
     "martingale/averaging-down is banned by the fleet risk policy", False),
    (r"OrderSend\s*\([^)]*\)\s*;\s*(?!.*sl)", "entry without an explicit stop", False),
    (r"req\.sl\s*=\s*0(?:\.0*)?\s*;", "stop loss set to zero", False),
    (r"(?:latency|sharpe|win\s*rate|accuracy|return)\s*=\s*\d+\.\d+\s*;\s*//.*(?:measured|actual|achieved)",
     "hardcoded performance constant presented as measured", False),
    (r"(?:i|j)\s*<\s*(?:InpMaxPositions|max_positions).*\bwhile\b.*OrderSend",
     "unbounded position loop", False),
    # An MQL4-only call compiles to nothing in MQL5: MetaEditor fails with
    # "error 256: undeclared identifier". This gate was blind to it, so Apex_SessionBreak.mq5
    # shipped calling TimeHour() and passed HERE, then failed the real compile. A static MQL5
    # gate that cannot see an MQL4-only call reads as coverage while the artifact does not build.
    (r"\b(?:TimeHour|TimeMinute|TimeSeconds|TimeDay|TimeDayOfWeek|TimeDayOfYear|TimeMonth|TimeYear)\s*\(",
     "MQL4-only datetime function: MQL5 has no TimeHour()/TimeDay()/... -- decode with "
     "MqlDateTime + TimeToStruct", True),
]


def _blank_noncode(src: str) -> str:
    """Comments and string/char literals replaced by spaces; offsets and newlines preserved.

    A source-scan rule that cannot ignore comments bans the MENTION of a construct as well as
    its use, so an EA's explanatory comment becomes a violation and the next author deletes the
    explanation instead of the bug. Blanking targets CODE; offsets are kept so a reported line
    number still maps to the file.
    """
    out = list(src)
    i, n = 0, len(src)
    while i < n:
        c = src[i]
        if c == "/" and i + 1 < n and src[i + 1] == "/":
            while i < n and src[i] != "\n":
                out[i] = " "
                i += 1
        elif c == "/" and i + 1 < n and src[i + 1] == "*":
            out[i] = out[i + 1] = " "
            i += 2
            while i < n and not (src[i] == "*" and i + 1 < n and src[i + 1] == "/"):
                if src[i] != "\n":
                    out[i] = " "
                i += 1
            if i < n:
                out[i] = " "
                if i + 1 < n:
                    out[i + 1] = " "
                i += 2
        elif c == '"' or c == "'":
            quote = c
            out[i] = " "
            i += 1
            while i < n and src[i] != quote:
                if src[i] == "\\" and i + 1 < n:
                    out[i] = out[i + 1] = " "
                    i += 2
                    continue
                if src[i] != "\n":
                    out[i] = " "
                i += 1
            if i < n:
                out[i] = " "
                i += 1
        else:
            i += 1
    return "".join(out)

MAX_FILE_BYTES = 200_000


def check_file(path: str) -> List[str]:
    problems: List[str] = []
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        src = fh.read()
    if len(src) > MAX_FILE_BYTES:
        problems.append("file exceeds %d bytes" % MAX_FILE_BYTES)

    for inv in REQUIRED_INVARIANTS:
        if ("INVARIANT: %s" % inv) not in src:
            problems.append("missing INVARIANT marker: %s" % inv)

    if "BOOK-REF:" not in src:
        problems.append("missing BOOK-REF provenance line")

    for name, must in (("OnInit", "int OnInit("), ("OnTick", "void OnTick("),
                       ("OnDeinit", "void OnDeinit(")):
        if must not in src:
            problems.append("missing required handler: %s" % name)

    lines = src.splitlines()
    blanked = _blank_noncode(src)
    for pat, why, scan_blanked in FORBIDDEN:
        haystack = blanked if scan_blanked else src
        for m in re.finditer(pat, haystack, re.IGNORECASE):
            line = haystack[: m.start()].count("\n") + 1
            # INVARIANT marker lines declare the policy and therefore name banned things.
            if 0 < line <= len(lines) and "INVARIANT:" in lines[line - 1]:
                continue
            problems.append("line %d: %s" % (line, why))

    # every OrderSend must be inside a function that takes a stop parameter
    if "OrderSend(" in src and "SendEntry(" not in src:
        problems.append("OrderSend called outside the SendEntry() wrapper")
    return problems


def main(argv: List[str]) -> int:
    root = argv[1] if len(argv) > 1 else "mql5"

    if not os.path.exists(root):
        print("ERROR: no such path: %s" % root)
        return 2

    # A FILE argument must be checked as that file. os.walk() over a regular file yields
    # nothing, so the previous version inspected zero files, printed "checked=0 failed=0" and
    # still returned 0 — a silent false green on the exact invocation the wave brief handed
    # every agent. Five agents found this independently.
    targets: List[str] = []
    if os.path.isfile(root):
        base = os.path.basename(root)
        if base.endswith(".mq5") and not base.startswith("_"):
            targets.append(root)
    else:
        for dp, _dns, fns in os.walk(root):
            for fn in sorted(fns):
                if fn.endswith(".mq5") and not fn.startswith("_"):
                    targets.append(os.path.join(dp, fn))   # _TEMPLATE.mq5 is not an EA

    checked, failed = 0, 0
    for path in targets:
        checked += 1
        problems = check_file(path)
        if problems:
            failed += 1
            print("FAIL %s" % path)
            for p in problems:
                print("     - %s" % p)
        else:
            print("ok   %s" % path)
    print("\nchecked=%d failed=%d" % (checked, failed))
    if checked == 0:
        print("NOTE: no EA sources found (template excluded by design)")
        return 0
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
