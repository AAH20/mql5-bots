"""Hermeticity guard: no network imports or calls anywhere in the testable tree.

THE RULE
--------
The whole suite must run offline and hermetic (stdlib only, no PYTHONPATH). A test
that reaches the network is flaky, non-reproducible, and can pass on one machine
while hanging or failing on another. This guard scans every ``.py`` file under
``tests/``, ``src/`` and ``harness/`` and FAILS, listing ``path:line`` for every
offender, if any banned network vector appears:

  imports:  requests, urllib.request, httpx, socket, http.client, aiohttp
  calls:    urlopen(...), socket.socket(...), __import__("<banned>"),
            importlib.import_module("<banned>")

Detection is AST-based, so a banned name that only appears in a comment, a
docstring or a string literal is NOT a false positive -- while a real import or
call is never missed, including the shapes a naive regex overlooks:

  * ``import os, requests``            (multi-module import)
  * ``from urllib import request``     (aliased urllib.request)
  * ``from urllib.request import urlopen``
  * ``socket.socket()`` / ``urlopen()`` calls

THE ALLOW-LIST
--------------
Exactly one file is permitted to fetch data by design:
``tools/real_data_backtest.py``. It lives OUTSIDE the scanned roots, so the
exemption is inert today; it is pinned anyway so the intent is recorded and the
list can never silently grow. ``test_allowlist_is_exactly_the_documented_exemption``
asserts the allow-list equals exactly the documented one-element set, so adding a
second exemption without a documented reason fails the suite.

NON-VACUITY
-----------
A guard that inspects nothing proves nothing. The scan counts the files it read
and fails if that count is implausibly low (``MIN_FILES_SCANNED``), so a broken
walk that silently finds zero files cannot masquerade as a clean result.
"""
from __future__ import annotations

import ast
import os
import re
from typing import List, Sequence, Tuple

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

#: Directories walked, relative to the repo root.
SCAN_ROOTS: Tuple[str, ...] = ("tests", "src", "harness")

#: Directories pruned from the walk, by name, at any depth.
EXCLUDED_DIRS = frozenset({"__pycache__", ".venv", ".git"})

#: Importable modules that reach the network. A module matches if it equals an
#: entry or is a submodule of one (e.g. ``urllib.request`` also bans
#: ``urllib.request.xyz``). Note ``urllib.parse`` and ``socketserver`` are NOT
#: banned -- only the network-reaching leaves are.
BANNED_IMPORT_MODULES: Tuple[str, ...] = (
    "requests",
    "urllib.request",
    "httpx",
    "socket",
    "http.client",
    "aiohttp",
)

#: The single documented exemption: a tool that fetches real market data by design.
DOCUMENTED_EXEMPTION = "tools/real_data_backtest.py"

#: Files (repo-relative, POSIX) exempt from the scan. Pinned to exactly the set above.
ALLOWLIST = frozenset({DOCUMENTED_EXEMPTION})

#: A scan that reads fewer files than this is treated as vacuous (broken walk).
MIN_FILES_SCANNED = 20

#: Fallback used only for files that fail ``ast.parse`` (e.g. a sibling agent's
#: half-written file mid-save): a banned import must still be caught, not hidden.
_IMPORT_LINE_RE = re.compile(r"^\s*(?:import|from)\s+([A-Za-z_][\w.]*)")
_CALL_LINE_RE = re.compile(r"\b(?:urlopen|socket\s*\.\s*socket)\s*\(")


def _module_is_banned(module: str) -> bool:
    """True if ``module`` is a banned network module or a submodule of one."""
    return any(module == b or module.startswith(b + ".") for b in BANNED_IMPORT_MODULES)


def _call_kind(node: ast.Call) -> str:
    """Return a human label if this Call reaches the network, else ''."""
    func = node.func
    if isinstance(func, ast.Name):
        if func.id == "urlopen":
            return "urlopen(...)"
        if func.id in ("__import__", "import_module"):
            target = _first_str_arg(node)
            if target is not None and _module_is_banned(target):
                return '%s("%s")' % (func.id, target)
        return ""
    if isinstance(func, ast.Attribute):
        if func.attr == "urlopen":
            return "urlopen(...)"
        if func.attr == "import_module":
            target = _first_str_arg(node)
            if target is not None and _module_is_banned(target):
                return 'import_module("%s")' % target
        if (
            func.attr == "socket"
            and isinstance(func.value, ast.Name)
            and func.value.id == "socket"
        ):
            return "socket.socket(...)"
    return ""


def _first_str_arg(node: ast.Call):
    if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
        return node.args[0].value
    return None


def _scan_ast(source: str, filename: str) -> List[Tuple[int, str]]:
    findings: List[Tuple[int, str]] = []
    tree = ast.parse(source, filename=filename)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if _module_is_banned(alias.name):
                    findings.append((node.lineno, "import " + alias.name))
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if _module_is_banned(module):
                findings.append((node.lineno, "from " + module + " import ..."))
            for alias in node.names:
                full = (module + "." + alias.name) if module else alias.name
                if _module_is_banned(full):
                    findings.append((node.lineno, "from " + module + " import " + alias.name))
        elif isinstance(node, ast.Call):
            kind = _call_kind(node)
            if kind:
                findings.append((node.lineno, kind))
    return findings


def _scan_regex(source: str) -> List[Tuple[int, str]]:
    findings: List[Tuple[int, str]] = []
    for lineno, line in enumerate(source.splitlines(), start=1):
        match = _IMPORT_LINE_RE.match(line)
        if match and _module_is_banned(match.group(1)):
            findings.append((lineno, line.strip()))
        elif _CALL_LINE_RE.search(line):
            findings.append((lineno, line.strip()))
    return findings


def scan_source(path: str) -> List[Tuple[int, str]]:
    """Return ``(lineno, kind)`` for every banned site in the file at ``path``."""
    with open(path, "r", encoding="utf-8") as handle:
        source = handle.read()
    try:
        return _scan_ast(source, path)
    except SyntaxError:
        # A file we cannot parse must not become a blind spot.
        return _scan_regex(source)


def iter_python_files(roots: Sequence[str], base: str = ROOT) -> List[Tuple[str, str]]:
    """Return sorted ``(relpath_posix, abspath)`` for every scanned ``.py`` file."""
    found: List[Tuple[str, str]] = []
    for root in roots:
        abs_root = root if os.path.isabs(root) else os.path.join(base, root)
        for dirpath, dirnames, filenames in os.walk(abs_root):
            dirnames[:] = sorted(d for d in dirnames if d not in EXCLUDED_DIRS)
            for name in sorted(filenames):
                if not name.endswith(".py"):
                    continue
                abspath = os.path.join(dirpath, name)
                rel = os.path.relpath(abspath, base).replace(os.sep, "/")
                if rel in ALLOWLIST:
                    continue
                found.append((rel, abspath))
    found.sort()
    return found


def scan_tree(roots: Sequence[str], base: str = ROOT) -> Tuple[List[Tuple[str, int, str]], int]:
    """Scan ``roots`` and return ``(offenders, files_scanned)``.

    ``offenders`` is a sorted list of ``(relpath, lineno, kind)``.
    """
    files = iter_python_files(roots, base)
    offenders: List[Tuple[str, int, str]] = []
    for rel, abspath in files:
        for lineno, kind in scan_source(abspath):
            offenders.append((rel, lineno, kind))
    offenders.sort()
    return offenders, len(files)


def format_offenders(offenders: Sequence[Tuple[str, int, str]]) -> str:
    return "\n".join("  %s:%d: %s" % (path, lineno, kind) for path, lineno, kind in offenders)


def assert_scan_is_non_vacuous(files_scanned: int) -> None:
    if files_scanned < MIN_FILES_SCANNED:
        raise AssertionError(
            "hermeticity scan is VACUOUS: only %d .py file(s) scanned, floor is %d. "
            "A guard that inspects (almost) nothing cannot prove anything -- the walk "
            "or the roots are broken." % (files_scanned, MIN_FILES_SCANNED)
        )


# --------------------------------------------------------------------------- #
# Tests
# --------------------------------------------------------------------------- #
def test_banned_import_in_temporary_fixture_is_detected(tmp_path):
    """A temp fixture importing ``requests`` is flagged with the exact path:line."""
    fixture_dir = tmp_path / "fixture_pkg"
    fixture_dir.mkdir()
    # Built from parts so THIS file never contains the banned literal as a real
    # statement (the scan is AST-based, but keep it unambiguous anyway).
    (fixture_dir / "net_client.py").write_text(
        "import " + "requests" + "\n", encoding="utf-8"
    )

    offenders, scanned = scan_tree([str(fixture_dir)], base=str(fixture_dir))

    assert scanned == 1, "the fixture directory must contribute exactly one file"
    assert offenders == [("net_client.py", 1, "import requests")], (
        "a temporary `import requests` must be detected, got: %r" % (offenders,)
    )
    assert "net_client.py:1" in format_offenders(offenders)


def test_call_and_alias_vectors_are_detected(tmp_path):
    """The shapes a naive regex misses are still caught (calls + aliased urllib)."""
    fixture_dir = tmp_path / "fixture_pkg2"
    fixture_dir.mkdir()
    (fixture_dir / "calls.py").write_text(
        "from urllib.request import urlopen\n"
        "urlopen('http://example.invalid')\n"
        "import " + "socket" + "\n"
        "socket.socket()\n",
        encoding="utf-8",
    )

    offenders, scanned = scan_tree([str(fixture_dir)], base=str(fixture_dir))

    assert scanned == 1
    lines = sorted({lineno for _, lineno, _ in offenders})
    assert lines == [1, 2, 3, 4], "every banned site must be listed, got: %r" % (offenders,)
    assert any(kind == "urlopen(...)" for _, _, kind in offenders)
    assert any(kind == "socket.socket(...)" for _, _, kind in offenders)


def test_real_tree_contains_no_network_access():
    """The real tests/, src/ and harness/ trees must be completely offline."""
    offenders, scanned = scan_tree(SCAN_ROOTS)

    assert_scan_is_non_vacuous(scanned)
    assert offenders == [], (
        "HERMETICITY VIOLATION: the suite reaches the network.\n"
        "Offending site(s):\n%s\n"
        "Banned imports: %s\n"
        "Banned calls: urlopen(...), socket.socket(...), __import__(\"<banned>\")\n"
        "Fix: inject the data (fixture/golden bars) instead of fetching it, or add a "
        "documented exemption to ALLOWLIST." % (format_offenders(offenders), ", ".join(BANNED_IMPORT_MODULES))
    )


def test_allowlist_is_exactly_the_documented_exemption():
    """The exemption exists and the list cannot silently grow."""
    assert DOCUMENTED_EXEMPTION in ALLOWLIST, "the documented exemption must exist"
    assert ALLOWLIST == frozenset({DOCUMENTED_EXEMPTION}), (
        "ALLOWLIST grew beyond the documented exemption: %r" % (sorted(ALLOWLIST),)
    )
    assert len(ALLOWLIST) == 1


def test_non_vacuity_floor_is_enforced():
    """The floor rejects an implausibly small scan and accepts the real one."""
    _, scanned = scan_tree(SCAN_ROOTS)
    assert scanned >= MIN_FILES_SCANNED, "real tree scan count fell below the floor"
    assert_scan_is_non_vacuous(scanned)  # does not raise

    for too_low in (0, 1, MIN_FILES_SCANNED - 1):
        with pytest.raises(AssertionError):
            assert_scan_is_non_vacuous(too_low)
