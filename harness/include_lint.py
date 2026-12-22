"""
Static include/header linter for the MQL5 fleet: checks coding invariants WITHOUT a compiler.

MetaEditor can compile a .mqh, but compiling proves only that the file is valid MQL5 — it cannot
see the fleet's structural invariants. This module reads .mqh sources as text and reports those
problems, so a broken header is caught before it ever reaches the compiler.

Four rules, each yielding a human-readable problem string:
  1. no include guard       — a .mqh without `#ifndef` (or `#pragma once`).
  2. empty function body    — a function definition whose body is empty (comments-only counts).
  3. missing #include       — a quoted `#include "..."` whose target does not exist next to the
                              file that includes it.
  4. magic number           — a numeric literal assigned to a price/lot/stop-like variable
                              (a value that should come from an input, not the source text).

Nothing here compiles, executes, or resolves a compiler search path; an angle-bracket
`#include <...>` is a system header and is deliberately NOT checked, since it is not resolved
relative to the file.
"""
from __future__ import annotations

import os
import re
from typing import List

_IFNDEF = "#ifndef"
_PRAGMA_ONCE = "#pragma once"

# A function *definition*: return type + name + parameter list, immediately followed by `{`.
# Anchored to line start and requiring a return type then a name before `(` so that control
# statements (`if (x) {`), struct/class/enum headers (no parens), and calls (`Foo();`) never
# match. `[^;{}]*` for the parameters excludes `for (...; ...; ...)`.
_FUNC_DEF = re.compile(
    r"(?m)^[ \t]*"
    r"(?:(?:static|virtual|inline|const|private|protected|public)\s+)*"
    r"[A-Za-z_]\w*(?:\s*[*&])?\s+"
    r"(?P<name>[A-Za-z_]\w*)\s*\([^;{}]*\)\s*\{"
)

_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
_LINE_COMMENT = re.compile(r"//[^\n]*")

_INCLUDE = re.compile(r'#\s*include\s*"([^"]+)"')

_ASSIGN = re.compile(r"\b([A-Za-z_]\w*)\s*=\s*(-?\d+(?:\.\d+)?)\s*;")

# Identifier parts (after camelCase/underscore splitting) that mark a variable as holding a
# price, size, or stop — a hardcoded literal there is a magic number. Matching is token-based,
# so `translate` does not match `sl` the way a naive substring search would.
_SENSITIVE_PARTS = frozenset((
    "price", "px", "bid", "ask", "quote", "entry", "exit",
    "lot", "lots", "volume", "qty", "size",
    "stop", "sl", "tp", "trail", "loss", "profit", "target",
))


def _strip_comments(src):
    src = _BLOCK_COMMENT.sub(" ", src)
    src = _LINE_COMMENT.sub(" ", src)
    return src


def _match_brace(src, open_index):
    """Index of the `}` matching the `{` at `open_index`, or -1 if unbalanced."""
    depth = 0
    i = open_index
    n = len(src)
    while i < n:
        ch = src[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def _split_ident(name):
    parts = []
    for chunk in re.split(r"_+", name):
        parts.extend(re.findall(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+", chunk))
    return [p.lower() for p in parts if p]


def _looks_sensitive(name):
    return any(p in _SENSITIVE_PARTS for p in _split_ident(name))


def _trivial(literal):
    try:
        return float(literal) in (0.0, 1.0)
    except ValueError:
        return False


def lint_mqh(path: str) -> List[str]:
    """Lint one .mqh file. Returns problem strings; an empty list means it is clean."""
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        raw = fh.read()

    problems: List[str] = []
    stripped = _strip_comments(raw)

    # Rule 1: include guard.
    if _IFNDEF not in stripped and _PRAGMA_ONCE not in stripped:
        problems.append("no include guard: .mqh is missing #ifndef")

    # Rule 2: empty function body (a stub).
    for match in _FUNC_DEF.finditer(stripped):
        open_index = stripped.index("{", match.start())
        close_index = _match_brace(stripped, open_index)
        if close_index == -1:
            continue
        if not stripped[open_index + 1:close_index].strip():
            problems.append("empty function body (stub): %s" % match.group("name"))

    # Rule 3: quoted #include whose target does not exist next to this file.
    base = os.path.dirname(os.path.abspath(path))
    for match in _INCLUDE.finditer(stripped):
        target = match.group(1)
        rel = target.replace("\\", os.sep)
        if not os.path.exists(os.path.join(base, rel)):
            problems.append("missing include: %s" % target)

    # Rule 4: magic number assigned to a price/lot/stop-like variable. `input`/`sinput`
    # declarations are configuration, not magic constants, so they are skipped.
    for lineno, line in enumerate(raw.splitlines(), 1):
        code = line.split("//", 1)[0]
        if re.match(r"\s*(?:input|sinput)\b", code):
            continue
        for match in _ASSIGN.finditer(code):
            name, literal = match.group(1), match.group(2)
            if not _looks_sensitive(name) or _trivial(literal):
                continue
            problems.append("line %d: magic number %s assigned to '%s'" % (lineno, literal, name))

    return problems


def lint_tree(root: str) -> List[str]:
    """Lint every .mqh under `root`. Each problem is prefixed with the file it came from.

    `__pycache__` and hidden directories are skipped: they hold no authored source, and a
    stale copy of a header there must not be reported as if it were live code.
    """
    problems: List[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d != "__pycache__" and not d.startswith(".")]
        for name in sorted(filenames):
            if not name.endswith(".mqh"):
                continue
            full = os.path.join(dirpath, name)
            for problem in lint_mqh(full):
                problems.append("%s: %s" % (full, problem))
    return problems
