"""
The FX fleet's "profitable years" are an artefact of WHERE THE BACKTEST WINDOW ENDS.

MEASURED BASIS (34 archived real-tick per-year reports, docs/multi_year*/):
  In every cell that shows a winner, the winning deal's comment is ``end of test`` — MT5's
  marker for a position the TESTER force-closed at the boundary. The strategy never exited it.
  FadeExtreme is the only bot whose winners exit on ``tp``; it is also the only bot that is not
  concentrated. So the fleet's gross profit is not realised edge, it is an open position marked
  at an arbitrary calendar date.

WHAT THIS PINS
  1. The parser reads the report's own summary count and every closed deal, and a trade's P&L is
     Profit + Commission + Swap (the report's "Largest profit trade" is net of swap; using the
     Profit column alone overstates it).
  2. A deal whose comment is ``end of test`` is CARRIED, not REALISED. Only deals the strategy
     itself closed (``sl ...``, ``tp ...``) count as realised.
  3. Concentration is measured on the REALISED book. A cell whose realised book has no winner
     has concentration ``None`` — NOT MEASURED, never 0.0 and never a pass.
  4. A carried winner must not make a year profitable.
  5. The pre-registered fleet gate (>= 4 of 6 years positive AND max single-trade share < 30%,
     from EIGHT_BOT_SPEC) is evaluated on the realised book and refuses to pass a bot whose
     share is NOT MEASURED.

Run: pytest tests/test_mql5_concentration_fix.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import glob
import os
from typing import List, Optional, Tuple

import pytest

from tools.mql5_concentration_fix import (BOUNDARY_COMMENT, FREE_SHARE, cell_verdict,
                                          concentration_of, diagnose, fleet_verdict,
                                          parse_report)

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(REPO_ROOT, "docs")

_HEAD = (
    "<html><head><title>Strategy Tester Report</title></head><body>"
    "<table cellspacing=\"1\" cellpadding=\"3\" border=\"0\">"
)
_TAIL = "</table></body></html>"

_DEALS_HEAD = (
    "<tr align=\"center\">"
    "<th colspan=\"13\" style=\"height: 25px\"><div><b>Deals</b></div></th>"
    "</tr>"
    "<tr align=\"center\" bgcolor=\"#E5F0FC\">"
    "<td><b>Time</b></td><td><b>Deal</b></td><td><b>Symbol</b></td><td><b>Type</b></td>"
    "<td><b>Direction</b></td><td><b>Volume</b></td><td><b>Price</b></td><td><b>Order</b></td>"
    "<td><b>Commission</b></td><td><b>Swap</b></td><td><b>Profit</b></td><td><b>Balance</b></td>"
    "<td><b>Comment</b></td>"
    "</tr>"
)


def _cell(value: str) -> str:
    return "<td nowrap>%s</td>" % value


def _out_row(deal_no: int, profit: str, commission: str, swap: str, comment: str) -> str:
    """One closed trade: 13 cells, Direction='out', the shape the real reports use."""
    cells = [
        "2024.01.0%d 00:00:00" % (deal_no % 9 + 1),
        str(deal_no),
        "XAUUSD",
        "sell",
        "out",
        "0.04",
        "2000.00",
        str(deal_no),
        commission,
        swap,
        profit,
        "10000.00",
        comment,
    ]
    return "<tr bgcolor=\"#FFFFFF\" align=right>%s</tr>" % "".join(_cell(c) for c in cells)


def _report_bytes(trades: List[Tuple[str, str, str, str]], declared: int,
                  symbol: str = "XAUUSD") -> bytes:
    """A minimal UTF-16LE MT5 Strategy Tester report holding exactly `trades`."""
    summary = (
        "<tr align=\"right\"><td colspan=\"3\">Symbol:</td>"
        "<td colspan=\"10\" align=\"left\"><b>%s</b></td></tr>"
        "<tr align=\"right\"><td colspan=\"3\">Total Trades:</td>%s</tr>"
        % (symbol, _cell("<b>%d</b>" % declared))
    )
    rows = "".join(_out_row(i + 1, *t) for i, t in enumerate(trades))
    html = _HEAD + summary + _DEALS_HEAD + rows + _TAIL
    return html.encode("utf-16")            # BOM included, exactly like the real reports


def _write(tmp_path, name: str, trades, declared: Optional[int] = None,
           symbol: str = "XAUUSD") -> str:
    path = os.path.join(str(tmp_path), name)
    with open(path, "wb") as fh:
        fh.write(_report_bytes(trades, declared if declared is not None else len(trades),
                               symbol=symbol))
    return path


# --------------------------------------------------------------- 1. the parser

def test_parse_reads_every_closed_deal_and_the_declared_trade_count(tmp_path):
    """The report's own summary count and the deal rows must agree, and both must be read."""
    path = _write(tmp_path, "Apex_GoldTrend_2024.htm", [
        ("100.00", "0.00", "0.00", "tp 2000.00"),
        ("-10.00", "0.00", "0.00", "sl 1990.00"),
        ("-20.00", "0.00", "0.00", "sl 1980.00"),
    ])
    rep = parse_report(path)
    assert rep.declared_trades == 3, "the report's own Total Trades must be read"
    assert rep.closed_trades == 3, "every 'out' deal is one closed trade"
    assert rep.bot == "Apex_GoldTrend"
    assert rep.year == 2024
    assert rep.symbol == "XAUUSD"


def test_a_trade_pnl_is_profit_plus_commission_plus_swap(tmp_path):
    """The report's 'Largest profit trade' is net of swap; the Profit column alone overstates."""
    path = _write(tmp_path, "Apex_GoldTrend_2024.htm", [
        ("2343.60", "0.00", "-157.95", "end of test"),
    ])
    rep = parse_report(path)
    assert abs(rep.trades[0].pnl - 2185.65) < 1e-9, \
        "trade P&L must be Profit + Commission + Swap, got %r" % (rep.trades[0].pnl,)


# --------------------------------------------------------------- 2. carried vs realised

def test_a_boundary_closed_deal_is_carried_not_realised(tmp_path):
    """'end of test' is MT5's marker for a position the TESTER closed, not the strategy."""
    path = _write(tmp_path, "Apex_GoldTrend_2024.htm", [
        ("2185.65", "0.00", "0.00", BOUNDARY_COMMENT),
    ])
    rep = parse_report(path)
    assert rep.trades[0].realized is False
    assert rep.realized_pnls == ()
    assert rep.carried_pnls == (2185.65,)


def test_a_strategy_closed_deal_is_realised(tmp_path):
    """A stop or a take-profit is the strategy's own exit and therefore realised."""
    path = _write(tmp_path, "Apex_FadeExtreme_2024.htm", [
        ("100.00", "0.00", "0.00", "tp 1.07581"),
        ("-50.00", "0.00", "0.00", "sl 1.09000"),
    ])
    rep = parse_report(path)
    assert [t.realized for t in rep.trades] == [True, True]
    assert rep.realized_pnls == (100.0, -50.0)
    assert rep.carried_pnls == ()


# --------------------------------------------------------------- 3. concentration on realised

def test_concentration_is_measured_on_the_realised_book(tmp_path):
    """One carried monster plus four equal realised winners: realised share is 25%, not 100%."""
    path = _write(tmp_path, "Apex_GoldTrend_2024.htm", [
        ("9000.00", "0.00", "0.00", BOUNDARY_COMMENT),
        ("25.00", "0.00", "0.00", "tp 2000.00"),
        ("25.00", "0.00", "0.00", "tp 2001.00"),
        ("25.00", "0.00", "0.00", "tp 2002.00"),
        ("25.00", "0.00", "0.00", "tp 2003.00"),
    ])
    rep = parse_report(path)
    assert abs(rep.concentration_realized - 0.25) < 1e-12
    # The all-deals figure the existing grid runner prints is 9000/9100 = 0.989: the carried
    # monster dominates it. Kept for audit, and demonstrably not the realised statistic.
    assert abs(rep.concentration_reported - 9000.0 / 9100.0) < 1e-12
    assert rep.concentration_reported > rep.concentration_realized


def test_concentration_is_none_when_the_realised_book_has_no_winner(tmp_path):
    """No realised winner is NOT MEASURED — 0.0 would read as 'perfectly diversified'."""
    path = _write(tmp_path, "Apex_GoldTrend_2024.htm", [
        ("2185.65", "0.00", "0.00", BOUNDARY_COMMENT),
        ("-50.00", "0.00", "0.00", "sl 1990.00"),
    ])
    rep = parse_report(path)
    assert rep.concentration_realized is None
    assert concentration_of([]) is None


# --------------------------------------------------------------- 4. the year verdict

def test_a_carried_winner_does_not_make_a_year_profitable(tmp_path):
    """The carried profit is an open position, not cash: the realised year is a loss."""
    path = _write(tmp_path, "Apex_GoldTrend_2024.htm", [
        ("2185.65", "0.00", "0.00", BOUNDARY_COMMENT),
        ("-500.00", "0.00", "0.00", "sl 1990.00"),
    ])
    verdict = cell_verdict(parse_report(path))
    assert verdict["profitable"] is False, \
        "a year whose only winner was closed by the tester boundary is not a profitable year"
    assert abs(verdict["realized_net"] - (-500.0)) < 1e-9
    assert verdict["passes"] is False


# --------------------------------------------------------------- 5. the pre-registered gate

def _bot_reports(tmp_path, bot: str, years) -> List[str]:
    paths = []
    for year, trades in years:
        paths.append(_write(tmp_path, "%s_%d.htm" % (bot, year), trades))
    return paths


def test_gate_rejects_a_hundred_percent_realised_share(tmp_path):
    """Six positive years, but every year's whole realised profit is one trade."""
    years = [(2019 + i, [("100.00", "0.00", "0.00", "tp 1.0"),
                         ("-40.00", "0.00", "0.00", "sl 1.1")]) for i in range(6)]
    paths = _bot_reports(tmp_path, "Apex_One", years)
    verdict = fleet_verdict([parse_report(p) for p in paths])["Apex_One"]
    assert verdict["positive_years"] == 6
    assert abs(verdict["max_share"] - 1.0) < 1e-12
    assert verdict["passes"] is False, "a 100 percent single-trade share must fail the gate"


def test_gate_accepts_four_of_six_positive_years_under_thirty_percent(tmp_path):
    """The EIGHT_BOT_SPEC rule: >= 4 of 6 years positive AND max single-trade share < 30%."""
    winning = [("25.00", "0.00", "0.00", "tp 1.0") for _ in range(4)]
    winning.append(("-10.00", "0.00", "0.00", "sl 1.1"))
    losing = [("-10.00", "0.00", "0.00", "sl 1.1")]
    years = [(2019 + i, winning if i < 4 else losing) for i in range(6)]
    paths = _bot_reports(tmp_path, "Apex_Good", years)
    verdict = fleet_verdict([parse_report(p) for p in paths])["Apex_Good"]
    assert verdict["positive_years"] == 4
    assert abs(verdict["max_share"] - 0.25) < 1e-12
    assert verdict["passes"] is True


def test_gate_does_not_pass_a_bot_whose_share_is_not_measured(tmp_path):
    """An unmeasured share is a refusal reason, never a pass."""
    years = [(2019 + i, [("100.00", "0.00", "0.00", BOUNDARY_COMMENT),
                         ("-10.00", "0.00", "0.00", "sl 1.1")]) for i in range(6)]
    paths = _bot_reports(tmp_path, "Apex_Carried", years)
    verdict = fleet_verdict([parse_report(p) for p in paths])["Apex_Carried"]
    assert verdict["max_share"] is None
    assert verdict["positive_years"] == 0
    assert verdict["passes"] is False
    assert verdict["reason"], "a refusal must name its reason"


# --------------------------------------------------------------- 6. the real corpus

@pytest.mark.integration
def test_the_archived_fleet_reports_carry_their_profit_to_the_boundary():
    """The measured defect, pinned against the real reports on disk.

    Every archived bot except FadeExtreme has a NEGATIVE realised net in every cell that shows a
    winner: the only profit in those cells is a position the tester boundary closed. FadeExtreme
    is the one bot that exits on take-profit, and it is the one bot that is not concentrated.
    """
    paths = sorted(glob.glob(os.path.join(DOCS, "multi_year*", "*.htm")))
    if not paths:
        pytest.skip("no archived per-year reports under docs/multi_year*/")
    reports = [parse_report(p) for p in paths]
    d = diagnose(reports)

    assert d["reports"] == 49, "the archived per-year corpus"
    assert d["cells_with_a_winner"] == 34
    assert d["cells_whose_top_winner_is_carried"] == 28, (
        "28 of the 34 winning cells earn their whole profit from a boundary-closed position; "
        "measured %d" % d["cells_whose_top_winner_is_carried"])
    assert d["carried_deals"] == 42 and d["carried_winners"] == 37
    assert d["carried_net_usd"] > 0 > d["realized_net_usd"], (
        "the fleet's reported net is carried profit sitting on top of a realised loss: "
        "reported=%.2f carried=%.2f realised=%.2f"
        % (d["reported_net_usd"], d["carried_net_usd"], d["realized_net_usd"]))

    non_fade = [r for r in reports
                if r.bot != "Apex_FadeExtreme" and any(t.pnl > 0.0 for t in r.trades)]
    assert len(non_fade) == 28
    assert all(r.top_winner_is_carried for r in non_fade)
    assert all(r.realized_net <= 0.0 for r in non_fade), (
        "strip the boundary carry and not one of these 'profitable' years has a positive "
        "realised net")
    assert sum(1 for r in non_fade if r.realized_net < 0.0) == 27, (
        "27 of the 28 are a realised LOSS; the 28th (VolExpansion 2021) has no realised trade "
        "at all, so its realised net is exactly 0.0")

    fade = [r for r in reports if r.bot == "Apex_FadeExtreme"]
    assert len(fade) == 6
    assert all(not r.top_winner_is_carried for r in fade), \
        "FadeExtreme exits on take-profit, so its top winner is never a boundary close"
    assert all(r.concentration_realized is not None and r.concentration_realized < FREE_SHARE
               for r in fade), "the one bot with realised exits must also be diversified"
