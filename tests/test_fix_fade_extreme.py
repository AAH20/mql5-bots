"""TDD contract for F1 — the re-spec of ``Apex_FadeExtreme`` (WAVE_FIX unit F1).

WHAT THIS PINS
--------------
1. The **measurement fix**: a trade the tester boundary closed (``end of test``) is CARRIED and is
   excluded from the realised book; the frozen parser is reused, never rebuilt.
2. The **join**: the entry features are read off the last CLOSED bar before the fill, never the
   entry bar, so there is no look-ahead.
3. The **cost convention**: the measured mean (22.185 bps of traded notional per position change,
   x2 for a round trip), NOT the flat 5 bps - and NOT MEASURED when the notional is unknown.
4. The **protocol**: the rule is frozen before the TEST window is read, through the frozen
   ``ReSpec`` contract, whose ``verdict()`` is derived.

Hermetic tests build their own bytes and bars; the two ``integration`` tests read the real corpus
and the terminal's real ``.hcc`` history, and skip when that history is absent.
"""
from __future__ import annotations

import datetime as _dt
import os
import struct

import pytest

from harness.feature_separation import separation
from harness.fix_contract import NotPreRegistered, ReSpec, WindowOverlap

from mql5bots.respec import fade_extreme as fx


# ------------------------------------------------------------------ constants / protocol

def test_the_windows_do_not_overlap_and_the_contract_accepts_them():
    r = ReSpec(bot_id=fx.BOT_ID, dev=fx.DEV, test=fx.TEST)
    assert r.is_pre_registered() is False
    assert fx.DEV == ("2019-01-01", "2022-12-31")
    assert fx.TEST == ("2023-01-01", "2024-12-31")


def test_an_overlapping_test_window_is_refused():
    with pytest.raises(WindowOverlap):
        ReSpec(bot_id=fx.BOT_ID, dev=("2019-01-01", "2022-12-31"), test=("2022-06-01", "2024-12-31"))


def test_the_test_window_cannot_be_read_before_the_rule_is_frozen():
    r = ReSpec(bot_id=fx.BOT_ID, dev=fx.DEV, test=fx.TEST)
    with pytest.raises(NotPreRegistered):
        r.record_test(total_return=-1.0)
    with pytest.raises(NotPreRegistered):
        r.test_result()


def test_the_cost_is_the_measured_mean_not_the_flat_five_bps():
    assert fx.MEASURED_COST_BPS == pytest.approx(22.185)
    assert fx.FLAT_COST_BPS_SWEPT == pytest.approx(5.0)
    assert fx.MEASURED_COST_BPS > fx.FLAT_COST_BPS_SWEPT
    assert fx.CONTRACT_SIZE == pytest.approx(100_000.0)


# ------------------------------------------------------------------ cost

def _trade(lots=0.10, entry=1.10, pnl=-1.0, entry_time="2024.01.02 14:00:00", year=2024):
    return fx.Trade(year=year, side="buy", lots=lots, exit_time="2024.01.02 16:00:00",
                    exit_price=1.09, profit=pnl, commission=0.0, swap=0.0, comment="sl 1.09",
                    entry_time=entry_time, entry_price=entry)


def test_a_round_trip_charges_two_position_changes():
    t = _trade()
    notional = 0.10 * 100_000.0 * 1.10
    assert t.notional_usd == pytest.approx(notional)
    assert fx.cost_usd(t, round_trip=True) == pytest.approx(notional * 22.185 / 1e4 * 2.0)
    assert fx.cost_usd(t, round_trip=False) == pytest.approx(notional * 22.185 / 1e4)


def test_an_unknown_notional_yields_not_measured_never_zero():
    t = _trade(entry=None)
    assert t.notional_usd is None
    assert fx.cost_usd(t) is None                      # NOT MEASURED, never 0.0


# ------------------------------------------------------------------ the .hcc decoder

def _m1(t, o, h, l, c, tv=10, sp=1):
    return struct.pack("<qddddqiq", t, o, h, l, c, tv, sp, 0)


def _hcc(chunks):
    """Build a minimal .hcc: 228-byte header, 18-byte index, 129-byte chunk headers."""
    index_at = 228
    body_at = index_at + 18 * (len(chunks) + 1)         # leave room for a terminator record
    blob = bytearray(b"\x00" * body_at)
    off = body_at
    for i, records in enumerate(chunks):
        size = 129 + 60 * len(records)
        struct.pack_into("<IIHII", blob, index_at + 18 * i, i, 0, 0, size, off)
        chunk = bytearray(b"\x00" * 129)
        struct.pack_into("<H", chunk, 0, 129)
        blob[off:off + 129] = chunk
        for j, rec in enumerate(records):
            blob[off + 129 + 60 * j: off + 129 + 60 * (j + 1)] = rec
        off += size
    return bytes(blob)


def test_the_hcc_decoder_reads_bars_and_drops_the_daily_summary(tmp_path):
    t0 = 1_704_153_600                                # 2024-01-02 00:00:00 UTC
    summary = _m1(t0, 1.10, 1.11, 1.09, 1.10, tv=999_999)     # the day's total, dropped
    bars = [_m1(t0, 1.10, 1.101, 1.099, 1.1005, tv=11),
            _m1(t0 + 60, 1.1005, 1.1015, 1.1000, 1.1010, tv=12),
            _m1(t0 + 120, 1.1010, 1.1020, 1.1005, 1.1015, tv=13)]
    p = tmp_path / "2024.hcc"
    p.write_bytes(_hcc([[summary] + bars]))
    out = fx.read_hcc(str(p))
    assert len(out) == 3                               # the summary is gone
    assert [r[0] for r in out] == [t0, t0 + 60, t0 + 120]
    assert out[0][1] == pytest.approx(1.10)            # open
    assert out[0][5] == 11                             # tick volume


def test_a_chunk_whose_body_is_not_a_whole_number_of_records_is_skipped(tmp_path):
    t0 = 1_704_153_600
    blob = bytearray(_hcc([[_m1(t0, 1.1, 1.11, 1.09, 1.1)]]))
    # corrupt the chunk size so body % 60 != 0 -> the chunk must be SKIPPED, not guessed
    idx = 228
    _i, _u, _f, size, off = struct.unpack_from("<IIHII", blob, idx)
    struct.pack_into("<IIHII", blob, idx, _i, _u, _f, size + 7, off)
    p = tmp_path / "bad.hcc"
    p.write_bytes(bytes(blob))
    assert fx.read_hcc(str(p)) == []


def test_a_missing_history_file_raises_rather_than_truncating(tmp_path):
    with pytest.raises(FileNotFoundError):
        fx.load_h1_bars(years=(1999,), hcc_dir=str(tmp_path))


# ------------------------------------------------------------------ features

def _bars(n, start=1.10, step=0.0001):
    out = []
    t0 = 1_546_488_000
    for i in range(n):
        c = start + step * i
        out.append(fx.Bar(time=t0 + i * 3600, open=c, high=c + 0.0004, low=c - 0.0004,
                          close=c, tick_volume=100.0))
    return out


def test_features_use_the_last_closed_bar_and_not_the_entry_bar():
    bars = _bars(260)
    pos = 220
    entry_dt = _dt.datetime.fromtimestamp(bars[pos].time, _dt.timezone.utc)
    t = fx.Trade(year=2024, side="buy", lots=0.1, exit_time="x", exit_price=1.0,
                 profit=-1.0, commission=0.0, swap=0.0, comment="sl 1.0",
                 entry_time=entry_dt.strftime("%Y.%m.%d %H:%M:%S"),
                 entry_price=bars[pos].close, stop_price=bars[pos].close - 0.001)
    f = fx.features_for_trade(t, bars)
    assert f is not None
    # the hour is the ENTRY bar's hour...
    assert f["hour"] == float(entry_dt.hour)
    # ...but the signal statistics are the SIGNAL bar's (pos-1), never the entry bar's.
    atr = fx._atr(bars, pos - 1, fx.LOOKBACK)
    assert f["offset_atr"] == pytest.approx((t.entry_price - bars[pos - 1].close) / atr)
    assert f["atr_pct"] == pytest.approx(atr / bars[pos - 1].close)


def test_features_are_not_measured_during_warm_up():
    bars = _bars(50)
    entry_dt = _dt.datetime.fromtimestamp(bars[40].time, _dt.timezone.utc)
    t = fx.Trade(year=2024, side="buy", lots=0.1, exit_time="x", exit_price=1.0, profit=0.0,
                 commission=0.0, swap=0.0, comment="sl", entry_time=entry_dt.strftime(
                     "%Y.%m.%d %H:%M:%S"), entry_price=1.1)
    assert fx.features_for_trade(t, bars) is None      # NOT MEASURED, never a zero


def test_a_trade_with_no_entry_deal_has_no_features():
    t = fx.Trade(year=2024, side="buy", lots=0.1, exit_time="x", exit_price=1.0, profit=0.0,
                 commission=0.0, swap=0.0, comment="sl")
    assert fx.features_for_trade(t, _bars(260)) is None


# ------------------------------------------------------------------ attribution

def test_a_single_class_sample_reports_not_measured():
    feats = [{"x": float(i)} for i in range(10)]
    att = fx.attribute(feats, [True] * 10)
    assert att["n_win"] == 10 and att["n_loss"] == 0
    assert att["separation"]["x"] is None              # NOT MEASURED, never 0.5
    assert att["separating"] == []


def test_a_separating_feature_is_flagged_and_a_noise_feature_is_not():
    feats = [{"sep": float(i), "noise": 1.0} for i in range(20)]
    wins = [i >= 10 for i in range(20)]
    att = fx.attribute(feats, wins)
    assert att["separation"]["sep"] == pytest.approx(1.0)
    assert "sep" in att["separating"]
    assert att["separation"]["noise"] is None          # no variation
    assert "noise" not in att["separating"]


def test_first_entry_per_hour_keeps_one_trade_per_signal_hour():
    a = _trade(entry_time="2024.01.02 14:00:00")
    b = _trade(entry_time="2024.01.02 14:00:20")       # same signal hour -> the EA's churn
    c = _trade(entry_time="2024.01.02 15:00:00")
    assert [t.entry_time for t in fx.first_entry_per_hour([a, b, c])] == \
        ["2024.01.02 14:00:00", "2024.01.02 15:00:00"]


# ------------------------------------------------------------------ the rule / the gate

def test_the_rule_keeps_only_fills_at_or_beyond_the_signal_close():
    feats = [{"offset_atr": -0.4}, {"offset_atr": 0.0}, {"offset_atr": 0.7}]
    trades = [_trade() for _ in feats]
    kept_t, kept_f = fx.apply_respec(trades, feats)
    assert len(kept_t) == 2
    assert [f["offset_atr"] for f in kept_f] == [0.0, 0.7]


def test_window_economics_excludes_carried_deals():
    carried = fx.Trade(year=2024, side="buy", lots=0.1, exit_time="2024.12.31 23:59:00",
                       exit_price=1.10, profit=500.0, commission=0.0, swap=0.0,
                       comment=fx.BOUNDARY_COMMENT, entry_time="2024.01.02 14:00:00",
                       entry_price=1.10)
    real = _trade(pnl=-10.0)
    e = fx.window_economics([carried, real], fx.TEST, bps=0.0)
    assert e["trades"] == 1
    assert e["gross"] == pytest.approx(-10.0)          # the carried +500 is NOT profit


def test_zero_cost_reproduces_the_gross_exactly():
    trades = [_trade(pnl=-10.0), _trade(pnl=4.0)]
    e = fx.window_economics(trades, fx.TEST, bps=0.0)
    assert e["cost"] == pytest.approx(0.0)
    assert e["net"] == pytest.approx(e["gross"]) == pytest.approx(-6.0)


def test_the_gate_needs_all_three_conditions():
    good = {"positive_years": 4, "years_required": 4, "concentration": 0.10, "net": 1.0}
    assert fx.gate_result(good)["gate_passed"] is True
    for broken in (dict(good, positive_years=3),
                   dict(good, concentration=None),        # unmeasured is a refusal
                   dict(good, concentration=1.0),
                   dict(good, net=0.0),
                   dict(good, net=-1.0)):
        assert fx.gate_result(broken)["gate_passed"] is False


def test_years_required_scales_with_the_window():
    dev = {"positive_years": 3, "years_required": 3, "concentration": 0.2, "net": 1.0}
    assert fx.gate_result(dev)["gate_passed"] is True
    test = {"positive_years": 1, "years_required": 2, "concentration": 0.2, "net": 1.0}
    assert fx.gate_result(test)["gate_passed"] is False


# ------------------------------------------------------------------ the record (hermetic)

def _synthetic_book(n=240, split=120):
    """A book whose entry features are synthetic but whose plumbing is real."""
    trades, feats = [], []
    for i in range(n):
        year = 2020 if i < split else 2023
        month = 1 + (i % 11)
        day = 1 + (i % 27)
        t = fx.Trade(year=year, side="buy" if i % 2 else "sell", lots=0.10,
                     exit_time="%d.02.%02d 16:00:00" % (year, month),
                     exit_price=1.09, profit=(1.0 if i % 3 else -2.0), commission=0.0, swap=0.0,
                     comment="sl 1.09",
                     entry_time="%d.%02d.%02d 14:00:00" % (year, month, day),
                     entry_price=1.10, stop_price=1.09)
        trades.append(t)
        feats.append({"offset_atr": (i - n / 2.0) / 10.0, "hour": float(i % 24),
                      "weekday": float(i % 5), "atr_pct": 0.001, "trend200_pct": 0.0,
                      "trend_align": 1.0, "zscore": 0.0,
                      "stop_dist_atr": (i - n / 2.0) / 10.0, "range_atr": 1.0,
                      "side": 1.0, "lots": 0.10})
    return trades, feats


def test_the_size_aware_cost_scan_is_bounded_and_never_invented():
    scan = fx.size_aware_cost_scan(bars=[], trades=[])
    assert isinstance(scan, list)
    for row in scan:                                   # [] when dccsignals is unavailable
        assert set(row) >= {"portfolio_notional", "mean_bps", "round_trip_usd"}
        if row["mean_bps"] is not None:
            assert row["mean_bps"] > 0.0
            assert row["round_trip_usd"] is None or row["round_trip_usd"] > 0.0


def test_the_record_is_pre_registered_before_test_and_the_verdict_is_derived():
    trades, feats = _synthetic_book()
    r = fx.build_respec(trades, feats, bars=[])
    assert r.is_pre_registered() is True
    assert r.attribution is not None and r.attribution.get("separation") is not None
    assert r.params["features_used"] == ["offset_atr"]
    assert r.params["cost_bps"] == pytest.approx(fx.MEASURED_COST_BPS)
    assert r.verdict() in ("fixed", "improved-not-passing", "still-losing")
    # the record's TEST result exists only because the rule was frozen first
    assert r.test_result().gate_passed is not None


def test_the_rule_string_names_the_feature_that_separated():
    trades, feats = _synthetic_book()
    r = fx.build_respec(trades, feats, bars=[])
    assert "offset_atr" in r.rule


# ------------------------------------------------------------------ the real corpus

_REPORTS = fx.REPORT_GLOB
_HAS_REPORTS = bool(__import__("glob").glob(_REPORTS))
_HAS_HISTORY = os.path.isdir(fx.HCC_DIR)


@pytest.mark.integration
@pytest.mark.skipif(not _HAS_REPORTS, reason="the archived reports are not on disk")
def test_the_realised_book_reproduces_the_measured_headline():
    trades, join = fx.load_all_trades()
    assert join["declared_trades"] == 5827
    assert join["exit_deals"] == 5827
    assert join["matched"] / join["exit_deals"] > 0.99
    realised = sum(t.pnl for t in trades if t.realised)
    carried = sum(t.pnl for t in trades if t.carried)
    reported = realised + carried
    assert realised == pytest.approx(-1284.10, abs=0.01)
    assert reported == pytest.approx(-1236.28, abs=0.01)   # the manifest's headline
    years = {}
    for t in trades:
        if t.realised:
            years[t.year] = years.get(t.year, 0.0) + t.pnl
    assert sum(1 for v in years.values() if v > 0.0) == 1  # 1 of 6 positive
    assert years[2024] == pytest.approx(284.99, abs=0.01)


@pytest.mark.integration
@pytest.mark.skipif(not (_HAS_REPORTS and _HAS_HISTORY), reason="the .hcc history is not on disk")
def test_the_real_attribution_and_the_derived_verdict():
    trades, _join = fx.load_all_trades()
    feats, kept, cov = fx.build_dataset(trades)
    assert cov["with_features"] > 5000
    dev = [(f, t) for f, t in zip(feats, kept) if fx.in_window(t, fx.DEV)]
    att = fx.attribute([f for f, _ in dev], [t.pnl > 0.0 for _, t in dev])
    # the two features that separate are the same quantity seen two ways
    assert att["separation"]["offset_atr"] is not None
    assert abs(att["separation"]["offset_atr"] - 0.5) >= 0.10
    assert "offset_atr" in att["separating"]
    # every OTHER named feature is inside the threshold
    for name in ("hour", "weekday", "atr_pct", "trend200_pct", "zscore"):
        auc = att["separation"][name]
        assert auc is None or abs(auc - 0.5) < 0.10, name
    r = fx.build_respec(kept, feats)
    assert r.verdict() == "still-losing"                # the honest, derived outcome
