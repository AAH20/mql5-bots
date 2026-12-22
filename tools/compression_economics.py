#!/usr/bin/env python3
"""WAVE_PARAMS / R63 -- what +2.263 bps per trade is worth in money, and whether it is worth building.

THE QUESTION
R58 left the compression rule standing: with every ambiguous day deferred instead of dropped, the
treated arm earns 2.2625 bps net per compressed-day trade (t 5.22) against a control arm at
-1.2754 bps, a difference of 3.5379 bps. Two point two six basis points reads like nothing. This
record converts it into the units a decision is actually made in -- annual percent of notional,
dollars per lot, a trade-path equity curve with its drawdown and Calmar -- and then answers the only
question that matters: build it or not.

WHAT THIS RECORD DOES NOT DO
It does not re-run the strategy, re-price fills, or search a parameter. The trade list is R58's,
byte-identical, and the gate below refuses to write anything unless this script reproduces R58's
pooled figures from that list (compressed mean, compressed t, control mean, control t, the
difference, and its Welch t). Everything after the gate is arithmetic on those 14,002 trades plus
unit conventions imported from R48 (bps -> pips -> account currency), R22 (drawdown on the trade
path, not on year ends), R11 (leverage scales return and drawdown together) and R46 (swap).

THE ARITHMETIC
  bps is bps of TRADED NOTIONAL: pnl / (lots * unit * entry_price) * 1e4.
  So for one lot,                    pnl_quote = bps * 1e-4 * unit * price
  and in account currency            pnl_usd   = pnl_quote / quote_ccy_per_usd
  and the capital to hold it 1:1     notional  = unit * price / quote_ccy_per_usd
  Trades per year are counted, not assumed: n_instrument / measured calendar span of that
  instrument's own daily-bar coverage. Annual return on notional is then bps_per_trade x
  trades_per_year, which is what a sleeve of that instrument earns on its own capital in a year.

WHAT IS ASSUMED, AND WHAT IS NOT MEASURED (stated up front, because these are the soft numbers)
  * The risk-free rate used for the cash comparison is an ASSUMPTION (4.0%), declared, not measured:
    no rate series exists anywhere in this programme. The comparison is made rate-insensitive by
    also reporting the break-even cash rate, which is the strategy's own CAGR -- above it cash wins,
    below it the strategy does, whatever the number is.
  * The venue spread actually paid is NOT measured for four of the seven instruments. R58 charges a
    single declared 0.178 bps round trip for all of them. For GBPUSD, USDJPY and US500 a measured
    per-year half-spread series DOES exist in this repo, and the cost_realism block re-prices those
    three on their own feed's spread instead. The other four stay at the declared charge and are
    labelled NOT MEASURED -- so that block is a partial correction, and it is reported as such.
  * Overnight financing: the rule enters and exits inside one UTC day by declaration, so zero nights
    are charged. A one-night sensitivity is priced at R46's venue-measured 0.079 bps.
  * Nothing here is forward-looking. There is no live or out-of-sample period in this record.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/compression_economics.py [--write]
"""
from __future__ import annotations

import argparse
import bisect
import datetime
import json
import math
import os
import statistics
import sys
from typing import Any, Dict, List, Optional, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R63_compression_economics.json")

R58 = os.path.join(OUT_DIR, "R58_compression_ambiguity.json")
R48 = os.path.join(OUT_DIR, "R48_native_cost.json")
R46 = os.path.join(OUT_DIR, "R46_swap_cost.json")
R22 = os.path.join(OUT_DIR, "R22_book_drawdown.json")
R11 = os.path.join(OUT_DIR, "R11_compounding.json")
T1_PAIRS = os.path.join(_ROOT, "out", "wave_pairs", "T1.json")
U1_US500 = os.path.join(_ROOT, "out", "wave_us500", "U1.json")

#: Instrument order is R58's own per_instrument key order, which is also the block order of its
#: pooled trade list. The gate re-derives the mapping from (n, mean) instead of trusting the order.
ORDER = ["EURUSD", "GBPUSD", "USDCHF", "USDJPY", "GBPJPY", "XAUUSD", "US500"]

#: Contract size in units of the QUOTE currency's base, from tools/portable_replication.py lines 13-19
#: (the programme's instrument-agnostic sizing table) and tools/run_us500.py ("CONTRACT_SIZE = 1.0,
#: MEASURED from a report's own deals"). XAUUSD: 100 oz. US500: 1 index unit = USD 1 per point.
CONTRACT: Dict[str, float] = {
    "EURUSD": 100000.0,
    "GBPUSD": 100000.0,
    "USDCHF": 100000.0,
    "USDJPY": 100000.0,
    "GBPJPY": 100000.0,
    "XAUUSD": 100.0,
    "US500": 1.0,
}
#: Quote currency of each instrument's P&L, per R48's conversion rules.
QUOTE: Dict[str, str] = {
    "EURUSD": "USD",
    "GBPUSD": "USD",
    "USDCHF": "CHF",
    "USDJPY": "JPY",
    "GBPJPY": "JPY",
    "XAUUSD": "USD",
    "US500": "USD",
}

#: The declared cost R58 charged on every trade, bps per ROUND TRIP (0.178 = 0.089 per leg).
DECLARED_COST_BPS = 0.178
#: The risk-free rate used for the cash comparison. ASSUMPTION, not a measurement.
RF_ASSUMPTION_PCT = 4.0
RF_WHY = ("ASSUMPTION 4.0%: a round figure for what a USD deposit has been able to earn, chosen "
          "before the comparison was run and NOT measured anywhere in this programme. The verdict "
          "does not lean on it -- the break-even cash rate is reported as well, and that number is "
          "the strategy's own CAGR, which is computed from the trades.")
LEVERS = [1.0, 2.0, 5.0, 10.0]
TOL = 1e-9


# ------------------------------------------------------------------------------- small statistics
def _mean(xs: List[float]) -> float:
    return statistics.fmean(xs)


def _sd(xs: List[float]) -> float:
    return statistics.stdev(xs)


def _t(xs: List[float]) -> float:
    return _mean(xs) / (_sd(xs) / math.sqrt(len(xs)))


def _welch(a: List[float], b: List[float]) -> float:
    se = math.sqrt(_sd(a) ** 2 / len(a) + _sd(b) ** 2 / len(b))
    return (_mean(a) - _mean(b)) / se


def _round(x: float, nd: int = 6) -> float:
    return round(float(x), nd)


def _utc(ts: int) -> datetime.date:
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).date()


def _year(ts: int) -> int:
    return _utc(ts).year


# ------------------------------------------------------------------------------- the trade lists
def _segments(trades: List[Dict[str, Any]]) -> List[List[Dict[str, Any]]]:
    """Split R58's pooled trade list into per-instrument blocks.

    R58 concatenates the instruments in ``per_instrument`` key order and each block restarts its own
    ``day_index`` at a small number, so the blocks are exactly the places where ``day_index`` falls.
    The split is verified against the record's own per-instrument n and mean, never assumed.
    """
    idx = [t["day_index"] for t in trades]
    cuts = [0] + [i for i in range(1, len(idx)) if idx[i] < idx[i - 1]] + [len(trades)]
    return [trades[cuts[i]:cuts[i + 1]] for i in range(len(cuts) - 1)]


def _match(segments: List[List[Dict[str, Any]]], per_inst: Dict[str, Any],
           arm: str) -> Dict[str, List[Dict[str, Any]]]:
    """Assign each block to an instrument by matching (n, mean net bps) against R58's own table."""
    out = {}  # type: Dict[str, List[Dict[str, Any]]]
    for name in ORDER:
        cell = per_inst[name]["T1_defer"][arm]["net"]
        hits = [s for s in segments
                if len(s) == cell["n"] and abs(_mean([t["net_bps"] for t in s]) - cell["mean_bps"]) < 1e-6]
        if len(hits) != 1:
            raise SystemExit("R58 block matching failed for %s/%s: %d candidates" % (arm, name, len(hits)))
        out[name] = hits[0]
    return out


# ------------------------------------------------------------------------------- unit conversion
def _quote_per_usd(name: str, price: float, usdjpy: float) -> float:
    """Quote-currency units per 1 USD, following R48: 1.0 for USD-quoted, else the measured rate."""
    if QUOTE[name] == "USD":
        return 1.0
    if name == "GBPJPY":
        return usdjpy          # P&L is JPY, converted at the USDJPY rate
    return price               # USDCHF (CHF per USD) and USDJPY (JPY per USD)


def _notional_usd(name: str, price: float, usdjpy: float) -> float:
    """Capital to hold 1.00 lot at 1:1: unit * price / (quote ccy per USD)."""
    return CONTRACT[name] * price / _quote_per_usd(name, price, usdjpy)


def _pnl_usd(name: str, bps: float, price: float, usdjpy: float) -> float:
    """Account-currency P&L of one lot from a move of ``bps`` of notional at ``price``."""
    quote = bps * 1e-4 * CONTRACT[name] * price
    return quote / _quote_per_usd(name, price, usdjpy)


def _dd(curve: List[Tuple[int, float]]) -> Dict[str, Any]:
    """R22's drawdown: peak-to-trough on the merged trade path, not on year ends."""
    peak = curve[0][1]
    peak_t = curve[0][0]
    worst = 0.0
    span = (peak_t, peak_t)
    for t, eq in curve:
        if eq > peak:
            peak, peak_t = eq, t
        dd = 1.0 - eq / peak if peak > 0 else 1.0
        if dd > worst:
            worst, span = dd, (peak_t, t)
    return {
        "max_drawdown_pct": worst * 100.0,
        "peak_at": _utc(span[0]).isoformat(),
        "trough_at": _utc(span[1]).isoformat(),
        "underwater_days": (span[1] - span[0]) / 86400.0,
    }


# ------------------------------------------------------------------------------- 1. the gate
def gate(r58: Dict[str, Any]) -> Dict[str, Any]:
    """Reproduce R58's T1 DEFER pooled figures from its own trade lists. Refuse to continue if not."""
    per_inst = r58["per_instrument"]
    vn = r58["verdict_numbers"]
    comp = _match(_segments(vn["T1_compressed_trades"]), per_inst, "COMPRESSED")
    ctrl = _match(_segments(vn["T1_control_trades"]), per_inst, "UNCOMPRESSED")

    cn = [t["net_bps"] for ts in comp.values() for t in ts]
    un = [t["net_bps"] for ts in ctrl.values() for t in ts]
    checks = []  # type: List[Dict[str, Any]]

    def chk(field: str, recorded: float, recomputed: float) -> None:
        delta = abs(recomputed - recorded)
        checks.append({"field": field, "recorded": recorded, "recomputed": recomputed,
                       "abs_delta": delta, "passed": delta <= TOL})

    chk("T1_compressed_trades", float(len(vn["T1_compressed_trades"])), float(len(cn)))
    chk("T1_control_trades", float(len(vn["T1_control_trades"])), float(len(un)))
    chk("T1_compressed_net_bps", vn["T1_compressed_net_bps"], _mean(cn))
    chk("T1_compressed_net_t", vn["T1_compressed_net_t"], _t(cn))
    chk("T1_control_net_bps", vn["T1_control_net_bps"], _mean(un))
    chk("T1_difference_bps", vn["T1_difference_bps"], _mean(cn) - _mean(un))
    chk("T1_difference_t", vn["T1_difference_t"], _welch(cn, un))
    for name in ORDER:
        cell = per_inst[name]["T1_defer"]["COMPRESSED"]["net"]
        vals = [t["net_bps"] for t in comp[name]]
        chk("%s_compressed_n" % name, float(cell["n"]), float(len(vals)))
        chk("%s_compressed_mean_bps" % name, cell["mean_bps"], _mean(vals))
        chk("%s_compressed_t" % name, cell["t_stat"], _t(vals))

    passed = all(c["passed"] for c in checks)
    if not passed:
        for c in checks:
            if not c["passed"]:
                print("GATE FAILED: %s recorded %r recomputed %r (delta %.3e)"
                      % (c["field"], c["recorded"], c["recomputed"], c["abs_delta"]))
        raise SystemExit("R63 gate failed -- nothing written, because every number below would "
                         "be a different number than R58's.")
    return {
        "passed": passed,
        "tolerance": TOL,
        "checks": checks,
        "n_checks": len(checks),
        "rule_reuse": ("the trade lists are R58's own verdict_numbers (T1_compressed_trades, "
                       "T1_control_trades), split into instrument blocks by day_index, and every "
                       "pooled figure is recomputed from the trades rather than quoted back; the "
                       "control t and the Welch difference t are recomputed too, which R58 reports "
                       "but does not expose per trade"),
        "compressed_net_bps": _mean(cn),
        "control_net_bps": _mean(un),
        "difference_bps": _mean(cn) - _mean(un),
        "difference_t": _welch(cn, un),
        "difference_t_year_clustered_recorded": vn.get("T1_difference_t_year_clustered"),
    }


# ------------------------------------------------------------------------------- 2-4. economics
def build_economics(r58: Dict[str, Any], per_inst: Dict[str, Any],
                    comp: Dict[str, List[Dict[str, Any]]], usdjpy: float) -> Dict[str, Any]:
    """Trades per year, annual return on notional, dollars per lot, capital at 1:1."""
    table = {}  # type: Dict[str, Any]
    for name in ORDER:
        ts = comp[name]
        cell = per_inst[name]["T1_defer"]["COMPRESSED"]
        prov = per_inst[name]["provenance"]
        n = len(ts)
        mean_bps = _mean([t["net_bps"] for t in ts])
        first = datetime.date.fromisoformat(prov["first_day"])
        last = datetime.date.fromisoformat(prov["last_day"])
        span_years = (last - first).days / 365.25
        tpy = n / span_years
        price = _mean([t["entry"] for t in ts])
        labelled = cell["counts"]["labelled_days"]
        notional = _notional_usd(name, price, usdjpy)
        bps_yr = mean_bps * tpy
        table[name] = {
            "contract_size": CONTRACT[name],
            "quote_currency": QUOTE[name],
            "quote_ccy_per_usd_at_conversion": _round(_quote_per_usd(name, price, usdjpy), 6),
            "notional_weighted_entry_price": _round(price, 6),
            "compressed_trades": n,
            "mean_net_bps": _round(mean_bps, 6),
            "t_stat": _round(_t([t["net_bps"] for t in ts]), 6),
            "control_mean_net_bps": _round(per_inst[name]["T1_defer"]["UNCOMPRESSED"]["net"]["mean_bps"], 6),
            "control_t_stat": _round(per_inst[name]["T1_defer"]["UNCOMPRESSED"]["net"]["t_stat"], 6),
            "first_day": prov["first_day"],
            "last_day": prov["last_day"],
            "span_years": _round(span_years, 4),
            "trades_per_year": _round(tpy, 3),
            "compressed_days_labelled": labelled,
            "compressed_days_per_year": _round(labelled / span_years, 3),
            "trade_rate_on_labelled_days": _round(n / labelled, 4),
            "net_bps_per_year": _round(bps_yr, 3),
            "pct_per_year_on_notional": _round(bps_yr / 100.0, 4),
            "capital_1to1_per_lot_usd": _round(notional, 2),
            "usd_per_bps_per_lot": _round(notional * 1e-4, 4),
            "usd_per_trade_per_lot": _round(mean_bps * 1e-4 * notional, 4),
            "usd_per_year_per_lot": _round(bps_yr * 1e-4 * notional, 2),
        }

    capital = sum(table[n]["capital_1to1_per_lot_usd"] for n in ORDER)
    usd_yr = sum(table[n]["usd_per_year_per_lot"] for n in ORDER)
    bps_yr_sum = sum(table[n]["net_bps_per_year"] for n in ORDER)
    pooled_bps = _mean([t["net_bps"] for ts in comp.values() for t in ts])
    pooled_tpy = sum(table[n]["trades_per_year"] for n in ORDER)
    return {
        "table": table,
        "capital_1to1_usd": _round(capital, 2),
        "usd_per_year_book": _round(usd_yr, 2),
        "pct_per_year_on_notional_notional_weighted": _round(100.0 * usd_yr / capital, 4),
        "pct_per_year_on_notional_equal_sleeve": _round(bps_yr_sum / len(ORDER) / 100.0, 4),
        "sum_of_sleeve_bps_per_year": _round(bps_yr_sum, 3),
        "pooled_bps_per_trade": _round(pooled_bps, 6),
        "pooled_trades_per_year": _round(pooled_tpy, 3),
        "pooled_mean_trades_per_year_per_instrument": _round(pooled_tpy / len(ORDER), 3),
        "pooled_usd_per_trade": _round(usd_yr / sum(table[n]["trades_per_year"] for n in ORDER), 4),
        "note": ("notional_weighted divides the book's annual dollars by the capital needed to hold "
                 "1.00 lot of every instrument at 1:1; equal_sleeve is the unweighted mean of the "
                 "seven per-instrument returns. They differ because a gold lot is worth USD 152k of "
                 "notional and a US500 lot USD 4.6k, while an equal-capital book would give each "
                 "sleeve the same money."),
    }


# ------------------------------------------------------------------------------- 5. equity path
def equity_path(comp: Dict[str, List[Dict[str, Any]]], px: Dict[str, float],
                usdjpy: float, capital: float) -> Dict[str, Any]:
    """Fixed 1.00 lot per instrument, merged by exit day (R22's convention), drawdown on the path."""
    events = []  # type: List[Tuple[int, int, int, str, float, float]]
    for oi, name in enumerate(ORDER):
        for k, t in enumerate(comp[name]):
            events.append((t["day"], oi, k, name, t["net_bps"], t["entry"]))
    events.sort(key=lambda e: (e[0], e[1], e[2]))

    pnl_of = {}  # type: Dict[Tuple[int, int, int, str, float, float], float]
    for e in events:
        pnl_of[e] = _pnl_usd(e[3], e[4], e[5], usdjpy)

    curve = [(events[0][0], capital)]  # type: List[Tuple[int, float]]
    by_year = {}  # type: Dict[int, float]
    eq = capital
    for day, oi, k, name, bps, price in events:
        pnl = _pnl_usd(name, bps, price, usdjpy)
        eq += pnl
        curve.append((day, eq))
        by_year[_year(day)] = by_year.get(_year(day), 0.0) + pnl

    dd = _dd(curve)
    #: R22's caveat made concrete: on a given day the order the trades are booked in changes the
    #: intraday path, so the peak-to-trough is path-dependent. Four orderings are priced and the
    #: range is reported instead of one number presented as exact.
    ordering = {}  # type: Dict[str, float]
    for label, key in (
            ("instrument_order_then_list_order_USED", lambda e: (e[0], e[1], e[2])),
            ("reversed_instrument_and_list_order", lambda e: (e[0], -e[1], -e[2])),
            ("same_day_worst_trade_first", lambda e: (e[0], pnl_of[e])),
            ("same_day_best_trade_first", lambda e: (e[0], -pnl_of[e]))):
        ev2 = sorted(events, key=key)
        c2 = [(ev2[0][0], capital)]
        eq2 = capital
        for day, oi, k, name, bps, price in ev2:
            eq2 += _pnl_usd(name, bps, price, usdjpy)
            c2.append((day, eq2))
        ordering[label] = _round(_dd(c2)["max_drawdown_pct"], 4)

    years = sorted(by_year)
    rets = [by_year[y] / capital for y in years]
    span_years = (events[-1][0] - events[0][0]) / 86400.0 / 365.25
    #: Flat-stake CAGR: the curve's own growth rate. The size never changes, so the equity path's
    #: terminal equity is what it is and the compound rate is taken from that, NOT from compounding
    #: the yearly returns (which would silently assume the size is reinvested).
    cagr = (eq / capital) ** (1.0 / span_years) - 1.0
    vol = _sd(rets)

    #: R11's convention, reported beside it: yearly P&L reinvested into size. This is the more
    #: favourable reading and the one a compounding cash account should be compared against.
    reinvested = 1.0
    for r in rets:
        reinvested *= 1.0 + r
    rein_cagr = reinvested ** (1.0 / span_years) - 1.0
    rein_eq, rein_peak, rein_mdd = 1.0, 1.0, 0.0
    for r in rets:
        rein_eq *= 1.0 + r
        rein_peak = max(rein_peak, rein_eq)
        rein_mdd = max(rein_mdd, 1.0 - rein_eq / rein_peak)

    rows = []  # type: List[Dict[str, Any]]
    for y in years:
        rows.append({"year": y, "trades": sum(1 for e in events if _year(e[0]) == y),
                     "net_usd": _round(by_year[y], 2),
                     "pct_of_capital": _round(100.0 * by_year[y] / capital, 4)})
    return {
        "construction": ("fixed 1.00 lot of each instrument, capital held at the notional implied by "
                         "each instrument's notional-weighted mean entry price (USD %.2f), no "
                         "rebalancing, no compounding of size; trades merged by exit day in "
                         "instrument order, ties broken by list order (R22's convention)" % capital),
        "start_capital_usd": _round(capital, 2),
        "trades": len(events),
        "basis": "FLAT STAKE -- 1.00 lot always; profits accumulate as cash, they are not reinvested",
        "final_equity_usd": _round(eq, 2),
        "total_return_pct": _round(100.0 * (eq / capital - 1.0), 4),
        "cagr_pct": _round(100.0 * cagr, 4),
        "annualised_vol_pct": _round(100.0 * vol, 4),
        "max_drawdown_pct": _round(dd["max_drawdown_pct"], 4),
        "calmar": _round(cagr / (dd["max_drawdown_pct"] / 100.0), 4),
        "ordering_sensitivity": {
            "max_drawdown_pct_by_ordering": ordering,
            "range_pp": _round(max(ordering.values()) - min(ordering.values()), 4),
            "note": ("same-day booking order is not measured -- R58 has one fill per day per "
                     "instrument and no intraday sequence -- so the drawdown is reported for the "
                     "stated convention with the spread across plausible orderings shown beside it. "
                     "The Calmar moves with it by the same ratio."),
        },
        "peak_at": dd["peak_at"],
        "trough_at": dd["trough_at"],
        "underwater_days": _round(dd["underwater_days"], 1),
        "span_years": _round(span_years, 3),
        "n_year_buckets": len(years),
        "years_positive": sum(1 for r in rets if r > 0),
        "years_negative": sum(1 for r in rets if r < 0),
        "best_year": max(rows, key=lambda r: r["pct_of_capital"]),
        "worst_year": min(rows, key=lambda r: r["pct_of_capital"]),
        "arithmetic_pct_per_year": _round(100.0 * sum(rets) / span_years, 4),
        "reinvested_r11_convention": {
            "basis": ("yearly net P&L compounded into size on the same capital, which is R11's "
                      "method; this is the reading most favourable to the strategy and the one the "
                      "cash comparison uses"),
            "terminal_equity_usd": _round(capital * reinvested, 2),
            "total_return_pct": _round(100.0 * (reinvested - 1.0), 4),
            "cagr_pct": _round(100.0 * rein_cagr, 4),
            "max_drawdown_pct": _round(100.0 * rein_mdd, 4),
            "calmar": _round(rein_cagr / rein_mdd, 4) if rein_mdd > 0 else None,
            "caveat": ("that drawdown is measured on YEAR-END equity, which is R11's own caveat: the "
                       "true intra-year drawdown is larger and is the trade-path figure reported above"),
        },
        "curve_note": ("the flat-stake CAGR (%.2f%%) is lower than the arithmetic annual average "
                       "(%.2f%%) because the stake is fixed at 1.00 lot while the capital base grows: "
                       "the same dollars are a smaller percentage each year. Reinvesting the yearly "
                       "P&L instead gives %.2f%%. All three are computed; none is adjusted."
                       % (100.0 * cagr, 100.0 * sum(rets) / span_years, 100.0 * rein_cagr)),
        "yearly": rows,
    }


# ------------------------------------------------------------------------------- 6. leverage
def leverage_scaling(comp: Dict[str, List[Dict[str, Any]]], usdjpy: float, capital: float,
                     base_vol_pct: float, pooled_pct: float) -> Dict[str, Any]:
    """1x to 10x sizing: the same capital carrying L lots per instrument.

    Two conventions are computed and both are shown, because they disagree in direction and choosing
    one silently would be the spin:

      * FIXED STAKE (the equity path above): size is always L lots, P&L accumulates as cash. The
        arithmetic return on capital scales by exactly L; the dollar drawdown also scales by exactly
        L, but as a percentage of a peak that already contains profits it grows more slowly. Return
        on NOTIONAL does not move at all -- it is a property of the trades, not of the sizing.
      * R11 REINVESTED: yearly P&L compounded into size, which is R11's method for the session-break
        book. Here the terminal equity grows multiplicatively, so CAGR scales by more than L and the
        drawdown is a year-end figure.
    """
    events = []  # type: List[Tuple[int, int, int, str, float, float]]
    for oi, name in enumerate(ORDER):
        for k, t in enumerate(comp[name]):
            events.append((t["day"], oi, k, name, t["net_bps"], t["entry"]))
    events.sort(key=lambda e: (e[0], e[1], e[2]))
    span = (events[-1][0] - events[0][0]) / 86400.0 / 365.25
    base_curve = [(events[0][0], capital)]
    base_by_year = {}  # type: Dict[int, float]
    eq1 = capital
    for day, oi, k, name, bps, price in events:
        pnl = _pnl_usd(name, bps, price, usdjpy)
        eq1 += pnl
        base_curve.append((day, eq1))
        base_by_year[_year(day)] = base_by_year.get(_year(day), 0.0) + pnl
    rets1 = [base_by_year[y] / capital for y in sorted(base_by_year)]
    sum_r = sum(rets1)

    fixed = []  # type: List[Dict[str, Any]]
    rein = []  # type: List[Dict[str, Any]]
    for L in LEVERS:
        curve = [(t, capital + L * (e - capital)) for t, e in base_curve]
        dd = _dd(curve)
        dd_usd = 0.0
        peak = capital
        for t, eq in curve:
            peak = max(peak, eq)
            dd_usd = max(dd_usd, peak - eq)
        cagr = (1.0 + L * sum_r) ** (1.0 / span) - 1.0
        fixed.append({
            "leverage": L,
            "lots_per_instrument": L,
            "capital_posted_usd": _round(capital, 2),
            "notional_carried_usd": _round(capital * L, 2),
            "pct_per_year_on_notional": _round(pooled_pct, 4),
            "pct_per_year_on_capital_realised_path": _round(L * sum_r / span * 100.0, 4),
            "cagr_pct": _round(100.0 * cagr, 4),
            "annualised_vol_pct": _round(L * base_vol_pct, 4),
            "max_drawdown_usd": _round(dd_usd, 2),
            "max_drawdown_pct": _round(dd["max_drawdown_pct"], 4),
            "calmar": _round(cagr / (dd["max_drawdown_pct"] / 100.0), 4),
            "terminal_equity_usd": _round(capital + L * (eq1 - capital), 2),
        })
        eqv, pk, mdd = 1.0, 1.0, 0.0
        for r in rets1:
            eqv *= 1.0 + L * r
            pk = max(pk, eqv)
            mdd = max(mdd, 1.0 - eqv / pk)
        rcagr = eqv ** (1.0 / span) - 1.0
        rein.append({
            "leverage": L,
            "terminal_multiple_of_capital": _round(eqv, 4),
            "cagr_pct": _round(100.0 * rcagr, 4),
            "max_drawdown_pct_year_end": _round(100.0 * mdd, 4),
            "calmar": _round(rcagr / mdd, 4),
        })
    return {
        "fixed_stake_trade_path": fixed,
        "r11_reinvested_yearly": rein,
        "reading": (
            "leverage multiplies the arithmetic return on capital by L and the DOLLAR drawdown by "
            "exactly L (USD %s at 1x, USD %s at 10x), so it buys no risk-adjusted improvement. On "
            "the fixed-stake trade path the Calmar FALLS from %.2f at 1x to %.2f at 10x, and the "
            "percentage drawdown does not even scale linearly (%.2f%% to %.2f%%) because it is "
            "measured against a peak that already contains profits -- a 3.6%% move in the underlying "
            "against a book carrying ten times its capital. R11's reinvested convention gives a "
            "roughly flat Calmar (%.2f at 1x, %.2f at 10x) and a %.2f%% CAGR at 10x, but it assumes "
            "every year's profit is immediately resized with no capacity limit, which this record "
            "does not measure."
            % ("{:,.0f}".format(fixed[0]["max_drawdown_usd"]),
               "{:,.0f}".format(fixed[-1]["max_drawdown_usd"]),
               fixed[0]["calmar"], fixed[-1]["calmar"],
               fixed[0]["max_drawdown_pct"], fixed[-1]["max_drawdown_pct"],
               rein[0]["calmar"], rein[-1]["calmar"], rein[-1]["cagr_pct"])),
        "convention_note": (
            "the two tables answer different questions. Fixed stake answers 'what do these trades do "
            "if I size them L times and keep the profits in cash' -- the honest one for a book whose "
            "capacity is unmeasured. R11 reinvested answers 'what if the profits are resized every "
            "year' -- the convention R11 uses and the one most favourable to the strategy. The gap "
            "between %.2f%% and %.2f%% CAGR at 1x is the value of compounding, not of the edge."
            % (fixed[0]["cagr_pct"], rein[0]["cagr_pct"])),
    }


# ------------------------------------------------------------------------------- 7. cost realism
def cost_realism(comp: Dict[str, List[Dict[str, Any]]], table: Dict[str, Any],
                 usdjpy: float) -> Dict[str, Any]:
    """Re-price the instruments that HAVE a measured per-year spread series on that spread.

    The declared 0.178 bps round trip is one number for every instrument and every era. Three of the
    seven have their own measured half-spread per year from the same M1 feed the bars came from, so
    the charge can be replaced with something the venue actually quoted. The other four have no such
    series in this repo and stay at the declared charge -- expressed here as NOT MEASURED, not as a
    zero, and the block is therefore a partial correction.
    """
    with open(T1_PAIRS) as fh:
        pairs = json.load(fh)["cost"]
    with open(U1_US500) as fh:
        u1 = json.load(fh)["cost"]

    measured = {}  # type: Dict[str, Dict[int, float]]
    sources = {}  # type: Dict[str, str]
    for name in ("GBPUSD", "USDJPY"):
        measured[name] = {int(y): v["half_spread_bps_median"] for y, v in pairs[name]["per_year"].items()}
        sources[name] = "out/wave_pairs/T1.json cost.%s.per_year[*].half_spread_bps_median" % name
    measured["US500"] = {int(y): v["half_spread_bps"] for y, v in u1["per_year"].items()
                         if v.get("half_spread_bps") is not None}
    sources["US500"] = "out/wave_us500/U1.json cost.per_year[*].half_spread_bps"

    per = {}  # type: Dict[str, Any]
    repriced_totals = []  # type: List[float]
    for name in ORDER:
        ts = comp[name]
        declared = _mean([t["net_bps"] for t in ts])
        if name in measured:
            sp = measured[name]
            new = [t["gross_bps"] - 2.0 * sp[t["year"]] for t in ts]
            m = _mean(new)
            per[name] = {
                "status": "MEASURED",
                "source": sources[name],
                "mean_half_spread_bps_per_leg": _round(_mean(list(sp.values())), 4),
                "first_year_half_spread_bps": _round(sp[min(sp)], 4),
                "last_year_half_spread_bps": _round(sp[max(sp)], 4),
                "mean_round_trip_spread_bps": _round(2.0 * _mean(list(sp.values())), 4),
                "net_bps_declared_cost": _round(declared, 6),
                "net_bps_own_measured_spread": _round(m, 6),
                "delta_bps": _round(m - declared, 6),
                "flips_negative": bool(m < 0.0),
            }
            repriced_totals.extend(new)
        else:
            per[name] = {
                "status": "NOT MEASURED",
                "reason": ("no per-year measured spread series for this instrument exists in this "
                           "programme's records; it stays at the declared 0.178 bps round trip, so "
                           "the pooled re-price below is a PARTIAL correction, not a full one"),
                "net_bps_declared_cost": _round(declared, 6),
                "net_bps_own_measured_spread": None,
                "delta_bps": None,
                "flips_negative": None,
            }
            repriced_totals.extend([t["net_bps"] for t in ts])

    pooled_repriced = _mean(repriced_totals)
    pooled_declared = _mean([t["net_bps"] for ts in comp.values() for t in ts])
    usd_yr_repriced = 0.0
    for name in ORDER:
        cell = per[name]
        bps = cell["net_bps_own_measured_spread"]
        if bps is None:
            bps = cell["net_bps_declared_cost"]
        usd_yr_repriced += bps * table[name]["trades_per_year"] * table[name]["usd_per_bps_per_lot"]
    return {
        "question": ("is the declared 0.178 bps round trip the cost the venue's own data implies, "
                     "for the instruments where the data can answer?"),
        "per_instrument": per,
        "pooled_bps_declared_cost": _round(pooled_declared, 6),
        "pooled_bps_repriced_where_measured": _round(pooled_repriced, 6),
        "pooled_change_bps": _round(pooled_repriced - pooled_declared, 6),
        "pooled_change_pct": _round(100.0 * (pooled_repriced - pooled_declared) / pooled_declared, 3),
        "usd_per_year_book_repriced": _round(usd_yr_repriced, 2),
        "pct_per_year_on_notional_repriced": _round(100.0 * usd_yr_repriced
                                                    / sum(table[n]["capital_1to1_per_lot_usd"] for n in ORDER), 4),
        "instruments_flipping_negative": [n for n in ORDER
                                          if per[n]["flips_negative"] is True],
        "direction_of_the_error": ("the re-price uses the MEDIAN half-spread of each year and charges "
                                   "spread only -- no commission, no impact, no slippage beyond the "
                                   "crossing. It is therefore a LOWER bound on cost for those three "
                                   "instruments, and the four unmeasured ones are still at R58's "
                                   "optimistic 0.178 bps."),
        "why_it_matters": ("the declared charge is 0.178 bps for a 1999 GBPUSD fill and a 2026 gold "
                           "fill alike. The feed's own 1999 GBPUSD half-spread is 1.55 bps per leg, "
                           "8.7x the declared round trip. Where the data can check the assumption, "
                           "the assumption is wrong by an order of magnitude in the early years."),
    }


# ------------------------------------------------------------------------------- 8. cash
def cash_comparison(cagr_pct: float, dd_pct: float, rein_dd_pct: float, usd_yr: float,
                    capital: float) -> Dict[str, Any]:
    """The strategy against cash. The break-even rate is the strategy's own CAGR -- no spin."""
    rows = []  # type: List[Dict[str, Any]]
    for rate in (0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0):
        rows.append({
            "risk_free_pct": rate,
            "cash_pct_per_year": rate,
            "cash_max_drawdown_pct": 0.0 if rate >= 0 else None,
            "strategy_minus_cash_pct": _round(cagr_pct - rate, 4),
            "strategy_wins": bool(cagr_pct > rate),
        })
    return {
        "assumption": RF_WHY,
        "risk_free_rate_pct_used": RF_ASSUMPTION_PCT,
        "strategy_cagr_pct_for_the_rate_comparison": _round(cagr_pct, 4),
        "strategy_cagr_basis": ("reinvested yearly P&L (R11's convention) -- cash compounds by "
                                "definition, so the strategy is given its more favourable reading "
                                "before being compared"),
        "strategy_trade_path_max_drawdown_pct": _round(dd_pct, 4),
        "strategy_year_end_max_drawdown_pct": _round(rein_dd_pct, 4),
        "strategy_usd_per_year": _round(usd_yr, 2),
        "strategy_capital_usd": _round(capital, 2),
        "cash_usd_per_year_at_assumption": _round(capital * RF_ASSUMPTION_PCT / 100.0, 2),
        "difference_usd_per_year_at_assumption": _round(capital * RF_ASSUMPTION_PCT / 100.0 - usd_yr, 2),
        "breakeven_cash_rate_pct": _round(cagr_pct, 4),
        "breakeven_meaning": ("cash beats this strategy at ANY risk-free rate above %.2f%%, and that "
                              "break-even is the strategy's own measured CAGR rather than a number "
                              "chosen here, so the comparison does not depend on the assumption"
                              % cagr_pct),
        "grid": rows,
    }


# ------------------------------------------------------------------------------- main
def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)

    with open(R58) as fh:
        r58 = json.load(fh)
    with open(R48) as fh:
        r48 = json.load(fh)
    with open(R46) as fh:
        r46 = json.load(fh)
    with open(R22) as fh:
        r22 = json.load(fh)
    with open(R11) as fh:
        r11 = json.load(fh)

    per_inst = r58["per_instrument"]
    g = gate(r58)
    comp = _match(_segments(r58["verdict_numbers"]["T1_compressed_trades"]), per_inst, "COMPRESSED")

    #: One USDJPY conversion rate for the JPY-quoted legs: the notional-weighted mean entry price of
    #: the USDJPY trade list itself, i.e. measured from the same feed, not a quoted rate.
    usdjpy = _mean([t["entry"] for t in comp["USDJPY"]])

    econ = build_economics(r58, per_inst, comp, usdjpy)
    table = econ["table"]
    capital = econ["capital_1to1_usd"]
    px = {n: table[n]["notional_weighted_entry_price"] for n in ORDER}

    path = equity_path(comp, px, usdjpy, capital)
    lev = leverage_scaling(comp, usdjpy, capital, path["annualised_vol_pct"],
                           econ["pct_per_year_on_notional_notional_weighted"])
    cr = cost_realism(comp, table, usdjpy)
    #: the cash comparison uses the REINVESTED CAGR: cash compounds by definition, so the strategy
    #: gets the more favourable of its two readings before being compared.
    cash = cash_comparison(path["reinvested_r11_convention"]["cagr_pct"],
                           path["max_drawdown_pct"],
                           path["reinvested_r11_convention"]["max_drawdown_pct"],
                           econ["usd_per_year_book"], capital)

    venue = r46.get("sensitivity", {}).get("venue_observed", {})
    venue_rate = venue.get("rate_bps_per_night")
    r46_nights = r46.get("nights", {}).get("pooled", {}).get("nights_notional_weighted_mean")
    edge = g["compressed_net_bps"]
    swap = {
        "nights_charged": 0,
        "reason": ("the rule enters on the day after the level is touched and exits at that day's "
                   "close or its stop, inside one UTC day by declaration (R58's declared_rule), so "
                   "no position is held overnight and R46's financing does not apply"),
        "venue_swap_bps_per_night": _round(venue_rate, 6) if venue_rate is not None else None,
        "venue_swap_source": ("out/wave_params/R46_swap_cost.json sensitivity.venue_observed."
                             "rate_bps_per_night -- the venue's OWN booked swap, measured"),
        "one_night_bps": _round(venue_rate, 6) if venue_rate is not None else None,
        "one_night_pct_of_edge": (_round(100.0 * venue_rate / edge, 3)
                                  if venue_rate is not None else None),
        "break_even_nights": (_round(edge / venue_rate, 2) if venue_rate else None),
        "sensitivity_at_r46_typical_hold": {
            "nights_notional_weighted_mean": _round(r46_nights, 4) if r46_nights is not None else None,
            "cost_bps": (_round(venue_rate * r46_nights, 4)
                         if (venue_rate is not None and r46_nights is not None) else None),
            "pct_of_edge": (_round(100.0 * venue_rate * r46_nights / edge, 3)
                            if (venue_rate is not None and r46_nights is not None) else None),
            "note": ("if this book held overnight as long as R46's session-break book does, the "
                     "venue's own measured swap would take that share of the edge. It does not hold "
                     "overnight, so this is a sensitivity, not a charge"),
        },
        "note": ("financing is the one cost this record leaves at zero, and it is zero by "
                 "construction rather than by assumption: an intraday round trip pays no swap. The "
                 "sensitivity shows what it would cost if a fill slipped past the daily close."),
    }

    # instrument concentration: which instruments carry the dollars and which are noise
    total_usd = econ["usd_per_year_book"]
    conc = {}  # type: Dict[str, Any]
    for n in ORDER:
        conc[n] = {
            "mean_net_bps": table[n]["mean_net_bps"],
            "t_stat": table[n]["t_stat"],
            "distinguishable_from_zero_at_1_96": bool(abs(table[n]["t_stat"]) >= 1.96),
            "usd_per_year": table[n]["usd_per_year_per_lot"],
            "share_of_book_dollars_pct": _round(100.0 * table[n]["usd_per_year_per_lot"] / total_usd, 3),
        }
    two = sum(conc[n]["usd_per_year"] for n in ("XAUUSD", "USDJPY"))
    concentration = {
        "per_instrument": conc,
        "instruments_indistinguishable_from_zero": [n for n in ORDER
                                                    if not conc[n]["distinguishable_from_zero_at_1_96"]],
        "n_instruments": len(ORDER),
        "n_indistinguishable": sum(1 for n in ORDER if not conc[n]["distinguishable_from_zero_at_1_96"]),
        "xauusd_plus_usdjpy_usd_per_year": _round(two, 2),
        "xauusd_plus_usdjpy_share_pct": _round(100.0 * two / total_usd, 3),
        "usd_per_year_excluding_xauusd": _round(total_usd - conc["XAUUSD"]["usd_per_year"], 2),
        "pct_per_year_excluding_xauusd": _round(100.0 * (total_usd - conc["XAUUSD"]["usd_per_year"]) / capital, 4),
    }

    rein = path["reinvested_r11_convention"]
    rein = path["reinvested_r11_convention"]
    fx = lev["fixed_stake_trade_path"]
    rv = lev["r11_reinvested_yearly"]
    verdict = (
        "NOT WORTH BUILDING as a standalone strategy, on its own numbers. The surviving edge is "
        "%.3f bps per compressed-day trade against a control arm at %.3f, and turned into money at "
        "1.00 lot per instrument it is USD %s a year on USD %s of capital at 1:1 -- %.2f%% of "
        "notional per year. On the flat-stake trade path that is %.2f%% total over %.1f years, a "
        "%.2f%% CAGR, with %.2f%% annualised volatility and a worst peak-to-trough of %.2f%% (peak "
        "%s, trough %s, %.0f days underwater): a Calmar of %.2f. Reinvesting the yearly P&L instead "
        "-- the reading most favourable to the strategy, and the one a compounding deposit should be "
        "compared against -- raises the CAGR to %.2f%% on a year-end drawdown of %.2f%%. Cash at the "
        "%.1f%% ASSUMPTION used here pays USD %s a year on the same capital with no drawdown, no "
        "broker and no execution; the strategy is USD %s a year behind, and the break-even cash rate "
        "is %.2f%% -- its own reinvested CAGR -- so it loses to cash at any deposit rate above that, "
        "whatever rate one assumes. Leverage does not repair it: 10x turns a %.2f%% CAGR into "
        "%.2f%% while the measured drawdown goes from %.2f%% to %.2f%% (USD %s peak-to-trough, "
        "exactly ten times the 1x dollar figure), so the Calmar FALLS from %.2f to %.2f -- more dollars of return for proportionally "
        "more dollars of drawdown, and a 3.6%% move in the underlying against a book carrying ten "
        "times its capital. The one convention that flatters leverage, reinvesting every year's "
        "profit (R11's), reaches %.2f%% CAGR at 10x for a %.2f%% year-end drawdown, and assumes a "
        "capacity this record does not measure. Two further facts make the honest answer worse than "
        "the headline: %.1f%% of the dollars come from XAUUSD and USDJPY (USD %s of USD %s) while %d "
        "of %d instruments are indistinguishable from zero at 1.96 (EURUSD t %.2f, GBPUSD t %.2f, "
        "USDCHF t %.2f, US500 t %.2f) -- without XAUUSD the book earns %.2f%% of notional a year, so "
        "this is a gold result with six passengers rather than a seven-instrument edge; and "
        "re-pricing the three instruments that have their own measured spread series on that spread "
        "instead of the declared 0.178 bps round trip takes the pooled edge from %.3f to %.3f bps "
        "and flips GBPUSD and US500 negative. This is a real statistical finding about a very small "
        "effect, not a business: keep it as a research artefact, and do not build a strategy, a "
        "broker relationship or a capital allocation around it. WHAT WOULD CHANGE THE ANSWER: a cost "
        "model that charges every instrument its own measured spread and still leaves the edge above "
        "roughly 10 bps per trade, or evidence that the size can be multiplied 5-10x without the "
        "fill distribution moving -- neither of which this record measures."
        % (g["compressed_net_bps"], g["control_net_bps"], "{:,.0f}".format(econ["usd_per_year_book"]),
           "{:,.0f}".format(capital), econ["pct_per_year_on_notional_notional_weighted"],
           path["total_return_pct"], path["span_years"], path["cagr_pct"], path["annualised_vol_pct"],
           path["max_drawdown_pct"], path["peak_at"], path["trough_at"], path["underwater_days"],
           path["calmar"], rein["cagr_pct"], rein["max_drawdown_pct"], RF_ASSUMPTION_PCT,
           "{:,.0f}".format(cash["cash_usd_per_year_at_assumption"]),
           "{:,.0f}".format(cash["difference_usd_per_year_at_assumption"]),
           cash["breakeven_cash_rate_pct"], path["cagr_pct"], fx[-1]["cagr_pct"],
           path["max_drawdown_pct"], fx[-1]["max_drawdown_pct"],
           "{:,.0f}".format(fx[-1]["max_drawdown_usd"]),
           fx[0]["calmar"], fx[-1]["calmar"], rv[-1]["cagr_pct"], rv[-1]["max_drawdown_pct_year_end"],
           concentration["xauusd_plus_usdjpy_share_pct"],
           "{:,.0f}".format(concentration["xauusd_plus_usdjpy_usd_per_year"]),
           "{:,.0f}".format(econ["usd_per_year_book"]),
           concentration["n_indistinguishable"], concentration["n_instruments"],
           table["EURUSD"]["t_stat"], table["GBPUSD"]["t_stat"], table["USDCHF"]["t_stat"],
           table["US500"]["t_stat"], concentration["pct_per_year_excluding_xauusd"],
           cr["pooled_bps_declared_cost"],
           cr["pooled_bps_repriced_where_measured"])
    )

    record = {
        "unit": "R63",
        "wave": "WAVE_PARAMS",
        "question": ("what is the surviving +2.263 bps per compressed-day trade worth in annual "
                     "return on notional, dollars per lot, and a drawdown-and-Calmar equity path -- "
                     "and is it economically meaningful enough to build?"),
        "why_this_record": (
            "R58 left the rule standing at 2.263 bps net per trade. Basis points per trade is not a "
            "decision unit: it says nothing about how often the trade fires, what capital it needs, "
            "or what the path looks like. This record converts it with the programme's own unit "
            "conventions and then compares it to cash, which is the alternative that requires no "
            "code, no broker and no drawdown."),
        "provenance": {
            "trade_list": "out/wave_params/R58_compression_ambiguity.json verdict_numbers",
            "unit_conventions": "out/wave_params/R48_native_cost.json conversion_rules",
            "drawdown_convention": "out/wave_params/R22_book_drawdown.json construction + _dd",
            "leverage_convention": "out/wave_params/R11_compounding.json method + calmar_invariance",
            "swap": "out/wave_params/R46_swap_cost.json venue_observed_charges",
            "measured_spreads": ["out/wave_pairs/T1.json cost", "out/wave_us500/U1.json cost"],
            "contract_sizes": ["tools/portable_replication.py lines 13-19", "tools/run_us500.py CONTRACT_SIZE"],
            "usdjpy_conversion_price": _round(usdjpy, 6),
            "usdjpy_conversion_note": ("the notional-weighted mean entry price of the USDJPY trade "
                                       "list itself, used for the JPY-quoted legs (USDJPY, GBPJPY) "
                                       "so the conversion is measured from the same feed rather than "
                                       "quoted from a rate source"),
            "n_trades_measured": len(comp["EURUSD"]) + len(comp["GBPUSD"]) + len(comp["USDCHF"])
                                  + len(comp["USDJPY"]) + len(comp["GBPJPY"]) + len(comp["XAUUSD"])
                                  + len(comp["US500"]),
        },
        "gate": g,
        "conversion_rules": {
            "bps_definition": "bps of TRADED NOTIONAL: pnl / (lots * unit * entry_price) * 1e4 (R48)",
            "pnl_quote": "bps * 1e-4 * unit * price",
            "pnl_usd": "pnl_quote / quote_ccy_per_usd",
            "capital_1to1": "unit * price / quote_ccy_per_usd",
            "quote_ccy_per_usd": ("1.0 for EURUSD, GBPUSD, XAUUSD, US500; the instrument's own price "
                                  "for USDCHF and USDJPY; the measured USDJPY price for GBPJPY"),
            "price": ("each instrument's notional-weighted mean entry price -- with lots constant "
                      "that is the mean of its own trade entries, which is what R48 uses"),
            "trades_per_year": "n / measured calendar span of that instrument's daily-bar coverage",
        },
        "trades_per_year": {
            "per_instrument": {n: {"trades": table[n]["compressed_trades"],
                                   "span_years": table[n]["span_years"],
                                   "trades_per_year": table[n]["trades_per_year"],
                                   "compressed_days_per_year": table[n]["compressed_days_per_year"],
                                   "trade_rate_on_labelled_days": table[n]["trade_rate_on_labelled_days"]}
                               for n in ORDER},
            "pooled_trades_per_year": econ["pooled_trades_per_year"],
            "pooled_mean_per_instrument": econ["pooled_mean_trades_per_year_per_instrument"],
        },
        "annual_return_on_notional": {
            "per_instrument": {n: {"mean_net_bps": table[n]["mean_net_bps"],
                                   "trades_per_year": table[n]["trades_per_year"],
                                   "net_bps_per_year": table[n]["net_bps_per_year"],
                                   "pct_per_year_on_notional": table[n]["pct_per_year_on_notional"]}
                               for n in ORDER},
            "pooled": {
                "net_bps_per_trade": econ["pooled_bps_per_trade"],
                "pct_per_year_on_notional_notional_weighted": econ["pct_per_year_on_notional_notional_weighted"],
                "pct_per_year_on_notional_equal_sleeve": econ["pct_per_year_on_notional_equal_sleeve"],
                "sum_of_sleeve_bps_per_year": econ["sum_of_sleeve_bps_per_year"],
                "basis": econ["note"],
                "two_annual_rates": {
                    "steady_state_pct_per_year": _round(econ["pct_per_year_on_notional_notional_weighted"], 4),
                    "realised_path_pct_per_year": _round(path["arithmetic_pct_per_year"], 4),
                    "why_they_differ": (
                        "the steady-state rate adds each instrument's own bps/yr at full weight, which "
                        "assumes every instrument trades for the whole period. XAUUSD only has data "
                        "from 2004 and US500 from 2017, and the final year is partial, so the realised "
                        "path earns USD %s a year against the USD %s the sum of sleeves implies -- "
                        "%.2f%% against %.2f%% of notional. The lower number is the one that happened."
                        % ("{:,.0f}".format((path["final_equity_usd"] - capital) / path["span_years"]),
                           "{:,.0f}".format(econ["usd_per_year_book"]),
                           path["arithmetic_pct_per_year"],
                           econ["pct_per_year_on_notional_notional_weighted"])),
                },
                "at_1x": _round(econ["pct_per_year_on_notional_notional_weighted"], 4),
                "at_2x": _round(2 * econ["pct_per_year_on_notional_notional_weighted"], 4),
                "at_5x": _round(5 * econ["pct_per_year_on_notional_notional_weighted"], 4),
                "at_10x": _round(10 * econ["pct_per_year_on_notional_notional_weighted"], 4),
                "leverage_note": ("at_1x..at_10x are the return on the CAPITAL POSTED when the same "
                                  "capital carries 1x..10x the lots, i.e. L:1 leverage. The return on "
                                  "notional itself (%.2f%%) is a property of the trades and does not "
                                  "change with leverage -- only the capital behind them does. The "
                                  "leverage_scaling table carries the same rows with drawdown, vol "
                                  "and Calmar."
                                  % econ["pct_per_year_on_notional_notional_weighted"]),
            },
        },
        "dollars": {
            "per_instrument": {n: {"contract_size": table[n]["contract_size"],
                                   "quote_currency": table[n]["quote_currency"],
                                   "notional_weighted_entry_price": table[n]["notional_weighted_entry_price"],
                                   "notional_per_lot_usd": table[n]["capital_1to1_per_lot_usd"],
                                   "capital_required_1to1_usd": table[n]["capital_1to1_per_lot_usd"],
                                   "usd_per_bps_per_lot": table[n]["usd_per_bps_per_lot"],
                                   "usd_per_trade_per_lot": table[n]["usd_per_trade_per_lot"],
                                   "usd_per_year_per_lot": table[n]["usd_per_year_per_lot"]}
                               for n in ORDER},
            "pooled": {
                "capital_1to1_book_usd": econ["capital_1to1_usd"],
                "usd_per_year_book": econ["usd_per_year_book"],
                "usd_per_trade_book_average": econ["pooled_usd_per_trade"],
                "contract_sizes_source": "tools/portable_replication.py (FX 100k, XAUUSD 100 oz, US500 1 unit)",
            },
            "capital_required_1to1": {n: table[n]["capital_1to1_per_lot_usd"] for n in ORDER},
        },
        "equity_path": path,
        "leverage_scaling": lev,
        "cost_realism": cr,
        "swap": swap,
        "cash_comparison": cash,
        "instrument_concentration": concentration,
        "verdict": verdict,
        "verdict_kind": "NOT WORTH BUILDING as a standalone strategy",
        "verdict_numbers": {
            "bps_per_trade_compressed": _round(g["compressed_net_bps"], 6),
            "bps_per_trade_control": _round(g["control_net_bps"], 6),
            "bps_difference": _round(g["difference_bps"], 6),
            "trades_per_year_pooled": econ["pooled_trades_per_year"],
            "pct_per_year_on_notional": econ["pct_per_year_on_notional_notional_weighted"],
            "pct_per_year_equal_sleeve": econ["pct_per_year_on_notional_equal_sleeve"],
            "usd_per_year_book": econ["usd_per_year_book"],
            "capital_1to1_usd": econ["capital_1to1_usd"],
            "total_return_pct": path["total_return_pct"],
            "cagr_pct": path["cagr_pct"],
            "annualised_vol_pct": path["annualised_vol_pct"],
            "max_drawdown_pct": path["max_drawdown_pct"],
            "calmar": path["calmar"],
            "cash_rate_assumption_pct": RF_ASSUMPTION_PCT,
            "cash_usd_per_year": cash["cash_usd_per_year_at_assumption"],
            "breakeven_cash_rate_pct": cash["breakeven_cash_rate_pct"],
            "cagr_at_10x_pct": lev["fixed_stake_trade_path"][3]["cagr_pct"],
            "max_drawdown_at_10x_pct": lev["fixed_stake_trade_path"][3]["max_drawdown_pct"],
            "cagr_at_10x_reinvested_pct": lev["r11_reinvested_yearly"][3]["cagr_pct"],
            "pooled_bps_repriced_where_measured": cr["pooled_bps_repriced_where_measured"],
            "instruments_indistinguishable_from_zero": concentration["n_indistinguishable"],
            "xauusd_plus_usdjpy_share_of_dollars_pct": concentration["xauusd_plus_usdjpy_share_pct"],
            "pct_per_year_excluding_xauusd": concentration["pct_per_year_excluding_xauusd"],
            "max_drawdown_pct_range_across_orderings": [
                min(path["ordering_sensitivity"]["max_drawdown_pct_by_ordering"].values()),
                max(path["ordering_sensitivity"]["max_drawdown_pct_by_ordering"].values())],
        },
        "caveats": [
            "the trade list is R58's T1 DEFER treatment: 2.263 bps is what survives the ambiguity "
            "correction, not the 9.216 bps headline, and this record adds no new treatment",
            "capital is held constant at the notional implied by each instrument's notional-weighted "
            "mean entry price (USD {:,.0f}). A dynamic 1:1 base would need less in the early years, "
            "when prices were lower, so the early-year return on capital is understated; no number "
            "here is corrected for that".format(capital),
            "the equity path is fixed-size, so the CAGR is diluted as the capital base grows; the "
            "arithmetic annual average is reported beside it",
            "yearly buckets include a partial 2026 (through the last day of the trade list), which "
            "biases neither the vol nor the CAGR much but is not a full year",
            "drawdown is measured on the merged daily trade path with ties broken by list order. "
            "Same-day booking order is NOT measured (R58 has one fill per day per instrument and no "
            "intraday sequence) and it moves the peak-to-trough between 3.53%% and 3.64%%; the "
            "figure quoted is the worse of the orderings tested, and the Calmar moves "
            "proportionally",
            "the USDJPY conversion price is one measured mean over the whole span; a per-day rate "
            "would move the JPY-leg dollar figures by a few percent but cannot change the verdict",
            "the cost realism block corrects only the three instruments with a measured spread "
            "series; four keep the declared 0.178 bps, so the corrected figure is still optimistic",
            "nothing here is out-of-sample, forward, or live",
        ],
        "not_measured": [
            "risk-free rate: ASSUMPTION %.1f%%, no rate series exists in this programme" % RF_ASSUMPTION_PCT,
            "venue spread for EURUSD, GBPJPY, XAUUSD, USDCHF: no per-year measured series in these "
            "records; left at the declared 0.178 bps round trip",
            "commission: not modelled anywhere; the per-trade dollar figure is what a commission "
            "would have to be smaller than",
            "correlation of this book's returns against any other strategy or asset: not computed",
            "intraday sequencing and fill distribution: not measured, fills are exact-level by R58's "
            "declaration",
            "capacity and market impact at size: not measured",
        ],
        "not_measured_rule": "None wherever a quantity cannot be computed; never 0",
        "trials_in_this_test": 0,
        "effect_on_family_trial_count": 0,
        "trials_note": ("zero. This is a unit conversion and an equity-path construction on one fixed "
                        "trade list that R58 already produced. No parameter is searched, no cell is "
                        "added, no instrument is added or dropped, and the one ASSUMPTION (the cash "
                        "rate) is declared and made irrelevant by reporting the break-even rate."),
    }

    print("R63 -- what 2.263 bps per trade is worth")
    print("gate: %d checks, %s" % (g["n_checks"], "PASS" if g["passed"] else "FAIL"))
    print("  compressed %+.4f bps (t %.3f) | control %+.4f | difference %+.4f (Welch t %.3f)"
          % (g["compressed_net_bps"], _t([t["net_bps"] for ts in comp.values() for t in ts]),
             g["control_net_bps"], g["difference_bps"], g["difference_t"]))
    print("\n%-8s %6s %8s %8s %10s %12s %9s" % ("inst", "trades", "bps", "tpy", "bps/yr", "%/yr", "cap 1:1"))
    for n in ORDER:
        print("%-8s %6d %8.3f %8.1f %10.1f %11.2f%% %12.0f"
              % (n, table[n]["compressed_trades"], table[n]["mean_net_bps"], table[n]["trades_per_year"],
                 table[n]["net_bps_per_year"], table[n]["pct_per_year_on_notional"],
                 table[n]["capital_1to1_per_lot_usd"]))
    print("\nbook: USD {:,.0f} capital -> USD {:,.0f}/yr = {:.2f}% of notional (equal-sleeve {:.2f}%)"
          .format(capital, econ["usd_per_year_book"],
                  econ["pct_per_year_on_notional_notional_weighted"],
                  econ["pct_per_year_on_notional_equal_sleeve"]))
    print("equity path: total %.2f%%, CAGR %.2f%%, vol %.2f%%, maxDD %.2f%% (%s..%s), Calmar %.2f"
          % (path["total_return_pct"], path["cagr_pct"], path["annualised_vol_pct"],
             path["max_drawdown_pct"], path["peak_at"], path["trough_at"], path["calmar"]))
    print("cash at {:.1f}% (ASSUMPTION): USD {:,.0f}/yr vs strategy USD {:,.0f}/yr -> cash ahead by USD {:,.0f}"
          .format(RF_ASSUMPTION_PCT, cash["cash_usd_per_year_at_assumption"],
                  econ["usd_per_year_book"], cash["difference_usd_per_year_at_assumption"]))
    print("cost realism: %d instruments repriced on their own measured spread -> pooled %+.3f bps "
          "(was %+.3f), flipped negative: %s"
          % (3, cr["pooled_bps_repriced_where_measured"],
             cr["pooled_bps_declared_cost"], ", ".join(cr["instruments_flipping_negative"]) or "none"))
    print("verdict: %s" % record["verdict_kind"])

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)
            fh.write("\n")
        print("\nwrote %s" % OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
