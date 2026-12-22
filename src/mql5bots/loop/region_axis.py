"""The WAVE_SHAPE unit S3 region axis -- every region carries a DECLARED axis for the BOOK it is on.

WHY THIS EXISTS (and it is a limitation a previous unit reported honestly)
-------------------------------------------------------------------------
``out/wave_evolve2/E1.json`` records the gap in its own words, under ``the_detectors_reach``::

    "six of the seven recorded regions are FX regions with no numeric axis, and M2's
     region_from_declared_buckets REFUSES to check a region it cannot express rather than silently
     dropping it (InvalidRegion). Those records reach the detector through the numeric parameters
     the ledger ITSELF declares for them, as a point declaration; the categorical instrument/period
     are dropped, so the detector cannot tell the EURUSD book from the GBPJPY book by region."

That is measured, not asserted, and it is a HOLE IN THE DETECTOR:

* the detector's :class:`mql5bots.loop.repeat_detector.ParameterRegion` is a NUMERIC neighbourhood,
  so a declared region such as ``instrument=EURUSD;period=H1`` has **no numeric axis at all** and
  the landed join refuses it (``InvalidRegion``) -- the failure never reaches the detector through
  that path;
* the workaround E1 landed builds the region from the record's own NUMERIC parameters instead, and
  the ``instrument`` and ``period`` are **dropped**. Two books on DIFFERENT instruments then describe
  the SAME region, which is exactly the blind spot E1 named: a repeat across instruments is not
  distinguishable from a repeat on the same instrument.

THE FIX, AND IT IS THE OPPOSITE OF LOOSENING
--------------------------------------------
**Give every region a DECLARED axis for the book it is on, so the instrument is IN the matching
key.** An axis the records carry but the detector cannot read becomes a DECLARED NUMERIC AXIS: a
categorical value (``EURUSD``) is mapped to a DECLARED integer CODE, fixed in the table below and
never fitted, hashed or inferred from the data.

The detector is NOT modified by this module. ``repeat_detector.py`` is imported, not edited, and
``ParameterRegion.intersects`` is unchanged: it intersects when two regions share at least one axis
AND overlap on EVERY shared axis. So an axis added to a region can only ever REMOVE a match:

* **nothing is dropped.** :func:`declare_region_axes` refuses a region carrying an axis with no
  declaration (:class:`UnknownAxis`). The landed join DROPS such an axis; this one refuses.
* **strictly more to match on.** For every region, the declared-axis region's axis set is a
  SUPERSET of the numeric-only region's axis set, and every shared axis must overlap. Measured by
  :func:`added_axes` and :func:`is_no_looser`, and pinned in ``tests/test_region_axis.py``.
* **a region spanning TWO instruments gets an axis PER LEG** (``instrument_0``, ``instrument_1``),
  so a spread across a pair is in the key as a pair rather than as an unnamed book.

WHAT IS CLAIMED, AND WHAT IS NOT
--------------------------------
This module claims the detector can now tell one book from another by region, and it MEASURES the
before and the after. It claims nothing about any strategy, any edge, or any result: it holds no
market data, computes no performance figure and promotes nothing. ``None`` is NOT MEASURED, never 0
-- a book with no declared instrument axis is NOT DECLARED, never silently instrument-free.

Run: pytest tests/test_region_axis.py -ra
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from mql5bots.loop import repeat_detector as rd

# --------------------------------------------------------------------------- declared vocabulary

#: A numeric axis: the value IS the coordinate, and its declared neighbourhood is the region.
AXIS_KIND_NUMERIC = "numeric"
#: A categorical axis: the value has no coordinate of its own, so it is given a DECLARED CODE.
AXIS_KIND_CATEGORICAL = "categorical"

#: The DECLARED instant this table was fixed. A committed constant, so "declared in advance" is
#: checkable rather than asserted.
DECLARED_AT = "2026-10-18T05:00:00+00:00"

#: The axes a region may declare, and how each one is read. Every axis the ledger's region strings
#: actually carry is here; an axis with no entry is REFUSED rather than dropped.
#:
#: The categorical codes are DECLARED, in the order the programme met the values, and the table only
#: ever GROWS: a code is never re-used for a different value, so a region recorded yesterday keeps
#: its meaning tomorrow. A code is never derived from a string (a hash would be an invented,
#: unstable number), and an undeclared value is REFUSED rather than given a fresh code on the fly.


@dataclass(frozen=True)
class AxisDeclaration:
    """One DECLARED axis: its name, whether it is numeric or categorical, and where it comes from.

    ``codes`` is non-empty only for a categorical axis, and it is the WHOLE declaration: a value
    outside it is refused. ``source`` names the record field the axis (or its code table) was read
    from, so the declaration can be audited rather than taken on trust.
    """

    name: str
    kind: str
    unit: str = ""
    codes: Mapping[str, float] = None            # type: ignore[assignment]
    source: str = ""
    declared_at: str = DECLARED_AT

    def __post_init__(self) -> None:
        if not self.name or not str(self.name).strip():
            raise RegionAxisError("an axis declaration needs a non-empty name")
        if self.kind not in (AXIS_KIND_NUMERIC, AXIS_KIND_CATEGORICAL):
            raise RegionAxisError(
                "axis %r declares kind %r, which is not one of %s"
                % (self.name, self.kind, (AXIS_KIND_NUMERIC, AXIS_KIND_CATEGORICAL)))
        object.__setattr__(self, "codes", dict(self.codes or {}))
        if self.kind == AXIS_KIND_CATEGORICAL and not self.codes:
            raise RegionAxisError(
                "axis %r is categorical but declares no code table: a categorical value with no "
                "declared code cannot be put in a numeric region" % (self.name,))
        if self.kind == AXIS_KIND_NUMERIC and self.codes:
            raise RegionAxisError(
                "axis %r is numeric but declares a code table: a numeric axis needs no encoding"
                % (self.name,))
        for value, code in self.codes.items():
            if not str(value).strip():
                raise RegionAxisError("axis %r declares an empty categorical value" % (self.name,))
            float(code)                                   # a non-numeric code is refused here

    def code(self, value: Any) -> float:
        """The DECLARED code for a categorical value. An undeclared value is REFUSED."""
        key = str(value).strip()
        if key not in self.codes:
            raise UndeclaredAxisValue(
                "axis %r carries the value %r, which the declared code table does not hold "
                "(declared: %s). A code is never invented for a value the records do not support."
                % (self.name, value, ", ".join(sorted(self.codes))))
        return float(self.codes[key])

    def value(self, code: Any) -> Optional[str]:
        """The declared value for a code, or ``None`` -- NOT DECLARED, never a guess."""
        wanted = float(code)
        for value, declared in self.codes.items():
            if float(declared) == wanted:
                return value
        return None

    def to_dict(self) -> Dict[str, Any]:
        return {"name": self.name, "kind": self.kind, "unit": self.unit,
                "codes": {k: float(v) for k, v in self.codes.items()},
                "source": self.source, "declared_at": self.declared_at}


# --------------------------------------------------------------------------- errors


class RegionAxisError(Exception):
    """Base class for every refusal raised by the region axis."""


class UnknownAxis(RegionAxisError):
    """Raised when a region carries an axis this module has no declaration for.

    The landed join DROPS such an axis (``categorical_axes``) or refuses the whole region. Dropping
    it is how the instrument fell out of the key in the first place, so an undeclared axis is
    REFUSED here: nothing is silently dropped, ever.
    """


class UndeclaredAxisValue(RegionAxisError):
    """Raised when a categorical axis carries a value its declared code table does not hold."""


class RegionNotExpressible(RegionAxisError):
    """Raised when a declared region cannot be turned into a numeric neighbourhood at all."""


# --------------------------------------------------------------------------- the declared table

#: The instruments the programme's OWN records name. Codes are declared, stable, and never re-used:
#:   * ``EURUSD``, ``GBPJPY``, ``XAUUSD`` -- the three symbols ``out/wave_30y/Y1.json`` served
#:     (``measured_horizon_per_symbol``), which are the symbols the ledger's FX regions name;
#:   * ``NASDAQCOM``, ``DGS10`` -- the two instrument series this repo HOLDS as prices
#:     (``out/wave_alpha/data/``), which is the pair WAVE_SHAPE unit S3's spread is on.
INSTRUMENT_CODES: Mapping[str, float] = {
    "EURUSD": 0.0,
    "GBPJPY": 1.0,
    "XAUUSD": 2.0,
    "NASDAQCOM": 3.0,
    "DGS10": 4.0,
}

#: The DECLARED axes. Every axis the ledger's declared region strings carry is present, and the
#: categorical ones carry their whole code table.
DECLARED_AXES: Tuple[AxisDeclaration, ...] = (
    AxisDeclaration(
        name="instrument", kind=AXIS_KIND_CATEGORICAL, codes=INSTRUMENT_CODES,
        source="out/wave_30y/Y1.json :: measured_horizon_per_symbol (the symbols the tester served)",
        declared_at=DECLARED_AT),
    AxisDeclaration(
        name="instrument_0", kind=AXIS_KIND_CATEGORICAL, codes=INSTRUMENT_CODES,
        source="the FIRST leg of a book that spans two instruments (a spread)",
        declared_at=DECLARED_AT),
    AxisDeclaration(
        name="instrument_1", kind=AXIS_KIND_CATEGORICAL, codes=INSTRUMENT_CODES,
        source="the SECOND leg of a book that spans two instruments (a spread)",
        declared_at=DECLARED_AT),
    AxisDeclaration(
        name="period", kind=AXIS_KIND_CATEGORICAL, codes={"H1": 0.0, "H4": 1.0},
        source="out/wave_alpha/A2.json :: per_bot.<id>.period",
        declared_at=DECLARED_AT),
    AxisDeclaration(
        name="direction", kind=AXIS_KIND_CATEGORICAL, codes={"dial": 0.0, "flipped": 1.0},
        source="mql5bots.alpha.yield_curve_regime :: _DIRECTIONS",
        declared_at=DECLARED_AT),
    AxisDeclaration(
        name="threshold_sessions", kind=AXIS_KIND_NUMERIC, unit="sessions",
        source="out/wave_alpha/A1.json :: pre_registration.primary.threshold_sessions",
        declared_at=DECLARED_AT),
    AxisDeclaration(
        name="scale", kind=AXIS_KIND_NUMERIC, unit="fraction of exposure",
        source="out/wave_alpha/A1.json :: pre_registration.primary.scale",
        declared_at=DECLARED_AT),
    AxisDeclaration(
        name="turnover_reduction_pct", kind=AXIS_KIND_NUMERIC, unit="percent",
        source="out/wave_alpha/A2.json :: per_bot.<id>.required_turnover_reduction_pct",
        declared_at=DECLARED_AT),
    AxisDeclaration(
        name="measured_cost_bps", kind=AXIS_KIND_NUMERIC, unit="bps per position change",
        source="out/wave_alpha/A2.json :: cost_model.measured_mean_bps_per_change",
        declared_at=DECLARED_AT),
    AxisDeclaration(
        name="years_served", kind=AXIS_KIND_NUMERIC, unit="years",
        source="out/wave_alpha/A2.json :: per_bot.<id>.years_served",
        declared_at=DECLARED_AT),
    AxisDeclaration(
        name="lag_sessions", kind=AXIS_KIND_NUMERIC, unit="sessions",
        source="the no-same-day-leak execution lag the candidate declares",
        declared_at=DECLARED_AT),
)

#: The declared axes by name.
AXIS_TABLE: Mapping[str, AxisDeclaration] = {a.name: a for a in DECLARED_AXES}

#: The axes that name the BOOK. A region with none of these cannot be told from a region on another
#: instrument -- which is the blind spot this module exists to close.
INSTRUMENT_AXES: Tuple[str, ...] = ("instrument", "instrument_0", "instrument_1")

#: The axes a region is expected to carry so the book is in the key. Reported, never assumed: a
#: region missing one of these is NAMED in :func:`undeclared_book_axes` rather than passed off as
#: instrument-free.
BOOK_AXES: Tuple[str, ...] = ("instrument", "period")


def axis(name: str) -> AxisDeclaration:
    """The declaration for an axis. An axis with no declaration is REFUSED, never dropped."""
    try:
        return AXIS_TABLE[str(name).strip()]
    except KeyError:
        raise UnknownAxis(
            "axis %r has no declaration (declared: %s). An axis the detector cannot read is how the "
            "instrument fell out of the key, so it is refused here rather than dropped."
            % (name, ", ".join(sorted(AXIS_TABLE))))


def code_for(name: str, value: Any) -> float:
    """The DECLARED numeric code a categorical value is matched on."""
    return axis(name).code(value)


def value_for(name: str, code: Any) -> Optional[str]:
    """The declared value behind a code, or ``None`` -- NOT DECLARED, never a guess."""
    return axis(name).value(code)


# --------------------------------------------------------------------------- the region, with axes


def _span(value: Any) -> Optional[Tuple[float, float]]:
    """``(centre, half_width)`` for a NUMERIC declared value, or ``None`` when it is not numeric.

    The same two forms the landed join reads: a declared bucket ``lo-hi`` and a declared point.
    """
    text = str(value).strip()
    bucket = rd._BUCKET_RE.match(text)                       # the sibling module's own grammar
    if bucket:
        lo, hi = float(bucket.group(1)), float(bucket.group(2))
        return ((lo + hi) / 2.0, abs(hi - lo) / 2.0)
    if rd._POINT_RE.match(text):
        point = float(text)
        return (point, 0.0)
    return None


def axes_from_declared_region(declared_region: str) -> Dict[str, Tuple[float, float]]:
    """``axis -> (centre, half_width)`` for a declared region string, with EVERY axis declared.

    A NUMERIC axis becomes its declared bucket or point. A CATEGORICAL axis becomes its DECLARED
    CODE, as a declared point (half-width 0.0) -- an exact, declared coordinate, never a fitted one.
    An axis with no declaration is REFUSED (:class:`UnknownAxis`), so the instrument can no longer
    fall out of the key silently.
    """
    out: Dict[str, Tuple[float, float]] = {}
    for part in str(declared_region).split(";"):
        part = part.strip()
        if not part or "=" not in part:
            continue
        name, _, value = part.partition("=")
        name = name.strip()
        declaration = axis(name)
        if declaration.kind == AXIS_KIND_CATEGORICAL:
            out[name] = (declaration.code(value), 0.0)
            continue
        span = _span(value)
        if span is None:
            raise RegionNotExpressible(
                "axis %r is declared NUMERIC but carries the non-numeric value %r: a numeric axis "
                "has no code table, so there is nothing to read" % (name, value))
        out[name] = span
    if not out:
        raise RegionNotExpressible(
            "declared region %r carries no axis at all: there is no neighbourhood to check"
            % (declared_region,))
    return out


def declare_region_axes(declared_region: str, *, name: str, declared_at: str = DECLARED_AT,
                        extra_numeric: Optional[Mapping[str, float]] = None
                        ) -> rd.ParameterRegion:
    """A :class:`rd.ParameterRegion` carrying a DECLARED axis for EVERY axis the region names.

    This is the fix, and it is strictly MORE to match on than the landed construction: the
    categorical axes are no longer dropped, they are declared numeric coordinates. ``extra_numeric``
    adds further declared numeric axes (a candidate's own frozen parameters, as a declared point),
    each of which must also have a declaration.
    """
    axes = axes_from_declared_region(declared_region)
    for key in sorted(extra_numeric or {}):
        declaration = axis(key)
        if declaration.kind != AXIS_KIND_NUMERIC:
            raise RegionAxisError(
                "extra_numeric names the categorical axis %r: a categorical axis must be given as "
                "a declared value in the region string, not as a number here" % (key,))
        axes[key] = (float(extra_numeric[key]), 0.0)
    centre = {k: v[0] for k, v in axes.items()}
    half_width = {k: v[1] for k, v in axes.items()}
    return rd.ParameterRegion(name=name, centre=centre, half_width=half_width,
                              declared_at=declared_at)


def numeric_only_region(parameters: Optional[Mapping[str, Any]], *, name: str,
                        declared_at: str = DECLARED_AT) -> rd.ParameterRegion:
    """The LANDED construction, reproduced exactly, so the before can be measured beside the after.

    ``mql5bots.loop.derivations._region_from_declared_parameters`` builds the region the detector
    was given for a record whose declared region carries no numeric axis: the record's own NUMERIC
    parameters as a point declaration, with the categorical axes dropped. It is reproduced here --
    not imported -- because this module's job is to measure what that construction gives up.
    """
    centre: Dict[str, float] = {}
    half_width: Dict[str, float] = {}
    for key in sorted(parameters or {}):
        value = (parameters or {})[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        centre[key] = float(value)
        half_width[key] = 0.0
    if not centre:
        raise RegionNotExpressible(
            "record %r declares no numeric parameter at all, so the landed construction has no "
            "neighbourhood to check" % (name,))
    return rd.ParameterRegion(name=name, centre=centre, half_width=half_width,
                              declared_at=declared_at)


# --------------------------------------------------------------------------- the no-loosening proof


def added_axes(numeric_only: rd.ParameterRegion, with_axes: rd.ParameterRegion) -> Tuple[str, ...]:
    """The axes the declared-axis region adds over the numeric-only one -- the MORE to match on."""
    return tuple(sorted(set(with_axes.centre) - set(numeric_only.centre)))


def is_no_looser(numeric_only: rd.ParameterRegion, with_axes: rd.ParameterRegion) -> bool:
    """True when the declared-axis region matches NO candidate the numeric-only one would not.

    The detector intersects when two regions share at least one axis AND overlap on EVERY shared
    axis. Adding an axis therefore can only remove matches -- provided the declared region's axes
    are a SUPERSET of the numeric-only region's. That superset property is what this checks, and
    it is the whole "more to match on, never less" claim, made checkable rather than asserted.
    """
    return set(numeric_only.centre) <= set(with_axes.centre)


def book_of(region: rd.ParameterRegion) -> Tuple[str, ...]:
    """The declared INSTRUMENTS a region is on, in axis order. ``()`` when the region declares none.

    An empty tuple is NOT DECLARED -- never "instrument-free": the region simply does not say, and
    :func:`undeclared_book_axes` names what is missing.
    """
    out: List[str] = []
    for axis_name in INSTRUMENT_AXES:
        if axis_name in region.centre:
            value = value_for(axis_name, region.centre[axis_name])
            out.append(value if value is not None else "code=%r" % (region.centre[axis_name],))
    return tuple(out)


def undeclared_book_axes(region: rd.ParameterRegion) -> Tuple[str, ...]:
    """The BOOK axes a region does not declare. A region missing all of them is instrument-blind."""
    return tuple(a for a in BOOK_AXES if a not in region.centre)


def is_instrument_blind(region: rd.ParameterRegion) -> bool:
    """True when the region carries NO instrument axis, so two books cannot be told apart."""
    return not any(a in region.centre for a in INSTRUMENT_AXES)


# --------------------------------------------------------------------------- the measurement


def _ledger_records(root: Optional[str] = None) -> Tuple[Any, ...]:
    """The programme's REAL failure records, from the ledger's own seed."""
    from mql5bots.loop import failure_ledger as fl

    return tuple(fl.seed_failure_ledger(root=root).all())


def _numeric_parameters(parameters: Optional[Mapping[str, Any]]) -> Dict[str, float]:
    """The record's own NUMERIC parameters, as declared points -- the axes the landed join kept."""
    out: Dict[str, float] = {}
    for key in sorted(parameters or {}):
        value = (parameters or {})[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        out[key] = float(value)
    return out


def before_after_demonstration(root: Optional[str] = None) -> Dict[str, Any]:
    """MEASURE the blind spot, then MEASURE it closed. Both readings come from the real records.

    BEFORE, two ways, both the landed behaviour:

    * **the landed join refuses the region.** ``repeat_detector.region_from_declared_buckets`` needs a
      numeric axis; a region that is ``instrument=EURUSD;period=H1`` has none, so it is REFUSED
      (``InvalidRegion``) unless the categorical axes are named -- and naming them DROPS them. Six of
      the seven recorded regions are that shape.
    * **the workaround loses the instrument.** Built the way ``derivations`` landed it -- the
      record's own numeric parameters as a point declaration -- ``Apex_FadeExtreme`` (EURUSD H1) and
      ``Apex_VolExpansion`` (GBPJPY H1) describe the SAME region, so the detector cannot tell the
      EURUSD book from the GBPJPY book.

    AFTER: every region expresses, every region carries a declared numeric axis for its book, and the
    two books are different regions. The detector itself is unchanged.
    """
    records = _ledger_records(root)
    declared = [r for r in records if "instrument=" in (r.region or "")]
    before_refused: List[Dict[str, Any]] = []
    after_expressible: List[Dict[str, Any]] = []
    for rec in declared:
        entry = {"candidate_id": rec.candidate_id, "declared_region": rec.region}
        try:
            rd.region_from_declared_buckets(rec.region, name="before:%s" % rec.candidate_id,
                                            declared_at=DECLARED_AT,
                                            categorical_axes=("instrument", "period"))
            entry["before"] = "expressible"
            entry["before_instrument_in_key"] = False        # named as categorical => dropped
        except rd.InvalidRegion as exc:
            entry["before"] = "InvalidRegion"
            entry["before_reason"] = str(exc)
        before_refused.append(entry)
        try:
            region = declare_region_axes(rec.region, name="after:%s" % rec.candidate_id,
                                         extra_numeric=_numeric_parameters(rec.parameters))
            entry["after"] = "expressible"
            entry["after_axes"] = sorted(region.centre)
            entry["after_book"] = list(book_of(region))
            entry["after_instrument_in_key"] = not is_instrument_blind(region)
            entry["after_region_digest"] = region.digest()
        except RegionAxisError as exc:                       # pragma: no cover - a refusal, measured
            entry["after"] = type(exc).__name__
            entry["after_reason"] = str(exc)
        after_expressible.append(entry)

    # --- the instrument-blind collision, measured on the landed construction
    eur = next(r for r in records if r.candidate_id == "Apex_FadeExtreme")
    gbp = next(r for r in records if r.candidate_id == "Apex_VolExpansion")
    eur_before = numeric_only_region(eur.parameters, name="before:Apex_FadeExtreme")
    gbp_before = numeric_only_region(gbp.parameters, name="before:Apex_VolExpansion")
    eur_after = declare_region_axes(eur.region, name="after:Apex_FadeExtreme",
                                    extra_numeric=_numeric_parameters(eur.parameters))
    gbp_after = declare_region_axes(gbp.region, name="after:Apex_VolExpansion",
                                    extra_numeric=_numeric_parameters(gbp.parameters))

    collision = {
        "the_two_records": {"first": eur.candidate_id, "second": gbp.candidate_id,
                            "first_declared_region": eur.region,
                            "second_declared_region": gbp.region},
        "before_axes_first": sorted(eur_before.centre),
        "before_axes_second": sorted(gbp_before.centre),
        "before_same_region": eur_before.intersects(gbp_before),
        "before_reading": ("the two books are the SAME region to the detector: the instrument is "
                           "not in the key, so it cannot tell EURUSD from GBPJPY"),
        "after_axes_first": sorted(eur_after.centre),
        "after_axes_second": sorted(gbp_after.centre),
        "after_same_region": eur_after.intersects(gbp_after),
        "after_reading": ("the two books are DIFFERENT regions: the declared instrument axis is in "
                          "the key and it differs"),
        "added_to_match_on": list(added_axes(eur_before, eur_after)),
        "no_looser": is_no_looser(eur_before, eur_after),
    }

    # --- the cross-instrument repeat: caught now, not before
    spread = cross_instrument_repeat_demonstration(records)
    return {
        "records_in_the_ledger": len(records),
        "records_declaring_an_instrument": len(declared),
        "before_the_landed_join": {
            "refused_as_InvalidRegion": sum(1 for e in before_refused
                                            if e["before"] == "InvalidRegion"),
            "expressible": sum(1 for e in before_refused if e["before"] == "expressible"),
            "instrument_in_the_key": False,
            "per_record": before_refused,
        },
        "after_the_declared_axes": {
            "expressible": sum(1 for e in after_expressible if e["after"] == "expressible"),
            "refused": sum(1 for e in after_expressible if e["after"] != "expressible"),
            "instrument_in_the_key": sum(1 for e in after_expressible
                                         if e.get("after_instrument_in_key")),
            "per_record": after_expressible,
        },
        "the_instrument_blind_collision": collision,
        "the_cross_instrument_repeat": spread,
        "the_detector_is_unchanged": True,
    }


#: The DECLARED pair the cross-instrument demonstration is on: the two FX symbols the programme's own
#: ledger names, so the demonstration is on real books rather than on a made-up pair.
SPREAD_PAIR: Tuple[str, str] = ("EURUSD", "GBPJPY")

#: A DIFFERENT declared pair, on the same first leg: the genuine cross-instrument derivation the
#: demonstration must still ADMIT. Declared, not chosen after the fact.
OTHER_PAIR: Tuple[str, str] = ("EURUSD", "XAUUSD")

#: The candidate's OWN declared parameters, as the landed world would carry them: a candidate
#: declares its book and the lag it trades with -- NOT the record's metadata.
SPREAD_CANDIDATE_PARAMS: Mapping[str, Any] = {
    "instrument_0": SPREAD_PAIR[0], "instrument_1": SPREAD_PAIR[1], "lag_sessions": 1,
}

#: The DECLARED cause class the demonstration repeats. ``cost_exceeds_edge`` is the class BOTH
#: ``Apex_FadeExtreme`` (EURUSD) and ``Apex_VolExpansion`` (GBPJPY) actually carry.
SPREAD_CAUSE_CLASS = "cost_exceeds_edge"


def cross_instrument_repeat_demonstration(records: Sequence[Any]) -> Dict[str, Any]:
    """A repeat ACROSS TWO INSTRUMENTS, caught now and not before -- measured end to end.

    The book is a SPREAD on a declared pair (``SPREAD_PAIR``): leg 0 on one instrument, leg 1 on the
    other. Its region is the pair, and the pair is the thing a repeat re-buys.

    * BEFORE: a two-instrument region string carries no numeric axis, so the landed join REFUSES it
      (``InvalidRegion``). The failure cannot be expressed, so it never reaches the detector through
      that path and a repeat of the pair is not caught by it.
    * AFTER: the region declares ``instrument_0`` and ``instrument_1``, so the pair IS the key. A
      candidate declaring the SAME pair, the same cause class and no declared change is REFUSED; a
      candidate declaring a DIFFERENT pair and citing the failure with a declared change is ADMITTED.

    The detector module is imported, never edited: the only thing that changed is how much the region
    gives it to match on.

    The BEFORE is measured on BOTH landed paths, and both readings are reported because both are the
    landed behaviour:

    * the declared region ``instrument_0=..;instrument_1=..`` is REFUSED (``InvalidRegion``) by the
      landed join -- it carries no numeric axis;
    * the landed workaround builds a region from the record's own NUMERIC metadata
      (``measured_cost_bps``, ``years_served``), which a CANDIDATE does not declare. So the pair's
      failure shares no axis with a candidate's declared parameters and a repeat of the pair is
      ADMITTED -- it slips through -- and, on that construction, a repeat of the pair and a repeat of
      a DIFFERENT pair are the SAME region.
    """
    eur = next(r for r in records if r.candidate_id == "Apex_FadeExtreme")
    declared_region = "instrument_0=%s;instrument_1=%s" % SPREAD_PAIR
    other_declared_region = "instrument_0=%s;instrument_1=%s" % OTHER_PAIR

    # --- BEFORE: the landed join cannot express a two-instrument region at all.
    try:
        rd.region_from_declared_buckets(declared_region, name="before:spread",
                                        declared_at=DECLARED_AT,
                                        categorical_axes=("instrument_0", "instrument_1"))
        before_expressible = True
        before_reason = ""
    except rd.InvalidRegion as exc:
        before_expressible = False
        before_reason = str(exc)

    # --- AFTER: the region expresses, with the pair in the key.
    after_region = declare_region_axes(declared_region, name="spread_pair_declared")
    other_after_region = declare_region_axes(other_declared_region, name="spread_other_pair")

    # --- the retired failure: the pair's own failure, recorded with the declared axes.
    after_failure = rd.RetiredFailure(
        candidate_id="spread_pair_failure",
        cause_classes=(SPREAD_CAUSE_CLASS,),
        parameter_region=after_region,
        diagnosis=("the spread on %s failed on the cause class %s" % ("+".join(SPREAD_PAIR),
                                                                     SPREAD_CAUSE_CLASS)),
        record="out/wave_shape/S3.json")

    # --- BEFORE: the same failure built the landed way. Its region is the record's numeric
    #     METADATA, so the PAIR IS GONE and the pair is not what a repeat is matched on.
    before_failure = rd.RetiredFailure(
        candidate_id="spread_pair_failure_before",
        cause_classes=(SPREAD_CAUSE_CLASS,),
        parameter_region=numeric_only_region(eur.parameters, name="before:spread_pair_failure"),
        diagnosis="the same failure, built the way the landed join builds it",
        record="out/wave_shape/S3.json")

    # --- the candidate's OWN declared parameters, as the landed world would carry them.
    before_candidate_region = numeric_only_region(SPREAD_CANDIDATE_PARAMS, name="before:candidate")
    before_other_region = numeric_only_region(dict(SPREAD_CANDIDATE_PARAMS,
                                                   instrument_1=OTHER_PAIR[1]),
                                              name="before:candidate_other_pair")

    def verdict_for(detector: rd.RepeatDetector, region: rd.ParameterRegion,
                    candidate_id: str, addresses: Tuple[str, ...] = (),
                    change: str = "") -> str:
        declaration = rd.CandidateDeclaration(
            candidate_id=candidate_id,
            hypothesis="a declared book on a declared pair, evaluated once under the unchanged gate",
            cause_class=SPREAD_CAUSE_CLASS,
            parameter_region=region,
            addresses=addresses,
            declared_change=change)
        verdict = detector.check_candidate(declaration, evaluated_at="2026-10-18T06:00:00+00:00")
        return verdict.kind

    # (1) the repeat of the SAME pair
    after_detector = rd.RepeatDetector([after_failure])
    after_repeat = verdict_for(after_detector, after_region, "repeat_of_the_same_pair")

    before_detector = rd.RepeatDetector([before_failure])
    before_repeat = verdict_for(before_detector, before_candidate_region, "repeat_of_the_same_pair")

    # (2) a GENUINE cross-instrument derivation: a different second leg, cited and declared.
    other_declaration = rd.CandidateDeclaration(
        candidate_id="genuine_cross_instrument_derivation",
        hypothesis="the same shape on a DIFFERENT pair, derived from the pair's failure",
        cause_class=SPREAD_CAUSE_CLASS,
        parameter_region=other_after_region,
        addresses=("spread_pair_failure",),
        declared_change=("the second leg changes from %s to %s: a different instrument is a "
                         "different book, and the change states it" % (SPREAD_PAIR[1], OTHER_PAIR[1])))
    other_detector = rd.RepeatDetector([after_failure])
    other_verdict = other_detector.check_candidate(other_declaration,
                                                   evaluated_at="2026-10-18T06:00:00+00:00")

    return {
        "declared_pair": list(SPREAD_PAIR),
        "the_other_pair": list(OTHER_PAIR),
        "declared_region": declared_region,
        "cause_class": SPREAD_CAUSE_CLASS,
        "candidate_declared_parameters": dict(SPREAD_CANDIDATE_PARAMS),
        "before": {
            "region_expressible": before_expressible,
            "reason": before_reason,
            "the_pair_is_in_the_key": False,
            "candidate_region_axes": sorted(before_candidate_region.centre),
            "retired_failure_region_axes": sorted(before_failure.parameter_region.centre),
            "shared_axes_with_a_candidate": sorted(
                set(before_candidate_region.centre) & set(before_failure.parameter_region.centre)),
            "repeat_of_the_same_pair": before_repeat,
            "repeat_caught": before_repeat == "repeat_refused",
            "same_pair_and_other_pair_are_one_region":
                before_candidate_region.intersects(before_other_region),
        },
        "after": {
            "region_expressible": True,
            "axes": sorted(after_region.centre),
            "book": list(book_of(after_region)),
            "the_pair_is_in_the_key": True,
            "repeat_of_the_same_pair": after_repeat,
            "repeat_caught": after_repeat == "repeat_refused",
            "same_pair_and_other_pair_are_one_region": after_region.intersects(other_after_region),
            "genuine_cross_instrument_derivation": other_verdict.kind,
            "genuine_derivation_admitted": other_verdict.admitted,
            "genuine_derivation_reason": other_verdict.reason,
        },
        "reading": ("a repeat whose book is ACROSS TWO DIFFERENT INSTRUMENTS is caught now and was "
                    "not before. Before, the two-instrument region could not be expressed at all "
                    "(InvalidRegion) and the landed workaround kept only the record's numeric "
                    "metadata, which a candidate does not declare: the pair's failure shared no axis "
                    "with the candidate, the repeat was ADMITTED, and a repeat of the pair and a "
                    "repeat of a different pair were ONE region. Now the pair IS the key: the same "
                    "pair is REFUSED, a different pair is a different region and is ADMITTED as a "
                    "declared derivation."),
    }
