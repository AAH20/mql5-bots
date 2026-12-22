"""Pass/fail gate. Comparator DIRECTION is declared as DATA, never an if-branch.

Getting a direction wrong is worse than having no check: it reports an improvement as a
regression, fails a green build, and teaches everyone to ignore the gate.
"""
from __future__ import annotations
from typing import Any, Dict, List, Optional, Sequence, Tuple

# Metrics where a LOWER value is better. Everything else is a floor.
CEILING_PARAMETERS = frozenset({
    "tests_skipped", "tests_failed", "max_drawdown", "cost_per_call", "breaches",
})


def is_regression(name: str, value: Optional[float],
                  baseline: Optional[float]) -> bool:
    """True only when `value` is worse than `baseline` for this metric's direction."""
    if value is None or baseline is None:
        return False                      # an unmeasured value is not a regression
    if name in CEILING_PARAMETERS:
        return value > baseline
    return value < baseline


def gate(metrics: Dict[str, Optional[float]],
         baseline: Dict[str, Optional[float]],
         thresholds: Optional[Dict[str, float]] = None) -> Tuple[bool, List[str]]:
    failures: List[str] = []
    for name, value in metrics.items():
        if name in baseline and is_regression(name, value, baseline.get(name)):
            failures.append(name)
        if thresholds and name in thresholds and value is not None:
            limit = thresholds[name]
            if name in CEILING_PARAMETERS:
                if value > limit:
                    failures.append(name)
            elif value < limit:
                failures.append(name)
    return (not failures, failures)
