"""K5 — `Apex_QuoteLadder` RE-MEASURED on the corrected harness, and the NEXT defect.

STEP 1 — RE-MEASURE (the stop-fill phantom is gone, so the old numbers are not comparable)
------------------------------------------------------------------------------------------
WAVE_FIX unit G6 repaired `harness.evaluate.run_e2e`: a stop now fills at `min(stop, open)` for a
long and `max(stop, open)` for a short, so a stop can never fill BETTER than the stop price. Before
that, a long that GAPPED PAST its stop was PAID `stop - entry` — a phantom gain on a loser — and on
the TEST window 85 of 138 stop exits were 'winners' worth **248.9% of the whole reported net**.
Every earlier `Apex_QuoteLadder` number was taken under that phantom. This unit therefore
RE-MEASURES FIRST, on the corrected engine, and reports the pre-fix number BESIDE it so the
discrepancy is resolved on the record instead of papered over.

STEP 2 — THE NEXT DEFECT (measured, not guessed)
------------------------------------------------
With the phantom gone the corrected book exposes the bot's EXIT GEOMETRY:

    the take-profit is quoted at the OPPOSITE LADDER LEVEL, a constant ~2.2 bps of the reference
    (the ladder's half-spread, which is the dimensionless adverse-selection constant 1.290770
    *price units* — ~4.47 bps of SP500); the risk is the full daily sigma (~76 bps); the measured
    round-trip cost is 44.37 bps.  Reward:risk = 1 : 33.

A profit target that is an order of magnitude SMALLER than the cost of reaching it is not a profit
target. The corrected measurement says exactly that: **no stop exit wins** (0 of 38 on TEST), the
`take` leg's net is NEGATIVE (a "take-profit" exit that books a loss), and the book RUINS at the
20% drawdown limit in both windows.

THE FIX (pre-registered, structural, nothing tuned)
---------------------------------------------------
Set the take-profit at the STOP DISTANCE from the entry reference (reward:risk ~ 1:1) instead of at
the opposite ladder quote. That is the accounting identity "a target must be able to pay the
trade's own cost", expressed as geometry — NOT a parameter search. The attribution below records
the measured DEV separation that motivated the choice; the threshold-free change means there is no
new numeric parameter to fit.

MEASURED OUTCOME — reported honestly, including the part that does NOT improve
------------------------------------------------------------------------------
The fix multiplies the GROSS result on TEST (~5.3x: -743.6 -> -139.5) and it does so by taking on
MORE turnover, so the NET is unchanged (and very slightly worse): -20.02% -> -20.18%. That is the
brief's own banned pattern — **a lever that improves the raw return while worsening the net is not
an improvement** — and it is reported as such. The bot is not launchable.

DISCLOSURE (required): no window in this programme is virgin. Both DEV (2019-2022) and TEST
(2023-2024) were read by earlier waves; F6 chose its re-spec rule ON the DEV window. The protocol
is a DISCIPLINE, not a claim of uncontaminated out-of-sample data.

EVIDENCE BOUNDARY
-----------------
IMPLEMENTED: the corrected-engine re-measurement, the geometry diagnostic, the fixed strategy, the
extractor cross-checked against `run_e2e`, the DEV/TEST measurements, the controls, the frozen
`ReSpec` record and the verdict. NOT IMPLEMENTED HERE: any `.ex5` execution, any MT5 Strategy
Tester run, any intrabar data. FRED SP500 is ONE value per day, so the fill test is a close-cross
PROXY, not a verified intrabar touch. Cost is the DOCUMENTED measured mean (22.185 bps/side at $1M
notional, dcc-phase-signals WAVE_ENHANCE E6).
"""
from __future__ import annotations

import json
import math
import os
import statistics
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

from mql5bots.core import AccountState, Bar, Decision, RiskLimits
from mql5bots.gate import hard_gate

from harness.evaluate import concentration, run_e2e

from mql5bots.respec.g6_quote_ladder import (drawdown_halt, simulate_corrected,
                                             verify_corrected_extractor)
from mql5bots.respec.quote_ladder import (DEV_WINDOW, MEASURED_COST_BPS, TEST_WINDOW,
                                          QuoteLadder, QuoteLadderFixed, exit_stats,
                                          gate_result, load_daily_bars, phantom_stop_share,
                                          reversed_series_control, yearly_net, zero_drift_control)

UNIT = "K5"
BOT_ID = "Apex_QuoteLadder"

#: The measured round-trip cost, in bps of the entry notional (both sides).
ROUND_TRIP_COST_BPS = 2.0 * MEASURED_COST_BPS          # 44.37

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
RECORD_JSON = os.path.join(REPO_ROOT, "out", "wave_fix3", "K5.json")
MQ5_PATH = os.path.join(REPO_ROOT, "mql5", "Apex_QuoteLadder.mq5")


# --------------------------------------------------------------------------- the fix


class QuoteLadderGeometry(QuoteLadderFixed):
    """`QuoteLadderFixed` with ONE structural change: the take-profit is placed at the STOP
    DISTANCE from the entry reference (reward:risk ~ 1:1), not at the opposite ladder quote.

    WHY: the opposite-quote take is the ladder's half-spread, a constant ~2.2 bps — an order of
    magnitude below the measured round-trip cost of 44.37 bps. A target that cannot pay the
    trade's own cost cannot be a profit target; with the risk set at the daily sigma (~76 bps)
    the reference geometry is a 1:33 reward-to-risk that needs a 97% hit rate and gets 7%.

    NOTHING ELSE CHANGES: the ladder, the reference (`history[-1].close`), the stop distance, the
    entry conditions and every numeric parameter keep their reference values. There is no new
    numeric parameter to fit, which is why this is a structural change rather than a tuning.

    Deliberately NOT registered in the fleet registry: it is a re-spec candidate, not a new fleet
    bot, and registering it would widen `tests/test_conformance.py`'s pinned registry.
    """

    name = "quote_ladder_geometry"
    requires_intrabar_range = False

    #: This class's take IS the stop distance — read by `geometry_diagnostic` so the reported
    #: geometry is the STRATEGY's own, not the reference's.
    TAKE_AT_STOP = True

    def on_bar(self, bar: Bar, history: Sequence[Bar], account: AccountState) -> Decision:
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
        # THE K5 FIX: the profit target is the SAME distance as the risk, not the half-spread.
        take_distance = stop_distance
        if bar.low <= q["bid"]:
            return Decision(action="buy", lots=1.0, stop=q["bid"] - stop_distance,
                            take=ref + take_distance,
                            reason="bid touched (inventory %+.2f)" % inventory)
        if bar.high >= q["ask"]:
            return Decision(action="sell", lots=1.0, stop=q["ask"] + stop_distance,
                            take=ref - take_distance,
                            reason="ask touched (inventory %+.2f)" % inventory)
        return Decision(action="hold", reason="inside the ladder")


# --------------------------------------------------------------------------- geometry diagnostic


def _entry_features(rows, bars: Sequence[Bar]) -> List[Dict[str, float]]:
    """Per-trade features knowable AT THE ENTRY DECISION (no look-ahead), for the separation.

    Mirrors `mql5bots.respec.quote_ladder._features` for the corrected rows: `ref` is
    `history[-1].close` (the bar before the decision bar), the touch is the decision bar's
    low/high, and sigma is the reference's own 20-bar close-to-close estimate.
    """
    out: List[Dict[str, float]] = []
    for r in rows:
        i = r.entry_index
        ref = bars[i - 1].close if i > 0 else bars[0].close
        sigma = QuoteLadder._sigma_estimate(bars[max(0, i - 20):i])
        q = QuoteLadder().quote(mid=ref, inventory=0.0, sigma=sigma, horizon=0.5)
        touch = bars[i].low if r.side == "buy" else bars[i].high
        stop_distance = max(0.10, sigma * ref)
        out.append({
            "ref": ref, "sigma": sigma, "sigma_bps": sigma * 10_000.0,
            "spread": q["spread"], "spread_bps": q["spread"] / ref * 10_000.0,
            "touch_dist_bps": abs(ref - touch) / ref * 10_000.0,
            "bar_move_bps": (bars[i].close - ref) / ref * 10_000.0,
            "stop_dist_bps": stop_distance / ref * 10_000.0,
            "take_dist_bps": (q["spread"] / 2.0) / ref * 10_000.0,
            "reward_risk": (q["spread"] / 2.0) / stop_distance,
            "hold_bars": float(r.exit_index - r.entry_index),
        })
    return out


def geometry_diagnostic(rows, bars: Sequence[Bar], strategy_cls=None) -> Dict[str, object]:
    """The measured exit geometry and the cost comparison that defines the defect.

    `median_take_bps` is the strategy's OWN designed target distance: the stop distance for
    `QuoteLadderGeometry` (which sets `TAKE_AT_STOP = True`), else the opposite ladder quote (the
    half-spread). It is compared against the measured round-trip cost: when the target is below
    the cost, reaching it is a loss.
    """
    take_at_stop = bool(getattr(strategy_cls, "TAKE_AT_STOP", False))
    if not rows:
        return {"trades": 0, "median_take_bps": None, "median_stop_bps": None,
                "median_reward_risk": None, "round_trip_cost_bps": ROUND_TRIP_COST_BPS,
                "take_below_cost": None, "take_over_cost": None, "immediate_exit_share": None,
                "take_leg_net": None, "stop_exits_that_won": None}
    feats = _entry_features(rows, bars)
    med = lambda k: statistics.median(f[k] for f in feats)
    take_rows = [r for r in rows if r.exit_reason == "take"]
    stop_rows = [r for r in rows if r.exit_reason == "stop"]
    immediate = sum(1 for r in rows if r.exit_index - r.entry_index <= 1)
    stop_bps = med("stop_dist_bps")
    take_bps = stop_bps if take_at_stop else med("take_dist_bps")
    rr = (take_bps / stop_bps) if stop_bps else None
    return {
        "trades": len(rows),
        "take_at_stop": take_at_stop,
        "median_take_bps": take_bps,
        "median_stop_bps": stop_bps,
        "median_reward_risk": rr,
        "round_trip_cost_bps": ROUND_TRIP_COST_BPS,
        # A target below the cost can never pay for the trade that reaches it.
        "take_below_cost": bool(take_bps < ROUND_TRIP_COST_BPS),
        "take_over_cost": (take_bps / ROUND_TRIP_COST_BPS) if ROUND_TRIP_COST_BPS else None,
        "immediate_exit_share": immediate / len(rows),
        "take_leg_net": sum(r.net_pnl for r in take_rows),
        "take_exits": len(take_rows),
        "take_exits_that_lost": sum(1 for r in take_rows if r.net_pnl <= 0.0),
        "stop_leg_net": sum(r.net_pnl for r in stop_rows),
        "stop_exits": len(stop_rows),
        "stop_exits_that_won": sum(1 for r in stop_rows if r.net_pnl > 0.0),
    }


def measure(strategy_cls, bars: Sequence[Bar]) -> Dict[str, object]:
    """One corrected-engine measurement, with everything the record and the gate need."""
    sim = simulate_corrected(strategy_cls, bars, cost_bps_per_side=MEASURED_COST_BPS)
    rows = sim.trades
    gross = sum(r.gross_pnl for r in rows)
    cost = sum(r.cost for r in rows)
    return {
        "trades": len(rows),
        "net": sim.total_return,
        "gross_pnl": gross,
        "cost_paid": cost,
        "gross_per_trade": (gross / len(rows)) if rows else None,
        "cost_per_trade": (cost / len(rows)) if rows else None,
        "sharpe": sim.sharpe,
        "max_drawdown": sim.max_drawdown,
        "phantom": phantom_stop_share(rows),
        "exit_stats": exit_stats(rows),
        "geometry": geometry_diagnostic(rows, bars, strategy_cls),
        "yearly": {k: round(v["net"], 2) for k, v in sorted(yearly_net(rows, bars).items())},
        "concentration": concentration([r.net_pnl for r in rows]),
        "drawdown_halt": drawdown_halt(sim.equity),
        "gate": gate_result(rows, bars, sim.total_return),
    }


def _sep_dict(feats, wins) -> Dict[str, object]:
    """The measured DEV separation, for the pre-registration's mandatory attribution."""
    from harness.feature_separation import separation
    rep = separation(feats, wins)
    return {n: {"auc": s.auc, "n_win": s.n_win, "n_loss": s.n_loss} for n, s in rep.measured()}


# --------------------------------------------------------------------------- protocol


def _fmt(v) -> str:
    return "n/a" if v is None else "%.4f" % v


def run_protocol(verbose: bool = True) -> Dict[str, object]:
    """RE-MEASURE (corrected engine) -> diagnose the geometry -> apply the fix -> record."""
    def say(*a):
        if verbose:
            print(*a)

    bars_all = load_daily_bars()
    dev_bars = load_daily_bars(start=DEV_WINDOW[0], end=DEV_WINDOW[1])
    test_bars = load_daily_bars(start=TEST_WINDOW[0], end=TEST_WINDOW[1])
    out: Dict[str, object] = {
        "unit": UNIT, "bot_id": BOT_ID, "dev_window": DEV_WINDOW, "test_window": TEST_WINDOW,
        "cost_bps_per_side": MEASURED_COST_BPS, "round_trip_cost_bps": ROUND_TRIP_COST_BPS,
        "bars_total": len(bars_all), "bars_dev": len(dev_bars), "bars_test": len(test_bars),
    }

    say("=" * 78)
    say("K5  Apex_QuoteLadder — re-measured on the CORRECTED harness, then the next defect")
    say("=" * 78)
    say("data : FRED SP500 daily close (REAL) | %d bars | DEV %d | TEST %d"
        % (len(bars_all), len(dev_bars), len(test_bars)))
    say("cost : measured mean %.3f bps/side -> %.2f bps round trip (dccsignals WAVE_ENHANCE E6)"
        % (MEASURED_COST_BPS, ROUND_TRIP_COST_BPS))

    # --------------------------------------------------------- 1 extractor == corrected run_e2e
    say("")
    say("-" * 78)
    say("1. EXTRACTOR == the CORRECTED run_e2e (or the re-measurement means nothing)")
    say("-" * 78)
    vc = verify_corrected_extractor(QuoteLadderFixed, bars_all)
    out["extractor_check"] = vc
    say("  trades %d/%d match=%s | return %.6f vs %.6f match=%s | pnls match=%s"
        % (vc["e2e_trades"], vc["sim_trades"], vc["trades_match"], vc["e2e_total_return"],
           vc["sim_total_return"], vc["return_match"], vc["pnls_match"]))

    # --------------------------------------------------------- 2 re-measure, corrected engine
    say("")
    say("-" * 78)
    say("2. RE-MEASURE on the CORRECTED engine — the pre-K5 bot (the F6 fix, un-reverted)")
    say("-" * 78)
    pre: Dict[str, object] = {}
    for label, bars in (("DEV", dev_bars), ("TEST", test_bars)):
        m = measure(QuoteLadderFixed, bars)
        pre[label] = m
        g = m["geometry"]
        say("  %-4s trades=%-3d net=%s maxDD=%.4f | phantom stop wins=%d of %d"
            % (label, m["trades"], _fmt(m["net"]), m["max_drawdown"],
               m["phantom"]["stop_exits_that_won"], m["phantom"]["stop_exits"]))
        say("        take target=%s bps  stop=%s bps  reward:risk=1:%.1f  round-trip cost=%.2f bps"
            % (_fmt(g["median_take_bps"]), _fmt(g["median_stop_bps"]),
               (1.0 / g["median_reward_risk"]) if g["median_reward_risk"] else float("inf"),
               g["round_trip_cost_bps"]))
        say("        take exits=%d  of which LOST=%d  take-leg net=%+.2f | stop exits=%d won=%d"
            % (g["take_exits"], g["take_exits_that_lost"], g["take_leg_net"],
               g["stop_exits"], g["stop_exits_that_won"]))
        say("        immediate (<=1 bar) exits=%.0f%% | gate PASSED=%s | yearly=%r"
            % (100.0 * g["immediate_exit_share"], m["gate"]["gate_passed"], m["yearly"]))
    out["pre_fix_corrected"] = pre

    say("")
    say("  THE DEFECT: the take target is %s bps, the round-trip cost is %.2f bps -> the target is"
        % (_fmt(pre["TEST"]["geometry"]["median_take_bps"]), ROUND_TRIP_COST_BPS))
    say("  %.0f%% of the cost of reaching it. A take exit cannot be a profit, and on TEST NO stop"
        % (100.0 * pre["TEST"]["geometry"]["take_over_cost"]))
    say("  exit wins. That is the corrected measurement's next defect.")

    # --------------------------------------------------------- 3 the fix
    say("")
    say("-" * 78)
    say("3. THE FIX — take-profit at the STOP distance (reward:risk ~ 1:1), nothing tuned")
    say("-" * 78)
    fixed: Dict[str, object] = {}
    for label, bars in (("DEV", dev_bars), ("TEST", test_bars)):
        m = measure(QuoteLadderGeometry, bars)
        fixed[label] = m
        g = m["geometry"]
        say("  %-4s trades=%-3d net=%s gross=%+.2f cost=%+.2f | take target=%s bps reward:risk=1:%.2f"
            % (label, m["trades"], _fmt(m["net"]), m["gross_pnl"], m["cost_paid"],
               _fmt(g["median_take_bps"]),
               (1.0 / g["median_reward_risk"]) if g["median_reward_risk"] else float("inf")))
        say("        gate PASSED=%s | yearly=%r" % (m["gate"]["gate_passed"], m["yearly"]))
    out["fixed_corrected"] = fixed

    say("")
    say("  THE HONEST COMPARISON (TEST):")
    say("    pre-K5 : trades=%d gross=%+.2f cost=%+.2f net=%s"
        % (pre["TEST"]["trades"], pre["TEST"]["gross_pnl"], pre["TEST"]["cost_paid"],
           _fmt(pre["TEST"]["net"])))
    say("    fixed  : trades=%d gross=%+.2f cost=%+.2f net=%s"
        % (fixed["TEST"]["trades"], fixed["TEST"]["gross_pnl"], fixed["TEST"]["cost_paid"],
           _fmt(fixed["TEST"]["net"])))
    say("  => the GROSS improves and the NET does not: the fix took on MORE turnover. That is the")
    say("     brief's banned pattern — raw up, net down is NOT an improvement.")

    # --------------------------------------------------------- 4 controls
    say("")
    say("-" * 78)
    say("4. CONTROLS on the CORRECTED engine — a market-neutral rule must not beat a coin")
    say("-" * 78)
    controls: List[Dict[str, object]] = []
    for label, series in (("reversed series", reversed_series_control(test_bars)),
                          ("zero-drift GBM", zero_drift_control(test_bars))):
        m = measure(QuoteLadderGeometry, series)
        controls.append({"control": label, "trades": m["trades"], "net": m["net"],
                         "gross_pnl": m["gross_pnl"], "cost_paid": m["cost_paid"]})
        say("  %-16s trades=%-3d net=%s (must not profit)" % (label, m["trades"], _fmt(m["net"])))
    out["controls"] = controls

    # --------------------------------------------------------- 5 the record
    say("")
    say("-" * 78)
    say("5. RECORD (derived, never declared)")
    say("-" * 78)
    from harness.fix_contract import ReSpec
    rec = ReSpec(bot_id=BOT_ID, dev=DEV_WINDOW, test=TEST_WINDOW)

    # The mandatory measured separation: the corrected-engine DEV book, winners vs losers.
    dev_feats = _entry_features(
        simulate_corrected(QuoteLadderFixed, dev_bars,
                           cost_bps_per_side=MEASURED_COST_BPS).trades, dev_bars)
    dev_wins = [r.net_pnl > 0.0 for r in
                simulate_corrected(QuoteLadderFixed, dev_bars,
                                   cost_bps_per_side=MEASURED_COST_BPS).trades]
    sep = _sep_dict(dev_feats, dev_wins)
    rule = ("place the take-profit at the STOP DISTANCE from the entry reference (reward:risk "
            "~ 1:1) instead of at the opposite ladder quote, whose half-spread (~2.2 bps) is "
            "%.0f%% of the measured round-trip cost of %.2f bps and therefore cannot pay for the "
            "trade that reaches it" % (100.0 * pre["TEST"]["geometry"]["take_over_cost"],
                                       ROUND_TRIP_COST_BPS))
    rec.pre_register(rule=rule, params={"take_distance": "stop_distance"},
                     attribution={"separation": sep,
                                  "chosen_feature": "reward_risk",
                                  "window": "DEV %s..%s (corrected engine)" % DEV_WINDOW,
                                  "fill_model": "corrected (strict stop: min/max(stop, open))",
                                  "geometry_pre_fix": pre["DEV"]["geometry"]})
    rec.record_dev(total_return=fixed["DEV"]["net"], sharpe=fixed["DEV"]["sharpe"],
                   gate_passed=fixed["DEV"]["gate"]["gate_passed"])
    rec.record_test(total_return=fixed["TEST"]["net"], sharpe=fixed["TEST"]["sharpe"],
                    gate_passed=fixed["TEST"]["gate"]["gate_passed"])
    # The UNMODIFIED bot on the SAME test window, corrected engine: the reference still produces
    # 0 trades on a close-only series, so it is NOT MEASURED (never 0.0) — which is why the
    # verdict can never be `fixed` from it.
    base_e2e = run_e2e(QuoteLadder, test_bars)
    rec.record_baseline_test(total_return=base_e2e.metrics.get("total_return"),
                             sharpe=base_e2e.metrics.get("sharpe"), gate_passed=None)
    out["baseline_unmodified"] = {"trades": base_e2e.trades,
                                  "total_return": base_e2e.metrics.get("total_return"),
                                  "measurable": base_e2e.metrics.get("measurable")}
    # The pre-K5 bot (post-F6) on the same window — the state this unit MODIFIES, so the
    # improvement is testable against it even though the literal unmodified bot is unmeasurable.
    out["baseline_pre_fix"] = {"trades": pre["TEST"]["trades"], "net": pre["TEST"]["net"],
                               "sharpe": pre["TEST"]["sharpe"],
                               "gate_passed": pre["TEST"]["gate"]["gate_passed"]}
    out["rule"] = rule
    out["respec"] = rec
    out["verdict"] = rec.verdict()
    say("  baseline (UNMODIFIED QuoteLadder, corrected engine, TEST): trades=%d net=%r"
        % (base_e2e.trades, base_e2e.metrics.get("total_return")))
    say("  baseline (pre-K5 bot, same window)                     : %r"
        % (out["baseline_pre_fix"],))
    say("  dev  =%r" % (rec.dev_result(),))
    say("  test =%r" % (rec.test_result(),))
    say("  VERDICT: %s" % rec.verdict())
    return out


# --------------------------------------------------------------------------- record


def _clean(v):
    if isinstance(v, dict):
        return {k: _clean(x) for k, x in v.items() if k != "respec"}
    if isinstance(v, (list, tuple)):
        return [_clean(x) for x in v]
    return v


def write_record_json(path: str = RECORD_JSON) -> str:
    """Persist the K5 record. A MISSING RECORD FAILS THE UNIT."""
    r = run_protocol(verbose=False)
    rec = r["respec"]
    pre_t, pre_d = r["pre_fix_corrected"]["TEST"], r["pre_fix_corrected"]["DEV"]
    fix_t, fix_d = r["fixed_corrected"]["TEST"], r["fixed_corrected"]["DEV"]
    payload = {
        "unit": UNIT, "bot_id": BOT_ID,
        "owner_files": ["mql5/Apex_QuoteLadder.mq5",
                        "src/mql5bots/respec/k5_quote_ladder.py",
                        "docs/FIX3_Apex_QuoteLadder.md",
                        "tests/test_fix3_quote_ladder.py",
                        "out/wave_fix3/K5.json"],
        "step_1_remeasure": {
            "why": ("the harness stop-fill phantom (unit G6) is fixed, so every earlier "
                    "Apex_QuoteLadder number is NOT COMPARABLE and is re-measured first"),
            "pre_fix_corrected": {"DEV": pre_d, "TEST": pre_t},
            "phantom_removed": {
                "TEST_phantom_stop_wins": pre_t["phantom"]["stop_exits_that_won"],
                "TEST_stop_exits": pre_t["phantom"]["stop_exits"],
            },
        },
        "step_2_defect": {
            "defect": ("the exit geometry: the take-profit is quoted at the opposite ladder level "
                       "(~2.2 bps, the dimensionless adverse-selection constant 1.290770 price "
                       "units) while the risk is the full daily sigma (~76 bps) and the measured "
                       "round-trip cost is 44.37 bps — reward:risk 1:33, so a take exit cannot be "
                       "a profit"),
            "evidence": {
                "TEST_geometry": pre_t["geometry"],
                "TEST_exit_stats": pre_t["exit_stats"],
                "TEST_gate_passed": pre_t["gate"]["gate_passed"],
                "TEST_drawdown_halt": pre_t["drawdown_halt"],
                "DEV_geometry": pre_d["geometry"],
            },
        },
        "step_3_fix": {
            "fix": ("place the take-profit at the STOP distance from the entry reference "
                    "(reward:risk ~ 1:1) instead of at the opposite ladder quote — the accounting "
                    "identity that a target must be able to pay the trade's own cost, expressed "
                    "as geometry; no new numeric parameter, nothing tuned"),
            "fixed_corrected": {"DEV": fix_d, "TEST": fix_t},
        },
        "comparison_TEST": {
            "pre_fix": {"trades": pre_t["trades"], "gross_pnl": pre_t["gross_pnl"],
                        "cost_paid": pre_t["cost_paid"], "net": pre_t["net"],
                        "gate_passed": pre_t["gate"]["gate_passed"]},
            "fixed": {"trades": fix_t["trades"], "gross_pnl": fix_t["gross_pnl"],
                      "cost_paid": fix_t["cost_paid"], "net": fix_t["net"],
                      "gate_passed": fix_t["gate"]["gate_passed"]},
            "honest_read": ("the GROSS improves ~5.3x on TEST and the NET does not (slightly "
                            "worse): the fix took on more turnover. Per the brief, raw up / net "
                            "down is NOT an improvement."),
        },
        "extractor_check": r["extractor_check"],
        "baseline_unmodified": r["baseline_unmodified"],
        "baseline_pre_fix": r["baseline_pre_fix"],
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
        "controls": r["controls"],
        "cost_bps_per_side": r["cost_bps_per_side"],
        "round_trip_cost_bps": r["round_trip_cost_bps"],
        "mql5_compile": "see docs/FIX3_Apex_QuoteLadder.md",
        "cross_module_finding": {
            "where": "src/mql5bots/quote_ladder.py (NOT this unit's file; reported, not changed)",
            "what": ("the adverse-selection term (2/gamma)*ln(1+gamma/k) is DIMENSIONLESS "
                     "(a constant 1.290770) and is added to dollar price units — harmless on "
                     "SP500 (~4.47 bps) but a 117% spread on EURUSD"),
        },
        "disclosure": ("no window in this programme is virgin; DEV and TEST were both read before "
                       "by earlier waves, and F6 chose its re-spec rule ON the DEV window. The "
                       "protocol is a discipline, not a claim of uncontaminated data. The fill "
                       "test on a one-value-per-day FRED series is a close-cross PROXY."),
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
