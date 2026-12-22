"""
TDD contract for the standalone-tool guard.

THE DEFECT CLASS. Every script under ``tools/`` must run from a plain shell --
``python tools/<tool>.py`` with NO ``PYTHONPATH`` set. Three shipped tools previously crashed
with ``ModuleNotFoundError: No module named 'mql5bots'`` on exactly that invocation, because
they relied on the caller having ``PYTHONPATH`` exported (the way the wave habitually ran them)
instead of bootstrapping ``sys.path`` from their own ``__file__``. The failure is invisible to
anyone who runs with ``PYTHONPATH`` set, so the guard must remove ``PYTHONPATH`` first.

THE GUARD. It discovers every ``.py`` under ``tools/`` (never a hardcoded list), runs each with
``env -u PYTHONPATH``, and fails if the tool exits non-zero or prints a ``ModuleNotFoundError``
traceback. A tool that is green only because the environment was dirty is a broken deliverable.

Tests:
  * every discovered tool exits 0 with ``PYTHONPATH`` unset;
  * a synthetic fixture tool WITHOUT a bootstrap is detected as failing;
  * a fixture WITH a bootstrap passes (the mirror case, so the guard cannot "always fail");
  * discovery is non-vacuous (at least ``MIN_TOOLS_DISCOVERED`` tools found).
"""
from __future__ import annotations

import os
import subprocess
import sys
from typing import List, Optional

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS_DIR = os.path.join(REPO_ROOT, "tools")

# A discovery bug that returns [] or a single file would make "every tool passes" read as a
# green gate. This repo ships four standalone scripts under tools/; pin the floor.
MIN_TOOLS_DISCOVERED = 4

# The exact signature of the defect class: a tool that forgot its sys.path bootstrap cannot
# import the project's own modules once PYTHONPATH is gone.
DEFECT_MARKER = "ModuleNotFoundError"

# Execute the tool's module WITHOUT running its __main__ block, so a tool that does real work in
# main() (a full backtest, a network fetch) is still exercised for the ONLY property this guard
# is about: whether its top-level imports resolve with no PYTHONPATH.
#
# sys.path[0] is pinned to the tool's OWN directory -- exactly what ``python tools/<tool>.py``
# puts on the path -- so a repo-root cwd cannot mask a missing bootstrap by making a
# root-level package (harness/) importable.
#
# THE MODULE IS REGISTERED IN ``sys.modules`` BEFORE IT IS EXECUTED, and removed afterwards.
# ``exec_module`` alone does not register it, and an unregistered name breaks any module-level
# ``@dataclass`` whose annotations are strings (``from __future__ import annotations``): Python
# 3.9's ``dataclasses._is_type`` resolves a field's module through
# ``sys.modules.get(cls.__module__).__dict__``, finds ``None`` and raises
# ``AttributeError: 'NoneType' object has no attribute '__dict__'`` -- under this probe ONLY,
# while the same file runs fine as ``python tools/<tool>.py``. That is a false positive, and a
# guard that fails a standalone tool teaches units to reshape tools around it (two shipped tools
# carry comments doing exactly that) instead of the loader being repaired. Registration is what
# ``python <file>`` itself provides, so this makes the probe MORE faithful to the invocation it
# claims to model, not more lenient: the assertions below are untouched.
#
# The name is derived from the tool's own stem and popped in a ``finally``, so a registration
# cannot leak from one exec into anything else.
_IMPORT_PROBE = (
    "import importlib.util, os, sys\n"
    "tool = sys.argv[1]\n"
    "sys.path[0] = os.path.dirname(os.path.abspath(tool))\n"
    "name = 'standalone_probe_' + os.path.splitext(os.path.basename(tool))[0]\n"
    "spec = importlib.util.spec_from_file_location(name, tool)\n"
    "mod = importlib.util.module_from_spec(spec)\n"
    "sys.modules[name] = mod\n"
    "try:\n"
    "    spec.loader.exec_module(mod)\n"
    "finally:\n"
    "    sys.modules.pop(name, None)\n"
)


def discover_tools(tools_dir: str = TOOLS_DIR) -> List[str]:
    """Every ``.py`` under ``tools_dir`` (recursively), sorted. Never a hardcoded list."""
    found: List[str] = []
    for dirpath, dirnames, filenames in os.walk(tools_dir):
        dirnames[:] = sorted(d for d in dirnames if d != "__pycache__")
        for name in sorted(filenames):
            if name.endswith(".py") and not name.startswith("_"):
                found.append(os.path.join(dirpath, name))
    return sorted(found)


def _supports_help(tool_path: str) -> bool:
    """True when the tool parses arguments, so ``--help`` is a genuine no-op for it."""
    with open(tool_path, "r", encoding="utf-8", errors="replace") as fh:
        return "argparse" in fh.read()


def _tool_argv(tool_path: str) -> List[str]:
    """argv (after the interpreter) that exercises the tool's imports without side effects.

    An argparse tool answers ``--help`` and exits 0 before doing any work. A tool with NO
    argument parser must NOT receive ``--help``: it is parsed as a positional and the tool runs
    its real job -- ``check_mql5.py`` treats it as a path and exits 2, while
    ``backtest_fleet_real.py`` runs a full backtest. For those, exec the module without its
    ``__main__`` block.
    """
    if _supports_help(tool_path):
        return [tool_path, "--help"]
    return ["-c", _IMPORT_PROBE, tool_path]


def run_standalone(tool_path: str, timeout: int = 120) -> subprocess.CompletedProcess:
    """Run ``tool_path`` with ``PYTHONPATH`` removed from the environment entirely."""
    argv = ["env", "-u", "PYTHONPATH", sys.executable] + _tool_argv(tool_path)
    return subprocess.run(argv, capture_output=True, text=True, cwd=REPO_ROOT, timeout=timeout)


def standalone_failure(tool_path: str, timeout: int = 120) -> Optional[str]:
    """``None`` when the tool runs standalone; else a human-readable failure string.

    A failure is a non-zero exit OR a ``ModuleNotFoundError`` on the output -- the tool must
    be green on both counts, not merely exit 0 while a bootstrap is still missing.
    """
    proc = run_standalone(tool_path, timeout=timeout)
    output = (proc.stdout or "") + (proc.stderr or "")
    if proc.returncode != 0:
        return "exit %d: %s" % (proc.returncode, output.strip()[-400:])
    if DEFECT_MARKER in output:
        return "printed %s despite exit 0: %s" % (DEFECT_MARKER, output.strip()[-400:])
    return None


# --------------------------------------------------------------------------- the real tools


def test_every_discovered_tool_runs_standalone_without_pythonpath():
    """Each tool under tools/ must exit 0 with PYTHONPATH unset and print no defect marker."""
    tools = discover_tools()
    assert tools, "discovery found no tools; the guard would be vacuous"
    broken = {tool: msg for tool, msg in
              ((t, standalone_failure(t)) for t in tools) if msg}
    assert not broken, (
        "tool(s) do not run standalone with PYTHONPATH unset (missing sys.path bootstrap?):\n"
        + "\n".join("%s -> %s" % (t, m) for t, m in sorted(broken.items())))


def test_discovery_is_non_vacuous():
    """A guard that finds nothing must not read as a green gate."""
    tools = discover_tools()
    assert len(tools) >= MIN_TOOLS_DISCOVERED, (
        "discovered only %d tool(s) under tools/; expected at least %d: %r"
        % (len(tools), MIN_TOOLS_DISCOVERED, tools))


# --------------------------------------------------------------------------- synthetic fixtures

_NO_BOOTSTRAP = (
    "import mql5bots\n"
    "from mql5bots.core import Bar  # noqa: F401\n"
)

_WITH_BOOTSTRAP = (
    "import os, sys\n"
    "_ROOT = %r\n"
    "for _p in (os.path.join(_ROOT, 'src'), _ROOT):\n"
    "    if _p not in sys.path:\n"
    "        sys.path.insert(0, _p)\n"
    "import mql5bots\n"
    "from mql5bots.core import Bar  # noqa: F401\n"
)


def _write_fixture(directory, name: str, source: str) -> str:
    path = os.path.join(str(directory), name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(source)
    return path


def test_a_fixture_without_a_bootstrap_is_detected_as_failing(tmp_path):
    """The guard has teeth: a tool with no sys.path bootstrap must be reported as failing."""
    tool = _write_fixture(tmp_path, "no_bootstrap_tool.py", _NO_BOOTSTRAP)
    assert standalone_failure(tool) is not None, \
        "a tool with no sys.path bootstrap was reported as standalone"
    proc = run_standalone(tool)
    output = (proc.stdout or "") + (proc.stderr or "")
    assert proc.returncode != 0
    assert DEFECT_MARKER in output, output
    assert "mql5bots" in output, output


def test_a_fixture_with_a_bootstrap_passes(tmp_path):
    """The mirror case: the guard must not be 'always fail'."""
    tool = _write_fixture(tmp_path, "bootstrapped_tool.py", _WITH_BOOTSTRAP % REPO_ROOT)
    assert standalone_failure(tool) is None, \
        "a tool that bootstraps sys.path was reported as failing"
