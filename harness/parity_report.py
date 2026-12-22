"""
Counterpart parity report: which .mq5 EAs and Python strategies line up, and which are orphans.

WHY THIS EXISTS: harness/parity.py binds a KNOWN EA to its Python reference, one file at a
time, and never asks whether the two SETS cover each other. A new .mq5 can land with no Python
counterpart, or a strategy can register with no .mq5, and every existing test still passes —
the pair is simply invisible. This module answers the coverage question over both sides at once.

It reports three things:
  * matched    — an .mq5 whose basename maps (harness.parity.REFERENCE_MAP) to a REGISTERED
                 strategy, together with whether the two declare the same invariants.
  * orphan_mq5 — an .mq5 with no registered Python counterpart.
  * orphan_py  — a registered strategy with no .mq5 on disk.

INVARIANTS: an EA declares its invariants with `// INVARIANT: <name>` markers; the set it
declares is compared for EQUALITY against its reference's declared set. A registered strategy
declares the fleet's canonical set (harness.parity.REQUIRED_INVARIANTS — the binding contract
both sides are held to) unless it carries an explicit `invariants` attribute, which overrides.

EXCLUSION CONVENTION: a file whose basename starts with `_` is never an EA (the frozen
`_TEMPLATE.mq5`), and discovery never descends into `__pycache__` or hidden directories — those
are build residue, not sources. discover_eas() already drops `_`-prefixed FILES; this module
additionally drops excluded DIRECTORIES so a stray source under them cannot be counted.
"""
from __future__ import annotations

import os
import re
from typing import Dict, List, Optional, Sequence, Set, Type

from harness.parity import REQUIRED_INVARIANTS, discover_eas, reference_for
from mql5bots.registry import all_strategies

# `// INVARIANT: risk-limits-inputs — ...` -> captures the canonical name only.
_INVARIANT_RE = re.compile(r"INVARIANT:\s*([A-Za-z0-9_\-]+)")

# Directory names that hold generated/build artifacts, never sources.
_EXCLUDED_DIRS = ("__pycache__",)


def _relative_components(path: str, root: str) -> List[str]:
    rel = os.path.relpath(path, root)
    return rel.replace("\\", "/").split("/")


def _is_excluded(components: Sequence[str]) -> bool:
    for part in components:
        if part in _EXCLUDED_DIRS:
            return True
        if part.startswith(".") or part.startswith("_"):
            return True
    return False


def ea_paths(mql5_dir: str) -> List[str]:
    """Every discoverable .mq5 under `mql5_dir`, sorted, with excluded paths removed.

    Built on harness.parity.discover_eas (the one EA-discovery contract) and then filtered so
    nothing under `__pycache__`/hidden/`_`-prefixed directories is counted.
    """
    kept: List[str] = []
    for path in discover_eas(mql5_dir):
        if not _is_excluded(_relative_components(path, mql5_dir)):
            kept.append(path)
    return sorted(kept)


def mq5_invariants(path: str) -> Set[str]:
    """The set of invariant names an .mq5 declares via its `INVARIANT:` markers."""
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        source = fh.read()
    return set(_INVARIANT_RE.findall(source))


def python_invariants(strategy_cls: Type) -> Set[str]:
    """The set of invariants a registered strategy declares.

    A strategy bound to the fleet contract declares every name in REQUIRED_INVARIANTS. A
    strategy carrying its own `invariants` attribute overrides that default.
    """
    declared = getattr(strategy_cls, "invariants", None)
    if declared is None:
        return set(REQUIRED_INVARIANTS)
    return set(str(name) for name in declared)


def build_report(repo_root: str,
                 strategies: Optional[Dict[str, Type]] = None) -> Dict[str, object]:
    """Build the counterpart coverage report for the repo at `repo_root`.

    `strategies` defaults to every registered strategy (mql5bots.registry.all_strategies()).
    It is an explicit seam so a test can supply a synthetic registry without mutating the
    process-global one.

    Returns a dict with:
      'matched'    -> list of {ea, strategy, path, invariants_match, mq5_invariants,
                              py_invariants}, sorted by EA basename.
      'orphan_mq5' -> sorted list of .mq5 basenames with no registered counterpart.
      'orphan_py'  -> sorted list of strategy names with no .mq5 counterpart.
    """
    mql5_dir = os.path.join(repo_root, "mql5")
    fleet = all_strategies() if strategies is None else dict(strategies)

    matched: List[Dict[str, object]] = []
    orphan_mq5: List[str] = []
    claimed: Set[str] = set()

    for path in ea_paths(mql5_dir):
        ea = os.path.basename(path)
        reference = reference_for(ea)
        strategy_cls = fleet.get(reference) if reference is not None else None
        if strategy_cls is None:
            orphan_mq5.append(ea)
            continue
        claimed.add(reference)
        mq5_inv = mq5_invariants(path)
        py_inv = python_invariants(strategy_cls)
        matched.append({
            "ea": ea,
            "strategy": reference,
            "path": path,
            "invariants_match": mq5_inv == py_inv,
            "mq5_invariants": sorted(mq5_inv),
            "py_invariants": sorted(py_inv),
        })

    matched.sort(key=lambda entry: entry["ea"])
    orphan_py = sorted(name for name in fleet if name not in claimed)
    return {"matched": matched,
            "orphan_mq5": sorted(orphan_mq5),
            "orphan_py": orphan_py}
