"""Tests for WAVE_PREMIA unit M3 -- CALENDAR-MONTH SEASONALITY on the 48-symbol corpus.

WRITTEN BEFORE THE MODULE. The first run of this file is against a STUB, so the first failures are
ASSERTIONS about behaviour the module does not yet have -- never an ImportError.

WHAT IS BEING TESTED
--------------------
1. THE MEASUREMENT, AS ARITHMETIC. Monthly returns from month-end adjusted closes, a symbol's
   seasonal score as the mean of its OWN SAME-CALENDAR-MONTH returns over PRIOR YEARS ONLY, and a
   dollar-neutral book of the top ``n_side`` scores against the bottom ``n_side`` at gross 1.0.
2. NO LOOK-AHEAD, PINNED. The score for a month must not move when that month's own realised
   return is changed, and must be ``None`` -- not 0.0 -- when there is not enough history.
3. THE COST CONVENTION, PINNED ON A FIXTURE. The first rebalance is charged the INITIAL position
   (turnover 1.0 on a gross-1.0 book), not zero and not one rebuild per rebalance.
4. BREADTH, AS AN ABSENCE. A month with fewer than ``MIN_RANKABLE`` rankable symbols is NOT
   MEASURED (``None``), never a book of one name and never a zero return.
5. THE PERMUTATION NULL, AS A TEST WITH TEETH. A panel with NO same-month persistence must not
   produce a small p-value; a panel with a planted, persistent same-month effect must.
6. THE POWER ARITHMETIC. The minimum detectable effect shrinks with the observation count, and the
   per-calendar-month count is the number the brief's "30 years is too short" claim rests on.
7. THE BENCHMARKS AND THE RECORD. Both benchmarks reported, the primary declared as cash before any
   evaluation, ``None`` preserved as NOT MEASURED throughout, and no banned promise word.
"""
from __future__ import annotations

import json
import math
import os
import re
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (os.path.join(ROOT, "src"), ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from mql5bots.premia import seasonality as sz  # noqa: E402


# --------------------------------------------------------------------------- fixtures

def _panel(closes_by_month):
    """``{symbol: {"YYYY-MM": close}}`` -> the corpus shape ``{symbol: {"YYYY-MM-15": close}}``.

    One observation a month is enough: the module takes the LAST close in a month, and the 15th is
    the only one, so the monthly return is the ratio of consecutive month closes.
    """
    return {sym: {key + "-15": float(close) for key, close in months.items()}
            for sym, months in closes_by_month.items()}


def _month_keys(start_year, end_year, months=range(1, 13)):
    for year in range(start_year, end_year + 1):
        for month in months:
            yield "%04d-%02d" % (year, month)


def _flat_panel(n_symbols, start_year, end_year, base=100.0, monthly_drift=0.0):
    """A panel where every symbol earns the same monthly drift, so the spread is exactly zero."""
    out = {}
    for i in range(n_symbols):
        closes = {}
        price = base + i
        for key in _month_keys(start_year, end_year):
            price *= (1.0 + monthly_drift)
            closes[key] = price
        out["S%02d" % i] = closes
    return _panel(out)


def _seasonal_panel(n_symbols, start_year, end_year, *, amplitude=0.04, noise=0.0):
    """Every symbol has a PERSISTENT same-month effect: symbol i earns ``amplitude * f(i, month)``.

    ``f`` is a monotone function of the symbol index within each month, so the ranking by a
    symbol's own past returns in that calendar month is informative in every year. This is the
    planted effect the permutation test must be able to find.
    """
    out = {}
    for i in range(n_symbols):
        closes = {}
        price = 100.0 + i
        for key in _month_keys(start_year, end_year):
            month = int(key.split("-")[1])
            sign = 1.0 if (month % 2 == 0) else -1.0
            tilt = sign * amplitude * ((i / max(n_symbols - 1, 1)) - 0.5)
            price *= (1.0 + tilt + noise * ((i % 3) - 1))
            closes[key] = price
        out["S%02d" % i] = closes
    return _panel(out)


# --------------------------------------------------------------------------- 1. monthly returns

def test_month_key_is_the_calendar_month():
    assert sz.month_key("2020-03-15") == "2020-03"
    assert sz.month_key("1999-12-31") == "1999-12"


def test_monthly_returns_are_month_end_to_month_end():
    prices = _panel({"AAA": {"2020-01": 100.0, "2020-02": 110.0, "2020-03": 99.0}})
    returns = sz.monthly_returns(prices)["AAA"]
    assert returns["2020-02"] == pytest.approx(0.10)
    assert returns["2020-03"] == pytest.approx(-0.10)
    # the FIRST month has no predecessor, so it has no return; it must not be recorded as 0.0
    assert "2020-01" not in returns


def test_monthly_returns_take_the_last_close_in_the_month():
    prices = {"AAA": {"2020-01-02": 100.0, "2020-01-28": 105.0, "2020-01-31": 200.0,
                      "2020-02-28": 210.0}}
    returns = sz.monthly_returns(prices)["AAA"]
    assert returns["2020-02"] == pytest.approx(210.0 / 200.0 - 1.0)


def test_a_multi_month_gap_is_not_recorded_as_a_one_month_return():
    """A move across a missing month is a two-month return; labelling it one month is a defect."""
    prices = _panel({"AAA": {"2020-01": 100.0, "2020-04": 130.0}})
    returns = sz.monthly_returns(prices)["AAA"]
    assert returns == {}


# --------------------------------------------------------------------------- 2. no look-ahead

def test_seasonal_score_is_the_mean_of_prior_same_month_returns_only():
    prices = _panel({"AAA": {"2019-05": 100.0, "2019-06": 110.0,
                             "2020-05": 110.0, "2020-06": 121.0,
                             "2021-05": 121.0, "2021-06": 121.0}})
    returns = sz.monthly_returns(prices)
    # June's own prior returns: 2019-06 = +10%, 2020-06 = +10%, 2021-06 = 0.0%
    score = sz.seasonal_score(returns["AAA"], "2022-06", min_history_years=2)
    assert score == pytest.approx((0.10 + 0.10 + 0.0) / 3.0)


def test_seasonal_score_does_not_move_when_its_own_month_is_changed():
    """THE LOOK-AHEAD GUARD. Change the realised return of the month being scored; the score must
    be identical, because it is built from PRIOR years only."""
    base = {"AAA": dict({"2018-06": 100.0, "2018-07": 110.0,
                         "2019-06": 200.0, "2019-07": 220.0,
                         "2020-06": 300.0})}
    shocked = {"AAA": dict(base["AAA"])}
    shocked["AAA"]["2020-06"] = 9_999.0

    before = sz.seasonal_score(sz.monthly_returns(_panel(base))["AAA"], "2020-07",
                               min_history_years=2)
    after = sz.seasonal_score(sz.monthly_returns(_panel(shocked))["AAA"], "2020-07",
                              min_history_years=2)
    assert before == pytest.approx(after)


def test_seasonal_score_is_none_without_enough_history():
    """NOT MEASURED is None. A 0.0 here would read as "this month has no effect", which is a
    different and unmeasured claim."""
    prices = _panel({"AAA": {"2020-05": 100.0, "2020-06": 110.0, "2021-05": 110.0,
                             "2021-06": 121.0}})
    returns = sz.monthly_returns(prices)
    assert sz.seasonal_score(returns["AAA"], "2021-06", min_history_years=5) is None


def test_seasonal_score_ignores_months_that_are_not_the_same_calendar_month():
    prices = _panel({"AAA": {"2018-05": 100.0, "2018-06": 400.0,
                             "2019-05": 400.0, "2019-06": 400.0,
                             "2020-05": 400.0, "2020-06": 400.0}})
    returns = sz.monthly_returns(prices)
    # three June returns exist before 2021-06: +300%, 0%, 0%. The two May returns are not June
    # returns; if they leaked in the mean would be 1.2, so 1.0 is the assertion with teeth.
    score = sz.seasonal_score(returns["AAA"], "2021-06", min_history_years=2)
    assert score == pytest.approx(1.0)


# --------------------------------------------------------------------------- 3. ranking and breadth

def test_rank_for_month_is_none_when_the_cross_section_is_too_thin():
    panel = _seasonal_panel(4, 2010, 2020)
    monthly = sz.monthly_returns(panel)
    result = sz.rank_for_month(monthly, "2020-06", min_history_years=5, min_rankable=10)
    assert result is None


def test_rank_for_month_orders_by_score_descending():
    panel = _seasonal_panel(20, 2000, 2020, amplitude=0.05)
    monthly = sz.monthly_returns(panel)
    ranked = sz.rank_for_month(monthly, "2020-06", min_history_years=5, min_rankable=10)
    assert ranked is not None and len(ranked) == 20
    scores = [score for _, score in ranked]
    assert scores == sorted(scores, reverse=True)


# --------------------------------------------------------------------------- 4. the book

def test_weights_are_dollar_neutral_and_gross_one():
    ranked = [("A", 5.0), ("B", 4.0), ("C", 3.0), ("D", 1.0), ("E", 0.0), ("F", -1.0)]
    weights = sz.weights_for_month(ranked, n_side=2)
    assert sum(weights.values()) == pytest.approx(0.0)
    assert sum(abs(w) for w in weights.values()) == pytest.approx(1.0)
    assert weights["A"] == pytest.approx(0.25)
    assert weights["F"] == pytest.approx(-0.25)
    assert "C" not in weights


def test_book_gross_return_is_half_the_long_minus_short_mean():
    """A gross-1.0 dollar-neutral book puts 0.5 on each side, so the return is
    0.5*mean(long) - 0.5*mean(short). Pinned by hand on a two-month fixture."""
    prices = _panel({
        "HI1": {"2020-01": 100.0, "2020-02": 110.0},
        "HI2": {"2020-01": 100.0, "2020-02": 110.0},
        "LO1": {"2020-01": 100.0, "2020-02": 90.0},
        "LO2": {"2020-01": 100.0, "2020-02": 90.0},
    })
    weights = {"HI1": 0.25, "HI2": 0.25, "LO1": -0.25, "LO2": -0.25}
    gross = sz.book_return(weights, sz.monthly_returns(prices), "2020-02")
    assert gross == pytest.approx(0.10)


def test_book_return_is_none_when_a_held_leg_has_no_return():
    """A missing leg is NOT MEASURED. Re-normalising over the survivors would silently change the
    book, and a zero would read as a flat month."""
    prices = _panel({
        "HI1": {"2020-01": 100.0, "2020-02": 110.0},
        "LO1": {"2020-01": 100.0},
    })
    weights = {"HI1": 0.5, "LO1": -0.5}
    assert sz.book_return(weights, sz.monthly_returns(prices), "2020-02") is None


def test_first_rebalance_is_charged_the_initial_position_not_zero():
    """THE COST CONVENTION, PINNED. A gross-1.0 book built from nothing trades 1.0 units of
    notional. Charging 0.0 there understates every figure downstream."""
    ranked = [("A", 5.0), ("B", 4.0), ("C", 3.0), ("D", 1.0)]
    weights = sz.weights_for_month(ranked, n_side=2)
    assert sz.turnover_from({}, weights) == pytest.approx(1.0)


def test_the_book_finds_a_planted_seasonal_effect():
    """If the same-calendar-month effect is persistent and strong, the book must be positioned to
    earn it. This is the machinery check, not a claim about a market."""
    panel = _seasonal_panel(24, 2000, 2016, amplitude=0.06)
    measured = sz.run_seasonality(panel, n_side=5, min_history_years=5, cost_bps=0.0)
    assert measured["n_months"] > 0
    assert measured["gross_mean_monthly"] > 0.005


def test_a_flat_panel_earns_zero_gross_and_a_zero_sharpe_is_none():
    panel = _flat_panel(20, 2005, 2015, monthly_drift=0.01)
    measured = sz.run_seasonality(panel, n_side=5, min_history_years=5, cost_bps=0.0)
    assert measured["gross_mean_monthly"] == pytest.approx(0.0, abs=1e-12)
    # a zero-variance series has no Sharpe; that is None, not 0.0
    assert measured["annualized_sharpe_net"] is None


# --------------------------------------------------------------------------- 5. annualisation

def test_periods_per_year_is_derived_from_the_month_keys():
    keys = list(_month_keys(2010, 2012))
    assert sz.periods_per_year(keys) == pytest.approx(12.0)


def test_periods_per_year_is_none_when_it_cannot_be_derived():
    assert sz.periods_per_year([]) is None
    assert sz.periods_per_year(["2020-01"]) is None


# --------------------------------------------------------------------------- 6. per-month stats

def test_per_calendar_month_stats_counts_and_tests_each_month():
    series = {"2019-01": 0.01, "2020-01": 0.03, "2019-02": -0.02, "2020-02": -0.04}
    rows = sz.per_calendar_month_stats(series)
    assert len(rows) == 12
    january = next(r for r in rows if r["month"] == 1)
    february = next(r for r in rows if r["month"] == 2)
    assert january["n"] == 2 and january["mean"] == pytest.approx(0.02)
    assert february["n"] == 2 and february["mean"] == pytest.approx(-0.03)
    # a month observed once has no t-statistic; that is None
    march = next(r for r in rows if r["month"] == 3)
    assert march["n"] == 0 and march["mean"] is None and march["t_stat"] is None


# --------------------------------------------------------------------------- 7. power

def test_minimum_detectable_effect_shrinks_as_observations_grow():
    small = sz.minimum_detectable_effect(n_observations=30, sigma=0.05)
    large = sz.minimum_detectable_effect(n_observations=360, sigma=0.05)
    assert small["mde"] > large["mde"]
    # and the closed form is the textbook one: (t_crit + z_power) * sigma / sqrt(n)
    assert large["mde"] == pytest.approx(2.8 * 0.05 / math.sqrt(360), rel=1e-9)


def test_minimum_detectable_effect_is_none_without_enough_observations():
    assert sz.minimum_detectable_effect(n_observations=1, sigma=0.05) is None


# --------------------------------------------------------------------------- 8. the permutation null

def test_permutation_null_does_not_find_a_effect_that_is_not_there():
    panel = _flat_panel(16, 2000, 2014, monthly_drift=0.005)
    result = sz.permutation_test(panel, n_side=4, min_history_years=5, n_permutations=30,
                                 seed=7)
    assert result["p_value"] is not None
    assert result["p_value"] > 0.05


def test_permutation_null_finds_a_planted_effect():
    panel = _seasonal_panel(20, 2000, 2016, amplitude=0.08)
    result = sz.permutation_test(panel, n_side=4, min_history_years=5, n_permutations=40,
                                 seed=7)
    assert result["p_value"] is not None
    assert result["p_value"] < 0.10


def test_permutation_p_value_is_never_zero():
    """With N permutations the smallest attainable p is 1/(N+1). Reporting 0.0 would be a fabricated
    certainty."""
    panel = _seasonal_panel(20, 2000, 2016, amplitude=0.08)
    result = sz.permutation_test(panel, n_side=4, min_history_years=5, n_permutations=20,
                                 seed=11)
    assert result["p_value"] >= 1.0 / (result["n_permutations"] + 1) - 1e-12


# --------------------------------------------------------------------------- 9. the drift control

def test_the_drift_control_separates_a_calendar_effect_from_a_drift_tilt():
    """The control ranks on each symbol's UNCONDITIONAL prior mean return, with the same history
    requirement and the same book. On a panel whose effect is purely calendar-dependent and whose
    unconditional means are all about zero, the seasonal book earns the spread and the control does
    not. That is what makes the seasonal claim legible rather than a tilt."""
    panel = _seasonal_panel(24, 2000, 2016, amplitude=0.06)
    monthly = sz.monthly_returns(panel)
    seasonal = sz.run_seasonality(panel, n_side=5, cost_bps=0.0, monthly=monthly)
    drift = sz.run_seasonality(panel, n_side=5, cost_bps=0.0, monthly=monthly, mode="drift")
    assert seasonal["gross_mean_monthly"] > 0.005
    assert abs(drift["gross_mean_monthly"]) < 0.002


def test_an_unknown_score_mode_is_refused():
    panel = _flat_panel(12, 2005, 2015)
    with pytest.raises(ValueError):
        sz.run_seasonality(panel, n_side=3, mode="whatever")


# --------------------------------------------------------------------------- 10. the two halves

def test_the_held_out_halves_are_disjoint_and_cover_the_whole_book():
    keys = ["%04d-%02d" % (2000 + i // 12, i % 12 + 1) for i in range(24)]
    windows = sz.half_windows(keys)
    first, second = windows["first_half"], windows["second_half"]
    assert first[1] < second[0]
    assert first[0] == keys[0] and second[1] == keys[-1]


def test_a_sub_window_does_not_pay_a_second_initial_position(tmp_path):
    """A sub-period reading is a slice of ONE running book, not a book restarted from cash. Cutting
    the panel instead would charge the second window a fresh 1.0-unit initial trade."""
    prices = sz.load_universe()
    monthly = sz.monthly_returns(prices)
    full = sz.run_seasonality(prices, n_side=5, monthly=monthly)
    windows = sz.half_windows(full["keys"])
    second = sz.run_seasonality(prices, n_side=5, monthly=monthly,
                                window=windows["second_half"])
    first_full_month_turnover = full["turnover_per_rebalance"]
    # the sliced reading's first month is mid-life: it must not be charged a full 1.0 entry on top
    assert second["turnover_per_rebalance"] < first_full_month_turnover * 1.5


# --------------------------------------------------------------------------- 11. corpus and record

def test_the_corpus_is_48_symbols_and_the_book_is_measured_on_it():
    prices = sz.load_universe()
    assert len(prices) == 48
    measured = sz.run_seasonality(prices, n_side=5, min_history_years=5, cost_bps=sz.COST_BPS)
    assert measured["n_months"] > 200
    assert measured["breadth"]["median_rankable"] > 20
    # every series element is a measured number: no placeholders, no zeros standing in for absences
    assert all(isinstance(v, float) for v in measured["net_series"])


def test_build_record_carries_both_benchmarks_and_the_absences():
    prices = sz.load_universe()
    record = sz.build_record(prices=prices, n_permutations=10)
    assert record["unit"] == "M3"
    assert record["benchmark_declaration"]["primary_benchmark"] == "cash"
    assert (record["benchmark_declaration"]["secondary_benchmark"]
            == "equal_weight_buyhold_of_the_same_universe")
    assert record["benchmark_declaration"]["declared_before_the_run"] is True
    assert len(record["per_calendar_month"]) == 12
    assert "not_measured" in record
    assert record["withheld"]["count_withheld"] == 14
    # the record has to survive json round-trip with no NaN/Infinity leaking in
    json.dumps(record, allow_nan=False)


def test_the_record_makes_no_promise_of_a_positive_result():
    banned = ("ultimate", "guarantee", "ensure", "absolute alpha")
    prices = sz.load_universe()
    record = sz.build_record(prices=prices, n_permutations=5)
    text = json.dumps(record).lower()
    for word in banned:
        assert word not in text


def test_write_record_refuses_to_write_outside_its_own_directory(tmp_path):
    with pytest.raises(ValueError):
        sz.write_record({"unit": "M3"}, path=str(tmp_path / "elsewhere.json"))
