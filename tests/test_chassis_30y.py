"""
System A / WAVE_VERIFY30 unit Z2 — THE LONG-HORIZON VERDICT, CARRIED INSIDE THE PRODUCT.

WHY THIS SUITE EXISTS
---------------------
The 14 bots were re-measured over the longest horizon the evidence supports: the 6 FX bots on the
full span the MT5 tester actually serves (EURUSD/GBPJPY 1999-2026 = 28 measured years; XAUUSD
2004-2026 = 23, its 1999-2003 MISSING), and the 8 DCC phase signals over a 30.69-year common window
(1996-02-02 -> 2026-10-12). Before this wave the chassis and the console had NO horizon concept at
all — they carried only the 6-year verdict and knew nothing about the 28/30-year evidence. A product
that certifies a book it cannot see is the defect this suite closes.

WHAT IT ASSERTS
---------------
The chassis and the console expose the 14 withheld WITH their long-horizon reasons, and they carry
three semantics that must survive any reader:

  * ``None`` is NOT MEASURED, never ``0``. ``Apex_QuoteLadder`` opened ZERO trades in all 28
    measured years, so its net is ``None`` — an empty book, not a flat year. A renderer that prints
    ``0.00`` for it is the DEFECT this suite catches.
  * A MISSING year is not a loss. ``Apex_GoldTrend`` has no XAUUSD data before 2004, so its
    denominator is 23 — never 28.
  * The DCC run is PRICE-ONLY. Its record says ``labelling.variant = "PRICE-ONLY"``; anything that
    reports it must carry that label.

No number here is a performance claim: all 14 stay withheld. This is a reporting surface — nothing
in it re-tunes a bot.

Run: /usr/bin/python3 -m pytest tests/test_chassis_30y.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(_HERE)
for _p in (ROOT, os.path.join(ROOT, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from harness import claim_audit as ca                       # noqa: E402
from mql5bots.system import chassis as CH                   # noqa: E402
from mql5bots.system import console as C                    # noqa: E402

CHASSIS_SRC = os.path.join(ROOT, "src", "mql5bots", "system", "chassis.py")
CONSOLE_SRC = os.path.join(ROOT, "src", "mql5bots", "system", "console.py")

NOT_MEASURED = "NOT MEASURED"

# The 6 FX strategy bots, in the order the long-horizon record lists them.
FX_BOTS = ("Apex_FadeExtreme", "Apex_GoldTrend", "Apex_VolExpansion",
           "Apex_SessionBreak", "Apex_ExecutionAC", "Apex_QuoteLadder")


def _read(path: str) -> str:
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def _attr(mod, name):
    """Fetch a public symbol, or FAIL as an ASSERTION (never a bare import error).

    The stubs the wave adds live on modules that already import cleanly, so a missing symbol must
    surface as the assertion below — the RED is an assertion failure, not a ModuleNotFoundError.
    """
    obj = getattr(mod, name, None)
    assert obj is not None, (
        "%s must expose %r: the long-horizon evidence has to live INSIDE the product, "
        "not only in a doc" % (mod.__name__, name))
    return obj


def _record(bot: str):
    records = _attr(CH, "FX_LONG_HORIZON")
    by_name = {r.bot: r for r in records}
    assert bot in by_name, "the FX long-horizon record must carry %s; has %r" % (bot, sorted(by_name))
    return by_name[bot]


# =========================================================== the FX long-horizon records

def test_chassis_exposes_the_six_fx_long_horizon_records():
    records = _attr(CH, "FX_LONG_HORIZON")
    assert tuple(r.bot for r in records) == FX_BOTS, (
        "the chassis must carry all six FX bots' long-horizon records; got %r"
        % (tuple(r.bot for r in records),))


def test_each_fx_record_carries_its_measured_long_horizon():
    """The net, the year count, the positive-year count and the trade count, per the record."""
    fade = _record("Apex_FadeExtreme")
    assert fade.net_usd == -14235.04
    assert fade.years_measured == 28 and fade.positive_years == 5
    assert fade.positive_year_ratio() == "5/28"
    assert fade.trades == 11721
    assert fade.worst_maxdd_usd == 2052.08 and fade.worst_maxdd_pct == 20.02

    sess = _record("Apex_SessionBreak")
    assert sess.net_usd == -6204.83 and sess.positive_year_ratio() == "7/28"

    vol = _record("Apex_VolExpansion")
    assert vol.net_usd == 1418.37 and vol.positive_year_ratio() == "14/28"

    exe = _record("Apex_ExecutionAC")
    assert exe.net_usd == 1459.98 and exe.positive_year_ratio() == "12/28"


def test_a_missing_year_is_not_a_loss_and_the_denominator_is_23():
    """GoldTrend's 1999-2003 are MISSING (no XAUUSD data served), so the denominator is 23, not 28."""
    gold = _record("Apex_GoldTrend")
    assert gold.years_measured == 23, "gold's measured years are 23 — 1999-2003 are MISSING, not losses"
    assert gold.missing_years == (1999, 2000, 2001, 2002, 2003)
    assert gold.net_usd == 2011.35 and gold.positive_years == 11
    assert gold.positive_year_ratio() == "11/23"
    assert gold.positive_year_ratio() != "11/28", (
        "dividing by 28 would count a MISSING year as a loss — the exact defect this rule prevents")


def test_quote_ladder_net_is_none_and_is_never_coerced_to_zero():
    """0 trades in 28 measured years -> an EMPTY BOOK -> net None, never 0."""
    ql = _record("Apex_QuoteLadder")
    assert ql.net_usd is None, "QuoteLadder measured NOTHING; its net must be None, not 0"
    assert ql.trades == 0, "zero trades is a real measurement — the P&L is what is not measured"
    assert ql.measured is False
    assert ql.worst_maxdd_usd is None and ql.worst_maxdd_pct is None


# =========================================================== the None-vs-0 renderer defect

def test_the_horizon_net_renderer_never_prints_zero_for_none():
    """A formatter that prints 0.00 for None is a DEFECT; NOT MEASURED and 0.00 must stay distinct."""
    cell = _attr(C, "horizon_net_cell")
    assert cell(None) == NOT_MEASURED, (
        "an unmeasured net must render NOT MEASURED — printing 0.00 for None is the defect")
    assert cell(0.0) == "0.00", "a genuinely measured zero must still render 0.00"
    assert cell(-14235.04).startswith("LOSS"), "a negative net must be named a LOSS, not a bare negative"


def test_the_horizon_net_cell_delegates_to_the_shared_loss_renderer():
    """No drift: the horizon cell and the console's loss renderer must agree on every case."""
    cell = _attr(C, "horizon_net_cell")
    for value in (None, 0.0, -14235.04, 2011.35):
        assert cell(value) == C.loss_cell(value), (
            "the horizon renderer drifted from the console's shared loss renderer at %r" % (value,))


def test_the_rendered_horizon_table_shows_quote_ladder_not_measured_not_zero():
    table = _attr(C, "horizon_table")
    lines = table()
    row = [ln for ln in lines if "Apex_QuoteLadder" in ln]
    assert row, "the long-horizon table must carry a QuoteLadder row:\n" + "\n".join(lines)
    assert NOT_MEASURED in row[0], (
        "QuoteLadder's net must render NOT MEASURED, never 0.00:\n" + row[0])
    assert "0.00" not in row[0], (
        "an unmeasured net rendered 0.00 — the None-vs-0 defect:\n" + row[0])


# =========================================================== the DCC record (PRICE-ONLY)

def test_the_dcc_record_carries_the_price_only_label_and_the_30_69_year_window():
    assert _attr(CH, "DCC_VARIANT") == "PRICE-ONLY", (
        "the DCC run is PRICE-ONLY; the label must be carried wherever it appears")
    assert _attr(CH, "DCC_YEARS") == 30.69
    assert _attr(CH, "DCC_WINDOW") == "1996-02-02 -> 2026-10-12"
    assert _attr(CH, "DCC_SIGNAL_COUNT") == 8
    assert _attr(CH, "DCC_NEGATIVE_IR_COUNT") == 8, "all 8 have a negative IR at every cost"
    assert _attr(CH, "DCC_NEGATIVE_ABSOLUTE_AT_MEASURED_COST") == 6
    assert _attr(CH, "DCC_MEASURED_COST_BPS") == 22.185


def test_the_rendered_dcc_block_always_carries_the_price_only_label():
    text = _attr(C, "render_long_horizon")()
    assert "PRICE-ONLY" in text, (
        "the rendered long-horizon read-out must carry the DCC run's PRICE-ONLY label:\n" + text)
    assert "30.69" in text, "the DCC window's span must be shown:\n" + text


# =========================================================== the full 14, withheld

def test_long_horizon_verdict_covers_all_fourteen_withheld():
    verdict = _attr(CH, "long_horizon_verdict")()
    assert verdict["withheld_count"] == 14, "the programme's 14 bots are all withheld"
    assert verdict["all_withheld"] is True
    assert len(verdict["fx"]["records"]) == 6
    assert verdict["dcc"]["signal_count"] == 8
    assert verdict["dcc"]["variant"] == "PRICE-ONLY"


def test_every_withheld_record_states_a_long_horizon_reason():
    records = _attr(CH, "FX_LONG_HORIZON")
    for rec in records:
        assert rec.withheld_reason, "%s is withheld with no stated reason" % rec.bot
    by_name = {r.bot: r.withheld_reason for r in records}
    assert "28" in by_name["Apex_FadeExtreme"], "FadeExtreme's reason must name its horizon"
    assert "23" in by_name["Apex_GoldTrend"] or "MISSING" in by_name["Apex_GoldTrend"]
    ql = by_name["Apex_QuoteLadder"].lower()
    assert ("empty book" in ql) or ("0 trades" in ql) or ("not measured" in ql), (
        "QuoteLadder's reason must state the empty book, not a P&L")


def test_the_long_horizon_readout_is_rendered_for_the_operator():
    text = _attr(C, "render_long_horizon")()
    for bot in FX_BOTS:
        assert bot in text, "the read-out must name %s:\n%s" % (bot, text)
    assert NOT_MEASURED in text, "the read-out must be able to say NOT MEASURED:\n" + text
    assert "WITHHELD" in text.upper(), "the read-out must state the 14 are withheld:\n" + text
    assert "1999-2003" in text or "MISSING" in text, (
        "the read-out must flag GoldTrend's MISSING years:\n" + text)


# =========================================================== honesty / no re-tune / no claim

def test_the_horizon_surface_states_the_measured_loser_boundary():
    low = _read(CHASSIS_SRC).lower()
    assert "measured loser" in low
    assert "no performance claim" in low or "not a performance claim" in low
    assert "withheld" in low


def test_the_horizon_surface_is_a_reporting_surface_not_a_search():
    low = _read(CHASSIS_SRC).lower()
    assert ("re-tun" in low) or ("reporting surface" in low) or ("not a search" in low), (
        "the module must state that it reports, and does not re-tune any bot")


def test_the_horizon_surface_makes_no_performance_claim_under_the_grounding_rules():
    assert ca.audit_file(CHASSIS_SRC) == [], ca.audit_file(CHASSIS_SRC)
    assert ca.audit_file(CONSOLE_SRC) == [], ca.audit_file(CONSOLE_SRC)
    for banned in ("outperforms", "institutional-grade", "faster than", "sub-millisecond"):
        assert banned not in _read(CHASSIS_SRC).lower()
        assert banned not in _read(CONSOLE_SRC).lower()


# =========================================================== the existing products still work

def test_the_chassis_still_runs_with_the_horizon_surface_added():
    from harness.market import golden_bars
    c = CH.build_default_portfolio()
    res = c.run(golden_bars())
    assert res.chain_ok
    assert res.approvals == res.orders
    assert res.refusals == 0


def test_the_console_remains_read_only_with_the_horizon_surface_added():
    assert C.console_is_read_only() is True
    assert C.PANEL_NAMES == ("Panel_Core", "Panel_Journal", "Panel_News", "Panel_Risk"), (
        "the horizon surface must not grow the console a fifth panel")
