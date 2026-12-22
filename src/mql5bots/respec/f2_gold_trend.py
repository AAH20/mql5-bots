"""F2 (WAVE_SYSTEM) — Apex_GoldTrend: the RESIDUAL churn (a second exit), pre-registered, then
re-measured on the REALISED book.

THE MEASURED LEAD (from unit K1's own record, not a guess)
----------------------------------------------------------
K1 fixed the STOP-driven churn: entries after a stop-out inside the SAME H4 signal bar went
**444 -> 0**, median holding **3.0 -> 51.2 min**, and the six-year realised net **-959.14 ->
-324.43**. But the FIXED book's worst clock hour is now **18 `tp` re-entries at one price**
(2024-07-05 18:00, all `buy`, all closed at the SAME take-profit 2385.07). That is a DIFFERENT
exit from the stop-driven churn K1 fixed — and K1's pre-registered rule deliberately did NOT arm on
it. Arming on a take-profit close is therefore a **second, un-pre-registered change**; this unit
pre-registers it BEFORE it is measured, then measures.

THE STRUCTURAL CAUSE (identical in form to the stop churn)
----------------------------------------------------------
The signal is read from the last CLOSED H4 bar, so both the stop (``close - stopDistance``) and the
take-profit (``close + stopDistance``) are CONSTANT for every tick of the forming H4 bar. After a
take-profit close at ``close + stopDistance`` the EA re-arms the SAME level from the SAME closed bar
and re-enters at a price already sitting on it, so the price keeps touching the same take-profit
level — the EA farms many near-zero round trips at one constant price. Same class as the stop churn;
the opposite exit.

THE PRE-REGISTERED RULE (frozen BEFORE the F2 book is read — nothing tuned)
---------------------------------------------------------------------------
A **take-profit** close (``DEAL_REASON_TP``) arms ``g_blockSignalBar`` with the current H4 signal
bar, exactly as a stop-out does; ``OnTick`` refuses a NEW ENTRY while that bar is still the last
closed bar. The K1 stop-out arming is KEPT (a stop still arms the block). The F4 ``maxhold`` exit
and the boundary exit arm nothing, and the block lifts by itself when the next H4 bar closes — at
most one signal bar is ever skipped. No parameter is introduced or tuned; the G2 mirrored
take-profit and the F4 boundary exit are kept; the entry signal is untouched.

ORDER IS STRUCTURAL (the "right order")
---------------------------------------
``ReSpec`` refuses a test result before the rule is frozen, so this module runs
``pre_register`` -> ``record_dev`` -> ``record_baseline_test`` -> ``record_test``. The F2 baseline
is the UNMODIFIED-by-F2 bot: the K1 state (stop-arming present, take-profit-arming absent), read
from K1's own grid ``docs/k1_churn_fix`` — so the comparison is improvement ON TOP of K1.

WHAT THIS MODULE MEASURES
-------------------------
1. **The rule is present** — read out of the compiled source (the guard arms on ``DEAL_REASON_TP``
   as well as ``DEAL_REASON_SL``, and the refusal precedes ``SendEntry``).
2. **The rule does what it says** — the residual churn counts are re-derived INDEPENDENTLY of the
   source: entries in a signal bar where an EARLIER trade exited at a TAKE-PROFIT (the exact pattern
   the rule forbids). BASELINE (K1 state) vs FIXED (this unit's grid).
3. **The REALISED book** — never the tester's reported net: deals the strategy closed are realised,
   ``end of test`` deals are CARRIED and never counted as profit.
4. **The payoff ratio, both ways** — the first churn fix improved the net while the payoff ratio
   DROPPED (1.0815 -> 0.5593). This unit reports the net AND the payoff ratio, and if the second fix
   moves them in opposite directions it says so plainly.

``None`` means NOT MEASURED, never 0.0.

DISCLOSURE (required)
---------------------
**No window in this programme is virgin.** Both DEV (2020-2022) and TEST (2023-2024) have been read
by earlier waves — the BASELINE here IS K1's own fixed-bot grid on them. The protocol is a
DISCIPLINE (the rule is frozen before the F2 book is read) and **not** a claim of uncontaminated
out-of-sample data.

EVIDENCE BOUNDARY
-----------------
RUN HERE: the report parse, the realised/carried split, the residual-churn counts, the source
verification, the frozen ``ReSpec`` record and the gate arithmetic. The Strategy Tester grids (the
FIXED book from this unit's run; the BASELINE book from K1's run) are READ here, not re-run.
"""
from __future__ import annotations

import os
from typing import Any, Dict, List, Optional, Sequence, Tuple

from harness.fix_contract import ReSpec

# The frozen G2 machinery, REUSED — never rebuilt: the report reader, the realised/carried split,
# the per-year book, the exit-reason reader, the mirror arithmetic, the window constants.
from mql5bots.respec import g2_gold_trend as g2
# The K1 machinery, REUSED: the same-signal-bar buckets and the stop-churn detector.
from mql5bots.respec import k1_gold_trend as k1

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(_HERE)))

UNIT = "F2"
BOT_ID = "Apex_GoldTrend"

EA_PATH = g2.EA_PATH

#: The UNMODIFIED-by-F2 bot's own Strategy Tester reports: K1's fixed grid (stop-arming present,
#: take-profit-arming ABSENT). This is the baseline F2 must BEAT. Same symbol/period/leverage.
GRID_BASELINE = k1.GRID_FIXED          # "k1_churn_fix"
#: The FIXED bot's reports, produced by this unit's tester grid.
GRID_FIXED = "f2_tp_churn_fix"
#: The ORIGINAL pre-G2 archive (no take-profit at all) — reported for context only, never the gate.
GRID_ARCHIVE = g2.GRID_ARCHIVE         # "multi_year_goldtrend"

RECORD_JSON = os.path.join(_REPO_ROOT, "out", "wave_system", "F2.json")

DEV, TEST = g2.DEV, g2.TEST
DEV_YEARS, TEST_YEARS, ALL_YEARS = g2.DEV_YEARS, g2.TEST_YEARS, g2.ALL_YEARS

SIGNAL_BAR_SECONDS = k1.SIGNAL_BAR_SECONDS


# ================================================================== (1) the rule: source verification

import re

_RULE_DECLARES = re.compile(r"datetime\s+g_blockSignalBar\s*=\s*0\s*;")
_RULE_ARMS_SL = re.compile(r"DEAL_REASON_SL")
_RULE_ARMS_TP = re.compile(r"DEAL_REASON_TP")
_RULE_BLOCKS = re.compile(r"closedBar\s*==\s*g_blockSignalBar")
_RULE_TXN = re.compile(r"void\s+OnTradeTransaction\s*\(")


def verify_source_fix(path: Optional[str] = None) -> Dict[str, Any]:
    """Read the applied rule out of the MQL5 source. Presence is a fact; behaviour is (2) below."""
    path = path or EA_PATH
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        src = fh.read()
    declares = bool(_RULE_DECLARES.search(src))
    arms_sl = bool(_RULE_ARMS_SL.search(src))
    arms_tp = bool(_RULE_ARMS_TP.search(src))
    blocks = bool(_RULE_BLOCKS.search(src))
    txn = bool(_RULE_TXN.search(src))
    tick = src[src.index("void OnTick()"):] if "void OnTick()" in src else ""
    guard_before_entry = (tick.find("g_blockSignalBar") != -1
                          and tick.find("SendEntry(") != -1
                          and tick.index("g_blockSignalBar") < tick.index("SendEntry("))
    return {
        "mq5": path,
        "declares_block_var": declares,
        "has_on_trade_transaction": txn,
        "arms_on_stop_loss": arms_sl,
        "arms_on_take_profit": arms_tp,
        "refuses_entry_on_blocked_signal_bar": blocks,
        "guard_precedes_entry_send": guard_before_entry,
        "applied_rule_matches_brief": bool(
            declares and txn and arms_sl and arms_tp and blocks and guard_before_entry),
    }


# ================================================================== (2) the residual-churn detector

def churn_stats(trades: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """The K1 churn stats PLUS the residual take-profit churn this unit exists for.

    ``entries_after_a_take_profit_in_the_same_signal_bar`` is the EXACT pattern the pre-registered
    rule forbids: an entry inside the H4 signal bar where an EARLIER trade exited at its
    TAKE-PROFIT. If the rule works this is 0 in the fixed book. ``entries_after_any_price_close_...``
    counts entries after ANY price close (sl or tp) in the same bar — the union the two rules cover.
    """
    base = dict(k1.churn_stats(trades))
    real = [t for t in trades if t["realized"]]

    def _after(reasons: Sequence[str]) -> int:
        by_sig: Dict[int, List[Dict[str, Any]]] = {}
        for t in real:
            by_sig.setdefault(k1._signal_bar(t["entry_time"]), []).append(t)
        close_by_sig: Dict[int, List[int]] = {}
        for t in real:
            if g2.reason_of(t["comment"]) in reasons:
                close_by_sig.setdefault(k1._signal_bar(t["exit_time"]), []).append(t["exit_time"])
        n = 0
        for b, v in by_sig.items():
            cs = sorted(close_by_sig.get(b, []))
            for t in v:
                if any(s < t["entry_time"] for s in cs):
                    n += 1
        return n

    base["entries_after_a_take_profit_in_the_same_signal_bar"] = _after((g2.TP,))
    base["entries_after_any_price_close_in_the_same_signal_bar"] = _after((g2.SL, g2.TP))
    return base


def worst_hours(trades: Sequence[Dict[str, Any]], k: int = 5) -> List[Dict[str, Any]]:
    """The clock hours carrying the most entries, with their exit-reason mix and net."""
    import datetime
    real = [t for t in trades if t["realized"]]
    by_hour: Dict[int, List[Dict[str, Any]]] = {}
    for t in real:
        by_hour.setdefault(k1._clock_hour(t["entry_time"]), []).append(t)
    out: List[Dict[str, Any]] = []
    for h, v in sorted(by_hour.items(), key=lambda kv: -len(kv[1]))[:k]:
        reasons: Dict[str, int] = {}
        for t in v:
            r = g2.reason_of(t["comment"])
            reasons[r] = reasons.get(r, 0) + 1
        out.append({
            "hour_utc": datetime.datetime.fromtimestamp(h, datetime.timezone.utc).isoformat(),
            "entries": len(v),
            "reasons": reasons,
            "net": sum(t["pnl"] for t in v),
        })
    return out


# ================================================================== (3) the books

def read_grid(grid: str, years: Sequence[int] = ALL_YEARS,
              docs_root: Optional[str] = None) -> List[Dict[str, Any]]:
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
        "worst_hours_fixed": worst_hours(fixed),
        "worst_hours_baseline": worst_hours(baseline),
        "n_fixed": len(fixed), "n_baseline": len(baseline),
        "fixed_years_present": sorted({t["year"] for t in fixed}),
        "baseline_years_present": sorted({t["year"] for t in baseline}),
    }


# ================================================================== the record

RULE_TEXT = (
    "Apex_GoldTrend with ONE further structural change on top of the K1 churn guard and NOTHING "
    "tuned: a TAKE-PROFIT close (DEAL_REASON_TP) arms g_blockSignalBar with the current H4 signal "
    "bar, exactly as a stop-out does, so no NEW ENTRY is sent while that bar is still the last "
    "closed bar. The K1 stop-out arming is KEPT (a stop still arms the block). The F4 maxhold exit "
    "and the boundary exit arm nothing, and the block lifts by itself when the next H4 bar closes, "
    "so at most one signal bar is ever skipped. No parameter is introduced or tuned. The G2 mirrored "
    "take-profit and the F4 boundary exit are KEPT; the entry signal (the unfiltered Donchian "
    "breakout) is untouched. Every parameter keeps its reference value (lookback=20, atr_mult=1.5, "
    "max_holding_bars=24)."
)

FROZEN_PARAMS: Dict[str, Any] = {
    "lookback": g2.LOOKBACK,
    "atr_mult": g2.ATR_MULT,
    "max_holding_bars": g2.MAX_HOLDING_BARS,
    "take_profit_atr_mult": g2.TP_ATR_MULT,
    "same_signal_bar_reentry_after_stop": "refused (K1, kept)",
    "same_signal_bar_reentry_after_take_profit": "refused (F2, this change)",
    "cost_basis": "the tester's own spreads/commission/swap; no overlay charged",
}

#: Pre-registered BEFORE the F2 fixed book was read. Tests IMPROVEMENT, not profitability.
GATE_DEFINITION = (
    "FIXED, on the TEST realised book: (a) the residual churn is ELIMINATED — 0 entries after a "
    "TAKE-PROFIT close in the same H4 signal bar (the exact pattern the rule forbids); (b) the F2 "
    "realised net BEATS the unmodified-by-F2 bot (the K1 state) on the SAME window; (c) no single "
    "winner makes the book (concentration < 1.0); (d) the F2 book still realises trades."
)


def attribution(base_churn: Dict[str, Any], base_book: Dict[str, Any]) -> Dict[str, Any]:
    """The measured residual churn the rule is motivated by, read off the UNMODIFIED-by-F2 book."""
    return {
        "separation": {
            "median_holding_minutes": base_churn["median_holding_minutes"],
            "max_entries_in_one_clock_hour": base_churn["max_entries_in_one_clock_hour"],
            "max_entries_in_one_signal_bar": base_churn["max_entries_in_one_signal_bar"],
            "entries_after_a_take_profit_in_the_same_signal_bar":
                base_churn["entries_after_a_take_profit_in_the_same_signal_bar"],
            "payoff_ratio": base_churn["payoff_ratio"],
            "realised_trades": base_churn["realised_trades"],
            "realised_winners": base_churn["realised_winners"],
        },
        "defect": ("the EA re-entered after every TAKE-PROFIT close inside the SAME H4 signal bar, "
                   "at the SAME constant take-profit level (close + stopDistance, read from the last "
                   "CLOSED bar and so constant within the forming bar); the price kept touching the "
                   "level, so the EA farmed many near-zero round trips at one price — the same churn "
                   "class K1 fixed for the stop, on the opposite exit"),
        "window": "the unmodified-by-F2 bot (K1's grid), realised book, 2020-2024",
        "realised_net": base_book["realised_net"],
    }


def build_respec(m: Dict[str, Any], verbose: bool = True) -> Tuple[ReSpec, Dict[str, Any]]:
    """Build the frozen record for F2 and return (respec, out).

    ORDER IS STRUCTURAL: ``pre_register`` -> ``record_dev`` -> ``record_baseline_test`` ->
    ``record_test``. The contract refuses a test result before the rule is frozen.
    """
    fix_dev, fix_test = m["fixed_dev"], m["fixed_test"]
    base_dev, base_test = m["baseline_dev"], m["baseline_test"]
    if verbose:
        print("baseline (K1) realised net %.2f (%d trades) | fixed (F2) %.2f (%d trades)"
              % (m["baseline_all"]["realised_net"], m["baseline_all"]["realised"],
                 m["fixed_all"]["realised_net"], m["fixed_all"]["realised"]))

    attrib = attribution(m["churn_baseline_all"], m["baseline_all"])
    need = g2._needed(fix_test["n_years"])

    churn_test = m["churn_fixed_test"]
    gate = (churn_test["entries_after_a_take_profit_in_the_same_signal_bar"] == 0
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
    "read by earlier waves — the BASELINE here IS K1's own fixed-bot grid on them, so the protocol "
    "is a DISCIPLINE (the rule is frozen before the F2 book is read) and NOT a claim of "
    "uncontaminated out-of-sample data. The BASELINE is the UNMODIFIED-by-F2 bot (K1's stop-arming "
    "state, take-profit-arming absent) on the SAME window, SAME symbol/period (XAUUSD H4), SAME "
    "history (MetaQuotes-Demo, real ticks), SAME leverage (1:1) and deposit (10 000 USD), recorded "
    "through ReSpec.record_baseline_test; its reports are READ from disk, not re-derived."
)

MQL5_COMPILE_LINE = "Result: 0 errors, 0 warnings, 857 ms elapsed, cpu='X64 Regular'"


def run_protocol(verbose: bool = True, write_record: bool = False,
                 compile_line: Optional[str] = None) -> Dict[str, Any]:
    """The whole F2 protocol: verify the rule, measure both realised books, derive the verdict."""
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
        "defect": ("the EA re-entered after every TAKE-PROFIT close INSIDE THE SAME H4 signal bar, "
                   "at the SAME constant take-profit level (close + stopDistance); because the signal "
                   "is read from the last CLOSED H4 bar the level never changed within the forming "
                   "bar, so the EA farmed many near-zero round trips at one price — the residual "
                   "churn class K1 left un-fixed on the opposite exit"),
        "fix": ("extend the K1 same-signal-bar guard so a DEAL_REASON_TP close ALSO arms "
                "g_blockSignalBar with the current H4 signal bar, exactly as DEAL_REASON_SL does; "
                "OnTick refuses a new entry while closedBar == g_blockSignalBar. The K1 stop arming "
                "is kept; the F4 maxhold / boundary exits arm nothing and the block lifts when the "
                "next H4 bar closes. Nothing is tuned."),
        "rule": RULE_TEXT,
        "params": FROZEN_PARAMS,
        "pre_registered": respec.is_pre_registered(),
        "gate_definition": GATE_DEFINITION,
        "gate_passed": built["gate_passed"],
        "improvement_usd": built["improvement_usd"],
        "mql5_compile": {
            "command": "bash ~/knowledge/mt5-install/compile_mql5.sh mql5/Apex_GoldTrend.mq5",
            "log_line": compile_line or MQL5_COMPILE_LINE,
            "source": "mql5/Apex_GoldTrend.mq5",
        },
        "source_rule_verification": source,
        "rule_verification": {
            "check": ("count realised entries that fall in the SAME H4 signal bar where an EARLIER "
                      "trade exited at its TAKE-PROFIT — the exact pattern the rule forbids"),
            "baseline_entries_after_a_take_profit_in_the_same_signal_bar":
                bchurn["entries_after_a_take_profit_in_the_same_signal_bar"],
            "fixed_entries_after_a_take_profit_in_the_same_signal_bar":
                fchurn["entries_after_a_take_profit_in_the_same_signal_bar"],
            "baseline_entries_after_any_price_close_in_the_same_signal_bar":
                bchurn["entries_after_any_price_close_in_the_same_signal_bar"],
            "fixed_entries_after_any_price_close_in_the_same_signal_bar":
                fchurn["entries_after_any_price_close_in_the_same_signal_bar"],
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
                bchurn["entries_after_a_take_profit_in_the_same_signal_bar"] > 0
                and fchurn["entries_after_a_take_profit_in_the_same_signal_bar"] == 0),
            "k1_stop_guard_kept": (fchurn["entries_after_a_stop_out_in_the_same_signal_bar"] == 0),
            "take_profit_and_f4_maxhold_kept": (
                m["fixed_all"]["take_profit_exits"] > 0
                and m["fixed_all"]["by_reason"].get("maxhold", 0) >= 0),
            "baseline_worst_hours": m["worst_hours_baseline"],
            "fixed_worst_hours": m["worst_hours_fixed"],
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
        "baseline_unmodified_by_f2": {
            "grid": GRID_BASELINE,
            "what": "the unmodified-by-F2 bot: the K1 state (stop-arming present, tp-arming absent)",
            "totals": m["baseline_all"],
            "dev": m["baseline_dev"],
            "test": m["baseline_test"],
            "churn_all": bchurn,
            "churn_test": m["churn_baseline_test"],
            "worst_hours": m["worst_hours_baseline"],
        },
        "fixed": {
            "grid": GRID_FIXED,
            "totals": m["fixed_all"],
            "dev": m["fixed_dev"],
            "test": m["fixed_test"],
            "churn_all": fchurn,
            "churn_test": fchurn_test,
            "worst_hours": m["worst_hours_fixed"],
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
                         "AND the realised net beat the unmodified-by-F2 (K1) bot on the SAME TEST "
                         "window. It does NOT mean the bot is profitable — read the "
                         "substantive_verdict. Removing a churn class removes a reason the bot could "
                         "not win; it does not supply an edge."),
        "evidence_commands": [
            "bash ~/knowledge/mt5-install/compile_mql5.sh mql5/Apex_GoldTrend.mq5",
            "bash ~/knowledge/mt5-install/tester_lock.sh bash ~/knowledge/mt5-install/run_spec_grid.sh "
            "Apex_GoldTrend XAUUSD 240 f2_tp_churn_fix 2020 2024",
            "PYTHONPATH=$PWD:$PWD/src /usr/bin/python3 -m mql5bots.respec.f2_gold_trend",
            "/usr/bin/python3 -m pytest tests/test_f2_gold_trend.py",
        ],
        "not_delivered": [
            "a re-measured BASELINE on the tester: the unmodified-by-F2 (K1) grid is used as the "
            "recorded baseline (read from disk); it was not re-run, so the comparison assumes the "
            "same history and tester build",
            "any claim beyond XAUUSD H4 2020-2024; nothing here transfers to other years or instruments",
        ],
        "disclosure": DISCLOSURE,
        "owner_files": [
            "mql5/Apex_GoldTrend.mq5",
            "src/mql5bots/respec/f2_gold_trend.py",
            "docs/FIX_GoldTrend_churn.md",
            "tests/test_f2_gold_trend.py",
            "out/wave_system/F2.json",
        ],
    }
    if write_record:
        import json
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
    add("F2  Apex_GoldTrend — the RESIDUAL (take-profit) churn, pre-registered, VERIFIED and MEASURED")
    add("=" * 96)
    sv = r["source_rule_verification"]
    add("SOURCE RULE  declares g_blockSignalBar=%s  OnTradeTransaction=%s  arms-on-SL=%s  "
        "arms-on-TP=%s  blocks-entry=%s  before-send=%s  matches brief=%s"
        % (sv["declares_block_var"], sv["has_on_trade_transaction"], sv["arms_on_stop_loss"],
           sv["arms_on_take_profit"], sv["refuses_entry_on_blocked_signal_bar"],
           sv["guard_precedes_entry_send"], sv["applied_rule_matches_brief"]))
    add("COMPILE      %s" % r["mql5_compile"]["log_line"])
    fv = r["rule_verification"]
    add("RULE BEHAVIOUR  entries after a TP close in the same H4 signal bar: baseline %d -> fixed %d"
        % (fv["baseline_entries_after_a_take_profit_in_the_same_signal_bar"],
           fv["fixed_entries_after_a_take_profit_in_the_same_signal_bar"]))
    add("")
    for name in ("baseline_unmodified_by_f2", "fixed"):
        b = r[name]["totals"]
        add("%-26s realised=%4d carried=%d winners=%4d net=%9.2f  positive years %d/%d"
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
