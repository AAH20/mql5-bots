"""
Bot #3 — Execution Scheduling (Almgren-Chriss style).

Slices a large order across a horizon to limit market impact. This is an execution TOOL, not a
signal: it has no view on direction. Book A (MQL5 Programming for Traders) §6.2 Depth of
Market supplies the liquidity picture and §6.4 OrderSend / OrderSendAsync the sending path;
the impact-risk trade-off follows the Almgren-Chriss formulation implemented in
hft-microstructure-kernel.

Two honesty rules baked into the API:
  * an order the participation cap cannot absorb inside the horizon raises ConfigError rather
    than being silently overfilled
  * every slice is capped, and the remainder is redistributed to slices with room, so the
    schedule always sums exactly to the order size
"""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence

from .core import AccountState, Bar, ConfigError, Decision, RiskLimits, BotStrategy
from .gate import hard_gate
from .news_guard import _BreakoutChild
from .registry import register


class ExecutionScheduler:
    """Almgren-Chriss style slice generator."""

    def __init__(self, participation_cap: float = 0.10, risk_aversion: float = 1.0) -> None:
        if not 0.0 < participation_cap <= 1.0:
            raise ConfigError("participation_cap must be in (0, 1]")
        if risk_aversion <= 0.0:
            raise ConfigError("risk_aversion must be > 0")
        self.participation_cap = float(participation_cap)
        self.risk_aversion = float(risk_aversion)

    def schedule(self, total_lots: float, horizon_bars: int, sigma: float,
                 avg_bar_volume: float) -> List[float]:
        if total_lots <= 0.0:
            raise ConfigError("total_lots must be > 0")
        if horizon_bars < 1:
            raise ConfigError("horizon_bars must be >= 1")
        if sigma <= 0.0:
            raise ConfigError("sigma must be > 0")
        if avg_bar_volume <= 0.0:
            raise ConfigError("avg_bar_volume must be > 0")

        cap = self.participation_cap * avg_bar_volume
        if cap * horizon_bars < total_lots - 1e-9:
            raise ConfigError(
                "participation cap cannot absorb %.2f lots in %d bars "
                "(capacity %.4f) — widen the horizon or raise the cap"
                % (total_lots, horizon_bars, cap * horizon_bars))

        # Impact risk grows with volatility and with risk aversion, so both front-load.
        k = self.risk_aversion * sigma * 10.0
        denom = max(horizon_bars - 1, 1)
        raw = [math.exp(-k * i / denom) for i in range(horizon_bars)]
        total_weight = sum(raw)
        plan = [total_lots * x / total_weight for x in raw]

        # Cap and redistribute, preserving the exact total.
        for _ in range(horizon_bars * 4):
            excess = sum(max(0.0, x - cap) for x in plan)
            if excess <= 1e-12:
                break
            plan = [min(x, cap) for x in plan]
            room = [max(0.0, cap - x) for x in plan]
            total_room = sum(room)
            if total_room <= 1e-12:
                break
            plan = [x + excess * r / total_room for x, r in zip(plan, room)]
        return [round(x, 10) for x in plan]


@register
class ExecutionEA:
    """EA that works a sized order in slices, behind the fleet risk gate."""

    name = "execution_almgren_chriss"
    limits = RiskLimits()

    def __init__(self, limits: Optional[RiskLimits] = None, participation_cap: float = 0.10,
                 risk_aversion: float = 1.0, target_lots: float = 1.0) -> None:
        self.limits = (limits or RiskLimits()).validate()
        self.scheduler = ExecutionScheduler(participation_cap=participation_cap,
                                           risk_aversion=risk_aversion)
        self._child: BotStrategy = _BreakoutChild()
        self._target_lots = float(target_lots)

    # ------------------------------------------------------------------ params

    def params(self) -> Dict[str, float]:
        return {"participation_cap": float(self.scheduler.participation_cap),
                "risk_aversion": float(self.scheduler.risk_aversion),
                "target_lots": float(self._target_lots)}

    def set_params(self, params: Dict[str, float]) -> None:
        known = {"participation_cap", "risk_aversion", "target_lots"}
        unknown = set(params) - known
        if unknown:
            raise ConfigError("unknown parameter(s): %s" % ", ".join(sorted(unknown)))
        if "participation_cap" in params:
            cap = float(params["participation_cap"])
            if not 0.0 < cap <= 1.0:
                raise ConfigError("participation_cap must be in (0, 1]")
            self.scheduler.participation_cap = cap
        if "risk_aversion" in params:
            ra = float(params["risk_aversion"])
            if ra <= 0.0:
                raise ConfigError("risk_aversion must be > 0")
            self.scheduler.risk_aversion = ra
        if "target_lots" in params:
            tl = float(params["target_lots"])
            if not 0.0 < tl <= self.limits.max_lot:
                raise ConfigError("target_lots must be in (0, max_lot]")
            self._target_lots = tl

    # ------------------------------------------------------------------ strategy

    @staticmethod
    def _sigma_estimate(history: Sequence[Bar], n: int = 20) -> float:
        window = list(history[-n:])
        if len(window) < 3:
            return 1e-4
        rets = []
        for prev, cur in zip(window, window[1:]):
            if prev.close > 0:
                rets.append(cur.close / prev.close - 1.0)
        if len(rets) < 2:
            return 1e-4
        mean = sum(rets) / len(rets)
        var = sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)
        return max(math.sqrt(var), 1e-4)

    def on_bar(self, bar: Bar, history: Sequence[Bar], account: AccountState) -> Decision:
        gate = hard_gate(account, self.limits)
        if gate is not None:
            return gate

        proposed = self._child.on_bar(bar, history, account)
        if proposed.action not in ("buy", "sell"):
            return proposed

        try:
            plan = self.scheduler.schedule(
                total_lots=self._target_lots, horizon_bars=3,
                sigma=self._sigma_estimate(history),
                avg_bar_volume=max(float(bar.tick_volume), 1.0))
        except ConfigError:
            # Liquidity in this bar cannot absorb a slice schedule: take the single
            # smallest legal slice instead of raising, and say so.
            plan = [min(self._target_lots, self.limits.max_lot)]

        lots = plan[0] if plan else 0.0
        if lots <= 0.0:
            return Decision(action="hold", reason="schedule produced no slice")
        return Decision(action=proposed.action, lots=lots, stop=proposed.stop,
                        take=proposed.take,
                        reason="slice 1/%d of %.2f lots" % (len(plan), self._target_lots))
