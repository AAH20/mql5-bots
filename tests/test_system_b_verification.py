"""
System B — the verification report as a PRODUCT: one command, any bot, an honest report.

WHAT THESE TESTS PIN
  1. Every report carries the FIVE required sections, in order.
  2. The REALISED / CARRIED split: a boundary-closed deal ('end of test') is CARRIED, never
     realised; reported = realised + carried; the fleet's measured case is cited.
  3. The ATTRIBUTION table uses the frozen ``separation()`` (AUC); ``None`` = NOT MEASURED, never 0.
  4. The COST MODEL is charged PER BASKET — and a missing cost is REFUSED, never defaulted.
  5. The OUT-OF-SAMPLE (TEST) result and its gate.
  6. The DECISIVE gate: a bot that clears the profitability gate and still loses to buy-and-hold is
     ``loses-to-alternative`` — the exact trap the old gate certified (C3 passed at +62.14% while
     buy-and-hold returned +1212.48%).
  7. IT RUNS ON A BOT IT HAS NEVER SEEN — a synthetic held-out definition, and a book produced by
     the frozen ``harness.evaluate.run_e2e`` from a never-seen strategy.
  8. The book arithmetic agrees EXACTLY with the wave's frozen
     ``mql5bots.respec.fade_extreme.window_economics`` / ``gate_result`` (no drift).
  9. The rendered report is clean under the repo's own claim auditor (no banned/commercial claim).

Run: pytest tests/test_system_b_verification.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import json
import math
import os

import pytest

from harness import claim_audit as ca
from harness.evaluate import run_e2e
from mql5bots.core import Bar, Decision, RiskLimits

from tools.verification_report import (NOT_MEASURED, REQUIRED_SECTIONS, Trade, _example_definition,
                                       build_report, cost_usd, economics, gate, load_book, main,
                                       realised_carried_split, render)


# ------------------------------------------------------------------ a bot the tool has never seen

def _deal(year, profit, comment, edge, flat=1.0, side="buy", lots=0.10, entry=1.10):
    return {"year": year, "side": side, "lots": lots,
            "entry_time": "%d.06.15 10:00:00" % year, "entry_price": entry,
            "exit_time": "%d.06.15 12:00:00" % year, "exit_price": entry + 0.001,
            "stop_price": entry - 0.005, "take_price": entry + 0.010,
            "profit": profit, "commission": 0.0, "swap": 0.0, "comment": comment,
            "features": {"edge": edge, "flat": flat}}


def _heldout_definition(**overrides):
    """A synthetic bot definition the tool has never seen.

    Per year: two realised wins (+400/+300), one realised loss (-200), and — in TEST — one CARRIED
    boundary winner (+500) that must NOT count. With lots 0.10 at entry 1.10 the notional is 11 000
    USD, so the round-trip cost is 66.00 USD per trade at this basket's 30 bps.
    """
    trades = []
    for year in (2019, 2020):
        trades += [_deal(year, 300.0, "tp 1.11000", 1.0),
                   _deal(year, 200.0, "tp 1.11000", 1.0),
                   _deal(year, -100.0, "sl 1.09500", 0.0)]
    for year in (2021, 2022):
        trades += [_deal(year, 400.0, "tp 1.11000", 1.0),
                   _deal(year, 300.0, "tp 1.11000", 1.0),
                   _deal(year, -200.0, "sl 1.09500", 0.0),
                   _deal(year, 500.0, "end of test", 1.0)]          # CARRIED — not profit
    definition = {
        "bot_id": "HeldOut_Alpha_2026",
        "symbol": "EURUSD",
        "dev": ["2019-01-01", "2020-12-31"],
        "test": ["2021-01-01", "2022-12-31"],
        "start_equity": 10000.0,
        "contract_size": 100000.0,
        "cost_bps": 30.0,
        "cost_basis": "this basket's own measured mean (test fixture)",
        "cost_round_trip": True,
        "rule": "the held-out bot as defined",
        "trades": trades,
        "baseline_test": {"total_return": 0.05, "gate_passed": True},
        "alternative_test_total_return": 0.30,
    }
    definition.update(overrides)
    return definition


def _write(tmp_path, name, obj):
    path = os.path.join(str(tmp_path), name)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh)
    return path


# ------------------------------------------------------------------ 1. the five sections

def test_report_carries_the_five_required_sections_in_order():
    report = build_report(_heldout_definition())
    assert tuple(report["required_sections"]) == REQUIRED_SECTIONS
    for section in REQUIRED_SECTIONS:
        assert section in report, "missing required section %r" % section
    # The rendered report prints all five, numbered, in order.
    text = render(report)
    positions = [text.index("%d. " % (i + 1)) for i in range(len(REQUIRED_SECTIONS))]
    assert positions == sorted(positions), "the five sections must appear in order"


# ------------------------------------------------------------------ 2. realised / carried

def test_boundary_close_is_carried_not_realised():
    trades, _ = load_book(_heldout_definition())
    split = realised_carried_split(trades)
    t = split["totals"]
    assert t["closed"] == 14
    assert t["realised"] == 12
    assert t["carried"] == 2
    assert abs(t["carried_net"] - 1000.0) < 1e-9
    assert abs(t["realised_net"] - 1800.0) < 1e-9, "the +500 boundary winners must NOT be realised"


def test_reported_net_is_exactly_realised_plus_carried():
    trades, _ = load_book(_heldout_definition())
    t = realised_carried_split(trades)["totals"]
    assert abs(t["reported_net"] - (t["realised_net"] + t["carried_net"])) < 1e-9
    assert abs(t["reported_net"] - 2800.0) < 1e-9
    assert abs(realised_carried_split(trades)["carried_to_reported_ratio"] - (1000.0 / 2800.0)) < 1e-9


def test_the_fleet_measured_case_is_cited_in_the_split():
    """+16,405.81 carried on a -19,684.62 realised loss — the fleet's measured headline defect."""
    report = build_report(_heldout_definition())
    fr = report["realised_carried_split"]["fleet_reference"]
    assert abs(fr["carried_net_usd"] - 16405.81) < 1e-9
    assert abs(fr["realised_net_usd"] - (-19684.62)) < 1e-9
    assert "carry" in fr["note"].lower()
    assert "16405.81" in render(report) and "-19684.62" in render(report)


# ------------------------------------------------------------------ 3. attribution

def test_attribution_separates_winners_from_losers_with_auc():
    report = build_report(_heldout_definition())
    dev = report["attribution"]["dev"]
    assert dev["n_win"] == 4 and dev["n_loss"] == 2
    assert abs(dev["separation"]["edge"] - 1.0) < 1e-9
    assert "edge" in dev["separating"]


def test_a_feature_that_cannot_separate_is_not_measured_never_zero():
    """A constant feature has no variation: AUC is None (NOT MEASURED), never 0.0 and never 0.5."""
    report = build_report(_heldout_definition())
    dev = report["attribution"]["dev"]
    assert dev["separation"]["flat"] is None
    assert "flat" not in dev["separating"]
    assert NOT_MEASURED in render(report), "None must render as NOT MEASURED"


# ------------------------------------------------------------------ 4. the per-basket cost

def test_cost_is_charged_per_basket_not_a_programme_constant():
    report = build_report(_heldout_definition())
    c = report["cost_model"]
    assert c["charged_bps_per_position_change"] == 30.0
    assert c["per_basket"] is True
    assert c["programme_wide_constant_used"] is False
    # cost per trade = 11000 notional * 30 bps * 2 (round trip) = 66.00
    assert abs(cost_usd(Trade(year=2021, side="buy", lots=0.10, profit=0.0, commission=0.0,
                              swap=0.0, comment="tp", entry_price=1.10,
                              contract_size=100000.0), 30.0, True) - 66.0) < 1e-9
    assert abs(c["test_cost_usd"] - 396.0) < 1e-9


def test_a_missing_cost_is_refused_not_defaulted():
    """No programme-wide constant: a definition with no cost_bps is refused."""
    definition = _heldout_definition()
    del definition["cost_bps"]
    with pytest.raises(ValueError) as exc:
        build_report(definition)
    assert "cost_bps" in str(exc.value)
    assert "PER BASKET" in str(exc.value).upper()


# ------------------------------------------------------------------ 5. out-of-sample

def test_out_of_sample_result_is_the_test_window_after_cost():
    report = build_report(_heldout_definition())
    o = report["out_of_sample_result"]
    assert o["trades"] == 6
    assert abs(o["gross"] - 1000.0) < 1e-9
    assert abs(o["cost"] - 396.0) < 1e-9
    assert abs(o["net"] - 604.0) < 1e-9
    assert abs(o["total_return"] - 0.0604) < 1e-12
    assert o["positive_years"] == 2 and o["years_required"] == 2
    assert o["gate"]["gate_passed"] is True


# ------------------------------------------------------------------ 6. the decisive gate

def test_decisive_gate_refuses_a_bot_that_loses_to_buy_and_hold():
    """The C3 trap: the profitability gate PASSES and still loses to buy-and-hold by 23.96 pp."""
    report = build_report(_heldout_definition())          # alternative 0.30
    d = report["decisive_gate"]
    assert report["out_of_sample_result"]["gate"]["gate_passed"] is True
    assert d["verdict"] == "fixed", "the old gate would certify this bot"
    assert d["strict_verdict"] == "loses-to-alternative"
    assert d["beats_alternative"] is False
    assert abs(d["alternative_gap_pp"] - (-23.96)) < 1e-6
    assert d["certified"] is False


def test_decisive_gate_certifies_a_bot_that_beats_the_alternative(tmp_path):
    definition = _heldout_definition(alternative_test_total_return=0.02, baseline_test={"total_return": 0.05})
    report = build_report(definition)
    assert report["decisive_gate"]["strict_verdict"] == "fixed"
    assert report["decisive_gate"]["certified"] is True
    assert main([_write(tmp_path, "bot.json", definition)]) == 0


def test_a_tie_is_not_beating_the_alternative():
    """Equal total return is NOT a win: strict_verdict refuses it."""
    report = build_report(_heldout_definition())
    tie = report["out_of_sample_result"]["total_return"]         # exactly the bot's own return
    definition = _heldout_definition(alternative_test_total_return=tie)
    assert build_report(definition)["decisive_gate"]["strict_verdict"] == "loses-to-alternative"


def test_decisive_gate_refuses_when_the_alternative_was_never_measured():
    definition = _heldout_definition()
    del definition["alternative_test_total_return"]
    report = build_report(definition)
    assert report["out_of_sample_result"]["gate"]["gate_passed"] is True
    assert report["decisive_gate"]["strict_verdict"] == "alternative-not-measured"


def test_an_unmeasured_window_is_not_measured_never_zero():
    definition = _heldout_definition(test=["2025-01-01", "2025-12-31"])   # no trades fall here
    report = build_report(definition)
    o = report["out_of_sample_result"]
    assert o["trades"] == 0
    assert o["total_return"] is None
    assert o["gate"]["gate_passed"] is None
    assert report["strict_verdict"] == "not-measured"


# ------------------------------------------------------------------ 7. it runs on an unseen bot

def test_runs_on_a_bot_it_has_never_seen():
    """The whole point: a bot the tool has never seen produces a full, correct report."""
    report = build_report(_heldout_definition())
    assert report["bot_id"] == "HeldOut_Alpha_2026"
    assert report["source"] == "inline_book"
    assert report["windows"]["test"] == ["2021-01-01", "2022-12-31"]
    assert report["realised_carried_split"]["totals"]["realised_net"] == 1800.0
    assert report["cost_model"]["charged_bps_per_position_change"] == 30.0
    assert report["strict_verdict"] == "loses-to-alternative"


class _HeldOutStrategy:
    """A never-seen strategy: enter long every 9th bar, close after 3 bars, stop below / take above."""

    name = "HeldOut_Test_Bot"
    limits = RiskLimits(max_positions=1, max_lot=1.0)

    def __init__(self) -> None:
        self._n = 0
        self._since = 0

    def on_bar(self, bar, history, account):
        self._n += 1
        if account.positions:
            self._since += 1
            return Decision("close") if self._since >= 3 else Decision("hold")
        if self._n % 9 == 0:
            self._since = 0
            return Decision("buy", lots=0.10, stop=bar.close - 0.0020, take=bar.close + 0.0030)
        return Decision("hold")

    def params(self):
        return {}

    def set_params(self, params):
        pass


def _wave_bars(n=600):
    t0 = 1577836800                                          # 2020-01-01 UTC
    bars = []
    for i in range(n):
        base = 1.10 + 0.00002 * i + 0.002 * math.sin(i / 7.0)
        close = base + 0.0008 * math.sin(i / 3.0)
        hi = max(base, close) + 0.0005
        lo = min(base, close) - 0.0005
        bars.append(Bar(time=t0 + i * 3600, open=base, high=hi, low=lo, close=close,
                        tick_volume=100.0))
    return bars


def test_a_book_produced_by_the_frozen_run_e2e_is_reportable():
    """The frozen ``harness.evaluate.run_e2e`` measures a never-seen strategy; the report runs on it.

    run_e2e marks the book to market at the end, so every deal is REALISED (no boundary close). The
    tool must therefore show a zero carried net and a realised net equal to the run's own pnls.
    """
    result = run_e2e(_HeldOutStrategy, _wave_bars(), start_equity=10000.0, spread=0.00012,
                     contract_size=100000.0)
    assert result.trades > 0, "the synthetic strategy must produce trades"
    half = len(result.pnls) // 2
    trades = [{"year": 2020, "side": "buy", "lots": 0.10, "profit": p, "commission": 0.0,
               "swap": 0.0, "comment": "tp", "entry_price": 1.10}
              for p in result.pnls[:half]]
    trades += [{"year": 2021, "side": "buy", "lots": 0.10, "profit": p, "commission": 0.0,
                "swap": 0.0, "comment": "tp", "entry_price": 1.10}
               for p in result.pnls[half:]]
    definition = {"bot_id": "HeldOut_From_run_e2e", "dev": ["2020-01-01", "2020-12-31"],
                  "test": ["2021-01-01", "2021-12-31"], "contract_size": 100000.0,
                  "cost_bps": 0.0, "cost_basis": "the run_e2e spread is the cost (already in pnls)",
                  "trades": trades, "alternative_test_total_return": 1.0}
    report = build_report(definition)
    split = report["realised_carried_split"]["totals"]
    assert split["carried"] == 0
    assert abs(split["realised_net"] - sum(result.pnls)) < 1e-6
    for section in REQUIRED_SECTIONS:
        assert section in report


# ------------------------------------------------------------------ 8. no drift from the wave

def test_book_arithmetic_matches_the_frozen_wave_arithmetic():
    """The tool's window economics / gate reproduce the wave's frozen path exactly — no drift."""
    from mql5bots.respec import fade_extreme as fx

    book, _ = load_book(_heldout_definition())
    fx_book = [fx.Trade(year=t.year, side=t.side, lots=t.lots, exit_time=t.exit_time or "",
                        exit_price=t.exit_price if t.exit_price is not None else float("nan"),
                        profit=t.profit, commission=t.commission, swap=t.swap, comment=t.comment,
                        entry_time=t.entry_time, entry_price=t.entry_price,
                        stop_price=t.stop_price, take_price=t.take_price) for t in book]
    for window in (("2019-01-01", "2020-12-31"), ("2021-01-01", "2022-12-31")):
        mine = economics(book, window, 30.0, 10000.0)
        theirs = fx.window_economics(fx_book, window, bps=30.0, round_trip=True)
        assert mine["trades"] == theirs["trades"]
        assert abs(mine["net"] - theirs["net"]) < 1e-9
        assert abs(mine["cost"] - theirs["cost"]) < 1e-9
        assert mine["positive_years"] == theirs["positive_years"]
        assert mine["concentration"] == theirs["concentration"]
        assert abs(mine["total_return"] - theirs["total_return"]) < 1e-12
        assert gate(mine)["gate_passed"] == fx.gate_result(theirs)["gate_passed"]


# ------------------------------------------------------------------ 9. honesty / no claim

def test_the_rendered_report_is_clean_under_the_claim_auditor():
    """The repo's own auditor must find no banned or commercial claim in the rendered report."""
    for definition in (_heldout_definition(), _example_definition()):
        text = render(build_report(definition))
        assert ca.audit_text(text) == [], ca.audit_text(text)


def test_the_report_is_json_serialisable():
    report = build_report(_heldout_definition())
    text = json.dumps(report, sort_keys=True, default=str)
    assert json.loads(text)["bot_id"] == "HeldOut_Alpha_2026"


# ------------------------------------------------------------------ CLI

def test_cli_refuses_a_clean_exit_for_a_bot_that_loses(tmp_path):
    path = _write(tmp_path, "loser.json", _heldout_definition())
    assert main([path]) == 3, "a bot that loses to the alternative must not exit 0"


def test_cli_example_is_a_runnable_definition(tmp_path):
    definition = _example_definition()
    report = build_report(definition)
    assert report["strict_verdict"] == "loses-to-alternative"
    assert report["decisive_gate"]["verdict"] == "fixed", "the old gate certifies the example"
    assert main(["--example"]) == 0
    assert main([_write(tmp_path, "ex.json", definition)]) == 3


def test_cli_refuses_a_bad_definition(tmp_path):
    path = _write(tmp_path, "bad.json", {"bot_id": "x"})
    assert main([path]) == 2


# ------------------------------------------------------------------ the real corpus (integration)

@pytest.mark.integration
def test_reports_glob_reproduces_the_fade_extreme_measured_book():
    """The MT5-reports source reuses the hardened split and reproduces the measured book."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    pattern = os.path.join(root, "docs", "multi_year_fade", "Apex_FadeExtreme_*.htm")
    if not __import__("glob").glob(pattern):
        pytest.skip("no archived FadeExtreme reports on this host")
    definition = {"bot_id": "Apex_FadeExtreme", "symbol": "EURUSD",
                  "dev": ["2019-01-01", "2022-12-31"], "test": ["2023-01-01", "2024-12-31"],
                  "contract_size": 100000.0, "cost_bps": 22.185,
                  "cost_basis": "fleet measured mean at $1M notional", "reports_glob": pattern}
    report = build_report(definition)
    t = report["realised_carried_split"]["totals"]
    assert t["realised"] == 5822 and t["carried"] == 5
    assert abs(t["reported_net"] - (-1236.28)) < 0.01, t["reported_net"]
    assert abs(t["realised_net"] - (-1284.10)) < 0.01, t["realised_net"]


@pytest.mark.integration
def test_fleet_flag_reproduces_the_measured_fleet_numbers(capsys):
    """--fleet reproduces +16,405.81 carried / -19,684.62 realised over the archived reports."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if not __import__("glob").glob(os.path.join(root, "docs", "multi_year*", "*.htm")):
        pytest.skip("no archived fleet reports on this host")
    assert main(["--fleet"]) == 0
    out = capsys.readouterr().out
    assert "carried 16405.81" in out
    assert "realised -19684.62" in out
