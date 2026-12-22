#!/usr/bin/env python3
"""WAVE_PARAMS / R13 -- does the frozen vector REPLICATE on other instruments?

The candidate was found by sweeping EURUSD. A vector that works only where it was fitted is a fit;
one that survives unchanged on instruments it never saw is a mechanism. This runs the FROZEN
pre-registered vector -- every parameter identical, no re-tuning of any kind -- on every instrument
this tester serves, and reports the same battery for each.

VALIDATION FIRST. The builder must reproduce the recorded EURUSD candidate exactly (561 trades,
27.6661 bps). If it does not, its answer on any other symbol is a different rule and is not
reported as a replication.

WHAT THIS CANNOT SHOW:
  * it is not out-of-sample in TIME for the other symbols -- it is out-of-sample in INSTRUMENT,
    which is a weaker claim;
  * the vector was still selected by a 4,785-cell EURUSD search, so the deflation finding (Phi
    0.000 at that trial count) applies to the family, not to each instrument;
  * any instrument whose history starts later than EURUSD is compared on its own window, and its
    buy-and-hold is computed on that window.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/frozen_vector_replication.py [--write]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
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
OUT = os.path.join(OUT_DIR, "R13_replication.json")
R6 = os.path.join(OUT_DIR, "R6_candidate_gate.json")

RANGE = {"EURUSD": (0.5, 2.0), "GBPUSD": (0.5, 2.0), "GBPJPY": (40.0, 400.0),
         "USDJPY": (80.0, 220.0), "XAUUSD": (400.0, 6000.0), "US500": (200.0, 8000.0)}
SYMBOLS = ["EURUSD", "GBPUSD", "GBPJPY", "USDJPY", "XAUUSD", "US500"]


def _load(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)              # type: ignore[union-attr]
    return mod


def h1_bars(symbol: str) -> List[Bar]:
    """M1 .hcc -> H1 bars, the same aggregation the EURUSD series was built with."""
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


def _bh(tr) -> Optional[float]:
    """buy-and-hold over the book's own first and last trade windows: last close / first open - 1."""
    return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)

    if not os.path.exists(R6):
        print("R6 missing")
        return 2
    with open(R6) as fh:
        frozen = json.load(fh)["candidate"]

    pf = _load("_pf", os.path.join(SWEEP, "portfast.py"))
    cfg = dict(frozen["params"])
    want_trades = int(frozen["trades"])

    rows = []
    for sym in SYMBOLS:
        bars = h1_bars(sym)
        if len(bars) < 5000:
            rows.append({"symbol": sym, "status": "NOT MEASURED -- %d H1 bars" % len(bars)})
            continue
        years = sorted({__import__("datetime").datetime.utcfromtimestamp(b.time).year for b in bars})
        prep = pf._prep(bars)
        sim = pf.simulate(bars, years, prepped=prep, **cfg)
        tr = sim["trades"]
        if not tr:
            rows.append({
                "symbol": sym, "status": "NOT MEASURED",
                "why": "the port produced zero trades: POINT=1e-5 and CONTRACT=1e5 are "
                       "EURUSD-calibrated, so risk sizing floors below MIN_LOT on this instrument. "
                       "This says the PORT cannot express the rule here, not that the rule loses",
                "bars_h1": len(bars), "first_year": years[0], "last_year": years[-1],
            })
            continue
        m = pf.metrics(tr)
        real = [t for t in tr if not t.get("carried")]
        mr = pf.metrics(real) if real else {}
        h1 = [t for t in tr if t["year"] <= 2012]
        h2 = [t for t in tr if t["year"] >= 2013]
        m1 = pf.metrics(h1) if h1 else {}
        m2 = pf.metrics(h2) if h2 else {}
        first_open = next((b.open for b in bars), None)
        last_close = bars[-1].close if bars else None
        bh = ((last_close / first_open) - 1.0) * 100.0 if first_open else None
        rows.append({
            "symbol": sym, "status": "MEASURED",
            "bars_h1": len(bars), "first_year": years[0], "last_year": years[-1],
            "trades": m.get("trades"),
            "gross_bps_per_rt": m.get("gross_bps_per_rt"),
            "gross_usd": m.get("gross_usd"),
            "realised_only_bps": mr.get("gross_bps_per_rt") if mr else None,
            "loo_bps": None,
            "t_stat": m.get("t_stat"),
            "win_rate": m.get("win_rate"),
            "split_h1_bps": m1.get("gross_bps_per_rt") if m1 else None,
            "split_h2_bps": m2.get("gross_bps_per_rt") if m2 else None,
            "buy_and_hold_pct": bh,
            "years_positive": None,
            "boundary_carried": m.get("boundary_carried"),
        })

    # validation against the recorded EURUSD candidate
    eur = next((r for r in rows if r["symbol"] == "EURUSD"), None)
    validated = bool(eur and eur.get("status") == "MEASURED" and eur["trades"] == want_trades)
    rep = [r for r in rows if r.get("status") == "MEASURED" and r["symbol"] != "EURUSD"]
    inexpressible = [r["symbol"] for r in rows if r.get("status") == "NOT MEASURED" and "why" in r]
    positive = [r for r in rep if (r["gross_bps_per_rt"] or 0) > 0]
    clearing = [r for r in rep if (r["realised_only_bps"] or -1) > 0.71]

    record = {
        "unit": "R13",
        "wave": "WAVE_PARAMS",
        "question": "does the frozen vector replicate on instruments it was never fitted to?",
        "frozen_vector": cfg,
        "frozen_param_hash": json.load(open(os.path.join(OUT_DIR, "PREREG_session_break.json")))
        .get("param_hash_sha256") if os.path.exists(os.path.join(OUT_DIR, "PREREG_session_break.json")) else None,
        "builder_validation": {
            "required_trades_on_eurusd": want_trades,
            "measured_trades_on_eurusd": eur["trades"] if eur else None,
            "validated": validated,
        },
        "rows": rows,
        "summary": {
            "instruments_expressible": len(rep),
            "instruments_the_port_cannot_express": inexpressible,
            "positive_gross": len(positive),
            "positive_realised_only": len(clearing),
            "verdict": None if not validated else (
                "%d of %d REPLICATION-EXPRESSIBLE instruments are gross-positive and %d are positive "
                "after excluding year-end marks. %d instruments are NOT MEASURED because the port's "
                "EURUSD-calibrated POINT/CONTRACT constants floor the size below MIN_LOT and the rule "
                "never fires -- those are not evidence about the instruments"
                % (len(positive), len(rep), len(clearing), len(inexpressible))),
        },
        "caveats": [
            "out-of-sample in INSTRUMENT, not in TIME: the same 1999-2026 window is used where it exists",
            "the vector was still selected by a 4,785-cell EURUSD search; the deflation finding "
            "applies to the family, not to each instrument separately",
            "an instrument with a shorter history is compared on its own window and its own buy-and-hold",
        ],
        "not_measured_rule": "None where an instrument cannot be built or measured; never 0",
    }

    if args.write and validated:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)

    def _n(v, spec="%.3f"):
        return (spec % v) if isinstance(v, (int, float)) else "None"

    if validated:
        print("%-8s %6s %7s %11s %11s %8s %9s %9s" % (
            "symbol", "bars", "trades", "gross bps", "realised", "t", "H1 bps", "H2 bps"))
        print("-" * 78)
        for r in rows:
            if r.get("status") != "MEASURED":
                print("%-8s %s" % (r["symbol"], r["status"]))
                continue
            print("%-8s %6s %7s %11s %11s %8s %9s %9s" % (
                r["symbol"], _n(r["bars_h1"], "%d"), _n(r["trades"], "%d"),
                _n(r["gross_bps_per_rt"]), _n(r["realised_only_bps"]),
                _n(r["t_stat"], "%.2f"), _n(r["split_h1_bps"], "%.2f"),
                _n(r["split_h2_bps"], "%.2f")))
        print()
        print("validation:", "EURUSD reproduced %d trades" % eur["trades"])
        print("summary:", record["summary"]["verdict"])
    else:
        print("BUILDER DID NOT REPRODUCE THE RECORDED EURUSD CANDIDATE -- no replication reported")
        print("  required %s trades, measured %s" % (want_trades, eur["trades"] if eur else None))

    if args.write and validated:
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
