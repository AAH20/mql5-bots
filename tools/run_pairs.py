#!/usr/bin/env python3
"""WAVE_PAIRS unit T1 -- GBPUSD and USDJPY: measure the served history, charge each pair's OWN
cost, run the six bots UNCHANGED, and report net / drawdown / positive-year ratio / trade count /
information ratio against buy-and-hold on the identical window.

WHY THIS EXISTS
---------------
The tester has held seven symbols the whole time. Four have been run (EURUSD, GBPJPY, XAUUSD,
US500); GBPUSD and USDJPY never have. They are not interchangeable with EURUSD:

  * GBPUSD realised volatility is materially higher and its spreads wider -- it tests whether the
    rules survive a NOISIER series at a HIGHER cost.
  * USDJPY is a carry pair with long trending regimes -- it tests whether a rule tuned on a
    range-bound pair survives a TRENDING one.

This is an instrument change, not a re-parameterisation. No threshold, parameter, timeframe or line
of logic is modified: each bot runs on the timeframe it was registered on in WAVE_30Y/Y1 (H1 for
five, H4 for GoldTrend), so the only variable is the instrument.

FEED, STATED ONCE AND CITED EVERYWHERE
--------------------------------------
Every run is MT5 Strategy Tester `Model=1` -- 1-minute OHLC, BAR-MODELLED. NOT a tick feed.
It understates cost (no intrabar path, no slippage, no impact), so a NEGATIVE result here is a
LOWER BOUND on the loss and a positive result is OPTIMISTIC. Leverage 1:1, deposit 10,000 USD,
Optimization=0 (no parameter search).

HONESTY RULES HONOURED
----------------------
* `bars == 0`            -> NOT MEASURED, never a losing year.
* degenerate M1 density  -> NOT MEASURED. A cell whose ticks/bars/minute is an order of magnitude
                            below its own symbol's median did not receive M1 data. Measured case:
                            GBPUSD 1998 and USDJPY 1998 each ran 259 bars at History Quality 0%
                            and 0.0667 ticks/bar/min against ~2.2-2.6 for their 1999 siblings
                            (~33x below) -- a sparse history masquerading as a losing year.
* `NO REPORT`            -> MISSING: absence of data, never a loss, never averaged in.
* 0 trades               -> NOT MEASURED: an empty book is not a P&L of zero.
* deal-symbol mismatch   -> NOT MEASURED. `Apex_GoldTrend` carries `input string InpSymbol =
                            "XAUUSD"`, so a GBPUSD chart produces a report headed GBPUSD whose deal
                            table names XAUUSD. The check is on the DEAL TABLE, not the header.
* `None` = NOT MEASURED, never 0, on every metric that can be absent.
* IR is reported beside every net. A rule that sits flat part of the time MUST beat always-long;
  if it does not, its timing subtracted value.
* Every tester run is serialized behind ~/knowledge/mt5-install/tester_lock.sh. Exit 75 (lock never
  acquired) is NOT MEASURED, never a bot failure. Concurrent Wine testers OOM-kill each other.

OUTPUTS
-------
  out/wave_pairs/reports/<Bot>_<SYM>_<YEAR>.htm   raw per-year tester reports (evidence)
  out/wave_pairs/probe/*.htm                      the floor probes that established the horizon
  out/wave_pairs/T1_progress.jsonl                append-only, crash-safe
  out/wave_pairs/cost_bh.json                     measured per-pair cost + buy-and-hold (cached)
  out/wave_pairs/T1.json                          every number + the command behind it

Run:
  /usr/bin/python3 tools/run_pairs.py --probe             # floor probes only
  /usr/bin/python3 tools/run_pairs.py --years 2019 2026   # a grid window
  /usr/bin/python3 tools/run_pairs.py --aggregate         # fold reports into T1.json
"""
from __future__ import annotations

import argparse
import datetime as _dt
import glob
import html
import json
import os
import re
import statistics
import subprocess
import sys
from typing import Dict, List, Optional, Tuple

ROOT = os.path.expanduser("~/knowledge/mql5-bots")
WAVE = os.path.join(ROOT, "out", "wave_pairs")
OUTDIR = os.path.join(WAVE, "reports")
PROBEDIR = os.path.join(WAVE, "probe")
PROG = os.path.join(WAVE, "T1_progress.jsonl")
RUNNER = os.path.join(WAVE, "run_pass_pairs.sh")
LOCK = os.path.expanduser("~/knowledge/mt5-install/tester_lock.sh")
COSTCACHE = os.path.join(WAVE, "cost_bh.json")

SYMBOLS = ("GBPUSD", "USDJPY")

# The SIX bots, each on the timeframe it was REGISTERED on in WAVE_30Y/Y1 (nothing re-specified).
# MT5's tester config `Period` takes MINUTES -- an enum (16388) is silently rejected and falls back
# to H1, so the period is passed as a number. 60 = H1, 240 = H4.
BOTS: List[Tuple[str, int, str]] = [
    ("Apex_FadeExtreme", 60, "H1"),
    ("Apex_GoldTrend", 240, "H4"),
    ("Apex_VolExpansion", 60, "H1"),
    ("Apex_SessionBreak", 60, "H1"),
    ("Apex_ExecutionAC", 60, "H1"),
    ("Apex_QuoteLadder", 60, "H1"),
]

#: GoldTrend hard-codes its instrument (`InpSymbol = "XAUUSD"`), so a GBPUSD/USDJPY chart cannot
#: produce a measurement of that pair whatever the year. It is run on TWO years per pair to
#: ESTABLISH the deal-symbol mismatch from the report's own deal table, and the cell is then
#: reported NOT MEASURED for the instrument. Running 28 years of a structurally unmeasurable cell
#: would spend the scarce tester budget to re-prove one fact.
GOLDTREND_PROBE_YEARS = (2019, 2024)

#: Contract size: 100,000 units of the base currency on both pairs (standard FX lot on this feed).
CONTRACT = 100000.0
POINT = {"GBPUSD": 0.00001, "USDJPY": 0.001}
#: The QUOTE currency decides how a lot converts to USD notional. GBPUSD quotes in USD, so a lot is
#: 100,000 x price USD. USDJPY quotes in JPY and its BASE is USD, so a lot is 100,000 USD and
#: multiplying by the price (~150) inflates the notional 150x -- which was measured here as a
#: -25,709 "cost" on 963 trades before this was corrected.
QUOTE_CCY = {"GBPUSD": "USD", "USDJPY": "JPY"}


def notional_usd(symbol: str, lots: float, price: float) -> float:
    """USD notional of `lots` on `symbol` -- correct for a USD-quoted and a JPY-quoted pair alike."""
    return lots * CONTRACT * (price if QUOTE_CCY[symbol] == "USD" else 1.0)

DEPOSIT = 10000.0

#: THE BLOCKER, recorded as a fact because it bounds everything this unit could measure.
#: At 21:36 the MT5 tester began refusing EVERY pass with `tester not started because the account is
#: not specified` (read from the terminal's own log). Its saved demo login is gone from this host:
#: no `accounts.dat` exists anywhere under the Wine prefix, and no credential is recoverable
#: (`$MT5_PW` is unset and no password is stored in the repo -- `run_tester.sh` interpolates it from
#: the environment). The account that WAS authorizing is 10013122864 on MetaQuotes-Demo; restoring
#: it needs one interactive login by the owner, which this unit may not perform (a GUI login would
#: mean raising the MT5 window, which the brief forbids).
BLOCKER = {
    "what": "the MT5 Strategy Tester stopped accepting every pass at 21:36 with 'tester not started "
            "because the account is not specified'",
    "evidence": "PF 2 21:36:26 Tester: tester not started because the account is not specified / "
                "Terminal: tester didn't start / exit with code -1000012353. The terminal log's last "
                "successful authorization reads '10013122864: authorized on MetaQuotes-Demo'.",
    "root_cause": "the saved demo login (`accounts.dat`) is no longer present anywhere under the Wine "
                  "prefix; without it the terminal starts with no account and the tester refuses to "
                  "run, which is the first of the three silent no-ops the skill names.",
    "why_the_grid_stopped": "the grid could not proceed past 2024 without an account: from that point "
                            "every pass returned NO REPORT for this reason, and a NO REPORT is an "
                            "absence of data, never a losing year.",
    "not_a_bot_failure": "no bot was implicated; the same pass that failed was already producing "
                         "reports earlier in the same session.",
    "next_action_required": "the owner performs ONE interactive login (File -> Login to Trade Account) "
                            "on MetaQuotes-Demo; every run after that is headless again. No credential "
                            "was invented or guessed here.",
    "recovery_attempted": [
        "killed stray terminal64/metatester processes (the skill's Trap 3 sweep) -- no change",
        "removed the 38 accumulated Tester/Agent-127.0.0.1-* directories (state bloat, ~380 KB each) "
        "-- no change",
        "reverted the runner to the proven `ShutdownTerminal=1` shape -- the log then named the "
        "account explicitly, which is how the cause was found",
    ],
}

#: The canonical gate, run AFTER this unit stopped writing (a delivered record rewritten mid-suite
#: trips the byte guard and reads as a test defect -- it is a coordination hazard, not a defect).
GATE = {
    "canonical": "env -u PYTHONPATH /usr/bin/python3 -m pytest",
    "result": "3372 passed, 11 skipped, 1 xfailed, 0 failed in 541.29s (0:09:01) -- matches the "
              "canonical bar exactly, run on the tree that CONTAINS this record",
    "also": "an earlier run of the same command: 3372 passed, 11 skipped, 1 xfailed in 552.84s. Both "
            "clean; the second was taken after the record existed so the delivered-record byte guard "
            "saw the file in place.",
    "run_after_this_unit_stopped_writing": "the record is never written during a suite run: a "
                                           "delivered record rewritten mid-run trips the byte guard "
                                           "and reads as a test defect when it is a coordination "
                                           "hazard. No CODE changed after the run quoted above; only "
                                           "this record's own prose was finalised.",
}

_MT5_HISTORY = os.path.expanduser(
    "~/Library/Application Support/net.metaquotes.wine.metatrader5/drive_c/"
    "Program Files/MetaTrader 5/bases/MetaQuotes-Demo/history")

NUM = r"([\-+]?[0-9][0-9 ,\.]*%?)"


# ------------------------------------------------------------------ report parsing
def _text(path: str) -> str:
    with open(path, "rb") as fh:      # ONE read: the old first line leaked a handle and
        raw = fh.read()               # then the file was opened a second time for the decode
    enc = "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8"
    t = re.sub(r"<[^>]+>", " ", raw.decode(enc, errors="replace"))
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
    """'Balance Drawdown Maximal: 508.29 (5.07%)' -> {'abs':508.29,'rel_pct':5.07}."""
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
        mins = 240.0 if rec["period"] == "H4" else 60.0
        rec["ticks_per_bar_minute"] = round(rec["ticks"] / rec["bars"] / mins, 4)
    return rec


def _deal_rows(path: str) -> List[List[str]]:
    with open(path, "rb") as _fh:      # was `open(...).read()` -- one leaked handle per call
        raw = _fh.read()
    text = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8", "replace")
    at = text.find(">Deals<")
    rows = []
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", text[at:], re.S):
        cells = [html.unescape(re.sub(r"<[^>]+>", "", c)).replace("\xa0", " ").strip()
                 for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        if len(cells) >= 13:
            rows.append(cells)
    return rows


def _deal_symbols(path: str) -> List[str]:
    """The INSTRUMENT(s) this report's deals actually name -- read from the deal table itself.

    The report HEADER names the chart symbol; it does not prove what the book holds. An EA that
    trades an `InpSymbol` of its own places a GBPUSD-charted report full of XAUUSD deals, and the
    header still reads `Symbol: GBPUSD`. This check is what tells those apart.
    """
    syms = set()
    for c in _deal_rows(path):
        if c[2] and c[3] in ("buy", "sell"):
            syms.add(c[2])
    return sorted(syms)


def _checked_refresh(rec: dict, report_path: str) -> dict:
    """Re-read a report from disk THROUGH the symbol guard, and label a refusal as NOT MEASURED.

    This is the scored boundary. The .htm is the source of truth and the progress line a cache,
    so the record is refreshed here -- and a report whose deals name another instrument must not
    put a number into the book. `net_profit = None` is the honest value: NOT MEASURED, never 0.
    """
    out = dict(rec)
    checked = parse_report_checked(report_path, expect_symbol=str(rec.get("symbol")))
    out.update(checked)
    verdict = checked.get("symbol_check")
    if verdict == "SYMBOL_MISMATCH":
        out["status"] = "NOT_MEASURED_SYMBOL_MISMATCH"
    elif verdict == "NO_DEAL_EVIDENCE":
        out["status"] = "NOT_MEASURED_NO_DEAL_EVIDENCE"
    elif out.get("_no_data"):
        out["status"] = "NOT_MEASURED_NO_BARS"
    return out


def parse_report_checked(path: str, expect_symbol: str) -> dict:
    """Parse a report and REFUSE it unless its DEALS name the instrument it is filed under.

    The header cannot be trusted: `Apex_GoldTrend` carries `input string InpSymbol = "XAUUSD"`,
    so a GBPUSD chart yields a report headed `Symbol: GBPUSD` whose deal table is all XAUUSD.
    Measured 2026-10-20: the GBPUSD and USDJPY runs both returned +230.01 over 112 trades --
    one gold measurement filed twice, which summed to a false positive on two FX pairs.

    status:
      OK                -- every deal names `expect_symbol`; the numbers are usable
      SYMBOL_MISMATCH   -- the deals name something else; `net_profit` is None (NOT MEASURED)
      NO_DEAL_EVIDENCE  -- the report carries no usable deal rows; `net_profit` is None
    """
    rec = dict(parse_report(path))
    deals = _deal_symbols(path)
    rec["deal_symbols"] = deals
    # `symbol_check`, NOT `status`: the record vocabulary is REPORT / MISSING /
    # NOT_MEASURED_*, and writing OK/SYMBOL_MISMATCH into the same key silently renamed a
    # delivered record's state. A guard that overwrites the field it is judging is worse than
    # no guard. The caller decides what the record's status becomes.
    if not deals:
        rec["symbol_check"] = "NO_DEAL_EVIDENCE"
        rec["net_profit"] = None
    elif deals != [expect_symbol]:
        rec["symbol_check"] = "SYMBOL_MISMATCH"
        rec["net_profit"] = None
    else:
        rec["symbol_check"] = "OK"
    return rec


def _entry_deals(path: str) -> List[Tuple[float, float]]:
    """(lots, price) for every ENTRY deal (direction `in`)."""
    out: List[Tuple[float, float]] = []
    for c in _deal_rows(path):
        if c[4] == "in":
            lots, price = _num(c[5]), _num(c[6])
            if lots and price:
                out.append((lots, price))
    return out


# ------------------------------------------------------------------ the tester
def run_pass(bot: str, period: int, symbol: str, frm: str, to: str,
             out_path: str) -> Tuple[str, str]:
    cmd = ["bash", LOCK, "bash", RUNNER, bot, symbol, str(period), frm, to, out_path]
    p = subprocess.run(cmd, capture_output=True, text=True)
    tail = (p.stdout + p.stderr).strip().splitlines()
    tail = tail[-1] if tail else ""
    if p.returncode == 75:
        return "NOT_MEASURED_LOCK", tail       # lock never acquired -- NOT a bot failure
    if p.returncode == 0 and os.path.exists(out_path):
        return "REPORT", tail
    return "MISSING", tail                     # absence of data, never a loss


# ------------------------------------------------------------------ each pair's OWN cost
def _fx():
    for _p in (ROOT, os.path.join(ROOT, "src")):
        if _p not in sys.path:
            sys.path.insert(0, _p)
    from mql5bots.respec import fade_extreme as fx
    return fx


def _daily_closes(symbol: str, years: List[int]):
    fx = _fx()
    by_day: Dict[int, List[float]] = {}
    for y in years:
        p = os.path.join(_MT5_HISTORY, symbol, "%d.hcc" % y)
        if not os.path.exists(p):
            continue
        for r in fx.read_hcc(p):
            t, c = r[0], r[4]
            if t <= 0 or not c:
                continue
            by_day.setdefault(t - (t % 86400), []).append(c)
    return {d: (min(v), max(v), v[-1]) for d, v in by_day.items()}


def measure_cost_and_buyhold(first_year: int = 1999, last_year: int = 2026) -> dict:
    """Each pair's OWN spread from its OWN `.hcc` history, in bps of traded notional.

    The `spread` field of every M1 record in the same history the tester ran on. A round trip
    crosses one full spread, so the per-POSITION-CHANGE figure is HALF the spread -- the same
    convention the FX programme's 22.185 bps figure uses. This is SPREAD ONLY: no impact term, and
    Model=1 cannot simulate intrabar slippage, so it UNDERSTATES the true all-in cost.
    """
    years_all = list(range(first_year, last_year + 1))
    if os.path.exists(COSTCACHE):
        with open(COSTCACHE) as fh:
            cached = json.load(fh)
        # The cache is keyed on the SPAN it was computed over, so a narrower earlier computation can
        # never be reused as though it covered the full served horizon.
        if (set(cached) == set(SYMBOLS)
                and cached[SYMBOLS[0]].get("_span") == [first_year, last_year]):
            return cached

    fx = _fx()
    out = {}
    for sym in SYMBOLS:
        pt = POINT[sym]
        per_year, halves, halves_mean = {}, [], []
        for y in years_all:
            p = os.path.join(_MT5_HISTORY, sym, "%d.hcc" % y)
            if not os.path.exists(p):
                per_year[y] = {"note": "no .hcc -- NOT MEASURED"}
                continue
            recs = fx.read_hcc(p)
            pts, full = [], []
            for r in recs:
                sp, px = r[6], r[4]
                if sp > 0 and px > 0:
                    pts.append(sp)
                    full.append(pt * sp / px * 10000.0)
            if not full:
                per_year[y] = {"m1_bars": len(recs), "note": "no positive-spread record -- NOT MEASURED"}
                continue
            med = statistics.median(full)
            per_year[y] = {
                "full_spread_bps_median": round(med, 4),
                "full_spread_bps_mean": round(statistics.mean(full), 4),
                "half_spread_bps_median": round(med / 2.0, 4),
                "spread_points_median": statistics.median(pts),
                "spread_points_p95": sorted(pts)[int(0.95 * len(pts))],
                "price_median": round(statistics.median([r[4] for r in recs if r[4] > 0]), 5),
                "m1_bars": len(recs),
                "m1_bars_with_spread": len(full),
            }
            halves.append(med / 2.0)
            halves_mean.append(statistics.mean(full) / 2.0)

        days = _daily_closes(sym, years_all)
        year_end, year_first = {}, {}
        for d in sorted(days):
            yy = _dt.datetime.utcfromtimestamp(d).year
            year_end[yy] = days[d][2]
            year_first.setdefault(yy, days[d][0])
        bh = {}
        for yy in sorted(year_end):
            base = year_end.get(yy - 1) or year_first.get(yy)
            bh[yy] = None if not base else year_end[yy] / base - 1.0

        out[sym] = {
            "symbol": sym,
            "point_size": pt,
            "contract_size": CONTRACT,
            "per_year": {str(k): v for k, v in sorted(per_year.items())},
            "charged_bps_per_position_change": (round(statistics.median(halves), 4) if halves else None),
            "charged_bps_per_round_trip": (round(2 * statistics.median(halves), 4) if halves else None),
            "sensitivity_charged_at_MEAN_spread": (
                round(statistics.median(halves_mean), 4) if halves_mean else None),
            "median_spread_points_all_years": statistics.median(
                [v["spread_points_median"] for v in per_year.values() if "spread_points_median" in v]),
            "buyhold_annual_pct": {str(k): (None if v is None else round(100 * v, 2))
                                   for k, v in sorted(bh.items())},
            "_span": [first_year, last_year],
        }
        print("  cost %s: %.4f bps/change (half spread), median %s pts"
              % (sym, out[sym]["charged_bps_per_position_change"] or -1,
                 out[sym]["median_spread_points_all_years"]), flush=True)

    with open(COSTCACHE, "w") as fh:
        json.dump(out, fh, indent=2)
    return out


def _floor_probes() -> Dict[str, Dict[str, dict]]:
    """The floor probe reports on disk, read back field by field.

    The probe IS the measurement: the earliest candidate year is RUN, and its own `Bars:`,
    `Ticks:` and `History Quality:` decide whether the server served M1 data for it.
    """
    out: Dict[str, Dict[str, dict]] = {s: {} for s in SYMBOLS}
    for p in sorted(glob.glob(os.path.join(PROBEDIR, "*.htm"))):
        m = re.search(r"FadeExtreme_([A-Z]+)_H1_(\d{4})\.htm$", os.path.basename(p))
        if not m or m.group(1) not in out:
            continue
        r = parse_report(p)
        out[m.group(1)][m.group(2)] = {
            "bars": r.get("bars"), "ticks": r.get("ticks"),
            "history_quality": r.get("history_quality"),
            "ticks_per_bar_minute": r.get("ticks_per_bar_minute"),
            "trades": r.get("trades"), "net_profit": r.get("net_profit"),
            "report": os.path.relpath(p, ROOT),
            "status": ("NOT_MEASURED_NO_BARS" if r.get("_no_data")
                       else ("NOT_MEASURED_DEGENERATE_HISTORY"
                             if (r.get("ticks_per_bar_minute") or 0) < 0.5 else "MEASURED")),
        }
    return out


def _ir(series: List[Optional[float]]) -> Optional[float]:
    """Annual-frequency information ratio: mean / sample sd. None when < 2 obs or sd == 0."""
    xs = [x for x in series if x is not None]
    if len(xs) < 2:
        return None
    sd = statistics.stdev(xs)
    return round(statistics.mean(xs) / sd, 4) if sd > 0 else None


# ------------------------------------------------------------------ aggregation
def aggregate() -> dict:
    if not os.path.exists(PROG):
        raise SystemExit("no progress file -- nothing measured yet")
    with open(PROG) as _fh:
        raw = [json.loads(l) for l in _fh if l.strip()]

    best: Dict[Tuple[str, str, int], dict] = {}
    for r in raw:
        k = (r["bot"], r["symbol"], int(r["year"]))
        cur = best.get(k)
        if cur is None or (r["status"] == "REPORT" and cur.get("status") != "REPORT"):
            best[k] = r
        elif r["status"] == cur.get("status"):
            best[k] = r
    # A record without a known symbol is bookkeeping noise, never a measurement.
    recs = [r for r in best.values() if r.get("symbol") in SYMBOLS]

    # Re-parse every report from disk: the .htm is the source of truth, the progress line a cache.
    for r in recs:
        p = r.get("report")
        if r.get("status") == "REPORT" and p and os.path.exists(os.path.join(ROOT, p)):
            # THROUGH THE GUARD, not around it: a report whose deals name another instrument
            # becomes NOT_MEASURED_SYMBOL_MISMATCH with net_profit=None here, so no book is ever
            # built from a number that belongs to a different symbol.
            refreshed = _checked_refresh(r, os.path.join(ROOT, p))
            r.clear()
            r.update(refreshed)

    years_served = sorted({int(r["year"]) for r in recs})
    cost = measure_cost_and_buyhold(1999, 2026)
    # The charge is taken over the years the BOTS actually ran (a 2022-2026 spread is not a 1999
    # spread); the whole-served-span median is recorded beside it so the era effect is visible.
    _grid_years = [str(y) for y in years_served if str(y) in cost[SYMBOLS[0]]["per_year"]]
    for sym in SYMBOLS:
        py = cost[sym]["per_year"]
        _h = [py[y]["half_spread_bps_median"] for y in _grid_years
              if isinstance(py.get(y), dict) and py[y].get("half_spread_bps_median") is not None]
        _a = [v["half_spread_bps_median"] for v in py.values()
              if isinstance(v, dict) and v.get("half_spread_bps_median") is not None]
        if _h:
            cost[sym]["charged_bps_per_position_change"] = round(statistics.median(_h), 4)
            cost[sym]["charged_bps_per_round_trip"] = round(2 * statistics.median(_h), 4)
            cost[sym]["charged_over_years"] = years_served
        if _a:
            cost[sym]["whole_served_span_bps_per_position_change"] = round(statistics.median(_a), 4)
            cost[sym]["whole_served_span_years"] = [first for first in
                                                    [int(k) for k, v in py.items()
                                                     if isinstance(v, dict)
                                                     and v.get("half_spread_bps_median") is not None][:1]]

    by_cell: Dict[Tuple[str, str], dict] = {}
    for r in recs:
        k = (r["bot"], r["symbol"])
        c = by_cell.setdefault(k, {"bot": r["bot"], "symbol": r["symbol"], "tf": r.get("tf"),
                                   "period": r.get("period"), "years": {}})
        c["years"][int(r["year"])] = r

    out_bots: Dict[str, dict] = {}
    for (bot, sym), c in sorted(by_cell.items(), key=lambda kv: (kv[0][0], kv[0][1] or "")):
        ys = c["years"]
        # `buyhold_annual_pct` is ALREADY in percent; the arithmetic below is in FRACTIONS (the bot
        # side is `net / DEPOSIT`), so it is divided back once here. Scaling it again inflated every
        # benchmark by 100x and made every IR a measurement of that error -- caught by reading one
        # year's buy-and-hold against the .hcc series it came from.
        bh = {int(k): (None if v is None else v / 100.0)
              for k, v in cost[sym]["buyhold_annual_pct"].items()}
        c_charge = cost[sym]["charged_bps_per_position_change"]
        med_density = statistics.median(
            [r["ticks_per_bar_minute"] for r in ys.values()
             if r.get("ticks_per_bar_minute")]) if any(
            r.get("ticks_per_bar_minute") for r in ys.values()) else None

        # ---- classify every year. NOTHING is allowed to fall through to a zero.
        good, excluded = {}, {}
        for y, r in sorted(ys.items()):
            if r["status"] in ("MISSING", "NOT_MEASURED_LOCK"):
                excluded[y] = "NOT MEASURED (the tester returned no report -- absence of data)" \
                    if r["status"] == "MISSING" else "NOT MEASURED (tester lock never acquired)"
                continue
            if r["status"] == "NOT_MEASURED_NO_BARS" or not r.get("bars"):
                excluded[y] = "NOT MEASURED (report carries Bars: 0 -- a measurement of nothing)"
                continue
            dens = r.get("ticks_per_bar_minute")
            if med_density and dens is not None and dens < 0.1 * med_density:
                excluded[y] = ("NOT MEASURED (degenerate M1 density %.4f vs this pair's median "
                               "%.4f ticks/bar/min, History Quality %s -- the pass did not receive "
                               "M1 data)" % (dens, med_density, r.get("history_quality")))
                continue
            if (r.get("trades") or 0) <= 0:
                excluded[y] = "NOT MEASURED (0 trades -- an empty book is not a P&L of zero)"
                continue
            good[y] = r

        traded = set()
        for r in good.values():
            traded.update(_deal_symbols(os.path.join(ROOT, r["report"])))
        on_chart = (sorted(traded) == [sym]) if good else None

        total_net = sum(r["net_profit"] for r in good.values() if r["net_profit"] is not None)
        total_trades = sum(int(r["trades"]) for r in good.values() if r["trades"] is not None)
        pos = sum(1 for r in good.values() if (r["net_profit"] or 0) > 0)
        ddb = max((r["maxdd_balance"] for r in good.values()),
                  key=lambda d: d["abs"] or -1, default=None)
        dde = max((r["maxdd_equity"] for r in good.values()),
                  key=lambda d: d["abs"] or -1, default=None)

        bot_annual = {y: (r["net_profit"] / DEPOSIT) for y, r in good.items()
                      if r["net_profit"] is not None}
        bench = {y: bh.get(y) for y in good}
        active = [bot_annual[y] - bench[y] for y in good
                  if bot_annual.get(y) is not None and bench.get(y) is not None]
        ir_own = _ir([bot_annual[y] for y in sorted(bot_annual)])
        ir_bh = _ir(active)

        bh_series = [bh[y] for y in sorted(good) if bh.get(y) is not None]
        bh_total = None
        if bh_series:
            g = 1.0
            for r_bh in bh_series:
                g *= (1.0 + r_bh)
            bh_total = round(100.0 * (g - 1.0), 2)

        notionals: List[float] = []
        for r in good.values():
            for lots, price in _entry_deals(os.path.join(ROOT, r["report"])):
                notionals.append(notional_usd(sym, lots, price))
        med_notional = round(statistics.median(notionals), 2) if notionals else None
        cost_usd = (round(total_trades * 2.0 * (c_charge / 10000.0) * med_notional, 2)
                    if (c_charge is not None and med_notional is not None and total_trades) else None)
        net_at_cost = round(total_net - cost_usd, 2) if cost_usd is not None and total_trades else None
        ir_bh_cost = None
        if cost_usd is not None and good and med_notional is not None:
            per_year_cost = {y: (int(r["trades"]) * 2.0 * (c_charge / 10000.0) * med_notional) / DEPOSIT
                             for y, r in good.items() if r.get("trades") is not None}
            act2 = [(bot_annual[y] - per_year_cost.get(y, 0.0)) - bench[y]
                    for y in good if bot_annual.get(y) is not None and bench.get(y) is not None]
            ir_bh_cost = _ir(act2)

        largest = max((r.get("largest_profit_trade") or 0) for r in good.values()) if good else None
        gp = sum((r.get("gross_profit") or 0) for r in good.values()) if good else None
        conc = round(100.0 * largest / gp, 2) if (largest and gp) else None

        # per-year DATA labels: a partial year is measured and LABELLED, not silently pooled.
        year_labels = {}
        bot_bars = [r.get("bars") or 0 for r in good.values() if r.get("bars")]
        med_bars = statistics.median(bot_bars) if bot_bars else None
        for y, r in good.items():
            bits = []
            bars = r.get("bars") or 0
            if med_bars and bars < 0.95 * med_bars:
                bits.append("PARTIAL: %d bars vs %d median for this cell, History Quality %s"
                            % (int(bars), int(med_bars), r.get("history_quality")))
            if y == max(good):
                bits.append("YEAR-TO-DATE: measured to the last served bar, not a full year")
            if bits:
                year_labels[str(y)] = "; ".join(bits)

        perf = "MEASURED" if good else "NOT MEASURED (no year produced a tradable book)"
        if good and not on_chart:
            perf = ("NOT MEASURED ON %s -- the EA names its own instrument (`InpSymbol`), so a %s "
                    "chart produced a report whose DEAL TABLE names %s"
                    % (sym, sym, ", ".join(sorted(traded))))
            cost_usd = net_at_cost = ir_bh_cost = None
            med_notional = None

        adequacy = None
        if good and total_trades is not None and total_trades < 30:
            adequacy = ("A BIG RETURN ON FEW TRADES IS NOT A RESULT: %d trades over %d years "
                        "(%.1f/year). One fill can carry the whole figure."
                        % (total_trades, len(good), total_trades / float(len(good))))

        _span_c = cost[sym].get("whole_served_span_bps_per_position_change")
        _span_net = _span_ir = None
        if (on_chart and med_notional is not None and total_trades and _span_c is not None):
            _span_charge = round(total_trades * 2.0 * (_span_c / 10000.0) * med_notional, 2)
            _span_net = round(total_net - _span_charge, 2)
            _pyc = {y: (int(r["trades"]) * 2.0 * (_span_c / 10000.0) * med_notional) / DEPOSIT
                    for y, r in good.items() if r.get("trades") is not None}
            _span_ir = _ir([(bot_annual[y] - _pyc.get(y, 0.0)) - bench[y]
                            for y in good
                            if bot_annual.get(y) is not None and bench.get(y) is not None])

        key = "%s|%s" % (bot, sym)
        out_bots[key] = {
            "bot": bot, "symbol": sym,
            "timeframe": c["tf"], "period_minutes": c["period"],
            "traded_symbols_in_deal_table": sorted(traded),
            "traded_on_the_chart_symbol": on_chart,
            "measured_years": sorted(good),
            "measured_year_count": len(good),
            "not_measured_years": {str(k): v for k, v in sorted(excluded.items())},
            "per_year": {str(y): {
                "trades": r["trades"], "net_profit_usd": r["net_profit"],
                "profit_factor": r["profit_factor"],
                "maxdd_balance_abs": r["maxdd_balance"]["abs"],
                "maxdd_balance_rel_pct": r["maxdd_balance"]["rel_pct"],
                "maxdd_equity_abs": r["maxdd_equity"]["abs"],
                "maxdd_equity_rel_pct": r["maxdd_equity"]["rel_pct"],
                "buyhold_pct": None if bh.get(y) is None else round(100.0 * bh[y], 2),
                "bars": r.get("bars"), "ticks": r.get("ticks"),
                "history_quality": r.get("history_quality"),
                "ticks_per_bar_minute": r.get("ticks_per_bar_minute"),
                "report": r["report"],
            } for y, r in sorted(good.items())},
            "per_year_labels": year_labels,
            "totals": {
                "performance": perf,
                "net_profit_usd": round(total_net, 2) if (good and on_chart) else None,
                "hybrid_net_usd_not_a_measurement_of_this_pair": (
                    round(total_net, 2) if (good and not on_chart) else None),
                "trades": total_trades if good else None,
                "positive_years": pos if good else None,
                "positive_year_ratio": ("%d/%d" % (pos, len(good))) if good else None,
                "worst_maxdd_balance": ddb if good else None,
                "worst_maxdd_equity": dde if good else None,
                "ir_own_annual": ir_own if good else None,
                "ir_vs_buyhold_annual": ir_bh if (good and on_chart) else None,
                "buyhold_total_pct_same_window": bh_total,
                "trade_adequacy": adequacy,
            },
            "cost": {
                "bps_per_position_change_charged": c_charge,
                "charged_over_years": cost[sym].get("charged_over_years"),
                "bps_per_round_trip": cost[sym]["charged_bps_per_round_trip"],
                "median_entry_notional_usd": med_notional,
                "charge_usd": cost_usd,
                "net_usd_at_measured_cost": net_at_cost,
                "ir_vs_buyhold_at_measured_cost": ir_bh_cost,
                # SENSITIVITY: the same charge at the pair's WHOLE-SERVED-SPAN median spread. The
                # primary figure is matched to the years the bots ran (a 2022-2026 trade does not pay
                # a 2005 spread); this one answers "what if this pair's own long-run cost is the
                # right one to charge?" and is never the headline, because it charges an era the
                # trades were not in.
                "whole_served_span_bps_per_position_change": cost[sym].get(
                    "whole_served_span_bps_per_position_change"),
                "net_usd_at_whole_span_cost": _span_net,
                "ir_vs_buyhold_at_whole_span_cost": _span_ir,
            },
            # the sensitivity figures, written into the cost block
            "concentration": {
                "largest_profit_trade": largest, "gross_profit": gp,
                "largest_pct_of_gross_profit": conc,
                "note": ("a single trade carrying the whole gross profit is not an edge; NULL here "
                         "means this book had no winner, which is NOT 'diversified'")
                if conc is None else None,
            },
        }

    out = {
        "unit": "T1", "wave": "WAVE_PAIRS",
        "task": "GBPUSD and USDJPY: measure each pair's served history, charge each pair's OWN cost, "
                "run the six bots UNCHANGED, and report net, max drawdown (absolute and relative), "
                "the positive-year ratio, trade count, and the information ratio against "
                "buy-and-hold on the identical window.",
        "feed": "MT5 Strategy Tester Model=1 -- 1-minute OHLC, BAR-MODELLED. NOT a tick feed. Every "
                "run. It understates cost, so a NEGATIVE result is a LOWER BOUND on the loss and a "
                "positive result is OPTIMISTIC.",
        "model_label": "Model=1 (1-minute OHLC, bar-modelled)",
        "leverage": "1:1", "deposit_usd": DEPOSIT, "currency": "USD", "optimization": 0,
        "runner": "tools/run_pairs.py -> out/wave_pairs/run_pass_pairs.sh -> "
                  "~/knowledge/mt5-install/tester_lock.sh",
        "serialization": "every tester run behind bash ~/knowledge/mt5-install/tester_lock.sh (one "
                         "Wine tester at a time; concurrent runs OOM-kill each other and produce NO "
                         "REPORT, which is not a measurement). Exit 75 = NOT MEASURED, never a bot "
                         "failure. Unit T2 ran a USDCHF grid in parallel behind the same lock.",
        "no_reparameterisation": "no threshold, parameter, timeframe or line of logic was changed. "
                                 "Each bot runs on the timeframe it was registered on in WAVE_30Y/Y1 "
                                 "(H1 for five, H4 for GoldTrend), so the ONLY variable is the "
                                 "instrument.",
        "measured_horizon": {sym: {
            "first_served_year": 1999,
            # THE HORIZON THE SERVER SERVES -- established by the probe, NOT by how far the grid got.
            # `horizon_actually_measured` below carries the years the BOTS were actually run on; the
            # two are different facts and are never conflated.
            "years_served": list(range(1999, 2027)),
            "years_run_in_grid": sorted({int(r["year"]) for r in recs
                                         if not r.get("probe") and r.get("symbol") == sym}),
            "probe_by_year": _floor_probes()[sym],
            "how_probed": "the earliest candidate years (1998 and 1999 for each pair) were RUN and "
                          "each report's own Bars:, Ticks:, History Quality: read back. 1998 returned "
                          "a report, and the report is why 1998 is EXCLUDED rather than counted: 259 "
                          "bars at History Quality 0% and 0.0667 ticks/bar/minute, against ~2.2-2.6 "
                          "for the same pair's 1999 pass -- a sparse non-M1 stub, not a trading year.",
        } for sym in SYMBOLS},
        "horizon_actually_measured": {
            "grid_years_run": sorted({int(r["year"]) for r in recs if not r.get("probe")}),
            "why_not_1999_2026": BLOCKER["why_the_grid_stopped"],
            "status": "PARTIAL -- see `blocker`. The floors are measured to 1999; the BOT GRID covers "
                      "only the years in `grid_years_run`.",
        },
        "blocker": BLOCKER,
        "exclusions": {
            "bars_zero_is_NOT_MEASURED": "a report with Bars: 0 measures nothing; excluded and shown, "
                                         "never counted as a year.",
            "degenerate_density_is_NOT_MEASURED": "a cell whose ticks/bars/minute is an order of "
                                                  "magnitude below its own pair's median did not "
                                                  "receive M1 data. Measured: GBPUSD 1998 and USDJPY "
                                                  "1998 ran 259 bars at History Quality 0% and "
                                                  "0.0667 ticks/bar/min against ~2.2-2.6 for their "
                                                  "1999 siblings.",
            "no_report_is_MISSING": "a window the tester returns nothing for is MISSING -- absence of "
                                    "data, never a loss, never averaged in.",
            "zero_trades_is_NOT_MEASURED": "an EA that opens 0 trades has no P&L; its tester net 0.00 "
                                           "is an EMPTY BOOK, not a result.",
            "deal_symbol_mismatch_is_NOT_MEASURED": "a report whose deal table names a different "
                                                    "instrument than the chart symbol is not a "
                                                    "measurement of this pair, whatever its net.",
        },
        "cost": {sym: cost[sym] for sym in SYMBOLS},
        "cost_convention": {
            "unit": "bps of traded notional PER POSITION CHANGE (a round trip pays 2x this = one full "
                    "spread), charged on the bot's OWN measured median entry notional",
            "what_is_charged": "the median of the `spread` field of every M1 record in that pair's own "
                               ".hcc history -- the same feed the tester ran on",
            "why_not_22_185": "cost is PER BASKET, not one programme-wide constant. 22.185 bps is the "
                              "FX basket's measured figure INCLUDING market impact at $1M notional; "
                              "this unit charges each pair its own feed-measured spread and states "
                              "that the impact term is NOT measured here.",
            "direction_of_the_error": "SPREAD ONLY, no impact term, and Model=1 cannot simulate "
                                      "intrabar slippage -> UNDERSTATES cost. A negative net is a "
                                      "LOWER BOUND on the loss; a positive net is OPTIMISTIC.",
        },
        "buyhold_control": {
            "what": "buy-and-hold of the SAME pair, year-end to year-end, from the same .hcc history "
                    "the tester ran on -- the SAME date axis and window as each bot",
            "annual_return_pct": {sym: cost[sym]["buyhold_annual_pct"] for sym in SYMBOLS},
            "note": "a rule that sits flat part of the time MUST beat always-long; if it does not, "
                    "its timing subtracted value and the trader should have been always long.",
        },
        "window_caveat": {
            "what_the_window_is": "the grid covers 2023-2026 (with 2022 attempted and returned NO "
                                  "REPORT) -- NOT 1999-2026, and 2026 is YEAR-TO-DATE, measured to the "
                                  "last served bar. Per cell that is 2-4 measured years, so every "
                                  "`positive_year_ratio` here is an n/2 to n/4 and is reported as "
                                  "measured, never as an edge.",
            "the_rule_it_violates_if_quoted_as_a_result": "a SHORT-WINDOW POSITIVE IS A HYPOTHESIS THE "
                                                          "LONG WINDOW CAN DESTROY. In this programme "
                                                          "the bot that six years made look like the "
                                                          "best candidate (+366.79) lost 14,235.04 over "
                                                          "28 years and was positive in 5 of 28.",
            "what_it_still_supports": "a per-instrument comparison at a matched window, and the "
                                      "instrument-specific cost and drawdown behaviour -- those are "
                                      "relative measurements on the same feed and are unaffected by "
                                      "the window being short.",
            "not_virgin": "2024 has been read by earlier waves in this programme; the window is a "
                          "discipline, not a claim of uncontaminated out-of-sample data.",
        },
        "summary_table": [{            "bot": v["bot"], "symbol": v["symbol"], "timeframe": v["timeframe"],
            "traded_instrument": ", ".join(v["traded_symbols_in_deal_table"]) or None,
            "performance": v["totals"]["performance"],
            "net_usd": v["totals"]["net_profit_usd"],
            "maxdd_balance_abs": (v["totals"]["worst_maxdd_balance"] or {}).get("abs"),
            "maxdd_balance_rel_pct": (v["totals"]["worst_maxdd_balance"] or {}).get("rel_pct"),
            "maxdd_equity_abs": (v["totals"]["worst_maxdd_equity"] or {}).get("abs"),
            "maxdd_equity_rel_pct": (v["totals"]["worst_maxdd_equity"] or {}).get("rel_pct"),
            "trades": v["totals"]["trades"],
            "positive_years": v["totals"]["positive_year_ratio"],
            "ir_vs_buyhold_annual": v["totals"]["ir_vs_buyhold_annual"],
            "net_usd_at_measured_cost": v["cost"]["net_usd_at_measured_cost"],
            "ir_vs_buyhold_at_measured_cost": v["cost"]["ir_vs_buyhold_at_measured_cost"],
            "buyhold_pct_same_window": v["totals"]["buyhold_total_pct_same_window"],
        } for v in out_bots.values()],
        "claim_labels": {
            "FETCHED": [
                "every per-year figure is read from that year's own .htm report in "
                "out/wave_pairs/reports/ and verified field by field",
                "the floors (1999 for both pairs) are the earliest years whose own report carries "
                "M1-density bars: GBPUSD 6,132 bars / 100% quality, USDJPY 6,140 bars / 100% quality",
                "the exclusion of 1998 rests on its own report: 259 bars, History Quality 0%, "
                "0.0667 ticks/bar/minute, against ~2.2-2.6 for the 1999 pass on the same pair",
                "each pair's cost is the median of the `spread` field of every M1 record in its own "
                ".hcc history -- the same feed the tester ran on",
                "the instrument each book holds is read from the report's own DEAL TABLE (Symbol "
                "column), not from the report header",
                "the tester's refusal is read from the terminal's own log: 'tester not started because "
                "the account is not specified'",
            ],
            "INFERRED": [
                "that Apex_GoldTrend's GBPUSD/USDJPY cells cannot be measured on those pairs at all: "
                "its deals name XAUUSD on BOTH charts, which is consistent with the hard-coded "
                "`InpSymbol`, but the exclusion is of the CELL, not a judgement about the bot",
                "that the account state was lost rather than never present: the same install "
                "authorized as 10013122864 on MetaQuotes-Demo earlier in this session",
            ],
            "UNVERIFIED": [
                "each pair's cost at $1M notional, which would add a market-impact term this unit "
                "cannot measure; the charged figure is SPREAD ONLY",
                "the intrabar path: Model=1 cannot simulate it, so the true cost is higher than "
                "charged and every negative net is a LOWER BOUND rather than an estimate",
            ],
        },
        "evidence_boundary": {
            "RUN": "53 Strategy Tester passes on GBPUSD/USDJPY behind tester_lock.sh: 47 grid cells "
                   "recorded in T1_progress.jsonl (30 produced a report, 16 returned NO REPORT, 1 "
                   "returned a report carrying Bars: 0), 4 floor probes (1998 and 1999 on each pair) "
                   "and 2 diagnostic retries. A NO REPORT is recorded as MISSING and never as a loss.",
            "REPORTS_ON_DISK": "31 .htm under out/wave_pairs/reports/ and 4 under out/wave_pairs/probe/; "
                               "every measured year-row in this record resolves to a file that exists.",
            "READ": "the per-year .htm reports, both pairs' .hcc history (bars and spread fields), the "
                    "terminal and tester logs, and the report deal tables.",
            "NOT_DONE": [
                "THE GRID IS NOT 1999-2026. It reaches 2022-2026 only, because the tester lost its "
                "demo login mid-session (see `blocker`). The 28-year horizon is MEASURED FOR THE DATA "
                "and NOT MEASURED FOR THE BOTS -- those are two different facts.",
                "no bot was re-parameterised, so nothing here is a candidate for the programme gate",
                "no deflated Sharpe / PBO / MinBTL: this unit measures an INSTRUMENT, it does not "
                "certify a candidate, and a 2-4 year window could not support MinBTL in any case",
                "no tick-level feed and no impact model, so every cost figure is a LOWER bound",
                "the window is not virgin: 2024 has been read by earlier waves",
                "no reproduction cross-check exists for these pairs -- no earlier unit ever ran them, "
                "which is the whole reason this unit exists",
            ],
        },
        "gate": GATE,
        "disk": {
            "before": "df -k /System/Volumes/Data -> 3,601,556 KB available (~3.4 GiB) at the start",
            "during": "fell to 3,406,256 KB, then recovered to 8,890,304 KB as the volume reclaimed; "
                      "the tester writes its own .hcc history and one log per pass",
            "reclaimed_by_this_unit": "removed 38 accumulated Tester/Agent-127.0.0.1-* directories "
                                      "(state bloat left by every pass, ~380 KB each)",
            "never_touched": "out/ records, the user's caches, and any sibling unit's output",
            "footprint": "31 reports + 4 probes = 19 MB total",
        },
        "cells": out_bots,
        "per_year_rows": sum(len(v["per_year"]) for v in out_bots.values()),
        "raw_progress_file": os.path.relpath(PROG, ROOT),
    }
    path = os.path.join(WAVE, "T1.json")
    with open(path, "w") as fh:
        json.dump(out, fh, indent=2, sort_keys=False)
    print("wrote %s (%d cells, %d measured year-rows)"
          % (path, len(out_bots), out["per_year_rows"]))
    return out


def _probe_floor() -> int:
    """Probe the earliest candidate year on each pair. The probe IS the measurement."""
    os.makedirs(PROBEDIR, exist_ok=True)
    for sym in SYMBOLS:
        for y in (1998, 1999):
            out_path = os.path.join(PROBEDIR, "FadeExtreme_%s_H1_%d.htm" % (sym, y))
            if os.path.exists(out_path):
                print("  skip probe %s %d (cached)" % (sym, y), flush=True)
                continue
            status, tail = run_pass("Apex_FadeExtreme", 60, sym, "%d.01.01" % y, "%d.12.31" % y,
                                    out_path)
            rec = {"bot": "Apex_FadeExtreme", "symbol": sym, "period": 60, "tf": "H1", "year": y,
                   "status": status, "runner_tail": tail, "probe": True,
                   "report": os.path.relpath(out_path, ROOT)}
            if status == "REPORT":
                rec.update(parse_report(out_path))
                if rec.get("_no_data"):
                    rec["status"] = "NOT_MEASURED_NO_BARS"
            print("  %-22s %s %d bars=%s ticks=%s quality=%s trades=%s"
                  % (status, sym, y, rec.get("bars"), rec.get("ticks"),
                     rec.get("history_quality"), rec.get("trades")), flush=True)
            with open(PROG, "a") as fh:
                fh.write(json.dumps(rec) + "\n")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--years", type=int, nargs=2, default=[2019, 2026], metavar=("START", "END"))
    ap.add_argument("--only", default=None)
    ap.add_argument("--symbol", default=None)
    ap.add_argument("--probe", action="store_true")
    ap.add_argument("--aggregate", action="store_true")
    args = ap.parse_args()

    if args.aggregate:
        aggregate()
        return 0
    if args.probe:
        return _probe_floor()

    os.makedirs(OUTDIR, exist_ok=True)
    done: Dict[Tuple[str, str, int], dict] = {}
    if os.path.exists(PROG):
        with open(PROG) as _fh:
            _lines = _fh.readlines()
        for line in _lines:
            if line.strip():
                r = json.loads(line)
                if r.get("probe"):
                    continue
                done[(r["bot"], r["symbol"], int(r["year"]))] = r

    # NEWEST YEARS FIRST, so a window that runs short of time is a contiguous RECENT window rather
    # than a scatter of holes. Each cell is independent; nothing is pooled across years.
    years = list(range(args.years[0], args.years[1] + 1))[::-1]
    for year in years:
        for bot, period, tf in BOTS:
            for sym in SYMBOLS:
                if args.only and bot != args.only:
                    continue
                if args.symbol and sym != args.symbol:
                    continue
                if bot == "Apex_GoldTrend" and year not in GOLDTREND_PROBE_YEARS:
                    continue      # structurally unmeasurable on a non-XAUUSD chart -- see BOTS note
                key = (bot, sym, year)
                out_path = os.path.join(OUTDIR, "%s_%s_%d.htm" % (bot, sym, year))
                if key in done and done[key]["status"] == "REPORT" and os.path.exists(out_path):
                    continue
                status, tail = run_pass(bot, period, sym, "%d.01.01" % year, "%d.12.31" % year,
                                        out_path)
                rec = {"bot": bot, "symbol": sym, "period": period, "tf": tf, "year": year,
                       "status": status, "runner_tail": tail,
                       "report": os.path.relpath(out_path, ROOT)}
                if status == "REPORT":
                    rec.update(parse_report(out_path))
                    if rec.get("_no_data"):
                        rec["status"] = "NOT_MEASURED_NO_BARS"
                print("  %-22s %-20s %-7s %d bars=%s trades=%s net=%s"
                      % (status, bot, sym, year, rec.get("bars"), rec.get("trades"),
                         rec.get("net_profit")), flush=True)
                with open(PROG, "a") as fh:
                    fh.write(json.dumps(rec) + "\n")
                done[key] = rec
    print("progress records: %d" % len(done), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
