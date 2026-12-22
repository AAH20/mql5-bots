#!/usr/bin/env python3
"""WAVE_PARAMS / R52 -- the weekend-gap continuation hypothesis, tested ONCE.

PRE-REGISTRATION. This module is the pre-registration. The rule below was written down, and
this file was complete, before any return series was computed on this history. Nothing in it
is selected: there is no parameter, no filter on the gap size, no stop, no target, no
instrument choice left open, and no second configuration. One hypothesis, one estimator, one
run. The bar is R6: at n_trials = 1 the deflated-Sharpe acceptance statistic is 1.000 and the
maximum passing trial count is 3, so a single pre-declared test faces a far lower bar than
anything re-searched -- which is the entire reason it is worth running at all.

THE HYPOTHESIS (declared, not modifiable here): in FX, the weekend gap -- the move from
Friday's last close to the next trading day's open -- tends to CONTINUE rather than reverse,
because the gap aggregates weekend information flow that is not fully priced at the open.
Only the continuation direction is the claim. The reversal direction is run as the negative
control, and it is the exact arithmetic mirror of the continuation series by construction
(sign flip per event), which is stated rather than presented as independent evidence.

THE RULE (the whole rule):
    gap_bps = (open_next / close_prev - 1) * 1e4
    if gap_bps > 0: LONG at open_next, exit at close_next
    if gap_bps < 0: SHORT at open_next, exit at close_next
    one position at a time, 1.00 lot equivalent, no stop, no target, exit is the same-day close.

DEFINITIONS THAT HAD TO BE FIXED BEFORE THE RUN (they are data definitions, not tuneable
parameters, and each is reported with the count it excludes):

  * DAY BOUNDARY, explicit: a day is the server wall-clock calendar day, ``ts - (ts % 86400)``
    on the .hcc timeline. It is not exchange midnight and not UTC; it is the broker server's
    midnight, which is the only clock the history is stamped in. Because BOTH endpoints of the
    gap are read off the same clock a constant offset cancels out of the ratio, so the gap
    itself is invariant to the server offset; the absolute open/close times are not, and are
    not used as such.
  * TRADING DAY: a day whose M1 bar count is at least half the median bar count of days in the
    same calendar year, floored at 1. This exists because the history changes resolution by
    segment -- EURUSD 1997-1998 arrives as ONE bar per day, US500 to 2015 likewise, US500 2016
    arrives hourly -- and because holiday stubs (a 40-minute Christmas Eve) are not sessions
    whose open and close mean what the hypothesis means. Floored at 1, so daily-resolution
    segments keep every day. Excluded days are counted, never silently dropped.
  * WEEKEND EVENT: two CONSECUTIVE trading days (consecutive in the sequence of qualifying
    days, so a missing midweek day breaks the pair) where the earlier is a Friday, the later is
    a Monday, and the calendar distance is at least 2 days. A Friday followed by a Sunday
    session, or by a Tuesday because Monday was a stub, is not a Monday-open event and is
    counted separately as excluded -- it is not traded.
  * UNIVERSE: the five FX pairs the programme holds M1 history for. XAUUSD and US500 are
    metals and an equity index, and the hypothesis is stated about FX; they are marked out of
    universe and NOT TESTED rather than quietly folded into a pooled number.
  * COST: the venue round-trip cost of 0.178 bps (R8/R27), charged once per event, deducted
    from the reported net. A flat zero-gap event has no direction and is excluded and counted.
  * POOLED INFERENCE: pool all events across pairs. Events in the same weekend are the same
    macro shock across five dollar legs, so the pooled naive t overstates precision. The
    pooled standard error is therefore reported both naive and clustered by weekend date
    (CR1: G/(G-1) * sum_g (S_g - n_g*mu)^2 / N^2), and the VERDICT is read off the clustered
    t, declared here, before the numbers, as the conservative one.

WHAT WOULD MAKE THIS A SEARCH (and is not done): a gap-size threshold, a magnitude filter, a
weekday variant, a volatility regime, a per-pair subset chosen after seeing the signs, a
different exit. If the answer is null, the answer is null.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/weekend_gap.py [--write] [--symbols A,B]
"""
from __future__ import annotations

import argparse
import datetime
import json
import math
import os
import statistics
import sys
from typing import Any, Dict, List, Optional, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for _p in (os.path.join(_ROOT, "src"), _ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from mql5bots.respec.session_break import parse_hcc_m1      # noqa: E402

HIST = os.path.expanduser(
    "~/Library/Application Support/net.metaquotes.wine.metatrader5/drive_c/"
    "Program Files/MetaTrader 5/Bases/MetaQuotes-Demo/history")
OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R52_weekend_gap.json")

#: the declared universe: FX only, the pairs this programme holds minute history for
UNIVERSE = ["EURUSD", "GBPUSD", "USDCHF", "USDJPY", "GBPJPY"]
#: present in the history, deliberately NOT part of this test
OUT_OF_UNIVERSE = {
    "XAUUSD": "gold, not an FX pair; the hypothesis is stated about FX -- NOT TESTED",
    "US500": "equity index CFD, not an FX pair; the hypothesis is stated about FX -- NOT TESTED",
}

#: the noisy-price band per instrument, declared (see session_break.PRICE_BAND)
RANGE = {"EURUSD": (0.5, 2.0), "GBPUSD": (0.5, 2.0), "USDCHF": (0.5, 2.0),
         "GBPJPY": (40.0, 400.0), "USDJPY": (80.0, 220.0),
         "XAUUSD": (400.0, 6000.0), "US500": (200.0, 8000.0)}

SECONDS_PER_DAY = 86400
MIN_GAP_DAYS = 2             # a weekend is at least Friday -> Monday
FULL_DAY_FRACTION = 0.5      # a day holds >= half the year's median bar count
COST_BPS_ROUND_TRIP = 0.178  # R8/R27 venue round-trip
T_CRIT = 1.96
FRIDAY, MONDAY = 4, 0


# --------------------------------------------------------------------------- bars

def _day_key(ts: int) -> int:
    """Server wall-clock midnight for a bar timestamp. Explicit, not implied by a resampler."""
    return ts - (ts % SECONDS_PER_DAY)


def _day_rows(symbol: str) -> Dict[int, List[float]]:
    """Aggregate the symbol's M1 .hcc history into server-day OHLC.

    Returns ``{day_key: [open, high, low, close, bars, first_ts, last_ts]}``. A day's open is
    the first bar's open and its close is the last bar's close, which is what the rule trades.
    """
    folder = os.path.join(HIST, symbol)
    if not os.path.isdir(folder):
        return {}
    days: Dict[int, List[float]] = {}
    for name in sorted(os.listdir(folder)):
        if not name.endswith(".hcc"):
            continue
        path = os.path.join(folder, name)
        try:
            rows = parse_hcc_m1(path, price_range=RANGE.get(symbol, (0.5, 2.0)))
        except Exception as exc:                    # a file this reader cannot parse is NOT data
            print("  %s: skipped %s (%s)" % (symbol, name, exc), file=sys.stderr)
            continue
        for row in rows:
            try:
                ts, op, hi, lo, cl = int(row[0]), float(row[1]), float(row[2]), float(row[3]), float(row[4])
            except (TypeError, ValueError, IndexError):
                continue
            if op <= 0.0 or cl <= 0.0:
                continue
            key = _day_key(ts)
            cur = days.get(key)
            if cur is None:
                days[key] = [op, hi, lo, cl, 1.0, float(ts), float(ts)]
            else:
                cur[1] = max(cur[1], hi)
                cur[2] = min(cur[2], lo)
                cur[3] = cl
                cur[4] += 1.0
                cur[5] = min(cur[5], float(ts))
                cur[6] = max(cur[6], float(ts))
    return days


def _full_days(symbol: str, days: Dict[int, List[float]]) -> Tuple[List[int], Dict[str, Any]]:
    """Apply the declared full-day gate, per calendar year, and report what it removed."""
    if not days:
        return [], {"status": "NOT MEASURED -- no days parsed"}
    by_year: Dict[int, List[float]] = {}
    for key, row in days.items():
        by_year.setdefault(datetime.datetime.utcfromtimestamp(key).year, []).append(row[4])
    medians = {yr: statistics.median(counts) for yr, counts in by_year.items()}
    kept: List[int] = []
    dropped = 0
    resolutions: Dict[str, Any] = {}
    for key in sorted(days):
        yr = datetime.datetime.utcfromtimestamp(key).year
        need = max(1.0, FULL_DAY_FRACTION * medians[yr])
        if days[key][4] >= need:
            kept.append(key)
        else:
            dropped += 1
        slot = resolutions.get(str(yr))
        if slot is None:
            resolutions[str(yr)] = {"median_bars_per_day": medians[yr], "days": 1}
        else:
            slot["days"] += 1
    meta = {
        "days_parsed": len(days),
        "days_kept": len(kept),
        "days_dropped_as_partial": dropped,
        "bars_per_day_median_by_year": {yr: resolutions[yr]["median_bars_per_day"]
                                        for yr in sorted(resolutions)},
        "resolution_note": "1 bar/day = the history arrives as daily bars; ~24 = hourly; "
                           "~1440 = minute",
    }
    return kept, meta


def _events(symbol: str, days: Dict[int, List[float]], kept: List[int]) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Build the declared weekend-gap events. No filtering beyond the declared definitions."""
    events: List[Dict[str, Any]] = []
    excluded = {"prev_not_friday": 0, "next_not_monday": 0,
                "flat_gap_no_direction": 0, "next_is_sunday_session": 0}
    for i in range(len(kept) - 1):
        prev_key, next_key = kept[i], kept[i + 1]
        prev_dt = datetime.datetime.utcfromtimestamp(prev_key)
        next_dt = datetime.datetime.utcfromtimestamp(next_key)
        gap_days = int(round((next_key - prev_key) / float(SECONDS_PER_DAY)))
        if gap_days < MIN_GAP_DAYS:
            continue                    # an ordinary overnight, not a weekend at all
        if prev_dt.weekday() != FRIDAY:
            excluded["prev_not_friday"] += 1
            continue
        if next_dt.weekday() != MONDAY:
            if next_dt.weekday() == 6:
                excluded["next_is_sunday_session"] += 1
            excluded["next_not_monday"] += 1
            continue
        fri_close = days[prev_key][3]
        mon_open = days[next_key][0]
        mon_close = days[next_key][3]
        if fri_close <= 0.0 or mon_open <= 0.0 or mon_close <= 0.0:
            continue
        gap_bps = (mon_open / fri_close - 1.0) * 1e4
        if gap_bps == 0.0:
            excluded["flat_gap_no_direction"] += 1
            continue
        day_ret_bps = (mon_close / mon_open - 1.0) * 1e4
        direction = 1.0 if gap_bps > 0.0 else -1.0
        events.append({
            "symbol": symbol,
            "friday": prev_dt.strftime("%Y-%m-%d"),
            "monday": next_dt.strftime("%Y-%m-%d"),
            "gap_days": gap_days,
            "gap_bps": gap_bps,
            "day_ret_bps": day_ret_bps,
            "signed_bps": direction * day_ret_bps,   # the continuation trade
            "direction": "long" if direction > 0 else "short",
            "monday_bars": int(days[next_key][4]),
            "friday_bars": int(days[prev_key][4]),
        })
    return events, excluded


# --------------------------------------------------------------------------- statistics

def _dist(values: List[float]) -> Dict[str, Any]:
    """Size distribution of a series, in its own units. None when empty -- never 0."""
    if not values:
        return {"n": 0, "status": "NOT MEASURED -- no observations"}
    ordered = sorted(values)
    n = len(ordered)

    def pct(p: float) -> float:
        idx = min(n - 1, max(0, int(round(p * (n - 1)))))
        return ordered[idx]

    return {
        "n": n,
        "mean": statistics.mean(ordered),
        "sd": statistics.stdev(ordered) if n > 1 else None,
        "median": statistics.median(ordered),
        "p10": pct(0.10),
        "p90": pct(0.90),
        "min": ordered[0],
        "max": ordered[-1],
    }


def _mean_stats(values: List[float], cost: float) -> Dict[str, Any]:
    """Mean, standard error, t, win rate and the net of the declared round-trip cost."""
    n = len(values)
    if n < 2:
        return {"n": n, "status": "NOT MEASURED -- fewer than 2 observations"}
    mu = statistics.mean(values)
    sd = statistics.stdev(values)
    se = sd / math.sqrt(n)
    wins = sum(1 for v in values if v > 0.0)
    losses = sum(1 for v in values if v < 0.0)
    return {
        "n": n,
        "mean_bps": mu,
        "sd_bps": sd,
        "se_bps": se,
        "t_stat": (mu / se) if se > 0 else None,
        "win_rate": (wins / float(n)),
        "wins": wins,
        "losses": losses,
        "ties": n - wins - losses,
        "net_of_cost_bps": mu - cost,
        "cost_bps": cost,
    }


def _clustered(values: List[float], clusters: List[str], cost: float) -> Dict[str, Any]:
    """CR1 standard error of the mean, clustered by weekend date, plus the mirrored control."""
    n = len(values)
    if n < 2:
        return {"n": n, "status": "NOT MEASURED -- fewer than 2 observations"}
    mu = statistics.mean(values)
    groups: Dict[str, List[float]] = {}
    for v, c in zip(values, clusters):
        groups.setdefault(c, []).append(v)
    g = len(groups)
    if g < 2:
        return {"n": n, "clusters": g, "status": "NOT MEASURED -- fewer than 2 clusters"}
    total = 0.0
    for members in groups.values():
        resid = sum(members) - len(members) * mu
        total += resid * resid
    var = (g / float(g - 1)) * total / float(n * n)
    se = math.sqrt(var)
    return {
        "n": n,
        "clusters": g,
        "mean_bps": mu,
        "se_clustered_bps": se,
        "t_clustered": (mu / se) if se > 0 else None,
        "net_of_cost_bps": mu - cost,
        "reversal_mean_bps": -mu,
        "reversal_t_clustered": (-mu / se) if se > 0 else None,
        "reversal_net_of_cost_bps": -mu - cost,
    }


# --------------------------------------------------------------------------- main

def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--symbols", default=None, help="debug subset; the recorded run uses UNIVERSE")
    args = ap.parse_args(argv)

    symbols = UNIVERSE if not args.symbols else [s.strip().upper() for s in args.symbols.split(",")]

    per_instrument: Dict[str, Any] = {}
    out_of_universe: Dict[str, Any] = {}
    pooled_values: List[float] = []
    pooled_clusters: List[str] = []
    pooled_gaps: List[float] = []

    for sym in symbols:
        print("reading %s ..." % sym, file=sys.stderr)
        days = _day_rows(sym)
        kept, meta = _full_days(sym, days)
        if not kept:
            per_instrument[sym] = {"symbol": sym, "status": "NOT MEASURED -- no usable days",
                                   "day_meta": meta}
            continue
        events, excluded = _events(sym, days, kept)
        if len(events) < 2:
            per_instrument[sym] = {"symbol": sym,
                                   "status": "NOT MEASURED -- %d weekend events" % len(events),
                                   "day_meta": meta, "excluded_pairs": excluded}
            continue
        signed = [e["signed_bps"] for e in events]
        gaps = [e["gap_bps"] for e in events]
        cont = _mean_stats(signed, COST_BPS_ROUND_TRIP)
        rev = _mean_stats([-v for v in signed], COST_BPS_ROUND_TRIP)
        first_year = datetime.datetime.utcfromtimestamp(kept[0]).year
        last_year = datetime.datetime.utcfromtimestamp(kept[-1]).year
        per_instrument[sym] = {
            "symbol": sym,
            "status": "MEASURED",
            "window": "%d-%d" % (first_year, last_year),
            "trading_days": len(kept),
            "day_meta": meta,
            "weekend_gaps": len(events),
            "gaps_positive": sum(1 for g in gaps if g > 0.0),
            "gaps_negative": sum(1 for g in gaps if g < 0.0),
            "gap_size_bps": _dist(gaps),
            "gap_days_distribution": _dist([float(e["gap_days"]) for e in events]),
            "monday_session_bars_median": statistics.median([e["monday_bars"] for e in events]),
            "excluded_pairs": excluded,
            "continuation": cont,
            "reversal_control": rev,
        }
        pooled_values.extend(signed)
        pooled_clusters.extend([e["monday"] for e in events])
        pooled_gaps.extend(gaps)

    for sym, why in OUT_OF_UNIVERSE.items():
        out_of_universe[sym] = {"symbol": sym, "status": "NOT TESTED", "reason": why}

    pooled_naive = _mean_stats(pooled_values, COST_BPS_ROUND_TRIP)
    pooled = _clustered(pooled_values, pooled_clusters, COST_BPS_ROUND_TRIP)

    measured = [s["continuation"] for s in per_instrument.values()
                if s.get("status") == "MEASURED"]
    pos_pairs = sum(1 for c in measured if (c.get("mean_bps") or 0.0) > 0.0)

    t_used = pooled.get("t_clustered")
    mean_used = pooled.get("mean_bps")
    if t_used is None or mean_used is None:
        verdict = "NOT MEASURED -- the pooled series could not be estimated."
        continues = None
    elif t_used >= T_CRIT and mean_used > 0.0:
        continues = True
        verdict = ("THE WEEKEND GAP CONTINUES. Pooled over %d events across %d FX pairs the "
                   "continuation trade is %+.3f bps (clustered t %.2f, naive t %.2f), "
                   "%.3f bps net of the 0.178 bps round trip. The sign is as declared: a positive "
                   "gap is bought, a negative gap is sold, and it pays."
                   % (pooled.get("n") or 0, len(measured), mean_used, t_used,
                      pooled_naive.get("t_stat") or 0.0,
                      (mean_used - COST_BPS_ROUND_TRIP)))
    elif t_used <= -T_CRIT:
        continues = False
        verdict = ("THE GAP REVERSES, IT DOES NOT CONTINUE. Pooled continuation is %+.3f bps "
                   "(clustered t %.2f): the declared direction loses and the negative control -- "
                   "fade the gap -- is what pays, at %.3f bps net. The hypothesis is FALSIFIED "
                   "in the direction it was declared; reporting the fade as a result would be a "
                   "new hypothesis, not this one."
                   % (mean_used, t_used, (-mean_used - COST_BPS_ROUND_TRIP)))
    else:
        continues = None
        verdict = ("NULL. Pooled continuation is %+.3f bps (clustered t %.2f, naive t %.2f), "
                   "%+.3f bps net of cost, against a |t| >= 1.96 bar. The point estimate is "
                   "not distinguishable from zero at this sample size and the sign is not "
                   "judged: there is no measured weekend-gap continuation effect here, and no "
                   "variant was searched to manufacture one."
                   % (mean_used, t_used, pooled_naive.get("t_stat") or 0.0,
                      (mean_used - COST_BPS_ROUND_TRIP)))

    record: Dict[str, Any] = {
        "unit": "R52",
        "wave": "WAVE_PARAMS",
        "purpose": ("test ONE pre-registered hypothesis -- that FX weekend gaps continue -- to "
                    "establish whether the programme can certify a rule at a single-trial "
                    "statistical bar rather than the exhausted session-break search"),
        "question": ("does the move from Friday's last close to Monday's open continue through "
                     "Monday's session, or reverse?"),
        "hypothesis_pre_registered": True,
        "hypothesis": ("in FX, the weekend gap tends to CONTINUE rather than reverse, because "
                       "the gap aggregates weekend information flow that is not fully priced at "
                       "the open; the continuation direction is the claim, the reversal is the "
                       "negative control"),
        "rule_declared_before_result": True,
        "rule_declaration_note": ("the rule, the day definition, the gap definition, the "
                                  "universe, the cost and the decision statistic in this record "
                                  "were written into tools/weekend_gap.py before any return "
                                  "series was computed on this history; no parameter was "
                                  "searched, no variant was run, and no configuration was "
                                  "compared"),
        "trials_in_this_test": 1,
        "effect_on_family_trial_count": 1,
        "effect_on_family_trial_count_note": ("one pre-declared rule, one estimator, one run; "
                                             "the reversal series is the arithmetic mirror of "
                                             "the continuation series and adds no independent "
                                             "look at the data"),
        "single_trial_bar": {
            "source": "out/wave_params/R6_candidate_gate.json (cited, not re-measured here)",
            "n_trials": 1,
            "acceptance_statistic_at_one_trial": 1.0,
            "max_passing_trial_count": 3,
            "reading": ("a single pre-declared trial faces an acceptance bar of 1.000 and the "
                        "deflator passes at most 3 trials, which is why a one-shot test is "
                        "worth running where a re-search is not"),
        },
        "rule": {
            "gap_definition": "(monday_open / friday_close - 1) * 1e4",
            "entry": "if the gap is positive, LONG at Monday's open; if negative, SHORT",
            "exit": "Monday's close -- no stop, no target, no intraday management",
            "size": "1.00 lot equivalent (bps are directly comparable across instruments)",
            "positions": "one at a time per instrument; no pyramiding, no overlap",
            "conditions_added": "none",
        },
        "definitions": {
            "day_boundary": ("server wall-clock calendar day, ts - (ts % 86400) on the .hcc "
                             "timeline, NOT exchange midnight and NOT UTC; both ends of the gap "
                             "are read off the same clock so a constant server offset cancels "
                             "in the ratio"),
            "trading_day": ("a day holding at least %.1f x the median bar count of its calendar "
                            "year, floored at 1 bar (admits daily-resolution segments)"
                            % FULL_DAY_FRACTION),
            "weekend_event": ("two CONSECUTIVE qualifying trading days, earlier is Friday, later "
                              "is Monday, calendar distance >= %d days" % MIN_GAP_DAYS),
            "cost_bps_round_trip": COST_BPS_ROUND_TRIP,
            "cost_source": "R8/R27 venue round-trip spread, charged once per event",
            "flat_gap": "a zero gap has no direction; excluded and counted",
            "pooled_inference": ("standard error clustered by weekend date (CR1), because the "
                                 "five dollar legs share one weekend shock; the naive pooled t "
                                 "is reported beside it and the verdict is read off the "
                                 "clustered t, declared as the conservative statistic before "
                                 "the run"),
        },
        "universe": {
            "tested": symbols,
            "not_tested": out_of_universe,
            "rationale": "the hypothesis is stated about FX; metals and equity indices are a "
                         "different question and are not folded into the pooled number",
        },
        "per_instrument": per_instrument,
        "pooled": {
            "events": pooled.get("n"),
            "clusters_weekends": pooled.get("clusters"),
            "continuation": {
                "mean_bps": pooled.get("mean_bps"),
                "se_clustered_bps": pooled.get("se_clustered_bps"),
                "t_clustered": pooled.get("t_clustered"),
                "se_naive_bps": pooled_naive.get("se_bps"),
                "t_naive": pooled_naive.get("t_stat"),
                "sd_bps": pooled_naive.get("sd_bps"),
                "win_rate": pooled_naive.get("win_rate"),
                "net_of_cost_bps": pooled.get("net_of_cost_bps"),
            },
            "reversal_control": {
                "mean_bps": pooled.get("reversal_mean_bps"),
                "t_clustered": pooled.get("reversal_t_clustered"),
                "net_of_cost_bps": pooled.get("reversal_net_of_cost_bps"),
                "win_rate": (1.0 - (pooled_naive.get("win_rate") or 0.0)
                             - ((pooled_naive.get("ties") or 0) / float(pooled_naive.get("n") or 1)))
                            if pooled_naive.get("n") else None,
                "note": ("the exact arithmetic mirror of the continuation series (one position, "
                         "sign flipped per event), so it cannot be independent evidence -- it "
                         "exists to make the sign unambiguous"),
            },
            "gap_size_bps": _dist(pooled_gaps),
        },
        "pairs_with_positive_continuation": pos_pairs,
        "pairs_measured": len(measured),
        "decision_statistic": {
            "statistic": "pooled continuation mean / CR1 clustered standard error",
            "threshold": "|t| >= %.2f" % T_CRIT,
            "value": t_used,
            "clears_threshold": (None if t_used is None else abs(t_used) >= T_CRIT),
            "null_not_a_failure": ("a null result is a complete answer; the test is not "
                                   "re-run with a different configuration"),
        },
        "verdict": verdict,
        "verdict_short": (
            "NOT MEASURED" if t_used is None else
            ("continues: %+.3f bps, clustered t %.2f" % (mean_used, t_used) if continues
             else ("reverses: %+.3f bps, clustered t %.2f" % (mean_used, t_used)
                   if continues is False else
                   "null: %+.3f bps, clustered t %.2f" % (mean_used, t_used)))),
        "hypothesis_supported": continues,
        "not_measured_rule": ("None where a quantity cannot be computed; never 0. An instrument "
                              "or a field that could not be measured says NOT MEASURED and the "
                              "reason"),
        "provenance": {
            "bars": ("mql5bots.respec.session_break.parse_hcc_m1 over the MT5 .hcc M1 history, "
                     "aggregated to server-day OHLC in this module -- the day boundary is "
                     "applied here, explicitly, not inherited from a resampler"),
            "resampling": ("tools/portable_replication.py h1_bars() was read for the pattern; it "
                           "buckets by ts - (ts % 3600) and that same explicit-bucket discipline "
                           "is used here at 86400 seconds for days"),
            "history_root": HIST,
            "cost": "out/wave_params/R8_venue_spread.json / R27_fill_stress.json (0.178 bps)",
            "single_trial_bar": "out/wave_params/R6_candidate_gate.json",
            "write_scope": "this module wrote tools/weekend_gap.py and this record only",
        },
    }

    # ---- console report
    print()
    print("%-8s %6s %7s %6s %10s %10s %8s %8s %9s %9s" % (
        "symbol", "days", "gaps", "gap+", "gap med", "cont bps", "t", "win%", "net bps", "rev bps"))
    print("-" * 96)
    for sym in symbols:
        row = per_instrument.get(sym, {})
        if row.get("status") != "MEASURED":
            print("%-8s %s" % (sym, row.get("status")))
            continue
        c = row["continuation"]
        g = row["gap_size_bps"]
        print("%-8s %6d %7d %6d %10.2f %10.3f %8.2f %8.1f %9.3f %9.3f" % (
            sym, row["trading_days"], row["weekend_gaps"], row["gaps_positive"],
            g["median"], c["mean_bps"], c["t_stat"], c["win_rate"] * 100.0,
            c["net_of_cost_bps"], row["reversal_control"]["mean_bps"]))
    print("-" * 96)
    if pooled.get("mean_bps") is not None:
        print("POOLED  n=%d  weekends=%d  cont %+.3f bps (clustered se %.3f, t %.2f; naive t %.2f)"
              % (pooled["n"], pooled["clusters"], pooled["mean_bps"],
                 pooled["se_clustered_bps"], pooled["t_clustered"], pooled_naive["t_stat"]))
        print("        net %+.3f bps | reversal %+.3f bps (t %.2f, net %+.3f)"
              % (pooled["net_of_cost_bps"], pooled["reversal_mean_bps"],
                 pooled["reversal_t_clustered"], pooled["reversal_net_of_cost_bps"]))
    print()
    print("verdict:", record["verdict_short"])

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
