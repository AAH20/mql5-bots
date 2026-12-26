"""Robustness and planning inverses for the GTM layer — ILLUSTRATIVE arithmetic only.

The GTM layer (icp.py, pipeline.py, growth.py) is an ILLUSTRATIVE planning model: there are no
measured buyers, prices, demand or signed contracts. This module adds three things that make
the plan checkable without changing that status:

1. ``rank_robustness`` — perturb every 0-10 ICP factor score by an independent integer jitter in
   [-jitter, +jitter] (clipped to 0..10) for a declared number of seeded draws and record how
   the attraction ranking moves. These are NOT confidence intervals from data: they are a
   declared uncertainty band around planning scores.
2. ``squads_needed`` / ``capacity_plan`` — the inverse of ``pipeline.time_to_contracts``: how many
   squads a target contract count needs within a deadline, and whether 12 squads can reach it.
3. ``scenarios`` / ``required_growth`` / ``sensitivity`` — the growth model under three declared
   assumption sets, the growth rate needed to reach a target, and a one-at-a-time swing table.
4. ``pipeline_scenarios`` / ``pipeline_sensitivity`` — the time-to-parallel-contracts model under
   three declared assumption sets (win rate, cycle days, ramp days) and the one-at-a-time swing
   in days to a target contract count.

Every returned payload carries ``illustrative: True``.
"""
from __future__ import annotations

import math
import random
from typing import Any, Dict, List, Optional, Sequence, Tuple

from . import growth as growth_mod
from . import pipeline as pipe_mod
from .icp import ATTRACTION_WEIGHTS, ICPS, rank_icps

DAYS_PER_MONTH = 30.44

ROBUSTNESS_DRAWS = 2000
ROBUSTNESS_JITTER = 1
ROBUSTNESS_SEED = 42

ILLUSTRATIVE_NOTE = ("ILLUSTRATIVE planning arithmetic — NOT verified buyers, pricing, demand "
                     "or signed contracts; replace with measured data before external use.")

#: Declared growth scenarios: (name, multipliers/values for new_buyers_month, growth, panels).
_SCENARIO_DEFS: Tuple[Tuple[str, Dict[str, float]], ...] = (
    ("conservative", {"new_buyers_month": 0.5, "new_buyers_growth_monthly": 0.0,
                      "panels_per_buyer": 0.8}),
    ("base", {"new_buyers_month": 1.0, "new_buyers_growth_monthly": 1.0,
              "panels_per_buyer": 1.0}),
    ("upside", {"new_buyers_month": 1.5, "new_buyers_growth_monthly": 2.0,
                "panels_per_buyer": 1.2}),
)

#: Declared pipeline scenarios: (name, explicit overrides of pipeline.DEFAULTS; None = base).
_PIPELINE_SCENARIO_DEFS: Tuple[Tuple[str, Optional[Dict[str, float]]], ...] = (
    ("conservative", {"win_rate": 0.04, "cycle_days": 21, "ramp_days": 14}),
    ("base", None),
    ("upside", {"win_rate": 0.12, "cycle_days": 10, "ramp_days": 7}),
)

#: Declared one-at-a-time perturbations of the pipeline model: (parameter, low, high).
_PIPELINE_PERTURBATIONS: Tuple[Tuple[str, float, float], ...] = (
    ("win_rate", 0.04, 0.12),
    ("cycle_days", 7, 21),
    ("ramp_days", 3, 14),
    ("parallel_per_squad", 1.0, 3.0),
)


def pipeline_scenarios(squads: int = 12, parallel_per_squad: float = 1.0,
                       targets: Sequence[int] = (12, 25, 50)) -> Dict[str, Any]:
    """Months to N contracts under three declared pipeline assumption sets (ILLUSTRATIVE)."""
    d = pipe_mod.DEFAULTS
    out = []
    for name, over in _PIPELINE_SCENARIO_DEFS:
        a = {
            "win_rate": d["win_rate"] if over is None else over["win_rate"],
            "cycle_days": d["cycle_days"] if over is None else over["cycle_days"],
            "ramp_days": d["ramp_days"] if over is None else over["ramp_days"],
        }
        for n in targets:
            r = pipe_mod.time_to_contracts(n, squads=squads, parallel_per_squad=parallel_per_squad,
                                           cycle_days=a["cycle_days"], win_rate=a["win_rate"],
                                           ramp_days=a["ramp_days"])
            out.append({
                "scenario": name, "target_n": n,
                "win_rate": a["win_rate"], "cycle_days": a["cycle_days"],
                "ramp_days": a["ramp_days"],
                "cycles": r["cycles"], "days": r["days"], "months": r["months"],
            })
    return {
        "illustrative": True, "squads": squads, "parallel_per_squad": parallel_per_squad,
        "targets": list(targets),
        "definitions": ("declared before the run: conservative = win_rate 0.04, cycle 21 d, "
                        "ramp 14 d; base = pipeline.DEFAULTS (0.08, 14 d, 7 d); upside = "
                        "win_rate 0.12, cycle 10 d, ramp 7 d; squads and parallel unchanged"),
        "rows": out,
        "note": ("same deterministic expectation as pipeline.time_to_contracts: cycles = "
                 "ceil(N / (squads x parallel x win_rate)), days = ramp + cycles x cycle_days; "
                 "assumption bands are declared planning ranges, not measured data"),
    }


def pipeline_sensitivity(squads: int = 12, parallel_per_squad: float = 1.0,
                         target_n: int = 12) -> Dict[str, Any]:
    """One-at-a-time swing in days to ``target_n`` contracts (ILLUSTRATIVE)."""
    d = pipe_mod.DEFAULTS
    base_kw = {"squads": squads, "parallel_per_squad": parallel_per_squad,
               "cycle_days": d["cycle_days"], "win_rate": d["win_rate"],
               "ramp_days": d["ramp_days"]}
    base = pipe_mod.time_to_contracts(target_n, **base_kw)
    rows = []
    for param, low, high in _PIPELINE_PERTURBATIONS:
        kw_low = dict(base_kw, **{param: low})
        kw_high = dict(base_kw, **{param: high})
        lo = pipe_mod.time_to_contracts(target_n, **kw_low)["days"]
        hi = pipe_mod.time_to_contracts(target_n, **kw_high)["days"]
        rows.append({"parameter": param, "low": low, "high": high,
                     "days_at_low": lo, "days_at_high": hi,
                     "swing_days": abs(hi - lo) if lo is not None and hi is not None else None})
    rows.sort(key=lambda r: (-(r["swing_days"] or 0), r["parameter"]))
    top = rows[0]["swing_days"] if rows and rows[0]["swing_days"] else None
    for r in rows:
        r["share_of_max_swing"] = (round(r["swing_days"] / top, 3)
                                   if top and r["swing_days"] is not None else None)
    return {
        "illustrative": True, "target_n": int(target_n), "squads": squads,
        "parallel_per_squad": parallel_per_squad,
        "base_days": base["days"], "base_months": base["months"],
        "rows": rows,
        "note": ("one-at-a-time at the base squads/parallel setting; other parameters held at "
                 "pipeline.DEFAULTS; bands are declared planning ranges, not confidence "
                 "intervals"),
    }


#: Declared one-at-a-time perturbations of the growth model: (parameter, low, high).
_PERTURBATIONS: Tuple[Tuple[str, float, float], ...] = (
    ("new_buyers_month", 6.0, 10.0),
    ("new_buyers_growth_monthly", 0.00, 0.06),
    ("panels_per_buyer", 1.0, 1.5),
    ("avg_price_usd", 45.2, 67.8),
)


def _pct(sorted_xs: Sequence[int], p: float) -> int:
    idx = int(round(p * (len(sorted_xs) - 1)))
    return sorted_xs[max(0, min(len(sorted_xs) - 1, idx))]


def rank_robustness(draws: int = ROBUSTNESS_DRAWS, jitter: int = ROBUSTNESS_JITTER,
                    seed: int = ROBUSTNESS_SEED) -> Dict[str, Any]:
    """How the attraction ranking moves under a declared factor-score jitter (ILLUSTRATIVE)."""
    draws = int(draws)
    rng = random.Random(int(seed))
    base = rank_icps()
    base_rank = {r["icp_id"]: n for n, r in enumerate(base, 1)}
    ids = [i["id"] for i in ICPS]
    ranks: Dict[str, List[int]] = {i: [] for i in ids}
    scores: Dict[str, List[int]] = {i: [] for i in ids}

    for _ in range(draws):
        totals = []
        for icp in ICPS:
            a = icp["attraction"]
            total = 0
            for k, w in ATTRACTION_WEIGHTS.items():
                v = int(a[k]) + rng.randint(-int(jitter), int(jitter))
                v = 0 if v < 0 else (10 if v > 10 else v)
                total += w * v
            totals.append((icp["id"], total))
        totals.sort(key=lambda t: (-t[1], t[0]))
        for n, (cid, total) in enumerate(totals, 1):
            ranks[cid].append(n)
            scores[cid].append(int(round(total / 10.0)))

    rows = []
    for cid in ids:
        rs = sorted(ranks[cid])
        ss = sorted(scores[cid])
        rows.append({
            "icp_id": cid,
            "base_rank": base_rank[cid],
            "rank_p10": _pct(rs, 0.10),
            "rank_median": _pct(rs, 0.50),
            "rank_p90": _pct(rs, 0.90),
            "rank_min": rs[0],
            "rank_max": rs[-1],
            "prob_top1": round(sum(1 for r in rs if r == 1) / draws, 3),
            "prob_top3": round(sum(1 for r in rs if r <= 3) / draws, 3),
            "score_p10": _pct(ss, 0.10),
            "score_median": _pct(ss, 0.50),
            "score_p90": _pct(ss, 0.90),
        })
    rows.sort(key=lambda r: (r["rank_median"], -r["prob_top1"], r["icp_id"]))
    return {
        "illustrative": True,
        "assumption": ("declared uncertainty band: each 0-10 factor score is shifted by an "
                       "independent integer in [-%d, +%d] (clipped to 0..10) per draw; "
                       "these are planning scores, not measured data" % (jitter, jitter)),
        "draws": draws, "jitter": jitter, "seed": int(seed),
        "rows": rows,
        "most_likely_top1": max(rows, key=lambda r: (r["prob_top1"], -r["base_rank"]))["icp_id"],
    }


def squads_needed(target_n: int, months: float, parallel_per_squad: float = 2.0,
                  squads_available: int = 12, cycle_days: Optional[int] = None,
                  win_rate: Optional[float] = None,
                  ramp_days: Optional[int] = None) -> Dict[str, Any]:
    """Inverse of ``time_to_contracts``: squads needed for ``target_n`` within ``months``."""
    d = pipe_mod.DEFAULTS
    cycle_days = d["cycle_days"] if cycle_days is None else cycle_days
    win_rate = d["win_rate"] if win_rate is None else win_rate
    ramp_days = d["ramp_days"] if ramp_days is None else ramp_days
    target_n = int(target_n)
    budget_days = float(months) * DAYS_PER_MONTH
    cycles_available = int(math.floor((budget_days - ramp_days) / cycle_days))
    out: Dict[str, Any] = {
        "illustrative": True,
        "target_n": target_n, "months": months, "budget_days": round(budget_days, 2),
        "parallel_per_squad": parallel_per_squad,
        "cycles_available": cycles_available,
        "squads_available": squads_available,
        "squads_required": None, "feasible": False,
    }
    if target_n <= 0:
        out.update({"squads_required": 0, "feasible": True})
        return out
    per_squad = cycles_available * parallel_per_squad * win_rate
    out["contracts_per_squad"] = round(per_squad, 3)
    if cycles_available <= 0 or per_squad <= 0:
        out["note"] = ("no full cycle fits in the deadline, or capacity is zero — "
                       "squads required is NOT MEASURABLE (None)")
        return out
    need = int(math.ceil(target_n / per_squad))
    out["squads_required"] = need
    out["feasible"] = need <= squads_available
    out["squads_shortfall"] = max(0, need - squads_available)
    return out


def capacity_plan(target_ns: Sequence[int] = (12, 25, 50),
                  month_options: Sequence[int] = (3, 6, 9, 12),
                  parallel_per_squad: float = 2.0,
                  squads_available: int = 12) -> Dict[str, Any]:
    """Squads needed for every (target, deadline) cell at a parallel setting (ILLUSTRATIVE)."""
    rows = []
    for months in month_options:
        for n in target_ns:
            row = squads_needed(n, months, parallel_per_squad=parallel_per_squad,
                                squads_available=squads_available)
            rows.append({"months": months, "target_n": n,
                         "cycles_available": row["cycles_available"],
                         "squads_required": row["squads_required"],
                         "feasible": row["feasible"],
                         "squads_shortfall": row.get("squads_shortfall")})
    return {"illustrative": True, "parallel_per_squad": parallel_per_squad,
            "squads_available": squads_available, "rows": rows,
            "note": ("squads_required is None where no full cycle fits or capacity is zero; "
                     "the model is the deterministic expectation of pipeline.time_to_contracts")}


def scenarios() -> Dict[str, Any]:
    """The growth projection under three declared assumption sets (ILLUSTRATIVE)."""
    d = growth_mod.DEFAULTS
    out = []
    for name, mult in _SCENARIO_DEFS:
        args = {
            "new_buyers_month": round(d["new_buyers_month"] * mult["new_buyers_month"], 2),
            "new_buyers_growth_monthly": round(
                d["new_buyers_growth_monthly"] * mult["new_buyers_growth_monthly"], 4),
            "panels_per_buyer": round(d["panels_per_buyer"] * mult["panels_per_buyer"], 2),
            "avg_price_usd": d["avg_price_usd"],
            "commission_rate": d["commission_rate"],
            "months": d["months"],
        }
        g = growth_mod.project(**args)
        out.append({
            "scenario": name,
            "new_buyers_month": args["new_buyers_month"],
            "new_buyers_growth_monthly": args["new_buyers_growth_monthly"],
            "panels_per_buyer": args["panels_per_buyer"],
            "buyers_end": g["buyers_end"],
            "units_end": g["units_end"],
            "net_proceeds_end_usd": g["net_proceeds_end_usd"],
            "net_month_last_usd": g["net_month_last_usd"],
            "cagr_annual": g["cagr_annual"],
            "first_sale_month": g["milestones"].get("first_sale_month"),
        })
    return {
        "illustrative": True,
        "definitions": ("declared before the run: conservative = 0.5x new buyers, 0 growth, "
                        "0.8x panels; base = growth.DEFAULTS; upside = 1.5x new buyers, "
                        "growth 0.06, 1.2x panels; price and commission unchanged"),
        "months": d["months"],
        "scenarios": out,
    }


def required_growth(target_net_usd: float, months: int = 36,
                    new_buyers_month: float = None, panels_per_buyer: float = None,
                    avg_price_usd: float = None, commission_rate: float = None,
                    lo: float = -0.5, hi: float = 1.0, iters: int = 80) -> Dict[str, Any]:
    """Monthly growth in new buyers needed for cumulative net proceeds to reach a target."""
    d = growth_mod.DEFAULTS
    kw = {
        "new_buyers_month": d["new_buyers_month"] if new_buyers_month is None else new_buyers_month,
        "panels_per_buyer": d["panels_per_buyer"] if panels_per_buyer is None else panels_per_buyer,
        "avg_price_usd": d["avg_price_usd"] if avg_price_usd is None else avg_price_usd,
        "commission_rate": d["commission_rate"] if commission_rate is None else commission_rate,
        "months": int(months),
    }

    def net(g: float) -> float:
        return growth_mod.project(new_buyers_growth_monthly=g, **kw)["net_proceeds_end_usd"]

    top = net(hi)
    out: Dict[str, Any] = {"illustrative": True, "target_usd": target_net_usd,
                           "months": int(months), "reachable": False, "growth_needed": None,
                           "net_at_hi": top}
    if net(lo) >= target_net_usd:
        out.update({"reachable": True, "growth_needed": lo,
                    "note": "target reached even at the declared lower bound"})
        return out
    if top < target_net_usd:
        out["note"] = ("target not reached even at hypothetical monthly growth %.2f — the "
                       "needed growth is above the declared search bound" % hi)
        return out
    a, b = lo, hi
    for _ in range(iters):
        mid = (a + b) / 2.0
        if net(mid) < target_net_usd:
            a = mid
        else:
            b = mid
    g = (a + b) / 2.0
    out.update({"reachable": True, "growth_needed": round(g, 4),
                "net_at_needed": net(g)})
    return out


def sensitivity() -> Dict[str, Any]:
    """One-at-a-time swing in month-36 cumulative net for declared parameter bands."""
    base = growth_mod.project()
    rows = []
    for param, low, high in _PERTURBATIONS:
        kw_low = {param: low}
        kw_high = {param: high}
        net_low = growth_mod.project(**kw_low)["net_proceeds_end_usd"]
        net_high = growth_mod.project(**kw_high)["net_proceeds_end_usd"]
        rows.append({"parameter": param, "low": low, "high": high,
                     "net_end_at_low_usd": net_low, "net_end_at_high_usd": net_high,
                     "swing_usd": round(abs(net_high - net_low), 2)})
    rows.sort(key=lambda r: -r["swing_usd"])
    for r in rows:
        r["share_of_max_swing"] = (round(r["swing_usd"] / rows[0]["swing_usd"], 3)
                                   if rows and rows[0]["swing_usd"] else None)
    return {"illustrative": True, "base_net_end_usd": base["net_proceeds_end_usd"],
            "rows": rows,
            "note": ("one-at-a-time over %d months; other assumptions held at growth.DEFAULTS; "
                     "bands are declared planning ranges, not confidence intervals"
                     % growth_mod.DEFAULTS["months"])}
