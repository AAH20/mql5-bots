#!/usr/bin/env python3
"""WAVE_PARAMS / R4 -- the boundary-mark audit of every fleet book, plus the four sweeps.

WHY THIS EXISTS. A2's per-bot `gross_edge_bps_per_round_trip` was read as an edge. For two of the
six books it is not one: every winning trade is booked at 23:59:59 on the last trading day of the
year, which is the Strategy Tester closing an open position at its year boundary and marking it
to market. `Apex_VolExpansion`'s 4.2796 bps -- the fleet's best measured edge and the ceiling
quoted in docs/WAVE_PARAMS_VERDICT.md -- is that artefact.

This tool measures, per book, how much of the winning P&L is booked at the boundary versus
intraday. It reads the 168 per-year tester reports through the repo's own guarded parser.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/boundary_audit.py [--write]
"""
from __future__ import annotations

import argparse
import glob
import importlib.util
import json
import os
import sys
from typing import Any, Dict, List, Optional

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
_SRC = os.path.join(_ROOT, "src")
for p in (_SRC, _ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)

from mql5bots.analysis.boundary import boundary_mark_share, is_boundary_timestamp  # noqa: E402

REPORTS = os.path.join(_ROOT, "out", "wave_30y", "reports")
SWEEPS = os.path.join(_ROOT, "out", "wave_params", "sweeps")
OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R4_boundary_marks.json")

BOTS = {
    "Apex_FadeExtreme": "EURUSD",
    "Apex_SessionBreak": "EURUSD",
    "Apex_GoldTrend": "XAUUSD",
    "Apex_VolExpansion": "GBPJPY",
    "Apex_ExecutionAC": "EURUSD",
    "Apex_QuoteLadder": "EURUSD",
}


def _rp():
    spec = importlib.util.spec_from_file_location("_rp", os.path.join(_HERE, "run_pairs.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)      # type: ignore[union-attr]
    return mod


def audit(bot: str, symbol: str, rp: Any) -> Dict[str, Any]:
    files = sorted(glob.glob(os.path.join(REPORTS, "%s_%s_*.htm" % (bot, symbol))))
    win_times: List[str] = []
    gross_boundary = 0.0
    gross_intraday = 0.0
    boundary_net = 0.0
    intraday_net = 0.0
    trades = 0
    per_year_max_wins: Dict[str, int] = {}
    for f in files:
        rec = rp.parse_report_checked(f, expect_symbol=symbol)
        if rec.get("symbol_check") != "OK":
            continue
        year = os.path.basename(f).rsplit("_", 1)[-1].replace(".htm", "")
        wins_this_year = 0
        for c in rp._deal_rows(f):
            if len(c) < 11 or c[3] not in ("buy", "sell"):
                continue
            try:
                pnl = float(c[10].replace(" ", ""))
            except ValueError:
                continue
            # a deal's contribution to the report's Net Profit is profit + commission + swap;
            # without these two the per-book sums do not reconcile to the reports (GoldTrend
            # was $2,121 short on profit alone, which is its gold commission/swap)
            for idx in (8, 9):
                try:
                    pnl += float(c[idx].replace(" ", "") or 0.0)
                except (ValueError, IndexError):
                    pass
            trades += 1
            # the CLEAN decomposition: every trade deal's P&L, attributed by when it was booked
            if is_boundary_timestamp(c[0]):
                boundary_net += pnl
            else:
                intraday_net += pnl
            if pnl > 0.0:
                wins_this_year += 1
                win_times.append(c[0])
                if is_boundary_timestamp(c[0]):
                    gross_boundary += pnl
                else:
                    gross_intraday += pnl
        per_year_max_wins[year] = wins_this_year

    total = gross_boundary + gross_intraday
    share = boundary_mark_share(win_times)
    return {
        "symbol": symbol,
        "reports": len(files),
        "trades_in_deal_tables": trades,
        "winning_deals": len(win_times),
        "winning_deals_at_boundary": sum(1 for t in win_times if is_boundary_timestamp(t)),
        "boundary_share_of_winning_deals": share,
        "gross_profit_boundary_usd": gross_boundary,
        "gross_profit_intraday_usd": gross_intraday,
        "boundary_net_usd": boundary_net,
        "intraday_net_usd": intraday_net,
        "net_usd_from_deals": boundary_net + intraday_net,
        "boundary_share_of_gross_profit": (gross_boundary / total) if total else None,
        "wins_per_year_max": max(per_year_max_wins.values()) if per_year_max_wins else None,
        "wins_per_year": per_year_max_wins,
        "verdict": (
            "ALL of this book's winning P&L is a year-end mark -- there is no realised edge"
            if share == 1.0 else
            "no winning P&L at all -- an empty or entirely losing book"
            if share is None else
            "winners are intraday trades; the gross is a trading result"
            if share == 0.0 else
            "mixed: part of the gross is a year-end mark"
        ),
    }


def _sweep(name: str) -> Optional[Dict[str, Any]]:
    p = os.path.join(SWEEPS, name)
    if not os.path.exists(p):
        return None
    with open(p) as fh:
        d = json.load(fh)
    return {"file": "out/wave_params/sweeps/%s" % name,
            "bot": d.get("bot") or d.get("bot_id"),
            "cells": d.get("summary", {}).get("cells_measured") or len(d.get("cells", []) or []),
            "verdict": d.get("verdict") or d.get("status")}


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)

    rp = _rp()
    books = {bot: audit(bot, sym, rp) for bot, sym in BOTS.items()}

    record = {
        "unit": "R4",
        "wave": "WAVE_PARAMS",
        "purpose": "how much of each book's winning P&L is booked at the tester's year boundary "
                   "rather than by a strategy exit",
        "why": "A2 read gross_edge_bps_per_round_trip as an edge. Where every winner is a "
               "year-end mark, that column is a valuation, not a result.",
        "sample": {
            "vol_expansion_2019": "the only profitable deal is 2019.12.30 23:59:59 (+763.12)",
            "execution_ac_2019": "both profitable deals are 2019.12.30 23:59:59 (+31.45, +214.90)",
            "fade_extreme_2019": "145 winning deals spread through the year, first 2019.01.02 10:30:40",
        },
        "books": books,
        "sweeps": [s for s in (_sweep(n) for n in
                               ("fade_extreme.json", "session_break.json",
                                "gold_trend.json", "execution_ac.json")) if s],
        "not_measured_rule": "None where no winning deal exists to measure; never 0",
    }

    print("%-20s %6s %6s %8s %10s %12s %12s %8s" % (
        "bot", "trades", "wins", "at bdry", "bdry share", "net at bdry", "net intraday", "max w/yr"))
    print("-" * 92)
    for bot, b in books.items():
        def f(x, spec="%.4f"):
            return spec % x if isinstance(x, (int, float)) else "  None"
        print("%-20s %6d %6d %8d %10s %12.2f %12.2f %8s" % (
            bot, b["trades_in_deal_tables"], b["winning_deals"],
            b["winning_deals_at_boundary"], f(b["boundary_share_of_winning_deals"]),
            b["boundary_net_usd"], b["intraday_net_usd"], f(b["wins_per_year_max"], "%d")))
    print()
    for bot, b in books.items():
        if b["boundary_share_of_winning_deals"] == 1.0:
            print("  %s: %s" % (bot, b["verdict"]))

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
