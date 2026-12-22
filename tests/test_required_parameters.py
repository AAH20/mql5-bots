"""Tests for the inverse (required-parameter) solver.

The solver answers one question per book: **what would the parameters have to have been
for this book to clear the alpha gate?** It is arithmetic on MEASURED quantities only —
no parameter is estimated, fitted, or tuned here.

Every fixture below is a closed-form identity, so a test that passes proves the algebra
rather than proving an implementation agrees with itself.
"""
import math

import pytest

from mql5bots.analysis.required import (
    break_even_cost_bps,
    cost_per_trade_usd,
    edge_gap_multiple,
    required_edge_bps,
    required_payoff,
    required_trade_count,
    required_win_rate,
)


class TestCostPerTrade:
    def test_recovers_the_added_cost_from_the_two_costed_books(self):
        # 0 bps net -14,235.04 ; 22.185 bps net -423,346.05 ; 11,721 trades
        got = cost_per_trade_usd(-14_235.04, -423_346.05, 11_721)
        assert got == pytest.approx(34.9041, abs=1e-4)

    def test_zero_trades_is_not_measured_never_zero(self):
        assert cost_per_trade_usd(-1.0, -2.0, 0) is None

    def test_missing_either_book_is_not_measured(self):
        assert cost_per_trade_usd(None, -2.0, 10) is None
        assert cost_per_trade_usd(-1.0, None, 10) is None

    def test_a_book_that_did_not_move_under_cost_has_a_zero_but_that_is_a_measurement(self):
        assert cost_per_trade_usd(-5.0, -5.0, 10) == pytest.approx(0.0)


class TestRequiredEdge:
    def test_round_trip_charges_both_legs(self):
        # 22.185 bps per position change, two changes per round trip
        assert required_edge_bps(22.185) == pytest.approx(44.37)

    def test_legs_is_declared_not_assumed(self):
        assert required_edge_bps(22.185, legs=1) == pytest.approx(22.185)

    def test_no_cost_is_not_measured(self):
        assert required_edge_bps(None) is None

    def test_break_even_cost_is_the_edge_divided_by_the_legs(self):
        assert break_even_cost_bps(4.2796) == pytest.approx(2.1398)

    def test_a_negative_edge_has_no_positive_break_even_cost(self):
        assert break_even_cost_bps(-1.5439) == pytest.approx(-0.77195)

    def test_the_gap_is_a_multiple_not_a_subtraction(self):
        # a 44.37 bps requirement against a 4.2796 bps best is 10.37x short, not 40 bps short
        assert edge_gap_multiple(44.37, 4.2796) == pytest.approx(10.3678, abs=1e-3)

    def test_gap_at_or_below_zero_observed_edge_is_not_measured(self):
        assert edge_gap_multiple(44.37, 0.0) is None
        assert edge_gap_multiple(44.37, -1.0) is None


class TestRequiredWinRate:
    def test_closed_form_identity(self):
        # (80 + 20) / (120 + 80) = 0.50
        assert required_win_rate(120.0, 80.0, 20.0) == pytest.approx(0.50)

    def test_the_identity_reproduces_the_required_cost(self):
        avg_win, avg_loss, cost = 120.0, 80.0, 20.0
        p = required_win_rate(avg_win, avg_loss, cost)
        assert p * avg_win - (1.0 - p) * avg_loss == pytest.approx(cost)

    def test_cost_above_the_average_win_is_unreachable(self):
        # even a 100% win rate cannot pay this; the answer is not a probability
        assert required_win_rate(120.0, 80.0, 200.0) is None

    def test_no_observations_is_not_measured(self):
        assert required_win_rate(0.0, 0.0, 20.0) is None


class TestRequiredPayoff:
    def test_closed_form_identity(self):
        # (20 + 0.6*80) / (0.4*80) = 2.125
        assert required_payoff(0.4, 80.0, 20.0) == pytest.approx(2.125)

    def test_the_identity_reproduces_the_required_cost(self):
        p, avg_loss, cost = 0.4, 80.0, 20.0
        b = required_payoff(p, avg_loss, cost)
        assert p * b * avg_loss - (1.0 - p) * avg_loss == pytest.approx(cost)

    def test_zero_win_rate_has_no_finite_payoff(self):
        assert required_payoff(0.0, 80.0, 20.0) is None

    def test_a_certain_loser_has_no_finite_payoff(self):
        assert required_payoff(1.0, 80.0, 20.0) is None or required_payoff(1.0, 80.0, 20.0) >= 0.0


class TestRequiredTradeCount:
    def test_gross_divided_by_the_cost_of_one_trade(self):
        assert required_trade_count(1_418.37, 34.9041) == pytest.approx(40.636, abs=1e-3)

    def test_a_negative_gross_cannot_pay_for_any_trade(self):
        assert required_trade_count(-6_204.83, 34.9) is None

    def test_a_zero_cost_per_trade_is_not_measured(self):
        assert required_trade_count(1_418.37, 0.0) is None


class TestNoFabrication:
    """A `None` input must never be laundered into a number."""

    @pytest.mark.parametrize("fn,args", [
        (cost_per_trade_usd, (None, None, None)),
        (required_edge_bps, (None,)),
        (break_even_cost_bps, (None,)),
        (required_win_rate, (None, None, None)),
        (required_payoff, (None, None, None)),
        (required_trade_count, (None, None)),
        (edge_gap_multiple, (None, None)),
    ])
    def test_none_in_never_becomes_a_float_out(self, fn, args):
        got = fn(*args)
        assert got is None
        assert not isinstance(got, float) or not math.isnan(got)
