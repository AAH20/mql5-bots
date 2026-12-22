"""Claim-kind taxonomy. Every published number is scoped by these rules."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Optional, Sequence

from ..core import ConfigError

CLAIM_KINDS = ("measured", "derived", "declared_model", "target", "roadmap", "withdrawn")


@dataclass(frozen=True)
class Claim:
    """A single published number, scoped.

    A `measured` claim MUST carry both the conditions it was measured under AND the
    limitations of that measurement. A number without its boundary is not a
    measurement, it is an assertion.
    """
    kind: str
    name: str
    value: Optional[float]
    unit: str
    conditions: Sequence[str]
    limitations: Sequence[str]

    def validate(self) -> "Claim":
        if self.kind not in CLAIM_KINDS:
            raise ConfigError("unknown claim kind %r; expected one of %s"
                              % (self.kind, ", ".join(CLAIM_KINDS)))
        if self.value is not None and not self.conditions:
            raise ConfigError("claim %r carries a value but states no conditions"
                              % (self.name,))
        if self.kind == "measured" and not self.limitations:
            raise ConfigError("a measured claim must declare its limitations: %r"
                              % (self.name,))
        return self
