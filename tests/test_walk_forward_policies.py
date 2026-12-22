"""Pin R65 (WAVE_EVOLVING_ALPHA): does ANY declared adaptive walk-forward policy add value?

These tests READ the delivered record and never write one. They exist so the five declared
adaptive policy variants, the unchanged R25 value-added rule and the recorded verdict cannot
drift from the data behind them, and so the R25 drift finding (the stored record predates a
change to entry_controls.py) is carried by an assertion rather than by prose.
"""
import json
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REC = os.path.join(ROOT, "out", "wave_params", "R65_walk_forward_policies.json")
R25 = os.path.join(ROOT, "out", "wave_params", "R25_walk_forward.json")

NEW_ADAPTIVE = (
    "tr_b1_w3", "sharpe_b3_w3", "calmar_b3_w3", "hysteresis10_b3_w3", "top3_b3_w3",
)
POLICIES = ("static", "tr_b3_w3") + NEW_ADAPTIVE
SHARPE_GAIN_MIN = 0.10
CALMAR_RETENTION_MIN = 0.95

pytestmark = pytest.mark.skipif(not os.path.exists(REC), reason="R65 record not present")


def _load(path=None):
    with open(path or REC) as fh:
        return json.load(fh)


def test_the_declared_policy_set_is_the_recorded_set():
    d = _load()
    assert sorted(d["policies"]) == sorted(POLICIES)
    assert sorted(d["comparisons"]) == sorted(NEW_ADAPTIVE)
    assert d["declared"]["new_adaptive_variants"] == list(NEW_ADAPTIVE)
    assert d["n_trials_declared"] == {"new_adaptive_designs": 5, "reproduction_policies": 2,
                                      "cells_per_instrument": 18, "instruments": 3}


def test_every_policy_has_a_25_year_book_and_the_three_instrument_books():
    d = _load()
    for name in POLICIES:
        p = d["policies"][name]
        assert p["book"]["years"] == 25
        assert sorted(p["instruments"]) == ["EURUSD", "GBPUSD", "USDCHF"]
        # the book's CAGR must re-derive from its own total return and year count
        total = p["book"]["total_return_pct"] / 100.0
        assert ((1.0 + total) ** (1.0 / 25) - 1.0) * 100.0 == pytest.approx(p["book"]["cagr_pct"],
                                                                            rel=1e-9)
        if p["book"].get("max_drawdown_pct"):
            assert p["book"]["calmar"] == pytest.approx(
                p["book"]["cagr_pct"] / p["book"]["max_drawdown_pct"], rel=1e-12)


def test_the_r25_value_added_rule_recomputes_for_every_new_design():
    d = _load()
    s = d["policies"]["static"]["book"]
    flagged = 0
    for name in NEW_ADAPTIVE:
        a = d["policies"][name]["book"]
        c = d["comparisons"][name]
        sh_delta = a["sharpe"] - s["sharpe"]
        cal_ratio = a["calmar"] / s["calmar"]
        assert c["sharpe_delta"] == pytest.approx(sh_delta, rel=1e-12)
        assert c["calmar_ratio"] == pytest.approx(cal_ratio, rel=1e-12)
        expected = bool(sh_delta >= SHARPE_GAIN_MIN and cal_ratio >= CALMAR_RETENTION_MIN)
        assert c["adds_value_by_the_rule"] is expected
        flagged += int(expected)
    # the recorded verdict must agree with the count (this run: 0 of 5)
    assert flagged == 0
    assert "0 of 5 new declared adaptive designs add value" in d["verdict"]


def test_the_r25_adaptive_reproduction_and_the_drift_are_recorded_not_hidden():
    d = _load()
    rep = d["reproduction"]
    assert rep["stored_record"] == "out/wave_params/R25_walk_forward.json"
    assert "static.sharpe" in rep["fields_checked"]
    if rep["match"]:
        assert rep["mismatches"] == []
    else:
        fields = {m["field"] for m in rep["mismatches"]}
        assert "static.total_return_pct" in fields
        assert "entry_controls" in rep["diagnosis"]
        assert os.path.exists(R25)
        stored = _load(R25)
        # the mismatch is against the STORED record, which this rung never edited
        for m in rep["mismatches"]:
            pol, field = m["field"].split(".", 1)
            src = stored["policies"]["static" if pol == "static" else "adaptive"]["book"]
            assert m["stored_R25"] == pytest.approx(src[field], rel=1e-12)


def test_the_ensemble_holds_three_cells_and_the_single_cell_policies_hold_one():
    d = _load()
    for sym in ("EURUSD", "GBPUSD", "USDCHF"):
        blocks = d["policies"]["top3_b3_w3"]["chosen"][sym]
        assert len(blocks) == 9 and all(len(b["cells"]) == 3 for b in blocks)
        for name in ("tr_b3_w3", "sharpe_b3_w3", "calmar_b3_w3", "hysteresis10_b3_w3"):
            blocks = d["policies"][name]["chosen"][sym]
            assert len(blocks) == 9 and all(len(b["cells"]) == 1 for b in blocks)
        assert len(d["policies"]["static"]["chosen"][sym]) == 1
        assert len(d["policies"]["tr_b1_w3"]["chosen"][sym]) == 25


def test_the_paired_annual_difference_is_present_with_its_se_and_t():
    d = _load()
    for name in NEW_ADAPTIVE:
        pd = d["comparisons"][name]["paired_annual_difference"]
        assert pd["n"] == 25
        assert pd["se"] is not None and pd["se"] > 0
        assert pd["t"] == pytest.approx(pd["mean"] / pd["se"], rel=1e-9)
