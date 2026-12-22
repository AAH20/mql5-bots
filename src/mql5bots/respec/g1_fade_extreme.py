"""G1 — Apex_FadeExtreme: VERIFY the same-hour churn fix, then MEASURE the REALISED book.

WHY THIS MODULE EXISTS
----------------------
WAVE_FIX2's FX half fixes structural DEFECTS, not edges. This unit owns one defect:

    the EA re-entered after every stop-out INSIDE THE SAME SIGNAL HOUR, at a price already
    sitting on the stop.

``Apex_FadeExtreme`` reads its signal from the last CLOSED H1 bar, so the armed condition is
CONSTANT for every tick of the forming hour. WAVE_FIX measured that this churn was the ONLY thing
that separated the bot's winners from its losers — ``stop_dist_atr`` AUC **0.8229**,
``offset_atr`` AUC **0.8037** on DEV — and that the separation COLLAPSES to **0.6042 / 0.5499** on
the FIRST entry of each hour. The separation was an artefact of the re-entry, not a fade edge.

THE APPLIED FIX (``mql5/Apex_FadeExtreme.mq5``, pre-registered, nothing tuned)
-----------------------------------------------------------------------------
``OnTradeTransaction`` arms ``g_blockSignalBar`` with the current signal bar when a deal closes
with ``DEAL_REASON_SL``. ``OnTick`` refuses a new entry while the signal bar is still that bar.
A take-profit or any non-stop exit arms nothing, and the block lifts by itself when the next H1
bar closes — so at most one signal hour is ever skipped.

WHAT THIS MODULE MEASURES
-------------------------
1. **The fix is present and does what the brief says** — verified two ways: the guard is read out
   of the compiled source, and the realised books are counted for entries in an hour in which an
   EARLIER trade exited at SL (the exact pattern the rule forbids). BASELINE **2 599** such
   entries; FIXED **0**.
2. **The REALISED book** — never the tester's reported net, which is boundary carry. Deals the
   strategy closed are realised; ``end of test`` deals are carried and never counted as profit.
3. **The gate** on DEV (2019-2022) and TEST (2023-2024), for the FIXED bot and for the UNMODIFIED
   bot on the SAME window and the SAME history, recorded through the frozen
   ``harness.fix_contract.ReSpec.record_baseline_test`` so the verdict can test IMPROVEMENT.

``None`` means NOT MEASURED, never 0.0.

DISCLOSURE (required)
---------------------
**No window in this programme is virgin.** Both DEV and TEST have been read by earlier waves (this
bot's reports feed WAVE_FIX unit F1), and TEST is only TWO years. The protocol is a DISCIPLINE —
freeze the rule before reading the test window — it is **not** a claim of uncontaminated
out-of-sample data.

EVIDENCE BOUNDARY
-----------------
RUN HERE: the ``.hcc`` decoder, the report parse + entry join, the realised/carried split, the
same-hour-after-SL verification, the frozen separation, the frozen ``ReSpec`` record and the gate
arithmetic. The Strategy Tester grid was run by this unit's 2026-10-14 execution (see
``docs/FIX2_Apex_FadeExtreme.md``); its two report sets are READ here, not re-run.
"""
from __future__ import annotations

import glob
import json
import math
import os
import re
from collections import Counter
from typing import Any, Dict, List, Optional, Sequence, Tuple

from harness.fix_contract import ReSpec

# The frozen F1 machinery, reused — never rebuilt: the report->entry join, the window economics,
# the gate arithmetic, the frozen separation and the measured cost constant.
from mql5bots.respec import fade_extreme as fx

# ------------------------------------------------------------------ provenance / constants

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(_HERE)))

UNIT = "G1"
BOT_ID = "Apex_FadeExtreme"

#: The EA this unit owns.
MQ5_PATH = os.path.join(_REPO_ROOT, "mql5", "Apex_FadeExtreme.mq5")

#: The UNMODIFIED bot's archived Strategy Tester reports (WAVE_FIX grid). Predates the fix.
BASELINE_GLOB = os.path.join(_REPO_ROOT, "docs", "multi_year_fade", "Apex_FadeExtreme_*.htm")

#: The FIXED bot's reports.  IN-REPO (WAVE_REPAIR / F3): regenerated with the G1-only EA build and
#: archived under ``docs/g1_reports/`` so it can no longer be pruned out of the Hermes scratch cache.
FIXED_GLOB = os.path.join(_REPO_ROOT, "docs", "g1_reports", "Apex_FadeExtreme_*.htm")

#: The MANDATORY machine-readable record. A missing record FAILS the unit.
RECORD_JSON = os.path.join(_REPO_ROOT, "out", "wave_fix2", "G1.json")

DEV = fx.DEV      # ("2019-01-01", "2022-12-31")
TEST = fx.TEST    # ("2023-01-01", "2024-12-31")
START_EQUITY = fx.START_EQUITY

#: The wave's documented cost scalar. It is the DCC EQUITY-BASKET mean (22.185 bps of notional per
#: position change) and is NOT calibrated for spot EURUSD: at ~1.10 it charges ~24.4 pips per side
#: / ~48.8 pips round trip, against the broker's own ~1-2 pip EURUSD spread that the Strategy
#: Tester ALREADY modelled in every deal's fill price (History Quality 100%). It is therefore
#: reported as a SENSITIVITY BOUND, never as this bot's cost.
EQUITY_BASKET_COST_BPS = fx.MEASURED_COST_BPS


# ------------------------------------------------------------------ the fix: source verification

#: The two source facts that must hold for the applied fix to be the one the brief describes.
_GUARD_ARMS = re.compile(r"DEAL_REASON_SL")
_GUARD_BLOCKS = re.compile(r"closedBar\s*==\s*g_blockSignalBar")


def verify_source_fix(path: Optional[str] = None) -> Dict[str, Any]:
    """Read the applied fix out of the MQL5 source. Presence is a fact; behaviour is (2) below."""
    path = path or MQ5_PATH
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        src = fh.read()
    arms = bool(_GUARD_ARMS.search(src))
    blocks = bool(_GUARD_BLOCKS.search(src))
    declares = "g_blockSignalBar" in src
    return {
        "mq5": path,
        "declares_block_var": declares,
        "arms_only_on_stop_loss": arms,
        "refuses_entry_on_blocked_signal_bar": blocks,
        "applied_fix_matches_brief": bool(declares and arms and blocks),
    }


# ------------------------------------------------------------------ the book

def _last_relevant_time(t: fx.Trade) -> str:
    return (t.entry_time or t.exit_time)


def same_hour_after_stop(trades: Sequence[fx.Trade]) -> Dict[str, Any]:
    """Count entries that happened in a signal hour where an EARLIER trade exited at SL.

    This is the EXACT pattern the pre-registered rule forbids, counted independently of the
    source: if the fix works, this is 0 in the fixed book. A trade is an SL exit when its exit
    price equals its recorded stop price (the entry order's own S/L, joined by the frozen parser).
    """
    real = [t for t in trades if t.realised and t.entry_time is not None]
    by_hour: Dict[str, List[fx.Trade]] = {}
    for t in real:
        by_hour.setdefault(t.entry_time[:13], []).append(t)
    extra = 0
    after_sl = 0
    for _k, v in by_hour.items():
        v.sort(key=lambda t: t.entry_time)
        extra += len(v) - 1
        sl_exits = sorted(t.exit_time for t in v if is_stop_out(t))
        for t in v[1:]:
            if any(s < t.entry_time for s in sl_exits):
                after_sl += 1
    return {
        "realised_trades": len(real),
        "distinct_entry_hours": len(by_hour),
        "hours_with_more_than_one_entry": sum(1 for v in by_hour.values() if len(v) > 1),
        "extra_entries_in_multi_entry_hours": extra,
        "entries_after_a_stop_out_in_the_same_hour": after_sl,
    }


def is_stop_out(t: fx.Trade) -> bool:
    """A strategy close that filled at the entry order's recorded S/L price."""
    return (t.realised and t.stop_price is not None and t.entry_price is not None
            and abs(t.exit_price - t.stop_price) < 1e-9)


def exit_reasons(trades: Sequence[fx.Trade]) -> Dict[str, int]:
    """SL / TP / other split of the strategy-closed deals, by price identity, not by comment."""
    out: Counter = Counter()
    for t in trades:
        if not t.realised:
            continue
        if is_stop_out(t):
            out["sl"] += 1
        elif (t.take_price is not None and abs(t.exit_price - t.take_price) < 1e-9):
            out["tp"] += 1
        else:
            out["other"] += 1
    return dict(out)


def parse_book(pattern: str) -> Dict[str, Any]:
    """One report set -> per-year realised/carried book, the totals, and the churn counts."""
    if not glob.glob(pattern):
        raise FileNotFoundError("no Strategy Tester reports at %s" % pattern)
    trades, join = fx.load_all_trades(pattern)
    per_year: Dict[int, Dict[str, float]] = {}
    for t in trades:
        b = per_year.setdefault(t.year, {"declared": 0, "realised": 0, "carried": 0,
                                         "realised_net": 0.0, "carried_net": 0.0, "wins": 0})
        b["declared"] += 1
        if t.realised:
            b["realised"] += 1
            b["realised_net"] += t.pnl
            b["wins"] += 1 if t.pnl > 0 else 0
        else:
            b["carried"] += 1
            b["carried_net"] += t.pnl
    totals = {
        "realised": sum(int(b["realised"]) for b in per_year.values()),
        "carried": sum(int(b["carried"]) for b in per_year.values()),
        "realised_net": sum(b["realised_net"] for b in per_year.values()),
        "carried_net": sum(b["carried_net"] for b in per_year.values()),
        "wins": sum(int(b["wins"]) for b in per_year.values()),
    }
    totals["positive_years"] = sum(1 for b in per_year.values() if b["realised_net"] > 0)
    totals["years"] = len(per_year)
    return {
        "pattern": pattern,
        "reports": len(glob.glob(pattern)),
        "join": join,
        "per_year": {y: per_year[y] for y in sorted(per_year)},
        "totals": totals,
        "exit_reasons": exit_reasons(trades),
        "churn": same_hour_after_stop(trades),
        "_trades": trades,
    }


def window_book(book: Dict[str, Any], window: Tuple[str, str]) -> Dict[str, Any]:
    """One window's REALISED economics + the frozen gate, on the book's own realised deals.

    ``bps=0.0``: the Strategy Tester already modelled the broker's spread in every deal's fill
    price and the reports carry commission + swap, so the realised net IS the net of cost. The
    equity-basket scalar is reported separately (``cost_sensitivity``) as a bound.
    """
    real = [t for t in book["_trades"] if t.realised]
    econ = fx.window_economics(real, window, bps=0.0)
    gate = fx.gate_result(econ)
    return {
        "trades": econ["trades"],
        "realised_net": econ["net"],
        "total_return": econ["net"] / START_EQUITY,
        "concentration": econ["concentration"],
        "positive_years": econ["positive_years"],
        "years": econ["years"],
        "years_required": econ["years_required"],
        "per_year_net": {y: round(v["net"], 2) for y, v in sorted(econ["per_year"].items())},
        "gate": gate,
    }


def cost_sensitivity(book: Dict[str, Any], window: Tuple[str, str]) -> Dict[str, Any]:
    """The equity-basket scalar applied as a bound, with its absurdity made explicit in pips."""
    real = [t for t in book["_trades"] if t.realised]
    econ = fx.window_economics(real, window, bps=EQUITY_BASKET_COST_BPS)
    prices = [t.entry_price for t in real if t.entry_price]
    mid = (sum(prices) / len(prices)) if prices else None
    per_side_pips = (EQUITY_BASKET_COST_BPS / 10_000.0 * mid * 10_000.0) if mid else None
    return {
        "bps_per_position_change": EQUITY_BASKET_COST_BPS,
        "round_trip": True,
        "cost_usd": econ["cost"],
        "net_usd": econ["net"],
        "net_note": "the equity-basket scalar of the DCC wave, NOT calibrated for spot EURUSD",
        "implied_pips_per_side_at_median_price": per_side_pips,
        "median_entry_price": mid,
        "gate": fx.gate_result(econ),
    }


# ------------------------------------------------------------------ the frozen separation

def dev_separation() -> Dict[str, Any]:
    """The WAVE_FIX separation, RE-DERIVED here on the BASELINE book (the rule's motivation).

    On DEV the only separating features are the two readings of the same quantity —
    ``stop_dist_atr`` and ``offset_atr`` — and they COLLAPSE on the first entry of each hour,
    which is what makes the churn a defect rather than an edge.
    """
    trades, _ = fx.load_all_trades(BASELINE_GLOB)
    bars = fx.load_h1_bars()
    feats, kept, cov = fx.build_dataset(trades, bars)
    dev = [(f, t) for f, t in zip(feats, kept) if fx.in_window(t, DEV)]
    att = fx.attribute([f for f, _ in dev], [t.pnl > 0.0 for _, t in dev])
    seen, fp = set(), []
    for f, t in dev:
        k = (t.entry_time or "")[:13]
        if k in seen:
            continue
        seen.add(k)
        fp.append((f, t))
    att_fe = fx.attribute([f for f, _ in fp], [t.pnl > 0.0 for _, t in fp])
    return {
        "window": "DEV 2019-2022",
        "n": att["n"],
        "n_win": att["n_win"],
        "n_loss": att["n_loss"],
        "separation": att["separation"],
        "separating": att["separating"],
        "first_entry_per_hour": {
            "n": att_fe["n"],
            "stop_dist_atr": att_fe["separation"].get("stop_dist_atr"),
            "offset_atr": att_fe["separation"].get("offset_atr"),
        },
        "coverage": cov,
    }


# ------------------------------------------------------------------ the ReSpec record

RULE_TEXT = (
    "Apex_FadeExtreme with ONE structural change and NOTHING tuned: after a STOP-OUT "
    "(DEAL_REASON_SL) the EA refuses any new entry while the H1 signal bar it happened on is still "
    "the last closed bar. A take-profit or any non-stop exit arms nothing, and the block lifts by "
    "itself when the next H1 bar closes, so at most one signal hour is ever skipped. Every "
    "parameter keeps the reference value (lookback=20, sigma=2.5, atr_mult=1.5, exit_at_mean=true, "
    "max_positions=3); no threshold is searched."
)


def build_respec(separation: Optional[Dict[str, Any]] = None,
                 verbose: bool = True) -> Tuple[ReSpec, Dict[str, Any]]:
    """Build the frozen record for G1 and return (respec, measurements).

    ORDER IS STRUCTURAL: ``pre_register`` -> ``record_dev`` -> ``record_baseline_test`` ->
    ``record_test``. The contract refuses to return a test result before the rule is frozen.
    """
    base = parse_book(BASELINE_GLOB)
    fixed = parse_book(FIXED_GLOB)
    if verbose:
        print("baseline 6y realised net %.2f (%d trades) | fixed %.2f (%d trades)"
              % (base["totals"]["realised_net"], base["totals"]["realised"], 
                 fixed["totals"]["realised_net"], fixed["totals"]["realised"]))

    sep = separation if separation is not None else dev_separation()

    base_dev, base_test = window_book(base, DEV), window_book(base, TEST)
    fix_dev, fix_test = window_book(fixed, DEV), window_book(fixed, TEST)

    respec = ReSpec(bot_id=BOT_ID, dev=DEV, test=TEST)
    respec.pre_register(
        rule=RULE_TEXT,
        params={"lookback": fx.LOOKBACK, "sigma": fx.SIGMA, "atr_mult": fx.ATR_MULT,
                "exit_at_mean": True, "max_positions": 3,
                "same_hour_reentry_after_stop": "refused",
                "cost_bps": 0.0,
                "cost_basis": "the Strategy Tester's own fills + commission + swap = the realised net"},
        attribution={"separation": sep["separation"],
                     "first_entry_per_hour": sep["first_entry_per_hour"],
                     "separating": sep["separating"],
                     "n": sep["n"], "n_win": sep["n_win"], "n_loss": sep["n_loss"],
                     "window": sep["window"]})

    respec.record_dev(total_return=fix_dev["total_return"], sharpe=None,
                      gate_passed=fix_dev["gate"]["gate_passed"])
    respec.record_baseline_test(total_return=base_test["total_return"], sharpe=None,
                                gate_passed=base_test["gate"]["gate_passed"])
    respec.record_test(total_return=fix_test["total_return"], sharpe=None,
                       gate_passed=fix_test["gate"]["gate_passed"],
                       attribution={"separation": sep["separation"],
                                    "window": "DEV 2019-2022 (the rule was frozen before TEST)"})

    measurements = {
        "baseline": base, "fixed": fixed,
        "baseline_dev": base_dev, "baseline_test": base_test,
        "fixed_dev": fix_dev, "fixed_test": fix_test,
        "separation": sep,
    }
    return respec, measurements


def substantive_verdict(fixed: Dict[str, Any], fix_dev: Dict[str, Any],
                        fix_test: Dict[str, Any]) -> Dict[str, Any]:
    """The honest reading BEYOND the contract's gate arithmetic.

    The program's vocabulary: ``improved-not-passing`` = materially improved but does not clear the
    full viability bar. Here the defect is REMOVED (churn 2599 -> 0) and the realised loss shrinks
    67%, but the full six-year realised book is STILL NEGATIVE and DEV still fails its gate — so
    the fixed bot is not launchable, whatever the TEST window says.
    """
    six_year_net = fixed["totals"]["realised_net"]
    return {
        "verdict": "improved-not-passing",
        "definition": ("materially improved over the unmodified bot, but the full-window realised "
                       "book is still net-negative and DEV still fails its gate"),
        "full_window_realised_net_usd": six_year_net,
        "full_window_positive_years": "%d/%d" % (fixed["totals"]["positive_years"],
                                                 fixed["totals"]["years"]),
        "dev_realised_net_usd": fix_dev["realised_net"],
        "dev_gate_passed": fix_dev["gate"]["gate_passed"],
        "test_realised_net_usd": fix_test["realised_net"],
        "test_gate_passed": fix_test["gate"]["gate_passed"],
        "launchable": bool(six_year_net > 0 and fix_dev["gate"]["gate_passed"]),
    }


# ------------------------------------------------------------------ the protocol + the record

DISCLOSURE = (
    "No window in this programme is virgin. Both DEV (2019-2022) and TEST (2023-2024) have been "
    "read by earlier waves — this bot's archived reports feed WAVE_FIX unit F1 — and TEST is only "
    "TWO years. The protocol is a DISCIPLINE (freeze the rule before reading the test window), not "
    "a claim of uncontaminated out-of-sample data. The baseline compared against is the UNMODIFIED "
    "bot on the SAME window, the SAME EA inputs, the SAME history (MetaQuotes-Demo build 6259, "
    "EURUSD H1, 100% history quality, deposit 10 000 USD, leverage 1:1), recorded through "
    "ReSpec.record_baseline_test."
)


def run_protocol(verbose: bool = True, write_record: bool = False) -> Dict[str, Any]:
    """The whole G1 protocol: verify the fix, measure both realised books, derive the verdict."""
    source = verify_source_fix()
    respec, m = build_respec(verbose=verbose)

    base, fixed = m["baseline"], m["fixed"]
    bchurn, fchurn = base["churn"], fixed["churn"]
    sub = substantive_verdict(fixed, m["fixed_dev"], m["fixed_test"])

    record: Dict[str, Any] = {
        "unit": UNIT,
        "bot_id": BOT_ID,
        "defect": ("the EA re-entered after every stop-out INSIDE THE SAME SIGNAL HOUR, at a price "
                   "already sitting on the stop; because the signal is read from the last CLOSED H1 "
                   "bar it never changed within the hour, and WAVE_FIX showed this churn was the "
                   "ONLY thing separating this bot's winners from its losers"),
        "fix": ("OnTradeTransaction arms g_blockSignalBar = the current H1 signal bar on a "
                "DEAL_REASON_SL close; OnTick refuses a new entry while closedBar == "
                "g_blockSignalBar. Take-profit / non-stop exits arm nothing and the block lifts "
                "when the next bar closes. Nothing is tuned."),
        "rule": RULE_TEXT,
        "pre_registered": respec.is_pre_registered(),
        "mql5_compile": "Result: 0 errors, 0 warnings (compile_mql5.sh, 2026-10-14)",
        "source_fix_verification": source,
        "fix_verification": {
            "check": ("count realised entries that fall in a signal hour where an EARLIER trade "
                      "exited at its stop — the exact pattern the rule forbids"),
            "baseline_entries_after_a_stop_out_in_the_same_hour":
                bchurn["entries_after_a_stop_out_in_the_same_hour"],
            "fixed_entries_after_a_stop_out_in_the_same_hour":
                fchurn["entries_after_a_stop_out_in_the_same_hour"],
            "baseline_extra_entries_in_multi_entry_hours":
                bchurn["extra_entries_in_multi_entry_hours"],
            "fixed_extra_entries_in_multi_entry_hours":
                fchurn["extra_entries_in_multi_entry_hours"],
            "the_forbidden_pattern_is_eliminated":
                bchurn["entries_after_a_stop_out_in_the_same_hour"] > 0
                and fchurn["entries_after_a_stop_out_in_the_same_hour"] == 0,
            "residual_extra_entries_note": (
                "entries in a multi-entry hour that are NOT preceded by a stop-out in that hour "
                "(the initial up-to-InpMaxPositions burst and take-profit re-entries) — outside "
                "the pre-registered rule"),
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
            "reports": base["reports"],
            "join": base["join"],
            "totals": base["totals"],
            "per_year": base["per_year"],
            "exit_reasons": base["exit_reasons"],
            "churn": bchurn,
            "dev": m["baseline_dev"],
            "test": m["baseline_test"],
        },
        "fixed": {
            "reports": fixed["reports"],
            "join": fixed["join"],
            "totals": fixed["totals"],
            "per_year": fixed["per_year"],
            "exit_reasons": fixed["exit_reasons"],
            "churn": fchurn,
            "dev": m["fixed_dev"],
            "test": m["fixed_test"],
        },
        "attribution": {
            "chosen_feature": "same_hour_stop_out_reentry",
            "separation": m["separation"]["separation"],
            "first_entry_per_hour": m["separation"]["first_entry_per_hour"],
            "separating": m["separation"]["separating"],
            "n": m["separation"]["n"],
            "window": m["separation"]["window"],
        },
        "cost_sensitivity": {
            "DEV": cost_sensitivity(base, DEV),
            "TEST": cost_sensitivity(base, TEST),
            "fixed_DEV": cost_sensitivity(fixed, DEV),
            "fixed_TEST": cost_sensitivity(fixed, TEST),
            "reading": ("apply the DCC equity-basket scalar and EVERY reading fails the gate; it is "
                        "reported as a bound, not as this bot's cost, because it charges tens of "
                        "pips per side on spot EURUSD"),
        },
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
        "disclosure": DISCLOSURE,
        "owner_files": [
            "mql5/Apex_FadeExtreme.mq5",
            "src/mql5bots/respec/g1_fade_extreme.py",
            "docs/FIX2_Apex_FadeExtreme.md",
            "tests/test_fix2_fade_extreme.py",
        ],
    }
    # the record carries no trade handles: the per-book "_trades" lists never entered it.
    if write_record:
        os.makedirs(os.path.dirname(RECORD_JSON), exist_ok=True)
        with open(RECORD_JSON, "w", encoding="utf-8") as fh:
            json.dump(record, fh, indent=2, sort_keys=True, default=str)
        if verbose:
            print("record -> %s" % RECORD_JSON)

    # the CLI wants the two trade lists gone from the IN-MEMORY copy too
    m["baseline"].pop("_trades", None)
    m["fixed"].pop("_trades", None)
    record["_measurements"] = m
    record["_respec"] = respec
    return record


def report_text() -> str:                                      # pragma: no cover - display only
    r = run_protocol(verbose=False, write_record=False)
    L: List[str] = []
    add = L.append
    add("=" * 96)
    add("G1  Apex_FadeExtreme — the same-hour churn fix, VERIFIED and MEASURED")
    add("=" * 96)
    sv = r["source_fix_verification"]
    add("SOURCE FIX       declares g_blockSignalBar=%s  arms-on-SL=%s  blocks-entry=%s  matches brief=%s"
        % (sv["declares_block_var"], sv["arms_only_on_stop_loss"],
           sv["refuses_entry_on_blocked_signal_bar"], sv["applied_fix_matches_brief"]))
    add("COMPILE          %s" % r["mql5_compile"])
    fv = r["fix_verification"]
    add("FIX BEHAVIOUR    entries after a stop-out in the same hour: baseline %d -> fixed %d"
        % (fv["baseline_entries_after_a_stop_out_in_the_same_hour"],
           fv["fixed_entries_after_a_stop_out_in_the_same_hour"]))
    add("")
    for name in ("baseline_unmodified", "fixed"):
        b = r[name]
        t = b["totals"]
        add("%-19s reports=%d  realised=%d  carried=%d  realised_net=%9.2f  positive years %d/%d"
            % (name.upper(), b["reports"], t["realised"], t["carried"], t["realised_net"],
               t["positive_years"], t["years"]))
        add("   %-6s %9s %11s %11s %8s" % ("YEAR", "REALISED", "REALISED$", "CARRIED$", "WINS"))
        for y, v in b["per_year"].items():
            add("   %-6s %9d %11.2f %11.2f %8d"
                % (y, v["realised"], v["realised_net"], v["carried_net"], v["wins"]))
        add("   exits %r" % (b["exit_reasons"],))
    add("")
    add("GATE (realised book)")
    for label, key in (("BASE DEV", "baseline_dev"), ("FIX DEV", "fixed_dev"),
                       ("BASE TEST", "baseline_test"), ("FIX TEST", "fixed_test")):
        book = r["baseline_unmodified"] if key.startswith("baseline") else r["fixed"]
        e = book["dev" if key.endswith("dev") else "test"]
        g = e["gate"]
        add("  %-9s n=%4d net=%9.2f  years %d/%d (need %d)  conc=%s  -> gate %s"
            % (label, e["trades"], e["realised_net"], e["positive_years"], len(e["years"]),
               e["years_required"], fx._fmt(e["concentration"]),
               "PASS" if g["gate_passed"] else "FAIL"))
    add("")
    add("CONTRACT VERDICT : %s" % r["verdict"])
    add("SUBSTANTIVE      : %s" % r["substantive_verdict"]["verdict"])
    add("  %s" % r["substantive_verdict"]["definition"])
    add("  six-year realised net %.2f | positive years %s | launchable %s"
        % (r["substantive_verdict"]["full_window_realised_net_usd"],
           r["substantive_verdict"]["full_window_positive_years"],
           r["substantive_verdict"]["launchable"]))
    return "\n".join(L)


def main() -> int:                                             # pragma: no cover - CLI
    print(report_text())
    print()
    print("record written to %s" % RECORD_JSON)
    run_protocol(verbose=True, write_record=True)
    return 0


if __name__ == "__main__":                                     # pragma: no cover - CLI
    raise SystemExit(main())
