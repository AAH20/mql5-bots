"""
Baseline store for the suite's own health metrics.

A regression gate needs something to compare a fresh run against. This module persists that
"something": the measured health of the suite (tests_passed, tests_failed, tests_skipped, ...)
as a small JSON file, and reports what moved between two measurements. It measures nothing
itself — it only stores and compares numbers the caller already measured.

Why JSON with sort_keys
-----------------------
The baseline is a checked-in artifact that people read in a diff. Writing it with
``sort_keys=True`` makes the file's byte content a pure function of the mapping, so a diff
shows only values that actually changed — never a reordered key masquerading as an edit.

An absent baseline is an absence of measurement
-----------------------------------------------
``load_baseline`` returns ``None`` when the file does not exist. It does NOT return ``{}`` and
it does NOT return zeros: a fabricated empty baseline would compare a real run against a
fiction and could either hide a regression or invent one. ``None`` is the honest signal that
no measurement has been taken yet, and the caller decides what to do about it (usually: take
the first measurement and store it).

Environment-dependent metrics
-----------------------------
A metric is ENVIRONMENT-DEPENDENT when its value reflects whether an optional external
service (a compiler, a database, a network endpoint) happened to be available during the run,
rather than the health of the code under test. ``tests_skipped`` is the canonical example: the
suite skips the tests that need the optional service, so the skip count FALLS when the service
is up and RISES when it is down. Two runs of byte-identical code therefore produce different
skip counts, and a gate that compared them would flag a change that is purely environmental.

A baseline must therefore be stored at the ENVIRONMENT-INDEPENDENT value — the value the
metric takes in the environment the gate will normally run in. For a skip count that is the
higher count observed with the optional service absent. The trap is storing an
environment-optimistic value: record the low skip count seen while the service was up, and the
next normal run reports the higher count and the gate reports a regression that is not a
regression at all. When in doubt, store the value that does not move with the environment, and
keep environment-dependent names declared in ``ENVIRONMENT_DEPENDENT`` so callers can exclude
them from a strict comparison.
"""
from __future__ import annotations

import json
import os
from typing import Any, Dict, FrozenSet, Optional

#: Metrics whose value moves with the environment rather than with the code. A baseline must
#: be stored at the environment-independent value of these (see the module docstring).
ENVIRONMENT_DEPENDENT: FrozenSet[str] = frozenset(
    {
        "tests_skipped",
    }
)


class BaselineUnavailable(ValueError):
    """A diff was requested against a baseline that does not exist."""


def save_baseline(path: str, metrics: Dict[str, Any]) -> str:
    """
    Write ``metrics`` to ``path`` as JSON with sorted keys.

    Returns the path written. Parent directories are created if needed, so a caller can point
    at ``out/baseline.json`` without pre-creating ``out/``. The write is atomic-ish for
    readability (a plain truncating write) and always uses a ``with`` block so no file handle
    leaks.
    """
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(metrics, fh, sort_keys=True, indent=2)
        fh.write("\n")
    return path


def load_baseline(path: str) -> Optional[Dict[str, Any]]:
    """
    Read the baseline at ``path``, or ``None`` if no baseline file exists.

    ``None`` means "no measurement has been taken" — never an empty dict and never zeros. A
    malformed file raises ``json.JSONDecodeError`` rather than being silently treated as
    absent, because a corrupt baseline is a different problem from a missing one.
    """
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def diff(before: Dict[str, Any], after: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """
    Return ``{name: {"before": b, "after": a}}`` for every metric whose value changed.

    Keys present on only one side count as changed (the missing side is reported as ``None``),
    so a metric that appears or disappears is visible rather than silently ignored. Identical
    measurements produce ``{}``.

    Both sides must be measurements. An absent baseline (``None``) is not a measurement and
    cannot be compared — that raises ``BaselineUnavailable`` instead of fabricating an empty
    diff, which would read as "nothing changed".
    """
    if before is None or after is None:
        raise BaselineUnavailable(
            "cannot diff an absent baseline; take a measurement first"
        )
    changed: Dict[str, Dict[str, Any]] = {}
    for name in sorted(set(before) | set(after)):
        b = before.get(name)
        a = after.get(name)
        if b != a:
            changed[name] = {"before": b, "after": a}
    return changed


def is_environment_dependent(name: str) -> bool:
    """
    True if ``name`` is declared environment-dependent (see ``ENVIRONMENT_DEPENDENT``).

    Such a metric's value moves with whether an optional service is available, so a baseline
    must be stored at its environment-independent value and a strict comparison should exclude
    it. Unknown names are treated as environment-independent (False): the declared set is
    explicit, and a metric is not assumed unstable just because it is unfamiliar.
    """
    return name in ENVIRONMENT_DEPENDENT
