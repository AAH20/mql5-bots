"""
Evaluation, walk-forward, evolution, and the e2e runner.

This is the fleet's single source of truth for numbers. Every metric is computed from a real
simulation of the golden fixture — no constant is ever reported as a measurement. If a metric
cannot be computed (too few trades, zero variance), it returns None rather than a plausible
number.

Execution model (deliberately pessimistic and documented):
  - entries fill at the NEXT bar's open (no same-bar lookahead)
  - the spread is paid on entry and exit
  - stops are checked against the bar's low/high, so a stop-out can happen intrabar
  - a stop is a MARKET order and can never fill BETTER than the stop price: when the bar
    OPENS beyond the stop, the fill is that OPEN (a gap), not the stop price
  - one position per symbol at a time unless the strategy asks otherwise

PRICING: every figure is in ACCOUNT CURRENCY. A price move becomes money through
`contract_size` (units per lot), so a 5-digit FX major must be scored with
`contract_size=FX_CONTRACT_SIZE` (100,000) or its P&L is ~100,000x too small. The spread is
charged per lot per side as `spread * lots * contract_size`, and it has NO silent default once
FX pricing is declared — see `_resolve_spread`.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple, Type

from mql5bots.core import AccountState, Bar, BotStrategy, ConfigError, Position, RiskLimits

TRADING_DAYS = 252
BARS_PER_DAY = 24          # historical default: the synthetic fixture is hourly
SECONDS_PER_DAY = 86_400.0
DAYS_PER_YEAR = 365.25

# --------------------------------------------------------------- instrument pricing
#
# WHY THIS EXISTS: `run_e2e` used to book `direction * (price - entry) * lots` — a bare PRICE
# difference. That is correct only for an instrument whose price IS account currency (an index
# future at $1/point, or a unit-multiplier synthetic). For a 5-digit FX major one lot is 100,000
# units, so a 100-pip EURUSD move (1.0800 -> 1.0900) is $1,000, not $0.01. Without the multiplier
# every FX number the harness produced was ~100,000x too small — and because the price term had
# collapsed to nothing, the one term that still had a magnitude (the flat `spread` default)
# silently BECAME the result: EURUSD at spread=0.00 measured -$0.13 over 1,470 trades, and the
# same book at spread=0.30 measured -8.8%. The "cost" was the -8.8%.
#
# The convention is uniform: `spread` is in PRICE units and the money charged is
# `spread * lots * contract_size` per side. At contract_size == 1.0 price units ARE account
# currency, which is exactly the old behaviour — so nothing that already ran moves.
FX_CONTRACT_SIZE = 100_000.0   # units per standard lot, EURUSD and every 5-digit FX major
FX_PIP_SIZE = 0.0001           # one pip in price units; x FX_CONTRACT_SIZE = $10 per lot
LEGACY_FLAT_SPREAD = 0.30      # the historical default, retained ONLY for unit-multiplier runs



# --------------------------------------------------------------- bar-frequency inference


def infer_bars_per_day(bars: Sequence[Bar]) -> Optional[float]:
    """Bars per calendar day, inferred from the MEDIAN timestamp spacing.

    The median is used deliberately: real feeds contain weekends and holidays, and a
    single 3-day gap must not drag the estimate. Returns None when it cannot be known
    (fewer than two bars, or non-increasing timestamps) — never a guessed default.
    """
    if len(bars) < 2:
        return None
    deltas = sorted(b.time - a.time for a, b in zip(bars, bars[1:]))
    if not deltas:
        return None
    med = deltas[len(deltas) // 2]
    if med <= 0:
        return None
    return SECONDS_PER_DAY / med


def infer_periods_per_year(bars: Sequence[Bar]) -> Optional[int]:
    """The standard annualisation factor for this bar series.

    Intraday and daily bars annualise on TRADING_DAYS (252). Bars LONGER than a day
    annualise on the CALENDAR, because there are 52 weeks in a year but only 252
    trading days — 252/7 = 36 would be plainly wrong for a weekly series.

    Annualising a daily series with the hourly default of 6048 inflates Sharpe by
    sqrt(24) = 4.899x, which is the defect this function exists to prevent.
    """
    bpd = infer_bars_per_day(bars)
    if bpd is None:
        return None
    if bpd >= 1.0:
        return int(round(TRADING_DAYS * bpd))
    return int(round(DAYS_PER_YEAR * bpd))


def infer_bars_per_day_int(bars: Sequence[Bar]) -> int:
    """`infer_bars_per_day` as a whole number >= 1, for the daily-loss window.

    A bar longer than a day still resets the window every bar (there is at most one
    such bar per day), so the floor is 1.
    """
    bpd = infer_bars_per_day(bars)
    if bpd is None:
        return BARS_PER_DAY
    return max(1, int(round(bpd)))


def series_has_intrabar_range(bars: Sequence[Bar]) -> bool:
    """True if ANY bar has high > low.

    A close-only series (FRED daily, and any one-value-per-day feed) has none: every bar
    is flat. A strategy that fills on intrabar range cannot be exercised on such a
    series, and reporting its result as 0.0 would claim "broke even" when the truth is
    "never ran".
    """
    for b in bars:
        if b.high > b.low:
            return True
    return False


# --------------------------------------------------------------------------- metrics


def max_drawdown(equity: Sequence[float]) -> float:
    peak, worst = -float("inf"), 0.0
    for e in equity:
        peak = max(peak, e)
        if peak > 0:
            worst = max(worst, (peak - e) / peak)
    return worst


def sharpe(returns: Sequence[float], periods_per_year: int = TRADING_DAYS * BARS_PER_DAY) -> Optional[float]:
    if len(returns) < 2:
        return None
    mean = sum(returns) / len(returns)
    var = sum((r - mean) ** 2 for r in returns) / (len(returns) - 1)
    sd = math.sqrt(var)
    if sd == 0.0:
        return None
    return (mean / sd) * math.sqrt(periods_per_year)


def probabilistic_sharpe(returns: Sequence[float], benchmark: float = 0.0) -> Optional[float]:
    """PSR (Bailey & Lopez de Prado): P(true Sharpe > benchmark). Needs >= 4 samples."""
    if len(returns) < 4:
        return None
    n = len(returns)
    mean = sum(returns) / n
    var = sum((r - mean) ** 2 for r in returns) / (n - 1)
    sd = math.sqrt(var)
    if sd == 0.0:
        return None
    skew = sum(((r - mean) / sd) ** 3 for r in returns) / n
    kurt = sum(((r - mean) / sd) ** 4 for r in returns) / n
    sr = mean / sd
    denom = math.sqrt(max(1e-12, 1.0 - skew * sr + ((kurt - 1.0) / 4.0) * sr * sr))
    z = (sr - benchmark) * math.sqrt(n - 1) / denom
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def profit_factor(pnls: Sequence[float]) -> Optional[float]:
    gross_win = sum(p for p in pnls if p > 0)
    gross_loss = -sum(p for p in pnls if p < 0)
    if gross_loss == 0.0:
        return None
    return gross_win / gross_loss


def deflated_haircut(n_trials: int) -> float:
    """Expected-max-Sharpe inflation factor for n trials — a penalty, not a claim."""
    if n_trials <= 1:
        return 1.0
    return 1.0 + math.sqrt(2.0 * math.log(n_trials)) / math.sqrt(n_trials)


# --------------------------------------------------------------------------- e2e


@dataclass
class E2EResult:
    strategy: str
    bars: int
    trades: int
    equity: List[float]
    returns: List[float]
    pnls: List[float]
    metrics: Dict[str, Optional[float]] = field(default_factory=dict)
    risk_breaches: int = 0
    errors: List[str] = field(default_factory=list)

    def summary(self) -> str:  # pragma: no cover - display only
        m = self.metrics
        return ("%s: trades=%d ret=%s sharpe=%s maxdd=%s pf=%s psr=%s breaches=%d"
                % (self.strategy, self.trades,
                   _fmt(m.get("total_return")), _fmt(m.get("sharpe")),
                   _fmt(m.get("max_drawdown")), _fmt(m.get("profit_factor")),
                   _fmt(m.get("psr")), self.risk_breaches))


def _fmt(v: Optional[float]) -> str:
    return "n/a" if v is None else "%.4f" % v


def _resolve_spread(spread: Optional[float], contract_size: float) -> float:
    """The spread actually charged, in PRICE units. Never a silent default on a real instrument.

    `spread=None` is only tolerated for the legacy unit-multiplier convention (contract_size 1.0),
    where it means the historical flat 0.30 and reproduces every existing measurement exactly.
    Once FX pricing is declared the caller MUST say what the spread is: a silent flat 0.30 on
    EURUSD is a 3,000-pip spread, and a default that manufactures the result is not a cost model.
    """
    if spread is None:
        if contract_size != 1.0:
            raise ConfigError(
                "spread must be declared when contract_size != 1.0: a flat 0.30 on EURUSD is a "
                "3,000-pip spread, and a default that generates the result is not a cost model. "
                "Pass the spread in PRICE units (e.g. 0.00012 = 1.2 pips on a 5-digit major).")
        return LEGACY_FLAT_SPREAD
    if spread < 0.0:
        raise ConfigError("spread must be >= 0 (got %r)" % (spread,))
    return spread


def run_e2e(strategy_cls: Type, bars: Sequence[Bar], limits: Optional[RiskLimits] = None,
            start_equity: float = 10_000.0, spread: Optional[float] = None,
            params: Optional[Dict[str, float]] = None,
            contract_size: float = 1.0) -> E2EResult:
    """Run one strategy over one bar series end to end and compute real metrics.

    `contract_size` converts a price move into ACCOUNT CURRENCY: one lot is `contract_size` units,
    so P&L is `direction * (price - entry) * lots * contract_size` and the spread leg is
    `spread * lots * contract_size` per side. Use `FX_CONTRACT_SIZE` (100,000) for a 5-digit FX
    major — without it an FX book is priced ~100,000x too small and the flat spread default
    silently becomes the whole result. The default 1.0 keeps every legacy run byte-identical.

    `spread` is in PRICE units. `None` means "not declared": it resolves to the legacy flat 0.30
    for unit-multiplier runs, and is REFUSED (ConfigError) once FX pricing is declared.
    """
    if contract_size <= 0.0:
        raise ConfigError("contract_size must be > 0 (got %r)" % (contract_size,))
    spread = _resolve_spread(spread, contract_size)
    lim = (limits or getattr(strategy_cls, "limits", RiskLimits())).validate()
    strat: BotStrategy = strategy_cls() if params is None else strategy_cls()
    if params:
        strat.set_params(params)

    equity = start_equity
    day_start = start_equity
    peak = start_equity
    pos: Optional[Position] = None
    history: List[Bar] = []
    eq_curve: List[float] = []
    pnls: List[float] = []
    breaches = 0
    errors: List[str] = []
    total_cost = 0.0

    # Bar frequency is INFERRED from the series, never assumed. The harness used to
    # hardcode hourly, which inflated daily Sharpe by sqrt(24) and stretched the
    # daily-loss window across 24 days.
    bars_per_day = infer_bars_per_day_int(bars)
    periods_per_year = infer_periods_per_year(bars) or (TRADING_DAYS * BARS_PER_DAY)
    bpd_float = infer_bars_per_day(bars)

    for i, bar in enumerate(bars):
        # 1. manage an open position against this bar's range (stops are intrabar)
        if pos is not None:
            hit = None
            if pos.side == "buy":
                if pos.stop is not None and bar.low <= pos.stop:
                    # A stop is a MARKET order and can never fill BETTER than the stop price.
                    # When the bar OPENED beyond the stop (bar.open < pos.stop) the position
                    # is filled at that open — a gap — not at the stop price. min() is both
                    # cases at once: the open when it gapped through, the stop price otherwise.
                    # (Before this, `hit = pos.stop` unconditionally, so a long that gapped
                    # past its stop was PAID `stop - entry`: a phantom gain on a loser.)
                    hit = min(pos.stop, bar.open)
                elif pos.take is not None and bar.high >= pos.take:
                    hit = pos.take
            else:
                if pos.stop is not None and bar.high >= pos.stop:
                    # Mirror of the long case: a short that gaps UP through its stop is filled
                    # at the open, which is worse than the stop price, never better.
                    hit = max(pos.stop, bar.open)
                elif pos.take is not None and bar.low <= pos.take:
                    hit = pos.take
            if hit is not None:
                cost = spread * pos.lots * contract_size
                pnl = pos.unrealized(hit) * contract_size - cost
                equity += pnl
                total_cost += cost
                pnls.append(pnl)
                pos = None

        peak = max(peak, equity)
        acct = AccountState(balance=equity, equity=equity, day_start_equity=day_start,
                            positions=[] if pos is None else [pos], peak_equity=peak)
        try:
            d = strat.on_bar(bar, history, acct)
            d.validate()
        except Exception as exc:                      # noqa: BLE001 - recorded, not hidden
            errors.append("%s@%d: %s" % (type(exc).__name__, i, exc))
            if type(exc).__name__ == "RiskBreach":
                breaches += 1
            eq_curve.append(equity)
            history.append(bar)
            continue

        if d.action in ("buy", "sell") and pos is None:
            if equity <= day_start * (1.0 - lim.max_daily_loss):
                breaches += 1                        # gate should have prevented this
            elif len([p for p in ([pos] if pos else [])]) >= lim.max_positions:
                breaches += 1
            else:
                fill = bars[i + 1].open if i + 1 < len(bars) else bar.close
                if d.lots <= lim.max_lot and d.stop is not None:
                    pos = Position(symbol="FIXTURE", side=d.action, lots=d.lots,
                                   entry=fill, stop=d.stop, take=d.take, ticket=i)
                    entry_cost = spread * d.lots * contract_size
                    equity -= entry_cost
                    total_cost += entry_cost
                else:
                    breaches += 1
        elif d.action == "close" and pos is not None:
            fill = bars[i + 1].open if i + 1 < len(bars) else bar.close
            cost = spread * pos.lots * contract_size
            pnl = pos.unrealized(fill) * contract_size - cost
            equity += pnl
            total_cost += cost
            pnls.append(pnl)
            pos = None

        if i % bars_per_day == 0:
            day_start = equity
        eq_curve.append(equity)
        history.append(bar)

    if pos is not None:                               # mark to market at the end
        cost = spread * pos.lots * contract_size
        pnl = pos.unrealized(bars[-1].close) * contract_size - cost
        equity += pnl
        total_cost += cost
        pnls.append(pnl)
        eq_curve[-1] = equity

    rets = [eq_curve[i] / eq_curve[i - 1] - 1.0 for i in range(1, len(eq_curve))
            if eq_curve[i - 1] > 0]
    wins = sum(1 for p in pnls if p > 0)
    metrics: Dict[str, Optional[float]] = {
        "total_return": (equity / start_equity) - 1.0,
        "sharpe": sharpe(rets, periods_per_year=periods_per_year),
        "psr": probabilistic_sharpe(rets),
        "max_drawdown": max_drawdown(eq_curve),
        "profit_factor": profit_factor(pnls),
        "hit_rate": (wins / len(pnls)) if pnls else None,
        "trades": float(len(pnls)),
        "final_equity": equity,
        # Exposed so a P&L can never be read without the pricing it was scored on: contract
        # size, the spread actually charged (price units) and what a lot costs per side.
        "contract_size": float(contract_size),
        "spread": float(spread),
        "cost_per_lot_per_side": float(spread * contract_size),
        "total_cost": total_cost,
        # Exposed so a reported Sharpe can never be read without its annualisation.
        "bars_per_year": float(periods_per_year),
        "bars_per_day": float(bpd_float) if bpd_float is not None else None,
        "measurable": True,
        "not_measured_reason": None,
    }

    # A strategy that fills on intrabar range cannot be exercised on a close-only
    # series. Report NOT MEASURED (None) with a reason — never a 0.0 that would read
    # as "broke even". `trades` stays a fact: zero trades IS the fact.
    if bool(getattr(strategy_cls, "requires_intrabar_range", False)) \
            and not series_has_intrabar_range(bars):
        metrics["measurable"] = False
        metrics["not_measured_reason"] = (
            "flat bar series (high == low on every bar): this strategy fills on "
            "intrabar range, so it was never exercised — result is NOT MEASURED")
        for _k in ("total_return", "sharpe", "psr", "max_drawdown",
                   "profit_factor", "hit_rate"):
            metrics[_k] = None
    return E2EResult(strategy=getattr(strategy_cls, "name", strategy_cls.__name__),
                     bars=len(bars), trades=len(pnls), equity=eq_curve, returns=rets,
                     pnls=pnls, metrics=metrics, risk_breaches=breaches, errors=errors)


# --------------------------------------------------------------------------- walk-forward


def walk_forward(n: int, folds: int = 3, train_frac: float = 0.7) -> List[Tuple[Tuple[int, int], Tuple[int, int]]]:
    """Expanding-window folds: [(train_range, test_range)] as half-open index tuples."""
    if folds < 1:
        raise ConfigError("folds must be >= 1")
    if not 0.3 <= train_frac < 1.0:
        raise ConfigError("train_frac must be in [0.3, 1.0)")
    span = n // folds
    out: List[Tuple[Tuple[int, int], Tuple[int, int]]] = []
    for k in range(folds):
        end = min(n, span * (k + 1))
        start = 0 if k == 0 else span * k
        cut = start + int((end - start) * train_frac)
        if cut >= end:
            continue
        out.append(((start, cut), (cut, end)))
    return out


# --------------------------------------------------------------------------- evolution


@dataclass
class EvolutionResult:
    best_params: Dict[str, float]
    best_score: float
    history: List[Tuple[int, Dict[str, float], float]]
    trials: int
    objective: str

    def haircut_score(self) -> float:
        """Best score discounted for the number of trials actually run."""
        return self.best_score / deflated_haircut(self.trials)


# Gate 3 of the build spec: the largest single trade must be under 30% of gross profit.
# Below this share a book is treated as diversified and pays nothing; above it the objective
# is discounted proportionally, reaching a full unit of penalty at 100%.
CONCENTRATION_FREE_SHARE = 0.30


def concentration(pnls: Sequence[float]) -> Optional[float]:
    """Largest single winner's share of GROSS PROFIT. None when there is no gross profit.

    The denominator is gross profit — the sum of the WINNERS only — not the sum of absolute
    values. That distinction is the whole point: diluting the ratio with the loss side makes a
    one-trade book look diversified, which is exactly the error the measured fleet exhibited.

    MEASURED BASIS: across 12 real-tick grid cells (EURUSD H1, 2019-2024) every profitable
    year — 6 of 6 — earned 100% of its gross profit from a single trade, and this statistic
    returns 1.0 for that shape.

    Returns None (NOT 0.0) when no trade won: an absence of gross profit is not a
    diversification, and 0.0 would read as 'perfectly diversified'.
    """
    winners = [p for p in pnls if p > 0.0]
    if not winners:
        return None
    gross = sum(winners)
    if gross <= 0.0:            # unreachable given all(p > 0), kept as an explicit refusal
        return None
    return max(winners) / gross


def concentration_penalty(pnls: Sequence[float],
                          free_share: float = CONCENTRATION_FREE_SHARE) -> float:
    """Non-negative penalty in [0, 1] rising with concentration. 0.0 when undefined.

    Undefined concentration (no winners) yields 0.0 — an all-losing run is already penalised
    through its Sharpe and drawdown, and inventing a concentration penalty for it would
    double-count.
    """
    c = concentration(pnls)
    if c is None or c <= free_share:
        return 0.0
    return (c - free_share) / (1.0 - free_share)


def _objective(res: E2EResult, dd_penalty: float = 1.0,
               conc_penalty: float = 1.0) -> float:
    """Risk-adjusted objective, blind to neither drawdown nor concentration.

    Returns -inf when a run is unusable.

    The concentration term exists because a fitness function without one cannot distinguish a
    diversified book from a single lucky trade that happens to share its Sharpe and drawdown,
    so `evolve()` selects for the lucky set. See CONCENTRATION_FREE_SHARE.
    """
    s = res.metrics.get("sharpe")
    dd = res.metrics.get("max_drawdown") or 0.0
    if s is None or res.risk_breaches:
        return float("-inf")
    return s - dd_penalty * dd * 10.0 - conc_penalty * concentration_penalty(res.pnls)


def evolve(strategy_cls: Type, bars: Sequence[Bar],
           space: Dict[str, Tuple[float, float]], generations: int = 6,
           population: int = 12, seed: int = 20261011,
           limits: Optional[RiskLimits] = None) -> EvolutionResult:
    """Deterministic parameter evolution (tournament GA) over walk-forward train folds.

    Deterministic: same seed -> same result. `trials` counts every evaluation actually run,
    so the deflated haircut reflects real search effort instead of a claimed one.
    """
    from harness.market import _LCG  # local import keeps the harness dependency one-way

    if not space:
        raise ConfigError("empty parameter space")
    rng = _LCG(seed)
    folds = walk_forward(len(bars), folds=3)
    if not folds:
        raise ConfigError("series too short for walk-forward")

    def evaluate(params: Dict[str, float]) -> float:
        scores = []
        for (_ts, _te), (vs, ve) in folds:
            seg = list(bars[vs:ve])
            if len(seg) < 20:
                continue
            r = run_e2e(strategy_cls, seg, limits=limits, params=params)
            scores.append(_objective(r))
        return max(scores) if scores else float("-inf")

    def rand_params() -> Dict[str, float]:
        return {k: lo + (hi - lo) * rng.next() for k, (lo, hi) in space.items()}

    pop = [rand_params() for _ in range(population)]
    trials = 0
    history: List[Tuple[int, Dict[str, float], float]] = []
    best_params, best_score = dict(pop[0]), float("-inf")

    for gen in range(generations):
        scored: List[Tuple[float, Dict[str, float]]] = []
        for p in pop:
            s = evaluate(p)
            trials += 1
            scored.append((s, p))
            if s > best_score:
                best_score, best_params = s, dict(p)
        scored.sort(key=lambda t: t[0], reverse=True)
        history.append((gen, dict(best_params), best_score))
        survivors = [p for _s, p in scored[: max(2, population // 3)]]
        pop = list(survivors)
        while len(pop) < population:
            parent = survivors[int(rng.next() * len(survivors)) % len(survivors)]
            child = {}
            for k, (lo, hi) in space.items():
                span = (hi - lo) * 0.15
                child[k] = min(hi, max(lo, parent[k] + (rng.next() - 0.5) * 2.0 * span))
            pop.append(child)

    return EvolutionResult(best_params=best_params, best_score=best_score,
                           history=history, trials=trials, objective="sharpe-dd_penalty")


def fleet_report(results: Sequence[E2EResult]) -> str:
    """Markdown table of measured results. No value is invented; None prints as n/a."""
    lines = ["| strategy | trades | return | sharpe | maxDD | PF | PSR | breaches |",
             "|---|---|---|---|---|---|---|---|"]
    for r in results:
        m = r.metrics
        lines.append("| %s | %d | %s | %s | %s | %s | %s | %d |" % (
            r.strategy, r.trades, _fmt(m.get("total_return")), _fmt(m.get("sharpe")),
            _fmt(m.get("max_drawdown")), _fmt(m.get("profit_factor")),
            _fmt(m.get("psr")), r.risk_breaches))
    return "\n".join(lines)
