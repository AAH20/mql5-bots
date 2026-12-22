"""Tests for WAVE_SHARPE unit V1 -- the VOLATILITY-SCALED / RISK-PARITY cross-sectional book.

WRITTEN BEFORE THE MODULE. The first run of this file is against a STUB, so the first failures are
ASSERTIONS about behaviour the module does not yet have -- never an ImportError.

WHAT IS BEING TESTED
--------------------
1. THE WEIGHTING RULE, IN WORDS AND AS CODE. Within each side of the market-neutral book, position
   size is set by INVERSE VOLATILITY over the SAME declared trailing window the ranking uses; each
   side is rescaled so the book stays dollar-neutral (weights sum to zero) and gross 1.0. The
   RANKING, the lookback, ``n_side``, the rebalance cadence, the execution lag and the cost are the
   S2 book's own, unchanged -- only the DISTRIBUTION OF RISK across the names changes.
2. THE BENCHMARKS. The primary benchmark is CASH -- declared as a module constant BEFORE any
   evaluation, because the book is market-neutral. BOTH benchmarks are reported on every candidate.
3. THE GATE, UNCHANGED. ``tools.eval_runner.gate_checks`` -- imported, not rebuilt. A missing input
   fails and is NAMED; ``None`` is NOT MEASURED, never 0.
4. THE REGISTRY. ONE candidate is registered, so ``n_trials`` rises by exactly one -- the wave's
   whole point is to raise the Sharpe of the CONSTRUCTION, not the size of the family.
5. THE COST SWEEP. 0 / 5 / 22.185 bps, so a reader can see where the construction dies.
6. WIRED, NOT REBUILT. PBO, the deflated Sharpe and the information ratio are ``signalterm``'s own
   implementations, reached through ``mql5bots.shape.cross_sectional``'s adapter.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (os.path.join(ROOT, "src"), ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from mql5bots.shape import cross_sectional as xs           # noqa: E402
from mql5bots.shape import vol_scaled as vs                # noqa: E402


# --------------------------------------------------------------------------- synthetic panels

def _dates(n: int):
    d0 = _dt.date(2020, 1, 1)
    return [(d0 + _dt.timedelta(days=i)).isoformat() for i in range(n)]


def _panel(closes_by_symbol, dates):
    return {sym: {dates[i]: float(closes[i]) for i in range(len(dates))}
            for sym, closes in closes_by_symbol.items()}


def _vol_panel():
    """A hand-computable panel whose trailing volatilities are EXACTLY in a 3:2 ratio.

    Session returns are ``r1=+0.005, r2=-0.005, r3=+0.005, r4, r5``. At ``i=5`` with ``lookback=2``
    the volatility window is ``(3, 5]`` = ``(r4, r5)`` and the trailing return is
    ``close[5]/close[3] - 1``, so both use the same two returns:

      AAA  r4=+0.10 r5=-0.02 -> trailing +0.078,  sd = 0.06*sqrt(2)
      BBB  r4=+0.06 r5=-0.02 -> trailing +0.0388, sd = 0.04*sqrt(2)   (2/3 of AAA's)
      CCC  r4=-0.10 r5=+0.02 -> trailing -0.082,  sd = 0.06*sqrt(2)
      DDD  r4=-0.06 r5=+0.02 -> trailing -0.0412, sd = 0.04*sqrt(2)

    Ranking: AAA > BBB > DDD > CCC, so the top 2 (long) are AAA and BBB and the bottom 2 (short) are
    CCC and DDD. Inverse-volatility weighting then gives w_BBB / w_AAA = sd_AAA / sd_BBB = 1.5, so
    with a side gross of 0.5 the weights are exactly +0.2 / +0.3 long and -0.2 / -0.3 short.
    """
    dates = _dates(6)
    closes = {
        "AAA": [100.0, 100.5, 99.9975, 100.4974875, 110.54723625, 108.336291525],
        "BBB": [100.0, 100.5, 99.9975, 100.4974875, 106.52733675, 104.396790015],
        "CCC": [100.0, 100.5, 99.9975, 100.4974875, 90.44773875, 92.256693525],
        "DDD": [100.0, 100.5, 99.9975, 100.4974875, 94.46763825, 96.356991015],
    }
    return _panel(closes, dates), dates


# --------------------------------------------------------------------------- 1. the rule in words

def test_module_states_the_weighting_rule_in_words():
    doc = (vs.__doc__ or "").lower()
    assert "inverse" in doc, "the module must state the weighting rule, in words"
    assert "volatil" in doc, "the rule is set by volatility, stated in words"
    assert "market-neutral" in doc or "market neutral" in doc, \
        "the module must state that the exposure is market-neutral"
    assert "cash" in doc, "the module must name the primary benchmark, in words"


def test_the_weighting_rule_constant_is_stated_in_words():
    rule = vs.WEIGHTING_RULE_IN_WORDS
    low = rule.lower()
    assert "inverse" in low and "volatil" in low
    assert "dollar-neutral" in low or "sum to zero" in low
    assert "gross" in low


def test_primary_benchmark_is_cash_and_declared_as_a_constant():
    assert vs.PRIMARY_BENCHMARK == "cash"


def test_the_secondary_benchmark_is_the_same_universe_buy_and_hold():
    assert vs.SECONDARY_BENCHMARK
    assert vs.SECONDARY_BENCHMARK != vs.PRIMARY_BENCHMARK
    assert "buyhold" in vs.SECONDARY_BENCHMARK.replace("_", "").replace("-", "").lower()


def test_the_benchmark_is_declared_before_the_evaluation():
    assert vs.BENCHMARK_DECLARED_AT == vs.DECLARED_AT
    assert vs.DECLARED_AT < vs.EVALUATED_AT, \
        "the declaration must precede the evaluation instant, structurally"


def test_the_parameters_are_the_s2_books_own_unchanged():
    """The construction change is the WEIGHTING only: every other knob is S2's declared value."""
    assert vs.LOOKBACK_SESSIONS == xs.LOOKBACK_SESSIONS
    assert vs.N_SIDE == xs.N_SIDE
    assert vs.REBALANCE_SESSIONS == xs.REBALANCE_SESSIONS
    assert vs.COST_BPS == xs.COST_BPS == 22.185


def test_source_promises_no_positive_result():
    path = os.path.join(ROOT, "src", "mql5bots", "shape", "vol_scaled.py")
    with open(path, encoding="utf-8") as fh:
        text = fh.read().lower()
    for word in ("ensure", "guarantee", "guarantees", "absolute alpha"):
        assert not re.search(r"\b%s\b" % re.escape(word), text), \
            "the module must not promise a result (%r)" % (word,)


# --------------------------------------------------------------------------- 2. the weighting rule

def test_trailing_volatility_is_the_sample_sd_of_the_windows_returns():
    prices, dates = _vol_panel()
    symbols = sorted(prices)
    matrix = xs._matrix(prices, symbols, dates)
    vol = vs.trailing_volatility(matrix, symbols, 5, lookback=2)
    assert vol["AAA"] == pytest.approx(0.06 * (2 ** 0.5), abs=1e-12)
    assert vol["BBB"] == pytest.approx(0.04 * (2 ** 0.5), abs=1e-12)
    assert vol["AAA"] / vol["BBB"] == pytest.approx(1.5, abs=1e-12)


def test_trailing_volatility_is_not_measured_for_a_short_window():
    prices, dates = _vol_panel()
    symbols = sorted(prices)
    matrix = xs._matrix(prices, symbols, dates)
    assert vs.trailing_volatility(matrix, symbols, 5, lookback=1) == {} \
        or all(v is None for v in vs.trailing_volatility(matrix, symbols, 5, lookback=1).values()), \
        "fewer than two measurable returns cannot support a sample standard deviation"


def test_vol_weights_are_dollar_neutral():
    prices, dates = _vol_panel()
    w = vs.vol_target_weights(prices, dates, 5, lookback=2, n_side=2)
    assert abs(sum(w.values())) < 1e-12, "a market-neutral book sums to zero exposure"


def test_vol_weights_gross_is_one():
    prices, dates = _vol_panel()
    w = vs.vol_target_weights(prices, dates, 5, lookback=2, n_side=2)
    assert abs(sum(abs(v) for v in w.values()) - 1.0) < 1e-12


def test_vol_weights_long_the_top_and_short_the_bottom():
    prices, dates = _vol_panel()
    w = vs.vol_target_weights(prices, dates, 5, lookback=2, n_side=2)
    assert w["AAA"] > 0 and w["BBB"] > 0
    assert w["CCC"] < 0 and w["DDD"] < 0


def test_vol_weights_are_inverse_to_volatility():
    """The rule, stated as arithmetic: a name with 2/3 the volatility gets 3/2 the weight."""
    prices, dates = _vol_panel()
    w = vs.vol_target_weights(prices, dates, 5, lookback=2, n_side=2)
    assert w["BBB"] / w["AAA"] == pytest.approx(1.5, abs=1e-12)
    assert abs(w["AAA"] - 0.2) < 1e-12
    assert abs(w["BBB"] - 0.3) < 1e-12
    assert abs(w["CCC"] + 0.2) < 1e-12
    assert abs(w["DDD"] + 0.3) < 1e-12


def test_a_higher_volatility_name_gets_a_smaller_weight():
    """The whole point: no single name dominates the book's risk."""
    prices, dates = _vol_panel()
    w = vs.vol_target_weights(prices, dates, 5, lookback=2, n_side=2)
    assert abs(w["AAA"]) < abs(w["BBB"])
    assert abs(w["CCC"]) < abs(w["DDD"])


def test_the_ranking_is_unchanged_top_n_side_long_bottom_short():
    prices, dates = _vol_panel()
    w = vs.vol_target_weights(prices, dates, 5, lookback=2, n_side=2)
    ranked = [sym for sym, _ in xs.ranks(prices, dates, 5, lookback=2)]
    assert ranked == ["AAA", "BBB", "DDD", "CCC"]
    assert set(s for s in w if w[s] > 0) == set(ranked[:2])
    assert set(s for s in w if w[s] < 0) == set(ranked[-2:])


def test_vol_weights_differ_from_the_equal_weight_book():
    """The construction change must actually change the book, or it is a no-op."""
    prices, dates = _vol_panel()
    vol = vs.vol_target_weights(prices, dates, 5, lookback=2, n_side=2)
    equal = xs.target_weights(prices, dates, 5, lookback=2, n_side=2)
    assert abs(equal["AAA"] - 0.25) < 1e-12, "S2's book is equal within each side"
    assert abs(vol["AAA"] - equal["AAA"]) > 1e-9
    assert abs(vol["BBB"] - equal["BBB"]) > 1e-9


def test_a_zero_volatility_name_forms_no_book_not_an_infinite_weight():
    """A constant price has zero volatility, and 1/0 is not a position size. NOT MEASURED, never a
    fabricated weight -- an unmeasurable risk is not read as a zero-volatility name."""
    prices, dates = _vol_panel()
    prices["EEE"] = {dates[i]: float(v) for i, v in enumerate([100.0, 100.5, 99.9975,
                                                              100.4974875, 110.54723625,
                                                              121.601959875])}
    w = vs.vol_target_weights(prices, dates, 5, lookback=2, n_side=2)
    assert w == {}, "a zero-volatility selected name must leave the book unformed"


def test_no_valid_ranking_yields_no_book_not_a_zero_book():
    prices, dates = _vol_panel()
    assert vs.vol_target_weights(prices, dates, 0, lookback=2, n_side=2) == {}
    assert vs.vol_target_weights(prices, dates, 5, lookback=2, n_side=9) == {}


# --------------------------------------------------------------------------- 3. the book

def test_the_book_is_executed_one_session_late():
    prices, dates = _vol_panel()
    m = vs.run_vol_book(prices, lookback=2, n_side=2, rebalance_sessions=1, cost_bps=0.0,
                        keep_weights=True)
    w = m["weights"]
    assert all(v == 0.0 for v in w[1].values()), \
        "the weights decided from data up to index 0 are not effective during session 1"
    assert all(v == 0.0 for v in w[2].values()), \
        "the first book is decided at session 2, so it is not yet effective during session 2"
    assert abs(sum(abs(v) for v in w[3].values()) - 1.0) < 1e-12, \
        "the book decided at session 2 becomes effective one session later, at session 3"


def test_cost_is_charged_on_the_traded_notional_at_the_measured_bps():
    prices, dates = _vol_panel()
    free = vs.run_vol_book(prices, lookback=2, n_side=2, rebalance_sessions=1, cost_bps=0.0)
    paid = vs.run_vol_book(prices, lookback=2, n_side=2, rebalance_sessions=1, cost_bps=22.185)
    assert paid["cost_drag"] > 0.0
    assert paid["cost_drag"] == pytest.approx(free["turnover_total"] * 22.185 / 1e4, rel=1e-9)
    assert paid["net_total_return"] < paid["gross_total_return"]
    assert free["net_total_return"] == pytest.approx(free["gross_total_return"], abs=1e-15)


def test_the_primary_benchmark_series_is_cash_zeros():
    prices, dates = _vol_panel()
    m = vs.run_vol_book(prices, lookback=2, n_side=2, rebalance_sessions=1, cost_bps=0.0)
    assert all(v == 0.0 for v in m["cash_series"])
    assert m["primary_benchmark"] == "cash"


def test_the_secondary_benchmark_is_the_equal_weight_buy_and_hold_of_the_universe():
    prices, dates = _vol_panel()
    m = vs.run_vol_book(prices, lookback=2, n_side=2, rebalance_sessions=1, cost_bps=0.0)
    assert len(m["buyhold_series"]) == len(m["dates"])
    assert m["secondary_benchmark"] == vs.SECONDARY_BENCHMARK


def test_information_ratio_is_measured_against_both_benchmarks():
    prices, dates = _vol_panel()
    m = vs.run_vol_book(prices, lookback=2, n_side=2, rebalance_sessions=1, cost_bps=0.0)
    assert m["information_ratio"] is not None
    assert m["information_ratio_vs_buyhold"] is not None
    assert m["information_ratio"] != m["information_ratio_vs_buyhold"]


def test_a_session_whose_held_leg_cannot_be_measured_is_not_measured_never_zero():
    prices, dates = _vol_panel()
    del prices["BBB"][dates[5]]
    m = vs.run_vol_book(prices, lookback=2, n_side=2, rebalance_sessions=1, cost_bps=0.0)
    assert dates[5] in m["unmeasured_sessions"]
    assert dates[5] not in m["dates"]
    assert m["n_unmeasured_sessions"] == 1


# --------------------------------------------------------------------------- 4. the registry

def test_one_candidate_is_added_and_n_trials_rises_by_exactly_one():
    before = xs.s2_registry().n_trials()
    after = vs.v1_registry().n_trials()
    assert after - before == 1, "the wave raises the Sharpe of the CONSTRUCTION, not the family"
    assert vs.n_trials_before_v1() == before
    assert vs.n_trials_after_v1() == after


def test_the_candidate_states_a_hypothesis():
    reg = vs.v1_registry()
    cand = reg.get(vs.CANDIDATE_ID)
    assert cand.hypothesis and cand.hypothesis.strip()
    assert "volatil" in cand.hypothesis.lower()


# --------------------------------------------------------------------------- 5. the detector

def test_the_region_is_declared_before_the_evaluation():
    region = vs.declared_region()
    assert region.declared_at == vs.DECLARED_AT
    assert region.declared_at < vs.EVALUATED_AT


def test_the_region_carries_the_declared_numeric_axes():
    region = vs.declared_region()
    assert set(region.centre) == {"lookback_sessions", "n_side", "rebalance_sessions"}
    assert region.centre["lookback_sessions"] == float(vs.LOOKBACK_SESSIONS)


def test_the_candidate_cites_a_real_retired_failure():
    from mql5bots.loop import failure_ledger as fl

    ledger = fl.default_failure_ledger()
    known = {r.candidate_id for r in ledger.all()}
    assert vs.CITATIONS
    assert set(vs.CITATIONS) <= known, "a citation must name a failure the ledger holds"


def test_the_detector_admits_the_candidate_on_its_citation_and_declared_change():
    from mql5bots.loop import derivations as dv
    from mql5bots.loop import failure_ledger as fl

    detector, _, _ = dv.build_detector(ledger=fl.default_failure_ledger())
    verdict = detector.check_candidate(vs.candidate_declaration(), evaluated_at=vs.EVALUATED_AT)
    assert verdict.admitted, verdict.reason
    assert verdict.region_declared_before_evaluation is True
    assert set(verdict.addresses) == set(vs.CITATIONS)


# --------------------------------------------------------------------------- 6. the gate

def test_the_gate_is_the_runners_own_conditions():
    from tools.eval_runner import GATE_CONDITIONS

    assert tuple(vs.GATE_CONDITIONS) == tuple(GATE_CONDITIONS)


def test_a_missing_input_fails_the_gate_and_is_named_not_read_as_zero():
    gate = vs.gate_for_evidence({"net_total_return": 1.0, "measured_cost_bps": 22.185,
                                 "information_ratio": None, "deflated_sharpe_phi_z": None,
                                 "pbo": None})
    assert gate["gate_passed"] is False
    assert set(gate["not_measured"]) == {"positive_information_ratio",
                                         "deflated_sharpe_ge_0.97", "pbo_below_0.5"}


def test_the_gate_evidence_names_both_benchmarks():
    evidence = vs.gate_evidence_for({"net_total_return": 0.1, "buyhold_total_return": 0.04,
                                     "information_ratio": 0.3, "information_ratio_vs_buyhold": 0.1,
                                     "cash_total_return": 0.0, "window": "a..b"},
                                    deflated_sharpe_phi_z=0.5, pbo=0.25)
    assert evidence["primary_benchmark"] == vs.PRIMARY_BENCHMARK
    assert evidence["secondary_benchmark"] == vs.SECONDARY_BENCHMARK


# --------------------------------------------------------------------------- 7. wired statistics

def test_the_deflation_bar_rises_with_the_number_of_trials():
    small = vs.deflation_bar_for(n_trials=5, trial_sharpe_variance=0.05, sample_length=500,
                                 skew=0.0, kurtosis=3.0)
    big = vs.deflation_bar_for(n_trials=50, trial_sharpe_variance=0.05, sample_length=500,
                               skew=0.0, kurtosis=3.0)
    assert small is not None and big is not None
    assert big > small, "the bar a selected Sharpe must clear grows with the family"


def test_pbo_is_not_measured_for_a_single_trial():
    assert vs.pbo({"only": [0.01] * 64}) is None


# --------------------------------------------------------------------------- 8. the cost sweep

def test_the_cost_sweep_reports_every_declared_level():
    prices, dates = _vol_panel()
    sweep = vs.cost_sweep(prices=prices, bps=(0.0, 5.0, 22.185), lookback=2, n_side=2,
                          rebalance_sessions=1)
    assert set(sweep) == {"0.0", "5.0", "22.185"}
    for level in sweep.values():
        assert level["net_total_return"] is not None
        assert level["annualized_sharpe"] is not None or level["n_observations"] < 2


def test_the_cost_sweep_shows_cost_eating_the_gross_at_a_positive_cost():
    prices, dates = _vol_panel()
    sweep = vs.cost_sweep(prices=prices, bps=(0.0, 22.185), lookback=2, n_side=2,
                          rebalance_sessions=1)
    assert sweep["0.0"]["net_total_return"] == pytest.approx(
        sweep["0.0"]["gross_total_return"], abs=1e-15)
    assert sweep["22.185"]["net_total_return"] < sweep["22.185"]["gross_total_return"]


# --------------------------------------------------------------------------- 9. the corpus + record

def _corpus_available():
    return os.path.isdir(os.path.expanduser(xs.UNIVERSE_DIR))


_RECORD_CACHE: dict = {}


def _record():
    if "record" not in _RECORD_CACHE:
        _RECORD_CACHE["record"] = vs.run_v1()
    return _RECORD_CACHE["record"]


@pytest.mark.skipif(not _corpus_available(), reason="the DCC long-history corpus is not on disk")
def test_the_real_corpus_forms_a_dollar_neutral_vol_scaled_book():
    prices = xs.load_universe()
    assert len(prices) == 48
    m = vs.run_vol_book(prices, lookback=vs.LOOKBACK_SESSIONS, n_side=vs.N_SIDE,
                        rebalance_sessions=vs.REBALANCE_SESSIONS, cost_bps=vs.COST_BPS)
    assert m["n_observations"] > 1000
    assert m["net_total_return"] is not None
    assert m["information_ratio"] is not None
    assert m["information_ratio_vs_buyhold"] is not None
    assert m["cost_drag"] > 0.0
    assert m["net_total_return"] < m["gross_total_return"]


@pytest.mark.skipif(not _corpus_available(), reason="the DCC long-history corpus is not on disk")
def test_the_record_is_written_to_the_mandatory_path(tmp_path):
    """The mandatory path RESOLVES as declared; the WRITE itself goes to a TEMP path.

    A test may READ a delivered record and must NEVER write one. This call used to write
    ``out/wave_sharpe/V1.json`` in place, so every suite run destroyed the bytes V1 delivered -- the
    same defect as the S2 rewrite, in a second file. The path resolution is still pinned; the write
    is redirected into ``tmp_path``.
    """
    record = _record()
    resolved = vs._repo(vs.RECORD_PATH)
    assert resolved == os.path.join(ROOT, "out", "wave_sharpe", "V1.json")
    target = str(tmp_path / "V1.json")
    path = vs.write_record(record, path=target)
    assert path == target
    assert path != resolved, "a test must never write the delivered record"
    with open(path, encoding="utf-8") as fh:
        on_disk = json.load(fh)
    assert on_disk["unit"] == "V1"
    assert on_disk["wave"] == "WAVE_SHARPE"


@pytest.mark.skipif(not _corpus_available(), reason="the DCC long-history corpus is not on disk")
def test_the_record_states_the_weighting_rule_in_words():
    rule = _record()["weighting_rule_in_words"].lower()
    assert "inverse" in rule and "volatil" in rule
    assert "market-neutral" in rule or "market neutral" in rule


@pytest.mark.skipif(not _corpus_available(), reason="the DCC long-history corpus is not on disk")
def test_the_record_reports_both_benchmarks_and_promotes_nothing():
    record = _record()
    entry = record["candidate"]
    assert entry["primary_benchmark"] == "cash"
    assert entry["secondary_benchmark"] == vs.SECONDARY_BENCHMARK
    assert entry["information_ratio"] is not None
    assert entry["information_ratio_vs_buyhold"] is not None
    assert record["promoted"] == []
    assert record["withheld"]["no_candidate_promoted"] is True
    assert record["withheld"]["count_withheld"] == 14
    assert record["both_benchmarks_reported"] is True
    secondary = record["gate_evidence_secondary_benchmark"]
    assert secondary["information_ratio"] == entry["information_ratio_vs_buyhold"]
    assert set(record["gate_evidence"]["checks"]) == set(vs.GATE_CONDITIONS)


@pytest.mark.skipif(not _corpus_available(), reason="the DCC long-history corpus is not on disk")
def test_the_record_carries_the_cost_decomposition_and_the_sweep():
    record = _record()
    decomposition = record["cost_decomposition"]
    assert decomposition["gross_total_return"] is not None
    assert decomposition["cost_drag"] is not None
    assert decomposition["net_total_return"] is not None
    assert decomposition["cost_drag"] > 0.0
    # The totals compound while the drag is a summed per-session charge, so the three do NOT
    # satisfy net = gross - cost_drag arithmetically. The record says so; the direction must hold.
    assert decomposition["net_total_return"] < decomposition["gross_total_return"]
    assert set(record["cost_sweep"]) == {"0.0", "5.0", "22.185"}


@pytest.mark.skipif(not _corpus_available(), reason="the DCC long-history corpus is not on disk")
def test_the_record_names_the_corpus_outlier_and_reports_the_bar_under_three_moments():
    record = _record()
    quality = record["data_quality"]
    assert quality is not None
    assert quality["outlier_session"]
    assert quality["culprit"]["symbol"]
    assert quality["bar_at_n_trials_after_as_measured"] is not None
    assert quality["bar_at_n_trials_after_without_the_outlier_session"] is not None
    assert quality["bar_at_n_trials_after_with_normal_moments"] is not None


@pytest.mark.skipif(not _corpus_available(), reason="the DCC long-history corpus is not on disk")
def test_the_record_reads_both_books_on_the_artefact_free_series():
    record = _record()
    finding = record["the_artefact_finding"]
    assert "ONE implausible corpus price" in finding["statement"]
    comparison = record["data_quality"]["construction_comparison"]
    assert comparison["equal_weight_book_annualized_sharpe_without_the_outlier_session"] is not None
    assert comparison[
        "inverse_volatility_book_annualized_sharpe_without_the_outlier_session"] is not None
    assert record["data_quality"]["outlier_session"] == "1994-10-31"


@pytest.mark.skipif(not _corpus_available(), reason="the DCC long-history corpus is not on disk")
def test_the_retired_region_is_eliminated_and_a_repeat_is_refused():
    record = _record()
    assert record["verdict"]["status"] == "retired"
    assert record["verdict"]["failed_conditions"] == ["deflated_sharpe_ge_0.97"]
    assert record["eliminated_regions"] == [vs.REGION_NAME]
    control = record["refusals_measured"][0]
    assert control["refused"] is True
    assert control["kind"] == "repeat_refused"
    assert vs.CANDIDATE_ID in control["matched_failures"]


@pytest.mark.skipif(not _corpus_available(), reason="the DCC long-history corpus is not on disk")
def test_the_record_states_the_sharpe_against_the_bar():
    record = _record()
    against = record["sharpe_vs_bar"]
    assert against["raw_sharpe"] is not None
    assert against["bar_at_n_trials_after"] is not None
    assert against["bar_at_n_trials_before"] is not None
    assert against["clears_the_bar"] is (against["raw_sharpe"] >= against["bar_at_n_trials_after"])


@pytest.mark.skipif(not _corpus_available(), reason="the DCC long-history corpus is not on disk")
def test_the_record_reports_n_trials_after_the_candidate():
    record = _record()
    assert record["registry"]["n_trials_before"] == xs.s2_registry().n_trials()
    assert record["registry"]["n_trials_after"] == record["registry"]["n_trials_before"] + 1
    assert record["registry"]["n_trials_source"] == "registry.n_trials()"
    assert record["candidate"]["n_trials"] == record["registry"]["n_trials_after"]


@pytest.mark.skipif(not _corpus_available(), reason="the DCC long-history corpus is not on disk")
def test_the_record_labels_every_claim():
    labels = _record()["labels"]
    assert labels["fetched"] and labels["inferred"] and labels["unverified"]


@pytest.mark.skipif(not _corpus_available(), reason="the DCC long-history corpus is not on disk")
def test_the_record_promises_no_result():
    text = json.dumps(_record()).lower()
    for word in ("ensure", "guarantee", "guarantees", "absolute alpha"):
        assert not re.search(r"\b%s\b" % re.escape(word), text), \
            "the record must not promise a result (%r)" % (word,)


def test_the_run_is_deterministic():
    prices, dates = _vol_panel()
    a = vs.run_vol_book(prices, lookback=2, n_side=2, rebalance_sessions=1, cost_bps=22.185)
    b = vs.run_vol_book(prices, lookback=2, n_side=2, rebalance_sessions=1, cost_bps=22.185)
    assert a["net_total_return"] == b["net_total_return"]
    assert a["turnover_total"] == b["turnover_total"]
