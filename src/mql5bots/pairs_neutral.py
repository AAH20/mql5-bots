"""
PairsNeutral — market-neutral cointegration arbitrage on a SPREAD.

THE IDEA, AND WHY IT IS A DIFFERENT ANIMAL
  The directional bots each bet on where ONE instrument goes. PairsNeutral does not bet on
  direction at all. It models the SPREAD between two legs — cheap_leg price minus rich_leg
  price, or a single injected spread series — and trades the reversion of that spread toward
  its rolling mean. The signal is a standard score (z-score): the spread's distance from its
  own mean, in its own standard deviations, over `lookback` observations.

CONTRACT
  * spread at z ABOVE +entry_z  ->  the spread is RICH  ->  SELL the spread
  * spread at z BELOW -entry_z  ->  the spread is CHEAP ->  BUY  the spread
  * |z| inside the band, or an open position,               ->  hold
  * |z| drops below exit_z while positioned                 ->  close (the reversion completed)

  The stop sits `stop_z` standard deviations BEYOND the entry, on the far side of the extreme
  being faded, so the trade is wrong exactly when the spread fails to mean-revert.

WHY IT IS STRUCTURALLY MARKET-NEUTRAL (the reason it is uncorrelated with the directional bots)
  A spread position is not one instrument — it is two legs, ALWAYS equal and opposite. To SELL
  the spread the strategy shorts the rich leg and goes long the cheap leg by the same size; to
  BUY the spread it does the reverse. The signed market exposure of the two legs therefore
  cancels EXACTLY: net exposure is ZERO by construction, not by calibration, not by a hedge
  ratio that could drift. This is why the strategy's P&L does not co-move with the directional
  fleet — its return comes only from the spread narrowing or widening, not from the market's
  level. A book of many such spread positions is neutral in aggregate for the same reason.

DISCIPLINE
  * The hard risk gate is consulted BEFORE any entry is proposed — no strategy may bypass it.
  * Sizing goes through `core.position_size`, the fleet's only sizing helper, and is CLAMPED to
    `self.limits.max_lot`: a strategy must never propose a size its own limits forbid.
  * Deterministic: no clock, no RNG, no I/O. Same bars in, same decisions out.
  * No naked entries: every buy/sell carries a stop.

BOOK-REF: pairs/statistical-arbitrage mean reversion of a spread (Engle-Granger style
          cointegration residual, z-scored), as in the technical-indicator literature of
          MQL5 Programming for Traders (Bollinger-style bands around a moving mean).
"""
from __future__ import annotations

import math
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from .core import AccountState, Bar, ConfigError, Decision, RiskLimits, position_size
from .gate import hard_gate
from .registry import register

# Bounds are policy, not preference: a zero lookback has no mean, and a zero-width entry band
# fires on every tick. exit_z must be strictly inside entry_z or "exit" would mean "re-enter".
_MIN_LOOKBACK = 5
_MAX_LOOKBACK = 200
_MIN_Z = 1e-6
_MAX_ENTRY_Z = 10.0
_MAX_STOP_Z = 50.0

_KNOBS = ("lookback", "entry_z", "exit_z", "stop_z")


def mean_std(values: Sequence[float]) -> Tuple[float, float]:
    """Population mean and standard deviation. Returns (0.0, 0.0) for an empty series."""
    n = len(values)
    if n == 0:
        return 0.0, 0.0
    mean = sum(values) / n
    var = sum((v - mean) ** 2 for v in values) / n
    return mean, math.sqrt(var)


def zscore(values: Sequence[float]) -> float:
    """Standard score of the LAST element against the whole (population) series.

    z = (last - mean) / sd. Returns 0.0 for an empty or zero-dispersion series: a constant
    spread carries no reversion information, and dividing by a zero sd would be a crash
    dressed up as a signal.
    """
    n = len(values)
    if n == 0:
        return 0.0
    mean, sd = mean_std(values)
    if sd == 0.0:
        return 0.0
    return (values[-1] - mean) / sd


def bar_spread(bar: Bar) -> float:
    """Default spread observation: the bar's close IS one observation of the injected series.

    A caller modelling two real legs injects a `spread_fn` that maps its bar to the leg
    difference; a caller holding a single spread series feeds it through the closes.
    """
    return float(bar.close)


@register
class PairsNeutral:
    """Market-neutral mean reversion on a spread: sell a rich spread, buy a cheap one."""

    name = "pairs_neutral"
    limits = RiskLimits()

    def __init__(self, lookback: int = 20, entry_z: float = 2.0, exit_z: float = 0.5,
                 stop_z: float = 3.0, spread_fn: Optional[Callable[[Bar], float]] = None,
                 limits: Optional[RiskLimits] = None) -> None:
        self._validate(lookback, entry_z, exit_z, stop_z)
        self._lookback = int(lookback)
        self._entry_z = float(entry_z)
        self._exit_z = float(exit_z)
        self._stop_z = float(stop_z)
        self._spread_fn = spread_fn if spread_fn is not None else bar_spread
        self.limits = (limits or RiskLimits()).validate()

    # ------------------------------------------------------------------ validation

    @staticmethod
    def _validate(lookback: int, entry_z: float, exit_z: float, stop_z: float) -> None:
        """Cross-field parameter policy. Raises ConfigError on any out-of-range combination."""
        if not (_MIN_LOOKBACK <= int(lookback) <= _MAX_LOOKBACK):
            raise ConfigError("lookback must be in [%d, %d]" % (_MIN_LOOKBACK, _MAX_LOOKBACK))
        e = float(entry_z)
        x = float(exit_z)
        s = float(stop_z)
        if x <= 0.0:
            raise ConfigError("exit_z must be > 0")
        if not e > x:
            raise ConfigError("entry_z must be > exit_z")
        if e > _MAX_ENTRY_Z:
            raise ConfigError("entry_z must be <= %.1f" % _MAX_ENTRY_Z)
        if not (0.0 < s <= _MAX_STOP_Z):
            raise ConfigError("stop_z must be in (0, %.1f]" % _MAX_STOP_Z)

    # ------------------------------------------------------------------ api

    def params(self) -> Dict[str, float]:
        return {"lookback": float(self._lookback),
                "entry_z": float(self._entry_z),
                "exit_z": float(self._exit_z),
                "stop_z": float(self._stop_z)}

    def set_params(self, params: Dict[str, float]) -> None:
        unknown = set(params) - set(_KNOBS)
        if unknown:
            raise ConfigError("unknown parameter(s): %s" % ", ".join(sorted(unknown)))
        lookback = self._lookback
        entry_z = self._entry_z
        exit_z = self._exit_z
        stop_z = self._stop_z
        for key, raw in params.items():
            value = float(raw)
            if key == "lookback":
                lookback = int(value)
            elif key == "entry_z":
                entry_z = value
            elif key == "exit_z":
                exit_z = value
            else:
                stop_z = value
        # Validate the CANDIDATE combination before committing, so a partial update that would
        # invert the bands (e.g. exit_z set above entry_z) is rejected whole, not half-applied.
        self._validate(lookback, entry_z, exit_z, stop_z)
        self._lookback = int(lookback)
        self._entry_z = entry_z
        self._exit_z = exit_z
        self._stop_z = stop_z

    # ------------------------------------------------------------------ spread model

    def spread_window(self, bar: Bar, history: Sequence[Bar]) -> Optional[List[float]]:
        """The last `lookback` spread observations, ending at the current closed bar.

        Observations are the previous bars' closes plus the current bar's spread. Returns
        None while fewer than `lookback` spreads are available, so the strategy fails closed.
        """
        observations: List[float] = [float(b.close) for b in history]
        observations.append(self._spread_fn(bar))
        if len(observations) < self._lookback:
            return None
        return observations[-self._lookback:]

    # ------------------------------------------------------------------ strategy

    def _lots(self, equity: float, stop_distance: float) -> float:
        """Risk-based size, CLAMPED to the fleet's own maximum.

        `position_size` answers "how much does the risk budget allow"; it knows nothing about
        `max_lot`. A strategy must never propose a size its own declared limits forbid.
        """
        raw = position_size(equity, self.limits.max_risk_per_trade, stop_distance)
        return min(raw, float(self.limits.max_lot))

    def on_bar(self, bar: Bar, history: Sequence[Bar], account: AccountState) -> Decision:
        # R2: the hard risk gate is consulted BEFORE any entry is proposed.
        gate = hard_gate(account, self.limits)
        if gate is not None:
            return gate

        window = self.spread_window(bar, history)
        if window is None:
            return Decision(action="hold", reason="warming up")

        mean, sd = mean_std(window)
        if sd <= 0.0:
            return Decision(action="hold", reason="no spread dispersion")

        z = (window[-1] - mean) / sd
        spread = window[-1]

        # Exit when the reversion completes: |z| falls back inside the exit band.
        if account.position_count() > 0:
            if abs(z) < self._exit_z:
                return Decision(action="close", reason="spread reverted inside exit band")
            return Decision(action="hold", reason="holding spread position")

        stop_distance = self._stop_z * sd
        if stop_distance <= 0.0:
            return Decision(action="hold", reason="zero stop distance")

        if z > self._entry_z:
            # Rich spread: SELL it (short the rich leg, long the cheap leg by the same size).
            lots = self._lots(account.equity, stop_distance)
            if lots <= 0.0:
                return Decision(action="hold", reason="size rounds to zero")
            return Decision(action="sell", lots=lots, stop=spread + stop_distance,
                            reason="sell rich spread (z=%.2f)" % z)

        if z < -self._entry_z:
            # Cheap spread: BUY it (long the cheap leg, short the rich leg by the same size).
            lots = self._lots(account.equity, stop_distance)
            if lots <= 0.0:
                return Decision(action="hold", reason="size rounds to zero")
            return Decision(action="buy", lots=lots, stop=spread - stop_distance,
                            reason="buy cheap spread (z=%.2f)" % z)

        return Decision(action="hold", reason="z inside entry band")
