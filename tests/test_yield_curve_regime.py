"""
TDD contract for WAVE_ALPHA unit A1 — the YIELD-CURVE MACRO REGIME.

Written BEFORE the implementation. Every module import is LAZY (inside `_m()`), so in the RED run
the module is absent and each test fails with an AssertionError that NAMES the missing behaviour —
never a bare ModuleNotFoundError that would hide whether the assertions have teeth.

WHAT THIS FILE PINS, and why each pin exists
  1. CURVE STATE — the state is a function of the FRED spread T10Y2Y: `< 0` is `inverted`, `>= 0`
     is `normal` (zero is NOT an inversion). A missing reading (FRED's `.`, or `None`) is NOT
     MEASURED, never `0.0` and never silently "not inverted".
  2. SUSTAINED INVERSION — the documented rule is ">= 20 consecutive sessions with T10Y2Y < 0".
     The off-by-one is pinned on BOTH sides (19 is not sustained, 20 is), a non-inverted day
     RESETS the run, and a MISSING day resets it too: a gap cannot extend a run.
  3. DECISION SEMANTICS — `risk_off` iff a sustained inversion, else `risk_on`. The exposure is a
     DIAL in [0, 1] and NEVER negative: the repo's own research is explicit that the signal says
     "reduce exposure", and that treating it as a short signal is the documented way to be run
     over. A `scale` outside [0, 1] is refused, not clamped.
  4. EXECUTION LAG — the position on session t is decided from data through session t-1, and the
     series starts FLAT. This is the no-same-day-leak rule; it is a pinned property, not a detail.
  5. BACKTEST ARITHMETIC — gross return is exposure x instrument return; cost is charged PER UNIT
     OF EXPOSURE CHANGE at the repo's MEASURED rate (22.185 bps), not a flat per-trade number;
     buy-and-hold is fully invested at zero cost.
  6. PRE-REGISTRATION IS STRUCTURAL — the primary rule, the trial family, the dev/test windows and
     the measured cost are pinned constants. A post-hoc change to any of them is a test failure,
     which is the only way "no candidate may be tuned after seeing its result" can be enforced.
  7. SIGNALTERM IS WIRED, NOT REBUILT — the deflated-Sharpe, PBO, CPCV and purged-K-fold adapters
     must return EXACTLY what `signalterm`'s own functions return on the same inputs, and must
     return `None` (NOT MEASURED) where `signalterm` does.
  8. NO RECESSION LABEL IS READ — the module must not touch the revised NBER flag: using it as an
     input is precisely the look-ahead the brief forbids.
  9. REAL-DATA REGRESSION — the documented 2022-07 -> 2024-08 episode is detected as a sustained
     inversion, and the 2026-10 reading is NOT an inversion regime (both stated in the repo's own
     research). Skipped, not failed, when the macro-data checkout is absent.

Run: pytest tests/test_yield_curve_regime.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import math
import os
import sys

import pytest

from mql5bots.core import ConfigError

MODULE = "mql5bots.alpha.yield_curve_regime"

#: `signalterm` is WIRED, not rebuilt, so the tests import its reference functions directly and
#: compare against them. The path is added here rather than relying on the module's own side
#: effect, so a RED run fails on assertions instead of on an import error.
_SIGNALTERM_SRC = os.path.expanduser("~/knowledge/signal-terminal/src")
if _SIGNALTERM_SRC not in sys.path:
    sys.path.insert(0, _SIGNALTERM_SRC)

#: Where the repo's FRED checkout lives. Overridable so the suite stays runnable elsewhere.
MACRO_DATA_DIR = os.environ.get("MACRO_DATA_DIR", "/Users/ahmedhassan/knowledge/macro-data")


def _m():
    """The module under test, imported LAZILY so the RED run fails on assertions, not imports."""
    import importlib

    return importlib.import_module(MODULE)


# ------------------------------------------------------------------ 1. curve state

def test_curve_state_is_the_sign_of_the_spread():
    m = _m()
    assert m.curve_state(0.68) == "normal"
    assert m.curve_state(0.0) == "normal"          # zero is NOT an inversion
    assert m.curve_state(-0.01) == "inverted"


def test_a_missing_reading_is_not_measured_not_zero():
    m = _m()
    assert m.curve_state(None) is None
    assert m.curve_state(".") is None
    assert m.curve_state("") is None


# ------------------------------------------------------------------ 2. sustained inversion

def test_sustained_inversion_needs_the_full_consecutive_run():
    m = _m()
    nineteen = m.sustained_inversion([-0.1] * 19, 20)
    assert nineteen == [False] * 19

    twenty = m.sustained_inversion([-0.1] * 20, 20)
    assert twenty[:19] == [False] * 19             # the 20th session is the first True
    assert twenty[19] is True


def test_a_non_inverted_day_resets_the_run():
    m = _m()
    values = [-0.1] * 19 + [0.05] + [-0.1] * 19
    assert not any(m.sustained_inversion(values, 20))


def test_a_missing_day_carries_the_run_without_resetting_or_extending_it():
    m = _m()
    # 19 prints, a holiday gap, then one more print: the run reaches 20 on the 20th PRINT.
    carried = m.sustained_inversion([-0.1] * 19 + [None] + [-0.1], 20)
    assert carried[19] is False            # the gap itself contributes no session
    assert carried[20] is True             # but it does NOT reset the run

    # a run of gaps alone can never manufacture a signal
    assert not any(m.sustained_inversion([None] * 40, 20))

    # a NORMAL print still resets, gap or no gap
    reset = m.sustained_inversion([-0.1] * 25 + [None] + [0.2] + [-0.1] * 25, 20)
    assert reset[26] is False
    assert reset[-1] is True


# ------------------------------------------------------------------ 3. decision semantics

def test_regime_is_risk_off_only_on_a_sustained_inversion():
    m = _m()
    regime = m.regime([-0.1] * 20 + [0.1] * 5, 20)
    assert regime[:19] == ["risk_on"] * 19
    assert regime[19] == "risk_off"
    assert regime[20:] == ["risk_on"] * 5


def test_the_dial_never_inverts_the_book():
    m = _m()
    values = [-0.1] * 40 + [0.1] * 40
    for spec in m.trial_family():
        exposure = m.target_exposure(values, threshold=spec["threshold"],
                                     scale=spec["scale"], direction=spec["direction"])
        assert all(0.0 <= e <= 1.0 for e in exposure), spec["name"]


def test_scale_is_the_exposure_kept_in_the_disfavoured_regime():
    m = _m()
    inverted = [-0.1] * 20
    dial_off = m.target_exposure(inverted, threshold=20, scale=0.0)
    assert dial_off[:19] == [1.0] * 19
    assert dial_off[19] == 0.0

    dial_half = m.target_exposure(inverted, threshold=20, scale=0.5)
    assert dial_half[19] == 0.5

    flipped = m.target_exposure(inverted, threshold=20, scale=0.0, direction="flipped")
    assert flipped[:19] == [0.0] * 19
    assert flipped[19] == 1.0


def test_a_scale_outside_the_unit_interval_is_refused_not_clamped():
    m = _m()
    with pytest.raises(ConfigError):
        m.target_exposure([0.1] * 25, threshold=20, scale=-1.0)
    with pytest.raises(ConfigError):
        m.target_exposure([0.1] * 25, threshold=20, scale=1.5)


def test_an_unknown_direction_is_refused():
    m = _m()
    with pytest.raises(ConfigError):
        m.target_exposure([0.1] * 25, threshold=20, scale=0.0, direction="short")


# ------------------------------------------------------------------ 4. execution lag

def test_execution_lags_the_target_by_one_session_and_starts_flat():
    m = _m()
    assert m.executed_exposure([1.0, 1.0, 0.0, 0.0, 1.0], lag=1) == [0.0, 1.0, 1.0, 0.0, 0.0]


def test_the_first_session_is_flat_so_no_signal_is_traded_on_its_own_day():
    m = _m()
    assert m.executed_exposure([1.0, 1.0], lag=1)[0] == 0.0


# ------------------------------------------------------------------ 5. backtest arithmetic

def test_instrument_returns_are_close_to_close():
    m = _m()
    r = m.instrument_returns([100.0, 110.0, 99.0])
    assert r[0] is None
    assert r[1] == pytest.approx(0.10)
    assert r[2] == pytest.approx(-0.10)


def test_gross_return_is_exposure_times_the_instrument_return():
    m = _m()
    gross = m.strategy_returns([100.0, 110.0, 99.0], [0.0, 1.0, 0.0], cost_bps=0.0)
    assert gross[0] is None
    assert gross[1] == pytest.approx(0.10)
    assert gross[2] == pytest.approx(0.0)


def test_cost_is_charged_per_unit_of_exposure_change_at_the_measured_rate():
    m = _m()
    c = m.MEASURED_COST_BPS / 1e4
    net = m.strategy_returns([100.0, 100.0, 100.0, 100.0], [0.0, 1.0, 1.0, 0.0],
                             cost_bps=m.MEASURED_COST_BPS)
    assert net[0] is None
    assert net[1] == pytest.approx(-c)
    assert net[2] == pytest.approx(0.0)
    assert net[3] == pytest.approx(-c)


def test_buy_and_hold_is_fully_invested_and_pays_no_cost():
    m = _m()
    bh = m.buyhold_returns([100.0, 110.0, 121.0])
    assert bh[0] is None
    assert bh[1] == pytest.approx(0.10)
    assert bh[2] == pytest.approx(0.10)


# ------------------------------------------------------------------ 6. pre-registration is structural

def test_the_measured_cost_is_the_repo_measured_mean():
    m = _m()
    assert m.MEASURED_COST_BPS == pytest.approx(22.185)


def test_the_pre_registered_rule_windows_and_family_are_pinned():
    m = _m()
    assert m.SUSTAINED_INVERSION_SESSIONS == 20
    assert m.PRIMARY_THRESHOLD == 20
    assert m.PRIMARY_SCALE == 0.0
    assert m.PRIMARY_DIRECTION == "dial"
    assert tuple(m.TRIAL_THRESHOLDS) == (10, 20, 30)
    assert tuple(m.TRIAL_SCALES) == (0.0, 0.5)
    assert m.DEV_WINDOW == ("1976-06-01", "2004-12-31")
    assert m.TEST_WINDOW == ("2005-01-01", "2026-10-16")

    family = m.trial_family()
    assert len(family) == 8
    names = [t["name"] for t in family]
    assert names[0] == "primary"
    assert len(set(names)) == 8

    primary = family[0]
    assert primary["threshold"] == m.PRIMARY_THRESHOLD
    assert primary["scale"] == m.PRIMARY_SCALE
    assert primary["direction"] == m.PRIMARY_DIRECTION


def test_the_dev_and_test_windows_do_not_overlap():
    m = _m()
    assert m.TEST_WINDOW[0] > m.DEV_WINDOW[1]


# ------------------------------------------------------------------ 7. signalterm is wired, not rebuilt

def test_information_ratio_adapter_is_signalterms_benchmark_stats():
    m = _m()
    from signalterm.backtest.metrics.benchmark import benchmark_stats as reference

    strategy = [0.01, 0.02, -0.01, 0.03, 0.0]
    benchmark = [0.005, 0.01, -0.02, 0.02, 0.001]
    assert m.information_ratio(strategy, benchmark) == reference(strategy, benchmark).information_ratio


def test_deflated_sharpe_adapter_is_the_deflators_function_and_requires_a_basis():
    """RE-POINTED by unit U4: the adapter no longer forwards an undeclared basis to ``signalterm``.

    As written before, this asserted ``m.deflated_sharpe_probability(*args) == reference(*args)`` --
    i.e. it pinned the DEFECT: the alpha adapter imported ``signalterm``'s statistic directly and
    forwarded whatever units it was handed, so its only live caller (``out/wave_alpha/measure_a1.py``)
    fed it an ANNUALISED Sharpe with ``sample_length`` = the session count. Passing that equality
    would have required keeping the bypass.

    What is asserted now, in the order that matters:

    * the basis is a REQUIRED argument -- the bypass is no longer expressible at this adapter;
    * declared per-period, the adapter equals the deflator's own function (which is ``signalterm``'s,
      wired rather than rebuilt);
    * declared annualised with its period factor, it equals the same reading computed on the
      de-annualised inputs -- the two honest bases agree exactly, which is the invariant the
      statistic's contract implies;
    * it does NOT equal the raw annualised passthrough, which is the pairing the defect used.
    """
    m = _m()
    from mql5bots.loop import deflator as df

    # One reading, expressed in BOTH bases: a per-session Sharpe and its trial variance, and the
    # same pair annualised by the same period factor. That is the only way the two bases are
    # comparable -- scaling one without the other describes a different book.
    per_period_args = (0.012, 8.0, 1e-4, 500.0, -0.3, 4.0)
    annualised_args = (0.012 * math.sqrt(252.0), 8.0, 1e-4 * 252.0, 500.0, -0.3, 4.0)

    with pytest.raises(TypeError):
        m.deflated_sharpe_probability(*per_period_args)

    per_period = m.deflated_sharpe_probability(*per_period_args,
                                               units=df.SHARPE_UNITS_PER_PERIOD)
    assert per_period == df.deflated_sharpe_probability(
        per_period_args[0], n_trials=per_period_args[1],
        trial_sharpe_variance=per_period_args[2], sample_length=per_period_args[3],
        skew=per_period_args[4], kurtosis=per_period_args[5],
        units=df.SHARPE_UNITS_PER_PERIOD)

    annualised = m.deflated_sharpe_probability(*annualised_args,
                                               units=df.SHARPE_UNITS_ANNUALISED,
                                               periods_per_year=252.0)
    assert annualised == pytest.approx(per_period, rel=1e-12)

    from signalterm.backtest.metrics.deflated import deflated_sharpe_probability as reference
    assert per_period == reference(*per_period_args)

    # THE DEFECT, reconstructed and labelled: the annualised pair forwarded under the per-period
    # default, which is exactly what the raw passthrough did with ``measure_a1.py``'s inputs. It is a
    # DIFFERENT number from the declared reading, so a caller who omits the declaration gets the
    # wrong answer silently -- which is why the declaration is required rather than defaulted.
    defect_pairing = reference(*annualised_args)
    assert annualised != pytest.approx(defect_pairing)


def test_pbo_adapter_delegates_and_reports_not_measured_for_one_trial():
    m = _m()
    assert m.probability_of_backtest_overfitting([[0.01] * 32]) is None

    from signalterm.backtest.metrics.pbo import probability_of_backtest_overfitting as reference

    matrix = [[0.01, -0.02] * 16, [0.03, 0.01] * 16]
    assert m.probability_of_backtest_overfitting(matrix, n_splits=4) == reference(matrix, n_splits=4)


def test_cpcv_adapter_returns_signalterms_path_enumeration():
    m = _m()
    from signalterm.backtest.validate.cpcv import path_count

    result = m.cpcv_paths(n_samples=120, n_groups=6, n_test_groups=2, purge=1, embargo=1)
    assert result.n_paths == path_count(6, 2) == 15


def test_purged_kfold_adapter_returns_signalterms_folds():
    m = _m()
    kfold = m.purged_kfold_splits(n_samples=100, n_splits=5, horizon=2, embargo=1)
    assert len(kfold) == 5
    assert all(fold.test and fold.train for fold in kfold)


# ------------------------------------------------------------------ 8. no recession label is read

def test_the_decision_never_reads_a_recession_label():
    m = _m()
    import inspect

    assert "USREC" not in inspect.getsource(m)


# ------------------------------------------------------------------ 9. real-data regression

def _t10y2y():
    path = os.path.join(MACRO_DATA_DIR, "T10Y2Y.csv")
    if not os.path.exists(path):
        pytest.skip("macro-data checkout not present at %s" % MACRO_DATA_DIR)
    return _m().load_fred_csv(path)


def test_load_fred_csv_parses_dates_and_treats_a_dot_as_not_measured(tmp_path):
    m = _m()
    path = tmp_path / "SER.csv"
    path.write_text("observation_date,SER\n1976-06-01,0.68\n1976-06-02,.\n1976-06-03,-0.10\n")
    dates, values = m.load_fred_csv(str(path))
    assert dates == ["1976-06-01", "1976-06-02", "1976-06-03"]
    assert values == [0.68, None, -0.10]


def test_the_documented_2022_to_2024_inversion_is_detected_as_sustained():
    m = _m()
    dates, values = _t10y2y()
    sustained = m.sustained_inversion(values, 20)
    for probe in ("2023-06-01", "2024-01-02"):
        index = dates.index(probe)
        assert sustained[index] is True, probe


def test_the_documented_episode_session_count_is_reproduced():
    """REGIME_LAYER.md records 537 sessions for 2022-07-06 -> 2024-08-27. The rule must match it."""
    m = _m()
    dates, values = _t10y2y()
    window = values[dates.index("2022-07-06"):dates.index("2024-08-27") + 1]

    run = 0
    longest = 0
    for value in window:
        state = m.curve_state(value)
        if state == "inverted":
            run += 1
            longest = max(longest, run)
        elif state == "normal":
            run = 0
    assert longest == 537
    # the episode's endpoint (2024-08-27) is the first non-negative print, so it closes the run;
    # the session that completes the documented 537 is the one before it.
    assert m.sustained_inversion(window, 20)[-2] is True
    assert m.sustained_inversion(window, 20)[-1] is False


def test_the_2026_reading_is_not_an_inversion_regime():
    m = _m()
    dates, values = _t10y2y()
    assert values[-1] is not None and values[-1] > 0.0
    assert m.regime(values, 20)[-1] == "risk_on"
