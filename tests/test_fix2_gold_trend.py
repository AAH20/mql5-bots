"""G2 (WAVE_FIX2) — Apex_GoldTrend: the mirrored take-profit, test-first.

THE DEFECT THIS PINS
--------------------
Both entry branches passed ``takePrice = 0.0``, so the ONLY price-based exit the EA owned was the
stop. Measured on the archived REALISED book (DEV 2020-2022): **87 trades, ZERO winners, every
closing comment ``sl``**. A realised win was structurally impossible, which is why no entry re-spec
could rescue the bot.

WHAT THIS FILE PINS

  1. THE MIRROR — the take-profit is the stop's own distance on the opposite side of the same
     reference close: reward:risk 1.0 BY CONSTRUCTION, on the profit side, reachable, with no new
     input and no parameter to tune. Read out of the SHIPPED SOURCE, not asserted in prose.
  2. F4 IS INTACT — the maximum-holding boundary-exit, its closed-bar age measurement and its
     ``OnTick`` ordering are all still present; the fix did not revert them.
  3. THE BOOK ARITHMETIC — the realised book excludes the tester's boundary carry, the exit reasons
     are read off the closing comment, a single-class book reports ``None`` (NOT MEASURED, never
     0.0), and a missing year is SKIPPED rather than invented as zero.
  4. THE RECORD — ``fixed`` requires a take-profit WIN **and** a beat over the UNMODIFIED bot's
     result on the same window, recorded through ``ReSpec.record_baseline_test``. A gate pass with
     no baseline is ``passes-gate-unverified``; a no-op is never a fix.
  5. THE MEASURED RESULT — on the real tester reports: the archived DEV book is single-class, the
     fixed book's wins ALL come from the take-profit, and the fixed book beats the unmodified bot on
     the TEST window. The integration tests skip cleanly when the corpus is absent.

The synthetic tests need no MT5 data and no tester report.

Run: /usr/bin/python3 -m pytest tests/test_fix2_gold_trend.py -q
"""
from __future__ import annotations

import datetime
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in (ROOT, os.path.join(ROOT, "src")):
    if p not in sys.path:
        sys.path.insert(0, p)

from harness.fix_contract import ReSpec  # noqa: E402
from mql5bots.respec import g2_gold_trend as g2  # noqa: E402


# --------------------------------------------------------------------------- synthetic report

def _report_html(deals):
    cells = "".join(
        "<tr align=right>" + "".join("<td>%s</td>" % c for c in row) + "</tr>" for row in deals)
    return ("<html><body><table><tr><td>Symbol:</td><td>XAUUSD</td></tr></table>"
            "<table><tr><td colspan=13>Deals</td></tr>" + cells + "</table></body></html>")


def _deal(t, deal, typ, direction, vol, price, profit, comment, comm="0.00", swap="0.00"):
    return [t, str(deal), "XAUUSD", typ, direction, vol, price, str(deal), comm, swap,
            profit, "10000.00", comment]


def _write_report(base, year, deals):
    os.makedirs(base, exist_ok=True)
    p = os.path.join(base, "Apex_GoldTrend_%d.htm" % year)
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(_report_html(deals))
    return p


def _sample_deals():
    """A 2020 report: two take-profit exits (one after a gap still lost), a stop, and a carry."""
    return [
        _deal("2020.03.02 04:00:00", 1, "buy", "in", "0.10", "1600.00", "0.00", "Apex_GoldTrend"),
        _deal("2020.03.02 04:30:00", 2, "sell", "out", "0.10", "1630.00", "300.00", "tp 1630.00"),
        _deal("2020.03.05 04:00:00", 3, "sell", "in", "0.10", "1650.00", "0.00", "Apex_GoldTrend"),
        _deal("2020.03.05 05:00:00", 4, "buy", "out", "0.10", "1642.00", "-80.00", "sl 1642.00"),
        _deal("2020.03.09 04:00:00", 5, "buy", "in", "0.10", "1680.00", "0.00", "Apex_GoldTrend"),
        _deal("2020.03.09 06:00:00", 6, "sell", "out", "0.10", "1712.00", "320.00", "tp 1712.00",
              swap="-4.00"),
        _deal("2020.03.12 04:00:00", 7, "buy", "in", "0.10", "1700.00", "0.00", "Apex_GoldTrend"),
        _deal("2020.03.12 05:00:00", 8, "sell", "out", "0.10", "1694.00", "-60.00", "maxhold"),
        _deal("2020.03.20 04:00:00", 9, "buy", "in", "0.10", "1750.00", "0.00", "Apex_GoldTrend"),
        _deal("2020.03.31 23:59:00", 10, "sell", "out", "0.10", "1800.00", "500.00", "end of test"),
    ]


def _sample_book(tmp_path, year=2020, deals=None):
    _write_report(str(tmp_path / "grid"), year, deals or _sample_deals())
    return g2.read_grid("grid", (year,), docs_root=str(tmp_path))


# =========================================================================== (1) the mirror

def test_the_shipped_ea_mirrors_the_stop_on_both_branches():
    t = g2.ea_mirror_terms()
    assert t["buy_sl"] and t["buy_tp"], "the long branch must declare both levels"
    assert t["sell_sl"] and t["sell_tp"], "the short branch must declare both levels"
    assert t["buy_sl"].replace(" ", "") == "close-stopDistance"
    assert t["buy_tp"].replace(" ", "") == "close+stopDistance"
    assert t["sell_sl"].replace(" ", "") == "close+stopDistance"
    assert t["sell_tp"].replace(" ", "") == "close-stopDistance"


def test_the_mirrored_take_profit_is_one_to_one_by_construction():
    for side in ("buy", "sell"):
        sl, tp = g2.mirror_levels(2000.0, 30.0, side)
        assert g2.reward_to_risk(sl, tp, 2000.0) == pytest.approx(1.0)
        assert abs(tp - 2000.0) == pytest.approx(abs(2000.0 - sl))


def test_the_take_profit_sits_on_the_profit_side_and_is_reachable():
    sl, tp = g2.mirror_levels(100.0, 5.0, "buy")
    assert (sl, tp) == (95.0, 105.0)
    assert g2.reachable(sl, tp, "buy", 100.0) is True
    sl, tp = g2.mirror_levels(100.0, 5.0, "sell")
    assert (sl, tp) == (105.0, 95.0)
    assert g2.reachable(sl, tp, "sell", 100.0) is True


def test_reachable_rejects_a_level_on_the_wrong_side_of_the_entry():
    """A take BELOW a long is not \"tight\", it is unreachable."""
    assert g2.reachable(105.0, 95.0, "buy", 100.0) is False
    assert g2.reachable(95.0, 105.0, "sell", 100.0) is False
    assert g2.reachable(0.0, 105.0, "buy", 100.0) is False, "a zero stop is not an entry"


def test_mirror_levels_refuses_a_non_positive_stop_distance():
    with pytest.raises(ValueError):
        g2.mirror_levels(100.0, 0.0, "buy")
    with pytest.raises(ValueError):
        g2.mirror_levels(100.0, -1.0, "sell")
    with pytest.raises(ValueError):
        g2.mirror_levels(100.0, 5.0, "sideways")


def test_the_ea_introduces_no_new_take_profit_parameter_to_tune():
    """The whole point: 1:1 by construction, at the stop's own declared multiple."""
    with open(g2.EA_PATH, "r", encoding="utf-8") as fh:
        src = fh.read()
    assert not __import__("re").search(r"input\s+\w+\s+InpTakeProfit\w*\s*=", src), \
        "a take-profit INPUT would be a tuned parameter; the fix must need none"
    assert "InpAtrMult" in src, "the take distance reuses the stop's own ATR multiple"


def test_the_take_profit_is_passed_through_send_entry_as_the_real_level():
    with open(g2.EA_PATH, "r", encoding="utf-8") as fh:
        src = fh.read()
    assert "SendEntry(ORDER_TYPE_BUY, lots, px, sl, tp)" in src
    assert "SendEntry(ORDER_TYPE_SELL, lots, px, sl, tp)" in src
    send = src[src.index("bool SendEntry("):]
    assert "req.tp           = takePrice;" in send or "req.tp = takePrice" in send, \
        "the wrapper must actually set the order's take-profit"


# =========================================================================== (2) F4 is intact

def test_the_f4_boundary_exit_is_intact():
    with open(g2.EA_PATH, "r", encoding="utf-8") as fh:
        src = fh.read()
    assert "input int    InpMaxHoldingBars  = 24;" in src
    assert "void FlattenAll(const string reason)" in src
    assert "iBarShift(InpSymbol, InpTimeframe, opened, false)" in src, \
        "the age is measured in CLOSED BARS, never wall-clock seconds"
    assert "held >= InpMaxHoldingBars" in src
    tick = src[src.index("void OnTick()"):]
    assert "FlattenAll(" in tick
    assert tick.index("FlattenAll(") < tick.index("SendEntry("), \
        "the exit must run before the entry path: a tripped limit blocks entries, never exits"


def test_send_entry_still_mandates_a_non_zero_stop():
    with open(g2.EA_PATH, "r", encoding="utf-8") as fh:
        src = fh.read()
    send = src[src.index("bool SendEntry("):src.index("bool AnyOwnPositionOverdue(")]
    assert "stopPrice <= 0.0" in send
    assert "req.sl" in send


# =========================================================================== (3) book arithmetic

def test_reason_of_reads_the_exit_from_the_closing_comment():
    assert g2.reason_of("sl 2054.20") == "sl"
    assert g2.reason_of("tp 2054.20") == "tp"
    assert g2.reason_of("maxhold") == "maxhold"
    assert g2.reason_of("end of test") == "end of test"
    assert g2.reason_of("") == "?"


def test_the_realised_book_excludes_the_boundary_carry(tmp_path):
    book = _sample_book(tmp_path)
    s = g2.year_stats(book)
    assert s["declared"] == 5, "the report holds 5 deals"
    assert s["realised"] == 4
    assert s["carried"] == 1
    assert s["carried_net"] == pytest.approx(500.00), \
        "an 'end of test' deal is CARRIED: it is reported, never counted as realised"
    # realised = 300 + (-80) + (320 - 4) + (-60)
    assert s["realised_net"] == pytest.approx(300.0 - 80.0 + 320.0 - 4.0 - 60.0)


def test_take_profit_exits_and_take_profit_wins_are_counted_separately(tmp_path):
    """A take-profit exit can still LOSE when a gap fills beyond the mirrored level."""
    book = _sample_book(tmp_path)
    s = g2.year_stats(book)
    assert s["take_profit_exits"] == 2
    assert s["take_profit_wins"] == 2
    assert s["realised_winners"] == 2
    assert s["by_reason"] == {"tp": 2, "sl": 1, "maxhold": 1}


def test_a_gap_that_fills_beyond_the_take_profit_is_not_counted_a_win(tmp_path):
    deals = [
        _deal("2020.03.02 04:00:00", 1, "buy", "in", "0.10", "1600.00", "0.00", "Apex_GoldTrend"),
        _deal("2020.03.02 04:30:00", 2, "sell", "out", "0.10", "1620.00", "-20.00", "tp 1610.00"),
    ]
    s = g2.year_stats(_sample_book(tmp_path, deals=deals))
    assert s["take_profit_exits"] == 1
    assert s["take_profit_wins"] == 0, "reached the tp level but booked a loss"
    assert s["realised_winners"] == 0


def test_a_single_class_book_reports_concentration_not_measured(tmp_path):
    deals = [
        _deal("2020.03.02 04:00:00", 1, "buy", "in", "0.10", "1600.00", "0.00", "Apex_GoldTrend"),
        _deal("2020.03.02 04:30:00", 2, "sell", "out", "0.10", "1590.00", "-100.00", "sl 1590.00"),
    ]
    s = g2.book_stats(_sample_book(tmp_path, deals=deals))
    assert s["realised_winners"] == 0
    assert s["concentration"] is None, "NOT MEASURED, never 0.0 and never a fake 1.0"


def test_concentration_is_the_largest_winners_share_of_gross_profit(tmp_path):
    s = g2.book_stats(_sample_book(tmp_path))
    # winners: 300 and 316 -> largest is 316 of 616
    assert s["concentration"] == pytest.approx(316.0 / 616.0)


def test_positive_years_are_counted_on_the_realised_net(tmp_path):
    _write_report(str(tmp_path / "grid"), 2020, _sample_deals())
    _write_report(str(tmp_path / "grid"), 2021, [
        _deal("2021.03.02 04:00:00", 1, "buy", "in", "0.10", "1700.00", "0.00", "Apex_GoldTrend"),
        _deal("2021.03.02 04:30:00", 2, "sell", "out", "0.10", "1690.00", "-100.00", "sl 1690.00"),
    ])
    s = g2.book_stats(g2.read_grid("grid", (2020, 2021), docs_root=str(tmp_path)))
    assert s["n_years"] == 2
    assert s["positive_years"] == 1
    assert s["per_year"][2020]["profitable"] is True
    assert s["per_year"][2021]["profitable"] is False


def test_a_missing_year_is_skipped_never_invented_as_zero(tmp_path):
    """A NO REPORT year is NOT a measurement: it must not appear as a 0.00 year."""
    _write_report(str(tmp_path / "grid"), 2020, _sample_deals())
    book = g2.read_grid("grid", (2020, 2021, 2022), docs_root=str(tmp_path))
    s = g2.book_stats(book)
    assert s["years"] == [2020]
    assert s["n_years"] == 1
    assert 2021 not in s["per_year"] and 2022 not in s["per_year"]


def test_the_year_requirement_scales_with_the_window():
    assert g2._needed(6) == 4, "the fleet rule is 4 of 6"
    assert g2._needed(2) == 2 and g2._needed(3) == 2 and g2._needed(4) == 3


def test_substantive_verdict_reads_profitability_not_the_gate():
    base = {"realised_net": -1000.0}
    assert g2.substantive_verdict({"realised_net": 100.0, "positive_years": 2}, base, 2) == "profitable"
    assert g2.substantive_verdict({"realised_net": -100.0, "positive_years": 1}, base, 2) == \
        "improved-not-passing"
    assert g2.substantive_verdict({"realised_net": -2000.0, "positive_years": 0}, base, 2) == \
        "still-losing"


# =========================================================================== (4) the record

def _respec(fixed_net, gate, baseline_net=None):
    r = ReSpec(bot_id="Apex_GoldTrend", dev=g2.DEV, test=g2.TEST)
    r.pre_register("mirror the stop", dict(g2.FROZEN_PARAMS),
                   attribution={"separation": {"realised_winners": 0.0}})
    r.record_test(total_return=fixed_net, gate_passed=gate)
    if baseline_net is not None:
        r.record_baseline_test(total_return=baseline_net, gate_passed=False)
    return r


def test_beating_the_unmodified_bot_with_the_baseline_recorded_is_a_fix():
    assert _respec(-129.59, True, -1002.33).verdict() == "fixed"


def test_a_gate_pass_with_no_baseline_is_never_a_fix():
    assert _respec(-129.59, True).verdict() == "passes-gate-unverified"


def test_a_no_op_is_never_a_fix():
    """A re-spec that only matches the bot it replaced has not fixed anything."""
    assert _respec(-1002.33, True, -1002.33).verdict() != "fixed"
    assert _respec(-2000.00, True, -1002.33).verdict() != "fixed"


def test_a_frozen_rule_is_required_before_any_test_result():
    r = ReSpec(bot_id="Apex_GoldTrend", dev=g2.DEV, test=g2.TEST)
    assert r.verdict() == "not-measured"


# =========================================================================== integration (opt-in by data)

def _corpus_present():
    return (os.path.isfile(os.path.join(g2.grid_dir(g2.GRID_FIXED), "Apex_GoldTrend_2023.htm"))
            and os.path.isfile(os.path.join(g2.grid_dir(g2.GRID_ARCHIVE), "Apex_GoldTrend_2022.htm")))


integration = pytest.mark.skipif(not _corpus_present(),
                                reason="tester reports / archived reports absent")


@integration
def test_the_archived_dev_realised_book_is_single_class():
    """The measured defect: 87 realised trades on DEV, ZERO winners, every close a stop."""
    s = g2.measure()["baseline_dev"]
    assert s["realised"] == 87
    assert s["realised_winners"] == 0
    assert s["by_reason"] == {"sl": 87}, "a stop was the only exit this EA owned"
    assert s["realised_net"] == pytest.approx(-2712.85, abs=0.01)


@integration
def test_the_archived_book_reports_a_profit_that_is_entirely_boundary_carry():
    """The programme's signature artifact: reported profit on a realised loss."""
    s = g2.measure()["baseline_all"]
    assert s["realised_winners"] == 0
    assert s["realised_net"] == pytest.approx(-3715.18, abs=0.01)
    assert s["carried_net"] > 4000.0, "the reported profit is boundary carry"
    assert s["reported_net"] > 0.0 > s["realised_net"]


@integration
def test_the_fixed_book_produces_realised_wins_and_every_one_is_a_take_profit():
    m = g2.measure()
    for window in ("fixed_dev", "fixed_test"):
        s = m[window]
        assert s["realised_winners"] > 0, "the defect is gone: a realised win now happens"
        assert s["take_profit_exits"] > 0, "the take-profit must actually FIRE"
        assert s["winners_by_reason"] == {"tp": s["realised_winners"]}, \
            "every realised win in the fixed book is a take-profit exit"
        assert s["winners_by_reason"].get("sl", 0) == 0, "a stop can never win"


@integration
def test_the_fixed_book_beats_the_unmodified_bot_on_the_test_window():
    m = g2.measure()
    assert m["fixed_test"]["realised_net"] > m["baseline_test"]["realised_net"]
    assert m["fixed_test"]["realised_winners"] > m["baseline_test"]["realised_winners"] == 0
    assert m["baseline_test"]["realised_net"] == pytest.approx(-1002.33, abs=0.01)


@integration
def test_the_verdict_is_fixed_and_the_bot_is_still_not_profitable():
    """Pinned so a later edit cannot quietly flip either half of the result."""
    out = g2.evaluate()
    assert out["verdict"] == "fixed", "the contract verdict: improvement gate passed + beat baseline"
    assert out["gate_passed"] is True
    assert out["improvement_usd"] == pytest.approx(872.74, abs=0.01)
    assert out["substantive_verdict"] == "improved-not-passing"
    assert out["measurements"]["fixed_test"]["realised_net"] < 0.0, \
        "the TEST realised book is STILL negative: `fixed` is not a profitability claim"


@integration
def test_the_f4_only_2024_cell_improves_under_the_take_profit():
    """The one same-year, same-fix-state comparison the archive holds."""
    m = g2.measure()
    f4, fx = m["f4_2024"], m["fixed_test"]["per_year"][2024]
    assert f4["take_profit_exits"] == 0 and f4["winners_by_reason"] == {"maxhold": 17}
    assert fx["take_profit_exits"] > 0 and fx["winners_by_reason"] == {"tp": fx["realised_winners"]}
    assert fx["realised_net"] > f4["realised_net"]
    assert f4["realised_net"] == pytest.approx(-140.79, abs=0.01)


@integration
def test_the_record_file_is_written_and_derives_the_same_verdict():
    path = os.path.join(ROOT, "out", "wave_fix2", "G2.json")
    assert os.path.isfile(path), "the unit record is MANDATORY"
    with open(path, "r", encoding="utf-8") as fh:
        rec = json.load(fh)
    assert rec["unit"] == "G2" and rec["bot_id"] == "Apex_GoldTrend"
    assert rec["verdict"] == "fixed"
    assert rec["substantive_verdict"] == "improved-not-passing"
    assert rec["fix_verification"]["take_profit_fires"] is True
    assert rec["fix_verification"]["every_realised_win_is_a_take_profit_exit"] is True
    assert rec["mql5_compile"]["log_line"].startswith("Result: 0 errors")
