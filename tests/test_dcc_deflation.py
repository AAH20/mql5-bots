"""THE GAP UNIT R3 CLOSES, MADE CHECKABLE (WAVE_REBASE unit R3).

Eight DCC phase signals were scored on three of the programme gate's four conditions. The fourth
-- ``deflated_sharpe_ge_0.97`` -- was never applied, because the records carry no trial-Sharpe
variance, no observation count and no moments. So the condition was ABSENT while the verdicts
rested on the information ratio, and "absent" is not "passed".

These tests do not assert that a signal passes. They assert the properties that make the new
reading trustworthy:

1. the family is the eight REGISTERED rules, not a convenient subset;
2. the derivation is the same measurement the delivered records were made from -- proved by
   reproducing the delivered table EXACTLY under the pairing that produced it;
3. the declared-basis reading is the statistic's documented units, and the two honest routes to it
   agree to 1e-12;
4. no signal clears the deflation condition, in either honest basis;
5. a verdict does not change: no signal gains a condition by having a fourth one computed;
6. a genuinely missing input is ``None`` with the missing input NAMED, never 0.0 -- and the
   statistic is not made computable by inventing a moment or a variance;
7. the tool declares its basis under U4's own scanner, so the units contract is enforced on this
   new call site too, and the signals are imported rather than redefined (this unit MEASURES).

Run: env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_dcc_deflation.py -ra
"""
from __future__ import annotations

import importlib.util
import json
import os
import re

import pytest

from tools import dcc_deflation as dd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL_PATH = os.path.join(ROOT, "tools", "dcc_deflation.py")

#: The eight registered DCC clusters. Pinned here as the FAMILY the gate is applied to; the count
#: is not a convenience, it is the registry's own membership.
EXPECTED_CLUSTERS = [
    "C1_demand_site",
    "C2_design_engineering",
    "C3_supply_procurement",
    "C4_build_commission",
    "C5_onboard_operate",
    "C6_capacity_maintain",
    "C7_incident_optimize",
    "C8_refresh_decommission",
]

EXPECTED_SIGNAL_COUNT = len(EXPECTED_CLUSTERS)

TRADING_DAYS = 252.0

#: The DCC repo is a SIBLING checkout. Without it neither the price corpus nor the signal
#: definitions exist, and every reading here would be a fabrication -- so the module skips rather
#: than inventing one.
_HAVE_DCC = os.path.isdir(dd.DCC_SRC) and os.path.isdir(dd.TEST_PRICE_DIR)
requires_dcc = pytest.mark.skipif(not _HAVE_DCC, reason="the DCC repo is not on disk")


@pytest.fixture(scope="module")
def record():
    """The R3 record, built ONCE. It is the module's own output, never a re-typed expectation."""
    return dd.build_record()


def _signals(record):
    """Every assertion below is over the whole family; an EMPTY family would certify everything."""
    signals = record["signals"]
    assert len(signals) == EXPECTED_SIGNAL_COUNT, (
        "the record carries %d signals, not the %d registered rules -- a loop over a partial family "
        "certifies nothing" % (len(signals), EXPECTED_SIGNAL_COUNT))
    return signals


def _by_cluster(record):
    return {s["cluster"]: s for s in _signals(record)}


def _condition(signal, name):
    for row in signal["gate_conditions"]:
        if row["condition"] == name:
            return row
    raise AssertionError("condition %r is not reported for %s" % (name, signal["cluster"]))


# ------------------------------------------------------------------ 1. the family is the registry

@requires_dcc
def test_the_family_is_the_eight_registered_rules(record):
    """A deflation over a subset of the search understates the breadth and is not the gate."""
    assert len(record["signals"]) == dd.EXPECTED_SIGNAL_COUNT == 8, len(record["signals"])
    assert [s["cluster"] for s in record["signals"]] == EXPECTED_CLUSTERS


@requires_dcc
def test_the_signal_definitions_are_the_dcc_repos_own(record):
    """The signals are imported from the DCC repo, so this unit measures rather than re-specifies."""
    for signal in _signals(record):
        assert signal["signal_module"] == "dccsignals.clusters.%s" % signal["cluster"].lower()


def test_the_tool_does_not_define_a_signal_of_its_own():
    """MEASURES, does not improve: a redefined signal would be a re-spec wearing a metric's name."""
    with open(TOOL_PATH, encoding="utf-8") as handle:
        source = handle.read()
    assert "def signal(" not in source
    assert "dccsignals.clusters.%s" in source


# ------------------------------------- 2. the derivation IS the measurement the records were made from

@requires_dcc
def test_the_delivered_undeclared_table_is_reproduced_from_the_derived_inputs(record):
    """The validation of the whole unit: same inputs in, same delivered number out.

    ``docs/WAVE_DCC_ENHANCED_RESULTS.md`` reports Phi(z) of 1.000 for C3 and C5, 0.973 for C7 and
    0.370 for C8, computed from an ANNUALISED Sharpe and an annualised trial variance against the
    OBSERVATION count. The DCC repo's OWN adapter is what produced that table, so it is the adapter
    that must reproduce it -- from this tool's own series and trial set. Reproducing those values
    proves the derived inputs are the ones the delivered table was made from; otherwise the
    correction below would be a correction of some other measurement.
    """
    by_cluster = _by_cluster(record)
    delivered = {
        "C3_supply_procurement": 0.99999999955,
        "C5_onboard_operate": 1.0,
        "C7_incident_optimize": 0.9732168348,
        "C8_refresh_decommission": 0.3698573338,
    }
    for cluster, phi in delivered.items():
        got = by_cluster[cluster]["deflation_confirmed_by_the_dcc_adapter"]["phi_z"]
        assert got == pytest.approx(phi, abs=1e-6), (
            "%s: the derivation does not reproduce the delivered Phi(z) %r (got %r); the inputs are "
            "not the ones the record was made from" % (cluster, phi, got))


@requires_dcc
def test_the_pairing_reproduction_tracks_the_dcc_adapter(record):
    """Two reproductions of the SAME record agree -- and their small gap is a stated cause.

    This tool's reproduction of the recorded pairing uses the POPULATION standard deviation for
    the standardised moments (``m3 / m2**1.5``), while the DCC adapter standardises by the SAMPLE
    standard deviation and still divides by ``n``. At n = 1505 that moves Phi by ~2.5e-5. The gap
    is therefore bounded and explained, not tolerated blindly: a larger gap would mean the two
    paths are no longer measuring the same series.
    """
    for signal in _signals(record):
        adapter = signal["deflation_confirmed_by_the_dcc_adapter"]["phi_z"]
        pairing = signal["deflation_as_recorded_pairing"]["phi_z"]
        assert adapter is not None and pairing is not None, signal["cluster"]
        assert pairing == pytest.approx(adapter, abs=1e-3), (signal["cluster"], pairing, adapter)
        convention = signal["deflation_as_recorded_pairing"]["moment_convention_note"]
        assert "sample" in convention.lower() and "population" in convention.lower()


@requires_dcc
def test_the_five_bps_basis_reproduces_the_delivered_net_and_information_ratio(record):
    """A second, independent check of the inputs: the DELIVERED table's net and IR, digit for digit."""
    delivered = {
        "C1_demand_site": (-0.11498702396249, -0.472982),
        "C2_design_engineering": (0.0047, -1.033542),
        "C3_supply_procurement": (0.9847, -0.925281),
        "C4_build_commission": (-0.0081, -0.918250),
        "C5_onboard_operate": (0.6973, -0.595758),
        "C6_capacity_maintain": (0.1236, -0.561726),
        "C7_incident_optimize": (0.3274, -0.495501),
        "C8_refresh_decommission": (0.3446, -1.049069),
    }
    by_cluster = _by_cluster(record)
    for cluster, (net, ir) in delivered.items():
        flat = by_cluster[cluster]["sensitivity_flat_cost"]
        assert flat["net_total_return"] == pytest.approx(net, abs=5e-4), (cluster, flat["net_total_return"])
        assert flat["information_ratio"] == pytest.approx(ir, abs=1e-5), (cluster, flat["information_ratio"])


# ------------------------------------------------------ 3. the declared basis IS the same statistic

@requires_dcc
def test_the_observation_count_is_the_series_length_and_not_a_year_count(record):
    """U4's rule, on this call site: ``T`` is the number of return OBSERVATIONS."""
    series = dd.cluster_return_series(dd.PROGRAMME_MEASURED_COST_BPS)
    for signal in _signals(record):
        deflation = signal["deflation_declared_basis"]
        assert signal["n_observations"] > 250, signal["n_observations"]
        assert signal["n_observations"] == deflation["sample_length"]
        assert deflation["sample_length"] == float(len(series[signal["cluster"]]))


@requires_dcc
def test_the_two_honest_bases_agree_to_one_part_in_a_trillion(record):
    """The invariant: per-period, and annualised-with-a-period-factor, are ONE number."""
    for signal in _signals(record):
        declared = signal["deflation_declared_basis"]
        annualised = signal["deflation_declared_annualised"]
        assert declared["phi_z"] == pytest.approx(annualised["phi_z"], rel=1e-12, abs=1e-12), (
            signal["cluster"], declared["phi_z"], annualised["phi_z"])
        assert (declared["sample_length"] == annualised["sample_length"]
                == signal["n_observations"])


@requires_dcc
def test_the_trial_variance_is_in_the_same_basis_as_the_sharpe_it_deflates(record):
    """An annualised Sharpe deflated by a per-period variance is a third number, not a reading."""
    for signal in _signals(record):
        deflation = signal["deflation_declared_basis"]
        per_period = signal["per_period_sharpe"]
        variance = deflation["trial_sharpe_variance"]
        # A per-period Sharpe over 3 observations is single digits; the annualised one is ~16x it.
        assert abs(per_period) < 1.0, per_period
        assert signal["annualised_sharpe"] == pytest.approx(per_period * TRADING_DAYS ** 0.5, rel=1e-9)
        assert variance == pytest.approx(
            signal["trial_sharpe_variance_annualised"] / TRADING_DAYS, rel=1e-9)


# ------------------------------------------------------------- 4. the deflation condition itself

@requires_dcc
def test_no_signal_clears_the_deflation_condition_in_either_honest_basis(record):
    """The finding. If this ever passes, the reading is a clearance and must be reported as one."""
    for signal in _signals(record):
        for basis in ("deflation_declared_basis", "deflation_declared_annualised"):
            phi = signal[basis]["phi_z"]
            assert phi is not None, (signal["cluster"], basis)
            assert phi < dd.DEFLATED_SHARPE_THRESHOLD, (
                "%s clears the deflation condition in %s at %r" % (signal["cluster"], basis, phi))


@requires_dcc
def test_every_signal_that_APPEARED_to_clear_deflation_is_lowered_by_the_declared_basis(record):
    """The correction's direction, named per signal rather than generalised.

    Three readings in the delivered table sat at or above the 0.97 threshold. Under the
    statistic's own units none of them does.
    """
    appeared = [s for s in record["signals"]
                if s["deflation_as_recorded_pairing"]["phi_z"] >= dd.DEFLATED_SHARPE_THRESHOLD]
    assert len(appeared) == 3, [s["cluster"] for s in appeared]
    for signal in appeared:
        assert signal["deflation_declared_basis"]["phi_z"] < \
            signal["deflation_as_recorded_pairing"]["phi_z"], signal["cluster"]


@requires_dcc
def test_the_raw_sharpe_is_below_its_own_bar(record):
    """A bar above every candidate's raw Sharpe is the reason the condition cannot be cleared."""
    for signal in _signals(record):
        deflation = signal["deflation_declared_basis"]
        assert deflation["bar_per_period"] is not None, signal["cluster"]
        assert signal["per_period_sharpe"] < deflation["bar_per_period"], (
            signal["cluster"], signal["per_period_sharpe"], deflation["bar_per_period"])


@requires_dcc
def test_n_trials_is_the_registered_family_size(record):
    """The breadth is DECLARED, not chosen to suit a reading: eight rules were registered."""
    for signal in _signals(record):
        assert signal["deflation_declared_basis"]["n_trials"] == float(len(EXPECTED_CLUSTERS))


# ------------------------------------------------------------------ 5. all four conditions, and no flip

@requires_dcc
def test_every_signal_reports_all_four_gate_conditions(record):
    from tools.eval_runner import GATE_CONDITIONS

    assert len(GATE_CONDITIONS) == 4
    for signal in _signals(record):
        reported = [row["condition"] for row in signal["gate_conditions"]]
        assert reported == list(GATE_CONDITIONS), (signal["cluster"], reported)


@requires_dcc
def test_the_deflation_condition_is_MEASURED_and_not_not_measured(record):
    """The gap this unit exists to close: the fourth condition now carries a number."""
    for signal in _signals(record):
        row = _condition(signal, "deflated_sharpe_ge_0.97")
        assert row["status"] in ("MEASURED", "NOT MEASURED")
        assert "missing_input" in row
        if row["status"] == "MEASURED":
            assert isinstance(row["value"], float)
            assert row["missing_input"] is None
            assert row["passed"] is (row["value"] >= dd.DEFLATED_SHARPE_THRESHOLD)


@requires_dcc
def test_no_verdict_changes_from_three_conditions_to_four(record):
    """Adding the missing condition cannot upgrade a verdict: the counts may only stay or fall."""
    for signal in _signals(record):
        three = signal["verdict_three_conditions"]
        four = signal["verdict_four_conditions"]
        assert three["conditions_evaluated"] == 3
        assert four["conditions_evaluated"] == 4
        assert four["conditions_passed"] <= three["conditions_passed"], signal["cluster"]
        assert four["gate_passed"] is False, signal["cluster"]
        assert signal["verdict_changed"] is False, signal["cluster"]


@requires_dcc
def test_the_record_states_that_no_verdict_changes(record):
    summary = record["the_answer_to_the_brief"]
    assert summary["verdicts_changed"] == 0
    assert summary["signals_clearing_the_deflation_condition"] == 0
    assert summary["signals_with_four_conditions_evaluated"] == 8


# ------------------------------------------------------------ 6. an absent input is None, not zero

def test_a_series_that_cannot_support_moments_returns_None_never_zero():
    """A flat series has no Sharpe and no kurtosis; 0.0 would assert a measurement.

    ``0.5`` is chosen because it is exactly representable: a flat series of it has a variance that
    is EXACTLY zero, so this measures the absent-dispersion guard rather than float dust.
    """
    for series in ([], [0.01], [0.5] * 50):
        sharpe, n, skew, kurt = dd.moments(series)
        assert sharpe is None and skew is None and kurt is None, (series[:3], sharpe, skew, kurt)


def test_a_single_trial_has_no_variance_and_is_not_given_one():
    """``V[{SR_n}]`` over one trial is undefined; a substituted 0.0 disables the deflation term."""
    assert dd.trial_sharpe_variance({"only": 0.1}) is None
    assert dd.trial_sharpe_variance({}) is None


@requires_dcc
def test_a_missing_input_is_recorded_as_NOT_MEASURED_with_the_input_named(record):
    """Where an input does not exist, the record names it. It does not fill it with a number."""
    missing = record["not_measured"]
    assert missing, "a record with no NOT MEASURED entry must be shown to have no gap"
    for entry in missing:
        assert entry["missing_input"], entry
        assert entry["value"] is None, entry
        assert entry["status"] == "NOT MEASURED", entry


@requires_dcc
def test_the_own_basket_cost_sensitivity_is_absent_where_the_record_does_not_store_it(record):
    """C7's cost exists only as a rounded prose figure and C8's does not exist at all."""
    by_cluster = _by_cluster(record)
    for cluster in ("C7_incident_optimize", "C8_refresh_decommission"):
        entry = by_cluster[cluster]["sensitivity_own_measured_cost"]
        assert entry["status"] == "NOT MEASURED", (cluster, entry)
        assert entry["phi_z"] is None
        assert not isinstance(entry["phi_z"], (int, float))
        assert entry["missing_input"], entry
    for cluster in ("C1_demand_site", "C2_design_engineering", "C3_supply_procurement",
                    "C4_build_commission", "C5_onboard_operate", "C6_capacity_maintain"):
        entry = by_cluster[cluster]["sensitivity_own_measured_cost"]
        assert entry["status"] == "MEASURED", (cluster, entry)
        assert entry["cost_bps"] > 5.0, entry
        assert isinstance(entry["phi_z"], float), entry


@requires_dcc
def test_pbo_is_reported_as_a_family_statistic_not_a_per_signal_one(record):
    """CSCV is defined over the trial matrix; attributing it per series would be a category error."""
    pbo = record["pbo"]
    assert pbo["scope"] == "family"
    assert 0.0 <= pbo["value"] <= 1.0
    assert pbo["value"] > 0.5
    for signal in _signals(record):
        row = _condition(signal, "pbo_below_0.5")
        assert row["value"] == pbo["value"]
        assert row["passed"] is False


# ---------------------------------------------------------------- 7. this call site obeys U4's rule

def _u4_scanner():
    path = os.path.join(ROOT, "tests", "test_deflator_call_sites.py")
    spec = importlib.util.spec_from_file_location("_u4_scan", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_this_tool_declares_its_basis_under_U4s_own_scanner():
    """The units contract, enforced by the wave's existing scanner rather than by a promise.

    The scan reports EXACTLY ONE site, and it is not a hole in this tool: it is the call to the DCC
    repo's own ``deflated_sharpe_for``, whose signature takes no basis at all because it computes
    one internally -- an ANNUALISED Sharpe with ``T`` equal to the observation count. That is the
    DCC adapter's own basis defect, and U4's scanner finds it from outside the DCC repo.

    The call is kept because reproducing the delivered table requires the implementation that
    produced it. The exemption is therefore an ASSERTED SET of exactly one site, discovered from
    the source rather than frozen as a line number: a new undeclared call in this file changes the
    set and fails, and removing the adapter call empties the set and fails too, so the record of
    the defect cannot rot silently.
    """
    scanner = _u4_scanner()
    with open(TOOL_PATH, encoding="utf-8") as handle:
        source = handle.read()
    offenders = scanner.scan_source(source, "tools/dcc_deflation.py")
    reported = {(row[2], row[1]) for row in offenders}
    assert reported == {("undeclared_basis", _adapter_call_line(source))}, scanner._format(offenders)


def _adapter_call_line(source):
    """The line of this tool's ONE call to the DCC adapter, found in the AST rather than typed."""
    import ast

    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call):
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
            if name == "deflated_sharpe_for":
                return node.lineno
    raise AssertionError("the DCC adapter is no longer called from this tool; the recorded "
                         "exemption is stale and must be removed with the call")


def test_every_deflator_call_in_this_file_declares_a_basis():
    """The sites that DO take a basis all declare one -- the contract, not just its exceptions."""
    scanner = _u4_scanner()
    with open(TOOL_PATH, encoding="utf-8") as handle:
        source = handle.read()
    undeclared = [row for row in scanner.scan_source(source, "tools/dcc_deflation.py")
                  if not (row[2] == "undeclared_basis" and "deflated_sharpe_for" in row[3])]
    assert undeclared == [], scanner._format(undeclared)


def test_the_scanner_would_catch_an_undeclared_call_in_this_file():
    """The mirror case: the assertion above is not vacuous because the file has no such calls."""
    scanner = _u4_scanner()
    planted = ("def f(d, s):\n"
               "    return d.deflated_sharpe_probability(s, n_trials=8, trial_sharpe_variance=1e-4,\n"
               "                                         sample_length=1505.0, skew=0.1, kurtosis=4.0)\n")
    assert [row[2] for row in scanner.scan_source(planted, "planted.py")] == ["undeclared_basis"]


@requires_dcc
def test_the_records_split_of_the_eight_is_computed_not_typed(record):
    """The prose says 'six fail all four; C3 and C5 pass one' -- checked against the numbers."""
    counts = {s["cluster"]: s["verdict_four_conditions"]["conditions_passed"]
              for s in _signals(record)}
    assert sum(1 for v in counts.values() if v == 0) == 6, counts
    assert sorted(c for c, v in counts.items() if v > 0) == ["C3_supply_procurement",
                                                             "C5_onboard_operate"], counts


@requires_dcc
def test_nothing_clears_the_deflation_condition_at_the_flat_cost_basis_either(record):
    """The finding cannot be an artefact of the cost convention: the friendlier basis fails too."""
    for signal in _signals(record):
        phi = signal["sensitivity_flat_cost"]["phi_z_declared_basis"]
        assert phi is not None, signal["cluster"]
        assert phi < dd.DEFLATED_SHARPE_THRESHOLD, (signal["cluster"], phi)


@requires_dcc
def test_the_recorded_direction_matches_the_computed_movement(record):
    """The direction stated in the record is derived from the two readings, not asserted."""
    direction = record["the_answer_to_the_brief"]["direction_of_the_correction"]
    raised, lowered = set(direction["raised"]), set(direction["lowered"])
    assert raised | lowered == set(EXPECTED_CLUSTERS)
    assert not raised & lowered
    for signal in _signals(record):
        recorded = signal["deflation_as_recorded_pairing"]["phi_z"]
        declared = signal["deflation_declared_basis"]["phi_z"]
        if signal["cluster"] in raised:
            assert declared > recorded, (signal["cluster"], recorded, declared)
        else:
            assert declared < recorded, (signal["cluster"], recorded, declared)


@requires_dcc
def test_the_net_sign_movement_is_computed_from_both_bases(record):
    """The record's sign-flip claim is derived from the two net figures, not typed."""
    block = record["the_answer_to_the_brief"]["the_cost_basis_decides_the_net_sign_for_some_of_them"]
    flips = set(block["sign_flips"])
    computed = set()
    for signal in _signals(record):
        flat = signal["sensitivity_flat_cost"]["net_total_return"]
        measured = _condition(signal, "positive_net_at_measured_cost")["value"]
        assert flat is not None and measured is not None, signal["cluster"]
        if (flat > 0.0) != (measured > 0.0):
            computed.add(signal["cluster"])
    assert flips == computed, (flips, computed)
    assert "%d signals" % len(computed) in block["statement"]


def test_the_record_promises_no_result(record):
    """This unit measures. No superlative and no promise of a positive outcome appears."""
    text = json.dumps(record).lower()
    for word in ("ultimate", "ensure", "guarantee", "guarantees", "absolute alpha"):
        assert not re.search(r"\b%s\b" % re.escape(word), text), \
            "the record must not promise a result (%r)" % (word,)


def test_the_tool_bootstraps_its_own_paths():
    """``python tools/dcc_deflation.py`` must work with PYTHONPATH unset (the tools/ guard)."""
    with open(TOOL_PATH, encoding="utf-8") as handle:
        source = handle.read()
    assert "sys.path.insert" in source
    assert "DCC_SRC" in source


def test_the_record_is_written_only_through_an_explicit_path():
    """A record is EVIDENCE: the writer has no default path, so a caller cannot hit one by accident."""
    import inspect

    signature = inspect.signature(dd.write_json_record)
    assert "path" in signature.parameters
    assert signature.parameters["path"].default is inspect.Parameter.empty
