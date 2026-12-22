"""F3 — attribution and pre-registered re-spec of Apex_VolExpansion (GBPJPY H1).

WHAT THIS PINS
  1. The archived per-deal rows pair ('in' -> 'out') into round trips, each joined to the S/L its
     entry ORDER carried — so the stop distance the EA actually set is recoverable from the
     report itself.
  2. On the REALISED book Apex_VolExpansion has ZERO winners across all six archived years: every
     trade the STRATEGY closed was a stop-loss, and every 'winner' is a trade the TESTER closed at
     the window boundary ('end of test'). A single-class book makes every feature's AUC ``None``
     — NOT MEASURED, never 0.5.
  3. The entry features are read at the last CLOSED bar strictly BEFORE the fill, so no look-ahead
     (mid-bar re-entries and weekend gaps included).
  4. The measured cost overlay (mean 22.2 bps) is charged on the traded notional.
  5. The frozen ``ReSpec`` refuses a test result before the rule is frozen, refuses an overlapping
     test window, and DERIVES its verdict — a losing out-of-sample result cannot claim a pass.

Run: pytest tests/test_fix_vol_expansion.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import os
from typing import List, Optional, Sequence

import pytest

from mql5bots.respec import vol_expansion as f3
from harness.fix_contract import AlreadyPreRegistered, NotPreRegistered, ReSpec, WindowOverlap

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(REPO_ROOT, "docs")


# ------------------------------------------------------------------ synthetic report builder

def _cell(v: str) -> str:
    return "<td nowrap>%s</td>" % v


def _row(cells: Sequence[str]) -> str:
    return "<tr bgcolor=\"#FFFFFF\" align=right>%s</tr>" % "".join(_cell(c) for c in cells)


def _orders_head() -> str:
    return (
        "<tr align=\"center\"><th colspan=\"11\">Orders</th></tr>"
        "<tr align=\"center\" bgcolor=\"#E5F0FC\">"
        "<td><b>Open Time</b></td><td><b>Order</b></td><td><b>Symbol</b></td><td><b>Type</b></td>"
        "<td><b>Volume</b></td><td><b>Price</b></td><td><b>S / L</b></td><td><b>T / P</b></td>"
        "<td><b>Time</b></td><td><b>State</b></td><td><b>Comment</b></td></tr>")


def _deals_head() -> str:
    return (
        "<tr align=\"center\"><th colspan=\"13\">Deals</th></tr>"
        "<tr align=\"center\" bgcolor=\"#E5F0FC\">"
        "<td><b>Time</b></td><td><b>Deal</b></td><td><b>Symbol</b></td><td><b>Type</b></td>"
        "<td><b>Direction</b></td><td><b>Volume</b></td><td><b>Price</b></td><td><b>Order</b></td>"
        "<td><b>Commission</b></td><td><b>Swap</b></td><td><b>Profit</b></td><td><b>Balance</b></td>"
        "<td><b>Comment</b></td></tr>")


def _report_bytes(entries, symbol: str = "GBPJPY") -> bytes:
    """entries = (order_no, open_time, side, entry_px, sl_px, exit_time, exit_px, pnl, cmt)."""
    rows: List[str] = []
    for (no, ot, side, epx, slpx, xt, xpx, pnl, cmt) in entries:
        rows.append(_row([ot, str(no), symbol, side, "0.07 / 0.07", "0.000", "%.3f" % slpx,
                          "", ot, "filled", "Apex_VolExpansion"]))
    html = ["<html><head><title>Strategy Tester Report</title></head><body><table>",
            "<tr align=\"right\"><td colspan=\"3\">Symbol:</td><td colspan=\"10\"><b>%s</b></td></tr>"
            % symbol, _orders_head(), _deals_head()]
    html.append("".join(rows))
    d = []
    for (no, ot, side, epx, slpx, xt, xpx, pnl, cmt) in entries:
        d.append(_row([ot, str(no * 2), symbol, side, "in", "0.07", "%.3f" % epx, str(no),
                       "0.00", "0.00", "0.00", "10000.00", "Apex_VolExpansion"]))
        d.append(_row([xt, str(no * 2 + 1), symbol, "buy" if side == "sell" else "sell", "out",
                       "0.07", "%.3f" % xpx, str(no), "0.00", "0.00", "%.2f" % pnl,
                       "10000.00", cmt]))
    html.append("".join(d))
    html.append("</table></body></html>")
    return "".join(html).encode("utf-16")


def _write(tmp_path, name: str, entries) -> str:
    path = os.path.join(str(tmp_path), name)
    with open(path, "wb") as fh:
        fh.write(_report_bytes(entries))
    return path


# ------------------------------------------------------------------ 1. parsing + S/L join

def test_parse_joins_each_round_trip_to_the_stop_its_entry_order_carried(tmp_path):
    path = _write(tmp_path, "Apex_VolExpansion_2023.htm", [
        (2, "2023.01.02 07:00:00", "sell", 158.124, 159.317,
         "2023.01.04 19:07:40", 159.317, -63.25, "sl 159.317"),
    ])
    trades = f3.parse_trades(path)
    assert len(trades) == 1
    t = trades[0]
    assert t.year == 2023 and t.side == "sell"
    assert t.entry_price == pytest.approx(158.124)
    assert t.stop_price == pytest.approx(159.317)
    assert t.stop_distance == pytest.approx(1.193)
    assert t.realised is True and t.carried is False
    assert t.pnl == pytest.approx(-63.25)


def test_a_boundary_closed_deal_is_carried_not_realised(tmp_path):
    path = _write(tmp_path, "Apex_VolExpansion_2021.htm", [
        (2, "2021.02.04 16:00:00", "buy", 144.072, 143.734,
         "2021.12.30 23:59:59", 150.0, 592.93, f3.BOUNDARY_COMMENT),
    ])
    t = f3.parse_trades(path)[0]
    assert t.carried is True and t.realised is False
    assert t.pnl > 0.0, "the 'winner' is a tester-boundary mark"


# ------------------------------------------------------------------ 2. features: no look-ahead

def _bars(n: int, start: float = 150.0) -> List[f3.Bar]:
    """A deterministic H1 series, one bar per hour from a fixed epoch."""
    t0 = 1_700_000_000 - (1_700_000_000 % 3600)
    out = []
    px = start
    for i in range(n):
        o = px
        c = px + 0.01
        out.append(f3.Bar(t0 + i * 3600, o, max(o, c) + 0.02, min(o, c) - 0.02, c))
        px = c
    return out


def test_features_read_the_last_closed_bar_strictly_before_the_fill(tmp_path):
    bars = _bars(400)
    # a fill exactly at bar 300's open -> decision bar is 299
    fill_t = bars[300].time
    import datetime as _dt
    when = _dt.datetime.fromtimestamp(fill_t, _dt.timezone.utc).strftime("%Y.%m.%d %H:%M:%S")
    path = _write(tmp_path, "Apex_VolExpansion_2023.htm", [
        (2, when, "buy", bars[300].open, bars[300].open - 1.0,
         "2023.12.30 23:59:59", bars[300].open + 5.0, 100.0, f3.BOUNDARY_COMMENT)])
    t = f3.parse_trades(path)[0]
    feats, kept = f3.build_dataset([t], bars)
    assert len(kept) == 1, "the entry bar must be in the exported history"
    assert feats[0]["direction"] == 1.0
    # decision bar is bars[299]: its close drives the body/ATR, and it is strictly before the fill
    assert bars[299].time < f3._parse_report_time(t.entry_time)


def test_a_feature_with_insufficient_history_is_absent_not_zero(tmp_path):
    bars = _bars(20)                       # far fewer than lookback + vol_window
    import datetime as _dt
    when = _dt.datetime.fromtimestamp(bars[19].time, _dt.timezone.utc).strftime("%Y.%m.%d %H:%M:%S")
    path = _write(tmp_path, "Apex_VolExpansion_2023.htm", [
        (2, when, "buy", bars[19].open, bars[19].open - 1.0,
         "2023.12.30 23:59:59", bars[19].open + 5.0, 100.0, f3.BOUNDARY_COMMENT)])
    t = f3.parse_trades(path)[0]
    feats, kept = f3.build_dataset([t], bars)
    assert feats == [] and kept == [], "insufficient history -> NOT MEASURED, not a zero feature"


# ------------------------------------------------------------------ 3. separation: single class

def test_a_single_class_book_makes_every_auc_none_not_half():
    """Zero winners is NOT MEASURABLE: 0.5 would read as 'no separation', a claim we cannot make."""
    feats = [{"hour": float(i), "vol_ratio": 1.6} for i in range(5)]
    report = f3.attribute(feats, [False] * 5)
    assert report["n_win"] == 0 and report["n_loss"] == 5
    assert all(v is None for v in report["separation"].values())


def test_separation_flags_a_perfect_separator():
    feats = [{"f": 1.0}, {"f": 2.0}, {"f": 3.0}, {"f": 4.0}]
    report = f3.attribute(feats, [False, False, True, True])
    assert report["separation"]["f"] == pytest.approx(1.0)


# ------------------------------------------------------------------ 4. measured cost

def test_cost_overlay_charges_the_measured_mean_on_traded_notional():
    t = f3.Trade(year=2023, entry_time="2023.01.02 07:00:00", exit_time="2023.01.03 07:00:00",
                 side="buy", lots=0.07, entry_price=158.0, stop_price=156.0, exit_price=157.0,
                 profit=-10.0, commission=0.0, swap=0.0, comment="sl 156.0")
    cost = f3.cost_overlay_usd([({}, t)])
    expected = 0.07 * f3.CONTRACT_SIZE_GBP * f3.GBPUSD_ASSUMED * f3.MEASURED_COST_BPS / 10_000.0
    assert cost == pytest.approx(expected)


# ------------------------------------------------------------------ 5. the frozen ReSpec contract

def test_the_contract_refuses_a_test_result_before_the_rule_is_frozen():
    respec = ReSpec(bot_id="Apex_VolExpansion", dev=f3.DEV, test=f3.TEST)
    with pytest.raises(NotPreRegistered):
        respec.record_test(total_return=0.0, gate_passed=True)
    with pytest.raises(NotPreRegistered):
        respec.test_result()


def test_the_contract_refuses_an_overlapping_test_window():
    with pytest.raises(WindowOverlap):
        ReSpec(bot_id="Apex_VolExpansion", dev=("2019-01-01", "2022-12-31"),
               test=("2022-06-01", "2024-12-31"))


def test_pre_registration_needs_a_measured_separation_and_cannot_be_rewritten():
    respec = ReSpec(bot_id="Apex_VolExpansion", dev=f3.DEV, test=f3.TEST)
    with pytest.raises(NotPreRegistered):
        respec.pre_register(rule="guess", attribution={"separation": None})
    respec.pre_register(rule="null", attribution={"separation": {"vol_ratio": None}})
    with pytest.raises(AlreadyPreRegistered):
        respec.pre_register(rule="again")


def test_the_verdict_is_derived_not_declared():
    respec = ReSpec(bot_id="Apex_VolExpansion", dev=f3.DEV, test=f3.TEST)
    respec.pre_register(rule="null", attribution={"separation": {"vol_ratio": None}})
    assert respec.verdict() == "not-measured"
    respec.record_test(total_return=-296.74, gate_passed=False)
    assert respec.verdict() == "still-losing", "a losing out-of-sample result cannot claim a pass"


# ------------------------------------------------------------------ 6. the real corpus

@pytest.mark.integration
def test_the_archived_bot_has_no_realised_winner_in_any_year():
    trades = f3.load_all_trades()
    if not trades:
        pytest.skip("no archived Apex_VolExpansion reports under docs/multi_year_volexpansion/")
    realised = [t for t in trades if t.realised]
    carried = [t for t in trades if t.carried]
    assert len(trades) == 107 and len(realised) == 102 and len(carried) == 5
    assert all(t.comment.strip().lower().startswith("sl") for t in realised), \
        "every strategy-closed exit is a stop-loss"
    assert all(t.comment.strip().lower() == f3.BOUNDARY_COMMENT for t in carried)
    assert sum(1 for t in realised if t.pnl > 0) == 0, \
        "the realised book has ZERO winners in every archived year"
    assert max(t.pnl for t in realised) < 0.0, \
        "EVERY realised trade is a loss -> the realised net is <= 0 for ANY subset"
    assert sum(1 for t in carried if t.pnl > 0) == 5, \
        "every 'winner' is a tester-boundary mark, not a strategy exit"


@pytest.mark.integration
def test_the_reported_net_is_entirely_boundary_carried():
    trades = f3.load_all_trades()
    if not trades:
        pytest.skip("no archived Apex_VolExpansion reports under docs/multi_year_volexpansion/")
    assert sum(t.pnl for t in trades) == pytest.approx(72.79, abs=0.01)
    assert sum(t.pnl for t in trades if t.carried) == pytest.approx(3081.85, abs=0.01)
    assert sum(t.pnl for t in trades if t.realised) == pytest.approx(-3009.06, abs=0.01)


@pytest.mark.integration
def test_realised_book_separation_is_not_measured():
    trades = f3.load_all_trades()
    if not trades:
        pytest.skip("no archived Apex_VolExpansion reports under docs/multi_year_volexpansion/")
    feats, kept = f3.build_dataset(trades)
    assert len(kept) == 107, "every measured trade joins to an exported entry bar"
    report = f3.attribute(feats, [t.pnl > 0 and t.realised for t in kept])
    assert report["n_win"] == 0
    assert all(v is None for v in report["separation"].values()), \
        "a single-class (no-winner) realised book cannot separate: every AUC is None"


@pytest.mark.integration
def test_the_reported_book_separates_only_the_boundary_carried_winners():
    """The 5 'winners' are the 5 carried positions; direction/vol_ratio separate survival."""
    trades = f3.load_all_trades()
    if not trades:
        pytest.skip("no archived Apex_VolExpansion reports under docs/multi_year_volexpansion/")
    feats, kept = f3.build_dataset(trades)
    report = f3.attribute(feats, [t.pnl > 0 for t in kept])
    assert report["n_win"] == 5 and report["n_loss"] == 102
    assert report["separation"]["direction"] == pytest.approx(0.7157, abs=0.001), \
        "every reported winner is a BUY"
    assert report["separation"]["vol_ratio"] == pytest.approx(0.3529, abs=0.001), \
        "reported winners entered a MILD expansion (low vol_ratio)"
    assert all(t.side == "buy" for t in kept if t.pnl > 0)


@pytest.mark.integration
def test_the_frozen_respec_fails_the_gate_and_the_verdict_is_still_losing():
    trades = f3.load_all_trades()
    if not trades:
        pytest.skip("no archived Apex_VolExpansion reports under docs/multi_year_volexpansion/")
    out = f3.evaluate_respec()
    respec = out["respec"]
    assert respec.is_pre_registered()
    assert respec.verdict() == "still-losing"
    assert out["gate_passed"] is False
    assert out["test_net_after_cost"] < 0.0
    assert out["test_filtered"]["positive_years_realised"] == 0
    assert out["test_filtered"]["realised_winners"] == 0, \
        "the frozen filter cannot produce a realised winner: the EA has no exit that realises one"
    # the DEV attribution that motivated the rule is the reported-book separation
    assert out["dev_attribution"]["n_win"] == 3
    assert out["realised_attribution"]["n_win"] == 0
