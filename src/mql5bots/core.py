"""
Frozen shared interfaces for the mql5-bots fleet.

WHY THIS FILE EXISTS: with N agents writing in parallel, any interface left to prose is
invented N different ways and the wave yields N incompatible halves. Every agent imports
from here and must not redefine these types.

Python 3.9-compatible annotations only (typing.Optional / typing.Tuple, never `X | None`).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Protocol, Sequence, Tuple

# --------------------------------------------------------------------------- errors


class BotError(Exception):
    """Base class for every error raised by this package."""


class RiskBreach(BotError):
    """A proposed decision would violate a hard risk limit. Never swallowed silently."""


class UnsupportedSymbol(BotError):
    """The strategy was handed an instrument it does not trade."""


class ConfigError(BotError):
    """Invalid parameters or limits."""


# --------------------------------------------------------------------------- market data


@dataclass(frozen=True)
class Tick:
    """A single quote. `spread` is ask-bid and is never assumed zero in tests."""

    time: int
    bid: float
    ask: float
    volume: float = 0.0

    @property
    def mid(self) -> float:
        return (self.bid + self.ask) / 2.0

    @property
    def spread(self) -> float:
        return self.ask - self.bid


@dataclass(frozen=True)
class Bar:
    """An OHLC bar. `tick_volume` is used for participation caps."""

    time: int
    open: float
    high: float
    low: float
    close: float
    tick_volume: float = 0.0

    def __post_init__(self) -> None:
        if self.high < self.low:
            raise ValueError("bar high < low: %r" % (self,))
        if not (self.low <= self.open <= self.high) or not (self.low <= self.close <= self.high):
            raise ValueError("bar open/close outside [low, high]: %r" % (self,))


# --------------------------------------------------------------------------- account & risk


@dataclass(frozen=True)
class RiskLimits:
    """Hard limits. A strategy may be more conservative, never less."""

    max_risk_per_trade: float = 0.01
    max_drawdown: float = 0.20
    max_positions: int = 3
    max_daily_loss: float = 0.05
    max_lot: float = 1.0

    def validate(self) -> "RiskLimits":
        if not 0.0 < self.max_risk_per_trade <= 0.05:
            raise ConfigError("max_risk_per_trade must be in (0, 0.05]")
        if not 0.0 < self.max_drawdown <= 1.0:
            raise ConfigError("max_drawdown must be in (0, 1]")
        if self.max_positions < 1:
            raise ConfigError("max_positions must be >= 1")
        if not 0.0 < self.max_daily_loss <= 1.0:
            raise ConfigError("max_daily_loss must be in (0, 1]")
        if self.max_lot <= 0.0:
            raise ConfigError("max_lot must be > 0")
        return self


@dataclass
class Position:
    """An open position. `stop` is mandatory for every position the fleet opens."""

    symbol: str
    side: str          # 'buy' | 'sell'
    lots: float
    entry: float
    stop: Optional[float] = None
    take: Optional[float] = None
    ticket: int = 0

    def unrealized(self, price: float) -> float:
        direction = 1.0 if self.side == "buy" else -1.0
        return direction * (price - self.entry) * self.lots


@dataclass
class AccountState:
    """Broker account snapshot passed to every decision."""

    balance: float
    equity: float
    day_start_equity: float
    positions: List[Position] = field(default_factory=list)
    peak_equity: Optional[float] = None

    def __post_init__(self) -> None:
        if self.peak_equity is None:
            self.peak_equity = max(self.equity, self.balance)

    @property
    def drawdown(self) -> float:
        peak = self.peak_equity or self.equity or 1.0
        return max(0.0, (peak - self.equity) / peak)

    @property
    def daily_loss(self) -> float:
        base = self.day_start_equity or self.equity or 1.0
        return max(0.0, (base - self.equity) / base)

    def position_count(self, symbol: Optional[str] = None) -> int:
        if symbol is None:
            return len(self.positions)
        return sum(1 for p in self.positions if p.symbol == symbol)


# --------------------------------------------------------------------------- provenance


@dataclass(frozen=True)
class BookRef:
    """Provenance pointer into the local book corpus at ~/knowledge/mql5-books.

    Every strategy cites the section it implements, so a claim can be traced to a page
    instead of a recollection. `doc` is 'mql5' or 'nn'.
    """

    doc: str
    heading: str
    page: int

    def __str__(self) -> str:  # pragma: no cover - display only
        return "%s p%d %s" % (self.doc, self.page, self.heading)


# --------------------------------------------------------------------------- decisions


@dataclass(frozen=True)
class Decision:
    """What a strategy wants to do next. Validated before it can reach an executor."""

    action: str                       # 'buy' | 'sell' | 'close' | 'hold'
    lots: float = 0.0
    stop: Optional[float] = None
    take: Optional[float] = None
    reason: str = ""
    book_ref: Optional[BookRef] = None

    def validate(self) -> "Decision":
        if self.action not in ("buy", "sell", "close", "hold"):
            raise ConfigError("unknown action %r" % (self.action,))
        if self.action in ("buy", "sell"):
            if self.lots <= 0.0:
                raise ConfigError("entry decision requires lots > 0")
            if self.stop is None:
                # Iron invariant: no position without a stop. This is the defect class
                # the portfolio audit found in README-only risk claims.
                raise RiskBreach("entry decision requires a stop loss")
        if self.action == "hold" and self.lots:
            raise ConfigError("hold decision must not carry lots")
        return self


# --------------------------------------------------------------------------- strategy protocol


class BotStrategy(Protocol):
    """The only interface agents implement. Do not redefine it locally."""

    name: str
    limits: RiskLimits

    def on_bar(self, bar: Bar, history: Sequence[Bar], account: AccountState) -> Decision:
        """Return the decision for this bar. Must not raise except via BotError types."""
        ...

    def params(self) -> Dict[str, float]:
        """Current tunable parameters — the search space for the evolution harness."""
        ...

    def set_params(self, params: Dict[str, float]) -> None:
        """Apply parameters. Unknown keys must raise ConfigError."""
        ...


def position_size(equity: float, risk_per_trade: float, stop_distance: float,
                  lot_value_per_point: float = 1.0) -> float:
    """Risk-based sizing: the only sizing helper in the fleet.

    Returns lots such that a stop-out costs at most `risk_per_trade` of equity.
    Raises ConfigError on a non-positive stop distance — a zero stop is a divide-by-zero
    dressed up as a strategy, and must fail loudly rather than size a huge position.
    """
    if stop_distance <= 0:
        raise ConfigError("stop_distance must be > 0")
    if lot_value_per_point <= 0:
        raise ConfigError("lot_value_per_point must be > 0")
    if equity <= 0:
        raise ConfigError("equity must be > 0")
    risk_cash = equity * risk_per_trade
    return round(risk_cash / (stop_distance * lot_value_per_point), 2)
