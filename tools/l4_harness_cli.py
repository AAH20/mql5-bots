#!/usr/bin/env python3
"""
L4 evaluation-harness CLI -- the product surface of the Evaluation Harness tier.

WHAT IT IS. The L4 product is the harness itself. A buyer points this tool at their OWN EA
results (a JSON mapping of metric name -> value-or-null) and gets an honest report, in one
invocation, with no install step and no PYTHONPATH. It dogfoods the shipped package
``mql5bots.eval`` -- the CLI is a thin, truthful surface over the same metrics, gate and
overfitting diagnostics the harness uses on our own bots.

THE TWO PROPERTIES THAT GIVE THIS TIER ITS CREDIBILITY, both pinned by tests:

  * An unmeasured metric is the LITERAL token ``NOT MEASURED`` -- never ``0``. The harness found a
    strategy reporting a fake ``0.00%`` instead of "not measured"; there is no code path here that
    can print a number where no measurement exists. Rendering is delegated to
    ``mql5bots.eval.report_md`` so the token is identical everywhere it appears.

  * A regression is judged by a DECLARED comparator DIRECTION, held as DATA and applied through a
    comparator TABLE -- never an if-branch over metric names. A ceiling metric (lower is better,
    e.g. ``max_drawdown``) that FALLS is an improvement and is NOT a regression; a floor metric
    (higher is better, e.g. ``sharpe``) that falls IS one. The declared ceiling set is imported
    from ``mql5bots.eval.gate`` -- one source of truth, no per-metric direction guess.

Subcommands:
    metrics  PATH [--title TITLE]   render a metric mapping (None -> NOT MEASURED)
    gate     BASELINE CURRENT       report regressions of CURRENT against BASELINE
    overfit  --trials N --sharpe S  print MinBTL = 2*ln(N)/S^2 (years); NOT MEASURED if undefined

Exit codes: 0 = clean; 1 = gate found a regression; 2 = bad input or usage error.

Usage:
    python tools/l4_harness_cli.py metrics results.json
    python tools/l4_harness_cli.py gate baseline.json current.json
    python tools/l4_harness_cli.py overfit --trials 100 --sharpe 1.0
"""
from __future__ import annotations

import argparse
import json
import operator
import os
import sys
from typing import Callable, Dict, List, Optional, Sequence

# Make the repo importable when this file is run directly (`python tools/l4_harness_cli.py`), not
# only under pytest. Running a script puts the SCRIPT's directory (tools/) on sys.path[0] -- NOT
# the repo root -- so without this bootstrap the `mql5bots` import below dies with
# ModuleNotFoundError the moment PYTHONPATH is unset. conftest.py does the same for tests; this is
# idempotent with it. Guarded by tests/test_tools_standalone.py.
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _path in (os.path.join(_ROOT, "src"), _ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from mql5bots.eval.gate import CEILING_PARAMETERS
from mql5bots.eval.overfit import minbtl
from mql5bots.eval.report_md import NOT_MEASURED, render_metrics_md

# The direction of every tracked metric is DECLARED as data -- membership in CEILING_PARAMETERS --
# and the comparison is dispatched through this table. Keyed by "is this a ceiling?", it selects
# ``>`` (a ceiling regresses when it rises) or ``<`` (a floor regresses when it falls). There is no
# per-metric if/elif anywhere, so no metric can be silently compared the wrong way.
_COMPARATOR: Dict[bool, Callable[[float, float], bool]] = {True: operator.gt, False: operator.lt}
_DIRECTION_LABEL: Dict[bool, str] = {True: "ceiling", False: "floor"}
_VERDICT: Dict[bool, str] = {True: "REGRESSION", False: "ok"}


def direction_of(name: str) -> str:
    """``"ceiling"`` (lower is better) or ``"floor"`` (higher is better) for ``name``."""
    return _DIRECTION_LABEL[name in CEILING_PARAMETERS]


def regresses(name: str, current: Optional[float], baseline: Optional[float]) -> bool:
    """True only when ``current`` is worse than ``baseline`` for ``name``'s declared direction.

    An unmeasured value (None) on either side is NOT MEASURED and cannot be a regression -- an
    unknown is neither an improvement nor a failure. The direction itself comes from the table
    lookup, never from a branch over the metric's name.
    """
    if current is None or baseline is None:
        return False
    return _COMPARATOR[name in CEILING_PARAMETERS](current, baseline)


def load_mapping(path: str) -> Dict[str, Optional[float]]:
    """Read ``{metric: value-or-null}`` from a JSON file.

    A non-object JSON document, or a value that is neither a number nor null, is refused: the tool
    reports only what the file actually measured. ``bool`` is rejected explicitly (it is an ``int``
    subclass but is not a metric).
    """
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object mapping metric name -> value-or-null in %s" % path)
    out: Dict[str, Optional[float]] = {}
    for key, value in data.items():
        if value is None:
            out[str(key)] = None
        elif isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(
                "metric %r has a non-numeric value %r in %s; use a number or null"
                % (key, value, path))
        else:
            out[str(key)] = float(value)
    return out


def _fmt(value: Optional[float]) -> str:
    """Render a value the same way the report does: None is the NOT MEASURED token, never 0."""
    if value is None:
        return NOT_MEASURED
    return "%.4f" % value


# --------------------------------------------------------------------------- subcommands


def cmd_metrics(args: argparse.Namespace) -> int:
    """Render a metric mapping as a markdown table (None -> NOT MEASURED)."""
    metrics = load_mapping(args.path)
    print(render_metrics_md(metrics, args.title or os.path.basename(args.path)))
    return 0


def cmd_gate(args: argparse.Namespace) -> int:
    """Report regressions of CURRENT against BASELINE, by declared direction. Exit 1 on regression."""
    baseline = load_mapping(args.baseline)
    current = load_mapping(args.current)
    names = sorted(set(baseline) | set(current))
    regressions: List[str] = []
    rows: List[str] = []
    for name in names:
        old = baseline.get(name)
        new = current.get(name)
        is_reg = regresses(name, new, old)
        if is_reg:
            regressions.append(name)
        rows.append("| %s | %s | %s | %s | %s |"
                    % (name, direction_of(name), _fmt(old), _fmt(new), _VERDICT[is_reg]))

    print("# L4 regression gate")
    print("| metric | direction | baseline | current | verdict |")
    print("|---|---|---|---|---|")
    for row in rows:
        print(row)
    print("")
    print("regressions=%d" % len(regressions))
    for name in regressions:
        print("REGRESSION: %s" % name)
    return 1 if regressions else 0


def cmd_overfit(args: argparse.Namespace) -> int:
    """Print MinBTL = 2*ln(N)/Sharpe^2 (years); NOT MEASURED when it is undefined."""
    value = minbtl(args.trials, args.sharpe)
    if value is None:
        print("MinBTL: %s" % NOT_MEASURED)
    else:
        print("MinBTL: %.4f years" % value)
    return 0


# --------------------------------------------------------------------------- entry point


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="l4_harness_cli",
        description="Run the L4 evaluation harness on your own EA results and print an honest "
                    "report. Unmeasured metrics render as NOT MEASURED; regressions are judged by "
                    "a declared comparator direction.")
    sub = parser.add_subparsers(dest="command", metavar="{metrics,gate,overfit}")

    metrics = sub.add_parser("metrics", help="render a metric mapping (None -> NOT MEASURED)")
    metrics.add_argument("path", help="JSON file: {metric name: value-or-null}")
    metrics.add_argument("--title", default=None, help="report title (default: file name)")
    metrics.set_defaults(func=cmd_metrics)

    gate = sub.add_parser("gate", help="report regressions of CURRENT against BASELINE")
    gate.add_argument("baseline", help="JSON file: the reference metric mapping")
    gate.add_argument("current", help="JSON file: the metric mapping to check")
    gate.set_defaults(func=cmd_gate)

    overfit = sub.add_parser("overfit", help="print MinBTL for a trial count and Sharpe")
    overfit.add_argument("--trials", type=int, required=True, help="number of trials run")
    overfit.add_argument("--sharpe", type=float, required=True, help="annualised Sharpe ratio")
    overfit.set_defaults(func=cmd_overfit)

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "command", None):
        parser.print_help()
        return 2
    try:
        return args.func(args)
    except (OSError, ValueError) as exc:      # bad path, bad JSON, non-numeric metric
        print("error: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
