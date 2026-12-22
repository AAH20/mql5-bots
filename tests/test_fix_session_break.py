"""TDD contract for the Apex_SessionBreak re-spec (unit F4 of WAVE_FIX).

WHAT THIS PINS
  1. The ``.hcc`` reader: 60-byte M1 records across per-day block gaps, resampled to H1 on the
     record's own clock.
  2. The report reader: ``in``/``out`` pairing that survives CONCURRENT positions (FIFO by
     opposite side), and ``end of test`` flagged CARRIED, never profit.
  3. The feature join: knowable-at-entry features; a SINGLE-CLASS sample -> AUC is ``None``,
     never 0.5 and never 0.0.
  4. The gate: ``>= ceil(4/6 * years)`` positive years AND concentration below 100% AND a
     positive realised net.  Any one failing -> not passing.
  5. The frozen ``ReSpec`` contract still refuses a test window read before pre-registration.
  6. INTEGRATION (skips cleanly when the local corpus is absent): the archived grid reproduces
     the manifest's ``+575.52`` reported on a ``-221.12`` realised net, with 15 stop exits and 6
     boundary carries and ZERO time-stop exits — and the derived verdict is ``still-losing``.

Run: /usr/bin/python3 -m pytest tests/test_fix_session_break.py
"""
from __future__ import annotations

import datetime
import os
import struct
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from mql5bots.core import Bar  # noqa: E402
from mql5bots.respec import session_break as sb  # noqa: E402

UTC = datetime.timezone.utc


# --------------------------------------------------------------------------- builders


def _epoch(y, mo, d, h=0, mi=0):
    return int(datetime.datetime(y, mo, d, h, mi, tzinfo=UTC).timestamp())


def _m1_record(t, o, h, l, c):
    return struct.pack("<q", t) + struct.pack("<dddd", o, h, l, c) + b"\x00" * 20


def _hcc_bytes(runs):
    """A fake .hcc: 129-byte header, then per-day runs of 60-byte records separated by gaps."""
    out = bytearray(b"\x00" * 129)
    for run in runs:
        for rec in run:
            out += _m1_record(*rec)
        out += b"\x00" * 129          # block gap: never a valid record
    return bytes(out)


def _report_html(deals):
    cells = "".join(
        "<tr align=right>" + "".join("<td>%s</td>" % c for c in row) + "</tr>" for row in deals)
    return ("<html><body><table><tr><td>Symbol:</td><td>EURUSD</td></tr></table>"
            "<table><tr><td colspan=13>Deals</td></tr>" + cells + "</table></body></html>")


def _deal(t, deal, typ, direction, vol, price, profit, comment, comm="0.00", swap="0.00"):
    return [t, str(deal), "EURUSD", typ, direction, vol, price, str(deal), comm, swap,
            profit, "10000.00", comment]


def _write(tmp_path, name, text):
    p = os.path.join(str(tmp_path), name)
    with open(p, "wb") as fh:
        fh.write(text.encode("utf-16"))
    return p


def _h1_bars(y, mo, d, n, start=1.1000, step=0.0005):
    bars = []
    t0 = _epoch(y, mo, d, 0)
    for i in range(n):
        c = start + step * i
        bars.append(Bar(time=t0 + i * 3600, open=c, high=c + 0.0010, low=c - 0.0010,
                        close=c, tick_volume=1.0))
    return bars


# ------------------------------------------------------------- (1) .hcc reader -> H1


def test_hcc_reader_skips_block_gaps_and_resamples_to_h1(tmp_path):
    # Two M1 minutes in hour 12, one in hour 13, then a gap, then one in hour 14.
    run_a = [(_epoch(2022, 1, 3, 12, 0), 1.1000, 1.1010, 1.0990, 1.1005),
             (_epoch(2022, 1, 3, 12, 1), 1.1005, 1.1020, 1.1000, 1.1015),
             (_epoch(2022, 1, 3, 13, 0), 1.1015, 1.1030, 1.1010, 1.1025)]
    run_b = [(_epoch(2022, 1, 3, 14, 0), 1.1025, 1.1040, 1.1020, 1.1035)]
    p = os.path.join(str(tmp_path), "2022.hcc")
    with open(p, "wb") as fh:
        fh.write(_hcc_bytes([run_a, run_b]))

    rows = sb.parse_hcc_m1(p)
    assert len(rows) == 4
    bars = sb.resample_h1(rows)
    assert len(bars) == 3
    by_hour = {datetime.datetime.fromtimestamp(b.time, UTC).hour: b for b in bars}
    h12 = by_hour[12]
    assert h12.open == 1.1000 and h12.close == 1.1015
    assert h12.high == 1.1020 and h12.low == 1.0990     # aggregated over the hour's minutes
    assert by_hour[13].close == 1.1025


def test_hcc_reader_rejects_gold_prices(tmp_path):
    """A record outside the EURUSD band is not an FX record — the reader must not invent one."""
    gold = [(_epoch(2022, 1, 3, 12, 0), 2041.0, 2042.0, 2040.0, 2041.5)]
    p = os.path.join(str(tmp_path), "g.hcc")
    with open(p, "wb") as fh:
        fh.write(_hcc_bytes([gold]))
    assert sb.parse_hcc_m1(p) == []


# ------------------------------------------------ (2) report reader: pairing + carry


def test_report_pairing_survives_concurrent_positions(tmp_path):
    """in,in,out,out: the buy-out closes the SELL, the sell-out closes the BUY. Two trades."""
    deals = [
        _deal("2022.01.03 12:00:00", 2, "sell", "in", "0.07", "1.13519", "0.00", "Apex_SessionBreak"),
        _deal("2022.01.03 18:00:00", 3, "buy", "in", "0.07", "1.13000", "0.00", "Apex_SessionBreak"),
        _deal("2022.01.04 09:00:00", 4, "buy", "out", "0.07", "1.13600", "-10.00", "sl 1.13600"),
        _deal("2022.12.30 23:59:59", 5, "sell", "out", "0.07", "1.12000", "-50.00", "end of test"),
    ]
    p = _write(tmp_path, "Apex_SessionBreak_2022.htm", _report_html(deals))
    trades = sb.parse_report_trades(p, 2022)
    assert len(trades) == 2
    sell = next(t for t in trades if t["dir"] == "sell")
    buy = next(t for t in trades if t["dir"] == "buy")
    assert sell["entry_price"] == pytest.approx(1.13519)
    assert sell["exit_price"] == pytest.approx(1.13600)      # the buy-out closed the sell
    assert sell["realized"] is True
    assert buy["exit_price"] == pytest.approx(1.12000)       # the sell-out closed the buy
    assert buy["realized"] is False                          # boundary -> CARRIED, not profit


def test_report_pnl_is_net_of_commission_and_swap(tmp_path):
    deals = [
        _deal("2022.01.03 12:00:00", 2, "buy", "in", "0.07", "1.13519", "0.00", "Apex_SessionBreak"),
        _deal("2022.01.04 09:00:00", 3, "sell", "out", "0.07", "1.13600", "10.00", "sl 1.13600",
              comm="-1.00", swap="-2.00"),
    ]
    p = _write(tmp_path, "Apex_SessionBreak_2022.htm", _report_html(deals))
    trades = sb.parse_report_trades(p, 2022)
    assert trades[0]["pnl"] == pytest.approx(7.00)           # 10 - 1 - 2


# --------------------------------------------------- (3) features: single class -> None


def test_single_class_sample_gives_none_not_half():
    bars = _h1_bars(2022, 1, 3, 30)
    trades = [{"entry_time": _epoch(2022, 1, 3, 12), "entry_price": 1.1000, "dir": "buy",
               "volume": 0.1, "pnl": -5.0, "comment": "sl 1.0990", "realized": True, "year": 2022},
              {"entry_time": _epoch(2022, 1, 3, 13), "entry_price": 1.1005, "dir": "sell",
               "volume": 0.1, "pnl": -3.0, "comment": "sl 1.1010", "realized": True, "year": 2022}]
    rep = sb.attribution(trades, bars)
    assert rep["hour_of_entry"].auc is None                  # NOT MEASURED, never 0.5
    assert rep["hour_of_entry"].n_win == 0


def test_features_are_knowable_at_entry():
    bars = _h1_bars(2022, 1, 3, 30)
    by_time, times = sb._index(bars)
    trade = {"entry_time": _epoch(2022, 1, 3, 15), "entry_price": 1.1000, "dir": "buy",
             "volume": 0.1, "pnl": 1.0, "comment": "sl 1.0990", "realized": True, "year": 2022}
    f = sb.entry_features(trade, bars, by_time, times)
    assert f["hour_of_entry"] == 15
    assert f["session_offset"] == 15 - sb.SESSION_OPEN_HOUR
    assert f["is_long"] == 1
    assert f["atr_at_entry_bps"] is not None


# ------------------------------------------------------------------- (4) the gate


def _mk_trade(year, month, day, hour, pnl, realized, price=1.1000):
    return {"entry_time": _epoch(year, month, day, hour), "entry_price": price, "dir": "buy",
            "volume": 0.1, "pnl": pnl, "comment": "sl 1.0990" if realized else "end of test",
            "realized": realized, "year": year}


def test_gate_fails_when_realised_net_is_negative():
    trades = [_mk_trade(2023, 1, 3, 12, 100.0, True), _mk_trade(2024, 1, 3, 12, -50.0, True)]
    e = sb.evaluate_filter(trades)
    assert e["realized_net"] == pytest.approx(50.0)
    assert e["positive_years"] == 1 and e["need_positive_years"] == 2   # ceil(4/6 * 2)
    assert e["concentration"] == pytest.approx(1.0)                      # one winner of one winner
    assert e["gate_passed"] is False                                     # concentration not < 100%


def test_gate_fails_when_no_realised_winner_refusal_not_pass():
    trades = [_mk_trade(2023, 1, 3, 12, -10.0, True), _mk_trade(2024, 1, 3, 12, -20.0, True)]
    e = sb.evaluate_filter(trades)
    assert e["concentration"] is None           # NOT MEASURED -> a REFUSAL, never a pass
    assert e["gate_passed"] is False


def test_gate_passes_only_with_diversified_positive_realised_book():
    trades = [_mk_trade(2023, 1, 3, 12, 100.0, True), _mk_trade(2023, 1, 4, 12, 90.0, True),
              _mk_trade(2024, 1, 3, 12, 80.0, True), _mk_trade(2024, 1, 4, 12, 70.0, True)]
    e = sb.evaluate_filter(trades)
    assert e["positive_years"] == 2 and e["need_positive_years"] == 2
    assert e["concentration"] == pytest.approx(100.0 / 340.0)
    assert e["gate_passed"] is True


def test_filter_keeps_only_entries_at_or_after_the_hour():
    trades = [_mk_trade(2023, 1, 3, 12, -10.0, True), _mk_trade(2023, 1, 3, 18, 5.0, False)]
    e = sb.evaluate_filter(trades, min_entry_hour=16)
    assert e["trades_kept"] == 1                 # the 18:00 entry only
    assert e["realized_trades"] == 0             # ...which was carried, not realised
    assert e["realized_net"] == 0.0              # a MEASURED zero: no realised trade in the set


# --------------------------------------------------------- (5) frozen ReSpec contract


def test_respec_refuses_a_test_read_before_preregistration():
    from harness.fix_contract import NotPreRegistered, ReSpec
    rs = ReSpec(bot_id="Apex_SessionBreak", dev=sb.DEV_WINDOW, test=sb.TEST_WINDOW)
    with pytest.raises(NotPreRegistered):
        rs.test_result()
    with pytest.raises(NotPreRegistered):
        rs.record_test(total_return=1.0, gate_passed=True)


def test_respec_refuses_overlapping_windows():
    from harness.fix_contract import ReSpec, WindowOverlap
    with pytest.raises(WindowOverlap):
        ReSpec(bot_id="x", dev=("2019-01-01", "2022-12-31"), test=("2022-06-01", "2024-12-31"))


# --------------------------------------------------------------- (6) integration


_CORPUS = os.path.join(ROOT, "docs", "multi_year_sessionbreak", "Apex_SessionBreak_2019.htm")
_HISTORY = sb._DEFAULT_MT5_HISTORY


@pytest.mark.integration
def test_archived_grid_reproduces_the_manifest_numbers():
    if not os.path.isfile(_CORPUS) or not os.path.isdir(_HISTORY):
        pytest.skip("archived SessionBreak corpus or MT5 history absent on this host")
    trades = sb.archived_trades()
    a = sb._audit(trades)
    assert a["trades"] == 21
    assert a["stop_exits"] == 15
    assert a["boundary_carried"] == 6
    assert a["time_stop_exits"] == 0                 # the EA ships a time stop; it never fired
    assert round(a["reported_net"], 2) == 575.52     # the manifest's headline
    assert round(a["realized_net"], 2) == -221.12    # the realised book underneath it


@pytest.mark.integration
def test_respec_verdict_is_derived_and_not_a_win():
    if not os.path.isfile(_CORPUS) or not os.path.isdir(_HISTORY):
        pytest.skip("archived SessionBreak corpus or MT5 history absent on this host")
    trades = sb.archived_trades()
    bars = sb.load_h1_bars(sorted({t["year"] for t in trades}))
    rs, dev_eval, test_eval = sb.build_respec(trades, bars)
    assert rs.is_pre_registered()
    assert test_eval["gate_passed"] is False
    assert rs.verdict() == "still-losing"
    # the DEV separation that motivated the rule is an artifact: the "winners" are carries
    assert rs.attribution["separation"]["hour_of_entry"]["n_win"] == 2
