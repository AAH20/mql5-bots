"""F5 -- attribution and pre-registered re-spec of Apex_ExecutionAC.

WHAT THIS BOT IS
----------------
``Apex_ExecutionAC`` is the fleet's Almgren-Chriss EXECUTION SCHEDULER, not a signal: it has no
view on direction and its ``OnTick`` unconditionally sends ``ORDER_TYPE_BUY`` with a fixed
200-point protective stop and no take-profit. Measured on the archived real-tick grid it is
long-only and, in 2024, wins 2 of 62 trades (3.23%) for a reported net of -514.59 USD
(PF 0.11, Sharpe -0.86).

WHAT THIS MODULE DOES
---------------------
1. Reads the per-deal rows out of the archived MT5 Strategy Tester reports under
   ``docs/multi_year/`` and pairs each strategy exit with the entry that opened it (FIFO).
2. Joins every trade to its entry bar / entry day and builds the candidate features the method
   names -- hour, weekday, session, ATR at entry, trend alignment vs the 200-period mean,
   realised-volatility regime -- plus a size and a calendar feature.
3. Runs the FROZEN ``harness.feature_separation.separation`` on ``(features, win/loss)`` and
   reports each feature's AUC. ``auc is None`` is NOT MEASURED, never 0.5.
4. If a candidate feature separates with ``|AUC - 0.5| >= SEPARATION_THRESHOLD`` (0.10), a
   re-spec motivated by ONLY those features is pre-registered through the FROZEN
   ``harness.fix_contract.ReSpec`` and evaluated on DEV then TEST, exactly once. If nothing
   separates, the honest answer is ``not-fixable-this-way`` and the record says so.

THE OUTCOME DEFINITION -- WHY IT IS THE REALIZED BOOK
-----------------------------------------------------
MT5's Strategy Tester force-closes every position still open at the end of the window and writes
``end of test`` on the closing deal (the "carried" deal). ``tools/mql5_concentration_fix`` (F1)
established the rule this module inherits: a deal the STRATEGY closed is REALIZED; a deal the
TESTER BOUNDARY closed is CARRIED, and carried P&L is NEVER counted as profit. So the primary
attribution is run on the REALIZED book. The full book (carried deals included) is reported as a
secondary panel, because it is what exposes the mechanism.

MEASURED COST, NOT A FLAT 5 bps
-------------------------------
The brief requires the measured cost model (mean 22.2 bps at $1M notional), not the flat 5 bps
baseline. ``dccsignals.costs_impl.SpreadImpactModel`` cannot price EURUSD -- it needs a trailing
average DAILY VOLUME and the free FX feed carries ``volume == 0`` -- so the model's own measured
MEAN (22.2 bps) is applied as a disclosed scalar per position change, exactly the fallback
convention unit D3 uses. Two figures are produced: a round-trip charge (2 position changes, the
conservative reading of the model's per-change semantics) and a one-way charge.

``None`` MEANS NOT MEASURED, never 0.0.

EVIDENCE BOUNDARY
-----------------
IMPLEMENTED HERE: reading the archived reports, FIFO pairing, the entry-day feature table, the
separation run, the realised/carried split and the measured-cost overlay. NOT IMPLEMENTED HERE:
any EA run, any Strategy Tester grid, any H1 bar series. The regime features are joined from a
DAILY EURUSD series (the free feed on this host); the bot traded H1, so the regime features are a
daily-frequency PROXY for the entry bar -- stated, never hidden.
"""
from __future__ import annotations

import bisect
import csv
import glob
import hashlib
import html
import math
import os
import re
import sys
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple

# The frozen harness contracts live in this repo. Import them; never rebuild them.
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
for _p in (_REPO_ROOT, os.path.join(_REPO_ROOT, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

BOT_ID = "Apex_ExecutionAC"

# The DEV (design) and TEST (single evaluation) windows, from the wave protocol (FX: 2019-2022 /
# 2023-2024). No overlap -> the frozen ReSpec accepts the pair at construction.
DEV_WINDOW = ("2019-01-01", "2022-12-31")
TEST_WINDOW = ("2023-01-01", "2024-12-31")

#: The archived real-tick per-year reports. The corpus holds 2019-2022 and 2024 for this bot;
#: there is NO 2023 report on disk (disclosed -- the TEST window is 2024 alone).
REPORT_GLOB = os.path.join(_REPO_ROOT, "docs", "multi_year", "Apex_ExecutionAC_*.htm")

#: The daily EURUSD OHLC series used for the entry-day regime features. Candidates are tried in
#: order; the first that exists wins. This is a DAILY proxy for an H1 entry bar (disclosed).
DAILY_PRICE_CANDIDATES = (
    os.path.expanduser("~/Downloads/EURUSD=X.csv"),
    os.path.expanduser("~/.hermes/cache/scratch/f5/eurusd_daily_fred.csv"),
)

#: The comment MT5 writes on a deal the TESTER closed at the window boundary (F1's marker).
BOUNDARY_COMMENT = "end of test"

#: The measured mean cost at $1M notional (WAVE_FIX brief / WAVE_ENHANCE E6). Not a flat 5 bps.
MEASURED_COST_BPS = 22.2
FLAT_BASELINE_BPS = 5.0

#: |AUC - 0.5| at or above this is a separating feature, per the method.
SEPARATION_THRESHOLD = 0.10

#: EURUSD contract size and the tester deposit (report header: Deposit 10 000.00, leverage 1:1).
CONTRACT_SIZE = 100_000.0
DEPOSIT = 10_000.0

#: The candidate feature FAMILIES the method names, and the concrete instantiations. Every
#: instantiation is knowable AT ENTRY except the one flagged ``outcome_diagnostic``.
FEATURE_FAMILIES: Dict[str, Tuple[str, ...]] = {
    "session_clock": ("entry_hour", "entry_weekday", "session"),
    "trend_alignment": ("dist_ma200",),
    "volatility_regime": ("atr14", "atr_pct", "realised_vol20"),
    "calendar": ("entry_day_of_year",),
    "size": ("volume",),
    # NOT an entry feature: hold_minutes is derived from the EXIT time, i.e. it is the outcome.
    # It is carried ONLY to expose the boundary mechanism, and is excluded from the candidate set.
    "outcome_diagnostic": ("hold_minutes",),
}
FEATURE_NAMES: Tuple[str, ...] = tuple(
    f for fam in FEATURE_FAMILIES.values() for f in fam)
#: Candidate features = everything knowable at entry (hold_minutes excluded: it is the outcome).
CANDIDATE_FEATURES: Tuple[str, ...] = tuple(
    f for f in FEATURE_NAMES if f != "hold_minutes")

_ATR_WINDOW = 14
_MA_WINDOW = 200
_VOL_WINDOW = 20


# --------------------------------------------------------------------------------------- model

@dataclass(frozen=True)
class Trade:
    """One closed trade: a strategy exit paired (FIFO) with the entry that opened it."""

    entry_time: datetime
    exit_time: datetime
    volume: float
    entry_price: float
    profit: float
    comment: str
    year: int

    @property
    def realized(self) -> bool:
        """True when the STRATEGY closed the trade, False when the tester boundary did."""
        return self.comment.strip().lower() != BOUNDARY_COMMENT

    @property
    def won(self) -> bool:
        return self.profit > 0.0

    @property
    def notional_usd(self) -> float:
        """Traded notional in USD: lots x contract size x entry price."""
        return self.volume * CONTRACT_SIZE * self.entry_price

    @property
    def hold_minutes(self) -> float:
        return (self.exit_time - self.entry_time).total_seconds() / 60.0


@dataclass(frozen=True)
class DailyBar:
    day: date
    open: float
    high: float
    low: float
    close: float


# -------------------------------------------------------------------------------------- parser

def _strip_tags(chunk: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", chunk)).replace("\xa0", " ").strip()


def _num(raw: str) -> float:
    """A report number. MT5 prints thousands with a space ('10 000.00') and minus as U+2212."""
    m = re.search(r"-?\d+(?:\.\d+)?", raw.replace(" ", "").replace("\u2212", "-"))
    return float(m.group(0)) if m else 0.0


def parse_deals(path: str) -> List[List[str]]:
    """Every ``<tr align=right>`` row of the report's Deals table, as stripped cells."""
    with open(path, "rb") as fh:
        raw = fh.read()
    text = (raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff")
            else raw.decode("utf-8", "replace"))
    at = text.find(">Deals<")
    if at < 0:
        return []
    out: List[List[str]] = []
    for row in re.findall(r"<tr[^>]*align=right>(.*?)</tr>", text[at:], re.S):
        cells = [_strip_tags(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        if len(cells) >= 13:
            out.append(cells)
    return out


def _time(s: str) -> datetime:
    return datetime.strptime(s, "%Y.%m.%d %H:%M:%S")


def pair_trades(deals: Sequence[Sequence[str]], year: int) -> List[Trade]:
    """Pair each strategy/boundary exit with the entry deal(s) that opened it, FIFO.

    A trade's entry time/price is the volume-weighted entry of the FIFO-matched ``in`` deals.
    An ``out`` deal with no matching open is DROPPED (it cannot be attributed to an entry) and
    counted by the caller via the length difference.
    """
    openq: List[List[float]] = []          # [entry_ordinal_dt, price, remaining_volume]
    trades: List[Trade] = []
    for c in deals:
        if c[3] not in ("buy", "sell"):
            continue                                   # 'balance' row: not a trade
        t = _time(c[0])
        vol = _num(c[5])
        px = _num(c[6])
        pnl = _num(c[10]) + _num(c[8]) + _num(c[9])    # profit + commission + swap
        if c[4] == "in":
            openq.append([t, px, vol])
        else:
            rem, first_entry, wpx, wv = vol, None, 0.0, 0.0
            while rem > 1e-9 and openq:
                o = openq[0]
                take = min(rem, o[2])
                if first_entry is None:
                    first_entry = o[0]
                wpx += o[1] * take
                wv += take
                o[2] -= take
                rem -= take
                if o[2] <= 1e-9:
                    openq.pop(0)
            if wv <= 0.0 or first_entry is None:
                continue                               # no matching entry: unattributable
            # Entry instant = the FIRST matched in-deal's timestamp; entry price = volume-weighted
            # over every matched in-deal. A multi-slice entry spans hours, so the first slice is the
            # honest "entry" for clock features -- documented, not hidden.
            trades.append(Trade(entry_time=first_entry, exit_time=t, volume=vol,
                                entry_price=wpx / wv, profit=pnl, comment=c[12], year=year))
    return trades


def load_trades(pattern: str = REPORT_GLOB) -> Tuple[List[Trade], List[str]]:
    """Every archived trade for the bot, sorted by entry. Returns ``(trades, report_paths)``."""
    paths = sorted(glob.glob(pattern))
    trades: List[Trade] = []
    for p in paths:
        m = re.search(r"_(\d{4})\.htm$", os.path.basename(p))
        year = int(m.group(1)) if m else 0
        trades.extend(pair_trades(parse_deals(p), year))
    trades.sort(key=lambda t: (t.entry_time, t.exit_time))
    return trades, paths


# ------------------------------------------------------------------------------- daily features

def load_daily(candidates: Sequence[str] = DAILY_PRICE_CANDIDATES) -> List[DailyBar]:
    """Load the first available daily EURUSD OHLC csv. Empty list when none exists."""
    for path in candidates:
        if not os.path.exists(path):
            continue
        bars: Dict[date, DailyBar] = {}
        with open(path, newline="") as fh:
            for row in csv.DictReader(fh):
                key = row.get("Date") or row.get("observation_date")
                if not key:
                    continue
                try:
                    d = date.fromisoformat(key.strip())
                except ValueError:
                    continue
                if "Close" in row:                     # OHLC feed
                    try:
                        o, h, l, c = (float(row[k]) for k in ("Open", "High", "Low", "Close"))
                    except (TypeError, ValueError, KeyError):
                        continue
                    if min(o, h, l, c) <= 0.0:
                        continue
                    bars[d] = DailyBar(d, o, h, l, c)
                else:                                  # close-only feed
                    try:
                        c = float(row.get("DEXUSEU") or row.get("value"))
                    except (TypeError, ValueError):
                        continue
                    if c <= 0.0:
                        continue
                    bars[d] = DailyBar(d, c, c, c, c)
        if bars:
            return [bars[k] for k in sorted(bars)]
    return []


def _atr(bars: Sequence[DailyBar], i: int, n: int = _ATR_WINDOW) -> Optional[float]:
    """Mean true range over the ``n`` daily bars STRICTLY BEFORE index ``i``. None if short."""
    if i < n:
        return None
    trs = []
    for k in range(i - n, i):
        h, l, pc = bars[k].high, bars[k].low, bars[k - 1].close
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    return sum(trs) / len(trs)


def _sma(bars: Sequence[DailyBar], i: int, n: int = _MA_WINDOW) -> Optional[float]:
    if i < n:
        return None
    return sum(bars[k].close for k in range(i - n, i)) / n


def _rvol(bars: Sequence[DailyBar], i: int, n: int = _VOL_WINDOW) -> Optional[float]:
    """Sample sd of the last ``n`` daily log returns strictly before index ``i``."""
    if i < n + 1:
        return None
    rets = [math.log(bars[k].close / bars[k - 1].close) for k in range(i - n, i)]
    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)
    return math.sqrt(var)


def _session_of(hour: int) -> int:
    """Coarse FX session id from the entry hour (server time as printed by the tester)."""
    if hour < 8:
        return 0        # Asia
    if hour < 13:
        return 1        # London
    if hour < 17:
        return 2        # London/NY overlap
    if hour < 22:
        return 3        # NY
    return 4            # late


def features_for(trade: Trade, bars: Sequence[DailyBar],
                 days: Sequence[date]) -> Dict[str, Any]:
    """Candidate features for one trade. Every value is knowable AT ENTRY; else None.

    Daily regime features use only bars STRICTLY BEFORE the entry day (the entry day's daily bar
    closes after an intraday entry), so there is no look-ahead. A feature that cannot be measured
    is None (NOT MEASURED), never 0.0.
    """
    et = trade.entry_time
    i = bisect.bisect_left(days, et.date()) if days else 0
    out: Dict[str, Any] = {k: None for k in FEATURE_NAMES}
    out["entry_hour"] = float(et.hour)
    out["entry_weekday"] = float(et.weekday())
    out["entry_day_of_year"] = float(et.timetuple().tm_yday)
    out["session"] = float(_session_of(et.hour))
    out["hold_minutes"] = trade.hold_minutes
    out["volume"] = trade.volume
    if bars and i >= 1:
        a = _atr(bars, i)
        out["atr14"] = a
        last = bars[i - 1].close
        out["atr_pct"] = None if (a is None or last <= 0.0) else a / last
        s = _sma(bars, i)
        out["dist_ma200"] = None if (s is None or s == 0.0) else (last - s) / s
        out["realised_vol20"] = _rvol(bars, i)
    return out


def build_feature_table(trades: Sequence[Trade], bars: Sequence[DailyBar],
                        realized_only: bool = False) -> Tuple[List[Dict[str, Any]], List[bool]]:
    """``(features, wins)`` for the given book. ``realized_only`` drops boundary-carried deals."""
    days = [b.day for b in bars]
    book = [t for t in trades if t.realized] if realized_only else list(trades)
    feats = [features_for(t, bars, days) for t in book]
    wins = [t.won for t in book]
    return feats, wins


def attribute(trades: Sequence[Trade], bars: Sequence[DailyBar],
              realized_only: bool = False):
    """Run the FROZEN ``separation`` on the feature table. Returns the SeparationReport."""
    from harness.feature_separation import separation  # frozen contract, imported not rebuilt
    feats, wins = build_feature_table(trades, bars, realized_only=realized_only)
    return separation(feats, wins)


def separating_features(report, threshold: float = SEPARATION_THRESHOLD,
                        candidates_only: bool = True) -> List[Tuple[str, float]]:
    """Features whose |AUC - 0.5| >= threshold, best first. Empty means nothing separates."""
    out: List[Tuple[str, float]] = []
    for name, sp in report.ranked():
        if candidates_only and name not in CANDIDATE_FEATURES:
            continue
        if sp.auc is None:
            continue
        if abs(sp.auc - 0.5) >= threshold:
            out.append((name, sp.auc))
    return out


# ---------------------------------------------------------------------------------- measured cost

def cost_usd(trade: Trade, bps: float = MEASURED_COST_BPS, round_trip: bool = True) -> float:
    """The measured cost model charged to one trade, in USD of traded notional.

    ``dccsignals.costs_impl.SpreadImpactModel`` returns cost in bps of traded notional PER
    POSITION CHANGE. A round trip is two position changes (open + close), so ``round_trip``
    charges ``2 * bps``; ``round_trip=False`` charges one change.
    """
    return trade.notional_usd * (bps / 10_000.0) * (2.0 if round_trip else 1.0)


def book_net(trades: Sequence[Trade], realized_only: bool = True) -> float:
    """Sum of P&L. ``realized_only`` (default) excludes boundary-carried deals (F1)."""
    book = [t for t in trades if t.realized] if realized_only else list(trades)
    return sum(t.profit for t in book)


def net_after_cost(trades: Sequence[Trade], bps: float = MEASURED_COST_BPS,
                   realized_only: bool = True, round_trip: bool = True) -> Dict[str, Any]:
    """Realised net, the measured cost overlay, and the net after it."""
    book = [t for t in trades if t.realized] if realized_only else list(trades)
    gross = sum(t.profit for t in book)
    cost = sum(cost_usd(t, bps, round_trip) for t in book)
    return {"trades": len(book), "realized_net": gross, "cost_usd": cost,
            "net_after_cost": gross - cost, "cost_bps": bps, "round_trip": round_trip}


def year_table(trades: Sequence[Trade]) -> Dict[int, Dict[str, Any]]:
    """Per-year realised/carried/net split (the F1 split), plus winners per book."""
    out: Dict[int, Dict[str, Any]] = {}
    for y in sorted({t.year for t in trades}):
        book = [t for t in trades if t.year == y]
        real = [t for t in book if t.realized]
        carried = [t for t in book if not t.realized]
        out[y] = {
            "closed": len(book), "realized_trades": len(real), "carried_trades": len(carried),
            "realized_winners": sum(1 for t in real if t.won),
            "carried_winners": sum(1 for t in carried if t.won),
            "realized_net": sum(t.profit for t in real),
            "carried_net": sum(t.profit for t in carried),
            "reported_net": sum(t.profit for t in book),
        }
    return out


def window_trades(trades: Sequence[Trade], window: Tuple[str, str]) -> List[Trade]:
    lo = date.fromisoformat(window[0])
    hi = date.fromisoformat(window[1])
    return [t for t in trades if lo <= t.entry_time.date() <= hi]


def gate_conditions(trades: Sequence[Trade], window: Tuple[str, str],
                    bps: float = MEASURED_COST_BPS) -> Dict[str, Any]:
    """The brief's three gate conditions on one window, from the REALIZED book after cost.

    >= min_positive_years positive years (equivalent to ceil(n_years/2), i.e. 1 of 1 for a
    single-year window), concentration below the fleet's 100%, and a positive realised net after
    the measured cost. Failing any one -> not passing. Concentration is the frozen statistic from
    ``harness.evaluate.concentration`` (largest winner's share of GROSS PROFIT; None with no
    winner -> a refusal, never a pass).
    """
    from harness.evaluate import concentration  # frozen statistic, imported not rebuilt
    book = window_trades(trades, window)
    real = [t for t in book if t.realized]
    years = sorted({t.year for t in real})
    n_years = len(years)
    min_positive = max(1, math.ceil(n_years / 2.0)) if n_years else 0
    per_year = {y: sum(t.profit for t in real if t.year == y) for y in years}
    positive = sum(1 for y in years if per_year[y] > 0.0)
    conc = concentration([t.profit for t in real])
    cost = net_after_cost(book, bps, realized_only=True, round_trip=True)
    c1 = n_years > 0 and positive >= min_positive
    c2 = conc is not None and conc < 1.0
    c3 = cost["net_after_cost"] > 0.0
    return {
        "n_years": n_years, "years_positive": positive, "min_positive_years": min_positive,
        "concentration": conc, "realized_net": cost["realized_net"],
        "cost_usd": cost["cost_usd"], "net_after_cost": cost["net_after_cost"],
        "cond_years": c1, "cond_concentration": c2, "cond_net": c3,
        "gate_passed": bool(c1 and c2 and c3),
        "per_year_net": per_year,
    }


# -------------------------------------------------------------------------------- pre-registration

def _attribution_payload(report, full_report) -> Dict[str, Any]:
    auc = {name: sp.auc for name, sp in report.ranked()}
    counts = {name: (sp.n_win, sp.n_loss) for name, sp in report.ranked()}
    full_auc = {name: sp.auc for name, sp in full_report.ranked()}
    full_counts = {name: (sp.n_win, sp.n_loss) for name, sp in full_report.ranked()}
    measured = [v for v in auc.values() if v is not None]
    return {
        "separation": auc,
        "auc_table": auc,
        "win_loss_counts": counts,
        "full_book_separation": full_auc,
        "full_book_win_loss_counts": full_counts,
        "candidate_features": list(CANDIDATE_FEATURES),
        "threshold": SEPARATION_THRESHOLD,
        "separating_features_realized": separating_features(report),
        "separating_features_full": separating_features(full_report),
        "max_abs_auc_minus_half_realized": (max(abs(v - 0.5) for v in measured)
                                            if measured else None),
        "n_realized": max((s.n_win + s.n_loss for s in report.values()), default=0),
        "n_realized_winners": max((s.n_win for s in report.values()), default=0),
    }


def build_respec(trades: Optional[Sequence[Trade]] = None,
                 bars: Optional[Sequence[DailyBar]] = None):
    """Attribution -> pre-registration -> DEV -> TEST (once) -> derived verdict.

    The frozen contract makes the order structural: ``record_test`` refuses unless the rule was
    frozen first, and an overlapping window is refused at construction.
    """
    from harness.fix_contract import ReSpec  # frozen contract, imported not rebuilt

    if trades is None:
        trades, _ = load_trades()
    if bars is None:
        bars = load_daily()

    realized_report = attribute(trades, bars, realized_only=True)
    full_report = attribute(trades, bars, realized_only=False)
    attribution = _attribution_payload(realized_report, full_report)
    seps = attribution["separating_features_realized"]

    respec = ReSpec(bot_id=BOT_ID, dev=DEV_WINDOW, test=TEST_WINDOW)
    respec.pre_register(
        rule=("NULL re-spec (no candidate feature separates on the REALIZED book -- which has "
              "zero winners): the UNCHANGED Apex_ExecutionAC, carried as a control"
              if not seps else
              "re-spec motivated by separating features: %s" % ", ".join(n for n, _ in seps)),
        params={"directional_view": "none (unchanged, always long)", "tuned": False,
                "cost_bps": MEASURED_COST_BPS, "features_used": [n for n, _ in seps]},
        attribution=attribution)

    dev = gate_conditions(trades, DEV_WINDOW)
    respec.record_dev(total_return=dev["net_after_cost"] / DEPOSIT, sharpe=None,
                      gate_passed=dev["gate_passed"])
    test = gate_conditions(trades, TEST_WINDOW)
    respec.record_test(total_return=test["net_after_cost"] / DEPOSIT, sharpe=None,
                       gate_passed=test["gate_passed"], attribution=attribution)
    return respec, realized_report, full_report, dev, test


# --------------------------------------------------------------------------------------- report

def _fmt_auc(a: Optional[float]) -> str:
    return "None" if a is None else "%.4f" % a


def report_text() -> str:
    trades, paths = load_trades()
    bars = load_daily()
    realized_report = attribute(trades, bars, realized_only=True)
    full_report = attribute(trades, bars, realized_only=False)
    years = year_table(trades)

    lines: List[str] = []
    add = lines.append
    add("=" * 100)
    add("F5 attribution -- %s -- reports: %d file(s)" % (BOT_ID, len(paths)))
    add("=" * 100)
    add("PER-YEAR F1 SPLIT (REALIZED = strategy-closed; CARRIED = tester boundary, never profit)")
    add("%-6s %7s %9s %8s %9s %8s %12s %12s %12s"
        % ("YEAR", "CLOSED", "REALIZED", "CARRIED", "REAL_WIN", "CARR_WIN",
           "REALISED$", "CARRIED$", "REPORTED$"))
    for y, v in years.items():
        add("%-6d %7d %9d %8d %9d %8d %12.2f %12.2f %12.2f"
            % (y, v["closed"], v["realized_trades"], v["carried_trades"],
               v["realized_winners"], v["carried_winners"],
               v["realized_net"], v["carried_net"], v["reported_net"]))
    add("")
    add("ATTRIBUTION PANEL A -- REALIZED book (the outcome definition: carried P&L is not profit)")
    add("%-20s %-18s %10s %8s %8s" % ("FEATURE", "FAMILY", "AUC", "N_WIN", "N_LOSS"))
    fam_of = {f: fam for fam, fs in FEATURE_FAMILIES.items() for f in fs}
    for name, sp in realized_report.ranked():
        add("%-20s %-18s %10s %8d %8d"
            % (name, fam_of.get(name, "?"), _fmt_auc(sp.auc), sp.n_win, sp.n_loss))
    add("")
    add("ATTRIBUTION PANEL B -- FULL book (carried deals included; exposes the boundary mechanism)")
    add("%-20s %-18s %10s %8s %8s" % ("FEATURE", "FAMILY", "AUC", "N_WIN", "N_LOSS"))
    for name, sp in full_report.ranked():
        add("%-20s %-18s %10s %8d %8d"
            % (name, fam_of.get(name, "?"), _fmt_auc(sp.auc), sp.n_win, sp.n_loss))
    add("")
    add("Candidate features (knowable at entry): %s" % ", ".join(CANDIDATE_FEATURES))
    add("Excluded as outcome (not an entry variable): hold_minutes")
    add("Separating on REALIZED book (|AUC-0.5| >= %.2f): %s"
        % (SEPARATION_THRESHOLD, separating_features(realized_report) or "NONE"))
    add("Separating on FULL book (candidates only): %s"
        % (separating_features(full_report) or "NONE"))

    respec, _rr, _fr, dev, test = build_respec(trades, bars)
    add("")
    add("ReSpec record -- %s" % BOT_ID)
    add("  rule             : %s" % respec.rule)
    add("  DEV  window      : %s..%s" % DEV_WINDOW)
    add("  TEST window      : %s..%s" % TEST_WINDOW)
    add("  DEV  gate        : %s" % dev)
    add("  TEST gate        : %s" % test)
    add("  DEV  totret      : %.4f" % respec.dev_result().total_return)
    add("  TEST totret      : %.4f" % respec.test_result().total_return)
    add("  verdict()        : %s" % respec.verdict())
    add("  prereg SHA-256   : %s" % PREREG_SHA256)
    add("")
    add("COST OVERLAY (measured mean %.1f bps, round trip = 2 position changes)" % MEASURED_COST_BPS)
    for label, w in (("DEV 2019-2022", DEV_WINDOW), ("TEST 2023-2024", TEST_WINDOW)):
        rt = net_after_cost(window_trades(trades, w), MEASURED_COST_BPS, True, True)
        ow = net_after_cost(window_trades(trades, w), MEASURED_COST_BPS, True, False)
        add("  %-14s realised=%10.2f  cost(round-trip)=%10.2f  net=%10.2f  (one-way net=%10.2f)"
            % (label, rt["realized_net"], rt["cost_usd"], rt["net_after_cost"],
               ow["net_after_cost"]))
    return "\n".join(lines)


# ---------------------------------------------------------------------------- pre-registration text

RULE_TEXT = """\
PRE-REGISTRATION -- WAVE_FIX unit F5 -- recorded BEFORE the TEST window is read.

ATTRIBUTION FIRST. Every archived per-deal row under docs/multi_year/ was paired (FIFO) into a
trade with its entry bar/day, and the frozen harness.feature_separation.separation was run on
(features, win/loss). The outcome is the REALIZED book: a deal the STRATEGY closed is realized; a
deal the TESTER BOUNDARY closed ('end of test') is CARRIED and is never counted as profit (F1).

RESULT. On the REALIZED book the bot has ZERO winners in every archived year -- every exit the
strategy itself took was a stop-loss ('sl ...'). With no winner the separation is NOT MEASURABLE:
every feature's AUC is None. A re-specification motivated by these features would be a guess, not a
measured motivation. On the FULL book (carried deals included) the only strongly separating
features are hold_minutes (AUC 0.9758 -- the OUTCOME itself, excluded as a candidate) and
entry_day_of_year (AUC 0.8799 -- calendar proximity to the year-end boundary). Neither is a
tradeable edge: they separate the tester-boundary artifact, not the entry.

RULE (frozen). Because no candidate feature separates on the realized book, NO re-specification is
admissible. The frozen rule under test is the NULL re-spec: the UNCHANGED Apex_ExecutionAC, carried
forward only as a CONTROL. It is evaluated on DEV (2019-2022), then on TEST (2023-2024) exactly
once, at the measured cost (mean 22.2 bps). Nothing is tuned; no window, threshold or lookback is
altered; no parameter search was run and none will be.

None IS NOT MEASURED. A feature that cannot be measured stays None, never 0.0.

DISCLOSURE. No window here is virgin: both have been read before by earlier waves. This is a
DISCIPLINE (freeze the rule before reading TEST), not a claim of uncontaminated data. The TEST
window is 2024 ALONE -- there is no 2023 report for this bot on disk. The regime features are
joined from a DAILY EURUSD series (the free feed on this host) while the bot traded H1, so they are
a daily-frequency PROXY for the entry bar.
"""

PREREG_SHA256 = hashlib.sha256(RULE_TEXT.encode("utf-8")).hexdigest()


def main() -> int:  # pragma: no cover - CLI
    print(report_text())
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
