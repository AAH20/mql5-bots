"""Tests for WAVE_SHAPE unit S2 -- cross-sectional relative value (48 symbols, market-neutral).

WRITTEN BEFORE THE MODULE. The first run of this file is against a STUB, so the first failures are
ASSERTIONS about behaviour the module does not yet have -- never an ImportError.

WHAT IS BEING TESTED
--------------------
1. THE RANKING DEFINITION, IN WORDS AND AS CODE. What is ranked (the instruments of the corpus),
   over what window (a declared trailing lookback), and how the book is formed (equal long the top
   ``n_side``, equal short the bottom ``n_side``, dollar-neutral, gross 1.0, executed one session
   late). The synthetic-panel tests pin the arithmetic by hand; the corpus tests pin that the same
   code path runs on the real 48-symbol panel.
2. THE BENCHMARKS. The primary benchmark is CASH -- declared as a module constant BEFORE any
   evaluation, because the book is market-neutral. BOTH benchmarks are reported on every candidate:
   the primary (cash) and the equal-weight buy-and-hold of the same universe on the identical axis.
3. THE GATE, UNCHANGED. ``tools.eval_runner.gate_checks`` -- imported, not rebuilt. A missing input
   fails and is NAMED; ``None`` is NOT MEASURED, never 0.
4. THE REGISTRY. ``n_trials`` is DERIVED (``registry.n_trials()``) and the declared trial family
   grows it, so the deflated-Sharpe bar moves with the family.
5. THE DETECTOR. The parameter region is declared BEFORE the evaluation, and the candidate is
   admitted on its citation and its declared change.
6. WIRED, NOT REBUILT. PBO, the deflated Sharpe, CPCV and purged K-fold are ``signalterm``'s own
   implementations (the adapter pattern ``dccsignals/validation.py`` uses).
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (os.path.join(ROOT, "src"), ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from mql5bots.shape import cross_sectional as xs            # noqa: E402


# --------------------------------------------------------------------------- synthetic panels

def _dates(n: int):
    d0 = _dt.date(2020, 1, 1)
    return [(d0 + _dt.timedelta(days=i)).isoformat() for i in range(n)]


def _panel(closes_by_symbol, dates):
    return {sym: {dates[i]: float(closes[i]) for i in range(len(dates))}
            for sym, closes in closes_by_symbol.items()}


def _two_name_panel():
    """A hand-computable panel: A compounds +10%/session, B compounds -1%/session.

    With ``lookback=1`` the rank at any date is A above B, so the book is long A (+0.5) and short B
    (-0.5) -- dollar-neutral, gross 1.0 -- and every session's arithmetic is checkable by hand.
    """
    dates = _dates(5)
    a = [100.0 * (1.10 ** i) for i in range(5)]
    b = [100.0 * (0.99 ** i) for i in range(5)]
    return _panel({"AAA": a, "BBB": b}, dates), dates


# --------------------------------------------------------------------------- 1. the definition

def test_module_states_the_ranking_definition_in_words():
    doc = xs.__doc__ or ""
    low = doc.lower()
    assert "rank" in low, "the module must state WHAT is ranked, in words"
    assert "lookback" in low, "the module must state the window the ranking uses, in words"
    assert "market-neutral" in low or "market neutral" in low, \
        "the module must state that the exposure is market-neutral, in words"
    assert "cash" in low, "the module must name the primary benchmark, in words"


def test_primary_benchmark_is_cash_and_declared_as_a_constant():
    assert xs.PRIMARY_BENCHMARK == "cash"


def test_the_secondary_benchmark_is_the_same_universe_buy_and_hold():
    assert xs.SECONDARY_BENCHMARK
    assert xs.SECONDARY_BENCHMARK != xs.PRIMARY_BENCHMARK
    assert "buyhold" in xs.SECONDARY_BENCHMARK.replace("_", "").replace("-", "").lower()


def test_the_benchmark_is_declared_before_the_evaluation():
    assert xs.BENCHMARK_DECLARED_AT == xs.DECLARED_AT
    assert xs.DECLARED_AT < xs.EVALUATED_AT, \
        "the declaration must precede the evaluation instant, structurally"


def test_source_promises_no_positive_result():
    path = os.path.join(ROOT, "src", "mql5bots", "shape", "cross_sectional.py")
    with open(path, encoding="utf-8") as fh:
        text = fh.read().lower()
    for word in ("ensure", "guarantee", "guarantees", "absolute alpha"):
        assert not re.search(r"\b%s\b" % re.escape(word), text), \
            "the module must not promise a result (%r)" % (word,)


# --------------------------------------------------------------------------- 2. the ranking

def test_union_axis_is_the_sorted_union_of_the_symbols_dates():
    prices = {"AAA": {"2020-01-01": 1.0, "2020-01-03": 3.0},
              "BBB": {"2020-01-02": 2.0, "2020-01-03": 3.0}}
    assert xs.union_axis(prices) == ["2020-01-01", "2020-01-02", "2020-01-03"]


def test_ranks_are_ordered_by_trailing_return_descending():
    prices, dates = _two_name_panel()
    ranked = xs.ranks(prices, dates, 2, lookback=1)
    assert [sym for sym, _ in ranked] == ["AAA", "BBB"]
    assert ranked[0][1] > ranked[1][1]


def test_ranks_require_a_full_lookback_and_drop_a_short_history():
    prices, dates = _two_name_panel()
    assert xs.ranks(prices, dates, 0, lookback=1) == []
    prices["CCC"] = {dates[0]: 5.0, dates[1]: 5.0}
    ranked = xs.ranks(prices, dates, 3, lookback=3)
    assert "CCC" not in [sym for sym, _ in ranked], \
        "a symbol without a full trailing window must not be ranked"


def test_target_weights_are_dollar_neutral():
    prices, dates = _two_name_panel()
    w = xs.target_weights(prices, dates, 2, lookback=1, n_side=1)
    assert abs(sum(w.values())) < 1e-12, "a market-neutral book sums to zero exposure"


def test_target_weights_gross_is_one():
    prices, dates = _two_name_panel()
    w = xs.target_weights(prices, dates, 2, lookback=1, n_side=1)
    assert abs(sum(abs(v) for v in w.values()) - 1.0) < 1e-12


def test_target_weights_long_the_top_and_short_the_bottom():
    prices, dates = _two_name_panel()
    w = xs.target_weights(prices, dates, 2, lookback=1, n_side=1)
    assert w["AAA"] > 0 and w["BBB"] < 0


def test_target_weights_are_equal_within_each_side():
    dates = _dates(4)
    prices = _panel({"A": [1.0, 2.0, 4.0, 8.0], "B": [1.0, 1.5, 2.0, 3.0],
                     "C": [1.0, 0.9, 0.8, 0.7], "D": [1.0, 0.5, 0.25, 0.1]}, dates)
    w = xs.target_weights(prices, dates, 3, lookback=1, n_side=2)
    assert abs(w["A"] - w["B"]) < 1e-12
    assert abs(w["C"] - w["D"]) < 1e-12
    assert abs(w["A"] - 0.25) < 1e-12
    assert abs(w["D"] + 0.25) < 1e-12


def test_no_valid_ranking_yields_no_book_not_a_zero_book():
    prices, dates = _two_name_panel()
    assert xs.target_weights(prices, dates, 0, lookback=1, n_side=1) == {}


# --------------------------------------------------------------------------- 3. the book

def test_the_book_is_executed_one_session_late():
    prices, dates = _two_name_panel()
    m = xs.run_book(prices, lookback=1, n_side=1, rebalance_sessions=1, cost_bps=0.0,
                    keep_weights=True)
    w = m["weights"]
    assert all(v == 0.0 for v in w[1].values()), \
        "the weights decided from data up to index 0 are not effective during session 1"
    assert abs(w[2]["AAA"] - 0.5) < 1e-12, "they become effective one session later"


def test_the_book_series_starts_at_the_first_effective_session():
    prices, dates = _two_name_panel()
    m = xs.run_book(prices, lookback=1, n_side=1, rebalance_sessions=1, cost_bps=0.0)
    assert m["first_book_date"] == dates[2]
    assert len(m["net_series"]) == 3


def test_book_return_is_the_weighted_sum_of_the_held_returns():
    prices, dates = _two_name_panel()
    m = xs.run_book(prices, lookback=1, n_side=1, rebalance_sessions=1, cost_bps=0.0)
    # +0.5 * +10% (long AAA) and -0.5 * -1% (short BBB) = 0.0550
    assert m["gross_series"][0] == pytest.approx(0.055, abs=1e-12)
    assert m["net_series"][0] == pytest.approx(0.055, abs=1e-12)


def test_cost_is_charged_on_the_traded_notional_at_the_measured_bps():
    prices, dates = _two_name_panel()
    m = xs.run_book(prices, lookback=1, n_side=1, rebalance_sessions=1, cost_bps=22.185)
    assert m["turnover_total"] == pytest.approx(1.0, abs=1e-12)
    assert m["cost_drag"] == pytest.approx(22.185 / 1e4, abs=1e-12)
    assert m["net_series"][0] == pytest.approx(0.055 - 22.185 / 1e4, abs=1e-12)


def test_no_trade_after_the_first_rebalance_costs_nothing_more():
    prices, dates = _two_name_panel()
    m = xs.run_book(prices, lookback=1, n_side=1, rebalance_sessions=1, cost_bps=22.185)
    assert m["cost_series"][1] == pytest.approx(0.0, abs=1e-15)
    assert m["cost_series"][2] == pytest.approx(0.0, abs=1e-15)


def test_net_is_below_gross_when_a_cost_is_charged_and_equal_when_it_is_not():
    prices, dates = _two_name_panel()
    free = xs.run_book(prices, lookback=1, n_side=1, rebalance_sessions=1, cost_bps=0.0)
    paid = xs.run_book(prices, lookback=1, n_side=1, rebalance_sessions=1, cost_bps=22.185)
    assert paid["net_total_return"] < paid["gross_total_return"]
    assert free["net_total_return"] == pytest.approx(free["gross_total_return"], abs=1e-15)


def test_a_session_whose_held_leg_cannot_be_measured_is_not_measured_never_zero():
    dates = _dates(6)
    a = [100.0, 110.0, 121.0, 133.1, 146.41, 161.051]
    b = [100.0, 99.0, 98.01, 97.0299, 96.059601, 95.099005]
    prices = _panel({"AAA": a, "BBB": b}, dates)
    del prices["BBB"][dates[5]]                       # BBB has no close on the last session
    m = xs.run_book(prices, lookback=1, n_side=1, rebalance_sessions=1, cost_bps=0.0)
    assert dates[5] in m["unmeasured_sessions"]
    assert dates[5] not in m["dates"]
    assert m["n_unmeasured_sessions"] == 1
    assert len(m["net_series"]) == len(m["dates"])


def test_both_series_run_on_the_identical_axis():
    prices, dates = _two_name_panel()
    m = xs.run_book(prices, lookback=1, n_side=1, rebalance_sessions=1, cost_bps=0.0)
    assert len(m["net_series"]) == len(m["buyhold_series"]) == len(m["cash_series"]) \
        == len(m["dates"])


def test_the_secondary_benchmark_is_the_equal_weight_buy_and_hold_of_the_universe():
    prices, dates = _two_name_panel()
    m = xs.run_book(prices, lookback=1, n_side=1, rebalance_sessions=1, cost_bps=0.0)
    # AAA +10% and BBB -1% -> the equal-weight basket returns 0.0450
    assert m["buyhold_series"][0] == pytest.approx(0.045, abs=1e-12)


def test_the_primary_benchmark_series_is_cash_zeros():
    prices, dates = _two_name_panel()
    m = xs.run_book(prices, lookback=1, n_side=1, rebalance_sessions=1, cost_bps=0.0)
    assert all(v == 0.0 for v in m["cash_series"])


def test_information_ratio_is_measured_against_both_benchmarks():
    prices, dates = _two_name_panel()
    m = xs.run_book(prices, lookback=1, n_side=1, rebalance_sessions=1, cost_bps=0.0)
    assert m["information_ratio"] is not None
    assert m["information_ratio_vs_buyhold"] is not None
    assert m["information_ratio"] != m["information_ratio_vs_buyhold"]


# --------------------------------------------------------------------------- 4. the registry

def test_the_trial_family_is_the_declared_grid():
    fam = xs.trial_family()
    assert len(fam) == (len(xs.TRIAL_LOOKBACKS) * len(xs.TRIAL_N_SIDES)
                        * len(xs.TRIAL_REBALANCES))
    keys = {(v["lookback_sessions"], v["n_side"], v["rebalance_sessions"]) for v in fam}
    assert keys == {(lk, ns, rb) for lk in xs.TRIAL_LOOKBACKS for ns in xs.TRIAL_N_SIDES
                    for rb in xs.TRIAL_REBALANCES}


def test_the_first_trial_is_the_pre_declared_primary():
    first = xs.trial_family()[0]
    assert first["name"] == xs.PRIMARY_VARIANT_NAME
    assert first["lookback_sessions"] == xs.LOOKBACK_SESSIONS
    assert first["n_side"] == xs.N_SIDE
    assert first["rebalance_sessions"] == xs.REBALANCE_SESSIONS


def test_n_trials_is_derived_from_the_registry_not_entered():
    reg = xs.s2_registry()
    assert reg.n_trials() == len(reg)
    assert reg.n_trials() == xs.n_trials_before_s2() + len(xs.trial_family())


def test_the_registry_grows_by_the_declared_family():
    before = xs.n_trials_before_s2()
    after = xs.s2_registry().n_trials()
    assert after - before == len(xs.trial_family())
    assert after > before


def test_every_registered_candidate_states_a_hypothesis():
    for candidate in xs.s2_registry().all():
        assert candidate.hypothesis and candidate.hypothesis.strip()


# --------------------------------------------------------------------------- 5. the detector

def test_the_parameter_region_is_declared_before_the_evaluation():
    region = xs.declared_region()
    assert region.declared_at == xs.DECLARED_AT
    assert region.declared_at < xs.EVALUATED_AT


def test_the_region_carries_the_declared_numeric_axes():
    region = xs.declared_region()
    assert set(region.centre) == {"lookback_sessions", "n_side", "rebalance_sessions"}
    assert region.centre["lookback_sessions"] == float(xs.LOOKBACK_SESSIONS)
    assert region.half_width["rebalance_sessions"] >= 0.0


def test_the_candidate_cites_a_real_retired_failure():
    from mql5bots.loop import failure_ledger as fl

    ledger = fl.default_failure_ledger()
    known = {r.candidate_id for r in ledger.all()}
    assert xs.CITATIONS
    assert set(xs.CITATIONS) <= known, "a citation must name a failure the ledger holds"


def test_the_detector_admits_the_candidate_on_its_citation_and_declared_change():
    from mql5bots.loop import failure_ledger as fl
    from mql5bots.loop import repeat_detector as rd

    ledger = fl.default_failure_ledger()
    detector, _, _ = _build_detector(ledger)
    verdict = detector.check_candidate(xs.candidate_declaration(), evaluated_at=xs.EVALUATED_AT)
    assert verdict.admitted, verdict.reason
    assert verdict.region_declared_before_evaluation is True
    assert set(verdict.addresses) == set(xs.CITATIONS)


def test_a_repeat_is_refused_once_the_ground_is_retired():
    """The mechanism, both halves: NEW ground is admitted, and the SAME ground is refused once the
    candidate that occupied it has been retired."""
    from mql5bots.loop import failure_ledger as fl
    from mql5bots.loop import repeat_detector as rd

    ledger = fl.default_failure_ledger()
    detector, _, _ = _build_detector(ledger)
    region = xs.declared_region()

    fresh = rd.CandidateDeclaration(
        candidate_id="control_fresh_ground", hypothesis=xs.HYPOTHESIS, cause_class=xs.CAUSE_CLASS,
        parameter_region=region, addresses=(), declared_change="")
    assert detector.check_candidate(fresh, evaluated_at=xs.EVALUATED_AT).admitted is True, \
        "the cross-sectional axes share no ground with any retired failure, so this is new ground"

    detector.add_failure(rd.RetiredFailure(
        candidate_id=xs.candidate_declaration().candidate_id,
        cause_classes=(xs.CAUSE_CLASS,), parameter_region=region,
        diagnosis="retired by the unchanged gate", record="out/wave_shape/S2.json",
        retired_at=xs.EVALUATED_AT))
    repeat = rd.CandidateDeclaration(
        candidate_id="control_repeat", hypothesis=xs.HYPOTHESIS, cause_class=xs.CAUSE_CLASS,
        parameter_region=region, addresses=(), declared_change="")
    verdict = detector.check_candidate(repeat, evaluated_at=xs.EVALUATED_AT)
    assert verdict.admitted is False
    assert verdict.kind == "repeat_refused"
    assert xs.candidate_declaration().candidate_id in verdict.matched_failures


def _build_detector(ledger):
    from mql5bots.loop import derivations as dv

    return dv.build_detector(ledger=ledger)


# --------------------------------------------------------------------------- 6. the gate

def test_the_gate_is_the_runners_own_conditions():
    from tools.eval_runner import GATE_CONDITIONS

    assert tuple(xs.GATE_CONDITIONS) == tuple(GATE_CONDITIONS)


def test_the_gate_evidence_names_both_benchmarks():
    evidence = xs.gate_evidence_for(_stub_measurement(), deflated_sharpe_phi_z=0.5, pbo=0.25)
    assert evidence["primary_benchmark"] == xs.PRIMARY_BENCHMARK
    assert evidence["secondary_benchmark"] == xs.SECONDARY_BENCHMARK
    assert evidence["information_ratio"] == evidence["information_ratio_primary"]
    assert evidence["information_ratio_vs_buyhold"] is not None


def test_a_missing_input_fails_the_gate_and_is_named_not_read_as_zero():
    from mql5bots.loop.derivations import gate_for

    gate = gate_for({"net_total_return": 1.0, "measured_cost_bps": 22.185,
                     "information_ratio": None, "deflated_sharpe_phi_z": None, "pbo": None})
    assert gate["gate_passed"] is False
    assert set(gate["not_measured"]) == {"positive_information_ratio",
                                         "deflated_sharpe_ge_0.97", "pbo_below_0.5"}


def test_gate_for_returns_the_unchanged_four_conditions():
    gate = xs.gate_for_evidence(xs.gate_evidence_for(_stub_measurement(),
                                                     deflated_sharpe_phi_z=0.99, pbo=0.1))
    assert set(gate["checks"]) == set(xs.GATE_CONDITIONS)
    assert gate["gate_passed"] is True


def _stub_measurement():
    return {"net_total_return": 0.10, "buyhold_total_return": 0.04, "information_ratio": 0.30,
            "information_ratio_vs_buyhold": 0.12, "n_observations": 100,
            "window": "2020-01-01..2020-12-31", "annualized_sharpe": 0.30}


# --------------------------------------------------------------------------- 7. wired statistics

def test_pbo_delegates_to_a_probability_in_the_unit_interval():
    up = [0.01 * (1 if (i % 3) else -1) for i in range(64)]
    down = [-0.01 * (1 if (i % 3) else -1) for i in range(64)]
    flat = [0.0] * 64
    value = xs.pbo({"up": up, "down": down, "flat": flat})
    assert value is None or 0.0 <= value <= 1.0


def test_pbo_is_not_measured_for_a_single_trial():
    assert xs.pbo({"only": [0.01] * 64}) is None


def test_pbo_truncates_an_odd_period_count_to_an_even_width():
    """CSCV needs a period count with an even divisor; an odd count has none, which is a data-SHAPE
    reason rather than a real absence -- the same fix the sibling DCC adapter applies."""
    up = [0.01 * (1 if (i % 3) else -1) for i in range(65)]
    down = [-0.01 * (1 if (i % 3) else -1) for i in range(65)]
    assert xs.pbo({"up": up, "down": down}) is not None
    assert xs._even_width([[0.0] * 65, [0.0] * 65]) == 64
    assert xs._even_width([[0.0] * 1, [0.0] * 1]) is None


def test_deflated_sharpe_is_a_probability_or_not_measured():
    value = xs.deflated_sharpe_for(1.0, n_trials=25, trial_sharpe_variance=0.01,
                                   sample_length=500, skew=0.0, kurtosis=3.0)
    assert value is None or 0.0 <= value <= 1.0


def test_deflated_sharpe_is_not_measured_when_an_input_is_missing():
    assert xs.deflated_sharpe_for(None, n_trials=25, trial_sharpe_variance=0.01,
                                  sample_length=500, skew=0.0, kurtosis=3.0) is None


def test_the_deflation_bar_rises_with_the_number_of_trials():
    small = xs.deflation_bar_for(n_trials=5, trial_sharpe_variance=0.05, sample_length=500,
                                 skew=0.0, kurtosis=3.0)
    big = xs.deflation_bar_for(n_trials=50, trial_sharpe_variance=0.05, sample_length=500,
                               skew=0.0, kurtosis=3.0)
    assert small is not None and big is not None
    assert big > small, "the bar a selected Sharpe must clear grows with the family"


def test_cpcv_paths_are_wired_not_rebuilt():
    result = xs.cpcv_paths(120, n_groups=6, n_test_groups=2, purge=2, embargo=1)
    assert result.n_paths == 15


def test_purged_kfold_splits_are_wired_not_rebuilt():
    split = xs.purged_kfold_splits(60, n_splits=6, horizon=3, embargo=1)
    assert len(split) == 6


# --------------------------------------------------------------------------- 8. held out

def test_held_out_report_carries_a_walk_forward_efficiency_or_not_measured():
    series = [0.001 * (1 if i % 2 else -1) for i in range(200)]
    report = xs.held_out_report(series, rebalance_sessions=21, n_splits=6)
    assert "walk_forward_efficiency" in report
    assert report["walk_forward_efficiency"] is None or isinstance(
        report["walk_forward_efficiency"], float)
    assert report["cpcv_paths"] is not None
    assert len(report["purged_folds"]) == 6


def test_held_out_report_does_not_invent_a_ratio_for_a_flat_series():
    report = xs.held_out_report([0.0] * 200, rebalance_sessions=21, n_splits=6)
    assert report["walk_forward_efficiency"] is None


def test_the_trial_matrix_is_read_on_the_intersection_of_the_variants_sessions():
    measurements = {
        "a": {"dates": ["d1", "d2", "d3"], "net_series": [0.1, 0.1, 0.1]},
        "b": {"dates": ["d0", "d1", "d2", "d3"], "net_series": [0.0, 0.2, 0.2, 0.2]},
        "c": {"dates": ["d2", "d3"], "net_series": [0.3, 0.3]},
    }
    aligned, meta = xs._aligned_trials(measurements)
    assert sorted(aligned) == ["a", "b", "c"], "no trial is dropped for starting later"
    assert meta["common_sessions"] == 2
    assert aligned["b"] == [0.2, 0.2], "each trial is read on the common sessions only"
    assert meta["axis_first"] == "d2" and meta["axis_last"] == "d3"
    assert meta["variant_spans"]["b"] == {"first": "d0", "last": "d3"}


def test_an_empty_trial_matrix_is_not_measured_rather_than_padded():
    aligned, meta = xs._aligned_trials({})
    assert aligned == {} and meta["common_sessions"] == 0
    assert xs.pbo(aligned) is None


# --------------------------------------------------------------------------- 9. the corpus

def _corpus_available():
    return os.path.isdir(os.path.expanduser(xs.UNIVERSE_DIR))


_RECORD_CACHE: dict = {}


def _record():
    """The cycle's record, computed ONCE for the whole module (the full run is not cheap)."""
    if "record" not in _RECORD_CACHE:
        _RECORD_CACHE["record"] = xs.run_s2()
    return _RECORD_CACHE["record"]


@pytest.mark.skipif(not _corpus_available(), reason="the DCC long-history corpus is not on disk")
def test_the_real_corpus_forms_a_dollar_neutral_book_at_the_measured_cost():
    prices = xs.load_universe()
    assert len(prices) == 48
    m = xs.run_book(prices, lookback=xs.LOOKBACK_SESSIONS, n_side=xs.N_SIDE,
                    rebalance_sessions=xs.REBALANCE_SESSIONS, cost_bps=xs.COST_BPS)
    assert m["n_observations"] > 1000
    assert m["net_total_return"] is not None
    assert m["information_ratio"] is not None
    assert m["information_ratio_vs_buyhold"] is not None
    assert m["cost_drag"] > 0.0
    assert m["net_total_return"] < m["gross_total_return"]


@pytest.mark.skipif(not _corpus_available(), reason="the DCC long-history corpus is not on disk")
def test_the_record_reports_both_benchmarks_and_promotes_nothing():
    record = _record()
    entry = record["candidate"]
    assert entry["primary_benchmark"] == "cash"
    assert entry["secondary_benchmark"] == xs.SECONDARY_BENCHMARK
    assert entry["information_ratio"] is not None
    assert entry["information_ratio_vs_buyhold"] is not None
    assert record["registry"]["n_trials_source"] == "registry.n_trials()"
    assert record["registry"]["n_trials"] == xs.s2_registry().n_trials()
    assert record["promoted"] == []
    assert record["withheld"]["no_candidate_promoted"] is True
    assert record["withheld"]["count_withheld"] == 14
    assert record["candidate"]["promoted"] is False
    assert isinstance(record["gate_evidence"]["gate_passed"], bool)
    assert set(record["gate_evidence"]["checks"]) == set(xs.GATE_CONDITIONS)
    # BOTH benchmarks are reported on the candidate, always: the gate is reported under the primary
    # (cash) AND under the harder one, so a candidate that only clears the friendlier benchmark is
    # visible as exactly that.
    secondary = record["gate_evidence_secondary_benchmark"]
    assert secondary["information_ratio"] == record["candidate"]["information_ratio_vs_buyhold"]
    assert secondary["checks"]["positive_information_ratio"] is (
        record["candidate"]["information_ratio_vs_buyhold"] > 0.0)
    assert record["both_benchmarks_reported"] is True


@pytest.mark.skipif(not _corpus_available(), reason="the DCC long-history corpus is not on disk")
def test_the_record_is_written_to_the_mandatory_path(tmp_path):
    """The mandatory path RESOLVES as declared; the WRITE itself goes to a TEMP path.

    A test may READ a delivered record and must NEVER write one. The path resolution is still pinned
    -- ``xs.RECORD_PATH`` is ``out/wave_shape/S2.json`` at the repo root, not under ``src/`` -- but
    the write is redirected into ``tmp_path``, so running this test cannot change the bytes S2
    delivered. The delivered record keeps its own reading; the corrected one is recorded in the
    labelled supersession beside it (``out/wave_shape/S2_SUPERSEDED.json``).
    """
    record = _record()
    resolved = xs._repo(xs.RECORD_PATH)
    assert resolved.endswith(os.path.join("out", "wave_shape", "S2.json"))
    assert os.path.sep + "src" + os.path.sep not in resolved, \
        "the record belongs at the repo root's out/, not under src/"
    assert resolved == os.path.join(ROOT, "out", "wave_shape", "S2.json")
    target = str(tmp_path / "S2.json")
    path = xs.write_record(record, path=target)
    assert path == target
    assert path != resolved, "a test must never write the delivered record"
    with open(path, encoding="utf-8") as fh:
        on_disk = json.load(fh)
    assert on_disk["unit"] == "S2"
    assert on_disk["wave"] == "WAVE_SHAPE"


@pytest.mark.skipif(not _corpus_available(), reason="the DCC long-history corpus is not on disk")
def test_the_record_states_the_ranking_definition_in_words():
    record = _record()
    definition = record["candidate"]["ranking_definition"]
    low = definition.lower()
    assert "rank" in low and "lookback" in low and "market-neutral" in low


@pytest.mark.skipif(not _corpus_available(), reason="the DCC long-history corpus is not on disk")
def test_the_record_declares_the_benchmark_mapping_explicitly():
    """Rule 1 is stated in the record, not left to the reader to infer from the gate's own slot."""
    declaration = _record()["benchmark_declaration"]
    assert declaration["primary_benchmark"] == "cash"
    assert declaration["declared_before_the_run"] is True
    assert declaration["both_reported"] is True
    assert "market-neutral" in declaration["why_the_primary_is_cash"].lower()
    assert "gate_evidence.information_ratio" in declaration["what_the_gate_reads"]


@pytest.mark.skipif(not _corpus_available(), reason="the DCC long-history corpus is not on disk")
def test_the_trial_matrix_is_read_on_one_axis():
    record = _record()
    matrix = record["candidate"]["trial_matrix"]
    assert matrix["trials_in_the_matrix"] == len(xs.trial_family()), \
        "every declared variant is in the trial matrix"
    assert matrix["common_sessions"] >= 2
    assert matrix["common_sessions"] <= record["candidate"]["n_observations"]
    assert record["candidate"]["pbo"] is not None


@pytest.mark.skipif(not _corpus_available(), reason="the DCC long-history corpus is not on disk")
def test_the_record_reports_the_pbo_sensitivity_rather_than_one_number():
    record = _record()
    sensitivity = record["pbo_sensitivity"]
    assert sensitivity["declared_alignment_intersection"] == record["candidate"]["pbo"]
    assert sensitivity["which_one_the_gate_reads"] == "declared_alignment_intersection"
    assert "alignment-sensitive" in sensitivity["note"]
    assert "alignment-sensitive" in record["verdict"]["the_answer_to_the_brief"]


@pytest.mark.skipif(not _corpus_available(), reason="the DCC long-history corpus is not on disk")
def test_the_record_promises_no_result():
    text = json.dumps(_record()).lower()
    for word in ("ensure", "guarantee", "guarantees", "absolute alpha"):
        assert not re.search(r"\b%s\b" % re.escape(word), text), \
            "the record must not promise a result (%r)" % (word,)


# ------------------------------------------------------- 10. a delivered record is IMMUTABLE

# EVERY ``*.json`` under ``out/`` is a DELIVERED RECORD. A test may READ one; it must NEVER write
# one. Two halves enforce that, because each sees something the other cannot: a WRITE-SITE scan over
# the whole suite (which catches a module that runs after this one) and a RUNTIME snapshot (which
# catches a write made through any mechanism at all, by any module that has already run).
#
# The snapshot is taken at COLLECTION time: pytest imports every test module before it runs the
# first test body, so ``_DELIVERED_AT_IMPORT`` holds the bytes as they stood BEFORE this suite run
# touched anything.
_DELIVERED_AT_IMPORT = {}


def _delivered_records():
    """sha256 of every ``*.json`` under ``out/``, keyed by its repo-relative path."""
    found = {}
    for base, _dirs, files in os.walk(os.path.join(ROOT, "out")):
        for name in files:
            if not name.endswith(".json"):
                continue
            path = os.path.join(base, name)
            try:
                with open(path, "rb") as handle:
                    digest = hashlib.sha256(handle.read()).hexdigest()
            except OSError:                 # a record that vanishes mid-scan is not a rewrite
                continue
            found[os.path.relpath(path, ROOT).replace(os.sep, "/")] = digest
    return found


_DELIVERED_AT_IMPORT.update(_delivered_records())

_WRITE_RECORD_CALL = re.compile(r"(?<![\w.])(\w+)\.write_record\s*\(")


def _call_text(source, start):
    """The balanced text of the call whose callee name begins at ``start``."""
    depth = 0
    for index in range(start, len(source)):
        if source[index] == "(":
            depth += 1
        elif source[index] == ")":
            depth -= 1
            if depth == 0:
                return source[start:index + 1]
    return source[start:]


def _write_record_calls_in_the_suite():
    """Every ``<module>.write_record(...)`` call in ``tests/``, as (file, line, call text).

    A call that does NOT pass ``path=`` resolves to that module's own ``RECORD_PATH`` -- a DELIVERED
    record under ``out/``. That is the write this guard exists to make impossible.
    """
    calls = []
    tests_dir = os.path.join(ROOT, "tests")
    for name in sorted(os.listdir(tests_dir)):
        if not (name.startswith("test_") and name.endswith(".py")):
            continue
        path = os.path.join(tests_dir, name)
        with open(path, encoding="utf-8") as handle:
            source = handle.read()
        for match in _WRITE_RECORD_CALL.finditer(source):
            calls.append((os.path.join("tests", name),
                          source[:match.start()].count("\n") + 1,
                          _call_text(source, match.start())))
    return calls


def test_no_test_in_the_suite_writes_a_delivered_record():
    """THE RULE, made structural on the WRITE SITES rather than on one record.

    A write site is what commits the defect; a record only reports it. Every call to a module's
    record writer in the suite must pass an explicit ``path=`` -- a ``tmp_path`` or a scratch file --
    so no test can resolve to a delivered record's own path. The scan covers the WHOLE suite,
    including modules that run after this one, which the runtime snapshot cannot.
    """
    calls = _write_record_calls_in_the_suite()
    assert calls, "the scan must SEE the suite's write calls, or it proves nothing"
    offenders = ["%s:%d %s" % (file, line, text.replace("\n", " "))
                 for file, line, text in calls if "path=" not in text]
    assert not offenders, (
        "a test may READ a delivered record and must NEVER write one. These calls resolve to the "
        "module's own RECORD_PATH under out/; re-point each at a temp path: %s"
        % ("; ".join(offenders),))


def test_the_suite_run_has_not_changed_the_bytes_of_any_delivered_record():
    """THE RULE, at runtime, on the delivered records this run can see.

    ``_DELIVERED_AT_IMPORT`` was taken before any test body ran, so a record whose bytes differ now
    was written by something in this suite run. The only actor entitled to write a delivered record
    is the unit that owns it -- never a test.

    COVERAGE, stated rather than implied: this catches every module that has already run. A module
    that runs after this test is covered by the write-site scan above, which is suite-wide.
    """
    now = _delivered_records()
    changed = sorted(path for path, digest in _DELIVERED_AT_IMPORT.items()
                     if path in now and now[path] != digest)
    removed = sorted(set(_DELIVERED_AT_IMPORT) - set(now))
    assert len(_DELIVERED_AT_IMPORT) > 10, \
        "the snapshot must hold the delivered set, or this test proves nothing"
    assert not changed, (
        "this suite run CHANGED the bytes of %d delivered record(s): %s"
        % (len(changed), "; ".join(changed)))
    assert not removed, "delivered record(s) removed during the run: %s" % ("; ".join(removed),)
