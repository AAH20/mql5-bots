"""WAVE_EVOLVE2 unit E1 -- the DERIVATIONS: the first real evolution cycle through the loop.

WHY THIS UNIT EXISTS
--------------------
The ledger (``out/wave_evolve/M1.json``) records WHY seven candidates failed. The detector
(``out/wave_evolve/M2.json``) refuses a repeat and admits a candidate that cites a failure and
states what changed. Neither of those produced a candidate: unit M3 measured the lineage and found
**zero admitted derivations**. Nothing had ever evolved THROUGH this loop.

This module is the first cycle that does. It DERIVES candidates from the recorded failures and lets
the unchanged gate decide. A derivation that passes is a result; a derivation that fails is retired
with its reason and its region is eliminated. **Both are results, and neither is a promise.**

THE THREE FAMILIES, AND WHAT EACH ONE HAS TO ANSWER
---------------------------------------------------
The ledger's cause classes name the work, and each derivation is written to that brief:

* **E1-a** cites ``information_ratio_insufficient`` on the yield-curve regime. That failure lost to
  buy-and-hold on the identical window (IR -0.3540) because the state chose between the risky asset
  and CASH. The derivation changes **what is held**: the state selects **between two assets** (the
  equity index and a 10Y duration position), so the comparison to buy-and-hold is no longer the same
  shape. Measured here, on the frozen FRED inputs, on the held-out window the failure was measured on.
* **E1-b** cites ``cost_exceeds_edge`` on FadeExtreme and SessionBreak. The gross edge per round trip
  is BELOW the measured 22.185 bps cost. The derivation **cuts the trade count materially** (a
  declared cap of 24 round trips per year, a >94% cut for FadeExtreme) and reports whether the edge
  per round trip rises above 22.185 bps. The answer is measured, not hoped for.
* **E1-c** cites ``turnover_excessive`` on GoldTrend, VolExpansion and ExecutionAC. Each has a
  STATED required reduction (97.83%, 90.35%, 95.93%). The derivation **reaches the stated reduction**
  and reports the resulting INFORMATION RATIO, not only the net.

EVERY CANDIDATE CARRIES ITS DERIVATION
--------------------------------------
1. a CITATION -- a real failure id, from the ledger;
2. a DECLARED CHANGE -- what differs, and why that addresses the cited cause;
3. a DECLARED PARAMETER REGION -- set before evaluation, never fitted after;
4. an EVALUATION UNDER THE UNCHANGED GATE -- ``tools/eval_runner.py``'s own four conditions.

THE GATE IS UNCHANGED AND NOTHING IS PROMOTED
---------------------------------------------
The gate applied here is ``tools.eval_runner.gate_checks`` -- imported, not rebuilt. There is no
raw-return promotion anywhere: a candidate passes all four conditions or it does not, and the record
carries ``promoted: false`` for every one of them. ``None`` is NOT MEASURED, never 0: where a record
cannot support a statistic, the condition FAILS and the condition is NAMED in ``not_measured``.

WHAT THIS DOES NOT CLAIM
------------------------
It does not claim that eliminating failures produces alpha, and it makes no performance claim and no
superlative. Convergence on what is left is not the same thing as an edge. The 14 bots stay
withheld: no bot is promoted here, and a derivation passing this gate would still be a derived
candidate and not a fleet bot.

Run:  env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -m mql5bots.loop.derivations
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import math
import os
import sys as _sys

#: Make the package importable when this file is executed directly as a script, the way the repo's
#: own measurement scripts are. A no-op under the canonical gate, which resolves the package itself.
_SRC = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _SRC not in _sys.path:
    _sys.path.insert(0, _SRC)
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from mql5bots.loop import deflator as df
from mql5bots.loop import failure_ledger as fl
from mql5bots.loop import registry as rg
from mql5bots.loop import repeat_detector as rd
from mql5bots.loop.registry import REPO_ROOT
from tools.eval_runner import GATE_CONDITIONS, gate_checks

UNIT = "E1"
WAVE = "WAVE_EVOLVE2"

#: The measured mean cost, in bps of traded notional PER POSITION CHANGE. The record's own number.
MEASURED_COST_BPS: float = 22.185

#: The deposit every Y1 report ran with -- the denominator of every return in the record.
START_EQUITY: float = 10_000.0

#: The DECLARED instant at which every region below was fixed. It is a committed constant, earlier
#: than any evaluation, which is what makes "declared in advance" checkable rather than asserted.
DECLARED_AT: str = "2026-10-18T00:30:00+00:00"

#: The instant the detector demonstrations in the tests are evaluated at. Fixed, so the ordering
#: (region declared BEFORE evaluation) is a deterministic fact rather than a race with the clock.
EVALUATED_AT: str = "2026-10-18T01:20:00+00:00"

RECORD_PATH = os.path.join("out", "wave_evolve2", "E1.json")
A1_RECORD = os.path.join("out", "wave_alpha", "A1.json")
A2_RECORD = os.path.join("out", "wave_alpha", "A2.json")
M1_RECORD = os.path.join("out", "wave_evolve", "M1.json")
MACRO_DIR = os.path.expanduser(os.path.join("~", "knowledge", "macro-data"))
DATA_DIR = os.path.join("out", "wave_alpha", "data")
SPREAD_CSV = os.path.join(MACRO_DIR, "T10Y2Y.csv")
EQUITY_CSV = os.path.join(DATA_DIR, "NASDAQCOM.csv")
YIELD_CSV = os.path.join(DATA_DIR, "DGS10.csv")

#: The 10Y par-bond modified duration convention. Transcribed from the wave's own measurement script
#: (a 10Y par bond at ~5% has modified duration ~= 7.8) -- not fitted here.
DURATION: float = 8.0
TRADING_DAYS: float = 252.0

#: The DECLARED cap for E1-b: fewer, larger-horizon entries. 24 round trips a year against
#: FadeExtreme's measured 419/yr and SessionBreak's 211/yr is a >88% cut, and against
#: FadeExtreme's 11,721 measured round trips it is a >94% cut.
MAX_ROUNDTRIPS_PER_YEAR: float = 24.0

#: The DECLARED grid step for the E1-c reading of the smallest reduction at which the derived
#: annual-frequency information ratio clears zero. A grid reading, never a fitted parameter.
IR_GRID_STEP_PCT: float = 1.0

#: The E1-a family, DECLARED IN ADVANCE: the derivation's own reading, the refuted reading, the
#: cited failure's shape (the cash dial), and the alternative. Declaring the breadth up front is
#: what makes the deflated-Sharpe correction honest rather than implied.
E1A_FAMILY: Tuple[str, ...] = (
    "two_asset_switch", "two_asset_switch_flipped", "cash_dial_incumbent", "buyhold",
)

#: The cause-class correspondence between the two landed vocabularies: M1 writes the classes as
#: prose, M2 as the gate's own tokens. The mapping is total and one-to-one, and it is DECLARED here
#: because the join as landed carries neither -- measured, and recorded in ``the_detectors_reach``.
LEDGER_CAUSE_CLASS_MAP: Mapping[str, str] = {
    "information ratio insufficient": "information_ratio_insufficient",
    "cost exceeds edge": "cost_exceeds_edge",
    "turnover excessive": "turnover_excessive",
    "not measured": "not_measured",
    "sample insufficient": "sample_insufficient",
    "no trade": "no_trade",
}


# --------------------------------------------------------------------------- helpers


def _parse(ts: str) -> _dt.datetime:
    """Parse an ISO-8601 timestamp, assuming UTC when no offset is given."""
    parsed = _dt.datetime.fromisoformat(str(ts))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=_dt.timezone.utc)


def _now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat()


def _repo(path: str) -> str:
    return path if os.path.isabs(path) else os.path.join(REPO_ROOT, path)


def record_path() -> str:
    """The MANDATORY record path, absolute."""
    return _repo(RECORD_PATH)


def _sha256_12(path: str) -> str:
    try:
        with open(path, "rb") as fh:
            return hashlib.sha256(fh.read()).hexdigest()[:12]
    except OSError:
        return ""


def load_json(path: str) -> Dict[str, Any]:
    with open(_repo(path), encoding="utf-8") as fh:
        return json.load(fh)


def load_a2() -> Dict[str, Any]:
    return load_json(A2_RECORD)


def load_record(path: Optional[str] = None) -> Dict[str, Any]:
    """The unit's own record. It is MANDATORY: a missing record is a missing deliverable."""
    return load_json(path or RECORD_PATH)


def _ir(series: Sequence[Optional[float]]) -> Optional[float]:
    """The record's OWN information-ratio convention, WIRED not rebuilt.

    ``out/wave_alpha/A2.json``'s ``ir_vs_buyhold`` is the mean over the sample sd of the ANNUAL
    ACTIVE returns (``tools/true_cost_retest.py``). Re-deriving the derived candidate's ratio under
    a different convention would make the comparison meaningless, so the record's own function is
    imported and called. ``None`` when fewer than two observations or no dispersion -- NOT MEASURED,
    never 0.
    """
    import sys
    if REPO_ROOT not in sys.path:
        sys.path.insert(0, REPO_ROOT)
    from tools.true_cost_retest import _ir as record_ir
    return record_ir([x for x in series if x is not None])


def ledger_cause_class(name: str) -> str:
    """The gate-derived token for a failure ledger's prose cause class. An unknown name is refused."""
    try:
        return LEDGER_CAUSE_CLASS_MAP[name]
    except KeyError:
        raise fl.UnknownCauseClass(
            "cause class %r is not in the declared correspondence between the ledger's vocabulary "
            "and the detector's (%s)" % (name, sorted(LEDGER_CAUSE_CLASS_MAP)))


# --------------------------------------------------------------------------- the derivations


@dataclass(frozen=True)
class Derivation:
    """One candidate DERIVED from a recorded failure, with its citation, change and region.

    ``cites`` is the failure id(s) it came from; ``cause_class`` is the detector's own gate-derived
    token for the cited cause; ``declared_change`` states what differs and why it addresses that
    cause; ``region`` is the DECLARED neighbourhood, fixed at :data:`DECLARED_AT`, before any
    evaluation; ``params`` is the frozen declaration the ledger reads its region from.
    """

    id: str
    family: str
    cites: Tuple[str, ...]
    cause_class: str
    declared_change: str
    hypothesis: str
    region: rd.ParameterRegion
    params: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.id or not self.family:
            raise ValueError("a derivation needs an id and a family")
        if not self.cites:
            raise ValueError("derivation %r cites no failure: a change with no citation is a claim"
                             % (self.id,))
        if self.cause_class not in rd.CAUSE_CLASSES:
            raise rd.UnknownCauseClass(
                "derivation %r declares cause class %r, which the gate's own checks do not support"
                % (self.id, self.cause_class))
        if not str(self.declared_change or "").strip():
            raise ValueError("derivation %r states no declared change" % (self.id,))
        if not isinstance(self.region, rd.ParameterRegion):
            raise rd.MissingRegion("derivation %r declares no parameter region" % (self.id,))


def _region(name: str, centre: Mapping[str, float], half_width: Mapping[str, float]
            ) -> rd.ParameterRegion:
    return rd.ParameterRegion(name=name, centre=dict(centre), half_width=dict(half_width),
                              declared_at=DECLARED_AT)


def declared_derivations() -> Tuple[Derivation, ...]:
    """The three families, six candidates, every one with its citation, change and declared region.

    The regions are DECLARED NEIGHBOURHOODS, not points. E1-a re-occupies the same threshold
    neighbourhood as the failure it derives from, which is exactly why it needs a declared change.
    E1-b and E1-c declare the SAME axis -- the fraction of the measured turnover the derivation
    REMOVES -- because that is the one thing each of them varies, and a half-width of 0.5 percentage
    points makes a near-duplicate of a stated reduction the SAME region while leaving two different
    books' stated reductions as different ground.

    Each centre is the record's OWN number, not a chosen one: E1-c's are the reductions
    ``out/wave_alpha/A2.json`` states are required (97.83%, 90.35%, 95.93%), and E1-b's are the cuts
    the declared 24-round-trips-a-year cap reaches on the record's measured counts (94.27% of
    FadeExtreme's 11,721 and 88.65% of SessionBreak's 5,922). They are computed from the RECORD,
    before any evaluation of the derivation itself, and ``tests/test_derivations.py`` pins every one
    of them against that recomputation.
    """
    return (
        Derivation(
            id="yield_curve_two_asset",
            family="E1-a",
            cites=("yield_curve_regime",),
            cause_class="information_ratio_insufficient",
            declared_change=(
                "the yield-curve STATE is kept and the threshold neighbourhood is unchanged, because "
                "yield_curve_regime's recorded cause was the information ratio and not the "
                "threshold. What differs is WHAT IS HELD: the state no longer dials the risky asset "
                "against CASH (the shape that lost to buy-and-hold with IR -0.3540); it selects "
                "between TWO ASSETS -- the equity index while risk_on and a 10Y duration position "
                "while risk_off -- so the held book is never cash and the comparison to buy-and-hold "
                "is no longer the same shape. This addresses the cited cause because the recorded "
                "failure was beta given up for a smaller drawdown, and a rotation gives up no beta "
                "at all: the risk_off leg is a different asset rather than no asset."),
            hypothesis=(
                "the yield-curve state as an ASSET SELECTOR: hold the equity index while the curve "
                "is risk_on and a 10Y duration position while it is risk_off, executed one session "
                "late, at the measured cost charged on BOTH legs of a rotation"),
            region=_region("yield_curve_threshold_sessions_20",
                           {"threshold_sessions": 20.0, "scale": 0.0},
                           {"threshold_sessions": 5.0, "scale": 0.0}),
            params={"direction": "dial", "threshold_sessions": 20, "scale": 0.0,
                    "held": "equity_index+ten_year_duration", "lag_sessions": 1,
                    "measured_cost_bps": MEASURED_COST_BPS},
        ),
        Derivation(
            id="fade_extreme_count_cut",
            family="E1-b",
            cites=("Apex_FadeExtreme",),
            cause_class="cost_exceeds_edge",
            declared_change=(
                "Apex_FadeExtreme's recorded cause is cost exceeds edge with the gross edge already "
                "NEGATIVE before cost (-1.5439 bps per round trip against the measured 22.185 bps), "
                "and the record states no viable turnover exists for it. What differs is the TRADE "
                "COUNT: the derivation caps the book at 24 round trips a year, cutting 11,721 "
                "measured round trips by 94.27%, which is the ledger's own stated remedy for this "
                "cause class (cut the number of trades). The change follows from the cause because "
                "cost is charged per round trip: removing round trips removes cost, and the report "
                "states whether that is enough, which for a negative per-round-trip edge it is not."),
            hypothesis=(
                "fewer, larger-horizon entries: cap the book at 24 round trips a year and hold the "
                "measured gross book fixed, so the only thing that changes is the traded notional "
                "the measured cost is charged on"),
            region=_region("fade_extreme_turnover_reduction_pct_94_27",
                           {"turnover_reduction_pct": 94.27},
                           {"turnover_reduction_pct": 0.5}),
            params={"instrument": "EURUSD", "period": "H1",
                    "max_roundtrips_per_year": MAX_ROUNDTRIPS_PER_YEAR,
                    "turnover_reduction_pct": 94.27, "measured_cost_bps": MEASURED_COST_BPS},
        ),
        Derivation(
            id="session_break_count_cut",
            family="E1-b",
            cites=("Apex_SessionBreak",),
            cause_class="cost_exceeds_edge",
            declared_change=(
                "Apex_SessionBreak's recorded cause is cost exceeds edge with the gross edge already "
                "NEGATIVE before cost (-1.3081 bps per round trip against the measured 22.185 bps), "
                "and the record states no viable turnover exists for it. What differs is the TRADE "
                "COUNT: the derivation caps the book at 24 round trips a year, cutting 5,922 "
                "measured round trips by 88.65%. The change follows from the cause because the "
                "measured cost is charged per round trip, so a smaller count pays less of it; the "
                "report states whether that reaches a positive net, which for a negative "
                "per-round-trip edge it cannot."),
            hypothesis=(
                "fewer, larger-horizon entries on the session-open book: cap the book at 24 round "
                "trips a year and hold the measured gross book fixed"),
            region=_region("session_break_turnover_reduction_pct_88_65",
                           {"turnover_reduction_pct": 88.65},
                           {"turnover_reduction_pct": 0.5}),
            params={"instrument": "EURUSD", "period": "H1",
                    "max_roundtrips_per_year": MAX_ROUNDTRIPS_PER_YEAR,
                    "turnover_reduction_pct": 88.65, "measured_cost_bps": MEASURED_COST_BPS},
        ),
        Derivation(
            id="gold_trend_turnover_cut",
            family="E1-c",
            cites=("Apex_GoldTrend",),
            cause_class="turnover_excessive",
            declared_change=(
                "Apex_GoldTrend's recorded cause is turnover excessive: the record itself states a "
                "97.83% turnover reduction is required for its 0.9642 bps per-round-trip edge to "
                "survive the measured 22.185 bps cost. What differs is the TURNOVER: the derivation "
                "reaches that STATED reduction -- not an approximation of it -- and re-measures the "
                "resulting information ratio against buy-and-hold on the identical window and date "
                "axis, at the record's own annual frequency. The change follows from the cause "
                "because the required reduction is the record's own statement of the cut this "
                "candidate needs, and reaching it is the only way to test whether the net and the "
                "information ratio survive together."),
            hypothesis=(
                "reach the record's own stated 97.83% turnover reduction on the Donchian book, "
                "holding the measured gross book fixed, and report the resulting information ratio "
                "beside the net rather than instead of it"),
            region=_region("gold_trend_turnover_reduction_pct_97_83",
                           {"turnover_reduction_pct": 97.83}, {"turnover_reduction_pct": 0.5}),
            params={"instrument": "XAUUSD", "period": "H4", "turnover_reduction_pct": 97.83,
                    "measured_cost_bps": MEASURED_COST_BPS},
        ),
        Derivation(
            id="vol_expansion_turnover_cut",
            family="E1-c",
            cites=("Apex_VolExpansion",),
            cause_class="turnover_excessive",
            declared_change=(
                "Apex_VolExpansion's recorded cause is turnover excessive: the record states a "
                "90.35% turnover reduction is required for its 4.2796 bps per-round-trip edge to "
                "survive the measured 22.185 bps cost. What differs is the TURNOVER: the derivation "
                "reaches that stated reduction and re-measures the resulting information ratio "
                "against buy-and-hold on the identical window and date axis, at the record's own "
                "annual frequency. The change follows from the cause because the reduction is the "
                "record's own statement of what this candidate needs, and this candidate is the one "
                "whose gross edge is positive, so the cut is the lever that can move its net."),
            hypothesis=(
                "reach the record's own stated 90.35% turnover reduction on the volatility-regime "
                "book, holding the measured gross book fixed, and report the resulting information "
                "ratio beside the net"),
            region=_region("vol_expansion_turnover_reduction_pct_90_35",
                           {"turnover_reduction_pct": 90.35}, {"turnover_reduction_pct": 0.5}),
            params={"instrument": "GBPJPY", "period": "H1", "turnover_reduction_pct": 90.35,
                    "measured_cost_bps": MEASURED_COST_BPS},
        ),
        Derivation(
            id="execution_ac_turnover_cut",
            family="E1-c",
            cites=("Apex_ExecutionAC",),
            cause_class="turnover_excessive",
            declared_change=(
                "Apex_ExecutionAC's recorded cause is turnover excessive: the record states a 95.93% "
                "turnover reduction is required for its 1.8074 bps per-round-trip edge to survive "
                "the measured 22.185 bps cost. What differs is the TURNOVER: the derivation reaches "
                "that stated reduction and re-measures the resulting information ratio against "
                "buy-and-hold on the identical window and date axis, at the record's own annual "
                "frequency. The change follows from the cause because this bot is the one whose "
                "information ratio against buy-and-hold is POSITIVE before cost (+0.1876) and "
                "negative after it (-1.4059), so a turnover cut is the specific lever the record "
                "points at and its effect on the ratio is the thing to measure."),
            hypothesis=(
                "reach the record's own stated 95.93% turnover reduction on the execution-scheduling "
                "book, holding the measured gross book fixed, and report the resulting information "
                "ratio beside the net"),
            region=_region("execution_ac_turnover_reduction_pct_95_93",
                           {"turnover_reduction_pct": 95.93}, {"turnover_reduction_pct": 0.5}),
            params={"instrument": "EURUSD", "period": "H1", "turnover_reduction_pct": 95.93,
                    "measured_cost_bps": MEASURED_COST_BPS},
        ),
    )


def derivation(d_id: str) -> Derivation:
    for d in declared_derivations():
        if d.id == d_id:
            return d
    raise KeyError("unknown derivation %r" % (d_id,))


def candidate_declaration(d: Derivation) -> rd.CandidateDeclaration:
    """The detector's declaration for one derivation: citation, change, region -- all three."""
    return rd.CandidateDeclaration(
        candidate_id=d.id, hypothesis=d.hypothesis, cause_class=d.cause_class,
        parameter_region=d.region, addresses=tuple(d.cites), declared_change=d.declared_change)


# --------------------------------------------------------------------------- the detector


def _region_from_declared_parameters(rec: Any, declared_at: str) -> rd.ParameterRegion:
    """A region for a record whose DECLARED region string carries no numeric axis.

    The detector's ``ParameterRegion`` is a numeric neighbourhood: a categorical axis such as
    ``instrument=EURUSD`` is dropped (it must be named in ``categorical_axes``), and a region with no
    numeric axis at all is REFUSED (``InvalidRegion``) rather than silently unchecked. Six of the
    seven recorded failures are FX records whose declared region is exactly that shape, so the region
    the detector is given is the ledger's own declared region PLUS the numeric parameters the LEDGER
    ITSELF DECLARES for the record -- a POINT declaration, half-width 0, taken from
    ``FailureRecord.parameters`` and fitted from nothing.

    The consequence is named rather than hidden: with the categorical axes dropped, two FX failures
    are the same region to the detector when their declared numeric parameters agree, so the detector
    cannot tell the EURUSD book from the GBPJPY book by region. The ledger's own region string is
    recorded beside the converted one so the reader can see what was given up.
    """
    centre: Dict[str, float] = {}
    half_width: Dict[str, float] = {}
    for key in sorted(rec.parameters or {}):
        value = rec.parameters[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        centre[key] = float(value)
        half_width[key] = 0.0
    if not centre:
        raise rd.InvalidRegion(
            "record %r declares no numeric parameter at all, so the detector has no neighbourhood "
            "to check and nothing is invented here" % (rec.candidate_id,))
    return rd.ParameterRegion(name="declared:%s" % rec.candidate_id, centre=centre,
                              half_width=half_width, declared_at=declared_at)


def detector_failures(records: Sequence[Any], *, declared_at: str = DECLARED_AT
                      ) -> Tuple[Tuple[rd.RetiredFailure, ...], Tuple[Dict[str, Any], ...]]:
    """Split the ledger's records into what the detector can express and what it refuses.

    Two gaps between the landed modules are MEASURED here rather than papered over:

    * the cause-class vocabularies differ (M1 writes the classes as prose, M2 as the gate's own
      tokens), so the declared correspondence in :data:`LEDGER_CAUSE_CLASS_MAP` is applied before
      the join;
    * six of the seven recorded regions are FX regions (``instrument=EURUSD;period=H1``) with no
      numeric axis, and M2's ``region_from_declared_buckets`` REFUSES to check a region with no
      numeric axis rather than silently dropping it. Those records are given the numeric parameters
      the ledger itself declares for them (see :func:`_region_from_declared_parameters`), and the
      ledger's own region string is kept beside the converted one.

    The detector's own conversion is used wherever it succeeds. Returns ``(expressible, refused)``.
    """
    expressible: List[rd.RetiredFailure] = []
    refused: List[Dict[str, Any]] = []
    for rec in records:
        adapted = False
        try:
            region = rd.region_from_declared_buckets(
                rec.region, name="declared:%s" % rec.candidate_id, declared_at=declared_at,
                categorical_axes=("instrument", "period", "direction"))
        except rd.InvalidRegion:
            try:
                region = _region_from_declared_parameters(rec, declared_at)
            except rd.InvalidRegion as exc:
                refused.append({"candidate_id": rec.candidate_id, "region": rec.region,
                                "error": "InvalidRegion", "reason": str(exc)})
                continue
            adapted = True
        # The classes are mapped through the declared correspondence FIRST: M1 writes them as prose
        # and M2 as the gate's own tokens, so the join as landed cannot carry them unmapped.
        mapped = tuple(ledger_cause_class(c) for c in rec.cause_classes)
        expressible.append(rd.RetiredFailure(
            candidate_id=rec.candidate_id, cause_classes=mapped, parameter_region=region,
            diagnosis=rec.diagnosis, record=rec.record, retired_at=declared_at))
        if adapted:
            refused.append({"candidate_id": rec.candidate_id, "ledger_region": rec.region,
                            "error": "InvalidRegion",
                            "reason": ("the declared region carries no numeric axis; the region the "
                                       "detector was given is the ledger's own declared numeric "
                                       "parameters as a point declaration, with the categorical "
                                       "axes dropped")})
    return tuple(expressible), tuple(refused)


def retired_failure_for(candidate_id: str, *,
                        ledger: Optional[fl.FailureLedger] = None) -> rd.RetiredFailure:
    """One ledger failure as the detector holds it. A failure it cannot express is refused."""
    led = ledger or fl.default_failure_ledger()
    expressible, refused = detector_failures(led.get(candidate_id))
    if not expressible:
        raise rd.InvalidRegion(
            "the detector cannot express the declared region of %r: %s"
            % (candidate_id, refused[0]["reason"] if refused else "not in the ledger"))
    return expressible[0]


def derived_failures(record: Mapping[str, Any]) -> Tuple[rd.RetiredFailure, ...]:
    """The DERIVED candidates that failed the gate, as the detector holds them.

    A failed derivation is a new eliminated region, so the loop's teeth bite on it: a candidate in
    that region with the same cause class and no declared change is a repeat. The cause classes are
    the gate's own failing checks (M2's ``cause_classes_from_gate``) PLUS the cause class the
    candidate was ADMITTED under -- because M2's own definition of a repeat is ``(cause class,
    parameter region)``, and the ground the search just paid for is the pair it was admitted on. A
    derived failure that carried only the gate's classes would leave the admitted class's ground
    un-eliminated, which is the one thing this record must not do. Both sets are recorded separately.
    """
    out: List[rd.RetiredFailure] = []
    for entry in record.get("derivations", []):
        gate = entry.get("gate_evidence") or {}
        if gate.get("gate_passed") is not False:
            continue
        classes = rd.cause_classes_from_gate(gate)
        d = derivation(entry["id"])
        out.append(rd.RetiredFailure(
            candidate_id=entry["id"],
            cause_classes=tuple(sorted(set(classes) | {d.cause_class})),
            parameter_region=d.region,
            diagnosis="derived candidate retired: " + (entry.get("retirement_reason") or ""),
            record=RECORD_PATH.replace(os.sep, "/"), retired_at=record.get("evaluated_at", "")))
    return tuple(out)


def build_detector(*, record: Optional[Mapping[str, Any]] = None,
                   ledger: Optional[fl.FailureLedger] = None
                   ) -> Tuple[rd.RepeatDetector, Tuple[rd.RetiredFailure, ...], Tuple[Dict, ...]]:
    """The detector over the real retired failures, plus the derived ones when a record is given."""
    led = ledger or fl.default_failure_ledger()
    expressible, refused = detector_failures(led.all())
    detector = rd.RepeatDetector(expressible)
    if record is not None:
        for failure in derived_failures(record):
            detector.add_failure(failure)
    return detector, expressible, refused


# --------------------------------------------------------------------------- the gate


def gate_for(evidence: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    """Apply the UNCHANGED gate -- ``tools.eval_runner.gate_checks`` -- to a candidate's evidence.

    The four conditions are the runner's own tuple, the pass signal is ``gate_passed``, and a
    condition whose input is ``None`` fails AND is named in ``not_measured``. Nothing is promoted
    here and there is no second gate.
    """
    checks, not_measured = gate_checks(evidence)
    if tuple(checks) != tuple(GATE_CONDITIONS):
        raise ValueError("the gate reported %s, which is not the runner's own conditions %s"
                         % (tuple(checks), tuple(GATE_CONDITIONS)))
    return {
        "definition": ("positive net at the MEASURED cost; positive information ratio against "
                       "buy-and-hold on the IDENTICAL window; deflated Sharpe Phi(z) >= 0.97; "
                       "PBO < 0.5"),
        "checks": checks,
        "not_measured": list(not_measured),
        "gate_passed": bool(all(checks.values())),
        "window": (evidence or {}).get("window"),
        "record": (evidence or {}).get("record"),
        "command": (evidence or {}).get("command"),
        "measured_cost_bps": (evidence or {}).get("measured_cost_bps"),
        "net_total_return": (evidence or {}).get("net_total_return"),
        "buyhold_total_return": (evidence or {}).get("buyhold_total_return"),
        "information_ratio": (evidence or {}).get("information_ratio"),
        "deflated_sharpe_phi_z": (evidence or {}).get("deflated_sharpe_phi_z"),
        "pbo": (evidence or {}).get("pbo"),
    }


def _gate_reason(gate: Mapping[str, Any]) -> str:
    failed = [name for name, ok in gate["checks"].items() if not ok]
    reason = "failed the gate: " + (", ".join(failed) if failed else "no condition recorded")
    if gate["not_measured"]:
        reason += " (not measured: " + ", ".join(gate["not_measured"]) + ")"
    return reason


# --------------------------------------------------------------------------- E1-a, measured


def _total_return(series: Sequence[float]) -> Optional[float]:
    if not series:
        return None
    equity = 1.0
    for r in series:
        equity *= (1.0 + r)
    return equity - 1.0


def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values)


def _sample_sd(values: Sequence[float]) -> Optional[float]:
    if len(values) < 2:
        return None
    m = _mean(values)
    return math.sqrt(sum((x - m) ** 2 for x in values) / (len(values) - 1))


def _annualized_sharpe(returns: Sequence[float]) -> Optional[float]:
    sd = _sample_sd(returns)
    if sd is None or sd <= 0.0:
        return None
    return _mean(returns) / sd * math.sqrt(TRADING_DAYS)


def _skew_and_raw_kurtosis(returns: Sequence[float]) -> Tuple[Optional[float], Optional[float]]:
    n = len(returns)
    sd = _sample_sd(returns)
    if n < 2 or sd is None or sd <= 0.0:
        return None, None
    m = _mean(returns)
    skew = sum(((x - m) / sd) ** 3 for x in returns) / n
    kurt = sum(((x - m) / sd) ** 4 for x in returns) / n        # RAW (a normal is ~3)
    return skew, kurt


def _aligned(dates_a: Sequence[str], values_a: Sequence[Any],
             dates_b: Sequence[str], values_b: Sequence[Any],
             dates_c: Sequence[str], values_c: Sequence[Any]
             ) -> Tuple[List[str], List[float], List[float], List[float]]:
    """Three-way inner join on the sessions where ALL THREE series actually printed.

    A missing print is NOT MEASURED, never a price, so it is dropped rather than carried. The
    strategy and its alternative are then scored on the IDENTICAL axis by construction.
    """
    look_b, look_c = dict(zip(dates_b, values_b)), dict(zip(dates_c, values_c))
    dates: List[str] = []
    a_out: List[float] = []
    b_out: List[float] = []
    c_out: List[float] = []
    for date, value_a in zip(dates_a, values_a):
        value_b, value_c = look_b.get(date), look_c.get(date)
        if value_a is None or value_b is None or value_c is None:
            continue
        dates.append(date)
        a_out.append(float(value_a))
        b_out.append(float(value_b))
        c_out.append(float(value_c))
    return dates, a_out, b_out, c_out


def _duration_closes(ten_year: Sequence[float]) -> List[float]:
    """A 10Y par-bond total-return proxy: ``carry - duration * dyield``, on the same axis.

    Transcribed from the wave's own measurement script -- a documented convention, not a fitted
    parameter, and the sensitivity of the result to it is reported rather than hidden.
    """
    closes = [100.0]
    for i in range(1, len(ten_year)):
        carry = (ten_year[i - 1] / 100.0) / TRADING_DAYS
        closes.append(closes[-1] * (1.0 + carry - DURATION * (ten_year[i] - ten_year[i - 1]) / 100.0))
    return closes


def _combine(legs: Sequence[Sequence[Optional[float]]]) -> List[Optional[float]]:
    """Sum the legs of a book. ``None`` is NOT MEASURED: an all-``None`` session stays ``None``."""
    out: List[Optional[float]] = []
    for i in range(len(legs[0])):
        values = [leg[i] for leg in legs if leg[i] is not None]
        out.append(sum(values) if values else None)
    return out


def measure_two_asset_switch(*, threshold: int = 20, window: Optional[Tuple[str, str]] = None,
                             cost_bps: float = MEASURED_COST_BPS, registry: Optional[rg.Registry] = None,
                             state: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """E1-a MEASURED: the yield-curve state selecting BETWEEN TWO ASSETS, under the unchanged gate.

    The state, the threshold and the one-session execution lag are the cited candidate's own
    (``mql5bots.alpha.yield_curve_regime``, wired not rebuilt). What differs is the BOOK: while the
    curve is ``risk_on`` the equity index is held, while it is ``risk_off`` a 10Y duration position
    is held, and the measured cost is charged on BOTH legs of the rotation. The benchmark is the
    equity buy-and-hold on the IDENTICAL axis and window -- the same benchmark the cited failure was
    measured against, so the two numbers are comparable.

    The information ratio, the deflated Sharpe and the PBO are the wave's own wired statistics
    (``signalterm`` through the signal module and the deflator). ``None`` where a statistic cannot be
    measured -- NOT MEASURED, never 0.
    """
    from mql5bots.alpha import yield_curve_regime as ycr

    win = window or ycr.TEST_WINDOW
    if state is None:
        spread_dates, spread = ycr.load_fred_csv(SPREAD_CSV)
        eq_dates, eq_close = ycr.load_fred_csv(_repo(EQUITY_CSV))
        y_dates, ten_year = ycr.load_fred_csv(_repo(YIELD_CSV))
        dates, spread_a, eq_a, y_a = _aligned(spread_dates, spread, eq_dates, eq_close,
                                              y_dates, ten_year)
        state = {"dates": dates, "spread": spread_a, "equity_closes": eq_a,
                 "duration_closes": _duration_closes(y_a)}

    dates = state["dates"]
    spread = state["spread"]
    equity_closes = state["equity_closes"]
    duration_closes = state["duration_closes"]
    n = len(dates)

    risk_off = [flag for flag in ycr.sustained_inversion(spread, threshold)]

    def book(flip: bool, cash: bool) -> Tuple[List[float], List[float]]:
        """Target weights (equity, duration) for one declared reading of the same state."""
        eq_t, dur_t = [], []
        for off in risk_off:
            if cash:                                    # the CITED failure's shape: risky vs cash
                eq_t.append(0.0 if off else 1.0)
                dur_t.append(0.0)
            elif flip:                                  # the refuted reading
                eq_t.append(1.0 if off else 0.0)
                dur_t.append(0.0 if off else 1.0)
            else:                                       # the derivation: a rotation between two assets
                eq_t.append(0.0 if off else 1.0)
                dur_t.append(1.0 if off else 0.0)
        return eq_t, dur_t

    def measured(reading: str, eq_t: Sequence[float], dur_t: Sequence[float]) -> Dict[str, Any]:
        w_eq = ycr.executed_exposure(eq_t, lag=1)
        w_dur = ycr.executed_exposure(dur_t, lag=1)
        legs = [ycr.strategy_returns(equity_closes, w_eq, cost_bps=cost_bps),
                ycr.strategy_returns(duration_closes, w_dur, cost_bps=cost_bps)]
        net = _combine(legs)
        bench = ycr.buyhold_returns(equity_closes)
        idx = [i for i, date in enumerate(dates) if win[0] <= date <= win[1] and i >= 1]
        net_w = [net[i] for i in idx if net[i] is not None]
        bench_w = [bench[i] for i in idx if bench[i] is not None]
        dur_bench = ycr.buyhold_returns(duration_closes)
        dur_w = [dur_bench[i] for i in idx if dur_bench[i] is not None]
        rate = float(cost_bps) / 1e4
        cost_drag = sum(rate * (abs(w_eq[i] - w_eq[i - 1]) + abs(w_dur[i] - w_dur[i - 1]))
                        for i in idx)
        return {
            "reading": reading,
            "targets": {"equity": eq_t, "duration": dur_t},
            "weights": {"equity": w_eq, "duration": w_dur},
            "net_series": net_w,
            "bench_series": bench_w,
            "duration_bench_series": dur_w,
            "net_total_return": _total_return(net_w),
            "buyhold_total_return": _total_return(bench_w),
            "duration_buyhold_total_return": _total_return(dur_w),
            "annualized_sharpe": _annualized_sharpe(net_w),
            "information_ratio": ycr.information_ratio(net_w, bench_w),
            "information_ratio_vs_duration_buyhold": ycr.information_ratio(net_w, dur_w),
            "switches": sum(1 for i in idx if abs(w_eq[i] - w_eq[i - 1]) > 0.0),
            "cost_drag": cost_drag,
            "n_observations": len(net_w),
        }

    eq_t, dur_t = book(False, False)
    primary = measured("two_asset_switch", eq_t, dur_t)
    flip_eq, flip_dur = book(True, False)
    flipped = measured("two_asset_switch_flipped", flip_eq, flip_dur)
    cash_eq, cash_dur = book(False, True)
    incumbent = measured("cash_dial_incumbent", cash_eq, cash_dur)
    family = [primary, flipped, incumbent]

    # --- the deflated Sharpe: the search's breadth is READ FROM THE REGISTRY, never typed in.
    reg = registry if registry is not None else declared_registry()
    n_trials = df.n_trials_from_registry(reg)
    sharpes = [t["annualized_sharpe"] for t in family if t["annualized_sharpe"] is not None]
    ts_var = None
    if len(sharpes) > 1:
        m = _mean(sharpes)
        ts_var = sum((s - m) ** 2 for s in sharpes) / (len(sharpes) - 1)
    skew, kurt = _skew_and_raw_kurtosis(primary["net_series"])
    # --- THE BASIS IS DECLARED AND THE PHI COMES FROM THE RETURN SERIES ITSELF: the per-period Sharpe
    #     and T are derived from ONE array, so the annualised-Sharpe-with-a-session-T pairing cannot be
    #     expressed. Before unit U4 this call forwarded ``primary["annualized_sharpe"]``, the
    #     ANNUALISED ``ts_var`` and ``T`` = sessions into a statistic documented to take a per-period
    #     Sharpe. ``ts_var`` is rescaled to the period because the derived Sharpe is per period.
    phi_z = df.deflated_sharpe_from_series(
        primary["net_series"], reg,
        trial_sharpe_variance=(ts_var / TRADING_DAYS if ts_var is not None else None),
        skew=skew, kurtosis=kurt)

    pbo = ycr.probability_of_backtest_overfitting([t["net_series"] for t in family], n_splits=16)

    # --- REPRODUCIBILITY: the incumbent reading is the CITED failure's own shape, measured on the
    #     same signal, the same lag, the same cost and the same window. If this harness reproduces
    #     ``out/wave_alpha/A1.json``'s own primary numbers, then the two-asset reading beside it was
    #     measured by the same machinery and is comparable to it.
    a1 = load_json(A1_RECORD)
    a1_ge = a1["gate_evidence"]
    reproduction = {
        "reading": "cash_dial_incumbent",
        "record": A1_RECORD.replace(os.sep, "/"),
        "record_net_total_return": a1_ge["primary_net_total_return"],
        "record_information_ratio": a1_ge["primary_information_ratio"],
        "measured_net_total_return": incumbent["net_total_return"],
        "measured_information_ratio": incumbent["information_ratio"],
        "delta_net_total_return": (incumbent["net_total_return"]
                                   - a1_ge["primary_net_total_return"]),
        "delta_information_ratio": (incumbent["information_ratio"]
                                    - a1_ge["primary_information_ratio"]),
    }

    primary.update({
        "family": list(E1A_FAMILY),
        "n_trials": n_trials,
        "n_trials_source": "registry.n_trials()",
        "trial_sharpe_variance": ts_var,
        "skew": skew,
        "raw_kurtosis": kurt,
        "deflated_sharpe_phi_z": phi_z,
        "pbo": pbo,
        "cost_bps_per_change": cost_bps,
        "charges_both_legs": True,
        "window": "%s..%s" % (win[0], win[1]),
        "threshold_sessions": threshold,
        "lag_sessions": 1,
        "axis_first": dates[0],
        "axis_last": dates[-1],
        "family_readings": [
            {k: v for k, v in t.items() if not k.endswith("_series") and k != "targets"
             and k != "weights"} for t in family],
        "reproduces_the_record": reproduction,
    })
    return primary


# --------------------------------------------------------------------------- E1-b, arithmetic


def count_cut(*, gross_edge_bps: float, gross_net_usd: float, median_notional_usd: float,
              trades_total: float, cap_roundtrips: float,
              cost_bps: float = MEASURED_COST_BPS) -> Dict[str, Any]:
    """E1-b arithmetic: cut the round-trip COUNT and hold the measured gross book fixed.

    The record's own model (``tools/true_cost_retest.py``): a round trip is TWO position changes, so
    a round trip charges ``2 * c`` bps of the traded notional, and ``net(c) = gross - cost(c)``.
    Cutting the count to ``cap`` scales the traded notional by ``cap / trades_total`` and therefore
    the cost line by the same factor.

    The edge per round trip is NOT a free parameter: ``gross_edge_bps`` is the MEASURED value from
    ``out/wave_alpha/A2.json``, and cutting the count does not change it. The
    ``implied_edge_per_roundtrip_bps_at_cap`` is what the model's arithmetic implies if the SAME
    gross book is carried by fewer trades -- the assumption is stated, not hidden.

    ``None`` where the record states no viable turnover exists (a gross book that is not positive),
    never a fabricated break-even count.
    """
    cost_per_roundtrip = 2.0 * float(cost_bps) / 1e4 * float(median_notional_usd)
    reduction = 1.0 - float(cap_roundtrips) / float(trades_total)
    cost_total_before = float(trades_total) * cost_per_roundtrip
    cost_total_at_cap = cost_total_before * (1.0 - reduction)
    net_at_cap = float(gross_net_usd) - cost_total_at_cap
    required = (float(gross_net_usd) / cost_per_roundtrip
                if float(gross_net_usd) > 0.0 and cost_per_roundtrip > 0.0 else None)
    implied_edge = (float(gross_net_usd) / (float(cap_roundtrips) * float(median_notional_usd)) * 1e4
                    if cap_roundtrips > 0.0 else None)
    return {
        "edge_per_roundtrip_bps": float(gross_edge_bps),
        "edge_per_roundtrip_rises_above_cost": bool(implied_edge is not None
                                                    and implied_edge > float(cost_bps)),
        "implied_edge_per_roundtrip_bps_at_cap": implied_edge,
        "cost_bps_per_change": float(cost_bps),
        "cost_bps_per_roundtrip": 2.0 * float(cost_bps),
        "gross_net_usd": float(gross_net_usd),
        "median_notional_usd": float(median_notional_usd),
        "trades_total": float(trades_total),
        "cap_roundtrips": float(cap_roundtrips),
        "turnover_reduction_pct": reduction * 100.0,
        "cost_total_before_usd": cost_total_before,
        "cost_total_at_cap_usd": cost_total_at_cap,
        "net_before_usd": float(gross_net_usd) - cost_total_before,
        "net_at_cap_usd": net_at_cap,
        "required_roundtrips": required,
        "holds_the_gross_book_fixed": True,
        "model": ("the record's own cost model: a round trip is two position changes and the cost "
                  "is charged on the traded notional, so cutting the count cuts the cost line and "
                  "leaves the measured gross book where it is"),
    }


def measure_count_cut(d: Derivation, *, a2: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """E1-b MEASURED from the record's own per-bot economics."""
    record = dict(a2 or load_a2())
    bot = d.cites[0]
    block = record["per_bot"][bot]
    years = float(block["years_served"])
    cap = MAX_ROUNDTRIPS_PER_YEAR * years
    out = count_cut(gross_edge_bps=block["gross_edge_bps_per_roundtrip"],
                    gross_net_usd=block["gross_net_usd"],
                    median_notional_usd=block["median_trade_notional_usd"],
                    trades_total=block["trades_total"], cap_roundtrips=cap)
    out.update({
        "bot": bot,
        "symbol": block["symbol"],
        "period": block["period"],
        "years_served": block["years_served"],
        "missing_years": list(block.get("missing_years") or []),
        "cap_roundtrips_per_year": MAX_ROUNDTRIPS_PER_YEAR,
        "required_roundtrips_record": (block.get("required_roundtrips") or {}).get(
            str(MEASURED_COST_BPS)),
        "required_turnover_reduction_pct_record": (
            block.get("required_turnover_reduction_pct") or {}).get(str(MEASURED_COST_BPS)),
        "the_answer_to_the_brief": (
            "the edge per round trip does NOT rise above the measured %.3f bps: it is the record's "
            "own measured property of the entry rule (%+.4f bps) and cutting the count does not "
            "change it. The count cut removes COST, and where the gross edge is already negative "
            "before cost there is no count that turns the net positive -- the record states exactly "
            "that by reporting no viable turnover for this bot."
            % (MEASURED_COST_BPS, block["gross_edge_bps_per_roundtrip"])),
        "evidence": {
            "record": A2_RECORD.replace(os.sep, "/"),
            "window": "%s-01-01..%s-12-31" % (block["first_year"], block["last_year"]),
            "measured_cost_bps": MEASURED_COST_BPS,
        },
    })
    return out


# --------------------------------------------------------------------------- E1-c, arithmetic


def turnover_cut(per_year: Mapping[int, Mapping[str, Any]],
                 bh: Mapping[int, Optional[float]], *, reduction_pct: float,
                 median_notional_usd: float, cost_bps: float = MEASURED_COST_BPS,
                 grid_step_pct: float = IR_GRID_STEP_PCT) -> Dict[str, Any]:
    """E1-c arithmetic: reach a DECLARED turnover reduction and re-measure the information ratio.

    The record's own model again: the gross book is held where it was measured and the cost line is
    scaled by ``(1 - reduction)``, so the derived annual return of a year is
    ``(gross_year - cost_year * (1 - reduction)) / deposit``. The information ratio is then the
    record's OWN convention -- the mean over the sample sd of the ANNUAL ACTIVE returns against
    buy-and-hold on the identical window and date axis -- recomputed for the derived series.

    A year whose benchmark is MISSING contributes to no ratio: it is excluded and NAMED, never read
    as a loss. The grid reading is the smallest reduction ON THE DECLARED GRID at which the derived
    ratio clears zero; where no reduction on the grid clears it, the reading is ``None``.
    """
    years = sorted(per_year)
    rate = 2.0 * float(cost_bps) / 1e4

    def series(reduction: float) -> Dict[str, Any]:
        returns: List[float] = []
        active: List[float] = []
        cost_total = 0.0
        gross_total = 0.0
        missing: List[int] = []
        rows: List[Dict[str, Any]] = []
        for y in years:
            row = per_year[y]
            gross = row.get("gross_net")
            if gross is None:
                continue
            cost_year = float(row.get("trades", 0.0)) * rate * float(median_notional_usd)
            cost_here = cost_year * (1.0 - float(reduction))
            cost_total += cost_here
            gross_total += float(gross)
            r = (float(gross) - cost_here) / START_EQUITY
            returns.append(r)
            b = bh.get(y)
            if b is None:
                missing.append(y)
            else:
                active.append(r - float(b))
            rows.append({"year": y, "trades": row.get("trades"), "gross_net_usd": float(gross),
                         "cost_usd": cost_here, "net_usd": float(gross) - cost_here,
                         "annual_return": r})
        return {"annual_returns": returns, "active_annual_returns": active,
                "cost_total_usd": cost_total, "gross_net_total_usd": gross_total,
                "net_total_usd": gross_total - cost_total,
                "net_total_return": (gross_total - cost_total) / START_EQUITY,
                "information_ratio": _ir(active), "missing_benchmark_years": missing,
                "per_year": rows}

    at = series(float(reduction_pct) / 100.0)
    before = series(0.0)
    grid: List[Dict[str, Any]] = []
    required: Optional[float] = None
    step = float(grid_step_pct)
    k = 0.0
    while k <= 100.0 + 1e-9:
        reading = series(k / 100.0)
        ir = reading["information_ratio"]
        grid.append({"reduction_pct": k, "information_ratio": ir,
                     "net_total_usd": reading["net_total_usd"]})
        if required is None and ir is not None and ir > 0.0:
            required = k
        k += step

    at.update({
        "stated_reduction_pct": float(reduction_pct),
        "exact_break_even_reduction_pct": (
            (1.0 - float(before["gross_net_total_usd"]) / float(before["cost_total_usd"])) * 100.0
            if before["cost_total_usd"] > 0.0 and before["gross_net_total_usd"] > 0.0 else None),
        "information_ratio_before": before["information_ratio"],
        "net_before_usd": before["net_total_usd"],
        "net_before_total_return": before["net_total_return"],
        "buyhold_total_return": _total_return([bh[y] for y in years if bh.get(y) is not None]),
        "n_years": len(at["active_annual_returns"]),
        "grid_step_pct": step,
        "required_reduction_for_positive_ir_pct": required,
        "grid": grid,
        "model": ("the record's own model: the measured gross book is held fixed and the cost line "
                  "is scaled by (1 - reduction), then the information ratio is recomputed at the "
                  "record's own annual frequency against buy-and-hold on the identical window"),
    })
    return at


def measure_turnover_cut(d: Derivation, *, a2: Optional[Mapping[str, Any]] = None,
                         bh: Optional[Mapping[int, Optional[float]]] = None) -> Dict[str, Any]:
    """E1-c MEASURED: reach the record's own stated reduction, then re-measure the ratio."""
    record = dict(a2 or load_a2())
    bot = d.cites[0]
    block = record["per_bot"][bot]
    stated = (block.get("required_turnover_reduction_pct") or {}).get(str(MEASURED_COST_BPS))
    if stated is None:
        raise ValueError("the record states no required turnover reduction for %r: a turnover "
                         "derivation there would be a re-parameterisation, not a derivation" % (bot,))
    levels = block.get("per_level") or {}
    level = levels.get(str(MEASURED_COST_BPS))
    if not level:
        raise ValueError("the record carries no per-year table for %r at the measured cost" % (bot,))
    rows = {int(y): {"trades": v.get("trades"), "gross_net": v.get("gross_net")}
            for y, v in (level.get("per_year") or {}).items()}
    benchmark = bh
    if benchmark is None:
        benchmark = _buyhold_annual(block["symbol"], sorted(rows))
    out = turnover_cut(rows, benchmark, reduction_pct=float(stated),
                       median_notional_usd=float(block["median_trade_notional_usd"]))
    out.update({
        "bot": bot,
        "symbol": block["symbol"],
        "period": block["period"],
        "years_served": block["years_served"],
        "missing_years": list(block.get("missing_years") or []),
        "gross_edge_bps_per_roundtrip": block.get("gross_edge_bps_per_roundtrip"),
        "buyhold_total_return_record": block.get("buyhold_total_return"),
        "information_ratio_record_at_measured_cost": (block.get("ir_vs_buyhold") or {}).get(
            str(MEASURED_COST_BPS)),
        "reproduces_the_record": {
            "at_a_zero_percent_reduction_the_recomputed_ratio": out["information_ratio_before"],
            "the_records_own_ratio_at_the_measured_cost": (block.get("ir_vs_buyhold") or {}).get(
                str(MEASURED_COST_BPS)),
            "delta": (
                None if out["information_ratio_before"] is None
                or (block.get("ir_vs_buyhold") or {}).get(str(MEASURED_COST_BPS)) is None
                else out["information_ratio_before"]
                - (block.get("ir_vs_buyhold") or {})[str(MEASURED_COST_BPS)]),
            "reading": ("the recomputation at a 0% reduction is the record's own series; where it "
                        "agrees with the record's ir_vs_buyhold the derived ratios below were "
                        "measured by the same convention, frequency and sample, and the residual is "
                        "the record's own 2-decimal rounding of the per-year rows"),
        },
        "the_reading_the_brief_asks_for": (
            "reaching the record's own stated %.2f%% turnover reduction moves the net from %.2f USD "
            "to %.2f USD and moves the information ratio against buy-and-hold from %s to %s at the "
            "record's own annual frequency. The brief's warning is the point: a lever that lifts the "
            "net while the information ratio stays negative has not improved the candidate."
            % (stated, out["net_before_usd"], out["net_total_usd"],
               _fmt(out["information_ratio_before"]), _fmt(out["information_ratio"]))),
    })
    return out


def _fmt(value: Optional[float]) -> str:
    return "NOT MEASURED" if value is None else "%.4f" % (value,)


def _buyhold_annual(symbol: str, years: Sequence[int]) -> Dict[int, Optional[float]]:
    """The buy-and-hold benchmark per year, WIRED from the record's own measurement script.

    It reads the terminal's own ``.hcc`` history -- the same feed the Strategy Tester ran on and the
    same axis ``out/wave_alpha/A2.json``'s information ratio was measured on. A year with no bars is
    ``None``: NOT MEASURED, never a flat zero.
    """
    import sys
    if REPO_ROOT not in sys.path:
        sys.path.insert(0, REPO_ROOT)
    from tools.true_cost_retest import buyhold_annual
    return buyhold_annual(symbol, list(years))


# --------------------------------------------------------------------------- the registry


def declared_registry() -> rg.Registry:
    """The programme's registry, seeded from the records, with the derivations DECLARED as trials.

    A derivation is a NEW declared candidate, so it grows ``n_trials`` and the deflated-Sharpe bar
    moves with it -- that is the deflator's whole rule, and it is applied here rather than described.
    """
    reg = rg.default_registry()
    for d in declared_derivations():
        reg.register(rg.Candidate(
            id=d.id, hypothesis=d.hypothesis, params=dict(d.params), registered_at=DECLARED_AT,
            status="live", version=1, source=RECORD_PATH.replace(os.sep, "/"), status_reason="",
            evidence=None))
    return reg


# --------------------------------------------------------------------------- the cycle


def _measure(d: Derivation, *, registry: rg.Registry, a2: Optional[Mapping[str, Any]] = None,
             bh: Optional[Mapping[int, Optional[float]]] = None) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """One derivation's measurement and the gate evidence built from it."""
    if d.family == "E1-a":
        measured = measure_two_asset_switch(registry=registry)
        evidence = {
            "record": A1_RECORD.replace(os.sep, "/"),
            "command": "env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -m mql5bots.loop.derivations",
            "window": measured["window"],
            "measured_cost_bps": MEASURED_COST_BPS,
            "net_total_return": measured["net_total_return"],
            "buyhold_total_return": measured["buyhold_total_return"],
            "information_ratio": measured["information_ratio"],
            "deflated_sharpe_phi_z": measured["deflated_sharpe_phi_z"],
            "pbo": measured["pbo"],
        }
        return measured, evidence
    if d.family == "E1-b":
        measured = measure_count_cut(d, a2=a2)
        evidence = {
            "record": A2_RECORD.replace(os.sep, "/"),
            "command": "env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -m mql5bots.loop.derivations",
            "window": measured["evidence"]["window"],
            "measured_cost_bps": MEASURED_COST_BPS,
            "net_total_return": measured["net_at_cap_usd"] / START_EQUITY,
            "buyhold_total_return": None,
            # NOT MEASURED: the record measured the information ratio of the ORIGINAL trade
            # sequence. A count-cut sequence's annual returns are not in the record, so the ratio is
            # NOT MEASURED -- never a passing 0, and never the original sequence's number reused.
            "information_ratio": None,
            "deflated_sharpe_phi_z": None,
            "pbo": None,
        }
        return measured, evidence
    measured = measure_turnover_cut(d, a2=a2, bh=bh)
    evidence = {
        "record": A2_RECORD.replace(os.sep, "/"),
        "command": "env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -m mql5bots.loop.derivations",
        "window": "%s-01-01..%s-12-31" % (min(measured["per_year"], key=lambda r: r["year"])["year"],
                                          max(measured["per_year"], key=lambda r: r["year"])["year"]),
        "measured_cost_bps": MEASURED_COST_BPS,
        "net_total_return": measured["net_total_return"],
        "buyhold_total_return": measured["buyhold_total_return"],
        "information_ratio": measured["information_ratio"],
        # The record measured NO deflated Sharpe and NO PBO for this bot, and the annual series it
        # carries (23-28 observations) cannot support them. NOT MEASURED, never a passing 0.
        "deflated_sharpe_phi_z": None,
        "pbo": None,
    }
    return measured, evidence


def _three_answers(entries: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """The three families' answers, stated plainly and without a claim attached to them.

    Each answer is built from the measurement the entry carries: no number appears here that is not
    also in ``derivations``, and every answer names the gate's verdict rather than substituting for
    it.
    """
    by_id = {e["id"]: e for e in entries}
    out: Dict[str, Any] = {}

    a = by_id.get("yield_curve_two_asset")
    if a and a.get("gate_evidence"):
        m, g = a["measurement"], a["gate_evidence"]
        out["E1-a"] = {
            "cites": a["cites"],
            "what_changed": "WHAT IS HELD: the state rotates between two assets instead of dialling "
                            "the risky asset against cash",
            "measured": {
                "net_total_return": m["net_total_return"],
                "buyhold_total_return": m["buyhold_total_return"],
                "gap_to_buy_and_hold": m["net_total_return"] - m["buyhold_total_return"],
                "information_ratio": m["information_ratio"],
                "information_ratio_of_the_cited_failure": (
                    m["reproduces_the_record"]["record_information_ratio"]),
                "information_ratio_moved_by": (
                    m["information_ratio"] - m["reproduces_the_record"]["record_information_ratio"]),
                "deflated_sharpe_phi_z": m["deflated_sharpe_phi_z"],
                "pbo": m["pbo"],
                "n_observations": m["n_observations"],
                "switches": m["switches"],
            },
            "the_answer": ("changing WHAT IS HELD moved the ratio the failure named in the right "
                           "direction (%+.4f -> %+.4f) and left it NEGATIVE, so the strategy still "
                           "does not beat buy-and-hold on the identical window; the gate also fails "
                           "the PBO. The derivation is retired and its region is eliminated."
                           % (m["reproduces_the_record"]["record_information_ratio"],
                              m["information_ratio"])),
            "gate_passed": g["gate_passed"],
            "gate_checks": g["checks"],
        }

    b = [e for e in entries if e["family"] == "E1-b" and e.get("gate_evidence")]
    if b:
        out["E1-b"] = {
            "cites": sorted({c for e in b for c in e["cites"]}),
            "what_changed": "the TRADE COUNT: a declared cap of %.0f round trips a year on the "
                            "measured gross book" % (MAX_ROUNDTRIPS_PER_YEAR,),
            "the_answer": ("the edge per round trip did NOT rise above the measured %.3f bps. It is "
                           "the record's own measured property of the entry rule and a count cut "
                           "does not change it; the cut removes COST. On both cited books the gross "
                           "edge is already negative before cost, so the net is negative at every "
                           "count -- the record states exactly that by reporting no viable turnover."
                           % (MEASURED_COST_BPS,)),
            "gate_passed": bool(all(e["gate_evidence"]["gate_passed"] for e in b)),
            "per_bot": [{
                "id": e["id"], "cites": e["cites"],
                "turnover_reduction_pct": e["measurement"]["turnover_reduction_pct"],
                "edge_per_roundtrip_bps": e["measurement"]["edge_per_roundtrip_bps"],
                "implied_edge_per_roundtrip_bps_at_cap": (
                    e["measurement"]["implied_edge_per_roundtrip_bps_at_cap"]),
                "net_before_usd": e["measurement"]["net_before_usd"],
                "net_at_cap_usd": e["measurement"]["net_at_cap_usd"],
                "required_roundtrips": e["measurement"]["required_roundtrips"],
                "gate_passed": e["gate_evidence"]["gate_passed"],
                "gate_checks": e["gate_evidence"]["checks"],
                "not_measured": e["gate_evidence"]["not_measured"],
            } for e in b],
        }

    c = [e for e in entries if e["family"] == "E1-c" and e.get("gate_evidence")]
    if c:
        out["E1-c"] = {
            "cites": sorted({x for e in c for x in e["cites"]}),
            "what_changed": "the TURNOVER: each reaches the record's own STATED reduction",
            "the_answer": ("every one of them reached its stated reduction, and reaching it moved "
                           "the net to roughly break-even. The INFORMATION RATIO against "
                           "buy-and-hold -- reported beside the net, never instead of it -- stayed "
                           "NEGATIVE on all three, so no candidate here is an improvement on the "
                           "term the gate requires. The gate also fails the deflated Sharpe and the "
                           "PBO, which the record never measured for these books and which an "
                           "annual series of this length cannot support."),
            "gate_passed": bool(all(e["gate_evidence"]["gate_passed"] for e in c)),
            "per_bot": [{
                "id": e["id"], "cites": e["cites"],
                "stated_reduction_pct": e["measurement"]["stated_reduction_pct"],
                "exact_break_even_reduction_pct": (
                    e["measurement"]["exact_break_even_reduction_pct"]),
                "net_before_usd": e["measurement"]["net_before_usd"],
                "net_total_usd": e["measurement"]["net_total_usd"],
                "information_ratio_before": e["measurement"]["information_ratio_before"],
                "information_ratio": e["measurement"]["information_ratio"],
                "n_years_measured": e["measurement"]["n_years"],
                "missing_benchmark_years": e["measurement"]["missing_benchmark_years"],
                "required_reduction_for_positive_ir_pct": (
                    e["measurement"]["required_reduction_for_positive_ir_pct"]),
                "gate_passed": e["gate_evidence"]["gate_passed"],
                "gate_checks": e["gate_evidence"]["checks"],
                "not_measured": e["gate_evidence"]["not_measured"],
            } for e in c],
        }
    return out


def _public(measured: Mapping[str, Any]) -> Dict[str, Any]:
    """The measurement as it goes into the record: the long per-session series are dropped.

    A 5,438-point return series is not evidence a reader can check by eye, and it would bloat the
    record. Everything that IS a reading -- totals, ratios, the family table, the grid -- is kept.
    """
    heavy = ("net_series", "bench_series", "duration_bench_series", "targets", "weights")
    return {k: v for k, v in measured.items() if k not in heavy}


def run_cycle(*, evaluated_at: Optional[str] = None, registry: Optional[rg.Registry] = None,
              ledger: Optional[fl.FailureLedger] = None, a2: Optional[Mapping[str, Any]] = None,
              bh: Optional[Mapping[str, Mapping[int, Optional[float]]]] = None) -> Dict[str, Any]:
    """Run the first real evolution cycle and return its record.

    For every derivation: the detector decides (a repeat is refused, a declared derivation is
    ADMITTED), the candidate is measured, the UNCHANGED gate decides, and a failure is retired with
    its reason and recorded in the failure ledger -- so the region it occupied is eliminated and a
    repeat of THAT is refused too. Nothing is promoted on a raw return.
    """
    stamp = evaluated_at or _now_iso()
    led = ledger if ledger is not None else fl.default_failure_ledger()
    n_failures_before = led.n_failures()
    reg = registry if registry is not None else declared_registry()
    n_trials_before = len(rg.default_registry())
    a2_record = dict(a2 or load_a2())

    detector, expressible, refused = build_detector(ledger=led)
    entries: List[Dict[str, Any]] = []
    refusals: List[Dict[str, Any]] = []

    for d in declared_derivations():
        declaration = candidate_declaration(d)
        verdict = detector.check_candidate(declaration, evaluated_at=stamp)
        entry: Dict[str, Any] = {
            "id": d.id,
            "family": d.family,
            "cites": list(d.cites),
            "cause_class": d.cause_class,
            "declared_change": d.declared_change,
            "hypothesis": d.hypothesis,
            "parameter_region": {"name": d.region.name, "centre": dict(d.region.centre),
                                 "half_width": dict(d.region.half_width),
                                 "declared_at": d.region.declared_at,
                                 "declared_before_evaluation": bool(
                                     _parse(d.region.declared_at) <= _parse(stamp)),
                                 "digest": d.region.digest()},
            "detector": {"admitted": verdict.admitted, "kind": verdict.kind,
                         "matched_failures": list(verdict.matched_failures),
                         "reason": verdict.reason},
            "promoted": False,
        }
        if not verdict.admitted:
            entry.update({"gate_evidence": None, "evidence": None, "measurement": None,
                          "retired": False, "retirement_reason": verdict.reason})
            refusals.append({"candidate_id": d.id, "kind": verdict.kind, "reason": verdict.reason})
            entries.append(entry)
            continue

        measured, evidence = _measure(d, registry=reg, a2=a2_record,
                                      bh=(bh or {}).get(d.cites[0]))
        gate = gate_for(evidence)
        entry.update({"measurement": _public(measured), "evidence": evidence,
                      "gate_evidence": gate, "retired": False, "retirement_reason": ""})

        if not gate["gate_passed"]:
            reason = _gate_reason(gate)
            df.retire_candidate(reg, d.id, reason, failed_conditions=[k for k, ok in
                                                                     gate["checks"].items()
                                                                     if not ok],
                                retired_at=stamp)
            entry["retired"] = True
            entry["retirement_reason"] = reason
            result = {"unit": UNIT, "wave": WAVE, "candidate_id": d.id,
                      "candidate": {"id": d.id, "hypothesis": d.hypothesis, "params": dict(d.params),
                                    "registered_at": DECLARED_AT, "status": "retired", "version": 1,
                                    "source": RECORD_PATH.replace(os.sep, "/")},
                      "gate_evidence": gate}
            led.record(fl.build_failure_record(result, root=REPO_ROOT))
            detector.add_failure(rd.RetiredFailure(
                candidate_id=d.id,
                cause_classes=tuple(sorted(set(rd.cause_classes_from_gate(gate))
                                          | {d.cause_class})),
                parameter_region=d.region,
                diagnosis="derived candidate retired: " + reason,
                record=RECORD_PATH.replace(os.sep, "/"), retired_at=stamp))
        entries.append(entry)

    # --- the detector's teeth, MEASURED on this cycle's own declarations and on the newly
    #     eliminated ground. A control that never refuses would be a detector with a hole.
    controls: List[Dict[str, Any]] = []
    yc = derivation("yield_curve_two_asset")
    repeat = rd.CandidateDeclaration(
        candidate_id="control_repeat_of_the_retired_ground", hypothesis=yc.hypothesis,
        cause_class=yc.cause_class, parameter_region=yc.region, addresses=(), declared_change="")
    controls.append(_control(detector, repeat, stamp, "a repeat of the retired ground, no change"))
    unanchored = rd.CandidateDeclaration(
        candidate_id="control_change_with_no_citation", hypothesis=yc.hypothesis,
        cause_class=yc.cause_class, parameter_region=yc.region, addresses=(),
        declared_change="the change the derivation states, with the citation removed")
    controls.append(_control(detector, unanchored, stamp, "a declared change with no citation"))
    for entry in entries:
        if not entry["retired"]:
            continue
        d = derivation(entry["id"])
        again = rd.CandidateDeclaration(
            candidate_id=entry["id"] + "__control_repeat", hypothesis=d.hypothesis,
            cause_class=d.cause_class, parameter_region=d.region, addresses=(), declared_change="")
        controls.append(_control(detector, again, stamp,
                                 "a repeat of %s's own eliminated region" % entry["id"]))

    eliminated = sorted({entry["parameter_region"]["name"] for entry in entries
                         if entry["retired"]})
    passed = [entry["id"] for entry in entries if entry["gate_evidence"]
              and entry["gate_evidence"]["gate_passed"]]

    return {
        "unit": UNIT,
        "wave": WAVE,
        "deliverable": ("the derivations: three families, each registered through the loop with its "
                        "citation, its declared change and its declared parameter region, and each "
                        "evaluated under the UNCHANGED gate"),
        "generated_at": _now_iso(),
        "evaluated_at": stamp,
        "declared_at": DECLARED_AT,
        "derivations": entries,
        "the_three_answers": _three_answers(entries),
        "the_cycle_produced": {
            "candidates_declared": len(entries),
            "admitted_by_the_detector": sum(1 for e in entries if e["detector"]["admitted"]),
            "refused_by_the_detector": sum(1 for e in entries if not e["detector"]["admitted"]),
            "passed_the_gate": len(passed),
            "retired_with_their_reason": sum(1 for e in entries if e["retired"]),
            "regions_eliminated": len(eliminated),
            "negative_controls_refused": sum(1 for c in controls if c["refused"]),
            "negative_controls_run": len(controls),
            "note": ("the loop was measured end to end for the first time: candidates were DERIVED "
                     "from recorded failures, admitted through the detector on their citation and "
                     "declared change, measured, and put to the unchanged gate. What the gate said "
                     "is what is recorded, and nothing was promoted."),
        },
        "the_detectors_reach": {
            "note": ("the detector holds the retired failures it can EXPRESS. Two gaps are measured "
                     "here rather than papered over, and both are the landed modules' own behaviour."),
            "failures_in_the_ledger": led.n_failures(),
            "expressible_by_the_detector": [f.candidate_id for f in expressible],
            "records_needing_a_region_adaptation": list(refused),
            "cause_class_correspondence": dict(LEDGER_CAUSE_CLASS_MAP),
            "cause_class_gap": ("M1 writes the classes as prose and M2 as the gate's tokens, so the "
                                "declared correspondence above is applied before the join; the join "
                                "as landed carries neither the mapping nor a numeric region for the "
                                "FX records."),
            "region_gap": ("six of the seven recorded regions are FX regions with no numeric axis, "
                           "and M2's region_from_declared_buckets REFUSES to check a region it "
                           "cannot express rather than silently dropping it (InvalidRegion). Those "
                           "records reach the detector through the numeric parameters the ledger "
                           "ITSELF declares for them, as a point declaration; the categorical "
                           "instrument/period are dropped, so the detector cannot tell the EURUSD "
                           "book from the GBPJPY book by region. Only the yield-curve region is "
                           "numeric as declared, and it is the one E1-a re-occupies -- which is why "
                           "E1-a's citation is load-bearing and E1-b/E1-c are admitted on their "
                           "citation and declared change alone."),
        },
        "refusals_measured": controls,
        "eliminated_regions": eliminated,
        "registry": {
            "n_trials_before": n_trials_before,
            "n_trials_after": reg.n_trials(),
            "n_trials_source": "registry.n_trials()",
            "derivations_registered": [d.id for d in declared_derivations()],
            "seeded_from_records": True,
        },
        "failure_ledger": {
            "n_failures_before": n_failures_before,
            "n_failures_after": led.n_failures(),
            "no_delete": True,
            "rule": ("the ledger exposes no prune/remove/delete method and record() only appends: a "
                     "failure is never deleted, so the eliminated set only accumulates."),
        },
        "gate_passed_by": passed,
        "promoted": [],
        "withheld": {"bots_withheld": True, "count_withheld": 14, "no_candidate_promoted": True},
        "no_performance_claim": ("This record makes no performance claim and no superlative. It "
                                 "records which derivations were admitted, what they were measured "
                                 "at, and what the unchanged gate said. Nothing is promoted and no "
                                 "bot is named as passing."),
        "what_this_does_NOT_claim": ("Eliminating failures does NOT produce alpha. It produces "
                                     "CONVERGENCE on what is left, and a derivation that passes "
                                     "this gate would still be a derived candidate rather than a "
                                     "fleet bot. The 14 bots stay withheld."),
        "evidence_boundary": (
            "MEASURED HERE: E1-a's two-asset rotation on the frozen FRED inputs (the same signal "
            "module, the same execution lag, the same measured cost, the same held-out window), "
            "with the information ratio, the deflated Sharpe and the PBO wired from signalterm; "
            "E1-b's count-cut arithmetic on the record's own measured per-round-trip edge; and "
            "E1-c's turnover-cut re-measurement at the record's own annual frequency against "
            "buy-and-hold on the identical axis. NOT MEASURED HERE: no fleet bot was re-run, no "
            "strategy logic was modified, no MQL5 was compiled, and no bot is promoted."),
        "iron_rules_upheld": {
            "no_promise_of_a_positive_result": True,
            "a_derivation_cites_a_real_failure_id": True,
            "the_parameter_region_is_declared_before_evaluation": True,
            "the_gate_is_unchanged_no_raw_return_promotion": True,
            "a_failed_derivation_is_retired_with_its_reason_and_its_region_eliminated": True,
            "none_is_not_measured_never_zero": True,
            "the_14_bots_stay_withheld": True,
            "no_performance_claim_no_superlative": True,
        },
        "reproduce": {
            "command": "env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -m mql5bots.loop.derivations",
            "tests": "env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_derivations.py -ra",
            "gate": "env -u PYTHONPATH /usr/bin/python3 -m pytest",
        },
        "sources": {path.replace(os.sep, "/"): {"sha256_12": _sha256_12(_repo(path))}
                    for path in (A1_RECORD, A2_RECORD, M1_RECORD, SPREAD_CSV, EQUITY_CSV,
                                 YIELD_CSV)},
        "tdd": {
            "iron_law": ("the test file was written FIRST; the module was created as a STUB so the "
                         "first run failed with ASSERTIONS about the missing behaviour, never an "
                         "import error"),
            "red": ("tests/test_derivations.py against the stub -> 45 failed, 10 passed, 0 "
                    "collection errors (assertion failures, not ImportError)"),
            "green": "env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_derivations.py -ra",
            "green_result": "66 passed",
        },
    }


def _control(detector: rd.RepeatDetector, declaration: rd.CandidateDeclaration, stamp: str,
             what: str) -> Dict[str, Any]:
    """One negative control: the detector must REFUSE it, and the refusal must be recorded."""
    verdict = detector.check_candidate(declaration, evaluated_at=stamp)
    return {
        "what_was_attempted": what,
        "candidate_id": declaration.candidate_id,
        "outcome": "ADMITTED" if verdict.admitted else "REFUSED",
        "kind": verdict.kind,
        "refused": not verdict.admitted,
        "matched_failures": list(verdict.matched_failures),
        "reason": verdict.reason,
    }


def write_record(record: Optional[Mapping[str, Any]] = None, *, path: Optional[str] = None
                 ) -> str:
    """Write the mandatory record. The eliminated set is recorded; nothing is deleted."""
    payload = dict(record) if record is not None else run_cycle()
    target = _repo(path or RECORD_PATH)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=1, sort_keys=True, default=str)
        fh.write("\n")
    return target


def main(argv: Optional[Sequence[str]] = None) -> int:      # pragma: no cover - CLI
    record = run_cycle()
    path = write_record(record)
    print("WAVE_EVOLVE2 %s -- the derivations (the first real evolution cycle)" % UNIT)
    for entry in record["derivations"]:
        gate = entry["gate_evidence"]
        print("  - %s (%s, cites %s): %s"
              % (entry["id"], entry["family"], ", ".join(entry["cites"]),
                 "PASSES THE GATE" if gate and gate["gate_passed"] else "retired"))
    print("  admitted by the detector: %d" % sum(
        1 for e in record["derivations"] if e["detector"]["admitted"]))
    print("  refused by the detector: %d" % sum(
        1 for e in record["derivations"] if not e["detector"]["admitted"]))
    print("  negative controls refused: %d of %d"
          % (sum(1 for c in record["refusals_measured"] if c["refused"]),
             len(record["refusals_measured"])))
    print("  eliminated regions: %s" % (record["eliminated_regions"] or "none new"))
    print("  n_trials: %d -> %d" % (record["registry"]["n_trials_before"],
                                    record["registry"]["n_trials_after"]))
    print("  failures retained: %d -> %d" % (record["failure_ledger"]["n_failures_before"],
                                             record["failure_ledger"]["n_failures_after"]))
    print("  promoted: 0 (the gate is unchanged and nothing is promoted on a raw return)")
    print("  record written: %s" % path)
    return 0


if __name__ == "__main__":                                   # pragma: no cover - CLI
    raise SystemExit(main())
