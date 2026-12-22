"""Growth-rate model: monthly buyers, units and net proceeds with portfolio attach.

ILLUSTRATIVE ONLY — parameters are planning assumptions, not verified buyers,
pricing or proceeds. Deterministic month-by-month compounding.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

DEFAULTS: Dict[str, Any] = {
    "new_buyers_month": 8.0,            # illustrative
    "new_buyers_growth_monthly": 0.03,  # month-on-month growth in new buyers
    "panels_per_buyer": 1.25,           # average units per buyer (portfolio attach)
    "avg_price_usd": 56.5,              # unweighted mean of 39 / 49 / 59 / 79
    "commission_rate": 0.20,            # Rules of Using the Market Service, VII.4
    "months": 36,
}


def project(new_buyers_month: float = 8.0, new_buyers_growth_monthly: float = 0.03,
            panels_per_buyer: float = 1.25, avg_price_usd: float = 56.5,
            commission_rate: float = 0.20, months: int = 36) -> Dict[str, Any]:
    """Project buyers, units and net proceeds month by month (illustrative)."""
    buyers = 0.0
    units_cum = 0.0
    net_cum = 0.0
    rows: List[Dict[str, Any]] = []
    first_sale_month: Optional[int] = None

    for m in range(1, int(months) + 1):
        new_buyers = new_buyers_month * (1 + new_buyers_growth_monthly) ** (m - 1)
        units = new_buyers * panels_per_buyer
        gross = units * avg_price_usd
        net = gross * (1 - commission_rate)
        buyers += new_buyers
        units_cum += units
        net_cum += net
        if first_sale_month is None and units > 0:
            first_sale_month = m
        rows.append({"month": m, "new_buyers": round(new_buyers, 2), "units": round(units, 2),
                     "gross_usd": round(gross, 2), "net_usd": round(net, 2),
                     "cumulative_net_usd": round(net_cum, 2)})

    end = rows[-1] if rows else {"new_buyers": 0.0, "net_usd": 0.0}
    monthly_growth = None
    cagr = None
    if len(rows) > 1 and rows[-2]["net_usd"] > 0:
        monthly_growth = round(rows[-1]["net_usd"] / rows[-2]["net_usd"] - 1, 4)
    if len(rows) >= 12 and rows[0]["net_usd"] > 0:
        years = (len(rows) - 1) / 12.0
        cagr = round((rows[-1]["net_usd"] / rows[0]["net_usd"]) ** (1 / years) - 1, 4)

    milestones: Dict[str, Any] = {"first_sale_month": first_sale_month}
    for target in (1000, 5000, 10000):
        hit = next((r["month"] for r in rows if r["net_usd"] >= target), None)
        milestones["net_%dk_usd_month" % (target // 1000)] = hit

    return {
        "illustrative": True,
        "disclaimer": "Illustrative planning model — NOT verified buyers, pricing or proceeds.",
        "assumptions": {
            "new_buyers_month": new_buyers_month,
            "new_buyers_growth_monthly": new_buyers_growth_monthly,
            "panels_per_buyer": panels_per_buyer,
            "avg_price_usd": avg_price_usd,
            "commission_rate": commission_rate,
            "months": months,
        },
        "buyers_end": round(buyers, 2),
        "units_end": round(units_cum, 2),
        "net_proceeds_end_usd": round(net_cum, 2),
        "net_month_last_usd": end["net_usd"],
        "monthly_growth_last": monthly_growth,
        "cagr_annual": cagr,
        "milestones": milestones,
        "trajectory": rows,
    }
