"""
Tests for the registry guard (src/mql5bots/evolution/registry_guard.py).

Written FIRST (TDD iron law): the module does not exist yet, so the import below fails RED.

This is a SOURCE-SCANNING invariant test: it asserts the ABSENCE of duplicate metric
definitions, so every case builds a throwaway tree of .py TEXT and never imports the modules
it scans. Two of the tests deliberately plant the banned definitions inside `__pycache__` and
`.venv` to prove the walk prunes them, and one scans the real harness directory to prove the
scanner is not vacuous (it really reads source text).
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from mql5bots.core import ConfigError
from mql5bots.evolution.registry_guard import (
    BANNED_NAMES,
    OWNER_MODULE,
    SecondImplementationError,
    assert_single_source,
    find_second_implementations,
    iter_source_files,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PACKAGE_DIR = PROJECT_ROOT / "src" / "mql5bots"
HARNESS_DIR = PROJECT_ROOT / "harness"

# The owner module is allowed to define all three banned names.
OWNER_SOURCE = '''\
def sharpe(returns, periods_per_year=252):
    return 1.0


def max_drawdown(equity):
    return 0.0


def profit_factor(pnls):
    return 1.0
'''

# A duplicate: `def sharpe` lands on line 5.
DUP_SOURCE = '''\
"""A drifting copy of a metric the fleet already owns."""
import math


def sharpe(returns, periods_per_year=252):
    return 2.0
'''

DUP_LINE = 5
DUP_ENTRY = "src/pkg/dup.py:%d" % DUP_LINE


def _write(root: Path, rel: str, body: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return path


def _tree(tmp_path: Path) -> Path:
    """A tree with one real duplicate, a clean sibling, and the exempt owner."""
    _write(tmp_path, "harness/evaluate.py", OWNER_SOURCE)
    _write(tmp_path, "src/pkg/__init__.py", "")
    _write(tmp_path, "src/pkg/dup.py", DUP_SOURCE)
    _write(tmp_path, "src/pkg/clean.py", "def sortino(returns):\n    return None\n")
    return tmp_path


def _rels(root: Path) -> list:
    return [os.path.relpath(p, root).replace(os.sep, "/") for p in iter_source_files(root)]


def test_guard_finds_a_banned_definition_in_a_temporary_fixture(tmp_path):
    root = _tree(tmp_path)
    found = find_second_implementations(root)
    assert found == [DUP_ENTRY]
    # 'path:line' shape, and the exempt owner is never reported.
    assert all(f.rsplit(":", 1)[1].isdigit() for f in found)
    assert not any(f.startswith("harness/evaluate.py") for f in found)


def test_guard_reports_every_banned_name_not_just_the_first(tmp_path):
    _write(tmp_path, "harness/evaluate.py", OWNER_SOURCE)
    _write(tmp_path, "src/pkg/dupes.py",
           "def max_drawdown(equity):\n    return 0.0\n\n\n"
           "def profit_factor(pnls):\n    return 1.0\n")
    assert find_second_implementations(tmp_path) == ["src/pkg/dupes.py:1", "src/pkg/dupes.py:5"]
    assert BANNED_NAMES == ("sharpe", "max_drawdown", "profit_factor")


def test_clean_tree_has_no_second_implementations(tmp_path):
    _write(tmp_path, "harness/evaluate.py", OWNER_SOURCE)
    _write(tmp_path, "src/pkg/metrics.py", "def sortino(returns):\n    return None\n")
    assert find_second_implementations(tmp_path) == []
    assert assert_single_source(tmp_path, OWNER_MODULE) is None


def test_failure_message_names_the_allowed_replacement(tmp_path):
    root = _tree(tmp_path)
    assert issubclass(SecondImplementationError, AssertionError)
    with pytest.raises(SecondImplementationError) as excinfo:
        assert_single_source(root, OWNER_MODULE)
    message = str(excinfo.value)
    assert OWNER_MODULE in message              # the allowed replacement is named ...
    assert "harness/evaluate.py" in message     # ... literally, as a path
    assert DUP_ENTRY in message                 # the offending duplicate is named
    assert "sharpe" in message                  # and so is the banned name


def test_custom_owner_exempts_that_module(tmp_path):
    # With the exemption pointed at the duplicate, the owner's copies become the offenders.
    root = _tree(tmp_path)
    assert find_second_implementations(root, owner="src/pkg/dup.py") == \
        ["harness/evaluate.py:1", "harness/evaluate.py:5", "harness/evaluate.py:9"]
    with pytest.raises(SecondImplementationError) as excinfo:
        assert_single_source(root, "src/pkg/dup.py")
    assert "src/pkg/dup.py" in str(excinfo.value)


def test_scanner_skips_pycache_and_venv(tmp_path):
    _write(tmp_path, "src/pkg/dup.py", DUP_SOURCE)
    _write(tmp_path, "src/pkg/__pycache__/dup.cpython-39.py", DUP_SOURCE)
    _write(tmp_path, "src/pkg/.venv/lib/site-packages/other/metrics.py", DUP_SOURCE)
    _write(tmp_path, ".venv/lib/python3.9/site-packages/vendored/metrics.py", DUP_SOURCE)
    rels = _rels(tmp_path)
    assert rels == ["src/pkg/dup.py"]                 # pruned, not merely unreported
    assert not any("__pycache__" in r for r in rels)
    assert not any(".venv" in r for r in rels)
    assert find_second_implementations(tmp_path) == [DUP_ENTRY]


def test_quoted_or_commented_definitions_are_not_definitions(tmp_path):
    # A definition inside a string literal (fixture text, docstring example) is not code, and a
    # commented-out definition is not code either: neither is a second implementation.
    _write(tmp_path, "harness/evaluate.py", OWNER_SOURCE)
    _write(tmp_path, "src/pkg/sample.py", '''\
"""Docs: the fleet owns def max_drawdown(equity) and def profit_factor(pnls)."""

EXAMPLE = "def sharpe(returns):\\n    return 1.0\\n"

# def sharpe(returns):
#     return 3.0
''')
    assert find_second_implementations(tmp_path) == []


def test_unparsable_module_is_still_scanned(tmp_path):
    # A guard must see a file it cannot parse; silently ignoring it would be a hole.
    _write(tmp_path, "harness/evaluate.py", OWNER_SOURCE)
    _write(tmp_path, "src/pkg/broken.py", "def profit_factor(pnls)\n    return 1.0\n")
    assert find_second_implementations(tmp_path) == ["src/pkg/broken.py:1"]


def test_scanner_is_not_vacuous_on_a_known_directory():
    files = iter_source_files(PACKAGE_DIR)
    assert len(files) > 10
    assert all(f.endswith(".py") for f in files)
    names = {os.path.basename(f) for f in files}
    assert {"core.py", "registry.py"} <= names


def test_scanner_really_reads_real_source(tmp_path):
    # No exemption at all: the owner's three real definitions must show up, which proves the
    # scanner parses live text rather than trivially returning [].
    found = find_second_implementations(HARNESS_DIR, owner="no/such/owner.py")
    assert len(found) >= 3
    assert sum(1 for f in found if f.startswith("evaluate.py:")) >= 3


def test_non_directory_root_is_rejected(tmp_path):
    missing = tmp_path / "nope"
    with pytest.raises(ConfigError):
        find_second_implementations(missing)
    with pytest.raises(ConfigError):
        iter_source_files(missing)
