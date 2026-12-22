"""
TDD contract for the suite's own health baseline store.

IRON LAW: this file was written BEFORE harness/baseline_store.py existed. The first run failed
at import with ModuleNotFoundError — that is the recorded RED step.

The non-negotiable rule under test: an ABSENT baseline file means there is no measurement, so
load_baseline returns None. It must never fabricate an empty dict or a dict of zeros — a gate
that reads a fabricated baseline would compare a real run against a fiction. The other rules:
JSON is written with sort_keys so the baseline diffs cleanly, diff reports only what changed,
and environment-dependent metrics (a skip count falls when a service is up) are declared so a
baseline is never stored at an environment-optimistic value.
"""
from __future__ import annotations

import json
import os
from typing import Dict

import pytest

from harness.baseline_store import (
    ENVIRONMENT_DEPENDENT,
    diff,
    is_environment_dependent,
    load_baseline,
    save_baseline,
)

HEALTHY = {"tests_passed": 359, "tests_failed": 0, "tests_skipped": 4}


def test_round_trip_save_load(tmp_path):
    """save_baseline then load_baseline returns an equal dict, not a lossy copy."""
    path = os.path.join(str(tmp_path), "baseline.json")
    save_baseline(path, HEALTHY)

    loaded = load_baseline(path)

    assert loaded == HEALTHY
    assert isinstance(loaded, dict)


def test_absent_file_returns_none(tmp_path):
    """An absent baseline is an absence of measurement — None, never {} and never zeros."""
    path = os.path.join(str(tmp_path), "never-written.json")
    assert not os.path.exists(path)

    loaded = load_baseline(path)

    assert loaded is None
    assert loaded != {}, "an empty dict would read as 'zero metrics', not 'unmeasured'"
    assert not isinstance(loaded, dict), "there is nothing to compare against"


def test_diff_reports_a_changed_value():
    """diff names exactly the metrics whose value moved, with both sides."""
    before: Dict[str, object] = {"tests_passed": 359, "tests_skipped": 4}
    after: Dict[str, object] = {"tests_passed": 358, "tests_skipped": 4}

    changed = diff(before, after)

    assert set(changed) == {"tests_passed"}
    assert changed["tests_passed"] == {"before": 359, "after": 358}


def test_diff_of_identical_dicts_is_empty():
    """Two measurements of the same suite have no diff."""
    assert diff(dict(HEALTHY), dict(HEALTHY)) == {}


def test_file_is_written_with_sorted_keys(tmp_path):
    """sort_keys keeps the baseline's textual diff stable across runs."""
    path = os.path.join(str(tmp_path), "baseline.json")
    save_baseline(path, {"zeta": 1, "alpha": 2, "mid": 3})

    with open(path, "r", encoding="utf-8") as fh:
        text = fh.read()

    assert text.index('"alpha"') < text.index('"mid"') < text.index('"zeta"'), text
    # and it is still the same mapping when parsed back
    assert json.loads(text) == {"zeta": 1, "alpha": 2, "mid": 3}


def test_is_environment_dependent_declares_tests_skipped():
    """The declared set must name tests_skipped; unrelated metrics are not flagged."""
    assert is_environment_dependent("tests_skipped") is True
    assert "tests_skipped" in ENVIRONMENT_DEPENDENT
    assert is_environment_dependent("tests_passed") is False


def test_environment_independent_rule_is_documented():
    """The module must state the storage rule, not just carry the set."""
    import harness.baseline_store as module

    doc = module.__doc__ or ""
    assert "environment-independent" in doc.lower()
    assert "tests_skipped" in doc
