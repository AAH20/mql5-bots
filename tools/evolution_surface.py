#!/usr/bin/env python3
"""The EVOLUTION SURFACE — the loop's own state, in the form the product can carry it.

THE THESIS
----------
The product being sold is GOVERNANCE. A governance product that cannot show its own evolution is
missing the thing it sells. The failure ledger, the refusals, the lineage and the eliminated
regions already exist in ``out/wave_evolve*/`` and ``out/wave_loop/`` — records no report read.
This module reads them and produces ONE evolution state: the failure ledger BY CAUSE CLASS, the
refusals WITH THEIR REASONS, the lineage EDGES, the eliminated REGIONS and CELLS, and the CURRENT
``n_trials`` with the deflated-Sharpe bar that N implies.

It is a READER. It re-tunes nothing, it evaluates no candidate and it promotes nothing.

THE HONEST LIMIT, STATED HERE AND IN THE RENDER
----------------------------------------------
The surface reports what has been **TRIED and ELIMINATED** — not a result. A larger eliminated
region is a result of the loop working; it is not a performance claim, and nothing here says the
remainder is profitable. The 14 bots stay WITHHELD.

``None`` = NOT MEASURED, never ``0``. An EMPTY lineage is reported as EMPTY, never omitted. A
MISSING year is MISSING. An artifact that is absent makes its section NOT MEASURED, with the reason
stated — never a zero.

REUSED, NEVER REBUILT
---------------------
* ``tools/enforcement_record.py`` — ``_canon`` / ``_sha256_hex`` / ``seal_commitment`` (the one
  canonical serialisation and seal) and ``AuditChain``. This module defines NO hashing, NO linking
  and NO seal of its own; a second audit mechanism is a defect this repo has already been bitten by.
* ``src/mql5bots/loop/registry.py`` — ``default_registry()`` / ``Registry.n_trials()``: the live
  trial count. It is DERIVED, never typed.
* ``src/mql5bots/loop/deflator.py`` — ``deflation_bar`` / ``expected_max_sharpe``: the bar is
  RECOMPUTED live and must equal the bar the loop's own record published (a test pins this).

RENDERED BY
-----------
``tools/verification_report.py --evolution`` — this module is the reader; the verification
instrument is the one report. There is no second reporting mechanism here.

Run: env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_evolution_surface.py -ra
"""
from __future__ import annotations

import datetime as _dt
import importlib
import importlib.util
import json
import os
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

# Make the repo importable when this file is run directly (``python tools/evolution_surface.py``):
# running a script puts the SCRIPT's dir (tools/) on sys.path[0], not the repo root. conftest.py
# does the same for tests; this is idempotent with it.
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (os.path.join(_ROOT, "src"), _ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

NOT_MEASURED = "NOT MEASURED"
MISSING = "MISSING"

#: The repo root this surface reads by default.
ROOT = _ROOT

#: The loop's artifacts, by role -> repo-relative path. The surface reads THESE and nothing else.
ARTIFACT_PATHS: Dict[str, str] = {
    "failure_ledger": "out/wave_evolve/M1.json",
    "repeat_detector": "out/wave_evolve/M2.json",
    "evolution_report": "out/wave_evolve/M3.json",
    "registry": "out/wave_loop/L1.json",
    "deflator": "out/wave_loop/L2.json",
    "schedule": "out/wave_loop/L3.json",
}

#: The measured nuisance parameters the bar is deflated with. CITED, never invented: the loop's own
#: deflator record names this as its source (``out/wave_loop/L2.json :: nuisance_parameters.source``).
NUISANCE_SOURCE = "out/wave_alpha/A1.json"

HASH_CHAIN_REUSED_FROM = os.path.join("tools", "enforcement_record.py")
SECOND_AUDIT_MECHANISM_BUILT = False

#: The 14 bots stay withheld. A count, cited from the ledger record; it is not a claim about them.
WITHHELD_COUNT_FALLBACK = 14


# ------------------------------------------------------------------ the reused hash chain


def _load_enforcement_record() -> Any:
    """Import ``tools.enforcement_record`` by either route (package import, or file load).

    A script run puts ``sys.path[0]`` at ``tools/`` and not the repo root, so the package import is
    not always available. Both routes yield the same code — this tool reuses, it does not rebuild.
    """
    try:
        from tools import enforcement_record as _er  # type: ignore
        return _er
    except ImportError:
        path = os.path.join(_ROOT, "tools", "enforcement_record.py")
        spec = importlib.util.spec_from_file_location("enforcement_record_reused", path)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod


_ER = _load_enforcement_record()

#: REUSED, not rebuilt: the chain class, the canonical serialisation and the seal.
AuditChain = _ER.AuditChain
_canon = _ER._canon
_sha256_hex = _ER._sha256_hex
seal_commitment = _ER.seal_commitment


# ------------------------------------------------------------------ reading the artifacts


def _read_json(path: str) -> Any:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def load_artifacts(root: Optional[str] = None) -> Dict[str, Any]:
    """Read the loop's artifacts under ``root``. Returns the records with their canonical digests.

    A record that is absent is reported ``present: False`` with ``record``/``digest`` = ``None`` —
    NOT MEASURED, never a zero and never an invented section. The digest is the repo's ONE canonical
    digest (``tools/enforcement_record.py:_canon`` + ``_sha256_hex``), so a reader can see exactly
    which bytes each number came from without a second hashing mechanism existing.
    """
    base = os.path.abspath(root or ROOT)
    artifacts: Dict[str, Any] = {}
    missing: List[str] = []
    for role in sorted(ARTIFACT_PATHS):
        rel = ARTIFACT_PATHS[role]
        path = os.path.join(base, rel)
        if not os.path.isfile(path):
            missing.append(role)
            artifacts[role] = {"path": rel.replace(os.sep, "/"), "present": False,
                               "record": None, "digest": None}
            continue
        try:
            record = _read_json(path)
        except (OSError, ValueError):
            missing.append(role)
            artifacts[role] = {"path": rel.replace(os.sep, "/"), "present": False,
                               "record": None, "digest": None}
            continue
        artifacts[role] = {"path": rel.replace(os.sep, "/"), "present": True, "record": record,
                           "digest": _sha256_hex(_canon(record))}
    return {"root": base, "artifacts": artifacts, "present_count": len(ARTIFACT_PATHS) - len(missing),
            "missing": sorted(missing), "hash_chain_reused_from": HASH_CHAIN_REUSED_FROM.replace(
                os.sep, "/")}


def _record_of(artifacts: Dict[str, Any], role: str) -> Optional[Dict[str, Any]]:
    entry = (artifacts.get("artifacts") or {}).get(role) or {}
    return entry.get("record") if entry.get("present") else None


def _root_of(artifacts: Dict[str, Any]) -> str:
    return str(artifacts.get("root") or ROOT)


# ------------------------------------------------------------------ 1. the failure ledger


def failure_ledger_by_cause_class(artifacts: Dict[str, Any]) -> Dict[str, Any]:
    """The failure ledger grouped BY CAUSE CLASS, with each class's failing check and regions.

    Every class here is one the GATE's own failing checks produced; the ledger deletes nothing, so
    the classes only accumulate. A MISSING year is MISSING, never a loss. An artifact that is absent
    makes the whole section NOT MEASURED (``failure_count`` = ``None``), never 0.
    """
    source = ARTIFACT_PATHS["failure_ledger"].replace(os.sep, "/") + " :: ledger"
    record = _record_of(artifacts, "failure_ledger")
    if not record:
        return {"measured": False, "source": source, "failure_count": None, "class_count": None,
                "by_cause_class": {}, "cause_class_order": [], "regions": [], "missing_years": {},
                "missing_marker": MISSING, "not_measured": {"class": "not measured",
                                                            "candidates": [], "rule": ""},
                "reason": "the failure ledger record is not present under %s" % _root_of(artifacts)}

    entries = list(record.get("ledger") or [])
    meta = record.get("ledger_meta") or {}
    checks = {c.get("class"): c for c in (record.get("cause_classes") or [])}
    order = list(meta.get("cause_class_order") or [])
    per: Dict[str, Dict[str, Any]] = {}
    regions: set = set()
    missing_years: Dict[str, List[int]] = {}
    for entry in entries:
        region = str(entry.get("region"))
        regions.add(region)
        params = entry.get("parameters") or {}
        years = [int(y) for y in (params.get("missing_years") or [])]
        if years:
            missing_years[str(entry.get("candidate_id"))] = years
        for cls in entry.get("cause_classes") or []:
            block = per.setdefault(cls, {"candidates": set(), "cells": set(), "regions": set()})
            block["candidates"].add(str(entry.get("candidate_id")))
            block["cells"].add((str(cls), region))
            block["regions"].add(region)
    for cls in order:
        if cls not in per:
            per[cls] = {"candidates": set(), "cells": set(), "regions": set()}

    by_class: Dict[str, Any] = {}
    for cls in sorted(per, key=lambda c: (order.index(c) if c in order else len(order), c)):
        block = per[cls]
        declared = checks.get(cls) or {}
        by_class[cls] = {
            "candidates": sorted(block["candidates"]),
            "cells": len(block["cells"]),
            "regions": sorted(block["regions"]),
            "failing_check": declared.get("failing_check"),
            "sub_kinds": list(declared.get("sub_kinds") or []),
        }
    nm = by_class.get("not measured") or {"candidates": []}
    return {
        "measured": True,
        "source": source,
        "failure_count": len(entries),
        "class_count": len(by_class),
        "by_cause_class": by_class,
        "cause_class_order": [c for c in order if c in by_class],
        "regions": sorted(regions),
        "missing_years": missing_years,
        "missing_marker": MISSING,
        "not_measured": {
            "class": "not measured",
            "candidates": list(nm.get("candidates") or []),
            "rule": str(meta.get("not_measured_rule") or ""),
        },
        "no_delete": str(meta.get("no_delete") or ""),
        "reason": None,
    }


# ------------------------------------------------------------------ 2. eliminated regions/cells


def eliminated(artifacts: Dict[str, Any]) -> Dict[str, Any]:
    """The regions and cells the loop has ELIMINATED: one cell = one (cause class, region) pair.

    The loop cannot re-enter a cell without declaring what changed, so the count of cells is the
    count of distinct ways this search has already been shown not to work in the regions it entered.
    The eliminated set only accumulates: no failure is deleted.
    """
    source = ARTIFACT_PATHS["failure_ledger"].replace(os.sep, "/") + " :: ledger"
    record = _record_of(artifacts, "failure_ledger")
    if not record:
        return {"measured": False, "source": source, "cells": [], "cell_count": None, "regions": [],
                "region_count": None,
                "reason": "the failure ledger record is not present under %s" % _root_of(artifacts)}
    cells: set = set()
    per_region: Dict[str, Dict[str, Any]] = {}
    for entry in (record.get("ledger") or []):
        region = str(entry.get("region"))
        block = per_region.setdefault(region, {"candidates": set(), "cause_classes": set(),
                                               "cells": set()})
        block["candidates"].add(str(entry.get("candidate_id")))
        for cls in entry.get("cause_classes") or []:
            cells.add((str(cls), region))
            block["cells"].add((str(cls), region))
            block["cause_classes"].add(str(cls))
    regions = [{"region": r,
                "cells": len(per_region[r]["cells"]),
                "candidates": sorted(per_region[r]["candidates"]),
                "cause_classes": sorted(per_region[r]["cause_classes"])}
               for r in sorted(per_region)]
    return {"measured": True, "source": source,
            "cells": sorted(cells),
            "cell_count": len(cells),
            "regions": regions,
            "region_count": len(regions),
            "reason": None}


# ------------------------------------------------------------------ 3. refusals


def _refusal_sources(artifacts: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Every refusal the loop has recorded, by the guard that made it. Returns (sources, missing)."""
    sources: List[Dict[str, Any]] = []
    missing: List[str] = []

    detector = _record_of(artifacts, "repeat_detector")
    if detector:
        entries = list(detector.get("refusal_records") or [])
        module = str((detector.get("artifacts") or {}).get("module")
                     or "src/mql5bots/loop/repeat_detector.py")
        sources.append({
            "name": "repeat detector",
            "guard": module + " (the repeat detector's own refusal)",
            "record": ARTIFACT_PATHS["repeat_detector"].replace(os.sep, "/") + " :: refusal_records",
            "count": len(entries),
            "entries": entries,
            "reasons": [str(e.get("reason") or "") for e in entries],
            "measured": True,
        })
    else:
        missing.append("repeat detector")

    report = _record_of(artifacts, "evolution_report")
    guard = (report or {}).get("refusals") or {}
    landed = guard.get("landed_reentry_guard") or {}
    if report and landed:
        entries = list(landed.get("refusals") or [])
        sources.append({
            "name": "re-entry guard",
            "guard": str(landed.get("guard") or "src/mql5bots/loop/deflator.py:reenter"),
            "record": (ARTIFACT_PATHS["evolution_report"].replace(os.sep, "/")
                       + " :: refusals.landed_reentry_guard.refusals"),
            "count": int(landed.get("refusal_count", len(entries))),
            "entries": entries,
            "reasons": [str(e.get("reason") or "") for e in entries],
            "measured": True,
        })
    else:
        missing.append("re-entry guard")

    schedule = _record_of(artifacts, "schedule")
    promote = (schedule or {}).get("never_promotes_on_raw_return") or {}
    if schedule and promote:
        refused = [c for c in (promote.get("cases") or [])
                   if str(c.get("outcome") or "").upper().startswith("REFUSED")]
        sources.append({
            "name": "raw-return promotion guard",
            "guard": str(promote.get("guard") or "tools/loop_schedule.py:disposition_for"),
            "record": (ARTIFACT_PATHS["schedule"].replace(os.sep, "/")
                       + " :: never_promotes_on_raw_return.cases"),
            "count": len(refused),
            "entries": refused,
            "reasons": [str(c.get("outcome") or "") for c in refused],
            "measured": True,
        })
    else:
        missing.append("raw-return promotion guard")

    return sources, missing


def refusals(artifacts: Dict[str, Any]) -> Dict[str, Any]:
    """The refusals, counted, each with the guard that made it and the reason it recorded.

    A refusal is EVIDENCE THE LOOP LEARNED, so it is reported with its reason rather than as a bare
    count. When no refusal record is present the section is NOT MEASURED (``total`` = ``None``),
    never 0: "no record" and "no refusals" are different facts.
    """
    sources, missing = _refusal_sources(artifacts)
    if not sources:
        return {"measured": False, "sources": [], "total": None, "not_measured_sources": missing,
                "reason": "no refusal record is present under %s" % _root_of(artifacts)}
    return {"measured": True, "sources": sources, "total": sum(s["count"] for s in sources),
            "not_measured_sources": missing,
            "reason": ("a refusal is recorded as a refusal: it is the evidence the loop learned, "
                       "and a refusal that is not written down cannot be told from a repeat that "
                       "was never attempted")}


# ------------------------------------------------------------------ 4. lineage


def _live_registry() -> Tuple[Any, Optional[str]]:
    """The live registry, or ``(None, why)``. ``n_trials`` is DERIVED from it, never typed."""
    try:
        mod = importlib.import_module("mql5bots.loop.registry")
        return mod.default_registry(), None
    except Exception as exc:                                     # noqa: BLE001 - report, don't crash
        return None, "%s: %s" % (type(exc).__name__, exc)


def _registry_citation_edges(registry: Any) -> Optional[List[Dict[str, Any]]]:
    """Edges read off the LIVE registry: a candidate that cites the failure it came from.

    A re-entry writes ``params.reentry_of``; nothing else in the candidate shape carries a citation,
    so this is the whole registry-derived edge set. It is EMPTY today and reported as EMPTY.
    ``None`` — NOT MEASURED — when the registry could not be read at all: an unread registry is not
    a registry with no citations.
    """
    if registry is None:
        return None
    edges: List[Dict[str, Any]] = []
    try:
        candidates = registry.all()
    except Exception:                                            # noqa: BLE001
        return None
    for cand in candidates:
        params = getattr(cand, "params", None) or {}
        origin = params.get("reentry_of") if hasattr(params, "get") else None
        if origin:
            edges.append({"from": str(origin), "to": str(cand.id), "kind": "reentry",
                          "outcome": "REGISTERED", "cause_class": None, "region": None,
                          "what_changed": params.get("what_changed"),
                          "source": "mql5bots.loop.registry:default_registry() :: params.reentry_of"})
    return sorted(edges, key=lambda e: (e["from"], e["to"]))


def lineage(artifacts: Dict[str, Any], registry_edges: Optional[List[Dict[str, Any]]] = None
            ) -> Dict[str, Any]:
    """The lineage EDGES: which candidate came from which failure, and what happened to it.

    Three kinds, each with its own source:

    * DETECTOR edges — a candidate the repeat detector stopped because its (cause class, parameter
      region) matched a retired failure. The edge runs failure -> candidate, outcome REFUSED.
    * ADMISSION edges — a candidate ADMITTED as a derivation, i.e. one that cited a failure. This set
      is EMPTY today: no candidate has yet been admitted as a derivation of a failure, and an empty
      edge set is reported as EMPTY rather than omitted.
    * RE-ENTRY edges — a retired candidate re-entered under a new declared hypothesis (a NEW trial,
      so ``n_trials`` grows and the bar moves).

    An artifact that is absent makes the section NOT MEASURED (``edge_count`` = ``None``), never 0.
    """
    detector_rec = _record_of(artifacts, "repeat_detector")
    report = _record_of(artifacts, "evolution_report")
    if not detector_rec and not report:
        return {"measured": False, "edges": [], "edge_count": None, "complete": False,
                "detector_edges": [], "detector_edge_count": None, "admission_edges": [],
                "admission_edge_count": None, "reentry_edges": [], "reentry_edge_count": None,
                "registry_citation_edges": [], "registry_citation_edge_count": None,
                "empty_categories": [],
                "not_measured_categories": ["detector_edges", "admission_edges", "reentry_edges",
                                            "registry_citation_edges"],
                "candidates_examined": None,
                "reason": "no lineage record is present under %s" % _root_of(artifacts)}

    detector_edges: List[Dict[str, Any]] = []
    admission_edges: List[Dict[str, Any]] = []
    if detector_rec:
        src = ARTIFACT_PATHS["repeat_detector"].replace(os.sep, "/") + " :: refusal_records"
        for entry in (detector_rec.get("refusal_records") or []):
            for origin in (entry.get("matched_failures") or []):
                detector_edges.append({
                    "from": str(origin), "to": str(entry.get("candidate_id")),
                    "kind": str(entry.get("kind")), "outcome": "REFUSED",
                    "cause_class": entry.get("cause_class"),
                    "region": entry.get("parameter_region"), "source": src})
        asrc = ARTIFACT_PATHS["repeat_detector"].replace(os.sep, "/") + " :: admission_records"
        for entry in (detector_rec.get("admission_records") or []):
            for origin in (entry.get("addresses") or []):
                admission_edges.append({
                    "from": str(origin), "to": str(entry.get("candidate_id")),
                    "kind": "admission", "outcome": "ADMITTED",
                    "cause_class": entry.get("cause_class"),
                    "region": entry.get("parameter_region"), "source": asrc})

    reentry_edges: List[Dict[str, Any]] = []
    if report:
        landed = ((report.get("refusals") or {}).get("landed_reentry_guard")) or {}
        src = (ARTIFACT_PATHS["evolution_report"].replace(os.sep, "/")
               + " :: refusals.landed_reentry_guard.admitted")
        for entry in (landed.get("admitted") or []):
            reentry_edges.append({
                "from": str(entry.get("reentry_of")), "to": str(entry.get("new_candidate")),
                "kind": "reentry", "outcome": "ADMITTED", "cause_class": None, "region": None,
                "version": entry.get("version"), "n_trials_after": entry.get("n_trials_after"),
                "source": src})

    edges = sorted(detector_edges + admission_edges + reentry_edges + (registry_edges or []),
                   key=lambda e: (e.get("kind") or "", e.get("from") or "", e.get("to") or ""))
    detector_count = len(detector_edges) if detector_rec else None
    admission_count = len(admission_edges) if detector_rec else None
    reentry_count = len(reentry_edges) if report else None
    registry_count = len(registry_edges) if registry_edges is not None else None
    named = (("detector_edges", detector_count), ("admission_edges", admission_count),
             ("reentry_edges", reentry_count), ("registry_citation_edges", registry_count))
    empty = [name for name, count in named if count == 0]
    not_measured = [name for name, count in named if count is None]
    examined = (report or {}).get("lineage", {}).get("candidates_examined")
    return {
        "measured": True,
        "edges": edges,
        "edge_count": len(edges),
        "complete": not not_measured,
        "detector_edges": detector_edges,
        "detector_edge_count": detector_count,
        "admission_edges": admission_edges,
        "admission_edge_count": admission_count,
        "reentry_edges": reentry_edges,
        "reentry_edge_count": reentry_count,
        "registry_citation_edges": list(registry_edges) if registry_edges is not None else [],
        "registry_citation_edge_count": registry_count,
        "empty_categories": empty,
        "not_measured_categories": not_measured,
        "candidates_examined": examined,
        "reason": None,
        "note": ("an EMPTY edge set is reported as EMPTY, never omitted: no candidate has yet been "
                 "ADMITTED as a derivation of a failure, and that is the measured state of the loop "
                 "rather than a gap in this surface"),
    }


# ------------------------------------------------------------------ 5. n_trials and the bar


def _bar_at(n_trials: Optional[float], nuisance: Dict[str, Any],
            threshold: Optional[float]) -> Tuple[Optional[float], Optional[float], Optional[str]]:
    """``(bar, expected_max_sharpe, reason)`` — RECOMPUTED live by the loop's own deflator.

    The bar is the RAW annualised Sharpe a candidate must reach for the gate's deflated-Sharpe
    condition to hold at this ``n_trials``, holding the measured nuisance parameters fixed. It is a
    measurement of the family's breadth, not an invented constant. Any missing input (or an
    unimportable deflator) yields ``None`` = NOT MEASURED, never 0.
    """
    if n_trials is None or not nuisance:
        return None, None, "no trial count or no measured nuisance parameters are available"
    try:
        mod = importlib.import_module("mql5bots.loop.deflator")
    except Exception as exc:                                     # noqa: BLE001
        return None, None, "the loop deflator could not be imported: %s" % exc
    kwargs = dict(trial_sharpe_variance=nuisance.get("trial_sharpe_variance"),
                  sample_length=nuisance.get("sample_length"), skew=nuisance.get("skew"),
                  kurtosis=nuisance.get("raw_kurtosis"))
    if any(v is None for v in kwargs.values()):
        return None, None, "a measured nuisance parameter is absent: %r" % sorted(kwargs)
    target = 0.97 if threshold is None else float(threshold)
    try:
        bar = mod.deflation_bar(n_trials=float(n_trials), target=target, **kwargs)
        ems = mod.expected_max_sharpe(float(n_trials), nuisance.get("trial_sharpe_variance"))
    except Exception as exc:                                     # noqa: BLE001
        return None, None, "the bar could not be computed: %s" % exc
    return bar, ems, None


def deflation_state(artifacts: Dict[str, Any], registry: Any = None) -> Dict[str, Any]:
    """The CURRENT ``n_trials`` and the deflated-Sharpe bar it implies, with the bar's movement.

    ``n_trials`` is DERIVED from the registry (``registry.n_trials()``), never typed; the bar is
    RECOMPUTED live with the loop's own deflator and the measured nuisance parameters. The ladder
    carries every REAL family size the artifacts and the live registry hold, so a reader can see the
    bar RISE as the family grows. When the artifacts are absent — or the nuisance parameters were
    never measured — the bar is ``None`` (NOT MEASURED), never 0.
    """
    registry_rec = _record_of(artifacts, "registry")
    deflator_rec = _record_of(artifacts, "deflator")
    report = _record_of(artifacts, "evolution_report")
    if not registry_rec or not deflator_rec:
        return {"measured": False, "n_trials": None, "n_trials_source": None,
                "n_trials_measured": False, "threshold": None, "bar": None, "bar_measured": False,
                "expected_max_sharpe": None, "nuisance": {}, "ladder": [], "rising": None,
                "recorded_movement": {}, "gate_definition": None, "definition": "",
                "reason": ("the loop's registry/deflator artifacts are not present under %s: the "
                           "bar is NOT MEASURED rather than taken from an unrelated tree"
                           % _root_of(artifacts))}

    threshold = deflator_rec.get("deflated_sharpe_threshold")
    nuisance: Dict[str, Any] = {}
    nuisance_path = os.path.join(_root_of(artifacts), NUISANCE_SOURCE)
    if os.path.isfile(nuisance_path):
        try:
            a1 = _read_json(nuisance_path)
            nuisance = dict(((a1.get("gate_evidence") or {}).get("deflated_sharpe_inputs")) or {})
        except (OSError, ValueError):
            nuisance = {}
    if nuisance:
        nuisance["source"] = NUISANCE_SOURCE.replace(os.sep, "/") + \
            " :: gate_evidence.deflated_sharpe_inputs"

    seed_n = registry_rec.get("registry", {}).get("candidate_count")
    live_n: Optional[int] = None
    live_error: Optional[str] = None
    if registry is None:
        registry, live_error = _live_registry()
    if registry is not None:
        try:
            live_n = int(registry.n_trials())
        except Exception as exc:                                 # noqa: BLE001
            live_error = "%s: %s" % (type(exc).__name__, exc)
    n_trials_source = "registry.n_trials()" if live_n is not None else (
        "%s :: registry.n_trials_derived" % ARTIFACT_PATHS["registry"].replace(os.sep, "/"))
    n_trials = live_n if live_n is not None else (
        int(seed_n) if seed_n is not None else registry_rec.get("registry", {}).get("n_trials_derived"))

    movement = deflator_rec.get("bar_movement") or {}
    landed = ((report or {}).get("refusals") or {}).get("landed_reentry_guard") or {}
    reentry_n = [int(e["n_trials_after"]) for e in (landed.get("admitted") or [])
                 if e.get("n_trials_after") is not None]

    tags: Dict[int, List[str]] = {}
    if seed_n is not None:
        tags.setdefault(int(seed_n), []).append("L1.json :: registry.candidate_count")
    if live_n is not None:
        tags.setdefault(int(live_n), []).append("registry.n_trials() (the live registry)")
    if movement.get("n_trials_before") is not None:
        tags.setdefault(int(movement["n_trials_before"]), []).append("L2.json :: before")
    if movement.get("n_trials_after") is not None:
        tags.setdefault(int(movement["n_trials_after"]), []).append("L2.json :: after")
    for n in reentry_n:
        tags.setdefault(n, []).append("M3.json :: re-entry admitted")

    ladder: List[Dict[str, Any]] = []
    for n in sorted(tags):
        bar, ems, why = _bar_at(float(n), nuisance, threshold)
        ladder.append({"n_trials": n, "deflated_sharpe_bar": bar, "expected_max_sharpe": ems,
                       "label": "; ".join(sorted(tags[n])), "measured": bar is not None,
                       "reason": why})

    bar, ems, bar_reason = _bar_at(float(n_trials) if n_trials is not None else None, nuisance,
                                   threshold)
    bars = [p["deflated_sharpe_bar"] for p in ladder]
    rising = (all(b is not None for b in bars) and len(bars) >= 2
              and bars == sorted(bars) and bars[-1] > bars[0])
    return {
        "measured": True,
        "n_trials": n_trials,
        "n_trials_source": n_trials_source,
        "n_trials_measured": n_trials is not None,
        "registry_error": live_error,
        "threshold": threshold,
        "bar": bar,
        "bar_measured": bar is not None,
        "expected_max_sharpe": ems,
        "nuisance": nuisance,
        "ladder": ladder,
        "rising": rising,
        "recorded_movement": dict(movement),
        "gate_definition": (registry_rec.get("runner") or {}).get("gate_definition"),
        "definition": str(deflator_rec.get("what_is_the_bar") or ""),
        "reason": bar_reason,
        "note": ("the bar moves WITHOUT anyone remembering to update it, because n_trials is read "
                 "from the registry: a family that grows cannot test a new candidate against an "
                 "un-deflated bar"),
    }


# ------------------------------------------------------------------ 6. the cross-check


def cross_check(artifacts: Dict[str, Any], ledger: Dict[str, Any], elim: Dict[str, Any],
                ref: Dict[str, Any], lin: Dict[str, Any], defl: Dict[str, Any]) -> Dict[str, Any]:
    """Reconcile the surface's OWN derivations against the counts the loop's records published.

    The surface derives its numbers from the primary records; the loop published its own counts in
    the ledger's meta and the evolution report. They must agree. A disagreement is reported as a
    defect (``agrees`` false) rather than smoothed over.
    """
    ledger_rec = _record_of(artifacts, "failure_ledger") or {}
    report = _record_of(artifacts, "evolution_report") or {}
    meta = ledger_rec.get("ledger_meta") or {}
    published_lin = (report.get("lineage") or {})
    published_ref = (report.get("refusals") or {})
    checks: List[Dict[str, Any]] = []

    def add(name: str, derived: Any, published: Any, source: str) -> None:
        if published is None:
            return
        checks.append({"check": name, "derived": derived, "published": published, "source": source,
                       "ok": bool(derived == published)})

    add("failure_count", ledger.get("failure_count"), meta.get("failure_count"),
        ARTIFACT_PATHS["failure_ledger"].replace(os.sep, "/") + " :: ledger_meta.failure_count")
    add("cells_eliminated", elim.get("cell_count"), meta.get("cells_eliminated"),
        ARTIFACT_PATHS["failure_ledger"].replace(os.sep, "/") + " :: ledger_meta.cells_eliminated")
    add("regions_eliminated", elim.get("region_count"), meta.get("regions_eliminated"),
        ARTIFACT_PATHS["failure_ledger"].replace(os.sep, "/") + " :: ledger_meta.regions_eliminated")
    add("detector_edge_count", lin.get("detector_edge_count"), published_lin.get("detector_edge_count"),
        ARTIFACT_PATHS["evolution_report"].replace(os.sep, "/") + " :: lineage.detector_edge_count")
    add("registry_edge_count", lin.get("registry_citation_edge_count"),
        published_lin.get("registry_edge_count"),
        ARTIFACT_PATHS["evolution_report"].replace(os.sep, "/") + " :: lineage.registry_edge_count")
    repeat = [s for s in (ref.get("sources") or []) if s["name"] == "repeat detector"]
    add("repeat_detector_refusals", repeat[0]["count"] if repeat else None,
        ((published_ref.get("repeat_detector") or {}).get("refusals_recorded")),
        ARTIFACT_PATHS["evolution_report"].replace(os.sep, "/")
        + " :: refusals.repeat_detector.refusals_recorded")

    # the bar is RECOMPUTED live: it must equal the bar the loop's own deflator record published
    movement = (defl.get("recorded_movement") or {})
    n_before = movement.get("n_trials_before")
    published_bar = movement.get("deflated_sharpe_bar_before")
    derived_bar = next((p["deflated_sharpe_bar"] for p in (defl.get("ladder") or [])
                        if p["n_trials"] == n_before), None)
    if published_bar is not None and derived_bar is not None:
        same = abs(float(derived_bar) - float(published_bar)) < 1e-12
        checks.append({"check": "bar_at_recorded_n_trials", "derived": derived_bar,
                       "published": published_bar,
                       "source": ARTIFACT_PATHS["deflator"].replace(os.sep, "/")
                       + " :: bar_movement.deflated_sharpe_bar_before",
                       "ok": bool(same)})

    disagreements = [c for c in checks if not c["ok"]]
    return {"checks": checks, "disagreements": disagreements, "agrees": not disagreements,
            "note": ("the surface derives from the primary records; where the loop published its own "
                     "count, the two must agree, and a disagreement is reported rather than smoothed "
                     "over")}


# ------------------------------------------------------------------ 7. the whole state


def build_evolution_state(root: Optional[str] = None, registry: Any = None) -> Dict[str, Any]:
    """The whole evolution state: ledger, refusals, lineage, eliminated regions, and the bar.

    Reads the loop's artifacts under ``root`` (the repo by default) and DERIVES every number. It is
    a reporting surface: it re-tunes nothing, evaluates no candidate and promotes nothing. The 14
    bots stay WITHHELD and no performance claim is made.
    """
    artifacts = load_artifacts(root)
    ledger = failure_ledger_by_cause_class(artifacts)
    elim = eliminated(artifacts)
    ref = refusals(artifacts)
    if registry is None:
        registry, _err = _live_registry()
    lin = lineage(artifacts, _registry_citation_edges(registry))
    defl = deflation_state(artifacts, registry=registry)
    withheld_rec = (_record_of(artifacts, "failure_ledger") or {}).get("withheld") or {}
    return {
        "product": ("the evolution surface — the loop's own state: what it has TRIED and what it "
                    "has ELIMINATED"),
        "generated_at": _dt.datetime.now(_dt.timezone.utc).isoformat(),
        "root": artifacts["root"],
        "sources": artifacts,
        "failure_ledger": ledger,
        "eliminated": elim,
        "refusals": ref,
        "lineage": lin,
        "deflation": defl,
        "cross_check": cross_check(artifacts, ledger, elim, ref, lin, defl),
        "withheld": {
            "bots_withheld": bool(withheld_rec.get("bots_withheld", True)),
            "count_withheld": int(withheld_rec.get("count_withheld", WITHHELD_COUNT_FALLBACK)),
            "no_candidate_promoted": bool(withheld_rec.get("no_candidate_promoted", True)),
        },
        "what_this_is_not": (
            "The surface reports what has been TRIED and ELIMINATED — not a result. A larger "
            "eliminated region is the loop working, and it is not a performance claim: nothing here "
            "says the remainder is profitable, and no candidate is promoted. The 14 bots stay "
            "WITHHELD."),
        "evidence_boundary": (
            "MEASURED HERE: the failure ledger by cause class, the refusals with their recorded "
            "reasons, the lineage edges, the eliminated regions and cells, and the deflated-Sharpe "
            "bar recomputed live at the registry-derived n_trials. NOT MEASURED HERE: no candidate "
            "is evaluated, no backtest is run, no market data is fetched and nothing is promoted. "
            "The surface is a READER of the loop's own records; where a record is absent its "
            "section is NOT MEASURED, never zero."),
        "no_performance_claim": (
            "This surface makes no performance claim and no superlative. It counts what the loop "
            "has tried, what it refused and why, and what it has eliminated."),
    }


# ------------------------------------------------------------------ 8. rendering


def _clip(text: str, width: int) -> str:
    """One line, never wider than ``width``. A clipped line is marked so it is not read as whole."""
    text = text.replace("\n", " ")
    if len(text) <= width:
        return text
    return text[:max(0, width - 1)] + "…"


def _fmt(value: Optional[float], spec: str = "%.4f") -> str:
    return NOT_MEASURED if value is None else (spec % value)


def _count(value: Optional[int]) -> str:
    """A count that was never measured is NOT MEASURED, never 0."""
    return NOT_MEASURED if value is None else str(value)


def render_evolution(state: Dict[str, Any], width: int = 100) -> str:
    """The printed evolution surface: ledger, eliminated regions, refusals, lineage, the bar.

    Every line respects ``width``. ``None`` prints NOT MEASURED, never 0.00. An empty lineage prints
    EMPTY (0). A MISSING year prints MISSING. The closing block states the honest limit: this reports
    what has been TRIED and ELIMINATED, not a result.
    """
    W = max(40, int(width))
    L: List[str] = []
    add = lambda line: L.append(_clip(line, W))                  # noqa: E731
    add("=" * W)
    add("SYSTEM B — EVOLUTION SURFACE (what the loop has TRIED and ELIMINATED)")
    add("root: %s" % state.get("root"))
    add("=" * W)

    # ---- sources
    add("SOURCES (each with the repo's one canonical digest, reused from tools/enforcement_record.py)")
    for role in sorted(state["sources"]["artifacts"]):
        entry = state["sources"]["artifacts"][role]
        if entry["present"]:
            add("  %-18s %-32s %s" % (role, entry["path"], entry["digest"][:16]))
        else:
            add("  %-18s %-32s %s" % (role, entry["path"], MISSING))

    # ---- 1. the failure ledger
    led = state["failure_ledger"]
    add("")
    add("-" * W)
    add("1. FAILURE LEDGER BY CAUSE CLASS — every failure kept, with the check behind it")
    add("-" * W)
    if not led["measured"]:
        add("  NOT MEASURED: %s" % led["reason"])
    else:
        add("  %-34s %6s %6s %6s" % ("CAUSE CLASS", "CANDS", "CELLS", "REGNS"))
        for cls in led["cause_class_order"]:
            block = led["by_cause_class"][cls]
            add("  %-34s %6d %6d %6d" % (cls, len(block["candidates"]), block["cells"],
                                         len(block["regions"])))
        add("  failures recorded: %d   cause classes: %d   regions: %d"
            % (led["failure_count"], led["class_count"], len(led["regions"])))
        for cls in led["cause_class_order"]:
            add("    %s :: %s" % (cls, led["by_cause_class"][cls]["failing_check"]))
        for cand in sorted(led["missing_years"]):
            add("  %s %s (no data served, never a loss): %s"
                % (MISSING, cand, ", ".join(str(y) for y in led["missing_years"][cand])))
        add("  NOT MEASURED (never a passing 0): %s" % ", ".join(led["not_measured"]["candidates"]))

    # ---- 2. eliminated regions and cells
    elim = state["eliminated"]
    add("")
    add("-" * W)
    add("2. ELIMINATED REGIONS AND CELLS — a cell is one (cause class, parameter region) pair")
    add("-" * W)
    if not elim["measured"]:
        add("  NOT MEASURED: %s" % elim["reason"])
    else:
        add("  cells eliminated: %d   regions eliminated: %d"
            % (elim["cell_count"], elim["region_count"]))
        for reg in elim["regions"]:
            add("  region %s" % reg["region"])
            add("      cells=%d  cause classes=%s" % (reg["cells"], ", ".join(reg["cause_classes"])))
            add("      candidates=%s" % ", ".join(reg["candidates"]))

    # ---- 3. refusals
    ref = state["refusals"]
    add("")
    add("-" * W)
    add("3. REFUSALS — each with the guard that made it and the reason it recorded")
    add("-" * W)
    if not ref["measured"]:
        add("  NOT MEASURED: %s" % ref["reason"])
    else:
        for src in ref["sources"]:
            add("  %s: count=%d" % (src["name"], src["count"]))
            add("      guard : %s" % src["guard"])
            add("      record: %s" % src["record"])
            for reason in src["reasons"]:
                add("      - %s" % reason)
        add("  refusals recorded in total: %d" % ref["total"])
        if ref["not_measured_sources"]:
            add("  NOT MEASURED (no record present): %s" % ", ".join(ref["not_measured_sources"]))

    # ---- 4. lineage
    lin = state["lineage"]
    add("")
    add("-" * W)
    add("4. LINEAGE — failure -> candidate, and what happened to it")
    add("-" * W)
    if not lin["measured"]:
        add("  NOT MEASURED: %s" % lin["reason"])
    else:
        for edge in lin["edges"]:
            add("  %s -> %s  [%s / %s]  %s"
                % (edge.get("from"), edge.get("to"), edge.get("kind"), edge.get("outcome"),
                   edge.get("source")))
        add("  detector edges: %s   re-entry edges: %s   admission edges: %s   registry citation "
            "edges: %s" % (_count(lin["detector_edge_count"]), _count(lin["reentry_edge_count"]),
                           _count(lin["admission_edge_count"]),
                           _count(lin["registry_citation_edge_count"])))
        for name in ("registry_citation_edges", "admission_edges", "detector_edges",
                     "reentry_edges"):
            if name in lin["empty_categories"]:
                add("  %s: EMPTY (0)" % name)
            elif name in lin["not_measured_categories"]:
                add("  %s: %s" % (name, NOT_MEASURED))
        add("  %s" % lin["note"])

    # ---- 5. n_trials and the bar
    d = state["deflation"]
    add("")
    add("-" * W)
    add("5. DEFLATION — the current n_trials and the deflated-Sharpe bar it implies")
    add("-" * W)
    if not d["measured"]:
        add("  NOT MEASURED: %s" % d["reason"])
    else:
        add("  n_trials=%s   (source: %s — never typed)"
            % (d["n_trials"] if d["n_trials"] is not None else NOT_MEASURED, d["n_trials_source"]))
        add("  gate: deflated Sharpe Phi(z) >= %s" % _fmt(d["threshold"], "%.2f"))
        add("  deflated-Sharpe bar at n_trials=%s: %s  (expected max Sharpe under the null: %s)"
            % (d["n_trials"] if d["n_trials"] is not None else NOT_MEASURED,
               _fmt(d["bar"]), _fmt(d["expected_max_sharpe"])))
        add("  the bar RISES as the family grows (nuisance parameters held fixed):")
        for point in d["ladder"]:
            add("    n_trials=%-4s bar=%s  expected_max_sharpe=%s"
                % (point["n_trials"], _fmt(point["deflated_sharpe_bar"]),
                   _fmt(point["expected_max_sharpe"])))
            add("        recorded as: %s" % point["label"])
        if d["bar"] is None and d["reason"]:
            add("  the bar is NOT MEASURED: %s" % d["reason"])
        mv = d["recorded_movement"]
        if mv:
            add("  recorded movement (%s): n_trials %s -> %s, bar %s -> %s, delta %s"
                % (ARTIFACT_PATHS["deflator"].replace(os.sep, "/"),
                   mv.get("n_trials_before"), mv.get("n_trials_after"),
                   _fmt(mv.get("deflated_sharpe_bar_before")),
                   _fmt(mv.get("deflated_sharpe_bar_after")), _fmt(mv.get("delta_bar"))))
        add("  %s" % d["note"])

    # ---- 6. the honest limit
    add("")
    add("-" * W)
    add("6. THE HONEST LIMIT")
    add("-" * W)
    add("  %s" % state["what_this_is_not"])
    add("  bots withheld: %d   no candidate promoted: %s"
        % (state["withheld"]["count_withheld"], state["withheld"]["no_candidate_promoted"]))
    cc = state["cross_check"]
    add("  cross-check against the loop's published counts: %s (%d check(s), %d disagreement(s))"
        % ("AGREES" if cc["agrees"] else "DISAGREES", len(cc["checks"]),
           len(cc["disagreements"])))
    add("=" * W)
    return "\n".join(L)


# ------------------------------------------------------------------ 9. panel rows


def panel_rows(state: Dict[str, Any], width: int = 34) -> List[Tuple[str, str]]:
    """The surface as label/value rows a READ-ONLY panel can render.

    The console's panels render fixed-width rows and the console's rule is that a value which cannot
    be computed is the literal ``NOT MEASURED`` — never a fabricated ``0.00``. The rows below obey
    that rule, so the evolution state can be carried by a panel without the panel inventing a zero.
    """
    led = state["failure_ledger"]
    elim = state["eliminated"]
    ref = state["refusals"]
    lin = state["lineage"]
    d = state["deflation"]

    def count(value: Optional[int]) -> str:
        return NOT_MEASURED if value is None else str(value)

    return [
        ("evolution failures", count(led.get("failure_count"))),
        ("evolution cells eliminated", count(elim.get("cell_count"))),
        ("evolution regions eliminated", count(elim.get("region_count"))),
        ("evolution refusals", count(ref.get("total"))),
        ("evolution lineage edges", count(lin.get("edge_count"))),
        ("evolution admitted citations", count(lin.get("admission_edge_count"))),
        ("evolution n_trials", count(d.get("n_trials"))),
        ("evolution deflated-Sharpe bar", _fmt(d.get("bar"))),
        ("evolution bar threshold", _fmt(d.get("threshold"), "%.2f")),
        ("evolution bots withheld", count(state["withheld"].get("count_withheld"))),
    ]


if __name__ == "__main__":                                       # pragma: no cover
    # The canonical surface is rendered by tools/verification_report.py --evolution; this is a
    # convenience for a reader at a shell, not a second reporting mechanism.
    import argparse

    ap = argparse.ArgumentParser(prog="evolution_surface",
                                 description="the loop's evolution state (see "
                                             "tools/verification_report.py --evolution)")
    ap.add_argument("--root", default=None)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    _state = build_evolution_state(root=args.root)
    if args.json:
        print(json.dumps(_state, indent=2, sort_keys=True, default=str))
    else:
        print(render_evolution(_state))
    raise SystemExit(0 if _state["sources"]["present_count"] else 2)
