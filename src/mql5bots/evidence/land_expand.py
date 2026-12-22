"""The land-and-expand ladder as executable data, not prose.

A vendor engagement grows one rung at a time: each level is *earned* by a
specific artifact the client already produces, and each rung names the artifact
that triggers the move up plus the signal read from it. Keeping the ladder as
frozen data (rather than a slide) means a missing rung, an empty trigger, or a
self-loop is a validation error instead of a stale bullet point.

    L1 -> L2  journal shows inconsistent sizing
    L2 -> L3  audit trail shows discretion is the leak
    L3 -> L4  they own an EA with no validation
    L4 -> L5  one strategy proven, the portfolio is not
    L5 -> L6  risk clean, fills still bad
    L6 -> L7  infra becomes the constraint
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from ..core import ConfigError

# The full ladder, bottom rung first. Contiguity is asserted in validate_chain.
LEVELS: Tuple[int, ...] = (1, 2, 3, 4, 5, 6, 7)
MAX_LEVEL: int = LEVELS[-1]


@dataclass(frozen=True)
class Expansion:
    """One rung: the artifact that triggers the move and the signal it carries."""
    from_level: int
    to_level: int
    trigger_artifact: str
    signal: str


EXPANSIONS: List[Expansion] = [
    Expansion(
        from_level=1,
        to_level=2,
        trigger_artifact="trade journal: position sizes across repeated setups",
        signal="the same setup is sized differently trade to trade, so sizing "
               "is discretionary rather than a rule"),
    Expansion(
        from_level=2,
        to_level=3,
        trigger_artifact="audit trail: decision log compared against executed fills",
        signal="executed entries deviate from the logged rule at the moment of "
               "decision, so discretion is the leak"),
    Expansion(
        from_level=3,
        to_level=4,
        trigger_artifact="MQL5 Expert Advisor source (.mq5) with no test report",
        signal="a strategy is coded and deployed but has never been validated "
               "out-of-sample"),
    Expansion(
        from_level=4,
        to_level=5,
        trigger_artifact="out-of-sample validation report for a single strategy",
        signal="one strategy is proven, but there is no portfolio-level risk "
               "aggregation across the fleet"),
    Expansion(
        from_level=5,
        to_level=6,
        trigger_artifact="clean risk report alongside a realized-slippage log",
        signal="risk limits hold yet realized fills diverge from the intended "
               "price, so execution is the leak"),
    Expansion(
        from_level=6,
        to_level=7,
        trigger_artifact="latency and slippage breakdown: software path vs wire",
        signal="execution is now bounded by infrastructure rather than by "
               "strategy logic"),
]


def next_level(level: int) -> Optional[int]:
    """Target of ``level``'s rung, or None when there is no successor.

    Level 7 is the top of the ladder, and an unknown level maps to nothing.
    """
    for e in EXPANSIONS:
        if e.from_level == level:
            return e.to_level
    return None


def validate_chain(expansions: Optional[Sequence[Expansion]] = None) -> bool:
    """Return True if the ladder is a clean, contiguous chain, else raise.

    Raises ConfigError when:
      * a rung maps a level to itself;
      * any trigger_artifact is empty;
      * a level appears twice as a source;
      * a level below the top has no successor (a gap in the chain).
    """
    chain = EXPANSIONS if expansions is None else list(expansions)

    seen: List[int] = []
    for e in chain:
        if e.from_level == e.to_level:
            raise ConfigError("level %d maps to itself" % e.from_level)
        if not e.trigger_artifact.strip():
            raise ConfigError("rung %d->%d has an empty trigger_artifact"
                              % (e.from_level, e.to_level))
        if e.from_level in seen:
            raise ConfigError("level %d appears twice as a source" % e.from_level)
        seen.append(e.from_level)

    # Every level below the top must have a successor that advances exactly one
    # rung. The top level is the only one where no successor is expected.
    by_source = {e.from_level: e.to_level for e in chain}
    for level in LEVELS[:-1]:
        successor = by_source.get(level)
        if successor is None:
            raise ConfigError("level %d has no successor, but one is expected"
                              % level)
        if successor != level + 1:
            raise ConfigError("level %d jumps to %d instead of %d"
                              % (level, successor, level + 1))

    return True
