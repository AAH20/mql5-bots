"""Tests for WAVE_SHAPE unit S3 -- the PRE-REGISTERED SPREAD.

WHAT IS PINNED HERE, and why each pin exists
--------------------------------------------
1. **THE SELECTION RULE IS FIXED BEFORE THE RUN.** The registration declares the pair, the direction
   rule, the threshold, the benchmarks, the window, the family and the evaluated reading. The
   evaluated reading must be one of the declared family readings and it is the DECLARED one -- not
   the family's best.
2. **THE SELECTION STEP IS REFUSED STRUCTURALLY.** ``select`` raises ``SelectionAfterSeeing``: picking
   the family's best after seeing the readings is exactly how E1-a's PBO became 1.0, so there is no
   API through which it can happen.
3. **A REGISTRATION DATED AFTER THE RUN IS REFUSED** (``PostHocRegistration``) -- the same ordering
   rule the repeat detector already applies to a parameter region.
4. **BOTH BENCHMARKS ARE REPORTED, AND THE PRIMARY MATCHES THE EXPOSURE.** The book is long one leg
   and short the other, so its net exposure is zero and the primary benchmark is CASH; the buy-and-
   hold of each leg is reported beside it, always, whichever way the result falls.
5. **THE GATE IS UNCHANGED AND NOTHING IS PROMOTED.** The checks come from
   ``tools.eval_runner.gate_checks``; ``promoted`` is ``False``; there is no raw-return path.
6. **``None`` IS NOT MEASURED, NEVER 0.** A statistic that cannot be measured FAILS its condition and
   the condition is NAMED in ``not_measured``.
7. **THE HELD-OUT SPLIT IS A DECLARED RULE**, and both halves are reported.

The tests read the programme's REAL records and the REAL FRED inputs. Nothing is invented.

Run: pytest tests/test_spread_prereg.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import json
import os

import pytest

from mql5bots.loop import repeat_detector as rd
from mql5bots.shape import spread_prereg as sp
from tools.eval_runner import GATE_CONDITIONS, gate_checks


@pytest.fixture(scope="module")
def result():
    return sp.run_once()


@pytest.fixture(scope="module")
def record():
    return sp.build_record()


# --------------------------------------------------------------- 1. the registration


def test_the_registration_declares_the_whole_selection_rule():
    reg = sp.REGISTRATION
    assert reg.pair == (("leg_0", "NASDAQCOM"), ("leg_1", "DGS10"))
    assert reg.direction_rule.strip()
    assert reg.threshold_sessions == 20
    assert reg.lag_sessions == 1
    assert reg.charges_both_legs is True
    assert reg.reading in reg.family_readings
    assert reg.reading == sp.PRIMARY_READING
    assert reg.primary_benchmark == "cash"
    assert "buy-and-hold" in reg.secondary_benchmark
    assert reg.window == sp.WINDOW
    assert reg.digest() and len(reg.digest()) == 64


def test_the_registration_digest_covers_the_declaration():
    """A re-declared selection rule is a DIFFERENT registration, so it cannot be passed off."""
    other = sp.Registration(**{**{f: getattr(sp.REGISTRATION, f)
                                  for f in sp.REGISTRATION.__dataclass_fields__},
                               "threshold_sessions": 30})
    assert other.digest() != sp.REGISTRATION.digest()


def test_the_registration_is_declared_before_the_run():
    assert sp.REGISTRATION.registered_at < sp.EVALUATED_AT
    assert sp.run_once()["the_selection_was_fixed_before_the_run"] is True


def test_a_post_hoc_registration_is_refused():
    with pytest.raises(sp.PostHocRegistration):
        sp.run_once(evaluated_at="2026-10-18T04:00:00+00:00")   # before the registration


def test_the_evaluated_reading_is_the_declared_one(result):
    assert result["reading"] == sp.PRIMARY_READING
    assert result["reading"] == sp.REGISTRATION.reading


def test_selecting_from_the_family_is_refused(result):
    """The defect that produced E1-a's PBO of 1.0 has no API here."""
    with pytest.raises(sp.SelectionAfterSeeing):
        sp.select(result["family_readings"])


def test_the_declared_region_was_declared_before_the_evaluation():
    region = sp.REGISTRATION.parameter_region()
    assert isinstance(region, rd.ParameterRegion)
    assert region.declared_at == sp.REGISTRATION.registered_at < sp.EVALUATED_AT
    assert region.centre["threshold_sessions"] == 20.0


# --------------------------------------------------------------- 2. the exposure and benchmarks


def test_the_book_is_market_neutral_by_construction():
    off = [False, True, False]
    eq_t, dur_t = sp._targets("spread_prereg", off)
    for eq, dur in zip(eq_t, dur_t):
        assert eq == -dur, "the two legs must be equal and opposite"
    assert all(abs(eq) == 1.0 for eq in eq_t)
    rotated_eq, rotated_dur = sp._targets("rotation_incumbent", off)
    assert all(e >= 0.0 for e in rotated_eq) and all(d >= 0.0 for d in rotated_dur)


def test_an_undeclared_reading_is_refused():
    with pytest.raises(sp.PreRegistrationError):
        sp._targets("spread_prereg_v2", [False])


def test_both_benchmarks_are_reported(result):
    benchmarks = result["benchmarks"]
    assert benchmarks["cash_primary"]["total_return"] == 0.0
    assert benchmarks["cash_primary"]["information_ratio_vs_cash"] is not None
    assert benchmarks["leg_0_buyhold_secondary"]["total_return"] is not None
    assert benchmarks["leg_1_buyhold_reported"]["total_return"] is not None
    assert result["primary_benchmark"] == "cash"
    assert "buy-and-hold" in result["secondary_benchmark"]


def test_the_measured_net_exposure_is_zero_and_the_gross_is_two(result):
    assert result["measurement"]["net_exposure"] == 0.0
    assert result["measurement"]["gross_exposure"] == 2.0
    assert result["measurement"]["charges_both_legs"] is True


# --------------------------------------------------------------- 3. the gate


def test_the_gate_is_the_runners_own_and_is_unchanged(result):
    checks = result["gate_evidence"]["checks"]
    assert sorted(checks) == sorted(GATE_CONDITIONS)
    assert result["gate_evidence"]["gate_passed"] == (all(checks.values())
                                                      and not result["gate_evidence"]["not_measured"])


def test_nothing_is_promoted_and_the_bots_stay_withheld(result, record):
    assert result["promoted"] is False
    assert result["withheld"] is True
    assert record["the_result"]["promoted"] is False
    assert record["iron_rules_upheld"]["the_14_bots_stay_withheld"] is True
    assert record["iron_rules_upheld"]["no_raw_return_promotion"] is True


def test_none_is_not_measured_never_zero():
    """A statistic that cannot be measured FAILS its condition and is NAMED -- never read as 0."""
    from mql5bots.alpha import yield_curve_regime as ycr

    assert ycr.probability_of_backtest_overfitting([[0.1, 0.2, 0.3]]) is None    # one trial only
    checks, not_measured = gate_checks({"net_total_return": 1.0, "measured_cost_bps": 22.185,
                                        "information_ratio": 0.2, "deflated_sharpe_phi_z": 0.99,
                                        "pbo": None})
    assert checks["pbo_below_0.5"] is False
    assert "pbo_below_0.5" in not_measured


# --------------------------------------------------------------- 4. the held-out split


def test_the_held_out_split_is_a_declared_rule_and_both_halves_are_reported(result):
    split = result["held_out_split"]
    assert split["rule"].strip()
    first, second = split["in_sample"], split["held_out"]
    assert first["n_observations"] > 0 and second["n_observations"] > 0
    assert (first["n_observations"] + second["n_observations"]
            == result["measurement"]["n_observations"])
    assert first["last_session"] < second["first_session"]
    for half in (first, second):
        assert half["net_total_return"] is not None
        assert half["information_ratio_vs_cash"] is not None


# --------------------------------------------------------------- 5. the record


def test_the_record_carries_both_jobs(record):
    assert record["unit"] == "S3" and record["wave"] == "WAVE_SHAPE"
    assert record["the_registration"]["digest"] == sp.REGISTRATION.digest()
    assert record["the_registration"]["parameter_region"]["declared_before_evaluation"] is True
    assert record["the_result"]["gate_evidence"]["checks"]
    blind = record["the_detectors_blind_spot_closed"]
    assert blind["the_detector_is_unchanged"] is True
    assert blind["measured"]["before_the_landed_join"]["refused_as_InvalidRegion"] == 6
    assert blind["measured"]["after_the_declared_axes"]["instrument_in_the_key"] == 6
    assert blind["measured"]["the_instrument_blind_collision"]["before_same_region"] is True
    assert blind["measured"]["the_instrument_blind_collision"]["after_same_region"] is False
    spread = blind["measured"]["the_cross_instrument_repeat"]
    assert spread["before"]["repeat_caught"] is False
    assert spread["after"]["repeat_caught"] is True
    assert spread["after"]["genuine_derivation_admitted"] is True


def test_the_record_reads_the_result_plainly(record):
    reading = record["the_reading_of_the_result"]
    assert "deflated Sharpe" in reading["what_passed_and_what_failed"]
    assert "select" in reading["the_pbo_is_read_plainly"]
    assert "Rule 1" in reading["the_annualized_sharpe_and_the_primary_information_ratio_coincide"]
    assert record["the_result"]["promoted"] is False


def test_the_record_is_written_where_the_brief_requires(tmp_path):
    target = os.path.join(str(tmp_path), "S3.json")
    written = sp.write_record(path=target)
    assert written == target
    with open(target, encoding="utf-8") as handle:
        payload = json.load(handle)
    assert payload["the_result"]["gate_evidence"]["checks"]
    assert sp.record_path().endswith(os.path.join("out", "wave_shape", "S3.json"))


def test_the_measurement_is_deterministic(result):
    again = sp.run_once()
    assert json.dumps(result["measurement"], sort_keys=True) == json.dumps(again["measurement"],
                                                                          sort_keys=True)
    assert result["gate_evidence"]["checks"] == again["gate_evidence"]["checks"]


def test_the_harness_reproduces_the_cited_derivations_own_reading(result):
    """E1-a's recorded numbers, recomputed here: the two sets are measured by the same machinery."""
    reproduction = result["reproduces_the_cited_derivation"]
    assert reproduction["measured"] is True
    assert reproduction["record"] == "out/wave_evolve2/E1.json"
    assert reproduction["delta_net_total_return"] == pytest.approx(0.0, abs=1e-6)
    assert reproduction["delta_information_ratio"] == pytest.approx(0.0, abs=1e-6)


def test_no_promise_of_a_positive_result_is_written():
    """The brief's iron rule, checked on this unit's own sources rather than trusted."""
    banned = ("ensure", "guarantee", "absolute alpha")
    for path in (sp.__file__, os.path.join(os.path.dirname(sp.__file__),
                                           os.pardir, "loop", "region_axis.py")):
        with open(os.path.abspath(path), encoding="utf-8") as handle:
            text = handle.read().lower()
        for word in banned:
            assert word not in text, "%s in %s" % (word, path)


def test_the_record_makes_no_performance_claim(record):
    text = json.dumps(record).lower()
    for word in ("ensure", "guarantee", "absolute alpha", "profitable", "risk-free"):
        assert word not in text
    assert record["what_this_does_NOT_claim"]
