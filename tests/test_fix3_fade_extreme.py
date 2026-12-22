"""K3 — the cross-hour re-arm in Apex_FadeExtreme: the change verified, the claim measured.

THE DEFECT
----------
WAVE_FIX2 / G1 blocked re-entry only while the signal bar a stop-out ARMED was still the last
closed bar — the rest of the stop-out hour. It does NOT close the NEXT hour: when the stop-out bar
closes it becomes the next hour's signal bar, and if its close is still beyond the band the EA
re-arms the fade into the move that just stopped it out. Measured on the G1-fixed book, the FIRST
entry of an hour that follows a stop-out hour is the worst class in the book — DEV avg -0.888/trade
vs -0.663 after a clean hour, and TEST avg +0.718 vs +1.378.

THE CHANGE (``mql5/Apex_FadeExtreme.mq5``)
------------------------------------------
``OnTradeTransaction`` arms ``g_stopoutBar`` with ``iTime(_Symbol, PERIOD_H1, 0)`` — the bar the
stop-out happened ON — on a ``DEAL_REASON_SL`` close; ``OnTick`` refuses an entry while
``closedBar == g_blockSignalBar`` (G1) OR ``closedBar == g_stopoutBar`` (K3). Nothing is tuned.

Every assertion below is a MEASUREMENT over the Strategy Tester report sets (the wave's unmodified
grid, the G1-fixed grid and the K3 grid — same EA inputs, same history, same windows), or a
measurement over the frozen contract's own arithmetic — never a restatement of prose.

DISCLOSURE (required): no window in this programme is virgin. Both DEV and TEST were read by
earlier waves, and TEST is only two years. The protocol is a discipline, not a claim of clean data.
"""
from __future__ import annotations

import json
import os

import pytest

from mql5bots.respec import fade_extreme as fx
from mql5bots.respec import g1_fade_extreme as g1
from mql5bots.respec import k3_fade_extreme as k3


# --------------------------------------------------------------------------- synthetic probes

def _trade(year, side, entry_time, exit_time, entry, exit_px, stop=None, take=None, pnl=0.0):
    """One synthetic closed deal. A stop-out is identified by exit == stop (price identity)."""
    return fx.Trade(year=year, side=side, lots=0.10, exit_time=exit_time, exit_price=exit_px,
                    profit=pnl, commission=0.0, swap=0.0, comment="", entry_time=entry_time,
                    entry_price=entry, stop_price=stop, take_price=take)


def test_detector_flags_an_entry_in_the_hour_after_a_stopout_hour():
    """A stop-out in hour h and an entry in h+1 is exactly the pattern the K3 rule forbids."""
    trades = [
        _trade(2024, "sell", "2024.03.01 10:05:00", "2024.03.01 10:20:00", 1.1000, 1.1050, stop=1.1050),
        _trade(2024, "sell", "2024.03.01 11:05:00", "2024.03.01 11:30:00", 1.1040, 1.0990, stop=1.1080),
    ]
    out = k3.entries_after_a_stopout_hour(trades)
    assert out["stopout_hours"] == 1
    assert out["entries_in_the_hour_after_a_stopout_hour"] == 1


def test_detector_ignores_a_clean_hour_and_a_take_profit():
    """A take-profit in h does not kill h+1, and an hour after a clean hour is not flagged."""
    trades = [
        _trade(2024, "sell", "2024.03.01 10:05:00", "2024.03.01 10:20:00", 1.1000, 1.0950,
               stop=1.1050, take=1.0950),
        _trade(2024, "sell", "2024.03.01 11:05:00", "2024.03.01 11:30:00", 1.0940, 1.0890,
               stop=1.0980, take=1.0890),
    ]
    out = k3.entries_after_a_stopout_hour(trades)
    assert out["stopout_hours"] == 0
    assert out["entries_in_the_hour_after_a_stopout_hour"] == 0


# --------------------------------------------------------------------------- the source

def test_k3_change_is_present_in_the_source_and_g1_is_preserved():
    sv = k3.verify_source_fix()
    assert sv["declares_stopout_bar"] is True
    assert sv["arms_stopout_bar_on_stop_loss"] is True
    assert sv["refuses_entry_on_stopout_signal_bar"] is True
    assert sv["k3_fix_present"] is True
    # the frozen G1 fix must survive untouched -- the brief forbids reverting it
    assert sv["g1_block_preserved"] is True


def test_the_k3_guard_keeps_the_g1_clause_verbatim():
    """The G1 source check greps `closedBar == g_blockSignalBar`; the K3 clause must extend it."""
    with open(k3.MQ5_PATH, "r", encoding="utf-8", errors="replace") as fh:
        src = fh.read()
    assert "closedBar == g_blockSignalBar || closedBar == g_stopoutBar" in src


# --------------------------------------------------------------------------- the grids

@pytest.fixture(scope="module")
def books():
    return {
        "original": k3.parse_book(k3.ORIGINAL_GLOB, expected_years=fx.YEARS),
        "pre_k3": k3.parse_book(k3.PRE_K3_GLOB, expected_years=fx.YEARS),
        "k3": k3.parse_book(k3.K3_GLOB, expected_years=fx.YEARS),
    }


def test_every_grid_is_complete(books):
    """A NO REPORT year is a crashed tester run, never a losing year -- so all six must be present."""
    for name, b in books.items():
        assert b["reports"] == 6, "%s grid has %d reports" % (name, b["reports"])
        assert len(b["per_year"]) == 6


def test_pre_k3_totals_are_the_g1_record(books):
    """The pre-K3 book IS the G1 result: 3 314 realised trades, -421.21, 3/6 positive years."""
    t = books["pre_k3"]["totals"]
    assert t["realised"] == 3314
    assert t["realised_net"] == pytest.approx(-421.21, abs=0.01)
    assert t["positive_years"] == 3 and t["years"] == 6


def test_original_unmodified_totals(books):
    """The wave's unmodified grid: 5 822 realised, -1 284.10, 1/6 positive years."""
    t = books["original"]["totals"]
    assert t["realised"] == 5822
    assert t["realised_net"] == pytest.approx(-1284.10, abs=0.01)
    assert t["positive_years"] == 1


def test_per_year_arithmetic_sums_to_the_totals(books):
    for name, b in books.items():
        assert sum(v["realised"] for v in b["per_year"].values()) == b["totals"]["realised"]
        assert sum(v["realised_net"] for v in b["per_year"].values()) == pytest.approx(
            b["totals"]["realised_net"], abs=0.01)


# --------------------------------------------------------------------------- the fix behaviour

def test_k3_eliminates_the_hour_after_a_stopout(books):
    """The forbidden pattern is present pre-K3 and gone in the K3 book."""
    pre = books["pre_k3"]["hour_after_stopout"]
    kk = books["k3"]["hour_after_stopout"]
    assert pre["entries_in_the_hour_after_a_stopout_hour"] > 0
    assert kk["entries_in_the_hour_after_a_stopout_hour"] == 0


def test_g1_same_hour_churn_stays_zero(books):
    """The frozen G1 fix must not be reverted: no same-hour re-entry after a stop-out."""
    assert books["pre_k3"]["same_hour_churn"]["entries_after_a_stop_out_in_the_same_hour"] == 0
    assert books["k3"]["same_hour_churn"]["entries_after_a_stop_out_in_the_same_hour"] == 0
    assert books["original"]["same_hour_churn"]["entries_after_a_stop_out_in_the_same_hour"] == 2599


# --------------------------------------------------------------------------- the no-edge identity

def test_no_edge_identity_is_internally_consistent(books):
    """Hit rate, payoff ratio and break-even hit rate must agree; the shortfall is the spread."""
    ne = k3.no_edge_identity([t for t in books["k3"]["_trades"] if t.realised])
    assert ne["n"] > 2500
    # break_even = |avg_loss| / (avg_win + |avg_loss|)  -- the payoff ratio's own arithmetic
    assert ne["break_even_hit_rate"] == pytest.approx(
        abs(ne["avg_loss_usd"]) / (ne["avg_win_usd"] + abs(ne["avg_loss_usd"])), abs=1e-4)
    # the realised hit rate is BELOW the geometric fair rate for the bot's own SL/TP distances
    assert ne["actual_hit_rate"] < ne["geometric_fair_hit_rate"]
    assert ne["hit_shortfall_pp"] > 0
    # and the implied spread is a realistic EURUSD spread, not an absurdity
    assert 0.0 < ne["implied_spread_pips_6y"] < 3.0


def test_the_hit_shortfall_explains_the_realised_loss(books):
    """hit x avg_win - (1-hit) x |avg_loss| reproduces the realised net per trade."""
    ne = k3.no_edge_identity([t for t in books["k3"]["_trades"] if t.realised])
    expectancy = ne["actual_hit_rate"] * ne["avg_win_usd"] - (1 - ne["actual_hit_rate"]) * abs(
        ne["avg_loss_usd"])
    realised_per_trade = books["k3"]["totals"]["realised_net"] / ne["n"]
    assert expectancy == pytest.approx(realised_per_trade, abs=0.01)


# --------------------------------------------------------------------------- attribution

def test_loss_is_not_a_cost_dominated_book(books):
    """Commission is zero and swap is a small fraction of the loss -- the loss is the PRICE P&L."""
    a = k3.loss_attribution([t for t in books["k3"]["_trades"] if t.realised])
    assert a["commission_sum"] == 0.0
    assert abs(a["swap_sum"]) < 0.20 * abs(a["net"])
    assert abs(a["profit_sum"]) > abs(a["swap_sum"])


def test_loss_is_not_concentrated_in_a_few_trades(books):
    a = k3.loss_attribution([t for t in books["k3"]["_trades"] if t.realised])
    assert a["worst_trade"] > -100.0
    assert abs(a["worst_12_sum"]) < 2.0 * abs(a["net"])


def test_both_sides_lose_and_the_side_is_not_a_separator(books):
    a = k3.loss_attribution([t for t in books["k3"]["_trades"] if t.realised])
    assert set(a["per_side"]) == {"buy", "sell"}
    assert a["per_side"]["buy"]["n"] > 1000 and a["per_side"]["sell"]["n"] > 1000


# --------------------------------------------------------------------------- rejected candidates

def test_candidate_rules_are_measured_not_asserted(books):
    """Each candidate carries its six-year net AND its DEV/TEST gate, so a rejection is arithmetic."""
    out = k3.candidate_rules([t for t in books["pre_k3"]["_trades"] if t.realised])
    assert len(out["candidates"]) == 4
    for c in out["candidates"]:
        assert "net_6y" in c and "DEV" in c and "TEST" in c and "disposition" in c
        assert c["DEV"]["years_required"] == 3 and c["TEST"]["years_required"] == 2


def test_f1_respec_is_rejected_by_the_pre_k3_book(books):
    """WAVE_FIX's own lever makes the book it would be applied to WORSE -- the separated feature is
    P&L-negative to exploit: the trades it drops win less often and pay more."""
    out = k3.candidate_rules([t for t in books["pre_k3"]["_trades"] if t.realised])
    unchanged = [c for c in out["candidates"] if c["candidate"].startswith("UNCHANGED")][0]
    f1 = [c for c in out["candidates"] if c["candidate"].startswith("F1's re-spec")][0]
    assert f1["net_6y"] < unchanged["net_6y"]
    assert f1["DEV"]["net"] < unchanged["DEV"]["net"]


def test_the_cross_hour_block_is_the_applied_rule_and_improves_both_windows(books):
    """The K3 rule, measured as an exact filter on the pre-K3 book, improves the six-year net AND
    keeps the TEST gate; its filter reading is an UPPER BOUND because the rule DEFERS the entry."""
    out = k3.candidate_rules([t for t in books["pre_k3"]["_trades"] if t.realised])
    blk = [c for c in out["candidates"] if c["candidate"].startswith("K3's cross-hour block")][0]
    unchanged = [c for c in out["candidates"] if c["candidate"].startswith("UNCHANGED")][0]
    assert blk["net_6y"] > unchanged["net_6y"]        # the six-year book improves
    assert blk["TEST"]["gate_passed"] is True         # and the TEST gate is kept
    assert blk["DEV"]["net"] > unchanged["DEV"]["net"]
    # the real grid is below the filter bound -- the rule defers rather than deletes
    assert books["k3"]["totals"]["realised_net"] < blk["net_6y"]
    assert books["k3"]["totals"]["realised_net"] > unchanged["net_6y"]


# --------------------------------------------------------------------------- the record

def test_record_exists_and_is_faithful(books):
    assert os.path.exists(k3.RECORD_JSON), "a missing record FAILS the unit"
    with open(k3.RECORD_JSON, "r", encoding="utf-8") as fh:
        rec = json.load(fh)
    assert rec["unit"] == "K3" and rec["bot_id"] == "Apex_FadeExtreme"
    assert rec["k3"]["totals"]["realised_net"] == pytest.approx(
        books["k3"]["totals"]["realised_net"], abs=0.01)
    assert rec["pre_k3_g1_fixed"]["totals"]["realised_net"] == pytest.approx(-421.21, abs=0.01)
    for key in ("defect", "fix", "rule", "verdict", "strict_verdict_vs_pre_k3",
                "substantive_verdict", "no_edge_identity", "loss_attribution", "candidate_rules",
                "disclosure", "owner_files", "mql5_compile", "fix_verification",
                "grid_completeness", "alternative_test_result", "pre_k3_test_result",
                "cross_hour_rule_bound_vs_actual", "information_ratio"):
        assert key in rec, "record is missing %s" % key


def test_record_reports_both_verdicts(books):
    """The contract verdict is against the UNMODIFIED bot; the STRICT one against the state K3
    modifies.  The two differ here and both are stated, so nothing is hidden."""
    with open(k3.RECORD_JSON, "r", encoding="utf-8") as fh:
        rec = json.load(fh)
    assert rec["baseline_test_result"]["total_return"] == pytest.approx(0.019116, abs=1e-5)
    assert rec["verdict"] == "fixed"
    assert rec["strict_verdict_vs_pre_k3"] == "improved-not-passing"
    # the TEST window is essentially unchanged by the fix -- the gain is in DEV and the six-year book
    assert rec["pre_k3_test_result"]["realised_net_usd"] == pytest.approx(603.72, abs=0.01)
    assert rec["k3"]["test"]["realised_net"] == pytest.approx(599.52, abs=0.01)


def test_record_beats_the_alternative(books):
    """The brief's M1 condition: the alternative is measured on the SAME window and axis."""
    with open(k3.RECORD_JSON, "r", encoding="utf-8") as fh:
        rec = json.load(fh)
    alt = rec["alternative_test_result"]["total_return"]
    assert alt is not None
    assert rec["k3"]["test"]["total_return"] > alt
    assert rec["alternative_test_result"]["gap_pp"] > 0


def test_k3_grid_flips_the_six_year_book_positive(books):
    """The measured claim: the six-year realised book goes from -421.21 to positive, and the IR
    flips sign -- while DEV still fails, so the bot is NOT launchable."""
    with open(k3.RECORD_JSON, "r", encoding="utf-8") as fh:
        rec = json.load(fh)
    assert rec["k3"]["totals"]["realised_net"] > 0
    assert rec["pre_k3_g1_fixed"]["totals"]["realised_net"] < 0
    assert rec["information_ratio"]["k3"] > 0 > rec["information_ratio"]["pre_k3"]
    assert rec["k3"]["dev"]["gate"]["gate_passed"] is False
    assert rec["substantive_verdict"]["launchable"] is False


def test_record_compile_line_is_the_log_line():
    with open(k3.RECORD_JSON, "r", encoding="utf-8") as fh:
        rec = json.load(fh)
    assert "Result: 0 errors" in rec["mql5_compile"]


def test_record_verdict_is_a_contract_token():
    with open(k3.RECORD_JSON, "r", encoding="utf-8") as fh:
        rec = json.load(fh)
    assert rec["verdict"] in ("fixed", "improved-not-passing", "still-losing",
                              "passes-gate-unverified", "not-measured",
                              "loses-to-alternative", "alternative-not-measured")


def test_record_fix_verification_matches_the_books(books):
    with open(k3.RECORD_JSON, "r", encoding="utf-8") as fh:
        rec = json.load(fh)
    fv = rec["fix_verification"]
    assert fv["the_forbidden_pattern_is_eliminated"] is True
    assert fv["k3_entries_in_the_hour_after_a_stopout_hour"] == 0
    assert fv["pre_k3_entries_in_the_hour_after_a_stopout_hour"] == \
        books["pre_k3"]["hour_after_stopout"]["entries_in_the_hour_after_a_stopout_hour"]


def test_record_owner_files_are_this_unit():
    with open(k3.RECORD_JSON, "r", encoding="utf-8") as fh:
        rec = json.load(fh)
    assert rec["owner_files"] == [
        "mql5/Apex_FadeExtreme.mq5",
        "src/mql5bots/respec/k3_fade_extreme.py",
        "docs/FIX3_Apex_FadeExtreme.md",
        "tests/test_fix3_fade_extreme.py",
    ]


# --------------------------------------------------------------------------- the frozen contract

def test_fixed_requires_beating_the_recorded_baseline():
    """`fixed` is not granted by a gate pass alone -- the baseline must be beaten (frozen contract)."""
    from harness.fix_contract import ReSpec
    r = ReSpec(bot_id="probe", dev=("2019-01-01", "2022-12-31"), test=("2023-01-01", "2024-12-31"))
    r.pre_register(rule="probe", attribution={"separation": {"x": 0.5}})
    r.record_baseline_test(total_return=0.05, gate_passed=False)
    r.record_test(total_return=0.06, gate_passed=True)
    assert r.verdict() == "fixed"
    r2 = ReSpec(bot_id="probe2", dev=("2019-01-01", "2022-12-31"), test=("2023-01-01", "2024-12-31"))
    r2.pre_register(rule="probe", attribution={"separation": {"x": 0.5}})
    r2.record_baseline_test(total_return=0.09, gate_passed=False)
    r2.record_test(total_return=0.06, gate_passed=True)
    assert r2.verdict() == "improved-not-passing"


def test_incomplete_grid_is_refused(tmp_path):
    """A partial grid must raise, not be read as a full six-year book."""
    d = tmp_path / "grid"
    d.mkdir()
    for y in (2019, 2020):
        (d / ("Apex_FadeExtreme_%d.htm" % y)).write_text("x")
    with pytest.raises(FileNotFoundError):
        k3.parse_book(str(d / "Apex_FadeExtreme_*.htm"), expected_years=fx.YEARS)
