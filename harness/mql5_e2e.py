"""
MQL5 end-to-end gate: discover -> compile -> prove a .ex5 exists -> parity -> report.

WHAT THIS ADDS OVER THE EXISTING GATES
  * harness/parity.py checks .mq5 *source*; it explicitly does not compile.
  * tools/check_mql5.py is the same static scan from the command line.
Neither ever asks the compiler to run. This module closes that gap: it drives MetaEditor
(through the bundled Wine) and refuses to call an EA good on an exit code alone — a .ex5
must exist on disk afterwards. That is the exact lie ("exit 0, so it compiled") this gate
exists to catch.

THE COMPILER IS INJECTABLE, ON PURPOSE
  The real toolchain is Wine + MetaEditor. A wedged Wine prefix makes `winepath` HANG
  instead of failing, which would stall a whole parallel wave. So the gate takes a
  `compiler` callable:

      compiler(ea_path, timeout) -> CompileResult

  `default_compiler` shells out to compile_mql5.sh under a hard subprocess timeout and
  kills the process group on expiry, so no call can hang a run. Tests inject a fake
  compiler and need no Wine at all.

PER-EA STATUS: passed / failed / skipped, with the reason. `report()` renders it.

Python 3.9-compatible annotations (typing.*, never `X | None`).
"""
from __future__ import annotations

import importlib
import os
import signal
import subprocess
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

from harness.parity import ParityError, check_ea, discover_eas, reference_for

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MQL5_DIR = os.path.join(REPO_ROOT, "mql5")

COMPILE_SCRIPT = os.path.expanduser("~/knowledge/mt5-install/compile_mql5.sh")
INSTALLED_ENV = os.path.expanduser("~/knowledge/mt5-install/INSTALLED.env")

# Hard ceiling for one compile. The real MetaEditor compile of a small EA takes seconds;
# anything past this is a wedged Wine, not a slow compile.
DEFAULT_COMPILE_TIMEOUT = 120.0


# --------------------------------------------------------------------------- env file


def load_installed_env(path: str = INSTALLED_ENV) -> Dict[str, str]:
    """Parse INSTALLED.env into a dict WITHOUT shelling out.

    The file stores unquoted values that contain spaces, e.g.

        MT5_WINE_BIN=/Users/x/Applications/MetaTrader 5.app/.../wine

    `source`-ing that in bash splits the assignment at the first space and tries to run the
    tail as a command, leaving MT5_WINE_BIN unset; compile_mql5.sh then dies under `set -u`
    with "MT5_WINE_BIN: unbound variable". Splitting on the FIRST '=' and keeping the whole
    remainder is what the installer intended. Missing file -> {} (never raises).
    """
    env: Dict[str, str] = {}
    if not os.path.isfile(path):
        return env
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            env[key.strip()] = value.strip()
    return env


# --------------------------------------------------------------------------- results


@dataclass
class CompileResult:
    """One compile attempt. `ok` demands BOTH a zero exit and a real .ex5 on disk."""

    ea: str
    returncode: Optional[int]
    ex5_path: str
    ex5_exists: bool
    log: str = ""
    timed_out: bool = False
    error: Optional[str] = None

    @property
    def ok(self) -> bool:
        return (not self.timed_out and self.error is None
                and self.returncode == 0 and self.ex5_exists)

    def reason(self) -> str:
        if self.error:
            return self.error
        if self.timed_out:
            return "compile timed out (Wine wedged?)"
        if self.returncode != 0:
            return "compile exit %s" % self.returncode
        if not self.ex5_exists:
            return "exit 0 but no .ex5 produced"
        return "compiled -> %s" % os.path.basename(self.ex5_path)


@dataclass
class EACheck:
    """The verdict for one EA: compile + parity, or the reason it was skipped."""

    ea: str
    compile: Optional[CompileResult] = None
    parity_issues: List[str] = field(default_factory=list)
    parity_error: Optional[str] = None
    skipped: Optional[str] = None

    @property
    def parity_ok(self) -> bool:
        return not self.parity_issues and self.parity_error is None

    @property
    def ok(self) -> bool:
        return (self.skipped is None and self.compile is not None
                and self.compile.ok and self.parity_ok)

    @property
    def status(self) -> str:
        if self.skipped is not None:
            return "SKIP"
        return "PASS" if self.ok else "FAIL"


# --------------------------------------------------------------------------- compiler


def _ex5_path_for(ea_path: str) -> str:
    return (ea_path[:-4] + ".ex5") if ea_path.endswith(".mq5") else (ea_path + ".ex5")


def _kill_group(proc: "subprocess.Popen[str]") -> None:
    """Kill the whole process group so a timed-out Wine call leaves no orphans."""
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except (ProcessLookupError, PermissionError, OSError):
        try:
            proc.kill()
        except OSError:
            pass


def default_compiler(ea_path: str, timeout: float = DEFAULT_COMPILE_TIMEOUT,
                     script: str = COMPILE_SCRIPT,
                     env_file: str = INSTALLED_ENV) -> CompileResult:
    """Compile one .mq5 via compile_mql5.sh, under a hard timeout.

    Verifies the .ex5 on disk, and removes any stale .ex5 first so a leftover artifact from
    an earlier run cannot be mistaken for this run's output.
    """
    ea_abs = os.path.abspath(ea_path)
    ex5 = _ex5_path_for(ea_abs)

    if os.path.exists(ex5):                       # never inherit a previous run's artifact
        try:
            os.remove(ex5)
        except OSError:
            pass

    if not os.path.isfile(script):
        return CompileResult(ea=ea_abs, returncode=None, ex5_path=ex5, ex5_exists=False,
                             log="", error="compiler script not found: %s" % script)

    env = dict(os.environ)
    env.update(load_installed_env(env_file))      # shell-safe values the script cannot set

    try:
        proc = subprocess.Popen(
            [script, ea_abs], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            env=env, text=True, errors="replace", start_new_session=True)
    except OSError as exc:
        return CompileResult(ea=ea_abs, returncode=None, ex5_path=ex5, ex5_exists=False,
                             log="", error="could not launch compiler: %s" % exc)

    try:
        out, _ = proc.communicate(timeout=timeout)
        rc = proc.returncode
        log = out or ""
    except subprocess.TimeoutExpired:
        _kill_group(proc)
        out, _ = proc.communicate()
        return CompileResult(ea=ea_abs, returncode=None, ex5_path=ex5, ex5_exists=False,
                             log=(out or "") + "\nTIMEOUT after %.1fs" % timeout,
                             timed_out=True)

    return CompileResult(ea=ea_abs, returncode=rc, ex5_path=ex5,
                         ex5_exists=os.path.exists(ex5), log=log)


# `compiler(ea_path, timeout) -> CompileResult`
Compiler = Callable[[str, float], CompileResult]


# --------------------------------------------------------------------------- parity ref


def reference_limits_for(ea_path: str) -> Optional[Dict[str, float]]:
    """The Python reference's RiskLimits, so the EA's declared cap can be compared to it.

    Best-effort: an unmapped EA, or a reference module that will not import, yields None
    (the risk-cap comparison is then simply skipped rather than guessed).
    """
    ref = reference_for(os.path.basename(ea_path))
    if not ref:
        return None
    try:
        module = importlib.import_module("mql5bots.%s" % ref)
    except Exception:                              # noqa: BLE001 - optional dependency
        return None
    limits = getattr(module, "LIMITS", None)
    if limits is None:
        # The reference modules put RiskLimits on the strategy CLASS, not the module.
        for name in dir(module):
            obj = getattr(module, name)
            if (isinstance(obj, type) and hasattr(obj, "on_bar")
                    and hasattr(obj, "limits")):
                limits = getattr(obj, "limits", None)
                if limits is not None:
                    break
    if limits is None or not hasattr(limits, "max_risk_per_trade"):
        return None
    try:
        return {
            "max_risk_per_trade": float(limits.max_risk_per_trade),
            "max_drawdown": float(limits.max_drawdown),
            "max_positions": float(limits.max_positions),
            "max_daily_loss": float(limits.max_daily_loss),
            "max_lot": float(limits.max_lot),
        }
    except (AttributeError, TypeError, ValueError):
        return None


# --------------------------------------------------------------------------- the gate


def check_one(ea_path: str, compiler: Optional[Compiler] = None,
              timeout: float = DEFAULT_COMPILE_TIMEOUT,
              parity_limits: Optional[Dict[str, float]] = None) -> EACheck:
    """Compile one EA and run the parity gate on it. Both are reported independently."""
    ea_abs = os.path.abspath(ea_path)
    if not os.path.isfile(ea_abs):
        return EACheck(ea=ea_abs, skipped="no such file: %s" % ea_path)

    compile_fn: Compiler = compiler or default_compiler
    result = compile_fn(ea_abs, timeout)

    issues: List[str] = []
    parity_error: Optional[str] = None
    try:
        issues = check_ea(ea_abs, reference_limits=parity_limits)
    except ParityError as exc:
        # A risk-cap mismatch raises; keep the structural issues so both are reported.
        parity_error = str(exc)
        issues = check_ea(ea_abs)

    return EACheck(ea=ea_abs, compile=result, parity_issues=issues, parity_error=parity_error)


def run_all(directory: str = MQL5_DIR, compiler: Optional[Compiler] = None,
            timeout: float = DEFAULT_COMPILE_TIMEOUT,
            parity_limits_for: Optional[Callable[[str], Optional[Dict[str, float]]]] = None
            ) -> List[EACheck]:
    """Check every EA discovered under `directory` (never a hardcoded list)."""
    checks: List[EACheck] = []
    for path in discover_eas(directory):
        limits = parity_limits_for(path) if parity_limits_for is not None else None
        checks.append(check_one(path, compiler=compiler, timeout=timeout,
                                parity_limits=limits))
    return checks


# --------------------------------------------------------------------------- report


def _detail_lines(check: EACheck) -> List[str]:
    out: List[str] = []
    comp = check.compile
    if comp is not None and not comp.ok:
        out.append("compile: %s" % comp.reason())
        if comp.log.strip():
            for line in comp.log.strip().splitlines()[:8]:
                out.append("  | %s" % line)
    for issue in check.parity_issues:
        out.append("parity: %s" % issue)
    if check.parity_error:
        out.append("parity: %s" % check.parity_error)
    return out


def report(checks: List[EACheck]) -> str:
    """Per-EA passed / failed / skipped, with the reason for anything not passing."""
    lines: List[str] = ["MQL5 end-to-end report", "=" * 62]
    passed = failed = skipped = 0
    for check in checks:
        rel = os.path.relpath(check.ea, REPO_ROOT) if check.ea.startswith(REPO_ROOT) else check.ea
        if check.skipped is not None:
            skipped += 1
            lines.append("SKIP  %s  [%s]" % (rel, check.skipped))
            continue
        if check.ok:
            passed += 1
            note = check.compile.reason() if check.compile else "no compile"
            lines.append("PASS  %s  [%s]" % (rel, note))
            continue
        failed += 1
        lines.append("FAIL  %s" % rel)
        for detail in _detail_lines(check):
            lines.append("      %s" % detail)
    lines.append("")
    lines.append("passed=%d failed=%d skipped=%d total=%d"
                 % (passed, failed, skipped, len(checks)))
    return "\n".join(lines)


# --------------------------------------------------------------------------- CLI


def main(argv: Optional[List[str]] = None) -> int:
    """`python -m harness.mql5_e2e [mql5_dir] [--timeout SECONDS]`"""
    args = list(argv if argv is not None else [])
    directory = MQL5_DIR
    timeout = DEFAULT_COMPILE_TIMEOUT
    i = 0
    while i < len(args):
        if args[i] == "--timeout" and i + 1 < len(args):
            timeout = float(args[i + 1])
            i += 2
            continue
        directory = args[i]
        i += 1
    checks = run_all(directory, timeout=timeout, parity_limits_for=reference_limits_for)
    print(report(checks))
    return 1 if any(not c.ok for c in checks) else 0


if __name__ == "__main__":                         # pragma: no cover - CLI entry
    import sys
    sys.exit(main(sys.argv[1:]))
