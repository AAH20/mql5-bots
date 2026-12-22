"""K5 — `Apex_QuoteLadder` re-measured on the CORRECTED harness, and the next defect.

STEP 1 (re-measure) and STEP 2 (the next defect) are both MEASURED here, not restated:

* the harness stop-fill phantom (unit G6) is fixed, so the pre-fix bot is re-measured on the
  corrected engine and its geometry is read off the resulting book;
* the next defect — a 1:30+ reward-to-risk whose profit target is a small fraction of the
  measured round-trip cost — is asserted from that geometry;
* the fix (take at the STOP distance) is asserted to produce a ~1:1 geometry;
* the honest outcome (gross improves, net does not) is asserted, not glossed.

Every assertion below is a measurement.
"""
from __future__ import annotations

import pytest

from mql5bots.core import AccountState, Bar, RiskLimits
from mql5bots.respec.k5_quote_ladder import (ROUND_TRIP_COST_BPS, QuoteLadderGeometry,
                                             geometry_diagnostic)
from mql5bots.respec.quote_ladder import QuoteLadderFixed


# --------------------------------------------------------------------------- the fix, minimised


def _flat(closes):
    return [Bar(time=1_760_000_000 + i * 86_400, open=c, high=c, low=c, close=c, tick_volume=1.0)
            for i, c in enumerate(closes)]


def _volatile_history(n=30):
    """A flat-bar series with a REALISED sigma big enough that the sigma-stop exceeds the spread.

    Alternating +/-2% closes give a close-to-close sigma ~0.02, so `max(min_spread, sigma*ref)`
    is ~2.0 price units — well above the half-spread (~0.65), which is the point of the test.
    """
    return _flat([100.0 * (1.02 if i % 2 else 0.98) for i in range(n)])


def test_the_fix_places_the_take_at_the_stop_distance():
    """The ONE behavioural change: `|take - ref|` == the stop distance, not the half-spread.

    A buy whose bid is touched: the take must be the STOP DISTANCE above the reference, not the
    opposite ladder quote (which is only the half-spread).
    """
    strat = QuoteLadderGeometry()
    history = _volatile_history()
    ref = history[-1].close
    # a bar whose low pierces the bid (ref - half-spread) but stays above the stop
    bar = Bar(time=1_760_000_000 + 30 * 86_400, open=ref, high=ref, low=ref - 1.0, close=ref,
              tick_volume=1.0)
    acct = AccountState(balance=10_000.0, equity=10_000.0, day_start_equity=10_000.0,
                        positions=[], peak_equity=10_000.0)
    d = strat.on_bar(bar, history, acct)
    assert d.action == "buy"
    sigma = QuoteLadderGeometry._sigma_estimate(history)
    stop_distance = max(strat.min_spread, sigma * ref)
    # the take is the stop distance above the reference
    assert abs((d.take - ref) - stop_distance) < 1e-9
    # the stop is the stop distance below the bid
    q = strat.quote(mid=ref, inventory=0.0, sigma=sigma, horizon=0.5)
    assert abs((q["bid"] - d.stop) - stop_distance) < 1e-9
    # and the reward is STRICTLY more than the half-spread (the defect this fixes)
    assert (d.take - ref) > (q["spread"] / 2.0)


def test_the_reference_take_is_only_the_half_spread():
    """The pre-fix take IS the opposite quote — the half-spread — which is the defect's root."""
    strat = QuoteLadderFixed()
    history = _volatile_history()
    ref = history[-1].close
    bar = Bar(time=1_760_000_000 + 30 * 86_400, open=ref, high=ref, low=ref - 1.0, close=ref,
              tick_volume=1.0)
    acct = AccountState(balance=10_000.0, equity=10_000.0, day_start_equity=10_000.0,
                        positions=[], peak_equity=10_000.0)
    d = strat.on_bar(bar, history, acct)
    assert d.action == "buy"
    q = strat.quote(mid=ref, inventory=0.0, sigma=strat._sigma_estimate(history), horizon=0.5)
    assert abs(d.take - q["ask"]) < 1e-9


# --------------------------------------------------------------------------- the whole protocol


@pytest.fixture(scope="module")
def k5_protocol():
    """The whole K5 protocol over the real FRED SP500 series, run once. Deterministic."""
    from mql5bots.respec.k5_quote_ladder import run_protocol
    return run_protocol(verbose=False)


def test_the_extractor_is_the_corrected_run_e2e(k5_protocol):
    """The re-measurement is only admissible if the extractor IS the corrected gate."""
    vc = k5_protocol["extractor_check"]
    assert vc["trades_match"] is True
    assert vc["return_match"] is True
    assert vc["pnls_match"] is True


def test_step_1_the_f6_zero_trade_fix_is_not_reverted(k5_protocol):
    """The pre-fix bot TRADES (the F6 fix stands): not 0 trades, and no phantom stop win."""
    for label in ("DEV", "TEST"):
        m = k5_protocol["pre_fix_corrected"][label]
        assert m["trades"] > 0, "the zero-trade bug was reverted on %s" % label
        assert m["phantom"]["stop_exits_that_won"] == 0
        assert m["phantom"]["phantom_share_of_net"] in (0.0, -0.0)


def test_step_1_the_remeasurement_ruins_and_fails_the_gate(k5_protocol):
    """On the corrected engine the book is a RUIN in both windows and the gate FAILS."""
    for label in ("DEV", "TEST"):
        m = k5_protocol["pre_fix_corrected"][label]
        assert m["net"] is not None and m["net"] < 0.0
        assert m["gate"]["gate_passed"] is False
        assert m["drawdown_halt"]["halted"] is True


def test_step_2_the_defect_is_a_one_to_thirty_plus_reward_risk(k5_protocol):
    """The measured geometry: the take target is ~2 bps against a ~75-100 bps stop."""
    for label in ("DEV", "TEST"):
        g = k5_protocol["pre_fix_corrected"][label]["geometry"]
        assert g["median_reward_risk"] is not None
        assert g["median_reward_risk"] < 0.05, g["median_reward_risk"]     # worse than 1:20
        assert g["median_take_bps"] < g["median_stop_bps"]


def test_step_2_the_take_target_is_below_the_round_trip_cost(k5_protocol):
    """A target below the cost of reaching it cannot be a profit — the defect, stated numerically."""
    g = k5_protocol["pre_fix_corrected"]["TEST"]["geometry"]
    assert g["round_trip_cost_bps"] == pytest.approx(ROUND_TRIP_COST_BPS)
    assert g["take_below_cost"] is True
    assert g["take_over_cost"] < 0.10                                       # < 10% of the cost
    assert g["round_trip_cost_bps"] > 40.0


def test_step_2_no_stop_exit_wins_and_the_take_leg_loses(k5_protocol):
    """With the phantom gone, the take leg is net-NEGATIVE and no stop exit wins."""
    for label in ("DEV", "TEST"):
        g = k5_protocol["pre_fix_corrected"][label]["geometry"]
        assert g["stop_exits"] > 0
        assert g["stop_exits_that_won"] == 0
        assert g["take_exits"] > 0
        assert g["take_leg_net"] < 0.0
        assert g["take_exits_that_lost"] > g["take_exits"] // 2


def test_step_3_the_fix_makes_the_geometry_one_to_one(k5_protocol):
    """The fix: reward:risk ~ 1:1 in BOTH windows (nothing else changed)."""
    for label in ("DEV", "TEST"):
        g = k5_protocol["fixed_corrected"][label]["geometry"]
        assert g["take_at_stop"] is True
        assert g["median_reward_risk"] == pytest.approx(1.0, abs=0.02)


def test_step_3_the_honest_outcome_gross_up_net_not(k5_protocol):
    """The fix improves the GROSS and does NOT improve the NET — reported, not hidden."""
    pre = k5_protocol["pre_fix_corrected"]["TEST"]
    fix = k5_protocol["fixed_corrected"]["TEST"]
    assert fix["gross_pnl"] > pre["gross_pnl"]                 # the raw result improves
    assert fix["cost_paid"] > pre["cost_paid"]                 # by taking on more turnover
    assert fix["net"] <= pre["net"] + 1e-9                     # the net does NOT improve
    assert fix["gate"]["gate_passed"] is False


def test_step_3_the_fix_still_ruins(k5_protocol):
    """Whatever it measures, the fixed bot is not viable: it ruins in both windows."""
    for label in ("DEV", "TEST"):
        m = k5_protocol["fixed_corrected"][label]
        assert m["net"] < 0.0
        assert m["drawdown_halt"]["halted"] is True
        assert m["gate"]["gate_passed"] is False


def test_controls_do_not_profit_on_the_corrected_engine(k5_protocol):
    """A time-reversed series and a zero-drift GBM must not profit."""
    for c in k5_protocol["controls"]:
        assert c["net"] < 0.0, c


def test_the_baseline_is_not_measured_and_the_verdict_is_still_losing(k5_protocol):
    """The literal unmodified bot still makes 0 trades, so `fixed` is unreachable."""
    b = k5_protocol["baseline_unmodified"]
    assert b["trades"] == 0
    assert b["total_return"] is None        # NOT MEASURED, never 0.0
    assert k5_protocol["verdict"] == "still-losing"
    assert k5_protocol["baseline_pre_fix"]["net"] < 0.0


def test_the_pre_registration_carries_a_measured_separation(k5_protocol):
    """`ReSpec` refuses a re-spec with no measured separation — so there must be one."""
    att = k5_protocol["respec"].attribution
    assert att is not None and att["separation"]
    assert att["chosen_feature"] == "reward_risk"
    assert any(v["auc"] is not None for v in att["separation"].values())


def test_the_record_is_written_with_the_required_fields():
    """A MISSING RECORD FAILS THE UNIT: `out/wave_fix3/K5.json` must exist and carry the facts."""
    import json
    import os
    from mql5bots.respec.k5_quote_ladder import RECORD_JSON
    assert os.path.exists(RECORD_JSON), "the K5 record is missing: %s" % RECORD_JSON
    with open(RECORD_JSON, "r", encoding="utf-8") as fh:
        rec = json.load(fh)
    for key in ("unit", "bot_id", "step_1_remeasure", "step_2_defect", "step_3_fix",
                "comparison_TEST", "verdict", "disclosure", "baseline_unmodified"):
        assert key in rec, "the record is missing %r" % key
    assert rec["unit"] == "K5"
    assert rec["bot_id"] == "Apex_QuoteLadder"
    # the re-measurement is a loss with the phantom removed
    assert rec["step_1_remeasure"]["phantom_removed"]["TEST_phantom_stop_wins"] == 0
    assert rec["step_1_remeasure"]["pre_fix_corrected"]["TEST"]["net"] < 0.0
    # the defect is stated with its number
    assert rec["step_2_defect"]["evidence"]["TEST_geometry"]["take_below_cost"] is True
    # the fix measures 1:1
    assert rec["step_3_fix"]["fixed_corrected"]["TEST"]["geometry"]["median_reward_risk"] == \
        pytest.approx(1.0, abs=0.02)
    assert rec["verdict"] == "still-losing"
