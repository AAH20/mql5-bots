"""F2 (WAVE_SYSTEM) — the RESIDUAL (take-profit) churn in Apex_GoldTrend: pre-registered, verified,
then measured on the REALISED book.

THE DEFECT
----------
K1 fixed the STOP-driven churn (same-bar re-entries 444 -> 0). But the FIXED book's worst clock hour
is now **18 `tp` re-entries at one price** (2024-07-05 18:00, all `buy`, all closed at the SAME
take-profit 2385.07). The cause is the SAME as K1's, on the OPPOSITE exit: the take-profit is
``close + stopDistance`` read from the last CLOSED H4 bar, so it is CONSTANT within the forming bar;
after a take-profit the EA re-arms the SAME level and re-enters on it, farming near-zero round trips
at one price. MEASURED on the unmodified-by-F2 book (K1's grid): **589** entries after a take-profit
close in the same H4 signal bar.

THE RULE (pre-registered in ``src/mql5bots/respec/f2_gold_trend.py`` BEFORE the F2 book was read)
------------------------------------------------------------------------------------------------
``OnTradeTransaction`` arms ``g_blockSignalBar`` on a ``DEAL_REASON_TP`` close AS WELL AS a
``DEAL_REASON_SL`` close; ``OnTick`` refuses a new entry while ``closedBar == g_blockSignalBar``. The
F4 maxhold / boundary exits arm nothing and the block lifts when the next H4 bar closes. Nothing is
tuned; the G2 take-profit and the F4 boundary exit are KEPT.

WHAT THIS FILE PINS

  1. THE DETECTOR — the residual-churn counter sees the forbidden pattern (an entry after a
     TAKE-PROFIT in the same signal bar), and ONLY when it is there.
  2. THE APPLIED RULE — read out of the SHIPPED SOURCE: the guard arms on TP and SL, refuses the
     entry, and the refusal sits BEFORE any ``SendEntry``.
  3. THE NON-REVERT — the G2 mirrored take-profit, the F4 boundary exit AND the K1 stop arming are
     all still present.
  4. THE BOOK ARITHMETIC — the realised book excludes the tester's boundary carry; ``None`` is NOT
     MEASURED, never 0.0.
  5. THE MEASURED RESULT — on the real tester reports: the forbidden pattern is ELIMINATED (589 -> 0),
     the K1 stop guard is KEPT (0), and — reported plainly — the second fix WORSENS the realised net
     (-324.43 -> -936.95; TEST +54.49 -> -294.30) while the payoff ratio RISES (0.5593 -> 0.8846).
     That is the mirror of the first fix, and it is the result. Integration tests skip cleanly when
     the corpus is absent.

The synthetic tests need no MT5 data and no tester report.

Run: /usr/bin/python3 -m pytest tests/test_f2_gold_trend.py
"""
from __future__ import annotations

import json
import os
import re
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in (ROOT, os.path.join(ROOT, "src")):
    if p not in sys.path:
        sys.path.insert(0, p)

from harness.fix_contract import ReSpec  # noqa: E402
from mql5bots.respec import g2_gold_trend as g2  # noqa: E402
from mql5bots.respec import k1_gold_trend as k1  # noqa: E402
from mql5bots.respec import f2_gold_trend as f2  # noqa: E402


# --------------------------------------------------------------------------- synthetic probes

def _t(entry, exit_, comment, pnl, realized=True, year=2024):
    """One synthetic closed deal, shaped like ``gold_trend.parse_report_trades`` output."""
    import datetime

    def ts(s):
        return int(datetime.datetime.strptime(s, "%Y.%m.%d %H:%M:%S")
                   .replace(tzinfo=datetime.timezone.utc).timestamp())
    return {"entry_time": ts(entry), "exit_time": ts(exit_), "comment": comment, "pnl": pnl,
            "realized": realized, "year": year, "dir": "buy", "volume": 0.1}


def test_detector_flags_a_re_entry_after_a_take_profit_in_the_same_signal_bar():
    """An entry in the same H4 signal bar as an EARLIER take-profit is the pattern F2 forbids."""
    trades = [
        _t("2024.03.01 09:05:00", "2024.03.01 09:20:00", "tp 2010.00", +3.0),
        _t("2024.03.01 09:31:00", "2024.03.01 10:02:00", "tp 2010.00", +2.5),
    ]
    ch = f2.churn_stats(trades)
    assert ch["entries_after_a_take_profit_in_the_same_signal_bar"] == 1
    assert ch["entries_after_any_price_close_in_the_same_signal_bar"] == 1
    # K1's stop counter does NOT see it — a take-profit is a different exit.
    assert ch["entries_after_a_stop_out_in_the_same_signal_bar"] == 0


def test_detector_does_not_flag_a_re_entry_in_the_NEXT_signal_bar():
    """The rule blocks ONE signal bar: a re-entry after the next H4 bar closes is allowed."""
    trades = [
        _t("2024.03.01 09:05:00", "2024.03.01 09:20:00", "tp 2010.00", +3.0),   # bar 08:00
        _t("2024.03.01 12:31:00", "2024.03.01 13:02:00", "tp 2010.00", +2.5),   # bar 12:00
    ]
    ch = f2.churn_stats(trades)
    assert ch["entries_after_a_take_profit_in_the_same_signal_bar"] == 0
    assert ch["max_entries_in_one_signal_bar"] == 1


def test_detector_counts_the_stop_and_take_profit_union():
    """``entries_after_any_price_close`` is the union the two rules (K1 + F2) cover."""
    trades = [
        _t("2024.03.01 09:05:00", "2024.03.01 09:20:00", "sl 2007.66", -2.0),
        _t("2024.03.01 09:31:00", "2024.03.01 09:50:00", "tp 2010.00", +3.0),
        _t("2024.03.01 10:00:00", "2024.03.01 10:30:00", "tp 2010.00", +2.5),
    ]
    ch = f2.churn_stats(trades)
    assert ch["entries_after_a_stop_out_in_the_same_signal_bar"] == 2   # t2 and t3 follow the SL
    assert ch["entries_after_a_take_profit_in_the_same_signal_bar"] == 1  # only t3 follows a TP
    assert ch["entries_after_any_price_close_in_the_same_signal_bar"] == 2  # the union


def test_detector_ignores_a_re_entry_after_the_f4_maxhold_exit():
    trades = [
        _t("2024.03.01 09:05:00", "2024.03.01 09:20:00", "maxhold", -1.0),
        _t("2024.03.01 09:31:00", "2024.03.01 10:02:00", "tp 2010.00", +2.5),
    ]
    ch = f2.churn_stats(trades)
    assert ch["entries_after_a_take_profit_in_the_same_signal_bar"] == 0
    assert ch["entries_after_any_price_close_in_the_same_signal_bar"] == 0


def test_carried_deals_are_excluded_from_the_churn():
    trades = [
        _t("2024.03.01 09:00:00", "2024.03.01 09:03:00", "tp 2010.00", +10.0),
        _t("2024.03.01 09:31:00", "2024.03.01 09:32:00", "end of test", +50.0, realized=False),
    ]
    ch = f2.churn_stats(trades)
    assert ch["realised_trades"] == 1
    assert ch["entries_after_a_take_profit_in_the_same_signal_bar"] == 0


def test_payoff_is_not_measured_when_there_are_no_winners():
    """A single-class book: payoff is None — NOT MEASURED, never 0.0."""
    ch = f2.churn_stats([_t("2024.03.01 09:00:00", "2024.03.01 09:03:00", "sl 1.0", -10.0)])
    assert ch["payoff_ratio"] is None
    assert ch["entries_after_a_take_profit_in_the_same_signal_bar"] == 0


def test_worst_hours_ranks_by_entry_count_with_the_reason_mix():
    trades = [
        _t("2024.03.01 09:05:00", "2024.03.01 09:20:00", "tp 2010.00", +1.0),
        _t("2024.03.01 09:31:00", "2024.03.01 09:40:00", "tp 2010.00", +1.0),
        _t("2024.03.01 13:05:00", "2024.03.01 13:20:00", "sl 2007.66", -1.0),
    ]
    wh = f2.worst_hours(trades, k=1)
    assert wh[0]["entries"] == 2
    assert wh[0]["reasons"] == {"tp": 2}


# =========================================================================== (2) the applied rule

def test_the_applied_rule_is_the_one_the_brief_describes():
    sv = f2.verify_source_fix()
    assert sv["declares_block_var"] is True, "g_blockSignalBar is not declared"
    assert sv["has_on_trade_transaction"] is True, "OnTradeTransaction is missing"
    assert sv["arms_on_stop_loss"] is True, "the K1 stop arming must be KEPT"
    assert sv["arms_on_take_profit"] is True, "the F2 rule must arm on DEAL_REASON_TP"
    assert sv["refuses_entry_on_blocked_signal_bar"] is True, \
        "OnTick must refuse while closedBar == g_blockSignalBar"
    assert sv["guard_precedes_entry_send"] is True, \
        "the refusal must sit BEFORE SendEntry: it blocks ENTRIES, never exits"
    assert sv["applied_rule_matches_brief"] is True


def test_the_guard_introduces_no_new_parameter_to_tune():
    with open(f2.EA_PATH, "r", encoding="utf-8") as fh:
        src = fh.read()
    assert not re.search(r"input\s+\w+\s+InpBlock\w*\s*=", src), \
        "a block INPUT would be a tuned parameter; the rule must need none"
    assert not re.search(r"input\s+\w+\s+InpTp\w*Block\w*\s*=", src)


# =========================================================================== (3) the non-reverts

def test_the_g2_mirrored_take_profit_is_still_present():
    t = g2.ea_mirror_terms()
    assert t["buy_sl"].replace(" ", "") == "close-stopDistance"
    assert t["buy_tp"].replace(" ", "") == "close+stopDistance"
    assert t["sell_sl"].replace(" ", "") == "close+stopDistance"
    assert t["sell_tp"].replace(" ", "") == "close-stopDistance"


def test_the_f4_boundary_exit_is_still_present_and_runs_before_the_guard():
    with open(f2.EA_PATH, "r", encoding="utf-8") as fh:
        src = fh.read()
    assert "input int    InpMaxHoldingBars  = 24;" in src
    assert "void FlattenAll(const string reason)" in src
    assert "held >= InpMaxHoldingBars" in src
    tick = src[src.index("void OnTick()"):]
    assert tick.index("FlattenAll(") < tick.index("g_blockSignalBar"), \
        "the F4 exit must run before the churn guard: a tripped limit blocks entries, never exits"


def test_the_k1_stop_arming_is_not_reverted():
    """The F2 rule EXTENDS the K1 rule; the stop must still arm the block."""
    with open(f2.EA_PATH, "r", encoding="utf-8") as fh:
        src = fh.read()
    assert "DEAL_REASON_SL" in src and "DEAL_REASON_TP" in src
    # both reasons feed the SAME arm: neither returns early before the other is considered
    txn = src[src.index("void OnTradeTransaction("):]
    assert "reason != DEAL_REASON_SL && reason != DEAL_REASON_TP" in txn.replace("\n", " ").replace("  ", " ")


# =========================================================================== (4) the record

def _respec(fixed_net, gate, baseline_net=None):
    r = ReSpec(bot_id="Apex_GoldTrend", dev=f2.DEV, test=f2.TEST)
    r.pre_register(f2.RULE_TEXT, dict(f2.FROZEN_PARAMS),
                   attribution={"separation": {"entries_after_a_take_profit_in_the_same_signal_bar": 589}})
    r.record_test(total_return=fixed_net, gate_passed=gate)
    if baseline_net is not None:
        r.record_baseline_test(total_return=baseline_net, gate_passed=False)
    return r


def test_beating_the_unmodified_bot_with_the_baseline_recorded_is_a_fix():
    assert _respec(-200.0, True, -324.43).verdict() == "fixed"


def test_a_gate_pass_with_no_baseline_is_never_a_fix():
    assert _respec(-200.0, True).verdict() == "passes-gate-unverified"


def test_a_no_op_is_never_a_fix():
    assert _respec(-324.43, True, -324.43).verdict() != "fixed"
    assert _respec(-900.0, True, -324.43).verdict() != "fixed"


def test_substantive_verdict_reads_profitability_not_the_gate():
    base = {"realised_net": -324.43}
    assert f2.substantive_verdict({"realised_net": 100.0, "positive_years": 2}, base, 2) == "profitable"
    assert f2.substantive_verdict({"realised_net": -100.0, "positive_years": 1}, base, 2) == \
        "improved-not-passing"
    assert f2.substantive_verdict({"realised_net": -2000.0, "positive_years": 0}, base, 2) == \
        "still-losing"


def test_the_rule_cannot_be_read_before_it_is_pre_registered():
    r = ReSpec(bot_id="Apex_GoldTrend", dev=f2.DEV, test=f2.TEST)
    from harness.fix_contract import NotPreRegistered
    with pytest.raises(NotPreRegistered):
        r.record_test(total_return=1.0, gate_passed=True)


# =========================================================================== integration (opt-in by data)

def _corpus_present():
    return (os.path.isfile(os.path.join(g2.grid_dir(f2.GRID_FIXED), "Apex_GoldTrend_2023.htm"))
            and os.path.isfile(os.path.join(g2.grid_dir(f2.GRID_BASELINE), "Apex_GoldTrend_2022.htm")))


integration = pytest.mark.skipif(not _corpus_present(),
                                 reason="tester reports / baseline reports absent")


@integration
def test_the_unmodified_book_carries_the_residual_take_profit_churn():
    """The lead, re-derived: 589 entries after a TP close in the same H4 signal bar."""
    ch = f2.measure()["churn_baseline_all"]
    assert ch["entries_after_a_take_profit_in_the_same_signal_bar"] == 589
    assert ch["max_entries_in_one_clock_hour"] == 18
    assert ch["entries_after_a_stop_out_in_the_same_signal_bar"] == 0, "K1 already removed these"
    assert ch["payoff_ratio"] == pytest.approx(0.5593, abs=0.001)


@integration
def test_the_fixed_book_eliminates_the_residual_churn_and_keeps_the_stop_guard():
    m = f2.measure()
    assert m["churn_baseline_all"]["entries_after_a_take_profit_in_the_same_signal_bar"] > 0
    assert m["churn_fixed_all"]["entries_after_a_take_profit_in_the_same_signal_bar"] == 0
    assert m["churn_fixed_test"]["entries_after_a_take_profit_in_the_same_signal_bar"] == 0
    assert m["churn_fixed_all"]["entries_after_a_stop_out_in_the_same_signal_bar"] == 0, \
        "the K1 stop guard must still hold"
    assert m["churn_fixed_all"]["max_entries_in_one_clock_hour"] == 2


@integration
def test_the_take_profit_and_f4_exit_survive_the_residual_churn_fix():
    m = f2.measure()
    assert m["fixed_all"]["take_profit_exits"] > 0, "the G2 take-profit must still fire"
    assert m["fixed_all"]["winners_by_reason"] == {"tp": m["fixed_all"]["realised_winners"]}, \
        "every realised win is still a take-profit exit"


@integration
def test_the_second_fix_WORSENS_the_net_and_RAISES_the_payoff_the_mirror_of_the_first():
    """The honest finding, pinned: removing the TP churn removes small-magnitude WINS.

    First fix (K1): net improved, payoff DROPPED. Second fix (F2): payoff RISES, net WORSENS.
    Both directions are the measured result, not a defect in either fix.
    """
    m = f2.measure()
    assert m["fixed_all"]["realised_net"] < m["baseline_all"]["realised_net"], \
        "F2 removes net-positive churn: the six-year net gets WORSE"
    assert m["fixed_test"]["realised_net"] < m["baseline_test"]["realised_net"]
    assert m["churn_fixed_all"]["payoff_ratio"] > m["churn_baseline_all"]["payoff_ratio"], \
        "the payoff ratio RISES — the mirror of the first fix"


@integration
def test_the_verdict_is_still_losing_and_the_gate_fails():
    out = f2.run_protocol(verbose=False, write_record=False)
    assert out["gate_passed"] is False
    assert out["verdict"] == "still-losing"
    assert out["substantive_verdict"] == "still-losing"
    assert out["improvement_usd"] < 0.0, "the F2 net is WORSE than the K1 baseline on TEST"


@integration
def test_the_record_file_is_written_with_the_required_fields():
    path = os.path.join(ROOT, "out", "wave_system", "F2.json")
    assert os.path.isfile(path), "the unit record is MANDATORY"
    with open(path, "r", encoding="utf-8") as fh:
        rec = json.load(fh)
    assert rec["unit"] == "F2" and rec["bot_id"] == "Apex_GoldTrend"
    assert rec["mql5_compile"]["log_line"].startswith("Result: 0 errors")
    assert rec["source_rule_verification"]["applied_rule_matches_brief"] is True
    assert rec["rule_verification"]["the_forbidden_pattern_is_eliminated"] is True
    assert rec["rule_verification"]["k1_stop_guard_kept"] is True
    assert rec["baseline_test_result"]["total_return"] is not None, \
        "the baseline must be recorded for the comparison to mean anything"
    assert rec["verdict"] == "still-losing"
