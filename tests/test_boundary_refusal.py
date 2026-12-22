"""A required win rate computed on a boundary-marked book is arithmetic on an artefact.

The guard's job: refuse to emit a win-rate or payoff requirement for a book whose winning trades
are booked at the tester's year boundary, because those are marks, not exits. This is the wiring
test -- the boundary module existing and being tested elsewhere is not enough; the reporting path
must CALL it.
"""
import pytest

from mql5bots.analysis.required import BOUNDARY_SHARE_REFUSAL, book_requirements


class TestBoundaryRefusal:
    def test_a_fully_marked_book_gets_no_requirement(self):
        out = book_requirements(avg_win=300.0, avg_loss=6.0, measured_win_rate=0.0216,
                                cost_per_trade=34.0, boundary_share=1.0)
        assert out["boundary_marked"] is True
        assert out["win_rate"] is None
        assert out["payoff_ratio"] is None
        assert out["reason"] == "BOUNDARY_MARKED"

    def test_a_majority_marked_book_is_also_refused(self):
        # VolExpansion measures 0.7143 and ExecutionAC 0.6438 -- both must be refused
        for share in (0.7143, 0.6438):
            out = book_requirements(300.0, 6.0, 0.05, 34.0, share)
            assert out["boundary_marked"] is True
            assert out["win_rate"] is None

    def test_an_intraday_book_keeps_its_requirement(self):
        # FadeExtreme 0.001, SessionBreak 0.0, GoldTrend 0.002
        out = book_requirements(avg_win=120.0, avg_loss=80.0, measured_win_rate=0.4,
                                cost_per_trade=20.0, boundary_share=0.002)
        assert out["boundary_marked"] is False
        assert out["win_rate"] == pytest.approx(0.50)
        assert out["payoff_ratio"] == pytest.approx(2.125)

    def test_the_threshold_is_declared_as_data(self):
        assert 0.0 < BOUNDARY_SHARE_REFUSAL < 1.0
        out = book_requirements(300.0, 6.0, 0.05, 34.0, BOUNDARY_SHARE_REFUSAL)
        assert out["boundary_marked"] is True

    def test_an_unmeasured_share_does_not_refuse_silently(self):
        # no deal evidence at all -> the requirement machinery still returns None on its own terms
        out = book_requirements(avg_win=None, avg_loss=None, measured_win_rate=None,
                                cost_per_trade=None, boundary_share=None)
        assert out["boundary_marked"] is False
        assert out["win_rate"] is None
        assert out["payoff_ratio"] is None
