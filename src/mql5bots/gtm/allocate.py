"""Desk plan: split the 12 squads across the ICPs (ILLUSTRATIVE planning arithmetic only).

Ties the three GTM surfaces together: the ICP attraction index (who), the pipeline's
win rate / ramp / parallel setting (when), and the growth model's unit economics (how much).

Two declared apportionments of a fixed squad count across the 8 ICPs:

* ``attraction``  weight = the ICP's attraction score (0-100) -- who the ranking points at.
* ``value``       weight = attraction score / 100 x net proceeds per slot-day
                  (price anchor x (1 - commission) / the ICP's cycle days) -- the ranking
                  weighted by the money a slot-day returns.

Squads are apportioned by the largest-remainder (Hamilton) method: quota = squads x w / sum(w);
floor; remaining squads go to the largest fractional remainders (ties: larger weight, then id).

Expected contracts/month per ICP = squads x parallel_per_squad x win_rate x (30.44 / cycle_days);
expected net/month = contracts/month x price anchor x (1 - commission_rate); a first paid
contract cannot arrive before ramp_days + the ICP's cycle_days.

NOT a measured forecast: no pipeline exists, all inputs are the planning assumptions in
icp.py / pipeline.py / growth.py.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Sequence, Tuple

from . import growth as growth_mod
from . import pipeline as pipe_mod
from .icp import ICPS, attraction_index

DAYS_PER_MONTH = 30.44


def icp_economics() -> List[Dict[str, Any]]:
    """Per-ICP unit economics from the declared anchors (ILLUSTRATIVE)."""
    commission = growth_mod.DEFAULTS["commission_rate"]
    out = []
    for icp in ICPS:
        a = attraction_index(icp)
        price = float(icp["price_anchor_usd"])
        net = price * (1.0 - commission)
        cyc = float(icp["cycle_days_illustrative"])
        out.append({
            "icp_id": icp["id"],
            "attraction_score": a["score"], "tier": a["tier"],
            "price_anchor_usd": price,
            "net_per_sale_usd": round(net, 2),
            "cycle_days": cyc,
            "net_per_slot_day_usd": round(net / cyc, 2),
            "lead_product": a["top_product"],
        })
    out.sort(key=lambda r: (-r["net_per_slot_day_usd"], r["icp_id"]))
    return out


def apportion(weights: Dict[str, float], squads: int) -> Dict[str, int]:
    """Hamilton (largest-remainder) apportionment of ``squads`` across keys of ``weights``."""
    squads = int(squads)
    keys = [k for k in weights if weights[k] > 0]
    total = sum(weights[k] for k in keys)
    out = {k: 0 for k in weights}
    if squads <= 0 or total <= 0:
        return out
    quotas = {k: squads * weights[k] / total for k in keys}
    out.update({k: int(math.floor(quotas[k])) for k in keys})
    left = squads - sum(out.values())
    order = sorted(keys, key=lambda k: (-(quotas[k] - math.floor(quotas[k])), -weights[k], k))
    for k in order[:left]:
        out[k] += 1
    return out


def desk_plan(squads: int = 12, parallel_per_squad: float = 1.0) -> Dict[str, Any]:
    """The 12-squad desk plan: apportionment, expected contracts/month and net/month per ICP."""
    d = pipe_mod.DEFAULTS
    win = float(d["win_rate"])
    ramp = float(d["ramp_days"])
    econ = icp_economics()
    by_id = {r["icp_id"]: r for r in econ}

    w_attr = {r["icp_id"]: float(r["attraction_score"]) for r in econ}
    w_value = {r["icp_id"]: float(r["attraction_score"]) / 100.0 * float(r["net_per_slot_day_usd"])
               for r in econ}
    sq_attr = apportion(w_attr, squads)
    sq_value = apportion(w_value, squads)

    rows: List[Dict[str, Any]] = []
    for r in econ:
        cid = r["icp_id"]
        slots = sq_attr[cid] * parallel_per_squad
        contracts_m = slots * win * (DAYS_PER_MONTH / r["cycle_days"])
        rows.append({
            **r,
            "squads_attraction": sq_attr[cid],
            "squads_value": sq_value[cid],
            "share_attraction": round(sq_attr[cid] / squads, 4) if squads else 0.0,
            "expected_contracts_month_attraction": round(contracts_m, 2),
            "expected_net_month_attraction_usd": round(contracts_m * r["net_per_sale_usd"], 2),
            "first_win_days": int(round(ramp + r["cycle_days"])),
        })
    rows.sort(key=lambda r: (-r["squads_attraction"], -r["attraction_score"], r["icp_id"]))

    def _tot(sq: Dict[str, int]) -> Dict[str, Any]:
        contracts = 0.0
        net = 0.0
        for r in rows:
            m = sq[r["icp_id"]] * parallel_per_squad * win * (DAYS_PER_MONTH / r["cycle_days"])
            contracts += m
            net += m * r["net_per_sale_usd"]
        return {"contracts_month": round(contracts, 2), "net_month_usd": round(net, 2)}

    live = [r for r in rows if r["squads_attraction"] > 0]
    return {
        "illustrative": True,
        "squads": int(squads),
        "parallel_per_squad": parallel_per_squad,
        "win_rate": win,
        "ramp_days": ramp,
        "commission_rate": growth_mod.DEFAULTS["commission_rate"],
        "definitions": {
            "attraction": "weight = attraction score (0-100)",
            "value": "weight = attraction score / 100 x net per slot-day (price anchor x (1 - commission) / cycle days)",
            "apportionment": "largest remainder (Hamilton); ties by larger weight then id",
            "contracts_month": "squads x parallel_per_squad x win_rate x (30.44 / cycle_days)",
            "net_month_usd": "contracts/month x price anchor x (1 - commission_rate)",
            "first_win_days": "ramp_days + the ICP's cycle_days (a first paid contract cannot arrive sooner)",
        },
        "rows": rows,
        "totals_attraction": _tot(sq_attr),
        "totals_value": _tot(sq_value),
        "first_win_days_min": min(r["first_win_days"] for r in live) if live else None,
        "first_win_icp": (min(live, key=lambda r: (r["first_win_days"], r["icp_id"]))["icp_id"]
                          if live else None),
        "note": ("ILLUSTRATIVE - the weights, rates and cycles are planning assumptions, not a "
                 "measured forecast; no pipeline or buyers exist."),
    }
