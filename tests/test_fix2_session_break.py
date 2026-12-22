"""TDD contract for WAVE_FIX2 unit G4 — Apex_SessionBreak: the close that never closed.

WHAT THIS PINS
  1. THE ROOT CAUSE, from the report tables — a stop-less order is an ``in`` DEAL (it OPENED a
     position), it is stamped exactly ``InpHoldBars - 1`` hours after the SIGNAL BAR of the
     position it was meant to close, and the account is HEDGING (two opposite positions open at
     once). Built on a synthetic report so the assertion is about the MECHANISM, not about the
     local corpus.
  2. THE READER BOUNDARY — the Orders table must END at the Deals table. A reader that runs on to
     the end of the file reads a DEAL row's price as an order's stop loss and reports "every order
     has a stop", which is the exact opposite of the finding.
  3. THE FIX IN THE .mq5 — ``req.position`` is set, the close passes the position ticket, an entry
     with a stop on the wrong side is refused, and there is still exactly ONE ``OrderSend(`` call
     site so the fleet's static gate holds. Parity (``harness.parity.check_ea``) must be clean.
  4. THE PORT'S TWO MODES — ``buggy`` opens a stop-less opposite position at the time stop and
     leaves the original open (the defect); ``fixed`` closes it. Same bars, same rules.
  5. THE MEASUREMENT DISCIPLINE — the gate tests IMPROVEMENT on the REALISED book, ``None`` is NOT
     MEASURED, and the module never derives ``fixed`` for a losing book.
  6. INTEGRATION (skips cleanly when the local corpus/reports are absent): the archived real-tick
     reports give 21 trades, 15 stop exits, ZERO time-stop exits, 6 boundary carries and a
     realised -221.12 against a reported +575.52; the FIXED grid gives >1000 trades with a
     NON-ZERO time-stop count and ZERO boundary carries.

Run: /usr/bin/python3 -m pytest tests/test_fix2_session_break.py
"""
from __future__ import annotations

import datetime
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
from mql5bots.respec import g4_session_break as g4  # noqa: E402

UTC = datetime.timezone.utc
EA_PATH = os.path.join(ROOT, "mql5", "Apex_SessionBreak.mq5")
RECORD = os.path.join(ROOT, "out", "wave_fix2", "G4.json")
ARCHIVE = os.path.join(ROOT, "docs", "multi_year_sessionbreak")
FIXED_REPORTS = os.path.join(ROOT, "out", "wave_fix2", "g4_reports", "fixed")
BASE_REPORTS = os.path.join(ROOT, "out", "wave_fix2", "g4_reports", "baseline")

H = 3600


# --------------------------------------------------------------------------------- builders
def _epoch(y, mo, d, h=0, mi=0):
    return int(datetime.datetime(y, mo, d, h, mi, tzinfo=UTC).timestamp())


def _order(time_s, order, typ, vol, sl, comment):
    """One Orders-table row. ``sl`` is the empty string when the order carried no stop loss."""
    return [time_s, str(order), "EURUSD", typ, "%s / %s" % (vol, vol), "0.00000", sl, "",
            time_s, "filled", comment]


def _deal(time_s, deal, typ, direction, vol, price, profit, comment, swap="0.00"):
    return [time_s, str(deal), "EURUSD", typ, direction, vol, price, str(deal), "0.00", swap,
            profit, "10000.00", comment]


def _report(orders, deals):
    """A minimal Strategy-Tester report carrying BOTH tables, Orders first — as MT5 writes it."""
    def rows(rs):
        return "".join("<tr align=right>" + "".join("<td>%s</td>" % c for c in r) + "</tr>"
                       for r in rs)
    return ("<html><body>"
            "<table><tr><td>Symbol:</td><td>EURUSD</td></tr></table>"
            "<table><tr><td colspan=13>Orders</td></tr>"
            "<tr align=center><td>Open Time</td><td>S / L</td></tr>"
            + rows(orders) + "</table>"
            "<table><tr><td colspan=13>Deals</td></tr>"
            "<tr align=center><td>Time</td><td>Profit</td></tr>"
            + rows(deals) + "</table></body></html>")


def _write(tmp_path, name, text):
    p = os.path.join(str(tmp_path), name)
    with open(p, "wb") as fh:
        fh.write(text.encode("utf-16"))
    return p


def _the_2019_case(tmp_path):
    """The archived 2019 report, minimised: a SELL that carries a stop, and the time stop at 20:00
    that was supposed to close it and instead OPENED a stop-less BUY that lived to the boundary."""
    orders = [
        _order("2019.01.02 15:00:00", 2, "sell", "0.07", "1.14359", "Apex_SessionBreak"),
        _order("2019.01.02 20:00:00", 3, "buy", "0.07", "", "Apex_SessionBreak"),
        _order("2019.01.07 09:58:40", 4, "buy", "0.07", "", "sl 1.14359"),
        _order("2019.12.30 23:59:59", 5, "sell", "0.07", "", "end of test"),
    ]
    deals = [
        _deal("2019.01.02 15:00:00", 2, "sell", "in", "0.07", "1.14043", "0.00",
              "Apex_SessionBreak"),
        _deal("2019.01.02 20:00:00", 3, "buy", "in", "0.07", "1.13356", "0.00",
              "Apex_SessionBreak"),
        _deal("2019.01.07 09:58:40", 4, "buy", "out", "0.07", "1.14359", "-22.12", "sl 1.14359",
              swap="-0.35"),
        _deal("2019.12.30 23:59:59", 5, "sell", "out", "0.07", "1.11985", "-95.97", "end of test",
              swap="-18.10"),
    ]
    return _write(tmp_path, "Apex_SessionBreak_2019.htm", _report(orders, deals))


def _rising_bars(start, n, *, step=0.0005, half=0.0010, t0=None):
    """A monotone rising H1 series: a breakout above the opening range on the FIRST session day."""
    t0 = t0 if t0 is not None else _epoch(2018, 12, 31, 0)
    bars = []
    for i in range(n):
        c = start + step * i
        bars.append(Bar(time=t0 + i * H, open=c, high=c + half, low=c - half, close=c,
                        tick_volume=1.0))
    return bars


# ------------------------------------------------- (1) the reader boundary + the defect proof
def test_orders_table_stops_at_the_deals_table(tmp_path):
    p = _the_2019_case(tmp_path)
    orders = g4.parse_orders(p)
    assert len(orders) == 4, "the Orders reader ran on into the Deals table"
    assert [o["order"] for o in orders] == [2, 3, 4, 5]


def test_stopless_order_is_read_as_stopless(tmp_path):
    p = _the_2019_case(tmp_path)
    by_order = {o["order"]: o for o in g4.parse_orders(p)}
    assert by_order[2]["sl"] == "1.14359", "the entry that DID carry a stop must show it"
    assert by_order[3]["sl"] == "", "the time stop's own order carries no stop — that is the finding"
    assert by_order[4]["sl"] == ""


def test_stopless_opens_are_in_deals_and_hedge_at_the_time_stop(tmp_path):
    p = _the_2019_case(tmp_path)
    d = g4.defect_reproducer(docs_root=str(tmp_path))
    assert d["entries_total"] == 2
    assert d["entries_with_a_stop"] == 1
    assert d["entries_with_no_stop"] == 1, "the 20:00 order is an OPEN with no stop"
    assert d["P1_entries_without_a_stop_are_opens"] == 1
    assert d["P2_time_stop_matches"] == 1
    c = d["P2_checks"][0]
    assert c["matched"] is True
    assert c["hedges_order"] == 2 and c["hedges_side"] == "sell" and c["side"] == "buy"
    # signal bar of the 15:00 entry is 14:00; InpHoldBars - 1 = 5 hours later == 20:00
    assert c["time"] == _epoch(2019, 1, 2, 20)
    assert c["hedges_entry_time"] == _epoch(2019, 1, 2, 15)


def test_hedging_account_is_proved_not_assumed(tmp_path):
    p = _the_2019_case(tmp_path)
    d = g4.defect_reproducer(docs_root=str(tmp_path))
    assert len(d["P3_hedging_witnesses"]) >= 1, (
        "two opposite positions are open at once — netting makes that impossible")


def test_census_has_no_time_stop_and_one_boundary_carry(tmp_path):
    p = _the_2019_case(tmp_path)
    d = g4.defect_reproducer(docs_root=str(tmp_path))
    assert d["stop_exits"] == 1
    assert d["time_stop_exits"] == 0
    assert d["boundary_carried"] == 1
    assert d["P4_time_stop_exits_is_zero"] is True
    assert round(d["realised_net"], 2) == -22.47
    assert round(d["reported_net"], 2) == -136.54


def test_the_winners_are_entered_outside_the_session_window(tmp_path):
    p = _the_2019_case(tmp_path)
    d = g4.defect_reproducer(docs_root=str(tmp_path))
    assert d["entries_in_session"] == 1 and d["entries_out_of_session"] == 1
    assert d["in_session_entries_that_lost"] == 1, "the in-session entry is a LOSS"
    assert d["out_of_session_carried_entries"] == 1, "the carried leg was never in session"


def test_exit_census_classifies_by_which_order_closed(tmp_path):
    p = _the_2019_case(tmp_path)
    cen = g4.exit_census(g4._pair_trades(p))
    assert (cen["stop_exits"], cen["time_stop_exits"], cen["boundary_carried"]) == (1, 0, 1)
    # the EA's own comment on a CLOSING deal is the signature of a strategy (time-stop) exit
    assert cen["time_stop_exit_comment"] == []


# ------------------------------------------------------------------- (2) the fix in the .mq5
def _ea_source() -> str:
    with open(EA_PATH, "r", encoding="utf-8") as fh:
        return fh.read()


def test_the_close_names_the_position_it_closes():
    src = _ea_source()
    assert "req.position  = position;" in src, "SendDeal must write req.position"
    assert "SendDeal(opposite, vol, px, 0.0, ticket);" in src, (
        "CloseOwnPositions must pass the position ticket")
    assert "SendDeal(opposite, vol, px, 0.0);" not in src, "the pre-fix call must be gone"


def test_still_exactly_one_order_send_call_site():
    assert _ea_source().count("OrderSend(") == 1, "the fleet's static gate allows exactly one"


def test_an_entry_with_a_stop_on_the_wrong_side_is_refused():
    src = _ea_source()
    assert "if(type == ORDER_TYPE_BUY && stopPrice >= price)" in src
    assert "if(type == ORDER_TYPE_SELL && stopPrice <= price)" in src
    assert "stopPrice <= 0.0" in src, "a zero stop must still refuse the entry"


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


# ------------------------------------------------------------------- (3) the port's two modes
def _port_bars():
    return _rising_bars(1.1000, 72)          # 2018-12-31 00:00 .. 2019-01-02 23:00


def test_port_buggy_mode_opens_a_stopless_position_at_the_time_stop():
    sim = g4.port_simulate(_port_bars(), mode="buggy", years=[2019])
    trades = sim["trades"]
    assert trades, "the port must trade at all"
    assert any(t.origin == "misclose" for t in trades), (
        "the mis-executed close must OPEN a position")
    assert all(t.reason == "end of test" for t in trades), (
        "the defect leaves everything to the boundary")
    assert not any(t.reason == "time_stop" for t in trades)


def test_port_fixed_mode_actually_closes_at_the_time_stop():
    sim = g4.port_simulate(_port_bars(), mode="fixed", years=[2019])
    trades = sim["trades"]
    assert any(t.reason == "time_stop" for t in trades), "the time stop must close the trade"
    assert not any(t.origin == "misclose" for t in trades)
    assert not any(t.reason == "end of test" for t in trades), "nothing left open at the edge"


def test_port_mode_must_be_named():
    with pytest.raises(ValueError):
        g4.port_simulate(_port_bars(), mode="wishful", years=[2019])


def test_port_sizing_reproduces_the_archived_volumes():
    # 10 000 USD, a ~30-pip stop, 1:1 leverage -> risk 0.33 lots, margin cap 0.07
    assert g4._sizing(10_000.0, 0.0030, 1.1400) == pytest.approx(0.07)
    assert g4._sizing(10_000.0, 0.0, 1.1400) == 0.0
    assert g4._sizing(0.0, 0.0030, 1.1400) == 0.0


# ----------------------------------------------------------- (4) measurement discipline
def test_gate_requires_positive_realised_net_and_diversification():
    ok = g4._gate({2019: 5.0, 2020: 5.0}, 10.0, 0.30)
    assert ok["gate_passed"] is True and ok["years_required"] == 2
    assert g4._gate({2019: 5.0, 2020: 5.0}, -1.0, 0.30)["gate_passed"] is False
    assert g4._gate({2019: 5.0, 2020: 5.0}, 10.0, 1.0)["gate_passed"] is False
    assert g4._gate({2019: None, 2020: None}, 10.0, 0.30)["gate_passed"] is False


def test_none_is_not_measured_never_zero():
    from harness.fix_contract import ReSpec
    rs = ReSpec(bot_id="x", dev=("2019-01-01", "2022-12-31"), test=("2023-01-01", "2024-12-31"))
    assert rs.verdict() == "not-measured"
    rs.pre_register(rule="r", attribution={"separation": {"measured": 1}})
    assert rs.test_result().total_return is None


def test_a_losing_book_can_never_be_derived_as_fixed():
    """`fixed` needs the gate AND a beat of the baseline — but a NEGATIVE test result is not a fix."""
    from harness.fix_contract import ReSpec
    rs = ReSpec(bot_id="x", dev=("2019-01-01", "2022-12-31"), test=("2023-01-01", "2024-12-31"))
    rs.pre_register(rule="r", attribution={"separation": {"measured": 1}})
    rs.record_test(total_return=-0.0113, gate_passed=False)
    rs.record_baseline_test(total_return=-0.0154)
    assert rs.verdict() == "still-losing"


def test_the_record_is_pre_registered_and_carries_the_baseline():
    if not os.path.isfile(RECORD):
        pytest.skip("G4.json not written yet")
    with open(RECORD, "r", encoding="utf-8") as fh:
        d = json.load(fh)
    assert d["unit"] == "G4" and d["bot_id"] == "Apex_SessionBreak"
    assert d["pre_registered"] is True
    assert d["attribution"]["separation"], "a re-spec must cite a MEASURED separation"
    # record_baseline_test is REQUIRED for a `fixed` verdict — it must be on the record
    assert d["baseline_unmodified"]["realised_net"] is not None
    assert d["baseline_unmodified"]["source"]
    assert d["verdict"] in ("still-losing", "improved-not-passing", "fixed")
    assert d["measured_timeframe"] == "H1" and d["spec_timeframe"] == "M15"
    assert "DEVIATION" in d["timeframe_deviation"].upper()


# ---------------------------------------------------------------------------- (5) integration
def _corpus_present() -> bool:
    return bool([f for f in os.listdir(ARCHIVE)] if os.path.isdir(ARCHIVE) else [])


@pytest.mark.integration
def test_archived_reports_reproduce_the_manifest_numbers():
    if not _corpus_present():
        pytest.skip("archived SessionBreak reports not present")
    d = g4.defect_reproducer()
    assert d["entries_total"] == 21
    assert d["stop_exits"] == 15
    assert d["time_stop_exits"] == 0, "the EA ships a time stop and it never fired"
    assert d["boundary_carried"] == 6
    assert round(d["realised_net"], 2) == -221.12
    assert round(d["reported_net"], 2) == 575.52
    assert d["P2_time_stop_matches"] == 6, "every stop-less open is a time stop, 6 of 6"


@pytest.mark.integration
def test_the_archived_out_of_session_winners_are_all_carried_legs():
    if not _corpus_present():
        pytest.skip("archived SessionBreak reports not present")
    d = g4.defect_reproducer()
    assert d["entries_in_session"] == 13
    assert d["in_session_entries_that_lost"] == 13, "every in-session entry lost"
    assert d["entries_out_of_session"] == 8
    assert d["out_of_session_carried_entries"] == 6
    assert d["out_of_session_carried_positive"] == 3
    assert d["years_positive_on_the_carried_leg"] == [2020, 2021, 2023]


@pytest.mark.integration
def test_the_fixed_tester_grid_makes_the_time_stop_fire():
    if not os.path.isdir(FIXED_REPORTS) or not os.listdir(FIXED_REPORTS):
        pytest.skip("no fixed tester reports — NOT MEASURED, never a bot failure")
    tg = g4.tester_grid("fixed")
    assert tg["available"] is True
    assert tg["census"]["time_stop_exits"] > 0, "the fix must make the time stop fire"
    assert tg["census"]["boundary_carried"] == 0, "nothing may be left open at the boundary"
    assert tg["census"]["trades"] > 1000
    assert tg["census"]["realised_net"] == pytest.approx(tg["census"]["reported_net"]), (
        "with nothing carried, the realised book IS the reported book")


@pytest.mark.integration
def test_the_fresh_baseline_reproduces_the_archived_census():
    if not os.path.isdir(BASE_REPORTS) or not os.listdir(BASE_REPORTS):
        pytest.skip("no fresh baseline grid — the ARCHIVE is the baseline")
    bg = g4.tester_grid("baseline")
    cen = bg["census"]
    assert (cen["trades"], cen["stop_exits"], cen["time_stop_exits"], cen["boundary_carried"]) \
        == (21, 15, 0, 6)
    assert round(cen["realised_net"], 2) == -221.12
    assert round(cen["reported_net"], 2) == 575.52
