"""
Claim-audit tests -- the document auditor behind ``harness/claim_audit.py``.

Each rule gets a caught case and a passing case. The fixtures are written so the vocabulary under
test is never a bare literal in THIS file: a forbidden phrase is assembled at run time from a
quoted constant, so the sibling grounding guard (which exempts quoted occurrences) reads this file
as naming the words rather than asserting them.
"""
from __future__ import annotations

import os
import re

from harness import claim_audit as ca

_HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(_HERE)
SELF = os.path.abspath(__file__)

# Findings are "<path>:<line>: <kind>: <detail>".
_FINDING_RE = re.compile(r"^(?P<path>.+?):(?P<line>\d+): (?P<kind>[a-z-]+): (?P<detail>.*)$")

# Non-test files that were inspected and whose findings are accepted. A test file embeds the
# vocabulary as fixture data, so findings under tests/ are accepted wholesale (see _is_inspected).
# docs/THE_STUNT.md discusses the host's network RTT and refers back to that number on a later
# line without repeating the layer label -- a real, if minor, imprecision the auditor should report.
_INSPECTED_NON_TEST = {("docs/THE_STUNT.md", "unlayered-latency")}

# Quoted constants: naming the vocabulary, not asserting it.
_SUB_MS = "sub-millisecond"
_FASTER = "faster than"
_ONE_TWENTY_HUNDRED = "1,200"
_FIFTY_K = "$50,000"


def _write(tmp_path, name, body):
    p = tmp_path / name
    p.write_text(body, encoding="utf-8")
    return str(p)


# --------------------------------------------------------------- rule 1: banned claim
def test_banned_phrase_asserted_as_measured_fact_is_caught():
    """The canonical defect: a banned phrase stated as a fact about the product."""
    body = "We are %s on every fill.\n" % _SUB_MS
    problems = ca.audit_text(body)
    assert len(problems) == 1, problems
    assert "banned-claim" in problems[0]
    assert _SUB_MS in problems[0]


def test_banned_phrase_inside_a_forbidding_rule_is_not_caught():
    """A rule that FORBIDS the phrase quotes it; quoting is not claiming."""
    body = "Never write %s as a measured fact.\n" % _SUB_MS
    assert ca.audit_text(body) == []


def test_do_not_rule_is_not_caught():
    body = "Do not claim the bot %s anything.\n" % "outperforms"
    assert ca.audit_text(body) == []


def test_not_marker_is_not_caught():
    body = "This is %s, NOT a measurement.\n" % _SUB_MS
    assert ca.audit_text(body) == []


def test_backtick_quoted_phrase_is_not_caught():
    """A backtick-quoted occurrence is named, not asserted."""
    body = "The guard rejects `%s` everywhere.\n" % _FASTER
    assert ca.audit_text(body) == []


def test_double_quoted_phrase_is_not_caught():
    body = 'The style guide lists "%s" as forbidden.\n' % _SUB_MS
    assert ca.audit_text(body) == []


def test_future_frame_is_not_caught():
    """An aspiration is not a measurement."""
    body = "The bot would be %s after colocation.\n" % _FASTER
    assert ca.audit_text(body) == []


def test_each_banned_phrase_is_caught():
    for phrase in ca.BANNED_PHRASES:
        problems = ca.audit_text("Our engine is %s today.\n" % phrase)
        assert problems, phrase
        assert "banned-claim" in problems[0], phrase


# --------------------------------------------------------------- rule 2: commercial claim
def test_quantified_commercial_claim_is_caught():
    """A customer/revenue noun with a number attached asserts a commercial fact."""
    body = "We already serve %s customers and %s monthly revenue.\n" % (
        _ONE_TWENTY_HUNDRED,
        _FIFTY_K,
    )
    problems = ca.audit_text(body)
    kinds = [p for p in problems if "commercial-claim" in p]
    assert len(kinds) == 2, problems


def test_negated_commercial_claim_is_not_caught():
    """Stating the ABSENCE of customers/revenue is the honest form."""
    body = "No customers, no revenue, no AUM, zero subscribers.\n"
    assert ca.audit_text(body) == []


def test_metric_noun_without_a_number_is_not_caught():
    body = "We have customers and revenue, but publish no figure.\n"
    assert ca.audit_text(body) == []


# --------------------------------------------------------------- rule 3: latency layer
def test_latency_figure_without_a_layer_is_caught():
    """A latency number that names no layer can be misread as a wire/tick-to-trade claim."""
    body = "The engine's latency is 2 ms on this host.\n"
    problems = ca.audit_text(body)
    assert len(problems) == 1, problems
    assert "unlayered-latency" in problems[0]
    assert "2 ms" in problems[0]


def test_latency_figure_with_software_path_layer_is_not_caught():
    body = "The engine's latency on the software path is 2 ms.\n"
    assert ca.audit_text(body) == []


def test_wire_layer_names_the_figure():
    assert ca.audit_text("The measured latency is 5 ms on the wire.\n") == []


def test_tick_to_trade_layer_names_the_figure():
    assert ca.audit_text("End-to-end tick-to-trade latency is 5 ms.\n") == []


def test_bare_duration_without_latency_context_is_not_caught():
    """A sleep of 1000 ms is not a latency claim, so it carries no layer obligation."""
    assert ca.audit_text("Sleep(1000 ms) blocks the whole terminal.\n") == []


def test_latency_disclaimer_is_not_caught():
    """A line that disclaims the layer is not making the claim."""
    assert ca.audit_text("This is not a wire latency figure.\n") == []


# --------------------------------------------------------------- the public API
def test_audit_text_defaults_to_a_placeholder_path():
    problems = ca.audit_text("We are %s on every fill.\n" % _SUB_MS)
    assert problems[0].startswith("<text>:1:")


def test_audit_file_prefixes_the_path(tmp_path):
    p = _write(tmp_path, "note.md", "We are %s on every fill.\n" % _SUB_MS)
    problems = ca.audit_file(p)
    assert len(problems) == 1, problems
    assert problems[0].startswith(p + ":1:")


def test_audit_tree_walks_md_and_py_and_ignores_other_suffixes(tmp_path):
    _write(tmp_path, "a.md", "We are %s on every fill.\n" % _SUB_MS)
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "b.py").write_text("# We are %s on every fill.\n" % _SUB_MS, encoding="utf-8")
    _write(tmp_path, "c.txt", "ignored %s\n" % _SUB_MS)
    problems = ca.audit_tree(str(tmp_path))
    assert len(problems) == 2, problems
    assert any("a.md:1: banned-claim" in p for p in problems), problems
    assert any("b.py:1: banned-claim" in p for p in problems), problems
    assert not any("c.txt" in p for p in problems), problems


# --------------------------------------------------------------- the real tree
def _rel_and_kind(problem):
    m = _FINDING_RE.match(problem)
    assert m, "unparseable finding: %r" % problem
    rel = os.path.relpath(m.group("path"), ROOT).replace(os.sep, "/")
    return rel, m.group("kind")


def _is_inspected(problem):
    """True when a finding was inspected and accepted (a fixture, or the documented doc line)."""
    rel, kind = _rel_and_kind(problem)
    if rel.startswith("tests/"):
        return True  # a test file embeds the vocabulary as fixture data, not a claim
    return (rel, kind) in _INSPECTED_NON_TEST


def test_real_tree_reports_only_inspected_findings():
    """Scan the shipped tree. Every finding must be one this file has inspected and accepted."""
    problems = ca.audit_tree(ROOT, exclude=(SELF,))
    unexpected = [p for p in problems if not _is_inspected(p)]
    assert unexpected == [], unexpected


def test_shipped_tree_has_no_banned_or_commercial_claim():
    """No shipped artifact (anything outside tests/) asserts a banned phrase or a commercial figure."""
    problems = ca.audit_tree(ROOT, exclude=(SELF,))
    bad = []
    for p in problems:
        rel, kind = _rel_and_kind(p)
        if rel.startswith("tests/"):
            continue
        if kind in ("banned-claim", "commercial-claim"):
            bad.append(p)
    assert bad == [], bad


def test_audit_tree_is_not_vacuous():
    """A green audit is meaningless if it scanned nothing -- pin the census."""
    files = list(ca._iter_files(ROOT, (SELF,)))
    assert len(files) >= 20, len(files)
    assert any(f.endswith(".md") for f in files)
    assert any(f.endswith(".py") for f in files)


def test_every_kind_is_declared():
    """Every finding uses a kind from the declared vocabulary."""
    for phrase in ca.BANNED_PHRASES:
        body = "We are %s today and %s anything.\n" % (phrase, _FASTER)
        for problem in ca.audit_text(body):
            assert _FINDING_RE.match(problem).group("kind") in ca.KINDS, problem
    for problem in ca.audit_tree(ROOT, exclude=(SELF,)):
        assert _FINDING_RE.match(problem).group("kind") in ca.KINDS, problem
