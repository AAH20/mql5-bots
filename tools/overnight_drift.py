#!/usr/bin/env python3
"""WAVE_PARAMS / R53 -- ONE pre-registered hypothesis, tested ONCE: is there an FX overnight drift?

THE HYPOTHESIS, declared before the first bar is read and not modified afterwards
---------------------------------------------------------------------------------
In FX the return earned from a session close to the next session open has a mean DIFFERENT from
the return earned from that open to the same day's close -- specifically the overnight leg carries
a POSITIVE drift, because risk is transferred while the market is thin. The rule that tests it is
long-only overnight exposure:

    long at each session close, flat intraday.  Fixed 1.00 lot.  No stop, no target, no condition.

That is the entire rule. Nothing is optimised here: no parameter is swept, no boundary is picked
by looking at a return, and no alternative reading is reported as THE result. ONE trial.
R6 measured the deflated-Sharpe acceptance statistic at n_trials = 1 as 1.000 with at most 3
passing trials, which is why a single pre-declared test is the only kind this programme can still
afford to run. A null is a complete answer; the rule does not get a second try with a better
boundary.

THE SESSION SPLIT -- STATED EXPLICITLY, AND NOT A DATE BOUNDARY
---------------------------------------------------------------
The venue's M1 timeline is server wall-clock and is CONTINUOUS: bars run 00:00..23:59 Monday to
Friday with no daily break (measured -- run ``--profile`` to print it). A calendar close-to-open at
00:00 server is therefore a ONE-MINUTE window that carries no overnight risk at all; measuring it
would be a null by construction, not a test. So the split is a LIQUIDITY window:

    OVERNIGHT  entry at the close of the 21:xx bar (the price at 22:00 server) of day D,
               exit at the OPEN of the 08:00 bar of the next session day.
    INTRADAY   the open of the 08:00 bar to the close of the 21:xx bar, on that same next day.

The two legs TILE exactly: overnight is [22:00 D, 08:00 D+1] and intraday is
[08:00 D+1, 22:00 D+1], so together they are the single 24-hour cycle [22:00 D, 22:00 D+1] with no
gap and no overlap. The decomposition is therefore additive and neither leg is favoured by
construction.

WHY 22:00 AND 08:00 -- AND WHAT WOULD BE DISHONEST ABOUT MOVING THEM
--------------------------------------------------------------------
Both are the venue's own clock and both sit on structure that is MEASURED, not fitted: the mean
absolute 1-minute move per server hour is 0.33-0.73 bps from 00:00 to 08:00 and 0.76-2.14 bps from
09:00 onward, falling back to 0.45-1.00 bps after 22:00 (``--profile``, EURUSD 2010/2015/2021).
22:00 is inside the thin evening; 08:00 is the last thin hour before the step. The boundary was
fixed from that activity profile and then applied unchanged to every instrument and every year.
No other boundary was run. LIMITATION, disclosed rather than buried: the boundary is a fixed
server hour, so for the half of the year in which the venue's clock and the London session are
offset by an hour it lands an hour early or late, and the step sits at 08:00 in the 2010 file but
at 09:00 in the 2021 file.

THE CHARGE
----------
R46 measured this venue's OWN booked swap on EURUSD at 0.079 bps of notional per night, and
measured that the demo schedule charges it on BOTH sides (long 0.068, short 0.090). It is applied
here as a CHARGE AGAINST THE POSITION on every overnight leg, one night per leg. That is the
venue's own weekly arithmetic: five session gaps a week, five charges a week, with the weekend
rolled into the Wednesday triple -- so a Fri22:00 -> Mon08:00 hold pays ONE night, not three.

Usage:
    env -u PYTHONPATH /usr/bin/python3 tools/overnight_drift.py              (report)
    env -u PYTHONPATH /usr/bin/python3 tools/overnight_drift.py --write      (report + record)
    env -u PYTHONPATH /usr/bin/python3 tools/overnight_drift.py --profile    (clock evidence)
    --symbols / --years narrow the SCOPE for a smoke run only; the delivered record uses all.
"""
from __future__ import annotations

import argparse
import datetime
import json
import math
import os
import statistics
import sys
from typing import Any, Dict, List, Optional, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for _p in (os.path.join(_ROOT, "src"), _ROOT, _HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from mql5bots.respec.session_break import parse_hcc_m1        # noqa: E402
from portable_replication import HIST, RANGE, SPEC            # noqa: E402

OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R53_overnight_drift.json")

# ------------------------------------------------------------------- the declared rule (frozen)
#: The leg exits at the OPEN of this server hour. Declared, not searched.
OVERNIGHT_EXIT_HOUR = 8
#: The leg is entered at the CLOSE of the bar one hour before this server hour, i.e. the price at
#: 22:00 server. Declared, not searched.
OVERNIGHT_ENTRY_HOUR = 22

#: R46's venue-measured swap: bps of notional per night, charged on BOTH sides by this demo feed.
#: Applied as a CHARGE against a long position, one night per overnight leg.
SWAP_BPS_PER_NIGHT = 0.079
#: R27/R8 measured venue spread, bps per round trip. NOT in the headline net (the test is stated
#: net of the swap charge); carried so a reader can subtract a second measured cost themselves.
VENUE_SPREAD_BPS_ROUND_TRIP = 0.178

FX_SYMBOLS = ("EURUSD", "GBPUSD", "USDCHF", "USDJPY", "GBPJPY")

#: A cycle needs a next session day within this many calendar days (weekend/holiday tolerance).
MAX_GAP_DAYS = 4
#: Below this many cycles an instrument is NOT MEASURED rather than thinly measured.
MIN_CYCLES = 200
#: Two-sided 5%.
T_CRIT = 1.96

_SECONDS_PER_DAY = 86400


# ------------------------------------------------------------------------------- day aggregation

def _new_slot() -> Dict[str, Any]:
    return {"open8": None, "open8_ts": None, "open8_min": None,
            "close22": None, "close22_ts": None, "close22_min": None,
            "bars": 0, "first_ts": None, "last_ts": None}


def session_days(symbol: str, years: Optional[List[int]] = None) -> Dict[int, Dict[str, Any]]:
    """Per server date: the 08:00 boundary open, the 22:00 boundary close, and bar coverage.

    Reads the same .hcc M1 files ``portable_replication.h1_bars`` reads, through the same tested
    reader (``mql5bots.respec.session_break.parse_hcc_m1``) with the same per-instrument price
    band, so the bars are the ones every other record in this wave is built on. Rows are folded
    into the date slot with a min/max test, so a duplicated record or an overlapping year file is
    idempotent rather than double-counted.
    """
    src = os.path.join(HIST, symbol)
    if not os.path.isdir(src):
        return {}
    lo, hi = RANGE.get(symbol, (0.5, 2.0))
    days: Dict[int, Dict[str, Any]] = {}
    for fn in sorted(os.listdir(src)):
        if not fn.endswith(".hcc"):
            continue
        if years is not None and int(fn[:4]) not in years:
            continue
        try:
            rows = parse_hcc_m1(os.path.join(src, fn), price_range=(lo, hi))
        except Exception:
            continue                       # a file this reader cannot parse is absent, not zero
        for row in rows:
            try:
                ts, o, c = int(row[0]), float(row[1]), float(row[4])
            except (TypeError, ValueError, IndexError):
                continue
            if not (o > 0.0 and c > 0.0):
                continue
            day = ts // _SECONDS_PER_DAY
            slot = days.get(day)
            if slot is None:
                slot = _new_slot()
                slot["first_ts"] = ts
                slot["last_ts"] = ts
                days[day] = slot
            slot["bars"] += 1
            hour = (ts % _SECONDS_PER_DAY) // 3600
            minute = (ts % 3600) // 60
            if hour == OVERNIGHT_EXIT_HOUR:
                if slot["open8_ts"] is None or ts < slot["open8_ts"]:
                    slot["open8_ts"] = ts
                    slot["open8"] = o
                    slot["open8_min"] = minute
            if hour == OVERNIGHT_ENTRY_HOUR - 1:
                if slot["close22_ts"] is None or ts > slot["close22_ts"]:
                    slot["close22_ts"] = ts
                    slot["close22"] = c
                    slot["close22_min"] = minute
            if ts < slot["first_ts"]:
                slot["first_ts"] = ts
            if ts > slot["last_ts"]:
                slot["last_ts"] = ts
    return days


def usd_per_lot(symbol: str, entry: float, exit_price: float,
                conversion: Optional[float] = None) -> Optional[float]:
    """Account-currency P&L of a 1.00 lot leg, from the leg's own prices.

    USD-quoted pairs pay in USD directly; USDCHF pays in CHF and USDJPY in JPY, so both convert at
    the leg's own exit rate; GBPJPY pays in JPY and needs the USDJPY rate at that same session
    (``conversion``). ``None`` when the conversion is not available -- never 0.0.
    """
    spec = SPEC.get(symbol)
    if spec is None:
        return None
    contract = float(spec["contract"])
    if spec["usd_quoted"]:
        return (exit_price - entry) * contract
    if symbol in ("USDJPY", "USDCHF"):
        return (exit_price - entry) * contract / exit_price if exit_price else None
    if symbol == "GBPJPY":
        if not conversion:
            return None
        return (exit_price - entry) * contract / conversion
    return None


def build_cycles(symbol: str, days: Dict[int, Dict[str, Any]],
                 usdjpy_days: Optional[Dict[int, Dict[str, Any]]] = None
                 ) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    """Pair each session day with the NEXT session day and measure both legs of the cycle.

    A cycle is included only when the three boundary prices it needs exist: the 22:00 close of the
    entry day, and the 08:00 open and 22:00 close of the next session day. Days missing a boundary
    (holidays, half sessions, the first and last day of the series) are dropped and COUNTED, so the
    exclusion is visible instead of silently shrinking the sample.
    """
    keys = sorted(days)
    rows: List[Dict[str, Any]] = []
    dropped = {"no_entry_close": 0, "no_exit_open": 0, "no_exit_close": 0, "gap_too_long": 0,
               "at_series_end": 0}
    for i, day in enumerate(keys):
        if i + 1 >= len(keys):
            dropped["at_series_end"] += 1
            continue
        nxt = keys[i + 1]
        gap = nxt - day
        if gap < 1 or gap > MAX_GAP_DAYS:
            dropped["gap_too_long"] += 1
            continue
        here = days[day]
        there = days[nxt]
        entry = here["close22"]
        mid = there["open8"]
        leave = there["close22"]
        if entry is None:
            dropped["no_entry_close"] += 1
            continue
        if mid is None:
            dropped["no_exit_open"] += 1
            continue
        if leave is None:
            dropped["no_exit_close"] += 1
            continue
        conv_entry = None
        conv_exit = None
        if symbol == "GBPJPY" and usdjpy_days:
            a = usdjpy_days.get(day, {})
            b = usdjpy_days.get(nxt, {})
            conv_entry = a.get("close22")
            conv_exit = b.get("open8")
        money_on = usd_per_lot(symbol, entry, mid, conv_entry)
        money_id = usd_per_lot(symbol, mid, leave, conv_exit)
        rows.append({
            "entry_day": day,
            "exit_day": nxt,
            "entry_date": datetime.datetime.utcfromtimestamp(day * _SECONDS_PER_DAY).date().isoformat(),
            "exit_date": datetime.datetime.utcfromtimestamp(nxt * _SECONDS_PER_DAY).date().isoformat(),
            "calendar_gap_days": gap,
            "spans_weekend": gap > 1,
            "entry_price": entry,
            "mid_price": mid,
            "exit_price": leave,
            "entry_bar_minute": here["close22_min"],
            "exit_bar_minute": there["open8_min"],
            "overnight_bps": (mid / entry - 1.0) * 1e4,
            "intraday_bps": (leave / mid - 1.0) * 1e4,
            "overnight_usd_per_lot": money_on,
            "intraday_usd_per_lot": money_id,
        })
    return rows, dropped


# ----------------------------------------------------------------------------------- statistics

def block(values: List[float], charge: Optional[float] = 0.0) -> Dict[str, Any]:
    """Mean, standard error and t for one leg. ``charge`` is subtracted as a cost per observation.

    ``t`` is ``mean / standard_error`` with the standard error of the SAME series, so subtracting a
    constant charge moves the mean and the t but not the spread -- the net t is the honest
    statement of how far the net mean is from zero in units of its own sampling noise. ``charge=None``
    omits the net fields, which is what the uncharged negative control wants.
    """
    n = len(values)
    if n < 2:
        return {"n": n, "mean_bps": None, "se_bps": None, "t_stat": None,
                "note": "NOT MEASURED -- fewer than 2 observations"}
    mu = statistics.mean(values)
    sd = statistics.stdev(values)
    se = sd / math.sqrt(n)
    out = {
        "n": n,
        "mean_bps": mu,
        "sd_bps": sd,
        "se_bps": se,
        "t_stat": (mu / se) if se > 0 else None,
        "median_bps": statistics.median(values),
        "win_rate": sum(1 for v in values if v > 0) / float(n),
    }
    if charge is not None:
        net = mu - charge
        out["charged_bps_per_leg"] = charge
        out["net_mean_bps"] = net
        out["net_t_stat"] = (net / se) if se > 0 else None
    return out


def pooled_equal_weight(per_instrument: Dict[str, Dict[str, Any]], key: str) -> Dict[str, Any]:
    """Cross-instrument mean of the per-instrument means, with the instrument as the unit.

    The conservative pooled statistic: five instruments on the same days are strongly correlated,
    so treating every leg as an independent observation (``pooled_stacked``) overstates the t.
    Here n = instruments, and the spread is the spread BETWEEN instruments.
    """
    vals = []
    for symbol in per_instrument:
        leg = per_instrument[symbol].get(key)
        if leg and leg.get("mean_bps") is not None:
            vals.append(leg["mean_bps"])
    if len(vals) < 2:
        return {"n_instruments": len(vals), "mean_bps": None, "se_bps": None, "t_stat": None}
    mu = statistics.mean(vals)
    sd = statistics.stdev(vals)
    se = sd / math.sqrt(len(vals))
    return {"n_instruments": len(vals), "mean_bps": mu, "sd_bps": sd, "se_bps": se,
            "t_stat": (mu / se) if se > 0 else None,
            "per_instrument_means": vals}


# -------------------------------------------------------------------------------------- profile

def print_profile(symbols: List[str], years: List[int]) -> None:
    """The measured activity profile the boundary rests on: mean |1-minute move| per server hour.

    This is a microstructure measurement used to LOCATE the liquidity boundary. It reads no leg
    return and it is not used to score the rule.
    """
    print("ACTIVITY PROFILE -- mean absolute 1-minute move, bps, by server hour-of-day")
    print("%-8s %-6s %s" % ("symbol", "year", " ".join("%5d" % h for h in range(24))))
    for symbol in symbols:
        lo, hi = RANGE.get(symbol, (0.5, 2.0))
        src = os.path.join(HIST, symbol)
        for year in years:
            path = os.path.join(src, "%d.hcc" % year)
            if not os.path.isfile(path):
                continue
            try:
                rows = parse_hcc_m1(path, price_range=(lo, hi))
            except Exception:
                continue
            sums = [0.0] * 24
            counts = [0] * 24
            prev_close = None
            prev_ts = None
            for row in rows:
                ts, c = int(row[0]), float(row[4])
                if prev_close and prev_ts is not None and ts - prev_ts == 60:
                    h = (ts % _SECONDS_PER_DAY) // 3600
                    sums[h] += abs(c - prev_close) / prev_close * 1e4
                    counts[h] += 1
                prev_close, prev_ts = c, ts
            cells = []
            for h in range(24):
                cells.append("%5.2f" % (sums[h] / counts[h]) if counts[h] else "    .")
            print("%-8s %-6d %s" % (symbol, year, " ".join(cells)))
    print()
    print("the thin window is 00:00-08:00 and the step up is at 08:00-09:00; the evening falls back")
    print("after 22:00. The declared boundary (22:00 -> 08:00) is taken from that step, once.")


# ----------------------------------------------------------------------------------------- main

def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="R53 -- one pre-registered overnight-drift test.")
    ap.add_argument("--write", action="store_true", help="write the record")
    ap.add_argument("--profile", action="store_true", help="print the clock/activity evidence")
    ap.add_argument("--symbols", default="", help="smoke run: comma list (default all five)")
    ap.add_argument("--years", default="", help="smoke run: comma list of years (default all)")
    args = ap.parse_args(argv)

    symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()] or list(FX_SYMBOLS)
    years = [int(y) for y in args.years.split(",") if y.strip()] or None

    if args.profile:
        print_profile(symbols, years or [2010, 2015, 2021])
        return 0

    # USDJPY first: its session prices are the conversion for GBPJPY's account-currency P&L.
    order = sorted(symbols, key=lambda s: 0 if s == "USDJPY" else 1)
    day_maps: Dict[str, Dict[int, Dict[str, Any]]] = {}
    cycle_maps: Dict[str, List[Dict[str, Any]]] = {}
    drops: Dict[str, Dict[str, int]] = {}
    for symbol in order:
        days = session_days(symbol, years)
        day_maps[symbol] = days
        rows, dropped = build_cycles(symbol, days, day_maps.get("USDJPY"))
        cycle_maps[symbol] = rows
        drops[symbol] = dropped

    per_instrument: Dict[str, Dict[str, Any]] = {}
    for symbol in symbols:
        rows = cycle_maps.get(symbol) or []
        entry: Dict[str, Any] = {"cycles": len(rows), "excluded": drops.get(symbol),
                                 "session_days_parsed": len(day_maps.get(symbol) or {})}
        if len(rows) < MIN_CYCLES:
            entry["status"] = "NOT MEASURED -- %d cycles, below the %d floor" % (len(rows), MIN_CYCLES)
            per_instrument[symbol] = entry
            continue
        on = [r["overnight_bps"] for r in rows]
        intra = [r["intraday_bps"] for r in rows]
        spread = [r["overnight_bps"] - r["intraday_bps"] for r in rows]
        usd_on = [r["overnight_usd_per_lot"] for r in rows if r["overnight_usd_per_lot"] is not None]
        first = datetime.datetime.utcfromtimestamp(rows[0]["entry_day"] * _SECONDS_PER_DAY)
        last = datetime.datetime.utcfromtimestamp(rows[-1]["exit_day"] * _SECONDS_PER_DAY)
        per_instrument[symbol] = {
            "status": "MEASURED",
            "cycles": len(rows),
            "session_days_parsed": len(day_maps.get(symbol) or {}),
            "excluded": drops.get(symbol),
            "first_cycle": first.date().isoformat(),
            "last_cycle": last.date().isoformat(),
            "weekend_cycles": sum(1 for r in rows if r["spans_weekend"]),
            "boundary_quality": {
                "entry_bar_not_at_2159": sum(1 for r in rows if r["entry_bar_minute"] != 59),
                "exit_bar_not_at_0800": sum(1 for r in rows if r["exit_bar_minute"] != 0),
                "note": ("cycles whose boundary bar is not exactly 21:59 / 08:00 because that "
                         "minute is absent from the feed; the price used is the last/first bar "
                         "actually stamped inside the boundary hour"),
            },
            "overnight": block(on, SWAP_BPS_PER_NIGHT),
            "intraday": block(intra, None),
            "paired_difference_overnight_minus_intraday": block(spread, None),
            "usd_per_1_00_lot_per_overnight_leg": (statistics.mean(usd_on) if usd_on else None),
            "usd_per_1_00_lot_measured_legs": len(usd_on),
        }

    measured = [s for s in symbols if per_instrument.get(s, {}).get("status") == "MEASURED"]
    stacked_on: List[float] = []
    stacked_intra: List[float] = []
    stacked_diff: List[float] = []
    weekday_on: List[float] = []
    weekday_intra: List[float] = []
    for symbol in measured:
        for r in cycle_maps[symbol]:
            stacked_on.append(r["overnight_bps"])
            stacked_intra.append(r["intraday_bps"])
            stacked_diff.append(r["overnight_bps"] - r["intraday_bps"])
            if not r["spans_weekend"]:
                weekday_on.append(r["overnight_bps"])
                weekday_intra.append(r["intraday_bps"])

    pooled = {
        "pooled_stacked_legs": {
            "note": ("every leg is one observation. The instruments trade the same days, so this t "
                     "treats correlated observations as independent -- an UPPER bound"),
            "overnight": block(stacked_on, SWAP_BPS_PER_NIGHT),
            "intraday": block(stacked_intra, None),
            "paired_difference": block(stacked_diff, None),
        },
        "equal_weight_across_instruments": {
            "note": ("the instrument is the unit; n = instruments. Conservative, because five "
                     "instruments are a small sample of the FX cross-section"),
            "overnight": pooled_equal_weight(per_instrument, "overnight"),
            "intraday": pooled_equal_weight(per_instrument, "intraday"),
            "paired_difference": pooled_equal_weight(per_instrument,
                                                    "paired_difference_overnight_minus_intraday"),
        },
    }

    # declared decomposition: the weekday-only legs, where the leg is one overnight and not a
    # weekend. Structural, declared before the run, reported whatever it says.
    sensitivity = {
        "declared_before_run": ("no boundary or rule alternative is run. This one decomposition "
                                "separates the legs that are a single night from the Friday leg, "
                                "which holds a 58-hour weekend under ONE night's charge"),
        "weekday_only_legs": {
            "overnight": block(weekday_on, SWAP_BPS_PER_NIGHT),
            "intraday": block(weekday_intra, None),
        },
    }

    per_year: Dict[str, Any] = {}
    for symbol in measured:
        acc: Dict[str, List[float]] = {}
        for r in cycle_maps[symbol]:
            year = r["entry_date"][:4]
            acc.setdefault(year, []).append(r["overnight_bps"])
        per_year[symbol] = {y: statistics.mean(v) for y, v in sorted(acc.items()) if len(v) > 20}
    pooled_year: Dict[str, float] = {}
    by_year: Dict[str, List[float]] = {}
    for symbol in measured:
        for r in cycle_maps[symbol]:
            by_year.setdefault(r["entry_date"][:4], []).append(r["overnight_bps"])
    for year, vals in sorted(by_year.items()):
        if len(vals) > 100:
            pooled_year[year] = statistics.mean(vals)
    years_positive = sum(1 for v in pooled_year.values() if v > 0)

    stacked_net = pooled["pooled_stacked_legs"]["overnight"]
    equal_net = pooled["equal_weight_across_instruments"]["overnight"]
    on_mean = stacked_net.get("mean_bps")
    on_t = stacked_net.get("t_stat")
    net_mean = stacked_net.get("net_mean_bps")
    net_t = stacked_net.get("net_t_stat")
    intra_mean = pooled["pooled_stacked_legs"]["intraday"].get("mean_bps")
    intra_t = pooled["pooled_stacked_legs"]["intraday"].get("t_stat")
    spread_mean = pooled["pooled_stacked_legs"]["paired_difference"].get("mean_bps")
    spread_t = pooled["pooled_stacked_legs"]["paired_difference"].get("t_stat")

    def _show(value, spec="%+.3f"):
        # type: (Optional[float], str) -> str
        return "NOT MEASURED" if value is None else (spec % value)

    if on_mean is None or net_mean is None:
        verdict = "NOT MEASURED -- the legs could not be built, so no verdict is available"
        short = "NOT MEASURED"
        accepted = None
    else:
        accepted = bool(net_mean > 0.0 and net_t is not None and net_t >= T_CRIT)
        pos = [s for s in measured if per_instrument[s]["overnight"]["mean_bps"] > 0.0]
        best = max(measured, key=lambda s: per_instrument[s]["overnight"]["mean_bps"])
        best_on = per_instrument[best]["overnight"]
        parts = []  # type: List[str]
        if accepted:
            parts.append("ACCEPTED -- the pre-registered hypothesis survives, on ONE trial.")
        else:
            parts.append("NULL -- the pre-registered hypothesis is NOT supported.")
        parts.append("The long-only overnight rule pays %+.3f bps per leg over %d legs (se %.3f, "
                     "t %+.2f)." % (on_mean, stacked_net["n"], stacked_net["se_bps"], on_t or 0.0))
        parts.append("Charged the venue's %.3f bps per night -- R46's measurement, not an "
                     "assumption -- that is %+.3f bps net (t %+.2f), on the %s side of zero." % (
                         SWAP_BPS_PER_NIGHT, net_mean, net_t or 0.0,
                         "negative" if net_mean < 0.0 else "positive"))
        parts.append("The negative control, the open-to-close leg of the SAME %d cycles, pays "
                     "%+.3f bps (t %+.2f); the paired difference is %+.3f bps (t %+.2f), so %s." % (
                         stacked_net["n"], intra_mean or 0.0, intra_t or 0.0,
                         spread_mean or 0.0, spread_t or 0.0,
                         ("the intraday leg is the stronger of the two" if (spread_mean or 0.0) < 0.0
                          else "the overnight leg is the stronger of the two")))
        if pos:
            parts.append("Gross-positive in %d of %d instruments; the strongest is %s at %+.3f bps "
                         "gross and %+.3f bps net (t %+.2f)." % (
                             len(pos), len(measured), best, best_on["mean_bps"],
                             best_on["net_mean_bps"], best_on["net_t_stat"] or 0.0))
        else:
            parts.append("No instrument is gross-positive (%d measured)." % len(measured))
        if pos and len(pos) < len(measured):
            parts.append("Reporting %s alone would be a SECOND trial on the same bars -- the "
                         "selection this programme exists to stop -- so the pooled figure, not the "
                         "best instrument, is the result." % best)
        parts.append("Acceptance required a POSITIVE pooled net with t >= %.2f; the pooled net is "
                     "%+.3f with t %+.2f." % (T_CRIT, net_mean, net_t or 0.0))
        if equal_net.get("mean_bps") is None:
            parts.append("The cross-instrument reading is NOT MEASURED (it needs two or more "
                         "measured instruments).")
        else:
            parts.append("The conservative reading -- equal weight across instruments, instrument "
                         "as the unit -- is %+.3f bps (t %+.2f), against the stacked t above, "
                         "which treats correlated instruments as independent and is therefore an "
                         "upper bound on significance." % (
                             equal_net["mean_bps"], equal_net["t_stat"] or 0.0))
        parts.append("One pre-declared rule, one trial, reported as it fell; a null is a complete "
                     "result and no second boundary was tried.")
        verdict = " ".join(parts)
        short = ("%s overnight %+.3f bps pooled, %+.3f after the %.3f bps swap charge (t %+.2f); "
                 "intraday control %+.3f bps" % (
                     "ACCEPTED:" if accepted else "NULL:", on_mean, net_mean, SWAP_BPS_PER_NIGHT,
                     net_t or 0.0, intra_mean or 0.0))

    record = {
        "unit": "R53",
        "wave": "WAVE_PARAMS",
        "purpose": ("test ONE pre-registered hypothesis -- that FX carries a positive overnight "
                    "drift distinct from the intraday leg -- with a single declared rule and no "
                    "parameter search"),
        "question": ("does the close-to-open leg of the FX day pay a positive drift that survives "
                     "the venue's measured overnight charge, and does it differ from the "
                     "open-to-close leg?"),
        "hypothesis_pre_registered": True,
        "trials_in_this_test": 1,
        "effect_on_family_trial_count": 1,
        "pre_registered_hypothesis": (
            "in FX the overnight drift differs from the intraday drift and is positive, because "
            "risk is transferred while the market is thin; tested as a long-only overnight hold"),
        "the_rule": {
            "statement": ("long from each session close to the next session open, flat intraday; "
                          "fixed 1.00 lot; no stop, no target, no condition"),
            "parameters": "none",
            "searched": False,
            "variants_run": 0,
            "one_trial_rationale": ("R6 measured the deflated-Sharpe acceptance statistic at "
                                    "n_trials = 1 as 1.000 and the maximum passing trial count as "
                                    "3; a single pre-declared test faces a far lower bar than the "
                                    "4785-cell search R51 prices"),
        },
        "session_split": {
            "clock": "the venue's server wall-clock, the same clock R46 defines a night on",
            "overnight_leg": ("entry at the close of the 21:xx bar (the price at 22:00 server) of "
                              "day D, exit at the open of the 08:00 bar of the next session day"),
            "intraday_leg": ("the open of the 08:00 bar to the close of the 21:xx bar on that same "
                             "next session day, i.e. the negative control"),
            "tiling": ("overnight is [22:00 D, 08:00 D+1] and intraday is [08:00 D+1, 22:00 D+1]; "
                       "together they are the whole 24-hour cycle [22:00 D, 22:00 D+1] with no gap "
                       "and no overlap, so the decomposition is additive and neither leg is "
                       "favoured by construction"),
            "why_not_a_date_boundary": ("the venue timeline is continuous 00:00..23:59 Mon-Fri, so "
                                        "a calendar close-to-open at 00:00 is a one-minute window "
                                        "with no overnight risk -- a null by construction"),
            "boundary_evidence": ("mean absolute 1-minute move per server hour (--profile): "
                                  "0.33-0.73 bps 00:00-08:00, 0.76-2.14 bps 09:00 onward, "
                                  "0.45-1.00 bps after 22:00 on EURUSD 2010/2015/2021"),
            "boundary_was_searched": False,
            "limitation": ("the boundary is a fixed server hour: for the half of the year in which "
                           "the venue clock and the London session are offset by an hour it lands "
                           "an hour early or late, and the measured step sits at 08:00 in the 2010 "
                           "file but at 09:00 in the 2021 file"),
        },
        "cost_model": {
            "swap_bps_per_night": SWAP_BPS_PER_NIGHT,
            "swap_source": ("MEASURED -- R46, this venue's own booked swap on 617 closed EURUSD "
                            "overnight positions; long 0.068, short 0.090, pooled 0.079"),
            "application": "a CHARGE against the long position, one night per overnight leg",
            "one_night_per_leg_justification": ("five session gaps a week and five charges a week "
                                                "on this venue's schedule, with the weekend rolled "
                                                "into the Wednesday triple, so a Friday-to-Monday "
                                                "hold pays one night, not three"),
            "charge_is_measured_on_eurusd_only": ("EURUSD is the only symbol the venue has booked "
                                                  "an overnight swap on; the same 0.079 is applied "
                                                  "to the other four as a stated assumption"),
            "not_in_the_net": {
                "venue_spread_bps_per_round_trip": VENUE_SPREAD_BPS_ROUND_TRIP,
                "note": ("the test is stated net of the swap charge only. R27/R8 measured this "
                         "venue's spread at 0.178 bps per round trip; it is NOT subtracted here "
                         "and a reader who wants total economics must subtract it"),
            },
        },
        "not_measured_rule": ("None where a quantity cannot be computed, never 0.0; an instrument "
                              "below the cycle floor is reported NOT MEASURED, not thinly measured"),
        "per_instrument": per_instrument,
        "pooled": pooled,
        "sensitivity_declared": sensitivity,
        "per_year_pooled_overnight_bps": pooled_year,
        "per_year_positive": years_positive,
        "per_year_count": len(pooled_year),
        "falsification_criterion": ("the hypothesis is accepted only if the pooled overnight "
                                    "net-of-swap mean is positive with t >= 1.96 on the stacked "
                                    "legs; anything else is a null and is reported as one"),
        "verdict": verdict,
        "verdict_short": short,
        "hypothesis_accepted": accepted,
        "provenance": {
            "bars": ("MT5 .hcc M1 history, read by mql5bots.respec.session_break.parse_hcc_m1 with "
                     "portable_replication.RANGE price bands, the same reader and bands "
                     "portable_replication.h1_bars uses"),
            "history_root": HIST,
            "instruments": measured,
            "swap": "out/wave_params/R46_swap_cost.json venue_observed_charges",
            "plumbing": "tools/portable_replication.py SPEC (contract size, quote currency)",
        },
        "caveats": {
            "single_test": ("this is ONE trial. No second boundary, no short leg, no filter and no "
                            "year subset was run and then preferred"),
            "correlated_pooling": ("the stacked t treats five instruments on the same days as "
                                   "independent; the equal-weight cross-instrument figure is the "
                                   "conservative reading and is reported next to it"),
            "no_execution_cost": ("no spread, commission or slippage; the leg is mid-to-mid on the "
                                  "venue's own bars, so all figures are gross of execution"),
            "no_short_leg": ("the rule is long-only as declared. A short overnight leg would be a "
                             "second hypothesis and a second trial"),
            "demo_feed": ("the charge is a demo server's schedule over 2017-2024, not a live prime "
                          "broker's and not the rate regime of the earlier years"),
            "weekend_leg": ("the Friday cycle holds a 58-hour gap under one night's charge; the "
                            "weekday-only decomposition is reported beside the primary"),
        },
    }

    # -------------------------------------------------------------------------------- report
    print("R53 -- ONE pre-registered overnight-drift test (%d trials)" % 1)
    print("rule: long 22:00 server -> 08:00 server next session, flat intraday, 1.00 lot")
    print("charge: %.3f bps per overnight leg against the position (R46 venue, MEASURED on EURUSD)"
          % SWAP_BPS_PER_NIGHT)
    print()

    def _n(value, spec="%+.3f"):
        # type: (Optional[float], str) -> str
        return "    n/m" if value is None else (spec % value)

    print("%-8s %7s %7s %9s %7s %9s %7s %9s %7s" % (
        "symbol", "cycles", "days", "on bps", "on t", "on net", "net t", "intra", "intra t"))
    print("-" * 82)
    for symbol in symbols:
        row = per_instrument.get(symbol, {})
        if row.get("status") != "MEASURED":
            print("%-8s %s" % (symbol, row.get("status", "NOT MEASURED")))
            continue
        on = row["overnight"]
        intra = row["intraday"]
        print("%-8s %7d %7d %9s %7s %9s %7s %9s %7s" % (
            symbol, row["cycles"], row["session_days_parsed"], _n(on.get("mean_bps")),
            _n(on.get("t_stat"), "%+.2f"), _n(on.get("net_mean_bps")),
            _n(on.get("net_t_stat"), "%+.2f"), _n(intra.get("mean_bps")),
            _n(intra.get("t_stat"), "%+.2f")))
    print("-" * 82)
    st = pooled["pooled_stacked_legs"]
    eq = pooled["equal_weight_across_instruments"]
    print("pooled (stacked legs):      overnight %s bps (se %s, t %s)  net %s (t %s)" % (
        _n(st["overnight"].get("mean_bps")), _n(st["overnight"].get("se_bps"), "%.3f"),
        _n(st["overnight"].get("t_stat"), "%+.2f"), _n(st["overnight"].get("net_mean_bps")),
        _n(st["overnight"].get("net_t_stat"), "%+.2f")))
    print("                            intraday  %s bps (se %s, t %s)" % (
        _n(st["intraday"].get("mean_bps")), _n(st["intraday"].get("se_bps"), "%.3f"),
        _n(st["intraday"].get("t_stat"), "%+.2f")))
    print("                            paired diff (on - intra) %s bps (t %s)" % (
        _n(st["paired_difference"].get("mean_bps")),
        _n(st["paired_difference"].get("t_stat"), "%+.2f")))
    if eq["overnight"].get("mean_bps") is None:
        print("pooled (equal weight): NOT MEASURED -- needs at least 2 instruments")
    else:
        print("pooled (equal weight, k=%d): overnight %+.3f bps (se %.3f, t %+.2f)"
              % (eq["overnight"]["n_instruments"], eq["overnight"]["mean_bps"],
                 eq["overnight"]["se_bps"], eq["overnight"]["t_stat"]))
    wk = sensitivity["weekday_only_legs"]["overnight"]
    print("declared decomposition: weekday-only legs %s, overnight %s bps (t %s), net %s" % (
        wk.get("n"), _n(wk.get("mean_bps")), _n(wk.get("t_stat"), "%+.2f"),
        _n(wk.get("net_mean_bps"))))
    print("years pooled positive: %d of %d" % (years_positive, len(pooled_year)))
    print()
    print("VERDICT:", verdict)

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
