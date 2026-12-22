"""
TDD contract for the L6 Depth-of-Market readiness probe (``tools/dom_probe.py``).

WHAT IS PINNED HERE
-------------------
The probe answers "is the L6 DOM path ready?" from three facts on disk -- the recorder
source ``mql5/DOM_Recorder.mq5``, at least one recorded snapshot file, and a working
``mql5bots.dom`` import. The load-bearing property is HONESTY: when nothing has been
recorded the probe must say so plainly, and it must NEVER turn "no data" into the number
zero presented as a measurement.

Tests:
  * a temp tree with no recorder is NOT ready, and the reason names what is missing;
  * a temp tree with the recorder AND a synthetic snapshot flips ready;
  * the probe is not a hardcoded constant -- two different temp trees give different
    reports;
  * absent data is reported as ``snapshots_recorded: null`` and ``snapshot_files: []``,
    never as ``0``;
  * an empty / unrelated ``.jsonl`` never counts as data;
  * the CLI runs standalone under ``env -u PYTHONPATH``.

Written before the implementation.
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from typing import Any, Dict, List

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(REPO, "tools", "dom_probe.py")

# A genuine recorded snapshot line (shape per mql5bots.dom.recorder).
SNAPSHOT_LINE = ('{"timestamp_ms":1760000000000,"symbol":"EURUSD",'
                 '"bids":[[1.10000,2.0]],"asks":[[1.10010,1.5]]}')


def _load_probe() -> Any:
    """Import tools/dom_probe.py as a module without polluting sys.path with tools/."""
    spec = importlib.util.spec_from_file_location("dom_probe_under_test", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # runs the module's own sys.path bootstrap
    return mod


probe_mod = _load_probe()


def _make_tree(root, with_recorder: bool = False, with_snapshot: bool = False) -> None:
    """Build a throwaway repo tree: optionally the recorder source and a snapshot file."""
    if with_recorder:
        mql5 = root / "mql5"
        mql5.mkdir(parents=True, exist_ok=True)
        (mql5 / "DOM_Recorder.mq5").write_text("// synthetic recorder\n", encoding="utf-8")
    if with_snapshot:
        dom_dir = root / "out" / "dom"
        dom_dir.mkdir(parents=True, exist_ok=True)
        (dom_dir / "book.jsonl").write_text(SNAPSHOT_LINE + "\n", encoding="utf-8")


# --------------------------------------------------------------------- not ready / reason


def test_a_tree_with_no_recorder_is_not_ready_and_names_what_is_missing(tmp_path):
    report = probe_mod.probe(repo_root=str(tmp_path))

    assert report["ready_for_l6"] is False
    assert report["recorder_source"]["present"] is False
    reason = report["reason"]
    assert "DOM_Recorder.mq5" in reason, "the reason must name the missing recorder: %r" % reason
    assert "no recorded snapshot" in reason.lower(), \
        "the reason must name the missing snapshot data: %r" % reason


def test_an_imported_dom_package_is_reported_even_when_files_are_missing(tmp_path):
    """The dom-package fact is independent of the temp tree; it is the real package."""
    report = probe_mod.probe(repo_root=str(tmp_path))
    assert report["dom_package"]["imported"] is True, report["dom_package"]
    assert len(report["dom_package"]["discovered"]) >= 4, report["dom_package"]


# --------------------------------------------------------------------- flips ready


def test_recorder_plus_a_synthetic_snapshot_flips_ready(tmp_path):
    _make_tree(tmp_path, with_recorder=True, with_snapshot=True)

    report = probe_mod.probe(repo_root=str(tmp_path))

    assert report["recorder_source"]["present"] is True
    assert report["snapshot_files"], "the synthetic snapshot must be found: %r" % report
    assert report["dom_package"]["imported"] is True
    assert report["ready_for_l6"] is True, report["reason"]
    assert report["snapshots_recorded"] == 1


def test_ready_reason_is_affirmative(tmp_path):
    _make_tree(tmp_path, with_recorder=True, with_snapshot=True)
    reason = probe_mod.probe(repo_root=str(tmp_path))["reason"]
    assert reason.lower().startswith("ready"), reason
    assert "not ready" not in reason.lower(), reason


# --------------------------------------------------------------------- not a constant


def test_probe_is_not_a_hardcoded_constant(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    ready = tmp_path / "ready"
    ready.mkdir()
    _make_tree(ready, with_recorder=True, with_snapshot=True)

    not_ready = probe_mod.probe(repo_root=str(empty))
    is_ready = probe_mod.probe(repo_root=str(ready))

    assert not_ready != is_ready, "two different trees produced the same report"
    assert not_ready["ready_for_l6"] is False
    assert is_ready["ready_for_l6"] is True


# --------------------------------------------------------------------- no-data honesty


def test_absent_data_is_null_not_a_zero_measurement(tmp_path):
    """The core refusal: 'no data' must never become 0 recordings-as-a-measurement."""
    report = probe_mod.probe(repo_root=str(tmp_path))

    assert report["snapshots_recorded"] is None, \
        "no data must be NOT MEASURED (null), not a number: %r" % report["snapshots_recorded"]
    assert report["snapshot_files"] == []
    assert report["ready_for_l6"] is False

    # The serialised form must not smuggle a 0 in as a recording total either.
    as_json = json.loads(json.dumps(report))
    assert as_json["snapshots_recorded"] is None
    assert as_json["snapshot_files"] == []


def test_an_empty_or_unrelated_jsonl_never_counts_as_data(tmp_path):
    _make_tree(tmp_path, with_recorder=True)  # recorder present, but no real snapshots
    dom_dir = tmp_path / "out" / "dom"
    dom_dir.mkdir(parents=True, exist_ok=True)
    (dom_dir / "empty.jsonl").write_text("", encoding="utf-8")
    (dom_dir / "unrelated.jsonl").write_text('{"hello":"world"}\n', encoding="utf-8")

    report = probe_mod.probe(repo_root=str(tmp_path))

    assert report["snapshot_files"] == [], report["snapshot_files"]
    assert report["snapshots_recorded"] is None
    assert report["ready_for_l6"] is False, \
        "an empty/unrelated file must not flip readiness"


def test_recorder_without_snapshots_is_still_not_ready(tmp_path):
    _make_tree(tmp_path, with_recorder=True)
    report = probe_mod.probe(repo_root=str(tmp_path))
    assert report["recorder_source"]["present"] is True
    assert report["ready_for_l6"] is False
    assert "no recorded snapshot" in report["reason"].lower()


# --------------------------------------------------------------------- standalone CLI


def _run_cli(args: List[str]) -> "subprocess.CompletedProcess[str]":
    argv = ["env", "-u", "PYTHONPATH", sys.executable, TOOL] + list(args)
    return subprocess.run(argv, capture_output=True, text=True, cwd=REPO, timeout=120)


def test_cli_runs_standalone_without_pythonpath(tmp_path):
    _make_tree(tmp_path, with_recorder=True, with_snapshot=True)

    proc = _run_cli(["--repo-root", str(tmp_path), "--json"])

    combined = (proc.stdout or "") + (proc.stderr or "")
    assert "ModuleNotFoundError" not in combined, combined
    assert proc.returncode == 0, (proc.returncode, combined)
    report = json.loads(proc.stdout)
    assert report["ready_for_l6"] is True
    assert report["dom_package"]["imported"] is True


def test_cli_exits_nonzero_when_not_ready(tmp_path):
    proc = _run_cli(["--repo-root", str(tmp_path), "--json"])

    combined = (proc.stdout or "") + (proc.stderr or "")
    assert "ModuleNotFoundError" not in combined, combined
    assert proc.returncode != 0, combined
    report = json.loads(proc.stdout)
    assert report["ready_for_l6"] is False
    assert report["snapshots_recorded"] is None
