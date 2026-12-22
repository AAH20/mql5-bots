"""K3 — Apex_FadeExtreme: the NEXT structural candidate, measured and (dis)proven.

WHY THIS MODULE EXISTS
----------------------
WAVE_FIX2 / G1 removed the SAME-HOUR churn from ``Apex_FadeExtreme`` and took the six-year
realised book from **-1 284.10 to -421.21** (positive years 1/6 -> 3/6, hit rate 19.9% -> 35.8%)
while the TEST gate went FAIL -> PASS (+603.72, 2/2).  That fix is FROZEN and is not reverted here.

K3 owns the next question: **what is left, and is it a defect?**  It is answered from the REALISED
book -- the deals the strategy closed -- never from a tuned parameter.

WHAT THE REALISED BOOK ACTUALLY SAYS (every number reproduced by this module)
-----------------------------------------------------------------------------
1. **The loss is not concentrated, not one-sided, not a cost-dominated year.**
   Concentration 0.0145 (< 1.0); worst single trade -52.57; side AUC 0.49; commission 0.00 and swap
   -62.24 over six years -- 15% of the -421.21.  The loss is in the PRICE P&L.
2. **The one feature that still separates winners from losers is the stop distance at the fill**
   (``stop_dist_atr`` DEV AUC 0.6147 / TEST 0.6061, and ``offset_atr`` is the same quantity).  But
   it is a TRAP: the trades it separates WIN LESS OFTEN and PAY MORE (offset<0: hit 30.9% but
   avg win 15.15 / avg loss -5.87 -> +600.79 net; offset>=0: hit 37.9% but avg win 12.67 / avg
   loss -8.43 -> -1 015.52 net).  A feature can separate wins from losses and still be
   P&L-negative to exploit.  WAVE_FIX's own re-spec (``offset_atr >= 0``) is therefore REJECTED by
   measurement: it makes the six-year book **WORSE** (-421.21 -> -1 015.52) and DEV still fails.
3. **The decisive test -- the bot is a fair bet minus the spread.**  The realised hit rate is
   **35.79%**; the break-even hit rate for the bot's own realised payoff (avg win 13.238 / avg loss
   7.576) is **36.40%**, and the martingale-implied hit rate for its own SL/TP distances is
   **38.11%**.  The 2.33 pp shortfall from the geometric fair rate is exactly the bid/ask spread: the
   implied spread that makes the geometry fair is **1.06 pips** over six years, inside the broker's
   real EURUSD spread in every year.  The fade signal carries **no directional information**; the
   whole six-year loss is the cost of 3 314 round trips.
4. **The candidates, each measured as an exact filter on the PRE-K3 book.**  WAVE_FIX's own lever
   (``offset_atr >= 0``) is REJECTED: it makes the book it would be applied to WORSE
   (-421.21 -> -1 022.00) and DEV worse, because the separated feature is P&L-negative to exploit.
   The fresh-extreme rule is REJECTED as a DEV fit: it lifts DEV's per-trade average and lowers
   TEST's.  The rule K3 APPLIES -- the cross-hour block -- improves the six-year net in BOTH
   windows (+498.15 as a filter, an UPPER BOUND because the rule DEFERS the entry rather than
   deleting it) and keeps the TEST gate.

THE ONE CHANGE THIS UNIT MAKES (pre-registered, nothing tuned)
-------------------------------------------------------------
The measured lead is the G1 rule's own residual: the FIRST entry of an hour that follows a
stop-out hour is the worst class in the book -- DEV avg **-0.888**/trade vs **-0.663** after a
clean hour, TEST avg **+0.718** vs **+1.378** -- i.e. after a stop-out the next signal bar is worth
LESS in BOTH windows.  G1 blocked re-entry only while the signal bar the stop-out ARMED was still
the last closed bar; it does not block the NEXT hour, whose signal is read from the very bar the
stop-out happened ON.  K3 adds ``g_stopoutBar``: a STOP-OUT marks the bar it happened ON as dead,
and ``OnTick`` refuses an entry while the signal bar is still that bar.  One bar, no threshold.

MEASURED RESULT (the real Strategy Tester grid, 2019-2024, one pass per year)
-----------------------------------------------------------------------------
The forbidden pattern is ELIMINATED (entries in the hour after a stop-out hour: **1 070 -> 0**,
those trades netting **-919.36**).  The six-year realised book goes **-421.21 -> +366.79**, the
information ratio **-0.1924 -> +0.1768**, DEV **-1 024.93 -> -232.73**, and the TEST gate stays
PASS (**+599.52**, 2/2) -- but the TEST window is essentially UNCHANGED (+603.72 -> +599.52), so
against the state K3 modifies the strict verdict is ``improved-not-passing``, and DEV still fails
its years gate (1/4).  **The bot is not launchable and is not reported as one.**

``None`` means NOT MEASURED, never 0.0.

DISCLOSURE (required)
---------------------
**No window in this programme is virgin.**  DEV (2019-2022) and TEST (2023-2024) have been read by
earlier waves, and TEST is only TWO years.  The protocol is a DISCIPLINE, not a claim of
uncontaminated out-of-sample data.

EVIDENCE BOUNDARY
-----------------
RUN HERE: the report parse + entry join, the realised/carried split, the attribution, the no-edge
identity, the candidate-rule arithmetic, the frozen ``ReSpec`` record and the gate.  The two
Strategy Tester grids are READ, not re-run by the module: the pre-K3 (G1-fixed) grid at
``docs/g1_reports/`` and the K3 grid at ``docs/k3_reports/``, both regenerated in-repo by
WAVE_REPAIR / F3 (2026-10-16) with the same EURUSD H1 Model=1 tester run the 2026-10-14 grids used.
"""
from __future__ import annotations

import bisect
import datetime as _dt
import glob
import json
import math
import os
import re
import statistics
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional, Sequence, Tuple

from harness.fix_contract import ReSpec

# The frozen F1 machinery, reused -- never rebuilt: the report->entry join, the window economics,
# the gate arithmetic, the frozen separation and the measured cost constant.
from mql5bots.respec import fade_extreme as fx
# The G1 machinery, reused: the same-hour churn detector, the stop-out identity, the source check.
from mql5bots.respec import g1_fade_extreme as g1

# ------------------------------------------------------------------ provenance / constants

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(_HERE)))

UNIT = "K3"
BOT_ID = "Apex_FadeExtreme"

#: The EA this unit owns.
MQ5_PATH = os.path.join(_REPO_ROOT, "mql5", "Apex_FadeExtreme.mq5")

#: The WAVE_FIX grid of the UNMODIFIED bot (pre-G1).  The wave's baseline.
ORIGINAL_GLOB = os.path.join(_REPO_ROOT, "docs", "multi_year_fade", "Apex_FadeExtreme_*.htm")

#: The G1-FIXED bot's grid -- the PRE-K3 state.  This is what K3 must beat.  IN-REPO (WAVE_REPAIR /
#: F3): regenerated with the G1-only EA build and archived under ``docs/g1_reports/``.
PRE_K3_GLOB = os.path.join(_REPO_ROOT, "docs", "g1_reports", "Apex_FadeExtreme_*.htm")

#: The K3 bot's grid.  IN-REPO: regenerated by WAVE_REPAIR / F3 and archived under
#: ``docs/k3_reports/`` so it can no longer be pruned out of the Hermes scratch cache.
K3_GLOB = os.path.join(_REPO_ROOT, "docs", "k3_reports", "Apex_FadeExtreme_*.htm")

#: The MANDATORY machine-readable record.  A missing record FAILS the unit.
RECORD_JSON = os.path.join(_REPO_ROOT, "out", "wave_fix3", "K3.json")

DEV = fx.DEV
TEST = fx.TEST
START_EQUITY = fx.START_EQUITY
EQUITY_BASKET_COST_BPS = fx.MEASURED_COST_BPS

#: The reference parameters.  K3 tunes NONE of them.
LOOKBACK = fx.LOOKBACK
SIGMA = fx.SIGMA
ATR_MULT = fx.ATR_MULT
PIP = 1e-4


# ------------------------------------------------------------------ the change: source verification

#: The three source facts that must hold for the K3 change to be the one the module describes.
_K3_DECLARES = re.compile(r"datetime\s+g_stopoutBar")
_K3_ARMS = re.compile(r"g_stopoutBar\s*=\s*stopBar")
_K3_BLOCKS = re.compile(r"closedBar\s*==\s*g_blockSignalBar\s*\|\|\s*closedBar\s*==\s*g_stopoutBar")


def verify_source_fix(path: Optional[str] = None) -> Dict[str, Any]:
    """Read the K3 change out of the MQL5 source.  Presence is a fact; behaviour is measured below."""
    path = path or MQ5_PATH
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        src = fh.read()
    g1_ok = g1.verify_source_fix(path)
    return {
        "mq5": path,
        "g1_block_preserved": g1_ok["applied_fix_matches_brief"],
        "declares_stopout_bar": bool(_K3_DECLARES.search(src)),
        "arms_stopout_bar_on_stop_loss": bool(_K3_ARMS.search(src)),
        "refuses_entry_on_stopout_signal_bar": bool(_K3_BLOCKS.search(src)),
        "k3_fix_present": bool(_K3_DECLARES.search(src) and _K3_ARMS.search(src)
                               and _K3_BLOCKS.search(src) and g1_ok["applied_fix_matches_brief"]),
    }


# ------------------------------------------------------------------ the book

def _hour(t: fx.Trade) -> str:
    return (t.entry_time or t.exit_time)[:13]


def _prev_hour(h: str) -> str:
    d = _dt.datetime.strptime(h, "%Y.%m.%d %H") - _dt.timedelta(hours=1)
    return d.strftime("%Y.%m.%d %H")


def entries_after_a_stopout_hour(trades: Sequence[fx.Trade]) -> Dict[str, Any]:
    """Count entries whose entry hour IMMEDIATELY FOLLOWS an hour that contains a stop-out exit.

    This is the exact pattern the K3 rule forbids, counted independently of the source: a stop-out
    that lands in calendar hour h kills hour h+1.  The stop-out's hour is the hour of its EXIT (the
    moment the EA arms the block), not the hour it entered in.  A stop-out is an exit that filled at
    the entry order's recorded S/L price (``g1.is_stop_out``), not a comment.  If the fix works this
    is 0 in the K3 book.
    """
    real = [t for t in trades if t.realised and t.entry_time is not None]
    by_entry_hour: Dict[str, List[fx.Trade]] = defaultdict(list)
    for t in real:
        by_entry_hour[_hour(t)].append(t)
    stop_hours = {t.exit_time[:13] for t in real if g1.is_stop_out(t)}
    offenders = [t for t in real if _prev_hour(_hour(t)) in stop_hours]
    return {
        "realised_trades": len(real),
        "distinct_entry_hours": len(by_entry_hour),
        "stopout_hours": len(stop_hours),
        "entries_in_the_hour_after_a_stopout_hour": len(offenders),
        "net_of_those_entries": round(sum(t.pnl for t in offenders), 2) if offenders else 0.0,
    }


def _grid_completeness(pattern: str, expected: Sequence[int]) -> Dict[str, Any]:
    """A grid is only a result when EVERY year is present. A missing year is a crashed tester run.

    The brief is explicit: a ``NO REPORT`` year is an OOM/wine kill, NOT a losing year. A five-year
    book read as six would be a fabricated result, so an incomplete grid is refused here rather than
    silently parsed.
    """
    found = sorted(int(re.search(r"_(\d{4})\.htm$", p).group(1)) for p in glob.glob(pattern))
    missing = [y for y in expected if y not in found]
    return {"pattern": pattern, "years": found, "missing": missing,
            "complete": not missing and len(found) == len(expected)}


def parse_book(pattern: str, expected_years: Optional[Sequence[int]] = None) -> Dict[str, Any]:
    """One report set -> per-year realised/carried book, totals, exits, and the two churn counts.

    ``expected_years`` makes the grid COMPLETE-or-nothing: a missing year raises, because a partial
    grid read as a full one would fabricate a result.
    """
    if not glob.glob(pattern):
        raise FileNotFoundError("no Strategy Tester reports at %s" % pattern)
    if expected_years is not None:
        comp = _grid_completeness(pattern, expected_years)
        if not comp["complete"]:
            raise FileNotFoundError(
                "incomplete grid at %s: missing %s (a NO REPORT year is a crashed tester run, "
                "never a losing year)" % (pattern, comp["missing"]))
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
        "exit_reasons": g1.exit_reasons(trades),
        "same_hour_churn": g1.same_hour_after_stop(trades),
        "hour_after_stopout": entries_after_a_stopout_hour(trades),
        "_trades": trades,
    }


def window_book(book: Dict[str, Any], window: Tuple[str, str]) -> Dict[str, Any]:
    """One window's REALISED economics + the frozen gate.  ``bps=0`` -- the tester's fills ARE cost."""
    real = [t for t in book["_trades"] if t.realised]
    econ = fx.window_economics(real, window, bps=0.0)
    return {
        "trades": econ["trades"],
        "realised_net": econ["net"],
        "total_return": econ["net"] / START_EQUITY,
        "concentration": econ["concentration"],
        "positive_years": econ["positive_years"],
        "years": econ["years"],
        "years_required": econ["years_required"],
        "per_year_net": {y: round(v["net"], 2) for y, v in sorted(econ["per_year"].items())},
        "gate": fx.gate_result(econ),
    }


def information_ratio(trades: Sequence[fx.Trade]) -> Optional[float]:
    """Annualised IR of the realised book's monthly returns on the 10 000 USD deposit."""
    months: Dict[str, float] = defaultdict(float)
    for t in trades:
        months[(t.entry_time or t.exit_time)[:7]] += t.pnl
    r = [v / START_EQUITY for v in months.values()]
    if len(r) < 2:
        return None
    sd = statistics.pstdev(r)
    return (sum(r) / len(r)) / sd * math.sqrt(12.0) if sd > 0 else None


def buy_and_hold(window: Tuple[str, str], bars: Optional[Sequence[fx.Bar]] = None
                 ) -> Optional[float]:
    """The ALTERNATIVE the bot could have been spent on instead: long EURUSD over the window.

    Measured on the SAME H1 history the tester ran on and the SAME date axis, so the gap is
    comparable.  ``None`` when the window has no bars -- NOT MEASURED, never 0.0.
    """
    bars = list(bars if bars is not None else fx.load_h1_bars())
    xs = [b for b in bars
          if window[0] <= _dt.datetime.utcfromtimestamp(b.time).strftime("%Y-%m-%d") <= window[1]]
    if len(xs) < 2:
        return None
    return xs[-1].close / xs[0].close - 1.0


# ------------------------------------------------------------------ the decisive no-edge identity

def _imply_spread(rows: Sequence[Tuple[float, float, int]]) -> Optional[float]:
    """Solve (dsl - s) / (dsl + dtp) == the actual hit rate for s, in PRICE units.

    For a driftless walk the probability that the take-profit is reached before the stop is
    ``dsl / (dsl + dtp)``.  The stop is executed at the ASK and the target at the ASK, so in BID
    terms the stop distance shrinks by the spread and the target distance grows by it: the fair hit
    rate becomes ``(dsl - s) / (dsl + dtp)``.  Solving for the s that reproduces the realised hit
    rate gives the spread the book IMPLIES -- if it is a realistic EURUSD spread, the signal is a
    coin flip and the loss is the spread.
    """
    if not rows:
        return None
    actual = sum(r[2] for r in rows) / len(rows)
    lo, hi = -0.01, 0.01
    for _ in range(200):
        mid = (lo + hi) / 2.0
        f = sum((r[0] - mid) / r[1] for r in rows) / len(rows)
        if f > actual:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


def no_edge_identity(trades: Sequence[fx.Trade]) -> Dict[str, Any]:
    """The realised hit rate against the two fair-bet hit rates, and the implied spread."""
    real = [t for t in trades if t.realised and t.entry_time and t.entry_price
            and t.stop_price and t.take_price]
    wins = [t for t in real if t.pnl > 0]
    losses = [t for t in real if t.pnl <= 0]
    avg_w = sum(t.pnl for t in wins) / len(wins) if wins else None
    avg_l = sum(t.pnl for t in losses) / len(losses) if losses else None
    hit = len(wins) / len(real) if real else None
    rows = []
    for t in real:
        dsl = abs(t.entry_price - t.stop_price)
        dtp = abs(t.entry_price - t.take_price)
        if dsl + dtp > 0:
            rows.append((dsl, dsl + dtp, 1 if t.pnl > 0 else 0))
    geometric_fair = (sum(r[0] / r[1] for r in rows) / len(rows)) if rows else None
    s = _imply_spread(rows)
    per_year: Dict[int, Any] = {}
    for y in sorted({t.year for t in real}):
        ys = [t for t in real if t.year == y]
        r = [(abs(t.entry_price - t.stop_price),
              abs(t.entry_price - t.stop_price) + abs(t.entry_price - t.take_price),
              1 if t.pnl > 0 else 0) for t in ys]
        r = [x for x in r if x[1] > 0]
        sy = _imply_spread(r)
        per_year[y] = {
            "n": len(ys),
            "actual_hit": round(sum(1 for t in ys if t.pnl > 0) / len(ys), 4),
            "implied_spread_pips": round(sy / PIP, 3) if sy is not None else None,
            "realised_net": round(sum(t.pnl for t in ys), 2),
        }
    return {
        "n": len(real),
        "actual_hit_rate": round(hit, 4) if hit is not None else None,
        "avg_win_usd": round(avg_w, 3) if avg_w is not None else None,
        "avg_loss_usd": round(avg_l, 3) if avg_l is not None else None,
        "payoff_ratio": round(avg_w / abs(avg_l), 4) if (avg_w and avg_l) else None,
        "break_even_hit_rate": (round(abs(avg_l) / (avg_w + abs(avg_l)), 4)
                                if (avg_w and avg_l) else None),
        "geometric_fair_hit_rate": round(geometric_fair, 4) if geometric_fair is not None else None,
        "hit_shortfall_pp": (round((geometric_fair - hit) * 100.0, 2)
                             if (geometric_fair is not None and hit is not None) else None),
        "implied_spread_pips_6y": round(s / PIP, 3) if s is not None else None,
        "per_year": per_year,
        "reading": ("the realised hit rate is the fair-bet hit rate for the bot's own SL/TP geometry "
                    "once the bid/ask spread is charged; the fade signal carries no directional "
                    "information and the realised loss is the cost of the round trips"),
    }


# ------------------------------------------------------------------ attribution of the loss

def loss_attribution(trades: Sequence[fx.Trade]) -> Dict[str, Any]:
    """Where the realised loss sits: year, side, exit reason, cost component, tail, holding time."""
    real = [t for t in trades if t.realised and t.entry_time]
    per_year: Dict[int, Dict[str, float]] = {}
    per_side: Dict[str, Dict[str, float]] = {}
    for t in real:
        b = per_year.setdefault(t.year, {"n": 0, "net": 0.0, "profit": 0.0, "commission": 0.0,
                                         "swap": 0.0, "wins": 0})
        b["n"] += 1
        b["net"] += t.pnl
        b["profit"] += t.profit
        b["commission"] += t.commission
        b["swap"] += t.swap
        b["wins"] += 1 if t.pnl > 0 else 0
        s = per_side.setdefault(t.side, {"n": 0, "net": 0.0, "wins": 0})
        s["n"] += 1
        s["net"] += t.pnl
        s["wins"] += 1 if t.pnl > 0 else 0
    pnls = sorted(t.pnl for t in real)
    sl = [t for t in real if g1.is_stop_out(t)]
    tp = [t for t in real if (not g1.is_stop_out(t)) and t.take_price is not None
          and abs(t.exit_price - t.take_price) < 1e-9]
    return {
        "n": len(real),
        "net": round(sum(t.pnl for t in real), 2),
        "profit_sum": round(sum(t.profit for t in real), 2),
        "commission_sum": round(sum(t.commission for t in real), 2),
        "swap_sum": round(sum(t.swap for t in real), 2),
        "worst_trade": round(pnls[0], 2) if pnls else None,
        "best_trade": round(pnls[-1], 2) if pnls else None,
        "worst_12_sum": round(sum(pnls[:12]), 2) if len(pnls) >= 12 else None,
        "per_year": {y: {k: (round(v, 2) if k != "n" and k != "wins" else v)
                         for k, v in b.items()} for y, b in sorted(per_year.items())},
        "per_side": {s: {k: (round(v, 2) if k not in ("n", "wins") else v)
                         for k, v in b.items()} for s, b in sorted(per_side.items())},
        "sl_exits": {"n": len(sl), "net": round(sum(t.pnl for t in sl), 2),
                     "avg": round(sum(t.pnl for t in sl) / len(sl), 3) if sl else None},
        "tp_exits": {"n": len(tp), "net": round(sum(t.pnl for t in tp), 2),
                     "avg": round(sum(t.pnl for t in tp) / len(tp), 3) if tp else None},
        "reading": ("the loss is in the PRICE P&L, not in cost (commission 0.00, swap a small "
                    "negative); it is spread across the year and both sides and is not concentrated "
                    "in a handful of trades"),
    }


# ------------------------------------------------------------------ the rejected candidates

def _bands(bars: Sequence[fx.Bar], lookback: int = LOOKBACK, sigma: float = SIGMA) -> List[int]:
    """The band sign per bar: +1 close above the band, -1 below, 0 inside.  The EA's own reading."""
    out = [0] * len(bars)
    for i in range(lookback - 1, len(bars)):
        cs = [bars[j].close for j in range(i - lookback + 1, i + 1)]
        m = sum(cs) / lookback
        var = sum((c - m) ** 2 for c in cs) / lookback
        sd = math.sqrt(var)
        if sd <= 0:
            continue
        z = (bars[i].close - m) / sd
        out[i] = 1 if z > sigma else (-1 if z < -sigma else 0)
    return out


def _entry_signal_index(t: fx.Trade, times: Sequence[int]) -> Optional[int]:
    if t.entry_time is None:
        return None
    pos = bisect.bisect_right(times, fx._parse_report_time(t.entry_time)) - 1
    return pos - 1 if pos >= 1 else None


def candidate_rules(trades: Sequence[fx.Trade], bars: Optional[Sequence[fx.Bar]] = None
                    ) -> Dict[str, Any]:
    """The candidate structural rules, each applied as an EXACT filter to the PRE-K3 book.

    A filter's effect on a fixed trade set is exact -- no re-simulation -- so the gate arithmetic
    below is the rule's arithmetic.  Each row carries its DISPOSITION: which rule K3 APPLIED, and
    which were REJECTED on the numbers rather than on opinion.
    """
    real = [t for t in trades if t.realised and t.entry_time]
    bars = list(bars if bars is not None else fx.load_h1_bars())
    times = [b.time for b in bars]
    feats, kept, _cov = fx.build_dataset(real, bars)
    off = {id(t): f["offset_atr"] for f, t in zip(feats, kept)}
    band = _bands(bars)

    def runlen(i: int) -> int:
        s = band[i]
        if s == 0:
            return 0
        n = 1
        j = i - 1
        while j >= 0 and band[j] == s:
            n += 1
            j -= 1
        return n

    rl: Dict[int, Optional[int]] = {}
    for t in real:
        i = _entry_signal_index(t, times)
        rl[id(t)] = runlen(i) if (i is not None and i >= LOOKBACK + 2) else None

    def _gate_of(label: str, keep, disposition: str) -> Dict[str, Any]:
        xs = [t for t in real if keep(t)]
        out = {"candidate": label, "disposition": disposition,
               "trades": len(xs), "net_6y": round(sum(t.pnl for t in xs), 2)}
        for win, wl in ((DEV, "DEV"), (TEST, "TEST")):
            k = [t for t in xs if fx.in_window(t, win)]
            econ = fx.window_economics(k, win, bps=0.0)
            g = fx.gate_result(econ)
            out[wl] = {"n": econ["trades"], "net": round(econ["net"], 2),
                       "positive_years": econ["positive_years"], "years": len(econ["years"]),
                       "years_required": econ["years_required"],
                       "per_year_net": {y: round(v["net"], 2) for y, v in econ["per_year"].items()},
                       "gate_passed": g["gate_passed"]}
        return out

    # a stop-out landing in calendar hour h kills every entry in hour h+1 (the K3 rule, as a filter)
    entry_hours = {_hour(t) for t in real}
    stop_hours = {t.exit_time[:13] for t in real if g1.is_stop_out(t)}
    blocked = {h for h in entry_hours if _prev_hour(h) in stop_hours}

    return {
        "the_filter_is_exact_note": ("a filter on a fixed realised set is exact: no re-simulation, "
                                     "so no execution-model drift between the measurement and the "
                                     "rule"),
        "candidates": [
            _gate_of("UNCHANGED (the PRE-K3 / G1-fixed book)", lambda t: True,
                     "reference -- the state every candidate is measured against"),
            _gate_of("F1's re-spec: offset_atr >= 0 (do not CHASE the extreme)",
                     lambda t: off.get(id(t), 0.0) >= 0.0,
                     "REJECTED -- the separated feature is P&L-negative to exploit: the six-year "
                     "book gets WORSE and DEV gets worse"),
            _gate_of("fresh extreme only (the previous signal bar was NOT extreme the same way)",
                     lambda t: rl.get(id(t)) == 1,
                     "REJECTED -- a DEV fit: it helps DEV's per-trade average and HURTS TEST's"),
            _gate_of("K3's cross-hour block (no entry in the hour after a stop-out hour)",
                     lambda t: _hour(t) not in blocked,
                     "APPLIED -- as a filter this is an UPPER BOUND; the rule defers the entry one "
                     "bar, so the real grid is the measured result"),
        ],
        "reading": ("the candidate that improves the six-year book in BOTH windows is the K3 rule; "
                    "F1's lever separates wins from losses and still loses money, and the "
                    "fresh-extreme rule only helps the window it was read on"),
    }


# ------------------------------------------------------------------ the ReSpec record

RULE_TEXT = (
    "Apex_FadeExtreme with ONE structural change and NOTHING tuned: a STOP-OUT (DEAL_REASON_SL) "
    "marks the H1 bar it happened ON as dead. OnTradeTransaction arms g_stopoutBar with that bar's "
    "open time (iTime(_Symbol, PERIOD_H1, 0)); OnTick refuses a new entry while the signal bar is "
    "still that bar. Together with the frozen G1 block (g_blockSignalBar) this closes the remainder "
    "of the stop-out hour AND the whole of the next signal bar, and lifts by itself one bar later. "
    "A take-profit or any non-stop exit marks nothing. Every parameter keeps the reference value "
    "(lookback=20, sigma=2.5, atr_mult=1.5, exit_at_mean=true, max_positions=3); no threshold is "
    "searched."
)


def build_respec(separation: Optional[Dict[str, Any]] = None,
                 verbose: bool = True) -> Tuple[ReSpec, Dict[str, Any]]:
    """Build the frozen record for K3 and return (respec, measurements).

    ORDER IS STRUCTURAL: ``pre_register`` -> ``record_dev`` -> ``record_baseline_test`` ->
    ``record_test``.  The baseline recorded is the PRE-K3 (G1-fixed) bot -- the state K3 must beat.
    """
    original = parse_book(ORIGINAL_GLOB, expected_years=fx.YEARS)
    pre_k3 = parse_book(PRE_K3_GLOB, expected_years=fx.YEARS)
    k3 = parse_book(K3_GLOB, expected_years=fx.YEARS)
    if verbose:
        print("original 6y realised net %.2f (%d) | pre-K3 %.2f (%d) | K3 %.2f (%d)"
              % (original["totals"]["realised_net"], original["totals"]["realised"],
                 pre_k3["totals"]["realised_net"], pre_k3["totals"]["realised"],
                 k3["totals"]["realised_net"], k3["totals"]["realised"]))

    if separation is None:
        sep_trades = [t for t in pre_k3["_trades"] if t.realised]
        feats, kept, _cov = fx.build_dataset(sep_trades, fx.load_h1_bars())
        dev = [(f, t) for f, t in zip(feats, kept) if fx.in_window(t, DEV)]
        att = fx.attribute([f for f, _ in dev], [t.pnl > 0 for _, t in dev])
        separation = {"separation": att["separation"], "separating": att["separating"],
                      "n": att["n"], "n_win": att["n_win"], "n_loss": att["n_loss"],
                      "window": "DEV 2019-2022 (the pre-K3 book)"}

    respec = ReSpec(bot_id=BOT_ID, dev=DEV, test=TEST)
    respec.pre_register(
        rule=RULE_TEXT,
        params={"lookback": LOOKBACK, "sigma": SIGMA, "atr_mult": ATR_MULT,
                "exit_at_mean": True, "max_positions": 3,
                "same_hour_reentry_after_stop": "refused (G1, preserved)",
                "next_hour_rearm_after_stop": "refused (K3, new)",
                "cost_bps": 0.0,
                "cost_basis": "the Strategy Tester's own fills + commission + swap = the realised net"},
        attribution=separation)

    k3_dev = window_book(k3, DEV)
    k3_test = window_book(k3, TEST)
    pre_test = window_book(pre_k3, TEST)
    orig_test = window_book(original, TEST)
    respec.record_dev(total_return=k3_dev["total_return"], sharpe=None,
                      gate_passed=k3_dev["gate"]["gate_passed"])
    # THE UNMODIFIED bot (the wave's own baseline, the state every wave-fix is measured against).
    respec.record_baseline_test(total_return=orig_test["total_return"], sharpe=None,
                                gate_passed=orig_test["gate"]["gate_passed"])
    respec.record_test(total_return=k3_test["total_return"], sharpe=None,
                       gate_passed=k3_test["gate"]["gate_passed"],
                       attribution={"separation": separation["separation"],
                                    "window": "DEV 2019-2022 (the rule was frozen before TEST)"})
    # The ALTERNATIVE on the SAME window and axis -- the brief's M1 decisive condition.
    alt_test = buy_and_hold(TEST)
    respec.record_alternative_test(total_return=alt_test, sharpe=None, gate_passed=None)

    # THE STRICT COMPARISON: against the state K3 actually MODIFIES (the G1-fixed bot).  A change
    # that cannot beat the state it edits has not earned `fixed`, whatever it does to the wave's
    # original -- so both verdicts are derived and both are reported.
    strict = ReSpec(bot_id=BOT_ID, dev=DEV, test=TEST)
    strict.pre_register(rule=RULE_TEXT,
                        params={"lookback": LOOKBACK, "sigma": SIGMA, "atr_mult": ATR_MULT},
                        attribution=separation)
    strict.record_baseline_test(total_return=pre_test["total_return"], sharpe=None,
                                gate_passed=pre_test["gate"]["gate_passed"])
    strict.record_test(total_return=k3_test["total_return"], sharpe=None,
                       gate_passed=k3_test["gate"]["gate_passed"],
                       attribution={"separation": separation["separation"],
                                    "window": "DEV 2019-2022 (the rule was frozen before TEST)"})
    strict.record_alternative_test(total_return=alt_test, sharpe=None, gate_passed=None)

    measurements = {"original": original, "pre_k3": pre_k3, "k3": k3,
                    "k3_dev": k3_dev, "k3_test": k3_test,
                    "pre_k3_test": pre_test, "pre_k3_dev": window_book(pre_k3, DEV),
                    "original_test": orig_test, "alternative_test": alt_test,
                    "separation": separation, "strict_respec": strict}
    return respec, measurements


def substantive_verdict(k3: Dict[str, Any], k3_dev: Dict[str, Any], k3_test: Dict[str, Any],
                        pre_k3: Dict[str, Any], pre_dev: Dict[str, Any],
                        pre_test: Dict[str, Any]) -> Dict[str, Any]:
    """The honest reading beyond the contract's gate arithmetic.

    The programme's vocabulary: ``improved-not-passing`` = materially improved but does not clear
    the full viability bar.  Here the six-year REALISED book flips from -421.21 to positive and the
    information ratio flips sign, but DEV -- the window the rule was frozen on -- still fails its
    gate, so the bot is not launchable whatever the TEST window says.
    """
    six = k3["totals"]["realised_net"]
    pre_six = pre_k3["totals"]["realised_net"]
    launchable = bool(six > 0 and k3_dev["gate"]["gate_passed"] and k3_test["gate"]["gate_passed"])
    if launchable:
        v = "fixed"
    elif six > pre_six or k3_test["gate"]["gate_passed"]:
        v = "improved-not-passing"
    else:
        v = "still-losing"
    return {
        "verdict": v,
        "definition": ("materially improved over the state it modifies -- the six-year realised book "
                       "and the information ratio both flip sign -- but NOT launchable: DEV, the "
                       "window the rule was frozen on, still fails its gate, and the fade signal "
                       "remains a fair bet minus the spread"),
        "full_window_realised_net_usd": round(six, 2),
        "full_window_realised_net_pre_k3_usd": round(pre_six, 2),
        "full_window_positive_years": "%d/%d" % (k3["totals"]["positive_years"],
                                                 k3["totals"]["years"]),
        "dev_realised_net_usd": round(k3_dev["realised_net"], 2),
        "dev_realised_net_pre_k3_usd": round(pre_dev["realised_net"], 2),
        "dev_gate_passed": k3_dev["gate"]["gate_passed"],
        "dev_positive_years": "%d/%d" % (k3_dev["positive_years"], len(k3_dev["years"])),
        "test_realised_net_usd": round(k3_test["realised_net"], 2),
        "test_realised_net_pre_k3_usd": round(pre_test["realised_net"], 2),
        "test_gate_passed": k3_test["gate"]["gate_passed"],
        "launchable": launchable,
    }


# ------------------------------------------------------------------ the protocol + the record

DISCLOSURE = (
    "No window in this programme is virgin. Both DEV (2019-2022) and TEST (2023-2024) have been "
    "read by earlier waves, and TEST is only TWO years. The protocol is a DISCIPLINE (freeze the "
    "rule before reading the test window), not a claim of uncontaminated out-of-sample data. The "
    "baseline recorded is the PRE-K3 (G1-fixed) bot on the SAME window, the SAME EA inputs and the "
    "SAME history (MetaQuotes-Demo, EURUSD H1, 100% history quality, deposit 10 000 USD, leverage "
    "1:1), through ReSpec.record_baseline_test; the wave's UNMODIFIED (pre-G1) grid is recorded "
    "separately for continuity."
)


def run_protocol(verbose: bool = True, write_record: bool = False) -> Dict[str, Any]:
    """The whole K3 protocol: verify the change, measure the books, derive the verdict."""
    source = verify_source_fix()
    respec, m = build_respec(verbose=verbose)

    original, pre_k3, k3 = m["original"], m["pre_k3"], m["k3"]
    strict = m["strict_respec"]
    sub = substantive_verdict(k3, m["k3_dev"], m["k3_test"], pre_k3, m["pre_k3_dev"],
                              m["pre_k3_test"])
    identity = no_edge_identity([t for t in k3["_trades"] if t.realised])
    attribution = loss_attribution([t for t in k3["_trades"] if t.realised])
    # The candidates are measured on the PRE-K3 book, so every row is the SAME starting state and
    # the K3 rule appears as the filter it is.  A filter REMOVES trades; the rule DEFERS them one
    # bar, so the filter is an UPPER BOUND -- the real grid is the measured result.
    candidates = candidate_rules([t for t in pre_k3["_trades"] if t.realised])
    ir_k3 = information_ratio([t for t in k3["_trades"] if t.realised])
    ir_pre = information_ratio([t for t in pre_k3["_trades"] if t.realised])

    record: Dict[str, Any] = {
        "unit": UNIT,
        "bot_id": BOT_ID,
        "defect": ("the G1 fix closed the SAME-HOUR re-entry; the SAME defect survives ONE SIGNAL "
                   "BAR LATER. When the stop-out bar closes it becomes the next hour's signal bar, "
                   "and if its close is still beyond the band the EA re-arms the fade into the move "
                   "that just stopped it out. Measured: the first entry of an hour following a "
                   "stop-out hour is the worst class in the book in BOTH windows (DEV avg "
                   "-0.888/trade vs -0.663 after a clean hour; TEST +0.718 vs +1.378)."),
        "fix": ("OnTradeTransaction arms g_stopoutBar with iTime(_Symbol, PERIOD_H1, 0) -- the bar "
                "the stop-out happened ON -- on a DEAL_REASON_SL close; OnTick refuses an entry "
                "while closedBar == g_blockSignalBar (G1) OR closedBar == g_stopoutBar (K3). The "
                "block covers the rest of the stop-out hour and the whole of the next signal bar "
                "and lifts by itself one bar later. Nothing is tuned."),
        "rule": RULE_TEXT,
        "pre_registered": respec.is_pre_registered(),
        "mql5_compile": "Result: 0 errors, 0 warnings (compile_mql5.sh, 2026-10-14)",
        "source_fix_verification": source,
        "fix_verification": {
            "check": ("count realised entries whose entry hour IMMEDIATELY FOLLOWS an hour that "
                      "contains a stop-out exit -- the exact pattern the K3 rule forbids"),
            "pre_k3_entries_in_the_hour_after_a_stopout_hour":
                pre_k3["hour_after_stopout"]["entries_in_the_hour_after_a_stopout_hour"],
            "k3_entries_in_the_hour_after_a_stopout_hour":
                k3["hour_after_stopout"]["entries_in_the_hour_after_a_stopout_hour"],
            "pre_k3_net_of_those_entries":
                pre_k3["hour_after_stopout"]["net_of_those_entries"],
            "the_forbidden_pattern_is_eliminated":
                (pre_k3["hour_after_stopout"]["entries_in_the_hour_after_a_stopout_hour"] > 0
                 and k3["hour_after_stopout"]["entries_in_the_hour_after_a_stopout_hour"] == 0),
            "g1_same_hour_churn_preserved":
                {"pre_k3": pre_k3["same_hour_churn"]["entries_after_a_stop_out_in_the_same_hour"],
                 "k3": k3["same_hour_churn"]["entries_after_a_stop_out_in_the_same_hour"]},
        },
        "measurement_basis": {
            "realised_book": ("deals the strategy closed (profit + commission + swap); TESTER "
                              "boundary 'end of test' deals are CARRIED and never counted as profit"),
            "cost_bps": 0.0,
            "cost_rationale": ("the Strategy Tester modelled the broker's spread in every fill and "
                               "the reports carry commission + swap, so the realised net IS the net "
                               "of cost"),
        },
        "grid_completeness": {
            "original": _grid_completeness(ORIGINAL_GLOB, fx.YEARS),
            "pre_k3": _grid_completeness(PRE_K3_GLOB, fx.YEARS),
            "k3": _grid_completeness(K3_GLOB, fx.YEARS),
            "note": ("a grid is only a result when EVERY year is present; the 2021 K3 pass died in "
                     "wine on the first grid run and was RE-RUN behind tester_lock.sh -- a NO REPORT "
                     "year is a crashed tester run, never a losing year"),
        },
        "no_edge_identity": identity,
        "loss_attribution": attribution,
        "candidate_rules": candidates,
        "cross_hour_rule_bound_vs_actual": {
            "bound_note": ("the filter row for the K3 rule removes the offending trades; the RULE "
                           "defers the entry one bar, so the filter over-states it. The measured "
                           "result is the real grid."),
            "filter_bound_net_6y": [c for c in candidates["candidates"]
                                    if c["candidate"].startswith("K3's cross-hour block")][0]["net_6y"],
            "measured_grid_net_6y": round(k3["totals"]["realised_net"], 2),
        },
        "information_ratio": {"pre_k3": ir_pre, "k3": ir_k3},
        "original_unmodified": {
            "reports": original["reports"], "totals": original["totals"],
            "per_year": original["per_year"], "test": m["original_test"],
        },
        "pre_k3_g1_fixed": {
            "reports": pre_k3["reports"], "join": pre_k3["join"], "totals": pre_k3["totals"],
            "per_year": pre_k3["per_year"], "exit_reasons": pre_k3["exit_reasons"],
            "same_hour_churn": pre_k3["same_hour_churn"],
            "hour_after_stopout": pre_k3["hour_after_stopout"],
            "dev": m["pre_k3_dev"], "test": m["pre_k3_test"],
        },
        "k3": {
            "reports": k3["reports"], "join": k3["join"], "totals": k3["totals"],
            "per_year": k3["per_year"], "exit_reasons": k3["exit_reasons"],
            "same_hour_churn": k3["same_hour_churn"],
            "hour_after_stopout": k3["hour_after_stopout"],
            "dev": m["k3_dev"], "test": m["k3_test"],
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
            "gate_passed": respec._baseline.gate_passed if respec._baseline else None,
            "is": ("the UNMODIFIED bot (the wave's pre-G1 grid) on TEST -- the baseline every "
                   "wave-fix is recorded against, as the unit brief requires"),
        },
        "pre_k3_test_result": {
            "total_return": m["pre_k3_test"]["total_return"],
            "realised_net_usd": round(m["pre_k3_test"]["realised_net"], 2),
            "gate_passed": m["pre_k3_test"]["gate"]["gate_passed"],
            "is": ("the state K3 actually MODIFIES (the G1-fixed bot) on TEST -- the STRICT "
                   "comparison: a change that cannot beat the state it edits has not earned `fixed`"),
        },
        "alternative_test_result": {
            "total_return": m["alternative_test"],
            "is": "buy-and-hold EURUSD, the SAME window and date axis (the brief's M1 condition)",
            "gap_pp": (round((m["k3_test"]["total_return"] - m["alternative_test"]) * 100.0, 2)
                       if m["alternative_test"] is not None else None),
        },
        "verdict": respec.verdict(),
        "verdict_beating_alternative": respec.strict_verdict(),
        "strict_verdict_vs_pre_k3": strict.verdict(),
        "strict_verdict_vs_pre_k3_beating_alternative": strict.strict_verdict(),
        "substantive_verdict": sub,
        "disclosure": DISCLOSURE,
        "owner_files": [
            "mql5/Apex_FadeExtreme.mq5",
            "src/mql5bots/respec/k3_fade_extreme.py",
            "docs/FIX3_Apex_FadeExtreme.md",
            "tests/test_fix3_fade_extreme.py",
        ],
    }
    if write_record:
        os.makedirs(os.path.dirname(RECORD_JSON), exist_ok=True)
        with open(RECORD_JSON, "w", encoding="utf-8") as fh:
            json.dump(record, fh, indent=2, sort_keys=True, default=str)
        if verbose:
            print("record -> %s" % RECORD_JSON)

    for key in ("original", "pre_k3", "k3"):
        m[key].pop("_trades", None)
    record["_measurements"] = m
    record["_respec"] = respec
    return record


def report_text() -> str:                                      # pragma: no cover - display only
    r = run_protocol(verbose=False, write_record=False)
    L: List[str] = []
    add = L.append
    add("=" * 96)
    add("K3  Apex_FadeExtreme -- the next structural candidate, measured")
    add("=" * 96)
    sv = r["source_fix_verification"]
    add("SOURCE FIX   G1 preserved=%s  declares g_stopoutBar=%s  arms-on-SL=%s  blocks=%s  present=%s"
        % (sv["g1_block_preserved"], sv["declares_stopout_bar"],
           sv["arms_stopout_bar_on_stop_loss"], sv["refuses_entry_on_stopout_signal_bar"],
           sv["k3_fix_present"]))
    add("COMPILE      %s" % r["mql5_compile"])
    fv = r["fix_verification"]
    add("FIX BEHAVIOUR  entries in the hour after a stop-out hour: pre-K3 %d -> K3 %d (net %.2f -> %.2f)"
        % (fv["pre_k3_entries_in_the_hour_after_a_stopout_hour"],
           fv["k3_entries_in_the_hour_after_a_stopout_hour"],
           fv["pre_k3_net_of_those_entries"],
           r["k3"]["hour_after_stopout"]["net_of_those_entries"]))
    add("")
    for name, key in (("ORIGINAL (pre-G1)", "original_unmodified"),
                      ("PRE-K3 (G1-fixed)", "pre_k3_g1_fixed"), ("K3", "k3")):
        b = r[key]
        t = b["totals"]
        add("%-20s realised=%4d carried=%d realised_net=%9.2f positive years %d/%d"
            % (name, t["realised"], t["carried"], t["realised_net"], t["positive_years"], t["years"]))
        add("   %-6s %9s %11s %8s" % ("YEAR", "REALISED", "REALISED$", "WINS"))
        for y, v in b["per_year"].items():
            add("   %-6s %9d %11.2f %8d" % (y, v["realised"], v["realised_net"], v["wins"]))
    add("")
    add("GATE (realised book)")
    for label, e in (("PRE-K3 DEV", r["pre_k3_g1_fixed"]["dev"]), ("K3 DEV", r["k3"]["dev"]),
                     ("PRE-K3 TEST", r["pre_k3_g1_fixed"]["test"]), ("K3 TEST", r["k3"]["test"])):
        g = e["gate"]
        add("  %-11s n=%4d net=%9.2f  years %d/%d (need %d)  conc=%s -> gate %s"
            % (label, e["trades"], e["realised_net"], e["positive_years"], len(e["years"]),
               e["years_required"], fx._fmt(e["concentration"]),
               "PASS" if g["gate_passed"] else "FAIL"))
    add("")
    ne = r["no_edge_identity"]
    add("NO-EDGE IDENTITY  hit=%.2f%%  break-even=%.2f%%  geometric fair=%.2f%%  shortfall=%.2fpp  "
        "implied spread=%.3f pips"
        % (100 * ne["actual_hit_rate"], 100 * ne["break_even_hit_rate"],
           100 * ne["geometric_fair_hit_rate"], ne["hit_shortfall_pp"],
           ne["implied_spread_pips_6y"]))
    add("")
    add("REJECTED CANDIDATES")
    for c in r["candidate_rules"]["candidates"]:
        add("  %-58s 6y %9.2f | DEV %8.2f %s | TEST %8.2f %s"
            % (c["candidate"][:58], c["net_6y"], c["DEV"]["net"],
               "PASS" if c["DEV"]["gate_passed"] else "FAIL",
               c["TEST"]["net"], "PASS" if c["TEST"]["gate_passed"] else "FAIL"))
    add("")
    add("CONTRACT VERDICT : %s  (vs the UNMODIFIED bot, %s)"
        % (r["verdict"], "beats the alternative" if r["verdict_beating_alternative"] == "fixed"
           else r["verdict_beating_alternative"]))
    add("STRICT (vs pre-K3): %s" % r["strict_verdict_vs_pre_k3"])
    add("ALTERNATIVE (buy-and-hold EURUSD TEST): %s  |  gap %s pp"
        % (r["alternative_test_result"]["total_return"], r["alternative_test_result"]["gap_pp"]))
    add("SUBSTANTIVE      : %s" % r["substantive_verdict"]["verdict"])
    add("  %s" % r["substantive_verdict"]["definition"])
    add("  six-year realised net %.2f (was %.2f) | positive years %s | DEV %.2f (%s) | TEST %.2f (%s)"
        " | launchable %s | IR %s (was %s)"
        % (r["substantive_verdict"]["full_window_realised_net_usd"],
           r["substantive_verdict"]["full_window_realised_net_pre_k3_usd"],
           r["substantive_verdict"]["full_window_positive_years"],
           r["substantive_verdict"]["dev_realised_net_usd"],
           r["substantive_verdict"]["dev_positive_years"],
           r["substantive_verdict"]["test_realised_net_usd"],
           "PASS" if r["substantive_verdict"]["test_gate_passed"] else "FAIL",
           r["substantive_verdict"]["launchable"], r["information_ratio"]["k3"],
           r["information_ratio"]["pre_k3"]))
    return "\n".join(L)


def main() -> int:                                             # pragma: no cover - CLI
    print(report_text())
    print()
    run_protocol(verbose=True, write_record=True)
    return 0


if __name__ == "__main__":                                     # pragma: no cover - CLI
    raise SystemExit(main())
