"""
Bot — VolExpansion. Trade the VOLATILITY REGIME, not the price level.

WHY THIS BOT EXISTS — a different question from every breakout in the fleet
  A Donchian breakout asks "is price at an extreme?". FadeExtreme asks the same question and
  answers it the other way. VolExpansion asks a QUESTION THAT HAS NO PRICE IN IT:

      "Is the instrument's volatility expanding beyond its own recent norm?"

  It never looks at where price sits in its range. That is the point: it is designed to be
  UNCORRELATED WITH A PRICE-EXTREME BREAKOUT BY CONSTRUCTION. A bar can be a price extreme with
  flat ATR (a slow drift reaching a new level), or a volatility expansion with no price extreme
  (a violent bar back inside the range). The trigger here is a VOLATILITY STATISTIC — the ratio
  of current ATR to its own trailing median — so it is silent in the first case and fires in the
  second, which a price-extreme rule can only get right by accident.

CONTRACT
  * baseline = median of ATR(lookback) over a ROLLING trailing window of `vol_window` bars
    (recomputed from the most recent bars on every call — never a global constant).
  * EXPANSION TRIGGER: current ATR(lookback) > vol_gate_mult * baseline.
  * If the trigger fires, take the direction of the last CLOSED bar's BODY:
        body up (close > open)  ->  BUY
        body down (close < open) ->  SELL
    Anything else, an open position, or insufficient history  ->  hold.
  * The stop sits `atr_mult` x ATR on the far side of the entry (below a long, above a short).

DISCIPLINE
  * The hard risk gate is consulted BEFORE any entry is proposed — no strategy may bypass it.
  * Sizing goes through `core.position_size`, then CLAMPED to `self.limits.max_lot`: at a small
    ATR the raw risk-based size is tens of lots, and proposing it would breach the fleet's own
    declared limit.
  * Deterministic: no clock, no RNG, no I/O. Same bars in, same decisions out.
  * No naked entries: every buy/sell carries a stop.
  * Only the last CLOSED bar is read; the forming bar is never touched.

BOOK-REF: ATR as the standard volatility measure follows MQL5 Programming for Traders,
          technical-indicator section (Average True Range / volatility).
"""
from __future__ import annotations

from typing import Dict, List, Optional, Sequence

from .core import (AccountState, Bar, ConfigError, Decision, RiskLimits, position_size)
from .gate import hard_gate
from .registry import register

# Bounds are policy, not preference: a zero lookback has no ATR, and a zero-width volatility
# window has no distribution to take a median of.
_MIN_LOOKBACK = 5
_MAX_LOOKBACK = 200
_MIN_VOL_WINDOW = 5
_MAX_VOL_WINDOW = 500
_MIN_GATE = 0.1
_MAX_GATE = 10.0
_MIN_ATR_MULT = 0.05
_MAX_ATR_MULT = 20.0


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


def _median(values: Sequence[float]) -> float:
    """Median of a sequence. 0.0 for an empty series (there is no central tendency)."""
    n = len(values)
    if n == 0:
        return 0.0
    ordered = sorted(values)
    mid = n // 2
    if n % 2 == 1:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def _rolling_atr(series: Sequence[Bar], lookback: int, vol_window: int) -> List[float]:
    """ATR(lookback) sampled at each of the last `vol_window` bars of `series`.

    Returns [] while there is not enough history to build a full distribution. Each entry is a
    real ATR computed from a window of `lookback` bars — the trailing series, never a constant.
    """
    n = len(series)
    if n < lookback + vol_window:
        return []
    return [_atr(series[:end], lookback) for end in range(n - vol_window + 1, n + 1)]


@register
class VolExpansion:
    """Trade volatility expansion: buy an up body, sell a down body, only when ATR expands."""

    name = "vol_expansion"
    limits = RiskLimits()

    def __init__(self, lookback: int = 14, vol_window: int = 60, vol_gate_mult: float = 1.5,
                 atr_mult: float = 1.5, limits: Optional[RiskLimits] = None) -> None:
        if not (_MIN_LOOKBACK <= int(lookback) <= _MAX_LOOKBACK):
            raise ConfigError("lookback must be in [%d, %d]" % (_MIN_LOOKBACK, _MAX_LOOKBACK))
        if not (_MIN_VOL_WINDOW <= int(vol_window) <= _MAX_VOL_WINDOW):
            raise ConfigError("vol_window must be in [%d, %d]"
                              % (_MIN_VOL_WINDOW, _MAX_VOL_WINDOW))
        if not (_MIN_GATE <= float(vol_gate_mult) <= _MAX_GATE):
            raise ConfigError("vol_gate_mult must be in [%.2f, %.2f]" % (_MIN_GATE, _MAX_GATE))
        if not (_MIN_ATR_MULT <= float(atr_mult) <= _MAX_ATR_MULT):
            raise ConfigError("atr_mult must be in [%.2f, %.2f]"
                              % (_MIN_ATR_MULT, _MAX_ATR_MULT))
        self._lookback = int(lookback)
        self._vol_window = int(vol_window)
        self._vol_gate_mult = float(vol_gate_mult)
        self._atr_mult = float(atr_mult)
        self.limits = (limits or RiskLimits()).validate()

    # ------------------------------------------------------------------ api

    def params(self) -> Dict[str, float]:
        return {"lookback": float(self._lookback),
                "vol_window": float(self._vol_window),
                "vol_gate_mult": float(self._vol_gate_mult),
                "atr_mult": float(self._atr_mult)}

    def set_params(self, params: Dict[str, float]) -> None:
        known = {"lookback", "vol_window", "vol_gate_mult", "atr_mult"}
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
            elif key == "vol_window":
                if not (_MIN_VOL_WINDOW <= int(value) <= _MAX_VOL_WINDOW):
                    raise ConfigError("vol_window must be in [%d, %d]"
                                      % (_MIN_VOL_WINDOW, _MAX_VOL_WINDOW))
                self._vol_window = int(value)
            elif key == "vol_gate_mult":
                if not (_MIN_GATE <= value <= _MAX_GATE):
                    raise ConfigError("vol_gate_mult must be in [%.2f, %.2f]"
                                      % (_MIN_GATE, _MAX_GATE))
                self._vol_gate_mult = value
            else:
                if not (_MIN_ATR_MULT <= value <= _MAX_ATR_MULT):
                    raise ConfigError("atr_mult must be in [%.2f, %.2f]"
                                      % (_MIN_ATR_MULT, _MAX_ATR_MULT))
                self._atr_mult = value

    def volatility_gate(self, history: Sequence[Bar]) -> Optional[tuple]:
        """(current_atr, baseline_median, threshold) over closed bars, or None while warming up.

        `baseline_median` is the median ATR over the trailing `vol_window` bars — a ROLLING
        statistic recomputed from the bars in hand, never a stored constant.
        """
        window = _rolling_atr(history, self._lookback, self._vol_window)
        if not window:
            return None
        current = window[-1]
        baseline = _median(window[:-1]) if len(window) > 1 else window[-1]
        return current, baseline, self._vol_gate_mult * baseline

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
        gate = hard_gate(account, self.limits)
        if gate is not None:
            return gate

        if account.position_count() > 0:
            return Decision(action="hold", reason="already positioned")

        # Only the last CLOSED bar contributes: `bar` is it, `history` precedes it.
        series = list(history) + [bar]
        vol = self.volatility_gate(series)
        if vol is None:
            return Decision(action="hold", reason="warming up")
        current_atr, baseline, threshold = vol

        if baseline <= 0.0 or current_atr <= 0.0:
            return Decision(action="hold", reason="no volatility estimate")
        if current_atr <= threshold:
            return Decision(action="hold", reason="volatility not expanding")

        stop_distance = self._atr_mult * current_atr
        if stop_distance <= 0.0:
            return Decision(action="hold", reason="zero stop distance")

        body = bar.close - bar.open
        if body > 0.0:
            lots = self._lots(account.equity, stop_distance)
            if lots <= 0.0:
                return Decision(action="hold", reason="size rounds to zero")
            return Decision(action="buy", lots=lots, stop=bar.close - stop_distance,
                            reason="volatility expansion, up body")
        if body < 0.0:
            lots = self._lots(account.equity, stop_distance)
            if lots <= 0.0:
                return Decision(action="hold", reason="size rounds to zero")
            return Decision(action="sell", lots=lots, stop=bar.close + stop_distance,
                            reason="volatility expansion, down body")

        return Decision(action="hold", reason="no directional body")
