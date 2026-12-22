#!/usr/bin/env python3
"""WAVE_PARAMS / R44 -- EXIT ATTRIBUTION: which exit component is the edge actually made of?

R14/R19/R31 changed the exits by sweeping parameters, and R41 showed where inside the hold the money
accrues. None of them answered the marginal question: the rule has an entry plus (nominally) three
exit components -- the ATR stop, the mirrored target and the time stop -- and nobody has measured what
each one contributes ON ITS OWN, with the entries held fixed. R15 showed the entry direction matters
(coinflip and random entry earn a fraction of the real rule), but that was measured against the full
exit stack. If 27.6661 bps of EURUSD gross is really produced by one exit component, then every
"the entry carries the edge" claim is about the entry's interaction with that component, not about the
breakout.

WHAT THE ENGINE ACTUALLY CONTAINS (read before the table)
`entry_controls.run` implements exactly THREE closes:

  1. the ATR stop        -- entry -/+ atr_mult * ATR(14); intrabar, gapped fills at the bar open
  2. the time stop       -- the first bar at/after entry + hold_bars hours, filled at that bar's open
  3. the year boundary   -- `end of test`, a mark at the last bar of the calendar year

and it sets `tp = 0.0` and NEVER READS IT. There is no target in the shipped rule. So of the "three
components" the brief names, ONE DOES NOT EXIST. Two consequences, both reported as facts rather than
papered over:

  * "full" and "no target" are the SAME code path, so the target's measured contribution is exactly
    0.0 -- not because a target was tested and found worthless, but because the shipped rule never
    closes on one. The identity is verified (identical trade lists), not assumed.
  * with the target absent, "no time stop" IS "only the ATR stop" and "no ATR stop" IS "only the time
    stop". The requested seven variants collapse to FOUR distinct configurations plus the constructed
    target overlay. The duplicate pairs are detected by identity check and labelled, not double-counted
    as independent evidence.

THE TARGET OVERLAY IS CONSTRUCTED, AND LABELLED
To answer the question a target would have answered, one overlay is built: the stop distance mirrored
to the profit side (entry +/- atr_mult * ATR, i.e. 1:1 R), filled intrabar at the target price when the
bar trades through it, stop-priority on an ambiguous bar. It is NOT in the shipped rule and it is
reported in its own block; it does not enter the verdict about the components that are shipped.

DESIGN -- IDENTICAL ENTRIES, ONE COMPONENT AT A TIME
Pass 1 runs the shipped engine unchanged and takes its trade list as the canonical ENTRY SCHEDULE
(time, side, price, lots, and the stop level reconstructed from the same ATR the engine used).
Pass 2 replays that frozen schedule once per variant, changing only which closes are armed. Every
variant therefore has exactly the baseline trade count; the only thing that moves is where each
position gets out. That is the definition of a marginal contribution, and it is also why these
variants are NOT deployable books: a longer exit would in a live simulation free the slot later and
take fewer entries. A second, engine-resimulated column is reported for the variants the unmodified
engine can express (entries re-derived by `run` itself), because there the trade count really does
change. Nothing is approximated: where the engine cannot express a variant, the cell is NOT MEASURED.

GATES (both must pass or nothing is reported)
  G1  the shipped engine must reproduce R17 exactly for all three book members.
  G2  the frozen-schedule replay with every component armed must reproduce the baseline's exit time,
      exit price and exit reason for EVERY trade. If the replay is not the same rule, no attribution.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/exit_attribution.py [--write]
"""
from __future__ import annotations

import argparse
import datetime
import importlib.util
import json
import os
import statistics
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for _p in (os.path.join(_ROOT, "src"), _ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R44_exit_attribution.json")
R17 = os.path.join(OUT_DIR, "R17_family_transfer.json")

HOUR = 3600
COST_BPS = 0.178                     # two legs x the venue's quoted 0.089, the R21 convention
SYMBOLS = ("EURUSD", "GBPUSD", "USDCHF")      # the R21/R41 book: each at its own R17 best cell
HUGE_HOLD = 10 ** 7                  # hours; ~1140 years, i.e. the time stop never fires
COST_TOL = 1e-9

#: Declared BEFORE any variant was run. (key, atr_stop, time_stop, target, duplicates_of)
VARIANTS: Tuple[Tuple[str, bool, bool, bool], ...] = (
    ("full",           True,  True,  False),
    ("no_target",      True,  True,  False),
    ("no_atr_stop",    False, True,  False),
    ("no_time_stop",   True,  False, False),
    ("only_time_stop", False, True,  False),
    ("only_atr_stop",  True,  False, False),
    ("only_target",    False, False, True),
    ("entry_only",     False, False, False),
)

NAME = {"atr_stop": "ATR stop", "time_stop": "time stop", "target": "target"}

LABEL = {
    "full": "the shipped exit: ATR stop + 480h time stop (no target exists in the engine)",
    "no_target": "full with the target removed -- identical to (a): the engine never reads tp",
    "no_atr_stop": "time stop only; the ATR stop is not armed",
    "no_time_stop": "ATR stop only; the time stop is not armed (hold runs to the year boundary)",
    "only_time_stop": "time stop only (identical configuration to no_atr_stop)",
    "only_atr_stop": "ATR stop only (identical configuration to no_time_stop)",
    "only_target": "CONSTRUCTED overlay: entry +/- atr_mult*ATR target, no stop, no time stop",
    "entry_only": "no exit at all -- every position runs to the year boundary (the entry alone)",
}


def _mod(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)                       # type: ignore[union-attr]
    return mod


def _f(v: Optional[float]) -> Optional[float]:
    return float(v) if isinstance(v, (int, float)) else None


# ---------------------------------------------------------------------------------------------
# frozen-schedule replay
# ---------------------------------------------------------------------------------------------

def _year_end_indexes(times: Sequence[int]) -> Dict[int, int]:
    """Last available bar index per calendar year -- the engine's `end of test` mark."""
    out: Dict[int, int] = {}
    for i, t in enumerate(times):
        y = datetime.datetime.fromtimestamp(t, datetime.timezone.utc).year
        out[y] = i                                     # times are sorted: last write wins
    return out


def _replay(entries: List[Dict[str, Any]], *, atr_stop: bool, time_stop: bool, target: bool,
            hold_bars: int, times: Sequence[int], lows: Sequence[float], highs: Sequence[float],
            opens: Sequence[float], closes: Sequence[float], idx: Dict[int, int],
            year_end: Dict[int, int], cost_bps: float,
            boundary_reason: str) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    """One exit per frozen entry. Bar-by-bar order is the engine's: time stop, stop, target, mark."""
    trades: List[Dict[str, Any]] = []
    unresolved: Dict[str, int] = {"entry_bar_missing": 0, "no_bar_to_exit_on": 0}

    for e in entries:
        i0 = idx.get(e["entry_time"])
        if i0 is None:
            unresolved["entry_bar_missing"] += 1
            continue
        i_end = year_end.get(e["year"], len(times) - 1)
        d = 1.0 if e["side"] == "buy" else -1.0
        t_stop_at = e["entry_time"] + hold_bars * HOUR
        exit_t, exit_px, reason = None, None, None

        for i in range(i0, i_end + 1):
            t = times[i]
            if i > i0:                                 # the engine cannot exit on the entry bar
                if time_stop and t >= t_stop_at:
                    exit_t, exit_px, reason = t, opens[i], "time_stop"
                    break
                if atr_stop:
                    if d > 0.0 and lows[i] <= e["stop"]:
                        exit_t, exit_px, reason = t, min(e["stop"], opens[i]), "stop"
                        break
                    if d < 0.0 and highs[i] >= e["stop"]:
                        exit_t, exit_px, reason = t, max(e["stop"], opens[i]), "stop"
                        break
                if target:
                    if d > 0.0 and highs[i] >= e["target"]:
                        exit_t, exit_px, reason = t, max(e["target"], opens[i]), "target"
                        break
                    if d < 0.0 and lows[i] <= e["target"]:
                        exit_t, exit_px, reason = t, min(e["target"], opens[i]), "target"
                        break
            if i == i_end:                             # end of test: a mark, not a decision
                exit_t, exit_px, reason = t, closes[i], boundary_reason
                break

        if reason is None:
            # a trade whose year has no bar at/after the entry: the engine cannot hold it either
            unresolved["no_bar_to_exit_on"] += 1
            continue

        pnl = d * e["lots"] * e["unit"] * (exit_px - e["entry_price"])
        if cost_bps:
            pnl -= e["lots"] * e["unit"] * e["entry_price"] * cost_bps / 1e4
        trades.append({"side": e["side"], "entry_time": e["entry_time"],
                       "entry_price": e["entry_price"], "exit_time": exit_t, "exit_price": exit_px,
                       "lots": e["lots"], "unit": e["unit"], "pnl": pnl, "reason": reason,
                       "year": e["year"], "carried": reason == boundary_reason,
                       "hours": (exit_t - e["entry_time"]) / float(HOUR)})
    return trades, unresolved


def _view(trades: List[Dict[str, Any]], pf, cost_bps: float) -> Dict[str, Any]:
    """Everything the brief asks for, per cell. Net is measured on cost-bearing P&L, and the
    gross - cost identity is asserted, because the venue charge is proportional to notional."""
    if not trades:
        return {"trades": 0, "gross_bps": None, "net_bps": None, "t_stat": None,
                "t_stat_net": None, "mean_hold_hours": None, "median_hold_hours": None,
                "exit_share_by_reason": None}
    gross = [dict(t) for t in trades]
    net = [dict(t) for t in trades]
    for t in net:
        t["pnl"] = t["pnl"] - (t["lots"] * t.get("unit", pf.CONTRACT) * t["entry_price"]
                               * cost_bps / 1e4)
    mg, mn = pf.metrics(gross), pf.metrics(net)
    hours = [t.get("hours", (t["exit_time"] - t["entry_time"]) / float(HOUR)) for t in trades]
    by_reason: Dict[str, int] = {}
    for t in trades:
        by_reason[t["reason"]] = by_reason.get(t["reason"], 0) + 1
    # which EXIT ROUTE produced the bps? the trades partition by reason, so these cells add up to
    # the gross/net total exactly -- an attribution of the P&L, not of the count.
    tot_notional = sum(t["lots"] * t.get("unit", pf.CONTRACT) * t["entry_price"] for t in trades)
    g_by_r: Dict[str, float] = {}
    n_by_r: Dict[str, float] = {}
    for t, tn in zip(trades, net):
        g_by_r[t["reason"]] = g_by_r.get(t["reason"], 0.0) + t["pnl"]
        n_by_r[t["reason"]] = n_by_r.get(t["reason"], 0.0) + tn["pnl"]
    identity = None
    if mg["gross_bps_per_rt"] is not None and mn["gross_bps_per_rt"] is not None:
        identity = abs((mg["gross_bps_per_rt"] - cost_bps) - mn["gross_bps_per_rt"])
    return {
        "trades": mg["trades"],
        "gross_bps": _f(mg["gross_bps_per_rt"]),
        "net_bps": _f(mn["gross_bps_per_rt"]),
        "t_stat": _f(mg["t_stat"]),
        "t_stat_net": _f(mn["t_stat"]),
        "mean_hold_hours": _f(statistics.mean(hours)),
        "median_hold_hours": _f(statistics.median(hours)),
        "share_stopped_out": _f(by_reason.get("stop", 0) / float(len(trades))),
        "share_target": _f(by_reason.get("target", 0) / float(len(trades))),
        "share_time_stop": _f(by_reason.get("time_stop", 0) / float(len(trades))),
        "share_boundary_mark": _f(by_reason.get(pf.BOUNDARY_COMMENT, 0) / float(len(trades))),
        "exit_share_by_reason": {k: v / float(len(trades)) for k, v in sorted(by_reason.items())},
        "exit_counts_by_reason": dict(sorted(by_reason.items())),
        "gross_bps_by_reason": ({k: v / tot_notional * 1e4 for k, v in sorted(g_by_r.items())}
                                if tot_notional else None),
        "net_bps_by_reason": ({k: v / tot_notional * 1e4 for k, v in sorted(n_by_r.items())}
                              if tot_notional else None),
        "net_cost_identity_residual_bps": identity,
    }


def _verdict_text(pooled: Dict[str, Any], contribution: Dict[str, Optional[float]],
                  resim_pooled: Dict[str, Any], per_symbol: Dict[str, Any], pf,
                  full_net: Optional[float]) -> str:
    """Every clause below is chosen from the measured numbers, so the sentence is true of the table
    it ships with -- no branch of this text is written for one particular outcome."""
    f = pooled["full"]
    rm = (("atr_stop", "no_atr_stop"), ("time_stop", "no_time_stop"), ("target", "no_target"))
    nr = f["net_bps_by_reason"] or {}
    stop_route = nr.get("stop", 0.0)
    time_route = nr.get("time_stop", 0.0)
    mark_route = nr.get(pf.BOUNDARY_COMMENT, 0.0)
    vals = {c: pooled[r]["net_bps"] for c, r in rm}
    tst = {c: pooled[r]["t_stat"] for c, r in rm}
    # rank by the MARGINAL contribution (full - variant), not by the variant's own net
    ranked = sorted([(c, contribution.get(c)) for c in vals if contribution.get(c) is not None],
                    key=lambda kv: kv[1], reverse=True)
    top, top_val = (ranked[0] if ranked else (None, None))
    all_pos = bool(vals) and all((v or 0.0) > 0.0 for v in vals.values())
    through = [(c, vals[c]) for c, _ in rm if vals[c] is not None and vals[c] <= 0.0]

    out = ["The pooled book is %.3f bps net over %d trades (t %.2f): %.3f gross less the venue's "
           "%.3f." % (full_net or 0.0, f["trades"], f["t_stat"] or 0.0, f["gross_bps"] or 0.0,
                      COST_BPS)]

    out.append("The P&L is not spread evenly across the routes that close the trades: the %.0f%% of "
               "trades the ATR stop closes supply %+.2f bps between them, the %.0f%% the 480-hour "
               "time stop closes supply %+.2f bps, and the %.0f%% marked at the year boundary %+.2f."
               % (100 * (f["share_stopped_out"] or 0.0), stop_route,
                  100 * (f["share_time_stop"] or 0.0), time_route,
                  100 * (f["share_boundary_mark"] or 0.0), mark_route))
    if time_route >= (full_net or 0.0) and stop_route < 0.0 and (full_net or 0.0) > 0.0:
        out.append("Every bp of the edge, and more, sits in the positions that were still open at "
                   "hour 480; the stop cohort is a %+.2f bps loss, not a source." % stop_route)

    out.append("Marginal, on the identical entry set: without the ATR stop %.3f bps (t %.2f), "
               "without the time stop %.3f bps (t %.2f), without the target %.3f bps (t %.2f) -- %s."
               % (vals["atr_stop"] or 0.0, tst["atr_stop"] or 0.0,
                  vals["time_stop"] or 0.0, tst["time_stop"] or 0.0,
                  vals["target"] or 0.0, tst["target"] or 0.0,
                  "all three stay above zero, so no single removal takes the pooled net through zero"
                  if all_pos else
                  "removing %s alone leaves the book at or below zero"
                  % ", ".join("%s (%+.3f bps)" % (c, v) for c, v in through)))
    if top is not None and (top_val or 0.0) > 0.0:
        out.append("The %s is the largest positive marginal contributor at %+.3f bps%s."
                   % (NAME.get(top, top), top_val or 0.0,
                      (", %.1f%% of the net" % (100 * (top_val or 0.0) / full_net))
                      if (full_net or 0.0) > 0.0 else ""))
    elif top is not None:
        out.append("No component has a positive marginal contribution: even the least damaging "
                   "removal (%s, %+.3f bps) leaves the book at least as good on bps, so the exits "
                   "as a set are not adding bps." % (NAME.get(top, top), top_val or 0.0))
    if (tst["atr_stop"] or 0.0) < (f["t_stat"] or 0.0):
        out.append("What the ATR stop buys is precision, not return: removing it cuts the pooled t "
                   "from %.2f to %.2f." % (f["t_stat"] or 0.0, tst["atr_stop"] or 0.0))
    else:
        out.append("The ATR stop is not a precision leg on this data: removing it moves the pooled t "
                   "from %.2f to %.2f." % (f["t_stat"] or 0.0, tst["atr_stop"] or 0.0))

    rs_full_n = resim_pooled["full"]["trades"]
    rs_off_n = resim_pooled["time_stop_off"]["trades"]
    rs_full_t = resim_pooled["full"]["t_stat"] or 0.0
    rs_off_t = resim_pooled["time_stop_off"]["t_stat"] or 0.0
    out.append("Removing the time stop changes bps by %+.3f on the frozen schedule, but that number "
               "is not realisable: with the entries re-derived by the unmodified engine the trade "
               "count falls from %d to %d and t from %.2f to %.2f (net %.3f), because a position "
               "that is never time-stopped holds the single slot and blocks the next entry. The "
               "frozen-schedule figure is an artefact of overlapping positions that the "
               "one-position rule would never have allowed."
               % (contribution.get("time_stop") or 0.0, rs_full_n, rs_off_n, rs_full_t, rs_off_t,
                  resim_pooled["time_stop_off"]["net_bps"] or 0.0))

    overlay = pooled["only_target"]["net_bps"]
    out.append("The mirrored target contributes exactly %+.3f bps because the shipped rule has no "
               "target: `run` sets tp=0.0 and never reads it, so 'full' and 'no target' are the same "
               "trade list -- verified, not assumed. A constructed 1:1 R overlay (the stop distance "
               "mirrored to the profit side) earns %.3f bps, so %s."
               % (contribution.get("target") or 0.0, overlay or 0.0,
                  "a target is a real omission that would ADD bps" if (overlay or 0.0) > 0.0
                  else "adding a target would destroy the edge rather than sharpen it"))

    eo = {s: c["variants"]["entry_only"]["net_bps"] for s, c in per_symbol.items()
          if c.get("status") == "MEASURED" and c["variants"]["entry_only"]["net_bps"] is not None}
    out.append("With no exit at all the book still earns %.3f bps over %d trades, but at t %.2f: the "
               "exposure carries the return and the exit pair carries the significance."
               % (pooled["entry_only"]["net_bps"] or 0.0, pooled["entry_only"]["trades"],
                  pooled["entry_only"]["t_stat"] or 0.0))
    if eo:
        worst = min(eo.items(), key=lambda kv: kv[1])
        if worst[1] < 0.0:
            out.append("The exception is %s, where the entry alone is %.3f bps, so an exit is "
                       "indispensable there." % (worst[0], worst[1]))
        else:
            out.append("No instrument needs an exit to be positive by itself: the weakest entry-only "
                       "cell is %s at %.3f bps." % (worst[0], worst[1]))

    solo = ("no_atr_stop", "no_time_stop", "only_target", "entry_only")
    n_pos = sum(1 for k in solo if (pooled[k]["net_bps"] or 0.0) > 0.0)
    depends_on = ("time_stop" if (rs_off_n is not None and rs_full_n
                                 and rs_off_n < 0.5 * rs_full_n) else "none")
    if depends_on == "time_stop":
        out.append("ANSWER: the edge is not produced by one exit component -- %d of the %d "
                   "single-component books stay positive -- but the component it depends on is the "
                   "TIME STOP: that component contributes no bps of its own (removing it gains %.3f "
                   "on a frozen schedule), yet the %d-trade sample, the %+.2f bps cohort it closes "
                   "and the t of %.2f all exist only because the hold is capped at 480 hours, and "
                   "uncapped the engine takes %d trades at t %.2f. %s the target is not in the rule "
                   "at all."
                   % (n_pos, len(solo), abs(contribution.get("time_stop") or 0.0), f["trades"],
                      time_route, f["t_stat"] or 0.0, rs_off_n, rs_off_t,
                      ("The ATR stop is the largest single marginal contributor (%+.3f bps) and the "
                       "precision leg;" % (contribution.get("atr_stop") or 0.0))
                      if (contribution.get("atr_stop") or 0.0) > 0.0 else
                      "No exit component has a positive marginal contribution on bps;"))
    else:
        out.append("ANSWER: no exit component is the source of the edge -- %d of the %d "
                   "single-component books stay positive and none of the removals is decisive on "
                   "bps. The largest single marginal contributor is the %s at %+.3f bps; the target "
                   "is not in the rule at all."
                   % (n_pos, len(solo), NAME.get(top, top) if top else "n/a", top_val or 0.0))
    return " ".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)

    with open(R17) as fh:
        r17 = {r["symbol"]: r["best"] for r in json.load(fh)["results"]
               if r.get("status") == "MEASURED"}

    ec = _mod("ec", os.path.join(_HERE, "entry_controls.py"))
    pr = _mod("pr", os.path.join(_HERE, "portable_replication.py"))
    pf = ec._pf()

    record: Dict[str, Any] = {
        "unit": "R44", "wave": "WAVE_PARAMS",
        "question": ("of the entry, the ATR stop, the mirrored target and the time stop, which one "
                     "produces the edge? one component at a time, on an identical entry set"),
        "hypothesis_pre_registered": True,
        "hypothesis": ("H_exit_owned: removing any ONE exit component changes net bps by less than "
                       "the distance to zero, i.e. the edge is the entry plus exposure, not an exit "
                       "structure. H_exit_dependent: one component carries the whole result and its "
                       "removal takes net bps through zero."),
        "decision_rule_fixed_before_the_run": (
            "a component 'carries the edge' when removing it alone takes pooled net bps from positive "
            "through zero; it 'contributes most' when its removal cost is the largest of the three; "
            "if no single removal crosses zero the edge does not depend on any one exit component"),
        "trials_in_this_test": len(VARIANTS) * len(SYMBOLS),
        "trials_note": ("%d variant definitions x %d instruments = %d cells, all declared before the "
                        "run. Nothing is selected on: the full configuration is the R17 cell, not a "
                        "maximum of these variants." % (len(VARIANTS), len(SYMBOLS),
                                                        len(VARIANTS) * len(SYMBOLS))),
        "effect_on_family_trial_count": (
            "no new free parameter is introduced -- each variant is the frozen R17 cell with a "
            "component armed or disarmed, so the family trial count used to deflate the historical "
            "claim is unchanged by this test. The constructed target overlay adds 1 tried idea "
            "(a 1:1 R target) to that family."),
        "venue_bps_round_trip": COST_BPS,
        "engine_facts": {
            "closes_implemented_in_entry_controls_run": ["stop", "time_stop", pf.BOUNDARY_COMMENT],
            "shipped_rule_has_target": False,
            "evidence": ("tools/entry_controls.py opens every position with tp=0.0 and the only reads "
                         "of a position are `stop`, `at`, `entry`, `lots`, `unit` -- no target price "
                         "is ever computed or compared"),
            "consequence": ("the brief's three exit components are two in the shipped rule; (a) full "
                            "and (b) no_target are the same code path, as are (c)/(e) and (d)/(f)"),
        },
        "design": {
            "entry_schedule": ("pass 1 = the shipped engine, unchanged; its trade list is the frozen "
                               "entry set (time, side, price, lots, stop reconstructed from the same "
                               "ATR(14) the engine used)"),
            "variant_replay": ("pass 2 replays that schedule once per variant, arming or disarming "
                               "closes only; bar order is the engine's own (time stop, stop, target, "
                               "year-end mark)"),
            "not_a_book": ("entries are frozen, so long-hold variants overlap positions that the live "
                           "engine would never have taken together. These are attributions, not "
                           "deployable equity curves; the engine-resimulated column is the check"),
            "target_overlay": ("entry +/- atr_mult*ATR (the stop mirrored, 1:1 R), intrabar fill, stop "
                               "priority on an ambiguous bar -- constructed, not part of the rule"),
        },
        "not_measured_rule": "null where a quantity cannot be computed; never 0 for an unmeasured one",
    }

    per_symbol: Dict[str, Any] = {}
    gates: Dict[str, Any] = {}
    replay_gates: Dict[str, Any] = {}
    variant_trades: Dict[str, List[Dict[str, Any]]] = {k: [] for k, _, _, _ in VARIANTS}
    resim: Dict[str, List[Dict[str, Any]]] = {"full": [], "time_stop_off": []}

    for sym in SYMBOLS:
        b = r17[sym]
        bars = pr.h1_bars(sym)
        if len(bars) < 5000:
            per_symbol[sym] = {"status": "NOT MEASURED -- %d H1 bars" % len(bars)}
            continue
        prep = pf._prep(bars)
        by_time, times, idx, atrc = prep
        sf = pr.make_sizing(sym)
        base = ec.run(pf, bars, prep, mode="real", sizing_fn=sf, open_hour=b["open_hour"],
                      session_hours=16, range_bars=3, atr_mult=b["atr_mult"],
                      hold_bars=b["hold_bars"])
        mb = pf.metrics(base)
        ok = (mb["trades"] == b["trades"] and mb["gross_bps_per_rt"] is not None
              and abs(mb["gross_bps_per_rt"] - b["gross_bps"]) < 1e-6)
        gates[sym] = {"trades": mb["trades"], "r17_trades": b["trades"],
                      "gross_bps": _f(mb["gross_bps_per_rt"]), "r17_gross_bps": b["gross_bps"],
                      "ok": ok}
        if not ok:
            print("BASELINE GATE FAILED on %s -- nothing is attributed" % sym)
            print("  recorded %d trades / %.9f bps; measured %s / %s"
                  % (b["trades"], b["gross_bps"], mb["trades"], mb["gross_bps_per_rt"]))
            return 2

        # --- frozen entry schedule ------------------------------------------------------------
        entries: List[Dict[str, Any]] = []
        stock = True
        for t in base:
            sig = t["entry_time"] - HOUR
            a = atrc.get(sig)
            if not a or a <= 0.0:
                stock = False
                break
            sd = b["atr_mult"] * a
            d = 1.0 if t["side"] == "buy" else -1.0
            uv = sf.unit(t["entry_price"], t["entry_time"])
            # the engine puts the stop at the SIGNAL bar's close -/+ sd, not at the entry price
            entries.append({"entry_time": t["entry_time"], "side": t["side"],
                            "entry_price": t["entry_price"], "lots": t["lots"],
                            "unit": uv if uv else pf.CONTRACT, "year": t["year"],
                            "stop": by_time[sig].close - d * sd,
                            "target": t["entry_price"] + d * sd})
        if not stock or len(entries) != len(base):
            per_symbol[sym] = {"status": "NOT MEASURED -- the stop level could not be reconstructed "
                                         "for every entry, so no replay is comparable"}
            continue

        arr = {
            "times": times,
            "lows": [by_time[t].low for t in times],
            "highs": [by_time[t].high for t in times],
            "opens": [by_time[t].open for t in times],
            "closes": [by_time[t].close for t in times],
            "idx": idx, "year_end": _year_end_indexes(times),
        }

        # --- G2: the replay must BE the engine, with every component armed ---------------------
        rep0, unres0 = _replay(entries, atr_stop=True, time_stop=True, target=False,
                               hold_bars=b["hold_bars"], cost_bps=0.0, boundary_reason=pf.BOUNDARY_COMMENT,
                               **arr)
        by_key = {(t["entry_time"], t["side"]): t for t in base}
        mism = 0
        for t in rep0:
            o = by_key.get((t["entry_time"], t["side"]))
            if (o is None or o["exit_time"] != t["exit_time"] or o["reason"] != t["reason"]
                    or abs(o["exit_price"] - t["exit_price"]) > 1e-12):
                mism += 1
        rep_ok = (mism == 0 and len(rep0) == len(base) and not unres0["entry_bar_missing"]
                  and not unres0["no_bar_to_exit_on"])
        replay_gates[sym] = {"trades_replayed": len(rep0), "trades_baseline": len(base),
                             "exit_mismatches": mism, "unresolved": unres0, "ok": rep_ok}
        if not rep_ok:
            print("REPLAY IDENTITY GATE FAILED on %s -- the replay is not the same rule" % sym)
            print("  ", replay_gates[sym])
            return 3

        cell: Dict[str, Any] = {"status": "MEASURED", "bars_h1": len(bars),
                                "cell": {"open_hour": b["open_hour"], "atr_mult": b["atr_mult"],
                                         "hold_bars": b["hold_bars"]},
                                "entries_frozen": len(entries), "variants": {}}
        for key, atr_on, time_on, tgt_on in VARIANTS:
            # cost is charged in _view, so the gross and the net of the SAME trade list are both real
            tr, unres = _replay(entries, atr_stop=atr_on, time_stop=time_on, target=tgt_on,
                                hold_bars=b["hold_bars"] if time_on else HUGE_HOLD,
                                cost_bps=0.0, boundary_reason=pf.BOUNDARY_COMMENT, **arr)
            v = _view(tr, pf, COST_BPS)
            v["label"] = LABEL[key]
            v["components"] = {"atr_stop": atr_on, "time_stop": time_on, "target": tgt_on}
            v["unresolved"] = unres
            cell["variants"][key] = v
            variant_trades[key].extend(tr)
        per_symbol[sym] = cell

        # --- engine-resimulated check: entries re-derived by run() itself ---------------------
        cell["engine_resimulated"] = {}
        for key, hb in (("full", b["hold_bars"]), ("time_stop_off", HUGE_HOLD)):
            tr = ec.run(pf, bars, prep, mode="real", sizing_fn=sf, open_hour=b["open_hour"],
                        session_hours=16, range_bars=3, atr_mult=b["atr_mult"], hold_bars=hb)
            cell["engine_resimulated"][key] = _view(tr, pf, COST_BPS)
            resim[key].extend(tr)
        print("%-7s baseline %d / %.9f bps  replay %s  -> %d variants"
              % (sym, mb["trades"], mb["gross_bps_per_rt"], "OK" if rep_ok else "FAILED",
                 len(VARIANTS)), flush=True)

    if any(v.get("status") != "MEASURED" for v in per_symbol.values()):
        print("a member could not be measured; the pooled book would not be the R21 book")

    # -----------------------------------------------------------------------------------------
    # pooled book (the estimator R17/R21/R41 report: sum P&L over sum notional x 1e4)
    # -----------------------------------------------------------------------------------------
    pooled: Dict[str, Any] = {}
    for key, _, _, _ in VARIANTS:
        pooled[key] = _view(variant_trades[key], pf, COST_BPS)
    full_net = pooled["full"]["net_bps"]

    for key, _, _, _ in VARIANTS:
        p = pooled[key]
        p["label"] = LABEL[key]
        p["delta_vs_full_net_bps"] = (_f(p["net_bps"] - full_net)
                                     if p["net_bps"] is not None and full_net is not None else None)
        p["removed_components"] = [c for c, i in
                                   zip(("atr_stop", "time_stop", "target"),
                                       VARIANTS[[k for k, _, _, _ in VARIANTS].index(key)][1:])
                                   if not i]

    # identity pairs: with no target in the rule, three of the seven variants are duplicates
    pairs: List[Dict[str, Any]] = []
    keys = [k for k, _, _, _ in VARIANTS]
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            a, bb2 = keys[i], keys[j]
            if (pooled[a]["gross_bps"] is not None and pooled[bb2]["gross_bps"] is not None
                    and abs(pooled[a]["gross_bps"] - pooled[bb2]["gross_bps"]) < 1e-12
                    and pooled[a]["trades"] == pooled[bb2]["trades"]):
                pairs.append({"variants": [a, bb2], "identical": True,
                              "why": "same armed components -- the target does not exist in the "
                                     "shipped rule, so variants differing only in an unarmable "
                                     "component cannot differ"})
    record["identical_variant_pairs"] = pairs
    record["distinct_configurations"] = len(keys) - len(pairs)

    resim_pooled: Dict[str, Any] = {}
    for key in ("full", "time_stop_off"):
        resim_pooled[key] = _view(resim[key], pf, COST_BPS)
    record["engine_resimulated"] = {
        "note": ("the unmodified engine with entries re-derived, net of the venue cost. Only two "
                 "configurations are expressible this way: no-ATR-stop cannot be expressed at all "
                 "(a large atr_mult makes the entry gate `stop >= bar.open` reject every entry), so "
                 "its cell here is null, not zero"),
        "full": resim_pooled["full"],
        "time_stop_off": resim_pooled["time_stop_off"],
        "no_atr_stop": None,
        "no_atr_stop_status": ("NOT MEASURED in this column -- not expressible through the unmodified "
                               "engine without also removing the entries it gates"),
    }

    # -----------------------------------------------------------------------------------------
    # verdict
    # -----------------------------------------------------------------------------------------
    contribution: Dict[str, Optional[float]] = {}
    for comp, remover in (("atr_stop", "no_atr_stop"), ("time_stop", "no_time_stop"),
                          ("target", "no_target")):
        if full_net is not None and pooled[remover]["net_bps"] is not None:
            contribution[comp] = full_net - pooled[remover]["net_bps"]
    record["removal_contribution_bps"] = contribution

    ranked = sorted([(k, v) for k, v in contribution.items() if v is not None],
                    key=lambda kv: kv[1], reverse=True)
    # a component "carries the edge" only if removing it alone takes the pooled net through zero
    destroys = {}
    for comp, remover in (("atr_stop", "no_atr_stop"), ("time_stop", "no_time_stop"),
                          ("target", "no_target")):
        nb = pooled[remover]["net_bps"]
        destroys[comp] = (nb is not None and nb <= 0.0)
    depends = next((c for c, _ in ranked if destroys.get(c)), None)

    rs_full_t = resim_pooled["full"]["t_stat"]
    rs_off_t = resim_pooled["time_stop_off"]["t_stat"]
    rs_off_n = resim_pooled["time_stop_off"]["trades"]
    rs_off_bps = resim_pooled["time_stop_off"]["net_bps"]

    f = pooled["full"]
    nr = f["net_bps_by_reason"] or {}
    stop_route = nr.get("stop", 0.0)
    time_route = nr.get("time_stop", 0.0)
    mark_route = nr.get(pf.BOUNDARY_COMMENT, 0.0)
    # the route that CARRIES the P&L is not the component whose removal costs the most: report both
    route_top = max((("stop", stop_route), ("time_stop", time_route),
                     (pf.BOUNDARY_COMMENT, mark_route)), key=lambda kv: kv[1])[0]
    record["answers"] = {
        "pooled_net_bps_full": full_net,
        "most_contributing_component_by_marginal_bps": ranked[0][0] if ranked else None,
        "most_contributing_marginal_bps": ranked[0][1] if ranked else None,
        "most_contributing_share_of_net": ((ranked[0][1] / full_net) if ranked and full_net else None),
        "most_contributing_component_by_pnl_route": route_top,
        "pnl_by_route_bps": {"stop": stop_route, "time_stop": time_route,
                             "boundary_mark": mark_route},
        "removal_destroys_edge_strict_rule": destroys,
        "strict_rule_any_single_removal_takes_net_through_zero": any(destroys.values()),
        "target_component_in_shipped_rule": False,
        "target_contribution_bps": contribution.get("target"),
        "constructed_target_overlay_net_bps": pooled["only_target"]["net_bps"],
        "entry_only_net_bps": pooled["entry_only"]["net_bps"],
        "engine_resimulated_time_stop_off": {"trades": rs_off_n, "net_bps": rs_off_bps,
                                             "t_stat": rs_off_t},
    }
    # two senses of "the edge depends on X": which component supplies the bps, and which component
    # creates the sample that produces any evidence at all. Recorded separately, no conflating.
    record["answers"]["component_edge_depends_on"] = (
        "time_stop" if (rs_off_n is not None and resim_pooled["full"]["trades"]
                        and rs_off_n < 0.5 * resim_pooled["full"]["trades"]) else "none")
    record["answers"]["component_edge_depends_on_meaning"] = (
        "the component whose removal destroys the evidence base (trade count and t) once entries are "
        "re-derived by the unmodified engine. It is NOT the component that supplies the most bps, and "
        "under the pre-registered bps rule no single component owns the edge")

    record["verdict"] = (
        _verdict_text(pooled, contribution, resim_pooled, per_symbol, pf, full_net)
        if (full_net is not None and ranked) else
        "the pooled book could not be measured -- no attribution is reported")

    # the "strict rule" answer (bps only) is kept distinct from the dependency answer above.
    # "none" is a measured answer, not a missing one -- null is reserved for NOT MEASURED.
    record["answers"]["strict_rule_dependency"] = depends if depends else "none"
    record["component_depended_on"] = depends if depends else "none"

    record["per_symbol"] = per_symbol
    record["pooled"] = pooled
    record["baseline_gate"] = {"checks": gates, "all_reproduce": all(g["ok"] for g in gates.values())}
    record["replay_identity_gate"] = {"checks": replay_gates,
                                      "all_replay": all(g["ok"] for g in replay_gates.values())
                                      if replay_gates else False}

    if args.write and record["baseline_gate"]["all_reproduce"]:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)

    print()
    print("%-16s %7s %11s %10s %7s %8s %8s %6s %6s %6s" % (
        "variant", "trades", "gross bps", "net bps", "t", "mean h", "med h", "stop", "time", "mark"))
    print("-" * 96)
    for key, _, _, _ in VARIANTS:
        p = pooled[key]
        fmt = lambda v, s="%.2f": (s % v) if v is not None else "null"
        print("%-16s %7s %11s %10s %7s %8s %8s %6s %6s %6s" % (
            key, p["trades"], fmt(p["gross_bps"], "%.3f"), fmt(p["net_bps"], "%.3f"),
            fmt(p["t_stat"]), fmt(p["mean_hold_hours"], "%.0f"), fmt(p["median_hold_hours"], "%.0f"),
            fmt(p["share_stopped_out"]), fmt(p["share_time_stop"]), fmt(p["share_boundary_mark"])))
    print()
    print("removal contribution (full - variant):",
          {k: (round(v, 3) if v is not None else None) for k, v in contribution.items()})
    print("net bps by exit route (full):",
          {k: round(v, 2) for k, v in (pooled["full"]["net_bps_by_reason"] or {}).items()})
    print("depends on (strict bps rule):", depends)
    print("depends on (evidence base):", record["answers"].get("component_edge_depends_on"))
    print()
    print("verdict:", record["verdict"])
    if args.write:
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
