"""
Product-ladder probe: does the artifact behind each claimed level actually exist?

The ladder's governing rule (docs/PRODUCT_LADDER.md) is that a level is sellable only when the
artifact behind it exists and its claim is scoped to what was measured. This probe answers one
question per level, from the filesystem and from importlib, and nothing else: *is the capability
the level claims actually present in this checkout?*

It is deliberately hermetic. It touches only os.path (does the directory / file exist?) and
importlib (does the module actually expose the named functions?). It opens no connection, reads
no clock, and asserts no market value — a probe that phoned home or guessed would be exactly the
kind of unbacked claim the ladder exists to forbid.

Levels 7 and 8 are a *roadmap with an explicit gate*, never a product. They are reported as
``roadmap_gated`` and are NEVER ``available``, regardless of what happens to be on disk: a gate
is a decision about evidence that does not exist yet, not a missing file.
"""
from __future__ import annotations

import importlib.util
import os
import sys
from contextlib import contextmanager
from typing import Dict, Iterator, List, Set

LEVELS = ("L1", "L2", "L3", "L4", "L5", "L6", "L7", "L8")

# The two levels the ladder marks with a gate. These can never be "available".
ROADMAP_GATED_LEVELS = frozenset({"L7", "L8"})

STATUS_AVAILABLE = "available"
STATUS_MISSING = "missing"
STATUS_ROADMAP_GATED = "roadmap_gated"

# What each level claims, and the artifacts that must exist for the claim to be backed.
#   dirs  : directories that must exist
#   files : files that must exist
#   funcs : {relative file: [names the imported module must expose]}
_LEVEL_SPECS = {
    "L1": {
        "claimed": "free risk panel: position-size calculator, mandatory stop, trade journal",
        "dirs": ["src/mql5bots/panel"],
        "files": [],
        "funcs": {},
    },
    "L2": {
        "claimed": "full panel: risk_governor + audit_trail + news_guard (blocking)",
        "dirs": ["src/mql5bots/panel"],
        "files": [],
        "funcs": {},
    },
    "L3": {
        "claimed": "risk/audit as drop-in .mqh includes + runnable conformance suite",
        # The .mqh bundle lives at mql5/include/ (where MetaEditor resolves includes
        # relative to the terminal's MQL5 folder). Checking a top-level "include/" made
        # the probe report L3 as MISSING while the artifacts were present — a false
        # negative. A directory must be listed where the artifact actually is.
        "dirs": ["mql5", "mql5/include"],
        "files": [],
        "funcs": {},
    },
    "L4": {
        "claimed": "evaluation harness: walk-forward, PSR, inferred-bar-frequency "
                   "annualisation, flat-bar NOT-MEASURED detection",
        "dirs": [],
        "files": ["harness/evaluate.py"],
        "funcs": {"harness/evaluate.py": ["infer_periods_per_year",
                                          "series_has_intrabar_range"]},
    },
    "L5": {
        "claimed": "fleet risk aggregation + hash-chained audit trail + evidence format",
        "dirs": ["src/mql5bots/evidence"],
        "files": [],
        "funcs": {},
    },
    "L6": {
        "claimed": "execution model + slippage attribution + DOM recorder",
        "dirs": ["src/mql5bots/dom"],
        "files": [],
        "funcs": {},
    },
    "L7": {
        "claimed": "bespoke infra: FIX connectivity, colocation assessment, software-path "
                   "optimisation",
        "gate": "colocation, wire latency, tick-to-trade and a live track record do not exist",
    },
    "L8": {
        "claimed": "licensing of quote_ladder + DOM infrastructure for market-making desks",
        "gate": "no DOM history, no queue-position semantics, no real MM infrastructure",
    },
}


def _load_module_from_path(path: str):
    """Import a single .py file by path. Returns None when it cannot be imported."""
    modname = "_ladder_probe_" + os.path.splitext(os.path.basename(path))[0]
    try:
        spec = importlib.util.spec_from_file_location(modname, path)
        if spec is None or spec.loader is None:
            return None
        module = importlib.util.module_from_spec(spec)
        # Register before exec: dataclasses (and others) resolve a class's own module
        # through sys.modules during decoration.
        sys.modules[modname] = module
        try:
            spec.loader.exec_module(module)
        finally:
            sys.modules.pop(modname, None)
    except Exception:  # noqa: BLE001 - an unimportable module simply exposes nothing
        sys.modules.pop(modname, None)
        return None
    return module


def _exposed_functions(path: str, names: List[str]) -> Set[str]:
    module = _load_module_from_path(path)
    if module is None:
        return set()
    return {n for n in names if hasattr(module, n)}


@contextmanager
def _importable_from(repo_root: str) -> Iterator[None]:
    """Temporarily make the checkout importable (src/ and the root), then restore sys.path."""
    added: List[str] = []
    for candidate in (os.path.join(repo_root, "src"), repo_root):
        if os.path.isdir(candidate) and candidate not in sys.path:
            sys.path.insert(0, candidate)
            added.append(candidate)
    try:
        yield
    finally:
        for candidate in added:
            try:
                sys.path.remove(candidate)
            except ValueError:  # pragma: no cover - already gone
                pass


def _missing_for_spec(root: str, spec: Dict[str, object]) -> List[str]:
    """Relative paths (and `file:function` entries) that the level needs but does not have."""
    missing: List[str] = []
    for rel in spec.get("dirs", []):  # type: ignore[union-attr]
        if not os.path.isdir(os.path.join(root, rel)):
            missing.append(rel)
    for rel in spec.get("files", []):  # type: ignore[union-attr]
        if not os.path.isfile(os.path.join(root, rel)):
            missing.append(rel)
    for rel, names in (spec.get("funcs") or {}).items():  # type: ignore[union-attr]
        if not os.path.isfile(os.path.join(root, rel)):
            missing.append(rel)
            continue
        present = _exposed_functions(os.path.join(root, rel), list(names))
        for name in names:
            if name not in present:
                missing.append("%s:%s" % (rel, name))
    return missing


def probe_levels(repo_root: str) -> Dict[str, Dict[str, object]]:
    """Probe every level of the ladder against the checkout at `repo_root`.

    Returns ``level -> {"level", "claimed", "available", "status", "missing"[ , "gate"]}``.

    ``available`` is True only when every backing artifact exists (and, for L4, the module
    actually exposes the named functions). ``status`` is one of ``available``, ``missing`` or
    ``roadmap_gated``. Gated levels (L7/L8) are always ``roadmap_gated`` with ``available``
    False — never ``available``.
    """
    root = os.path.abspath(repo_root)
    result: Dict[str, Dict[str, object]] = {}
    with _importable_from(root):
        for level in LEVELS:
            spec = _LEVEL_SPECS[level]
            if level in ROADMAP_GATED_LEVELS:
                result[level] = {
                    "level": level,
                    "claimed": spec["claimed"],
                    "available": False,
                    "status": STATUS_ROADMAP_GATED,
                    "missing": [],
                    "gate": spec["gate"],
                }
                continue
            missing = _missing_for_spec(root, spec)
            result[level] = {
                "level": level,
                "claimed": spec["claimed"],
                "available": not missing,
                "status": STATUS_AVAILABLE if not missing else STATUS_MISSING,
                "missing": missing,
            }
    return result
