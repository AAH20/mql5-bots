"""Tests for WAVE_CONTROL unit C2 -- THE CONTROLS (zero-drift random walk, reversed series).

WRITTEN BEFORE THE MODULE. The first run of this file is against a STUB, so the first failures are
ASSERTIONS about behaviour the module does not yet have -- never an ImportError.

WHAT IS BEING TESTED
--------------------
1. THE TWO CONTROLS ARE THE ONES THE SKILL NAMES, and they are built from the SAME data.
   ``zero_drift_random_walk``: a driftless walk carrying each symbol's OWN realised volatility, so a
   market-neutral book must earn NOTHING on it. ``reversed_series``: the same timestamps with each
   symbol's closes reversed, so a rule that only wins forwards is exposed as a disguised directional
   bet on the sample's drift.
2. THEY ARE DETERMINISTIC, and the seed is a RECORDED CONSTANT -- re-running produces the identical
   panel, and a different seed produces a different one. The reversed series needs no seed: the
   transformation is its own inverse.
3. THE CONTROL IS A CONTROL ONLY IF IT RUNS UNDER THE IDENTICAL CONDITIONS: same book code
   (``mql5bots.shape.cross_sectional``), same declared family, same parameters, same measured cost,
   same ``n_trials``, same gate (``tools.eval_runner``'s four conditions, unchanged). These tests
   pin the conditions rather than trusting the prose.
4. THE VERDICT RULE IS STRUCTURAL, NOT EDITORIAL. A control that clears the full gate returns
   ``INVALIDATED``; the function cannot be talked into ``NOT_FALSIFIED``. A control that could not
   be measured is NOT MEASURED -- never read as a pass and never as a failure.
5. NO PROMISE WORDS, no network, no write under ``out/`` except by an explicit call.

A NOTE ON WHAT A SYNTHETIC PANEL CAN AND CANNOT DO HERE
-------------------------------------------------------
The synthetic panels in this file test the MACHINERY of the controls: that the walk is driftless,
that the volatility matches, that the structure is preserved, that the gate is the gate. They say
nothing about any market. The readings that go in the record come from the corpus run, and the
record carries that boundary in its own words.
"""
from __future__ import annotations

import datetime as _dt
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

from mql5bots.shape import controls as ct                       # noqa: E402
from mql5bots.shape import cross_sectional as xs                # noqa: E402
from tools.eval_runner import GATE_CONDITIONS                   # noqa: E402

CORPUS = os.path.expanduser("~/knowledge/dcc-phase-signals/data/long_history")


def _corpus_available() -> bool:
    return os.path.isdir(CORPUS) and len(
        [f for f in os.listdir(CORPUS) if f.endswith(".csv")]) >= 20


# --------------------------------------------------------------------------- synthetic panels

def _dates(n: int):
    d0 = _dt.date(2015, 1, 5)
    return [(d0 + _dt.timedelta(days=i)).isoformat() for i in range(n)]


def _walk_panel(closes_by_symbol, dates):
    return {sym: {dates[i]: float(closes[i]) for i in range(len(dates))}
            for sym, closes in closes_by_symbol.items()}


def _two_name_panel():
    """Three closes per name: A rises then falls, B is flat-then-down. Hand-computable vol."""
    dates = _dates(3)
    return _walk_panel({"AAA": [100.0, 110.0, 99.0], "BBB": [50.0, 50.0, 50.0]}, dates), dates


def _wide_panel(n_symbols: int = 24, n_sessions: int = 600):
    """A deterministic panel wide enough that the cross-sectional book can form both sides.

    No RNG: a per-symbol trend plus a per-symbol phase sinusoid, so the ranking changes over time
    and every symbol has a distinct volatility. Deterministic by construction, so a reading taken
    from it is reproducible to the last bit.
    """
    dates = _dates(n_sessions)
    closes = {}
    for k in range(n_symbols):
        name = "SYM%02d" % k
        drift = 0.0004 * ((k % 7) - 3)
        amp = 0.010 + 0.002 * (k % 5)
        phase = 0.7 * k
        series = []
        price = 20.0 + k
        for t in range(n_sessions):
            r = drift + amp * math.sin(phase + 0.11 * t)
            price *= (1.0 + r)
            series.append(price)
        closes[name] = series
    return _walk_panel(closes, dates), dates


# ---------------------------------------------------------------- A. the module's own contract

def test_module_docstring_states_both_controls_in_words():
    doc = (ct.__doc__ or "").lower()
    assert "zero-drift" in doc or "zero drift" in doc, \
        "the module must state the zero-drift control, in words"
    assert "reverse" in doc, "the module must state the reversed-series control, in words"
    assert "invalidat" in doc, \
        "the module must state that a control that also passes INVALIDATES the primary result"
    assert "seed" in doc, "the module must state that the seeds are recorded"


def test_module_makes_no_promise_of_a_positive_result():
    with open(os.path.join(ROOT, "src", "mql5bots", "shape", "controls.py"),
              encoding="utf-8") as handle:
        source = handle.read().lower()
    for banned in ("ensure", "guarantee", "absolute alpha", "risk-free", "will profit"):
        assert banned not in source, \
            "the module must carry no promise of a positive result (found %r)" % (banned,)


def test_module_reaches_no_network():
    with open(os.path.join(ROOT, "src", "mql5bots", "shape", "controls.py"),
              encoding="utf-8") as handle:
        source = handle.read()
    for token in ("urlopen", "requests.", "socket.", "httpx", "urllib.request"):
        assert token not in source, "the control must not fetch anything at runtime (%r)" % (token,)


def test_record_path_is_the_mandatory_one():
    assert ct.RECORD_PATH.replace(os.sep, "/") == "out/wave_control/C2.json"


def test_declared_constants_are_fixed_before_the_run():
    assert ct.DECLARED_AT <= ct.EVALUATED_AT, \
        "the declaration must be fixed at or before the evaluation instant"
    assert isinstance(ct.SEED_ZERO_DRIFT, int) and ct.SEED_ZERO_DRIFT > 0
    assert ct.ZERO_DRIFT_METHOD == "zero_mean_simple_returns_exact_sd", \
        "the walk method must be a declared constant, not an implicit choice"
    assert ct.COST_BPS == xs.COST_BPS, "a control run at a different cost is not a control"


def test_the_two_controls_are_named_and_registered():
    assert ct.CONTROL_NAMES == ("zero_drift_random_walk", "reversed_series")


# ------------------------------------------------------------ B. realised volatility of a panel

def test_realised_volatility_is_the_sample_sd_of_simple_returns():
    panel, _ = _two_name_panel()
    vol = ct.realised_volatility(panel)
    # AAA: +10% then -10% -> sample sd of [0.10, -0.10] with ddof=1
    expected = math.sqrt(((0.1 - 0.0) ** 2 + (-0.1 - 0.0) ** 2) / 1.0)
    assert abs(vol["AAA"] - expected) < 1e-12
    assert abs(vol["BBB"] - 0.0) < 1e-12, "a constant price has zero volatility, not None"


def test_realised_volatility_is_none_when_it_cannot_be_measured():
    dates = _dates(2)
    panel = _walk_panel({"AAA": [100.0, 101.0]}, dates)
    assert ct.realised_volatility(panel)["AAA"] is None, \
        "one return is not a sample -- NOT MEASURED, never a fabricated zero"


# ------------------------------------------------------------- C. the zero-drift random walk

def test_walk_is_deterministic_for_one_seed():
    panel, _ = _wide_panel(8, 60)
    a = ct.zero_drift_walk(panel, seed=ct.SEED_ZERO_DRIFT)
    b = ct.zero_drift_walk(panel, seed=ct.SEED_ZERO_DRIFT)
    assert a == b, "the same seed must reproduce the identical panel"


def test_a_different_seed_produces_a_different_walk():
    panel, _ = _wide_panel(8, 60)
    a = ct.zero_drift_walk(panel, seed=ct.SEED_ZERO_DRIFT)
    b = ct.zero_drift_walk(panel, seed=ct.SEED_ZERO_DRIFT + 1)
    assert a != b, "the seed must actually be used"


def test_walk_has_exactly_zero_drift():
    panel, _ = _wide_panel(10, 200)
    walk = ct.zero_drift_walk(panel, seed=ct.SEED_ZERO_DRIFT)
    for symbol in sorted(walk):
        dates = sorted(walk[symbol])
        closes = [walk[symbol][d] for d in dates]
        rets = [closes[i] / closes[i - 1] - 1.0 for i in range(1, len(closes))]
        assert abs(sum(rets) / len(rets)) < 1e-12, \
            "%s carries drift %r: a zero-drift control that drifts is not a control" \
            % (symbol, sum(rets) / len(rets))


def test_walk_carries_the_same_realised_volatility():
    panel, _ = _wide_panel(10, 200)
    walk = ct.zero_drift_walk(panel, seed=ct.SEED_ZERO_DRIFT)
    real = ct.realised_volatility(panel)
    got = ct.realised_volatility(walk)
    for symbol in sorted(panel):
        assert abs(got[symbol] - real[symbol]) < 1e-12, \
            "%s: realised volatility %r != %r -- the control must match the SAME volatility" \
            % (symbol, got[symbol], real[symbol])


def test_walk_preserves_the_panel_structure_exactly():
    panel, dates = _wide_panel(6, 40)
    # a ragged panel: one symbol missing a session in the middle
    del panel["SYM02"][dates[10]]
    walk = ct.zero_drift_walk(panel, seed=ct.SEED_ZERO_DRIFT)
    for symbol in sorted(panel):
        assert set(walk[symbol]) == set(panel[symbol]), \
            "%s: the walk must exist on exactly the sessions the real series has, and no others" \
            % (symbol,)


def test_walk_prices_are_positive_and_start_at_the_real_first_close():
    panel, dates = _wide_panel(6, 40)
    walk = ct.zero_drift_walk(panel, seed=ct.SEED_ZERO_DRIFT)
    for symbol in sorted(panel):
        ordered = sorted(walk[symbol])
        assert all(walk[symbol][d] > 0.0 for d in ordered), "a price must stay positive"
        assert abs(walk[symbol][ordered[0]] - panel[symbol][sorted(panel[symbol])[0]]) < 1e-12, \
            "the walk is anchored at the symbol's own first close, so the scale does not move"


def test_walk_records_the_seed_it_used():
    panel, _ = _wide_panel(4, 20)
    walk, meta = ct.zero_drift_walk(panel, seed=12345, with_meta=True)
    assert meta["seed"] == 12345, "the seed must be RECORDED with the series it produced"
    assert meta["method"] == ct.ZERO_DRIFT_METHOD


def test_walk_drops_a_symbol_whose_volatility_cannot_be_measured():
    dates = _dates(5)
    panel = _walk_panel({"AAA": [100.0, 101.0, 102.0, 103.0, 104.0],
                         "BBB": [10.0, 11.0, 12.0, 13.0, 14.0]}, dates)
    panel["BBB"] = {dates[0]: 10.0}                    # one close: no measurable return
    walk, meta = ct.zero_drift_walk(panel, seed=ct.SEED_ZERO_DRIFT, with_meta=True)
    assert "BBB" in meta["dropped_symbols"], \
        "a symbol without a measurable volatility is DROPPED and named, never given a zero-vol walk"
    assert "BBB" not in walk


# ------------------------------------------------------------------- D. the reversed series

def test_reversed_series_keeps_the_timestamps_and_reverses_the_closes():
    panel, dates = _two_name_panel()
    rev = ct.reversed_series(panel)
    assert sorted(rev["AAA"]) == dates, "the timestamps must be the original ones"
    assert [rev["AAA"][d] for d in dates] == [99.0, 110.0, 100.0], \
        "the closes must be the same values in reversed order"


def test_reversed_series_is_its_own_inverse():
    panel, _ = _wide_panel(6, 40)
    assert ct.reversed_series(ct.reversed_series(panel)) == panel


def test_reversed_series_flips_the_drift_exactly():
    panel, _ = _wide_panel(6, 80)
    rev = ct.reversed_series(panel)
    for symbol in sorted(panel):
        a = [panel[symbol][d] for d in sorted(panel[symbol])]
        b = [rev[symbol][d] for d in sorted(rev[symbol])]
        log_a = sum(math.log(a[i] / a[i - 1]) for i in range(1, len(a)))
        log_b = sum(math.log(b[i] / b[i - 1]) for i in range(1, len(b)))
        assert abs(log_a + log_b) < 1e-9, \
            "%s: the reversed series must carry the drift with its sign flipped" % (symbol,)
        total_a = a[-1] / a[0] - 1.0
        total_b = b[-1] / b[0] - 1.0
        assert abs((1.0 + total_a) * (1.0 + total_b) - 1.0) < 1e-9, \
            "%s: the reversed total return telescopes to the reciprocal" % (symbol,)


def test_reversed_series_is_deterministic_and_needs_no_seed():
    panel, _ = _wide_panel(4, 30)
    assert ct.reversed_series(panel) == ct.reversed_series(panel)
    assert ct.reversed_series_meta()["seed"] is None, \
        "the reversed series is deterministic by construction, and the record must say so"


def test_reversed_series_is_positive_and_structurally_identical():
    panel, dates = _wide_panel(6, 40)
    del panel["SYM01"][dates[7]]
    rev = ct.reversed_series(panel)
    for symbol in sorted(panel):
        assert set(rev[symbol]) == set(panel[symbol])
        assert all(v > 0.0 for v in rev[symbol].values())


# ------------------------------------------------------- E. both controls, from the same data

def test_control_panels_returns_both_controls_with_their_provenance():
    panel, _ = _wide_panel(6, 40)
    panels = ct.control_panels(panel)
    assert set(panels) == set(ct.CONTROL_NAMES)
    assert panels["zero_drift_random_walk"]["meta"]["seed"] == ct.SEED_ZERO_DRIFT
    assert panels["reversed_series"]["meta"]["seed"] is None
    assert panels["zero_drift_random_walk"]["panel"] != panel
    assert panels["reversed_series"]["panel"] != panel


# --------------------------------------------- F. the IDENTICAL book logic runs on each control

def test_the_same_book_logic_runs_on_the_walk_and_forms_a_book():
    panel, _ = _wide_panel(24, 600)
    walk = ct.zero_drift_walk(panel, seed=ct.SEED_ZERO_DRIFT)
    measured = xs.run_book(walk, cost_bps=xs.COST_BPS)
    assert measured["rebalances"] > 0, "the book must form on the control panel"
    assert measured["net_total_return"] is not None, \
        "the book must produce a measured P&L on the control, not an empty book"
    assert measured["cost_drag"] > 0.0, \
        "the control is charged the SAME measured cost -- a free control is not a control"


def test_the_control_book_keeps_the_identical_schedule():
    panel, _ = _wide_panel(24, 600)
    walk = ct.zero_drift_walk(panel, seed=ct.SEED_ZERO_DRIFT)
    real = xs.run_book(panel, cost_bps=xs.COST_BPS)
    got = xs.run_book(walk, cost_bps=xs.COST_BPS)
    assert got["rebalances"] == real["rebalances"], \
        "the rebalance schedule depends on the axis, which the control preserves"
    assert got["first_book_date"] == real["first_book_date"]


# ------------------------------------- G. the identical GATE on all three readings

def test_measure_through_the_gate_reports_the_runners_own_conditions():
    panel, _ = _wide_panel(24, 600)
    reading = ct.measure_through_the_gate(panel, label="primary")
    assert tuple(reading["gate"]["checks"]) == tuple(GATE_CONDITIONS), \
        "the control must be judged by the runner's own four conditions, unchanged"
    assert reading["label"] == "primary"


def test_measure_through_the_gate_charges_the_same_cost_and_the_same_n_trials():
    panel, _ = _wide_panel(24, 600)
    a = ct.measure_through_the_gate(panel, label="a")
    b = ct.measure_through_the_gate(ct.reversed_series(panel), label="b",
                                    n_trials=a["n_trials"])
    assert a["n_trials"] == b["n_trials"] == ct.declared_n_trials()
    assert a["gate"]["measured_cost_bps"] == b["gate"]["measured_cost_bps"] == xs.COST_BPS
    assert a["family_size"] == b["family_size"] == len(xs.trial_family())


def test_n_trials_is_derived_from_the_registry_not_typed():
    assert ct.declared_n_trials() == xs.s2_registry().n_trials()


def test_measurement_is_deterministic_on_the_same_panel():
    panel, _ = _wide_panel(24, 600)
    a = ct.measure_through_the_gate(panel, label="x")
    b = ct.measure_through_the_gate(panel, label="x")
    assert a["measurement"]["net_total_return"] == b["measurement"]["net_total_return"]
    assert a["deflated_sharpe_phi_z"] == b["deflated_sharpe_phi_z"]


def test_an_unmeasurable_book_reports_none_not_zero():
    panel, dates = _wide_panel(4, 300)                 # 4 symbols: cannot fill 2 x 10
    reading = ct.measure_through_the_gate(panel, label="empty")
    assert reading["measurement"]["net_total_return"] is None, \
        "a book that never forms is NOT MEASURED -- never a P&L of zero"
    assert reading["gate"]["gate_passed"] is False
    assert "positive_net_at_measured_cost" in reading["gate"]["not_measured"]


# ------------------------------------- G2. the per-session reading: does it EARN anything?

def test_per_session_stats_are_the_arithmetic_mean_and_its_t():
    stats = ct.per_session_stats([0.01, -0.01, 0.02, -0.02])
    assert abs(stats["mean"] - 0.0) < 1e-15
    assert stats["t_stat"] == pytest.approx(0.0, abs=1e-12)
    assert stats["indistinguishable_from_zero"] is True


def test_per_session_stats_are_none_below_two_observations():
    stats = ct.per_session_stats([0.01])
    assert stats["mean"] is None and stats["t_stat"] is None, \
        "one observation is NOT MEASURED -- never a zero mean"


def test_the_walk_earns_nothing_per_session_even_though_it_compounds_downwards():
    """The control's real question, and the reason the compounded total is not enough.

    A driftless book compounds DOWNWARD (the variance drain), so its compounded total is a large
    loss without its per-session mean having moved. The reading that answers "does it earn anything"
    is the per-session mean's t. On THIS fixture the guard is deliberately loose (|t| < 5): the book
    holds for 21 sessions, so successive session returns overlap and the naive standard error
    understates the sampling spread -- the strict 1.96 assertion is made on the corpus, where the
    measured reading is taken.
    """
    panel, _ = _wide_panel(24, 600)
    walk = ct.zero_drift_walk(panel, seed=ct.SEED_ZERO_DRIFT)
    reading = ct.measure_through_the_gate(walk, label="walk")
    gross = reading["per_session"]["gross"]
    assert gross["mean"] is not None
    assert abs(gross["t_stat"]) < 5.0, \
        "the zero-drift walk must earn nothing per session (t = %r)" % (gross["t_stat"],)
    assert abs(gross["mean"]) < 0.2 * abs(gross["sd"]), \
        "the per-session mean must be small beside the per-session spread"


# ------------------------------- G3. the deflation input's units, reported beside the gate

def test_matched_units_deflation_rescales_to_the_period():
    panel, _ = _wide_panel(24, 600)
    reading = ct.measure_through_the_gate(panel, label="p")
    matched = reading["matched_units_deflation"]
    assert matched["sharpe_per_session"] == pytest.approx(
        reading["annualized_sharpe"] / math.sqrt(ct.TRADING_DAYS), rel=1e-12)
    assert matched["bar_per_session"] is not None
    assert isinstance(matched["clears_the_bar"], bool)


def test_matched_units_reading_is_none_when_the_sharpe_is_unmeasured():
    matched = ct.matched_units_deflation(None, n_trials=25.0, trial_sharpe_variance=0.01,
                                         sample_length=100.0, skew=0.0, kurtosis=3.0)
    assert matched["deflated_sharpe_phi_z"] is None
    assert matched["clears_the_bar"] is None, "NOT MEASURED -- never a fabricated False"


def test_the_gate_and_the_matched_units_sensitivity_are_now_the_SAME_reading():
    """RE-POINTED by unit U4 -- the old claim became false when the gate path was fixed.

    As written before, this asserted ``matched != as_gate_reads_it``: "the two unit conventions must
    give different readings". That was true only because the gate was fed the ANNUALISED Sharpe with
    the annualised trial variance and ``T`` = the session count, while ``matched_units_deflation``
    read the same book per session. Fixing the gate path (``deflated_sharpe_from_series`` on the
    book's own net series) makes both readings the SAME number, so the assertion is inverted rather
    than deleted or relaxed: EQUALITY is now the invariant, and the defect is reconstructed
    explicitly below and shown to be a different number. A test asserting a false claim is rewritten.
    """
    from mql5bots.loop import deflator as df

    reading = ct.measure_through_the_gate(_wide_panel(24, 600)[0], label="p")
    matched = reading["matched_units_deflation"]["deflated_sharpe_phi_z"]
    as_gate_reads_it = reading["deflated_sharpe_phi_z"]
    if matched is None or as_gate_reads_it is None:
        pytest.skip("the deflated Sharpe was not measurable on this panel")

    assert as_gate_reads_it == pytest.approx(matched, rel=1e-12), (
        "the gate's Phi and the matched-units sensitivity are the same book in the same basis, so "
        "they must be one number: gate=%r matched=%r" % (as_gate_reads_it, matched))

    # WHAT THIS FIXTURE CANNOT SHOW, stated rather than faked. The panel is a generated book whose
    # Sharpe is sharply negative, so z is deeply negative in BOTH bases and Phi saturates at 0 in
    # both: the two pairings are indistinguishable here. A "they differ" assertion on this fixture
    # would be measuring floating-point dust, so it is not made. The difference the old test relied
    # on is real and is pinned on non-degenerate inputs in tests/test_deflator_units.py and
    # tests/test_yield_curve_regime.py, where the same units change moves Phi by ~0.03-0.29.
    primary = reading["measurement"]
    defect = df.deflated_sharpe_probability(
        reading["annualized_sharpe"], n_trials=reading["n_trials"],
        trial_sharpe_variance=reading["trial_sharpe_variance"],
        sample_length=float(primary["n_observations"]),
        skew=primary["skew"], kurtosis=primary["raw_kurtosis"],
        units=df.SHARPE_UNITS_PER_PERIOD)
    assert as_gate_reads_it < 1e-6 and defect < 1e-6, (
        "this fixture is expected to be degenerate (Phi at the floor in both bases); if it is not, "
        "add the difference assertion, which would then be measurable: gate=%r defect=%r"
        % (as_gate_reads_it, defect))



def test_the_verdict_reports_the_primary_match_units_reading():
    panel, _ = _wide_panel(24, 600)
    record = ct.run_c2(primary_panel=panel, evaluated_at="2026-10-20T12:00:00+00:00")
    verdict = record["survival_verdict"]
    assert "primary_deflated_sharpe_phi_z_matched_units" in verdict
    assert record["units_finding"]["the_documented_convention"]
    assert record["units_finding"]["labels"]["the_documented_units"].startswith("FETCHED")


# ------------------------------------------------------------- H. the survival verdict

def _gate(passed=False, net=None, ir=None):
    return {"gate_passed": passed, "net_total_return": net, "information_ratio": ir}


def test_the_verdict_maps_every_control_reading_to_a_status():
    verdict = ct.survival_verdict({"zero": _gate(), "rev": _gate()})
    assert verdict["status"] == "NOT_FALSIFIED"


def test_a_control_that_passes_the_whole_gate_INVALIDATES_the_primary():
    verdict = ct.survival_verdict({"zero": _gate(), "rev": _gate(passed=True, net=0.05, ir=0.3)})
    assert verdict["status"] == "INVALIDATED", \
        "a control that also passes must INVALIDATE the primary, never corroborate it"
    assert verdict["controls_that_passed"] == ["rev"]
    assert "INVALIDAT" in verdict["statement"].upper()


def test_a_control_that_only_earns_is_reported_but_does_not_pass():
    verdict = ct.survival_verdict({"zero": _gate(net=0.02, ir=0.11), "rev": _gate()})
    assert verdict["status"] == "NOT_FALSIFIED"
    assert verdict["controls_earning_where_there_is_no_edge"] == ["zero"], \
        "a control that earns on no-edge data is a finding and must be NAMED even if it fails the bar"


def test_an_unmeasured_control_is_not_measured_never_a_pass():
    verdict = ct.survival_verdict({"zero": {"gate_passed": None}, "rev": {"gate_passed": None}})
    assert verdict["status"] == "NOT MEASURED"


def test_the_verdict_cannot_be_talked_into_a_pass():
    """The decision is derived from the readings, so no argument can assert survival."""
    verdict = ct.survival_verdict({"zero": _gate(passed=True)})
    assert verdict["status"] == "INVALIDATED"
    with pytest.raises(TypeError):
        ct.survival_verdict({"zero": _gate()}, "NOT_FALSIFIED")   # type: ignore[call-arg]


# --------------------------------------------------------------- I. the record

def test_run_c2_reports_the_primary_beside_both_controls():
    panel, _ = _wide_panel(24, 600)
    record = ct.run_c2(primary_panel=panel, evaluated_at="2026-10-20T12:00:00+00:00")
    assert record["primary"]["label"] == "primary"
    assert set(record["controls"]) == set(ct.CONTROL_NAMES)
    for name in ct.CONTROL_NAMES:
        control = record["controls"][name]
        assert "gate" in control and "net_total_return" in control
        assert control["seed"] == (ct.SEED_ZERO_DRIFT if name == "zero_drift_random_walk" else None)
    assert record["survival_verdict"]["status"] in ("INVALIDATED", "NOT_FALSIFIED",
                                                    "NOT MEASURED")


def test_run_c2_records_the_seed_and_the_same_conditions_evidence():
    panel, _ = _wide_panel(24, 600)
    record = ct.run_c2(primary_panel=panel, evaluated_at="2026-10-20T12:00:00+00:00")
    assert record["seeds"]["zero_drift_random_walk"] == ct.SEED_ZERO_DRIFT
    assert record["seeds"]["reversed_series"] is None
    same = record["identical_conditions"]
    assert same["cost_bps"] == xs.COST_BPS
    assert same["gate_conditions"] == list(GATE_CONDITIONS)
    assert same["n_trials"] == ct.declared_n_trials()
    assert same["book_logic"] == "mql5bots.shape.cross_sectional"


def test_run_c2_keeps_the_14_bots_withheld_and_claims_nothing():
    panel, _ = _wide_panel(24, 600)
    record = ct.run_c2(primary_panel=panel, evaluated_at="2026-10-20T12:00:00+00:00")
    assert record["withheld"] == {"bots_withheld": True, "count_withheld": 14,
                                  "no_candidate_promoted": True}
    assert "no performance claim" in record["no_performance_claim"].lower()
    assert record["promoted"] == []


def test_run_c2_labels_every_claim_class():
    panel, _ = _wide_panel(24, 600)
    record = ct.run_c2(primary_panel=panel, evaluated_at="2026-10-20T12:00:00+00:00")
    labels = record["labels"]
    assert labels["fetched"] and labels["inferred"] and labels["unverified"]
    text = json.dumps(record).lower()
    for banned in ("ensure", "guarantee", "absolute alpha"):
        assert banned not in text, "the record must carry no promise of a positive result"


def test_run_c2_writes_nothing():
    """``out/`` is immutable against the suite: producing the record must not touch it."""
    target = os.path.join(ROOT, ct.RECORD_PATH)
    before = None
    if os.path.exists(target):
        with open(target, "rb") as handle:
            before = handle.read()
    panel, _ = _wide_panel(24, 600)
    ct.run_c2(primary_panel=panel, evaluated_at="2026-10-20T12:00:00+00:00")
    if before is None:
        assert not os.path.exists(target), "run_c2 must not write the record"
    else:
        with open(target, "rb") as handle:
            assert handle.read() == before, "run_c2 must not overwrite the record"


def test_the_splice_repaired_panel_is_not_measured_unless_requested():
    panel, _ = _wide_panel(24, 600)
    record = ct.run_c2(primary_panel=panel, evaluated_at="2026-10-20T12:00:00+00:00")
    block = record["splice_repaired_corpus"]
    assert block["measured"] is False
    assert block["reason"] == "not requested by this call"
    assert "NOT MEASURED" in block["note"], "an unrun control is never a pass"


def test_the_spliced_panel_helper_returns_what_the_sibling_exposes(monkeypatch):
    """The helper's contract, on a stub -- the sibling's own cost is not this suite's to pay."""
    import types

    from mql5bots import shape as shape_pkg

    fake = types.SimpleNamespace(
        load_repaired_corpus=lambda: {"prices": {"AAA": {"2020-01-01": 1.0}}})
    monkeypatch.setattr(shape_pkg, "spliced_book", fake, raising=False)
    panel, reason = ct._spliced_panel()
    assert reason is None
    assert panel == {"AAA": {"2020-01-01": 1.0}}


def test_the_spliced_panel_helper_names_a_failure_instead_of_passing(monkeypatch):
    """An unavailable second panel is NOT MEASURED and NAMED -- never a silent pass."""
    import types

    from mql5bots import shape as shape_pkg

    def boom():
        raise ValueError("the corpus record is missing")

    monkeypatch.setattr(shape_pkg, "spliced_book",
                        types.SimpleNamespace(load_repaired_corpus=boom), raising=False)
    panel, reason = ct._spliced_panel()
    assert panel is None
    assert reason and "could not build" in reason


# ------------------------------------------------------- J. the corpus (structure, not a book)

@pytest.mark.skipif(not _corpus_available(), reason="the DCC long-history corpus is not on disk")
def test_on_the_real_corpus_the_walk_matches_every_symbols_volatility():
    panel = xs.load_universe()
    walk, meta = ct.zero_drift_walk(panel, seed=ct.SEED_ZERO_DRIFT, with_meta=True)
    assert meta["seed"] == ct.SEED_ZERO_DRIFT
    assert len(walk) + len(meta["dropped_symbols"]) == len(panel)
    real = ct.realised_volatility(panel)
    got = ct.realised_volatility(walk)
    worst = max(abs(got[s] - real[s]) for s in got)
    assert worst < 1e-12, "the corpus walk must carry each symbol's own realised volatility"


@pytest.mark.skipif(not _corpus_available(), reason="the DCC long-history corpus is not on disk")
def test_on_the_real_corpus_the_walk_is_driftless_and_the_reverse_flips_drift():
    panel = xs.load_universe()
    walk = ct.zero_drift_walk(panel, seed=ct.SEED_ZERO_DRIFT)
    rev = ct.reversed_series(panel)
    a = [panel["AAON"][d] for d in sorted(panel["AAON"])]
    b = [rev["AAON"][d] for d in sorted(rev["AAON"])]
    log_a = sum(math.log(a[i] / a[i - 1]) for i in range(1, len(a)))
    log_b = sum(math.log(b[i] / b[i - 1]) for i in range(1, len(b)))
    assert abs(log_a + log_b) < 1e-6
    for symbol in sorted(walk):
        closes = [walk[symbol][d] for d in sorted(walk[symbol])]
        rets = [closes[i] / closes[i - 1] - 1.0 for i in range(1, len(closes))]
        assert abs(sum(rets) / len(rets)) < 1e-12


@pytest.mark.skipif(not _corpus_available(), reason="the DCC long-history corpus is not on disk")
def test_on_the_real_corpus_the_book_forms_on_the_walk_at_the_same_schedule():
    panel = xs.load_universe()
    walk = ct.zero_drift_walk(panel, seed=ct.SEED_ZERO_DRIFT)
    real = xs.run_book(panel, cost_bps=xs.COST_BPS)
    got = xs.run_book(walk, cost_bps=xs.COST_BPS)
    assert got["rebalances"] > 0
    assert got["net_total_return"] is not None
    assert got["rebalances"] == real["rebalances"]
    assert got["first_book_date"] == real["first_book_date"]


@pytest.mark.skipif(not _corpus_available(), reason="the DCC long-history corpus is not on disk")
def test_on_the_real_corpus_the_walk_earns_nothing_per_session():
    """The claim the control exists to make, measured where the reading is taken.

    The assertion is on the PROPERTY (the 95% interval of the per-session gross contains zero on
    data with no edge to harvest), not on a frozen number, so a changed corpus cannot silently pass.
    """
    panel = xs.load_universe()
    walk = ct.zero_drift_walk(panel, seed=ct.SEED_ZERO_DRIFT)
    reading = ct.measure_through_the_gate(walk, label="walk")
    gross = reading["per_session"]["gross"]
    assert gross["mean"] is not None
    assert gross["mean_minus_1_96_se"] <= 0.0 <= gross["mean_plus_1_96_se"], \
        ("the zero-drift walk must earn NOTHING per session; measured mean %r with t %r"
         % (gross["mean"], gross["t_stat"]))
