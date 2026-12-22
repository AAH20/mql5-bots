"""G3 (WAVE_FIX2) — Apex_VolExpansion: add the missing profit exit, then re-measure.

THE DEFECT (structurally proved by WAVE_FIX, re-derived here from the archived reports)
--------------------------------------------------------------------------------------
``Apex_VolExpansion`` carried **only a stop and no take-profit**. A position could therefore leave
the book on strategy logic in exactly one way — a stop-out. Measured on the six archived Strategy
Tester reports (``docs/multi_year_volexpansion/Apex_VolExpansion_20*.htm``): **107 trades, 102
realised, 0 realised winners**, realised net **−3,009.06 USD**, every one of the 102 realised trades
closed by an ``sl`` comment; the only five "winners" were positions the *tester* force-closed at the
window boundary ('end of test'). The reported net (+72.79) is entirely that boundary carry. The
realised net is therefore ``≤ 0`` for **any** entry filter — which is why every entry re-spec in
WAVE_FIX failed. The bot was not a losing strategy; it was a **broken** one.

THE FIX (structural, pre-registered — NOT a tuned parameter)
------------------------------------------------------------
``mql5/Apex_VolExpansion.mq5`` gains a **profit exit** without touching the entry signal or the stop
distance:

* **take-profit** ``= InpTakeProfitAtrMult × ATR`` — the *mirror* of the stop on the profit side, at
  the same declared ATR multiple (default 1.5 == the stop multiple). A structural symmetry, not a
  fitted threshold: the EA already declares how far a trade is *wrong*; the fix declares the same
  distance as *right enough to bank*.

**WHAT SHIPPED.** The shipped EA carries the take-profit and ONLY the take-profit. A signal-based
exit (close when the volatility expansion ends) was ALSO implemented in the interrupted run, but it
is **not** in the shipped source: it was removed when the wave was repaired, and the source records
that it is not shipped (it does not improve the book and the combination is worse — both MEASURED
here, in ``variant_table()``). The frozen rule below therefore describes the artifact that actually
shipped. The rejected lever is measured and reported beside it, not hidden.

A realised win is now **possible**. Whether the bot is **profitable** is measured below, not claimed.

MEASUREMENT PATH — A PORT, NOT A TESTER RUN
-------------------------------------------
This module is a **faithful Python port** of the fixed EA's exit structure over the **real GBPJPY H1
bars** the Strategy Tester itself ran on (``data/gbpjpy_h1_bars.csv``, 49,713 bars, 2018-2025, server
time — exported from the same MT5 history). It is **not** a Strategy Tester run and is never
presented as one. Two things keep the port honest:

* **the defect signature is reproduced**: with the profit exit disabled, the port must produce a
  realised book with ZERO winners — the archived signature (see ``calibration()``);
* **the money model is CALIBRATED to the archive, not assumed**: the JPY→USD divisor is measured by
  regressing the archive's own realised P&L on the modelled JPY move (``archive_divisor()``).

The port models the exit fills honestly — a stop that gaps fills at the bar OPEN (never at the stop
price), a take-profit limit fills at the take-profit — so it cannot manufacture the "stop-fill
phantom" unit G6 exists to fix.

SCOPE OF THE PORT: it models the **signal and the exit structure** at a fixed lot size; it does NOT
model the EA's risk gate, its margin cap, or the tester's tick-level fill sequence. Its trade counts
and its absolute P&L are therefore a port's, not the tester's. The defect (0 realised winners) and
the question this unit asks (is a realised win now possible?) do not depend on that.

``None`` means NOT MEASURED, never 0.0.
"""
from __future__ import annotations

import os
import statistics
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

from harness.fix_contract import ReSpec

from mql5bots.respec.vol_expansion import Bar, load_bars

# ------------------------------------------------------------------------------ the frozen contract

#: The EA's declared constants — the port MUST use these, unchanged.
LOOKBACK = 14          # InpLookback: ATR period (closed bars)
VOL_WINDOW = 60        # InpVolWindow: trailing ATR samples in the baseline median
VOL_GATE_MULT = 1.5    # InpVolGateMult: trigger = ATR > this x median ATR
ATR_MULT = 1.5         # InpAtrMult: stop distance = this x ATR
TP_ATR_MULT = 1.5      # InpTakeProfitAtrMult (G3 FIX): take-profit = this x ATR (mirror of the stop)

#: DEV / TEST split of the FX protocol (ISO, lexicographic == chronological).
DEV = ("2019-01-01", "2022-12-31")
TEST = ("2023-01-01", "2024-12-31")

#: The programme's measured cost model (mean 22.2 bps on traded notional), NOT the flat 5 bps.
MEASURED_COST_BPS = 22.2

#: Sizing / conversion assumptions — DOCUMENTED and MEASURED, and the verdict is scale-insensitive:
#: P&L and cost are BOTH linear in the lot size and in 1/divisor, so the sign of net_after_cost (the
#: gate's binding term) cannot be changed by either. See ``calibration()``.
FIXED_LOTS = 0.06             # MEASURED: the modal archived trade size (78 of 107 trades)
CONTRACT_SIZE_GBP = 100_000.0  # GBPJPY: 1 lot = 100,000 GBP
#: MEASURED, not assumed: the divisor at which the archive's own realised P&L reconciles with the
#: modelled JPY move (sum of modelled JPY / sum of reported realised net). See ``archive_divisor()``.
USDJPY_DIVISOR = 118.3416

#: Exit reasons, as they are written on the closing deal.
SL, TP, GATE_REVERT, BOUNDARY = "sl", "tp", "gate_revert", "boundary"


@dataclass
class Position:
    """An open trade, with the levels the EA set at entry."""

    side: str                 # "buy" | "sell"
    lots: float
    entry_index: int          # bar index the fill landed on
    entry_time: int
    entry_price: float        # bar open at the fill (the tester fills at market)
    stop: float
    take: Optional[float]     # None when the profit exit is disabled (baseline)
    exit_index: Optional[int] = None
    exit_time: Optional[int] = None
    exit_price: Optional[float] = None
    reason: Optional[str] = None

    @property
    def carried(self) -> bool:
        """Still open at the end of the simulated window -> a tester-boundary mark, not realised."""
        return self.reason is None

    @property
    def realised(self) -> bool:
        return not self.carried


# ------------------------------------------------------------------------------ the reading (the EA's VolatilityGate)

def _atr(bars: Sequence[Bar], end: int, n: int) -> Optional[float]:
    """ATR(n) ending at index ``end`` inclusive — seeded from the window's first OPEN, exactly as
    the EA's AtrOf() and the F3 reference do. None when there is not enough history."""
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


#: id(bars) -> (the bars list itself, its ATR series). The list is held by the cache, so its id
#: cannot be recycled by a later allocation while the entry is alive: keying on `id()` ALONE is
#: unsound for plain lists (two same-length lists can collide after a gc), and every bar list here
#: has the same length, so a length guard does not protect it. Holding the reference does.
_ATR_CACHE: Dict[int, Tuple[Sequence[Bar], List[Optional[float]]]] = {}


def _atr_series(bars: Sequence[Bar], n: int = LOOKBACK) -> List[Optional[float]]:
    """ATR(n) at EVERY bar index, computed once. Cached per bar-list IDENTITY so a sweep is O(n)."""
    key = id(bars)
    entry = _ATR_CACHE.get(key)
    if entry is not None and entry[0] is bars:
        return entry[1]
    out: List[Optional[float]] = [None] * len(bars)
    for i in range(len(bars)):
        out[i] = _atr(bars, i, n)
    _ATR_CACHE[key] = (bars, out)
    return out


def reading(bars: Sequence[Bar], d: int) -> Optional[Tuple[float, float, float]]:
    """(currentAtr, baseline, threshold) at the last CLOSED bar ``d``.

    baseline = median of ATR(LOOKBACK) at bars d-1 .. d-(VOL_WINDOW-1) — the trailing distribution
    the current reading is measured against, EXCLUDING the current bar. None while warming up.
    """
    if d < LOOKBACK + VOL_WINDOW - 1:
        return None
    atr = _atr_series(bars)
    cur = atr[d]
    if cur is None or cur <= 0.0:
        return None
    samples = [atr[d - 1 - j] for j in range(VOL_WINDOW - 1)]
    samples = [s for s in samples if s is not None]
    if not samples:
        return None
    base = statistics.median(samples)
    if base <= 0.0:
        return None
    return cur, base, VOL_GATE_MULT * base


# ------------------------------------------------------------------------------ the fixed logic (the port)

def _exit_within_bar(pos: Position, bar: Bar) -> None:
    """Close ``pos`` if its stop or take-profit is touched inside ``bar``.

    Fill model (honest, and deliberately NOT the phantom G6 fixes):
      * a stop that GAPS fills at the bar's OPEN on the wrong side, never at the stop price;
      * a take-profit is a limit order and fills AT the take-profit.
    If both levels are inside one bar the STOP is taken (the conservative, unfavourable assumption).
    """
    if pos.side == "buy":
        if bar.open <= pos.stop:                     # gap down through the stop
            pos.exit_price, pos.reason = bar.open, SL
        elif bar.low <= pos.stop:
            pos.exit_price, pos.reason = pos.stop, SL
        elif pos.take is not None and bar.high >= pos.take:
            pos.exit_price, pos.reason = pos.take, TP
    else:
        if bar.open >= pos.stop:                     # gap up through the stop
            pos.exit_price, pos.reason = bar.open, SL
        elif bar.high >= pos.stop:
            pos.exit_price, pos.reason = pos.stop, SL
        elif pos.take is not None and bar.low <= pos.take:
            pos.exit_price, pos.reason = pos.take, TP


def simulate(bars: Sequence[Bar], start_index: int, end_index: int,
             take_profit_atr_mult: Optional[float] = None,
             exit_on_gate_revert: bool = False,
             lots: float = FIXED_LOTS) -> List[Position]:
    """Port of the FIXED EA over ``bars[start_index..end_index]`` (inclusive), one position at a time.

    ``take_profit_atr_mult=None`` and ``exit_on_gate_revert=False`` reproduces the UNMODIFIED EA
    (stop only) — the baseline. The EA acts on the FIRST tick of a bar using the last CLOSED bar's
    reading, so the fill lands at that bar's OPEN and the reading is taken from the bar before it.
    """
    positions: List[Position] = []
    pos: Optional[Position] = None

    for k in range(max(start_index, 1), end_index + 1):
        d = k - 1                                   # the last CLOSED bar at the first tick of bar k
        r = reading(bars, d)

        if pos is None:
            if r is None:
                continue
            cur, _base, thr = r
            if cur <= thr:
                continue                            # volatility not expanding: the whole thesis
            body = bars[d].close - bars[d].open
            if body == 0.0:
                continue
            stop_dist = ATR_MULT * cur
            take_dist = (take_profit_atr_mult * cur) if take_profit_atr_mult is not None else None
            if stop_dist <= 0.0:
                continue
            decision_close = bars[d].close
            if body > 0.0:
                pos = Position("buy", lots, k, bars[k].time, bars[k].open,
                               stop=decision_close - stop_dist,
                               take=(decision_close + take_dist) if take_dist else None)
            else:
                pos = Position("sell", lots, k, bars[k].time, bars[k].open,
                               stop=decision_close + stop_dist,
                               take=(decision_close - take_dist) if take_dist else None)
            _exit_within_bar(pos, bars[k])          # the entry bar itself can resolve the trade
            if pos.realised:
                pos.exit_index, pos.exit_time = k, bars[k].time
                positions.append(pos)
                pos = None
            continue

        # --- in a position opened on an EARLIER bar -------------------------------------------
        if exit_on_gate_revert and r is not None and r[0] <= r[2]:
            # the expansion that justified the entry has ended: close on strategy logic
            pos.exit_price, pos.reason = bars[k].open, GATE_REVERT
            pos.exit_index, pos.exit_time = k, bars[k].time
            positions.append(pos)
            pos = None
            continue
        _exit_within_bar(pos, bars[k])
        if pos.realised:
            pos.exit_index, pos.exit_time = k, bars[k].time
            positions.append(pos)
            pos = None

    if pos is not None:                             # still open at the window end -> carried
        positions.append(pos)
    return positions


# ------------------------------------------------------------------------------ money

def pnl_usd(pos: Position) -> Optional[float]:
    """Realised P&L in USD for a closed trade. None when the trade was carried (never realised).

    GBPJPY P&L is denominated in JPY; it is expressed in USD with the archive-calibrated
    ``USDJPY_DIVISOR``. The value is a structural measurement at a FIXED lot size — not an account
    simulation. It is linear in the lot size and in 1/divisor, so the SIGN of the realised net (and
    of the net after cost) is invariant to both.
    """
    if pos.exit_price is None:
        return None
    sign = 1.0 if pos.side == "buy" else -1.0
    jpy = sign * (pos.exit_price - pos.entry_price) * pos.lots * CONTRACT_SIZE_GBP
    return jpy / USDJPY_DIVISOR


def cost_usd(pos: Position, bps: float = MEASURED_COST_BPS) -> float:
    """The programme's measured round-trip cost on the trade's traded notional, in USD."""
    notional_usd = pos.lots * CONTRACT_SIZE_GBP * pos.entry_price / USDJPY_DIVISOR
    return (bps / 10_000.0) * notional_usd


# ------------------------------------------------------------------------------ windows and stats

def window_years(lo: int, hi: int) -> List[int]:
    return list(range(lo, hi + 1))


def simulate_years(bars: Sequence[Bar], years: Sequence[int],
                   take_profit_atr_mult: Optional[float] = None,
                   exit_on_gate_revert: bool = False) -> List[Position]:
    """Simulate each calendar year SEPARATELY, as the archived per-year grid did.

    Each year is a fresh run: it warms up on the bars before it and force-stops at its own year end,
    so a position still open is CARRIED — reproducing the tester's boundary behaviour the defect was
    measured on. Bars are in server time; the year is the bar's UTC year.
    """
    import datetime as _dt
    by_year: Dict[int, List[int]] = {}
    for i, b in enumerate(bars):
        y = _dt.datetime.fromtimestamp(b.time, _dt.timezone.utc).year
        by_year.setdefault(y, []).append(i)

    out: List[Position] = []
    for y in years:
        idx = by_year.get(y)
        if not idx:
            continue
        first, last = idx[0], idx[-1]
        out.extend(simulate(bars, first, last,
                            take_profit_atr_mult=take_profit_atr_mult,
                            exit_on_gate_revert=exit_on_gate_revert))
    return out


def book_stats(positions: Sequence[Position], bars: Sequence[Bar]) -> Dict[str, Any]:
    """Per-year and pooled statistics on the REALISED book (carried positions are excluded)."""
    import datetime as _dt
    by_year: Dict[int, List[Position]] = {}
    for p in positions:
        y = _dt.datetime.fromtimestamp(p.entry_time, _dt.timezone.utc).year
        by_year.setdefault(y, []).append(p)

    per_year: Dict[int, Dict[str, Any]] = {}
    for y in sorted(by_year):
        ps = by_year[y]
        realised = [p for p in ps if p.realised]
        net = sum(pnl_usd(p) for p in realised)
        winners = [p for p in realised if (pnl_usd(p) or 0.0) > 0.0]
        per_year[y] = {
            "trades": len(ps),
            "realised_trades": len(realised),
            "carried": sum(1 for p in ps if p.carried),
            "realised_net_usd": net,
            "realised_winners": len(winners),
            "realised_losers": len(realised) - len(winners),
            "win_rate": (len(winners) / len(realised)) if realised else None,
            "profitable_realised": net > 0.0,
            "by_reason": _reason_counts(realised),
        }

    all_realised = [p for p in positions if p.realised]
    net = sum(pnl_usd(p) for p in all_realised)
    winners = [p for p in all_realised if (pnl_usd(p) or 0.0) > 0.0]
    return {
        "years": sorted(by_year),
        "n_years": len(by_year),
        "per_year": per_year,
        "trades": len(positions),
        "realised_trades": len(all_realised),
        "carried": sum(1 for p in positions if p.carried),
        "realised_net_usd": net,
        "realised_winners": len(winners),
        "realised_losers": len(all_realised) - len(winners),
        "win_rate": (len(winners) / len(all_realised)) if all_realised else None,
        "positive_years_realised": sum(1 for y in per_year if per_year[y]["profitable_realised"]),
        "by_reason": _reason_counts(all_realised),
        "concentration_realised": _concentration([pnl_usd(p) or 0.0 for p in winners]),
    }


def _reason_counts(realised: Sequence[Position]) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for p in realised:
        out[p.reason or "?"] = out.get(p.reason or "?", 0) + 1
    return out


def _concentration(pnls: Sequence[float]) -> Optional[float]:
    """Largest single winner's share of gross profit. None when there is no winner."""
    winners = [p for p in pnls if p > 0.0]
    if not winners:
        return None
    gross = sum(winners)
    return max(winners) / gross if gross > 0 else None


def cost_total(positions: Sequence[Position]) -> float:
    """The measured cost overlay on the REALISED book (a carried trade paid no exit cost)."""
    return sum(cost_usd(p) for p in positions if p.realised)


# ------------------------------------------------------------------------------ calibration

def archive_divisor() -> Optional[float]:
    """The JPY→USD divisor at which the ARCHIVE reconciles with the modelled JPY move.

    sum(modelled JPY move over the archive's realised trades) / sum(reported realised net).
    Measured, not assumed — ``USDJPY_DIVISOR`` is this number. None when the archive is absent.
    """
    try:
        from mql5bots.respec.vol_expansion import load_all_trades
        trades = [t for t in load_all_trades() if t.realised and t.exit_price is not None]
    except Exception:
        return None
    if not trades:
        return None
    jpy = sum((1.0 if t.side == "buy" else -1.0) * (t.exit_price - t.entry_price)
              * t.lots * CONTRACT_SIZE_GBP for t in trades)
    reported = sum(t.pnl for t in trades)
    if reported == 0.0:
        return None
    return jpy / reported


def archive_facts() -> Dict[str, Any]:
    """The defect, re-derived from the six archived Strategy Tester reports. ``None`` if absent."""
    try:
        from mql5bots.respec import vol_expansion as ve
        trades = ve.load_all_trades()
    except Exception:
        return {"available": False}
    if not trades:
        return {"available": False}
    realised = [t for t in trades if t.realised]
    realised_winners = [t for t in realised if t.pnl > 0.0]
    lot_counts: Dict[float, int] = {}
    for t in trades:
        lot_counts[round(t.lots, 4)] = lot_counts.get(round(t.lots, 4), 0) + 1
    modal_lots = max(lot_counts, key=lambda k: lot_counts[k]) if lot_counts else None
    per_year: Dict[str, Any] = {}
    for y in sorted({t.year for t in trades}):
        yy = [t for t in trades if t.year == y]
        rr = [t for t in yy if t.realised]
        per_year[str(y)] = {
            "trades": len(yy),
            "realised": len(rr),
            "realised_winners": sum(1 for t in rr if t.pnl > 0.0),
            "realised_net": sum(t.pnl for t in rr),
        }
    return {
        "available": True,
        "trades": len(trades),
        "realised_trades": len(realised),
        "realised_winners": len(realised_winners),
        "realised_losers": len(realised) - len(realised_winners),
        "realised_net": sum(t.pnl for t in realised),
        "reported_net": sum(t.pnl for t in trades),
        "carried": sum(1 for t in trades if t.carried),
        "exit_reasons_realised": _archive_reasons(realised),
        "modal_lots": modal_lots,
        "lot_counts": {str(k): v for k, v in sorted(lot_counts.items())},
        "per_year": per_year,
        "divisor_reconciling_archive": archive_divisor(),
    }


def _archive_reasons(realised: Sequence[Any]) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for t in realised:
        key = "boundary" if t.carried else (t.comment or "").split()[0] or "?"
        out[key] = out.get(key, 0) + 1
    return out


def calibration(bars: Optional[Sequence[Bar]] = None) -> Dict[str, Any]:
    """The port is only trusted because it REPRODUCES the defect on the unmodified logic.

    Two checks, both measured:
      1. the archive's realised book has ZERO winners (the signature);
      2. the PORT, with the profit exit disabled, also produces a realised book with ZERO winners.
    A port that manufactured a winner on the unmodified logic would be measuring itself.
    """
    bars = list(bars if bars is not None else load_bars())
    port = book_stats(simulate_years(bars, window_years(2019, 2024)), bars)
    arch = archive_facts()
    return {
        "archive": arch,
        "port_baseline": {
            "trades": port["trades"],
            "realised_trades": port["realised_trades"],
            "carried": port["carried"],
            "realised_winners": port["realised_winners"],
            "realised_net_usd": port["realised_net_usd"],
            "exit_reasons": port["by_reason"],
        },
        "defect_signature_reproduced": (
            port["realised_winners"] == 0
            and (not arch.get("available") or arch["realised_winners"] == 0)
        ),
        "lot_scale_note": (
            "the port is a signal/exit port at a FIXED lot size; its trade count differs from the "
            "tester's, and the defect signature (0 realised winners) is what it reproduces."
        ),
    }


# ------------------------------------------------------------------------------ the record

#: Frozen BEFORE the fixed book was read for the verdict. It describes the artifact that SHIPPED.
FROZEN_RULE = (
    "Add the missing PROFIT EXIT to Apex_VolExpansion, leaving the entry signal and the stop "
    "distance untouched: a take-profit at InpTakeProfitAtrMult x ATR — the MIRROR of the stop on "
    "the profit side at the SAME ATR multiple (1.5), a structural symmetry, not a fitted threshold. "
    "A realised win becomes POSSIBLE."
)
FROZEN_PARAMS: Dict[str, Any] = {
    "take_profit_atr_mult": TP_ATR_MULT,
    "exit_on_gate_revert": False,        # the signal exit is NOT shipped (measured and rejected)
    "lookback": LOOKBACK,
    "vol_window": VOL_WINDOW,
    "vol_gate_mult": VOL_GATE_MULT,
    "atr_mult": ATR_MULT,
    "cost_bps": MEASURED_COST_BPS,
    "lots": FIXED_LOTS,
    "usdjpy_divisor": USDJPY_DIVISOR,
}

#: The rule the interrupted run froze (take-profit AND signal exit). Kept ONLY so the record can
#: show the verdict is not a product of which freeze is chosen — both derive the same verdict.
FROZEN_RULE_WITH_SIGNAL_EXIT = (
    "take-profit at 1.5 x ATR AND close when the volatility expansion ends (ATR <= the EA's own "
    "gate threshold)"
)


def defect_attribution(baseline_positions: Sequence[Position]) -> Dict[str, Any]:
    """The measured defect the fix is motivated by — read off the UNMODIFIED realised book.

    ``separation`` carries the realised-book separation statistics. On the unmodified book there is
    no realised winner, so every AUC is None — NOT MEASURED, never 0.5. That refusal IS the
    motivation: a single-class (all-loss) realised book cannot be filtered into profitability.
    """
    realised = [p for p in baseline_positions if p.realised]
    reasons = _reason_counts(realised)
    winners = [p for p in realised if (pnl_usd(p) or 0.0) > 0.0]
    return {
        "separation": {
            "realised_trades": float(len(realised)),
            "realised_winners": float(len(winners)),
            "stop_out_share": (reasons.get(SL, 0) / len(realised)) if realised else None,
        },
        "defect": "no profit exit: every strategy-closed trade was a stop-out",
        "measured": {
            "realised_trades": len(realised),
            "realised_winners": len(winners),
            "exit_reasons": reasons,
        },
    }


def make_respec() -> ReSpec:
    return ReSpec(bot_id="Apex_VolExpansion", dev=DEV, test=TEST)


def _year(p: Position) -> int:
    import datetime as _dt
    return _dt.datetime.fromtimestamp(p.entry_time, _dt.timezone.utc).year


def evaluate() -> Dict[str, Any]:
    """Freeze the rule, measure the baseline (unmodified) and the fixed book, derive the verdict.

    Windows: DEV 2019-2022 (design), TEST 2023-2024 (evaluated once). The baseline is the UNMODIFIED
    bot on the SAME years — ``ReSpec.record_baseline_test`` is REQUIRED for a `fixed` verdict.
    """
    bars = load_bars()

    baseline = simulate_years(bars, window_years(2019, 2024))
    fixed = simulate_years(bars, window_years(2019, 2024),
                           take_profit_atr_mult=TP_ATR_MULT, exit_on_gate_revert=False)

    base_dev = [p for p in baseline if _year(p) in (2019, 2020, 2021, 2022)]
    base_test = [p for p in baseline if _year(p) in (2023, 2024)]
    fix_dev = [p for p in fixed if _year(p) in (2019, 2020, 2021, 2022)]
    fix_test = [p for p in fixed if _year(p) in (2023, 2024)]

    base_dev_stats = book_stats(base_dev, bars)
    base_test_stats = book_stats(base_test, bars)
    fix_dev_stats = book_stats(fix_dev, bars)
    fix_test_stats = book_stats(fix_test, bars)

    fix_dev_cost = cost_total(fix_dev)
    fix_test_cost = cost_total(fix_test)
    fix_dev_net = fix_dev_stats["realised_net_usd"] - fix_dev_cost
    fix_test_net = fix_test_stats["realised_net_usd"] - fix_test_cost

    respec = make_respec()
    respec.pre_register(FROZEN_RULE, FROZEN_PARAMS,
                        attribution=defect_attribution(baseline))
    respec.record_dev(total_return=fix_dev_net, sharpe=None, gate_passed=False)

    need_pos = max(1, int(round(fix_test_stats["n_years"] * 4.0 / 6.0)))
    gate = (fix_test_stats["positive_years_realised"] >= need_pos
            and fix_test_stats["concentration_realised"] is not None
            and fix_test_stats["concentration_realised"] < 1.0
            and fix_test_net > 0.0)
    respec.record_test(total_return=fix_test_net, sharpe=None, gate_passed=gate)
    # the UNMODIFIED bot on the SAME test window — required to claim `fixed`
    respec.record_baseline_test(total_return=base_test_stats["realised_net_usd"],
                                sharpe=None, gate_passed=False)

    # --- the alternative freeze (the interrupted run's rule), so the record shows invariance ---
    alt = make_respec()
    alt.pre_register(FROZEN_RULE_WITH_SIGNAL_EXIT, FROZEN_PARAMS,
                     attribution=defect_attribution(baseline))
    alt_pos = simulate_years(bars, window_years(2019, 2024),
                             take_profit_atr_mult=TP_ATR_MULT, exit_on_gate_revert=True)
    alt_test = [p for p in alt_pos if _year(p) in (2023, 2024)]
    alt_test_stats = book_stats(alt_test, bars)
    alt_test_net = alt_test_stats["realised_net_usd"] - cost_total(alt_test)
    alt_gate = (alt_test_stats["positive_years_realised"] >= need_pos
                and alt_test_stats["concentration_realised"] is not None
                and alt_test_stats["concentration_realised"] < 1.0
                and alt_test_net > 0.0)
    alt.record_test(total_return=alt_test_net, sharpe=None, gate_passed=alt_gate)
    alt.record_baseline_test(total_return=base_test_stats["realised_net_usd"],
                             sharpe=None, gate_passed=False)

    return {
        "respec": respec,
        "verdict": respec.verdict(),
        "defect_fixed": fix_test_stats["realised_winners"] > 0,
        "attribution": defect_attribution(baseline),
        "baseline_all": book_stats(baseline, bars),
        "fixed_all": book_stats(fixed, bars),
        "baseline_dev": base_dev_stats,
        "baseline_test": base_test_stats,
        "fixed_dev": fix_dev_stats,
        "fixed_test": fix_test_stats,
        "fixed_dev_cost_usd": fix_dev_cost,
        "fixed_test_cost_usd": fix_test_cost,
        "fixed_dev_net_after_cost": fix_dev_net,
        "fixed_test_net_after_cost": fix_test_net,
        "need_positive_years": need_pos,
        "gate_passed": gate,
        "n_bars": len(bars),
        "alternative_freeze": {
            "rule": FROZEN_RULE_WITH_SIGNAL_EXIT,
            "test_net_after_cost": alt_test_net,
            "test_realised_winners": alt_test_stats["realised_winners"],
            "gate_passed": alt_gate,
            "verdict": alt.verdict(),
        },
    }


# ------------------------------------------------------------------------------ variants (diagnostic)

#: Every exit measured SEPARATELY, so it is possible to say which lever did what. The entry signal
#: and the stop are identical in all four; only the exit differs. "shipped" is the take-profit.
VARIANTS: Dict[str, Tuple[Optional[float], bool]] = {
    "stop_only (baseline)": (None, False),
    "take_profit (SHIPPED)": (TP_ATR_MULT, False),
    "signal_exit (rejected)": (None, True),
    "both (rejected)": (TP_ATR_MULT, True),
}


def variant_table(bars: Optional[Sequence[Bar]] = None) -> Dict[str, Any]:
    bars = list(bars if bars is not None else load_bars())
    years = window_years(2019, 2024)
    out: Dict[str, Any] = {}
    for name, (tp, rev) in VARIANTS.items():
        pos = simulate_years(bars, years, take_profit_atr_mult=tp, exit_on_gate_revert=rev)
        s = book_stats(pos, bars)
        cost = cost_total(pos)
        # the same variant restricted to the TEST window, so the gate is visible per variant
        test = [p for p in pos if _year(p) in (2023, 2024)]
        ts = book_stats(test, bars)
        tcost = cost_total(test)
        out[name] = {
            "trades": s["trades"],
            "realised_trades": s["realised_trades"],
            "carried": s["carried"],
            "realised_winners": s["realised_winners"],
            "win_rate": s["win_rate"],
            "realised_net_usd": s["realised_net_usd"],
            "cost_usd": cost,
            "net_after_cost_usd": s["realised_net_usd"] - cost,
            "positive_years_realised": s["positive_years_realised"],
            "n_years": s["n_years"],
            "exit_reasons": s["by_reason"],
            "test_realised_winners": ts["realised_winners"],
            "test_net_after_cost_usd": ts["realised_net_usd"] - tcost,
            "test_positive_years": ts["positive_years_realised"],
            "test_n_years": ts["n_years"],
        }
    return out


# ------------------------------------------------------------------------------ the record artifact

_HERE = os.path.dirname(os.path.abspath(__file__))
RECORD_JSON = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(_HERE))),
                           "out", "wave_fix2", "G3.json")

DISCLOSURE = (
    "no window in this programme is virgin. Both DEV (2019-2022) and TEST (2023-2024) have been "
    "read by earlier waves, and the take-profit multiple (1.5) is the EA's own declared STOP "
    "multiple rather than a value chosen on a window. The protocol is a discipline — freeze the "
    "rule before reading the test window — it is NOT a claim of uncontaminated out-of-sample data. "
    "The unmodified bot's result on the SAME test window is recorded as the baseline."
)

MQL5_COMPILE_NOTE = (
    "bash ~/knowledge/mt5-install/compile_mql5.sh mql5/Apex_VolExpansion.mq5 -> "
    "'Result: 0 errors, 0 warnings'"
)


def run_protocol(bars: Optional[Sequence[Bar]] = None, write: bool = False) -> Dict[str, Any]:
    """The whole G3 protocol: calibrate, freeze, measure the shipped fix, derive the verdict, record."""
    bars = list(bars if bars is not None else load_bars())
    out = evaluate()
    variants = variant_table(bars)
    cal = calibration(bars)
    arch = cal["archive"]

    shipped = variants["take_profit (SHIPPED)"]
    record: Dict[str, Any] = {
        "unit": "G3",
        "bot_id": "Apex_VolExpansion",
        "kind": "fx-logic",
        "defect": (
            "Apex_VolExpansion carried ONLY a stop and no take-profit, so the only way a position "
            "could leave the book on strategy logic was a stop-out: all 102 realised trades were "
            "stop-outs and no realised win was possible."
        ),
        "defect_measured_archive": arch,
        "defect_measured_port_baseline": cal["port_baseline"],
        "defect_signature_reproduced": cal["defect_signature_reproduced"],
        "fix": (
            "a take-profit at InpTakeProfitAtrMult x ATR — the MIRROR of the stop on the profit side "
            "at the same declared ATR multiple (1.5), a structural symmetry. The entry signal and "
            "the stop distance are untouched. SHIPPED as InpTakeProfitAtrMult + SendEntry's req.tp."
        ),
        "not_shipped": (
            "a signal-based exit (close when the volatility expansion ends) was implemented in the "
            "interrupted run and measured here as a SEPARATE lever; it is NOT in the shipped EA "
            "(removed in the repair). It is measured and rejected, not hidden."
        ),
        "boundary_flatten_not_delivered": (
            "a close-before-window-boundary flatten is NOT delivered: the fleet's static gate permits "
            "exactly ONE OrderSend call site and a FlattenAll helper needs a second, and routing a "
            "CLOSE through the entry-only SendEntry would be unsound."
        ),
        "rule": FROZEN_RULE,
        "params": dict(FROZEN_PARAMS),
        "pre_registered": True,
        "dev_window": list(DEV),
        "test_window": list(TEST),
        "measurement_path": (
            "faithful Python port of the fixed EA's signal+exit structure over the real GBPJPY H1 "
            "bars the tester ran on (data/gbpjpy_h1_bars.csv, %d bars, server time). NOT a Strategy "
            "Tester run and not presented as one." % len(bars)
        ),
        "n_bars": len(bars),
        "calibration": {
            "archive_realised_winners": arch.get("realised_winners"),
            "port_baseline_realised_winners": cal["port_baseline"]["realised_winners"],
            "defect_signature_reproduced": cal["defect_signature_reproduced"],
            "usdjpy_divisor_measured": USDJPY_DIVISOR,
            "usdjpy_divisor_rederived": arch.get("divisor_reconciling_archive"),
            "fixed_lots_measured": FIXED_LOTS,
            "modal_lots_archive": arch.get("modal_lots"),
        },
        "variants": variants,
        "baseline_unmodified": {
            "all": out["baseline_all"],
            "dev": out["baseline_dev"],
            "test": out["baseline_test"],
        },
        "fixed": {
            "all": out["fixed_all"],
            "dev": out["fixed_dev"],
            "test": out["fixed_test"],
        },
        "dev_cost_usd": out["fixed_dev_cost_usd"],
        "test_cost_usd": out["fixed_test_cost_usd"],
        "dev_result": {"total_return": out["fixed_dev_net_after_cost"], "sharpe": None,
                       "gate_passed": False},
        "test_result": {"total_return": out["fixed_test_net_after_cost"], "sharpe": None,
                        "gate_passed": out["gate_passed"]},
        "baseline_test_result": {"total_return": out["baseline_test"]["realised_net_usd"],
                                 "sharpe": None, "gate_passed": False},
        "need_positive_years": out["need_positive_years"],
        "gate_passed": out["gate_passed"],
        "realised_win_now_possible": shipped["realised_winners"] > 0 if shipped else None,
        "shipped_variant": shipped,
        "defect_fixed": bool(out["defect_fixed"]),
        "alternative_freeze": out["alternative_freeze"],
        "verdict": out["verdict"],
        "verdict_is_invariant_to_freeze": (
            out["verdict"] == out["alternative_freeze"]["verdict"]
        ),
        "disclosure": DISCLOSURE,
        "mql5_compile": MQL5_COMPILE_NOTE,
        "owner_files": [
            "mql5/Apex_VolExpansion.mq5",
            "src/mql5bots/respec/g3_vol_expansion.py",
            "docs/FIX2_Apex_VolExpansion.md",
            "tests/test_fix2_vol_expansion.py",
            "out/wave_fix2/G3.json",
        ],
    }
    if write:
        import json
        os.makedirs(os.path.dirname(RECORD_JSON), exist_ok=True)
        with open(RECORD_JSON, "w", encoding="utf-8") as fh:
            json.dump(record, fh, indent=2, sort_keys=True, default=float)
            fh.write("\n")
    return record


# ------------------------------------------------------------------------------ reporting

def _fmt(v: Optional[float], spec: str = "%.2f") -> str:
    return "NOT MEASURED" if v is None else (spec % v)


def _print_stats(label: str, s: Dict[str, Any], cost: Optional[float] = None) -> None:
    print("\n%s" % label)
    print("  trades=%d realised=%d carried=%d  winners=%d losers=%d  win_rate=%s"
          % (s["trades"], s["realised_trades"], s["carried"], s["realised_winners"],
             s["realised_losers"], _fmt(s["win_rate"], "%.4f")))
    for y in s["years"]:
        p = s["per_year"][y]
        print("    %d trades=%2d realised=%2d carried=%d winners=%2d net=%9.2f reasons=%s"
              % (y, p["trades"], p["realised_trades"], p["carried"], p["realised_winners"],
                 p["realised_net_usd"], p["by_reason"]))
    print("  realised_net=%s  exit_reasons=%s" % (_fmt(s["realised_net_usd"]), s["by_reason"]))
    if cost is not None:
        print("  cost@%.1fbps=%s  net_after_cost=%s"
              % (MEASURED_COST_BPS, _fmt(cost), _fmt(s["realised_net_usd"] - cost)))
    print("  positive_years=%d/%d  concentration(realised)=%s"
          % (s["positive_years_realised"], s["n_years"], _fmt(s["concentration_realised"], "%.4f")))


def main(argv: Optional[Sequence[str]] = None) -> int:
    import json
    rec = run_protocol(write=True)   # main() IS the recording call; the library default does not record
    arch = rec["defect_measured_archive"]
    print("=" * 96)
    print("G3 — Apex_VolExpansion (GBPJPY H1): the missing profit exit, re-measured")
    print("PORT over %d real H1 bars — NOT a Strategy Tester run" % rec["n_bars"])
    print("=" * 96)

    print("\nCALIBRATION — the port is trusted only because it reproduces the DEFECT")
    print("  archive: trades=%s realised=%s WRINNERS=%s realised_net=%s reasons=%s"
          % (arch.get("trades"), arch.get("realised_trades"), arch.get("realised_winners"),
             _fmt(arch.get("realised_net")), arch.get("exit_reasons_realised")))
    pb = rec["defect_measured_port_baseline"]
    print("  port(baseline): trades=%d realised=%d WINNERS=%d realised_net=%s reasons=%s"
          % (pb["trades"], pb["realised_trades"], pb["realised_winners"],
             _fmt(pb["realised_net_usd"]), pb["exit_reasons"]))
    print("  defect signature reproduced = %s" % rec["defect_signature_reproduced"])
    print("  measured divisor (JPY/USD) = %.4f   modal archive lots = %s   fixed lots = %.2f"
          % (USDJPY_DIVISOR, arch.get("modal_lots"), FIXED_LOTS))

    print("\nVARIANT TABLE — each exit measured SEPARATELY (same entry, same stop)")
    print("  %-24s %7s %8s %8s %8s %10s %11s %7s" %
          ("variant", "trades", "realised", "winners", "winrate", "net$", "net-cost$", "+yrs"))
    for name, v in rec["variants"].items():
        print("  %-24s %7d %8d %8d %8s %10.2f %11.2f %4d/%d" %
              (name, v["trades"], v["realised_trades"], v["realised_winners"],
               _fmt(v["win_rate"], "%.3f"), v["realised_net_usd"], v["net_after_cost_usd"],
               v["positive_years_realised"], v["n_years"]))
        print("  %-24s reasons=%s" % ("", v["exit_reasons"]))

    print("\n" + "-" * 96)
    print("FROZEN RULE (pre-registered from the MEASURED DEFECT — the rule that SHIPPED):")
    print("  " + rec["rule"])
    print("  params: %s" % json.dumps(rec["params"], sort_keys=True))

    _print_stats("BASELINE (UNMODIFIED, stop only) — all 2019-2024",
                 rec["baseline_unmodified"]["all"])
    _print_stats("FIXED (stop + take-profit) — all 2019-2024", rec["fixed"]["all"])
    _print_stats("BASELINE — DEV 2019-2022", rec["baseline_unmodified"]["dev"])
    _print_stats("FIXED — DEV 2019-2022", rec["fixed"]["dev"], rec["dev_cost_usd"])
    _print_stats("BASELINE — TEST 2023-2024", rec["baseline_unmodified"]["test"])
    _print_stats("FIXED — TEST 2023-2024", rec["fixed"]["test"], rec["test_cost_usd"])

    print("\nGATE (TEST): need >= %d of %d years positive, concentration < 1.0, net_after_cost > 0"
          % (rec["need_positive_years"], rec["fixed"]["test"]["n_years"]))
    print("  gate_passed = %s" % rec["gate_passed"])
    print("  ReSpec.verdict() = %s" % rec["verdict"])
    print("  alternative freeze verdict = %s (freeze-invariant = %s)"
          % (rec["alternative_freeze"]["verdict"], rec["verdict_is_invariant_to_freeze"]))
    print("  REALISED WIN NOW POSSIBLE = %s (shipped variant realised winners = %s vs baseline 0)"
          % (rec["realised_win_now_possible"], rec["shipped_variant"]["realised_winners"]))
    print("  record written to %s" % RECORD_JSON)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
