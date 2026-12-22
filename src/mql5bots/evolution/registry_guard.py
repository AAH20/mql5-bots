"""
Registry guard: ONE source of truth for the fleet's headline metrics.

WHY THIS EXISTS: with N agents writing in parallel, the same three metric names get
re-implemented in every new module. The copies drift (a different annualisation factor, a
different drawdown convention, `0.0` instead of `None` when a metric is unmeasurable), and the
fleet then reports two different numbers for the same word. This guard makes that class of
regression impossible to merge silently: `def sharpe`, `def max_drawdown` and `def profit_factor`
may be defined in exactly one module, the designated owner (`harness/evaluate.py`).

HOW IT WORKS: it is a SOURCE-SCANNING invariant — it asserts the ABSENCE of duplicate
definitions, so it reads source TEXT and never imports the modules it scans (importing them
would execute their side effects and could not distinguish a re-export from a redefinition).
The text is parsed with `ast`, so a `def sharpe` quoted inside a docstring, a test fixture or a
code sample is not mistaken for an implementation; files that do not parse fall back to a line
scan so a duplicate cannot hide behind a syntax error.

Python 3.9-compatible annotations only (typing.Optional / typing.Tuple, never `X | None`).
"""
from __future__ import annotations

import ast
import os
import re
from typing import List, Sequence, Tuple

from mql5bots.core import ConfigError

__all__ = [
    "BANNED_NAMES",
    "OWNER_MODULE",
    "SKIPPED_DIRS",
    "SecondImplementationError",
    "assert_single_source",
    "find_second_implementations",
    "iter_source_files",
]

#: Metric names that only the designated owner module may define.
BANNED_NAMES: Tuple[str, ...] = ("sharpe", "max_drawdown", "profit_factor")

#: The single module allowed to define them, as a project-relative POSIX path. A caller may
#: override it, and may also pass a bare filename ("evaluate.py") — matching is on the path
#: suffix, so a bare filename exempts every file of that name.
OWNER_MODULE = "harness/evaluate.py"

#: Directory names the walk never descends into. `__pycache__` and `.venv` matter most: a
#: compiled copy or a vendored site-package is not part of this fleet's source, and scanning
#: them would both slow the guard down and report definitions nobody can act on.
SKIPPED_DIRS: Tuple[str, ...] = (
    "__pycache__",
    ".venv",
    "venv",
    ".git",
    ".tox",
    ".mypy_cache",
    ".pytest_cache",
    ".eggs",
    "build",
    "dist",
    "node_modules",
)

# `def name(` or `async def name(` at any indentation — a nested copy is still a copy.
_DEF_RE = re.compile(r"^\s*(?:async\s+)?def\s+([A-Za-z_]\w*)\s*\(")


class SecondImplementationError(AssertionError):
    """A banned metric is defined outside its designated owner module.

    Subclasses AssertionError because this is an invariant assertion, not a runtime config
    problem: the fix is to delete the duplicate and import the owner's function.
    """


def _as_root(root: object) -> str:
    """Absolute path for `root`, rejecting anything that is not a directory."""
    path = os.path.abspath(os.fspath(root))
    if not os.path.isdir(path):
        raise ConfigError("registry guard: not a directory: %s" % path)
    return path


def _normalise_owner(owner: str) -> str:
    """Owner spec -> POSIX path with no leading './'."""
    text = os.fspath(owner).replace(os.sep, "/")
    while text.startswith("./"):
        text = text[2:]
    return text


def _rel(root: str, path: str) -> str:
    return os.path.relpath(path, root).replace(os.sep, "/")


def iter_source_files(root: object) -> List[str]:
    """Every .py file under `root` the guard scans, as sorted absolute paths.

    `__pycache__`, `.venv` (and the other vendored/build directories in SKIPPED_DIRS) are
    pruned. Public so a caller can assert the scan is not vacuous: an empty file list would
    make `find_second_implementations` return `[]` for the wrong reason.
    """
    base = _as_root(root)
    found: List[str] = []
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIPPED_DIRS)
        for filename in sorted(filenames):
            if filename.endswith(".py"):
                found.append(os.path.join(dirpath, filename))
    return sorted(found)


def _read_text(path: str) -> str:
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


def _definition_lines(path: str) -> List[Tuple[int, str]]:
    """(lineno, name) for every REAL `def` / `async def` in `path`'s source text.

    The text is parsed with `ast` (stdlib; the scanned module is never imported), so a
    definition quoted inside a string literal — a fixture, a docstring example, a code sample
    in a docstring — is not mistaken for a definition. Nested definitions are included: a copy
    inside another function is still a copy.

    A file that does not parse falls back to a line scan. That is deliberate: a guard must
    still SEE a file it cannot parse rather than silently ignore it, which would be a hole an
    agent could hide a duplicate in.
    """
    text = _read_text(path)
    try:
        tree = ast.parse(text)
    except SyntaxError:
        lines: List[Tuple[int, str]] = []
        for lineno, line in enumerate(text.splitlines(), start=1):
            match = _DEF_RE.match(line)
            if match is not None:
                lines.append((lineno, match.group(1)))
        return lines
    found: List[Tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            found.append((node.lineno, node.name))
    return sorted(found)


def find_second_implementations(root: object, owner: str = OWNER_MODULE,
                                names: Sequence[str] = BANNED_NAMES) -> List[str]:
    """'path:line' for every banned definition found OUTSIDE the owner module.

    `path` is relative to `root` (POSIX separators) so the result is stable across platforms
    and readable in a failure message. The owner module's own definitions are exempt — that is
    the whole point: one owner, many importers.
    """
    base = _as_root(root)
    owner_path = _normalise_owner(owner)
    banned = set(names)
    hits: List[str] = []
    for path in iter_source_files(base):
        rel = _rel(base, path)
        if rel == owner_path or rel.endswith("/" + owner_path):
            continue
        for lineno, name in _definition_lines(path):
            if name in banned:
                hits.append("%s:%d" % (rel, lineno))
    return hits


def assert_single_source(root: object, owner_name: str = OWNER_MODULE) -> None:
    """Raise unless every banned metric lives only in `owner_name`.

    Returns None on a clean tree. On a violation the message names every offending
    'path:line' AND the allowed replacement, so the fix is never in doubt.
    """
    hits = find_second_implementations(root, owner=owner_name)
    if not hits:
        return None
    detail = "\n".join("  " + hit for hit in hits)
    raise SecondImplementationError(
        "registry guard: %d banned duplicate definition(s) found outside the single source "
        "of truth.\n%s\nBanned names: %s\nAllowed replacement: import them from %s (the "
        "designated owner module) and delete the duplicate definitions listed above."
        % (len(hits), detail, ", ".join(BANNED_NAMES), owner_name)
    )
