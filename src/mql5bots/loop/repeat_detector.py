"""The WAVE_EVOLVE repeat detector and the derivation requirement — the refusal to repeat.

WHY THIS EXISTS
---------------
L2 retires a failed candidate. That is only half the job. A retirement that is not *learned from*
means the same failure can be re-purchased next week under a new name — which is the p-hacking
failure mode this programme exists to prevent, arriving by the back door.

The owner's requirement is three separate properties, and this module supplies two of them (the
failure ledger is a sibling unit's file):

* **do not repeat the same failure** — a new candidate whose **cause class** AND **parameter
  region** match a retired failure is **REFUSED** unless it declares what changed.
* **keep improving and evolving** — a candidate that addresses a failure must **CITE** it and state
  what changed, so failures *generate* the next generation rather than just accumulating.

THE DEFINITION, because a loose definition makes the detector useless
--------------------------------------------------------------------
**A repeat is (cause class, parameter region) — NOT the exact parameters.** A near-duplicate is the
actual threat; an exact duplicate is trivial to catch.

* **Cause class — DERIVED, never declared.** It comes from the gate's own failing checks
  (``tools/eval_runner.py:GATE_CONDITIONS``): ``positive_net_at_measured_cost``,
  ``positive_information_ratio``, ``deflated_sharpe_ge_0.97``, ``pbo_below_0.5``, plus the
  ``not_measured`` list the gate already records. Each maps to exactly one class in
  :data:`CHECK_CAUSE_CLASS`. **A class the records carry no check for is NOT created** (the brief's
  iron rule: do not invent a taxonomy the records do not support), and a check name this taxonomy
  does not know is REFUSED (:class:`UnknownGateCheck`) rather than dropped, so the taxonomy cannot
  drift away from the gate.
* **Parameter region — DECLARED IN ADVANCE.** A :class:`ParameterRegion` is a declared
  neighbourhood over named parameter axes, so ``k=20`` and ``k=21`` are ONE region rather than two
  independent trials. The declaration is STRUCTURAL, not advisory:

  1. the region is a frozen declaration carrying its own ``declared_at``;
  2. a region declared AFTER the candidate's own evaluation is REFUSED (:class:`PostHocRegion`) —
     a region fitted after seeing the result is exactly how a repeat gets smuggled through;
  3. a region bound to a candidate cannot be re-declared with different bounds
     (:class:`RegionRedeclared`), so a match cannot be dodged by widening or narrowing later.

WHAT IS CLAIMED, AND WHAT IS NOT
--------------------------------
The eliminated space grows monotonically: every failure permanently removes a region from the
search. A loop that remembers its failures **converges on what is left**, and what is left is the
only place an edge could still be hiding. **This does NOT claim that eliminating failures produces
alpha.** It claims the search stops paying twice for the same information. Convergence on what is
left is not the same thing as an edge, and no performance figure is computed anywhere here.

EVIDENCE BOUNDARY
-----------------
IMPLEMENTED: this detector, the derivation requirement, the refusals and their record, and their
tests. NOT IMPLEMENTED HERE: any strategy, any backtest, any market data, any evaluation, and any
promotion. **The gate is unchanged and this module promotes nothing.** It reads a gate verdict, it
refuses, and it records. ``None`` is NOT MEASURED, never 0 — a check value of ``None`` is not a
failing ``False``. The 14 bots stay withheld.

A DETECTOR THAT HAS NEVER REFUSED IS NOT A DETECTOR
---------------------------------------------------
The same rule this repo already applies to the render guard. The two demonstrations are pinned in
the tests and measured into ``out/wave_evolve/M2.json``: a repeat is refused, a declared derivation
is admitted, and the refusal is kept as evidence that the loop learned.

Run: pytest tests/test_repeat_detector.py -ra
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from mql5bots.loop.registry import MissingHypothesis

# --------------------------------------------------------------------------- the declared vocabulary

#: The gate's own failing condition -> the cause class it names. DERIVED from the gate's checks;
#: this mapping IS the taxonomy. ``tools/eval_runner.py:GATE_CONDITIONS`` must stay exactly this set.
CHECK_CAUSE_CLASS: Dict[str, str] = {
    "positive_net_at_measured_cost": "cost_exceeds_edge",
    "positive_information_ratio": "information_ratio_insufficient",
    "deflated_sharpe_ge_0.97": "deflated_sharpe_insufficient",
    "pbo_below_0.5": "pbo_above_threshold",
}

#: The class a failure carries when the gate could not measure a condition. ``None`` is NOT MEASURED,
#: never 0: an unmeasured condition is not a measured zero.
NOT_MEASURED_CAUSE_CLASS = "not_measured"

#: The classes the brief names that the records carry OUTSIDE the gate's own four checks, each with
#: the record field it is DERIVED from. Verified against ``out/wave_alpha/A2.json`` — these are not
#: invented, they are the fields the sibling wave measured. They are added to the vocabulary so the
#: loop can name a failure the gate's four checks alone would not name, but a class with no field
#: behind it is still not created.
RECORD_FIELD_CAUSE_CLASS: Dict[str, str] = {
    "turnover_excessive": ("out/wave_alpha/A2.json :: per_bot.<id>.required_turnover_reduction_pct"
                           "[<cost>] is not None"),
    "sample_insufficient": "out/wave_alpha/A2.json :: per_bot.<id>.missing_years is non-empty",
    "no_trade": "out/wave_alpha/A2.json :: per_bot.<id>.trades_total == 0",
}

#: Every cause class the records support. A class with no check AND no record field behind it is not
#: in this tuple.
CAUSE_CLASSES: Tuple[str, ...] = tuple(sorted(set(CHECK_CAUSE_CLASS.values())
                                              | set(RECORD_FIELD_CAUSE_CLASS)
                                              | {NOT_MEASURED_CAUSE_CLASS}))


# --------------------------------------------------------------------------- errors


class RepeatDetectorError(Exception):
    """Base class for every refusal raised by the repeat detector."""


class UnknownCauseClass(RepeatDetectorError):
    """Raised when a class is used that the gate's own checks do not support.

    The taxonomy is derived from the gate, so a class no check names is an invention: it could never
    be matched, and a detector that accepts it is a detector with a hole.
    """


class UnknownGateCheck(RepeatDetectorError):
    """Raised when a gate carries a condition the taxonomy has no class for.

    Refused rather than dropped: a condition silently skipped would be a failure the loop cannot
    name, which is precisely the repeat it would then be unable to catch.
    """


class MissingRegion(RepeatDetectorError):
    """Raised when a candidate declares no parameter region.

    A candidate with no declared region cannot be checked against the eliminated space, and a region
    chosen after the result is the defect this module exists to prevent.
    """


class InvalidRegion(RepeatDetectorError):
    """Raised when a region declaration is malformed (no axes, no bounds, no declaration time)."""


class RegionRedeclared(RepeatDetectorError):
    """Raised when a bound region is re-declared with different bounds for the same candidate.

    The first declaration binds. Without this, a region could be widened or narrowed after the fact
    to dodge a match — the declaration would be advisory instead of structural.
    """


class PostHocRegion(RepeatDetectorError):
    """Raised when a region is declared AFTER the candidate's own evaluation.

    A region defined post-hoc is exactly how a repeat gets smuggled through, so the ordering is
    checked, not assumed.
    """


class UnknownFailureCited(RepeatDetectorError):
    """Raised when a candidate cites a failure the ledger does not hold."""


class NotAFailure(RepeatDetectorError):
    """Raised when a record that did not fail the gate is offered as a failure."""


class UnattributableFailure(RepeatDetectorError):
    """Raised when the gate failed but no failing check is recorded.

    A failure with no derivable cause class cannot be recorded: recording WHY is the explicit act,
    and an invented class would be worse than no record.
    """


class RepeatRefused(RepeatDetectorError):
    """Raised by :meth:`RepeatDetector.require_admission` for a repeat.

    Same cause class AND same parameter region as a retired failure, with no declared change. The
    refusal is recorded before it is raised: the refusal is evidence the loop learned.
    """

    def __init__(self, message: str, verdict: "Verdict") -> None:
        super().__init__(message)
        self.verdict = verdict


class MissingDerivation(RepeatDetectorError):
    """Raised by :meth:`RepeatDetector.require_admission` for an unanchored declared change.

    A declared change that cites nothing is a claim, not a derivation; a change that cites an
    unrelated failure while re-occupying the retired region is the repeat with paperwork.
    """

    def __init__(self, message: str, verdict: "Verdict") -> None:
        super().__init__(message)
        self.verdict = verdict


# --------------------------------------------------------------------------- time


def _parse(ts: str) -> _dt.datetime:
    """Parse an ISO-8601 timestamp, assuming UTC when no offset is given."""
    parsed = _dt.datetime.fromisoformat(str(ts))
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=_dt.timezone.utc)
    return parsed


def _now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat()


# --------------------------------------------------------------------------- the parameter region


@dataclass(frozen=True)
class ParameterRegion:
    """A DECLARED neighbourhood over named parameter axes.

    ``centre`` is the declared point per axis and ``half_width`` its declared neighbourhood, so two
    regions describe the same ground when their neighbourhoods overlap. Two regions intersect when
    they share at least one axis AND overlap on every shared axis; an axis one side does not declare
    is simply unconstrained there, which is why a degenerate point declared inside a retired
    neighbourhood still matches. Regions with no axis in common describe different parameters and are
    not the same region.

    Frozen: there is no attribute-level edit path, so a region cannot be quietly widened after a
    failure is known. ``declared_at`` is what makes the declaration checkable against the moment of
    evaluation.
    """

    name: str
    centre: Mapping[str, float]
    half_width: Mapping[str, float]
    declared_at: str

    def __post_init__(self) -> None:
        if not self.name or not str(self.name).strip():
            raise InvalidRegion("a region needs a non-empty name")
        if not self.centre:
            raise InvalidRegion("region %r declares no axes: an empty region is not a declaration"
                                % (self.name,))
        if set(self.half_width) != set(self.centre):
            raise InvalidRegion(
                "region %r must declare a half-width on exactly the axes it declares (%s vs %s)"
                % (self.name, sorted(self.centre), sorted(self.half_width)))
        for axis, width in self.half_width.items():
            if width is None or float(width) < 0.0:
                raise InvalidRegion(
                    "region %r declares a negative/absent half-width on %r: a neighbourhood is a "
                    "non-negative declared width" % (self.name, axis))
        if not self.declared_at or not str(self.declared_at).strip():
            raise InvalidRegion(
                "region %r has no declaration time: a region without a declaration time cannot be "
                "shown to have been declared in advance" % (self.name,))
        _parse(self.declared_at)                      # malformed timestamps are refused here

    def axes(self) -> frozenset:
        return frozenset(self.centre)

    def intersects(self, other: "ParameterRegion") -> bool:
        """True when the two declared neighbourhoods share ground (the SAME region)."""
        shared = self.axes() & other.axes()
        if not shared:
            return False
        for axis in shared:
            distance = abs(float(self.centre[axis]) - float(other.centre[axis]))
            reach = float(self.half_width[axis]) + float(other.half_width[axis])
            if distance > reach:
                return False
        return True

    def digest(self) -> str:
        """A stable digest of the DECLARED bounds, so a region is identifiable and tamper-evident."""
        payload = json.dumps({
            "name": self.name,
            "centre": {k: float(v) for k, v in self.centre.items()},
            "half_width": {k: float(v) for k, v in self.half_width.items()},
            "declared_at": self.declared_at,
        }, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------- the cause class


def cause_classes_from_gate(gate_evidence: Optional[Mapping[str, Any]]) -> Tuple[str, ...]:
    """Derive the cause classes from the gate's OWN failing checks.

    A check whose value is ``False`` names its class. A check whose value is ``None`` is NOT
    MEASURED and is never read as a failing ``False`` — it names the ``not_measured`` class, as does
    a non-empty ``not_measured`` list. A check name the taxonomy does not know is REFUSED.

    Returns a deterministic (sorted, deduplicated) tuple; empty when nothing failed.
    """
    gate = gate_evidence or {}
    checks = gate.get("checks") or {}
    found: List[str] = []
    for name in sorted(checks):
        if name not in CHECK_CAUSE_CLASS:
            raise UnknownGateCheck(
                "the gate reports a condition %r the cause-class taxonomy does not know; a class "
                "must be derived from the gate's own checks, so the taxonomy is refused rather than "
                "silently dropping a failure the loop cannot name" % (name,))
        value = checks[name]
        if value is False:
            found.append(CHECK_CAUSE_CLASS[name])
        elif value is None:
            found.append(NOT_MEASURED_CAUSE_CLASS)
    if list(gate.get("not_measured") or []):
        found.append(NOT_MEASURED_CAUSE_CLASS)
    return tuple(sorted(set(found)))


def cause_classes_from_record(result: Optional[Mapping[str, Any]], *,
                              a2_record: Optional[Mapping[str, Any]] = None,
                              cost_bps: Optional[float] = None) -> Tuple[str, ...]:
    """The gate's own failing checks PLUS the record fields the brief's classes are derived from.

    ``cause_classes_from_gate`` names what the gate's four checks name. The record's own measured
    fields name the rest: a bot with missing years has an insufficient sample, a bot with zero trades
    never traded, and a bot whose required turnover reduction is not ``None`` is over-trading. Each
    is read from ``out/wave_alpha/A2.json``'s ``per_bot`` entry for THIS candidate — nothing is
    inferred and a field that is absent contributes nothing (NOT MEASURED, never a failing zero).
    """
    classes = list(cause_classes_from_gate((result or {}).get("gate_evidence")))
    bot = ((result or {}).get("candidate_id")
           or ((result or {}).get("candidate") or {}).get("id"))
    per_bot = (a2_record or {}).get("per_bot") or {}
    bot_record = per_bot.get(bot) or {}
    if bot_record:
        if list(bot_record.get("missing_years") or []):
            classes.append("sample_insufficient")
        if bot_record.get("trades_total") == 0:
            classes.append("no_trade")
        if cost_bps is not None:
            level = (bot_record.get("required_turnover_reduction_pct") or {}).get(str(cost_bps))
            if level is not None:
                classes.append("turnover_excessive")
    return tuple(sorted(set(classes)))


# --------------------------------------------------------------------------- the ledger's declared region

#: A declared bucket, ``lo-hi`` (the sibling ledger's form for a threshold decade, e.g. ``20-29``).
_BUCKET_RE = re.compile(r"^([+-]?\d+(?:\.\d+)?)\s*-\s*([+-]?\d+(?:\.\d+)?)$")
#: A declared point, e.g. ``0.0``.
_POINT_RE = re.compile(r"^[+-]?\d+(?:\.\d+)?$")


def _axis_span(value: Any) -> Optional[Tuple[float, float]]:
    """``(centre, half_width)`` for a declared bucket value, or ``None`` when it is not numeric."""
    text = str(value).strip()
    bucket = _BUCKET_RE.match(text)
    if bucket:
        lo, hi = float(bucket.group(1)), float(bucket.group(2))
        return ((lo + hi) / 2.0, abs(hi - lo) / 2.0)
    if _POINT_RE.match(text):
        point = float(text)
        return (point, 0.0)
    return None


def region_from_declared_buckets(declared_region: str, *, name: str, declared_at: str,
                                 categorical_axes: Sequence[str] = ()) -> ParameterRegion:
    """Turn a ledger's DECLARED region string into a numeric :class:`ParameterRegion`.

    ``axis=lo-hi`` becomes the declared bucket's centre and half-width -- an exact, declared
    neighbourhood, not a fitted one -- and ``axis=value`` becomes a declared point. An axis that
    cannot be given a numeric neighbourhood is NOT silently dropped: it must be named in
    ``categorical_axes``, otherwise the call is REFUSED, because a region the detector cannot check
    is a hole in the detector.
    """
    centre: Dict[str, float] = {}
    half_width: Dict[str, float] = {}
    declared_categorical = {str(a).strip() for a in (categorical_axes or ())}
    for part in str(declared_region).split(";"):
        part = part.strip()
        if not part or "=" not in part:
            continue
        axis, _, value = part.partition("=")
        axis = axis.strip()
        span = _axis_span(value)
        if span is None:
            if axis not in declared_categorical:
                raise InvalidRegion(
                    "declared region %r carries the non-numeric axis %r, which is not named in "
                    "categorical_axes: dropping it silently would leave a region the detector cannot "
                    "check" % (declared_region, axis))
            continue
        centre[axis] = span[0]
        half_width[axis] = span[1]
    if not centre:
        raise InvalidRegion(
            "declared region %r has no numeric axis at all: there is no neighbourhood to check"
            % (declared_region,))
    return ParameterRegion(name=name, centre=centre, half_width=half_width, declared_at=declared_at)


def failures_from_ledger(records: Iterable[Any], *, declared_at: str,
                         categorical_axes: Sequence[str] = (),
                         retired_at: str = "") -> Tuple[RetiredFailure, ...]:
    """Convert a failure ledger's records into :class:`RetiredFailure` entries.

    Duck-typed on purpose: the sibling unit's ledger (``failure_ledger.FailureRecord``) supplies
    ``candidate_id``, ``cause_classes``, ``region`` (a DECLARED region string), ``diagnosis`` and
    ``record``, and this function reads exactly those attributes WITHOUT importing that module. Its
    ``region`` is the same declared neighbourhood in string form, so nothing is re-derived and
    nothing is fitted here.
    """
    converted: List[RetiredFailure] = []
    for entry in records:
        candidate_id = getattr(entry, "candidate_id", None)
        if not candidate_id:
            raise RepeatDetectorError("a ledger entry names no candidate id")
        converted.append(RetiredFailure(
            candidate_id=str(candidate_id),
            cause_classes=tuple(getattr(entry, "cause_classes", ()) or ()),
            parameter_region=region_from_declared_buckets(
                str(getattr(entry, "region", "") or ""),
                name="declared:%s" % candidate_id, declared_at=declared_at,
                categorical_axes=categorical_axes),
            diagnosis=str(getattr(entry, "diagnosis", "") or ""),
            record=str(getattr(entry, "record", "") or ""),
            retired_at=retired_at))
    return tuple(converted)


# --------------------------------------------------------------------------- the retired failure


@dataclass(frozen=True)
class RetiredFailure:
    """One retired failure, kept as an ASSET: its cause, its region, its diagnosis, its record.

    ``cause_classes`` is DERIVED from the gate's failing checks — never a declared string — and must
    lie inside the gate's own vocabulary. A failure is never deleted: the ledger only grows.
    """

    candidate_id: str
    cause_classes: Tuple[str, ...]
    parameter_region: ParameterRegion
    diagnosis: str
    record: str
    retired_at: str = ""

    def __post_init__(self) -> None:
        if not self.candidate_id or not str(self.candidate_id).strip():
            raise RepeatDetectorError("a failure needs the candidate id it came from")
        if not self.cause_classes:
            raise UnattributableFailure(
                "failure %r carries no cause class: a failure whose cause cannot be derived is "
                "refused, never recorded with an invented class" % (self.candidate_id,))
        for cls in self.cause_classes:
            if cls not in CAUSE_CLASSES:
                raise UnknownCauseClass(
                    "failure %r carries cause class %r, which the gate's own checks do not support "
                    "(declared: %s)" % (self.candidate_id, cls, ", ".join(CAUSE_CLASSES)))
        if not isinstance(self.parameter_region, ParameterRegion):
            raise MissingRegion(
                "failure %r declares no parameter region: a failure without its region cannot "
                "eliminate anything from the search" % (self.candidate_id,))
        if self.diagnosis is None or not str(self.diagnosis).strip():
            raise RepeatDetectorError(
                "failure %r carries no diagnosis: recording WHY is the explicit act"
                % (self.candidate_id,))

    def matches(self, cause_class: str, region: ParameterRegion) -> bool:
        """True when a candidate with ``cause_class`` and ``region`` is a REPEAT of this failure."""
        return cause_class in self.cause_classes and region.intersects(self.parameter_region)


def failure_from_result(result: Mapping[str, Any], parameter_region: ParameterRegion, *,
                        diagnosis: Optional[str] = None,
                        retired_at: Optional[str] = None) -> RetiredFailure:
    """Build a :class:`RetiredFailure` from a loop result record (the real shape, wired not rebuilt).

    The cause classes are DERIVED from ``gate_evidence``'s own failing checks and ``not_measured``
    list. A record whose gate did not fail is refused (:class:`NotAFailure`), as is a failed record
    with no derivable cause (:class:`UnattributableFailure`).
    """
    gate = result.get("gate_evidence") or {}
    if gate.get("gate_passed") is not False:
        raise NotAFailure(
            "record %r did not fail the gate: only a failure is recorded as one"
            % (result.get("candidate_id") or (result.get("candidate") or {}).get("id"),))
    classes = cause_classes_from_gate(gate)
    if not classes:
        raise UnattributableFailure(
            "record %r failed the gate but names no failing check: the cause class must be derived "
            "from the gate's own checks" % (result.get("candidate_id"),))

    candidate_id = result.get("candidate_id") or (result.get("candidate") or {}).get("id")
    if not candidate_id:
        raise RepeatDetectorError("the record names no candidate id")
    return RetiredFailure(
        candidate_id=str(candidate_id),
        cause_classes=classes,
        parameter_region=parameter_region,
        diagnosis=diagnosis or gate.get("definition")
        or ("failed the gate on: " + ", ".join(classes)),
        record=str(gate.get("record") or ""),
        retired_at=retired_at or str(gate.get("retired_at") or ""),
    )


# --------------------------------------------------------------------------- the candidate


@dataclass(frozen=True)
class CandidateDeclaration:
    """A candidate DECLARED for the detector: its cause class, its region, its derivation.

    ``cause_class`` is declared from the gate's own vocabulary (a class the checks do not support is
    refused at construction). ``parameter_region`` is DECLARED IN ADVANCE and is the declaration the
    repeat test is run against. ``addresses`` cites the failures the candidate derives from and
    ``declared_change`` states what differs and why — together they are the derivation.
    """

    candidate_id: str
    hypothesis: str
    cause_class: str
    parameter_region: ParameterRegion
    addresses: Tuple[str, ...] = ()
    declared_change: str = ""

    def __post_init__(self) -> None:
        if not self.candidate_id or not str(self.candidate_id).strip():
            raise RepeatDetectorError("a declaration needs a non-empty candidate id")
        if self.hypothesis is None or not str(self.hypothesis).strip():
            raise MissingHypothesis(
                "candidate %r has no stated hypothesis: a candidate without a hypothesis is a "
                "parameter search wearing a name" % (self.candidate_id,))
        if self.cause_class not in CAUSE_CLASSES:
            raise UnknownCauseClass(
                "candidate %r declares cause class %r, which the gate's own checks do not support "
                "(declared: %s)" % (self.candidate_id, self.cause_class, ", ".join(CAUSE_CLASSES)))
        if self.parameter_region is None or not isinstance(self.parameter_region, ParameterRegion):
            raise MissingRegion(
                "candidate %r declares no parameter region: the region must be declared in advance, "
                "never fitted after seeing the result" % (self.candidate_id,))
        object.__setattr__(self, "addresses", tuple(str(a) for a in (self.addresses or ())))
        object.__setattr__(self, "declared_change", str(self.declared_change or ""))


# --------------------------------------------------------------------------- the verdict


@dataclass(frozen=True)
class Verdict:
    """The detector's decision on one candidate — kept whether it is an admission or a refusal.

    A refusal is EVIDENCE THE LOOP LEARNED, so it is recorded with the failures it matched and the
    reason it was refused. There is no field here through which a candidate could be promoted: this
    detector refuses and records, it does not evaluate and it does not promote.
    """

    candidate_id: str
    admitted: bool
    kind: str
    reason: str
    cause_class: str
    parameter_region: str
    region_digest: str
    matched_failures: Tuple[str, ...] = ()
    addresses: Tuple[str, ...] = ()
    declared_change: str = ""
    evaluated_at: str = ""
    region_declared_before_evaluation: Optional[bool] = None
    recorded_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "candidate_id": self.candidate_id,
            "admitted": self.admitted,
            "kind": self.kind,
            "reason": self.reason,
            "cause_class": self.cause_class,
            "parameter_region": self.parameter_region,
            "region_digest": self.region_digest,
            "matched_failures": list(self.matched_failures),
            "addresses": list(self.addresses),
            "declared_change": self.declared_change,
            "evaluated_at": self.evaluated_at,
            "region_declared_before_evaluation": self.region_declared_before_evaluation,
            "recorded_at": self.recorded_at,
        }


# --------------------------------------------------------------------------- the detector


class RepeatDetector:
    """Refuses a repeat and ADMITS a declared derivation. It never deletes and it never promotes.

    The ledger of retired failures only grows (:meth:`add_failure`), and so does the log of
    decisions (:meth:`decisions`): a refusal is recorded before it is raised, because the refusal is
    the evidence that the loop learned. The gate is untouched — this class reads a gate verdict.
    """

    def __init__(self, failures: Sequence[RetiredFailure] = ()) -> None:
        self._failures: Dict[str, RetiredFailure] = {}
        self._regions: Dict[str, ParameterRegion] = {}
        self._decisions: List[Verdict] = []
        for failure in failures:
            self.add_failure(failure)

    # --------------------------------------------------------------- the failure ledger (grows)

    def add_failure(self, failure: RetiredFailure) -> RetiredFailure:
        """Record a retired failure. A failure is an ASSET: nothing here removes one."""
        if not isinstance(failure, RetiredFailure):
            raise RepeatDetectorError("only a RetiredFailure is recorded as a failure")
        if failure.candidate_id in self._failures:
            raise RepeatDetectorError(
                "failure %r is already recorded — one id, one failure record; a failure is never "
                "overwritten" % (failure.candidate_id,))
        self._failures[failure.candidate_id] = failure
        return failure

    def failures(self) -> Tuple[RetiredFailure, ...]:
        """Every retired failure, deterministically ordered by candidate id."""
        return tuple(self._failures[k] for k in sorted(self._failures))

    def failure(self, candidate_id: str) -> RetiredFailure:
        try:
            return self._failures[candidate_id]
        except KeyError:
            raise UnknownFailureCited(
                "unknown failure %r (recorded: %s)"
                % (candidate_id, ", ".join(sorted(self._failures)) or "none"))

    # --------------------------------------------------------------- the region declaration

    def declare_region(self, candidate_id: str, region: ParameterRegion) -> ParameterRegion:
        """Bind a region to a candidate. A DIFFERENT region for the same id is REFUSED.

        The first declaration binds, so a region cannot be widened or narrowed after a failure is
        known — the declaration is structural, not advisory.
        """
        bound = self._regions.get(candidate_id)
        if bound is not None and bound.digest() != region.digest():
            raise RegionRedeclared(
                "candidate %r already has region %r bound (declared %s); re-declaring it as %r "
                "would be fitting the region after the fact, which is how a repeat is smuggled "
                "through" % (candidate_id, bound.name, bound.declared_at, region.name))
        self._regions[candidate_id] = region
        return region

    def region(self, candidate_id: str) -> Optional[ParameterRegion]:
        """The region bound to a candidate, or ``None`` — NOT DECLARED, never a default region."""
        return self._regions.get(candidate_id)

    # --------------------------------------------------------------- the decision

    def check_candidate(self, declaration: CandidateDeclaration, *,
                        evaluated_at: str) -> Verdict:
        """Decide whether a candidate is a repeat, and RECORD the decision.

        A repeat — same cause class AND a region that shares ground with a retired failure, with no
        declared change — returns a REFUSED verdict, and the refusal is kept. A declared derivation
        that cites a matched failure and states what changed is ADMITTED.

        ``evaluated_at`` is required: the declared-in-advance rule can only be certified against the
        moment of evaluation, so the ordering is a required input rather than an assumption.

        Declaration defects that make the candidate inexpressible — a region re-declared, a region
        declared after the evaluation, a cited failure that does not exist — are raised (and
        recorded), because the defect cannot be expressed through this API at all.
        """
        if not isinstance(declaration, CandidateDeclaration):
            raise RepeatDetectorError("check_candidate takes a CandidateDeclaration")

        region = declaration.parameter_region

        # 1. The first declaration binds: a differing re-declaration is refused.
        try:
            self.declare_region(declaration.candidate_id, region)
        except RegionRedeclared as exc:
            self._record(self._verdict(declaration, admitted=False, kind="declaration_refused",
                                       reason=str(exc), evaluated_at=evaluated_at))
            raise

        # 2. THE STRUCTURAL RULE: the region must have been declared BEFORE the evaluation.
        declared_before = _parse(region.declared_at) <= _parse(evaluated_at)
        if not declared_before:
            exc = PostHocRegion(
                "candidate %r declares region %r at %s, AFTER its own evaluation at %s: a region "
                "defined post-hoc is exactly how a repeat is smuggled through"
                % (declaration.candidate_id, region.name, region.declared_at, evaluated_at))
            self._record(self._verdict(declaration, admitted=False, kind="declaration_refused",
                                       reason=str(exc), evaluated_at=evaluated_at,
                                       region_declared_before_evaluation=False))
            raise exc

        # 3. A cited failure must exist: the derivation must point at a real failure.
        for cited in declaration.addresses:
            if cited not in self._failures:
                exc = UnknownFailureCited(
                    "candidate %r cites failure %r, which the ledger does not hold (recorded: %s)"
                    % (declaration.candidate_id, cited,
                       ", ".join(sorted(self._failures)) or "none"))
                self._record(self._verdict(declaration, admitted=False, kind="declaration_refused",
                                           reason=str(exc), evaluated_at=evaluated_at))
                raise exc

        # 4. The repeat test: (cause class, parameter region) against every retired failure.
        matched = tuple(f.candidate_id for f in self.failures()
                        if f.matches(declaration.cause_class, region))
        change = declaration.declared_change.strip()

        if matched and not change:
            verdict = self._verdict(
                declaration, admitted=False, kind="repeat_refused",
                reason=("REFUSED: cause class %r and parameter region %r match retired failure(s) "
                        "%s, and no declared change states what differs and why. A repeat is "
                        "(cause class, parameter region) — not the exact parameters — so this is "
                        "the same failure re-purchased under a new name."
                        % (declaration.cause_class, region.name, ", ".join(matched))),
                evaluated_at=evaluated_at, matched=matched,
                region_declared_before_evaluation=True)
            self._record(verdict)
            return verdict

        if declaration.addresses and not change:
            verdict = self._verdict(
                declaration, admitted=False, kind="missing_derivation",
                reason=("REFUSED: candidate cites failure(s) %s but states no declared change. A "
                        "candidate that addresses a failure must cite it AND state what changed, so "
                        "failures generate the next generation instead of just accumulating."
                        % (", ".join(declaration.addresses),)),
                evaluated_at=evaluated_at, matched=matched,
                region_declared_before_evaluation=True)
            self._record(verdict)
            return verdict

        if change and not declaration.addresses:
            verdict = self._verdict(
                declaration, admitted=False, kind="missing_derivation",
                reason=("REFUSED: a declared change cites no failure. A change with no citation is a "
                        "claim, not a derivation: the failure it came from must be named."),
                evaluated_at=evaluated_at, matched=matched,
                region_declared_before_evaluation=True)
            self._record(verdict)
            return verdict

        uncited = tuple(m for m in matched if m not in declaration.addresses)
        if matched and uncited:
            verdict = self._verdict(
                declaration, admitted=False, kind="missing_derivation",
                reason=("REFUSED: the declared change is not anchored to the failure(s) this "
                        "candidate shares ground with (%s). Citing an unrelated failure while "
                        "re-occupying the retired region is the repeat with paperwork."
                        % (", ".join(uncited),)),
                evaluated_at=evaluated_at, matched=matched,
                region_declared_before_evaluation=True)
            self._record(verdict)
            return verdict

        verdict = self._verdict(
            declaration, admitted=True, kind="admission",
            reason=("ADMITTED: cause class %r in region %r%s."
                    % (declaration.cause_class, region.name,
                       (" carries a declared change anchored to %s" % ", ".join(declaration.addresses))
                       if declaration.addresses else " shares no ground with any retired failure")),
            evaluated_at=evaluated_at, matched=matched,
            region_declared_before_evaluation=True)
        self._record(verdict)
        return verdict

    def require_admission(self, declaration: CandidateDeclaration, *,
                          evaluated_at: str) -> Verdict:
        """As :meth:`check_candidate`, but a refusal is RAISED. The refusal is recorded first."""
        verdict = self.check_candidate(declaration, evaluated_at=evaluated_at)
        if verdict.admitted:
            return verdict
        if verdict.kind == "repeat_refused":
            raise RepeatRefused(verdict.reason, verdict)
        raise MissingDerivation(verdict.reason, verdict)

    # --------------------------------------------------------------- the record (append-only)

    def _verdict(self, declaration: CandidateDeclaration, *, admitted: bool, kind: str, reason: str,
                 evaluated_at: str, matched: Sequence[str] = (),
                 region_declared_before_evaluation: Optional[bool] = None) -> Verdict:
        return Verdict(
            candidate_id=declaration.candidate_id,
            admitted=admitted,
            kind=kind,
            reason=reason,
            cause_class=declaration.cause_class,
            parameter_region=declaration.parameter_region.name,
            region_digest=declaration.parameter_region.digest(),
            matched_failures=tuple(matched),
            addresses=tuple(declaration.addresses),
            declared_change=declaration.declared_change,
            evaluated_at=evaluated_at,
            region_declared_before_evaluation=region_declared_before_evaluation,
            recorded_at=_now_iso(),
        )

    def _record(self, verdict: Verdict) -> Verdict:
        """Append the decision. The log only ever grows: a refusal is never dropped."""
        self._decisions.append(verdict)
        return verdict

    def decisions(self) -> Tuple[Verdict, ...]:
        """Every decision this detector has made, in order — admissions AND refusals."""
        return tuple(self._decisions)

    def refusals(self) -> Tuple[Verdict, ...]:
        """Every REFUSAL, kept as evidence that the loop learned."""
        return tuple(v for v in self._decisions if not v.admitted)

    def admissions(self) -> Tuple[Verdict, ...]:
        """Every admission, with the derivation it carried."""
        return tuple(v for v in self._decisions if v.admitted)

    def refusal_count(self) -> int:
        return len(self.refusals())

    def admission_count(self) -> int:
        return len(self.admissions())

    def decision_log_digest(self) -> str:
        """A digest of the whole decision log, so a reader can see the log only ever grows."""
        payload = json.dumps([v.to_dict() for v in self._decisions],
                             sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()
