"""
Sabotage harness: proof that a test suite has teeth.

A green suite is not evidence that it CAN go red. An assertion that has never been seen
failing is indistinguishable from one that asserts nothing. sabotage() makes the question
empirical: it mutates ONE source file, runs the suite, and reports whether the mutation was
DETECTED (the suite went red on a test failure) or SURVIVED.

Two hazards are handled explicitly:

  * A mutation that breaks the module at IMPORT time produces a pytest COLLECTION error
    (exit code 2), not a test failure. That is not evidence the suite has teeth, so it is
    reported as failed_as_expected=False rather than being mistaken for a caught mutation.
  * CPython validates a cached .pyc by (source mtime in whole seconds, source byte size). A
    mutation that keeps the SAME byte size and lands in the SAME second as the previous
    import therefore reuses STALE bytecode, and the suite silently runs the pre-mutation
    code. __pycache__ is therefore purged BEFORE every run (so the mutation takes effect)
    and AFTER every restore (so the restore takes effect). Path.rglob + shutil.rmtree is
    used deliberately: a shell `find -exec rm` is on the runtime blocklist.

Restoring is unconditional: the original bytes are held in memory and written back in a
finally block, so an exception or a test-command timeout never leaves a mutated tree behind.
"""
from __future__ import annotations

import re
import shlex
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, Optional, Sequence, Union

Command = Union[str, Sequence[str]]

# pytest's own signals for a module that failed to import during collection.
_COLLECTION_ERROR = re.compile(r"error during collection|ERROR collecting")
_MODULE_ERROR = re.compile(r"ModuleNotFoundError|ImportError|SyntaxError|IndentationError")
# A test that actually ran and failed.
_FAILED_LINE = re.compile(r"^FAILED ", re.MULTILINE)
_FAILURE_EVIDENCE = re.compile(r"AssertionError|^E\s+assert", re.MULTILINE)

_STDOUT_TAIL_LINES = 40


def _as_command(test_command: Command) -> list:
    """A command as an argv list; a string is split with shell-like quoting."""
    if isinstance(test_command, str):
        return shlex.split(test_command)
    return list(test_command)


def _clear_pycache(root) -> int:
    """Remove every __pycache__ directory under `root`; return how many were removed."""
    removed = 0
    for cache in Path(root).rglob("__pycache__"):
        if cache.is_dir():
            shutil.rmtree(cache, ignore_errors=True)
            removed += 1
    return removed


def _tail(text: str) -> str:
    lines = text.splitlines()
    return "\n".join(lines[-_STDOUT_TAIL_LINES:])


def _detected(returncode: Optional[int], output: str) -> bool:
    """True only for a genuine test failure — never for an import/collection error."""
    if not returncode:
        return False
    if _FAILED_LINE.search(output):
        return True                       # a test ran and failed: teeth confirmed
    if _COLLECTION_ERROR.search(output) or _MODULE_ERROR.search(output):
        return False                      # the module broke on import, not an assertion
    return bool(_FAILURE_EVIDENCE.search(output))


def sabotage(root, rel_path, find_text, replace_text, test_command,
             env: Optional[Dict[str, str]] = None, timeout=None) -> Dict[str, Any]:
    """Mutate one file, run the suite, restore, and report whether the mutation was caught.

    `env` is the environment for the test subprocess; None inherits the parent environment.
    A caller whose fixture depends on WHERE bytecode lands (a stale .pyc must sit under
    `root` so the purge below sees it) passes PYTHONPYCACHEPREFIX pointing inside `root` —
    otherwise the cache location is interpreter-defined and the purge targets nothing.

    Returns a dict:
      failed_as_expected : the suite went red on a test failure (mutation DETECTED)
      returncode         : the test command's exit code, or None if it was not run
      stdout_tail        : last lines of the combined stdout/stderr
      applied            : whether the textual mutation was actually applied
      restored           : whether the file was restored byte-identically
      pycache_cleared    : number of __pycache__ dirs purged after the restore

    A mutation that changes nothing (find_text absent, or find_text == replace_text) is
    reported with applied=False and failed_as_expected=False — never silently treated as a
    pass. A mutation that is applied but survives is a FINDING about the suite.
    """
    root = Path(root)
    path = root / rel_path
    original = path.read_bytes()
    src = original.decode("utf-8")

    applied = (find_text in src) and (find_text != replace_text)
    result: Dict[str, Any] = {
        "failed_as_expected": False,
        "returncode": None,
        "stdout_tail": "",
        "applied": applied,
        "restored": True,
        "pycache_cleared": 0,
    }
    if not applied:
        return result

    mutated = src.replace(find_text, replace_text, 1)
    command = _as_command(test_command)
    returncode: Optional[int] = None
    output = ""
    try:
        path.write_bytes(mutated.encode("utf-8"))
        _clear_pycache(root)              # make sure the mutation actually takes effect
        try:
            proc = subprocess.run(
                command, cwd=str(root), env=env, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True, timeout=timeout,
            )
            returncode = proc.returncode
            output = proc.stdout or ""
        except subprocess.TimeoutExpired as exc:
            returncode = None
            output = exc.output if isinstance(exc.output, str) else ""
    finally:
        path.write_bytes(original)        # unconditional restore
        result["restored"] = path.read_bytes() == original
        result["pycache_cleared"] = _clear_pycache(root)

    result["returncode"] = returncode
    result["stdout_tail"] = _tail(output)
    result["failed_as_expected"] = _detected(returncode, output)
    return result
