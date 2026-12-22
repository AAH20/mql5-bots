"""The forward gate must REFUSE the cases that would let a contaminated test pass.

A forward evaluator that returns a verdict on in-sample data is worse than no evaluator: it would
launder the 4,785-trial search into a one-trial certification. Each refusal below is a case that
must never reach a verdict.
"""
import pytest

from mql5bots.analysis.forward import MIN_FORWARD_TRADES, forward_verdict


def _trades(n, start_month=11, year=2026, pnl=10.0):
    out = []
    for i in range(n):
        m = start_month + (i // 28)
        y = year + (m - 1) // 12
        mm = ((m - 1) % 12) + 1
        out.append({"time": "%04d-%02d-%02dT12:00:00" % (y, mm, (i % 28) + 1),
                    "pnl_usd": pnl, "notional_usd": 8000.0})
    return out


def test_a_window_containing_historical_trades_is_refused():
    trades = _trades(80)
    trades[0]["time"] = "2019-03-04T10:00:00"      # in-sample
    out = forward_verdict(trades, registered_at="2026-10-21")
    assert out["status"] == "REFUSED"
    assert out["reason"] == "CONTAMINATED_WINDOW"


def test_a_sample_below_the_declared_minimum_is_refused():
    out = forward_verdict(_trades(MIN_FORWARD_TRADES - 1))
    assert out["status"] == "REFUSED"
    assert out["reason"] == "SAMPLE_BELOW_MINIMUM"


def test_no_trades_is_refused_not_a_zero():
    out = forward_verdict([])
    assert out["status"] == "REFUSED"
    assert out["reason"] == "NO_FORWARD_TRADES"
    assert "net_usd" not in out          # no zero is invented


def test_an_incomplete_row_is_refused():
    trades = _trades(70)
    trades[3]["pnl_usd"] = None
    out = forward_verdict(trades)
    assert out["status"] == "REFUSED"
    assert out["reason"] == "INCOMPLETE_TRADE_ROWS"


def test_a_clean_forward_book_is_evaluated_at_one_trial():
    out = forward_verdict(_trades(120, pnl=25.0), phi_of_sharpe=lambda s: 0.99,
                          buyhold_total_return=-0.05)
    assert out["status"] == "EVALUATED"
    assert out["declared_trials"] == 1
    assert out["net_usd"] == pytest.approx(120 * 25.0)
    assert out["conditions"]["deflated_sharpe_ge_0_97_at_one_trial"]["passed"] is True


def test_a_losing_forward_book_fails_the_net_condition():
    out = forward_verdict(_trades(120, pnl=-5.0), phi_of_sharpe=lambda s: 0.99)
    assert out["conditions"]["positive_net_at_venue_cost"]["passed"] is False
    assert out["gate_passed"] is False


def test_a_missing_statistic_is_not_measured_never_passed():
    out = forward_verdict(_trades(120, pnl=25.0))       # no phi_of_sharpe supplied
    c = out["conditions"]["deflated_sharpe_ge_0_97_at_one_trial"]
    assert c["value"] is None
    assert c["passed"] is False
