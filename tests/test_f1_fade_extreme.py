"""F1 — `Apex_FadeExtreme`: why the DEV and TEST windows DISAGREE.

THE QUESTION
------------
The K3-fixed realised book is +366.79 over six years and beats buy-and-hold on TEST by +9.24 pp
with the TEST gate PASSING — but DEV fails (1/4 years, -232.73).  This unit explains the
disagreement.  It tunes nothing and modifies no ``.mq5``.

THE ANSWER (asserted below, not restated from prose)
----------------------------------------------------
The positive years are exactly the LAST THREE (2022-2024).  The DEV/TEST boundary (2022/2023) cuts
that winning run 1/3 vs 2/3, and DEV also carries the whole three-year losing run (2019-2021), so
DEV is 1/4 and TEST 2/2.  With only 3 of 6 years positive and TEST requiring 2/2, EVERY
TEST-passing placement of the boundary leaves DEV at 1/4 — the disagreement is FORCED by the gate's
year-count clause.  The window difference is NOT statistically significant (permutation p = 0.11),
and neither window is large enough to resolve the bot's ~zero edge.

Every assertion below is a MEASUREMENT over the Strategy Tester report grids (the K3, pre-K3/G1 and
unmodified grids — same EA inputs, same history, same windows), over the real EURUSD ``.hcc``
history, or over the frozen arithmetic — never a restatement of prose.

DISCLOSURE (required): no window in this programme is virgin.  Both DEV and TEST were read by
earlier waves, and TEST is only two years.  The protocol is a discipline, not a claim of clean data.
"""
from __future__ import annotations

import json
import os

import pytest

from mql5bots.respec import fade_extreme as fx
from mql5bots.respec import f1_fade_extreme as f1
from mql5bots.respec import k3_fade_extreme as k3


# --------------------------------------------------------------------------- fixtures

@pytest.fixture(scope="module")
def real():
    """The K3-fixed REALISED book — loaded once for the whole module."""
    trades, join = fx.load_all_trades(f1.K3_GLOB)
    return {"trades": [t for t in trades if t.realised], "join": join}


@pytest.fixture(scope="module")
def bars():
    return fx.load_h1_bars()


@pytest.fixture(scope="module")
def year_net(real):
    return {y: sum(t.pnl for t in real["trades"] if t.year == y) for y in fx.YEARS}


@pytest.fixture(scope="module")
def record():
    assert os.path.exists(f1.RECORD_JSON), "a missing record FAILS the unit"
    with open(f1.RECORD_JSON, "r", encoding="utf-8") as fh:
        return json.load(fh)


# --------------------------------------------------------------------------- synthetic probes

def test_year_gate_matches_the_frozen_rule():
    """The year clause is >= ceil(n * 4/6): 3 of 4, and 2 of 2."""
    yn = {2019: -1.0, 2020: -1.0, 2021: -1.0, 2022: 1.0, 2023: 1.0, 2024: 1.0}
    dev = f1._year_gate([2019, 2020, 2021, 2022], yn)
    test = f1._year_gate([2023, 2024], yn)
    assert (dev["positive"], dev["required"], dev["passed"]) == (1, 3, False)
    assert (test["positive"], test["required"], test["passed"]) == (2, 2, True)


def test_split_enumeration_on_a_synthetic_three_positive_book():
    """Three contiguous positive years + a TEST that takes two of them => DEV is forced to 1/4."""
    yn = {2019: -1.0, 2020: -1.0, 2021: -1.0, 2022: 1.0, 2023: 1.0, 2024: 1.0}
    out = f1.split_enumeration(yn)
    assert out["n_splits"] == 15
    assert out["splits_with_test_pass"] == 3
    assert out["splits_with_dev_fail_and_test_pass"] == 3   # every TEST-passing split fails DEV


# --------------------------------------------------------------------------- the grid

def test_the_grid_is_complete(real):
    """A NO REPORT year is a crashed tester run, never a losing year — so all six must be present."""
    assert len(real["trades"]) == 2674
    assert real["join"]["exit_deals"] == 2679
    assert len({t.year for t in real["trades"]}) == 6


def test_the_two_windows_reproduce_the_disagreement(real, bars):
    dev = f1.window_summary(real["trades"], fx.DEV, bars)
    test = f1.window_summary(real["trades"], fx.TEST, bars)
    assert dev["realised_net_usd"] == pytest.approx(-232.73, abs=0.01)
    assert (dev["positive_years"], dev["years"], dev["years_required"]) == (1, 4, 3)
    assert dev["gate_passed"] is False
    assert test["realised_net_usd"] == pytest.approx(599.52, abs=0.01)
    assert (test["positive_years"], test["years"], test["years_required"]) == (2, 2, 2)
    assert test["gate_passed"] is True


def test_both_windows_beat_buy_and_hold(real, bars):
    """The disagreement is NOT a loss to the alternative — the bot beats buy-and-hold in BOTH."""
    dev = f1.window_summary(real["trades"], fx.DEV, bars)
    test = f1.window_summary(real["trades"], fx.TEST, bars)
    assert dev["gap_vs_buy_and_hold_pp"] > 0
    assert test["gap_vs_buy_and_hold_pp"] == pytest.approx(9.24, abs=0.05)


# --------------------------------------------------------------------------- the sign structure

def test_positive_years_are_exactly_the_last_three(year_net):
    ss = f1.sign_structure(year_net)
    assert ss["positive_years"] == [2022, 2023, 2024]
    assert ss["negative_years"] == [2019, 2020, 2021]
    assert ss["n_runs"] == 2
    assert [r["length"] for r in ss["runs"]] == [3, 3]


def test_the_boundary_cuts_the_winning_run(year_net):
    """2022 AND 2023 are both positive — the boundary is INSIDE the winning run, not a sign flip."""
    ss = f1.sign_structure(year_net)
    assert ss["boundary_2022_2023"]["sign_flips_at_the_boundary"] is False
    assert ss["boundary_2022_2023"]["boundary_falls_inside_the_winning_run"] is True
    assert ss["dev_positive_years"] == [2022]
    assert ss["test_positive_years"] == [2023, 2024]


def test_the_split_enumeration_forces_the_disagreement(year_net):
    out = f1.split_enumeration(year_net)
    assert out["n_splits"] == 15
    assert out["splits_with_test_pass"] == 3
    assert out["splits_with_dev_fail_and_test_pass"] == 3


# --------------------------------------------------------------------------- significance

def test_the_window_difference_is_not_significant(real, record):
    """The permutation p-value is above 0.05 — the difference is consistent with one book."""
    assert record["permutation_test"]["p_value"] > 0.05
    assert record["permutation_test"]["significant_at_5pct"] is False
    # a fresh small-draw permutation agrees it is not significant
    small = f1.permutation_test(real["trades"], draws=1500)
    assert small["p_value"] > 0.05


def test_permutation_is_deterministic(real):
    a = f1.permutation_test(real["trades"], draws=400)
    b = f1.permutation_test(real["trades"], draws=400)
    assert a["p_value"] == b["p_value"]


def test_both_window_means_straddle_zero(real, bars):
    dev = f1.window_summary(real["trades"], fx.DEV, bars)
    test = f1.window_summary(real["trades"], fx.TEST, bars)
    assert -1.5 < dev["t_stat_vs_zero"] < 0.0        # DEV mean within ~1.5 sigma of zero
    assert 0.0 < test["t_stat_vs_zero"] < 2.0        # TEST mean within ~2 sigma of zero


def test_the_year_sign_is_a_coin_flip(year_net):
    ss = f1.sign_structure(year_net)
    assert abs(ss["mean_yearly_sigmas_from_zero"]) < 0.5


def test_the_window_is_underpowered(real):
    p = f1.power_calculation(real["trades"])
    assert p["trades_per_window_for_2_sigma"] > 2 * p["test_window_trades"]
    assert p["test_window_trades"] == 957


def test_year_bootstrap_reproduces_the_disagreement_often(year_net):
    b = f1.year_bootstrap(year_net, draws=4000)
    assert 0.15 < b["p_test_gate_passes"] < 0.40
    assert b["p_dev_fails_and_test_passes"] > 0.10


# --------------------------------------------------------------------------- the candidates

def test_the_regime_does_not_separate_the_years(real, bars, year_net):
    """The winning years are NOT the mean-reverting years — 2023 (the best year) is the MOST
    trending by VR(24) and the only year with non-negative lag-1 autocorrelation."""
    reg = f1.regime_indicators(bars)
    rp = f1.regime_vs_pnl(year_net, reg)
    assert reg["per_year"][2023]["vr24"] > 1.0
    assert reg["per_year"][2023]["vr24"] == max(v["vr24"] for v in reg["per_year"].values())
    assert reg["per_year"][2023]["lag1_ac"] >= 0.0
    # the winning years are the HIGHER-volatility years -- the wrong direction for a fade
    assert rp["means"]["sd_ret_bp"]["winning_years_mean"] > \
        rp["means"]["sd_ret_bp"]["losing_years_mean"]


def test_the_recorded_spread_is_flat_while_the_implied_spread_moves(record):
    """A cost change would move the recorded and implied spreads together.  They do not move
    together: the recorded spread is flat (a fraction of a pip) and the implied spread varies by
    pips — the variation is the signal, not the cost."""
    sv = record["spread_vs_volatility"]
    assert sv["recorded_spread_range_pips"] < 0.6
    assert sv["implied_spread_range_pips"] > 3.0
    y19 = sv["per_year"]["2019"]
    y20 = sv["per_year"]["2020"]
    assert y19["recorded_mean_spread_pips"] > y20["recorded_mean_spread_pips"]   # recorded: 19>20
    assert y19["implied_spread_pips"] < y20["implied_spread_pips"]               # implied:  19<20


def test_one_year_is_the_dev_shortfall(real, year_net, bars):
    """Drop the single adverse year (2020) and DEV's net is POSITIVE."""
    dev = f1.window_summary(real["trades"], fx.DEV, bars)
    assert dev["realised_net_usd"] < 0
    assert dev["realised_net_usd"] - year_net[2020] > 0


def test_one_year_is_ninety_percent_of_test(real, bars):
    test = f1.window_summary(real["trades"], fx.TEST, bars)
    assert test["best_year"] == 2023
    assert test["best_year_share_of_window_net"] == pytest.approx(0.90, abs=0.01)


# --------------------------------------------------------------------------- the answer + record

def test_the_answer_is_a_window_artefact(record):
    a = record["answer"]
    assert a["verdict"] == "window-artefact over a coin-flip book"
    assert a["is_a_window_artefact"] is True
    assert a["is_a_persistent_regime_difference"] is False
    assert a["is_a_coin_flip_near_break_even"] is True
    assert a["is_a_fixable_structural_defect"] is False
    assert a["evidence"]["positive_years"] == [2022, 2023, 2024]


def test_the_controls_show_the_same_pattern_one_wave_earlier(record):
    c = record["controls_same_question_earlier_waves"]
    # pre-K3 (G1-fixed): also DEV-fail / TEST-pass
    assert c["pre_k3_g1_fixed"]["dev_fails_and_test_passes"] is True
    # unmodified: failed BOTH gates
    assert c["original_unmodified"]["dev_fails_and_test_passes"] is False
    assert c["original_unmodified"]["test_gate"]["passed"] is False


def test_the_unit_modifies_nothing_and_the_fixes_are_intact(record):
    assert record["unchanged"] is True
    sv = k3.verify_source_fix()
    assert sv["g1_block_preserved"] is True     # the G1 fix must not be reverted
    assert sv["k3_fix_present"] is True         # the K3 fix must not be reverted
    assert record["frozen_fixes"]["source_check"]["k3_fix_present"] is True


def test_the_unchanged_ea_still_compiles(record):
    assert "Result: 0 errors" in record["mql5_compile_result"]


def test_the_record_is_faithful_and_complete(record, real):
    assert record["unit"] == "F1" and record["bot_id"] == "Apex_FadeExtreme"
    for key in ("answer", "window_summary", "per_year_diagnostics", "sign_structure",
                "split_enumeration", "permutation_test", "year_bootstrap", "power_calculation",
                "regime_indicators", "regime_vs_pnl", "spread_vs_volatility",
                "controls_same_question_earlier_waves", "disclosure", "owner_files",
                "mql5_compile_result", "frozen_fixes", "test_suite"):
        assert key in record, "record is missing %s" % key
    assert record["window_summary"]["dev"]["realised_net_usd"] == pytest.approx(-232.73, abs=0.01)
    assert record["window_summary"]["test"]["realised_net_usd"] == pytest.approx(599.52, abs=0.01)
    assert record["measurement_basis"]["cost_bps"] == 0.0


def test_the_record_owner_files_are_this_unit(record):
    assert record["owner_files"] == [
        "mql5/Apex_FadeExtreme.mq5 (UNCHANGED)",
        "src/mql5bots/respec/f1_fade_extreme.py",
        "docs/FIX_FadeExtreme_windows.md",
        "tests/test_f1_fade_extreme.py",
        "out/wave_system/F1.json",
    ]


def test_the_disclosure_states_no_window_is_virgin(record):
    assert "virgin" in record["disclosure"].lower()
    assert "two years" in record["disclosure"].lower()
