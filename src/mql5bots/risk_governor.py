"""
Risk Governor — fleet bot #2. The risk OVERLAY that every other bot should be run behind.

Contract (see tests/test_risk_governor.py, written first):
  * never invents a signal — it takes a child strategy's proposed Decision and
    passes it, resizes it, or blocks it
  * blocks new entries on drawdown / daily-loss / position-count / no-stop
  * CLOSES an open position when the drawdown gate trips (blocking new entries alone
    still lets an open loser run through the limit)
  * sizes every entry by risk: lots = equity * risk_frac / stop_distance, capped by max_lot
  * counts every action, so the audit-trail bot (#4) can consume the counters

Provenance: the gate/close/resize structure follows the EA event model in
Book A (MQL5 Programming for Traders) §6.4 Creating Expert Advisors, and the risk
discipline in §6.3 Trading account information. Sizing follows §6.4's position-sizing
pattern, implemented risk-first rather than lot-first.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Sequence

from .core import (AccountState, Bar, BotStrategy, ConfigError, Decision, Position,
                   RiskLimits, position_size)
from .registry import register

_COUNTERS = ("accepted", "resized", "blocked_drawdown", "blocked_daily_loss",
             "blocked_max_positions", "blocked_no_stop", "blocked_zero_size", "closed")


class _BreakoutChild:
    """Deterministic built-in signal used when no child strategy is injected.

    Donchian-style breakout on the last `lookback` bars, ATR-scaled stop. Pure function of
    the bar history — no clock, no RNG, so the whole governor stays reproducible.
    """

    name = "breakout_child"

    def __init__(self, lookback: int = 20, atr_mult: float = 1.5) -> None:
        self.lookback = int(lookback)
        self.atr_mult = float(atr_mult)

    @staticmethod
    def _atr(history: Sequence[Bar], n: int) -> float:
        window = list(history[-n:])
        if not window:
            return 0.0
        total = 0.0
        prev_close = window[0].open
        for b in window:
            tr = max(b.high - b.low, abs(b.high - prev_close), abs(b.low - prev_close))
            total += tr
            prev_close = b.close
        return total / len(window)

    def on_bar(self, bar: Bar, history: Sequence[Bar], account: AccountState) -> Decision:
        if len(history) < self.lookback + 1:
            return Decision(action="hold", reason="warming up")
        window = list(history[-self.lookback:])
        high_n = max(b.high for b in window)
        low_n = min(b.low for b in window)
        atr = self._atr(window, self.lookback)
        if atr <= 0.0:
            return Decision(action="hold", reason="no volatility estimate")

        holding = account.position_count() > 0
        if not holding and bar.close > high_n:
            stop = bar.close - self.atr_mult * atr
            return Decision(action="buy", lots=1.0, stop=stop,
                            take=bar.close + 2.0 * self.atr_mult * atr,
                            reason="breakout up")
        if not holding and bar.close < low_n:
            stop = bar.close + self.atr_mult * atr
            return Decision(action="sell", lots=1.0, stop=stop,
                            take=bar.close - 2.0 * self.atr_mult * atr,
                            reason="breakout down")
        return Decision(action="hold", reason="no setup")


@register
class RiskGovernor:
    """Risk overlay / standalone breakout strategy with hard limits."""

    name = "risk_governor"
    limits = RiskLimits()

    def __init__(self, child: Optional[BotStrategy] = None,
                 limits: Optional[RiskLimits] = None) -> None:
        self.limits = (limits or RiskLimits()).validate()
        self._child = child
        self._counters: Dict[str, int] = {k: 0 for k in _COUNTERS}
        # Search space for the evolution harness. risk_frac may never exceed the hard limit.
        self._risk_frac = self.limits.max_risk_per_trade
        self._lookback = 20.0
        self._atr_mult = 1.5

    # ---------------------------------------------------------------- params

    def params(self) -> Dict[str, float]:
        return {"risk_frac": float(self._risk_frac),
                "lookback": float(self._lookback),
                "atr_mult": float(self._atr_mult)}

    def set_params(self, params: Dict[str, float]) -> None:
        known = {"risk_frac", "lookback", "atr_mult"}
        unknown = set(params) - known
        if unknown:
            raise ConfigError("unknown parameter(s): %s" % ", ".join(sorted(unknown)))
        if "risk_frac" in params:
            rf = float(params["risk_frac"])
            if not 0.0 < rf <= self.limits.max_risk_per_trade:
                raise ConfigError("risk_frac %.4f outside (0, %.4f]"
                                  % (rf, self.limits.max_risk_per_trade))
            self._risk_frac = rf
        if "lookback" in params:
            lb = float(params["lookback"])
            if not 2.0 <= lb <= 200.0:
                raise ConfigError("lookback must be in [2, 200]")
            self._lookback = lb
        if "atr_mult" in params:
            am = float(params["atr_mult"])
            if not 0.1 <= am <= 10.0:
                raise ConfigError("atr_mult must be in [0.1, 10]")
            self._atr_mult = am

    # ---------------------------------------------------------------- stats

    def stats(self) -> Dict[str, int]:
        """Counters for the audit trail. Every key is always present."""
        return dict(self._counters)

    def _count(self, key: str) -> None:
        self._counters[key] = self._counters.get(key, 0) + 1

    # ---------------------------------------------------------------- gating

    def _child_decision(self, bar: Bar, history: Sequence[Bar],
                        account: AccountState) -> Decision:
        if self._child is not None:
            return self._child.on_bar(bar, history, account)
        return _BreakoutChild(int(self._lookback), self._atr_mult).on_bar(bar, history, account)

    def on_bar(self, bar: Bar, history: Sequence[Bar], account: AccountState) -> Decision:
        proposed = self._child_decision(bar, history, account)
        holding = account.position_count() > 0

        # 1. drawdown gate — blocks new entries AND flattens an open position, because
        #    blocking entries alone still lets an open loser travel past the limit.
        if account.drawdown >= self.limits.max_drawdown:
            if holding:
                self._count("closed")
                return Decision(action="close", reason="drawdown limit %.2f breached"
                                % self.limits.max_drawdown)
            self._count("blocked_drawdown")
            return Decision(action="hold", reason="drawdown limit %.2f breached"
                            % self.limits.max_drawdown)

        # 2. daily loss gate
        if account.daily_loss >= self.limits.max_daily_loss:
            if holding:
                self._count("closed")
                return Decision(action="close", reason="daily loss limit %.2f breached"
                                % self.limits.max_daily_loss)
            self._count("blocked_daily_loss")
            return Decision(action="hold", reason="daily loss limit %.2f breached"
                            % self.limits.max_daily_loss)

        if proposed.action not in ("buy", "sell"):
            return proposed                       # hold/close pass through untouched

        # 3. position-count gate
        if account.position_count() >= self.limits.max_positions:
            self._count("blocked_max_positions")
            return Decision(action="hold", reason="position limit %d reached"
                            % self.limits.max_positions)

        # 4. stop-always gate — a naked entry becomes a hold, never a naked fill
        if proposed.stop is None:
            self._count("blocked_no_stop")
            return Decision(action="hold", reason="entry without stop rejected")

        # 5. risk-based resize
        stop_distance = abs(bar.close - proposed.stop)
        try:
            lots = position_size(account.equity, self._risk_frac, stop_distance)
        except ConfigError:
            self._count("blocked_zero_size")
            return Decision(action="hold", reason="zero stop distance")
        lots = min(lots, self.limits.max_lot)
        if lots <= 0.0:
            self._count("blocked_zero_size")
            return Decision(action="hold", reason="risk budget sizes to zero lots")

        if abs(lots - proposed.lots) > 1e-9:
            self._count("resized")
        self._count("accepted")
        return Decision(action=proposed.action, lots=lots, stop=proposed.stop,
                        take=proposed.take,
                        reason="%s | risk %.4f -> %.2f lots"
                               % (proposed.reason, self._risk_frac, lots),
                        book_ref=proposed.book_ref)
