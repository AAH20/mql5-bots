"""
TDD contract for the OnChartEvent router (MQL5 chart-event analogue).

Written BEFORE the implementation. This module is the pure decision half of the on-chart
panel: it turns a raw chart event into an action string and does nothing else. No rendering,
no MQL5, no third-party dependency — so it can be unit-tested without a terminal.

The contract mirrors MQL5's ``void OnChartEvent(const int id, const long &lparam,
const double &dparam, const string &sparam)`` (MQL5 Programming for Traders §5.9.1, §5.9.4,
§5.9.6; MQL5 reference "Types of Chart Events"):

  * CHARTEVENT_OBJECT_CLICK carries the click X in lparam and Y in dparam, and is routed by
    the layout's hit_test index -> "row-<index>";
  * CHARTEVENT_CHART_CHANGE (chart resized or its properties changed) -> "relayout";
  * CHARTEVENT_KEYDOWN carries the pressed key code in lparam -> "key:<code>";
  * every other id, and anything malformed, -> "ignore".

The one invariant that matters more than any of the routings: route_event is TOTAL. A panel
handler that raises inside OnChartEvent takes the chart's event loop with it, so an unknown
or malformed event MUST return "ignore" instead of propagating. That is asserted directly,
not assumed.
"""
from __future__ import annotations

from mql5bots.panel.layout import Rect, hit_test, layout_panel
from mql5bots.panel.onchart_event import (
    CHARTEVENT_CHART_CHANGE,
    CHARTEVENT_CLICK,
    CHARTEVENT_KEYDOWN,
    CHARTEVENT_OBJECT_CLICK,
    ChartEvent,
    row_action,
    route_event,
)


def _panel(rows=6, row_height=20.0, gap=4.0, width=200.0, origin=(10.0, 50.0)):
    ox, oy = origin
    return layout_panel(ox, oy, width, rows, row_height, gap)


def _click(rects, index):
    """A CHARTEVENT_OBJECT_CLICK at the centre of rects[index] (X in lparam, Y in dparam)."""
    r = rects[index]
    return ChartEvent(CHARTEVENT_OBJECT_CLICK,
                      lparam=int(r.x + r.w / 2.0),
                      dparam=float(r.y + r.h / 2.0),
                      sparam="Panel-Row-%d" % index)


# --------------------------------------------------------------------- the event struct

def test_chart_event_mirrors_the_mql5_onchartevent_signature():
    ev = ChartEvent(CHARTEVENT_OBJECT_CLICK, 181, 113.0, "Panel-Row-2")
    assert (ev.id, ev.lparam, ev.dparam, ev.sparam) == (
        CHARTEVENT_OBJECT_CLICK, 181, 113.0, "Panel-Row-2")
    assert ev == ChartEvent(CHARTEVENT_OBJECT_CLICK, 181, 113.0, "Panel-Row-2")
    # An event with no extra payload (CHARTEVENT_CHART_CHANGE passes none) is still valid.
    bare = ChartEvent(CHARTEVENT_CHART_CHANGE)
    assert (bare.lparam, bare.dparam, bare.sparam) == (0, 0.0, "")


def test_chart_event_is_immutable():
    ev = ChartEvent(CHARTEVENT_CHART_CHANGE)
    try:
        ev.id = CHARTEVENT_KEYDOWN
    except Exception:                      # frozen dataclass raises
        pass
    else:
        raise AssertionError("ChartEvent must be immutable (frozen)")


def test_event_constants_match_the_documented_enum():
    assert CHARTEVENT_KEYDOWN == 0
    assert CHARTEVENT_CLICK == 5
    assert CHARTEVENT_OBJECT_CLICK == 6
    assert CHARTEVENT_CHART_CHANGE == 9


# --------------------------------------------------------------------- routing

def test_object_click_on_rect_index_two_returns_the_row_two_action():
    rects = _panel()
    assert route_event(_click(rects, 2), hit_test, rects) == "row-2"


def test_every_row_routes_to_its_own_action():
    rects = _panel(rows=6)
    for i in range(len(rects)):
        assert route_event(_click(rects, i), hit_test, rects) == row_action(i) == "row-%d" % i


def test_object_click_routes_by_the_hit_test_index_not_by_sparam():
    rects = _panel()
    # sparam deliberately disagrees with the coordinates: the index decides, not the name.
    ev = ChartEvent(CHARTEVENT_OBJECT_CLICK,
                    lparam=int(rects[4].x + 1.0), dparam=float(rects[4].y + 1.0),
                    sparam="Panel-Row-2")
    assert route_event(ev, hit_test, rects) == "row-4"


def test_object_click_passes_lparam_as_x_and_dparam_as_y():
    seen = []

    def recording(rects, px, py):
        seen.append((px, py))
        return None

    route_event(ChartEvent(CHARTEVENT_OBJECT_CLICK, lparam=181, dparam=113.0), recording, [])
    assert seen == [(181, 113.0)], "X must come from lparam and Y from dparam"


def test_chart_change_routes_to_relayout():
    rects = _panel()
    assert route_event(ChartEvent(CHARTEVENT_CHART_CHANGE), hit_test, rects) == "relayout"


def test_keydown_routes_to_key_with_the_pressed_code():
    rects = _panel()
    assert route_event(ChartEvent(CHARTEVENT_KEYDOWN, lparam=46), hit_test, rects) == "key:46"
    assert route_event(ChartEvent(CHARTEVENT_KEYDOWN, lparam=27), hit_test, rects) == "key:27"


def test_a_plain_chart_click_is_not_routed_by_hit_test():
    rects = _panel()
    # CHARTEVENT_CLICK also carries X/Y, but it is a click on the CHART, not on a row.
    ev = ChartEvent(CHARTEVENT_CLICK, lparam=int(rects[2].x + 1.0), dparam=float(rects[2].y + 1.0))
    assert route_event(ev, hit_test, rects) == "ignore"


# --------------------------------------------------------------------- ignore paths

def test_a_click_outside_every_rect_returns_ignore():
    rects = _panel()
    above = ChartEvent(CHARTEVENT_OBJECT_CLICK, lparam=-1000, dparam=-1000.0)
    assert route_event(above, hit_test, rects) == "ignore"
    below = ChartEvent(CHARTEVENT_OBJECT_CLICK,
                       lparam=int(rects[0].x + 1.0), dparam=10_000.0)
    assert route_event(below, hit_test, rects) == "ignore"
    # No rows at all: nothing can be hit.
    assert route_event(_click(rects, 2), hit_test, []) == "ignore"


def test_unknown_event_id_returns_ignore_without_raising():
    rects = _panel()
    for unknown in (999, 123_456, -7, 65_535, 2, 3, 4, 7, 8):
        assert route_event(ChartEvent(unknown), hit_test, rects) == "ignore"


def test_malformed_events_return_ignore_without_raising():
    rects = _panel()
    malformed = (
        ChartEvent(None),
        ChartEvent("banana"),
        ChartEvent(3.5),
        ChartEvent(True),
        ChartEvent(CHARTEVENT_KEYDOWN, lparam=None),
        ChartEvent(CHARTEVENT_KEYDOWN, lparam="46"),
        ChartEvent(CHARTEVENT_OBJECT_CLICK, lparam=None, dparam=None),
        ChartEvent(CHARTEVENT_OBJECT_CLICK, lparam="x", dparam="y"),
        None,
    )
    for ev in malformed:
        assert route_event(ev, hit_test, rects) == "ignore", "malformed event %r must not raise" % (ev,)


def test_a_hit_test_that_raises_is_not_propagated():
    def boom(rects, px, py):
        raise RuntimeError("hit test exploded")

    assert route_event(ChartEvent(CHARTEVENT_OBJECT_CLICK, lparam=1, dparam=1.0),
                       boom, _panel()) == "ignore"


def test_an_out_of_range_index_from_hit_test_is_ignored():
    rects = _panel(rows=3)

    def wild(rects, px, py):
        return 99

    def negative(rects, px, py):
        return -1

    for bad in (wild, negative):
        assert route_event(ChartEvent(CHARTEVENT_OBJECT_CLICK, lparam=1, dparam=1.0),
                           bad, rects) == "ignore"


def test_routing_never_raises_for_any_id():
    rects = _panel()
    for event_id in list(range(-5, 30)) + [65_535, 10 ** 9, -(10 ** 9)]:
        out = route_event(ChartEvent(event_id), hit_test, rects)
        assert isinstance(out, str), "id %r must produce an action string" % (event_id,)


# --------------------------------------------------------------------- purity

def test_routing_is_pure_and_does_not_mutate_the_input_rects():
    rects = _panel(rows=6)
    before = list(rects)
    snapshot = [(r.x, r.y, r.w, r.h) for r in rects]

    for i in range(len(rects)):
        route_event(_click(rects, i), hit_test, rects)
    route_event(ChartEvent(CHARTEVENT_CHART_CHANGE), hit_test, rects)
    route_event(ChartEvent(CHARTEVENT_KEYDOWN, lparam=46), hit_test, rects)
    route_event(ChartEvent(999), hit_test, rects)

    assert rects == before
    assert [(r.x, r.y, r.w, r.h) for r in rects] == snapshot
    assert all(a is b for a, b in zip(rects, before)), "route_event must not replace rects"


def test_routing_the_same_event_twice_gives_the_same_answer():
    rects = _panel()
    ev = _click(rects, 2)
    assert route_event(ev, hit_test, rects) == route_event(ev, hit_test, rects) == "row-2"


def test_rect_is_the_layout_rect():
    # The router must accept the layout package's Rect unchanged, not a lookalike.
    assert Rect(0.0, 0.0, 1.0, 1.0).contains(0.5, 0.5)
