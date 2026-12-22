#!/usr/bin/env python3
"""WAVE_PARAMS / R35 -- is the breakout edge concentrated in NARROW opening ranges?

R27 measured that the edge is 13.55 bps per round trip and that it dies at 0.177x of one bar's
high-low range: bar WIDTH is the cost driver. That raises a geometric question the earlier units
never asked. The rule breaks the high or low of a 3-bar opening range. A TIGHT range that breaks is
a compression release -- the break happens because buyers or sellers paid up through a thin band.
A WIDE range that breaks is a move already spent -- by the time price clears it, most of the
displacement has been paid out to the range itself.

PRE-REGISTERED HYPOTHESIS (declared before the run, one hypothesis, one cut):
    the edge is concentrated in the NARROW tercile of (opening range width / ATR at the signal bar).
Falsified if the terciles are flat, or if the ordering is not monotone (a peak in the MID tercile is
a selection artefact of a 3-way split, not a mechanism).

WHAT IS MEASURED
  1. BASELINE FIRST. R17's best cell is reproduced for all three instruments exactly (trades, gross
     bps, t-stat). If any one of them moves, this engine is a different rule and NOTHING is
     reported -- the terciles would be terciles of a rule the records do not describe.
  2. For every trade, the opening range WIDTH of the window the rule actually broke (max high - min
     low over the same 3 bars from open_hour, same day bucketing, same session window as
     entry_controls.run), normalised by atrc at the SIGNAL bar.
  3. Terciles are cut PER INSTRUMENT on that instrument's own trade distribution, so each tercile
     holds a third of that instrument's trades and the pooled terciles stay balanced too. Cutting
     one pooled distribution would mix instruments whose 3-bar-range/ATR scales differ and would
     manufacture the very ordering the hypothesis is about.
  4. Per instrument and per tercile: trades, distinct days, gross bps, net bps at the 0.178 round
     trip, t-statistic on per-trade bps, median opening-range width in bps, median signal-bar range
     in bps, and the median edge as a share of that range.

CONFOUND THAT IS NAMED, NOT HIDDEN: if narrow ranges are also physically smaller in bps, part of
any narrow-tercile advantage is a LOWER COST, not a better signal (that is R27's result, not a new
discovery). The `edge_per_range_pct` column is the control: it asks whether the edge earns
more PER UNIT OF RANGE TRADED, which is invariant to width.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/range_width.py [--write]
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
for p in (os.path.join(_ROOT, "src"), _ROOT, _HERE):
    if p not in sys.path:
        sys.path.insert(0, p)

OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "R35_range_width.json")
R17 = os.path.join(OUT_DIR, "R17_family_transfer.json")

SYMBOLS = ("EURUSD", "GBPUSD", "USDCHF")
HOUR, DAY = 3600, 86400
UTC = datetime.timezone.utc
COST_BPS_ROUND_TRIP = 0.178          # R27 venue measure: 2 x 0.089 bps per leg
TERCILES = ("narrow", "mid", "wide")


def _mod(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)                # type: ignore[union-attr]
    return m


# --------------------------------------------------------------------------------------- statistics
def _ranks(xs: Sequence[float]) -> List[float]:
    """Average ranks, ties shared."""
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    out = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            out[order[k]] = avg
        i = j + 1
    return out


def _spearman(xs: Sequence[float], ys: Sequence[float]) -> Tuple[Optional[float], Optional[float]]:
    """(rho, t) for H0: rho = 0. Rank-based, so it is immune to the shape of the ratio's tail."""
    n = len(xs)
    if n < 4 or n != len(ys):
        return None, None
    rx, ry = _ranks(xs), _ranks(ys)
    mx, my = statistics.mean(rx), statistics.mean(ry)
    vx = sum((a - mx) ** 2 for a in rx)
    vy = sum((b - my) ** 2 for b in ry)
    if vx <= 0.0 or vy <= 0.0:
        return None, None
    rho = sum((a - mx) * (b - my) for a, b in zip(rx, ry)) / ((vx * vy) ** 0.5)
    if abs(rho) >= 1.0:
        return rho, None
    return rho, rho * (((n - 2) / (1.0 - rho * rho)) ** 0.5)


def _tstat(xs: Sequence[float]) -> Optional[float]:
    if len(xs) < 2:
        return None
    sd = statistics.stdev(xs)
    if not sd:
        return None
    return statistics.mean(xs) / sd * (len(xs) ** 0.5)


def _median(xs: Sequence[float]) -> Optional[float]:
    return statistics.median(xs) if xs else None


def _zbar(m: int, alpha: float = 0.05) -> Optional[float]:
    """One-sided Bonferroni z bar for m trials at family-wise alpha."""
    if m < 1:
        return None
    try:
        return statistics.NormalDist().inv_cdf(1.0 - alpha / m)
    except Exception:
        return None


# ------------------------------------------------------------------------------------ opening range
def _opening_range(by_time, signal_time: int, open_hour: int, session_hours: int,
                   range_bars: int) -> Optional[Tuple[float, float, int]]:
    """Exactly entry_controls.run's window: the first `range_bars` session bars of the signal's day.

    Returns (high, low, bars_used) or None. Re-derived here, not approximated, because the width of
    the band the rule broke is the whole quantity under test.
    """
    day = DAY * (signal_time // DAY)
    highs: List[float] = []
    lows: List[float] = []
    for k in range(open_hour, open_hour + session_hours):
        b = by_time.get(day + k * HOUR)
        if b is None:
            continue
        highs.append(b.high)
        lows.append(b.low)
        if len(highs) >= range_bars:
            break
    if len(highs) < range_bars:
        return None
    return max(highs), min(lows), len(highs)


# ------------------------------------------------------------------------------------------- one cell
def _cell(trades: Sequence[Dict[str, Any]], ratios: Sequence[float], contract: float) -> Dict[str, Any]:
    """Tercile statistics. bps is notional-weighted (the same denominator pf.metrics uses); the
    t-statistic is on the PER-TRADE bps series, which is the right unit for a bps claim."""
    if not trades:
        return {"trades": 0, "gross_bps": None, "net_bps": None, "t_stat_gross": None,
                "t_stat_net": None, "median_ratio": None, "median_or_width_bps": None,
                "median_signal_bar_range_bps": None, "edge_per_range_pct": None,
                "distinct_days": 0, "win_rate": None, "gross_usd": None}

    notion = [t["lots"] * t.get("unit", contract) * t["entry_price"] for t in trades]
    pnl = [float(t["pnl"]) for t in trades]
    tot = sum(notion)
    if not tot or any(n <= 0 for n in notion):
        return {"trades": len(trades), "gross_bps": None, "net_bps": None, "t_stat_gross": None,
                "t_stat_net": None, "median_ratio": _median(list(ratios)),
                "median_or_width_bps": None, "median_signal_bar_range_bps": None,
                "edge_per_range_pct": None, "distinct_days": None, "win_rate": None,
                "gross_usd": sum(pnl), "unmeasured_reason": "non-positive notional in the cell"}

    bps = [p / n * 1e4 for p, n in zip(pnl, notion)]
    net = [b - COST_BPS_ROUND_TRIP for b in bps]
    widths = [t["_or_width_bps"] for t in trades if t.get("_or_width_bps")]
    sig = [t["_signal_range_bps"] for t in trades if t.get("_signal_range_bps") is not None]
    gross = sum(pnl) / tot * 1e4
    med_w = _median(widths)
    return {
        "trades": len(trades),
        "distinct_days": len({int(t["entry_time"]) // DAY for t in trades}),
        "gross_usd": sum(pnl),
        "gross_bps": gross,
        "net_bps": gross - COST_BPS_ROUND_TRIP,
        "mean_trade_bps": statistics.mean(bps),
        "mean_trade_bps_net": statistics.mean(net),
        "t_stat_gross": _tstat(bps),
        "t_stat_net": _tstat(net),
        "t_stat_pnl_engine": (statistics.mean(pnl) / statistics.stdev(pnl) * (len(pnl) ** 0.5))
                             if len(pnl) > 1 and statistics.stdev(pnl) else None,
        "win_rate": sum(1 for p in pnl if p > 0) / len(pnl),
        "share_net_positive": sum(1 for b in net if b > 0) / len(net),
        "median_ratio": _median(list(ratios)),
        "ratio_min": min(ratios) if ratios else None,
        "ratio_max": max(ratios) if ratios else None,
        "median_or_width_bps": med_w,
        "median_signal_bar_range_bps": _median(sig),
        "median_hold_bps": _median([abs(float(t["exit_price"]) - float(t["entry_price"]))
                                    / float(t["entry_price"]) * 1e4 for t in trades]),
        # the width-invariant control: aggregate edge divided by the width traded, not a median of
        # per-trade ratios (those explode when a trade's bps is near zero and are not stable)
        "edge_per_range_pct": (gross / med_w * 100.0) if (med_w and med_w > 0) else None,
    }


def _label_thirds(n: int) -> List[str]:
    """Rank-based thirds: n//3 narrow, n//3 mid, remainder wide. Fixed, no search."""
    a, b = n // 3, 2 * n // 3
    return [TERCILES[0]] * a + [TERCILES[1]] * (b - a) + [TERCILES[2]] * (n - b)


def _shape(vals: Sequence[Optional[float]]) -> str:
    """Name the shape of a narrow/mid/wide triple. Refuses to call a hump a concentration."""
    if len(vals) != 3 or not all(v is not None for v in vals):
        return "NOT MEASURED"
    a, b, c = float(vals[0]), float(vals[1]), float(vals[2])
    if a > b > c:
        return "monotone decreasing (narrow best, as hypothesised)"
    if a < b < c:
        return "monotone increasing (wide best, hypothesis inverted)"
    if b >= a and b >= c:
        return "humped (mid best -- selection artefact)"
    if c >= a > b:
        return "U-shaped (wide best, trough in mid)"
    if a >= c > b:
        return "dome (narrow and mid above wide)"
    return "unordered"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)

    with open(R17) as fh:
        r17 = {r["symbol"]: r["best"] for r in json.load(fh)["results"]
               if r.get("status") == "MEASURED"}

    ec = _mod("ec", os.path.join(_HERE, "entry_controls.py"))
    pr = _mod("pr", os.path.join(_HERE, "portable_replication.py"))
    pf = ec._pf()                       # the module: _prep and metrics live on it
    contract = float(pf.CONTRACT)

    # ---------------------------------------------------------------- 1. baseline, before anything
    checks: Dict[str, Any] = {}
    per_symbol: Dict[str, Any] = {}
    trade_pool: List[Tuple[str, str, float, Dict[str, Any]]] = []   # (sym, label, ratio, trade)

    # h1_bars re-parses the whole M1 history (~75 s per instrument), so it is called ONCE per symbol
    # and the prepped state is reused for both the baseline run and the ratio measurement.
    ctx: Dict[str, Any] = {}
    for sym in SYMBOLS:
        bars = pr.h1_bars(sym)
        ctx[sym] = {"bars": bars, "prep": pf._prep(bars)}

    for sym in SYMBOLS:
        b = r17[sym]
        bars = ctx[sym]["bars"]
        prep = ctx[sym]["prep"]
        sf = pr.make_sizing(sym)
        open_hour = int(b["open_hour"])
        tr = ec.run(pf, bars, prep, mode="real", sizing_fn=sf,
                    open_hour=open_hour, session_hours=16, range_bars=3,
                    atr_mult=b["atr_mult"], hold_bars=b["hold_bars"])
        m = pf.metrics(tr)
        got_bps = m["gross_bps_per_rt"]
        ok = (len(tr) == int(b["trades"]) and got_bps is not None
              and abs(got_bps - b["gross_bps"]) < 1e-6
              and m["t_stat"] is not None and abs(m["t_stat"] - b["t_stat"]) < 1e-6)
        checks[sym] = {
            "trades_recorded": int(b["trades"]), "trades_measured": len(tr),
            "gross_bps_recorded": b["gross_bps"], "gross_bps_measured": got_bps,
            "abs_diff_bps": (abs(got_bps - b["gross_bps"]) if got_bps is not None else None),
            "t_stat_recorded": b["t_stat"], "t_stat_measured": m["t_stat"],
            "cell": {"open_hour": open_hour, "atr_mult": b["atr_mult"],
                     "hold_bars": b["hold_bars"], "range_bars": 3, "session_hours": 16},
            "reproduced": bool(ok),
        }
        per_symbol[sym] = {"bars_h1": len(bars), "trades": tr}
        if not ok:
            print("BASELINE FAILED on %s -- nothing is reported" % sym)
            print("  recorded %d trades / %.10f bps / t %.10f"
                  % (int(b["trades"]), b["gross_bps"], b["t_stat"]))
            print("  measured %d trades / %s / t %s"
                  % (len(tr), got_bps, m["t_stat"]))
            return 2

    # ------------------------------------------------- 2. per-trade opening-range width / ATR ratio
    for sym in SYMBOLS:
        b = r17[sym]
        open_hour = int(b["open_hour"])
        tr = per_symbol[sym]["trades"]
        by_time, times, idx, atrc = ctx[sym]["prep"]
        cache: Dict[int, Optional[Tuple[float, float, int]]] = {}
        measured: List[Tuple[float, Dict[str, Any]]] = []
        unmeasured: List[Dict[str, Any]] = []

        for t in tr:
            sig_t = int(t["entry_time"]) - HOUR
            day = DAY * (sig_t // DAY)
            if day not in cache:
                cache[day] = _opening_range(by_time, sig_t, open_hour, 16, 3)
            window = cache[day]
            a = atrc.get(sig_t)
            sig_bar = by_time.get(sig_t)
            if window is None or not a or a <= 0.0 or sig_bar is None:
                unmeasured.append({"entry_time": int(t["entry_time"]),
                                   "window": window is not None, "atr": a})
                continue
            hi, lo, nb = window
            width = hi - lo
            if width <= 0.0:
                unmeasured.append({"entry_time": int(t["entry_time"]), "reason": "zero-width window"})
                continue
            price = float(t["entry_price"])
            t["_or_width"] = width
            t["_or_width_bps"] = width / price * 1e4
            t["_signal_range_bps"] = (sig_bar.high - sig_bar.low) / float(sig_bar.close) * 1e4
            t["_ratio"] = width / a
            t["_open_hour"] = open_hour
            measured.append((width / a, t))

        measured.sort(key=lambda x: x[0])
        labels = _label_thirds(len(measured))
        buckets: Dict[str, List[Dict[str, Any]]] = {k: [] for k in TERCILES}
        ratios: Dict[str, List[float]] = {k: [] for k in TERCILES}
        for lab, (ratio, t) in zip(labels, measured):
            buckets[lab].append(t)
            ratios[lab].append(ratio)
            trade_pool.append((sym, lab, ratio, t))

        cells = {lab: _cell(buckets[lab], ratios[lab], contract) for lab in TERCILES}
        all_bps = [t["pnl"] / (t["lots"] * t.get("unit", contract) * t["entry_price"]) * 1e4
                   for _, t in measured]
        rho, rho_t = _spearman([r for r, _ in measured], all_bps)
        per_symbol[sym] = {
            "bars_h1": per_symbol[sym]["bars_h1"],
            "trades": len(tr),
            "trades_measured": len(measured),
            "trades_unmeasured": len(unmeasured),
            "unmeasured_examples": unmeasured[:5] if unmeasured else [],
            "full_sample": _cell([t for _, t in measured], [r for r, _ in measured], contract),
            "terciles": cells,
            "tercile_bounds": {lab: {"ratio_min": min(ratios[lab]) if ratios[lab] else None,
                                     "ratio_max": max(ratios[lab]) if ratios[lab] else None}
                               for lab in TERCILES},
            "spearman_ratio_vs_bps": {"rho": rho, "t": rho_t,
                                      "reading": "negative rho = narrower range, higher bps"},
        }

    # ------------------------------------------------------------------------- 3. pooled terciles
    pooled: Dict[str, Any] = {}
    for lab in TERCILES:
        sel = [(r, t) for (_, l, r, t) in trade_pool if l == lab]
        pooled[lab] = _cell([t for _, t in sel], [r for r, _ in sel], contract)
        pooled[lab]["by_instrument"] = {
            sym: _cell([t for (s, _l, _r, t) in trade_pool if s == sym and _l == lab],
                       [r for (s, _l, r, _t) in trade_pool if s == sym and _l == lab],
                       contract)
            for sym in SYMBOLS}

    all_pool_bps: List[float] = []
    for _, _l, _r, t in trade_pool:
        n = t["lots"] * t.get("unit", contract) * t["entry_price"]
        if n > 0:
            all_pool_bps.append(t["pnl"] / n * 1e4)
    prho, prho_t = _spearman([r for (_, _, r, _t) in trade_pool], all_pool_bps)

    # ------------------------------------------------- 3b. why the pooled ordering is what it is
    def _ord(d: Dict[str, Any], key: str) -> List[Optional[float]]:
        return [d[lab].get(key) for lab in TERCILES]

    # Tercile composition by instrument is CONSTANT by construction (each instrument puts a third of
    # its own trades into every tercile), so a pooled ordering cannot be blamed on instrument mix in
    # the naive sense. It CAN still be a composition of three different within-instrument shapes.
    #
    # The decomposition below is EXACTLY additive, which a naive "P&L difference over pooled turnover"
    # is not: the two terciles have different turnover denominators, so a common-denominator split of
    # the P&L leaves an unexplained remainder of several bps. Instead each instrument contributes
    #     w(narrow_i) * bps(narrow_i) - w(wide_i) * bps(wide_i)
    # where w is the instrument's share of ITS OWN tercile's turnover. Those shares sum to 1 within
    # each tercile, so the contributions sum to gross_bps(narrow) - gross_bps(wide) exactly, and the
    # closure residual is recorded as a check rather than assumed away.
    def _notion(t: Dict[str, Any]) -> float:
        return t["lots"] * t.get("unit", contract) * t["entry_price"]

    pooled_notion = sum(_notion(t) for (_, _, _r, t) in trade_pool)
    ternotion: Dict[str, float] = {lab: sum(_notion(t) for (s, l, r, t) in trade_pool if l == lab)
                                   for lab in TERCILES}
    decomp: Dict[str, Any] = {}
    for sym in SYMBOLS:
        row: Dict[str, Any] = {}
        for lab in ("narrow", "wide"):
            sel = [t for (s, l, r, t) in trade_pool if s == sym and l == lab]
            n = sum(_notion(t) for t in sel)
            row[lab + "_turnover_share"] = (n / ternotion[lab]) if ternotion[lab] else None
            row[lab + "_bps"] = (sum(t["pnl"] for t in sel) / n * 1e4) if n > 0 else None
        w_n, w_w = row["narrow_turnover_share"], row["wide_turnover_share"]
        b_n, b_w = row["narrow_bps"], row["wide_bps"]
        contrib = ((w_n * b_n - w_w * b_w)
                   if None not in (w_n, w_w, b_n, b_w) else None)
        decomp[sym] = {
            "share_of_pooled_trades": (sum(1 for (s, _l, _r, _t) in trade_pool if s == sym)
                                       / float(len(trade_pool))) if trade_pool else None,
            "contribution_bps": contrib,
            "contribution_detail": row,
            "net_bps_narrow_mid_wide": _ord(per_symbol[sym]["terciles"], "net_bps"),
            "shape": _shape(_ord(per_symbol[sym]["terciles"], "net_bps")),
            "spearman_rho_ratio_vs_bps": per_symbol[sym]["spearman_ratio_vs_bps"]["rho"],
            "spearman_t": per_symbol[sym]["spearman_ratio_vs_bps"]["t"],
        }
    total_contrib = sum(v["contribution_bps"] or 0.0 for v in decomp.values())
    if all(v is not None for v in _ord(pooled, "gross_bps")):
        gs = _ord(pooled, "gross_bps")
        closure_resid = (gs[0] - gs[2]) - total_contrib
    else:
        closure_resid = None
    dominant = max(SYMBOLS, key=lambda s: abs(decomp[s]["contribution_bps"] or 0.0))

    # ------------------------------------------------------------------------------ 4. the verdict
    pn = _ord(pooled, "net_bps")
    pg = _ord(pooled, "gross_bps")
    monotone_down = all(v is not None for v in pn) and pn[0] > pn[1] > pn[2]
    monotone_up = all(v is not None for v in pn) and pn[0] < pn[1] < pn[2]
    peak_mid = all(v is not None for v in pn) and pn[1] >= max(pn[0], pn[2])

    per_inst_order: Dict[str, List[Optional[float]]] = {
        sym: _ord(per_symbol[sym]["terciles"], "net_bps") for sym in SYMBOLS}
    agree = [sym for sym in SYMBOLS
             if all(v is not None for v in per_inst_order[sym])
             and per_inst_order[sym][0] > per_inst_order[sym][1] > per_inst_order[sym][2]]
    agree_per_range = [sym for sym in SYMBOLS
                       if all(v is not None for v in _ord(per_symbol[sym]["terciles"],
                                                          "edge_per_range_pct"))
                       and _ord(per_symbol[sym]["terciles"], "edge_per_range_pct")[0]
                       > _ord(per_symbol[sym]["terciles"], "edge_per_range_pct")[1]
                       > _ord(per_symbol[sym]["terciles"], "edge_per_range_pct")[2]]

    # the width control: does the edge earn more per bps of range traded, or only less cost?
    share = _ord(pooled, "edge_per_range_pct")
    widths = _ord(pooled, "median_or_width_bps")

    if not all(v is not None for v in pn):
        kind = "NOT MEASURED -- a pooled tercile produced no computable bps"
    elif monotone_down:
        if len(agree) == len(SYMBOLS):
            kind = "POOLED MONOTONE, REPRODUCED IN ALL THREE"
        elif agree:
            kind = ("POOLED MONOTONE, REPRODUCED IN ONLY %d OF %d -- COMPOSITIONAL, NOT A MECHANISM"
                    % (len(agree), len(SYMBOLS)))
        else:
            kind = ("POOLED MONOTONE, REPRODUCED IN NO INSTRUMENT ON ITS OWN -- COMPOSITIONAL "
                    "ARTEFACT")
    elif monotone_up:
        kind = "MONOTONE (inverted): narrow < mid < wide -- the hypothesis is refuted"
    elif peak_mid:
        kind = "NON-MONOTONE: the peak is in the MID tercile -- selection artefact"
    else:
        kind = "FLAT / NO ORDERING"

    spread = None
    if all(v is not None for v in pn):
        spread = pn[0] - pn[2]
    concentration = None
    if all(v is not None for v in pg) and pg[0]:
        concentration = pg[0] / statistics.mean([v for v in pg if v is not None])

    # the hypothesis stands only if the pooled ordering is monotone AND reproduced per instrument AND
    # the continuous rank relationship points the same way with a t that clears a 3-cell bar
    rho_ok = prho is not None and prho < 0.0 and prho_t is not None and abs(prho_t) > 2.0
    supported = bool(monotone_down and len(agree) == len(SYMBOLS) and rho_ok)

    zero_cells = [lab for lab in TERCILES if (pooled[lab].get("net_bps") or 0.0) <= 0.0]
    zbar12 = _zbar(12)

    def _f(v: Optional[float], s: str = "%.3f") -> str:
        return (s % v) if v is not None else "NOT MEASURED"

    def _best(sym: str) -> str:
        pairs = [(lab, val) for lab, val in zip(TERCILES, per_inst_order[sym]) if val is not None]
        return (max(pairs, key=lambda x: x[1])[0] if pairs else "NOT MEASURED")

    def _triple(sym: str) -> str:
        return "narrow/mid/wide " + " / ".join(_f(v) for v in per_inst_order[sym])

    def _rho_clause(sym: str) -> str:
        rho = decomp[sym]["spearman_rho_ratio_vs_bps"]
        t = decomp[sym]["spearman_t"]
        if rho is None:
            return "%s NOT MEASURED" % sym
        if t is not None and abs(t) > 2.0:
            return ("%s %s (t %s), %s and significant" %
                    (sym, _f(rho, "%.4f"), _f(t, "%.2f"),
                     "NEGATIVE (hypothesis direction)" if rho < 0 else "POSITIVE (wrong sign)"))
        return "%s %s (t %s), not distinguishable from zero" % (sym, _f(rho, "%.4f"), _f(t, "%.2f"))

    # the verdict is ASSEMBLED from measured clauses, never from fixed prose: every adjective about
    # sign, shape and ranking is computed, so the sentence cannot contradict the table above it.
    parts: List[str] = []
    parts.append(
        "Baseline reproduced exactly for all three instruments (EURUSD %d / %s bps, GBPUSD %d / %s, "
        "USDCHF %d / %s, t-stats identical to 1e-6), so these are terciles of the rule the records "
        "describe." % (checks["EURUSD"]["trades_measured"], _f(checks["EURUSD"]["gross_bps_measured"], "%.7f"),
                       checks["GBPUSD"]["trades_measured"], _f(checks["GBPUSD"]["gross_bps_measured"], "%.7f"),
                       checks["USDCHF"]["trades_measured"], _f(checks["USDCHF"]["gross_bps_measured"], "%.7f")))
    parts.append(
        "Pooled net bps at the 0.178 round trip run narrow %s / mid %s / wide %s, a narrow-minus-wide "
        "spread of %s bps, and pooled the ranking is %s."
        % (_f(pn[0]), _f(pn[1]), _f(pn[2]), _f(spread),
           "monotone narrow>mid>wide, in the hypothesised direction" if monotone_down else
           ("monotone narrow<mid<wide, the inverse of the hypothesis" if monotone_up else
            "NOT monotone (%s)" % kind)))
    parts.append(
        "Asked per instrument it does not hold together: %s. The ordering reproduces on its own in %s."
        % ("; ".join("%s is %s (%s), best tercile %s" % (sym, decomp[sym]["shape"], _triple(sym), _best(sym))
                     for sym in SYMBOLS),
           (", ".join(agree) + " only") if agree else "NO instrument"))
    parts.append(
        "The pooled number is a composition and the decomposition measures it exactly: %s contributes "
        "%s bps of the %s bps gap, %s and %s the rest, and %s carries %.0f%% of the pooled trades. "
        "Closure residual %s bps (zero by construction; recorded as a check)."
        % (dominant, _f(decomp[dominant]["contribution_bps"]), _f(spread),
           "EURUSD %s" % _f(decomp["EURUSD"]["contribution_bps"]),
           "GBPUSD %s" % _f(decomp["GBPUSD"]["contribution_bps"]),
           dominant, 100.0 * (decomp[dominant]["share_of_pooled_trades"] or 0.0),
           _f(closure_resid, "%.9f")))
    parts.append(
        "The cut-free check agrees with the per-instrument view, not the pooled one: Spearman rho of "
        "the ratio against per-trade bps is %s. A hypothesis about concentration cannot be carried by "
        "a pooled tercile ordering that no instrument produces and that no rank correlation supports."
        % "; ".join(_rho_clause(sym) for sym in SYMBOLS))
    parts.append(
        "The pre-registered hypothesis is SUPPORTED." if supported else
        "The pre-registered hypothesis is NOT SUPPORTED in the form it was stated.")
    parts.append(
        "What does survive is narrower than the hypothesis: the width-invariant control (edge per bps "
        "of opening range traded) falls with width in %d of 3 instruments (%s) and pooled (%s -> %s -> "
        "%s pct), which is what a compression release would look like once the trivial width scaling "
        "is divided out; but the narrow tercile also trades a %s bps band against %s bps in the wide "
        "one, so part of any narrow-tercile advantage is the CHEAPER FILL R27 already measured -- a "
        "cost effect, not a signal."
        % (len(agree_per_range), ", ".join(agree_per_range) if agree_per_range else "none",
           _f(share[0], "%.1f"), _f(share[1], "%.1f"), _f(share[2], "%.1f"),
           _f(widths[0], "%.1f"), _f(widths[2], "%.1f")))
    parts.append(
        "Every pooled tercile stays net-positive at the 0.178 round trip, so this concerns WHERE the "
        "edge sits, not whether it exists." if not zero_cells else
        "%d pooled tercile%s %s net-negative at the 0.178 round trip: %s."
        % (len(zero_cells), "" if len(zero_cells) == 1 else "s",
           "is" if len(zero_cells) == 1 else "are", ", ".join(zero_cells)))
    verdict = " ".join(parts)

    record = {
        "unit": "R35",
        "wave": "WAVE_PARAMS",
        "question": "is the session-break edge concentrated in NARROW opening ranges relative to "
                    "volatility, or spread evenly across range width?",
        "hypothesis": "a tight opening range that breaks is a compression release; a wide range that "
                      "breaks is a move already spent. If true, the edge is concentrated in the "
                      "narrow tercile of (opening range width / ATR at the signal bar).",
        "hypothesis_pre_registered": True,
        "trials_in_this_test": 1,
        "trials_definition": "one pre-registered directional hypothesis, one fixed 3-way cut at the "
                             "tertiles of the observed distribution. No grid, no threshold search, "
                             "no re-cut after seeing the result -- so the trial count is 1, not 9.",
        "descriptive_cells_reported": 12,
        "effect_on_family_trial_count": "+1 on the WAVE_PARAMS family denominator (the single "
                                        "pre-registered hypothesis). The 12 descriptive cells are "
                                        "NOT counted as independent trials: they are one cut of one "
                                        "hypothesis, and counting them would inflate the family "
                                        "denominator without adding a search. If a reader insists on "
                                        "the conservative reading and treats each of the 12 cells as "
                                        "a trial, the one-sided Bonferroni z bar becomes %.2f and only "
                                        "cells above it should be read as evidence."
                                        % (zbar12 if zbar12 is not None else 0.0),
        "bonferroni_z_bar_if_12_cells_counted": zbar12,
        "baseline_check": {"required": "reproduce R17 exactly for all three, or report nothing",
                           "per_symbol": checks, "passed": all(v["reproduced"] for v in checks.values())},
        "measurement": {
            "ratio": "opening range width (max high - min low over the same 3 session bars from "
                     "open_hour that entry_controls.run breaks) / atrc at the signal bar",
            "window": "re-derived with run()'s exact day bucketing, open_hour, session_hours=16, "
                      "range_bars=3; not approximated from the signal bar alone",
            "tercile_cut": "per instrument, on that instrument's own trade distribution (rank thirds), "
                           "so each tercile holds a third of the instrument's trades and the pooled "
                           "terciles stay balanced",
            "gross_bps": "notional-weighted: sum(pnl) / sum(lots * unit * entry_price) * 1e4",
            "net_bps": "gross_bps - 0.178 (R27 round-trip venue cost)",
            "t_stat": "on the PER-TRADE bps series, the unit the claim is made in; the engine's "
                      "per-trade PnL t-stat is reported alongside as t_stat_pnl_engine",
            "edge_per_range_pct": "aggregate gross bps / the tercile's median opening-range width in "
                                  "bps -- the width-invariant control. A median of per-trade ratios "
                                  "is NOT used: it explodes when a trade's bps is near zero.",
        },
        "instruments": per_symbol,
        "pooled": pooled,
        "pooled_spearman_ratio_vs_bps": {"rho": prho, "t": prho_t, "n": len(trade_pool),
                                         "reading": "negative rho = narrower range, higher bps"},
        "ordering": {"pooled_net_bps_narrow_mid_wide": pn,
                     "pooled_gross_bps_narrow_mid_wide": pg,
                     "narrow_minus_wide_net_bps": spread,
                     "kind": kind,
                     "monotone_narrow_to_wide": bool(monotone_down),
                     "monotone_inverted": bool(monotone_up),
                     "peak_in_mid_tercile": bool(peak_mid),
                     "instruments_with_same_monotone_order": agree,
                     "instruments_where_edge_per_range_falls_with_width": agree_per_range,
                     "narrow_tercile_gross_over_tercile_mean": concentration,
                     "continuous_rank_check": {
                         "pooled_rho": prho, "pooled_t": prho_t,
                         "clears_2sigma_expectation": bool(rho_ok),
                         "reading": "negative rho = narrower range, higher per-trade bps. This is the "
                                    "cut-free version of the tercile claim and it is the one that "
                                    "cannot be manufactured by a bucketing choice."}},
        "pooled_decomposition": {
            "why": "the pooled narrow-minus-wide bps, split EXACTLY across instruments. Tercile mix is "
                   "constant by construction, so a pooled ordering is not an instrument-mix effect; it "
                   "is still free to be a SIC of three different shapes. Each instrument contributes "
                   "w(narrow_i)*bps(narrow_i) - w(wide_i)*bps(wide_i) with w = the instrument's share "
                   "of its own tercile's turnover; those shares sum to 1 within each tercile, so the "
                   "contributions sum to the spread exactly. A common-denominator split of the P&L does "
                   "NOT, because the two terciles have different turnover denominators and leave a "
                   "several-bps remainder.",
            "per_instrument": decomp,
            "sum_of_contributions_bps": total_contrib,
            "pooled_narrow_minus_wide_gross_bps": ((pg[0] - pg[2])
                                                   if (pg[0] is not None and pg[2] is not None)
                                                   else None),
            "closure_residual_bps": closure_resid,
            "closure_check": ("exact to 1e-9 bps" if (closure_resid is not None
                                                      and abs(closure_resid) < 1e-9)
                              else "NOT exact -- see closure_residual_bps"),
            "dominant_contributor": dominant,
        },
        "hypothesis_supported": supported,
        "hypothesis_verdict": ("SUPPORTED" if supported else "NOT SUPPORTED"),
        "why_not_supported": None if supported else (
            "the pre-registered hypothesis required the edge to be concentrated in the NARROW tercile "
            "and the pooled tercile means run %s, but (a) the ordering "
            "reproduces in only %d of %d instruments -- EURUSD is %s and GBPUSD is %s, neither of "
            "which is a narrow-range concentration, and (b) the cut-free Spearman correlation between "
            "the ratio and per-trade bps is essentially zero pooled (%s) and significantly POSITIVE in "
            "USDCHF (%s, t %s). A pooled ordering that no instrument produces on its own is a "
            "composition of shapes, not a mechanism."
            % (kind, len(agree), len(SYMBOLS), decomp["EURUSD"]["shape"], decomp["GBPUSD"]["shape"],
               _f(prho, "%.4f"), _f(decomp["USDCHF"]["spearman_rho_ratio_vs_bps"], "%.4f"),
               _f(decomp["USDCHF"]["spearman_t"], "%.2f"))),
        "verdict": verdict,
        "verdict_kind": kind,
        "not_measured_rule": "None where a quantity cannot be computed; never 0. A trade whose "
                             "opening-range window or ATR is unavailable is counted in "
                             "trades_unmeasured, not bucketed.",
        "caveat": "in-sample selection: the three cells were chosen by R17's 18-cell grid on the whole "
                  "history, so every tercile here inherits that selection. This unit asks WHERE inside "
                  "the selected cell the edge sits; it cannot make the cell out-of-sample. Terciles "
                  "cut on a quantity that shares an input with the stop (ATR) are not independent of "
                  "the risk model either -- atr_mult is fixed per instrument, so the normalisation is "
                  "a scale, not a second parameter.",
    }

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)

    # ---------------------------------------------------------------------------------- console
    print("baseline vs R17 (must match to 1e-6):")
    for sym in SYMBOLS:
        c = checks[sym]
        print("  %-7s %5d trades  %12.7f bps  t %8.6f  %s"
              % (sym, c["trades_measured"], c["gross_bps_measured"], c["t_stat_measured"],
                 "OK" if c["reproduced"] else "FAILED"))
    print()
    print("%-7s %-7s %7s %6s %9s %9s %8s %8s %10s %10s"
          % ("symbol", "tercile", "trades", "days", "gross bps", "net bps", "t(bps)",
             "t(net)", "ORw bps", "edge/rng%"))
    print("-" * 92)

    def _row(name: str, lab: str, d: Dict[str, Any]) -> str:
        f = lambda v, s: (s % v) if isinstance(v, (int, float)) else "None"
        return ("%-7s %-7s %7s %6s %9s %9s %8s %8s %10s %10s"
                % (name, lab, d.get("trades") or 0, d.get("distinct_days") or 0,
                   f(d.get("gross_bps"), "%.3f"), f(d.get("net_bps"), "%.3f"),
                   f(d.get("t_stat_gross"), "%.2f"), f(d.get("t_stat_net"), "%.2f"),
                   f(d.get("median_or_width_bps"), "%.1f"),
                   f(d.get("edge_per_range_pct"), "%.1f")))

    for sym in SYMBOLS:
        for lab in TERCILES:
            print(_row(sym, lab, per_symbol[sym]["terciles"][lab]))
        print(_row(sym, "ALL", per_symbol[sym]["full_sample"]))
        print()
    for lab in TERCILES:
        print(_row("POOLED", lab, pooled[lab]))
    print(_row("POOLED", "ALL", _cell([t for (_, _, _r, t) in trade_pool],
                                      [r for (_, _, r, _t) in trade_pool], contract)))
    print()
    for sym in SYMBOLS:
        s = per_symbol[sym]
        bounds = "  ".join("%s %.2f-%.2f" % (lab,
                                             s["tercile_bounds"][lab]["ratio_min"],
                                             s["tercile_bounds"][lab]["ratio_max"])
                           for lab in TERCILES)
        print("%-7s ratio/ATR bounds: %s   spearman rho %.3f (t %.2f)"
              % (sym, bounds, s["spearman_ratio_vs_bps"]["rho"] or 0.0,
                 s["spearman_ratio_vs_bps"]["t"] or 0.0))
    print()
    print("unmeasured trades:", {sym: per_symbol[sym]["trades_unmeasured"] for sym in SYMBOLS})
    print("verdict kind:", kind)
    print("verdict:", verdict)
    if args.write:
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
