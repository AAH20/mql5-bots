"""Pin the WAVE_PARAMS records: the requirement, the ceiling, and the DCC inverse.

These tests READ delivered records and never write one. They exist so the load-bearing numbers
in `docs/WAVE_PARAMS_VERDICT.md` cannot drift away from the data behind them, and so a later
change to the cost model, the sweep grid or the deflator surfaces here instead of in a document.
"""
import json
import os

import pytest

from mql5bots.loop.deflator import deflated_sharpe_probability

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R1 = os.path.join(ROOT, "out", "wave_params", "R1_required.json")
R2 = os.path.join(ROOT, "out", "wave_params", "R2_ceiling.json")
R3D = os.path.join(ROOT, "out", "wave_params", "R3_dcc_required.json")


def _load(path):
    with open(path) as fh:
        return json.load(fh)


requires_r1 = pytest.mark.skipif(not os.path.exists(R1), reason="R1 not present")
requires_r2 = pytest.mark.skipif(not os.path.exists(R2), reason="R2 not present")
requires_r3d = pytest.mark.skipif(not os.path.exists(R3D), reason="R3D not present")


@requires_r1
def test_the_requirement_is_the_round_trip_cost_not_the_per_leg_cost():
    d = _load(R1)
    assert d["required_gross_edge_bps_per_round_trip"] == pytest.approx(44.37)
    assert d["required_gross_edge_bps_per_round_trip"] == pytest.approx(
        2 * d["cost_model_bps_per_leg"])


@requires_r1
def test_the_fleet_ceiling_is_the_highest_measured_edge_and_the_gap_is_a_multiple():
    d = _load(R1)
    c = d["ceiling_observed"]
    assert c["bot"] == "Apex_VolExpansion"
    assert c["gross_edge_bps_per_round_trip"] == pytest.approx(4.2796)
    assert c["gap_multiple_vs_required"] == pytest.approx(44.37 / 4.2796, rel=1e-6)


@requires_r1
def test_an_empty_book_stays_none_everywhere():
    b = _load(R1)["per_bot"]["Apex_QuoteLadder"]
    assert b["measured"]["trades"] == 0
    for field in ("gross_edge_bps_per_round_trip", "cost_usd_per_trade"):
        assert b["measured"][field] is None
    for field in ("break_even_cost_bps_per_leg", "win_rate", "payoff_ratio", "trade_budget"):
        assert b["required"][field] is None


@requires_r1
def test_a_negative_gross_edge_admits_no_break_even_win_rate():
    d = _load(R1)["per_bot"]
    for bot in ("Apex_FadeExtreme", "Apex_SessionBreak"):
        assert d[bot]["measured"]["gross_edge_bps_per_round_trip"] < 0
        assert d[bot]["required"]["win_rate"] is None      # no probability clears it


@requires_r2
def test_no_swept_cell_reaches_the_two_leg_requirement():
    d = _load(R2)
    assert d["cells_clearing_two_legs"] == 0


@requires_r2
def test_the_one_cell_that_clears_the_one_leg_reading_is_carried_by_a_single_trade():
    d = _load(R2)
    best = d["best_cell"]
    assert best["trades"] < 20
    detail = d["clearing_cells_detail"][0]
    assert detail["biggest_share_of_gross"] > 0.9        # one trade is >90% of the gross
    # and with that trade removed the edge no longer clears even the one-leg reading
    assert detail["mean_without_the_biggest_usd"] < detail["mean_usd"] / 5.0


@requires_r3d
def test_every_dcc_required_sharpe_is_the_0_97_contour_of_its_own_statistic():
    d = _load(R3D)
    assert len(d["rows"]) == 8
    for r in d["rows"]:
        assert r["required_per_period_sharpe_for_0_97"] is not None
        phi = deflated_sharpe_probability(
            r["required_per_period_sharpe_for_0_97"],
            n_trials=r["n_trials"],
            trial_sharpe_variance=_trial_var(r),
            sample_length=r["n_observations"],
            skew=_skew(r), kurtosis=_kurt(r))
        assert phi == pytest.approx(0.97, abs=1e-5)


def _basis(cluster):
    with open(os.path.join(ROOT, "out", "wave_rebase", "R3.json")) as fh:
        src = json.load(fh)
    for s in src["signals"]:
        if s["cluster"] == cluster:
            return s["deflation_declared_basis"]
    raise AssertionError("cluster not in R3: %s" % cluster)


def _trial_var(r):
    return _basis(r["cluster"])["trial_sharpe_variance"]


def _skew(r):
    return _basis(r["cluster"])["skew"]


def _kurt(r):
    return _basis(r["cluster"])["raw_kurtosis"]
