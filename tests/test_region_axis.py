"""Tests for WAVE_SHAPE unit S3's region axis -- the detector's blind spot, closed and MEASURED.

WHAT IS PINNED HERE, and why each pin exists
--------------------------------------------
1. **Every region the records carry gets a DECLARED axis.** An axis with no declaration is REFUSED
   (``UnknownAxis``), never dropped -- dropping the categorical axes is exactly how the instrument
   fell out of the matching key in the first place.
2. **A categorical value is a DECLARED code, not an invented number.** An undeclared value is
   REFUSED (``UndeclaredAxisValue``). A code is never derived from a string and never minted on the
   fly.
3. **MORE to match on, never less.** For every real record the declared-axis region's axis set is a
   SUPERSET of the numeric-only region's axis set (``is_no_looser``), and the detector intersects
   only on a shared axis that overlaps -- so an added axis can only REMOVE a match. The detector
   module is NOT modified: ``ParameterRegion.intersects`` is still the one
   ``mql5bots.loop.repeat_detector`` defines.
4. **THE BEFORE AND THE AFTER, measured on the programme's REAL records.** Before, six of the seven
   declared regions are REFUSED (``InvalidRegion``) and the landed workaround makes
   ``Apex_FadeExtreme`` (EURUSD H1) and ``Apex_VolExpansion`` (GBPJPY H1) the SAME region. After,
   all six express and the two books are DIFFERENT regions.
5. **A repeat ACROSS TWO INSTRUMENTS is caught now and was not before**, and a genuine
   cross-instrument derivation is still ADMITTED. Both are measured end to end through the
   unchanged detector.

``None`` is NOT DECLARED, never a guess: a region that declares no instrument axis is named as
instrument-blind rather than passed off as instrument-free.

Run: pytest tests/test_region_axis.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import json

import pytest

from mql5bots.loop import failure_ledger as fl
from mql5bots.loop import region_axis as ra
from mql5bots.loop import repeat_detector as rd


@pytest.fixture(scope="module")
def records():
    """The programme's REAL failure records, from the ledger's own seed."""
    return tuple(fl.seed_failure_ledger().all())


@pytest.fixture(scope="module")
def demonstration():
    return ra.before_after_demonstration()


# --------------------------------------------------------------- 1. every axis is declared


def test_every_axis_the_records_carry_has_a_declaration(records):
    """No region may name an axis this module cannot read -- nothing is silently dropped."""
    seen = set()
    for rec in records:
        for part in str(rec.region or "").split(";"):
            if "=" in part:
                seen.add(part.split("=", 1)[0].strip())
    assert seen, "the ledger declares no axis at all -- the fixture is wrong, not the module"
    for name in sorted(seen):
        assert ra.axis(name).name == name
    assert seen <= set(ra.AXIS_TABLE)


def test_an_undeclared_axis_is_refused_not_dropped():
    with pytest.raises(ra.UnknownAxis):
        ra.axis("broker")
    with pytest.raises(ra.UnknownAxis):
        ra.declare_region_axes("instrument=EURUSD;broker=ICMarkets", name="undeclared")


def test_an_undeclared_categorical_value_is_refused_not_minted():
    with pytest.raises(ra.UndeclaredAxisValue):
        ra.code_for("instrument", "USDTRY")
    with pytest.raises(ra.UndeclaredAxisValue):
        ra.declare_region_axes("instrument=USDTRY;period=H1", name="undeclared-value")


def test_the_declared_codes_are_stable_and_never_reused():
    codes = list(ra.INSTRUMENT_CODES.values())
    assert len(codes) == len(set(codes)), "two instruments share a code: the key is not injective"
    assert ra.code_for("instrument", "EURUSD") == 0.0
    assert ra.code_for("instrument", "GBPJPY") == 1.0
    assert ra.value_for("instrument", 1.0) == "GBPJPY"
    assert ra.value_for("instrument", 99.0) is None       # NOT DECLARED, never a guess


def test_a_region_with_only_categorical_axes_is_expressed_not_refused():
    """The landed join REFUSES this shape. The declared axis is what makes it expressible."""
    with pytest.raises(rd.InvalidRegion):
        rd.region_from_declared_buckets("instrument=EURUSD;period=H1", name="landed",
                                        declared_at=ra.DECLARED_AT,
                                        categorical_axes=("instrument", "period"))
    region = ra.declare_region_axes("instrument=EURUSD;period=H1", name="declared")
    assert sorted(region.centre) == ["instrument", "period"]
    assert region.centre["instrument"] == ra.code_for("instrument", "EURUSD")
    assert region.half_width["instrument"] == 0.0        # a declared point, never a fitted width
    assert ra.book_of(region) == ("EURUSD",)
    assert not ra.is_instrument_blind(region)


def test_the_ledger_region_for_the_yield_curve_record_keeps_its_categorical_axis():
    """``direction=dial`` is categorical too, and it is DECLARED rather than dropped."""
    region = ra.declare_region_axes("direction=dial;threshold_sessions=20-29;scale=0.0",
                                    name="yield_curve")
    assert region.centre["direction"] == ra.code_for("direction", "dial")
    assert region.centre["threshold_sessions"] == pytest.approx(24.5)   # the declared bucket
    assert region.half_width["threshold_sessions"] == pytest.approx(4.5)


# --------------------------------------------------------------- 2. more to match on, never less


def test_the_declared_region_adds_axes_and_removes_none(records):
    """The whole no-loosening claim, checked on every real record rather than asserted."""
    checked = 0
    for rec in records:
        if "instrument=" not in (rec.region or ""):
            continue
        before = ra.numeric_only_region(rec.parameters, name="before:%s" % rec.candidate_id)
        after = ra.declare_region_axes(rec.region, name="after:%s" % rec.candidate_id,
                                       extra_numeric=ra._numeric_parameters(rec.parameters))
        assert ra.is_no_looser(before, after), rec.candidate_id
        assert set(before.centre) <= set(after.centre)
        assert ra.added_axes(before, after), rec.candidate_id
        checked += 1
    assert checked == 6, "six of the seven recorded regions are FX regions"


def test_an_added_axis_can_only_remove_a_match(records):
    """A candidate that matched before AND declares the instrument still matches; one on another
    instrument does not. The detector's own intersect rule does the work -- it is not modified."""
    eur = next(r for r in records if r.candidate_id == "Apex_FadeExtreme")
    gbp = next(r for r in records if r.candidate_id == "Apex_VolExpansion")
    eur_after = ra.declare_region_axes(eur.region, name="after:eur",
                                       extra_numeric=ra._numeric_parameters(eur.parameters))
    gbp_after = ra.declare_region_axes(gbp.region, name="after:gbp",
                                       extra_numeric=ra._numeric_parameters(gbp.parameters))
    same_book = ra.declare_region_axes(eur.region, name="after:eur-copy",
                                       extra_numeric=ra._numeric_parameters(eur.parameters))
    assert eur_after.intersects(same_book)                       # the same book still matches
    assert not eur_after.intersects(gbp_after)                   # another instrument does not


def test_the_detector_module_is_not_modified():
    """The fix gives the detector more to match on; it does not touch the detector."""
    assert rd.ParameterRegion.intersects.__module__ == "mql5bots.loop.repeat_detector"
    assert rd.region_from_declared_buckets.__module__ == "mql5bots.loop.repeat_detector"
    # region_axis must not have rebound anything on the detector module.
    assert not hasattr(rd, "AXIS_TABLE")
    assert not hasattr(rd, "INSTRUMENT_AXES")
    assert not hasattr(rd, "declare_region_axes")


# --------------------------------------------------------------- 3. the before and the after


def test_before_the_landed_join_refuses_six_of_the_seven_regions(demonstration):
    before = demonstration["before_the_landed_join"]
    assert demonstration["records_in_the_ledger"] == 7
    assert demonstration["records_declaring_an_instrument"] == 6
    assert before["refused_as_InvalidRegion"] == 6
    assert before["expressible"] == 0
    assert before["instrument_in_the_key"] is False


def test_after_every_region_expresses_with_the_instrument_in_the_key(demonstration):
    after = demonstration["after_the_declared_axes"]
    assert after["expressible"] == 6
    assert after["refused"] == 0
    assert after["instrument_in_the_key"] == 6


def test_the_instrument_blind_collision_is_measured_and_closed(demonstration):
    collision = demonstration["the_instrument_blind_collision"]
    assert collision["before_same_region"] is True, (
        "the landed construction must be measured as unable to tell EURUSD from GBPJPY")
    assert collision["after_same_region"] is False, (
        "with the declared instrument axis the two books must be different regions")
    assert collision["no_looser"] is True
    assert "instrument" in collision["added_to_match_on"]
    assert collision["before_axes_first"] == collision["before_axes_second"]


# --------------------------------------------------------------- 4. the cross-instrument repeat


def test_a_cross_instrument_repeat_is_caught_now_and_was_not_before(demonstration):
    spread = demonstration["the_cross_instrument_repeat"]
    assert spread["before"]["region_expressible"] is False
    assert spread["before"]["the_pair_is_in_the_key"] is False
    assert spread["before"]["repeat_caught"] is False
    assert spread["before"]["repeat_of_the_same_pair"] == "admission"
    assert spread["before"]["same_pair_and_other_pair_are_one_region"] is True
    assert spread["after"]["region_expressible"] is True
    assert spread["after"]["the_pair_is_in_the_key"] is True
    assert spread["after"]["repeat_caught"] is True
    assert spread["after"]["repeat_of_the_same_pair"] == "repeat_refused"
    assert spread["after"]["same_pair_and_other_pair_are_one_region"] is False
    assert spread["after"]["book"] == list(ra.SPREAD_PAIR)


def test_a_genuine_cross_instrument_derivation_is_still_admitted(demonstration):
    after = demonstration["the_cross_instrument_repeat"]["after"]
    assert after["genuine_derivation_admitted"] is True
    assert after["genuine_cross_instrument_derivation"] == "admission"
    assert "declared change anchored to" in after["genuine_derivation_reason"]


def test_the_demonstration_is_reproducible():
    first = ra.before_after_demonstration()
    second = ra.before_after_demonstration()
    assert json.dumps(first, sort_keys=True, default=str) == json.dumps(second, sort_keys=True,
                                                                       default=str)


def test_the_axis_table_is_auditable():
    """Every declaration names the record field it came from, so it can be checked, not trusted."""
    for declaration in ra.DECLARED_AXES:
        assert declaration.source, declaration.name
        assert declaration.declared_at == ra.DECLARED_AT
    assert ra.AXIS_KIND_CATEGORICAL in {a.kind for a in ra.DECLARED_AXES}
    assert ra.AXIS_KIND_NUMERIC in {a.kind for a in ra.DECLARED_AXES}
