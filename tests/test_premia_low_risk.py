"""Tests for WAVE_PREMIA unit M2 -- the low-risk anomaly, tested against a prediction stated first.

WRITTEN BEFORE THE MODULE. The first run of this file is against a STUB, so the first failures are
ASSERTIONS about behaviour the module does not yet have -- never an ImportError.

WHAT IS UNDER TEST
------------------
1. THE DECLARATION. The prediction is directional and is stated in the module BEFORE the run: the
   net spread of the low-volatility leg against the high-volatility leg is POSITIVE, and a mean at
   or below zero FALSIFIES the anomaly on this universe. The benchmark is declared before the run
   and BOTH benchmarks are reported: cash (the book is market-neutral) and buy-and-hold of the long
   leg. The universe statement says, in words, that 48 survivors are not a cross-section.
2. THE SORT. What is ranked (each instrument's own trailing volatility), over what window, and how
   the book is formed (low end long, high end short, dollar-neutral, gross 1.0, executed one
   session late). The synthetic panels pin the arithmetic by hand.
3. THE COST CONVENTION. Charged on the traded notional at the measured figure, and a book whose
   ranking never changes must pay the INITIAL position once -- not a rebuild per rebalance.
4. THE VERDICT IS DERIVED. A negative spread returns "falsified"; a positive spread that is not
   distinguishable from zero is NOT reported as support.
5. THE DEFLATOR. Every deflated-Sharpe call site in the module declares its basis (checked with the
   suite's own U4 scanner, not a copy of it), and the two honest bases agree on the book's series.
6. THE RECORD. ``out/wave_premia/M2.json`` holds the prediction, the spread, both IRs and the
   verdict. Tests WRITE ONLY to a temp path -- the delivered record is read, never written.
"""
from __future__ import annotations

import datetime as _dt
import importlib.util
import json
import os
import re
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (os.path.join(ROOT, "src"), ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from mql5bots.premia import low_risk as lr                      # noqa: E402


# --------------------------------------------------------------------------- synthetic panels

def _closes(returns, start=100.0):
    """Closes implied by a list of session returns: ``closes[t] = closes[t-1] * (1 + r[t-1])``."""
    out = [float(start)]
    for r in returns:
        out.append(out[-1] * (1.0 + r))
    return out


def _panel(closes_by_symbol):
    dates = [( _dt.date(2020, 1, 1) + _dt.timedelta(days=i)).isoformat()
             for i in range(len(next(iter(closes_by_symbol.values()))))]
    return {sym: {dates[i]: float(closes[i]) for i in range(len(dates))}
            for sym, closes in closes_by_symbol.items()}, dates


def _oscillating(n, drift, amplitude):
    """``n`` returns alternating ``drift + a`` / ``drift - a``: a KNOWN mean and a KNOWN sd."""
    return [drift + (amplitude if i % 2 == 0 else -amplitude) for i in range(n)]


def _vol_sorted_panel(n=60):
    """Four names whose volatility order is fixed by amplitude and whose drift order is reversed.

    ``AAA`` is the LOWEST volatility and the HIGHEST drift; ``DDD`` is the highest volatility and the
    lowest drift -- the ordering the betting-against-beta prediction needs. The book is therefore
    long ``AAA`` and short ``DDD``, and the spread's mean is ``0.5 * (d_AAA - d_DDD)``.
    """
    specs = {"AAA": (0.0010, 0.010), "BBB": (0.0005, 0.020),
             "CCC": (-0.0005, 0.030), "DDD": (-0.0010, 0.040)}
    closes = {sym: _closes(_oscillating(n, d, a)) for sym, (d, a) in specs.items()}
    return _panel(closes)


# --------------------------------------------------------------------------- 1. the declaration

def test_module_states_the_definition_in_words():
    doc = (lr.__doc__ or "").lower()
    for token in ("volatil", "trailing", "market-neutral", "cash", "long leg", "survivor"):
        assert token in doc, "the module must state %r in words" % (token,)


def test_primary_benchmark_is_cash_and_declared_as_a_constant():
    assert lr.PRIMARY_BENCHMARK == "cash"


def test_the_secondary_benchmark_is_the_long_leg():
    assert lr.SECONDARY_BENCHMARK
    assert lr.SECONDARY_BENCHMARK != lr.PRIMARY_BENCHMARK
    assert "long_leg" in lr.SECONDARY_BENCHMARK
    assert lr.CONTEXT_BENCHMARK not in (lr.PRIMARY_BENCHMARK, lr.SECONDARY_BENCHMARK)


def test_the_benchmark_is_declared_before_the_prediction_and_the_run():
    assert lr.BENCHMARK_DECLARED_AT <= lr.PREDICTION_DECLARED_AT < lr.EVALUATED_AT


def test_the_prediction_is_directional_and_stated_before_the_run():
    prediction = lr.PREDICTION
    assert prediction, "the prediction must be a declared record, not a comment"
    assert prediction["direction"] == "positive"
    text = json.dumps(prediction, default=str).lower()
    assert "positive" in text
    assert "falsif" in text, "a prediction that cannot be falsified is not a prediction"
    assert "zero" in text, "the decision rule must name the boundary it is judged against"
    assert str(prediction.get("stated_at")) == lr.PREDICTION_DECLARED_AT


def test_the_prediction_names_the_mechanism_that_could_falsify_it_here():
    """The survivor universe has a specific failure mode; stating it in advance is the test."""
    text = json.dumps(lr.PREDICTION, default=str).lower()
    assert "survivor" in text
    assert "high-volatility leg" in text or "high volatility leg" in text


def test_the_prediction_separates_the_falsifier_from_the_expected_negative_benchmark():
    """Losing to buy-and-hold is arithmetic for a neutral book; it is NOT the falsifier."""
    text = json.dumps(lr.PREDICTION, default=str).lower()
    assert "buy-and-hold" in text or "buy and hold" in text
    assert "arithmetic" in text or "no net" in text


def test_survivorship_statement_says_48_survivors_are_not_a_cross_section():
    text = lr.SURVIVORSHIP_STATEMENT.lower()
    assert "48" in text
    assert "cross-section" in text or "cross section" in text
    assert "not" in text
    assert "surviv" in text


def test_source_promises_no_positive_result():
    """The brief's own banned vocabulary, checked on the module.

    Deliberately NOT a second copy of the programme's market-claim vocabulary
    (``tests/test_grounding_guard.py`` already enforces that tree-wide): duplicating a guard here
    would only add a way for one of the two to drift.
    """
    path = os.path.join(ROOT, "src", "mql5bots", "premia", "low_risk.py")
    with open(path, encoding="utf-8") as handle:
        text = handle.read().lower()
    for word in ("ensure", "guarantee", "guarantees", "ultimate", "absolute alpha"):
        assert not re.search(r"\b%s\b" % re.escape(word), text), \
            "the module must not promise a result (%r)" % (word,)


# --------------------------------------------------------------------------- 2. the sort

def test_trailing_volatility_matches_the_hand_computation():
    """Two returns +1%/-1% have sample sd ``sqrt(2) * 0.01`` -- annualised by ``sqrt(252)``."""
    returns = [[0.01], [-0.01], [0.01], [-0.01]]
    vol = lr.rolling_volatility(returns, lookback=2, min_obs=2)
    expected = (2.0 ** 0.5) * 0.01 * (lr.TRADING_DAYS ** 0.5)
    assert float(vol[1][0]) == pytest.approx(expected, rel=1e-9)


def test_trailing_volatility_is_none_below_the_minimum_observation_count():
    returns = [[0.01], [-0.01], [0.02]]
    vol = lr.rolling_volatility(returns, lookback=5, min_obs=4)
    assert vol[2][0] is None or vol[2][0] != vol[2][0], \
        "a window with too few observations is NOT MEASURED, never a volatility of zero"


def test_ranking_is_ascending_low_volatility_first():
    vols = [0.30, 0.12, 0.55, 0.21]
    prices = [10.0, 10.0, 10.0, 10.0]
    ranked = lr.ranked_by_volatility(vols, prices, ["AAA", "BBB", "CCC", "DDD"])
    assert [sym for sym, _ in ranked] == ["BBB", "DDD", "AAA", "CCC"]


def test_a_name_without_a_price_at_the_session_is_not_ranked():
    vols = [0.30, 0.12, 0.55, None]
    prices = [10.0, 10.0, 10.0, 10.0]
    ranked = lr.ranked_by_volatility(vols, prices, ["AAA", "BBB", "CCC", "DDD"])
    assert [sym for sym, _ in ranked] == ["BBB", "AAA", "CCC"]
    prices2 = [10.0, 10.0, 10.0, float("nan")]
    assert len(lr.ranked_by_volatility(vols, prices2, ["A", "B", "C", "D"])) == 3, \
        "a NaN price is the same absence as a NaN volatility: the name is dropped, not zeroed"


def test_target_weights_are_dollar_neutral():
    prices, dates = _vol_sorted_panel()
    weights = lr.target_weights(prices, dates, 30, lookback=20, n_side=2)
    assert weights
    assert abs(sum(weights.values())) < 1e-12


def test_target_weights_gross_is_one():
    prices, dates = _vol_sorted_panel()
    weights = lr.target_weights(prices, dates, 30, lookback=20, n_side=2)
    assert abs(sum(abs(v) for v in weights.values()) - 1.0) < 1e-12


def test_target_weights_hold_the_low_end_long_and_the_high_end_short():
    prices, dates = _vol_sorted_panel()
    weights = lr.target_weights(prices, dates, 30, lookback=20, n_side=1)
    assert weights == {"AAA": 0.5, "DDD": -0.5}, \
        "the lowest-volatility name must be long and the highest short -- that is the anomaly"


def test_an_underfilled_ranking_forms_no_book():
    prices, dates = _vol_sorted_panel()
    assert lr.target_weights(prices, dates, 30, lookback=20, n_side=3) == {}, \
        "an empty book is not a book of zeros"


# --------------------------------------------------------------------------- 3. the book

def test_the_book_return_is_half_the_long_leg_minus_half_the_short_leg():
    prices, dates = _vol_sorted_panel()
    measured = lr.run_book(prices, lookback=20, n_side=1, rebalance_sessions=5, cost_bps=0.0,
                           min_vol_observations=2)
    assert measured["book_formed"]
    for gross, long_ret, short_ret in zip(measured["gross_series"],
                                          measured["long_leg_series"],
                                          measured["short_leg_series"]):
        assert gross == pytest.approx(0.5 * (long_ret - short_ret), abs=1e-12)


def test_a_panel_whose_low_vol_leg_rises_shows_a_positive_spread():
    prices, dates = _vol_sorted_panel()
    measured = lr.run_book(prices, lookback=20, n_side=1, rebalance_sessions=5, cost_bps=0.0,
                           min_vol_observations=2)
    expected = 0.5 * (0.0010 - (-0.0010))
    assert measured["spread_mean_per_session"] == pytest.approx(expected, abs=5e-4)
    assert measured["spread_mean_per_session"] > 0.0


def test_cost_is_charged_on_the_traded_notional_only():
    prices, dates = _vol_sorted_panel()
    gross = lr.run_book(prices, lookback=20, n_side=1, rebalance_sessions=5, cost_bps=0.0,
                        min_vol_observations=2)
    charged = lr.run_book(prices, lookback=20, n_side=1, rebalance_sessions=5,
                          cost_bps=lr.COST_BPS, min_vol_observations=2)
    assert charged["turnover_total"] == pytest.approx(gross["turnover_total"], rel=1e-12)
    assert charged["cost_drag"] == pytest.approx(lr.COST_BPS / 1e4 * charged["turnover_total"],
                                                 rel=1e-12)
    assert charged["net_total_return"] < gross["net_total_return"]


def test_a_book_whose_ranking_never_changes_pays_the_initial_position_once():
    """The cost-convention probe: a frozen ranking must NOT pay a rebuild per rebalance."""
    prices, dates = _vol_sorted_panel(n=40)
    measured = lr.run_book(prices, lookback=20, n_side=1, rebalance_sessions=5,
                           cost_bps=lr.COST_BPS, min_vol_observations=2)
    assert measured["rebalances"] >= 3, "the probe needs several rebalances to mean anything"
    assert measured["turnover_total"] == pytest.approx(1.0, abs=1e-12), \
        ("a ranking that never changes trades once, into the book, for gross 1.0; a reading of "
         "%r is a per-rebalance rebuild" % (measured["turnover_total"],))


def test_zero_cost_leaves_gross_and_net_equal():
    prices, dates = _vol_sorted_panel()
    measured = lr.run_book(prices, lookback=20, n_side=1, rebalance_sessions=5, cost_bps=0.0,
                           min_vol_observations=2)
    assert measured["net_total_return"] == pytest.approx(measured["gross_total_return"], abs=1e-12)
    assert measured["cost_drag"] == pytest.approx(0.0, abs=1e-15)


def test_a_session_with_an_unmeasured_held_return_is_dropped_not_zeroed():
    prices, dates = _vol_sorted_panel(n=40)
    full = lr.run_book(prices, lookback=20, n_side=1, rebalance_sessions=5, cost_bps=0.0,
                       min_vol_observations=2)
    holed = {sym: dict(series) for sym, series in prices.items()}
    dropped_date = full["dates"][len(full["dates"]) // 2]
    del holed["AAA"][dropped_date]
    measured = lr.run_book(holed, lookback=20, n_side=1, rebalance_sessions=5, cost_bps=0.0,
                           min_vol_observations=2)
    assert measured["n_unmeasured_sessions"] >= 1
    assert dropped_date in measured["unmeasured_sessions"]
    assert measured["n_observations"] == full["n_observations"] - measured["n_unmeasured_sessions"]


def test_the_long_leg_benchmark_is_the_long_leg_at_the_books_long_notional():
    prices, dates = _vol_sorted_panel()
    measured = lr.run_book(prices, lookback=20, n_side=1, rebalance_sessions=5, cost_bps=0.0,
                           min_vol_observations=2)
    for bench, long_ret in zip(measured["benchmark_series"], measured["long_leg_series"]):
        assert bench == pytest.approx(0.5 * long_ret, abs=1e-12)


def test_the_universe_context_benchmark_is_the_equal_weight_panel():
    prices, dates = _vol_sorted_panel()
    measured = lr.run_book(prices, lookback=20, n_side=1, rebalance_sessions=5, cost_bps=0.0,
                           min_vol_observations=2)
    assert len(measured["universe_series"]) == len(measured["net_series"])
    assert all(isinstance(x, float) for x in measured["universe_series"])


def test_both_information_ratios_are_reported():
    prices, dates = _vol_sorted_panel()
    measured = lr.run_book(prices, lookback=20, n_side=1, rebalance_sessions=5,
                           cost_bps=lr.COST_BPS, min_vol_observations=2)
    assert measured["information_ratio"] is not None
    assert measured["information_ratio_vs_long_leg"] is not None
    assert measured["primary_benchmark"] == lr.PRIMARY_BENCHMARK
    assert measured["secondary_benchmark"] == lr.SECONDARY_BENCHMARK


def test_the_spread_carries_a_t_statistic_and_its_observation_count():
    stats = lr.spread_stats([0.001] * 50 + [-0.001] * 50)
    assert stats["n_observations"] == 100
    assert stats["mean_per_session"] == pytest.approx(0.0, abs=1e-15)
    assert stats["t_stat"] == pytest.approx(0.0, abs=1e-9)
    assert stats["annualized_mean"] == pytest.approx(0.0, abs=1e-12)


def test_a_constant_series_has_no_t_statistic():
    stats = lr.spread_stats([0.001] * 20)
    assert stats["t_stat"] is None, "a zero-variance series has no defined t, never an infinite one"


def test_an_empty_book_measures_nothing_not_zero():
    prices, dates = _vol_sorted_panel()
    measured = lr.run_book(prices, lookback=500, n_side=1, rebalance_sessions=5,
                           cost_bps=lr.COST_BPS, min_vol_observations=2)
    assert measured["book_formed"] is False
    assert measured["net_total_return"] is None
    assert measured["spread_mean_per_session"] is None
    assert measured["n_observations"] == 0


# --------------------------------------------------------------------------- 4. the verdict

def test_a_negative_spread_is_a_falsification():
    verdict = lr.verdict_from({"spread_net_mean_per_session": -0.00004, "spread_net_t": -3.2,
                               "n_observations": 9000})
    assert verdict["state"] == "falsified"
    assert "falsif" in verdict["reason"].lower()


def test_a_positive_and_distinguishable_spread_is_supported():
    verdict = lr.verdict_from({"spread_net_mean_per_session": 0.00004, "spread_net_t": 3.2,
                               "n_observations": 9000})
    assert verdict["state"] == "supported"
    assert verdict["distinguishable"] is True


def test_a_positive_but_indistinguishable_spread_is_indeterminate():
    verdict = lr.verdict_from({"spread_net_mean_per_session": 0.000004, "spread_net_t": 0.4,
                               "n_observations": 9000})
    assert verdict["state"] == "indeterminate"
    assert verdict["distinguishable"] is False
    assert "not distinguishable" in verdict["reason"].lower()


def test_no_measurement_yields_a_not_measured_verdict():
    for magnitude in (None,):
        verdict = lr.verdict_from({"spread_net_mean_per_session": magnitude,
                                   "spread_net_t": None, "n_observations": 0})
        assert verdict["state"] == "not_measured"
        assert verdict["distinguishable"] is None


def test_the_verdict_never_reports_a_negative_spread_as_a_pass():
    for t_stat in (-0.1, -0.9, -1.96, -6.0):
        verdict = lr.verdict_from({"spread_net_mean_per_session": -1e-6, "spread_net_t": t_stat,
                                   "n_observations": 9000})
        assert verdict["state"] != "supported", t_stat
        assert verdict["state"] == "falsified", t_stat


# --------------------------------------------------------------------------- 5. the deflator

def _u4_scanner():
    """The suite's OWN deflated-Sharpe scanner, loaded by path -- not a second copy of the rules."""
    path = os.path.join(ROOT, "tests", "test_deflator_call_sites.py")
    spec = importlib.util.spec_from_file_location("_u4_call_site_scanner", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_deflated_sharpe_call_site_in_this_module_declares_its_basis():
    scanner = _u4_scanner()
    path = os.path.join(ROOT, "src", "mql5bots", "premia", "low_risk.py")
    with open(path, encoding="utf-8") as handle:
        source = handle.read()
    offenders = scanner.scan_source(source, "src/mql5bots/premia/low_risk.py")
    assert not offenders, "undeclared deflated-Sharpe basis:\n%s" % scanner._format(offenders)


def test_the_two_declared_bases_agree_on_the_books_series():
    prices, dates = _vol_sorted_panel(n=80)
    measured = lr.run_book(prices, lookback=20, n_side=1, rebalance_sessions=5, cost_bps=0.0,
                           min_vol_observations=2)
    bases = lr.deflated_sharpe_both_bases(measured["net_series"], n_trials=25.0,
                                          trial_sharpe_variance=1e-4)
    assert bases["phi_z_per_period"] is not None
    assert bases["phi_z_annualised"] == pytest.approx(bases["phi_z_per_period"], rel=1e-9), \
        "the two honest bases are the same number when both are DECLARED"


def test_n_trials_is_derived_from_the_registry_and_the_family_grows_it():
    before = lr.registry_before().n_trials()
    registry = lr.m2_registry()
    assert registry.n_trials() == before + len(lr.trial_family())
    assert registry.n_trials() > before


def test_the_deflated_bar_rises_with_the_family_breadth():
    low = lr.deflation_bar_for(n_trials=13.0, trial_sharpe_variance=1e-4, sample_length=5000.0,
                               skew=0.0, kurtosis=3.0)
    high = lr.deflation_bar_for(n_trials=25.0, trial_sharpe_variance=1e-4, sample_length=5000.0,
                                skew=0.0, kurtosis=3.0)
    assert low is not None and high is not None
    assert high > low, "the deflation is live only if more breadth demands a higher Sharpe"


# --------------------------------------------------------------------------- 6. the corpus and the record

@pytest.fixture(scope="module")
def corpus_prices():
    return lr.load_universe()


@pytest.fixture(scope="module")
def primary_measurement(corpus_prices):
    return lr.run_book(corpus_prices)


@pytest.fixture(scope="module")
def delivered_record(corpus_prices):
    return lr.run_m2(prices=corpus_prices)


def test_the_corpus_is_the_48_symbol_panel(corpus_prices):
    assert corpus_prices, "the corpus must be readable, or every number below is NOT MEASURED"
    assert len(corpus_prices) == 48
    assert sum(len(s) for s in corpus_prices.values()) == 392_321


def test_the_book_forms_on_the_corpus_and_reports_everything_required(primary_measurement):
    measured = primary_measurement
    assert measured["book_formed"] is True
    assert measured["n_observations"] > 8000
    for key in ("spread_mean_per_session", "spread_net_mean_per_session", "spread_t_stat",
                "spread_net_t", "information_ratio", "information_ratio_vs_long_leg",
                "net_total_return", "cost_drag", "deflated_sharpe_phi_z", "turnover_total"):
        assert key in measured, key
    assert measured["information_ratio"] is not None
    assert measured["information_ratio_vs_long_leg"] is not None


def test_the_outlier_scan_declares_its_rule_and_ran_after_the_declaration():
    assert lr.OUTLIER_SCAN_DECLARED_AT <= lr.OUTLIER_SCAN_RAN_AT
    assert lr.OUTLIER_K > 1.0 and 0.0 < lr.OUTLIER_FLOOR < 1.0


def test_the_record_carries_the_prediction_the_verdict_and_the_withheld_bots(delivered_record):
    record = delivered_record
    assert record["unit"] == "M2"
    assert record["prediction"]["direction"] == "positive"
    assert record["prediction"]["stated_at"] <= record["evaluated_at"]
    assert record["verdict"]["state"] in ("supported", "falsified", "indeterminate",
                                          "not_measured")
    assert record["verdict"]["state"] == record["measurement_verdict"]["state"], \
        "the record's verdict must be the DERIVED one, not a second, friendlier judgement"
    assert record["withheld"]["bots_withheld"] is True
    assert record["withheld"]["count_withheld"] == 14
    assert record["candidate"]["information_ratio"] is not None
    assert record["candidate"]["information_ratio_vs_long_leg"] is not None
    assert record["candidate"]["spread_net_mean_per_session"] is not None
    assert record["candidate"]["measured_cost_bps"] == lr.COST_BPS


def test_the_record_states_no_performance_claim(delivered_record):
    text = json.dumps(delivered_record, default=str).lower()
    for word in ("ensure", "guarantee", "ultimate", "absolute alpha", "outperforms"):
        assert word not in text, "the record must not promise a result (%r)" % (word,)
    assert delivered_record["no_performance_claim"]
    assert delivered_record["promoted"] == []


def test_write_record_writes_a_temp_path_and_leaves_the_delivered_record_alone(tmp_path,
                                                                              delivered_record):
    target = tmp_path / "M2.json"
    written = lr.write_record(delivered_record, path=str(target))
    assert os.path.isfile(written)
    with open(written, encoding="utf-8") as handle:
        reloaded = json.load(handle)
    assert reloaded["unit"] == "M2"
    assert reloaded["prediction"]["direction"] == "positive"
    delivered = os.path.join(ROOT, lr.RECORD_PATH)
    if os.path.isfile(delivered):
        assert os.path.abspath(written) != os.path.abspath(delivered)
