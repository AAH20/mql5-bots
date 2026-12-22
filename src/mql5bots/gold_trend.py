"""
Bot — GoldTrend. The Donchian breakout held FIXED across two different instruments.

WHY THIS BOT EXISTS — the measured question, not a hunch
  Twelve real-tick grid cells (EURUSD H1, 2019-2024, leverage 1:1) showed the fleet's Donchian
  breakout buying strength and selling weakness. The signature cell was 2020: **0 winners from
  23 trades** on a MEAN-REVERTING instrument (EURUSD). The sibling FadeExtreme answers one half
  of that result by INVERTING the signal. This module answers the other half by holding the
  SIGNAL fixed and changing the INSTRUMENT: the ordinary Donchian breakout, pointed at gold —
  a TRENDING asset — instead of an FX pair.

  The single measured question: was the 2020 result a property of the SIGNAL or of the
  INSTRUMENT? Run this and FadeExtreme over the same bars; the comparison is the experiment.

*** DO NOT "IMPROVE" THIS MODULE ***
  This is deliberately the UNFILTERED breakout. There is NO trend filter, NO confirmation gate,
  NO volatility-regime switch, NO time-of-day veto, and NO extra entry condition of any kind.
  Every one of those would change the signal under test and CONFOUND the experiment — the very
  thing this module exists to isolate. If you want a filtered breakout, write a different bot;
  leave this one clean. tests/test_gold_trend.py pins that the signal here is IDENTICAL to the
  fleet's reference breakout child, so an added filter fails a test, by design.

CONTRACT
  * A close ABOVE the highest high of the prior `lookback` bars  ->  BUY  (buy strength)
  * A close BELOW the lowest  low of the prior `lookback` bars  ->  SELL (sell weakness)
  * Anything inside the range, or an existing position,         ->  hold

  The stop sits `atr_mult` x ATR BEYOND the entry: BELOW a long, ABOVE a short, so the trade is
  wrong precisely when the breakout fails.

DISCIPLINE
  * The hard risk gate is consulted BEFORE any entry is proposed — no strategy bypasses it.
  * Sizing goes through `core.position_size`, the fleet's only sizing helper, CLAMPED to
    `limits.max_lot` so the strategy never proposes a size its own limits forbid.
  * Deterministic: no clock, no RNG. Same bars in, same decisions out.

BOOK-REF: this implements the Donchian channel breakout as described in MQL5 Programming for
          Traders, technical-indicator section (highest-high / lowest-low channel).
"""
from __future__ import annotations

from typing import Dict, Optional, Sequence

from .core import (AccountState, Bar, ConfigError, Decision, RiskLimits, position_size)
from .gate import hard_gate
from .registry import register

# Bounds are policy, not preference: a lookback of zero has no channel, and a non-positive
# atr_mult produces a stop at (or through) the entry, which is no stop at all.
_MIN_LOOKBACK = 5
_MAX_LOOKBACK = 200
_MIN_ATR_MULT = 0.1
_MAX_ATR_MULT = 10.0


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
class GoldTrend:
    """Unfiltered Donchian breakout: buy strength, sell weakness. The clean-experiment bot."""

    name = "gold_trend"
    limits = RiskLimits()

    def __init__(self, lookback: int = 20, atr_mult: float = 1.5,
                 limits: Optional[RiskLimits] = None) -> None:
        if not (_MIN_LOOKBACK <= int(lookback) <= _MAX_LOOKBACK):
            raise ConfigError("lookback must be in [%d, %d]" % (_MIN_LOOKBACK, _MAX_LOOKBACK))
        if not (_MIN_ATR_MULT <= float(atr_mult) <= _MAX_ATR_MULT):
            raise ConfigError("atr_mult must be in [%.2f, %.2f]" % (_MIN_ATR_MULT, _MAX_ATR_MULT))
        self._lookback = int(lookback)
        self._atr_mult = float(atr_mult)
        self.limits = (limits or RiskLimits()).validate()

    # ------------------------------------------------------------------ api

    def params(self) -> Dict[str, float]:
        return {"lookback": float(self._lookback),
                "atr_mult": float(self._atr_mult)}

    def set_params(self, params: Dict[str, float]) -> None:
        known = {"lookback", "atr_mult"}
        unknown = set(params) - known
        if unknown:
            raise ConfigError("unknown parameter(s): %s" % ", ".join(sorted(unknown)))
        for key, raw in params.items():
            value = float(raw)
            if key == "lookback":
                if not (_MIN_LOOKBACK <= int(value) <= _MAX_LOOKBACK):
                    raise ConfigError("lookback must be in [%d, %d]"
                                      % (_MIN_LOOKBACK, _MAX_LOOKBACK))
                self._lookback = int(value)
            else:
                if not (_MIN_ATR_MULT <= value <= _MAX_ATR_MULT):
                    raise ConfigError("atr_mult must be in [%.2f, %.2f]"
                                      % (_MIN_ATR_MULT, _MAX_ATR_MULT))
                self._atr_mult = value

    # ------------------------------------------------------------------ strategy

    def _lots(self, equity: float, stop_distance: float) -> float:
        """Risk-based size, CLAMPED to the fleet's own maximum.

        `position_size` answers "how much does the risk budget allow"; it knows nothing about
        `max_lot`. Proposing the raw result asks the caller to reject it, and the harness
        correctly counts that as a breach. A strategy must never propose a size its own
        declared limits forbid.
        """
        raw = position_size(equity, self.limits.max_risk_per_trade, stop_distance)
        return min(raw, float(self.limits.max_lot))

    def on_bar(self, bar: Bar, history: Sequence[Bar], account: AccountState) -> Decision:
        # THE HARD GATE FIRST — structurally, before any signal is even computed.
        gate = hard_gate(account, self.limits)
        if gate is not None:
            return gate

        if account.position_count() > 0:
            return Decision(action="hold", reason="already positioned")

        window = list(history[-self._lookback:])
        if len(window) < self._lookback:
            return Decision(action="hold", reason="warming up")

        atr = _atr(window, self._lookback)
        if atr <= 0.0:
            return Decision(action="hold", reason="no volatility estimate")

        stop_distance = self._atr_mult * atr
        if stop_distance <= 0.0:
            return Decision(action="hold", reason="zero stop distance")

        # THE UNFILTERED BREAKOUT — buy strength, sell weakness. No filter is applied here:
        # adding one would confound the signal-vs-instrument experiment this bot exists for.
        if bar.close > max(b.high for b in window):
            lots = self._lots(account.equity, stop_distance)
            if lots <= 0.0:
                return Decision(action="hold", reason="size rounds to zero")
            return Decision(action="buy", lots=lots, stop=bar.close - stop_distance,
                            reason="donchian breakout up")

        if bar.close < min(b.low for b in window):
            lots = self._lots(account.equity, stop_distance)
            if lots <= 0.0:
                return Decision(action="hold", reason="size rounds to zero")
            return Decision(action="sell", lots=lots, stop=bar.close + stop_distance,
                            reason="donchian breakout down")

        return Decision(action="hold", reason="no setup")
