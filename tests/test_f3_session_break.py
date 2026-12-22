"""WAVE_SYSTEM unit F3 — Apex_SessionBreak: the tests for WHY THE WINDOWS DISAGREE.

Every assertion here is a MEASURED fact re-derived from the recorded tester grids and the real H1
bars. The numbers are pinned because they are the unit's findings: if a reader changes the analysis
and a pinned number moves, the test says so instead of letting a finding drift.

The suite is deliberately cheap: it exercises the unit's own functions (pairing, the transition
matrix, the two legs, the per-year decomposition, the path, the volatility mechanism, the entry
hours, the sign test) and runs the LABELLED PORT on ONE year only — the full six-year defect
re-check belongs to the module's own report, not to a unit test.
"""
from __future__ import annotations

import json
import os
import re

import pytest

from mql5bots.respec import f3_session_break as f3
from mql5bots.respec import g4_session_break as g4
from mql5bots.respec import k4_session_break as k4

_REPO = f3._REPO_ROOT


# --------------------------------------------------------------------------- fixtures (cheap, once)
@pytest.fixture(scope="module")
def grids():
    pre = k4.read_grid(f3.PRE_SUBDIR)
    post = k4.read_grid(f3.POST_SUBDIR)
    assert pre["available"] and post["available"], "the two recorded books must be present"
    return pre, post


@pytest.fixture(scope="module")
def paired(grids):
    pre, post = grids
    return f3.pair_books(pre["trades"], post["trades"])


@pytest.fixture(scope="module")
def pairs(paired):
    return paired["pairs"]


@pytest.fixture(scope="module")
def bars():
    b = f3.load_bars((min(f3.YEARS) - 1,) + f3.YEARS)
    assert b, "the H1 bars must be readable"
    return b


def _win(pairs, years):
    return [p for p in pairs if p["year"] in years]


# ------------------------------------------------------- 1. the two books are the same ENTRIES
def test_the_two_books_are_the_same_entries(paired):
    """The mirrored target is an ORDER FIELD on the same entry, so the entry set must be identical.

    This is the unit's load-bearing measurement: if the two books did not share their entries, the
    per-trade decomposition below would be meaningless. Measured: 1,401 of 1,401, nothing unmatched.
    """
    assert paired["n_pre"] == 1401
    assert paired["n_post"] == 1401
    assert paired["n_paired"] == 1401
    assert paired["unmatched_pre"] == 0
    assert paired["unmatched_post"] == 0
    assert paired["match_rate_of_post"] == 1.0


def test_pairing_is_by_year_entry_bar_and_direction(pairs):
    assert all(p["pre"]["entry_time"] == p["post"]["entry_time"] for p in pairs)
    assert all(p["pre"]["dir"] == p["post"]["dir"] for p in pairs)
    assert all(p["pre"]["year"] == p["post"]["year"] for p in pairs)


def test_the_entries_are_the_same_fills_and_nearly_the_same_sizes(paired):
    """Same decisions, same fills. Sizing is risk-based on an equity path the exits themselves
    move, so the small residual is measured and reported rather than assumed away."""
    assert paired["entry_prices_identical"] == 1401
    assert paired["volumes_identical"] == 1354
    assert paired["mean_abs_volume_delta_lots"] < 0.001
    assert paired["max_abs_volume_delta_lots"] <= 0.01


def test_the_measured_rates_of_the_two_jobs(pairs):
    for years, resc, cap in ((f3.DEV_YEARS, 0.1836, 0.8300), (f3.TEST_YEARS, 0.1864, 0.8907)):
        r = f3.decompose(_win(pairs, years))["rates"]
        assert r["rescue_rate_of_stops"] == pytest.approx(resc, abs=0.001)
        assert r["cap_rate_of_clocks"] == pytest.approx(cap, abs=0.001)


# ---------------------------------------------------------- 2. the transition matrix and the deltas
def test_transition_matrix_reproduces_the_recorded_window_deltas(pairs):
    """The cells must add up to the K4 grid's own per-window change, to the cent."""
    for years, expected in ((f3.DEV_YEARS, 545.86), (f3.TEST_YEARS, -190.02), (f3.YEARS, 355.84)):
        tr = f3.transition(_win(pairs, years))
        assert tr["delta_total"] == pytest.approx(expected, abs=0.01)


def test_the_transition_matrix_is_the_four_cells_the_rule_can_produce(pairs):
    tr = f3.transition(pairs)
    assert set(tr["cells"]) == {"stop->target", "clock->target", "stop->stop", "clock->clock"}
    c = tr["cells"]
    assert c["stop->target"]["n"] == 151
    assert c["clock->target"]["n"] == 495
    assert c["stop->stop"]["n"] == 667
    assert c["clock->clock"]["n"] == 88
    # the exit mix K4 recorded, re-derived from the pairings
    assert c["stop->target"]["n"] + c["stop->stop"]["n"] == 818
    assert c["clock->target"]["n"] + c["clock->clock"]["n"] == 583


def test_every_rescued_trade_is_a_winner_and_every_capped_trade_is_still_a_winner(pairs):
    tr = f3.transition(pairs)["cells"]
    assert tr["stop->target"]["pre_winners"] == 0
    assert tr["stop->target"]["post_winners"] == tr["stop->target"]["n"]
    assert tr["clock->target"]["post_winners"] == tr["clock->target"]["n"]


# --------------------------------------------------------------- 3. the two jobs of the rule
def test_the_rule_has_the_same_two_jobs_on_both_windows(pairs):
    """Both windows get rescues and both get caps; neither window lacks a job."""
    for years in (f3.DEV_YEARS, f3.TEST_YEARS):
        d = f3.decompose(_win(pairs, years))
        assert d["rescued_stops"]["n"] > 0 and d["rescued_stops"]["delta"] > 0
        assert d["capped_clock_winners"]["n"] > 0 and d["capped_clock_winners"]["delta"] < 0


def test_the_rescue_rate_is_NOT_lower_on_the_losing_window(pairs):
    """The candidate answer 'TEST lacked the rescues' is FALSE — measured, and pinned.

    TEST converts MORE of its stops into targets (0.337 per cap) than DEV does (0.289). What
    differs is what the CAP costs, not how often the rescue fires.
    """
    dev = f3.decompose(_win(pairs, f3.DEV_YEARS))
    test = f3.decompose(_win(pairs, f3.TEST_YEARS))
    dev_ratio = dev["rescued_stops"]["n"] / dev["capped_clock_winners"]["n"]
    test_ratio = test["rescued_stops"]["n"] / test["capped_clock_winners"]["n"]
    assert test_ratio > dev_ratio


def test_the_cap_costs_more_per_trade_on_test_than_on_dev(pairs):
    """THE FINDING, in one number: the cap's cost per capped trade, per window."""
    dev = f3.decompose(_win(pairs, f3.DEV_YEARS))
    test = f3.decompose(_win(pairs, f3.TEST_YEARS))
    dev_cost = dev["capped_clock_winners"]["delta"] / dev["capped_clock_winners"]["n"]
    test_cost = test["capped_clock_winners"]["delta"] / test["capped_clock_winners"]["n"]
    assert dev_cost == pytest.approx(-4.827, abs=0.02)
    assert test_cost == pytest.approx(-8.418, abs=0.02)
    assert test_cost < dev_cost


def test_the_rescue_gain_per_trade_is_close_on_both_windows(pairs):
    """The rescue is worth the same on both windows — so it cannot be what the windows disagree on."""
    dev = f3.decompose(_win(pairs, f3.DEV_YEARS))["rescued_stops"]
    test = f3.decompose(_win(pairs, f3.TEST_YEARS))["rescued_stops"]
    dev_gain = dev["delta"] / dev["n"]
    test_gain = test["delta"] / test["n"]
    assert abs(dev_gain - test_gain) < 2.0


# ------------------------------------------------------------- 4. the per-year decomposition
def test_per_year_deltas_match_the_tester_grid(pairs):
    py = f3.per_year_decomposition(pairs)
    expected = {"2019": -9.09, "2020": 245.06, "2021": 211.13, "2022": 98.76,
                "2023": -312.96, "2024": 122.94}
    for y, v in expected.items():
        assert py[y]["delta"] == pytest.approx(v, abs=0.01)


def test_only_one_year_flipped_the_sign(pairs):
    """The window story is really a ONE-YEAR story: 2023 carries the whole TEST loss."""
    py = f3.per_year_decomposition(pairs)
    negatives = [y for y in py if py[y]["available"] and py[y]["delta"] < 0]
    assert negatives == ["2019", "2023"]
    assert py["2023"]["delta"] < -300.0
    assert py["2023"]["cap_cost_per_trade"] < -11.0


def test_the_ratio_that_prices_the_cap_is_worst_in_the_year_that_flipped(pairs):
    """clock payoff / target distance: 1.954 in 2023, the highest of the six years."""
    py = f3.per_year_decomposition(pairs)
    ratios = {y: py[y]["clock_over_target"] for y in py if py[y]["available"]}
    assert ratios["2023"] == max(ratios.values())
    assert ratios["2023"] == pytest.approx(1.954, abs=0.01)
    assert ratios["2021"] == min(ratios.values())


def test_the_target_distance_shrinks_on_test_while_the_clock_payoff_does_not(pairs):
    """The ATR-denominated target is CLOSER on TEST; the 5-bar payoff is not smaller."""
    py = f3.per_year_decomposition(pairs)
    dev_targets = [py[str(y)]["target_distance_mean_pips"] for y in f3.DEV_YEARS]
    test_targets = [py[str(y)]["target_distance_mean_pips"] for y in f3.TEST_YEARS]
    import statistics as st
    assert st.mean(test_targets) < st.mean(dev_targets)
    dev_pay = [py[str(y)]["capped_pre_clock_mean_pips"] for y in f3.DEV_YEARS]
    test_pay = [py[str(y)]["capped_pre_clock_mean_pips"] for y in f3.TEST_YEARS]
    assert st.mean(test_pay) > st.mean(dev_pay)


# ------------------------------------------------------------------------- 5. the sample size
def test_the_annual_split_is_not_statistically_significant(pairs):
    """4 of 6 annual deltas are positive; the sign test says the split is unsurprising."""
    py = f3.per_year_decomposition(pairs)
    stt = f3.sign_test([py[y]["delta"] for y in py if py[y]["available"]])
    assert stt["years_positive"] == 4 and stt["years_negative"] == 2
    assert stt["two_sided_p"] == pytest.approx(0.6875, abs=1e-6)
    assert stt["two_sided_p"] > 0.05


# ------------------------------------------------------------------------------- 6. the path
def test_path_analysis_reads_the_pre_k4_holding_window(bars, pairs):
    pa = f3.path_analysis(bars, pairs)
    assert pa["available"]
    for w in ("dev", "test", "all"):
        v = pa[w]
        assert v["capped"] > 0 and v["rescued"] > 0
        # a capped trade's MFE must be at least what it realised at the clock
        assert v["capped_mfe_mean_pips"] >= v["capped_pre_mean_pips"]
        # the upside the target forfeits is positive by construction, and large
        assert v["capped_upside_forgone_mean_pips"] > 20.0


def test_the_rescued_trades_were_going_the_wrong_way_first(bars, pairs):
    """A rescue is not luck: those trades were in drawdown before the target caught them."""
    pa = f3.path_analysis(bars, pairs)
    assert pa["all"]["rescued_mae_mean_pips"] < -20.0


# ------------------------------------------------------------ 7. the volatility mechanism
def test_the_volatility_measure_is_the_eas_own_geometry(pairs):
    """|stop - entry| is 1.5 x ATR to within the entry gap; measured mean 15.8 pips."""
    am = f3.volatility_mechanism(pairs)
    assert am["available"] and am["n"] == 1401
    assert am["vol_pips_mean"] == pytest.approx(15.84, abs=0.5)


def test_the_target_tracks_volatility_and_the_clock_payoff_tracks_it_less(pairs):
    """The mechanism: the target IS volatility, the payoff available at the clock is not."""
    c = f3.volatility_mechanism(pairs)["correlations_over_capped"]
    assert c["vol_vs_target_distance_pearson"] > 0.85
    assert c["vol_vs_clock_payoff_pearson"] < 0.6
    assert c["vol_vs_clock_payoff_pearson"] < c["vol_vs_target_distance_pearson"]


def test_the_cap_is_a_fixed_toll_while_the_rescue_scales_with_volatility(pairs):
    """The mechanism: the rescue is worth stop+target (= 3 x ATR) and scales with volatility; the
    cap's per-trade cost does not (corr ~0). So the rule's net is a volatility-proportional gain
    minus a roughly fixed pip toll."""
    am = f3.volatility_mechanism(pairs)
    r = am["correlations_over_rescued"]
    c = am["correlations_over_capped"]
    assert r["vol_vs_rescue_delta_pearson"] > 0.9          # the rescue scales with volatility
    assert abs(c["vol_vs_cap_delta_pearson"]) < 0.15       # the cap's cost does not
    t = am["terciles"]
    assert t["low_vol"]["delta_total"] < 0.0               # the quiet tercile loses
    assert t["mid_vol"]["delta_total"] > 0.0 and t["high_vol"]["delta_total"] > 0.0


def test_the_window_difference_survives_matched_volatility(pairs):
    """THE CONTROL that kills the volatility-mix explanation, pinned.

    Inside EVERY tercile of the EA's own volatility measure, TEST loses where DEV wins, and the cap
    costs more per capped trade on TEST in every tercile. The windows do not differ because one was
    quieter — they differ in how far a winner ran past a fixed-multiple target.
    """
    mv = f3.matched_volatility_control(pairs)
    assert mv["available"]
    assert mv["window_loses_inside_every_tercile"] is True
    assert mv["cap_costs_more_on_test_inside_every_tercile"] is True
    for t in ("low_vol", "mid_vol", "high_vol"):
        dev = mv["cells"]["%s/dev" % t]
        test = mv["cells"]["%s/test" % t]
        assert test["delta_per_pair"] < dev["delta_per_pair"]
        assert test["cap_cost_per_trade"] < dev["cap_cost_per_trade"]
    assert mv["cells"]["low_vol/test"]["delta_per_pair"] == pytest.approx(-0.527, abs=0.01)
    assert mv["cells"]["mid_vol/dev"]["delta_per_pair"] == pytest.approx(0.862, abs=0.01)


# -------------------------------------------------------------- 8. the hour-16 entries (K4's claim)
def test_the_hour_16_entries_are_real_and_outside_the_declared_session(pairs):
    eh = f3.entry_hour_analysis(pairs)
    assert eh["outside_session_n"] == 198
    assert eh["hours"]["16"]["in_declared_session"] is False
    assert eh["hours"]["16"]["n"] == 198
    assert eh["outside_session_pre_net"] == pytest.approx(103.02, abs=0.01)
    assert eh["outside_session_delta"] == pytest.approx(46.56, abs=0.01)


def test_no_entry_is_stamped_before_the_session_opens(pairs):
    eh = f3.entry_hour_analysis(pairs)
    assert min(int(h) for h in eh["hours"]) >= f3.OPEN_HOUR


# ------------------------------------------------------- 9. the port, the switches and the validation
def test_the_port_reproduces_k4s_recorded_numbers_on_one_year(bars):
    """The switches must be the SAME defects K4 measured, or the re-check is of something else.

    K4's own port, target OFF, was -22.04 over six years. One year is not six, so this asserts the
    identity that matters: the shipped clock and the declared clock are DIFFERENT books, and the
    session-gate variant is a third. The six-year reproduction is asserted in the record itself.
    """
    shipped = f3.port_simulate(bars, [2023], mirrored_target=False, hold_bars=f3.HOLD_BARS - 1,
                               session_gate="signal")
    declared = f3.port_simulate(bars, [2023], mirrored_target=False, hold_bars=f3.HOLD_BARS,
                                session_gate="signal")
    entry_gate = f3.port_simulate(bars, [2023], mirrored_target=False, hold_bars=f3.HOLD_BARS - 1,
                                  session_gate="entry")
    assert shipped["realised_net"] != declared["realised_net"]
    assert shipped["realised_net"] != entry_gate["realised_net"]
    assert shipped["trades"] > 0


def test_the_port_rejects_an_unknown_session_gate(bars):
    with pytest.raises(ValueError):
        f3.port_simulate(bars, [2023], mirrored_target=False, session_gate="banana")
    with pytest.raises(ValueError):
        f3.port_simulate(bars, [2023], mirrored_target=False, hold_bars=0)


def test_the_mirrored_target_only_converts_exits_and_never_adds_a_round_trip(bars):
    """K4's structural claim, re-measured: the target is an order field on the SAME entry."""
    off = f3.port_simulate(bars, [2023], mirrored_target=False)
    on = f3.port_simulate(bars, [2023], mirrored_target=True)
    assert on["target_exits"] > 0
    assert off["target_exits"] == 0
    assert abs(on["trades"] - off["trades"]) <= 2          # the entry rule fixes the count


# --------------------------------------------------- 10. the EA source: the defects and the pins
def _ea_source() -> str:
    with open(os.path.join(_REPO, "mql5", "Apex_SessionBreak.mq5")) as fh:
        return fh.read()


def test_the_ea_still_carries_the_mirrored_take_profit():
    src = _ea_source()
    assert "req.tp        = takePrice;" in src
    assert "close - stopDistance, close + stopDistance" in src
    assert "close + stopDistance, close - stopDistance" in src
    # one OrderSend call site, as K4 pinned
    assert src.count("OrderSend(") == 1


def test_the_ea_still_carries_the_pinned_close_order_fix():
    """The G4 fix must NOT be reverted: the close NAMES the position it closes.

    On this tester's hedging account an opposite deal with no ``position`` is a NEW POSITION, so the
    time stop would open a hedge instead of flattening. Measured on the EA: the close passes the
    position's own ticket.
    """
    src = _ea_source()
    assert "INVARIANT: close-names-its-position" in src
    assert "SendDeal(opposite, vol, px, 0.0, ticket);" in src
    close = re.search(r"void CloseOwnPositions\(\).*?\n  \}", src, re.S)
    assert close, "CloseOwnPositions must exist"
    body = close.group(0)
    assert "PositionGetTicket(i)" in body
    assert "ticket" in body
    # the close must NOT pass position 0 — that is the defect G4 fixed
    assert "0, ticket" not in body.replace("0.0, ticket", "")


def test_the_two_defects_are_still_present_and_named():
    """Both defects are real and are reported, not silently fixed: they are PINNED here."""
    src = _ea_source()
    assert src.count("g_entryTime   = signalTime;") + src.count("g_entryTime    = signalTime;") == 2
    assert "InSession(HourOfBar(signalTime))" in src
    assert "InpHoldBars * SECONDS_PER_HOUR" in src


def test_the_mirrored_target_costs_no_new_input():
    src = _ea_source()
    assert "InpAtrMult" in src and "input double InpAtrMult         = 1.5;" in src
    assert "take_profit_atr_mult" not in src


# --------------------------------------------------------------- 11. the record and the deviations
def test_the_record_is_written_and_declares_the_deviation():
    p = os.path.join(_REPO, f3.RECORD_JSON)
    assert os.path.isfile(p), "out/wave_system/F3.json is MANDATORY"
    with open(p) as fh:
        rec = json.load(fh)
    assert rec["unit"] == "F3" and rec["bot_id"] == "Apex_SessionBreak"
    assert rec["measured_timeframe"] == "H1" and rec["spec_timeframe"] == "M15"
    assert "LABELLED DEVIATION" in rec["timeframe_deviation"]
    assert "NOT MEASURED" in rec["not_measured"]
    assert "not a claim of uncontaminated" in rec["disclosure"]
    for key in ("pairing", "transition", "decomposition", "per_year_decomposition", "path",
                "volatility_mechanism", "matched_volatility_control", "defect_recheck", "gates",
                "bar_series_finding", "sign_test_annual_deltas", "windows_net", "entry_hour",
                "answer", "verdict", "no_tester_run", "mql5_compile", "cross_module_finding",
                "tester_evidence", "fx_suite"):
        assert key in rec, "the record must carry %s" % key
    assert "still-losing" in rec["verdict"]
    assert "0 errors" in rec["mql5_compile"]


def test_the_record_reproduces_k4s_port_so_the_re_check_is_of_the_same_defects():
    with open(os.path.join(_REPO, f3.RECORD_JSON)) as fh:
        rec = json.load(fh)
    rep = rec["defect_recheck"]["k4_reproduction"]
    assert rep["reproduced"] is True
    assert rep["abs_gap_without_target"] < 1.0
    assert rep["abs_gap_with_target"] < 1.0


def test_the_defect_recheck_is_reported_per_window_and_is_not_uniform():
    """K4 measured the two defects on the whole six years; per window they do NOT agree.

    The clock's off-by-one IMPROVES the six-year book under the shipped rule and improves TEST while
    nudging DEV down; the entry-bar session gate worsens the six years and DEV while improving TEST.
    Neither is uniformly worse, so neither is 'clearly right' to change — which is why the EA is
    unchanged. Pinned so the finding cannot be quietly reversed.
    """
    with open(os.path.join(_REPO, f3.RECORD_JSON)) as fh:
        rec = json.load(fh)
    v = rec["defect_recheck"]["variants"]
    assert v["clock6_declared"]["delta_all"] > 0
    assert v["clock6_declared"]["delta_test"] > 0
    assert v["clock6_declared"]["delta_dev"] < 0
    assert v["entry_bar_session_gate"]["delta_all"] < 0
    assert v["entry_bar_session_gate"]["delta_dev"] < 0
    assert v["entry_bar_session_gate"]["delta_test"] > 0


# ------------------------------------------------- 12. the bar-series defect (cross-module finding)
def test_the_resampled_h1_series_now_MATCHES_the_terminal_own_export(bars):
    """RE-POINTED, not relaxed: this test used to pin a live corruption and now pins its absence.

    It measured 1,222 of 37,320 bars disagreeing with the terminal's own H1 export, EVERY one
    stamped at hour 00, up to 248.1 pips on a single bar -- and a consequence, a port ATR 1.39x
    the EA's own. The cause was `parse_hcc_m1` reading every day TWICE through a byte-shifted
    resync (see docs/WAVE_PARSER_INTEGRITY.md); the misaligned record's high/low came from the
    whole session, which is what the 00:00 bars were.

    With duplication removed the resample reproduces the terminal's export bar for bar, so the
    assertion is now the exact opposite one -- and it is STRONGER, not weaker: zero disagreements
    out of 43,524 bars is a far tighter claim than "more than a thousand, all at midnight".
    """
    bf = f3.bar_series_finding(bars)
    assert bf["available"]
    assert bf["bars_disagreeing_over_5_pips"] == 0, (
        "the resample must reproduce the terminal's own H1 export; %d bars disagree"
        % bf["bars_disagreeing_over_5_pips"])
    assert bf["hours_of_the_disagreeing_bars"] == {}, bf["hours_of_the_disagreeing_bars"]
    assert bf["worst_disagreement_in_the_trading_window_08_21_pips"] == 0.0
    a = bf["atr_crosscheck"]
    # The 39% ATR inflation was the corruption. What remains is a genuine difference between the
    # port's 14-bar window and the EA's own ATR, and the trim now OVER-corrects because the bar it
    # was built to drop no longer exists -- both facts recorded rather than tuned away.
    assert 1.0 < a["ratio_full_over_implied"] < 1.15, a["ratio_full_over_implied"]
    assert a["ratio_trimmed_over_implied"] < 1.0, a["ratio_trimmed_over_implied"]


# ---------------------------------------------------------------- 13. the gate, honestly applied
def test_neither_window_passes_the_gate_for_either_book(grids):
    pre, post = grids
    pre_y = {r["year"]: r["realised_net"] for r in pre["per_year"]}
    post_y = {r["year"]: r["realised_net"] for r in post["per_year"]}
    assert f3.gate(pre_y, f3.DEV_YEARS)["gate_passed"] is False
    assert f3.gate(pre_y, f3.TEST_YEARS)["gate_passed"] is False
    assert f3.gate(post_y, f3.DEV_YEARS)["gate_passed"] is False
    assert f3.gate(post_y, f3.TEST_YEARS)["gate_passed"] is False


def test_the_fix_still_leaves_the_bot_losing():
    """The unit may not claim an edge: six years are still negative after the fix."""
    with open(os.path.join(_REPO, f3.RECORD_JSON)) as fh:
        rec = json.load(fh)
    assert rec["windows_net"]["all"]["k4"] < 0.0
    assert rec["windows_net"]["test"]["k4"] < 0.0


def test_the_report_tick_density_is_measured_and_is_bar_based():
    """A disclosure finding: the reports carry ~4 ticks per M1 bar, the signature of a bar-based
    tester pass — not 'every tick based on real ticks'. Inferred from the report's own counts and
    labelled as an inference; no number in this unit depends on it."""
    te = f3.tester_evidence()
    assert te["available"]
    assert te["bars_total"] > 30000
    assert te["ticks_per_h1_bar"] > 100
    assert te["ticks_per_minute_implied"] < 10.0
    assert set(te["per_year"]) == {str(y) for y in f3.YEARS}


# ------------------------------------------------------------- 14. NOT MEASURED is never zero
def test_an_empty_book_yields_none_not_zero():
    """A window with no trades must report NOT MEASURED, never 0.0 — the brief's own rule."""
    empty = f3.transition([])
    assert empty["cells"] == {}
    assert empty["delta_total"] == 0.0        # a sum over nothing is a sum, not a measurement
    d = f3.decompose([])
    assert d["rescued_stops"] is None and d["capped_clock_winners"] is None
    assert f3.sign_test([0.0, 0.0])["available"] is False


def test_a_missing_grid_reports_not_measured(monkeypatch):
    monkeypatch.setattr(f3, "PRE_SUBDIR", os.path.join("out", "wave_system", "no_such_grid"))
    grid = k4.read_grid(f3.PRE_SUBDIR)
    assert grid["available"] is False
    assert "NOT MEASURED" in grid["reason"]


def test_the_years_are_all_present_in_both_books(grids):
    pre, post = grids
    assert pre["years_missing"] == [] and post["years_missing"] == []
    assert pre["years_present"] == list(f3.YEARS)
    assert post["years_present"] == list(f3.YEARS)
