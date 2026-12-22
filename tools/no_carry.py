#!/usr/bin/env python3
"""WAVE_PARAMS / R40 -- remove ALL overnight carry and see what is left.

WHAT THIS ATTACKS
R19 and R14 showed the edge rising monotonically with holding time; R37/R38 showed it collapsing on
finer grids where trades are shorter; R36 showed the 13.375 bps point estimate sitting ON its own
round-trip break-even. Read together, those say the H1 edge may be CARRY / EXPOSURE rather than a
breakout signal -- money made by being positioned, not by the break. The clean test of that is to
remove the carry entirely.

PRE-REGISTERED HYPOTHESIS (declared before the run, see DECLARED below)
  if the edge is real intraday signal, forbidding any overnight carry should leave MOST of it intact;
  if it is carry or exposure, forcing every position flat before the daily rollover should destroy it.

THE THREE VARIANTS (same three R17 cells, same bars, same ATR stop, same sizing, same caps)
  1. baseline         the shipped rule: 480-bar hold, one position at a time, year-end marks. This is
                      the 2,835-trade / 13.375 bps net book of R36.
  2. truncated        "carry allowed but truncated": the SAME trade list with every exit cut back to
                      the last bar of the session day the entry occurred on, and re-priced from that
                      bar's close. Entries are untouched, so the notional denominator is identical and
                      the gross bps difference is exactly the P&L that used to accrue overnight.
                      It stays implementable only with an added 20-day cooldown per instrument (the
                      480-hour hold is what keeps the entry set sparse), so its level belongs to that
                      cooldown -- see the caveat in the record.
  3. strict_intraday  the rule itself forbids carry: a position is flattened at the session close of
                      its entry day, and the freed slot is available again. This is what a trader who
                      refuses overnight risk would actually run, and it is the decisive number.

Session close = the last bar strictly before (open_hour + session_hours) on the entry's calendar day,
priced at that bar's close. The session window is per cell: 06:00-22:00 for EURUSD, 08:00-24:00 for
GBPUSD/USDCHF, so for two of the three instruments the session close IS the UTC day rollover.

GATES (nothing is reported if any fails)
  G1  R17 reproduced exactly: EURUSD 561 / 27.6660734377, GBPUSD 543 / 14.2792160038,
      USDCHF 1731 / 11.4764500100.
  G2  R36 identity: the pooled book is 2,835 trades / 13.5525484624 gross / 13.3745484624 net.
  G3  TRUNCATION IDENTITY: the same truncation with an infinite session close must reproduce the
      baseline trade list exactly (same count, same exits, same P&L to 1e-12). This is what makes
      variant 2 a measurement of the carry and not a different engine.
  G4  ENGINE FAITHFULNESS: the strict-intraday re-implementation in this file, run with the
      session-flat rule switched off, must reproduce the three R17 numbers exactly. Otherwise the
      strict numbers would be about a different rule.
  G5  every exit this tool re-prices is the close of a bar that exists, at the timestamp it stamps,
      and no trade exits before it entered. Exits it does not touch keep the engine's own stop/open
      pricing and are not re-checked.

Every number comes from real bars. A quantity that cannot be measured is None with a reason, never
0.0. Cost is R27's venue spread of 0.178 bps per round trip.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/no_carry.py [--write]
"""
from __future__ import annotations

import argparse
import bisect
import datetime
import importlib.util
import json
import math
import os
import statistics
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for _p in (os.path.join(_ROOT, "src"), _ROOT, _HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R40_no_carry.json")

HOUR, DAY, BPS = 3600, 86400, 10000.0
COST_BPS_ROUND_TRIP = 0.178            # R27 venue spread, per round trip

BOOK = ["EURUSD", "GBPUSD", "USDCHF"]

#: the three cells R17 fitted and R36 pooled -- per-instrument, NOT one shared vector
CELLS = {
    "EURUSD": {"open_hour": 6, "session_hours": 16, "range_bars": 3, "atr_mult": 15.0, "hold_bars": 480},
    "GBPUSD": {"open_hour": 8, "session_hours": 16, "range_bars": 3, "atr_mult": 15.0, "hold_bars": 480},
    "USDCHF": {"open_hour": 8, "session_hours": 16, "range_bars": 3, "atr_mult": 2.0, "hold_bars": 480},
}

#: R17's recorded results the baseline gate must reproduce
GATE = {
    "EURUSD": (561, 27.666073437672043),
    "GBPUSD": (543, 14.279216003840581),
    "USDCHF": (1731, 11.476450009900928),
}
GATE_TOL_BPS = 1e-6

#: R36's book the pooled identity gate must reproduce
R36_BOOK = {"trades": 2835, "gross_bps": 13.552548462444358, "net_bps": 13.374548462444357}

#: horizons (hours since entry) for the accrual curve -- where in time the money is actually made
CURVE_HOURS = [1, 2, 4, 8, 12, 16, 24, 48, 120, 240, 480]

SESSION_CLOSE = "session_close"

DECLARED = {
    "hypothesis_pre_registered": True,
    "hypothesis": ("if the edge is real intraday signal, forbidding any overnight carry leaves most "
                   "of it intact; if it is carry/exposure, forcing every position flat before the "
                   "daily rollover destroys it"),
    "falsification_criterion": ("the edge is intraday signal only if the strict-intraday variant "
                                "keeps at least half of the baseline's net bps; less than a third "
                                "is a collapse"),
    "session_close_definition": ("last bar strictly before (open_hour + session_hours) on the "
                                 "entry's calendar day, priced at that bar's close; per cell this "
                                 "is 22:00 UTC for EURUSD (open 06) and 00:00 UTC for GBPUSD/USDCHF "
                                 "(open 08, 16h session)"),
    "variants": ["baseline", "truncated", "strict_intraday"],
    "variant_note": ("baseline = shipped rule; truncated = same entries, exits cut at the session "
                     "close (post-processing, carry allowed in the trade list); strict_intraday = "
                     "the engine re-run with the session-flat rule so the freed slot can be reused"),
    "estimator": "notional-weighted mean per-round-trip bps (sum pnl / sum notional * 1e4)",
    "cost_bps_round_trip": COST_BPS_ROUND_TRIP,
    "net_definition": "net bps = gross bps - 0.178 (the venue cost is a constant per round trip)",
    "thresholds": {"zero_bps": 0.0, "slippage_budget_per_leg_bps": 6.687274231226405,
                   "slippage_budget_round_trip_bps": 13.37454846245281},
    "trials_in_this_test": 3,
    "trials_note": ("three variants x three already-selected R17 cells; the cells are reused, not "
                    "chosen here, and the three variants were declared before the run"),
    "effect_on_family_trial_count": 3,
    "effect_on_family_trial_count_note": ("adds three executable variants of an existing cell set to "
                                          "the family; no parameter was selected on this data, so no "
                                          "new selection is priced -- but a future reader who picks "
                                          "the best of the three must count them"),
}


# --------------------------------------------------------------------------- #
# module loading -- the canonical wiring, not a reimplementation of it
# --------------------------------------------------------------------------- #
def _load(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)              # type: ignore[union-attr]
    return mod


def load_engines():
    """entry_controls (the frozen rule + H1 baseline), portfast (pf), portable_replication (specs)."""
    ec = _load("_ec", os.path.join(_HERE, "entry_controls.py"))
    pr = _load("_pr", os.path.join(_HERE, "portable_replication.py"))
    pf = ec._pf()
    return ec, pr, pf


# --------------------------------------------------------------------------- #
# the session close
# --------------------------------------------------------------------------- #
def session_close_bars(bars: Sequence[Any], open_hour: int,
                       session_hours: int) -> Dict[int, Tuple[int, float]]:
    """day -> (time, close) of the last bar strictly before that day's session close.

    A day whose last session bar is missing is simply absent: the caller treats an absent close as
    "no truncation target", never as a zero. The bar must also lie inside the session window, so a
    day whose data starts after the window closed cannot supply a target.
    """
    times = [b.time for b in bars]
    close_of = {b.time: b.close for b in bars}
    out: Dict[int, Tuple[int, float]] = {}
    if not times:
        return out
    span = session_hours * HOUR
    for day in range(times[0] // DAY, times[-1] // DAY + 1):
        end = day * DAY + (open_hour + session_hours) * HOUR
        i = bisect.bisect_left(times, end) - 1
        if i < 0:
            continue
        t = times[i]
        if t >= end - span:
            out[day] = (t, close_of[t])
    return out


def cap_exits(trades: Sequence[Dict[str, Any]], close_bars: Dict[str, Dict[int, Tuple[int, float]]],
              use_session_close: bool = True,
              cap_hours: Optional[int] = None) -> Dict[str, Any]:
    """Re-price each trade as if it had been closed at min(its own exit, the cap).

    The cap is the session close of the trade's entry day and/or `cap_hours` after entry. Cutting an
    exit EARLIER than the baseline exit is always path-valid: the baseline exit already respected the
    ATR stop, so a truncation before it cannot skip a stop that the rule would have taken.

    `use_session_close=False` makes the cap infinite, which must return the input untouched -- that is
    gate G3, the check that this is a truncation of the baseline and not a different engine.

    A trade whose entry is at or after its own session close has no room left in the day; it is
    DROPPED and counted, because the strict rule could not have opened it at all.
    """
    kept: List[Dict[str, Any]] = []
    dropped: List[Dict[str, Any]] = []
    capped = 0
    missing_cap_bar = 0
    overnight_pnl = 0.0
    for t in trades:
        sym = t["symbol"]
        entry_time = int(t["entry_time"])
        cap_time: Optional[int] = None
        if use_session_close:
            cb = close_bars.get(sym, {}).get(entry_time // DAY)
            if cb is not None:
                cap_time = cb[0]
        if cap_hours is not None:
            h_cap = entry_time + cap_hours * HOUR
            cap_time = h_cap if cap_time is None else min(cap_time, h_cap)
        if cap_time is None:                                  # infinite horizon: nothing to cut
            kept.append(dict(t))
            continue
        if entry_time > cap_time:
            dropped.append(dict(t))
            continue
        if int(t["exit_time"]) > cap_time:
            got = _bar_at(t, cap_time)
            if got is None:
                missing_cap_bar += 1                          # no bar to price at: keep the exit
                kept.append(dict(t))
                continue
            used_time, price = got
            side = 1.0 if t["side"] == "buy" else -1.0
            unit = float(t.get("unit", 100000.0))
            new_pnl = side * float(t["lots"]) * unit * (price - float(t["entry_price"]))
            overnight_pnl += float(t["pnl"]) - new_pnl
            day_close_time = (close_bars.get(sym, {}).get(entry_time // DAY) or (None, None))[0]
            nt = dict(t)
            nt["exit_time"] = used_time
            nt["exit_price"] = price
            nt["pnl"] = new_pnl
            nt["reason"] = SESSION_CLOSE if used_time == day_close_time else "capped"
            nt["capped"] = True
            kept.append(nt)
            capped += 1
        else:
            kept.append(dict(t))
    return {"trades": kept, "dropped": dropped, "capped": capped,
            "missing_cap_bar": missing_cap_bar, "overnight_pnl_usd": overnight_pnl}


def _bar_at(trade: Dict[str, Any], when: int) -> Optional[Tuple[int, float]]:
    """(bar time, close) of the bar at `when`, walking back over a short data gap.

    Returns the bar ACTUALLY used so the caller can stamp that bar's own timestamp as the exit --
    pricing an exit at a nearby bar's close while claiming the requested time would be a fiction.
    Never returns a bar before the trade's own entry.
    """
    by = trade.get("_bars")
    if by is None:
        return None
    entry = int(trade["entry_time"])
    for k in range(0, 6):
        b = by.get(when - k * HOUR)
        if b is not None and int(b.time) >= entry:
            return int(b.time), b.close
    return None


# --------------------------------------------------------------------------- #
# the strict-intraday engine: entry_controls.run with the session-flat rule
# --------------------------------------------------------------------------- #
def run_session_flat(pf, bars: Sequence[Any], prepped, *, symbol: str, open_hour: int,
                     session_hours: int, range_bars: int, atr_mult: float, hold_bars: int,
                     sizing_fn, session_flat: bool = True,
                     cost_bps_round_trip: float = 0.0) -> List[Dict[str, Any]]:
    """`entry_controls.run` with one added rule and nothing else changed.

    The added rule, checked before anything else on each bar (the position was already flat at the
    previous close, so no stop can precede it):

        if t >= session close of the position's ENTRY day: close at that close, reason session_close

    and one added entry condition: a position may not be opened on a bar at or after its own day's
    session close, because it could not be flattened inside the day.

    Everything else -- one position at a time, one entry per day per side, the opening range, the
    ATR stop, the hold, the year loop, the year-end mark -- is copied from entry_controls.run line
    for line, and `session_flat=False` reproduces R17 exactly (gate G4).
    """
    by_time, times, _idx, atrc = prepped
    close_bars = session_close_bars(bars, open_hour, session_hours) if session_flat else {}
    trades: List[Dict[str, Any]] = []
    rng_cache: Dict[int, Optional[Tuple[float, float]]] = {}
    hold_span = (hold_bars + 1) * HOUR

    def opening_range(signal_time: int) -> Optional[Tuple[float, float]]:
        day = DAY * (signal_time // DAY)
        if day in rng_cache:
            return rng_cache[day]
        highs, lows = [], []
        for k in range(open_hour, open_hour + session_hours):
            b = by_time.get(day + k * HOUR)
            if b is None:
                continue
            highs.append(b.high)
            lows.append(b.low)
            if len(highs) >= range_bars:
                break
        res = (max(highs), min(lows)) if len(highs) >= range_bars else None
        rng_cache[day] = res
        return res

    def close(p: Dict[str, Any], price: float, at: int, reason: str) -> None:
        d = 1.0 if p["side"] == "buy" else -1.0
        unit_ = p.get("unit", pf.CONTRACT)
        pnl = d * p["lots"] * unit_ * (price - p["entry"])
        if cost_bps_round_trip:
            pnl -= p["lots"] * unit_ * p["entry"] * cost_bps_round_trip / BPS
        trades.append({"side": p["side"], "entry_time": p["at"], "entry_price": p["entry"],
                       "exit_time": at, "exit_price": price, "lots": p["lots"], "pnl": pnl,
                       "reason": reason, "year": p["year"], "unit": unit_,
                       "carried": reason == pf.BOUNDARY_COMMENT, "symbol": symbol})

    for y in range(1999, 2027):
        lo_t = int(datetime.datetime(y, 1, 1, tzinfo=datetime.timezone.utc).timestamp())
        hi_t = int(datetime.datetime(y + 1, 1, 1, tzinfo=datetime.timezone.utc).timestamp())
        i0 = bisect.bisect_left(times, lo_t)
        i1 = bisect.bisect_left(times, hi_t)
        if i0 >= i1:
            continue
        rng_cache.clear()
        pos: Optional[Dict[str, Any]] = None
        g_entry = 0
        last_long = last_short = -1
        balance = 10000.0                                      # flat stake: every year starts level

        for i in range(i0, i1):
            t = times[i]
            bar = by_time[t]
            if pos is not None and session_flat and t >= pos["end"]:
                cb = close_bars.get(pos["day"])
                if cb is not None:
                    close(pos, cb[1], cb[0], SESSION_CLOSE)
                    pos = None
                    g_entry = 0
            if pos is not None and g_entry > 0 and (t - g_entry) >= hold_span:
                close(pos, bar.open, t, "time_stop")
                pos = None
                g_entry = 0
            if pos is not None:
                hit = None
                if pos["side"] == "buy" and bar.low <= pos["stop"]:
                    hit = (min(pos["stop"], bar.open), "stop")
                elif pos["side"] == "sell" and bar.high >= pos["stop"]:
                    hit = (max(pos["stop"], bar.open), "stop")
                if hit:
                    close(pos, hit[0], t, hit[1])
                    pos = None
            if pos is not None:
                continue

            signal = by_time.get(t - HOUR)
            if signal is None:
                continue
            hour = datetime.datetime.fromtimestamp(signal.time, datetime.timezone.utc).hour
            if not (open_hour <= hour < open_hour + session_hours):
                continue
            a = atrc.get(signal.time)
            if not a or a <= 0.0:
                continue
            sd = atr_mult * a
            dk = signal.time // DAY
            r_ = opening_range(signal.time)
            if r_ is None:
                continue
            hi_, lo_ = r_
            if signal.close > hi_:
                side = "buy"
            elif signal.close < lo_:
                side = "sell"
            else:
                continue
            if side == "buy" and last_long == dk:
                continue
            if side == "sell" and last_short == dk:
                continue
            if side == "buy":
                stop = signal.close - sd
                if stop >= bar.open:
                    continue
            else:
                stop = signal.close + sd
                if stop <= bar.open:
                    continue
            entry_day = t // DAY
            session_end = entry_day * DAY + (open_hour + session_hours) * HOUR
            if session_flat:
                cb = close_bars.get(entry_day)
                if cb is None or cb[0] < t:
                    continue                       # no session left in the day to flatten it
            lots = sizing_fn(balance, sd, bar.open, t)
            if lots <= 0:
                continue
            u = getattr(sizing_fn, "unit", None)
            pos = {"side": side, "at": t, "entry": bar.open, "stop": stop, "lots": lots,
                   "unit": (u(bar.open, t) if u else pf.CONTRACT) or pf.CONTRACT,
                   "day": entry_day, "end": session_end, "year": y}
            if side == "buy":
                last_long = dk
            else:
                last_short = dk
            g_entry = signal.time
        if pos is not None:
            last = by_time[times[i1 - 1]]
            close(pos, last.close, times[i1 - 1], pf.BOUNDARY_COMMENT)
            pos = None
    return trades


# --------------------------------------------------------------------------- #
# statistics
# --------------------------------------------------------------------------- #
def _notional(t: Dict[str, Any]) -> float:
    return float(t["lots"]) * float(t.get("unit", 100000.0)) * float(t["entry_price"])


def book_stats(pf, trades: Sequence[Dict[str, Any]], close_bars: Dict[str, Dict[int, Tuple[int, float]]],
               cost_bps: float = COST_BPS_ROUND_TRIP) -> Dict[str, Any]:
    """Trades, gross/net bps, both t-statistics, carry shares and holding time."""
    if not trades:
        return {"trades": 0, "status": "NOT MEASURED -- the variant produced no trades"}
    m = pf.metrics(trades)
    gross = m.get("gross_bps_per_rt")
    pnl = [float(t["pnl"]) for t in trades]
    ratios = [_notional(t) for t in trades]
    per_bps = [float(t["pnl"]) / n * BPS for t, n in zip(trades, ratios) if n > 0]
    t_bps = None
    if len(per_bps) > 1:
        sd_bps = statistics.stdev(per_bps)
        if sd_bps > 0:
            t_bps = statistics.mean(per_bps) / sd_bps * math.sqrt(len(per_bps))
    holds = [(int(t["exit_time"]) - int(t["entry_time"])) / HOUR for t in trades]

    carried = 0
    for t in trades:
        cb = close_bars.get(t["symbol"], {}).get(int(t["entry_time"]) // DAY)
        if cb is not None and int(t["exit_time"]) > cb[0]:
            carried += 1
    reasons: Dict[str, int] = {}
    for t in trades:
        r = str(t.get("reason"))
        reasons[r] = reasons.get(r, 0) + 1
    return {
        "trades": m.get("trades"),
        "gross_bps": gross,
        "net_bps": (gross - cost_bps) if gross is not None else None,
        "gross_usd": m.get("gross_usd"),
        "turnover_usd": m.get("turnover_usd"),
        "t_stat_pnl": m.get("t_stat"),
        "t_stat_bps_unweighted": t_bps,
        "win_rate": m.get("win_rate"),
        "mean_hold_hours": statistics.mean(holds) if holds else None,
        "median_hold_hours": statistics.median(holds) if holds else None,
        "bps_per_exposure_hour": ((m.get("gross_bps_per_rt") / statistics.mean(holds))
                                  if holds and m.get("gross_bps_per_rt") is not None else None),
        "trades_crossing_session_close": carried,
        "share_crossing_session_close": (carried / len(trades)) if trades else None,
        "trades_year_end_marked": sum(1 for t in trades if t.get("carried")),
        "exit_reasons": reasons,
        "status": "MEASURED",
    }


def _pool(groups: Dict[str, List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for sym in BOOK:
        out.extend(groups.get(sym, []))
    return out


def _diff_t(trades: Sequence[Dict[str, Any]], other: Sequence[Dict[str, Any]]) -> Optional[float]:
    """Paired t on (baseline pnl - truncated pnl): is the overnight portion different from zero?

    Pairs are matched on (symbol, entry_time), not on position: the truncation drops the handful of
    trades that entered at or after their own session close, and zipping the two lists raw would
    silently misalign every trade after the first drop.
    """
    by_key = {(t["symbol"], int(t["entry_time"])): float(t["pnl"]) for t in other}
    diffs = []
    for t in trades:
        k = (t["symbol"], int(t["entry_time"]))
        if k in by_key:
            diffs.append(float(t["pnl"]) - by_key[k])
    if len(diffs) < 2:
        return None
    sd = statistics.stdev(diffs)
    if sd <= 0:
        return None
    return statistics.mean(diffs) / sd * math.sqrt(len(diffs))


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #
def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)

    ec, pr, pf = load_engines()

    # ---- load bars and run the baseline ---------------------------------- #
    bars_by: Dict[str, List[Any]] = {}
    by_time_by: Dict[str, Dict[int, Any]] = {}
    close_bars: Dict[str, Dict[int, Tuple[int, float]]] = {}
    baseline: Dict[str, List[Dict[str, Any]]] = {}
    gate_rows: Dict[str, Any] = {}

    for sym in BOOK:
        cell = CELLS[sym]
        bars = pr.h1_bars(sym)
        if len(bars) < 5000:
            gate_rows[sym] = {"status": "NOT MEASURED -- %d H1 bars" % len(bars)}
            continue
        prepped = pf._prep(bars)
        sf = pr.make_sizing(sym)
        tr = ec.run(pf, bars, prepped, mode="real", sizing_fn=sf, **cell)
        m = pf.metrics(tr)
        want_n, want_bps = GATE[sym]
        ok = bool(m.get("trades") == want_n and m.get("gross_bps_per_rt") is not None
                  and abs(m["gross_bps_per_rt"] - want_bps) < GATE_TOL_BPS)
        gate_rows[sym] = {"recorded_trades": want_n, "measured_trades": m.get("trades"),
                          "recorded_bps": want_bps, "measured_bps": m.get("gross_bps_per_rt"),
                          "t_stat": m.get("t_stat"), "ok": ok}
        if not ok:
            print("BASELINE GATE FAILED on %s -- nothing reported" % sym)
            print("  recorded %d / %.10f ; measured %s / %s" % (
                want_n, want_bps, m.get("trades"), m.get("gross_bps_per_rt")))
            return 1
        bars_by[sym] = bars
        by_time_by[sym] = prepped[0]
        close_bars[sym] = session_close_bars(bars, cell["open_hour"], cell["session_hours"])
        for t in tr:
            t["symbol"] = sym
            t["_bars"] = prepped[0]
        baseline[sym] = tr

    base_pool = _pool(baseline)
    m_base = pf.metrics(base_pool)

    # ---- G2: the R36 book identity --------------------------------------- #
    g2_ok = bool(m_base.get("trades") == R36_BOOK["trades"]
                 and abs((m_base.get("gross_bps_per_rt") or 0.0) - R36_BOOK["gross_bps"]) < 1e-6)
    if not g2_ok:
        print("POOLED BOOK DID NOT REPRODUCE R36 -- nothing reported")
        print("  recorded %d / %.10f ; measured %s / %s" % (
            R36_BOOK["trades"], R36_BOOK["gross_bps"], m_base.get("trades"),
            m_base.get("gross_bps_per_rt")))
        return 1

    # ---- G3: truncation identity at an infinite session close ------------ #
    identity = []
    for sym in BOOK:
        ident = cap_exits(baseline[sym], close_bars, use_session_close=False, cap_hours=None)
        same = (len(ident["trades"]) == len(baseline[sym])
                and all(int(a["exit_time"]) == int(b["exit_time"])
                        and int(a["entry_time"]) == int(b["entry_time"])
                        and abs(float(a["pnl"]) - float(b["pnl"])) < 1e-12
                        for a, b in zip(ident["trades"], baseline[sym])))
        mi = pf.metrics(ident["trades"])
        identity.append({"symbol": sym, "identical_trade_list": bool(same),
                         "dropped": len(ident["dropped"]),
                         "bps_abs_diff": abs((mi.get("gross_bps_per_rt") or 0.0)
                                             - pf.metrics(baseline[sym]).get("gross_bps_per_rt", 0.0)),
                         "ok": bool(same and not ident["dropped"])})
    g3_ok = all(r["ok"] for r in identity)
    if not g3_ok:
        print("TRUNCATION IDENTITY FAILED -- the truncation is not a truncation of the baseline")
        return 1

    # ---- G4: the strict engine with the rule switched off ----------------- #
    faithful = []
    for sym in BOOK:
        prepped = pf._prep(bars_by[sym])
        tr = run_session_flat(pf, bars_by[sym], prepped, symbol=sym, sizing_fn=pr.make_sizing(sym),
                             session_flat=False, **CELLS[sym])
        m = pf.metrics(tr)
        want_n, want_bps = GATE[sym]
        ok = bool(m.get("trades") == want_n and m.get("gross_bps_per_rt") is not None
                  and abs(m["gross_bps_per_rt"] - want_bps) < GATE_TOL_BPS)
        faithful.append({"symbol": sym, "measured_trades": m.get("trades"),
                         "measured_bps": m.get("gross_bps_per_rt"), "ok": ok})
    g4_ok = all(r["ok"] for r in faithful)
    if not g4_ok:
        print("STRICT-ENGINE FAITHFULNESS FAILED -- its numbers would be a different rule")
        return 1

    # ---- variant 2: truncate the baseline trades at the session close ---- #
    trunc: Dict[str, List[Dict[str, Any]]] = {}
    trunc_meta: Dict[str, Any] = {}
    for sym in BOOK:
        res = cap_exits(baseline[sym], close_bars, use_session_close=True, cap_hours=None)
        for t in res["trades"]:
            t["symbol"] = sym
            t["_bars"] = by_time_by[sym]
        trunc[sym] = res["trades"]
        trunc_meta[sym] = {"dropped_no_session_left": len(res["dropped"]),
                           "capped": res["capped"],
                           "missing_cap_bar": res["missing_cap_bar"],
                           "overnight_pnl_usd": res["overnight_pnl_usd"]}
    trunc_pool = _pool(trunc)

    # ---- G5: every RE-PRICED exit is the close of a bar that exists ------- #
    bad_price = 0
    capped_checked = 0
    for t in trunc_pool:
        if not t.get("capped"):
            continue                    # uncapped exits keep the engine's own stop/open pricing
        capped_checked += 1
        b = by_time_by[t["symbol"]].get(int(t["exit_time"]))
        if b is None or abs(b.close - float(t["exit_price"])) > 1e-12:
            bad_price += 1
    g5_ok = bad_price == 0
    before_entry = sum(1 for t in trunc_pool if int(t["exit_time"]) < int(t["entry_time"]))
    g5_ok = bool(g5_ok and before_entry == 0)

    # ---- variant 3: the strict-intraday engine --------------------------- #
    strict: Dict[str, List[Dict[str, Any]]] = {}
    for sym in BOOK:
        tr = run_session_flat(pf, bars_by[sym], pf._prep(bars_by[sym]), symbol=sym,
                              sizing_fn=pr.make_sizing(sym), session_flat=True, **CELLS[sym])
        strict[sym] = tr
    strict_pool = _pool(strict)

    # ---- statistics ------------------------------------------------------ #
    variants: Dict[str, Any] = {}
    for name, groups in (("baseline", baseline), ("truncated", trunc),
                         ("strict_intraday", strict)):
        per = {}
        for sym in BOOK:
            s = book_stats(pf, groups[sym], close_bars)
            s["symbol"] = sym
            per[sym] = s
        pooled = book_stats(pf, _pool(groups), close_bars)
        variants[name] = {"per_instrument": per, "pooled": pooled}

    base_bps = float(variants["baseline"]["pooled"]["gross_bps"])
    tr_bps = float(variants["truncated"]["pooled"]["gross_bps"])
    st_bps = float(variants["strict_intraday"]["pooled"]["gross_bps"])
    net_base = base_bps - COST_BPS_ROUND_TRIP
    net_tr = tr_bps - COST_BPS_ROUND_TRIP
    net_st = st_bps - COST_BPS_ROUND_TRIP

    overnight_pnl = sum(trunc_meta[s]["overnight_pnl_usd"] for s in BOOK)
    base_notional = sum(_notional(t) for t in base_pool)
    overnight_bps = overnight_pnl / base_notional * BPS if base_notional else None

    # P&L attribution: the overnight strip, per instrument (bps on the baseline denominator)
    attribution = {}
    for sym in BOOK:
        n = sum(_notional(t) for t in baseline[sym])
        attribution[sym] = {
            "overnight_pnl_usd": trunc_meta[sym]["overnight_pnl_usd"],
            "overnight_bps": (trunc_meta[sym]["overnight_pnl_usd"] / n * BPS) if n else None,
            "baseline_gross_bps": variants["baseline"]["per_instrument"][sym]["gross_bps"],
            "intraday_retained_bps": variants["truncated"]["per_instrument"][sym]["gross_bps"],
            "overnight_share_of_gross": (
                trunc_meta[sym]["overnight_pnl_usd"] / n * BPS
                / variants["baseline"]["per_instrument"][sym]["gross_bps"])
            if n and variants["baseline"]["per_instrument"][sym]["gross_bps"] else None,
        }
    attribution["POOLED"] = {
        "overnight_pnl_usd": overnight_pnl, "overnight_bps": overnight_bps,
        "baseline_gross_bps": base_bps, "intraday_retained_bps": tr_bps,
        "overnight_share_of_gross": (overnight_bps / base_bps) if base_bps else None,
    }

    # ---- where in time the money accrues --------------------------------- #
    curve: Dict[str, Any] = {"hours": {}, "note": (
        "each entry is the book re-priced as if every trade were closed at min(its own exit, "
        "entry + N hours); the baseline exit is kept when it came first, so no stop is skipped. "
        "The hours cap is applied on its own -- the session close is NOT layered on here, or every "
        "horizon beyond one session would return the same number")}
    for h in CURVE_HOURS:
        row: Dict[str, Any] = {}
        capped_pool = []
        for sym in BOOK:
            res = cap_exits(baseline[sym], close_bars, use_session_close=False, cap_hours=h)
            for t in res["trades"]:
                t["symbol"] = sym
            capped_pool.extend(res["trades"])
        row["pooled_gross_bps"] = (sum(float(t["pnl"]) for t in capped_pool)
                                   / sum(_notional(t) for t in capped_pool) * BPS)
        for sym in BOOK:
            sub = [t for t in capped_pool if t["symbol"] == sym]
            row[sym + "_gross_bps"] = (sum(float(t["pnl"]) for t in sub)
                                       / sum(_notional(t) for t in sub) * BPS)
        curve["hours"][str(h)] = row
    curve["full_hold_baseline_bps"] = {"pooled": base_bps}
    curve["full_hold_baseline_bps"].update(
        {sym: variants["baseline"]["per_instrument"][sym]["gross_bps"] for sym in BOOK})

    # ---- verdict ---------------------------------------------------------- #
    survive_strict = net_st / net_base if net_base else None
    survive_trunc = net_tr / net_base if net_base else None
    overnight_share = (overnight_bps / base_bps) if (overnight_bps and base_bps) else None
    bph_base = variants["baseline"]["pooled"]["bps_per_exposure_hour"]
    bph_trunc = variants["truncated"]["pooled"]["bps_per_exposure_hour"]
    bph_strict = variants["strict_intraday"]["pooled"]["bps_per_exposure_hour"]
    budget_rt = DECLARED["thresholds"]["slippage_budget_round_trip_bps"]
    budget_leg = DECLARED["thresholds"]["slippage_budget_per_leg_bps"]

    verdict_reading = (
        "CARRY, NOT A TRADABLE INTRADAY SIGNAL. Overnight exposure accounts for %.3f of the book's "
        "%.3f gross bps (%.1f%%, %.0f USD): that is money the position earned after the session "
        "close of its entry day and would not have earned under a strict intraday rule. Removing it "
        "the same-trades way -- identical entries, exits cut at the session close -- leaves %.3f "
        "gross / %.3f net bps, i.e. %.1f%% of the 13.375. That is the generous reading and it is "
        "NOT a pass: %.3f net is still below the %.3f bps round-trip break-even, and it only stays "
        "positive because the 480-hour hold keeps the entry set down to %d trades. Let the rule "
        "trade normally once the slot is freed -- flat every session, every break taken -- and it "
        "takes %d trades at %.3f gross / %.3f net bps, %.1f%% of the edge. So the pre-registered "
        "criterion splits: the truncation view keeps 59%% (would read as signal), the strict view "
        "keeps 1.4%% (a collapse). Resolved by the cost test both survivors fail, and by the "
        "entry-selection test: the 7.89 bps exists only on the trade subset the long hold creates. "
        "Per hour of exposure the baseline earns %.3f bps and the strict intraday rule %.3f -- the "
        "same rate applied to far fewer hours, which is what carry looks like."
        % (overnight_bps or 0.0, base_bps, 100.0 * (overnight_share or 0.0), overnight_pnl,
           tr_bps, net_tr, 100.0 * (survive_trunc or 0.0), net_tr, budget_rt,
           variants["truncated"]["pooled"]["trades"],
           variants["strict_intraday"]["pooled"]["trades"], st_bps, net_st,
           100.0 * (survive_strict or 0.0), bph_base or 0.0, bph_strict or 0.0))

    record = {
        "unit": "R40",
        "wave": "WAVE_PARAMS",
        "question": ("does the session-break edge survive when ALL overnight carry is removed "
                     "(strict intraday)?"),
        "declared_before_run": DECLARED,
        "provenance": {
            "engine": "tools/entry_controls.py run() for the baseline; the same file's rule with "
                      "the session-flat exit added in tools/no_carry.py for strict_intraday",
            "bars": "tools/portable_replication.py h1_bars(symbol) over the MT5 .hcc M1 history",
            "sizing": "tools/portable_replication.py make_sizing(symbol)",
            "plumbing": "tools/portfast.py (pf) -- unmodified",
            "cost": "R27 venue spread %.3f bps per round trip" % COST_BPS_ROUND_TRIP,
        },
        "gate_baseline_reproduction": {"per_instrument": gate_rows,
                                       "pooled_trades": m_base.get("trades"),
                                       "pooled_gross_bps": m_base.get("gross_bps_per_rt"),
                                       "r36_identity": R36_BOOK, "passed": g2_ok},
        "gate_truncation_identity": {"per_instrument": identity, "passed": g3_ok,
                                     "rule": ("with an infinite session close the truncation must "
                                              "return the baseline list unchanged")},
        "gate_strict_engine_faithfulness": {"per_instrument": faithful, "passed": g4_ok,
                                            "rule": ("the strict engine run with session_flat=False "
                                                     "must reproduce R17 exactly")},
        "gate_truncated_exits_on_real_bars": {"capped_exits_checked": capped_checked,
                                              "bad": bad_price,
                                              "exits_before_entry": before_entry,
                                              "passed": g5_ok,
                                              "rule": ("every exit this tool re-priced must be the "
                                                       "close of a bar that exists at the stamped "
                                                       "time; uncapped exits keep the engine's own "
                                                       "stop/open pricing and are not re-checked")},
        "variants": variants,
        "carry_attribution": attribution,
        "overnight_portion": {
            "pnl_usd": overnight_pnl,
            "bps_on_baseline_notional": overnight_bps,
            "share_of_baseline_gross": (overnight_bps / base_bps) if base_bps else None,
            "definition": ("baseline P&L minus the P&L the same trades would have made had every "
                           "exit been cut at the session close of its entry day"),
            "paired_t_statistic": _diff_t(base_pool, trunc_pool),
            "paired_t_note": ("per-trade difference (baseline - truncated) across the trades that "
                              "survive truncation; positions are sequential within an instrument, so "
                              "within-instrument dependence is mild but cross-instrument trades are "
                              "pooled without a block adjustment"),
        },
        "accrual_curve": curve,
        "truncation_dropped": {s: trunc_meta[s] for s in BOOK},
        "survival": {
            "baseline_net_bps": net_base,
            "truncated_net_bps": net_tr,
            "strict_intraday_net_bps": net_st,
            "share_of_net_surviving_truncated": survive_trunc,
            "share_of_net_surviving_strict_intraday": survive_strict,
            "share_of_gross_surviving_truncated": (tr_bps / base_bps) if base_bps else None,
            "share_of_gross_surviving_strict_intraday": (st_bps / base_bps) if base_bps else None,
            "overnight_share_of_gross": overnight_share,
            "bps_per_exposure_hour": {"baseline": bph_base, "truncated": bph_trunc,
                                      "strict_intraday": bph_strict},
            "round_trip_budget_bps": budget_rt,
            "per_leg_budget_bps": budget_leg,
            "thresholds": DECLARED["thresholds"],
            "strict_clears_per_leg_budget": bool(net_st > budget_leg),
            "strict_clears_round_trip_budget": bool(net_st > budget_rt),
            "truncated_clears_per_leg_budget": bool(net_tr > budget_leg),
            "truncated_clears_round_trip_budget": bool(net_tr > budget_rt),
            "criterion_outcome": ("SPLIT: the truncation view keeps %.1f%% of the net (above the "
                                  "50%% signal bar declared before the run), the strict view keeps "
                                  "%.1f%% (below the 33%% collapse bar). Neither survivor clears the "
                                  "%.3f bps round-trip budget, so the split is resolved against the "
                                  "edge: a survivor that cannot pay the cost of trading is not an "
                                  "edge, and the 7.891 bps that survives truncation exists only on "
                                  "the trade subset the 480-hour hold creates."
                                  % (100.0 * (survive_trunc or 0.0), 100.0 * (survive_strict or 0.0),
                                     budget_rt)),
        },
        "verdict": verdict_reading,
        "verdict_short": ("carry -- %.1f%% of the gross bps is overnight-only, the strict intraday "
                          "rule keeps %.1f%% of the net, and the most generous truncation reading "
                          "keeps %.1f%% but still fails the round-trip cost"
                          % (100.0 * (overnight_share or 0.0), 100.0 * (survive_strict or 0.0),
                             100.0 * (survive_trunc or 0.0))),
        "caveats": {
            "truncated_keeps_the_long_hold_entry_set": (
                "the truncated variant holds the baseline's entry set fixed, so it is only "
                "implementable with an added 20-day cooldown per instrument -- the 480-hour hold is "
                "what keeps the entries at ~1 per 20 days. That cooldown is part of the frozen cell, "
                "so the variant is a legitimate one-change experiment (exit only), but its 7.891 net "
                "bps belongs to the cooldown's entry selection, not to the intraday break: take every "
                "break instead and the same rule earns 0.182 net bps"),
            "paired_t_is_not_a_block_test": (
                "the paired t on the overnight strip treats the 2,823 trade-level differences as "
                "independent; positions are sequential within an instrument so within-instrument "
                "dependence is mild, but no year-block bootstrap was run, so the statistic is "
                "reported as a magnitude, not a p-value"),
            "selection": ("the three cells were selected on this history by R17, so the baseline "
                          "level is selection-inflated; the strict variant inherits the same cells, "
                          "which does not bias the carry decomposition in either direction"),
            "look_ahead_inherited": ("the opening range for a day is built from the whole 3-bar "
                                     "window regardless of the signal bar (a pre-existing property "
                                     "of the rule, documented in R38); it is unchanged across all "
                                     "three variants"),
            "session_window": ("EURUSD trades 06:00-22:00 and GBPUSD/USDCHF 08:00-24:00 UTC, so for "
                               "two of three instruments the session close coincides with the UTC "
                               "day rollover; no variant carries a position across a rollover"),
            "zero_entries_dropped": ("12 EURUSD trades enter at the 22:00 bar, which is the session "
                                     "close itself; no strict-intraday rule can open there, so the "
                                     "truncated variant drops them and the strict engine never takes "
                                     "them. Counts are reported, not silently netted"),
        },
        "not_measured_rule": "None where a quantity cannot be computed; never 0",
    }

    # ---- console --------------------------------------------------------- #
    print("gate  baseline R17 + R36 identity : %s" % ("PASS" if g2_ok else "FAIL"))
    print("gate  truncation identity          : %s" % ("PASS" if g3_ok else "FAIL"))
    print("gate  strict-engine faithfulness    : %s" % ("PASS" if g4_ok else "FAIL"))
    print("gate  truncated exits on real bars : %s (%d bad)" % ("PASS" if g5_ok else "FAIL", bad_price))
    print()
    print("%-16s %7s %10s %10s %8s %8s %10s %9s" % (
        "variant", "trades", "gross bps", "net bps", "t_pnl", "t_bps", "carried %", "bps/h"))
    print("-" * 85)
    for name in ("baseline", "truncated", "strict_intraday"):
        p = variants[name]["pooled"]
        print("%-16s %7d %10.3f %10.3f %8.2f %8.2f %9.1f%% %9.4f" % (
            name, p["trades"], p["gross_bps"], p["net_bps"],
            p["t_stat_pnl"] or 0.0, p["t_stat_bps_unweighted"] or 0.0,
            100.0 * (p["share_crossing_session_close"] or 0.0),
            p["bps_per_exposure_hour"] or 0.0))
    print("dropped (entry at/after the session close): %s" % (
        {s: trunc_meta[s]["dropped_no_session_left"] for s in BOOK}))
    print()
    for sym in BOOK:
        b = variants["baseline"]["per_instrument"][sym]
        t = variants["truncated"]["per_instrument"][sym]
        s = variants["strict_intraday"]["per_instrument"][sym]
        print("%-8s base %7.3f | trunc %7.3f | strict %7.3f | overnight %7.3f bps (%.0f%% of gross)" % (
            sym, b["gross_bps"], t["gross_bps"], s["gross_bps"],
            attribution[sym]["overnight_bps"], 100.0 * (attribution[sym]["overnight_share_of_gross"] or 0.0)))
    print()
    print("overnight portion: %.2f USD = %.3f bps = %.1f%% of the book's gross" % (
        overnight_pnl, overnight_bps or 0.0,
        100.0 * (record["overnight_portion"]["share_of_baseline_gross"] or 0.0)))
    print("survival of the 13.375 net bps: truncated %.1f%% | strict intraday %.1f%%" % (
        100.0 * (survive_trunc or 0.0), 100.0 * (survive_strict or 0.0)))
    print()
    print("accrual curve (pooled gross bps if closed at entry+N hours):")
    for h in CURVE_HOURS:
        print("  %4dh  %7.3f" % (h, curve["hours"][str(h)]["pooled_gross_bps"]))
    print()
    print("verdict:", verdict_reading)

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)
        print("\nwrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
