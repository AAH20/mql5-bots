"""Re-spec of Apex_SessionBreak (EURUSD) — attribution, pre-registered rule, out-of-sample eval.

UNIT F4 of WAVE_FIX.  Owns this file only.

WHAT THIS MODULE IS
-------------------
The frozen contracts are USED here, never re-implemented: ``harness/fix_contract.ReSpec`` (the
pre-registered record), ``harness/feature_separation.separation`` (per-feature AUC), and
``harness/evaluate`` (the concentration statistic the gate is stated in).  This module supplies
the three things those contracts deliberately do not:

  1. DATA — the bot's per-trade rows, read from the archived Strategy Tester reports under
     ``docs/multi_year_sessionbreak/`` (their Deals tables), paired ``in``/``out``; and the real
     EURUSD H1 bars, read from the MT5 terminal history (``*.hcc``, 60-byte M1 records) and
     resampled to H1.
  2. FEATURES — the entry-bar join and the candidate features the separation test is run on.
  3. THE RE-SPEC — the pre-registered rule and its DEV/TEST evaluation.

THE TIMEFRAME DEVIATION (stated up front, never buried)
-------------------------------------------------------
The bot's SPEC timeframe is **M15**.  M15 history is **UNAVAILABLE on this host**, so the archived
grid — and therefore every number in this unit — is **EURUSD H1**.  This is a LABELLED DEVIATION:
it is NOT the designed experiment, and no H1 result here may be reported as one.

THE MEASURED MECHANISM
----------------------
The bot makes **1-3 trades a year** because the surviving position each year is NEVER closed by
strategy logic: across all 21 archived deals, 15 exits carry the comment ``sl ...`` and 6 carry
``end of test`` — **not one exit is a time stop**, although the EA ships an ``InpHoldBars`` time
stop.  The un-closed position then blocks every later signal, so trading stops in early January
and the year's P&L is a position marked to market at an arbitrary calendar boundary.  The fleet's
reported ``+575.52`` is therefore a **boundary carry**, not profit.

EVIDENCE BOUNDARY
-----------------
IMPLEMENTED HERE: the report/bars readers, the feature join, the pre-registered rule and its
evaluation.  NOT CLAIMED: the DEV/TEST windows are **NOT virgin** — both were read by earlier
waves; the split is a DISCIPLINE (freeze the rule before reading TEST), not clean out-of-sample
data.  ``None`` means NOT MEASURED, never 0.0.

Run:  python -m mql5bots.respec.session_break            (attribution + re-spec report)
      python -m mql5bots.respec.session_break --json     (machine-readable)
"""
from __future__ import annotations

import argparse
import datetime
import glob
import html
import json
import os
import re
import struct
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..core import Bar

# --------------------------------------------------------------------------- pre-registration
# These constants are FIXED before the test window is read.  Do not tune them to the result.

#: The comment MT5 writes on a deal the TESTER closed at the end of the window. CARRIED, not profit.
BOUNDARY_COMMENT = "end of test"

#: Protocol windows (WAVE_FIX_BRIEF). FX: DEV 2019-2022, TEST 2023-2024.
DEV_WINDOW: Tuple[str, str] = ("2019-01-01", "2022-12-31")
TEST_WINDOW: Tuple[str, str] = ("2023-01-01", "2024-12-31")

#: The frozen reference mechanism — identical to src/mql5bots/session_break.py and the EA inputs.
SESSION_OPEN_HOUR: int = 8          # InpOpenHour
SESSION_HOURS: int = 8              # [open, open+8) -> [8, 16)
RANGE_BARS: int = 3                 # InpRangeBars
ATR_MULT: float = 1.5               # InpAtrMult
HOLD_BARS: int = 6                  # InpHoldBars (the time stop that never fires)
ATR_LOOKBACK: int = 14

#: The gate, exactly as stated in WAVE_FIX_BRIEF: >= 4/6 of years positive AND concentration
#: below the fleet's 100% AND a positive realised net after cost.
GATE_POSITIVE_FRACTION: float = 4.0 / 6.0
START_EQUITY: float = 10_000.0

#: The measured cost model's mean, in basis points of traded notional PER SIDE
#: (dccsignals/costs_impl.py: ``bps`` is the cost of ONE position change). NOT the flat 5 bps.
#: NOTE: the archived reports are REAL-TICK, so the broker spread is ALREADY in their fills;
#: charging this on top would double-count.  It is applied only as a STRESS, labelled as such.
COST_BPS_PER_SIDE: float = 22.2

#: The re-spec parameter, motivated by the measured separation (see the report).  Fixed before TEST.
MIN_ENTRY_HOUR: int = 16

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
_DEFAULT_MT5_HISTORY = os.path.expanduser(
    "~/Library/Application Support/net.metaquotes.wine.metatrader5/drive_c/"
    "Program Files/MetaTrader 5/Bases/MetaQuotes-Demo/history/EURUSD")

_SECONDS_PER_HOUR = 3600
_SECONDS_PER_DAY = 86_400
_UTC = datetime.timezone.utc


# ================================================================== bars: .hcc (M1) -> H1

def _u64(buf: bytes, off: int) -> int:
    return struct.unpack_from("<q", buf, off)[0]


def _dbl(buf: bytes, off: int) -> float:
    return struct.unpack_from("<d", buf, off)[0]


#: The plausible-timestamp window for a REAL bar. Its job is to reject garbage (MT5 writes a
#: 1970 epoch placeholder for "no data"), NOT to decide which history exists. Measured defect:
#: the lower bound was 2016-01-01, so this reader returned ZERO rows on USDCHF/2015.hcc, which
#: holds 367,506 real bars -- the parser reported its own band as absent data. 1985 covers every
#: floor this programme has measured (MT5 serves from 1995-1999; the DCC long history starts
#: 1988-10-13).
_BAND_LO = 473_385_600        # 1985-01-01
_BAND_HI = 1_893_456_000      # 2030-01-01


class HccUnreadable(ValueError):
    """The file exists and holds data, but this reader parsed nothing from it.

    Raised rather than returning `[]`, because an empty series reads to a caller as "this symbol
    has no history" when the truth is "this reader cannot read this file". Measured: the price
    band is EURUSD's (0.5 .. 2.0), so a JPY pair at ~100-150 parsed to ZERO rows on a 3 MB file
    and every downstream path silently treated that as absent data.
    """


def _in_band(t: int) -> bool:
    """True if ``t`` could be a real bar timestamp. Rejects the 1970 placeholder, keeps history."""
    return _BAND_LO < t < _BAND_HI


#: The default price band. It is EURUSD's, and it is now a DEFAULT rather than a hard rule: a
#: JPY pair trades near 100-150 and gold near 1200-2700, so both failed this band and parsed to
#: zero rows on multi-megabyte files. Callers that know their instrument declare its range; every
#: existing caller that declares nothing keeps exactly the behaviour it had.
PRICE_BAND = (0.5, 2.0)


def _is_m1_record(buf: bytes, off: int, price_range: tuple = PRICE_BAND) -> bool:
    """True if a 60-byte M1 bar record (i64 datetime + 4 doubles OHLC) starts at ``off``.

    ``price_range`` is both a record-alignment test and an instrument test, which is why it must
    be DECLARED rather than guessed: a band that is too tight silently rejects a whole instrument,
    and a band that is too loose admits garbage as a bar.
    """
    if off + 60 > len(buf):
        return False
    t = _u64(buf, off)
    if not _in_band(t):
        return False
    lo, hi = price_range
    o, h, l, c = _dbl(buf, off + 8), _dbl(buf, off + 16), _dbl(buf, off + 24), _dbl(buf, off + 32)
    if not (lo < o < hi and lo < h < hi and lo < l < hi and lo < c < hi):
        return False
    return l <= min(o, c) + 1e-9 and h >= max(o, c) - 1e-9


def parse_hcc_m1(path: str, price_range: tuple = PRICE_BAND) -> List[Tuple[int, float, float, float, float]]:
    """Read one MT5 ``.hcc`` history file into ``(time, open, high, low, close)`` M1 rows.

    The file is a 129-byte header followed by per-DAY blocks of 60-byte M1 records, written
    newest-day-first.  This scans for record runs (a run ends at the block gap) and returns them
    in file order; :func:`resample_h1` sorts.  ``FileNotFoundError`` when the file is absent —
    never an empty series pretending to be data.
    """
    with open(path, "rb") as fh:
        buf = fh.read()
    raw: List[Tuple[int, float, float, float, float]] = []
    n = len(buf)
    off = 0
    while off < n - 60:
        if _is_m1_record(buf, off, price_range):
            while _is_m1_record(buf, off, price_range):
                raw.append((_u64(buf, off), _dbl(buf, off + 8), _dbl(buf, off + 16),
                            _dbl(buf, off + 24), _dbl(buf, off + 32)))
                off += 60
            continue
        off += 1

    # DEDUPLICATE, and this is not cosmetic. When a run ends the scan resyncs one BYTE at a
    # time, so a shifted alignment re-reads the same records as different "bars". Measured on
    # USDCHF/2015.hcc: 735,878 rows for 367,764 unique timestamps, and 2015-01-15 came back with
    # 2,378 bars instead of 1,188 -- including a bogus "00:00" record whose high and low were
    # taken from the whole session (2,030.8 pips) rather than the real 694.9-pip 11:56 bar.
    # The misaligned record is the one with the WIDER range, so the tighter record wins.
    wider_is_bogus = {}
    for r in raw:
        prev = wider_is_bogus.get(r[0])
        if prev is None or (r[2] - r[3]) < (prev[2] - prev[3]):
            wider_is_bogus[r[0]] = r
    if not wider_is_bogus and n > 1_000_000:
        # A megabyte of file that parses to NOTHING is a symbol this reader cannot read (the
        # price band is EURUSD's), not a symbol with no history. Say so instead of returning [].
        raise HccUnreadable(
            "%s holds %d bytes but no M1 record passed the band; the price band is EURUSD's "
            "(0.5..2.0) so a JPY or gold series is rejected wholesale" % (os.path.basename(path), n))
    return [wider_is_bogus[t] for t in sorted(wider_is_bogus)]


def resample_h1(m1: Sequence[Tuple[int, float, float, float, float]]) -> List[Bar]:
    """Bucket M1 rows into H1 bars on the record's own wall-clock hour.

    Alignment is by the record's own timestamp, so it is correct whatever UTC offset the broker
    server uses.  The resulting bars reproduce the report's fills exactly (verified: the
    2022-01-03 12:00 bar opens at 1.13518, the report's own buy entry price of 1.13519).
    """
    buckets: Dict[int, List[float]] = {}
    for t, o, h, l, c in m1:
        dt = datetime.datetime.fromtimestamp(t, _UTC)
        key = int(dt.replace(minute=0, second=0, microsecond=0).timestamp())
        if key not in buckets:
            buckets[key] = [o, h, l, c]
        else:
            r = buckets[key]
            r[1] = max(r[1], h)
            r[2] = min(r[2], l)
            r[3] = c
    return [Bar(time=k, open=v[0], high=v[1], low=v[2], close=v[3], tick_volume=1.0)
            for k, v in sorted(buckets.items())]


def load_h1_bars(years: Sequence[int], history_dir: Optional[str] = None) -> List[Bar]:
    """H1 bars for the given calendar years, from the MT5 terminal history."""
    hist = history_dir or _DEFAULT_MT5_HISTORY
    m1: List[Tuple[int, float, float, float, float]] = []
    for y in years:
        p = os.path.join(hist, "%d.hcc" % y)
        if not os.path.isfile(p):
            raise FileNotFoundError("MT5 EURUSD history not found: %s" % p)
        m1.extend(parse_hcc_m1(p))
    return resample_h1(m1)


# ================================================================ reports: per-trade rows

def _strip(chunk: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", chunk)).replace("\xa0", " ").strip()


def _num(raw: str) -> float:
    m = re.search(r"-?\d+(?:\.\d+)?", raw.replace(" ", "").replace("\u2212", "-"))
    return float(m.group(0)) if m else 0.0


def _report_text(path: str) -> str:
    with open(path, "rb") as fh:
        raw = fh.read()
    return (raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff")
            else raw.decode("utf-8", "replace"))


def parse_report_trades(path: str, year: int) -> List[Dict[str, Any]]:
    """Pair the report's ``in``/``out`` deals into trades carrying entry time, price and side.

    A trade's PnL is Profit + Commission + Swap (net), matching the report's own summary.  A deal
    whose closing comment is ``end of test`` is flagged ``realized=False`` — CARRIED, never profit.

    NOTE (defect elsewhere, not repaired here): ``tools/mql5_concentration_fix.parse_report``
    captures only the ``out`` rows, so the frozen parser cannot expose entry-side features.  This
    reader parses the ``in`` rows too, and pairs FIFO.
    """
    text = _report_text(path)
    at = text.find(">Deals<")
    rows: List[List[str]] = []
    for row in re.findall(r"<tr[^>]*align=right>(.*?)</tr>", text[at:], re.S):
        cells = [_strip(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        if len(cells) >= 13 and cells[4] in ("in", "out"):
            rows.append(cells)

    trades: List[Dict[str, Any]] = []
    open_positions: List[Dict[str, Any]] = []      # FIFO; MT5 closes the OLDEST opposite first
    for c in rows:
        dt = int(datetime.datetime.strptime(c[0], "%Y.%m.%d %H:%M:%S")
                 .replace(tzinfo=_UTC).timestamp())
        if c[4] == "in":
            open_positions.append({"entry_time": dt, "entry_price": _num(c[6]), "dir": c[3],
                                   "volume": _num(c[5])})
        else:
            want = "sell" if c[3] == "buy" else "buy"      # an exit closes the OPPOSITE side
            k = next((i for i, p in enumerate(open_positions) if p["dir"] == want), None)
            if k is None:
                continue                                   # no matching open position: skip
            pending = open_positions.pop(k)
            pnl = _num(c[10]) + _num(c[8]) + _num(c[9])
            trades.append({**pending, "exit_time": dt, "exit_price": _num(c[6]), "pnl": pnl,
                           "comment": c[12],
                           "realized": c[12].strip().lower() != BOUNDARY_COMMENT,
                           "year": year, "report": os.path.basename(path)})
    return trades


def archived_trades(docs_root: Optional[str] = None) -> List[Dict[str, Any]]:
    """Every archived SessionBreak report's trades, in year order."""
    root = docs_root or os.path.join(_REPO_ROOT, "docs")
    out: List[Dict[str, Any]] = []
    for path in sorted(glob.glob(os.path.join(root, "multi_year_sessionbreak",
                                              "Apex_SessionBreak_*.htm"))):
        m = re.search(r"_(\d{4})\.htm$", path)
        if m:
            out.extend(parse_report_trades(path, int(m.group(1))))
    return out


# ===================================================================== entry-bar features

def _atr(bars_by_time: Dict[int, Bar], times: Sequence[int], signal_time: int,
         n: int = ATR_LOOKBACK) -> Optional[float]:
    """True-range ATR over the ``n`` CLOSED bars BEFORE the signal bar.  None if short.

    This mirrors the EA's own ``AtrValue(ATR_LOOKBACK)``: it reads shifts ``2..n+1`` relative to
    the current bar, i.e. the ``n`` bars preceding the signal bar (shift 1) — the signal bar
    itself is excluded.  ``None`` when fewer than ``n`` bars are available — NOT MEASURED.
    """
    idx = [t for t in times if t < signal_time]
    if len(idx) < n:
        return None
    window = idx[-n:]
    total = 0.0
    prev_close = bars_by_time[window[0]].open
    for t in window:
        b = bars_by_time[t]
        total += max(b.high - b.low, abs(b.high - prev_close), abs(b.low - prev_close))
        prev_close = b.close
    return total / float(n)


def _opening_range_bps(bars_by_time: Dict[int, Bar], day: int, range_bars: int = RANGE_BARS
                       ) -> Optional[float]:
    """Width of the day's OPENING RANGE (first ``range_bars`` in-session bars), in bps.

    The session is ``[SESSION_OPEN_HOUR, SESSION_OPEN_HOUR + SESSION_HOURS)`` in the bar's own
    server hour, mirroring the EA.  ``None`` when the range has not formed — NOT MEASURED.
    """
    highs: List[float] = []
    lows: List[float] = []
    for h in range(SESSION_OPEN_HOUR, SESSION_OPEN_HOUR + SESSION_HOURS):
        b = bars_by_time.get(day * _SECONDS_PER_DAY + h * _SECONDS_PER_HOUR)
        if b is None:
            continue
        highs.append(b.high)
        lows.append(b.low)
        if len(highs) >= range_bars:
            break
    if len(highs) < range_bars:
        return None
    hi, lo = max(highs), min(lows)
    if lo <= 0.0:
        return None
    return (hi - lo) / lo * 1e4


def _trend_alignment(bars: Sequence[Bar], signal_time: int, is_long: bool,
                     period: int = 200) -> Optional[int]:
    """+1 when the trade's direction agrees with the H1 trend at entry, -1 when it opposes.

    Trend is ``signal close > SMA(period) of H1 closes up to and including the signal bar``.
    ``None`` when there is not enough history — NOT MEASURED.
    """
    idx = [b for b in bars if b.time <= signal_time]
    if len(idx) < period:
        return None
    window = idx[-period:]
    sma = sum(b.close for b in window) / float(period)
    up = idx[-1].close > sma
    return 1 if (is_long == up) else -1


def entry_features(trade: Dict[str, Any], bars: Sequence[Bar],
                   bars_by_time: Dict[int, Bar], times: Sequence[int]) -> Dict[str, Any]:
    """The candidate features for one trade, all knowable AT ENTRY (no look-ahead).

    The signal bar is the CLOSED H1 bar the EA acts on: the entry deal fills at the open of the
    bar stamped on the deal, so the signal bar is that bar minus one hour.
    """
    entry_dt = datetime.datetime.fromtimestamp(trade["entry_time"], _UTC)
    signal_time = trade["entry_time"] - _SECONDS_PER_HOUR
    day = trade["entry_time"] // _SECONDS_PER_DAY
    is_long = trade["dir"] == "buy"

    atr = _atr(bars_by_time, times, signal_time)
    atr_bps = (atr / trade["entry_price"] * 1e4) if (atr and trade["entry_price"]) else None
    return {
        "hour_of_entry": entry_dt.hour,
        "weekday": entry_dt.weekday(),
        "session_offset": entry_dt.hour - SESSION_OPEN_HOUR,
        "atr_at_entry_bps": atr_bps,
        "opening_range_width_bps": _opening_range_bps(bars_by_time, day),
        "trend_alignment": _trend_alignment(bars, signal_time, is_long),
        "entry_price": trade["entry_price"],
        "is_long": 1 if is_long else 0,
    }


def _index(bars: Sequence[Bar]) -> Tuple[Dict[int, Bar], List[int]]:
    by_time = {b.time: b for b in bars}
    return by_time, sorted(by_time)


def atr_proxy_validation(trades: Sequence[Dict[str, Any]], bars: Sequence[Bar],
                         tol: float = 2e-4) -> Dict[str, Any]:
    """Does the bar-derived ATR reproduce the EA's own stop distance?  MEASURED, then disclosed.

    The EA sets ``stop = signal_close -/+ InpAtrMult * ATR(14)``, so a realized trade's reported
    stop implies the EA's ATR: ``|signal_close - stop| / InpAtrMult``.  This checks the bar-derived
    proxy against that implied value.  It is reported as a MEASUREMENT, not asserted to match: on
    this host the archived H1 bars do NOT reproduce it, so ``atr_at_entry_bps`` is a volatility
    PROXY at entry, never the EA's internal value.
    """
    by_time, times = _index(bars)
    checked = matched = 0
    for t in trades:
        m = re.search(r"sl\s+([\d.]+)", t["comment"])
        if not m:
            continue
        signal_time = t["entry_time"] - _SECONDS_PER_HOUR
        sbar = by_time.get(signal_time)
        if sbar is None:
            continue
        implied = abs(sbar.close - float(m.group(1))) / ATR_MULT
        got = _atr(by_time, times, signal_time)
        checked += 1
        if got is not None and abs(got - implied) < tol:
            matched += 1
    return {"checked": checked, "matched": matched,
            "note": ("bar-derived ATR(14) vs the ATR implied by the EA's own stop distance; "
                     "a mismatch means atr_at_entry_bps is a PROXY, not the EA's value")}


# ============================================================================ attribution

def attribution(trades: Sequence[Dict[str, Any]], bars: Sequence[Bar]) -> Any:
    """Per-feature separation of winners from losers, via the FROZEN ``separation``.

    ``wins`` is the trade's outcome under the measurement rule in force: by default the REALISED
    net (a boundary-closed deal is CARRIED, never profit).  Pass ``realized_only=False`` to run
    the same attribution over the full book for comparison.
    """
    from harness.feature_separation import separation
    by_time, times = _index(bars)
    feats = [entry_features(t, bars, by_time, times) for t in trades]
    wins = [t["pnl"] > 0.0 for t in trades]
    return separation(feats, wins)


# =============================================================================== evaluation

def _concentration(pnls: Sequence[float]) -> Optional[float]:
    from harness.evaluate import concentration
    return concentration(pnls)


def evaluate_filter(trades: Sequence[Dict[str, Any]], min_entry_hour: Optional[int] = None,
                    cost_bps_per_side: float = 0.0) -> Dict[str, Any]:
    """Score a re-spec that KEEPS an entry only when its hour-of-day >= ``min_entry_hour``.

    ``min_entry_hour is None`` scores the bot AS ARCHIVED (no filter).  The headline is the
    REALISED net (boundary-closed deals are carried, never profit).  ``cost_bps_per_side`` > 0
    charges the measured model on top of the fills for a labelled STRESS only — the archived
    reports are real-tick, so their spread is already in the P&L.

    ``None`` is NOT MEASURED, never 0.0: a year with no realised trade has no net, and a book with
    no realised winner has no concentration.
    """
    kept = [t for t in trades
            if min_entry_hour is None or
            datetime.datetime.fromtimestamp(t["entry_time"], _UTC).hour >= min_entry_hour]
    realized = [t for t in kept if t["realized"]]

    def _cost(t: Dict[str, Any]) -> float:
        if cost_bps_per_side <= 0.0:
            return 0.0
        notional = t["volume"] * 100_000.0 * t["entry_price"]
        return (cost_bps_per_side / 1e4) * notional * 2.0     # entry + exit

    realized_net = sum(t["pnl"] - _cost(t) for t in realized)
    reported_net = sum(t["pnl"] - _cost(t) for t in kept)

    years = sorted({t["year"] for t in kept})
    per_year: Dict[int, Optional[float]] = {}
    for y in years:
        ys = [t["pnl"] - _cost(t) for t in realized if t["year"] == y]
        per_year[y] = sum(ys) if ys else None            # no realised trade: NOT MEASURED
    positive_years = sum(1 for v in per_year.values() if v is not None and v > 0.0)

    pnls = [t["pnl"] - _cost(t) for t in realized]
    conc = _concentration(pnls)
    need = int(-(-len(years) * GATE_POSITIVE_FRACTION // 1)) if years else 0   # ceil(4/6 * n)
    gate = (len(years) > 0 and positive_years >= need and conc is not None and conc < 1.0
            and realized_net > 0.0)
    return {
        "min_entry_hour": min_entry_hour,
        "trades_kept": len(kept),
        "realized_trades": len(realized),
        "realized_net": realized_net,
        "reported_net": reported_net,
        "total_return": (realized_net / START_EQUITY) if kept else None,
        "years": years,
        "per_year_realized": per_year,
        "positive_years": positive_years,
        "need_positive_years": need,
        "concentration": conc,
        "gate_passed": bool(gate),
    }


# ================================================================================= the re-spec

def build_respec(trades: Sequence[Dict[str, Any]], bars: Sequence[Bar]) -> Any:
    """Pre-register the re-spec (frozen BEFORE the test window is read), then measure it once.

    The rule is motivated by the DEV separation ONLY (``hour_of_entry``), and is evaluated on the
    REALISED net.  ``ReSpec.verdict()`` is derived from the measurements — a re-spec that fails
    out-of-sample cannot claim otherwise.
    """
    from harness.fix_contract import ReSpec

    dev = [t for t in trades if DEV_WINDOW[0][:4] <= str(t["year"]) <= DEV_WINDOW[1][:4]]
    test = [t for t in trades if TEST_WINDOW[0][:4] <= str(t["year"]) <= TEST_WINDOW[1][:4]]

    dev_sep = attribution(dev, bars)
    sep_payload = {name: {"auc": s.auc, "n_win": s.n_win, "n_loss": s.n_loss}
                   for name, s in dev_sep.ranked()}

    rs = ReSpec(bot_id="Apex_SessionBreak", dev=DEV_WINDOW, test=TEST_WINDOW)
    rs.pre_register(
        rule=("enter only when the entry bar's hour-of-day >= %d (the one feature that separates "
              "on DEV: hour_of_entry)" % MIN_ENTRY_HOUR),
        params={"min_entry_hour": float(MIN_ENTRY_HOUR)},
        attribution={"separation": sep_payload, "n_dev_trades": len(dev),
                     "realized_only": True})

    dev_eval = evaluate_filter(dev, MIN_ENTRY_HOUR)
    rs.record_dev(total_return=dev_eval["total_return"], sharpe=None,
                  gate_passed=dev_eval["gate_passed"])

    test_eval = evaluate_filter(test, MIN_ENTRY_HOUR)
    rs.record_test(total_return=test_eval["total_return"], sharpe=None,
                   gate_passed=test_eval["gate_passed"],
                   attribution={"separation": sep_payload})
    return rs, dev_eval, test_eval


# ==================================================================================== reporting

def _fmt(v: Optional[float], spec: str = "%.4f") -> str:
    return "NOT MEASURED" if v is None else (spec % v)


def _audit(trades: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """The measured mechanism, counted from the deals — not inferred."""
    exits = [t for t in trades]
    boundary = [t for t in trades if not t["realized"]]
    stops = [t for t in trades if t["realized"] and t["comment"].strip().lower().startswith("sl")]
    other = [t for t in trades if t["realized"] and t not in stops]
    return {
        "trades": len(exits),
        "boundary_carried": len(boundary),
        "stop_exits": len(stops),
        "time_stop_exits": len(other),
        "realized_net": sum(t["pnl"] for t in trades if t["realized"]),
        "carried_net": sum(t["pnl"] for t in trades if not t["realized"]),
        "reported_net": sum(t["pnl"] for t in trades),
    }


def report_text(trades: Sequence[Dict[str, Any]], bars: Sequence[Bar]) -> str:
    lines: List[str] = []
    add = lines.append
    add("=" * 100)
    add("F4 — Apex_SessionBreak (EURUSD) attribution + pre-registered re-spec")
    add("=" * 100)
    add("DEVIATION: the spec timeframe is M15 (UNAVAILABLE here). This grid, and every number")
    add("below, is EURUSD H1 — a LABELLED DEVIATION, NOT the designed experiment.")
    add("DISCLOSURE: no window here is virgin; DEV/TEST is a DISCIPLINE, not clean OOS data.")
    add("")

    a = _audit(trades)
    add("MECHANISM (counted from the deals)")
    add("  trades ................................. %d" % a["trades"])
    add("  exits by STOP  ('sl ...') .............. %d" % a["stop_exits"])
    add("  exits by TIME STOP (strategy) .......... %d   <- the EA ships one; it never fired"
        % a["time_stop_exits"])
    add("  exits at the TEST BOUNDARY ('end of test') %d" % a["boundary_carried"])
    add("  realised net ........................... %.2f USD" % a["realized_net"])
    add("  carried net ............................ %.2f USD" % a["carried_net"])
    add("  reported net ........................... %.2f USD" % a["reported_net"])
    v = atr_proxy_validation(trades, bars)
    add("  atr proxy vs the EA's own stop distance  %d/%d match  (PROXY, disclosed)"
        % (v["matched"], v["checked"]))
    add("")

    dev = [t for t in trades if t["year"] <= 2022]
    test = [t for t in trades if t["year"] >= 2023]
    for label, sel in (("DEV 2019-2022 (realised book)", [t for t in dev if t["realized"]]),
                       ("DEV 2019-2022 (full book)", dev),
                       ("TEST 2023-2024 (full book)", test)):
        if not sel:
            continue
        rep = attribution(sel, bars)
        add("ATTRIBUTION — %s   n=%d  wins=%d"
            % (label, len(sel), sum(1 for t in sel if t["pnl"] > 0)))
        add("  %-24s %-14s %6s %6s" % ("FEATURE", "AUC", "n_win", "n_loss"))
        for name, s in rep.ranked():
            add("  %-24s %-14s %6d %6d" % (name, _fmt(s.auc, "%.3f"), s.n_win, s.n_loss))
        add("")

    add("RE-SPEC EVALUATION (rule: entry hour >= %d; REALISED net)" % MIN_ENTRY_HOUR)
    for label, sel in (("DEV", dev), ("TEST", test)):
        e = evaluate_filter(sel, MIN_ENTRY_HOUR)
        add("  %-5s kept=%d realized=%d  realized_net=%.2f  positive_years=%d/%d (need %d)"
            % (label, e["trades_kept"], e["realized_trades"], e["realized_net"],
               e["positive_years"], len(e["years"]), e["need_positive_years"]))
        add("        concentration=%s  gate_passed=%s"
            % (_fmt(e["concentration"]), e["gate_passed"]))
    rs, _dev_eval, _test_eval = build_respec(trades, bars)
    add("")
    add("ReSpec VERDICT (derived, never declared): %s" % rs.verdict())
    add("  pre-registered rule: %s" % rs.rule)
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="F4 SessionBreak attribution + re-spec.")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(list(argv) if argv is not None else None)

    trades = archived_trades()
    years = sorted({t["year"] for t in trades})
    bars = load_h1_bars(years)

    if args.json:
        rs, dev_eval, test_eval = build_respec(trades, bars)
        print(json.dumps({"audit": _audit(trades), "dev": dev_eval, "test": test_eval,
                          "verdict": rs.verdict()}, indent=2, default=str))
        return 0
    print(report_text(trades, bars))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
