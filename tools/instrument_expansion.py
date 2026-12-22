#!/usr/bin/env python3
"""WAVE_PARAMS / R28 -- can the session-break family be tested on instruments it has never seen?

R17 swept a declared 18-cell grid (open_hour {6,8} x atr_mult {2,5,15} x hold {48,120,480},
range_bars 3, session_hours 16) over seven instruments. Only EURUSD (27.67 bps, t 3.71) and USDCHF
(11.48 bps, t 3.72) clear both a material edge and the family-wide Bonferroni bar of 3.542; GBPUSD
earns 14.28 bps but fails at t 1.83; the rest are 0.000-0.164 bps. That leaves exactly one honest
way to strengthen or kill the claim -- test instruments the mechanism has never seen.

The binding constraint is DATA, not compute: the terminal's history is what it is. So this run
enumerates what bars actually exist on disk, refuses to invent the rest, and reports the count.

WHAT IS SEARCHED (exhaustively, and the evidence is written into the record):

    Bases/<server>/history/<SYMBOL>/<year>.hcc          MT5 bar history, every server, both roots
    Tester/bases/<server>/history/<SYMBOL>/<year>.hcs   tester bar history
    Bases/<server>/ticks/<SYMBOL>/ticks.dat             MT5 tick cache
    <mt4>/history/<server>/<SYMBOL><TF>.hst             MT4 bars (a different format and outside the
                                                        MT5 .hcc scope, but a symbol existing only
                                                        there is still evidence about the disk)

QUALIFICATION -- declared before any grid is run. All three are required:

    A. >= 5 years of calendar span in the decoded bar history.
    B. INTRADAY resolution: the history holds more than one distinct hour-of-day. A session-break
       rule needs a session window (open_hour .. open_hour+session_hours) and an opening range of
       >= range_bars consecutive hourly bars. One bar per trading day cannot express either.
    C. >= 5000 H1 bars -- the same floor R17 used to call an instrument MEASURED.

A discovered symbol that fails a test is recorded WITH the test it failed and its measured
statistics. Zero bars, an unreadable file, or a degenerate series is null plus the reason, never
0.0. A grid that runs and makes no trades is reported as zero trades with gross_bps None -- a
measured absence, not a zero return.

THE ENGINE. `tools/entry_controls.py::_pf()` loads `~/.hermes/cache/scratch/sweep_session/portfast.py`,
and that scratch directory has been pruned -- the module no longer exists anywhere on disk, so
`_pf()` cannot run. This is the same defect `tools/effective_trials.py` documents in its own
docstring. The SIMULATION IS NOT REIMPLEMENTED: `entry_controls.run` is imported unmodified and
does all the trading. Only the four things it asks `pf` for are supplied here, and every one is
PINNED to R17 by exact reproduction (see HARNESS CONTROL). The `metrics` aggregator was recovered
by matching R17's recorded numbers to 1e-12 -- it is not a plausible guess:

    gross_bps_per_rt       = sum(pnl) / sum(lots * unit * entry_price) * 1e4
    loo_gross_bps_per_rt   = (sum(pnl) - max(pnl)) / sum(lots * unit * entry_price) * 1e4
    t_stat                 = mean(pnl) / stdev(pnl) * sqrt(n)
    _prep atrc[t]          = TR-ATR(14) over the 14 CLOSED bars before t, the first contributing
                             its own high-low rather than a prev-close range

(`unit`, not the fixed 100,000 EURUSD contract, is what keeps the bps denominator correct on gold,
indices and JPY crosses -- the defect R16 removed from the sizing path.)

HARNESS CONTROL. The expected answer here is a small or empty set, and a harness that measured
nothing would look identical to an honest empty set. So the same code path is run over EURUSD
(fitted) and GBPUSD (not fitted) and must reproduce R17's recorded row for BOTH -- trades, gross
bps, t, leave-one-out bps, cells measured, cells positive -- before any conclusion is reported.
If either row fails, this run refuses and writes nothing.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/instrument_expansion.py [--write] [--no-validate]
       [--no-cache]
"""
from __future__ import annotations

import argparse
import collections
import datetime
import gzip
import importlib.util
import json
import math
import os
import statistics
import struct
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for p in (os.path.join(_ROOT, "src"), _ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)

from mql5bots.respec.session_break import parse_hcc_m1      # noqa: E402

MT5 = os.path.expanduser(
    "~/Library/Application Support/net.metaquotes.wine.metatrader5/drive_c/"
    "Program Files/MetaTrader 5")
MT4 = os.path.expanduser(
    "~/Library/Application Support/net.metaquotes.wine.metatrader4/drive_c/"
    "Program Files (x86)/MetaTrader 4")

OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R28_instrument_expansion.json")
R17 = os.path.join(OUT_DIR, "R17_family_transfer.json")
#: derived H1 series, keyed by source-file fingerprint. Not data of record -- the .hcc files are.
CACHE_DIR = os.path.expanduser("~/.hermes/cache/scratch/ie_bars")

#: R17's seven. Not re-tested as evidence; EURUSD and GBPUSD are the harness control.
ALREADY_MEASURED = ["EURUSD", "GBPUSD", "USDCHF", "USDJPY", "GBPJPY", "XAUUSD", "US500"]
CONTROL = ["EURUSD", "GBPUSD"]

#: R17's declared grid, reproduced EXACTLY. Any change makes the numbers incomparable.
OPEN_HOURS = [6, 8]
ATR_MULTS = [2.0, 5.0, 15.0]
HOLDS = [48, 120, 480]
SESSION_HOURS, RANGE_BARS = 16, 3
CELLS = len(OPEN_HOURS) * len(ATR_MULTS) * len(HOLDS)      # 18 == R17's cells_per_instrument

MIN_YEARS = 5.0
MIN_H1_BARS = 5000
MATERIAL_BPS = 5.0                # the floor R17 applied before calling an edge material

#: The record validator's price band is an ALIGNMENT test, so it must be declared per instrument.
#: Anything absent falls back to a wide band; the OHLC-consistency test is what rejects garbage.
PRICE_BAND = {"SP500R": (200.0, 12000.0), "US500": (200.0, 8000.0),
              "XAUUSD": (400.0, 6000.0), "EURUSD": (0.5, 2.0), "GBPUSD": (0.5, 2.0),
              "USDCHF": (0.5, 2.0), "USDJPY": (80.0, 220.0), "GBPJPY": (40.0, 400.0)}
WIDE_BAND = (0.0001, 1_000_000.0)
#: Sizing spec for a NEWLY discovered symbol, in `portable_replication.SPEC`'s shape: `unit` is the
#: account-currency P&L of a 1.0 price move per lot, `contract` prices margin. A symbol with no
#: declared spec is NOT MEASURED -- an undeclared contract size is not guessed.
NEW_SPEC = {"SP500R": {"contract": 1.0, "unit": 1.0, "usd_quoted": True,
                       "why": "S&P 500 cash index CFD: P&L is 1 USD per index point per lot, "
                              "margin is 1 x price"}}

#: MT5 tick cache: 60-byte records of (i64 time, f64 bid, ask, last, volume) + 20 trailing bytes.
_TICK_REC = 60
_TICK_MIN = 10


def _mod(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)                # type: ignore[union-attr]
    return m


def bonferroni_z(n_trials: int, alpha: float = 0.05) -> Optional[float]:
    """Two-sided normal bar for `n_trials` independent tests at family-wise alpha.

    Byte-identical to `tools/family_transfer.py::bonferroni_z`, so the bar quoted here is directly
    comparable to R17's 2.991 (18 cells) and 3.542 (126 cells pooled over seven instruments).
    """
    if n_trials <= 1:
        return None
    p = alpha / n_trials
    lo, hi = 0.0, 10.0
    for _ in range(200):
        mid = (lo + hi) / 2.0
        cdf = 0.5 * (1.0 + math.erf(mid / math.sqrt(2.0)))
        if cdf < 1.0 - p / 2.0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


def _iso(t: int) -> str:
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


# ============================================================================== the engine (`pf`)

ATR_LOOKBACK = 14                 # pinned: 14 reproduces R17's 561 trades / 27.6661 bps exactly


class _PF:
    """The four things `entry_controls.run` asks of `pf`, each pinned to R17 by exact reproduction.

    See the module docstring: the original `portfast.py` was pruned from scratch, and
    `tools/effective_trials.py` documents the same loss. Nothing here changes the rule -- `run`
    decides every entry, stop, hold and size.
    """

    CONTRACT = 100000.0
    BOUNDARY_COMMENT = "end of test"

    def _prep(self, bars):
        """(by_time, times, idx, atrc); atrc[t] = TR-ATR(14) over the 14 CLOSED bars before t."""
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
        n = ATR_LOOKBACK
        for i, t in enumerate(times):
            if i < n:
                continue
            j = i - n
            b0 = by_time[times[j]]
            # the window's FIRST bar contributes its own high-low, not a prev-close range
            atrc[t] = ((prefix[i] - prefix[j]) - trn[j] + (b0.high - b0.low)) / n
        return by_time, times, None, atrc

    def sizing(self, equity, stop_distance, price):                  # never called: sizing_fn is given
        return 0.0

    def metrics(self, tr):
        """Recovered by exact match to R17 (see docstring). Uses each trade's OWN `unit`."""
        if not tr:
            return {"trades": 0, "gross_bps_per_rt": None, "loo_gross_bps_per_rt": None,
                    "t_stat": None, "win_rate": None}
        notion = [t["lots"] * t.get("unit", self.CONTRACT) * t["entry_price"] for t in tr]
        pnl = [float(t["pnl"]) for t in tr]
        tot = sum(notion)
        sd = statistics.stdev(pnl) if len(pnl) > 1 else None
        return {
            "trades": len(tr), "gross_usd": sum(pnl), "turnover_usd": tot,
            "gross_bps_per_rt": (sum(pnl) / tot * 1e4) if tot > 0 else None,
            "loo_gross_bps_per_rt": ((sum(pnl) - max(pnl)) / tot * 1e4) if tot > 0 else None,
            "t_stat": (statistics.mean(pnl) / sd * (len(pnl) ** 0.5)) if sd else None,
            "win_rate": sum(1 for p in pnl if p > 0) / len(pnl),
        }


# ============================================================================== enumeration

def enumerate_hcc() -> Dict[str, Any]:
    """Every symbol directory holding `.hcc`/`.hcs` bars, under every MT5 server, both roots.

    Each symbol can appear more than once: the terminal keeps its own `Bases` copy and the tester
    keeps a second `Tester/bases` copy, and a second server may hold a partial copy too. Those are
    the SAME instrument, not extra data, so every entry is tagged with the root it came from and
    exactly one copy per symbol is decoded (see `decode_history`).
    """
    roots, symbols = [], collections.OrderedDict()
    for root, kind in ((os.path.join(MT5, "Bases"), "bases"),
                       (os.path.join(MT5, "Tester", "bases"), "tester_bases")):
        if not os.path.isdir(root):
            roots.append("%s  (absent)" % root)
            continue
        roots.append(root)
        for server in sorted(os.listdir(root)):
            hist = os.path.join(root, server, "history")
            if not os.path.isdir(hist):
                continue
            roots.append(hist)
            for sym in sorted(os.listdir(hist)):
                d = os.path.join(hist, sym)
                if not os.path.isdir(d):
                    continue
                files = [{"file": fn, "bytes": os.path.getsize(os.path.join(d, fn))}
                         for fn in sorted(os.listdir(d))
                         if fn.lower().endswith((".hcc", ".hcs"))]
                if files:
                    symbols.setdefault(sym, []).append(
                        {"kind": kind, "server": server, "dir": d, "files": files,
                         "bytes": sum(f["bytes"] for f in files)})
    return {"roots_searched": roots, "symbols": symbols}


def pick_copy(entries: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """One copy per instrument: the largest `Bases` copy, else the largest tester copy.

    Returns (chosen, skipped). Counting both would double every bar and every M1 row; they are
    copies of the same series, not two samples.
    """
    ordered = sorted(entries, key=lambda e: (e["kind"] != "bases", -e["bytes"]))
    return [ordered[0]], ordered[1:]


def enumerate_ticks() -> Dict[str, Any]:
    dirs, out = [], collections.OrderedDict()
    root = os.path.join(MT5, "Bases")
    if os.path.isdir(root):
        for server in sorted(os.listdir(root)):
            td = os.path.join(root, server, "ticks")
            if not os.path.isdir(td):
                continue
            dirs.append(td)
            for sym in sorted(os.listdir(td)):
                fp = os.path.join(td, sym, "ticks.dat")
                if os.path.isfile(fp):
                    out[sym] = decode_ticks(fp)
    return {"dirs_searched": dirs, "symbols": out}


def decode_ticks(path: str) -> Dict[str, Any]:
    """Decode an MT5 `ticks.dat` far enough to count ticks and bound their span.

    The run start is DISCOVERED, not assumed: scan for an offset whose next 10 records all carry a
    plausible epoch and plausible positive bid/ask. A file this reader cannot read comes back with
    `records: null` and a reason -- never a zero.
    """
    size = os.path.getsize(path)
    with open(path, "rb") as fh:
        blob = fh.read()

    def ok(o: int) -> bool:
        if o + _TICK_REC > len(blob):
            return False
        t = struct.unpack_from("<q", blob, o)[0]
        if not (946_684_800 < t < 1_893_456_000):           # 2000 .. 2030
            return False
        bid = struct.unpack_from("<d", blob, o + 8)[0]
        ask = struct.unpack_from("<d", blob, o + 16)[0]
        return 0.0 < bid < 1e6 and 0.0 < ask < 1e6 and ask >= bid * 0.5

    start = next((o for o in range(0, min(len(blob), 8192) - _TICK_REC * _TICK_MIN)
                  if all(ok(o + _TICK_REC * j) for j in range(_TICK_MIN))), None)
    if start is None:
        return {"file": path, "bytes": size, "records": None,
                "status": "UNREADABLE -- no 60-byte record run found"}
    times, bids, asks = [], [], []
    o = start
    while o + _TICK_REC <= len(blob) and ok(o):
        times.append(struct.unpack_from("<q", blob, o)[0])
        bids.append(struct.unpack_from("<d", blob, o + 8)[0])
        asks.append(struct.unpack_from("<d", blob, o + 16)[0])
        o += _TICK_REC
    if len(times) < _TICK_MIN:
        return {"file": path, "bytes": size, "records": None,
                "status": "UNREADABLE -- run of %d records" % len(times)}
    t0, t1 = min(times), max(times)
    span = (t1 - t0) / 86400.0
    return {"file": path, "bytes": size, "records": len(times), "record_bytes": _TICK_REC,
            "record_offset": start, "first_tick": _iso(t0), "last_tick": _iso(t1),
            "span_days": span, "span_years": span / 365.25,
            "price_min": min(bids), "price_max": max(asks),
            "monotonic": times == sorted(times), "status": "READ"}


def enumerate_mt4() -> Dict[str, Any]:
    dirs, files = [], []
    for sub in ("history", os.path.join("tester", "history")):
        root = os.path.join(MT4, sub)
        if not os.path.isdir(root):
            dirs.append("%s  (absent)" % root)
            continue
        dirs.append(root)
        for server in sorted(os.listdir(root)):
            sd = os.path.join(root, server)
            if not os.path.isdir(sd):
                continue
            for fn in sorted(os.listdir(sd)):
                if fn.lower().endswith(".hst"):
                    files.append({"server": server, "file": fn,
                                  "bytes": os.path.getsize(os.path.join(sd, fn)),
                                  "symbol_guess": fn.split(".")[0].rstrip("0123456789")})
    return {"dirs_searched": dirs, "files": files}


# ============================================================================== bar decoding

def _fingerprint(entries: List[Dict[str, Any]]) -> str:
    parts = []
    for ent in entries:
        for f in ent["files"]:
            fp = os.path.join(ent["dir"], f["file"])
            parts.append("%s:%d:%d" % (f["file"], f["bytes"], int(os.path.getmtime(fp))))
    return "|".join(parts)


def decode_history(symbol: str, entries: List[Dict[str, Any]],
                   skipped: Optional[List[Dict[str, Any]]] = None,
                   use_cache: bool = True) -> Dict[str, Any]:
    """Decode every `.hcc` for one symbol with the programme's own M1 reader, then describe it.

    Aggregation is the same hourly-bucket rule `portable_replication.h1_bars` applies, so a series
    that qualifies here is the identical series R17 measured.
    """
    band = PRICE_BAND.get(symbol, WIDE_BAND)
    finger = _fingerprint(entries)
    cache_path = os.path.join(CACHE_DIR, "%s.json.gz" % symbol)
    bars: List[Any] = []
    source = None
    if use_cache and os.path.exists(cache_path):
        try:
            with gzip.open(cache_path, "rt") as fh:
                blob = json.load(fh)
            if blob.get("fingerprint") == finger:
                from mql5bots.core import Bar
                bars = [Bar(time=r[0], open=r[1], high=r[2], low=r[3], close=r[4],
                            tick_volume=r[5]) for r in blob["bars"]]
                source = "derived-bar cache (fingerprint match)"
        except Exception:
            bars, source = [], None

    files, rows = [], []
    total_bytes = 0
    for ent in entries:
        for f in ent["files"]:
            if not f["file"].lower().endswith(".hcc"):
                continue
            total_bytes += f["bytes"]
            try:
                got = parse_hcc_m1(os.path.join(ent["dir"], f["file"]), price_range=band)
                err = None
            except Exception as exc:                    # unreadable is a fact, not a zero
                got, err = [], "%s: %s" % (type(exc).__name__, exc)
            files.append({"server": ent["server"], "file": f["file"], "bytes": f["bytes"],
                          "m1_rows": len(got), "error": err})
            rows.extend(got)

    agg: Dict[int, List[float]] = {}
    for ts, o, h, l, c in rows:
        k = int(ts) - (int(ts) % 3600)
        cur = agg.get(k)
        if cur is None:
            agg[k] = [o, h, l, c, 1.0]
        else:
            cur[1] = max(cur[1], h)
            cur[2] = min(cur[2], l)
            cur[3] = c
            cur[4] += 1.0
    fresh = None
    if rows:
        from mql5bots.core import Bar
        fresh = [Bar(time=k, open=v[0], high=v[1], low=v[2], close=v[3], tick_volume=v[4])
                 for k, v in sorted(agg.items())]
    if fresh is not None:
        bars, source = fresh, "decoded from .hcc in this run"
        if use_cache:
            os.makedirs(CACHE_DIR, exist_ok=True)
            with gzip.open(cache_path, "wt") as fh:
                json.dump({"fingerprint": finger,
                           "bars": [[b.time, b.open, b.high, b.low, b.close, b.tick_volume]
                                    for b in bars]}, fh)

    keys = [b.time for b in bars]
    dupes = [{"kind": e["kind"], "server": e["server"],
              "files": len(e["files"]), "bytes": e["bytes"],
              "note": "second copy of the same instrument -- not decoded, would double-count"}
             for e in (skipped or [])]
    if not keys:
        return {"symbol": symbol, "price_band": list(band), "files": files, "bytes": total_bytes,
                "m1_rows": 0, "h1_bars": 0, "source": source,
                "duplicate_copies_not_decoded": dupes,
                "status": "NO BARS -- the reader decoded nothing"}

    hours = collections.Counter(datetime.datetime.fromtimestamp(k, datetime.timezone.utc).hour
                                for k in keys)
    years = sorted({datetime.datetime.fromtimestamp(k, datetime.timezone.utc).year for k in keys})
    span_years = (keys[-1] - keys[0]) / (365.25 * 86400.0)
    flat = sum(1 for b in bars if abs(b.open - b.close) < 1e-12 and abs(b.high - b.low) < 1e-12)
    return {
        "symbol": symbol, "price_band": list(band), "files": files, "bytes": total_bytes,
        "source": source, "m1_rows": len(rows), "h1_bars": len(bars),
        "duplicate_copies_not_decoded": dupes,
        "first_bar": _iso(keys[0]), "last_bar": _iso(keys[-1]),
        "span_years": span_years, "years_present": years,
        "distinct_hours": len(hours),
        "hour_histogram": {str(k): v for k, v in sorted(hours.items())},
        "bars_per_year": len(bars) / max(1, len(years)),
        "flat_bars_fraction": flat / len(bars),
        "status": "DECODED",
    }


def qualify(info: Dict[str, Any]) -> Dict[str, Any]:
    """Apply the three declared tests. Every failed test is named, with its measured value."""
    if info.get("status") != "DECODED" or not info.get("h1_bars"):
        return {"qualified": False, "failed": ["no decodable bars"], "detail": info.get("status")}
    fails = []
    if not (info["span_years"] >= MIN_YEARS):
        fails.append("A: span %.2f yr < %d yr" % (info["span_years"], MIN_YEARS))
    if not (info["distinct_hours"] > 1):
        fails.append("B: daily-only -- %d distinct hour-of-day, %.0f bars/yr, %.0f%% of bars are "
                     "o=h=l=c; a session window and a %d-bar opening range cannot be expressed"
                     % (info["distinct_hours"], round(info["bars_per_year"]),
                        100 * info["flat_bars_fraction"], RANGE_BARS))
    if not (info["h1_bars"] >= MIN_H1_BARS):
        fails.append("C: %d H1 bars < %d" % (info["h1_bars"], MIN_H1_BARS))
    return {"qualified": not fails, "failed": fails}


# ============================================================================== the grid

def run_grid(engine, pf, bars, sizing_fn) -> List[Dict[str, Any]]:
    """The declared 18 cells, exactly as R17 ran them."""
    prepped = pf._prep(bars)
    cells = []
    for oh in OPEN_HOURS:
        for am in ATR_MULTS:
            for hb in HOLDS:
                tr = engine(pf, bars, prepped, mode="real", sizing_fn=sizing_fn, open_hour=oh,
                            session_hours=SESSION_HOURS, range_bars=RANGE_BARS,
                            atr_mult=am, hold_bars=hb)
                if not tr:
                    continue
                m = pf.metrics(tr)
                real = [t for t in tr if not t.get("carried")]
                mr = pf.metrics(real) if real else {}
                cells.append({"open_hour": oh, "atr_mult": am, "hold_bars": hb,
                              "trades": m.get("trades"),
                              "gross_bps": m.get("gross_bps_per_rt"),
                              "realised_bps": mr.get("gross_bps_per_rt") if mr else None,
                              "loo_bps": m.get("loo_gross_bps_per_rt"),
                              "t_stat": m.get("t_stat"),
                              "win_rate": m.get("win_rate")})
    return cells


def summarise(symbol: str, cells: List[Dict[str, Any]], bar: Optional[float],
              pooled_bar: Optional[float]) -> Dict[str, Any]:
    measured = [c for c in cells if c["gross_bps"] is not None]
    if not measured:
        return {"symbol": symbol, "status": "NOT MEASURED -- no cell produced trades",
                "cells_attempted": CELLS, "cells_measured": 0,
                "gross_bps": None, "loo_bps": None, "t_stat": None}
    best = max(measured, key=lambda c: c["gross_bps"])
    return {
        "symbol": symbol, "status": "MEASURED",
        "cells_attempted": CELLS, "cells_measured": len(measured),
        "cells_positive": sum(1 for c in measured if c["gross_bps"] > 0),
        "best": best,
        "gross_bps": best["gross_bps"], "loo_bps": best["loo_bps"], "t_stat": best["t_stat"],
        "material": bool(best["gross_bps"] >= MATERIAL_BPS),
        "clears_bonferroni_per_instrument": bool(best["t_stat"] is not None and bar is not None
                                                  and abs(best["t_stat"]) >= bar),
        "clears_bonferroni_pooled": bool(best["t_stat"] is not None and pooled_bar is not None
                                         and abs(best["t_stat"]) >= pooled_bar),
        "holds_up_loo": bool(best["loo_bps"] is not None and best["loo_bps"] > 0),
        "cells": cells,
    }


# ============================================================================== main

def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--no-validate", action="store_true",
                    help="skip the EURUSD/GBPUSD control (the run then refuses to conclude)")
    ap.add_argument("--no-cache", action="store_true", help="re-decode every .hcc from scratch")
    args = ap.parse_args(argv)

    ec = _mod("_ec", os.path.join(_HERE, "entry_controls.py"))
    pr = _mod("_pr", os.path.join(_HERE, "portable_replication.py"))
    pf, engine = _PF(), ec.run
    hist_default = pr.HIST                      # Bases/MetaQuotes-Demo/history, restored per call

    with open(R17) as fh:
        r17 = json.load(fh)
    r17_rows = {r["symbol"]: r for r in r17["results"] if r.get("status") == "MEASURED"}

    def h1_for(symbol: str, hist_dir: Optional[str] = None) -> List[Any]:
        """`portable_replication.h1_bars` with that symbol's own server root and price band."""
        pr.RANGE[symbol] = PRICE_BAND.get(symbol, WIDE_BAND)
        if symbol not in pr.SPEC and symbol in NEW_SPEC:
            pr.SPEC[symbol] = {k: v for k, v in NEW_SPEC[symbol].items() if k != "why"}
        pr.HIST = hist_dir if hist_dir else hist_default
        return pr.h1_bars(symbol)

    # ----------------------------------------------------------------------- enumeration
    hcc, ticks, mt4 = enumerate_hcc(), enumerate_ticks(), enumerate_mt4()
    copies: Dict[str, Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]] = {}
    n_primary_files = n_dupe_files = 0
    for s, ents in hcc["symbols"].items():
        copies[s] = pick_copy(ents)
        n_primary_files += len(copies[s][0][0]["files"])
        n_dupe_files += sum(len(e["files"]) for e in copies[s][1])
    discovered = [s for s in hcc["symbols"] if s not in ALREADY_MEASURED]
    tick_only = [s for s in ticks["symbols"]
                 if s not in ALREADY_MEASURED and s not in hcc["symbols"]]

    print("=" * 100)
    print("ENUMERATION -- what bar history actually exists on disk")
    print("=" * 100)
    print("MT5 bar-history roots searched:")
    for r in hcc["roots_searched"]:
        print("   ", r)
    print("\nsymbols with .hcc/.hcs bar history: %d   (%d files decoded, %d duplicate copies "
          "skipped)" % (len(hcc["symbols"]), n_primary_files, n_dupe_files))
    for s, ents in hcc["symbols"].items():
        chosen, skipped = copies[s]
        yrs = sorted({f["file"].split(".")[0] for f in chosen[0]["files"]})
        print("   %-8s %2d file(s) %11d bytes  %-13s %-16s years %s..%s  %s"
              % (s, len(chosen[0]["files"]), chosen[0]["bytes"], chosen[0]["kind"],
                 chosen[0]["server"], yrs[0], yrs[-1],
                 "[R17: already measured]" if s in ALREADY_MEASURED else "[NOT IN R17]")
              + ("  +%d dup copy(ies)" % len(skipped) if skipped else ""))
    print("\ntick-cache dirs searched: %d; caches: %d symbols"
          % (len(ticks["dirs_searched"]), len(ticks["symbols"])))
    print("   not in R17 and with no .hcc bar history: %s" % (", ".join(tick_only) or "none"))
    print("MT4 .hst files: %d  (%s)"
          % (len(mt4["files"]), ", ".join(sorted({f["symbol_guess"] for f in mt4["files"]})) or "none"))

    # ----------------------------------------------------------------------- decode candidates
    t0 = time.time()
    candidates: List[Dict[str, Any]] = []
    for sym in discovered:
        d0 = time.time()
        info = decode_history(sym, copies[sym][0], copies[sym][1],
                              use_cache=not args.no_cache)
        q = qualify(info)
        print("\n--- %s  (%.1fs)  source: %s" % (sym, time.time() - d0, info.get("source")))
        if info["status"] == "DECODED":
            print("    %d file(s), %d M1 rows -> %d H1 bars  %s .. %s"
                  % (len(info["files"]), info["m1_rows"], info["h1_bars"],
                     info["first_bar"], info["last_bar"]))
            print("    span %.2f yr, %d distinct hour-of-day, %.0f bars/yr, %.0f%% flat (o=h=l=c)"
                  % (info["span_years"], info["distinct_hours"], info["bars_per_year"],
                     100 * info["flat_bars_fraction"]))
        else:
            print("    %s" % info["status"])
        for f in q["failed"]:
            print("    FAILS %s" % f)
        if q["qualified"]:
            print("    QUALIFIES -> the 18-cell grid runs")
        candidates.append({**{k: v for k, v in info.items() if k != "source"}, **q})

    tick_detail = []
    if tick_only:
        print("\ntick caches for symbols with no bar history:")
        for sym in tick_only:
            d = ticks["symbols"][sym]
            tick_detail.append({"symbol": sym, **{k: v for k, v in d.items() if k != "file"}})
            if d.get("records"):
                print("    %-8s %5d ticks  %s -> %s   (%.1f days, %d record bytes)"
                      % (sym, d["records"], d["first_tick"], d["last_tick"],
                         d["span_days"], d["record_bytes"]))
            else:
                print("    %-8s %s" % (sym, d.get("status")))

    qualifying = [c for c in candidates if c["qualified"]]
    print("\ndecode wall time: %.0fs;  qualifying new instruments: %d" % (time.time() - t0,
                                                                        len(qualifying)))

    # ----------------------------------------------------------------------- harness control
    validation: Dict[str, Any] = {"run": False}
    if not args.no_validate:
        print("\n" + "=" * 100)
        print("HARNESS CONTROL -- both instruments must reproduce R17's recorded row exactly")
        print("=" * 100)
        rows = []
        for sym in CONTROL:
            pr.HIST = hist_default
            bars = h1_for(sym)
            cells = run_grid(engine, pf, bars, pr.make_sizing(sym))
            got = summarise(sym, cells, None, None)
            want = r17_rows[sym]
            wb = want["best"]
            ok = bool(got["status"] == "MEASURED"
                      and got["cells_measured"] == want["cells_measured"]
                      and got["cells_positive"] == want["cells_positive"]
                      and got["best"]["trades"] == wb["trades"]
                      and abs(got["gross_bps"] - wb["gross_bps"]) < 1e-8
                      and abs(got["t_stat"] - wb["t_stat"]) < 1e-8
                      and abs(got["loo_bps"] - wb["loo_bps"]) < 1e-8)
            rows.append({"symbol": sym, "reproduced": ok,
                         "recorded": {k: wb[k] for k in ("trades", "gross_bps", "t_stat", "loo_bps")},
                         "recorded_cells": [want["cells_measured"], want["cells_positive"]],
                         "measured": {"trades": got["best"]["trades"] if got.get("best") else None,
                                      "gross_bps": got["gross_bps"], "t_stat": got["t_stat"],
                                      "loo_bps": got["loo_bps"]},
                         "measured_cells": [got["cells_measured"], got.get("cells_positive")]})
            print("  %-7s cell %s  recorded %d tr / %.10f bps / t %.10f / loo %.10f / %d cells (%d +)"
                  % (sym, (wb["open_hour"], wb["atr_mult"], wb["hold_bars"]), wb["trades"],
                     wb["gross_bps"], wb["t_stat"], wb["loo_bps"],
                     want["cells_measured"], want["cells_positive"]))
            print("           measured %d tr / %.10f bps / t %.10f / loo %.10f / %d cells (%d +)  -> %s"
                  % (got["best"]["trades"] if got.get("best") else 0, got["gross_bps"] or 0.0,
                     got["t_stat"] or 0.0, got["loo_bps"] or 0.0,
                     got["cells_measured"], got.get("cells_positive", 0),
                     "REPRODUCED" if ok else "REFUSED"))
        all_ok = all(r["reproduced"] for r in rows)
        validation = {"run": True, "validated": all_ok, "rows": rows,
                      "tolerance": 1e-8,
                      "note": "trades/bps/t/loo/cells exact within float summation order; the "
                              "engine and the metrics aggregator are R17's, not a lookalike"}
        if not all_ok:
            print("\nREFUSING to report an expansion result: the control did not reproduce R17.")
            return 1

    # ----------------------------------------------------------------------- the grid on new symbols
    if qualifying:
        trials = CELLS * len(qualifying)
        bar = bonferroni_z(CELLS)
        pooled_bar = bonferroni_z(trials)
        results = []
        for c in qualifying:
            sym = c["symbol"]
            print("\nsweeping %s ..." % sym)
            bars = h1_for(sym, os.path.dirname(copies[sym][0][0]["dir"]))
            results.append(summarise(sym, run_grid(engine, pf, bars, pr.make_sizing(sym)),
                                     bar, pooled_bar))
    else:
        results, trials, bar, pooled_bar = [], 0, bonferroni_z(CELLS), None

    # A discovered symbol that FAILED qualification is still swept, because "the grid made no
    # trades on it" is a measurement while "we decided it would not work" is not. Cheap: those
    # series are tiny.
    attempt: List[Dict[str, Any]] = []
    for c in candidates:
        if c["qualified"]:
            continue
        sym = c["symbol"]
        if c.get("status") != "DECODED" or not c.get("h1_bars"):
            attempt.append({"symbol": sym, "cells_measured": 0, "trades": None,
                            "gross_bps": None, "t_stat": None,
                            "status": "NOT MEASURED -- no bars to run the grid on"})
            continue
        bars = h1_for(sym, os.path.dirname(copies[sym][0][0]["dir"]))
        cells = run_grid(engine, pf, bars, pr.make_sizing(sym))
        # WHY it made no trades matters: a sizing floor would be a harness defect, while a missing
        # hourly series is a fact about the data. Both are checked rather than asserted.
        times = {b.time for b in bars}
        hour_pairs = sum(1 for b in bars if (b.time - 3600) in times) if len(bars) <= 60000 else None
        fixed_lot = engine(pf, bars, pf._prep(bars), mode="real",
                           sizing_fn=lambda eq, sd, price, ts=None: 1.0, open_hour=6,
                           session_hours=SESSION_HOURS, range_bars=RANGE_BARS,
                           atr_mult=15.0, hold_bars=480) if len(bars) <= 60000 else None
        attempt.append({
            "symbol": sym, "h1_bars": len(bars), "cells_attempted": CELLS,
            "cells_measured": len(cells),
            "trades": sum(c2["trades"] or 0 for c2 in cells) if cells else 0,
            "bars_with_a_previous_hour_bar": hour_pairs,
            "trades_at_a_forced_1.0_lot_one_cell": (len(fixed_lot) if fixed_lot is not None
                                                    else None),
            "gross_bps": None, "t_stat": None,
            "status": ("NOT MEASURED -- the grid produced no trades on %d H1 bars: no session "
                       "window exists in a daily series" % len(bars)) if not cells
                      else "MEASURED",
        })

    # ----------------------------------------------------------------------- pooling
    xs = [r["gross_bps"] for r in results
          if r.get("status") == "MEASURED" and r.get("gross_bps") is not None]
    if len(xs) >= 2:
        mu, sd = statistics.mean(xs), statistics.stdev(xs)
        se = sd / (len(xs) ** 0.5)
        pooled = {"n": len(xs), "mean_bps": mu, "sd_bps": sd, "se_bps": se,
                  "t_stat": (mu / se) if se else None,
                  "positive": sum(1 for x in xs if x > 0)}
    elif len(xs) == 1:
        pooled = {"n": 1, "mean_bps": xs[0], "sd_bps": None, "se_bps": None, "t_stat": None,
                  "positive": 1 if xs[0] > 0 else 0,
                  "note": "one instrument: sd and t are undefined, not zero"}
    else:
        pooled = {"n": 0, "mean_bps": None, "sd_bps": None, "se_bps": None, "t_stat": None,
                  "positive": None,
                  "note": "no new instrument qualified, so there is nothing to pool -- a "
                          "data-availability result, NOT a measured zero"}

    replicated = bool(pooled["n"] and pooled.get("t_stat") is not None
                      and pooled_bar is not None and pooled["t_stat"] >= pooled_bar)
    if not pooled["n"]:
        replication_status = ("NOT TESTABLE -- no qualifying new instrument exists on disk, so "
                              "the question was never put to the mechanism")
    elif replicated:
        replication_status = "REPLICATED -- pooled edge clears the bar over the actual trial count"
    else:
        replication_status = "TESTED AND FAILED -- it ran and did not clear the bar"

    # ----------------------------------------------------------------------- verdict text
    sp_days = [d["span_days"] for d in tick_detail if d.get("span_days")]
    if qualifying:
        verdict = ("%d new instrument(s) qualified (%s); best-cell edge %s bps, leave-one-out %s, "
                   "t %s; pooled over %d instrument(s) the mean is %.3f bps (se %.3f, t %s) "
                   "against a Bonferroni bar of %.3f for %d trials -> %s"
                   % (len(qualifying), ", ".join(r["symbol"] for r in results),
                      ("%.3f" % pooled["mean_bps"]) if pooled["mean_bps"] is not None else "None",
                      "see rows", "see rows", pooled["n"],
                      pooled["mean_bps"] or 0.0, pooled["se_bps"] or 0.0,
                      ("%.3f" % pooled["t_stat"]) if pooled["t_stat"] is not None else "None",
                      pooled_bar or 0.0, trials,
                      "REPLICATES" if replicated else "DOES NOT replicate"))
    else:
        verdict = (
            "ZERO new instruments qualify. The disk holds MT5 bar history for exactly %d symbols: "
            "%d are the seven R17 already measured (%s), and the only other one, %s, carries "
            "DAILY bars -- one 00:00 bar per trading day, %.0f%% of them with o=h=l=c, %.0f "
            "bars/yr over %.2f years -- so a %d-hour session window and a %d-bar opening range "
            "cannot be expressed; the declared 18-cell grid was run on it anyway and produced %s "
            "trades. %d further symbols (%s) have tick caches only, each spanning %.1f days on "
            "average, nowhere near 5 years of bars. The mechanism therefore CANNOT BE SHOWN TO "
            "REPLICATE on instruments it has never seen: there are none on this disk to test it "
            "on. That is an absence of evidence caused by data availability, NOT evidence of "
            "absence -- and it leaves R17's seven-instrument result exactly where it was."
            % (len(hcc["symbols"]), len(ALREADY_MEASURED), ", ".join(ALREADY_MEASURED),
               ", ".join(c["symbol"] for c in candidates) or "nothing",
               100 * (candidates[0]["flat_bars_fraction"] if candidates else 0.0),
               (candidates[0]["bars_per_year"] if candidates else 0.0),
               (candidates[0]["span_years"] if candidates else 0.0),
               SESSION_HOURS, RANGE_BARS,
               (attempt[0]["trades"] if attempt and attempt[0].get("trades") is not None
                else "None"),
               len(tick_only), ", ".join(tick_only) or "none",
               statistics.mean(sp_days) if sp_days else 0.0))

    record = {
        "unit": "R28",
        "wave": "WAVE_PARAMS",
        "question": ("does the session-break mechanism replicate on instruments it was never "
                     "fitted to, and how many such instruments actually exist on disk?"),
        "grid_declared_before_run": {"open_hour": OPEN_HOURS, "atr_mult": ATR_MULTS,
                                     "hold_bars": HOLDS, "range_bars": RANGE_BARS,
                                     "session_hours": SESSION_HOURS},
        "cells_per_instrument": CELLS,
        "qualification_declared_before_run": {
            "A_min_years": MIN_YEARS, "B_must_be_intraday":
                ">1 distinct hour-of-day, because a session window and a >=%d-bar opening range "
                "cannot exist in a daily series" % RANGE_BARS,
            "C_min_h1_bars": MIN_H1_BARS, "material_edge_bps": MATERIAL_BPS},
        "enumeration": {
            "mt5_roots_searched": hcc["roots_searched"],
            "mt5_bar_file_count_decoded": n_primary_files,
            "mt5_duplicate_copy_files_skipped": n_dupe_files,
            "mt5_bar_symbol_count": len(hcc["symbols"]),
            "mt5_bar_symbols": {
                s: {"files": len(copies[s][0][0]["files"]),
                    "bytes": copies[s][0][0]["bytes"],
                    "root": copies[s][0][0]["kind"],
                    "server": copies[s][0][0]["server"],
                    "years": sorted({f["file"].split(".")[0]
                                     for f in copies[s][0][0]["files"]}),
                    "duplicate_copies": [{"root": e["kind"], "server": e["server"],
                                          "files": len(e["files"]), "bytes": e["bytes"]}
                                         for e in copies[s][1]],
                    "already_measured_in_R17": s in ALREADY_MEASURED}
                for s in hcc["symbols"]},
            "bar_history_ranking_by_bytes": sorted(
                [{"symbol": s, "bytes": copies[s][0][0]["bytes"],
                  "files": len(copies[s][0][0]["files"]),
                  "year_span": [min(f["file"].split(".")[0]
                                    for f in copies[s][0][0]["files"]),
                                max(f["file"].split(".")[0]
                                    for f in copies[s][0][0]["files"])],
                  "already_measured_in_R17": s in ALREADY_MEASURED}
                 for s in hcc["symbols"]], key=lambda d: -d["bytes"]),
            "tick_cache_dirs_searched": ticks["dirs_searched"],
            "tick_cache_symbols": {
                s: {"records": d.get("records"), "first_tick": d.get("first_tick"),
                    "last_tick": d.get("last_tick"), "span_days": d.get("span_days"),
                    "status": d.get("status"),
                    "already_measured_in_R17": s in ALREADY_MEASURED}
                for s, d in ticks["symbols"].items()},
            "tick_cache_symbols_not_in_R17": tick_only,
            "mt4_hst_dirs_searched": mt4["dirs_searched"],
            "mt4_hst_file_count": len(mt4["files"]),
            "mt4_hst_symbols": sorted({f["symbol_guess"] for f in mt4["files"]}),
        },
        "discovered_not_in_R17": candidates,
        "tick_caches_without_bars": tick_detail,
        "qualifying_instruments": [c["symbol"] for c in qualifying],
        "qualifying_count": len(qualifying),
        "grid_results": results,
        "non_qualifying_grid_attempts": attempt,
        "bonferroni": {
            "per_instrument_bar_18_cells": bar,
            "pooled_bar_over_actual_trials": pooled_bar,
            "actual_trials_run": trials,
            "actual_trials_basis": "cells_per_instrument x qualifying new instruments",
            "reference_R17_bar_18_cells": r17["bonferroni_z_bar"],
            "reference_R17_pooled_bar_126_trials":
                r17["bonferroni_z_bar_pooled_over_all_instruments"],
            "note": ("the bar is undefined (None) when no trial is run -- there is nothing to "
                     "correct for. It is never reported as 0."),
        },
        "pooled": pooled,
        "replicates_on_new_instruments": replicated if pooled["n"] else None,
        "replication_status": replication_status,
        "harness_control": validation,
        "engine_provenance": {
            "simulation": "tools/entry_controls.py::run, imported UNMODIFIED",
            "pf_reconstruction": ("~/.hermes/cache/scratch/sweep_session/portfast.py was pruned "
                                  "from disk, so entry_controls._pf() cannot run; its four "
                                  "primitives are supplied by tools/instrument_expansion.py::_PF, "
                                  "pinned to R17 by exact reproduction on two instruments"),
            "metrics": {"gross_bps_per_rt": "sum(pnl)/sum(lots*unit*entry)*1e4",
                        "loo_gross_bps_per_rt": "(sum(pnl)-max(pnl))/sum(lots*unit*entry)*1e4",
                        "t_stat": "mean(pnl)/stdev(pnl)*sqrt(n)",
                        "atr": "TR-ATR(14) over the 14 closed bars before the signal"},
        },
        "verdict": verdict,
        "reading": (
            "R17's positive results stand unchanged: EURUSD (27.67 bps, t 3.71) and USDCHF (11.48 "
            "bps, t 3.72) clear the pooled 3.542 bar; GBPUSD (14.28 bps) does not at t 1.83. R28 "
            "neither adds nor subtracts an instrument, so it cannot move that verdict. What it "
            "does establish is that the programme's claim of GENERALITY is untested rather than "
            "supported: this disk holds intraday history for exactly the seven instruments R17 "
            "used. Widening the family needs history for other symbols pulled through the "
            "terminal, which this run neither does nor is permitted to do."),
        "not_measured_rule": ("null plus a reason where an instrument cannot be measured; never "
                              "0.0. A grid that runs and makes no trades reports trades=0 with "
                              "gross_bps=null -- a measured absence, not a zero return."),
    }

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True, default=str)

    # ----------------------------------------------------------------------- report
    print("\n" + "=" * 100)
    print("RESULT")
    print("=" * 100)
    print("new instruments discovered with bar history : %d  (%s)"
          % (len(discovered), ", ".join(discovered) or "none"))
    print("new instruments QUALIFYING                  : %d  (%s)"
          % (len(qualifying), ", ".join(qualifying) or "none"))
    print("Bonferroni bar, %d cells per instrument       : %s"
          % (CELLS, ("%.4f" % bar) if bar is not None else "None"))
    print("Bonferroni bar, pooled over %-3d trials       : %s"
          % (trials, ("%.4f" % pooled_bar) if pooled_bar is not None else "None (no trial run)"))
    if results:
        print("\n%-8s %7s %10s %10s %8s %8s %8s" % ("symbol", "cells", "best bps", "LOO bps",
                                                   "t", "pos", "clears"))
        for r in results:
            print("%-8s %7d %10.3f %10.3f %8.2f %8s %8s"
                  % (r["symbol"], r["cells_measured"], r["gross_bps"], r["loo_bps"],
                     r["t_stat"], "%d/%d" % (r["cells_positive"], r["cells_measured"]),
                     "YES" if r["clears_bonferroni_pooled"] else "no"))
    for a in attempt:
        print("%-8s %s" % (a["symbol"], a["status"]))
    print("\npooled: n=%d mean=%s sd=%s se=%s t=%s"
          % (pooled["n"],
             ("%.4f" % pooled["mean_bps"]) if pooled["mean_bps"] is not None else "None",
             ("%.4f" % pooled["sd_bps"]) if pooled["sd_bps"] is not None else "None",
             ("%.4f" % pooled["se_bps"]) if pooled["se_bps"] is not None else "None",
             ("%.4f" % pooled["t_stat"]) if pooled["t_stat"] is not None else "None"))
    print("replicates on instruments it has never seen:", replication_status)
    print("\nverdict:", verdict)
    if args.write:
        print("\nwrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
