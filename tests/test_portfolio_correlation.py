"""WAVE_PORTFOLIO unit P1 -- the correlation structure of the candidate return series.

WHAT THIS PINS, and why each one is a defect this programme has already paid for:

1. THE COMMON WINDOW IS THE INTERSECTION OF EVERY CANDIDATE'S OWN SPAN, and it is STATED. The
   programme has found the "two series measured over different windows" defect four times; a
   correlation computed on a silently-unequal axis would be the fifth. ``common_window`` returns the
   intersection, and ``build_matrix`` records it together with the candidate that BINDS each end.
2. EVERY PAIR CARRIES ITS OWN OVERLAP SIZE, so a reader can see how much of the window the pair
   actually shares. ``overlap_n`` is never omitted, even for a pair that is NOT MEASURED.
3. A PAIR THAT CANNOT BE COMPUTED IS ``NOT MEASURED`` WITH THE REASON -- never dropped, and never
   filled with zero. Zero is a number and would read as "uncorrelated", which is the opposite of
   "unmeasured". A constant series (zero variance) is the trap case: Pearson is undefined there, and
   a ``0.0`` would enter the matrix as perfect diversification.
4. EVERY PAIR THAT GOES IN COMES OUT. ``n_pairs_expected`` is ``n*(n-1)//2`` and ``pairs`` holds
   exactly that many entries, so a silently-dropped candidate is a test failure rather than a
   shorter table.
5. THE VERDICT IS DERIVED, NOT ASSERTED. If every measured pair is at or above the floor the record
   says so in as many words -- that answers the whole wave without a portfolio, and it is a complete
   result. A low correlation measured on a SPARSE overlap is flagged as attenuation, because a
   near-empty intersection produces a small number mechanically and calling that "hedging" is how a
   sampling artefact becomes a finding.

The synthetic cases use hand-computable series so the expected correlation is arithmetic, not a
number this unit measured once and pinned.
"""
from __future__ import annotations

import datetime as _dt
import math

import pytest

from tools.portfolio_correlation import (CORRELATION_FLOOR, MIN_OVERLAP, CandidateSeries,
                                         build_matrix, common_window, pair_correlation,
                                         verdict_of)


def _daily(start: str, n: int) -> list:
    """``n`` consecutive ISO dates from ``start`` -- a plain calendar axis, no exchange calendar."""
    d0 = _dt.date.fromisoformat(start)
    return [(d0 + _dt.timedelta(days=i)).isoformat() for i in range(n)]


def _cand(cid: str, dates, returns, family: str = "synthetic") -> CandidateSeries:
    return CandidateSeries(candidate_id=cid, family=family, dates=list(dates),
                           returns=list(returns), source="test", label="MEASURED")


# --------------------------------------------------------------------------- 1. the common window

def test_common_window_is_the_intersection_of_every_candidates_span():
    a = _cand("a", _daily("2020-01-01", 10), [0.01] * 10)
    b = _cand("b", _daily("2020-01-06", 10), [0.02] * 10)
    start, end = common_window([a, b])
    assert (start, end) == ("2020-01-06", "2020-01-10")


def test_common_window_ignores_a_candidate_with_no_observations():
    a = _cand("a", _daily("2020-01-01", 10), [0.01] * 10)
    b = _cand("b", _daily("2020-01-06", 10), [0.02] * 10)
    empty = _cand("c", [], [])
    start, end = common_window([a, b, empty])
    assert (start, end) == ("2020-01-06", "2020-01-10")


def test_common_window_is_none_when_no_candidate_has_any_observation():
    assert common_window([_cand("c", [], [])]) == (None, None)


# ------------------------------------------------------------------- 2. the pair uses that window

def test_pair_correlation_uses_only_the_common_window():
    # Inside the window the two series move together exactly; OUTSIDE it they move in opposite
    # directions. A correlation of -1.0 -- or of anything below 1.0 -- means the window was ignored.
    n = MIN_OVERLAP + 20
    dates = _daily("2020-01-01", n)
    a = [0.01 * (i + 1) for i in range(n)]
    b = [(-0.01 * (i + 1)) if i < 20 else (0.02 * (i + 1)) for i in range(n)]
    cand_a = _cand("a", dates, a)
    cand_b = _cand("b", dates, b)
    window = (dates[20], dates[-1])
    out = pair_correlation(cand_a, cand_b, window)
    assert out["status"] == "MEASURED"
    assert out["overlap_n"] == MIN_OVERLAP
    assert out["correlation"] == pytest.approx(1.0, abs=1e-12)
    assert (out["overlap_start"], out["overlap_end"]) == (dates[20], dates[-1])


def test_pair_correlation_reproduces_perfect_and_inverse_relationships():
    n = MIN_OVERLAP + 10
    dates = _daily("2021-01-01", n)
    base = [math.sin(i / 3.0) for i in range(n)]
    a = _cand("a", dates, base)
    same = _cand("b", dates, [3.0 * x for x in base])          # scale-invariant: still +1
    inverse = _cand("c", dates, [-2.0 * x for x in base])      # exact mirror: -1
    window = (dates[0], dates[-1])
    assert pair_correlation(a, same, window)["correlation"] == pytest.approx(1.0, abs=1e-12)
    assert pair_correlation(a, inverse, window)["correlation"] == pytest.approx(-1.0, abs=1e-12)


# ------------------------------------------------- 3. NOT MEASURED, with the reason, never zero

def test_a_sparse_overlap_is_not_measured_and_still_reports_its_overlap_size():
    a = _cand("a", _daily("2020-01-01", 10), [0.01] * 10)
    b = _cand("b", _daily("2020-01-08", 3), [0.02, 0.03, 0.04])
    window = common_window([a, b])
    out = pair_correlation(a, b, window)
    assert out["status"] == "NOT MEASURED"
    assert out["correlation"] is None                     # None, NOT 0.0
    assert out["overlap_n"] == 3                          # the size is still stated
    assert "MIN_OVERLAP" in out["reason"] or "overlap" in out["reason"].lower()
    assert MIN_OVERLAP > 3


def test_a_constant_series_is_not_measured_never_zero():
    dates = _daily("2020-01-01", MIN_OVERLAP + 10)
    a = _cand("a", dates, [0.01 * ((i % 3) - 1) for i in range(len(dates))])
    flat = _cand("flat", dates, [0.0] * len(dates))
    out = pair_correlation(a, flat, (dates[0], dates[-1]))
    assert out["status"] == "NOT MEASURED"
    assert out["correlation"] is None
    assert "variance" in out["reason"]


def test_a_candidate_with_no_series_makes_every_one_of_its_pairs_not_measured():
    dates = _daily("2020-01-01", MIN_OVERLAP + 50)
    a = _cand("a", dates, [0.01 * ((i % 5) - 2) for i in range(len(dates))])
    b = _cand("b", dates, [0.02 * ((i % 7) - 3) for i in range(len(dates))])
    m = build_matrix([a, b], window=(dates[0], dates[-1]))
    absent = pair_correlation(a, _cand("gone", [], [], family="dcc"), (dates[0], dates[-1]))
    assert absent["status"] == "NOT MEASURED"
    assert absent["correlation"] is None
    assert "no return series" in absent["reason"].lower()
    assert m["n_pairs_expected"] == 1


def test_a_pair_within_the_minimum_overlap_boundary_is_measured():
    n = MIN_OVERLAP
    dates = _daily("2020-01-01", n)
    a = _cand("a", dates, [0.01 * ((i % 4) - 1.5) for i in range(n)])
    b = _cand("b", dates, [0.02 * ((i % 4) - 1.5) for i in range(n)])
    out = pair_correlation(a, b, (dates[0], dates[-1]))
    assert out["overlap_n"] == MIN_OVERLAP
    assert out["status"] == "MEASURED"
    assert out["correlation"] == pytest.approx(1.0, abs=1e-12)


# ---------------------------------------------------------------- 4. every pair that goes in comes out

def test_the_matrix_holds_exactly_every_pair_including_the_unmeasurable_ones():
    dates = _daily("2020-01-01", MIN_OVERLAP + 20)
    a = _cand("a", dates, [0.01 * ((i % 5) - 2) for i in range(len(dates))])
    b = _cand("b", dates, [0.02 * ((i % 3) - 1) for i in range(len(dates))])
    flat = _cand("flat", dates, [0.0] * len(dates))
    m = build_matrix([a, b, flat])
    assert m["n_pairs_expected"] == 3
    assert len(m["pairs"]) == 3
    keys = {tuple(sorted((p["a"], p["b"]))) for p in m["pairs"]}
    assert keys == {("a", "b"), ("a", "flat"), ("b", "flat")}
    assert all("overlap_n" in p for p in m["pairs"])
    status = {tuple(sorted((p["a"], p["b"]))): p["status"] for p in m["pairs"]}
    assert status[("a", "flat")] == "NOT MEASURED"
    assert status[("b", "flat")] == "NOT MEASURED"
    assert status[("a", "b")] == "MEASURED"


def test_the_matrix_states_the_window_and_which_candidate_binds_each_end():
    dates_a = _daily("2020-01-01", 200)
    dates_b = _daily("2020-02-01", 200)
    a = _cand("a", dates_a, [0.01 * ((i % 5) - 2) for i in range(len(dates_a))])
    b = _cand("b", dates_b, [0.02 * ((i % 3) - 1) for i in range(len(dates_b))])
    m = build_matrix([a, b])
    assert m["window"]["start"] == "2020-02-01"
    assert m["window"]["end"] == dates_a[-1]
    assert m["window"]["binding_start"] == "b"
    assert m["window"]["binding_end"] == "a"
    assert m["window"]["start"] <= m["window"]["end"]


# ------------------------------------------------------------------------------ 5. the verdict

def _pair(cid_a, cid_b, value, overlap_n=1000, share=1.0):
    return {"a": cid_a, "b": cid_b, "status": "MEASURED", "correlation": value,
            "overlap_n": overlap_n, "overlap_start": "2020-01-01", "overlap_end": "2026-01-01",
            "shorter_n": overlap_n, "overlap_share_of_shorter": share, "reason": None}


def test_verdict_states_plainly_that_no_diversification_exists_above_the_floor():
    pairs = [_pair("a", "b", 0.91), _pair("a", "c", 0.86), _pair("b", "c", 0.94)]
    v = verdict_of(pairs)
    assert v["diversification_exists"] is False
    assert v["pairs_below_floor"] == 0
    assert v["share_above_floor"] == 1.0
    assert "no diversification" in v["statement"].lower()
    assert v["lowest_pair"]["correlation"] == pytest.approx(0.86)


def test_verdict_is_not_measured_rather_than_none_when_nothing_could_be_computed():
    v = verdict_of([{"a": "a", "b": "b", "status": "NOT MEASURED", "correlation": None,
                     "overlap_n": 4, "shorter_n": 4, "overlap_share_of_shorter": None,
                     "overlap_start": None, "overlap_end": None, "reason": "too short"}])
    assert v["diversification_exists"] is None
    assert v["pairs_measured"] == 0
    assert "not measured" in v["statement"].lower()


def test_verdict_flags_a_low_correlation_on_a_sparse_overlap_as_attenuation():
    pairs = [_pair("a", "b", 0.95, 2000, 1.0),
             _pair("a", "c", 0.05, 80, 0.08)]          # 80 co-active days out of ~1000
    v = verdict_of(pairs)
    assert v["diversification_exists"] is True
    flagged = [p for p in v["pairs_below_floor_detail"]
               if p["attenuation_suspected"]]
    assert [tuple(sorted((p["a"], p["b"]))) for p in flagged] == [("a", "c")]
    assert "attenuat" in v["statement"].lower()


def test_verdict_names_the_binding_floor_and_counts_every_pair():
    pairs = [_pair("a", "b", 0.2), _pair("a", "c", 0.99)]
    v = verdict_of(pairs)
    assert v["floor"] == CORRELATION_FLOOR
    assert v["pairs_measured"] == 2
    assert v["n_pairs"] == 2
    assert v["below_floor_pairs"] == [("a", "b")]


def test_mt5_dot_dates_align_with_iso_dates_on_the_same_session():
    """An MT5 report writes '2020-01-02' as '2020.01.02'. String-keyed matching would report ZERO
    overlap for every bot-to-book pair -- an artefact of the date FORMAT, reported as an absence."""
    iso = _daily("2020-01-01", MIN_OVERLAP + 5)
    dotted = [d.replace("-", ".") for d in iso]
    returns = [0.01 * ((i % 5) - 2) for i in range(len(iso))]
    a = _cand("iso", iso, returns)
    b = _cand("mt5", dotted, returns)
    out = pair_correlation(a, b, (iso[0], iso[-1]))
    assert out["overlap_n"] == len(iso)          # NOT 0
    assert out["status"] == "MEASURED"
    assert out["correlation"] == pytest.approx(1.0, abs=1e-12)


def test_a_pair_that_covers_less_than_half_of_the_longer_series_is_flagged_attenuated():
    """A sparse series (a bot active on 300 dates) against a daily book of 3,000 sessions covers
    only 10% of the longer series. That is attenuation even though it is 100% of the shorter one."""
    dates = _daily("2020-01-01", 3000)
    book = _cand("book", dates, [0.001 * ((i % 7) - 3) for i in range(3000)])
    active = dates[::10]                          # 300 co-active dates
    bot = _cand("bot", active, [0.001 * ((i % 7) - 3) for i in range(len(active))])
    out = pair_correlation(book, bot, (dates[0], dates[-1]))
    assert out["overlap_n"] == 300
    assert out["overlap_share_of_shorter"] == pytest.approx(1.0, abs=1e-12)
    assert out["overlap_share_of_longer"] == pytest.approx(0.1, abs=1e-12)
    v = verdict_of([out])
    assert v["pairs_below_floor_detail"][0]["attenuation_suspected"] is True


def test_verdict_names_pairs_that_are_one_series_on_the_window():
    """A correlation at 0.9999 means two registrations are the SAME book on this window: they add no
    diversification relative to each other, and the record must say so rather than counting them as
    two independent members."""
    pairs = [_pair("a", "b", 0.99999), _pair("a", "c", 0.30)]
    v = verdict_of(pairs)
    assert [tuple(sorted((d["a"], d["b"]))) for d in v["identical_pairs"]] == [("a", "b")]
    assert "same series" in v["statement"].lower()


def test_the_record_carries_the_window_the_overlaps_the_family_structure_and_the_verdict():
    """The deliverable's shape: a stated window, a row per candidate, a row per pair with its overlap,
    the family structure, and a verdict. A record missing any of these cannot answer the question."""
    n = MIN_OVERLAP + 40
    dates = _daily("2020-01-01", n)
    a = _cand("x", dates, [0.01 * ((i % 5) - 2) for i in range(n)], family="bot")
    b = _cand("y", dates, [0.02 * ((i % 3) - 1) for i in range(n)], family="book")
    c = _cand("z", dates, [0.03 * ((i % 9) - 4) for i in range(n)], family="book")
    from tools.portfolio_correlation import build_record
    record = build_record([a, b, c], not_measured=[{"candidate_id": "gone", "family": "bot",
                                                    "reason": "no series"}])
    assert record["common_window"]["start"] == dates[0]
    assert record["common_window"]["end"] == dates[-1]
    assert len(record["matrix"]["pairs"]) == 3
    assert all(p["overlap_n"] for p in record["matrix"]["pairs"])
    assert record["matrix"]["verdict"]["pairs_measured"] == 3
    assert len(record["matrix"]["candidates"]) == 3
    assert {frozenset(s["families"]) for s in record["structure_by_family"]} == {
        frozenset(("bot", "book")), frozenset(("book", "book"))}
    assert record["candidates_not_measured"][0]["candidate_id"] == "gone"
    assert "zero_filled_sensitivity" in record


def test_an_identical_pair_reports_the_largest_difference_not_just_a_rounded_one():
    """0.99999 could be a coincidence. `max_absolute_difference` is what lets the record say these two
    registrations are ONE series rather than two that happen to line up to four decimals."""
    n = MIN_OVERLAP + 5
    dates = _daily("2020-01-01", n)
    series = [0.01 * math.sin(i / 2.0) for i in range(n)]
    a = _cand("a", dates, series)
    b = _cand("b", dates, list(series))
    out = pair_correlation(a, b, (dates[0], dates[-1]))
    assert out["max_absolute_difference"] == 0.0
    assert out["differing_sessions"] == 0
    near = _cand("c", dates, [x + 1e-9 for x in series])
    near_out = pair_correlation(a, near, (dates[0], dates[-1]))
    assert near_out["max_absolute_difference"] == pytest.approx(1e-9, abs=1e-15)
    assert near_out["differing_sessions"] == n


def test_the_tool_has_exactly_one_write_and_it_is_its_own_record():
    """`records under out/ are immutable against the suite` is a checked claim, not a promise: the
    module carries ONE write site and it aims at this unit's own record."""
    import inspect
    import tools.portfolio_correlation as pc
    source = inspect.getsource(pc)
    assert source.count("json.dump(") == 1
    assert "json.dump(" in inspect.getsource(pc.write_record)
    assert pc.RECORD_PATH.endswith("out/wave_portfolio/P1.json")


def test_the_attenuation_share_does_not_decide_the_verdict():
    """The floor alone decides `diversification_exists`; the attenuation flag is a caveat on a low
    pair, so widening that diagnostic can never turn "no diversification" into "diversification"."""
    above = [_pair("a", "b", 0.95, 1000, 0.02)]      # sparse, but ABOVE the floor
    below = [_pair("a", "b", 0.10, 1000, 0.02)]
    assert verdict_of(above)["diversification_exists"] is False
    assert verdict_of(above)["pairs_below_floor_detail"] == []
    assert verdict_of(below)["diversification_exists"] is True


def test_the_tool_imports_under_a_module_name_never_registered_in_sys_modules():
    """`tests/test_tools_standalone.py` execs every tool under the throwaway name `standalone_probe`.
    Under `from __future__ import annotations`, Python 3.9's dataclass machinery then looks the class's
    module up in sys.modules, finds None and raises AttributeError at import -- the tool runs fine as a
    script and fails the guard. This pins the import path the guard actually uses."""
    import importlib.util
    import os
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(root, "tools", "portfolio_correlation.py")
    spec = importlib.util.spec_from_file_location("standalone_probe_p1", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.MIN_OVERLAP == MIN_OVERLAP
    assert module.CORRELATION_FLOOR == CORRELATION_FLOOR
