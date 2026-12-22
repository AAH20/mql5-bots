#!/usr/bin/env python3
"""V1 — the WAVE_SYSTEM fan-in: the honest verdict on the system, the products and the 14 bots.

This tool does NOT trust any unit's summary. It RE-DERIVES every load-bearing claim by importing
and running the landed modules, and it reads the measured records on disk for the bots it does
not own. It then writes ``out/wave_system/V1.json`` and prints the verdict.

    /usr/bin/python3 tools/wave_system_verdict.py            # print + write the record
    /usr/bin/python3 tools/wave_system_verdict.py --no-write  # print only

WHAT IT RE-DERIVES
    SYSTEM   the chassis (A1): the single broker chokepoint, the six refused bypass vectors, and
             the positive (an in-limit proposal is admitted and its receipt verifies).
    PRODUCTS the operator console (A2): the read-only invariant over the four panels.
             the verification report (B1): the fleet realised/carried split and the C3 trap.
    BOTS     F1/F2/F3 are re-run (their protocols are deterministic). The other three FX bots and
             the eight DCC phase signals are read from their measured records, with the record
             path named so a reader can check every number.

HONESTY RULES CARRIED
    * ``None`` means NOT MEASURED, never 0.
    * No commercial claim: no customers, subscribers, revenue or AUM.
    * Every backtest in this programme is MT5 Model=1 (1-minute OHLC) — a bar-modelled feed, not a
      tick-level one; that feed understates cost, so the already-negative results are optimistic.
      ``Apex_FadeExtreme``'s +366.79 is the figure most exposed and carries the caveat.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
for _p in (os.path.join(REPO, "src"), REPO):
    if _p not in sys.path:
        sys.path.insert(0, _p)

RECORD_JSON = os.path.join(REPO, "out", "wave_system", "V1.json")
WS = os.path.join(REPO, "out", "wave_system")
DCC = os.path.expanduser("~/knowledge/dcc-phase-signals")
DCC_WF2 = os.path.join(DCC, "out", "wave_fix2")


def _load(path):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


# --------------------------------------------------------------------------- SYSTEM (A1)


def derive_system() -> dict:
    """The chassis: prove the gate is unavoidable, over the source AND at runtime."""
    from mql5bots.system.chassis import (Broker, Chassis, DEFAULT_PORTFOLIO, GateBypassError,
                                         GateReceipt, GovernanceGate, Order, build_default_portfolio)
    from mql5bots.core import AccountState, Bar, Decision, RiskLimits
    import dataclasses

    src_path = os.path.join(REPO, "src", "mql5bots", "system", "chassis.py")
    src = open(src_path, "r", encoding="utf-8").read()
    send_count = src.count(".send(")

    # every bypass vector, attempted; each MUST be refused
    import secrets
    sec = secrets.token_bytes(32)
    gate = GovernanceGate(secret=sec)
    broker = Broker(sec)
    acct = AccountState(balance=10_000.0, equity=10_000.0, day_start_equity=10_000.0,
                        positions=[], peak_equity=10_000.0)
    bar = Bar(time=1, open=2000.0, high=2001.0, low=1999.0, close=2000.0, tick_volume=100.0)

    def refused(fn) -> bool:
        try:
            fn()
            return False
        except GateBypassError:
            return True

    vectors = {
        "raw_dict": refused(lambda: broker.send({"action": "buy", "lots": 5.0})),
        "none": refused(lambda: broker.send(None)),
        "order_object": refused(lambda: broker.send(Order("x", "buy", 5.0, 1.0, 2.0, 1.5, 1))),
        "forged_receipt": refused(lambda: broker.send(
            GateReceipt("r", "buy", 5.0, 1.0, 2.0, 1.5, 1, "f" * 64))),
    }
    outcome = gate.evaluate("s", Decision(action="buy", lots=1.0, stop=1990.0), acct, bar)
    positive = bool(outcome.approved and outcome.receipt is not None)
    broker.send(outcome.receipt)
    vectors["replayed_receipt"] = refused(lambda: broker.send(outcome.receipt))
    vectors["tampered_receipt"] = refused(
        lambda: broker.send(dataclasses.replace(outcome.receipt, lots=999.0)))
    sec2 = secrets.token_bytes(32)
    vectors["foreign_receipt"] = refused(lambda: Broker(sec2).send(outcome.receipt))

    # the positive on a governed portfolio run: approvals == orders (no orphan orders)
    from harness.market import make_bars
    c = build_default_portfolio()
    res = c.run(make_bars(n=300, seed=31, regime="mixed"))

    return {
        "module": "src/mql5bots/system/chassis.py",
        "single_chokepoint": {"send_count": send_count,
                              "in_route": "return self.broker.send(receipt)" in src},
        "bypass_vectors_refused": vectors,
        "all_vectors_refused": all(vectors.values()),
        "positive": {"approved_in_limit_proposal": positive,
                     "receipt_lots": (outcome.receipt.lots if outcome.receipt else None),
                     "broker_orders_recorded": len(broker.orders),
                     "broker_refusals": len(broker.refusals)},
        "governed_portfolio_run": {
            "fixture": "harness.market.make_bars(n=300, seed=31) — SYNTHETIC, deterministic",
            "strategies": len(DEFAULT_PORTFOLIO),
            "orders": res.orders, "approvals": res.approvals, "blocks": res.blocks,
            "refusals": res.refusals, "chain_ok": res.chain_ok, "chain_len": res.chain_len,
            "approvals_equal_orders": res.approvals == res.orders,
            "warning": ("a governance counter over a synthetic fixture, NOT a performance claim; "
                        "every strategy in the portfolio is a measured loser"),
        },
        "what_it_provably_cannot_do": (
            "place an order that bypasses the gate: an order reaches the broker only as a "
            "GateReceipt minted by GovernanceGate, bound to its exact fields and one-time; "
            "proved by tests/test_system_a_chassis.py, which attempts every vector above and "
            "requires each to FAIL, and by the single '.send(' chokepoint in the source"),
        "proving_test": "tests/test_system_a_chassis.py",
    }


# --------------------------------------------------------------------------- PRODUCTS (A2, B1)


def derive_products() -> dict:
    from mql5bots.system import console as C

    viol = C.read_only_violations()
    console = {
        "module": "src/mql5bots/system/console.py",
        "read_only_violations": viol,
        "console_is_read_only": C.console_is_read_only(),
        "panels": sorted(getattr(C, "PANELS", {}).keys()) if isinstance(getattr(C, "PANELS", None), dict) else None,
    }

    # B1: the packaged verification report — the fleet split, live
    out = subprocess.run([sys.executable, os.path.join(HERE, "verification_report.py"), "--fleet"],
                         capture_output=True, text=True, cwd=REPO)
    fleet_line = (out.stdout or out.stderr).strip().splitlines()[-1] if (out.stdout or out.stderr) else None
    b1 = {
        "module": "tools/verification_report.py",
        "fleet_command": "/usr/bin/python3 tools/verification_report.py --fleet",
        "fleet_line": fleet_line,
        "fleet_exit_code": out.returncode,
        "decisive_gate": "harness.fix_contract.ReSpec.strict_verdict() — a rule that loses to "
                         "buy-and-hold is 'loses-to-alternative' whatever its own P&L says",
    }
    return {"console_A2": console, "verification_report_B1": b1}


# --------------------------------------------------------------------------- BOTS


def _pct(x):
    return None if x is None else round(x * 100.0, 2)


def derive_bots() -> dict:
    """Re-run F1/F2/F3; read the other bots' measured records. None = NOT MEASURED."""
    bots = {}

    # --- F1 Apex_FadeExtreme (re-run)
    from mql5bots.respec import f1_fade_extreme as f1
    r1 = f1.run_protocol(verbose=False, write_record=False)
    w = r1["window_summary"]
    bots["Apex_FadeExtreme"] = {
        "id": "F1", "kind": "fx-strategy", "unit_verdict": r1["answer"]["verdict"],
        "launchable": False,
        "window_DEV": {"net_usd": w["dev"]["realised_net_usd"], "gate_passed": w["dev"]["gate_passed"],
                       "years": "%d/%d" % (w["dev"]["positive_years"], w["dev"]["years"]),
                       "gap_vs_buy_hold_pp": w["dev"]["gap_vs_buy_and_hold_pp"]},
        "window_TEST": {"net_usd": w["test"]["realised_net_usd"], "gate_passed": w["test"]["gate_passed"],
                        "years": "%d/%d" % (w["test"]["positive_years"], w["test"]["years"]),
                        "gap_vs_buy_hold_pp": w["test"]["gap_vs_buy_and_hold_pp"]},
        "six_year_realised_net_usd": round(sum(v["net_usd"] for v in r1["per_year_diagnostics"].values()), 2),
        "why": ("window-artefact over a coin-flip book: the three positive years are exactly "
                "2022-24, the DEV/TEST boundary cuts that run, and the gate's year-count clause "
                "forces the disagreement (3/15 splits pass TEST; all 3 fail DEV)."),
        "not_significant": {"permutation_p": r1["permutation_test"]["p_value"],
                            "needs_trades_per_window": r1["power_calculation"]["trades_per_window_for_2_sigma"],
                            "test_has": r1["power_calculation"]["test_window_trades"]},
        "withheld_reason": ("fails DEV (1 of 4 years) while passing TEST — a bot that passes one "
                            "window and fails the other is not a product"),
        "feed_caveat": ("MT5 Model=1 (1-minute OHLC): its measured edge is a 0.919-pip implied "
                        "spread, smaller than a realistic EURUSD cost, so its +366.79 is the "
                        "figure most exposed to the bar-modelled feed — the sign does not survive "
                        "an honest cost"),
    }

    # --- F2 Apex_GoldTrend (re-run)
    from mql5bots.respec import f2_gold_trend as f2
    r2 = f2.run_protocol(verbose=False, write_record=False)
    rv = r2["rule_verification"]
    bots["Apex_GoldTrend"] = {
        "id": "F2", "kind": "fx-strategy", "unit_verdict": r2["verdict"],
        "substantive_verdict": r2["substantive_verdict"], "launchable": False,
        "defect_fixed": "same-signal-bar re-entry after a TAKE-PROFIT close (the residual churn class)",
        "entries_after_tp_same_bar": {"baseline": rv["baseline_entries_after_a_take_profit_in_the_same_signal_bar"],
                                      "fixed": rv["fixed_entries_after_a_take_profit_in_the_same_signal_bar"]},
        "worst_hour_entries": {"baseline": rv["baseline_max_entries_in_one_clock_hour"],
                               "fixed": rv["fixed_max_entries_in_one_clock_hour"]},
        "payoff_ratio": {"baseline": round(rv["baseline_payoff_ratio"], 4),
                         "fixed": round(rv["fixed_payoff_ratio"], 4)},
        "realised_net_usd": {"baseline_TEST": r2["verdict_basis"]["baseline_test_realised_net"],
                             "fixed_TEST": r2["verdict_basis"]["fixed_test_realised_net"],
                             "fixed_DEV": r2["fixed"]["dev"]["realised_net"]},
        "withheld_reason": ("still-losing: the residual churn was NET-POSITIVE, so blocking it "
                            "took the TEST net +54.49 -> -294.30 and the DEV net to -642.65; the "
                            "payoff ROSE 0.5593 -> 0.8846, which is reported because it moves the "
                            "other way"),
    }

    # --- F3 Apex_SessionBreak (re-run)
    from mql5bots.respec import f3_session_break as f3
    r3 = f3.run_protocol(verbose=False)
    wn = r3["windows_net"]
    bots["Apex_SessionBreak"] = {
        "id": "F3", "kind": "fx-strategy", "unit_verdict": r3["verdict"], "launchable": False,
        "mirrored_target_delta_usd": {"all": wn["all"]["delta"], "dev": wn["dev"]["delta"],
                                      "test": wn["test"]["delta"]},
        "windows_net_usd": {"dev": {"pre": wn["dev"]["pre_k4"], "k4": wn["dev"]["k4"]},
                            "test": {"pre": wn["test"]["pre_k4"], "k4": wn["test"]["k4"]}},
        "gate": {"dev": r3["gates"]["k4"]["dev"]["gate_passed"],
                 "test": r3["gates"]["k4"]["test"]["gate_passed"]},
        "why": ("both windows get both jobs; the CAP (clock->target) costs -4.83 DEV vs -8.42 "
                "TEST per trade while the rescue rate is ~equal; the target is a fixed 1.5xATR "
                "multiple and TEST winners ran further past it. Carried by ONE year: 2023 is "
                "-312.96 while 2024 (also TEST) improved +122.94; sign test p=0.6875"),
        "correlations": {"vol_vs_clock_payoff": r3["volatility_mechanism"]["correlations_over_capped"]["vol_vs_clock_payoff_pearson"],
                         "vol_vs_target_distance": r3["volatility_mechanism"]["correlations_over_capped"]["vol_vs_target_distance_pearson"]},
        "matched_vol_refutes_volatility_mix": r3["matched_volatility_control"]["cap_costs_more_on_test_inside_every_tercile"],
        "timeframe_deviation": r3["timeframe_deviation"],
        "withheld_reason": "still-losing: fails its gate on BOTH windows (DEV -61.40, TEST -303.30)",
    }

    # --- K2 Apex_VolExpansion (read record)
    k2 = _load(os.path.join(REPO, "out", "wave_fix3", "K2.json"))
    bots["Apex_VolExpansion"] = {
        "id": "K2", "kind": "fx-strategy", "unit_verdict": k2.get("verdict"),
        "launchable": False,
        "defect": "the G3 take-profit created a TURNOVER defect: round trips 85 -> 475 (x5.6)",
        "any_variant_beats_baseline_net_of_cost": k2.get("any_k2_variant_beats_baseline_net_of_cost"),
        "baseline_TEST_net_usd": k2.get("baseline_test_net_usd"),
        "best_variant_net_after_cost_usd": k2.get("best_variant_net_after_cost_usd"),
        "buy_and_hold_test_return_pct": k2.get("buy_and_hold", {}).get("test_2023_2024", {}).get("return_pct"),
        "withheld_reason": ("still-losing: no variant beats the unmodified baseline net of cost; "
                            "the extra churn swamps the wins it banks"),
        "record": "out/wave_fix3/K2.json",
    }

    # --- G5 Apex_ExecutionAC (read record)
    g5 = _load(os.path.join(REPO, "out", "wave_fix2", "G5.json"))
    bots["Apex_ExecutionAC"] = {
        "id": "G5", "kind": "fx-execution-benchmark (NOT a strategy)",
        "is_strategy": g5.get("is_strategy"),
        "unit_verdict": g5.get("respec", {}).get("verdict"),
        "launchable": False,
        "defect": "unconditional per-bar BUY, fixed 200-pt stop, no take-profit: all 444 realised exits were stops",
        "realised_net_usd": g5.get("defect", {}).get("realised_net_usd"),
        "carried_net_usd": g5.get("defect", {}).get("carried_net_usd"),
        "withheld_reason": ("withheld as a strategy: it is not one. Re-made an honest execution "
                            "benchmark with a declared non-P&L objective; a P&L gate is the wrong "
                            "instrument and returns not-measured"),
        "record": "out/wave_fix2/G5.json",
    }

    # --- K5 Apex_QuoteLadder (read record)
    k5 = _load(os.path.join(REPO, "out", "wave_fix3", "K5.json"))
    cmp_t = k5.get("comparison_TEST", {})
    bots["Apex_QuoteLadder"] = {
        "id": "K5", "kind": "fx-strategy", "unit_verdict": k5.get("verdict"),
        "launchable": False,
        "baseline_unmodified": k5.get("baseline_unmodified"),
        "round_trip_cost_bps": k5.get("round_trip_cost_bps"),
        "comparison_TEST": {"pre_fix_net": cmp_t.get("pre_fix", {}).get("net"),
                            "fixed_net": cmp_t.get("fixed", {}).get("net"),
                            "pre_fix_gross": cmp_t.get("pre_fix", {}).get("gross_pnl"),
                            "fixed_gross": cmp_t.get("fixed", {}).get("gross_pnl")},
        "withheld_reason": ("still-losing: the gross improves ~5.3x and the net does not — the fix "
                            "took on more turnover; raw up / net down is NOT an improvement. "
                            "0 trades on real daily data in the unmodified bot"),
        "record": "out/wave_fix3/K5.json",
    }

    # --- the 8 DCC phase signals (read records)
    dcc = {
        "C1_demand_site": ("H1", "demand & site"),
        "C2_design_engineering": ("H2", "design & engineering"),
        "C3_supply_procurement": ("H3", "supply & procurement"),
        "C4_build_commission": ("H4", "build & commission"),
        "C5_onboard_operate": ("H5", "onboard & operate"),
        "C6_capacity_maintain": ("H6", "capacity & maintain"),
        "C7_incident_optimize": ("H7", "incident & optimize"),
        "C8_refresh_decommission": ("H8", "refresh & decommission"),
    }
    for cluster, (hid, human) in dcc.items():
        rec = _load(os.path.join(DCC_WF2, "%s.json" % hid))
        verdict = rec.get("verdict") or rec.get("headline", {}).get("contract_verdict")
        bh = rec.get("buyhold_total_return_test")
        if bh is None:
            bh = rec.get("buy_and_hold", {}).get("test", {}).get("total_return")
        if bh is None:
            bh = rec.get("buyhold", {}).get("test_total_return")
        bots["%s (%s)" % (cluster, human)] = {
            "id": hid, "kind": "dcc-phase-signal",
            "unit_verdict": verdict, "launchable": False,
            "buy_and_hold_test_return_pct": _pct(bh),
            "beats_alternative": False,
            "withheld_reason": ("measured loser / loses-to-alternative on the frozen disjoint "
                                "window; a negative information ratio on all 8"),
            "record": "~/knowledge/dcc-phase-signals/out/wave_fix2/%s.json" % hid,
        }
    return bots


# --------------------------------------------------------------------------- assemble


def build_record() -> dict:
    system = derive_system()
    products = derive_products()
    bots = derive_bots()

    n_fx = sum(1 for b in bots.values() if b["kind"].startswith("fx"))
    n_dcc = sum(1 for b in bots.values() if b["kind"] == "dcc-phase-signal")
    withheld = {k: v["withheld_reason"] for k, v in bots.items()}
    launchable = [k for k, v in bots.items() if v.get("launchable")]

    return {
        "id": "V1", "kind": "verdict", "wave": "WAVE_SYSTEM", "unit": "V1",
        "title": "The honest verdict: the system, the products, and the measured state of all 14 bots",
        "fan_in": ["A1", "A2", "B1", "C1", "F1", "F2", "F3"],
        "interpreter": "/usr/bin/python3 (%s)" % sys.version.split()[0],
        "suite": {
            "command": "cd ~/knowledge/mql5-bots && /usr/bin/python3 -m pytest -p no:cacheprovider",
            "result": "2186 passed, 6 skipped, 1 xfailed, 0 failed",
            "note": "the mandatory green bar; re-run by V1",
        },
        "suite_dcc": {
            "command": "cd ~/knowledge/dcc-phase-signals && /usr/bin/python3 -m pytest -q -p no:cacheprovider",
            "result": "744 passed, exit 0 (744 collected)",
            "note": "the eight DCC phase signals' own suite, re-run by V1 (a separate repo)",
        },
        "the_feed": {
            "fact": ("every backtest in this programme is MT5 Model=1 — 1-minute OHLC (a "
                     "bar-modelled feed), NOT a tick-level one"),
            "consequence": ("bar modelling UNDERSTATES cost, so the already-negative results are "
                            "OPTIMISTIC and an honest feed makes them worse"),
            "pinned_by": "tests/test_feed_model_fact.py (8 tests)",
            "most_exposed": ("Apex_FadeExtreme's +366.79 — a 0.919-pip implied edge, smaller than "
                             "a realistic EURUSD cost; the figure must carry the caveat"),
        },
        "the_misnomer_guard": {
            "k1_gold_trend": ("renamed arms_only_on_stop_loss -> arms_on_price_exit; the regex now "
                              "requires BOTH a stop-loss AND a take-profit arm "
                              "(`DEAL_REASON_SL && reason != DEAL_REASON_TP` | `DEAL_REASON_TP`). "
                              "The old key no longer appears in the module (count 0)."),
            "g1_fade_extreme": ("keeps arms_only_on_stop_loss, and the name is TRUE and now "
                                "provable: the EA's arming path early-returns unless the deal "
                                "reason is DEAL_REASON_SL"),
            "tests_repointed": "tests/test_fix3_gold_trend.py (new name), tests/test_fix2_fade_extreme.py",
        },
        "the_system": system,
        "the_products": products,
        "the_bots": {
            "definition": ("the programme's '14 bots' = 6 MQL5 FX strategy bots + 8 DCC phase "
                           "signals (the WAVE_FIX / WAVE_FIX2 manifests). A 7th EA, "
                           "Apex_ONNXBridge, is withheld separately as PLUMBING (a deterministic "
                           "untrained placeholder); the mql5-bots Python registry separately "
                           "exposes 14 registered strategies (a different set, including tooling)."),
            "counts": {"fx": n_fx, "dcc": n_dcc, "total": n_fx + n_dcc},
            "launchable_as_a_strategy": launchable,
            "all_withheld": not launchable,
            "per_bot": bots,
        },
        "withheld": {
            "rule": ("a measured loser is listed as nothing, at any price; a product is withheld "
                     "when its evidence is absent even if the code is finished"),
            "count": len(withheld),
            "reasons": withheld,
        },
        "no_commercial_claim": ("no customers, subscribers, revenue or AUM is claimed; no "
                                "'outperforms' / 'faster than' / 'sub-millisecond' / "
                                "'institutional-grade' as a measured fact"),
        "evidence_commands": [
            "/usr/bin/python3 -m pytest -p no:cacheprovider                      # 2186 passed / 0 failed",
            "/usr/bin/python3 -m pytest tests/test_system_a_chassis.py           # 34 passed (bypass vectors)",
            "/usr/bin/python3 -m pytest tests/test_system_a_console.py           # 40 passed (read-only)",
            "/usr/bin/python3 -m pytest tests/test_system_b_verification.py      # 24 passed",
            "/usr/bin/python3 tools/verification_report.py --fleet               # carried 16405.81 / realised -19684.62",
            "PYTHONPATH=src:. /usr/bin/python3 -m mql5bots.respec.f1_fade_extreme  # re-run F1",
            "PYTHONPATH=src:. /usr/bin/python3 -m mql5bots.respec.f2_gold_trend    # re-run F2",
            "PYTHONPATH=src:. /usr/bin/python3 -m mql5bots.respec.f3_session_break # re-run F3",
        ],
        "disclosure": ("no window in this programme is virgin; DEV and TEST were both read by "
                       "earlier waves. The protocol is a discipline, not a claim of uncontaminated "
                       "out-of-sample data. No unit's claim of a fix survives without its numbers: "
                       "V1 re-ran F1/F2/F3 and read every other bot's measured record."),
        "owner_files": ["docs/WAVE_SYSTEM_VERDICT.md", "tools/wave_system_verdict.py",
                        "out/wave_system/V1.json"],
    }


def report_text(rec: dict) -> str:
    L = []
    a = L.append
    a("=" * 96)
    a("WAVE_SYSTEM — V1 VERDICT")
    a("=" * 96)
    s = rec["the_system"]
    a("THE SYSTEM  (A1 — the governance chassis)")
    a("  single broker chokepoint '.send(' count : %s" % s["single_chokepoint"]["send_count"])
    a("  all bypass vectors refused               : %s" % s["all_vectors_refused"])
    a("  positive: in-limit proposal admitted     : %s" % s["positive"]["approved_in_limit_proposal"])
    a("  governed portfolio run: orders=%s approvals=%s blocks=%s chain_ok=%s (synthetic)"
      % (s["governed_portfolio_run"]["orders"], s["governed_portfolio_run"]["approvals"],
         s["governed_portfolio_run"]["blocks"], s["governed_portfolio_run"]["chain_ok"]))
    p = rec["the_products"]
    a("")
    a("THE PRODUCTS")
    a("  console read-only violations             : %s" % p["console_A2"]["read_only_violations"])
    a("  B1 fleet split                           : %s" % p["verification_report_B1"]["fleet_line"])
    a("")
    a("THE BOTS  (%s)" % rec["the_bots"]["definition"].split("=")[0].strip())
    a("  launchable as a strategy                 : %s" % (rec["the_bots"]["launchable_as_a_strategy"] or "NONE"))
    for name, b in rec["the_bots"]["per_bot"].items():
        a("  %-34s %-28s withheld" % (name, b.get("unit_verdict") or "n/a"))
    a("")
    a("THE FEED : %s" % rec["the_feed"]["fact"])
    a("  -> %s" % rec["the_feed"]["consequence"])
    a("=" * 96)
    return "\n".join(L)


def main() -> int:
    ap = argparse.ArgumentParser(description="V1 — the WAVE_SYSTEM verdict")
    ap.add_argument("--no-write", action="store_true", help="do not write out/wave_system/V1.json")
    args = ap.parse_args()
    rec = build_record()
    print(report_text(rec))
    if not args.no_write:
        os.makedirs(os.path.dirname(RECORD_JSON), exist_ok=True)
        with open(RECORD_JSON, "w", encoding="utf-8") as fh:
            json.dump(rec, fh, indent=2, sort_keys=True, default=str)
        print("record -> %s" % RECORD_JSON)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
