"""A tester report's HEADER symbol is not evidence of what was traded.

Measured defect (WAVE_PAIRS, 2026-10-20): `Apex_GoldTrend` carries
`input string InpSymbol = "XAUUSD"` at mql5/Apex_GoldTrend.mq5:99, so running it on a
GBPUSD chart produced a report headed `Symbol: GBPUSD` whose DEAL table names XAUUSD.
Both the GBPUSD and the USDJPY runs returned the SAME +230.01 over 112 trades -- one
gold measurement counted as two FX instruments. Summing that grid reports a false
positive on two pairs that were never traded.

The rule this pins: a report may only be recorded for the instrument its DEALS name.
A mismatch is NOT MEASURED for that instrument, never a result and never a zero.
"""
import os
import sys

import pytest

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (_REPO, os.path.join(_REPO, "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import run_pairs  # noqa: E402

REPORTS = os.path.join(_REPO, "out", "wave_pairs", "reports")
GOLD_GBP = os.path.join(REPORTS, "Apex_GoldTrend_GBPUSD_2024.htm")
GOLD_JPY = os.path.join(REPORTS, "Apex_GoldTrend_USDJPY_2024.htm")
HONEST = os.path.join(REPORTS, "Apex_FadeExtreme_GBPUSD_2024.htm")


def _have(*paths):
    return all(os.path.exists(p) for p in paths)


def test_a_report_whose_deals_name_another_symbol_is_refused():
    """The measured defect: header GBPUSD, deals XAUUSD. Must not be recorded as GBPUSD."""
    if not _have(GOLD_GBP):
        pytest.skip("the measured GoldTrend report is not on this host")
    rec = run_pairs.parse_report_checked(GOLD_GBP, expect_symbol="GBPUSD")
    assert rec["symbol_check"] == "SYMBOL_MISMATCH", rec
    assert rec["net_profit"] is None, "a mismatched report must not carry a number"
    assert rec["deal_symbols"] == ["XAUUSD"], rec["deal_symbols"]


def test_the_mismatch_is_refused_on_the_second_instrument_too():
    """USDJPY header, XAUUSD deals -- the same one measurement under a second label."""
    if not _have(GOLD_JPY):
        pytest.skip("the measured GoldTrend report is not on this host")
    rec = run_pairs.parse_report_checked(GOLD_JPY, expect_symbol="USDJPY")
    assert rec["symbol_check"] == "SYMBOL_MISMATCH", rec
    assert rec["net_profit"] is None


def test_the_two_goldtrend_runs_are_not_two_measurements():
    """If both were accepted they would report identical nets under two symbols --
    the arithmetic that manufactures a false positive."""
    if not _have(GOLD_GBP, GOLD_JPY):
        pytest.skip("the measured GoldTrend reports are not on this host")
    a = run_pairs.parse_report_checked(GOLD_GBP, expect_symbol="GBPUSD")
    b = run_pairs.parse_report_checked(GOLD_JPY, expect_symbol="USDJPY")
    assert a["net_profit"] is None and b["net_profit"] is None


def test_an_honest_report_still_passes_through_intact():
    """The guard must not refuse a report that DID trade the chart symbol."""
    if not _have(HONEST):
        pytest.skip("the measured FadeExtreme report is not on this host")
    rec = run_pairs.parse_report_checked(HONEST, expect_symbol="GBPUSD")
    assert rec["symbol_check"] == "OK", rec
    assert rec["net_profit"] is not None
    assert rec["deal_symbols"] == ["GBPUSD"], rec["deal_symbols"]


def test_the_checked_parser_agrees_with_the_unchecked_one_when_symbols_match():
    """Value-neutrality: the guard must not alter an accepted report's numbers."""
    if not _have(HONEST):
        pytest.skip("the measured FadeExtreme report is not on this host")
    plain = run_pairs.parse_report(HONEST)
    checked = run_pairs.parse_report_checked(HONEST, expect_symbol="GBPUSD")
    assert checked["net_profit"] == plain["net_profit"]
    assert checked["trades"] == plain["trades"]
    assert checked["maxdd_balance_absolute"] == plain["maxdd_balance_absolute"]


# ---------------------------------------------------------------------------------------------
# The guard must be WIRED, not merely available. Measured defect: `parse_report_checked` was
# written, tested against the real fixtures, demonstrated refusing the GoldTrend reports -- and
# the aggregation still called the unchecked `parse_report` at every call site. A guard that no
# path invokes is decoration, and it is the exact failure this session was about.

def _record(bot, symbol, year, report):
    return {"bot": bot, "symbol": symbol, "year": year, "status": "REPORT",
            "report": report, "net_profit": 999.0, "trades": 112}


def test_checked_refresh_refuses_a_mismatched_report():
    if not _have(GOLD_GBP):
        pytest.skip("the measured GoldTrend report is not on this host")
    rec = _record("Apex_GoldTrend", "GBPUSD", 2024,
                  "out/wave_pairs/reports/Apex_GoldTrend_GBPUSD_2024.htm")
    out = run_pairs._checked_refresh(rec, GOLD_GBP)
    assert out["status"] == "NOT_MEASURED_SYMBOL_MISMATCH", out["status"]
    assert out["net_profit"] is None, "a mismatched report must not leave a number in the book"
    assert out["deal_symbols"] == ["XAUUSD"], out["deal_symbols"]


def test_checked_refresh_keeps_an_honest_report():
    if not _have(HONEST):
        pytest.skip("the measured FadeExtreme report is not on this host")
    rec = _record("Apex_FadeExtreme", "GBPUSD", 2024,
                  "out/wave_pairs/reports/Apex_FadeExtreme_GBPUSD_2024.htm")
    out = run_pairs._checked_refresh(rec, HONEST)
    assert out["status"] == "REPORT", out["status"]
    assert out["net_profit"] == 373.97, out["net_profit"]
    assert out["trades"] == 356, out["trades"]


def test_checked_refresh_refuses_a_report_with_no_deals():
    """A report carrying zero deal rows is a measurement of nothing, not a zero."""
    if not _have(os.path.join(REPORTS, "Apex_QuoteLadder_GBPUSD_2024.htm")):
        pytest.skip("the zero-deal report is not on this host")
    p = os.path.join(REPORTS, "Apex_QuoteLadder_GBPUSD_2024.htm")
    rec = _record("Apex_QuoteLadder", "GBPUSD", 2024, "out/wave_pairs/reports/Apex_QuoteLadder_GBPUSD_2024.htm")
    out = run_pairs._checked_refresh(rec, p)
    assert out["status"] == "NOT_MEASURED_NO_DEAL_EVIDENCE", out["status"]
    assert out["net_profit"] is None


def test_no_aggregation_call_site_uses_the_unchecked_parser():
    """Static: `parse_report(` must not appear in the aggregation path. `parse_report_checked`
    and `_checked_refresh` are the only parsers a scored record may pass through."""
    with open(os.path.join(_REPO, "tools", "run_pairs.py")) as _fh:
        src = _fh.read()
    body = src.split("def aggregate(")[1] if "def aggregate(" in src else ""
    body = body.split("def ", 1)[0]
    offenders = [ln.strip() for ln in body.splitlines()
                 if "parse_report(" in ln and "checked" not in ln and "def " not in ln]
    assert not offenders, "aggregation parses without the symbol guard: %s" % offenders
