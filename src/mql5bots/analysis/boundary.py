"""Boundary-mark detection: is a book's edge a trade, or a year-end valuation?

MEASURED DEFECT this module exists to catch. `Apex_VolExpansion` and `Apex_ExecutionAC` book
**every** winning trade at `23:59:59` on the last trading day of the year — the tester closing an
open position at the year boundary and marking it to market. Their winning-trade counts are
capped by the EA's own position limit, not by the strategy:

    VolExpansion   21 winners over 28 years, never more than 1 in a year
    ExecutionAC    73 winners over 28 years, never more than 3 in a year  (InpMaxPositions = 3)

A winner at a year boundary is not a strategy exit. A book whose entire winning P&L is booked
there has no realised edge at all, whatever its gross column says. The share below is the test.
"""
from typing import Optional, Sequence

__all__ = ["is_boundary_timestamp", "boundary_mark_share"]


def _parse(ts: str):
    """'2019.12.30 23:59:59' -> (2019, 12, 30, 23, 59, 59). None when it does not parse."""
    if not isinstance(ts, str) or len(ts) < 19:
        return None
    try:
        date_part, time_part = ts.strip().split(" ")
        y, mo, d = (int(x) for x in date_part.split("."))
        hh, mm, ss = (int(x) for x in time_part.split(":"))
    except (ValueError, AttributeError):
        return None
    return y, mo, d, hh, mm, ss


def is_boundary_timestamp(ts: str) -> Optional[bool]:
    """True when a deal was booked in the FINAL HOUR of the year's last trading day.

    The tester's own boundary close lands at 23:59:59 on 30 or 31 December. Only that hour
    counts: a 22:59 close is an ordinary exit, and 1 January is the next year's start.
    None when the timestamp cannot be parsed -- never False, because an unreadable row is not
    evidence either way.
    """
    p = _parse(ts)
    if p is None:
        return None
    _, mo, d, hh, _, _ = p
    return mo == 12 and d in (30, 31) and hh == 23


def boundary_mark_share(times: Sequence[str]) -> Optional[float]:
    """Fraction of the supplied deal times that are year-boundary marks.

    Unparseable timestamps are EXCLUDED from the denominator: they are not evidence, and
    counting them as non-boundary would understate the share on a partially-readable book.
    None when nothing is parseable.
    """
    parsed = [is_boundary_timestamp(t) for t in (times or [])]
    known = [b for b in parsed if b is not None]
    if not known:
        return None
    return sum(1 for b in known if b) / float(len(known))
