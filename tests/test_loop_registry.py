"""Tests for the WAVE_LOOP candidate registry and the evaluation runner.

WRITTEN FIRST (TDD iron law). The two modules under test -- ``mql5bots.loop.registry`` and
``tools.eval_runner`` -- are created to make these fail with ASSERTIONS, never an import error:
a registry that silently accepted a candidate with no hypothesis, or a runner that promoted on a
raw return, would pass an import check and fail the programme.

WHAT IS PINNED HERE
-------------------
* A candidate carries an id, a hypothesis STATED IN WORDS, its parameters, its registration
  timestamp and its status. A candidate with no stated hypothesis is REFUSED -- a candidate
  without a hypothesis is a parameter search wearing a name.
* The registry is the single source of truth for what has been tried: it is DECLARED and
  VERSIONED, and its trial count is DERIVED (``n_trials``), never hand-entered.
* The seed is taken from the RECORDS this programme actually produced (``out/wave_alpha/A1.json``
  and ``out/wave_alpha/A2.json``), not invented.
* The runner EVALUATES under the gate -- positive net at the MEASURED cost, positive information
  ratio against buy-and-hold on the IDENTICAL window, deflated Sharpe, PBO. It NEVER promotes on a
  raw return, and ``None`` is NOT MEASURED, never 0.
* Every result cites the record or command behind it.
"""
from __future__ import annotations

import datetime as dt
import json
import os

import pytest

from mql5bots.loop.registry import (
    REPO_ROOT,
    SCHEMA_VERSION,
    STATUSES,
    Candidate,
    CandidateError,
    DuplicateCandidate,
    MissingHypothesis,
    Registry,
    UnknownCandidate,
    default_registry,
    seed_from_records,
)
from tools.eval_runner import (
    DEFLATED_SHARPE_THRESHOLD,
    GATE_CONDITIONS,
    GATE_DEFINITION,
    PBO_THRESHOLD,
    evaluate_candidate,
    evaluate_registry,
    gate_checks,
    main,
    write_results,
)

A1_JSON = os.path.join(REPO_ROOT, "out", "wave_alpha", "A1.json")
A2_JSON = os.path.join(REPO_ROOT, "out", "wave_alpha", "A2.json")

# The seven candidates the programme has ACTUALLY evaluated: A1's yield-curve regime and A2's six
# FX bots. Pinned as ids so a seed that drops one is a deliberate, reviewable change.
SEEDED_IDS = frozenset(
    {
        "yield_curve_regime",
        "Apex_ExecutionAC",
        "Apex_FadeExtreme",
        "Apex_GoldTrend",
        "Apex_QuoteLadder",
        "Apex_SessionBreak",
        "Apex_VolExpansion",
    }
)


# --------------------------------------------------------------------------- helpers


def _candidate(cid="c1", **kw):
    kw.setdefault("hypothesis", "the spread mean-reverts after a session gap")
    kw.setdefault("registered_at", "2026-01-01T00:00:00+00:00")
    return Candidate(id=cid, **kw)


def _evidence(**kw):
    """A gate evidence dict whose four conditions ALL pass, unless overridden."""
    ev = {
        "record": "out/wave_alpha/A1.json",
        "command": "python out/wave_alpha/measure_a1.py",
        "window": "2005-01-01..2026-10-16",
        "measured_cost_bps": 22.185,
        "net_total_return": 1.0,
        "buyhold_total_return": 0.5,
        "information_ratio": 0.30,
        "deflated_sharpe_phi_z": 0.99,
        "pbo": 0.10,
    }
    ev.update(kw)
    return ev


def _load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


# ===================================================================== the candidate spec


def test_candidate_requires_a_stated_hypothesis_empty():
    with pytest.raises(MissingHypothesis):
        Candidate(id="c1", hypothesis="", registered_at="2026-01-01T00:00:00+00:00")


def test_candidate_requires_a_stated_hypothesis_whitespace():
    with pytest.raises(MissingHypothesis):
        Candidate(id="c1", hypothesis="   \n\t ", registered_at="2026-01-01T00:00:00+00:00")


def test_candidate_requires_a_stated_hypothesis_none():
    with pytest.raises(MissingHypothesis):
        Candidate(id="c1", hypothesis=None, registered_at="2026-01-01T00:00:00+00:00")


def test_missing_hypothesis_is_a_candidate_error():
    # The refusal is part of the registry's own error family, not a bare ValueError.
    assert issubclass(MissingHypothesis, CandidateError)


def test_candidate_requires_a_registration_timestamp():
    with pytest.raises(CandidateError):
        Candidate(id="c1", hypothesis="a real claim", registered_at="")


def test_candidate_requires_an_id():
    with pytest.raises(CandidateError):
        Candidate(id="", hypothesis="a real claim", registered_at="2026-01-01T00:00:00+00:00")


def test_candidate_version_defaults_to_one():
    assert _candidate().version == 1


@pytest.mark.parametrize("status", ["live", "retired", "promoted"])
def test_declared_statuses_are_accepted(status):
    assert _candidate(status=status).status == status
    assert status in STATUSES


def test_an_undeclared_status_is_refused():
    with pytest.raises(CandidateError):
        _candidate(status="probation")


def test_the_status_enum_is_exactly_the_three_declared_states():
    assert set(STATUSES) == {"live", "retired", "promoted"}


# ===================================================================== the registry


def test_register_refuses_a_candidate_with_no_hypothesis():
    # A registry that accepted this would be a parameter search wearing a name.
    reg = Registry()
    with pytest.raises(MissingHypothesis):
        reg.register(Candidate(id="c1", hypothesis="", registered_at="2026-01-01T00:00:00+00:00"))
    assert len(reg) == 0


def test_register_returns_the_candidate_and_get_finds_it():
    reg = Registry()
    c = _candidate("alpha")
    assert reg.register(c) is c
    assert reg.get("alpha") is c


def test_duplicate_id_is_refused():
    reg = Registry()
    reg.register(_candidate("dup"))
    with pytest.raises(DuplicateCandidate):
        reg.register(_candidate("dup", hypothesis="a different claim entirely"))


def test_unknown_id_raises():
    with pytest.raises(UnknownCandidate):
        Registry().get("nope")


def test_all_is_deterministic_and_sorted_by_id():
    reg = Registry([_candidate("b"), _candidate("a"), _candidate("c")])
    assert [c.id for c in reg.all()] == ["a", "b", "c"]


def test_live_returns_only_live_candidates():
    reg = Registry([
        _candidate("a", status="live"),
        _candidate("b", status="retired"),
        _candidate("c", status="promoted"),
    ])
    assert [c.id for c in reg.live()] == ["a"]


def test_contains_and_len():
    reg = Registry([_candidate("a")])
    assert "a" in reg
    assert "b" not in reg
    assert len(reg) == 1


def test_n_trials_is_derived_from_the_registry_not_hand_entered():
    reg = Registry()
    assert reg.n_trials() == 0
    reg.register(_candidate("a"))
    reg.register(_candidate("b"))
    assert reg.n_trials() == len(reg) == 2


def test_the_registry_is_versioned():
    assert isinstance(SCHEMA_VERSION, str) and SCHEMA_VERSION
    assert Registry().version == SCHEMA_VERSION


# ===================================================================== the seed (from records)


def test_seed_registers_exactly_the_candidates_the_programme_evaluated():
    reg = seed_from_records()
    assert {c.id for c in reg.all()} == SEEDED_IDS
    assert reg.n_trials() == 7


def test_every_seeded_candidate_has_a_stated_hypothesis():
    for c in seed_from_records().all():
        assert isinstance(c.hypothesis, str)
        assert c.hypothesis.strip(), c.id


def test_every_seeded_candidate_cites_a_record():
    for c in seed_from_records().all():
        assert c.source, c.id
        assert "wave_alpha" in c.source, c.id


def test_seeded_candidates_are_retired_with_a_reason():
    # The records show failure; the programme's rule maps a failed candidate to `retired`.
    reg = seed_from_records()
    assert reg.live() == []
    for c in reg.all():
        assert c.status == "retired", c.id
        assert c.status_reason, c.id


def test_seed_registration_timestamps_come_from_the_records():
    reg = seed_from_records()
    for c in reg.all():
        # ISO-8601 UTC, and parseable -- a real timestamp, not a placeholder.
        assert c.registered_at.endswith("+00:00")
        dt.datetime.fromisoformat(c.registered_at)


def test_seed_is_idempotent_when_given_a_fresh_registry():
    assert {c.id for c in seed_from_records().all()} == {c.id for c in seed_from_records().all()}


def test_seed_into_an_already_seeded_registry_is_refused():
    reg = default_registry()
    with pytest.raises(DuplicateCandidate):
        seed_from_records(reg)


def test_seed_evidence_matches_the_a1_record():
    a1 = _load(A1_JSON)
    ge = a1["gate_evidence"]
    c = seed_from_records().get("yield_curve_regime")
    ev = c.evidence
    assert ev["net_total_return"] == ge["primary_net_total_return"]
    assert ev["information_ratio"] == ge["primary_information_ratio"]
    assert ev["buyhold_total_return"] == ge["primary_buyhold_total_return"]
    assert ev["deflated_sharpe_phi_z"] == ge["deflated_sharpe_phi_z"]
    assert ev["pbo"] == ge["pbo"]
    assert ev["measured_cost_bps"] == a1["pre_registration"]["measured_cost_bps"]
    assert ev["record"] == "out/wave_alpha/A1.json"


def test_seed_a2_evidence_matches_the_a2_record():
    a2 = _load(A2_JSON)
    reg = seed_from_records()
    cost = a2["cost_model"]["measured_mean_bps_per_change"]
    for bot, rec in a2["per_bot"].items():
        ev = reg.get(bot).evidence
        assert ev["record"] == "out/wave_alpha/A2.json"
        assert ev["measured_cost_bps"] == cost
        level = (rec.get("per_level") or {}).get("22.185", {})
        assert ev["net_total_return"] == level.get("total_return")
        assert ev["information_ratio"] == rec["ir_vs_buyhold"]["22.185"]
        assert ev["buyhold_total_return"] == rec["buyhold_total_return"]


def test_seed_quote_ladder_is_not_measured_not_zero():
    # Apex_QuoteLadder opened 0 trades in every measured year: its net is None, never 0.
    ev = seed_from_records().get("Apex_QuoteLadder").evidence
    assert ev["net_total_return"] is None
    assert ev["information_ratio"] is None


def test_seed_deflated_sharpe_and_pbo_are_not_measured_for_a2():
    # A2 measured net and IR at cost; it did NOT measure a deflated Sharpe or a PBO. Recorded as
    # NOT MEASURED (None), never as a passing 0.
    for bot in ("Apex_FadeExtreme", "Apex_VolExpansion"):
        ev = seed_from_records().get(bot).evidence
        assert ev["deflated_sharpe_phi_z"] is None
        assert ev["pbo"] is None


# ===================================================================== the gate


def test_gate_has_exactly_the_four_declared_conditions():
    checks, _ = gate_checks(_evidence())
    assert tuple(checks) == GATE_CONDITIONS
    assert GATE_CONDITIONS == (
        "positive_net_at_measured_cost",
        "positive_information_ratio",
        "deflated_sharpe_ge_0.97",
        "pbo_below_0.5",
    )


def test_gate_passes_only_when_all_four_conditions_pass():
    checks, not_measured = gate_checks(_evidence())
    assert all(checks.values())
    assert not_measured == []


@pytest.mark.parametrize("field,value,condition", [
    ("net_total_return", -0.01, "positive_net_at_measured_cost"),
    ("information_ratio", -0.354, "positive_information_ratio"),
    ("deflated_sharpe_phi_z", 0.5, "deflated_sharpe_ge_0.97"),
    ("pbo", 0.657, "pbo_below_0.5"),
])
def test_each_condition_can_fail_the_gate(field, value, condition):
    checks, _ = gate_checks(_evidence(**{field: value}))
    assert checks[condition] is False
    assert not all(checks.values())


def test_thresholds_are_the_declared_ones():
    assert DEFLATED_SHARPE_THRESHOLD == 0.97
    assert PBO_THRESHOLD == 0.5
    # A deflated Sharpe exactly at the threshold passes; a PBO exactly at 0.5 does not.
    checks, _ = gate_checks(_evidence(deflated_sharpe_phi_z=0.97, pbo=0.5))
    assert checks["deflated_sharpe_ge_0.97"] is True
    assert checks["pbo_below_0.5"] is False


def test_none_is_not_measured_never_zero():
    # A None input fails its condition AND is named as not measured -- it is never read as 0.
    checks, not_measured = gate_checks(_evidence(deflated_sharpe_phi_z=None, pbo=None))
    assert checks["deflated_sharpe_ge_0.97"] is False
    assert checks["pbo_below_0.5"] is False
    assert set(not_measured) == {"deflated_sharpe_ge_0.97", "pbo_below_0.5"}


def test_a_net_with_no_measured_cost_is_not_a_measured_net():
    # "positive net at the MEASURED cost": with no measured cost there is no such net.
    checks, not_measured = gate_checks(_evidence(measured_cost_bps=None))
    assert checks["positive_net_at_measured_cost"] is False
    assert "positive_net_at_measured_cost" in not_measured


# ===================================================================== the runner


def test_runner_evaluates_a_single_candidate():
    result = evaluate_candidate(_candidate("solo", evidence=_evidence()))
    assert result["candidate"]["id"] == "solo"
    assert result["gate_evidence"]["gate_passed"] is True
    assert result["gate_evidence"]["definition"] == GATE_DEFINITION


def test_runner_never_promotes_on_a_raw_return():
    # A huge raw net with a negative information ratio and no deflated Sharpe / PBO measured is
    # NOT a pass, and the runner does not promote it.
    c = _candidate("raw_winner", evidence=_evidence(
        net_total_return=999.0, information_ratio=-1.0,
        deflated_sharpe_phi_z=None, pbo=None))
    result = evaluate_candidate(c)
    assert result["gate_evidence"]["gate_passed"] is False
    assert result["disposition"] == "fails-gate"
    assert result["promoted"] is False


def test_runner_reports_a_pass_but_still_does_not_promote():
    # The gate is the only pass signal; the runner reports it and does not promote.
    result = evaluate_candidate(_candidate("winner", evidence=_evidence()))
    assert result["gate_evidence"]["gate_passed"] is True
    assert result["disposition"] == "passes-gate"
    assert result["promoted"] is False


def test_runner_result_cites_the_record_and_command():
    result = evaluate_candidate(_candidate("c1", evidence=_evidence()))
    assert result["gate_evidence"]["record"] == "out/wave_alpha/A1.json"
    assert result["gate_evidence"]["command"] == "python out/wave_alpha/measure_a1.py"


def test_runner_marks_not_measured_inputs():
    result = evaluate_candidate(_candidate("c1", evidence=_evidence(pbo=None)))
    assert result["gate_evidence"]["not_measured"] == ["pbo_below_0.5"]
    assert result["gate_evidence"]["pbo"] is None


def test_evaluate_registry_covers_every_candidate():
    reg = Registry([_candidate("a", evidence=_evidence()),
                    _candidate("b", evidence=_evidence(net_total_return=-1.0))])
    results = evaluate_registry(reg)
    assert {r["candidate"]["id"] for r in results} == {"a", "b"}
    # The registry-derived trial count is carried on every result.
    assert all(r["gate_evidence"]["n_trials"] == 2 for r in results)


def test_evaluate_registry_can_target_one_candidate():
    reg = Registry([_candidate("a", evidence=_evidence()),
                    _candidate("b", evidence=_evidence())])
    results = evaluate_registry(reg, candidate_id="b")
    assert [r["candidate"]["id"] for r in results] == ["b"]


def test_evaluate_registry_unknown_id_raises():
    with pytest.raises(UnknownCandidate):
        evaluate_registry(Registry(), candidate_id="ghost")


def test_write_results_writes_one_machine_readable_json_per_candidate(tmp_path):
    reg = Registry([_candidate("a", evidence=_evidence()),
                    _candidate("b", evidence=_evidence())])
    paths = write_results(evaluate_registry(reg), str(tmp_path))
    assert len(paths) == 2
    for path in paths:
        with open(path, encoding="utf-8") as fh:
            payload = json.load(fh)
        assert payload["gate_evidence"]["gate_passed"] in (True, False)
        assert "candidate" in payload and "disposition" in payload
    assert {os.path.basename(p) for p in paths} == {"a.json", "b.json"}


# ===================================================================== end-to-end on the seed


def test_seeded_a1_candidate_fails_the_gate_and_matches_the_record():
    a1 = _load(A1_JSON)
    results = evaluate_registry(default_registry(), candidate_id="yield_curve_regime")
    (result,) = results
    assert result["gate_evidence"]["gate_passed"] is False
    assert result["gate_evidence"]["checks"] == a1["gate_evidence"]["checks"]
    assert result["promoted"] is False


def test_seeded_a2_bots_all_fail_the_gate():
    # A2's own verdict: NONE of the 6 FX bots survives at the measured cost.
    a2 = _load(A2_JSON)
    assert a2["verdict"]["survivors_at_measured_cost"] == []
    results = evaluate_registry(default_registry())
    a2_results = [r for r in results if r["candidate"]["id"].startswith("Apex_")]
    assert len(a2_results) == 6
    assert all(r["gate_evidence"]["gate_passed"] is False for r in a2_results)


def test_cli_main_writes_results_and_reports_zero_failures(tmp_path, capsys):
    rc = main(["--out", str(tmp_path)])
    assert rc == 0
    written = sorted(os.listdir(str(tmp_path)))
    assert written == sorted("%s.json" % cid for cid in SEEDED_IDS)
    out = capsys.readouterr().out
    # The CLI never claims a pass it did not measure.
    assert "promoted" in out.lower()
