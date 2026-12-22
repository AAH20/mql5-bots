"""G3 (WAVE_FIX2) — Apex_VolExpansion: the missing profit exit. Source, measurement, record.

THE DEFECT
----------
The EA shipped ONLY a stop. The only way a position could leave the book on strategy logic was a
stop-out, so the archived realised book is 102 trades with **ZERO winners** (realised net −3,009.06;
the reported +72.79 is entirely tester-boundary carry). The realised book is therefore ≤ 0 for ANY
entry filter — which is why every entry re-spec in WAVE_FIX failed. The bot was broken, not losing.

THE FIX
-------
A take-profit at ``InpTakeProfitAtrMult × ATR`` — the MIRROR of the stop on the profit side, at the
same declared ATR multiple. The entry signal and the stop distance are untouched.

WHAT THESE TESTS ESTABLISH
--------------------------
1. the take-profit is PRESENT, CORRECT and REACHABLE in the shipped source (one path, one
   ``OrderSend(`` call site), and the signal exit that was NOT shipped is genuinely absent from the
   code;
2. the port is trustworthy because it REPRODUCES the defect (0 realised winners on the unmodified
   logic) — checked against the archive, which is read, not asserted from memory;
3. **a realised win is now POSSIBLE** — the shipped exit books hundreds of them where the baseline
   books none — and the bot is nevertheless STILL LOSING after the programme's measured cost;
4. the money model's two scale assumptions are MEASURED (modal lot, archive divisor) and the verdict
   is invariant to them;
5. the mandatory record ``out/wave_fix2/G3.json`` exists and carries the facts.

Run: pytest tests/test_fix2_vol_expansion.py -ra
"""
from __future__ import annotations

import json
import os
import re

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EA_PATH = os.path.join(REPO_ROOT, "mql5", "Apex_VolExpansion.mq5")


def _source() -> str:
    with open(EA_PATH, "r", encoding="utf-8") as fh:
        return fh.read()


def _input_double(src: str, name: str) -> float:
    m = re.search(r"input\s+double\s+%s\s*=\s*([0-9.]+)\s*;" % re.escape(name), src)
    assert m is not None, "EA must declare input double %s" % name
    return float(m.group(1))


def _define(src: str, name: str) -> float:
    m = re.search(r"#define\s+%s\s+([0-9.]+)" % re.escape(name), src)
    assert m is not None, "EA must #define %s" % name
    return float(m.group(1))


# ============================================================ 1. the shipped source

def test_the_ea_declares_the_take_profit_input():
    """The profit exit must exist as a declared, bounded INPUT — not a constant welded into logic."""
    src = _source()
    assert _input_double(src, "InpTakeProfitAtrMult") == pytest.approx(1.5)


def test_the_take_profit_is_the_mirror_of_the_stop_multiple():
    """Structural symmetry: the profit distance equals the declared STOP multiple, so it is not a
    fitted threshold."""
    src = _source()
    assert _input_double(src, "InpTakeProfitAtrMult") == pytest.approx(_input_double(src, "InpAtrMult"))


def test_the_take_profit_multiple_is_bounded_and_validated():
    """A zero-width take-profit has no exit — which is the defect. OnInit must refuse it."""
    src = _source()
    assert _define(src, "TP_MULT_MIN") > 0.0
    assert re.search(r"InpTakeProfitAtrMult\s*<\s*TP_MULT_MIN", src), \
        "OnInit must validate the take-profit multiple against TP_MULT_MIN"
    assert re.search(r"InpTakeProfitAtrMult\s*>\s*TP_MULT_MAX", src), \
        "OnInit must validate the take-profit multiple against TP_MULT_MAX"
    assert "INIT_PARAMETERS_INCORRECT" in src


def test_the_take_profit_distance_uses_the_same_atr_as_the_stop():
    src = _source()
    assert re.search(r"double\s+takeDistance\s*=\s*InpTakeProfitAtrMult\s*\*\s*currentAtr\s*;", src)
    assert re.search(r"double\s+stopDistance\s*=\s*InpAtrMult\s*\*\s*currentAtr\s*;", src)
    assert re.search(r"if\s*\(\s*takeDistance\s*<=\s*0\.0\s*\)", src), \
        "a non-positive take distance must not be sent"


def test_the_take_profit_is_set_on_BOTH_the_long_and_the_short():
    src = _source()
    assert re.search(r"double\s+tp\s*=\s*close\s*\+\s*takeDistance\s*;", src), "long take-profit"
    assert re.search(r"double\s+tp\s*=\s*close\s*-\s*takeDistance\s*;", src), "short take-profit"


def test_the_take_profit_reaches_the_order_request_through_sendentry():
    """The whole chain, asserted on the source: input -> distance -> tp -> SendEntry -> req.tp."""
    src = _source()
    assert re.search(r"const\s+double\s+takePrice", src), "SendEntry must take the take-profit"
    assert re.search(r"req\.tp\s*=\s*takePrice\s*;", src), "the request must carry the take-profit"
    # SendEntry is called with a fourth argument on both branches
    assert len(re.findall(r"SendEntry\s*\(\s*ORDER_TYPE_(?:BUY|SELL)\s*,\s*lots\s*,\s*"
                          r"(?:ask|bid)\s*,\s*sl\s*,\s*tp\s*\)", src)) == 2


def test_the_source_still_has_exactly_one_ordersend_call_site():
    """The fleet's static gate: a FlattenAll helper cannot be added without a second one."""
    src = _source()
    assert src.count("OrderSend(") == 1


def test_the_signal_exit_is_absent_from_the_shipped_CODE():
    """The interrupted run's signal exit is NOT shipped. Its mention in the repair COMMENT is fine;
    what must not exist is a call site or an input."""
    src = _source()
    assert not re.search(r"\bFlattenAll\s*\(", src), "a FlattenAll call site survived the repair"
    assert not re.search(r"\bGateReverted\s*\(", src), "a GateReverted call site survived"
    assert not re.search(r"input\s+\w+\s+InpExitOnGateRevert", src), \
        "the signal-exit input must not be declared"


def test_the_source_RECORDS_that_the_boundary_flatten_is_not_delivered():
    """Honesty: the not-delivered flatten is recorded in the artifact, not silently dropped."""
    src = _source()
    assert "NOT DELIVERED" in src or "not delivered" in src
    assert re.search(r"exactly one OrderSend|ONE OrderSend", src, re.IGNORECASE)


# ============================================================ 2. the port reproduces the defect

@pytest.fixture(scope="module")
def g3_protocol():
    """The whole G3 protocol, run once over the real GBPJPY H1 bars. Writes the mandatory record."""
    from mql5bots.respec.g3_vol_expansion import run_protocol
    # a test may READ a delivered record, never WRITE one: write=False keeps G3.json immutable
    return run_protocol(write=False)


def test_the_archive_really_has_zero_realised_winners():
    """The defect is read off the six archived reports, not asserted from memory."""
    from mql5bots.respec.g3_vol_expansion import archive_facts
    arch = archive_facts()
    assert arch["available"] is True, "the archived reports are missing — the defect is NOT MEASURED"
    assert arch["trades"] == 107
    assert arch["realised_trades"] == 102
    assert arch["realised_winners"] == 0
    assert arch["realised_net"] == pytest.approx(-3009.06, abs=0.01)
    assert arch["carried"] == 5
    assert set(arch["exit_reasons_realised"]) == {"sl"}, \
        "every realised exit must be a stop-out: %r" % arch["exit_reasons_realised"]


def test_the_port_reproduces_the_defect_on_the_unmodified_logic(g3_protocol):
    """A port that found a realised winner on the stop-only logic would be measuring itself."""
    cal = g3_protocol["calibration"]
    assert cal["defect_signature_reproduced"] is True
    assert cal["port_baseline_realised_winners"] == 0
    assert cal["archive_realised_winners"] == 0
    pb = g3_protocol["defect_measured_port_baseline"]
    assert pb["realised_trades"] > 0, "the baseline must actually trade, or the signature is vacuous"
    assert set(pb["exit_reasons"]) == {"sl"}


def test_the_money_model_is_measured_not_assumed(g3_protocol):
    """The divisor reconciles the archive, and the lot size is the archive's modal size."""
    from mql5bots.respec.g3_vol_expansion import archive_divisor, FIXED_LOTS
    arch = g3_protocol["defect_measured_archive"]
    assert arch["modal_lots"] == pytest.approx(FIXED_LOTS), \
        "the fixed lot size must be the archive's measured modal size"
    assert archive_divisor() == pytest.approx(g3_protocol["calibration"]["usdjpy_divisor_measured"],
                                              rel=1e-3)


def test_cost_and_pnl_are_both_linear_in_scale_so_the_verdict_is_scale_invariant():
    """The two scale assumptions cannot flip the verdict: pnl and cost scale identically."""
    from mql5bots.respec import g3_vol_expansion as g3
    base = g3.Position("buy", 0.06, 10, 1_700_000_000, 150.0, stop=149.0, take=151.0,
                       exit_price=151.0, reason=g3.TP)
    double = g3.Position("buy", 0.12, 10, 1_700_000_000, 150.0, stop=149.0, take=151.0,
                         exit_price=151.0, reason=g3.TP)
    assert g3.pnl_usd(double) == pytest.approx(2.0 * g3.pnl_usd(base))
    assert g3.cost_usd(double) == pytest.approx(2.0 * g3.cost_usd(base))


def test_a_gapped_stop_is_paid_at_the_open_never_at_the_stop_price():
    """The port must not manufacture unit G6's phantom: a long that gaps through its stop loses."""
    from mql5bots.respec.g3_vol_expansion import Position, _exit_within_bar, SL
    from mql5bots.respec.vol_expansion import Bar
    pos = Position("buy", 1.0, 1, 0, 150.0, stop=149.0, take=152.0)
    _exit_within_bar(pos, Bar(1, 146.0, 147.0, 145.0, 146.5))   # opens BELOW the stop
    assert pos.reason == SL
    assert pos.exit_price == pytest.approx(146.0), "a gapped stop must fill at the OPEN"

    pos2 = Position("buy", 1.0, 1, 0, 150.0, stop=149.0, take=152.0)
    _exit_within_bar(pos2, Bar(1, 150.0, 150.5, 148.5, 149.0))  # touches the stop intrabar
    assert pos2.exit_price == pytest.approx(149.0), "no gap -> the stop price itself"


def test_the_take_profit_wins_when_it_is_touched_and_the_stop_is_not():
    from mql5bots.respec.g3_vol_expansion import Position, _exit_within_bar, TP
    from mql5bots.respec.vol_expansion import Bar
    pos = Position("sell", 1.0, 1, 0, 150.0, stop=151.0, take=148.0)
    _exit_within_bar(pos, Bar(1, 150.0, 150.2, 147.5, 148.3))
    assert pos.reason == TP
    assert pos.exit_price == pytest.approx(148.0)


def test_when_both_levels_sit_inside_one_bar_the_STOP_is_taken():
    """The unfavourable assumption, so a take-profit can never be flattered."""
    from mql5bots.respec.g3_vol_expansion import Position, _exit_within_bar, SL
    from mql5bots.respec.vol_expansion import Bar
    pos = Position("buy", 1.0, 1, 0, 150.0, stop=149.0, take=151.0)
    _exit_within_bar(pos, Bar(1, 150.0, 151.5, 148.5, 150.0))   # both touched in one bar
    assert pos.reason == SL


# ============================================================ 3. the measurement and the verdict

def test_a_realised_win_was_IMPOSSIBLE_before_and_is_POSSIBLE_now(g3_protocol):
    """The unit's whole question, answered with a measurement on both sides."""
    shipped = g3_protocol["shipped_variant"]
    baseline = g3_protocol["defect_measured_port_baseline"]
    assert baseline["realised_winners"] == 0, "the unmodified bot must book no realised win"
    assert baseline["realised_trades"] > 0
    assert shipped["realised_winners"] > 0, "a realised win must now be possible"
    assert shipped["realised_winners"] >= 200, \
        "the shipped exit should book many wins, not one lucky trade: %r" % shipped["realised_winners"]
    assert g3_protocol["realised_win_now_possible"] is True
    assert g3_protocol["defect_fixed"] is True


def test_the_shipped_exit_actually_realises_wins_via_take_profit_not_by_accident(g3_protocol):
    """The wins must come from the take-profit: the reason counts must show real tp exits."""
    shipped = g3_protocol["shipped_variant"]
    assert shipped["exit_reasons"].get("tp", 0) > 0, "no take-profit exit was ever taken"


def test_the_verdict_is_derived_and_is_still_losing(g3_protocol):
    """The fix removes a reason the bot could not win; it does not supply an edge."""
    from harness.fix_contract import ReSpec  # frozen, not rebuilt
    assert g3_protocol["verdict"] == "still-losing"
    assert g3_protocol["gate_passed"] is False
    # the gate is the contract's, and it is derived from recorded measurements
    assert isinstance(g3_protocol["test_result"]["gate_passed"], bool)
    assert g3_protocol["test_result"]["total_return"] is not None
    assert ReSpec(bot_id="x", dev=("2019-01-01", "2022-12-31"), test=("2023-01-01", "2024-12-31"))


def test_the_unmodified_baseline_on_the_SAME_test_window_is_recorded(g3_protocol):
    """`fixed` is unreachable without a baseline — and the baseline must be the same window."""
    b = g3_protocol["baseline_test_result"]
    assert b["total_return"] is not None
    assert b["total_return"] == pytest.approx(
        g3_protocol["baseline_unmodified"]["test"]["realised_net_usd"])
    assert g3_protocol["test_window"] == ["2023-01-01", "2024-12-31"]


def test_the_verdict_is_invariant_to_which_rule_was_frozen(g3_protocol):
    """The interrupted run froze take-profit AND signal exit; both freezes derive the same verdict,
    so the verdict is not a product of the choice."""
    alt = g3_protocol["alternative_freeze"]
    assert alt["verdict"] == g3_protocol["verdict"]
    assert g3_protocol["verdict_is_invariant_to_freeze"] is True


def test_after_cost_the_fix_is_WORSE_than_doing_nothing(g3_protocol):
    """The honest bottom line: the fix improves the raw book and worsens the net, because the
    take-profit multiplies turnover. The baseline is the least bad of the four on net after cost."""
    variants = g3_protocol["variants"]
    baseline = variants["stop_only (baseline)"]["net_after_cost_usd"]
    shipped = variants["take_profit (SHIPPED)"]["net_after_cost_usd"]
    assert variants["take_profit (SHIPPED)"]["realised_net_usd"] > \
        variants["stop_only (baseline)"]["realised_net_usd"], "raw book must improve"
    assert shipped < baseline, "net after cost must get WORSE — that is the finding"
    assert variants["take_profit (SHIPPED)"]["trades"] > \
        3 * variants["stop_only (baseline)"]["trades"], "the exit must raise turnover, not lower it"
    assert max(baseline, shipped,
               variants["signal_exit (rejected)"]["net_after_cost_usd"],
               variants["both (rejected)"]["net_after_cost_usd"]) == pytest.approx(baseline), \
        "the UNMODIFIED baseline must be the least-bad of the four on net after cost"


# ============================================================ 4. the mandatory record

def test_the_record_is_written_with_the_required_fields():
    """A MISSING RECORD FAILS THE UNIT: `out/wave_fix2/G3.json` must exist and carry the facts."""
    from mql5bots.respec.g3_vol_expansion import RECORD_JSON
    assert os.path.exists(RECORD_JSON), "the G3 record is missing: %s" % RECORD_JSON
    with open(RECORD_JSON, "r", encoding="utf-8") as fh:
        rec = json.load(fh)
    for key in ("unit", "bot_id", "defect", "defect_measured_archive", "fix",
                "rule", "params", "pre_registered", "dev_window", "test_window",
                "baseline_unmodified", "fixed", "test_result", "baseline_test_result",
                "verdict", "disclosure", "realised_win_now_possible", "shipped_variant",
                "defect_signature_reproduced", "mql5_compile"):
        assert key in rec, "the record is missing %r" % key
    assert rec["unit"] == "G3"
    assert rec["bot_id"] == "Apex_VolExpansion"
    assert rec["pre_registered"] is True
    assert rec["defect_measured_archive"]["realised_winners"] == 0
    assert rec["shipped_variant"]["realised_winners"] > 0
    assert rec["verdict"] == "still-losing"
    assert rec["params"]["exit_on_gate_revert"] is False, \
        "the shipped fix has no signal exit; the record must not claim one"


def test_the_record_reports_the_disclosure_and_the_undelivered_flatten(g3_protocol):
    assert "no window in this programme is virgin" in g3_protocol["disclosure"].lower()
    assert "boundary_flatten_not_delivered" in g3_protocol
