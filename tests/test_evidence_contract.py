"""Contract test for the L5 evidence package's public API.

This file is a CONTRACT, not a unit test. It pins the small public surface the rest
of the fleet depends on:

  * package-level sibling discovery (``discovered()``) is real and non-vacuous;
  * every discovered sibling module imports without raising;
  * a run record with a ``None`` metric survives a JSON round-trip with ``None``
    intact -- ``None`` means NOT MEASURED and is NEVER coerced to ``0``;
  * a ``measured`` claim with empty limitations is REJECTED;
  * a provenance digest that is not 64 lowercase hex characters is REJECTED;
  * an audit chain detects a mutated payload.

The evidence package is authored by a sibling agent in parallel. If it is not on
disk yet this module SKIPS cleanly (never errors), so this file is safe to land
first and to run while the package is still in flux.
"""
from __future__ import annotations

import importlib
import json
import os
import sys

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(_HERE)
for _p in (os.path.join(_REPO_ROOT, "src"), _REPO_ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# SKIP, never error, when the sibling's package is not on disk yet. The explicit
# reason is the whole point: a skip here reads as "not built yet", not "broken".
ev = pytest.importorskip(
    "mql5bots.evidence",
    reason="src/mql5bots/evidence does not exist yet (built by a sibling agent)",
)

claim_mod = pytest.importorskip("mql5bots.evidence.claim",
                                reason="evidence.claim missing")
rec_mod = pytest.importorskip("mql5bots.evidence.run_record",
                              reason="evidence.run_record missing")
prov_mod = pytest.importorskip("mql5bots.evidence.provenance",
                               reason="evidence.provenance missing")
val_mod = pytest.importorskip("mql5bots.evidence.validate",
                              reason="evidence.validate missing")
chain_mod = pytest.importorskip("mql5bots.evidence.audit_chain",
                                reason="evidence.audit_chain missing")

_DIGEST = "a" * 64
_DIGEST2 = "b" * 64


# ------------------------------------------------------------------ discovery

def test_package_exposes_a_callable_discovered():
    assert callable(getattr(ev, "discovered", None)), (
        "the evidence package must expose a callable discovered()")


def test_discovery_is_non_vacuous():
    names = ev.discovered()
    assert isinstance(names, (list, tuple)), "discovered() must return a sequence"
    assert len(names) >= 3, (
        "non-vacuity floor: expected >=3 discovered sibling modules, got %r" % (names,))


def test_every_discovered_module_imports_without_raising():
    names = list(ev.discovered())
    assert names, "non-vacuity floor: discovered() returned nothing"
    for name in names:
        mod = importlib.import_module("mql5bots.evidence.%s" % name)
        assert mod.__name__ == "mql5bots.evidence.%s" % name
    # The package's own contract: a sibling that fails to import is surfaced,
    # never silently dropped (silent invisibility is the bug this guards).
    if hasattr(ev, "failed"):
        assert ev.failed() == {}, (
            "sibling modules failed to import and were hidden: %r" % (ev.failed(),))


def test_discovery_reflects_the_package_directory_not_a_hardcoded_list():
    """No real sibling module on disk may be silently invisible to discovery."""
    pkg_dir = os.path.dirname(os.path.abspath(ev.__file__))
    on_disk = {
        os.path.splitext(f)[0]
        for f in os.listdir(pkg_dir)
        if f.endswith(".py") and not f.startswith("_")
    }
    on_disk.discard("registry")  # documented exclusion in the package __init__
    discovered = set(ev.discovered())
    missing = on_disk - discovered
    assert not missing, (
        "real sibling modules are invisible to discovery: %r" % (sorted(missing),))


# ------------------------------------------------------------------ run record

def _good_record(**overrides):
    kwargs = dict(
        schema_version="1.0.0",
        run_id="contract-run-1",
        status="ok",
        claim_kind="measured",
        provenance=prov_mod.Provenance(
            spec_sha256=_DIGEST, input_sha256=_DIGEST2,
            source_commit="c0ffee", created_utc="2026-10-13T00:00:00Z"),
        workload={"id": "w", "version": "1", "kind": "open"},
        platform={"host": "contract"},
        measurement={"kind": "software_path"},
        metrics={"sharpe": 0.5, "psr": None},
        limitations=["single_instrument"],
    )
    kwargs.update(overrides)
    return rec_mod.RunRecord(**kwargs)


def test_a_none_metric_survives_a_json_round_trip_and_is_never_zero():
    record = _good_record().validate()
    payload = record.to_dict()
    assert payload["metrics"]["psr"] is None, (
        "to_dict() coerced the NOT-MEASURED metric before serialisation")
    round_tripped = json.loads(json.dumps(payload))
    assert round_tripped["metrics"]["psr"] is None, (
        "None (NOT MEASURED) was coerced on the JSON round-trip")
    assert round_tripped["metrics"]["psr"] != 0, (
        "a NOT-MEASURED metric must never read as a measured 0")
    assert round_tripped["metrics"]["sharpe"] == pytest.approx(0.5)


# ------------------------------------------------------------------ measured claim

def test_a_measured_claim_with_empty_limitations_is_rejected():
    bad = claim_mod.Claim(kind="measured", name="sharpe", value=0.5, unit="ratio",
                          conditions=["daily bars"], limitations=[])
    with pytest.raises(Exception):
        bad.validate()
    # Non-vacuity: the SAME claim carrying limitations is accepted, so the
    # rejection above is the limitations rule, not a blanket failure.
    good = claim_mod.Claim(kind="measured", name="sharpe", value=0.5, unit="ratio",
                           conditions=["daily bars"], limitations=["single_instrument"])
    assert good.validate() is good


# ------------------------------------------------------------------ provenance digest

def test_a_provenance_digest_that_is_not_64_hex_is_rejected():
    clean = _good_record().validate().to_dict()
    assert val_mod.is_valid(clean) is True, val_mod.validate_record(clean)
    for bad in ("a" * 63, "a" * 65, "z" * 64, "", "not-a-digest"):
        mutated = json.loads(json.dumps(clean))
        mutated["provenance"]["spec_sha256"] = bad
        problems = val_mod.validate_record(mutated)
        assert problems, "a provenance digest %r was accepted" % (bad,)
        assert any("spec_sha256" in p for p in problems), (
            "rejection did not name spec_sha256: %r" % (problems,))
        assert val_mod.is_valid(mutated) is False


# ------------------------------------------------------------------ audit chain

def test_an_audit_chain_detects_a_mutated_payload():
    chain = chain_mod.AuditChain()
    chain.append({"action": "place", "lots": 1.0})
    chain.append({"action": "close", "lots": 1.0})
    assert chain.verify() is True, "a freshly built chain must verify"
    entries = chain.to_list()
    entries[0]["payload"] = {"action": "place", "lots": 999.0}
    assert chain_mod.AuditChain.from_list(entries).verify() is False, (
        "a mutated payload went undetected")
