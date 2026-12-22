"""Pin the canonical test invocation.

Why this test exists: the suite's result depends on the interpreter AND on an
inherited `PYTHONPATH` that the host session exports. Measured, on one and the
same tree:

    /usr/bin/python3 -m pytest                         -> CRASH (ImportError: TypeAlias)
    env -u PYTHONPATH /usr/bin/python3 -m pytest       -> 2304 passed, 6 skipped, 1 xfailed
    env -u PYTHONPATH .venv/bin/python -m pytest       -> 7 failed, 2297 passed

A green bar that depends on which interpreter you happen to invoke is not a
green bar. These tests keep the one command from drifting.
"""

from __future__ import annotations

import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(rel: str) -> str:
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def test_makefile_pins_the_canonical_test_target() -> None:
    """`make test` must exist and must carry BOTH load-bearing parts."""
    mk = _read("Makefile")
    assert re.search(r"^test:", mk, re.M), "Makefile must define a `test:` target"
    # the target's recipe (the indented lines after `test:`)
    recipe = mk.split("test:", 1)[1].split("\n\n", 1)[0]
    assert "env -u PYTHONPATH" in recipe, (
        "the test target must strip PYTHONPATH; without it /usr/bin/python3 crashes "
        "at collection on the host's Python-3.14 PYTHONPATH"
    )
    assert "/usr/bin/python3" in recipe, (
        "the test target must use /usr/bin/python3; the repo venv is 3.12 where "
        "filterwarnings=error promotes a deprecation to a failure"
    )
    assert "-m pytest" in recipe


def test_testing_doc_records_all_three_invocations() -> None:
    """The doc must carry the measured evidence, not just the rule."""
    doc = _read("docs/TESTING.md")
    assert "env -u PYTHONPATH" in doc
    assert "2304 passed" in doc, "the authoritative count must be recorded"
    assert "TypeAlias" in doc, "the crash mode must be named so it is recognisable"
    assert "addopts" in doc, "the weaker-gate warning must be present"


def test_pytest_ini_still_forbids_quiet_mode() -> None:
    """`-q` suppresses the summary line, so anything reading the count sees zero."""
    ini = _read("pytest.ini")
    assert "filterwarnings" in ini and "error" in ini
    addopts = re.search(r"^addopts\s*=\s*(.+)$", ini, re.M)
    assert addopts is not None
    assert "-q" not in addopts.group(1).split(), (
        "pytest.ini must not carry -q: it suppresses the summary line entirely"
    )
