"""
Static, compiler-free linter for the fleet's .mq5 EA sources.

WHY THIS EXISTS: the real conformance gate (tools/check_mql5.py) is the source of truth,
but it only runs against MetaEditor under Wine — slow, external, and impossible to point
at a throwaway fixture. This module re-encodes the fleet invariants as cheap, hermetic,
stdlib-only static checks so an author catches a violation in a unit test, on any machine,
with no compiler in the loop. It is a FAST PRE-FILTER, not a replacement for the real gate.

It flags, per file:
  1. a missing OnInit / OnTick / OnDeinit handler;
  2. an entry decision (OrderSend / PositionOpen) that opens a NEW position and assigns no
     stop loss. A function that targets an existing ticket (`req.position = ...`) is a
     close/reduce, not an entry, and is therefore not flagged;
  3. a `while(true)` or `for(;;)` loop whose body contains no `break`;
  4. a `Sleep(` call with a literal argument greater than 1000 (ms);
  5. a hardcoded non-zero numeric literal assigned to a variable whose name contains
     'lot', 'stop' or 'price' (an `input` declaration is the correct home for a cap, and a
     `= 0.0` initialisation is not a magic number, so neither is a violation).

Problem strings are formatted "path:line: message" so they paste straight into an editor.
Everything is comment- and string-aware: comments and string/char literal contents are
blanked (offsets preserved, so line numbers stay exact) before any rule runs.
"""
from __future__ import annotations

import os
import re
from typing import Dict, List, Tuple

# Keywords that look like a function header but are not one (control statements, type defs).
_NOT_A_FUNCTION = frozenset((
    "if", "else", "for", "while", "switch", "do", "return",
    "struct", "class", "union", "enum", "namespace", "sizeof",
))

_FUNC_HEADER_RE = re.compile(r"([A-Za-z_]\w*)\s*\([^()]*\)\s*$", re.S)

_HANDLERS = ("OnInit", "OnTick", "OnDeinit")

# An entry decision that opens a position.
_ENTRY_RE = re.compile(r"\bOrderSend\s*\(|\bPositionOpen\s*\(")
# Any stop-loss assignment: `sl = ...`, `req.sl = ...`, `stopLoss = ...`, `stop_loss = ...`.
_STOP_RE = re.compile(r"(?:\bsl\b|stop_?loss|stoploss)\s*=", re.IGNORECASE)
# Targeting an existing ticket means close/reduce, not a fresh entry.
_POSITION_RE = re.compile(r"(?:\breq\.)?\bposition\s*=", re.IGNORECASE)

# An unbounded loop.
_LOOP_RE = re.compile(r"\bwhile\s*\(\s*true\s*\)|\bfor\s*\(\s*;\s*;\s*\)", re.IGNORECASE)

# Sleep with a bare numeric literal.
_SLEEP_RE = re.compile(r"\bSleep\s*\(\s*(\d+(?:\.\d+)?)\s*\)")

# A numeric literal assigned to a name containing lot/stop/price.
_MAGIC_RE = re.compile(r"\b(\w*(?:lot|stop|price)\w*)\s*=\s*(\d+(?:\.\d+)?)\s*;", re.IGNORECASE)


def _blank(src: str) -> str:
    """Blank comment bodies and string/char literal contents, preserving offsets.

    Every non-newline character that is not live code becomes a space, so any index or
    line computed against the result matches the original file exactly. This is what lets
    a rule ignore `// Sleep(9999)` while still reporting the right line number.
    """
    out = list(src)
    i, n = 0, len(src)
    while i < n:
        c = src[i]
        if c in "\"'":
            quote = c
            i += 1
            while i < n:
                if src[i] == "\\":
                    out[i] = " "
                    if i + 1 < n and src[i + 1] != "\n":
                        out[i + 1] = " "
                    i += 2
                    continue
                if src[i] == quote:
                    i += 1
                    break
                if src[i] == "\n":
                    break
                out[i] = " "
                i += 1
            continue
        if c == "/" and i + 1 < n and src[i + 1] == "/":
            while i < n and src[i] != "\n":
                out[i] = " "
                i += 1
            continue
        if c == "/" and i + 1 < n and src[i + 1] == "*":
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
            continue
        i += 1
    return "".join(out)


def _brace_pairs(src: str) -> Dict[int, int]:
    """Map each `{` index to its matching `}` index."""
    pairs: Dict[int, int] = {}
    stack: List[int] = []
    for i, ch in enumerate(src):
        if ch == "{":
            stack.append(i)
        elif ch == "}":
            if stack:
                pairs[stack.pop()] = i
    return pairs


def _header_before(src: str, brace: int) -> str:
    """Text between the previous statement/block boundary and this `{`."""
    k = max(src.rfind(";", 0, brace), src.rfind("{", 0, brace), src.rfind("}", 0, brace))
    return src[k + 1:brace]


def _find_functions(src: str) -> List[Tuple[str, int, int]]:
    """Return (name, body_start, body_end) for every top-level function definition."""
    pairs = _brace_pairs(src)
    funcs: List[Tuple[str, int, int]] = []
    depth = 0
    for i, ch in enumerate(src):
        if ch == "{":
            if depth == 0:
                end = pairs.get(i)
                if end is not None:
                    m = _FUNC_HEADER_RE.search(_header_before(src, i))
                    if m and m.group(1) not in _NOT_A_FUNCTION:
                        funcs.append((m.group(1), i, end))
            depth += 1
        elif ch == "}":
            if depth > 0:
                depth -= 1
    return funcs


def _line_of(src: str, index: int) -> int:
    return src.count("\n", 0, index) + 1


def lint_mq5(path: str) -> List[str]:
    """Statically lint one .mq5 file. Returns "path:line: message" problem strings."""
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        raw = fh.read()
    src = _blank(raw)
    label = str(path)
    found: List[Tuple[int, str]] = []

    funcs = _find_functions(src)
    names = set(name for name, _s, _e in funcs)

    # Rule 1 — required handlers.
    for handler in _HANDLERS:
        if handler not in names:
            found.append((1, "missing required handler: %s" % handler))

    for name, start, end in funcs:
        body = src[start:end + 1]
        # Rule 2 — an entry with no stop-loss assignment in the same function.
        m = _ENTRY_RE.search(body)
        if m and not _STOP_RE.search(body) and not _POSITION_RE.search(body):
            line = _line_of(src, start + m.start())
            found.append((line, "entry (%s) without a stop-loss assignment in %s()"
                          % (m.group(0).strip().rstrip("("), name)))

    # Rule 3 — unbounded loops.
    pairs = _brace_pairs(src)
    for m in _LOOP_RE.finditer(src):
        k = m.end()
        while k < len(src) and src[k] in " \t\r\n":
            k += 1
        if k < len(src) and src[k] == "{":
            end = pairs.get(k)
            body = src[k:end + 1] if end is not None else src[k:]
        else:
            semi = src.find(";", k)
            body = src[k:semi + 1] if semi != -1 else src[k:]
        if not re.search(r"\bbreak\b", body):
            found.append((_line_of(src, m.start()),
                          "unbounded loop (%s) with no break" % m.group(0).strip()))

    # Rule 4 — Sleep with a literal above one second.
    for m in _SLEEP_RE.finditer(src):
        if float(m.group(1)) > 1000:
            found.append((_line_of(src, m.start()),
                          "Sleep(%s) exceeds 1000 ms — blocks the whole terminal"
                          % m.group(1)))

    # Rule 5 — hardcoded lot/stop/price constant (input declarations are the right home).
    for m in _MAGIC_RE.finditer(src):
        line_start = src.rfind("\n", 0, m.start()) + 1
        statement = src[line_start:m.start()]
        if re.match(r"\s*input\b", statement):
            continue
        if float(m.group(2)) == 0.0:
            continue  # a zero initialisation is not a magic number
        found.append((_line_of(src, m.start()),
                      "hardcoded %s = %s (a lot/stop/price must come from an input or a "
                      "runtime calculation)" % (m.group(1), m.group(2))))

    found.sort(key=lambda item: (item[0], item[1]))
    return ["%s:%d: %s" % (label, line, msg) for line, msg in found]


def iter_ea_files(root: str) -> List[str]:
    """Every .mq5 EA under root, recursively; underscore-prefixed files are not EAs."""
    if os.path.isfile(root):
        base = os.path.basename(root)
        if base.endswith(".mq5") and not base.startswith("_"):
            return [root]
        return []
    found: List[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for fn in sorted(filenames):
            if fn.endswith(".mq5") and not fn.startswith("_"):
                found.append(os.path.join(dirpath, fn))
    return found


def lint_tree(root: str) -> Dict[str, List[str]]:
    """Lint every EA under root. Returns {"scanned": [paths], "problems": [strings]}.

    `scanned` is returned explicitly so a caller can prove the linter was non-vacuous
    (that it opened files) rather than trusting a passing run that inspected nothing.
    """
    scanned = iter_ea_files(root)
    problems: List[str] = []
    for path in scanned:
        problems.extend(lint_mq5(path))
    return {"scanned": scanned, "problems": problems}
