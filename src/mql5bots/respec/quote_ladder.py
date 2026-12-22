"""F6 — Apex_QuoteLadder: the zero-trade logic defect, its fix, and the re-spec record.

THE MEASURED DEFECT
-------------------
`Apex_QuoteLadder` produced **0 trades** on real daily data (FRED `SP500`, one value per day) and
its `ready_for_l6` flag was `False`. A bot that never fires is broken, not unlucky, and the cause
is arithmetic, not stochastic:

    on_bar() quotes the ladder off the CURRENT bar's close and then tests the fill against the
    SAME bar's low/high:

        reservation = bar.close            (inventory is 0 whenever an entry is considered)
        bid         = bar.close - spread/2
        ask         = bar.close + spread/2
        fill bid if bar.low  <= bid        -> bar.close <= bar.close - spread/2  -> FALSE
        fill ask if bar.high >= ask        -> bar.close >= bar.close + spread/2  -> FALSE

    On a close-only series `low == high == close`, so BOTH branches are unsatisfiable on EVERY bar.
    `spread >= min_spread > 0` makes the inequality strict, so the result is exactly zero trades —
    not "few trades", zero. `spread/2 > 0` is the whole proof; no parameter can be tuned out of it.

    Even on a series WITH intrabar range this is a same-bar look-ahead: the ladder is quoted at a
    price that is only known at the bar's close, and then claimed to have been filled inside that
    same bar.

THE FIX (a logic fix, not a tuning)
-----------------------------------
Quote the ladder from the last COMPLETED bar (`history[-1].close`) and observe fills against the
CURRENT bar. This is the correct sequencing — quote at t, observe at t+1 — and it removes the
look-ahead. No numeric parameter changes: `inventory_cap`, `min_spread`, `gamma` and `k` keep the
reference's values. On a close-only series the fill test degrades to "did the close cross my
quote?", which is a measurable event instead of an impossible one.

WHAT THIS IS NOT
----------------
The fill model on a close-only feed is a PROXY: "the bar's close crossed the quoted level", not a
verified intrabar touch against real bid/ask. It is stated here, in the report and in the test, so
no reader infers an execution claim.

DISCLOSURE (required): no window in this programme is virgin. Both the DEV (2019-2022) and TEST
(2023-2024) windows have been read before, by earlier waves. The protocol is a DISCIPLINE (freeze
the rule before reading the test window) — it is NOT a claim of uncontaminated data.

EVIDENCE BOUNDARY
-----------------
IMPLEMENTED: the defect proof, the fixed strategy, the trade extractor (which is cross-checked
against the frozen `harness.evaluate.run_e2e`), the attribution and the pre-registered record.
NOT IMPLEMENTED HERE: any `.ex5` execution, any MT5 Strategy Tester run, any intrabar data. The
cost is the DOCUMENTED measured mean (22.185 bps at $1M notional, dcc-phase-signals
`docs/WAVE_ENHANCE_CONSOLIDATED.md`), substituted for SP500 because the size-aware model needs an
ADV that FRED's one-value-per-day index series does not carry.
"""
from __future__ import annotations

import datetime as _dt
import math
import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from mql5bots.core import AccountState, Bar, ConfigError, Decision, Position, RiskLimits
from mql5bots.gate import hard_gate
from mql5bots.quote_ladder import QuoteLadder

from harness.evaluate import infer_bars_per_day_int, infer_periods_per_year, run_e2e

# --------------------------------------------------------------------------- constants

_HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(_HERE)))
DAILY_CSV = os.path.join(REPO_ROOT, "out", "data", "sp500_fred.csv")

# The MEASURED cost model's mean at $1M notional (dcc-phase-signals, WAVE_ENHANCE unit E6):
# "mean 22.185 bps, median 18.923, max 77.128 — 4.44x the flat 5 bps baseline".
# Used instead of the flat 5 bps the earlier sweeps assumed. Provenance, not a fitted value.
MEASURED_COST_BPS = 22.185
FLAT_COST_BPS_SWEPT = 5.0

# DEV / TEST windows. ISO strings: lexicographic order == chronological order.
DEV_WINDOW: Tuple[str, str] = ("2019-01-01", "2022-12-31")
TEST_WINDOW: Tuple[str, str] = ("2023-01-01", "2024-12-31")

BOT_ID = "Apex_QuoteLadder"


# --------------------------------------------------------------------------- data


def load_daily_bars(path: str = DAILY_CSV,
                    start: Optional[str] = None,
                    end: Optional[str] = None) -> List[Bar]:
    """FRED one-value-per-day series -> FLAT `Bar`s (open == high == low == close).

    FRED's '.' marks a missing observation: those are SKIPPED, never filled — inventing a price
    would fabricate a bar that never traded. This is the real daily series the fleet measured the
    zero-trade result on.
    """
    if not os.path.exists(path):
        raise FileNotFoundError(
            "%s is missing. Fetch it with:\n"
            "  curl -sS 'https://fred.stlouisfed.org/graph/fredgraph.csv?id=SP500' -o %s"
            % (path, path))
    bars: List[Bar] = []
    with open(path, "r", encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    for i, line in enumerate(lines):
        if i == 0 or not line.strip():
            continue
        parts = line.split(",")
        if len(parts) < 2:
            continue
        date_s, val_s = parts[0].strip(), parts[1].strip()
        if start is not None and date_s < start:
            continue
        if end is not None and date_s > end:
            continue
        if val_s in (".", ""):
            continue
        try:
            close = float(val_s)
        except ValueError:
            continue
        if close <= 0.0:
            continue
        d = _dt.datetime.strptime(date_s, "%Y-%m-%d").replace(tzinfo=_dt.timezone.utc)
        t = int(d.timestamp())
        bars.append(Bar(time=t, open=close, high=close, low=close, close=close,
                        tick_volume=1000.0))
    return bars


# --------------------------------------------------------------------------- the fix


class QuoteLadderFixed(QuoteLadder):
    """`QuoteLadder` with the zero-trade look-ahead removed.

    The ONLY behavioural change: the ladder is quoted from the last COMPLETED bar
    (`history[-1].close`) and the fill is observed against the CURRENT bar, instead of quoting and
    filling on the same bar. Every parameter keeps its reference default.

    Deliberately NOT registered in the fleet registry: it is a re-spec candidate, not a new fleet
    bot, and registering it would widen `tests/test_conformance.py`'s pinned registry.
    """

    name = "quote_ladder_fixed"

    # The fixed ladder no longer REQUIRES intrabar range: on a close-only series the fill test
    # degrades to "the close crossed the quote", which is measurable. Leaving the reference's
    # `True` here would make the harness report NOT MEASURED for a run that genuinely executed.
    requires_intrabar_range = False

    def on_bar(self, bar: Bar, history: Sequence[Bar],
               account: AccountState) -> Decision:
        gate = hard_gate(account, self.limits)
        if gate is not None:
            return gate

        inventory = self._inventory(account)
        holding = account.position_count() > 0

        if abs(inventory) >= self.inventory_cap:
            if holding:
                self._counters["closed_cap"] += 1
                return Decision(action="close", reason="inventory cap %.2f reached"
                                % self.inventory_cap)
            self._counters["blocked_cap"] += 1
            return Decision(action="hold", reason="inventory cap %.2f reached"
                            % self.inventory_cap)

        # THE FIX: quote from the last COMPLETED bar. `history` holds every bar BEFORE `bar`
        # (the harness appends after calling), so history[-1] is t-1. Quoting from `bar.close`
        # and filling against `bar.low/high` is the same-bar look-ahead this removes.
        if not history:
            return Decision(action="hold", reason="no completed bar to quote from")
        ref = float(history[-1].close)
        if ref <= 0.0:
            return Decision(action="hold", reason="no usable reference close")

        sigma = self._sigma_estimate(history)
        q = self.quote(mid=ref, inventory=inventory, sigma=sigma, horizon=0.5)
        self._counters["quotes"] += 1

        if holding:
            return Decision(action="hold", reason="quoting around an open position")

        # The cap distance doubles as the stop, so the stop-always invariant holds.
        stop_distance = max(self.min_spread, sigma * ref)
        if bar.low <= q["bid"]:
            return Decision(action="buy", lots=1.0, stop=q["bid"] - stop_distance,
                            take=q["ask"],
                            reason="bid touched (inventory %+.2f)" % inventory)
        if bar.high >= q["ask"]:
            return Decision(action="sell", lots=1.0, stop=q["ask"] + stop_distance,
                            take=q["bid"],
                            reason="ask touched (inventory %+.2f)" % inventory)
        return Decision(action="hold", reason="inside the ladder")


# --------------------------------------------------------------------------- diagnosis


def diagnose_zero_trades(bars: Sequence[Bar]) -> Dict[str, object]:
    """The runnable proof that the reference cannot fire on a close-only series.

    Three independent checks, all mechanical:

    1. `run_e2e(QuoteLadder, bars).trades == 0` — reproduce the measurement.
    2. every bar is flat (`high == low`), so the fill test collapses to a self-referential
       inequality;
    3. instrumenting the reference's own `quote()` at every bar shows `bid < low` and
       `ask > high` on 100% of the bars where an entry is considered — i.e. the guard fails for
       an arithmetic reason, not because the market never reached the quote.
    """
    flat = sum(1 for b in bars if b.high == b.low)
    res = run_e2e(QuoteLadder, bars)

    probe = QuoteLadder()
    impossible = 0
    considered = 0
    sample: List[Dict[str, float]] = []
    history: List[Bar] = []
    for bar in bars:
        acct = AccountState(balance=10_000.0, equity=10_000.0, day_start_equity=10_000.0,
                            positions=[], peak_equity=10_000.0)
        if not history:
            history.append(bar)
            continue
        sigma = QuoteLadder._sigma_estimate(history)
        q = probe.quote(mid=bar.close, inventory=0.0, sigma=sigma, horizon=0.5)
        considered += 1
        bid_blocked = not (bar.low <= q["bid"])
        ask_blocked = not (bar.high >= q["ask"])
        if bid_blocked and ask_blocked:
            impossible += 1
        if len(sample) < 3:
            sample.append({"close": bar.close, "low": bar.low, "high": bar.high,
                           "bid": q["bid"], "ask": q["ask"],
                           "bid_minus_low": q["bid"] - bar.low,
                           "high_minus_ask": bar.high - q["ask"]})
        history.append(bar)

    return {
        "bars": len(bars),
        "flat_bars": flat,
        "all_flat": flat == len(bars),
        "reference_trades": res.trades,
        "reference_total_return": res.metrics.get("total_return"),
        "reference_measurable": res.metrics.get("measurable"),
        "reference_not_measured_reason": res.metrics.get("not_measured_reason"),
        "bars_where_entry_considered": considered,
        "bars_where_both_sides_unsatisfiable": impossible,
        "unsatisfiable_share": (impossible / considered) if considered else None,
        "sample": sample,
    }


# --------------------------------------------------------------------------- simulation


@dataclass
class TradeRow:
    """One trade, with the features knowable AT THE ENTRY DECISION (no look-ahead)."""

    entry_index: int
    exit_index: int
    side: str
    entry_price: float
    exit_price: float
    exit_reason: str
    gross_pnl: float
    cost: float
    net_pnl: float
    net_ret: float                      # net_pnl / entry notional
    features: Dict[str, float] = field(default_factory=dict)


@dataclass
class SimResult:
    trades: List[TradeRow]
    equity: List[float]
    pnls: List[float]
    total_return: Optional[float]
    sharpe: Optional[float]
    max_drawdown: float
    breaches: int


def simulate(strategy_cls, bars: Sequence[Bar], *,
             cost_abs_per_side: Optional[float] = None,
             cost_bps_per_side: Optional[float] = None,
             start_equity: float = 10_000.0,
             limits: Optional[RiskLimits] = None,
             strict_stop: bool = False) -> SimResult:
    """Mirror `harness.evaluate.run_e2e`'s execution model and record per-trade features.

    The execution model is copied from `run_e2e` on purpose (fill at the NEXT bar's open, stops
    checked against low/high, one position at a time) so that, with `cost_abs_per_side` set to the
    same flat `spread` `run_e2e` uses, this reproduces its trade count and total return EXACTLY.
    That equality is asserted in `tests/test_fix_quote_ladder.py` — an extractor that quietly
    diverged from the gate would make the attribution meaningless.

    Exactly one of `cost_abs_per_side` / `cost_bps_per_side` must be given:
      * `cost_abs_per_side` — dollars per lot per side (the `run_e2e` `spread` convention);
      * `cost_bps_per_side` — basis points of the ENTRY NOTIONAL per side (the measured model).
    """
    if (cost_abs_per_side is None) == (cost_bps_per_side is None):
        raise ValueError("give exactly one of cost_abs_per_side / cost_bps_per_side")

    lim = (limits or getattr(strategy_cls, "limits", RiskLimits())).validate()
    strat = strategy_cls()
    equity = start_equity
    day_start = start_equity
    peak = start_equity
    pos: Optional[Position] = None
    pending: Optional[Dict[str, object]] = None
    entry_cost = 0.0
    history: List[Bar] = []
    eq_curve: List[float] = []
    pnls: List[float] = []
    rows: List[TradeRow] = []
    breaches = 0

    bars_per_day = infer_bars_per_day_int(bars)
    periods_per_year = infer_periods_per_year(bars) or 252

    def cost_of(price: float, lots: float) -> float:
        if cost_abs_per_side is not None:
            return cost_abs_per_side * lots
        return price * (float(cost_bps_per_side) / 10_000.0) * lots

    def record(row_exit_index: int, exit_price: float, reason: str, pos: Position,
               entry_cost: float) -> float:
        """Close `pos` at `exit_price`, book the FULL round-trip net, return it.

        `entry_cost` was already deducted from `equity` when the position was opened, so the
        equity bookkeeping stays identical to `run_e2e`; the RECORDED net carries both legs,
        which is what the attribution and the yearly split must be judged on.
        """
        exit_cost = cost_of(pos.entry, pos.lots)
        leg = pos.unrealized(exit_price) - exit_cost
        equity_local = leg - entry_cost
        pnls.append(equity_local)
        if pending is not None:
            rows.append(_row(pending, row_exit_index, exit_price, reason, equity_local,
                             entry_cost + exit_cost, pos))
        return leg

    for i, bar in enumerate(bars):
        if pos is not None:
            hit, reason = None, ""
            if pos.side == "buy":
                if pos.stop is not None and bar.low <= pos.stop:
                    hit, reason = pos.stop, "stop"
                elif pos.take is not None and bar.high >= pos.take:
                    hit, reason = pos.take, "take"
            else:
                if pos.stop is not None and bar.high >= pos.stop:
                    hit, reason = pos.stop, "stop"
                elif pos.take is not None and bar.low <= pos.take:
                    hit, reason = pos.take, "take"
            if hit is not None:
                equity += record(i, hit, reason, pos, entry_cost)
                pos, pending, entry_cost = None, None, 0.0

        peak = max(peak, equity)
        acct = AccountState(balance=equity, equity=equity, day_start_equity=day_start,
                            positions=[] if pos is None else [pos], peak_equity=peak)
        try:
            d = strat.on_bar(bar, history, acct)
            d.validate()
        except Exception:                                   # noqa: BLE001
            breaches += 1
            eq_curve.append(equity)
            history.append(bar)
            continue

        if d.action in ("buy", "sell") and pos is None:
            if equity <= day_start * (1.0 - lim.max_daily_loss):
                breaches += 1
            elif d.lots > lim.max_lot or d.stop is None:
                breaches += 1
            else:
                fill = bars[i + 1].open if i + 1 < len(bars) else bar.close
                pos = Position(symbol="SP500", side=d.action, lots=d.lots, entry=fill,
                               stop=d.stop, take=d.take, ticket=i)
                entry_cost = cost_of(fill, d.lots)
                equity -= entry_cost
                pending = _features(strat, bar, history, fill, d)
                # STRICT STOP (opt-in): a stop that is already beyond the fill cannot pay you.
                # `run_e2e` exits at `pos.stop` whenever the bar's low/high reaches it, so a fill
                # that GAPPED past the stop books `stop - entry` — a PHANTOM GAIN on a losing
                # trade. `strict_stop` books the market truth instead: stopped out at the fill,
                # price move zero, both cost legs paid. It changes NOTHING when the stop is on the
                # correct side of the entry.
                if strict_stop and pos.stop is not None:
                    beyond = ((pos.side == "buy" and pos.stop >= fill)
                              or (pos.side == "sell" and pos.stop <= fill))
                    if beyond:
                        equity += record(i, fill, "stop_gap", pos, entry_cost)
                        pos, pending, entry_cost = None, None, 0.0
        elif d.action == "close" and pos is not None:
            fill = bars[i + 1].open if i + 1 < len(bars) else bar.close
            equity += record(i, fill, "close", pos, entry_cost)
            pos, pending, entry_cost = None, None, 0.0

        if i % bars_per_day == 0:
            day_start = equity
        eq_curve.append(equity)
        history.append(bar)

    if pos is not None:                                     # mark to market at the end
        equity += record(len(bars) - 1, bars[-1].close, "end", pos, entry_cost)
        eq_curve[-1] = equity

    rets = [eq_curve[i] / eq_curve[i - 1] - 1.0 for i in range(1, len(eq_curve))
            if eq_curve[i - 1] > 0]
    from harness.evaluate import max_drawdown, sharpe
    return SimResult(trades=rows, equity=eq_curve, pnls=pnls,
                     total_return=(equity / start_equity) - 1.0,
                     sharpe=sharpe(rets, periods_per_year=periods_per_year),
                     max_drawdown=max_drawdown(eq_curve), breaches=breaches)


def _features(strat, bar: Bar, history: Sequence[Bar], fill: float,
              d: Decision) -> Dict[str, object]:
    """Features knowable at the entry decision. No future bar is read.

    Tolerant of strategies that are not `QuoteLadder`s (the harness-defect probe): when the
    strategy exposes no `quote()`, the ladder is reconstructed from its own Decision instead.
    """
    ref = float(history[-1].close) if history else float(bar.close)
    sigma = QuoteLadder._sigma_estimate(history)
    side = d.action
    quote_fn = getattr(strat, "quote", None)
    if quote_fn is not None:
        q = quote_fn(mid=ref, inventory=0.0, sigma=sigma, horizon=0.5)
        spread = float(q["spread"])
        take_level = float(q["ask"]) if side == "buy" else float(q["bid"])
    else:
        take_level = float(d.take) if d.take is not None else ref
        spread = abs(take_level - ref) * 2.0
    if d.stop is not None:
        stop_distance = abs(float(d.stop) - ref)
    else:
        stop_distance = max(float(getattr(strat, "min_spread", 0.0)), sigma * ref)
    touch = bar.low if side == "buy" else bar.high
    take_dist = abs(take_level - ref)
    return {
        "decision_index": len(history) - 1,
        "side": side,
        "ref": ref,
        "sigma": sigma,
        "sigma_bps": sigma * 10_000.0,
        "spread": spread,
        "spread_bps": spread / ref * 10_000.0,
        "touch_dist_bps": abs(ref - touch) / ref * 10_000.0,
        "bar_move_bps": (bar.close - ref) / ref * 10_000.0,
        "stop_dist_bps": stop_distance / ref * 10_000.0,
        "take_dist_bps": take_dist / ref * 10_000.0,
        "reward_risk": take_dist / stop_distance if stop_distance else float("nan"),
        "inventory": 0.0,
    }


def _row(pending: Dict[str, object], exit_index: int, exit_price: float, reason: str,
         pnl: float, cost: float, pos: Position) -> TradeRow:
    entry = pos.entry
    lots = pos.lots
    direction = 1.0 if pos.side == "buy" else -1.0
    gross = direction * (exit_price - entry) * lots
    notional = entry * lots
    return TradeRow(entry_index=int(pending["decision_index"]), exit_index=exit_index,
                    side=str(pending["side"]), entry_price=entry, exit_price=exit_price,
                    exit_reason=reason, gross_pnl=gross, cost=cost, net_pnl=pnl,
                    net_ret=(pnl / notional) if notional else 0.0,
                    features={k: float(v) for k, v in pending.items()
                              if k not in ("decision_index", "side")})


# --------------------------------------------------------------------------- attribution


def trade_features(rows: Sequence[TradeRow]) -> List[Dict[str, float]]:
    """Feature rows in the order the trades closed, for `harness.feature_separation`."""
    return [dict(r.features) for r in rows]


def trade_wins(rows: Sequence[TradeRow]) -> List[bool]:
    """A trade WINS when its net is positive — after the measured cost, not before."""
    return [r.net_pnl > 0.0 for r in rows]


def year_of(rows: Sequence[TradeRow], bars: Sequence[Bar]) -> List[int]:
    return [_dt.datetime.fromtimestamp(bars[r.exit_index].time, _dt.timezone.utc).year
            for r in rows]


def yearly_net(rows: Sequence[TradeRow], bars: Sequence[Bar]) -> Dict[int, Dict[str, float]]:
    """Per-year net pnl, trade count and winner count. Derived, never declared."""
    out: Dict[int, Dict[str, float]] = {}
    for r, y in zip(rows, year_of(rows, bars)):
        b = out.setdefault(y, {"trades": 0.0, "wins": 0.0, "net": 0.0})
        b["trades"] += 1
        b["wins"] += 1.0 if r.net_pnl > 0.0 else 0.0
        b["net"] += r.net_pnl
    return out


# --------------------------------------------------------------------------- re-spec


class QuoteLadderRespec(QuoteLadderFixed):
    """The pre-registered re-spec: the same fixed ladder with ONE entry filter.

    `min_touch_bps` gates the entry on `touch_dist_bps` — how far, in basis points, the current
    bar had to travel past the last completed bar's close before reaching the quoted level. It is
    knowable at the decision bar (it is `bar.low`/`bar.high` against `history[-1].close`) and it is
    the ONE feature that separated winners from losers on the DEV window by more than 0.10.

    The threshold is chosen on DEV and frozen before the TEST window is read, exactly once.
    """

    name = "quote_ladder_respec"

    def __init__(self, *args, min_touch_bps: float = 0.0, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.min_touch_bps = float(min_touch_bps)

    def params(self) -> Dict[str, float]:
        p = super().params()
        p["min_touch_bps"] = float(self.min_touch_bps)
        return p

    def set_params(self, params: Dict[str, float]) -> None:
        unknown = set(params) - {"inventory_cap", "min_spread", "gamma", "min_touch_bps"}
        if unknown:
            raise ConfigError("unknown parameter(s): %s" % ", ".join(sorted(unknown)))
        if "min_touch_bps" in params:
            self.min_touch_bps = float(params["min_touch_bps"])
        rest = {k: v for k, v in params.items() if k != "min_touch_bps"}
        if rest:
            super().set_params(rest)

    def on_bar(self, bar: Bar, history: Sequence[Bar], account: AccountState) -> Decision:
        d = super().on_bar(bar, history, account)
        if d.action not in ("buy", "sell") or not history:
            return d
        ref = float(history[-1].close)
        if ref <= 0.0:
            return d
        touch = bar.low if d.action == "buy" else bar.high
        touch_bps = abs(ref - touch) / ref * 10_000.0
        if touch_bps < self.min_touch_bps:
            return Decision(action="hold",
                            reason="touch %.1f bps < pre-registered %.1f bps"
                                   % (touch_bps, self.min_touch_bps))
        return d


def sweep_touch_threshold(dev_bars: Sequence[Bar], thresholds: Sequence[float],
                          cost_bps: float = MEASURED_COST_BPS) -> List[Dict[str, object]]:
    """DEV-only: how does the entry filter move the DEV net? This is DESIGN, not validation."""
    out: List[Dict[str, object]] = []
    for t in thresholds:
        sim = simulate(lambda: QuoteLadderRespec(min_touch_bps=t), dev_bars,
                       cost_bps_per_side=cost_bps)
        out.append({"min_touch_bps": float(t), "trades": len(sim.trades),
                    "total_return": sim.total_return, "sharpe": sim.sharpe,
                    "max_drawdown": sim.max_drawdown,
                    "yearly": {k: round(v["net"], 2)
                               for k, v in sorted(yearly_net(sim.trades, dev_bars).items())}})
    return out


def gate_result(rows: Sequence[TradeRow], bars: Sequence[Bar],
                total_return: Optional[float]) -> Dict[str, object]:
    """The WAVE_FIX gate, computed from the measurements. `None` is NOT MEASURED, never 0.

    Criteria (TEST window): at least 4 of 6 years positive — or the same FRACTION for a shorter
    window — concentration below the fleet's 100%, and a positive realised net after the measured
    cost. Failing any one is not passing.
    """
    from harness.evaluate import concentration
    y = yearly_net(rows, bars)
    n_years = len(y)
    pos_years = sum(1 for v in y.values() if v["net"] > 0.0)
    need = int(math.ceil(n_years * (4.0 / 6.0))) if n_years else 0
    conc = concentration([r.net_pnl for r in rows])
    net_ok = (total_return is not None and total_return > 0.0)
    conc_ok = (conc is not None and conc < 1.0)
    years_ok = pos_years >= need
    return {"years_total": n_years, "years_positive": pos_years, "years_required": need,
            "years_ok": years_ok, "concentration": conc, "concentration_ok": conc_ok,
            "total_return": total_return, "net_ok": net_ok,
            "gate_passed": bool(years_ok and conc_ok and net_ok),
            "yearly": {k: round(v["net"], 2) for k, v in sorted(y.items())}}


# --------------------------------------------------------------------------- controls


def verify_extractor(strategy_cls, bars: Sequence[Bar], spread: float = 0.30,
                     start_equity: float = 10_000.0) -> Dict[str, object]:
    """Prove `simulate` IS `run_e2e`: same trades, same total return, at a flat per-side cost.

    An extractor that quietly diverged from the gate would make every attribution below
    meaningless, so this equality is asserted in the test file rather than asserted in prose.
    """
    e2e = run_e2e(strategy_cls, bars, start_equity=start_equity, spread=spread)
    sim = simulate(strategy_cls, bars, cost_abs_per_side=spread, start_equity=start_equity)
    return {"e2e_trades": e2e.trades, "sim_trades": len(sim.trades),
            "e2e_total_return": e2e.metrics.get("total_return"),
            "sim_total_return": sim.total_return,
            "trades_match": e2e.trades == len(sim.trades),
            "return_match": (e2e.metrics.get("total_return") is not None
                             and abs(e2e.metrics["total_return"] - sim.total_return) < 1e-9),
            "breaches_e2e": e2e.risk_breaches, "breaches_sim": sim.breaches}


def exit_stats(rows: Sequence[TradeRow]) -> Dict[str, object]:
    """Hit rate and the exit-reason / win-loss split. `None` when there is nothing to measure."""
    if not rows:
        return {"trades": 0, "hit_rate": None, "by_reason": {}, "avg_win": None, "avg_loss": None}
    wins = [r.net_pnl for r in rows if r.net_pnl > 0.0]
    losses = [r.net_pnl for r in rows if r.net_pnl <= 0.0]
    by_reason: Dict[str, Dict[str, float]] = {}
    for r in rows:
        b = by_reason.setdefault(r.exit_reason, {"n": 0.0, "wins": 0.0, "net": 0.0})
        b["n"] += 1
        b["wins"] += 1.0 if r.net_pnl > 0.0 else 0.0
        b["net"] += r.net_pnl
    return {"trades": len(rows),
            "hit_rate": (len(wins) / len(rows)) if rows else None,
            "avg_win": (sum(wins) / len(wins)) if wins else None,
            "avg_loss": (sum(losses) / len(losses)) if losses else None,
            "by_reason": {k: {"n": int(v["n"]), "wins": int(v["wins"]), "net": round(v["net"], 2)}
                          for k, v in sorted(by_reason.items())}}


def _retime(bars: Sequence[Bar], closes: Sequence[float]) -> List[Bar]:
    """Rebuild a flat bar series on `bars`' timestamps with the given closes, in order."""
    out: List[Bar] = []
    for b, c in zip(bars, closes):
        out.append(Bar(time=b.time, open=c, high=c, low=c, close=c, tick_volume=b.tick_volume))
    return out


def reversed_series_control(bars: Sequence[Bar]) -> List[Bar]:
    """The SAME real series run BACKWARDS.

    A market-neutral spread-capture rule must not care about the arrow of time. A rule that only
    wins forwards is a disguised DIRECTIONAL bet, and this control is what makes that visible.
    """
    return _retime(bars, list(reversed([b.close for b in bars])))


def zero_drift_control(bars: Sequence[Bar], seed: int = 20261014) -> List[Bar]:
    """A deterministic zero-drift GBM series with the SAME realised daily volatility.

    Same vol, no drift, no fat tails beyond lognormal. If a "spread capture" rule earns its money
    from the drift rather than from the spread, it shows up here as flat or negative.
    """
    from harness.market import _LCG
    closes = [b.close for b in bars]
    rets = [math.log(closes[i] / closes[i - 1]) for i in range(1, len(closes))
            if closes[i - 1] > 0 and closes[i] > 0]
    mean = sum(rets) / len(rets) if rets else 0.0
    var = (sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)) if len(rets) > 1 else 0.0
    sd = math.sqrt(var)
    rng = _LCG(seed)
    out: List[float] = [closes[0]]
    for _ in range(len(bars) - 1):
        z = 0.0
        for _ in range(6):                      # 6 uniforms -> ~Gaussian by CLT, deterministic
            z += rng.next()
        z = (z - 3.0) / math.sqrt(0.5)
        out.append(out[-1] * math.exp(-0.5 * sd * sd + sd * z))
    return _retime(bars, out)


# --------------------------------------------------------------------------- protocol


def _sim(factory, bars: Sequence[Bar], strict: bool, cost_bps: float = MEASURED_COST_BPS):
    return simulate(factory, bars, cost_bps_per_side=cost_bps, strict_stop=strict)


def _fmt(v) -> str:
    return "n/a" if v is None else "%.4f" % v


def _sep_rows(report) -> List[Dict[str, object]]:
    return [{"feature": n, "auc": s.auc, "n_win": s.n_win, "n_loss": s.n_loss,
             "abs_dev": (abs(s.auc - 0.5) if s.auc is not None else None)}
            for n, s in report.ranked()]


def drawdown_halt(equity: Sequence[float], limit: float = 0.20,
                  start: float = 10_000.0) -> Dict[str, object]:
    """Where the fleet's own drawdown limit stopped the run.

    `gate.hard_gate()` returns `hold` once drawdown reaches `max_drawdown`, so a realised net that
    lands at about `-limit` is a RUIN outcome, not the strategy's unconstrained expectancy. Saying
    so is the difference between reporting a number and reporting what it means.
    """
    peak = start
    for i, e in enumerate(equity):
        peak = max(peak, e)
        if (peak - e) / peak >= limit:
            return {"halt_index": i, "bars": len(equity), "min_equity": min(equity),
                    "halted": True}
    return {"halt_index": None, "bars": len(equity), "min_equity": min(equity), "halted": False}


def phantom_stop_share(rows: Sequence[TradeRow]) -> Dict[str, object]:
    """Trades that exited at their STOP for a PROFIT — arithmetically impossible for a long.

    `run_e2e` exits at `pos.stop` whenever the bar reaches it, with no check that the fill was on
    the correct side of it. A fill that gapped past the stop therefore books `stop - entry`.
    """
    stop_rows = [r for r in rows if r.exit_reason == "stop"]
    phantom = [r for r in stop_rows if r.net_pnl > 0.0]
    total = sum(r.net_pnl for r in rows)
    return {"stop_exits": len(stop_rows), "stop_exits_that_won": len(phantom),
            "phantom_net": sum(r.net_pnl for r in phantom), "total_net": total,
            "phantom_share_of_net": (sum(r.net_pnl for r in phantom) / total) if total else None}


def run_protocol(verbose: bool = True) -> Dict[str, object]:
    """Diagnose -> fix -> attribute -> pre-register -> DEV -> TEST once -> controls.

    Returns every measurement. Prints nothing when `verbose` is False. The TEST window is read
    exactly once, after the freeze; the control runs in §8 are POST-HOC falsification and are never
    used to re-tune anything.
    """
    from harness.evaluate import concentration, deflated_haircut, fleet_report
    from harness.feature_separation import separation
    from harness.fix_contract import ReSpec

    def say(*a):
        if verbose:
            print(*a)

    bars_all = load_daily_bars()
    dev_bars = load_daily_bars(start=DEV_WINDOW[0], end=DEV_WINDOW[1])
    test_bars = load_daily_bars(start=TEST_WINDOW[0], end=TEST_WINDOW[1])
    out: Dict[str, object] = {"data": DAILY_CSV, "bars_total": len(bars_all),
                              "bars_dev": len(dev_bars), "bars_test": len(test_bars),
                              "cost_bps_per_side": MEASURED_COST_BPS,
                              "dev_window": DEV_WINDOW, "test_window": TEST_WINDOW}

    say("=" * 78)
    say("F6  Apex_QuoteLadder — zero-trade diagnosis, fix, attribution, re-spec")
    say("=" * 78)
    say("data   : FRED SP500 daily close (REAL), %s" % DAILY_CSV)
    say("series : %d bars | DEV %d bars | TEST %d bars" % (len(bars_all), len(dev_bars),
                                                           len(test_bars)))
    say("cost   : measured mean %.3f bps/side (dccsignals WAVE_ENHANCE E6), not the flat %.1f"
        % (MEASURED_COST_BPS, FLAT_COST_BPS_SWEPT))

    # ---------------------------------------------------------------- 1 diagnosis
    say("")
    say("-" * 78)
    say("1. DIAGNOSIS — reproduce the zero-trade result")
    say("-" * 78)
    diag = diagnose_zero_trades(bars_all)
    out["diagnosis"] = diag
    say("  flat bars (high == low)            : %d / %d  (all_flat=%s)"
        % (diag["flat_bars"], diag["bars"], diag["all_flat"]))
    say("  QuoteLadder reference trades       : %d" % diag["reference_trades"])
    say("  reference total_return             : %r" % diag["reference_total_return"])
    say("  measurable / reason                : %r / %r"
        % (diag["reference_measurable"], diag["reference_not_measured_reason"]))
    say("  bars where an entry was considered : %d" % diag["bars_where_entry_considered"])
    say("  bars where BOTH sides unsatisfiable: %d  (%.4f)"
        % (diag["bars_where_both_sides_unsatisfiable"], diag["unsatisfiable_share"]))
    for s in diag["sample"]:
        say("    close=%.2f low=%.2f bid=%.6f bid-low=%+.6f | high=%.2f ask=%.6f high-ask=%+.6f"
            % (s["close"], s["low"], s["bid"], s["bid_minus_low"], s["high"], s["ask"],
               s["high_minus_ask"]))

    # ---------------------------------------------------------------- 2 the fix
    say("")
    say("-" * 78)
    say("2. THE FIX — quote from the last completed bar (no parameter changed)")
    say("-" * 78)
    say(fleet_report([run_e2e(QuoteLadder, bars_all), run_e2e(QuoteLadderFixed, bars_all)]))
    vc = verify_extractor(QuoteLadderFixed, bars_all)
    out["extractor_check"] = vc
    say("  extractor == run_e2e : trades %d/%d match=%s | return %.6f vs %.6f match=%s"
        % (vc["e2e_trades"], vc["sim_trades"], vc["trades_match"], vc["e2e_total_return"],
           vc["sim_total_return"], vc["return_match"]))

    # ---------------------------------------------------------------- 3 DEV, harness model
    say("")
    say("-" * 78)
    say("3. DEV %s..%s — attribution under the HARNESS's own fill model" % DEV_WINDOW)
    say("-" * 78)
    dev_loose = _sim(QuoteLadderFixed, dev_bars, strict=False)
    loose_report = separation(trade_features(dev_loose.trades), trade_wins(dev_loose.trades))
    out["dev_loose"] = {"trades": len(dev_loose.trades), "net": dev_loose.total_return,
                        "sharpe": dev_loose.sharpe, "exit_stats": exit_stats(dev_loose.trades),
                        "phantom": phantom_stop_share(dev_loose.trades),
                        "separation": _sep_rows(loose_report)}
    say("  DEV trades=%d net=%s sharpe=%s maxDD=%.4f" % (len(dev_loose.trades),
        _fmt(dev_loose.total_return), _fmt(dev_loose.sharpe), dev_loose.max_drawdown))
    say("  | feature | AUC | |AUC-0.5| | n_win | n_loss |")
    for n, s in loose_report.ranked():
        say("  | %s | %s | %s | %d | %d |"
            % (n, ("%.4f" % s.auc) if s.auc is not None else "NOT MEASURED",
               ("%.4f" % abs(s.auc - 0.5)) if s.auc is not None else "NOT MEASURED",
               s.n_win, s.n_loss))
    say("  DEV exit stats: %r" % exit_stats(dev_loose.trades))
    say("  DEV phantom-stop: %r" % phantom_stop_share(dev_loose.trades))

    # ---------------------------------------------------------------- 4 model control
    say("")
    say("-" * 78)
    say("4. MODEL CONTROL on DEV — is that net real? (decided on DEV, before any TEST read)")
    say("-" * 78)
    say("  A long CANNOT profit by hitting its stop, yet the harness books `stop - entry`")
    say("  whenever the fill gapped past the stop. That is a phantom gain — the same class of")
    say("  defect as a tester boundary close: a REPORTED number that is not a REALISED one.")
    ctrl = []
    for label, series, strict in (
            ("loose (run_e2e fill model)", dev_bars, False),
            ("REALISED (strict stop)", dev_bars, True),
            ("reversed series, loose", reversed_series_control(dev_bars), False),
            ("reversed series, REALISED", reversed_series_control(dev_bars), True),
            ("zero-drift GBM, loose", zero_drift_control(dev_bars), False),
            ("zero-drift GBM, REALISED", zero_drift_control(dev_bars), True)):
        s = _sim(QuoteLadderFixed, series, strict=strict)
        ctrl.append({"control": label, "trades": len(s.trades), "net": s.total_return,
                     "sharpe": s.sharpe})
        say("    %-27s trades=%-4d net=%-9s sharpe=%s"
            % (label, len(s.trades), _fmt(s.total_return), _fmt(s.sharpe)))
    out["dev_controls"] = ctrl
    say("  => a market-neutral rule must not earn money on a zero-drift random walk. It does")
    say("     under the loose model and does not under the realised model, so the REALISED model")
    say("     (strict stop) is the one this unit scores on from here on.")

    # ---------------------------------------------------------------- 5 DEV attribution
    say("")
    say("-" * 78)
    say("5. DEV attribution under the REALISED model")
    say("-" * 78)
    dev_sim = _sim(QuoteLadderFixed, dev_bars, strict=True)
    report = separation(trade_features(dev_sim.trades), trade_wins(dev_sim.trades))
    out["dev_realised"] = {"trades": len(dev_sim.trades), "net": dev_sim.total_return,
                           "sharpe": dev_sim.sharpe, "max_drawdown": dev_sim.max_drawdown,
                           "exit_stats": exit_stats(dev_sim.trades),
                           "yearly": {k: round(v["net"], 2) for k, v in
                                      sorted(yearly_net(dev_sim.trades, dev_bars).items())},
                           "concentration": concentration([r.net_pnl for r in dev_sim.trades]),
                           "separation": _sep_rows(report)}
    say("  DEV trades=%d net=%s sharpe=%s maxDD=%.4f" % (len(dev_sim.trades),
        _fmt(dev_sim.total_return), _fmt(dev_sim.sharpe), dev_sim.max_drawdown))
    say("  | feature | AUC | |AUC-0.5| | n_win | n_loss |")
    for n, s in report.ranked():
        say("  | %s | %s | %s | %d | %d |"
            % (n, ("%.4f" % s.auc) if s.auc is not None else "NOT MEASURED",
               ("%.4f" % abs(s.auc - 0.5)) if s.auc is not None else "NOT MEASURED",
               s.n_win, s.n_loss))
    say("  DEV exit stats: %r" % exit_stats(dev_sim.trades))
    say("  DEV yearly=%r" % out["dev_realised"]["yearly"])
    say("  DEV concentration=%r" % out["dev_realised"]["concentration"])
    dh = drawdown_halt(dev_sim.equity)
    out["dev_realised"]["drawdown_halt"] = dh
    say("  DEV drawdown halt: %r  (the fleet's own 20%% limit stops trading -> a RUIN"
        % dh)
    say("    outcome, not the unconstrained expectancy)")
    import statistics as _st
    med = {k: _st.median(r.features[k] for r in dev_sim.trades) for k in
           ("spread", "spread_bps", "take_dist_bps", "stop_dist_bps", "reward_risk",
            "sigma_bps", "touch_dist_bps")}
    out["dev_ladder_geometry"] = med
    say("  DEV ladder geometry (medians, price units / bps): spread=%.6f (%.4f bps) "
        "take_dist=%.4f bps stop_dist=%.4f bps reward_risk=%.4f (1 : %.1f) sigma=%.4f bps "
        "touch_dist=%.4f bps"
        % (med["spread"], med["spread_bps"], med["take_dist_bps"], med["stop_dist_bps"],
           med["reward_risk"], (1.0 / med["reward_risk"]) if med["reward_risk"] else float("inf"),
           med["sigma_bps"], med["touch_dist_bps"]))
    say("  dimensionless log term (2/gamma)*ln(1+gamma/k) at the reference defaults = %.6f"
        % ((2.0 / 0.10) * math.log(1.0 + 0.10 / 1.5)))

    # ---------------------------------------------------------------- 6 sweep + freeze
    say("")
    say("-" * 78)
    say("6. DEV threshold sweep under the REALISED model — DESIGN on DEV only")
    say("-" * 78)
    feats = sorted({round(r.features["touch_dist_bps"], 4) for r in dev_sim.trades})
    thresholds = ([0.0] + [feats[min(len(feats) - 1, int(len(feats) * q))]
                           for q in (0.2, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9)]) if feats else [0.0]
    sweep = []
    for t in thresholds:
        s = _sim(lambda: QuoteLadderRespec(min_touch_bps=t), dev_bars, strict=True)
        sweep.append({"min_touch_bps": float(t), "trades": len(s.trades),
                      "total_return": s.total_return, "sharpe": s.sharpe,
                      "max_drawdown": s.max_drawdown})
    out["dev_sweep"] = sweep
    say("  | min_touch_bps | trades | DEV net | DEV sharpe | maxDD |")
    for s in sweep:
        say("  | %.2f | %d | %s | %s | %.4f |"
            % (s["min_touch_bps"], s["trades"], _fmt(s["total_return"]), _fmt(s["sharpe"]),
               s["max_drawdown"]))

    chosen = max(sweep, key=lambda s: (s["total_return"] if s["total_return"] is not None
                                       else float("-inf")))
    threshold = float(chosen["min_touch_bps"])
    rule = ("quote the ladder from the last COMPLETED bar (history[-1].close) and observe the "
            "fill against the current bar; enter only when the touch distance to the quoted level "
            "is >= %.2f bps of the reference close" % threshold)
    rec = ReSpec(bot_id=BOT_ID, dev=DEV_WINDOW, test=TEST_WINDOW)
    rec.pre_register(rule=rule, params={"min_touch_bps": threshold},
                     attribution={"separation": {n: {"auc": s.auc, "n_win": s.n_win,
                                                     "n_loss": s.n_loss}
                                                 for n, s in report.measured()},
                                  "chosen_feature": "touch_dist_bps",
                                  "chosen_threshold": threshold,
                                  "dev_auc": report["touch_dist_bps"].auc,
                                  "fill_model": "realised (strict stop)",
                                  "window": "DEV %s..%s" % DEV_WINDOW})
    out["rule"] = rule
    out["threshold"] = threshold
    say("")
    say("  FROZEN: min_touch_bps=%.2f (chosen on DEV by DEV net under the realised model)"
        % threshold)
    say("  rule: %s" % rule)

    dev_frozen = _sim(lambda: QuoteLadderRespec(min_touch_bps=threshold), dev_bars, strict=True)
    dev_gate = gate_result(dev_frozen.trades, dev_bars, dev_frozen.total_return)
    rec.record_dev(total_return=dev_frozen.total_return, sharpe=dev_frozen.sharpe,
                   gate_passed=dev_gate["gate_passed"])
    out["dev_frozen"] = dev_gate
    say("  DEV (frozen rule): trades=%d net=%s gate=%s yearly=%r"
        % (len(dev_frozen.trades), _fmt(dev_frozen.total_return), dev_gate["gate_passed"],
           dev_gate["yearly"]))

    # ---------------------------------------------------------------- 7 TEST, once
    say("")
    say("-" * 78)
    say("7. TEST %s..%s — read ONCE, after the freeze" % TEST_WINDOW)
    say("-" * 78)
    test_sim = _sim(lambda: QuoteLadderRespec(min_touch_bps=threshold), test_bars, strict=True)
    test_gate = gate_result(test_sim.trades, test_bars, test_sim.total_return)
    test_loose = _sim(lambda: QuoteLadderRespec(min_touch_bps=threshold), test_bars, strict=False)
    test_loose_gate = gate_result(test_loose.trades, test_bars, test_loose.total_return)
    out["test_realised"] = dict(test_gate)
    out["test_realised"].update({"trades": len(test_sim.trades), "sharpe": test_sim.sharpe,
                                 "max_drawdown": test_sim.max_drawdown,
                                 "exit_stats": exit_stats(test_sim.trades)})
    out["test_loose"] = dict(test_loose_gate)
    out["test_loose"].update({"trades": len(test_loose.trades), "sharpe": test_loose.sharpe,
                              "phantom": phantom_stop_share(test_loose.trades)})
    say("  REALISED model: trades=%d net=%s sharpe=%s maxDD=%.4f"
        % (len(test_sim.trades), _fmt(test_sim.total_return), _fmt(test_sim.sharpe),
           test_sim.max_drawdown))
    say("    exit stats=%r" % exit_stats(test_sim.trades))
    say("    yearly=%r concentration=%r" % (test_gate["yearly"], test_gate["concentration"]))
    say("    gate: years %d/%d (need %d) ok=%s | conc<1 ok=%s | net>0 ok=%s -> PASSED=%s"
        % (test_gate["years_positive"], test_gate["years_total"], test_gate["years_required"],
           test_gate["years_ok"], test_gate["concentration_ok"], test_gate["net_ok"],
           test_gate["gate_passed"]))
    dh_t = drawdown_halt(test_sim.equity)
    out["test_realised"]["drawdown_halt"] = dh_t
    say("    TEST drawdown halt: %r" % dh_t)
    say("  HARNESS (loose) model, for the record: trades=%d net=%s sharpe=%s -> gate PASSED=%s"
        % (len(test_loose.trades), _fmt(test_loose.total_return), _fmt(test_loose.sharpe),
           test_loose_gate["gate_passed"]))
    say("    yearly=%r concentration=%r" % (test_loose_gate["yearly"],
                                            test_loose_gate["concentration"]))
    say("    phantom-stop: %r" % phantom_stop_share(test_loose.trades))
    rec.record_test(total_return=test_sim.total_return, sharpe=test_sim.sharpe,
                    gate_passed=test_gate["gate_passed"])

    # ---------------------------------------------------------------- 8 controls
    say("")
    say("-" * 78)
    say("8. TEST controls — POST-HOC falsification (reported, never used to re-tune)")
    say("-" * 78)
    post = []
    for label, series in (("reversed series", reversed_series_control(test_bars)),
                          ("zero-drift GBM", zero_drift_control(test_bars))):
        for strict in (True, False):
            s = _sim(lambda: QuoteLadderRespec(min_touch_bps=threshold), series, strict=strict)
            post.append({"control": label, "model": "realised" if strict else "loose",
                         "trades": len(s.trades), "net": s.total_return, "sharpe": s.sharpe})
            say("    %-16s %-9s trades=%-4d net=%s sharpe=%s"
                % (label, "REALISED" if strict else "loose", len(s.trades),
                   _fmt(s.total_return), _fmt(s.sharpe)))
    out["test_controls"] = post

    n_trials = len(sweep) + 1
    out["search_trials"] = n_trials
    out["deflated_haircut"] = deflated_haircut(n_trials)
    out["respec"] = rec
    out["verdict"] = rec.verdict()
    say("")
    say("  search effort: %d configurations scored on DEV; deflated_haircut(%d)=%.4f (a PENALTY"
        % (n_trials, n_trials, out["deflated_haircut"]))
    say("    on the DEV Sharpe, not a claim).")
    say("")
    say("  ReSpec VERDICT (derived, never declared): %s" % rec.verdict())
    say("  dev=%r" % (rec.dev_result(),))
    say("  test=%r" % (rec.test_result(),))
    return out


def build_frozen_record():
    """The frozen `ReSpec` for F6, rebuilt from the protocol. For the verdict unit (V1)."""
    return run_protocol(verbose=False)["respec"]


RECORD_JSON = os.path.join(REPO_ROOT, "out", "wave_fix", "F6_quote_ladder_respec.json")


def write_record_json(path: str = RECORD_JSON) -> str:      # pragma: no cover - CLI
    """Persist the record for the fan-in unit. The ReSpec object is not JSON-serialisable."""
    import json
    r = run_protocol(verbose=False)
    rec = r["respec"]
    payload = {
        "bot_id": rec.bot_id, "unit": "F6", "owner_files": [
            "mql5/Apex_QuoteLadder.mq5", "src/mql5bots/respec/quote_ladder.py",
            "docs/FIX_Apex_QuoteLadder.md", "tests/test_fix_quote_ladder.py"],
        "dev_window": list(rec.dev), "test_window": list(rec.test),
        "pre_registered": rec.is_pre_registered(), "rule": rec.rule, "params": rec.params,
        "attribution": rec.attribution,
        "dev_result": {"total_return": rec.dev_result().total_return,
                       "sharpe": rec.dev_result().sharpe,
                       "gate_passed": rec.dev_result().gate_passed},
        "test_result": {"total_return": rec.test_result().total_return,
                        "sharpe": rec.test_result().sharpe,
                        "gate_passed": rec.test_result().gate_passed},
        "verdict": rec.verdict(),
        "test_harness_model": {k: r["test_loose"][k] for k in
                               ("total_return", "sharpe", "gate_passed", "years_positive",
                                "years_total", "concentration")},
        "test_realised_model": {k: r["test_realised"][k] for k in
                                ("total_return", "sharpe", "gate_passed", "years_positive",
                                 "years_total", "concentration")},
        "diagnosis": {k: r["diagnosis"][k] for k in
                      ("bars", "flat_bars", "reference_trades", "reference_measurable",
                       "bars_where_both_sides_unsatisfiable", "unsatisfiable_share")},
        "search_trials": r["search_trials"], "deflated_haircut": r["deflated_haircut"],
        "cost_bps_per_side": r["cost_bps_per_side"], "data": r["data"],
        "disclosure": ("no window in this programme is virgin; DEV and TEST have both been read "
                       "before by earlier waves. The protocol is a discipline, not a claim of "
                       "uncontaminated data."),
        "mql5_port": "NOT DONE — the re-spec did not clear the gate",
    }
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, sort_keys=True)
    return path


def main() -> int:                                          # pragma: no cover - CLI
    r = run_protocol(verbose=True)
    path = write_record_json()
    print("  record written: %s" % path)
    print("  verdict=%s" % r["verdict"])
    return 0


if __name__ == "__main__":                                  # pragma: no cover - CLI
    raise SystemExit(main())
