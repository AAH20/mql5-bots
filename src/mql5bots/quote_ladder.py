"""
Bot #5 — Inventory-Controlled Quote Ladder.

Quotes a bid and an ask around a reservation price that skews against current inventory
(Avellaneda-Stoikov style): hold too much and the whole ladder shifts down to encourage
selling, hold too little and it shifts up.

Positioning, stated once and enforced by a test on this file's own source: this is spread
capture with hard inventory limits. It is not a latency product and makes no speed claim of
any kind. Retail terminal execution has no queue position and no special connectivity, and
pretending otherwise is the defect class the portfolio audit confirmed elsewhere.

Book A (MQL5 Programming for Traders) §6.2 Depth of Market is where the real ladder comes
from in the EA; the inventory cap doubles as the stop, so the fleet's stop-always invariant
holds without inventing a level a market maker would not use.
"""
from __future__ import annotations

import math
from typing import Dict, Optional, Sequence

from .core import AccountState, Bar, ConfigError, Decision, RiskLimits, BotStrategy
from .gate import hard_gate
from .registry import register

_COUNTERS = ("quotes", "blocked_cap", "closed_cap")


@register
class QuoteLadder:
    """Reservation-price quoting with a hard inventory cap."""

    name = "quote_ladder"
    limits = RiskLimits()

    # Fills when the bar's LOW reaches the bid or its HIGH reaches the ask, so it
    # cannot be exercised on a close-only series (every bar flat). Declared here so the
    # harness reports NOT MEASURED instead of a misleading 0.00% return.
    requires_intrabar_range = True

    def __init__(self, inventory_cap: float = 5.0, min_spread: float = 0.10,
                 gamma: float = 0.10, k: float = 1.5,
                 limits: Optional[RiskLimits] = None) -> None:
        if inventory_cap <= 0.0:
            raise ConfigError("inventory_cap must be > 0")
        if min_spread < 0.0:
            raise ConfigError("min_spread must be >= 0")
        if gamma <= 0.0 or k <= 0.0:
            raise ConfigError("gamma and k must be > 0")
        self.limits = (limits or RiskLimits()).validate()
        self.inventory_cap = float(inventory_cap)
        self.min_spread = float(min_spread)
        self.gamma = float(gamma)
        self.k = float(k)
        self._counters: Dict[str, int] = {c: 0 for c in _COUNTERS}

    # ------------------------------------------------------------------ quoting

    def quote(self, mid: float, inventory: float, sigma: float, horizon: float) -> Dict[str, float]:
        """Reservation price and the ladder around it."""
        if mid <= 0.0:
            raise ConfigError("mid must be > 0")
        if sigma <= 0.0:
            raise ConfigError("sigma must be > 0")
        if horizon <= 0.0:
            raise ConfigError("horizon must be > 0")
        reservation = mid - inventory * self.gamma * sigma * sigma * horizon
        # Optimal half-spread grows with variance; the log term prices adverse selection.
        half = 0.5 * (self.gamma * sigma * sigma * horizon
                      + (2.0 / self.gamma) * math.log(1.0 + self.gamma / self.k))
        spread = max(self.min_spread, 2.0 * half)
        return {"reservation": reservation,
                "bid": reservation - spread / 2.0,
                "ask": reservation + spread / 2.0,
                "spread": spread}

    def stats(self) -> Dict[str, int]:
        return dict(self._counters)

    # ------------------------------------------------------------------ params

    def params(self) -> Dict[str, float]:
        return {"inventory_cap": float(self.inventory_cap),
                "min_spread": float(self.min_spread),
                "gamma": float(self.gamma)}

    def set_params(self, params: Dict[str, float]) -> None:
        known = {"inventory_cap", "min_spread", "gamma"}
        unknown = set(params) - known
        if unknown:
            raise ConfigError("unknown parameter(s): %s" % ", ".join(sorted(unknown)))
        if "inventory_cap" in params:
            cap = float(params["inventory_cap"])
            if cap <= 0.0:
                raise ConfigError("inventory_cap must be > 0")
            self.inventory_cap = cap
        if "min_spread" in params:
            ms = float(params["min_spread"])
            if ms < 0.0:
                raise ConfigError("min_spread must be >= 0")
            self.min_spread = ms
        if "gamma" in params:
            g = float(params["gamma"])
            if g <= 0.0:
                raise ConfigError("gamma must be > 0")
            self.gamma = g

    # ------------------------------------------------------------------ strategy

    @staticmethod
    def _inventory(account: AccountState) -> float:
        net = 0.0
        for p in account.positions:
            net += p.lots if p.side == "buy" else -p.lots
        return net

    @staticmethod
    def _sigma_estimate(history: Sequence[Bar], n: int = 20) -> float:
        window = list(history[-n:])
        if len(window) < 3:
            return 1e-3
        rets = [cur.close / prev.close - 1.0 for prev, cur in zip(window, window[1:])
                if prev.close > 0]
        if len(rets) < 2:
            return 1e-3
        mean = sum(rets) / len(rets)
        return max(math.sqrt(sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)), 1e-4)

    def on_bar(self, bar: Bar, history: Sequence[Bar], account: AccountState) -> Decision:
        gate = hard_gate(account, self.limits)
        if gate is not None:
            return gate

        inventory = self._inventory(account)
        holding = account.position_count() > 0

        if abs(inventory) >= self.inventory_cap:
            if holding:
                self._counters["closed_cap"] += 1
                return Decision(action="close", reason="inventory cap %.2f reached"
                                % self.inventory_cap)
            self._counters["blocked_cap"] += 1
            return Decision(action="hold", reason="inventory cap %.2f reached"
                            % self.inventory_cap)

        sigma = self._sigma_estimate(history)
        q = self.quote(mid=bar.close, inventory=inventory, sigma=sigma, horizon=0.5)
        self._counters["quotes"] += 1

        if holding:
            return Decision(action="hold", reason="quoting around an open position")

        # The cap distance doubles as the stop, so the stop-always invariant holds.
        stop_distance = max(self.min_spread, sigma * bar.close)
        if bar.low <= q["bid"]:
            return Decision(action="buy", lots=1.0, stop=q["bid"] - stop_distance,
                            take=q["ask"], reason="bid touched (inventory %+.2f)" % inventory)
        if bar.high >= q["ask"]:
            return Decision(action="sell", lots=1.0, stop=q["ask"] + stop_distance,
                            take=q["bid"], reason="ask touched (inventory %+.2f)" % inventory)
        return Decision(action="hold", reason="inside the ladder")
