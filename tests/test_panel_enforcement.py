"""
TDD contract for WAVE_MARKET unit X1 — the enforcement record ON the chart.

WHAT THE PRODUCT IS

  * ``mql5/Panel_Enforcement.mq5`` — a READ-ONLY on-chart panel that reads the sealed
    enforcement record (produced by ``tools/enforcement_record.py``) from ``MQL5/Files`` and
    renders the ENFORCEMENT STATE on the chart: the refusal counts, the rule each refusal named,
    the gate's own reason string, and the record's identity (chain length, head, seal).
  * ``docs/PANEL_ENFORCEMENT.md`` — the evidence boundary, in the house style.

THE POSITION IT FILLS. Two marketplace tiers were measured: Tier A (the on-chart utilities) has
the demand and no enforcement record; Tier B (the risk-enforcement guards) has the mechanism,
near-zero traction, and no record that the guard fired. This panel is the intersection — Tier A's
shape carrying Tier B's unclaimed asset. It is a NEW panel on purpose: ``Panel_Risk`` is a distinct
listing product whose own document declares it does not carry the record, and merging the two would
blur two products.

THE HONEST BOUNDARY, ASSERTED HERE

  The panel DISPLAYS the record's declared state. It does NOT verify the chain or the seal — that
  is the Python verifier's job. It computes the SHA-256 of the record file bytes (the terminal's
  own ``CryptEncode``) as a fingerprint, and it says on the chart that this fingerprint is NOT the
  seal. A value it cannot compute renders the literal token ``NOT MEASURED``, never a fabricated
  zero.

  The panel is READ-ONLY on the account: no order path, and none may be added.

The extraction mirror below runs the panel's flat-object reader over the REAL sealed record, so the
panel's keys cannot silently drift from the record's schema.

Run: pytest tests/test_panel_enforcement.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from typing import List, Optional, Sequence, Tuple

import pytest

from harness import claim_audit as ca
from harness import parity
from harness.mq5_lint import lint_mq5

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PANEL = os.path.join(REPO_ROOT, "mql5", "Panel_Enforcement.mq5")
DOC = os.path.join(REPO_ROOT, "docs", "PANEL_ENFORCEMENT.md")
RECORD = os.path.join(REPO_ROOT, "out", "wave_market", "enforcement_record.json")

NOT_MEASURED = "NOT MEASURED"

# An order path, in any of its forms. The panel must contain none of these.
ORDER_PATH = ("OrderSend", "PositionOpen", "TRADE_ACTION_DEAL", "CTrade", "trade.Buy", "trade.Sell")

# The enforcement rows the panel must render (lower-case tokens, so a case change is not a false
# failure).
ENFORCEMENT_ROWS = (
    "refusals",
    "enforcement firing",
    "strategy declined",
    "gate events",
    "approvals",
    "chain entries",
    "chain head",
    "seal commitment",
    "rules that fired",
    "reasons",
    "record file sha256",
    "not verified here",
)

# The record keys the panel's parser reads. Each must appear in the source AND be present in the
# real record, so the parser cannot drift from the schema it reads.
RECORD_KEYS = (
    "counts",
    "refusals",
    "governance_refusals",
    "declined_refusals",
    "gate_events",
    "approvals",
    "chain",
    "length",
    "head",
    "seal",
    "commitment",
    "enforcement_rules_fired",
    "refusal_reasons",
)

# Vocabulary the wave brief forbids outright for any bot or product. Quoted constants, so the
# repo's grounding guard reads this file as naming the words, not asserting them.
FORBIDDEN_CLAIM_WORDS = (
    "profitable",
    "winner",
    "outperforms",
    "institutional-grade",
    "sub-millisecond",
    "zero-latency",
    "faster than",
    "ai-driven",
)

# Superlative-degree feature words the marketplace rules prohibit in listing copy.
SUPERLATIVES = ("ultimate", "best", "most powerful", "dominating")

# A line that FORBIDS the vocabulary (or quotes it in backticks) names the words rather than
# asserting them -- the same exemption the repo's own grounding guard applies.
_PROHIBITION = re.compile(r"(never|\bno\b|\bnot\b|\bban\w*|do not|don't|forbid\w*)", re.I)


# ------------------------------------------------------------------ helpers


def _read(path: str) -> str:
    assert os.path.isfile(path), "expected the artifact at %s" % path
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def _extract_body(src: str, name: str) -> Optional[str]:
    """Brace-matched body of the function `name` (naive counting; adequate for these helpers)."""
    m = re.search(r"\b%s\s*\(" % re.escape(name), src)
    if m is None:
        return None
    open_brace = src.find("{", m.end())
    if open_brace < 0:
        return None
    depth = 0
    for i in range(open_brace, len(src)):
        ch = src[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return src[open_brace + 1:i]
    return None


# ------------------------------------------------------------------ pure predicates


def order_path_hits(src: str) -> List[str]:
    """Order-path tokens present in the source (empty == read-only)."""
    return [token for token in ORDER_PATH if token in src]


def missing_rows(src: str) -> List[str]:
    """Enforcement row tokens absent from the source (empty == every row is rendered)."""
    low = src.lower()
    return [row for row in ENFORCEMENT_ROWS if row not in low]


def missing_keys(src: str) -> List[str]:
    """Record keys the panel's parser reads but the source does not name."""
    return [key for key in RECORD_KEYS if ('"%s"' % key) not in src]


def has_not_measured_branch(src: str, function: str) -> bool:
    """True when `function` renders the literal NOT MEASURED on its uncomputable branch."""
    body = _extract_body(src, function)
    if body is None:
        return False
    return ('"%s"' % NOT_MEASURED) in body and re.search(r"if\s*\(\s*!\s*measurable", body) is not None


def claim_word_hits(text: str, words: Sequence[str]) -> List[Tuple[str, str]]:
    """(word, line) for each forbidden word ASSERTED on a line that does not forbid it."""
    hits: List[Tuple[str, str]] = []
    for line in text.splitlines():
        if _PROHIBITION.search(line) or "`" in line:
            continue
        low = line.lower()
        for word in words:
            if word in low:
                hits.append((word, line.strip()))
    return hits


def is_panel_basename(name: str) -> bool:
    """The conformance suite's discovery rule: a Panel*.mq5, never an underscore template."""
    return name.endswith(".mq5") and name.startswith("Panel")


# ------------------------------------------------------------------ synthetic fixtures (RED paths)


GOOD_PANEL = (
    "#property strict\n"
    "string CountCell(const bool measurable, const long value)\n"
    "  {\n"
    "   if(!measurable)\n"
    '      return "NOT MEASURED";\n'
    "   return IntegerToString(value);\n"
    "  }\n"
    "// refusals enforcement firing strategy declined chain entries chain head seal commitment\n"
    "// rules that fired reasons record file sha256 not verified here gate events approvals\n"
)
BAD_PANEL_MISSING_ROW = GOOD_PANEL.replace("enforcement firing", "equity")
BAD_PANEL_ORDERS = GOOD_PANEL + "void OnTick() { OrderSend(req, res); }\n"


def test_pure_row_predicate_has_teeth():
    assert missing_rows(GOOD_PANEL) == []
    missing = missing_rows(BAD_PANEL_MISSING_ROW)
    assert "enforcement firing" in missing, "a panel without the firing row must be flagged: %r" % missing


def test_pure_order_path_predicate_has_teeth():
    assert order_path_hits(GOOD_PANEL) == []
    assert order_path_hits(BAD_PANEL_ORDERS) == ["OrderSend"], (
        "an order path in the source must be flagged, not tolerated")


def test_pure_not_measured_predicate_has_teeth():
    assert has_not_measured_branch(GOOD_PANEL, "CountCell") is True
    stripped = GOOD_PANEL.replace('   if(!measurable)\n      return "NOT MEASURED";\n', "")
    assert has_not_measured_branch(stripped, "CountCell") is False, (
        "a renderer with no NOT MEASURED branch must NOT satisfy the predicate")


def test_pure_claim_word_predicate_has_teeth():
    assert claim_word_hits("The panel is profitable.\n", FORBIDDEN_CLAIM_WORDS) == [
        ("profitable", "The panel is profitable.")]
    assert claim_word_hits("Never write `profitable` as a fact.\n", FORBIDDEN_CLAIM_WORDS) == []


def test_pure_discovery_predicate_has_teeth():
    assert is_panel_basename("Panel_Enforcement.mq5") is True
    assert is_panel_basename("_TEMPLATE.mq5") is False
    assert is_panel_basename("Risk_Governor.mq5") is False


# ------------------------------------------------------------------ the artifacts exist


def test_panel_source_exists():
    assert os.path.isfile(PANEL), "expected the panel source at %s" % PANEL


def test_panel_source_is_discovered_by_the_conformance_suite():
    """The panel must be named Panel*.mq5 so the shared conformance suite discovers it."""
    assert is_panel_basename(os.path.basename(PANEL)), (
        "the panel must be discovered by tests/test_mq5_panel_conformance.py, not skipped")


def test_product_doc_exists():
    assert os.path.isfile(DOC), "expected the product doc at %s" % DOC


# ------------------------------------------------------------------ the enforcement rows


def test_panel_renders_every_enforcement_row():
    missing = missing_rows(_read(PANEL))
    assert missing == [], "the panel must render every enforcement row; missing %r" % missing


def test_panel_parses_the_records_own_keys():
    missing = missing_keys(_read(PANEL))
    assert missing == [], "the parser must name every record key it reads; missing %r" % missing


def test_panel_has_the_not_measured_branch():
    src = _read(PANEL)
    assert NOT_MEASURED in src, "the NOT MEASURED token must appear in the source"
    for function in ("CountCell", "IdCell"):
        assert has_not_measured_branch(src, function), (
            "%s must return the literal 'NOT MEASURED' on its uncomputable branch" % function)


def test_panel_states_that_it_does_not_verify_the_chain():
    low = _read(PANEL).lower()
    assert "not verified here" in low, (
        "the panel must state on the chart that it does not verify the record")
    assert "verify" in low, "the panel must point at the verifier"


def test_panel_distinguishes_the_file_hash_from_the_seal():
    """The panel must not let a reader mistake the file fingerprint for the record's seal."""
    low = _read(PANEL).lower()
    assert "record file sha256" in low, "the panel must render the file fingerprint row"
    assert "not the seal" in low, "the panel must state that the fingerprint is NOT the seal"


# ------------------------------------------------------------------ read-only on the account


def test_panel_has_no_order_path():
    hits = order_path_hits(_read(PANEL))
    assert hits == [], "the panel is READ-ONLY on the account; found an order path: %r" % hits


def test_panel_states_that_it_is_read_only():
    low = _read(PANEL).lower()
    assert "read-only" in low, "the source must state its read-only boundary in words"


def test_panel_declares_the_read_only_invariant_marker():
    assert "INVARIANT: read-only-account" in _read(PANEL), (
        "the panel must declare the read-only-account invariant over its source")


# ------------------------------------------------------------------ the shared static gates


def test_panel_carries_every_mandatory_invariant_and_book_ref():
    problems = parity.check_ea(PANEL)
    assert problems == [], "parity gate reported:\n" + "\n".join(problems)


def test_lint_mq5_returns_zero_problems():
    problems = lint_mq5(PANEL)
    assert problems == [], "mq5_lint reported problems:\n" + "\n".join(problems)


def test_lint_is_not_vacuous_on_a_deliberately_broken_copy(tmp_path):
    """The gate the previous test relies on must have teeth."""
    broken = tmp_path / "Panel_Enforcement.mq5"
    mutated = _read(PANEL).replace("return INIT_SUCCEEDED;",
                                   "double maxLot = 5.0;\n   return INIT_SUCCEEDED;", 1)
    assert mutated != _read(PANEL), "the mutation did not apply"
    broken.write_text(mutated, encoding="utf-8")
    problems = lint_mq5(str(broken))
    assert problems != [], "the linter failed to flag a hardcoded lot constant"


# ------------------------------------------------------------------ the extraction MIRROR
#
# A MIRROR of the panel's flat-object reader, run against the REAL sealed record. This is not a
# test of the MQL5 run (the panel is not attached to a chart here); it is what proves the panel's
# documented extraction keys recover the record's own values, so the two cannot silently drift.


def flat_object(src: str, key: str) -> Optional[str]:
    at = src.find('"%s":' % key)
    if at < 0:
        return None
    open_brace = src.find("{", at)
    if open_brace < 0:
        return None
    close = src.find("}", open_brace + 1)          # a flat object: its values carry no braces
    if close < 0:
        return None
    return src[open_brace + 1:close]


def int_field(obj: str, key: str) -> Optional[int]:
    at = obj.find('"%s":' % key)
    if at < 0:
        return None
    i = at + len(key) + 3
    digits = ""
    if i < len(obj) and obj[i] == "-":
        digits = "-"
        i += 1
    while i < len(obj) and obj[i].isdigit():
        digits += obj[i]
        i += 1
    if digits in ("", "-"):
        return None
    return int(digits)


def str_field(obj: str, key: str) -> Optional[str]:
    at = obj.find('"%s":"' % key)
    if at < 0:
        return None
    start = at + len(key) + 4
    end = obj.find('"', start)
    if end < 0:
        return None
    return obj[start:end]


def pairs_of(obj: str) -> List[Tuple[str, int]]:
    out: List[Tuple[str, int]] = []
    i, n = 0, len(obj)
    while i < n:
        q = obj.find('"', i)
        if q < 0:
            break
        q2 = obj.find('"', q + 1)
        if q2 < 0:
            break
        name = obj[q + 1:q2]
        colon = obj.find(":", q2)
        if colon < 0:
            break
        j = colon + 1
        digits = ""
        while j < n and obj[j].isdigit():
            digits += obj[j]
            j += 1
        if digits:
            out.append((name, int(digits)))
        i = j if j > q2 else q2 + 1
    return out


@pytest.fixture(scope="module")
def record_text() -> str:
    return _read(RECORD)


@pytest.fixture(scope="module")
def record_json(record_text: str):
    return json.loads(record_text)


def test_mirror_recovers_the_counts_from_the_real_record(record_text, record_json):
    counts = flat_object(record_text, "counts")
    assert counts is not None, "the record must carry a flat 'counts' object"
    assert int_field(counts, "refusals") == record_json["counts"]["refusals"]
    assert int_field(counts, "governance_refusals") == record_json["counts"]["governance_refusals"]
    assert int_field(counts, "declined_refusals") == record_json["counts"]["declined_refusals"]
    assert int_field(counts, "gate_events") == record_json["counts"]["gate_events"]
    assert int_field(counts, "approvals") == record_json["counts"]["approvals"]


def test_mirror_recovers_the_chain_identity(record_text, record_json):
    chain = flat_object(record_text, "chain")
    assert chain is not None, "the record must carry a flat 'chain' object"
    assert int_field(chain, "length") == record_json["chain"]["length"]
    assert str_field(chain, "head") == record_json["chain"]["head"]


def test_mirror_recovers_the_seal_commitment(record_text, record_json):
    seal = flat_object(record_text, "seal")
    assert seal is not None, "the record must carry a flat 'seal' object"
    assert str_field(seal, "commitment") == record_json["seal"]["commitment"]


def test_mirror_recovers_the_rule_and_reason_tallies(record_text, record_json):
    rules = flat_object(record_text, "enforcement_rules_fired")
    assert rules is not None, "the record must carry a flat 'enforcement_rules_fired' object"
    assert dict(pairs_of(rules)) == record_json["enforcement_rules_fired"]
    reasons = flat_object(record_text, "refusal_reasons")
    assert reasons is not None, "the record must carry a flat 'refusal_reasons' object"
    assert dict(pairs_of(reasons)) == record_json["refusal_reasons"]


def test_the_enforcement_really_fired_in_the_record_the_panel_reads(record_json):
    """The panel is only worth anything if the record it draws names the guard FIRING."""
    assert record_json["counts"]["governance_refusals"] >= 1, "the enforcement did not fire"
    fired = record_json["enforcement_rules_fired"]
    assert "hard_gate_drawdown" in fired and fired["hard_gate_drawdown"] >= 1
    assert "stop_always" in fired, "the stop-always rule must have fired"


def test_the_file_fingerprint_equals_the_file_sha256(record_text):
    """The panel hashes the bytes it reads; the record is ASCII, so its fingerprint is the file's
    own SHA-256. This is the precondition that makes the panel's fingerprint row honest."""
    record_text.encode("ascii")  # raises if the record is not pure ASCII
    with open(RECORD, "rb") as fh:
        raw = fh.read()
    assert hashlib.sha256(record_text.encode("utf-8")).hexdigest() == \
        hashlib.sha256(raw).hexdigest(), (
        "the panel's UTF-8 fingerprint must equal the file's own SHA-256")


# ------------------------------------------------------------------ the product doc


def test_doc_declares_the_evidence_boundary():
    low = _read(DOC).lower()
    assert "evidence boundary" in low, "the doc must carry an explicit evidence-boundary section"
    assert "not exercised" in low or "stub" in low, (
        "the boundary must name what is a stub / not exercised")


def test_doc_states_the_panel_is_read_only_with_no_order_path():
    low = _read(DOC).lower()
    assert "read-only" in low, "the doc must state the read-only boundary"
    assert "no order path" in low, "the doc must state outright that the panel has no order path"


def test_doc_states_the_panel_does_not_verify_the_record():
    low = _read(DOC).lower()
    assert "does not verify" in low, (
        "the doc must state that the panel does not verify the chain or the seal")
    assert "not the seal" in low, (
        "the doc must distinguish the file fingerprint from the record's seal")


def test_doc_states_the_not_measured_token_rule():
    low = _read(DOC).lower()
    assert "not measured" in low, "the doc must state the token contract"
    assert "never a fabricated" in low, (
        "the doc must state that an uncomputable value is never a fabricated zero")


def test_doc_carries_the_compile_line():
    text = _read(DOC)
    assert "0 errors, 0 warnings" in text, (
        "the doc must quote the compile's Result line verbatim")


def test_doc_has_a_may_use_and_may_not_use_list():
    low = _read(DOC).lower()
    assert "may use" in low, "the doc must carry a may-use list"
    assert "may not use" in low, "the doc must carry a may-not-use list"


def test_doc_names_the_market_gap_it_fills():
    low = _read(DOC).lower()
    assert "tier a" in low and "tier b" in low, "the doc must state the two tiers and the gap"
    assert "intersection" in low, "the doc must state the empty intersection it closes"


def test_doc_makes_no_performance_claim():
    problems = ca.audit_file(DOC)
    assert problems == [], problems
    hits = claim_word_hits(_read(DOC), FORBIDDEN_CLAIM_WORDS)
    assert hits == [], "the doc asserts forbidden claim word(s): %r" % hits


def test_doc_uses_no_superlative_degree_feature_word():
    hits = claim_word_hits(_read(DOC), SUPERLATIVES)
    assert hits == [], "the marketplace forbids superlative feature words; found %r" % hits


def test_doc_declares_what_this_unit_did_not_do():
    low = _read(DOC).lower()
    assert "no live account" in low or "not traded" in low or "never traded" in low, (
        "the boundary must state that no live account was traded")
    assert "not attached to a chart" in low or "not run" in low, (
        "the boundary must state the panel was not attached to a chart or run")
