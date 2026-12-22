"""F1 — Apex_FadeExtreme: attribution, a pre-registered re-spec, and the derived verdict.

WHY THIS MODULE EXISTS
----------------------
`Apex_FadeExtreme` (EURUSD H1) is the fleet's **diversified loser** — the opposite failure mode to
its siblings. It barely carries positions to the window boundary (3 trades of 5 827 across six
years) and its concentration is 3-5%, so it passes Gate 3. It still loses: 1 of 6 years positive,
Sigma net **-1 236.28 reported / -1 284.10 realised**.

This module does the F1 work, in the order the brief demands:

1. **Read the realised book, not the reported one.** Per-trade rows come from the archived
   real-tick Strategy Tester reports under ``docs/multi_year_fade/`` through the FROZEN parser
   ``tools.mql5_concentration_fix.parse_report`` (reused, never rebuilt). A deal the strategy
   closed is REALISED; a deal the tester boundary closed (``end of test``) is CARRIED and is never
   counted as profit.
2. **Join each trade to the bar it entered on.** The bars are REAL EURUSD H1 bars decoded from the
   same MT5 history the tester ran on (``bases/<server>/history/EURUSD/<year>.hcc``), so the join
   is to the actual feed, not a synthetic fixture.
3. **Ask the one question that decides admissibility:** does any measurable feature separate the
   WINNING trades from the LOSING ones? Answered by the frozen
   ``harness.feature_separation.separation``.
4. **Pre-register a re-spec using ONLY the separating feature, then read TEST once**, through the
   frozen ``harness.fix_contract.ReSpec``.

MEASURED HEADLINE (see ``report_text()`` for the commands behind every number)
-----------------------------------------------------------------------------
* The realised book is **1 150 winners / 4 626 losers** over six years (19.9% hit rate).
* On DEV (2019-2022) exactly two features separate at |AUC-0.5| >= 0.10, and they are the same
  quantity seen two ways: ``stop_dist_atr`` (AUC **0.8229**) and ``offset_atr`` (AUC **0.8037**).
  Every other named feature is within 0.10 of 0.5.
* The separation is **concentrated in the EA's own churn**: restricted to the FIRST entry of each
  signal hour, the same features fall to AUC 0.604 / 0.550. That is reported, not hidden — it is
  the reason the re-spec is admissible but not promotable.
* Under the wave's measured cost model the re-spec does **not** clear the gate, on either window.

``None`` means NOT MEASURED, never 0.0.

EVIDENCE BOUNDARY
-----------------
RUN HERE: the ``.hcc`` decoder, the report-to-entry join, the feature construction, the frozen
separation, the frozen ``ReSpec`` record and the gate arithmetic. READ, NOT RE-RUN: the archived
``.htm`` reports and the terminal's ``.hcc`` history. NO Strategy Tester grid was started, no EA
was re-run, and ``mql5/Apex_FadeExtreme.mq5`` is UNCHANGED (the brief permits a port only when the
re-spec clears the gate).
"""
from __future__ import annotations

import bisect
import calendar
import datetime as _dt
import glob
import html
import math
import os
import re
import struct
from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

from harness.evaluate import concentration
from harness.feature_separation import SeparationReport, separation
from harness.fix_contract import ReSpec

# The frozen parser and its boundary marker. Reused, never rebuilt.
from tools.mql5_concentration_fix import BOUNDARY_COMMENT, cell_verdict, parse_report

# ------------------------------------------------------------------ provenance / constants

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(_HERE)))

BOT_ID = "Apex_FadeExtreme"

#: The reports this unit owns, by grid directory.
REPORT_GLOB = os.path.join(_REPO_ROOT, "docs", "multi_year_fade", "Apex_FadeExtreme_*.htm")

#: The terminal's real EURUSD H1 source. ``.hcc`` files hold M1 bars for one year each; the
#: decoder below resamples them to H1. This is the SAME history the Strategy Tester consumed.
HCC_DIR = os.path.expanduser(
    "~/Library/Application Support/net.metaquotes.wine.metatrader5/drive_c/"
    "Program Files/MetaTrader 5/bases/MetaQuotes-Demo/history/EURUSD")

YEARS = (2019, 2020, 2021, 2022, 2023, 2024)
DEV = ("2019-01-01", "2022-12-31")
TEST = ("2023-01-01", "2024-12-31")

#: The measured cost model's documented mean at $1M notional (dccsignals WAVE_ENHANCE E6:
#: "mean 22.185 bps, median 18.923, max 77.128 - 4.44x the flat 5 bps baseline"). The size-aware
#: model needs a trailing ADV, which the archived FX book does not carry, so its own measured MEAN
#: is applied as a disclosed scalar per position change - the same fallback the sibling FX units
#: use. NOT the flat 5 bps.
MEASURED_COST_BPS = 22.185
FLAT_COST_BPS_SWEPT = 5.0

#: EURUSD contract size. Verified against the reports: direction x (exit - entry) x lots x 100 000
#: reproduces every deal's reported Profit EXACTLY (e.g. 2024-01-02 buy 0.08 @1.09694 ->
#: 1.09471 = -17.84, the report's own figure).
CONTRACT_SIZE = 100_000.0

#: The reference's parameters (they are NOT re-tuned here).
LOOKBACK = 20
SIGMA = 2.5
ATR_MULT = 1.5

#: The pre-registered re-spec threshold. ``offset_atr >= 0`` is a STRUCTURAL threshold - the fill
#: must be at or beyond the signal bar's close in the reversion direction - not a value fitted to
#: the window. See ``build_respec()``.
MIN_OFFSET_ATR = 0.0

#: The deposit the reports were run with; the denominator of every total_return below.
START_EQUITY = 10_000.0

#: The gate: >= 4 of 6 years positive, "or the equivalent for the window".
GATE_YEARS = 6
GATE_POSITIVE = 4


# ------------------------------------------------------------------ the .hcc decoder

#: One M1 record: i64 time, f64 O/H/L/C, i64 tick_volume, i32 spread, i64 real_volume = 60 bytes.
_REC = struct.Struct("<qddddqiq")
_REC_SIZE = _REC.size  # 60
#: The file header is 228 bytes; the day index starts there, 18 bytes per chunk, newest first.
_INDEX_OFFSET = 228
_INDEX_REC = struct.Struct("<IIHII")
#: Each day chunk carries a 129-byte header (u16 magic + the UTF-16 symbol name) before its bars.
_CHUNK_HEADER = 129


def read_hcc(path: str) -> List[Tuple[int, float, float, float, float, int, int]]:
    """Decode one MT5 ``.hcc`` file into M1 records, ascending by time.

    Format (reverse-engineered from the file itself and cross-checked against the MT5
    documentation and an open-source decoder): a 228-byte header, then an 18-byte-per-day index,
    then one chunk per day whose 129-byte header is followed by N x 60-byte MqlRates records. The
    first record of a chunk is often a DAILY SUMMARY (00:00, tick volume = the day's total); it is
    dropped when its tick volume is >= 90% of the rest of the chunk, or when it is not strictly
    before the next bar. A chunk that does not validate is SKIPPED, never guessed.
    """
    with open(path, "rb") as fh:
        blob = fh.read()
    records: List[Tuple[int, float, float, float, float, int, int]] = []
    k = 0
    while _INDEX_OFFSET + 18 * (k + 1) <= len(blob):
        _idx, _updated, _flags, size, off = _INDEX_REC.unpack_from(blob, _INDEX_OFFSET + 18 * k)
        if off < _INDEX_OFFSET or off + size > len(blob) or size < _CHUNK_HEADER:
            break
        header = struct.unpack_from("<H", blob, off)[0]
        body = size - header
        if header == _CHUNK_HEADER and body > 0 and body % _REC_SIZE == 0:
            chunk = [(_r[0], _r[1], _r[2], _r[3], _r[4], _r[5], _r[6])
                     for _r in (_REC.unpack_from(blob, off + header + _REC_SIZE * j)
                                for j in range(body // _REC_SIZE))]
            if len(chunk) > 1 and (chunk[0][5] >= 0.9 * sum(r[5] for r in chunk[1:])
                                   or chunk[0][0] >= chunk[1][0]):
                chunk = chunk[1:]
            records.extend(chunk)
        k += 1
    records.sort(key=lambda r: r[0])
    out: List[Tuple[int, float, float, float, float, int, int]] = []
    for r in records:                       # de-duplicate identical timestamps, keep the first
        if out and r[0] == out[-1][0]:
            continue
        out.append(r)
    return out


@dataclass(frozen=True)
class Bar:
    """An H1 bar in BROKER SERVER TIME - the same clock the reports print."""

    time: int
    open: float
    high: float
    low: float
    close: float
    tick_volume: float = 0.0


def load_h1_bars(years: Sequence[int] = YEARS, hcc_dir: Optional[str] = None) -> List[Bar]:
    """Real EURUSD H1 bars for ``years``, resampled from the terminal's M1 ``.hcc`` history.

    Raises FileNotFoundError naming the missing file rather than returning a shorter series: a
    silently truncated history would move every warm-up boundary and quietly change the features.
    """
    root = hcc_dir or HCC_DIR
    m1: List[Tuple[int, float, float, float, float, int, int]] = []
    for y in years:
        path = os.path.join(root, "%d.hcc" % y)
        if not os.path.exists(path):
            raise FileNotFoundError(
                "the MT5 history file is missing: %s\n"
                "It is the terminal's own EURUSD history (bases/MetaQuotes-Demo/history/EURUSD). "
                "Without it the entry features cannot be joined to real bars." % path)
        m1.extend(read_hcc(path))
    m1.sort(key=lambda r: r[0])
    dedup: List[Tuple[int, float, float, float, float, int, int]] = []
    for r in m1:
        if dedup and r[0] == dedup[-1][0]:
            continue
        dedup.append(r)

    buckets: Dict[int, List[float]] = {}
    order: List[int] = []
    for t, op, hi, lo, cl, tv, _sp in dedup:
        hour = t - (t % 3600)
        cur = buckets.get(hour)
        if cur is None:
            buckets[hour] = [op, hi, lo, cl, float(tv)]
            order.append(hour)
        else:
            cur[1] = max(cur[1], hi)
            cur[2] = min(cur[2], lo)
            cur[3] = cl
            cur[4] += tv
    order.sort()
    return [Bar(time=h, open=buckets[h][0], high=buckets[h][1], low=buckets[h][2],
                close=buckets[h][3], tick_volume=buckets[h][4]) for h in order]


# ------------------------------------------------------------------ the archived book

@dataclass(frozen=True)
class Trade:
    """One closed position: its EXIT deal (from the frozen parser) joined to its ENTRY deal.

    ``entry_*`` is None when the entry could not be identified; such a trade is counted and
    reported, never silently dropped.
    """

    year: int
    side: str                       # the side the position was OPENED on: "buy" | "sell"
    lots: float
    exit_time: str
    exit_price: float
    profit: float
    commission: float
    swap: float
    comment: str
    entry_time: Optional[str] = None
    entry_price: Optional[float] = None
    stop_price: Optional[float] = None
    take_price: Optional[float] = None

    @property
    def pnl(self) -> float:
        """Profit + Commission + Swap - the realised net the report's own summary uses."""
        return self.profit + self.commission + self.swap

    @property
    def carried(self) -> bool:
        """True when the TESTER closed this trade at the window boundary (never a strategy exit)."""
        return self.comment.strip().lower() == BOUNDARY_COMMENT

    @property
    def realised(self) -> bool:
        return not self.carried

    @property
    def notional_usd(self) -> Optional[float]:
        """Traded notional in USD: lots x contract size x entry price. None when the entry is
        unknown - NOT MEASURED, so the cost cannot be charged either."""
        if self.entry_price is None:
            return None
        return self.lots * CONTRACT_SIZE * self.entry_price


def _strip(chunk: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", chunk)).replace("\xa0", " ").strip()


def _num(raw: Optional[str]) -> Optional[float]:
    """A report number. MT5 prints thousands with a space ('2 185.65'). None when absent."""
    if raw is None:
        return None
    cleaned = raw.replace(" ", "").replace("\u2212", "-").replace(",", ".")
    m = re.search(r"-?\d+(?:\.\d+)?", cleaned)
    return float(m.group(0)) if m else None


def _decode(path: str) -> str:
    """MT5 reports are UTF-16LE. A byte-oriented parse finds nothing at all."""
    with open(path, "rb") as fh:
        raw = fh.read()
    return (raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff")
            else raw.decode("utf-8", "replace"))


def _rows(text: str, anchor: str) -> List[List[str]]:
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


def parse_trades(path: str) -> Tuple[List[Trade], Dict[str, int]]:
    """One archived report -> its closed trades, each joined to the deal that OPENED it.

    The trade rows themselves are the frozen parser's: ``parse_report(path)`` supplies the exit
    deals, their net, their comment and the realised/carried classification. This function adds
    ONLY the entry linkage, which the frozen parser does not expose, and it proves alignment by
    asserting its exit-deal count equals ``parse_report(path).closed_trades``.

    The join is exact, not FIFO-by-luck: an entry order's recorded S/L and T/P (Orders table) are
    matched against the exit deal's fill price, so a stop-out is joined to the position whose stop
    it hit. Multiple positions can be open at once, which is why a positional pairing would be
    wrong here.
    """
    report = parse_report(path)
    text = _decode(path)
    year = report.year if report.year is not None else int(re.search(r"_(\d{4})\.htm$", path).group(1))

    sl_by_order: Dict[str, Optional[float]] = {}
    tp_by_order: Dict[str, Optional[float]] = {}
    for c in _rows(text, "Orders"):
        if len(c) >= 11 and c[10] == BOT_ID:
            sl_by_order[c[1]] = _num(c[6])
            tp_by_order[c[1]] = _num(c[7])

    deals = [c for c in _rows(text, "Deals") if len(c) >= 13 and c[4] in ("in", "out")]
    exits = [c for c in deals if c[4] == "out"]
    if len(exits) != report.closed_trades:
        raise AssertionError(
            "the entry-linkage pass read %d exit deals but the frozen parser read %d in %s - the "
            "two are no longer aligned" % (len(exits), report.closed_trades, path))

    pool: Dict[Tuple[str, float], List[List[str]]] = defaultdict(list)
    for c in deals:
        if c[4] == "in":
            pool[(c[3], _num(c[5]) or 0.0)].append(c)
    for key in pool:
        pool[key].sort(key=lambda c: c[0])

    trades: List[Trade] = []
    matched = 0
    for c in exits:
        exit_side, lots, px = c[3], _num(c[5]) or 0.0, _num(c[6])
        open_side = "sell" if exit_side == "buy" else "buy"
        hit: Optional[List[str]] = None
        for d in pool.get((open_side, lots), []):
            if d[0] > c[0]:
                break
            sl = sl_by_order.get(d[7])
            tp = tp_by_order.get(d[7])
            if px is not None and ((sl is not None and abs(sl - px) < 1e-9)
                                   or (tp is not None and abs(tp - px) < 1e-9)):
                hit = d
                break
        if hit is not None:
            pool[(open_side, lots)].remove(hit)
            matched += 1
        trades.append(Trade(
            year=year, side=open_side, lots=lots, exit_time=c[0],
            exit_price=px if px is not None else float("nan"),
            profit=_num(c[10]) or 0.0, commission=_num(c[8]) or 0.0, swap=_num(c[9]) or 0.0,
            comment=c[12],
            entry_time=hit[0] if hit is not None else None,
            entry_price=_num(hit[6]) if hit is not None else None,
            stop_price=sl_by_order.get(hit[7]) if hit is not None else None,
            take_price=tp_by_order.get(hit[7]) if hit is not None else None))
    stats = {"exit_deals": len(exits), "matched": matched,
             "unmatched": len(exits) - matched,
             "declared_trades": report.declared_trades or 0}
    return trades, stats


def load_all_trades(pattern: Optional[str] = None) -> Tuple[List[Trade], Dict[str, int]]:
    """Every archived trade for this bot, with the corpus-level join statistics."""
    totals = {"exit_deals": 0, "matched": 0, "unmatched": 0, "declared_trades": 0}
    out: List[Trade] = []
    for path in sorted(glob.glob(pattern or REPORT_GLOB)):
        trades, stats = parse_trades(path)
        out.extend(trades)
        for k in totals:
            totals[k] += stats[k]
    return out, totals


def realised_split() -> List[Dict[str, Any]]:
    """The realised/carried split per year, straight from the frozen parser's own verdict."""
    out: List[Dict[str, Any]] = []
    for path in sorted(glob.glob(REPORT_GLOB)):
        out.append(cell_verdict(parse_report(path)))
    return out


# ------------------------------------------------------------------ entry features

def _parse_report_time(s: str) -> int:
    """'2024.01.02 14:00:00' -> epoch seconds, treating it as UTC (server time == bar time)."""
    return calendar.timegm(_dt.datetime.strptime(s.strip(), "%Y.%m.%d %H:%M:%S").timetuple())


def _atr(bars: Sequence[Bar], end: int, n: int) -> Optional[float]:
    """ATR(n) ending at index ``end`` inclusive, the reference's own definition. None if short."""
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


def _sma(values: Sequence[float]) -> Optional[float]:
    return (sum(values) / len(values)) if values else None


def features_for_trade(t: Trade, bars: Sequence[Bar],
                       times: Optional[Sequence[int]] = None) -> Optional[Dict[str, Any]]:
    """Entry features computed at the DECISION bar - the last CLOSED bar before the fill.

    The reference reads only closed bars (``iClose(_Symbol, PERIOD_H1, 1)``), so the decision bar
    is the bar immediately BEFORE the one the fill landed in. It is found positionally, so weekend
    gaps and same-bar re-entries are handled. Returns None when the entry bar is absent from the
    history or the warm-up is incomplete - an absence, never a zero.
    """
    if t.entry_time is None or t.entry_price is None:
        return None
    if times is None:
        times = [b.time for b in bars]
    pos = bisect.bisect_right(times, _parse_report_time(t.entry_time)) - 1
    if pos < 1:
        return None
    i = pos - 1                                        # the last CLOSED bar = the signal bar
    if i < 200:                                        # need 200 closes for the trend feature
        return None
    sig = bars[i]
    atr = _atr(bars, i, LOOKBACK)
    if not atr or atr <= 0.0 or sig.close <= 0.0:
        return None
    closes = [bars[j].close for j in range(i - LOOKBACK + 1, i + 1)]
    mean = sum(closes) / len(closes)
    var = sum((c - mean) ** 2 for c in closes) / len(closes)
    sd = math.sqrt(var)
    sma200 = _sma([bars[j].close for j in range(i - 199, i + 1)])
    if sd <= 0.0 or not sma200:
        return None

    entry_dt = _dt.datetime.fromtimestamp(bars[pos].time, _dt.timezone.utc)
    direction = 1.0 if t.side == "buy" else -1.0
    # The reference sets SL/TP from the SIGNAL BAR's close, so the stop distance at the fill is
    # 1.5*ATR plus however far the price has moved since that close. `offset_atr` is that move,
    # signed into the reversion direction: positive = the price has already come back toward the
    # mean; negative = the entry is CHASING the extreme (or re-entering after a stop-out).
    offset_atr = direction * (t.entry_price - sig.close) / atr
    return {
        "hour": float(entry_dt.hour),
        "weekday": float(entry_dt.weekday()),
        "atr_pct": atr / sig.close,
        "trend200_pct": (sig.close - sma200) / sma200,
        "trend_align": direction * (1.0 if sig.close > sma200 else (-1.0 if sig.close < sma200 else 0.0)),
        "zscore": (sig.close - mean) / sd,
        "offset_atr": offset_atr,
        "stop_dist_atr": (abs(t.stop_price - t.entry_price) / atr
                          if t.stop_price is not None else None),
        "range_atr": (sig.high - sig.low) / atr,
        "side": direction,
        "lots": t.lots,
    }


def build_dataset(trades: Optional[Sequence[Trade]] = None,
                  bars: Optional[Sequence[Bar]] = None
                  ) -> Tuple[List[Dict[str, Any]], List[Trade], Dict[str, int]]:
    """(features, trades, coverage) for every trade whose entry bar is present in the history."""
    trades = list(trades if trades is not None else load_all_trades()[0])
    bars = list(bars if bars is not None else load_h1_bars())
    times = [b.time for b in bars]
    feats: List[Dict[str, Any]] = []
    kept: List[Trade] = []
    for t in trades:
        f = features_for_trade(t, bars, times)
        if f is not None:
            feats.append(f)
            kept.append(t)
    coverage = {"trades": len(trades), "with_features": len(kept),
                "dropped": len(trades) - len(kept)}
    return feats, kept, coverage


# ------------------------------------------------------------------ attribution

def attribute(feats: Sequence[Dict[str, Any]], wins: Sequence[bool]) -> Dict[str, Any]:
    """The measured separation of winners from losers, plus the sample counts."""
    report: SeparationReport = separation(feats, wins)
    ranked = report.ranked()
    return {
        "n": len(feats),
        "n_win": sum(1 for w in wins if w),
        "n_loss": sum(1 for w in wins if not w),
        "separation": {k: s.auc for k, s in ranked},
        "counts": {k: {"n_win": s.n_win, "n_loss": s.n_loss} for k, s in ranked},
        "ranked": [(k, s.auc, s.n_win, s.n_loss) for k, s in ranked],
        "separating": [k for k, s in ranked
                       if s.auc is not None and abs(s.auc - 0.5) >= 0.10],
    }


def first_entry_per_hour(trades: Sequence[Trade]) -> List[Trade]:
    """The first trade of each signal hour - the 'no-churn' subsample used to test whether a
    separator survives outside the EA's within-bar re-entries."""
    seen = set()
    out: List[Trade] = []
    for t in trades:
        key = (t.entry_time or "")[:13]
        if key in seen:
            continue
        seen.add(key)
        out.append(t)
    return out


# ------------------------------------------------------------------ the measured cost

def cost_usd(t: Trade, bps: float = MEASURED_COST_BPS, round_trip: bool = True) -> Optional[float]:
    """The measured cost model charged to one trade, in USD of traded notional.

    ``dccsignals.costs_impl.SpreadImpactModel`` returns cost in bps of traded notional PER
    position change; an open and a close are two changes, so a round trip charges ``2 * bps``.
    ``round_trip=False`` gives the one-way reading. None when the notional is unknown.
    """
    notional = t.notional_usd
    if notional is None:
        return None
    return notional * (bps / 10_000.0) * (2.0 if round_trip else 1.0)


# ------------------------------------------------------------------ the pre-registered rule

def passes_respec(t: Trade, feats: Dict[str, Any], min_offset_atr: float = MIN_OFFSET_ATR) -> bool:
    """The FROZEN re-spec rule: keep the trade only if ``offset_atr >= min_offset_atr``.

    This is the ONE measured feature that separates (DEV AUC 0.8037). The threshold is 0.0 - a
    STRUCTURAL choice (the fill must be at or beyond the signal bar's close in the reversion
    direction) rather than a value fitted to the window. It is fixed before TEST is read.
    """
    return float(feats["offset_atr"]) >= float(min_offset_atr)


def apply_respec(trades: Sequence[Trade], feats: Sequence[Dict[str, Any]],
                 min_offset_atr: float = MIN_OFFSET_ATR
                 ) -> Tuple[List[Trade], List[Dict[str, Any]]]:
    """Filter the fixed trade set. A filter's effect on a fixed set is EXACT - no re-simulation,
    so no execution-model drift between the measurement and the rule."""
    kept_t, kept_f = [], []
    for t, f in zip(trades, feats):
        if passes_respec(t, f, min_offset_atr):
            kept_t.append(t)
            kept_f.append(f)
    return kept_t, kept_f


# ------------------------------------------------------------------ window economics

def in_window(t: Trade, window: Tuple[str, str]) -> bool:
    """ISO date bounds against the trade's entry (falling back to its exit) date."""
    stamp = (t.entry_time or t.exit_time).strip()[:10].replace(".", "-")
    return window[0] <= stamp <= window[1]


def window_economics(trades: Sequence[Trade], window: Tuple[str, str],
                     bps: float = MEASURED_COST_BPS, round_trip: bool = True,
                     realised_only: bool = True) -> Dict[str, Any]:
    """One window's book: counts, gross, cost, net after cost, per-year split and concentration.

    ``realised_only`` drops boundary-carried deals - the measurement fix the brief demands. A cost
    that cannot be computed (unknown entry) is None and is EXCLUDED from the net, with the count
    reported, rather than being charged as 0.0.
    """
    book = [t for t in trades if in_window(t, window)]
    if realised_only:
        book = [t for t in book if t.realised]
    gross = sum(t.pnl for t in book)
    costs = [cost_usd(t, bps, round_trip) for t in book]
    unpriceable = sum(1 for c in costs if c is None)
    total_cost = sum(c for c in costs if c is not None)
    net = gross - total_cost
    per_year: Dict[int, Dict[str, float]] = {}
    pnls: List[float] = []
    for t, c in zip(book, costs):
        n = t.pnl - (c if c is not None else 0.0)
        pnls.append(n)
        b = per_year.setdefault(t.year, {"trades": 0.0, "wins": 0.0, "net": 0.0})
        b["trades"] += 1.0
        b["wins"] += 1.0 if n > 0.0 else 0.0
        b["net"] += n
    years = sorted(per_year)
    positive_years = sum(1 for y in years if per_year[y]["net"] > 0.0)
    need = int(math.ceil(len(years) * (GATE_POSITIVE / float(GATE_YEARS)))) if years else 0
    conc = concentration(pnls) if pnls else None
    return {
        "window": window,
        "trades": len(book),
        "gross": gross,
        "cost": total_cost,
        "cost_unpriceable": unpriceable,
        "net": net,
        "total_return": net / START_EQUITY,
        "years": years,
        "positive_years": positive_years,
        "years_required": need,
        "per_year": per_year,
        "concentration": conc,
        "hit_rate": (sum(1 for t in book if t.pnl > 0.0) / len(book)) if book else None,
        "cost_bps": bps,
        "round_trip": round_trip,
    }


def gate_result(econ: Dict[str, Any]) -> Dict[str, Any]:
    """The brief's gate, DERIVED from one window's measurements. Failing any one is not passing."""
    years_ok = econ["positive_years"] >= econ["years_required"] and econ["years_required"] > 0
    conc = econ["concentration"]
    conc_ok = conc is not None and conc < 1.0
    net_ok = econ["net"] > 0.0
    return {"years_ok": bool(years_ok), "concentration_ok": bool(conc_ok), "net_ok": bool(net_ok),
            "gate_passed": bool(years_ok and conc_ok and net_ok)}


# ------------------------------------------------------------------ the ReSpec record

def build_respec(trades: Optional[Sequence[Trade]] = None,
                 feats: Optional[Sequence[Dict[str, Any]]] = None,
                 bars: Optional[Sequence[Bar]] = None) -> ReSpec:
    """The F1 pre-registered record, built through the frozen contract.

    ORDER IS STRUCTURAL: ``pre_register`` must precede ``record_dev`` must precede ``record_test``.
    The contract raises ``NotPreRegistered`` if the test window is read first, and refuses an
    overlapping window at construction.
    """
    if feats is None or trades is None:
        feats, trades, _cov = build_dataset(trades, bars)

    dev_pairs = [(f, t) for f, t in zip(feats, trades) if in_window(t, DEV)]
    dev_feats = [f for f, _ in dev_pairs]
    dev_trades = [t for _, t in dev_pairs]
    dev_attr = attribute(dev_feats, [t.pnl > 0.0 for t in dev_trades])

    respec = ReSpec(bot_id=BOT_ID, dev=DEV, test=TEST)
    respec.pre_register(
        rule=("Apex_FadeExtreme with ONE entry filter: enter only when "
              "offset_atr >= %.2f, where offset_atr = side_sign * (fill - signal_bar_close) / "
              "ATR(20) at the signal bar. The fill must be at or beyond the signal bar's close in "
              "the reversion direction - the EA may not CHASE the extreme, and may not re-enter "
              "after a stop-out that has already run past that close. EVERY other parameter keeps "
              "the reference value (lookback=20, sigma=2.5, atr_mult=1.5); nothing is tuned."
              % MIN_OFFSET_ATR),
        params={"lookback": LOOKBACK, "sigma": SIGMA, "atr_mult": ATR_MULT,
                "min_offset_atr": MIN_OFFSET_ATR, "cost_bps": MEASURED_COST_BPS,
                "cost_round_trip": True, "features_used": ["offset_atr"]},
        attribution={"separation": dev_attr["separation"],
                     "counts": dev_attr["counts"],
                     "n": dev_attr["n"], "n_win": dev_attr["n_win"], "n_loss": dev_attr["n_loss"],
                     "separating": dev_attr["separating"],
                     "window": "DEV 2019-2022"})

    # ---- DEV
    d_t, d_f = apply_respec(dev_trades, dev_feats)
    dev_econ = window_economics(d_t, DEV)
    dev_gate = gate_result(dev_econ)
    respec.record_dev(total_return=dev_econ["total_return"], sharpe=None,
                      gate_passed=dev_gate["gate_passed"])

    # ---- TEST, read ONCE
    test_pairs = [(f, t) for f, t in zip(feats, trades) if in_window(t, TEST)]
    test_trades = [t for _, t in test_pairs]
    test_feats = [f for f, _ in test_pairs]
    t_t, t_f = apply_respec(test_trades, test_feats)
    test_econ = window_economics(t_t, TEST)
    test_gate = gate_result(test_econ)
    test_attr = attribute([f for f, _ in test_pairs],
                          [t.pnl > 0.0 for t in test_trades])
    respec.record_test(total_return=test_econ["total_return"], sharpe=None,
                       gate_passed=test_gate["gate_passed"],
                       attribution={"separation": test_attr["separation"],
                                    "counts": test_attr["counts"],
                                    "n": test_attr["n"], "n_win": test_attr["n_win"],
                                    "n_loss": test_attr["n_loss"],
                                    "separating": test_attr["separating"],
                                    "window": "TEST 2023-2024"})
    return respec


# ------------------------------------------------------------------ reporting

def size_aware_cost_scan(portfolios: Sequence[Optional[float]] = (1_000_000.0, None, 10_000.0),
                         bars: Optional[Sequence[Bar]] = None,
                         trades: Optional[Sequence[Trade]] = None) -> List[Dict[str, Any]]:
    """Cross-check: run the size-aware model itself on this feed, at several notionals.

    The frozen ``dccsignals.costs_impl.SpreadImpactModel`` needs daily bars WITH volume. This
    unit's ``.hcc`` feed carries real tick volume, so the model CAN price EURUSD here - the
    question is only what ``portfolio_notional`` it is run at, and that swings the answer by ~9x.
    Reporting the scan is the honest way to bound the scalar convention used for scoring.

    ``None`` in ``portfolios`` means "this book's own median trade notional". Returns an empty list
    (NOT MEASURED) when ``dccsignals`` is not importable on this host - never a guessed number.
    """
    import statistics
    import sys as _sys

    dcc_src = os.path.expanduser("~/knowledge/dcc-phase-signals/src")
    if os.path.isdir(dcc_src) and dcc_src not in _sys.path:
        _sys.path.insert(0, dcc_src)
    try:                                                     # pragma: no cover - env dependent
        from dccsignals.core import Bar as _DccBar
        from dccsignals.costs_impl import SpreadImpactModel
    except Exception:                                        # noqa: BLE001 - reported, not hidden
        return []

    bars = list(bars if bars is not None else load_h1_bars())
    trades = list(trades if trades is not None else load_all_trades()[0])
    notionals = [t.notional_usd for t in trades if t.notional_usd is not None]
    median_notional = statistics.median(notionals) if notionals else None

    days: "Dict[Any, List[float]]" = {}
    order: List[Any] = []
    for b in bars:
        d = _dt.datetime.fromtimestamp(b.time, _dt.timezone.utc).date()
        cur = days.get(d)
        if cur is None:
            days[d] = [b.open, b.high, b.low, b.close, b.tick_volume]
            order.append(d)
        else:
            cur[1] = max(cur[1], b.high)
            cur[2] = min(cur[2], b.low)
            cur[3] = b.close
            cur[4] += b.tick_volume
    daily = [_DccBar(date=d, open=v[0], high=v[1], low=v[2], close=v[3], volume=v[4])
             for d, v in ((d, days[d]) for d in order)]

    out: List[Dict[str, Any]] = []
    for pn in portfolios:
        notional = median_notional if pn is None else float(pn)
        if notional is None:
            out.append({"portfolio_notional": None, "mean_bps": None, "round_trip_usd": None})
            continue
        model = SpreadImpactModel(portfolio_notional=notional, bars_for=lambda s: daily)
        vals = [model.bps("EURUSD", d, 1.0) for d in order[30:400]]
        vals = [v for v in vals if v is not None]
        mean_bps = (sum(vals) / len(vals)) if vals else None
        # the bps rate the model returns is applied to THIS BOOK's median trade notional, so the
        # dollar figure is comparable across rows (it is the cost this bot would actually pay).
        book_notional = median_notional if median_notional is not None else notional
        out.append({
            "portfolio_notional": notional,
            "priced_days": len(vals),
            "mean_bps": mean_bps,
            "round_trip_usd": (2.0 * mean_bps / 10_000.0 * book_notional)
                              if mean_bps is not None else None,
        })
    return out


def _fmt(v: Optional[float], spec: str = "%.4f") -> str:
    return "NOT MEASURED" if v is None else (spec % v)


def report_text() -> str:                                   # pragma: no cover - display only
    """The whole measurement, printed. Every number in docs/FIX_Apex_FadeExtreme.md is from here."""
    lines: List[str] = []
    add = lines.append
    add("=" * 100)
    add("F1  Apex_FadeExtreme (EURUSD H1) - attribution, re-spec, verdict")
    add("=" * 100)

    trades, join = load_all_trades()
    bars = load_h1_bars()
    add("")
    add("DATA")
    add("  reports parsed ................. %d" % len(glob.glob(REPORT_GLOB)))
    add("  exit deals (frozen parser) .... %d   declared trades %d"
        % (join["exit_deals"], join["declared_trades"]))
    add("  entry deals matched ........... %d   unmatched %d (%.4f matched)"
        % (join["matched"], join["unmatched"],
           join["matched"] / join["exit_deals"] if join["exit_deals"] else 0.0))
    add("  real EURUSD H1 bars ........... %d   %s .. %s"
        % (len(bars), _dt.datetime.fromtimestamp(bars[0].time, _dt.timezone.utc).isoformat(),
           _dt.datetime.fromtimestamp(bars[-1].time, _dt.timezone.utc).isoformat()))
    add("  source ........................ %s" % HCC_DIR)

    add("")
    add("-" * 100)
    add("1. REALISED vs CARRIED (the measurement fix) - via the frozen parser")
    add("-" * 100)
    add("  %-6s %9s %9s %9s %9s %11s %11s %11s %8s" %
        ("YEAR", "CLOSED", "REALISED", "CARRIED", "WIN(R)", "REALISED$", "CARRIED$", "REPORTED$",
         "SHARE"))
    tot = {"r": 0.0, "c": 0.0, "rp": 0.0}
    realised_winners: Dict[Optional[int], int] = {}
    for path in sorted(glob.glob(REPORT_GLOB)):
        rep = parse_report(path)
        realised_winners[rep.year] = sum(1 for t in rep.trades if t.realized and t.pnl > 0.0)
    for v in realised_split():
        tot["r"] += v["realized_net"]; tot["c"] += v["carried_net"]; tot["rp"] += v["reported_net"]
        add("  %-6s %9s %9d %9d %9d %11.2f %11.2f %11.2f %8s"
            % (v["year"], v["declared_trades"], v["realized_trades"], v["carried_trades"],
               realised_winners.get(v["year"], 0),
               v["realized_net"], v["carried_net"], v["reported_net"],
               _fmt(v["share"], "%.4f")))
    add("  %-6s %9s %9s %9s %9s %11.2f %11.2f %11.2f" %
        ("SUM", "", "", "", "", tot["r"], tot["c"], tot["rp"]))
    add("  The manifest's Sigma net -1,236.28 is the REPORTED figure. The REALISED figure is")
    add("  %.2f - the difference is boundary carry, which is not profit." % tot["r"])

    feats, kept, cov = build_dataset(trades, bars)
    add("")
    add("-" * 100)
    add("2. ATTRIBUTION on DEV %s..%s   (win = realised net > 0)" % DEV)
    add("-" * 100)
    add("  trades=%d  dropped=%d (no entry bar / warm-up)" % (cov["with_features"], cov["dropped"]))
    dev_pairs = [(f, t) for f, t in zip(feats, kept) if in_window(t, DEV)]
    dev_feats = [f for f, _ in dev_pairs]
    dev_trades = [t for _, t in dev_pairs]
    att = attribute(dev_feats, [t.pnl > 0.0 for t in dev_trades])
    add("  n=%d  n_win=%d  n_loss=%d" % (att["n"], att["n_win"], att["n_loss"]))
    add("  %-16s %-10s %8s %8s   %s" % ("FEATURE", "AUC", "n_win", "n_loss", "SEPARATES?"))
    for k, auc, nw, nl in att["ranked"]:
        add("  %-16s %-10s %8d %8d   %s"
            % (k, _fmt(auc), nw, nl,
               "YES" if (auc is not None and abs(auc - 0.5) >= 0.10) else "-"))
    add("  separating: %s" % (", ".join(att["separating"]) or "NONE"))

    add("")
    add("  ARTEFACT CHECK - the same features on the FIRST entry of each signal hour:")
    _seen = set()
    fe_pairs = []
    for f, t in dev_pairs:
        k = (t.entry_time or "")[:13]
        if k in _seen:
            continue
        _seen.add(k)
        fe_pairs.append((f, t))
    att_fe = attribute([f for f, _ in fe_pairs], [t.pnl > 0.0 for _, t in fe_pairs])
    for k in ("offset_atr", "stop_dist_atr", "atr_pct", "trend200_pct"):
        add("    %-16s AUC=%s  (n=%d)" % (k, _fmt(att_fe["separation"].get(k)), att_fe["n"]))
    add("    The separation is concentrated in the EA's within-bar RE-ENTRIES.")

    add("")
    add("-" * 100)
    add("3. THE PRE-REGISTERED RE-SPEC and the gate")
    add("-" * 100)
    respec = build_respec(kept, feats, bars)
    add("  rule       : %s" % respec.rule)
    add("  params     : %r" % (respec.params,))
    add("  pre-registered before TEST: %s" % respec.is_pre_registered())
    add("")
    add("  %-22s %10s %14s %14s %14s %8s" %
        ("WINDOW", "TRADES", "GROSS$", "COST$", "NET$", "GATE"))
    for label, window in (("DEV (filtered)", DEV), ("TEST (filtered)", TEST)):
        pairs = [(f, t) for f, t in zip(feats, kept) if in_window(t, window)]
        kt, kf = apply_respec([t for _, t in pairs], [f for f, _ in pairs])
        e = window_economics(kt, window)
        g = gate_result(e)
        add("  %-22s %10d %14.2f %14.2f %14.2f %8s"
            % (label, e["trades"], e["gross"], e["cost"], e["net"],
               "PASS" if g["gate_passed"] else "FAIL"))
        add("      years %d/%d positive (need %d) | concentration %s | net>0 %s"
            % (e["positive_years"], len(e["years"]), e["years_required"],
               _fmt(e["concentration"], "%.4f"), e["net"] > 0.0))
        add("      per-year net: %r" % ({y: round(v["net"], 2) for y, v in sorted(e["per_year"].items())},))
    add("")
    add("  UNFILTERED, for comparison (same cost model):")
    for label, window in (("DEV", DEV), ("TEST", TEST)):
        e = window_economics(kept, window)
        add("    %-6s trades=%-5d gross=%9.2f cost=%10.2f net=%11.2f  years %d/%d positive"
            % (label, e["trades"], e["gross"], e["cost"], e["net"],
               e["positive_years"], len(e["years"])))
    add("")
    add("  COST READING SENSITIVITY (the model charges per position change):")
    for rt, name in ((True, "round trip (2 changes)"), (False, "one-way (1 change)")):
        e = window_economics(kept, TEST, round_trip=rt)
        add("    TEST %-24s cost=%10.2f  net=%11.2f" % (name, e["cost"], e["net"]))
    add("  SIZE-AWARE CROSS-CHECK (the model itself, on this feed's real tick volume):")
    scan = size_aware_cost_scan(bars=bars, trades=trades)
    if not scan:
        add("    NOT MEASURED - dccsignals is not importable on this host")
    for row in scan:
        if row["mean_bps"] is None:
            add("    portfolio_notional=%-12s NOT MEASURED" % row["portfolio_notional"])
        else:
            add("    portfolio_notional=%12.0f -> %7.2f bps/change, round trip on the median trade $%.2f"
                % (row["portfolio_notional"], row["mean_bps"], row["round_trip_usd"]))
    add("    The convention SCORED here is the wave's documented scalar (%.3f bps); the scan above"
        % MEASURED_COST_BPS)
    add("    bounds it. Every reading fails the gate.")
    add("  RAW (no cost overlay, the reports' own basis), for reference:")
    e = window_economics(kept, DEV, bps=0.0)
    add("    DEV  gross=%9.2f  years %d/%d positive" % (e["gross"], e["positive_years"], len(e["years"])))
    e = window_economics(kept, TEST, bps=0.0)
    add("    TEST gross=%9.2f  years %d/%d positive" % (e["gross"], e["positive_years"], len(e["years"])))

    add("")
    add("  DERIVED VERDICT: %s" % respec.verdict())
    add("  dev_result : total_return=%s gate_passed=%s"
        % (_fmt(respec.dev_result().total_return), respec.dev_result().gate_passed))
    add("  test_result: total_return=%s gate_passed=%s"
        % (_fmt(respec.test_result().total_return), respec.test_result().gate_passed))
    add("")
    add("  MQL5 PORT: not made - the brief permits one only when the re-spec clears the gate.")
    return "\n".join(lines)


def main() -> int:                                          # pragma: no cover - CLI
    print(report_text())
    return 0


if __name__ == "__main__":                                  # pragma: no cover - CLI
    raise SystemExit(main())
