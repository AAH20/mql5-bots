"""Pin R66 (WAVE_EVOLVING_ALPHA): the ensemble-size ladder — selection or diversification?

These tests READ the delivered record and never write one. They pin: the declared policy set;
that the four R65 reproduction rows match the stored R65 record; that the value-added rule
recomputes for all five new designs; that the ladder is the declared k = 1,2,3,5,9,18; that
the no-selection control (k = 18, every cell) is recorded as unchanging; and the recorded
diversification reading.
"""
import json
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REC = os.path.join(ROOT, "out", "wave_params", "R66_walk_forward_ensemble.json")
R65 = os.path.join(ROOT, "out", "wave_params", "R65_walk_forward_policies.json")

NEW_ADAPTIVE = ("top2_b1_w3", "top3_b1_w3", "top5_b1_w3", "top9_b1_w3", "top18_b1_w3")
REPRO = ("static", "tr_b3_w3", "tr_b1_w3", "top3_b3_w3")
POLICIES = REPRO + NEW_ADAPTIVE
LADDER_K = (1, 2, 3, 5, 9, 18)
SHARPE_GAIN_MIN = 0.10
CALMAR_RETENTION_MIN = 0.95

pytestmark = pytest.mark.skipif(not os.path.exists(REC), reason="R66 record not present")


def _load(path=None):
    with open(path or REC) as fh:
        return json.load(fh)


def test_the_declared_policy_set_and_ladder_are_the_recorded_set():
    d = _load()
    assert sorted(d["policies"]) == sorted(POLICIES)
    assert sorted(d["comparisons"]) == sorted(NEW_ADAPTIVE)
    assert d["declared"]["ladder_k"] == list(LADDER_K)
    assert d["n_trials_declared"] == {"new_adaptive_designs": 5, "reproduction_policies": 4,
                                      "ladder_k": list(LADDER_K), "cells_per_instrument": 18,
                                      "instruments": 3}
    assert sorted(d["reading"]["sharpe_by_k"]) == sorted(str(k) for k in LADDER_K)


def test_the_four_reproduction_rows_match_the_stored_r65_record():
    d = _load()
    assert d["reproduction"]["match"] is True
    assert d["reproduction"]["mismatches"] == []
    assert d["reproduction"]["stored_record"] == "out/wave_params/R65_walk_forward_policies.json"
    r65 = _load(R65)
    for name in REPRO:
        for field in ("years", "total_return_pct", "cagr_pct", "vol_pct", "sharpe",
                      "max_drawdown_pct", "calmar"):
            assert d["policies"][name]["book"][field] == pytest.approx(
                r65["policies"][name]["book"][field], rel=1e-9), (name, field)


def test_the_value_added_rule_recomputes_and_the_verdict_agrees():
    d = _load()
    s = d["policies"]["static"]["book"]
    for name in NEW_ADAPTIVE:
        a = d["policies"][name]["book"]
        c = d["comparisons"][name]
        sh = a["sharpe"] - s["sharpe"]
        cal = a["calmar"] / s["calmar"]
        assert c["sharpe_delta"] == pytest.approx(sh, rel=1e-12)
        assert c["calmar_ratio"] == pytest.approx(cal, rel=1e-12)
        assert c["adds_value_by_the_rule"] is bool(
            sh >= SHARPE_GAIN_MIN and cal >= CALMAR_RETENTION_MIN)
        assert c["k"] == d["n_trials_declared"]["ladder_k"][
            NEW_ADAPTIVE.index(name) + 1]
    # this run: 5 of 5 new declared designs clear the rule, and the verdict says so
    assert all(d["comparisons"][n]["adds_value_by_the_rule"] for n in NEW_ADAPTIVE)
    assert "5 of 5 new declared designs add value" in d["verdict"]


def test_the_ladder_is_the_declared_k_values_and_vol_falls_with_k():
    d = _load()
    rows = d["ladder"]
    assert [r["k"] for r in rows] == list(LADDER_K)
    vols = [r["vol_pct"] for r in rows]
    assert all(vols[i] > vols[i + 1] for i in range(len(vols) - 1))
    assert d["reading"]["vol_strictly_decreasing_in_k"] is True
    assert d["reading"]["selection_or_diversification"] == "diversification"
    assert d["reading"]["best_sharpe_k"] == 18
    assert d["reading"]["best_sharpe_policy"] == "top18_b1_w3"
    # every ladder row must agree with the policy block it points at
    for r in rows:
        b = d["policies"][r["policy"]]["book"]
        assert r["sharpe"] == pytest.approx(b["sharpe"], rel=1e-12)
        assert r["vol_pct"] == pytest.approx(b["vol_pct"], rel=1e-12)
        assert r["calmar"] == pytest.approx(b["calmar"], rel=1e-12)


def test_the_no_selection_control_holds_every_cell_and_never_changes():
    d = _load()
    for sym in ("EURUSD", "GBPUSD", "USDCHF"):
        blocks = d["policies"]["top18_b1_w3"]["chosen"][sym]
        assert len(blocks) == 25 and all(len(b["cells"]) == 18 for b in blocks)
        beh = d["policies"]["top18_b1_w3"]["adaptation_behaviour"][sym]
        assert beh == {"blocks": 25, "distinct_choices": 1, "changed_blocks": 0}
        for name, k in zip(("top2_b1_w3", "top3_b1_w3", "top5_b1_w3", "top9_b1_w3"),
                           (2, 3, 5, 9)):
            blocks = d["policies"][name]["chosen"][sym]
            assert len(blocks) == 25 and all(len(b["cells"]) == k for b in blocks)
        # the two block-3 reproduction rows hold 9 blocks per symbol
        for name in ("tr_b3_w3", "top3_b3_w3"):
            assert len(d["policies"][name]["chosen"][sym]) == 9


def test_the_paired_annual_difference_is_recorded_with_se_and_t():
    d = _load()
    for name in NEW_ADAPTIVE:
        pd = d["comparisons"][name]["paired_annual_difference"]
        assert pd["n"] == 25 and pd["se"] is not None and pd["se"] > 0
        if pd["t"] is not None:
            assert pd["t"] == pytest.approx(pd["mean"] / pd["se"], rel=1e-9)
