"""
Bot — CarryDifferential. The return comes from the INTEREST-RATE DIFFERENTIAL, not price shape.

WHY THIS BOT EXISTS — a different return source, so it can actually diversify
  Every other strategy in the fleet earns from PRICE SHAPE: the breakout buys strength, the
  fade sells it, the ladder quotes around a mid. Their P&L is a function of the same price
  path, so they are correlated by construction — a portfolio of them is one bet on how price
  moves, wearing several names.

  Carry is earned via SWAP. The position is paid (or pays) the overnight financing implied by
  the two legs' interest rates, so its return accrues with TIME HELD while it is open rather
  than with any particular bar's shape. That is what makes this bot STRUCTURALLY INDEPENDENT of
  the breakout and fade strategies: they need the price to move a certain way, this one only
  needs the differential to persist. On an unchanging, trendless price it still earns.

CONTRACT
  * `carry_rates` is an INJECTED per-symbol rate table, e.g. {"EUR": 0.045, "USD": 0.030}.
    It is data, not a network call: the module never fetches anything (R5).
  * SIGN — hold the HIGHER-YIELDING leg. A positive differential (base yields more) is LONG;
    a negative differential (quote yields more) is SHORT. Never a fixed side.
  * A differential smaller than `carry_threshold` is not worth the risk -> stand aside.
  * VOLATILITY GATE — carry is only harvested while realized volatility sits at or below
    `vol_gate_mult` x its OWN rolling median over `vol_lookback`. When vol spikes above that
    median the gate closes and the bot stands aside: the swap income cannot compensate a
    violent price move, so it is not a trade.
  * The stop sits `atr_mult` x ATR beyond the entry, using the same `vol_lookback` window.

FAIL CLOSED — the reason this mirrors news_guard
  With NO carry table (the default) the strategy proposes NOTHING. A missing signal must never
  be replaced by an invented one; news_guard fails closed on a missing calendar for the same
  reason. So does a table that is present but missing one of the two legs.

DISCIPLINE
  * The hard risk gate is consulted BEFORE any entry is proposed — no strategy bypasses it.
  * Sizing goes through `core.position_size`, the fleet's only sizing helper, and is CLAMPED to
    `limits.max_lot`: raw risk-based size is 14-50 lots against a max_lot of 1.0 at small ATR,
    and proposing it asks the caller to reject a size the strategy's own limits forbid.
  * Deterministic: no clock, no RNG, no I/O. Same bars in, same decisions out.
  * No naked entries: every buy/sell carries a stop.
"""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence

from .core import (AccountState, Bar, ConfigError, Decision, RiskLimits, position_size)
from .gate import hard_gate
from .registry import register

# Bounds are policy, not preference. A zero-vol lookback has no volatility to gate on; a zero
# gate multiple closes the gate on every non-zero vol forever; a negative ATR multiple would
# put the stop on the wrong side of the entry.
_MIN_VOL_LOOKBACK = 5
_MAX_VOL_LOOKBACK = 200
_MIN_CARRY_THRESHOLD = 0.0
_MAX_CARRY_THRESHOLD = 1.0
_MIN_VOL_GATE_MULT = 0.0            # exclusive
_MAX_VOL_GATE_MULT = 10.0
_MAX_ATR_MULT = 10.0


def _std(values: Sequence[float]) -> float:
    """Population standard deviation. 0.0 for an empty series."""
    n = len(values)
    if n == 0:
        return 0.0
    mean = sum(values) / n
    return math.sqrt(sum((v - mean) ** 2 for v in values) / n)


def _median(values: Sequence[float]) -> float:
    """Median of a copy (never mutates the input). 0.0 for an empty series."""
    n = len(values)
    if n == 0:
        return 0.0
    ordered = sorted(values)
    mid = n // 2
    if n % 2 == 1:
        return ordered[mid]
    return 0.5 * (ordered[mid - 1] + ordered[mid])


def _returns(closes: Sequence[float]) -> List[float]:
    """Simple close-to-close returns. Deterministic, no lookahead."""
    out: List[float] = []
    for i in range(1, len(closes)):
        prev = closes[i - 1]
        if prev > 0.0:
            out.append(closes[i] / prev - 1.0)
    return out


def _rolling_vol(closes: Sequence[float], lookback: int) -> List[float]:
    """Standard deviation of the last `lookback` returns, for every position in the series.

    Returns an empty list until there is a full window — the caller treats that as 'not
    measurable yet' and fails closed, rather than gating on an estimate it does not have.
    """
    rets = _returns(closes)
    if len(rets) < lookback:
        return []
    return [_std(rets[end - lookback:end]) for end in range(lookback, len(rets) + 1)]


def _atr(bars: Sequence[Bar], n: int) -> float:
    """Average true range over the last `n` bars. 0.0 when there is not enough history."""
    window = list(bars[-n:])
    if not window:
        return 0.0
    total = 0.0
    prev_close = window[0].open
    for b in window:
        total += max(b.high - b.low, abs(b.high - prev_close), abs(b.low - prev_close))
        prev_close = b.close
    return total / len(window)


@register
class CarryDifferential:
    """Hold the higher-yielding leg while a realized-volatility gate is open.

    Returns come from the interest-rate differential (swap), so the edge is independent of the
    price-shape strategies in the fleet.
    """

    name = "carry_differential"
    limits = RiskLimits()

    def __init__(self, carry_rates: Optional[Dict[str, float]] = None,
                 base: str = "EUR", quote: str = "USD",
                 carry_threshold: float = 0.0025, vol_lookback: int = 20,
                 vol_gate_mult: float = 1.5, atr_mult: float = 1.5,
                 limits: Optional[RiskLimits] = None) -> None:
        self._validate(carry_threshold, vol_lookback, vol_gate_mult, atr_mult)
        self._carry_rates: Dict[str, float] = (
            {} if carry_rates is None
            else {str(k): float(v) for k, v in carry_rates.items()})
        self._base = str(base)
        self._quote = str(quote)
        self._carry_threshold = float(carry_threshold)
        self._vol_lookback = int(vol_lookback)
        self._vol_gate_mult = float(vol_gate_mult)
        self._atr_mult = float(atr_mult)
        self.limits = (limits or RiskLimits()).validate()

    # ------------------------------------------------------------------ validation

    @staticmethod
    def _validate(carry_threshold: float, vol_lookback: int, vol_gate_mult: float,
                  atr_mult: float) -> None:
        if not (_MIN_CARRY_THRESHOLD <= float(carry_threshold) <= _MAX_CARRY_THRESHOLD):
            raise ConfigError("carry_threshold must be in [%.2f, %.2f]"
                              % (_MIN_CARRY_THRESHOLD, _MAX_CARRY_THRESHOLD))
        if not (_MIN_VOL_LOOKBACK <= int(vol_lookback) <= _MAX_VOL_LOOKBACK):
            raise ConfigError("vol_lookback must be in [%d, %d]"
                              % (_MIN_VOL_LOOKBACK, _MAX_VOL_LOOKBACK))
        if not (_MIN_VOL_GATE_MULT < float(vol_gate_mult) <= _MAX_VOL_GATE_MULT):
            raise ConfigError("vol_gate_mult must be in (%.2f, %.2f]"
                              % (_MIN_VOL_GATE_MULT, _MAX_VOL_GATE_MULT))
        if not (0.0 < float(atr_mult) <= _MAX_ATR_MULT):
            raise ConfigError("atr_mult must be in (0, %.2f]" % _MAX_ATR_MULT)

    # ------------------------------------------------------------------ api

    def params(self) -> Dict[str, float]:
        return {"carry_threshold": float(self._carry_threshold),
                "vol_lookback": float(self._vol_lookback),
                "vol_gate_mult": float(self._vol_gate_mult),
                "atr_mult": float(self._atr_mult)}

    def set_params(self, params: Dict[str, float]) -> None:
        known = {"carry_threshold", "vol_lookback", "vol_gate_mult", "atr_mult"}
        unknown = set(params) - known
        if unknown:
            raise ConfigError("unknown parameter(s): %s" % ", ".join(sorted(unknown)))
        for key, raw in params.items():
            value = float(raw)
            if key == "carry_threshold":
                if not (_MIN_CARRY_THRESHOLD <= value <= _MAX_CARRY_THRESHOLD):
                    raise ConfigError("carry_threshold must be in [%.2f, %.2f]"
                                      % (_MIN_CARRY_THRESHOLD, _MAX_CARRY_THRESHOLD))
                self._carry_threshold = value
            elif key == "vol_lookback":
                if not (_MIN_VOL_LOOKBACK <= int(value) <= _MAX_VOL_LOOKBACK):
                    raise ConfigError("vol_lookback must be in [%d, %d]"
                                      % (_MIN_VOL_LOOKBACK, _MAX_VOL_LOOKBACK))
                self._vol_lookback = int(value)
            elif key == "vol_gate_mult":
                if not (_MIN_VOL_GATE_MULT < value <= _MAX_VOL_GATE_MULT):
                    raise ConfigError("vol_gate_mult must be in (%.2f, %.2f]"
                                      % (_MIN_VOL_GATE_MULT, _MAX_VOL_GATE_MULT))
                self._vol_gate_mult = value
            else:
                if not (0.0 < value <= _MAX_ATR_MULT):
                    raise ConfigError("atr_mult must be in (0, %.2f]" % _MAX_ATR_MULT)
                self._atr_mult = value

    def differential(self) -> float:
        """Base-minus-quote carry rate, or 0.0 when either leg is missing (fail closed)."""
        if self._base not in self._carry_rates or self._quote not in self._carry_rates:
            return 0.0
        return self._carry_rates[self._base] - self._carry_rates[self._quote]

    def _vol_gate_open(self, closes: Sequence[float]) -> bool:
        """True when realized vol is at or below `vol_gate_mult` x its OWN rolling median.

        The median is taken over the same rolling statistic the gate compares against, so the
        threshold adapts to the instrument instead of being a fixed number in price units.
        """
        vols = _rolling_vol(closes, self._vol_lookback)
        if not vols:
            return False
        current = vols[-1]
        median = _median(vols)
        if median <= 0.0:
            return current <= 0.0
        return current <= self._vol_gate_mult * median

    # ------------------------------------------------------------------ strategy

    def _lots(self, equity: float, stop_distance: float) -> float:
        """Risk-based size CLAMPED to the fleet's own maximum.

        `position_size` answers "how much does the risk budget allow"; it knows nothing about
        `max_lot`. Proposing the raw result hands the caller a size the strategy's own declared
        limits forbid — the same defect class as sizing past available margin.
        """
        raw = position_size(equity, self.limits.max_risk_per_trade, stop_distance)
        return min(raw, float(self.limits.max_lot))

    def on_bar(self, bar: Bar, history: Sequence[Bar], account: AccountState) -> Decision:
        gate = hard_gate(account, self.limits)
        if gate is not None:
            return gate

        if account.position_count() > 0:
            return Decision(action="hold", reason="already positioned")

        # FAIL CLOSED: no carry table, or a table missing a leg, means no signal to act on.
        if not self._carry_rates:
            return Decision(action="hold",
                            reason="no carry data available — failing closed")
        if self._base not in self._carry_rates or self._quote not in self._carry_rates:
            return Decision(action="hold",
                            reason="carry rate missing for a leg — failing closed")

        differential = self.differential()
        if abs(differential) < self._carry_threshold:
            return Decision(action="hold", reason="carry differential below threshold")

        # `bar` is the most recently CLOSED bar; `history` holds the closed bars before it.
        # Nothing beyond the last closed bar is ever read — no forming bar, no lookahead.
        series: List[Bar] = list(history) + [bar]
        if len(series) < self._vol_lookback + 1:
            return Decision(action="hold", reason="warming up")

        if not self._vol_gate_open([b.close for b in series]):
            return Decision(action="hold",
                            reason="realized vol above its rolling median — standing aside")

        atr = _atr(series, self._vol_lookback)
        if atr <= 0.0:
            return Decision(action="hold", reason="no volatility estimate")

        stop_distance = self._atr_mult * atr
        if stop_distance <= 0.0:
            return Decision(action="hold", reason="zero stop distance")

        lots = self._lots(account.equity, stop_distance)
        if lots <= 0.0:
            return Decision(action="hold", reason="size rounds to zero")

        # Hold the HIGHER-yielding leg: positive differential -> long the base, else short it.
        if differential > 0.0:
            return Decision(action="buy", lots=lots, stop=bar.close - stop_distance,
                            reason="long the higher-yielding %s leg (carry)" % self._base)
        return Decision(action="sell", lots=lots, stop=bar.close + stop_distance,
                        reason="short into the higher-yielding %s leg (carry)" % self._quote)
