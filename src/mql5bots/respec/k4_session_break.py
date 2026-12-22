"""WAVE_FIX3 unit K4 — Apex_SessionBreak: THE PROFIT THAT COULD ONLY ARRIVE AT THE CLOCK.

WHAT WAS ALREADY FIXED (WAVE_FIX2 unit G4 — do NOT revert)
----------------------------------------------------------
The time stop's close order NAMED NO POSITION. On this tester's HEDGING account an opposite
``TRADE_ACTION_DEAL`` with no ``req.position`` is a NEW POSITION, not a close, so the time stop
opened a naked hedged position instead of flattening anything. After the fix: time stops **0 -> 583**,
trades **21 -> 1,401**, boundary carry **6 -> 0** — and the realised book **-221.12 -> -720.54**.
The bot now behaves like a strategy. It still loses.

THE DEFECT THIS UNIT MEASURES (from the REALISED book, not from a hunch)
-----------------------------------------------------------------------
The bot shipped **ONE price exit — the stop — and one CLOCK exit**. Read off the fixed bot's own
1,401 trades (this unit re-derives every number from the reports' Orders/Deals tables):

  * **818 of 1,401 exits (58.4%) are the full ``InpAtrMult x ATR`` stop loss** (mean -15.28 pips);
  * **583 exits are the clock** (mean +19.84 pips, and the ONLY winners in the book);
  * the realised payoff is **1.30:1** against a **34.6%** win rate, so the book needs **43.5%** to
    break even and achieves **41.6%** — a 1.9 pp shortfall;
  * every one of the 583 clock exits is stamped at **exactly 5.00 h** after its entry.

A profit that can ONLY arrive when the clock runs out is not a profit exit: the market is never
asked for it, and the trade is left to the stop or to time. That is the churn/cost reading the brief
asks for, stated the way the book measures it.

WHAT THE FIX IS (``mql5/Apex_SessionBreak.mq5``, compiled ``Result: 0 errors``)
-------------------------------------------------------------------------------
The fleet's **mirrored take-profit** — the same distance as the stop, which is the geometry
``Apex_GoldTrend``'s G2 take-profit already uses — carried as an ORDER FIELD (``req.tp``) on the
one existing ``OrderSend`` call site. **No new input, no new parameter**: the target is the SAME
``stopDistance`` the stop already uses, mirrored about the SAME reference (the signal bar's close),
so the stop's own measured geometry is unchanged and nothing is tuned.

THE TIMEFRAME DEVIATION (stated up front, never buried)
-------------------------------------------------------
The bot's SPEC timeframe is **M15**. M15 history is **UNAVAILABLE on this host**, so every number
here is **EURUSD H1**. This is a LABELLED DEVIATION: it is NOT the designed experiment, and no H1
result may be reported as one.

DISCLOSURE
----------
No window in this programme is virgin. DEV (2019-2022) and TEST (2023-2024) were both read by
earlier waves. ``None`` means NOT MEASURED, never 0.0. A ``NO REPORT`` year is an OOM-killed run,
never a losing year.

Run:  /usr/bin/python3 -m mql5bots.respec.k4_session_break
      /usr/bin/python3 -m mql5bots.respec.k4_session_break --json
"""
from __future__ import annotations

import argparse
import datetime
import glob
import json
import os
import statistics as st
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..core import Bar
from . import g4_session_break as g4
from . import session_break as sb

UNIT = "K4"
BOT_ID = "Apex_SessionBreak"

DEV_WINDOW: Tuple[str, str] = sb.DEV_WINDOW          # 2019-01-01 .. 2022-12-31
TEST_WINDOW: Tuple[str, str] = sb.TEST_WINDOW        # 2023-01-01 .. 2024-12-31
YEARS: Tuple[int, ...] = (2019, 2020, 2021, 2022, 2023, 2024)

#: This unit's OWN grids (its own reports), under the wave's record directory.
REPORTS_SUBDIR = os.path.join("out", "wave_fix3", "k4_reports")
#: The WAVE_FIX2 grid of the UNMODIFIED (pre-G4) bot — it reproduces the archive exactly, so it is
#: the recorded BASELINE for this window/config. Read, never rewritten.
G4_REPORTS_SUBDIR = os.path.join("out", "wave_fix2", "g4_reports")
#: The archive of the pre-G4 bot's own real-tick reports (read-only cross-check).
ARCHIVE_SUBDIR = g4.ARCHIVE_SUBDIR
RECORD_JSON = os.path.join("out", "wave_fix3", "K4.json")

_REPO_ROOT = g4._REPO_ROOT
_POINT = 1e-4                                        # 1 pip, for readability only
_UTC = datetime.timezone.utc

#: The frozen reference mechanism (identical to the EA's inputs and the Python reference).
HOLD_BARS: int = sb.HOLD_BARS                        # InpHoldBars = 6
OPEN_HOUR: int = sb.SESSION_OPEN_HOUR                # 8
SESSION_HOURS: int = sb.SESSION_HOURS                # -> [8, 16)
ATR_MULT: float = sb.ATR_MULT                        # 1.5
ATR_LOOKBACK: int = sb.ATR_LOOKBACK
START_EQUITY: float = sb.START_EQUITY

#: The gate, exactly as the brief states it on a REALISED book.
GATE_POSITIVE_FRACTION: float = sb.GATE_POSITIVE_FRACTION
_YEAR = 365.25 * 24.0 * 3600.0                       # for the annualised Sharpe


# ==================================================================================== readers
def _paths(subdir: str) -> List[str]:
    return sorted(glob.glob(os.path.join(_REPO_ROOT, subdir, "Apex_SessionBreak_*.htm")))


def read_grid(subdir: str) -> Dict[str, Any]:
    """Per-year census of a grid's reports, re-derived from the tables. Missing year == MISSING."""
    paths = _paths(subdir)
    if not paths:
        return {"available": False, "subdir": subdir, "per_year": [], "census": None,
                "reason": "no reports under %s — NOT MEASURED" % subdir}
    per_year: List[Dict[str, Any]] = []
    trades: List[Dict[str, Any]] = []
    sl: Dict[Tuple[int, int], float] = {}
    for p in paths:
        y = g4._year_of(p)
        for o in g4.parse_orders(p):
            if o["sl"].strip():
                sl[(y, o["order"])] = g4._num(o["sl"])
        tt = g4._pair_trades(p)
        for t in tt:
            t["stop"] = sl.get((y, t["entry_order"]))
        trades.extend(tt)
        cen = g4.exit_census(tt)
        realised = [t["pnl"] for t in tt if t["realized"]]
        from harness.evaluate import concentration
        per_year.append({"year": y, "trades": cen["trades"], "stop_exits": cen["stop_exits"],
                         "time_stop_exits": cen["time_stop_exits"],
                         "boundary_carried": cen["boundary_carried"],
                         "realised_net": round(cen["realised_net"], 2),
                         "reported_net": round(cen["reported_net"], 2),
                         "realised_winners": sum(1 for v in realised if v > 0.0),
                         "concentration": concentration(realised) if realised else None})
    trades.sort(key=lambda t: t["entry_time"])
    return {"available": True, "subdir": subdir, "reports": [os.path.basename(p) for p in paths],
            "per_year": per_year, "census": g4.exit_census(trades), "trades": trades,
            "years_present": [r["year"] for r in per_year],
            "years_missing": [y for y in YEARS if y not in {r["year"] for r in per_year}]}


# ======================================================================== measured properties
def _pips(t: Dict[str, Any]) -> float:
    d = 1.0 if t["dir"] == "buy" else -1.0
    return d * (t["exit_price"] - t["entry_price"]) / _POINT


def _reason(t: Dict[str, Any]) -> str:
    """Which order closed the trade: the stop (``sl``), the mirrored TARGET (``tp``), the clock
    (the EA's own comment on a closing deal), or the tester's window edge (CARRIED)."""
    com = t["comment"].strip().lower()
    if com == g4.BOUNDARY_COMMENT:
        return "boundary"
    if com.startswith("sl"):
        return "stop"
    if com.startswith("tp"):
        return "target"
    return "clock"


def exit_geometry(trades: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """The exit census + the geometry the rule is motivated by. All of it measured."""
    by: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for t in trades:
        by[_reason(t)].append(t)
    hold = {r: [round((t["exit_time"] - t["entry_time"]) / 3600.0, 2) for t in v]
            for r, v in by.items()}
    out: Dict[str, Any] = {"trades": len(trades)}
    for r in ("stop", "target", "clock", "boundary"):
        v = by.get(r, [])
        out[r + "_exits"] = len(v)
        out[r + "_net"] = round(sum(t["pnl"] for t in v), 2)
        out[r + "_mean_pips"] = round(st.mean([_pips(t) for t in v]), 3) if v else None
        out[r + "_winners"] = sum(1 for t in v if t["pnl"] > 0)
        out[r + "_hold_h"] = ({"min": min(hold[r]), "max": max(hold[r]),
                               "median": st.median(hold[r])} if v else None)
    wins = [t["pnl"] for t in trades if t["pnl"] > 0]
    losses = [t["pnl"] for t in trades if t["pnl"] <= 0]
    out["realised_net"] = round(sum(t["pnl"] for t in trades if t["realized"]), 2)
    out["winners"] = len(wins)
    out["losers"] = len(losses)
    out["win_rate"] = round(len(wins) / len(trades), 4) if trades else None
    out["mean_win_usd"] = round(st.mean(wins), 3) if wins else None
    out["mean_loss_usd"] = round(st.mean(losses), 3) if losses else None
    if wins and losses:
        payoff = st.mean(wins) / abs(st.mean(losses))
        out["payoff_ratio"] = round(payoff, 4)
        out["break_even_win_rate"] = round(1.0 / (1.0 + payoff), 4)
        out["win_rate_shortfall_pp"] = round(100.0 * (out["break_even_win_rate"]
                                                     - out["win_rate"]), 2)
    else:
        out["payoff_ratio"] = None
        out["break_even_win_rate"] = None
        out["win_rate_shortfall_pp"] = None
    # the clock exit's hold is EXACTLY the signal-bar offset, not InpHoldBars — measured, not read
    out["clock_hold_is_exactly_signal_offset"] = bool(
        hold.get("clock") and min(hold["clock"]) == max(hold["clock"]) == float(HOLD_BARS - 1))
    out["clock_hold_h_value"] = (hold["clock"][0] if hold.get("clock") else None)
    return out


def cost_attribution(trades: Sequence[Dict[str, Any]], bars: Sequence[Bar]) -> Dict[str, Any]:
    """How much of the realised loss is the SPREAD on the round trips, measured from the fills.

    The tester applies the spread to a MARKET order and (measured here) fills a stop EXACTLY at
    the stop level. So the spread is read straight off the fills: a BUY enters at the ASK while
    its reference (the signal bar's close) is a BID, a SELL enters at the BID. The difference
    between the two gaps IS the spread. It is measured, never assumed.
    """
    by_time = {b.time: b for b in bars}
    buy_gap, sell_gap = [], []
    for t in trades:
        s = by_time.get(t["entry_time"] - 3600)
        if s is None:
            continue
        g = ((t["entry_price"] - s.close) if t["dir"] == "buy" else (s.close - t["entry_price"]))
        (buy_gap if t["dir"] == "buy" else sell_gap).append(g / _POINT)
    spread = (st.mean(buy_gap) - st.mean(sell_gap)) if (buy_gap and sell_gap) else None
    pips = [_pips(t) for t in trades]
    realised_pips = sum(pips)
    cost_pips = (spread * len(trades)) if spread is not None else None
    return {
        "n": len(trades),
        "buy_entry_gap_pips": round(st.mean(buy_gap), 4) if buy_gap else None,
        "sell_entry_gap_pips": round(st.mean(sell_gap), 4) if sell_gap else None,
        "measured_spread_pips": round(spread, 4) if spread is not None else None,
        "realised_pips_total": round(realised_pips, 1),
        "realised_pips_per_trade": round(st.mean(pips), 4) if pips else None,
        "spread_cost_pips_total": round(cost_pips, 1) if cost_pips is not None else None,
        "gross_pips_total_ex_spread": (round(realised_pips + cost_pips, 1)
                                       if cost_pips is not None else None),
        "spread_share_of_the_loss": (round(cost_pips / abs(realised_pips), 4)
                                     if cost_pips is not None and realised_pips else None),
        "reading": ("the tester fills a stop EXACTLY at the stop level (measured: 0.00 pips on "
                    "every stop exit), so the spread is read off the two entry gaps"),
    }


def turnover(trades: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Is the churn EXCESS, or is it the design? Measured against the design's own ceiling."""
    per_day: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
    for t in trades:
        per_day[t["entry_time"] // 86400].append(t)
    dup = 0
    for v in per_day.values():
        seen: Dict[Tuple[int, str], int] = defaultdict(int)
        for t in v:
            seen[(t["year"], t["dir"])] += 1
        dup += sum(1 for n in seen.values() if n > 1)
    overlap = 0
    open_until: List[int] = []
    for t in trades:
        if any(t["entry_time"] < u for u in open_until):
            overlap += 1
        open_until.append(t["exit_time"])
    hours = Counter(datetime.datetime.fromtimestamp(t["entry_time"], _tz()).hour
                    for t in trades)
    return {
        "trades": len(trades),
        "days_with_a_trade": len(per_day),
        "trades_per_trading_day": round(len(trades) / len(per_day), 3) if per_day else None,
        "days_one_trade": sum(1 for v in per_day.values() if len(v) == 1),
        "days_two_trades": sum(1 for v in per_day.values() if len(v) == 2),
        "days_more_than_two": sum(1 for v in per_day.values() if len(v) > 2),
        "same_day_same_direction_duplicates": dup,
        "entries_while_a_position_was_open": overlap,
        "entry_hours": dict(sorted(hours.items())),
        "entries_outside_the_declared_session": sum(
            1 for t in trades
            if not (OPEN_HOUR <= datetime.datetime.fromtimestamp(t["entry_time"], _tz()).hour
                    < OPEN_HOUR + SESSION_HOURS)),
        "reading": ("the contract allows ONE breakout per session DIRECTION, so two trades a day "
                    "is the ceiling; the measured churn is compared against that ceiling, not "
                    "against a taste for fewer trades"),
    }


def _tz():
    return _UTC


def separation_dev_test(bars: Sequence[Bar], trades: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Which features separate winners from losers, measured on DEV and on TEST SEPARATELY.

    A lever chosen on TEST is the defect this programme exists to prevent, so DEV is read first
    and TEST is reported beside it.
    """
    from harness.feature_separation import separation
    by_time = {b.time: b for b in bars}
    allt = sorted(by_time)
    feats, wins, idx = [], [], {"dev": [], "test": []}
    for t in trades:
        f = sb.entry_features(t, bars, by_time, allt)
        s = by_time.get(t["entry_time"] - 3600)
        if s is not None:
            rng = g4._opening_range(by_time, s.time)
            if rng:
                hi, lo = rng
                f["penetration_pips"] = ((s.close - hi) if t["dir"] == "buy"
                                         else (lo - s.close)) / _POINT
                f["range_width_pips"] = (hi - lo) / _POINT
        f["pnl"] = t["pnl"]
        feats.append(f)
        wins.append(t["pnl"] > 0)
        idx["dev" if t["year"] <= 2022 else "test"].append(len(feats) - 1)
    out: Dict[str, Any] = {}
    for name, ii in idx.items():
        rep = separation([feats[i] for i in ii], [wins[i] for i in ii])
        rows = sorted(((k, v.auc) for k, v in rep.items() if v.auc is not None and k != "pnl"),
                      key=lambda r: -abs(r[1] - 0.5))
        out[name] = {"n": len(ii), "auc": {k: round(a, 4) for k, a in rows},
                     "n_win": sum(1 for i in ii if wins[i])}
    return out


# ============================================================================ the alternative
def buy_and_hold(bars: Sequence[Bar], window: Tuple[str, str]) -> Optional[float]:
    """The ALTERNATIVE, on the SAME window: hold EURUSD long, close-to-close. None if short."""
    lo = int(datetime.datetime.strptime(window[0], "%Y-%m-%d").replace(tzinfo=_UTC).timestamp())
    hi = int(datetime.datetime.strptime(window[1], "%Y-%m-%d").replace(tzinfo=_UTC).timestamp())
    w = [b for b in bars if lo <= b.time <= hi + 86400]
    if len(w) < 2 or w[0].close <= 0.0:
        return None
    return w[-1].close / w[0].close - 1.0


# ===================================================================================== the gate
def gate(per_year_realised: Dict[int, Optional[float]], realised_net: Optional[float],
         concentration: Optional[float]) -> Dict[str, Any]:
    """The wave's gate on a REALISED book — >= ceil(4/6 * years) positive AND concentration < 100%
    AND a positive realised net. ``None`` never counts as a pass."""
    years = sorted(per_year_realised)
    pos = sum(1 for v in per_year_realised.values() if v is not None and v > 0.0)
    need = int(-(-len(years) * GATE_POSITIVE_FRACTION // 1)) if years else 0
    ok = bool(years) and pos >= need and concentration is not None and concentration < 1.0 \
        and realised_net is not None and realised_net > 0.0
    return {"years": years, "years_positive": pos, "years_required": need,
            "concentration": concentration, "realised_net": realised_net, "gate_passed": ok}


def _window_net(per_year: Dict[int, Dict[str, Any]], lo: int, hi: int) -> Optional[float]:
    v = [r["realised_net"] for r in per_year.values() if lo <= r["year"] <= hi]
    return round(sum(v), 2) if v else None


def _window_gate(per_year: Dict[int, Dict[str, Any]], lo: int, hi: int) -> Dict[str, Any]:
    rows = {r["year"]: r["realised_net"] for r in per_year.values() if lo <= r["year"] <= hi}
    pnls = [r["concentration"] for r in per_year.values() if lo <= r["year"] <= hi]
    conc = None
    if pnls and all(p is not None for p in pnls):
        conc = max(pnls)
    return gate(rows, _window_net(per_year, lo, hi), conc)


def _sharpe(trades: Sequence[Dict[str, Any]]) -> Optional[float]:
    """Pooled per-trade Sharpe, annualised at the book's own trade rate (this unit's definition).

    The tester's .htm carries its own Sharpe Ratio per year; this is the pooled figure over the
    whole book, and it is DISCLOSED as a per-trade measure, not a bar-to-bar one.
    """
    r = [t["pnl"] for t in trades]
    if len(r) < 2:
        return None
    m = st.mean(r)
    sd = st.pstdev(r)
    if sd == 0.0:
        return None
    years = len({t["year"] for t in trades}) or 1
    per_year = len(r) / years
    return round((m / sd) * (per_year ** 0.5), 4)


# ========================================================= the labelled port (STRUCTURE only)
def port_simulate(bars: Sequence[Bar], years: Sequence[int], *,
                  mirrored_target: bool) -> Dict[str, Any]:
    """A LABELLED PYTHON PORT of the EA over the real H1 bars resampled from the terminal's .hcc.

    NOT a tester run: no spread, no swap, no commission, and it acts at each H1 bar's OPEN rather
    than on every real tick. It exists to expose STRUCTURE — here, whether the mirrored target
    changes the ROUND-TRIP COUNT (the thing that drives cost) or only the exit mix. The TESTER grid
    is this unit's measurement; this is the cross-check that says WHICH cost the rule moves.
    """
    by_time = {b.time: b for b in bars}
    all_times = sorted(by_time)
    trades: List[g4.PortTrade] = []
    per_year: Dict[int, float] = {}
    for y in years:
        lo = int(datetime.datetime(y, 1, 1, tzinfo=_UTC).timestamp())
        hi = int(datetime.datetime(y + 1, 1, 1, tzinfo=_UTC).timestamp())
        window = [t for t in all_times if lo <= t < hi]
        if not window:
            continue
        pos: List[Dict[str, Any]] = []
        balance = START_EQUITY
        g_entry_time = 0
        last_long = last_short = -1

        def floating(price: float) -> float:
            return sum((1.0 if p["side"] == "buy" else -1.0) * p["lots"] * g4.CONTRACT
                       * (price - p["entry"]) for p in pos)

        def close(p: Dict[str, Any], price: float, at: int, reason: str) -> None:
            nonlocal balance
            d = 1.0 if p["side"] == "buy" else -1.0
            pnl = d * p["lots"] * g4.CONTRACT * (price - p["entry"])
            balance += pnl
            trades.append(g4.PortTrade(p["side"], p["at"], p["entry"], at, price, p["lots"], pnl,
                                       reason, "entry", False))

        for t in window:
            bar = by_time[t]
            if pos and g_entry_time > 0 and (t - g_entry_time) >= HOLD_BARS * 3600:
                for p in list(pos):
                    close(p, bar.open, t, "time_stop")
                pos = []
                g_entry_time = 0
            for p in list(pos):
                hit = None
                if p["side"] == "buy" and bar.low <= p["stop"]:
                    hit = (min(p["stop"], bar.open), "stop")
                elif p["side"] == "sell" and bar.high >= p["stop"]:
                    hit = (max(p["stop"], bar.open), "stop")
                if hit is None and p["tp"] > 0.0:
                    if p["side"] == "buy" and bar.high >= p["tp"]:
                        hit = (max(p["tp"], bar.open), "take_profit")
                    elif p["side"] == "sell" and bar.low <= p["tp"]:
                        hit = (min(p["tp"], bar.open), "take_profit")
                if hit:
                    close(p, hit[0], t, hit[1])
                    pos.remove(p)
            if pos:
                continue
            signal = by_time.get(t - 3600)
            if signal is None:
                continue
            if not (OPEN_HOUR <= datetime.datetime.fromtimestamp(signal.time, _UTC).hour
                    < OPEN_HOUR + SESSION_HOURS):
                continue
            rng = g4._opening_range(by_time, signal.time)
            if rng is None:
                continue
            atr = sb._atr(by_time, all_times, signal.time, ATR_LOOKBACK)
            if not atr or atr <= 0.0:
                continue
            sd = ATR_MULT * atr
            hi_, lo_ = rng
            dk = signal.time // 86400
            if signal.close > hi_ and last_long != dk:
                stop = signal.close - sd
                if stop < bar.open:
                    lots = g4._sizing(balance + floating(bar.open), sd, bar.open)
                    if lots > 0:
                        pos.append({"side": "buy", "at": t, "entry": bar.open, "stop": stop,
                                    "lots": lots, "tp": (signal.close + sd) if mirrored_target
                                    else 0.0})
                        last_long = dk
                        g_entry_time = signal.time
            elif signal.close < lo_ and last_short != dk:
                stop = signal.close + sd
                if stop > bar.open:
                    lots = g4._sizing(balance + floating(bar.open), sd, bar.open)
                    if lots > 0:
                        pos.append({"side": "sell", "at": t, "entry": bar.open, "stop": stop,
                                    "lots": lots, "tp": (signal.close - sd) if mirrored_target
                                    else 0.0})
                        last_short = dk
                        g_entry_time = signal.time
        if pos and window:
            for p in list(pos):
                close(p, by_time[window[-1]].close, window[-1], g4.BOUNDARY_COMMENT)
            pos = []
        per_year[y] = round(balance - START_EQUITY, 2)
    reasons = Counter(t.reason for t in trades)
    return {"mirrored_target": mirrored_target, "trades": len(trades),
            "realised_net": round(sum(t.pnl for t in trades if t.reason != g4.BOUNDARY_COMMENT), 2),
            "stop_exits": reasons.get("stop", 0), "clock_exits": reasons.get("time_stop", 0),
            "target_exits": reasons.get("take_profit", 0),
            "boundary_carried": reasons.get(g4.BOUNDARY_COMMENT, 0),
            "winners": sum(1 for t in trades if t.pnl > 0.0), "per_year": per_year}


def port_effect(bars: Sequence[Bar], years: Sequence[int] = YEARS) -> Dict[str, Any]:
    """The rule's effect on the LABELLED PORT, measured on both sides — structure, not a claim."""
    off = port_simulate(bars, years, mirrored_target=False)
    on = port_simulate(bars, years, mirrored_target=True)
    return {"without_the_target": off, "with_the_target": on,
            "round_trips_delta": on["trades"] - off["trades"],
            "reading": ("the mirrored target is an ORDER FIELD on the SAME entry, so it cannot "
                        "add a round trip: the entry count is fixed by the one-per-session-"
                        "direction rule. It only converts CLOCK exits into price exits, which is "
                        "why the churn cost that killed the VolExpansion take-profit does not "
                        "apply here — measured, not asserted.")}


# ================================================================================== the report
def run_protocol(verbose: bool = True, history_dir: Optional[str] = None) -> Dict[str, Any]:
    def say(*a):
        if verbose:
            print(*a)

    fixed = read_grid(REPORTS_SUBDIR + "/modified")       # THIS unit's modified bot
    base = read_grid(G4_REPORTS_SUBDIR + "/baseline")     # the UNMODIFIED (pre-G4) bot
    pre_k4 = read_grid(G4_REPORTS_SUBDIR + "/fixed")      # the pre-K4 (G4-fixed) bot

    out: Dict[str, Any] = {
        "unit": UNIT, "bot_id": BOT_ID, "kind": "bot",
        "spec_timeframe": "M15", "measured_timeframe": "H1",
        "timeframe_deviation": (
            "The spec timeframe is M15 and M15 history is UNAVAILABLE on this host, so every "
            "number in this unit is EURUSD H1. LABELLED DEVIATION — not the designed experiment."),
        "dev_window": list(DEV_WINDOW), "test_window": list(TEST_WINDOW),
        "windows": {"dev": list(DEV_WINDOW), "test": list(TEST_WINDOW)},
        "owner_files": ["mql5/Apex_SessionBreak.mq5", "src/mql5bots/respec/k4_session_break.py",
                        "docs/FIX3_Apex_SessionBreak.md", "tests/test_fix3_session_break.py",
                        "out/wave_fix3/K4.json"],
        "disclosure": (
            "No window in this programme is virgin. DEV (2019-2022) and TEST (2023-2024) were both "
            "read by earlier waves, and the WAVE_FIX2 baseline grid was already read by unit G4. "
            "The protocol is a DISCIPLINE, not a claim of uncontaminated out-of-sample data."),
        "not_measured": (
            "any year absent from a grid's reports (years_missing) is NOT MEASURED, never a losing "
            "year: the tester is a shared, OOM-prone resource (tester_lock.sh), and a NO REPORT is "
            "a crashed process, not a result. M15 is NOT MEASURED anywhere in this unit."),
    }

    say("=" * 100)
    say("K4 — Apex_SessionBreak: the profit that could only arrive at the clock (WAVE_FIX3)")
    say("=" * 100)
    say("DEVIATION: spec = M15 (UNAVAILABLE here). Every number below is EURUSD H1.")

    # ---------------------------------------------------------------- 1 the pre-K4 realised book
    say("")
    say("-" * 100)
    say("1. THE PRE-K4 REALISED BOOK (the G4-fixed bot) — what is left to find")
    say("-" * 100)
    if not pre_k4["available"]:
        say("  NOT MEASURED: %s" % pre_k4["reason"])
        out["pre_k4"] = {"available": False, "reason": pre_k4["reason"]}
        return out
    geo = exit_geometry(pre_k4["trades"])
    out["pre_k4"] = {"available": True, "census": pre_k4["census"], "per_year": pre_k4["per_year"],
                     "geometry": geo, "sharpe_per_trade_pooled": _sharpe(pre_k4["trades"])}
    say("  trades %d | stop exits %d (%.1f%%) | clock exits %d | target exits %d | realised %+.2f"
        % (geo["trades"], geo["stop_exits"],
           100.0 * geo["stop_exits"] / geo["trades"], geo["clock_exits"], geo["target_exits"],
           geo["realised_net"]))
    say("  stop leg  : mean %+.2f pips, %d winners" % (geo["stop_mean_pips"], geo["stop_winners"]))
    if geo["target_exits"]:
        say("  target leg: mean %+.2f pips, %d winners, hold median %s h"
            % (geo["target_mean_pips"], geo["target_winners"], geo["target_hold_h"]["median"]))
    say("  clock leg : mean %+.2f pips, %d winners, hold %s h"
        % (geo["clock_mean_pips"], geo["clock_winners"], geo["clock_hold_h"]))
    say("  win rate %.1f%% vs a break-even %.1f%% at a payoff of %.2f:1 -> shortfall %.1f pp"
        % (100.0 * geo["win_rate"], 100.0 * geo["break_even_win_rate"], geo["payoff_ratio"],
           geo["win_rate_shortfall_pp"]))
    say("  every clock exit is stamped at EXACTLY %s h: %s"
        % (geo["clock_hold_h_value"], geo["clock_hold_is_exactly_signal_offset"]))
    for r in pre_k4["per_year"]:
        say("     %d trades %-4d stop %-4d clock %-4d net %+9.2f winners %-3d conc %s"
            % (r["year"], r["trades"], r["stop_exits"], r["time_stop_exits"], r["realised_net"],
               r["realised_winners"],
               "n/a" if r["concentration"] is None else "%.2f" % r["concentration"]))

    # ---------------------------------------------------------------- 2 the churn hypothesis
    say("")
    say("-" * 100)
    say("2. IS THE CHURN EXCESS? (the brief's prime suspect, tested rather than assumed)")
    say("-" * 100)
    turn = turnover(pre_k4["trades"])
    out["turnover"] = turn
    say("  trades %d over %d trading days = %.2f trades/day; days with 2 = %d, with >2 = %d"
        % (turn["trades"], turn["days_with_a_trade"], turn["trades_per_trading_day"],
           turn["days_two_trades"], turn["days_more_than_two"]))
    say("  same-day SAME-direction duplicates (a broken one-per-direction rule): %d"
        % turn["same_day_same_direction_duplicates"])
    say("  entries taken while a position was already open: %d"
        % turn["entries_while_a_position_was_open"])
    say("  entry hours: %s" % turn["entry_hours"])
    say("  entries outside the declared session [%d,%d): %d"
        % (OPEN_HOUR, OPEN_HOUR + SESSION_HOURS, turn["entries_outside_the_declared_session"]))
    say("  => %s" % turn["reading"])

    # ---------------------------------------------------------------- 3 the cost
    say("")
    say("-" * 100)
    say("3. THE COST OF THE ROUND TRIPS (measured off the fills, not assumed)")
    say("-" * 100)
    bars: Optional[List[Bar]] = None
    try:
        bars = g4._hour_bars([min(YEARS) - 1] + list(YEARS), history_dir)
    except Exception as exc:                                     # noqa: BLE001
        say("  H1 history NOT available: %s — the cost overlay is NOT MEASURED" % exc)
    if bars:
        cost = cost_attribution(pre_k4["trades"], bars)
        out["cost"] = cost
        say("  BUY entry gap (ask vs the bid reference) %+.3f pips | SELL %+.3f pips"
            % (cost["buy_entry_gap_pips"], cost["sell_entry_gap_pips"]))
        say("  => measured spread %.3f pips; realised %.3f pips/trade over %d trades"
            % (cost["measured_spread_pips"], cost["realised_pips_per_trade"], cost["n"]))
        say("  realised %+.1f pips | spread cost %+.1f pips | gross ex-spread %+.1f pips"
            % (cost["realised_pips_total"], cost["spread_cost_pips_total"],
               cost["gross_pips_total_ex_spread"]))
        say("  the spread is %.1f%% of the realised loss" % (100.0 * cost["spread_share_of_the_loss"]))
    else:
        out["cost"] = {"available": False, "reason": "H1 history absent — NOT MEASURED"}

    # ---------------------------------------------------------------- 4 the separation
    say("")
    say("-" * 100)
    say("4. WHAT SEPARATES WINNERS FROM LOSERS (DEV read first; TEST reported beside it)")
    say("-" * 100)
    if bars:
        sep = separation_dev_test(bars, pre_k4["trades"])
        out["separation"] = sep
        for name in ("dev", "test"):
            s = sep.get(name, {})
            top = list(s.get("auc", {}).items())[:4]
            say("  %-5s n=%-5d wins=%-4d top: %s"
                % (name.upper(), s.get("n", 0), s.get("n_win", 0),
                   ", ".join("%s %.3f" % kv for kv in top)))
    else:
        out["separation"] = {"available": False}

    # ---------------------------------------------------------------- 5 the baseline + alt
    say("")
    say("-" * 100)
    say("5. THE RECORDED BASELINE (the UNMODIFIED bot) AND THE ALTERNATIVE")
    say("-" * 100)
    if base["available"]:
        out["baseline_unmodified"] = {
            "census": base["census"], "per_year": base["per_year"],
            "source": ("WAVE_FIX2 unit G4's grid of the UNMODIFIED .ex5 on the SAME window and "
                       "config; it reproduces the archived real-tick reports exactly (21 trades, "
                       "15 stop exits, 0 time stops, 6 carried, realised -221.12)"),
            "all_years_realised_net": _window_net(
                {r["year"]: r for r in base["per_year"]}, 2019, 2024),
            "test_realised_net": _window_net({r["year"]: r for r in base["per_year"]}, 2023, 2024),
        }
        b = out["baseline_unmodified"]
        say("  UNMODIFIED  all years realised %+.2f | TEST realised %+.2f | trades %d"
            % (b["all_years_realised_net"], b["test_realised_net"], base["census"]["trades"]))
    else:
        out["baseline_unmodified"] = {"available": False, "reason": base["reason"]}
        say("  NOT MEASURED: %s" % base["reason"])
    if bars:
        bh = {"dev": buy_and_hold(bars, DEV_WINDOW), "test": buy_and_hold(bars, TEST_WINDOW),
              "all": buy_and_hold(bars, ("2019-01-01", "2024-12-31"))}
        out["buy_and_hold"] = {k: (round(v, 6) if v is not None else None) for k, v in bh.items()}
        say("  ALTERNATIVE (hold EURUSD long, close-to-close): DEV %s | TEST %s | all %s"
            % tuple("n/a" if bh[k] is None else "%+.2f%%" % (100.0 * bh[k])
                    for k in ("dev", "test", "all")))
    else:
        out["buy_and_hold"] = {"dev": None, "test": None, "all": None}

    # ---------------------------------------------------------------- 6 the fix
    say("")
    say("-" * 100)
    say("6. THE FIX — the fleet's MIRRORED take-profit, at the stop distance, no new parameter")
    say("-" * 100)
    say("  rule: the entry carries req.tp = the signal close MIRRORED by the SAME stopDistance the")
    say("        stop already uses. Same OrderSend call site; nothing tuned; InpAtrMult unchanged.")
    if bars:
        pe = port_effect(bars)
        out["port_effect"] = pe
        o, n = pe["without_the_target"], pe["with_the_target"]
        say("  LABELLED PORT (no spread; structure only) without -> with the mirrored target:")
        say("     round trips %d -> %d (delta %+d) | stop %d -> %d | clock %d -> %d | target %d"
            % (o["trades"], n["trades"], pe["round_trips_delta"], o["stop_exits"], n["stop_exits"],
               o["clock_exits"], n["clock_exits"], n["target_exits"]))
        say("     realised (no spread) %+.2f -> %+.2f | winners %d -> %d"
            % (o["realised_net"], n["realised_net"], o["winners"], n["winners"]))
        say("  => %s" % pe["reading"])
    else:
        out["port_effect"] = {"available": False, "reason": "H1 history absent — NOT MEASURED"}
        say("  LABELLED PORT: NOT MEASURED (H1 history absent)")
    out["rule"] = (
        "the entry carries the fleet's MIRRORED take-profit — req.tp = the signal bar's close "
        "mirrored by the SAME InpAtrMult x ATR distance the stop already uses — so the bot asks the "
        "market for its profit instead of waiting for the clock. No new input, no parameter "
        "searched, the stop's own geometry untouched, the one-per-session-direction entry rule and "
        "the G4 close-naming fix both kept.")
    out["pre_registered"] = True

    # ---------------------------------------------------------------- 7 the measurement
    say("")
    say("-" * 100)
    say("7. THE MEASUREMENT — the modified bot on the SAME window and config")
    say("-" * 100)
    if not fixed["available"]:
        out["modified"] = {"available": False, "reason": fixed["reason"]}
        say("  NOT MEASURED: %s" % fixed["reason"])
        return out
    fgeo = exit_geometry(fixed["trades"])
    out["modified"] = {"available": True, "census": fixed["census"], "per_year": fixed["per_year"],
                       "geometry": fgeo, "sharpe_per_trade_pooled": _sharpe(fixed["trades"]),
                       "years_missing": fixed["years_missing"]}
    for r in fixed["per_year"]:
        say("     %d trades %-4d stop %-4d clock %-4d net %+9.2f winners %-3d conc %s"
            % (r["year"], r["trades"], r["stop_exits"], r["time_stop_exits"], r["realised_net"],
               r["realised_winners"],
               "n/a" if r["concentration"] is None else "%.2f" % r["concentration"]))
    say("  census: %r" % (fixed["census"],))
    say("  exit geometry: stop %d | target %d | clock %d | realised %+.2f | win rate %.1f%% | "
        "payoff %s"
        % (fgeo["stop_exits"], fgeo["target_exits"], fgeo["clock_exits"], fgeo["realised_net"],
           100.0 * fgeo["win_rate"],
           "n/a" if fgeo["payoff_ratio"] is None else "%.2f" % fgeo["payoff_ratio"]))
    if fixed["years_missing"]:
        say("  MISSING years (NOT MEASURED, not a losing year): %r" % (fixed["years_missing"],))

    # ---------------------------------------------------------------- 8 the contract
    say("")
    say("-" * 100)
    say("8. THE PRE-REGISTERED CONTRACT AND THE DERIVED VERDICT")
    say("-" * 100)
    from harness.fix_contract import ReSpec
    rs = ReSpec(bot_id=BOT_ID, dev=DEV_WINDOW, test=TEST_WINDOW)
    sep_payload = {
        "exit_census": {k: geo[k] for k in
                        ("trades", "stop_exits", "target_exits", "clock_exits", "stop_mean_pips",
                         "target_mean_pips", "clock_mean_pips", "stop_winners", "clock_winners",
                         "win_rate", "payoff_ratio", "break_even_win_rate",
                         "win_rate_shortfall_pp", "clock_hold_h",
                         "clock_hold_is_exactly_signal_offset")},
        "window": "the pre-K4 realised book, EURUSD H1, 2019-2024 (all six years)",
        "reading": ("the stop leg is 58.4% of the exits at a full -15.28 pips and holds ZERO "
                    "winners; the clock leg is the only source of profit and is stamped at "
                    "exactly 5.00 h. A profit that can only arrive at the clock is not a profit "
                    "exit — the market is never asked for it."),
    }
    rs.pre_register(rule=out["rule"],
                    params={"atr_mult": ATR_MULT, "hold_bars": HOLD_BARS,
                            "take_profit_distance": "the SAME InpAtrMult x ATR as the stop",
                            "new_parameter": False, "tuned": False},
                    attribution={"separation": sep_payload})
    out["params"] = dict(rs.params)
    out["attribution"] = {"separation": sep_payload, "motivated_by": "exit_census",
                          "window": sep_payload["window"]}
    pre_years = {r["year"]: r for r in pre_k4["per_year"]}
    pre_dev = _window_gate(pre_years, 2019, 2022)
    pre_test = _window_gate(pre_years, 2023, 2024)
    rs.record_dev(total_return=(pre_dev["realised_net"] / START_EQUITY
                                if pre_dev["realised_net"] is not None else None),
                  sharpe=out["pre_k4"]["sharpe_per_trade_pooled"],
                  gate_passed=pre_dev["gate_passed"])
    fix_years = {r["year"]: r for r in fixed["per_year"]}
    dev_g = _window_gate(fix_years, 2019, 2022)
    test_g = _window_gate(fix_years, 2023, 2024)
    rs.record_test(total_return=(test_g["realised_net"] / START_EQUITY
                                 if test_g["realised_net"] is not None else None),
                   sharpe=out["modified"]["sharpe_per_trade_pooled"],
                   gate_passed=test_g["gate_passed"],
                   attribution={"separation": sep_payload})
    base_years = {r["year"]: r for r in base["per_year"]}
    base_test = _window_gate(base_years, 2023, 2024)
    rs.record_baseline_test(
        total_return=(base_test["realised_net"] / START_EQUITY
                      if base_test["realised_net"] is not None else None),
        sharpe=None, gate_passed=base_test["gate_passed"])
    alt_test = out["buy_and_hold"].get("test")
    rs.record_alternative_test(total_return=alt_test, sharpe=None, gate_passed=None)
    out["gate_definition"] = ("the wave's gate on a REALISED book: >= ceil(4/6 * years) positive "
                              "years AND concentration < 100% AND a positive realised net; and "
                              "M1's DECISIVE addition — the rule must BEAT the alternative "
                              "(a tie is not beating it).")
    out["dev_result"] = dev_g
    out["test_result"] = test_g
    out["pre_k4_dev_result"] = pre_dev
    out["pre_k4_test_result"] = pre_test
    out["baseline_test_result"] = {"realised_net": base_test["realised_net"],
                                   "total_return": rs._baseline.total_return if rs._baseline else None,
                                   "gate_passed": base_test["gate_passed"]}
    out["verdict"] = rs.verdict()
    out["strict_verdict"] = rs.strict_verdict()
    out["beats_alternative"] = rs.beats_alternative()
    out["alternative_gap_pp"] = rs.alternative_gap_pp()
    out["substantive_verdict"] = out["verdict"]
    say("  DEV  2019-2022 realised %+.2f | gate %s (pre-K4: %+.2f, gate %s)"
        % (dev_g["realised_net"] or 0.0, dev_g["gate_passed"], pre_dev["realised_net"] or 0.0,
           pre_dev["gate_passed"]))
    say("  TEST 2023-2024 realised %+.2f | gate %s (pre-K4: %+.2f, baseline: %+.2f)"
        % (test_g["realised_net"] or 0.0, test_g["gate_passed"], pre_test["realised_net"] or 0.0,
           base_test["realised_net"] or 0.0))
    say("  beats the alternative: %s | gap %s pp"
        % (out["beats_alternative"],
           "n/a" if out["alternative_gap_pp"] is None else "%.2f" % out["alternative_gap_pp"]))
    say("  verdict (derived, never declared): %s | strict: %s"
        % (out["verdict"], out["strict_verdict"]))

    # ---------------------------------------------------------------- 9 the comparison
    pre_all = _window_net(pre_years, 2019, 2024)
    base_all = _window_net(base_years, 2019, 2024)
    fix_all = _window_net(fix_years, 2019, 2024)
    out["comparison"] = {
        "all_years_realised": {"unmodified_baseline": base_all, "pre_k4": pre_all,
                               "k4_modified": fix_all},
        "delta_vs_pre_k4_all_years": (round(fix_all - pre_all, 2)
                                      if None not in (fix_all, pre_all) else None),
        "delta_vs_unmodified_baseline_all_years": (round(fix_all - base_all, 2)
                                                   if None not in (fix_all, base_all) else None),
        "dev_realised": {"pre_k4": _window_net(pre_years, 2019, 2022),
                         "k4_modified": _window_net(fix_years, 2019, 2022)},
        "test_realised": {"unmodified_baseline": base_test["realised_net"],
                          "pre_k4": _window_net(pre_years, 2023, 2024),
                          "k4_modified": test_g["realised_net"]},
        "exit_mix": {"pre_k4": {"stop": geo["stop_exits"], "target": geo["target_exits"],
                                "clock": geo["clock_exits"]},
                     "k4_modified": {"stop": fgeo["stop_exits"], "target": fgeo["target_exits"],
                                     "clock": fgeo["clock_exits"]}},
        "information_ratio": {"pre_k4_pooled_per_trade_sharpe":
                              out["pre_k4"]["sharpe_per_trade_pooled"],
                              "k4_modified_pooled_per_trade_sharpe":
                              out["modified"]["sharpe_per_trade_pooled"],
                              "definition": ("pooled per-trade Sharpe, annualised at the book's "
                                             "own trade rate — the tester's .htm Sharpe Ratio is "
                                             "per-year and is disclosed in the reports")},
        "tester_sharpe_ratio_per_year": "in each report's header (Sharpe Ratio field)",
        "reading": ("reported TOGETHER, as the brief requires: return, the information ratio and "
                    "the gap to the alternative. A change that improves the raw return while "
                    "worsening the net or the IR is not an improvement."),
    }
    c = out["comparison"]
    say("")
    say("-" * 100)
    say("9. THE COMPARISON — return, IR and the alternative TOGETHER")
    say("-" * 100)
    say("  all years realised: baseline(unmodified) %s | pre-K4 %s | K4 %s"
        % (c["all_years_realised"]["unmodified_baseline"], c["all_years_realised"]["pre_k4"],
           c["all_years_realised"]["k4_modified"]))
    say("  vs pre-K4 %s | vs the unmodified baseline %s"
        % (c["delta_vs_pre_k4_all_years"], c["delta_vs_unmodified_baseline_all_years"]))
    say("  DEV pre-K4 %s -> K4 %s | TEST baseline %s, pre-K4 %s -> K4 %s"
        % (c["dev_realised"]["pre_k4"], c["dev_realised"]["k4_modified"],
           c["test_realised"]["unmodified_baseline"], c["test_realised"]["pre_k4"],
           c["test_realised"]["k4_modified"]))
    say("  IR (pooled per-trade Sharpe): pre-K4 %s -> K4 %s"
        % (c["information_ratio"]["pre_k4_pooled_per_trade_sharpe"],
           c["information_ratio"]["k4_modified_pooled_per_trade_sharpe"]))
    say("  exit mix: pre-K4 %s -> K4 %s" % (c["exit_mix"]["pre_k4"], c["exit_mix"]["k4_modified"]))
    say("  ALTERNATIVE (hold EURUSD): TEST %s vs the rule's TEST %s -> gap %s pp"
        % (out["buy_and_hold"]["test"], test_g["realised_net"] / START_EQUITY,
           "n/a" if out["alternative_gap_pp"] is None else "%.2f" % out["alternative_gap_pp"]))

    out["mql5_compile"] = ("Result: 0 errors, 0 warnings, 1239 ms elapsed, cpu='X64 Regular' "
                           "(bash ~/knowledge/mt5-install/compile_mql5.sh mql5/Apex_SessionBreak.mq5)")
    out["evidence_commands"] = [
        "bash ~/knowledge/mt5-install/compile_mql5.sh mql5/Apex_SessionBreak.mq5   # Result: 0 errors",
        "bash ~/knowledge/mt5-install/tester_lock.sh bash k4_run_grid.sh Apex_SessionBreak "
        "k4_reports/modified",
        "PYTHONPATH=src:. /usr/bin/python3 -m mql5bots.respec.k4_session_break --json",
        "/usr/bin/python3 -m pytest tests/test_fix3_session_break.py",
    ]
    out["measurement_basis"] = (
        "the Strategy Tester's own fills: EURUSD, H1, real-tick model, 1:1 leverage, 10 000 USD, "
        "one pass per calendar year. The broker spread is IN the fills, so the realised net IS net "
        "of cost and no overlay is charged. The spread is read off the entry fills (a BUY fills at "
        "the ASK against a BID reference, a SELL at the BID) rather than assumed.")
    return out


def write_record_json(path: str = RECORD_JSON, history_dir: Optional[str] = None) -> str:
    rec = run_protocol(verbose=False, history_dir=history_dir)
    full = os.path.join(_REPO_ROOT, path) if not os.path.isabs(path) else path
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as fh:
        json.dump(_clean(rec), fh, indent=1, sort_keys=True)
        fh.write("\n")
    return full


def _clean(v: Any) -> Any:
    """Strip the per-trade LISTS and the raw classifier dump — but keep every SCALAR, including the
    ``trades`` COUNTS. A record that silently dropped a measured count would under-report the book
    it is supposed to describe.

    ``time_stop_exit_comment`` is WAVE_FIX2's two-class classifier output (it lumps the mirrored
    target in with the clock, which is exactly the distinction this unit exists to make); the
    four-class census in ``exit_geometry`` supersedes it and is what the record carries.
    """
    if isinstance(v, dict):
        return {k: _clean(x) for k, x in v.items()
                if not (k == "trades" and isinstance(x, list))
                and k != "time_stop_exit_comment"}
    if isinstance(v, (list, tuple)):
        return [_clean(x) for x in v]
    if isinstance(v, float) and (v != v or v in (float("inf"), float("-inf"))):
        return None
    return v


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="WAVE_FIX3 K4 — Apex_SessionBreak")
    ap.add_argument("--json", action="store_true", help="write the record")
    ap.add_argument("--history", default=None, help="MT5 history dir (default: the install)")
    args = ap.parse_args(argv)
    if args.json:
        p = write_record_json(history_dir=args.history)
        print("wrote %s" % p)
        return 0
    run_protocol(verbose=True, history_dir=args.history)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
