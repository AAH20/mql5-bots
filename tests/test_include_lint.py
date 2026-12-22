"""
TDD contract for harness.include_lint: a compiler-free linter for MQL5 .mqh headers.

Written before the implementation. MetaEditor can compile a header, but compiling proves only
that the file is valid MQL5 — it cannot see the fleet's structural invariants (a missing include
guard, a stub function, a dangling #include, a magic number where a price/lot/stop should come
from an input). These tests pin those four rules.

Fixtures are written with `with` blocks: pytest.ini sets `filterwarnings = error`, so a leaked
file handle (ResourceWarning) fails the suite — strict warnings are the point.
"""
from __future__ import annotations

import os

from harness.include_lint import lint_mqh, lint_tree

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MQL5_DIR = os.path.join(REPO_ROOT, "mql5")


def _write(directory, name, content):
    path = os.path.join(str(directory), name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(content)
    return path


# --- fixtures ---------------------------------------------------------------------------

NO_GUARD_MQH = "void Init()\n{\n   return;\n}\n"

STUB_MQH = (
    "#ifndef STUB_MQH\n"
    "#define STUB_MQH\n"
    "\n"
    "void Init()\n"
    "{\n"
    "}\n"
    "\n"
    "#endif\n"
)

MISSING_INCLUDE_MQH = (
    "#ifndef MI_MQH\n"
    "#define MI_MQH\n"
    "\n"
    '#include "does_not_exist.mqh"\n'
    "\n"
    "void Init()\n"
    "{\n"
    "   int x = 1;\n"
    "}\n"
    "\n"
    "#endif\n"
)

MAGIC_MQH = (
    "#ifndef MAGIC_MQH\n"
    "#define MAGIC_MQH\n"
    "\n"
    "double ComputeEntry()\n"
    "{\n"
    "   double entryPrice = 1.23456;\n"
    "   return entryPrice;\n"
    "}\n"
    "\n"
    "#endif\n"
)

CLEAN_MQH = (
    "#ifndef CLEAN_MQH\n"
    "#define CLEAN_MQH\n"
    "\n"
    '#include "helper.mqh"\n'
    "\n"
    "double PriceFromPoints(int points)\n"
    "{\n"
    "   return points * _Point;\n"
    "}\n"
    "\n"
    "#endif\n"
)

HELPER_MQH = (
    "#ifndef HELPER_MQH\n"
    "#define HELPER_MQH\n"
    "\n"
    "int helper()\n"
    "{\n"
    "   return 42;\n"
    "}\n"
    "\n"
    "#endif\n"
)


# --- one rule per test ------------------------------------------------------------------

def test_missing_include_guard_is_flagged(tmp_path):
    path = _write(tmp_path, "noguard.mqh", NO_GUARD_MQH)
    problems = lint_mqh(path)
    assert problems, "a .mqh without #ifndef must be flagged"
    assert any("guard" in p.lower() or "#ifndef" in p for p in problems), problems


def test_empty_function_body_is_flagged_as_a_stub(tmp_path):
    path = _write(tmp_path, "stub.mqh", STUB_MQH)
    problems = lint_mqh(path)
    assert any("stub" in p.lower() or "empty" in p.lower() for p in problems), problems


def test_missing_include_path_is_reported_naming_the_path(tmp_path):
    path = _write(tmp_path, "mi.mqh", MISSING_INCLUDE_MQH)
    problems = lint_mqh(path)
    assert any("does_not_exist.mqh" in p for p in problems), problems


def test_magic_number_on_price_like_name_is_flagged(tmp_path):
    path = _write(tmp_path, "magic.mqh", MAGIC_MQH)
    problems = lint_mqh(path)
    assert any("1.23456" in p for p in problems), problems


def test_clean_fixture_returns_empty_list(tmp_path):
    _write(tmp_path, "helper.mqh", HELPER_MQH)
    path = _write(tmp_path, "clean.mqh", CLEAN_MQH)
    assert lint_mqh(path) == []


# --- tree scanning ----------------------------------------------------------------------

def test_lint_tree_skips_pycache(tmp_path):
    _write(tmp_path, "bad.mqh", STUB_MQH)
    cache = os.path.join(str(tmp_path), "__pycache__")
    os.makedirs(cache)
    _write(cache, "cached.mqh", STUB_MQH)

    problems = lint_tree(str(tmp_path))

    assert any("bad.mqh" in p for p in problems), problems
    assert not any("cached.mqh" in p for p in problems), problems


def test_lint_tree_is_non_vacuous_on_a_real_directory(tmp_path):
    """A real on-disk tree (pytest tmp_path, not a mock) with ground-truth file counts."""
    sub = os.path.join(str(tmp_path), "pkg")
    os.makedirs(sub)
    _write(sub, "stub.mqh", STUB_MQH)
    _write(sub, "magic.mqh", MAGIC_MQH)

    ground_truth = [
        os.path.join(dp, fn)
        for dp, _dirs, files in os.walk(str(tmp_path))
        for fn in files
        if fn.endswith(".mqh")
    ]
    assert len(ground_truth) == 2, ground_truth

    problems = lint_tree(str(tmp_path))
    assert problems, "lint_tree must actually scan a real directory, not return []"
    reported = {p.split(":", 1)[0] for p in problems}
    assert any(r.endswith("stub.mqh") for r in reported), reported
    assert any(r.endswith("magic.mqh") for r in reported), reported


def test_lint_tree_traverses_the_real_repository_without_raising():
    # The repo is a real, large directory: traversal must be safe and return a list.
    result = lint_tree(REPO_ROOT)
    assert isinstance(result, list)
    assert isinstance(lint_tree(MQL5_DIR), list)
