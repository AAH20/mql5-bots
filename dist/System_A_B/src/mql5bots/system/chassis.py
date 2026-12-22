"""
System A — the governance chassis: ONE runnable algorithmic-trading system.

THE HONEST BOUNDARY, STATED FIRST
    Every strategy this chassis runs is a MEASURED LOSER. Three waves measured the same
    thing: these rules have no edge out of sample. This module builds the SYSTEM AROUND
    them — it does not, and may not, claim an edge for any of them. A system that governs
    losing strategies is still a real system; that is exactly what this is. No number in
    this file is a performance claim.

WHAT THIS IS
    Strategies -> risk governance -> execution -> audit, wired into a single orchestrator:
    one entry point (``Chassis.run``) that runs a PORTFOLIO of strategies under the SHARED
    governance, produces ONE audit chain, and routes every order through ONE gate.

THE CENTRAL GUARANTEE: THE GATE IS UNAVOIDABLE
    An order reaches the broker only through a ``GateReceipt`` minted by
    ``GovernanceGate``. The receipt is bound to its exact order fields and to a per-instance
    secret, and it is one-time. The broker refuses:

      * anything that is not a ``GateReceipt`` (a raw order, a dict, ``None``);
      * a receipt whose tag does not verify under the broker's secret (a FORGED receipt);
      * a receipt whose sequence number was already spent (a REPLAYED receipt);
      * a receipt minted by a DIFFERENT chassis's gate (a foreign receipt).

    Strategies never receive the broker or the gate. ``on_bar`` is handed a read-only
    ``AccountState`` and returns a ``Decision``; the chassis — and nothing else — decides
    whether that decision may reach the broker. ``tests/test_system_a_chassis.py`` ATTEMPTS
    each of the bypass vectors above and each attempt must FAIL.

WHAT THIS IS NOT
    * Not a signal, not an EA, not a strategy. It invents no direction.
    * Not a performance claim. It reports the honest, governed state of a portfolio of
      losing rules.
    * Not a live-trading path. It is a deterministic, in-process simulation over a bar
      series; no order is ever sent to a broker, demo or live.

Provenance: the gate/close/resize discipline follows ``mql5bots.gate`` and
``mql5bots.risk_governor`` (Book A §6.3 Trading account information, §6.4 Creating Expert
Advisors); the portfolio caps mirror ``mql5bots.portfolio_governor``; the hash chain is
``mql5bots.evidence.audit_chain``.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple, Type, Union

from mql5bots.core import (AccountState, Bar, BotError, BotStrategy, ConfigError, Decision,
                           Position, RiskLimits, position_size)
from mql5bots.evidence.audit_chain import AuditChain
from mql5bots.gate import hard_gate
from mql5bots.registry import all_strategies

# The six registered fleet strategies that make up the default portfolio. Every one of them
# is a measured loser (or, for the tooling entries, not a signal at all) — see
# docs/WITHHELD_AND_WHY.md. Listing them here is a wiring choice, never an endorsement.
DEFAULT_PORTFOLIO: Tuple[str, ...] = (
    "risk_governor",
    "onnx_bridge",
    "execution_almgren_chriss",
    "audit_trail",
    "news_guard",
    "quote_ladder",
)

_STRATEGY_KEYS = ("accepted", "blocked_drawdown", "blocked_daily_loss",
                  "blocked_max_positions", "blocked_correlation", "blocked_total_risk",
                  "blocked_no_stop", "blocked_zero_size", "blocked_hold",
                  "blocked_strategy_dd", "blocked_kill", "closed", "killed")


# --------------------------------------------------------------------------- errors


class GateBypassError(BotError):
    """An order attempted to reach the broker without a valid gate receipt.

    This is the failure mode the whole chassis exists to prevent. It is raised by the
    broker, never swallowed, and never converted into a silent no-op.
    """


# --------------------------------------------------------------------------- the receipt


def _tag(secret: bytes, payload: Dict[str, Any]) -> str:
    """HMAC-SHA256 tag over a canonical payload, keyed by the chassis's secret."""
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hmac.new(secret, blob.encode("utf-8"), hashlib.sha256).hexdigest()


@dataclass(frozen=True)
class GateReceipt:
    """The one thing that may reach the broker. Minted only by a ``GovernanceGate``.

    The receipt IS the order: its fields describe exactly what was approved. It is frozen,
    so any attempt to change a field produces a new object whose tag no longer verifies.
    ``seq`` is a per-gate counter and is spent on first use, so a receipt is one-time.
    """

    strategy: str
    action: str
    lots: float
    stop: Optional[float]
    take: Optional[float]
    price: float
    seq: int
    tag: str = ""

    def payload(self) -> Dict[str, Any]:
        """The fields the tag commits to. Excludes the tag itself."""
        return {"strategy": self.strategy, "action": self.action, "lots": self.lots,
                "stop": self.stop, "take": self.take, "price": self.price, "seq": self.seq}

    def as_dict(self) -> Dict[str, Any]:
        body = dict(self.payload())
        body["tag"] = self.tag
        return body


@dataclass(frozen=True)
class Order:
    """A gated order that reached the broker. Only the broker constructs one."""

    strategy: str
    action: str
    lots: float
    stop: Optional[float]
    take: Optional[float]
    price: float
    seq: int

    def as_dict(self) -> Dict[str, Any]:
        return {"strategy": self.strategy, "action": self.action, "lots": self.lots,
                "stop": self.stop, "take": self.take, "price": self.price, "seq": self.seq}


# --------------------------------------------------------------------------- the broker


class Broker:
    """The execution sink. There is exactly ONE way in: a valid ``GateReceipt``.

    The broker holds the same secret as the gate that mints receipts for it. It verifies
    every receipt before recording an order, and it records nothing on a refusal. It is
    deliberately kept inspectable (``orders``) so a test can prove that a blocked decision
    left ZERO orders behind.
    """

    def __init__(self, secret: bytes) -> None:
        if not isinstance(secret, (bytes, bytearray)) or not secret:
            raise ConfigError("broker secret must be non-empty bytes")
        self._secret = bytes(secret)
        self._spent: set = set()
        self.orders: List[Order] = []
        # Every refusal is recorded, never swallowed — the refusal log is evidence.
        self.refusals: List[str] = []

    def _refuse(self, reason: str) -> "GateBypassError":
        self.refusals.append(reason)
        return GateBypassError(reason)

    def _verify(self, receipt: Any) -> GateReceipt:
        if not isinstance(receipt, GateReceipt):
            raise self._refuse(
                "broker refuses %r: an order reaches the broker only as a GateReceipt "
                "minted by the gate" % (type(receipt).__name__,))
        expected = _tag(self._secret, receipt.payload())
        if not hmac.compare_digest(expected, receipt.tag):
            raise self._refuse(
                "broker refuses a receipt whose tag does not verify: this receipt was not "
                "minted by this gate (forged or foreign)")
        if receipt.seq in self._spent:
            raise self._refuse(
                "broker refuses receipt seq %d: it has already been spent — receipts are "
                "one-time" % receipt.seq)
        return receipt

    def send(self, receipt: Any) -> Order:
        """Record a gated order. Raises ``GateBypassError`` on any bypass attempt."""
        verified = self._verify(receipt)
        self._spent.add(verified.seq)
        order = Order(verified.strategy, verified.action, verified.lots, verified.stop,
                      verified.take, verified.price, verified.seq)
        self.orders.append(order)
        return order


# --------------------------------------------------------------------------- gate outcome


@dataclass(frozen=True)
class GateOutcome:
    """The gate's verdict on one proposed decision."""

    approved: bool
    reason: str
    receipt: Optional[GateReceipt] = None


# --------------------------------------------------------------------------- the gate


class GovernanceGate:
    """The SHARED gate. The only object that may mint a ``GateReceipt``.

    It runs the fleet's hard gate FIRST, then the portfolio-level caps that no single
    strategy can see: a position-count limit, a correlation cap, a total-open-risk cap, a
    per-strategy drawdown budget, and a latched kill-switch. An entry is sized through the
    fleet's only sizing helper and clamped to ``max_lot``. A stopless entry is a block.
    """

    name = "governance_gate"

    def __init__(self, limits: Optional[RiskLimits] = None, *,
                 secret: Optional[bytes] = None,
                 portfolio_max_drawdown: float = 0.25,
                 max_total_risk: float = 0.05,
                 corr_threshold: float = 0.7,
                 per_strategy_dd_budget: float = 0.15) -> None:
        self.limits = (limits or RiskLimits()).validate()
        self._validate_bounds(portfolio_max_drawdown, max_total_risk, corr_threshold,
                              per_strategy_dd_budget)
        self.portfolio_max_drawdown = float(portfolio_max_drawdown)
        self.max_total_risk = float(max_total_risk)
        self.corr_threshold = float(corr_threshold)
        self.per_strategy_dd_budget = float(per_strategy_dd_budget)
        self._secret = bytes(secret) if secret is not None else os.urandom(32)

        self._holding: set = set()
        self._open_risk: Dict[str, float] = {}
        self._strategy_high: Dict[str, float] = {}
        self._strategy_dd: Dict[str, float] = {}
        self._corr: Dict[Tuple[str, str], float] = {}
        self._killed = False
        self._seq = 0
        self._counters: Dict[str, int] = {k: 0 for k in _STRATEGY_KEYS}

    # ------------------------------------------------------------------ validation

    @staticmethod
    def _validate_bounds(portfolio_max_drawdown: float, max_total_risk: float,
                         corr_threshold: float, per_strategy_dd_budget: float) -> None:
        if not 0.0 < portfolio_max_drawdown <= 1.0:
            raise ConfigError("portfolio_max_drawdown must be in (0, 1]")
        if not 0.0 < max_total_risk <= 1.0:
            raise ConfigError("max_total_risk must be in (0, 1]")
        if not 0.0 <= corr_threshold <= 1.0:
            raise ConfigError("corr_threshold must be in [0, 1]")
        if not 0.0 < per_strategy_dd_budget <= 1.0:
            raise ConfigError("per_strategy_dd_budget must be in (0, 1]")

    # ------------------------------------------------------------------ bookkeeping

    def stats(self) -> Dict[str, int]:
        """Counters for the audit trail. Every key is always present."""
        return dict(self._counters)

    def _count(self, key: str) -> None:
        self._counters[key] = self._counters.get(key, 0) + 1

    def reset(self) -> None:
        """Clear the kill-switch latch and all derived portfolio state."""
        self._holding = set()
        self._open_risk = {}
        self._strategy_high = {}
        self._strategy_dd = {}
        self._killed = False
        for key in self._counters:
            self._counters[key] = 0

    def set_correlation(self, a: str, b: str, value: float) -> None:
        key = (a, b) if a <= b else (b, a)
        self._corr[key] = float(value)

    def _corr_of(self, a: str, b: str) -> float:
        return self._corr.get((a, b) if a <= b else (b, a), 0.0)

    def _correlation_blocked(self, strategy: str) -> bool:
        for holder in self._holding:
            if holder != strategy and self._corr_of(holder, strategy) > self.corr_threshold:
                return True
        return False

    def observe(self, account: AccountState) -> None:
        """Fold the equity path into each holding strategy's drawdown.

        The gate admitted the entry, so attributing the move to that strategy is a fact it
        knows — not a guess.
        """
        for name in self._holding:
            high = max(self._strategy_high.get(name, account.equity), account.equity)
            self._strategy_high[name] = high
            dd = (high - account.equity) / high if high > 0.0 else 0.0
            self._strategy_dd[name] = max(self._strategy_dd.get(name, 0.0), dd)

    def release(self, strategy: str) -> None:
        """A strategy's position has closed: it no longer holds or carries open risk."""
        self._holding.discard(strategy)
        self._open_risk.pop(strategy, None)

    # ------------------------------------------------------------------ minting

    def _mint(self, strategy: str, action: str, lots: float, stop: Optional[float],
              take: Optional[float], price: float) -> GateReceipt:
        self._seq += 1
        seq = self._seq
        payload = {"strategy": strategy, "action": action, "lots": float(lots),
                   "stop": stop, "take": take, "price": float(price), "seq": seq}
        return GateReceipt(strategy=strategy, action=action, lots=float(lots), stop=stop,
                           take=take, price=float(price), seq=seq,
                           tag=_tag(self._secret, payload))

    def _approve(self, strategy: str, action: str, lots: float, stop: Optional[float],
                 take: Optional[float], price: float, reason: str) -> GateOutcome:
        receipt = self._mint(strategy, action, lots, stop, take, price)
        return GateOutcome(True, reason, receipt)

    # ------------------------------------------------------------------ the decision

    def evaluate(self, strategy: str, decision: Decision, account: AccountState,
                 bar: Bar) -> GateOutcome:
        """Judge one proposed decision. Approved -> a receipt; otherwise a named block."""
        if not isinstance(decision, Decision):
            raise ConfigError("the gate judges Decision objects, got %r"
                              % type(decision).__name__)
        price = float(bar.close)
        holding = strategy in self._holding

        # 1. the fleet's shared hard gate runs FIRST, before anything else.
        gated = hard_gate(account, self.limits)
        if gated is not None:
            if gated.action == "close" and holding:
                return self._approve_close(strategy, price, gated.reason)
            self._count("blocked_drawdown" if "drawdown" in gated.reason
                        else "blocked_daily_loss")
            return GateOutcome(False, gated.reason)

        # 2. the portfolio kill-switch — latched once tripped.
        if not self._killed and account.drawdown >= self.portfolio_max_drawdown:
            self._killed = True
            self._count("killed")
        if self._killed:
            if holding:
                return self._approve_close(strategy, price, "portfolio kill-switch")
            self._count("blocked_kill")
            return GateOutcome(False, "portfolio kill-switch latched")

        # 3. the per-strategy drawdown budget: stand the offender down (and flatten it).
        if self._strategy_dd.get(strategy, 0.0) >= self.per_strategy_dd_budget:
            if holding:
                return self._approve_close(strategy, price, "strategy drawdown budget")
            self._count("blocked_strategy_dd")
            return GateOutcome(False, "strategy %r breached its drawdown budget %.4f"
                                      % (strategy, self.per_strategy_dd_budget))

        # 4. a close reaches the broker only for a strategy that actually holds.
        if decision.action == "close":
            if holding:
                return self._approve_close(strategy, price, decision.reason)
            self._count("blocked_hold")
            return GateOutcome(False, "close with no open position")

        # 5. hold is a non-order: it never carries a receipt.
        if decision.action not in ("buy", "sell"):
            self._count("blocked_hold")
            return GateOutcome(False, decision.reason or "hold")

        # 6. position-count cap (shared across the portfolio).
        if account.position_count() >= self.limits.max_positions:
            self._count("blocked_max_positions")
            return GateOutcome(False, "position limit %d reached" % self.limits.max_positions)

        # 7. correlation cap: two "independent" strategies that are the same bet are one.
        if self._correlation_blocked(strategy):
            self._count("blocked_correlation")
            return GateOutcome(False, "correlated above %.2f with a holder" % self.corr_threshold)

        # 8. stop-always: a stopless entry is a counted block, never a naked fill.
        if decision.stop is None:
            self._count("blocked_no_stop")
            return GateOutcome(False, "entry without stop rejected")

        # 9. risk-based sizing through the fleet's only sizing helper, clamped to max_lot.
        stop_distance = abs(price - decision.stop)
        try:
            lots = position_size(account.equity, self.limits.max_risk_per_trade, stop_distance)
        except ConfigError:
            self._count("blocked_zero_size")
            return GateOutcome(False, "zero stop distance")
        lots = min(lots, float(self.limits.max_lot))
        if lots <= 0.0:
            self._count("blocked_zero_size")
            return GateOutcome(False, "risk budget sizes to zero lots")

        # 10. total-open-risk cap: N strategies may not each size as if they were alone.
        equity = account.equity if account.equity > 0.0 else 0.0
        entry_risk = (lots * stop_distance / equity) if equity > 0.0 else float("inf")
        other = sum(v for k, v in self._open_risk.items() if k != strategy)
        if other + entry_risk > self.max_total_risk + 1e-12:
            self._count("blocked_total_risk")
            return GateOutcome(False, "total open risk cap %.4f" % self.max_total_risk)

        self._holding.add(strategy)
        self._open_risk[strategy] = entry_risk
        self._count("accepted")
        return self._approve(strategy, decision.action, lots, decision.stop, decision.take,
                             price, "%s | gated %.2f lots" % (decision.reason, lots))

    def _approve_close(self, strategy: str, price: float, reason: str) -> GateOutcome:
        self._count("closed")
        return self._approve(strategy, "close", 0.0, None, None, price, reason)


# --------------------------------------------------------------------------- run result


@dataclass
class RunResult:
    """The honest summary of one governed portfolio run."""

    bars: int
    strategies: List[str]
    orders: int
    approvals: int
    blocks: int
    refusals: int
    final_equity: float
    chain_ok: bool
    chain_len: int
    gate_stats: Dict[str, int] = field(default_factory=dict)

    def summary(self) -> str:  # pragma: no cover - display only
        return ("chassis: strategies=%d orders=%d approvals=%d blocks=%d "
                "final_equity=%.2f chain_ok=%s chain_len=%d"
                % (len(self.strategies), self.orders, self.approvals, self.blocks,
                   self.final_equity, self.chain_ok, self.chain_len))


# --------------------------------------------------------------------------- the chassis


class Chassis:
    """ONE runnable system: a portfolio of strategies under shared governance.

    The chassis owns the gate, the broker and the audit chain. It is the ONLY object that
    calls the broker. A strategy is handed ``(bar, history, account)`` and returns a
    ``Decision``; it never sees the gate or the broker, so it has no path to the market that
    does not pass through ``GovernanceGate.evaluate``.
    """

    def __init__(self, strategies: Optional[Sequence[Union[str, Type, BotStrategy]]] = None,
                 limits: Optional[RiskLimits] = None, *,
                 start_equity: float = 10_000.0, spread: float = 0.0,
                 bars_per_day: int = 24,
                 correlations: Optional[Dict[Tuple[str, str], float]] = None,
                 portfolio_max_drawdown: float = 0.25,
                 max_total_risk: float = 0.05,
                 corr_threshold: float = 0.7,
                 per_strategy_dd_budget: float = 0.15) -> None:
        if start_equity <= 0.0:
            raise ConfigError("start_equity must be > 0")
        if spread < 0.0:
            raise ConfigError("spread must be >= 0")
        if bars_per_day < 1:
            raise ConfigError("bars_per_day must be >= 1")

        self._secret = os.urandom(32)
        self.gate = GovernanceGate(
            limits, secret=self._secret,
            portfolio_max_drawdown=portfolio_max_drawdown,
            max_total_risk=max_total_risk, corr_threshold=corr_threshold,
            per_strategy_dd_budget=per_strategy_dd_budget)
        self.broker = Broker(self._secret)
        self.chain = AuditChain()

        self._strategies: "OrderedDict[str, BotStrategy]" = OrderedDict()
        for item in (strategies if strategies is not None else DEFAULT_PORTFOLIO):
            self._add(item)
        if not self._strategies:
            raise ConfigError("the chassis needs at least one strategy")

        for (a, b), value in (correlations or {}).items():
            self.gate.set_correlation(a, b, value)

        self._start_equity = float(start_equity)
        self._equity = float(start_equity)
        self._peak = float(start_equity)
        self._day_start = float(start_equity)
        self._spread = float(spread)
        self._bars_per_day = int(bars_per_day)
        self._positions: Dict[str, Position] = {}
        self._history: List[Bar] = []
        self._last_price = float(start_equity)
        self._approvals = 0
        self._blocks = 0

    # ------------------------------------------------------------------ wiring

    def _resolve(self, item: Union[str, Type, BotStrategy]) -> BotStrategy:
        """A name, a class or an instance -> an instantiated strategy."""
        if isinstance(item, str):
            cls = all_strategies().get(item)
            if cls is None:
                raise ConfigError("unknown strategy %r" % (item,))
            return cls()
        if isinstance(item, type):
            return item()
        return item

    def _add(self, item: Union[str, Type, BotStrategy]) -> None:
        strat = self._resolve(item)
        name = getattr(strat, "name", None)
        if not name:
            raise ConfigError("a strategy must expose a non-empty .name")
        if name in self._strategies:
            raise ConfigError("duplicate strategy name %r in the portfolio" % (name,))
        if not hasattr(strat, "on_bar"):
            raise ConfigError("strategy %r has no on_bar method" % (name,))
        self._strategies[name] = strat

    def add(self, item: Union[str, Type, BotStrategy]) -> BotStrategy:
        """Add a strategy to the running portfolio. Returns the instance."""
        self._add(item)
        return self._strategies[next(reversed(self._strategies))]

    def strategies(self) -> List[str]:
        return list(self._strategies.keys())

    # ------------------------------------------------------------------ account / book

    def _mtm(self, price: float) -> float:
        """Equity marked to market at ``price`` (realised equity + open unrealised)."""
        unrealized = sum(p.unrealized(price) for p in self._positions.values())
        return self._equity + unrealized

    def _account(self, price: float) -> AccountState:
        return AccountState(balance=self._equity, equity=self._mtm(price),
                            day_start_equity=self._day_start,
                            positions=list(self._positions.values()),
                            peak_equity=self._peak)

    def _settle(self, bar: Bar) -> None:
        """Check every open position against this bar's range (stops are intrabar)."""
        for name in list(self._positions):
            pos = self._positions[name]
            hit: Optional[float] = None
            if pos.side == "buy":
                if pos.stop is not None and bar.low <= pos.stop:
                    hit = min(pos.stop, bar.open)      # a gap fills worse than the stop
                elif pos.take is not None and bar.high >= pos.take:
                    hit = pos.take
            else:
                if pos.stop is not None and bar.high >= pos.stop:
                    hit = max(pos.stop, bar.open)
                elif pos.take is not None and bar.low <= pos.take:
                    hit = pos.take
            if hit is not None:
                self._close_position(name, hit)

    def _close_position(self, name: str, price: float) -> None:
        pos = self._positions.pop(name)
        cost = self._spread * pos.lots
        self._equity += pos.unrealized(price) - cost
        self._peak = max(self._peak, self._equity)
        self.gate.release(name)

    def _apply(self, order: Order, bar: Bar) -> None:
        if order.action in ("buy", "sell"):
            if order.strategy in self._positions:
                return                                 # no pyramiding
            self._equity -= self._spread * order.lots
            self._positions[order.strategy] = Position(
                symbol="FIXTURE", side=order.action, lots=order.lots, entry=order.price,
                stop=order.stop, take=order.take, ticket=order.seq)
        elif order.action == "close":
            if order.strategy in self._positions:
                self._close_position(order.strategy, bar.close)

    # ------------------------------------------------------------------ the one path

    def _route(self, receipt: GateReceipt) -> Order:
        """The ONLY call to the broker in this module. Everything else is a block."""
        return self.broker.send(receipt)

    # ------------------------------------------------------------------ run

    def step(self, bar: Bar) -> None:
        """One bar: settle, then let each strategy propose, gated, through the one path."""
        self._settle(bar)
        self._last_price = float(bar.close)
        self._peak = max(self._peak, self._mtm(bar.close))

        for name, strat in self._strategies.items():
            account = self._account(bar.close)
            self.gate.observe(account)
            decision = strat.on_bar(bar, self._history, account)
            outcome = self.gate.evaluate(name, decision, account, bar)
            self.chain.append({"event": "gate", "strategy": name, "action": decision.action,
                               "approved": outcome.approved, "reason": outcome.reason})
            if outcome.approved:
                self._approvals += 1
                order = self._route(outcome.receipt)
                self.chain.append({"event": "fill", "strategy": name,
                                   "order": order.as_dict()})
                self._apply(order, bar)
            else:
                self._blocks += 1
        self._history.append(bar)

    def run(self, bars: Sequence[Bar]) -> RunResult:
        """Run the whole portfolio over a bar series. Returns the honest summary."""
        for i, bar in enumerate(bars):
            self.step(bar)
            if (i + 1) % self._bars_per_day == 0:
                self._day_start = self._mtm(bar.close)
        return self.result()

    def result(self) -> RunResult:
        ok = self.chain.verify()
        return RunResult(bars=len(self._history), strategies=self.strategies(),
                         orders=len(self.broker.orders), approvals=self._approvals,
                         blocks=self._blocks, refusals=len(self.broker.refusals),
                         final_equity=self._mtm(self._last_price), chain_ok=ok,
                         chain_len=len(self.chain), gate_stats=self.gate.stats())

    # ------------------------------------------------------------------ integrity helpers

    def gate_events(self) -> List[Dict[str, Any]]:
        """Every gate verdict in the single audit chain, in order."""
        return [r["payload"] for r in self.chain.to_list()
                if r["payload"].get("event") == "gate"]

    def fill_events(self) -> List[Dict[str, Any]]:
        """Every fill in the single audit chain, in order."""
        return [r["payload"] for r in self.chain.to_list()
                if r["payload"].get("event") == "fill"]


def build_default_portfolio() -> Chassis:
    """A chassis over the six registered fleet strategies, under default governance.

    Every one of those strategies is a measured loser. This factory wires them so the
    SYSTEM can be run and inspected; it asserts nothing about their return.
    """
    return Chassis(list(DEFAULT_PORTFOLIO))


# --------------------------------------------------------------------------- the long horizon
#
# THE LONG-HORIZON VERDICT, CARRIED INSIDE THE PRODUCT.
#
# The 14 bots were re-measured over the longest horizon the evidence supports — the 6 FX bots on
# the full span the MT5 Strategy Tester actually serves (EURUSD/GBPJPY 1999-2026 = 28 measured
# years; XAUUSD 2004-2026 = 23, its 1999-2003 MISSING), and the 8 DCC phase signals over a
# 30.69-year common window (1996-02-02 -> 2026-10-12). Before this section the chassis carried
# only the 6-year verdict and knew nothing about that evidence. This section puts it inside the
# product so the system can state, in product, why it withholds what it withholds.
#
# THIS IS A REPORTING SURFACE. It reports; it does not re-tune any bot and it is not a search for
# an edge. No performance claim: every one of the 14 stays WITHHELD — each is a measured loser
# over its longest horizon, exactly as it was over the shorter ones.
#
# Two semantics are load-bearing and must survive any reader:
#   * ``None`` means NOT MEASURED, never ``0``. Apex_QuoteLadder opened ZERO trades in all 28
#     measured years, so its net is None — an EMPTY BOOK, not a flat year. A renderer that prints
#     0.00 for it is a defect, and ``tests/test_chassis_30y.py`` catches exactly that.
#   * A MISSING year is not a loss. Apex_GoldTrend has no XAUUSD data before 2004, so its
#     denominator is 23, never 28 — dividing by 28 would count an absent year as a losing one.
#
# The DCC run is PRICE-ONLY: its record says ``labelling.variant = "PRICE-ONLY"`` (the 8 engines
# read only daily OHLCV; no filing input exists before 2020-02-14), so anything that reports it
# must carry that label. A filing-driven variant does not exist in that codebase — NOT MEASURED,
# not zero.

FX_FEED = "MT5 Strategy Tester Model=1 (1-minute OHLC, bar-modelled) -- NOT a tick feed"
FX_LEVERAGE = "1:1"
FX_DEPOSIT_USD = 10000.0


@dataclass(frozen=True)
class HorizonRecord:
    """One bot's measured state over its LONG horizon.

    ``net_usd is None`` means NOT MEASURED (an empty book), never a measured ``0``. ``missing_years``
    are years the tester served NO data for — absence of data, never a loss — and they are excluded
    from ``years_measured``, so the positive-year denominator is the measured count, not the span.
    """

    bot: str
    symbol: str
    timeframe: str
    years_measured: int
    first_year: int
    last_year: int
    net_usd: Optional[float]
    positive_years: Optional[int]
    worst_maxdd_usd: Optional[float]
    worst_maxdd_pct: Optional[float]
    trades: int
    missing_years: Tuple[int, ...] = ()
    withheld_reason: str = ""

    @property
    def measured(self) -> bool:
        """True only when a P&L was actually measured. An empty book is NOT MEASURED."""
        return self.net_usd is not None

    def positive_year_ratio(self) -> Optional[str]:
        """``positive/measured`` — the denominator is the MEASURED count, never the full span."""
        if self.positive_years is None:
            return None
        return "%d/%d" % (self.positive_years, self.years_measured)

    def as_dict(self) -> Dict[str, Any]:
        return {"bot": self.bot, "symbol": self.symbol, "timeframe": self.timeframe,
                "years_measured": self.years_measured,
                "served": "%d-%d" % (self.first_year, self.last_year),
                "net_usd": self.net_usd, "positive_years": self.positive_years,
                "positive_year_ratio": self.positive_year_ratio(),
                "worst_maxdd_usd": self.worst_maxdd_usd, "worst_maxdd_pct": self.worst_maxdd_pct,
                "trades": self.trades, "missing_years": list(self.missing_years),
                "measured": self.measured, "withheld_reason": self.withheld_reason}


# The 6 FX strategy bots over the tester's full served horizon. Every net is read from the
# per-year .htm reports; the machine-readable record is out/wave_30y/Y1.json. Each stays WITHHELD.
FX_LONG_HORIZON: Tuple[HorizonRecord, ...] = (
    HorizonRecord(
        bot="Apex_FadeExtreme", symbol="EURUSD", timeframe="H1",
        years_measured=28, first_year=1999, last_year=2026,
        net_usd=-14235.04, positive_years=5, worst_maxdd_usd=2052.08, worst_maxdd_pct=20.02,
        trades=11721,
        withheld_reason="net -14,235.04 USD over 28 measured years, positive in only 5/28 "
                        "(11,721 trades); the sign is exposed to cost — a bar-modelled feed "
                        "understates it — and the 6-year TEST pass was a window artefact",
    ),
    HorizonRecord(
        bot="Apex_GoldTrend", symbol="XAUUSD", timeframe="H4",
        years_measured=23, first_year=2004, last_year=2026,
        net_usd=2011.35, positive_years=11, worst_maxdd_usd=1412.86, worst_maxdd_pct=13.76,
        trades=2767, missing_years=(1999, 2000, 2001, 2002, 2003),
        withheld_reason="net +2,011.35 USD over 23 measured years (1999-2003 MISSING — no XAUUSD "
                        "data, not losses), positive in only 11/23; the churn fix removed a "
                        "net-positive behaviour, it supplied no edge",
    ),
    HorizonRecord(
        bot="Apex_VolExpansion", symbol="GBPJPY", timeframe="H1",
        years_measured=28, first_year=1999, last_year=2026,
        net_usd=1418.37, positive_years=14, worst_maxdd_usd=1772.19, worst_maxdd_pct=17.72,
        trades=433,
        withheld_reason="net +1,418.37 USD over 28 measured years, positive in only 14/28; no "
                        "variant beats the unmodified baseline net of cost",
    ),
    HorizonRecord(
        bot="Apex_SessionBreak", symbol="EURUSD", timeframe="H1",
        years_measured=28, first_year=1999, last_year=2026,
        net_usd=-6204.83, positive_years=7, worst_maxdd_usd=1155.27, worst_maxdd_pct=11.52,
        trades=5922,
        withheld_reason="net -6,204.83 USD over 28 measured years, positive in only 7/28",
    ),
    HorizonRecord(
        bot="Apex_ExecutionAC", symbol="EURUSD", timeframe="H1",
        years_measured=28, first_year=1999, last_year=2026,
        net_usd=1459.98, positive_years=12, worst_maxdd_usd=1821.33, worst_maxdd_pct=18.21,
        trades=3386,
        withheld_reason="net +1,459.98 USD over 28 measured years, positive in only 12/28; not a "
                        "strategy (unconditional per-bar buy) — withheld as a strategy",
    ),
    HorizonRecord(
        bot="Apex_QuoteLadder", symbol="EURUSD", timeframe="H1",
        years_measured=28, first_year=1999, last_year=2026,
        net_usd=None, positive_years=None, worst_maxdd_usd=None, worst_maxdd_pct=None,
        trades=0,
        withheld_reason="opened 0 trades in all 28 measured years — an EMPTY BOOK, so its net is "
                        "NOT MEASURED, never 0",
    ),
)

# The 8 DCC phase signals over their longest COMMON window. PRICE-ONLY: the engines read only daily
# OHLCV and no filing input exists before 2020-02-14, so this is never the filing-driven signal.
DCC_WINDOW = "1996-02-02 -> 2026-10-12"
DCC_YEARS = 30.69
DCC_BASIS = "TOTAL RETURN (dividends reinvested)"
DCC_VARIANT = "PRICE-ONLY"
DCC_SIGNAL_COUNT = 8
DCC_NEGATIVE_IR_COUNT = 8                 # all 8 negative IR at every cost level tested
DCC_NEGATIVE_ABSOLUTE_AT_MEASURED_COST = 6  # 6 of 8 negative in absolute terms at 22.185 bps
DCC_MEASURED_COST_BPS = 22.185
DCC_WITHHELD_REASON = ("all 8 phase signals have a NEGATIVE information ratio against their own "
                       "buy-and-hold over 30.69 years, at every cost level tested (PRICE-ONLY); "
                       "6 of 8 are negative in absolute terms at the measured 22.185 bps")


def long_horizon_verdict() -> Dict[str, Any]:
    """The full long-horizon verdict: the 6 FX bots AND the 8 DCC signals — all 14 WITHHELD.

    A reporting surface. It carries each bot's measured state and the reason it is withheld; it
    re-tunes nothing and claims no performance. ``net_usd is None`` (QuoteLadder) is NOT MEASURED.
    """
    return {
        "fx": {
            "feed": FX_FEED,
            "leverage": FX_LEVERAGE,
            "deposit_usd": FX_DEPOSIT_USD,
            "records": [r.as_dict() for r in FX_LONG_HORIZON],
        },
        "dcc": {
            "window": DCC_WINDOW,
            "years": DCC_YEARS,
            "basis": DCC_BASIS,
            "variant": DCC_VARIANT,
            "signal_count": DCC_SIGNAL_COUNT,
            "negative_ir_count": DCC_NEGATIVE_IR_COUNT,
            "negative_absolute_at_measured_cost": DCC_NEGATIVE_ABSOLUTE_AT_MEASURED_COST,
            "measured_cost_bps": DCC_MEASURED_COST_BPS,
            "withheld_reason": DCC_WITHHELD_REASON,
        },
        "withheld_count": len(FX_LONG_HORIZON) + DCC_SIGNAL_COUNT,
        "all_withheld": True,
    }
