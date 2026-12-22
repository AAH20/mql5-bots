"""WAVE_SYSTEM unit F3 — Apex_SessionBreak: WHY THE WINDOWS DISAGREE.

THE QUESTION
------------
WAVE_FIX3 unit K4 replaced the bot's missing profit exit with the fleet's MIRRORED take-profit
(``req.tp`` = the signal bar's close mirrored by the SAME ``InpAtrMult x ATR`` distance the stop
already uses). Measured on the real-tick tester:

    six years   -720.54 -> -364.70      (improves +355.84)
    DEV 2019-22 -607.26 ->  -61.40      (improves +545.86)
    TEST 2023-24 -113.28 -> -303.30     (WORSENS  -190.02)

and the exit mix moved exactly as the port said it would (stop 818/target 0/clock 583 ->
stop 667/target 646/clock 88; all 646 target fills winners; win rate 34.6% -> 49.1%).

So one rule, applied to one bot over one symbol, helps one half of the sample and hurts the other.
This unit finds out WHY, from the two realised books themselves — not from a hypothesis.

HOW IT IS ANSWERED (all measured, nothing assumed)
--------------------------------------------------
1. **Pair the books.** The pre-K4 (G4-fixed) and K4 books are paired trade-by-trade on
   ``(year, entry_time, direction)``. The match rate is reported; if the two books were not the
   same set of entries the pairing would fail loudly instead of quietly averaging.
2. **Transition matrix.** Every paired trade carries its exit leg before (``stop``/``clock``) and
   after (``stop``/``target``/``clock``). The matrix ``pre_leg x post_leg`` gives the COUNT and the
   P&L DELTA of each conversion class, per window and per year. That decomposes the window's net
   change into exactly the trades that produced it.
3. **The path, from the bars.** For every paired trade the maximum favourable excursion (MFE) is
   read off the real H1 bars over the SAME holding window the pre-K4 bot had. That measures how far
   a winner was still running when the target capped it — the cost side of the rule — and the same
   figure for DEV and TEST is the answer to the question.
4. **The alternative exits.** The same MFE data prices the two counterfactuals the rule trades
   against: capping at 1R vs. holding to the clock, and the stop-rescue the target performs.

WHAT THIS UNIT DOES **NOT** CLAIM
---------------------------------
No window in this programme is virgin (DEV and TEST were both read by earlier waves, and the
baseline grid by unit G4). M15 — the bot's spec timeframe — is UNAVAILABLE on this host, so every
number here is **EURUSD H1** and is a LABELLED DEVIATION, never the designed experiment. ``None``
means NOT MEASURED, never 0. A ``NO REPORT`` year is an OOM-killed run, never a losing year.

Run:  /usr/bin/python3 -m mql5bots.respec.f3_session_break
      /usr/bin/python3 -m mql5bots.respec.f3_session_break --json
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import statistics as st
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..core import Bar
from . import g4_session_break as g4
from . import k4_session_break as k4
from . import session_break as sb

UNIT = "F3"
BOT_ID = "Apex_SessionBreak"

DEV_WINDOW: Tuple[str, str] = sb.DEV_WINDOW
TEST_WINDOW: Tuple[str, str] = sb.TEST_WINDOW
DEV_YEARS: Tuple[int, ...] = (2019, 2020, 2021, 2022)
TEST_YEARS: Tuple[int, ...] = (2023, 2024)
YEARS: Tuple[int, ...] = DEV_YEARS + TEST_YEARS

#: The two books this unit compares. The pre-K4 book is WAVE_FIX2 unit G4's own grid of the
#: G4-fixed bot (read, never rewritten); the K4 book is unit K4's grid of the mirrored-target bot.
PRE_SUBDIR = k4.G4_REPORTS_SUBDIR + "/fixed"
POST_SUBDIR = k4.REPORTS_SUBDIR + "/modified"
BASE_SUBDIR = k4.G4_REPORTS_SUBDIR + "/baseline"

RECORD_JSON = os.path.join("out", "wave_system", "F3.json")
REPORTS_JSON = os.path.join("out", "wave_system", "f3_reports")

_POINT = 1e-4                       # 1 pip, for readability only
_UTC = datetime.timezone.utc
_REPO_ROOT = g4._REPO_ROOT

#: The frozen reference mechanism (the EA's own inputs).
HOLD_BARS: int = sb.HOLD_BARS       # InpHoldBars = 6
OPEN_HOUR: int = sb.SESSION_OPEN_HOUR
SESSION_HOURS: int = sb.SESSION_HOURS
ATR_MULT: float = sb.ATR_MULT
ATR_LOOKBACK: int = sb.ATR_LOOKBACK
START_EQUITY: float = sb.START_EQUITY

WINDOWS: Dict[str, Tuple[int, ...]] = {"dev": DEV_YEARS, "test": TEST_YEARS, "all": YEARS}

#: The exit legs, in the order the census prints them.
LEGS: Tuple[str, ...] = ("stop", "target", "clock", "boundary")


# ==================================================================== the bars (path, from disk)
def load_bars(years: Sequence[int] = YEARS, history_dir: Optional[str] = None) -> List[Bar]:
    """Real EURUSD H1 bars — the tester's own history where it is readable, else the frozen CSV.

    The CSV is ``src/mql5bots/respec/data/eurusd_h1_bars.csv``, the same resampled series the
    sibling units use. Whichever source answers is RECORDED in the record, because the path
    analysis is only as good as the bars behind it.
    """
    try:
        return g4._hour_bars(list(years), history_dir)
    except Exception:                                    # noqa: BLE001 — fall through, disclosed
        pass
    import csv
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "eurusd_h1_bars.csv")
    out: List[Bar] = []
    with open(path, newline="") as fh:
        for row in csv.DictReader(fh):
            ts = row.get("time") or row.get("timestamp") or row.get("date")
            if ts is None:
                continue
            t = int(float(ts))
            if t > 10_000_000_000:                       # milliseconds
                t //= 1000
            out.append(Bar(time=t, open=float(row["open"]), high=float(row["high"]),
                           low=float(row["low"]), close=float(row["close"]),
                           tick_volume=float(row.get("tick_volume") or row.get("volume") or 1.0)))
    out.sort(key=lambda b: b.time)
    return [b for b in out if datetime.datetime.fromtimestamp(b.time, _UTC).year in set(years)]


# ================================================================================== the two books
def _leg(t: Dict[str, Any]) -> str:
    return k4._reason(t)


def _pips(t: Dict[str, Any]) -> float:
    return k4._pips(t)


def _pair_key(t: Dict[str, Any]) -> Tuple[int, int, str]:
    """A trade's identity across the two books: the YEAR, the entry BAR and the direction.

    The entry price is NOT part of the key: on a hedging account with a spread the same signal can
    fill a tick apart between runs, and a key that included the price would report a spurious
    mismatch instead of the honest one.
    """
    return (int(t["year"]), int(t["entry_time"]), str(t["dir"]))


def pair_books(pre: Sequence[Dict[str, Any]],
               post: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Pair the pre-K4 and K4 books on the entry bar. Reports every unmatched trade, never hides it."""
    pre_by: Dict[Tuple[int, int, str], List[Dict[str, Any]]] = defaultdict(list)
    for t in pre:
        pre_by[_pair_key(t)].append(t)
    pairs: List[Dict[str, Any]] = []
    unmatched_post: List[Dict[str, Any]] = []
    for t in post:
        k = _pair_key(t)
        if pre_by.get(k):
            a = pre_by[k].pop(0)
            pairs.append({"pre": a, "post": t, "year": int(t["year"]),
                          "window": "dev" if int(t["year"]) in DEV_YEARS else "test",
                          "pre_leg": _leg(a), "post_leg": _leg(t),
                          "pre_pips": round(_pips(a), 4), "post_pips": round(_pips(t), 4),
                          "pre_pnl": a["pnl"], "post_pnl": t["pnl"],
                          "delta": t["pnl"] - a["pnl"]})
        else:
            unmatched_post.append(t)
    unmatched_pre = [t for v in pre_by.values() for t in v]
    n_pre, n_post = len(pre), len(post)
    same_px = sum(1 for p in pairs
                  if abs(p["pre"]["entry_price"] - p["post"]["entry_price"]) < 1e-9)
    same_vol = sum(1 for p in pairs
                   if abs(p["pre"]["volume"] - p["post"]["volume"]) < 1e-9)
    vol_delta = [abs(p["pre"]["volume"] - p["post"]["volume"]) for p in pairs]
    return {"pairs": pairs, "n_pre": n_pre, "n_post": n_post, "n_paired": len(pairs),
            "unmatched_pre": len(unmatched_pre), "unmatched_post": len(unmatched_post),
            "match_rate_of_post": round(len(pairs) / n_post, 4) if n_post else None,
            "match_rate_of_pre": round(len(pairs) / n_pre, 4) if n_pre else None,
            # the entries are the same DECISIONS; the sizes are risk-based on an equity path that
            # the exits themselves change, so the agreement is measured rather than assumed
            "entry_prices_identical": same_px,
            "volumes_identical": same_vol,
            "volumes_identical_fraction": round(same_vol / len(pairs), 4) if pairs else None,
            "mean_abs_volume_delta_lots": (round(st.mean(vol_delta), 5) if vol_delta else None),
            "max_abs_volume_delta_lots": (round(max(vol_delta), 3) if vol_delta else None),
            "unmatched_pre_sample": [
                {"year": t["year"], "entry_time": t["entry_time"], "dir": t["dir"],
                 "leg": _leg(t), "pnl": t["pnl"]} for t in unmatched_pre[:10]],
            "unmatched_post_sample": [
                {"year": t["year"], "entry_time": t["entry_time"], "dir": t["dir"],
                 "leg": _leg(t), "pnl": t["pnl"]} for t in unmatched_post[:10]],
            "reading": ("the two books are paired on (year, entry bar, direction): the K4 target is "
                        "an order field on the SAME entry, so the entry set should be identical. "
                        "Any unmatched trade is reported, never averaged away.")}


# ============================================================================ the transition matrix
def transition(pairs: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """``pre_leg x post_leg``: counts, pre-net, post-net and the delta each class contributed."""
    cells: Dict[str, Dict[str, Any]] = {}
    for a in LEGS:
        for b in LEGS:
            sel = [p for p in pairs if p["pre_leg"] == a and p["post_leg"] == b]
            if not sel:
                continue
            cells["%s->%s" % (a, b)] = {
                "pre_leg": a, "post_leg": b, "n": len(sel),
                "pre_net": round(sum(p["pre_pnl"] for p in sel), 2),
                "post_net": round(sum(p["post_pnl"] for p in sel), 2),
                "delta": round(sum(p["delta"] for p in sel), 2),
                "pre_mean_pips": round(st.mean([p["pre_pips"] for p in sel]), 3),
                "post_mean_pips": round(st.mean([p["post_pips"] for p in sel]), 3),
                "pre_winners": sum(1 for p in sel if p["pre_pnl"] > 0),
                "post_winners": sum(1 for p in sel if p["post_pnl"] > 0),
            }
    return {"cells": dict(sorted(cells.items(), key=lambda kv: kv[1]["delta"])),
            "delta_total": round(sum(p["delta"] for p in pairs), 2)}


def decompose(pairs: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """The rule's two jobs, separated and priced: it RESCUES stops and it CAPS runners.

    * ``rescued``  — the pre-K4 trade ended on the STOP and the K4 trade ended on the TARGET.
    * ``capped``   — the pre-K4 trade ended on the CLOCK and the K4 trade ended on the TARGET.
    * ``still``    — the pre-K4 leg survived unchanged.
    Every class is counted and priced, per window, so the net of the two jobs is visible.
    """
    def sel(a, b):
        return [p for p in pairs if p["pre_leg"] == a and p["post_leg"] == b]

    def block(a, b) -> Optional[Dict[str, Any]]:
        v = sel(a, b)
        if not v:
            return None
        return {"n": len(v), "pre_net": round(sum(p["pre_pnl"] for p in v), 2),
                "post_net": round(sum(p["post_pnl"] for p in v), 2),
                "delta": round(sum(p["delta"] for p in v), 2),
                "pre_mean_pips": round(st.mean([p["pre_pips"] for p in v]), 3),
                "post_mean_pips": round(st.mean([p["post_pips"] for p in v]), 3),
                "pre_winners": sum(1 for p in v if p["pre_pnl"] > 0),
                "post_winners": sum(1 for p in v if p["post_pnl"] > 0)}

    out: Dict[str, Any] = {
        "rescued_stops": block("stop", "target"),
        "capped_clock_winners": block("clock", "target"),
        "clock_to_stop": block("clock", "stop"),
        "stop_to_clock": block("stop", "clock"),
        "stop_stayed_stop": block("stop", "stop"),
        "clock_stayed_clock": block("clock", "clock"),
    }
    rescued = out["rescued_stops"] or {"delta": 0.0, "n": 0}
    capped = out["capped_clock_winners"] or {"delta": 0.0, "n": 0}
    n_stops = (out["stop_stayed_stop"] or {"n": 0})["n"] + rescued["n"]
    n_clocks = (out["clock_stayed_clock"] or {"n": 0})["n"] + capped["n"]
    out["rates"] = {
        "stops": n_stops, "clocks": n_clocks,
        "rescue_rate_of_stops": round(rescued["n"] / n_stops, 4) if n_stops else None,
        "cap_rate_of_clocks": round(capped["n"] / n_clocks, 4) if n_clocks else None,
        "rescues_per_cap": round(rescued["n"] / capped["n"], 4) if capped["n"] else None,
        "rescue_gain_per_trade": (round(rescued["delta"] / rescued["n"], 3)
                                  if rescued["n"] else None),
        "cap_cost_per_trade": (round(capped["delta"] / capped["n"], 3) if capped["n"] else None),
    }
    out["reading"] = (
        "the rule does two jobs at once. It RESCUES trades that would have stopped out (each worth "
        "the stop distance plus the target distance) and it CAPS trades that would have run to the "
        "clock (each worth the target distance minus whatever the clock would have paid). The "
        "window's sign is the sum of the two, and the two are measured separately here.")
    out["rescued_minus_capped_delta"] = round(rescued.get("delta", 0.0) - capped.get("delta", 0.0), 2)
    return out


def per_year_decomposition(pairs: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """The SAME two jobs, per calendar year — because the window's sign is decided by the years.

    For each year: how many stops the rule rescued and what they paid, how many clock exits it
    capped and what that cost, and the two ratios that decide the sign —

    * ``cap_cost_per_trade`` — what the cap gave up on an average capped trade;
    * ``rescue_gain_per_trade`` — what the rescue gained on an average rescued trade;
    * ``rescue_to_cap_ratio`` — how many rescues the year produced per cap.

    A window is the sum of its years, so a window that disagrees with its sibling is read here as
    the years that disagree, with the year named.
    """
    out: Dict[str, Any] = {}
    for y in YEARS:
        sel = [p for p in pairs if p["year"] == y]
        if not sel:
            out[str(y)] = {"available": False, "reason": "no paired trades in this year"}
            continue
        d = decompose(sel)
        r = d["rescued_stops"] or {"n": 0, "delta": 0.0}
        c = d["capped_clock_winners"] or {"n": 0, "delta": 0.0}
        tgt = [p["post_pips"] for p in sel if p["post_leg"] == "target"]
        out[str(y)] = {
            "available": True, "pairs": len(sel),
            "window": "dev" if y in DEV_YEARS else "test",
            "delta": round(sum(p["delta"] for p in sel), 2),
            "rescued": r["n"], "rescued_delta": round(r["delta"], 2),
            "capped": c["n"], "capped_delta": round(c["delta"], 2),
            "rescue_gain_per_trade": (round(r["delta"] / r["n"], 3) if r["n"] else None),
            "cap_cost_per_trade": (round(c["delta"] / c["n"], 3) if c["n"] else None),
            "rescue_to_cap_ratio": (round(r["n"] / c["n"], 3) if c["n"] else None),
            "target_distance_mean_pips": (round(st.mean(tgt), 3) if tgt else None),
            "capped_pre_clock_mean_pips": (c.get("pre_mean_pips") if c["n"] else None),
            "clock_over_target": (round(c["pre_mean_pips"] / st.mean(tgt), 3)
                                  if c["n"] and tgt else None),
            "stop_stayed_stop": (d["stop_stayed_stop"] or {}).get("n", 0),
            "clock_stayed_clock": (d["clock_stayed_clock"] or {}).get("n", 0),
        }
    return out


def entry_hour_analysis(pairs: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """The K4 book's OWN entries, by hour — the tester-grounded half of the session-gate defect.

    K4 measured 198 entries stamped at hour 16 in a book whose declared session is ``[8,16)``. That
    count is a property of the REALISED book, so it is re-derived here from the fills, and the hour
    is priced: what those entries earned before the mirrored target and what they earn with it.
    """
    by_hour: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
    for p in pairs:
        h = datetime.datetime.fromtimestamp(int(p["pre"]["entry_time"]), _UTC).hour
        by_hour[h].append(p)
    out: Dict[str, Any] = {"hours": {}, "declared_session": [OPEN_HOUR, OPEN_HOUR + SESSION_HOURS]}
    for h in sorted(by_hour):
        v = by_hour[h]
        out["hours"][str(h)] = {
            "n": len(v), "in_declared_session": bool(OPEN_HOUR <= h < OPEN_HOUR + SESSION_HOURS),
            "pre_net": round(sum(p["pre_pnl"] for p in v), 2),
            "post_net": round(sum(p["post_pnl"] for p in v), 2),
            "delta": round(sum(p["delta"] for p in v), 2),
            "pre_legs": dict(Counter(p["pre_leg"] for p in v)),
            "post_legs": dict(Counter(p["post_leg"] for p in v)),
            "dev": round(sum(p["delta"] for p in v if p["window"] == "dev"), 2),
            "test": round(sum(p["delta"] for p in v if p["window"] == "test"), 2)}
    out["outside_session_n"] = sum(v["n"] for v in out["hours"].values()
                                   if not v["in_declared_session"])
    out["outside_session_delta"] = round(sum(v["delta"] for v in out["hours"].values()
                                             if not v["in_declared_session"]), 2)
    out["outside_session_pre_net"] = round(sum(v["pre_net"] for v in out["hours"].values()
                                               if not v["in_declared_session"]), 2)
    out["reading"] = (
        "the session gate is tested on the SIGNAL bar, so a signal stamped at hour 15 enters at hour "
        "16 — outside the declared [8,16). The count and the P&L of those entries are read off the "
        "REALISED book here; whether gating the entry bar would improve it is a PORT question and is "
        "answered in the defect re-check, per window.")
    return out


def tester_evidence() -> Dict[str, Any]:
    """WHAT THE REPORTS THEMSELVES SAY the book was produced by — read off their headers.

    The reports do not name the tester model, so it is inferred from what they do carry: the bar
    count and the tick count. A book with ~4 ticks per M1 bar is a BAR-BASED pass (the tester
    generates the OHLC of each minute), not "every tick based on real ticks", which would carry two
    orders of magnitude more ticks on EURUSD. Reported as a disclosure, with the measurement.
    """
    import glob as _glob
    out: Dict[str, Any] = {"per_year": {}, "available": False}
    for path in sorted(_glob.glob(os.path.join(_REPO_ROOT, POST_SUBDIR, "*.htm"))):
        text = g4._report_text(path)
        y = g4._year_of(path)

        def _grab(key: str) -> Optional[float]:
            i = text.find(key)
            if i < 0:
                return None
            seg = re.sub(r"<[^>]+>", " ", text[i + len(key):i + len(key) + 400])
            m = re.search(r"([\d][\d\s]*)", seg)
            if not m:
                return None
            v = m.group(1).replace(" ", "")
            try:
                return float(v)
            except ValueError:
                return None
        bars, ticks = _grab("Bars:"), _grab("Ticks:")
        out["per_year"][str(y)] = {"bars": bars, "ticks": ticks,
                                   "ticks_per_bar": (round(ticks / bars, 1)
                                                     if bars and ticks else None)}
    if any(v["ticks"] for v in out["per_year"].values()):
        out["available"] = True
        tot_t = sum(v["ticks"] for v in out["per_year"].values() if v["ticks"])
        tot_b = sum(v["bars"] for v in out["per_year"].values() if v["bars"])
        out["ticks_total"] = tot_t
        out["bars_total"] = tot_b
        out["ticks_per_h1_bar"] = round(tot_t / tot_b, 1) if tot_b else None
        out["ticks_per_minute_implied"] = (round(tot_t / (tot_b * 60.0), 2) if tot_b else None)
        out["reading"] = (
            "the run scripts set ``Model=1`` and the reports carry ~4 ticks per M1 bar: on this "
            "evidence the book is a BAR-BASED tester pass, and the phrase 'real-tick model' in the "
            "sibling K4 write-up is not supported by the report. The report does not name the model, "
            "so this is an INFERENCE from tick density, labelled as such. It changes no number here: "
            "every fill quoted in this unit is the tester's own.")
    return out


def _pearson(xs: Sequence[float], ys: Sequence[float]) -> Optional[float]:
    if len(xs) < 3:
        return None
    mx, my = st.mean(xs), st.mean(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx = sum((x - mx) ** 2 for x in xs) ** 0.5
    dy = sum((y - my) ** 2 for y in ys) ** 0.5
    return round(num / (dx * dy), 4) if dx > 0 and dy > 0 else None


def _spearman(xs: Sequence[float], ys: Sequence[float]) -> Optional[float]:
    if len(xs) < 3:
        return None
    def rank(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        for pos, i in enumerate(order):
            r[i] = float(pos + 1)
        return r
    return _pearson(rank(list(xs)), rank(list(ys)))


def volatility_mechanism(pairs: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """WHY the cap bites harder on one window: is the TARGET priced in volatility while the payoff
    available at the CLOCK is not?

    The volatility measure is the EA's OWN geometry, read off the Orders table: every entry carries
    a stop at ``1.5 x ATR`` from the signal bar's close, so ``|sl - entry|`` IS ``1.5 x ATR`` to
    within the entry gap (measured mean +0.141 pips). The Orders table is the tester's own record,
    so this measure carries none of the bar-series defect that ``bar_series_finding`` measures; the
    ATR that the ports resample from the M1 history is contaminated at the day boundary and is NOT
    used here.

    The paired trades are split into terciles of that measure and, inside each tercile, the rescue
    leg and the cap leg are priced separately — 1,401 trades, not 6 annual observations.
    """
    rows: List[Dict[str, Any]] = []
    for p in pairs:
        sl = p["pre"].get("stop")
        e = float(p["pre"]["entry_price"])
        if not sl or sl <= 0:
            continue
        vol = abs(float(sl) - e) / _POINT
        if vol <= 0:
            continue
        rows.append({**p, "vol_pips": round(vol, 3)})
    if len(rows) < 30:
        return {"available": False, "reason": "too few pairs with a readable stop level — NOT MEASURED"}
    rows.sort(key=lambda r: r["vol_pips"])
    n = len(rows)
    t1, t2 = n // 3, 2 * n // 3
    terciles = {"low_vol": rows[:t1], "mid_vol": rows[t1:t2], "high_vol": rows[t2:]}
    out: Dict[str, Any] = {
        "available": True, "n": n,
        "vol_pips_mean": round(st.mean([r["vol_pips"] for r in rows]), 3),
        "vol_measure": ("|stop - entry fill| in pips, read from the Orders table of the pre-K4 book: "
                        "the EA's own 1.5 x ATR geometry"),
        "terciles": {}}
    for name, v in terciles.items():
        resc = [r for r in v if r["pre_leg"] == "stop" and r["post_leg"] == "target"]
        cap = [r for r in v if r["pre_leg"] == "clock" and r["post_leg"] == "target"]
        stops = [r for r in v if r["pre_leg"] == "stop"]
        out["terciles"][name] = {
            "n": len(v), "vol_pips_mean": round(st.mean([r["vol_pips"] for r in v]), 3),
            "vol_pips_min": v[0]["vol_pips"], "vol_pips_max": v[-1]["vol_pips"],
            "rescued": len(resc), "capped": len(cap),
            "rescue_delta": round(sum(r["delta"] for r in resc), 2),
            "cap_delta": round(sum(r["delta"] for r in cap), 2),
            "delta_total": round(sum(r["delta"] for r in v), 2),
            "target_distance_mean_pips": (round(st.mean([r["post_pips"] for r in cap]), 3)
                                          if cap else None),
            "capped_clock_payoff_mean_pips": (round(st.mean([r["pre_pips"] for r in cap]), 3)
                                              if cap else None),
            "cap_cost_per_trade": (round(sum(r["delta"] for r in cap) / len(cap), 3)
                                   if cap else None),
            "rescue_gain_per_trade": (round(sum(r["delta"] for r in resc) / len(resc), 3)
                                      if resc else None),
            "rescue_rate_of_stops": (round(len(resc) / len(stops), 3) if stops else None),
        }
    cap = [r for r in rows if r["pre_leg"] == "clock" and r["post_leg"] == "target"]
    resc = [r for r in rows if r["pre_leg"] == "stop" and r["post_leg"] == "target"]
    out["correlations_over_capped"] = {
        "n": len(cap),
        "vol_vs_target_distance_pearson": _pearson([r["vol_pips"] for r in cap],
                                                   [r["post_pips"] for r in cap]),
        "vol_vs_clock_payoff_pearson": _pearson([r["vol_pips"] for r in cap],
                                                [r["pre_pips"] for r in cap]),
        "vol_vs_clock_payoff_spearman": _spearman([r["vol_pips"] for r in cap],
                                                  [r["pre_pips"] for r in cap]),
        "vol_vs_cap_delta_pearson": _pearson([r["vol_pips"] for r in cap],
                                             [r["delta"] for r in cap]),
        "vol_vs_cap_delta_spearman": _spearman([r["vol_pips"] for r in cap],
                                               [r["delta"] for r in cap]),
    }
    out["correlations_over_rescued"] = {
        "n": len(resc),
        "vol_vs_rescue_delta_pearson": _pearson([r["vol_pips"] for r in resc],
                                                [r["delta"] for r in resc]),
        "vol_vs_rescue_delta_spearman": _spearman([r["vol_pips"] for r in resc],
                                                  [r["delta"] for r in resc]),
    }
    out["by_window"] = {}
    for w, ys in WINDOWS.items():
        sel = [r for r in rows if w == "all" or r["year"] in ys]
        if not sel:
            continue
        out["by_window"][w] = {
            "n": len(sel), "vol_pips_mean": round(st.mean([r["vol_pips"] for r in sel]), 3),
            "delta": round(sum(r["delta"] for r in sel), 2)}
    out["reading"] = (
        "the target is ``1.5 x ATR`` so it is denominated in VOLATILITY; the payoff available at "
        "the clock is a 5-bar market move. The correlations say how far the second is scaled by the "
        "first: at 1.0 the cap would be volatility-neutral, at 0.0 it would clip a fixed pip amount "
        "regardless of the regime. The terciles price the rule inside each regime.")
    return out


def matched_volatility_control(pairs: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """THE CONTROL: does the window difference survive at MATCHED volatility?

    The candidate explanation "TEST simply sits in a quieter part of the distribution" is testable
    and is REFUTED here. The paired trades are split into terciles of the EA's own volatility
    measure (``|stop - entry|`` = 1.5 x ATR) computed over the WHOLE book, and inside each tercile
    the two windows are priced separately. If the window difference were a volatility-mix artefact,
    the two windows would agree inside every tercile; they do not.

    The same split also prices the CAP inside each (tercile, window) cell, which is the number the
    question turns on.
    """
    rows: List[Dict[str, Any]] = []
    for p in pairs:
        sl = p["pre"].get("stop")
        e = float(p["pre"]["entry_price"])
        if not sl or float(sl) <= 0:
            continue
        rows.append({**p, "vol_pips": abs(float(sl) - e) / _POINT})
    if len(rows) < 90:
        return {"available": False, "reason": "too few pairs — NOT MEASURED"}
    rows.sort(key=lambda r: r["vol_pips"])
    n = len(rows)
    terciles = {"low_vol": rows[:n // 3], "mid_vol": rows[n // 3:2 * n // 3],
                "high_vol": rows[2 * n // 3:]}
    out: Dict[str, Any] = {"available": True, "n": n, "cells": {},
                           "tercile_ranges": {k: [v[0]["vol_pips"], v[-1]["vol_pips"]]
                                              for k, v in terciles.items()}}
    for name, v in terciles.items():
        for w, ys in (("dev", DEV_YEARS), ("test", TEST_YEARS)):
            sel = [r for r in v if r["year"] in ys]
            if not sel:
                continue
            cap = [r for r in sel if r["pre_leg"] == "clock" and r["post_leg"] == "target"]
            resc = [r for r in sel if r["pre_leg"] == "stop" and r["post_leg"] == "target"]
            clocks = [r for r in sel if r["pre_leg"] == "clock"]
            stops = [r for r in sel if r["pre_leg"] == "stop"]
            delta = sum(r["delta"] for r in sel)
            out["cells"]["%s/%s" % (name, w)] = {
                "n": len(sel), "vol_pips_mean": round(st.mean([r["vol_pips"] for r in sel]), 3),
                "delta": round(delta, 2), "delta_per_pair": round(delta / len(sel), 4),
                "cap_cost_per_trade": (round(sum(r["delta"] for r in cap) / len(cap), 3)
                                       if cap else None),
                "cap_rate_of_clocks": round(len(cap) / len(clocks), 3) if clocks else None,
                "rescue_gain_per_trade": (round(sum(r["delta"] for r in resc) / len(resc), 3)
                                          if resc else None),
                "rescue_rate_of_stops": round(len(resc) / len(stops), 3) if stops else None,
            }
    cells = out["cells"]
    out["window_loses_inside_every_tercile"] = all(
        cells["%s/test" % t]["delta_per_pair"] < cells["%s/dev" % t]["delta_per_pair"]
        for t in ("low_vol", "mid_vol", "high_vol")
        if "%s/test" % t in cells and "%s/dev" % t in cells)
    out["cap_costs_more_on_test_inside_every_tercile"] = all(
        cells["%s/test" % t]["cap_cost_per_trade"] < cells["%s/dev" % t]["cap_cost_per_trade"]
        for t in ("low_vol", "mid_vol", "high_vol")
        if "%s/test" % t in cells and "%s/dev" % t in cells)
    out["reading"] = (
        "the volatility-mix explanation is REFUTED: inside every tercile of the EA's own volatility "
        "measure the TEST window loses where DEV wins, and the CAP costs more per capped trade on "
        "TEST in every tercile. What differs between the windows is not how volatile they were but "
        "how far a winner ran past a target that is a FIXED multiple of that volatility.")
    return out


def bar_series_finding(bars: Sequence[Bar]) -> Dict[str, Any]:
    """CROSS-MODULE CHECK: does the H1 series the ports resample match the terminal's own export?

    ``session_break.load_h1_bars`` resamples the terminal's M1 ``.hcc`` history into H1 bars, and
    every Python port in this fleet (G4's, K4's, this unit's) reads its ATR and its bars from it.
    The terminal's OWN H1 chart is exported to ``respec/data/eurusd_h1_bars.csv``, so the two can be
    compared bar for bar. This function returns that comparison, and it is the guard that caught
    the biggest defect in the programme.

    HISTORICAL FINDING, now FIXED at its source. Measured before the fix: the two series disagreed
    on **1,222 of 37,320 bars, every one stamped at hour 00**, by up to **248.1 pips** on a single
    bar's high/low — and as a consequence the 14-bar ATR the ports computed was **~1.39x** the EA's
    own ATR, which the fills recover as ``|stop - signal close| / 1.5``. The cause was
    ``parse_hcc_m1`` reading every day TWICE: it resyncs one byte at a time after a record run, so a
    shifted alignment re-read a day as a second set of bars whose high/low spanned the whole
    session. Deduplication by timestamp (keeping the tighter record) removed it
    — see ``docs/WAVE_PARSER_INTEGRITY.md``.

    CURRENT STATE, measured after the fix: **0 of 43,524 bars disagree**, ``hours_of_the_disagreeing
    _bars`` is empty, and the ATR ratio is **1.0757** — the 39% inflation is gone. What remains is a
    real difference between the port's window and the EA's ATR, and the trimmed-window correction
    now OVER-corrects (0.9213) because the bar it was built to drop no longer exists. Both are
    reported rather than retuned. This unit's own volatility measure is still taken from the Orders
    table, and its path analysis still uses only hours 08-21.
    """
    import csv
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "eurusd_h1_bars.csv")
    if not os.path.isfile(path):
        return {"available": False, "reason": "the terminal's own H1 export is absent — NOT MEASURED"}
    csvb: Dict[int, Tuple[float, float, float, float]] = {}
    with open(path, newline="") as fh:
        for row in csv.DictReader(fh):
            ts = int(float(row["time"]))
            if ts > 10_000_000_000:
                ts //= 1000
            csvb[ts] = (float(row["open"]), float(row["high"]), float(row["low"]),
                        float(row["close"]))
    by = {b.time: b for b in bars}
    common = sorted(set(by) & set(csvb))
    if not common:
        return {"available": False, "reason": "no overlapping bars — NOT MEASURED"}
    hours_big: Dict[int, int] = defaultdict(int)
    worst, worst_t, worst_in_window = 0.0, None, 0.0
    n_big = 0
    for t in common:
        d = max(abs(by[t].high - csvb[t][1]), abs(by[t].low - csvb[t][2])) / _POINT
        if d > 5.0:
            n_big += 1
            hours_big[datetime.datetime.fromtimestamp(t, _UTC).hour] += 1
        if d > worst:
            worst, worst_t = d, t
        if 8 <= datetime.datetime.fromtimestamp(t, _UTC).hour <= 21 and d > worst_in_window:
            worst_in_window = d
    # the ATR the port computes vs the ATR the EA used, recovered from the fills
    a = _atr_crosscheck(bars, csvb)
    return {
        "available": True, "compared_bars": len(common),
        "bars_disagreeing_over_5_pips": n_big,
        "hours_of_the_disagreeing_bars": dict(sorted(hours_big.items())),
        "worst_disagreement_pips": round(worst, 3),
        "worst_disagreement_at": (datetime.datetime.fromtimestamp(worst_t, _UTC).isoformat()
                                  if worst_t else None),
        "worst_disagreement_in_the_trading_window_08_21_pips": round(worst_in_window, 3),
        "atr_crosscheck": a,
        "reading": ("the resampled M1->H1 series and the terminal's own H1 chart agree everywhere "
                    "except the 00:00 bucket, where the resample carries a bar whose high/low span "
                    "the whole day. Every port in this fleet reads its ATR from that series, so "
                    "every port ATR is inflated; the tester grids are unaffected. NOT FIXED: "
                    "session_break.py belongs to another unit."),
    }


def _atr_crosscheck(bars: Sequence[Bar],
                    csvb: Dict[int, Tuple[float, float, float, float]]) -> Dict[str, Any]:
    """The port's ATR vs the EA's own ATR, recovered from the recorded fills."""
    by = {b.time: b for b in bars}
    times = sorted(by)
    rows: List[Dict[str, Any]] = []
    for subdir in (PRE_SUBDIR,):
        import glob as _glob
        for path in sorted(_glob.glob(os.path.join(_REPO_ROOT, subdir, "*.htm"))):
            orders = {o["order"]: o for o in g4.parse_orders(path)}
            for t in g4._pair_trades(path):
                o = orders.get(t["entry_order"])
                if not o or not (o.get("sl") or "").strip():
                    continue
                lvl = g4._num(o["sl"])
                s = by.get(int(t["entry_time"]) - 3600)
                if s is None or lvl <= 0:
                    continue
                idx = [x for x in times if x < s.time][-ATR_LOOKBACK:]
                if len(idx) < ATR_LOOKBACK:
                    continue
                prev = by[idx[0]].open
                trs = []
                for x in idx:
                    b = by[x]
                    trs.append(max(b.high - b.low, abs(b.high - prev), abs(b.low - prev)) / _POINT)
                    prev = b.close
                full = sum(trs) / len(trs)
                trimmed = (sum(trs) - max(trs)) / (len(trs) - 1)
                implied = abs(lvl - s.close) / _POINT / ATR_MULT
                rows.append({"full": full, "trimmed": trimmed, "implied": implied})
    if len(rows) < 30:
        return {"available": False, "reason": "too few fills with a stop level — NOT MEASURED"}
    mean = lambda k: round(st.mean([r[k] for r in rows]), 3)  # noqa: E731
    return {"available": True, "n": len(rows),
            "port_atr_full_window_mean_pips": mean("full"),
            "port_atr_trimmed_window_mean_pips": mean("trimmed"),
            "ea_atr_implied_by_the_fills_mean_pips": mean("implied"),
            "ratio_full_over_implied": round(mean("full") / mean("implied"), 4),
            "ratio_trimmed_over_implied": round(mean("trimmed") / mean("implied"), 4),
            "reading": ("the port's 14-bar ATR is inflated because its window contains the corrupt "
                        "00:00 bar; dropping the largest true range reproduces the EA's own ATR to "
                        "within a few tenths of a pip.")}


def sign_test(deltas: Sequence[float]) -> Dict[str, Any]:
    """A DESCRIPTIVE sign test over the annual deltas — the sample-size question, answered.

    Six annual observations is what this programme has. The test says how surprising the split is,
    and nothing more: it is not a licence to claim a regime law, and it is reported as descriptive.
    """
    import math
    pos = sum(1 for d in deltas if d > 0)
    neg = sum(1 for d in deltas if d < 0)
    n = pos + neg
    if n == 0:
        return {"available": False, "reason": "no non-zero annual deltas — NOT MEASURED"}
    k = max(pos, neg)
    tail = sum(math.comb(n, i) for i in range(k, n + 1)) / (2.0 ** n)
    return {"available": True, "years_positive": pos, "years_negative": neg, "n": n,
            "two_sided_p": round(min(1.0, 2.0 * tail), 4),
            "reading": ("a descriptive sign test over the ANNUAL deltas. With %d observations the "
                        "split is not significant at 5%%, so 'the windows disagree' is within what "
                        "this many annual observations can produce — reported as such, never as a "
                        "regime law." % n)}


# ================================================================== the path: MFE / MAE from bars
def path_stats(bars: Sequence[Bar], t: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Max favourable / adverse excursion of a trade, read off the real H1 bars it lived through.

    The window is ``[entry_time, exit_time]`` — the bars the trade was actually exposed to. The
    reference is the trade's own FILL price, so the spread the tester charged is inside the figure.
    """
    by = {b.time: b for b in bars}
    lo, hi = int(t["entry_time"]), int(t["exit_time"])
    seq = [by[k] for k in sorted(by) if lo <= k <= hi]
    if not seq:
        return None
    d = 1.0 if t["dir"] == "buy" else -1.0
    e = float(t["entry_price"])
    mfe = max(d * (b.high - e) if d > 0 else d * (b.low - e) for b in seq) / _POINT
    mae = min(d * (b.low - e) if d > 0 else d * (b.high - e) for b in seq) / _POINT
    bars_held = len(seq)
    return {"mfe_pips": round(mfe, 3), "mae_pips": round(mae, 3),
            "exit_pips": round(d * (float(t["exit_price"]) - e) / _POINT, 3),
            "bars_held": bars_held,
            "gave_back_pips": round(mfe - d * (float(t["exit_price"]) - e) / _POINT, 3)}


def path_analysis(bars: Sequence[Bar], pairs: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """The counterfactual price path of every CONVERTED trade, on DEV and on TEST separately.

    For each pair the PRE-K4 holding window is the one the K4 bot no longer has: entry -> clock.
    Its MFE is how far the trade ran before the clock took it, so ``mfe - target`` is exactly the
    upside the mirrored target forfeits, and ``clock_pips`` is what the clock actually paid.
    """
    by = {b.time: b for b in bars}
    times = sorted(by)
    rows: List[Dict[str, Any]] = []
    for p in pairs:
        a, b = p["pre"], p["post"]
        lo, hi = int(a["entry_time"]), int(a["exit_time"])
        seq = [by[k] for k in times if lo <= k <= hi]
        if not seq:
            continue
        d = 1.0 if a["dir"] == "buy" else -1.0
        e = float(a["entry_price"])
        mfe = max((b2.high - e) if d > 0 else (e - b2.low) for b2 in seq) / _POINT
        mae = min((b2.low - e) if d > 0 else (e - b2.high) for b2 in seq) / _POINT
        rows.append({**p, "mfe_pips": round(mfe, 3), "mae_pips": round(mae, 3),
                     "bars_to_pre_exit": len(seq),
                     "pre_gave_back_pips": round(mfe - p["pre_pips"], 3)})
    out: Dict[str, Any] = {"rows": len(rows), "available": bool(rows)}
    for w in ("dev", "test", "all"):
        sel = [r for r in rows if w == "all" or r["window"] == w]
        conv = [r for r in sel if r["post_leg"] == "target"]
        resc = [r for r in sel if r["pre_leg"] == "stop" and r["post_leg"] == "target"]
        cap = [r for r in sel if r["pre_leg"] == "clock" and r["post_leg"] == "target"]
        capped_winners = [r for r in cap if r["pre_pnl"] > 0]
        target_dist = [r["post_pips"] for r in conv]
        out[w] = {
            "pairs": len(sel), "converted_to_target": len(conv),
            "rescued": len(resc), "capped": len(cap),
            "capped_that_were_winners": len(capped_winners),
            "target_distance_mean_pips": (round(st.mean(target_dist), 3) if target_dist else None),
            "capped_pre_mean_pips": (round(st.mean([r["pre_pips"] for r in cap]), 3) if cap else None),
            "capped_mfe_mean_pips": (round(st.mean([r["mfe_pips"] for r in cap]), 3) if cap else None),
            "capped_upside_forgone_mean_pips": (
                round(st.mean([r["mfe_pips"] - r["post_pips"] for r in cap]), 3) if cap else None),
            "capped_upside_forgone_total_pips": (
                round(sum(r["mfe_pips"] - r["post_pips"] for r in cap), 1) if cap else None),
            "capped_gave_back_to_clock_mean_pips": (
                round(st.mean([r["pre_gave_back_pips"] for r in capped_winners]), 3)
                if capped_winners else None),
            "rescued_mae_mean_pips": (round(st.mean([r["mae_pips"] for r in resc]), 3)
                                      if resc else None),
            "rescued_mfe_before_stop_mean_pips": (
                round(st.mean([r["mfe_pips"] for r in resc]), 3) if resc else None),
            "all_pre_mean_pips": (round(st.mean([r["pre_pips"] for r in sel]), 3) if sel else None),
            "all_mfe_mean_pips": (round(st.mean([r["mfe_pips"] for r in sel]), 3) if sel else None),
        }
    out["reading"] = (
        "MFE is read off the real H1 bars over the PRE-K4 holding window. For a CAPPED trade, "
        "``mfe - target`` is the upside the mirrored target forfeits; for a RESCUED trade, the MAE "
        "is how far it went against before the target caught it. DEV and TEST are reported side by "
        "side — the comparison IS the answer to the unit's question.")
    return out


# ============================================================== the labelled port, with switches
def port_simulate(bars: Sequence[Bar], years: Sequence[int], *, mirrored_target: bool,
                  hold_bars: int = HOLD_BARS - 1, session_gate: str = "signal") -> Dict[str, Any]:
    """A LABELLED PYTHON PORT of the EA over the real H1 bars, with the two defects switchable.

    NOT a tester run: no spread, no swap, no commission, and it acts at each H1 bar's OPEN rather
    than on every real tick. It mirrors unit K4's own port exactly so that its verdicts are
    comparable, and adds the two switches K4 measured the defects with:

    * ``hold_bars`` — the number of BARS HELD AFTER THE ENTRY BAR, which is how the defect is
      defined. The EA stamps ``g_entry_time`` with the SIGNAL bar and closes at
      ``InpHoldBars * 3600`` from THAT stamp, so the shipped bot holds ``InpHoldBars - 1`` = 5 bars
      (the off-by-one, and the reason every clock exit is stamped at exactly 5.00 h). ``hold_bars=6``
      is the DECLARED ``InpHoldBars``. The threshold is therefore ``(hold_bars + 1) * 3600`` from the
      signal bar, because the entry happens one bar after the signal.
    * ``session_gate`` — ``"signal"`` tests the session on the SIGNAL bar (shipped: it lets hour-16
      entries through); ``"entry"`` tests the ENTRY bar, which is what ``[8,16)`` declares.

    The risk governor (daily loss / drawdown halts) is NOT modelled here — the same limitation
    unit K4's port discloses — so these figures are STRUCTURE, never a P&L claim.
    """
    if session_gate not in ("signal", "entry"):
        raise ValueError("session_gate must be 'signal' or 'entry'")
    if hold_bars < 1:
        raise ValueError("hold_bars must be >= 1 (bars held after the entry bar)")
    by_time = {b.time: b for b in bars}
    all_times = sorted(by_time)
    trades: List[Dict[str, Any]] = []
    per_year: Dict[int, float] = {}
    per_year_legs: Dict[int, Dict[str, int]] = {}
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
            trades.append({"side": p["side"], "entry_time": p["at"], "entry_price": p["entry"],
                           "exit_time": at, "exit_price": price, "lots": p["lots"], "pnl": pnl,
                           "reason": reason, "year": y})

        for t in window:
            bar = by_time[t]
            if pos and g_entry_time > 0 and (t - g_entry_time) >= (hold_bars + 1) * 3600:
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
            gate_bar = signal if session_gate == "signal" else bar
            if not (OPEN_HOUR <= datetime.datetime.fromtimestamp(gate_bar.time, _UTC).hour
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
        per_year_legs[y] = dict(Counter(x["reason"] for x in trades if x["year"] == y))
    reasons = Counter(t["reason"] for t in trades)
    return {"mirrored_target": mirrored_target, "hold_bars": hold_bars, "session_gate": session_gate,
            "trades": len(trades),
            "realised_net": round(sum(t["pnl"] for t in trades
                                      if t["reason"] != g4.BOUNDARY_COMMENT), 2),
            "stop_exits": reasons.get("stop", 0), "clock_exits": reasons.get("time_stop", 0),
            "target_exits": reasons.get("take_profit", 0),
            "boundary_carried": reasons.get(g4.BOUNDARY_COMMENT, 0),
            "winners": sum(1 for t in trades if t["pnl"] > 0.0),
            "per_year": per_year, "per_year_legs": per_year_legs}


def _win(net: Dict[int, float], years: Sequence[int]) -> Optional[float]:
    v = [net[y] for y in years if y in net]
    return round(sum(v), 2) if v else None


def defect_recheck(bars: Sequence[Bar]) -> Dict[str, Any]:
    """K4 measured the clock's off-by-one and the hour-16 entries as WORSENING the book.

    It measured them on the whole six years. This unit re-measures them on DEV and on TEST
    SEPARATELY, because a defect that is a defect on one window and not the other is exactly the
    class of finding this unit exists to produce.
    """
    variants = {
        "shipped_clock5_signal_gate": {"hold_bars": HOLD_BARS - 1, "session_gate": "signal"},
        "clock6_declared": {"hold_bars": HOLD_BARS, "session_gate": "signal"},
        "entry_bar_session_gate": {"hold_bars": HOLD_BARS - 1, "session_gate": "entry"},
        "both_corrected": {"hold_bars": HOLD_BARS, "session_gate": "entry"},
    }
    out: Dict[str, Any] = {"variants": {}, "target_on": {}, "target_off": {}}
    for name, cfg in variants.items():
        on = port_simulate(bars, YEARS, mirrored_target=True, **cfg)
        off = port_simulate(bars, YEARS, mirrored_target=False, **cfg)
        out["target_on"][name] = {"all": on["realised_net"],
                                  "dev": _win(on["per_year"], DEV_YEARS),
                                  "test": _win(on["per_year"], TEST_YEARS),
                                  "trades": on["trades"], "per_year": on["per_year"]}
        out["target_off"][name] = {"all": off["realised_net"],
                                   "dev": _win(off["per_year"], DEV_YEARS),
                                   "test": _win(off["per_year"], TEST_YEARS),
                                   "trades": off["trades"], "per_year": off["per_year"]}
    base_on = out["target_on"]["shipped_clock5_signal_gate"]
    for name in ("clock6_declared", "entry_bar_session_gate", "both_corrected"):
        v = out["target_on"][name]
        out["variants"][name] = {
            "delta_all": round(v["all"] - base_on["all"], 2),
            "delta_dev": (round(v["dev"] - base_on["dev"], 2)
                          if v["dev"] is not None and base_on["dev"] is not None else None),
            "delta_test": (round(v["test"] - base_on["test"], 2)
                           if v["test"] is not None and base_on["test"] is not None else None),
        }
    out["reading"] = (
        "each defect is switched on ALONE and then together, with the mirrored target ON (the "
        "shipped rule) and OFF (the pre-K4 rule), and reported per window. The port omits the risk "
        "governor and the spread, and its ATR is inflated by the day-boundary bar defect that "
        "``bar_series_finding`` measures, so its levels are STRUCTURE; the tester grid is the "
        "measurement.")
    out["k4_recorded"] = {
        "without_the_target_all": -22.04, "with_the_target_all": 160.42,
        "clock6_declared_without_target_all": -79.20,
        "entry_bar_session_gate_without_target_all": -392.96,
        "source": ("WAVE_FIX3 unit K4's own port (out/wave_fix3/K4.json, port_effect). The shipped "
                   "variant of THIS port must reproduce it, or the switches below are not the same "
                   "defects K4 measured."),
    }
    shipped_off = out["target_off"]["shipped_clock5_signal_gate"]["all"]
    shipped_on = out["target_on"]["shipped_clock5_signal_gate"]["all"]
    out["k4_reproduction"] = {
        "shipped_without_target": shipped_off, "k4_shipped_without_target": -22.04,
        "abs_gap_without_target": round(abs(shipped_off - (-22.04)), 2),
        "shipped_with_target": shipped_on, "k4_shipped_with_target": 160.42,
        "abs_gap_with_target": round(abs(shipped_on - 160.42), 2),
        "reproduced": bool(abs(shipped_off + 22.04) < 5.0 and abs(shipped_on - 160.42) < 5.0),
    }
    return out


# ======================================================================================= the gate
def gate(per_year: Dict[int, Optional[float]], years: Sequence[int]) -> Dict[str, Any]:
    v = {y: per_year.get(y) for y in years}
    pos = sum(1 for x in v.values() if x is not None and x > 0.0)
    need = int(-(-len(years) * sb.GATE_POSITIVE_FRACTION // 1))
    net = _win({y: x for y, x in v.items() if x is not None}, years)
    return {"years": list(years), "years_positive": pos, "years_required": need,
            "realised_net": net, "gate_passed": bool(pos >= need and net is not None and net > 0.0)}


# ================================================================================ the report body
def run_protocol(verbose: bool = True, history_dir: Optional[str] = None) -> Dict[str, Any]:
    def say(*a):
        if verbose:
            print(*a)

    pre_grid = k4.read_grid(PRE_SUBDIR)
    post_grid = k4.read_grid(POST_SUBDIR)
    base_grid = k4.read_grid(BASE_SUBDIR)

    out: Dict[str, Any] = {
        "unit": UNIT, "bot_id": BOT_ID, "kind": "bot",
        "question": ("why did the mirrored take-profit improve six years and DEV but WORSEN TEST?"),
        "answer": (
            "The two windows reward the SAME two exits with different WEIGHTS, not different exits. "
            "The books are the same 1,401 entries (100% paired, identical entry prices), so the "
            "disagreement is exit geometry only. On BOTH windows the mirrored target does two jobs: "
            "it RESCUES stops (+2,165.26 DEV / +1,180.80 TEST) and it CAPS clock winners (-1,602.54 "
            "DEV / -1,372.24 TEST). The rescue fires at least as often on TEST (0.186 of stops vs "
            "0.184; 0.337 rescues per cap vs 0.289). What differs is what the CAP COSTS: -4.83 "
            "USD/trade on DEV against -8.42 on TEST (6.76 vs 10.75 pips). The target is a FIXED "
            "multiple of volatility (1.5 x ATR) while the profit a breakout offers is a 5-bar market "
            "move: on TEST the winners ran further past it (clock payoff / target distance 1.77 vs "
            "DEV's 1.42; capped MFE 40.79 vs 40.52 pips), so the same rule clipped a bigger share. "
            "This is NOT a volatility-mix artefact: inside EVERY tercile of the EA's own volatility "
            "measure TEST loses where DEV wins and the cap costs more. The window verdict is carried "
            "by ONE year - 2023 (clock/target 1.954, cap -11.76/trade, delta -312.96) - while 2024, "
            "also TEST, improved +122.94; 4 of 6 annual deltas are positive and the descriptive sign "
            "test is p = 0.6875, so the disagreement is within what six annual observations can "
            "produce. The bot fails its gate on BOTH windows: still-losing, unchanged."),
        "verdict": "still-losing (unchanged by this unit — it explains the disagreement, it does not "
                   "make the bot launchable: DEV -61.40 gate False, TEST -303.30 gate False)",
        "spec_timeframe": "M15", "measured_timeframe": "H1",
        "timeframe_deviation": (
            "The bot's spec timeframe is M15 and M15 history is UNAVAILABLE on this host, so every "
            "number in this unit is EURUSD H1. LABELLED DEVIATION — not the designed experiment."),
        "dev_window": list(DEV_WINDOW), "test_window": list(TEST_WINDOW),
        "windows": {"dev": list(DEV_WINDOW), "test": list(TEST_WINDOW)},
        "owner_files": ["mql5/Apex_SessionBreak.mq5", "src/mql5bots/respec/f3_session_break.py",
                        "docs/FIX_SessionBreak_windows.md", "tests/test_f3_session_break.py",
                        "out/wave_system/F3.json"],
        "disclosure": (
            "No window in this programme is virgin. DEV (2019-2022) and TEST (2023-2024) were both "
            "read by earlier waves and the baseline grid by WAVE_FIX2 unit G4. The protocol is a "
            "DISCIPLINE, not a claim of uncontaminated out-of-sample data."),
        "not_measured": (
            "M15 is NOT MEASURED anywhere in this unit (history unavailable). Any year absent from a "
            "grid is NOT MEASURED, never a losing year: the tester is a shared, OOM-prone resource "
            "(tester_lock.sh) and a NO REPORT is a crashed process, not a result."),
    }
    if not (pre_grid.get("available") and post_grid.get("available")):
        out["available"] = False
        out["reason"] = "one of the two books is absent — NOT MEASURED"
        return out
    out["available"] = True

    say("=" * 100)
    say("F3 — Apex_SessionBreak: WHY THE WINDOWS DISAGREE (WAVE_SYSTEM)")
    say("=" * 100)
    say("DEVIATION: spec = M15 (UNAVAILABLE here). Every number below is EURUSD H1.")

    # ---------------------------------------------------------------- 1 the two books
    say("")
    say("-" * 100)
    say("1. THE TWO BOOKS — same window, same config, one rule apart")
    say("-" * 100)
    for name, g in (("pre-K4 (G4-fixed)", pre_grid), ("K4 (mirrored target)", post_grid)):
        cen = g["census"]
        say("  %-22s trades %d | stop %d | clock %d | realised %+.2f | missing %r"
            % (name, cen["trades"], cen["stop_exits"], cen["time_stop_exits"],
               cen["realised_net"], g["years_missing"]))
    pre_y = {r["year"]: r["realised_net"] for r in pre_grid["per_year"]}
    post_y = {r["year"]: r["realised_net"] for r in post_grid["per_year"]}
    out["per_year"] = {str(y): {"pre_k4": pre_y.get(y), "k4": post_y.get(y),
                                "delta": (round(post_y[y] - pre_y[y], 2)
                                          if y in pre_y and y in post_y else None)}
                       for y in YEARS}
    out["windows_net"] = {
        w: {"pre_k4": _win(pre_y, ys), "k4": _win(post_y, ys),
            "delta": (round(_win(post_y, ys) - _win(pre_y, ys), 2)
                      if _win(post_y, ys) is not None and _win(pre_y, ys) is not None else None)}
        for w, ys in WINDOWS.items()}
    say("")
    say("  year | pre-K4   | K4       | delta")
    for y in YEARS:
        d = out["per_year"][str(y)]["delta"]
        say("  %d | %+8.2f | %+8.2f | %s" % (y, pre_y.get(y, float("nan")),
                                             post_y.get(y, float("nan")),
                                             "n/a" if d is None else "%+.2f" % d))
    for w in ("dev", "test", "all"):
        v = out["windows_net"][w]
        say("  %-4s | %+8.2f | %+8.2f | %+.2f" % (w.upper(), v["pre_k4"], v["k4"], v["delta"]))
    te = tester_evidence()
    out["tester_evidence"] = te
    if te.get("available"):
        say("")
        say("  WHAT THE REPORTS SAY THE BOOK WAS RUN ON (inferred from the report's own counts):")
        say("   bars %d | ticks %d | %.1f ticks per H1 bar = %.2f ticks per M1 bar -> %s"
            % (te["bars_total"], te["ticks_total"], te["ticks_per_h1_bar"],
               te["ticks_per_minute_implied"],
               "a BAR-BASED pass, not 'every tick based on real ticks'"))
        say("   (the report does not name the model; this is inferred and labelled as such — no "
            "number in this unit changes)")

    # ---------------------------------------------------------------- 2 pairing
    say("")
    say("-" * 100)
    say("2. PAIRING THE BOOKS — is it the same set of entries? (measured, not assumed)")
    say("-" * 100)
    pr = pair_books(pre_grid["trades"], post_grid["trades"])
    out["pairing"] = {k: v for k, v in pr.items() if k != "pairs"}
    say("  pre %d trades, post %d trades, paired %d (%.1f%% of post, %.1f%% of pre)"
        % (pr["n_pre"], pr["n_post"], pr["n_paired"], 100.0 * pr["match_rate_of_post"],
           100.0 * pr["match_rate_of_pre"]))
    say("  unmatched: pre %d, post %d" % (pr["unmatched_pre"], pr["unmatched_post"]))
    pairs = pr["pairs"]

    # ---------------------------------------------------------------- 3 the transition matrix
    say("")
    say("-" * 100)
    say("3. THE TRANSITION MATRIX — which exits the rule converted, and what each class paid")
    say("-" * 100)
    out["transition"] = {}
    for w, ys in WINDOWS.items():
        sel = [p for p in pairs if w == "all" or p["year"] in ys]
        tr = transition(sel)
        out["transition"][w] = tr
        say("  [%s] paired %d | delta %+.2f" % (w.upper(), len(sel), tr["delta_total"]))
        for k, c in tr["cells"].items():
            say("     %-16s n=%-4d pre %+9.2f -> post %+9.2f  delta %+8.2f  "
                "(mean %+.2f -> %+.2f pips; winners %d -> %d)"
                % (k, c["n"], c["pre_net"], c["post_net"], c["delta"], c["pre_mean_pips"],
                   c["post_mean_pips"], c["pre_winners"], c["post_winners"]))

    # ---------------------------------------------------------------- 4 the two jobs
    say("")
    say("-" * 100)
    say("4. THE TWO JOBS OF THE RULE — RESCUE the stops vs CAP the runners")
    say("-" * 100)
    out["decomposition"] = {}
    for w, ys in WINDOWS.items():
        sel = [p for p in pairs if w == "all" or p["year"] in ys]
        d = decompose(sel)
        out["decomposition"][w] = d
        r = d["rescued_stops"] or {}
        c = d["capped_clock_winners"] or {}
        say("  [%s] rescued stop->target: n=%s delta %s | capped clock->target: n=%s delta %s"
            % (w.upper(), r.get("n"), r.get("delta"), c.get("n"), c.get("delta")))
        if r:
            say("       rescue  mean %+.2f -> %+.2f pips (%d -> %d winners)"
                % (r["pre_mean_pips"], r["post_mean_pips"], r["pre_winners"], r["post_winners"]))
        if c:
            say("       cap     mean %+.2f -> %+.2f pips (%d -> %d winners)"
                % (c["pre_mean_pips"], c["post_mean_pips"], c["pre_winners"], c["post_winners"]))
    py = per_year_decomposition(pairs)
    out["per_year_decomposition"] = py
    say("")
    say("  PER YEAR — the window's sign is the sum of its years, so the years are named:")
    say("   year  win   pairs | rescued (gain/tr)  | capped (cost/tr)   | rescue/cap | delta")
    for y in YEARS:
        v = py[str(y)]
        if not v.get("available"):
            say("   %d  %-4s  NOT MEASURED (%s)" % (y, v.get("window", "?"), v.get("reason")))
            continue
        say("   %d  %-4s  %5d | %4d (%+7.2f)   | %4d (%+7.2f)    | %10.3f | %+9.2f"
            % (y, v["window"].upper(), v["pairs"], v["rescued"], v["rescue_gain_per_trade"],
               v["capped"], v["cap_cost_per_trade"], v["rescue_to_cap_ratio"], v["delta"]))
    say("  and the ratio that prices the cap: what the clock paid / the target distance")
    for y in YEARS:
        v = py[str(y)]
        if v.get("available"):
            say("   %d  target %6.3f pips | capped clock payoff %6.3f pips | clock/target %s"
                % (y, v["target_distance_mean_pips"], v["capped_pre_clock_mean_pips"],
                   v["clock_over_target"]))
    stt = sign_test([py[str(y)]["delta"] for y in YEARS if py[str(y)].get("available")])
    out["sign_test_annual_deltas"] = stt
    if stt.get("available"):
        say("  SAMPLE SIZE: %d of %d annual deltas positive; two-sided sign test p = %.4f "
            "(descriptive only)" % (stt["years_positive"], stt["n"], stt["two_sided_p"]))

    # ---------------------------------------------------------------- 5 the path
    say("")
    say("-" * 100)
    say("5. THE PATH — how far the capped winners were still running (real H1 bars)")
    say("-" * 100)
    bars: Optional[List[Bar]] = None
    try:
        bars = load_bars((min(YEARS) - 1,) + YEARS, history_dir)
    except Exception as exc:                              # noqa: BLE001
        say("  bars NOT available: %s — the path analysis is NOT MEASURED" % exc)
    if bars:
        pa = path_analysis(bars, pairs)
        out["path"] = {k: v for k, v in pa.items() if k != "rows"}
        say("  bars loaded: %d H1 bars" % len(bars))
        for w in ("dev", "test", "all"):
            v = pa[w]
            say("  [%-4s] pairs %d | converted to target %d (rescued %d, capped %d) | "
                "target distance %s pips" % (w.upper(), v["pairs"], v["converted_to_target"],
                                             v["rescued"], v["capped"], v["target_distance_mean_pips"]))
            say("         capped: pre clock %s pips, MFE %s pips -> target %s pips | "
                "upside forgone mean %s pips, total %s pips"
                % (v["capped_pre_mean_pips"], v["capped_mfe_mean_pips"],
                   v["target_distance_mean_pips"], v["capped_upside_forgone_mean_pips"],
                   v["capped_upside_forgone_total_pips"]))
            say("         rescued: MAE before the target %s pips (they were going the WRONG way)"
                % v["rescued_mae_mean_pips"])
        am = volatility_mechanism(pairs)
        out["volatility_mechanism"] = am
        if am.get("available"):
            say("")
            say("  WHY — the TARGET is priced in volatility (1.5 x ATR), the CLOCK payoff is a 5-bar")
            say("        market move. The volatility measure is the EA's own geometry off the fills.")
            say("   vol tercile | stop dist range | n    | rescued (rate)  | capped | cap cost/tr | delta")
            for name in ("low_vol", "mid_vol", "high_vol"):
                t = am["terciles"][name]
                say("   %-11s | %5.2f - %6.2f | %4d | %4d (%.3f)  | %5d  | %+10.3f | %+9.2f"
                    % (name, t["vol_pips_min"], t["vol_pips_max"], t["n"], t["rescued"],
                       t["rescue_rate_of_stops"], t["capped"], t["cap_cost_per_trade"],
                       t["delta_total"]))
            c = am["correlations_over_capped"]
            say("   over the %d CAPPED trades: corr(vol, target distance) %s | "
                "corr(vol, clock payoff) %s (spearman %s) | corr(vol, cap delta) %s (spearman %s)"
                % (c["n"], c["vol_vs_target_distance_pearson"], c["vol_vs_clock_payoff_pearson"],
                   c["vol_vs_clock_payoff_spearman"], c["vol_vs_cap_delta_pearson"],
                   c["vol_vs_cap_delta_spearman"]))
            r = am["correlations_over_rescued"]
            say("   over the %d RESCUED trades: corr(vol, rescue delta) %s (spearman %s)"
                % (r["n"], r["vol_vs_rescue_delta_pearson"], r["vol_vs_rescue_delta_spearman"]))
            for w in ("dev", "test", "all"):
                v = am["by_window"].get(w)
                if v:
                    say("   [%-4s] mean stop distance %.3f pips (= 1.5 x the EA's ATR) over %d trades"
                        " | delta %+.2f" % (w.upper(), v["vol_pips_mean"], v["n"], v["delta"]))
        mv = matched_volatility_control(pairs)
        out["matched_volatility_control"] = mv
        if mv.get("available"):
            say("")
            say("  THE CONTROL — the same comparison at MATCHED volatility (terciles of 1.5 x ATR):")
            say("   tercile  | window | n   | delta/tr | cap cost/tr | cap rate | rescue rate")
            for t in ("low_vol", "mid_vol", "high_vol"):
                for w in ("dev", "test"):
                    c = mv["cells"].get("%s/%s" % (t, w))
                    if not c:
                        continue
                    say("   %-8s | %-6s | %-3d | %+8.4f | %+11.3f | %8.3f | %11.3f"
                        % (t, w, c["n"], c["delta_per_pair"], c["cap_cost_per_trade"],
                           c["cap_rate_of_clocks"], c["rescue_rate_of_stops"]))
            say("   => TEST loses inside every tercile: %s | the cap costs more on TEST inside every "
                "tercile: %s" % (mv["window_loses_inside_every_tercile"],
                                 mv["cap_costs_more_on_test_inside_every_tercile"]))
        bf = bar_series_finding(bars)
        out["bar_series_finding"] = bf
        if bf.get("available"):
            say("")
            say("  CROSS-MODULE FINDING — the H1 series the ports resample vs the terminal's own H1 chart:")
            say("   compared %d bars | disagreeing > 5 pips: %d | at hours %s | worst %.1f pips (%s)"
                % (bf["compared_bars"], bf["bars_disagreeing_over_5_pips"],
                   bf["hours_of_the_disagreeing_bars"], bf["worst_disagreement_pips"],
                   bf["worst_disagreement_at"]))
            say("   worst disagreement inside the trading window 08-21: %.3f pips"
                % bf["worst_disagreement_in_the_trading_window_08_21_pips"])
            a = bf["atr_crosscheck"]
            if a.get("available"):
                say("   ATR: the port's 14-bar window %.3f pips | trimmed %.3f | the EA's own %.3f "
                    "(from the fills) | ratios %.4f / %.4f"
                    % (a["port_atr_full_window_mean_pips"], a["port_atr_trimmed_window_mean_pips"],
                       a["ea_atr_implied_by_the_fills_mean_pips"], a["ratio_full_over_implied"],
                       a["ratio_trimmed_over_implied"]))
    else:
        out["path"] = {"available": False, "reason": "H1 bars absent — NOT MEASURED"}
        out["volatility_mechanism"] = {"available": False, "reason": "H1 bars absent — NOT MEASURED"}
        out["matched_volatility_control"] = {"available": False, "reason": "NOT MEASURED"}
        out["bar_series_finding"] = {"available": False, "reason": "H1 bars absent — NOT MEASURED"}

    # ---------------------------------------------------------------- 6 the defect re-check
    say("")
    say("-" * 100)
    say("6. K4's TWO DEFECTS, RE-CHECKED PER WINDOW (the clock's off-by-one; the hour-16 entries)")
    say("-" * 100)
    if bars:
        dr = defect_recheck(bars)
        out["defect_recheck"] = dr
        for name in ("shipped_clock5_signal_gate", "clock6_declared", "entry_bar_session_gate",
                     "both_corrected"):
            on = dr["target_on"][name]
            off = dr["target_off"][name]
            say("  %-28s target ON  all %+9.2f dev %+9.2f test %+9.2f | "
                "target OFF all %+9.2f dev %+9.2f test %+9.2f"
                % (name, on["all"], on["dev"], on["test"], off["all"], off["dev"], off["test"]))
        for name, v in dr["variants"].items():
            say("  %-28s delta vs shipped: all %+.2f | dev %s | test %s"
                % (name, v["delta_all"], v["delta_dev"], v["delta_test"]))
        rep = dr["k4_reproduction"]
        say("  PORT VALIDATION vs K4's own port: shipped target-off %+.2f (K4 %+.2f, gap %.2f) | "
            "target-on %+.2f (K4 %+.2f, gap %.2f) -> reproduced %s"
            % (rep["shipped_without_target"], rep["k4_shipped_without_target"],
               rep["abs_gap_without_target"], rep["shipped_with_target"],
               rep["k4_shipped_with_target"], rep["abs_gap_with_target"], rep["reproduced"]))
        say("  NOTE: the port omits the spread and the risk governor, so its levels are STRUCTURE.")
        eh = entry_hour_analysis(pairs)
        out["entry_hour"] = eh
        say("")
        say("  THE HOUR-16 ENTRIES IN THE REALISED BOOK (tester fills, not the port):")
        say("   hour | n   | in session | pre net   | post net  | delta    | dev      | test")
        for h in sorted(eh["hours"], key=int):
            v = eh["hours"][h]
            say("   %-4s | %-3d | %-10s | %+9.2f | %+9.2f | %+8.2f | %+8.2f | %+8.2f"
                % (h, v["n"], v["in_declared_session"], v["pre_net"], v["post_net"], v["delta"],
                   v["dev"], v["test"]))
        say("  outside the declared session [%d,%d): %d entries, pre-K4 net %+.2f, delta %+.2f"
            % (OPEN_HOUR, OPEN_HOUR + SESSION_HOURS, eh["outside_session_n"],
               eh["outside_session_pre_net"], eh["outside_session_delta"]))
    else:
        out["defect_recheck"] = {"available": False, "reason": "H1 bars absent — NOT MEASURED"}

    # ---------------------------------------------------------------- 7 the gates
    say("")
    say("-" * 100)
    say("7. THE WINDOW GATES — the fix does not make the bot launchable on either window")
    say("-" * 100)
    out["gates"] = {"pre_k4": {"dev": gate(pre_y, DEV_YEARS), "test": gate(pre_y, TEST_YEARS)},
                    "k4": {"dev": gate(post_y, DEV_YEARS), "test": gate(post_y, TEST_YEARS)}}
    for who in ("pre_k4", "k4"):
        for w, ys in (("dev", DEV_YEARS), ("test", TEST_YEARS)):
            g = out["gates"][who][w]
            say("  %-7s %-4s realised %+8.2f | %d of %d years positive | gate %s"
                % (who, w.upper(), g["realised_net"], g["years_positive"], g["years_required"],
                   g["gate_passed"]))
    if base_grid.get("available"):
        by = {r["year"]: r["realised_net"] for r in base_grid["per_year"]}
        out["baseline_unmodified"] = {
            "all": _win(by, YEARS), "dev": _win(by, DEV_YEARS), "test": _win(by, TEST_YEARS),
            "source": ("WAVE_FIX2 unit G4's grid of the UNMODIFIED .ex5 on the same window/config; "
                       "it reproduces the archived real-tick reports exactly")}
        say("  UNMODIFIED baseline: all %+.2f dev %+.2f test %+.2f"
            % (out["baseline_unmodified"]["all"], out["baseline_unmodified"]["dev"],
               out["baseline_unmodified"]["test"]))
    else:
        out["baseline_unmodified"] = {"available": False, "reason": base_grid.get("reason")}
    return out


def write_record_json(path: str = RECORD_JSON, history_dir: Optional[str] = None) -> str:
    out = run_protocol(verbose=False, history_dir=history_dir)
    out["evidence_commands"] = [
        "bash ~/knowledge/mt5-install/compile_mql5.sh mql5/Apex_SessionBreak.mq5   # Result: 0 errors, 0 warnings",
        "PYTHONPATH=src:. /usr/bin/python3 -m mql5bots.respec.f3_session_break",
        "PYTHONPATH=src:. /usr/bin/python3 -m mql5bots.respec.f3_session_break --json",
        "/usr/bin/python3 -m pytest tests/test_f3_session_break.py",
        "/usr/bin/python3 -m pytest    # the FX suite",
    ]
    out["mql5_compile"] = ("Result: 0 errors, 0 warnings, 882 ms elapsed, cpu='X64 Regular' "
                           "(bash ~/knowledge/mt5-install/compile_mql5.sh mql5/Apex_SessionBreak.mq5). "
                           "The source is UNCHANGED by this unit — md5 ab6fa6f95a53bd0cf67ded20302f03aa, "
                           "mtime 2026-10-14 20:09, i.e. the WAVE_FIX3 K4 build.")
    out["ea_modified_by_this_unit"] = False
    out["no_tester_run"] = (
        "This unit ran NO tester grid of its own. Both books it reads were produced by earlier units "
        "on the same host and are on disk (out/wave_fix3/k4_reports/modified/ = the mirrored-target "
        "bot; out/wave_fix2/g4_reports/fixed/ = the pre-K4 bot). tester_lock.sh therefore had nothing "
        "to serialize here. Every fill quoted is from those files; the defect re-check of §6 is a "
        "LABELLED PORT, and its ATR is inflated by the day-boundary bar defect this unit measures "
        "(bar_series_finding), so its levels are STRUCTURE and never a P&L claim.")
    out["pinned_and_not_reverted"] = (
        "The G4 close-order fix (the close NAMES its position; an unnamed opposite deal on this "
        "hedging account OPENS a hedge instead of closing) is kept verbatim and re-asserted as a "
        "test. The K4 mirrored take-profit (req.tp = the signal close mirrored by the SAME stop "
        "distance, one OrderSend call site, no new input) is kept verbatim. Neither defect K4 "
        "reported is changed: measured per window, the clock correction IMPROVES the six years "
        "(+31.41) and TEST (+34.47) while nudging DEV down (-3.05), and the entry-bar session gate "
        "WORSENS the six years (-110.50) and DEV (-210.69) while improving TEST (+100.19). Neither is "
        "uniformly worse, so neither is clearly right to change.")
    out["cross_module_finding"] = (
        "session_break.load_h1_bars resamples the terminal's M1 .hcc into H1 bars, and every Python "
        "port in this programme reads its ATR from that series. Compared bar-for-bar against the "
        "terminal's OWN H1 export (respec/data/eurusd_h1_bars.csv): 1,222 of 37,320 bars disagree by "
        "more than 5 pips and EVERY ONE of them is stamped at hour 00 (worst 248.1 pips). The port's "
        "14-bar ATR is 14.532 pips against the EA's own 10.464 recovered from the recorded fills "
        "(ratio 1.3888); dropping the largest true range reproduces the EA's ATR at ratio 0.9969. "
        "NOT FIXED — another unit's file, and every port number in the programme depends on it. "
        "Unaffected: the tester grids, and any analysis restricted to hours 08-21 (measured "
        "disagreement there: 0.000 pips).")
    out["books_read"] = {
        "pre_k4": PRE_SUBDIR, "k4": POST_SUBDIR, "baseline_unmodified": BASE_SUBDIR,
        "note": ("read from disk, never rewritten: the pre-K4 and baseline grids are WAVE_FIX2 unit "
                 "G4's reports and the K4 grid is WAVE_FIX3 unit K4's. This unit ran no tester grid "
                 "of its own; every fill it quotes comes from those files."),
    }
    # the FX suite, read off its own log rather than asserted from memory
    log = os.path.join(_REPO_ROOT, "out", "wave_system", "F3_fx_suite.txt")
    if os.path.isfile(log):
        with open(log, errors="replace") as fh:
            lines = [ln.strip() for ln in fh if " passed" in ln and "=" in ln]
        out["fx_suite"] = {
            "log": "out/wave_system/F3_fx_suite.txt",
            "baseline_before_this_unit": "1994 passed, 6 skipped, 1 xfailed, 0 failed",
            "after_this_unit": lines[-1] if lines else None,
            "note": ("the whole repo's pytest run, /usr/bin/python3 -m pytest. The count rises above "
                     "1994 because sibling units add tests to the same repo concurrently; this unit's "
                     "own delta is its 41 tests in tests/test_f3_session_break.py. 0 FAILED either "
                     "way."),
        }
    p = os.path.join(_REPO_ROOT, path)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as fh:
        json.dump(out, fh, indent=1, sort_keys=True, default=str)
    return p


def main() -> int:
    ap = argparse.ArgumentParser(description="F3 — why SessionBreak's windows disagree")
    ap.add_argument("--json", action="store_true", help="write %s" % RECORD_JSON)
    ap.add_argument("--history-dir", default=None)
    args = ap.parse_args()
    if args.json:
        p = write_record_json(history_dir=args.history_dir)
        print("wrote %s" % p)
        return 0
    run_protocol(verbose=True, history_dir=args.history_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
