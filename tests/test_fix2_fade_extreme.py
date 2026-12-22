"""G1 — the same-hour churn fix in Apex_FadeExtreme: verified, then measured on the REALISED book.

THE DEFECT
----------
The EA reads its fade signal from the last CLOSED H1 bar, so the armed condition is CONSTANT for
every tick of the forming hour. After a stop-out the condition was still true, so the EA re-entered
immediately — inside the SAME hour, at a price already sitting on the stop. WAVE_FIX measured that
this churn was the ONLY thing separating the bot's winners from its losers (``stop_dist_atr`` AUC
0.8229, ``offset_atr`` 0.8037 on DEV) and that the separation COLLAPSES to 0.6042 / 0.5499 on the
FIRST entry of each hour. The bot was not fading extremes; it was farming near-certain tiny losses.

THE FIX (``mql5/Apex_FadeExtreme.mq5``)
---------------------------------------
``OnTradeTransaction`` arms ``g_blockSignalBar`` with the current signal bar on a
``DEAL_REASON_SL`` close; ``OnTick`` refuses a new entry while ``closedBar == g_blockSignalBar``.
A take-profit or any non-stop exit arms nothing, and the block lifts when the next bar closes.

Every assertion below is a MEASUREMENT over the two Strategy Tester report sets (the unmodified
bot's archived grid and the fixed bot's grid, same EA inputs, same history, same window), not a
restatement of prose.

DISCLOSURE (required): no window in this programme is virgin. Both DEV and TEST were read by
earlier waves, and TEST is only two years. The protocol is a discipline, not a claim of clean data.
"""
from __future__ import annotations

import json
import os

import pytest

from mql5bots.respec import fade_extreme as fx
from mql5bots.respec import g1_fade_extreme as g1


# --------------------------------------------------------------------------- synthetic probes

def _trade(year, side, entry_time, exit_time, entry, exit_px, stop=None, take=None, pnl=0.0):
    """One synthetic closed deal. A stop-out is identified by exit == stop (price identity)."""
    return fx.Trade(year=year, side=side, lots=0.10, exit_time=exit_time, exit_price=exit_px,
                    profit=pnl, commission=0.0, swap=0.0, comment="", entry_time=entry_time,
                    entry_price=entry, stop_price=stop, take_price=take)


# (1) the detector itself: it must see the forbidden pattern, and ONLY when it is there.

def test_detector_flags_a_re_entry_after_a_stop_out_in_the_same_hour():
    """An entry in the same hour as an EARLIER stop-out is exactly the pattern the rule forbids."""
    trades = [
        _trade(2024, "sell", "2024.03.01 10:05:00", "2024.03.01 10:20:00", 1.1000, 1.1050, stop=1.1050),
        _trade(2024, "sell", "2024.03.01 10:31:00", "2024.03.01 11:02:00", 1.1050, 1.0980, stop=1.1100),
    ]
    churn = g1.same_hour_after_stop(trades)
    assert churn["entries_after_a_stop_out_in_the_same_hour"] == 1
    assert churn["extra_entries_in_multi_entry_hours"] == 1


def test_detector_does_not_flag_a_re_entry_in_the_NEXT_hour():
    """The rule blocks ONE signal hour: a re-entry after the next bar closes is allowed."""
    trades = [
        _trade(2024, "sell", "2024.03.01 10:05:00", "2024.03.01 10:20:00", 1.1000, 1.1050, stop=1.1050),
        _trade(2024, "sell", "2024.03.01 11:01:00", "2024.03.01 12:00:00", 1.1050, 1.0980, stop=1.1100),
    ]
    assert g1.same_hour_after_stop(trades)["entries_after_a_stop_out_in_the_same_hour"] == 0


def test_detector_ignores_a_re_entry_after_a_TAKE_PROFIT():
    """Only a STOP-OUT arms the block: a TP close in the same hour is not the defect."""
    trades = [
        _trade(2024, "sell", "2024.03.01 10:05:00", "2024.03.01 10:20:00", 1.1000, 1.0980, take=1.0980),
        _trade(2024, "sell", "2024.03.01 10:31:00", "2024.03.01 11:02:00", 1.0980, 1.0950, stop=1.1000),
    ]
    churn = g1.same_hour_after_stop(trades)
    assert churn["entries_after_a_stop_out_in_the_same_hour"] == 0
    assert churn["extra_entries_in_multi_entry_hours"] == 1     # still a same-hour re-entry


def test_stop_out_is_decided_by_price_identity_not_by_the_comment():
    t = _trade(2024, "buy", "2024.03.01 09:05:00", "2024.03.01 09:40:00", 1.1000, 1.0950, stop=1.0950)
    assert g1.is_stop_out(t) is True
    tp = _trade(2024, "buy", "2024.03.01 09:05:00", "2024.03.01 09:40:00", 1.1000, 1.1050,
                stop=1.0950, take=1.1050)
    assert g1.is_stop_out(tp) is False


# (2) the fix is PRESENT in the compiled source

def test_the_applied_fix_is_the_one_the_brief_describes():
    sv = g1.verify_source_fix()
    assert sv["declares_block_var"] is True, "g_blockSignalBar is not declared"
    assert sv["arms_only_on_stop_loss"] is True, "the block is not armed on DEAL_REASON_SL"
    assert sv["refuses_entry_on_blocked_signal_bar"] is True, \
        "OnTick does not refuse an entry on the blocked signal bar"
    assert sv["applied_fix_matches_brief"] is True


# --------------------------------------------------------------------------- the real protocol

@pytest.fixture(scope="module")
def g1_protocol():
    """The whole G1 protocol over BOTH archived tester grids, run once. Deterministic."""
    return g1.run_protocol(verbose=False, write_record=False)


# (3) the fix does what it says on the REAL book

def test_the_forbidden_pattern_is_eliminated_on_the_real_book(g1_protocol):
    """2 599 entries followed a stop-out in the same hour in the UNMODIFIED book; ZERO do now.

    This is the direct behavioural proof: the same detector that flags the pattern in the baseline
    finds none in the fixed book.
    """
    fv = g1_protocol["fix_verification"]
    assert fv["baseline_entries_after_a_stop_out_in_the_same_hour"] == 2599
    assert fv["fixed_entries_after_a_stop_out_in_the_same_hour"] == 0
    assert fv["the_forbidden_pattern_is_eliminated"] is True
    # and the churn collapses overall (extra entries in multi-entry hours), without vanishing:
    # the residual is NOT stop-driven churn (see the detector's own TP/normal-exit tests above).
    assert fv["baseline_extra_entries_in_multi_entry_hours"] == 4187
    assert fv["fixed_extra_entries_in_multi_entry_hours"] == 1584
    assert fv["fixed_extra_entries_in_multi_entry_hours"] < fv["baseline_extra_entries_in_multi_entry_hours"]


def test_stop_exits_fall_and_the_book_tilts_back(g1_protocol):
    """The churn was mostly stop-outs: SL exits 4 590 -> 2 051 while TP exits stay ~1 250."""
    b = g1_protocol["baseline_unmodified"]["exit_reasons"]
    f = g1_protocol["fixed"]["exit_reasons"]
    assert b["sl"] == 4590 and f["sl"] == 2051
    assert abs(b["tp"] - 1232) <= 1 and abs(f["tp"] - 1263) <= 1
    assert f["sl"] < b["sl"]


def test_the_realised_loss_shrinks_and_the_positive_years_more_than_double(g1_protocol):
    """Six-year REALISED net -1 284.10 -> -421.21; positive years 1/6 -> 3/6; trades 5 822 -> 3 314."""
    base = g1_protocol["baseline_unmodified"]["totals"]
    fix = g1_protocol["fixed"]["totals"]
    assert round(base["realised_net"], 2) == -1284.10
    assert round(fix["realised_net"], 2) == -421.21
    assert fix["realised_net"] > base["realised_net"]
    assert base["positive_years"] == 1 and fix["positive_years"] == 3
    assert base["realised"] == 5822 and fix["realised"] == 3314


# (4) the measurement is the REALISED book, never the tester's reported net

def test_carried_deals_are_excluded_and_reported_not_counted(g1_protocol):
    """Boundary 'end of test' deals are CARRIED: they are counted and reported, never as profit."""
    base = g1_protocol["baseline_unmodified"]["totals"]
    fix = g1_protocol["fixed"]["totals"]
    assert base["carried"] == 5 and fix["carried"] == 5
    assert base["realised"] + base["carried"] == 5827      # every declared deal is accounted for
    assert fix["realised"] + fix["carried"] == 3319


def test_the_reported_net_is_not_the_realised_net_on_the_boundary_years(g1_protocol):
    """2024 fixed: the realised book is +389.93 and +33.19 is CARRIED — the carry is not profit."""
    y2024 = g1_protocol["fixed"]["per_year"][2024]
    assert round(y2024["realised_net"], 2) == 389.93
    assert round(y2024["carried_net"], 2) == 33.19
    assert y2024["carried"] >= 1


# (5) the gate, and improvement measured against the UNMODIFIED bot on the SAME window

def test_the_test_window_gate_now_passes_and_did_not_before(g1_protocol):
    """FIXED TEST: net +603.72, both years positive, concentration < 1 -> gate PASSES.

    BASELINE TEST on the identical window: net +191.16 but only 1 of 2 years positive -> FAILS.
    """
    ft = g1_protocol["fixed"]["test"]
    bt = g1_protocol["baseline_unmodified"]["test"]
    assert ft["gate"]["gate_passed"] is True
    assert ft["positive_years"] == 2 and ft["years_required"] == 2
    assert round(ft["realised_net"], 2) == 603.72
    assert bt["gate"]["gate_passed"] is False
    assert round(bt["realised_net"], 2) == 191.16


def test_the_dev_window_still_fails_on_the_fixed_bot(g1_protocol):
    """DEV is the honest half: 0/4 -> 1/4 positive, net -1 475.26 -> -1 024.93, gate still FAILS."""
    fd = g1_protocol["fixed"]["dev"]
    bd = g1_protocol["baseline_unmodified"]["dev"]
    assert bd["gate"]["gate_passed"] is False and fd["gate"]["gate_passed"] is False
    assert bd["positive_years"] == 0 and fd["positive_years"] == 1
    assert round(fd["realised_net"], 2) == -1024.93


# (6) the verdict is DERIVED, and the baseline is RECORDED (a `fixed` verdict needs it)

def test_the_baseline_is_recorded_so_the_verdict_can_test_improvement(g1_protocol):
    """`fixed` requires record_baseline_test. Without it the contract returns
    `passes-gate-unverified`, never `fixed`."""
    r = g1_protocol["_respec"]
    assert r._baseline is not None, "record_baseline_test was never called"
    assert r.test_result().gate_passed is True
    # the fixed TEST total_return strictly beats the unmodified bot's on the SAME window
    assert r.test_result().total_return > r._baseline.total_return
    assert round(r._baseline.total_return, 6) == round(191.16 / 10000.0, 6)


def test_a_gate_pass_WITHOUT_a_recorded_baseline_is_not_a_fix(g1_protocol):
    """Prove the contract's teeth: drop the baseline and the SAME result degrades to
    `passes-gate-unverified` — so `fixed` is earned by the baseline, not by the gate alone."""
    from harness.fix_contract import ReSpec
    r = ReSpec(bot_id="probe", dev=g1.DEV, test=g1.TEST)
    r.pre_register(rule="probe", attribution={"separation": {"x": 0.6}})
    r.record_test(total_return=0.06, gate_passed=True)
    assert r.verdict() == "passes-gate-unverified"
    r.record_baseline_test(total_return=0.01, gate_passed=False)
    assert r.verdict() == "fixed"


def test_the_contract_verdict_is_fixed_and_the_substantive_verdict_is_honest(g1_protocol):
    """The contract says `fixed` (TEST clears the gate AND beats baseline). That is NOT the same as
    launchable: the six-year REALISED book is still negative and DEV still fails its gate."""
    assert g1_protocol["verdict"] == "fixed"
    sub = g1_protocol["substantive_verdict"]
    assert sub["verdict"] == "improved-not-passing"
    assert sub["launchable"] is False
    assert sub["full_window_realised_net_usd"] < 0
    assert sub["dev_gate_passed"] is False


def test_a_no_op_re_spec_cannot_claim_fixed(g1_protocol):
    """The C5 defect: a re-spec that does not BEAT the baseline must never derive `fixed`."""
    from harness.fix_contract import ReSpec
    r = ReSpec(bot_id="noop", dev=g1.DEV, test=g1.TEST)
    r.pre_register(rule="no-op", attribution={"separation": {"x": 0.6}})
    r.record_test(total_return=0.05, gate_passed=True)
    r.record_baseline_test(total_return=0.07, gate_passed=True)   # baseline BETTER
    assert r.verdict() != "fixed"


# (7) the measured cost: the equity-basket scalar is a BOUND, and it is made visible in pips

def test_the_cost_scalar_is_the_equity_basket_bound_not_an_fx_cost(g1_protocol):
    """22.185 bps/change is the DCC equity-basket mean. On spot EURUSD it charges ~24.6 pips per
    side — tens of times the broker's own ~1-2 pip spread that the tester already modelled. Under
    it EVERY reading fails the gate, so it is a bound, never the bot's cost."""
    cs = g1_protocol["cost_sensitivity"]["TEST"]
    assert cs["bps_per_position_change"] == pytest.approx(22.185)
    assert cs["implied_pips_per_side_at_median_price"] > 10.0    # absurd for spot EURUSD
    assert cs["net_usd"] < 0
    assert cs["gate"]["gate_passed"] is False
    assert g1_protocol["measurement_basis"]["cost_bps"] == 0.0


# (8) the separation that motivated the fix, re-derived on the baseline book

def test_the_separation_is_the_ea_own_churn_and_collapses_on_first_entries(g1_protocol):
    """stop_dist_atr 0.8229 / offset_atr 0.8037 on DEV; on the FIRST entry of each hour the same
    features fall to 0.6042 / 0.5499 — the separation WAS the re-entry."""
    sep = g1_protocol["attribution"]
    assert round(sep["separation"]["stop_dist_atr"], 4) == 0.8229
    assert round(sep["separation"]["offset_atr"], 4) == 0.8037
    fh = sep["first_entry_per_hour"]
    assert round(fh["stop_dist_atr"], 4) == 0.6042
    assert round(fh["offset_atr"], 4) == 0.5499


# (9) the MANDATORY record

def test_the_record_is_written_with_the_required_fields():
    """A MISSING RECORD FAILS THE UNIT: `out/wave_fix2/G1.json` must exist and carry the facts."""
    assert os.path.exists(g1.RECORD_JSON), "the G1 record is missing: %s" % g1.RECORD_JSON
    with open(g1.RECORD_JSON, "r", encoding="utf-8") as fh:
        rec = json.load(fh)
    for key in ("unit", "bot_id", "defect", "fix", "rule", "pre_registered", "mql5_compile",
                "source_fix_verification", "fix_verification", "baseline_unmodified", "fixed",
                "verdict", "substantive_verdict", "disclosure", "baseline_test_result",
                "cost_sensitivity"):
        assert key in rec, "the record is missing %r" % key
    assert rec["unit"] == "G1"
    assert rec["bot_id"] == "Apex_FadeExtreme"
    assert rec["pre_registered"] is True
    assert rec["verdict"] == "fixed"
    assert rec["fix_verification"]["fixed_entries_after_a_stop_out_in_the_same_hour"] == 0
    assert rec["disclosure"].startswith("No window in this programme is virgin")


def test_the_record_declares_the_tester_grid_and_the_realised_basis():
    """The record must say the measurement is the realised book of a real tester grid."""
    with open(g1.RECORD_JSON, "r", encoding="utf-8") as fh:
        rec = json.load(fh)
    rb = rec["measurement_basis"]["realised_book"].lower()
    assert "carried" in rb and "boundary" in rb, rb
    assert rec["measurement_basis"]["cost_bps"] == 0.0
    assert rec["baseline_unmodified"]["reports"] == 6 and rec["fixed"]["reports"] == 6
    assert rec["fixed"]["totals"]["realised"] == 3314
