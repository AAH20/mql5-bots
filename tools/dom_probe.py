#!/usr/bin/env python3
"""
Honest L6 readiness probe for the Depth-of-Market path.

WHAT THIS IS
------------
A READINESS probe, not a measurement. It answers one question -- *is the L6
Depth-of-Market path ready to be exercised?* -- by checking three facts that are
true or false ON DISK, and reporting them as structured data:

  1. ``recorder_source``  -- does ``mql5/DOM_Recorder.mq5`` exist?
  2. ``snapshot_files``   -- does at least one RECORDED snapshot file exist on disk?
  3. ``dom_package``      -- does the Python ``mql5bots.dom`` package import and
                             discover its sibling modules?

It then folds those three into a single ``ready_for_l6: bool`` plus a ``reason``
string naming exactly what is missing.

WHY IT MATTERS
--------------
Depth of Market is broadcast-only and is NOT available in the Strategy Tester
(MQL5 Programming for Traders, §6.2.1, p1136): the tester replays ticks/bars, never a
recorded book. Until a recorder has actually captured book history from a live or demo
connection there is NOTHING to replay, so the only honest readiness answer is False.

THE FABRICATION TRAP THIS AVOIDS
--------------------------------
When nothing has been recorded the probe must SAY SO PLAINLY. It must NEVER invent a
snapshot count, and it must never present "0 recordings" as though a measurement had
been taken: absence of data is reported as absence -- ``snapshot_files: []`` and
``snapshots_recorded: null`` (NOT MEASURED) -- never as the integer zero masquerading
as a result. A probe that answers "0 recordings" to "is there data?" reads as a
measurement and is exactly the defect class this fleet refuses. ``snapshots_recorded``
is an integer ONLY when files were actually opened and parsed, and is ``None`` (JSON
``null``) otherwise.

STANDALONE
----------
Bootstraps ``sys.path`` from its own ``__file__`` (like ``tools/package_includes.py``)
so ``python tools/dom_probe.py`` runs with NO ``PYTHONPATH`` and from any cwd. Imports
nothing outside the standard library and touches no network.

Exit codes: 0 = ready_for_l6 True; 1 = not ready. ``--json`` prints the report as JSON.

Usage:
    python tools/dom_probe.py
    python tools/dom_probe.py --json
    python tools/dom_probe.py --repo-root /some/tree --snapshot-dir /data/dom
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any, Dict, List, Optional, Sequence

# Bootstrap sys.path from __file__ so a direct `python tools/dom_probe.py` works with no
# PYTHONPATH and from any cwd. conftest.py does the same for the test suite; idempotent.
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (os.path.join(_ROOT, "src"), _ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

__all__ = ["probe", "find_snapshot_files", "probe_dom_package", "main",
           "DEFAULT_REPO_ROOT", "RECORDER_RELPATH", "SNAPSHOT_FIELDS"]

DEFAULT_REPO_ROOT = _ROOT

#: The recorder source the L6 gate requires, relative to the repo root (POSIX form in output).
RECORDER_RELPATH = os.path.join("mql5", "DOM_Recorder.mq5")

#: A recorded snapshot file is newline-delimited JSON (see ``mql5bots.dom.recorder``).
SNAPSHOT_SUFFIXES = (".jsonl",)

#: Every field a genuine recorded snapshot line must carry. A line lacking these is not a
#: snapshot; a file with no such line is not a recorded snapshot file.
SNAPSHOT_FIELDS = ("timestamp_ms", "symbol", "bids", "asks")

#: Directories pruned from the recursive walk -- never part of the shipped tree.
_PRUNE_DIRS = frozenset({"__pycache__", ".venv", ".git", ".pytest_cache", "node_modules"})


# --------------------------------------------------------------------------- snapshot scan


def _is_snapshot_line(text: str) -> bool:
    """True when a stripped line is a JSON object shaped like a DOM snapshot."""
    if not text:
        return False
    try:
        obj = json.loads(text)
    except (ValueError, TypeError):
        return False
    if not isinstance(obj, dict):
        return False
    return all(field in obj for field in SNAPSHOT_FIELDS)


def _count_snapshot_records(path: str) -> Optional[int]:
    """Number of valid snapshot records in *path*, or ``None`` when it holds none.

    ``None`` -- not ``0`` -- is returned for an empty, unrelated or unreadable file: such
    a file is NOT a recorded snapshot file, and reporting it as "0 snapshots" would turn
    an absence into a fabricated measurement.
    """
    valid = 0
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            for raw in fh:
                if _is_snapshot_line(raw.strip()):
                    valid += 1
    except OSError:
        return None
    return valid if valid > 0 else None


def _walk_jsonl(root: str) -> List[str]:
    """Every ``*.jsonl`` path under *root*, pruning build/VCS directories, sorted."""
    found: List[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in _PRUNE_DIRS)
        for name in sorted(filenames):
            if name.endswith(SNAPSHOT_SUFFIXES):
                found.append(os.path.join(dirpath, name))
    return sorted(found)


def find_snapshot_files(repo_root: str, snapshot_dirs: Optional[Sequence[str]] = None) -> List[str]:
    """Sorted paths of files that ACTUALLY contain recorded snapshots.

    With ``snapshot_dirs`` given, only those directories are inspected. Otherwise the whole
    *repo_root* tree is walked. A candidate that parses to zero snapshot records is dropped,
    so an empty or unrelated ``.jsonl`` can never make the probe report data.
    """
    if snapshot_dirs is None:
        candidates = _walk_jsonl(repo_root)
    else:
        candidates = []
        for d in snapshot_dirs:
            d = os.path.abspath(d)
            if not os.path.isdir(d):
                continue
            for name in sorted(os.listdir(d)):
                if name.endswith(SNAPSHOT_SUFFIXES):
                    candidates.append(os.path.join(d, name))
        candidates = sorted(set(candidates))
    return [p for p in candidates if _count_snapshot_records(p) is not None]


# --------------------------------------------------------------------------- dom package


def probe_dom_package() -> Dict[str, Any]:
    """Import ``mql5bots.dom`` and read back its discovered/failed sibling modules.

    A failure to import is RECORDED (never raised): the probe reports it, it does not die.
    """
    result: Dict[str, Any] = {"imported": False, "discovered": [], "failed": {}, "error": None}
    try:
        import importlib

        dom = importlib.import_module("mql5bots.dom")
    except Exception as exc:                              # noqa: BLE001 - recorded, not hidden
        result["error"] = "%s: %s" % (type(exc).__name__, exc)
        return result
    result["imported"] = True
    try:
        result["discovered"] = list(dom.discovered())
        result["failed"] = dict(dom.failed())
    except Exception as exc:                              # noqa: BLE001 - surface, never hide
        result["error"] = "%s: %s" % (type(exc).__name__, exc)
    return result


# --------------------------------------------------------------------------- the probe


def probe(repo_root: str = DEFAULT_REPO_ROOT,
          snapshot_dirs: Optional[Sequence[str]] = None) -> Dict[str, Any]:
    """Return the L6 Depth-of-Market readiness report as a plain dict.

    The three facts are computed from disk; the final ``ready_for_l6`` is True only when
    ALL of them hold. ``snapshots_recorded`` is ``None`` (NOT MEASURED) when no recorded
    snapshot file exists -- never the number zero.
    """
    repo_root = os.path.abspath(repo_root)
    recorder_path = os.path.join(repo_root, RECORDER_RELPATH)
    recorder_present = os.path.isfile(recorder_path)

    snapshot_files = find_snapshot_files(repo_root, snapshot_dirs)

    dom = probe_dom_package()

    # Count recordings ONLY from files that were opened and parsed. When no file exists this
    # stays None: "NOT MEASURED", never a fabricated 0.
    if snapshot_files:
        recorded: Optional[int] = sum(_count_snapshot_records(p) or 0 for p in snapshot_files)
    else:
        recorded = None

    missing: List[str] = []
    if not recorder_present:
        missing.append("recorder source %s not found" % RECORDER_RELPATH.replace(os.sep, "/"))
    if not snapshot_files:
        missing.append("no recorded snapshot files found on disk")
    if not dom["imported"]:
        missing.append("mql5bots.dom failed to import: %s" % dom["error"])

    ready = recorder_present and bool(snapshot_files) and bool(dom["imported"])

    if ready:
        reason = ("ready: %s present, %d recorded snapshot file(s) holding %d snapshot(s), "
                  "mql5bots.dom imports and discovered %d module(s)"
                  % (RECORDER_RELPATH.replace(os.sep, "/"), len(snapshot_files),
                     recorded, len(dom["discovered"])))
    else:
        reason = "not ready: " + "; ".join(missing)

    return {
        "recorder_source": {"path": recorder_path, "present": recorder_present},
        "snapshot_files": snapshot_files,
        "snapshots_recorded": recorded,
        "dom_package": dom,
        "ready_for_l6": ready,
        "reason": reason,
    }


# --------------------------------------------------------------------------- CLI


def _format_text(report: Dict[str, Any]) -> str:
    recorded = report["snapshots_recorded"]
    recorded_text = "NOT MEASURED (no data)" if recorded is None else str(recorded)
    files = report["snapshot_files"]
    files_text = ", ".join(files) if files else "none found"
    dom = report["dom_package"]
    dom_text = ("imports (%d module(s) discovered)"
                % len(dom["discovered"])) if dom["imported"] else "FAILED: %s" % dom["error"]
    lines = [
        "L6 Depth-of-Market readiness probe",
        "  recorder source   : %s (%s)" % (
            report["recorder_source"]["path"],
            "present" if report["recorder_source"]["present"] else "MISSING"),
        "  snapshot files    : %s" % files_text,
        "  snapshots recorded: %s" % recorded_text,
        "  mql5bots.dom      : %s" % dom_text,
        "  ready_for_l6      : %s" % report["ready_for_l6"],
        "  reason            : %s" % report["reason"],
    ]
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Honest L6 Depth-of-Market readiness probe (never fabricates a "
                    "snapshot count: no data is reported as no data).")
    parser.add_argument("--repo-root", default=DEFAULT_REPO_ROOT,
                        help="tree to inspect (default: this repository)")
    parser.add_argument("--snapshot-dir", action="append", dest="snapshot_dirs",
                        default=None, metavar="DIR",
                        help="directory to search for recorded snapshots (repeatable); "
                             "default: walk --repo-root")
    parser.add_argument("--json", action="store_true", help="emit the report as JSON")
    args = parser.parse_args(argv)

    report = probe(repo_root=args.repo_root, snapshot_dirs=args.snapshot_dirs)

    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print(_format_text(report))

    return 0 if report["ready_for_l6"] else 1


if __name__ == "__main__":
    sys.exit(main())
