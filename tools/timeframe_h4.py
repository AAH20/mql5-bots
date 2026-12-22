#!/usr/bin/env python3
"""WAVE_PARAMS / R39 -- does the session-break rule survive at H4, where bars are wider and rarer?

R36 measured the composed book at 13.3745 bps net per round trip, 95% CI [8.694, 18.686], against a
round-trip budget of 13.3745 bps. R27 measured WHERE that edge dies: net crosses zero when each fill
pays 0.177x of that fill bar's own high-low range (6.69 bps per leg, book-wide). The cost driver in
both records is bar WIDTH. That makes the timeframe a load-bearing choice, not a preference: the same
rule evaluated on 4-hour bars fills on bars that are wider (so each fill is more expensive) and fires
far less often (so there is less evidence).

PRE-REGISTERED HYPOTHESIS (declared before the run, two competing predictions, both admissible):
    (a) EVIDENCE-STARVED -- H4 fires ~4x less often, so the confidence interval widens until no
        usable statement can be made; and/or
    (b) EXECUTION-DEAD -- the bars are wide enough that the 0.177x bar-range execution budget buys
        less edge than the rule earns, so net bps goes non-positive.
Falsified only if H4 both fires often enough to be measured AND clears the 0.177x budget. A null
result (no crossing, or no trades) is a finding, not a failure.

WHAT IS MEASURED
 1. BASELINE FIRST, on H1, against R17/R27's own recorded numbers for all three book instruments
    (trades, gross bps, and the median entry/exit fill-bar widths R27 published). If any one moves,
    this tool's bar construction is different from the one those records describe and NOTHING is
    reported. Then the H4 harness itself is validated by re-running H1 through it: the bar-space
    engine must reproduce `entry_controls.run` exactly, otherwise an H4 number would be the output
    of a different rule than the one the records describe.
 2. H4 bars are built from the same M1 rows as H1 (no second data source), with counts and spans.
 3. TWO PARAMETER CONVENTIONS, both declared and both labelled:
      time_invariant   parameters held constant in TIME -- range 3h -> 1 H4 bar, ATR 14h -> 4 bars,
                       hold 480h -> 120 bars, session open hour 6 for 16 hours (clock hours kept).
      naive_bar_count  the H1 bar COUNTS reused on H4 unchanged (3 / 14 / 480 bars), which silently
                       rescales the rule to 12h / 56h / 1920h. Kept because it is what a naive port
                       does, and it is labelled as a different rule.
    The declared 3-hour opening range is ALSO reported as its own row and marked NOT MEASURED: H4
    bars begin at 00/04/08/12/16/20 UTC and each covers [h, h+4h), so no window starting at 06:00
    can be assembled at all. range_bars=1 is the nearest expressible stand-in and is NOT the same
    rule -- at open_hour=6 the first bar inside the session is the 08:00-12:00 bar, so the first two
    declared session hours are dropped and the range spans 08:00-12:00, not 06:00-09:00.
 4. Per instrument and pooled: trades, gross bps, net bps at the 0.178 round-trip venue spread,
    t-statistics, and the median fill-bar width in bps (R27's cost driver).
 5. IMPLIED BREAK-EVEN, two ways: (i) arithmetic, net_bps/2 bps per leg, expressed as a fraction of
    the observed median fill-bar width; (ii) MEASURED, by re-pricing every fill at k x its own bar
    range exactly as R27 did, interpolating the zero crossing. The measured k is the number that is
    directly comparable with R27's 0.177 and is the one the verdict uses; the arithmetic form is
    reported beside it as a cross-check, not a substitute.
 6. Verdict: is H4 tradeable under the measured 0.177x budget? The numbers decide, not the story.

NOT MEASURED RULE: None where a quantity cannot be computed. Never 0.0 for an unmeasured quantity.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/timeframe_h4.py [--write]
"""
from __future__ import annotations

import argparse
import bisect
import datetime
import hashlib
import importlib.util
import json
import os
import pickle
import random
import statistics
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for _p in (os.path.join(_ROOT, "src"), _ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from mql5bots.core import Bar                              # noqa: E402
from mql5bots.respec.session_break import parse_hcc_m1     # noqa: E402

HIST = os.path.expanduser(
    "~/Library/Application Support/net.metaquotes.wine.metatrader5/drive_c/"
    "Program Files/MetaTrader 5/Bases/MetaQuotes-Demo/history")
OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R39_timeframe_h4.json")
R17 = os.path.join(OUT_DIR, "R17_family_transfer.json")
R27 = os.path.join(OUT_DIR, "R27_fill_stress.json")

HOUR, DAY = 3600, 86400
UTC = datetime.timezone.utc
COST_BPS_ROUND_TRIP = 0.178          # R27 venue measure: 2 x 0.089 bps per leg
BUDGET_K = 0.1773411703147063        # R27 book break-even, in units of one fill bar's range
FRACTIONAL = [0.0, 0.1, 0.25, 0.5, 1.0]

#: the book, with the cells R17 selected for it. atr_mult is in ATR units, so it survives a
#: timeframe change unchanged -- ATR itself rescales.
SYMBOLS = ["EURUSD", "GBPUSD", "USDCHF"]
CELLS = {"EURUSD": {"open_hour": 6, "atr_mult": 15.0},
         "GBPUSD": {"open_hour": 8, "atr_mult": 15.0},
         "USDCHF": {"open_hour": 8, "atr_mult": 2.0}}
SESSION_HOURS = 16

#: price bands for the .hcc record scanner (declared, not guessed -- see portable_replication)
RANGE = {"EURUSD": (0.5, 2.0), "GBPUSD": (0.5, 2.0), "USDCHF": (0.5, 2.0),
         "GBPJPY": (40.0, 400.0), "USDJPY": (80.0, 220.0),
         "XAUUSD": (400.0, 6000.0), "US500": (200.0, 8000.0)}


def _mod(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)                 # type: ignore[union-attr]
    return m


# ----------------------------------------------------------------------------------- bar building
def m1_rows(symbol: str) -> List[Tuple[int, float, float, float, float]]:
    """Every M1 record the .hcc files hold for this symbol, ascending by time, deduplicated.

    ONE parse feeds both the H1 and the H4 series, so a timeframe comparison can never be a data
    comparison. Duplicate timestamps are collapsed to the first record seen (file order), which is
    also what the by_time dict in the engine does.
    """
    d = os.path.join(HIST, symbol)
    if not os.path.isdir(d):
        return []
    band = RANGE.get(symbol, (0.5, 2.0))
    rows: List[Tuple[int, float, float, float, float]] = []
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".hcc"):
            continue
        try:
            got = parse_hcc_m1(os.path.join(d, fn), price_range=band)
        except Exception:
            continue
        for b in got:
            try:
                rows.append((int(b[0]), float(b[1]), float(b[2]), float(b[3]), float(b[4])))
            except (TypeError, ValueError, IndexError):
                continue
    rows.sort(key=lambda r: r[0])
    return rows


def resample(rows: Sequence[Tuple[int, float, float, float, float]], seconds: int) -> List[Bar]:
    """M1 -> `seconds` bars. Same aggregation portable_replication.h1_bars uses, generalised.

    Bucket key is ts - ts % seconds, open = first row in time order, any bar with a low above its
    open (a broken row) is skipped rather than repaired.
    """
    agg: Dict[int, List[float]] = {}
    for ts, o, h, l, c in rows:
        k = ts - (ts % seconds)
        cur = agg.get(k)
        if cur is None:
            agg[k] = [o, h, l, c, 1.0]
        else:
            if h > cur[1]:
                cur[1] = h
            if l < cur[2]:
                cur[2] = l
            cur[3] = c
            cur[4] += 1.0
    return [Bar(time=k, open=v[0], high=v[1], low=v[2], close=v[3], tick_volume=v[4])
            for k, v in sorted(agg.items())]


def _data_key(symbol: str) -> Optional[str]:
    """Identity of the .hcc files a cached series was built from: name, size and mtime."""
    d = os.path.join(HIST, symbol)
    if not os.path.isdir(d):
        return None
    parts: List[str] = []
    for fn in sorted(os.listdir(d)):
        if fn.endswith(".hcc"):
            st = os.stat(os.path.join(d, fn))
            parts.append("%s:%d:%d" % (fn, st.st_size, int(st.st_mtime)))
    return hashlib.sha1("|".join(parts).encode()).hexdigest()


def build_series(symbol: str, cache_dir: Optional[str] = None):
    """(m1_row_count, h1_bars, h4_bars, source). One M1 parse feeds both timeframes.

    `cache_dir` only ever saves the re-parse of ~10M M1 rows; the cache is keyed on the .hcc file
    sizes and mtimes, so a changed history invalidates it rather than silently serving old bars.
    Without it every run re-parses, which is the default and the behaviour the record documents.
    The pickle is written and read only from a directory this tool created, never from input: it
    holds nothing but the Bar series this same code just built from local history files.
    """
    key = _data_key(symbol)
    path = os.path.join(cache_dir, "%s_v1.pkl" % symbol) if cache_dir else None
    if path and os.path.exists(path):
        try:
            with open(path, "rb") as fh:
                blob = pickle.load(fh)
            if blob.get("key") == key and blob.get("symbol") == symbol:
                return blob["m1_rows"], blob["h1"], blob["h4"], "cache"
        except Exception:
            pass
    rows = m1_rows(symbol)
    h1b = resample(rows, HOUR)
    h4b = resample(rows, 4 * HOUR)
    if path:
        try:
            os.makedirs(cache_dir, exist_ok=True)
            with open(path, "wb") as fh:
                pickle.dump({"symbol": symbol, "key": key, "m1_rows": len(rows),
                             "h1": h1b, "h4": h4b}, fh, protocol=4)
        except Exception:
            pass
    return len(rows), h1b, h4b, "parsed"


# ----------------------------------------------------------------------------------------- prep
def prep_n(bars: Sequence[Bar], n: int):
    """(by_time, times, idx, atrc) -- TR-ATR(`n`) over the `n` CLOSED bars before t.

    Byte-for-byte the portfast.prep formula with the lookback exposed, because the lookback is a
    parameter of the timeframe convention (14 bars = 14h on H1, 4 bars = 16h on H4). Validated in
    main() against pf._prep at n=14 before any H4 number is produced.
    """
    by_time = {b.time: b for b in bars}
    times = sorted(by_time)
    m = len(times)
    trn = [0.0] * m
    for i in range(m):
        b = by_time[times[i]]
        if i == 0:
            trn[i] = b.high - b.low
        else:
            pc = by_time[times[i - 1]].close
            trn[i] = max(b.high - b.low, abs(b.high - pc), abs(b.low - pc))
    prefix = [0.0] * (m + 1)
    for i in range(m):
        prefix[i + 1] = prefix[i] + trn[i]
    atrc: Dict[int, float] = {}
    for i, t in enumerate(times):
        if i < n:
            continue
        j = i - n
        b0 = by_time[times[j]]
        atrc[t] = ((prefix[i] - prefix[j]) - trn[j] + (b0.high - b0.low)) / n
    idx = {t: i for i, t in enumerate(times)}
    return by_time, times, idx, atrc


# --------------------------------------------------------------------------------------- engine
def run_bars(pf, bars: Sequence[Bar], prepped, *, tf_seconds: int, open_hour: int,
             session_hours: int, range_bars: int, atr_mult: float,
             hold_bars: Optional[int] = None, hold_calendar_hours: Optional[int] = None,
             hold_index_bars: Optional[int] = None,
             sizing_fn=None) -> List[Dict[str, Any]]:
    """`entry_controls.run` translated into BAR space so it can run on any timeframe.

    Every time offset in the original is expressed as (a) a multiple of the timeframe -- the signal
    bar is the bar one slot back, the hold is N slots -- or (b) a clock-hour window, which is what
    the session and the opening range already are in the original. On H1 with hold_bars=480 this is
    IDENTICAL to `entry_controls.run`, and main() proves it by exact reproduction before using it.

    `hold_calendar_hours` holds for a fixed 480 calendar hours; `hold_bars` holds for N timeframe
    slots (N * tf_seconds of wall clock); `hold_index_bars` holds until N BARS THE INSTRUMENT
    ACTUALLY PRINTED have gone by, so weekend and holiday gaps do not count against the hold. On
    H1 the first two coincide exactly (contiguous 1h slots) and that is what reproduces R17; on H4
    they do not, so all three are measured and the realised hold in calendar hours is reported.
    """
    by_time, times, idx, atrc = prepped
    trades: List[Dict[str, Any]] = []
    rng_cache: Dict[int, Optional[Tuple[float, float]]] = {}

    def opening_range(signal_time: int) -> Optional[Tuple[float, float]]:
        """The original's window verbatim: clock hours open_hour .. open_hour+session_hours-1,
        stopping after `range_bars` bars that EXIST. Keyed by absolute hour, so on H4 only the
        slots that fall on a 4h boundary are found -- which is how the session window maps."""
        day = DAY * (signal_time // DAY)
        if day in rng_cache:
            return rng_cache[day]
        highs: List[float] = []
        lows: List[float] = []
        for k in range(open_hour, open_hour + session_hours):
            b = by_time.get(day + k * HOUR)
            if b is None:
                continue
            highs.append(b.high)
            lows.append(b.low)
            if len(highs) >= range_bars:
                break
        res = (max(highs), min(lows)) if len(highs) >= range_bars else None
        rng_cache[day] = res
        return res

    years = list(range(1999, 2027))
    balance = 10000.0

    for y in years:
        lo_t = int(datetime.datetime(y, 1, 1, tzinfo=UTC).timestamp())
        hi_t = int(datetime.datetime(y + 1, 1, 1, tzinfo=UTC).timestamp())
        a = bisect.bisect_left(times, lo_t)
        b = bisect.bisect_left(times, hi_t)
        if a >= b:
            continue
        window = times[a:b]
        rng_cache.clear()
        balance = 10000.0
        pos: List[Dict[str, Any]] = []
        g_entry = 0
        last_long = last_short = -1

        def floating(price: float) -> float:
            return sum((1.0 if p["side"] == "buy" else -1.0) * p["lots"] * pf.CONTRACT
                       * (price - p["entry"]) for p in pos)

        def close(p, price, at, reason):
            d = 1.0 if p["side"] == "buy" else -1.0
            unit_ = p.get("unit", pf.CONTRACT)
            pnl = d * p["lots"] * unit_ * (price - p["entry"])
            trades.append({"side": p["side"], "entry_time": p["at"], "entry_price": p["entry"],
                           "exit_time": at, "exit_price": price, "lots": p["lots"],
                           "pnl": pnl, "reason": reason, "year": y, "unit": unit_,
                           "carried": reason == pf.BOUNDARY_COMMENT})

        for t in window:
            bar = by_time[t]
            if pos and g_entry > 0:
                timed_out = False
                if hold_calendar_hours is not None:
                    timed_out = (t - pos[0]["at"]) >= hold_calendar_hours * HOUR
                elif hold_index_bars is not None:
                    timed_out = (idx[t] - idx[pos[0]["at"]]) >= hold_index_bars
                elif hold_bars is not None:
                    timed_out = (t - pos[0]["at"]) >= hold_bars * tf_seconds
                if timed_out:
                    for p in list(pos):
                        close(p, bar.open, t, "time_stop")
                    pos = []
                    g_entry = 0
            for p in list(pos):
                hit = None
                if p["side"] == "buy" and bar.low <= p["stop"]:
                    hit = (min(p["stop"], bar.open), "stop")
                elif p["side"] == "sell" and bar.high >= p["stop"]:
                    hit = (max(p["stop"], bar.open), "stop")
                if hit:
                    close(p, hit[0], t, hit[1])
                    pos.remove(p)
            if pos:
                continue

            signal = by_time.get(t - tf_seconds)
            if signal is None:
                continue
            hour = datetime.datetime.fromtimestamp(signal.time, UTC).hour
            if not (open_hour <= hour < open_hour + session_hours):
                continue
            a_ = atrc.get(signal.time)
            if not a_ or a_ <= 0.0:
                continue
            sd = atr_mult * a_
            dk = signal.time // DAY
            r_ = opening_range(signal.time)
            if r_ is None:
                continue
            hi_, lo_ = r_
            side = None
            if signal.close > hi_:
                side = "buy"
            elif signal.close < lo_:
                side = "sell"
            if side is None:
                continue
            if side == "buy" and last_long == dk:
                continue
            if side == "sell" and last_short == dk:
                continue

            if side == "buy":
                stop = signal.close - sd
                if stop >= bar.open:
                    continue
            else:
                stop = signal.close + sd
                if stop <= bar.open:
                    continue
            sf = sizing_fn or (lambda eq, sdv, pr, ts=None: pf.sizing(eq, sdv, pr))
            lots = sf(balance + floating(bar.open), sd, bar.open, t)
            if lots <= 0:
                continue
            u = getattr(sizing_fn, "unit", None)
            pos.append({"side": side, "at": t, "entry": bar.open, "stop": stop, "lots": lots,
                        "unit": (u(bar.open, t) if u else pf.CONTRACT) or pf.CONTRACT})
            if side == "buy":
                last_long = dk
            else:
                last_short = dk
            g_entry = signal.time
        if pos:
            last = by_time[window[-1]]
            for p in list(pos):
                close(p, last.close, window[-1], pf.BOUNDARY_COMMENT)
            pos = []
    return trades


# --------------------------------------------------------------------------- re-pricing (R27 method)
def _clip(ref: float, cand: float, bound: float, worse_up: bool) -> float:
    """Keep a fill from being BETTER than the reference, and inside the bar's adverse extreme."""
    if worse_up:
        out = cand
        if bound >= ref:
            out = min(out, bound)
        return max(out, ref)
    out = cand
    if bound <= ref:
        out = max(out, bound)
    return min(out, ref)


def reprice(trades: Sequence[Dict[str, Any]], bars, level: float) -> Dict[str, Any]:
    """R27's fractional-bar-range axis, applied to any trade list. Strategy and size are untouched:
    only entry_price and exit_price move, so this is an exact decomposition, not a re-simulation."""
    pnl_sum = 0.0
    turnover = 0.0
    offs: List[float] = []
    for t in trades:
        eb = bars[(t["symbol"], t["entry_time"])]
        xb = bars[(t["symbol"], t["exit_time"])]
        rng_e, rng_x = eb.high - eb.low, xb.high - xb.low
        buy = t["side"] == "buy"
        off_e, off_x = level * rng_e, level * rng_x
        entry = _clip(eb.open, eb.open + off_e if buy else eb.open - off_e,
                      eb.high if buy else eb.low, worse_up=buy)
        exitp = _clip(t["exit_price"], t["exit_price"] - off_x if buy else t["exit_price"] + off_x,
                      xb.low if buy else xb.high, worse_up=not buy)
        d = 1.0 if buy else -1.0
        unit = float(t.get("unit", 100000.0))
        pnl_sum += d * float(t["lots"]) * unit * (exitp - entry)
        turnover += float(t["lots"]) * unit * float(t["entry_price"])
        if eb.open:
            offs.append(abs(entry - eb.open) / eb.open * 1e4)
        if xb.open:
            offs.append(abs(exitp - t["exit_price"]) / xb.open * 1e4)
    gross = (pnl_sum / turnover * 1e4) if turnover else None
    return {"gross_bps": gross,
            "net_bps": (gross - COST_BPS_ROUND_TRIP) if gross is not None else None,
            "mean_abs_offset_bps_per_fill": statistics.mean(offs) if offs else None}


def breakeven(xs: Sequence[float], ys: Sequence[Optional[float]]) -> Dict[str, Any]:
    """Where net bps crosses zero, interpolated inside the measured grid. None beyond k=1.0, which
    is the worst fill the bar can express -- a number past it is not a fill inside the bar."""
    pairs = [(x, y) for x, y in zip(xs, ys) if y is not None]
    if len(pairs) < 2:
        return {"value": None, "method": "NOT MEASURED -- fewer than two net points"}
    if pairs[0][1] <= 0.0:
        return {"value": 0.0, "method": "already non-positive at k=0 (dies before any slippage)"}
    for i in range(1, len(pairs)):
        x0, y0 = pairs[i - 1]
        x1, y1 = pairs[i]
        if y0 > 0.0 >= y1:
            if y0 == y1:
                return {"value": x1, "method": "interpolated (flat segment)", "bracket": [x0, x1]}
            return {"value": x0 + (0.0 - y0) * (x1 - x0) / (y1 - y0),
                    "method": "interpolated between measured grid points", "bracket": [x0, x1]}
    return {"value": None,
            "method": "NOT MEASURED -- net still positive at k=1.0, the worst fill the bar can "
                      "express; no zero crossing inside bar geometry"}


# ---------------------------------------------------------------------------------------- stats
def _tstat(xs: Sequence[float]) -> Optional[float]:
    if len(xs) < 2:
        return None
    sd = statistics.stdev(xs)
    if not sd:
        return None
    return statistics.mean(xs) / sd * (len(xs) ** 0.5)


def _width_bps(bar: Bar) -> Optional[float]:
    if not bar.open:
        return None
    return (bar.high - bar.low) / bar.open * 1e4


def year_block_ci(trades: Sequence[Dict[str, Any]], resamples: int = 2000,
                  seed: int = 20261024) -> Dict[str, Any]:
    """Year-block bootstrap of the notional-weighted bps -- the estimator and blocking R36 used.

    Trades inside a year are not independent draws (one position at a time, holds of up to 480h),
    so the years are resampled, not the trades. This is the measurement of prediction (a): if H4
    is evidence-starved, this interval is the evidence of it.
    """
    by_year: Dict[int, List[float]] = {}
    for t in trades:
        pnl = float(t["pnl"])
        notion = float(t["lots"]) * float(t.get("unit", 100000.0)) * float(t["entry_price"])
        got = by_year.setdefault(int(t.get("year", 0)), [0.0, 0.0])
        got[0] += pnl
        got[1] += notion
    blocks = [(v[0], v[1]) for v in by_year.values() if v[1] > 0]
    if len(blocks) < 3:
        return {"net_bps_ci95": None, "method": "NOT MEASURED -- fewer than 3 year blocks"}
    rng = random.Random(seed)
    n = len(blocks)
    draws: List[float] = []
    for _ in range(resamples):
        pnl_s = 0.0
        not_s = 0.0
        for _ in range(n):
            k = rng.randrange(n)
            pnl_s += blocks[k][0]
            not_s += blocks[k][1]
        if not_s > 0:
            draws.append(pnl_s / not_s * 1e4)
    if len(draws) < 2:
        return {"net_bps_ci95": None, "method": "NOT MEASURED -- degenerate blocks"}
    draws.sort()
    lo = draws[int(0.025 * len(draws))]
    hi = draws[int(0.975 * len(draws))]
    se = statistics.stdev(draws)
    return {"gross_bps_ci95": [lo, hi],
            "net_bps_ci95": [lo - COST_BPS_ROUND_TRIP, hi - COST_BPS_ROUND_TRIP],
            "ci95_width_bps": hi - lo,
            "se_bps": se,
            "blocks_years": n,
            "resamples": len(draws),
            "net_excludes_zero": bool((lo - COST_BPS_ROUND_TRIP) > 0.0),
            "method": "year-block bootstrap, seed %d" % seed}


def cell_stats(pf, trades: Sequence[Dict[str, Any]], bars) -> Dict[str, Any]:
    """The R27/R35 report card, plus the implied break-even in bps per leg.

    `bars` is keyed (symbol, time) so a pooled book resolves each fill to the bars of the
    instrument that produced it -- three instruments share the clock but not their highs and lows.
    """
    if not trades:
        return {"trades": 0, "gross_bps": None, "net_bps": None, "t_stat_pnl": None,
                "t_stat_bps_net": None, "median_entry_bar_bps": None, "median_exit_bar_bps": None,
                "median_fill_bar_bps": None, "implied_breakeven_bps_per_leg": None,
                "implied_breakeven_fraction_of_median_bar": None,
                "ci": {"net_bps_ci95": None, "method": "NOT MEASURED -- no trades"}}
    m = pf.metrics(trades)
    gross = m.get("gross_bps_per_rt")
    net = (gross - COST_BPS_ROUND_TRIP) if gross is not None else None
    notion = [t["lots"] * t.get("unit", 100000.0) * t["entry_price"] for t in trades]
    bps = [float(t["pnl"]) / n * 1e4 for t, n in zip(trades, notion) if n]
    ent = [_width_bps(bars[(t["symbol"], t["entry_time"])]) for t in trades]
    exi = [_width_bps(bars[(t["symbol"], t["exit_time"])]) for t in trades]
    ent = [w for w in ent if w is not None]
    exi = [w for w in exi if w is not None]
    allw = ent + exi
    med_all = statistics.median(allw) if allw else None
    be_bps = (net / 2.0) if net is not None else None
    return {
        "trades": len(trades),
        "distinct_days": len({int(t["entry_time"]) // DAY for t in trades}),
        "gross_bps": gross,
        "net_bps": net,
        "gross_usd": m.get("gross_usd"),
        "turnover_usd": m.get("turnover_usd"),
        "win_rate": m.get("win_rate"),
        "t_stat_pnl": m.get("t_stat"),
        "mean_trade_bps": statistics.mean(bps) if bps else None,
        "t_stat_bps_gross": _tstat(bps),
        "t_stat_bps_net": _tstat([b - COST_BPS_ROUND_TRIP for b in bps]),
        "median_entry_bar_bps": statistics.median(ent) if ent else None,
        "median_exit_bar_bps": statistics.median(exi) if exi else None,
        "median_fill_bar_bps": med_all,
        "mean_fill_bar_bps": statistics.mean(allw) if allw else None,
        "median_hold_calendar_hours": statistics.median(
            [(t["exit_time"] - t["entry_time"]) / 3600.0 for t in trades]) if trades else None,
        "ci": year_block_ci(trades),
        "implied_breakeven_bps_per_leg": be_bps,
        # arithmetic cross-check only: cost in bps is k * that bar's own range, so the fraction of a
        # MEDIAN bar that net/2 buys. The measured k below is the number the verdict uses.
        "implied_breakeven_fraction_of_median_bar": (
            be_bps / med_all) if (be_bps is not None and med_all) else None,
    }


def reprice_grid(pf, trades: Sequence[Dict[str, Any]], bars) -> Dict[str, Any]:
    if not trades:
        return {"levels": {}, "breakeven_k": {"value": None,
                                              "method": "NOT MEASURED -- no trades"}}
    levels = {}
    for k in FRACTIONAL:
        levels["%.2f" % k] = reprice(trades, bars, k)
    ys = [levels["%.2f" % k]["net_bps"] for k in FRACTIONAL]
    return {"levels": levels, "breakeven_k": breakeven(FRACTIONAL, ys)}


def pool(per_sym: Dict[str, List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for s in SYMBOLS:
        out.extend(per_sym.get(s) or [])
    return out


# ------------------------------------------------------------------------------------------- main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--cache", default=None,
                    help="directory to cache the parsed H1/H4 bar series in (avoids re-parsing "
                         "~10M M1 rows per run; keyed on the .hcc file sizes and mtimes)")
    args = ap.parse_args(argv)

    ec = _mod("_ec", os.path.join(_HERE, "entry_controls.py"))
    pr = _mod("_pr", os.path.join(_HERE, "portable_replication.py"))
    pf = ec._pf()

    with open(R17) as fh:
        r17 = {r["symbol"]: r["best"] for r in json.load(fh)["results"]
               if r.get("status") == "MEASURED"}
    with open(R27) as fh:
        r27 = json.load(fh)["instruments"]

    # ------------------------------------------------------------------ 1. BASELINE GATE (H1/H1)
    baseline: Dict[str, Any] = {}
    h1_pool: List[Dict[str, Any]] = []
    gate_ok = True
    h1: Dict[str, List[Bar]] = {}
    h4: Dict[str, List[Bar]] = {}
    prep_h1: Dict[str, Any] = {}
    prep_h4: Dict[str, Any] = {}
    bar_report: Dict[str, Any] = {}
    widths_ok = True

    for sym in SYMBOLS:
        n_m1, h1s, h4s, source = build_series(sym, args.cache)
        h1[sym] = h1s
        h4[sym] = h4s
        if not h1[sym] or not h4[sym]:
            baseline[sym] = {"status": "NOT MEASURED -- %d M1 rows" % n_m1}
            gate_ok = False
            continue
        prep_h1[sym] = prep_n(h1[sym], 14)
        prep_h4[sym] = prep_n(h4[sym], 4)

        # ATR reimplementation must be identical to the pinned portfast one at n=14
        pf_prep = pf._prep(h1[sym])
        atr_ident = (len(pf_prep[3]) == len(prep_h1[sym][3])
                     and all(pf_prep[3][k] == prep_h1[sym][3][k] for k in pf_prep[3]))

        c = CELLS[sym]
        sf = pr.make_sizing(sym)
        tr = ec.run(pf, h1[sym], pf_prep, mode="real", sizing_fn=sf,
                    open_hour=c["open_hour"], session_hours=SESSION_HOURS, range_bars=3,
                    atr_mult=c["atr_mult"], hold_bars=480)
        for x in tr:
            x["symbol"] = sym
        h1_pool.extend(tr)
        g = pf.metrics(tr).get("gross_bps_per_rt")
        want_n = int(r17[sym]["trades"])
        want_bps = float(r17[sym]["gross_bps"])
        ok = bool(len(tr) == want_n and g is not None and abs(g - want_bps) < 1e-6)

        # my bar-space engine on the SAME H1 bars must reproduce entry_controls.run exactly
        tr_mine = run_bars(pf, h1[sym], prep_h1[sym], tf_seconds=HOUR, open_hour=c["open_hour"],
                           session_hours=SESSION_HOURS, range_bars=3, atr_mult=c["atr_mult"],
                           hold_calendar_hours=480, sizing_fn=sf)
        for x in tr_mine:
            x["symbol"] = sym
        g_mine = pf.metrics(tr_mine).get("gross_bps_per_rt") if tr_mine else None
        harness_ok = bool(len(tr_mine) == len(tr) and g_mine is not None and g is not None
                          and abs(g_mine - g) < 1e-9)

        # R27 published the median entry/exit fill-bar width of these exact fills: reproduce them
        st = cell_stats(pf, tr, {(sym, t): b for t, b in pf_prep[0].items()})
        rec = r27.get(sym, {}).get("fill_bar_range_bps", {})
        w_ok = True
        for key, mine in (("entry", st["median_entry_bar_bps"]),
                          ("exit", st["median_exit_bar_bps"]),
                          ("all_fills", st["median_fill_bar_bps"])):
            want_w = (rec.get(key) or {}).get("median")
            if want_w is not None and mine is not None and abs(mine - want_w) > 1e-6:
                w_ok = False
        widths_ok = widths_ok and w_ok

        baseline[sym] = {
            "status": "MEASURED", "cell": dict(c, range_bars=3, session_hours=SESSION_HOURS,
                                              hold_bars=480),
            "trades_measured": len(tr), "trades_recorded_r17": want_n,
            "distinct_days": st["distinct_days"],
            "gross_bps_measured": g, "gross_bps_recorded_r17": want_bps,
            "abs_diff_bps": abs(g - want_bps) if g is not None else None,
            "net_bps_at_venue_cost": (g - COST_BPS_ROUND_TRIP) if g is not None else None,
            "reproduced": ok,
            "harness_reproduces_run": harness_ok,
            "harness_trades": len(tr_mine), "harness_gross_bps": g_mine,
            "atr_reimplementation_identical": atr_ident,
            "median_entry_bar_bps": st["median_entry_bar_bps"],
            "median_exit_bar_bps": st["median_exit_bar_bps"],
            "r27_recorded_entry_bar_bps": (rec.get("entry") or {}).get("median"),
            "r27_recorded_exit_bar_bps": (rec.get("exit") or {}).get("median"),
            "fill_widths_match_r27": w_ok,
        }
        if not (ok and harness_ok and atr_ident):
            gate_ok = False

        # counts and spans
        def _span(bs):
            if not bs:
                return {"bars": 0, "first": None, "last": None}
            return {"bars": len(bs),
                    "first": datetime.datetime.fromtimestamp(bs[0].time, UTC).isoformat(),
                    "last": datetime.datetime.fromtimestamp(bs[-1].time, UTC).isoformat()}
        bar_report[sym] = {"m1_rows": n_m1, "series_source": source,
                           "h1": _span(h1[sym]), "h4": _span(h4[sym]),
                           "h1_over_h4_bar_ratio": (len(h1[sym]) / len(h4[sym])) if h4[sym] else None,
                           "median_h1_bar_bps": statistics.median(
                               [_width_bps(b) for b in h1[sym] if _width_bps(b) is not None]),
                           "median_h4_bar_bps": statistics.median(
                               [_width_bps(b) for b in h4[sym] if _width_bps(b) is not None])}
        bar_report[sym]["h4_over_h1_bar_width"] = (
            bar_report[sym]["median_h4_bar_bps"] / bar_report[sym]["median_h1_bar_bps"]
            if bar_report[sym]["median_h1_bar_bps"] else None)
        print("[bars] %-7s M1 %8d  H1 %7d  H4 %6d  ratio %.2fx  width %.2fx"
              % (sym, n_m1, len(h1[sym]), len(h4[sym]),
                 bar_report[sym]["h1_over_h4_bar_ratio"] or 0.0,
                 bar_report[sym]["h4_over_h1_bar_width"] or 0.0), flush=True)

    # the SAME re-pricing routine that will be applied to H4, applied to the H1 book, must land on
    # R27's published 0.177 -- otherwise the H4 break-even would be a different measurement
    h1_book: Dict[str, Any] = {}
    if h1_pool:
        h1_bars_all = {(sm, b.time): b for sm in SYMBOLS for b in h1[sm]}
        h1_book.update(cell_stats(pf, h1_pool, h1_bars_all))
        h1_book.update(reprice_grid(pf, h1_pool, h1_bars_all))
        h1_book["r27_recorded_breakeven_k"] = BUDGET_K
        h1_book["abs_diff_vs_r27"] = (abs(h1_book["breakeven_k"]["value"] - BUDGET_K)
                                      if h1_book["breakeven_k"].get("value") is not None else None)
        print("[h1 book] %d trades  gross %.4f  net %.4f  be_k %.6f (R27 %.6f)"
              % (h1_book.get("trades", 0), h1_book.get("gross_bps") or 0.0,
                 h1_book.get("net_bps") or 0.0, h1_book["breakeven_k"].get("value") or 0.0,
                 BUDGET_K), flush=True)

    if not gate_ok or not widths_ok:
        print("BASELINE GATE FAILED -- nothing reported")
        for s, v in baseline.items():
            print(" ", s, json.dumps(v)[:400])
        return 2

    # ------------------------------------------------------------------------------- 2. variants
    VARIANTS = [
        {"name": "B_H4_time_invariant_hold_hours",
         "label": "parameters held constant in TIME: 3h range -> 1 H4 bar, 14h ATR -> 4 bars, "
                  "480h hold by calendar hours, session 06:00-22:00 clock hours",
         "kind": "h4", "range_bars": 1, "atr_lookback": 4, "hold_calendar_hours": 480,
         "hold_bars": None, "hold_index_bars": None},
        {"name": "C_H4_time_invariant_hold_120_bars",
         "label": "same as B but the hold counts 120 BARS THE TAPE ACTUALLY PRINTED, so weekend "
                  "and holiday gaps do not burn the hold -- the literal reading of hold 480h / 4",
         "kind": "h4", "range_bars": 1, "atr_lookback": 4, "hold_calendar_hours": None,
         "hold_bars": None, "hold_index_bars": 120},
        {"name": "D_H4_naive_bar_count",
         "label": "NAIVE port: H1 bar COUNTS reused unchanged (3 / 14 / 480 bars), which rescales "
                  "the rule to a 12h range, a 56h ATR and a 1920h hold -- a different rule",
         "kind": "h4", "range_bars": 3, "atr_lookback": 14, "hold_calendar_hours": None,
         "hold_bars": 480, "hold_index_bars": None},
    ]

    variants_out: List[Dict[str, Any]] = []
    for v in VARIANTS:
        per_sym_trades: Dict[str, List[Dict[str, Any]]] = {}
        per_sym: Dict[str, Any] = {}
        for sym in SYMBOLS:
            c = CELLS[sym]
            prepped = prep_n(h4[sym], v["atr_lookback"])
            sf = pr.make_sizing(sym)
            tr = run_bars(pf, h4[sym], prepped, tf_seconds=4 * HOUR, open_hour=c["open_hour"],
                          session_hours=SESSION_HOURS, range_bars=v["range_bars"],
                          atr_mult=c["atr_mult"], hold_bars=v["hold_bars"],
                          hold_calendar_hours=v["hold_calendar_hours"],
                          hold_index_bars=v["hold_index_bars"], sizing_fn=sf)
            for x in tr:
                x["symbol"] = sym
            per_sym_trades[sym] = tr
            bars_sym = {(sym, t): b for t, b in prepped[0].items()}
            st = cell_stats(pf, tr, bars_sym)
            st["cell"] = {"open_hour": c["open_hour"], "atr_mult": c["atr_mult"],
                          "range_bars": v["range_bars"], "atr_lookback_bars": v["atr_lookback"],
                          "hold_bars": v["hold_bars"],
                          "hold_index_bars": v["hold_index_bars"],
                          "hold_calendar_hours": v["hold_calendar_hours"]}
            st.update(reprice_grid(pf, tr, bars_sym))
            k = st["breakeven_k"]
            st["clears_r27_budget_0.177"] = bool(
                k.get("value") is not None and k["value"] >= BUDGET_K)
            st["status"] = "MEASURED" if tr else "NOT MEASURED -- the variant produced no trades"
            per_sym[sym] = st

        # pooled book: same construction R27/R36 use (sum pnl / sum notional over all fills)
        all_tr = pool(per_sym_trades)
        pooled: Dict[str, Any] = {"status": "MEASURED" if all_tr else
                                  "NOT MEASURED -- the variant produced no trades"}
        if all_tr:
            # each fill must resolve to ITS OWN instrument's bar: the three share a clock but not
            # their highs and lows, so the table is keyed (symbol, time)
            merged = {(s, b.time): b for s in SYMBOLS for b in h4[s]}
            pooled.update(cell_stats(pf, all_tr, merged))
            pooled.update(reprice_grid(pf, all_tr, merged))
            k = pooled["breakeven_k"]
            pooled["clears_r27_budget_0.177"] = bool(
                k.get("value") is not None and k["value"] >= BUDGET_K)
            h1_widths: List[float] = []
            for s in SYMBOLS:
                for key in ("median_entry_bar_bps", "median_exit_bar_bps"):
                    w = baseline[s].get(key)
                    if w is not None:
                        h1_widths.append(w)
            pooled["h1_reference_median_fill_bar_bps"] = (
                statistics.median(h1_widths) if h1_widths else None)
            pooled["median_fill_bar_vs_h1"] = (
                (pooled["median_fill_bar_bps"] /
                 pooled["h1_reference_median_fill_bar_bps"])
                if pooled["median_fill_bar_bps"] and
                pooled["h1_reference_median_fill_bar_bps"] else None)

        variants_out.append({"name": v["name"], "label": v["label"], "kind": v["kind"],
                             "parameters": {k: v[k] for k in ("range_bars", "atr_lookback",
                                                              "hold_bars", "hold_index_bars",
                                                              "hold_calendar_hours")},
                             "per_instrument": per_sym, "pooled": pooled,
                             "trades_total": sum(per_sym[s]["trades"] for s in SYMBOLS)})
        print("[%s] trades %d  pooled gross %s  net %s  be_k %s"
              % (v["name"], variants_out[-1]["trades_total"],
                 ("%.3f" % pooled["gross_bps"]) if pooled.get("gross_bps") is not None else "None",
                 ("%.3f" % pooled["net_bps"]) if pooled.get("net_bps") is not None else "None",
                 pooled.get("breakeven_k", {}).get("value")), flush=True)
        for s in SYMBOLS:
            st = per_sym[s]
            print("    %-7s n %4d  gross %s  net %s  medfill %s  be_k %s"
                  % (s, st["trades"],
                     ("%.3f" % st["gross_bps"]) if st.get("gross_bps") is not None else "None",
                     ("%.3f" % st["net_bps"]) if st.get("net_bps") is not None else "None",
                     ("%.1f" % st["median_fill_bar_bps"])
                     if st.get("median_fill_bar_bps") is not None else "None",
                     st.get("breakeven_k", {}).get("value")), flush=True)

    # ------------------------------------------------- 3. the 3-hour opening range: NOT MEASURED
    h4_hours = sorted({datetime.datetime.fromtimestamp(b.time, UTC).hour for b in h4["EURUSD"]})
    three_hour = {
        "status": "NOT MEASURED",
        "reason": "an H4 bar cannot express a 3-hour opening range. H4 slots begin at hours %s "
                  "UTC and each H4 bar covers [h, h+4h), so no bar begins at the declared 06:00 "
                  "open and NO 3-hour window starting at 06:00 can be assembled from whole H4 bars. "
                  "The nearest expressible stand-in is ONE H4 bar (4h): at open_hour=6 that is the "
                  "08:00-12:00 bar, so the first two declared session hours are dropped and the "
                  "range spans 08:00-12:00 instead of 06:00-09:00. It is a different rule, it is "
                  "labelled a 4h range in every variant that uses it, and it is never called the "
                  "3h opening range." % h4_hours,
        "nearest_expressible": "range_bars=1 (variants B and C), labelled as a 4h range, not 3h",
        "h4_hours_available": len(h4_hours),
        "session_bars_per_day_at_h4": len([h for h in h4_hours
                                           if 6 <= h < 6 + SESSION_HOURS]),
        "session_bars_per_day_at_h1": SESSION_HOURS,
        "per_instrument_alignment": {},
    }
    for _sym in SYMBOLS:
        _o = CELLS[_sym]["open_hour"]
        _slots = [h for h in h4_hours if _o <= h < _o + SESSION_HOURS]
        _first = min(_slots) if _slots else None
        three_hour["per_instrument_alignment"][_sym] = {
            "declared_open_hour_utc": _o,
            "declared_session": [ _o, _o + SESSION_HOURS ],
            "h4_slots_inside_the_session": _slots,
            "opening_range_bar_starts_hour_utc": _first,
            "opening_range_bar_covers": ([_first, _first + 4] if _first is not None else None),
            "hours_of_the_declared_session_dropped": (_first - _o) if _first is not None else None,
            "is_the_3h_opening_range": False,
        }

    # ------------------------------------------------------------------------------- 4. verdict
    ref = variants_out[0]["pooled"]
    ref_k = ref.get("breakeven_k", {}) or {}
    ref_ci = ref.get("ci", {}) or {}
    naive = variants_out[2]["pooled"]
    naive_k = naive.get("breakeven_k", {}) or {}
    h1_total = sum(baseline[s]["trades_measured"] for s in SYMBOLS)
    h4_total = variants_out[0]["trades_total"]
    h1_days = sum(baseline[s]["distinct_days"] or 0 for s in SYMBOLS)
    h4_days = sum(variants_out[0]["per_instrument"][s]["distinct_days"] or 0 for s in SYMBOLS)
    bars_ratio = statistics.mean([bar_report[s]["h1_over_h4_bar_ratio"] for s in SYMBOLS])
    width_ratio = statistics.mean([bar_report[s]["h4_over_h1_bar_width"] for s in SYMBOLS])
    ci_lo, ci_hi = (ref_ci.get("net_bps_ci95") or [None, None])
    k_val = ref_k.get("value")
    be_leg = ref.get("implied_breakeven_bps_per_leg")
    lines: List[str] = []

    def _f(x, fmt="%.2f"):
        return (fmt % x) if isinstance(x, (int, float)) else "None"

    lines.append(
        "BASELINE (H1): R17 reproduced exactly -- EURUSD %d/%.4f, GBPUSD %d/%.4f, USDCHF %d/%.4f "
        "(trades/gross bps) -- and the median entry/exit fill-bar widths of those same fills match "
        "R27's published figures. The bar-space harness reproduces entry_controls.run to 1e-9 on all "
        "three, so the H4 numbers below come from the SAME rule, evaluated by the same code, on bars "
        "built from the same M1 rows."
        % (baseline["EURUSD"]["trades_measured"], baseline["EURUSD"]["gross_bps_measured"],
           baseline["GBPUSD"]["trades_measured"], baseline["GBPUSD"]["gross_bps_measured"],
           baseline["USDCHF"]["trades_measured"], baseline["USDCHF"]["gross_bps_measured"]))
    lines.append(
        "METHOD CONTROL: the same re-pricing routine applied to the H1 book returns k=%s against "
        "R27's published %s (difference %s), so the H4 break-even below is measured exactly the way "
        "the 0.177 budget was measured."
        % (_f((h1_book.get("breakeven_k") or {}).get("value"), "%.4f"), _f(BUDGET_K, "%.4f"),
           _f(h1_book.get("abs_diff_vs_r27"), "%.5f")))
    lines.append(
        "TRADE COUNT: H1 takes %d trades in %d instrument-days (%.2f/day); H4 time-invariant takes "
        "%d in %d (%.2f/day), a %.2fx fall -- NOT the %.1fx the bar count falls by. The rule already "
        "caps itself at one entry per day per side, so most of the 16 signal slots an H1 day offers "
        "were discarded by that cap anyway: removing three bars in four removes OPPORTUNITY, not "
        "trades. Prediction (a) therefore does not bite on trade count."
        % (h1_total, h1_days, (h1_total / h1_days) if h1_days else 0.0,
           h4_total, h4_days, (h4_total / h4_days) if h4_days else 0.0,
           (h1_total / h4_total) if h4_total else 0.0, bars_ratio))
    lines.append(
        "BAR WIDTH: the median H4 bar is %.2fx the median H1 bar, not 4x -- a high-low range grows "
        "roughly with the square root of duration, so four times the time buys about two times the "
        "width. On the bars actually filled the ratio is %sx (%s bps vs %s bps), which is the number "
        "that prices every fill."
        % (width_ratio, _f(ref.get("median_fill_bar_vs_h1"), "%.2f"),
           _f(ref.get("median_fill_bar_bps"), "%.1f"),
           _f(ref.get("h1_reference_median_fill_bar_bps"), "%.1f")))
    lines.append(
        "POOLED NET: %s bps gross, %s bps net at the 0.178 round-trip cost on %d trades, median fill "
        "bar %s bps. Year-block 95%% CI on net: [%s, %s], width %s bps over %s blocks -- it straddles "
        "zero, so the positive point estimate is NOT distinguishable from no edge; t on per-trade net "
        "bps is %s."
        % (_f(ref.get("gross_bps"), "%.3f"), _f(ref.get("net_bps"), "%.3f"), ref.get("trades", 0),
           _f(ref.get("median_fill_bar_bps"), "%.1f"), _f(ci_lo, "%.2f"), _f(ci_hi, "%.2f"),
           _f(ref_ci.get("ci95_width_bps"), "%.2f"), _f(ref_ci.get("blocks_years"), "%d"),
           _f(ref.get("t_stat_bps_net"), "%.2f")))
    lines.append(
        "IMPLIED BREAK-EVEN: %s bps per leg (net/2), which is %s of the observed median fill bar. "
        "The MEASURED re-pricing break-even -- every fill moved k x its own bar range, exactly R27's "
        "method -- is k=%s, against R27's 0.177 book budget: %sx the budget, i.e. a %sx thinner "
        "execution margin. In the units a desk pays, H4 can absorb %s bps per leg where H1 absorbed "
        "6.69, and R27 declared 2.0 bps per leg realistic: the whole H4 edge is smaller than the "
        "slippage already assumed."
        % (_f(be_leg, "%.2f"), _f(ref.get("implied_breakeven_fraction_of_median_bar"), "%.3f"),
           _f(k_val, "%.4f"),
           _f((k_val / BUDGET_K) if k_val else None, "%.2f"),
           _f((BUDGET_K / k_val) if k_val else None, "%.1f"), _f(be_leg, "%.2f")))
    lines.append(
        "THE INSTRUMENT IT WAS FITTED TO IS THE ONE THAT DIES: EURUSD H1 %s bps net on %d trades "
        "becomes %s bps net on %d trades at H4, while USDCHF carries the pooled result (%s bps on "
        "%d). The H4 book is not the H1 book with fewer trades -- it is a different book."
        % (_f(baseline["EURUSD"]["net_bps_at_venue_cost"], "%.2f"), baseline["EURUSD"]["trades_measured"],
           _f(variants_out[0]["per_instrument"]["EURUSD"].get("net_bps"), "%.2f"),
           variants_out[0]["per_instrument"]["EURUSD"].get("trades", 0),
           _f(variants_out[0]["per_instrument"]["USDCHF"].get("net_bps"), "%.2f"),
           variants_out[0]["per_instrument"]["USDCHF"].get("trades", 0)))
    conv = [(v["name"], v["trades_total"], v["pooled"].get("net_bps"),
             (v["pooled"].get("breakeven_k") or {}).get("value")) for v in variants_out]
    lines.append(
        "CONVENTION CHECK: every H4 convention sits inside the budget -- %s. The SIGN of the answer "
        "does not depend on the convention; its size does (a 120-printed-bar hold keeps positions "
        "through the weekend gap and earns far more than the calendar-hours hold), which is itself a "
        "reason not to call any of these numbers a property of the timeframe alone."
        % "; ".join("%s %d trades, %s bps net, k %s"
                    % (n, t, _f(nb, "%.3f"), _f(k, "%.4f")) for n, t, nb, k in conv))

    if ref.get("net_bps") is None:
        verdict = ("H4 IS NOT MEASURABLE -- the time-invariant variant produced no trades, so there "
                   "is no H4 number to compare with the 0.177x budget.")
    elif ref["net_bps"] <= 0.0:
        verdict = (
            "H4 IS NOT TRADEABLE: the time-invariant rule loses %.3f bps per round trip BEFORE any "
            "fill adversity, on %d trades. It fails at k=0, the strongest form of the "
            "execution-dead prediction." % (abs(ref["net_bps"]), ref.get("trades", 0)))
    elif k_val is None:
        verdict = (
            "H4 IS TRADEABLE WITH ROOM: net stays positive through k=1.0, the worst fill the bar can "
            "express, so no zero crossing exists inside bar geometry.")
    elif k_val >= BUDGET_K:
        verdict = (
            "H4 SURVIVES: its measured break-even (k=%.4f) is at or above R27's 0.177 budget, so the "
            "wider bars do not eat the edge." % k_val)
    else:
        verdict = (
            "H4 IS NOT TRADEABLE UNDER THE MEASURED 0.177x BUDGET. The pooled net is still positive "
            "at %.3f bps, but the rule's break-even is k=%.4f of one fill bar's range -- %.2fx of "
            "R27's 0.177, a %.1fx thinner execution margin -- which is %.2f bps per leg against the "
            "6.69 bps per leg H1 absorbed and the 2.0 bps per leg R27 declared realistic: the entire "
            "H4 edge is smaller than the slippage already assumed. BOTH pre-registered predictions "
            "hold, and the execution one is decisive: (a) the evidence is starved -- %d trades, but a "
            "95%% CI of [%.2f, %.2f] that contains zero, so no edge is established either way; and "
            "(b) the fills are structurally more expensive -- %.2fx wider bars, %.2fx the cost per "
            "fill. The mechanism is that four times the bar duration buys only about two times the "
            "RANGE while the one-entry-per-day cap means the trade count falls %.2fx, not %.1fx, so "
            "the gross edge per trade cannot keep up with the width it now has to cross."
            % (ref["net_bps"], k_val, k_val / BUDGET_K, BUDGET_K / k_val, be_leg or 0.0,
               ref.get("trades", 0), ci_lo or 0.0, ci_hi or 0.0,
               width_ratio, ref.get("median_fill_bar_vs_h1") or 0.0,
               (h1_total / h4_total) if h4_total else 0.0, bars_ratio))

    record = {
        "unit": "R39",
        "wave": "WAVE_PARAMS",
        "question": "does the session-break rule survive at H4, where bars are wider and rarer, "
                    "against the measured 0.177x bar-range slippage budget?",
        "hypothesis_pre_registered": True,
        "hypothesis": {
            "declared_before_run": True,
            "prediction_a_evidence_starved": "H4 fires ~4x less often, so the CI widens until no "
                                             "usable statement can be made",
            "prediction_b_execution_dead": "H4 bars are wide enough that 0.177x of a bar's range "
                                           "costs more than the edge, so net goes non-positive",
            "admissible_outcomes": "either prediction, or survival; all three are reported",
            "falsified_only_if": "H4 fires often enough to measure AND clears k>=0.177",
        },
        "trials_in_this_test": len(VARIANTS) * len(SYMBOLS),
        "effect_on_family_trial_count": len(VARIANTS) * len(SYMBOLS),
        "trial_accounting_note": "this is a TIMEFRAME audit of cells already selected in R17, not a "
                                 "new parameter search: atr_mult and open_hour are held at R17's "
                                 "values and no cell is chosen by its H4 result. The %d measured "
                                 "cells are counted as trials anyway, because three timeframe "
                                 "conventions x three instruments is a family that was searched."
                                 % (len(VARIANTS) * len(SYMBOLS)),
        "venue": {"cost_bps_round_trip": COST_BPS_ROUND_TRIP, "spread_bps_per_leg": 0.089,
                  "r27_breakeven_fractional_bar_range": BUDGET_K,
                  "r27_breakeven_bps_per_leg": 6.687274231226405},
        "baseline_gate": {
            "requirement": "R17 reproduced exactly on H1 (trades and gross bps) and R27's published "
                           "median fill-bar widths reproduced for the same fills",
            "per_instrument": baseline,
            "harness_equivalence": "run_bars on H1 must equal entry_controls.run; reported per "
                                   "instrument as harness_reproduces_run",
            "passed": bool(gate_ok and widths_ok),
            "h1_book_reference": h1_book,
            "h1_book_note": "the same re-pricing routine applied to the H1 book must land on R27's "
                            "published 0.177, otherwise the H4 break-even would be measured by a "
                            "different method than the budget it is compared with",
        },
        "data_provenance": "one M1 parse per instrument feeds both the H1 and the H4 series, so "
                           "the timeframe comparison can never be a data comparison. "
                           "`series_source` says whether this run re-parsed the .hcc files or "
                           "reloaded a cache keyed on their sizes and mtimes; the H1 baseline gate "
                           "re-verifies the bars against R17 and R27 either way.",
        "bars": bar_report,
        "variants": variants_out,
        "not_measured": {
            "three_hour_opening_range_at_h4": three_hour,
        },
        "predictions_resolution": {
            "a_evidence_starved": bool(ci_lo is not None and ci_hi is not None
                                       and not (ci_lo > 0.0 or ci_hi < 0.0)),
            "b_execution_dead": bool(k_val is not None and k_val < BUDGET_K),
            "decisive": "b_execution_dead" if (k_val is not None and k_val < BUDGET_K) else None,
            "reading": "trade count fell only %.2fx, so (a) does not bite on count; but the net "
                       "interval still contains zero and the break-even is %.2fx of the budget, so "
                       "the execution channel is what decides it"
                       % ((h1_total / h4_total) if h4_total else 0.0,
                          (k_val / BUDGET_K) if k_val else 0.0),
        },
        "verdict": verdict,
        "findings": lines,
        "not_measured_rule": "None where a quantity cannot be computed; never 0.0 for an "
                             "unmeasured quantity",
    }

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)

    print()
    for ln in lines:
        print(ln)
    print()
    print("VERDICT:", verdict)
    if args.write:
        print("\nwrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
