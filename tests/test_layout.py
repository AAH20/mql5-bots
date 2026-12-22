"""
TDD contract for pure-geometry panel layout.

Written before the implementation. This module is pure geometry: no rendering, no MQL5, no
third-party dependency. The invariants a panel layout must never break are stated once here:
generated row rectangles never overlap each other, never escape the panel's outer bounds, and
hit-testing a point resolves to exactly one row (or None outside).

Boundary convention is half-open on both axes: a Rect owns x <= px < x+w and y <= py < y+h.
That makes a point on a shared edge belong to exactly one rectangle, so hit_test is unambiguous.
"""
from __future__ import annotations

from mql5bots.panel.layout import Rect, hit_test, layout_panel


def _panel(rows=10, row_height=20.0, gap=4.0, width=200.0, origin=(10.0, 50.0)):
    ox, oy = origin
    rects = layout_panel(ox, oy, width, rows, row_height, gap)
    total_h = rows * row_height + (rows - 1) * gap
    return rects, Rect(ox, oy, width, total_h)


# --------------------------------------------------------------------------- Rect basics

def test_rect_contains_is_half_open_on_both_axes():
    r = Rect(10.0, 20.0, 30.0, 40.0)
    assert r.contains(10.0, 20.0)          # top-left corner is inside
    assert r.contains(39.999, 59.999)      # just inside the far edges
    assert not r.contains(40.0, 30.0)      # right edge is excluded
    assert not r.contains(20.0, 60.0)      # bottom edge is excluded
    assert not r.contains(9.9, 30.0)
    assert not r.contains(20.0, 19.9)


def test_rect_overlaps_only_on_shared_interior():
    a = Rect(0.0, 0.0, 10.0, 10.0)
    b = Rect(5.0, 5.0, 10.0, 10.0)
    assert a.overlaps(b) and b.overlaps(a)
    # Edge-to-edge touching is NOT an overlap (no shared interior).
    assert not a.overlaps(Rect(10.0, 0.0, 5.0, 10.0))
    assert not a.overlaps(Rect(0.0, 10.0, 10.0, 5.0))
    # Fully disjoint.
    assert not a.overlaps(Rect(100.0, 100.0, 1.0, 1.0))


def test_rect_is_frozen_and_value_typed():
    r = Rect(1.0, 2.0, 3.0, 4.0)
    assert r == Rect(1.0, 2.0, 3.0, 4.0)
    try:
        r.x = 99.0
    except Exception:                      # frozen dataclass raises
        pass
    else:
        raise AssertionError("Rect must be immutable (frozen)")


# --------------------------------------------------------------------------- layout

def test_no_two_rects_overlap_for_a_ten_row_panel():
    rects, _ = _panel(rows=10)
    assert len(rects) == 10
    for i in range(len(rects)):
        for j in range(i + 1, len(rects)):
            assert not rects[i].overlaps(rects[j]), (
                "rows %d and %d overlap: %r vs %r" % (i, j, rects[i], rects[j]))


def test_no_two_rects_overlap_even_with_zero_gap():
    rects, _ = _panel(rows=10, gap=0.0)
    for i in range(len(rects)):
        for j in range(i + 1, len(rects)):
            assert not rects[i].overlaps(rects[j])


def test_every_rect_is_within_the_outer_bounds():
    rects, outer = _panel(rows=10)
    for idx, r in enumerate(rects):
        assert r.x >= outer.x
        assert r.y >= outer.y
        assert r.x + r.w <= outer.x + outer.w
        assert r.y + r.h <= outer.y + outer.h
        # Every corner of the row must resolve back to this same row.
        assert hit_test(rects, r.x, r.y) == idx


def test_rows_are_ordered_top_to_bottom_and_share_the_origin_x():
    rects, _ = _panel(rows=10, row_height=20.0, gap=4.0, origin=(10.0, 50.0))
    assert rects[0].y == 50.0
    for prev, cur in zip(rects, rects[1:]):
        assert cur.y == prev.y + prev.h + 4.0     # stacked with the gap between them
    assert all(r.x == 10.0 for r in rects)
    assert all(r.w == 200.0 for r in rects)


# --------------------------------------------------------------------------- hit_test

def test_hit_test_returns_the_right_index_for_a_point_in_row_three():
    rects, _ = _panel(rows=10)
    row3 = rects[3]
    px, py = row3.x + row3.w / 2.0, row3.y + row3.h / 2.0
    assert hit_test(rects, px, py) == 3


def test_hit_test_returns_none_outside_every_rect():
    rects, outer = _panel(rows=10)
    assert hit_test(rects, -1000.0, -1000.0) is None
    assert hit_test(rects, 10_000.0, 10_000.0) is None
    assert hit_test(rects, outer.x + outer.w / 2.0, outer.y - 1.0) is None      # above
    assert hit_test(rects, outer.x + outer.w / 2.0, outer.y + outer.h + 1.0) is None  # below
    assert hit_test([], 0.0, 0.0) is None


def test_hit_test_is_unambiguous_on_a_shared_edge_with_zero_gap():
    rects, _ = _panel(rows=4, gap=0.0)
    edge = rects[0].y + rects[0].h            # boundary between row 0 and row 1
    assert hit_test(rects, rects[0].x + 1.0, edge) == 1


# --------------------------------------------------------------------------- degenerate

def test_a_zero_height_panel_returns_empty_without_raising():
    assert layout_panel(0.0, 0.0, 200.0, rows=5, row_height=0.0, gap=2.0) == []
    assert layout_panel(0.0, 0.0, 200.0, rows=0, row_height=20.0, gap=2.0) == []
    assert layout_panel(0.0, 0.0, 0.0, rows=5, row_height=20.0, gap=2.0) == []
