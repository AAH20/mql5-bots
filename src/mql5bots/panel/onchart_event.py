"""
OnChartEvent router — the pure decision half of the on-chart panel.

MQL5 delivers interactive events to a panel through one entry point:

    void OnChartEvent(const int id, const long &lparam, const double &dparam,
                      const string &sparam)

(MQL5 Programming for Traders §5.9.1; §5.9.4 keyboard events; §5.9.6 graphical object
events. See also the MQL5 reference, "Types of Chart Events".) :class:`ChartEvent` is that
prototype as a value; :func:`route_event` is the dispatch table, and it returns an ACTION
STRING rather than performing one, so the panel's behaviour is testable without a terminal.

Per-event parameters, straight from the reference:

* ``CHARTEVENT_OBJECT_CLICK`` — X in ``lparam``, Y in ``dparam``, object name in ``sparam``.
  Routed by the layout's hit-test index (see :func:`mql5bots.panel.layout.hit_test`) to
  ``"row-<index>"``. Note the reference gives click coordinates for CHARTEVENT_CLICK too,
  but that is a click on the CHART, not on a row, so it is not routed to a row.
* ``CHARTEVENT_CHART_CHANGE`` — the chart was resized or its properties changed; no
  parameters. Routed to ``"relayout"``.
* ``CHARTEVENT_KEYDOWN`` — the pressed key code in ``lparam`` (repeat count in ``dparam``,
  modifier bitmask string in ``sparam``). Routed to ``"key:<code>"``.
* Anything else, and anything malformed, is ``"ignore"``.

THE ONE INVARIANT THIS MODULE EXISTS FOR: :func:`route_event` is TOTAL. An unhandled
exception inside OnChartEvent does not stop at the panel — it unwinds through the terminal's
event dispatch, and a chart whose event loop is dead is worse than a chart that ignores a
click. So no input shape may raise: a non-integer id, a missing ``lparam``, a hit-test that
blows up, a hit-test index past the end of ``rects`` and ``None`` in place of an event all
return ``"ignore"``.

Hermetic and stdlib only; the module is pure (no input is mutated).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence

# --------------------------------------------------------------------- ENUM_CHART_EVENT
# Ordinals of the documented MQL5 enumeration. The 0..10 block plus CUSTOM_LAST has been
# stable since MT5's first release; newer builds append (CHARTEVENT_MOUSE_WHEEL, KEYUP)
# after it, so the router keys off the names below and treats everything unrecognised as
# "ignore" rather than assuming an ordinal.
CHARTEVENT_KEYDOWN = 0
CHARTEVENT_MOUSE_MOVE = 1
CHARTEVENT_OBJECT_CREATE = 2
CHARTEVENT_OBJECT_CHANGE = 3
CHARTEVENT_OBJECT_DELETE = 4
CHARTEVENT_CLICK = 5
CHARTEVENT_OBJECT_CLICK = 6
CHARTEVENT_OBJECT_DRAG = 7
CHARTEVENT_OBJECT_ENDEDIT = 8
CHARTEVENT_CHART_CHANGE = 9
CHARTEVENT_CUSTOM = 10
CHARTEVENT_CUSTOM_LAST = 65535

# --------------------------------------------------------------------- action strings
IGNORE = "ignore"
RELAYOUT = "relayout"


@dataclass(frozen=True)
class ChartEvent:
    """One OnChartEvent call, as a value.

    Field order matches the MQL5 parameter list so the mapping is obvious at the call site:
    ``ChartEvent(id, lparam, dparam, sparam)``. Frozen, because an event is a record of
    something that already happened.
    """

    id: int
    lparam: int = 0
    dparam: float = 0.0
    sparam: str = ""


def row_action(index: int) -> str:
    """The action string for the panel row at ``index``."""
    return "row-%d" % index


def _number(value: Any) -> Any:
    """The value if it is a real number, else TypeError.

    ``bool`` is rejected even though it subclasses ``int``: a boolean is never a key code
    or a coordinate, and silently accepting ``True`` as X=1 is exactly the kind of coercion
    that hides a caller's bug. Numeric strings are rejected too — an event is not parsed,
    it is routed.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError("not a number: %r" % (value,))
    return value


def _route(event: ChartEvent, hit_test: Any, rects: Sequence[Any]) -> str:
    """Dispatch one event. May raise; :func:`route_event` is the total wrapper."""
    event_id = event.id
    if isinstance(event_id, bool) or not isinstance(event_id, int):
        return IGNORE

    if event_id == CHARTEVENT_CHART_CHANGE:
        return RELAYOUT

    if event_id == CHARTEVENT_KEYDOWN:
        return "key:%d" % int(_number(event.lparam))

    if event_id == CHARTEVENT_OBJECT_CLICK:
        # MQL5 passes the click X in lparam and Y in dparam; hit_test resolves the row.
        index = hit_test(rects, int(_number(event.lparam)), float(_number(event.dparam)))
        if isinstance(index, bool) or not isinstance(index, int):
            return IGNORE
        if not 0 <= index < len(rects):
            return IGNORE
        return row_action(index)

    return IGNORE


def route_event(event: ChartEvent, hit_test: Any, rects: Sequence[Any]) -> str:
    """Map a chart event to an action string. Never raises.

    ``hit_test`` has the layout package's signature ``hit_test(rects, px, py) -> index|None``
    and is injected so the routing can be exercised without real geometry. ``rects`` is
    passed through untouched — routing is pure.

    Returns one of: ``"row-<index>"`` (object click on that row), ``"relayout"`` (chart
    change), ``"key:<code>"`` (key down), or ``"ignore"`` (everything else, including every
    malformed input).
    """
    try:
        return _route(event, hit_test, rects)
    except Exception:                      # noqa: BLE001 - total by design: never reach the
        return IGNORE                      # terminal's event loop with an exception.
