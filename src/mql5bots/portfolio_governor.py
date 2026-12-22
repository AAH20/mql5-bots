"""
Portfolio Governor — fleet bot #8. A PORTFOLIO-level risk LAYER, explicitly NOT a strategy.

Read this before changing anything: like ``risk_governor``, this module does NOT invent a
signal. It wraps a set of child strategies and enforces the risk limits that NO SINGLE CHILD
can see, because each child only ever sees its own account snapshot:

  (a) a per-child DRAWDOWN BUDGET — one child blowing its own budget is stood down (and
      flattened if it is the one holding), without silently punishing the others;
  (b) a TOTAL-OPEN-RISK cap — the summed at-risk fraction across every open child may not
      exceed ``max_total_risk``, so N children cannot each size as if they were alone;
  (c) a KILL-SWITCH — once portfolio drawdown exceeds ``portfolio_max_drawdown`` every child
      is halted. It LATCHES: a kill-switch that silently resets on a bounce is not a
      kill-switch, and reversing it must be an explicit operator ``reset()``;
  (d) a CORRELATION-AWARE EXPOSURE cap — modelled as an INJECTED pairwise correlation mapping
      (``correlations``): two children whose correlation exceeds ``corr_threshold`` may not
      both hold a position at the same time, because two "independent" bots that are really
      the same bet are one position wearing two names.

Design rules, mirroring ``risk_governor`` and ``news_guard``:
  * ``hard_gate`` runs FIRST, before any child is consulted (R2). If it fires, the children
    are not even called — a child that cannot see the breach must not be allowed to propose
    through it.
  * Sizing routes through ``core.position_size`` and is clamped to ``self.limits.max_lot``
    (R3). The governor never hand-rolls a size.
  * Every admitted entry carries a stop (R4). A stopless child proposal becomes a counted
    block, never a naked fill.
  * DETERMINISTIC: no clock, no RNG, no I/O (R5). Everything is a pure function of the bars,
    the account and the governor's own state; per-child drawdown is OBSERVED from the
    portfolio equity path while a child holds (which the governor knows as a fact, because it
    is the one that admitted the entry — it never guesses attribution), and may be seeded
    from an injected per-bot telemetry mapping.

Portfolio-level limits are risky to expose to a tuner, so ``set_params`` validates bounds and
``__init__`` validates the same bounds (R6).

Provenance: extends the gate/close/resize discipline of
Book A (MQL5 Programming for Traders) §6.3 Trading account information and §6.4 Creating
Expert Advisors from a single position to a portfolio of strategies. The correlation cap
encodes the acceptance-gate rule that two accepted bots must correlate < 0.7 (see
docs/EIGHT_BOT_SPEC.md, Gate 8).
"""
from __future__ import annotations

from typing import Dict, List, Mapping, Optional, Sequence, Set, Tuple

from .core import (AccountState, Bar, BotStrategy, ConfigError, Decision, RiskLimits,
                   position_size)
from .gate import hard_gate
from .registry import register

_COUNTERS = ("accepted", "blocked_correlation", "blocked_total_risk", "blocked_child_dd",
             "blocked_no_stop", "blocked_zero_size", "killed", "child_dd_close")

_PARAMS = ("portfolio_max_drawdown", "max_total_risk", "corr_threshold",
           "per_child_dd_budget")

# The name used for the built-in child when the caller registers none, so a bare governor is
# still a working strategy rather than a no-op.
_DEFAULT_CHILD_NAME = "default"


class _BreakoutChild:
    """Deterministic built-in child used when no child strategy is injected.

    A Donchian-style breakout on the last ``lookback`` bars with an ATR-scaled stop. A pure
    function of the bar history — no clock, no RNG — so the governor stays reproducible.
    """

    name = "portfolio_default_child"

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
        holding = account.position_count() > 0
        if not holding and bar.close > max(b.high for b in window):
            return Decision(action="buy", lots=1.0,
                            stop=bar.close - self.atr_mult * atr,
                            take=bar.close + 2.0 * self.atr_mult * atr,
                            reason="breakout up")
        if not holding and bar.close < min(b.low for b in window):
            return Decision(action="sell", lots=1.0,
                            stop=bar.close + self.atr_mult * atr,
                            take=bar.close - 2.0 * self.atr_mult * atr,
                            reason="breakout down")
        return Decision(action="hold", reason="no setup")


@register
class PortfolioGovernor:
    """Portfolio-level risk overlay over N child strategies. Not a strategy."""

    name = "portfolio_governor"
    limits = RiskLimits()

    def __init__(self, children: Optional[Mapping[str, BotStrategy]] = None,
                 correlations: Optional[Mapping[Tuple[str, str], float]] = None,
                 child_drawdowns: Optional[Mapping[str, float]] = None,
                 portfolio_max_drawdown: float = 0.25,
                 max_total_risk: float = 0.05,
                 corr_threshold: float = 0.7,
                 per_child_dd_budget: float = 0.15,
                 limits: Optional[RiskLimits] = None) -> None:
        self.limits = (limits or RiskLimits()).validate()
        self._validate_bounds(portfolio_max_drawdown, max_total_risk,
                              corr_threshold, per_child_dd_budget)
        self.portfolio_max_drawdown = float(portfolio_max_drawdown)
        self.max_total_risk = float(max_total_risk)
        self.corr_threshold = float(corr_threshold)
        self.per_child_dd_budget = float(per_child_dd_budget)

        self._children: Dict[str, BotStrategy] = {}
        for name, child in (children or {}).items():
            self.add(name, child)

        self._corr: Dict[Tuple[str, str], float] = {}
        for (a, b), value in (correlations or {}).items():
            self._set_corr(a, b, value)

        # Injected per-bot telemetry; observation from the equity path is folded in at runtime.
        self._child_dd: Dict[str, float] = dict(child_drawdowns or {})
        self._child_high: Dict[str, float] = {}
        self._holding: Set[str] = set()
        self._open_risk: Dict[str, float] = {}
        self._killed = False
        self._default_child = _BreakoutChild()
        self._counters: Dict[str, int] = {k: 0 for k in _COUNTERS}

    # ------------------------------------------------------------------ validation

    @staticmethod
    def _validate_bounds(portfolio_max_drawdown: float, max_total_risk: float,
                         corr_threshold: float, per_child_dd_budget: float) -> None:
        if not 0.0 < portfolio_max_drawdown <= 1.0:
            raise ConfigError("portfolio_max_drawdown must be in (0, 1]")
        if not 0.0 < max_total_risk <= 1.0:
            raise ConfigError("max_total_risk must be in (0, 1]")
        if not 0.0 <= corr_threshold <= 1.0:
            raise ConfigError("corr_threshold must be in [0, 1]")
        if not 0.0 < per_child_dd_budget <= 1.0:
            raise ConfigError("per_child_dd_budget must be in (0, 1]")

    @staticmethod
    def _corr_key(a: str, b: str) -> Tuple[str, str]:
        return (a, b) if a <= b else (b, a)

    def _set_corr(self, a: str, b: str, value: float) -> None:
        self._corr[self._corr_key(a, b)] = float(value)

    def _corr_of(self, a: str, b: str) -> float:
        return self._corr.get(self._corr_key(a, b), 0.0)

    # ------------------------------------------------------------------ registration

    def add(self, name: str, child: BotStrategy) -> BotStrategy:
        """Register a child under ``name``. A duplicate name is a config error, not a swap."""
        if not name:
            raise ConfigError("child name must be non-empty")
        if name in self._children:
            raise ConfigError("child %r already registered" % (name,))
        if not hasattr(child, "on_bar"):
            raise ConfigError("child %r has no on_bar method" % (name,))
        self._children[name] = child
        return child

    def _child_names(self) -> List[str]:
        if self._children:
            return list(self._children.keys())
        return [_DEFAULT_CHILD_NAME]

    def _iter_children(self) -> List[Tuple[str, BotStrategy]]:
        if self._children:
            return list(self._children.items())
        return [(_DEFAULT_CHILD_NAME, self._default_child)]

    # ------------------------------------------------------------------ params

    def params(self) -> Dict[str, float]:
        return {"portfolio_max_drawdown": float(self.portfolio_max_drawdown),
                "max_total_risk": float(self.max_total_risk),
                "corr_threshold": float(self.corr_threshold),
                "per_child_dd_budget": float(self.per_child_dd_budget)}

    def set_params(self, params: Dict[str, float]) -> None:
        unknown = set(params) - set(_PARAMS)
        if unknown:
            raise ConfigError("unknown parameter(s): %s" % ", ".join(sorted(unknown)))
        candidate = {k: float(params[k]) for k in _PARAMS if k in params}
        proposal = dict(self.params())
        proposal.update(candidate)
        self._validate_bounds(proposal["portfolio_max_drawdown"], proposal["max_total_risk"],
                              proposal["corr_threshold"], proposal["per_child_dd_budget"])
        for key, value in candidate.items():
            setattr(self, key, value)

    # ------------------------------------------------------------------ stats / lifecycle

    def stats(self) -> Dict[str, int]:
        """Counters for the audit trail. Every key is always present."""
        return dict(self._counters)

    def _count(self, key: str) -> None:
        self._counters[key] = self._counters.get(key, 0) + 1

    def reset(self) -> None:
        """Explicitly clear the kill-switch latch and all derived portfolio state."""
        self._holding = set()
        self._open_risk = {}
        self._child_high = {}
        self._child_dd = {}
        self._killed = False
        for key in self._counters:
            self._counters[key] = 0

    # ------------------------------------------------------------------ portfolio state

    def _breached_children(self) -> Set[str]:
        return set(name for name, dd in self._child_dd.items()
                   if dd >= self.per_child_dd_budget)

    def _correlation_blocked(self, name: str) -> bool:
        for holder in self._holding:
            if holder != name and self._corr_of(holder, name) > self.corr_threshold:
                return True
        return False

    def _observe_holding(self, account: AccountState) -> None:
        """Fold the portfolio equity path into each holding child's drawdown.

        The governor admitted the entry for this child, so attributing the drawdown of the
        open position to it is a fact it knows — not a guess.
        """
        for name in self._holding:
            high = max(self._child_high.get(name, account.equity), account.equity)
            self._child_high[name] = high
            dd = (high - account.equity) / high if high > 0.0 else 0.0
            self._child_dd[name] = max(self._child_dd.get(name, 0.0), dd)

    def allocations(self) -> Dict[str, float]:
        """Each child's currently-permitted scale for NEW exposure, in [0.0, 1.0].

        0.0 when the kill-switch is latched, the child is over its drawdown budget, or it is
        correlated above ``corr_threshold`` with a child that is already holding. Otherwise the
        scale shrinks with how much of the shared ``max_total_risk`` budget is already consumed.
        """
        out: Dict[str, float] = {}
        breached = self._breached_children()
        budget = self.limits.max_risk_per_trade
        for name in self._child_names():
            if self._killed or name in breached or self._correlation_blocked(name):
                out[name] = 0.0
                continue
            other = sum(v for k, v in self._open_risk.items() if k != name)
            remaining = self.max_total_risk - other
            scale = remaining / budget if budget > 0.0 else 0.0
            out[name] = max(0.0, min(1.0, scale))
        return out

    # ------------------------------------------------------------------ strategy

    def _halt_decision(self, account: AccountState) -> Decision:
        reason = ("portfolio kill-switch: drawdown >= %.4f" % self.portfolio_max_drawdown)
        if account.position_count() > 0:
            return Decision(action="close", reason=reason)
        return Decision(action="hold", reason=reason)

    def _admit_entry(self, name: str, bar: Bar, account: AccountState,
                     proposed: Decision) -> Optional[Decision]:
        """Apply the entry filters and size the proposal, or return None to block it."""
        # R4: a stopless entry is a counted block, never a naked fill.
        if proposed.stop is None:
            self._count("blocked_no_stop")
            return None

        stop_distance = abs(bar.close - proposed.stop)
        try:
            # R3: the ONLY sizing helper in the fleet.
            lots = position_size(account.equity, self.limits.max_risk_per_trade,
                                 stop_distance)
        except ConfigError:
            self._count("blocked_zero_size")
            return None
        lots = min(lots, float(self.limits.max_lot))
        if lots <= 0.0:
            self._count("blocked_zero_size")
            return None

        if self._correlation_blocked(name):
            self._count("blocked_correlation")
            return None

        equity = account.equity if account.equity > 0.0 else 0.0
        entry_risk = (lots * stop_distance / equity) if equity > 0.0 else float("inf")
        other = sum(v for k, v in self._open_risk.items() if k != name)
        if other + entry_risk > self.max_total_risk + 1e-12:
            self._count("blocked_total_risk")
            return None

        self._open_risk[name] = entry_risk
        self._holding.add(name)
        self._child_high[name] = max(self._child_high.get(name, equity), equity)
        self._count("accepted")
        return Decision(action=proposed.action, lots=lots, stop=proposed.stop,
                        take=proposed.take,
                        reason="%s | portfolio sized %.2f lots" % (proposed.reason, lots),
                        book_ref=proposed.book_ref)

    def on_bar(self, bar: Bar, history: Sequence[Bar], account: AccountState) -> Decision:
        # R2: the shared hard gate runs FIRST, structurally, before any child is consulted.
        gate = hard_gate(account, self.limits)
        if gate is not None:
            return gate

        # (c) kill-switch — latched once tripped.
        if not self._killed and account.drawdown >= self.portfolio_max_drawdown:
            self._killed = True
            self._count("killed")
        if self._killed:
            return self._halt_decision(account)

        # A flat portfolio carries no open risk and no holders.
        if account.position_count() == 0:
            self._holding = set()
            self._open_risk = {}

        self._observe_holding(account)

        # (a) per-child drawdown budget: flatten a holder that blew its own budget.
        breached = self._breached_children()
        offenders = sorted(self._holding & breached)
        if offenders:
            self._count("child_dd_close")
            return Decision(action="close",
                            reason="child %r breached its drawdown budget %.4f"
                                   % (offenders[0], self.per_child_dd_budget))

        for name, child in self._iter_children():
            proposed = child.on_bar(bar, history, account)
            if proposed.action == "close":
                if name in self._holding:
                    return proposed
                continue
            if proposed.action not in ("buy", "sell"):
                continue
            if name in self._holding:
                continue                      # already holding; the governor never pyramids
            if name in breached:
                self._count("blocked_child_dd")
                continue
            admitted = self._admit_entry(name, bar, account, proposed)
            if admitted is not None:
                return admitted
        return Decision(action="hold", reason="portfolio governor: no admissible entry")
