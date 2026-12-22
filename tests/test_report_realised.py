"""
The realised/carried split is a FIRST-CLASS field of every report.

MEASURED BASIS (49 archived real-tick per-year reports, docs/multi_year*/): MT5's Strategy Tester
force-closes every position still open when the test window ends and writes ``end of test`` on the
closing deal. Across the fleet that boundary carry is +16 405.81 USD sitting on top of a REALISED
loss of -19 684.62 USD: the reported net of -3 278.81 USD is carried profit, not edge. In 28 of the
34 cells that show a winner, the top winner is a boundary close.

WHAT THIS PINS
  1. Every report exposes the seven split fields by name: declared trades, strategy-closed trades,
     boundary-closed (carried) trades, reported net, carried net, realised net, and the
     carried/reported ratio.
  2. A deal whose comment is ``end of test`` is CARRIED, never realised. ``reported_net`` is exactly
     ``realised_net + carried_net``.
  3. A report whose TOP winner is carried is FLAGGED, with a reason. No top winner => the flag
     input is ``None`` (undefined), never a silent ``False``.
  4. ``None`` — NOT ``0.0`` — whenever a value cannot be computed: a report that declares trades
     but whose deals could not be read yields ``None`` nets (0.0 would read as "no carried
     profit", which is the hide this report exists to prevent), and the ratio is ``None`` when the
     reported net is zero.
  5. ``render`` prints all seven fields for EVERY report, and ``main`` refuses a clean exit when
     any report is flagged.

Run: pytest tests/test_report_realised.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import glob
import os
from typing import List, Optional, Tuple

import pytest

from tools.report_realised import (BOUNDARY_COMMENT, REQUIRED_FIELDS, main, parse_report,
                                   realised_split, render, split_fields)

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


def _report_bytes(trades: List[Tuple[str, str, str, str]], declared: Optional[int],
                  symbol: str = "XAUUSD", with_deals: bool = True) -> bytes:
    """A minimal UTF-16LE MT5 Strategy Tester report.

    ``with_deals=False`` omits the Deals table entirely: the report declares trades that cannot be
    read, which is the shape that must yield ``None`` and never ``0.0``.
    """
    count = declared if declared is not None else len(trades)
    summary = (
        "<tr align=\"right\"><td colspan=\"3\">Symbol:</td>"
        "<td colspan=\"10\" align=\"left\"><b>%s</b></td></tr>"
        "<tr align=\"right\"><td colspan=\"3\">Total Trades:</td>%s</tr>"
        % (symbol, _cell("<b>%d</b>" % count))
    )
    rows = "".join(_out_row(i + 1, *t) for i, t in enumerate(trades)) if with_deals else ""
    html = _HEAD + summary + (_DEALS_HEAD if with_deals else "") + rows + _TAIL
    return html.encode("utf-16")


def _write(tmp_path, name: str, trades, declared: Optional[int] = None,
           symbol: str = "XAUUSD", with_deals: bool = True) -> str:
    path = os.path.join(str(tmp_path), name)
    with open(path, "wb") as fh:
        fh.write(_report_bytes(trades, declared, symbol=symbol, with_deals=with_deals))
    return path


# --------------------------------------------------------------- 1. the seven fields

def test_every_required_split_field_is_exposed_by_name(tmp_path):
    """No report may present a headline without these seven fields beside it."""
    path = _write(tmp_path, "Apex_GoldTrend_2024.htm", [
        ("2185.65", "0.00", "0.00", BOUNDARY_COMMENT),
        ("-500.00", "0.00", "0.00", "sl 1990.00"),
    ])
    fields = split_fields(realised_split(parse_report(path)))
    for name in REQUIRED_FIELDS:
        assert name in fields, "required split field %r is missing from the report" % (name,)
    assert set(REQUIRED_FIELDS) == {
        "declared_trades", "strategy_closed_trades", "boundary_closed_trades",
        "reported_net", "carried_net", "realised_net", "carried_to_reported_ratio",
    }


# --------------------------------------------------------------- 2. carried vs realised

def test_a_boundary_closed_deal_is_carried_not_realised(tmp_path):
    """'end of test' is the tester's close, not the strategy's: it is carried, never realised."""
    path = _write(tmp_path, "Apex_GoldTrend_2024.htm", [
        ("2185.65", "0.00", "0.00", BOUNDARY_COMMENT),
        ("-500.00", "0.00", "0.00", "sl 1990.00"),
        ("-200.00", "0.00", "0.00", "sl 1980.00"),
    ])
    s = realised_split(parse_report(path))
    assert s.boundary_closed_trades == 1
    assert s.strategy_closed_trades == 2
    assert abs(s.carried_net - 2185.65) < 1e-9
    assert abs(s.realised_net - (-700.0)) < 1e-9, \
        "realised net must exclude the boundary carry, got %r" % (s.realised_net,)


def test_reported_net_is_exactly_realised_plus_carried(tmp_path):
    """The headline the old runner printed is realised + carried; the split must reconcile."""
    path = _write(tmp_path, "Apex_GoldTrend_2024.htm", [
        ("2185.65", "0.00", "0.00", BOUNDARY_COMMENT),
        ("-500.00", "0.00", "0.00", "sl 1990.00"),
        ("-200.00", "0.00", "0.00", "sl 1980.00"),
    ])
    s = realised_split(parse_report(path))
    assert abs(s.reported_net - (s.realised_net + s.carried_net)) < 1e-9
    assert abs(s.reported_net - 1485.65) < 1e-9


def test_declared_strategy_and_carried_counts_are_all_reported(tmp_path):
    """Declared vs strategy-closed vs boundary-closed are three distinct, printed counts."""
    path = _write(tmp_path, "Apex_SessionBreak_2020.htm", [
        ("876.53", "0.00", "0.00", BOUNDARY_COMMENT),
        ("-16.16", "0.00", "0.00", "sl 1.10"),
    ])
    s = realised_split(parse_report(path))
    assert s.declared_trades == 2
    assert s.strategy_closed_trades == 1
    assert s.boundary_closed_trades == 1


# --------------------------------------------------------------- 3. the ratio

def test_carried_to_reported_ratio_is_the_magnitude_multiple(tmp_path):
    """Carried +100 on a reported net of +20 is 5.0x: the ratio exposes the magnification."""
    path = _write(tmp_path, "Apex_GoldTrend_2024.htm", [
        ("100.00", "0.00", "0.00", BOUNDARY_COMMENT),
        ("-80.00", "0.00", "0.00", "sl 1990.00"),
    ])
    s = realised_split(parse_report(path))
    assert abs(s.reported_net - 20.0) < 1e-9
    assert abs(s.carried_net - 100.0) < 1e-9
    assert s.carried_to_reported_ratio is not None
    assert abs(s.carried_to_reported_ratio - 5.0) < 1e-9


def test_ratio_is_none_never_zero_when_the_reported_net_is_zero(tmp_path):
    """A zero reported net makes the ratio undefined: None, never 0.0.

    Here the carried +100 is exactly cancelled by a realised -100, so the headline is flat while
    the carry is not: the ratio cannot be computed and must be None, never a 0.0 that reads as
    "nothing carried".
    """
    path = _write(tmp_path, "Apex_VolExpansion_2021.htm", [
        ("100.00", "0.00", "0.00", BOUNDARY_COMMENT),
        ("-100.00", "0.00", "0.00", "sl 1.0"),
    ])
    s = realised_split(parse_report(path))
    assert abs(s.reported_net) < 1e-12
    assert abs(s.carried_net - 100.0) < 1e-12
    assert s.carried_to_reported_ratio is None, \
        "an undefined ratio must be None, got %r" % (s.carried_to_reported_ratio,)


# --------------------------------------------------------------- 4. the flag

def test_a_report_whose_top_winner_is_carried_is_flagged(tmp_path):
    """The carried winner is the whole headline: this report must be FLAGGED, with a reason."""
    path = _write(tmp_path, "Apex_GoldTrend_2024.htm", [
        ("2185.65", "0.00", "0.00", BOUNDARY_COMMENT),
        ("-500.00", "0.00", "0.00", "sl 1990.00"),
    ])
    s = realised_split(parse_report(path))
    assert s.top_winner_is_carried is True
    assert s.flagged is True
    assert s.flag_reason, "a flagged report must name why"


def test_a_report_whose_top_winner_is_realised_is_not_flagged(tmp_path):
    """FadeExtreme's winners exit on take-profit; its top winner is realised, so no flag."""
    path = _write(tmp_path, "Apex_FadeExtreme_2024.htm", [
        ("100.00", "0.00", "0.00", "tp 1.07581"),
        ("-40.00", "0.00", "0.00", "sl 1.09000"),
    ])
    s = realised_split(parse_report(path))
    assert s.top_winner_is_carried is False
    assert s.flagged is False


def test_no_winner_leaves_the_flag_input_undefined_not_false(tmp_path):
    """A report with no winner has no top winner: the property is None, never a silent False."""
    path = _write(tmp_path, "Apex_AllLosers_2024.htm", [
        ("-40.00", "0.00", "0.00", "sl 1.09000"),
        ("-10.00", "0.00", "0.00", "sl 1.10000"),
    ])
    s = realised_split(parse_report(path))
    assert s.top_winner_is_carried is None
    assert s.flagged is False


# --------------------------------------------------------------- 5. None means not measured

def test_unreadable_deals_yield_none_nets_never_zero(tmp_path):
    """A report that declares trades whose deals cannot be read is NOT MEASURED, not 0.0."""
    path = _write(tmp_path, "Apex_GoldTrend_2024.htm", [], declared=5, with_deals=False)
    s = realised_split(parse_report(path))
    assert s.declared_trades == 5
    assert s.reported_net is None
    assert s.carried_net is None
    assert s.realised_net is None
    assert s.carried_to_reported_ratio is None
    assert s.flagged is False, "an unmeasurable report cannot be flagged as carried"


def test_a_genuinely_empty_report_is_zero_not_none(tmp_path):
    """Zero declared trades is a measured zero: the nets are 0.0, and the ratio is None."""
    path = _write(tmp_path, "Apex_Empty_2024.htm", [], declared=0)
    s = realised_split(parse_report(path))
    assert s.reported_net == 0.0
    assert s.carried_net == 0.0
    assert s.realised_net == 0.0
    assert s.carried_to_reported_ratio is None


# --------------------------------------------------------------- 6. render + cli

def test_render_prints_all_seven_fields_for_every_report(tmp_path):
    """The printed report is the deliverable: every report shows all seven fields."""
    carried = _write(tmp_path, "Apex_GoldTrend_2024.htm", [
        ("2185.65", "0.00", "0.00", BOUNDARY_COMMENT),
        ("-500.00", "0.00", "0.00", "sl 1990.00"),
    ])
    clean = _write(tmp_path, "Apex_FadeExtreme_2024.htm", [
        ("100.00", "0.00", "0.00", "tp 1.07581"),
        ("-40.00", "0.00", "0.00", "sl 1.09000"),
    ])
    text = render([parse_report(carried), parse_report(clean)])
    for label in ("DECLARED", "STRATEGY", "CARRIED", "REPORTED", "REALISED", "RATIO"):
        assert label in text, "the report must print a %s column" % label
    header = next(ln for ln in text.splitlines() if "REALISED$" in ln)
    assert "FLAG" in header, "the column header must carry the FLAG column"
    lines = [ln for ln in text.splitlines() if "Apex_GoldTrend" in ln]
    assert len(lines) == 1, "every report gets exactly one row"
    assert "FLAG" in lines[0], "the carried-winner report must be FLAGGED in its row"
    fade_rows = [ln for ln in text.splitlines() if "Apex_FadeExtreme" in ln]
    assert len(fade_rows) == 1
    assert "FLAG" not in fade_rows[0]


def test_main_refuses_a_clean_exit_when_a_report_is_flagged(tmp_path):
    """A report that hides carried profit must not exit 0: the tool refuses to look clean."""
    carried = _write(tmp_path, "Apex_GoldTrend_2024.htm", [
        ("2185.65", "0.00", "0.00", BOUNDARY_COMMENT),
        ("-500.00", "0.00", "0.00", "sl 1990.00"),
    ])
    clean = _write(tmp_path, "Apex_FadeExtreme_2024.htm", [
        ("100.00", "0.00", "0.00", "tp 1.07581"),
    ])
    assert main([clean]) == 0
    assert main([carried]) != 0


# --------------------------------------------------------------- 7. the real corpus

@pytest.mark.integration
def test_the_archived_fleet_split_matches_the_measured_numbers():
    """The measured fleet (frozen 49-report basis): +16 405.81 carried on -19 684.62 realised, a
    5.0x carried/reported multiple, 28 of 34 winning cells flagged.

    The corpus under ``docs/multi_year*/`` is LIVE — a fix run adds a report while this wave is in
    flight — so the assertions pin the DEFECT (exact reconciliation, direction, magnitude, flag
    count), not a mutable cent total.
    """
    paths = sorted(glob.glob(os.path.join(DOCS, "multi_year*", "*.htm")))
    if not paths:
        pytest.skip("no archived per-year reports under docs/multi_year*/")
    splits = [realised_split(parse_report(p)) for p in paths]

    # 1. Every measurable report reconciles exactly: reported == realised + carried.
    for s in splits:
        if s.measurable:
            assert abs(s.reported_net - (s.realised_net + s.carried_net)) < 1e-6, s.path

    carried = sum(s.carried_net or 0.0 for s in splits)
    realised = sum(s.realised_net or 0.0 for s in splits)
    reported = sum(s.reported_net or 0.0 for s in splits)

    # 2. The fleet's profit is carried on top of a realised loss, not edge.
    assert carried > 10000.0, "carried net measured %r" % (carried,)
    assert realised < -10000.0, "realised net measured %r" % (realised,)
    assert reported < 0.0, "reported net measured %r" % (reported,)
    # 3. The carry dwarfs the headline: the multiple this report exists to expose.
    assert abs(carried) / abs(reported) > 1.0, \
        "carried %r must exceed the reported headline %r" % (carried, reported)

    # 4. 28 of the 34 winning cells earn their whole profit from a boundary close.
    flagged = [s for s in splits if s.flagged]
    assert len(flagged) >= 28, "28 flagged cells were measured; got %d" % (len(flagged),)
    assert all(s.top_winner_is_carried is True for s in flagged)
    # 5. Not one flagged cell survives as a realised profit.
    assert all((s.realised_net or 0.0) <= 0.0 for s in flagged), \
        "a flagged cell's realised book is a loss or flat"
