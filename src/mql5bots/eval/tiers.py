"""Tier gating: FREE / PREMIUM / DESK. Ordering is DATA, never an if-branch.

A tier string is a security-relevant identifier. An unknown tier MUST raise, naming it:
a typo that silently resolves to the lowest tier over-exposes paid features, and one that
resolves to the highest over-grants them. There is no safe default, so there is no default.
"""
from __future__ import annotations
from typing import Dict, List, Tuple

# Low to high. Index IS the rank; nothing else encodes the ordering.
TIERS: Tuple[str, str, str] = ("FREE", "PREMIUM", "DESK")

_RANK: Dict[str, int] = {name: i for i, name in enumerate(TIERS)}


def _rank(tier: str) -> int:
    """Rank of a tier, or ValueError naming the offender. Never guesses."""
    try:
        return _RANK[tier]
    except KeyError:
        raise ValueError(
            "unknown tier %r: expected one of %s" % (tier, ", ".join(TIERS))
        ) from None


def at_least(tier: str, required: str) -> bool:
    """True iff `tier` is at least as high as `required` in TIERS."""
    return _rank(tier) >= _rank(required)


def visible_items(tier: str, catalogue: Dict[str, str]) -> List[str]:
    """Names in `catalogue` (name -> required tier) that `tier` may see, sorted.

    Sorted so the result is deterministic regardless of dict insertion order. An unknown
    query tier, or an unknown tier on any catalogue entry, raises ValueError naming it.
    """
    have = _rank(tier)
    return sorted(
        name for name, needed in catalogue.items() if _rank(needed) <= have
    )
