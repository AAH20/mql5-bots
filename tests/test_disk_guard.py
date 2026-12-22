"""
TDD contract for the pre-flight disk guard used before a parallel agent wave.

IRON LAW: this file was written BEFORE harness/disk_guard.py existed. The first run failed
at import with ModuleNotFoundError — that is the recorded RED step.

The rule under test: the guard may report headroom ONLY from a live ``os.statvfs`` reading.
A fabricated figure is worse than no guard — it green-lights a wave that then fills the
disk. This host has previously run below 4 GiB free, which is a documented risk for a
100-agent wave, so the DEFAULT threshold is 4 GiB and must not silently drift.
"""
from __future__ import annotations

from typing import Optional

import pytest

from harness import disk_guard
from harness.disk_guard import (
    DEFAULT_MIN_GIB,
    check_wave_headroom,
    estimate_wave_footprint,
    free_bytes,
)

MIB = 1024 * 1024
GIB = 1024 * 1024 * 1024
BLOCK = 4096


# --------------------------------------------------------------------------- helpers


def _fake_statvfs(free_bytes_value: int, total_bytes: int = 64 * GIB):
    """A stand-in for os.statvfs' result whose available bytes are exactly known.

    Kept block-aligned so f_bavail * f_frsize reproduces ``free_bytes_value`` exactly.
    """
    assert free_bytes_value % BLOCK == 0, "test fixture must be block-aligned"

    class _Stat:
        f_frsize = BLOCK
        f_bsize = BLOCK
        f_bavail = free_bytes_value // BLOCK
        f_bfree = free_bytes_value // BLOCK
        f_blocks = total_bytes // BLOCK

    return _Stat()


def _patch_free(monkeypatch, free_bytes_value: int) -> None:
    monkeypatch.setattr(disk_guard.os, "statvfs", lambda path: _fake_statvfs(free_bytes_value))


# --------------------------------------------------------------------------- free_bytes


def test_free_bytes_returns_a_positive_int_on_this_host():
    """The real host must yield a real, positive, integral byte count — never an estimate."""
    value = free_bytes("/")
    assert isinstance(value, int)
    assert not isinstance(value, bool)
    assert value > 0


def test_free_bytes_matches_a_live_statvfs_reading():
    """The number comes straight from statvfs(f_bavail * f_frsize), not from anywhere else."""
    st = disk_guard.os.statvfs("/")
    assert free_bytes("/") == st.f_bavail * st.f_frsize


# --------------------------------------------------------------------------- check_wave_headroom


def test_check_wave_headroom_is_false_below_the_threshold(monkeypatch):
    """3 GiB free against the 4 GiB default -> refuse."""
    _patch_free(monkeypatch, 3 * GIB)
    ok, free_gib, message = check_wave_headroom("/")
    assert ok is False
    assert free_gib == pytest.approx(3.0)
    assert isinstance(message, str) and message


def test_check_wave_headroom_is_true_above_the_threshold(monkeypatch):
    """5 GiB free against the 4 GiB default -> allow."""
    _patch_free(monkeypatch, 5 * GIB)
    ok, free_gib, _ = check_wave_headroom("/")
    assert ok is True
    assert free_gib == pytest.approx(5.0)


def test_default_threshold_is_four_gib():
    """The documented risk threshold for a 100-agent wave is 4 GiB — not a softer default."""
    assert DEFAULT_MIN_GIB == 4.0


def test_message_names_the_free_figure(monkeypatch):
    """The returned message must state the measured free figure, so the log is actionable."""
    _patch_free(monkeypatch, 3 * GIB)
    _, free_gib, message = check_wave_headroom("/")
    assert "3.00" in message, message
    assert "GiB" in message, message
    assert ("%.2f" % free_gib) in message, message


def test_two_different_thresholds_give_different_results(monkeypatch):
    """Never a hardcoded constant: one fixed host reading, two thresholds, two verdicts."""
    _patch_free(monkeypatch, 5 * GIB)
    below, _, _ = check_wave_headroom("/", min_gib=6.0)
    above, _, _ = check_wave_headroom("/", min_gib=4.0)
    assert below is False
    assert above is True


def test_verdict_tracks_the_measured_reading_not_a_fixed_answer(monkeypatch):
    """Two different host readings must flip the verdict — proof the reading is used."""
    _patch_free(monkeypatch, 2 * GIB)
    low, _, _ = check_wave_headroom("/", min_gib=4.0)
    _patch_free(monkeypatch, 8 * GIB)
    high, _, _ = check_wave_headroom("/", min_gib=4.0)
    assert low is False and high is True


def test_rejects_a_negative_threshold(monkeypatch):
    _patch_free(monkeypatch, 5 * GIB)
    with pytest.raises(ValueError):
        check_wave_headroom("/", min_gib=-1.0)


# --------------------------------------------------------------------------- estimate_wave_footprint


def test_estimate_wave_footprint_scales_linearly():
    """Doubling the agent count doubles the estimate — no fixed or capped value."""
    assert estimate_wave_footprint(100, 50) == 2 * estimate_wave_footprint(50, 50)
    assert estimate_wave_footprint(0, 50) == 0


def test_estimate_wave_footprint_is_exact_bytes():
    """n agents * per_agent_mb MiB, in bytes."""
    assert estimate_wave_footprint(100, 50) == 100 * 50 * MIB
    assert estimate_wave_footprint(1, 1) == MIB
    assert isinstance(estimate_wave_footprint(3, 7), int)


def test_estimate_wave_footprint_rejects_negative_inputs():
    with pytest.raises(ValueError):
        estimate_wave_footprint(-1, 50)
    with pytest.raises(ValueError):
        estimate_wave_footprint(100, -50)


# --------------------------------------------------------------------------- composition


def test_estimate_is_usable_against_the_measured_reading(monkeypatch):
    """A 100-agent wave at 50 MiB each needs ~4.88 GiB — comparable to the 4 GiB floor."""
    _patch_free(monkeypatch, 5 * GIB)
    ok, free_gib, _ = check_wave_headroom("/", min_gib=4.0)
    footprint_gib = estimate_wave_footprint(100, 50) / GIB
    assert ok is True
    assert free_gib == pytest.approx(5.0)
    assert footprint_gib > DEFAULT_MIN_GIB
