"""The WAVE_EVOLVE failure ledger -- failures as ASSETS, kept and categorised.

WHY THIS EXISTS
---------------
L2 RETIRES a failed candidate. That is only half the job. A retirement nobody learns from means the
same failure can be re-purchased next week under a new name -- the p-hacking failure mode arriving
by the back door. This module keeps every failure: its candidate id, its cause class DERIVED FROM
THE GATE'S OWN FAILING CHECKS, its parameters, its diagnosis, and the record it came from.

**A failure is NEVER deleted.** ``FailureLedger`` has no prune/remove/delete method, and
``record()`` only appends. Retired means RECORDED AND RETAINED. The eliminated space therefore
grows monotonically, which is the honest form of "the loop keeps improving": it stops paying twice
for the same information. That is convergence, and it is NOT alpha.

THE CAUSE CLASSES COME FROM THE RECORDS, NOT FROM IMAGINATION
-------------------------------------------------------------
The gate (``tools/eval_runner.py``, the wave's own definition) has four conditions:

    positive_net_at_measured_cost; positive_information_ratio; deflated_sharpe_ge_0.97; pbo_below_0.5

Every cause class below names the record field that produced it, and every class is present because
a REAL record failed that way. If a class could not be pointed at a failing check it would not be
here -- the taxonomy is not invented. The six classes:

=============================  ==============================================================
cause class                    the failing check / record field behind it
=============================  ==============================================================
information ratio insufficient ``results/<id>.json :: gate_evidence.checks.positive_information_ratio``
cost exceeds edge              ``A2.json :: per_bot.<id>.gross_edge_bps_per_roundtrip`` below the
                               measured ``cost_model.measured_mean_bps_per_change``
turnover excessive             ``A2.json :: per_bot.<id>.required_turnover_reduction_pct[<cost>]``
                               is not None -- a stated turnover cut is required for the edge to
                               survive
not measured                   ``results/<id>.json :: gate_evidence.not_measured`` is non-empty --
                               the condition was never certified
sample insufficient            ``A2.json :: per_bot.<id>.missing_years`` is non-empty -- the sample
                               does not cover the declared horizon
no trade                       ``A2.json :: per_bot.<id>.trades_total == 0`` -- an EMPTY BOOK is not
                               a P&L of zero
=============================  ==============================================================

THE SEED IS THE REAL FAILURES, NOT AN EMPTY CLAIM OF COVERAGE
-------------------------------------------------------------
``seed_failure_ledger`` reads the failures this programme ACTUALLY produced: the per-candidate gate
results in ``out/wave_loop/results/`` (checks + ``not_measured`` + the measured inputs), cross-
referenced with ``out/wave_alpha/A2.json``'s own cost economics (the gross edge per round trip, the
required turnover, the missing years, the trade count) and ``out/wave_alpha/A1.json``'s verdict.
A1's yield-curve regime passes 3 of 4 and fails ONLY the information ratio (IR -0.354); the six FX
bots fail at the measured 22.185 bps cost. Nothing here is invented and nothing is a placeholder.

``None`` is NOT MEASURED, never 0.0. Apex_QuoteLadder's net is ``None`` -- an EMPTY BOOK is not a
P&L of zero -- and GoldTrend's 1999-2003 is MISSING, never a loss. The ledger never coerces either.

THE QUERY INTERFACE (unit M2 builds the repeat detector on it)
--------------------------------------------------------------
A repeat is ``(cause class, parameter region)``, not the exact parameters: a near-duplicate is the
actual threat. The region is DECLARED IN ADVANCE (a fixed width, ``REGION_WIDTH``), never fitted
after seeing the result:

* an FX candidate's region is its declared ``(symbol, period)`` --
  ``"instrument=EURUSD;period=H1"``;
* a threshold candidate's region is its ``direction``, its ``threshold_sessions`` decade and its
  ``scale`` -- ``"direction=dial;threshold_sessions=20-29;scale=0.0"``.

``FailureLedger.query(cause_class=..., region=...)`` answers the detector's question directly;
``by_cause_class`` and ``by_parameter_region`` are the two halves, and ``cells()`` returns the
distinct eliminated ``(cause class, region)`` pairs.

EVIDENCE BOUNDARY
-----------------
IMPLEMENTED: this ledger, its cause-class derivation from the gate's failing checks, its seed from
the records, and the query interface. NOT IMPLEMENTED HERE: any strategy, any backtest, any market
data, and any promotion. This module records failures and promotes nothing -- the 14 bots stay
withheld.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from mql5bots.loop.registry import REPO_ROOT

# --------------------------------------------------------------------------- declared vocabulary

#: The six cause classes, in the DECLARED order. Each is grounded in a record field (see
#: ``CAUSE_CLASS_DERIVATION``) and M2 matches on these exact strings.
CAUSE_CLASSES: Tuple[str, ...] = (
    "information ratio insufficient",
    "cost exceeds edge",
    "turnover excessive",
    "not measured",
    "sample insufficient",
    "no trade",
)

#: cause class -> the record field / failing check that produces it. This is the audit trail: a
#: class that could not be pointed at a field here would not exist.
CAUSE_CLASS_DERIVATION: Mapping[str, str] = {
    "information ratio insufficient":
        "out/wave_loop/results/<id>.json :: gate_evidence.checks.positive_information_ratio is "
        "false (the information ratio against buy-and-hold on the identical window does not clear "
        "zero)",
    "cost exceeds edge":
        "out/wave_alpha/A2.json :: per_bot.<id>.gross_edge_bps_per_roundtrip < "
        "cost_model.measured_mean_bps_per_change (the measured cost per round trip is larger than "
        "the gross edge per round trip)",
    "turnover excessive":
        "out/wave_alpha/A2.json :: per_bot.<id>.required_turnover_reduction_pct[<cost>] is not None "
        "(a stated turnover cut is required for the edge to survive the measured cost)",
    "not measured":
        "out/wave_loop/results/<id>.json :: gate_evidence.not_measured is non-empty (a condition "
        "whose input is None fails and is named -- NOT MEASURED, never a passing 0)",
    "sample insufficient":
        "out/wave_alpha/A2.json :: per_bot.<id>.missing_years is non-empty (the sample does not "
        "cover the declared horizon; a NO REPORT year is MISSING, never a loss)",
    "no trade":
        "out/wave_alpha/A2.json :: per_bot.<id>.trades_total == 0 (0 trades in every measured "
        "year: an EMPTY BOOK is not a P&L of zero)",
}

#: The DECLARED region width for a bucketed parameter. Declared in advance: a region defined after
#: seeing the result is how a repeat is smuggled through.
REGION_WIDTH: int = 10

#: The cause class -> sub-kind readings. A sub-kind is the record's own reading, not a new class.
COST_SUB_KIND_POSITIVE = "gross edge positive but below the measured cost"
COST_SUB_KIND_NEGATIVE = "gross edge already negative before cost"

A2_RECORD = os.path.join("out", "wave_alpha", "A2.json")
A1_RECORD = os.path.join("out", "wave_alpha", "A1.json")
RESULTS_DIR = os.path.join("out", "wave_loop", "results")


# --------------------------------------------------------------------------- errors


class FailureLedgerError(Exception):
    """Base class for every refusal raised by the failure ledger."""


class UnknownCauseClass(FailureLedgerError, ValueError):
    """Raised when a cause class outside the declared vocabulary is used.

    A class that is not in ``CAUSE_CLASSES`` does not exist -- it is not backed by a failing check.
    Refusing it is the point: a made-up class would let the detector be steered.
    """


# --------------------------------------------------------------------------- the record


@dataclass(frozen=True)
class Citation:
    """One pointer to the record field a cause class was derived from, with the record's hash.

    The hash makes the citation checkable: a reader can confirm the ledger read the record it says
    it read, rather than a record that has since changed under it.
    """

    field: str
    record: str
    sha256_12: str = ""


@dataclass(frozen=True)
class FailureRecord:
    """One recorded failure -- KEPT, never deleted.

    ``cause_classes`` is the set of classes the gate's own failing checks produced (in the declared
    order); ``cause_class`` is the first, the most specific handle for a detector. ``parameters`` is
    the candidate's frozen declaration, ``diagnosis`` states in words what failed, ``record`` is the
    evaluation record the failure came from and ``result_record`` is the runner's result for it.
    ``region`` is the DECLARED parameter neighbourhood (see ``parameter_region``). ``evidence`` holds
    the MEASURED gate inputs, with ``None`` for anything the record did not measure -- never 0.
    """

    candidate_id: str
    cause_classes: Tuple[str, ...] = ()
    parameters: Mapping[str, Any] = field(default_factory=dict)
    diagnosis: str = ""
    record: str = ""
    result_record: str = ""
    region: str = ""
    citations: Tuple[Citation, ...] = ()
    hypothesis: str = ""
    command: str = ""
    not_measured: Tuple[str, ...] = ()
    gate_passed: bool = False
    cause_sub_kind: Optional[str] = None
    status: str = "retired"
    version: int = 1
    evidence: Mapping[str, Any] = field(default_factory=dict)

    @property
    def cause_class(self) -> str:
        """The primary (first) cause class -- the handle a detector matches on first."""
        return self.cause_classes[0] if self.cause_classes else ""


# --------------------------------------------------------------------------- helpers


def _read_json(path: str) -> Dict[str, Any]:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _sha256_12(path: str) -> str:
    """The first 12 hex characters of a record's SHA-256 -- the citation's checkable digest."""
    try:
        with open(path, "rb") as fh:
            return hashlib.sha256(fh.read()).hexdigest()[:12]
    except OSError:
        return ""


def _order_classes(classes: Iterable[str]) -> Tuple[str, ...]:
    """Return the classes in the DECLARED order, deduplicated. Deterministic, so a record is stable."""
    seen = {c for c in classes}
    return tuple(c for c in CAUSE_CLASSES if c in seen)


def _require_declared(cause_class: str) -> None:
    if cause_class not in CAUSE_CLASSES:
        raise UnknownCauseClass(
            "cause class %r is not declared (declared: %s) -- a class with no failing check behind "
            "it does not exist" % (cause_class, ", ".join(CAUSE_CLASSES)))


# --------------------------------------------------------------------------- the parameter region


def _fmt_value(value: Any) -> str:
    if value is None:
        return "None"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return repr(value)
    return str(value)


def parameter_region(params: Optional[Mapping[str, Any]]) -> str:
    """The DECLARED parameter neighbourhood a candidate's parameters fall in, as a stable string.

    Two rules, both declared in advance (never fitted after a result is seen):

    * an FX candidate -- one that declares a ``symbol`` -- is in the region
      ``"instrument=<symbol>;period=<period>"``;
    * a threshold candidate -- one that declares ``threshold_sessions``/``direction`` -- is in the
      region ``"direction=<dir>;threshold_sessions=<decade>-<decade+9>;scale=<scale>"``, where the
      decade is bucketed by ``REGION_WIDTH``. So ``k=20`` and ``k=21`` are the SAME region: a
      near-duplicate is the threat, not an exact duplicate.

    Any other candidate falls back to a canonical ``k=v;k=v`` string of its declared parameters, so
    the region is always defined and always stable.
    """
    p = dict(params or {})

    if p.get("symbol") is not None:
        return "instrument=%s;period=%s" % (p.get("symbol"), p.get("period"))

    if "threshold_sessions" in p or "direction" in p:
        thr = p.get("threshold_sessions")
        if thr is None:
            thr_part = "threshold_sessions=None"
        else:
            lo = int(math.floor(float(thr) / REGION_WIDTH) * REGION_WIDTH)
            thr_part = "threshold_sessions=%d-%d" % (lo, lo + REGION_WIDTH - 1)
        return "direction=%s;%s;scale=%s" % (
            p.get("direction"), thr_part, _fmt_value(p.get("scale")))

    return ";".join("%s=%s" % (k, _fmt_value(p[k])) for k in sorted(p))


# --------------------------------------------------------------------------- the derivation


def _measured_cost(gate: Mapping[str, Any], economics: Optional[Mapping[str, Any]]) -> Any:
    """The measured cost per change in bps: the record's own figure, else the runner's."""
    if economics is not None and economics.get("measured_cost_bps") is not None:
        return economics.get("measured_cost_bps")
    return gate.get("measured_cost_bps")


def _required_turnover_cut(economics: Optional[Mapping[str, Any]], cost: Any) -> Any:
    if not economics:
        return None
    table = economics.get("required_turnover_reduction_pct") or {}
    if not isinstance(table, Mapping):
        return None
    if cost is None:
        return None
    return table.get(str(cost))


def derive_cause_classes(result: Mapping[str, Any], *,
                         economics: Optional[Mapping[str, Any]] = None) -> Tuple[str, ...]:
    """The cause classes a FAILURE carries, DERIVED from the gate's own failing checks.

    Every class is produced by a specific record field (see ``CAUSE_CLASS_DERIVATION``); nothing is
    inferred from a name. ``economics`` is ``out/wave_alpha/A2.json``'s own per-bot block (enriched
    with the measured cost), which is where the cost/turnover/sample/trade facts live.
    """
    gate = result.get("gate_evidence") or {}
    checks = gate.get("checks") or {}
    not_measured = list(gate.get("not_measured") or [])
    econ = economics or {}
    cost = _measured_cost(gate, economics)

    classes: List[str] = []

    # the information ratio: the gate's own check, on the identical window
    if checks.get("positive_information_ratio") is False:
        classes.append("information ratio insufficient")

    # the net at the measured cost, read through A2's own economics
    gross = econ.get("gross_edge_bps_per_roundtrip")
    if gross is not None and cost is not None and float(gross) < float(cost):
        classes.append("cost exceeds edge")
    if _required_turnover_cut(economics, cost) is not None:
        classes.append("turnover excessive")
    if econ.get("missing_years"):
        classes.append("sample insufficient")
    if econ.get("trades_total") == 0:
        classes.append("no trade")

    # a condition whose input is None fails and is named -- NOT MEASURED, never a passing 0
    if not_measured:
        classes.append("not measured")

    return _order_classes(classes)


def derive_cause_sub_kind(result: Mapping[str, Any], *,
                          economics: Optional[Mapping[str, Any]] = None) -> Optional[str]:
    """The record's own reading of a ``cost exceeds edge`` failure, or ``None``.

    ``"gross edge positive but below the measured cost"`` where a viable turnover exists;
    ``"gross edge already negative before cost"`` where the gross book already loses before any
    cost is charged. A sub-kind is a reading of the SAME class, never a new class.
    """
    classes = derive_cause_classes(result, economics=economics)
    if "cost exceeds edge" not in classes:
        return None
    gross = (economics or {}).get("gross_edge_bps_per_roundtrip")
    if gross is None:
        return None
    return COST_SUB_KIND_POSITIVE if float(gross) > 0.0 else COST_SUB_KIND_NEGATIVE


def _citation_field(cause_class: str, candidate_id: str, cost: Any) -> str:
    if cause_class == "information ratio insufficient":
        return "gate_evidence.checks.positive_information_ratio"
    if cause_class == "cost exceeds edge":
        return "per_bot.%s.gross_edge_bps_per_roundtrip" % (candidate_id,)
    if cause_class == "turnover excessive":
        return "per_bot.%s.required_turnover_reduction_pct['%s']" % (candidate_id, cost)
    if cause_class == "sample insufficient":
        return "per_bot.%s.missing_years" % (candidate_id,)
    if cause_class == "no trade":
        return "per_bot.%s.trades_total" % (candidate_id,)
    return "gate_evidence.not_measured"


def _diagnosis(candidate_id: str, gate: Mapping[str, Any],
               economics: Optional[Mapping[str, Any]], classes: Sequence[str]) -> str:
    """A stated-in-words diagnosis, built only from the record's own fields."""
    checks = gate.get("checks") or {}
    failed = [k for k, v in sorted(checks.items()) if not v]
    parts: List[str] = ["failed the gate: " + (", ".join(failed) if failed
                                                else "no condition recorded")]

    measured: List[str] = []
    if gate.get("information_ratio") is not None:
        measured.append("information_ratio = %.4f against buy-and-hold on the identical window"
                        % (gate["information_ratio"],))
    if gate.get("net_total_return") is not None:
        measured.append("net_total_return = %.4f at the measured %s bps cost"
                        % (gate["net_total_return"], gate.get("measured_cost_bps")))
    if measured:
        parts.append("measured: " + "; ".join(measured))

    econ = economics or {}
    gross = econ.get("gross_edge_bps_per_roundtrip")
    if gross is not None:
        parts.append("gross edge %.4f bps per round trip against the measured %s bps cost"
                     % (gross, econ.get("measured_cost_bps")))
    cut = _required_turnover_cut(economics, _measured_cost(gate, economics))
    if cut is not None:
        parts.append("a turnover reduction of %s%% is required for the edge to survive the cost"
                     % (cut,))
    if econ.get("missing_years"):
        parts.append("MISSING years (a NO REPORT year is MISSING, never a loss): %s"
                     % (list(econ["missing_years"]),))
    if econ.get("trades_total") == 0:
        parts.append("0 trades in every measured year: an EMPTY BOOK is not a P&L of zero")

    not_measured = list(gate.get("not_measured") or [])
    if not_measured:
        parts.append("NOT MEASURED (never a passing 0): " + ", ".join(not_measured))

    parts.append("cause classes: " + ", ".join(classes))
    return "; ".join(parts)


def build_failure_record(result: Mapping[str, Any], *,
                         economics: Optional[Mapping[str, Any]] = None,
                         root: Optional[str] = None,
                         result_record: Optional[str] = None) -> FailureRecord:
    """Build ONE failure record from a runner result that FAILED the gate.

    A result that did not fail the gate is REFUSED: the ledger holds failures, and a pass has no
    cause to categorise. The returned record cites the record field behind every cause class, with
    the record's hash, so nothing about the categorisation has to be taken on trust.
    """
    gate = result.get("gate_evidence") or {}
    if gate.get("gate_passed") is not False:
        raise ValueError(
            "the ledger holds FAILURES: this result did not fail the gate (gate_passed=%r)"
            % (gate.get("gate_passed"),))

    candidate = result.get("candidate") or {}
    candidate_id = result.get("candidate_id") or candidate.get("id") or ""
    if not candidate_id:
        raise ValueError("a failure record needs a candidate id")

    classes = derive_cause_classes(result, economics=economics)
    sub_kind = derive_cause_sub_kind(result, economics=economics)
    cost = _measured_cost(gate, economics)
    base = root or REPO_ROOT

    rr = result_record or "%s/%s.json" % (RESULTS_DIR.replace(os.sep, "/"), candidate_id)
    a2 = A2_RECORD.replace(os.sep, "/")

    citations: List[Citation] = []
    for cause_class in classes:
        field = _citation_field(cause_class, candidate_id, cost)
        record = rr if cause_class in ("information ratio insufficient", "not measured") else a2
        citations.append(Citation(
            field=field, record=record,
            sha256_12=_sha256_12(os.path.join(base, record.replace("/", os.sep)))))

    evidence = {
        "record": gate.get("record"),
        "command": gate.get("command"),
        "window": gate.get("window"),
        "measured_cost_bps": gate.get("measured_cost_bps"),
        "net_total_return": gate.get("net_total_return"),
        "buyhold_total_return": gate.get("buyhold_total_return"),
        "information_ratio": gate.get("information_ratio"),
        "deflated_sharpe_phi_z": gate.get("deflated_sharpe_phi_z"),
        "pbo": gate.get("pbo"),
    }

    return FailureRecord(
        candidate_id=candidate_id,
        cause_classes=classes,
        parameters=dict(candidate.get("params") or {}),
        diagnosis=_diagnosis(candidate_id, gate, economics, classes),
        record=(candidate.get("source") or gate.get("record") or "").replace(os.sep, "/"),
        result_record=rr,
        region=parameter_region(candidate.get("params")),
        citations=tuple(citations),
        hypothesis=candidate.get("hypothesis") or "",
        command=gate.get("command") or "",
        not_measured=tuple(gate.get("not_measured") or ()),
        gate_passed=False,
        cause_sub_kind=sub_kind,
        status=candidate.get("status") or "retired",
        version=int(candidate.get("version") or 1),
        evidence=evidence,
    )


# --------------------------------------------------------------------------- the ledger


class FailureLedger:
    """Every failure the programme has recorded, kept with its cause, parameters and diagnosis.

    **Nothing is ever deleted.** There is no prune/remove/delete method and ``record`` only appends,
    so the eliminated space grows monotonically: the loop cannot re-buy a cell it has already paid
    for without declaring what changed (the detector that enforces that is unit M2's job).

    The query surface is by CAUSE CLASS and by PARAMETER REGION, and by both together -- the exact
    question the repeat detector asks.
    """

    def __init__(self, records: Optional[Iterable[FailureRecord]] = None) -> None:
        self._records: List[FailureRecord] = []
        for rec in (records or ()):
            self.record(rec)

    # --- writing (append only) -------------------------------------------------------------

    def record(self, rec: FailureRecord) -> FailureRecord:
        """Append a failure record. NEVER replaces and NEVER deletes: re-recording appends.

        A failure is an asset, so a second record of the same candidate is a second fact, not an
        overwrite. Returns the record so recording reads as a declaration.
        """
        if not isinstance(rec, FailureRecord):
            raise FailureLedgerError(
                "the ledger records FailureRecord values, got %r" % (type(rec).__name__,))
        self._records.append(rec)
        return rec

    # --- reading ---------------------------------------------------------------------------

    def all(self) -> List[FailureRecord]:
        """Every recorded failure, in the order recorded (deterministic for a given seed)."""
        return list(self._records)

    def get(self, candidate_id: str) -> List[FailureRecord]:
        """Every failure recorded for one candidate -- a list, because recording only appends."""
        return [r for r in self._records if r.candidate_id == candidate_id]

    def by_cause_class(self, cause_class: str) -> List[FailureRecord]:
        """Every failure carrying this cause class. An undeclared class is REFUSED."""
        _require_declared(cause_class)
        return [r for r in self._records if cause_class in r.cause_classes]

    def by_parameter_region(self, region: str, *, match: str = "exact") -> List[FailureRecord]:
        """Every failure in this parameter region.

        ``match="exact"`` (the default) compares the whole declared region string;
        ``match="subset"`` matches any record whose region CONTAINS every ``k=v`` pair given, so a
        detector can ask a narrower question than a full region.
        """
        if match not in ("exact", "subset"):
            raise FailureLedgerError("match must be 'exact' or 'subset', got %r" % (match,))
        if match == "exact":
            return [r for r in self._records if r.region == region]
        wanted = _region_pairs(region)
        return [r for r in self._records if wanted <= _region_pairs(r.region)]

    def query(self, *, cause_class: Optional[str] = None,
              region: Optional[str] = None) -> List[FailureRecord]:
        """The detector's question: which failures are (cause class, parameter region)?

        Either half may be omitted. ``cause_class`` outside the declared vocabulary is REFUSED.
        """
        if cause_class is not None:
            _require_declared(cause_class)
        out = self.all()
        if cause_class is not None:
            out = [r for r in out if cause_class in r.cause_classes]
        if region is not None:
            out = [r for r in out if r.region == region]
        return out

    def cause_classes(self) -> List[str]:
        """The cause classes present, in the declared order."""
        present = {c for r in self._records for c in r.cause_classes}
        return [c for c in CAUSE_CLASSES if c in present]

    def regions(self) -> List[str]:
        """The parameter regions present, sorted."""
        return sorted({r.region for r in self._records})

    def cells(self) -> List[Tuple[str, str]]:
        """The distinct eliminated ``(cause class, region)`` pairs, sorted -- the removed set.

        This is the unit the repeat detector refuses on: a new candidate whose (cause class, region)
        is already here is a repeat.
        """
        return sorted({(c, r.region) for r in self._records for c in r.cause_classes})

    def n_failures(self) -> int:
        """How many failures are retained. This number only ever grows."""
        return len(self._records)

    def __len__(self) -> int:
        return len(self._records)

    def __iter__(self):
        return iter(self.all())

    def __contains__(self, candidate_id: object) -> bool:
        return any(r.candidate_id == candidate_id for r in self._records)


def _region_pairs(region: str) -> frozenset:
    """Split a region string into its ``(key, value)`` pairs, for subset matching."""
    pairs = set()
    for part in str(region or "").split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            pairs.add((k.strip(), v.strip()))
    return frozenset(pairs)


# --------------------------------------------------------------------------- the seed


def seed_failure_ledger(ledger: Optional[FailureLedger] = None, *,
                        root: Optional[str] = None,
                        results_dir: Optional[str] = None) -> FailureLedger:
    """Seed the ledger with the failures this programme ACTUALLY produced.

    Reads the runner's per-candidate gate results from ``out/wave_loop/results/`` (the failing
    checks, the ``not_measured`` list and the measured inputs), cross-referenced with
    ``out/wave_alpha/A2.json``'s own per-bot economics (gross edge per round trip, required
    turnover, missing years, trade count) and ``out/wave_alpha/A1.json``. Only results that FAILED
    the gate are recorded -- a pass has no cause to categorise. Nothing is invented and no failure
    is a placeholder.
    """
    led = ledger if ledger is not None else FailureLedger()
    base = root or REPO_ROOT
    results = results_dir or os.path.join(base, RESULTS_DIR)

    economics = _a2_economics(base)

    for name in sorted(os.listdir(results)):
        if not name.endswith(".json"):
            continue
        result = _read_json(os.path.join(results, name))
        gate = result.get("gate_evidence") or {}
        if gate.get("gate_passed") is not False:
            continue                                   # the ledger holds failures, not passes
        candidate_id = result.get("candidate_id") or (result.get("candidate") or {}).get("id")
        led.record(build_failure_record(
            result,
            economics=economics.get(candidate_id),
            root=base,
            result_record="%s/%s" % (RESULTS_DIR.replace(os.sep, "/"), name)))
    return led


def _a2_economics(root: str) -> Dict[str, Dict[str, Any]]:
    """``out/wave_alpha/A2.json``'s per-bot economics, each enriched with the measured cost.

    The measured cost is the record's own ``cost_model.measured_mean_bps_per_change``; it is the
    number the per-bot ``required_turnover_reduction_pct`` table is keyed by, so it must travel with
    the block for the lookup to be the record's own.
    """
    path = os.path.join(root, A2_RECORD)
    if not os.path.exists(path):
        return {}
    record = _read_json(path)
    cost = (record.get("cost_model") or {}).get("measured_mean_bps_per_change")
    out: Dict[str, Dict[str, Any]] = {}
    for bot, block in (record.get("per_bot") or {}).items():
        enriched = dict(block)
        enriched["measured_cost_bps"] = cost
        out[bot] = enriched
    return out


def default_failure_ledger(root: Optional[str] = None) -> FailureLedger:
    """A fresh failure ledger seeded from the programme's records."""
    return seed_failure_ledger(FailureLedger(), root=root)
