"""TDD contract for WAVE_FIX3 unit K4 — Apex_SessionBreak: the profit that could only arrive at
the clock.

WHAT THIS PINS
  1. THE MEASURED DEFECT — the exit census of the pre-K4 realised book is read off the report
     tables, and the geometry the rule is motivated by (a stop leg of full stop losses against a
     clock leg that is the ONLY source of winners) is COMPUTED, not asserted. Built on synthetic
     trades so the assertion is about the MECHANISM, not about the local corpus.
  2. THE COST IS MEASURED OFF THE FILLS — a BUY enters at the ASK while its reference is a BID, a
     SELL enters at the BID, so the difference between the two gaps IS the spread. A reader that
     assumed a spread instead of measuring one would pass a fabricated number.
  3. THE CHURN IS TESTED AGAINST THE DESIGN'S OWN CEILING — the contract allows ONE breakout per
     session DIRECTION, so two trades a day is the ceiling. A same-day same-direction duplicate or
     an entry taken while a position was open is a VIOLATION and is counted as one.
  4. THE FIX IN THE .mq5 — ``req.tp`` carries the MIRRORED target, both entry sites pass it, a
     target on the wrong side is refused, the G4 close-naming pins still hold, and there is still
     exactly ONE ``OrderSend(`` call site so the fleet's static gate holds. Parity must be clean.
  5. THE LABELLED PORT — the mirrored target is an ORDER FIELD on the SAME entry, so it CANNOT add
     a round trip; the port measures that (the churn cost that killed the VolExpansion take-profit
     does not apply here).
  6. THE MEASUREMENT DISCIPLINE — ``None`` is NOT MEASURED, a losing book can never derive
     ``fixed``, and M1's decisive condition (beat the alternative) is exercised.
  7. INTEGRATION (skips cleanly when the local corpus/reports are absent): the pre-K4 census
     (1,401 trades / 818 stop / 583 clock / realised -720.54), every clock exit at exactly 5.0 h,
     the recorded baseline (-221.12 all years, -78.40 TEST), and — when this unit's grid is on
     disk — the modified bot's own census.

Run: /usr/bin/python3 -m pytest tests/test_fix3_session_break.py
"""
from __future__ import annotations

import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (os.path.join(ROOT, "src"), ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from harness.parity import check_ea  # noqa: E402
from mql5bots.core import Bar  # noqa: E402
from mql5bots.respec import k4_session_break as k4  # noqa: E402

EA_PATH = os.path.join(ROOT, "mql5", "Apex_SessionBreak.mq5")
RECORD = os.path.join(ROOT, "out", "wave_fix3", "K4.json")
MODIFIED = os.path.join(ROOT, "out", "wave_fix3", "k4_reports", "modified")
PRE_K4 = os.path.join(ROOT, "out", "wave_fix2", "g4_reports", "fixed")
BASELINE = os.path.join(ROOT, "out", "wave_fix2", "g4_reports", "baseline")

H = 3600


# --------------------------------------------------------------------------------- builders
def _trade(dir_, entry_t, entry_px, exit_t, exit_px, pnl, comment, year=2019, order=1):
    return {"dir": dir_, "entry_time": entry_t, "entry_price": entry_px, "exit_time": exit_t,
            "exit_price": exit_px, "pnl": pnl, "comment": comment, "year": year, "volume": 0.07,
            "entry_order": order, "exit_order": order + 1, "stop": None,
            "realized": comment.strip().lower() != "end of test"}


def _bar(t, close):
    return Bar(time=t, open=close, high=close, low=close, close=close, tick_volume=1.0)


T0 = 1_546_344_000          # 2019-01-01 12:00:00 UTC


def _three_trades():
    """Two full stop losses and one clock exit that won — the census the rule is motivated by."""
    return [
        _trade("buy", T0, 1.10000, T0 + 2 * H, 1.09840, -11.2, "sl 1.09840", order=1),
        _trade("sell", T0 + 24 * H, 1.10000, T0 + 25 * H, 1.10160, -11.2, "sl 1.10160", order=3),
        _trade("buy", T0 + 48 * H, 1.10000, T0 + 53 * H, 1.10240, 16.8, "Apex_SessionBreak",
               order=5),
    ]


# ------------------------------------------------------- (1) the measured exit geometry
def test_exit_census_splits_the_stop_leg_from_the_clock_leg():
    geo = k4.exit_geometry(_three_trades())
    assert geo["trades"] == 3
    assert geo["stop_exits"] == 2 and geo["clock_exits"] == 1 and geo["boundary_exits"] == 0
    assert geo["stop_winners"] == 0, "a stop exit can never be a winner on this book"
    assert geo["clock_winners"] == 1
    assert geo["stop_mean_pips"] == pytest.approx(-16.0, abs=0.01)
    assert geo["clock_mean_pips"] == pytest.approx(24.0, abs=0.01)


def test_the_payoff_and_the_break_even_win_rate_are_derived_not_declared():
    geo = k4.exit_geometry(_three_trades())
    # mean win 16.8, mean loss 11.2 -> payoff 1.5, break-even 1/(1+1.5) = 40%
    assert geo["payoff_ratio"] == pytest.approx(1.5, abs=1e-6)
    assert geo["break_even_win_rate"] == pytest.approx(0.4, abs=1e-6)
    assert geo["win_rate"] == pytest.approx(1.0 / 3.0, abs=1e-4)
    assert geo["win_rate_shortfall_pp"] == pytest.approx(6.67, abs=0.01)


def test_the_clock_legs_hold_is_the_signal_offset_not_the_hold_bars():
    """The EA stamps g_entryTime with the SIGNAL bar, so a 6-bar hold exits at 5.0 h. Measured."""
    geo = k4.exit_geometry(_three_trades())
    assert geo["clock_hold_h_value"] == float(k4.HOLD_BARS - 1) == 5.0
    assert geo["clock_hold_is_exactly_signal_offset"] is True
    assert k4.HOLD_BARS == 6, "the contract's own number must not be quietly restated"


def test_a_take_profit_close_is_its_own_exit_class_not_a_clock_exit():
    """``tp <price>`` is the TARGET. A reader that lumped it in with the clock would report the
    fix as having changed nothing, which is the opposite of the measurement."""
    trades = [
        _trade("buy", T0, 1.10000, T0 + H, 1.10160, 11.2, "tp 1.10160", order=1),
        _trade("sell", T0 + 24 * H, 1.10000, T0 + 25 * H, 1.09840, 11.2, "tp 1.09840", order=3),
        _trade("buy", T0 + 48 * H, 1.10000, T0 + 53 * H, 1.10240, 16.8, "Apex_SessionBreak",
               order=5),
    ]
    geo = k4.exit_geometry(trades)
    assert geo["target_exits"] == 2 and geo["clock_exits"] == 1 and geo["stop_exits"] == 0
    assert geo["target_winners"] == 2 and geo["clock_winners"] == 1


def test_an_empty_book_has_no_geometry_never_zeros():
    geo = k4.exit_geometry([])
    assert geo["trades"] == 0
    assert geo["payoff_ratio"] is None and geo["break_even_win_rate"] is None
    assert geo["win_rate"] is None


# --------------------------------------------------- (2) the cost is MEASURED off the fills
def test_the_spread_is_read_off_the_two_entry_gaps_not_assumed():
    """A BUY fills at the ASK, its reference is the BID; a SELL fills at the BID. The gap
    difference IS the spread. A fabricated spread would not reproduce this."""
    sig_t = T0 - H
    bars = [_bar(sig_t, 1.10000), _bar(T0, 1.10000), _bar(T0 + H, 1.10000)]
    trades = [
        _trade("buy", T0, 1.10000 + 0.00003, T0 + 2 * H, 1.09840, -11.0, "sl 1.09840"),
        _trade("sell", T0, 1.10000, T0 + 2 * H, 1.10160, -11.0, "sl 1.10160"),
    ]
    cost = k4.cost_attribution(trades, bars)
    assert cost["buy_entry_gap_pips"] == pytest.approx(0.3, abs=0.001)
    assert cost["sell_entry_gap_pips"] == pytest.approx(0.0, abs=0.001)
    assert cost["measured_spread_pips"] == pytest.approx(0.3, abs=0.001)
    assert cost["spread_cost_pips_total"] == pytest.approx(0.6, abs=0.01)
    assert cost["n"] == 2


def test_the_gross_book_is_the_realised_book_plus_the_cost_it_paid():
    bars = [_bar(T0 - H, 1.10000), _bar(T0, 1.10000)]
    trades = [
        _trade("buy", T0, 1.10000 + 0.00003, T0 + H, 1.09840, -11.0, "sl 1.09840", order=1),
        _trade("sell", T0, 1.10000, T0 + H, 1.10160, -11.0, "sl 1.10160", order=3),
    ]
    cost = k4.cost_attribution(trades, bars)
    # each leg realised -16 pips gross of the spread it paid; the spread is 0.3 pips a side
    assert cost["realised_pips_total"] == pytest.approx(-32.3, abs=0.02)
    assert cost["measured_spread_pips"] == pytest.approx(0.3, abs=0.001)
    assert cost["gross_pips_total_ex_spread"] == pytest.approx(-31.7, abs=0.02)
    assert cost["gross_pips_total_ex_spread"] > cost["realised_pips_total"], (
        "paying a spread makes the realised book WORSE than the gross book, never better")


# ------------------------------------------------- (3) churn against the design's own ceiling
def test_turnover_counts_the_violations_the_contract_forbids():
    trades = [
        _trade("buy", T0, 1.1, T0 + 2 * H, 1.1, 0.0, "sl 1.1", order=1),
        _trade("buy", T0 + H, 1.1, T0 + 5 * H, 1.1, 0.0, "sl 1.1", order=3),   # SAME direction,
        #                                                                        opened while open
        _trade("sell", T0 + 30 * H, 1.1, T0 + 35 * H, 1.1, 0.0, "Apex_SessionBreak", order=5),
    ]
    turn = k4.turnover(trades)
    assert turn["days_with_a_trade"] == 2
    assert turn["days_two_trades"] == 1
    assert turn["same_day_same_direction_duplicates"] == 1, (
        "one breakout per session DIRECTION is the contract; a duplicate is a violation")
    assert turn["entries_while_a_position_was_open"] == 1, (
        "the second buy opens while the first is still open")


def test_the_entry_hour_histogram_and_the_out_of_session_count_are_measured():
    trades = [
        _trade("buy", T0, 1.1, T0 + 2 * H, 1.1, 0.0, "sl 1.1"),                       # 12:00
        _trade("sell", T0 + 4 * H, 1.1, T0 + 6 * H, 1.1, 0.0, "sl 1.1"),              # 16:00
    ]
    turn = k4.turnover(trades)
    assert turn["entry_hours"] == {12: 1, 16: 1}
    assert turn["entries_outside_the_declared_session"] == 1, (
        "the declared session is [%d, %d): hour 16 is OUTSIDE it" % (k4.OPEN_HOUR,
                                                                    k4.OPEN_HOUR + k4.SESSION_HOURS))


# ------------------------------------------------------------------ (4) the fix in the .mq5
def _ea_source() -> str:
    with open(EA_PATH, "r", encoding="utf-8") as fh:
        return fh.read()


def test_the_entry_carries_the_mirrored_target():
    src = _ea_source()
    assert "req.tp        = takePrice;" in src, "SendDeal must write req.tp"
    assert "req.tp        = 0.0;" not in src, "the pre-fix zero target must be gone"
    assert "SendEntry(ORDER_TYPE_BUY, lots, px, close - stopDistance, close + stopDistance)" in src
    assert "SendEntry(ORDER_TYPE_SELL, lots, px, close + stopDistance, close - stopDistance)" in src


def test_the_target_is_mirrored_by_the_SAME_distance_the_stop_uses():
    """No new parameter: the target reuses the stopDistance the stop already computed."""
    src = _ea_source()
    assert src.count("stopDistance") >= 6
    assert "InpTakeProfit" not in src and "take_profit_atr" not in src, (
        "a NEW input would be a new parameter; the rule reuses the stop's own distance")


def test_a_target_on_the_wrong_side_is_refused_like_a_stop():
    src = _ea_source()
    assert "if(takePrice <= 0.0)" in src
    assert "if(type == ORDER_TYPE_BUY && takePrice <= price)" in src
    assert "if(type == ORDER_TYPE_SELL && takePrice >= price)" in src


def test_the_g4_close_naming_fix_is_still_in_place():
    src = _ea_source()
    assert "req.position  = position;" in src
    assert "SendDeal(opposite, vol, px, 0.0, ticket);" in src, (
        "the G4 close must still name its position — and the call site must stay verbatim")
    assert "if(type == ORDER_TYPE_BUY && stopPrice >= price)" in src
    assert "if(type == ORDER_TYPE_SELL && stopPrice <= price)" in src


def test_still_exactly_one_order_send_call_site():
    assert _ea_source().count("OrderSend(") == 1, "the fleet's static gate allows exactly one"


def test_the_ea_still_conforms_to_the_fleet_parity_contract():
    from mql5bots import registry
    limits = None
    try:
        strat = registry.get("session_break")
        lim = getattr(strat, "risk_limits", None) or getattr(strat, "limits", None)
        if lim is not None:
            limits = lim.as_dict() if hasattr(lim, "as_dict") else dict(lim)
    except Exception:
        limits = None
    assert check_ea(EA_PATH, limits) == []


# ----------------------------------------------------------- (5) the labelled port's structure
def test_the_mirrored_target_cannot_add_a_round_trip():
    """An ORDER FIELD on the same entry cannot create an entry. Measured on a rising series."""
    t0 = 1_546_300_800
    bars = [Bar(time=t0 + i * H, open=1.10 + 0.0005 * i, high=1.10 + 0.0005 * i + 0.0010,
                low=1.10 + 0.0005 * i - 0.0010, close=1.10 + 0.0005 * i, tick_volume=1.0)
            for i in range(24 * 6)]
    off = k4.port_simulate(bars, [2019], mirrored_target=False)
    on = k4.port_simulate(bars, [2019], mirrored_target=True)
    assert off["trades"] == on["trades"], (
        "the target is an order field, not a new entry — the round-trip count must not move")
    assert on["target_exits"] >= off["target_exits"]


# ------------------------------------------------------------ (6) measurement discipline
def test_the_gate_requires_a_positive_realised_net_and_diversification():
    ok = k4.gate({2019: 5.0, 2020: 5.0}, 10.0, 0.30)
    assert ok["gate_passed"] is True and ok["years_required"] == 2
    assert k4.gate({2019: 5.0, 2020: 5.0}, -1.0, 0.30)["gate_passed"] is False
    assert k4.gate({2019: 5.0, 2020: 5.0}, 10.0, 1.0)["gate_passed"] is False
    assert k4.gate({2019: None, 2020: None}, 10.0, 0.30)["gate_passed"] is False


def test_none_is_not_measured_never_zero():
    from harness.fix_contract import ReSpec
    rs = ReSpec(bot_id="x", dev=("2019-01-01", "2022-12-31"), test=("2023-01-01", "2024-12-31"))
    assert rs.verdict() == "not-measured"
    rs.pre_register(rule="r", attribution={"separation": {"measured": 1}})
    assert rs.test_result().total_return is None


def test_a_losing_book_can_never_be_derived_as_fixed():
    from harness.fix_contract import ReSpec
    rs = ReSpec(bot_id="x", dev=("2019-01-01", "2022-12-31"), test=("2023-01-01", "2024-12-31"))
    rs.pre_register(rule="r", attribution={"separation": {"measured": 1}})
    rs.record_test(total_return=-0.0113, gate_passed=False)
    rs.record_baseline_test(total_return=-0.0154)
    assert rs.verdict() == "still-losing"


def test_m1s_decisive_condition_refuses_a_pass_that_loses_to_the_alternative():
    from harness.fix_contract import ReSpec
    rs = ReSpec(bot_id="x", dev=("2019-01-01", "2022-12-31"), test=("2023-01-01", "2024-12-31"))
    rs.pre_register(rule="r", attribution={"separation": {"measured": 1}})
    rs.record_test(total_return=0.05, gate_passed=True)
    rs.record_baseline_test(total_return=0.01)
    assert rs.verdict() == "fixed"
    rs.record_alternative_test(total_return=0.09)
    assert rs.beats_alternative() is False
    assert rs.strict_verdict() == "loses-to-alternative"


def test_the_record_is_pre_registered_and_carries_the_baseline():
    if not os.path.isfile(RECORD):
        pytest.skip("K4.json not written yet")
    with open(RECORD, "r", encoding="utf-8") as fh:
        d = json.load(fh)
    assert d["unit"] == "K4" and d["bot_id"] == "Apex_SessionBreak"
    assert d["pre_registered"] is True
    assert d["attribution"]["separation"], "a re-spec must cite a MEASURED separation"
    assert d["baseline_unmodified"]["all_years_realised_net"] is not None
    assert d["baseline_unmodified"]["source"]
    assert d["verdict"] in ("still-losing", "improved-not-passing", "fixed")
    assert d["measured_timeframe"] == "H1" and d["spec_timeframe"] == "M15"
    assert "DEVIATION" in d["timeframe_deviation"].upper()
    assert "virgin" in d["disclosure"].lower()


# ---------------------------------------------------------------------------- (7) integration
def _has(d):
    return os.path.isdir(d) and bool(os.listdir(d))


@pytest.mark.integration
def test_the_pre_k4_realised_book_reproduces_the_manifest_numbers():
    if not _has(PRE_K4):
        pytest.skip("no pre-K4 grid — NOT MEASURED, never a bot failure")
    g = k4.read_grid(k4.G4_REPORTS_SUBDIR + "/fixed")
    assert g["available"] is True
    cen = g["census"]
    assert cen["trades"] == 1401
    assert cen["stop_exits"] == 818 and cen["time_stop_exits"] == 583
    assert cen["boundary_carried"] == 0
    assert round(cen["realised_net"], 2) == -720.54
    assert round(cen["reported_net"], 2) == -720.54, "nothing is carried, so realised IS reported"


@pytest.mark.integration
def test_every_clock_exit_of_the_pre_k4_book_is_stamped_at_five_hours():
    if not _has(PRE_K4):
        pytest.skip("no pre-K4 grid — NOT MEASURED")
    geo = k4.exit_geometry(k4.read_grid(k4.G4_REPORTS_SUBDIR + "/fixed")["trades"])
    assert geo["clock_exits"] == 583
    assert geo["clock_hold_h"] == {"min": 5.0, "max": 5.0, "median": 5.0}
    assert geo["clock_hold_is_exactly_signal_offset"] is True
    assert geo["stop_exits"] == 818 and geo["stop_winners"] == 0
    assert geo["win_rate_shortfall_pp"] > 0.0, "the book is SHORT of its own break-even win rate"


@pytest.mark.integration
def test_the_recorded_baseline_is_the_unmodified_bot_on_the_same_window():
    if not _has(BASELINE):
        pytest.skip("no baseline grid — NOT MEASURED")
    g = k4.read_grid(k4.G4_REPORTS_SUBDIR + "/baseline")
    assert g["census"]["trades"] == 21
    assert round(g["census"]["realised_net"], 2) == -221.12
    assert round(g["census"]["reported_net"], 2) == 575.52


@pytest.mark.integration
def test_the_modified_grid_asks_the_market_for_its_profit():
    if not _has(MODIFIED):
        pytest.skip("no modified grid yet — NOT MEASURED, never a bot failure")
    g = k4.read_grid(k4.REPORTS_SUBDIR + "/modified")
    assert g["available"] is True
    geo = k4.exit_geometry(g["trades"])
    assert geo["trades"] > 0
    assert geo["clock_exits"] + geo["stop_exits"] <= geo["trades"]
    assert geo["realised_net"] is not None
    if not g["years_missing"]:
        assert geo["trades"] > 1000
        assert geo["boundary_exits"] == 0, "nothing may be left open at the window edge"
        assert geo["target_exits"] > 0, (
            "the mirrored target must actually be FILLED — an order field nobody fills is a "
            "declaration, not a fix")
