"""Integrity gate for published evidence: internal consistency of a run record."""
from __future__ import annotations
import re
from typing import Any, Dict, List, Optional, Sequence

REQUIRED_KEYS = ("schema_version", "run_id", "status", "claim_kind", "provenance",
                 "workload", "platform", "measurement", "metrics", "limitations")

_HEX64 = re.compile(r"^[0-9a-f]{64}$")


def validate_record(record: Dict[str, Any],
                    known_metrics: Optional[Sequence[str]] = None) -> List[str]:
    """Return a list of problems. An empty list means internally consistent."""
    problems: List[str] = []

    for key in REQUIRED_KEYS:
        if key not in record:
            problems.append("missing required key: %s" % key)

    if record.get("claim_kind") == "measured" and not record.get("limitations"):
        problems.append("claim_kind 'measured' requires a non-empty limitations list")

    metrics = record.get("metrics") or {}
    for name, value in metrics.items():
        if value is not None and not isinstance(value, (int, float)) or isinstance(value, bool):
            problems.append("metric %s must be a number or None, got %s"
                            % (name, type(value).__name__))
        if known_metrics is not None and name not in known_metrics:
            problems.append("unknown metric: %s" % name)

    prov = record.get("provenance") or {}
    if isinstance(prov, dict):
        for field in ("spec_sha256", "input_sha256"):
            value = prov.get(field)
            if not isinstance(value, str) or not _HEX64.match(value):
                problems.append("provenance.%s must be 64 lowercase hex characters" % field)

    if not record.get("run_id"):
        problems.append("run_id must be non-empty")

    return problems


def is_valid(record: Dict[str, Any],
             known_metrics: Optional[Sequence[str]] = None) -> bool:
    return not validate_record(record, known_metrics)
