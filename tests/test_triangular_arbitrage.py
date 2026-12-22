"""Triangular arbitrage: the relation must hold, and a boundary artefact is not an opportunity.

The candidate is real: GBPJPY must equal GBPUSD * USDJPY, so a deviation beyond cost is a
risk-free round trip. What this suite protects is the harder discipline -- an apparent
deviation stamped at the session boundary is a timestamp mismatch between series, not a price
anyone could have crossed, and reporting it as an opportunity would manufacture exactly the
kind of false positive this programme exists to refuse.
"""
import os
import sys
import time

import pytest

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (_REPO, os.path.join(_REPO, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from mql5bots.shape import triangular as tri  # noqa: E402

_HIST = os.path.expanduser(
    "~/Library/Application Support/net.metaquotes.wine.metatrader5/drive_c/"
    "Program Files/MetaTrader 5/bases/MetaQuotes-Demo/history")
_BAND = {"GBPUSD": (0.5, 2.0), "USDJPY": (40.0, 400.0), "GBPJPY": (40.0, 400.0)}


# ------------------------------------------------------------------ alignment and residual

def test_alignment_keeps_only_timestamps_all_three_series_share():
    a = {1: 1.0, 2: 1.0, 3: 1.0}
    b = {2: 1.0, 3: 1.0, 4: 1.0}
    c = {3: 1.0, 4: 1.0, 5: 1.0}
    assert tri.align_m1({"a": a, "b": b, "c": c}) == [3]


def test_a_perfect_triangle_has_zero_residual():
    a = {1: 1.2500}
    b = {1: 150.00}
    c = {1: 1.2500 * 150.00}
    out = tri.residual_bps(a, b, c, [1])
    assert out == [(1, 0.0)]


def test_a_known_deviation_reads_as_its_own_basis_points():
    a = {1: 1.2500}
    b = {1: 150.00}
    implied = 1.2500 * 150.00
    c = {1: implied * 1.0010}                      # 10 bps rich
    out = tri.residual_bps(a, b, c, [1])
    assert out[0][0] == 1
    assert out[0][1] == pytest.approx(10.0, abs=1e-6)


def test_a_residual_is_signed_so_a_cheap_cross_is_visible():
    a = {1: 1.2500}
    b = {1: 150.00}
    implied = 1.2500 * 150.00
    c = {1: implied * 0.9990}                      # 10 bps cheap
    assert tri.residual_bps(a, b, c, [1])[0][1] == pytest.approx(-10.0, abs=1e-6)


# ------------------------------------------------------------------ the boundary rule

def test_a_bar_stamped_at_midnight_is_a_boundary_artefact():
    """At 00:00 one series carries the new day's open and another the previous close."""
    midnight = 1705276800                          # 2024-01-15 00:00:00 UTC
    assert time.gmtime(midnight)[3:5] == (0, 0)
    assert tri.classify_bar(midnight) == tri.BOUNDARY


def test_an_intraday_bar_is_classified_tradeable():
    intraday = 1705276800 + 12 * 3600 + 30 * 60    # 12:30 UTC
    assert tri.classify_bar(intraday) == tri.TRADEABLE


# ------------------------------------------------------------------ the gate

def _eval(rows, cost_bps=tri.COST_BPS_PER_ROUND_TRIP):
    return tri.evaluate(rows, cost_bps=cost_bps)


def test_a_book_whose_only_exceedances_are_midnight_is_NOT_viable():
    """The measured shape: 23 of 373,016 exceed cost and every one is at 00:00."""
    midnight = 1705276800
    rows = [(midnight, 170.5), (midnight + 86400, -133.6), (midnight + 3600, 0.1)]
    out = _eval(rows)
    assert out["status"] == "MEASURED"
    assert out["exceedances"] == 2
    assert out["tradeable_exceedances"] == 0, out
    assert out["viable"] is False
    assert "BOUNDARY" in out["why"].upper()


def test_a_genuine_intraday_exceedance_is_counted_as_tradeable():
    noon = 1705276800 + 12 * 3600
    out = _eval([(noon, 60.0), (noon + 60, 0.2)])
    assert out["tradeable_exceedances"] == 1, out
    assert out["boundary_flagged"] == 0


def test_the_median_is_reported_and_drives_the_verdict():
    midnight = 1705276800
    rows = [(midnight + i * 60, 0.1) for i in range(100)]
    out = _eval(rows)
    assert out["median_bps"] == pytest.approx(0.1, abs=1e-9)
    assert out["cost_bps"] == tri.COST_BPS_PER_ROUND_TRIP
    assert out["shortfall_x"] == pytest.approx(tri.COST_BPS_PER_ROUND_TRIP / 0.1, rel=1e-6)


def test_an_empty_book_is_NOT_MEASURED_never_zero():
    out = _eval([])
    assert out["status"] == "NOT_MEASURED"
    assert out["median_bps"] is None
    assert out["viable"] is None, "an absence must not read as a verdict"
    assert out["shortfall_x"] is None


def test_a_cost_below_the_median_marks_the_book_viable():
    """The comparator must be able to say yes, or the test above proves nothing."""
    noon = 1705276800 + 12 * 3600
    rows = [(noon + i * 60, 60.0) for i in range(50)]
    out = _eval(rows, cost_bps=10.0)
    assert out["median_bps"] == pytest.approx(60.0)
    assert out["viable"] is True
    assert out["tradeable_exceedances"] == 50


# ------------------------------------------------------------------ the measured history

def _load(sym, year):
    from mql5bots.respec.session_break import parse_hcc_m1
    p = os.path.join(_HIST, sym, "%d.hcc" % year)
    if not os.path.exists(p):
        return None
    return {r[0]: r[4] for r in parse_hcc_m1(p, price_range=_BAND[sym])}


def test_the_measured_2024_triangle_reproduces_and_every_exceedance_is_midnight():
    a, b, c = (_load(s, 2024) for s in ("GBPUSD", "USDJPY", "GBPJPY"))
    if not all(x for x in (a, b, c)):
        pytest.skip("the three M1 series are not all on this host")
    ts = tri.align_m1({"a": a, "b": b, "c": c})
    assert len(ts) > 300000, "aligned bars: %d" % len(ts)
    rows = tri.residual_bps(a, b, c, ts)
    out = tri.evaluate(rows)
    assert out["status"] == "MEASURED"
    assert out["median_bps"] == pytest.approx(-0.167, abs=0.05), out["median_bps"]
    assert out["exceedances"] == 23, out["exceedances"]
    assert out["tradeable_exceedances"] == 0, (
        "%d of the %d cost-exceeding bars are TRADEABLE -- that would be a real finding and the "
        "record must change" % (out["tradeable_exceedances"], out["exceedances"]))
    assert out["viable"] is False


# ------------------------------------------------------------------ PERSISTENCE
# Comprehensive testing found the gap: `evaluate` counted a cost-exceeding bar as tradeable
# without asking whether the deviation survives long enough to fill. Both apparent
# opportunities in six years lasted ONE bar and reverted to ~0 on the next:
#   2022-10-24 02:37 -1.23   02:38 -80.86   02:39 -20.73
#   2023-07-28 06:27 -0.07   06:28 +47.83   06:29  +0.15
# A one-bar deviation is a close-timestamp mismatch between the three series, not a spread you
# could have crossed. `viable` must require a run, not a bar.

def test_a_single_bar_exceedance_is_not_a_persistent_opportunity():
    noon = 1705276800 + 12 * 3600
    rows = [(noon, 60.0), (noon + 60, 0.1), (noon + 120, 0.1)]
    out = _eval(rows, cost_bps=10.0)
    assert out["tradeable_exceedances"] == 1
    assert out["longest_run_bars"] == 1, out
    assert out["persistent_runs"] == 0, out


def test_a_run_of_three_bars_counts_as_one_persistent_opportunity():
    noon = 1705276800 + 12 * 3600
    rows = [(noon + i * 60, 60.0) for i in range(3)] + [(noon + 180, 0.1)]
    out = _eval(rows, cost_bps=10.0)
    assert out["longest_run_bars"] == 3
    assert out["persistent_runs"] == 1


def test_a_midnight_bar_breaks_a_run_because_it_is_not_tradeable():
    midnight = 1705276800
    noon_prev = midnight - 60
    noon_next = midnight + 60
    rows = [(noon_prev, 60.0), (midnight, 90.0), (noon_next, 60.0)]
    out = _eval(rows, cost_bps=10.0)
    assert out["tradeable_exceedances"] == 2, out
    assert out["longest_run_bars"] == 1, "a boundary bar must break the run"
    assert out["persistent_runs"] == 0


def test_viable_requires_a_persistent_run_not_a_single_bar():
    noon = 1705276800 + 12 * 3600
    single = [(noon, 60.0)] + [(noon + 60 * i, 0.1) for i in range(1, 20)]
    assert _eval(single, cost_bps=10.0)["viable"] is False
    run = [(noon + 60 * i, 60.0) for i in range(5)]
    assert _eval(run, cost_bps=10.0)["viable"] is True


def test_the_measured_years_have_no_persistent_opportunity():
    """Six years, 2.15M bars. If a run ever appears here it is a real finding and this must fail."""
    found = []
    for year in (2021, 2022, 2023, 2024, 2025, 2026):
        a, b, c = (_load(s, year) for s in ("GBPUSD", "USDJPY", "GBPJPY"))
        if not all(x for x in (a, b, c)):
            continue
        ts = tri.align_m1({"a": a, "b": b, "c": c})
        out = tri.evaluate(tri.residual_bps(a, b, c, ts))
        if out["persistent_runs"]:
            found.append((year, out["persistent_runs"], out["longest_run_bars"]))
    assert not found, "persistent triangular opportunities found: %s" % found
