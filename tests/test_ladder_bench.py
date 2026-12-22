"""
Tests for the product-ladder probe (harness/ladder_bench.py).

Written FIRST (TDD iron law): the module does not exist yet, so the import below fails RED.

The ladder's governing rule is that a level is sellable only when the artifact behind it
exists. These tests pin the honesty property: a level whose backing directory is absent must
report available=False with the missing path named, and the two gated levels (L7/L8) must be
reported as roadmap_gated and NEVER as available.
"""
from __future__ import annotations

import inspect
import os

import harness.ladder_bench as ladder_bench
from harness.ladder_bench import LEVELS, ROADMAP_GATED_LEVELS, probe_levels

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Module names that would mean the probe reached outside the process. The probe must be a
# pure filesystem/import inspection.
_BANNED = ("socket", "urllib", "requests", "http.client", "subprocess")


def test_l7_and_l8_are_roadmap_gated_and_never_available():
    status = probe_levels(REPO_ROOT)
    for level in ("L7", "L8"):
        entry = status[level]
        assert entry["status"] == "roadmap_gated"
        assert entry["available"] is False
        assert entry["status"] != "available"


def test_gated_levels_are_gated_even_on_an_empty_root():
    # A gate is a roadmap decision, not a filesystem fact: it holds regardless of what exists.
    assert ROADMAP_GATED_LEVELS == frozenset({"L7", "L8"})
    status = probe_levels("/nonexistent-repo-root-xyz")
    for level in ("L7", "L8"):
        assert status[level]["status"] == "roadmap_gated"
        assert status[level]["available"] is False


def test_missing_directory_reports_unavailable_with_the_path_named(tmp_path):
    # An empty root: nothing exists, so the concrete levels are unavailable and name their path.
    status = probe_levels(str(tmp_path))
    l1 = status["L1"]
    assert l1["available"] is False
    assert "src/mql5bots/panel" in l1["missing"]
    # L6's DOM recorder is a distinct directory that must be named when absent.
    assert "src/mql5bots/dom" in status["L6"]["missing"]
    # L3's includes live at mql5/include/ (MetaEditor resolves includes relative to
    # the terminal's MQL5 folder). The expectation here previously pinned a bare
    # "include", which is not where the artifact lives — the test encoded the same
    # false negative the probe had.
    assert "mql5" in status["L3"]["missing"]
    assert "mql5/include" in status["L3"]["missing"]


def test_present_artifact_flips_a_level_to_available(tmp_path):
    # Materialise only the L5 evidence package; that level must flip to available.
    ev = tmp_path / "src" / "mql5bots" / "evidence"
    ev.mkdir(parents=True)
    (ev / "__init__.py").write_text("", encoding="utf-8")
    status = probe_levels(str(tmp_path))
    assert status["L5"]["available"] is True
    assert status["L5"]["missing"] == []
    assert status["L5"]["status"] == "available"
    # A level with no artifact stays unavailable and names what it needs.
    assert status["L6"]["available"] is False
    assert status["L6"]["missing"] == ["src/mql5bots/dom"]


def test_l4_harness_is_available_and_exposes_its_functions():
    # Grounded in the real repo: harness/evaluate.py defines both functions.
    status = probe_levels(REPO_ROOT)
    assert status["L4"]["available"] is True
    assert status["L4"]["missing"] == []


def test_l5_evidence_package_is_present_in_the_real_repo():
    status = probe_levels(REPO_ROOT)
    assert status["L5"]["available"] is True


def test_probe_covers_the_whole_ladder_non_vacuously():
    status = probe_levels(REPO_ROOT)
    # Non-vacuity: probing fewer than 6 levels would prove nothing about the ladder.
    assert len(status) >= 6
    assert set(status) == set(LEVELS)
    assert len(LEVELS) == 8
    for entry in status.values():
        assert {"available", "status", "missing"}.issubset(entry)
        assert isinstance(entry["available"], bool)
        assert isinstance(entry["missing"], list)


def test_probe_is_hermetic_uses_os_path_and_importlib():
    src = inspect.getsource(ladder_bench)
    assert "os.path" in src
    assert "importlib" in src
    for banned in _BANNED:
        assert banned not in src
