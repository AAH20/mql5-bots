#!/usr/bin/env python3
"""WAVE_30Y unit Y1 -- extend the 6 FX bots' measured horizon to the FULL span the
MT5 tester can actually serve (measured, not assumed).

Every number comes from a MetaQuotes tester `.htm` report produced on this host by
`tools/extend_fx_horizon.py` -> `run_pass30y.sh` -> `tester_lock.sh`.
Feed is MT5 `Model=1` (1-minute OHLC, bar-modelled) -- NOT a tick feed. Leverage 1:1, deposit 10,000 USD.

IRON RULE: a `NO REPORT` year is ABSENCE OF DATA, never a losing year. It is recorded
as `"status": "MISSING"` and is never averaged, summed, or compared against.

Outputs (all paths relative to the repo root):
  out/wave_30y/reports/<Bot>_<SYM>_<YEAR>.htm       the raw per-year reports
  out/wave_30y/Y1.json                              every number + the command behind it
  out/wave_30y/Y1_progress.jsonl                    append-only progress (crash-safe)

NOTE ON THE REPORT PATH: the per-year reports live under `out/wave_30y/reports/`, NOT under
`docs/multi_year*`. Two pinned regression tests glob `docs/multi_year*/*.htm` and assert an exact
corpus size (49 archived reports); adding files there would break them, and weakening a pinned test
to fit a new artifact is not allowed. The evidence lives under the unit's own `out/wave_30y/` instead.

Run:  /usr/bin/python3 tools/extend_fx_horizon.py [--years 1999 2026] [--only Bot] [--aggregate]
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import subprocess
import sys
from typing import Dict, Optional, Tuple

ROOT = os.path.expanduser("~/knowledge/mql5-bots")
WAVE = os.path.join(ROOT, "out", "wave_30y")
OUTDIR = os.path.join(WAVE, "reports")
RUNNER = os.path.expanduser("~/.hermes/cache/scratch/run_pass30y.sh")
LOCK = os.path.expanduser("~/knowledge/mt5-install/tester_lock.sh")
PROGRESS = os.path.join(WAVE, "Y1_progress.jsonl")

# The 6 FX bots, each on the symbol/timeframe its own pre-existing per-year reports used.
# (bot, symbol, MT5 period number in MINUTES)  60 = H1, 240 = H4
# MT5's tester config `Period` takes MINUTES -- an enum like 16388 is SILENTLY REJECTED
# and the tester falls back to H1 (measured; see ~/knowledge/mt5-install/run_spec_grid.sh:5-6).
BOTS = [
    ("Apex_FadeExtreme", "EURUSD", 60),
    ("Apex_GoldTrend", "XAUUSD", 240),
    ("Apex_VolExpansion", "GBPJPY", 60),
    ("Apex_SessionBreak", "EURUSD", 60),
    ("Apex_ExecutionAC", "EURUSD", 60),
    ("Apex_QuoteLadder", "EURUSD", 60),
]

NUM = r"([\-+]?[0-9][0-9 ,\.]*%?)"


def _text(path: str) -> str:
    b = open(path, "rb").read()
    enc = "utf-16" if b[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8"
    t = re.sub(r"<[^>]+>", " ", b.decode(enc, errors="replace"))
    return " ".join(html.unescape(t).replace("\xa0", " ").split())


def _grab(t: str, label: str, pat: str = NUM) -> Optional[str]:
    m = re.search(re.escape(label) + r"\s*:?\s*" + pat, t)
    return m.group(1).strip().replace(" ", "") if m else None


def _num(s: Optional[str]) -> Optional[float]:
    if not s:
        return None
    m = re.search(r"-?\d[\d ]*\.?\d*", s.replace(",", "."))
    return float(m.group(0).replace(" ", "")) if m else None


def _dd(t: str, which: str) -> Dict[str, Optional[float]]:
    """Parse 'Balance Drawdown Maximal: 508.29 (5.07%)' -> {'abs':508.29,'rel_pct':5.07}."""
    m = re.search(re.escape(which) + r"\s*:?\s*([\-+]?[0-9][0-9 ,\.]*)\s*\(([\-+]?[0-9\.]+)%\)", t)
    if not m:
        return {"abs": None, "rel_pct": None}
    return {"abs": _num(m.group(1)), "rel_pct": float(m.group(2))}


def parse_report(path: str) -> dict:
    t = _text(path)
    hdr = re.search(r"Expert:\s*([^\s]+)\s*Symbol:\s*([^\s]+)\s*Period:\s*([^\s]+)\s*\(([^)]+)\)", t)
    rec = {
        "expert": hdr.group(1) if hdr else None,
        "symbol": hdr.group(2) if hdr else None,
        "period": hdr.group(3) if hdr else None,
        "window": hdr.group(4) if hdr else None,
        "trades": _num(_grab(t, "Total Trades", r"([0-9]+)")),
        "net_profit": _num(_grab(t, "Total Net Profit")),
        "profit_factor": _num(_grab(t, "Profit Factor")),
        "gross_profit": _num(_grab(t, "Gross Profit")),
        "gross_loss": _num(_grab(t, "Gross Loss")),
        "maxdd_balance": _dd(t, "Balance Drawdown Maximal"),
        "maxdd_equity": _dd(t, "Equity Drawdown Maximal"),
        "maxdd_balance_absolute": _num(_grab(t, "Balance Drawdown Absolute")),
        "maxdd_equity_absolute": _num(_grab(t, "Equity Drawdown Absolute")),
        "sharpe": _num(_grab(t, "Sharpe Ratio")),
        "history_quality": _grab(t, "History Quality", r"([0-9]+%)"),
        "bars": _num(_grab(t, "Bars", r"([0-9]+)")),
        "ticks": _num(_grab(t, "Ticks", r"([0-9]+)")),
    }
    # A report with ZERO bars is not a measurement -- it is the tester's empty output
    # for a window the broker cannot serve. Treated as MISSING, never as a result.
    if not rec["bars"]:
        rec["_no_data"] = True
    return rec


def run_pass(bot: str, sym: str, period: int, year: int, out_path: str) -> Tuple[str, Optional[str]]:
    frm, to = f"{year}.01.01", f"{year}.12.31"
    cmd = ["bash", LOCK, "bash", RUNNER, bot, sym, str(period), frm, to, out_path]
    p = subprocess.run(cmd, capture_output=True, text=True)
    tail = (p.stdout + p.stderr).strip().splitlines()
    tail = tail[-1] if tail else ""
    if p.returncode == 0 and os.path.exists(out_path):
        return "REPORT", tail
    if p.returncode == 75:
        return "NOT_MEASURED_LOCK", tail  # lock never acquired -- NOT a bot failure
    return "MISSING", tail


def aggregate() -> dict:
    """Fold Y1_progress.jsonl into out/wave_30y/Y1.json. MISSING years are recorded,
    never summed, never averaged, never compared against."""
    if not os.path.exists(PROGRESS):
        raise SystemExit("no progress file")
    recs = [json.loads(l) for l in open(PROGRESS) if l.strip()]
    # Collapse duplicate runs of the same (bot,symbol,year): PREFER a REPORT record over a
    # MISSING one -- a later transient MISSING must not mask an earlier good report.
    best = {}  # type: Dict[Tuple[str, str, int], dict]
    for r in recs:
        k = (r["bot"], r["symbol"], int(r["year"]))
        cur = best.get(k)
        if cur is None or (r.get("status") == "REPORT" and cur.get("status") != "REPORT"):
            best[k] = r
        elif r.get("status") == cur.get("status"):
            best[k] = r  # same status: keep the latest
    recs = list(best.values())
    # Re-parse every report straight from disk: the progress record is a cache and the
    # earliest records predate the `bars`/`ticks` fields. The .htm is the source of truth.
    for r in recs:
        p = r.get("report")
        if r.get("status") == "REPORT" and p and os.path.exists(p):
            fresh = parse_report(p)
            r.update(fresh)
            if fresh.get("_no_data"):
                r["status"] = "MISSING_NO_DATA"
    by_bot = {}  # type: Dict[str, dict]
    for r in recs:
        b = by_bot.setdefault(r["bot"], {"bot": r["bot"], "symbol": r["symbol"],
                                         "period": r.get("period"), "years": {}})
        b["years"][int(r["year"])] = r

    bots_out = {}
    for bot, b in by_bot.items():
        years = b["years"]
        served = {y: r for y, r in sorted(years.items()) if r["status"] == "REPORT"}
        missing = sorted(y for y, r in years.items() if r["status"] != "REPORT")
        total_net = sum(r["net_profit"] for r in served.values() if r["net_profit"] is not None)
        total_trades = sum(int(r["trades"]) for r in served.values() if r["trades"] is not None)
        pos = sum(1 for r in served.values() if (r["net_profit"] or 0) > 0)
        ddb = max((r["maxdd_balance"] for r in served.values()), key=lambda d: d["abs"] or -1)
        dde = max((r["maxdd_equity"] for r in served.values()), key=lambda d: d["abs"] or -1)
        # A bot that opened ZERO trades in every measured year has NO performance to report.
        # Its tester net (0.00) is not a P&L -- it is an empty book. NOT MEASURED, never 0.
        no_trades = (total_trades == 0)
        bots_out[bot] = {
            "symbol": b["symbol"], "period": next((r["period"] for r in served.values()
                                                   if r.get("period")), b["period"]),
            "first_served_year": min(served) if served else None,
            "last_served_year": max(served) if served else None,
            "measured_years": sorted(served),
            "missing_years": missing,
            "per_year": {str(y): {
                "status": "MEASURED" if (r["trades"] or 0) > 0 else "MEASURED_NO_TRADES",
                "trades": r["trades"], "net_profit": r["net_profit"],
                "profit_factor": r["profit_factor"],
                "maxdd_balance_abs": r["maxdd_balance"]["abs"],
                "maxdd_balance_rel_pct": r["maxdd_balance"]["rel_pct"],
                "maxdd_equity_abs": r["maxdd_equity"]["abs"],
                "maxdd_equity_rel_pct": r["maxdd_equity"]["rel_pct"],
                "bars": r.get("bars"), "history_quality": r.get("history_quality"),
                "report": os.path.relpath(r["report"], ROOT),
            } for y, r in sorted(served.items())},
            "totals": {
                "performance": ("NOT MEASURED (the EA opened 0 trades in every measured year)"
                                if no_trades else "MEASURED"),
                "net_profit_sum_over_measured_years": None if no_trades else round(total_net, 2),
                "trades_sum_over_measured_years": total_trades,
                "positive_years": pos,
                "measured_year_count": len(served),
                "positive_year_ratio": f"{pos}/{len(served)}" if served else "n/a",
                "worst_maxdd_balance": None if no_trades else ddb,
                "worst_maxdd_equity": None if no_trades else dde,
            },
        }

    # per-symbol measured floor (the honest ceiling for this data set)
    floor = {}  # type: Dict[str, set]
    for r in recs:
        if r["status"] == "REPORT":
            floor.setdefault(r["symbol"], set()).add(int(r["year"]))
    horizon = {}
    for s, ys in floor.items():
        first = min(ys)
        served_bars = sorted(r["bars"] for r in recs
                             if r["symbol"] == s and r["status"] == "REPORT" and r.get("bars"))
        med = served_bars[len(served_bars) // 2] if served_bars else None
        # evidence for the floor: bars/ticks/quality of the earliest served year
        ev = next((r for r in recs if r["symbol"] == s and int(r["year"]) == first
                   and r["status"] == "REPORT"), {})
        fb = ev.get("bars") or 0
        horizon[s] = {"first_served_year": first, "years_served": sorted(ys),
                      "first_year_bars": ev.get("bars"), "first_year_ticks": ev.get("ticks"),
                      "first_year_history_quality": ev.get("history_quality"),
                      "median_year_bars": med,
                      "note": ("PARTIAL first year" if (med and fb < 0.5 * med) else "full year")}

    out = {
        "unit": "Y1", "wave": "WAVE_30Y",
        "purpose": "extend the 6 FX bots' measured horizon from 6 years (2019-2024) to the "
                   "full span the MT5 tester can serve",
        "feed": "MT5 Strategy Tester Model=1 (1-minute OHLC, bar-modelled) -- NOT a tick feed",
        "leverage": "1:1", "deposit_usd": 10000, "currency": "USD", "optimization": 0,
        "runner": "tools/extend_fx_horizon.py -> ~/.hermes/cache/scratch/run_pass30y.sh",
        "serialization": "every tester run behind bash ~/knowledge/mt5-install/tester_lock.sh",
        "iron_rule": "a NO REPORT year is ABSENCE OF DATA, never a losing year; recorded MISSING, "
                     "never summed, averaged, or compared",
        "measured_horizon_per_symbol": horizon,
        "exclusions": {
            "NO_REPORT_is_MISSING": "a year the tester returns nothing for is recorded MISSING, "
                                    "never a loss and never averaged in",
            "bars_zero_is_NOT_MEASURED": "a report the tester produces with Bars=0 is a "
                                         "measurement of NOTHING; it is excluded and shown as "
                                         "NOT MEASURED with the bars=0 figure. Evidence: XAUUSD "
                                         "2001 and 2003 produced reports with bars=0.0 (history "
                                         "absent for gold before 2004); EURUSD/GBPJPY served "
                                         "full-year bars throughout.",
            "zero_trades_is_NOT_MEASURED": "an EA that opens 0 trades in every year has no P&L; "
                                           "its tester net 0.00 is an EMPTY BOOK, not a result "
                                           "(Apex_QuoteLadder).",
        },
        "brief_vs_measured": {
            "brief_assumed_floor": "EURUSD/XAUUSD ~2017 (log line: 'EURUSD: history data begins "
                                   "from 2017.05.22')",
            "measured_floor": {s: horizon[s]["first_served_year"] for s in horizon},
            "why": "the 2017.05.22 log line was the LOCAL .hcc cache floor at the time; the "
                   "MetaQuotes-Demo server serves far deeper M1 history and the tester downloads "
                   "it on demand. Measured, not assumed.",
        },
        "bots": bots_out,
        "raw_progress_file": os.path.relpath(PROGRESS, ROOT),
    }
    path = os.path.join(WAVE, "Y1.json")
    with open(path, "w") as fh:
        json.dump(out, fh, indent=2, sort_keys=False)
    print(f"wrote {path}")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--years", type=int, nargs=2, default=[2014, 2026],
                    metavar=("START", "END"), help="inclusive year range")
    ap.add_argument("--only", default=None, help="run only this bot")
    ap.add_argument("--aggregate", action="store_true", help="fold progress into Y1.json")
    args = ap.parse_args()

    if args.aggregate:
        aggregate()
        return 0

    os.makedirs(OUTDIR, exist_ok=True)
    os.makedirs(WAVE, exist_ok=True)

    # resume: load any already-parsed records
    done = {}  # type: Dict[Tuple[str, str, int], dict]
    if os.path.exists(PROGRESS):
        for line in open(PROGRESS):
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            done[(r["bot"], r["symbol"], r["year"])] = r

    for bot, sym, period in BOTS:
        if args.only and bot != args.only:
            continue
        for year in range(args.years[0], args.years[1] + 1):
            key = (bot, sym, year)
            out_path = os.path.join(OUTDIR, f"{bot}_{sym}_{year}.htm")
            if key in done and done[key]["status"] == "REPORT" and os.path.exists(out_path):
                print(f"  skip {bot} {sym} {year} (cached)", flush=True)
                continue
            status, tail = run_pass(bot, sym, period, year, out_path)
            rec = {"bot": bot, "symbol": sym, "period": period, "year": year,
                   "status": status, "runner_tail": tail, "report": out_path}
            if status == "REPORT":
                rec.update(parse_report(out_path))
                if rec.get("_no_data"):
                    rec["status"] = "MISSING_NO_DATA"
            print(f"  {status:16s} {bot:20s} {sym:7s} {year}", flush=True)
            with open(PROGRESS, "a") as fh:
                fh.write(json.dumps(rec) + "\n")
            done[key] = rec

    print(f"progress records: {len(done)}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
