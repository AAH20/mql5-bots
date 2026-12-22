#!/usr/bin/env python3
"""The continuous loop schedule — one tick, appended to the repo's EXISTING chain.

WHY THIS EXISTS
---------------
The loop's evaluation was manual: a wave ran, a gate was applied, a verdict was written, and
nothing re-evaluated. This tool closes that gap without putting a human in the path. One *tick*
re-reads the live candidate registry, re-derives the input identity, and — only when that identity
has changed — appends the evaluations to the tamper-evident log.

THERE IS ONE AUDIT MECHANISM IN THIS REPO, AND THIS TOOL REUSES IT
------------------------------------------------------------------
Two sources of truth for the record is the defect this repo has already been bitten by, so this
tool defines **no hashing, no linking and no seal of its own**. It imports all three from the
existing implementation:

* ``mql5bots.evidence.audit_chain.AuditChain`` — the chain class (re-exported by
  ``tools/enforcement_record.py``), the same object the governed enforcement session links with;
* ``tools.enforcement_record.py:_canon`` / ``_sha256_hex`` — the one canonical serialisation;
* ``tools.enforcement_record.py:seal_commitment`` — the one seal function.

What this tool adds is a *payload schema* for evaluation ticks — data inside the existing chain,
not a second chain. ``verify`` below is the same recomputation discipline ``verify_record``
applies to the enforcement record.

IDEMPOTENCE IS THE HARD REQUIREMENT
-----------------------------------
A scheduled job that appends a duplicate entry on every tick corrupts its own audit trail and
makes the chain unreadable. So the tick is keyed on an **input digest** — a SHA-256 over the
canonical form of (registry source, registry content, data identity, gate specification, schedule
version). If the digest equals the digest of the last committed tick, the tick is a **no-op**: it
returns before any write, and the log file is left byte-identical. ``prove-idempotence`` measures
this rather than asserting it: it runs the tick twice on unchanged inputs and compares the log's
SHA-256 before and after the second run.

The gate is never bypassed
--------------------------
A candidate is promoted **only** from a verdict where the gate was APPLIED and PASSED. Three
verdict shapes are accepted (the brief's ``{"gate": {...}}``, and unit L1's
``{"gate_evidence": {...}, "disposition": "passes-gate"|"fails-gate"}``, where a non-empty
``gate_evidence`` is what "applied" means). A raw return — a bare number, or a dict carrying a
return key but no gate — raises ``RawReturnPromotionRefused``, and so does a dict that claims
``promoted: True`` with no gate evidence at all. The refusal is *recorded* as a blocked entry, not
swallowed. A missing pass signal is ``None`` (NOT MEASURED), which promotes nothing. There is no CLI
flag that promotes anything.

EVIDENCE BOUNDARY
-----------------
MEASURED HERE: the chain linkage of every appended entry (recomputable from the log alone), the
byte-identity of the log across a re-run on unchanged inputs, and the refusal of a raw-return
promotion. NOT MEASURED HERE: no market data is fetched, no backtest is run, and no bot is
executed — so this makes no performance claim about anything. When the gate evaluator
(``tools/eval_runner.py``, unit L1) is absent, a candidate is recorded ``not_evaluated`` with that
reason and a score of ``None`` (NOT MEASURED, never 0); it is not scored by a fallback, because a
score this tool cannot measure would be an invented number.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import importlib.util
import json
import os
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

# Make the repo importable when this file is run directly (``python tools/loop_schedule.py``):
# running a script puts the SCRIPT's dir (tools/) on sys.path[0], not the repo root.
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (os.path.join(_ROOT, "src"), _ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def _load_enforcement_record() -> Any:
    """The EXISTING record module, loaded either as a package sibling or by explicit path.

    The path fallback exists because ``python tools/loop_schedule.py`` puts ``tools/`` on
    ``sys.path[0]`` and not the repo root, so ``tools.enforcement_record`` is not always
    importable as a package. Both routes yield the same code.
    """
    try:
        from tools import enforcement_record as _er  # type: ignore
        return _er
    except Exception:                                            # noqa: BLE001 - fall through
        path = os.path.join(_ROOT, "tools", "enforcement_record.py")
        spec = importlib.util.spec_from_file_location("enforcement_record_reused", path)
        if spec is None or spec.loader is None:                  # pragma: no cover - defensive
            raise ImportError("cannot load the enforcement record module at %s" % path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        return mod


_ER = _load_enforcement_record()

# The ONE chain, the ONE canonical serialisation, the ONE seal — all reused, none re-implemented.
AuditChain = _ER.AuditChain
GENESIS = _ER.GENESIS
_canon = _ER._canon
_sha256_hex = _ER._sha256_hex
seal_commitment = _ER.seal_commitment

PRODUCED_BY = "tools/loop_schedule.py"
LOG_FORMAT = "mql5bots.loop_schedule_log/1"
SCHEDULE_VERSION = "1"
REGISTRY_FORMAT = "mql5bots.loop.registry/1"

#: ``None`` means NOT MEASURED. It is never rendered as 0.
NOT_MEASURED: Optional[float] = None

DEFAULT_LOG = os.path.join(_ROOT, "out", "wave_loop", "loop_log.json")

#: Registry files consulted, in order, when the registry module is absent.
REGISTRY_FILE_CANDIDATES: Tuple[str, ...] = (
    os.path.join(_ROOT, "out", "wave_loop", "registry.json"),
    os.path.join(_ROOT, "out", "wave_loop", "loop_registry.json"),
)

#: The gate, declared. A change here changes the input digest, so a re-evaluation is warranted —
#: the schedule cannot quietly evaluate a new bar with an old gate.
GATE_SPEC: Dict[str, Any] = {
    "name": "wave_loop_gate",
    "conditions": [
        "positive net at the MEASURED cost",
        "positive IR against buy-and-hold on the identical window",
        "deflated Sharpe, deflated by the registry-derived n_trials",
        "PBO",
    ],
    "promotion_rule": ("promoted only on a verdict with gate.applied is True and gate.passed is "
                       "True; a raw return promotes nothing"),
    "n_trials_source": "derived from the registry on every run; never hand-entered",
}

#: The evaluator this schedule delegates to (unit L1). Absent is an honest state, not a fallback
#: that invents a score.
EVALUATOR_MODULE = "mql5bots.loop.eval_runner"
EVALUATOR_TOOL = os.path.join(_ROOT, "tools", "eval_runner.py")

#: A minimal DECLARED registry, used only when no registry file and no registry module exist, so
#: the schedule is runnable before unit L1 lands. It declares hypotheses and no results. When
#: ``mql5bots.loop.registry`` (or a registry file) appears, it takes precedence and the input
#: digest changes — which is exactly the one-tick re-evaluation that should happen.
BUILTIN_REGISTRY: Dict[str, Any] = {
    "registry_format": REGISTRY_FORMAT,
    "provisional": True,
    "note": ("a declared placeholder registry so the schedule is runnable before unit L1's registry "
             "module lands; it carries hypotheses and no results, and it is superseded the moment "
             "mql5bots.loop.registry or out/wave_loop/registry.json exists"),
    "data": {
        "kind": "declared window (no market data is fetched by this tool)",
        "instrument": "XAUUSD",
        "timeframe": "M1",
        "note": "the window is a declaration; this tool reads no bars",
    },
    "candidates": [
        {
            "id": "C1-session-break",
            "status": "live",
            "registered_at": "2026-10-18T00:00:00Z",
            "hypothesis": ("a failed break of the prior session's range reverts toward the range "
                           "mid within the same session, after the measured cost"),
            "params": {"range_lookback": 24, "break_atr": 0.5, "target": "range_mid"},
        },
        {
            "id": "C2-vol-expansion",
            "status": "live",
            "registered_at": "2026-10-18T00:00:00Z",
            "hypothesis": ("a close beyond one ATR of the trailing range is followed by continuation "
                           "greater than the measured cost over the next 12 bars"),
            "params": {"atr_window": 14, "horizon_bars": 12},
        },
        {
            "id": "C3-trend-follow",
            "status": "live",
            "registered_at": "2026-10-18T00:00:00Z",
            "hypothesis": ("a 200-bar trend filter plus a 20-bar breakout yields positive IR against "
                           "buy-and-hold on the identical window"),
            "params": {"slow_window": 200, "fast_window": 20},
        },
    ],
}

EVIDENCE_BOUNDARY = (
    "MEASURED HERE: the SHA-256 linkage of every entry this schedule appended (recomputable from "
    "the log alone with the repo's own AuditChain), the byte-identity of the log across a re-run "
    "on unchanged inputs, and the refusal of a raw-return promotion. NOT MEASURED HERE: no market "
    "data is fetched, no backtest is run, no bot is executed, and no performance figure is "
    "computed — a candidate whose evaluator is absent is recorded not_evaluated with a score of "
    "None (NOT MEASURED, never 0). The 14 bots stay withheld."
)


class RawReturnPromotionRefused(Exception):
    """Raised when a raw return is offered where a gate verdict is required. Never caught silently
    by the caller that decides a disposition — the tick records the refusal as a blocked entry."""


class LogNotDiscardable(Exception):
    """Raised when a proof would discard a log that carries committed ticks. The log is an audit
    trail; a measurement must not be able to destroy one."""


# --------------------------------------------------------------------------- canonical identity


def _iso(at: Optional[str]) -> str:
    """An explicit ``--at`` stamp, or UTC now. Used for the entry timestamp only, never hashed
    into the idempotence key (a timestamp in the key would make every tick a new tick)."""
    if at:
        return str(at)
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _digest_of(obj: Any) -> str:
    """SHA-256 over the canonical serialisation — the repo's one ``_canon``."""
    return _sha256_hex(_canon(obj))


def _file_sha256(path: str) -> Optional[str]:
    """SHA-256 of a file's bytes, or ``None`` when the file does not exist.

    ``None`` means NOT MEASURED: an absent log has no hash, and reporting a hash of nothing would
    be an invented measurement.
    """
    if not os.path.exists(path):
        return None
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


# --------------------------------------------------------------------------- the registry


def _load_registry(registry_path: Optional[str]) -> Tuple[Dict[str, Any], str]:
    """Return ``(registry, note)`` where the registry is NORMALISED.

    Resolution order, most specific first:

    1. ``--registry PATH`` (a JSON document).
    2. the ``mql5bots.loop.registry`` module (unit L1), when it yields candidates. A module that
       declares itself a TDD-RED stub and yields none is NOT the live registry — the schedule falls
       through and records why, in the tick entry.
    3. ``out/wave_loop/registry.json`` then ``out/wave_loop/loop_registry.json``.
    4. the built-in declared placeholder above.

    The source and its note are part of the input digest, so a change of source is recorded as a
    change of input rather than silently absorbed.
    """
    notes: List[str] = []
    if registry_path:
        raw = _read_registry_file(registry_path)
        got = _raw_candidates(raw) or ([], None)
        return (_normalise_registry(got[0], "file:%s" % os.path.abspath(registry_path),
                                    provisional=bool(raw.get("provisional")),
                                    n_trials=got[1], declared_data=raw.get("data")), "")

    mod, label = _import_registry_module()
    if mod is not None:
        reg, reason = _registry_from_module(mod, label)
        if reg is not None:
            return reg, ""
        notes.append(reason)

    for candidate in REGISTRY_FILE_CANDIDATES:
        if os.path.exists(candidate):
            raw = _read_registry_file(candidate)
            got = _raw_candidates(raw) or ([], None)
            return (_normalise_registry(got[0], "file:%s" % candidate, note="; ".join(notes),
                                        provisional=bool(raw.get("provisional")),
                                        n_trials=got[1], declared_data=raw.get("data")),
                    "; ".join(notes))

    builtin = json.loads(json.dumps(BUILTIN_REGISTRY))
    return (_normalise_registry(builtin["candidates"], "builtin:declared-placeholder",
                                note="; ".join(notes), provisional=True,
                                n_trials=len(builtin["candidates"]),
                                declared_data=builtin.get("data")), "; ".join(notes))


def _read_registry_file(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as fh:
        reg = json.load(fh)
    if not isinstance(reg, dict) or not isinstance(reg.get("candidates"), list):
        raise ValueError("registry %s is not an object carrying a 'candidates' list" % path)
    return reg


def _import_registry_module() -> Tuple[Optional[Any], str]:
    try:
        mod = importlib.import_module("mql5bots.loop.registry")
        return mod, "module:mql5bots.loop.registry"
    except Exception:                                            # noqa: BLE001 - absent is a state
        return None, "module:mql5bots.loop.registry (absent)"


def _raw_candidates(raw: Any) -> Optional[Tuple[List[Any], Optional[int]]]:
    """``(candidate_specs, n_trials|None)`` from any shape a registry exposes, else ``None``.

    Accepted shapes: a dict carrying ``candidates``; a plain list; or an object exposing
    ``all()`` / ``live()`` — unit L1's ``Registry``, which also carries its own ``n_trials()``.
    ``n_trials`` is taken from the registry when the registry can count itself; it is never
    hand-entered.
    """
    if isinstance(raw, dict):
        if isinstance(raw.get("candidates"), list):
            nt = raw.get("n_trials")
            return raw["candidates"], (nt if isinstance(nt, int) else None)
        return None
    if isinstance(raw, (list, tuple)):
        return list(raw), None
    for meth in ("all", "live"):
        fn = getattr(raw, meth, None)
        if not callable(fn):
            continue
        try:
            specs = list(fn())
        except Exception:                                        # noqa: BLE001 - try the next shape
            continue
        nt: Optional[int] = None
        counter = getattr(raw, "n_trials", None)
        if callable(counter):
            try:
                nt = int(counter())
            except Exception:                                    # noqa: BLE001 - NOT MEASURED
                nt = None
        return specs, nt
    return None


def _normalise_candidate(spec: Any) -> Optional[Dict[str, Any]]:
    """One candidate as a plain dict for the digest and the log, keeping the ORIGINAL object for the
    evaluator (unit L1's runner expects a ``Candidate``, not a dict)."""
    if isinstance(spec, dict):
        cid = spec.get("id")
        if not cid:
            return None
        return {"id": str(cid), "hypothesis": spec.get("hypothesis"),
                "params": spec.get("params") or {}, "registered_at": spec.get("registered_at"),
                "status": spec.get("status"), "object": spec}
    cid = getattr(spec, "id", None)
    if not cid:
        return None
    return {"id": str(cid), "hypothesis": getattr(spec, "hypothesis", None),
            "params": dict(getattr(spec, "params", {}) or {}),
            "registered_at": getattr(spec, "registered_at", None),
            "status": getattr(spec, "status", None), "object": spec}


def _normalise_registry(specs: Sequence[Any], source: str, note: str = "",
                        provisional: bool = False,
                        n_trials: Optional[int] = None,
                        declared_data: Any = None) -> Dict[str, Any]:
    """The one internal registry shape. ``n_trials`` is the registry's own count when it has one,
    else the number of declared candidates — derived either way."""
    cands = [c for c in (_normalise_candidate(s) for s in (specs or [])) if c]
    return {"registry_format": REGISTRY_FORMAT, "source": source, "source_note": note,
            "provisional": bool(provisional),
            "n_trials": n_trials if isinstance(n_trials, int) else len(cands),
            "declared_data": declared_data,
            "candidates": cands}


def _registry_from_module(mod: Any, label: str) -> Tuple[Optional[Dict[str, Any]], str]:
    """``(normalised_registry, reason_not_used)`` for the registry module.

    A module whose own docstring declares it a TDD-RED STUB is not treated as the live registry
    when it yields no candidates: the schedule falls through and RECORDS that, rather than ticking
    against a placeholder and calling it the live registry.
    """
    stub = "STUB" in (getattr(mod, "__doc__", "") or "").upper()
    tried: List[str] = []
    for name in ("load_registry", "load", "default_registry", "seed_from_records", "as_dict",
                 "snapshot"):
        fn = getattr(mod, name, None)
        if not callable(fn):
            continue
        tried.append(name)
        try:
            raw = fn()
        except TypeError:                                        # needs arguments we do not have
            continue
        except Exception as exc:                                 # noqa: BLE001 - recorded, not lost
            return None, "%s() raised %s: %s" % (name, type(exc).__name__, exc)
        got = _raw_candidates(raw)
        if got and (got[0] or not stub):
            return (_normalise_registry(got[0], label, note="via %s()" % name, provisional=stub,
                                        n_trials=got[1]), "")
    for name in ("REGISTRY", "registry"):
        got = _raw_candidates(getattr(mod, name, None))
        if got and (got[0] or not stub):
            return (_normalise_registry(got[0], label, note="via %s" % name, provisional=stub,
                                        n_trials=got[1]), "")
    if stub:
        return None, ("the registry module at %s is a TDD-RED stub (tried %s) and yields no "
                      "candidates" % (label, ", ".join(tried) or "no loader"))
    return None, ("the registry module at %s exposes no loader that yields candidates (tried %s)"
                  % (label, ", ".join(tried) or "none"))


def _candidates(registry: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The declared candidates, in a deterministic order (the registry's own order)."""
    return list(registry.get("candidates") or [])


def _registry_digest(registry: Dict[str, Any]) -> str:
    """SHA-256 over the registry's declared content — the original objects are excluded, so a
    dataclass repr cannot leak an address into the idempotence key."""
    return _digest_of({
        "registry_format": registry.get("registry_format"),
        "source": registry.get("source"),
        "source_note": registry.get("source_note"),
        "provisional": registry.get("provisional"),
        "n_trials": registry.get("n_trials"),
        "candidates": [{k: v for k, v in c.items() if k != "object"}
                       for c in _candidates(registry)],
    })


def _data_identity(registry: Dict[str, Any], data_path: Optional[str]) -> Dict[str, Any]:
    """What data this tick evaluated against, as an identity rather than a promise.

    With ``--data`` the identity is the SHA-256 of that file's bytes. Without it, the identity is
    the registry's own declared data block, digested. This tool fetches no market data.
    """
    if data_path:
        return {"kind": "file", "path": os.path.abspath(data_path),
                "bytes": os.path.getsize(data_path), "digest": _file_sha256(data_path)}
    declared = registry.get("declared_data")
    if declared is None:
        return {"kind": "none", "declared": None, "digest": _digest_of(None),
                "note": ("the registry declares no data block and no --data file was given: the "
                         "data identity is 'not declared', which is NOT MEASURED, not a window")}
    return {"kind": "declared", "declared": declared, "digest": _digest_of(declared)}


def _input_digest(registry: Dict[str, Any], data_id: Dict[str, Any]) -> str:
    """The idempotence key: everything that would make a re-evaluation meaningful, and nothing
    that would not. No timestamp, no path, no hostname, no environment."""
    return _digest_of({
        "log_format": LOG_FORMAT,
        "schedule_version": SCHEDULE_VERSION,
        "gate_spec_digest": _digest_of(GATE_SPEC),
        "registry_source": registry.get("source"),
        "registry_digest": _registry_digest(registry),
        "n_trials": registry.get("n_trials"),
        "data_digest": data_id["digest"],
    })


# --------------------------------------------------------------------------- the gate, and only it


_RAW_RETURN_KEYS = ("raw_return", "net_return", "total_return", "return", "pnl", "sharpe", "ir")


def _evidence_reasons(ev: Dict[str, Any]) -> List[str]:
    """The reasons the gate gives, read from the evidence itself: failed checks first, then what was
    NOT MEASURED (a not-measured condition is a reason, not a pass)."""
    out: List[str] = []
    checks = ev.get("checks")
    if isinstance(checks, dict):
        out += ["check failed: %s" % k for k, v in sorted(checks.items()) if not v]
    nm = ev.get("not_measured")
    if isinstance(nm, list):
        out += ["NOT MEASURED: %s" % x for x in nm]
    reasons = ev.get("reasons")
    if isinstance(reasons, list):
        out += [str(r) for r in reasons]
    return out


def _normalise_gate(verdict: Dict[str, Any]) -> Tuple[bool, Optional[bool], List[Any], str]:
    """``(applied, passed, reasons, source)`` for every accepted verdict shape.

    Three shapes are accepted, because unit L1's runner is a parallel deliverable:

    * ``{"gate": {"applied": bool, "passed": bool|None, "reasons": [...]}}`` — the shape the brief
      describes;
    * ``{"gate_evidence": {...}, "disposition": "passes-gate"|"fails-gate", "promoted": False}`` —
      unit L1's runner, where a NON-EMPTY ``gate_evidence`` is what "the gate was applied" means and
      ``gate_evidence["gate_passed"]`` is the pass signal;
    * ``{"gate_evidence": {...}, "disposition": "promoted"|"retired"}`` — a runner that names the
      outcome directly.

    In every shape the gate must be APPLIED for anything to promote. Empty evidence is not evidence,
    and a missing pass signal is ``None`` — NOT MEASURED — which promotes nothing.
    """
    g = verdict.get("gate")
    if isinstance(g, dict) and ("applied" in g or "passed" in g):
        return (g.get("applied") is True, g.get("passed"),
                list(g.get("reasons") or []), "gate")

    ev = verdict.get("gate_evidence")
    if isinstance(ev, dict) and ev:
        passed = ev.get("gate_passed")
        if not isinstance(passed, bool):
            disp = verdict.get("disposition")
            if disp in ("promoted", "passes-gate"):
                passed = True
            elif disp in ("retired", "fails-gate"):
                passed = False
            else:
                passed = None
        return (True, passed, _evidence_reasons(ev), "gate_evidence")
    return (False, None, [], "none")


def disposition_for(verdict: Any) -> Tuple[str, str]:
    """``(disposition, reason)`` for one candidate verdict. Promotion requires the gate.

    The ladder, in full — there is no other path to ``promoted``:

    * no verdict at all -> ``not_evaluated`` (a candidate is evaluated under the gate or not at
      all);
    * a bare number, a bool, or a dict carrying a return key but no gate -> ``RawReturnPromotionRefused``;
    * a dict claiming ``promoted: True`` with no gate evidence -> ``RawReturnPromotionRefused``: a
      claim of promotion is not a gate verdict;
    * the gate applied and ``passed is None`` -> ``blocked``: ``None`` is NOT MEASURED, and an
      unmeasured gate is not a pass;
    * the gate applied and ``passed is True`` -> ``promoted``;
    * the gate applied and ``passed is False`` -> ``retired``, with the gate's reasons.
    """
    if verdict is None:
        return ("not_evaluated",
                "no verdict was produced (None is not a verdict): a candidate is evaluated under "
                "the gate or not at all")
    if isinstance(verdict, bool) or isinstance(verdict, (int, float)):
        raise RawReturnPromotionRefused(
            "a bare number (%r) is a raw return; a candidate is evaluated under the gate or not at "
            "all" % (verdict,))
    if not isinstance(verdict, dict):
        raise RawReturnPromotionRefused(
            "a verdict of type %s carries no gate block; only an applied gate verdict can promote"
            % type(verdict).__name__)

    applied, passed, reasons, source = _normalise_gate(verdict)
    tail = ("; gate reasons: %s" % "; ".join(str(r) for r in reasons)) if reasons else ""

    if not applied:
        raw = sorted(k for k in _RAW_RETURN_KEYS if k in verdict)
        if raw:
            raise RawReturnPromotionRefused(
                "the verdict offers %s and no applied gate; a raw return promotes nothing" % raw)
        if verdict.get("promoted") is True:
            raise RawReturnPromotionRefused(
                "the verdict claims promoted=True but carries no gate evidence; a claim of "
                "promotion is not a gate verdict")
        return ("not_evaluated",
                "no gate verdict was produced (gate=%r, gate_evidence=%r): a candidate is "
                "evaluated under the gate or not at all"
                % (verdict.get("gate"), verdict.get("gate_evidence")))

    if passed is True:
        return ("promoted", "the gate was applied (via %s) and passed%s" % (source, tail))
    if passed is False:
        return ("retired", "the gate was applied (via %s) and the candidate failed%s"
                % (source, tail))
    return ("blocked", "the gate was applied (via %s) but returned passed=None (NOT MEASURED); "
                       "nothing is promoted on an unmeasured gate%s" % (source, tail))


def _load_evaluator() -> Tuple[Optional[Any], str]:
    """The gate evaluator (unit L1): ``tools/eval_runner.py`` or ``mql5bots.loop.eval_runner``.

    INTERFACE CODED AGAINST (the brief's L1): a runner that evaluates a candidate under the gate and
    returns a machine-readable verdict per candidate, shaped
    ``{"candidate": <id>, "gate": {"applied": bool, "passed": bool|None, "reasons": [...]},
    "score": {...}|None}``. At the time this tool was written that runner was NOT present in the
    tree, so the schedule records ``not_evaluated`` — it does not synthesise a score.
    """
    try:
        return importlib.import_module(EVALUATOR_MODULE), EVALUATOR_MODULE
    except Exception:                                            # noqa: BLE001 - absent is a state
        pass
    if os.path.exists(EVALUATOR_TOOL):
        try:
            spec = importlib.util.spec_from_file_location("loop_eval_runner", EVALUATOR_TOOL)
            if spec is not None and spec.loader is not None:
                mod = importlib.util.module_from_spec(spec)
                sys.modules[spec.name] = mod
                spec.loader.exec_module(mod)
                return mod, "tools/eval_runner.py"
        except Exception:                                        # noqa: BLE001 - report below
            return None, "tools/eval_runner.py (present but not loadable)"
    return None, "absent (tools/eval_runner.py / %s)" % EVALUATOR_MODULE


def _coerce_candidate(obj: Any) -> Any:
    """Give the evaluator the shape it expects.

    Unit L1's runner takes a ``Candidate`` dataclass; when the registry source is a JSON file or the
    built-in placeholder the candidates are plain dicts. Converting with L1's OWN dataclass (when
    that module is importable) means the call fails on the GATE rather than on a type error, so the
    record shows the guard doing its job instead of an AttributeError.
    """
    if not isinstance(obj, dict):
        return obj
    try:
        reg_mod = importlib.import_module("mql5bots.loop.registry")
    except Exception:                                            # noqa: BLE001 - keep the dict
        return obj
    cls = getattr(reg_mod, "Candidate", None)
    if cls is None:
        return obj
    fields = {k: obj.get(k) for k in ("id", "hypothesis", "params", "registered_at")}
    try:
        return cls(**{k: v for k, v in fields.items() if v is not None})
    except Exception:                                            # noqa: BLE001 - keep the dict
        return obj


def _call_evaluator(mod: Any, candidate: Any, n_trials: Optional[int]) -> Any:
    """Call whichever entry point the runner exposes. Raises ``LookupError`` when it exposes none.

    ``n_trials`` is passed when the signature accepts it, so the runner deflates by the DERIVED
    count rather than one it was handed.
    """
    for name in ("evaluate_candidate", "evaluate", "run_candidate", "run"):
        fn = getattr(mod, name, None)
        if not callable(fn):
            continue
        attempts = (lambda: fn(candidate, n_trials=n_trials), lambda: fn(candidate),
                    lambda: fn(candidate, n_trials))
        for call in attempts:
            try:
                return call()
            except TypeError:                                    # a signature mismatch: try the next
                continue
        raise LookupError("the evaluator's %s() did not accept a candidate spec" % name)
    raise LookupError("the evaluator exposes no evaluate_candidate()/evaluate()/run() entry point")


def _evaluate(registry: Dict[str, Any], at: str) -> Tuple[List[Dict[str, Any]], str]:
    """One evaluation record per candidate, each carrying a disposition derived from the gate.

    A candidate the evaluator cannot score is recorded ``not_evaluated`` with a ``None`` score.
    A raw-return verdict is refused, and the refusal is *recorded* as a blocked entry rather than
    thrown away.
    """
    mod, evaluator_label = _load_evaluator()
    n_trials = registry.get("n_trials")
    records: List[Dict[str, Any]] = []
    for spec in _candidates(registry):
        cid = spec["id"]
        candidate = _coerce_candidate(spec.get("object", spec))
        verdict: Any = None
        note = ""
        if mod is not None:
            try:
                verdict = _call_evaluator(mod, candidate, n_trials)
            except Exception as exc:                             # noqa: BLE001 - recorded, not lost
                note = "the evaluator raised %s: %s" % (type(exc).__name__, exc)
        if note:
            disposition, reason = "not_evaluated", note
        elif mod is None:
            disposition, reason = ("not_evaluated",
                                   "the gate evaluator is absent (%s): a candidate is evaluated "
                                   "under the gate or not at all" % evaluator_label)
        else:
            try:
                disposition, reason = disposition_for(verdict)
            except RawReturnPromotionRefused as exc:
                disposition, reason = "blocked", "REFUSED: %s" % exc
        if isinstance(verdict, dict):
            applied, passed, reasons, gate_source = _normalise_gate(verdict)
            evidence = verdict.get("gate_evidence")
            runner_disposition = verdict.get("disposition")
            runner_promoted = verdict.get("promoted")
            score = verdict.get("score")
        else:
            applied, passed, reasons, gate_source = (False, None, [], "none")
            evidence = runner_disposition = runner_promoted = None
            score = None
        records.append({
            "candidate": cid,
            "hypothesis": spec.get("hypothesis"),
            "hypothesis_sha256": _digest_of(spec.get("hypothesis")),
            "registered_at": spec.get("registered_at"),
            "registered_status": spec.get("status"),
            "evaluator": evaluator_label,
            "gate": {"applied": bool(applied), "passed": passed, "reasons": reasons,
                     "source": gate_source},
            "evidence": evidence if isinstance(evidence, dict) else NOT_MEASURED,
            "runner_disposition": runner_disposition,
            "runner_promoted": runner_promoted,
            "score": score if isinstance(score, dict) else NOT_MEASURED,
            "disposition": disposition,
            "reason": reason,
            "at": at,
        })
    return records, evaluator_label


# --------------------------------------------------------------------------- the log (the chain)


def _new_log() -> Dict[str, Any]:
    return {
        "log_format": LOG_FORMAT,
        "produced_by": PRODUCED_BY,
        "schedule_version": SCHEDULE_VERSION,
        "audit_chain_module": "mql5bots.evidence.audit_chain.AuditChain",
        "chain_reused_from": "tools/enforcement_record.py (AuditChain, _canon, _sha256_hex, "
                             "seal_commitment)",
        "second_audit_mechanism_built": False,
        "purpose": ("every evaluation of the live candidate registry appended to a SHA-256 "
                    "hash-chained log by a scheduled tick, so the loop runs without a human in the "
                    "path and its history is tamper-evident"),
        "chain": {"algorithm": "SHA-256, hash-linked (prev_hash -> entry_hash)", "genesis": GENESIS,
                  "length": 0, "head": GENESIS},
        "ticks": 0,
        "last_input_digest": None,
        "entries": [],
        "evidence_boundary": EVIDENCE_BOUNDARY,
    }


def _load_log(path: str) -> Dict[str, Any]:
    if not os.path.exists(path):
        return _new_log()
    with open(path, "r", encoding="utf-8") as fh:
        log = json.load(fh)
    if not isinstance(log, dict) or log.get("log_format") != LOG_FORMAT:
        raise ValueError("the log at %s is not a %s document" % (path, LOG_FORMAT))
    return log


def _chain_of(log: Dict[str, Any]) -> Any:
    return AuditChain.from_list(log.get("entries") or [])


def _commit(log: Dict[str, Any], chain: Any) -> Dict[str, Any]:
    """Seal the log: chain block, tick count, last input digest, then the seal over everything else.

    The seal is the repo's one ``seal_commitment``, so dropping the last entry is caught even though
    a bare chain would still verify.
    """
    entries = chain.to_list()
    head = entries[-1]["entry_hash"] if entries else GENESIS
    log["entries"] = entries
    log["chain"] = {"algorithm": "SHA-256, hash-linked (prev_hash -> entry_hash)", "genesis": GENESIS,
                    "length": len(entries), "head": head}
    ticks = [e for e in entries
             if isinstance(e.get("payload"), dict) and e["payload"].get("kind") == "tick"]
    log["ticks"] = len(ticks)
    log["last_input_digest"] = ticks[-1]["payload"]["input_digest"] if ticks else None
    log["seal"] = {
        "algorithm": "sha256",
        "covers": ("every field of this log except the seal block; the chain entries are "
                   "additionally hash-linked, and the seal commits to the chain length and head"),
        "chain_length": len(entries),
        "head": head,
        "commitment": seal_commitment({k: v for k, v in log.items() if k != "seal"}),
    }
    return log


def _serialise(log: Dict[str, Any]) -> str:
    """The file bytes are the canonical form, so the file's SHA-256 equals the SHA-256 of the
    canonical serialisation — one recomputation a stranger can reproduce."""
    return _canon(log)


def _atomic_write(path: str, text: str) -> None:
    directory = os.path.dirname(os.path.abspath(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".loop_log_", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, path)
        os.chmod(path, 0o644)                                    # mkstemp is 0600; records are read
    except BaseException:
        if os.path.exists(tmp):                                  # pragma: no cover - defensive
            os.unlink(tmp)
        raise


def append_tick(log: Dict[str, Any], registry: Dict[str, Any],
                data_id: Dict[str, Any], digest: str, at: str) -> Dict[str, Any]:
    """Append ONE tick entry and one evaluation entry per candidate, then seal. Returns the tick
    payload. This is the only function that grows the chain, and it is reached only when the input
    digest has changed."""
    chain = _chain_of(log)
    evaluations, evaluator_label = _evaluate(registry, at)
    tick_no = len([e for e in log.get("entries") or []
                   if isinstance(e.get("payload"), dict)
                   and e["payload"].get("kind") == "tick"]) + 1
    tick_payload = {
        "kind": "tick",
        "tick": tick_no,
        "at": at,
        "schedule": PRODUCED_BY,
        "schedule_version": SCHEDULE_VERSION,
        "input_digest": digest,
        "registry_source": registry.get("source"),
        "registry_source_note": registry.get("source_note"),
        "registry_digest": _registry_digest(registry),
        "registry_provisional": bool(registry.get("provisional")),
        "n_trials": registry.get("n_trials"),
        "data": data_id,
        "gate_spec_digest": _digest_of(GATE_SPEC),
        "evaluator": evaluator_label,
        "candidates": [c["candidate"] for c in evaluations],
    }
    chain.append(tick_payload)
    for rec in evaluations:
        payload = {"kind": "evaluation", "tick": tick_no}
        payload.update(rec)
        chain.append(payload)
    _commit(log, chain)
    return tick_payload


# --------------------------------------------------------------------------- one tick


def run_tick(log_path: str, registry_path: Optional[str] = None,
             data_path: Optional[str] = None, at: Optional[str] = None,
             print_json: bool = False) -> Dict[str, Any]:
    """One scheduled cycle. A no-op when the inputs are unchanged — and a no-op writes NOTHING.

    The no-op path returns before ``_atomic_write``, so the log file's bytes (and therefore its
    SHA-256) are untouched. That is the idempotence guarantee, and ``prove-idempotence`` measures
    it.
    """
    registry, registry_note = _load_registry(registry_path)
    source = registry["source"]
    data_id = _data_identity(registry, data_path)
    digest = _input_digest(registry, data_id)
    at_stamp = _iso(at)

    log = _load_log(log_path)
    before = _file_sha256(log_path)

    if log.get("last_input_digest") == digest:
        result = {"action": "noop", "reason": "the inputs are unchanged since the last tick",
                  "input_digest": digest, "registry_source": source, "registry_note": registry_note,
                  "data": data_id,
                  "log_path": os.path.abspath(log_path),
                  "log_sha256_before": before, "log_sha256_after": before,
                  "chain_length": len(log.get("entries") or []),
                  "chain_head": (log.get("chain") or {}).get("head"),
                  "ticks": log.get("ticks"), "written": False}
        if print_json:
            print(json.dumps(result, indent=2, sort_keys=True, default=str))
        return result

    tick_payload = append_tick(log, registry, data_id, digest, at_stamp)
    _atomic_write(log_path, _serialise(log))
    after = _file_sha256(log_path)
    ok, checks = verify_log(log)
    result = {"action": "appended", "input_digest": digest, "registry_source": source,
              "registry_note": registry_note, "data": data_id,
              "log_path": os.path.abspath(log_path),
              "tick": tick_payload["tick"], "n_trials": tick_payload["n_trials"],
              "evaluator": tick_payload["evaluator"],
              "entries_appended": 1 + len(tick_payload["candidates"]),
              "log_sha256_before": before, "log_sha256_after": after,
              "chain_length": len(log["entries"]), "chain_head": log["chain"]["head"],
              "ticks": log["ticks"], "written": True,
              "verified": ok, "failed_checks": [c["check"] for c in checks if not c["ok"]]}
    if print_json:
        print(json.dumps(result, indent=2, sort_keys=True, default=str))
    return result


# --------------------------------------------------------------------------- verify (recomputation)


def verify_log(log: Any) -> Tuple[bool, List[Dict[str, Any]]]:
    """Verify a log by RECOMPUTATION: rebuild the chain with the repo's own ``AuditChain``, check
    the declared length/head/genesis, recompute the seal, and check that no entry claims a
    promotion the gate did not grant."""
    checks: List[Dict[str, Any]] = []

    def check(name: str, ok: bool, detail: str = "") -> bool:
        checks.append({"check": name, "ok": bool(ok), "detail": detail})
        return bool(ok)

    if not isinstance(log, dict):
        check("log_is_object", False, "the log is not a JSON object")
        return False, checks
    check("log_format", log.get("log_format") == LOG_FORMAT,
          "log_format=%r" % (log.get("log_format"),))
    check("single_audit_mechanism", log.get("second_audit_mechanism_built") is False,
          "second_audit_mechanism_built=%r" % (log.get("second_audit_mechanism_built"),))

    entries = log.get("entries")
    if not isinstance(entries, list):
        check("entries_is_list", False, "the log carries no 'entries' list")
        return False, checks

    try:
        rebuilt_ok = AuditChain.from_list(entries).verify()
        detail = "AuditChain.from_list(entries).verify() == %s" % rebuilt_ok
    except Exception as exc:                                     # noqa: BLE001 - report, don't crash
        rebuilt_ok, detail = False, "the chain could not be rebuilt: %s" % exc
    check("audit_chain_rebuild", rebuilt_ok, detail)

    chain = log.get("chain") or {}
    head = entries[-1]["entry_hash"] if entries else GENESIS
    check("chain_length", chain.get("length") == len(entries),
          "declared=%r actual=%d" % (chain.get("length"), len(entries)))
    check("chain_head", chain.get("head") == head,
          "declared=%r actual=%r" % (chain.get("head"), head))
    check("chain_genesis", chain.get("genesis") == GENESIS, "genesis=%r" % (chain.get("genesis"),))

    seal = log.get("seal") or {}
    fresh = seal_commitment({k: v for k, v in log.items() if k != "seal"})
    check("seal_commitment", seal.get("commitment") == fresh,
          "declared=%s recomputed=%s" % (str(seal.get("commitment"))[:16], fresh[:16]))
    check("seal_length", seal.get("chain_length") == len(entries),
          "declared=%r actual=%d" % (seal.get("chain_length"), len(entries)))
    check("seal_head", seal.get("head") == head,
          "declared=%r actual=%r" % (seal.get("head"), head))

    ticks = [e for e in entries
             if isinstance(e.get("payload"), dict) and e["payload"].get("kind") == "tick"]
    check("tick_count", log.get("ticks") == len(ticks),
          "declared=%r actual=%d" % (log.get("ticks"), len(ticks)))
    expected_digest = ticks[-1]["payload"]["input_digest"] if ticks else None
    check("last_input_digest_is_last_tick", log.get("last_input_digest") == expected_digest,
          "declared=%r last tick=%r" % (log.get("last_input_digest"), expected_digest))

    # The iron rule, checked on the record itself: nothing is promoted without an applied, passed
    # gate. A log claiming otherwise is not verified, whatever its hashes say.
    offenders: List[Any] = []
    for e in entries:
        payload = e.get("payload") if isinstance(e, dict) else None
        if not isinstance(payload, dict) or payload.get("kind") != "evaluation":
            continue
        if payload.get("disposition") != "promoted":
            continue
        gate = payload.get("gate") or {}
        if not (gate.get("applied") is True and gate.get("passed") is True):
            offenders.append(e.get("index"))
    check("no_promotion_without_gate", not offenders,
          "evaluation entries claiming promotion without an applied+passed gate: %r" % offenders)

    return all(c["ok"] for c in checks), checks


def _render(checks: Sequence[Dict[str, Any]], title: str) -> str:
    lines = [title, "=" * 62]
    for c in checks:
        lines.append("  [%s] %-32s %s" % ("PASS" if c["ok"] else "FAIL", c["check"], c["detail"]))
    lines.append("-" * 62)
    bad = [c["check"] for c in checks if not c["ok"]]
    if bad:
        lines.append("VERDICT: NOT VERIFIED — %d check(s) failed: %s" % (len(bad), ", ".join(bad)))
    else:
        lines.append("VERDICT: VERIFIED — the chain links intact, the seal recomputes, and no entry "
                     "claims a promotion the gate did not grant.")
    lines.append("=" * 62)
    return "\n".join(lines)


# --------------------------------------------------------------------------- the proof


def prove_idempotence(log_path: str, registry_path: Optional[str] = None,
                      data_path: Optional[str] = None, fresh: bool = False,
                      label: str = "", at: Optional[str] = None,
                      force: bool = False) -> Dict[str, Any]:
    """MEASURE idempotence: run the tick twice on unchanged inputs and compare the log's SHA-256.

    With ``fresh`` the log is removed first, so the first run genuinely appends and the second run
    is the re-run whose no-op is being proved. Without it, the steady state is proved instead (both
    runs no-op on an already-current log). Both are recorded; neither is asserted.

    ``fresh`` REFUSES to discard a log that carries committed ticks unless ``force`` is set: this
    log is an audit trail, and a proof must not be able to destroy one. Point ``--log`` at a scratch
    path for the from-scratch case.
    """
    if fresh and os.path.exists(log_path):
        existing = _load_log(log_path)
        if existing.get("ticks") and not force:
            raise LogNotDiscardable(
                "refusing to discard the log at %s: it carries %d committed tick(s). Point --log at "
                "a scratch path for the from-scratch proof, or pass --force to discard the history."
                % (os.path.abspath(log_path), existing.get("ticks")))
        os.unlink(log_path)

    first = run_tick(log_path, registry_path=registry_path, data_path=data_path, at=at)
    hash_before = _file_sha256(log_path)
    length_before = first.get("chain_length")
    head_before = first.get("chain_head")

    second = run_tick(log_path, registry_path=registry_path, data_path=data_path, at=at)
    hash_after = _file_sha256(log_path)

    log = _load_log(log_path)
    verified, checks = verify_log(log)
    bytes_before = os.path.getsize(log_path)
    return {
        "label": label,
        "log_path": os.path.abspath(log_path),
        "log_sha256_before_second_run": hash_before,
        "log_sha256_after_second_run": hash_after,
        "identical": hash_before == hash_after,
        "second_run_wrote_nothing": bool(second.get("written") is False),
        "first_run_action": first.get("action"),
        "second_run_action": second.get("action"),
        "chain_length_before_second_run": length_before,
        "chain_length_after_second_run": second.get("chain_length"),
        "chain_head_before_second_run": head_before,
        "chain_head_after_second_run": second.get("chain_head"),
        "log_bytes_before_second_run": bytes_before,
        "log_bytes_after_second_run": os.path.getsize(log_path),
        "unchanged_inputs": {"input_digest": first.get("input_digest"),
                             "registry_source": first.get("registry_source"),
                             "data": first.get("data")},
        "log_verified_after": verified,
        "failed_checks": [c["check"] for c in checks if not c["ok"]],
        # the file bytes ARE the canonical form, so this equality is a second, independent check
        "file_hash_equals_canonical_hash": hash_after == _digest_of(log),
    }


def _synthetic_log() -> Dict[str, Any]:
    """A two-entry log built in memory, for the guard battery. No disk, no registry."""
    log = _new_log()
    chain = _chain_of(log)
    chain.append({"kind": "tick", "tick": 1, "at": "1970-01-01T00:00:00Z",
                  "input_digest": "0" * 64, "n_trials": 1})
    chain.append({"kind": "evaluation", "tick": 1, "candidate": "SYNTH",
                  "gate": {"applied": True, "passed": False, "reasons": ["synthetic"]},
                  "score": NOT_MEASURED, "disposition": "retired", "reason": "synthetic"})
    return _commit(log, chain)


def guard_battery() -> List[Dict[str, Any]]:
    """Measure the two bans, with the mirror cases, so neither guard can be 'always refuse'."""
    cases: List[Dict[str, Any]] = []

    def case(name: str, fn: Any, expect: str) -> None:
        try:
            outcome = fn()
        except RawReturnPromotionRefused as exc:
            outcome = "REFUSED: %s" % exc
        ok = (outcome == expect) if expect != "REFUSED" else str(outcome).startswith("REFUSED")
        cases.append({"case": name, "outcome": str(outcome)[:160], "expected": expect, "ok": bool(ok)})

    case("a bare number (a raw return) cannot promote",
         lambda: disposition_for(0.42)[0], "REFUSED")
    case("a dict carrying net_return and no gate block cannot promote",
         lambda: disposition_for({"candidate": "X", "net_return": 0.42})[0], "REFUSED")
    case("a dict carrying 'return' and no gate block cannot promote",
         lambda: disposition_for({"candidate": "X", "return": 0.42})[0], "REFUSED")
    case("no gate verdict at all -> not_evaluated",
         lambda: disposition_for({"candidate": "X"})[0], "not_evaluated")
    case("a claim of promoted=True with EMPTY gate evidence cannot promote",
         lambda: disposition_for({"candidate": {"id": "X"}, "gate_evidence": {}, "disposition": "",
                                  "promoted": True})[0], "REFUSED")
    case("MIRROR: gate_evidence present + disposition promoted -> promoted",
         lambda: disposition_for({"candidate": {"id": "X"}, "gate_evidence": {"net": 0.1},
                                  "disposition": "promoted", "promoted": True})[0], "promoted")
    case("gate_evidence present + disposition retired -> retired",
         lambda: disposition_for({"candidate": {"id": "X"}, "gate_evidence": {"net": -0.1},
                                  "disposition": "retired", "promoted": False})[0], "retired")
    case("gate applied but passed=None (NOT MEASURED) -> blocked",
         lambda: disposition_for({"candidate": "X", "gate": {"applied": True, "passed": None}})[0],
         "blocked")
    case("gate applied and passed=False -> retired",
         lambda: disposition_for({"candidate": "X",
                                  "gate": {"applied": True, "passed": False,
                                           "reasons": ["negative net"]}})[0], "retired")
    case("MIRROR: gate applied and passed=True -> promoted",
         lambda: disposition_for({"candidate": "X",
                                  "gate": {"applied": True, "passed": True}})[0], "promoted")

    good = _synthetic_log()
    ok_good, _ = verify_log(good)
    cases.append({"case": "MIRROR: an honest synthetic log verifies",
                  "outcome": "verified=%s" % ok_good, "expected": "verified=True",
                  "ok": bool(ok_good)})

    tampered = _synthetic_log()
    tampered["entries"][1]["payload"]["disposition"] = "promoted"
    ok_tampered, _ = verify_log(tampered)
    cases.append({"case": "TAMPER: a rewritten disposition is caught",
                  "outcome": "verified=%s" % ok_tampered, "expected": "verified=False",
                  "ok": ok_tampered is False})

    dropped = _synthetic_log()
    dropped["entries"] = dropped["entries"][:-1]
    ok_dropped, _ = verify_log(dropped)
    cases.append({"case": "TAMPER: dropping the last entry is caught by the seal",
                  "outcome": "verified=%s" % ok_dropped, "expected": "verified=False",
                  "ok": ok_dropped is False})

    return cases


def _describe_sibling(path: str) -> str:
    """What a parallel unit's file is at the moment the record is written — absent, a TDD-RED stub,
    or present. Reported as a state, not as a promise about what it will become."""
    if not os.path.exists(path):
        return "absent"
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            head = fh.read(4096)
    except OSError as exc:                                       # pragma: no cover - defensive
        return "present (unreadable: %s)" % exc
    if "STUB" in head.upper():
        return "present (TDD-RED stub at write time; not the live implementation)"
    return "present"


def _last_tick_state(log: Dict[str, Any]) -> Dict[str, Any]:
    """The registry state as of the last committed tick — read from the chain, not recomputed."""
    entries = log.get("entries") or []
    ticks = [e for e in entries
             if isinstance(e.get("payload"), dict) and e["payload"].get("kind") == "tick"]
    if not ticks:
        return {"tick": None, "n_trials": None, "candidates": []}
    last = ticks[-1]["payload"]
    evals = [e["payload"] for e in entries
             if isinstance(e.get("payload"), dict)
             and e["payload"].get("kind") == "evaluation"
             and e["payload"].get("tick") == last["tick"]]
    return {
        "tick": last["tick"],
        "at": last.get("at"),
        "n_trials": last.get("n_trials"),
        "registry_source": last.get("registry_source"),
        "registry_source_note": last.get("registry_source_note"),
        "registry_provisional": last.get("registry_provisional"),
        "input_digest": last.get("input_digest"),
        "data": last.get("data"),
        "evaluator": last.get("evaluator"),
        "candidates": [{"candidate": e.get("candidate"), "disposition": e.get("disposition"),
                        "registered_status": e.get("registered_status"),
                        "score": e.get("score"), "gate": e.get("gate"),
                        "evidence": e.get("evidence"),
                        "runner_disposition": e.get("runner_disposition"),
                        "reason": e.get("reason")}
                       for e in evals],
    }


def prove_change_response(scratch_dir: str, registry_path: Optional[str] = None) -> Dict[str, Any]:
    """MEASURE that a CHANGED input produces exactly ONE new tick, and that re-running on the now
    unchanged input writes nothing. Idempotence must not mean 'the job never ticks'.

    Sequence, on a scratch log: append, no-op, change the data file, append, no-op — with the log
    hash compared across the final no-op.
    """
    log_path = os.path.join(scratch_dir, "change_log.json")
    data_path = os.path.join(scratch_dir, "bars.csv")
    with open(data_path, "w", encoding="utf-8") as fh:
        fh.write("time,close\n1,1.0\n")
    a1 = run_tick(log_path, registry_path=registry_path, data_path=data_path)
    a2 = run_tick(log_path, registry_path=registry_path, data_path=data_path)
    with open(data_path, "w", encoding="utf-8") as fh:
        fh.write("time,close\n1,1.0\n2,1.1\n")
    b1 = run_tick(log_path, registry_path=registry_path, data_path=data_path)
    hash_before = _file_sha256(log_path)
    b2 = run_tick(log_path, registry_path=registry_path, data_path=data_path)
    hash_after = _file_sha256(log_path)
    log = _load_log(log_path)
    verified, checks = verify_log(log)
    actions = [a1["action"], a2["action"], b1["action"], b2["action"]]
    return {
        "label": "changed data: exactly one new tick, then no-op",
        "actions": actions,
        "expected_actions": ["appended", "noop", "appended", "noop"],
        "actions_as_expected": actions == ["appended", "noop", "appended", "noop"],
        "ticks": log["ticks"],
        "chain_length": log["chain"]["length"],
        "entries_per_tick": 1 + len(_candidates(_load_registry(registry_path)[0])),
        "log_sha256_before_final_run": hash_before,
        "log_sha256_after_final_run": hash_after,
        "identical": hash_before == hash_after,
        "log_verified_after": verified,
        "failed_checks": [c["check"] for c in checks if not c["ok"]],
    }


def build_record(log_path: str, registry_path: Optional[str] = None,
                 data_path: Optional[str] = None) -> Dict[str, Any]:
    """Run the whole proof battery and assemble ``out/wave_loop/L3.json``.

    Two independent idempotence measurements are taken: one on a FRESH log in a temporary
    directory (proving append-then-no-op from scratch) and one on the canonical log path (proving
    the steady-state no-op). Both hashes are reported.
    """
    scratch = tempfile.mkdtemp(prefix="loop_proof_")
    try:
        fresh_proof = prove_idempotence(os.path.join(scratch, "loop_log.json"),
                                        registry_path=registry_path, data_path=data_path,
                                        fresh=True, label="fresh log: append, then no-op")
        change_proof = prove_change_response(scratch, registry_path=registry_path)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    steady_proof = prove_idempotence(log_path, registry_path=registry_path, data_path=data_path,
                                     fresh=False, label="canonical log: steady-state no-op")

    log = _load_log(log_path)
    verified, checks = verify_log(log)
    cases = guard_battery()
    return {
        "unit": "L3",
        "kind": "continuous schedule",
        "deliverable": ("a scheduled tick that re-evaluates the live registry as new data arrives "
                        "and appends each evaluation to the EXISTING tamper-evident chain, "
                        "idempotent by measurement and unable to promote on a raw return"),
        "tool": PRODUCED_BY,
        "doc": "docs/LOOP_SCHEDULE.md",
        "log_format": LOG_FORMAT,
        "schedule_version": SCHEDULE_VERSION,
        "chain_reused": {
            "chain_class": "mql5bots.evidence.audit_chain.AuditChain",
            "reused_from": "tools/enforcement_record.py",
            "canonical_hashing": "tools/enforcement_record.py:_canon / _sha256_hex",
            "seal_function": "tools/enforcement_record.py:seal_commitment",
            "second_audit_mechanism_built": False,
            "note": ("this tool defines no hashing, no linking and no seal of its own; it adds a "
                     "payload schema for evaluation ticks inside the one existing chain"),
        },
        "idempotence": {
            "requirement": ("a re-run on UNCHANGED data must write NOTHING NEW; a scheduled job "
                            "that appends a duplicate entry every tick corrupts its own audit "
                            "trail"),
            "method": ("key the tick on a SHA-256 input digest (registry source, registry content, "
                       "n_trials, data identity, gate specification, schedule version); a tick "
                       "whose digest equals the last committed tick returns before any write; "
                       "measured by running the tick twice on unchanged inputs and comparing the "
                       "log file's SHA-256 before and after the second run"),
            "proofs": [fresh_proof, steady_proof],
            "both_identical": bool(fresh_proof["identical"] and steady_proof["identical"]),
            "change_response": change_proof,
            "log_sha256": steady_proof["log_sha256_after_second_run"],
        },
        "never_promotes_on_raw_return": {
            "guard": "tools/loop_schedule.py:disposition_for -> RawReturnPromotionRefused",
            "rule": ("promoted only on a verdict with gate.applied is True and gate.passed is True; "
                     "gate.passed=None is NOT MEASURED and is blocked, never promoted"),
            "cases": cases,
            "all_cases_hold": all(c["ok"] for c in cases),
        },
        "log_state": {
            "path": os.path.abspath(log_path),
            "verified": verified,
            "failed_checks": [c["check"] for c in checks if not c["ok"]],
            "chain_length": log["chain"]["length"],
            "chain_head": log["chain"]["head"],
            "chain_genesis": log["chain"]["genesis"],
            "seal_commitment": log["seal"]["commitment"],
            "ticks": log["ticks"],
            "last_tick": _last_tick_state(log),
        },
        "commands": [
            "env -u PYTHONPATH /usr/bin/python3 tools/loop_schedule.py tick",
            "env -u PYTHONPATH /usr/bin/python3 tools/loop_schedule.py status",
            "env -u PYTHONPATH /usr/bin/python3 tools/loop_schedule.py verify",
            "env -u PYTHONPATH /usr/bin/python3 tools/loop_schedule.py prove-idempotence --fresh",
            "env -u PYTHONPATH /usr/bin/python3 tools/loop_schedule.py record --out out/wave_loop/L3.json",
        ],
        "siblings_at_write_time": {
            "src/mql5bots/loop/registry.py": _describe_sibling(
                os.path.join(_ROOT, "src", "mql5bots", "loop", "registry.py")),
            "tools/eval_runner.py": _describe_sibling(EVALUATOR_TOOL),
            "note": ("unit L1 runs in parallel. This schedule codes against the interface the brief "
                     "describes (a per-candidate machine-readable gate verdict) AND against the "
                     "shape L1's own module returns; when the registry yields no candidates or the "
                     "evaluator produces no verdict, the tick records not_evaluated with a score of "
                     "None rather than inventing a score. The tick entry names the registry source "
                     "it actually used."),
        },
        "bots_withheld": True,
        "no_performance_claim": True,
        "evidence_boundary": EVIDENCE_BOUNDARY,
    }


# --------------------------------------------------------------------------- CLI


def _status(log_path: str) -> int:
    log = _load_log(log_path)
    verified, checks = verify_log(log)
    state = _last_tick_state(log)
    print("LOOP SCHEDULE — STATUS")
    print("=" * 62)
    print("  log:                %s" % os.path.abspath(log_path))
    print("  log sha256:         %s" % _file_sha256(log_path))
    print("  chain length:       %d" % log["chain"]["length"])
    print("  chain head:         %s" % log["chain"]["head"])
    print("  ticks:              %d" % log["ticks"])
    print("  last input digest:  %s" % log["last_input_digest"])
    print("  last tick:          %s at %s" % (state["tick"], state.get("at")))
    print("  registry source:    %s" % state.get("registry_source"))
    if state.get("registry_source_note"):
        print("  registry note:      %s" % state["registry_source_note"])
    print("  n_trials:           %s" % state.get("n_trials"))
    print("  evaluator:          %s" % state.get("evaluator"))
    for c in state["candidates"]:
        score = c["score"]
        gate = c.get("gate") or {}
        print("    %-20s %-14s gate=%s score=%s"
              % (c["candidate"], c["disposition"],
                 "passed" if gate.get("passed") is True else
                 ("failed" if gate.get("passed") is False else "NOT MEASURED"),
                 "NOT MEASURED" if score is None else score))
    print("  verified:           %s" % verified)
    if not verified:
        print("  failed checks:      %r" % [c["check"] for c in checks if not c["ok"]])
    print("=" * 62)
    return 0 if verified else 3


def _verify(log_path: str) -> int:
    log = _load_log(log_path)
    verified, checks = verify_log(log)
    print(_render(checks, "LOOP SCHEDULE LOG — VERIFICATION"))
    return 0 if verified else 3


def _prove(log_path: str, registry_path: Optional[str], data_path: Optional[str],
           fresh: bool, record: Optional[str], force: bool = False) -> int:
    try:
        proof = prove_idempotence(log_path, registry_path=registry_path, data_path=data_path,
                                  fresh=fresh, force=force,
                                  label="fresh log: append, then no-op" if fresh
                                  else "canonical log: steady-state no-op")
    except LogNotDiscardable as exc:
        sys.stderr.write("error: %s\n" % exc)
        return 2
    print("LOOP SCHEDULE — IDEMPOTENCE PROOF (%s)" % proof["label"])
    print("=" * 62)
    print("  log:                          %s" % proof["log_path"])
    print("  run 1 action:                 %s" % proof["first_run_action"])
    print("  run 2 action:                 %s" % proof["second_run_action"])
    print("  log sha256 before run 2:      %s" % proof["log_sha256_before_second_run"])
    print("  log sha256 after run 2:       %s" % proof["log_sha256_after_second_run"])
    print("  IDENTICAL:                    %s" % proof["identical"])
    print("  run 2 wrote nothing:          %s" % proof["second_run_wrote_nothing"])
    print("  chain length before/after:    %s / %s" % (proof["chain_length_before_second_run"],
                                                       proof["chain_length_after_second_run"]))
    print("  log bytes before/after:       %d / %d" % (proof["log_bytes_before_second_run"],
                                                      proof["log_bytes_after_second_run"]))
    print("  file hash == canonical hash:  %s" % proof["file_hash_equals_canonical_hash"])
    print("  log verified after:           %s" % proof["log_verified_after"])
    print("=" * 62)
    if record:
        directory = os.path.dirname(os.path.abspath(record))
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(record, "w", encoding="utf-8") as fh:
            json.dump(proof, fh, indent=2, sort_keys=True, default=str)
        print("written: %s" % record)
    return 0 if (proof["identical"] and proof["second_run_wrote_nothing"]) else 3


def _guards() -> int:
    cases = guard_battery()
    print("LOOP SCHEDULE — GUARD BATTERY")
    print("=" * 62)
    for c in cases:
        print("  [%s] %-58s -> %s" % ("OK  " if c["ok"] else "FAIL", c["case"], c["outcome"]))
    print("-" * 62)
    ok = all(c["ok"] for c in cases)
    print("VERDICT: %s" % ("all guards hold" if ok else
                           "GUARD FAILED: %r" % [c["case"] for c in cases if not c["ok"]]))
    print("=" * 62)
    return 0 if ok else 3


def _record(log_path: str, registry_path: Optional[str], data_path: Optional[str],
            out_path: str) -> int:
    rec = build_record(log_path, registry_path=registry_path, data_path=data_path)
    directory = os.path.dirname(os.path.abspath(out_path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=2, sort_keys=True, default=str)
    idem = rec["idempotence"]
    print("LOOP SCHEDULE — RECORD")
    print("=" * 62)
    for p in idem["proofs"]:
        print("  %s" % p["label"])
        print("    before: %s" % p["log_sha256_before_second_run"])
        print("    after:  %s" % p["log_sha256_after_second_run"])
        print("    identical: %s" % p["identical"])
    print("  both identical:      %s" % idem["both_identical"])
    ch = idem["change_response"]
    print("  change response:     %s (ticks=%s, identical=%s)"
          % (ch["actions"], ch["ticks"], ch["identical"]))
    print("  guards all hold:     %s" % rec["never_promotes_on_raw_return"]["all_cases_hold"])
    print("  log verified:        %s" % rec["log_state"]["verified"])
    print("  chain length:        %s" % rec["log_state"]["chain_length"])
    print("  written:             %s" % out_path)
    print("=" * 62)
    ok = (idem["both_identical"] and ch["actions_as_expected"] and ch["identical"]
          and rec["never_promotes_on_raw_return"]["all_cases_hold"]
          and rec["log_state"]["verified"])
    return 0 if ok else 3


def _add_common(parser: argparse.ArgumentParser) -> None:
    """``--log`` / ``--registry`` / ``--data`` on a SUBparser, with ``SUPPRESS`` as the default so an
    option given before the subcommand is not overwritten by the subparser's own default."""
    parser.add_argument("--log", default=argparse.SUPPRESS, help="the loop log")
    parser.add_argument("--registry", default=argparse.SUPPRESS, help="a registry JSON document")
    parser.add_argument("--data", default=argparse.SUPPRESS,
                        help="a file whose SHA-256 identifies the data this tick evaluated against")
    parser.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                        help="print the result as JSON")


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="loop_schedule",
        description=("The continuous loop schedule — one tick re-evaluates the live candidate "
                     "registry and appends to the repo's EXISTING SHA-256 audit chain. Idempotent: "
                     "a re-run on unchanged data writes nothing. It never promotes on a raw return."))
    parser.add_argument("--log", default=DEFAULT_LOG,
                        help="the loop log (default: %s)" % DEFAULT_LOG)
    parser.add_argument("--registry", default=None,
                        help="a registry JSON document; overrides the registry module and the "
                             "default file candidates")
    parser.add_argument("--data", default=None,
                        help="a file whose SHA-256 identifies the data this tick evaluated against")
    parser.add_argument("--at", default=None, help="an explicit UTC timestamp for the tick entry")
    parser.add_argument("--json", action="store_true", help="print the result as JSON")

    sub = parser.add_subparsers(dest="command")
    for name, help_text in (("tick", "run one scheduled cycle (the default)"),
                            ("status", "print the chain state and the last tick's dispositions"),
                            ("verify", "verify the log by recomputation"),
                            ("guards", "measure the raw-return and tamper guards")):
        _add_common(sub.add_parser(name, help=help_text))
    p_prove = sub.add_parser("prove-idempotence",
                             help="measure idempotence: run twice, compare the log hash")
    _add_common(p_prove)
    p_prove.add_argument("--fresh", action="store_true",
                         help="remove the log first, so run 1 genuinely appends (refused for a log "
                              "that carries committed ticks unless --force)")
    p_prove.add_argument("--force", action="store_true",
                         help="with --fresh, discard a log that already carries committed ticks")
    p_prove.add_argument("--record", default=None, help="write the proof JSON to this path")
    p_rec = sub.add_parser("record", help="run the proof battery and write the unit record")
    _add_common(p_rec)
    p_rec.add_argument("--out", default=os.path.join(_ROOT, "out", "wave_loop", "L3.json"))

    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.command == "status":
        return _status(args.log)
    if args.command == "verify":
        return _verify(args.log)
    if args.command == "prove-idempotence":
        return _prove(args.log, args.registry, args.data, args.fresh, args.record, args.force)
    if args.command == "guards":
        return _guards()
    if args.command == "record":
        return _record(args.log, args.registry, args.data, args.out)

    result = run_tick(args.log, registry_path=args.registry, data_path=args.data, at=args.at,
                      print_json=args.json)
    if not args.json:
        print("LOOP SCHEDULE — TICK: %s" % result["action"])
        print("  log:                %s" % result["log_path"])
        print("  input digest:       %s" % result["input_digest"])
        print("  registry source:    %s" % result["registry_source"])
        print("  written:            %s" % result["written"])
        if result.get("written"):
            print("  tick:               %s" % result["tick"])
            print("  n_trials:           %s" % result["n_trials"])
            print("  evaluator:          %s" % result["evaluator"])
            print("  entries appended:   %s" % result["entries_appended"])
            print("  chain length:       %s" % result["chain_length"])
            print("  chain head:         %s" % result["chain_head"])
            print("  log sha256:         %s" % result["log_sha256_after"])
            print("  verified:           %s" % result["verified"])
        else:
            print("  reason:             %s" % result["reason"])
            print("  log sha256:         %s" % result["log_sha256_after"])
    return 0 if (result.get("action") == "noop" or result.get("verified")) else 3


if __name__ == "__main__":
    raise SystemExit(main())
