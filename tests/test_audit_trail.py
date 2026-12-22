"""
TDD contract for bot #4 — Tamper-Evident Audit Trail.

Written before the implementation. The chain must detect (a) an edit to any past record at
that exact index and (b) truncation, which internal hash links alone cannot catch — that
requires a sealed (length, head) snapshot.
"""
from __future__ import annotations

import pytest

from mql5bots.audit_trail import AuditTrail, canonical_json


def test_empty_chain_verifies():
    ok, idx = AuditTrail().verify()
    assert ok is True
    assert idx == -1


def test_appends_form_a_hash_chain():
    t = AuditTrail()
    t.append({"event": "entry", "lots": 0.10})
    t.append({"event": "exit", "pnl": 12.5})
    assert len(t.records) == 2
    assert t.records[0]["prev"] == AuditTrail.GENESIS
    assert t.records[1]["prev"] == t.records[0]["hash"]
    assert t.head() == t.records[1]["hash"]
    ok, idx = t.verify()
    assert ok and idx == -1


def test_tampering_a_past_record_is_detected_at_that_index():
    t = AuditTrail()
    for i in range(4):
        t.append({"event": "entry", "i": i})
    t.records[1]["body"]["i"] = 999            # rewrite history
    ok, idx = t.verify()
    assert ok is False
    assert idx == 1, "verification must name the FIRST broken index, not just fail"


def test_truncation_is_detected_after_sealing():
    t = AuditTrail()
    for i in range(3):
        t.append({"event": "entry", "i": i})
    t.seal()
    del t.records[-1]
    ok, idx = t.verify()
    assert ok is False
    assert idx == 2


def test_appending_after_a_seal_invalidates_the_seal():
    t = AuditTrail()
    t.append({"event": "entry"})
    t.seal()
    t.append({"event": "exit"})
    ok, _idx = t.verify()
    assert ok is False, "a chain that grew after sealing is no longer the sealed chain"


def test_canonical_json_is_key_order_independent():
    a = canonical_json({"b": 1, "a": 2})
    b = canonical_json({"a": 2, "b": 1})
    assert a == b
    assert a == '{"a":2,"b":1}'


def test_two_fresh_trails_hash_identically():
    """Hashes must depend on content, never on object identity or a timestamp."""
    t1, t2 = AuditTrail(), AuditTrail()
    for t in (t1, t2):
        t.append({"event": "entry", "lots": 0.5})
        t.append({"event": "exit", "pnl": -3.0})
    assert [r["hash"] for r in t1.records] == [r["hash"] for r in t2.records]


def test_roundtrips_through_json_and_still_verifies():
    t = AuditTrail()
    for i in range(3):
        t.append({"event": "entry", "i": i})
    t.seal()
    reloaded = AuditTrail.from_json(t.to_json())
    ok, idx = reloaded.verify()
    assert ok and idx == -1
    assert reloaded.head() == t.head()


def test_a_record_with_no_body_is_rejected():
    t = AuditTrail()
    with pytest.raises(ValueError):
        t.append({})


def test_export_is_a_list_of_plain_dicts_for_downstream_consumers():
    t = AuditTrail()
    t.append({"event": "entry"})
    rows = t.export()
    assert isinstance(rows, list) and isinstance(rows[0], dict)
    assert {"index", "prev", "hash", "body"} <= set(rows[0])
