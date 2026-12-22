"""
TDD contract for the MQL5 end-to-end gate (harness/mql5_e2e.py).

The gate answers, per EA, in this order:
  1. discover  — every non-template .mq5, via harness.parity.discover_eas (never a list)
  2. compile   — through an INJECTABLE compiler; the default shells out to
                 ~/knowledge/mt5-install/compile_mql5.sh under a hard timeout
  3. artifact  — exit 0 is NOT enough: a .ex5 must exist on disk afterwards
  4. parity    — the harness.parity.check_ea conformance gate
  5. report    — per-EA passed / failed / skipped

WHY THE COMPILER IS INJECTABLE: the real toolchain is Wine + MetaEditor, and a wedged Wine
prefix makes `winepath` HANG rather than fail. A suite that shelled out to it would be
non-deterministic and could stall a whole wave. So the gate takes a `compiler` callable and
every test here injects one: the suite needs NO Wine and NO network. The one test that
touches the real toolchain is opt-in via MQL5_E2E_REAL_COMPILE=1.

Every fixture file is written inside a `with` block: pytest.ini sets `filterwarnings = error`,
so a leaked file handle (ResourceWarning) fails the suite on purpose.
"""
from __future__ import annotations

import hashlib
import os
import tempfile

import pytest

from harness.mql5_e2e import (
    COMPILE_SCRIPT,
    CompileResult,
    check_one,
    default_compiler,
    load_installed_env,
    reference_limits_for,
    report,
    run_all,
)

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MQL5_DIR = os.path.join(REPO_ROOT, "mql5")
RISK_GOVERNOR = os.path.join(MQL5_DIR, "Apex_RiskGovernor.mq5")

# A minimal EA that satisfies every name in REQUIRED_INVARIANTS / REQUIRED_HANDLERS.
CLEAN_EA = """#property strict
// INVARIANT: risk-limits-inputs
// INVARIANT: no-martingale
// INVARIANT: risk-gate
// INVARIANT: stop-always
// INVARIANT: no-fabricated-metrics
// INVARIANT: deinit-cleanup
// INVARIANT: provenance
// BOOK-REF: mql5 p1169 6.4 Creating Expert Advisors
int OnInit(){return 0;}
void OnTick(){}
void OnDeinit(const int reason){}
"""


def _write(directory, name, content):
    path = os.path.join(directory, name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(content)
    return path


def _write_stub(directory, name, exit_code=0, write_ex5=False, sleep=0.0, echo=""):
    """A stand-in for compile_mql5.sh: exits `exit_code`, optionally drops a .ex5."""
    body = "#!/usr/bin/env bash\nset -u\nsrc=\"$1\"\n"
    if sleep:
        body += "sleep %s\n" % sleep
    if echo:
        body += "echo %s\n" % echo
    if write_ex5:
        body += "printf 'stub-binary' > \"${src%.mq5}.ex5\"\n"
    body += "exit %d\n" % exit_code
    path = os.path.join(directory, name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(body)
    os.chmod(path, 0o755)
    return path


def _ex5_for(ea_path):
    return (ea_path[:-4] + ".ex5") if ea_path.endswith(".mq5") else (ea_path + ".ex5")


def _fake_compiler(exit_code=0, produce_ex5=True, log="fake compile", timed_out=False):
    """A compiler callable matching the gate's `compiler(ea_path, timeout)` contract."""
    def _compile(ea_path, timeout):
        ex5 = _ex5_for(ea_path)
        if produce_ex5:
            with open(ex5, "w", encoding="utf-8") as fh:
                fh.write("fake-binary")
        return CompileResult(ea=ea_path, returncode=exit_code, ex5_path=ex5,
                             ex5_exists=produce_ex5, log=log, timed_out=timed_out)
    return _compile


# ------------------------------------------------------- requirement 3: the .ex5 artifact


def test_compile_zero_exit_without_an_ex5_on_disk_is_a_failure():
    """The anti-fabrication rule: a zero exit code is not proof a compile happened."""
    with tempfile.TemporaryDirectory() as d:
        ea = _write(d, "Some_EA.mq5", CLEAN_EA)
        stub = _write_stub(d, "lies.sh", exit_code=0, write_ex5=False)
        res = default_compiler(ea, script=stub)
        assert res.returncode == 0
        assert res.ex5_exists is False
        assert res.ok is False


def test_compile_zero_exit_with_an_ex5_on_disk_is_a_success():
    with tempfile.TemporaryDirectory() as d:
        ea = _write(d, "Some_EA.mq5", CLEAN_EA)
        stub = _write_stub(d, "good.sh", exit_code=0, write_ex5=True)
        res = default_compiler(ea, script=stub)
        assert res.ok is True
        assert res.ex5_path == os.path.join(d, "Some_EA.ex5")
        assert os.path.exists(res.ex5_path)


def test_compile_nonzero_exit_is_a_failure_even_when_an_ex5_exists():
    """A .ex5 beside a failed compile must not be trusted."""
    with tempfile.TemporaryDirectory() as d:
        ea = _write(d, "Some_EA.mq5", CLEAN_EA)
        stub = _write_stub(d, "half.sh", exit_code=1, write_ex5=True)
        res = default_compiler(ea, script=stub)
        assert res.returncode == 1
        assert res.ok is False


def test_a_stale_ex5_from_a_previous_run_is_not_counted_as_a_success():
    """A leftover .ex5 must be cleared before the run, or a lying compiler inherits it."""
    with tempfile.TemporaryDirectory() as d:
        ea = _write(d, "Some_EA.mq5", CLEAN_EA)
        with open(_ex5_for(ea), "w", encoding="utf-8") as fh:
            fh.write("stale artifact from an earlier wave")
        stub = _write_stub(d, "lies.sh", exit_code=0, write_ex5=False)
        res = default_compiler(ea, script=stub)
        assert res.ok is False
        assert res.ex5_exists is False


def test_a_hung_compiler_times_out_instead_of_hanging_the_run():
    """A wedged Wine prefix hangs `winepath`; the gate must cut it off, not block."""
    with tempfile.TemporaryDirectory() as d:
        ea = _write(d, "Some_EA.mq5", CLEAN_EA)
        stub = _write_stub(d, "hangs.sh", exit_code=0, sleep=10)
        res = default_compiler(ea, timeout=0.5, script=stub)
        assert res.timed_out is True
        assert res.ok is False


def test_default_compiler_captures_the_script_log_text():
    with tempfile.TemporaryDirectory() as d:
        ea = _write(d, "Some_EA.mq5", CLEAN_EA)
        stub = _write_stub(d, "noisy.sh", exit_code=0, write_ex5=True,
                           echo='"MetaEditor: 0 errors, 0 warnings"')
        res = default_compiler(ea, script=stub)
        assert "0 errors" in res.log


def test_default_compiler_reports_a_missing_script_without_raising():
    with tempfile.TemporaryDirectory() as d:
        ea = _write(d, "Some_EA.mq5", CLEAN_EA)
        res = default_compiler(ea, script=os.path.join(d, "does-not-exist.sh"))
        assert res.ok is False
        assert res.error


# ------------------------------------------------------------- env-file handling


def test_installed_env_parsing_keeps_paths_that_contain_spaces():
    """INSTALLED.env stores unquoted values like '<HOME>/Applications/MetaTrader 5.app'.
    Shell-sourcing splits at the first space; the parser must not."""
    with tempfile.TemporaryDirectory() as d:
        envf = _write(
            d, "INSTALLED.env",
            "MT5_APP=/Users/x/Applications/MetaTrader 5.app\n"
            "MT5_PREFIX=/Users/x/Library/Application Support/net.metaquotes.wine.metatrader5\n"
            "MT5_METAEDITOR=/Users/x/Program Files/MetaTrader 5/metaeditor64.exe\n")
        env = load_installed_env(envf)
        assert env["MT5_APP"] == "/Users/x/Applications/MetaTrader 5.app"
        assert env["MT5_PREFIX"].endswith("net.metaquotes.wine.metatrader5")
        assert env["MT5_METAEDITOR"] == "/Users/x/Program Files/MetaTrader 5/metaeditor64.exe"


def test_installed_env_parsing_tolerates_a_missing_file():
    with tempfile.TemporaryDirectory() as d:
        assert load_installed_env(os.path.join(d, "nope.env")) == {}


def test_default_compiler_hands_the_script_a_shell_safe_environment():
    """compile_mql5.sh runs under `set -u` and reads MT5_* after sourcing a file that
    cannot set them. The gate must supply a usable environment (merged over os.environ so
    PATH survives), or the script dies with 'unbound variable'."""
    with tempfile.TemporaryDirectory() as d:
        ea = _write(d, "Some_EA.mq5", CLEAN_EA)
        envf = _write(d, "INSTALLED.env", "MT5_WINE_BIN=/Users/x/MetaTrader 5.app/wine\n")
        stub = os.path.join(d, "needs_env.sh")
        with open(stub, "w", encoding="utf-8") as fh:
            fh.write('#!/usr/bin/env bash\nset -u\n: "${MT5_WINE_BIN:?unbound}"\n'
                     'command -v bash >/dev/null || exit 3\n'
                     'printf x > "${1%.mq5}.ex5"\nexit 0\n')
        os.chmod(stub, 0o755)
        res = default_compiler(ea, script=stub, env_file=envf)
        assert res.ok is True, res.log


# ----------------------------------------------------- requirements 2+4: the gate itself


def test_check_one_passes_a_clean_ea_when_the_compiler_succeeds():
    with tempfile.TemporaryDirectory() as d:
        ea = _write(d, "Good_EA.mq5", CLEAN_EA)
        chk = check_one(ea, compiler=_fake_compiler(exit_code=0, produce_ex5=True))
        assert chk.ok is True
        assert chk.parity_issues == []
        assert chk.skipped is None


def test_check_one_rejects_an_ea_that_breaks_a_parity_invariant():
    """A copy with a required INVARIANT marker removed must fail the gate even though the
    compiler reports success — this is the invariant the harness exists to catch."""
    with tempfile.TemporaryDirectory() as d:
        broken = CLEAN_EA.replace("// INVARIANT: stop-always\n", "")
        ea = _write(d, "Broken_EA.mq5", broken)
        chk = check_one(ea, compiler=_fake_compiler(exit_code=0, produce_ex5=True))
        assert chk.ok is False
        assert any("stop-always" in issue for issue in chk.parity_issues)


def test_check_one_fails_when_the_compiler_reports_failure():
    """The compiler is the gate's first gate: a reported failure must fail the EA."""
    with tempfile.TemporaryDirectory() as d:
        ea = _write(d, "Good_EA.mq5", CLEAN_EA)
        chk = check_one(ea, compiler=_fake_compiler(exit_code=1, produce_ex5=False))
        assert chk.ok is False
        assert chk.compile.ok is False
        assert chk.compile.returncode == 1


def test_check_one_fails_when_the_compiler_times_out():
    with tempfile.TemporaryDirectory() as d:
        ea = _write(d, "Good_EA.mq5", CLEAN_EA)
        chk = check_one(ea, compiler=_fake_compiler(timed_out=True, produce_ex5=False))
        assert chk.ok is False


def test_a_compile_failure_does_not_mask_a_parity_failure():
    """Both gates are reported, not short-circuited: a broken EA that also fails to compile
    has two independent problems."""
    with tempfile.TemporaryDirectory() as d:
        broken = CLEAN_EA.replace("// INVARIANT: risk-gate\n", "")
        ea = _write(d, "Broken_EA.mq5", broken)
        chk = check_one(ea, compiler=_fake_compiler(exit_code=1, produce_ex5=False))
        assert chk.ok is False
        assert chk.compile.ok is False
        assert any("risk-gate" in issue for issue in chk.parity_issues)


def test_check_one_skips_a_missing_ea_without_crashing():
    with tempfile.TemporaryDirectory() as d:
        chk = check_one(os.path.join(d, "Nope_EA.mq5"),
                        compiler=_fake_compiler(exit_code=0, produce_ex5=True))
        assert chk.skipped is not None
        assert chk.ok is False


def test_a_wide_risk_cap_is_reported_as_a_parity_failure_not_a_crash():
    """check_ea raises RiskLimitMismatch; the gate must record it, not propagate it."""
    with tempfile.TemporaryDirectory() as d:
        wide = CLEAN_EA.replace(
            "// BOOK-REF: mql5 p1169 6.4 Creating Expert Advisors\n",
            "input double InpMaxRiskPerTrade = 0.50;\n"
            "// BOOK-REF: mql5 p1169 6.4 Creating Expert Advisors\n")
        ea = _write(d, "Wide_EA.mq5", wide)
        chk = check_one(ea, compiler=_fake_compiler(exit_code=0, produce_ex5=True),
                        parity_limits={"max_risk_per_trade": 0.01})
        assert chk.ok is False
        assert chk.parity_error is not None
        assert "0.5" in chk.parity_error


# --------------------------------------------------------------- requirement 1: discovery


def test_run_all_uses_discovery_so_new_eas_are_covered_without_editing_the_test():
    with tempfile.TemporaryDirectory() as d:
        _write(d, "A_EA.mq5", CLEAN_EA)
        _write(d, "B_EA.mq5", CLEAN_EA)
        _write(d, "_TEMPLATE.mq5", CLEAN_EA)          # excluded by discover_eas
        checks = run_all(d, compiler=_fake_compiler(exit_code=0, produce_ex5=True))
        names = sorted(os.path.basename(c.ea) for c in checks)
        assert names == ["A_EA.mq5", "B_EA.mq5"]


# --------------------------------------------------------------- requirement 5: report


def test_report_separates_passed_failed_and_skipped():
    with tempfile.TemporaryDirectory() as d:
        good = _write(d, "Good_EA.mq5", CLEAN_EA)
        bad = _write(d, "Bad_EA.mq5", CLEAN_EA.replace("// INVARIANT: risk-gate\n", ""))
        comp = _fake_compiler(exit_code=0, produce_ex5=True)
        checks = [
            check_one(good, compiler=comp),
            check_one(bad, compiler=comp),
            check_one(os.path.join(d, "Gone_EA.mq5"), compiler=comp),
        ]
        text = report(checks)
        assert "PASS" in text and "FAIL" in text and "SKIP" in text
        for name in ("Good_EA.mq5", "Bad_EA.mq5", "Gone_EA.mq5"):
            assert name in text
        assert "passed=1" in text
        assert "failed=1" in text
        assert "skipped=1" in text


# --------------------------------------------------------------- mutation proof (6.5)


def test_mutation_on_a_copy_of_the_shipped_ea_is_caught_and_the_original_is_untouched():
    """WAVE_BRIEF 6.5: break an invariant in a TEMP COPY, watch the gate fail, and prove
    the real source never changed."""
    if not os.path.exists(RISK_GOVERNOR):
        pytest.skip("no shipped EA yet")
    with open(RISK_GOVERNOR, "rb") as fh:
        original = fh.read()
    before = hashlib.sha256(original).hexdigest()

    with tempfile.TemporaryDirectory() as d:
        copy = os.path.join(d, "Risk_Governor.mq5")
        with open(copy, "wb") as fh:
            fh.write(original.replace(b"// INVARIANT: stop-always",
                                      b"// mutated: stop-always"))
        chk = check_one(copy, compiler=_fake_compiler(exit_code=0, produce_ex5=True))
        assert chk.ok is False
        assert any("stop-always" in issue for issue in chk.parity_issues)

    with open(RISK_GOVERNOR, "rb") as fh:
        after = hashlib.sha256(fh.read()).hexdigest()
    assert after == before, "the real EA was modified — mutation must happen on a copy"


# --------------------------------------------------------------- real corpus (hermetic)


def test_reference_limits_for_reads_the_strategy_class_limits():
    """The risk-cap comparison must engage on a mapped EA, using the reference's own limits."""
    limits = reference_limits_for(RISK_GOVERNOR)
    assert limits is not None
    assert limits["max_risk_per_trade"] == 0.01


def test_reference_limits_for_returns_none_for_an_unmapped_ea():
    assert reference_limits_for("No_Such_Bot.mq5") is None


def test_the_shipped_ea_passes_the_full_gate_when_the_compiler_succeeds():
    """Discovery + parity + risk-cap comparison, end to end on the real source.

    Run on a TEMP COPY: the fake compiler writes a .ex5 beside its input, and a test must
    never leave build artifacts in the repo's mql5/ directory.
    """
    if not os.path.exists(RISK_GOVERNOR):
        pytest.skip("no shipped EA yet")
    with tempfile.TemporaryDirectory() as d:
        with open(RISK_GOVERNOR, "rb") as fh:
            original = fh.read()
        copy = os.path.join(d, "Risk_Governor.mq5")   # same basename keeps the reference map
        with open(copy, "wb") as fh:
            fh.write(original)
        chk = check_one(copy, compiler=_fake_compiler(exit_code=0, produce_ex5=True),
                        parity_limits=reference_limits_for(copy))
        assert chk.ok is True, "%s | %s" % (chk.parity_issues, chk.parity_error)


# --------------------------------------------------------------- real toolchain (opt-in)


@pytest.mark.integration
def test_real_metaeditor_compile_produces_an_ex5():
    """Opt-in: drives the real Wine + MetaEditor toolchain. BLOCKED while the Wine prefix
    is wedged (winepath hangs), so this never runs in the default suite."""
    if os.environ.get("MQL5_E2E_REAL_COMPILE") != "1":
        pytest.skip("set MQL5_E2E_REAL_COMPILE=1 to run the real Wine/MetaEditor compile")
    if not os.path.exists(COMPILE_SCRIPT):
        pytest.skip("compile_mql5.sh not installed")
    if not os.path.exists(RISK_GOVERNOR):
        pytest.skip("no shipped EA yet")
    res = default_compiler(RISK_GOVERNOR, timeout=600.0)
    print(res.log)
    assert res.ok, ("real compile failed: exit=%s ex5=%s timed_out=%s log=%s"
                    % (res.returncode, res.ex5_exists, res.timed_out, res.log))
