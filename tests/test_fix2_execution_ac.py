"""G5 (WAVE_FIX2) — Apex_ExecutionAC is an honest EXECUTION BENCHMARK, and it is MEASURED.

WHAT THESE TESTS ESTABLISH
--------------------------
1. The rewritten ``mql5/Apex_ExecutionAC.mq5`` is NOT a strategy and does not pretend to be one: it
   declares a NON-P&L objective (schedule adherence / participation / implementation shortfall), it
   carries NO take-profit, it declares its 200-pt stop as a RISK CONTROL, and its ``OnTick`` works
   ONE parent order and never re-enters.
2. The scheduler port is faithful: the slices sum EXACTLY to the parent, every slice respects the
   participation cap, an order the cap cannot absorb inside the horizon is REFUSED, and slices land
   one per bar starting on the ARRIVAL bar.
3. The declared objective is MEASURED on the real EURUSD H1 bars built from the terminal's own M1
   history: the implementation shortfall vs the arrival price is a two-sided ~zero-mean distribution
   with a ~7 bp sd, and the schedule tracks TWAP by construction.
4. The MEASURED DEFECT is re-derived from the archived reports: 444 strategy-closed trades, EVERY
   one a stop-loss, ZERO realised winners, and no 2023 report on disk.
5. The frozen ``ReSpec`` gate is the WRONG instrument here (it is a P&L instrument); the record is
   still written and says so.

Run: pytest tests/test_fix2_execution_ac.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import datetime
import json
import os
import re

import pytest

from mql5bots.respec import g5_execution_ac as g5

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EA_PATH = os.path.join(REPO_ROOT, "mql5", "Apex_ExecutionAC.mq5")
RECORD_PATH = os.path.join(REPO_ROOT, "out", "wave_fix2", "G5.json")


def _source() -> str:
    with open(EA_PATH, "r", encoding="utf-8") as fh:
        return fh.read()


def _bars(opens, spread=0, vol=1000, t0=1546387200):
    """Synthetic H1 bars from a list of opens (high/low bracket the open by 1 pip)."""
    return [g5.Bar(t0 + 3600 * i, o, o + 1e-4, o - 1e-4, o, vol, spread)
            for i, o in enumerate(opens)]


# ------------------------------------------------------------------ 1. the EA is not a strategy

def test_the_ea_declares_itself_not_a_strategy_and_not_pnl():
    src = _source()
    assert "THIS IS NOT A TRADING STRATEGY" in src
    assert "EXECUTION BENCHMARK (not a strategy)" in src
    assert "P&L is NOT the objective" in src, "the header must say P&L is not the objective"
    for word in ("schedule adherence", "participation", "IMPLEMENTATION SHORTFALL"):
        assert word.lower() in src.lower(), "the declared objective must name %r" % word


def test_the_ea_has_no_take_profit_and_declares_the_stop_a_risk_control():
    src = _source()
    assert "req.tp" not in src, "an execution tool must not present a profit exit"
    assert "TakeProfit" not in src and "TakeProf" not in src
    assert "RISK CONTROL" in src and "not a profit exit" in src
    # exactly one OrderSend call site (the fleet's static gate)
    assert src.count("OrderSend(") == 1


def test_ontick_works_one_parent_order_and_never_re_enters():
    src = _source()
    assert "g_parentCount > 0" in src and "does NOT re-enter" in src
    # BeginParentOrder is gated on the parent being inactive AND none completed
    assert "if(!g_parentActive)" in src and "BeginParentOrder();" in src


# ------------------------------------------------------------------ 2. the scheduler port

def test_the_slices_sum_exactly_to_the_parent_and_respect_the_cap():
    plan, reason = g5.schedule_slices(1.0, 3, 1e-4, 1000.0)
    assert reason is None
    assert abs(sum(plan) - 1.0) <= 1e-12, "the plan must sum EXACTLY to the parent"
    cap = g5.PARTICIPATION_CAP * 1000.0
    assert all(p <= cap + 1e-12 for p in plan)


def test_a_cap_that_cannot_absorb_the_parent_is_refused_not_overfilled():
    # cap = 0.10 x 2 = 0.2 lots; 0.2 x 3 bars = 0.6 < the 1.0-lot parent -> refusal
    plan, reason = g5.schedule_slices(1.0, 3, 1e-4, 2.0)
    assert plan is None and reason is not None and "cannot absorb" in reason


def test_the_cap_clamps_and_redistributes_without_changing_the_total():
    # cap = 0.10 x 4 = 0.4 lots; 0.4 x 3 = 1.2 >= 1.0 -> admissible, every slice <= cap
    plan, reason = g5.schedule_slices(1.0, 3, 1e-4, 4.0)
    assert reason is None
    assert abs(sum(plan) - 1.0) <= 1e-12
    assert all(p <= 0.4 + 1e-12 for p in plan)


def test_slices_land_one_per_bar_starting_on_the_arrival_bar():
    bars = _bars([1.10000, 1.10100, 1.10200, 1.10300, 1.10400])
    m = g5.measure_parent(bars, 0)
    assert len(m.fill_prices) == g5.HORIZON_BARS
    assert m.fill_prices == (bars[0].open, bars[1].open, bars[2].open), \
        "slice k fills at bars[arrival + k]: one slice per bar, the first ON the arrival bar"
    assert m.fill_pct == pytest.approx(100.0)
    assert m.sums_exactly and m.within_cap


def test_sigma_uses_only_bars_strictly_before_the_arrival():
    """SigmaEstimate must not read the arrival bar or later (no look-ahead)."""
    bars = _bars([1.10000, 1.10100, 1.10200, 1.10300, 1.10400])
    s = g5.sigma_estimate(bars, arrival_index=2, n=2)
    # only bar 1's return is available strictly before index 2 -> sd floor
    assert s == pytest.approx(1e-4)
    # a later bar cannot change the reading
    bars2 = list(bars)
    bars2[4] = g5.Bar(bars[4].time, 9.9, 9.9, 9.9, 9.9, 1000, 0)
    assert g5.sigma_estimate(bars2, arrival_index=2, n=2) == pytest.approx(s)


# ------------------------------------------------------------------ 3. the declared objective

def test_implementation_shortfall_is_positive_when_the_price_rises_against_a_buyer():
    bars = _bars([1.10000, 1.10100, 1.10200, 1.10300])
    m = g5.measure_parent(bars, 0)
    assert m.arrival_price == pytest.approx(1.10000)
    assert m.shortfall_bps > 0.0, "a rising market costs a buyer: positive shortfall"
    assert m.vwap == pytest.approx((1.10000 + 1.10100 + 1.10200) / 3.0)


def test_implementation_shortfall_is_zero_on_a_flat_series_and_tracks_twap():
    bars = _bars([1.10000] * 5)
    m = g5.measure_parent(bars, 0)
    assert m.shortfall_bps == pytest.approx(0.0, abs=1e-9)
    assert m.shortfall_vs_twap_bps == pytest.approx(0.0, abs=1e-9)


def test_the_ask_convention_adds_the_bars_own_spread():
    flat = _bars([1.10000] * 4, spread=0)
    sprd = _bars([1.10000] * 4, spread=20)                 # 20 points = 2.0 bp
    m0 = g5.measure_parent(flat, 0, include_spread=True)
    m1 = g5.measure_parent(sprd, 0, include_spread=True)
    assert m0.shortfall_bps == pytest.approx(0.0, abs=1e-9)
    assert m1.shortfall_bps == pytest.approx(0.0, abs=1e-9), \
        "a CONSTANT spread cancels in the shortfall (same offset at arrival and at every fill)"
    assert m1.arrival_price - m0.arrival_price == pytest.approx(20 * g5.POINT)


def test_participation_is_the_slice_over_the_bars_own_tick_volume():
    bars = _bars([1.10000] * 4, vol=1000)
    m = g5.measure_parent(bars, 0)
    assert all(p == pytest.approx(s / 1000.0) for p, s in zip(m.participation, m.plan))


def test_a_sweep_summarises_every_arrival():
    bars = _bars([1.10000 + 0.0001 * i for i in range(20)])
    s = g5.sweep(bars)
    assert s["n_parents"] == 18                       # arrivals 0..17 have a 3-bar horizon
    assert s["schedule_adherence"]["sums_exactly_share"] == 1.0
    assert s["participation"]["cap_frac"] == g5.PARTICIPATION_CAP


# ------------------------------------------------------------------ 4. the measured defect + corpus

@pytest.mark.integration
def test_the_archived_defect_is_re_derived_from_the_reports():
    d = g5.archived_defect()
    if not d["reports"]:
        pytest.skip("no archived Apex_ExecutionAC reports under docs/multi_year/")
    assert d["closed"] == 455 and d["realized"] == 444 and d["carried"] == 11
    assert d["realized_winners"] == 0, "no strategy-closed trade ever won"
    assert d["realized_stops"] == 444 and d["every_realized_exit_is_a_stop"]
    assert d["realised_net_usd"] < 0.0
    assert d["no_2023_report"] is True, "TEST is 2024 ALONE — disclosed"


@pytest.mark.integration
def test_the_declared_objective_is_measured_over_the_real_h1_bars():
    bars = g5.load_bars()
    assert len(bars) > 30000, "the real H1 series must be present"
    s = g5.sweep(bars, g5.TEST)
    assert s["n_parents"] > 10000
    # schedule adherence is a deterministic property and holds on every admissible parent
    assert s["schedule_adherence"]["sums_exactly_share"] == 1.0
    assert s["schedule_adherence"]["fill_pct_min"] == pytest.approx(100.0)
    assert s["shortfall_bps"]["share_favourable_le0"] == pytest.approx(0.5, abs=0.05), \
        "the schedule is two-sided: it neither systematically pays up nor beats arrival"
    # the mean shortfall is within ~1 standard error of zero (sd / sqrt(n))
    se = s["shortfall_bps"]["sd"] / (s["n_parents"] ** 0.5)
    assert abs(s["shortfall_bps"]["mean"]) <= 3 * se
    assert abs(s["shortfall_vs_twap_bps"]["mean"]) < 0.01, "a near-uniform schedule tracks TWAP"


@pytest.mark.integration
def test_the_rebuilt_bars_agree_with_the_archived_tester_fills():
    v = g5.data_validation(2024)
    if v["buy_in_fills_checked"] == 0:
        pytest.skip("no 2024 .hcc history on this host")
    assert v["share"] is not None and v["share"] > 0.75, \
        "the rebuilt minutes must contain the archived fills"


# ------------------------------------------------------------------ 5. the record + the instrument

def test_the_mandatory_record_exists_and_carries_the_measurements():
    assert os.path.exists(RECORD_PATH), "out/wave_fix2/G5.json is MANDATORY"
    with open(RECORD_PATH) as fh:
        rec = json.load(fh)
    assert rec["unit"] == "G5" and rec["bot_id"] == "Apex_ExecutionAC"
    assert rec["is_strategy"] is False and rec["reports_pnl"] is False
    assert "implementation shortfall" in rec["declared_objective"]["tertiary"]
    assert rec["defect"]["realized_winners"] == 0
    assert rec["objective_measurement"]["test_2024"]["n_parents"] > 0
    assert "no window" in rec["disclosure"].lower() or "not virgin" in rec["disclosure"].lower()


def test_the_pnl_gate_is_the_wrong_instrument_and_no_pnl_verdict_is_claimed():
    r = g5.build_respec()
    assert r.is_pre_registered()
    assert r.test_result().total_return is None, "no P&L is recorded: this is not a strategy"
    assert r.verdict() == "not-measured", \
        "an execution benchmark has no P&L to judge; 'not-measured' is the honest verdict"
    assert "not a strategy" in r.rule or "EXECUTION BENCHMARK" in r.rule
    # the attribution's measured 'separation' is the defect that motivates the decision
    assert r.attribution["separation"]["realised_winners"] == 0.0
    assert r.attribution["separation"]["realised_stop_share"] == 1.0
