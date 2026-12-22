"""
Bot #1 — FadeExtreme. The deliberate inverse of the measured loser.

WHY THIS BOT EXISTS — the measurement, not a hunch
  Twelve real-tick grid cells (EURUSD H1, 2019-2024, leverage 1:1) showed the fleet's Donchian
  breakout buying strength and selling weakness on a MEAN-REVERTING instrument. The signature
  cell was 2020: **0 winners from 23 trades** (p ~ 1.2e-7 if entries were random). Across the
  whole grid the family was net negative (-1,863.10 over 12 cells) with every profitable year
  earning 100% of its gross profit from a single trade.

  The breakout was not mis-tuned; it was pointing the wrong way. FadeExtreme points it the
  other way: it SELLS strength and BUYS weakness.

CONTRACT
  * A close above  mean + sigma*stddev of the last `lookback` closes  ->  SELL
  * A close below  mean - sigma*stddev of the last `lookback` closes  ->  BUY
  * Anything inside the bands, or an existing position,               ->  hold

  The stop sits `atr_mult` x ATR BEYOND the entry, i.e. on the far side of the extreme being
  faded, so the trade is wrong precisely when the fade fails.

DISCIPLINE
  * The hard risk gate is consulted BEFORE any entry is proposed — no strategy may bypass it.
  * Sizing goes through `core.position_size`, the fleet's only sizing helper.
  * Deterministic: no clock, no RNG. Same bars in, same decisions out.
  * No naked entries: every buy/sell carries a stop.

BOOK-REF: this implements mean reversion as described in MQL5 Programming for Traders,
          technical-indicator section (Bollinger-style bands around a moving mean).
"""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence

from .core import (AccountState, Bar, ConfigError, Decision, RiskLimits, position_size)
from .gate import hard_gate
from .registry import register

# Bounds are policy, not preference: a zero lookback has no mean, and a zero sigma produces a
# zero-width band that fires on every tick.
_MIN_LOOKBACK = 5
_MAX_LOOKBACK = 200
_MIN_SIGMA = 0.25
_MAX_SIGMA = 4.0


def _mean_std(values: Sequence[float]) -> tuple:
    """Population mean and standard deviation. Returns (0.0, 0.0) for an empty series."""
    n = len(values)
    if n == 0:
        return 0.0, 0.0
    mean = sum(values) / n
    var = sum((v - mean) ** 2 for v in values) / n
    return mean, math.sqrt(var)


def _atr(history: Sequence[Bar], n: int) -> float:
    """Average true range over the last `n` bars. 0.0 when there is not enough history."""
    window = list(history[-n:])
    if not window:
        return 0.0
    total = 0.0
    prev_close = window[0].open
    for b in window:
        total += max(b.high - b.low, abs(b.high - prev_close), abs(b.low - prev_close))
        prev_close = b.close
    return total / len(window)


@register
class FadeExtreme:
    """Mean-reversion: fade closes beyond a Bollinger-style band. The breakout's inverse."""

    name = "fade_extreme"
    limits = RiskLimits()

    def __init__(self, lookback: int = 20, sigma: float = 2.5, atr_mult: float = 1.5,
                 exit_at_mean: bool = True, limits: Optional[RiskLimits] = None) -> None:
        if not (_MIN_LOOKBACK <= int(lookback) <= _MAX_LOOKBACK):
            raise ConfigError("lookback must be in [%d, %d]" % (_MIN_LOOKBACK, _MAX_LOOKBACK))
        if not (_MIN_SIGMA <= float(sigma) <= _MAX_SIGMA):
            raise ConfigError("sigma must be in [%.2f, %.2f]" % (_MIN_SIGMA, _MAX_SIGMA))
        if float(atr_mult) <= 0.0:
            raise ConfigError("atr_mult must be > 0")
        self._lookback = int(lookback)
        self._sigma = float(sigma)
        self._atr_mult = float(atr_mult)
        self._exit_at_mean = bool(exit_at_mean)
        self.limits = (limits or RiskLimits()).validate()

    # ------------------------------------------------------------------ api

    def params(self) -> Dict[str, float]:
        return {"lookback": float(self._lookback),
                "sigma": float(self._sigma),
                "atr_mult": float(self._atr_mult)}

    def set_params(self, params: Dict[str, float]) -> None:
        known = {"lookback", "sigma", "atr_mult"}
        unknown = set(params) - known
        if unknown:
            raise ConfigError("unknown parameter(s): %s" % ", ".join(sorted(unknown)))
        for key, raw in params.items():
            value = float(raw)
            if key == "lookback":
                if not (_MIN_LOOKBACK <= int(value) <= _MAX_LOOKBACK):
                    raise ConfigError("lookback must be in [%d, %d]" % (_MIN_LOOKBACK, _MAX_LOOKBACK))
                self._lookback = int(value)
            elif key == "sigma":
                if not (_MIN_SIGMA <= value <= _MAX_SIGMA):
                    raise ConfigError("sigma must be in [%.2f, %.2f]" % (_MIN_SIGMA, _MAX_SIGMA))
                self._sigma = value
            else:
                if value <= 0.0:
                    raise ConfigError("atr_mult must be > 0")
                self._atr_mult = value

    def bands(self, history: Sequence[Bar]) -> Optional[tuple]:
        """(mean, lower, upper) over the last `lookback` closes, or None while warming up."""
        closes: List[float] = [b.close for b in history[-self._lookback:]]
        if len(closes) < self._lookback:
            return None
        mean, sd = _mean_std(closes)
        width = self._sigma * sd
        return mean, mean - width, mean + width

    # ------------------------------------------------------------------ strategy

    def _lots(self, equity: float, stop_distance: float) -> float:
        """Risk-based size, CLAMPED to the fleet's own maximum.

        `position_size` answers "how much does the risk budget allow"; it knows nothing about
        `max_lot`. Proposing the raw result asks the caller to reject it, and the harness
        correctly counts that as a breach. A strategy must never propose a size its own
        declared limits forbid — the same defect class as sizing past available margin.
        """
        raw = position_size(equity, self.limits.max_risk_per_trade, stop_distance)
        return min(raw, float(self.limits.max_lot))

    def on_bar(self, bar: Bar, history: Sequence[Bar], account: AccountState) -> Decision:
        gate = hard_gate(account, self.limits)
        if gate is not None:
            return gate

        if account.position_count() > 0:
            return Decision(action="hold", reason="already positioned")

        band = self.bands(history)
        if band is None:
            return Decision(action="hold", reason="warming up")
        mean, lower, upper = band

        atr = _atr(history, self._lookback)
        if atr <= 0.0:
            return Decision(action="hold", reason="no volatility estimate")

        stop_distance = self._atr_mult * atr
        if stop_distance <= 0.0:
            return Decision(action="hold", reason="zero stop distance")

        # The inverse of the breakout: strength is SOLD, weakness is BOUGHT.
        if bar.close > upper:
            lots = self._lots(account.equity, stop_distance)
            if lots <= 0.0:
                return Decision(action="hold", reason="size rounds to zero")
            take = mean if self._exit_at_mean else None
            return Decision(action="sell", lots=lots, stop=bar.close + stop_distance,
                            take=take, reason="fade upside extreme")

        if bar.close < lower:
            lots = self._lots(account.equity, stop_distance)
            if lots <= 0.0:
                return Decision(action="hold", reason="size rounds to zero")
            take = mean if self._exit_at_mean else None
            return Decision(action="buy", lots=lots, stop=bar.close - stop_distance,
                            take=take, reason="fade downside extreme")

        return Decision(action="hold", reason="no setup")
