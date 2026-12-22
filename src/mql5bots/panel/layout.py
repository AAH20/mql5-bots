"""
Pure-geometry panel layout.

No rendering, no MQL5, no third-party dependency: this is arithmetic over rectangles, so the
layout can be unit-tested without a terminal and reused by any renderer.

Two invariants hold for every non-degenerate panel and are pinned by tests/test_layout.py:

* Row rectangles NEVER overlap each other — even when ``gap`` is zero, because Rect.overlaps
  is a shared-INTERIOR test (edge-to-edge touching is not an overlap) and Rect.contains is
  half-open on both axes.
* Row rectangles NEVER escape the panel's outer bounds, which are
  ``Rect(origin_x, origin_y, width, rows*row_height + (rows-1)*gap)``.

The half-open convention makes hit-testing unambiguous: a point on a shared edge belongs to
exactly one rectangle, so ``hit_test`` returns a single index rather than an arbitrary pick.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Sequence


@dataclass(frozen=True)
class Rect:
    """An axis-aligned rectangle. Immutable and value-typed."""

    x: float
    y: float
    w: float
    h: float

    def contains(self, px: float, py: float) -> bool:
        """True if (px, py) lies inside the rectangle. Half-open: x <= px < x+w, y <= py < y+h."""
        return self.x <= px < self.x + self.w and self.y <= py < self.y + self.h

    def overlaps(self, other: "Rect") -> bool:
        """True only when the two rectangles share an interior area.

        Strict inequalities, so rectangles that merely touch along an edge (the zero-gap
        case) are reported as NOT overlapping.
        """
        return (self.x < other.x + other.w and other.x < self.x + self.w
                and self.y < other.y + other.h and other.y < self.y + self.h)


def layout_panel(origin_x: float, origin_y: float, width: float, rows: int,
                 row_height: float, gap: float) -> List[Rect]:
    """Stack ``rows`` rectangles of height ``row_height`` downward from ``origin_y``.

    Consecutive rows are separated by ``gap``. Returns ``[]`` for a degenerate panel
    (no rows, or non-positive row height or width) instead of raising.
    """
    if rows <= 0 or row_height <= 0.0 or width <= 0.0:
        return []
    out: List[Rect] = []
    y = float(origin_y)
    for _ in range(int(rows)):
        out.append(Rect(float(origin_x), y, float(width), float(row_height)))
        y += float(row_height) + float(gap)
    return out


def hit_test(rects: Sequence[Rect], px: float, py: float) -> Optional[int]:
    """Index of the rectangle containing (px, py), or None if no rectangle does."""
    for i, r in enumerate(rects):
        if r.contains(px, py):
            return i
    return None
