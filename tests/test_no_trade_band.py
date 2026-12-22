"""Tests for WAVE_SHARPE unit V2 -- THE NO-TRADE BAND (one candidate, a declared threshold).

WRITTEN BEFORE THE MODULE. The first run of this file is against a STUB, so the first failures are
ASSERTIONS about behaviour the module does not yet have -- never an ImportError.

WHAT IS BEING TESTED
--------------------
1. THE CONSTRUCTION, IN WORDS AND AS CODE. A no-trade band is a rule about WHEN to trade: at a
   scheduled rebalance, a name is traded back to its target ONLY when its held weight has drifted
   past a DECLARED threshold. What is ranked and what is held are unchanged from S2 -- the target
   book is the same ranking, the same sides and the same equal weights.
2. THE THRESHOLD IS DECLARED BEFORE THE RUN. It is a committed module constant with its own
   declaration instant, it is a stated fraction of a position size, and there is exactly ONE of it:
   a second threshold would be a re-selection after a result.
3. THE BAND'S EFFECT IS ISOLATED BY A CONTROL. ``band=0`` is the same engine with no band (a full
   rebalance at every scheduled session), so the difference between the candidate and the control is
   the band and nothing else.
4. BOTH BENCHMARKS. The book is market-neutral, so the declared primary benchmark is CASH and the
   equal-weight buy-and-hold of the same universe is reported beside it on every reading.
5. THE COST SWEEP at 0 / 5 / 22.185 bps -- the measured figure is the record's own.
6. THE GATE, UNCHANGED. ``tools.eval_runner.gate_checks`` -- imported, not rebuilt. A missing input
   fails and is NAMED; ``None`` is NOT MEASURED, never 0.
7. WIRED, NOT REBUILT. The information ratio, the deflated Sharpe, the PBO, CPCV and purged K-fold
   are ``signalterm``'s own implementations, reached through the S2 module's adapters.

The synthetic panels below are FIXTURES: they test the machinery and say nothing about a market.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import random
import re
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (os.path.join(ROOT, "src"), ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from mql5bots.shape import cross_sectional as xs            # noqa: E402
from mql5bots.shape import no_trade_band as nt              # noqa: E402
from tools.eval_runner import GATE_CONDITIONS               # noqa: E402

MODULE_PATH = os.path.join(ROOT, "src", "mql5bots", "shape", "no_trade_band.py")


# --------------------------------------------------------------------------- helpers

def _parse(ts):
    parsed = _dt.datetime.fromisoformat(str(ts))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=_dt.timezone.utc)


def _dates(n):
    d0 = _dt.date(2020, 1, 1)
    return [(d0 + _dt.timedelta(days=i)).isoformat() for i in range(n)]


def _panel(closes_by_symbol, dates):
    return {sym: {dates[i]: float(closes[i]) for i in range(len(dates))}
            for sym, closes in closes_by_symbol.items()}


def _drift_panel():
    """A hand-computable panel: AAA compounds +1%/session, BBB is flat.

    With ``lookback=1`` and ``n_side=1`` the rank never changes, so the target is always
    (AAA +0.5, BBB -0.5) and every number below is checkable by hand.
    """
    dates = _dates(6)
    a = [100.0 * (1.01 ** i) for i in range(6)]
    b = [100.0] * 6
    return _panel({"AAA": a, "BBB": b}, dates), dates


def _flip_panel():
    """A panel where the ranking FLIPS: AAA leads for two sessions, then BBB takes over."""
    dates = _dates(5)
    a = [100.0, 101.0, 99.0, 99.0, 99.0]
    b = [100.0, 99.0, 101.0, 103.0, 105.0]
    return _panel({"AAA": a, "BBB": b}, dates), dates


def _fixture_panel(n_symbols=48, n_sessions=400, seed=20261018):
    """A SEEDED synthetic panel -- a test of the MACHINERY, never a market."""
    rng = random.Random(seed)
    dates = _dates(n_sessions)
    panel = {}
    for k in range(n_symbols):
        price = 100.0 + rng.random() * 20.0
        drift = (rng.random() - 0.5) * 0.001
        closes = []
        for _ in range(n_sessions):
            price *= (1.0 + drift + (rng.random() - 0.5) * 0.02)
            closes.append(price)
        panel["S%02d" % k] = {dates[i]: closes[i] for i in range(n_sessions)}
    return panel, dates


def _module_source():
    with open(MODULE_PATH, encoding="utf-8") as handle:
        return handle.read()


# --------------------------------------------------------------------------- 1. the construction

def test_module_states_the_construction_in_words():
    doc = (nt.__doc__ or "").lower()
    assert "no-trade band" in doc, "the module must state the construction, in words"
    assert "drift" in doc, "the module must state WHAT the band is measured against"
    assert "threshold" in doc, "the module must state that a threshold is declared"
    assert "when" in doc, "the module must state that the band is a rule about WHEN to trade"
    assert "market-neutral" in doc or "market neutral" in doc
    assert "cash" in doc, "the module must name the declared primary benchmark"


def test_the_target_book_is_s2s_own_ranking_and_weights():
    """The band changes WHEN trades happen; what is ranked and held is S2's own."""
    assert nt.LOOKBACK_SESSIONS == xs.LOOKBACK_SESSIONS
    assert nt.N_SIDE == xs.N_SIDE
    assert nt.REBALANCE_SESSIONS == xs.REBALANCE_SESSIONS
    assert nt.POSITION_SIZE == pytest.approx(1.0 / (2.0 * nt.N_SIDE))


# --------------------------------------------------------------------------- 2. the declaration

def test_band_threshold_is_a_declared_constant():
    assert isinstance(nt.BAND_THRESHOLD, float)
    assert nt.BAND_THRESHOLD > 0.0


def test_band_threshold_is_a_declared_fraction_of_a_position():
    assert 0.0 < nt.BAND_AS_FRACTION_OF_POSITION < 1.0
    assert nt.BAND_THRESHOLD == pytest.approx(
        nt.BAND_AS_FRACTION_OF_POSITION * nt.POSITION_SIZE)
    assert nt.BAND_THRESHOLD < nt.POSITION_SIZE, \
        "a band wider than one position is not a rebalancing tolerance"


def test_the_band_is_declared_before_the_run():
    assert _parse(nt.BAND_DECLARED_AT) <= _parse(nt.EVALUATED_AT)
    assert _parse(nt.BAND_DECLARED_AT) <= _dt.datetime.now(_dt.timezone.utc)


def test_there_is_exactly_one_declared_threshold():
    """A second threshold constant would be a re-selection after a result."""
    source = _module_source()
    hits = re.findall(r"(?m)^BAND_THRESHOLD\s*[:=]", source)
    assert len(hits) == 1, "the threshold must be declared exactly once"


def test_the_runner_uses_the_declared_threshold_by_default():
    import inspect
    sig = inspect.signature(nt.run_band_book)
    assert sig.parameters["band"].default == nt.BAND_THRESHOLD


def test_declared_threshold_reports_its_own_declaration():
    declaration = nt.declared_threshold()
    assert declaration["threshold"] == nt.BAND_THRESHOLD
    assert declaration["declared_at"] == nt.BAND_DECLARED_AT
    assert declaration["basis"] == nt.BAND_BASIS


# --------------------------------------------------------------------------- 3. the band's effect

def test_a_band_of_zero_is_a_full_rebalance_to_target():
    panel, _ = _drift_panel()
    measured = nt.run_band_book(panel, band=0.0, lookback=1, n_side=1,
                                rebalance_sessions=1, cost_bps=0.0)
    assert measured["book_formed"] is True
    for row in measured["rebalances_detail"]:
        assert row["max_deviation_from_target"] == pytest.approx(0.0, abs=1e-12)


def test_a_name_inside_the_band_is_not_traded():
    """AAA drifts ~0.0025 per session; a 0.01 band holds it, so only the build is paid for."""
    panel, _ = _drift_panel()
    measured = nt.run_band_book(panel, band=0.01, lookback=1, n_side=1,
                                rebalance_sessions=1, cost_bps=22.185)
    assert measured["turnover_total"] == pytest.approx(1.0)
    assert measured["n_banded_total"] > 0
    assert measured["n_traded_total"] == 2, "only the initial build trades"


def test_a_name_outside_the_band_is_traded():
    panel, _ = _drift_panel()
    measured = nt.run_band_book(panel, band=0.001, lookback=1, n_side=1,
                                rebalance_sessions=1, cost_bps=22.185)
    assert measured["turnover_total"] > 1.0
    assert measured["n_traded_total"] > 2


def test_the_band_lowers_the_cost_drag_and_leaves_the_schedule_alone():
    panel, _ = _drift_panel()
    banded = nt.run_band_book(panel, band=0.01, lookback=1, n_side=1,
                              rebalance_sessions=1, cost_bps=22.185)
    control = nt.run_full_rebalance_control(panel, lookback=1, n_side=1,
                                            rebalance_sessions=1, cost_bps=22.185)
    assert banded["rebalances"] == control["rebalances"], "the band is about WHEN, not how often"
    assert banded["cost_drag"] < control["cost_drag"]
    assert banded["turnover_total"] < control["turnover_total"]


def test_a_side_flip_is_traded_under_a_large_band():
    """A name that leaves one side for the other has moved by ~2 x a position: it trades."""
    panel, _ = _flip_panel()
    measured = nt.run_band_book(panel, band=0.4, lookback=1, n_side=1,
                                rebalance_sessions=1, cost_bps=0.0)
    rows = measured["rebalances_detail"]
    flip = [r for r in rows if r["turnover"] > 1.9]
    assert flip, "the session the ranking flipped must trade the whole book"
    assert measured["n_traded_total"] >= 4


def test_the_held_weights_drift_with_returns_between_rebalances():
    """With one rebalance only, the held weights must still move -- the book is bought and held."""
    panel, dates = _drift_panel()
    measured = nt.run_band_book(panel, band=0.01, lookback=1, n_side=1,
                                rebalance_sessions=100, cost_bps=0.0, keep_weights=True)
    weights = measured["weights"]
    longs = [w.get("AAA", 0.0) for w in weights]
    assert len({round(v, 12) for v in longs}) > 1, "a bought-and-held weight must drift"


def test_gross_return_is_earned_on_the_weights_held_coming_into_the_session():
    """Hand-checked on the drift panel: 0.5 x (+1%) - 0.5 x 0 = +0.005 on the first measured day."""
    panel, _ = _drift_panel()
    measured = nt.run_band_book(panel, band=0.0, lookback=1, n_side=1,
                                rebalance_sessions=1, cost_bps=0.0)
    assert measured["gross_series"][0] == pytest.approx(0.005, rel=1e-9)


def test_the_cost_charged_is_the_traded_notional_at_the_declared_rate():
    panel, _ = _drift_panel()
    measured = nt.run_band_book(panel, band=0.0, lookback=1, n_side=1,
                                rebalance_sessions=1, cost_bps=22.185)
    expected = 22.185 / 1e4 * 0.004975124378109452
    assert measured["cost_series"][0] == pytest.approx(expected, rel=1e-6)


def test_the_book_is_market_neutral_when_it_is_built():
    panel, _ = _drift_panel()
    measured = nt.run_band_book(panel, band=0.0, lookback=1, n_side=1,
                                rebalance_sessions=1, cost_bps=0.0)
    first = measured["rebalances_detail"][0]
    assert first["net_exposure_after"] == pytest.approx(0.0, abs=1e-12)
    assert first["gross_exposure_after"] == pytest.approx(1.0, abs=1e-12)


def test_a_band_lets_the_books_net_exposure_drift():
    """The honest diagnostic: holding a name inside the band lets the book leave neutrality."""
    panel, _ = _drift_panel()
    measured = nt.run_band_book(panel, band=0.01, lookback=1, n_side=1,
                                rebalance_sessions=1, cost_bps=0.0)
    assert measured["max_abs_net_exposure"] > 0.0


# --------------------------------------------------------------------------- 4. None is not zero

def test_an_empty_book_is_not_a_pnl_of_zero():
    panel, _ = _drift_panel()
    measured = nt.run_band_book(panel, band=0.01, lookback=1, n_side=3,
                                rebalance_sessions=1, cost_bps=22.185)
    assert measured["book_formed"] is False
    for key in ("net_total_return", "gross_total_return", "cost_drag", "annualized_sharpe",
                "information_ratio", "information_ratio_vs_buyhold", "buyhold_total_return"):
        assert measured[key] is None, "%s must be NOT MEASURED, never 0" % key


# --------------------------------------------------------------------------- 5. both benchmarks

def test_both_benchmarks_are_measured_on_the_identical_axis():
    panel, _ = _fixture_panel(n_symbols=12, n_sessions=140)
    measured = nt.run_band_book(panel, band=nt.BAND_THRESHOLD, lookback=60, n_side=3,
                                rebalance_sessions=21, cost_bps=22.185)
    assert measured["primary_benchmark"] == "cash"
    assert measured["secondary_benchmark"] == xs.SECONDARY_BENCHMARK
    assert measured["cash_total_return"] == 0.0
    assert measured["buyhold_total_return"] is not None
    assert measured["information_ratio"] is not None
    assert measured["information_ratio_vs_buyhold"] is not None


def test_the_benchmarks_are_the_same_declaration_s2_made():
    assert nt.PRIMARY_BENCHMARK == "cash"
    assert nt.SECONDARY_BENCHMARK == xs.SECONDARY_BENCHMARK
    assert nt.BENCHMARK_DECLARED_AT == xs.BENCHMARK_DECLARED_AT
    assert _parse(nt.BENCHMARK_DECLARED_AT) <= _parse(nt.EVALUATED_AT)


# --------------------------------------------------------------------------- 6. the cost sweep

def test_the_cost_sweep_levels_are_declared():
    assert tuple(nt.COST_SWEEP_BPS) == (0.0, 5.0, 22.185)
    assert nt.COST_BPS == xs.COST_BPS


def test_the_cost_sweep_is_measured_at_every_level():
    panel, _ = _fixture_panel(n_symbols=12, n_sessions=140)
    sweep = nt.cost_sweep(panel, band=nt.BAND_THRESHOLD, lookback=60, n_side=3,
                          rebalance_sessions=21)
    assert set(sweep) == {0.0, 5.0, 22.185}
    for level, reading in sweep.items():
        assert reading["cost_bps_per_change"] == pytest.approx(level)
        assert reading["net_total_return"] is not None


def test_at_zero_cost_the_drag_is_zero_and_the_net_is_the_gross():
    panel, _ = _fixture_panel(n_symbols=12, n_sessions=140)
    sweep = nt.cost_sweep(panel, band=nt.BAND_THRESHOLD, lookback=60, n_side=3,
                          rebalance_sessions=21)
    zero = sweep[0.0]
    assert zero["cost_drag"] == pytest.approx(0.0)
    assert zero["net_total_return"] == pytest.approx(zero["gross_total_return"])


def test_a_higher_cost_level_cannot_raise_the_net():
    panel, _ = _fixture_panel(n_symbols=12, n_sessions=140)
    sweep = nt.cost_sweep(panel, band=nt.BAND_THRESHOLD, lookback=60, n_side=3,
                          rebalance_sessions=21)
    assert sweep[0.0]["net_total_return"] >= sweep[5.0]["net_total_return"]
    assert sweep[5.0]["net_total_return"] >= sweep[22.185]["net_total_return"]


# --------------------------------------------------------------------------- 7. the registry

def test_v2_adds_exactly_one_trial_to_the_registry():
    assert nt.v2_registry().n_trials() == xs.s2_registry().n_trials() + 1


def test_the_candidate_is_registered_with_a_stated_hypothesis():
    candidate = nt.v2_registry().get(nt.CANDIDATE_ID)
    assert candidate.hypothesis.strip()
    assert candidate.params["band_threshold"] == nt.BAND_THRESHOLD
    assert candidate.registered_at == nt.BAND_DECLARED_AT


# --------------------------------------------------------------------------- 8. the gate

def test_the_gate_is_the_runners_own_and_unchanged():
    evidence = nt.gate_evidence_for(
        {"window": "w", "net_total_return": 0.1, "buyhold_total_return": 1.0,
         "information_ratio": 0.2, "information_ratio_vs_buyhold": -0.5,
         "cash_total_return": 0.0},
        deflated_sharpe_phi_z=0.5, pbo=0.1)
    gate = nt.gate_for_evidence(evidence)
    assert tuple(gate["checks"]) == tuple(GATE_CONDITIONS)


def test_a_missing_input_fails_and_is_named():
    evidence = nt.gate_evidence_for(
        {"window": "w", "net_total_return": 0.1, "buyhold_total_return": 1.0,
         "information_ratio": 0.2, "information_ratio_vs_buyhold": -0.5,
         "cash_total_return": 0.0},
        deflated_sharpe_phi_z=0.5, pbo=None)
    gate = nt.gate_for_evidence(evidence)
    assert gate["checks"]["pbo_below_0.5"] is False
    assert "pbo_below_0.5" in gate["not_measured"]
    assert gate["gate_passed"] is False


def test_the_gate_reads_the_declared_primary_benchmark_in_its_slot():
    evidence = nt.gate_evidence_for(
        {"window": "w", "net_total_return": 0.1, "buyhold_total_return": 1.0,
         "information_ratio": 0.2, "information_ratio_vs_buyhold": -0.5,
         "cash_total_return": 0.0},
        deflated_sharpe_phi_z=0.5, pbo=0.1)
    assert evidence["information_ratio"] == 0.2
    assert evidence["information_ratio_vs_buyhold"] == -0.5


# --------------------------------------------------------------------------- 9. the detector

def test_the_region_is_declared_before_the_evaluation():
    region = nt.declared_region()
    assert _parse(region.declared_at) <= _parse(nt.EVALUATED_AT)
    assert "band_pct_of_position" in region.centre
    assert region.digest()


def test_the_candidate_cites_the_retired_failure_it_derives_from():
    declaration = nt.candidate_declaration()
    assert declaration.candidate_id == nt.CANDIDATE_ID
    assert nt.CITATIONS, "a derivation must cite a real failure id"
    assert declaration.addresses == nt.CITATIONS
    assert declaration.declared_change.strip()


def test_a_repeat_of_the_candidates_own_ground_is_refused():
    """A repeat of the RETIRED ground this candidate occupies is refused; the derivation is not.

    The cause class is read from the retirement the detector HOLDS -- S2's own record, as that
    record reports itself -- and not from the module's frozen ``CAUSE_CLASS``. The class a record
    derives is a property of THAT RECORD, so deriving it here is what keeps this test about the
    DETECTOR's refusal rule rather than about today's value of one constant.
    """
    detector, _ = nt.build_detector()
    from mql5bots.loop import repeat_detector as rd
    retired = [f for f in detector.failures() if f.candidate_id == nt.S2_CANDIDATE_ID]
    assert retired, "the detector must hold S2's own retirement"
    classes = retired[0].cause_classes
    assert classes, "a retired failure must carry at least one derived cause class"
    for cause_class in classes:
        repeat = rd.CandidateDeclaration(
            candidate_id="control_repeat_of_the_band", hypothesis=nt.HYPOTHESIS,
            cause_class=cause_class, parameter_region=nt.declared_region(),
            addresses=(), declared_change="")
        verdict = detector.check_candidate(repeat, evaluated_at=nt.EVALUATED_AT)
        assert verdict.admitted is False, cause_class
        assert verdict.kind == "repeat_refused", cause_class
    # and the same region WITH the citation and the declared change is the candidate, not a repeat
    derivation = detector.check_candidate(nt.candidate_declaration(), evaluated_at=nt.EVALUATED_AT)
    assert derivation.admitted is True
    assert derivation.kind == "admission"


# --------------------------------------------------------------------------- 10. the record

def test_the_record_path_is_mandatory():
    assert nt.RECORD_PATH.replace(os.sep, "/") == "out/wave_sharpe/V2.json"


def test_s2_baseline_is_fetched_from_the_record_not_retyped():
    baseline = nt.s2_baseline()
    with open(os.path.join(ROOT, "out", "wave_shape", "S2.json"), encoding="utf-8") as handle:
        record = json.load(handle)
    assert baseline["gross_total_return"] == record["candidate"]["gross_total_return"]
    assert baseline["cost_drag"] == record["candidate"]["cost_drag"]
    assert baseline["net_total_return"] == record["candidate"]["net_total_return"]
    assert baseline["annualized_sharpe"] == record["candidate"]["annualized_sharpe"]
    assert baseline["deflated_sharpe_bar"] == record["candidate"]["deflated_sharpe_bar"]


def test_the_record_carries_the_before_and_after_cost_decomposition():
    panel, _ = _fixture_panel(n_symbols=24, n_sessions=420)
    record = nt.run_v2(prices=panel, evaluated_at=nt.EVALUATED_AT)
    decomposition = record["cost_decomposition"]
    assert "before_s2" in decomposition
    assert "control_no_band" in decomposition
    assert "after_the_band" in decomposition
    for key in ("gross_total_return", "cost_drag", "net_total_return", "annualized_sharpe"):
        assert key in decomposition["before_s2"]
        assert key in decomposition["after_the_band"]
        assert key in decomposition["control_no_band"]


def test_the_record_reports_return_ir_and_the_gap_together():
    panel, _ = _fixture_panel(n_symbols=24, n_sessions=420)
    record = nt.run_v2(prices=panel, evaluated_at=nt.EVALUATED_AT)
    candidate = record["candidate"]
    for key in ("net_total_return", "information_ratio", "information_ratio_vs_buyhold",
                "buyhold_total_return", "gap_to_buyhold", "gap_to_cash"):
        assert key in candidate, key
    assert candidate["gap_to_buyhold"] == pytest.approx(
        candidate["net_total_return"] - candidate["buyhold_total_return"])


def test_the_record_carries_the_sharpe_against_the_bar():
    panel, _ = _fixture_panel(n_symbols=24, n_sessions=420)
    record = nt.run_v2(prices=panel, evaluated_at=nt.EVALUATED_AT)
    assert record["candidate"]["annualized_sharpe"] is not None
    with open(os.path.join(ROOT, "out", "wave_shape", "S2.json"), encoding="utf-8") as handle:
        s2 = json.load(handle)
    assert record["sharpe_against_the_bar"]["the_bar_the_brief_states"] == \
        s2["candidate"]["deflated_sharpe_bar"]
    assert record["sharpe_against_the_bar"]["raw_sharpe"] == record["candidate"]["annualized_sharpe"]
    assert "close" in record["sharpe_against_the_bar"]["does_it_close_the_gap"].lower()


def test_the_record_carries_the_cost_sweep():
    panel, _ = _fixture_panel(n_symbols=24, n_sessions=420)
    record = nt.run_v2(prices=panel, evaluated_at=nt.EVALUATED_AT)
    sweep = record["cost_sweep"]
    assert sweep["levels"] == [0.0, 5.0, 22.185]
    assert set(sweep["candidate"]) == {"0.0", "5.0", "22.185"}
    assert set(sweep["control_no_band"]) == {"0.0", "5.0", "22.185"}
    assert set(sweep["before_s2"]) == {"0.0", "5.0", "22.185"}


def test_the_record_carries_both_gates_and_nothing_is_promoted():
    panel, _ = _fixture_panel(n_symbols=24, n_sessions=420)
    record = nt.run_v2(prices=panel, evaluated_at=nt.EVALUATED_AT)
    assert record["gate_evidence"]["checks"]
    assert record["gate_evidence_secondary_benchmark"]["checks"]
    assert record["promoted"] == []
    assert record["withheld"]["bots_withheld"] is True
    assert record["withheld"]["count_withheld"] == 14
    assert record["no_performance_claim"]


def test_the_record_labels_every_claim():
    panel, _ = _fixture_panel(n_symbols=24, n_sessions=420)
    record = nt.run_v2(prices=panel, evaluated_at=nt.EVALUATED_AT)
    labels = record["evidence_labels"]
    assert set(labels) == {"FETCHED", "INFERRED", "UNVERIFIED"}


def test_the_module_makes_no_promise_of_a_positive_result():
    source = _module_source().lower()
    for word in ("ensure", "guarantee", "absolute alpha", "guaranteed"):
        assert word not in source, "%r is a promise the module must not make" % word


def test_the_module_is_hermetic():
    source = _module_source()
    for vector in ("import requests", "urllib", "socket", "httpx", "http.client", "urlopen"):
        assert vector not in source, "%r would make the measurement unreproducible" % vector


def test_write_record_writes_the_mandatory_path(tmp_path):
    panel, _ = _fixture_panel(n_symbols=24, n_sessions=420)
    record = nt.run_v2(prices=panel, evaluated_at=nt.EVALUATED_AT)
    target = str(tmp_path / "V2.json")
    written = nt.write_record(record, path=target)
    assert written == target
    with open(target, encoding="utf-8") as handle:
        assert json.load(handle)["unit"] == "V2"


# --------------------------------------------------------------------------- 11. on the real corpus

def test_the_band_runs_on_the_real_corpus_and_reports_both_readings():
    """The real 48-symbol panel: the candidate and the same engine's no-band control.

    The DIRECTION of the drag change on the real corpus is a MEASUREMENT, not a pinned
    expectation -- what is pinned here is that both readings are formed on one axis by one engine,
    on the same schedule, so the two are comparable at all.
    """
    panel = xs.load_universe()
    banded = nt.run_band_book(panel, band=nt.BAND_THRESHOLD)
    control = nt.run_full_rebalance_control(panel)
    assert banded["book_formed"] is True
    assert banded["n_observations"] > 9000
    assert banded["rebalances"] == control["rebalances"]
    assert banded["cost_drag"] is not None
    assert control["cost_drag"] is not None
    assert banded["annualized_sharpe"] is not None
    assert control["annualized_sharpe"] is not None


# --------------------------------------------------------------------------- 12. the before figure

def test_the_defect_is_demonstrated_on_a_panel_whose_ranking_never_changes():
    """A fixture with a constant ranking: the CONVENTION is pinned, not a frozen number.

    With a ranking that never changes the target book is identical at every rebalance, so the traded
    notional after the build is ZERO and the turnover total must equal the INITIAL build -- NOT one
    full gross-1.0 rebuild per rebalance, which is the read this demonstration exists to name.

    Each reading is pinned against the construct it belongs to, so the test survives any further
    correction of the number itself: the CORRECTED total (and the LIVE ENGINE's own total) equal the
    initial build, and the RECORDED total equals one rebuild per rebalance -- the defect's signature.
    """
    demonstration = nt.defect_demonstration()
    n_side = 1                                              # the fixture's book: one name a side
    initial_build = 2 * (1.0 / (2.0 * n_side))              # equal weights -> gross exposure 1.0
    assert demonstration["rebalances"] == 3
    assert demonstration["the_traded_notional_after_the_build_is"] == 0.0
    # THE CORRECTED READ: the traded notional, so the total is the initial build and nothing more.
    # The LIVE ENGINE's own total agrees with the hand reading of the same schedule.
    assert demonstration["turnover_total_with_the_previous_weights_held"] == pytest.approx(
        initial_build)
    assert demonstration["turnover_total_of_the_live_engine"] == pytest.approx(initial_build)
    assert demonstration["turnover_total_of_the_live_engine"] == pytest.approx(
        demonstration["turnover_total_with_the_previous_weights_held"]), \
        "the engine's own total must agree with the hand reading of the same schedule"
    # THE RECORDED (DEFECTIVE) READ: a full gross-1.0 rebuild at EVERY rebalance holding a book.
    assert demonstration["turnover_total_as_recorded"] == pytest.approx(
        demonstration["rebalances"] * initial_build), \
        "the recorded read is one rebuild per rebalance -- that is the defect"
    assert demonstration["turnover_total_as_recorded"] > \
        demonstration["turnover_total_of_the_live_engine"], \
        "the recorded read is the larger one; the engine no longer charges it"


def _s2_supersession():
    """The LABELLED supersession of S2's record, written by W2 beside it. READ, never written."""
    path = os.path.join(ROOT, "out", "wave_shape", "S2_SUPERSEDED.json")
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def test_the_recorded_turnover_is_reproduced_from_s2s_own_schedule_and_targets():
    """The reproduction check: S2's own schedule reproduces BOTH readings, each where it belongs.

    ``out/wave_shape/S2.json`` is IMMUTABLE, so it still carries the reading it was DELIVERED with --
    the DEFECTIVE turnover read and the figures computed on it. The CORRECTED reading is the one the
    LABELLED supersession beside it records; a correction belongs there, not inside the record.

    Both are reproduced from S2's OWN schedule and targets: the hand reading of the defective
    turnover read reproduces the record's own total, and the hand reading of the weight actually held
    at the rebalance reproduces the supersession's corrected figures. Coverage is widened here, not
    narrowed -- the delivered record's own cost drag, gross, net and Sharpe are pinned too.
    """
    panel = xs.load_universe()
    measured = nt.s2_corrected_reading(panel)
    baseline = nt.s2_baseline()                         # FETCHED from the delivered record
    readings = _s2_supersession()["both_readings"]      # FETCHED from the labelled supersession
    recorded = readings["recorded_defective"]
    corrected = readings["corrected"]
    # THE DELIVERED RECORD holds the reading it delivered, and the reconstruction of S2's own
    # defective turnover read reproduces its total
    assert baseline["turnover_total"] == pytest.approx(measured["turnover_total_as_recorded"])
    assert baseline["turnover_total"] == pytest.approx(recorded["turnover_total"])
    assert baseline["cost_drag"] == pytest.approx(recorded["cost_drag"])
    assert baseline["gross_total_return"] == pytest.approx(recorded["gross_total_return"])
    assert baseline["net_total_return"] == pytest.approx(recorded["net_total_return"])
    assert baseline["annualized_sharpe"] == pytest.approx(recorded["annualized_sharpe"])
    assert baseline["information_ratio"] == pytest.approx(recorded["information_ratio_vs_cash_primary"])
    # THE CORRECTED READING is the supersession's, and the hand reading of the weight actually held
    # at the rebalance reproduces it
    assert measured["turnover_total_with_the_previous_weights_held"] == pytest.approx(
        corrected["turnover_total"])
    assert measured["cost_drag_with_the_previous_weights_held"] == pytest.approx(
        corrected["cost_drag"])
    assert measured["gross_total_return"] == pytest.approx(corrected["gross_total_return"])
    assert measured["net_total_return_with_the_previous_weights_held"] == pytest.approx(
        corrected["net_total_return"])
    assert measured["annualized_sharpe_with_the_previous_weights_held"] == pytest.approx(
        corrected["annualized_sharpe"])
    assert measured["information_ratio_with_the_previous_weights_held"] == pytest.approx(
        corrected["information_ratio_vs_cash_primary"])


def test_the_traded_notional_is_below_the_recorded_turnover():
    """The defect's SIZE, as a RELATIONSHIP rather than a value the next correction invalidates.

    The comparison is between the reconstructed DEFECTIVE read and the corrected one: the delivered
    record still carries the defective number (it is immutable, and that is the evidence the defect
    existed), so pinning its VALUE would pin a figure a future correction of the engine supersedes.
    What is pinned is the direction, the factor, the drag it implies -- and that the ENGINE's own
    cost line is the corrected one, which is the statement that the fix landed in the engine and not
    only in this hand reading.
    """
    panel = xs.load_universe()
    measured = nt.s2_corrected_reading(panel)
    rate = nt.COST_BPS / 1e4
    traded = measured["turnover_total_with_the_previous_weights_held"]
    defective = measured["turnover_total_as_recorded"]
    assert traded < defective
    assert measured["turnover_overstatement_factor"] > 1.0
    assert measured["turnover_overstatement_factor"] == pytest.approx(defective / traded)
    # the defective read's implied drag is above the corrected drag, by that same factor
    assert rate * defective > measured["cost_drag_with_the_previous_weights_held"]
    assert rate * defective == pytest.approx(
        measured["turnover_overstatement_factor"]
        * measured["cost_drag_with_the_previous_weights_held"])
    # and the LIVE ENGINE charges the corrected drag -- the traded notional, not a rebuild per
    # rebalance -- while the RECORDED read is the larger one the superseded record carried
    assert measured["cost_drag_of_the_live_engine"] == pytest.approx(
        measured["cost_drag_with_the_previous_weights_held"])
    assert measured["cost_drag_as_recorded"] > measured["cost_drag_of_the_live_engine"]


def test_the_band_is_inert_in_s2s_own_no_drift_convention():
    """Reported, not hidden: without drift a band below one position skips nothing."""
    panel = xs.load_universe()
    measured = nt.s2_corrected_reading(panel)
    assert measured["the_band_is_inert_without_drift"] is True
    assert measured["turnover_total_with_the_band_applied_to_the_target_move"] == pytest.approx(
        measured["turnover_total_with_the_previous_weights_held"])


def test_the_record_carries_the_before_defect_and_the_corrected_reading():
    panel, _ = _fixture_panel(n_symbols=24, n_sessions=420)
    record = nt.run_v2(prices=panel, evaluated_at=nt.EVALUATED_AT)
    defect = record["the_before_figure_has_a_measured_defect"]
    assert defect["what_was_measured"]["mechanism"]
    assert defect["the_minimal_demonstration"]["turnover_total_as_recorded"] > 0.0
    corrected = record["cost_decomposition"]["before_s2_with_the_turnover_read_corrected"]
    assert corrected["cost_drag"] is not None
    assert "before_s2_with_the_turnover_read_corrected" in record["cost_decomposition"]["label"]


def test_the_answer_puts_the_before_figure_first():
    panel, _ = _fixture_panel(n_symbols=24, n_sessions=420)
    record = nt.run_v2(prices=panel, evaluated_at=nt.EVALUATED_AT)
    answer = record["verdict"]["the_answer_to_the_brief"]
    assert answer.startswith("THE BEFORE FIGURE FIRST")
    assert "THE COST DRAG" in answer
    assert "THE SHARPE" in answer
    assert "THE BENCHMARKS" in answer
    assert "THE COST SWEEP" in answer
    assert "gap to buy-and-hold" in answer


def test_the_record_separates_missing_the_bar_by_cost_from_missing_it_by_signal():
    """The zero-cost row: an edge cost eats is a different finding from an edge never there."""
    panel, _ = _fixture_panel(n_symbols=24, n_sessions=420)
    record = nt.run_v2(prices=panel, evaluated_at=nt.EVALUATED_AT)
    bar = record["sharpe_against_the_bar"]
    assert "raw_sharpe_at_zero_cost" in bar
    assert "does_it_close_the_gap_at_zero_cost" in bar
    zero = record["cost_sweep"]["candidate"]["0.0"]
    assert bar["raw_sharpe_at_zero_cost"] == zero["annualized_sharpe"]
    assert "THE SHARPEST READING OF THE GAP" in record["verdict"]["the_answer_to_the_brief"]
    assert "the_bar_binds_before_the_cost" in record["findings_for_the_wave"]


# ------------------------------------------------- 13. the delivered record is IMMUTABLE

# ``out/wave_shape/S2.json``'s DELIVERED bytes, as a sha256. FETCHED, not guessed: the record unit S2
# delivered is reproduced BYTE-FOR-BYTE from the VERBATIM embedding in the labelled supersession
# ``out/wave_shape/S2_SUPERSEDED.json`` (written by W2, which preserves the record it supersedes and
# states that it does not modify S2.json) using that writer's own convention -- json.dump with
# indent=1, sort_keys=True, default=str, plus a trailing newline. Re-serialising the embedding
# reproduces this digest exactly, and the supersession records the same hash's 12-character prefix
# independently (``a5135f226159``).
S2_DELIVERED_SHA256 = "a5135f2261593942eca90f8183fc2d2919a3e7683ef1d82e2fc5a6c4b38eb8c4"


def test_the_delivered_record_holds_its_delivered_bytes():
    """IMMUTABILITY, PINNED: ``out/wave_shape/S2.json`` must hold the bytes S2 delivered.

    This is not a frozen value that the next correction invalidates -- it is the record's IDENTITY,
    and it is what makes the evidence a reader checks survive. The CORRECTED reading of this book
    lives in the LABELLED supersession beside it (``out/wave_shape/S2_SUPERSEDED.json``), which is
    where a correction belongs: a delivered record is corrected by a labelled supersession, never by
    a rewrite.

    The pin moves only when a unit DELIVERS new bytes for this record, never when a test rewrites
    them. A suite run that changes them fails here and names the record.

    The supersession and the record are READ here and never written.
    """
    path = os.path.join(ROOT, "out", "wave_shape", "S2.json")
    with open(path, "rb") as handle:
        digest = hashlib.sha256(handle.read()).hexdigest()
    assert digest == S2_DELIVERED_SHA256, (
        "out/wave_shape/S2.json no longer holds its delivered bytes: sha256 %s != delivered %s. A "
        "delivered record is corrected by a LABELLED supersession beside it, never by a rewrite."
        % (digest, S2_DELIVERED_SHA256))


def test_the_supersession_beside_the_record_carries_the_corrected_reading():
    """The correction is LABELLED, and it is beside the record rather than inside it.

    The delivered record carries a FAILED reading (its own gate says so); the corrected engine's
    output is recorded under a status that names it a supersession, with both readings side by side
    and the mechanism that made the old one wrong. Without this, a reader who found only the
    delivered record would have no way to learn the reading had been corrected.
    """
    path = os.path.join(ROOT, "out", "wave_shape", "S2_SUPERSEDED.json")
    with open(path, encoding="utf-8") as handle:
        supersession = json.load(handle)
    assert supersession["status"] == "SUPERSEDED"
    assert supersession["record"].replace(os.sep, "/") == "out/wave_shape/S2.json"
    assert supersession["superseded_by_unit"]
    assert supersession["the_mechanism"].strip()
    readings = supersession["both_readings"]
    assert set(readings) >= {"recorded_defective", "corrected"}
    assert readings["corrected"]["label"].startswith("MEASURED")
    # and the delivered record's own bytes are the ones the supersession preserved verbatim
    verbatim = supersession["the_superseded_record_verbatim"]
    assert verbatim["candidate"]["turnover_total"] == nt.s2_baseline()["turnover_total"]
