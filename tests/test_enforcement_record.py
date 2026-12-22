"""TDD tests for the ENFORCEMENT RECORD — ``tools/enforcement_record.py``.

The subject is a tamper-evident record that the risk gate FIRED: a governed synthetic session run
through the repo's own chassis, every refusal the gate made (with its reason) sealed into the
SHA-256 hash-chained audit log, verifiable by a stranger who does not trust us.

WHAT THESE TESTS PROVE
----------------------
1. the session really makes the enforcement fire — the gate refuses stopless entries, zero-size
   entries, correlated entries, an overflow entry past the position cap, an entry past the
   total-open-risk cap, and (on the crash) every entry past the drawdown limit;
2. an honest record VERIFIES, and two runs are byte-identical (reproducible);
3. the verifier has TEETH — every mutation of the record (a flipped byte, a reordered entry, a
   dropped refusal, a dropped chain entry, an edited seal or count) makes verification FAIL;
4. the seal catches the one tamper a bare chain verify cannot: dropping the LAST entry leaves a
   self-consistent chain, and is still caught.

The chain is the repo's own ``AuditChain``, REUSED, not rebuilt and not weakened; a test asserts
the verifier rebuilds it with that class.

Run: pytest tests/test_enforcement_record.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import copy
import json
import os
import subprocess
import sys

import pytest

from mql5bots.evidence.audit_chain import AuditChain
from tools.enforcement_record import (GOVERNANCE_RULES, RECORD_FORMAT, _canon, build_record,
                                      derive_refusals, main, verify_record)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "tools", "enforcement_record.py")

#: the governance rules this session is built to exercise. Each must fire at least once.
EXPECTED_RULES = ("hard_gate_drawdown", "stop_always", "sizing_zero", "correlation_cap",
                  "position_count_cap", "total_open_risk_cap")


@pytest.fixture(scope="module")
def record():
    """One built record, shared by the read-only assertions (the mutation tests deep-copy it)."""
    return build_record()


# --------------------------------------------------------------------------- the enforcement fires


def test_the_session_makes_every_expected_rule_fire(record):
    """The point of the artifact: the guard FIRED, and the record names each rule that fired."""
    fired = record["enforcement_rules_fired"]
    missing = [r for r in EXPECTED_RULES if fired.get(r, 0) < 1]
    assert missing == [], "the session did not make these rules fire: %r" % (missing,)
    assert set(fired).issubset(set(GOVERNANCE_RULES))


def test_refusals_carry_the_gates_own_reason_verbatim(record):
    """Every refusal's reason is the gate's own string, not a paraphrase this tool invented."""
    by_rule = {}
    for r in record["refusals"]:
        by_rule.setdefault(r["rule"], set()).add(r["reason"])
    assert by_rule["stop_always"] == {"entry without stop rejected"}
    assert by_rule["sizing_zero"] == {"zero stop distance"}
    assert by_rule["position_count_cap"] == {"position limit 2 reached"}
    assert by_rule["correlation_cap"] == {"correlated above 0.70 with a holder"}
    assert by_rule["total_open_risk_cap"] == {"total open risk cap 0.0110"}
    assert by_rule["hard_gate_drawdown"] == {"drawdown limit 0.01 breached"}


def test_every_refusal_is_a_real_chain_entry(record):
    """A refusal is bound to its position in the chain: the entry hash at chain_index is the
    refusal's own, and that entry's payload really is an unapproved gate verdict."""
    entries = record["entries"]
    assert record["refusals"], "no refusals to check"
    for r in record["refusals"]:
        e = entries[r["chain_index"]]
        assert e["entry_hash"] == r["entry_hash"]
        assert e["payload"]["event"] == "gate"
        assert e["payload"]["approved"] is False
        assert e["payload"]["reason"] == r["reason"]
        assert e["payload"]["strategy"] == r["strategy"]


def test_refusals_are_exactly_the_chains_unapproved_gate_events(record):
    """The declared refusals equal what the chain itself yields — no more, no fewer."""
    assert record["refusals"] == derive_refusals(record["entries"])


# --------------------------------------------------------------------------- it verifies


def test_an_honest_record_verifies(record):
    verdict = verify_record(record)
    assert verdict.verified is True, verdict.failures()
    assert verdict.failures() == []
    # every named check is present and green
    assert all(c["ok"] for c in verdict.checks)
    assert len(verdict.checks) >= 12


def test_the_record_is_deterministic(record):
    """Reproducible: a second run is byte-identical, so a stranger rebuilds the same record."""
    assert _canon(build_record()) == _canon(record)


def test_record_format_and_seal_present(record):
    assert record["record_format"] == RECORD_FORMAT
    seal = record["seal"]
    assert seal["algorithm"] == "sha256"
    assert seal["chain_length"] == len(record["entries"])
    assert seal["head"] == record["entries"][-1]["entry_hash"]
    assert len(seal["commitment"]) == 64


def test_verifier_reuses_the_repo_audit_chain(record):
    """The verifier rebuilds the chain with ``AuditChain`` (reused), not a private reimplementation:
    a record whose entries are a valid chain still verifies via that class."""
    rebuilt = AuditChain.from_list(record["entries"])
    assert rebuilt.verify() is True
    assert len(rebuilt) == record["chain"]["length"]


# --------------------------------------------------------------------------- teeth: mutations fail


def _tamper(record, fn):
    m = copy.deepcopy(record)
    fn(m)
    return m


MUTATIONS = {
    "flip_a_byte_in_a_reason":
        lambda m: m["entries"][10]["payload"].__setitem__(
            "reason", m["entries"][10]["payload"]["reason"] + "X"),
    "flip_a_byte_in_an_entry_hash":
        lambda m: m["entries"][42].__setitem__("entry_hash", "0" * 64),
    "reorder_two_entries":
        lambda m: m["entries"].__setitem__(slice(5, 7), [m["entries"][6], m["entries"][5]]),
    "drop_an_interior_entry":
        lambda m: m["entries"].pop(300),
    "drop_the_last_entry":
        lambda m: m["entries"].pop(),
    "drop_a_refusal_from_the_list":
        lambda m: m["refusals"].pop(0),
    "edit_a_refusals_reason":
        lambda m: m["refusals"][3].__setitem__("reason", "harmless"),
    "add_a_fabricated_refusal":
        lambda m: m["refusals"].append(
            {"chain_index": 9999, "strategy": "ghost", "action": "buy",
             "reason": "entry without stop rejected", "rule": "stop_always",
             "entry_hash": "deadbeef"}),
    "edit_the_seal_commitment":
        lambda m: m["seal"].__setitem__("commitment", "0" * 64),
    "edit_the_chain_head":
        lambda m: m["chain"].__setitem__("head", "0" * 64),
    "edit_a_count":
        lambda m: m["counts"].__setitem__("refusals", 1),
    "edit_the_session_spec":
        lambda m: m["session"]["bars"].__setitem__("n_crash", 59),
    "delete_a_payload_field":
        lambda m: m["entries"][7]["payload"].pop("reason", None),
}


@pytest.mark.parametrize("name", sorted(MUTATIONS))
def test_a_tampered_record_does_not_verify(record, name):
    """The verifier's teeth: every mutation must be DETECTED (verified is False)."""
    tampered = _tamper(record, MUTATIONS[name])
    verdict = verify_record(tampered)
    assert verdict.verified is False, "mutation %r SURVIVED verification" % (name,)
    assert verdict.failures(), "mutation %r failed with no named check" % (name,)


def test_verification_discriminates(record):
    """Not vacuous: the same verifier passes the honest record and fails a tampered one."""
    assert verify_record(record).verified is True
    tampered = _tamper(record, MUTATIONS["flip_a_byte_in_a_reason"])
    assert verify_record(tampered).verified is False


def test_the_seal_catches_what_a_bare_chain_verify_cannot(record):
    """THE reason the seal exists. Dropping the LAST entry leaves a chain that is still internally
    consistent — indices sequential, prev-hash links intact — so ``AuditChain.verify()`` alone would
    pass it. The seal commits to the chain length and head, so the record still FAILS."""
    tampered = _tamper(record, MUTATIONS["drop_the_last_entry"])
    assert AuditChain.from_list(tampered["entries"]).verify() is True, \
        "precondition: the truncated chain is still self-consistent"
    verdict = verify_record(tampered)
    assert verdict.verified is False
    failed = {c["check"] for c in verdict.failures()}
    assert {"seal_commitment", "chain_length"} & failed


# --------------------------------------------------------------------------- CLI: one command in


def test_cli_emit_and_verify_roundtrip(tmp_path):
    """One command writes the record; a second verifies it; both exit 0."""
    out = tmp_path / "record.json"
    assert main(["emit", "--out", str(out)]) == 0
    assert out.is_file()
    assert main(["verify", str(out)]) == 0


def test_cli_verify_fails_a_tampered_file(tmp_path):
    """A stranger handed a tampered record gets a clear non-zero failure."""
    out = tmp_path / "record.json"
    main(["emit", "--out", str(out)])
    data = json.loads(out.read_text())
    data["refusals"].pop(0)
    tampered = tmp_path / "tampered.json"
    tampered.write_text(json.dumps(data))
    assert main(["verify", str(tampered)]) == 3


def test_cli_verify_refuses_a_missing_file(tmp_path):
    assert main(["verify", str(tmp_path / "nope.json")]) == 2


def test_the_tool_runs_as_one_command(tmp_path):
    """The real command line: ``python tools/enforcement_record.py verify RECORD`` prints a verdict
    and exits 0 for a good record. This is the stranger's one command."""
    out = tmp_path / "record.json"
    subprocess.run([sys.executable, TOOL, "emit", "--out", str(out)],
                   check=True, cwd=ROOT)
    proc = subprocess.run([sys.executable, TOOL, "verify", str(out)],
                          capture_output=True, text=True, cwd=ROOT)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "VERDICT: VERIFIED" in proc.stdout
