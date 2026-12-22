"""Re-spec of Apex_VolExpansion (WAVE_FIX unit F3) — attribution then a pre-registered rule.

WHY THIS MODULE EXISTS
----------------------
`Apex_VolExpansion` (GBPJPY H1) is the only fleet bot with 4/6 positive *reported* years, but its
reported net is +72.79 USD on 10,000 over six years (+0.73% total) and every winning year was ONE
trade. The wave manifest names GATE 3 (concentration) as its binding constraint.

This module does the F3 work: it reads the archived real-tick Strategy Tester reports under
``docs/multi_year_volexpansion/``, joins each trade back to the H1 bar that triggered it (real
bars exported from the same MT5 history the tester used), computes candidate entry features, and
asks the one question that decides whether a re-spec is admissible:

    does any measurable feature separate the WINNING trades from the LOSING ones?

The answer is handed to ``harness.feature_separation.separation`` (frozen, not rebuilt) and the
re-spec record is ``harness.fix_contract.ReSpec`` (frozen, not rebuilt).

EVIDENCE BOUNDARY
-----------------
MEASURED HERE: the per-trade table (from the reports), the entry features (from the exported
bars), and the separation statistics. NOT MEASURED HERE: any re-run of the Strategy Tester — this
unit reads the archived reports, it does not produce new ones. A re-spec's out-of-sample result is
whatever the *frozen rule* would do; where that cannot be measured it is reported NOT MEASURED.

``None`` means NOT MEASURED, never 0.0.
"""
from __future__ import annotations

import html
import math
import os
import re
import statistics
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

from harness.feature_separation import Separation, separation
from harness.fix_contract import ReSpec

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(_HERE)))

#: The reports this unit owns, by grid directory.
REPORT_GLOB = os.path.join(_REPO_ROOT, "docs", "multi_year_volexpansion", "Apex_VolExpansion_*.htm")

#: Real GBPJPY H1 bars, exported from the SAME MT5 history the tester ran on
#: (see ``data/ExportBars.mq5``). Server-time timestamps, matching the reports.
BARS_CSV = os.path.join(_HERE, "data", "gbpjpy_h1_bars.csv")

#: The comment MT5 writes on the deal the TESTER closed at the window boundary.
BOUNDARY_COMMENT = "end of test"

#: The EA's own atr_mult default: stop distance = atr_mult * ATR(lookback).
ATR_MULT = 1.5
LOOKBACK = 14
VOL_WINDOW = 60

#: The DEV/TEST split of the protocol (FX).
DEV = ("2019-01-01", "2022-12-31")
TEST = ("2023-01-01", "2024-12-31")


# ---------------------------------------------------------------------------------- model

@dataclass(frozen=True)
class Trade:
    """One round trip from the report: an ``in`` deal joined to its ``out`` deal and its S/L."""

    year: int
    entry_time: str
    exit_time: Optional[str]
    side: str                 # "buy" | "sell"
    lots: float
    entry_price: float
    stop_price: Optional[float]
    exit_price: Optional[float]
    profit: float
    commission: float
    swap: float
    comment: str              # the OUT deal's comment

    @property
    def pnl(self) -> float:
        """Profit + Commission + Swap — the net the report's own summary uses."""
        return self.profit + self.commission + self.swap

    @property
    def carried(self) -> bool:
        """True when the TESTER closed this trade at the boundary (never a strategy exit)."""
        return self.comment.strip().lower() == BOUNDARY_COMMENT

    @property
    def realised(self) -> bool:
        return not self.carried

    @property
    def stop_distance(self) -> Optional[float]:
        """|S/L - entry|. None when the report carried no S/L for this order."""
        if self.stop_price is None:
            return None
        return abs(self.stop_price - self.entry_price)


# ---------------------------------------------------------------------------------- parsing

def _decode(path: str) -> str:
    with open(path, "rb") as fh:
        raw = fh.read()
    return (raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff")
            else raw.decode("utf-8", "replace"))


def _strip(chunk: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", chunk)).replace("\xa0", " ").strip()


def _num(raw: str) -> Optional[float]:
    """A report number. MT5 prints thousands with a space ('2 185.65'). None when absent."""
    if raw is None:
        return None
    cleaned = raw.replace(" ", "").replace("\u2212", "-").replace(",", ".")
    m = re.search(r"-?\d+(?:\.\d+)?", cleaned)
    return float(m.group(0)) if m else None


def _table_rows(text: str, anchor: str) -> List[List[str]]:
    """Every ``<tr>`` cell-list under the section whose anchor text is ``>anchor<``."""
    at = text.find(">" + anchor + "<")
    if at < 0:
        return []
    out: List[List[str]] = []
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", text[at:], re.S):
        cells = [_strip(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        if cells:
            out.append(cells)
    return out


def parse_trades(path: str) -> List[Trade]:
    """One report -> its round trips, each joined to the S/L its entry order carried."""
    text = _decode(path)
    year = int(re.search(r"_(\d{4})\.htm$", path).group(1))

    # Orders: Order number -> S/L price (the entry order's stop).
    sl_by_order: Dict[str, float] = {}
    for cells in _table_rows(text, "Orders"):
        if len(cells) >= 11 and cells[10] == "Apex_VolExpansion":
            sl = _num(cells[6])
            if sl is not None and sl != 0.0:
                sl_by_order[cells[1]] = sl

    # Deals: pair each 'in' with the next 'out'.
    deals = [c for c in _table_rows(text, "Deals") if len(c) >= 13 and c[4] in ("in", "out")]
    trades: List[Trade] = []
    pending: Optional[List[str]] = None
    for c in deals:
        if c[4] == "in":
            pending = c
            continue
        if c[4] == "out" and pending is not None:
            order = pending[7]
            trades.append(Trade(
                year=year, entry_time=pending[0], exit_time=c[0], side=pending[3],
                lots=_num(pending[5]) or 0.0, entry_price=_num(pending[6]) or 0.0,
                stop_price=sl_by_order.get(order), exit_price=_num(c[6]),
                profit=_num(c[10]) or 0.0, commission=_num(c[8]) or 0.0,
                swap=_num(c[9]) or 0.0, comment=c[12]))
            pending = None
    return trades


def load_all_trades(glob_pattern: Optional[str] = None) -> List[Trade]:
    import glob as _glob
    out: List[Trade] = []
    for p in sorted(_glob.glob(glob_pattern or REPORT_GLOB)):
        out.extend(parse_trades(p))
    return out


# ---------------------------------------------------------------------------------- bars

@dataclass(frozen=True)
class Bar:
    time: int
    open: float
    high: float
    low: float
    close: float


def load_bars(path: Optional[str] = None) -> List[Bar]:
    """Real H1 bars, ascending by time. Timestamps are broker server time (matches reports)."""
    bars: List[Bar] = []
    with open(path or BARS_CSV) as fh:
        for i, line in enumerate(fh):
            if i == 0 or not line.strip():
                continue
            parts = line.split(",")
            bars.append(Bar(int(parts[0]), float(parts[1]), float(parts[2]),
                            float(parts[3]), float(parts[4])))
    bars.sort(key=lambda b: b.time)
    return bars


def _parse_report_time(s: str) -> int:
    """'2023.01.02 07:00:00' -> epoch seconds, treating it as UTC (server time == bar time)."""
    import calendar
    import datetime as _dt
    d = _dt.datetime.strptime(s.strip(), "%Y.%m.%d %H:%M:%S")
    return calendar.timegm(d.timetuple())


# ---------------------------------------------------------------------------------- features

def _atr(bars: Sequence[Bar], end: int, n: int) -> Optional[float]:
    """ATR(n) ending at index ``end`` inclusive — the reference's definition."""
    first = end - n + 1
    if first < 0:
        return None
    prev = bars[first].open
    total = 0.0
    for i in range(first, end + 1):
        b = bars[i]
        total += max(b.high - b.low, abs(b.high - prev), abs(b.low - prev))
        prev = b.close
    return total / n


def _median(values: Sequence[float]) -> Optional[float]:
    return statistics.median(values) if values else None


def _stdev(values: Sequence[float]) -> Optional[float]:
    return statistics.pstdev(values) if len(values) > 1 else None


_TIMES_CACHE: Dict[int, List[int]] = {}


def _bar_times(bars: Sequence[Bar]) -> List[int]:
    """Bar open times, ascending. Cached per bar-list identity so a sweep is O(n) once."""
    key = id(bars)
    cached = _TIMES_CACHE.get(key)
    if cached is None or len(cached) != len(bars):
        cached = [b.time for b in bars]
        _TIMES_CACHE[key] = cached
    return cached


def _log_returns(bars: Sequence[Bar], start: int, end: int) -> List[float]:
    out = []
    for i in range(start + 1, end + 1):
        if bars[i - 1].close > 0 and bars[i].close > 0:
            out.append(math.log(bars[i].close / bars[i - 1].close))
    return out


def _session(hour: int) -> str:
    if 0 <= hour < 7:
        return "asia"
    if 7 <= hour < 12:
        return "london"
    if 12 <= hour < 21:
        return "london_ny"
    return "ny_late"


def features_for_trade(t: Trade, bars: Sequence[Bar],
                       index: Dict[int, int]) -> Optional[Dict[str, Any]]:
    """Entry features computed at the DECISION bar (the last CLOSED bar before the fill).

    The EA reads only closed bars, so the decision bar is the bar immediately BEFORE the bar in
    which the fill landed — found positionally, so weekend/holiday gaps and mid-bar re-entries
    (the EA re-enters the same bar after a stop-out) are handled correctly. Returns None when the
    entry bar is not in the exported history — an absence, not a zero.
    """
    fill = _parse_report_time(t.entry_time)
    import bisect
    times = _bar_times(bars)
    pos = bisect.bisect_right(times, fill) - 1          # bar containing the fill
    if pos < 0:
        return None
    i = pos - 1                                          # the last CLOSED bar
    if i < max(LOOKBACK + VOL_WINDOW, 130):
        return None

    decision_t = bars[i].time
    import datetime as _dt
    dt = _dt.datetime.fromtimestamp(decision_t, _dt.timezone.utc)
    bar = bars[i]

    atr14 = _atr(bars, i, LOOKBACK)
    if not atr14 or atr14 <= 0:
        return None
    base_samples = [_atr(bars, i - 1 - j, LOOKBACK) for j in range(VOL_WINDOW - 1)]
    base_samples = [x for x in base_samples if x]
    baseline = _median(base_samples)
    if not baseline or baseline <= 0:
        return None

    rv24 = _stdev(_log_returns(bars, i - 24, i))
    rv120 = _stdev(_log_returns(bars, i - 120, i))
    trend60 = bar.close - bars[i - 60].close

    direction = 1.0 if t.side == "buy" else -1.0
    feats: Dict[str, Any] = {
        "hour": float(dt.hour),
        "weekday": float(dt.weekday()),
        "month": float(dt.month),
        "day_of_year_frac": (dt.timetuple().tm_yday - 1) / 365.0,
        "direction": direction,
        "lots": t.lots,
        "atr14": atr14,
        "atr_pct": atr14 / bar.close,
        "vol_ratio": atr14 / baseline,                 # the EA's own gate statistic
        "stop_distance": t.stop_distance if t.stop_distance is not None else float("nan"),
        "implied_atr": (t.stop_distance / ATR_MULT) if t.stop_distance is not None else float("nan"),
        "rv24": rv24 if rv24 is not None else float("nan"),
        "rv_ratio": (rv24 / rv120) if (rv24 and rv120) else float("nan"),
        "trend_align": direction * (1.0 if trend60 > 0 else (-1.0 if trend60 < 0 else 0.0)),
        "range_exp": (bar.high - bar.low) / atr14,
        "body_frac": abs(bar.close - bar.open) / atr14,
        "session_code": float({"asia": 0, "london": 1, "london_ny": 2, "ny_late": 3}[_session(dt.hour)]),
    }
    return feats


def build_dataset(trades: Optional[Sequence[Trade]] = None,
                  bars: Optional[Sequence[Bar]] = None) -> Tuple[List[Dict[str, Any]], List[Trade]]:
    """(features, trades) for every trade whose entry bar is present in the exported history."""
    trades = list(trades if trades is not None else load_all_trades())
    bars = list(bars if bars is not None else load_bars())
    index = {b.time: k for k, b in enumerate(bars)}
    feats: List[Dict[str, Any]] = []
    kept: List[Trade] = []
    for t in trades:
        f = features_for_trade(t, bars, index)
        if f is not None:
            feats.append(f)
            kept.append(t)
    return feats, kept


def attribute(feats: Sequence[Dict[str, Any]], wins: Sequence[bool]) -> Dict[str, Any]:
    """The measured separation of winners from losers, plus the sample counts."""
    report = separation(feats, wins)
    ranked = report.ranked()
    return {
        "n": len(feats),
        "n_win": sum(1 for w in wins if w),
        "n_loss": sum(1 for w in wins if not w),
        "separation": {k: s.auc for k, s in ranked},
        "counts": {k: {"n_win": s.n_win, "n_loss": s.n_loss} for k, s in ranked},
        "ranked": [(k, s.auc, s.n_win, s.n_loss) for k, s in ranked],
    }


def make_respec() -> ReSpec:
    """The F3 pre-registered record. The rule/params are filled by the caller once frozen."""
    return ReSpec(bot_id="Apex_VolExpansion", dev=DEV, test=TEST)


# ------------------------------------------------------------------ PRE-REGISTRATION (frozen)

# Frozen BEFORE the TEST window (2023-2024) was read for the re-spec. Motivated ONLY by the DEV
# (2019-2022) attribution. The two features named are exactly the DEV-separating ones with
# |AUC-0.5| >= 0.10 that a rule can act on: `direction` (every DEV winner was a BUY) and
# `vol_ratio` (every DEV winner entered a MILD expansion). The vol_ratio cut is the DEV MEDIAN —
# a median split, chosen as a rule before TEST, not a threshold fitted to a winner.
FROZEN_RULE = (
    "Enter only when the trade is LONG (buy) AND the volatility expansion is mild: "
    "vol_ratio = ATR(14) / median(ATR(14) over the trailing 60 closed bars) at or below the DEV "
    "median of vol_ratio. Uses ONLY the DEV-separating features 'direction' and 'vol_ratio'."
)
FROZEN_PARAMS: Dict[str, Any] = {
    "direction": "buy_only",
    "vol_ratio_max": 1.577,        # DEV median of vol_ratio (measured, see attribution)
    "lookback": LOOKBACK,
    "vol_window": VOL_WINDOW,
    "vol_gate_mult": 1.5,
    "atr_mult": ATR_MULT,
}

#: The programme's measured cost model (mean 22.2 bps at $1M notional), NOT the flat 5 bps.
MEASURED_COST_BPS = 22.2
#: Conversion used ONLY to express the GBP-leg notional in USD for the cost overlay. Documented
#: assumption; the verdict is insensitive to it (the realised book is negative with no overlay).
GBPUSD_ASSUMED = 1.27
CONTRACT_SIZE_GBP = 100_000.0


def passes_filter(f: Dict[str, Any]) -> bool:
    """The frozen entry rule, applied to one trade's features."""
    return f["direction"] > 0.0 and f["vol_ratio"] <= FROZEN_PARAMS["vol_ratio_max"]


def window_pairs(feats: Sequence[Dict[str, Any]], trades: Sequence[Trade],
                 y0: int, y1: int) -> List[Tuple[Dict[str, Any], Trade]]:
    return [(f, t) for f, t in zip(feats, trades) if y0 <= t.year <= y1]


def window_stats(pairs: Sequence[Tuple[Dict[str, Any], Trade]]) -> Dict[str, Any]:
    """Per-year and pooled statistics for one window, on the REALISED and REPORTED books."""
    by_year: Dict[int, List[Trade]] = {}
    for _f, t in pairs:
        by_year.setdefault(t.year, []).append(t)
    years = sorted(by_year)
    per_year = {}
    for y in years:
        ts = by_year[y]
        realised = [t.pnl for t in ts if t.realised]
        winners = [t.pnl for t in ts if t.pnl > 0]
        per_year[y] = {
            "trades": len(ts),
            "carried": sum(1 for t in ts if t.carried),
            "realised_trades": len(realised),
            "realised_net": sum(realised),
            "reported_net": sum(t.pnl for t in ts),
            "realised_winners": sum(1 for p in realised if p > 0),
            "reported_winners": len(winners),
            "profitable_reported": sum(t.pnl for t in ts) > 0.0,
            "profitable_realised": sum(realised) > 0.0,
        }
    realised_all = [t.pnl for t in (t for _f, t in pairs) if t.realised]
    winners_all = [t.pnl for _f, t in pairs if t.pnl > 0]
    return {
        "years": years,
        "n_years": len(years),
        "per_year": per_year,
        "trades": len(pairs),
        "carried": sum(1 for _f, t in pairs if t.carried),
        "realised_net": sum(realised_all),
        "reported_net": sum(t.pnl for _f, t in pairs),
        "positive_years_realised": sum(1 for y in years if per_year[y]["profitable_realised"]),
        "positive_years_reported": sum(1 for y in years if per_year[y]["profitable_reported"]),
        "realised_winners": sum(1 for p in realised_all if p > 0),
        "concentration_reported": _concentration(winners_all),
        "concentration_realised": _concentration([p for p in realised_all if p > 0]),
    }


def _concentration(pnls: Sequence[float]) -> Optional[float]:
    """Largest single winner's share of gross profit. None when there is no winner."""
    winners = [p for p in pnls if p > 0.0]
    if not winners:
        return None
    gross = sum(winners)
    return max(winners) / gross if gross > 0 else None


def cost_overlay_usd(pairs: Sequence[Tuple[Dict[str, Any], Trade]],
                     bps: float = MEASURED_COST_BPS) -> float:
    """The programme's measured cost model applied as a round-trip cost on traded notional."""
    total = 0.0
    for _f, t in pairs:
        notional_usd = t.lots * CONTRACT_SIZE_GBP * GBPUSD_ASSUMED
        total += (bps / 10_000.0) * notional_usd
    return total


def evaluate_respec() -> Dict[str, Any]:
    """Freeze the rule, then evaluate DEV and TEST once. Returns the ReSpec record and numbers.

    The evaluation applies the FROZEN entry filter to the MEASURED trade set (the archived
    reports' round trips). It is an entry-REMOVAL evaluation, not a re-run of the Strategy
    Tester: removing an entry can change the timing of a later one, so the result is an
    approximation. Stated, not hidden.
    """
    trades = load_all_trades()
    feats, kept = build_dataset(trades)
    dev_all = window_pairs(feats, kept, 2019, 2022)
    test_all = window_pairs(feats, kept, 2023, 2024)

    dev_att = attribute([f for f, _ in dev_all], [t.pnl > 0 for _f, t in dev_all])
    realised_att = attribute([f for f, _ in dev_all],
                             [t.pnl > 0 and t.realised for _f, t in dev_all])

    respec = make_respec()
    respec.pre_register(FROZEN_RULE, FROZEN_PARAMS, attribution=dev_att)

    dev_kept = [(f, t) for f, t in dev_all if passes_filter(f)]
    test_kept = [(f, t) for f, t in test_all if passes_filter(f)]

    dev_stats = window_stats(dev_kept)
    test_stats = window_stats(test_kept)
    dev_cost = cost_overlay_usd(dev_kept)
    test_cost = cost_overlay_usd(test_kept)

    dev_net_after_cost = dev_stats["realised_net"] - dev_cost
    test_net_after_cost = test_stats["realised_net"] - test_cost

    respec.record_dev(total_return=dev_net_after_cost, sharpe=None, gate_passed=False)
    # The gate, on TEST: >= the 4-of-6 proportion positive, concentration below the fleet's 100%,
    # and a positive realised net after the measured cost.
    need_pos = max(1, int(round(test_stats["n_years"] * 4.0 / 6.0)))
    gate = (test_stats["positive_years_realised"] >= need_pos
            and (test_stats["concentration_realised"] is not None
                 and test_stats["concentration_realised"] < 1.0)
            and test_net_after_cost > 0.0)
    respec.record_test(total_return=test_net_after_cost, sharpe=None, gate_passed=gate)

    return {
        "respec": respec,
        "verdict": respec.verdict(),
        "dev_attribution": dev_att,
        "realised_attribution": realised_att,
        "dev_all": window_stats(dev_all),
        "test_all": window_stats(test_all),
        "dev_filtered": dev_stats,
        "test_filtered": test_stats,
        "dev_cost_usd": dev_cost,
        "test_cost_usd": test_cost,
        "dev_net_after_cost": dev_net_after_cost,
        "test_net_after_cost": test_net_after_cost,
        "need_positive_years": need_pos,
        "gate_passed": gate,
    }


def _fmt(v: Optional[float], spec: str = "%.4f") -> str:
    return "NOT MEASURED" if v is None else (spec % v)


def _print_report(out: Dict[str, Any]) -> None:
    import json
    print("=" * 96)
    print("F3 — Apex_VolExpansion (GBPJPY H1): attribution, pre-registered re-spec, verdict")
    print("=" * 96)
    for label, att in (("DEV 2019-2022 (design window) — REPORTED-book labels",
                        out["dev_attribution"]),
                       ("DEV 2019-2022 (design window) — REALISED-book labels",
                        out["realised_attribution"])):
        print("\nATTRIBUTION — %s" % label)
        print("  n=%d  n_win=%d  n_loss=%d" % (att["n"], att["n_win"], att["n_loss"]))
        print("  %-18s %8s %10s %7s %7s" % ("feature", "AUC", "|AUC-0.5|", "n_win", "n_loss"))
        for k, auc, nw, nl in att["ranked"]:
            d = "     -" if auc is None else "%10.4f" % abs(auc - 0.5)
            print("  %-18s %8s %s %7d %7d" % (k, _fmt(auc), d, nw, nl))

    print("\nFROZEN RULE (pre-registered from the DEV attribution):")
    print("  " + FROZEN_RULE)
    print("  params: %s" % json.dumps(FROZEN_PARAMS, sort_keys=True))

    for label, stats, cost, net in (
            ("DEV 2019-2022", out["dev_filtered"], out["dev_cost_usd"], out["dev_net_after_cost"]),
            ("TEST 2023-2024", out["test_filtered"], out["test_cost_usd"], out["test_net_after_cost"])):
        print("\n%s — filter applied to the measured trades" % label)
        print("  trades=%d carried=%d realised_winners=%d" %
              (stats["trades"], stats["carried"], stats["realised_winners"]))
        for y in stats["years"]:
            p = stats["per_year"][y]
            print("    %d trades=%2d carried=%d realised_net=%9.2f reported_net=%9.2f" %
                  (y, p["trades"], p["carried"], p["realised_net"], p["reported_net"]))
        print("  realised_net=%.2f  reported_net=%.2f  cost@%.1fbps=%.2f  net_after_cost=%.2f" %
              (stats["realised_net"], stats["reported_net"], MEASURED_COST_BPS, cost, net))
        print("  positive_years realised=%d/%d  concentration(reported)=%s  concentration(realised)=%s" %
              (stats["positive_years_realised"], stats["n_years"],
               _fmt(stats["concentration_reported"]), _fmt(stats["concentration_realised"])))

    print("\nGATE (TEST): need >= %d of %d years positive, concentration < 1.0, net_after_cost > 0"
          % (out["need_positive_years"], out["test_filtered"]["n_years"]))
    print("  gate_passed = %s" % out["gate_passed"])
    print("  ReSpec.verdict() = %s" % out["verdict"])


def main(argv: Optional[Sequence[str]] = None) -> int:
    _print_report(evaluate_respec())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
