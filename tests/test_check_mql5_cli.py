"""
TDD contract for the check_mql5 CLI's single-file mode.

Found independently by FIVE wave agents, which makes it the highest-confidence defect of the run:
`main()` does `os.walk(root)`, and `os.walk` over a regular FILE yields nothing. So passing a
file path — the exact invocation the wave brief handed every agent — inspects zero files, prints
"checked=0 failed=0", and exits 0. A conformance gate that silently passes on a non-conformant
file is worse than no gate, because it reads as coverage.

These tests fail before the fix: they assert the file was actually inspected.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLI = os.path.join(REPO, "tools", "check_mql5.py")

# No INVARIANT markers, no BOOK-REF, no handlers, and a bare OrderSend. Must be rejected.
BAD_EA = "void OnTick(){ MqlTradeRequest r; MqlTradeResult s; OrderSend(r,s); }\n"


def _run(args):
    return subprocess.run([sys.executable, CLI] + list(args),
                          capture_output=True, text=True, cwd=REPO)


def test_a_file_path_argument_is_actually_checked(tmp_path):
    """The defect: a file path must inspect THAT file, not silently inspect nothing."""
    p = tmp_path / "Bad_EA.mq5"
    p.write_text(BAD_EA)
    r = _run([str(p)])
    assert "checked=1" in r.stdout, \
        "a file argument inspected nothing: %r" % r.stdout
    assert r.returncode != 0, \
        "a non-conformant file must exit non-zero, got %d" % r.returncode
    assert "FAIL" in r.stdout


def test_a_file_path_that_conforms_exits_zero_and_reports_one_checked(tmp_path):
    """The mirror case, so the fix cannot be 'always fail on a file path'."""
    good = tmp_path / "Good_EA.mq5"
    good.write_text(
        "#property strict\n"
        + "".join("// INVARIANT: %s\n" % i for i in (
            "risk-limits-inputs", "no-martingale", "risk-gate", "stop-always",
            "no-fabricated-metrics", "deinit-cleanup", "provenance"))
        + "// BOOK-REF: mql5 p1\n"
        + "int OnInit(){return 0;}\nvoid OnTick(){}\nvoid OnDeinit(const int r){}\n"
    )
    r = _run([str(good)])
    assert "checked=1" in r.stdout, r.stdout
    assert "failed=0" in r.stdout
    assert r.returncode == 0, r.stdout


def test_directory_mode_still_works_and_still_excludes_the_template():
    """The existing behaviour must survive the fix."""
    r = _run(["mql5"])
    assert "checked=" in r.stdout
    assert "_TEMPLATE" not in r.stdout, "the template must stay excluded"
    assert r.returncode == 0, "the shipped fleet should conform: %s" % r.stdout


# ------------------------------------------------------------------ MQL4-only identifiers
#
# The gate was blind to MQL4-only calls. `Apex_SessionBreak.mq5` shipped calling
# `TimeHour()` -- an MQL4 function that does not exist in MQL5 -- and passed THIS gate, then
# failed the real MetaEditor compile with `error 256: undeclared identifier 'TimeHour'`.
# A static MQL5 conformance gate that cannot see an MQL4-only call is not a gate: it reads as
# coverage while the artifact does not build. These tests pin the rule AND its exemption.
#
# The rule matches the BLANKED source (comments and string literals stripped, offsets kept),
# so a comment may still document the trap it guards against. Blanking is per-rule on purpose:
# an existing rule REQUIRES a trailing `//` comment to match, so blanking everything would
# silently disable it.
_INVARIANTS = ("risk-limits-inputs", "no-martingale", "risk-gate", "stop-always",
               "no-fabricated-metrics", "deinit-cleanup", "provenance")


def _ea(body: str) -> str:
    """A source satisfying every OTHER rule, with `body` inside OnTick."""
    return ("#property strict\n"
            + "".join("// INVARIANT: %s\n" % i for i in _INVARIANTS)
            + "// BOOK-REF: mql5 p1\n"
            + "int OnInit(){return 0;}\n"
            + "void OnDeinit(const int r){}\n"
            + "void OnTick(){ %s }\n" % body)


def test_an_mql4_only_datetime_call_in_code_is_rejected(tmp_path):
    p = tmp_path / "Mql4Call_EA.mq5"
    p.write_text(_ea("int h = TimeHour(TimeCurrent()); (void)h;"))
    r = _run([str(p)])
    assert "FAIL" in r.stdout, r.stdout
    assert r.returncode != 0, \
        "an MQL4-only call must fail an MQL5 gate: %s" % r.stdout


def test_naming_an_mql4_call_in_a_comment_is_not_a_violation(tmp_path):
    """Only CODE counts -- a comment must be able to document the trap it guards against."""
    p = tmp_path / "Mql4Comment_EA.mq5"
    p.write_text(_ea("// TimeHour( is MQL4-only; MQL5 needs TimeToStruct.\n int h = 0; (void)h;"))
    r = _run([str(p)])
    assert r.returncode == 0, "a comment must not trip the rule: %s" % r.stdout
    assert "failed=0" in r.stdout


def test_the_shipped_session_break_ea_uses_the_mql5_datetime_api():
    """The artifact that exposed the blind spot must satisfy it now -- in code."""
    path = os.path.join(REPO, "mql5", "Apex_SessionBreak.mq5")
    if not os.path.exists(path):
        import pytest
        pytest.skip("no shipped SessionBreak EA")
    with open(path, encoding="utf-8", errors="replace") as fh:
        src = fh.read()
    sys.path.insert(0, os.path.join(REPO, "tools"))
    from check_mql5 import _blank_noncode
    code = _blank_noncode(src)
    # ABSENCE, not presence. An earlier version of this test asserted only that TimeToStruct
    # appeared SOMEWHERE -- and it passed while the EA was broken, because an unrelated helper
    # already used it. The defect is the presence of an MQL4-only call in CODE, so assert that.
    assert not re.search(r"\bTimeHour\s*\(", code), \
        "TimeHour() is MQL4-only; in code it fails the real compile with error 256"
    assert re.search(r"TimeToStruct\s*\(", code) and "MqlDateTime" in code, \
        "the session clock must decode with the MQL5 datetime API"
    r = _run(["mql5"])
    assert r.returncode == 0, "the fleet must still conform: %s" % r.stdout
