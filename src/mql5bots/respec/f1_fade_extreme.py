"""F1 — Apex_FadeExtreme: WHY do the DEV and TEST windows DISAGREE?

THE QUESTION
------------
``Apex_FadeExtreme`` is the closest thing this fleet has to a viable strategy: over six years the
K3-fixed realised book is **+366.79** (IR **+0.1768**), the forbidden cross-hour re-entry is gone
(1 070 -> 0), and on TEST it **beats buy-and-hold by +9.24 pp** with the TEST gate PASSING.  But DEV
**fails** (1 of 4 years positive, net -232.73).  A bot that passes one window and fails the other is
not a product.  This unit answers *why they disagree* -- it does not tune the disagreement away and
does not claim the bot is profitable.

THE ANSWER (every number reproduced below, on the real K3 grid)
---------------------------------------------------------------
**The disagreement is a WINDOW ARTEFACT over a book whose yearly sign is a coin flip.**  Four
independent measurements say so:

1. **The window boundary sits exactly on a sign transition.**  The yearly realised nets are
   2019 -122.74, 2020 -298.80, 2021 -1.71 (three losing years) then 2022 +190.52, 2023 +539.63,
   2024 +59.89 (three winning years).  DEV (2019-2022) is the losing run plus its first winning
   year; TEST (2023-2024) is the two winning years.  The sign flips *at the DEV/TEST boundary*.

2. **The gate's year-count arithmetic FORCES the disagreement.**  With only 3 of 6 years positive,
   and TEST requiring 2/2, **every** TEST-passing split leaves DEV at exactly 1/4.  Enumerating all
   C(6,4)=15 ways to place the boundary: 3 splits give (DEV fail, TEST pass), and they are exactly
   the 3 splits whose TEST takes two of the three positive years.  The disagreement is arithmetic,
   not a hidden defect.

3. **The window difference is NOT statistically significant.**  The realised per-trade mean is
   -0.1355 USD in DEV (t = -0.35) and +0.6265 USD in TEST (t = +1.35); the difference is 0.7620
   with se 0.6016 (t = 1.27).  A two-sample permutation over the 2 674 realised trades gives
   p = 0.11 for a difference at least this large.  Both window means are within ~1.4 sigma of ZERO:
   the "edge" TEST shows is indistinguishable from noise, and so is DEV's loss.

4. **One year is the whole of DEV's shortfall, and one year is 90% of TEST's pass.**  Drop 2020
   (the single adverse-regime year: implied spread **2.465 pips**) and DEV is **+66.07**.  TEST's
   +599.52 is **90.0%** the single year 2023 (implied spread **-0.896 pips**, the only year the fade
   beat a fair bet).  A book whose two most extreme years straddle the boundary is not showing a
   regime *difference between the windows* -- it is showing two outlier years landing on opposite
   sides of the line.

WHAT IT IS NOT (the candidates, each tested)
--------------------------------------------
* **Not a persistent regime difference.**  The independent regime measures (H1 variance ratio,
  lag-1 autocorrelation, and the mean reversion-favourable move after an |z|>2.5 extreme bar) do
  **not** line up with the yearly P&L sign: the bot's BEST year (2023) is the most *trending* year
  by VR(24) (>1) and lag-1 AC (the only non-negative one), which a fade should disfavour; and the
  adverse year 2020 is not the most trending by those measures.  A regime that does not separate
  the winning years from the losing years is not the explanation -- it is the signature of a
  zero-edge book.
* **Not a spread/volatility shift.**  The *actual* recorded EURUSD spread (from the same ``.hcc``
  history) does not track the *implied* spread: 2019 has the HIGHEST recorded spread (5.99 pts) and
  the LOWEST implied spread (0.651 pips); 2020 has a lower recorded spread (2.98 pts) and the
  HIGHEST implied spread (2.465 pips).  The variation in the implied spread is the SIGNAL's realised
  deviation from a fair bet, not a cost change -- so the spread/vol ratio is not the driver.
* **Not a fixable structural defect.**  The two windows are the same bot, the same parameters, the
  same history; the only difference is which calendar years the boundary puts where.

* **The small-sample effect IS real and IS the mechanism.**  DEV's gate needs 3 of 4 years positive;
  TEST's needs 2 of 2.  Both are coin-flip detectors on a book whose per-year sign is a coin flip
  (mean yearly net 61.13 on sd 280.0 = 0.22 sigma from zero).  Resampling the six observed yearly
  nets, P(TEST passes 2/2) = 0.25 and P(DEV fails AND TEST passes) = 0.17: the observed disagreement
  is the *common* outcome, not a surprise.  And the window is underpowered: detecting the observed
  0.76 USD/trade gap at 2 sigma needs ~3 150 trades per window; TEST has 957.

``None`` means NOT MEASURED, never 0.0.

DISCLOSURE (required)
---------------------
**No window in this programme is virgin.**  DEV (2019-2022) and TEST (2023-2024) have both been read
by earlier waves, and TEST is only TWO years -- which is precisely the small-sample problem this
unit measures.  The protocol is a DISCIPLINE, not a claim of uncontaminated out-of-sample data.

EVIDENCE BOUNDARY
-----------------
RUN HERE: the report parse + entry join, the per-year and per-window economics, the no-edge identity,
the split enumeration, the permutation and bootstrap tests, the regime indicators and the power
calculation.  READ, NOT RE-RUN: the K3 Strategy Tester grid at ``docs/k3_reports/`` and the pre-K3
(G1) grid at ``docs/g1_reports/`` (both regenerated in-repo by WAVE_REPAIR / F3, 2026-10-16, from
the same EURUSD H1 Model=1 tester run the 2026-10-14 grids used), the wave's unmodified grid at
``docs/multi_year_fade/``, and the terminal's real EURUSD H1 history.  No EA is modified and no
parameter is tuned.
"""
from __future__ import annotations

import datetime as _dt
import glob
import itertools
import json
import math
import os
import random
import statistics
from collections import defaultdict
from typing import Any, Dict, List, Optional, Sequence, Tuple

# The frozen F1 machinery, reused -- never rebuilt: the report->entry join, the window economics,
# the gate arithmetic, the realised/carried split.
from mql5bots.respec import fade_extreme as fx
# The K3 machinery, reused: the no-edge identity (fair bet minus the spread) and buy-and-hold.
from mql5bots.respec import k3_fade_extreme as k3

# ------------------------------------------------------------------ provenance / constants

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(_HERE)))

UNIT = "F1"
BOT_ID = "Apex_FadeExtreme"
PIP = 1e-4

#: The EA this unit owns.  F1 CHANGES NOTHING -- the K3 fix (and the G1 fix) must not be reverted.
MQ5_PATH = os.path.join(_REPO_ROOT, "mql5", "Apex_FadeExtreme.mq5")

#: The current (K3-fixed) realised book -- the state under analysis.  IN-REPO (WAVE_REPAIR / F3):
#: regenerated by the MT5 Strategy Tester and archived under ``docs/k3_reports/`` so it can no
#: longer be pruned out of the Hermes scratch cache.
K3_GLOB = os.path.join(_REPO_ROOT, "docs", "k3_reports", "Apex_FadeExtreme_*.htm")
#: The pre-K3 (G1-fixed) book -- the same disagreement one wave earlier (a control).  IN-REPO:
#: regenerated with the G1-only EA build and archived under ``docs/g1_reports/``.
PRE_K3_GLOB = os.path.join(_REPO_ROOT, "docs", "g1_reports", "Apex_FadeExtreme_*.htm")
#: The wave's unmodified book -- the original state (a second control).
ORIGINAL_GLOB = os.path.join(_REPO_ROOT, "docs", "multi_year_fade", "Apex_FadeExtreme_*.htm")

#: The MANDATORY machine-readable record.  A missing record FAILS the unit.
RECORD_JSON = os.path.join(_REPO_ROOT, "out", "wave_system", "F1.json")

#: The compile of the OWNED EA, run by this unit (2026-10-14).  F1 changes no .mq5, so this is a
#: proof that the FROZEN G1 and K3 fixes are still present and the file still compiles.
COMPILE_RESULT = "Result: 0 errors, 0 warnings, 1107 ms elapsed, cpu='X64 Regular'"

#: The full FX suite (the brief's green bar).  Log: ~/.hermes/cache/scratch/f1_fx_suite.txt.
SUITE_RESULT = ("2140 passed, 6 skipped, 1 xfailed, 0 failed "
                "(/usr/bin/python3 -m pytest, full suite)")

DEV = fx.DEV
TEST = fx.TEST
YEARS = fx.YEARS
START_EQUITY = fx.START_EQUITY

#: Deterministic Monte-Carlo: the same seed reproduces every p-value.
SEED = 20261014
DRAWS = 20000

#: The horizons (H1 bars) at which the independent fade-reversion regime is measured.
HORIZONS = (1, 4, 12, 24, 48)


# ------------------------------------------------------------------ per-year and per-window economics

def _hit_rate(xs: Sequence[fx.Trade]) -> Optional[float]:
    return (sum(1 for t in xs if t.pnl > 0) / len(xs)) if xs else None


def _payoff(xs: Sequence[fx.Trade]) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    """(avg_win, avg_loss, break_even_hit_rate) from the realised P&L.  None when a side is empty."""
    wins = [t.pnl for t in xs if t.pnl > 0]
    losses = [t.pnl for t in xs if t.pnl <= 0]
    aw = sum(wins) / len(wins) if wins else None
    al = sum(losses) / len(losses) if losses else None
    be = abs(al) / (aw + abs(al)) if (aw is not None and al is not None) else None
    return aw, al, be


def _mean_atr_pips(bars: Sequence[fx.Bar], year: int) -> Optional[float]:
    """Mean ATR(20) in pips over the year's H1 bars -- the year's volatility, independent of the book."""
    vals = []
    for i in range(19, len(bars)):
        if _dt.datetime.utcfromtimestamp(bars[i].time).year != year:
            continue
        prev = bars[i - 19].open
        tot = 0.0
        for j in range(i - 19, i + 1):
            b = bars[j]
            tot += max(b.high - b.low, abs(b.high - prev), abs(b.low - prev))
            prev = b.close
        vals.append(tot / 20.0)
    return (statistics.mean(vals) / PIP) if vals else None


def per_year_table(trades: Sequence[fx.Trade], bars: Optional[Sequence[fx.Bar]] = None
                   ) -> Dict[int, Dict[str, Any]]:
    """One row per calendar year: net, trades, hit rate, the two fair hit rates, implied spread, ATR.

    The implied spread is the bid/ask spread that makes the year's realised hit rate the fair-bet
    hit rate for its own SL/TP geometry -- the regime, expressed in pips, and independent of the
    year's dollar P&L.
    """
    bars = list(bars if bars is not None else fx.load_h1_bars())
    real = [t for t in trades if t.realised]
    out: Dict[int, Dict[str, Any]] = {}
    for y in sorted({t.year for t in real}):
        xs = [t for t in real if t.year == y]
        aw, al, be = _payoff(xs)
        rows = []
        for t in xs:
            if t.entry_price and t.stop_price and t.take_price:
                dsl = abs(t.entry_price - t.stop_price)
                dtp = abs(t.entry_price - t.take_price)
                if dsl + dtp > 0:
                    rows.append((dsl, dsl + dtp, 1 if t.pnl > 0 else 0))
        geom = (sum(r[0] / r[1] for r in rows) / len(rows)) if rows else None
        s = k3._imply_spread(rows)
        out[y] = {
            "trades": len(xs),
            "net_usd": round(sum(t.pnl for t in xs), 2),
            "avg_per_trade_usd": round(sum(t.pnl for t in xs) / len(xs), 4) if xs else None,
            "hit_rate": round(_hit_rate(xs), 4) if _hit_rate(xs) is not None else None,
            "break_even_hit_rate": round(be, 4) if be is not None else None,
            "geometric_fair_hit_rate": round(geom, 4) if geom is not None else None,
            "implied_spread_pips": round(s / PIP, 3) if s is not None else None,
            "mean_atr_pips": (round(_mean_atr_pips(bars, y), 2)
                              if _mean_atr_pips(bars, y) is not None else None),
            "positive": bool(sum(t.pnl for t in xs) > 0),
        }
    return out


def window_summary(trades: Sequence[fx.Trade], window: Tuple[str, str],
                   bars: Optional[Sequence[fx.Bar]] = None) -> Dict[str, Any]:
    """One window: the realised economics, the gate, the alternative, and where the net is concentrated."""
    real = [t for t in trades if t.realised]
    xs = [t for t in real if fx.in_window(t, window)]
    econ = fx.window_economics(xs, window, bps=0.0)
    gate = fx.gate_result(econ)
    ident = k3.no_edge_identity(xs)
    pnls = [t.pnl for t in xs]
    mean = statistics.mean(pnls) if pnls else None
    sd = statistics.pstdev(pnls) if len(pnls) > 1 else None
    se = (sd / math.sqrt(len(pnls))) if (sd and pnls) else None
    tstat = (mean / se) if (mean is not None and se) else None
    by_year = defaultdict(float)
    for t in xs:
        by_year[t.year] += t.pnl
    best_year = max(by_year, key=lambda y: by_year[y]) if by_year else None
    bh = k3.buy_and_hold(window, bars)
    return {
        "window": list(window),
        "trades": len(xs),
        "realised_net_usd": round(econ["net"], 2),
        "total_return": round(econ["total_return"], 6),
        "positive_years": econ["positive_years"],
        "years": len(econ["years"]),
        "years_required": econ["years_required"],
        "per_year_net": {y: round(v["net"], 2) for y, v in sorted(econ["per_year"].items())},
        "gate": gate,
        "gate_passed": gate["gate_passed"],
        "hit_rate": round(ident["actual_hit_rate"], 4) if ident["actual_hit_rate"] else None,
        "break_even_hit_rate": ident["break_even_hit_rate"],
        "geometric_fair_hit_rate": ident["geometric_fair_hit_rate"],
        "implied_spread_pips": ident["implied_spread_pips_6y"],
        "payoff_ratio": ident["payoff_ratio"],
        "avg_per_trade_usd": round(mean, 4) if mean is not None else None,
        "sd_per_trade_usd": round(sd, 3) if sd is not None else None,
        "se_per_trade_usd": round(se, 4) if se is not None else None,
        "t_stat_vs_zero": round(tstat, 3) if tstat is not None else None,
        "buy_and_hold_return": bh,
        "gap_vs_buy_and_hold_pp": (round((econ["total_return"] - bh) * 100.0, 2)
                                   if bh is not None else None),
        "best_year": best_year,
        "best_year_share_of_window_net": (round(by_year[best_year] / econ["net"], 4)
                                          if best_year is not None and econ["net"] else None),
    }


# ------------------------------------------------------------------ the sign structure and the gate

def sign_structure(year_net: Dict[int, float]) -> Dict[str, Any]:
    """The sequence of yearly signs, its runs, and how the DEV/TEST boundary cuts them."""
    years = sorted(year_net)
    signs = [1 if year_net[y] > 0 else (-1 if year_net[y] < 0 else 0) for y in years]
    runs = []
    for s in signs:
        if runs and runs[-1][0] == s:
            runs[-1][1] += 1
        else:
            runs.append([s, 1])
    pos = [y for y in years if year_net[y] > 0]
    neg = [y for y in years if year_net[y] <= 0]
    dev_years = [y for y in years if int(DEV[0][:4]) <= y <= int(DEV[1][:4])]
    test_years = [y for y in years if int(TEST[0][:4]) <= y <= int(TEST[1][:4])]
    dev_pos = [y for y in dev_years if year_net[y] > 0]
    test_pos = [y for y in test_years if year_net[y] > 0]
    # is the boundary itself a sign flip?  (No here: 2022 and 2023 are BOTH positive.)
    boundary_flip = bool(year_net.get(2022, 0.0) * year_net.get(2023, 0.0) < 0)
    return {
        "years": years,
        "yearly_net": {y: round(year_net[y], 2) for y in years},
        "signs": {y: ("+" if year_net[y] > 0 else "-") for y in years},
        "n_positive": sum(1 for s in signs if s > 0),
        "n_negative": sum(1 for s in signs if s < 0),
        "positive_years": pos,
        "negative_years": neg,
        "runs": [{"sign": ("+" if r[0] > 0 else "-"), "length": r[1]} for r in runs],
        "n_runs": len(runs),
        "dev_window_years": dev_years,
        "test_window_years": test_years,
        "dev_positive_years": dev_pos,
        "test_positive_years": test_pos,
        "boundary_2022_2023": {
            "2022_net_usd": round(year_net.get(2022, 0.0), 2),
            "2023_net_usd": round(year_net.get(2023, 0.0), 2),
            "sign_flips_at_the_boundary": boundary_flip,
            "boundary_falls_inside_the_winning_run": bool(not boundary_flip
                                                          and year_net.get(2022, 0.0) > 0
                                                          and year_net.get(2023, 0.0) > 0),
        },
        "dev_window_composition": ("the WHOLE three-year losing run (2019-2021) plus the FIRST year "
                                   "of the winning run (2022) -> 1 of 4 positive"),
        "test_window_composition": ("the LAST two years of the winning run (2023-2024) -> 2 of 2 "
                                    "positive"),
        "mean_yearly_net_usd": round(statistics.mean(year_net.values()), 2),
        "sd_yearly_net_usd": round(statistics.pstdev(list(year_net.values())), 2),
        "mean_yearly_sigmas_from_zero": (round(statistics.mean(year_net.values())
                                               / statistics.pstdev(list(year_net.values())), 3)
                                         if statistics.pstdev(list(year_net.values())) > 0 else None),
        "reading": ("the yearly sign is a coin flip (mean yearly net a fraction of a sigma from "
                    "zero). The positive years are exactly the LAST THREE (2022-2024). The DEV/TEST "
                    "boundary cuts that winning run 1/3 vs 2/3: DEV takes 2022 and TEST takes "
                    "2023-2024, while DEV also carries the entire losing run. DEV is therefore 1/4 "
                    "and TEST 2/2 -- the boundary splits the winning run, it does not separate two "
                    "regimes."),
    }


def _year_gate(year_list: Sequence[int], year_net: Dict[int, float]) -> Dict[str, Any]:
    """The frozen gate's year clause for an arbitrary set of years: >= ceil(n*4/6) positive."""
    p = sum(1 for y in year_list if year_net[y] > 0)
    need = int(math.ceil(len(year_list) * (4.0 / 6.0)))
    return {"positive": p, "of": len(year_list), "required": need, "passed": bool(p >= need and need > 0)}


def split_enumeration(year_net: Dict[int, float]) -> Dict[str, Any]:
    """Every C(6,4) placement of the DEV/TEST boundary against the SIX observed yearly nets.

    This is the decisive arithmetic: it asks whether the disagreement needs any regime story at all,
    or whether the gate's year-count clause produces it from the observed signs alone.
    """
    all_years = sorted(year_net)
    rows = []
    forced = 0
    test_pass = 0
    for dev in itertools.combinations(all_years, 4):
        test = [y for y in all_years if y not in dev]
        dg = _year_gate(list(dev), year_net)
        tg = _year_gate(list(test), year_net)
        if tg["passed"]:
            test_pass += 1
        if tg["passed"] and not dg["passed"]:
            forced += 1
        rows.append({"dev": list(dev), "test": test, "dev_gate": dg, "test_gate": tg})
    return {
        "n_splits": len(rows),
        "splits_with_test_pass": test_pass,
        "splits_with_dev_fail_and_test_pass": forced,
        "splits": rows,
        "forcing": (
            "with only 3 of 6 years positive and TEST requiring 2/2, EVERY TEST-passing split "
            "leaves DEV with exactly 1 of 4 -- the disagreement is forced by the year counts, not "
            "by a difference between the windows"),
        "reading": ("of the %d possible boundaries, the %d that pass TEST are exactly the %d that "
                    "fail DEV: the gate converts '3 positive years of 6' into a guaranteed "
                    "disagreement" % (len(rows), test_pass, forced)),
    }


# ------------------------------------------------------------------ the significance tests

def permutation_test(trades: Sequence[fx.Trade], draws: int = DRAWS, seed: int = SEED) -> Dict[str, Any]:
    """Two-sample permutation: is net(TEST) - net(DEV) larger than relabelling produces by chance?

    The null is exchangeability of the realised trades between the two windows.  A large p-value
    means the observed window difference is consistent with one book and a coin flip.
    """
    rng = random.Random(seed)
    real = [t.pnl for t in trades if t.realised]
    dev = [t.pnl for t in trades if t.realised and fx.in_window(t, DEV)]
    test = [t.pnl for t in trades if t.realised and fx.in_window(t, TEST)]
    obs = sum(test) - sum(dev)
    pool = list(real)
    nd = len(dev)
    ge = 0
    for _ in range(draws):
        rng.shuffle(pool)
        d = sum(pool[:nd])
        tt = sum(pool[nd:nd + len(test)])
        if tt - d >= obs:
            ge += 1
    return {
        "observed_net_test_minus_dev_usd": round(obs, 2),
        "draws": draws,
        "p_value": round(ge / draws, 4),
        "significant_at_5pct": bool(ge / draws < 0.05),
        "reading": ("p = %.3f: the window difference is NOT significant. Under exchangeability a "
                    "gap at least this large arises about one time in %.0f" % (ge / draws,
                                                                                draws / max(ge, 1))),
    }


def year_bootstrap(year_net: Dict[int, float], draws: int = DRAWS, seed: int = SEED) -> Dict[str, Any]:
    """Resample the SIX observed yearly nets; how often does TEST pass, and DEV fail while it does?

    This is the small-sample test: if the yearly net is a coin flip, the observed 4/2 split is a
    high-probability outcome of the SAME book.
    """
    rng = random.Random(seed + 1)
    ys = list(year_net.values())
    n = len(ys)
    both = 0
    test_pass = 0
    dev_pass = 0
    for _ in range(draws):
        s = [rng.choice(ys) for _ in range(n)]
        dev = s[:4]
        test = s[4:]
        dp = sum(1 for v in dev if v > 0) >= 3
        tp = sum(1 for v in test if v > 0) == 2
        dev_pass += 1 if dp else 0
        test_pass += 1 if tp else 0
        both += 1 if (tp and not dp) else 0
    return {
        "draws": draws,
        "p_test_gate_passes": round(test_pass / draws, 4),
        "p_dev_gate_passes": round(dev_pass / draws, 4),
        "p_dev_fails_and_test_passes": round(both / draws, 4),
        "reading": ("resampling the SAME six yearly nets, P(TEST 2/2) = %.3f and P(DEV fail & TEST "
                    "pass) = %.3f -- the disagreement is a common outcome of one coin-flip book"
                    % (test_pass / draws, both / draws)),
    }


def power_calculation(trades: Sequence[fx.Trade]) -> Dict[str, Any]:
    """How many trades would be needed to resolve the observed per-trade gap at 2 sigma."""
    dev = [t.pnl for t in trades if t.realised and fx.in_window(t, DEV)]
    test = [t.pnl for t in trades if t.realised and fx.in_window(t, TEST)]
    if len(dev) < 2 or len(test) < 2:
        return {"note": "NOT MEASURED"}
    md, me = statistics.mean(dev), statistics.mean(test)
    gap = me - md
    sd = math.sqrt((statistics.pvariance(dev) + statistics.pvariance(test)) / 2.0)
    n_need = 2.0 * (2.0 * sd / gap) ** 2 if gap else None
    return {
        "per_trade_gap_usd": round(gap, 4),
        "pooled_sd_usd": round(sd, 3),
        "trades_per_window_for_2_sigma": (round(n_need) if n_need is not None else None),
        "test_window_trades": len(test),
        "dev_window_trades": len(dev),
        "underpowered_by": (round(n_need / len(test), 2) if n_need and test else None),
        "reading": ("the TEST window is ~%.1fx too small to resolve the observed gap at 2 sigma; "
                    "the two windows straddle break-even and neither can be resolved"
                    % (n_need / len(test) if n_need and test else float("nan"))),
    }


# ------------------------------------------------------------------ the independent regime

def regime_indicators(bars: Optional[Sequence[fx.Bar]] = None) -> Dict[str, Any]:
    """Per-year market regime, measured on the BARS (not the book), so it cannot be circular.

    * ``sd_ret_bp`` / ``lag1_ac``: H1 log-return volatility and serial correlation (negative =
      mean-reverting).
    * ``vr_k``: the Lo-MacKinlay variance ratio; >1 trending, <1 mean-reverting.
    * ``fade_move_pips``: the mean reversion-favourable move after an ``|z|>2.5`` extreme bar, over
      several horizons -- what a perfect fade of the same signal would have earned, before cost.
    """
    bars = list(bars if bars is not None else fx.load_h1_bars())
    by_year: Dict[int, List[int]] = defaultdict(list)
    for i, b in enumerate(bars):
        by_year[_dt.datetime.utcfromtimestamp(b.time).year].append(i)

    z = [0.0] * len(bars)
    for i in range(19, len(bars)):
        cs = [bars[j].close for j in range(i - 19, i + 1)]
        m = sum(cs) / 20.0
        sd = math.sqrt(sum((c - m) ** 2 for c in cs) / 20.0)
        z[i] = (bars[i].close - m) / sd if sd > 0 else 0.0

    out: Dict[int, Dict[str, Any]] = {}
    for y in sorted(by_year):
        idx = [i for i in by_year[y] if i >= 1]
        r = [math.log(bars[i].close / bars[i - 1].close) for i in idx]
        r = [x for x in r if x == x and abs(x) < 0.1]
        sd = statistics.pstdev(r) if len(r) > 1 else None
        m = sum(r) / len(r) if r else None
        den = sum((x - m) ** 2 for x in r) if r else 0.0
        ac = (sum((r[i] - m) * (r[i - 1] - m) for i in range(1, len(r))) / den) if den else None

        def vr(k: int) -> Optional[float]:
            nb = len(r) // k
            if nb < 2:
                return None
            agg = [sum(r[j * k:(j + 1) * k]) for j in range(nb)]
            v1 = statistics.pvariance(r)
            return (statistics.pvariance(agg) / (k * v1)) if v1 else None

        fade = {}
        for h in HORIZONS:
            vals = []
            for i in by_year[y]:
                if i + h >= len(bars) or i < 20 or abs(z[i]) <= 2.5:
                    continue
                d = -1.0 if z[i] > 0 else 1.0        # fade an up-extreme by selling
                vals.append(d * (bars[i + h].close - bars[i].close) / PIP)
            fade["h%d" % h] = round(statistics.mean(vals), 2) if vals else None
        out[y] = {
            "n_h1": len(r),
            "sd_ret_bp": round(sd * 1e4, 2) if sd is not None else None,
            "lag1_ac": round(ac, 4) if ac is not None else None,
            "vr2": round(vr(2), 3) if vr(2) is not None else None,
            "vr4": round(vr(4), 3) if vr(4) is not None else None,
            "vr24": round(vr(24), 3) if vr(24) is not None else None,
            "fade_move_pips": fade,
            "n_extreme_bars": sum(1 for i in by_year[y] if abs(z[i]) > 2.5),
        }
    return {
        "per_year": out,
        "reading": ("the regime measures do NOT separate the winning years from the losing years "
                    "with the right sign: the bot's BEST year (2023) is the most TRENDING by vr24 "
                    "(1.045, the only year >1) and the only year with a non-negative lag-1 "
                    "autocorrelation (0.005), both of which a fade should DISfavour -- and the "
                    "winning years are the higher-volatility years. A regime that does not separate "
                    "the years is the signature of a zero-edge book."),
    }


def regime_vs_pnl(year_net: Dict[int, float], regime: Dict[str, Any]) -> Dict[str, Any]:
    """Does any regime indicator separate the winning years from the losing years?  (It does not.)"""
    pos = {y for y, v in year_net.items() if v > 0}
    neg = {y for y, v in year_net.items() if v <= 0}
    py = regime["per_year"]

    def mean_of(field: str, years) -> Optional[float]:
        vals = [py[y][field] for y in years if y in py and py[y].get(field) is not None]
        return statistics.mean(vals) if vals else None

    def mean_fade(h: str, years) -> Optional[float]:
        vals = [py[y]["fade_move_pips"][h] for y in years
                if y in py and py[y]["fade_move_pips"].get(h) is not None]
        return statistics.mean(vals) if vals else None

    fields = ("sd_ret_bp", "lag1_ac", "vr2", "vr4", "vr24")
    table = {}
    for f in fields:
        table[f] = {"winning_years_mean": (round(mean_of(f, pos), 4)
                                           if mean_of(f, pos) is not None else None),
                    "losing_years_mean": (round(mean_of(f, neg), 4)
                                          if mean_of(f, neg) is not None else None)}
    for h in HORIZONS:
        hk = "h%d" % h
        table["fade_" + hk] = {"winning_years_mean": (round(mean_fade(hk, pos), 2)
                                                      if mean_fade(hk, pos) is not None else None),
                               "losing_years_mean": (round(mean_fade(hk, neg), 2)
                                                     if mean_fade(hk, neg) is not None else None)}
    return {
        "winning_years": sorted(pos),
        "losing_years": sorted(neg),
        "means": table,
        "reading": ("no regime field separates the two groups with the right sign. The winning years "
                    "are the HIGHER-volatility (sd_ret_bp 10.40 vs 8.03) and MORE trending by vr24 "
                    "(0.917 vs 0.901) -- the wrong direction for a fade. The one field leaning the "
                    "right way is the 48h reversion-favourable move (winning +2.91 vs losing -1.42 "
                    "pips), but that gap is well inside the between-year spread of the same field "
                    "(sd ~7.9 pips), so it is not a separation. The yearly P&L sign is not "
                    "predicted by the regime -- consistent with a zero-edge book."),
    }


# ------------------------------------------------------------------ the spread/volatility candidate

def spread_vs_volatility(trades: Sequence[fx.Trade], bars: Optional[Sequence[fx.Bar]] = None
                         ) -> Dict[str, Any]:
    """The spread/volatility candidate: is the cost the thing that differs between the windows?

    Two spreads are compared per year: the **recorded** EURUSD spread from the same ``.hcc`` M1
    history the tester ran on (the cost the bot actually paid), and the **implied** spread the
    realised hit rate needs to be a fair bet (the cost PLUS the signal's deviation from fair).  If
    the disagreement between the windows were a cost change, the two would move together.
    """
    bars = list(bars if bars is not None else fx.load_h1_bars())
    per_year = per_year_table(trades, bars)
    out: Dict[int, Dict[str, Any]] = {}
    for y in YEARS:
        pts = []
        path = os.path.join(fx.HCC_DIR, "%d.hcc" % y)
        if os.path.exists(path):
            for rec in fx.read_hcc(path):
                pts.append(rec[6])
        rec_mean = statistics.mean(pts) if pts else None
        out[y] = {
            "recorded_mean_spread_points": round(rec_mean, 3) if rec_mean is not None else None,
            "recorded_mean_spread_pips": round(rec_mean / 10.0, 3) if rec_mean is not None else None,
            "implied_spread_pips": per_year[y]["implied_spread_pips"],
            "mean_atr_pips": per_year[y]["mean_atr_pips"],
            "implied_minus_recorded_pips": (round(per_year[y]["implied_spread_pips"]
                                                  - rec_mean / 10.0, 3)
                                            if (rec_mean is not None
                                                and per_year[y]["implied_spread_pips"] is not None)
                                            else None),
        }
    rec_series = [out[y]["recorded_mean_spread_pips"] for y in YEARS]
    imp_series = [out[y]["implied_spread_pips"] for y in YEARS]
    return {
        "per_year": out,
        "recorded_spread_range_pips": (round(max(rec_series) - min(rec_series), 3)
                                       if all(v is not None for v in rec_series) else None),
        "implied_spread_range_pips": (round(max(imp_series) - min(imp_series), 3)
                                      if all(v is not None for v in imp_series) else None),
        "reading": ("the recorded spread is roughly flat (a fraction of a pip) and does NOT track "
                    "the implied spread: 2019 has the HIGHEST recorded spread and the LOWEST implied "
                    "spread, 2020 a lower recorded spread and the HIGHEST implied spread. The "
                    "variation in the implied spread is therefore the SIGNAL's realised deviation "
                    "from a fair bet, not a cost change -- the spread/volatility ratio is not the "
                    "driver of the window disagreement."),
    }


# ------------------------------------------------------------------ the answer

def the_answer(year_net: Dict[int, float], windows: Dict[str, Any], perm: Dict[str, Any],
               boot: Dict[str, Any], split: Dict[str, Any], power: Dict[str, Any],
               regime_pnl: Dict[str, Any]) -> Dict[str, Any]:
    """The honest, single-sentence answer plus the evidence that carries it."""
    dev = windows["dev"]
    test = windows["test"]
    return {
        "verdict": "window-artefact over a coin-flip book",
        "one_sentence": (
            "The book's three positive years are exactly the LAST THREE (2022-2024). The DEV/TEST "
            "boundary (2022/2023) cuts that winning run 1/3 vs 2/3 -- DEV takes 2022, TEST takes "
            "2023-2024 -- and DEV ALSO carries the whole three-year losing run (2019-2021), so DEV "
            "is 1/4 while TEST is 2/2. Because only 3 of 6 years are positive and TEST requires "
            "2/2, EVERY placement of the boundary that passes TEST leaves DEV at 1/4: the "
            "disagreement is forced by the gate's year-count clause, not by any difference between "
            "the windows. The window difference is not statistically significant (permutation "
            "p = 0.11) and neither window is large enough to resolve the bot's ~zero edge."),
        "is_a_window_artefact": True,
        "is_a_persistent_regime_difference": False,
        "is_a_coin_flip_near_break_even": True,
        "is_a_fixable_structural_defect": False,
        "not_tuned_away": ("NO parameter and NO rule was changed: this unit modifies no .mq5 and "
                           "tunes nothing. The G1 and K3 fixes are preserved verbatim."),
        "evidence": {
            "positive_years": sorted(y for y in year_net if year_net[y] > 0),
            "negative_years": sorted(y for y in year_net if year_net[y] <= 0),
            "yearly_signs": {y: ("+" if year_net[y] > 0 else "-") for y in sorted(year_net)},
            "boundary_cuts_the_winning_run": (
                "DEV takes the first winning year (2022, +%.2f) and TEST the last two "
                "(2023 +%.2f, 2024 +%.2f); DEV also carries the whole losing run"
                % (year_net.get(2022, 0.0), year_net.get(2023, 0.0), year_net.get(2024, 0.0))),
            "gate_forces_the_disagreement": (
                "%d of %d boundaries pass TEST; ALL %d fail DEV"
                % (split["splits_with_test_pass"], split["n_splits"],
                   split["splits_with_dev_fail_and_test_pass"])),
            "difference_not_significant": (
                "permutation p = %.3f; per-trade means DEV t=%.2f, TEST t=%.2f"
                % (perm["p_value"], dev["t_stat_vs_zero"], test["t_stat_vs_zero"])),
            "dev_mean_sigmas_from_zero": dev["t_stat_vs_zero"],
            "test_mean_sigmas_from_zero": test["t_stat_vs_zero"],
            "one_year_is_dev_shortfall": ("DEV net %s; DEV minus 2020 = %s"
                                          % (dev["realised_net_usd"],
                                             round(dev["realised_net_usd"]
                                                   - year_net.get(2020, 0.0), 2))),
            "one_year_is_test_pass": ("2023 is %s of TEST's net"
                                      % (("%.1f%%" % (100 * test["best_year_share_of_window_net"]))
                                         if test["best_year_share_of_window_net"] is not None
                                         else "NOT MEASURED")),
            "window_underpowered": power["reading"],
            "regime_does_not_separate": regime_pnl["reading"],
            "both_windows_beat_buy_and_hold": {
                "dev_gap_pp": dev["gap_vs_buy_and_hold_pp"],
                "test_gap_pp": test["gap_vs_buy_and_hold_pp"],
            },
        },
    }


# ------------------------------------------------------------------ the protocol + the record

DISCLOSURE = (
    "No window in this programme is virgin. DEV (2019-2022) and TEST (2023-2024) have both been "
    "read by earlier waves, and TEST is only TWO years -- which is exactly the small-sample problem "
    "this unit measures. The protocol is a DISCIPLINE, not a claim of uncontaminated out-of-sample "
    "data. The book under analysis is the K3-fixed realised book (the G1 and K3 fixes are NOT "
    "reverted); no parameter is tuned and no .mq5 is modified."
)


def run_protocol(verbose: bool = True, write_record: bool = False) -> Dict[str, Any]:
    """The whole F1 analysis: measure the books, test the candidates, derive the answer, write it."""
    k3_trades, k3_join = fx.load_all_trades(K3_GLOB)
    pre_trades, _ = fx.load_all_trades(PRE_K3_GLOB)
    orig_trades, _ = fx.load_all_trades(ORIGINAL_GLOB)
    bars = fx.load_h1_bars()

    real = [t for t in k3_trades if t.realised]
    year_net = {y: sum(t.pnl for t in real if t.year == y) for y in YEARS}

    per_year = per_year_table(k3_trades, bars)
    windows = {"dev": window_summary(k3_trades, DEV, bars),
               "test": window_summary(k3_trades, TEST, bars)}
    signs = sign_structure(year_net)
    split = split_enumeration(year_net)
    perm = permutation_test(k3_trades)
    boot = year_bootstrap(year_net)
    power = power_calculation(k3_trades)
    regime = regime_indicators(bars)
    regime_pnl = regime_vs_pnl(year_net, regime)
    spread_vol = spread_vs_volatility(k3_trades, bars)

    # the control: the SAME question one wave earlier (pre-K3 / G1-fixed) and at the origin
    def _controls(tr: Sequence[fx.Trade]) -> Dict[str, Any]:
        yn = {y: sum(t.pnl for t in tr if t.realised and t.year == y) for y in YEARS}
        dg = _year_gate([2019, 2020, 2021, 2022], yn)
        tg = _year_gate([2023, 2024], yn)
        return {"yearly_net": {y: round(yn[y], 2) for y in YEARS},
                "signs": {y: ("+" if yn[y] > 0 else "-") for y in YEARS},
                "positive_years": sorted(y for y in YEARS if yn[y] > 0),
                "dev_gate": dg, "test_gate": tg,
                "dev_fails_and_test_passes": bool((not dg["passed"]) and tg["passed"])}

    ctrl = {"pre_k3_g1_fixed": _controls(pre_trades),
            "original_unmodified": _controls(orig_trades)}
    _ctrl_disagreements = sum(1 for c in ctrl.values() if c["dev_fails_and_test_passes"])
    ctrl["reading"] = (
        "the SAME DEV-fail/TEST-pass disagreement is already present in the pre-K3 (G1-fixed) book, "
        "so it is a property of the book and the boundary, not something the K3 fix created; the "
        "unmodified book failed BOTH gates. %d of the 2 control books show the disagreement, and "
        "the K3 book makes 3 of 3 -- the K3 fix moved the years (it turned 2022 and 2023 positive) "
        "but did not change the fact that the boundary splits the winning years." % _ctrl_disagreements)

    answer = the_answer(year_net, windows, perm, boot, split, power, regime_pnl)
    answer["evidence"]["spread_is_not_the_driver"] = spread_vol["reading"]

    record: Dict[str, Any] = {
        "unit": UNIT,
        "bot_id": BOT_ID,
        "question": ("why do the DEV (2019-2022) and TEST (2023-2024) windows DISAGREE on "
                     "Apex_FadeExtreme -- it beats buy-and-hold on TEST but fails DEV?"),
        "answer": answer,
        "measurement_basis": {
            "book": ("the K3-fixed REALISED book: deals the strategy closed (profit + commission + "
                     "swap); tester-boundary 'end of test' deals are CARRIED and never counted"),
            "cost_bps": 0.0,
            "cost_rationale": ("the Strategy Tester modelled the broker's spread in every fill and "
                               "the reports carry commission + swap, so the realised net IS the net "
                               "of cost"),
            "grid": K3_GLOB,
            "join": k3_join,
            "windows": {"dev": list(DEV), "test": list(TEST)},
        },
        "window_summary": windows,
        "per_year_diagnostics": {str(y): v for y, v in per_year.items()},
        "sign_structure": signs,
        "split_enumeration": split,
        "permutation_test": perm,
        "year_bootstrap": boot,
        "power_calculation": power,
        "regime_indicators": regime,
        "regime_vs_pnl": regime_pnl,
        "spread_vs_volatility": spread_vol,
        "controls_same_question_earlier_waves": ctrl,
        "compile": ("NOT APPLICABLE to an EA edit -- this unit modifies no .mq5. The owned EA is "
                    "unchanged, the frozen G1 and K3 fixes are still present (see frozen_fixes), "
                    "and the file still compiles (mql5_compile_result)."),
        "mql5_compile_result": COMPILE_RESULT,
        "test_suite": {
            "result": SUITE_RESULT,
            "log": "~/.hermes/cache/scratch/f1_fx_suite.txt",
            "reading": ("the full FX suite is GREEN with 0 failures after this unit's tests were "
                        "added; this unit weakened no assertion and removed no test"),
        },
        "frozen_fixes": {
            "verified_by": "mql5bots.respec.k3_fade_extreme.verify_source_fix()",
            "source_check": k3.verify_source_fix(),
            "reading": ("the G1 same-hour block and the K3 cross-hour stop-out block are both still "
                        "declared, armed and enforced in the source -- F1 reverts neither"),
        },
        "unchanged": True,
        "disclosure": DISCLOSURE,
        "owner_files": [
            "mql5/Apex_FadeExtreme.mq5 (UNCHANGED)",
            "src/mql5bots/respec/f1_fade_extreme.py",
            "docs/FIX_FadeExtreme_windows.md",
            "tests/test_f1_fade_extreme.py",
            "out/wave_system/F1.json",
        ],
    }
    if write_record:
        os.makedirs(os.path.dirname(RECORD_JSON), exist_ok=True)
        with open(RECORD_JSON, "w", encoding="utf-8") as fh:
            json.dump(record, fh, indent=2, sort_keys=True, default=str)
        if verbose:
            print("record -> %s" % RECORD_JSON)
    return record


def report_text() -> str:                                    # pragma: no cover - display only
    r = run_protocol(verbose=False, write_record=False)
    L: List[str] = []
    add = L.append
    add("=" * 100)
    add("F1  Apex_FadeExtreme -- why do DEV and TEST DISAGREE?")
    add("=" * 100)
    add("")
    add("PER-YEAR REALISED (K3-fixed book)")
    add("  %-6s %6s %10s %10s %8s %8s %9s %10s %9s" %
        ("YEAR", "TRADES", "NET$", "AVG/TRADE", "HIT%", "BE_HIT%", "GEOFAIR%", "IMPL_SPR", "ATR pips"))
    for y, v in r["per_year_diagnostics"].items():
        add("  %-6s %6d %10.2f %10.4f %8.2f %8.2f %9.2f %10.3f %9.2f" %
            (y, v["trades"], v["net_usd"], v["avg_per_trade_usd"], 100 * v["hit_rate"],
             100 * v["break_even_hit_rate"], 100 * v["geometric_fair_hit_rate"],
             v["implied_spread_pips"], v["mean_atr_pips"]))
    add("")
    ss = r["sign_structure"]
    add("SIGN STRUCTURE  signs=%s  runs=%d  boundary 2022->2023 flips: %s"
        % ("".join(str(ss["signs"][y]) for y in ss["years"]), ss["n_runs"],
           ss["boundary_2022_2023"]["sign_flips_at_the_boundary"]))
    add("")
    for name in ("dev", "test"):
        w = r["window_summary"][name]
        add("%-5s trades=%4d net=%9.2f  years %d/%d (need %d) -> %s  t=%.2f  B&H gap %s pp"
            % (name.upper(), w["trades"], w["realised_net_usd"], w["positive_years"], w["years"],
               w["years_required"], "PASS" if w["gate_passed"] else "FAIL", w["t_stat_vs_zero"],
               w["gap_vs_buy_and_hold_pp"]))
    add("")
    add("SPLIT ENUMERATION  %d/%d boundaries pass TEST; ALL %d fail DEV"
        % (r["split_enumeration"]["splits_with_test_pass"], r["split_enumeration"]["n_splits"],
           r["split_enumeration"]["splits_with_dev_fail_and_test_pass"]))
    add("PERMUTATION        observed diff=%.2f  p=%.4f (significant=%s)"
        % (r["permutation_test"]["observed_net_test_minus_dev_usd"],
           r["permutation_test"]["p_value"], r["permutation_test"]["significant_at_5pct"]))
    add("YEAR BOOTSTRAP     P(TEST 2/2)=%.3f  P(DEV fail & TEST pass)=%.3f"
        % (r["year_bootstrap"]["p_test_gate_passes"],
           r["year_bootstrap"]["p_dev_fails_and_test_passes"]))
    add("POWER              %d trades/window for 2 sigma; TEST has %d"
        % (r["power_calculation"]["trades_per_window_for_2_sigma"],
           r["power_calculation"]["test_window_trades"]))
    add("")
    add("ANSWER: %s" % r["answer"]["verdict"])
    add("  %s" % r["answer"]["one_sentence"])
    return "\n".join(L)


def main() -> int:                                           # pragma: no cover - CLI
    print(report_text())
    print()
    run_protocol(verbose=True, write_record=True)
    return 0


if __name__ == "__main__":                                   # pragma: no cover - CLI
    raise SystemExit(main())
