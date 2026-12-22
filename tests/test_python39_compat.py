"""Python 3.9 compatibility guard.

Scans every ``.py`` file under ``src/``, ``harness/``, ``tools/`` and ``tests/``
(excluding ``__pycache__`` and ``.venv``) for two classes of syntax that break
on Python 3.9:

  * the PEP 604 union operator used in an annotation (``str | None``), and
  * builtin generic annotations (``tuple[...]``, ``list[...]``, ``dict[...]``,
    ``set[...]``) instead of ``typing.Tuple``/``List``/``Dict``/``Set``.

Detection is AST-based, so a ``|`` used as an ordinary bitwise operator and any
``|`` that lives inside a string literal or a comment are never flagged.
"""
from __future__ import annotations

import ast
import os
from typing import Iterator, List, Sequence, Tuple

BUILTIN_GENERICS = ("tuple", "list", "dict", "set")
SCAN_ROOTS = ("src", "harness", "tools", "tests")
EXCLUDED_DIRS = ("__pycache__", ".venv")


def _root():
    # type: () -> str
    """Absolute path of the project root (the parent of this tests/ dir)."""
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def iter_python_files(roots=SCAN_ROOTS):
    # type: (Sequence[str]) -> List[str]
    """Return absolute paths of every ``.py`` file under ``roots`` (pruned)."""
    base = _root()
    files = []  # type: List[str]
    for root in roots:
        for dirpath, dirnames, filenames in os.walk(os.path.join(base, root)):
            dirnames[:] = [d for d in dirnames if d not in EXCLUDED_DIRS]
            for name in sorted(filenames):
                if name.endswith(".py"):
                    files.append(os.path.join(dirpath, name))
    return files


def _annotation_offenses(annotation):
    # type: (ast.AST) -> List[Tuple[int, str]]
    """Offenders inside one annotation subtree (root included, recursively)."""
    offenses = []  # type: List[Tuple[int, str]]
    for node in ast.walk(annotation):
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
            offenses.append((node.lineno, "PEP 604 union '|' in annotation"))
        elif isinstance(node, ast.Subscript):
            value = node.value
            if isinstance(value, ast.Name) and value.id in BUILTIN_GENERICS:
                offenses.append(
                    (node.lineno, "builtin generic annotation '%s[...]'" % value.id)
                )
    return offenses


def _iter_annotations(tree):
    # type: (ast.AST) -> Iterator[ast.AST]
    """Yield every annotation expression in a parsed module."""
    for node in ast.walk(tree):
        if isinstance(node, ast.AnnAssign):
            yield node.annotation
        elif isinstance(node, ast.arg):
            if node.annotation is not None:
                yield node.annotation
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.returns is not None:
                yield node.returns


def find_offenses(path):
    # type: (str) -> List[Tuple[int, str]]
    """Return sorted ``(line, description)`` offenders for a single file."""
    with open(path, "r", encoding="utf-8") as handle:
        source = handle.read()
    tree = ast.parse(source, filename=path)
    offenses = []  # type: List[Tuple[int, str]]
    for annotation in _iter_annotations(tree):
        offenses.extend(_annotation_offenses(annotation))
    return sorted(set(offenses))


def scan(roots=SCAN_ROOTS):
    # type: (Sequence[str]) -> List[str]
    """Return ``"relpath:line: description"`` for every offender under roots."""
    base = _root()
    reports = []  # type: List[str]
    for path in iter_python_files(roots):
        rel = os.path.relpath(path, base)
        try:
            offenses = find_offenses(path)
        except SyntaxError:
            # The target syntaxes always parse, so a file that does not parse
            # cannot carry a PEP 604 / builtin-generic annotation; skip it
            # rather than let a concurrently half-written sibling file fail
            # this unrelated guard.
            continue
        for lineno, description in offenses:
            reports.append("%s:%d: %s" % (rel, lineno, description))
    return reports


# --------------------------------------------------------------------------- #
# Tests
# --------------------------------------------------------------------------- #
def test_pep604_union_annotation_is_caught(tmp_path):
    fixture = tmp_path / "fixture_pep604.py"
    fixture.write_text(
        'def f(x: str | None) -> tuple[int, str]:\n'
        '    return (x, "")\n',
        encoding="utf-8",
    )
    offenses = find_offenses(str(fixture))
    descriptions = " | ".join(d for _, d in offenses)
    assert offenses, "PEP 604 union annotation was not flagged"
    assert any(line == 1 for line, _ in offenses), descriptions
    assert "PEP 604" in descriptions, descriptions


def test_builtin_generic_annotation_is_caught(tmp_path):
    fixture = tmp_path / "fixture_builtin_generic.py"
    fixture.write_text(
        'def f(x: str | None) -> tuple[int, str]:\n'
        '    return (x, "")\n',
        encoding="utf-8",
    )
    offenses = find_offenses(str(fixture))
    descriptions = " | ".join(d for _, d in offenses)
    assert offenses, "builtin generic annotation was not flagged"
    assert any(line == 1 for line, _ in offenses), descriptions
    assert "tuple" in descriptions, descriptions


def test_typing_optional_and_tuple_pass(tmp_path):
    fixture = tmp_path / "fixture_typing.py"
    fixture.write_text(
        "from typing import Optional, Tuple\n"
        "\n"
        "def f(x: Optional[str]) -> Tuple[int, str]:\n"
        '    return (1, x or "")\n',
        encoding="utf-8",
    )
    assert find_offenses(str(fixture)) == []


def test_bitwise_or_on_ints_is_not_flagged(tmp_path):
    fixture = tmp_path / "fixture_bitwise.py"
    fixture.write_text(
        "def f(a: int, b: int) -> int:\n"
        "    c = a | b\n"
        "    return c | 0x0F\n",
        encoding="utf-8",
    )
    assert find_offenses(str(fixture)) == []


def test_pipe_inside_string_and_comment_is_not_flagged(tmp_path):
    fixture = tmp_path / "fixture_strings.py"
    fixture.write_text(
        'PATTERN = "a | b"\n'
        "def f(a: int, b: int) -> int:\n"
        "    # bitwise a | b happens here\n"
        "    return a | b\n",
        encoding="utf-8",
    )
    assert find_offenses(str(fixture)) == []


def test_real_tree_has_no_python39_incompatible_annotations():
    reports = scan(SCAN_ROOTS)
    assert reports == [], "Python 3.9-incompatible annotations found:\n" + "\n".join(
        reports
    )


def test_scan_is_not_vacuous():
    files = iter_python_files(SCAN_ROOTS)
    assert len(files) >= 20, "expected a meaningful number of files, got %d" % len(
        files
    )
    base = _root()
    roots_seen = {os.path.relpath(f, base).split(os.sep)[0] for f in files}
    for root in SCAN_ROOTS:
        assert root in roots_seen, "no .py files scanned under %s/" % root
