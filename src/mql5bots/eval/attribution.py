"""Slippage / cost ATTRIBUTION against a DECLARED cost model.

This module attributes PnL to the cost components the caller DECLARES -- a spread
component and a commission component. It attributes DECLARED cost model components; it
never measures broker fills, and it makes no latency claim. A number produced here is a
statement about the declared cost model, not about any venue, queue position or wire.

The declared model is:   net = gross - spread - commission.

`reconciliation_delta` is  net - gross + spread_total + commission_total. When the caller's
declared net agrees with the declared components the delta is ~0; when it does not, the
gap is REPORTED as its true non-zero value -- it is never clamped to 0 and never swallowed.

A value of None means NOT MEASURED (for example, no trades were supplied). None is never
reported as 0.0, because a zero delta and an unmeasured delta are different facts.
"""
from __future__ import annotations
from collections.abc import Mapping
from typing import Any, Dict, List, Optional, Sequence, Tuple

# Entry forms accepted for `pnls`:
#   * a plain number            -> the trade's DECLARED GROSS pnl (net is derived)
#   * a mapping {"gross", "net"}-> both DECLARED (used to reconcile the cost components)
_TOTALS_NONE: Dict[str, Optional[float]] = {
    "gross": None,
    "spread_total": None,
    "commission_total": None,
    "net": None,
    "reconciliation_delta": None,
}


def _declared(entry: Any) -> Tuple[float, Optional[float]]:
    """Split one pnls entry into (declared gross, declared net or None)."""
    if isinstance(entry, Mapping):
        gross = float(entry["gross"])
        net = entry.get("net")
        return gross, (None if net is None else float(net))
    return float(entry), None


def _cost(costs: Sequence[float], index: int) -> Optional[float]:
    """Declared cost component for one trade, or None when it was not supplied."""
    if index >= len(costs):
        return None
    return float(costs[index])


def per_trade_attribution(pnls: Sequence[Any],
                          spread_costs: Sequence[float],
                          commission_costs: Sequence[float]) -> List[Dict[str, Optional[float]]]:
    """Per-trade attribution of PnL to the DECLARED spread and commission components.

    Attributes DECLARED cost model components -- never measured broker fills -- and makes
    no latency claim. Returns one dict per trade with keys gross, spread, commission, net
    and reconciliation_delta. An empty input yields an empty list.
    """
    rows: List[Dict[str, Optional[float]]] = []
    for i, entry in enumerate(pnls):
        gross, declared_net = _declared(entry)
        spread = _cost(spread_costs, i)
        commission = _cost(commission_costs, i)
        if declared_net is not None:
            net: Optional[float] = declared_net
        elif spread is not None and commission is not None:
            net = gross - spread - commission
        else:
            net = None
        if net is None or spread is None or commission is None:
            delta: Optional[float] = None
        else:
            delta = net - gross + spread + commission
        rows.append({
            "gross": gross,
            "spread": spread,
            "commission": commission,
            "net": net,
            "reconciliation_delta": delta,
        })
    return rows


def attribute(pnls: Sequence[Any],
              spread_costs: Sequence[float],
              commission_costs: Sequence[float]) -> Dict[str, Optional[float]]:
    """Attribute PnL to the DECLARED cost model and report the reconciliation gap.

    `pnls` entries are either a number (the trade's DECLARED GROSS pnl) or a mapping with
    a declared "gross" and (optionally) "net". `spread_costs` and `commission_costs` are
    the DECLARED cost components, one per trade.

    Returns gross, spread_total, commission_total, net and reconciliation_delta, where
    reconciliation_delta == net - gross + spread_total + commission_total. It is ~0 when
    the declared components reconcile with the declared net, and its true non-zero value
    when they do not -- a non-zero delta is reported, never swallowed.

    This attributes DECLARED cost model components, never measured broker fills, and makes
    no latency claim. Empty inputs return None-valued totals, not zeros.
    """
    if not pnls:
        return dict(_TOTALS_NONE)

    rows = per_trade_attribution(pnls, spread_costs, commission_costs)

    gross = sum(r["gross"] for r in rows if r["gross"] is not None)
    spread_total = sum(spread_costs) if spread_costs else None
    commission_total = sum(commission_costs) if commission_costs else None

    nets = [r["net"] for r in rows]
    net = None if any(n is None for n in nets) else sum(nets)  # type: ignore[arg-type]

    if net is None or spread_total is None or commission_total is None:
        delta = None
    else:
        delta = net - gross + spread_total + commission_total

    return {
        "gross": gross,
        "spread_total": spread_total,
        "commission_total": commission_total,
        "net": net,
        "reconciliation_delta": delta,
    }
