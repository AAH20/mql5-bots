"""WAVE_LOOP unit L1 — the evaluation runner.

WHAT THIS IS
------------
A runner that evaluates ONE candidate or ALL of them UNDER THE GATE and writes a machine-readable
result per candidate. The gate is the one this programme already uses (``out/wave_alpha/A1.json``):

    positive net at the MEASURED cost;
    positive information ratio against buy-and-hold on the IDENTICAL window;
    deflated Sharpe Phi(z) >= 0.97;
    PBO < 0.5.

WHAT THIS IS NOT
----------------
**It is not a promotion engine.** The runner EVALUATES. It must never promote on a raw return: a
candidate passes the gate or it does not, and ``gate_passed`` is the only pass signal. The result
carries ``promoted: false`` unconditionally — the runner has no path to a promotion.

``None`` is NOT MEASURED, never 0. An input the record did not measure fails its condition AND is
named in ``not_measured``; it is never read as a zero. A net with no MEASURED cost is not "a
positive net at the measured cost" and fails accordingly.

The runner does not recompute the statistics. The deflated Sharpe, the PBO and the information
ratio are measured by the wave's own code (``signalterm`` wired through the record's measurement
script); the runner applies the gate to those MEASURED numbers and cites the record and the
command behind each result. Rebuilding the statistics here would create a second implementation to
drift from the first.

Run:
    python tools/eval_runner.py                       # all candidates
    python tools/eval_runner.py --candidate Apex_FadeExtreme
    python tools/eval_runner.py --out out/wave_loop/results
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for _p in (os.path.join(_ROOT, "src"), _ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from mql5bots.loop.registry import (          # noqa: E402
    Candidate,
    Registry,
    default_registry,
)

WAVE = "WAVE_LOOP"
UNIT = "L1"

#: The gate, declared as DATA. Order is the order the conditions are reported in.
GATE_CONDITIONS = (
    "positive_net_at_measured_cost",
    "positive_information_ratio",
    "deflated_sharpe_ge_0.97",
    "pbo_below_0.5",
)

DEFLATED_SHARPE_THRESHOLD = 0.97
PBO_THRESHOLD = 0.5

GATE_DEFINITION = ("positive net at the MEASURED cost; positive information ratio against "
                   "buy-and-hold on the IDENTICAL window; deflated Sharpe Phi(z) >= 0.97; "
                   "PBO < 0.5")

#: The default results directory. One JSON file per candidate.
DEFAULT_OUT = os.path.join(_ROOT, "out", "wave_loop", "results")


# --------------------------------------------------------------------------- the gate


def gate_checks(evidence: Optional[Mapping[str, Any]]) -> Tuple[Dict[str, bool], List[str]]:
    """Apply the four gate conditions to a candidate's MEASURED evidence.

    Returns ``(checks, not_measured)``. A condition whose input is ``None`` is ``False`` (an
    unmeasured condition cannot be certified) AND its name is listed in ``not_measured`` — the
    input is never read as 0.
    """
    ev = evidence or {}
    checks: Dict[str, bool] = {}
    not_measured: List[str] = []

    net = ev.get("net_total_return")
    cost = ev.get("measured_cost_bps")
    if net is None or cost is None:
        not_measured.append("positive_net_at_measured_cost")
    checks["positive_net_at_measured_cost"] = bool(
        net is not None and cost is not None and net > 0.0)

    ir = ev.get("information_ratio")
    if ir is None:
        not_measured.append("positive_information_ratio")
    checks["positive_information_ratio"] = bool(ir is not None and ir > 0.0)

    dsr = ev.get("deflated_sharpe_phi_z")
    if dsr is None:
        not_measured.append("deflated_sharpe_ge_0.97")
    checks["deflated_sharpe_ge_0.97"] = bool(
        dsr is not None and dsr >= DEFLATED_SHARPE_THRESHOLD)

    pbo = ev.get("pbo")
    if pbo is None:
        not_measured.append("pbo_below_0.5")
    checks["pbo_below_0.5"] = bool(pbo is not None and pbo < PBO_THRESHOLD)

    return checks, not_measured


# --------------------------------------------------------------------------- the runner


def evaluate_candidate(candidate: Candidate, *, n_trials: Optional[int] = None) -> Dict[str, Any]:
    """Evaluate ONE candidate under the gate. Writes nothing; returns the result dict.

    The result shape follows ``out/wave_alpha/A1.json``. ``promoted`` is always False: the runner
    evaluates, it does not promote.
    """
    ev = dict(candidate.evidence or {})
    checks, not_measured = gate_checks(ev)
    gate_passed = all(checks.values())

    return {
        "unit": UNIT,
        "wave": WAVE,
        "candidate_id": candidate.id,
        "candidate": {
            "id": candidate.id,
            "hypothesis": candidate.hypothesis,
            "params": dict(candidate.params),
            "registered_at": candidate.registered_at,
            "status": candidate.status,
            "version": candidate.version,
            "source": candidate.source,
        },
        "gate_evidence": {
            "definition": GATE_DEFINITION,
            "window": ev.get("window"),
            "record": ev.get("record"),
            "command": ev.get("command"),
            "measured_cost_bps": ev.get("measured_cost_bps"),
            "checks": checks,
            "gate_passed": gate_passed,
            "not_measured": not_measured,
            "net_total_return": ev.get("net_total_return"),
            "buyhold_total_return": ev.get("buyhold_total_return"),
            "information_ratio": ev.get("information_ratio"),
            "deflated_sharpe_phi_z": ev.get("deflated_sharpe_phi_z"),
            "pbo": ev.get("pbo"),
            # The registry-derived trial count, when the runner was given a registry. None means
            # NOT MEASURED, never 0.
            "n_trials": n_trials if n_trials is not None else ev.get("n_trials"),
        },
        "disposition": "passes-gate" if gate_passed else "fails-gate",
        "promoted": False,
        "note": ("the runner EVALUATES: gate_passed is the only pass signal, and this runner never "
                 "promotes on a raw return. None is NOT MEASURED, never 0."),
    }


def evaluate_registry(registry: Registry, *, candidate_id: Optional[str] = None
                      ) -> List[Dict[str, Any]]:
    """Evaluate one candidate (``candidate_id``) or every candidate in the registry.

    The registry-derived ``n_trials`` is carried on every result.
    """
    if candidate_id is not None:
        candidates = [registry.get(candidate_id)]
    else:
        candidates = registry.all()
    n_trials = registry.n_trials()
    return [evaluate_candidate(c, n_trials=n_trials) for c in candidates]


def write_results(results: Sequence[Mapping[str, Any]], out_dir: str) -> List[str]:
    """Write one machine-readable JSON file per candidate. Returns the written paths."""
    os.makedirs(out_dir, exist_ok=True)
    paths: List[str] = []
    for result in results:
        path = os.path.join(out_dir, "%s.json" % result["candidate"]["id"])
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(result, fh, indent=1, sort_keys=True)
            fh.write("\n")
        paths.append(path)
    return paths


# --------------------------------------------------------------------------- CLI


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="WAVE_LOOP L1 evaluation runner — evaluate candidates under the gate")
    parser.add_argument("--candidate", default=None,
                        help="evaluate only this candidate id (default: all)")
    parser.add_argument("--out", default=DEFAULT_OUT,
                        help="directory for the per-candidate result JSON (default: %(default)s)")
    parser.add_argument("--root", default=None,
                        help="repo root holding out/wave_alpha/ (default: derived from this file)")
    args = parser.parse_args(argv)

    registry = default_registry(args.root)
    results = evaluate_registry(registry, candidate_id=args.candidate)
    paths = write_results(results, args.out)

    passed = sum(1 for r in results if r["gate_evidence"]["gate_passed"])
    print("WAVE_LOOP L1 — evaluation runner")
    print("  candidates evaluated: %d" % len(results))
    print("  gate passed: %d" % passed)
    print("  promoted: 0 (the runner never promotes on a raw return)")
    print("  n_trials (registry-derived): %d" % registry.n_trials())
    for r in results:
        print("  - %s: %s (gate_passed=%s)"
              % (r["candidate"]["id"], r["disposition"], r["gate_evidence"]["gate_passed"]))
    print("  results written: %s" % args.out)
    return 0


if __name__ == "__main__":                       # pragma: no cover
    raise SystemExit(main())
