#!/usr/bin/env python3
"""WAVE_PARAMS / R16 -- make the engine instrument-agnostic, then replicate for real.

R13 found the frozen vector could only be expressed on GBPUSD: the port hardcodes POINT = 1e-5 and
CONTRACT = 1e5, both EURUSD conventions, so on XAUUSD, US500 and the JPY pairs the risk sizing
floors below MIN_LOT and the rule never fires. Those came back NOT MEASURED -- correctly, but it
means four of six instruments were never actually tested.

This removes the defect instead of excusing it. Sizing becomes instrument-agnostic:

    lots = equity * risk / (stop_distance * unit_value)

where `unit_value` is the account-currency P&L for a 1.0 price move per lot:

    USD-quoted pairs (EURUSD, GBPUSD, USDCHF)   contract          (100,000)
    XAUUSD                                      100 oz            (100)
    US500                                       1 index unit      (1)
    USDJPY                                      100,000 / price   (P&L is in JPY)

Margin is priced the same way, so the 90%-of-equity cap and the MIN_LOT floor stay meaningful.

VALIDATION: on EURUSD this must reproduce the recorded candidate exactly (561 trades, 27.6661 bps).
If it does not, the portable sizing has changed the rule and nothing else is reported.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/portable_replication.py [--write]
"""
from __future__ import annotations

import argparse
import datetime
import importlib.util
import json
import math
import os
import statistics
import sys
from typing import Any, Dict, List, Optional

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for p in (os.path.join(_ROOT, "src"), _ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)

from mql5bots.core import Bar                              # noqa: E402
from mql5bots.respec.session_break import parse_hcc_m1      # noqa: E402

HIST = os.path.expanduser(
    "~/Library/Application Support/net.metaquotes.wine.metatrader5/drive_c/"
    "Program Files/MetaTrader 5/Bases/MetaQuotes-Demo/history")
SWEEP = os.path.expanduser("~/.hermes/cache/scratch/sweep_session")
OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R16_portable_replication.json")
R6 = os.path.join(OUT_DIR, "R6_candidate_gate.json")

RANGE = {"EURUSD": (0.5, 2.0), "GBPUSD": (0.5, 2.0), "USDCHF": (0.5, 2.0),
         "GBPJPY": (40.0, 400.0), "USDJPY": (80.0, 220.0),
         "XAUUSD": (400.0, 6000.0), "US500": (200.0, 8000.0)}

#: contract size per lot, and the price-move value in ACCOUNT currency per lot
SPEC = {
    "EURUSD": {"contract": 100000.0, "unit": 100000.0, "usd_quoted": True},
    "GBPUSD": {"contract": 100000.0, "unit": 100000.0, "usd_quoted": True},
    "USDCHF": {"contract": 100000.0, "unit": 100000.0, "usd_quoted": False},
    "USDJPY": {"contract": 100000.0, "unit": None, "usd_quoted": False},   # 100000 / price
    "GBPJPY": {"contract": 100000.0, "unit": None, "usd_quoted": False},   # 100000 / USDJPY
    "XAUUSD": {"contract": 100.0, "unit": 100.0, "usd_quoted": True},
    "US500":  {"contract": 1.0, "unit": 1.0, "usd_quoted": True},
}
MIN_LOT, MAX_LOT, LOT_STEP, RISK = 0.01, 1.0, 0.01, 0.01


def _load_entry():
    spec = importlib.util.spec_from_file_location("_ec", os.path.join(_HERE, "entry_controls.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)              # type: ignore[union-attr]
    return mod


def h1_bars(symbol: str) -> List[Bar]:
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
            k = ts - (ts % 3600)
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


def make_sizing(symbol: str, usdjpy: Optional[Dict[int, float]] = None):
    spec = SPEC[symbol]

    def unit_value(price: float, ts: Optional[int]) -> Optional[float]:
        if spec["unit"] is not None:
            return spec["unit"]
        if symbol == "USDJPY":
            return (100000.0 / price) if price else None
        # GBPJPY: P&L is in JPY; convert through the USDJPY rate at the same hour
        if usdjpy and ts is not None:
            rate = usdjpy.get(ts - (ts % 3600))
            if rate:
                return 100000.0 / rate
        return None

    def sizing(equity: float, stop_distance: float, price: float, ts: Optional[int] = None) -> float:
        if stop_distance <= 0 or equity <= 0 or price <= 0:
            return 0.0
        uv = unit_value(price, ts)
        if uv is None:
            return 0.0
        raw = (equity * RISK) / (stop_distance * uv)
        margin_per_lot = spec["contract"] * price if spec["usd_quoted"] else spec["contract"]
        cap = (equity * 0.90) / margin_per_lot if margin_per_lot > 0 else raw
        lots = min(raw, cap, MAX_LOT)
        lots = math.floor(lots / LOT_STEP) * LOT_STEP
        return lots if lots >= MIN_LOT else 0.0

    sizing.unit = unit_value          # the caller needs the same unit for P&L, not just for size
    return sizing


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)

    ec = _load_entry()
    pf = ec._pf()
    entry = ec.run

    with open(R6) as fh:
        frozen = json.load(fh)["candidate"]
    want_bps = float(frozen["gross_bps_per_round_trip"])
    want_n = int(frozen["trades"])
    cfg = dict(frozen["params"])

    usdjpy_map = None
    rows = []
    for sym in ["EURUSD", "GBPUSD", "USDCHF", "USDJPY", "GBPJPY", "XAUUSD", "US500"]:
        bars = h1_bars(sym)
        if len(bars) < 5000:
            rows.append({"symbol": sym, "status": "NOT MEASURED -- %d H1 bars" % len(bars)})
            continue
        if sym == "GBPJPY":
            if usdjpy_map is None:
                usdjpy_map = {b.time: b.close for b in h1_bars("USDJPY")}
        years = sorted({datetime.datetime.utcfromtimestamp(b.time).year for b in bars})
        prepped = pf._prep(bars)
        sf = make_sizing(sym, usdjpy_map if sym == "GBPJPY" else None)
        tr = entry(pf, bars, prepped, mode="real", sizing_fn=sf, **{k: v for k, v in cfg.items()
                                                                   if k in ("open_hour", "session_hours",
                                                                                                            "range_bars", "atr_mult", "hold_bars")})
        if not tr:
            rows.append({"symbol": sym, "status": "NOT MEASURED -- the portable engine produced no trades",
                         "bars_h1": len(bars)})
            continue
        m = pf.metrics(tr)
        real = [t for t in tr if not t.get("carried")]
        mr = pf.metrics(real) if real else {}
        h1 = [t for t in tr if t["year"] <= 2012]
        h2 = [t for t in tr if t["year"] >= 2013]
        first_open, last_close = bars[0].open, bars[-1].close
        rows.append({
            "symbol": sym, "status": "MEASURED", "bars_h1": len(bars),
            "first_year": years[0], "last_year": years[-1],
            "trades": m.get("trades"), "gross_bps_per_rt": m.get("gross_bps_per_rt"),
            "realised_only_bps": mr.get("gross_bps_per_rt") if mr else None,
            "t_stat": m.get("t_stat"), "win_rate": m.get("win_rate"),
            "split_h1_bps": pf.metrics(h1).get("gross_bps_per_rt") if h1 else None,
            "split_h2_bps": pf.metrics(h2).get("gross_bps_per_rt") if h2 else None,
            "buy_and_hold_pct": ((last_close / first_open) - 1.0) * 100.0 if first_open else None,
        })

    eur = next((r for r in rows if r["symbol"] == "EURUSD"), None)
    validated = bool(eur and eur.get("status") == "MEASURED" and eur["trades"] == want_n
                     and abs((eur.get("gross_bps_per_rt") or 0) - want_bps) < 1e-6)
    others = [r for r in rows if r.get("status") == "MEASURED" and r["symbol"] != "EURUSD"]
    pos = [r for r in others if (r.get("gross_bps_per_rt") or 0) > 0]
    pos_real = [r for r in others if (r.get("realised_only_bps") or -1) > 0]

    # the decisive aggregate: is the rule's edge a property of the RULE or of the ONE instrument?
    xs = [r["gross_bps_per_rt"] for r in others if r.get("gross_bps_per_rt") is not None]
    cross = None
    if len(xs) > 2:
        mu, sd = statistics.mean(xs), statistics.stdev(xs)
        se = sd / (len(xs) ** 0.5)
        eur_bps = eur["gross_bps_per_rt"] if eur else None
        cross = {
            "n": len(xs), "mean_bps": mu, "sd_bps": sd, "se_bps": se,
            "t_stat": (mu / se) if se else None,
            "eurusd_bps": eur_bps,
            "eurusd_over_cross_mean": (eur_bps / mu) if (eur_bps and mu) else None,
            "reading": ("the rule's aggregate edge across instruments it was not fitted to is "
                        "%.2f bps (t %.2f) against %.2f bps where it was fitted -- a %.1fx "
                        "outlier" % (mu, (mu / se) if se else 0.0, eur_bps or 0.0,
                                     (eur_bps / mu) if (eur_bps and mu) else 0.0)),
        }
    record = {
        "unit": "R16",
        "wave": "WAVE_PARAMS",
        "purpose": "remove the EURUSD-calibrated POINT/CONTRACT defect and replicate for real",
        "frozen_vector": cfg,
        "sizing": "lots = equity*risk / (stop_distance * unit_value); unit_value per instrument, "
                  "margin priced in account currency",
        "validation": {"required_trades": want_n, "measured_trades": eur["trades"] if eur else None,
                       "required_bps": want_bps,
                       "measured_bps": eur.get("gross_bps_per_rt") if eur else None,
                       "validated": validated},
        "rows": rows,
        "cross_instrument": cross,
        "summary": {
            "instruments_measured": len(others),
            "gross_positive": len(pos),
            "realised_positive": len(pos_real),
            "verdict": None if not validated else (
                "%d of %d instruments are gross-positive and %d are positive after excluding "
                "year-end marks" % (len(pos), len(others), len(pos_real))),
        },
        "not_measured_rule": "None where an instrument cannot be built or measured; never 0",
    }

    if args.write and validated:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)

    if not validated:
        print("PORTABLE ENGINE DID NOT REPRODUCE EURUSD -- nothing reported")
        print("  required %d trades / %.4f bps; measured %s" % (
            want_n, want_bps, eur.get("gross_bps_per_rt") if eur else None))
        return 1

    print("%-8s %8s %7s %11s %11s %8s %8s %8s %9s" % (
        "symbol", "bars", "trades", "gross bps", "realised", "t", "H1", "H2", "B&H %"))
    print("-" * 82)
    for r in rows:
        if r.get("status") != "MEASURED":
            print("%-8s %s" % (r["symbol"], r.get("status")))
            continue
        f = lambda v, s="%.3f": (s % v) if isinstance(v, (int, float)) else "None"
        print("%-8s %8d %7d %11s %11s %8s %8s %8s %9s" % (
            r["symbol"], r["bars_h1"], r["trades"], f(r["gross_bps_per_rt"]),
            f(r["realised_only_bps"]), f(r["t_stat"], "%.2f"), f(r["split_h1_bps"], "%.1f"),
            f(r["split_h2_bps"], "%.1f"), f(r["buy_and_hold_pct"], "%.1f")))
    print()
    print("validation: EURUSD %d trades / %.4f bps (recorded %d / %.4f) -> %s" % (
        eur["trades"], eur["gross_bps_per_rt"], want_n, want_bps, "OK" if validated else "REFUSED"))
    if cross:
        print("cross-instrument: mean %+.3f bps (sd %.2f, se %.2f, t %.2f) over %d instruments"
              % (cross["mean_bps"], cross["sd_bps"], cross["se_bps"], cross["t_stat"] or 0.0, cross["n"]))
        print("  EURUSD %.3f bps = %.1fx the cross-instrument mean" % (
            cross["eurusd_bps"] or 0.0, cross["eurusd_over_cross_mean"] or 0.0))
    print("summary:", record["summary"]["verdict"])
    if args.write:
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
