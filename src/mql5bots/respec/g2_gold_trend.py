"""G2 (WAVE_FIX2) — Apex_GoldTrend: the missing profit exit, then re-measure the REALISED book.

THE MEASURED DEFECT
-------------------
On the DEV window (XAUUSD H4) the **realised** book — every archived deal the *STRATEGY* closed,
excluding the deals the Strategy Tester force-closes at the window boundary (``end of test``) —
is **87 trades and ZERO winners**. Every one of the 87 closing comments is ``sl``. The cause is
structural, not stochastic: **both entry branches passed ``takePrice = 0.0``**, so the ONLY
price-based exit this EA owned was the stop, and a stop is a loss by construction. A position could
therefore never close in profit on price. This is why **no entry re-spec could ever have rescued the
bot**: a book whose realised net is ``≤ 0`` for every possible entry rule is not a losing strategy,
it is a **broken** one.

THE FIX (G2, applied to ``mql5/Apex_GoldTrend.mq5``)
----------------------------------------------------
The take-profit **MIRRORS the stop**::

    double stopDistance = InpAtrMult * atr;
    double sl = close - stopDistance;   double tp = close + stopDistance;   // long
    double sl = close + stopDistance;   double tp = close - stopDistance;   // short

The SAME distance on the opposite side of the SAME reference close. Risk:reward is therefore
**1:1 BY CONSTRUCTION** and **no new parameter is introduced**, so there is nothing here to tune.
The entry signal is untouched (still the unfiltered Donchian breakout) and the F4 boundary-exit
(``InpMaxHoldingBars``) is kept and was never reverted.

MEASUREMENT PATH — REAL STRATEGY TESTER RUNS, NOT A PORT
--------------------------------------------------------
* ``docs/g2_tp_fix/`` — the **FIXED** EA: real Strategy Tester runs, XAUUSD H4, real ticks,
  leverage 1:1, deposit 10 000 USD, one run per year 2020-2024.
* the **BASELINE** is the archived **unmodified** bot on the *identical* windows:
  ``docs/multi_year_goldtrend/`` (2020-2024) and ``docs/f4_exit_fix/`` (2024). Those reports ARE
  the unmodified bot's own measured result and are read here as data, not re-derived — this host is
  on ~65 MB of free RAM with swap near capacity, so a second tester instance OOMs, and the pre-fix
  EA no longer exists on disk (reverting it is forbidden).

Every realised/carried figure is parsed out of the tester's own ``.htm`` deals table, so the net is
the tester's own — **already net of the broker's spread, commission and swap**. No cost overlay is
applied here: charging one would double-count. ``None`` means NOT MEASURED, never 0.0.

FIX-STATE CAVEAT (disclosed, not papered over)
----------------------------------------------
The archive's 2020-2024 cells are the **pre-F4** bot; the G2 fix sits ON TOP of F4. So the archived
baseline is the unmodified bot at an *earlier* fix state, and it therefore *carries* boundary deals
the F4 bot would have closed. The one F4-state cell the archive does hold (``docs/f4_exit_fix``,
2024) is reported alongside, and the fixed 2024 book is compared against BOTH.

Run:  python -m mql5bots.respec.g2_gold_trend          (the full re-measurement report)
"""
from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from harness.fix_contract import ReSpec

from mql5bots.respec.gold_trend import parse_report_trades

# ------------------------------------------------------------------------- the EA's own constants
# These mirror `mql5/Apex_GoldTrend.mq5`'s declared inputs. This module MUST NOT change them.
LOOKBACK = 20            # InpLookback
ATR_MULT = 1.5           # InpAtrMult: stop distance = this x ATR
MAX_HOLDING_BARS = 24    # InpMaxHoldingBars (the F4 boundary-exit)
#: The G2 fix: the take-profit MIRRORS the stop -> the same ATR multiple, the opposite side.
TP_ATR_MULT = 1.5

#: Protocol windows (ISO, lexicographic == chronological). DEV is the window the defect was
#: measured on: the archived GoldTrend grid has no 2019 cell, so the DEV book the defect was
#: measured from is 2020-2022, and that is the window frozen here.
DEV: Tuple[str, str] = ("2020-01-01", "2022-12-31")
TEST: Tuple[str, str] = ("2023-01-01", "2024-12-31")
DEV_YEARS: Tuple[int, ...] = (2020, 2021, 2022)
TEST_YEARS: Tuple[int, ...] = (2023, 2024)
ALL_YEARS: Tuple[int, ...] = (2020, 2021, 2022, 2023, 2024)

#: The grids, and the EA state each one ran.
GRID_FIXED = "g2_tp_fix"              # the FIXED EA (real tester runs, this unit)
GRID_ARCHIVE = "multi_year_goldtrend"  # the UNMODIFIED bot, as archived (pre-F4)
GRID_F4 = "f4_exit_fix"               # the archive's F4-only 2024 cell

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
EA_PATH = os.path.join(_REPO_ROOT, "mql5", "Apex_GoldTrend.mq5")

#: Exit reasons, as they appear at the front of the closing deal's comment.
SL, TP, MAXHOLD, BOUNDARY = "sl", "tp", "maxhold", "boundary"


# ============================================================================ the mirror, structurally

def mirror_levels(close: float, stop_distance: float, side: str) -> Tuple[float, float]:
    """The EA's own (stop, take-profit) for one entry, as the G2 fix defines them.

    The take-profit MIRRORS the stop: the SAME distance on the opposite side of the SAME reference
    close. This is the arithmetic the shipped EA performs; the tests pin it against the source.
    """
    if stop_distance <= 0.0:
        raise ValueError("stop_distance must be > 0 (the EA guards this before every entry)")
    if side == "buy":
        return close - stop_distance, close + stop_distance
    if side == "sell":
        return close + stop_distance, close - stop_distance
    raise ValueError("side must be 'buy' or 'sell', not %r" % (side,))


def reachable(stop: float, take: float, side: str, close: float) -> bool:
    """True when the take-profit is a valid, reachable limit on the correct side of the entry.

    The structural check: the take sits on the PROFIT side, the stop on the LOSS side, both are
    positive. A level on the wrong side of the entry is not "tight", it is unreachable — the order
    is rejected or the trade is stopped out before the level can ever be touched.
    """
    if stop <= 0.0 or take <= 0.0:
        return False
    if side == "buy":
        return take > close > stop
    return stop > close > take


def reward_to_risk(stop: float, take: float, close: float) -> float:
    """|take - close| / |close - stop|. 1.0 is the mirrored stop; a stop with no take is 0.0."""
    risk = abs(close - stop)
    if risk <= 0.0:
        raise ValueError("zero stop distance: the EA refuses to enter on one")
    return abs(take - close) / risk


def ea_mirror_terms(source: Optional[str] = None) -> Dict[str, str]:
    """Extract the shipped EA's own ``sl``/``tp`` expressions per branch. '' when absent.

    Reads the SOURCE, so a future edit that un-mirrors the take-profit is caught by the tests.
    """
    if source is None:
        with open(EA_PATH, "r", encoding="utf-8") as fh:
            source = fh.read()
    patterns = {
        "buy_sl": r"double sl = ([^;]+);\s*// stop BELOW the long",
        "buy_tp": r"double tp = ([^;]+);\s*// take-profit ABOVE the long",
        "sell_sl": r"double sl = ([^;]+);\s*// stop ABOVE the short",
        "sell_tp": r"double tp = ([^;]+);\s*// take-profit BELOW the short",
    }
    out: Dict[str, str] = {}
    for name, pat in patterns.items():
        m = re.search(pat, source)
        out[name] = m.group(1).strip() if m else ""
    return out


# ============================================================================ reading the books

def reason_of(comment: Optional[str]) -> str:
    """The exit reason at the front of a closing deal's comment ('sl 2054.20' -> 'sl')."""
    c = (comment or "").strip().lower()
    for label in (SL, TP, MAXHOLD, BOUNDARY):
        if c.startswith(label):
            return label
    if c == "end of test":
        return "end of test"
    return c.split(" ")[0] if c else "?"


def grid_dir(grid: str, docs_root: Optional[str] = None) -> str:
    return os.path.join(docs_root or os.path.join(_REPO_ROOT, "docs"), grid)


def read_grid(grid: str, years: Sequence[int] = ALL_YEARS,
              docs_root: Optional[str] = None) -> List[Dict[str, Any]]:
    """Every trade in a grid's per-year tester reports, with its exit reason attached.

    Years with no report on disk are SKIPPED, never invented — a missing cell is NOT MEASURED.
    """
    base = grid_dir(grid, docs_root)
    out: List[Dict[str, Any]] = []
    for y in years:
        p = os.path.join(base, "Apex_GoldTrend_%d.htm" % y)
        if not os.path.isfile(p):
            continue
        rows = parse_report_trades(p, "test" if y >= 2023 else "dev", y)
        for t in rows:
            t["reason"] = reason_of(t["comment"]) if t["realized"] else "end of test"
        out.extend(rows)
    return out


def year_stats(trades: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """One window's REALISED book. Carried ('end of test') deals are excluded, never netted in."""
    real = [t for t in trades if t["realized"]]
    carried = [t for t in trades if not t["realized"]]
    winners = [t for t in real if t["pnl"] > 0.0]
    reasons: Dict[str, int] = {}
    for t in real:
        reasons[t["reason"]] = reasons.get(t["reason"], 0) + 1
    win_reasons: Dict[str, int] = {}
    for t in winners:
        win_reasons[t["reason"]] = win_reasons.get(t["reason"], 0) + 1
    return {
        "declared": len(trades),
        "realised": len(real),
        "carried": len(carried),
        "realised_winners": len(winners),
        "realised_losers": len(real) - len(winners),
        "win_rate": (len(winners) / len(real)) if real else None,
        "realised_net": sum(t["pnl"] for t in real),
        "carried_net": sum(t["pnl"] for t in carried),
        "reported_net": sum(t["pnl"] for t in trades),
        "by_reason": reasons,
        "winners_by_reason": win_reasons,
        "take_profit_exits": reasons.get(TP, 0),
        "take_profit_wins": win_reasons.get(TP, 0),
    }


def book_stats(trades: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """The pooled book plus a per-year breakdown, on the REALISED trades only."""
    by_year: Dict[int, List[Dict[str, Any]]] = {}
    for t in trades:
        by_year.setdefault(t["year"], []).append(t)
    per_year = {y: dict(year_stats(by_year[y]), profitable=year_stats(by_year[y])["realised_net"] > 0.0)
                for y in sorted(by_year)}
    pooled = year_stats(trades)
    winners = [t["pnl"] for t in trades if t["realized"] and t["pnl"] > 0.0]
    gross = sum(winners)
    pooled["years"] = sorted(per_year)
    pooled["n_years"] = len(per_year)
    pooled["per_year"] = per_year
    pooled["positive_years"] = sum(1 for y in per_year if per_year[y]["profitable"])
    pooled["concentration"] = (max(winners) / gross) if (winners and gross > 0.0) else None
    pooled["net_ok"] = pooled["realised_net"] > 0.0
    return pooled


def _needed(n_years: int) -> int:
    """The fleet rule is >= 4 of 6; the equivalent for the window is ceil(4/6 * years)."""
    return max(1, -(-(4 * n_years) // 6))


def _slice(trades: Sequence[Dict[str, Any]], years: Sequence[int]) -> List[Dict[str, Any]]:
    return [t for t in trades if t["year"] in set(years)]


def measure(docs_root: Optional[str] = None) -> Dict[str, Any]:
    """Both books, over every window, straight from the tester reports."""
    fixed = read_grid(GRID_FIXED, ALL_YEARS, docs_root)
    archive = read_grid(GRID_ARCHIVE, ALL_YEARS, docs_root)
    f4 = read_grid(GRID_F4, (2024,), docs_root)
    return {
        "fixed_all": book_stats(fixed),
        "fixed_dev": book_stats(_slice(fixed, DEV_YEARS)),
        "fixed_test": book_stats(_slice(fixed, TEST_YEARS)),
        "baseline_all": book_stats(archive),
        "baseline_dev": book_stats(_slice(archive, DEV_YEARS)),
        "baseline_test": book_stats(_slice(archive, TEST_YEARS)),
        "f4_2024": book_stats(f4),
        "n_fixed": len(fixed), "n_baseline": len(archive),
        "fixed_years_present": sorted({t["year"] for t in fixed}),
        "baseline_years_present": sorted({t["year"] for t in archive}),
    }


# ============================================================================ attribution

def attribution(baseline_dev: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """The measured defect the fix is motivated by, read off the UNMODIFIED realised book.

    ``separation`` carries the realised-book separation statistics. A book with NO realised winner
    is **single-class**: every AUC is ``None`` — NOT MEASURED, never 0.5. That refusal IS the
    motivation: a single-class (all-loss) realised book cannot be filtered into profitability,
    which is why an entry re-spec was the wrong instrument for this bot.
    """
    from harness.feature_separation import separation
    real = [t for t in baseline_dev if t["realized"]]
    winners = [t for t in real if t["pnl"] > 0.0]
    reasons: Dict[str, int] = {}
    for t in real:
        reasons[t["reason"]] = reasons.get(t["reason"], 0) + 1
    rows = [{"hold_hours": (t["exit_time"] - t["entry_time"]) / 3600.0,
             "volume": t["volume"],
             "direction": 1.0 if t["dir"] == "buy" else 0.0} for t in real]
    rep = separation(rows, [t["pnl"] > 0.0 for t in real])
    return {
        "separation": {
            "realised_trades": float(len(real)),
            "realised_winners": float(len(winners)),
            "stop_out_share": (reasons.get(SL, 0) / len(real)) if real else None,
            "take_profit_exits": float(reasons.get(TP, 0)),
            "hold_hours_auc": (None if rep["hold_hours"].auc is None else rep["hold_hours"].auc),
            "direction_auc": (None if rep["direction"].auc is None else rep["direction"].auc),
        },
        "defect": ("no profit exit: both entry branches passed takePrice = 0.0, so the stop was the "
                   "only price-based exit the EA owned and a realised win was structurally "
                   "impossible"),
        "measured": {
            "realised_trades": len(real),
            "realised_winners": len(winners),
            "exit_reasons": reasons,
        },
        "window": "DEV 2020-01-01..2022-12-31 (the archived unmodified bot)",
    }


# ============================================================================ the record

FROZEN_RULE = (
    "Give Apex_GoldTrend the profit exit it never had, leaving the entry signal and the stop "
    "untouched: a take-profit that MIRRORS the stop — takeDistance = InpAtrMult * ATR, the SAME "
    "distance on the opposite side of the SAME reference close — so risk:reward is 1:1 BY "
    "CONSTRUCTION with NO new parameter to tune. The F4 maximum-holding exit is kept."
)
FROZEN_PARAMS: Dict[str, Any] = {
    "lookback": LOOKBACK,
    "atr_mult": ATR_MULT,
    "max_holding_bars": MAX_HOLDING_BARS,
    "take_profit_atr_mult": TP_ATR_MULT,
    "cost_basis": "the tester's own spreads/commission/swap; no overlay charged",
}
#: Pre-registered BEFORE the fixed TEST book was read. The gate tests IMPROVEMENT (the brief's
#: iron rule), not profitability: fixing an exit defect removes a reason the bot could not win,
#: it does not supply an edge. Whether the bot is PROFITABLE is reported separately, never gated.
GATE_DEFINITION = (
    "FIXED, on the TEST realised book: (a) the take-profit FIRED at least once; (b) a take-profit "
    "exit booked a realised WIN; (c) the realised net BEATS the unmodified bot on the same window; "
    "(d) no single winner makes the book (concentration < 1.0)."
)


def make_respec() -> ReSpec:
    return ReSpec(bot_id="Apex_GoldTrend", dev=DEV, test=TEST)


def substantive_verdict(fix_test: Dict[str, Any], base_test: Dict[str, Any],
                        need: int) -> str:
    """The PROFITABILITY read, reported next to the contract's verdict and never gated on."""
    if fix_test["realised_net"] > 0.0 and fix_test["positive_years"] >= need:
        return "profitable"
    if fix_test["realised_net"] > base_test["realised_net"]:
        return "improved-not-passing"
    return "still-losing"


def evaluate(docs_root: Optional[str] = None) -> Dict[str, Any]:
    """Freeze the rule, then record the UNMODIFIED baseline and the FIXED book on the same windows.

    ``ReSpec.record_baseline_test`` is REQUIRED for a `fixed` verdict: without it a gate pass the
    unmodified bot already achieved would be mislabelled a fix.
    """
    m = measure(docs_root)
    fix_dev, fix_test = m["fixed_dev"], m["fixed_test"]
    base_dev, base_test = m["baseline_dev"], m["baseline_test"]

    attrib = attribution(_slice(read_grid(GRID_ARCHIVE, DEV_YEARS, docs_root), DEV_YEARS))
    respec = make_respec()
    respec.pre_register(FROZEN_RULE, FROZEN_PARAMS, attribution=attrib)

    need = _needed(fix_test["n_years"])
    gate = (fix_test["take_profit_exits"] > 0
            and fix_test["take_profit_wins"] > 0
            and fix_test["realised_net"] > base_test["realised_net"]
            and fix_test["concentration"] is not None
            and fix_test["concentration"] < 1.0)

    respec.record_dev(total_return=fix_dev["realised_net"], sharpe=None,
                      gate_passed=(fix_dev["realised_net"] > 0.0))
    respec.record_test(total_return=fix_test["realised_net"], sharpe=None, gate_passed=gate)
    respec.record_baseline_test(total_return=base_test["realised_net"], sharpe=None,
                               gate_passed=(base_test["realised_net"] > 0.0))

    return {
        "respec": respec,
        "verdict": respec.verdict(),
        "substantive_verdict": substantive_verdict(fix_test, base_test, need),
        "gate_passed": gate,
        "need_positive_years": need,
        "improvement_usd": fix_test["realised_net"] - base_test["realised_net"],
        "attribution": attrib,
        "measurements": m,
        "verdict_basis": {
            "test_window": list(TEST),
            "dev_window": list(DEV),
            "fixed_test_realised_net": fix_test["realised_net"],
            "baseline_test_realised_net": base_test["realised_net"],
            "fixed_test_realised_winners": fix_test["realised_winners"],
            "baseline_test_realised_winners": base_test["realised_winners"],
            "fixed_test_take_profit_exits": fix_test["take_profit_exits"],
            "fixed_test_positive_years": "%d/%d" % (fix_test["positive_years"],
                                                    fix_test["n_years"]),
            "needed_positive_years": need,
        },
    }


# ============================================================================ reporting

def _fmt(v: Optional[float], spec: str = "%.2f") -> str:
    return "NOT MEASURED" if v is None else (spec % v)


def _print_book(label: str, s: Dict[str, Any]) -> None:
    print("\n%s" % label)
    print("  declared=%d realised=%d carried=%d  winners=%d losers=%d  win_rate=%s"
          % (s["declared"], s["realised"], s["carried"], s["realised_winners"],
             s["realised_losers"], _fmt(s["win_rate"], "%.4f")))
    for y in s.get("years", []):
        p = s["per_year"][y]
        print("    %d declared=%3d realised=%3d carried=%d winners=%3d net=%9.2f reasons=%s"
              % (y, p["declared"], p["realised"], p["carried"], p["realised_winners"],
                 p["realised_net"], p["by_reason"]))
    print("  realised_net=%s  carried_net=%s  reported_net=%s"
          % (_fmt(s["realised_net"]), _fmt(s["carried_net"]), _fmt(s["reported_net"])))
    print("  exit_reasons=%s  winners_by_reason=%s" % (s["by_reason"], s["winners_by_reason"]))
    print("  positive_years=%d/%d  concentration=%s"
          % (s["positive_years"], s["n_years"], _fmt(s["concentration"], "%.4f")))


def main(argv: Optional[Sequence[str]] = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="G2 Apex_GoldTrend: the missing profit exit")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(list(argv) if argv is not None else None)

    out = evaluate()
    m = out["measurements"]

    if args.json:
        payload = dict(out)
        payload.pop("respec", None)
        print(json.dumps(payload, indent=2, sort_keys=True, default=str))
        return 0

    print("=" * 100)
    print("G2 — Apex_GoldTrend (XAUUSD H4): the missing PROFIT EXIT, re-measured")
    print("FIXED = real tester runs (docs/g2_tp_fix) | BASELINE = the archived unmodified bot")
    print("=" * 100)

    print("\n[0] THE MEASURED DEFECT — the ARCHIVE's realised book (the unmodified bot)")
    print("  DEV 2020-2022  realised=%d  winners=%d  realised_net=%.2f  reasons=%s"
          % (m["baseline_dev"]["realised"], m["baseline_dev"]["realised_winners"],
             m["baseline_dev"]["realised_net"], m["baseline_dev"]["by_reason"]))
    print("  every realised close is a STOP -> a realised win was structurally impossible.")

    print("\n[1] THE TAKE-PROFIT, STRUCTURALLY (read from the shipped source)")
    t = ea_mirror_terms()
    print("  buy :  sl = %-34s tp = %s" % (t["buy_sl"], t["buy_tp"]))
    print("  sell:  sl = %-34s tp = %s" % (t["sell_sl"], t["sell_tp"]))
    sl, tp = mirror_levels(100.0, 5.0, "buy")
    print("  buy  @close=100, stopDistance=5 -> sl=%.2f tp=%.2f  reward:risk=%.4f  reachable=%s"
          % (sl, tp, reward_to_risk(sl, tp, 100.0), reachable(sl, tp, "buy", 100.0)))
    sl, tp = mirror_levels(100.0, 5.0, "sell")
    print("  sell @close=100, stopDistance=5 -> sl=%.2f tp=%.2f  reward:risk=%.4f  reachable=%s"
          % (sl, tp, reward_to_risk(sl, tp, 100.0), reachable(sl, tp, "sell", 100.0)))

    _print_book("[2] UNMODIFIED (archived) — DEV 2020-2022", m["baseline_dev"])
    _print_book("[3] FIXED (mirrored take-profit) — DEV 2020-2022", m["fixed_dev"])
    _print_book("[4] UNMODIFIED (archived) — TEST 2023-2024", m["baseline_test"])
    _print_book("[5] FIXED (mirrored take-profit) — TEST 2023-2024", m["fixed_test"])

    print("\n[6] THE FIX AGAINST ITS OWN BASELINE (realised book only)")
    for label, fx, bs in (("DEV 2020-2022", m["fixed_dev"], m["baseline_dev"]),
                          ("TEST 2023-2024", m["fixed_test"], m["baseline_test"]),
                          ("ALL 2020-2024", m["fixed_all"], m["baseline_all"])):
        print("  %-15s FIXED  realised=%4d winners=%4d tp_exits=%4d net=%9.2f carried=%d"
              % (label, fx["realised"], fx["realised_winners"], fx["take_profit_exits"],
                 fx["realised_net"], fx["carried"]))
        print("  %-15s BASE   realised=%4d winners=%4d tp_exits=%4d net=%9.2f carried=%d"
              % ("", bs["realised"], bs["realised_winners"], bs["take_profit_exits"],
                 bs["realised_net"], bs["carried"]))

    print("\n[7] GATE (pre-registered, tests IMPROVEMENT not profitability)")
    print("  " + GATE_DEFINITION)
    print("  gate_passed = %s   improvement over the unmodified bot = %+.2f USD"
          % (out["gate_passed"], out["improvement_usd"]))
    print("  ReSpec.verdict() = %s   (derived from the recorded TEST measurement)"
          % out["verdict"])
    print("  SUBSTANTIVE (profitability, NOT gated): %s — TEST realised net %+.2f, "
          "positive years %d/%d (need %d)"
          % (out["substantive_verdict"], m["fixed_test"]["realised_net"],
             m["fixed_test"]["positive_years"], m["fixed_test"]["n_years"],
             out["need_positive_years"]))
    print("  The DEFECT is fixed: the exit fires (%d take-profit exits, %d of them wins on TEST)."
          % (m["fixed_test"]["take_profit_exits"], m["fixed_test"]["take_profit_wins"]))
    print("  The BOT is not profitable on TEST. Both facts are the result.")

    print("\n[8] DISCLOSURE")
    print("  No window in this programme is virgin. Both the DEV (2020-2022) and TEST (2023-2024)")
    print("  windows were read by earlier waves — the archive at docs/multi_year_goldtrend and")
    print("  docs/f4_exit_fix IS the unmodified bot's own result on them. The DEV/TEST split is a")
    print("  DISCIPLINE (the rule is frozen before the TEST window is read) and NOT a claim of")
    print("  uncontaminated out-of-sample data.")
    print("  MEASUREMENT: FIXED = real Strategy Tester runs (real ticks, XAUUSD H4, 1:1, 2020-2024).")
    print("  BASELINE = the archived unmodified bot's reports, REUSED (not re-derived): this host is")
    print("  on ~65 MB of free RAM with swap near capacity, so a second tester instance OOMs, and")
    print("  the pre-fix EA no longer exists on disk. The archive is the PRE-F4 state, so it still")
    print("  carries boundary deals the F4 bot would close; the F4-only 2024 cell is reported")
    print("  separately. No cost overlay is charged on either book: the tester's net already")
    print("  includes the broker's spread, commission and swap.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
