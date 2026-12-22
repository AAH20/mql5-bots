"""Pre-flight disk guard for parallel agent waves.

A wave of N agents writes checkouts, logs and artefacts at once. When free space is low the
wave does not fail loudly — it fails halfway, with corrupt writes and half-written files that
look complete. This module is the cheap gate that runs BEFORE a wave starts.

THE ONE RULE
    Every figure comes from a live ``os.statvfs`` reading. There is no fallback, no default,
    no cached value: if the filesystem cannot be read, ``free_bytes`` raises. A fabricated
    headroom number is worse than no guard, because it green-lights a wave that then fills
    the disk.

THRESHOLD
    ``DEFAULT_MIN_GIB`` is 4 GiB. This host has previously run below it, which is a documented
    risk for a 100-agent wave; do not soften the default silently.

Python 3.9-compatible: ``typing.Optional``/``Tuple``, no ``X | Y`` syntax.
"""
from __future__ import annotations

import os
from typing import Tuple

MIB = 1024 * 1024
GIB = 1024 * 1024 * 1024

#: Minimum free space (GiB) required before a wave may start. Documented host risk floor.
DEFAULT_MIN_GIB = 4.0


def free_bytes(path: str) -> int:
    """Free bytes available to this process on the filesystem holding ``path``.

    Reads ``os.statvfs`` live on every call. ``f_bavail`` (blocks available to an
    unprivileged process) is used, not ``f_bfree``, because a wave runs unprivileged.
    Never returns a fabricated figure — an unreadable path raises ``OSError``.
    """
    st = os.statvfs(path)
    return st.f_bavail * st.f_frsize


def check_wave_headroom(
    path: str,
    min_gib: float = DEFAULT_MIN_GIB,
) -> Tuple[bool, float, str]:
    """Can a wave start? Returns ``(ok, free_gib, message)``.

    ``ok`` is True only when the measured free space is at least ``min_gib``. ``free_gib``
    is the measured free space in GiB (always reported, even on failure). ``message`` names
    the measured free figure so the log is actionable.
    """
    if min_gib < 0:
        raise ValueError("min_gib must be non-negative, got %r" % (min_gib,))

    available = free_bytes(path)
    free_gib = available / GIB
    ok = available >= min_gib * GIB

    if ok:
        message = (
            "disk headroom OK: %.2f GiB free at %s (threshold %.2f GiB)"
            % (free_gib, path, min_gib)
        )
    else:
        message = (
            "disk headroom LOW: %.2f GiB free at %s, below the %.2f GiB threshold — "
            "refusing to start the wave"
            % (free_gib, path, min_gib)
        )
    return ok, free_gib, message


def estimate_wave_footprint(n_agents: int, per_agent_mb: float) -> int:
    """Estimated bytes a wave will write: ``n_agents * per_agent_mb`` MiB.

    Linear in both arguments — no cap and no fixed value.
    """
    if n_agents < 0:
        raise ValueError("n_agents must be non-negative, got %r" % (n_agents,))
    if per_agent_mb < 0:
        raise ValueError("per_agent_mb must be non-negative, got %r" % (per_agent_mb,))
    return int(n_agents * per_agent_mb * MIB)
