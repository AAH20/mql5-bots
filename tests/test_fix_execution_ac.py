"""F5 — attribution and pre-registered re-spec of Apex_ExecutionAC.

WHAT THIS PINS
  1. The archived per-deal rows pair (FIFO) into trades with an entry and an exit; a deal the
     STRATEGY closed is REALIZED and a deal the TESTER BOUNDARY closed ('end of test') is CARRIED.
  2. On the REALIZED book Apex_ExecutionAC has ZERO winners in every archived year — every exit
     the strategy itself took was a stop-loss. A single-class book makes every feature's AUC
     ``None``: NOT MEASURED, never 0.5.
  3. The entry-day regime features read only bars STRICTLY BEFORE the entry day (no look-ahead),
     and a feature that cannot be measured is ``None``, never 0.0.
  4. The measured cost overlay (mean 22.2 bps) is charged per position change; a round trip is two
     changes.
  5. The frozen ``ReSpec`` refuses a test result before the rule is frozen, refuses an overlapping
     test window, and DERIVES its verdict — a losing out-of-sample result cannot claim a pass.

Run: pytest tests/test_fix_execution_ac.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import os
from datetime import date, datetime, timedelta
from typing import List, Optional, Sequence, Tuple

import pytest

from mql5bots.respec import execution_ac as f5
from harness.fix_contract import AlreadyPreRegistered, NotPreRegistered, ReSpec, WindowOverlap

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(REPO_ROOT, "docs")

_HEAD = ("<html><head><title>Strategy Tester Report</title></head><body>"
         "<table cellspacing=\"1\" cellpadding=\"3\" border=\"0\">")
_TAIL = "</table></body></html>"
_DEALS_HEAD = (
    "<tr align=\"center\">"
    "<th colspan=\"13\" style=\"height: 25px\"><div><b>Deals</b></div></th></tr>"
    "<tr align=\"center\" bgcolor=\"#E5F0FC\">"
    "<td><b>Time</b></td><td><b>Deal</b></td><td><b>Symbol</b></td><td><b>Type</b></td>"
    "<td><b>Direction</b></td><td><b>Volume</b></td><td><b>Price</b></td><td><b>Order</b></td>"
    "<td><b>Commission</b></td><td><b>Swap</b></td><td><b>Profit</b></td><td><b>Balance</b></td>"
    "<td><b>Comment</b></td></tr>"
)


def _cell(v: str) -> str:
    return "<td nowrap>%s</td>" % v


def _row(cells: Sequence[str]) -> str:
    return "<tr bgcolor=\"#FFFFFF\" align=right>%s</tr>" % "".join(_cell(c) for c in cells)


def _deal_row(deal_no: int, when: str, typ: str, direction: str, vol: str, px: str,
              profit: str = "0.00", comment: str = "", swap: str = "0.00") -> str:
    return _row([when, str(deal_no), "EURUSD", typ, direction, vol, px, str(deal_no),
                 "0.00", swap, profit, "10000.00", comment])


def _report_bytes(trades, declared: Optional[int] = None, symbol: str = "EURUSD") -> bytes:
    """A minimal UTF-16LE report. `trades` = (entry_dt, entry_px, vol, exit_dt, exit_px, pnl, cmt)."""
    n = 0
    rows: List[str] = []
    for (et, epx, vol, xt, xpx, pnl, cmt) in trades:
        n += 1
        rows.append(_deal_row(n, et.strftime("%Y.%m.%d %H:%M:%S"), "buy", "in", "%.2f" % vol,
                              "%.5f" % epx))
        n += 1
        rows.append(_deal_row(n, xt.strftime("%Y.%m.%d %H:%M:%S"), "sell", "out", "%.2f" % vol,
                              "%.5f" % xpx, "%.2f" % pnl, cmt))
    summary = (
        "<tr align=\"right\"><td colspan=\"3\">Symbol:</td>"
        "<td colspan=\"10\" align=\"left\"><b>%s</b></td></tr>"
        "<tr align=\"right\"><td colspan=\"3\">Total Trades:</td>%s</tr>"
        % (symbol, _cell("<b>%d</b>" % (declared if declared is not None else len(trades)))))
    html = _HEAD + summary + _DEALS_HEAD + "".join(rows) + _TAIL
    return html.encode("utf-16")


def _write(tmp_path, name: str, trades, declared: Optional[int] = None) -> str:
    path = os.path.join(str(tmp_path), name)
    with open(path, "wb") as fh:
        fh.write(_report_bytes(trades, declared))
    return path


def _t(day: int, hour: int = 9, month: int = 1, year: int = 2020) -> datetime:
    return datetime(year, month, day, hour, 0, 0)


def _bars(n: int, start: float = 1.10, step: float = 0.0005,
          first: date = date(2019, 1, 1)) -> List[f5.DailyBar]:
    """A deterministic rising daily OHLC series (business days skipped for simplicity)."""
    out = []
    px = start
    for i in range(n):
        d = first + timedelta(days=i)
        o = px
        c = px + step
        out.append(f5.DailyBar(d, o, c + 0.0002, o - 0.0002, c))
        px = c
    return out


# --------------------------------------------------------------- 1. FIFO pairing

def test_pairing_matches_an_out_deal_to_the_entry_that_opened_it(tmp_path):
    path = _write(tmp_path, "Apex_ExecutionAC_EURUSD_2020.htm", [
        (_t(2, 6), 1.10460, 0.08, _t(2, 12), 1.10260, -16.0, "sl 1.10260"),
    ])
    trades = f5.pair_trades(f5.parse_deals(path), 2020)
    assert len(trades) == 1
    tr = trades[0]
    assert tr.entry_time == _t(2, 6) and tr.exit_time == _t(2, 12)
    assert tr.volume == 0.08 and tr.entry_price == pytest.approx(1.10460)
    assert tr.profit == -16.0 and tr.realized is True and tr.won is False


def test_a_boundary_closed_deal_is_carried_not_realised(tmp_path):
    path = _write(tmp_path, "Apex_ExecutionAC_EURUSD_2020.htm", [
        (_t(2, 6), 1.10, 0.08, datetime(2020, 12, 30, 23, 59, 59), 1.12, 160.0, f5.BOUNDARY_COMMENT),
    ])
    tr = f5.pair_trades(f5.parse_deals(path), 2020)[0]
    assert tr.realized is False and tr.won is True


def test_a_multi_slice_entry_pairs_fifo_and_volume_weights_the_entry_price(tmp_path):
    """Two in-deals (0.06 + 0.02) then one out of 0.08: entry price is the volume-weighted mean."""
    n = 0
    rows = []
    n += 1
    rows.append(_deal_row(n, "2020.01.02 06:00:00", "buy", "in", "0.06", "1.10000"))
    n += 1
    rows.append(_deal_row(n, "2020.01.02 06:01:00", "buy", "in", "0.02", "1.12000"))
    n += 1
    rows.append(_deal_row(n, "2020.01.02 09:00:00", "sell", "out", "0.08", "1.11000", "-16.00",
                          "sl 1.11000"))
    html = _HEAD + _DEALS_HEAD + "".join(rows) + _TAIL
    path = os.path.join(str(tmp_path), "Apex_ExecutionAC_EURUSD_2020.htm")
    with open(path, "wb") as fh:
        fh.write(html.encode("utf-16"))
    tr = f5.pair_trades(f5.parse_deals(path), 2020)[0]
    assert tr.entry_time == datetime(2020, 1, 2, 6, 0, 0)          # FIRST matched in-deal
    assert tr.entry_price == pytest.approx((1.10 * 0.06 + 1.12 * 0.02) / 0.08)


def test_an_out_deal_with_no_matching_entry_is_dropped(tmp_path):
    path = _write(tmp_path, "Apex_ExecutionAC_EURUSD_2020.htm", [
        (_t(2, 6), 1.10, 0.08, _t(2, 12), 1.10260, -16.0, "sl 1.10260"),
    ])
    deals = f5.parse_deals(path)
    deals.insert(0, [c for c in deals[0]])       # a stray out-deal with no open
    deals[0][4] = "out"
    trades = f5.pair_trades(deals, 2020)
    assert len(trades) == 1, "an unattributable out-deal must not invent a trade"


# --------------------------------------------------------------- 2. features: no look-ahead, None

def test_regime_features_read_only_bars_strictly_before_the_entry_day():
    """The entry day's own daily bar closes AFTER an intraday entry, so it must not be read."""
    bars = _bars(300)
    days = [b.day for b in bars]
    entry_day = bars[250].day                 # i = 250 >= the 200-day window
    trade = f5.Trade(entry_time=datetime(entry_day.year, entry_day.month, entry_day.day, 9),
                     exit_time=datetime(entry_day.year, entry_day.month, entry_day.day, 12),
                     volume=0.08, entry_price=1.2, profit=-16.0, comment="sl 1.19", year=2019)
    feats = f5.features_for(trade, bars, days)
    i = days.index(entry_day)
    expected = (bars[i - 1].close - sum(b.close for b in bars[i - 200:i]) / 200) \
        / (sum(b.close for b in bars[i - 200:i]) / 200)
    assert feats["dist_ma200"] == pytest.approx(expected), "must use bars STRICTLY before entry"
    assert feats["entry_hour"] == 9.0


def test_a_feature_with_insufficient_history_is_none_not_zero():
    bars = _bars(10)                       # far fewer than the 200-day mean needs
    days = [b.day for b in bars]
    trade = f5.Trade(entry_time=datetime(2019, 1, 5, 9), exit_time=datetime(2019, 1, 5, 12),
                     volume=0.08, entry_price=1.2, profit=-16.0, comment="sl 1.19", year=2019)
    feats = f5.features_for(trade, bars, days)
    assert feats["dist_ma200"] is None
    assert feats["atr14"] is None
    assert feats["realised_vol20"] is None
    # the clock features need no history and are always measured
    assert feats["entry_hour"] == 9.0 and feats["volume"] == 0.08


# --------------------------------------------------------------- 3. separation: single class = None

def test_a_single_class_book_makes_every_auc_none_not_half():
    """Zero winners is NOT MEASURABLE: 0.5 would read as 'no separation', a claim we cannot make."""
    bars = _bars(300)
    trades = [f5.Trade(entry_time=datetime(2019, 6, 1 + k, 9), exit_time=datetime(2019, 6, 1 + k, 12),
                       volume=0.08, entry_price=1.2, profit=-16.0, comment="sl 1.19", year=2019)
              for k in range(5)]
    report = f5.attribute(trades, bars, realized_only=True)
    assert all(sp.auc is None for sp in report.values())
    assert all(sp.n_win == 0 for sp in report.values())
    assert f5.separating_features(report) == []


def test_separating_features_honours_the_threshold_and_excludes_the_outcome_feature():
    from harness.feature_separation import Separation, SeparationReport

    report = SeparationReport({
        "entry_hour": Separation(0.70, 5, 5),
        "atr14": Separation(0.55, 5, 5),
        "hold_minutes": Separation(0.99, 5, 5),
    })
    seps = f5.separating_features(report, threshold=0.10)
    assert [n for n, _ in seps] == ["entry_hour"], \
        "hold_minutes is the outcome, not an entry feature, and atr14 does not separate"


# --------------------------------------------------------------- 4. measured cost

def test_round_trip_cost_is_two_position_changes_of_the_measured_mean():
    tr = f5.Trade(entry_time=datetime(2020, 1, 2, 6), exit_time=datetime(2020, 1, 2, 12),
                  volume=0.08, entry_price=1.10, profit=-16.0, comment="sl 1.10", year=2020)
    assert tr.notional_usd == pytest.approx(0.08 * 100_000 * 1.10)
    one = f5.cost_usd(tr, f5.MEASURED_COST_BPS, round_trip=False)
    two = f5.cost_usd(tr, f5.MEASURED_COST_BPS, round_trip=True)
    assert one == pytest.approx(tr.notional_usd * f5.MEASURED_COST_BPS / 10_000.0)
    assert two == pytest.approx(2.0 * one)


def test_net_after_cost_is_negative_on_the_realized_book():
    trades = [f5.Trade(entry_time=datetime(2020, 1, 2, 6), exit_time=datetime(2020, 1, 2, 12),
                       volume=0.08, entry_price=1.10, profit=-16.0, comment="sl 1.10", year=2020)
              for _ in range(3)]
    net = f5.net_after_cost(trades, f5.MEASURED_COST_BPS, realized_only=True, round_trip=True)
    assert net["realized_net"] == pytest.approx(-48.0)
    assert net["net_after_cost"] < net["realized_net"] < 0.0


# --------------------------------------------------------------- 5. the frozen ReSpec contract

def test_the_contract_refuses_a_test_result_before_the_rule_is_frozen():
    respec = ReSpec(bot_id=f5.BOT_ID, dev=f5.DEV_WINDOW, test=f5.TEST_WINDOW)
    with pytest.raises(NotPreRegistered):
        respec.record_test(total_return=0.0, gate_passed=True)
    with pytest.raises(NotPreRegistered):
        respec.test_result()


def test_the_contract_refuses_an_overlapping_test_window():
    with pytest.raises(WindowOverlap):
        ReSpec(bot_id=f5.BOT_ID, dev=("2019-01-01", "2022-12-31"), test=("2022-06-01", "2024-12-31"))


def test_pre_registration_needs_a_measured_separation_and_cannot_be_rewritten():
    respec = ReSpec(bot_id=f5.BOT_ID, dev=f5.DEV_WINDOW, test=f5.TEST_WINDOW)
    with pytest.raises(NotPreRegistered):
        respec.pre_register(rule="guess", attribution={"separation": None})
    respec.pre_register(rule="null", attribution={"separation": {"entry_hour": None}})
    with pytest.raises(AlreadyPreRegistered):
        respec.pre_register(rule="again")


def test_the_verdict_is_derived_not_declared():
    respec = ReSpec(bot_id=f5.BOT_ID, dev=f5.DEV_WINDOW, test=f5.TEST_WINDOW)
    respec.pre_register(rule="null", attribution={"separation": {"entry_hour": None}})
    assert respec.verdict() == "not-measured"
    respec.record_test(total_return=-0.19, gate_passed=False)
    assert respec.verdict() == "still-losing", "a losing out-of-sample result cannot claim a pass"
    respec2 = ReSpec(bot_id=f5.BOT_ID, dev=f5.DEV_WINDOW, test=f5.TEST_WINDOW)
    respec2.pre_register(rule="null", attribution={"separation": {"entry_hour": None}})
    respec2.record_test(total_return=0.05, gate_passed=False)
    assert respec2.verdict() == "improved-not-passing"
    respec3 = ReSpec(bot_id=f5.BOT_ID, dev=f5.DEV_WINDOW, test=f5.TEST_WINDOW)
    respec3.pre_register(rule="null", attribution={"separation": {"entry_hour": None}})
    # CORRECTED AT CONSOLIDATION. `fixed` now requires BEATING A RECORDED BASELINE, not merely
    # clearing the gate. Unit D5 proved the old rule wrong: C5's re-spec made the bot WORSE by
    # 0.07 pp and still derived `fixed`, because unmodified C5 already cleared the gate. A gate that
    # cannot tell a fix from a no-op certifies nothing, so the baseline is recorded here.
    respec3.record_baseline_test(total_return=0.01, gate_passed=False)
    respec3.record_test(total_return=0.05, gate_passed=True)
    assert respec3.verdict() == "fixed"


def test_a_gate_pass_without_a_baseline_is_unverified_not_fixed():
    """The counterpart, pinned so the correction above cannot silently regress."""
    r = ReSpec(bot_id=f5.BOT_ID, dev=f5.DEV_WINDOW, test=f5.TEST_WINDOW)
    r.pre_register(rule="null", attribution={"separation": {"entry_hour": None}})
    r.record_test(total_return=0.05, gate_passed=True)
    assert r.verdict() == "passes-gate-unverified"


# --------------------------------------------------------------- 6. the real corpus

@pytest.mark.integration
def test_the_archived_bot_has_no_realised_winner_in_any_year():
    """The whole finding, pinned against the reports on disk: every strategy exit was a stop."""
    trades, paths = f5.load_trades()
    if not paths:
        pytest.skip("no archived Apex_ExecutionAC reports under docs/multi_year/")
    realized = [t for t in trades if t.realized]
    carried = [t for t in trades if not t.realized]
    assert len(trades) == 455 and len(realized) == 444 and len(carried) == 11
    assert all(t.comment.strip().lower().startswith("sl") for t in realized), \
        "every strategy-closed exit is a stop-loss"
    assert all(t.comment.strip().lower() == f5.BOUNDARY_COMMENT for t in carried)
    assert sum(1 for t in realized if t.won) == 0, \
        "the realized book has ZERO winners in every archived year"
    assert sum(1 for t in carried if t.won) == 11, \
        "every 'winner' is a tester-boundary mark, not a strategy exit"


@pytest.mark.integration
def test_realized_book_separation_is_not_measured_and_the_verdict_is_still_losing():
    trades, paths = f5.load_trades()
    if not paths:
        pytest.skip("no archived Apex_ExecutionAC reports under docs/multi_year/")
    bars = f5.load_daily()
    realized_report = f5.attribute(trades, bars, realized_only=True)
    assert all(sp.auc is None for sp in realized_report.values()), \
        "a single-class (no-winner) realized book cannot separate: every AUC is None"
    assert f5.separating_features(realized_report) == []

    respec, _rr, _fr, dev, test = f5.build_respec(trades, bars)
    assert respec.is_pre_registered()
    assert respec.verdict() == "still-losing"
    assert test["gate_passed"] is False
    assert test["net_after_cost"] < 0.0
    assert dev["gate_passed"] is False


@pytest.mark.integration
def test_the_full_book_separation_is_the_boundary_mechanism():
    """The only 'wins' are boundary marks: the separating features are the outcome and the calendar."""
    trades, paths = f5.load_trades()
    if not paths:
        pytest.skip("no archived Apex_ExecutionAC reports under docs/multi_year/")
    bars = f5.load_daily()
    full = f5.attribute(trades, bars, realized_only=False)
    assert full["hold_minutes"].auc is not None and full["hold_minutes"].auc > 0.9, \
        "hold_minutes (the OUTCOME) trivially separates a boundary-carried winner"
    if full["entry_day_of_year"].auc is not None:
        assert full["entry_day_of_year"].auc > 0.7, \
            "carried winners were opened late in the year — calendar proximity to the boundary"
