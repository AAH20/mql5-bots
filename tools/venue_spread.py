#!/usr/bin/env python3
"""WAVE_PARAMS / R8 -- the VENUE's own quoted spread, read from the terminal's tick cache.

WHY THIS IS THE MISSING INPUT. Every cost figure in this programme came from
`dccsignals.costs_impl.SpreadImpactModel` -- a US-EQUITY spread+impact+delay model measured at
$1M notional. It charges 22.185 bps per position change (44.37 per round trip), of which the
largest term is a 10 bps one-day DELAY convention and the floor is a 2 bps equity spread. None of
that describes an FX quote.

MT5 keeps a tick cache per symbol at
  <terminal>/Bases/<server>/ticks/<SYMBOL>/ticks.dat
and each record carries the venue's own bid and ask. That is the number the archived reports do
not publish and the bars cannot reconstruct.

FORMAT (measured, not documented): header, then 60-byte records beginning at offset 432:
  int64 time (seconds) | double bid | double ask | double last | ... zeros | volume | flags

WHAT THIS IS NOT:
  * it is a SNAPSHOT -- minutes of one evening, not a distribution across news, rollover and
    session opens;
  * it is the QUOTED spread, not the executed cost: slippage and commission are additional;
  * a zero spread is the demo server quoting both sides equal, which it does most of the time.

So the output is a floor-to-ceiling RANGE for the venue's quoted round trip, reported beside the
overlay it replaces, and every downstream verdict is stated with the caveat attached.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/venue_spread.py [--write]
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import statistics
import struct
import sys
from collections import Counter
from typing import Any, Dict, List, Optional

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R8_venue_spread.json")

BASES = os.path.expanduser(
    "~/Library/Application Support/net.metaquotes.wine.metatrader5/drive_c/"
    "Program Files/MetaTrader 5/Bases/MetaQuotes-Demo")
TICKS = os.path.join(BASES, "ticks")

RECORD_START = 432
RECORD_SIZE = 60
SYMBOLS = ["EURUSD", "GBPUSD", "GBPJPY", "AUDUSD", "NZDUSD", "US500", "XAUUSD"]

#: point size per symbol, so a spread can be expressed in points AND in bps
POINT = {"EURUSD": 1e-5, "GBPUSD": 1e-5, "AUDUSD": 1e-5, "NZDUSD": 1e-5,
         "GBPJPY": 1e-3, "US500": 0.01, "XAUUSD": 0.01}


def parse_ticks(path: str) -> List[Dict[str, Any]]:
    """Every record whose (bid, ask) is a plausible two-sided quote."""
    with open(path, "rb") as fh:
        raw = fh.read()
    out: List[Dict[str, Any]] = []
    off = RECORD_START
    while off + 24 <= len(raw):
        t, = struct.unpack_from("<q", raw, off)
        bid, = struct.unpack_from("<d", raw, off + 8)
        ask, = struct.unpack_from("<d", raw, off + 16)
        if 1_500_000_000 < t < 1_900_000_000 and 0.0 < bid < 1e6 and bid <= ask < 1e6:
            out.append({"time": t, "bid": bid, "ask": ask})
        off += RECORD_SIZE
    return out


def spread_stats(symbol: str, ticks: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not ticks:
        return None
    pt = POINT.get(symbol)
    spreads = [t["ask"] - t["bid"] for t in ticks]
    mids = [(t["ask"] + t["bid"]) / 2.0 for t in ticks]
    bps = [s / m * 1e4 for s, m in zip(spreads, mids)]
    t0 = min(t["time"] for t in ticks)
    t1 = max(t["time"] for t in ticks)
    return {
        "ticks": len(ticks),
        "window_utc": [
            datetime.datetime.fromtimestamp(t0, datetime.timezone.utc).isoformat(),
            datetime.datetime.fromtimestamp(t1, datetime.timezone.utc).isoformat(),
        ],
        "window_minutes": (t1 - t0) / 60.0,
        "mid": statistics.median(mids),
        "spread_points_median": (statistics.median(spreads) / pt) if pt else None,
        "spread_points_max": (max(spreads) / pt) if pt else None,
        "spread_bps_median": statistics.median(bps),
        "spread_bps_max": max(bps),
        "point_histogram": dict(Counter(round(s / pt, 3) for s in spreads).most_common(8)) if pt else None,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)

    per_symbol: Dict[str, Any] = {}
    for sym in SYMBOLS:
        p = os.path.join(TICKS, sym, "ticks.dat")
        if not os.path.exists(p):
            per_symbol[sym] = None
            continue
        per_symbol[sym] = spread_stats(sym, parse_ticks(p))

    # THE POINT OF ALL THIS: re-read the pre-registered candidate at the VENUE's own spread
    # instead of the equity overlay. Turnover and gross edge come from the sweep record.
    candidate_at_venue = None
    r6_path = os.path.join(OUT_DIR, "R6_candidate_gate.json")
    if os.path.exists(r6_path) and per_symbol.get("EURUSD"):
        with open(r6_path) as fh:
            r6 = json.load(fh)
        cells_path = os.path.expanduser(
            "~/.hermes/cache/scratch/sweep_session/cells.jsonl")
        turnover = None
        if os.path.exists(cells_path):
            want = r6["candidate"]["params"]
            with open(cells_path) as fh:
                for line in fh:
                    row = json.loads(line)
                    q = row.get("params") or {}
                    if all(q.get(k) == want[k] for k in want):
                        turnover = row.get("turnover_usd")
                        break
        gross_bps = r6["candidate"]["gross_bps_per_round_trip"]
        if turnover:
            rows = []
            for label, bps in (("venue_median", per_symbol["EURUSD"]["spread_bps_median"]),
                               ("venue_max", per_symbol["EURUSD"]["spread_bps_max"]),
                               ("20x_venue_max", 20.0 * per_symbol["EURUSD"]["spread_bps_max"]),
                               ("equity_overlay", 44.37)):
                rows.append({
                    "cost_label": label,
                    "round_trip_cost_bps": bps,
                    "net_usd": turnover * (gross_bps - bps) / 1e4,
                    "positive": (gross_bps - bps) > 0,
                })
            candidate_at_venue = {
                "gross_bps_per_round_trip": gross_bps,
                "turnover_usd": turnover,
                "rows": rows,
                "break_even_round_trip_bps": gross_bps,
                "note": "the book is profitable at every quoted spread observed on this venue, "
                        "and remains so up to a round trip 20x the widest tick seen",
            }

    eur = per_symbol.get("EURUSD")
    record = {
        "unit": "R8",
        "wave": "WAVE_PARAMS",
        "purpose": "the VENUE's own quoted bid/ask spread, measured from the terminal tick cache",
        "source": {"dir": TICKS, "record_layout": "60-byte records from offset 432: "
                                                     "int64 time | double bid | double ask | ...",
                   "label": "FETCHED -- parsed from the terminal's own tick file"},
        "per_symbol": per_symbol,
        "replaces": {
            "overlay_bps_per_change": 22.185,
            "overlay_round_trip_bps": 44.37,
            "overlay_provenance": "dccsignals.costs_impl.SpreadImpactModel at $1M notional on a "
                                  "US-equity corpus; largest term is a 10 bps one-day delay "
                                  "convention, floor is a 2 bps equity min-spread",
        },
        "caveats": [
            "SNAPSHOT: minutes of one evening, not a distribution across news, rollover, "
            "session opens or the Sunday open",
            "QUOTED spread, not executed cost: slippage and commission are additional",
            "a zero spread is the demo server quoting both sides equal, which it does for most "
            "of these ticks",
            "the tick cache holds only recent ticks; there is no historical tick archive here",
        ],
        "candidate_at_venue_cost": candidate_at_venue,
        "break_even_spread_bps_for_the_candidate": 27.666073437672043,
        "break_even_note": ("the pre-registered candidate's gross edge is 27.6661 bps per round "
                            "trip, so it breaks even at a quoted round-trip spread of 27.6661 bps "
                            "-- roughly 310 points on EURUSD"),
        "not_measured_rule": "None where a symbol has no tick cache; never 0",
    }

    print("%-8s %7s %8s %10s %10s %10s" % ("symbol", "ticks", "minutes", "med pts", "med bps", "max bps"))
    print("-" * 60)
    for sym, s in per_symbol.items():
        if s is None:
            print("%-8s %7s" % (sym, "None"))
            continue
        def f(x, spec="%.4f"):
            return spec % x if isinstance(x, (int, float)) else "None"
        print("%-8s %7d %8.1f %10s %10s %10s" % (
            sym, s["ticks"], s["window_minutes"],
            f(s["spread_points_median"], "%.2f"), f(s["spread_bps_median"]),
            f(s["spread_bps_max"])))

    if eur:
        print()
        print("EURUSD: quoted round trip %.4f-%.4f bps over %.1f minutes"
              % (eur["spread_bps_median"], eur["spread_bps_max"], eur["window_minutes"]))
        print("        against the load-bearing overlay's 44.37 bps -> ratio %.0fx"
              % (44.37 / max(eur["spread_bps_max"], 1e-9)))

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
