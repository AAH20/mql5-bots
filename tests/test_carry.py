"""tests/test_carry.py — the rate-differential (carry) signal. Behavioural contract, written BEFORE the module.

WHY THIS FAMILY EXISTS
  Every strategy falsified in this programme is the SAME SHAPE: a price pattern on a single
  instrument, measured against holding that instrument, all seven failing on the information
  ratio (out/wave_evolve/M1.json). This family is structurally different. The signal reads
  INTEREST RATES ONLY -- it never looks at the price it trades. The return source is the rate
  differential, accrued while the position is held, and it is independent of whether the traded
  price trends, chops or crashes.

WHAT THIS FILE PINS
  1. THE SERIES IT READS: the EUR leg is a MONTHLY rate and the USD leg is DAILY, so the monthly
     leg is only applied once its print could have existed -- a declared PUBLICATION LAG. The
     no-look-ahead property is asserted by changing a later print and requiring an earlier applied
     value to be UNCHANGED.
  2. THE DECISION SEMANTICS IN WORDS: hold the HIGHER-YIELDING leg. The differential is
     (EUR rate - USD rate); a positive differential means the EUR leg pays more, so the position
     is LONG EURUSD (+1). Asserted in BOTH directions, so the sign cannot be hard-wired.
  3. `None` IS NOT MEASURED, NEVER 0. A missing FRED print, an absent month and a session with no
     price are NOT MEASURED: they yield a FLAT book and are COUNTED, never read as a signal of
     zero and never as a measured 0.0 return.
  4. THE COST IS THE MEASURED ONE: 22.185 bps per unit of exposure change, charged on |delta|, so
     a reversal costs twice a single entry.
  5. RULE 1: THE BENCHMARK IS DECLARED BEFORE THE RUN AND BOTH ARE REPORTED. The strategy takes
     BOTH long and short EUR exposure, so it is DIRECTIONAL and its primary benchmark is
     buy-and-hold of the identical instrument on the identical window and axis; cash is the
     second, reported on every candidate whichever is primary.
  6. THE REGION IS DECLARED BEFORE THE EVALUATION, structurally (the detector's own ordering
     check), and the trial family is declared rather than implied.
  7. DETERMINISM: no clock, no RNG, no I/O in the signal path -- identical inputs give an
     identical decision stream.
  8. NO PROMISE OF A POSITIVE RESULT. The module source is scanned for the banned wording.

Run: pytest tests/test_carry.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import os

import pytest

from mql5bots.loop.registry import default_registry
from mql5bots.loop.repeat_detector import PostHocRegion, RepeatDetector
from mql5bots.shape import carry as C

#: The frozen measured cost of this programme, in basis points per unit of exposure change.
MEASURED_COST_BPS = 22.185


# --------------------------------------------------------------------------- helpers

def _days(start: str, count: int) -> list:
    """A contiguous daily session axis of ``count`` ISO dates starting at ``start``."""
    import datetime as _dt

    first = _dt.date.fromisoformat(start)
    return [(_dt.date.fromordinal(first.toordinal() + i)).isoformat() for i in range(count)]


# --------------------------------------------------------------------------- A. the reader

def test_read_fred_series_maps_a_missing_print_to_none_never_zero(tmp_path):
    path = tmp_path / "X.csv"
    path.write_text("observation_date,X\n2020-01-01,1.5\n2020-01-02,.\n2020-01-03,\n", encoding="utf-8")
    dates, values = C.read_fred_series(str(path))
    assert dates == ["2020-01-01", "2020-01-02", "2020-01-03"]
    assert values[0] == 1.5
    assert values[1] is None, "a missing FRED print is NOT MEASURED, never 0.0"
    assert values[2] is None, "an empty cell is NOT MEASURED, never 0.0"


def test_read_fred_series_is_deterministic_and_ordered(tmp_path):
    path = tmp_path / "X.csv"
    path.write_text("observation_date,X\n2020-01-01,1\n2020-01-02,2\n", encoding="utf-8")
    assert C.read_fred_series(str(path)) == (["2020-01-01", "2020-01-02"], [1.0, 2.0])


# --------------------------------------------------------------------------- B. the publication lag

MONTHLY = [("2000-01-01", 3.0), ("2000-02-01", 4.0), ("2000-03-01", 5.0)]
SESSIONS = ["2000-01-05", "2000-02-10", "2000-03-01", "2000-03-20", "2000-04-03"]


def test_publication_lag_withholds_a_monthly_print_until_it_could_have_existed():
    applied = C.apply_publication_lag(MONTHLY, SESSIONS, lag_months=1)
    # 2000-01-05 cannot know the January print: it is NOT MEASURED.
    assert applied[0] is None
    # 2000-02-10 knows January (3.0); 2000-03-01 knows February (4.0).
    assert applied[1] == 3.0
    assert applied[2] == 4.0
    # 2000-04-03 knows March (5.0); March sessions still know February.
    assert applied[3] == 4.0
    assert applied[4] == 5.0


def test_publication_lag_of_zero_reads_the_current_month():
    applied = C.apply_publication_lag(MONTHLY, SESSIONS, lag_months=0)
    assert applied[0] == 3.0
    assert applied[1] == 4.0
    assert applied[2] == 5.0


def test_a_later_print_cannot_change_an_earlier_applied_value():
    """The no-look-ahead property, asserted rather than asserted-in-a-docstring."""
    before = C.apply_publication_lag(MONTHLY, SESSIONS, lag_months=1)
    revised = [("2000-01-01", 3.0), ("2000-02-01", 99.0), ("2000-03-01", 5.0)]
    after = C.apply_publication_lag(revised, SESSIONS, lag_months=1)
    assert after[1] == before[1] == 3.0, "the February print cannot move a February session"
    assert after[3] != before[3], "the revised print must move the March sessions"


def test_a_month_absent_from_the_series_is_not_measured():
    sparse = [("2000-01-01", 3.0)]
    applied = C.apply_publication_lag(sparse, SESSIONS, lag_months=1)
    assert applied[0] is None
    assert applied[1] == 3.0
    assert applied[2] is None, "an absent month is NOT MEASURED, never carried forward as 0"


def test_a_monthly_print_that_is_missing_is_not_measured():
    holed = [("2000-01-01", 3.0), ("2000-02-01", None)]
    applied = C.apply_publication_lag(holed, SESSIONS, lag_months=1)
    assert applied[1] == 3.0
    assert applied[2] is None


def test_a_negative_lag_is_refused():
    with pytest.raises(C.CarryError):
        C.apply_publication_lag(MONTHLY, SESSIONS, lag_months=-1)


# --------------------------------------------------------------------------- C. the differential

def test_the_differential_is_the_eur_leg_minus_the_usd_leg_in_both_directions():
    assert C.rate_differential([4.0], [1.0]) == [3.0], "EUR pays more -> differential is POSITIVE"
    assert C.rate_differential([1.0], [4.0]) == [-3.0], "USD pays more -> differential is NEGATIVE"


def test_a_not_measured_leg_makes_the_differential_not_measured():
    assert C.rate_differential([None], [1.0]) == [None]
    assert C.rate_differential([1.0], [None]) == [None]
    assert C.rate_differential([None], [None]) == [None]


def test_a_length_mismatch_is_refused():
    with pytest.raises(C.CarryError):
        C.rate_differential([1.0, 2.0], [1.0])


# --------------------------------------------------------------------------- D. the decision

def test_a_positive_differential_holds_the_eur_leg_long():
    assert C.target_exposure([2.0], band_bps=0.0) == [1]


def test_a_negative_differential_holds_the_eur_leg_short():
    assert C.target_exposure([-2.0], band_bps=0.0) == [-1]


def test_the_band_is_in_basis_points_per_annum():
    # 50 bps per annum is 0.5 percentage points; a 0.4 pp differential is inside the band.
    assert C.target_exposure([0.4], band_bps=50.0) == [0]
    assert C.target_exposure([0.6], band_bps=50.0) == [1]
    assert C.target_exposure([-0.6], band_bps=50.0) == [-1]


def test_a_differential_inside_the_band_is_flat():
    assert C.target_exposure([0.0, 0.3, -0.3], band_bps=50.0) == [0, 0, 0]


def test_a_not_measured_differential_is_not_a_flat_signal():
    assert C.target_exposure([None], band_bps=0.0) == [None], "NOT MEASURED is never 0"


# --------------------------------------------------------------------------- E. the execution lag

def test_the_position_is_the_target_of_the_previous_session_and_starts_flat():
    assert C.execute_target([1, 1, -1], lag_sessions=1) == [0, 1, 1]


def test_a_zero_lag_takes_the_target_the_same_session():
    assert C.execute_target([1, -1], lag_sessions=0) == [1, -1]


def test_a_not_measured_target_stays_not_measured_through_the_shift():
    assert C.execute_target([None, 1], lag_sessions=1) == [0, None]


def test_a_negative_lag_is_refused():
    with pytest.raises(C.CarryError):
        C.execute_target([1], lag_sessions=-1)


# --------------------------------------------------------------------------- F. fail closed

def test_a_not_measured_target_is_held_flat_and_counted():
    held, flat_not_measured = C.flatten([None, 1, None])
    assert held == [0, 1, 0]
    assert flat_not_measured == 2, "a flat book from an unmeasured signal is COUNTED, not silent"


def test_a_genuine_signal_flat_is_not_counted_as_not_measured():
    held, flat_not_measured = C.flatten([0, 0, 1])
    assert held == [0, 0, 1]
    assert flat_not_measured == 0


# --------------------------------------------------------------------------- G. the backtest

def _flat_spot(n: int, rate: float = 0.0) -> list:
    """A spot path with a constant daily return of ``rate``."""
    return [1.0 * (1.0 + rate) ** i for i in range(n)]


def test_a_long_carry_book_earns_the_positive_differential():
    sessions = _days("2020-01-01", 4)
    spot = _flat_spot(4)
    differential = [2.0, 2.0, 2.0, 2.0]          # EUR pays 2 pp per annum more
    exposure = [0, 1, 1, 1]
    res = C.backtest(sessions, spot, differential, exposure, cost_bps=0.0)
    # Three held sessions, each accruing 2% * 1/365.
    assert res["gross_carry_total"] == pytest.approx(3.0 * 2.0 / 100.0 / 365.0, rel=1e-9)
    assert sum(res["net_series"]) == pytest.approx(res["gross_carry_total"], rel=1e-9)
    assert res["net_total_return"] > 0.0


def test_a_short_carry_book_earns_the_negative_differential():
    """Short EURUSD means long USD: the accrual is the NEGATIVE of the differential."""
    sessions = _days("2021-01-01", 4)
    spot = _flat_spot(4)
    differential = [-2.0, -2.0, -2.0, -2.0]      # USD pays 2 pp per annum more
    exposure = [0, -1, -1, -1]
    res = C.backtest(sessions, spot, differential, exposure, cost_bps=0.0)
    assert res["gross_carry_total"] == pytest.approx(3.0 * 2.0 / 100.0 / 365.0, rel=1e-9)
    assert sum(res["net_series"]) == pytest.approx(res["gross_carry_total"], rel=1e-9)


def test_a_flat_book_earns_nothing_and_pays_nothing():
    sessions = _days("2021-01-01", 4)
    res = C.backtest(sessions, _flat_spot(4), [2.0] * 4, [0, 0, 0, 0],
                     cost_bps=MEASURED_COST_BPS)
    assert res["net_total_return"] == 0.0
    assert res["cost_total"] == 0.0
    assert res["switches"] == 0


def test_the_cost_is_the_measured_cost_per_unit_of_exposure_change():
    sessions = _days("2021-01-01", 3)
    res = C.backtest(sessions, _flat_spot(3), [0.0, 0.0, 0.0], [0, 1, 1],
                     cost_bps=MEASURED_COST_BPS)
    assert res["cost_total"] == pytest.approx(MEASURED_COST_BPS / 1e4, rel=1e-12)
    assert res["switches"] == 1


def test_a_reversal_pays_two_exposure_changes():
    sessions = _days("2021-01-01", 4)
    res = C.backtest(sessions, _flat_spot(4), [0.0] * 4, [0, 1, -1, -1],
                     cost_bps=MEASURED_COST_BPS)
    assert res["cost_total"] == pytest.approx(3.0 * MEASURED_COST_BPS / 1e4, rel=1e-12)
    assert res["switches"] == 2


def test_the_net_is_the_spot_plus_the_carry_minus_the_cost():
    sessions = _days("2021-01-01", 3)
    spot = [1.0, 1.10, 1.10]
    differential = [1.0, 1.0, 1.0]
    exposure = [0, 1, 0]
    res = C.backtest(sessions, spot, differential, exposure, cost_bps=MEASURED_COST_BPS)
    expected = (1.10 / 1.0 - 1.0) + (1.0 / 100.0 / 365.0) - (MEASURED_COST_BPS / 1e4)
    assert res["net_series"][1] == pytest.approx(expected, rel=1e-9)
    assert res["net_series"][0] == 0.0, "the first session is a measured zero"


def test_a_session_with_no_price_is_not_measured_and_is_not_a_zero_return():
    sessions = _days("2021-01-01", 3)
    spot = [1.0, None, 1.10]
    res = C.backtest(sessions, spot, [0.0] * 3, [0, 1, 1], cost_bps=0.0)
    assert res["net_series"][1] is None, "NOT MEASURED, never 0.0"
    assert res["n_sessions_not_measured"] == 2, (
        "t=1 has no price and t=2 has no PREVIOUS price: neither session is measurable")
    assert res["net_total_return"] == 0.0, "the unmeasured session contributes nothing"


def test_the_backtest_is_deterministic():
    sessions = _days("2021-01-01", 5)
    spot = [1.0, 1.01, 1.02, 0.99, 1.03]
    args = (sessions, spot, [1.0, -1.0, 0.5, 2.0, -2.0], [0, 1, 1, -1, -1])
    assert C.backtest(*args, cost_bps=MEASURED_COST_BPS) == C.backtest(*args, cost_bps=MEASURED_COST_BPS)


# --------------------------------------------------------------------------- H. the two benchmarks

def test_buy_and_hold_is_the_compounded_spot_return_on_the_identical_axis():
    sessions = _days("2021-01-01", 4)
    spot = [1.0, 1.10, 1.10, 1.21]
    bh = C.buy_and_hold(sessions, spot)
    assert bh["total_return"] == pytest.approx(0.21, rel=1e-9)
    assert len(bh["return_series"]) == len(sessions)
    assert bh["return_series"][0] == 0.0


def test_cash_is_a_measured_zero_and_is_reported_as_measured():
    cash = C.cash_benchmark(3)
    assert cash["total_return"] == 0.0
    assert cash["return_series"] == [0.0, 0.0, 0.0]
    assert cash["measured"] is True, "a measured 0.0 is stated as measured, not left ambiguous"


def test_the_declared_primary_benchmark_matches_a_directional_exposure():
    declared = C.declared_benchmark()
    assert declared["exposure"] == "directional", (
        "the strategy takes BOTH long and short EUR exposure, so it is directional")
    assert declared["primary"] == "buy_and_hold"
    assert declared["secondary"] == "cash"
    assert declared["declared_before_the_run"] is True


def test_both_benchmarks_are_reported_on_every_candidate():
    """Rule 1: both are reported, always, whichever is primary."""
    sessions = _days("2021-01-01", 4)
    spot = [1.0, 1.01, 1.02, 1.03]
    differential = [1.0] * 4
    ev = C.evaluate(
        sessions, spot, differential,
        dev_window=("2021-01-01", "2021-01-02"), test_window=("2021-01-03", "2021-01-04"),
        registry=default_registry(), evaluated_at="2026-10-18T00:00:00+00:00")
    assert ev["benchmarks"]["buy_and_hold"]["total_return"] is not None
    assert ev["benchmarks"]["cash"]["total_return"] == 0.0
    assert ev["benchmarks"]["primary"] == "buy_and_hold"


# --------------------------------------------------------------------------- I. the information ratio

def test_the_information_ratio_is_positive_when_the_strategy_beats_the_benchmark():
    strategy = [0.001, 0.002, -0.001, 0.003, 0.001, 0.002]
    benchmark = [0.0] * 6
    assert C.information_ratio(strategy, benchmark) > 0.0


def test_the_information_ratio_is_negative_when_the_strategy_loses():
    strategy = [-0.001, -0.002, 0.001, -0.003, -0.001, -0.002]
    assert C.information_ratio(strategy, [0.0] * 6) < 0.0


def test_a_constant_strategy_has_no_information_ratio():
    assert C.information_ratio([0.001] * 6, [0.0] * 6) is None, (
        "zero active risk has no information ratio: NOT MEASURED, never 0.0")


# --------------------------------------------------------------------------- J. declaration order

def test_the_region_is_declared_before_the_evaluation_structurally():
    detector = RepeatDetector(C.retired_failures())
    region = C.parameter_region(declared_at="2026-10-18T00:00:00+00:00")
    decl = C.declaration(region, evaluated_at="2026-10-18T01:00:00+00:00")
    verdict = detector.check_candidate(decl, evaluated_at="2026-10-18T01:00:00+00:00")
    assert verdict.admitted is True
    assert verdict.region_declared_before_evaluation is True
    assert verdict.region_digest == region.digest()
    assert verdict.matched_failures == (), (
        "the region's axes are the rate-differential axes, which no retired region declares")


def test_a_region_declared_after_the_evaluation_is_refused():
    detector = RepeatDetector(C.retired_failures())
    region = C.parameter_region(declared_at="2026-10-18T02:00:00+00:00")
    decl = C.declaration(region, evaluated_at="2026-10-18T01:00:00+00:00")
    with pytest.raises(PostHocRegion):
        detector.check_candidate(decl, evaluated_at="2026-10-18T01:00:00+00:00")


def test_the_region_carries_only_numeric_axes():
    region = C.parameter_region(declared_at="2026-10-18T00:00:00+00:00")
    assert set(region.axes()) == {"band_bps", "lag_months"}
    for axis in region.axes():
        assert isinstance(region.centre[axis], float)
        assert isinstance(region.half_width[axis], float)


def test_the_region_the_detector_cannot_hold_is_named_not_dropped():
    """The ledger's own recorded blind spot: 3 of its regions carry no numeric axis."""
    named = C.unrepresentable_regions()
    assert len(named) == 3
    for entry in named:
        assert entry["candidate_id"]
        assert entry["declared_region"]
        assert "no numeric axis" in entry["reason"]

def test_the_registered_candidate_states_a_hypothesis_and_a_declared_benchmark():
    cand = C.registration(declared_at="2026-10-18T00:00:00+00:00")
    assert cand.hypothesis.strip()
    assert cand.params["declared_benchmark"]["primary"] == "buy_and_hold"
    assert cand.params["declared_benchmark"]["secondary"] == "cash"
    assert cand.params["parameter_region"]["declared_before_evaluation"] is True
    assert cand.params["cost_bps"] == MEASURED_COST_BPS


def test_registering_the_candidate_grows_the_derived_trial_count_by_exactly_one():
    before = default_registry()
    n_before = before.n_trials()
    before.register(C.registration(declared_at="2026-10-18T00:00:00+00:00"))
    assert before.n_trials() == n_before + 1, "n_trials is DERIVED from the registry, never typed"


def test_the_declared_trial_family_is_declared_not_implied():
    family = C.declared_trial_family()
    assert len(family) >= 2, "a single trial has no selection to overfit and no PBO to measure"
    assert all("band_bps" in t and "direction" in t for t in family)
    assert any(t["direction"] == "carry" for t in family)


# --------------------------------------------------------------------------- K. the gate, unchanged

def test_the_gate_carries_exactly_the_programmes_four_conditions():
    sessions = _days("2021-01-01", 6)
    spot = [1.0, 1.01, 1.02, 1.01, 1.03, 1.04]
    ev = C.evaluate(
        sessions, spot, [1.0] * 6,
        dev_window=("2021-01-01", "2021-01-02"), test_window=("2021-01-03", "2021-01-06"),
        registry=default_registry(), evaluated_at="2026-10-18T00:00:00+00:00")
    assert set(ev["checks"]) == {
        "positive_net_at_measured_cost",
        "positive_information_ratio",
        "deflated_sharpe_ge_0.97",
        "pbo_below_0.5",
    }


def test_a_condition_whose_input_is_missing_is_named_not_passed_as_zero():
    sessions = _days("2021-01-01", 6)
    spot = [1.0, 1.01, 1.02, 1.01, 1.03, 1.04]
    ev = C.evaluate(
        sessions, spot, [1.0] * 6,
        dev_window=("2021-01-01", "2021-01-02"), test_window=("2021-01-03", "2021-01-06"),
        registry=default_registry(), evaluated_at="2026-10-18T00:00:00+00:00")
    for name in ev["not_measured"]:
        assert ev["checks"][name] is False, "an unmeasured condition fails and is named"
    assert ev["gate_passed"] is False or not ev["not_measured"]


def test_the_gate_is_not_passed_unless_every_condition_holds():
    sessions = _days("2021-01-01", 6)
    spot = [1.0, 1.01, 1.02, 1.01, 1.03, 1.04]
    ev = C.evaluate(
        sessions, spot, [1.0] * 6,
        dev_window=("2021-01-01", "2021-01-02"), test_window=("2021-01-03", "2021-01-06"),
        registry=default_registry(), evaluated_at="2026-10-18T00:00:00+00:00")
    assert ev["gate_passed"] == all(ev["checks"].values())


def test_the_gate_definition_names_the_measured_cost_and_the_identical_window():
    sessions = _days("2021-01-01", 6)
    spot = [1.0, 1.01, 1.02, 1.01, 1.03, 1.04]
    ev = C.evaluate(
        sessions, spot, [1.0] * 6,
        dev_window=("2021-01-01", "2021-01-02"), test_window=("2021-01-03", "2021-01-06"),
        registry=default_registry(), evaluated_at="2026-10-18T00:00:00+00:00")
    assert "22.185" in ev["definition"]
    assert "identical window" in ev["definition"].lower()


# --------------------------------------------------------------------------- L. look-ahead

def test_a_vintage_that_agrees_leaves_no_differences():
    final = [("2020-01-01", 1.0), ("2020-01-02", 2.0)]
    vintage = [("2020-01-01", 1.0), ("2020-01-02", 2.0)]
    cmp = C.vintage_comparison(final, vintage)
    assert cmp["common"] == 2
    assert cmp["differences"] == 0
    assert cmp["max_abs_diff"] == 0.0


def test_a_vintage_that_disagrees_reports_the_correction():
    final = [("2020-01-01", 1.0), ("2020-01-02", 2.0)]
    vintage = [("2020-01-01", 1.0), ("2020-01-02", 2.5)]
    cmp = C.vintage_comparison(final, vintage)
    assert cmp["differences"] == 1
    assert cmp["max_abs_diff"] == pytest.approx(0.5)
    assert cmp["examples"][0][0] == "2020-01-02"


def test_a_full_window_with_no_correction_is_controlled_by_measurement():
    disp = C.look_ahead_disposition(
        {"EUR": {"common": 100, "differences": 0, "max_abs_diff": 0.0, "examples": []}},
        window=("2020-01-01", "2020-12-31"), archive_covers=("2020-01-01", "2020-12-31"))
    assert disp["status"] == "CONTROLLED_BY_MEASUREMENT"
    assert disp["admissible"] is True


def test_a_partial_archive_states_the_residual_rather_than_claiming_control():
    disp = C.look_ahead_disposition(
        {"EUR": {"common": 100, "differences": 0, "max_abs_diff": 0.0, "examples": []}},
        window=("2000-01-01", "2020-12-31"), archive_covers=("2014-01-01", "2020-12-31"))
    assert disp["status"] == "CONTROLLED_WITH_STATED_RESIDUAL"
    assert disp["admissible"] is True
    assert "residual" in disp["residual_limit_STATED"].lower()


def test_an_unbounded_correction_is_contaminated_and_inadmissible():
    disp = C.look_ahead_disposition(
        {"EUR": {"common": 100, "differences": 7, "max_abs_diff": 0.4, "examples": []}},
        window=("2020-01-01", "2020-12-31"), archive_covers=("2020-01-01", "2020-12-31"))
    assert disp["status"] == "CONTAMINATED_INADMISSIBLE"
    assert disp["admissible"] is False


def test_the_difference_summary_reports_without_softening_the_status():
    comparisons = {
        "SER_A_vintage_2020-01-01": {"common": 100, "differences": 3, "max_abs_diff": 0.2,
                                     "examples": []},
        "SER_A_vintage_2025-01-01": {"common": 50, "differences": 1, "max_abs_diff": 0.05,
                                     "examples": []},
        "SER_B_vintage_2020-01-01": {"common": 10, "differences": 0, "max_abs_diff": 0.0,
                                     "examples": []},
    }
    summary = C.difference_summary(comparisons)
    assert summary["by_series"]["SER_A"]["differences"] == 4
    assert summary["by_series"]["SER_A"]["max_abs_diff"] == pytest.approx(0.2)
    assert summary["by_series"]["SER_B"]["differences"] == 0
    assert summary["status_not_softened"] is True


def test_pbo_is_not_measured_when_fewer_than_two_trials_are_supplied():
    block = C.probability_of_backtest_overfitting([[0.1, 0.2, 0.3]])
    assert block["pbo"] is None, "a single trial has no selection to overfit"
    assert block["n_trials"] == 1


def test_pbo_drops_a_not_measured_period_from_every_trial_alike():
    a = [0.01 * ((i % 7) - 3) for i in range(20)]
    b = [0.008 * ((i % 5) - 2) for i in range(20)]
    a[4] = None
    a[11] = None
    block = C.probability_of_backtest_overfitting([a, b])
    assert block["n_periods_excluded_not_measured"] == 2, (
        "the unmeasured periods are dropped from EVERY trial, so the trials stay paired")
    assert block["n_periods"] == 18
    assert block["pbo"] is not None


def test_pbo_is_not_measured_when_no_even_partition_exists_and_says_why():
    a = [0.01 * ((i % 7) - 3) for i in range(19)]
    b = [0.008 * ((i % 5) - 2) for i in range(19)]
    block = C.probability_of_backtest_overfitting([a, b])
    assert block["pbo"] is None
    assert "NOT MEASURED" in block["not_measured_reason"]
    assert "not a passing zero" in block["not_measured_reason"]


# --------------------------------------------------------------------------- M. the wording rule

BANNED = ("ensure", "guarantee", "absolute alpha")


def test_the_module_makes_no_promise_of_a_positive_result():
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "src", "mql5bots", "shape", "carry.py")
    with open(path, encoding="utf-8") as handle:
        text = handle.read().lower()
    for word in BANNED:
        assert word not in text, "the module must not write %r" % (word,)


def test_the_module_reads_no_clock_and_no_randomness_in_the_signal_path():
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "src", "mql5bots", "shape", "carry.py")
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    head = text.split("def run(", 1)[0]
    assert "import random" not in head
    assert "datetime.now" not in head


def test_the_module_reaches_no_network_so_the_suite_stays_hermetic():
    """The hermeticity guard is load-bearing and is NOT weakened for this unit.

    An earlier revision of this module fetched ALFRED vintages at runtime; the guard refused it and
    the fetch was removed. The vintages are now read from the cache on disk, and a date with no
    cached file is NOT MEASURED rather than fetched on demand.

    The check reuses the guard's OWN AST scanner rather than a text search, so the record's own
    prose (which NAMES the removed fetch as evidence) is not mistaken for a live call.
    """
    from test_no_network import scan_source          # the guard's own scanner, wired not rebuilt

    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "src", "mql5bots", "shape", "carry.py")
    assert scan_source(path) == [], (
        "the module must reach no network. Fetch once into out/wave_shape/data/ and READ the "
        "local file.")
