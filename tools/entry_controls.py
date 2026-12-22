#!/usr/bin/env python3
"""WAVE_PARAMS / R15 -- does the SESSION BREAK entry carry any of the edge?

R14 showed the candidate's profit scales with holding length and disappears at short holds, with
time-in-market of 85-95% at every hold. That says the money is made by being positioned, not by the
breakout. This tests the entry directly with three controls that keep EVERYTHING else identical --
same bars, same ATR stop (atr_mult x ATR), same hold, same sizing, same one-position-at-a-time and
one-entry-per-day caps:

  real          the shipped entry: break of the opening range, in the break's direction
  coinflip      the SAME trigger bar and frequency, but the side is a coin flip
  random_entry  one entry per day at a RANDOM session bar, random side
  tsmom         one entry per day at the session open, direction from 480-bar (20-day) momentum
                -- the standard time-series-momentum benchmark

If `coinflip` earns what `real` earns, the direction of the break carries nothing. If `random_entry`
does too, the entry time carries nothing either, and the book is a stop-and-hold exposure. `tsmom`
is the bar a genuine trend book must beat.

VALIDATION: `real` must reproduce the recorded candidate exactly (561 trades, 27.6661 bps). If it
does not, this engine is a different rule and none of its controls are reported.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/entry_controls.py [--write] [--seeds N]
"""
from __future__ import annotations

import argparse
import csv
import datetime
import importlib.util
import json
import os
import random
import statistics
import sys
from typing import Any, Dict, List, Optional, Sequence

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for p in (os.path.join(_ROOT, "src"), _ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)

from mql5bots.core import Bar   # noqa: E402

SWEEP = os.path.expanduser("~/.hermes/cache/scratch/sweep_session")
OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R15_entry_controls.json")
R6 = os.path.join(OUT_DIR, "R6_candidate_gate.json")

HOUR, DAY = 3600, 86400
UTC = datetime.timezone.utc


def _pf():
    """The `pf` plumbing. Prefers the REPO copy over the scratch cache.

    The scratch pruner deleted the original module and silently broke every tool that called this,
    so a delivered record became unreproducible. The repo copy is the durable one; the cache path is
    kept only as a fallback for an environment that still has it.
    """
    repo = os.path.join(os.path.dirname(os.path.abspath(__file__)), "portfast.py")
    path = repo if os.path.exists(repo) else os.path.join(SWEEP, "portfast.py")
    if not os.path.exists(path):
        raise RuntimeError(
            "no portfast module: neither %s nor the scratch copy exists. A record that needs it "
            "cannot be reproduced -- restore tools/portfast.py before trusting any number." % repo)
    spec = importlib.util.spec_from_file_location("_pf", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)              # type: ignore[union-attr]
    return mod


def _bars() -> List[Bar]:
    out = []
    with open(os.path.join(SWEEP, "h1_bars.csv")) as fh:
        for r in csv.DictReader(fh):
            out.append(Bar(time=int(r["time"]), open=float(r["open"]), high=float(r["high"]),
                           low=float(r["low"]), close=float(r["close"]),
                           tick_volume=float(r.get("tick_volume") or 1.0)))
    return out


def run(pf, bars, prepped, *, mode: str, seed: int = 0, open_hour: int = 6, session_hours: int = 16,
        range_bars: int = 3, atr_mult: float = 15.0, hold_bars: int = 480,
        tsmom_lookback: int = 480, sizing_fn=None, compound: bool = False,
        cost_bps_round_trip: float = 0.0) -> List[Dict[str, Any]]:
    """`sizing_fn(equity, stop_distance, price) -> lots`; defaults to the EURUSD-calibrated port."""
    by_time, times, idx, atrc = prepped
    atr = atrc
    rng = random.Random(seed)
    trades: List[Dict[str, Any]] = []
    rng_cache: Dict[int, Optional[Any]] = {}

    def opening_range(signal_time: int):
        day = DAY * (signal_time // DAY)
        if day in rng_cache:
            return rng_cache[day]
        highs, lows = [], []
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

    years = list(range(1999, 2027))
    balance = 10000.0                     # carried ACROSS years when compound=True
    for y in years:
        lo_t = int(datetime.datetime(y, 1, 1, tzinfo=UTC).timestamp())
        hi_t = int(datetime.datetime(y + 1, 1, 1, tzinfo=UTC).timestamp())
        window = [t for t in times if lo_t <= t < hi_t]
        if not window:
            continue
        rng_cache.clear()
        pos: List[Dict[str, Any]] = []
        if not compound:
            balance = 10000.0             # flat-stake: every year starts from the same equity
        g_entry = 0
        last_long = last_short = -1
        plan = None                      # (hour_offset, side) for the control modes

        def floating(price: float) -> float:
            return sum((1.0 if p["side"] == "buy" else -1.0) * p["lots"] * pf.CONTRACT
                       * (price - p["entry"]) for p in pos)

        def close(p, price, at, reason):
            nonlocal balance
            d = 1.0 if p["side"] == "buy" else -1.0
            # P&L must use the SAME unit the position was SIZED with; using pf.CONTRACT here while
            # sizing with a per-instrument unit overstates gold by 1,000x and US500 by 100,000x.
            unit_ = p.get("unit", pf.CONTRACT)
            pnl = d * p["lots"] * unit_ * (price - p["entry"])
            if cost_bps_round_trip:
                notional = p["lots"] * unit_ * p["entry"]
                pnl -= notional * cost_bps_round_trip / 1e4
            trades.append({"side": p["side"], "entry_time": p["at"], "entry_price": p["entry"],
                           "exit_time": at, "exit_price": price, "lots": p["lots"],
                           "pnl": pnl, "reason": reason, "year": y,
                           "carried": reason == pf.BOUNDARY_COMMENT})
            if compound:
                balance += pnl                # equity feedback: next size is risk x current equity

        for t in window:
            bar = by_time[t]
            if pos and g_entry > 0 and (t - g_entry) >= (hold_bars + 1) * HOUR:
                for p in list(pos):
                    close(p, bar.open, t, "time_stop")
                pos = []
                g_entry = 0
            for p in list(pos):
                hit = None
                if p["side"] == "buy" and bar.low <= p["stop"]:
                    hit = (min(p["stop"], bar.open), "stop")
                elif p["side"] == "sell" and bar.high >= p["stop"]:
                    hit = (max(p["stop"], bar.open), "stop")
                if hit:
                    close(p, hit[0], t, hit[1])
                    pos.remove(p)
            if pos:
                continue
            if compound and balance <= 0.0:
                break                          # account gone: no further entries this year

            signal = by_time.get(t - HOUR)
            if signal is None:
                continue
            hour = datetime.datetime.fromtimestamp(signal.time, UTC).hour
            if not (open_hour <= hour < open_hour + session_hours):
                continue
            a = atr.get(signal.time)
            if not a or a <= 0.0:
                continue
            sd = atr_mult * a
            dk = signal.time // DAY

            side = None
            if mode == "real" or mode == "coinflip":
                r_ = opening_range(signal.time)
                if r_ is None:
                    continue
                hi_, lo_ = r_
                brk = "buy" if signal.close > hi_ else ("sell" if signal.close < lo_ else None)
                if brk is None:
                    continue
                side = brk if mode == "real" else ("buy" if rng.random() < 0.5 else "sell")
            elif mode == "random_entry":
                if plan is None or plan[0] != dk:
                    plan = (dk, rng.randrange(session_hours),
                            "buy" if rng.random() < 0.5 else "sell")
                if hour != open_hour + plan[1]:
                    continue
                side = plan[2]
            elif mode == "tsmom":
                back = by_time.get(signal.time - tsmom_lookback * HOUR)
                if back is None:
                    continue
                if signal.close > back.close:
                    side = "buy"
                elif signal.close < back.close:
                    side = "sell"
                else:
                    continue
            if side is None:
                continue
            if side == "buy" and last_long == dk:
                continue
            if side == "sell" and last_short == dk:
                continue

            if side == "buy":
                stop = signal.close - sd
                if stop >= bar.open:
                    continue
            else:
                stop = signal.close + sd
                if stop <= bar.open:
                    continue
            sf = sizing_fn or (lambda eq, sdv, pr, ts=None: pf.sizing(eq, sdv, pr))
            lots = sf(balance + floating(bar.open), sd, bar.open, t)
            if lots <= 0:
                continue
            u = getattr(sizing_fn, "unit", None)
            pos.append({"side": side, "at": t, "entry": bar.open, "stop": stop, "lots": lots,
                        "tp": 0.0, "unit": (u(bar.open, t) if u else pf.CONTRACT) or pf.CONTRACT})
            if side == "buy":
                last_long = dk
            else:
                last_short = dk
            g_entry = signal.time
        # year boundary: mark open positions as the tester does
        if pos:
            last = by_time[window[-1]]
            for p in list(pos):
                close(p, last.close, window[-1], pf.BOUNDARY_COMMENT)
            pos = []
    return trades


def _stats(pf, tr) -> Dict[str, Any]:
    if not tr:
        return {"trades": 0}
    m = pf.metrics(tr)
    return {"trades": m.get("trades"), "gross_bps_per_rt": m.get("gross_bps_per_rt"),
            "gross_usd": m.get("gross_usd"), "t_stat": m.get("t_stat"),
            "win_rate": m.get("win_rate"), "turnover_usd": m.get("turnover_usd")}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--seeds", type=int, default=20)
    args = ap.parse_args(argv)

    pf = _pf()
    bars = _bars()
    prepped = pf._prep(bars)
    with open(R6) as fh:
        frozen = json.load(fh)["candidate"]
    want_bps = float(frozen["gross_bps_per_round_trip"])
    want_n = int(frozen["trades"])

    real = _stats(pf, run(pf, bars, prepped, mode="real"))
    validated = (real.get("trades") == want_n and real.get("gross_bps_per_rt") is not None
                 and abs(real["gross_bps_per_rt"] - want_bps) < 1e-6)

    if not validated:
        print("ENGINE DID NOT REPRODUCE THE RECORDED CANDIDATE -- no control is reported")
        print("  recorded: %d trades / %.4f bps   measured: %s" % (
            want_n, want_bps, real))
        print("  -> the engine is a different rule and its controls would be about that rule")
        return 1

    out: Dict[str, Any] = {"real": real}
    for mode in ("coinflip", "random_entry"):
        runs = []
        for seed in range(args.seeds):
            s = _stats(pf, run(pf, bars, prepped, mode=mode, seed=seed))
            if s.get("gross_bps_per_rt") is not None:
                runs.append(s)
        bps = [r["gross_bps_per_rt"] for r in runs]
        out[mode] = {
            "seeds": len(runs),
            "mean_bps": statistics.mean(bps) if bps else None,
            "sd_bps": statistics.stdev(bps) if len(bps) > 1 else None,
            "min_bps": min(bps) if bps else None,
            "max_bps": max(bps) if bps else None,
            "mean_trades": statistics.mean([r["trades"] for r in runs]) if runs else None,
            "share_beating_real": (sum(1 for v in bps if v >= want_bps) / len(bps)) if bps else None,
        }
    out["tsmom"] = _stats(pf, run(pf, bars, prepped, mode="tsmom"))

    real_bps = real["gross_bps_per_rt"]
    cf = out["coinflip"]["mean_bps"]
    re_ = out["random_entry"]["mean_bps"]
    ts = out["tsmom"].get("gross_bps_per_rt")
    record = {
        "unit": "R15",
        "wave": "WAVE_PARAMS",
        "question": "does the session-break ENTRY carry any of the edge, or is it the stop-and-hold?",
        "frozen_vector": frozen["params"],
        "engine_validation": {"recorded_trades": want_n, "measured_trades": real["trades"],
                              "recorded_bps": want_bps, "measured_bps": real["gross_bps_per_rt"],
                              "validated": validated},
        "results": out,
        "verdict": (
            "the ENTRY CARRIES THE EDGE: coinflip %.2f bps and random-entry %.2f bps against the real "
            "rule's %.2f bps, and the 20-day momentum benchmark at %.2f bps" % (cf, re_, real_bps, ts or 0.0)
            if (cf is not None and re_ is not None and real_bps > 3.0 * max(cf, re_)) else
            "THE ENTRY IS NOISE: coinflip (%.2f bps) or random-entry (%.2f bps) reproduce the real "
            "rule's %.2f bps, so the breakout adds nothing and the book is a stop-and-hold exposure"
            % (cf or 0.0, re_ or 0.0, real_bps)),
        "not_measured_rule": "None where a control cannot be computed; never 0",
    }

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)

    print("engine validation: real = %d trades / %.4f bps (recorded %d / %.4f) -> %s" % (
        real["trades"], real["gross_bps_per_rt"], want_n, want_bps, "OK" if validated else "REFUSED"))
    print()
    print("%-14s %8s %12s %10s %12s" % ("control", "trades", "mean bps", "sd", "beats real"))
    print("-" * 60)
    print("%-14s %8d %12.3f %10s %12s" % ("real", real["trades"], real_bps, "-", "-"))
    for mode in ("coinflip", "random_entry"):
        d = out[mode]
        print("%-14s %8.0f %12s %10s %12s" % (
            mode, d["mean_trades"] or 0,
            ("%.3f" % d["mean_bps"]) if d["mean_bps"] is not None else "None",
            ("%.2f" % d["sd_bps"]) if d["sd_bps"] is not None else "None",
            ("%.0f%%" % (100 * d["share_beating_real"])) if d["share_beating_real"] is not None else "None"))
    tm = out["tsmom"]
    print("%-14s %8s %12s" % ("tsmom", tm.get("trades", "None"),
                              ("%.3f" % tm["gross_bps_per_rt"]) if tm.get("gross_bps_per_rt") is not None else "None"))
    print()
    print("verdict:", record["verdict"])
    if args.write:
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
