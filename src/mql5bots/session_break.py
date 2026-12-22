"""
Bot — SessionBreak. The edge is in the SESSION OPEN, not in the candle.

WHY THIS BOT EXISTS — a source of trades that does not overlap the price-pattern bots
  Every other strategy in this fleet is a function of a PRICE PATTERN: a Donchian channel, a
  Bollinger band, an imbalanced book. Their entries therefore cluster at the same bars, so
  their P&L is correlated and the fleet diversifies far less than its member count suggests.

  This one is CLOCK-driven. It models a session as an injected (start_hour, end_hour) pair in
  server time and records the high and low of the first `range_bars` bars AFTER the session
  opens — the OPENING RANGE. It then enters on a close beyond that range in either direction.
  Because an entry can only fire inside a narrow clock window, SessionBreak's trade TIMES
  barely overlap the pattern bots; whatever edge (or lack of one) it has is driven by WHEN it
  trades rather than by the shape of the bar it trades on.

CONTRACT
  * hour(bar) = (bar.time // 3600) % 24         — server time, a VALUE on the bar
  * inside [start_hour, end_hour) only           — entries are clock-gated
  * a close ABOVE the opening-range high -> BUY
  * a close BELOW the opening-range low  -> SELL
  * a close INSIDE the range, or an existing position, -> HOLD
  * the stop sits `atr_mult` x ATR beyond the entry; an optional time stop flattens the
    position after `hold_bars` bars.

DISCIPLINE
  * The hard risk gate is consulted BEFORE any entry is proposed — no strategy bypasses it.
  * Sizing goes through `core.position_size`, the fleet's only sizing helper, and is CLAMPED
    to `self.limits.max_lot`: a strategy must never propose a size its own limits forbid.
  * Deterministic: the hour is read from `bar.time`, never the system clock; no RNG, no I/O.
    A strategy that reads the clock cannot be tested, and this bot's entire thesis is the
    clock — so reading the wall clock here would be doubly wrong.
  * No naked entries: every buy/sell carries a stop.

BOOK-REF: session/opening-range breakouts are the classic intraday "opening range breakout"
          construction; provenance is the time-based session model rather than an indicator.
"""
from __future__ import annotations

import math
from typing import Dict, Optional, Sequence, Tuple

from .core import (AccountState, Bar, ConfigError, Decision, RiskLimits, position_size)
from .gate import hard_gate
from .registry import register

# The session is the injected (start_hour, end_hour) pair; `end_hour` is derived from the open
# plus this fixed length so the pair can never desync when `open_hour` is retuned.
SESSION_HOURS = 8

# Bounds are policy, not preference: an open_hour past 24-SESSION_HOURS would push the session
# off the end of the day; a zero-width opening range fires on every tick; a zero hold is not a
# time stop. These are validated in __init__ AND on set_params.
_MIN_OPEN_HOUR = 0
_MAX_OPEN_HOUR = 24 - SESSION_HOURS               # 16
_MIN_RANGE_BARS = 1
_MAX_RANGE_BARS = SESSION_HOURS - 1               # 7 — the range must leave room to break out
_MIN_ATR_MULT = 0.1
_MAX_ATR_MULT = 10.0
_MIN_HOLD_BARS = 1
_MAX_HOLD_BARS = 100

_SECONDS_PER_HOUR = 3_600
_SECONDS_PER_DAY = 86_400
_ATR_LOOKBACK = 14


def _hour(bar: Bar) -> int:
    """Hour-of-day (0-23, server time) as a PURE function of `bar.time`.

    `Bar.time` is an integer epoch in SECONDS (harness/market.py emits `t0 + i * 3600`), so
    the hour is `(epoch // 3600) % 24`. This is the crux of the bot: the hour is a function of
    the DATA, never of when the code happens to run. Reading the clock instead would make the
    strategy untestable and its results irreproducible.
    """
    return (int(bar.time) // _SECONDS_PER_HOUR) % 24


def _in_session(hour: int, start_hour: int, end_hour: int) -> bool:
    """Half-open membership: `start_hour <= hour < end_hour`. Pure; no wrap (start < end)."""
    return start_hour <= hour < end_hour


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
class SessionBreak:
    """Clock-gated opening-range breakout. Entries are a function of WHEN, not of the pattern."""

    name = "session_break"
    limits = RiskLimits()

    def __init__(self, open_hour: int = 8, range_bars: int = 3, atr_mult: float = 1.5,
                 hold_bars: int = 6, limits: Optional[RiskLimits] = None) -> None:
        self._check("open_hour", float(open_hour))
        self._check("range_bars", float(range_bars))
        self._check("atr_mult", float(atr_mult))
        self._check("hold_bars", float(hold_bars))
        self._open_hour = int(open_hour)
        self._range_bars = int(range_bars)
        self._atr_mult = float(atr_mult)
        self._hold_bars = int(hold_bars)
        # The bar time at which the last entry was proposed, for the time stop. Transient
        # instance state only — it advances deterministically from the bars, never from a clock.
        self._entry_time: Optional[int] = None
        self.limits = (limits or RiskLimits()).validate()

    # ------------------------------------------------------------------ helpers

    @property
    def session(self) -> Tuple[int, int]:
        """The injected (start_hour, end_hour) pair, in server time."""
        return self._open_hour, self._open_hour + SESSION_HOURS

    @staticmethod
    def _check(key: str, value: float) -> None:
        """Raise ConfigError unless `value` is a valid setting for `key`. Pure."""
        if key == "open_hour":
            if not (_MIN_OPEN_HOUR <= int(value) <= _MAX_OPEN_HOUR):
                raise ConfigError("open_hour must be in [%d, %d]"
                                  % (_MIN_OPEN_HOUR, _MAX_OPEN_HOUR))
        elif key == "range_bars":
            if not (_MIN_RANGE_BARS <= int(value) <= _MAX_RANGE_BARS):
                raise ConfigError("range_bars must be in [%d, %d]"
                                  % (_MIN_RANGE_BARS, _MAX_RANGE_BARS))
        elif key == "atr_mult":
            if not (_MIN_ATR_MULT <= value <= _MAX_ATR_MULT):
                raise ConfigError("atr_mult must be in [%.2f, %.2f]"
                                  % (_MIN_ATR_MULT, _MAX_ATR_MULT))
        elif key == "hold_bars":
            if not (_MIN_HOLD_BARS <= int(value) <= _MAX_HOLD_BARS):
                raise ConfigError("hold_bars must be in [%d, %d]"
                                  % (_MIN_HOLD_BARS, _MAX_HOLD_BARS))

    # ------------------------------------------------------------------ api

    def params(self) -> Dict[str, float]:
        return {"open_hour": float(self._open_hour),
                "range_bars": float(self._range_bars),
                "atr_mult": float(self._atr_mult),
                "hold_bars": float(self._hold_bars)}

    def set_params(self, params: Dict[str, float]) -> None:
        known = {"open_hour", "range_bars", "atr_mult", "hold_bars"}
        unknown = set(params) - known
        if unknown:
            raise ConfigError("unknown parameter(s): %s" % ", ".join(sorted(unknown)))
        # Validate the whole batch BEFORE mutating anything, so a rejected update leaves the
        # strategy exactly as it was rather than half-applied.
        staged: Dict[str, float] = {k: float(v) for k, v in params.items()}
        for key, value in staged.items():
            self._check(key, value)
        for key, value in staged.items():
            if key == "open_hour":
                self._open_hour = int(value)
            elif key == "range_bars":
                self._range_bars = int(value)
            elif key == "atr_mult":
                self._atr_mult = value
            else:
                self._hold_bars = int(value)

    # ------------------------------------------------------------------ strategy

    def _opening_range(self, history: Sequence[Bar], bar: Bar) -> Optional[Tuple[float, float]]:
        """(high, low) of the FIRST `range_bars` in-session bars of the current session.

        Returns None until that many in-session bars exist in `history` (the range is not yet
        formed). The current bar is never in `history`, so the range is built with no lookahead.
        """
        start, end = self.session
        day = int(bar.time) // _SECONDS_PER_DAY
        in_session = [b for b in history
                      if int(b.time) // _SECONDS_PER_DAY == day
                      and _in_session(_hour(b), start, end)]
        if len(in_session) < self._range_bars:
            return None
        opening = sorted(in_session, key=lambda b: int(b.time))[:self._range_bars]
        return max(b.high for b in opening), min(b.low for b in opening)

    def _lots(self, equity: float, stop_distance: float) -> float:
        """Risk-based size, CLAMPED to the fleet's own maximum.

        `position_size` answers "how much does the risk budget allow"; it knows nothing about
        `max_lot`. Proposing the raw result asks the caller to reject it, and the harness
        correctly counts that as a breach — a strategy must never propose a size its own
        declared limits forbid.
        """
        raw = position_size(equity, self.limits.max_risk_per_trade, stop_distance)
        return min(raw, float(self.limits.max_lot))

    def on_bar(self, bar: Bar, history: Sequence[Bar], account: AccountState) -> Decision:
        gate = hard_gate(account, self.limits)
        if gate is not None:
            return gate

        # The time stop must be able to fire WHILE positioned, so it is checked before the
        # already-positioned short-circuit.
        if account.position_count() > 0:
            if (self._entry_time is not None
                    and (int(bar.time) - self._entry_time) >= self._hold_bars * _SECONDS_PER_HOUR):
                self._entry_time = None
                return Decision(action="close",
                                reason="time stop after %d bars" % self._hold_bars)
            return Decision(action="hold", reason="already positioned")

        start, end = self.session
        if not _in_session(_hour(bar), start, end):
            return Decision(action="hold", reason="outside session window")

        opening = self._opening_range(history, bar)
        if opening is None:
            return Decision(action="hold", reason="opening range not yet formed")
        range_high, range_low = opening

        atr = _atr(history, _ATR_LOOKBACK)
        if atr <= 0.0:
            return Decision(action="hold", reason="no volatility estimate")
        stop_distance = self._atr_mult * atr
        if stop_distance <= 0.0:
            return Decision(action="hold", reason="zero stop distance")

        if bar.close > range_high:
            lots = self._lots(account.equity, stop_distance)
            if lots <= 0.0:
                return Decision(action="hold", reason="size rounds to zero")
            self._entry_time = int(bar.time)
            return Decision(action="buy", lots=lots, stop=bar.close - stop_distance,
                            reason="break above opening range high")

        if bar.close < range_low:
            lots = self._lots(account.equity, stop_distance)
            if lots <= 0.0:
                return Decision(action="hold", reason="size rounds to zero")
            self._entry_time = int(bar.time)
            return Decision(action="sell", lots=lots, stop=bar.close + stop_distance,
                            reason="break below opening range low")

        return Decision(action="hold", reason="inside opening range")
