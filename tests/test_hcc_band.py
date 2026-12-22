"""The hcc timestamp band must reject garbage, never legitimate history."""
import os

import pytest

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ---------------------------------------------------------------------------------------------
# A sanity band must reject GARBAGE, not HISTORY. Measured: `parse_hcc_m1` carried
# `if not (1_451_606_400 < t < 1_893_456_000)` -- a lower bound of 2016-01-01 -- so it returned
# ZERO rows on USDCHF/2015.hcc, which holds 367,506 real bars. Any Python path to the SNB window
# would report its own band as absent data, and the absence would look like a finding.

import sys as _sys
_sys.path.insert(0, os.path.join(_REPO, "src"))

_HIST = os.path.expanduser(
    "~/Library/Application Support/net.metaquotes.wine.metatrader5/drive_c/"
    "Program Files/MetaTrader 5/bases/MetaQuotes-Demo/history")


def test_the_parser_returns_the_2015_bars_it_used_to_discard():
    from mql5bots.respec.session_break import parse_hcc_m1
    p = os.path.join(_HIST, "USDCHF", "2015.hcc")
    if not os.path.exists(p):
        pytest.skip("USDCHF 2015.hcc is not on this host")
    rows = parse_hcc_m1(p)
    assert len(rows) > 300000, "the 2015 file holds ~367,506 bars; got %d" % len(rows)
    years = {int(__import__("time").strftime("%Y", __import__("time").gmtime(r[0]))) for r in rows}
    assert 2015 in years, "no 2015 timestamp survived the band: %s" % sorted(years)[:5]


def test_the_band_still_refuses_garbage():
    """The band exists for a reason: MT5 writes a 1970 epoch placeholder for 'no data'."""
    from mql5bots.respec.session_break import _in_band
    assert not _in_band(0), "the 1970 placeholder must not pass as history"
    assert not _in_band(86400), "1970-01-02 must not pass as history"
    assert _in_band(946684800), "2000-01-01 is real history"

# The reader scans for 60-byte record RUNS, and a second, misaligned run per day also passes the
# band -- so every day was returned TWICE: 735,878 rows for 367,764 unique timestamps, and a bogus
# "00:00" record spanning the whole session (2030.8 pips) instead of the real 694.9-pip 11:56 bar.
# The band is what lets the misaligned run through, so the fix is deduplication at the boundary.

def test_the_reader_does_not_return_a_day_twice():
    from mql5bots.respec.session_break import parse_hcc_m1
    p = os.path.join(_HIST, "USDCHF", "2015.hcc")
    if not os.path.exists(p):
        pytest.skip("USDCHF 2015.hcc is not on this host")
    rows = parse_hcc_m1(p)
    ts = [r[0] for r in rows]
    assert len(ts) == len(set(ts)), "the reader returned %d duplicate timestamps" % (len(ts) - len(set(ts)))
    assert all(ts[i] <= ts[i + 1] for i in range(len(ts) - 1)), "output must be monotonic"


def test_the_snb_bar_measures_694_9_pips_at_11_56():
    """The number T3 measured independently. A misaligned duplicate produces 2030.8 pips at 00:00."""
    import time as _t
    from mql5bots.respec.session_break import parse_hcc_m1
    p = os.path.join(_HIST, "USDCHF", "2015.hcc")
    if not os.path.exists(p):
        pytest.skip("USDCHF 2015.hcc is not on this host")
    rows = parse_hcc_m1(p)
    d15 = [x for x in rows if _t.gmtime(x[0])[:3] == (2015, 1, 15)]
    assert d15, "2015-01-15 parsed to zero bars"
    assert len(d15) < 1500, "2015-01-15 returned %d bars -- a trading day holds ~1188" % len(d15)
    big = max(d15, key=lambda x: x[2] - x[3])
    assert _t.strftime("%H:%M", _t.gmtime(big[0])) == "11:56", _t.strftime("%H:%M", _t.gmtime(big[0]))
    assert abs((big[2] - big[3]) * 10000 - 694.9) < 0.15, (big[2] - big[3]) * 10000

# The docstring promises "never an empty series pretending to be data". A file that EXISTS, holds
# megabytes, and parses to ZERO records breaks that promise: the price band is EURUSD's
# (0.5 .. 2.0), so a JPY pair at ~100-150 is rejected wholesale and the caller receives an empty
# series that reads as "this symbol has no history" instead of "this reader cannot read it".

def test_a_symbol_the_band_cannot_read_raises_instead_of_returning_nothing():
    from mql5bots.respec.session_break import parse_hcc_m1, HccUnreadable
    p = None
    for name in ("GBPJPY", "USDJPY"):
        cand = os.path.join(_HIST, name, "2024.hcc")
        if os.path.exists(cand) and os.path.getsize(cand) > 1_000_000:
            p = cand
            break
    if p is None:
        pytest.skip("no JPY .hcc on this host")
    with pytest.raises(HccUnreadable):
        parse_hcc_m1(p)


def test_a_real_file_still_parses():
    from mql5bots.respec.session_break import parse_hcc_m1
    p = os.path.join(_HIST, "EURUSD", "2024.hcc")
    if not os.path.exists(p):
        pytest.skip("EURUSD 2024.hcc is not on this host")
    assert len(parse_hcc_m1(p)) > 300000


# ---------------------------------------------------------------------------------------------
# The price band is EURUSD's (0.5 .. 2.0). That makes the reader a EURUSD READER: GBPJPY trades
# at ~100-150 and XAUUSD at ~1200-2700, so both parse to ZERO rows on multi-megabyte files. The
# reader now raises HccUnreadable instead of returning [], which is honest but still cannot read
# them. Making the band a declared parameter turns it from a EURUSD tool into an instrument-agnostic
# one, with the default unchanged so no existing caller moves.

def _first_hcc(symbol):
    d = os.path.join(_HIST, symbol)
    if not os.path.isdir(d):
        return None
    for name in ("2024.hcc", "2023.hcc", "2015.hcc"):
        p = os.path.join(d, name)
        if os.path.exists(p) and os.path.getsize(p) > 1_000_000:
            return p
    return None


def test_a_jpy_pair_is_readable_when_its_band_is_declared():
    from mql5bots.respec.session_break import parse_hcc_m1
    p = _first_hcc("GBPJPY")
    if p is None:
        pytest.skip("no GBPJPY .hcc on this host")
    rows = parse_hcc_m1(p, price_range=(40.0, 400.0))
    assert len(rows) > 300000, "GBPJPY parsed to %d rows" % len(rows)
    closes = [r[4] for r in rows]
    assert min(closes) > 40.0 and max(closes) < 400.0, (min(closes), max(closes))


def test_a_gold_series_is_readable_when_its_band_is_declared():
    from mql5bots.respec.session_break import parse_hcc_m1
    p = _first_hcc("XAUUSD")
    if p is None:
        pytest.skip("no XAUUSD .hcc on this host")
    rows = parse_hcc_m1(p, price_range=(400.0, 6000.0))
    assert len(rows) > 300000, "XAUUSD parsed to %d rows" % len(rows)
    closes = [r[4] for r in rows]
    assert min(closes) > 400.0 and max(closes) < 6000.0, (min(closes), max(closes))


def test_a_jpy_file_without_a_band_still_refuses_rather_than_lying():
    """The default must stay EURUSD's band, so an undeclared JPY file keeps raising."""
    from mql5bots.respec.session_break import parse_hcc_m1, HccUnreadable
    p = _first_hcc("GBPJPY")
    if p is None:
        pytest.skip("no GBPJPY .hcc on this host")
    with pytest.raises(HccUnreadable):
        parse_hcc_m1(p)


def test_reading_with_a_declared_band_is_order_and_timestamp_clean():
    from mql5bots.respec.session_break import parse_hcc_m1
    p = _first_hcc("GBPJPY")
    if p is None:
        pytest.skip("no GBPJPY .hcc on this host")
    rows = parse_hcc_m1(p, price_range=(40.0, 400.0))
    ts = [r[0] for r in rows]
    assert len(ts) == len(set(ts)), "%d duplicate timestamps" % (len(ts) - len(set(ts)))
    assert all(ts[i] <= ts[i + 1] for i in range(len(ts) - 1)), "output must be monotonic"
