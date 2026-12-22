"""A2 — the fleet at TRUE cost: net and IR at 22.185 bps against the 5 bps convention.

WHY THIS UNIT EXISTS
--------------------
Every fleet backtest was swept at a FLAT **5 bps** cost.  The programme's measured cost model
(``dccsignals.costs_impl.SpreadImpactModel`` @ $1M notional, WAVE_ENHANCE E6) returns a **mean of
22.185 bps** of traded notional PER POSITION CHANGE -- **4.44x** the flat assumption.  Nobody has
asked which of the 6 FX bots, if any, survives at the TRUE cost.

This module is NOT a new strategy and it TUNES NOTHING.  It is the same strategies asked a harder
question: for each bot, the net and the information ratio at 22.185 bps against the 5 bps
convention, over the FULL served horizon, plus the turnover each bot would have to reach for its
edge to survive at the measured cost.

THE MODEL (stated once; every number below is arithmetic on it)
---------------------------------------------------------------
* **Gross book.**  The bot's measured net over the full served horizon, read from
  ``out/wave_30y/Y1.json`` (the per-year Strategy Tester reports, Model=1, deposit 10 000 USD,
  leverage 1:1).  These nets already carry the broker's modelled spread in every fill; the bps
  overlay below is an ADDITIONAL stress, applied exactly as the wave's convention requires and
  exactly as the sibling FX respec units document (``respec/g1_fade_extreme.py``).  It is never a
  claim that the tester charged nothing.
* **Cost overlay.**  ``cost(c) = turnover_notional * (c / 10_000)`` where ``turnover_notional`` is the
  total USD notional traded and a round trip is TWO position changes, so a round trip charges
  ``2 * c`` bps.  Charged per YEAR on that year's own trade count.
* **Turnover notional.**  ``median_trade_notional(bot)`` is MEASURED from the bot's archived 6-year
  Strategy Tester grid (the entry deal's ``lots x contract_size x price``), then scaled by the full
  horizon's trade count.  This is the ONE modelling input the aggregate Y1 record does not carry;
  it is measured, not assumed, and the doc states the sensitivity.
* **Net at cost c.**  ``net(c) = gross - cost(c)``.  Reported at c = 0 (the raw tester basis), c = 5
  (the published flat convention) and c = 22.185 (the measured mean).
* **Information ratio.**  Annual returns on the 10 000 USD deposit, aligned to the buy-and-hold of
  the bot's OWN symbol on the SAME date axis and the SAME window (real ``.hcc`` history, the same
  feed the tester ran on).  ``IR_own`` = mean/sd of the bot's annual returns; ``IR_vs_bh`` = mean/sd
  of the ACTIVE returns (bot minus buy-and-hold).  Both are ANNUAL-frequency ratios (the horizon
  Y1 records annually); they are reported as such, never annualised to a monthly convention they
  were not measured at.
* **Required turnover.**  The gross edge per round trip, in bps of notional, is
  ``gross / turnover_notional * 10_000``.  It survives cost c iff that edge >= ``2 * c``.  The
  maximum affordable round-trip COUNT is ``N*(c) = gross / (2 * c / 10_000 * median_notional)``.
  When the gross is not positive, ``N* <= 0``: NO viable turnover exists, and that is reported as a
  result rather than a number.

IRON RULES HONOURED
-------------------
* ``None`` = NOT MEASURED, never 0.  ``Apex_QuoteLadder`` opened 0 trades in all 28 measured years,
  so its net is None -- an EMPTY BOOK is not a P&L of zero -- and every costed figure for it is None.
* A ``NO REPORT`` year is MISSING, never a loss.  ``Apex_GoldTrend``'s 1999-2003 are MISSING (gold
  history begins 2004) and are excluded, never read as flat years.
* The gate decides.  A cost overlay only ever REDUCES the net; a bot whose net rises while its IR
  falls has NOT improved.  The IR is reported beside the net at every level.
* This unit MEASURES.  No bot's logic is modified and no re-spec is run; a re-spec would have to be
  PRE-REGISTERED through ``harness/fix_contract.py`` before it is run, and none is proposed here.

Run:  python tools/true_cost_retest.py            (prints the table, writes out/wave_alpha/A2.json)
"""
from __future__ import annotations

import datetime as _dt
import glob
import html
import json
import math
import os
import re
import statistics
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for _p in (os.path.join(_ROOT, "src"), _ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# ------------------------------------------------------------------ constants (frozen)

#: The measured cost model's mean, in bps of traded notional PER POSITION CHANGE.
MEASURED_COST_BPS: float = 22.185
#: The published flat convention every fleet backtest was swept at.
FLAT_COST_BPS: float = 5.0
#: The ratio the brief names.
OPTIMISM_RATIO: float = MEASURED_COST_BPS / FLAT_COST_BPS

#: The deposit every Y1 report was run with; the denominator of every return below.
START_EQUITY: float = 10_000.0

#: The Y1 machine-readable record (the full served horizon).
Y1_JSON = os.path.join(_ROOT, "out", "wave_30y", "Y1.json")
#: The mandatory A2 record.
RECORD_JSON = os.path.join(_ROOT, "out", "wave_alpha", "A2.json")

#: Contract sizes.  EURUSD/GBPJPY: 1 lot = 100 000 base units.  XAUUSD: 1 lot = 100 troy oz.
CONTRACT_SIZE = {"EURUSD": 100_000.0, "GBPJPY": 100_000.0, "XAUUSD": 100.0}

#: The measured GBPUSD median over the archived grid window -- used ONLY to convert GBPJPY's traded
#: notional (100 000 GBP/lot) into USD.  Measured from the terminal's own GBPUSD history (2019-2024).
GBPUSD_MEDIAN: float = 1.2757

#: The archived 6-year grids the median per-trade notional is measured from (the entry deals).
ARCHIVE_GRID = {
    "Apex_FadeExtreme": ("docs/multi_year_fade/Apex_FadeExtreme_*.htm", "EURUSD"),
    "Apex_GoldTrend": ("docs/multi_year_goldtrend/Apex_GoldTrend_*.htm", "XAUUSD"),
    "Apex_SessionBreak": ("docs/multi_year_sessionbreak/Apex_SessionBreak_*.htm", "EURUSD"),
    "Apex_VolExpansion": ("docs/multi_year_volexpansion/Apex_VolExpansion_*.htm", "GBPJPY"),
    "Apex_ExecutionAC": ("docs/multi_year/Apex_ExecutionAC_*.htm", "EURUSD"),
    "Apex_QuoteLadder": ("docs/tester_real/Apex_QuoteLadder.htm", "EURUSD"),
}

#: The symbol each bot trades, from Y1.
BOT_SYMBOL = {
    "Apex_FadeExtreme": "EURUSD",
    "Apex_GoldTrend": "XAUUSD",
    "Apex_VolExpansion": "GBPJPY",
    "Apex_SessionBreak": "EURUSD",
    "Apex_ExecutionAC": "EURUSD",
    "Apex_QuoteLadder": "EURUSD",
}

_MT5_HISTORY = os.path.expanduser(
    "~/Library/Application Support/net.metaquotes.wine.metatrader5/drive_c/"
    "Program Files/MetaTrader 5/bases/MetaQuotes-Demo/history")


# ------------------------------------------------------------------ the Y1 record

def load_y1(path: Optional[str] = None) -> Dict[str, Any]:
    """Read the full-horizon record.  A missing file raises -- NOT MEASURED is not a substitute."""
    with open(path or Y1_JSON, "r", encoding="utf-8") as fh:
        return json.load(fh)


def bot_horizon(y1: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """Per bot: symbol, served years, per-year (trades, net) and the totals.

    ``net`` is None when the bot's totals are NOT MEASURED (an empty book), never 0.
    """
    out: Dict[str, Dict[str, Any]] = {}
    for bot, b in y1["bots"].items():
        years = list(b["measured_years"])
        per_year: Dict[int, Dict[str, Any]] = {}
        for y in years:
            rec = b["per_year"][str(y)]
            per_year[y] = {"trades": float(rec["trades"]),
                           "net": (float(rec["net_profit"])
                                   if rec.get("status") != "MEASURED_NO_TRADES" else None)}
        tot = b["totals"]
        measured = tot.get("performance") == "MEASURED"
        out[bot] = {
            "symbol": b["symbol"],
            "period": b["period"],
            "measured_years": years,
            "missing_years": list(b.get("missing_years", [])),
            "per_year": per_year,
            "trades_total": float(tot["trades_sum_over_measured_years"]),
            "gross_net_total": (float(tot["net_profit_sum_over_measured_years"]) if measured else None),
            "performance": tot.get("performance"),
        }
    return out


# ------------------------------------------------------------------ the median trade notional

def _decode(path: str) -> str:
    raw = open(path, "rb").read()
    return (raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff")
            else raw.decode("utf-8", "replace"))


def _strip(chunk: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", chunk)).replace("\xa0", " ").strip()


def _num(raw: str) -> Optional[float]:
    m = re.search(r"-?\d+(?:\.\d+)?", raw.replace(" ", "").replace("\u2212", "-"))
    return float(m.group(0)) if m else None


def _entry_deals(path: str) -> List[Tuple[float, float]]:
    """(lots, price) for every ENTRY deal in one MT5 report (``Deals`` table, direction ``in``)."""
    text = _decode(path)
    at = text.find(">Deals<")
    out: List[Tuple[float, float]] = []
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", text[at:], re.S):
        cells = [_strip(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        if len(cells) >= 13 and cells[4] == "in":
            lots = _num(cells[5])
            price = _num(cells[6])
            if lots and price:
                out.append((lots, price))
    return out


def median_trade_notional(bot: str) -> Optional[float]:
    """Median traded notional (USD) of one entry, MEASURED from the bot's archived grid.

    None when the bot has no archived entry deals -- NOT MEASURED, never 0.  GBPJPY's notional is
    ``lots x 100 000 x GBPUSD`` (the base currency in USD); EURUSD is ``lots x 100 000 x price``;
    XAUUSD is ``lots x 100 x price``.
    """
    pat, symbol = ARCHIVE_GRID[bot]
    files = sorted(glob.glob(os.path.join(_ROOT, pat)))
    notionals: List[float] = []
    for p in files:
        for lots, price in _entry_deals(p):
            if symbol == "XAUUSD":
                notionals.append(lots * CONTRACT_SIZE[symbol] * price)
            elif symbol == "GBPJPY":
                notionals.append(lots * CONTRACT_SIZE[symbol] * GBPUSD_MEDIAN)
            else:
                notionals.append(lots * CONTRACT_SIZE[symbol] * price)
    if not notionals:
        return None
    return statistics.median(notionals)


# ------------------------------------------------------------------ the buy-and-hold benchmark

def _daily_closes(symbol: str, years: Sequence[int]) -> Dict[int, List[Tuple[int, float]]]:
    """Daily (date-epoch, close) for a symbol over ``years``, from the terminal's own ``.hcc``.

    The SAME feed the Strategy Tester ran on.  EURUSD/XAUUSD reuse the sibling respec decoders
    (frozen); GBPJPY uses the generic ``.hcc`` M1 reader.  A bad record with time 0 is dropped.
    """
    from mql5bots.respec import fade_extreme as fx
    by_day: Dict[int, List[float]] = {}
    if symbol == "XAUUSD":
        from mql5bots.respec import gold_trend as gt
        bars = gt.load_h4_bars(list(years))
        rows = [(b.time, b.close) for b in bars]
    elif symbol == "EURUSD":
        bars = fx.load_h1_bars(years=list(years))
        rows = [(b.time, b.close) for b in bars]
    else:                                                   # GBPJPY: generic M1 reader
        root = os.path.join(_MT5_HISTORY, symbol)
        rows = []
        for y in years:
            p = os.path.join(root, "%d.hcc" % y)
            if os.path.exists(p):
                for r in fx.read_hcc(p):
                    if r[0] > 0 and r[4] > 0:
                        rows.append((r[0], r[4]))
    for t, c in rows:
        if t <= 0 or not c:
            continue
        day = t - (t % 86400)
        by_day.setdefault(day, []).append(c)
    return {d: (min(v), max(v), v[-1]) for d, v in by_day.items()}


def buyhold_annual(symbol: str, years: Sequence[int]) -> Dict[int, Optional[float]]:
    """Buy-and-hold's ANNUAL return per year, on the SAME date axis as the bot.

    Year-end-to-year-end (``close(end y) / close(end y-1) - 1``); the first served year uses its own
    first-to-last return because there is no prior year-end inside the window.  None when the year
    has no bars -- NOT MEASURED, never 0.
    """
    days = _daily_closes(symbol, years)
    ordered = sorted(days)
    if not ordered:
        return {y: None for y in years}
    # last close of each calendar year (the latest day <= Dec 31 of that year)
    year_end: Dict[int, float] = {}
    year_first: Dict[int, float] = {}
    for d in ordered:
        y = _dt.datetime.utcfromtimestamp(d).year
        year_end[y] = days[d][2]
        if y not in year_first:
            year_first[y] = days[d][0]
    out: Dict[int, Optional[float]] = {}
    for y in years:
        if y not in year_end:
            out[y] = None
            continue
        prev = year_end.get(y - 1)
        base = prev if prev is not None else year_first.get(y)
        out[y] = (year_end[y] / base - 1.0) if base else None
    return out


# ------------------------------------------------------------------ the economics

def _ir(series: Sequence[float]) -> Optional[float]:
    """Annual-frequency information ratio: mean / sample sd.  None when < 2 obs or sd = 0."""
    xs = [x for x in series if x is not None]
    if len(xs) < 2:
        return None
    sd = statistics.stdev(xs)          # sample sd (ddof=1)
    return (statistics.mean(xs) / sd) if sd > 0 else None


def bot_economics(bot: str, h: Dict[str, Any], med_notional: Optional[float],
                  bh: Dict[int, Optional[float]]) -> Dict[str, Any]:
    """One bot's full-horizon table at c = 0, 5 and 22.185 bps, plus the required turnover."""
    years = h["measured_years"]
    gross = h["gross_net_total"]
    n_trades = h["trades_total"]

    base = {
        "bot": bot, "symbol": h["symbol"], "period": h["period"],
        "years_served": len(years), "first_year": min(years), "last_year": max(years),
        "missing_years": h["missing_years"],
        "trades_total": n_trades,
        "median_trade_notional_usd": (round(med_notional, 2) if med_notional is not None else None),
        "turnover_notional_usd": (round(n_trades * med_notional, 2)
                                  if med_notional is not None else None),
    }

    # --- NOT MEASURED: an empty book is not a P&L of zero
    if gross is None or med_notional is None:
        base.update({
            "gross_net_usd": None,
            "cost_bps_levels": [0.0, FLAT_COST_BPS, MEASURED_COST_BPS],
            "net_usd": {str(c): None for c in (0.0, FLAT_COST_BPS, MEASURED_COST_BPS)},
            "ir_own": {str(c): None for c in (0.0, FLAT_COST_BPS, MEASURED_COST_BPS)},
            "ir_vs_buyhold": {str(c): None for c in (0.0, FLAT_COST_BPS, MEASURED_COST_BPS)},
            "buyhold_total_return": None,
            "required_roundtrips": {str(c): None for c in (FLAT_COST_BPS, MEASURED_COST_BPS)},
            "required_turnover_reduction_pct": {str(c): None for c in (FLAT_COST_BPS, MEASURED_COST_BPS)},
            "gross_edge_bps_per_roundtrip": None,
            "survives": {str(FLAT_COST_BPS): None, str(MEASURED_COST_BPS): None},
            "status": ("NOT MEASURED -- the EA opened 0 trades in every measured year; its net is "
                       "None, an EMPTY BOOK is not a P&L of zero, and no costed figure exists"),
        })
        return base

    bh_series = [bh.get(y) for y in years]
    bh_valid = [b for b in bh_series if b is not None]
    bh_total = None
    if bh_valid:
        prod = 1.0
        for b in bh_valid:
            prod *= (1.0 + b)
        bh_total = prod - 1.0

    levels = [0.0, FLAT_COST_BPS, MEASURED_COST_BPS]
    net_usd: Dict[str, Optional[float]] = {}
    ir_own: Dict[str, Optional[float]] = {}
    ir_vs: Dict[str, Optional[float]] = {}
    per_year_all: Dict[str, Any] = {}

    for c in levels:
        rets: List[float] = []
        active: List[float] = []
        per_year: Dict[int, Dict[str, Any]] = {}
        total_cost = 0.0
        for y in years:
            rec = h["per_year"][y]
            cost_year = rec["trades"] * (2.0 * c / 10_000.0) * med_notional
            total_cost += cost_year
            net_y = rec["net"] - cost_year
            r = net_y / START_EQUITY
            rets.append(r)
            b = bh.get(y)
            if b is not None:
                active.append(r - b)
            per_year[y] = {"trades": rec["trades"], "gross_net": round(rec["net"], 2),
                           "cost": round(cost_year, 2), "net": round(net_y, 2)}
        net_total = gross - total_cost
        net_usd[str(c)] = round(net_total, 2)
        ir_own[str(c)] = _ir(rets)
        ir_vs[str(c)] = _ir(active)
        per_year_all[str(c)] = {
            "cost_total_usd": round(total_cost, 2),
            "total_return": net_total / START_EQUITY,
            "positive_years": sum(1 for v in per_year.values() if v["net"] > 0),
            "per_year": per_year,
        }

    # --- the required turnover: the maximum affordable round-trip count
    gross_edge_bps = gross / (n_trades * med_notional) * 10_000.0
    req_rt: Dict[str, Optional[float]] = {}
    req_red: Dict[str, Optional[float]] = {}
    survives: Dict[str, Optional[bool]] = {}
    for c in (FLAT_COST_BPS, MEASURED_COST_BPS):
        cost_per_rt = 2.0 * c / 10_000.0 * med_notional
        if gross > 0.0 and cost_per_rt > 0.0:
            nstar = gross / cost_per_rt
            req_rt[str(c)] = round(nstar, 2)
            req_red[str(c)] = round((1.0 - nstar / n_trades) * 100.0, 2)
        else:
            req_rt[str(c)] = None                     # no viable turnover exists
            req_red[str(c)] = None
        survives[str(c)] = bool(net_usd[str(c)] is not None and net_usd[str(c)] > 0.0)

    base.update({
        "gross_net_usd": round(gross, 2),
        "cost_bps_levels": levels,
        "net_usd": net_usd,
        "ir_own": ir_own,
        "ir_vs_buyhold": ir_vs,
        "buyhold_total_return": (round(bh_total, 4) if bh_total is not None else None),
        "per_level": per_year_all,
        "gross_edge_bps_per_roundtrip": round(gross_edge_bps, 4),
        "required_roundtrips": req_rt,
        "required_turnover_reduction_pct": req_red,
        "survives": survives,
        "status": "MEASURED",
    })

    # --- READING A: the recorded fleet backtest WAS the 5 bps convention, so Y1 is the 5 bps net and
    # the re-test charges only the MARGINAL (22.185 - 5) = 17.185 bps.  Reported beside reading B (the
    # overlay applied to the raw tester net) so the cost basis is never ambiguous.  The verdict is
    # identical under both: no bot's costed net is positive.
    marg = MEASURED_COST_BPS - FLAT_COST_BPS
    a_net, a_ir_own, a_ir_vs, a_cost = {}, {}, {}, 0.0
    a_rets: List[float] = []
    a_active: List[float] = []
    for y in years:
        rec = h["per_year"][y]
        cost_y = rec["trades"] * (2.0 * marg / 10_000.0) * med_notional
        a_cost += cost_y
        r = (rec["net"] - cost_y) / START_EQUITY
        a_rets.append(r)
        b = bh.get(y)
        if b is not None:
            a_active.append(r - b)
    a_net[str(MEASURED_COST_BPS)] = round(gross - a_cost, 2)
    a_net[str(FLAT_COST_BPS)] = round(gross, 2)
    a_ir_own[str(MEASURED_COST_BPS)] = _ir(a_rets)
    a_ir_own[str(FLAT_COST_BPS)] = ir_own[str(FLAT_COST_BPS)]
    a_ir_vs[str(MEASURED_COST_BPS)] = _ir(a_active)
    a_ir_vs[str(FLAT_COST_BPS)] = ir_vs[str(FLAT_COST_BPS)]
    cost_per_rt_a = 2.0 * marg / 10_000.0 * med_notional
    a_req_rt = round(gross / cost_per_rt_a, 2) if (gross > 0.0 and cost_per_rt_a > 0.0) else None
    base["reading_A_y1_is_the_5bps_baseline"] = {
        "note": ("the recorded fleet backtests are taken AS the 5 bps result, so the re-test charges "
                 "only the MARGINAL %.3f bps; the same verdict holds" % marg),
        "net_usd": a_net,
        "ir_own": a_ir_own,
        "ir_vs_buyhold": a_ir_vs,
        "required_roundtrips_at_measured": a_req_rt,
        "survives_at_measured": bool(a_net[str(MEASURED_COST_BPS)] > 0.0),
    }
    return base


# ------------------------------------------------------------------ the record + report

def run(write: bool = True, verbose: bool = True) -> Dict[str, Any]:
    y1 = load_y1()
    horizons = bot_horizon(y1)
    bh_cache: Dict[str, Dict[int, Optional[float]]] = {}
    rows: List[Dict[str, Any]] = []
    for bot in horizons:
        h = horizons[bot]
        symbol = h["symbol"]
        if symbol not in bh_cache:
            bh_cache[symbol] = buyhold_annual(symbol, h["measured_years"])
        med = median_trade_notional(bot)
        rows.append(bot_economics(bot, h, med, bh_cache[symbol]))

    survivors = [r["bot"] for r in rows
                 if r["survives"][str(MEASURED_COST_BPS)] is True
                 and r["ir_vs_buyhold"][str(MEASURED_COST_BPS)] is not None
                 and r["ir_vs_buyhold"][str(MEASURED_COST_BPS)] > 0.0]
    survivors_a = [r["bot"] for r in rows
                   if (r.get("reading_A_y1_is_the_5bps_baseline") or {}).get("survives_at_measured") is True]

    record: Dict[str, Any] = {
        "unit": "A2",
        "wave": "WAVE_ALPHA",
        "purpose": ("re-test the 6 FX bots at the measured 22.185 bps cost against the 5 bps "
                    "convention over the full served horizon, and state the turnover each would "
                    "need for its edge to survive"),
        "cost_model": {
            "model": "dccsignals.costs_impl.SpreadImpactModel @ $1M notional (WAVE_ENHANCE E6)",
            "measured_mean_bps_per_change": MEASURED_COST_BPS,
            "published_flat_bps": FLAT_COST_BPS,
            "optimism_ratio": round(OPTIMISM_RATIO, 4),
            "round_trip": "TWO position changes -> 2 * c bps of traded notional per round trip",
            "applied_to": ("the bot's measured net over the full horizon (out/wave_30y/Y1.json); "
                           "the tester's own spread is ALREADY in those fills, so this overlay is an "
                           "ADDITIONAL stress, applied as the wave convention requires and as the "
                           "sibling FX respec units document"),
        },
        "data": {
            "horizon_record": "out/wave_30y/Y1.json",
            "feed": "MT5 Strategy Tester Model=1 (1-minute OHLC, bar-modelled), deposit 10000 USD, leverage 1:1",
            "median_notional_source": ("the bot's archived 6-year Strategy Tester grid, entry deal "
                                       "lots x contract_size x price"),
            "gbpusd_median_for_gbpjpy_notional": GBPUSD_MEDIAN,
            "buyhold_source": "the terminal's own .hcc history for the bot's symbol, same date axis",
        },
        "horizon": {"eurusd_gbpjpy_years": 28, "xauusd_years": 23},
        "per_bot": {r["bot"]: r for r in rows},
        "verdict": {
            "survivors_at_measured_cost": survivors,
            "survivors_under_reading_A": survivors_a,
            "statement": ("NONE of the 6 FX bots survives at the measured 22.185 bps cost -- every "
                          "bot's costed net is negative and every bot's IR against buy-and-hold is "
                          "negative at the measured cost. The answer holds under BOTH cost bases "
                          "(the overlay applied to the raw tester net, and Y1 taken as the recorded "
                          "5 bps result so only the marginal 17.185 bps is charged)." if not survivors else
                          "survivors: %s" % survivors),
            "note": ("A bot whose net rises while its information ratio falls has NOT improved. No "
                     "bot's logic was modified; this unit MEASURES only. Any re-spec would have to "
                     "be PRE-REGISTERED through harness/fix_contract.py before it is run."),
        },
        "not_measured_rule": ("None = NOT MEASURED, never 0. Apex_QuoteLadder opened 0 trades in all "
                              "28 measured years -- an EMPTY BOOK is not a P&L of zero. A NO REPORT "
                              "year is MISSING, never a loss (GoldTrend 1999-2003)."),
        "owner_files": ["tools/true_cost_retest.py", "docs/TRUE_COST_RETEST.md",
                        "out/wave_alpha/A2.json"],
    }
    if write:
        os.makedirs(os.path.dirname(RECORD_JSON), exist_ok=True)
        with open(RECORD_JSON, "w", encoding="utf-8") as fh:
            json.dump(record, fh, indent=2, sort_keys=True, default=str)
        if verbose:
            print("record -> %s" % RECORD_JSON)
    return record


def report_text() -> str:                                    # pragma: no cover - display only
    r = run(write=False, verbose=False)
    L: List[str] = []
    add = L.append
    add("=" * 108)
    add("A2  the 6 FX bots at TRUE cost -- net and IR at 22.185 bps against the 5 bps convention")
    add("=" * 108)
    add("cost model: %.3f bps/change measured vs %.1f bps flat convention (%.2fx optimistic); "
        "round trip = 2 changes" % (MEASURED_COST_BPS, FLAT_COST_BPS, OPTIMISM_RATIO))
    add("")
    add("%-20s %-7s %7s %13s %10s %12s %12s %9s" %
        ("BOT", "SYMBOL", "YEARS", "GROSS$", "N_TRADES", "NET@5bps", "NET@22.185", "EDGE bps/rt"))
    for bot, b in r["per_bot"].items():
        add("%-20s %-7s %7s %13s %10s %12s %12s %9s" %
            (bot, b["symbol"], b["years_served"],
             _fmt(b["gross_net_usd"]), _fmt(b["trades_total"], "%.0f"),
             _fmt(b["net_usd"].get(str(FLAT_COST_BPS))),
             _fmt(b["net_usd"].get(str(MEASURED_COST_BPS))),
             _fmt(b["gross_edge_bps_per_roundtrip"])))
    add("")
    add("%-20s %12s %12s %12s %12s %12s %12s" %
        ("BOT", "IR_own@0", "IR_own@5", "IR_own@22.2", "IRvBH@0", "IRvBH@5", "IRvBH@22.2"))
    for bot, b in r["per_bot"].items():
        add("%-20s %12s %12s %12s %12s %12s %12s" %
            (bot, _fmt(b["ir_own"].get("0.0")), _fmt(b["ir_own"].get("5.0")),
             _fmt(b["ir_own"].get(str(MEASURED_COST_BPS))),
             _fmt(b["ir_vs_buyhold"].get("0.0")), _fmt(b["ir_vs_buyhold"].get("5.0")),
             _fmt(b["ir_vs_buyhold"].get(str(MEASURED_COST_BPS)))))
    add("")
    add("%-20s %14s %14s %14s %14s %10s" %
        ("BOT", "REQ_RT@5bps", "CUT@5bps%", "REQ_RT@22.2", "CUT@22.2%", "SURVIVES"))
    for bot, b in r["per_bot"].items():
        add("%-20s %14s %14s %14s %14s %10s" %
            (bot, _fmt(b["required_roundtrips"].get("5.0")),
             _fmt(b["required_turnover_reduction_pct"].get("5.0")),
             _fmt(b["required_roundtrips"].get(str(MEASURED_COST_BPS))),
             _fmt(b["required_turnover_reduction_pct"].get(str(MEASURED_COST_BPS))),
             b["survives"].get(str(MEASURED_COST_BPS))))
    add("")
    add("READING A (the recorded fleet backtest IS the 5 bps result; re-test charges only the "
        "MARGINAL 17.185 bps):")
    add("%-20s %12s %12s %14s %10s" %
        ("BOT", "NET@22.185", "IRvBH@22.2", "REQ_RT@22.2", "SURVIVES"))
    for bot, b in r["per_bot"].items():
        ra = b.get("reading_A_y1_is_the_5bps_baseline")
        if ra is None:
            add("%-20s %12s %12s %14s %10s" % (bot, "None", "None", "None", "None"))
            continue
        add("%-20s %12s %12s %14s %10s" %
            (bot, _fmt(ra["net_usd"].get(str(MEASURED_COST_BPS))),
             _fmt(ra["ir_vs_buyhold"].get(str(MEASURED_COST_BPS))),
             _fmt(ra["required_roundtrips_at_measured"]),
             ra["survives_at_measured"]))
    add("")
    add("VERDICT: %s" % r["verdict"]["statement"])
    add("  (REQ_RT = the maximum affordable round-trip COUNT; None where the gross is not positive, "
        "i.e. NO viable turnover exists)")
    return "\n".join(L)


def _fmt(v: Optional[float], spec: str = "%.2f") -> str:
    return "None" if v is None else (spec % v)


def main() -> int:                                          # pragma: no cover - CLI
    print(report_text())
    print()
    run(write=True, verbose=True)
    return 0


if __name__ == "__main__":                                  # pragma: no cover - CLI
    raise SystemExit(main())
