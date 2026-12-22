#!/usr/bin/env python3
"""WAVE_PARAMS / R9 -- the spread the TESTER itself charged, recovered from its own fills.

WHY. R8 measured the venue's quoted spread from the live tick cache, but EURUSD's window there is
only 6.9 minutes (its cache fills fastest). The archived per-year reports hold something better:
every deal's actual FILL PRICE, across 28 years, and the M1 bar that fill landed in.

MT5's tester fills a BUY at the ASK and a SELL at the BID, while an M1 bar's open is a bid-side
price. So for fills that land on a bar's open:

    buy_fill  - bar_open  ~=  +spread
    sell_fill - bar_open  ~=   0
    => spread estimate = median(buy delta) - median(sell delta)

That recovers the spread the tester applied, over the whole history, from the tester's own
behaviour rather than from a quote snapshot.

WHAT IT CANNOT DO:
  * a fill that does NOT land on a bar open contributes bar-range noise, so the estimator is only
    meaningful if a large share of deltas cluster at a few discrete values (points);
  * slippage is not separable from spread this way;
  * if the tester charges no spread, buy and sell deltas coincide and the estimate is ~0 -- which
    is itself the finding: the backtest then excludes the cost entirely.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/tester_spread.py [--write]
"""
from __future__ import annotations

import argparse
import collections
import importlib.util
import json
import os
import statistics
import sys
from typing import Any, Dict, List, Optional, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for p in (os.path.join(_ROOT, "src"), _ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)

HIST = os.path.expanduser(
    "~/Library/Application Support/net.metaquotes.wine.metatrader5/drive_c/"
    "Program Files/MetaTrader 5/Bases/MetaQuotes-Demo/history")
REPORTS = os.path.join(_ROOT, "out", "wave_30y", "reports")
OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R9_tester_spread.json")

#: (symbol, year, bot) samples -- spread by construction the same per venue-symbol-year, so a few
#: years is enough; the point is the estimator and its agreement across years.
SAMPLES = [("EURUSD", 2019, "Apex_SessionBreak"), ("EURUSD", 2021, "Apex_SessionBreak"),
           ("EURUSD", 2024, "Apex_SessionBreak"), ("EURUSD", 2019, "Apex_ExecutionAC"),
           ("GBPJPY", 2021, "Apex_VolExpansion"), ("XAUUSD", 2021, "Apex_GoldTrend")]

POINT = {"EURUSD": 1e-5, "GBPUSD": 1e-5, "GBPJPY": 1e-3, "XAUUSD": 0.01, "US500": 0.01}


def _rp():
    spec = importlib.util.spec_from_file_location("_rp", os.path.join(_HERE, "run_pairs.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)          # type: ignore[union-attr]
    return mod


def _bars(symbol: str, year: int, price_range):
    """M1 bars keyed by the epoch second of the bar's own open."""
    from mql5bots.respec.session_break import parse_hcc_m1
    path = os.path.join(HIST, symbol, "%d.hcc" % year)
    if not os.path.exists(path):
        return {}
    try:
        raw = parse_hcc_m1(path, price_range=price_range)
    except Exception:
        return {}
    out = {}
    for b in raw:
        try:
            ts, op = int(b[0]), float(b[1])
        except (TypeError, ValueError, IndexError):
            continue
        out[ts] = op
    return out


def _parse_time(s: str) -> Optional[int]:
    """'2019.03.04 10:30:40' -> epoch second, treating the report's clock as UTC (MT5 server time)."""
    try:
        import datetime
        y, mo, d = (int(x) for x in s[:10].split("."))
        hh, mm, ss = (int(x) for x in s[11:19].split(":"))
        return int(datetime.datetime(y, mo, d, hh, mm, ss, tzinfo=datetime.timezone.utc).timestamp())
    except Exception:
        return None


def measure(symbol: str, year: int, bot: str, rp: Any) -> Optional[Dict[str, Any]]:
    price_range = {"EURUSD": (0.5, 2.0), "GBPJPY": (40.0, 400.0),
                   "XAUUSD": (400.0, 6000.0), "US500": (200.0, 8000.0)}.get(symbol, (0.5, 2.0))
    bars = _bars(symbol, year, price_range)
    report = os.path.join(REPORTS, "%s_%s_%d.htm" % (bot, symbol, year))
    if not bars or not os.path.exists(report):
        return None
    pt = POINT.get(symbol)
    deltas: Dict[str, List[float]] = {"buy": [], "sell": []}
    unmatched = 0
    for c in rp._deal_rows(report):
        if len(c) < 11 or c[3] not in ("buy", "sell"):
            continue
        t = _parse_time(c[0])
        try:
            price = float(c[6].replace(" ", ""))
        except ValueError:
            continue
        if t is None:
            continue
        op = bars.get(t - (t % 60)) or bars.get(t)
        if op is None:
            unmatched += 1
            continue
        deltas[c[3]].append(price - op)
    if not deltas["buy"] or not deltas["sell"]:
        return None
    def med(xs):
        return statistics.median(xs)
    est = (med(deltas["buy"]) - med(deltas["sell"])) / pt if pt else None
    mid = statistics.median(list(bars.values())) if bars else None
    hist = collections.Counter(round(v / pt, 1) for v in deltas["buy"] + deltas["sell"]) if pt else {}
    # VALIDITY, encoded rather than assumed: the estimator needs fills that land ON a bar open.
    # A SELL fills at the bid, which is the bar's open, so its median delta must be ~0; a bot that
    # enters intrabar (ExecutionAC slices across a horizon) violates that and yields nonsense --
    # it produced a NEGATIVE "-15 point spread" on EURUSD 2019 before this check existed.
    valid = (len(deltas["buy"]) >= 50 and len(deltas["sell"]) >= 50
             and abs(med(deltas["sell"]) / pt) <= 1.0)
    return {
        "symbol": symbol, "year": year, "bot": bot,
        "estimator_valid": bool(valid),
        "validity_rule": "needs >=50 fills per side AND the SELL median at the bar open (<=1 point)",
        "bars": len(bars),
        "buy_fills": len(deltas["buy"]), "sell_fills": len(deltas["sell"]),
        "unmatched_fills": unmatched,
        "median_buy_delta_points": (med(deltas["buy"]) / pt) if pt else None,
        "median_sell_delta_points": (med(deltas["sell"]) / pt) if pt else None,
        "spread_estimate_points": est,
        "spread_estimate_bps": ((est * pt / mid) * 1e4) if (pt and est is not None and mid) else None,
        "mid_price": mid,
        "delta_histogram_points": dict(hist.most_common(6)),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)

    rp = _rp()
    rows = []
    for symbol, year, bot in SAMPLES:
        got = measure(symbol, year, bot, rp)
        if got is None:
            rows.append({"symbol": symbol, "year": year, "bot": bot,
                         "status": "NOT MEASURED -- no bars, no report, or no two-sided fills"})
        else:
            got["status"] = "MEASURED"
            rows.append(got)

    valid = [r for r in rows if r.get("status") == "MEASURED" and r.get("estimator_valid")]
    worst = max(valid, key=lambda r: r["spread_estimate_points"]) if valid else None
    record = {
        "unit": "R9",
        "valid_samples": len(valid),
        "invalid_samples": [r for r in rows if r.get("status") == "MEASURED"
                            and not r.get("estimator_valid")],
        "worst_valid_spread_bps": worst["spread_estimate_bps"] if worst else None,
        "worst_valid_sample": ("%s %d %s" % (worst["symbol"], worst["year"], worst["bot"])) if worst else None,
        "ratio_vs_44_37_overlay": (44.37 / worst["spread_estimate_bps"]) if (worst and worst["spread_estimate_bps"]) else None,
        "wave": "WAVE_PARAMS",
        "purpose": "the spread the TESTER applied, recovered from its own fills across years",
        "estimator": "median(buy_fill - bar_open) - median(sell_fill - bar_open), in points",
        "caveat": "a fill that does not land on a bar open adds bar-range noise; the estimator is "
                  "credible only where the deltas cluster on a few discrete point values",
        "samples": rows,
        "not_measured_rule": "None where the sample cannot be measured; never 0",
    }

    print("%-8s %-5s %-22s %6s %6s %10s %10s %s" % (
        "symbol", "year", "bot", "buys", "sells", "med buy", "med sell", "spread pts"))
    print("-" * 88)
    for r in rows:
        if r.get("status") != "MEASURED":
            print("%-8s %-5s %-22s %s" % (r["symbol"], r["year"], r["bot"], r["status"]))
            continue
        print("%-8s %-5d %-22s %6d %6d %10.2f %10.2f %10.2f" % (
            r["symbol"], r["year"], r["bot"], r["buy_fills"], r["sell_fills"],
            r["median_buy_delta_points"], r["median_sell_delta_points"],
            r["spread_estimate_points"] or 0.0))

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
