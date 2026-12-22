"""TDD contract for the Apex_GoldTrend re-spec (unit F2 of WAVE_FIX).

WHAT THIS PINS
  1. The .hcc reader: 60-byte M1 records, per-day block gaps, H4 resampling aligned to
     00/04/08/12/16/20 on the file's own clock.
  2. The report reader: ``in``/``out`` deal pairing, and ``end of test`` flagged CARRIED.
  3. The feature join: knowable-at-entry features, and single-class -> NOT MEASURED (never 0.5).
  4. The pre-registered rule: buy ONLY with the 200-period trend, sell ONLY against it, and the
     F4 maximum-holding exit.
  5. The realised/carried split: the mirror reproduces ``run_e2e`` exactly and flags the final
     mark-to-market as CARRIED.
  6. The gate: >= ceil(4/6 * years) positive years AND a positive realised net.

The synthetic tests need no MT5 data and no archived report; the two integration tests skip
cleanly when the local corpus is absent.

Run: /usr/bin/python3 -m pytest tests/test_fix_gold_trend.py -q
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

from mql5bots.core import AccountState, Bar, Position, RiskLimits  # noqa: E402
from mql5bots.respec import gold_trend as gt  # noqa: E402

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
    """Minimal MT5-shaped Deals table. `deals` is a list of 13-cell rows."""
    cells = "".join(
        "<tr align=right>" + "".join("<td>%s</td>" % c for c in row) + "</tr>" for row in deals)
    return ("<html><body><table><tr><td>Symbol:</td><td>XAUUSD</td></tr></table>"
            "<table><tr><td colspan=13>Deals</td></tr>" + cells + "</table></body></html>")


def _deal(t, deal, typ, direction, vol, price, profit, comment, comm="0.00", swap="0.00"):
    return [t, str(deal), "XAUUSD", typ, direction, vol, price, str(deal), comm, swap,
            profit, "10000.00", comment]


def _bars(n, start=1000.0, step=1.0, jitter=0.0):
    bars = []
    t0 = _epoch(2023, 1, 2)
    for i in range(n):
        c = start + step * i + (jitter if i % 2 else -jitter)
        bars.append(Bar(time=t0 + i * 4 * 3600, open=c, high=c + 1.0, low=c - 1.0,
                        close=c, tick_volume=1.0))
    return bars


# ------------------------------------------------------------------ (1) .hcc -> H4


def test_hcc_reader_takes_only_valid_m1_runs_across_block_gaps():
    run_a = [(_epoch(2024, 1, 2, 0, 0) + 60 * i, 2000.0, 2001.0, 1999.0, 2000.5) for i in range(3)]
    run_b = [(_epoch(2024, 1, 1, 0, 0) + 60 * i, 1900.0, 1901.0, 1899.0, 1900.5) for i in range(2)]
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".hcc", delete=False) as fh:
        fh.write(_hcc_bytes([run_a, run_b]))
        path = fh.name
    try:
        got = gt.parse_hcc_m1(path)
    finally:
        os.unlink(path)
    assert len(got) == 5, "both runs must be read"
    assert [r[0] for r in got] == [r[0] for r in run_a] + [r[0] for r in run_b]


def test_h4_resample_aligns_to_four_hour_buckets_and_aggregates_ohlc():
    base = _epoch(2024, 1, 3, 0, 0)
    m1 = [
        (base + 0, 10.0, 12.0, 9.0, 11.0),
        (base + 60, 11.0, 15.0, 10.0, 14.0),
        (base + 3600 * 4, 14.0, 16.0, 13.0, 15.0),     # next H4 bucket
    ]
    bars = gt.resample_h4(m1)
    assert len(bars) == 2
    assert bars[0].open == 10.0 and bars[0].high == 15.0 and bars[0].low == 9.0 and bars[0].close == 14.0
    assert bars[0].time == base and bars[1].time == base + 3600 * 4


def test_h4_resample_does_not_invent_bars_on_empty_buckets():
    base = _epoch(2024, 1, 3, 0, 0)
    bars = gt.resample_h4([(base, 10.0, 11.0, 9.0, 10.0), (base + 3600 * 8, 12.0, 13.0, 11.0, 12.0)])
    assert [b.time for b in bars] == [base, base + 3600 * 8], "only traded buckets become bars"


# ------------------------------------------------------------------ (2) report reader


def test_report_reader_pairs_in_out_and_flags_the_boundary_carry(tmp_path):
    html = _report_html([
        _deal("2024.01.03 16:00:00", 2, "sell", "in", "0.04", "2041.01", "0.00", "Apex_GoldTrend"),
        _deal("2024.01.05 17:00:40", 3, "buy", "out", "0.04", "2054.20", "-52.76", "sl 2054.20",
              swap="-0.73"),
        _deal("2024.12.30 20:00:00", 4, "buy", "in", "0.10", "2600.00", "0.00", "Apex_GoldTrend"),
        _deal("2024.12.31 23:59:00", 5, "sell", "out", "0.10", "2605.00", "500.00", "end of test"),
    ])
    p = tmp_path / "r.htm"
    p.write_text(html, encoding="utf-8")
    trades = gt.parse_report_trades(str(p), "test", 2024)
    assert len(trades) == 2
    assert trades[0]["realized"] is True and trades[0]["pnl"] == pytest.approx(-52.76 - 0.73)
    assert trades[0]["dir"] == "sell" and trades[0]["entry_price"] == 2041.01
    assert trades[1]["realized"] is False, "an 'end of test' deal is CARRIED, not realised"
    assert trades[1]["pnl"] == pytest.approx(500.0)


def test_boundary_comment_is_the_only_carry_marker():
    assert gt.BOUNDARY_COMMENT == "end of test"


# ------------------------------------------------------------------ (3) features


def test_features_join_the_entry_bar_and_are_knowable_at_entry():
    bars = _bars(260)
    times = [b.time for b in bars]
    trade = {"entry_time": bars[250].time + 60, "entry_price": bars[250].close,
             "exit_time": bars[251].time, "dir": "buy", "pnl": 1.0}
    f = gt.features_for(trade, bars, times)
    for key in ("hour", "weekday", "session", "direction", "atr20", "trend_align", "trend_above"):
        assert key in f, "missing entry-knowable feature %r" % key
    assert f["trend_align"] > 0.0, "a rising series must be above its own 200-bar mean"
    assert f["trend_above"] == 1


def test_single_class_sample_yields_not_measured_not_half():
    """A DEV book with no winners has no separation to measure. `None`, never 0.5."""
    from harness.feature_separation import separation
    rows = [{"hour": 1.0}, {"hour": 2.0}, {"hour": 3.0}]
    rep = separation(rows, [False, False, False])
    assert rep["hour"].auc is None
    assert rep["hour"].separates(0.6) is False


def test_a_planted_separator_is_detected():
    from harness.feature_separation import separation
    rows = [{"x": 1.0}, {"x": 2.0}, {"x": 10.0}, {"x": 11.0}]
    rep = separation(rows, [False, False, True, True])
    assert rep["x"].auc == 1.0


# ------------------------------------------------------------------ (4) the pre-registered rule


def _acct(equity=10_000.0, positions=None):
    return AccountState(balance=equity, equity=equity, day_start_equity=equity,
                        positions=positions or [], peak_equity=equity)


def test_the_respec_buys_a_breakout_only_with_the_uptrend():
    hist = _bars(200, start=1000.0, step=1.0)          # rising: last close > SMA200
    breakout = Bar(time=hist[-1].time + 4 * 3600, open=hist[-1].close,
                   high=hist[-1].close + 60, low=hist[-1].close, close=hist[-1].close + 60)
    d = gt.RespecGoldTrend().on_bar(breakout, hist, _acct())
    assert d.action == "buy"
    assert d.stop is not None and d.stop < breakout.close


def test_the_respec_refuses_an_up_breakout_against_a_downtrend():
    hist = _bars(200, start=1400.0, step=-1.0)         # falling: last close < SMA200
    breakout = Bar(time=hist[-1].time + 4 * 3600, open=hist[-1].close,
                   high=hist[-1].close + 60, low=hist[-1].close, close=hist[-1].close + 60)
    d = gt.RespecGoldTrend().on_bar(breakout, hist, _acct())
    assert d.action == "hold"
    assert "against trend" in d.reason


def test_the_respec_sells_a_breakdown_only_with_the_downtrend():
    hist = _bars(200, start=1400.0, step=-1.0)
    breakdown = Bar(time=hist[-1].time + 4 * 3600, open=hist[-1].close,
                    high=hist[-1].close, low=hist[-1].close - 60, close=hist[-1].close - 60)
    d = gt.RespecGoldTrend().on_bar(breakdown, hist, _acct())
    assert d.action == "sell"
    assert d.stop is not None and d.stop > breakdown.close


def test_the_respec_holds_while_warming_up():
    hist = _bars(50)                                   # fewer than 200 bars
    bar = hist[-1]
    assert gt.RespecGoldTrend().on_bar(bar, hist, _acct()).action == "hold"


def test_the_max_holding_exit_closes_an_overdue_position():
    hist = _bars(60)
    pos = Position(symbol="XAUUSD", side="buy", lots=0.1, entry=hist[0].close,
                   stop=hist[0].close - 10, ticket=0)
    d = gt.RespecGoldTrend(max_holding_bars=24).on_bar(hist[-1], hist, _acct(positions=[pos]))
    assert d.action == "close", "a position held >= max_holding_bars must exit on strategy logic"
    assert len(hist) - pos.ticket >= 24


def test_the_respec_never_trades_without_a_stop():
    hist = _bars(200, start=1000.0, step=1.0)
    breakout = Bar(time=hist[-1].time + 4 * 3600, open=hist[-1].close,
                   high=hist[-1].close + 60, low=hist[-1].close, close=hist[-1].close + 60)
    d = gt.RespecGoldTrend().on_bar(breakout, hist, _acct())
    assert d.stop is not None and d.lots > 0.0


# ------------------------------------------------------------------ (5) realised / carried


def test_cost_mapping_is_bps_of_notional_per_side():
    bars = [Bar(time=0, open=2000.0, high=2000.0, low=2000.0, close=2000.0)]
    assert gt.spread_for(bars, 22.2) == pytest.approx(2000.0 * 22.2 / 10000.0)


def test_the_mirror_reproduces_run_e2e_and_flags_the_boundary_trade():
    from harness.evaluate import run_e2e
    bars = _bars(240, start=1000.0, step=1.0)          # a long rising series -> a trade or two
    spread = gt.spread_for(bars, gt.COST_BPS_PER_SIDE)
    e2e = run_e2e(gt.RespecGoldTrend, bars, limits=gt.RespecGoldTrend.limits, spread=spread)
    real = gt.run_realised(gt.RespecGoldTrend, bars, spread)
    assert len(real["trades"]) == e2e.trades, "the mirror must reproduce run_e2e's trade count"
    assert (real["realised_net"] + real["carried_net"]) == pytest.approx(sum(e2e.pnls))


def test_a_position_open_at_the_end_is_carried_never_realised():
    """A rising series with a breakout on the LAST bar leaves a position the window marks to
    market: the mirror must label it CARRIED, exactly the artifact this unit strips."""
    bars = _bars(200, start=1000.0, step=1.0)
    last = bars[-1]
    bars.append(Bar(time=last.time + 4 * 3600, open=last.close, high=last.close + 60,
                    low=last.close, close=last.close + 60))
    real = gt.run_realised(gt.RespecGoldTrend, bars, spread=0.0)
    assert real["carried_pnls"], "the final open position must be flagged carried"
    assert len(real["realised_pnls"]) == len(real["trades"]) - len(real["carried_pnls"])


# ------------------------------------------------------------------ (6) the gate


def test_the_gate_needs_both_positive_years_and_a_positive_realised_net():
    by_year = {2023: [5.0], 2024: [20.0]}
    assert gt.gate_verdict(by_year, 25.0, 2, 2)["passed"] is True
    assert gt.gate_verdict({2023: [-10.0], 2024: [20.0]}, 10.0, 2, 2)["passed"] is False
    assert gt.gate_verdict({2023: [-10.0], 2024: [-5.0]}, -15.0, 2, 2)["passed"] is False
    assert gt.gate_verdict({2023: [10.0], 2024: [20.0]}, -5.0, 2, 2)["passed"] is False


def test_the_year_requirement_scales_with_the_window():
    assert gt._needed(6) == 4, "the fleet rule is 4 of 6"
    assert gt._needed(2) == 2 and gt._needed(4) == 3


# ------------------------------------------------------------------ integration (opt-in by data)


def _corpus_present():
    hist = gt._DEFAULT_MT5_HISTORY
    docs = os.path.join(gt._REPO_ROOT, "docs", "multi_year_goldtrend", "Apex_GoldTrend_2022.htm")
    return os.path.isdir(hist) and os.path.isfile(docs)


@pytest.mark.integration
@pytest.mark.skipif(not _corpus_present(), reason="local MT5 history / archived reports absent")
def test_the_dev_realised_book_is_single_class():
    """The measured finding: on the DEV window the realised book has NO winners, so no feature
    can separate and no DEV-clean re-spec is admissible."""
    trades = [t for t in gt.archived_trades() if t["realized"] and t["window"] == "dev"]
    assert trades, "the DEV reports must parse"
    assert all(t["pnl"] <= 0.0 for t in trades), "every DEV realised trade lost"


@pytest.mark.integration
@pytest.mark.skipif(not _corpus_present(), reason="local MT5 history / archived reports absent")
def test_the_f4_fixed_2024_report_is_the_measurement_fix():
    """The boundary-exit fix turns the reported +1624.87 into a realised loss."""
    trades = gt.archived_trades()
    f4 = [t for t in trades if t["grid"] == "f4_exit_fix"]
    pre = [t for t in trades if t["grid"] == "multi_year_goldtrend" and t["year"] == 2024]
    assert sum(t["pnl"] for t in pre) == pytest.approx(1624.87, abs=0.01)
    assert sum(t["pnl"] for t in f4 if t["realized"]) == pytest.approx(-140.79, abs=0.01)


@pytest.mark.integration
@pytest.mark.skipif(not _corpus_present(), reason="local MT5 history / archived reports absent")
def test_the_respec_fails_out_of_sample():
    """The honest result, pinned so a later edit cannot quietly flip it: the pre-registered
    re-spec does NOT clear the gate on the TEST window."""
    bars = gt.load_h4_bars(range(2019, 2025))
    test = gt.evaluate_respec(bars, 2023, 2024)
    assert test["gate"]["passed"] is False
    assert test["realised_net"] < 0.0
