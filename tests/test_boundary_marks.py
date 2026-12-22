"""Tests for the boundary-mark guard.

MEASURED DEFECT this guard exists to catch: two of the six fleet books book every one of their
winning trades at 23:59:59 on the last day of the year -- the tester closing an open position at
the year boundary. Their "gross edge" is a mark-to-market, not a trading result. Nothing in the
programme detected it, and the figure became the fleet's best measured edge.

A winner at a year boundary is not a strategy exit. This module measures how much of a book's
winning P&L is booked there.
"""
import pytest

from mql5bots.analysis.boundary import boundary_mark_share, is_boundary_timestamp


class TestIsBoundaryTimestamp:
    def test_the_measured_shape_is_a_boundary(self):
        assert is_boundary_timestamp("2019.12.30 23:59:59") is True
        assert is_boundary_timestamp("2019.12.31 23:59:59") is True

    def test_an_ordinary_intraday_close_is_not(self):
        assert is_boundary_timestamp("2019.01.02 10:30:40") is False
        assert is_boundary_timestamp("2021.07.14 15:00:00") is False

    def test_the_final_hour_of_the_final_day_only(self):
        assert is_boundary_timestamp("2019.12.30 22:59:59") is False
        assert is_boundary_timestamp("2019.12.30 23:00:00") is True

    def test_january_first_is_not_a_year_end(self):
        assert is_boundary_timestamp("2019.01.01 23:59:59") is False

    def test_an_unparseable_timestamp_is_not_measured(self):
        assert is_boundary_timestamp("") is None
        assert is_boundary_timestamp("not a time") is None


class TestBoundaryMarkShare:
    def test_a_book_booked_entirely_at_year_end_is_fully_marked(self):
        times = ["2019.12.30 23:59:59", "2020.12.30 23:59:59", "2021.12.30 23:59:59"]
        assert boundary_mark_share(times) == pytest.approx(1.0)

    def test_a_book_with_intraday_winners_is_barely_marked(self):
        times = ["2019.01.02 10:30:40", "2019.01.18 16:19:40",
                 "2019.03.04 09:12:00", "2019.12.30 23:59:59"]
        assert boundary_mark_share(times) == pytest.approx(0.25)

    def test_an_empty_book_is_not_measured(self):
        assert boundary_mark_share([]) is None

    def test_unparseable_entries_are_excluded_from_the_denominator(self):
        times = ["2019.12.30 23:59:59", "garbage"]
        assert boundary_mark_share(times) == pytest.approx(1.0)
