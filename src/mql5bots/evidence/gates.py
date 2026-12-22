"""Roadmap GATES as executable data — an unsellable tier cannot be quietly marketed.

L7 (Whales / Family Office) and L8 (Automated Market Makers) are **ROADMAP-GATED**
tiers. Their products do not exist and the evidence that would make them sellable has
never been produced:

  * **L7** requires colocation, a wire-latency measurement, a tick-to-trade
    measurement and a live track record. **None exist.** A board datasheet or a
    clock-cycle calculation cannot establish end-to-end wire latency, and every
    latency figure we hold is software-path only.
  * **L8** requires recorded DOM history and queue-position semantics. **None
    exist.** ``quote_ladder`` is a **measured loser** on the fixture (-20.02%, 395
    trades) and makes **zero trades** on close-only data because it fills on intrabar
    range; it is untestable in MT5's tester and we have no DOM history.

The point of encoding this as data is mechanical: a marketing claim that a gated tier
is available has to contradict a value in this module, and ``assert_not_sellable``
turns that contradiction into an exception instead of a footnote.

This module does **not** soften the gate. Do not flip ``present`` or ``sellable`` for
L7 or L8 without the measured evidence named in ``required`` — that is the whole
contract.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Sequence, Tuple, Union

from ..core import ConfigError

# The tiers that are gated. Never add a level here that is actually shipping.
GATED_LEVELS: Tuple[str, ...] = ("L7", "L8")


class GateError(ConfigError):
    """A roadmap-gated tier was presented as sellable. Never swallowed silently."""


@dataclass(frozen=True)
class Gate:
    """One roadmap tier's sellability gate, as data.

    ``required`` are the items that MUST be measured/present before the tier can be
    sold. ``present`` is False while none of them exist. ``sellable`` is False while
    the gate is uncleared. ``note`` states, in prose, exactly what is missing — it may
    never assert a latency figure as measured.
    """

    level: str
    name: str
    required: Sequence[str]
    present: bool
    sellable: bool
    note: str

    def missing(self) -> List[str]:
        """The required items that are absent. All of them, while nothing is present."""
        if self.present:
            return []
        return list(self.required)

    def validate(self) -> "Gate":
        """Reject a gate that claims sellability without its requirements present."""
        if self.sellable and not self.present:
            raise GateError(
                "gate %s (%s) is marked sellable but its requirements are absent: %s"
                % (self.level, self.name, ", ".join(self.missing() or self.required))
            )
        return self


# --------------------------------------------------------------------- the gates
#
# Every figure below is either a limitation we hold or an absence we do not. Nothing
# here is a measured latency: we have software-path numbers only, and they are NOT
# wire, NIC, tick-to-trade or exchange latency.
GATES: List[Gate] = [
    Gate(
        level="L7",
        name="Whales / Family Office",
        required=(
            "colocation",
            "wire-latency measurement",
            "tick-to-trade measurement",
            "live track record",
        ),
        present=False,
        sellable=False,
        note=(
            "L7 gate is NOT cleared: colocation, a wire-latency measurement, a "
            "tick-to-trade measurement and a live track record are all absent. No "
            "latency figure of any layer (software-path, wire, NIC or exchange) has "
            "been measured; a board datasheet or clock-cycle calculation cannot "
            "establish end-to-end wire latency, so every latency statement here is "
            "unmeasured. What is sellable today is the assessment/planning layer, "
            "which makes no latency claim. Sellable: no."
        ),
    ),
    Gate(
        level="L8",
        name="Automated Market Makers",
        required=(
            "recorded DOM history",
            "queue-position semantics",
        ),
        present=False,
        sellable=False,
        note=(
            "L8 gate is NOT cleared: recorded DOM history and queue-position "
            "semantics do not exist. quote_ladder is a measured loser on the fixture "
            "(-20.02%, 395 trades) and makes ZERO trades on close-only data because it "
            "fills on intrabar range; it is untestable in MT5's tester and no DOM "
            "history has been recorded. Retail has no queue position, so no latency "
            "of any layer is measurable here either - all unmeasured. Sellable: no."
        ),
    ),
]


# --------------------------------------------------------------------- accessors
def _norm_level(level: Union[str, int]) -> str:
    """Accept 'L7', 'l7' or 7 and return 'L7'."""
    if isinstance(level, int):
        return "L%d" % level
    text = str(level).strip().upper()
    if text.isdigit():
        return "L%s" % text
    return text


def gate(level: Union[str, int]) -> Gate:
    """The Gate for a level. Unknown levels raise — never silently 'unsellable'."""
    key = _norm_level(level)
    for g in GATES:
        if _norm_level(g.level) == key:
            return g
    raise ConfigError("unknown gate level: %r (known: %s)"
                      % (level, ", ".join(g.level for g in GATES)))


def levels() -> List[str]:
    """The levels that carry a gate, in declaration order."""
    return [g.level for g in GATES]


def is_sellable(level: Union[str, int]) -> bool:
    """True only when the tier's gate is cleared. False for L7 and L8 today."""
    return gate(level).sellable


def missing(level: Union[str, int]) -> List[str]:
    """The required-but-absent items for a level. Empty only when nothing is missing."""
    return gate(level).missing()


def assert_not_sellable(level: Union[str, int, Gate]) -> None:
    """Raise GateError if a gated level (or Gate) is marked sellable.

    Pass a level to check the registered gate, or a Gate instance to check one that
    was flipped in a fixture. Returns None when the gate is honestly unsellable.
    """
    g = level if isinstance(level, Gate) else gate(level)
    if g.sellable:
        raise GateError(
            "roadmap-gated tier %s (%s) is marked sellable but its requirements are "
            "absent: %s" % (g.level, g.name, ", ".join(g.missing() or g.required))
        )
    return None
