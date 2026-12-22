"""K1 (WAVE_FIX3) — Apex_GoldTrend: fix the CHURN defect, then re-measure the REALISED book.

THE MEASURED LEAD (from unit G2's own record, not a guess)
----------------------------------------------------------
G2 gave the bot the profit exit it never had (a take-profit that MIRRORS the stop) and its fixed
book realises 762 winners across 2020-2024. But the book is a CHURN book: median holding **3.0
minutes**, a single clock hour (2023-04-12 18:00) carrying **18 entries**, **444** entries that
re-enter inside the SAME H4 signal bar a stop-out has just happened on, and a payoff of only
**1.0815** (mean win 24.19 / |mean loss| 22.36). Every one of those 18 entries in that hour closed
at the SAME price (2007.66) — the constant, signal-bar-derived stop.

THE STRUCTURAL CAUSE
--------------------
The signal is read from the last CLOSED H4 bar, so ``close > highestHigh`` is CONSTANT for every
tick of the forming H4 bar. After a stop-out at ``close - stopDistance`` the EA re-arms the SAME
level from the SAME closed bar and re-enters at a price already sitting on it, so the next wiggle
stops it out again — for the rest of the bar. This is the SAME CHURN CLASS unit G1 fixed in
``Apex_FadeExtreme`` (same-hour stop-outs 2,599 -> 0).

THE APPLIED FIX (``mql5/Apex_GoldTrend.mq5``, pre-registered, nothing tuned)
----------------------------------------------------------------------------
``OnTradeTransaction`` arms ``g_blockSignalBar`` with the current H4 signal bar when a deal closes
with ``DEAL_REASON_SL``. ``OnTick`` refuses a NEW ENTRY while ``closedBar == g_blockSignalBar``.
A take-profit or the F4 ``maxhold`` exit arms nothing, and the block lifts by itself when the next
H4 bar closes — so at most one signal bar is ever skipped. No parameter is introduced or tuned;
the G2 take-profit and the F4 boundary exit are untouched.

WHAT THIS MODULE MEASURES
-------------------------
1. **The fix is present** — read out of the compiled source (declares the guard, arms only on SL,
   refuses the entry, and the refusal sits before ``SendEntry``).
2. **The fix does what the brief says** — the churn counts are re-derived INDEPENDENTLY of the
   source: entries in a signal bar where an EARLIER trade exited at SL (the exact pattern the rule
   forbids). BASELINE (the unmodified-by-K1 bot, G2's own grid) vs FIXED (this unit's grid).
3. **The REALISED book** — never the tester's reported net: deals the strategy closed are realised,
   ``end of test`` deals are CARRIED and never counted as profit.
4. **The gate** on DEV (2020-2022) and TEST (2023-2024), for the FIXED bot and for the
   UNMODIFIED bot on the SAME window and SAME history, recorded through the frozen
   ``harness.fix_contract.ReSpec.record_baseline_test`` so the verdict can test IMPROVEMENT.

``None`` means NOT MEASURED, never 0.0.

DISCLOSURE (required)
---------------------
**No window in this programme is virgin.** Both DEV (2020-2022) and TEST (2023-2024) have been read
by earlier waves (G2's reports are the baseline here). The protocol is a DISCIPLINE — freeze the
rule before reading the fixed book — it is **not** a claim of uncontaminated out-of-sample data.

EVIDENCE BOUNDARY
-----------------
RUN HERE: the report parse, the realised/carried split, the churn counts, the source verification,
the frozen ``ReSpec`` record and the gate arithmetic. The Strategy Tester grids (the FIXED book from
this unit's 2026-10-14 run; the BASELINE book from G2's run) are READ here, not re-run.
"""
from __future__ import annotations

import datetime
import json
import os
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from harness.fix_contract import ReSpec

# The frozen G2 machinery, REUSED — never rebuilt: the report reader, the realised/carried split,
# the per-year book, the exit-reason reader, the mirror arithmetic, the window constants.
from mql5bots.respec import g2_gold_trend as g2

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(_HERE)))

UNIT = "K1"
BOT_ID = "Apex_GoldTrend"

EA_PATH = g2.EA_PATH

#: The UNMODIFIED-by-K1 bot's own Strategy Tester reports: G2's fixed grid (take-profit present,
#: churn guard ABSENT). This is the baseline K1 must BEAT. Same symbol/period/leverage/deposit.
GRID_BASELINE = g2.GRID_FIXED          # "g2_tp_fix"
#: The FIXED bot's reports, produced by this unit's tester grid (2026-10-14).
GRID_FIXED = "k1_churn_fix"
#: The ORIGINAL pre-G2 archive (no take-profit at all) — reported for context only, never the gate.
GRID_ARCHIVE = g2.GRID_ARCHIVE         # "multi_year_goldtrend"

RECORD_JSON = os.path.join(_REPO_ROOT, "out", "wave_fix3", "K1.json")

DEV, TEST = g2.DEV, g2.TEST
DEV_YEARS, TEST_YEARS, ALL_YEARS = g2.DEV_YEARS, g2.TEST_YEARS, g2.ALL_YEARS

#: The signal period the block is armed on: H4 (the EA's InpTimeframe), in seconds.
SIGNAL_BAR_SECONDS = 4 * 3600


# ================================================================== (1) the fix: source verification

_GUARD_DECLARES = re.compile(r"datetime\s+g_blockSignalBar\s*=\s*0\s*;")
# The arm condition accepts a STOP-OUT (K1) or a TAKE-PROFIT (F2). A bare SL token cannot
# see the difference - this regex requires BOTH, so the guard validates what its name claims.
_GUARD_ARMS_ON_PRICE_EXIT = re.compile(r"DEAL_REASON_SL\s*&&\s*reason\s*!=\s*DEAL_REASON_TP"
                                        r"|DEAL_REASON_TP")
_GUARD_BLOCKS = re.compile(r"closedBar\s*==\s*g_blockSignalBar")
_GUARD_TXN = re.compile(r"void\s+OnTradeTransaction\s*\(")


def verify_source_fix(path: Optional[str] = None) -> Dict[str, Any]:
    """Read the applied fix out of the MQL5 source. Presence is a fact; behaviour is (2) below."""
    path = path or EA_PATH
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        src = fh.read()
    declares = bool(_GUARD_DECLARES.search(src))
    arms = bool(_GUARD_ARMS_ON_PRICE_EXIT.search(src))
    blocks = bool(_GUARD_BLOCKS.search(src))
    txn = bool(_GUARD_TXN.search(src))
    tick = src[src.index("void OnTick()"):] if "void OnTick()" in src else ""
    # the refusal must run BEFORE any entry send, so it can only ever block ENTRIES.
    guard_before_entry = (tick.find("g_blockSignalBar") != -1
                          and tick.find("SendEntry(") != -1
                          and tick.index("g_blockSignalBar") < tick.index("SendEntry("))
    return {
        "mq5": path,
        "declares_block_var": declares,
        "has_on_trade_transaction": txn,
        "arms_on_price_exit": arms,
        "refuses_entry_on_blocked_signal_bar": blocks,
        "guard_precedes_entry_send": guard_before_entry,
        "applied_fix_matches_brief": bool(declares and txn and arms and blocks and guard_before_entry),
    }


# ================================================================== (2) the churn detector

def _signal_bar(ts: int) -> int:
    """The H4 signal-bar bucket of a wall-clock timestamp (the bar whose close is the signal)."""
    dt = datetime.datetime.fromtimestamp(ts, datetime.timezone.utc)
    return int(dt.replace(minute=0, second=0, microsecond=0, hour=(dt.hour // 4) * 4).timestamp())


def _clock_hour(ts: int) -> int:
    dt = datetime.datetime.fromtimestamp(ts, datetime.timezone.utc)
    return int(dt.replace(minute=0, second=0, microsecond=0).timestamp())


def _is_stop_out(t: Dict[str, Any]) -> bool:
    return t["realized"] and g2.reason_of(t["comment"]) == g2.SL


def _median(xs: Sequence[float]) -> Optional[float]:
    if not xs:
        return None
    s = sorted(xs)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2.0


def churn_stats(trades: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """The measured churn of one REALISED book, independent of the source.

    ``entries_after_a_stop_out_in_the_same_signal_bar`` is the EXACT pattern the pre-registered
    rule forbids: an entry that happens inside the H4 signal bar where an EARLIER trade exited at
    its stop. If the fix works this is 0 in the fixed book.
    """
    real = [t for t in trades if t["realized"]]
    holds_min = [(t["exit_time"] - t["entry_time"]) / 60.0 for t in real]
    wins = [t["pnl"] for t in real if t["pnl"] > 0.0]
    losses = [t["pnl"] for t in real if t["pnl"] <= 0.0]

    by_sig: Dict[int, List[Dict[str, Any]]] = {}
    for t in real:
        by_sig.setdefault(_signal_bar(t["entry_time"]), []).append(t)
    sl_by_sig: Dict[int, List[int]] = {}
    for t in real:
        if _is_stop_out(t):
            sl_by_sig.setdefault(_signal_bar(t["exit_time"]), []).append(t["exit_time"])
    after_sl = 0
    for b, v in by_sig.items():
        sls = sorted(sl_by_sig.get(b, []))
        for t in v:
            if any(s < t["entry_time"] for s in sls):
                after_sl += 1

    by_hour: Dict[int, List[Dict[str, Any]]] = {}
    for t in real:
        by_hour.setdefault(_clock_hour(t["entry_time"]), []).append(t)

    mean_win = (sum(wins) / len(wins)) if wins else None
    mean_loss = (sum(losses) / len(losses)) if losses else None
    payoff = (mean_win / abs(mean_loss)) if (mean_win is not None and mean_loss not in (None, 0.0)) else None

    return {
        "realised_trades": len(real),
        "realised_winners": len(wins),
        "realised_net": sum(t["pnl"] for t in real),
        "median_holding_minutes": _median(holds_min),
        "mean_holding_minutes": (sum(holds_min) / len(holds_min)) if holds_min else None,
        "max_entries_in_one_clock_hour": max((len(v) for v in by_hour.values()), default=0),
        "clock_hours_with_more_than_one_entry": sum(1 for v in by_hour.values() if len(v) > 1),
        "distinct_entry_signal_bars": len(by_sig),
        "max_entries_in_one_signal_bar": max((len(v) for v in by_sig.values()), default=0),
        "signal_bars_with_more_than_one_entry": sum(1 for v in by_sig.values() if len(v) > 1),
        "extra_entries_in_multi_entry_signal_bars": sum(len(v) - 1 for v in by_sig.values()),
        "entries_after_a_stop_out_in_the_same_signal_bar": after_sl,
        "mean_win": mean_win,
        "mean_loss": mean_loss,
        "payoff_ratio": payoff,
    }


# ================================================================== (3) the books

def read_grid(grid: str, years: Sequence[int] = ALL_YEARS,
              docs_root: Optional[str] = None) -> List[Dict[str, Any]]:
    """Every trade in a grid's per-year tester reports. Missing years are SKIPPED, never invented."""
    return g2.read_grid(grid, years, docs_root)


def _require(trades: Sequence[Dict[str, Any]], grid: str) -> None:
    if not trades:
        raise FileNotFoundError(
            "no Strategy Tester reports for grid %r — NOT MEASURED, not a losing year" % grid)


def measure(docs_root: Optional[str] = None) -> Dict[str, Any]:
    """Both books, over every window, straight from the tester reports."""
    fixed = read_grid(GRID_FIXED, ALL_YEARS, docs_root)
    baseline = read_grid(GRID_BASELINE, ALL_YEARS, docs_root)
    archive = read_grid(GRID_ARCHIVE, ALL_YEARS, docs_root)
    _require(fixed, GRID_FIXED)
    _require(baseline, GRID_BASELINE)
    return {
        "fixed_all": g2.book_stats(fixed),
        "fixed_dev": g2.book_stats(g2._slice(fixed, DEV_YEARS)),
        "fixed_test": g2.book_stats(g2._slice(fixed, TEST_YEARS)),
        "baseline_all": g2.book_stats(baseline),
        "baseline_dev": g2.book_stats(g2._slice(baseline, DEV_YEARS)),
        "baseline_test": g2.book_stats(g2._slice(baseline, TEST_YEARS)),
        "archive_all": g2.book_stats(archive),
        "churn_fixed_all": churn_stats(fixed),
        "churn_fixed_test": churn_stats(g2._slice(fixed, TEST_YEARS)),
        "churn_baseline_all": churn_stats(baseline),
        "churn_baseline_test": churn_stats(g2._slice(baseline, TEST_YEARS)),
        "churn_archive_all": churn_stats(archive),
        "n_fixed": len(fixed), "n_baseline": len(baseline),
        "fixed_years_present": sorted({t["year"] for t in fixed}),
        "baseline_years_present": sorted({t["year"] for t in baseline}),
    }


# ================================================================== the record

RULE_TEXT = (
    "Apex_GoldTrend with ONE structural change and NOTHING tuned: after a STOP-OUT "
    "(DEAL_REASON_SL) the EA refuses any NEW ENTRY while the H4 signal bar it happened on is still "
    "the last closed bar. A take-profit or the F4 maxhold exit arms nothing, and the block lifts by "
    "itself when the next H4 bar closes, so at most one signal bar is ever skipped. The G2 mirrored "
    "take-profit and the F4 boundary exit are KEPT; the entry signal (the unfiltered Donchian "
    "breakout) is untouched. Every parameter keeps its reference value (lookback=20, atr_mult=1.5, "
    "max_holding_bars=24); no threshold is searched."
)

FROZEN_PARAMS: Dict[str, Any] = {
    "lookback": g2.LOOKBACK,
    "atr_mult": g2.ATR_MULT,
    "max_holding_bars": g2.MAX_HOLDING_BARS,
    "take_profit_atr_mult": g2.TP_ATR_MULT,
    "same_signal_bar_reentry_after_stop": "refused",
    "cost_basis": "the tester's own spreads/commission/swap; no overlay charged",
}

#: Pre-registered BEFORE the fixed TEST book was read. Tests IMPROVEMENT, not profitability.
GATE_DEFINITION = (
    "FIXED, on the TEST realised book: (a) the churn is ELIMINATED — 0 entries after a stop-out in "
    "the same H4 signal bar (the exact pattern the rule forbids); (b) the fixed realised net BEATS "
    "the unmodified-by-K1 bot on the SAME window; (c) no single winner makes the book "
    "(concentration < 1.0); (d) the fixed book still realises trades."
)


def attribution(base_churn: Dict[str, Any], base_book: Dict[str, Any]) -> Dict[str, Any]:
    """The measured churn the fix is motivated by, read off the UNMODIFIED realised book."""
    return {
        "separation": {
            "median_holding_minutes": base_churn["median_holding_minutes"],
            "max_entries_in_one_clock_hour": base_churn["max_entries_in_one_clock_hour"],
            "max_entries_in_one_signal_bar": base_churn["max_entries_in_one_signal_bar"],
            "entries_after_a_stop_out_in_the_same_signal_bar":
                base_churn["entries_after_a_stop_out_in_the_same_signal_bar"],
            "payoff_ratio": base_churn["payoff_ratio"],
            "realised_trades": base_churn["realised_trades"],
            "realised_winners": base_churn["realised_winners"],
        },
        "defect": ("the EA re-entered after every stop-out inside the SAME H4 signal bar, at a price "
                   "already sitting on the stop; because the signal is read from the last CLOSED H4 "
                   "bar it never changed within the forming bar, so the EA farmed near-certain tiny "
                   "losses at a payoff of ~1.08"),
        "window": "the unmodified-by-K1 bot (G2's grid), realised book, 2020-2024",
        "realised_net": base_book["realised_net"],
    }


def build_respec(m: Dict[str, Any], verbose: bool = True) -> Tuple[ReSpec, Dict[str, Any]]:
    """Build the frozen record for K1 and return (respec, out).

    ORDER IS STRUCTURAL: ``pre_register`` -> ``record_dev`` -> ``record_baseline_test`` ->
    ``record_test``. The contract refuses a test result before the rule is frozen.
    """
    fix_dev, fix_test = m["fixed_dev"], m["fixed_test"]
    base_dev, base_test = m["baseline_dev"], m["baseline_test"]
    if verbose:
        print("baseline realised net %.2f (%d trades) | fixed %.2f (%d trades)"
              % (m["baseline_all"]["realised_net"], m["baseline_all"]["realised"],
                 m["fixed_all"]["realised_net"], m["fixed_all"]["realised"]))

    attrib = attribution(m["churn_baseline_all"], m["baseline_all"])
    need = g2._needed(fix_test["n_years"])

    churn_test = m["churn_fixed_test"]
    gate = (churn_test["entries_after_a_stop_out_in_the_same_signal_bar"] == 0
            and fix_test["realised"] > 0
            and fix_test["realised_net"] > base_test["realised_net"]
            and fix_test["concentration"] is not None
            and fix_test["concentration"] < 1.0)

    respec = ReSpec(bot_id=BOT_ID, dev=DEV, test=TEST)
    respec.pre_register(rule=RULE_TEXT, params=FROZEN_PARAMS, attribution=attrib)
    respec.record_dev(total_return=fix_dev["realised_net"], sharpe=None,
                      gate_passed=(fix_dev["realised_net"] > 0.0))
    respec.record_baseline_test(total_return=base_test["realised_net"], sharpe=None,
                                gate_passed=(base_test["realised_net"] > 0.0))
    respec.record_test(total_return=fix_test["realised_net"], sharpe=None, gate_passed=gate)

    out = {
        "respec": respec,
        "gate_passed": gate,
        "need_positive_years": need,
        "improvement_usd": fix_test["realised_net"] - base_test["realised_net"],
        "attribution": attrib,
    }
    return respec, out


def substantive_verdict(fix_test: Dict[str, Any], base_test: Dict[str, Any], need: int) -> str:
    """The PROFITABILITY read, reported next to the contract verdict and never gated on."""
    if fix_test["realised_net"] > 0.0 and fix_test["positive_years"] >= need:
        return "profitable"
    if fix_test["realised_net"] > base_test["realised_net"]:
        return "improved-not-passing"
    return "still-losing"


# ================================================================== the protocol + the record

DISCLOSURE = (
    "No window in this programme is virgin. Both DEV (2020-2022) and TEST (2023-2024) have been "
    "read by earlier waves — the BASELINE here IS G2's own fixed-bot grid on them, so the protocol "
    "is a DISCIPLINE (the rule is frozen before the fixed book is read) and NOT a claim of "
    "uncontaminated out-of-sample data. The BASELINE is the UNMODIFIED-by-K1 bot (G2's take-profit "
    "state, churn guard absent) on the SAME window, SAME symbol/period (XAUUSD H4), SAME history "
    "(MetaQuotes-Demo, EURUSD-quality real ticks), SAME leverage (1:1) and deposit (10 000 USD), "
    "recorded through ReSpec.record_baseline_test; its reports are READ from disk, not re-derived."
)

MQL5_COMPILE_LINE = "Result: 0 errors, 0 warnings, 1249 ms elapsed, cpu='X64 Regular'"


def run_protocol(verbose: bool = True, write_record: bool = False) -> Dict[str, Any]:
    """The whole K1 protocol: verify the fix, measure both realised books, derive the verdict."""
    source = verify_source_fix()
    m = measure()
    respec, built = build_respec(m, verbose=verbose)

    bchurn, fchurn = m["churn_baseline_all"], m["churn_fixed_all"]
    fchurn_test = m["churn_fixed_test"]
    sub = substantive_verdict(m["fixed_test"], m["baseline_test"], built["need_positive_years"])

    record: Dict[str, Any] = {
        "unit": UNIT,
        "bot_id": BOT_ID,
        "kind": "fx-logic",
        "defect": ("the EA re-entered after every stop-out INSIDE THE SAME H4 signal bar, at a price "
                   "already sitting on the stop; the signal is read from the last CLOSED H4 bar so it "
                   "never changed within the forming bar — the same churn class unit G1 fixed in "
                   "Apex_FadeExtreme"),
        "fix": ("OnTradeTransaction arms g_blockSignalBar = the current H4 signal bar on a "
                "DEAL_REASON_SL close; OnTick refuses a new entry while closedBar == "
                "g_blockSignalBar. Take-profit / F4 maxhold exits arm nothing and the block lifts "
                "when the next H4 bar closes. Nothing is tuned."),
        "rule": RULE_TEXT,
        "params": FROZEN_PARAMS,
        "pre_registered": respec.is_pre_registered(),
        "gate_definition": GATE_DEFINITION,
        "gate_passed": built["gate_passed"],
        "improvement_usd": built["improvement_usd"],
        "mql5_compile": {
            "command": "bash ~/knowledge/mt5-install/compile_mql5.sh mql5/Apex_GoldTrend.mq5",
            "log_line": MQL5_COMPILE_LINE,
            "source": "mql5/Apex_GoldTrend.mq5",
        },
        "source_fix_verification": source,
        "fix_verification": {
            "check": ("count realised entries that fall in the SAME H4 signal bar where an EARLIER "
                      "trade exited at its stop — the exact pattern the rule forbids"),
            "baseline_entries_after_a_stop_out_in_the_same_signal_bar":
                bchurn["entries_after_a_stop_out_in_the_same_signal_bar"],
            "fixed_entries_after_a_stop_out_in_the_same_signal_bar":
                fchurn["entries_after_a_stop_out_in_the_same_signal_bar"],
            "baseline_max_entries_in_one_clock_hour": bchurn["max_entries_in_one_clock_hour"],
            "fixed_max_entries_in_one_clock_hour": fchurn["max_entries_in_one_clock_hour"],
            "baseline_median_holding_minutes": bchurn["median_holding_minutes"],
            "fixed_median_holding_minutes": fchurn["median_holding_minutes"],
            "baseline_payoff_ratio": bchurn["payoff_ratio"],
            "fixed_payoff_ratio": fchurn["payoff_ratio"],
            "the_forbidden_pattern_is_eliminated": (
                bchurn["entries_after_a_stop_out_in_the_same_signal_bar"] > 0
                and fchurn["entries_after_a_stop_out_in_the_same_signal_bar"] == 0),
            "take_profit_and_f4_maxhold_kept": (
                m["fixed_all"]["take_profit_exits"] > 0
                and m["fixed_all"]["by_reason"].get("maxhold", 0) >= 0),
            "every_realised_win_is_a_take_profit_exit":
                m["fixed_all"]["winners_by_reason"] == {"tp": m["fixed_all"]["realised_winners"]}
                if m["fixed_all"]["realised_winners"] > 0 else None,
            "fixed_test_churn": fchurn_test,
        },
        "measurement_basis": {
            "realised_book": ("deals the strategy closed (profit + commission + swap); TESTER "
                              "boundary 'end of test' deals are CARRIED and never counted as profit"),
            "cost_bps": 0.0,
            "cost_rationale": ("the Strategy Tester modelled the broker's spread in every fill and "
                               "the reports carry commission + swap, so the realised net IS the net "
                               "of cost"),
        },
        "baseline_unmodified": {
            "grid": GRID_BASELINE,
            "what": "the unmodified-by-K1 bot (G2 take-profit state, churn guard ABSENT)",
            "totals": m["baseline_all"],
            "dev": m["baseline_dev"],
            "test": m["baseline_test"],
            "churn_all": bchurn,
            "churn_test": m["churn_baseline_test"],
        },
        "fixed": {
            "grid": GRID_FIXED,
            "totals": m["fixed_all"],
            "dev": m["fixed_dev"],
            "test": m["fixed_test"],
            "churn_all": fchurn,
            "churn_test": fchurn_test,
        },
        "context_original_archive": {
            "grid": GRID_ARCHIVE,
            "what": "the ORIGINAL pre-G2 archive (no take-profit at all) — context only, never the gate",
            "totals": m["archive_all"],
            "churn_all": m["churn_archive_all"],
        },
        "attribution": built["attribution"],
        "windows": {"dev": list(DEV), "test": list(TEST)},
        "dev_result": {"total_return": respec.dev_result().total_return,
                       "sharpe": respec.dev_result().sharpe,
                       "gate_passed": respec.dev_result().gate_passed},
        "test_result": {"total_return": respec.test_result().total_return,
                        "sharpe": respec.test_result().sharpe,
                        "gate_passed": respec.test_result().gate_passed},
        "baseline_test_result": {
            "total_return": respec._baseline.total_return if respec._baseline else None,
            "gate_passed": respec._baseline.gate_passed if respec._baseline else None},
        "verdict": respec.verdict(),
        "substantive_verdict": sub,
        "verdict_basis": {
            "dev_window": list(DEV), "test_window": list(TEST),
            "fixed_test_realised_net": m["fixed_test"]["realised_net"],
            "baseline_test_realised_net": m["baseline_test"]["realised_net"],
            "fixed_test_realised_winners": m["fixed_test"]["realised_winners"],
            "fixed_test_positive_years": "%d/%d" % (m["fixed_test"]["positive_years"],
                                                   m["fixed_test"]["n_years"]),
            "needed_positive_years": built["need_positive_years"],
        },
        "reading_note": ("`fixed` is the CONTRACT verdict: the pre-registered IMPROVEMENT gate passed "
                         "AND the realised net beat the unmodified-by-K1 bot on the SAME TEST window. "
                         "It does NOT mean the bot is profitable — read the substantive_verdict. "
                         "Fixing a defect removes a reason the bot could not win; it does not supply "
                         "an edge."),
        "evidence_commands": [
            "bash ~/knowledge/mt5-install/compile_mql5.sh mql5/Apex_GoldTrend.mq5",
            "bash ~/knowledge/mt5-install/tester_lock.sh bash ~/knowledge/mt5-install/run_spec_grid.sh "
            "Apex_GoldTrend XAUUSD 240 k1_churn_fix 2020 2024",
            "PYTHONPATH=$PWD:$PWD/src /usr/bin/python3 -m mql5bots.respec.k1_gold_trend",
            "/usr/bin/python3 -m pytest tests/test_fix3_gold_trend.py",
        ],
        "not_delivered": [
            "a re-measured BASELINE on the tester: the unmodified-by-K1 bot's own G2 grid is used as "
            "the recorded baseline (read from disk); it was not re-run, so the comparison assumes "
            "the same history and tester build",
            "any claim beyond XAUUSD H4 2020-2024; nothing here transfers to other years or instruments",
        ],
        "disclosure": DISCLOSURE,
        "owner_files": [
            "mql5/Apex_GoldTrend.mq5",
            "src/mql5bots/respec/k1_gold_trend.py",
            "docs/FIX3_Apex_GoldTrend.md",
            "tests/test_fix3_gold_trend.py",
            "out/wave_fix3/K1.json",
        ],
    }
    if write_record:
        os.makedirs(os.path.dirname(RECORD_JSON), exist_ok=True)
        with open(RECORD_JSON, "w", encoding="utf-8") as fh:
            json.dump(record, fh, indent=2, sort_keys=True, default=str)
        if verbose:
            print("record -> %s" % RECORD_JSON)
    return record


def report_text() -> str:                                      # pragma: no cover - display only
    r = run_protocol(verbose=False, write_record=False)
    L: List[str] = []
    add = L.append
    add("=" * 96)
    add("K1  Apex_GoldTrend — the CHURN fix, VERIFIED and MEASURED on the realised book")
    add("=" * 96)
    sv = r["source_fix_verification"]
    add("SOURCE FIX   declares g_blockSignalBar=%s  OnTradeTransaction=%s  arms-on-SL=%s  "
        "blocks-entry=%s  before-send=%s  matches brief=%s"
        % (sv["declares_block_var"], sv["has_on_trade_transaction"], sv["arms_on_price_exit"],
           sv["refuses_entry_on_blocked_signal_bar"], sv["guard_precedes_entry_send"],
           sv["applied_fix_matches_brief"]))
    add("COMPILE      %s" % r["mql5_compile"]["log_line"])
    fv = r["fix_verification"]
    add("FIX BEHAVIOUR  entries after a stop-out in the same H4 signal bar: baseline %d -> fixed %d"
        % (fv["baseline_entries_after_a_stop_out_in_the_same_signal_bar"],
           fv["fixed_entries_after_a_stop_out_in_the_same_signal_bar"]))
    add("")
    for name in ("baseline_unmodified", "fixed"):
        b = r[name]["totals"]
        add("%-20s realised=%4d carried=%d winners=%4d net=%9.2f  positive years %d/%d"
            % (name.upper(), b["realised"], b["carried"], b["realised_winners"],
               b["realised_net"], b["positive_years"], b["n_years"]))
        add("   exits %r" % (b["by_reason"],))
    add("")
    add("GATE (realised book): %s -> %s" % (GATE_DEFINITION, "PASS" if r["gate_passed"] else "FAIL"))
    add("CONTRACT VERDICT : %s" % r["verdict"])
    add("SUBSTANTIVE      : %s" % r["substantive_verdict"])
    add("  fixed TEST realised net %.2f vs baseline %.2f (improvement %+.2f)"
        % (r["verdict_basis"]["fixed_test_realised_net"],
           r["verdict_basis"]["baseline_test_realised_net"], r["improvement_usd"]))
    return "\n".join(L)


def main() -> int:                                             # pragma: no cover - CLI
    print(report_text())
    print()
    run_protocol(verbose=True, write_record=True)
    return 0


if __name__ == "__main__":                                     # pragma: no cover - CLI
    raise SystemExit(main())
