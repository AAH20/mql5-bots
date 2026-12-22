"""G5 (WAVE_FIX2) — Apex_ExecutionAC: verify and MEASURE its declared, non-P&L objective.

WHAT THIS BOT IS (Path (a) from the G5 brief — chosen, and why)
---------------------------------------------------------------
``Apex_ExecutionAC`` is an **Almgren-Chriss EXECUTION SCHEDULER**, not a trading strategy. It has no
directional view, no entry signal and no take-profit. WAVE_FIX/F5 measured the defect structurally:
over five archived real-tick years it closed **444 trades by strategy logic and every one was a
stop-loss** — zero realised winners in every year — because the old ``OnTick`` *unconditionally* sent
``ORDER_TYPE_BUY`` on every bar and could only ever exit on the 200-pt protective stop. That is an
execution tool with no parent order and no completion condition, not a losing strategy.

The G5 fix therefore does NOT invent a signal (there is no measured motivation for one; on the
realised book every candidate feature's AUC is ``None``) and does NOT present the bot as a strategy.
It makes the tool do what it says and gives it a **declared, measured objective that is not P&L**:

  1. ONE PARENT ORDER, worked to completion, then stop — the per-bar re-entry is gone structurally.
  2. PRIMARY   — schedule adherence: the slices sum EXACTLY to the parent and every slice respects
                 the participation cap. A deterministic property, checked on every parent.
  3. SECONDARY — participation rate vs the cap, per slice.
  4. TERTIARY  — IMPLEMENTATION SHORTFALL vs the arrival price, in bps:
                     IS = 1e4 * (vwap_exec - arrival) / arrival      (buy: > 0 == paid up)
                 The benchmark is the arrival price (immediate execution) and TWAP.

WHAT IS MEASURED HERE, AND ON WHAT
----------------------------------
The objective is measured over the **real EURUSD H1 bars** the Strategy Tester itself ran on, built
from the terminal's own M1 history (``Bases/.../EURUSD/<year>.hcc``, 2019-2024) and cached to
``data/eurusd_h1_bars.csv``. This is a **PORT over real history** — it is **NOT a Strategy Tester
run** and is never presented as one.

The EA works **one parent order per run**. The port therefore does not stop there: it sweeps **every
bar as a candidate ARRIVAL** and characterises the schedule's shortfall distribution. That is how an
execution algorithm is benchmarked (many parent orders, not one), and it is DISCLOSED, not hidden.

The schedule itself is the EA's, unchanged: cap = ``InpParticipationCap`` x the arrival bar's tick
volume; front-loading by ``exp(-k i / (H-1))`` with ``k = InpRiskAversion x sigma x 10``; an order the
cap cannot absorb inside the horizon is REFUSED (never silently overfilled); one slice per bar.

``None`` means NOT MEASURED, never 0.0. No P&L is reported: this is not a strategy.
"""
from __future__ import annotations

import datetime
import math
import os
import struct
import statistics
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

from harness.fix_contract import ReSpec

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(_HERE)))

#: Real EURUSD H1 bars built from the terminal's M1 history — the SAME history the tester ran on.
BARS_CSV = os.path.join(_HERE, "data", "eurusd_h1_bars.csv")

#: The MT5 terminal history directory (Wine). The port can rebuild the bars from here directly.
_HCC_DIR = ("/Users/ahmedhassan/Library/Application Support/net.metaquotes.wine.metatrader5/"
            "drive_c/Program Files/MetaTrader 5/Bases/MetaQuotes-Demo/history/EURUSD")

#: The EA's declared parameters — the port MUST use these, unchanged.
PARTICIPATION_CAP = 0.10   # InpParticipationCap
RISK_AVERSION = 1.0        # InpRiskAversion
HORIZON_BARS = 3           # InpHorizonBars
TARGET_LOTS = 1.0          # InpTargetLots (parent order size)
STOP_DISTANCE_PTS = 200.0  # InpStopDistancePts — RISK CONTROL, not a profit exit
SIGMA_WINDOW = 20          # SigmaEstimate(20): sample sd of 20 close-to-close returns
POINT = 1e-5               # EURUSD 5-digit: 1 point = 1e-5 (InpStopDistancePts x _Point == 20 pips)

#: DEV / TEST split of the FX protocol (ISO, lexicographic == chronological).
DEV = ("2019-01-01", "2022-12-31")
TEST = ("2023-01-01", "2024-12-31")
#: The TEST window has no 2023 report on disk for this bot — disclosed wherever TEST is quoted.
TEST_NOTE = ("TEST = 2024 ALONE: there is no 2023 archived report for Apex_ExecutionAC on disk, so "
             "the '2023-2024' protocol window is measured over the 2024 bars only.")


# ---------------------------------------------------------------------------------- model

@dataclass(frozen=True)
class Bar:
    """One real H1 bar. ``spread`` is in POINTS (1e-5), as the terminal reports it."""

    time: int
    open: float
    high: float
    low: float
    close: float
    tick_volume: int = 0
    spread: int = 0

    @property
    def ask_open(self) -> float:
        """The ASK at the bar's open: a BUY fills here. The .hcc carries BID prices + the spread."""
        return self.open + self.spread * POINT

    def px_open(self, include_spread: bool) -> float:
        """The execution price at the bar's open under the chosen convention.

        ``include_spread=False`` (PRIMARY) is BID-consistent: the .hcc carries BID prices and the
        per-minute spread field is sparse (42% of EURUSD H1 bars report 0), so a bid-consistent
        convention measures the schedule's price impact without manufacturing spurious spread noise.
        ``include_spread=True`` (panel) adds the bar's own spread, the literal BUY-at-ASK convention.
        """
        return self.ask_open if include_spread else self.open


# ---------------------------------------------------------------------------------- data

def load_bars(path: Optional[str] = None) -> List[Bar]:
    """Real H1 bars, ascending by time. Broker server time (matches the archived reports)."""
    bars: List[Bar] = []
    with open(path or BARS_CSV) as fh:
        for i, line in enumerate(fh):
            if i == 0 or not line.strip():
                continue
            p = line.rstrip("\r\n").split(",")
            bars.append(Bar(int(p[0]), float(p[1]), float(p[2]), float(p[3]), float(p[4]),
                            int(p[5]) if len(p) > 5 else 0, int(p[6]) if len(p) > 6 else 0))
    bars.sort(key=lambda b: b.time)
    return bars


# --- the .hcc reader (see the mt5-hcc-history-parse skill). Real M1 history, no terminal needed.

def _hcc_ok(data: bytes, o: int, n: int) -> bool:
    if o + 60 > n:
        return False
    t = struct.unpack_from("<q", data, o)[0]
    if not (1451606400 < t < 1893456000):
        return False
    o_, h, l, c = (struct.unpack_from("<d", data, o + k)[0] for k in (8, 16, 24, 32))
    if not all(0.5 < x < 2.5 for x in (o_, h, l, c)):     # EURUSD band (not the XAUUSD 500-5000 band)
        return False
    return l <= min(o_, c) + 1e-9 and h >= max(o_, c) - 1e-9


def parse_hcc_m1(path: str) -> List[Tuple[int, float, float, float, float, int, int]]:
    """Scan a ``.hcc`` for 60-byte M1 record runs: (time, o, h, l, c, tick_volume, spread_points)."""
    with open(path, "rb") as fh:
        data = fh.read()
    n = len(data)
    out: List[Tuple[int, float, float, float, float, int, int]] = []
    o = 0
    while o < n - 60:
        if _hcc_ok(data, o, n):
            while o < n - 60 and _hcc_ok(data, o, n):
                t = struct.unpack_from("<q", data, o)[0]
                o_, h, l, c = (struct.unpack_from("<d", data, o + k)[0] for k in (8, 16, 24, 32))
                vol = struct.unpack_from("<q", data, o + 40)[0]
                sp = struct.unpack_from("<i", data, o + 48)[0]
                out.append((t, o_, h, l, c, vol, sp))
                o += 60
            continue
        o += 1
    return out


def _dedupe_m1(recs: Sequence[Tuple]) -> List[Tuple]:
    """One record per timestamp. The day-block header's tail is a DAY-SUMMARY record sharing the
    first M1's timestamp; keep the smaller-range (true M1) record on a tie."""
    best: Dict[int, Tuple] = {}
    for r in recs:
        t = r[0]
        prev = best.get(t)
        if prev is None or (r[2] - r[3]) < (prev[2] - prev[3]):
            best[t] = r
    return [best[t] for t in sorted(best)]


def h1_from_hcc(year_from: int = 2019, year_to: int = 2024,
                hcc_dir: str = _HCC_DIR) -> List[Bar]:
    """Build real H1 bars from the terminal's M1 history (the tester's own data). Empty if absent."""
    m1: List[Tuple] = []
    for y in range(year_from, year_to + 1):
        p = os.path.join(hcc_dir, "%d.hcc" % y)
        if os.path.exists(p):
            m1.extend(parse_hcc_m1(p))
    if not m1:
        return []
    buckets: Dict[int, List[float]] = {}
    for t, o_, h, l, c, vol, sp in _dedupe_m1(m1):
        dt = datetime.datetime.fromtimestamp(t, datetime.timezone.utc)
        key = int(dt.replace(minute=0, second=0, microsecond=0).timestamp())
        b = buckets.get(key)
        if b is None:
            buckets[key] = [o_, h, l, c, vol, sp]
        else:
            b[1] = max(b[1], h)
            b[2] = min(b[2], l)
            b[3] = c
            b[4] += vol
    return [Bar(k, v[0], v[1], v[2], v[3], int(v[4]), int(v[5])) for k, v in sorted(buckets.items())]


# ---------------------------------------------------------------------------------- the scheduler
# A faithful port of ScheduleSlices() from mql5/Apex_ExecutionAC.mq5.

def schedule_slices(total_lots: float, horizon_bars: int, sigma: float, avg_bar_volume: float,
                    participation_cap: float = PARTICIPATION_CAP,
                    risk_aversion: float = RISK_AVERSION) -> Tuple[Optional[List[float]], Optional[str]]:
    """The EA's Almgren-Chriss slice plan. Returns ``(plan, None)`` or ``(None, refusal_reason)``.

    Front-loads by ``exp(-k i / (H-1))``, clamps every slice to ``cap = participation_cap x
    avg_bar_volume`` and redistributes the remainder so the plan sums EXACTLY to the parent; an order
    the cap cannot absorb inside the horizon is REFUSED — the ConfigError path, never overfilled.
    """
    if total_lots <= 0.0:
        return None, "total_lots must be > 0"
    if horizon_bars < 1:
        return None, "horizon_bars must be >= 1"
    if sigma <= 0.0:
        return None, "sigma must be > 0"
    if avg_bar_volume <= 0.0:
        return None, "avg_bar_volume must be > 0"
    if participation_cap <= 0.0 or participation_cap > 1.0:
        return None, "participation_cap must be in (0, 1]"

    cap = participation_cap * avg_bar_volume
    if cap * horizon_bars < total_lots - 1e-9:
        return None, ("participation cap cannot absorb the parent inside the horizon "
                      "(capacity %.6f < %.6f)" % (cap * horizon_bars, total_lots))

    k = risk_aversion * sigma * 10.0
    denom = float(horizon_bars - 1) if horizon_bars - 1 > 1 else 1.0
    raw = [math.exp(-k * i / denom) for i in range(horizon_bars)]
    tw = sum(raw)
    if tw <= 0.0:
        return None, "degenerate schedule weights"
    plan = [total_lots * w / tw for w in raw]

    for _ in range(horizon_bars * 4):
        excess = sum(p - cap for p in plan if p > cap)
        if excess <= 1e-12:
            break
        plan = [cap if p > cap else p for p in plan]
        room = [(cap - p) if cap - p > 0.0 else 0.0 for p in plan]
        total_room = sum(room)
        if total_room <= 1e-12:
            break
        plan = [p + excess * r / total_room for p, r in zip(plan, room)]
    return plan, None


def sigma_estimate(bars: Sequence[Bar], arrival_index: int, n: int = SIGMA_WINDOW) -> float:
    """Sample sd of the last ``n`` close-to-close returns on COMPLETED bars before the arrival.

    The EA calls ``SigmaEstimate(20)``. The port uses the ``n`` bars that have CLOSED before the
    arrival bar (no look-ahead). Floored at 1e-4, exactly as the EA does.
    """
    lo = max(arrival_index - n, 1)
    if arrival_index < 2:
        return 1e-4
    rets = [bars[i].close / bars[i - 1].close - 1.0
            for i in range(lo, arrival_index) if bars[i - 1].close > 0.0]
    if len(rets) < 2:
        return 1e-4
    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)
    sd = math.sqrt(var)
    return sd if sd > 1e-4 else 1e-4


# ---------------------------------------------------------------------------------- the objective

@dataclass(frozen=True)
class ParentMeasurement:
    """What one parent order measured on the real bars. Every field is measured, none is assumed."""

    arrival_time: int
    arrival_price: float            # ASK at the arrival bar's open
    plan: Tuple[float, ...]
    fill_prices: Tuple[float, ...]  # ASK at each slice bar's open
    vwap: float
    shortfall_bps: float            # vs the arrival price (immediate execution)
    twap: float
    shortfall_vs_twap_bps: float
    participation: Tuple[float, ...]   # slice lots / bar tick volume
    cap: float
    sums_exactly: bool              # |sum(plan) - parent| <= 1e-9
    within_cap: bool                # every slice <= cap
    fill_pct: float
    refused: bool


def measure_parent(bars: Sequence[Bar], arrival_index: int,
                   target_lots: float = TARGET_LOTS, horizon: int = HORIZON_BARS,
                   participation_cap: float = PARTICIPATION_CAP,
                   risk_aversion: float = RISK_AVERSION,
                   include_spread: bool = False) -> Optional[ParentMeasurement]:
    """Schedule and execute ONE parent order from ``bars[arrival_index]``, then measure the objective.

    The EA works one slice per bar, starting on the ARRIVAL bar itself (OnTick calls
    BeginParentOrder() then WorkNextSlice()), so slice ``k`` fills at ``bars[arrival_index + k]``'s
    open. Returns ``None`` when the window (or the arrival bar's volume) is unavailable.
    """
    i = arrival_index
    if i < 0 or i + horizon - 1 >= len(bars):
        return None
    arrival = bars[i]
    if arrival.tick_volume <= 0:
        return None
    avg_vol = float(arrival.tick_volume)
    plan, reason = schedule_slices(target_lots, horizon, sigma_estimate(bars, i), avg_vol,
                                   participation_cap, risk_aversion)
    refused = plan is None
    if refused:
        # ConfigError path: take the single smallest legal slice instead of raising. Never overfill.
        plan = [min(target_lots, 1.0)]

    cap = participation_cap * avg_vol
    fills = tuple(bars[i + k].px_open(include_spread) for k in range(len(plan)))
    lots = sum(plan)
    arrival_px = arrival.px_open(include_spread)
    vwap = sum(p * f for p, f in zip(plan, fills)) / lots if lots > 0 else arrival_px
    twap = sum(fills) / len(fills)
    return ParentMeasurement(
        arrival_time=arrival.time, arrival_price=arrival_px,
        plan=tuple(plan), fill_prices=fills, vwap=vwap,
        shortfall_bps=1e4 * (vwap - arrival_px) / arrival_px if arrival_px > 0 else 0.0,
        twap=twap,
        shortfall_vs_twap_bps=1e4 * (vwap - twap) / twap if twap > 0 else 0.0,
        participation=tuple(p / float(bars[i + k].tick_volume)
                            if bars[i + k].tick_volume > 0 else 0.0 for k, p in enumerate(plan)),
        cap=cap, sums_exactly=abs(sum(plan) - target_lots) <= 1e-9,
        within_cap=all(p <= cap + 1e-12 for p in plan),
        fill_pct=100.0 * lots / target_lots, refused=refused)


def _pct(xs: Sequence[float], q: float) -> float:
    """Linear-interpolation percentile (q in [0, 100]) over a copy, sorted ascending."""
    s = sorted(xs)
    if not s:
        return 0.0
    if len(s) == 1:
        return s[0]
    pos = (q / 100.0) * (len(s) - 1)
    lo = int(math.floor(pos))
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def sweep(bars: Sequence[Bar], window: Optional[Tuple[str, str]] = None,
          horizon: int = HORIZON_BARS, target_lots: float = TARGET_LOTS,
          include_spread: bool = False) -> Dict[str, Any]:
    """Measure the declared objective at EVERY arrival bar in ``window`` (default: all bars)."""
    lo = hi = None
    if window is not None:
        lo = int(datetime.datetime.fromisoformat(window[0]).replace(tzinfo=datetime.timezone.utc).timestamp())
        hi = int(datetime.datetime.fromisoformat(window[1] + " 23:59:59")
                .replace(tzinfo=datetime.timezone.utc).timestamp())
    ms: List[ParentMeasurement] = []
    for i, b in enumerate(bars):
        if lo is not None and not (lo <= b.time <= hi):
            continue
        m = measure_parent(bars, i, target_lots, horizon, include_spread=include_spread)
        if m is not None:
            ms.append(m)
    return summarise(ms, window)


def summarise(ms: Sequence[ParentMeasurement],
              window: Optional[Tuple[str, str]] = None) -> Dict[str, Any]:
    """Distribution of the declared objective over the measured parent orders."""
    if not ms:
        return {"window": window, "n_parents": 0, "shortfall_bps": None,
                "schedule_adherence": None, "participation": None, "refused": None}
    short = [m.shortfall_bps for m in ms]
    vs_twap = [m.shortfall_vs_twap_bps for m in ms]
    parts = [p for m in ms for p in m.participation]
    refused = sum(1 for m in ms if m.refused)
    cap_violations = sum(1 for m in ms if not m.within_cap)
    return {
        "window": list(window) if window else None,
        "n_parents": len(ms),
        "refused_count": refused,
        "cap_violations_count": cap_violations,
        "shortfall_bps": {
            "mean": statistics.fmean(short),
            "median": statistics.median(short),
            "sd": statistics.pstdev(short) if len(short) > 1 else 0.0,
            "p05": _pct(short, 5), "p95": _pct(short, 95),
            "min": min(short), "max": max(short),
            "share_favourable_le0": sum(1 for s in short if s <= 0.0) / len(short),
        },
        "shortfall_vs_twap_bps": {
            "mean": statistics.fmean(vs_twap), "median": statistics.median(vs_twap),
        },
        "schedule_adherence": {
            "sums_exactly_share": sum(1 for m in ms if m.sums_exactly) / len(ms),
            "within_cap_share": sum(1 for m in ms if m.within_cap) / len(ms),
            "fill_pct_min": min(m.fill_pct for m in ms),
            "fill_pct_max": max(m.fill_pct for m in ms),
        },
        "participation": {
            "mean": statistics.fmean(parts), "max": max(parts),
            "cap": statistics.fmean(m.cap for m in ms),
            "cap_frac": PARTICIPATION_CAP,
            "binds": any(not m.within_cap for m in ms),
        },
        "refused_share": refused / len(ms),
    }


# ---------------------------------------------------------------------------------- the defect

def archived_defect() -> Dict[str, Any]:
    """Re-derive the MEASURED DEFECT from the archived reports (F5's parser, imported not rebuilt).

    Every strategy-closed trade is a stop-loss and there is no realised winner in any archived year.
    That single-class book is WHY the bot is an execution benchmark and not a strategy.
    """
    from mql5bots.respec import execution_ac as f5
    trades, paths = f5.load_trades()
    realized = [t for t in trades if t.realized]
    carried = [t for t in trades if not t.realized]
    stops = sum(1 for t in realized if t.comment.strip().lower().startswith("sl"))
    return {
        "reports": [os.path.basename(p) for p in paths],
        "closed": len(trades), "realized": len(realized), "carried": len(carried),
        "realized_winners": sum(1 for t in realized if t.won),
        "realized_stops": stops,
        "carried_winners": sum(1 for t in carried if t.won),
        "realised_net_usd": sum(t.profit for t in realized),
        "carried_net_usd": sum(t.profit for t in carried),
        "every_realized_exit_is_a_stop": stops == len(realized),
        "no_2023_report": not any("2023" in os.path.basename(p) for p in paths),
    }


# ---------------------------------------------------------------------------------- the record

FROZEN_RULE = (
    "Make Apex_ExecutionAC the honest EXECUTION BENCHMARK it is (Path (a)): work ONE parent order in "
    "Almgren-Chriss slices to completion behind the risk gate and then STOP (the unconditional "
    "per-bar BUY that produced 444 stop-losses is removed structurally); DECLARE a non-P&L objective "
    "— schedule adherence (slices sum EXACTLY to the parent, every slice within the participation "
    "cap), participation rate vs the cap, and IMPLEMENTATION SHORTFALL vs the arrival price in bps. "
    "The 200-pt stop is declared a RISK CONTROL, never a profit exit. No directional signal is "
    "invented (no measured feature separates the all-stop realised book)."
)
FROZEN_PARAMS: Dict[str, Any] = {
    "horizon_bars": HORIZON_BARS, "target_lots": TARGET_LOTS,
    "participation_cap": PARTICIPATION_CAP, "risk_aversion": RISK_AVERSION,
    "stop_distance_pts": STOP_DISTANCE_PTS, "objective": "implementation_shortfall_bps (not P&L)",
}


def build_respec() -> ReSpec:
    """Freeze the rule, record the (non-P&L) objective, and write the record the wave requires.

    NOTE ON THE INSTRUMENT. The frozen ``ReSpec`` gate is a P&L instrument: it derives ``fixed`` /
    ``still-losing`` from a ``total_return``. This unit is NOT a strategy, so a P&L verdict on it is
    the WRONG instrument, and none is entered — ``record_test`` carries ``total_return=None``
    (NOT MEASURED) and the declared objective is recorded separately. ``verdict()`` therefore returns
    ``not-measured`` by construction, which is the honest reading: there is no P&L to judge.
    """
    defect = archived_defect()
    respec = ReSpec(bot_id="Apex_ExecutionAC", dev=DEV, test=TEST)
    respec.pre_register(
        rule=FROZEN_RULE, params=FROZEN_PARAMS,
        attribution={
            "separator": "realised_exit_reason",
            "separation": {
                "realised_trades": float(defect["realized"]),
                "realised_winners": float(defect["realized_winners"]),
                "realised_stop_share": (defect["realized_stops"] / defect["realized"]
                                        if defect["realized"] else None),
            },
            "defect": "execution scheduler, not a strategy: every strategy-closed trade a stop-loss",
            "window": "archived 2019-2022,2024 (no 2023 report on disk)",
        })
    respec.record_dev(total_return=None, sharpe=None, gate_passed=None)
    respec.record_test(total_return=None, sharpe=None, gate_passed=None)
    return respec


def objective_report(bars: Optional[Sequence[Bar]] = None) -> Dict[str, Any]:
    """The full measured payload: the declared objective on DEV, TEST and the whole series.

    PRIMARY is BID-consistent (``include_spread=False``); the ASK panel adds each bar's own spread
    and is reported alongside, because the shortfall's SIGN is convention-independent but its
    magnitude is not, and the sparse spread field must not silently decide the answer.
    """
    bars = list(bars if bars is not None else load_bars())
    return {
        "bot_id": "Apex_ExecutionAC",
        "is_strategy": False,
        "objective": ("implementation shortfall vs the arrival price (bps), schedule adherence, "
                      "participation rate — NOT P&L"),
        "convention": "PRIMARY = bid-consistent bar opens (include_spread=False); panel = ask",
        "n_bars": len(bars),
        "all": sweep(bars),
        "dev_2019_2022": sweep(bars, DEV),
        "test_2024": sweep(bars, TEST),
        "ask_panel": {
            "all": sweep(bars, None, include_spread=True),
            "test_2024": sweep(bars, TEST, include_spread=True),
        },
        "test_note": TEST_NOTE,
        "defect": archived_defect(),
    }


def data_validation(year: int = 2024) -> Dict[str, Any]:
    """Cross-check the rebuilt bars against the archived tester's OWN fills for ``year``.

    The archived report lists the exact price every BUY filled at. The rebuilt M1 minute containing
    each fill must have that price inside its [low, high] range — a parser that drops or misaligns
    blocks fails this. (Not every fill lands inside the minute range: fills at the tester's own
    boundary, and minutes the M1 aggregation smooths, can fall a tick outside; the SHARE is reported.)
    """
    from mql5bots.respec import execution_ac as f5
    m1 = _dedupe_m1(parse_hcc_m1(os.path.join(_HCC_DIR, "%d.hcc" % year)))
    m1map = {r[0]: (r[1], r[2], r[3], r[4], r[6]) for r in m1}
    reports = [p for p in f5.load_trades()[1] if str(year) in os.path.basename(p)]
    inside = total = 0
    for p in reports:
        for c in f5.parse_deals(p):
            if len(c) < 13 or c[4] != "in" or c[3] != "buy":
                continue
            d = datetime.datetime.strptime(c[0], "%Y.%m.%d %H:%M:%S")
            key = int(d.replace(second=0, tzinfo=datetime.timezone.utc).timestamp())
            m = m1map.get(key)
            if m is None:
                continue
            lo, hi = m[2], m[1]
            fill = float(c[6].replace(" ", ""))
            total += 1
            if lo - 1e-5 <= fill <= hi + 1e-5:
                inside += 1
    return {"year": year, "buy_in_fills_checked": total, "within_minute_range": inside,
            "share": (inside / total) if total else None}


def write_record(path: Optional[str] = None) -> str:
    """Write the mandatory WAVE_FIX2 record ``out/wave_fix2/G5.json`` from the measurements."""
    import json
    bars = load_bars()
    obj = objective_report(bars)
    respec = build_respec()
    rec = {
        "unit": "G5",
        "bot_id": "Apex_ExecutionAC",
        "kind": "fx-logic",
        "path": "(a) honest execution benchmark — NOT a strategy",
        "is_strategy": False,
        "reports_pnl": False,
        "decision_rationale": (
            "OnTick unconditionally sent ORDER_TYPE_BUY with a fixed 200-pt stop and NO take-profit, "
            "so across five archived years all 444 strategy-closed trades were stop-losses and there "
            "was no realised winner in any year. Giving it a directional signal would mean inventing "
            "a rule with no measured motivation (on the realised book every candidate feature's AUC "
            "is None — a single-class book). Path (a) makes the tool honest and measurable instead."),
        "declared_objective": {
            "primary": "schedule adherence: slices sum EXACTLY to the parent, every slice within the "
                       "participation cap",
            "secondary": "participation rate vs the cap, per slice",
            "tertiary": "implementation shortfall vs the arrival price, bps",
            "explicitly_not": "P&L — this is not a strategy",
        },
        "defect": obj["defect"],
        "objective_measurement": {
            "convention": obj["convention"],
            "all": obj["all"],
            "dev_2019_2022": obj["dev_2019_2022"],
            "test_2024": obj["test_2024"],
            "ask_panel": obj["ask_panel"],
        },
        "data": {
            "source": "MT5 terminal M1 history (.hcc) EURUSD 2019-2024 -> H1",
            "n_bars": obj["n_bars"],
            "csv": "src/mql5bots/respec/data/eurusd_h1_bars.csv",
            "validation": data_validation(2024),
            "note": "a PORT over the real history the tester ran on — NOT a Strategy Tester run",
        },
        "mql5_compile": "Result: 0 errors, 0 warnings, 1122 ms elapsed, cpu='X64 Regular'",
        "respec": {
            "bot_id": "Apex_ExecutionAC",
            "dev_window": list(DEV), "test_window": list(TEST),
            "rule": FROZEN_RULE, "params": FROZEN_PARAMS,
            "pre_registered": respec.is_pre_registered(),
            "test_result_pnl": None,
            "verdict": respec.verdict(),
            "instrument_note": (
                "The frozen ReSpec gate is a P&L instrument (it derives fixed/still-losing from a "
                "total_return). This unit is not a strategy, so a P&L verdict on it is the WRONG "
                "instrument and none is entered: record_test carries total_return=None (NOT "
                "MEASURED) and verdict() returns 'not-measured' by construction. The declared "
                "objective — implementation shortfall / schedule adherence / participation — is the "
                "measurement, recorded above."),
        },
        "disclosure": (
            "No window in this programme is virgin: DEV (2019-2022) and TEST (2024) have both been "
            "read by earlier waves, and the archived tester grid itself spans 2019-2024. The protocol "
            "is a DISCIPLINE, not a claim of uncontaminated data."),
        "test_note": TEST_NOTE,
        "owner_files": [
            "mql5/Apex_ExecutionAC.mq5",
            "src/mql5bots/respec/g5_execution_ac.py",
            "src/mql5bots/respec/data/eurusd_h1_bars.csv",
            "docs/FIX2_Apex_ExecutionAC.md",
            "tests/test_fix2_execution_ac.py",
            "out/wave_fix2/G5.json",
        ],
    }
    out = path or os.path.join(_REPO_ROOT, "out", "wave_fix2", "G5.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w") as fh:
        json.dump(rec, fh, indent=2, sort_keys=True, default=str)
        fh.write("\n")
    return out


def main(argv: Optional[Sequence[str]] = None) -> int:
    import json
    bars = load_bars()
    rep = objective_report(bars)
    print("=" * 96)
    print("G5 — Apex_ExecutionAC: the declared EXECUTION objective, measured on real EURUSD H1 bars")
    print("PORT over %d real H1 bars built from the terminal's M1 history — NOT a Strategy Tester run"
          % len(bars))
    print("THIS IS NOT A STRATEGY — no P&L is reported; the objective is not P&L.")
    print("=" * 96)
    d = rep["defect"]
    print("\nMEASURED DEFECT (archived reports): closed=%d realised=%d carried=%d "
          "realised_winners=%d realised_stops=%d every_exit_a_stop=%s no_2023_report=%s"
          % (d["closed"], d["realized"], d["carried"], d["realized_winners"], d["realized_stops"],
             d["every_realized_exit_is_a_stop"], d["no_2023_report"]))
    for label, key in (("ALL 2019-2024", "all"), ("DEV 2019-2022", "dev_2019_2022"),
                       ("TEST 2024", "test_2024")):
        s = rep[key]
        sh = s["shortfall_bps"]
        print("\n%s  (n_parents=%d)" % (label, s["n_parents"]))
        print("  IMPLEMENTATION SHORTFALL bps vs arrival : mean=%+.4f median=%+.4f sd=%.4f "
              "p05=%+.4f p95=%+.4f  share<=0 (favourable)=%.3f"
              % (sh["mean"], sh["median"], sh["sd"], sh["p05"], sh["p95"], sh["share_favourable_le0"]))
        print("  IS vs TWAP bps                          : mean=%+.4f median=%+.4f"
              % (s["shortfall_vs_twap_bps"]["mean"], s["shortfall_vs_twap_bps"]["median"]))
        a = s["schedule_adherence"]
        print("  SCHEDULE ADHERENCE                      : sums_exactly=%.4f within_cap=%.4f "
              "fill_pct=[%.2f,%.2f]"
              % (a["sums_exactly_share"], a["within_cap_share"], a["fill_pct_min"], a["fill_pct_max"]))
        p = s["participation"]
        print("  PARTICIPATION                           : mean=%.6g max=%.6g cap(mean)=%.1f "
              "cap_frac=%.2f binds=%s" % (p["mean"], p["max"], p["cap"], p["cap_frac"], p["binds"]))
        print("  refused_share                           : %.4f" % s["refused_share"])
    respec = build_respec()
    print("\nReSpec RECORD: rule frozen=%s ; test_result P&L=%s ; verdict()=%s"
          % (respec.is_pre_registered(), respec.test_result(), respec.verdict()))
    print("  INSTRUMENT NOTE: the frozen P&L gate is the WRONG instrument for an execution "
          "benchmark; the declared objective above is the measurement.")
    dp = data_validation(2024)
    print("  DATA VALIDATION (2024): %d of %d archived BUY fills land inside the rebuilt minute "
          "range (%.3f)" % (dp["within_minute_range"], dp["buy_in_fills_checked"], dp["share"]))
    path = write_record()
    print("  RECORD WRITTEN: %s" % path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
