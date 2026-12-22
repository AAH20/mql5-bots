#!/usr/bin/env python3
"""WAVE_PARAMS / R1 -- the EXACT parameters each book would have needed to clear the gate.

The inverse question, answered only from MEASURED quantities:

  1. what gross edge per round trip did the book earn?            (A2, gross_edge_bps_per_roundtrip)
  2. what gross edge does it need?                                (A2, 2 x measured cost = 44.37 bps)
  3. at what per-leg cost would its OWN edge break even?          (edge / 2)
  4. what win rate would break even at its OWN average win/loss?   (reports: gross profit/loss, counts)
  5. what payoff ratio would break even at its OWN win rate?
  6. how many trades can its gross P&L pay for?                    (turnover budget)

Nothing here is estimated, fitted or tuned. Each row is an identity on a number already in
a record; the only new arithmetic is the inversion.

Reports are read THROUGH `parse_report_checked` so a report whose deal table names another
instrument cannot enter a book (the Apex_GoldTrend defect, 2026-10-20).

Usage:  env -u PYTHONPATH /usr/bin/python3 tools/required_parameters.py [--write]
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
from mql5bots.analysis.required import (  # noqa: E402
    book_requirements,
    break_even_cost_bps,
    cost_per_trade_usd,
    edge_gap_multiple,
    required_edge_bps,
    required_trade_count,
)

A2 = os.path.join(_ROOT, "out", "wave_alpha", "A2.json")
REPORTS = os.path.join(_ROOT, "out", "wave_30y", "reports")
OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R5_required_guarded.json")

MEASURED_COST_BPS = 22.185   # A2.cost_model.measured_mean_bps_per_change
LEGS = 2                     # A2.cost_model.round_trip: TWO position changes


def _load_run_pairs():
    """Reuse the repo's own guarded report parser -- do not rebuild it."""
    spec = importlib.util.spec_from_file_location("_rp", os.path.join(_HERE, "run_pairs.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)          # type: ignore[union-attr]
    return mod


def _wins_from_pct(s: Optional[str]) -> Optional[int]:
    """'3 (1.01%)' -> 3.  The COUNT is the first integer; the percentage is derived and lossy."""
    if not s:
        return None
    head = s.split("(")[0].strip()
    try:
        return int(float(head.replace(" ", "")))
    except ValueError:
        return None


def book_from_reports(bot: str, symbol: str, rp: Any) -> Dict[str, Any]:
    """Aggregate every ACCEPTED per-year report for one (bot, symbol) pair."""
    pattern = os.path.join(REPORTS, "%s_%s_*.htm" % (bot, symbol))
    files = sorted(glob.glob(pattern))
    accepted: List[str] = []
    refused: List[Dict[str, str]] = []
    win_times: List[str] = []
    trades = 0
    wins = 0
    gross_profit = 0.0
    gross_loss = 0.0
    net = 0.0
    for f in files:
        rec = rp.parse_report_checked(f, expect_symbol=symbol)
        verdict = rec.get("symbol_check")
        if verdict != "OK":
            refused.append({"file": os.path.basename(f), "status": str(verdict)})
            continue
        n = rec.get("trades")
        w = _wins_from_pct(rec.get("profit_trades_pct"))
        gp = rec.get("gross_profit")
        gl = rec.get("gross_loss")
        np_ = rec.get("net_profit")
        if n is None or w is None or gp is None or gl is None:
            refused.append({"file": os.path.basename(f), "status": "INCOMPLETE_ROW"})
            continue
        accepted.append(os.path.basename(f))
        # the guard's input: WHEN each winning trade was booked. A win at the year boundary is
        # the tester closing an open position, not a strategy exit.
        for c in rp._deal_rows(f):
            if len(c) >= 11 and c[3] in ("buy", "sell"):
                try:
                    if float(c[10].replace(" ", "")) > 0.0:
                        win_times.append(c[0])
                except ValueError:
                    continue
        trades += int(n)
        wins += int(w)
        gross_profit += float(gp)
        gross_loss += float(gl)
        net += float(np_ or 0.0)

    losses = trades - wins
    avg_win = (gross_profit / wins) if wins else None
    avg_loss = (abs(gross_loss) / losses) if losses else None
    return {
        "reports_matched": len(files),
        "reports_accepted": len(accepted),
        "reports_refused": refused,
        "trades": trades,
        "wins": wins,
        "losses": losses,
        "gross_profit": gross_profit,
        "gross_loss": gross_loss,
        "report_net": net,
        "win_rate": (wins / trades) if trades else None,
        "avg_win": avg_win,
        "avg_loss": avg_loss,
        "payoff": (avg_win / avg_loss) if (avg_win and avg_loss) else None,
        "winning_deals_sampled": len(win_times),
        "boundary_share_of_winners": boundary_mark_share(win_times),
    }


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true", help="write out/wave_params/R1_required.json")
    args = ap.parse_args(argv)

    a2 = json.load(open(A2))
    rp = _load_run_pairs()

    target_bps = required_edge_bps(MEASURED_COST_BPS, LEGS)
    per_bot: Dict[str, Any] = {}

    for bot, v in sorted(a2["per_bot"].items()):
        symbol = v.get("symbol")
        edge = v.get("gross_edge_bps_per_roundtrip")
        trades = v.get("trades_total") or 0
        cpt = cost_per_trade_usd(v["net_usd"]["0.0"], v["net_usd"][str(MEASURED_COST_BPS)], trades)
        book = book_from_reports(bot, symbol, rp) if symbol else {}

        # the win-rate / payoff requirements need the COST IN THE SAME UNITS as win/loss,
        # i.e. USD per trade, which is exactly the added-cost figure A2 already carries.
        # the guard is CALLED here, on the reporting path -- a requirement derived from year-end
        # marks is refused rather than printed as a target
        reqs = book_requirements(book.get("avg_win"), book.get("avg_loss"),
                                 book.get("win_rate"), cpt,
                                 book.get("boundary_share_of_winners"))

        per_bot[bot] = {
            "symbol": symbol,
            "period": v.get("period"),
            "years_served": v.get("years_served"),
            "status": v.get("status"),
            # --- measured -------------------------------------------------------------
            "measured": {
                "trades": trades,
                "gross_edge_bps_per_round_trip": edge,
                "net_usd_at_22_185": v["net_usd"][str(MEASURED_COST_BPS)],
                "cost_usd_per_trade": cpt,
                "turnover_notional_usd": v.get("turnover_notional_usd"),
                "buyhold_total_return": v.get("buyhold_total_return"),
                "report_book": book,
            },
            # --- required -------------------------------------------------------------
            "required": {
                "gross_edge_bps_per_round_trip": target_bps,
                "break_even_cost_bps_per_leg": break_even_cost_bps(edge, LEGS),
                "edge_shortfall_bps": (target_bps - edge) if isinstance(edge, (int, float)) else None,
                "edge_gap_multiple_vs_own": edge_gap_multiple(target_bps, edge),
                "win_rate": reqs["win_rate"],
                "payoff_ratio": reqs["payoff_ratio"],
                "boundary_marked": reqs["boundary_marked"],
                "boundary_refusal_reason": reqs["reason"],
                "trade_budget": required_trade_count(
                    v.get("gross_net_usd"), cpt),
                "turnover_reduction_pct": v.get("required_turnover_reduction_pct", {}).get(
                    str(MEASURED_COST_BPS)),
            },
            "verdict": {
                "positive_gross_edge": bool(isinstance(edge, (int, float)) and edge > 0),
                "edge_clears_required": bool(isinstance(edge, (int, float)) and edge >= target_bps),
                "note": (
                    "EMPTY BOOK -- 0 trades, nothing measured" if not trades else
                    "gross edge is negative: no multiple of a losing edge reaches the requirement"
                    if isinstance(edge, (int, float)) and edge <= 0 else
                    "positive gross edge, but short of the round-trip cost"
                ),
            },
        }

    # The ceiling may only be drawn from books whose gross is INTRADAY. A boundary-marked book's
    # gross edge is a year-end valuation, so including it puts an artefact at the top of the table
    # -- which is exactly how VolExpansion's 4.2796 bps became "the fleet's best edge".
    observed = {b: d["measured"]["gross_edge_bps_per_round_trip"]
                for b, d in per_bot.items()
                if isinstance(d["measured"]["gross_edge_bps_per_round_trip"], (int, float))
                and not d["required"]["boundary_marked"]}
    best_bot = max(observed, key=lambda b: observed[b]) if observed else None
    best_edge = observed[best_bot] if best_bot else None

    record = {
        "unit": "R5",
        "wave": "WAVE_PARAMS",
        "supersedes_for_the_requirement_columns": (
            "R1_required.json -- R1 computed required win rates from winning trades that were "
            "booked at the tester's year boundary. R1 is left unmodified as the pre-guard record."
        ),
        "boundary_guard": (
            "a book whose winning trades are >= 50% year-boundary marks has NO realised edge, so "
            "its required win rate and payoff are refused (both None, reason BOUNDARY_MARKED). "
            "Wired into this reporting path; measured on VolExpansion 0.7143 and ExecutionAC 0.6438."
        ),
        "purpose": (
            "the inverse question: the EXACT parameter values each book would have needed to clear "
            "the alpha gate, computed only from measured quantities"
        ),
        "feed": "MT5 Strategy Tester Model=1 (1-minute OHLC, bar-modelled); reports in out/wave_30y/reports",
        "cost_model_bps_per_leg": MEASURED_COST_BPS,
        "legs_per_round_trip": LEGS,
        "required_gross_edge_bps_per_round_trip": target_bps,
        "why_two_legs": "A2.cost_model.round_trip: TWO position changes -> 2 x c bps of traded notional",
        "ceiling_observed": {
            "bot": best_bot,
            "gross_edge_bps_per_round_trip": best_edge,
            "gap_multiple_vs_required": edge_gap_multiple(target_bps, best_edge),
            "label": "FETCHED -- the highest gross edge measured by a book whose winning P&L is "
                     "booked INTRADAY. Boundary-marked books are excluded: their gross is a "
                     "year-end valuation. This is the observed ceiling on the configurations "
                     "actually tested, NOT proof that no parameter anywhere reaches the requirement.",
        },
        "not_measured_rule": (
            "None = NOT MEASURED, never 0. A book with 0 trades has no win rate, no payoff and no "
            "cost per trade; every derived field stays None."
        ),
        "per_bot": per_bot,
    }

    print("required gross edge per round trip: %.4f bps  (%.3f bps x %d legs)"
          % (target_bps, MEASURED_COST_BPS, LEGS))
    print()
    hdr = "%-20s %6s %9s %9s %9s %9s %8s %8s" % (
        "bot", "trades", "edge bps", "needs", "BE cost", "win%", "req win%", "req pay")
    print(hdr)
    print("-" * len(hdr))
    for bot, d in per_bot.items():
        m, r, b = d["measured"], d["required"], d["measured"]["report_book"]
        def f(x, spec="%.4f"):
            return spec % x if isinstance(x, (int, float)) else "  None"
        print("%-20s %6d %9s %9s %9s %9s %8s %8s" % (
            bot.replace("Apex_", ""), m["trades"], f(m["gross_edge_bps_per_round_trip"]),
            f(r["gross_edge_bps_per_round_trip"]), f(r["break_even_cost_bps_per_leg"]),
            f(b.get("win_rate"), "%.4f"), f(r["win_rate"], "%.4f"), f(r["payoff_ratio"], "%.3f")))
    print()
    print("observed ceiling: %s at %.4f bps -- %.2fx short of the requirement"
          % (best_bot, best_edge, edge_gap_multiple(target_bps, best_edge) or -1))

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
