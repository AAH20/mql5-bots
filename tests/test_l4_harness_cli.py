"""
TDD contract for the L4 evaluation-harness CLI (``tools/l4_harness_cli.py``).

WHAT IT IS. The L4 product is the evaluation harness itself. This CLI is its product surface: a
buyer points it at their OWN EA results and gets an honest report. The credibility of the whole
tier rests on the two defects the harness caught in our own bots, so those properties are pinned
here as behaviour, not as prose:

  * a metric that was never measured is the LITERAL token ``NOT MEASURED`` -- never ``0``. A
    strategy that reports a fake ``0.00%`` instead of "not measured" is exactly the defect the
    harness found; the CLI must not be able to reproduce it.
  * a regression is judged by a DECLARED comparator DIRECTION. A ceiling metric (lower is better,
    e.g. ``max_drawdown``) that FALLS is an improvement and must NOT be reported as a regression;
    a floor metric (higher is better, e.g. ``sharpe``) that falls IS one. Getting the direction
    wrong fails a green build and teaches everyone to ignore the gate -- so it is pinned both ways.

STANDALONE. Like every tool under ``tools/``, this one must run from a plain shell with NO
``PYTHONPATH`` (three shipped tools once crashed with ``ModuleNotFoundError`` for exactly this
reason; ``tests/test_tools_standalone.py`` guards the class). One test here runs the file as a
subprocess with ``PYTHONPATH`` removed entirely.

These tests were written BEFORE the tool existed; the first run failed at the subprocess with a
missing file / non-zero exit -- the recorded RED step.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from typing import Dict, List, Optional

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLI = os.path.join(REPO, "tools", "l4_harness_cli.py")

# The exact token an unmeasured metric must render as. Deliberately a phrase, never "0" or "n/a".
NOT_MEASURED = "NOT MEASURED"


# --------------------------------------------------------------------------- helpers


def _run(args: List[str], env: Optional[Dict[str, str]] = None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, CLI] + list(args),
                          capture_output=True, text=True, cwd=REPO, env=env)


def _write_json(directory, name: str, payload) -> str:
    path = os.path.join(str(directory), name)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh)
    return path


def _row(output: str, metric: str) -> str:
    """The single markdown row whose first cell is ``metric`` ('' if absent)."""
    for line in output.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells and cells[0] == metric:
            return line
    return ""


# --------------------------------------------------------------------------- --help


def test_help_exits_zero():
    """The entry point parses arguments: ``--help`` is a clean no-op that exits 0."""
    r = _run(["--help"])
    assert r.returncode == 0, r.stderr
    assert "usage" in r.stdout.lower()


def test_every_subcommand_is_documented_in_help():
    r = _run(["--help"])
    assert r.returncode == 0
    for name in ("metrics", "gate", "overfit"):
        assert name in r.stdout, "%s missing from --help: %r" % (name, r.stdout)


# --------------------------------------------------------------------------- metrics


def test_none_metric_renders_not_measured(tmp_path):
    """A null metric renders the literal NOT MEASURED token, never 0."""
    path = _write_json(tmp_path, "m.json", {"sharpe": None, "trades": 12})
    r = _run(["metrics", path])
    assert r.returncode == 0, r.stderr
    assert NOT_MEASURED in r.stdout, r.stdout
    sharpe_row = _row(r.stdout, "sharpe")
    assert NOT_MEASURED in sharpe_row, sharpe_row
    # The unmeasured cell must not be a number shaped like a measurement.
    assert "0.0000" not in sharpe_row, sharpe_row


def test_zero_is_distinguishable_from_not_measured(tmp_path):
    """A real 0.0 is printed as a number; only None gets the NOT MEASURED token."""
    path = _write_json(tmp_path, "m.json", {"sharpe": 0.0, "psr": None})
    r = _run(["metrics", path])
    assert r.returncode == 0, r.stderr
    assert "0.0000" in _row(r.stdout, "sharpe")
    assert NOT_MEASURED in _row(r.stdout, "psr")


def test_metrics_rejects_a_non_mapping_file(tmp_path):
    """A JSON list is not a metric mapping; the tool refuses rather than guessing."""
    path = _write_json(tmp_path, "m.json", [1, 2, 3])
    r = _run(["metrics", path])
    assert r.returncode != 0
    assert "mapping" in (r.stdout + r.stderr).lower()


# --------------------------------------------------------------------------- gate (declared direction)


def test_ceiling_metric_that_falls_is_not_a_regression(tmp_path):
    """max_drawdown is a CEILING (lower is better): 0.30 -> 0.20 is an improvement, not a regression."""
    base = _write_json(tmp_path, "base.json", {"max_drawdown": 0.30})
    cur = _write_json(tmp_path, "cur.json", {"max_drawdown": 0.20})
    r = _run(["gate", base, cur])
    assert r.returncode == 0, "a fallen ceiling was treated as a regression: %r" % r.stdout
    assert "REGRESSION" not in _row(r.stdout, "max_drawdown"), r.stdout


def test_ceiling_metric_that_rises_is_a_regression(tmp_path):
    """The mirror case, so the direction declaration has teeth (guard cannot 'always pass')."""
    base = _write_json(tmp_path, "base.json", {"max_drawdown": 0.20})
    cur = _write_json(tmp_path, "cur.json", {"max_drawdown": 0.30})
    r = _run(["gate", base, cur])
    assert r.returncode != 0, r.stdout
    assert "REGRESSION" in _row(r.stdout, "max_drawdown"), r.stdout


def test_floor_metric_that_falls_is_a_regression(tmp_path):
    """sharpe is a FLOOR (higher is better): 1.20 -> 0.90 is a regression."""
    base = _write_json(tmp_path, "base.json", {"sharpe": 1.20})
    cur = _write_json(tmp_path, "cur.json", {"sharpe": 0.90})
    r = _run(["gate", base, cur])
    assert r.returncode != 0, r.stdout
    assert "REGRESSION" in _row(r.stdout, "sharpe"), r.stdout


def test_floor_metric_that_rises_is_not_a_regression(tmp_path):
    base = _write_json(tmp_path, "base.json", {"sharpe": 1.20})
    cur = _write_json(tmp_path, "cur.json", {"sharpe": 1.50})
    r = _run(["gate", base, cur])
    assert r.returncode == 0, r.stdout


def test_unmeasured_metric_is_never_a_regression(tmp_path):
    """An unknown on either side is neither an improvement nor a failure."""
    base = _write_json(tmp_path, "base.json", {"sharpe": 1.20, "max_drawdown": None})
    cur = _write_json(tmp_path, "cur.json", {"sharpe": None, "max_drawdown": 0.50})
    r = _run(["gate", base, cur])
    assert r.returncode == 0, r.stdout


def test_declared_direction_is_data_not_a_branch():
    """The comparator direction is declared as a table keyed by direction, applied via lookup."""
    from tools.l4_harness_cli import CEILING_PARAMETERS, regresses
    # A ceiling regresses upward; a floor regresses downward -- both from the same lookup.
    assert regresses("max_drawdown", 0.30, 0.20) is True      # ceiling rose
    assert regresses("max_drawdown", 0.20, 0.30) is False     # ceiling fell
    assert regresses("sharpe", 0.90, 1.20) is True            # floor fell
    assert regresses("sharpe", 1.50, 1.20) is False           # floor rose
    assert "max_drawdown" in CEILING_PARAMETERS


# --------------------------------------------------------------------------- overfit


def test_overfit_prints_minbtl(tmp_path):
    r = _run(["overfit", "--trials", "100", "--sharpe", "1.0"])
    assert r.returncode == 0, r.stderr
    assert "9.2103" in r.stdout, r.stdout


def test_overfit_is_not_measured_for_nonpositive_sharpe():
    r = _run(["overfit", "--trials", "100", "--sharpe", "0.0"])
    assert r.returncode == 0, r.stderr
    assert NOT_MEASURED in r.stdout, r.stdout


# --------------------------------------------------------------------------- standalone (no PYTHONPATH)


def _clean_env() -> Dict[str, str]:
    return {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}


def test_help_runs_standalone_without_pythonpath():
    """``env -u PYTHONPATH python tools/l4_harness_cli.py --help`` must exit 0."""
    r = _run(["--help"], env=_clean_env())
    assert r.returncode == 0, r.stderr
    assert "ModuleNotFoundError" not in (r.stdout + r.stderr)


def test_a_real_subcommand_runs_standalone_without_pythonpath(tmp_path):
    """Exercise the real import path (harness package) with PYTHONPATH removed entirely."""
    path = _write_json(tmp_path, "m.json", {"sharpe": None})
    r = _run(["metrics", path], env=_clean_env())
    assert r.returncode == 0, r.stderr
    assert "ModuleNotFoundError" not in (r.stdout + r.stderr)
    assert NOT_MEASURED in r.stdout, r.stdout
