"""
Static contract for the L3 drop-in audit header: ``mql5/include/AuditTrail.mqh``.

The header is a text artifact shipped into other people's EAs, so its contract is
checked statically — this repo has no MetaEditor in the default suite. Five things
are pinned, exactly the ones the drop-in promises:

  1. the file exists at its published path;
  2. it carries an include guard (so double-inclusion is safe);
  3. it declares both public functions with their exact signatures;
  4. the chain digest is a REAL hash call (CryptEncode / CRYPT_HASH_SHA256), never a
     fabricated or constant digest and never a concatenated counter;
  5. ``harness.include_lint.lint_mqh`` reports zero problems for it.

Assertions 4's "not a counter" half is structural: the record fed to the hash must
carry the PREVIOUS hash (chaining), which a counter cannot do. Comments are stripped
before the code-level checks, so a claim made only in a comment cannot satisfy them.
"""
from __future__ import annotations

import os
import re
from typing import List

from harness.include_lint import lint_mqh

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HEADER_PATH = os.path.join(REPO_ROOT, "mql5", "include", "AuditTrail.mqh")

_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
_LINE_COMMENT = re.compile(r"//[^\n]*")


def _read_source(path=HEADER_PATH):
    # type: (str) -> str
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def _code_only(source):
    # type: (str) -> str
    """Source with comments blanked out, so a comment cannot satisfy a code check."""
    source = _BLOCK_COMMENT.sub(" ", source)
    return _LINE_COMMENT.sub(" ", source)


def _func_body(source, name):
    # type: (str, str) -> str
    """Body of the first `name(...) { ... }` definition, or '' if not found."""
    match = re.search(
        r"\b%s\s*\([^;{}]*\)\s*\{" % re.escape(name), source
    )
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


# --------------------------------------------------------------------- (1) the file


def test_header_exists_at_its_published_path():
    assert os.path.isfile(HEADER_PATH), "missing drop-in header: %s" % HEADER_PATH


def test_header_is_not_empty():
    assert len(_read_source().strip()) > 200, "header looks like a placeholder"


# --------------------------------------------------------------------- (2) guard


def test_header_has_an_include_guard():
    code = _code_only(_read_source())
    assert "#ifndef" in code, "no #ifndef include guard"
    guard = re.search(r"#\s*ifndef\s+([A-Za-z_]\w*)", code)
    assert guard, "the #ifndef must name a guard macro"
    macro = guard.group(1)
    assert re.search(r"#\s*define\s+%s\b" % re.escape(macro), code), (
        "guard macro %s is never #define'd" % macro
    )
    assert re.search(r"#\s*endif\b", code), "the guard is never #endif'd"


# ------------------------------------------------------------- (3) both functions


def test_both_public_functions_are_declared():
    code = _code_only(_read_source())
    assert re.search(
        r"\bbool\s+AuditAppend\s*\(\s*const\s+string\s+event\s*,\s*const\s+string\s+detail\s*\)",
        code,
    ), "AuditAppend(const string, const string) -> bool is not declared"
    assert re.search(
        r"\bstring\s+AuditLastHash\s*\(\s*\)", code
    ), "AuditLastHash() -> string is not declared"


def test_public_functions_have_real_bodies():
    code = _code_only(_read_source())
    assert _func_body(code, "AuditAppend").strip(), "AuditAppend is a stub"
    assert _func_body(code, "AuditLastHash").strip(), "AuditLastHash is a stub"


# --------------------------------------------------------------------- (4) hash


def test_digest_is_computed_with_a_real_hash_call():
    code = _code_only(_read_source())
    assert "CryptEncode" in code, "no CryptEncode hash call in the code"
    assert "CRYPT_HASH_SHA256" in code, "CryptEncode is not asked for SHA-256"


def test_the_chain_links_the_previous_hash_not_a_counter():
    """A record fed to the hash must carry the PREVIOUS hash — chaining, not counting."""
    code = _code_only(_read_source())
    body = _func_body(code, "AuditAppend")
    assert re.search(r"\bprev\b\s*=\s*g_auditChainHash", body), (
        "AuditAppend does not read the running chain head"
    )
    assert "AuditCanonicalRecord(index, prev, event, detail)" in body, (
        "the hashed record does not include the previous hash (a counter could not chain)"
    )
    assert "g_auditChainHash  = digest" in body or "g_auditChainHash = digest" in body, (
        "the running chain head is never advanced to the new digest"
    )


def test_last_hash_returns_the_running_chain_head_not_a_literal():
    code = _code_only(_read_source())
    body = _func_body(code, "AuditLastHash")
    assert "return g_auditChainHash;" in body, (
        "AuditLastHash must return the running chain head"
    )
    assert 'return "' not in body, "AuditLastHash returns a fabricated constant digest"


# ------------------------------------------------------ file I/O + safety guards


def test_record_is_appended_through_fileopen_filewrite_fileclose():
    code = _code_only(_read_source())
    body = _func_body(code, "AuditAppend")
    for call in ("FileOpen(", "FileWrite(", "FileClose("):
        assert call in body, "%s is not used in AuditAppend" % call
    assert "SEEK_END" in body, "the log is not opened for append (no FileSeek to end)"


def test_empty_event_is_rejected():
    code = _code_only(_read_source())
    body = _func_body(code, "AuditAppend")
    assert re.search(r"StringLen\s*\(\s*event\s*\)\s*==\s*0", body), (
        "an empty event must be rejected"
    )
    # ...and the rejection must actually return before any write.
    reject = body.index("StringLen(event) == 0")
    assert body.index("FileWrite(") > reject, "the empty event is checked after the write"


def test_no_sleep_and_no_unbounded_loop():
    code = _code_only(_read_source())
    assert "Sleep(" not in code, "Sleep is forbidden in a drop-in header"
    assert not re.search(r"\bwhile\s*\(", code), "no unbounded while loop is allowed"


# ------------------------------------------------------------- book provenance


def test_carries_a_book_ref_citation():
    raw = _read_source()
    assert "BOOK-REF:" in raw, "the header states no provenance"
    assert "MQL5 Programming for Traders" in raw


def test_book_ref_cites_the_file_io_section_in_the_required_format():
    """The header is file I/O, so it must cite the file-I/O section (4.5.3), not DOM."""
    raw = _read_source()
    lines = [ln.strip() for ln in raw.splitlines()]
    book_refs = [ln for ln in lines if ln.startswith("// BOOK-REF:")]
    assert book_refs, "no single-line `// BOOK-REF: ...` provenance line"
    assert any(
        ln.startswith("// BOOK-REF: MQL5 Programming for Traders 4.5.3")
        and "p412" in ln
        for ln in book_refs
    ), "the file-I/O section (4.5.3 ... p412) is not cited: %r" % book_refs


def test_dom_ref_is_declared_not_applicable_rather_than_misapplied():
    """6.2.1 (Depth of Market, p1136) is irrelevant here; the header must say so."""
    raw = _read_source()
    assert "6.2.1" in raw and "p1136" in raw, (
        "the DOM section must be named so the omission is explicit, not silent"
    )
    assert "NOT APPLICABLE" in raw.upper(), (
        "the header must state the DOM section does not apply to it"
    )
    # It must not present the DOM section as its own BOOK-REF provenance.
    assert not re.search(r"// BOOK-REF:[^\n]*6\.2\.1", raw), (
        "the DOM section is cited as a BOOK-REF, but it does not apply to file I/O"
    )


# ------------------------------------------------------------- (5) the lint gate


def test_include_lint_reports_zero_problems():
    assert lint_mqh(HEADER_PATH) == []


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

    with tempfile.NamedTemporaryFile(
        "w", suffix=".mqh", delete=False, encoding="utf-8"
    ) as fh:
        fh.write(broken)
        tmp = fh.name
    try:
        problems = lint_mqh(tmp)  # type: List[str]
        assert problems, "the linter accepted a header with a magic entry price"
    finally:
        os.remove(tmp)
