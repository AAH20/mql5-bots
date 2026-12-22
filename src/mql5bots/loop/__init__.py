"""The WAVE_LOOP evaluation loop: the candidate registry and the evaluation runner.

This package is the loop's record of WHAT HAS BEEN TRIED (``registry``) and the machinery that
re-evaluates a candidate under the gate (``tools/eval_runner.py``). It cannot manufacture alpha;
it can only keep an alpha claim falsifiable.
"""
from __future__ import annotations

from . import registry
from .registry import (
    STATUSES,
    SCHEMA_VERSION,
    Candidate,
    CandidateError,
    DuplicateCandidate,
    MissingHypothesis,
    Registry,
    UnknownCandidate,
    default_registry,
    seed_from_records,
)

__all__ = [
    "STATUSES", "SCHEMA_VERSION", "Candidate", "CandidateError", "DuplicateCandidate",
    "MissingHypothesis", "Registry", "UnknownCandidate", "default_registry",
    "seed_from_records", "registry",
]
