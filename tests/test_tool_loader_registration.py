"""TDD contract for the loader the standalone-tool guard uses.

THE DEFECT. ``tests/test_tools_standalone.py`` executes each tool with

    spec = importlib.util.spec_from_file_location("standalone_probe", tool)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

and never registers ``mod`` in ``sys.modules``. For most modules that is invisible. Under
``from __future__ import annotations`` every annotation becomes a STRING, and Python 3.9's
``dataclasses._is_type`` resolves a field's module through ``sys.modules.get(cls.__module__)`` --
which is ``None`` for a name that was never registered. A module-level ``@dataclass`` therefore
raises ``AttributeError: 'NoneType' object has no attribute '__dict__'`` at import, under the
guard ONLY. The same file runs perfectly as ``python tools/<tool>.py``.

A false positive in a guard is the same class of defect as a missed one: it teaches the next unit
to reshape its tool around the guard (two shipped tools already carry comments explaining that
they avoid ``@dataclass`` / avoid ``from __future__ import annotations`` for exactly this reason)
instead of the guard being repaired. So these tests pin the LOADER CONTRACT:

  * a tool declaring a module-level ``@dataclass`` under PEP 563 imports cleanly through the
    guard, and the same file proves it runs as a plain script (the mirror case -- the failure was
    the loader, not the tool);
  * the probe REGISTERS the module in ``sys.modules`` before executing it, and REMOVES it
    afterwards, so nothing leaks between tools;
  * the guard still REFUSES a synthetic tool that genuinely needs ``PYTHONPATH`` -- including one
    that also carries a dataclass, where the refusal must name the missing package rather than
    being masked by the ``AttributeError``.

Not weakened, not skipped, no allowlist: these tests only add what the loader must do.
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
GUARD_PATH = os.path.join(HERE, "test_tools_standalone.py")


def _guard():
    """The guard module itself, loaded by path so this file depends on nothing implicit."""
    spec = importlib.util.spec_from_file_location("x1_guard_under_test", GUARD_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    finally:
        sys.modules.pop(spec.name, None)
    return module


guard = _guard()


def _write(directory, name: str, source: str) -> str:
    path = os.path.join(str(directory), name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(source)
    return path


# A module-level frozen dataclass under PEP 563 annotations: the exact construct that raised.
_DATACLASS_TOOL = '''\
"""Fixture: a module-level @dataclass declared under `from __future__ import annotations`."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass(frozen=True)
class Member:
    """One book: a label and its per-session net series."""

    label: str
    net: Tuple[float, ...]
    note: Optional[str] = None

    @property
    def n_sessions(self) -> int:
        return len(self.net)


def summary() -> str:
    return "%s/%d" % (Member("a", (0.01, -0.02)).label, Member("a", (0.01, -0.02)).n_sessions)


if __name__ == "__main__":
    print(summary())
'''

# Registration is observable from INSIDE the module (import time) and, for cleanup, at process
# exit -- `atexit` runs after the probe's own `finally`, so it sees what the loader left behind.
_REGISTRATION_TOOL = '''\
"""Fixture: reports whether the loader registered this module before executing it."""
import atexit
import sys

_NAME = __name__
_ENTRY = sys.modules.get(_NAME)
print("REGISTERED_AT_IMPORT=%r" % (_ENTRY is not None))
print("IDENTITY_OK=%r" % (_ENTRY is not None and _ENTRY.__name__ == _NAME))
atexit.register(
    lambda: sys.stdout.write("STILL_REGISTERED_AT_EXIT=%r\\n" % (_NAME in sys.modules))
)
'''

# A genuine offender: no sys.path bootstrap, so `mql5bots` cannot be imported with PYTHONPATH
# unset. It ALSO carries the dataclass construct, so if the loader repair merely suppressed the
# AttributeError instead of fixing it, this tool would come back clean and the guard would have
# lost its teeth.
_NON_STANDALONE_WITH_DATACLASS = '''\
"""Fixture: needs PYTHONPATH (no bootstrap) AND declares a module-level dataclass."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

import mql5bots
from mql5bots.core import Bar  # noqa: F401


@dataclass(frozen=True)
class Row:
    label: str
    values: Tuple[float, ...]
'''


# ------------------------------------------------------------------- the false positive, repaired


def test_a_module_level_dataclass_tool_imports_through_the_guard(tmp_path):
    """RED before the loader fix: AttributeError from dataclass at import, not a real defect."""
    tool = _write(tmp_path, "dataclass_tool.py", _DATACLASS_TOOL)
    failure = guard.standalone_failure(tool)
    assert failure is None, (
        "a tool declaring a module-level @dataclass under PEP 563 was reported as non-standalone "
        "even though it runs as a plain script: %s" % failure)


def test_the_same_dataclass_tool_runs_as_a_plain_script(tmp_path):
    """The mirror case: the fixture is genuinely standalone, so the guard's verdict was false."""
    tool = _write(tmp_path, "dataclass_tool_script.py", _DATACLASS_TOOL)
    proc = subprocess.run(["env", "-u", "PYTHONPATH", sys.executable, tool],
                          capture_output=True, text=True, cwd=str(tmp_path), timeout=120)
    assert proc.returncode == 0, proc.stderr
    assert "a/2" in (proc.stdout or ""), proc.stdout


# ------------------------------------------------------------------- the loader contract itself


def test_the_probe_registers_the_module_in_sys_modules_before_executing_it(tmp_path):
    """Dataclass resolution requires the module to be findable by its own ``__module__``."""
    tool = _write(tmp_path, "registration_tool.py", _REGISTRATION_TOOL)
    proc = guard.run_standalone(tool)
    output = (proc.stdout or "") + (proc.stderr or "")
    assert proc.returncode == 0, output
    assert "REGISTERED_AT_IMPORT=True" in output, output
    assert "IDENTITY_OK=True" in output, output


def test_the_probe_removes_the_module_after_executing_it(tmp_path):
    """Nothing may leak between tools: the registration is scoped to one exec."""
    tool = _write(tmp_path, "cleanup_tool.py", _REGISTRATION_TOOL)
    proc = guard.run_standalone(tool)
    output = (proc.stdout or "") + (proc.stderr or "")
    assert proc.returncode == 0, output
    assert "STILL_REGISTERED_AT_EXIT=False" in output, output


# ------------------------------------------------------------------- the guard still has teeth


def test_a_non_standalone_tool_carrying_a_dataclass_is_still_refused(tmp_path):
    """The repair must not have masked the defect class it exists to catch.

    This fixture needs ``PYTHONPATH`` AND declares a dataclass. The guard must fail it, and the
    reported reason must be the missing package -- not the ``AttributeError`` the loader used to
    raise, which would mean the offending tool slipped past on a different exception.
    """
    tool = _write(tmp_path, "non_standalone_dataclass_tool.py", _NON_STANDALONE_WITH_DATACLASS)
    failure = guard.standalone_failure(tool)
    assert failure is not None, "a tool requiring PYTHONPATH was reported as standalone"
    proc = guard.run_standalone(tool)
    output = (proc.stdout or "") + (proc.stderr or "")
    assert proc.returncode != 0, output
    assert guard.DEFECT_MARKER in output, output
    assert "mql5bots" in output, output
    assert "NoneType" not in output, (
        "the refusal came from the loader rather than from the tool's own missing bootstrap: %s"
        % output)
