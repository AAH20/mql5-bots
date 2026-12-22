"""G6 — the harness stop-fill phantom: the FIX, and `Apex_QuoteLadder` re-measured on the
corrected engine.

THE DEFECT (measured in the HARNESS, not the bot)
-------------------------------------------------
`harness.evaluate.run_e2e` exited an open position at `pos.stop` UNCONDITIONALLY whenever the
bar's low/high reached the stop, with no check that the fill was on the correct side of it. A
long that GAPPED PAST its stop (the bar OPENED below the stop) was therefore booked at
`pos.stop` — `stop - entry` — a GAIN on a losing trade.

Measured by WAVE_FIX unit F6 on the real FRED SP500 daily series (TEST 2023-2024): 85 of 138
stop exits were 'winners' and the phantom gains were **248.9% of the entire reported net**.
Two controls — a zero-drift GBM and the same series run BACKWARDS — both "profited" under that
model and both lost under a realised one.

THE FIX (this unit; `harness/evaluate.py` is this unit's to change)
-------------------------------------------------------------------
A stop is a MARKET order. For the exit fill `F`:

    long  (stop below the entry):  F = min(pos.stop, bar.open)
    short (stop above the entry):  F = max(pos.stop, bar.open)

If the bar OPENED beyond the stop, the fill is that OPEN — a gap. Otherwise the fill is the
stop price. A stop can therefore NEVER fill better than the stop price, and the change is
SURGICAL: with no bar opening beyond its stop the fill is byte-identical to the old model.

WHAT THIS MODULE MEASURES
-------------------------
`simulate_corrected` mirrors the CORRECTED `run_e2e` line for line and records each trade's exit
reason, so the phantom can be counted. It is asserted equal to `run_e2e` (trades and total
return) in `tests/test_fix2_quote_ladder.py` — an extractor that diverged from the gate would
make the whole re-measurement meaningless. The bot is then re-measured under the corrected
engine and the OLD model's number is reported beside it, so the discrepancy F6 found is
resolved on the record rather than papered over.

DISCLOSURE (required): no window in this programme is virgin. Both DEV (2019-2022) and TEST
(2023-2024) have been read before, by earlier waves; F6 chose the re-spec rule ON the DEV
window. The protocol is a DISCIPLINE, not a claim of uncontaminated data.

EVIDENCE BOUNDARY
-----------------
IMPLEMENTED: the corrected fill model, the per-trade extractor cross-checked against
`run_e2e`, the re-measurement of `Apex_QuoteLadder` under both fill models, the controls, and
the record. NOT IMPLEMENTED HERE: any `.ex5` execution, any MT5 Strategy Tester run, any
intrabar data. FRED SP500 is a one-value-per-day index close, so the fill test is a
close-cross PROXY, not a verified intrabar touch. Cost is the DOCUMENTED measured mean
(22.185 bps/side at $1M notional, dcc-phase-signals WAVE_ENHANCE E6).
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

from mql5bots.core import AccountState, Bar, Position, RiskLimits

from harness.evaluate import (concentration, infer_bars_per_day_int, infer_periods_per_year,
                              max_drawdown, run_e2e, sharpe)
from mql5bots.respec.quote_ladder import (DEV_WINDOW, MEASURED_COST_BPS, TEST_WINDOW,
                                          QuoteLadder, QuoteLadderFixed, QuoteLadderRespec,
                                          exit_stats, gate_result, load_daily_bars,
                                          phantom_stop_share, reversed_series_control,
                                          yearly_net, zero_drift_control)
from mql5bots.respec.quote_ladder import simulate as simulate_old_model

BOT_ID = "Apex_QuoteLadder"
UNIT = "G6"

# The re-spec rule F6 pre-registered (chosen on DEV under a realised fill model, frozen before
# the TEST read). Provenance: out/wave_fix/F6_quote_ladder_respec.json -> params.min_touch_bps.
F6_FROZEN_MIN_TOUCH_BPS = 68.9534

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
RECORD_JSON = os.path.join(REPO_ROOT, "out", "wave_fix2", "G6.json")


# --------------------------------------------------------------------------- extractor


@dataclass
class TradeRow:
    """One trade with its exit reason, so a phantom STOP WIN can be counted."""

    entry_index: int
    exit_index: int
    side: str
    entry_price: float
    exit_price: float
    exit_reason: str            # 'stop' | 'take' | 'close' | 'end'
    gross_pnl: float
    cost: float
    net_pnl: float              # round-trip net: exit leg minus BOTH cost legs


@dataclass
class SimResult:
    trades: List[TradeRow]
    equity: List[float]
    pnls: List[float]
    total_return: Optional[float]
    sharpe: Optional[float]
    max_drawdown: float
    breaches: int


def simulate_corrected(strategy_cls, bars: Sequence[Bar], *,
                       cost_abs_per_side: Optional[float] = None,
                       cost_bps_per_side: Optional[float] = None,
                       start_equity: float = 10_000.0,
                       limits: Optional[RiskLimits] = None) -> SimResult:
    """Mirror the CORRECTED `harness.evaluate.run_e2e`, recording each exit's reason.

    Exactly one of `cost_abs_per_side` / `cost_bps_per_side` must be given:
      * `cost_abs_per_side` — dollars per lot per side (the `run_e2e` `spread` convention);
      * `cost_bps_per_side` — basis points of the ENTRY notional per side (the measured model).

    With `cost_abs_per_side` set to the same `spread` `run_e2e` uses, this reproduces `run_e2e`
    EXACTLY (trades, pnl list and total return). That equality is asserted in the test file.
    """
    if (cost_abs_per_side is None) == (cost_bps_per_side is None):
        raise ValueError("give exactly one of cost_abs_per_side / cost_bps_per_side")

    lim = (limits or getattr(strategy_cls, "limits", RiskLimits())).validate()
    strat = strategy_cls()

    equity = start_equity
    day_start = start_equity
    peak = start_equity
    pos: Optional[Position] = None
    entry_cost = 0.0
    entry_index = 0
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

    def book(exit_index: int, exit_price: float, reason: str, p: Position) -> float:
        """Exit `p` at `exit_price`: append the exit leg to `pnls`, the round trip to `rows`."""
        leg = p.unrealized(exit_price) - cost_of(p.entry, p.lots)
        pnls.append(leg)
        direction = 1.0 if p.side == "buy" else -1.0
        rows.append(TradeRow(entry_index=entry_index, exit_index=exit_index, side=p.side,
                             entry_price=p.entry, exit_price=exit_price, exit_reason=reason,
                             gross_pnl=direction * (exit_price - p.entry) * p.lots,
                             cost=entry_cost + cost_of(p.entry, p.lots),
                             net_pnl=leg - entry_cost))
        return leg

    for i, bar in enumerate(bars):
        # 1. manage an open position against this bar's range — THE CORRECTED FILL MODEL
        if pos is not None:
            hit, reason = None, ""
            if pos.side == "buy":
                if pos.stop is not None and bar.low <= pos.stop:
                    hit, reason = min(pos.stop, bar.open), "stop"
                elif pos.take is not None and bar.high >= pos.take:
                    hit, reason = pos.take, "take"
            else:
                if pos.stop is not None and bar.high >= pos.stop:
                    hit, reason = max(pos.stop, bar.open), "stop"
                elif pos.take is not None and bar.low <= pos.take:
                    hit, reason = pos.take, "take"
            if hit is not None:
                equity += book(i, hit, reason, pos)
                pos, entry_cost = None, 0.0

        peak = max(peak, equity)
        acct = AccountState(balance=equity, equity=equity, day_start_equity=day_start,
                            positions=[] if pos is None else [pos], peak_equity=peak)
        try:
            d = strat.on_bar(bar, history, acct)
            d.validate()
        except Exception:                                   # noqa: BLE001 - counted, not hidden
            breaches += 1
            eq_curve.append(equity)
            history.append(bar)
            continue

        if d.action in ("buy", "sell") and pos is None:
            if equity <= day_start * (1.0 - lim.max_daily_loss):
                breaches += 1
            else:
                fill = bars[i + 1].open if i + 1 < len(bars) else bar.close
                if d.lots <= lim.max_lot and d.stop is not None:
                    pos = Position(symbol="SP500", side=d.action, lots=d.lots, entry=fill,
                                   stop=d.stop, take=d.take, ticket=i)
                    entry_cost = cost_of(fill, d.lots)
                    entry_index = i
                    equity -= entry_cost
                else:
                    breaches += 1
        elif d.action == "close" and pos is not None:
            fill = bars[i + 1].open if i + 1 < len(bars) else bar.close
            equity += book(i, fill, "close", pos)
            pos, entry_cost = None, 0.0

        if i % bars_per_day == 0:
            day_start = equity
        eq_curve.append(equity)
        history.append(bar)

    if pos is not None:                                     # mark to market at the end
        equity += book(len(bars) - 1, bars[-1].close, "end", pos)
        eq_curve[-1] = equity

    rets = [eq_curve[i] / eq_curve[i - 1] - 1.0 for i in range(1, len(eq_curve))
            if eq_curve[i - 1] > 0]
    return SimResult(trades=rows, equity=eq_curve, pnls=pnls,
                     total_return=(equity / start_equity) - 1.0,
                     sharpe=sharpe(rets, periods_per_year=periods_per_year),
                     max_drawdown=max_drawdown(eq_curve), breaches=breaches)


def verify_corrected_extractor(strategy_cls, bars: Sequence[Bar], spread: float = 0.30,
                               start_equity: float = 10_000.0) -> Dict[str, object]:
    """Prove `simulate_corrected` IS the corrected `run_e2e`: same trades, same total return."""
    e2e = run_e2e(strategy_cls, bars, start_equity=start_equity, spread=spread)
    sim = simulate_corrected(strategy_cls, bars, cost_abs_per_side=spread,
                             start_equity=start_equity)
    return {"e2e_trades": e2e.trades, "sim_trades": len(sim.trades),
            "e2e_total_return": e2e.metrics.get("total_return"),
            "sim_total_return": sim.total_return,
            "trades_match": e2e.trades == len(sim.trades),
            "return_match": (e2e.metrics.get("total_return") is not None
                             and abs(e2e.metrics["total_return"] - sim.total_return) < 1e-9),
            "pnls_match": len(e2e.pnls) == len(sim.pnls)
            and all(abs(a - b) < 1e-9 for a, b in zip(e2e.pnls, sim.pnls))}


def drawdown_halt(equity: Sequence[float], limit: float = 0.20,
                  start: float = 10_000.0) -> Dict[str, object]:
    """Where the fleet's own drawdown limit stopped the run (a RUIN, not an expectancy)."""
    peak = start
    for i, e in enumerate(equity):
        peak = max(peak, e)
        if (peak - e) / peak >= limit:
            return {"halt_index": i, "bars": len(equity), "min_equity": min(equity),
                    "halted": True}
    return {"halt_index": None, "bars": len(equity), "min_equity": min(equity), "halted": False}


# --------------------------------------------------------------------------- minimal probe


def _gap_probe_bars() -> List[Bar]:
    """100 -> 50 -> 50 -> 50: a long entered at 50 with its stop at 60 gapped PAST the stop."""
    return [Bar(time=1_760_000_000 + i * 86_400, open=c, high=c, low=c, close=c, tick_volume=1.0)
            for i, c in enumerate((100.0, 50.0, 50.0, 50.0))]


class _GapBuyProbe:
    """ONE long whose stop (60) sits above the next bar's open (50). A probe, not a strategy."""

    name = "gap_buy_probe"
    limits = RiskLimits()
    requires_intrabar_range = False

    def __init__(self):
        self._done = False

    def on_bar(self, bar, history, account):
        from mql5bots.core import Decision
        if self._done or not history:
            return Decision(action="hold")
        self._done = True
        return Decision(action="buy", lots=1.0, stop=60.0)


def defect_reproducer() -> Dict[str, object]:
    """The minimised defect, both ways: the OLD model pays the gap, the corrected one does not.

    Both sides use the ROUND-TRIP net convention (exit leg minus BOTH cost legs) so the two
    numbers are comparable. `run_e2e_total_return` is the corrected gate's own figure, shown
    beside the extractor's to confirm they agree.
    """
    bars = _gap_probe_bars()
    old = simulate_old_model(_GapBuyProbe, bars, cost_abs_per_side=0.30)     # F6's old mirror
    new = simulate_corrected(_GapBuyProbe, bars, cost_abs_per_side=0.30)     # corrected mirror
    gate = run_e2e(_GapBuyProbe, bars, spread=0.30)                          # the corrected gate
    return {"old_model_trades": len(old.trades), "old_model_net_pnl": old.trades[0].net_pnl,
            "old_model_total_return": old.total_return,
            "corrected_trades": len(new.trades), "corrected_net_pnl": new.trades[0].net_pnl,
            "corrected_total_return": new.total_return,
            "run_e2e_total_return": gate.metrics.get("total_return"),
            "old_booked_a_gain": bool(old.trades and old.trades[0].net_pnl > 0.0),
            "corrected_booked_a_gain": bool(new.trades and new.trades[0].net_pnl > 0.0)}


# --------------------------------------------------------------------------- protocol


def _respec_factory():
    return lambda: QuoteLadderRespec(min_touch_bps=F6_FROZEN_MIN_TOUCH_BPS)


def _fmt(v) -> str:
    return "n/a" if v is None else "%.4f" % v


def run_protocol(verbose: bool = True) -> Dict[str, object]:
    """Reproduce the defect -> prove the fix -> re-measure the bot -> controls -> record.

    Returns every measurement. Prints nothing when `verbose` is False. The corrected engine is
    the one scored; the old model's number is reported BESIDE it so the discrepancy is resolved
    on the record, not hidden.
    """
    def say(*a):
        if verbose:
            print(*a)

    bars_all = load_daily_bars()
    dev_bars = load_daily_bars(start=DEV_WINDOW[0], end=DEV_WINDOW[1])
    test_bars = load_daily_bars(start=TEST_WINDOW[0], end=TEST_WINDOW[1])
    out: Dict[str, object] = {
        "unit": UNIT, "bot_id": BOT_ID, "dev_window": DEV_WINDOW, "test_window": TEST_WINDOW,
        "cost_bps_per_side": MEASURED_COST_BPS, "bars_total": len(bars_all),
        "bars_dev": len(dev_bars), "bars_test": len(test_bars),
        "f6_frozen_min_touch_bps": F6_FROZEN_MIN_TOUCH_BPS}

    say("=" * 78)
    say("G6  the harness stop-fill phantom — fix, then re-measure Apex_QuoteLadder")
    say("=" * 78)
    say("data : FRED SP500 daily close (REAL) | %d bars | DEV %d | TEST %d"
        % (len(bars_all), len(dev_bars), len(test_bars)))
    say("cost : measured mean %.3f bps/side (dccsignals WAVE_ENHANCE E6)" % MEASURED_COST_BPS)

    # ------------------------------------------------------------- 1 the defect, minimised
    say("")
    say("-" * 78)
    say("1. THE DEFECT, MINIMISED — a long entered at 50 with its stop at 60")
    say("-" * 78)
    d = defect_reproducer()
    out["defect_reproducer"] = d
    say("  OLD model (unfixed run_e2e / F6 simulate): 1 trade, net %+.2f  -> booked a GAIN: %s"
        % (d["old_model_net_pnl"], d["old_booked_a_gain"]))
    say("  CORRECTED engine                        : %d trade(s), net %+.2f -> booked a GAIN: %s"
        % (d["corrected_trades"], d["corrected_net_pnl"], d["corrected_booked_a_gain"]))

    # ------------------------------------------------------------- 2 extractor check
    say("")
    say("-" * 78)
    say("2. EXTRACTOR == CORRECTED run_e2e (or the re-measurement means nothing)")
    say("-" * 78)
    vc = verify_corrected_extractor(QuoteLadderFixed, bars_all)
    out["extractor_check"] = vc
    say("  trades %d/%d match=%s | return %.6f vs %.6f match=%s | pnls match=%s"
        % (vc["e2e_trades"], vc["sim_trades"], vc["trades_match"], vc["e2e_total_return"],
           vc["sim_total_return"], vc["return_match"], vc["pnls_match"]))

    # ------------------------------------------------------------- 3 re-measure, both models
    say("")
    say("-" * 78)
    say("3. RE-MEASURE Apex_QuoteLadder — OLD model beside the CORRECTED engine")
    say("-" * 78)
    measurements: Dict[str, object] = {}
    for label, bars, factory in (("DEV", dev_bars, lambda: QuoteLadderFixed()),
                                 ("TEST", test_bars, lambda: QuoteLadderFixed()),
                                 ("DEV-respec", dev_bars, _respec_factory()),
                                 ("TEST-respec", test_bars, _respec_factory())):
        old = simulate_old_model(factory, bars, cost_bps_per_side=MEASURED_COST_BPS)
        new = simulate_corrected(factory, bars, cost_bps_per_side=MEASURED_COST_BPS)
        measurements[label] = {
            "old_trades": len(old.trades), "old_net": old.total_return, "old_sharpe": old.sharpe,
            "old_phantom": phantom_stop_share(old.trades),
            "corrected_trades": len(new.trades), "corrected_net": new.total_return,
            "corrected_sharpe": new.sharpe, "corrected_max_drawdown": new.max_drawdown,
            "corrected_phantom": phantom_stop_share(new.trades),
            "corrected_exit_stats": exit_stats(new.trades),
            "corrected_yearly": {k: round(v["net"], 2)
                                 for k, v in sorted(yearly_net(new.trades, bars).items())},
            "corrected_concentration": concentration([r.net_pnl for r in new.trades]),
            "corrected_drawdown_halt": drawdown_halt(new.equity),
            "corrected_gate": gate_result(new.trades, bars, new.total_return)}
        say("  %-12s OLD  trades=%-5d net=%-9s | CORRECTED trades=%-5d net=%-9s maxDD=%.4f"
            % (label, len(old.trades), _fmt(old.total_return), len(new.trades),
               _fmt(new.total_return), new.max_drawdown))
    out["measurements"] = measurements

    say("")
    say("  THE DISCREPANCY F6 FOUND, RESOLVED ON THE RECORD (TEST window, frozen re-spec):")
    tr = measurements["TEST-respec"]
    say("    OLD harness fill model : trades=%d net=%s | phantom stop wins=%d of %d, share=%s"
        % (tr["old_trades"], _fmt(tr["old_net"]), tr["old_phantom"]["stop_exits_that_won"],
           tr["old_phantom"]["stop_exits"], _fmt(tr["old_phantom"]["phantom_share_of_net"])))
    say("    CORRECTED engine      : trades=%d net=%s sharpe=%s maxDD=%.4f"
        % (tr["corrected_trades"], _fmt(tr["corrected_net"]), _fmt(tr["corrected_sharpe"]),
           tr["corrected_max_drawdown"]))
    say("    CORRECTED engine      : phantom stop wins=%d of %d, share=%s  (must be 0)"
        % (tr["corrected_phantom"]["stop_exits_that_won"], tr["corrected_phantom"]["stop_exits"],
           _fmt(tr["corrected_phantom"]["phantom_share_of_net"])))
    say("    CORRECTED gate        : %r" % (tr["corrected_gate"]["gate_passed"],))
    say("    CORRECTED yearly      : %r" % (tr["corrected_yearly"],))
    say("    CORRECTED drawdown halt: %r" % (tr["corrected_drawdown_halt"],))

    # ------------------------------------------------------------- 4 controls, corrected
    say("")
    say("-" * 78)
    say("4. CONTROLS on the CORRECTED engine — a market-neutral rule must not beat a coin")
    say("-" * 78)
    controls: List[Dict[str, object]] = []
    for label, series in (("reversed series", reversed_series_control(test_bars)),
                          ("zero-drift GBM", zero_drift_control(test_bars))):
        old = simulate_old_model(_respec_factory(), series, cost_bps_per_side=MEASURED_COST_BPS)
        new = simulate_corrected(_respec_factory(), series, cost_bps_per_side=MEASURED_COST_BPS)
        controls.append({"control": label, "old_trades": len(old.trades),
                         "old_net": old.total_return, "corrected_trades": len(new.trades),
                         "corrected_net": new.total_return})
        say("  %-16s OLD net=%-9s | CORRECTED net=%-9s  (trades %d -> %d)"
            % (label, _fmt(old.total_return), _fmt(new.total_return), len(old.trades),
               len(new.trades)))
    out["controls"] = controls

    # ------------------------------------------------------------- 5 the record
    from harness.fix_contract import ReSpec
    rec = ReSpec(bot_id=BOT_ID, dev=DEV_WINDOW, test=TEST_WINDOW)
    rule = ("re-measure the F6 pre-registered re-spec (quote the ladder from the last COMPLETED "
            "bar; enter only when the touch distance to the quoted level is >= %.4f bps of the "
            "reference close) on the CORRECTED harness, whose stop fills at min/max(stop, open) "
            "so a stop can never fill better than the stop price" % F6_FROZEN_MIN_TOUCH_BPS)
    rec.pre_register(rule=rule, params={"min_touch_bps": F6_FROZEN_MIN_TOUCH_BPS},
                     attribution={"separation": {"harness_fix": {
                         "phantom_share_old_test": tr["old_phantom"]["phantom_share_of_net"],
                         "phantom_share_corrected_test":
                             tr["corrected_phantom"]["phantom_share_of_net"]}},
                         "chosen_feature": "stop_fill_side",
                         "window": "TEST %s..%s" % TEST_WINDOW})
    devr = measurements["DEV-respec"]
    rec.record_dev(total_return=devr["corrected_net"], sharpe=devr["corrected_sharpe"],
                   gate_passed=devr["corrected_gate"]["gate_passed"])
    rec.record_test(total_return=tr["corrected_net"], sharpe=tr["corrected_sharpe"],
                    gate_passed=tr["corrected_gate"]["gate_passed"])
    # The UNMODIFIED bot on the SAME test window, under the corrected engine. Required for a
    # `fixed` verdict; here it is NOT MEASURED (the reference still produces 0 trades), which
    # is why the verdict can never be `fixed`.
    base_e2e = run_e2e(QuoteLadder, test_bars)
    rec.record_baseline_test(total_return=base_e2e.metrics.get("total_return"),
                             sharpe=base_e2e.metrics.get("sharpe"),
                             gate_passed=None)
    out["baseline_unmodified"] = {"trades": base_e2e.trades,
                                  "total_return": base_e2e.metrics.get("total_return"),
                                  "measurable": base_e2e.metrics.get("measurable")}
    out["respec"] = rec
    out["verdict"] = rec.verdict()
    out["rule"] = rule
    say("")
    say("-" * 78)
    say("5. RECORD (derived, never declared)")
    say("-" * 78)
    say("  baseline (unmodified QuoteLadder, corrected engine, TEST): trades=%d net=%r"
        % (base_e2e.trades, base_e2e.metrics.get("total_return")))
    say("  dev  =%r" % (rec.dev_result(),))
    say("  test =%r" % (rec.test_result(),))
    say("  VERDICT: %s" % rec.verdict())
    return out


# --------------------------------------------------------------------------- record


def _clean(v):
    """Recursively drop the non-serialisable ReSpec handle, keep everything else."""
    if isinstance(v, dict):
        return {k: _clean(x) for k, x in v.items() if k != "respec"}
    if isinstance(v, (list, tuple)):
        return [_clean(x) for x in v]
    return v


def write_record_json(path: str = RECORD_JSON) -> str:
    """Persist the G6 record for the fan-in unit (W1)."""
    r = run_protocol(verbose=False)
    rec = r["respec"]
    tr = r["measurements"]["TEST-respec"]
    dr = r["measurements"]["DEV-respec"]
    payload = {
        "unit": UNIT, "bot_id": BOT_ID,
        "owner_files": ["harness/evaluate.py", "mql5/Apex_QuoteLadder.mq5",
                        "src/mql5bots/respec/g6_quote_ladder.py",
                        "docs/FIX2_Apex_QuoteLadder.md",
                        "tests/test_fix2_quote_ladder.py"],
        "defect": ("harness/evaluate.py run_e2e exited at pos.stop without checking the fill "
                   "was on the correct side, so a long that GAPPED PAST its stop was PAID "
                   "`stop - entry` — a phantom gain on a loser"),
        "fix": ("stop fill is now min(pos.stop, bar.open) for a long and max(pos.stop, bar.open) "
                "for a short: a stop can never fill better than the stop price, and a gap fills "
                "at the bar's OPEN when the open is beyond the stop"),
        "defect_reproducer": r["defect_reproducer"],
        "extractor_check": r["extractor_check"],
        "baseline_unmodified": r["baseline_unmodified"],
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
        "test_old_model": {"trades": tr["old_trades"], "net": tr["old_net"],
                           "phantom": tr["old_phantom"]},
        "test_corrected_engine": {"trades": tr["corrected_trades"], "net": tr["corrected_net"],
                                  "sharpe": tr["corrected_sharpe"],
                                  "max_drawdown": tr["corrected_max_drawdown"],
                                  "phantom": tr["corrected_phantom"],
                                  "gate_passed": tr["corrected_gate"]["gate_passed"],
                                  "yearly": tr["corrected_yearly"],
                                  "concentration": tr["corrected_concentration"],
                                  "drawdown_halt": tr["corrected_drawdown_halt"],
                                  "exit_stats": tr["corrected_exit_stats"]},
        "dev_corrected_engine": {"trades": dr["corrected_trades"], "net": dr["corrected_net"],
                                 "gate_passed": dr["corrected_gate"]["gate_passed"]},
        "controls": r["controls"],
        "measurements": _clean(r["measurements"]),
        "cost_bps_per_side": r["cost_bps_per_side"],
        "f6_frozen_min_touch_bps": r["f6_frozen_min_touch_bps"],
        "mql5_compile": "see docs/FIX2_Apex_QuoteLadder.md",
        "disclosure": ("no window in this programme is virgin; DEV and TEST have both been read "
                       "before by earlier waves, and F6 chose the re-spec rule ON the DEV "
                       "window. The protocol is a discipline, not a claim of uncontaminated "
                       "data."),
    }
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(_clean(payload), fh, indent=2, sort_keys=True)
    return path


def main() -> int:
    r = run_protocol(verbose=True)
    path = write_record_json()
    print("  record written: %s" % path)
    print("  verdict=%s" % r["verdict"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
