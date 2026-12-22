"""
On-chart trade panel — PYTHON REFERENCE MODEL.

This is the sizing/state brain that the MT5 on-chart panel (MQL5) mirrors. It is written
in Python first so the panel's arithmetic and its every rejection path are pinned by tests
before any MQL5 is touched; the EA is then a thin translation of this contract, not a place
where a risk rule is invented.

Contract (see tests/test_panel_model.py, written first):
  * PanelState carries the fields a trader edits in the panel — symbol, risk PERCENTAGE,
    stop distance, account equity — plus the derived position size (lots).
  * recompute() derives lots from the risk budget:
        lots = account_equity * (risk_pct / 100) / stop_distance
    risk_pct is a percentage in (0, 100], so 1.0 means 1% and 100.0 means the whole
    account. This matches the fleet's frozen sizing convention in core.position_size
    (risk-first: risk_cash = equity * risk_fraction, then / stop_distance), which the
    hand-verified governor example "10k equity, 1% risk, 10-point stop -> 10 lots" pins.
  * apply_action(state, action) folds one UI event into a NEW state and returns it. The
    state it is handed is NEVER mutated in place, so a rendered frame can be diffed against
    the previous one and an undo stack is a list of old states.

Every rejection is a loud ConfigError, never a silent clamp: a risk % outside (0, 100], a
non-positive stop distance, and lots above the supplied max_lot each raise, because a panel
that quietly resizes a mis-keyed risk is the exact defect class the fleet's risk governor
exists to prevent.

Provenance: the event -> new-state structure follows the EA event model in Book A (MQL5
Programming for Traders) §6.4 Creating Expert Advisors, and the account/risk discipline in
§6.3 Trading account information — the same sections core.position_size and risk_governor cite.

Python 3.9-compatible annotations only (typing.Optional / typing.Dict, never `X | None`).
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Dict, Optional

from ..core import ConfigError

# The only actions the panel understands. Kept as a module constant so the action-name
# guard and any error message can never drift apart.
VALID_ACTIONS = ("set_risk", "set_stop", "place", "close", "toggle")


@dataclass
class PanelState:
    """The panel's editable inputs plus the lots they imply.

    `lots` is the DERIVED output, not a user input: recompute() (re)derives it from
    `account_equity`, `risk_pct` and `stop_distance`. `enabled` is the panel's arm switch
    that the 'toggle' action flips.
    """

    symbol: str
    risk_pct: float = 1.0          # percentage in (0, 100]; 1.0 == 1%
    stop_distance: float = 0.0     # price distance to the stop, > 0
    account_equity: float = 0.0
    lots: float = 0.0
    enabled: bool = True

    def recompute(self, max_lot: Optional[float] = None) -> float:
        """Derive `lots` from the risk budget, store it, and return it.

        lots = account_equity * (risk_pct / 100) / stop_distance, rounded to 2 decimals
        (the broker lot step). Raises ConfigError on a risk_pct outside (0, 100], a
        non-positive stop_distance, or a result above `max_lot` — and in the max_lot case
        leaves `lots` untouched rather than clamping, so a rejection never half-applies.
        """
        if not 0.0 < self.risk_pct <= 100.0:
            raise ConfigError("risk_pct %.4f outside (0, 100]" % self.risk_pct)
        if self.stop_distance <= 0.0:
            raise ConfigError("stop_distance must be > 0 (got %r)" % (self.stop_distance,))

        lots = round(self.account_equity * (self.risk_pct / 100.0) / self.stop_distance, 2)
        if max_lot is not None and lots > max_lot:
            # Reject before assigning: a failed recompute must not leave a half-updated
            # state behind.
            raise ConfigError("lots %.2f exceed max_lot %.2f" % (lots, max_lot))
        self.lots = lots
        return lots


@dataclass(frozen=True)
class PanelAction:
    """One UI event. Immutable, so an action can be logged and replayed.

    `payload` carries the value the action needs, e.g. {"risk_pct": 2.0} for 'set_risk'.
    """

    action: str
    payload: Dict[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.action not in VALID_ACTIONS:
            raise ConfigError("unknown panel action %r (valid: %s)"
                              % (self.action, ", ".join(VALID_ACTIONS)))


def _payload_float(action: str, payload: Dict[str, float], key: str) -> float:
    """Pull a numeric payload value, or fail loudly with a message naming what is missing."""
    if key not in payload:
        raise ConfigError("%s action requires payload[%r]" % (action, key))
    value = payload[key]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError("%s payload[%r] must be a number, got %r" % (action, key, value))
    return float(value)


def apply_action(state: PanelState, action: PanelAction,
                 max_lot: Optional[float] = None) -> PanelState:
    """Fold `action` into a COPY of `state` and return the copy.

    `state` is never mutated: every branch builds the new state with dataclasses.replace
    and only then touches the copy. `max_lot`, when supplied, is enforced by recompute for
    every action that (re)sizes — set_risk, set_stop and place — so lots can never exceed it.
    """
    if not isinstance(action, PanelAction):
        raise ConfigError("expected a PanelAction, got %r" % (action,))

    if action.action == "set_risk":
        risk_pct = _payload_float("set_risk", action.payload, "risk_pct")
        new_state = replace(state, risk_pct=risk_pct)
        new_state.recompute(max_lot)          # validates; original untouched on failure
        return new_state

    if action.action == "set_stop":
        stop_distance = _payload_float("set_stop", action.payload, "stop_distance")
        new_state = replace(state, stop_distance=stop_distance)
        new_state.recompute(max_lot)
        return new_state

    if action.action == "place":
        if not state.enabled:
            raise ConfigError("panel is disabled; toggle it on before placing")
        new_state = replace(state)
        new_state.recompute(max_lot)
        return new_state

    if action.action == "close":
        # Flatten the position but keep the setup the trader typed, so the next 'place'
        # reuses it. lots == 0 can never exceed max_lot.
        return replace(state, lots=0.0)

    # 'toggle' — flip the arm switch. lots is deliberately untouched.
    return replace(state, enabled=not state.enabled)
