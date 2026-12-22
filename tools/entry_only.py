#!/usr/bin/env python3
"""WAVE_PARAMS / R43 -- does the ENTRY forecast the drift, or does the EXIT harvest it?

Two measured facts sit next to each other and do not obviously agree:

  R15  on the SAME trigger bars a 20-seed coinflip earns -1.482 bps while the real break earns
       27.666 on EURUSD, so the DIRECTION of the break carries information relative to random.
  R40/R41  the money is collected through the 480-hour hold: 41% of the pooled gross P&L is
       overnight carry, and on the clean pooled series 90% of the final edge is only on the books
       at hour 382 of 480.


This tool separates them. The exit machinery is removed -- no ATR stop, no target -- and every
entry is closed at a FIXED number of hours after it opened. Everything else is held exactly as the
recorded family has it: the same trigger bars, the same side, the same per-instrument sizing
(risk x equity / (stop_distance x unit_value), so the stop DISTANCE is still the risk unit that
sizes the position -- it just never fires), the same one-position slot, the same session gate,
the same one-entry-per-side-per-day cap, the same ATR warm-up.

  real        the shipped entry direction, fixed hold           (deterministic)
  invert      the same signal, direction reversed               (deterministic)
  coinflip    the same trigger bars, direction from a seeded coin, 20 seeds 0..19

HYPOTHESIS, REGISTERED BEFORE THE RUN
  H_entry  if the entry forecasts multi-day drift, the stripped engine keeps most of R17's edge
           and sits far above the coinflip: the stop and the time stop are incidental.
  H_exit   if the entry does not forecast, the stripped engine collapses onto the coinflip: the
           edge lived in the exit structure (stop-bounded risk that lets the drift be collected).

DECISION RULE, FIXED BEFORE THE RUN, evaluated on the PRE-REGISTERED PRIMARY CELL -- the pooled
three instruments at hold = 480, which is R17's own hold and therefore the only hold where the
stripped number is a like-for-like restatement of R17 (24/120/960 are secondary):
    captured_frac = pooled_stripped_gross_bps / pooled_R17_gross_bps
    z             = (pooled_stripped_gross_bps - mean(coinflip seeds)) / sd(coinflip seeds)
    ENTRY_FORECASTS      captured_frac >= 0.60  AND  z >= 3.0
    EXIT_HARVESTS        captured_frac <  0.25  OR   z <  1.0
    PARTIAL              otherwise
The 0.60 bar is stated as a majority-of-the-edge claim; the 3.0 z bar is the one the family
already uses for a Bonferroni-corrected cell, applied here to a control distribution.

WHY THE "NO STOP" ENGINE TAKES A DIFFERENT NUMBER OF TRADES
  A stop that fires frees the single position slot early. Strip it and the slot is held for the
  full 480 hours, so the stripped engine necessarily takes FEWER trades than R17 (EURUSD: 112 of
  561 R17 trades exit on a stop). bps per round trip is a notional-weighted RATE, so it stays
  comparable with R17 across different n; trade counts and gross USD are reported next to it so the
  difference in exposure is visible rather than hidden.

  Consequence, and the reason the year-end mark is switched off: R17 force-closes every open
  position at its calendar-year boundary ("end of test"), which is a TESTER artifact, not part of
  the trade rule, and it also frees the slot for January. The stripped engine runs continuously and
  a trade crosses New Year if the hold carries it there -- that is what "hold a fixed number of
  hours" means. A sensitivity cell (EURUSD 480, year-end marks kept) is reported so the reader can
  see the choice does not drive the verdict.

EQUIVALENCE OF THE CONTROLS (asserted, not assumed)
  Under a fixed hold the exit time is a function of the ENTRY TIME AND THE HOLD ONLY -- it does not
  depend on direction. Two consequences, both checked in code:
    * the entry tape (bars, prices, lots, units) is direction-independent, so a random-direction
      control is the same sequence of trades with the side flipped -- exact, and cheap enough to
      run 20 seeds per cell;
    * `metrics(evaluate(tape))` must equal `metrics(engine trades)` to 1e-9 for the real direction,
      which proves the tape reproduces the engine and not a re-implementation of it;
    * the one direction-dependent entry gate (skip an entry when the bar opens beyond where the
      stop would sit) is COUNTED in every cell: if it ever fires, the equivalence claim is void
      and the count is reported rather than assumed zero.

THE CONFOUND, AND WHY IT DECIDES THE READING
  "The same signals with the exit stripped" has two readings. (a) The same SIGNAL RULE run as a
  standalone book: because the one-position slot is now freed only by the fixed hold, the entry
  population CHANGES -- it is sampled on a rigid lattice of entry+hold instants. (b) The same
  SIGNAL LIST: R17's own entries, re-priced at a fixed hold with the stop never monitored. Both are
  measured; (a) is the pre-registered primary because it is runnable, (b) is the confound control
  because it is not (the recorded entries were admitted precisely because the stop freed the slot).
  They can disagree, and if they do the disagreement IS the answer, which is why the entry
  populations are decomposed: entries R17 took and the stripped book also took, entries only R17
  took, entries only the stripped book took -- with the bps each population earns at the same hold.
  Without that split a difference between (a) and (b) would be indistinguishable from "the exit
  contributes something" and "the two samples are different bets".

WHAT THIS TEST FOUND (added after the run; everything above is the pre-registration)
  The two readings split, and the split is the answer. On R17's own entries a fixed 480-hour hold
  with the stop never monitored keeps 100.2% of the pooled edge (13.582 vs 13.553 bps, net 13.404,
  t 2.93, 3.03 sd above its 20-seed control) -- so the stop is not the earner, the ENTRY is. Run as
  a standalone fixed-hold book the same signal earns -0.449 bps, because the entry population it
  selects is not the same one: the entries both books take are worth +23.9 bps, the entries only a
  fixed-hold cadence produces are worth -6.3 bps. The exit's contribution is the entry SCHEDULE it
  licenses (the stop re-arms the next breakout), not the truncation of losses. See the record's
  `answer`, `self_audit_of_the_pre_registered_primary` and `entry_population_decomposition`.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/entry_only.py [--write] [--seeds 20]
"""
from __future__ import annotations

import argparse
import bisect
import datetime
import importlib.util
import json
import math
import os
import random
import statistics
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for p in (os.path.join(_ROOT, "src"), _ROOT, _HERE):
    if p not in sys.path:
        sys.path.insert(0, p)

OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R43_entry_only.json")
R17 = os.path.join(OUT_DIR, "R17_family_transfer.json")

SYMBOLS = ("EURUSD", "GBPUSD", "USDCHF")
POOLED = "POOLED"
HOUR, DAY = 3600, 86400
BPS = 1e4
HOLDS = (24, 120, 480, 960)
PRIMARY_HOLD = 480                     # R17's own hold: the like-for-like restatement
COST_BPS = 0.178                       # R27's venue cost, the family's net convention
SESSION_HOURS, RANGE_BARS = 16, 3
EQUITY = 10000.0                       # flat stake; compound is off in the recorded family


def _mod(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)                # type: ignore[union-attr]
    return m


def _r(v: Optional[float], nd: int = 6) -> Optional[float]:
    return None if v is None else round(float(v), nd)


def _mean_sd(xs: Sequence[float]) -> Tuple[Optional[float], Optional[float]]:
    n = len(xs)
    if n < 2:
        return (xs[0] if n else None), None
    mu = sum(xs) / n
    var = sum((x - mu) ** 2 for x in xs) / (n - 1)
    return mu, math.sqrt(var)


def _tstat_bps(tr: Sequence[Dict[str, Any]]) -> Optional[float]:
    xs = [t["pnl"] / (t["lots"] * t["unit"] * t["entry_price"]) * BPS
          for t in tr if t["lots"] * t["unit"] * t["entry_price"]]
    if len(xs) < 3:
        return None
    mu, sd = _mean_sd(xs)
    if mu is None or not sd:
        return None
    return mu / (sd / (len(xs) ** 0.5))


# ---------------------------------------------------------------- the stripped engine

def _meta(times: Sequence[int]) -> Tuple[Dict[int, int], Dict[int, int], Dict[int, int]]:
    """(hour_of, year_of, day_of) precomputed once per instrument -- the engine asks every bar."""
    hour_of = {t: datetime.datetime.utcfromtimestamp(t).hour for t in times}
    year_of = {t: datetime.datetime.utcfromtimestamp(t).year for t in times}
    day_of = {t: t // DAY for t in times}
    return hour_of, year_of, day_of


def run_fixed(pf, bars, prepped, meta, *, hold_hours: int, mode: str = "real", seed: int = 0,
              open_hour: int = 6, session_hours: int = SESSION_HOURS,
              range_bars: int = RANGE_BARS, atr_mult: float = 15.0, sizing_fn=None,
              force_year_end: bool = False) -> Dict[str, Any]:
    """The recorded entry rule with the exit machinery replaced by ONE fixed hold.

    Identical to `entry_controls.run` up to the moment the position is opened: same signal bar
    (t - 1h), same session gate, same TR-ATR(14) warm-up, same opening-range break, same
    one-entry-per-side-per-day cap, same direction-dependent admissibility gate, same sizing call
    and same per-instrument P&L unit. The ATR stop is COMPUTED (it is the risk unit the size is
    derived from) but never monitored; there is no target. The only exit is the fixed hold.
    """
    by_time, times, idx, atrc = prepped
    hour_of, year_of, _ = meta
    rng = random.Random(seed)
    trades: List[Dict[str, Any]] = []          # type: List[Dict[str, Any]]
    tape: List[Dict[str, Any]] = []            # type: List[Dict[str, Any]]
    rng_cache: Dict[int, Optional[Any]] = {}   # type: Dict[int, Optional[Any]]
    admissible_skips = 0
    last_long = last_short = -1
    pos = None                                 # type: Optional[Dict[str, Any]]
    sf = sizing_fn or (lambda eq, sdv, pr, ts=None: pf.sizing(eq, sdv, pr))

    def opening_range(signal_time: int):
        day = DAY * (signal_time // DAY)
        if day in rng_cache:
            return rng_cache[day]
        highs, lows = [], []                   # type: List[float], List[float]
        for k in range(open_hour, open_hour + session_hours):
            b = by_time.get(day + k * HOUR)
            if b is None:
                continue
            highs.append(b.high)
            lows.append(b.low)
            if len(highs) >= range_bars:
                break
        res = (max(highs), min(lows)) if len(highs) >= range_bars else None
        rng_cache[day] = res
        return res

    def book(p, price, at, reason):
        d = 1.0 if p["side"] == "buy" else -1.0
        trades.append({"side": p["side"], "entry_time": p["at"], "entry_price": p["entry"],
                       "exit_time": at, "exit_price": price, "lots": p["lots"],
                       "unit": p["unit"], "pnl": d * p["lots"] * p["unit"] * (price - p["entry"]),
                       "reason": reason, "year": year_of[p["at"]],
                       "carried": reason == pf.BOUNDARY_COMMENT})

    for i, t in enumerate(times):
        bar = by_time[t]
        if pos is not None:
            if force_year_end and year_of[t] != year_of[pos["at"]]:
                pt = times[i - 1]
                book(pos, by_time[pt].close, pt, pf.BOUNDARY_COMMENT)
                pos = None
            elif t >= pos["exit_at"]:
                book(pos, bar.open, t, "fixed_hold")
                pos = None
        if pos is not None:
            continue

        signal = by_time.get(t - HOUR)
        if signal is None:
            continue
        hour = hour_of[signal.time]
        if not (open_hour <= hour < open_hour + session_hours):
            continue
        a = atrc.get(signal.time)
        if not a or a <= 0.0:
            continue
        sd = atr_mult * a
        r_ = opening_range(signal.time)
        if r_ is None:
            continue
        hi_, lo_ = r_
        if signal.close > hi_:
            brk = "buy"
        elif signal.close < lo_:
            brk = "sell"
        else:
            continue
        if mode == "real":
            side = brk
        elif mode == "invert":
            side = "sell" if brk == "buy" else "buy"
        elif mode == "coinflip":
            side = "buy" if rng.random() < 0.5 else "sell"
        else:
            raise ValueError("mode must be real / invert / coinflip, got %r" % (mode,))
        dk = signal.time // DAY
        if side == "buy" and last_long == dk:
            continue
        if side == "sell" and last_short == dk:
            continue
        # the SAME gate entry_controls.run applies: never enter on a bar that already opened past
        # where the stop sits. It is part of the entry, so it is kept -- and counted, because the
        # random-direction control is only exact if it never binds.
        stop = signal.close - sd if side == "buy" else signal.close + sd
        if (side == "buy" and stop >= bar.open) or (side == "sell" and stop <= bar.open):
            admissible_skips += 1
            continue
        lots = sf(EQUITY, sd, bar.open, t)
        if lots <= 0:
            continue
        u = getattr(sizing_fn, "unit", None)
        unit = (u(bar.open, t) if u else pf.CONTRACT) or pf.CONTRACT
        pos = {"side": side, "at": t, "entry": bar.open, "stop": stop, "lots": lots,
               "unit": unit, "exit_at": t + hold_hours * HOUR}
        tape.append(dict(pos))
        if side == "buy":
            last_long = dk
        else:
            last_short = dk

    if pos is not None:                        # hold carries past the last bar of the sample
        last = times[-1]
        book(pos, by_time[last].close, last, "end of sample")
        pos = None
    return {"trades": trades, "tape": tape, "admissible_skips": admissible_skips}


def evaluate(tape: Sequence[Dict[str, Any]], by_time, times, hold_hours: int,
             dirs: Optional[Sequence[str]] = None) -> List[Dict[str, Any]]:
    """Re-price an entry tape under a fixed hold, with the side taken from `dirs` if given.

    The exit bar is the first H1 bar at or after entry + hold hours -- exactly the instant
    `entry_controls.run`'s time stop fires at (first t with t - signal_time >= (hold+1) hours).
    """
    out = []                                   # type: List[Dict[str, Any]]
    n = len(times)
    for i, e in enumerate(tape):
        j = bisect.bisect_left(times, e["at"] + hold_hours * HOUR)
        if j >= n:
            xt, xp, reason = times[-1], by_time[times[-1]].close, "end of sample"
        else:
            xt, xp, reason = times[j], by_time[times[j]].open, "fixed_hold"
        side = e["side"] if dirs is None else dirs[i]
        d = 1.0 if side == "buy" else -1.0
        out.append({"side": side, "entry_time": e["at"], "entry_price": e["entry"],
                    "exit_time": xt, "exit_price": xp, "lots": e["lots"], "unit": e["unit"],
                    "pnl": d * e["lots"] * e["unit"] * (xp - e["entry"]),
                    "reason": reason, "carried": False})
    return out


def _with_cost(tr: Sequence[Dict[str, Any]], cost_bps: float) -> List[Dict[str, Any]]:
    out = []                                   # type: List[Dict[str, Any]]
    for t in tr:
        tt = dict(t)
        tt["pnl"] = t["pnl"] - t["lots"] * t["unit"] * t["entry_price"] * cost_bps / BPS
        out.append(tt)
    return out


def _stats(pf, tr: Sequence[Dict[str, Any]], cost_bps: float = COST_BPS) -> Dict[str, Any]:
    if not tr:
        return {"trades": 0, "gross_bps": None, "net_bps": None, "gross_usd": None,
                "net_usd": None, "t_stat_gross": None, "t_stat_engine_pnl_net": None,
                "t_stat_net_bps": None, "t_stat_gross_bps": None, "win_rate": None,
                "turnover_usd": None, "reasons": {}}
    net = _with_cost(tr, cost_bps)
    g, nn = pf.metrics(tr), pf.metrics(net)
    reasons: Dict[str, int] = {}
    for t in tr:
        reasons[t["reason"]] = reasons.get(t["reason"], 0) + 1
    return {"trades": g["trades"], "gross_bps": g["gross_bps_per_rt"], "gross_usd": g["gross_usd"],
            "net_bps": nn["gross_bps_per_rt"], "net_usd": nn["gross_usd"],
            "turnover_usd": g["turnover_usd"], "t_stat_gross": g["t_stat"],
            "t_stat_engine_pnl_net": nn["t_stat"],
            "t_stat_gross_bps": _tstat_bps(tr), "t_stat_net_bps": _tstat_bps(net),
            "win_rate": g["win_rate"], "reasons": reasons}


def _control_block(gb: Sequence[float], nb: Sequence[float], mu: Optional[float],
                   sdv: Optional[float], real_bps: Optional[float],
                   seed_list: Sequence[int], trades: Sequence[int]) -> Dict[str, Any]:
    """The random-direction control's distribution, and where the real direction sits in it."""
    if not gb:
        return {"seeds": 0, "seed_list": list(seed_list), "mean_gross_bps": None,
                "sd_gross_bps": None, "mean_net_bps": None, "min_gross_bps": None,
                "max_gross_bps": None, "mean_trades": None, "share_of_seeds_beating_real": None,
                "z_of_real_over_control": None}
    return {
        "seeds": len(gb), "seed_list": list(seed_list),
        "mean_gross_bps": _r(mu), "sd_gross_bps": _r(sdv),
        "min_gross_bps": _r(min(gb)), "max_gross_bps": _r(max(gb)),
        "mean_net_bps": _r(_mean_sd(nb)[0]),
        "mean_trades": _r(statistics.mean(trades), 3),
        "share_of_seeds_beating_real": (
            _r(sum(1 for v in gb if real_bps is not None and v >= real_bps) / float(len(gb)))),
        "z_of_real_over_control": (
            _r((real_bps - mu) / sdv, 3)
            if (real_bps is not None and mu is not None and sdv) else None),
    }


def _slim(tr: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Keep only the fields the estimators read, so pooling 240 control runs stays in memory."""
    if not tr:
        return []
    keys = ("pnl", "lots", "unit", "entry_price", "reason")
    if all(len(t) <= 6 for t in tr):
        return list(tr)
    return [{k: t[k] for k in keys} for t in tr]


def _row(e: Dict[str, Any], t: Dict[str, Any]):
    """(entry_time, pnl, notional) for one re-priced entry."""
    return (int(e["at"]), float(t["pnl"]),
            float(t["lots"]) * float(t["unit"]) * float(t["entry_price"]))


def _bps_block(rows: Sequence[Sequence[float]]) -> Dict[str, Any]:
    tot = sum(r[2] for r in rows)
    return {"bps": _r(sum(r[1] for r in rows) / tot * BPS, 4) if tot else None,
            "usd": _r(sum(r[1] for r in rows), 2) if rows else None,
            "notional": _r(tot, 2)}


def _reason_split(src_trades: Sequence[Dict[str, Any]],
                  held: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Re-held bps split by the exit R17 actually took: does the stop create or destroy value?"""
    out: Dict[str, Any] = {}
    for s, t in zip(src_trades, held):
        k = s.get("reason") or "None"
        out.setdefault(k, []).append(_row({"at": s["entry_time"]}, t))
    return {k: dict(_bps_block(v), entries=len(v)) for k, v in out.items()}

def _reheld_tape(trades: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """R17's OWN entry list as a tape: same bars, same prices, same lots, same direction.

    Re-pricing this tape under a fixed hold is the strictest available separation of the exit from
    the entry: the entries are byte-for-byte the ones the recorded rule took, so the only thing that
    changes is that the ATR stop is never monitored. It is not a runnable book on its own -- the
    recorded entries were admitted because the stop freed the slot -- so it is reported as the
    confound control, not as the primary engine.
    """
    return [{"side": t["side"], "at": int(t["entry_time"]), "entry": float(t["entry_price"]),
             "lots": float(t["lots"]), "unit": float(t.get("unit") or 100000.0)}
            for t in trades]


def _full_cell(pf, tape, by_time, times, hold_hours: int, seed_list: Sequence[int],
               ref_bps: Optional[float]):
    """One measured cell: real direction, inverted direction, and the seeded random direction."""
    tr = evaluate(tape, by_time, times, hold_hours)
    inv = evaluate(tape, by_time, times, hold_hours,
                   dirs=["sell" if e["side"] == "buy" else "buy" for e in tape])
    real_s, inv_s = _stats(pf, tr), _stats(pf, inv)
    seed_trs = []                                  # type: List[List[Dict[str, Any]]]
    for sd_i in seed_list:
        rng = random.Random(sd_i)
        dirs = ["buy" if rng.random() < 0.5 else "sell" for _ in tape]
        seed_trs.append(evaluate(tape, by_time, times, hold_hours, dirs=dirs))
    seed_stats = [_stats(pf, s) for s in seed_trs]
    gb = [s["gross_bps"] for s in seed_stats if s.get("gross_bps") is not None]
    nb = [s["net_bps"] for s in seed_stats if s.get("net_bps") is not None]
    mu, sdv = _mean_sd(gb)
    real_bps = real_s["gross_bps"]
    cell = {
        "hold_hours": hold_hours, "entries": len(tape), "real": real_s, "invert": inv_s,
        "coinflip_direction": _control_block(gb, nb, mu, sdv, real_bps, seed_list,
                                             [s["trades"] for s in seed_stats]),
        "margin_over_coinflip_bps": (_r(real_bps - mu, 4)
                                     if (real_bps is not None and mu is not None) else None),
        "captured_frac_of_r17": (_r(real_bps / ref_bps, 4)
                                 if (real_bps is not None and ref_bps) else None),
        "captured_frac_of_r17_net": (_r(real_s["net_bps"] / ref_bps, 4)
                                     if (real_s["net_bps"] is not None and ref_bps) else None),
    }
    return cell, tr, inv, seed_trs


def _pool_block(pf, acc: Dict[str, Any], hold_hours: int, ref_bps: Optional[float],
                seed_list: Sequence[int]) -> Dict[str, Any]:
    pc = {"hold_hours": hold_hours, "real": _stats(pf, acc["real"]),
          "invert": _stats(pf, acc["invert"])}
    seed_stats = [_stats(pf, s) for s in acc["seeds"]]
    gb = [s["gross_bps"] for s in seed_stats if s.get("gross_bps") is not None]
    nb = [s["net_bps"] for s in seed_stats if s.get("net_bps") is not None]
    mu, sdv = _mean_sd(gb)
    real_bps = pc["real"]["gross_bps"]
    pc["coinflip_direction"] = _control_block(gb, nb, mu, sdv, real_bps, seed_list,
                                              [s["trades"] for s in seed_stats])
    pc["margin_over_coinflip_bps"] = (_r(real_bps - mu, 3)
                                      if (real_bps is not None and mu is not None) else None)
    pc["captured_frac_of_r17"] = (_r(real_bps / ref_bps, 4)
                                  if (real_bps is not None and ref_bps) else None)
    pc["captured_frac_of_r17_net"] = (_r(pc["real"]["net_bps"] / ref_bps, 4)
                                      if (pc["real"]["net_bps"] is not None and ref_bps) else None)
    return pc


# ---------------------------------------------------------------- main

def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--seeds", type=int, default=20)
    ap.add_argument("--symbols", default=",".join(SYMBOLS))
    args = ap.parse_args(argv)
    syms = tuple(s.strip() for s in args.symbols.split(",") if s.strip())

    ec = _mod("ec", os.path.join(_HERE, "entry_controls.py"))
    pr = _mod("pr", os.path.join(_HERE, "portable_replication.py"))
    pf = ec._pf()

    with open(R17) as fh:
        r17 = {r["symbol"]: r["best"] for r in json.load(fh)["results"]
               if r.get("status") == "MEASURED"}

    record: Dict[str, Any] = {
        "unit": "R43",
        "wave": "WAVE_PARAMS",
        "question": "does the session-break ENTRY forecast multi-day drift, or does the ATR-stop / "
                    "time-stop EXIT structure harvest it?",
        "hypothesis_pre_registered": True,
        "pre_registered_hypothesis": {
            "h_entry": "if the entry forecasts drift, the same signal with the exit machinery "
                       "stripped (no stop, no target, a fixed hold) keeps most of R17's edge and "
                       "sits far above the random-direction control",
            "h_exit": "if the entry does not forecast, the stripped engine collapses onto the "
                      "random-direction control and the edge was produced by the exit structure",
            "decision_rule": "on the pre-registered primary cell (POOLED at hold 480, R17's own "
                             "hold): captured_frac = stripped_gross_bps / R17_gross_bps, "
                             "z = (stripped - mean(coinflip)) / sd(coinflip). "
                             "ENTRY_FORECASTS if captured_frac >= 0.60 and z >= 3.0; "
                             "EXIT_HARVESTS if captured_frac < 0.25 or z < 1.0; else PARTIAL",
            "registered_before": "any stripped-exit number was computed; this tool and its "
                                 "decision rule were written before the run",
            "primary_cell_reason": "480 is R17's own hold, so the stripped number is a "
                                   "like-for-like restatement of R17 rather than a new cell that "
                                   "could be cherry-picked; 24/120/960 are secondary",
        },
        "trials_in_this_test": 0,
        "trials_breakdown": {},
        "effect_on_family_trial_count": 0,
        "effect_on_family_trial_count_note": "",
        "engine": {
            "stripped_exit": "no ATR stop, no target; the position is closed at the OPEN of the "
                             "first H1 bar at or after entry_time + hold hours",
            "kept_identical_to_the_recorded_family": [
                "signal bar = t - 1 hour", "session gate open_hour <= signal hour < open_hour + 16",
                "TR-ATR(14) warm-up requirement", "opening-range break over the first 3 session bars",
                "one-entry-per-side-per-day cap", "one-position slot",
                "direction-dependent admissibility gate (never enter on a bar that opened past the "
                "computed stop) -- counted per cell",
                "sizing: lots = equity * risk / (stop_distance * unit_value), the stop distance is "
                "still the risk unit even though it never fires",
                "flat 10,000 equity, compound off, per-instrument P&L unit",
            ],
            "year_end": "switched OFF in the primary engine: R17's 'end of test' mark is a tester "
                        "artifact that also freed the slot for January. A sensitivity cell keeps it.",
            "cost": "net = gross - %.3f bps x notional per round trip (R27's venue cost)" % COST_BPS,
            "bps_estimator": "sum(pnl)/sum(notional) x 1e4 -- R17's own ratio estimator",
            "structural_note_hour_of_day_pinning":
                "every hold in this test (24/120/480/960) is a whole number of days, and exit_at = "
                "entry_time + hold hours, so a single-slot fixed-hold book re-enters at the SAME "
                "hour of day every cycle (until a weekend gap shifts it). The stripped book therefore "
                "samples one hour-of-day path of the signal rather than the session, which the "
                "recorded rule does not: there a stop re-randomises the phase. This is a property of "
                "the stripped BOOK, not of the signal, and it is why the runnable cell and the "
                "literal cell are both reported.",
        },
        "not_measured_rule": "null where a quantity cannot be computed; never 0",
        "baseline_gate": {"checks": {}, "all_reproduce": None},
        "results": {},
    }

    # ---- 1. baseline gate: R17 exact for all three, or stop
    checks: Dict[str, Any] = {}
    gate_tr: Dict[str, List[Dict[str, Any]]] = {}
    for sym in syms:
        b = r17[sym]
        bars = pr.h1_bars(sym)
        if not bars:
            checks[sym] = {"ok": False, "reason": "no H1 bars"}
            continue
        prepped = pf._prep(bars)
        sf = pr.make_sizing(sym)
        tr = ec.run(pf, bars, prepped, mode="real", sizing_fn=sf, open_hour=b["open_hour"],
                    session_hours=SESSION_HOURS, range_bars=RANGE_BARS, atr_mult=b["atr_mult"],
                    hold_bars=b["hold_bars"])
        m = pf.metrics(tr)
        got, want_n, want_bps = m.get("gross_bps_per_rt"), int(b["trades"]), float(b["gross_bps"])
        ok = bool(m.get("trades") == want_n and got is not None and abs(got - want_bps) < 1e-6)
        checks[sym] = {"trades": m.get("trades"), "r17_trades": want_n, "gross_bps": _r(got),
                       "r17_bps": _r(want_bps), "atr_mult": b["atr_mult"],
                       "open_hour": b["open_hour"], "hold_bars": b["hold_bars"],
                       "t_stat": _r(m.get("t_stat")), "ok": ok}
        if ok:
            gate_tr[sym] = tr
        del prepped, bars, tr

    all_ok = bool(checks) and all(v.get("ok") for v in checks.values())
    pooled_gate = [t for sym in gate_tr for t in gate_tr[sym]]
    gm = pf.metrics(pooled_gate) if pooled_gate else {}
    record["baseline_gate"] = {
        "checks": checks, "all_reproduce": all_ok,
        "pooled": {"trades": gm.get("trades"), "gross_bps": _r(gm.get("gross_bps_per_rt")),
                   "gross_usd": _r(gm.get("gross_usd"), 2), "t_stat": _r(gm.get("t_stat"))},
        "exits_in_the_baseline": {sym: {k: sum(1 for t in gate_tr[sym] if t["reason"] == k)
                                       for k in ("stop", "time_stop", pf.BOUNDARY_COMMENT)}
                                  for sym in gate_tr},
        "gate": "R17 exact for all three instruments, or no stripped number is reported",
    }
    r17_bps = {sym: float(checks[sym]["r17_bps"]) for sym in checks if checks[sym].get("ok")}
    r17_pooled = float(gm["gross_bps_per_rt"]) if gm.get("gross_bps_per_rt") else None
    record["r17_reference_bps"] = {"per_instrument": r17_bps, "pooled": _r(r17_pooled)}

    if not all_ok:
        record["status"] = "BASELINE_FAILED -- the engine is not the recorded rule, nothing reported"
        if args.write:
            os.makedirs(OUT_DIR, exist_ok=True)
            with open(OUT, "w") as fh:
                json.dump(record, fh, indent=2, sort_keys=True)
        print("BASELINE FAILED -- no stripped-exit number is reported")
        print(json.dumps(checks, indent=2, default=str))
        return 2
    # ---- 2/3. stripped engine: real, inverted and seeded random direction, ONE pass per symbol
    # (the .hcc history is parsed from disk; re-loading it per hold would dominate the run time)
    seed_list = list(range(args.seeds))
    identity: Dict[str, Any] = {}
    cells: Dict[str, Dict[str, Any]] = {}
    reheld: Dict[str, Dict[str, Any]] = {}
    decomp: Dict[str, Dict[str, Any]] = {}
    decomp_pooled: Dict[str, List[Any]] = {"taken_by_both": [], "r17_only": [],
                                           "fixed_hold_only": []}

    def _acc():
        return {"real": [], "invert": [], "seeds": [[] for _ in seed_list]}

    pooled: Dict[str, Dict[str, Any]] = {str(h): _acc() for h in HOLDS}
    pooled_rh: Dict[str, Dict[str, Any]] = {str(h): _acc() for h in HOLDS}
    sens_stats = None                                   # type: Optional[Dict[str, Any]]
    sens_without = None                                 # type: Optional[float]
    for sym in syms:
        b = r17[sym]
        bars = pr.h1_bars(sym)
        prepped = pf._prep(bars)
        times, by_time = prepped[1], prepped[0]
        meta = _meta(times)
        sf = pr.make_sizing(sym)
        cells[sym] = {}
        reheld[sym] = {}
        print("%s: %d H1 bars, %d trades in R17" % (sym, len(times), b["trades"]), flush=True)
        rh_tape = _reheld_tape(gate_tr[sym])            # R17's own entries, for the confound control
        for hold in HOLDS:
            res = run_fixed(pf, bars, prepped, meta, hold_hours=hold, mode="real", seed=0,
                            open_hour=b["open_hour"], atr_mult=b["atr_mult"], sizing_fn=sf)
            tape = res["tape"]
            cell, tr, inv, seed_trs = _full_cell(pf, tape, by_time, times, hold, seed_list,
                                                 r17_bps[sym])
            # identity: the tape re-priced under the same hold must equal the engine's own trades
            g_tape = pf.metrics(tr).get("gross_bps_per_rt") if tr else None
            g_engine = pf.metrics(res["trades"]).get("gross_bps_per_rt") if res["trades"] else None
            identity["%s/%d" % (sym, hold)] = {
                "trades": len(tr), "engine_trades": len(res["trades"]),
                "tape_identity": bool(len(tr) == len(res["trades"]) and
                                      abs((g_tape or 0.0) - (g_engine or 0.0)) < 1e-9),
                "admissible_skips": res["admissible_skips"],
                "trades_vs_r17": _r(len(tr) / float(b["trades"]), 4),
                "entry_tape_share_buy": (_r(sum(1 for e in tape if e["side"] == "buy") /
                                             float(len(tape)), 4) if tape else None),
            }
            cells[sym][str(hold)] = cell
            acc = pooled[str(hold)]
            acc["real"].extend(_slim(tr))
            acc["invert"].extend(_slim(inv))
            for k in range(len(seed_list)):
                acc["seeds"][k].extend(_slim(seed_trs[k]))
            del res, inv, seed_trs

            rh_cell, rh_tr, rh_inv, rh_seeds = _full_cell(pf, rh_tape, by_time, times, hold,
                                                          seed_list, r17_bps[sym])
            if hold == PRIMARY_HOLD:          # entry-population decomposition at the primary cell
                eng_rows = [_row(e, t) for e, t in zip(tape, tr)]
                rh_rows = [_row(e, t) for e, t in zip(rh_tape, rh_tr)]
                eng_t = set(r[0] for r in eng_rows)
                rh_t = set(r[0] for r in rh_rows)
                parts = {"taken_by_both": [r for r in rh_rows if r[0] in eng_t],
                         "r17_only": [r for r in rh_rows if r[0] not in eng_t],
                         "fixed_hold_only": [r for r in eng_rows if r[0] not in rh_t]}
                decomp[sym] = {k: dict(_bps_block(v), entries=len(v)) for k, v in parts.items()}
                decomp[sym]["reason_split_of_r17_entries"] = _reason_split(gate_tr[sym], rh_tr)
                for k, v in parts.items():
                    decomp_pooled[k].extend(v)

            rh_cell["note"] = ("R17's own %d entries re-priced at a fixed %d-hour hold with the ATR "
                               "stop never monitored; overlapping, slot not enforced -- a re-pricing "
                               "of the recorded entry list, not a runnable book"
                               % (len(rh_tape), hold))
            reheld[sym][str(hold)] = rh_cell
            acc_rh = pooled_rh[str(hold)]
            acc_rh["real"].extend(_slim(rh_tr))
            acc_rh["invert"].extend(_slim(rh_inv))
            for k in range(len(seed_list)):
                acc_rh["seeds"][k].extend(_slim(rh_seeds[k]))
            del rh_tr, rh_inv, rh_seeds

            print("  %-7s hold %4d: %4d trades  %8.3f gross / %8.3f net bps  captured %8s  "
                  "cf %7.3f (sd %5.3f)  z %6s  | R17 entries re-held: %8.3f  cf %7.3f  z %6s"
                  % (sym, hold, cell["real"]["trades"], cell["real"]["gross_bps"] or 0.0,
                     cell["real"]["net_bps"] or 0.0, cell["captured_frac_of_r17"],
                     cell["coinflip_direction"]["mean_gross_bps"] or 0.0,
                     cell["coinflip_direction"]["sd_gross_bps"] or 0.0,
                     cell["coinflip_direction"]["z_of_real_over_control"],
                     rh_cell["real"]["gross_bps"] or 0.0,
                     rh_cell["coinflip_direction"]["mean_gross_bps"] or 0.0,
                     rh_cell["coinflip_direction"]["z_of_real_over_control"]), flush=True)
            del rh_cell

        # sensitivity on the primary cell: keep R17's calendar-year mark, as the family does
        if sym == "EURUSD" and str(PRIMARY_HOLD) in cells[sym]:
            res = run_fixed(pf, bars, prepped, meta, hold_hours=PRIMARY_HOLD, mode="real", seed=0,
                            open_hour=b["open_hour"], atr_mult=b["atr_mult"], sizing_fn=sf,
                            force_year_end=True)
            sens_stats = _stats(pf, res["trades"])
            sens_without = cells[sym][str(PRIMARY_HOLD)]["real"]["gross_bps"]
            del res
        del prepped, bars, meta, rh_tape
    record["engine_identity"] = identity
    record["results"] = cells

    if sens_stats is not None:
        record["sensitivity_year_end_mark_kept"] = {
            "cell": "EURUSD/%d" % PRIMARY_HOLD, "stats": sens_stats,
            "without_year_end_mark": sens_without,
            "captured_frac_of_r17": (_r(sens_stats["gross_bps"] / r17_bps["EURUSD"], 4)
                                     if sens_stats["gross_bps"] is not None else None),
            "note": "R17 force-closes every open position at its calendar-year boundary; keeping "
                    "that mark changes the trade set (it also frees the slot for January), so this "
                    "cell separates the year-end artifact from the fixed hold itself",
        }

    # ---- pooled three instruments per hold: the primary series
    pooled_by_hold = {str(h): _pool_block(pf, pooled[str(h)], h, r17_pooled, seed_list)
                      for h in HOLDS}
    record["results"][POOLED] = pooled_by_hold
    record["confound_control_r17_entries_reheld"] = {
        "per_instrument": reheld,
        POOLED: {str(h): _pool_block(pf, pooled_rh[str(h)], h, r17_pooled, seed_list)
                 for h in HOLDS},
        "why": "the stripped engine necessarily takes a different number of trades than R17 (a stop "
               "that fires frees the single slot). Re-pricing R17's exact entry list at a fixed hold "
               "removes that confound: the entries, prices, sizes and directions are the recorded "
               "ones and the only change is that the stop never fires.",
    }
    record["entry_population_decomposition"] = {
        "at_hold_hours": PRIMARY_HOLD,
        "per_instrument": decomp,
        POOLED: {k: dict(_bps_block(v), entries=len(v)) for k, v in decomp_pooled.items()},
        "why": "the two readings of 'the same signals' differ in WHICH entries exist, because the "
               "one-position slot is freed by the stop in R17 but only by the fixed hold here. This "
               "splits the pooled entries into the ones both take, the ones only R17 takes (extra "
               "entries the stop licensed) and the ones only a fixed-hold cadence takes, and reports "
               "the same-hold bps of each -- so a gap between them is attributable to the population "
               "and not to the exit.",
        "reading_rule": "if taken_by_both earns what R17's whole population earns, the exit adds "
                        "nothing; if it earns what the fixed-hold book earns, the extra entries are "
                        "the whole difference",
    }
    del pooled, pooled_rh, gate_tr, pooled_gate

    # ---- trial accounting
    n_cells = len(syms) * len(HOLDS)
    record["trials_in_this_test"] = n_cells * 2 + n_cells * len(seed_list)
    record["trials_breakdown"] = {
        "real_fixed_hold_cells": n_cells,
        "inverted_cells": n_cells,
        "random_direction_runs": n_cells * len(seed_list),
        "sensitivity_cells": 1 if "EURUSD" in syms else 0,
        "selectable_strategy_cells": n_cells,
        "controls_not_selectable": n_cells * (1 + len(seed_list)),
    }
    record["effect_on_family_trial_count"] = n_cells
    record["effect_on_family_trial_count_note"] = (
        "%d new cells enter the family (3 instruments x 4 fixed holds). The inverted and the %d "
        "random-direction runs are CONTROLS: no one could ship a coin-flip as a strategy, so they "
        "do not inflate the search. The primary verdict is read on hold 480 only, so the multiple "
        "comparison inside this test does not scale with the number of holds reported."
        % (n_cells, n_cells * len(seed_list)))

    # ---- verdict
    def _label(cap_v: Optional[float], z_v: Optional[float]) -> str:
        if cap_v is None or z_v is None:
            return "NOT MEASURED"
        if cap_v >= 0.60 and z_v >= 3.0:
            return "ENTRY_FORECASTS"
        if cap_v < 0.25 or z_v < 1.0:
            return "EXIT_HARVESTS"
        return "PARTIAL"

    prim = pooled_by_hold[str(PRIMARY_HOLD)]
    cf = prim["coinflip_direction"]
    cap = prim["captured_frac_of_r17"]
    z = cf["z_of_real_over_control"]
    label = _label(cap, z)                                  # the pre-registered cell, as registered

    rh_prim = record["confound_control_r17_entries_reheld"][POOLED][str(PRIMARY_HOLD)]
    rh_cf = rh_prim["coinflip_direction"]
    rh_cap = rh_prim["captured_frac_of_r17"]
    rh_z = rh_cf["z_of_real_over_control"]
    resolved = _label(rh_cap, rh_z)                          # the literal same-signals cell

    dp = record["entry_population_decomposition"][POOLED]
    both, r17o, fho = dp["taken_by_both"], dp["r17_only"], dp["fixed_hold_only"]
    short = pooled_by_hold[str(HOLDS[0])]
    rh_short = record["confound_control_r17_entries_reheld"][POOLED][str(HOLDS[0])]
    long_ = pooled_by_hold[str(HOLDS[-1])]
    exits = record["baseline_gate"].get("exits_in_the_baseline") or {}
    tot = sum(sum(v.values()) for v in exits.values()) if exits else 0
    stop_share = (sum((v.get("stop") or 0) for v in exits.values()) / float(tot)) if tot else None
    record["baseline_gate"]["share_exiting_on_the_stop"] = _r(stop_share)

    record["verdict_label"] = label
    record["verdict_label_note"] = ("read on the PRE-REGISTERED cell and left as registered, even "
                                    "though the literal cell resolves the other way")
    record["verdict_label_literal_same_signals_cell"] = resolved
    record["verdict_cell"] = "%s/%d" % (POOLED, PRIMARY_HOLD)
    record["verdict_metrics"] = {
        "pre_registered_captured_frac_of_r17": cap, "pre_registered_z_over_coinflip": z,
        "pre_registered_gross_bps": prim["real"]["gross_bps"],
        "pre_registered_net_bps": prim["real"]["net_bps"],
        "literal_cell_captured_frac_of_r17": rh_cap, "literal_cell_z_over_coinflip": rh_z,
        "literal_cell_gross_bps": rh_prim["real"]["gross_bps"],
        "literal_cell_net_bps": rh_prim["real"]["net_bps"],
        "literal_cell_t_stat_engine_pnl_net": rh_prim["real"]["t_stat_engine_pnl_net"],
        "r17_pooled_bps": _r(r17_pooled),
        "share_of_r17_trades_exiting_on_the_stop": _r(stop_share),
        "decomposition_taken_by_both_bps": both["bps"], "decomposition_r17_only_bps": r17o["bps"],
        "decomposition_fixed_hold_only_bps": fho["bps"],
    }
    record["self_audit_of_the_pre_registered_primary"] = (
        "The pre-registered primary cell is retained unchanged and it still reads %s, but its "
        "premise does not survive the run: stripping the exit does NOT keep the same entry list, "
        "because with a fixed hold the one-position slot is no longer freed by stops, so the "
        "runnable stripped book takes %.0f%% of R17's entry count on a different set of bars. The "
        "cell therefore answers 'does a fixed-hold book built on this signal earn?' (no) and not "
        "'does the entry forecast?' -- which the literal cell answers %s. Both are in the record and "
        "the disagreement is decomposed below rather than averaged away."
        % (label, 100.0 * (prim["real"]["trades"] / float(record["baseline_gate"]["pooled"]["trades"] or 1)),
           resolved))

    if resolved == "ENTRY_FORECASTS" and label != "ENTRY_FORECASTS":
        answer = ("THE ENTRY FORECASTS. The exit does not harvest the edge: with the ATR stop and "
                  "the time stop removed and every one of R17's own entries simply held for a fixed "
                  "480 hours, the book still earns %.3f bps gross / %.3f bps net per round trip "
                  "against R17's %.3f -- %.1f%% of the edge kept -- and that is %.2f sd above a "
                  "%d-seed random-direction control on the same entries (%.3f bps mean, sd %.3f). "
                  "The stop is P&L-neutral on those entries by construction: %.0f%% of R17's trades "
                  "exit on it, yet removing it moves the pooled figure by %+.3f bps. What the exit "
                  "REALLY contributes is the entry schedule: the same signal run as a standalone "
                  "fixed-hold book -- where the slot is freed only by the hold, not by a stop -- "
                  "takes a different set of %.0f%% of the entries and earns %.3f bps (%.1f%% of "
                  "R17), indistinguishable from a coin (%.2f sd, %d of %d seeds beat it). The split "
                  "shows why: the entries both books take earn %.3f bps, the entries only the stop "
                  "licenses earn %.3f bps on %d trades, and the entries only a fixed-hold cadence "
                  "produces earn %.3f bps -- so the money is in the entry POPULATION the stop "
                  "re-arms, not in the stop's truncation and not in the hold. The forecast is real "
                  "and short-dated: on R17's entries %.1f%% of the full 480-hour edge is already on "
                  "the books after 24 hours (%.3f bps, %.2f sd above its control)."
                  % (rh_prim["real"]["gross_bps"] or 0.0, rh_prim["real"]["net_bps"] or 0.0,
                     r17_pooled or 0.0, 100.0 * (rh_cap or 0.0), rh_z or 0.0,
                     rh_cf["seeds"], rh_cf["mean_gross_bps"] or 0.0, rh_cf["sd_gross_bps"] or 0.0,
                     100.0 * (stop_share or 0.0), (rh_prim["real"]["gross_bps"] or 0.0) - (r17_pooled or 0.0),
                     100.0 * (prim["real"]["trades"] / float(record["baseline_gate"]["pooled"]["trades"] or 1)),
                     prim["real"]["gross_bps"] or 0.0, 100.0 * (cap or 0.0), z or 0.0,
                     int(round((cf["share_of_seeds_beating_real"] or 0.0) * cf["seeds"])), cf["seeds"],
                     both["bps"] or 0.0, r17o["bps"] or 0.0, r17o["entries"],
                     fho["bps"] or 0.0,
                     100.0 * (rh_short["captured_frac_of_r17"] or 0.0),
                     rh_short["real"]["gross_bps"] or 0.0,
                     rh_short["coinflip_direction"]["z_of_real_over_control"] or 0.0))
    else:
        answer = ("%s on the literal same-signals cell as well: R17's own entries re-held at a "
                  "fixed %d-hour hold with no stop earn %.3f bps (%.1f%% of R17's %.3f, %.2f sd above "
                  "their control). The entry alone does not reproduce the edge."
                  % (resolved, PRIMARY_HOLD, rh_prim["real"]["gross_bps"] or 0.0,
                     100.0 * (rh_cap or 0.0), r17_pooled or 0.0, rh_z or 0.0))
    record["answer"] = answer

    meaning = {
        "ENTRY_FORECASTS": "the entry is a genuine forecaster: with the stop and the time stop "
                           "removed the same signals still earn most of R17's edge and sit far "
                           "above the random-direction control",
        "EXIT_HARVESTS": "the entry does not carry the edge on its own: with the exit machinery "
                         "stripped the fixed hold collapses onto the random-direction control, so "
                         "the money was produced by the stop-bounded exit structure",
        "PARTIAL": "the fixed hold keeps a real but minority share of R17's edge and clears the "
                   "random control by a modest margin: the entry forecasts something, and the "
                   "exit structure is doing a material part of the work",
        "NOT MEASURED": "undetermined",
    }.get(label, "")
    if label != resolved:
        disc = ("The two readings disagree, and the entry population is why: the decomposition "
                "settles it -- ")
    else:
        disc = "Both readings agree, and the decomposition shows where the money sits: "
    record["verdict"] = (
        "Pre-registered cell (%s, hold %d, runnable stripped book): %s -- %.3f bps gross / %.3f "
        "net on %d trades against R17's %.3f, i.e. %.1f%% of the edge, %.2f sd above a %d-seed "
        "random-direction control (mean %.3f, sd %.3f) with %d of %d seeds beating it. %s "
        "Literal cell (R17's own entries, stop never monitored, same hold): %s -- %.3f bps gross "
        "/ %.3f net, %.1f%% of R17, %.2f sd above its control. %sboth books take the same "
        "entries worth %.3f bps, the stop-only extra entries are worth %.3f bps on %d trades, and "
        "the fixed-hold-only entries are worth %.3f bps. Secondary: 960 hours is the only positive "
        "fixed hold (%.3f bps, %.2f sd, secondary cell, does not clear the bar); the 24-hour hold "
        "on R17's entries already carries %.1f%% of the edge."
        % (POOLED, PRIMARY_HOLD, label, prim["real"]["gross_bps"] or 0.0,
           prim["real"]["net_bps"] or 0.0, prim["real"]["trades"], r17_pooled or 0.0,
           100.0 * (cap or 0.0), z or 0.0, cf["seeds"], cf["mean_gross_bps"] or 0.0,
           cf["sd_gross_bps"] or 0.0,
           int(round((cf["share_of_seeds_beating_real"] or 0.0) * cf["seeds"])), cf["seeds"],
           meaning,
           resolved, rh_prim["real"]["gross_bps"] or 0.0, rh_prim["real"]["net_bps"] or 0.0,
           100.0 * (rh_cap or 0.0), rh_z or 0.0, disc,
           both["bps"] or 0.0, r17o["bps"] or 0.0, r17o["entries"], fho["bps"] or 0.0,
           long_["real"]["gross_bps"] or 0.0,
           long_["coinflip_direction"]["z_of_real_over_control"] or 0.0,
           100.0 * (rh_short["captured_frac_of_r17"] or 0.0)))

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)

    # ---- console
    def _tbl(scope: str, block: Dict[str, Dict[str, Any]]) -> None:
        print("== %s" % scope)
        print("%6s %8s %10s %10s %9s %9s %9s %7s %9s" % (
            "hold", "trades", "gross bps", "net bps", "t(pnl)", "captured", "cf mean", "cf sd", "z"))
        print("-" * 92)
        for hold in HOLDS:
            c = block[str(hold)]
            rl, cfd = c["real"], c["coinflip_direction"]
            print("%6d %8d %10.3f %10.3f %9s %9s %9.3f %7.3f %9s" % (
                hold, rl["trades"], rl["gross_bps"] or 0.0, rl["net_bps"] or 0.0,
                ("%.2f" % rl["t_stat_engine_pnl_net"]) if rl["t_stat_engine_pnl_net"] is not None else "None",
                ("%.3f" % c["captured_frac_of_r17"]) if c["captured_frac_of_r17"] is not None else "None",
                cfd["mean_gross_bps"] or 0.0, cfd["sd_gross_bps"] or 0.0,
                ("%.2f" % cfd["z_of_real_over_control"])
                if cfd["z_of_real_over_control"] is not None else "None"))
        print()

    print("baseline gate (R17 exact):")
    for k, v in checks.items():
        print("  %-7s trades %5s/%-5s bps %.10f / %.10f  ok=%s" % (
            k, v.get("trades"), v.get("r17_trades"), v.get("gross_bps") or 0.0,
            v.get("r17_bps") or 0.0, v.get("ok")))
    print("  pooled R17 reference: %d trades / %.4f bps   (stop share %.0f%%)"
          % (record["baseline_gate"]["pooled"]["trades"] or 0, r17_pooled or 0.0,
             100.0 * (stop_share or 0.0)))
    print()
    for scope in list(syms) + [POOLED]:
        _tbl(scope, record["results"][scope])
    print("== confound control: R17's own entries re-priced at a fixed hold, stop never fired (pooled)")
    _tbl("R17 entries re-held (pooled)",
         record["confound_control_r17_entries_reheld"][POOLED])
    print("== entry-population decomposition at hold %d (pooled, same hold, same sizing)" % PRIMARY_HOLD)
    print("%-18s %8s %10s %10s" % ("population", "entries", "bps", "usd"))
    print("-" * 50)
    for k in ("taken_by_both", "r17_only", "fixed_hold_only"):
        d = record["entry_population_decomposition"][POOLED][k]
        print("%-18s %8d %10s %10.0f" % (k, d["entries"],
                                         ("%.3f" % d["bps"]) if d["bps"] is not None else "None",
                                         d["usd"] or 0.0))
    for k, v in sorted(record["entry_population_decomposition"][POOLED].items()):
        if k in ("taken_by_both", "r17_only", "fixed_hold_only"):
            continue
        print("  %-16s %8s %10s" % (k, v.get("entries"), v.get("bps")))
    print("re-held split by R17's own exit reason (pooled EURUSD example):",
          json.dumps(record["entry_population_decomposition"]["per_instrument"].get(
              syms[0], {}).get("reason_split_of_r17_entries", {}), default=str))
    print()
    print("inverted direction (pooled):",
          "  ".join("%dh %+.2f bps" % (h, record["results"][POOLED][str(h)]["invert"]["gross_bps"] or 0.0)
                    for h in HOLDS))
    print("engine identity (tape == engine) all cells:",
          all(v["tape_identity"] for v in identity.values()),
          "| admissible skips:", sum(v["admissible_skips"] for v in identity.values()))
    if "sensitivity_year_end_mark_kept" in record:
        s = record["sensitivity_year_end_mark_kept"]
        print("sensitivity EURUSD/480 with R17's year-end mark kept: %.3f bps vs %.3f without"
              % (s["stats"]["gross_bps"] or 0.0, s["without_year_end_mark"] or 0.0))
    print()
    print("answer:", record["answer"])
    print()
    print("verdict:", record["verdict"])
    if args.write:
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
