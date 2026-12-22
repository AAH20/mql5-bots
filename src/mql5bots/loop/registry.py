"""The WAVE_LOOP candidate registry — the single source of truth for what has been tried.

WHY THIS EXISTS
---------------
Evaluation in this programme was MANUAL: a wave ran, a gate was applied, a verdict was written,
and nothing accumulated. There was no record of what had been tried and no way to re-test a
candidate as new data arrived. This module is that record, made structural.

WHAT A CANDIDATE IS
-------------------
A candidate is a DECLARED specification, not a parameter sweep:

* an ``id`` — a stable name,
* a ``hypothesis`` STATED IN WORDS — the claim the candidate makes,
* its ``params`` — the frozen inputs,
* its ``registered_at`` timestamp,
* its ``status`` — ``live``, ``retired`` or ``promoted``.

**A candidate with no stated hypothesis is REFUSED.** A hypothesis-free entry is a parameter
search wearing a name: there is nothing to falsify, so nothing is learned by running it. That
refusal is ``MissingHypothesis``, raised at construction, so the defect cannot be expressed
through this API at all.

THE THREE STRUCTURAL RULES (from docs/WAVE_LOOP_BRIEF.md)
---------------------------------------------------------
1. **A budget.** The registry is finite and every addition is declared. ``n_trials()`` is DERIVED
   from the registry — the count of registered candidates — never hand-entered, so a family that
   quietly grows cannot test a new candidate against an un-deflated bar.
2. **The deflator reads the registry.** ``n_trials()`` is the number the deflated Sharpe is fed;
   it is a property of the data structure, not a parameter anyone types.
3. **A kill rule.** A candidate that fails the gate is ``retired`` with its reason recorded; a
   failed candidate is not quietly re-parameterised until it passes. (The MECHANISM that applies
   the kill rule on a fresh failure is a sibling unit's job; this module holds the state.)

THE SEED IS TAKEN FROM THE RECORDS, NOT INVENTED
------------------------------------------------
``seed_from_records`` registers the candidates this programme has ACTUALLY evaluated, read from
``out/wave_alpha/A1.json`` (the yield-curve macro regime) and ``out/wave_alpha/A2.json`` (the six
FX bots re-tested at the measured cost). A registry that started empty and claimed coverage would
be worse than no registry. Each seeded candidate's measured evidence is copied from the record and
its hypothesis is quoted from the record (A1) or from the bot's own documented thesis (A2); the
registration timestamp is the record file's own write time.

``None`` is NOT MEASURED, never 0.0 — the evidence dicts carry ``None`` where the record measured
nothing (e.g. Apex_QuoteLadder's net: an EMPTY BOOK is not a P&L of zero).

SCOPE / EVIDENCE BOUNDARY
-------------------------
IMPLEMENTED: this registry and its seed. NOT IMPLEMENTED HERE: any strategy, any backtest, any
market data, and any promotion. This module holds a record; it computes no performance figure and
it promotes nothing.
"""
from __future__ import annotations

import ast
import datetime as _dt
import json
import os
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Mapping, Optional

# --------------------------------------------------------------------------- errors


class CandidateError(Exception):
    """Base class for every error raised by the loop registry."""


class MissingHypothesis(CandidateError):
    """Raised when a candidate is declared with no hypothesis stated in words.

    A candidate without a hypothesis is a parameter search wearing a name: there is no claim to
    falsify, so running it cannot teach anything.
    """


class DuplicateCandidate(CandidateError):
    """Raised when an id is registered twice. One id, one declared specification."""


class UnknownCandidate(CandidateError):
    """Raised when an unregistered id is looked up."""


# --------------------------------------------------------------------------- declared vocabulary

#: The declared lifecycle. A candidate is live (declared, awaiting/undergoing evaluation),
#: retired (failed the gate, with its reason recorded) or promoted (passed the gate).
STATUSES = ("live", "retired", "promoted")

#: The registry schema version. Bumped when the stored shape of a candidate changes.
SCHEMA_VERSION = "1.0"

#: Repo root, derived from this file's location (src/mql5bots/loop/registry.py).
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

A1_RECORD = os.path.join("out", "wave_alpha", "A1.json")
A2_RECORD = os.path.join("out", "wave_alpha", "A2.json")

#: bot id -> the Python module that states the bot's thesis. Declared, not guessed: the mapping is
#: the fleet's own naming (mql5/Apex_<Name>.mq5 <-> src/mql5bots/<module>.py).
BOT_MODULES = {
    "Apex_ExecutionAC": "execution_almgren_chriss.py",
    "Apex_FadeExtreme": "fade_extreme.py",
    "Apex_GoldTrend": "gold_trend.py",
    "Apex_QuoteLadder": "quote_ladder.py",
    "Apex_SessionBreak": "session_break.py",
    "Apex_VolExpansion": "vol_expansion.py",
}


# --------------------------------------------------------------------------- the candidate


@dataclass(frozen=True)
class Candidate:
    """One DECLARED candidate specification.

    ``hypothesis`` is mandatory and must be stated in words. ``status`` is one of ``STATUSES``.
    ``evidence`` holds the MEASURED gate inputs copied from the record, with ``None`` for anything
    the record did not measure (never 0.0).
    """

    id: str
    hypothesis: str
    params: Mapping[str, Any] = field(default_factory=dict)
    registered_at: str = ""
    status: str = "live"
    version: int = 1
    source: str = ""
    status_reason: str = ""
    evidence: Optional[Mapping[str, Any]] = None

    def __post_init__(self) -> None:
        if not self.id or not str(self.id).strip():
            raise CandidateError("a candidate needs a non-empty id")
        if self.hypothesis is None or not str(self.hypothesis).strip():
            raise MissingHypothesis(
                "candidate %r has no stated hypothesis: a candidate without a hypothesis is a "
                "parameter search wearing a name" % (self.id,))
        if not self.registered_at or not str(self.registered_at).strip():
            raise CandidateError("candidate %r has no registration timestamp" % (self.id,))
        if self.status not in STATUSES:
            raise CandidateError("candidate %r has undeclared status %r (declared: %s)"
                                 % (self.id, self.status, ", ".join(STATUSES)))


# --------------------------------------------------------------------------- the registry


class Registry:
    """A declared, versioned set of candidate specifications.

    The single source of truth for what has been tried. ``n_trials()`` is DERIVED from the set,
    so the trial count a deflated Sharpe is fed can never be typed in by hand.
    """

    def __init__(self, candidates: Optional[Iterable[Candidate]] = None,
                 version: str = SCHEMA_VERSION) -> None:
        self._by_id: Dict[str, Candidate] = {}
        self.version = version
        for candidate in (candidates or ()):
            self.register(candidate)

    def register(self, candidate: Candidate) -> Candidate:
        """Add a declared candidate. Refuses a missing hypothesis (at construction) and a
        duplicate id. Returns the candidate so registration reads as a declaration."""
        if candidate.id in self._by_id:
            raise DuplicateCandidate(
                "candidate %r is already registered — one id, one declared specification"
                % (candidate.id,))
        self._by_id[candidate.id] = candidate
        return candidate

    def get(self, candidate_id: str) -> Candidate:
        try:
            return self._by_id[candidate_id]
        except KeyError:
            raise UnknownCandidate("unknown candidate %r (have: %s)"
                                   % (candidate_id, ", ".join(sorted(self._by_id)) or "none"))

    def all(self) -> List[Candidate]:
        """Every candidate, deterministically ordered by id."""
        return [self._by_id[k] for k in sorted(self._by_id)]

    def live(self) -> List[Candidate]:
        """Candidates still being evaluated — the set a schedule re-tests on new data."""
        return [c for c in self.all() if c.status == "live"]

    def n_trials(self) -> int:
        """The declared trial count, DERIVED from the registry — never hand-entered.

        This is the number the deflated Sharpe is fed, so a family that grows cannot silently
        inflate its own significance.
        """
        return len(self._by_id)

    def __len__(self) -> int:
        return len(self._by_id)

    def __iter__(self):
        return iter(self.all())

    def __contains__(self, candidate_id: object) -> bool:
        return candidate_id in self._by_id


# --------------------------------------------------------------------------- the seed


def _read_json(path: str) -> Dict[str, Any]:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _record_timestamp(path: str) -> str:
    """The record's own write time, as ISO-8601 UTC.

    The records carry no explicit registration date, so the timestamp is taken from the record
    file itself rather than invented — it is when the hypothesis and its result were fixed.
    """
    return _dt.datetime.fromtimestamp(os.path.getmtime(path), _dt.timezone.utc).isoformat()


def _bot_thesis(root: str, module: str) -> str:
    """The bot's documented thesis — the first non-empty line of its module docstring.

    Quoted from the bot's own source so the hypothesis is taken from the record, not written here.
    """
    path = os.path.join(root, "src", "mql5bots", module)
    try:
        with open(path, encoding="utf-8") as fh:
            doc = ast.get_docstring(ast.parse(fh.read())) or ""
    except (OSError, SyntaxError):
        return ""
    lines = [ln.strip() for ln in doc.splitlines() if ln.strip()]
    return lines[0] if lines else ""


def _seed_a1(reg: Registry, root: str) -> None:
    path = os.path.join(root, A1_RECORD)
    rec = _read_json(path)
    pre = rec["pre_registration"]
    ge = rec["gate_evidence"]
    dsi = ge.get("deflated_sharpe_inputs", {}) or {}
    params = {
        "threshold_sessions": pre["primary"]["threshold_sessions"],
        "scale": pre["primary"]["scale"],
        "direction": pre["primary"]["direction"],
        "dev_window": list(pre["dev_window"]),
        "test_window": list(pre["test_window"]),
        "measured_cost_bps": pre["measured_cost_bps"],
        "trial_family_size": pre["trial_family_size"],
    }
    evidence = {
        "record": A1_RECORD.replace(os.sep, "/"),
        "command": "python out/wave_alpha/measure_a1.py",
        "window": "%s..%s" % (pre["test_window"][0], pre["test_window"][1]),
        "measured_cost_bps": pre["measured_cost_bps"],
        "net_total_return": ge["primary_net_total_return"],
        "buyhold_total_return": ge["primary_buyhold_total_return"],
        "information_ratio": ge["primary_information_ratio"],
        "deflated_sharpe_phi_z": ge["deflated_sharpe_phi_z"],
        "pbo": ge["pbo"],
        "n_trials": dsi.get("n_trials"),
    }
    reg.register(Candidate(
        id="yield_curve_regime",
        hypothesis=rec["candidate"],
        params=params,
        registered_at=_record_timestamp(path),
        status="retired",
        source=A1_RECORD.replace(os.sep, "/"),
        status_reason=rec["verdict"],
        evidence=evidence,
    ))


def _seed_a2(reg: Registry, root: str) -> None:
    path = os.path.join(root, A2_RECORD)
    rec = _read_json(path)
    cost = rec["cost_model"]["measured_mean_bps_per_change"]
    cost_key = "%s" % cost
    stamp = _record_timestamp(path)
    reason = rec["verdict"]["statement"]
    for bot_id, bot in rec["per_bot"].items():
        per_level = bot.get("per_level") or {}
        level = per_level.get(cost_key, {})
        net = level.get("total_return")
        ir = (bot.get("ir_vs_buyhold") or {}).get(cost_key)
        first_year = bot.get("first_year")
        last_year = bot.get("last_year")
        window = "%s-01-01..%s-12-31" % (first_year, last_year)
        module = BOT_MODULES.get(bot_id, "")
        thesis = _bot_thesis(root, module) if module else ""
        hypothesis = "%s -- tested at the measured %s bps cost against buy-and-hold on %s (%s)" % (
            thesis or bot_id, cost, bot.get("symbol") or "the bot's own symbol", window)
        params = {
            "symbol": bot.get("symbol"),
            "years_served": bot.get("years_served"),
            "period": bot.get("period"),
            "measured_cost_bps": cost,
            "missing_years": list(bot.get("missing_years", [])),
            "thesis_source": "src/mql5bots/%s" % module if module else None,
        }
        evidence = {
            "record": A2_RECORD.replace(os.sep, "/"),
            "command": "python tools/true_cost_retest.py",
            "window": window,
            "measured_cost_bps": cost,
            "net_total_return": net,
            "buyhold_total_return": bot.get("buyhold_total_return"),
            "information_ratio": ir,
            # A2 measured net and IR at cost; it measured NO deflated Sharpe and NO PBO for these
            # bots. Recorded as NOT MEASURED (None), never as a passing 0.
            "deflated_sharpe_phi_z": None,
            "pbo": None,
        }
        reg.register(Candidate(
            id=bot_id,
            hypothesis=hypothesis,
            params=params,
            registered_at=stamp,
            status="retired",
            source=A2_RECORD.replace(os.sep, "/"),
            status_reason=reason,
            evidence=evidence,
        ))


def seed_from_records(registry: Optional[Registry] = None, *, root: Optional[str] = None) -> Registry:
    """Register the candidates this programme has ACTUALLY evaluated, read from the records.

    Seeds ``out/wave_alpha/A1.json`` and ``out/wave_alpha/A2.json`` into ``registry`` (a fresh one
    by default). Re-seeding an already-seeded registry raises ``DuplicateCandidate`` — the record
    is not silently doubled.
    """
    reg = registry if registry is not None else Registry()
    base = root or REPO_ROOT
    _seed_a1(reg, base)
    _seed_a2(reg, base)
    return reg


def default_registry(root: Optional[str] = None) -> Registry:
    """A fresh registry seeded from the programme's records."""
    return seed_from_records(Registry(), root=root)
