"""
Static contract for the L3 drop-in governance header: ``mql5/include/RiskGovernance.mqh``.

This header is PLUMBING an EA author imports. It does exactly two things and nothing else:

  * the PUBLICATION GATE — it REFUSES to publish a Strategy-Tester report that is missing any
    required statistic (information ratio, PBO, MinBTL years, cost sweep). A statistic that was
    not measured is a REFUSAL, never a pass and never ``0.0``;
  * the CONCENTRATION / BOUNDARY-ARTIFACT DETECTOR — it FLAGS a report whose largest winner was
    closed by the tester boundary (MT5's ``end of test``), i.e. an un-exited position, not a trade
    the strategy itself closed.

It is not a signal, not a strategy, and contains no AI. It decides nothing about markets; it
decides whether a report may be published as evidence.

There is no MetaEditor in this repo's default suite, so the header's contract is checked
STATICALLY, straight out of its source text. Pinned here:

  1. the file exists at its published drop-in path and is non-trivial;
  2. it carries a LIVE include guard (#ifndef / #define / #endif);
  3. it declares the two gate entry points with their exact signatures;
  4. it declares the boundary detector and the boundary-comment classifier;
  5. ``None``-means-NOT-MEASURED is structural: a statistic carries an explicit ``measured`` flag,
     the gate refuses when it is false, and the concentration statistic returns ``measured=false``
     (rather than ``0.0``) when the realised book has no winner;
  6. a refusal is NEVER silent: the gate returns the NAME of the statistic that was not measured;
  7. the detector recognises MT5's boundary comment verbatim;
  8. it makes NO performance claim: the forbidden claim vocabulary is absent and it says it is
     plumbing;
  9. it states its EVIDENCE BOUNDARY explicitly;
 10. no ``Sleep(`` and no unbounded loop;
 11. ``harness.include_lint.lint_mqh`` reports zero problems for it;
 12. it carries a ``// BOOK-REF:`` provenance line.

The source checks are pure functions over text, so their failure paths are exercised on synthetic
fixtures rather than only on the live file.

Run: pytest tests/test_risk_governance_include.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import os
import re
from typing import List

from harness.include_lint import lint_mqh

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HEADER_PATH = os.path.join(REPO_ROOT, "mql5", "include", "RiskGovernance.mqh")

# The exact provenance line the header must carry: the string case-fold + trim section, which is
# the one platform API the boundary-comment detector actually uses.
BOOK_REF_LINE = (
    "// BOOK-REF: MQL5 Programming for Traders "
    "4.2.4 Changing the character case and trimming spaces p316"
)

# MT5's boundary marker, verbatim. A deal carrying it was closed by the TESTER, not the strategy.
BOUNDARY_COMMENT = "end of test"

# Claim vocabulary that must NOT appear in governance plumbing. Kept lowercase for the scan.
FORBIDDEN_CLAIMS = (
    "outperforms", "outperform", "institutional-grade", "institutional grade",
    "ai-driven", "ai driven", "latency", "guaranteed", "risk-free", "beat the market",
)

_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
_LINE_COMMENT = re.compile(r"//[^\n]*")


def _read(path=HEADER_PATH):
    # type: (str) -> str
    """Header source, or '' when the file is absent.

    Returning '' (rather than raising) keeps a missing header an ASSERTION failure — a behavioural
    RED — instead of a collection-time IOError, exactly as the brief requires.
    """
    if not os.path.isfile(path):
        return ""
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        return fh.read()


def _code_only(source):
    # type: (str) -> str
    """Source with comments blanked out, so a claim made only in a comment cannot satisfy a check."""
    source = _BLOCK_COMMENT.sub(" ", source)
    return _LINE_COMMENT.sub(" ", source)


def _func_body(source, name):
    # type: (str, str) -> str
    """Body of the first ``name(...) { ... }`` definition, or '' if not found."""
    match = re.search(r"\b%s\s*\([^;{}]*\)\s*\{" % re.escape(name), source)
    if not match:
        return ""
    depth = 0
    for i in range(match.end() - 1, len(source)):
        ch = source[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return source[match.end():i]
    return ""


def has_include_guard(src):
    # type: (str) -> bool
    """True if the source opens an include guard (#ifndef + #define) and closes it (#endif)."""
    code = _code_only(src)
    if "#ifndef" not in code or "#define" not in code:
        return False
    return re.search(r"(?m)^\s*#endif\b", code) is not None


# --------------------------------------------------------------------------- (1) the file


def test_header_exists_at_its_published_path():
    assert os.path.isfile(HEADER_PATH), (
        "missing drop-in header: %s" % HEADER_PATH)


def test_header_is_not_empty():
    assert len(_read().strip()) > 200, "RiskGovernance.mqh looks like a placeholder"


# --------------------------------------------------------------------------- (2) guard


def test_header_has_a_live_include_guard():
    code = _code_only(_read())
    assert "#ifndef" in code, "no #ifndef include guard"
    guard = re.search(r"#\s*ifndef\s+([A-Za-z_]\w*)", code)
    assert guard, "the #ifndef must name a guard macro"
    macro = guard.group(1)
    assert re.search(r"#\s*define\s+%s\b" % re.escape(macro), code), (
        "guard macro %s is never #define'd" % macro)
    assert re.search(r"(?m)^\s*#endif\b", code), "the guard is never #endif'd"


# ------------------------------------------------------------------- (3) gate entry points


def test_gate_entry_points_are_declared():
    code = _code_only(_read())
    assert re.search(
        r"\bbool\s+RiskGovMayPublish\s*\(\s*const\s+RiskGovReport\s*&\s*report\s*\)", code), (
        "RiskGovMayPublish(const RiskGovReport &) -> bool is not declared")
    assert re.search(
        r"\bstring\s+RiskGovGateReason\s*\(\s*const\s+RiskGovReport\s*&\s*report\s*\)", code), (
        "RiskGovGateReason(const RiskGovReport &) -> string is not declared")


def test_gate_entry_points_have_real_bodies():
    code = _code_only(_read())
    assert _func_body(code, "RiskGovMayPublish").strip(), "RiskGovMayPublish is a stub"
    assert _func_body(code, "RiskGovGateReason").strip(), "RiskGovGateReason is a stub"


# ------------------------------------------------------------------- (4) the detector


def test_boundary_detector_is_declared():
    code = _code_only(_read())
    assert re.search(
        r"\bbool\s+RiskGovTopWinnerIsCarried\s*\(\s*const\s+RiskGovReport\s*&\s*report\s*\)", code), (
        "RiskGovTopWinnerIsCarried(const RiskGovReport &) -> bool is not declared")
    assert re.search(
        r"\bbool\s+RiskGovIsBoundaryComment\s*\(\s*const\s+string\s+comment\s*\)", code), (
        "RiskGovIsBoundaryComment(const string) -> bool is not declared")


def test_boundary_detector_has_real_bodies():
    code = _code_only(_read())
    assert _func_body(code, "RiskGovTopWinnerIsCarried").strip(), "detector is a stub"
    assert _func_body(code, "RiskGovIsBoundaryComment").strip(), "classifier is a stub"


# --------------------------------------------- (5) None means NOT MEASURED, never 0.0


def test_a_statistic_carries_an_explicit_measured_flag():
    code = _code_only(_read())
    assert re.search(r"\bstruct\s+RiskGovStat\b", code), "no RiskGovStat struct"
    assert re.search(r"\bbool\s+measured\s*;", code), (
        "RiskGovStat must carry an explicit `bool measured` flag")
    assert re.search(r"\bdouble\s+value\s*;", code), "RiskGovStat must carry the `double value`"


def test_the_gate_refuses_when_a_required_statistic_is_not_measured():
    code = _code_only(_read())
    body = _func_body(code, "RiskGovGateReason")
    for field in ("information_ratio", "pbo", "min_btl_years", "cost_bps"):
        assert re.search(r"!\s*report\.%s\.measured" % re.escape(field), body), (
            "the gate does not refuse when %s is NOT MEASURED" % field)


def test_concentration_is_not_measured_rather_than_zero_when_there_is_no_realised_winner():
    code = _code_only(_read())
    body = _func_body(code, "RiskGovConcentration")
    assert "measured = false" in body, (
        "RiskGovConcentration must return measured=false when the realised book has no winner")
    assert "return stat;" in body, (
        "RiskGovConcentration must return BEFORE dividing when there is no realised winner")


def test_may_publish_is_true_only_when_the_reason_is_empty():
    code = _code_only(_read())
    body = _func_body(code, "RiskGovMayPublish")
    assert re.search(r"StringLen\s*\(\s*RiskGovGateReason\s*\(", body), (
        "RiskGovMayPublish must be driven by the gate reason, not a second opinion")


# --------------------------------------------------------- (6) refusals are named


def test_refusal_reasons_are_named_constants():
    code = _code_only(_read())
    for name in ("RISKGOV_REFUSED_IR", "RISKGOV_REFUSED_PBO",
                 "RISKGOV_REFUSED_MINBTL", "RISKGOV_REFUSED_COST"):
        m = re.search(r"#\s*define\s+%s\s+(\"[^\"]*\")" % re.escape(name), code)
        assert m, "refusal reason %s is not a named string constant" % name
        assert m.group(1) != '""', "refusal reason %s is empty" % name
    # The "publishable" sentinel is the empty string, by construction.
    assert re.search(r'#\s*define\s+RISKGOV_OK\s+""', code), (
        "RISKGOV_OK must be the empty string (the only non-refusal)")


# --------------------------------------------------------- (7) the boundary marker


def test_the_boundary_comment_is_mt5s_marker_verbatim():
    code = _code_only(_read())
    assert re.search(
        r'#\s*define\s+RISKGOV_BOUNDARY_COMMENT\s+"%s"' % re.escape(BOUNDARY_COMMENT), code), (
        "the header must define the boundary marker as %r" % BOUNDARY_COMMENT)


def test_the_classifier_case_folds_and_trims_before_comparing():
    code = _code_only(_read())
    body = _func_body(code, "RiskGovIsBoundaryComment")
    assert "StringToLower(" in body, "the classifier must case-fold the comment"
    assert "StringTrimLeft(" in body and "StringTrimRight(" in body, (
        "the classifier must trim the comment before comparing")
    assert "RISKGOV_BOUNDARY_COMMENT" in body, (
        "the classifier must compare against the boundary marker macro")


# --------------------------------------------------------- (8) no performance claim


def test_header_makes_no_performance_claim():
    src = _read()
    low = src.lower()
    for token in FORBIDDEN_CLAIMS:
        assert token not in low, "forbidden performance-claim token present: %r" % token


def test_header_says_it_is_plumbing_and_not_a_signal():
    low = _read().lower()
    assert "plumbing" in low, "the header must describe itself as plumbing"
    assert "not a signal" in low, "the header must state it is not a signal"


# --------------------------------------------------------- (9) evidence boundary


def test_header_states_its_evidence_boundary():
    src = _read()
    assert "EVIDENCE BOUNDARY" in src.upper(), (
        "the header must declare its evidence boundary explicitly")


# --------------------------------------------------------- (10) safety


def test_header_has_no_sleep_and_no_unbounded_loop():
    src = _read()
    assert src.strip(), "empty header cannot be checked"
    code = _code_only(src)
    assert "Sleep(" not in code, "Sleep is forbidden in a drop-in header"
    assert not re.search(r"\bwhile\s*\(\s*true\s*\)|\bfor\s*\(\s*;\s*;\s*\)", code), (
        "no unbounded loop is allowed in a drop-in header")


# --------------------------------------------------------- (11) the lint gate


def test_include_lint_reports_zero_problems():
    assert os.path.isfile(HEADER_PATH), "missing header: %s" % HEADER_PATH
    problems = lint_mqh(HEADER_PATH)  # type: List[str]
    assert problems == [], (
        "harness.include_lint.lint_mqh must return zero problems; got %r" % problems)


def test_the_lint_gate_is_not_vacuous():
    """The gate must be able to fail: a deliberately broken header is flagged."""
    broken = (
        "#ifndef BROKEN_MQH\n"
        "#define BROKEN_MQH\n"
        "double Entry()\n"
        "{\n"
        "   double entryPrice = 1.23456;\n"
        "   return entryPrice;\n"
        "}\n"
        "#endif\n"
    )
    import tempfile

    with tempfile.NamedTemporaryFile("w", suffix=".mqh", delete=False, encoding="utf-8") as fh:
        fh.write(broken)
        tmp = fh.name
    try:
        problems = lint_mqh(tmp)  # type: List[str]
        assert problems, "the linter accepted a header with a magic entry price"
    finally:
        os.remove(tmp)


# --------------------------------------------------------- (12) provenance


def test_header_carries_a_book_ref_citation():
    src = _read()
    assert "BOOK-REF:" in src, "the header states no provenance"
    assert "MQL5 Programming for Traders" in src
    assert BOOK_REF_LINE in src, (
        "the header must cite the string case-fold + trim section it actually uses: %r"
        % BOOK_REF_LINE)


# --------------------------------------------------------- synthetic fixtures (RED paths)


GUARDLESS = "void Init()\n{\n   return;\n}\n"
IFNDEF_GUARDED = "#ifndef X_MQH\n#define X_MQH\n\nint x()\n{\n   return 1;\n}\n\n#endif\n"
GUARD_ONLY_IN_COMMENT = "// #ifndef X_MQH is missing on purpose\n\nint x()\n{\n   return 1;\n}\n"


def test_guard_check_flags_a_guardless_header():
    assert has_include_guard(GUARDLESS) is False


def test_guard_check_accepts_a_real_guard():
    assert has_include_guard(IFNDEF_GUARDED) is True


def test_a_guard_mentioned_only_in_a_comment_does_not_count():
    assert has_include_guard(GUARD_ONLY_IN_COMMENT) is False, (
        "a guard inside a comment is not live code; it must not satisfy the guard check")
