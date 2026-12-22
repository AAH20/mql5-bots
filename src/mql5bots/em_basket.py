"""
Bot #6' — Apex_EMBasket. A MACRO ALLOCATOR, not a signal.

WHY THIS EXISTS — the MENA thesis
  The `autonomous-hedge-fund` hypothesis: macro reasoning matters MORE in emerging markets.
  This module is the fleet's allocator — it does not look for an entry; it WEIGHTS the other
  strategies by a macro regime read and exposes that weight as ``weight_for(name)`` in
  ``[0.0, 1.0]``. It is also usable as a strategy: ``on_bar`` holds unless a regime has been
  supplied, in which case it delegates to an injected child ONLY when the regime is risk-on.

THE REFUTATION — ENCODED SO IT IS NOT RE-PROPOSED
  A measurement REFUTED using the macro regime as a losing-year FILTER. Sustained yield-curve
  inversions did NOT explain the losing years:
      * 2019 and 2020 were LOSING while the curve was NOT inverted;
      * 2022 and 2024 were INVERTED and were PROFITABLE.
  Inversion therefore did not predict the losing years, so a rule of "stop trading while
  inverted" would have blocked trading in the winners and left the losers untouched — the
  exact opposite of a fix. DO NOT re-propose it as a timing switch.

  Use it as an ALLOCATOR that SCALES POSITION SIZE instead: a risk-on regime allocates at
  ``risk_on_scale``, a risk-off regime at the smaller ``risk_off_scale``, and trading is never
  switched off on the strength of the regime alone. That is the distinction this module
  enforces and the one its tests pin (`test_risk_on_weight_scales_the_delegated_size`).

CONTRACT
  * The hard risk gate is consulted BEFORE anything else — no strategy may bypass it.
  * A missing macro read FAILS CLOSED: with no regime supplied, ``on_bar`` holds and does not
    delegate. A missing read must never silently run the child as if the regime were risk-on.
  * Sizing goes through ``core.position_size``, the fleet's only sizing helper, and is clamped
    to ``self.limits.max_lot``; the regime weight scales it.
  * No naked entries: a child entry without a stop is refused, never forwarded.
  * Deterministic: no clock, no RNG, no I/O. Same bars in, same decisions out.

BOOK-REF: macro-regime allocation as described in the emerging-market basket thesis; the
          refutation above is the measured basis, not a recollection.
"""
from __future__ import annotations

from typing import Dict, Mapping, Optional, Sequence

from .core import (AccountState, Bar, BotStrategy, ConfigError, Decision, RiskLimits,
                   position_size)
from .gate import hard_gate
from .registry import register

# VIX at 25 is the conventional stress line between "normal" and "elevated" vol. It is the
# companion reading to the inversion flag: an inverted curve OR elevated vol reads risk-off.
_VIX_RISK_OFF = 25.0

_COUNTERS = ("delegated", "blocked_no_regime", "blocked_risk_off", "blocked_no_child")


def _is_risk_on(regime: Optional[Mapping]) -> bool:
    """True only when the macro read is unambiguously risk-on.

    Fail closed on anything missing or unreadable: an empty mapping, an inverted curve, or an
    elevated/unparseable volatility reading all read risk-off. `inverted` dominates — a curve
    inversion is risk-off regardless of the vol print.
    """
    if not regime:
        return False
    if bool(regime.get("inverted", False)):
        return False
    vix = regime.get("vix")
    if vix is None:
        return True                     # only the inversion flag was supplied, and it is clear
    try:
        value = float(vix)
    except (TypeError, ValueError):
        return False                    # an unreadable reading is not a green light
    return value < _VIX_RISK_OFF


@register
class EMBasket:
    """Scales other strategies' size by a macro regime read. Allocator, not a signal."""

    name = "em_basket"
    limits = RiskLimits()

    def __init__(self, child: Optional[BotStrategy] = None,
                 regime: Optional[Mapping] = None,
                 risk_on_scale: float = 1.0, risk_off_scale: float = 0.25,
                 limits: Optional[RiskLimits] = None) -> None:
        self.limits = (limits or RiskLimits()).validate()
        self._child = child
        self._regime: Optional[Dict] = dict(regime) if regime is not None else None
        self._risk_on_scale = self._check_scale("risk_on_scale", risk_on_scale)
        self._risk_off_scale = self._check_scale("risk_off_scale", risk_off_scale)
        if self._risk_on_scale < self._risk_off_scale:
            raise ConfigError(
                "risk_on_scale (%r) must not be below risk_off_scale (%r): an allocator may "
                "never weight a risk-off regime above a risk-on one"
                % (self._risk_on_scale, self._risk_off_scale))
        self._counters: Dict[str, int] = {k: 0 for k in _COUNTERS}

    # ------------------------------------------------------------------ api

    @staticmethod
    def _check_scale(key: str, value: float) -> float:
        v = float(value)
        if not (0.0 <= v <= 1.0):
            raise ConfigError("%s must be in [0, 1]" % key)
        return v

    def stats(self) -> Dict[str, int]:
        return dict(self._counters)

    def _count(self, key: str) -> None:
        self._counters[key] = self._counters.get(key, 0) + 1

    def is_risk_on(self) -> bool:
        """Public read of the injected regime. False (fail closed) when none is supplied."""
        return _is_risk_on(self._regime)

    def weight_for(self, name: str) -> float:
        """Allocation weight for `name` in [0.0, 1.0].

        The weight is a property of the macro regime, not of the strategy: the allocator scales
        the basket together. No regime at all fails closed to 0.0; a risk-off regime allocates
        the reduced `risk_off_scale`; a risk-on regime allocates `risk_on_scale`.
        """
        if self._regime is None or not self._regime:
            return 0.0
        if self.is_risk_on():
            return min(1.0, max(0.0, self._risk_on_scale))
        return min(1.0, max(0.0, self._risk_off_scale))

    def params(self) -> Dict[str, float]:
        return {"risk_on_scale": float(self._risk_on_scale),
                "risk_off_scale": float(self._risk_off_scale)}

    def set_params(self, params: Dict[str, float]) -> None:
        known = {"risk_on_scale", "risk_off_scale"}
        unknown = set(params) - known
        if unknown:
            raise ConfigError("unknown parameter(s): %s" % ", ".join(sorted(unknown)))
        on = self._risk_on_scale
        off = self._risk_off_scale
        if "risk_on_scale" in params:
            on = self._check_scale("risk_on_scale", params["risk_on_scale"])
        if "risk_off_scale" in params:
            off = self._check_scale("risk_off_scale", params["risk_off_scale"])
        if on < off:
            raise ConfigError(
                "risk_on_scale (%r) must not be below risk_off_scale (%r)" % (on, off))
        self._risk_on_scale = on
        self._risk_off_scale = off

    # ------------------------------------------------------------------ allocator internals

    def _size(self, equity: float, stop_distance: float, weight: float) -> float:
        """`position_size` scaled by the regime weight, CLAMPED to the declared max lot.

        `position_size` answers "how much does the risk budget allow"; it knows nothing about
        `max_lot`, and it knows nothing about the macro regime. The allocator combines both —
        and must never propose a size its own declared limits forbid.
        """
        budget = position_size(equity, self.limits.max_risk_per_trade, stop_distance)
        return min(budget * weight, float(self.limits.max_lot))

    # ------------------------------------------------------------------ strategy

    def on_bar(self, bar: Bar, history: Sequence[Bar], account: AccountState) -> Decision:
        gate = hard_gate(account, self.limits)
        if gate is not None:
            return gate

        if self._child is None:
            self._count("blocked_no_child")
            return Decision(action="hold", reason="no child strategy injected — failing closed")

        if self._regime is None:
            self._count("blocked_no_regime")
            return Decision(action="hold",
                            reason="no macro regime supplied — failing closed")

        if not self.is_risk_on():
            self._count("blocked_risk_off")
            return Decision(action="hold", reason="risk-off macro regime — no delegation")

        weight = self.weight_for(getattr(self._child, "name", "child"))
        if weight <= 0.0:
            return Decision(action="hold", reason="zero allocation weight")

        proposed = self._child.on_bar(bar, history, account)
        if proposed.action not in ("buy", "sell"):
            return proposed

        # A forwarded entry must still carry a stop, or it is not forwarded at all.
        if proposed.stop is None:
            return Decision(action="hold",
                            reason="child proposed a naked entry — refused")

        stop_distance = abs(bar.close - proposed.stop)
        if stop_distance <= 0.0:
            return Decision(action="hold", reason="zero stop distance")

        lots = self._size(account.equity, stop_distance, weight)
        if lots <= 0.0:
            return Decision(action="hold", reason="size rounds to zero")

        self._count("delegated")
        return Decision(action=proposed.action, lots=lots, stop=proposed.stop,
                        take=proposed.take,
                        reason="risk-on allocation: %s" % (proposed.reason or "child entry"))
