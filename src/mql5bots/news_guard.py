"""
Bot #6 — News/Calendar Guard.

A veto layer: wraps a child strategy and blocks entries inside a window around scheduled
events. Book A (MQL5 Programming for Traders) §7.3 Economic calendar is the data source in
the EA; §7.5 network functions is how the calendar reaches the terminal.

Two deliberate design choices:
  * the clock is INJECTED. A strategy that reads the system clock cannot be tested and cannot
    be reproduced; the default clock is frozen at 0 rather than now().
  * a missing calendar FAILS CLOSED — it blocks and counts. Failing open is the dangerous
    default: it would silently trade straight into an event.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

from .core import (AccountState, Bar, ConfigError, Decision, RiskLimits, BotStrategy)
from .gate import hard_gate
from .registry import register

_COUNTERS = ("allowed", "blocked_news", "blocked_no_calendar")


class _BreakoutChild:
    """Deterministic fallback signal when no child strategy is injected."""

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
            total += max(b.high - b.low, abs(b.high - prev_close), abs(b.low - prev_close))
            prev_close = b.close
        return total / len(window)

    def on_bar(self, bar: Bar, history: Sequence[Bar], account: AccountState) -> Decision:
        if len(history) < self.lookback + 1:
            return Decision(action="hold", reason="warming up")
        window = list(history[-self.lookback:])
        atr = self._atr(window, self.lookback)
        if atr <= 0.0:
            return Decision(action="hold", reason="no volatility estimate")
        if account.position_count() > 0:
            return Decision(action="hold", reason="already positioned")
        if bar.close > max(b.high for b in window):
            return Decision(action="buy", lots=1.0, stop=bar.close - self.atr_mult * atr,
                            reason="breakout up")
        if bar.close < min(b.low for b in window):
            return Decision(action="sell", lots=1.0, stop=bar.close + self.atr_mult * atr,
                            reason="breakout down")
        return Decision(action="hold", reason="no setup")


@register
class NewsGuard:
    """Blocks entries around scheduled events. Fails closed when the calendar is missing."""

    name = "news_guard"
    limits = RiskLimits()

    def __init__(self, child: Optional[BotStrategy] = None,
                 events: Optional[List[Tuple[int, str]]] = None,
                 window_before_min: float = 30.0, window_after_min: float = 15.0,
                 clock=None, limits: Optional[RiskLimits] = None) -> None:
        if window_before_min < 0.0 or window_after_min < 0.0:
            raise ConfigError("event windows must be >= 0 minutes")
        self.limits = (limits or RiskLimits()).validate()
        self._child = child or _BreakoutChild()
        self._events = events
        self._before = float(window_before_min)
        self._after = float(window_after_min)
        # Injected clock only. Default is a frozen constant, never the system clock.
        self._clock = clock or (lambda: 0.0)
        self._counters: Dict[str, int] = {k: 0 for k in _COUNTERS}

    # ------------------------------------------------------------------ api

    def stats(self) -> Dict[str, int]:
        return dict(self._counters)

    def _count(self, key: str) -> None:
        self._counters[key] = self._counters.get(key, 0) + 1

    def params(self) -> Dict[str, float]:
        return {"window_before_min": float(self._before),
                "window_after_min": float(self._after)}

    def set_params(self, params: Dict[str, float]) -> None:
        known = {"window_before_min", "window_after_min"}
        unknown = set(params) - known
        if unknown:
            raise ConfigError("unknown parameter(s): %s" % ", ".join(sorted(unknown)))
        for key in known & set(params):
            value = float(params[key])
            if value < 0.0 or value > 1440.0:
                raise ConfigError("%s must be in [0, 1440] minutes" % key)
            if key == "window_before_min":
                self._before = value
            else:
                self._after = value

    def in_event_window(self, now: Optional[float] = None) -> bool:
        """True when `now` (default: the injected clock) is inside any event window."""
        moment = float(self._clock() if now is None else now)
        for ts, _name in (self._events or []):
            if (ts - self._before * 60.0) <= moment <= (ts + self._after * 60.0):
                return True
        return False

    # ------------------------------------------------------------------ strategy

    def on_bar(self, bar: Bar, history: Sequence[Bar], account: AccountState) -> Decision:
        gate = hard_gate(account, self.limits)
        if gate is not None:
            return gate

        proposed = self._child.on_bar(bar, history, account)
        if proposed.action not in ("buy", "sell"):
            return proposed

        if self._events is None:
            self._count("blocked_no_calendar")
            return Decision(action="hold",
                            reason="no calendar data available — failing closed")

        if self.in_event_window():
            self._count("blocked_news")
            return Decision(action="hold", reason="news window active")

        self._count("allowed")
        return proposed
