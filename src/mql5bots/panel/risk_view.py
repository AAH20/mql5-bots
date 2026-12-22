"""Read-only risk view for a panel.

WHAT A PANEL SHOWS
------------------
Given an account equity, a risk fraction, a stop distance and the open positions, this
module produces an ORDERED list of ``(label, value, unit)`` rows:

    Risk amount      equity * risk_pct        USD
    Position size    risk-based lot size      lots
    Exposure         sum(lots * entry)        USD
    Margin estimate  exposure / leverage      USD

THE ONE RULE THAT MATTERS
-------------------------
A value that CANNOT be computed carries ``value None`` and renders as the explicit token
``'NOT MEASURED'`` — never ``0`` and never a bare ``'n/a'``. ``0.0`` is a real measurement
(risk 0% of a known equity really is zero currency at risk) and renders ``'0.00'``, which a
reader can tell apart from "this was never measured".

Uncomputable cases and where they land:

    no open positions          -> Exposure, Margin estimate  = None
    zero / missing stop        -> Position size               = None
    unknown equity             -> Risk amount, Position size   = None
    missing risk fraction      -> Risk amount, Position size   = None

Exposure depends only on the open positions, so it stays measurable even when equity is
unknown — it is not dragged to None by an unrelated missing input.

Hermetic: stdlib only, no I/O, no clock, no RNG. Deterministic.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any, List, Optional, Sequence, Tuple

from ..core import ConfigError, position_size

NOT_MEASURED = "NOT MEASURED"

# A STATED ASSUMPTION, not a measurement: 1% margin == 100:1 leverage, the standard retail
# FX account. The margin estimate is exposure / MARGIN_LEVERAGE; it is an estimate and is
# labelled as one. Nothing here reads a broker, so no live margin figure is invented.
MARGIN_LEVERAGE: float = 100.0

_UNIT_CCY = "USD"
_UNIT_LOTS = "lots"

_LABELS = ("Risk amount", "Position size", "Exposure", "Margin estimate")


def _field(position: Any, name: str) -> Any:
    """Read ``lots``/``entry`` from a Position-like object OR a plain mapping."""
    if isinstance(position, Mapping):
        return position.get(name)
    return getattr(position, name, None)


def _risk_amount(account_equity: Optional[float], risk_pct: Optional[float]) -> Optional[float]:
    if account_equity is None or risk_pct is None:
        return None
    return round(float(account_equity) * float(risk_pct), 2)


def _position_size(account_equity: Optional[float], risk_pct: Optional[float],
                   stop_distance: Optional[float]) -> Optional[float]:
    if account_equity is None or risk_pct is None or stop_distance is None:
        return None
    try:
        # core.position_size raises ConfigError on a zero/negative stop or a non-positive
        # equity — that is a value we cannot compute, so it becomes None, never 0.0.
        return position_size(float(account_equity), float(risk_pct), float(stop_distance))
    except ConfigError:
        return None


def _exposure(positions: Sequence[Any]) -> Optional[float]:
    if not positions:
        return None
    total = 0.0
    for position in positions:
        lots = _field(position, "lots")
        entry = _field(position, "entry")
        if lots is None or entry is None:
            return None
        total += float(lots) * float(entry)
    return round(total, 2)


def _margin(exposure: Optional[float]) -> Optional[float]:
    if exposure is None:
        return None
    return round(exposure / MARGIN_LEVERAGE, 2)


def risk_rows(account_equity: Optional[float], risk_pct: Optional[float],
              stop_distance: Optional[float],
              open_positions: Optional[Sequence[Any]]) -> List[Tuple[str, Optional[float], str]]:
    """Ordered ``(label, value, unit)`` rows. ``value`` is None when NOT MEASURED."""
    positions = list(open_positions) if open_positions else []

    risk_amount = _risk_amount(account_equity, risk_pct)
    size = _position_size(account_equity, risk_pct, stop_distance)
    exposure = _exposure(positions)
    margin = _margin(exposure)

    return [
        (_LABELS[0], risk_amount, _UNIT_CCY),
        (_LABELS[1], size, _UNIT_LOTS),
        (_LABELS[2], exposure, _UNIT_CCY),
        (_LABELS[3], margin, _UNIT_CCY),
    ]


def _fmt(value: Optional[float]) -> str:
    if value is None:
        return NOT_MEASURED
    return "%.2f" % value


def format_rows(rows: Sequence[Tuple[str, Optional[float], str]]
                ) -> List[Tuple[str, str, str]]:
    """Render rows for display. None becomes exactly 'NOT MEASURED'; 0.0 becomes '0.00'."""
    return [(label, _fmt(value), unit) for label, value, unit in rows]
