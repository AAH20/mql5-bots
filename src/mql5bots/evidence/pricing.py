"""The commercial pricing ladder as DATA, not prose.

Each level is a fact: its price, whether it can be sold today, and — when it cannot —
the exact gate that must be cleared first. Two rules are load-bearing:

  * an unsellable tier with no gate is a lie by omission and raises;
  * sellable prices must be strictly increasing (the ladder only ever goes up).

Prices are USD. ``None`` means NOT MEASURED — never 0.0.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import List, Optional, Sequence

from ..core import ConfigError


@dataclass(frozen=True)
class Tier:
    level: int
    name: str
    price_usd: Optional[float]
    sellable: bool
    gate: Optional[str]


TIERS: List[Tier] = [
    Tier(1, "Free", 0.0, True, None),
    Tier(2, "Starter", 39.0, True, None),
    Tier(3, "Standard", 69.0, True, None),
    Tier(4, "Professional", 129.0, True, None),
    Tier(5, "Institutional", 249.0, True, None),
    Tier(6, "DOM Edge", 399.0, False,
         "requires the DOM recorder dependency"),
    Tier(7, "Co-located", None, False,
         "consulting; requires colocation and a live track record"),
    Tier(8, "Full-History", None, False,
         "requires DOM history; quote_ladder is a measured loser"),
]


def sellable_tiers() -> List[Tier]:
    """The tiers that can be sold today, in level order."""
    return [t for t in TIERS if t.sellable]


def validate_ladder(tiers: Sequence[Tier] = TIERS) -> None:
    """Raise ConfigError if the ladder is not internally consistent."""
    for tier in tiers:
        if tier.price_usd is not None and tier.price_usd < 0:
            raise ConfigError("tier L%d has a negative price: %r"
                              % (tier.level, tier.price_usd))
        if not tier.sellable and not tier.gate:
            raise ConfigError("unsellable tier L%d (%s) must name its gate"
                              % (tier.level, tier.name))

    prices = [t.price_usd for t in tiers if t.sellable]
    for prev, cur in zip(prices, prices[1:]):
        if not (cur > prev):
            raise ConfigError("sellable prices must strictly increase: %r !> %r"
                              % (cur, prev))
