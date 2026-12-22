"""
Evolution objective: score a candidate from its metrics dict.

GROUNDING RULE -- the reason this module exists: None means NOT MEASURED and is never 0.0.
A candidate whose required metrics are absent or None is UNMEASURABLE and scores None. It is
never silently scored as a zero, because a zero would rank a candidate nobody measured exactly
as badly as one that genuinely measured at zero -- i.e. it would fabricate a metric. For the
same reason a non-finite value (NaN/inf) is treated as NOT MEASURED rather than propagated
into a ranking as a number.

Score = return + SHARPE_WEIGHT * sharpe - dd_penalty * max_drawdown

The drawdown charge is the only negative term, so a deeper drawdown can only lower the score,
and dd_penalty lets a risk-averse run push that charge harder without changing the code.
"""
from __future__ import annotations

import math
from typing import Any, Mapping, Optional, Sequence, Tuple

__all__ = ["SHARPE_WEIGHT", "objective", "rank_candidates"]

# A unit weight keeps return and Sharpe on the same additive footing.
SHARPE_WEIGHT = 1.0

# Required components, each with its accepted key aliases. The FIRST present alias wins.
_REQUIRED: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    ("return", ("return", "total_return")),
    ("sharpe", ("sharpe",)),
    ("max_drawdown", ("max_drawdown", "drawdown")),
)


def _measured(metrics: Mapping[str, Any], keys: Sequence[str]) -> Optional[float]:
    """The measured float for one component, or None when it is NOT MEASURED."""
    for key in keys:
        if key not in metrics:
            continue
        value = metrics[key]
        if value is None:
            return None                    # explicitly not measured: do not fall through
        try:
            number = float(value)
        except (TypeError, ValueError):
            return None                    # unusable value is not a measurement
        if not math.isfinite(number):
            return None                    # NaN/inf are not measurements
        return number
    return None                            # absent -> not measured


def objective(metrics: Mapping[str, Any], dd_penalty: float = 1.0) -> Optional[float]:
    """Score a candidate from a metrics dict; None when it cannot be measured.

    Returns None (never 0.0) unless return, sharpe and max_drawdown are all present, finite
    and not None. `metrics` must be a mapping; anything else is a programming error.
    """
    if not isinstance(metrics, Mapping):
        raise TypeError("metrics must be a mapping, got %s" % type(metrics).__name__)

    values = {}
    for name, aliases in _REQUIRED:
        measured = _measured(metrics, aliases)
        if measured is None:
            return None                    # unmeasurable -> None, NEVER 0.0
        values[name] = measured

    penalty = float(dd_penalty)
    return (values["return"]
            + SHARPE_WEIGHT * values["sharpe"]
            - penalty * values["max_drawdown"])


def _score_of(item: Any, dd_penalty: float) -> Optional[float]:
    """Score either a bare metrics mapping or a (key, metrics) pair."""
    if isinstance(item, Mapping):
        return objective(item, dd_penalty)
    return objective(item[1], dd_penalty)


def rank_candidates(candidates: Sequence[Any], dd_penalty: float = 1.0) -> list:
    """Sort candidates best-first; None-scoring candidates go LAST.

    Accepts a sequence of metrics mappings or of (key, metrics) pairs and returns the same
    items in ranked order. A candidate that could not be measured is never treated as a zero:
    it is appended after every measured candidate, however bad that measured score is, and
    input order is preserved among the unmeasurable (and among equal scores).
    """
    measured = []
    unmeasured = []
    for item in candidates:
        score = _score_of(item, dd_penalty)
        if score is None:
            unmeasured.append(item)
        else:
            measured.append((score, item))

    measured.sort(key=lambda pair: pair[0], reverse=True)   # stable: ties keep input order
    return [item for _score, item in measured] + unmeasured
