"""TDD tests for the L5 evidence package (claim scoping + tamper-evident provenance).

These are written BEFORE the implementation. They must fail first.
"""
from __future__ import annotations

import json
import os
import sys

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(_HERE)
for _p in (REPO_ROOT, os.path.join(REPO_ROOT, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

ev = pytest.importorskip("mql5bots.evidence", reason="evidence package not built yet")

claim_mod = pytest.importorskip("mql5bots.evidence.claim")
prov_mod = pytest.importorskip("mql5bots.evidence.provenance")
lim_mod = pytest.importorskip("mql5bots.evidence.limitations")
rec_mod = pytest.importorskip("mql5bots.evidence.run_record")
val_mod = pytest.importorskip("mql5bots.evidence.validate")
chain_mod = pytest.importorskip("mql5bots.evidence.audit_chain")
risk_mod = pytest.importorskip("mql5bots.evidence.fleet_risk")


# --------------------------------------------------------------------- claim taxonomy

def test_claim_kinds_are_complete():
    for k in ("measured", "derived", "declared_model", "target", "roadmap", "withdrawn"):
        assert k in claim_mod.CLAIM_KINDS


def test_a_measured_claim_without_limitations_is_rejected():
    c = claim_mod.Claim(kind="measured", name="sharpe", value=0.77, unit="ratio",
                        conditions=["daily bars, 252 annualisation"], limitations=[])
    with pytest.raises(Exception):
        c.validate()


def test_a_measured_claim_without_conditions_is_rejected():
    c = claim_mod.Claim(kind="measured", name="sharpe", value=0.77, unit="ratio",
                        conditions=[], limitations=["single instrument"])
    with pytest.raises(Exception):
        c.validate()


def test_a_well_formed_measured_claim_passes():
    c = claim_mod.Claim(kind="measured", name="sharpe", value=0.7677, unit="ratio",
                        conditions=["daily bars", "252 annualisation"],
                        limitations=["single instrument"])
    assert c.validate() is c


def test_a_target_with_no_value_passes_and_a_value_is_allowed():
    assert claim_mod.Claim(kind="target", name="latency", value=None, unit="ns",
                           conditions=["colocated"], limitations=["not built"]).validate()
    assert claim_mod.Claim(kind="target", name="latency", value=1000.0, unit="ns",
                           conditions=["colocated"], limitations=["not built"]).validate()


def test_an_unknown_claim_kind_raises_naming_it():
    c = claim_mod.Claim(kind="vibes", name="x", value=1.0, unit="u",
                        conditions=["c"], limitations=["l"])
    with pytest.raises(Exception) as ei:
        c.validate()
    assert "vibes" in str(ei.value)


# --------------------------------------------------------------------- provenance

def test_sha256_of_empty_bytes_is_the_known_constant():
    assert prov_mod.sha256_bytes(b"") == \
        "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


def test_sha256_of_abc_is_the_known_constant():
    assert prov_mod.sha256_bytes(b"abc") == \
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_provenance_verify_detects_a_single_mutated_byte():
    spec, inp = b"spec-bytes", b"input-bytes"
    p = prov_mod.Provenance(spec_sha256=prov_mod.sha256_bytes(spec),
                            input_sha256=prov_mod.sha256_bytes(inp),
                            source_commit="deadbeef", created_utc="2026-10-13T00:00:00Z")
    assert p.verify(spec, inp) is True
    assert p.verify(spec, inp + b"x") is False


def test_two_different_files_have_different_digests():
    assert prov_mod.sha256_bytes(b"a") != prov_mod.sha256_bytes(b"b")


# --------------------------------------------------------------------- limitations

def test_standard_limitations_contains_every_required_code():
    for code in ("flat_bars", "no_wire_latency", "no_broker_costs",
                 "single_instrument", "no_out_of_sample", "uncontrolled_host"):
        assert code in lim_mod.STANDARD_LIMITATIONS


def test_unknown_limitation_code_raises_naming_it():
    with pytest.raises(Exception) as ei:
        lim_mod.get_limitations(["nope_not_real"])
    assert "nope_not_real" in str(ei.value)


def test_no_wire_latency_text_cannot_be_silently_broadened():
    text = lim_mod.STANDARD_LIMITATIONS["no_wire_latency"].text.lower()
    assert "not" in text and "wire" in text


# --------------------------------------------------------------------- run record

def _good_record():
    return rec_mod.RunRecord(
        schema_version="1.0.0", run_id="run-1", status="ok", claim_kind="measured",
        provenance=prov_mod.Provenance(spec_sha256="a" * 64, input_sha256="b" * 64,
                                       source_commit="c0ffee", created_utc="2026-10-13T00:00:00Z"),
        workload={"id": "w", "version": "1", "kind": "open",
                  "spec_sha256": "a" * 64, "input_sha256": "b" * 64},
        platform={"host": "test"}, measurement={"kind": "software_path"},
        metrics={"sharpe": 0.7677, "psr": None}, limitations=["single_instrument"])


def test_run_record_round_trips_through_json_with_none_intact():
    d = _good_record().to_dict()
    back = json.loads(json.dumps(d))
    assert back["metrics"]["psr"] is None
    assert back["metrics"]["sharpe"] == pytest.approx(0.7677)


def test_run_record_none_is_never_coerced_to_zero():
    d = _good_record().to_dict()
    assert d["metrics"]["psr"] is None
    assert d["metrics"]["psr"] != 0


def test_measured_record_with_no_limitations_is_rejected():
    r = _good_record()
    bad = rec_mod.RunRecord(**dict(r.__dict__, limitations=[]))
    with pytest.raises(Exception):
        bad.validate()


# --------------------------------------------------------------------- validator

def test_validator_accepts_a_good_record():
    assert val_mod.is_valid(_good_record().to_dict()) is True


def test_validator_rejects_a_63_char_digest():
    d = _good_record().to_dict()
    d["provenance"]["spec_sha256"] = "a" * 63
    problems = val_mod.validate_record(d)
    assert problems
    assert any("spec_sha256" in p for p in problems)


def test_validator_rejects_a_string_metric():
    d = _good_record().to_dict()
    d["metrics"]["sharpe"] = "0.77"
    assert any("sharpe" in p for p in val_mod.validate_record(d))


def test_validator_rejects_a_missing_key():
    d = _good_record().to_dict()
    del d["run_id"]
    assert val_mod.validate_record(d)


# --------------------------------------------------------------------- audit chain

def test_a_clean_chain_verifies():
    c = chain_mod.AuditChain()
    c.append({"a": 1})
    c.append({"b": 2})
    assert c.verify() is True


def test_a_mutated_payload_is_detected():
    c = chain_mod.AuditChain()
    c.append({"a": 1})
    c.append({"b": 2})
    entries = c.to_list()
    entries[0]["payload"] = {"a": 999}
    assert chain_mod.AuditChain.from_list(entries).verify() is False


def test_a_deleted_entry_is_detected():
    c = chain_mod.AuditChain()
    for i in range(3):
        c.append({"i": i})
    entries = c.to_list()
    del entries[1]
    assert chain_mod.AuditChain.from_list(entries).verify() is False


def test_a_reordered_chain_is_detected():
    c = chain_mod.AuditChain()
    for i in range(3):
        c.append({"i": i})
    entries = c.to_list()
    entries[0], entries[1] = entries[1], entries[0]
    assert chain_mod.AuditChain.from_list(entries).verify() is False


def test_the_empty_chain_verifies():
    assert chain_mod.AuditChain().verify() is True


# --------------------------------------------------------------------- fleet risk

def test_worst_drawdown_is_none_when_every_drawdown_is_none():
    """The core rule: None must not be coerced to 0."""
    risks = [risk_mod.StrategyRisk("a", None, 0, 10, 0.5),
             risk_mod.StrategyRisk("b", None, 0, 5, 0.2)]
    agg = risk_mod.aggregate(risks)
    assert agg["worst_drawdown"] is None
    assert agg["count_measured"] == 0


def test_worst_drawdown_picks_the_true_maximum():
    risks = [risk_mod.StrategyRisk("a", 0.05, 0, 10, 0.5),
             risk_mod.StrategyRisk("b", 0.12, 0, 5, 0.2)]
    assert risk_mod.aggregate(risks)["worst_drawdown"] == pytest.approx(0.12)


def test_total_breaches_sums_and_count_measured_is_correct():
    risks = [risk_mod.StrategyRisk("a", 0.05, 2, 10, 0.5),
             risk_mod.StrategyRisk("b", None, 3, 5, 0.2)]
    agg = risk_mod.aggregate(risks)
    assert agg["total_breaches"] == 5
    assert agg["count_measured"] == 1


def test_empty_fleet_returns_a_well_formed_dict():
    agg = risk_mod.aggregate([])
    assert agg["total_trades"] == 0 and agg["worst_drawdown"] is None


# --------------------------------------------------------------------- package discovery

def test_package_auto_discovers_its_siblings():
    names = ev.discovered()
    assert "claim" in names and "provenance" in names
    assert len(names) >= 3, "discovery is vacuous"
