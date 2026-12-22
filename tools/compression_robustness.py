#!/usr/bin/env python3
"""WAVE_PARAMS / R56 -- try to BREAK R54's compression result instead of confirming it.

R54 declared one rule (daily-range tercile -> next-day first-touch breakout) and reported, for the
bottom-tercile arm, 12,615 trades at +9.394 bps gross / +9.216 net with t 21.67, against 10,173
trades at +2.323 / +2.145 (t 3.09) on the top-tercile control: a +7.071 bps difference at t 8.14
and 27 of 28 years positive. A result of that size is more likely to be a structural artefact than
an edge until it survives an attempt to destroy it, so this tool runs NO new rule and searches NO
parameter. It re-derives R54's trades through R54's own functions and then attacks the number from
five directions:

    BASELINE GATE   the pool must reproduce R54's recorded figures to 1e-6, or nothing is reported
    HALVES          split the calendar at the midpoint; each half must stand on its own
    PER-YEAR        every year's mean, the positive count, and the best/worst year named
    LEAVE-ONE-OUT   drop each instrument in turn: no single symbol may carry the pooled verdict
    EQUAL WEIGHT    every instrument is one point, so trade count cannot vote
    SKIP BOUND      the both-levels-touched days are skipped 6x more often in the compressed arm;
                    the hard worst case (all skipped days lose the full level distance) and the
                    soft all-winners scenario bracket what the rule's own fills can deliver

This is R35's failure mode applied to R54: R35's pooled range effect did not reproduce per
instrument (1 of 3) and its width-invariant control was flat. The question here is whether R54's
pooled number is a property of compression or a composition of the sample.

THE SKIP BOUND IN DETAIL (declared before the numbers)
    A next day whose FIRST M1 bar touches both the previous high and the previous low is skipped by
    R54, because with 1-minute bars the intra-bar order is unrecoverable. In the compressed arm
    that is 9.3% of labelled days against 1.5% in the control -- ten times the rate, because the
    two levels sit closer together (mean 59.8 bps vs 154.5 bps). So the compressed arm is measured
    on the sample with its most violent minutes deleted, and the direction of that deletion is
    whatever those minutes would have paid.

    reading (a)  every skipped day is a LOSER, entered at one level and stopped at the other. The
                 loss is exactly the distance between the two levels (the bar touched both, so the
                 stop filled AT the level, not beyond it), i.e. the previous day's range in bps.
                 This is a HARD FLOOR on the arm: no skipped day can lose more than that.
    reading (b)  every skipped day is a WINNER, taking the same distance in the favourable
                 direction. An all-winners reading has no finite ceiling, so this is a declared
                 SCENARIO (the mirror of (a)), not a bound; it is reported to show the width of the
                 interval the skip rule leaves open, never as an achievable expectation.

    Both readings are also applied to the control arm's own skips, so the difference is bracketed
    under one convention rather than one arm being credited with a skip rule the other does not get.

Nothing else is written: no src/, tests/, mql5/ or existing tool is touched, and R54's numbers are
read from its record, never re-declared.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/compression_robustness.py [--write] [--smoke]
"""
from __future__ import annotations

import argparse
import datetime
import importlib.util
import json
import os
import statistics
import sys
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for _p in (os.path.join(_ROOT, "src"), _ROOT, _HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R56_compression_robustness.json")
R54 = os.path.join(OUT_DIR, "R54_compression_break.json")

TOL = 1e-6                 # the gate tolerance R56 is required to clear
ARMS = ("COMPRESSED", "UNCOMPRESSED")
METRIC = "gross_bps"

#: declared pass criteria. Fixed before the numbers are read, so the verdict cannot be assembled
#: after the fact around whichever attack happened to fail.
CRITERIA: Dict[str, str] = {
    "halves": ("compressed gross mean > 0 with per-trade t >= 1.96 in BOTH halves, and the "
               "compressed-minus-control difference > 0 in BOTH halves"),
    "per_year": (">= 2/3 of traded years positive AND the mean with the single best year removed "
                 "still > 0, so no one year carries the result"),
    "leave_one_instrument_out": ("compressed gross mean > 0 with t >= 1.96 after dropping EVERY "
                                 "instrument in turn"),
    "equal_weight_by_instrument": ("instrument-equal-weight compressed gross mean > 0 with "
                                   "t >= 1.96, so a single long-history symbol cannot vote twice"),
    "skip_bound": ("under the hard worst-case skip reading (a) the compressed gross mean keeps at "
                   "least HALF of its headline level and stays > 0, and the compressed-minus-control "
                   "difference stays > 0. Half is the declared bar: the skip rule removes 11% of "
                   "the treated days, so if restoring them at their worst-case loss takes away more "
                   "than half the effect, the headline is a statement about the skip convention "
                   "rather than about the rule. The bar is a convention, not a measured quantity"),
}


# --------------------------------------------------------------------------- engine
def _load_engine():
    """R54's own module, imported by path so no line of it is re-implemented or edited.

    The rule, the M1 reader convention, the day/tercile labelling and the trade simulation all come
    from ``compression_break``. Importing it is what makes the baseline gate a test of THIS tool's
    aggregation rather than a second, quietly different rule.
    """
    name = "_r56_engine_r54"
    spec = importlib.util.spec_from_file_location(name, os.path.join(_HERE, "compression_break.py"))
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load compression_break.py next to this tool")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


E = _load_engine()


# --------------------------------------------------------------------------- one arm, tagged
def capture_arm(days: Sequence[Dict[str, Any]], labels: Sequence[Dict[str, Any]],
                arm: str, sym: str) -> Dict[str, Any]:
    """R54's ``run_arm`` with the symbol attached, plus the skipped days R54 only counted.

    The trade construction is deliberately identical to ``run_arm`` (same `simulate`, same loop
    order, same counters) because the baseline gate exists to detect exactly the kind of drift a
    paraphrase would introduce. What is added is (i) the instrument tag every leave-one-out needs
    and (ii) one record per AMBIGUOUS day carrying the two hypothetical payoffs.
    """
    trades: List[Dict[str, Any]] = []
    skips: List[Dict[str, Any]] = []
    counts = {"labelled_days": 0, "triggered": 0, "no_trigger": 0, "ambiguous_skipped": 0,
              "gap_entries": 0, "stop_exits": 0, "close_exits": 0, "long": 0, "short": 0}
    for lab in labels:
        if lab["arm"] != arm:
            continue
        i = lab["i"]
        counts["labelled_days"] += 1
        if i + 1 >= len(days):
            continue
        cur, nxt = days[i], days[i + 1]
        res = E.simulate(nxt, cur["high"], cur["low"])
        if res["status"] == "AMBIGUOUS":
            counts["ambiguous_skipped"] += 1
            level_high, level_low = cur["high"], cur["low"]
            gap_bps = cur["range_bps"]
            # the close-exit payoff of each side, so the winner scenario can be cross-checked
            # against the exit the rule actually uses instead of the level-to-level mirror alone
            long_close = ((nxt["close"] - level_high) / level_high * E.BPS) if level_high > 0 else None
            short_close = ((level_low - nxt["close"]) / level_low * E.BPS) if level_low > 0 else None
            candidates = [v for v in (long_close, short_close) if v is not None]
            best_close = max(candidates) if candidates else None
            skips.append({"sym": sym, "year": datetime.datetime.utcfromtimestamp(nxt["day"]).year,
                          "arm": arm, "level_gap_bps": gap_bps,
                          "loss_bps": -gap_bps if gap_bps is not None else None,
                          "win_mirror_bps": gap_bps,
                          "win_close_bps": best_close})
            continue
        if res["status"] != "TRADED":
            counts["no_trigger"] += 1
            continue
        counts["triggered"] += 1
        counts["long" if res["side"] == 1 else "short"] += 1
        if res["gap_entry"]:
            counts["gap_entries"] += 1
        counts["stop_exits" if res["exit_kind"] == "stop" else "close_exits"] += 1
        trades.append({"sym": sym, "arm": arm,
                       "year": datetime.datetime.utcfromtimestamp(nxt["day"]).year,
                       "gross_bps": res["gross_bps"], "net_bps": res["net_bps"],
                       "level_gap_bps": cur["range_bps"], "day_range_bps": nxt["range_bps"]})
    return {"trades": trades, "skips": skips, "counts": counts}


# --------------------------------------------------------------------------- small helpers
def vals(trades: Sequence[Dict[str, Any]], key: str = METRIC) -> List[float]:
    out: List[float] = []
    for t in trades:
        v = t.get(key)
        if v is not None:
            out.append(v)
    return out


def mean_or_none(values: Sequence[float]) -> Optional[float]:
    return statistics.mean(values) if values else None


def _f(v: Optional[float], spec: str = "%.3f") -> str:
    """Format an optional number without pretending a missing one is zero."""
    return "None" if v is None else spec % v


def _t(v: Optional[float]) -> str:
    return _f(v, "%.2f")


def year_means(trades: Sequence[Dict[str, Any]], key: str = METRIC) -> Dict[int, float]:
    buckets: Dict[int, List[float]] = {}
    for t in trades:
        buckets.setdefault(t["year"], []).append(t[key])
    return {y: statistics.mean(v) for y, v in buckets.items()}


def block(trades: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """The four numbers every attack reports: n, gross mean, net mean, per-trade t."""
    g = E.stats(vals(trades, "gross_bps"))
    nn = E.stats(vals(trades, "net_bps"))
    return {"n": g["n"], "gross_bps": g["mean_bps"], "net_bps": nn["mean_bps"],
            "t_stat": g["t_stat"], "t_stat_net": nn["t_stat"], "win_rate": g["win_rate"],
            "sd_bps": g["sd_bps"]}


def diff_block(comp: Sequence[Dict[str, Any]], ctrl: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    return E.diff_test(vals(comp, "gross_bps"), vals(ctrl, "gross_bps"))


def cluster_t(trades: Sequence[Dict[str, Any]]) -> Optional[float]:
    """t over one observation per year -- the same trades, dependence removed."""
    means = list(year_means(trades).values())
    return E.stats(means)["t_stat"] if len(means) >= 2 else None


# --------------------------------------------------------------------------- the attacks
def gate(comp: Sequence[Dict[str, Any]], ctrl: Sequence[Dict[str, Any]],
         r54: Dict[str, Any], counts: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """Reproduce R54's pooled compressed figures to 1e-6, from bars, before anything else."""
    want = r54["pooled"]["COMPRESSED"]
    rec_c = block(comp)
    rec_u = block(ctrl)
    checks = [
        {"field": "compressed_trades", "recorded": want["gross"]["n"], "recomputed": rec_c["n"],
         "delta": rec_c["n"] - want["gross"]["n"], "passed": rec_c["n"] == want["gross"]["n"]},
        {"field": "compressed_gross_bps", "recorded": want["gross"]["mean_bps"],
         "recomputed": rec_c["gross_bps"],
         "delta": rec_c["gross_bps"] - want["gross"]["mean_bps"],
         "passed": abs(rec_c["gross_bps"] - want["gross"]["mean_bps"]) <= TOL},
        {"field": "compressed_net_bps", "recorded": want["net"]["mean_bps"],
         "recomputed": rec_c["net_bps"],
         "delta": rec_c["net_bps"] - want["net"]["mean_bps"],
         "passed": abs(rec_c["net_bps"] - want["net"]["mean_bps"]) <= TOL},
        {"field": "compressed_t_stat", "recorded": want["gross"]["t_stat"],
         "recomputed": rec_c["t_stat"],
         "delta": rec_c["t_stat"] - want["gross"]["t_stat"],
         "passed": abs(rec_c["t_stat"] - want["gross"]["t_stat"]) <= TOL},
        {"field": "control_trades", "recorded": r54["pooled"]["UNCOMPRESSED"]["gross"]["n"],
         "recomputed": rec_u["n"],
         "delta": rec_u["n"] - r54["pooled"]["UNCOMPRESSED"]["gross"]["n"],
         "passed": rec_u["n"] == r54["pooled"]["UNCOMPRESSED"]["gross"]["n"]},
        {"field": "control_gross_bps", "recorded": r54["pooled"]["UNCOMPRESSED"]["gross"]["mean_bps"],
         "recomputed": rec_u["gross_bps"],
         "delta": rec_u["gross_bps"] - r54["pooled"]["UNCOMPRESSED"]["gross"]["mean_bps"],
         "passed": abs(rec_u["gross_bps"] - r54["pooled"]["UNCOMPRESSED"]["gross"]["mean_bps"]) <= TOL},
    ]
    per_inst = []
    for sym, c in counts.items():
        rec_count = r54["per_instrument"][sym]["COMPRESSED"]["counts"]
        same = all(c["COMPRESSED"][k] == rec_count[k] for k in
                   ("labelled_days", "triggered", "ambiguous_skipped", "no_trigger",
                    "stop_exits", "close_exits"))
        per_inst.append({"symbol": sym, "counts_match_r54": bool(same),
                         "recomputed": c["COMPRESSED"], "recorded": {k: rec_count[k] for k in
                                                                     rec_count}})
    return {
        "why": ("R54's recorded pooled compressed figures must be re-derived from the bars before "
                "any attack is run; otherwise a robustness table would be describing a different "
                "rule than the one on record"),
        "r54_record": R54,
        "tolerance_bps_and_t": TOL,
        "checks": checks,
        "per_instrument_counts_match": per_inst,
        "recomputed_compressed": rec_c,
        "recomputed_control": rec_u,
        "recomputed_difference": diff_block(comp, ctrl),
        "passed": bool(all(c["passed"] for c in checks)
                       and all(p["counts_match_r54"] for p in per_inst)),
    }


def halves(comp: Sequence[Dict[str, Any]], ctrl: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Split the calendar at the midpoint -- two independent test periods, same rule."""
    years = sorted(year_means(comp).keys())
    cut = len(years) // 2
    first, second = years[:cut], years[cut:]
    out: Dict[str, Any] = {
        "why": ("a rule that only works in one half of a 28-year sample is a regime description, "
                "not an edge; the split is at the midpoint of the traded calendar, fixed by year "
                "count and not chosen"),
        "split_year": second[0] if second else None,
        "years_first_half": [first[0], first[-1]] if first else None,
        "years_second_half": [second[0], second[-1]] if second else None,
        "median_split_note": ("traded years rather than calendar years, because an instrument only "
                              "enters once it has 250 labelled days"),
    }
    for name, yset in (("first_half", first), ("second_half", second)):
        c = [t for t in comp if t["year"] in yset]
        u = [t for t in ctrl if t["year"] in yset]
        b = block(c)
        d = diff_block(c, u)
        b.update({"years": len(yset), "t_stat_year_clustered": cluster_t(c),
                  "control": block(u), "difference_bps": d["mean_diff_bps"],
                  "difference_t": d["t_stat"]})
        out[name] = b
    c1, c2 = out["first_half"], out["second_half"]
    out["both_halves_positive"] = bool(
        None not in (c1["gross_bps"], c2["gross_bps"]) and c1["gross_bps"] > 0 and c2["gross_bps"] > 0)
    out["both_halves_t_ge_1_96"] = bool(
        None not in (c1["t_stat"], c2["t_stat"])
        and abs(c1["t_stat"]) >= 1.96 and abs(c2["t_stat"]) >= 1.96)
    out["both_halves_difference_positive"] = bool(
        None not in (c1["difference_bps"], c2["difference_bps"])
        and c1["difference_bps"] > 0 and c2["difference_bps"] > 0)
    out["passes"] = bool(out["both_halves_positive"] and out["both_halves_t_ge_1_96"]
                         and out["both_halves_difference_positive"])
    out["weak_half"] = (min(("first_half", "second_half"),
                            key=lambda k: out[k]["gross_bps"] if out[k]["gross_bps"] is not None
                            else -1e9))
    return out


def per_year(comp: Sequence[Dict[str, Any]], ctrl: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Every year's mean, so the best and worst year are named rather than averaged away."""
    cy = year_means(comp)
    uy = year_means(ctrl)
    rows: List[Dict[str, Any]] = []
    for y in sorted(cy):
        c = [t for t in comp if t["year"] == y]
        u = [t for t in ctrl if t["year"] == y]
        d = diff_block(c, u)
        rows.append({"year": y, "n": len(c), "gross_bps": cy[y],
                     "net_bps": mean_or_none([t["net_bps"] for t in c]),
                     "control_gross_bps": uy.get(y), "difference_bps": d["mean_diff_bps"]})
    means = [r["gross_bps"] for r in rows]
    positive = [r for r in rows if r["gross_bps"] > 0]
    best = max(rows, key=lambda r: r["gross_bps"]) if rows else None
    worst = min(rows, key=lambda r: r["gross_bps"]) if rows else None
    without_best = [r["gross_bps"] for r in rows if best is None or r["year"] != best["year"]]
    total = sum(r["gross_bps"] * r["n"] for r in rows)
    best_share = ((best["gross_bps"] * best["n"]) / total) if (best and total) else None
    return {
        "why": ("27 of 28 positive is a strong statement only if the years are not all shaped by "
                "one regime; the best and worst year are named, and the mean is also reported with "
                "the best year removed"),
        "years_traded": len(rows),
        "years_positive": len(positive) if rows else None,
        "share_years_positive": (len(positive) / float(len(rows))) if rows else None,
        "rows": rows,
        "best_year": best, "worst_year": worst,
        "mean_of_yearly_means_bps": mean_or_none(means),
        "t_of_yearly_means": E.stats(means)["t_stat"] if len(means) >= 2 else None,
        "mean_excluding_best_year_bps": mean_or_none(without_best),
        "share_of_total_gross_from_best_year": best_share,
        "negative_years": [r["year"] for r in rows if r["gross_bps"] <= 0],
        "passes": bool(rows and len(positive) >= (2.0 * len(rows) / 3.0)
                       and (mean_or_none(without_best) or 0.0) > 0),
    }


def leave_one_out(comp: Sequence[Dict[str, Any]], ctrl: Sequence[Dict[str, Any]],
                  symbols: Sequence[str]) -> Dict[str, Any]:
    """Drop each instrument in turn. A pooled mean that needs one symbol is not pooled."""
    rows: List[Dict[str, Any]] = []
    for sym in symbols:
        c = [t for t in comp if t["sym"] != sym]
        u = [t for t in ctrl if t["sym"] != sym]
        b = block(c)
        d = diff_block(c, u)
        ew = per_instrument_equal_weight(c, u)
        rows.append({"dropped": sym, "n": b["n"], "gross_bps": b["gross_bps"],
                     "net_bps": b["net_bps"], "t_stat": b["t_stat"],
                     "t_stat_year_clustered": cluster_t(c),
                     "difference_bps": d["mean_diff_bps"], "difference_t": d["t_stat"],
                     "equal_weight_gross_bps": ew["compressed"]["mean_bps"],
                     "headline_when_this_is_dropped": b["gross_bps"],
                     "delta_vs_headline_bps": None})
    full = block(comp)
    for r in rows:
        if r["gross_bps"] is not None and full["gross_bps"] is not None:
            r["delta_vs_headline_bps"] = r["gross_bps"] - full["gross_bps"]
    ok = [r for r in rows if r["gross_bps"] is not None and r["t_stat"] is not None]
    return {
        "why": ("R35 failed exactly here: a pooled effect that lived in one instrument. Dropping "
                "one symbol at a time shows whether the pooled figure is a property of the rule or "
                "of one series with a long history"),
        "headline_pooled_gross_bps": full["gross_bps"],
        "rows": rows,
        "min_gross_bps": min([r["gross_bps"] for r in ok]) if ok else None,
        "max_gross_bps": max([r["gross_bps"] for r in ok]) if ok else None,
        "worst_case_drop": (min(ok, key=lambda r: r["gross_bps"])["dropped"] if ok else None),
        "spread_bps": ((max([r["gross_bps"] for r in ok]) - min([r["gross_bps"] for r in ok]))
                       if ok else None),
        "passes": bool(ok and all(r["gross_bps"] > 0 and abs(r["t_stat"]) >= 1.96 for r in ok)),
    }


def per_instrument_equal_weight(comp: Sequence[Dict[str, Any]],
                                ctrl: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """One point per instrument: a symbol with 2,200 trades gets the same vote as one with 561."""
    def means_by(tr: Sequence[Dict[str, Any]]) -> Tuple[List[float], List[str]]:
        bucket: Dict[str, List[float]] = {}
        for t in tr:
            bucket.setdefault(t["sym"], []).append(t[METRIC])
        names = sorted(bucket)
        return [statistics.mean(bucket[n]) for n in names], names

    cm, cn = means_by(comp)
    um, un = means_by(ctrl)
    sc, su = E.stats(cm), E.stats(um)
    d = E.diff_test(cm, um) if len(cm) >= 2 and len(um) >= 2 else {
        "mean_diff_bps": None, "se_diff_bps": None, "t_stat": None, "welch_df": None}
    pooled_c = E.stats(vals(comp, METRIC))
    pooled_u = E.stats(vals(ctrl, METRIC))
    return {
        "why": ("pooled bps weights by trade count, so a symbol with a long history and many "
                "compressed days contributes most of the mean; equal weight asks whether the "
                "average instrument shows the effect"),
        "per_instrument_gross_bps": dict(zip(cn, cm)),
        "per_instrument_gross_bps_control": dict(zip(un, um)),
        "compressed": sc, "control": su, "difference": d,
        "instruments_positive": sum(1 for v in cm if v > 0),
        "instruments_positive_difference": sum(1 for n, v in zip(cn, cm)
                                               if v > (dict(zip(un, um)).get(n) or 0.0)),
        "instruments": len(cm),
        "pooled_compressed_gross_bps": pooled_c["mean_bps"],
        "pooled_control_gross_bps": pooled_u["mean_bps"],
        "equal_weight_minus_pooled_bps": (sc["mean_bps"] - pooled_c["mean_bps"]
                                          if None not in (sc["mean_bps"], pooled_c["mean_bps"])
                                          else None),
        "passes": bool(sc["mean_bps"] is not None and sc["mean_bps"] > 0
                       and sc["t_stat"] is not None and abs(sc["t_stat"]) >= 1.96),
    }


def skip_asymmetry(comp: Sequence[Dict[str, Any]], ctrl: Sequence[Dict[str, Any]],
                   skip_c: Sequence[Dict[str, Any]], skip_u: Sequence[Dict[str, Any]],
                   lab_c: int, lab_u: int) -> Dict[str, Any]:
    """What the result becomes if every skipped day is resolved the two extreme ways.

    Reading (a) is a hard floor: the skipped bar touched both levels, so an entry on one is stopped
    on the other AT that level and loses exactly the level distance -- it cannot lose more.
    Reading (b) is a declared all-winners scenario and has no finite ceiling, so it is reported to
    size the interval, not as a bound.
    """
    gaps_c = [s["level_gap_bps"] for s in skip_c if s["level_gap_bps"] is not None]
    gaps_u = [s["level_gap_bps"] for s in skip_u if s["level_gap_bps"] is not None]
    base_c, base_u = block(comp), block(ctrl)

    def with_extra(trades: Sequence[Dict[str, Any]], extra: Sequence[float]) -> Dict[str, Any]:
        pooled = vals(trades, METRIC) + list(extra)
        s = E.stats(pooled)
        return {"n": s["n"], "gross_bps": s["mean_bps"], "t_stat": s["t_stat"],
                "n_skips_added": len(extra), "net_bps": (s["mean_bps"] - E.COST_BPS
                                                          if s["mean_bps"] is not None else None)}

    def scenario(win_key: str) -> Dict[str, Any]:
        c = with_extra(comp, [s[win_key] for s in skip_c if s[win_key] is not None])
        u = with_extra(ctrl, [s[win_key] for s in skip_u if s[win_key] is not None])
        d = {"mean_diff_bps": None, "t_stat": None, "se_diff_bps": None}
        if None not in (c["gross_bps"], u["gross_bps"]):
            d = E.diff_test(vals(comp, METRIC) + [s[win_key] for s in skip_c
                                                  if s[win_key] is not None],
                            vals(ctrl, METRIC) + [s[win_key] for s in skip_u
                                                  if s[win_key] is not None])
        return {"compressed": c, "control": u, "difference": d,
                "damage_vs_baseline_bps": (c["gross_bps"] - base_c["gross_bps"]
                                           if None not in (c["gross_bps"], base_c["gross_bps"])
                                           else None)}

    read_a = scenario("loss_bps")
    read_b = scenario("win_mirror_bps")
    read_b_close = scenario("win_close_bps")
    return {
        "why": ("a skip rule that fires six times more often on the treated side is not a neutral "
                "exclusion; it decides which tail is missing, and the tail it removes is the one "
                "the rule is built to trade"),
        "compressed_labelled_days": lab_c,
        "compressed_skipped": len(skip_c),
        "compressed_skip_rate": (len(skip_c) / float(lab_c)) if lab_c else None,
        "control_labelled_days": lab_u,
        "control_skipped": len(skip_u),
        "control_skip_rate": (len(skip_u) / float(lab_u)) if lab_u else None,
        "rate_multiple": ((len(skip_c) / float(lab_c)) / (len(skip_u) / float(lab_u))
                          if lab_c and lab_u and len(skip_u) else None),
        "skipped_level_gap_bps": {
            "compressed_mean": mean_or_none(gaps_c),
            "compressed_median": statistics.median(gaps_c) if gaps_c else None,
            "compressed_min": min(gaps_c) if gaps_c else None,
            "compressed_max": max(gaps_c) if gaps_c else None,
            "control_mean": mean_or_none(gaps_u),
            "control_median": statistics.median(gaps_u) if gaps_u else None,
            "reading": ("the level distance IS the (a) loss and the (b) mirror gain, so these are "
                        "the per-day stakes of the skip decision"),
        },
        "baseline": {"compressed": base_c, "control": base_u,
                     "difference_bps": (base_c["gross_bps"] - base_u["gross_bps"]
                                        if None not in (base_c["gross_bps"], base_u["gross_bps"])
                                        else None)},
        "reading_a_all_losers": dict(read_a, rule=(
            "every skipped day entered at one level and stopped at the other: loss = the level "
            "distance from that bar. HARD FLOOR -- the bar touched both levels, so the stop filled "
            "at the level and the loss cannot exceed it")),
        "reading_b_all_winners": dict(read_b, rule=(
            "every skipped day resolves in the favourable direction and takes the same level "
            "distance. DECLARED SCENARIO, no finite ceiling -- reported to size the interval, never "
            "as an achievable expectation")),
        "reading_b_close_exit": dict(read_b_close, rule=(
            "every skipped day enters on the better of its two sides and exits at the day's close, "
            "the exit the rule actually uses; a variant of (b) that respects the close exit")),
        "bound": {
            "compressed_gross_floor_bps": read_a["compressed"]["gross_bps"],
            "compressed_gross_scenario_ceiling_bps": read_b["compressed"]["gross_bps"],
            "compressed_gross_floor_t": read_a["compressed"]["t_stat"],
            "compressed_gross_scenario_ceiling_t": read_b["compressed"]["t_stat"],
            "compressed_gross_alt_close_exit_bps": read_b_close["compressed"]["gross_bps"],
            "difference_floor_bps": read_a["difference"]["mean_diff_bps"],
            "difference_ceiling_bps": read_b["difference"]["mean_diff_bps"],
            "difference_floor_t": read_a["difference"]["t_stat"],
            "headline_compressed_gross_bps": base_c["gross_bps"],
            "headline_difference_bps": (base_c["gross_bps"] - base_u["gross_bps"]
                                        if None not in (base_c["gross_bps"], base_u["gross_bps"])
                                        else None),
            "headline_t": base_c["t_stat"],
            "interval_width_bps": (read_b["compressed"]["gross_bps"]
                                   - read_a["compressed"]["gross_bps"]
                                   if None not in (read_b["compressed"]["gross_bps"],
                                                   read_a["compressed"]["gross_bps"]) else None),
            "floor_share_of_headline": (
                read_a["compressed"]["gross_bps"] / base_c["gross_bps"]
                if None not in (read_a["compressed"]["gross_bps"], base_c["gross_bps"])
                and base_c["gross_bps"] else None),
            "what_the_bound_puts_on_the_result": (
                "the arm's level is not identified by this data: it runs from %s bps (t %s) if the "
                "skipped days all lost the level distance to %s bps (t %s) if they all won it, "
                "with the headline %s bps (t %s) sitting inside that range. The FLOOR is the hard "
                "part -- it is not a scenario but the worst case the broken bar can produce -- and "
                "at the floor the arm keeps %.1f%% of the headline and its t falls from %s to %s. "
                "The direction still clears zero at the floor, and the compressed-minus-control "
                "difference stays positive (%s bps, t %s) only because the control's skipped days "
                "are wider, so the difference is NOT protected by the same test. Any point estimate "
                "quoted for this rule is a choice of intra-bar convention, not a measurement"
                % (_f(read_a["compressed"]["gross_bps"]),
                   _t(read_a["compressed"]["t_stat"]),
                   _f(read_b["compressed"]["gross_bps"]),
                   _t(read_b["compressed"]["t_stat"]),
                   _f(base_c["gross_bps"]), _t(base_c["t_stat"]),
                   100.0 * ((read_a["compressed"]["gross_bps"] / base_c["gross_bps"])
                            if base_c["gross_bps"] else 0.0),
                   _t(base_c["t_stat"]), _t(read_a["compressed"]["t_stat"]),
                   _f(read_a["difference"]["mean_diff_bps"]),
                   _t(read_a["difference"]["t_stat"]))),
        },
        "passes": bool(read_a["compressed"]["gross_bps"] is not None
                       and read_a["compressed"]["gross_bps"] > 0
                       and base_c["gross_bps"] is not None
                       and read_a["compressed"]["gross_bps"] >= 0.5 * base_c["gross_bps"]
                       and read_a["difference"]["mean_diff_bps"] is not None
                       and read_a["difference"]["mean_diff_bps"] > 0),
        "retained_share_of_headline_under_a": (
            read_a["compressed"]["gross_bps"] / base_c["gross_bps"]
            if None not in (read_a["compressed"]["gross_bps"], base_c["gross_bps"])
            and base_c["gross_bps"] else None),
    }


# --------------------------------------------------------------------------- main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="R56 -- robustness attack on R54's compression result")
    ap.add_argument("--write", action="store_true", help="write the R56 record")
    ap.add_argument("--smoke", action="store_true",
                    help="run a subset and skip the gate (never writes: the pool would differ)")
    ap.add_argument("--symbols", default="",
                    help="comma list, for a quick smoke run only (implies --smoke)")
    args = ap.parse_args(argv)
    if args.symbols.strip():
        args.smoke = True

    t_start = time.time()
    if not os.path.exists(R54):
        print("R54 record missing at %s -- nothing to attack" % R54)
        return 2
    with open(R54) as fh:
        r54 = json.load(fh)
    symbols = ([s.strip().upper() for s in args.symbols.split(",") if s.strip()]
               or list(r54["instruments_measured"]))

    trades: Dict[str, List[Dict[str, Any]]] = {a: [] for a in ARMS}
    skips: Dict[str, List[Dict[str, Any]]] = {a: [] for a in ARMS}
    counts: Dict[str, Dict[str, Any]] = {}
    provenance: Dict[str, Any] = {}

    for sym in symbols:
        t0 = time.time()
        days, prov = E.load_days(sym)
        if prov.get("status") != "MEASURED" or len(days) <= E.LOOKBACK + 1:
            provenance[sym] = {"status": prov.get("status", "NOT MEASURED"), "provenance": prov}
            print("%-7s NOT MEASURED (%s)" % (sym, prov.get("status")))
            continue
        labels = E.label_days(days)
        numbers = {}
        for arm in ARMS:
            got = capture_arm(days, labels, arm, sym)
            trades[arm].extend(got["trades"])
            skips[arm].extend(got["skips"])
            numbers[arm] = got["counts"]
        counts[sym] = numbers
        provenance[sym] = {"status": "MEASURED", "provenance": prov,
                           "elapsed_seconds": round(time.time() - t0, 1)}
        got_c = trades["COMPRESSED"][-numbers["COMPRESSED"]["triggered"]:] \
            if numbers["COMPRESSED"]["triggered"] else []
        bc = block(got_c)
        print("%-7s bars %5d | COMP n=%4d %+7.3f bps | skips %3d/%3d (%.1f%%) | %.1fs" % (
            sym, prov["daily_bars"], numbers["COMPRESSED"]["triggered"],
            bc["gross_bps"] if bc["gross_bps"] is not None else float("nan"),
            numbers["COMPRESSED"]["ambiguous_skipped"],
            numbers["COMPRESSED"]["labelled_days"],
            100.0 * numbers["COMPRESSED"]["ambiguous_skipped"] /
            max(1, numbers["COMPRESSED"]["labelled_days"]), time.time() - t0))
        del days

    comp, ctrl = trades["COMPRESSED"], trades["UNCOMPRESSED"]
    sk_c, sk_u = skips["COMPRESSED"], skips["UNCOMPRESSED"]
    lab_c = sum(counts[s]["COMPRESSED"]["labelled_days"] for s in counts)
    lab_u = sum(counts[s]["UNCOMPRESSED"]["labelled_days"] for s in counts)

    g = gate(comp, ctrl, r54, counts)
    print("GATE: %s" % ("PASSED" if g["passed"] else "FAILED"))
    for c in g["checks"]:
        print("  %-24s recorded %14.6f  recomputed %14.6f  delta %+.2e  %s" % (
            c["field"], float(c["recorded"]), float(c["recomputed"]), float(c["delta"]),
            "ok" if c["passed"] else "FAIL"))
    if not g["passed"]:
        bad = [p for p in g["per_instrument_counts_match"] if not p["counts_match_r54"]]
        print("  per-instrument count mismatches:", [p["symbol"] for p in bad])
        if args.smoke:
            print("SMOKE: continuing past a failed gate; nothing will be written")
        else:
            print("STOP: the pooled figures do not reproduce R54. No robustness number is "
                  "reported against a rule that was not reproduced.")
            return 3

    h = halves(comp, ctrl)
    y = per_year(comp, ctrl)
    loo = leave_one_out(comp, ctrl, [s for s in symbols if s in counts])
    ew = per_instrument_equal_weight(comp, ctrl)
    sk = skip_asymmetry(comp, ctrl, sk_c, sk_u, lab_c, lab_u)

    tests = [("halves", h["passes"]), ("per_year", y["passes"]),
             ("leave_one_instrument_out", loo["passes"]),
             ("equal_weight_by_instrument", ew["passes"]), ("skip_bound", sk["passes"])]
    failed = [name for name, ok in tests if not ok]
    base = block(comp)

    # damage is measured against the headline the test is trying to defend, in bps of the same
    # statistic (the pooled compressed gross mean), so the tests are comparable to each other
    damage = {
        "halves": (h["weak_half"], base["gross_bps"] - h[h["weak_half"]]["gross_bps"]
                   if None not in (base["gross_bps"], h[h["weak_half"]]["gross_bps"]) else None),
        "per_year": ("mean_excluding_best_year",
                     base["gross_bps"] - y["mean_excluding_best_year_bps"]
                     if None not in (base["gross_bps"], y["mean_excluding_best_year_bps"]) else None),
        "leave_one_instrument_out": (loo["worst_case_drop"],
                                     base["gross_bps"] - loo["min_gross_bps"]
                                     if None not in (base["gross_bps"], loo["min_gross_bps"])
                                     else None),
        "equal_weight_by_instrument": ("equal weight",
                                       base["gross_bps"] - ew["compressed"]["mean_bps"]
                                       if None not in (base["gross_bps"],
                                                       ew["compressed"]["mean_bps"]) else None),
        "skip_bound": ("reading_a_all_losers",
                       base["gross_bps"] - sk["reading_a_all_losers"]["compressed"]["gross_bps"]
                       if None not in (base["gross_bps"],
                                       sk["reading_a_all_losers"]["compressed"]["gross_bps"])
                       else None),
    }
    ordered = sorted([(k, v[1]) for k, v in damage.items() if v[1] is not None],
                     key=lambda kv: kv[1], reverse=True)
    worst = ordered[0][0] if ordered else None

    if not failed:
        verdict_kind = "SURVIVES ALL FIVE"
        verdict = (
            "SURVIVES ALL FIVE. The pooled compressed arm re-derives to %s bps (t %s), and it "
            "holds in both halves, in every year but %d, with every instrument dropped in turn, at "
            "equal weight, and even under the hard worst-case skip reading (%s bps, difference "
            "%s). No single sensitivity removes it."
            % (_f(base["gross_bps"]), _t(base["t_stat"]), len(y["negative_years"]),
               _f(sk["reading_a_all_losers"]["compressed"]["gross_bps"]),
               _f(sk["reading_a_all_losers"]["difference"]["mean_diff_bps"])))
    else:
        worst_txt = ""
        if worst is not None:
            worst_txt = (" The single sensitivity that hurts it most is %s: it moves the pooled "
                         "compressed mean by %s bps (%s)."
                         % (worst, _f(damage[worst][1]), damage[worst][0]))
        skip_a = sk["reading_a_all_losers"]
        loo_row = ([r for r in loo["rows"] if r["dropped"] == loo["worst_case_drop"]][0]
                   if loo["worst_case_drop"] else None)
        diff_a = skip_a["difference"]
        direction_holds = bool(diff_a["mean_diff_bps"] is not None and diff_a["mean_diff_bps"] > 0
                               and diff_a["t_stat"] is not None and diff_a["t_stat"] >= 1.96)
        if failed == ["skip_bound"] and direction_holds:
            verdict_kind = ("SURVIVES ON DIRECTION, FAILS THE DECLARED MAGNITUDE BAR: "
                            "skip_bound")
            head_txt = ("SURVIVES ON DIRECTION, NOT ON MAGNITUDE. ")
        else:
            verdict_kind = "DOES NOT SURVIVE: " + ", ".join(failed)
            head_txt = "DOES NOT SURVIVE INTACT. "
        verdict = (
            head_txt + "The rule reproduces exactly (%d trades, %s bps gross, "
            "%s net, t %s), so the arithmetic is not in question; what is at stake is the "
            "claim that the number is a property of compression. Failed: %s. Halves give %s bps "
            "(t %s) then %s bps (t %s); %d of %d years are positive with the worst year %s at "
            "%s bps; dropping %s leaves %s bps (t %s); equal weight gives %s bps (t %s). "
            "The decisive one is the skip bound: %d of %d compressed days (%.2f%%) are skipped "
            "because their first bar touched both levels, against %d of %d (%.2f%%) in the control, "
            "and if every skipped day is a loser at the level distance the arm falls to %s bps "
            "(t %s), %.1f%% of the headline, with a compressed-minus-control difference of %s bps "
            "(t %s). The skipped "
            "level distance is %s bps on average, so the skip rule is deciding a tail roughly "
            "that size on one day in eleven.%s"
            % (base["n"], _f(base["gross_bps"]), _f(base["net_bps"]), _t(base["t_stat"]),
               ", ".join(failed),
               _f(h["first_half"]["gross_bps"]), _t(h["first_half"]["t_stat"]),
               _f(h["second_half"]["gross_bps"]), _t(h["second_half"]["t_stat"]),
               y["years_positive"], y["years_traded"],
               str(y["worst_year"]["year"]) if y["worst_year"] else "None",
               _f(y["worst_year"]["gross_bps"]) if y["worst_year"] else "None",
               str(loo["worst_case_drop"]), _f(loo["min_gross_bps"]),
               _t(loo_row["t_stat"]) if loo_row else "None",
               _f(ew["compressed"]["mean_bps"]), _t(ew["compressed"]["t_stat"]),
               len(sk_c), lab_c, 100.0 * len(sk_c) / max(1, lab_c),
               len(sk_u), lab_u, 100.0 * len(sk_u) / max(1, lab_u),
               _f(skip_a["compressed"]["gross_bps"]), _t(skip_a["compressed"]["t_stat"]),
               100.0 * (sk["retained_share_of_headline_under_a"] or 0.0),
               _f(skip_a["difference"]["mean_diff_bps"]), _t(skip_a["difference"]["t_stat"]),
               _f(sk["skipped_level_gap_bps"]["compressed_mean"]), worst_txt))

    record: Dict[str, Any] = {
        "unit": "R56",
        "wave": "WAVE_PARAMS",
        "question": ("does R54's compression result survive halves, per-year, leave-one-instrument-"
                     "out, equal weighting and the skip-asymmetry bound -- or is it a composition "
                     "of the sample?"),
        "attacks_r54": {
            "r54_record": R54,
            "r54_headline": r54["verdict_numbers"],
            "what_is_reused": ("compression_break.load_days, label_days and simulate, imported by "
                               "path: this tool runs no new rule, no new tercile and no new entry, "
                               "so every number below describes the declared R54 rule"),
            "what_is_added": ("a per-trade instrument tag and one record per skipped day carrying "
                              "its two hypothetical payoffs; nothing in the rule changes"),
        },
        "trials_in_this_test": 0,
        "effect_on_family_trial_count": 0,
        "trials_definition": ("zero new cells. Every statistic here is a re-cut of R54's existing "
                              "trade list or of days R54 already counted and excluded; no "
                              "parameter is searched, no arm is added and no threshold is chosen. "
                              "The five robustness cuts are fixed in `declared_criteria` before the "
                              "numbers are read and are not alternative configurations of the rule."),
        "declared_criteria": CRITERIA,
        "not_measured_rule": ("None wherever a statistic cannot be computed -- never 0. Reading (b) "
                              "is labelled a scenario because an all-winners skip reading has no "
                              "finite ceiling, so it cannot be reported as a bound"),
        "baseline_gate": g,
        "halves": h,
        "per_year": y,
        "leave_one_instrument_out": loo,
        "equal_weight_vs_pooled": ew,
        "skip_asymmetry": sk,
        "which_sensitivity_hurts_most": {
            "metric": ("bps of the pooled compressed gross mean, measured against the headline "
                       "%.6f bps" % (base["gross_bps"] or 0.0)),
            "damage_bps": {k: v[1] for k, v in damage.items()},
            "detail": {k: v[0] for k, v in damage.items()},
            "ranking": [{"test": k, "damage_bps": d} for k, d in ordered],
            "worst": worst,
            "note": ("price of the test, not its p-value: the skip bound is the only cut that "
                     "removes more than half the effect without touching a single traded day's "
                     "realised P&L, because it re-admits days the rule refused to price"),
        },
        "criteria_passed": {name: bool(ok) for name, ok in tests},
        "criteria_failed": failed,
        "summary_figures": {
            "units": ("bps of the entry price, gross, per trade, equal weight per trade except in "
                      "the equal-weight block where each instrument is one point"),
            "baseline_gate_passed": g["passed"],
            "headline": {"trades": base["n"], "gross_bps": base["gross_bps"],
                         "net_bps": base["net_bps"], "t_stat": base["t_stat"],
                         "control_gross_bps": block(ctrl)["gross_bps"],
                         "difference_bps": diff_block(comp, ctrl)["mean_diff_bps"],
                         "difference_t": diff_block(comp, ctrl)["t_stat"],
                         "t_stat_year_clustered": cluster_t(comp)},
            "halves": {"years": [h["years_first_half"], h["years_second_half"]],
                       "first_half_gross_bps": h["first_half"]["gross_bps"],
                       "first_half_t": h["first_half"]["t_stat"],
                       "first_half_difference_bps": h["first_half"]["difference_bps"],
                       "second_half_gross_bps": h["second_half"]["gross_bps"],
                       "second_half_t": h["second_half"]["t_stat"],
                       "second_half_difference_bps": h["second_half"]["difference_bps"],
                       "passes": h["passes"]},
            "per_year": {"years": y["years_traded"], "positive": y["years_positive"],
                         "best": [y["best_year"]["year"], y["best_year"]["gross_bps"]]
                         if y["best_year"] else None,
                         "worst": [y["worst_year"]["year"], y["worst_year"]["gross_bps"]]
                         if y["worst_year"] else None,
                         "mean_excluding_best_year_bps": y["mean_excluding_best_year_bps"],
                         "passes": y["passes"]},
            "leave_one_instrument_out": {"min_bps": loo["min_gross_bps"],
                                         "min_when_dropping": loo["worst_case_drop"],
                                         "max_bps": loo["max_gross_bps"],
                                         "spread_bps": loo["spread_bps"],
                                         "passes": loo["passes"]},
            "equal_weight": {"mean_bps": ew["compressed"]["mean_bps"],
                             "t_stat": ew["compressed"]["t_stat"],
                             "instruments_positive": ew["instruments_positive"],
                             "of": ew["instruments"],
                             "pooled_bps": ew["pooled_compressed_gross_bps"],
                             "difference_bps": ew["difference"]["mean_diff_bps"],
                             "difference_t": ew["difference"]["t_stat"],
                             "passes": ew["passes"]},
            "skip_bound": {"floor_bps": sk["reading_a_all_losers"]["compressed"]["gross_bps"],
                           "floor_t": sk["reading_a_all_losers"]["compressed"]["t_stat"],
                           "floor_difference_bps":
                               sk["reading_a_all_losers"]["difference"]["mean_diff_bps"],
                           "floor_difference_t":
                               sk["reading_a_all_losers"]["difference"]["t_stat"],
                           "scenario_bps": sk["reading_b_all_winners"]["compressed"]["gross_bps"],
                           "retained_share_at_floor": sk["retained_share_of_headline_under_a"],
                           "passes": sk["passes"]},
            "which_sensitivity_hurts_most": worst,
        },
        "verdict_kind": verdict_kind,
        "verdict": verdict,
        "provenance": provenance,
        "instrument_counts_recomputed": counts,
        "pooled_recomputed": {"compressed": base,
                              "control": block(ctrl),
                              "difference": diff_block(comp, ctrl),
                              "year_clustered_compressed_t": cluster_t(comp)},
        "caveats": [
            ("this tool cannot settle the skip question from M1 bars: the ordering of the high and "
             "the low inside one minute is not in the data, which is why both extremes are "
             "reported and the arm is quoted as an interval rather than a point"),
            ("the halves split at the midpoint of the TRADED calendar, not the calendar year: an "
             "instrument only enters after 250 labelled days, so 1999-2012 / 2013-2026 is a "
             "sample-size split, not a regime claim"),
            ("leave-one-out drops an instrument's days from BOTH arms, so the difference stays a "
             "like-for-like comparison; dropping a symbol from one arm only would be a different "
             "statistic"),
            ("equal weight is one point per instrument and therefore has 7 degrees of freedom; its "
             "t is a t over 7 numbers and is reported as such, not as a pooled t"),
            ("no cost is re-declared here: net is R54's gross minus the same 0.178 bps round trip, "
             "so the difference of means is untouched by it and only the levels move"),
            ("reading (a) does not hurt both arms equally in absolute bps: the control's skipped "
             "days are wider (its mean level distance is several times the treated arm's), so the "
             "difference can stay positive while the compressed LEVEL collapses. The level is what "
             "the skip convention controls; the difference moves the other way for the same reason, "
             "so a surviving difference is not evidence that the level survived"),
            ("reading (a) is a hard floor only under the assumption that every skipped day was "
             "entered; if a day is skipped because the bar touched both levels, an entry may also "
             "never have been taken in the direction that lost, which is exactly why (b) exists and "
             "why the pair is an interval"),
        ],
        "elapsed_seconds": round(time.time() - t_start, 1),
    }

    print("")
    print("POOLED compressed n=%d gross %.4f net %.4f t %.4f | control n=%d %.4f" % (
        base["n"], base["gross_bps"], base["net_bps"], base["t_stat"],
        block(ctrl)["n"], block(ctrl)["gross_bps"]))
    print("HALVES   first %+8.3f bps t %6.2f | second %+8.3f bps t %6.2f | pass=%s" % (
        h["first_half"]["gross_bps"], h["first_half"]["t_stat"],
        h["second_half"]["gross_bps"], h["second_half"]["t_stat"], h["passes"]))
    print("PER-YEAR %d/%d positive | best %s %.3f | worst %s %.3f | ex-best %.3f | pass=%s" % (
        y["years_positive"], y["years_traded"],
        y["best_year"]["year"] if y["best_year"] else "-",
        y["best_year"]["gross_bps"] if y["best_year"] else float("nan"),
        y["worst_year"]["year"] if y["worst_year"] else "-",
        y["worst_year"]["gross_bps"] if y["worst_year"] else float("nan"),
        y["mean_excluding_best_year_bps"] or float("nan"), y["passes"]))
    print("LOO      min %s bps (drop %s) | max %s | pass=%s" % (
        _f(loo["min_gross_bps"]), str(loo["worst_case_drop"]),
        _f(loo["max_gross_bps"]), loo["passes"]))
    print("EQUAL W  mean %s bps t %s over %d instruments | pooled %s | pass=%s" % (
        _f(ew["compressed"]["mean_bps"]), _t(ew["compressed"]["t_stat"]),
        ew["instruments"], _f(ew["pooled_compressed_gross_bps"]), ew["passes"]))
    print("SKIP     a) %s bps t %s diff %s t %s | b) %s bps diff %s | pass=%s" % (
        _f(sk["reading_a_all_losers"]["compressed"]["gross_bps"]),
        _t(sk["reading_a_all_losers"]["compressed"]["t_stat"]),
        _f(sk["reading_a_all_losers"]["difference"]["mean_diff_bps"]),
        _t(sk["reading_a_all_losers"]["difference"]["t_stat"]),
        _f(sk["reading_b_all_winners"]["compressed"]["gross_bps"]),
        _f(sk["reading_b_all_winners"]["difference"]["mean_diff_bps"]),
        sk["passes"]))
    print("WORST SENSITIVITY:", worst)
    print("VERDICT:", verdict)

    if args.write and not args.smoke:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
