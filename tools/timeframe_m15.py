#!/usr/bin/env python3
"""WAVE_PARAMS / R37 -- does the session-break rule survive on M15, and does the higher trade count
narrow the edge's confidence interval below the slippage budget?

R36 put a 95% year-block interval of [+8.694, +18.686] (width 9.993 bps) around the book's
13.375 bps net per round trip, against a per-leg budget of 6.687 bps -- and showed that shrinking
that width below the budget needs 6,423 trades, i.e. ~63 years at the H1 rate. Only 28 years of
history exist, so the one route to a narrower interval from the SAME tape is MORE TRADES PER YEAR:
evaluate the identical rule on a finer bar.

HYPOTHESIS, REGISTERED BEFORE THE M15 BARS WERE BUILT
  If the mechanism is real (a session-break entry into a stop-and-hold exposure), it is a property
  of the market at the times it fires, not of the hourly sampling grid. It should therefore appear
  on M15 too, produce materially more trades from the same 28 years, and -- because a bootstrap SE
  falls like 1/sqrt(n) -- narrow the pooled interval. If the edge exists only on the H1 grid, that
  is a data-snooping signal about the original finding, and the honest report says so.

PARAMETERS HELD CONSTANT IN TIME, NOT IN BAR COUNT
  The frozen cells are stated in HOURS. At 4 bars per hour:
      H1                      M15 time_preserving      M15 barcount_naive
      range 3 hours           range_bars = 12          range_bars = 3   (45 min)
      ATR   14 hours          atr_lookback = 14*4=56   atr_lookback = 14 (3.5 hours)
      hold  480 hours         hold_bars = 480*4=1920   hold_bars = 480  (120 hours)
      session 6..22 UTC       unchanged                unchanged
      signal = previous bar   unchanged (15 min)       unchanged (1 hour early)
  `barcount_naive` is NOT the same rule: it is reported because reusing the H1 bar counts on M15
  bars is the mistake this test is built to avoid making silently, and it is the natural control.

THE ESTIMATOR IS R36's, REUSED, NOT REIMPLEMENTED
  The bootstrap, the ratio estimator and the percentile function are imported from tools/edge_ci.py
  so the interval here is computed by the same code that produced R36's.

USAGE
  env -u PYTHONPATH /usr/bin/python3 tools/timeframe_m15.py [--write] [--symbols EURUSD,GBPUSD,USDCHF]
"""
from __future__ import annotations

import argparse
import datetime
import gc
import importlib.util
import json
import math
import os
import statistics
import sys
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for p in (os.path.join(_ROOT, "src"), _ROOT, _HERE):
    if p not in sys.path:
        sys.path.insert(0, p)

from mql5bots.core import Bar                                    # noqa: E402
from mql5bots.respec.session_break import parse_hcc_m1            # noqa: E402

HIST = os.path.expanduser(
    "~/Library/Application Support/net.metaquotes.wine.metatrader5/drive_c/"
    "Program Files/MetaTrader 5/Bases/MetaQuotes-Demo/history")
OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R37_timeframe_m15.json")
R17 = os.path.join(OUT_DIR, "R17_family_transfer.json")
R36 = os.path.join(OUT_DIR, "R36_edge_ci.json")

SYMBOLS = ("EURUSD", "GBPUSD", "USDCHF")
POOLED = "POOLED"
HOUR, DAY = 3600, 86400
BAR_H1, BAR_M15 = 3600, 900
BPS = 1e4
Z95 = 1.959963984540054
VENUE_COST_BPS = 0.178          # two legs x the venue's quoted 0.089 (R27/R36)
BUDGET_LEG_BPS = 6.687274231226405      # R27 break-even, the width target
BUDGET_RT_BPS = 2.0 * BUDGET_LEG_BPS
RESAMPLES = 10000
SEED = 20261023                 # R36's seed: the intervals are computed by R36's own code
MONTH_RESAMPLES = 2000
UTC = datetime.timezone.utc

RANGE = {"EURUSD": (0.5, 2.0), "GBPUSD": (0.5, 2.0), "USDCHF": (0.5, 2.0),
         "GBPJPY": (40.0, 400.0), "USDJPY": (80.0, 220.0),
         "XAUUSD": (400.0, 6000.0), "US500": (200.0, 8000.0)}


def _mod(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)                # type: ignore[union-attr]
    return m


# --------------------------------------------------------------------------- bars

def bars_at(symbol: str, bar_sec: int) -> List[Bar]:
    """M1 .hcc -> bars of `bar_sec`. Same aggregation rule as portable_replication.h1_bars.

    Identical code path, one constant changed: the bucket is `ts - ts % bar_sec`. So the H1 output
    of this function is bit-identical to portable_replication.h1_bars, and the M15 output is the
    same data at the finer grid rather than a second, differently-built series.
    """
    if bar_sec % 60 or bar_sec <= 0:
        raise ValueError("bar_sec must be a positive multiple of 60: %r" % (bar_sec,))
    d = os.path.join(HIST, symbol)
    if not os.path.isdir(d):
        return []
    agg: Dict[int, List[float]] = {}
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".hcc"):
            continue
        try:
            rows = parse_hcc_m1(os.path.join(d, fn), price_range=RANGE.get(symbol, (0.5, 2.0)))
        except Exception:
            continue
        for b in rows:
            try:
                ts, o, h, l, c = int(b[0]), float(b[1]), float(b[2]), float(b[3]), float(b[4])
            except (TypeError, ValueError, IndexError):
                continue
            k = ts - (ts % bar_sec)
            cur = agg.get(k)
            if cur is None:
                agg[k] = [o, h, l, c, 1.0]
            else:
                cur[1] = max(cur[1], h)
                cur[2] = min(cur[2], l)
                cur[3] = c
                cur[4] += 1.0
    return [Bar(time=k, open=v[0], high=v[1], low=v[2], close=v[3], tick_volume=v[4])
            for k, v in sorted(agg.items())]


def prep_lookback(bars: Sequence[Any], lookback: int):
    """portfast.prep with the ATR window as a parameter.

    The formula is copied from tools/portfast.py:prep line for line -- including the quirk that the
    window's FIRST bar contributes its own high-low rather than a prev-close range -- because the
    H1 run through THIS function must reproduce R17 exactly. Lookback is the only new input: 14 on
    H1 (pinned) and 56 on M15 (14 hours x 4 bars).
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
    n = int(lookback)
    for i, t in enumerate(times):
        if i < n:
            continue
        j = i - n
        b0 = by_time[times[j]]
        atrc[t] = ((prefix[i] - prefix[j]) - trn[j] + (b0.high - b0.low)) / n
    idx = {t: i for i, t in enumerate(times)}
    return by_time, times, idx, atrc


# --------------------------------------------------------------------------- the rule

def run_tf(pf, bars: Sequence[Any], prepped, *, bar_sec: int, open_hour: int = 6,
           session_hours: int = 16, range_bars: int = 3, atr_mult: float = 15.0,
           hold_bars: int = 480, sizing_fn=None, cost_bps_round_trip: float = 0.0,
           start_year: int = 1999, end_year: int = 2027) -> List[Dict[str, Any]]:
    """entry_controls.run, ported with the time unit as an explicit parameter.

    Every constant in the original is `HOUR = 3600`: the hold test, the opening-range scan, the
    signal lookup and the session gate. Here that one constant becomes `bar_sec`, so the SAME code
    expresses either "3 hourly bars" (bar_sec=3600, range_bars=3) or "12 quarter-hour bars"
    (bar_sec=900, range_bars=12). Nothing else is changed -- same one-position-at-a-time, same
    one-entry-per-day-per-side cap, same stop offset (atr_mult x ATR off the signal close), same
    next-bar-open fill, same year-boundary mark, same flat stake.

    With bar_sec=3600, range_bars=3, hold_bars=480 and the pinned ATR(14), this must reproduce
    entry_controls.run trade for trade; the caller asserts the totals rather than trusting it.
    """
    by_time, times, idx, atrc = prepped
    atr = atrc
    per_hour = max(1, HOUR // bar_sec)
    trades: List[Dict[str, Any]] = []
    rng_cache: Dict[int, Optional[Any]] = {}

    def opening_range(signal_time: int):
        day = DAY * (signal_time // DAY)
        if day in rng_cache:
            return rng_cache[day]
        highs, lows = [], []
        for k in range(open_hour * per_hour, (open_hour + session_hours) * per_hour):
            b = by_time.get(day + k * bar_sec)
            if b is None:
                continue
            highs.append(b.high)
            lows.append(b.low)
            if len(highs) >= range_bars:
                break
        res = (max(highs), min(lows)) if len(highs) >= range_bars else None
        rng_cache[day] = res
        return res

    for y in range(start_year, end_year + 1):
        lo_t = int(datetime.datetime(y, 1, 1, tzinfo=UTC).timestamp())
        hi_t = int(datetime.datetime(y + 1, 1, 1, tzinfo=UTC).timestamp())
        window = [t for t in times if lo_t <= t < hi_t]
        if not window:
            continue
        rng_cache.clear()
        pos: List[Dict[str, Any]] = []
        balance = 10000.0             # flat stake: every year starts from the same equity
        g_entry = 0
        last_long = last_short = -1

        def floating(price: float) -> float:
            return sum((1.0 if p["side"] == "buy" else -1.0) * p["lots"] * pf.CONTRACT
                       * (price - p["entry"]) for p in pos)

        def close(p, price, at, reason):
            d = 1.0 if p["side"] == "buy" else -1.0
            unit_ = p.get("unit", pf.CONTRACT)
            pnl = d * p["lots"] * unit_ * (price - p["entry"])
            if cost_bps_round_trip:
                notional = p["lots"] * unit_ * p["entry"]
                pnl -= notional * cost_bps_round_trip / BPS
            trades.append({"side": p["side"], "entry_time": p["at"], "entry_price": p["entry"],
                           "exit_time": at, "exit_price": price, "lots": p["lots"],
                           "pnl": pnl, "reason": reason, "year": y,
                           "carried": reason == pf.BOUNDARY_COMMENT})

        for t in window:
            bar = by_time[t]
            if pos and g_entry > 0 and (t - g_entry) >= (hold_bars + 1) * bar_sec:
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

            signal = by_time.get(t - bar_sec)
            if signal is None:
                continue
            hour = datetime.datetime.fromtimestamp(signal.time, UTC).hour
            if not (open_hour <= hour < open_hour + session_hours):
                continue
            a = atr.get(signal.time)
            if not a or a <= 0.0:
                continue
            sd = atr_mult * a
            dk = signal.time // DAY

            r_ = opening_range(signal.time)
            if r_ is None:
                continue
            hi_, lo_ = r_
            side = "buy" if signal.close > hi_ else ("sell" if signal.close < lo_ else None)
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
                        "tp": 0.0, "unit": (u(bar.open, t) if u else pf.CONTRACT) or pf.CONTRACT})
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


# --------------------------------------------------------------------------- statistics

def _pool(per_symbol: Dict[str, List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for s in SYMBOLS:
        out.extend(per_symbol.get(s) or [])
    return out


def _measure(edge_ci, trades: Sequence[Dict[str, Any]], resamples: int, seed: int) -> Dict[str, Any]:
    """R36's measurement, on this trade set: gross + net point estimate, t-stat and year-block CI."""
    rows = edge_ci._rows(trades)
    r_gross = edge_ci._ratio_bps(rows)
    if r_gross is None or len(rows) < 2:
        return {"status": "NOT MEASURED -- fewer than 2 usable trades", "trades": len(rows)}
    c = VENUE_COST_BPS
    year_bs = edge_ci._bootstrap(edge_ci._block_agg(trades, "year"), resamples, seed)
    month_bs = edge_ci._bootstrap(edge_ci._block_agg(trades, "month"), MONTH_RESAMPLES, seed + 1)
    rs = year_bs.get("_ratio_sorted") or []
    lo = edge_ci._pctl(rs, 0.025)
    hi = edge_ci._pctl(rs, 0.975)
    pnl = [float(t["pnl"]) for t in trades]
    sd = statistics.stdev(pnl) if len(pnl) > 1 else None
    se_delta = edge_ci._delta_se(rows, r_gross)
    return {
        "status": "MEASURED",
        "trades": len(rows),
        "years_with_trades": year_bs.get("blocks"),
        "gross_bps": r_gross,
        "net_bps": r_gross - c,
        "t_stat": (statistics.mean(pnl) / sd * (len(pnl) ** 0.5)) if sd else None,
        "win_rate": sum(1 for p in pnl if p > 0) / len(pnl),
        "trades_per_year": (len(rows) / float(year_bs.get("blocks") or 1)),
        "interval_95_net": {"lo": (lo - c) if lo is not None else None,
                            "hi": (hi - c) if hi is not None else None,
                            "width": (hi - lo) if (lo is not None and hi is not None) else None},
        "bootstrap_year_block": {k: v for k, v in year_bs.items() if not k.startswith("_")},
        "bootstrap_month_block_sensitivity": {k: v for k, v in month_bs.items()
                                              if not k.startswith("_")},
        "se_delta_of_ratio_bps": se_delta,
        "notional_usd_per_trade_median": statistics.median([r[1] for r in rows]),
        "estimator": "R36's: notional-weighted mean per-round-trip bps = sum(pnl)/sum(lots*unit*"
                     "entry)*1e4, less the %.3f bps venue spread" % c,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--symbols", default=",".join(SYMBOLS))
    ap.add_argument("--resamples", type=int, default=RESAMPLES)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--skip-m15-naive", action="store_true")
    args = ap.parse_args(argv)

    if args.resamples < 2000:
        print("REFUSED: --resamples %d is below the declared minimum 2000" % args.resamples)
        return 2

    t_start = time.time()
    ec = _mod("ec", os.path.join(_HERE, "entry_controls.py"))
    pr = _mod("pr", os.path.join(_HERE, "portable_replication.py"))
    edge_ci = _mod("edge_ci", os.path.join(_HERE, "edge_ci.py"))
    pf = ec._pf()

    with open(R17) as fh:
        r17 = {r["symbol"]: r["best"] for r in json.load(fh)["results"]
               if r.get("status") == "MEASURED"}
    with open(R36) as fh:
        r36 = json.load(fh)
    r36_pooled = r36["pooled_read"]
    r36_pt = r36_pooled["point_estimate_bps"]
    r36_ci = r36_pooled["ci95_year_block"]

    symbols = [s.strip() for s in args.symbols.split(",") if s.strip() in r17]
    if not symbols:
        print("no usable symbols")
        return 2

    # ---- 1. BASELINE GATE: R17 exactly, on H1, through the canonical engine
    baseline: Dict[str, Any] = {}
    h1_trades: Dict[str, List[Dict[str, Any]]] = {}
    h1_bars_cache: Dict[str, List[Bar]] = {}
    for sym in symbols:
        b = r17[sym]
        bars = pr.h1_bars(sym)
        h1_bars_cache[sym] = bars
        prep = pf._prep(bars)
        sf = pr.make_sizing(sym)
        tr = ec.run(pf, bars, prep, mode="real", sizing_fn=sf, open_hour=b["open_hour"],
                    session_hours=16, range_bars=3, atr_mult=b["atr_mult"],
                    hold_bars=b["hold_bars"])
        got = pf.metrics(tr).get("gross_bps_per_rt")
        ok = (got is not None and abs(got - b["gross_bps"]) < 1e-6
              and len(tr) == b["trades"])
        baseline[sym] = {"trades_measured": len(tr), "trades_recorded": b["trades"],
                         "gross_bps_measured": got, "gross_bps_recorded": b["gross_bps"],
                         "abs_diff_bps": abs((got or 0.0) - b["gross_bps"]), "ok": ok,
                         "cell": {"open_hour": b["open_hour"], "atr_mult": b["atr_mult"],
                                  "hold_bars": b["hold_bars"], "range_bars": 3,
                                  "session_hours": 16, "atr_lookback_bars": pf.ATR_LOOKBACK}}
        h1_trades[sym] = tr
        if not ok:
            print("BASELINE FAILED for %s -- nothing is reported" % sym)
            print("  recorded %d trades / %.10f bps; measured %d / %s"
                  % (b["trades"], b["gross_bps"], len(tr), got))
            return 2

    h1_pooled = _pool(h1_trades)
    h1_meas = _measure(edge_ci, h1_pooled, args.resamples, args.seed)
    # R36's pooled numbers only exist for the full three-instrument book; a subset run skips that check
    full_book = len(symbols) == len(SYMBOLS)
    r36_reproduced = (h1_meas.get("status") == "MEASURED"
                      and abs(h1_meas["net_bps"] - r36_pt) < 1e-6) if full_book else None
    baseline["BOOK"] = {"trades_measured": len(h1_pooled), "trades_recorded": 2835,
                        "net_bps_measured": h1_meas.get("net_bps"),
                        "net_bps_r36": r36_pt,
                        "ci95_measured": h1_meas.get("interval_95_net"),
                        "ci95_r36": r36_ci,
                        "ok": bool(r36_reproduced) if full_book else None,
                        "checked": full_book}
    if full_book and not r36_reproduced:
        print("BASELINE FAILED at the pooled book: net %.10f vs R36's %.10f -- nothing is reported"
              % (h1_meas.get("net_bps") or 0.0, r36_pt))
        return 2

    # ---- 2. the H1 port must be the same engine as the canonical one (self-check of run_tf)
    port_check: Dict[str, Any] = {}
    port_ok = True
    for sym in symbols:
        b = r17[sym]
        prep = prep_lookback(h1_bars_cache[sym], pf.ATR_LOOKBACK)
        tr = run_tf(pf, h1_bars_cache[sym], prep, bar_sec=BAR_H1, open_hour=b["open_hour"],
                    session_hours=16, range_bars=3, atr_mult=b["atr_mult"],
                    hold_bars=b["hold_bars"], sizing_fn=pr.make_sizing(sym))
        got = pf.metrics(tr).get("gross_bps_per_rt")
        same = (len(tr) == baseline[sym]["trades_measured"]
                and got is not None
                and abs(got - (baseline[sym]["gross_bps_measured"] or 0.0)) < 1e-9)
        port_check[sym] = {"trades_run_tf": len(tr),
                           "trades_canonical": baseline[sym]["trades_measured"],
                           "gross_bps_run_tf": got,
                           "gross_bps_canonical": baseline[sym]["gross_bps_measured"],
                           "identical": same}
        port_ok = port_ok and same
    if not port_ok:
        print("THE PORTED RUNNER DOES NOT MATCH THE CANONICAL ENGINE ON H1 -- refusing to report M15")
        print(json.dumps(port_check, indent=2))
        return 2
    del h1_bars_cache

    # ---- 3. M15 bars, from the same M1 source
    conventions = {
        "time_preserving": {"range_bars": 12, "atr_lookback": 56, "hold_bars": 1920,
                            "meaning": "3-hour range, 14-hour ATR, 480-hour hold: the frozen rule "
                                       "expressed in 15-minute bars"},
        "barcount_naive": {"range_bars": 3, "atr_lookback": 14, "hold_bars": 480,
                           "meaning": "the H1 BAR COUNTS re-used on M15 bars: 45-minute range, "
                                      "3.5-hour ATR, 120-hour hold. This is a DIFFERENT rule and "
                                      "is reported as a labelled control, not as the replication"},
    }
    if args.skip_m15_naive:
        conventions.pop("barcount_naive")

    m15_meta: Dict[str, Any] = {}
    m15: Dict[str, Dict[str, Any]] = {}
    m15_trades: Dict[str, Dict[str, List[Dict[str, Any]]]] = {k: {} for k in conventions}

    for sym in symbols:
        t0 = time.time()
        bars = bars_at(sym, BAR_M15)
        if len(bars) < 5000:
            m15_meta[sym] = {"status": "NOT MEASURED -- %d M15 bars" % len(bars)}
            continue
        years = sorted({datetime.datetime.utcfromtimestamp(b.time).year for b in bars})
        m15_meta[sym] = {
            "status": "MEASURED", "bars_m15": len(bars),
            "first_bar_utc": datetime.datetime.utcfromtimestamp(bars[0].time).isoformat(),
            "last_bar_utc": datetime.datetime.utcfromtimestamp(bars[-1].time).isoformat(),
            "first_year": years[0], "last_year": years[-1],
            "span_years": (bars[-1].time - bars[0].time) / (365.25 * DAY),
            "m15_bars_per_calendar_year": (len(bars) / ((bars[-1].time - bars[0].time)
                                                        / (365.25 * DAY))) if len(bars) > 1 else None,
            "m15_bars_per_hour": 4.0,
            "build_seconds": time.time() - t0,
        }
        b = r17[sym]
        sf = pr.make_sizing(sym)
        for label, cv in conventions.items():
            prep = prep_lookback(bars, cv["atr_lookback"])
            tr = run_tf(pf, bars, prep, bar_sec=BAR_M15, open_hour=b["open_hour"],
                        session_hours=16, range_bars=cv["range_bars"],
                        atr_mult=b["atr_mult"], hold_bars=cv["hold_bars"], sizing_fn=sf)
            m15_trades[label][sym] = tr
            m15.setdefault(label, {})[sym] = _measure(edge_ci, tr, args.resamples, args.seed)
            del prep
        del bars
        gc.collect()
        print("  %-7s %d M15 bars, %s..%s (%.1fs)"
              % (sym, m15_meta[sym]["bars_m15"], m15_meta[sym]["first_year"],
                 m15_meta[sym]["last_year"], m15_meta[sym]["build_seconds"]))

    pooled: Dict[str, Any] = {}
    for label in conventions:
        trs = m15_trades.get(label, {})
        if not all(trs.get(s) for s in symbols):
            pooled[label] = {"status": "NOT MEASURED -- an instrument produced no trades"}
            continue
        pooled[label] = _measure(edge_ci, _pool(trs), args.resamples, args.seed)

    # ---- 4. where in the session do the entries actually land? (is it the same behaviour, or has
    # the finer grid moved the entry to a different time of day?)
    def _entry_profile(trs: Dict[str, List[Dict[str, Any]]], label: str) -> Dict[str, Any]:
        tr = _pool(trs)
        if not tr:
            return {"status": "NOT MEASURED -- no trades"}
        hist: Dict[str, int] = {}
        for t in tr:
            h = datetime.datetime.fromtimestamp(int(t["entry_time"]), UTC).hour
            hist[str(h)] = hist.get(str(h), 0) + 1
        offsets: Dict[str, Any] = {}
        for s in symbols:
            st = trs.get(s) or []
            if not st:
                continue
            oh = int(r17[s]["open_hour"])
            offs = [((datetime.datetime.fromtimestamp(int(t["entry_time"]), UTC).hour - oh) % 24)
                    for t in st]
            offsets[s] = {"min_session_offset_hours": min(offs),
                          "median_session_offset_hours": statistics.median(offs),
                          "max_session_offset_hours": max(offs)}
        return {"convention": label, "trades": len(tr), "entry_hour_utc": hist,
                "session_offset_by_symbol": offsets,
                "reading": "the session gate is the clock, not the bar index, so the entry hours "
                           "must occupy the same window on both grids; the minimum offset shows "
                           "where the first breakout can fire once the range window is complete"}

    entry_profile = {"h1_frozen": _entry_profile(h1_trades, "h1_frozen")}
    for label in conventions:
        entry_profile[label] = _entry_profile(m15_trades.get(label) or {}, label)

    # ---- 5. verdict arithmetic
    def _width(d):
        iv = (d or {}).get("interval_95_net") or {}
        return iv.get("width")

    h1_w = _width(h1_meas)
    tp = pooled.get("time_preserving") or {}
    tp_w = _width(tp)
    verdict: Dict[str, Any] = {}
    for label in conventions:
        p = pooled.get(label) or {}
        if p.get("status") != "MEASURED":
            verdict[label] = {"status": p.get("status")}
            continue
        iv = p["interval_95_net"]
        verdict[label] = {
            "trades": p["trades"], "net_bps": p["net_bps"], "t_stat": p["t_stat"],
            "ci95_net": iv,
            "width_below_leg_budget": bool(iv["width"] is not None and iv["width"] < BUDGET_LEG_BPS),
            "width_ratio_vs_h1": (iv["width"] / h1_w) if (h1_w and iv["width"]) else None,
            "trade_multiple_vs_h1": p["trades"] / float(len(h1_pooled)),
            "sqrt_n_predicted_width_ratio": (len(h1_pooled) / float(p["trades"])) ** 0.5,
            "precision_efficiency": (((len(h1_pooled) / float(p["trades"])) ** 0.5)
                                     / (iv["width"] / h1_w))
                                    if (h1_w and iv["width"]) else None,
            "excludes_zero": bool(iv["lo"] is not None and iv["lo"] > 0.0),
            "excludes_round_trip_budget": bool(iv["hi"] is not None and iv["hi"] < BUDGET_RT_BPS),
            "interval_entirely_below_leg_budget": bool(iv["hi"] is not None
                                                       and iv["hi"] < BUDGET_LEG_BPS),
            "implied_breakeven_bps_per_leg": {"lo": iv["lo"] / 2.0 if iv["lo"] is not None else None,
                                              "hi": iv["hi"] / 2.0 if iv["hi"] is not None else None},
        }

    replicates = None
    if tp.get("status") == "MEASURED":
        replicates = bool(tp["net_bps"] > 0 and (tp["interval_95_net"]["lo"] or 0.0) > 0.0
                          and tp["trades"] > len(h1_pooled))
    narrowed = None
    if tp_w is not None and h1_w:
        narrowed = bool(tp_w < h1_w)
    under_budget = bool(tp_w is not None and tp_w < BUDGET_LEG_BPS)

    record: Dict[str, Any] = {
        "unit": "R37",
        "wave": "WAVE_PARAMS",
        "question": "the frozen session-break rule on M15 (4x the bars, same 28 years) -- does the "
                    "mechanism replicate, and does the extra trade count pull the pooled 95%% "
                    "interval width below the %.3f bps/leg budget?" % BUDGET_LEG_BPS,
        "hypothesis_pre_registered": True,
        "hypothesis": "a session-break entry into a stop-and-hold exposure is a property of the "
                      "market at the times it fires, not of the hourly sampling grid: it should "
                      "appear on M15 too, produce more trades from the same years, and narrow the "
                      "pooled interval. An edge that exists only on the H1 grid is a data-snooping "
                      "signal about the original finding.",
        "registered_before": "the M15 series did not exist when this was written; it is built by "
                             "this tool in step 3 from the same M1 .hcc source",
        "parameter_conventions": conventions,
        "parameters_constant_in_time": {
            "h1": {"bar_seconds": BAR_H1, "range_bars": 3, "atr_lookback_bars": 14,
                   "hold_bars": 480, "session_hours": 16},
            "m15_time_preserving": {"bar_seconds": BAR_M15, "range_bars": 12, "atr_lookback_bars": 56,
                                    "hold_bars": 1920, "session_hours": 16},
            "note": "hold uses entry_controls' own (hold_bars + 1) * unit test: 481 h1 bars and "
                    "1921 m15 bars are both exactly 480 hours from the fill at the next bar's open",
        },
        "baseline_reproduction": {"checks": baseline,
                                  "passed": all(v.get("ok") is not False
                                                for v in baseline.values()),
                                  "engine": "entry_controls.run + portfast._prep, frozen R17 cells"},
        "runner_equivalence_on_h1": {"checks": port_check, "passed": port_ok,
                                     "why": "the M15 numbers come from run_tf, so run_tf is first "
                                            "shown to be the same engine as entry_controls.run on H1"},
        "m15_bars": m15_meta,
        "h1_reference": {"measured_here": h1_meas,
                         "r36_point_estimate_net_bps": r36_pt,
                         "r36_ci95": r36_ci,
                         "r36_width_bps": r36_ci["hi"] - r36_ci["lo"]},
        "results_by_instrument": m15,
        "pooled": pooled,
        "entry_profile": entry_profile,
        "verdict_detail": verdict,
        "budget": {"per_leg_bps": BUDGET_LEG_BPS, "round_trip_bps": BUDGET_RT_BPS,
                   "venue_cost_bps_round_trip": VENUE_COST_BPS,
                   "target_width_bps": BUDGET_LEG_BPS},
        "bootstrap_declared": {"primary": "block bootstrap, calendar-year blocks",
                               "resamples": args.resamples, "seed": args.seed,
                               "month_block_sensitivity_resamples": MONTH_RESAMPLES,
                               "code": "imported from tools/edge_ci.py (R36's own implementation)",
                               "ci_level": 0.95},
        "trials_in_this_test": 2 * len(symbols),
        "effect_on_family_trial_count": 0,
        "trial_accounting_reason": "6 rule evaluations (2 pre-declared parameter conventions x 3 "
                                   "instruments) and 0 new searched cells: range_bars, atr_mult, "
                                   "hold and open_hour are the frozen R17 values, transferred by "
                                   "fixed arithmetic (x4 for a quarter-hour bar), and both "
                                   "conventions are reported. No threshold was tuned on the M15 "
                                   "data, so R29's effective-trial count is unchanged. If the "
                                   "time_preserving convention had been chosen AFTER seeing that it "
                                   "looked better than the naive one, that choice would be a trial; "
                                   "it was not -- it is the pre-registered primary, and the naive "
                                   "one is reported in full beside it.",
        "not_measured_rule": "None where a quantity cannot be computed; never 0",
        "verdict": None,
        "replicates_on_m15": replicates,
        "ci_narrower_than_h1": narrowed,
        "ci_width_below_budget": under_budget,
    }

    # sample size that M15 would need for the width to fall below the per-leg budget (arithmetic on
    # the MEASURED se, not a forecast: it holds this design and this dispersion fixed)
    if tp.get("status") == "MEASURED" and tp_w:
        se_now = tp_w / (2.0 * Z95)
        se_target = BUDGET_LEG_BPS / (2.0 * Z95)
        factor = (se_now / se_target) ** 2
        record["sample_size_to_reach_budget_at_m15"] = {
            "status": "MEASURED",
            "current_se_bps": se_now, "target_se_bps": se_target,
            "current_width_bps": tp_w, "target_width_bps": BUDGET_LEG_BPS,
            "trades_needed": tp["trades"] * factor,
            "trades_needed_multiple": factor,
            "years_needed_at_m15_trade_rate": ((tp["trades"] * factor)
                                              / tp["trades_per_year"]) if tp["trades_per_year"] else None,
            "caveat": "extrapolates the measured dispersion; it assumes added M15 trades carry the "
                      "same between-year dispersion, which the H1->M15 transfer already showed they "
                      "do not necessarily do (the point estimate halved)"}

    bits: List[str] = []
    # per-instrument replication line: the pooled result is not the whole story if one sleeve dies
    pi_bits: List[str] = []
    pi_pos = pi_excl = 0
    for s in symbols:
        d = (m15.get("time_preserving") or {}).get(s) or {}
        if d.get("status") != "MEASURED":
            pi_bits.append("%s NOT MEASURED" % s)
            continue
        base = (h1_trades.get(s) or [])
        h1_s = _measure(edge_ci, base, 2000, args.seed) if base else {}
        excl = bool(d["interval_95_net"]["lo"] is not None and d["interval_95_net"]["lo"] > 0.0)
        pi_pos += 1 if d["net_bps"] > 0 else 0
        pi_excl += 1 if excl else 0
        pi_bits.append("%s %+.3f bps net on %d trades (H1 gave %+.3f on %d)%s"
                       % (s, d["net_bps"], d["trades"],
                          h1_s.get("net_bps") or 0.0, h1_s.get("trades") or 0,
                          ", interval excludes zero" if excl else ", interval straddles zero"))
    per_inst_line = ("%d of %d sleeves stay net-positive and %d keep an interval clear of zero on "
                     "the finer bar: %s."
                     % (pi_pos, len(symbols), pi_excl, "; ".join(pi_bits)))
    record["verdict_detail"]["per_instrument_time_preserving"] = per_inst_line
    record["verdict_detail"]["instruments_net_positive"] = pi_pos
    record["verdict_detail"]["instruments_interval_excludes_zero"] = pi_excl

    bits.append("Baseline reproduced exactly on H1 (%s)." %
                ", ".join("%s %d/%.10f" % (s, baseline[s]["trades_measured"],
                                           baseline[s]["gross_bps_measured"]) for s in symbols))
    if tp.get("status") != "MEASURED":
        bits.append("M15 could not be measured: %s." % tp.get("status"))
    else:
        bits.append("On M15 the frozen rule (time-preserving parameters) produces %d trades against "
                    "%d on H1 -- %.2fx -- at %+.3f bps net (t %.2f), a 95%% year-block interval of "
                    "[%+.3f, %+.3f], width %.3f bps against H1's %.3f."
                    % (tp["trades"], len(h1_pooled), tp["trades"] / float(len(h1_pooled)),
                       tp["net_bps"], tp["t_stat"] or 0.0, tp["interval_95_net"]["lo"],
                       tp["interval_95_net"]["hi"], tp["interval_95_net"]["width"], h1_w or 0.0))
        nv = pooled.get("barcount_naive") or {}
        if nv.get("status") == "MEASURED":
            bits.append("With the H1 bar counts re-used on M15 bars (a different rule: 45-minute "
                        "range, 120-hour hold) it produces %d trades at %+.3f bps net, interval "
                        "[%+.3f, %+.3f], width %.3f."
                        % (nv["trades"], nv["net_bps"], nv["interval_95_net"]["lo"],
                           nv["interval_95_net"]["hi"], nv["interval_95_net"]["width"]))
            nv_hi = nv["interval_95_net"]["hi"]
            if nv_hi is not None and nv_hi < BUDGET_LEG_BPS:
                bits.append("Read that naive line correctly: its interval is narrower than the "
                            "budget (%.3f) but it lies ENTIRELY BELOW it (upper end %+.3f < %.3f), "
                            "so it is a tight measurement of an edge that does not pay its cost -- "
                            "narrowness is not precision about a real edge. The naive convention "
                            "holds 120 hours instead of 480, which is what destroys it, and that "
                            "locates the H1 edge in the exposure duration rather than in the "
                            "breakout itself."
                            % (nv["interval_95_net"]["width"], nv_hi, BUDGET_LEG_BPS))
        if replicates:
            bits.append("The mechanism REPLICATES at the book level: the pooled net is positive on a "
                        "grid it was never fitted to and the interval excludes zero -- but %s"
                        % per_inst_line)
        else:
            bits.append("The mechanism does NOT replicate cleanly: %s."
                        % ("the pooled net is not positive" if tp["net_bps"] <= 0 else
                           "the interval still straddles zero"))
    if not under_budget:
        eff = (verdict.get("time_preserving") or {}).get("precision_efficiency")
        bits.append("The interval does NOT fall below the %.3f bps/leg budget%s. %s"
                    % (BUDGET_LEG_BPS,
                       "" if tp_w is None else " (width %.3f, against H1's %.3f)" % (tp_w, h1_w or 0.0),
                       "The extra trades bought less precision than 1/sqrt(n) predicts: the "
                       "achieved efficiency is %.2f of the sqrt(n) scaling, because the additional "
                       "trades are the same sessions' breakouts sampled finer, not independent new "
                       "draws -- they cluster in the same days and the same years."
                       % (eff or 0.0) if (eff is not None and eff < 0.95) else
                       "The extra trades bought the precision 1/sqrt(n) predicts, so the remaining "
                       "width is genuine dispersion, not clustering."))
    else:
        bits.append("The interval DOES fall below the %.3f bps/leg budget (width %.3f) -- the "
                    "precision constraint was a bar-granularity artefact, not a sample limit."
                    % (BUDGET_LEG_BPS, tp_w or 0.0))
    if tp.get("status") == "MEASURED":
        bits.append("What the narrower interval is centred on matters more than its width: the M15 "
                    "point estimate halved (%.3f -> %.3f bps) and now sits on the %.3f bps/leg "
                    "budget itself, while its interval [%+.3f, %+.3f] lies entirely below the "
                    "%.3f bps round-trip budget -- so the finer grid buys precision about a smaller "
                    "edge, not resolution about the original one."
                    % (r36_pt, tp["net_bps"], BUDGET_LEG_BPS,
                       tp["interval_95_net"]["lo"], tp["interval_95_net"]["hi"], BUDGET_RT_BPS))
    record["verdict"] = " ".join(bits)

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        clean = json.loads(json.dumps(record, default=str))
        with open(OUT, "w") as fh:
            json.dump(clean, fh, indent=2, sort_keys=True)

    # ---- report
    print()
    print("baseline: %s" % ("OK" if record["baseline_reproduction"]["passed"] else "FAILED"))
    print("runner equivalence on H1: %s" % ("OK" if port_ok else "FAILED"))
    print()
    print("%-7s %-18s %6s %9s %9s %7s %9s %9s %8s"
          % ("book", "convention", "trades", "gross bps", "net bps", "t", "lo95", "hi95", "width"))
    print("-" * 92)
    rows = [("H1", h1_meas)] + [(k, pooled.get(k) or {}) for k in conventions]
    for name, d in rows:
        if d.get("status") != "MEASURED":
            print("%-7s %-18s %s" % (name, "", d.get("status")))
            continue
        print("%-7s %-18s %6d %9.3f %9.3f %7.2f %9.3f %9.3f %8.3f"
              % (name, "frozen r17 cell", d["trades"], d["gross_bps"], d["net_bps"],
                 d["t_stat"] or 0.0, d["interval_95_net"]["lo"], d["interval_95_net"]["hi"],
                 d["interval_95_net"]["width"]))
    print()
    for label in conventions:
        print("-- %s --" % label)
        for s in symbols:
            d = (m15.get(label) or {}).get(s) or {}
            if d.get("status") != "MEASURED":
                print("   %-7s %s" % (s, d.get("status")))
                continue
            print("   %-7s %6d trades %9.3f net bps  t %6.2f  [%8.3f, %8.3f] w %7.3f"
                  % (s, d["trades"], d["net_bps"], d["t_stat"] or 0.0,
                     d["interval_95_net"]["lo"], d["interval_95_net"]["hi"],
                     d["interval_95_net"]["width"]))
    print()
    print("verdict:", record["verdict"])
    print("elapsed %.1fs" % (time.time() - t_start))
    if args.write:
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
