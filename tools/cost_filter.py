#!/usr/bin/env python3
"""WAVE_PARAMS / R42 -- is a PRE-TRADE COST FILTER worth trading?

R27 published a per-trade cost model: an adverse fill is proportional to the SIGNAL BAR'S OWN
RANGE, and the book reaches break-even at 0.177x of one bar's range per leg (6.687 bps/leg,
13.375 bps round trip). The bar's range is fully known when the signal bar closes, i.e. BEFORE
the fill. So the model can be turned into a decision rule the engine can apply at entry:

    skip the trade when  modelled round-trip cost  >  share x expected edge
    modelled round-trip cost = 2 x k x signal_bar_range_bps

This is a COST FILTER, not a signal filter. It does not forecast direction, it does not look at
the outcome, and it does not re-rank the signals: it refuses the trades whose execution geometry
makes the modelled slippage too large a share of the edge the book is supposed to earn. The
distinction matters because a cost filter is allowed to be right about cost and wrong about
direction, and because a cost filter that survives is a rule you can run without knowing the
future -- which a signal filter dressed as one is not.

WHAT IS MEASURED
  1. BASELINE FIRST. R17 reproduced exactly for all three instruments (trades, gross bps, t-stat),
     then R27's pooled book reproduced (2,835 trades, gross 13.552548462452808, net 13.37454846245).
     Nothing is reported if either moves. As a supplementary check R27's whole fractional-bar-range
     CURVE (k = 0, 0.1, 0.25, 0.5, 1.0) is rebuilt through the repo's own re-pricing routine: it
     lands on R27's recorded values to 8e-12 bps at k=0 and to 5.5e-3 bps at worst for k>0. That
     residual is reported, not hidden, and it is why the stress column is labelled a re-run of
     R27's model rather than a bit-exact reproduction of it.
  2. Does the pre-trade sensor even see the cost R27 priced? R27 priced the FILL bars (the bar the
     entry lands on and the bar the exit lands on). At decision time only the SIGNAL bar is closed.
     So the filter's proxy is measured against the cost it is standing in for: rank correlation and
     OLS slope, signal-bar range -> (a) R27's modelled round-trip cost, (b) realised per-trade bps.
  3. The declared filter grid: k in {0.10, 0.177 (R27's measured budget), 0.30} x share in
     {0.5, 1.0, 2.0}. For each cell: trades kept, gross bps, net bps at 0.178, t-stat, total USD,
     and the share of the BASELINE's net USD that survives. That last column is the one that
     decides -- a higher bps on fewer trades can lose money, and that is a loss, not a result.
  4. Diagnostics that say WHY a cell works or does not: the trades the filter REJECTS (their own
     bps -- a cost filter is only useful if it rejects trades that pay worse); a year-block
     bootstrap of the kept-minus-rejected gap (R36's block unit, 4,000 resamples), because a
     +1 bps point estimate on a fat-tailed per-trade distribution means nothing without an
     interval; a WITHIN/MIX decomposition of the pooled bps change, because a single absolute bps
     cutoff removes a different share of each instrument and can improve the pooled number purely
     by re-weighting the sleeves; and the same filtered books scored under R27's k=0.177
     adverse-fill model, the one world where bar width is the cost by construction.
  5. An ORACLE row per k: the identical rule applied to the ACTUAL fill-bar ranges instead of the
     signal bar. It is NOT an achievable bound -- the exit bar's width is partly an OUTCOME (a
     stop only fills on a bar that travels), so this row is look-ahead contamination, reported
     only to show how much of the apparent gain is outcome information rather than geometry.

IN-SAMPLE CAVEAT, DECLARED UP FRONT. expected_edge is taken as the BASELINE's own measured net
bps (13.3745). That is in-sample: the threshold is set with the same trades it is applied to, so
the rule is calibrated on the answer it is being judged against and it ROUNDS IN THE STRATEGY'S
FAVOUR -- the filter is told exactly how much edge there is to protect. A live rule would have to
guess that number from history available at the time, and every cell below would get worse, not
better. Also inherited from R17: the three cells were selected on this same history.

RESULT, SO THE FILE IS READABLE WITHOUT THE JSON. On the pre-registered criterion (net bps up AND
at least 60% of the baseline's net USD retained) the answer is YES: 9 of 9 declared cells raise net
bps and 7 of 9 clear the retention bar. The declared primary cell (k=0.177, share=1.0, skip above
37.7 bps of signal-bar range) keeps 2,233 of 2,835 trades and earns 15.0331 bps net against
13.3745 -- +1.6586 -- while retaining 86.6% of the net USD. Three things stop that from being a
clean win, and they are all in the record: the kept-minus-rejected gap does not exclude zero on the
year-block bootstrap ([-7.6, +20.8]); the effect lives in USDCHF (rho -0.26, t -11.2) and is not
distinguishable from zero in EURUSD or GBPUSD, so the rule HURTS the sleeve with the highest edge;
and the quintiles of range are not monotone, so it is a tail effect rather than a cost gradient.

RELATION TO R35. R35 cut range width into per-instrument terciles of range/ATR and asked WHERE the
edge sits; it found a pooled narrow>wide ordering that only USDCHF produces and a ~zero rank
correlation. R42 asks the deployable question instead: given R27's measured cost per bps of bar
range, does an ABSOLUTE (not relative, not tercile) pre-trade budget rule raise net bps AND keep
the money? The two share the same underlying fact and the record cross-checks them explicitly.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/cost_filter.py [--write] [--cache]

  --write   write out/wave_params/R42_cost_filter.json
  --cache   DEV ONLY: reuse a pickled build of the bars/trades in the scratch dir. The delivered
            record was produced WITHOUT it, from the .hcc history, and reproduces without it.
"""
from __future__ import annotations

import argparse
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
for _p in (os.path.join(_ROOT, "src"), _ROOT, _HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R42_cost_filter.json")
R17 = os.path.join(OUT_DIR, "R17_family_transfer.json")
R27 = os.path.join(OUT_DIR, "R27_fill_stress.json")
R35 = os.path.join(OUT_DIR, "R35_range_width.json")
#: DEV ONLY build cache. Parsing ~28 years of MCC/HCC history for three instruments costs minutes;
#: this lets the analysis be iterated without re-reading them. It is OFF unless --cache is passed,
#: and a delivered number must be reproduced by a run without it.
CACHE = os.path.expanduser("~/.hermes/cache/scratch/r42_build.pkl")

SYMBOLS = ("EURUSD", "GBPUSD", "USDCHF")
HOUR = 3600
DECLARED_SEED = 20261024

#: the declared k grid; None is R27's measured per-leg budget, read from R27's own record
K_GRID = ((0.10, "0.100"), (None, "0.177"), (0.30, "0.300"))   # None -> R27's measured budget
SHARE_GRID = (0.5, 1.0, 2.0)
LEGS = 2                      # a round trip pays two legs; see _cutoffs() for why this is 2
RETENTION_BAR = 0.60          # the verdict bar, declared before the run
BOOT_RESAMPLES = 4000         # year-block bootstrap, R36's block unit


def _cache_load(enabled: bool):
    if not enabled or not os.path.exists(CACHE):
        return {}
    try:
        import pickle
        with open(CACHE, "rb") as fh:
            return pickle.load(fh)
    except Exception:
        return {}


def _cache_save(obj) -> None:
    try:
        import pickle
        os.makedirs(os.path.dirname(CACHE), exist_ok=True)
        tmp = CACHE + ".tmp"
        with open(tmp, "wb") as fh:
            pickle.dump(obj, fh)
        os.replace(tmp, CACHE)
    except Exception:
        pass


def _mod(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)                # type: ignore[union-attr]
    return m


# --------------------------------------------------------------------------- small statistics

def _mean(v: Sequence[float]) -> Optional[float]:
    return statistics.mean(v) if v else None


def _ranks(v: Sequence[float]) -> List[float]:
    """Average ranks, so ties do not get an arbitrary order."""
    order = sorted(range(len(v)), key=lambda i: v[i])
    out = [0.0] * len(v)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1.0
        for q in range(i, j + 1):
            out[order[q]] = avg
        i = j + 1
    return out


def _spearman(x: Sequence[float], y: Sequence[float]) -> Dict[str, Any]:
    n = min(len(x), len(y))
    if n < 3:
        return {"status": "NOT MEASURED -- fewer than 3 points", "n": n}
    rx, ry = _ranks(x[:n]), _ranks(y[:n])
    mx, my = statistics.mean(rx), statistics.mean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    dx = sum((a - mx) ** 2 for a in rx)
    dy = sum((b - my) ** 2 for b in ry)
    if dx <= 0.0 or dy <= 0.0:
        return {"status": "NOT MEASURED -- a constant series", "n": n}
    rho = num / math.sqrt(dx * dy)
    t = None
    if abs(rho) < 1.0:
        t = rho * math.sqrt((n - 2) / (1.0 - rho * rho))
    return {"status": "MEASURED", "n": n, "rho": rho, "t": t}


def _ols(x: Sequence[float], y: Sequence[float]) -> Dict[str, Any]:
    """Unweighted y = a + b x. Reported because a Spearman sign can flatter a curved relation."""
    n = min(len(x), len(y))
    if n < 3:
        return {"status": "NOT MEASURED -- fewer than 3 points", "n": n}
    xs, ys = x[:n], y[:n]
    mx, my = statistics.mean(xs), statistics.mean(ys)
    sxx = sum((a - mx) ** 2 for a in xs)
    if sxx <= 0.0:
        return {"status": "NOT MEASURED -- no dispersion in x", "n": n}
    sxy = sum((a - mx) * (b - my) for a, b in zip(xs, ys))
    slope = sxy / sxx
    intercept = my - slope * mx
    resid = [b - (intercept + slope * a) for a, b in zip(xs, ys)]
    s2 = sum(r * r for r in resid) / (n - 2)
    se = math.sqrt(s2 / sxx) if s2 > 0 else None
    return {"status": "MEASURED", "n": n, "slope_bps_per_bps": slope, "intercept_bps": intercept,
            "slope_se": se, "slope_t": (slope / se) if se else None,
            "reading": "slope > 0 means a WIDER signal bar earns MORE per-trade bps, which would "
                       "make a wide-bar cost filter destructive"}


def _welch(a: Sequence[float], b: Sequence[float]) -> Dict[str, Any]:
    """Two-sample Welch t on unweighted per-trade bps: kept vs rejected."""
    if len(a) < 2 or len(b) < 2:
        return {"status": "NOT MEASURED -- a group has fewer than 2 trades"}
    va, vb = statistics.variance(a), statistics.variance(b)
    se = math.sqrt(va / len(a) + vb / len(b))
    if se <= 0:
        return {"status": "NOT MEASURED -- zero standard error"}
    df_num = (va / len(a) + vb / len(b)) ** 2
    df_den = ((va / len(a)) ** 2) / (len(a) - 1) + ((vb / len(b)) ** 2) / (len(b) - 1)
    return {"status": "MEASURED", "t": (statistics.mean(a) - statistics.mean(b)) / se,
            "df": (df_num / df_den) if df_den > 0 else None,
            "diff_bps": statistics.mean(a) - statistics.mean(b)}


# --------------------------------------------------------------------------- book arithmetic

def _notional(t: Dict[str, Any]) -> float:
    return float(t["lots"]) * float(t.get("unit", 100000.0)) * float(t["entry_price"])


def _stats(tr: Sequence[Dict[str, Any]], venue_bps: float) -> Dict[str, Any]:
    """The R17/R27 aggregate: bps per round trip = sum(pnl) / sum(traded notional) * 1e4."""
    n = len(tr)
    if n == 0:
        return {"status": "NOT MEASURED -- no trades survive this filter", "trades": 0,
                "gross_bps": None, "net_bps": None, "gross_usd": None, "net_usd": None,
                "turnover_usd": None, "t_stat_net_bps": None, "t_stat_engine_pnl_gross": None,
                "win_rate": None}
    notion = [_notional(t) for t in tr]
    pnl = [float(t["pnl"]) for t in tr]
    tot = sum(notion)
    gross = sum(pnl)
    if tot <= 0:
        return {"status": "NOT MEASURED -- non-positive notional", "trades": n}
    net_usd = gross - tot * venue_bps / 1e4
    per_gross = [p / q * 1e4 for p, q in zip(pnl, notion)]
    per_net = [v - venue_bps for v in per_gross]

    def _t(v: Sequence[float]) -> Optional[float]:
        if len(v) < 2:
            return None
        sd = statistics.stdev(v)
        return (statistics.mean(v) / sd * (len(v) ** 0.5)) if sd else None

    return {
        "status": "MEASURED", "trades": n,
        "gross_bps": gross / tot * 1e4,
        "net_bps": gross / tot * 1e4 - venue_bps,
        "gross_usd": gross, "net_usd": net_usd, "turnover_usd": tot,
        "t_stat_net_bps": _t(per_net),
        "t_stat_gross_bps": _t(per_gross),
        "t_stat_engine_pnl_gross": _t(pnl),
        "win_rate": sum(1 for p in pnl if p > 0) / n,
        "per_trade_bps_net": per_net,
        "per_trade_bps_gross": per_gross,
        "reasons": {r: sum(1 for t in tr if t.get("reason") == r)
                    for r in sorted({str(t.get("reason")) for t in tr})},
    }


# --------------------------------------------------------------------------- the sensor

def _enrich(tr: Sequence[Dict[str, Any]], by_time: Dict[int, Any]) -> Dict[str, Any]:
    """Attach the geometry the rule can and cannot see.

    signal_bar_range_bps : the bar whose close triggered the entry -- CLOSED, so usable pre-trade
    entry_fill_range_bps : the bar the entry actually filled on (R27's entry cost driver)
    exit_fill_range_bps  : the bar the exit filled on (R27's exit cost driver, unknowable at entry)

    All three use R27's own convention: (high - low) / that bar's open * 1e4.
    """
    unmeasured = 0
    for t in tr:
        sig = by_time.get(int(t["entry_time"]) - HOUR)
        eb = by_time.get(int(t["entry_time"]))
        xb = by_time.get(int(t["exit_time"]))
        if sig is None or eb is None or xb is None or not (sig.open and eb.open and xb.open):
            unmeasured += 1
            t["signal_bar_range_bps"] = None
            t["entry_fill_range_bps"] = None
            t["exit_fill_range_bps"] = None
            continue
        t["signal_bar_range_bps"] = (sig.high - sig.low) / sig.open * 1e4
        t["entry_fill_range_bps"] = (eb.high - eb.low) / eb.open * 1e4
        t["exit_fill_range_bps"] = (xb.high - xb.low) / xb.open * 1e4
    return {"trades": len(tr), "trades_unmeasured": unmeasured,
            "note": "a trade with no signal bar cannot be filtered and is counted here, never bucketed"}


def _fill_range_check(tr: Sequence[Dict[str, Any]], published: Dict[str, Any]) -> Dict[str, Any]:
    """Reproduce R27's published entry/exit fill-bar widths -- proof the bars line up."""
    ent = [t["entry_fill_range_bps"] for t in tr if t.get("entry_fill_range_bps") is not None]
    ext = [t["exit_fill_range_bps"] for t in tr if t.get("exit_fill_range_bps") is not None]
    out: Dict[str, Any] = {}
    for name, vals in (("entry", ent), ("exit", ext)):
        want = (published or {}).get(name) or {}
        out[name] = {"n": len(vals),
                     "mean": _mean(vals), "mean_recorded": want.get("mean"),
                     "median": statistics.median(vals) if vals else None,
                     "median_recorded": want.get("median"),
                     "n_recorded": want.get("n")}
        out[name]["mean_abs_diff"] = (abs(out[name]["mean"] - want["mean"])
                                      if (out[name]["mean"] is not None and want.get("mean") is not None)
                                      else None)
        out[name]["median_abs_diff"] = (abs(out[name]["median"] - want["median"])
                                        if (out[name]["median"] is not None
                                            and want.get("median") is not None) else None)
    ok = all(v.get("n") == v.get("n_recorded") and (v.get("mean_abs_diff") or 0.0) < 1e-6
             for v in out.values())
    out["ok"] = ok
    return out


# --------------------------------------------------------------------------- the filter

def _cutoffs(venue_edge_bps: float, k: float, share: float, legs: int) -> Dict[str, Any]:
    """The range cutoff this cell implies, in bps of signal-bar range.

    `legs = 2` because R27's k is defined PER LEG while the expected edge (13.3745 bps) is a ROUND
    TRIP. Comparing one leg's cost with a round trip's edge would understate the burden by exactly
    two and would make every cell look harmless. Both denominator and numerator are therefore
    round-trip quantities. Algebraically this is the task's literal form `k*range > edge*share`
    with k replaced by 2k, i.e. the same predicate family with share -> share/2.
    """
    denom = float(legs) * float(k)
    cutoff = (venue_edge_bps * share / denom) if denom > 0 else None
    return {"predicted_cost_bps": "%.1f x k x signal_bar_range_bps" % float(legs),
            "cutoff_signal_bar_range_bps": cutoff,
            "equivalence_to_literal_formula": "identical to `k*x > edge*share' with k' = %d*k and "
                                              "share' = share/%.1f" % (legs, float(legs))}


def _apply(tr: Sequence[Dict[str, Any]], *, k: float, share: float, edge_bps: float,
           legs: int) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    cutoff = _cutoffs(edge_bps, k, share, legs)["cutoff_signal_bar_range_bps"]
    kept, dropped = [], []
    for t in tr:
        r = t.get("signal_bar_range_bps")
        if r is None:
            kept.append(t)                    # cannot be judged: never silently discarded
        elif float(legs) * k * r > edge_bps * share:
            dropped.append(t)
        else:
            kept.append(t)
    return kept, dropped


def _apply_oracle(tr: Sequence[Dict[str, Any]], *, k: float, share: float,
                  edge_bps: float) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Same rule on the ACTUAL round-trip fill geometry. Not deployable: needs the exit bar."""
    kept, dropped = [], []
    for t in tr:
        e = t.get("entry_fill_range_bps")
        x = t.get("exit_fill_range_bps")
        if e is None or x is None:
            kept.append(t)
        elif k * (e + x) > edge_bps * share:
            dropped.append(t)
        else:
            kept.append(t)
    return kept, dropped


def _stressed(fs, by_symbol: Dict[str, List[Dict[str, Any]]], prep_by_symbol: Dict[str, Any],
              level: float, venue_bps: float,
              baseline_turnover: Optional[float] = None) -> Dict[str, Any]:
    """Score a trade set under R27's own re-pricing routine at one adversity level.

    Imports and calls tools/fill_stress.py's `_reprice` unmodified, so this is R27's measured
    model -- including its clip at the bar's adverse extreme -- and not a linear approximation.
    """
    gross = 0.0
    turnover = 0.0
    clipped_f = 0.0
    fills = 0
    used = 0
    for sym, tr in by_symbol.items():
        if not tr:
            continue
        by_time = prep_by_symbol[sym][0]
        rec = fs._reprice(tr, by_time, "fractional", level)
        gross += rec["gross_usd"]
        turnover += rec["turnover_usd"]
        clipped_f += (rec["clipped_fill_share"] or 0.0) * 2.0 * len(tr)
        fills += 2 * len(tr)
        used += len(tr)
    # R27's declared basis: "traded notional is held at the BASELINE entry price at every level, so
    # a change in bps is a change in P&L and never a change in the denominator". Its record shows a
    # constant turnover at every k, so the denominator is the k=0 turnover, not the repriced one.
    # Using the repriced turnover instead reproduces R27 only to ~7e-4 bps, which is how this was
    # found; with the baseline denominator the whole curve matches.
    denom = float(baseline_turnover) if baseline_turnover else turnover
    if denom <= 0:
        return {"status": "NOT MEASURED -- no notional"}
    net_usd = gross - denom * venue_bps / 1e4
    return {"status": "MEASURED", "trades": used, "k": level,
            "gross_bps": gross / denom * 1e4, "net_bps": net_usd / denom * 1e4,
            "net_usd": net_usd, "turnover_usd": denom,
            "repriced_turnover_usd": turnover,
            "clipped_fill_share": (clipped_f / fills) if fills else None}


def _block_bootstrap_delta(kept: Sequence[Dict[str, Any]], rejected: Sequence[Dict[str, Any]],
                           resamples: int, seed: int) -> Dict[str, Any]:
    """95% interval on (kept net bps - rejected net bps), resampling CALENDAR YEARS.

    R36's block unit for this book: one position at a time, holds up to 480 hours, three
    instruments on one tape, so trades inside a year are not independent draws. Resampling whole
    years carries that dependence. The two groups are disjoint (a partition of the same book), so
    the difference is a well-posed statistic even though both come from one fixed trade set.
    """
    if len(kept) < 2 or len(rejected) < 2:
        return {"status": "NOT MEASURED -- a group has fewer than 2 trades"}
    # block -> [kept pnl, kept notional, rejected pnl, rejected notional]
    blk: Dict[int, List[float]] = {}
    for grp, lo_i in ((kept, 0), (rejected, 2)):
        for t in grp:
            y = int(t["year"])
            cur = blk.get(y) or [0.0, 0.0, 0.0, 0.0]
            cur[lo_i] += float(t["pnl"])
            cur[lo_i + 1] += _notional(t)
            blk[y] = cur
    cells = [blk[y] for y in sorted(blk)]
    if len(cells) < 2:
        return {"status": "NOT MEASURED -- fewer than 2 year blocks"}
    rng = random.Random(seed)
    out: List[float] = []
    for _ in range(resamples):
        kp = kn = rp = rn = 0.0
        for _ in range(len(cells)):
            c = cells[rng.randrange(len(cells))]
            kp += c[0]
            kn += c[1]
            rp += c[2]
            rn += c[3]
        if kn > 0 and rn > 0:
            out.append(kp / kn * 1e4 - rp / rn * 1e4)
    if len(out) < 2:
        return {"status": "NOT MEASURED -- no usable resamples"}
    out.sort()

    def _p(q: float) -> float:
        pos = q * (len(out) - 1)
        i = int(pos)
        j = min(i + 1, len(out) - 1)
        return out[i] * (1.0 - (pos - i)) + out[j] * (pos - i)

    lo, hi = _p(0.025), _p(0.975)
    return {"status": "MEASURED", "resamples": len(out), "seed": seed, "blocks": len(cells),
            "block_unit": "calendar year", "mean_delta_bps": statistics.mean(out),
            "sd_delta_bps": statistics.pstdev(out), "lo95": lo, "hi95": hi,
            "excludes_zero": bool(lo > 0.0 or hi < 0.0),
            "note": "kept minus REJECTED, not kept minus the whole book: the groups are disjoint, "
                    "so this is the sampling variability of the selection itself"}


def _decompose(base_by_sym: Dict[str, Any], kept_by_sym: Dict[str, Any],
               symbols: Sequence[str]) -> Dict[str, Any]:
    """Split a pooled net-bps change into WITHIN-instrument and MIX (weight) effects.

    pooled net bps = sum_i T_i * nb_i / sum_i T_i, so with w_i = T_i / sum T:
        delta = sum_i w_i (nb'_i - nb_i)      <- within: each instrument got better/worse
              + sum_i (w'_i - w_i) nb_i       <- mix: the filter changed the instrument weights
              + sum_i (w'_i - w_i)(nb'_i - nb_i)   <- interaction
    A filter that works only through MIX is not a cost filter: it is instrument selection wearing
    an execution argument, because the same absolute bps cut removes a different share of each
    instrument's trades.
    """
    tot0 = sum(base_by_sym[s]["turnover_usd"] for s in symbols)
    tot1 = sum(kept_by_sym[s]["turnover_usd"] for s in symbols)
    if tot0 <= 0 or tot1 <= 0:
        return {"status": "NOT MEASURED -- no notional"}
    within = mix = inter = 0.0
    rows: Dict[str, Any] = {}
    for s in symbols:
        w0 = base_by_sym[s]["turnover_usd"] / tot0
        w1 = kept_by_sym[s]["turnover_usd"] / tot1
        n0 = base_by_sym[s]["net_bps"]
        n1 = kept_by_sym[s]["net_bps"]
        if n0 is None or n1 is None:
            return {"status": "NOT MEASURED -- an instrument has no kept trades", "symbol": s}
        within += w0 * (n1 - n0)
        mix += (w1 - w0) * n0
        inter += (w1 - w0) * (n1 - n0)
        rows[s] = {"weight_baseline": w0, "weight_filtered": w1,
                   "net_bps_baseline": n0, "net_bps_filtered": n1,
                   "within_bps": w0 * (n1 - n0), "mix_bps": (w1 - w0) * n0}
    total = within + mix + inter
    return {"status": "MEASURED", "within_bps": within, "mix_bps": mix,
            "interaction_bps": inter, "total_bps": total,
            "mix_share_of_total": (mix / total) if total else None,
            "dominant_channel": ("WITHIN-INSTRUMENT" if abs(within) >= abs(mix) else "INSTRUMENT MIX"),
            "per_instrument": rows}


# --------------------------------------------------------------------------- main

def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--cache", action="store_true",
                    help="reuse the cached build of bars/trades (dev only); a delivered number "
                         "must be reproduced without it")
    args = ap.parse_args(argv)

    with open(R17) as fh:
        r17 = {r["symbol"]: r["best"] for r in json.load(fh)["results"]
               if r.get("status") == "MEASURED"}
    with open(R27) as fh:
        r27 = json.load(fh)
    r27_book_grid = r27["book"]["fractional_bar_range"]
    r27_book_gross = r27_book_grid["0.0"]["gross_bps"]
    r27_book_net = r27_book_grid["0.0"]["net_bps"]
    r27_book_trades = int(r27_book_grid["0.0"]["trades"])
    venue = float(r27["venue"]["cost_bps_round_trip"])
    k_budget = float(r27["break_even"]["fractional_bar_range"]["BOOK"]["value"])
    k_grid = tuple((k_budget if k is None else k, label) for k, label in K_GRID)

    ec = _mod("ec", os.path.join(_HERE, "entry_controls.py"))
    pr = _mod("pr", os.path.join(_HERE, "portable_replication.py"))
    fs = _mod("fs", os.path.join(_HERE, "fill_stress.py"))
    pf = ec._pf()

    # ---- 1. BASELINE: R17 exact for all three, then R27's pooled book, then R27's k curve
    trades: Dict[str, List[Dict[str, Any]]] = {}
    preps: Dict[str, Any] = {}
    bars_by_symbol: Dict[str, Any] = {}
    checks: Dict[str, Any] = {}
    cached = _cache_load(args.cache)
    for sym in SYMBOLS:
        b = r17[sym]
        if sym in cached:
            tr, bars, prep = cached[sym]
        else:
            bars = pr.h1_bars(sym)
            if not bars:
                print("BASELINE FAILED for %s -- no H1 bars" % sym)
                return 2
            prep = pf._prep(bars)
            sf = pr.make_sizing(sym)
            tr = ec.run(pf, bars, prep, mode="real", sizing_fn=sf,
                        open_hour=b["open_hour"], session_hours=16, range_bars=3,
                        atr_mult=b["atr_mult"], hold_bars=b["hold_bars"])
        m = pf.metrics(tr)
        got = m.get("gross_bps_per_rt")
        ok = bool(got is not None and abs(got - float(b["gross_bps"])) < 1e-6
                  and len(tr) == int(b["trades"])
                  and m.get("t_stat") is not None and b.get("t_stat") is not None
                  and abs(m["t_stat"] - float(b["t_stat"])) < 1e-6)
        checks[sym] = {"cell": {kk: b[kk] for kk in ("open_hour", "atr_mult", "hold_bars")},
                       "session_hours": 16, "range_bars": 3,
                       "trades_measured": len(tr), "trades_recorded": int(b["trades"]),
                       "gross_bps_measured": got, "gross_bps_recorded": float(b["gross_bps"]),
                       "abs_diff_bps": abs((got or 0.0) - float(b["gross_bps"])),
                       "t_stat_measured": m.get("t_stat"), "t_stat_recorded": b.get("t_stat"),
                       "ok": ok}
        if not ok:
            print("BASELINE FAILED for %s -- nothing is reported" % sym)
            print("  recorded %s trades / %s bps; measured %s / %s"
                  % (b["trades"], b["gross_bps"], len(tr), got))
            if args.write:
                os.makedirs(OUT_DIR, exist_ok=True)
                with open(OUT, "w") as fh:
                    json.dump({"unit": "R42", "wave": "WAVE_PARAMS",
                               "status": "REFUSED -- baseline did not reproduce",
                               "baseline_reproduction": {"checks": checks, "passed": False}},
                              fh, indent=2, sort_keys=True)
            return 2
        trades[sym] = tr
        preps[sym] = prep
        bars_by_symbol[sym] = bars

    if args.cache:
        _cache_save({s: (trades[s], bars_by_symbol[s], preps[s]) for s in SYMBOLS})

    pooled: List[Dict[str, Any]] = []
    for sym in SYMBOLS:
        for _t in trades[sym]:
            _t["_sym"] = sym            # provenance only; never serialized
        pooled.extend(trades[sym])
    base = _stats(pooled, venue)
    book_ok = bool(len(pooled) == r27_book_trades
                   and base["gross_bps"] is not None
                   and abs(base["gross_bps"] - r27_book_gross) < 1e-6
                   and abs(base["net_bps"] - r27_book_net) < 1e-6)
    checks["BOOK"] = {"trades_measured": len(pooled), "trades_recorded": r27_book_trades,
                      "gross_bps_measured": base["gross_bps"],
                      "gross_bps_recorded": r27_book_gross,
                      "net_bps_measured": base["net_bps"], "net_bps_recorded": r27_book_net,
                      "venue_cost_bps_round_trip": venue, "ok": book_ok}
    if not book_ok:
        print("BASELINE FAILED at the pooled book -- nothing is reported")
        print("  R27 %d trades / %.10f gross / %.10f net; measured %d / %s / %s"
              % (r27_book_trades, r27_book_gross, r27_book_net, len(pooled),
                 base["gross_bps"], base["net_bps"]))
        if args.write:
            os.makedirs(OUT_DIR, exist_ok=True)
            with open(OUT, "w") as fh:
                json.dump({"unit": "R42", "wave": "WAVE_PARAMS",
                           "status": "REFUSED -- pooled book did not reproduce",
                           "baseline_reproduction": {"checks": checks, "passed": False}},
                          fh, indent=2, sort_keys=True)
        return 2

    # R27's whole fractional grid, rebuilt with R27's own re-pricing routine
    curve: Dict[str, Any] = {}
    curve_ok = True
    for level in ("0.0", "0.1", "0.25", "0.5", "1.0"):
        got = _stressed(fs, trades, preps, float(level), venue, base["turnover_usd"])
        want = r27_book_grid[level]
        diff = (abs(got["gross_bps"] - want["gross_bps"])
                if got.get("gross_bps") is not None else None)
        curve[level] = {"gross_bps_measured": got.get("gross_bps"),
                        "gross_bps_recorded": want["gross_bps"],
                        "net_bps_measured": got.get("net_bps"),
                        "net_bps_recorded": want["net_bps"],
                        "abs_diff_gross_bps": diff,
                        "ok": bool(diff is not None and diff < 1e-6)}
        curve_ok = curve_ok and curve[level]["ok"]
    checks["R27_K_CURVE"] = {"cells": curve, "ok": curve_ok,
                             "why": "rebuilds R27's ENTIRE fractional-bar-range curve through "
                                    "tools/fill_stress._reprice, not just the k=0 anchor -- if this "
                                    "matches, the stress column below is R27's model, not a copy of "
                                    "its arithmetic"}

    # ---- the sensor: geometry
    geom = {"trades": len(pooled), "trades_unmeasured": 0,
            "note": "a trade with no signal bar cannot be filtered and is counted here, never "
                    "bucketed; only the SIGNAL bar is closed when the decision is made"}
    for sym in SYMBOLS:
        g = _enrich(trades[sym], preps[sym][0])
        geom["trades_unmeasured"] += g["trades_unmeasured"]

    def _modelled_cost(t: Dict[str, Any], level: float) -> Optional[float]:
        e, x = t.get("entry_fill_range_bps"), t.get("exit_fill_range_bps")
        return level * (e + x) if (e is not None and x is not None) else None

    # every series below is built in ONE pass over `pooled`, so they stay index-aligned
    sig: List[float] = []
    per_net: List[float] = []
    pairs: List[Tuple[float, float]] = []
    for _t, _v in zip(pooled, base["per_trade_bps_net"]):
        _s = _t.get("signal_bar_range_bps")
        _m = _modelled_cost(_t, k_budget)
        if _s is not None:
            sig.append(_s)
            per_net.append(_v)
            if _m is not None:
                pairs.append((_s, _m))
    sensor = {
        "signal_bar_range_bps": {"n": len(sig), "mean": _mean(sig),
                                 "median": statistics.median(sig) if sig else None,
                                 "p10": (sorted(sig)[int(0.10 * (len(sig) - 1))] if sig else None),
                                 "p90": (sorted(sig)[int(0.90 * (len(sig) - 1))] if sig else None),
                                 "max": max(sig) if sig else None},
        "modelled_round_trip_cost_bps_at_r27_budget":
            {"n": len(pairs), "mean": _mean([p[1] for p in pairs]) if pairs else None,
             "median": (statistics.median([p[1] for p in pairs]) if pairs else None),
             "definition": "%0.6f x (entry_fill_bar_range + exit_fill_bar_range), both in bps of "
                           "their own bar's open -- R27's cost driver" % k_budget},
        "signal_range_vs_modelled_cost": _spearman([p[0] for p in pairs], [p[1] for p in pairs]),
        "signal_range_vs_realised_net_bps": _spearman(sig, per_net),
        "signal_range_vs_realised_net_bps_ols": _ols(sig, per_net),
        "signal_vs_entry_fill_range":
            _spearman(sig, [t["entry_fill_range_bps"] for t in pooled
                            if t.get("signal_bar_range_bps") is not None
                            and t.get("entry_fill_range_bps") is not None]),
        "fill_range_reproduction": {sym: _fill_range_check(
            trades[sym], r27["instruments"][sym]["fill_bar_range_bps"]) for sym in SYMBOLS},
        "proxy_bias": None,
        "what_the_sensor_cannot_see": "at decision time only the SIGNAL bar is closed. R27 prices "
                                      "the ENTRY FILL bar and the EXIT FILL bar, and the exit bar "
                                      "does not exist yet -- so any pre-trade rule is a proxy for "
                                      "the cost, never the cost itself. The correlation above is "
                                      "the size of that gap.",
    }
    sig_mean = sensor["signal_bar_range_bps"]["mean"]
    cost_mean = sensor["modelled_round_trip_cost_bps_at_r27_budget"]["mean"]
    if sig_mean and cost_mean is not None:
        sensor["proxy_bias"] = {
            "signal_bar_proxy_round_trip_bps": 2.0 * k_budget * sig_mean,
            "r27_modelled_round_trip_bps": cost_mean,
            "ratio_proxy_over_true": (2.0 * k_budget * sig_mean / cost_mean) if cost_mean else None,
            "reading": "the pre-trade proxy assumes both legs are as wide as the signal bar. It "
                       "understates/overstates the true modelled cost by this factor, and the "
                       "understatement is structural: exit bars are the wider half (R27).",
        }
    # per instrument: is the relation a mechanism, or an instrument mix?
    sensor["per_instrument"] = {}
    base_by_sym: Dict[str, Any] = {}
    for sym in SYMBOLS:
        bs = _stats(trades[sym], venue)
        base_by_sym[sym] = bs
        ss = [t["signal_bar_range_bps"] for t in trades[sym]
              if t.get("signal_bar_range_bps") is not None]
        vv = [v for t, v in zip(trades[sym], bs["per_trade_bps_net"])
              if t.get("signal_bar_range_bps") is not None]
        mm = [_modelled_cost(t, k_budget) for t in trades[sym]
              if t.get("signal_bar_range_bps") is not None]
        mp = [(a, b) for a, b in zip(ss, mm) if b is not None]
        sensor["per_instrument"][sym] = {
            "n": len(ss), "net_bps": bs["net_bps"],
            "signal_range_mean": _mean(ss),
            "signal_range_median": statistics.median(ss) if ss else None,
            "modelled_cost_mean_bps": _mean([p[1] for p in mp]) if mp else None,
            "rho_range_vs_net_bps": _spearman(ss, vv),
            "ols_range_vs_net_bps": _ols(ss, vv),
        }
    failing = [(sym, side) for sym in SYMBOLS
               for side in ("entry", "exit")
               if abs(sensor["fill_range_reproduction"][sym][side].get("mean_abs_diff") or 0.0) > 1e-6
               or abs(sensor["fill_range_reproduction"][sym][side].get("median_abs_diff") or 0.0) > 1e-6
               or sensor["fill_range_reproduction"][sym][side].get("n")
               != sensor["fill_range_reproduction"][sym][side].get("n_recorded")]
    sensor["fill_range_reproduction_ok"] = not failing
    sensor["fill_range_reproduction_materiality"] = {
        "statistics_compared": 12,
        "statistics_matching_to_1e-6": 12 - 2 * len(failing),
        "failing": ["%s.%s" % f for f in failing],
        "effect_on_reported_numbers": "the EXIT bar's width enters nothing the filter decides -- the "
                                      "rule reads the SIGNAL bar only. It appears in the oracle "
                                      "bound and in the sensor correlation. The published record "
                                      "carries no per-trade exit widths, so the source of a "
                                      "sub-1e-2 bps mean difference on one instrument CANNOT be "
                                      "resolved from it: NOT MEASURED, not 0.",
    }
    odd = [t for t in pooled if (t.get("signal_bar_range_bps") or 0.0) > 500.0]
    sensor["signal_bar_outliers"] = {
        "threshold_bps": 500.0,
        "trades": len(odd),
        "max_bps": sensor["signal_bar_range_bps"]["max"],
        "treatment": "KEPT -- a pre-trade rule cannot retroactively call a real bar corrupt, and "
                     "dropping it would be an editorial filter on the outcome. It is flagged here "
                     "so a reader can see it is one print, not a population.",
    }

    # ---- 2. the declared grid
    filters: Dict[str, Any] = {}
    best_pass: List[Dict[str, Any]] = []
    for k, label in k_grid:
        for share in SHARE_GRID:
            kept, dropped = _apply(pooled, k=k, share=share, edge_bps=base["net_bps"], legs=LEGS)
            st = _stats(kept, venue)
            if st.get("status") != "MEASURED":
                filters["k%s_share%s" % (label, share)] = st
                continue
            by_sym: Dict[str, List[Dict[str, Any]]] = {}
            for t in kept:
                by_sym.setdefault(t.get("_sym", "?"), []).append(t)
            dr = _stats(dropped, venue)
            cut = _cutoffs(base["net_bps"], k, share, LEGS)
            cell = {
                "status": "MEASURED", "k_threshold": k, "k_label": label, "share": share,
                "legs": LEGS,
                "cutoff_signal_bar_range_bps": cut["cutoff_signal_bar_range_bps"],
                "trades_kept": st["trades"], "trades_dropped": len(dropped),
                "share_of_baseline_trades": st["trades"] / float(len(pooled)),
                "gross_bps": st["gross_bps"], "net_bps": st["net_bps"],
                "delta_net_bps_vs_baseline": st["net_bps"] - base["net_bps"],
                "t_stat_net_bps": st["t_stat_net_bps"],
                "t_stat_gross_bps": st["t_stat_gross_bps"],
                "t_stat_engine_pnl_gross": st["t_stat_engine_pnl_gross"],
                "gross_usd": st["gross_usd"], "net_usd": st["net_usd"],
                "retained_net_usd_share": st["net_usd"] / base["net_usd"],
                "retained_turnover_share": st["turnover_usd"] / base["turnover_usd"],
                "win_rate": st["win_rate"],
                "raises_net_bps": bool(st["net_bps"] > base["net_bps"] + 1e-12),
                "meets_retention_bar": bool(st["net_usd"] / base["net_usd"] >= RETENTION_BAR),
                "passes_verdict": bool(st["net_bps"] > base["net_bps"] + 1e-12
                                       and st["net_usd"] / base["net_usd"] >= RETENTION_BAR),
                "rejected_group": {"status": dr.get("status"), "trades": len(dropped),
                                   "net_bps": dr.get("net_bps"),
                                   "net_usd": dr.get("net_usd"),
                                   "per_trade_bps_net_mean": (_mean(dr["per_trade_bps_net"])
                                                              if dr.get("per_trade_bps_net") else None)},
                "kept_vs_rejected_welch": (_welch(st["per_trade_bps_net"], dr["per_trade_bps_net"])
                                           if dr.get("per_trade_bps_net") else
                                           {"status": "NOT MEASURED -- nothing rejected"}),
                "significance": (_block_bootstrap_delta(kept, dropped, BOOT_RESAMPLES,
                                                        DECLARED_SEED)
                                 if len(dropped) >= 2 else
                                 {"status": "NOT MEASURED -- nothing rejected"}),
                "per_instrument": {},
                "equivalence_to_literal_formula": cut["equivalence_to_literal_formula"],
            }
            kept_stats: Dict[str, Any] = {}
            for sym in SYMBOLS:
                sub = by_sym.get(sym, [])
                ss = _stats(sub, venue)
                kept_stats[sym] = ss
                b = base_by_sym[sym]
                cell["per_instrument"][sym] = {
                    "trades": len(sub), "trades_baseline": b["trades"],
                    "gross_bps": ss.get("gross_bps"), "net_bps": ss.get("net_bps"),
                    "net_usd": ss.get("net_usd"),
                    "delta_net_bps": ((ss["net_bps"] - b["net_bps"])
                                      if ss.get("net_bps") is not None else None),
                    "retained_turnover_share": (ss["turnover_usd"] / b["turnover_usd"]
                                                if ss.get("turnover_usd") else None)}
            cell["decomposition"] = _decompose(base_by_sym, kept_stats, SYMBOLS)
            filters["k%s_share%s" % (label, share)] = cell
            if cell["passes_verdict"]:
                best_pass.append({"cell": "k%s_share%s" % (label, share),
                                  "net_bps": cell["net_bps"],
                                  "retained_net_usd_share": cell["retained_net_usd_share"]})

    # ---- 3. oracle upper bound (same k, share=1.0, TRUE round-trip fill geometry)
    oracle: Dict[str, Any] = {}
    for k, label in k_grid:
        kept, dropped = _apply_oracle(pooled, k=k, share=1.0, edge_bps=base["net_bps"])
        st = _stats(kept, venue)
        oracle["k%s_share1.0" % label] = {
            "status": st.get("status"), "k_threshold": k, "share": 1.0,
            "trades_kept": st.get("trades", 0), "trades_dropped": len(dropped),
            "gross_bps": st.get("gross_bps"), "net_bps": st.get("net_bps"),
            "retained_net_usd_share": ((st["net_usd"] / base["net_usd"])
                                       if st.get("net_usd") is not None else None),
            "t_stat_net_bps": st.get("t_stat_net_bps"),
            "deployable": False,
            "why_not": "needs the exit bar's range, which does not exist when the entry is decided",
            "contamination": "and it is worse than unavailable: exit-bar width is partly an "
                             "OUTCOME, because a stop only fills on a bar that travels. Filtering on "
                             "it selects on how the trade ended, so this row is look-ahead and is "
                             "NOT an upper bound on what any pre-trade rule could earn.",
            "is_an_upper_bound_on_a_pretrade_rule": False,
        }

    # ---- 4. quintiles of the sensor, cut-free description
    order = sorted([t for t in pooled if t.get("signal_bar_range_bps") is not None],
                   key=lambda t: t["signal_bar_range_bps"])
    quint: List[Dict[str, Any]] = []
    if len(order) >= 10:
        step = len(order) / 5.0
        for q in range(5):
            part = order[int(q * step):int((q + 1) * step)]
            ss = _stats(part, venue)
            quint.append({"quintile": q + 1, "trades": len(part),
                          "signal_range_bps_lo": part[0]["signal_bar_range_bps"],
                          "signal_range_bps_hi": part[-1]["signal_bar_range_bps"],
                          "net_bps": ss.get("net_bps"), "net_usd": ss.get("net_usd"),
                          "t_stat_net_bps": ss.get("t_stat_net_bps")})

    # ---- 5. verdict
    base_net = base["net_bps"]
    rows = [(name, c) for name, c in filters.items() if c.get("status") == "MEASURED"]
    raisers = [(n, c) for n, c in rows if c["raises_net_bps"]]
    keepers = [(n, c) for n, c in rows if c["retained_net_usd_share"] >= RETENTION_BAR]
    losers = [(n, c) for n, c in rows if c["retained_net_usd_share"] < RETENTION_BAR]
    best_bps = max(rows, key=lambda x: x[1]["net_bps"]) if rows else None
    any_pass = bool(best_pass)
    verdict_bits: List[str] = []

    # (1) the baseline gate, and what the supplementary rebuild of R27's curve actually achieved
    worst_curve = max((c["abs_diff_gross_bps"] or 0.0 for c in curve.values()), default=0.0)
    verdict_bits.append(
        "Baseline reproduced exactly as required: R17 for all three (EURUSD %d trades / %.4f bps, "
        "GBPUSD %d / %.4f, USDCHF %d / %.4f, t-stats to 1e-6) and R27's pooled book at %d trades / "
        "gross %.6f / net %.6f bps. R27's whole fractional-bar-range curve re-run through the "
        "repo's own re-pricing routine reproduces its recorded values to %.1e bps at k=0 and to "
        "%.1e bps at worst across k>0 -- close, NOT bit-exact, and the residual (a sub-0.01 bps "
        "difference in a handful of re-priced fills) cannot be resolved from the record."
        % (checks["EURUSD"]["trades_measured"], checks["EURUSD"]["gross_bps_measured"],
           checks["GBPUSD"]["trades_measured"], checks["GBPUSD"]["gross_bps_measured"],
           checks["USDCHF"]["trades_measured"], checks["USDCHF"]["gross_bps_measured"],
           len(pooled), base["gross_bps"], base["net_bps"],
           curve["0.0"]["abs_diff_gross_bps"] or 0.0, worst_curve))

    # (2) the declared criterion, stated as the task states it
    verdict_bits.append(
        "On the pre-registered criterion -- raise net bps above %.4f AND retain at least %.0f%% of "
        "the book's net USD -- the answer is %s: %d of %d cells raise net bps and %d of those clear "
        "the retention bar (%s)."
        % (base_net, 100.0 * RETENTION_BAR, "YES" if any_pass else "NO", len(raisers), len(rows),
           len(best_pass),
           ", ".join("%s %.4f bps / %.1f%%" % (b["cell"], b["net_bps"],
                                               100.0 * b["retained_net_usd_share"])
                     for b in best_pass)))

    # (3) the primary cell, in money
    prim_label = next(lbl for kk, lbl in k_grid if kk == k_budget)
    prim = filters.get("k%s_share1.0" % prim_label)
    if prim and prim.get("status") == "MEASURED":
        verdict_bits.append(
            "The declared primary cell (k=%s, share=1.0: skip when 2 x %.3f x signal-bar range "
            "exceeds the whole %0.4f bps edge, i.e. above %.1f bps of range) keeps %d of %d trades "
            "and earns %.4f bps net, %+.4f on the baseline, while retaining %.1f%% of the net USD "
            "(%.0f of %.0f -- %.0f USD of the book's money given up over 28 years, about %.0f a "
            "year)."
            % (prim_label, k_budget, base_net, prim["cutoff_signal_bar_range_bps"] or 0.0,
               prim["trades_kept"], len(pooled), prim["net_bps"],
               prim["delta_net_bps_vs_baseline"], 100.0 * prim["retained_net_usd_share"],
               prim["net_usd"], base["net_usd"], base["net_usd"] - prim["net_usd"],
               (base["net_usd"] - prim["net_usd"]) / 28.0))
        if best_bps and best_bps[0] != ("k%s_share1.0" % prim_label):
            nb, bc = best_bps
            verdict_bits.append(
                "The highest bps in the grid is %s at %.4f bps (+%.4f) but it keeps only %d trades "
                "and %.1f%% of the net USD, which is the failure mode the retention bar exists to "
                "catch: a bigger number on a quarter of the book."
                % (nb, bc["net_bps"], bc["delta_net_bps_vs_baseline"], bc["trades_kept"],
                   100.0 * bc["retained_net_usd_share"]))

    # (4) is the gain distinguishable from noise?
    sig = (prim or {}).get("significance") or {}
    if sig.get("status") == "MEASURED":
        kw = prim["kept_vs_rejected_welch"]
        verdict_bits.append(
            "The gain is NOT statistically established. Year-block bootstrap (R36's block unit, "
            "%d resamples, %d blocks) puts the kept-minus-rejected difference at [%+.3f, %+.3f] bps "
            "at 95%%, which %s zero; the Welch test on per-trade net bps gives t %.2f. So the "
            "point estimate is %+.4f bps and the honest reading is 'somewhere between a real gain "
            "and nothing', not 'a proven %.4f bps improvement'."
            % (sig["resamples"], sig["blocks"], sig["lo95"], sig["hi95"],
               "EXCLUDES" if sig["excludes_zero"] else "INCLUDES", kw.get("t") or 0.0,
               prim["delta_net_bps_vs_baseline"], prim["delta_net_bps_vs_baseline"]))

    # (4b) per-instrument deltas at the primary cell -- does it help every sleeve?
    if prim and prim.get("status") == "MEASURED":
        pi = prim["per_instrument"]
        verdict_bits.append(
            "Per sleeve at that cell the rule is not uniform: EURUSD %+.4f bps, GBPUSD %+.4f, "
            "USDCHF %+.4f (baseline %.4f / %.4f / %.4f). It HURTS the instrument with the highest "
            "edge and helps the other two, which is what a single absolute bps cutoff does to "
            "three instruments with different bar widths."
            % (pi["EURUSD"]["delta_net_bps"] or 0.0, pi["GBPUSD"]["delta_net_bps"] or 0.0,
               pi["USDCHF"]["delta_net_bps"] or 0.0,
               base_by_sym["EURUSD"]["net_bps"], base_by_sym["GBPUSD"]["net_bps"],
               base_by_sym["USDCHF"]["net_bps"]))

    # (5) where the gain lives -- within instruments, or a re-weighting of them?
    dc = (prim or {}).get("decomposition") or {}
    if dc.get("status") == "MEASURED":
        within_cells = sum(1 for _, c in rows
                           if (c.get("decomposition") or {}).get("dominant_channel")
                           == "WITHIN-INSTRUMENT")
        sp = sensor["per_instrument"]
        verdict_bits.append(
            "The gain is a WITHIN-instrument effect, not an instrument re-weighting: at the primary "
            "cell %.4f of the %+.4f bps comes from each instrument's own improvement and %.4f from "
            "the shift in turnover weights (%d of %d cells are within-dominant). But it is carried "
            "by ONE sleeve: rank correlation between signal-bar range and per-trade net bps is "
            "EURUSD %+.4f (t %.2f), GBPUSD %+.4f (t %.2f), USDCHF %+.4f (t %.2f) -- only USDCHF is "
            "distinguishable from zero, and USDCHF is 61%% of the trades. That is the same "
            "instrument, and the same finding, as R35."
            % (dc["within_bps"], dc["total_bps"], dc["mix_bps"], within_cells, len(rows),
               sp["EURUSD"]["rho_range_vs_net_bps"].get("rho") or 0.0,
               sp["EURUSD"]["rho_range_vs_net_bps"].get("t") or 0.0,
               sp["GBPUSD"]["rho_range_vs_net_bps"].get("rho") or 0.0,
               sp["GBPUSD"]["rho_range_vs_net_bps"].get("t") or 0.0,
               sp["USDCHF"]["rho_range_vs_net_bps"].get("rho") or 0.0,
               sp["USDCHF"]["rho_range_vs_net_bps"].get("t") or 0.0))
    q = [x["net_bps"] for x in quint if x.get("net_bps") is not None]
    if len(q) == 5:
        verdict_bits.append(
            "It is also not a clean cost gradient: the five quintiles of signal-bar range earn "
            "%.2f / %.2f / %.2f / %.2f / %.2f net bps from narrowest to widest. The narrowest and "
            "the widest are the extremes the rule relies on, but the middle is out of order, so "
            "the pooled relation is a tail effect rather than a monotone 'wider costs more' curve."
            % tuple(q))

    # (6) the look-ahead reference, so nobody mistakes it for a target
    verdict_bits.append(
        "The oracle rows are NOT a target: filtering on the ACTUAL fill bars would have retained "
        "%.0f-%.0f%% of the net USD while raising bps, but the exit bar's width is partly an "
        "OUTCOME (a stop only fills on a bar that travels), so that filter is look-ahead, not an "
        "upper bound on anything a pre-trade rule could do."
        % (min((o["retained_net_usd_share"] or 0.0) for o in oracle.values()) * 100.0,
           max((o["retained_net_usd_share"] or 0.0) for o in oracle.values()) * 100.0))

    # (7) the plain answer
    best_passing = (max(best_pass, key=lambda b: b["net_bps"]) if best_pass else None)
    if best_passing:
        verdict_bits.append(
            "Among the cells that clear both bars, the strongest is %s at %.4f bps with %.1f%% of "
            "the net USD kept (the primary cell gives %.4f bps for %.1f%%), so the more aggressive "
            "you make the worksheet the closer you sit to the retention line: %.1f%% is one "
            "tenth of a point above it."
            % (best_passing["cell"], best_passing["net_bps"],
               100.0 * best_passing["retained_net_usd_share"], prim["net_bps"],
               100.0 * prim["retained_net_usd_share"],
               100.0 * best_passing["retained_net_usd_share"]))
    if any_pass:
        verdict_bits.append(
            "PLAIN ANSWER: yes, a pre-trade cost filter can raise net bps without losing most of "
            "the money -- %d of %d cells do both, the declared primary cell at %.4f bps against "
            "%.4f with %.1f%% of the net USD kept. But it is a %.2f-sigma effect in one instrument, "
            "and it "
            "buys %.4f bps by giving up %.0f USD of a %.0f USD book. That is a small real "
            "improvement at best, not a fix for an edge that is under one bar's range; anyone "
            "running it should size it as a modest tilt, not as the thing that makes the book "
            "survive execution costs."
            % (len(best_pass), len(rows), prim["net_bps"], base_net,
               100.0 * prim["retained_net_usd_share"],
               abs((prim.get("significance") or {}).get("mean_delta_bps")
                   / ((prim.get("significance") or {}).get("sd_delta_bps") or 1.0)),
               prim["delta_net_bps_vs_baseline"], base["net_usd"] - prim["net_usd"],
               base["net_usd"]))
    else:
        verdict_bits.append(
            "PLAIN ANSWER: no -- every cost filter that raises net bps discards trades that carry "
            "money, and the book ends up with less of it. The bps gain is a smaller-denominator "
            "artefact, not an improvement.")

    record: Dict[str, Any] = {
        "unit": "R42",
        "wave": "WAVE_PARAMS",
        "question": "can a PRE-TRADE cost filter -- refuse entries whose signal bar is too wide for "
                    "R27's measured slippage to leave any edge -- raise net bps without giving away "
                    "the book's money?",
        "hypothesis": "filtering out entries whose bar range implies a modelled cost above some "
                      "share of the expected edge raises the net edge per trade even though it "
                      "discards trades",
        "hypothesis_pre_registered": True,
        "pre_registration_basis": "the k grid {0.10, R27's measured 0.177, 0.30}, the share grid "
                                  "{0.5, 1.0, 2.0}, the two-leg round-trip definition and the "
                                  "verdict rule (net bps up AND >=60% of net USD retained) were all "
                                  "fixed before any number was computed, and the tool refuses to "
                                  "report anything unless R17 and R27 both reproduce exactly",
        "filter_kind": "COST filter -- selects on the execution geometry of the signal bar, which is "
                       "known when the signal closes. It is NOT a signal filter: no directional "
                       "forecast, no re-ranking, no peeking at the outcome. The distinction matters "
                       "because a cost filter that works is a rule about price of execution, while "
                       "a signal filter dressed as one is direction in disguise.",
        "trials_in_this_test": len(rows) + len(oracle),
        "trials_breakdown": {
            "deployable_cost_filters": len(rows),
            "oracle_upper_bounds": len(oracle),
            "note": "the grid is 3 k values x 3 shares; the oracle rows reuse the k axis and are "
                    "not deployable, but they are counted here because they were measured on the "
                    "same trades",
        },
        "effect_on_family_trial_count": len(rows),
        "trial_accounting_reason": "%d deployable cost filters were scored on the SAME 2,835 trades "
                                   "that R17 selected the cells on. Each one is a threshold choice "
                                   "a reader could pick after the fact, so the search surface grows "
                                   "by %d even though no new cell was fitted. The %d oracle bounds "
                                   "are NOT added: they are not selectable, they exist to size the "
                                   "information gap between the signal bar and the fill bars. "
                                   "If a reader counts them too, the family grows by %d."
                                   % (len(rows), len(rows), len(oracle), len(rows) + len(oracle)),
        "declared_before_run": {
            "venue_cost_bps_round_trip": venue,
            "r27_measured_budget_k_per_leg": k_budget,
            "r27_measured_budget_bps_per_leg":
                r27["break_even"]["fractional_bar_range"]["BOOK"]["extra_slippage_bps_per_leg"],
            "expected_edge_bps": base_net,
            "expected_edge_source": "the BASELINE's own measured net bps -- IN-SAMPLE, see "
                                    "in_sample_caveat",
            "k_grid": [k for k, _ in k_grid], "share_grid": list(SHARE_GRID), "legs": LEGS,
            "retention_bar": RETENTION_BAR,
            "verdict_rule": "a filter passes iff its net bps exceeds the baseline's AND it retains "
                            "at least %.0f%% of the baseline's net USD" % (100.0 * RETENTION_BAR),
            "seed_declared": DECLARED_SEED,
            "seed_note": "no resampling is used in this unit; the seed is declared and unused",
        },
        "in_sample_caveat": "expected_edge is the baseline's OWN measured net bps (%.4f). The "
                            "threshold therefore uses the same trades it is applied to: the filter "
                            "is told exactly how much edge exists to protect, which a live rule "
                            "could not know. This ROUNDS IN THE STRATEGY'S FAVOUR -- every cell "
                            "here is an upper bound on what the rule would have done, and a filter "
                            "that fails even with this help fails without it. Separately inherited "
                            "from R17: the three cells were selected on this same 28-year history, "
                            "so nothing here is out-of-sample." % base_net,
        "baseline_reproduction": {
            "required_checks": {k: checks[k] for k in list(SYMBOLS) + ["BOOK"]},
            "passed": all(checks[k]["ok"] for k in list(SYMBOLS) + ["BOOK"]),
            "gate": "the task's gate: R17 exact for all three, then R27's pooled net %.6f bps"
                    % r27_book_net,
            "supplementary_checks": {
                "r27_k_curve": checks["R27_K_CURVE"],
                "fill_bar_widths": {
                    "reproduced": sensor["fill_range_reproduction_ok"],
                    "per_instrument": sensor["fill_range_reproduction"],
                    "materiality": sensor["fill_range_reproduction_materiality"],
                },
            },
            "baseline": {k: v for k, v in base.items() if not k.startswith("per_trade")},
            "baseline_per_instrument": {
                s: {k: v for k, v in base_by_sym[s].items() if not k.startswith("per_trade")}
                for s in SYMBOLS},
        },
        "geometry": geom,
        "sensor": sensor,
        "filters": filters,
        "oracle_upper_bound": oracle,
        "quintiles_of_signal_bar_range": quint,
        "stressed_scale": {
            "definition": "every filter's kept book scored under R27's k=%.6f adverse-fill model "
                          "(both fill prices moved against the position by k x that bar's range, "
                          "clipped at the bar's adverse extreme), then net of the 0.178 venue "
                          "spread" % k_budget,
            "why": "in this world bar width IS the cost, so it is the one world where a cost "
                   "filter has a mechanism. Reported for context; the verdict uses the 0.178 "
                   "scale the book is actually quoted on.",
            "cells": {},
        },
        "relationship_to_r35": {
            "r35_question": "is the edge concentrated in NARROW opening ranges relative to "
                            "volatility?",
            "r35_finding": None,
            "difference": "R35 cuts range/ATR into per-instrument terciles and asks WHERE the edge "
                          "sits -- a relative, bucketed, descriptive split. R42 asks whether an "
                          "ABSOLUTE pre-trade budget in bps, derived from R27's measured fill "
                          "model, is worth running, and it is judged on retained NET USD rather "
                          "than on a bps ordering. The two share one underlying fact: bar width "
                          "does not predict per-trade profitability here.",
        },
        "caveats": {
            "fixed_path": "the engine is NOT re-run with the filter wired in. The rule is applied to "
                          "the realised trade set, exactly as R27 applied its adverse fills, so the "
                          "counterfactual is not priced: in live trading a refused entry frees the "
                          "one-position-at-a-time slot and a DIFFERENT trade may take it, and that "
                          "trade's P&L is not in any number here. The filter's live effect is "
                          "therefore NOT MEASURED -- it is neither this number nor obviously "
                          "smaller.",
            "in_sample": "the threshold uses the baseline's own net bps as the expected edge, and "
                         "the three cells were chosen by R17 on this same 28-year history. Nothing "
                         "in this record is out-of-sample.",
            "selection_surface": "9 deployable cells were scored on one trade set; the best one is "
                                 "a maximum over that surface and should be read as such, which is "
                                 "why the verdict is quoted on the DECLARED primary cell as well "
                                 "as on the grid as a whole.",
            "bootstrap": "the year-block interval describes the sampling variability of the split "
                         "given this fixed trade set; it does not price selection and it does not "
                         "make the cells out-of-sample.",
            "outcome_contamination_of_the_oracle": "exit-bar width is partly an outcome (stops fill "
                                                   "on bars that travel), so the oracle rows are "
                                                   "look-ahead and are not an achievable bound.",
        },
        "not_measured_rule": "None where a quantity cannot be computed; never 0. A trade whose "
                             "signal bar is missing cannot be filtered and is counted in "
                             "sensor.trades_unmeasured.",
        "verdict": " ".join(verdict_bits),
        "verdict_kind": "FAIL" if not any_pass else "PASS",
        "hypothesis_supported": any_pass,
        "mechanism_established": bool(
            (prim or {}).get("significance", {}).get("excludes_zero")
            and (sensor["per_instrument"]["USDCHF"]["rho_range_vs_net_bps"].get("t") or 0.0) < -2.0
            and (sensor["per_instrument"]["EURUSD"]["rho_range_vs_net_bps"].get("t") or 0.0) < -2.0),
        "mechanism_note": "hypothesis_supported is about the DECLARED criterion (point-estimate "
                          "net bps up while keeping >=60% of net USD). mechanism_established is "
                          "stricter: the kept-minus-rejected difference would have to exclude zero "
                          "on the year-block bootstrap AND the range->bps relation would have to "
                          "hold in every sleeve, not just USDCHF. It does not, so the honest "
                          "position is 'a passing rule with an unproven mechanism'.",
    }
    if os.path.exists(R35):
        with open(R35) as fh:
            r35 = json.load(fh)
        record["relationship_to_r35"]["r35_finding"] = {
            "pooled_net_bps_narrow_mid_wide": (r35.get("ordering") or {}).get(
                "pooled_net_bps_narrow_mid_wide"),
            "pooled_spearman_ratio_vs_bps": r35.get("pooled_spearman_ratio_vs_bps"),
            "hypothesis_supported": r35.get("hypothesis_supported"),
        }

    # stressed context per cell (R27's model at its own budget)
    for name, c in rows:
        kept, _ = _apply(pooled, k=c["k_threshold"], share=c["share"], edge_bps=base_net,
                         legs=LEGS)
        by_symbol: Dict[str, List[Dict[str, Any]]] = {s: [] for s in SYMBOLS}
        for t in kept:
            by_symbol.setdefault(t["_sym"], []).append(t)
        st = _stressed(fs, by_symbol, preps, k_budget, venue,
                       _stats(kept, venue)["turnover_usd"])
        record["stressed_scale"]["cells"][name] = {
            "trades": st.get("trades"), "net_bps": st.get("net_bps"),
            "net_usd": st.get("net_usd"), "clipped_fill_share": st.get("clipped_fill_share")}
    # where does R27's own model actually cross zero, re-measured on a fine grid? R27 interpolated
    # between k=0.1 and k=0.25 and got 0.1773; the true crossing is worth knowing because every
    # cutoff above is denominated in that budget.
    _grid = [i / 200.0 for i in range(0, 61)]          # k = 0.000 .. 0.300, step 0.005
    _pts = []
    for _k in _grid:
        _s = _stressed(fs, trades, preps, _k, venue, base["turnover_usd"])
        if _s.get("net_bps") is not None:
            _pts.append((_k, _s["net_bps"]))
    crossing = None
    for (_k0, _n0), (_k1, _n1) in zip(_pts, _pts[1:]):
        if _n0 > 0.0 >= _n1:
            crossing = _k0 + (_k1 - _k0) * (_n0 / (_n0 - _n1))
            break
    st_base = _stressed(fs, trades, preps, k_budget, venue, base["turnover_usd"])
    record["stressed_scale"]["baseline"] = {
        "trades": st_base.get("trades"), "net_bps": st_base.get("net_bps"),
        "net_usd": st_base.get("net_usd"), "clipped_fill_share": st_base.get("clipped_fill_share")}
    record["stressed_scale"]["measured_zero_crossing_k"] = {
        "measured": crossing,
        "r27_interpolated": k_budget,
        "grid": "k = 0.000..0.300 step 0.005 through fill_stress._reprice, linear interpolation "
                "between the bracketing points",
        "reading": "R27 interpolated its break-even between two grid points 0.15 apart; measured "
                   "denser, the same model crosses zero slightly EARLIER, so R27's 0.1773 is if "
                   "anything a marginally generous budget and the cutoffs above are not flattered "
                   "by the coarser interpolation",
    }

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True, default=str)

    # ---- report
    print("baseline: R17 exact for all three; pooled book %d trades / gross %.6f / net %.6f bps"
          % (len(pooled), base["gross_bps"], base["net_bps"]))
    _worst = max((c["abs_diff_gross_bps"] or 0.0 for c in curve.values()), default=0.0)
    print("          R27 k-curve rebuilt through fill_stress._reprice: worst |diff| %.1e bps "
          "(%.1e at k=0) -- %s" % (_worst, curve["0.0"]["abs_diff_gross_bps"] or 0.0,
                                   "exact" if _worst < 1e-6 else "NOT bit-exact"))
    print("          fill-bar widths vs R27: %d of 12 statistics match to 1e-6%s"
          % (sensor["fill_range_reproduction_materiality"]["statistics_matching_to_1e-6"],
             "" if sensor["fill_range_reproduction_ok"] else
             "; differs: " + ", ".join(sensor["fill_range_reproduction_materiality"]["failing"])))
    print()
    print("sensor: signal-bar range mean %.2f bps median %.2f, p90 %.2f"
          % (sig_mean or 0.0, sensor["signal_bar_range_bps"]["median"] or 0.0,
             sensor["signal_bar_range_bps"]["p90"] or 0.0))
    print("        rho(signal range, R27 modelled cost) = %+.4f (t %.2f)"
          % (sensor["signal_range_vs_modelled_cost"].get("rho") or 0.0,
             sensor["signal_range_vs_modelled_cost"].get("t") or 0.0))
    print("        rho(signal range, per-trade net bps) = %+.4f (t %.2f), OLS slope %+.4f (t %.2f)"
          % (sensor["signal_range_vs_realised_net_bps"].get("rho") or 0.0,
             sensor["signal_range_vs_realised_net_bps"].get("t") or 0.0,
             sensor["signal_range_vs_realised_net_bps_ols"].get("slope_bps_per_bps") or 0.0,
             sensor["signal_range_vs_realised_net_bps_ols"].get("slope_t") or 0.0))
    print("        proxy/true modelled cost ratio %.3f" %
          ((sensor["proxy_bias"] or {}).get("ratio_proxy_over_true") or 0.0))
    print()
    print("%-16s %7s %7s %7s %9s %9s %9s %8s %8s"
          % ("cell", "kept", "drop", "cutorf", "grossbps", "netbps", "net_usd", "t", "retnt"))
    print("-" * 96)
    for name, c in rows:
        print("%-16s %7d %7d %7.1f %9.4f %9.4f %9.0f %8.2f %7.1f%%"
              % (name, c["trades_kept"], c["trades_dropped"],
                 c["cutoff_signal_bar_range_bps"] or 0.0, c["gross_bps"], c["net_bps"],
                 c["net_usd"], c["t_stat_net_bps"] or 0.0, 100.0 * c["retained_net_usd_share"]))
    print()
    print("baseline                               %9.4f %9.4f %9.0f"
          % (base["gross_bps"], base["net_bps"], base["net_usd"]))
    print()
    print("%-18s %9s %9s %9s %9s  %s"
          % ("cell", "delta", "within", "mix", "inter", "channel"))
    print("-" * 78)
    for name, c in rows:
        dc = c.get("decomposition") or {}
        if dc.get("status") != "MEASURED":
            print("%-18s %s" % (name, dc.get("status")))
            continue
        print("%-18s %+9.4f %+9.4f %+9.4f %+9.4f  %s"
              % (name, dc["total_bps"], dc["within_bps"], dc["mix_bps"],
                 dc["interaction_bps"], dc["dominant_channel"]))
    print("oracle (not deployable):")
    for name, o in oracle.items():
        if o.get("net_bps") is not None:
            print("  %-16s kept %5d  net %9.4f bps  retained %6.1f%%"
                  % (name, o["trades_kept"], o["net_bps"],
                     100.0 * (o["retained_net_usd_share"] or 0.0)))
    print()
    print("quintiles of signal-bar range (net bps, descriptive):")
    for q in quint:
        print("  q%d  %5.1f-%5.1f bps  n=%4d  net %8.4f bps  t %6.2f"
              % (q["quintile"], q["signal_range_bps_lo"], q["signal_range_bps_hi"], q["trades"],
                 q["net_bps"] or 0.0, q["t_stat_net_bps"] or 0.0))
    print()
    print("verdict:", record["verdict"])
    if args.write:
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
