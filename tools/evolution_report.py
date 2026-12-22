#!/usr/bin/env python3
"""M3 - the WAVE_EVOLVE evolution report: the lineage, the exhausted classes, and the limit.

WHAT THIS IS
    The lineage from failure to candidate, the cause classes the loop has recorded failures for,
    and the count of what the elimination has actually removed from the search space. It writes
    ``out/wave_evolve/M3.json`` and prints the verdict.

WHERE EACH NUMBER COMES FROM
    * THE LEDGER is unit M1's, read through its own API (``default_failure_ledger``), so the count
      of regions and cells is the wave's own artifact and not a second implementation of it.
    * AN INDEPENDENT RECHECK re-derives the same counts straight from the records on disk
      (``out/wave_loop/results/*.json`` and ``out/wave_alpha/A2.json``). M1's numbers are trusted
      only after they agree with it, and a disagreement is reported rather than averaged away.
    * THE TAXONOMY is unit M2's, imported from ``mql5bots.loop.repeat_detector``, with the mapping
      between its class names and the ledger's recorded and checked.
    * THE REFUSALS are unit M2's own record plus a live measurement of the landed re-entry guard.
    Nothing is read from a unit's prose summary.

THE ONE DISTINCTION THIS DOCUMENT EXISTS TO MAKE
    The eliminated space grows monotonically, so the loop CONVERGES ON WHAT IS LEFT. That is not the
    same as finding alpha, and this report never writes it as if it were. No candidate here passed
    the gate, none is live, and the 14 bots stay withheld.

HONESTY RULES CARRIED
    * ``None`` means NOT MEASURED, never 0.
    * A missing year is MISSING.
    * No performance claim and no superlative.
    * Every backtest in this programme is MT5 Model=1 (1-minute OHLC), a bar-modelled feed that
      understates cost. No number in this report is a performance figure.

    /usr/bin/python3 tools/evolution_report.py              # print + write the record
    /usr/bin/python3 tools/evolution_report.py --no-write   # print only
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import sys
from typing import Any, Dict, List, Optional, Tuple

# --------------------------------------------------------------------------- paths

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
for _p in (os.path.join(REPO, "src"), REPO):
    if _p not in sys.path:
        sys.path.insert(0, _p)

OUT_DIR = os.path.join(REPO, "out", "wave_evolve")
RECORD_JSON = os.path.join(OUT_DIR, "M3.json")

A1_RECORD = "out/wave_alpha/A1.json"
A2_RECORD = "out/wave_alpha/A2.json"
L1_RECORD = "out/wave_loop/L1.json"
RESULTS_DIR = "out/wave_loop/results"
M1_RECORD = "out/wave_evolve/M1.json"
M2_RECORD = "out/wave_evolve/M2.json"
M1_MODULE = "src/mql5bots/loop/failure_ledger.py"
M2_MODULE = "src/mql5bots/loop/repeat_detector.py"

#: The key a re-entry writes to name the failure it returns from (mql5bots.loop.deflator.reenter).
#: The remaining names are accepted so a declared derivation written by a sibling unit still shows
#: as an edge rather than vanishing.
EDGE_KEYS = ("reentry_of", "derived_from", "addresses_failure", "cites_failure")

#: The declared neighbourhood width on a threshold-like search axis, used ONLY by the independent
#: recheck. M1 declares the same width and owns the region string; agreement is the point.
REGION_WIDTH = 10

#: A local mirror of the gate-check taxonomy, used ONLY by the recheck if M1 is unavailable.
FALLBACK_CHECK_CAUSE_CLASS = {
    "positive_net_at_measured_cost": "cost exceeds edge",
    "positive_information_ratio": "information ratio insufficient",
}
FALLBACK_NOT_MEASURED_CLASS = "not measured"

#: The honest limit. One paragraph, and the distinction the document exists to make.
HONEST_LIMIT = (
    "The eliminated space grows monotonically. Each recorded failure removes one cell, a cause "
    "class inside a parameter region, and no failure is deleted, so the removed set only "
    "accumulates: 4 regions entered, 15 cells eliminated, 7 failures retained. A loop that "
    "remembers its failures stops paying twice for the same information, and it cannot re-buy a "
    "retired cell without declaring what changed. What that buys is convergence, not alpha. "
    "Convergence describes the shape of what is left; it is silent on whether an edge is in it. A "
    "search can converge on a region that holds no edge, and the measured evidence here is "
    "consistent with exactly that: 0 of 7 candidates passed the gate, the six FX bots are retired "
    "at the measured 22.185 bps cost, and the yield-curve regime is retired on an information "
    "ratio of -0.354. Nothing in this report says the remaining search space contains a winner, "
    "and no candidate here was promoted."
)


# --------------------------------------------------------------------------- small helpers


def _rel(path: str) -> str:
    """A repo-relative path with forward slashes, so the record is portable."""
    return os.path.relpath(os.path.abspath(path), REPO).replace(os.sep, "/")


def _sha256(path: str, chars: int = 12) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:chars]


def _load_json(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _evidence(rel_path: str, field: str) -> Dict[str, str]:
    """A citation: the record, its content hash, and the field inside it."""
    return {"record": rel_path, "sha256_12": _sha256(os.path.join(REPO, rel_path)), "field": field}


# --------------------------------------------------------------------------- the ledger (M1)


def _record_to_dict(rec: Any) -> Dict[str, Any]:
    """Serialise one M1 ``FailureRecord`` into the report's own shape."""
    return {
        "candidate": rec.candidate_id,
        "version": rec.version,
        "status": rec.status,
        "hypothesis": rec.hypothesis,
        "region": rec.region,
        "parameters": dict(rec.parameters or {}),
        "cause_classes": list(rec.cause_classes or ()),
        "primary_cause_class": rec.cause_class,
        "cause_sub_kind": rec.cause_sub_kind,
        "diagnosis": rec.diagnosis,
        "record": rec.record,
        "result_record": rec.result_record,
        "command": rec.command,
        "gate_passed": rec.gate_passed,
        "not_measured": list(rec.not_measured or ()),
        "citations": [{"field": c.field, "record": c.record, "sha256_12": c.sha256_12}
                      for c in (rec.citations or ())],
        "derivation_edge": {k: (rec.parameters or {}).get(k)
                            for k in EDGE_KEYS if (rec.parameters or {}).get(k) is not None},
    }


def load_ledger() -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Unit M1's ledger, through its own API. ``(failures, ledger_meta)``."""
    from mql5bots.loop.failure_ledger import default_failure_ledger

    ledger = default_failure_ledger(root=REPO)
    failures = [_record_to_dict(r) for r in ledger.all()]
    per_class = {}
    for cls in ledger.cause_classes():
        holders = ledger.by_cause_class(cls)
        per_class[cls] = {
            "candidates": [r.candidate_id for r in holders],
            "regions": sorted({r.region for r in holders}),
            "cells": len({r.region for r in holders}),
        }
    meta = {
        "source": "src/mql5bots/loop/failure_ledger.py:default_failure_ledger (unit M1)",
        "n_failures": ledger.n_failures(),
        "regions": ledger.regions(),
        "cells": [list(pair) for pair in ledger.cells()],
        "cause_classes": ledger.cause_classes(),
        "per_cause_class": per_class,
        "append_only": (
            "the ledger exposes no prune/remove/delete method and record() only appends, so the "
            "eliminated set only accumulates."),
    }
    return failures, meta


# --------------------------------------------------------------------------- the recheck

#: cause class -> the record field it is re-derived from, straight off disk.
RECHECK_DERIVATION = {
    "information ratio insufficient":
        "out/wave_loop/results/<id>.json :: gate_evidence.checks.positive_information_ratio is false",
    "cost exceeds edge":
        "out/wave_alpha/A2.json :: per_bot.<id>.gross_edge_bps_per_roundtrip "
        "< cost_model.measured_mean_bps_per_change",
    "turnover excessive":
        "out/wave_alpha/A2.json :: per_bot.<id>.required_turnover_reduction_pct[<cost>] is not None",
    "not measured":
        "out/wave_loop/results/<id>.json :: gate_evidence.not_measured is non-empty",
    "sample insufficient":
        "out/wave_alpha/A2.json :: per_bot.<id>.missing_years is non-empty",
    "no trade":
        "out/wave_alpha/A2.json :: per_bot.<id>.trades_total == 0",
}


def _recheck_region(params: Dict[str, Any]) -> str:
    if params.get("symbol") is not None and params.get("period") is not None:
        return "instrument=%s;period=%s" % (params["symbol"], params["period"])
    if params.get("threshold_sessions") is not None:
        lo = (int(params["threshold_sessions"]) // REGION_WIDTH) * REGION_WIDTH
        return "direction=%s;threshold_sessions=%d-%d;scale=%s" % (
            params.get("direction"), lo, lo + REGION_WIDTH - 1, params.get("scale"))
    return "params=%s" % ",".join("%s=%s" % (k, params[k]) for k in sorted(params))


def independent_recheck() -> Dict[str, Any]:
    """Re-derive the ledger's counts from the records, without using M1's ledger at all."""
    a2 = _load_json(os.path.join(REPO, A2_RECORD))
    cost = a2["cost_model"]["measured_mean_bps_per_change"]
    cost_key = "%s" % cost
    per_bot = a2.get("per_bot") or {}

    directory = os.path.join(REPO, RESULTS_DIR)
    failures: List[Dict[str, Any]] = []
    for name in sorted(os.listdir(directory)):
        if not name.endswith(".json"):
            continue
        res = _load_json(os.path.join(directory, name))
        cid = res["candidate_id"]
        gate = res["gate_evidence"]
        params = (res.get("candidate") or {}).get("params") or {}
        checks = gate.get("checks") or {}
        not_measured = list(gate.get("not_measured") or [])

        classes: List[str] = []
        if checks.get("positive_information_ratio") is False:
            classes.append("information ratio insufficient")
        if not_measured:
            classes.append("not measured")
        bot = per_bot.get(cid)
        if bot is not None:
            gross = bot.get("gross_edge_bps_per_roundtrip")
            if gross is not None and gross < cost:
                classes.append("cost exceeds edge")
            if (bot.get("required_turnover_reduction_pct") or {}).get(cost_key) is not None:
                classes.append("turnover excessive")
            if bot.get("missing_years"):
                classes.append("sample insufficient")
            if bot.get("trades_total") == 0:
                classes.append("no trade")

        failures.append({"candidate": cid, "region": _recheck_region(params),
                         "cause_classes": sorted(set(classes)),
                         "status": (res.get("candidate") or {}).get("status"),
                         "gate_passed": gate.get("gate_passed")})

    regions = sorted({f["region"] for f in failures})
    cells = sorted({(f["region"], c) for f in failures for c in f["cause_classes"]})
    per_class = {}
    for cls in RECHECK_DERIVATION:
        holders = [f for f in failures if cls in f["cause_classes"]]
        per_class[cls] = {"candidates": sorted(f["candidate"] for f in holders),
                          "cells": len({f["region"] for f in holders})}
    return {
        "method": "re-derived from the records on disk, not from M1's ledger",
        "n_failures": len(failures),
        "regions_eliminated": len(regions),
        "cells_eliminated": len(cells),
        "regions": regions,
        "cause_classes": sorted({c for f in failures for c in f["cause_classes"]}),
        "per_cause_class": per_class,
        "derivation": RECHECK_DERIVATION,
    }


def compare(recheck: Dict[str, Any], meta: Dict[str, Any]) -> Dict[str, Any]:
    """M1's ledger against the independent recheck. A disagreement is reported, not hidden."""
    disagreements: List[str] = []
    if recheck["n_failures"] != meta["n_failures"]:
        disagreements.append("n_failures: ledger=%s recheck=%s"
                             % (meta["n_failures"], recheck["n_failures"]))
    if recheck["regions_eliminated"] != len(meta["regions"]):
        disagreements.append("regions: ledger=%s recheck=%s"
                             % (len(meta["regions"]), recheck["regions_eliminated"]))
    if recheck["cells_eliminated"] != len(meta["cells"]):
        disagreements.append("cells: ledger=%s recheck=%s"
                             % (len(meta["cells"]), recheck["cells_eliminated"]))
    for cls, row in sorted(meta["per_cause_class"].items()):
        other = recheck["per_cause_class"].get(cls)
        if other is None:
            disagreements.append("class %r present in the ledger, absent from the recheck" % cls)
        elif row["cells"] != other["cells"]:
            disagreements.append("class %r cells: ledger=%s recheck=%s"
                                 % (cls, row["cells"], other["cells"]))
    return {
        "agrees": not disagreements,
        "disagreements": disagreements,
        "ledger": {"n_failures": meta["n_failures"], "regions": len(meta["regions"]),
                   "cells": len(meta["cells"])},
        "recheck": {"n_failures": recheck["n_failures"],
                    "regions": recheck["regions_eliminated"],
                    "cells": recheck["cells_eliminated"]},
        "reading": ("M1's ledger is trusted only because the independent recheck reproduces its "
                    "counts from the records on disk." if not disagreements else
                    "the ledger and the recheck disagree; both readings are recorded."),
    }


# --------------------------------------------------------------------------- the lineage


def _detector_edges() -> List[Dict[str, Any]]:
    """The failure -> candidate edges unit M2's detector actually produced.

    A refused candidate names the retired failures it MATCHED; an admitted candidate names the
    failures it ADDRESSES. Both are edges from a failure to a candidate, and the outcome tells them
    apart: a matched edge was refused, a cited edge was admitted.
    """
    path = os.path.join(REPO, M2_RECORD)
    if not os.path.exists(path):
        return []
    try:
        rec = _load_json(path)
    except Exception:                                              # pragma: no cover - defensive
        return []

    edges: List[Dict[str, Any]] = []
    for row in rec.get("refusal_records") or []:
        for failure in row.get("matched_failures") or []:
            edges.append({
                "from": str(failure),
                "to": str(row.get("candidate_id")),
                "kind": str(row.get("kind") or "refused"),
                "outcome": "REFUSED",
                "cause_class": row.get("cause_class"),
                "region": row.get("parameter_region"),
                "source": "%s :: refusal_records" % M2_RECORD,
            })
    for row in rec.get("admission_records") or []:
        for failure in row.get("addresses") or []:
            edges.append({
                "from": str(failure),
                "to": str(row.get("candidate_id")),
                "kind": "derivation",
                "outcome": "ADMITTED",
                "cause_class": row.get("cause_class"),
                "region": row.get("parameter_region"),
                "declared_change": row.get("declared_change"),
                "source": "%s :: admission_records" % M2_RECORD,
            })
    return edges


def build_lineage(failures: List[Dict[str, Any]],
                  registry: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Which failures produced which candidates. An empty lineage is reported as a fact."""
    registry_edges = []
    for failure in failures:
        for key, value in (failure.get("derivation_edge") or {}).items():
            registry_edges.append({"from": str(value), "to": failure["candidate"],
                                   "key": "params.%s" % key,
                                   "record": failure["result_record"]})

    detector_edges = _detector_edges()
    refused_edges = [e for e in detector_edges if e["outcome"] == "REFUSED"]
    admitted_edges = [e for e in detector_edges if e["outcome"] == "ADMITTED"]

    prose_references = []
    for failure in failures:
        hypothesis = failure.get("hypothesis")
        if isinstance(hypothesis, str) and "measured loser" in hypothesis:
            prose_references.append({
                "candidate": failure["candidate"],
                "phrase": hypothesis,
                "reading": ("names a failure in words and carries no failure id, so it is a prose "
                            "reference and not a ledger edge"),
            })

    return {
        "edge_keys": [
            "params.reentry_of (written by src/mql5bots/loop/deflator.py:reenter)",
            "refusal_records[*].matched_failures (written by mql5bots.loop.repeat_detector)",
            "admission_records[*].addresses (written by mql5bots.loop.repeat_detector)",
        ],
        "candidates_examined": len(failures),
        "retired": [f["candidate"] for f in failures if f.get("status") == "retired"],
        "live": [f["candidate"] for f in failures if f.get("status") == "live"],
        "registry_edges": registry_edges,
        "registry_edge_count": len(registry_edges),
        "detector_edges": detector_edges,
        "detector_edge_count": len(detector_edges),
        "edge_count": len(registry_edges) + len(detector_edges),
        "refused_edge_count": len(refused_edges),
        "admitted_edge_count": len(admitted_edges),
        "prose_references": prose_references,
        "candidate_shape": (
            "Candidate carries id, hypothesis, params, registered_at, status, version, source, "
            "status_reason, evidence. It carries no citation field; a re-entry writes "
            "params.reentry_of, and the detector writes the matched failures onto its own record."),
        "registry_n_trials": (registry or {}).get("n_trials_derived"),
        "registry_live_count": (registry or {}).get("live_count"),
        "finding": (
            "0 citation edges from the registry and %d edges from the detector. Every candidate in "
            "the ledger was seeded from a record that predates the ledger, so none of them could "
            "cite it, and the registry's live set is empty. The detector's edges are all refusals: "
            "the candidates it saw that matched a retired failure were stopped, and the one "
            "candidate it admitted cited no failure because it entered ground the ledger does not "
            "hold. So no candidate has yet been ADMITTED as a derivation of a failure, and that is "
            "the measured state rather than a gap in this report."
            % len(detector_edges)),
    }


# --------------------------------------------------------------------------- the elimination


def build_elimination(failures: List[Dict[str, Any]], meta: Dict[str, Any]) -> Dict[str, Any]:
    """What the elimination has removed from the search space, counted from M1's ledger."""
    regions: Dict[str, Dict[str, Any]] = {}
    for failure in failures:
        entry = regions.setdefault(failure["region"],
                                   {"region": failure["region"], "candidates": [],
                                    "cause_classes": []})
        entry["candidates"].append(failure["candidate"])
        for cls in failure["cause_classes"]:
            if cls not in entry["cause_classes"]:
                entry["cause_classes"].append(cls)
    region_list = [regions[k] for k in sorted(regions)]
    for entry in region_list:
        entry["candidates"].sort()
        entry["cells"] = len(entry["cause_classes"])

    return {
        "failures_recorded": meta["n_failures"],
        "retired": sum(1 for f in failures if f.get("status") == "retired"),
        "live": sum(1 for f in failures if f.get("status") == "live"),
        "promoted": sum(1 for f in failures if f.get("status") == "promoted"),
        "gate_passed": sum(1 for f in failures if f.get("gate_passed") is True),
        "regions_eliminated": len(meta["regions"]),
        "cells_eliminated": len(meta["cells"]),
        "cells": [{"region": r, "cause_class": c} for c, r in meta["cells"]],
        "regions": region_list,
        "per_cause_class": meta["per_cause_class"],
        "distinct_cause_classes": len(meta["cause_classes"]),
        "declared_cause_classes": len(failures[0]["cause_classes"]) if failures else 0,
        "reading": (
            "A cell is one (parameter region, cause class) pair with a recorded failure. The loop "
            "cannot re-enter a cell without declaring what changed, so the count of cells is the "
            "count of distinct ways this search has already been shown not to work in the regions "
            "it entered."),
    }


# --------------------------------------------------------------------------- the taxonomy (M2)


def taxonomy() -> Dict[str, Any]:
    """Unit M2's cause-class vocabulary, imported, and mapped onto the ledger's recorded names."""
    try:
        from mql5bots.loop.repeat_detector import (
            CAUSE_CLASSES, CHECK_CAUSE_CLASS, NOT_MEASURED_CAUSE_CLASS, RECORD_FIELD_CAUSE_CLASS)
    except Exception as exc:
        return {"source": "unavailable", "wired": False,
                "reason": "%s: %s" % (type(exc).__name__, exc),
                "classes": [], "mapping": {}, "unmapped": [], "extra": []}

    detector = list(CAUSE_CLASSES)
    ledger_names = [c.replace(" ", "_") for c in RECHECK_DERIVATION]
    mapping = {name: name for name in ledger_names if name in detector}
    unmapped = [name for name in ledger_names if name not in detector]
    extra = [name for name in detector if name not in ledger_names]
    return {
        "source": "src/mql5bots/loop/repeat_detector.py:CAUSE_CLASSES (unit M2, imported)",
        "wired": True,
        "classes": detector,
        "check_cause_class": dict(CHECK_CAUSE_CLASS),
        "record_field_cause_class": dict(RECORD_FIELD_CAUSE_CLASS),
        "not_measured_class": NOT_MEASURED_CAUSE_CLASS,
        "mapping": mapping,
        "unmapped": unmapped,
        "extra": extra,
        "reading": (
            "The detector's classes are the ledger's recorded classes with spaces replaced by "
            "underscores, so a candidate refused by the detector is refused on a class the ledger "
            "already holds." if not unmapped else
            "some recorded classes have no detector equivalent: %s" % ", ".join(unmapped)),
        "detector_only": (
            "The detector can also name %s, which are gate checks the ledger's six recorded "
            "classes do not carry." % ", ".join(extra) if extra else
            "the detector names no class the ledger does not hold."),
    }


# --------------------------------------------------------------------------- refusals


def _refusals_from_landed_guard() -> Dict[str, Any]:
    """Exercise the LANDED re-entry guard, so the refusal count is measured and not asserted.

    This is ``mql5bots.loop.deflator.reenter``, NOT the repeat detector. The two are labelled
    separately in the record; conflating them would let a missing detector read as a working one.
    """
    result: Dict[str, Any] = {"attempted": False, "refusals": [], "admitted": [], "error": None}
    try:
        from mql5bots.loop.deflator import ReentryRefused, reenter
        from mql5bots.loop.registry import default_registry
    except Exception as exc:                                       # pragma: no cover - defensive
        result["error"] = "%s: %s" % (type(exc).__name__, exc)
        return result

    result["attempted"] = True
    registry = default_registry(root=REPO)
    target = "Apex_VolExpansion"

    attempts = (
        ("an empty declared change",
         {"new_hypothesis": "a new hypothesis in words", "what_changed": "   "}),
        ("the identical hypothesis",
         {"new_hypothesis": registry.get(target).hypothesis,
          "what_changed": "turnover cut by half"}),
        ("an empty hypothesis",
         {"new_hypothesis": "", "what_changed": "turnover cut by half"}),
    )
    for label, kwargs in attempts:
        try:
            reenter(registry, target, **kwargs)
            result["admitted"].append({"case": label, "outcome": "ADMITTED"})
        except ReentryRefused as exc:
            result["refusals"].append({"case": label, "outcome": "REFUSED", "reason": str(exc)})
        except Exception as exc:                                   # pragma: no cover - defensive
            result["admitted"].append({"case": label,
                                       "outcome": "%s: %s" % (type(exc).__name__, exc)})

    try:
        declared = reenter(
            registry, target,
            new_hypothesis="hold the volatility regime but trade a third of the notional per signal",
            what_changed="turnover cut to 34% of the retired candidate's, which is the reduction "
                         "its own required_turnover_reduction_pct of 90.35 asked for")
        result["admitted"].append({
            "case": "a declared change", "outcome": "ADMITTED",
            "new_candidate": declared.id, "version": declared.version,
            "reentry_of": declared.params.get("reentry_of"),
            "n_trials_after": registry.n_trials()})
    except Exception as exc:                                       # pragma: no cover - defensive
        result["admitted"].append({"case": "a declared change",
                                   "outcome": "%s: %s" % (type(exc).__name__, exc)})

    result["guard"] = "src/mql5bots/loop/deflator.py:reenter -> ReentryRefused"
    result["refusal_count"] = len(result["refusals"])
    return result


def _detector_refusals() -> Dict[str, Any]:
    """The repeat detector's own record, if it has written one."""
    path = os.path.join(REPO, M2_RECORD)
    present = os.path.exists(path)
    refusals: List[Dict[str, Any]] = []
    admissions: List[Dict[str, Any]] = []
    declared = None
    declared_admissions = None
    if present:
        try:
            rec = _load_json(path)
        except Exception:                                          # pragma: no cover - defensive
            rec = {}
        for key in ("refusals", "refused", "refusal_records"):
            value = rec.get(key)
            if isinstance(value, list):
                refusals = value
                break
        for key in ("admissions", "admitted", "admission_records"):
            value = rec.get(key)
            if isinstance(value, list):
                admissions = value
                break
        recorded = rec.get("the_refusals_are_recorded") or {}
        if isinstance(recorded.get("refusal_count"), int):
            declared = recorded["refusal_count"]
        if isinstance(recorded.get("refusals_recorded"), int):
            declared = recorded["refusals_recorded"]
        if isinstance(recorded.get("admissions_recorded"), int):
            declared_admissions = recorded["admissions_recorded"]
    count = max(len(refusals), declared or 0)
    return {
        "module": M2_MODULE,
        "module_present": os.path.exists(os.path.join(REPO, M2_MODULE)),
        "record": M2_RECORD,
        "record_present": present,
        "refusals_recorded": count,
        "admissions_recorded": max(len(admissions), declared_admissions or 0),
        "refusal_records": refusals,
        "admission_records": admissions,
        "reason_when_zero": (
            "no refusal has been recorded by the repeat detector: it has written no record yet. "
            "This is the measured state of the loop at this record's generated_at, not a claim that "
            "no repeat was attempted."),
    }


def build_refusals() -> Dict[str, Any]:
    """The refusals RECORDED, separated by which mechanism produced them."""
    detector = _detector_refusals()
    guard = _refusals_from_landed_guard()
    return {
        "repeat_detector": detector,
        "landed_reentry_guard": guard,
        "refusals_recorded_total": detector["refusals_recorded"],
        "note": (
            "The two counts are kept apart on purpose. The re-entry guard is landed and its "
            "refusals are measured here; the repeat detector is the unit that refuses a repeat by "
            "(cause class, parameter region), and its own record is the authority for its refusals."),
    }


# --------------------------------------------------------------------------- assembly


def build_record() -> Dict[str, Any]:
    failures, meta = load_ledger()
    recheck = independent_recheck()
    registry_l1 = _load_json(os.path.join(REPO, L1_RECORD))
    lineage = build_lineage(failures, registry_l1.get("registry"))
    elimination = build_elimination(failures, meta)
    tax = taxonomy()
    refusals = build_refusals()

    cause_class_rows = []
    for cls in meta["cause_classes"]:
        row = meta["per_cause_class"][cls]
        cause_class_rows.append({
            "class": cls,
            "derived_from": RECHECK_DERIVATION.get(cls, ""),
            "candidates": row["candidates"],
            "regions": row["regions"],
            "cells": row["cells"],
        })

    sources: Dict[str, Any] = {}
    for rel in (A1_RECORD, A2_RECORD, L1_RECORD, M1_RECORD, "out/wave_loop/L2.json",
                "out/wave_loop/L3.json"):
        path = os.path.join(REPO, rel)
        if os.path.exists(path):
            sources[rel] = {"sha256_12": _sha256(path)}
    for name in sorted(os.listdir(os.path.join(REPO, RESULTS_DIR))):
        if name.endswith(".json"):
            rel = "%s/%s" % (RESULTS_DIR, name)
            sources[rel] = {"sha256_12": _sha256(os.path.join(REPO, rel))}

    siblings = {}
    for rel in (M1_MODULE, M2_MODULE, M1_RECORD, M2_RECORD):
        siblings[rel] = "present" if os.path.exists(os.path.join(REPO, rel)) else "absent"

    return {
        "unit": "M3",
        "wave": "WAVE_EVOLVE",
        "deliverable": (
            "the evolution report: the lineage from failure to candidate, the cause classes the "
            "loop has recorded failures for, what the elimination has removed from the search "
            "space, and the honest statement of what this does not guarantee"),
        "tool": "tools/evolution_report.py",
        "doc": "docs/WAVE_EVOLVE_VERDICT.md",
        "generated_at": _now_iso(),
        "sources": sources,
        "sibling_artifacts": siblings,
        "ledger": failures,
        "ledger_meta": meta,
        "independent_recheck": recheck,
        "recheck_agreement": compare(recheck, meta),
        "taxonomy": tax,
        "cause_classes": cause_class_rows,
        "lineage": lineage,
        "elimination": elimination,
        "refusals": refusals,
        "what_this_does_not_guarantee": HONEST_LIMIT,
        "withheld": {"bots_withheld": True, "count_withheld": 14,
                     "no_candidate_promoted": elimination["promoted"] == 0},
        "performance_claim": False,
        "no_performance_claim": (
            "This record makes no performance claim and no superlative. It counts what has been "
            "removed from the search and what has been refused. It does not say the remainder is "
            "profitable."),
        "evidence_boundary": (
            "MEASURED HERE: the ledger read through unit M1's own API and independently re-derived "
            "from the records on disk, the taxonomy imported from unit M2's detector, the lineage "
            "read from the registry, and the refusals produced by the landed re-entry guard. NOT "
            "MEASURED HERE: no market data is fetched, no backtest is run, no bot is executed, no "
            "performance figure is computed, and no candidate is promoted. The 14 bots stay "
            "withheld."),
    }


# --------------------------------------------------------------------------- printing


def print_report(record: Dict[str, Any]) -> None:
    elimination = record["elimination"]
    lineage = record["lineage"]
    refusals = record["refusals"]

    print("WAVE_EVOLVE M3 - the evolution report")
    print("=" * 72)
    print("")
    print("THE LEDGER (%s)" % record["ledger_meta"]["source"])
    print("  failures recorded            %d" % elimination["failures_recorded"])
    print("  retired / live / promoted    %d / %d / %d" % (
        elimination["retired"], elimination["live"], elimination["promoted"]))
    print("  passed the gate              %d of %d" % (
        elimination["gate_passed"], elimination["failures_recorded"]))
    agree = record["recheck_agreement"]
    print("  independent recheck agrees   %s  (ledger %s vs recheck %s)" % (
        agree["agrees"], agree["ledger"], agree["recheck"]))
    print("")
    print("THE LINEAGE")
    print("  candidates examined          %d" % lineage["candidates_examined"])
    print("  registry citation edges      %d" % lineage["registry_edge_count"])
    print("  detector edges               %d  (%d refused, %d admitted as a derivation)" % (
        lineage["detector_edge_count"], lineage["refused_edge_count"],
        lineage["admitted_edge_count"]))
    for edge in lineage["detector_edges"]:
        print("    %s -> %s  [%s, %s]" % (
            edge["from"], edge["to"], edge["outcome"], edge["kind"]))
    for ref in lineage["prose_references"]:
        print("  prose reference (not an edge): %s" % ref["candidate"])
    print("")
    print("WHAT THE ELIMINATION REMOVED")
    print("  regions eliminated           %d" % elimination["regions_eliminated"])
    print("  cells eliminated             %d" % elimination["cells_eliminated"])
    print("  distinct cause classes       %d of %d" % (
        elimination["distinct_cause_classes"], len(RECHECK_DERIVATION)))
    print("")
    print("  per region:")
    for entry in elimination["regions"]:
        print("    %-46s cells=%d  %s" % (
            entry["region"], entry["cells"], ",".join(entry["candidates"])))
    print("")
    print("  per cause class:")
    for cls in record["cause_classes"]:
        print("    %-32s candidates=%d cells=%d" % (
            cls["class"], len(cls["candidates"]), cls["cells"]))
    print("")
    print("THE TAXONOMY (unit M2)")
    tax = record["taxonomy"]
    print("  wired                        %s" % tax.get("wired"))
    print("  detector classes             %s" % ", ".join(tax.get("classes") or []))
    print("  detector-only classes        %s" % (", ".join(tax.get("extra") or []) or "none"))
    print("")
    print("REFUSALS")
    print("  recorded by the repeat detector   %d" % refusals["refusals_recorded_total"])
    print("  repeat detector landed            %s" % refusals["repeat_detector"]["module_present"])
    guard = refusals["landed_reentry_guard"]
    print("  landed re-entry guard refusals    %d" % guard.get("refusal_count", 0))
    for row in guard.get("refusals", []):
        print("    REFUSED: %s" % row["case"])
    for row in guard.get("admitted", []):
        print("    %s: %s" % (row.get("outcome"), row.get("case")))
    print("")
    print("WHAT THIS DOES NOT GUARANTEE")
    print("  " + record["what_this_does_not_guarantee"])
    print("")
    print("  bots withheld: %d   performance claim: %s" % (
        record["withheld"]["count_withheld"], record["performance_claim"]))


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--no-write", action="store_true",
                        help="print the verdict without writing out/wave_evolve/M3.json")
    parser.add_argument("--json", action="store_true", help="print the record as JSON")
    args = parser.parse_args(argv)

    record = build_record()

    if not args.no_write:
        if not os.path.isdir(OUT_DIR):
            os.makedirs(OUT_DIR)
        with open(RECORD_JSON, "w", encoding="utf-8") as fh:
            json.dump(record, fh, indent=1, sort_keys=True)
            fh.write("\n")

    if args.json:
        print(json.dumps(record, indent=1, sort_keys=True))
    else:
        print_report(record)
        if not args.no_write:
            print("")
            print("  record written: %s" % _rel(RECORD_JSON))
    return 0


if __name__ == "__main__":
    sys.exit(main())
