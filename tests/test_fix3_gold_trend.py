"""K1 (WAVE_FIX3) — the CHURN fix in Apex_GoldTrend: verified, then measured on the REALISED book.

THE DEFECT
----------
The EA reads its breakout signal from the last CLOSED H4 bar, so ``close > highestHigh`` is CONSTANT
for every tick of the forming H4 bar. After a stop-out the condition was still true, so the EA
re-entered immediately — inside the SAME H4 signal bar, at a price already sitting on the (constant,
signal-bar-derived) stop. MEASURED on the unmodified-by-K1 book (G2's grid): median holding
**3.0 minutes**, one clock hour with **18 entries**, **444** entries after a stop-out in the same H4
signal bar, payoff **1.0815**. This is the SAME CHURN CLASS unit G1 fixed in Apex_FadeExtreme.

THE FIX (``mql5/Apex_GoldTrend.mq5``)
-------------------------------------
``OnTradeTransaction`` arms ``g_blockSignalBar`` with the current H4 signal bar on a
``DEAL_REASON_SL`` close; ``OnTick`` refuses a new entry while ``closedBar == g_blockSignalBar``.
A take-profit or the F4 maxhold exit arms nothing, and the block lifts when the next H4 bar closes.

WHAT THIS FILE PINS

  1. THE DETECTOR — the churn counter sees the forbidden pattern, and ONLY when it is there.
  2. THE APPLIED FIX — read out of the SHIPPED SOURCE: the guard is declared, arms only on SL,
     refuses the entry, and the refusal sits BEFORE any ``SendEntry``.
  3. THE NON-REVERT — the G2 mirrored take-profit and the F4 boundary exit are both still present.
  4. THE BOOK ARITHMETIC — the realised book excludes the tester's boundary carry; ``None`` is NOT
     MEASURED, never 0.0.
  5. THE RECORD — ``fixed`` requires a recorded baseline AND a beat over it; a gate pass with no
     baseline is ``passes-gate-unverified``; a no-op is never a fix.
  6. THE MEASURED RESULT — on the real tester reports: the forbidden pattern is ELIMINATED and the
     fixed book beats the unmodified bot on the TEST window. Integration tests skip cleanly when
     the corpus is absent.

The synthetic tests need no MT5 data and no tester report.

Run: /usr/bin/python3 -m pytest tests/test_fix3_gold_trend.py
"""
from __future__ import annotations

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
from mql5bots.respec import k1_gold_trend as k1  # noqa: E402


# --------------------------------------------------------------------------- synthetic probes

def _t(entry, exit_, comment, pnl, realized=True, year=2024):
    """One synthetic closed deal, shaped like ``gold_trend.parse_report_trades`` output."""
    import datetime
    def ts(s):
        return int(datetime.datetime.strptime(s, "%Y.%m.%d %H:%M:%S")
                   .replace(tzinfo=datetime.timezone.utc).timestamp())
    return {"entry_time": ts(entry), "exit_time": ts(exit_), "comment": comment, "pnl": pnl,
            "realized": realized, "year": year, "dir": "buy", "volume": 0.1}


def test_detector_flags_a_re_entry_after_a_stop_out_in_the_same_signal_bar():
    """An entry in the same H4 signal bar as an EARLIER stop-out is the pattern the rule forbids."""
    trades = [
        _t("2024.03.01 09:05:00", "2024.03.01 09:20:00", "sl 2007.66", -2.0),
        _t("2024.03.01 09:31:00", "2024.03.01 10:02:00", "sl 2007.66", -1.5),
    ]
    ch = k1.churn_stats(trades)
    assert ch["entries_after_a_stop_out_in_the_same_signal_bar"] == 1
    assert ch["extra_entries_in_multi_entry_signal_bars"] == 1
    assert ch["max_entries_in_one_signal_bar"] == 2


def test_detector_does_not_flag_a_re_entry_in_the_NEXT_signal_bar():
    """The rule blocks ONE signal bar: a re-entry after the next H4 bar closes is allowed."""
    trades = [
        _t("2024.03.01 09:05:00", "2024.03.01 09:20:00", "sl 2007.66", -2.0),   # bar 08:00
        _t("2024.03.01 12:31:00", "2024.03.01 13:02:00", "sl 2007.66", -1.5),   # bar 12:00
    ]
    ch = k1.churn_stats(trades)
    assert ch["entries_after_a_stop_out_in_the_same_signal_bar"] == 0
    assert ch["max_entries_in_one_signal_bar"] == 1


def test_detector_ignores_a_re_entry_after_a_TAKE_PROFIT():
    """A take-profit arms nothing: re-entering after it is not the defect being fixed."""
    trades = [
        _t("2024.03.01 09:05:00", "2024.03.01 09:20:00", "tp 2010.00", +3.0),
        _t("2024.03.01 09:31:00", "2024.03.01 10:02:00", "sl 2007.66", -1.5),
    ]
    ch = k1.churn_stats(trades)
    assert ch["entries_after_a_stop_out_in_the_same_signal_bar"] == 0


def test_detector_ignores_a_re_entry_after_the_f4_maxhold_exit():
    trades = [
        _t("2024.03.01 09:05:00", "2024.03.01 09:20:00", "maxhold", -1.0),
        _t("2024.03.01 09:31:00", "2024.03.01 10:02:00", "sl 2007.66", -1.5),
    ]
    ch = k1.churn_stats(trades)
    assert ch["entries_after_a_stop_out_in_the_same_signal_bar"] == 0


def test_churn_stats_measures_median_holding_and_payoff():
    trades = [
        _t("2024.03.01 09:00:00", "2024.03.01 09:03:00", "sl 2007.66", -10.0),
        _t("2024.03.02 09:00:00", "2024.03.02 09:01:00", "sl 2007.66", -10.0),
        _t("2024.03.03 09:00:00", "2024.03.03 09:30:00", "tp 2010.00", +25.0),
    ]
    ch = k1.churn_stats(trades)
    assert ch["median_holding_minutes"] == pytest.approx(3.0)
    assert ch["payoff_ratio"] == pytest.approx(2.5), "mean win 25 / |mean loss| 10"


def test_payoff_is_not_measured_when_there_are_no_winners():
    """A single-class book: payoff is None — NOT MEASURED, never 0.0."""
    ch = k1.churn_stats([_t("2024.03.01 09:00:00", "2024.03.01 09:03:00", "sl 1.0", -10.0)])
    assert ch["payoff_ratio"] is None
    assert ch["median_holding_minutes"] == pytest.approx(3.0)


def test_carried_deals_are_excluded_from_the_churn():
    trades = [
        _t("2024.03.01 09:00:00", "2024.03.01 09:03:00", "sl 2007.66", -10.0),
        _t("2024.03.01 09:31:00", "2024.03.01 09:32:00", "end of test", +50.0, realized=False),
    ]
    ch = k1.churn_stats(trades)
    assert ch["realised_trades"] == 1
    assert ch["entries_after_a_stop_out_in_the_same_signal_bar"] == 0


# =========================================================================== (2) the applied fix

def test_the_applied_fix_is_the_one_the_brief_describes():
    sv = k1.verify_source_fix()
    assert sv["declares_block_var"] is True, "g_blockSignalBar is not declared"
    assert sv["has_on_trade_transaction"] is True, "OnTradeTransaction is missing"
    assert sv["arms_on_price_exit"] is True, "the block must arm on a PRICE exit (SL or TP)"
    assert sv["refuses_entry_on_blocked_signal_bar"] is True, \
        "OnTick must refuse while closedBar == g_blockSignalBar"
    assert sv["guard_precedes_entry_send"] is True, \
        "the refusal must sit BEFORE SendEntry: it blocks ENTRIES, never exits"
    assert sv["applied_fix_matches_brief"] is True


def test_the_guard_introduces_no_new_parameter_to_tune():
    with open(k1.EA_PATH, "r", encoding="utf-8") as fh:
        src = fh.read()
    import re
    assert not re.search(r"input\s+\w+\s+InpBlock\w*\s*=", src), \
        "a block INPUT would be a tuned parameter; the fix must need none"


# =========================================================================== (3) the non-revert

def test_the_g2_mirrored_take_profit_is_still_present():
    t = g2.ea_mirror_terms()
    assert t["buy_sl"].replace(" ", "") == "close-stopDistance"
    assert t["buy_tp"].replace(" ", "") == "close+stopDistance"
    assert t["sell_sl"].replace(" ", "") == "close+stopDistance"
    assert t["sell_tp"].replace(" ", "") == "close-stopDistance"


def test_the_f4_boundary_exit_is_still_present_and_runs_before_the_guard():
    with open(k1.EA_PATH, "r", encoding="utf-8") as fh:
        src = fh.read()
    assert "input int    InpMaxHoldingBars  = 24;" in src
    assert "void FlattenAll(const string reason)" in src
    assert "held >= InpMaxHoldingBars" in src
    tick = src[src.index("void OnTick()"):]
    assert tick.index("FlattenAll(") < tick.index("g_blockSignalBar"), \
        "the F4 exit must run before the churn guard: a tripped limit blocks entries, never exits"


# =========================================================================== (4) the record

def _respec(fixed_net, gate, baseline_net=None):
    r = ReSpec(bot_id="Apex_GoldTrend", dev=k1.DEV, test=k1.TEST)
    r.pre_register(k1.RULE_TEXT, dict(k1.FROZEN_PARAMS),
                   attribution={"separation": {"entries_after_a_stop_out_in_the_same_signal_bar": 444}})
    r.record_test(total_return=fixed_net, gate_passed=gate)
    if baseline_net is not None:
        r.record_baseline_test(total_return=baseline_net, gate_passed=False)
    return r


def test_beating_the_unmodified_bot_with_the_baseline_recorded_is_a_fix():
    assert _respec(-500.0, True, -959.14).verdict() == "fixed"


def test_a_gate_pass_with_no_baseline_is_never_a_fix():
    assert _respec(-500.0, True).verdict() == "passes-gate-unverified"


def test_a_no_op_is_never_a_fix():
    assert _respec(-959.14, True, -959.14).verdict() != "fixed"
    assert _respec(-2000.0, True, -959.14).verdict() != "fixed"


def test_substantive_verdict_reads_profitability_not_the_gate():
    base = {"realised_net": -1000.0}
    assert k1.substantive_verdict({"realised_net": 100.0, "positive_years": 2}, base, 2) == "profitable"
    assert k1.substantive_verdict({"realised_net": -100.0, "positive_years": 1}, base, 2) == \
        "improved-not-passing"
    assert k1.substantive_verdict({"realised_net": -2000.0, "positive_years": 0}, base, 2) == \
        "still-losing"


# =========================================================================== integration (opt-in by data)

def _corpus_present():
    return (os.path.isfile(os.path.join(g2.grid_dir(k1.GRID_FIXED), "Apex_GoldTrend_2023.htm"))
            and os.path.isfile(os.path.join(g2.grid_dir(k1.GRID_BASELINE), "Apex_GoldTrend_2022.htm")))


integration = pytest.mark.skipif(not _corpus_present(),
                                 reason="tester reports / baseline reports absent")


@integration
def test_the_unmodified_book_is_the_measured_churn_lead():
    """The lead, re-derived: median 3.0 min, 18 entries in one clock hour, payoff ~1.08."""
    ch = k1.measure()["churn_baseline_all"]
    assert ch["realised_trades"] == 1629
    assert ch["realised_winners"] == 762
    assert ch["median_holding_minutes"] == pytest.approx(3.0)
    assert ch["max_entries_in_one_clock_hour"] == 18
    assert ch["entries_after_a_stop_out_in_the_same_signal_bar"] == 444
    assert ch["payoff_ratio"] == pytest.approx(1.0815, abs=0.001)


@integration
def test_the_fixed_book_eliminates_the_forbidden_pattern():
    m = k1.measure()
    assert m["churn_baseline_all"]["entries_after_a_stop_out_in_the_same_signal_bar"] > 0
    assert m["churn_fixed_all"]["entries_after_a_stop_out_in_the_same_signal_bar"] == 0
    assert m["churn_fixed_test"]["entries_after_a_stop_out_in_the_same_signal_bar"] == 0


@integration
def test_the_take_profit_and_f4_exit_survive_the_churn_fix():
    m = k1.measure()
    assert m["fixed_all"]["take_profit_exits"] > 0, "the G2 take-profit must still fire"
    assert m["fixed_all"]["winners_by_reason"] == {"tp": m["fixed_all"]["realised_winners"]}, \
        "every realised win is still a take-profit exit"


@integration
def test_the_fixed_book_beats_the_unmodified_bot_on_the_test_window():
    m = k1.measure()
    assert m["fixed_test"]["realised_net"] > m["baseline_test"]["realised_net"]


@integration
def test_the_verdict_and_the_substantive_reading():
    out = k1.run_protocol(verbose=False, write_record=False)
    assert out["verdict"] == "fixed"
    assert out["gate_passed"] is True
    assert out["verdict_basis"]["fixed_test_realised_net"] > out["verdict_basis"]["baseline_test_realised_net"]
    assert out["substantive_verdict"] in ("profitable", "improved-not-passing", "still-losing")


@integration
def test_the_record_file_is_written_with_the_required_fields():
    path = os.path.join(ROOT, "out", "wave_fix3", "K1.json")
    assert os.path.isfile(path), "the unit record is MANDATORY"
    with open(path, "r", encoding="utf-8") as fh:
        rec = json.load(fh)
    assert rec["unit"] == "K1" and rec["bot_id"] == "Apex_GoldTrend"
    assert rec["mql5_compile"]["log_line"].startswith("Result: 0 errors")
    assert rec["source_fix_verification"]["applied_fix_matches_brief"] is True
    assert rec["fix_verification"]["the_forbidden_pattern_is_eliminated"] is True
    assert rec["baseline_test_result"]["total_return"] is not None, \
        "the baseline must be recorded for `fixed` to mean anything"
