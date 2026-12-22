"""
TDD contract for the sabotage harness: proof that a test suite has teeth.

A green suite is not evidence that it CAN go red. An assertion that has never been seen
failing is indistinguishable from one that asserts nothing. sabotage() makes the question
empirical: it mutates ONE source file, runs the suite, and reports whether the mutation was
DETECTED or SURVIVED. A surviving mutation is a FINDING about the suite, not a null result.

Every fixture is written inside a `with` block: pytest.ini sets `filterwarnings = error`, so a
leaked file handle (ResourceWarning) fails this suite — strict warnings catching sloppy test
code is the point.

The fixture mutation is deliberately the SAME byte size (0.01 -> 0.99) and runs in the SAME
second as the pre-mutation import. CPython validates a cached .pyc by (source mtime seconds,
source size), so without purging __pycache__ the suite would silently run the OLD code and the
mutation would look undetected. The green fixture run below creates exactly that stale .pyc.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from harness.sabotage import sabotage

WIDGET = """\
# INVARIANT: risk cap
MAX_RISK_PER_TRADE = 0.01
"""

# find_text, replace_text — same byte size on purpose (the stale-.pyc trap).
MUTATE_SAME_SIZE = ("MAX_RISK_PER_TRADE = 0.01", "MAX_RISK_PER_TRADE = 0.99")

TEST_WIDGET = """\
import widget


def test_risk_cap_is_bounded():
    assert widget.MAX_RISK_PER_TRADE <= 0.01
"""

FIXTURE_INI = "[pytest]\n"


def _write(directory: str, name: str, content: str) -> str:
    path = os.path.join(directory, name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(content)
    return path


def _fixture(directory: str) -> None:
    _write(directory, "widget.py", WIDGET)
    _write(directory, "test_widget.py", TEST_WIDGET)
    _write(directory, "pytest.ini", FIXTURE_INI)


def _command():
    return [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "test_widget.py"]


def _env(directory: str) -> dict:
    """Force bytecode INSIDE the fixture so the stale-.pyc precondition is host-independent.

    Apple's Python redirects .pyc to ~/Library/Caches/com.apple.python, so no __pycache__
    ever appears in the working directory and the purge below would target nothing — the
    test would be red AND vacuous. PYTHONPYCACHEPREFIX pins the cache under `directory`.
    """
    return dict(os.environ, PYTHONPYCACHEPREFIX=os.path.join(directory, "__pycache__"))


def _green(directory: str) -> None:
    """Run the fixture suite untouched: it must be green AND leave a stale .pyc behind."""
    proc = subprocess.run(_command(), cwd=directory, env=_env(directory), stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True)
    assert proc.returncode == 0, proc.stdout
    assert os.path.isdir(os.path.join(directory, "__pycache__")), "no .pyc to be stale"


def test_sabotaging_a_known_invariant_turns_the_fixture_suite_red():
    with tempfile.TemporaryDirectory() as d:
        _fixture(d)
        _green(d)
        res = sabotage(d, "widget.py", MUTATE_SAME_SIZE[0], MUTATE_SAME_SIZE[1], _command(),
                       env=_env(d))
        assert res["failed_as_expected"] is True
        assert res["returncode"] != 0
        assert "FAILED" in res["stdout_tail"]


def test_the_file_is_byte_identical_after_restore():
    with tempfile.TemporaryDirectory() as d:
        _fixture(d)
        path = os.path.join(d, "widget.py")
        with open(path, "rb") as fh:
            before = fh.read()
        _green(d)
        res = sabotage(d, "widget.py", MUTATE_SAME_SIZE[0], MUTATE_SAME_SIZE[1], _command(),
                       env=_env(d))
        with open(path, "rb") as fh:
            after = fh.read()
        assert after == before
        assert res["restored"] is True


def test_a_mutation_that_changes_nothing_reports_not_failed():
    """find_text absent -> nothing is mutated -> the suite cannot be shown to have teeth."""
    with tempfile.TemporaryDirectory() as d:
        _fixture(d)
        _green(d)
        res = sabotage(d, "widget.py", "THIS_TEXT_IS_NOT_IN_THE_FILE", "anything", _command(),
                       env=_env(d))
        assert res["failed_as_expected"] is False
        assert res["applied"] is False


def test_a_surviving_mutation_is_a_finding_not_a_null_result():
    """A real textual change the suite does not detect SURVIVES: reported, never a pass."""
    with tempfile.TemporaryDirectory() as d:
        _fixture(d)
        _green(d)
        res = sabotage(d, "widget.py", "# INVARIANT: risk cap",
                       "# INVARIANT: risk cap (mutated)", _command(), env=_env(d))
        assert res["applied"] is True
        assert res["failed_as_expected"] is False
        assert res["returncode"] == 0


def test_an_import_error_is_not_counted_as_a_detected_failure():
    """A mutation that breaks the module at import time is a collection error, not teeth."""
    with tempfile.TemporaryDirectory() as d:
        _fixture(d)
        _green(d)
        res = sabotage(d, "widget.py", "MAX_RISK_PER_TRADE = 0.01",
                       "MAX_RISK_PER_TRADE = ", _command(), env=_env(d))
        assert res["returncode"] != 0
        assert res["failed_as_expected"] is False


def test_pycache_is_cleared_after_the_run():
    with tempfile.TemporaryDirectory() as d:
        _fixture(d)
        _green(d)
        assert list(Path(d).rglob("__pycache__")), "precondition: a stale .pyc exists"
        res = sabotage(d, "widget.py", MUTATE_SAME_SIZE[0], MUTATE_SAME_SIZE[1], _command(),
                       env=_env(d))
        assert list(Path(d).rglob("__pycache__")) == [], "stale bytecode must be purged"
        assert res["pycache_cleared"] >= 1
