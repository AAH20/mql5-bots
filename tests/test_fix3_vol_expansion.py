"""K2 (WAVE_FIX3) — Apex_VolExpansion: the TURNOVER defect. Source, measurement, record.

THE MEASURED LEAD (from G3's own record)
----------------------------------------
G3 removed the bot's real defect (it shipped only a stop) with a take-profit at 1R. A realised win
became possible (0 -> 242) — but the take-profit closes trades fast, so the same signal re-fires:
**turnover 85 -> 475 (x5.6)**. At the programme's measured 22.2 bps cost the churn swamps the wins,
and the UNMODIFIED baseline is the least-bad variant net of cost. That is the defect this unit
addresses: a TURNOVER defect.

WHAT THESE TESTS ESTABLISH
--------------------------
1. the shipped EA still carries G3's take-profit at its declared default (NOT reverted) and ships
   NO signal exit and NO wider default — K2's finding is recorded in the source, not shipped as a
   worse exit;
2. the two candidates are declared and measured as SEPARATE pre-registered variants, never bundled;
3. **K2-A (a wider 2R take-profit) is the raw-vs-net trap**: it lifts the RAW realised net to a
   POSITIVE number and 5 of 6 years positive, yet it is WORSE net of cost AND worse on the
   information ratio than doing nothing — the brief's exact disqualifier;
4. **K2-B (a signal-based exit) confirms G3's rejection** on the same footing, reproducing G3's
   recorded net to the cent;
5. NEITHER pre-registered variant beats the unmodified baseline NET OF COST — the honest result;
6. the width curve and the episodic (entry-guard) diagnostic are reported as DIAGNOSTICS, and the
   pre-registered value is provably NOT the curve's best point (no cherry-picking);
7. the mandatory record ``out/wave_fix3/K2.json`` exists and carries the facts, including the
   baseline recorded on the SAME test window via ``ReSpec.record_baseline_test``.

Run: pytest tests/test_fix3_vol_expansion.py -ra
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


# ============================================================ 1. the shipped source

def test_the_ea_keeps_g3s_take_profit_default_unchanged():
    """DO NOT REVERT G3's fix: the take-profit survives at its declared 1R default."""
    src = _source()
    assert _input_double(src, "InpTakeProfitAtrMult") == pytest.approx(1.5)
    assert _input_double(src, "InpTakeProfitAtrMult") == pytest.approx(_input_double(src, "InpAtrMult"))


def test_the_ea_records_the_k2_turnover_finding_in_the_source():
    """The finding is recorded in the artifact (as G3 recorded its not-delivered flatten), not
    silently dropped."""
    src = _source()
    assert "K2 FINDING" in src
    assert "TURNOVER" in src
    assert "NEITHER beats the unmodified baseline" in src or "NEITHER BEATS" in src.upper()


def test_the_ea_ships_no_signal_exit_and_still_has_one_ordersend():
    """Nothing K2 measured is shipped: no signal-exit call site, no signal-exit input, one
    OrderSend (the fleet's static gate)."""
    src = _source()
    assert not re.search(r"\bFlattenAll\s*\(", src)
    assert not re.search(r"\bGateReverted\s*\(", src)
    assert not re.search(r"input\s+\w+\s+InpExitOnGateRevert", src)
    assert src.count("OrderSend(") == 1


def test_the_recorded_compile_is_zero_errors():
    """The mandatory compile: the modified .mq5 must compile. The record carries the Result line."""
    from mql5bots.respec.k2_vol_expansion import RECORD_JSON
    with open(RECORD_JSON, "r", encoding="utf-8") as fh:
        rec = json.load(fh)
    assert "0 errors" in rec["mql5_compile"]


# ============================================================ 2. the two pre-registered variants

@pytest.fixture(scope="module")
def k2_protocol():
    """The whole K2 protocol, run once over the real GBPJPY H1 bars. Writes the mandatory record."""
    from mql5bots.respec.k2_vol_expansion import run_protocol
    # a test may READ a delivered record, never WRITE one: write=False keeps K2.json immutable
    return run_protocol(write=False)


def test_the_two_candidates_are_declared_separately(k2_protocol):
    from mql5bots.respec import k2_vol_expansion as k2
    assert set(k2.K2_VARIANTS) == {"K2-A wider_tp_2R", "K2-B signal_exit"}
    assert all(n in k2.VARIANTS for n in k2.K2_VARIANTS), "each variant must be in the registry"
    # A is a take-profit width, B is the signal exit — distinct mechanisms, not bundled
    assert k2.VARIANTS["K2-A wider_tp_2R"][0] == k2.WIDER_TP_ATR_MULT
    assert k2.VARIANTS["K2-A wider_tp_2R"][1] is False
    assert k2.VARIANTS["K2-B signal_exit"][0] is None
    assert k2.VARIANTS["K2-B signal_exit"][1] is True


def test_the_wider_take_profit_is_two_R_by_the_structural_rule(k2_protocol):
    """2R = twice the stop distance, the structural minimum for a cost-bearing expansion strategy —
    NOT a value picked from the width curve."""
    from mql5bots.respec import k2_vol_expansion as k2
    assert k2.WIDER_TP_ATR_MULT == pytest.approx(2.0 * k2.ATR_MULT)
    assert k2.WIDER_TP_ATR_MULT == pytest.approx(3.0)


# ============================================================ 3. the measured lead, reproduced

def test_the_turnover_defect_is_reproduced(k2_protocol):
    """The lead: the 1R take-profit multiplies turnover. Read off the measurement, not memory."""
    v = k2_protocol["variants"]
    base = v["baseline (unmodified, stop only)"]
    g3tp = v["g3_tp_1.5R (G3 SHIPPED, context)"]
    assert base["trades"] == 85
    assert g3tp["trades"] == 475
    assert g3tp["turnover_multiple_vs_baseline"] == pytest.approx(475 / 85, rel=1e-6)
    assert base["realised_winners"] == 0
    assert g3tp["realised_winners"] > 200


def test_the_cost_model_is_the_measured_22_2_bps_not_the_flat_5(k2_protocol):
    from mql5bots.respec import k2_vol_expansion as k2
    assert k2.MEASURED_COST_BPS == pytest.approx(22.2)
    assert k2_protocol["cost_model"]["measured_cost_bps_round_trip"] == pytest.approx(22.2)


# ============================================================ 4. K2-A — the raw-vs-net trap

def test_k2a_improves_the_RAW_book_and_turns_years_positive(k2_protocol):
    """The wider take-profit does bank the win: a POSITIVE raw net and a majority of positive years."""
    v = k2_protocol["variants"]
    a = v["K2-A wider_tp_2R"]
    base = v["baseline (unmodified, stop only)"]
    assert a["realised_net_usd"] > 0.0, "the wider take-profit lifts the raw book to a positive number"
    assert a["realised_net_usd"] > base["realised_net_usd"]
    assert a["positive_years_realised"] >= 4, "and turns a majority of years positive"
    assert a["realised_winners"] > 0


def test_k2a_worsens_the_NET_and_the_INFORMATION_RATIO(k2_protocol):
    """The brief's disqualifier: a lever that lifts the RAW return while worsening the NET or the IR
    is NOT an improvement. K2-A does both."""
    v = k2_protocol["variants"]
    a = v["K2-A wider_tp_2R"]
    base = v["baseline (unmodified, stop only)"]
    assert a["realised_net_usd"] > base["realised_net_usd"], "raw improves"
    assert a["net_after_cost_usd"] < base["net_after_cost_usd"], "net after cost gets WORSE"
    assert a["information_ratio"] < base["information_ratio"], "the IR gets WORSE"
    assert a["turnover_multiple_vs_baseline"] > 4.0, "still ~4x the turnover"


# ============================================================ 5. K2-B — G3's rejection verified

def test_k2b_reproduces_g3s_rejected_signal_exit_exactly(k2_protocol):
    """The signal exit measured alone must land on G3's own recorded numbers — verify, don't assume."""
    v = k2_protocol["variants"]
    b = v["K2-B signal_exit"]
    # G3's record: signal_exit net_after_cost_usd = -6734.915604946074; TEST = -2706.9791278323783
    assert b["net_after_cost_usd"] == pytest.approx(-6734.92, abs=0.02)
    assert b["test_net_after_cost_usd"] == pytest.approx(-2706.98, abs=0.02)


def test_k2b_is_worse_than_the_baseline_net_of_cost(k2_protocol):
    v = k2_protocol["variants"]
    b = v["K2-B signal_exit"]
    base = v["baseline (unmodified, stop only)"]
    assert b["net_after_cost_usd"] < base["net_after_cost_usd"]
    assert b["information_ratio"] < base["information_ratio"]


def test_the_signal_exit_rejection_is_recorded_as_CONFIRMED(k2_protocol):
    se = k2_protocol["signal_exit_rejection"]
    assert se["g3_rejected"] is True
    assert se["k2_verdict_on_signal_exit"] == "CONFIRMED"
    assert se["k2_signal_exit_net_after_cost_usd"] == pytest.approx(-6734.92, abs=0.02)


# ============================================================ 6. neither variant beats the baseline

def test_neither_pre_registered_variant_beats_the_baseline_net_of_cost(k2_protocol):
    """The honest bottom line: the turnover defect is NOT fixed by either exit."""
    assert k2_protocol["any_k2_variant_beats_baseline_net_of_cost"] is False
    for name in ("K2-A wider_tp_2R", "K2-B signal_exit"):
        c = k2_protocol["comparison_vs_baseline"][name]
        assert c["beats_baseline_net_of_cost"] is False
        assert c["gap_to_baseline_usd"] < 0.0


def test_the_best_variant_net_of_cost_is_the_unmodified_baseline(k2_protocol):
    assert k2_protocol["best_variant_net_of_cost"] == "baseline (unmodified, stop only)"
    assert k2_protocol["verdict"] == "still-losing"


# ============================================================ 7. the baseline is recorded (mandatory)

def test_the_baseline_is_recorded_on_the_SAME_test_window(k2_protocol):
    """`fixed` is unreachable without a baseline via record_baseline_test — and it must be the same
    test window."""
    base_test_net = k2_protocol["baseline_test_net_usd"]
    assert base_test_net == pytest.approx(-537.09, abs=0.02)
    for name in ("K2-A wider_tp_2R", "K2-B signal_exit"):
        bt = k2_protocol["specs"][name]["baseline_test_result"]
        assert bt["total_return"] == pytest.approx(base_test_net)
        assert bt["gate_passed"] is False
    assert k2_protocol["test_window"] == ["2023-01-01", "2024-12-31"]


def test_each_variant_carries_a_derived_verdict_and_a_pre_registration(k2_protocol):
    for name in ("K2-A wider_tp_2R", "K2-B signal_exit"):
        spec = k2_protocol["specs"][name]
        assert spec["pre_registered"] is True
        assert spec["rule"]
        assert spec["verdict"] in ("still-losing", "improved-not-passing",
                                   "passes-gate-unverified", "fixed")
        # the gate is on the TEST window and is False for both
        assert spec["gate_passed"] is False
        assert spec["test_result"]["total_return"] is not None


# ============================================================ 8. the diagnostics are diagnostics

def test_the_width_curve_is_diagnostic_and_the_pre_registered_value_is_not_its_best_point(k2_protocol):
    """No cherry-picking: the pre-registered 2R is provably NOT the curve's best point, and the curve
    is non-monotone, so nothing on it was selected to ship."""
    from mql5bots.respec import k2_vol_expansion as k2
    curve = k2_protocol["width_curve_diagnostic_only"]
    assert curve, "the curve must be measured and reported"
    best = max(curve.items(), key=lambda kv: kv[1]["net_after_cost_usd"])
    assert best[1]["tp_atr_mult"] != k2.WIDER_TP_ATR_MULT, \
        "the pre-registered value happens to be the curve's best — check for cherry-picking"
    ordered = sorted(curve.values(), key=lambda r: r["tp_atr_mult"])
    nets = [r["net_after_cost_usd"] for r in ordered]
    assert any(nets[i + 1] < nets[i] for i in range(len(nets) - 1)), \
        "the curve should be non-monotone — no structural reason to pick one width over another"


def test_the_episodic_diagnostic_is_recorded_and_labelled_not_shipped(k2_protocol):
    ep = k2_protocol["episodic_diagnostic_only"]
    assert ep, "the entry-guard diagnostic must be measured"
    assert "NOT pre-registered" in k2_protocol["episodic_note"]
    assert "NOT shipped" in k2_protocol["episodic_note"]
    # the entry guard cuts turnover: fewer trades than the exit variants
    assert ep["episodic + no TP"]["trades"] < k2_protocol["variants"]["K2-A wider_tp_2R"]["trades"]


# ============================================================ 9. calibration and the record

def test_the_port_reproduces_the_defect(k2_protocol):
    """A port that found a realised winner on the unmodified logic would be measuring itself."""
    cal = k2_protocol["calibration"]
    assert cal["defect_signature_reproduced"] is True
    assert cal["port_baseline_realised_winners"] == 0
    assert cal["archive_realised_winners"] == 0


def test_information_ratio_none_semantics():
    """IR is None (NOT MEASURED), never 0.0, when undefined."""
    from mql5bots.respec.k2_vol_expansion import information_ratio
    assert information_ratio({2023: 5.0}) is None            # one year
    assert information_ratio({2023: 0.0, 2024: 0.0}) is None  # zero dispersion
    assert information_ratio({2023: -100.0, 2024: 100.0}) == pytest.approx(0.0)


def test_the_record_is_written_with_the_required_fields():
    """A MISSING RECORD FAILS THE UNIT: out/wave_fix3/K2.json must exist and carry the facts."""
    from mql5bots.respec.k2_vol_expansion import RECORD_JSON
    assert os.path.exists(RECORD_JSON), "the K2 record is missing: %s" % RECORD_JSON
    with open(RECORD_JSON, "r", encoding="utf-8") as fh:
        rec = json.load(fh)
    for key in ("unit", "bot_id", "defect", "defect_measured", "rule", "params", "pre_registered",
                "dev_window", "test_window", "variants", "k2_variants", "comparison_vs_baseline",
                "best_variant_net_of_cost", "any_k2_variant_beats_baseline_net_of_cost",
                "signal_exit_rejection", "width_curve_diagnostic_only", "episodic_diagnostic_only",
                "cost_model", "specs", "verdict", "verdict_basis", "disclosure", "mql5_compile"):
        assert key in rec, "the record is missing %r" % key
    assert rec["unit"] == "K2"
    assert rec["bot_id"] == "Apex_VolExpansion"
    assert rec["pre_registered"] is True
    assert rec["verdict"] == "still-losing"
    assert rec["cost_model"]["measured_cost_bps_round_trip"] == pytest.approx(22.2)


def test_the_record_carries_the_two_variants_net_of_cost(k2_protocol):
    rec_variants = k2_protocol["variants"]
    for name in ("K2-A wider_tp_2R", "K2-B signal_exit"):
        row = rec_variants[name]
        assert "net_after_cost_usd" in row and "realised_net_usd" in row
        assert "information_ratio" in row
        assert row["net_after_cost_usd"] == pytest.approx(row["realised_net_usd"] - row["cost_usd"])


def test_the_record_reports_the_required_disclosure(k2_protocol):
    assert "no window in this programme is virgin" in k2_protocol["disclosure"].lower()
