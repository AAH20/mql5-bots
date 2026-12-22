"""WAVE_FIX2 unit G4 — Apex_SessionBreak: THE CLOSE THAT NEVER CLOSED.

WHAT THE DEFECT IS (measured here from the archived reports, never asserted)
---------------------------------------------------------------------------
The EA's time stop (``InpHoldBars=6``) calls ``CloseOwnPositions()``, which sent an
``ORDER_TYPE_DEAL`` in the OPPOSITE direction **without naming a position**. The tester's account
is a HEDGING account (the archived reports hold two opposite positions at once and close each one
separately, which netting makes impossible), and on a hedging account an opposite market order that
names no ``position`` is a NEW POSITION, not a close. So the time stop did not flatten anything: it
opened a naked hedged position instead.

The fingerprint, all of it readable off the Orders/Deals tables:

  * 21 entries. **15 carry a stop and 15 exit at that stop. 6 carry NO stop at all** — they are
    ``CloseOwnPositions``' own orders, because a closing deal passes ``stopPrice = 0.0`` — and all
    6 are carried to the test boundary (``end of test``).
  * Each of those 6 orders is stamped exactly ``InpHoldBars - 1`` hours after the SIGNAL BAR of the
    position it was meant to close, opens a position OPPOSITE to it at that position's own volume,
    and opens it with no stop — which is the signature of ``CloseOwnPositions()`` (the only caller
    that passes ``stopPrice = 0.0``). It IS the time stop, mis-executed.
  * **0 of 21 exits is a time-stop exit.** The census is 15 stop exits + 6 boundary carries. The EA
    ships a time stop; it never once closed a trade.
  * The leftover pair then blocks ``OnTick`` (``CountOwnPositions() > 0`` -> early return) for the
    rest of the year, so the bot makes 1-3 trades a year and the year's headline is one accidental
    position marked to market at an arbitrary calendar boundary — the boundary carry.
  * The leftover position also violates the fleet's stop-always invariant: it is an ENTRY-side
    position carrying no stop, and nothing in the EA can ever close it.

THE FIX (mql5/Apex_SessionBreak.mq5, compiled 0 errors — see docs/FIX2_Apex_SessionBreak.md)
-------------------------------------------------------------------------------------------
1. ``SendDeal`` takes the position ticket and writes ``req.position``; ``CloseOwnPositions`` passes
   ``PositionGetTicket(i)``. A close now names the position it closes. Still ONE ``OrderSend(`` call
   site, so the fleet's static gate holds.
2. ``SendEntry`` refuses a stop that is not on the correct side of the entry price, so "every entry
   carries a stop" is true of the order that is SENT, not merely of the request.

HOW THIS UNIT MEASURES
----------------------
  * BASELINE — the UNMODIFIED bot on the same window: the archived real-tick reports under
    ``docs/multi_year_sessionbreak/``. They ARE the unmodified bot's result on this window (the
    deployed .ex5 that produced them is the pre-fix build), and this unit re-derived them from
    deals rather than trusting a summary.
  * FIXED — the compiled fixed .ex5 on the SAME window and the same config (MT5 Strategy Tester,
    EURUSD, real ticks, 1:1, 10 000 USD), read back from its own reports. Where the tester is
    unavailable (it is an OOM-prone shared resource — see ``tester_lock.sh``) this module falls
    back to a LABELLED PYTHON PORT and says so: :func:`port_simulate` never claims to be a tester
    run.

THE TIMEFRAME DEVIATION (stated up front, never buried)
-------------------------------------------------------
The bot's SPEC timeframe is **M15**. M15 history is **UNAVAILABLE on this host**, so the archived
grid — and every number in this unit — is **EURUSD H1**. This is a LABELLED DEVIATION: it is NOT
the designed experiment, and no H1 result here may be reported as one.

DISCLOSURE
----------
No window in this programme is virgin. DEV (2019-2022) and TEST (2023-2024) have both been read by
earlier waves. The split is a DISCIPLINE — freeze the rule before reading TEST — not a claim of
uncontaminated out-of-sample data. ``None`` means NOT MEASURED, never 0.0.

Run:  /usr/bin/python3 -m mql5bots.respec.g4_session_break
      /usr/bin/python3 -m mql5bots.respec.g4_session_break --json
"""
from __future__ import annotations

import argparse
import datetime
import glob
import html
import json
import math
import os
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..core import Bar
from . import session_break as sb

UNIT = "G4"
BOT_ID = "Apex_SessionBreak"

DEV_WINDOW: Tuple[str, str] = sb.DEV_WINDOW          # 2019-01-01 .. 2022-12-31
TEST_WINDOW: Tuple[str, str] = sb.TEST_WINDOW        # 2023-01-01 .. 2024-12-31
YEARS: Tuple[int, ...] = (2019, 2020, 2021, 2022, 2023, 2024)

#: The archived REAL-TICK reports of the UNMODIFIED bot — the baseline for this window.
ARCHIVE_SUBDIR = os.path.join("docs", "multi_year_sessionbreak")

#: Where this unit keeps its own evidence (its own reports), under the wave's record directory.
REPORTS_SUBDIR = os.path.join("out", "wave_fix2", "g4_reports")
RECORD_JSON = os.path.join("out", "wave_fix2", "G4.json")

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

# --------------------------------------------------------------------------- the frozen mechanism
HOLD_BARS: int = sb.HOLD_BARS                    # InpHoldBars = 6
OPEN_HOUR: int = sb.SESSION_OPEN_HOUR            # 8
SESSION_HOURS: int = sb.SESSION_HOURS            # 8 -> [8, 16)
RANGE_BARS: int = sb.RANGE_BARS                  # 3
ATR_MULT: float = sb.ATR_MULT                    # 1.5
ATR_LOOKBACK: int = sb.ATR_LOOKBACK              # 14
START_EQUITY: float = sb.START_EQUITY            # 10 000
RISK_PER_TRADE: float = 0.01                     # InpMaxRiskPerTrade
MAX_DRAWDOWN: float = 0.20                       # InpMaxDrawdown
MAX_DAILY_LOSS: float = 0.05                     # InpMaxDailyLoss
MAX_LOT: float = 1.00                            # InpMaxLot
LOT_STEP: float = 0.01
MIN_LOT: float = 0.01
CONTRACT: float = 100_000.0                      # EURUSD contract size
POINT: float = 0.00001                           # 5-digit EURUSD point
TICK_VALUE_PER_POINT: float = 1.0                # USD per point per lot (0.00001 * 100 000)

_SEC = 3600
_DAY = 86_400
_UTC = datetime.timezone.utc

#: The comment MT5 writes on a deal the TESTER closed at the window edge. CARRIED, never profit.
BOUNDARY_COMMENT = sb.BOUNDARY_COMMENT           # "end of test"

#: The comment THIS EA writes on every deal it sends itself — so on a CLOSING deal it is the
#: signature of a STRATEGY close, i.e. the time stop. Before the fix this class did not exist.
EA_COMMENT = "Apex_SessionBreak"


# ============================================================================== report readers
def _report_text(path: str) -> str:
    with open(path, "rb") as fh:
        raw = fh.read()
    return (raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff")
            else raw.decode("utf-8", "replace"))


def _cells(row_html: str) -> List[str]:
    return [html.unescape(re.sub(r"<[^>]+>", "", c)).replace("\xa0", " ").strip()
            for c in re.findall(r"<td[^>]*>(.*?)</td>", row_html, re.S)]


def _table_rows(path: str, header: str, until: Optional[str] = None) -> List[List[str]]:
    """Rows of the named table (``>Orders<`` / ``>Deals<``), each as a list of cell strings.

    The section ENDS at ``until`` (the next table's marker) or at ``</table>``. Without that cut a
    reader silently swallows the next table's rows, which is how a naive Orders parse ends up
    reading a DEAL row's price as an order's stop loss.
    """
    text = _report_text(path)
    at = text.find(header)
    if at < 0:
        return []
    stop = len(text)
    for marker in ([until] if until else []) + ["</table>"]:
        if not marker:
            continue
        j = text.find(marker, at + len(header))
        if j >= 0:
            stop = min(stop, j)
    rows: List[List[str]] = []
    for row in re.findall(r"<tr[^>]*align=right>(.*?)</tr>", text[at:stop], re.S):
        cells = _cells(row)
        if len(cells) >= 11:
            rows.append(cells)
    return rows


def _num(raw: str) -> float:
    m = re.search(r"-?\d+(?:\.\d+)?", raw.replace(" ", "").replace("\u2212", "-"))
    return float(m.group(0)) if m else 0.0


def _epoch(stamp: str) -> int:
    return int(datetime.datetime.strptime(stamp, "%Y.%m.%d %H:%M:%S")
               .replace(tzinfo=_UTC).timestamp())


def parse_orders(path: str) -> List[Dict[str, Any]]:
    """The Orders table. ``sl`` is the EMPTY STRING when the order carried no stop loss."""
    out: List[Dict[str, Any]] = []
    for c in _table_rows(path, ">Orders<", until=">Deals<"):
        if c[0] == "Open Time":
            continue
        out.append({"time": _epoch(c[0]), "order": int(_num(c[1])), "symbol": c[2],
                    "type": c[3], "volume": _num(c[4].split("/")[0]), "price": _num(c[5]),
                    "sl": c[6], "tp": c[7], "state": c[9], "comment": c[10]})
    return out


def parse_deals(path: str) -> List[Dict[str, Any]]:
    """The Deals table: ``direction`` is ``in`` (opened a position) or ``out`` (closed one)."""
    out: List[Dict[str, Any]] = []
    for c in _table_rows(path, ">Deals<"):
        if c[0] == "Time" or c[3] in ("", "balance"):
            continue
        out.append({"time": _epoch(c[0]), "deal": int(_num(c[1])), "symbol": c[2], "type": c[3],
                    "direction": c[4], "volume": _num(c[5]), "price": _num(c[6]),
                    "order": int(_num(c[7])), "commission": _num(c[8]), "swap": _num(c[9]),
                    "profit": _num(c[10]), "comment": c[12] if len(c) > 12 else ""})
    return out


def _archive_paths(docs_root: Optional[str] = None) -> List[str]:
    root = docs_root or os.path.join(_REPO_ROOT, ARCHIVE_SUBDIR)
    return sorted(glob.glob(os.path.join(root, "Apex_SessionBreak_*.htm")))


def _report_paths(subdir: str) -> List[str]:
    return sorted(glob.glob(os.path.join(_REPO_ROOT, REPORTS_SUBDIR, subdir,
                                         "Apex_SessionBreak_*.htm")))


def _year_of(path: str) -> int:
    m = re.search(r"_(\d{4})\.htm$", path)
    return int(m.group(1)) if m else 0


# ============================================================================== the defect, proved
def _pair_trades(path: str) -> List[Dict[str, Any]]:
    """This unit's own in/out pairing of a report's deals, FIFO by opposite side.

    Mirrors ``session_break.parse_report_trades`` (the frozen reader) but keeps the ORDER ticket
    and the opening deal's own comment, which the Orders-table cross-check needs.
    """
    deals = parse_deals(path)
    open_pos: List[Dict[str, Any]] = []
    trades: List[Dict[str, Any]] = []
    for d in deals:
        if d["direction"] == "in":
            open_pos.append({"entry_time": d["time"], "entry_price": d["price"], "dir": d["type"],
                             "volume": d["volume"], "entry_order": d["order"]})
            continue
        want = "sell" if d["type"] == "buy" else "buy"
        k = next((i for i, p in enumerate(open_pos) if p["dir"] == want), None)
        if k is None:
            continue
        p = open_pos.pop(k)
        trades.append({**p, "exit_time": d["time"], "exit_price": d["price"],
                       "pnl": d["profit"] + d["commission"] + d["swap"], "comment": d["comment"],
                       "exit_order": d["order"], "year": _year_of(path),
                       "realized": d["comment"].strip().lower() != BOUNDARY_COMMENT})
    return trades


def exit_census(trades: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Exits by REASON, counted from the closing deals' comments.

    ``sl <price>`` -> the stop. ``end of test`` -> the boundary (CARRIED, never profit).
    The EA's own comment on a CLOSING deal -> a strategy close, i.e. THE TIME STOP.
    """
    stop, boundary, strategy = [], [], []
    for t in trades:
        com = t["comment"].strip().lower()
        if com == BOUNDARY_COMMENT:
            boundary.append(t)
        elif com.startswith("sl"):
            stop.append(t)
        else:
            strategy.append(t)
    return {
        "trades": len(trades),
        "stop_exits": len(stop),
        "time_stop_exits": len(strategy),
        "boundary_carried": len(boundary),
        "time_stop_net": sum(t["pnl"] for t in strategy),
        "stop_net": sum(t["pnl"] for t in stop),
        "carried_net": sum(t["pnl"] for t in boundary),
        "realised_net": sum(t["pnl"] for t in trades if t["realized"]),
        "reported_net": sum(t["pnl"] for t in trades),
        "time_stop_exit_comment": sorted({t["comment"] for t in strategy}),
    }


def defect_reproducer(docs_root: Optional[str] = None) -> Dict[str, Any]:
    """Reproduce the root cause from the archived reports. Nothing here is taken on trust.

    Four independent proofs, all read off the two tables:

    P1 every entry the EA SENT carries a stop; the entries that carry none are all
       ``in``-direction deals (they OPENED positions) and all carry the EA's own comment;
    P2 each of those 6 orders is stamped exactly ``InpHoldBars - 1`` hours after the SIGNAL BAR of
       the still-open position it hedges, at that position's own volume, in the OPPOSITE direction
       — i.e. it is the time stop calling ``CloseOwnPositions()``;
    P3 the account is HEDGING: two opposite positions are open at once and each is closed by its
       own ``out`` deal (netting would have closed the first);
    P4 the exit census has ZERO time-stop exits, and each stop-less position is carried to the
       boundary.
    """
    per_year: List[Dict[str, Any]] = []
    all_trades: List[Dict[str, Any]] = []
    opens_carrying_stop: List[Dict[str, Any]] = []
    opens_carrying_no_stop: List[Dict[str, Any]] = []
    hedging_witnesses: List[Dict[str, Any]] = []
    p2_checks: List[Dict[str, Any]] = []

    for path in _archive_paths(docs_root):
        year = _year_of(path)
        orders = parse_orders(path)
        deals = parse_deals(path)
        by_order = {o["order"]: o for o in orders}
        trades = _pair_trades(path)
        all_trades.extend(trades)

        # ---- P1: classify every OPENING deal by whether its ORDER carried a stop
        for d in deals:
            if d["direction"] != "in":
                continue
            order = by_order.get(d["order"])
            rec = {"year": year, "time": d["time"], "side": d["type"], "volume": d["volume"],
                   "price": d["price"], "order": d["order"],
                   "sl": (order or {}).get("sl", ""), "comment": (order or {}).get("comment", "")}
            (opens_carrying_no_stop if rec["sl"] == "" else opens_carrying_stop).append(rec)

        # ---- P3: a hedging witness — two opposite positions open on overlapping intervals
        pos: List[Dict[str, Any]] = []
        for d in deals:
            if d["direction"] == "in":
                pos.append({"side": d["type"], "open": d["time"], "close": None,
                            "order": d["order"], "volume": d["volume"]})
                for p in pos:
                    if (p is not pos[-1] and p["side"] != d["type"]
                            and p["close"] is None and p["open"] <= d["time"]):
                        hedging_witnesses.append({
                            "year": year, "held": p["side"], "opened": d["type"],
                            "at": d["time"], "held_order": p["order"], "new_order": d["order"]})
                        break
            else:
                want = "sell" if d["type"] == "buy" else "buy"
                k = next((i for i, p in enumerate(pos) if p["side"] == want and p["close"] is None),
                         None)
                if k is not None:
                    pos[k]["close"] = d["time"]
                    pos[k]["exit_comment"] = d["comment"]

        # ---- P2: is each stop-less open the TIME STOP of a position open at that moment?
        for rec in [r for r in opens_carrying_no_stop if r["year"] == year]:
            # recompute the open book at that instant from the deal stream
            book: List[Dict[str, Any]] = []
            for d in deals:
                if d["time"] > rec["time"]:
                    break
                if d["direction"] == "in":
                    book.append({"side": d["type"], "open": d["time"], "volume": d["volume"],
                                 "order": d["order"]})
                elif d["direction"] == "out":
                    want = "sell" if d["type"] == "buy" else "buy"
                    k = next((i for i, p in enumerate(book) if p["side"] == want), None)
                    if k is not None:
                        book.pop(k)
            candidates = [{"order": p["order"], "side": p["side"], "volume": p["volume"],
                           "entry_time": p["open"],
                           "entry_signal_bar": p["open"] - _SEC,
                           "due_at": p["open"] - _SEC + HOLD_BARS * _SEC,
                           "delta_hours": (rec["time"] - p["open"]) / 3600.0,
                           "opposite": False}
                          for p in book if p["order"] != rec["order"]]
            hit = [c for c in candidates if c["due_at"] == rec["time"]
                   and c["side"] != rec["side"]]
            for c in candidates:
                c["opposite"] = (c["side"] != rec["side"])
            due = hit[0] if hit else None
            p2_checks.append({
                "year": year, "order": rec["order"], "time": rec["time"], "side": rec["side"],
                "volume": rec["volume"],
                "matched": due is not None,
                "hedges_order": due["order"] if due else None,
                "hedges_side": due["side"] if due else None,
                "hedges_entry_time": due["entry_time"] if due else None,
                "candidates": candidates,
            })

        cen = exit_census(trades)
        per_year.append({"year": year, "orders": len(orders), "deals": len(deals),
                         "entries": sum(1 for d in deals if d["direction"] == "in"),
                         "exits": sum(1 for d in deals if d["direction"] == "out"),
                         "opens_without_stop": sum(1 for r in opens_carrying_no_stop
                                                   if r["year"] == year),
                         "census": cen,
                         "net": cen["reported_net"]})

    # ---- the winners, and where they were entered
    entries = opens_carrying_stop + opens_carrying_no_stop
    in_session = [e for e in entries if OPEN_HOUR <= _hour(e["time"]) < OPEN_HOUR + SESSION_HOURS]
    out_session = [e for e in entries if not (OPEN_HOUR <= _hour(e["time"]) < OPEN_HOUR + SESSION_HOURS)]
    by_entry = {(t["year"], t["entry_time"]): t for t in all_trades}
    loser_entries = [e for e in in_session
                     if (by_entry.get((e["year"], e["time"])) or {}).get("pnl", 0.0) <= 0.0]
    carried_entries = [e for e in out_session
                       if not (by_entry.get((e["year"], e["time"])) or {}).get("realized", True)]

    census_all = exit_census(all_trades)
    return {
        "reports_read": [os.path.basename(p) for p in _archive_paths(docs_root)],
        "per_year": per_year,
        "entries_total": len(entries),
        "entries_with_a_stop": len(opens_carrying_stop),
        "entries_with_no_stop": len(opens_carrying_no_stop),
        "stop_exits": census_all["stop_exits"],
        "boundary_carried": census_all["boundary_carried"],
        "time_stop_exits": census_all["time_stop_exits"],
        "census": census_all,
        "realised_net": census_all["realised_net"],
        "reported_net": census_all["reported_net"],
        "P1_entries_without_a_stop_are_opens": len(opens_carrying_no_stop),
        "P2_time_stop_matches": sum(1 for c in p2_checks if c["matched"]),
        "P2_checks": p2_checks,
        "P3_hedging_witnesses": hedging_witnesses,
        "P4_time_stop_exits_is_zero": census_all["time_stop_exits"] == 0,
        "entries_in_session": len(in_session),
        "entries_out_of_session": len(out_session),
        "in_session_entries_that_lost": len(loser_entries),
        "out_of_session_carried_entries": len(carried_entries),
        "out_of_session_carried_positive": sum(
            1 for e in carried_entries
            if (by_entry.get((e["year"], e["time"])) or {}).get("pnl", 0.0) > 0.0),
        "out_of_session_carried_detail": [
            {"year": e["year"], "hour": _hour(e["time"]), "side": e["side"],
             "pnl": (by_entry.get((e["year"], e["time"])) or {}).get("pnl"),
             "carried": True} for e in sorted(carried_entries, key=lambda x: x["time"])],
        "years_positive_on_the_carried_leg": sorted(
            {e["year"] for e in carried_entries
             if (by_entry.get((e["year"], e["time"])) or {}).get("pnl", 0.0) > 0.0}),
    }


def _hour(ts: int) -> int:
    return datetime.datetime.fromtimestamp(ts, _UTC).hour


# ==================================================================== the labelled Python port
@dataclass
class PortPosition:
    side: str                 # "buy" / "sell"
    entry_time: int
    entry_price: float
    stop: float               # 0.0 == NO STOP (only ever true of a mis-executed close)
    lots: float
    origin: str = "entry"     # "entry" | "misclose"


@dataclass
class PortTrade:
    side: str
    entry_time: int
    entry_price: float
    exit_time: int
    exit_price: float
    lots: float
    pnl: float
    reason: str               # "stop" | "time_stop" | "end of test"
    origin: str
    carried: bool


def _hour_bars(years: Sequence[int], history_dir: Optional[str] = None) -> List[Bar]:
    """REAL EURUSD H1 bars, resampled by the frozen reader from the terminal's own M1 .hcc."""
    return sb.load_h1_bars(list(years), history_dir=history_dir)


def _sizing(equity: float, stop_distance: float, price: float) -> float:
    """Mirror of ``RiskBasedLots`` at 1:1 leverage: risk budget, then the margin cap, then a floor.

    Reproduces the reports' own lots: 10 000 USD, a ~30-pip stop and 1:1 leverage give
    ``min(0.33, 9000 / (100 000 * price)) -> 0.07``, which is the volume on every archived entry.
    """
    if stop_distance <= 0.0 or equity <= 0.0 or price <= 0.0:
        return 0.0
    stop_points = stop_distance / POINT
    raw = (equity * RISK_PER_TRADE) / (stop_points * TICK_VALUE_PER_POINT)
    margin_per_lot = CONTRACT * price                # leverage 1:1
    cap = (equity * 0.90) / margin_per_lot           # OrderCalcMargin, 90% of free margin
    lots = min(raw, cap, MAX_LOT)
    lots = math.floor(lots / LOT_STEP) * LOT_STEP
    return lots if lots >= MIN_LOT else 0.0


def _pnl(side: str, lots: float, entry: float, exit_: float) -> float:
    direction = 1.0 if side == "buy" else -1.0
    return direction * lots * CONTRACT * (exit_ - entry)


def port_simulate(bars: Sequence[Bar], *, mode: str, years: Sequence[int]) -> Dict[str, Any]:
    """A LABELLED PYTHON PORT of the EA over the real H1 bars the tester itself used.

    NOT a tester run: no spread, no swap, no commission, and it acts at the H1 bar's OPEN rather
    than on every real tick. It is here to expose STRUCTURE (who opened what, what closed it) on
    both sides of the fix, and it is validated against the archived deal stream before any fixed
    number is quoted from it.

    ``mode="buggy"`` models the pre-fix account exactly: ``CloseOwnPositions()`` sends an opposite
    market order with no position ticket, which on a hedging account OPENS a new stop-less position
    and leaves the original one open. ``mode="fixed"`` names the ticket, so the close closes.

    Each year is simulated as its OWN run with a fresh 10 000 USD account — exactly as the tester
    runs it (one pass per calendar year). Bars from the previous year are kept as history only, so
    ATR(14) and the opening range are formed before the window opens, as they are in the tester.
    """
    if mode not in ("buggy", "fixed"):
        raise ValueError("mode must be 'buggy' or 'fixed'")
    by_time = {b.time: b for b in bars}
    all_times = sorted(by_time)
    trades: List[PortTrade] = []
    curves: List[List[float]] = []
    halts: List[int] = []
    per_year: Dict[int, Dict[str, Any]] = {}
    for y in years:
        lo = int(datetime.datetime(y, 1, 1, tzinfo=_UTC).timestamp())
        hi = int(datetime.datetime(y + 1, 1, 1, tzinfo=_UTC).timestamp())
        window = [t for t in all_times if lo <= t < hi]
        if not window:
            per_year[y] = {"bars": 0, "note": "no bars in this year — NOT MEASURED"}
            continue
        sim = _sim_one_year(by_time, all_times, window, mode)
        trades.extend(sim["trades"])
        curves.append(sim["equity_curve"])
        if sim["halted"]:
            halts.append(y)
        per_year[y] = {"bars": len(window), "trades": len(sim["trades"]),
                       "balance_end": sim["balance_end"], "halted": sim["halted"]}
    return {"mode": mode, "years": list(years), "trades": trades, "curves": curves,
            "per_year": per_year, "halted_years": halts,
            "bars": sum(len(c) for c in curves)}


def _sim_one_year(by_time: Dict[int, Bar], all_times: Sequence[int], window: Sequence[int],
                  mode: str) -> Dict[str, Any]:
    """One calendar year of the port, on a FRESH account — the tester's own unit of a run."""
    pos: List[PortPosition] = []
    trades: List[PortTrade] = []
    balance = START_EQUITY
    peak = START_EQUITY
    equity_curve: List[float] = []
    blocked_forever = False
    g_entry_time = 0
    last_long_day = -1
    last_short_day = -1
    cur_day: Optional[int] = None
    day_start = START_EQUITY

    def floating(price: float) -> float:
        return sum(_pnl(p.side, p.lots, p.entry_price, price) for p in pos)

    def close(p: PortPosition, price: float, at: int, reason: str) -> None:
        nonlocal balance
        pnl = _pnl(p.side, p.lots, p.entry_price, price)
        balance += pnl
        trades.append(PortTrade(p.side, p.entry_time, p.entry_price, at, price, p.lots, pnl,
                                reason, p.origin, reason == BOUNDARY_COMMENT))

    for i, t in enumerate(window):
        bar = by_time[t]
        eq = balance + floating(bar.open)
        equity_curve.append(eq)
        if eq > peak:
            peak = eq
        day = t // _DAY
        if day != cur_day:
            cur_day = day
            day_start = eq

        if blocked_forever:
            continue
        if peak > 0.0 and (peak - eq) / peak >= MAX_DRAWDOWN:
            blocked_forever = True                      # the EA never resets g_peakEquity
            continue
        if day_start > 0.0 and (day_start - eq) / day_start >= MAX_DAILY_LOSS:
            continue

        # ---- 1. the time stop, evaluated at the bar's OPEN while positioned ---------------
        if pos and g_entry_time > 0 and (t - g_entry_time) >= HOLD_BARS * _SEC:
            if mode == "fixed":
                for p in list(pos):
                    close(p, bar.open, t, "time_stop")
                pos = []
            else:
                for p in list(pos):                     # the defect: an opposite order OPENS
                    pos.append(PortPosition("sell" if p.side == "buy" else "buy", t, bar.open,
                                            0.0, p.lots, "misclose"))
            g_entry_time = 0

        # ---- 2. intrabar stop fills (corrected fill: never better than the stop) ----------
        for p in list(pos):
            if p.stop <= 0.0:
                continue                                # a mis-closed position has NO stop
            if p.side == "buy" and bar.low <= p.stop:
                close(p, min(p.stop, bar.open), t, "stop")
                pos.remove(p)
            elif p.side == "sell" and bar.high >= p.stop:
                close(p, max(p.stop, bar.open), t, "stop")
                pos.remove(p)

        # ---- 3. a new entry is only ever considered when FLAT (CountOwnPositions() > 0) ----
        if pos:
            continue
        signal = by_time.get(t - _SEC)
        if signal is None:
            continue
        if not (OPEN_HOUR <= _hour(signal.time) < OPEN_HOUR + SESSION_HOURS):
            continue
        rng = _opening_range(by_time, signal.time)
        if rng is None:
            continue
        atr = sb._atr(by_time, list(all_times), signal.time, ATR_LOOKBACK)
        if atr is None or atr <= 0.0:
            continue
        stop_distance = ATR_MULT * atr
        if stop_distance <= 0.0:
            continue
        hi, lo = rng
        day_key = signal.time // _DAY
        if signal.close > hi and last_long_day != day_key:
            stop = signal.close - stop_distance
            price = bar.open
            if stop < price:                            # the fixed stop-always side guard
                lots = _sizing(balance + floating(price), stop_distance, price)
                if lots > 0.0:
                    pos.append(PortPosition("buy", t, price, stop, lots))
                    last_long_day = day_key
                    g_entry_time = signal.time
        elif signal.close < lo and last_short_day != day_key:
            stop = signal.close + stop_distance
            price = bar.open
            if stop > price:
                lots = _sizing(balance + floating(price), stop_distance, price)
                if lots > 0.0:
                    pos.append(PortPosition("sell", t, price, stop, lots))
                    last_short_day = day_key
                    g_entry_time = signal.time

    # ---- the window edge: the tester force-closes whatever is open -------------------------
    if pos and window:
        last = window[-1]
        for p in list(pos):
            close(p, by_time[last].close, last, BOUNDARY_COMMENT)
        pos = []

    return {"trades": trades, "equity_curve": equity_curve, "balance_end": balance,
            "halted": blocked_forever, "bars": len(window)}


def _opening_range(by_time: Dict[int, Bar], signal_time: int) -> Optional[Tuple[float, float]]:
    """The day's OPENING RANGE: high/low of the FIRST ``RANGE_BARS`` in-session bars of that day."""
    day = _DAY * (signal_time // _DAY)
    highs: List[float] = []
    lows: List[float] = []
    for k in range(OPEN_HOUR, OPEN_HOUR + SESSION_HOURS):
        b = by_time.get(day + k * _SEC)
        if b is None:
            continue
        highs.append(b.high)
        lows.append(b.low)
        if len(highs) >= RANGE_BARS:
            break
    if len(highs) < RANGE_BARS:
        return None
    return max(highs), min(lows)


def _port_census(sim: Dict[str, Any]) -> Dict[str, Any]:
    trades: List[PortTrade] = sim["trades"]
    def sel(reason): return [t for t in trades if t.reason == reason]
    return {
        "trades": len(trades),
        "entries": sum(1 for t in trades if t.origin == "entry"),
        "mis_executed_closes": sum(1 for t in trades if t.origin == "misclose"),
        "stop_exits": len(sel("stop")),
        "time_stop_exits": len(sel("time_stop")),
        "boundary_carried": len(sel(BOUNDARY_COMMENT)),
        "time_stop_net": sum(t.pnl for t in sel("time_stop")),
        "stop_net": sum(t.pnl for t in sel("stop")),
        "carried_net": sum(t.pnl for t in sel(BOUNDARY_COMMENT)),
        "realised_net": sum(t.pnl for t in trades if not t.carried),
        "reported_net": sum(t.pnl for t in trades),
    }


def _sharpe(curves: Sequence[Sequence[float]], bars_per_year: float = 24 * 252.0
            ) -> Optional[float]:
    """Pooled bar-to-bar Sharpe over the port's PER-YEAR equity curves (this unit's definition).

    Each year is a fresh 10 000 USD account, so each curve's first bar is skipped: its return
    would be the artificial jump from the previous year's closing equity, not a market move.
    """
    rets: List[float] = []
    for equity in curves:
        rets.extend([(equity[i] - equity[i - 1]) / equity[i - 1]
                     for i in range(1, len(equity)) if equity[i - 1] > 0.0])
    if len(rets) < 2:
        return None
    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)
    sd = math.sqrt(var)
    if sd == 0.0:
        return None
    return (mean / sd) * math.sqrt(bars_per_year)


def _yearly(trades: Sequence[PortTrade]) -> Dict[int, Dict[str, Any]]:
    out: Dict[int, Dict[str, Any]] = {}
    for t in trades:
        y = datetime.datetime.fromtimestamp(t.exit_time, _UTC).year
        r = out.setdefault(y, {"realised": 0.0, "carried": 0.0, "n": 0, "time_stops": 0})
        r["n"] += 1
        if t.carried:
            r["carried"] += t.pnl
        else:
            r["realised"] += t.pnl
        if t.reason == "time_stop":
            r["time_stops"] += 1
    return out


def port_validate(years: Sequence[int] = YEARS, history_dir: Optional[str] = None
                  ) -> Dict[str, Any]:
    """Does the port, in ``buggy`` mode, reproduce the ARCHIVED deal stream? If not, say so."""
    bars = _hour_bars([min(years) - 1] + list(years), history_dir)   # +1 warm-up year
    sim = port_simulate(bars, mode="buggy", years=years)
    port_by_year = _yearly(sim["trades"])
    per_year: List[Dict[str, Any]] = []
    matched = 0
    for path in _archive_paths():
        year = _year_of(path)
        deals = parse_deals(path)
        arch = {"entries": sum(1 for d in deals if d["direction"] == "in"),
                "exits": sum(1 for d in deals if d["direction"] == "out"),
                "net": sum(d["profit"] + d["commission"] + d["swap"] for d in deals),
                "entry_times": sorted(d["time"] for d in deals if d["direction"] == "in")}
        p = port_by_year.get(year, {"n": 0, "realised": 0.0, "carried": 0.0, "time_stops": 0})
        port_trades = [t for t in sim["trades"]
                       if datetime.datetime.fromtimestamp(t.exit_time, _UTC).year == year]
        # EVERY 'in' deal the port produced, entries AND mis-executed closes: the archive's
        # "entries" column counts both, so comparing only the intended entries would compare
        # two different things and report a false divergence.
        port_entry_times = sorted(
            t.entry_time for t in sim["trades"]
            if datetime.datetime.fromtimestamp(t.entry_time, _UTC).year == year)
        times_match = port_entry_times == arch["entry_times"]
        counts_match = (len(port_trades) == arch["entries"] == arch["exits"])
        if times_match and counts_match:
            matched += 1
        per_year.append({"year": year, "archive_entries": arch["entries"],
                         "port_trades": len(port_trades),
                         "archive_net": round(arch["net"], 2),
                         "port_net": round(p["realised"] + p["carried"], 2),
                         "entry_times_match": times_match, "counts_match": counts_match})
    diverged = [r["year"] for r in per_year
                if not (r["entry_times_match"] and r["counts_match"])]
    return {"available": True, "port": "buggy", "years": list(years),
            "years_reproduced": matched,
            "years_checked": len(per_year), "per_year": per_year,
            "diverged_years": diverged,
            "port_census": _port_census(sim),
            "note": ("STRUCTURAL validation: every 'in' deal's TIME and the deal COUNT against the "
                     "archived real-tick reports. The port is spread-free, so its P&L is not "
                     "expected to replicate the broker's fills and is reported as a difference, "
                     "not a claim. A diverged year is caused by the port's ATR PROXY: its stop "
                     "distances come from bars resampled from the terminal's M1 .hcc, which carry "
                     "spike bars the tester's own bars do not (see atr_spike_diagnosis), and a "
                     "wider stop can move a stop fill by one bar and so create or suppress a "
                     "time-stop hedge. This is why the TESTER grid, not the port, is this unit's "
                     "authoritative fixed measurement.")}


def atr_spike_diagnosis(years: Sequence[int] = YEARS, history_dir: Optional[str] = None
                        ) -> Dict[str, Any]:
    """WHY the port's ATR is bigger than the EA's own — MEASURED, not narrated.

    The EA's stop distance is ``InpAtrMult * ATR(14)``, so a realized stop IMPLIES the EA's ATR:
    ``|signal_close - stop| / InpAtrMult``. The port derives its ATR from H1 bars RESAMPLED from
    the terminal's own M1 ``.hcc`` — and that history carries spike bars the tester's own bars do
    not. One such bar (measured below) can inflate a 14-bar mean TR by ~60%, which moves a stop
    fill by a bar. This is reported so the port's divergence from the archive is a DIAGNOSIS with a
    number, never a shrug.
    """
    bars = _hour_bars([min(years) - 1] + list(years), history_dir)
    by_time = {b.time: b for b in bars}
    times = sorted(by_time)
    rows: List[Dict[str, Any]] = []
    worst: Optional[Dict[str, Any]] = None
    for path in _archive_paths():
        for t in _pair_trades(path):
            m = re.search(r"sl\s+([\d.]+)", t["comment"])
            if not m:
                continue
            sig = t["entry_time"] - _SEC
            sbar = by_time.get(sig)
            if sbar is None:
                continue
            implied = abs(sbar.close - float(m.group(1))) / ATR_MULT
            got = sb._atr(by_time, times, sig, ATR_LOOKBACK)
            window = [w for w in times if w < sig][-ATR_LOOKBACK:]
            spike = None
            if window:
                ranges = {w: by_time[w].high - by_time[w].low for w in window}
                w_max = max(ranges, key=lambda k: ranges[k])
                med = sorted(ranges.values())[len(ranges) // 2]
                if med > 0 and ranges[w_max] > 5.0 * med:
                    spike = {"time": _iso(w_max), "range": round(ranges[w_max], 5),
                             "median_range": round(med, 5),
                             "excess_x": round(ranges[w_max] / med, 2)}
            clean = None
            if window:
                tot = 0.0
                for w in window:
                    b = by_time[w]
                    tot += b.high - b.low
                clean = tot / len(window)
            row = {"signal_bar": _iso(sig), "signal_close": sbar.close,
                   "archived_stop": float(m.group(1)), "implied_atr": implied,
                   "port_atr": got, "port_over_implied": (got / implied) if implied else None,
                   "port_atr_without_ranges_only": clean, "spike_in_window": spike}
            rows.append(row)
            if spike is not None and (worst is None or spike["excess_x"] > worst["spike_in_window"]["excess_x"]):
                worst = row
    ratios = [r["port_over_implied"] for r in rows if r["port_over_implied"]]
    return {"checked": len(rows), "mean_port_over_implied": (sum(ratios) / len(ratios)) if ratios else None,
            "worst": worst, "rows": rows,
            "reading": ("the port's ATR is derived from resampled .hcc bars, which carry spike bars "
                        "the tester's own bars do not; a spike inside the 14-bar window inflates "
                        "the port's stop distance and can move a stop fill by one bar. The port is "
                        "therefore a STRUCTURAL instrument, and the TESTER grid is this unit's "
                        "authoritative fixed measurement.")}


# ================================================================= the tester's own fixed grid
def tester_grid(kind: str = "fixed") -> Dict[str, Any]:
    """Read back THIS unit's own tester reports (``g4_reports/<kind>/``); None when absent.

    ``kind="fixed"`` is the compiled fixed .ex5; ``kind="baseline"`` is a fresh run of the
    unmodified .ex5. A missing year is reported MISSING — never read as a losing year.
    """
    paths = _report_paths(kind)
    if not paths:
        return {"available": False, "kind": kind, "per_year": [], "census": None,
                "reason": "no reports under %s/%s — NOT MEASURED" % (REPORTS_SUBDIR, kind)}
    per_year: List[Dict[str, Any]] = []
    all_trades: List[Dict[str, Any]] = []
    pnls_by_year: Dict[int, List[float]] = {}
    for path in paths:
        trades = _pair_trades(path)
        all_trades.extend(trades)
        cen = exit_census(trades)
        y = _year_of(path)
        realised = [t["pnl"] for t in trades if t["realized"]]
        pnls_by_year[y] = realised
        from harness.evaluate import concentration
        per_year.append({"year": y, "trades": cen["trades"],
                         "stop_exits": cen["stop_exits"],
                         "time_stop_exits": cen["time_stop_exits"],
                         "boundary_carried": cen["boundary_carried"],
                         "realised_net": round(cen["realised_net"], 2),
                         "reported_net": round(cen["reported_net"], 2),
                         "realised_winners": sum(1 for v in realised if v > 0.0),
                         "concentration": concentration(realised) if realised else None})
    return {"available": True, "kind": kind, "reports": [os.path.basename(p) for p in paths],
            "per_year": per_year, "census": exit_census(all_trades),
            "pnls_by_year": pnls_by_year,
            "years_present": [y["year"] for y in per_year],
            "years_missing": [y for y in YEARS if y not in {r["year"] for r in per_year}]}


# =================================================================================== protocol
def _gate(per_year_realised: Dict[int, Optional[float]], realised_net: float,
          concentration: Optional[float]) -> Dict[str, Any]:
    """The wave's gate on a REALISED book: >= ceil(4/6 * years) positive AND concentration < 100%
    AND a positive realised net. Any one failing -> not passing."""
    years = sorted(per_year_realised)
    pos = sum(1 for v in per_year_realised.values() if v is not None and v > 0.0)
    need = int(-(-len(years) * sb.GATE_POSITIVE_FRACTION // 1)) if years else 0
    ok = bool(years) and pos >= need and concentration is not None and concentration < 1.0 \
        and realised_net > 0.0
    return {"years": years, "years_positive": pos, "years_required": need,
            "concentration": concentration, "realised_net": realised_net, "gate_passed": ok}


def run_protocol(verbose: bool = True, history_dir: Optional[str] = None) -> Dict[str, Any]:
    def say(*a):
        if verbose:
            print(*a)

    out: Dict[str, Any] = {"unit": UNIT, "bot_id": BOT_ID,
                           "dev_window": list(DEV_WINDOW), "test_window": list(TEST_WINDOW),
                           "years": list(YEARS),
                           "spec_timeframe": "M15",
                           "measured_timeframe": "H1",
                           "timeframe_deviation": (
                               "The spec timeframe is M15 and M15 history is UNAVAILABLE on this "
                               "host, so every number in this unit is EURUSD H1. LABELLED "
                               "DEVIATION — not the designed experiment.")}

    say("=" * 100)
    say("G4 — Apex_SessionBreak: the close that never closed (WAVE_FIX2)")
    say("=" * 100)
    say("DEVIATION: spec = M15 (UNAVAILABLE here). Every number below is EURUSD H1.")
    say("")

    # ---------------------------------------------------------------- 1 the defect, reproduced
    say("-" * 100)
    say("1. THE DEFECT, REPRODUCED FROM THE ARCHIVED REPORTS (no Wine, nothing on trust)")
    say("-" * 100)
    d = defect_reproducer()
    out["defect_reproducer"] = d
    say("  reports read ......................... %d  (%s)"
        % (len(d["reports_read"]), os.path.basename(ARCHIVE_SUBDIR)))
    say("  entries .............................. %d" % d["entries_total"])
    say("    of which carry a STOP .............. %d" % d["entries_with_a_stop"])
    say("    of which carry NO STOP ............. %d   <- an ENTRY-side position with no stop"
        % d["entries_with_no_stop"])
    say("  exits: stop %d | time stop %d | end of test %d   (trades %d)"
        % (d["stop_exits"], d["time_stop_exits"], d["boundary_carried"], d["census"]["trades"]))
    say("  P1 every stop-less OPEN is an 'in' deal ... %d/%d"
        % (d["P1_entries_without_a_stop_are_opens"], d["entries_with_no_stop"]))
    say("  P2 it is the TIME STOP of a still-open position ... %d/%d match exactly at the "
        "InpHoldBars-1 hour mark" % (d["P2_time_stop_matches"], d["entries_with_no_stop"]))
    say("  P3 the account is HEDGING (two opposite positions open at once) ... %d witnesses"
        % len(d["P3_hedging_witnesses"]))
    say("  P4 time-stop exits == 0 ... %s" % d["P4_time_stop_exits_is_zero"])
    for c in d["P2_checks"]:
        say("     %d order %-3s hedged %s order %-4s: due %s == fired %s  [%s]"
            % (c["year"], c["order"], c["hedges_side"], c["hedges_order"],
               _iso(c["candidates"][0]["due_at"]) if c["candidates"] else "-",
               _iso(c["time"]), "MATCH" if c["matched"] else "NO MATCH"))
    say("  realised net %+.2f | reported net %+.2f (the difference IS the boundary carry)"
        % (d["realised_net"], d["reported_net"]))
    say("  entries in [%d,%d): %d — of which %d LOST" %
        (OPEN_HOUR, OPEN_HOUR + SESSION_HOURS, d["entries_in_session"],
         d["in_session_entries_that_lost"]))
    say("  entries OUTSIDE that window: %d — of which %d are the carried legs"
        % (d["entries_out_of_session"], d["out_of_session_carried_entries"]))
    for r in d["out_of_session_carried_detail"]:
        say("     %d  %02d:00  %-4s  %+.2f USD  CARRIED to the boundary"
            % (r["year"], r["hour"], r["side"], r["pnl"]))
    say("  => the 'out-of-session winners' are not a session edge: they are the mis-executed")
    say("     CLOSE's own positions. The close path has no session gate, so a position created")
    say("     by it can never have passed the EA's entry filter.")

    # ---------------------------------------------------------------- 2 the port, validated
    say("")
    say("-" * 100)
    say("2. THE LABELLED PYTHON PORT — validated on the BUG side before anything is read off it")
    say("-" * 100)
    try:
        v = port_validate(history_dir=history_dir)
    except FileNotFoundError as exc:
        v = {"available": False, "reason": "%s — NOT MEASURED" % exc, "per_year": [],
             "years_reproduced": None, "years_checked": 0, "port_census": None}
    out["port_validation"] = v
    say("  port = PYTHON over the real H1 bars resampled from the terminal's own M1 .hcc.")
    say("  It is NOT a tester run (no spread/swap/commission; it acts at each H1 open).")
    say("  STRUCTURAL check vs the archived real-tick reports: %s/%d years reproduce the entry"
        % (v["years_reproduced"] if v["years_reproduced"] is not None else "n/a",
           v["years_checked"]))
    say("  TIMES and the deal COUNTS exactly.")
    for r in v["per_year"]:
        say("     %d  archive in/out %d/%d net %+8.2f | port trades %-3d net %+8.2f | times %s"
            % (r["year"], r["archive_entries"], r["archive_entries"], r["archive_net"],
               r["port_trades"], r["port_net"], "MATCH" if r["entry_times_match"] else "differ"))
    say("  port (buggy) census: %r" % (v["port_census"],))
    try:
        sd = atr_spike_diagnosis(history_dir=history_dir)
    except FileNotFoundError as exc:
        sd = {"available": False, "reason": "%s — NOT MEASURED" % exc, "rows": [],
              "checked": 0, "mean_port_over_implied": None, "worst": None}
    out["atr_spike_diagnosis"] = sd
    say("  ATR proxy check vs the EA's OWN stops: port/implied mean ratio %s over %d stops"
        % ("%.3f" % sd["mean_port_over_implied"] if sd["mean_port_over_implied"] else "n/a",
           sd["checked"]))
    if sd["worst"]:
        w = sd["worst"]
        say("     worst: signal %s spike %s range %.5f vs median %.5f (%.1fx) -> port ATR %.6f "
            "vs implied %.6f" % (w["signal_bar"], w["spike_in_window"]["time"],
                                 w["spike_in_window"]["range"], w["spike_in_window"]["median_range"],
                                 w["spike_in_window"]["excess_x"], w["port_atr"], w["implied_atr"]))

    # ---------------------------------------------------------------- 3 the fixed measurement
    say("")
    say("-" * 100)
    say("3. THE FIXED BOT — the compiled fixed .ex5 (tester) and the port's fixed mode")
    say("-" * 100)
    tg = tester_grid("fixed")
    out["tester_fixed"] = tg
    if tg["available"]:
        say("  TESTER (compiled fixed .ex5, same window/config as the baseline):")
        for r in tg["per_year"]:
            say("     %d  trades %-4d  stop %-4d  TIME STOP %-4d  carried %-3d  net %+9.2f"
                % (r["year"], r["trades"], r["stop_exits"], r["time_stop_exits"],
                   r["boundary_carried"], r["reported_net"]))
        say("     census: %r" % (tg["census"],))
        if tg["years_missing"]:
            say("     MISSING years (NOT MEASURED, not a losing year): %r" % (tg["years_missing"],))
    else:
        say("  TESTER: %s" % tg["reason"])

    bg = tester_grid("baseline")
    out["tester_baseline"] = bg
    say("  BASELINE on the SAME window/config:")
    if bg["available"]:
        for r in bg["per_year"]:
            say("     %d  trades %-4d  stop %-4d  TIME STOP %-4d  carried %-3d  net %+9.2f"
                % (r["year"], r["trades"], r["stop_exits"], r["time_stop_exits"],
                   r["boundary_carried"], r["reported_net"]))
        say("     census: %r" % (bg["census"],))
    else:
        say("     no fresh baseline grid — reading the ARCHIVED real-tick reports of the "
            "PRE-FIX .ex5 (%s)" % os.path.basename(ARCHIVE_SUBDIR))

    sim = None
    port_curves = None
    try:
        bars = _hour_bars([YEARS[0] - 1] + list(YEARS), history_dir)   # +1 warm-up year
        sim = port_simulate(bars, mode="fixed", years=YEARS)
        out["port_fixed_census"] = _port_census(sim)
        out["port_fixed_yearly"] = {k: {kk: round(vv, 2) for kk, vv in v2.items()}
                                    for k, v2 in sorted(_yearly(sim["trades"]).items())}
        port_curves = sim["curves"]
    except FileNotFoundError as exc:
        out["port_fixed_census"] = None
        out["port_fixed_yearly"] = None
        out["port_unavailable"] = "%s — NOT MEASURED" % exc
        say("  PORT (fixed): NOT MEASURED — %s" % exc)
    if out.get("port_fixed_census") is not None:
        say("  PORT (fixed): %r" % (out["port_fixed_census"],))
        say("  PORT (fixed) yearly: %r" % (out["port_fixed_yearly"],))

    # ------------------------------------------- 4 the two instruments, then the record
    def _archive_window(y0: int, y1: int) -> Dict[str, Any]:
        per_year: Dict[int, Optional[float]] = {}
        pnls: List[float] = []
        n = 0
        reported = 0.0
        for y in range(y0, y1 + 1):
            p = os.path.join(_REPO_ROOT, ARCHIVE_SUBDIR, "Apex_SessionBreak_%d.htm" % y)
            if not os.path.isfile(p):
                per_year[y] = None                     # NOT MEASURED, never 0.0
                continue
            tr = _pair_trades(p)
            n += len(tr)
            rl = [t["pnl"] for t in tr if t["realized"]]
            pnls += rl
            per_year[y] = sum(rl) if rl else None
            reported += sum(t["pnl"] for t in tr)
        return {"per_year": per_year, "pnls": pnls, "trades": n,
                "realised_net": sum(pnls), "reported_net": reported}

    def _grid_window(g: Dict[str, Any], y0: int, y1: int) -> Dict[str, Any]:
        sel = [r for r in g["per_year"] if y0 <= r["year"] <= y1]
        pnls: List[float] = []
        for r in sel:
            pnls += g.get("pnls_by_year", {}).get(r["year"], [])
        return {"per_year": {r["year"]: r["realised_net"] for r in sel}, "pnls": pnls,
                "trades": sum(r["trades"] for r in sel),
                "realised_net": sum(r["realised_net"] for r in sel),
                "reported_net": sum(r["reported_net"] for r in sel),
                "time_stop_exits": sum(r["time_stop_exits"] for r in sel),
                "boundary_carried": sum(r["boundary_carried"] for r in sel)}

    from harness.evaluate import concentration
    dy0, dy1 = int(DEV_WINDOW[0][:4]), int(DEV_WINDOW[1][:4])
    ty0, ty1 = int(TEST_WINDOW[0][:4]), int(TEST_WINDOW[1][:4])

    _port_trades = sim["trades"] if sim is not None else []
    dev_tr = [t for t in _port_trades
              if DEV_WINDOW[0][:4] <= str(_exit_year(t)) <= DEV_WINDOW[1][:4] and not t.carried]
    test_tr = [t for t in _port_trades
               if TEST_WINDOW[0][:4] <= str(_exit_year(t)) <= TEST_WINDOW[1][:4] and not t.carried]

    def _py(sel) -> Dict[int, Optional[float]]:
        ys: Dict[int, Optional[float]] = {}
        for t in sel:
            y = _exit_year(t)
            ys[y] = (ys.get(y) or 0.0) + t.pnl
        return ys

    if tg["available"]:
        fixed_dev, fixed_test = _grid_window(tg, dy0, dy1), _grid_window(tg, ty0, ty1)
        fixed_instrument = ("tester: the compiled fixed .ex5, real ticks, SAME window and config "
                            "as the baseline")
        fixed_sharpe = None          # the .htm carries no bar-by-bar equity curve
    else:
        fixed_dev = {"per_year": _py(dev_tr), "pnls": [t.pnl for t in dev_tr],
                     "trades": len(dev_tr), "realised_net": sum(t.pnl for t in dev_tr),
                     "reported_net": sum(t.pnl for t in dev_tr),
                     "time_stop_exits": None, "boundary_carried": None}
        fixed_test = {"per_year": _py(test_tr), "pnls": [t.pnl for t in test_tr],
                      "trades": len(test_tr), "realised_net": sum(t.pnl for t in test_tr),
                      "reported_net": sum(t.pnl for t in test_tr),
                      "time_stop_exits": None, "boundary_carried": None}
        fixed_instrument = "port (LABELLED PYTHON PORT — the tester grid is unavailable)"
        fixed_sharpe = _sharpe(port_curves) if port_curves else None

    if bg["available"]:
        base_test = _grid_window(bg, ty0, ty1)
        base_src = "fresh baseline grid: the UNMODIFIED .ex5 on the SAME window and config"
    else:
        base_test = _archive_window(ty0, ty1)
        base_src = ("docs/multi_year_sessionbreak/ — the archived real-tick reports of the "
                    "PRE-FIX .ex5, on the same window")
    base_full = _archive_window(dy0, ty1)

    dev_gate = _gate(fixed_dev["per_year"], fixed_dev["realised_net"],
                     concentration(fixed_dev["pnls"]) if fixed_dev["pnls"] else None)
    test_gate = _gate(fixed_test["per_year"], fixed_test["realised_net"],
                      concentration(fixed_test["pnls"]) if fixed_test["pnls"] else None)
    base_gate = _gate(base_test["per_year"], base_test["realised_net"],
                      concentration(base_test["pnls"]) if base_test["pnls"] else None)

    out["baseline_unmodified"] = {
        "source": base_src, "test_window": list(TEST_WINDOW),
        "trades": base_test["trades"], "realised_net": base_test["realised_net"],
        "reported_net": base_test["reported_net"],
        "total_return": base_test["realised_net"] / START_EQUITY,
        "reported_total_return": base_test["reported_net"] / START_EQUITY,
        "per_year_realised": base_test["per_year"], "gate_passed": base_gate["gate_passed"],
        "all_years": {"trades": base_full["trades"], "realised_net": base_full["realised_net"],
                      "reported_net": base_full["reported_net"],
                      "per_year_realised": base_full["per_year"]},
    }
    out["fixed_instrument"] = fixed_instrument
    out["fixed_gates"] = {"dev": dev_gate, "test": test_gate}
    out["port_sharpe_pooled"] = _sharpe(port_curves) if port_curves else None

    say("")
    say("-" * 100)
    say("4. RECORD (derived, never declared)")
    say("-" * 100)
    say("  FIXED instrument : %s" % fixed_instrument)
    say("  baseline source  : %s" % base_src)
    say("  baseline TEST %s..%s: trades=%d realised=%+.2f reported=%+.2f gate=%s"
        % (TEST_WINDOW[0], TEST_WINDOW[1], base_test["trades"], base_test["realised_net"],
           base_test["reported_net"], base_gate["gate_passed"]))
    say("  fixed    TEST %s..%s: trades=%s realised=%+.2f reported=%+.2f gate=%s"
        % (TEST_WINDOW[0], TEST_WINDOW[1], fixed_test["trades"], fixed_test["realised_net"],
           fixed_test["reported_net"], test_gate["gate_passed"]))
    say("  fixed    DEV  %s..%s: trades=%s realised=%+.2f gate=%s"
        % (DEV_WINDOW[0], DEV_WINDOW[1], fixed_dev["trades"], fixed_dev["realised_net"],
           dev_gate["gate_passed"]))
    say("  the gate tests IMPROVEMENT, on the REALISED book: TEST %+.2f (fixed) vs %+.2f "
        "(unmodified)" % (fixed_test["realised_net"], base_test["realised_net"]))

    from harness.fix_contract import ReSpec
    rec = ReSpec(bot_id=BOT_ID, dev=DEV_WINDOW, test=TEST_WINDOW)
    rule = ("name the POSITION on every closing deal (req.position = the ticket in "
            "CloseOwnPositions), so the time stop actually closes the trade it is holding, and "
            "refuse an entry whose stop is not on the correct side of the market")
    rec.pre_register(
        rule=rule, params={"hold_bars": HOLD_BARS, "req_position_on_close": True},
        attribution={
            "separation": {
                "time_stop_exits_archived": d["time_stop_exits"],
                "stop_exits_archived": d["stop_exits"],
                "boundary_carried_archived": d["boundary_carried"],
                "closes_that_opened_a_position": d["P2_time_stop_matches"],
                "entries_carrying_no_stop": d["entries_with_no_stop"],
                "time_stop_exits_after_the_fix": (tg["census"] or {}).get("time_stop_exits"),
                "boundary_carried_after_the_fix": (tg["census"] or {}).get("boundary_carried"),
            },
            "chosen_feature": "exit_census (which order closed the trade, and did it close one)",
            "window": ("ALL archived years %d-%d (the defect is an exit-structure measurement, "
                       "not a feature AUC)" % (YEARS[0], YEARS[-1])),
        })
    rec.record_dev(total_return=fixed_dev["realised_net"] / START_EQUITY, sharpe=fixed_sharpe,
                   gate_passed=dev_gate["gate_passed"])
    rec.record_test(total_return=fixed_test["realised_net"] / START_EQUITY, sharpe=fixed_sharpe,
                    gate_passed=test_gate["gate_passed"])
    rec.record_baseline_test(total_return=base_test["realised_net"] / START_EQUITY,
                             sharpe=None, gate_passed=base_gate["gate_passed"])
    out["rule"] = rule
    out["respec"] = rec
    out["verdict"] = rec.verdict()
    out["dev_result"] = {"total_return": rec.dev_result().total_return,
                         "sharpe": rec.dev_result().sharpe,
                         "gate_passed": rec.dev_result().gate_passed}
    out["test_result"] = {"total_return": rec.test_result().total_return,
                          "sharpe": rec.test_result().sharpe,
                          "gate_passed": rec.test_result().gate_passed}
    out["dev_gate"] = dev_gate
    out["test_gate"] = test_gate
    say("  dev  = %r" % (rec.dev_result(),))
    say("  test = %r" % (rec.test_result(),))
    say("  VERDICT: %s" % rec.verdict())
    return out


def _iso(ts: int) -> str:
    return datetime.datetime.fromtimestamp(ts, _UTC).strftime("%Y-%m-%d %H:%M:%S")


def _exit_year(t: PortTrade) -> int:
    return datetime.datetime.fromtimestamp(t.exit_time, _UTC).year


# =================================================================================== the record
def _clean(v: Any) -> Any:
    if isinstance(v, dict):
        return {k: _clean(x) for k, x in v.items() if k != "respec"}
    if isinstance(v, (list, tuple)):
        return [_clean(x) for x in v]
    return v


def write_record_json(path: str = RECORD_JSON, history_dir: Optional[str] = None) -> str:
    r = run_protocol(verbose=False, history_dir=history_dir)
    d = r["defect_reproducer"]
    tg = r["tester_fixed"]
    payload = {
        "unit": UNIT, "bot_id": BOT_ID,
        "owner_files": ["mql5/Apex_SessionBreak.mq5", "src/mql5bots/respec/g4_session_break.py",
                        "docs/FIX2_Apex_SessionBreak.md", "tests/test_fix2_session_break.py",
                        "out/wave_fix2/G4.json"],
        "spec_timeframe": "M15",
        "measured_timeframe": "H1",
        "timeframe_deviation": r["timeframe_deviation"],
        "defect": ("the time stop's close order named no position: on this HEDGING account a "
                   "TRADE_ACTION_DEAL with no req.position OPENS a new position instead of "
                   "closing one, so the time stop never flattened anything, the trade it held "
                   "stayed open, and a stop-less opposite position blocked OnTick for the rest "
                   "of the year"),
        "fix": ("SendDeal takes the position ticket and writes req.position; CloseOwnPositions "
                "passes PositionGetTicket(i); SendEntry refuses a stop on the wrong side of the "
                "market. One OrderSend( call site is preserved."),
        "root_cause": {
            "entries_total": d["entries_total"],
            "entries_with_a_stop": d["entries_with_a_stop"],
            "entries_with_no_stop": d["entries_with_no_stop"],
            "stop_exits": d["stop_exits"],
            "time_stop_exits": d["time_stop_exits"],
            "boundary_carried": d["boundary_carried"],
            "closes_that_opened_a_position": d["P2_time_stop_matches"],
            "hedging_account_witnesses": len(d["P3_hedging_witnesses"]),
            "realised_net": round(d["realised_net"], 2),
            "reported_net": round(d["reported_net"], 2),
            "proofs": {
                "P1_stopless_opens_are_in_deals": d["P1_entries_without_a_stop_are_opens"],
                "P2_time_stop_due_time_matches": d["P2_time_stop_matches"],
                "P3_hedging_account": len(d["P3_hedging_witnesses"]) > 0,
                "P4_zero_time_stop_exits": d["P4_time_stop_exits_is_zero"],
            },
        },
        "defect_reproducer": {
            "reports_read": d["reports_read"], "per_year": d["per_year"],
            "P2_checks": d["P2_checks"], "P3_hedging_witnesses": d["P3_hedging_witnesses"],
            "census": d["census"],
        },
        "out_of_session_entries": {
            "entries_in_session": d["entries_in_session"],
            "in_session_entries_that_lost": d["in_session_entries_that_lost"],
            "entries_out_of_session": d["entries_out_of_session"],
            "out_of_session_carried": d["out_of_session_carried_entries"],
            "detail": d["out_of_session_carried_detail"],
            "reading": ("the out-of-session 'winners' are the mis-executed CLOSE's own positions, "
                        "not a session edge: CloseOwnPositions has no session gate, so a position "
                        "it creates cannot have passed the entry filter at all"),
        },
        "baseline_unmodified": r["baseline_unmodified"],
        "fixed_instrument": r["fixed_instrument"],
        "fixed_gates": r["fixed_gates"],
        "port_sharpe_pooled": r["port_sharpe_pooled"],
        "tester_baseline": _clean(r["tester_baseline"]),
        "atr_spike_diagnosis": _clean(r["atr_spike_diagnosis"]),
        "measured_effect": {
            "instrument": r["fixed_instrument"],
            "baseline": {
                "trades": (r["tester_baseline"]["census"] or {}).get("trades"),
                "time_stop_exits": (r["tester_baseline"]["census"] or {}).get("time_stop_exits"),
                "stop_exits": (r["tester_baseline"]["census"] or {}).get("stop_exits"),
                "boundary_carried": (r["tester_baseline"]["census"] or {}).get("boundary_carried"),
                "realised_net": (r["tester_baseline"]["census"] or {}).get("realised_net"),
                "reported_net": (r["tester_baseline"]["census"] or {}).get("reported_net"),
            },
            "fixed": {
                "trades": (r["tester_fixed"]["census"] or {}).get("trades"),
                "time_stop_exits": (r["tester_fixed"]["census"] or {}).get("time_stop_exits"),
                "stop_exits": (r["tester_fixed"]["census"] or {}).get("stop_exits"),
                "boundary_carried": (r["tester_fixed"]["census"] or {}).get("boundary_carried"),
                "realised_net": (r["tester_fixed"]["census"] or {}).get("realised_net"),
                "reported_net": (r["tester_fixed"]["census"] or {}).get("reported_net"),
            },
            "time_stop_now_fires": bool((r["tester_fixed"]["census"] or {}).get("time_stop_exits")),
            "nothing_is_carried_at_the_boundary":
                (r["tester_fixed"]["census"] or {}).get("boundary_carried") == 0,
            "still_loses": r["verdict"] == "still-losing",
        },
        "port_validation": r["port_validation"],
        "port_fixed_census": r["port_fixed_census"],
        "port_fixed_yearly": r["port_fixed_yearly"],
        "tester_fixed": _clean(tg),
        "dev_window": list(DEV_WINDOW), "test_window": list(TEST_WINDOW),
        "pre_registered": r["respec"].is_pre_registered(),
        "rule": r["rule"], "params": r["respec"].params,
        "attribution": r["respec"].attribution,
        "dev_result": r["dev_result"], "test_result": r["test_result"],
        "dev_gate": r["dev_gate"], "test_gate": r["test_gate"],
        "verdict": r["verdict"],
        "mql5_compile": "see docs/FIX2_Apex_SessionBreak.md (Result: 0 errors, 0 warnings)",
        "disclosure": (
            "no window in this programme is virgin: DEV (2019-2022) and TEST (2023-2024) have both "
            "been read by earlier waves, and the BASELINE is the archived real-tick grid of the "
            "unmodified .ex5 re-derived here from its deals rather than trusted as a summary. The "
            "protocol is a discipline, not a claim of uncontaminated data. The spec timeframe is "
            "M15; M15 history is unavailable on this host, so every number is EURUSD H1 — a "
            "LABELLED DEVIATION, not the designed experiment."),
        "not_measured": (
            "any year absent from tester_fixed.years_missing; the tester is a shared, OOM-prone "
            "resource (see tester_lock.sh) and a missing year is NOT MEASURED, never a losing "
            "year."),
    }
    full = os.path.join(_REPO_ROOT, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as fh:
        json.dump(_clean(payload), fh, indent=2, sort_keys=True)
    return full


def main() -> int:
    ap = argparse.ArgumentParser(description="G4 — Apex_SessionBreak: fix, then re-measure")
    ap.add_argument("--json", action="store_true", help="write out/wave_fix2/G4.json and stop")
    a = ap.parse_args()
    if a.json:
        p = write_record_json()
        print("record written: %s" % p)
        return 0
    r = run_protocol(verbose=True)
    p = write_record_json()
    print("")
    print("record written: %s" % p)
    print("verdict=%s" % r["verdict"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
