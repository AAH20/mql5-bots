#!/usr/bin/env python3
"""Forward-test collector: turn the EA's fill journal into a gate verdict.

The EA writes one row per deal to MQL5/Files/apex_forward_fills.csv (tab separated). This pairs the
rows by position_id, computes each round trip's realised P&L and notional, and hands the list to
mql5bots.analysis.forward.forward_verdict, which REFUSES on an empty book, an incomplete row, a
window that predates the registration, or a sample below 60 round trips.

It does NOT invent a verdict. With no journal it reports NO_FORWARD_TRADES, which is the truth.

Usage:
  env -u PYTHONPATH /usr/bin/python3 tools/forward_collect.py [--journal PATH] [--write]
Default journal path: <wine prefix>/drive_c/Program Files/MetaTrader 5/MQL5/Files/apex_forward_fills.csv
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from typing import Any, Dict, List, Optional

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for p in (os.path.join(_ROOT, "src"), _ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)

from mql5bots.analysis.forward import forward_verdict, MIN_FORWARD_TRADES  # noqa: E402

OUT = os.path.join(_ROOT, "out", "wave_params", "R26_forward_gate.json")
DEFAULT_JOURNAL = os.path.expanduser(
    "~/Library/Application Support/net.metaquotes.wine.metatrader5/drive_c/"
    "Program Files/MetaTrader 5/MQL5/Files/apex_forward_fills.csv")

# contract value per 1.00 lot, in the quote currency -- the SAME unit the position was sized with
UNITS = {"EURUSD": 100000.0, "GBPUSD": 100000.0, "USDCHF": 100000.0,
         "AUDUSD": 100000.0, "NZDUSD": 100000.0, "US500": 1.0, "XAUUSD": 100.0}


def _unit(symbol: str, price: float) -> Optional[float]:
    if symbol in UNITS:
        return UNITS[symbol]
    if symbol.endswith("JPY"):
        return (100000.0 / price) if price else None
    return None


def parse(path: str) -> Dict[str, Any]:
    if not os.path.exists(path):
        return {"exists": False, "trades": [], "rows": 0,
                "detail": "no journal at %s -- the EA has not run on a live chart yet" % path}
    rows: List[Dict[str, str]] = []
    with open(path, newline="") as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            rows.append(r)
    by_pos: Dict[str, List[Dict[str, str]]] = {}
    for r in rows:
        try:
            by_pos.setdefault(str(r.get("position_id", "")).strip(), []).append(r)
        except Exception:
            continue

    trades: List[Dict[str, Any]] = []
    unpaired = 0
    for pid, rs in by_pos.items():
        if not pid or pid in ("0", ""):
            unpaired += 1
            continue
        rs.sort(key=lambda r: r.get("close_time", ""))
        try:
            vol = float(rs[0]["volume"])
            entry_px = float(rs[0]["price"])
        except (KeyError, ValueError):
            unpaired += 1
            continue
        pnl = 0.0
        for r in rs:
            for k in ("profit", "swap", "commission"):
                try:
                    pnl += float(r.get(k) or 0.0)
                except ValueError:
                    pass
        sym = (rs[0].get("symbol") or "").strip()
        unit = _unit(sym, entry_px)
        if unit is None:
            unpaired += 1
            continue
        trades.append({"time": rs[-1].get("close_time", ""), "pnl_usd": pnl,
                       "notional_usd": vol * unit * entry_px, "symbol": sym,
                       "position_id": pid})
    trades.sort(key=lambda t: t["time"])
    return {"exists": True, "trades": trades, "rows": len(rows),
            "positions": len(by_pos), "unpaired": unpaired}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--journal", default=DEFAULT_JOURNAL)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--buyhold", type=float, default=None,
                    help="buy-and-hold total return over the identical window, as a fraction")
    args = ap.parse_args(argv)

    parsed = parse(args.journal)
    verdict = forward_verdict(parsed["trades"], buyhold_total_return=args.buyhold)
    record = {"unit": "R26", "wave": "WAVE_PARAMS", "journal": args.journal,
              "journal_exists": parsed["exists"], "rows": parsed["rows"],
              "positions": parsed.get("positions"), "unpaired_or_unpriced": parsed.get("unpaired"),
              "round_trips": len(parsed["trades"]), "min_required": MIN_FORWARD_TRADES,
              "verdict": verdict,
              "not_measured_rule": "None where a quantity cannot be computed; never 0"}
    if parsed.get("detail"):
        record["detail"] = parsed["detail"]

    if args.write:
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)

    print("journal:", args.journal)
    print("exists:", parsed["exists"], "| rows:", parsed["rows"],
          "| round trips:", len(parsed["trades"]), "| min:", MIN_FORWARD_TRADES)
    print("verdict:", verdict.get("status"), "-", verdict.get("reason"))
    if verdict.get("detail"):
        print("detail:", verdict["detail"])
    for k in ("net_usd", "gross_bps", "sharpe", "ir", "phi", "passes"):
        if k in verdict:
            print("  %-10s %s" % (k, verdict[k]))
    if args.write:
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
