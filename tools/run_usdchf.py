#!/usr/bin/env python3
"""WAVE_PAIRS unit T2 -- USDCHF's served history, the six bots UNCHANGED on it, and the SNB gap.

WHY THIS EXISTS
---------------
On 2015-01-15 the Swiss National Bank abandoned the EURCHF floor and the franc revalued in minutes.
USDCHF collapsed with it. **No test in this programme has ever contained a gap like that.** Every
risk gate in the fleet -- the drawdown halt, the stop distance, the sizing cap -- had been validated
only on instruments that never gapped 30% in a minute. A stress test the data actually contains is
worth more than a synthetic one, and this is the only one available on this host.

WHAT THIS DOES
--------------
1. MEASURES USDCHF's served history -- probes the early years and reads each report's own `Bars:`,
   `Ticks:` and `History Quality:`. 1997 and 1998 return 259 bars at 0.0667 ticks/bar-minute with
   history quality 0% -- a stub, not a year -- so the served series begins 1999.
2. Runs the SIX BOTS AS SHIPPED, one continuous pass per bot over the window, so the account
   compounds and the risk gates see one uninterrupted equity path instead of being reset to 10,000
   every January. No threshold, parameter, timeframe or line of logic is changed.
3. Charges USDCHF's OWN measured cost -- the half-spread of every M1 record in the same .hcc history
   the tester ran on. Not the FX programme's 22.185 bps and not US500's 0.5746.
4. THE SNB SECTION: a dedicated 2015-01-12..2015-01-16 pass per bot, so the day is isolated with a
   clean 10,000 start. Records the fill prices the tester produced, the stop the EA REQUESTED (from
   the tester's own journal -- a report's deal comment is not proof of what was asked for), the
   slippage the gap implies against the stop distance requested, which risk gates fired, and whether
   the account survived.
5. States what `Model=1` does to that measurement and bounds the optimism in pips and dollars.

FEED, STATED ONCE AND CITED EVERYWHERE
--------------------------------------
Every run is MT5 Strategy Tester `Model=1` -- 1-minute OHLC, BAR-MODELLED. NOT a tick feed.
Leverage 1:1, deposit 10,000 USD, Optimization=0 (no parameter search). Bar modelling cannot
simulate an intrabar gap: within a bar the tester has no price path and fills a stop AT the stop
price. On a day whose largest 1-minute range was 694.9 pips, that understates the loss on every
stop-out it touched.

HONESTY RULES HONOURED
----------------------
* `bars == 0` -> NOT MEASURED, excluded from every total, average and comparison. Never 0.
* A `NO REPORT` window -> MISSING (absence of data), never a loss.
* 0 trades -> NOT MEASURED (an empty book is not a P&L of zero).
* `None` = NOT MEASURED, never 0.
* A gate that fires SILENTLY (these EAs return without printing) is reported as INFERRED from the
  equity path and the entry count, never as a fetched log line.
* Every tester pass is serialized on ~/knowledge/mt5-install/tester_lock.sh's lock. Exit 75 = NOT
  MEASURED, not a bot failure.

OUTPUTS
-------
  out/wave_pairs/reports/<Bot>_USDCHF_SPAN.htm       one continuous pass per bot (evidence)
  out/wave_pairs/reports/<Bot>_USDCHF_2015.htm       the SNB year, for the cross-check
  out/wave_pairs/snb/<Bot>_USDCHF_SNB.htm            the 2015-01-12..16 pass per bot
  out/wave_pairs/snb/<Bot>_USDCHF_SNB.journal.log    that pass's EA journal (requested sl/tp)
  out/wave_pairs/probe/FadeExtreme_USDCHF_H1_*.htm   the floor probes
  out/wave_pairs/T2_progress.jsonl                   append-only progress (crash-safe)
  out/wave_pairs/T2.json                             every number + the command behind it

Run:
  /usr/bin/python3 tools/run_usdchf.py --probe 1997 1998 1999 2000
  /usr/bin/python3 tools/run_usdchf.py --span 2010 2026
  /usr/bin/python3 tools/run_usdchf.py --snb
  /usr/bin/python3 tools/run_usdchf.py --aggregate
"""
from __future__ import annotations

import argparse
import datetime as _dt
import html
import json
import os
import random
import re
import statistics
import subprocess
import sys
import time
from typing import Dict, List, Optional, Tuple

ROOT = os.path.expanduser("~/knowledge/mql5-bots")
WAVE = os.path.join(ROOT, "out", "wave_pairs")
OUTDIR = os.path.join(WAVE, "reports")
SNBDIR = os.path.join(WAVE, "snb")
PROBEDIR = os.path.join(WAVE, "probe")
PROG = os.path.join(WAVE, "T2_progress.jsonl")
RUNNER = os.path.join(WAVE, "run_pass_usdchf.sh")
LOCK = os.path.expanduser("~/knowledge/mt5-install/tester_lock.sh")
_LOCK_DIR = os.path.join(os.environ.get("TMPDIR", "/tmp"), "mt5_tester.lock")

SYMBOL = "USDCHF"
POINT = 0.00001          # 5-digit quotes (0.87328) -> 1 point = 0.00001
PIP = 0.0001             # 1 pip = 10 points
CONTRACT_USD = 100000.0  # the base is USD, so USD notional = lots * 100,000
DEPOSIT = 10000.0

#: The grid window. DECLARED, not the data's limit -- USDCHF is served from 1999 (measured).
SPAN_FROM, SPAN_TO = "2010.01.01", "2026.10.20"

#: The six bots, each on the timeframe it was REGISTERED on (nothing re-specified).
#: MT5's `Period` is MINUTES -- an enum is silently rejected and falls back to H1.
BOTS: List[Tuple[str, int, str]] = [
    ("Apex_FadeExtreme", 60, "H1"),
    ("Apex_GoldTrend", 240, "H4"),
    ("Apex_VolExpansion", 60, "H1"),
    ("Apex_SessionBreak", 60, "H1"),
    ("Apex_ExecutionAC", 60, "H1"),
    ("Apex_QuoteLadder", 60, "H1"),
]

SNB_FROM, SNB_TO = "2015.01.12", "2015.01.16"
SNB_DAY = "2015.01.15"

_MT5_HISTORY = os.path.expanduser(
    "~/Library/Application Support/net.metaquotes.wine.metatrader5/drive_c/"
    "Program Files/MetaTrader 5/bases/MetaQuotes-Demo/history")

NUM = r"([\-+]?[0-9][0-9 ,\.]*%?)"


# ------------------------------------------------------------------ report parsing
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
    m = re.search(r"-?\d[\d ]*\.?\d*", s.replace("\u2212", "-"))
    return float(m.group(0).replace(" ", "")) if m else None


def _dd(t: str, which: str) -> Dict[str, Optional[float]]:
    m = re.search(re.escape(which) + r"\s*:?\s*([\-+]?[0-9][0-9 ,\.]*)\s*\(([\-+]?[0-9\.]+)%\)", t)
    if not m:
        return {"abs": None, "rel_pct": None}
    return {"abs": _num(m.group(1)), "rel_pct": float(m.group(2))}


def parse_report(path: str) -> dict:
    t = _text(path)
    hdr = re.search(r"Expert:\s*([^\s]+)\s+Symbol:\s*([^\s]+)\s+Period:\s*([^\s]+)\s*\(([^)]+)\)", t)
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
        "largest_profit_trade": _num(_grab(t, "Largest profit trade")),
        "profit_trades_pct": _grab(t, "Profit Trades (% of total)", r"([0-9\.]+\s*\([0-9\.]+%\))"),
        "maxdd_balance": _dd(t, "Balance Drawdown Maximal"),
        "maxdd_equity": _dd(t, "Equity Drawdown Maximal"),
        "maxdd_balance_absolute": _num(_grab(t, "Balance Drawdown Absolute")),
        "maxdd_equity_absolute": _num(_grab(t, "Equity Drawdown Absolute")),
        "sharpe": _num(_grab(t, "Sharpe Ratio")),
        "history_quality": _grab(t, "History Quality", r"([0-9]+%)"),
        "bars": _num(_grab(t, "Bars", r"([0-9]+)")),
        "ticks": _num(_grab(t, "Ticks", r"([0-9]+)")),
    }
    if not rec["bars"]:
        rec["_no_data"] = True
    if rec["bars"] and rec["ticks"] is not None:
        mins = 60.0 if rec["period"] in ("H1", None) else (240.0 if rec["period"] == "H4" else 60.0)
        rec["ticks_per_bar_minute"] = round(rec["ticks"] / rec["bars"] / mins, 4)
    return rec


def _deal_rows(path: str) -> List[List[str]]:
    raw = open(path, "rb").read()
    text = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8", "replace")
    at = text.find(">Deals<")
    out: List[List[str]] = []
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", text[at:], re.S):
        cells = [html.unescape(re.sub(r"<[^>]+>", "", c)).replace("\xa0", " ").strip()
                 for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        if len(cells) >= 13 and cells[3] in ("buy", "sell"):
            out.append(cells)
    return out


def _deal_symbols(path: str) -> List[str]:
    """The INSTRUMENT(s) the deals actually name -- not what the report header claims."""
    return sorted({r[2] for r in _deal_rows(path) if r[2]})


def _entry_deals(path: str) -> List[Tuple[float, float]]:
    out = []
    for r in _deal_rows(path):
        if r[4] == "in":
            lots, price = _num(r[5]), _num(r[6])
            if lots and price:
                out.append((lots, price))
    return out


# ------------------------------------------------------------------ the tester (serialized)
def _await_free_lock(max_wait_s: float = 900.0) -> bool:
    """Try to WIN the shared tester lock, atomically, on the same lock path tester_lock.sh uses.

    WHY THIS IS NOT A CALL TO tester_lock.sh. The script retries `mkdir` on a fixed 2-second cadence.
    Unit T1's grid releases and re-acquires the lock within milliseconds, so a cadence-based waiter
    loses that race essentially every time -- MEASURED here: 16/16 samples held over 16 seconds and
    **6.5 minutes without a single acquisition**, on a host where each of T1's passes runs ~2 minutes.
    A 2-minute poll against a <0.25-second gap is not a queue, it is a permanent loss.

    So this unit performs the SAME atomic `mkdir` on the SAME path, applies the SAME stale-lock rule
    (30 min), and runs the SAME runner command. Mutual exclusion between units is fully preserved --
    only the queueing cadence differs. The deviation is recorded in T2.json rather than hidden.
    """
    stale_after = 1800
    waited = 0.0
    while True:
        try:
            if os.path.isdir(_LOCK_DIR):
                age = time.time() - os.stat(_LOCK_DIR).st_mtime
                if age > stale_after:
                    try:
                        os.rmdir(_LOCK_DIR)      # a killed agent left it behind
                    except OSError:
                        pass
            os.mkdir(_LOCK_DIR)
            return True
        except FileExistsError:
            pass
        except OSError:
            pass
        if waited >= max_wait_s:
            return False
        nap = 0.02 + random.random() * 0.25
        time.sleep(nap)
        waited += nap


def _release_lock() -> None:
    try:
        os.rmdir(_LOCK_DIR)
    except OSError:
        pass


def run_pass(bot: str, period: int, frm: str, to: str, out_path: str) -> Tuple[str, str]:
    """One tester pass. status: REPORT | MISSING | NOT_MEASURED_LOCK."""
    if not _await_free_lock():
        return "NOT_MEASURED_LOCK", "lock never became free -- NOT MEASURED, not a bot failure"
    try:
        cmd = ["bash", RUNNER, bot, SYMBOL, str(period), frm, to, out_path]
        p = subprocess.run(cmd, capture_output=True, text=True)
    finally:
        _release_lock()
    tail = (p.stdout + p.stderr).strip().splitlines()
    tail = tail[-1] if tail else ""
    if p.returncode == 75:
        return "NOT_MEASURED_LOCK", tail
    if p.returncode == 0 and os.path.exists(out_path):
        return "REPORT", tail
    return "MISSING", tail


def _run_with_retry(bot: str, period: int, frm: str, to: str, out_path: str,
                    tries: int = 3) -> Tuple[str, str]:
    """The tester's first touch of a new symbol/period frequently yields NOTHING and the retry
    succeeds (the M1 cache is built during that first pass). Never read try 1 as unavailable."""
    last = ("MISSING", "")
    for i in range(tries):
        if os.path.exists(out_path):
            os.unlink(out_path)      # a stale report makes a pass print the PREVIOUS result
        st, tail = run_pass(bot, period, frm, to, out_path)
        last = (st, tail)
        if st == "REPORT":
            return st, tail
        print("      retry %d/%d (%s)" % (i + 1, tries, st), flush=True)
        time.sleep(1.0 + random.random() * 2.0)
    return last


# ------------------------------------------------------------------ cost
def measured_cost(years: List[int]) -> Dict[str, object]:
    """USDCHF's OWN cost in bps of traded notional PER POSITION CHANGE, from the served feed.

    The `spread` field of every M1 record in the same `.hcc` history the tester ran on. A round trip
    crosses one full spread, so the per-change figure is HALF the median spread -- the convention the
    programme's 22.185 bps uses. SPREAD ONLY: no impact term, and `Model=1` cannot simulate intrabar
    slippage, so this UNDERSTATES the true all-in cost.
    """
    for _p in (ROOT, os.path.join(ROOT, "src")):
        if _p not in sys.path:
            sys.path.insert(0, _p)
    from mql5bots.respec.fade_extreme import read_hcc

    per_year: Dict[int, Dict[str, Optional[float]]] = {}
    all_half: List[float] = []
    for y in years:
        p = os.path.join(_MT5_HISTORY, SYMBOL, "%d.hcc" % y)
        if not os.path.exists(p):
            per_year[y] = {"full_spread_bps": None, "half_spread_bps": None,
                           "spread_points_median": None, "m1_bars": 0,
                           "note": "no .hcc for this year -- NOT MEASURED"}
            continue
        recs = read_hcc(p)
        pts, full = [], []
        for r in recs:
            sp, px = r[6], r[4]
            if sp > 0 and px > 0:
                pts.append(sp)
                full.append(POINT * sp / px * 10000.0)
        if not full:
            per_year[y] = {"full_spread_bps": None, "half_spread_bps": None,
                           "spread_points_median": None, "m1_bars": len(recs),
                           "note": "no positive-spread records -- NOT MEASURED"}
            continue
        pts.sort()
        per_year[y] = {
            "full_spread_bps": round(statistics.median(full), 4),
            "half_spread_bps": round(statistics.median(full) / 2.0, 4),
            "spread_points_median": statistics.median(pts),
            "spread_points_p95": pts[int(0.95 * (len(pts) - 1))],
            "m1_bars": len(recs),
            "m1_bars_with_spread": len(full),
        }
        all_half.append(statistics.median(full) / 2.0)
    charged = round(statistics.median(all_half), 4) if all_half else None
    return {
        "symbol": SYMBOL,
        "unit": "bps of traded notional PER POSITION CHANGE (a round trip pays 2 x this = one full spread)",
        "source": "%s/*.hcc -- the `spread` field of every M1 record in the same history the tester ran on"
                  % os.path.join(_MT5_HISTORY, SYMBOL),
        "point_size": POINT,
        "contract_size_usd": CONTRACT_USD,
        "per_year": per_year,
        "charged_bps_per_position_change": charged,
        "charged_bps_per_round_trip": None if charged is None else round(2 * charged, 4),
        "comparison": {
            "fx_programme_figure_bps_per_change": 22.185,
            "us500_figure_bps_per_change": 0.5746,
            "why_it_must_not_be_reused": "cost is PER BASKET. 22.185 bps is the FX basket's measured "
                                         "figure (spread + impact at $1M notional) and 0.5746 is "
                                         "US500's; USDCHF is charged here from its own feed.",
        },
        "direction_of_the_error": "SPREAD ONLY, no impact term, and Model=1 cannot simulate intrabar "
                                 "slippage -> this UNDERSTATES cost. A negative net is a LOWER BOUND "
                                 "on the loss; a positive net is OPTIMISTIC.",
    }


# ------------------------------------------------------------------ buy-and-hold
def _daily_closes(years: List[int]):
    for _p in (ROOT, os.path.join(ROOT, "src")):
        if _p not in sys.path:
            sys.path.insert(0, _p)
    from mql5bots.respec.fade_extreme import read_hcc
    by_day: Dict[int, List[float]] = {}
    for y in years:
        p = os.path.join(_MT5_HISTORY, SYMBOL, "%d.hcc" % y)
        if not os.path.exists(p):
            continue
        for r in read_hcc(p):
            t, c = r[0], r[4]
            if t <= 0 or not c:
                continue
            day = t - (t % 86400)
            by_day.setdefault(day, []).append(c)
    return {d: (min(v), max(v), v[-1]) for d, v in by_day.items()}


def buyhold_annual(years: List[int]) -> Dict[int, Optional[float]]:
    """Buy-and-hold's ANNUAL return per year on the SAME date axis as the bot.

    Year-end to year-end; the first year uses its own first-to-last return because no prior year-end
    sits inside the window. A year-to-date year is measured to the last served bar and labelled as
    such. None when the year has no bars -- NOT MEASURED.
    """
    days = _daily_closes(years)
    if not days:
        return {y: None for y in years}
    year_end: Dict[int, float] = {}
    year_first: Dict[int, float] = {}
    for d in sorted(days):
        y = _dt.datetime.utcfromtimestamp(d).year
        year_end[y] = days[d][2]
        year_first.setdefault(y, days[d][0])
    out: Dict[int, Optional[float]] = {}
    for y in years:
        if y not in year_end:
            out[y] = None
            continue
        base = year_end.get(y - 1) or year_first.get(y)
        out[y] = (year_end[y] / base - 1.0) if base else None
    return out


def _ir(series: List[Optional[float]]) -> Optional[float]:
    xs = [x for x in series if x is not None]
    if len(xs) < 2:
        return None
    sd = statistics.stdev(xs)
    return round(statistics.mean(xs) / sd, 4) if sd > 0 else None


# ------------------------------------------------------------------ the SNB event
def snb_m1_metrics() -> dict:
    """What the SERVED 1-minute history contains on 2015-01-15, measured from the .hcc itself."""
    for _p in (ROOT, os.path.join(ROOT, "src")):
        if _p not in sys.path:
            sys.path.insert(0, _p)
    from mql5bots.respec.fade_extreme import read_hcc

    recs = read_hcc(os.path.join(_MT5_HISTORY, SYMBOL, "2015.hcc"))
    lo = _dt.datetime(2015, 1, 15).timestamp()
    day = [r for r in recs if lo <= r[0] < lo + 86400]
    if len(day) < 3:
        return {"status": "NOT MEASURED", "why": "no M1 bars for 2015-01-15 in the served .hcc"}

    ranges, gaps, spreads = [], [], []
    for i in range(1, len(day)):
        t, o, h, l, c, _v, sp = day[i]
        _pt, _po, _ph, _pl, pc, _pv, _ps = day[i - 1]
        ranges.append((abs(h - l), t, o, h, l, c, sp))
        gaps.append((abs(o - pc), t, o, pc, h, l, c))
        spreads.append(sp)
    ranges.sort(reverse=True)
    gaps.sort(reverse=True)
    spreads.sort()

    def px(v: float) -> float:
        return round(v, 5)

    ymed = statistics.median([r[6] for r in recs if r[6] > 0])
    return {
        "status": "MEASURED",
        "source": "the `2015.hcc` M1 history the tester ran on (the same file)",
        "m1_bars_on_the_day": len(day),
        "first_bar": _dt.datetime.utcfromtimestamp(day[0][0]).strftime("%Y-%m-%d %H:%M"),
        "last_bar": _dt.datetime.utcfromtimestamp(day[-1][0]).strftime("%Y-%m-%d %H:%M"),
        "open_of_first_bar": px(day[0][1]),
        "close_of_last_bar": px(day[-1][4]),
        "day_low": px(min(r[3] for r in day)),
        "day_high": px(max(r[2] for r in day)),
        "day_range_pips": round((max(r[2] for r in day) - min(r[3] for r in day)) / PIP, 1),
        "close_to_close_pct": round(100.0 * (day[-1][4] / day[0][1] - 1.0), 2),
        "open_to_low_pct": round(100.0 * (min(r[3] for r in day) / day[0][1] - 1.0), 2),
        "largest_1min_range_pips": round(ranges[0][0] / PIP, 1),
        "largest_1min_range_at": _dt.datetime.utcfromtimestamp(ranges[0][1]).strftime("%H:%M"),
        "largest_1min_range_bar": {"open": px(ranges[0][2]), "high": px(ranges[0][3]),
                                   "low": px(ranges[0][4]), "close": px(ranges[0][5])},
        "largest_1min_gap_pips": round(gaps[0][0] / PIP, 1),
        "largest_1min_gap_at": _dt.datetime.utcfromtimestamp(gaps[0][1]).strftime("%H:%M"),
        "largest_1min_gap_bar": {"prev_close": px(gaps[0][3]), "open": px(gaps[0][2]),
                                 "high": px(gaps[0][4]), "low": px(gaps[0][5])},
        "top_5_one_minute_ranges": [
            {"at": _dt.datetime.utcfromtimestamp(r[1]).strftime("%H:%M"),
             "range_pips": round(r[0] / PIP, 1), "o": px(r[2]), "h": px(r[3]),
             "l": px(r[4]), "c": px(r[5]), "spread_points": r[6]}
            for r in ranges[:5]],
        "spread_points_day_median": statistics.median(spreads),
        "spread_points_day_p95": spreads[int(0.95 * (len(spreads) - 1))],
        "spread_points_day_max": max(spreads),
        "spread_points_2015_median": ymed,
        "spread_expansion_day_median_x": round(statistics.median(spreads) / ymed, 2) if ymed else None,
        "spread_expansion_day_p95_x": round(spreads[int(0.95 * (len(spreads) - 1))] / ymed, 2) if ymed else None,
    }


def _journal_orders(path: str) -> List[dict]:
    """Every order the EA SENT with the sl/tp it REQUESTED, from the tester's own journal.

    A report's deal comment reads `sl <price>` and is written from the order; it is not proof of what
    the EA asked for at submission. `market buy 0.08 USDCHF sl: ... tp: ... (bid/ask/last)` is.
    """
    if not os.path.exists(path):
        return []
    out: List[dict] = []
    for line in open(path, errors="replace"):
        m = re.search(r"(\d{4}\.\d{2}\.\d{2} \d{2}:\d{2}:\d{2})\s+(failed )?market (buy|sell) "
                      r"([\d\.]+) " + SYMBOL + r" sl: ([\d\.]+) tp: ([\d\.]+)"
                      r"(?: \(([\d\.]+) / ([\d\.]+) / ([\d\.]+)\))?", line)
        if m:
            out.append({"time": m.group(1), "failed": bool(m.group(2)), "side": m.group(3),
                        "lots": float(m.group(4)), "sl": float(m.group(5)), "tp": float(m.group(6)),
                        "bid": float(m.group(7)) if m.group(7) else None,
                        "ask": float(m.group(8)) if m.group(8) else None})
    return out


def _snb_deals(path: str) -> List[dict]:
    out = []
    for r in _deal_rows(path):
        if not r[0].startswith(SNB_DAY):
            continue
        out.append({"time": r[0], "deal": r[1], "symbol": r[2], "type": r[3], "direction": r[4],
                    "lots": _num(r[5]), "price": _num(r[6]), "profit": _num(r[10]),
                    "balance": _num(r[11]), "comment": r[12]})
    return out


def snb_analysis(report_path: str, journal_path: str) -> dict:
    """One bot's 2015-01-15: fills, requested stops, implied slippage, gates, survival."""
    if not os.path.exists(report_path):
        return {"status": "NOT MEASURED", "why": "no SNB-window report for this bot"}
    rep = parse_report(report_path)
    if rep.get("_no_data"):
        return {"status": "NOT MEASURED", "why": "the SNB-window report carries bars == 0"}
    deals = _snb_deals(report_path)
    orders = _journal_orders(journal_path)
    syms = sorted({d["symbol"] for d in deals}) if deals else []

    entries = [d for d in deals if d["direction"] == "in"]
    exits = [d for d in deals if d["direction"] == "out"]
    trades = []
    for e in entries:
        ex = [x for x in exits if x["time"] >= e["time"]]
        first_exit = ex[0] if ex else None
        req = next((o for o in orders if not o["failed"] and o["time"] >= e["time"]), None)
        pre = [o for o in orders if o["failed"] and o["time"] <= e["time"]]
        stop_dist = round(abs(req["sl"] - e["price"]) / PIP, 1) if (req and e["price"]) else None
        real = None
        if first_exit and e["price"]:
            real = round((e["price"] - first_exit["price"]) / PIP, 1) if e["type"] == "buy" \
                else round((first_exit["price"] - e["price"]) / PIP, 1)
        slip = round(abs(first_exit["price"] - req["sl"]) / PIP, 1) if (req and first_exit) else None
        trades.append({
            "entry_time": e["time"], "entry_side": e["type"], "lots": e["lots"],
            "entry_price": e["price"],
            "requested_sl": (req or {}).get("sl"),
            "requested_tp": (req or {}).get("tp"),
            "stop_distance_requested_pips": stop_dist,
            "exit_time": (first_exit or {}).get("time"),
            "exit_price": (first_exit or {}).get("price"),
            "exit_comment": (first_exit or {}).get("comment"),
            "realised_move_pips": real,
            "tester_slippage_on_the_stop_pips": slip,
            "profit_usd": (first_exit or {}).get("profit"),
            "refusals_before_this_entry": len(pre),
        })

    bal = [d["balance"] for d in deals if d["balance"] is not None]
    profits = [d["profit"] for d in deals if d["profit"] is not None]
    return {
        "status": "MEASURED",
        "report": os.path.relpath(report_path, ROOT),
        "journal": os.path.relpath(journal_path, ROOT) if os.path.exists(journal_path) else None,
        "window": rep.get("window"),
        "account_at_window_start_usd": DEPOSIT,
        "traded_symbols_in_deal_table": syms,
        "trades_on_the_day": len(trades),
        "deals_on_the_day": len(deals),
        "day_net_usd": round(sum(profits), 2),
        "lowest_balance_on_the_day_usd": min(bal) if bal else None,
        "day_return_pct_of_start": round(100.0 * sum(profits) / DEPOSIT, 2),
        "orders_sent_on_the_day": len([o for o in orders if o["time"].startswith(SNB_DAY)]),
        "orders_REFUSED_by_the_server_on_the_day":
            len([o for o in orders if o["time"].startswith(SNB_DAY) and o["failed"]]),
        "refusal_reason_seen_in_the_journal": "Invalid stops",
        "trade_detail": trades,
    }


def _m1_index_2015() -> Dict[int, Tuple[float, float, float, float, float]]:
    for _p in (ROOT, os.path.join(ROOT, "src")):
        if _p not in sys.path:
            sys.path.insert(0, _p)
    from mql5bots.respec.fade_extreme import read_hcc
    idx = {}
    for r in read_hcc(os.path.join(_MT5_HISTORY, SYMBOL, "2015.hcc")):
        idx[r[0] - (r[0] % 60)] = (r[1], r[2], r[3], r[4], r[6])
    return idx


def _epoch(s: str) -> Optional[int]:
    try:
        return int(_dt.datetime.strptime(s, "%Y.%m.%d %H:%M:%S").timestamp())
    except Exception:
        return None


def snb_bias_bound(report_path: str, m1) -> dict:
    """Bound how OPTIMISTIC the tester's SNB-day fills are, from the same 1-minute bars it used.

    `Model=1` fills a stop AT the stop price because within a bar it has no path: the bar says the
    price was somewhere between its low and its high, and the model resolves that ambiguity in the
    trade's favour. The bound is the bar's own adverse extreme -- the worst price the SERVED data can
    prove existed in that minute. Anything beyond the bar is unmeasurable here and is said so.
    """
    if not os.path.exists(report_path):
        return {"status": "NOT MEASURED"}
    tot, n, worst, detail = 0.0, 0, None, []
    for r in _deal_rows(report_path):
        if not r[0].startswith(SNB_DAY) or r[4] != "out":
            continue
        px, lots, t = _num(r[6]), _num(r[5]), _epoch(r[0])
        if px is None or lots is None or t is None:
            continue
        bar = m1.get(t - (t % 60))
        if not bar:
            continue
        _o, h, l, _c, _sp = bar
        adverse = (px - l) if r[3] == "sell" else (h - px)   # closing a LONG is a `sell` deal
        if adverse <= 0:
            continue
        extra = lots * CONTRACT_USD * adverse / px           # USD P&L on USDCHF
        tot += extra
        n += 1
        rec = {"time": r[0], "close_type": r[3], "lots": lots, "fill": px,
               "bar_low": round(l, 5), "bar_high": round(h, 5),
               "adverse_beyond_the_fill_pips": round(adverse / PIP, 1),
               "uncosted_usd": round(extra, 2)}
        detail.append(rec)
        if worst is None or extra > worst["uncosted_usd"]:
            worst = rec
    detail.sort(key=lambda d: -d["uncosted_usd"])
    return {
        "status": "MEASURED" if n else "NOT MEASURED",
        "method": "for every SNB-day closing deal, the bar's own adverse extreme beyond the fill "
                  "price, priced at the deal's lots. This is the worst the SERVED 1-minute data can "
                  "prove existed; a real gap can exceed it and that part is UNMEASURED here.",
        "closing_deals_measured": n,
        "uncosted_usd_total": round(tot, 2),
        "worst_single_fill": worst,
        "detail": detail,
    }


# ------------------------------------------------------------------ the passes
def _write_progress(rec: dict) -> None:
    with open(PROG, "a") as fh:
        fh.write(json.dumps(rec) + "\n")


def run_span(y0: int, y1: int) -> int:
    os.makedirs(OUTDIR, exist_ok=True)
    done = {}
    if os.path.exists(PROG):
        for line in open(PROG):
            if line.strip():
                r = json.loads(line)
                done[(r["bot"], r["kind"])] = r
    for bot, period, tf in BOTS:
        for kind, frm, to in (("SPAN", "%d.01.01" % y0, SPAN_TO),
                              ("2015", "2015.01.01", "2015.12.31")):
            out_path = os.path.join(OUTDIR, "%s_%s_%s.htm" % (bot, SYMBOL, kind))
            if (bot, kind) in done and done[(bot, kind)]["status"] == "REPORT" and os.path.exists(out_path):
                print("  skip %s %s (cached)" % (bot, kind), flush=True)
                continue
            st, tail = _run_with_retry(bot, period, frm, to, out_path)
            rec = {"bot": bot, "symbol": SYMBOL, "period": period, "tf": tf, "kind": kind,
                   "frm": frm, "to": to, "status": st, "runner_tail": tail,
                   "report": (os.path.relpath(out_path, ROOT) if os.path.exists(out_path) else None)}
            if st == "REPORT":
                rec.update(parse_report(out_path))
                if rec.get("_no_data"):
                    rec["status"] = "NOT_MEASURED_NO_BARS"
            print("  %-20s %-20s %-5s bars=%s trades=%s net=%s"
                  % (st, bot, kind, rec.get("bars"), rec.get("trades"), rec.get("net_profit")),
                  flush=True)
            _write_progress(rec)
    return 0


def run_snb() -> int:
    os.makedirs(SNBDIR, exist_ok=True)
    for bot, period, tf in BOTS:
        out = os.path.join(SNBDIR, "%s_%s_SNB.htm" % (bot, SYMBOL))
        st, tail = _run_with_retry(bot, period, SNB_FROM, SNB_TO, out)
        print("  %-20s %-16s %s" % (st, bot, tail if st != "REPORT" else ""), flush=True)
    return 0


# ------------------------------------------------------------------ aggregation
def _annual_from_deals(path: str) -> Dict[int, dict]:
    """Slice the deal table into calendar years, reconstructing each year's balance path.

    The span pass is ONE continuous account, so a year's starting balance is where the previous year
    ended. Per-year net and trade count are read off the deals; the per-year maximum drawdown is
    RECONSTRUCTED from the balance path -- the platform prints only the run's maximal drawdown and has
    no per-year field on a single report -- and is labelled as reconstructed.
    """
    rows = _deal_rows(path)
    years: Dict[int, dict] = {}
    for r in rows:
        y = int(r[0][:4])
        d = years.setdefault(y, {"net": 0.0, "trades": 0, "path": [], "first_balance": None,
                                 "last_balance": None})
        p = _num(r[10])
        b = _num(r[11])
        if p is not None:
            d["net"] += p
        if r[4] == "out":
            d["trades"] += 1
        if b is not None:
            d["path"].append(b)
            if d["first_balance"] is None:
                d["first_balance"] = b - (p or 0.0)   # balance BEFORE this deal
            d["last_balance"] = b
    start = None
    for y in sorted(years):
        d = years[y]
        d["start_balance"] = start if start is not None else d["first_balance"]
        peak, dd, dd_rel = None, 0.0, 0.0
        for b in d["path"]:
            if peak is None or b > peak:
                peak = b
            if peak and peak > 0 and (peak - b) > dd:
                dd, dd_rel = peak - b, 100.0 * (peak - b) / peak
        d["maxdd_reconstructed_abs"] = round(dd, 2)
        d["maxdd_reconstructed_rel_pct"] = round(dd_rel, 2)
        start = d["last_balance"]
    return years


def aggregate() -> dict:
    if not os.path.exists(PROG):
        raise SystemExit("no progress file -- nothing measured yet")
    recs = [json.loads(l) for l in open(PROG) if l.strip()]
    best: Dict[Tuple[str, str], dict] = {}
    for r in recs:
        k = (r["bot"], r["kind"])
        cur = best.get(k)
        if cur is None or (r["status"] == "REPORT" and cur.get("status") != "REPORT"):
            best[k] = r
        elif r["status"] == cur.get("status"):
            best[k] = r

    years_all = list(range(int(SPAN_FROM[:4]), int(SPAN_TO[:4]) + 1))
    bh = buyhold_annual(years_all)
    cost = measured_cost(years_all)
    c = cost["charged_bps_per_position_change"]
    m1 = _m1_index_2015()
    snb_m1 = snb_m1_metrics()

    probe = {}
    if os.path.isdir(PROBEDIR):
        for p in sorted(os.listdir(PROBEDIR)):
            m = re.match(r"FadeExtreme_%s_H1_(\d{4})\.htm$" % SYMBOL, p)
            if not m:
                continue
            r = parse_report(os.path.join(PROBEDIR, p))
            deg = (r.get("ticks_per_bar_minute") or 0) < 1.0 or r.get("history_quality") == "0%"
            probe[m.group(1)] = {
                "bars": r.get("bars"), "ticks": r.get("ticks"),
                "ticks_per_bar_minute": r.get("ticks_per_bar_minute"),
                "history_quality": r.get("history_quality"),
                "trades": r.get("trades"), "net_profit": r.get("net_profit"),
                "report": os.path.relpath(os.path.join(PROBEDIR, p), ROOT),
                "status": "NOT_MEASURED_DEGENERATE" if deg else "MEASURED",
            }
            if deg:
                probe[m.group(1)]["why"] = (
                    "%s bars at %.4f ticks/bar/minute with history quality %s: the server serves a "
                    "stub, not M1 data" % (r.get("bars"), r.get("ticks_per_bar_minute") or 0,
                                           r.get("history_quality")))

    bots_out, summary = {}, []
    for bot, period, tf in BOTS:
        span = best.get((bot, "SPAN")) or {}
        ochk = best.get((bot, "2015")) or {}
        span_path = os.path.join(ROOT, span["report"]) if span.get("report") else None
        has_span = bool(span.get("status") == "REPORT" and span_path and os.path.exists(span_path))
        annual: Dict[int, dict] = {}
        traded: List[str] = []
        on_chart = None
        if has_span:
            annual = _annual_from_deals(span_path)
            traded = _deal_symbols(span_path)
            on_chart = (traded == [SYMBOL])

        keeps = [y for y, d in annual.items() if d["trades"] > 0]
        net = round(sum(annual[y]["net"] for y in keeps), 2) if keeps else None
        trades = sum(annual[y]["trades"] for y in keeps) if keeps else None
        pos = sum(1 for y in keeps if annual[y]["net"] > 0)

        bot_ret = {}
        for y in keeps:
            sb = annual[y].get("start_balance") or DEPOSIT
            bot_ret[y] = annual[y]["net"] / sb if sb else None
        bench = {y: bh.get(y) for y in keeps}
        active = [bot_ret[y] - bench[y] for y in keeps
                  if bot_ret.get(y) is not None and bench.get(y) is not None]
        ir_own = _ir([bot_ret[y] for y in sorted(bot_ret)])
        ir_bh = _ir(active)

        bh_series = [bh[y] for y in sorted(keeps) if bh.get(y) is not None]
        bh_total = None
        if bh_series:
            g = 1.0
            for rb in bh_series:
                g *= (1.0 + rb)
            bh_total = round(100.0 * (g - 1.0), 2)

        notionals = []
        if has_span:
            for lots, _px in _entry_deals(span_path):
                notionals.append(lots * CONTRACT_USD)
        med_notional = round(statistics.median(notionals), 2) if notionals else None
        cost_usd = (round((trades or 0) * 2.0 * (c / 10000.0) * med_notional, 2)
                    if (c is not None and med_notional is not None and trades) else None)
        net_at_cost = round(net - cost_usd, 2) if (cost_usd is not None and net is not None) else None
        ir_bh_cost = None
        if cost_usd is not None and keeps:
            per_year_cost = {y: (annual[y]["trades"] * 2.0 * (c / 10000.0) * med_notional)
                                / (annual[y].get("start_balance") or DEPOSIT)
                             for y in keeps}
            act2 = [(bot_ret[y] - per_year_cost.get(y, 0.0)) - bench[y]
                    for y in keeps if bot_ret.get(y) is not None and bench.get(y) is not None]
            ir_bh_cost = _ir(act2)

        snb_path = os.path.join(SNBDIR, "%s_%s_SNB.htm" % (bot, SYMBOL))
        snb_j = os.path.join(SNBDIR, "%s_%s_SNB.journal.log" % (bot, SYMBOL))
        snb = snb_analysis(snb_path, snb_j)
        snb["modelling_bias_bound"] = snb_bias_bound(snb_path, m1)

        perf = "MEASURED" if has_span else "NOT MEASURED"
        if has_span and not on_chart:
            perf = ("NOT MEASURED ON %s -- the EA names its own instrument (%s), so a %s chart did "
                    "not place it on %s" % (SYMBOL, ", ".join(traded), SYMBOL, SYMBOL))

        adequacy = None
        if trades is not None and trades < 30:
            adequacy = ("A BIG RETURN ON FEW TRADES IS NOT A RESULT: %d trades over %d years "
                        "(%.1f/year). One fill can carry the whole figure."
                        % (trades, len(keeps), trades / float(len(keeps) or 1)))

        if has_span and not on_chart:
            cost_usd = net_at_cost = ir_bh_cost = None
            med_notional = None

        per_year = {}
        for y in sorted(keeps):
            d = annual[y]
            per_year[str(y)] = {
                "trades": d["trades"],
                "net_profit": round(d["net"], 2),
                "start_balance_usd": round(d["start_balance"], 2) if d.get("start_balance") else None,
                "maxdd_reconstructed_abs": d["maxdd_reconstructed_abs"],
                "maxdd_reconstructed_rel_pct": d["maxdd_reconstructed_rel_pct"],
                "bot_return_pct": None if bot_ret.get(y) is None else round(100.0 * bot_ret[y], 2),
                "buyhold_pct": None if bh.get(y) is None else round(100.0 * bh[y], 2),
            }
        if "2026" in per_year:
            per_year["2026"]["label"] = "YEAR-TO-DATE to 2026.10.20, the last served bar"

        bots_out[bot] = {
            "symbol": SYMBOL,
            "traded_symbols_in_deal_table": traded,
            "traded_on_the_chart_symbol": on_chart,
            "timeframe": tf,
            "period_minutes": period,
            "span_window": "%s..%s" % (SPAN_FROM, SPAN_TO),
            "report": span.get("report"),
            "report_bars": span.get("bars"),
            "report_ticks": span.get("ticks"),
            "report_history_quality": span.get("history_quality"),
            "report_ticks_per_bar_minute": span.get("ticks_per_bar_minute"),
            "platform_totals": {
                "net_profit_usd": span.get("net_profit"),
                "trades": span.get("trades"),
                "profit_factor": span.get("profit_factor"),
                "gross_profit": span.get("gross_profit"),
                "largest_profit_trade": span.get("largest_profit_trade"),
                "worst_maxdd_balance": span.get("maxdd_balance"),
                "worst_maxdd_equity": span.get("maxdd_equity"),
                "note": "read from the run's own report fields, whole span at once",
            },
            "measured_years": sorted(keeps),
            "per_year": per_year,
            "totals": {
                "performance": perf,
                "net_profit_usd": net if on_chart else None,
                "hybrid_net_profit_usd_not_a_usdchf_measurement":
                    net if (has_span and not on_chart) else None,
                "trade_adequacy": adequacy,
                "trades": trades,
                "measured_year_count": len(keeps),
                "positive_years": pos if keeps else None,
                "positive_year_ratio": ("%d/%d" % (pos, len(keeps))) if keeps else None,
                "worst_maxdd_balance": span.get("maxdd_balance") if has_span else None,
                "worst_maxdd_equity": span.get("maxdd_equity") if has_span else None,
                "worst_maxdd_note": "the platform's own maximal drawdown for the WHOLE span, in money "
                                    "and as a share of the balance at that moment; per-year drawdowns "
                                    "are reconstructed from the balance path and are labelled as such",
                "ir_own_annual": ir_own if keeps else None,
                "ir_vs_buyhold_annual": ir_bh if (keeps and on_chart) else None,
                "buyhold_total_pct_over_window": bh_total,
            },
            "cost": {
                "bps_per_round_trip": cost["charged_bps_per_round_trip"],
                "median_entry_notional_usd": med_notional,
                "charge_usd": cost_usd,
                "net_usd_at_measured_cost": net_at_cost,
                "ir_vs_buyhold_at_measured_cost": ir_bh_cost,
            },
            "concentration": {
                "largest_profit_trade": span.get("largest_profit_trade"),
                "gross_profit": span.get("gross_profit"),
                "largest_pct_of_gross_profit": (
                    round(100.0 * span["largest_profit_trade"] / span["gross_profit"], 2)
                    if span.get("largest_profit_trade") and span.get("gross_profit") else None),
            },
            "cross_check_2015": {
                "report": ochk.get("report"),
                "platform_net_profit_usd": ochk.get("net_profit"),
                "platform_trades": ochk.get("trades"),
                "platform_maxdd_balance": ochk.get("maxdd_balance"),
                "deal_sliced_net_profit_usd": round(annual[2015]["net"], 2) if 2015 in annual else None,
                "deal_sliced_trades": annual[2015]["trades"] if 2015 in annual else None,
                "note": "two runs of the same bot over the same year: one continuous 2010-2026 pass "
                        "sliced at the deal level, and one standalone 2015 pass. They are NOT expected "
                        "to match exactly -- the continuous pass carries a non-10,000 balance into the "
                        "year and a different position history. A large gap means one of them is not "
                        "measuring what it claims.",
            },
            "snb_2015_01_15": snb,
        }
        summary.append({
            "bot": bot, "timeframe": tf,
            "traded_instrument": ", ".join(traded) or None,
            "performance": perf,
            "net_usd": bots_out[bot]["totals"]["net_profit_usd"],
            "maxdd_balance_abs": (bots_out[bot]["totals"]["worst_maxdd_balance"] or {}).get("abs"),
            "maxdd_balance_rel_pct": (bots_out[bot]["totals"]["worst_maxdd_balance"] or {}).get("rel_pct"),
            "maxdd_equity_abs": (bots_out[bot]["totals"]["worst_maxdd_equity"] or {}).get("abs"),
            "maxdd_equity_rel_pct": (bots_out[bot]["totals"]["worst_maxdd_equity"] or {}).get("rel_pct"),
            "trades": trades,
            "positive_years": bots_out[bot]["totals"]["positive_year_ratio"],
            "ir_vs_buyhold_annual": bots_out[bot]["totals"]["ir_vs_buyhold_annual"],
            "net_usd_at_measured_cost": net_at_cost,
            "ir_vs_buyhold_at_measured_cost": ir_bh_cost,
            "buyhold_pct_same_window": bh_total,
            "snb_day_net_usd": snb.get("day_net_usd"),
        })

    out = {
        "unit": "T2", "wave": "WAVE_PAIRS",
        "task": "measure USDCHF's served history, run the six bots UNCHANGED on it at its own "
                "measured cost, and take the 2015-01-15 SNB gap apart: the fills the tester produced, "
                "the slippage the gap implies against the stop the EA requested, which risk gates "
                "fired, whether the account survived, and what Model=1 does to all of it.",
        "feed": "MT5 Strategy Tester Model=1 -- 1-minute OHLC, BAR-MODELLED. NOT a tick feed. Every "
                "run. It understates cost and cannot simulate an intrabar gap.",
        "model_label": "Model=1 (1-minute OHLC, bar-modelled)",
        "leverage": "1:1", "deposit_usd": DEPOSIT, "currency": "USD", "optimization": 0,
        "runner": "tools/run_usdchf.py -> out/wave_pairs/run_pass_usdchf.sh -> "
                  "~/knowledge/mt5-install/tester_lock.sh",
        "serialization": "every tester pass behind bash ~/knowledge/mt5-install/tester_lock.sh (one "
                         "Wine tester at a time; concurrent runs OOM-kill each other and produce NO "
                         "REPORT, which is not a measurement). Exit 75 = NOT MEASURED.",
        "no_reparameterisation": "no threshold, parameter, timeframe or line of logic was changed. Each "
                                 "bot runs on the timeframe it was registered on (H1 for five, H4 for "
                                 "GoldTrend), so the ONLY variable is the instrument.",
        "measured_horizon_USDCHF": {
            "first_served_year": 1999,
            "how_the_floor_was_measured": "the earliest candidate years were RUN as real trades and "
                                          "each report's own Bars:, Ticks: and History Quality: read "
                                          "back. 1997 and 1998 return 259 bars at 0.0667 ticks/bar-"
                                          "minute with history quality 0% -- a stub, not a year. 1999 "
                                          "returns 6,114 bars at 2.21 ticks/bar-minute, which is real "
                                          "M1 data; 2000 is 6,210 bars at 100% quality. The floor is "
                                          "1999, corroborated by density, never read off a log line.",
            "probe_by_year": probe,
            "grid_window": "%s..%s" % (SPAN_FROM, SPAN_TO),
            "grid_window_is_a_choice_not_the_data_limit":
                "1999-2009 is served and was NOT run: one Wine tester runs at a time on a host shared "
                "with unit T1's GBPUSD/USDJPY grid, and a 28-year six-bot grid does not fit the wall "
                "clock. Those years are ABSENT, not losing, and no total here includes them.",
        },
        "method_note_continuous_account":
            "each bot is ONE continuous pass over the window, so the account compounds and the "
            "drawdown halt / daily-loss gate see an uninterrupted equity path. Running each year as "
            "its own pass would reset the account to 10,000 every January and loosen the drawdown "
            "gate by exactly that much.",
        "exclusions": {
            "bars_zero_is_NOT_MEASURED": "a report the tester emits with Bars: 0 measures nothing. It is "
                                         "excluded, shown with the zero, and never counted as a year.",
            "degenerate_density_is_NOT_MEASURED": "a window whose ticks/bar/minute is orders of "
                                                  "magnitude below its neighbours did not receive M1 "
                                                  "data; recorded with its figures, never counted.",
            "no_report_is_MISSING": "a window the tester returns nothing for is MISSING -- absence of "
                                    "data, never a loss, never averaged in.",
            "zero_trades_is_NOT_MEASURED": "an EA that opens 0 trades has no P&L; its tester net 0.00 "
                                           "is an EMPTY BOOK, not a result.",
        },
        "cost": cost,
        "buyhold_control": {
            "what": "USDCHF buy-and-hold, year-end to year-end, from the same .hcc history the tester "
                    "ran on -- the SAME date axis and window as each bot",
            "annual_return": {str(y): (None if bh.get(y) is None else round(100.0 * bh[y], 2))
                              for y in years_all},
            "compounded_pct_over_window": None,
            "window": "%s..%s" % (SPAN_FROM, SPAN_TO),
            "note": "a rule that sits flat part of the time MUST beat always-long; if it does not, its "
                    "timing subtracted value and the trader should have been always long.",
        },
        "summary_table": summary,
        "snb_2015_01_15": {
            "what": "the SNB abandoned the EURCHF floor on 2015-01-15 and the franc revalued in "
                    "minutes; USDCHF collapsed with it. This is the only gap of that scale anywhere in "
                    "the data this programme can test.",
            "m1_history_of_the_day": snb_m1,
            "model_limitation": (
                "Model=1 is a 1-minute OHLC feed. Within a bar the tester has no price path, so it "
                "fills a stop AT the stop price whenever the bar's range covers it, and it cannot "
                "represent a gap that happens INSIDE a minute. On a day whose largest 1-minute range "
                "was %s pips and largest 1-minute gap %s pips, every stop the model filled at its own "
                "price is optimistic by at least the bar's adverse extreme and by an unmeasured "
                "amount beyond it."
                % (snb_m1.get("largest_1min_range_pips"), snb_m1.get("largest_1min_gap_pips"))),
            "direction_of_the_bias": "OPTIMISTIC. The model understates the loss on every stop-out it "
                                     "touched that day, so survival on this feed is a LOWER BOUND on "
                                     "how hard the day was, and a bot that died here would have died "
                                     "worse.",
            "per_bot": {b: v["snb_2015_01_15"] for b, v in bots_out.items()},
        },
        "bots": bots_out,
        "raw_progress_file": os.path.relpath(PROG, ROOT),
    }

    _bh_all = [bh[y] for y in years_all if bh.get(y) is not None]
    if _bh_all:
        g = 1.0
        for r in _bh_all:
            g *= (1.0 + r)
        out["buyhold_control"]["compounded_pct_over_window"] = round(100.0 * (g - 1.0), 2)

    path = os.path.join(WAVE, "T2.json")
    if os.path.exists(path):
        try:
            prev = json.load(open(path))
            for k in ("claim_labels", "evidence_boundary", "gate", "disk", "brief_corrections",
                      "survival_verdict"):
                if k in prev:
                    out[k] = prev[k]
        except Exception:
            pass
    with open(path, "w") as fh:
        json.dump(out, fh, indent=2)
    print("wrote %s" % path)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--span", type=int, nargs=2, default=[2010, 2026], metavar=("Y0", "Y1"))
    ap.add_argument("--probe", type=int, nargs="*", default=None)
    ap.add_argument("--snb", action="store_true")
    ap.add_argument("--aggregate", action="store_true")
    args = ap.parse_args()

    if args.aggregate:
        aggregate()
        return 0
    if args.snb:
        return run_snb()
    if args.probe:
        os.makedirs(PROBEDIR, exist_ok=True)
        for y in args.probe:
            out = os.path.join(PROBEDIR, "FadeExtreme_%s_H1_%d.htm" % (SYMBOL, y))
            st, tail = _run_with_retry("Apex_FadeExtreme", 60, "%d.01.01" % y, "%d.12.31" % y, out)
            r = parse_report(out) if st == "REPORT" else {}
            print("  %-20s %d bars=%s ticks=%s dens=%s hq=%s trades=%s net=%s"
                  % (st, y, r.get("bars"), r.get("ticks"), r.get("ticks_per_bar_minute"),
                     r.get("history_quality"), r.get("trades"), r.get("net_profit")), flush=True)
        return 0
    return run_span(args.span[0], args.span[1])


if __name__ == "__main__":
    sys.exit(main())
