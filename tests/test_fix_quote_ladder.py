"""F6 — Apex_QuoteLadder: the zero-trade defect, the fix, the attribution, the record.

Every assertion here is a MEASUREMENT on the real FRED SP500 daily series (or on a deterministic
probe built for the purpose), not a restatement of prose. The heavy protocol runs once per session
and is reused, because it is deterministic.

Order of the tests mirrors the unit's order of work:
  1-3  the zero-trade defect and its arithmetic cause
  4    the fix makes the bot fire, with no parameter changed
  5    the extractor IS `run_e2e` (or the attribution would mean nothing)
  6-7  the harness's stop-fill defect, with a minimal reproducer
  8    the attribution: exactly ONE feature separates on DEV
  9-12 the pre-registration discipline
  13   the honest conclusion, asserted so it cannot be quietly softened
"""
from __future__ import annotations

import pytest

from harness.evaluate import run_e2e
from harness.feature_separation import separation
from harness.fix_contract import (AlreadyPreRegistered, NotPreRegistered, ReSpec, WindowOverlap)
from mql5bots.core import Bar, Decision, RiskLimits
from mql5bots.quote_ladder import QuoteLadder
from mql5bots.respec import quote_ladder as ql


# --------------------------------------------------------------------------- fixtures


@pytest.fixture(scope="module")
def protocol():
    """The whole F6 protocol, run once. Deterministic, so reuse is safe."""
    return ql.run_protocol(verbose=False)


@pytest.fixture(scope="module")
def real_bars():
    return ql.load_daily_bars()


@pytest.fixture(scope="module")
def dev_bars():
    return ql.load_daily_bars(start=ql.DEV_WINDOW[0], end=ql.DEV_WINDOW[1])


def _flat(bars):
    return all(b.high == b.low for b in bars)


# --------------------------------------------------------- 1-3 the zero-trade defect


def test_real_daily_series_is_close_only(real_bars):
    """The premise: FRED's one-value-per-day series has NO intrabar range on any bar."""
    assert len(real_bars) > 2000
    assert _flat(real_bars)


def test_reference_never_fires_on_real_daily_data(real_bars):
    """Reproduce the measured result: ZERO trades, and NOT MEASURED rather than 0.00%."""
    res = run_e2e(QuoteLadder, real_bars)
    assert res.trades == 0
    assert res.metrics["measurable"] is False
    assert res.metrics["total_return"] is None          # None, never a fabricated 0.0
    assert "flat bar series" in res.metrics["not_measured_reason"]


def test_zero_trades_is_arithmetic_not_market_conditions(real_bars):
    """The runnable check: on EVERY bar where an entry is considered, BOTH sides are impossible.

    With no position held, `inventory == 0`, so `reservation == bar.close` and therefore
    `bid = close - spread/2 < close = low` and `ask = close + spread/2 > close = high`.
    """
    diag = ql.diagnose_zero_trades(real_bars)
    assert diag["bars_where_entry_considered"] > 2000
    assert diag["bars_where_both_sides_unsatisfiable"] == diag["bars_where_entry_considered"]
    assert diag["unsatisfiable_share"] == 1.0
    for s in diag["sample"]:
        assert s["bid"] < s["low"]           # the bid is BELOW the bar's low: unreachable
        assert s["ask"] > s["high"]          # the ask is ABOVE the bar's high: unreachable
        assert s["bid_minus_low"] < 0.0
        assert s["high_minus_ask"] < 0.0


def test_probe_shows_the_gap_is_exactly_half_the_ladder_spread(real_bars):
    """The unsatisfiable gap is `spread/2` — a strictly positive number, so it never closes."""
    diag = ql.diagnose_zero_trades(real_bars[:200])
    for s in diag["sample"]:
        gap = s["low"] - s["bid"]
        assert gap > 0.0
        assert abs(s["ask"] - s["high"] - gap) < 1e-9     # symmetric: ask overshoots by the same


# --------------------------------------------------------- 4 the fix


def test_the_fix_makes_the_bot_fire(real_bars):
    """The fixed ladder trades on the very series the reference could not trade at all.

    RE-POINTED BY WAVE_FIX2 UNIT G6 (the harness stop-fill fix). F6 pinned `fixed.trades > 1000`
    against the UNFIXED harness, which paid every gap that crossed a stop: those phantom gains
    kept the equity curve rising, so the run never reached its own 20% drawdown limit and fired
    1,580 times. With the stop filled on the correct side (G6) the same rule LOSES, so
    `gate.hard_gate()` halts trading once drawdown reaches 20% and the count falls to 386. The
    count is a CONSEQUENCE of the corrected, losing P&L — the defect being tested here (the bot
    now fires at all) is unchanged, so the assertion is `> 0` plus the honest sign of the net.
    """
    ref = run_e2e(QuoteLadder, real_bars)
    fixed = run_e2e(ql.QuoteLadderFixed, real_bars)
    assert ref.trades == 0
    assert fixed.trades > 0                       # it fires, on the series it could not trade
    assert fixed.metrics["total_return"] < 0.0    # and under the corrected fill model it loses
    assert fixed.metrics["measurable"] is True


def test_the_fix_changes_no_parameter(real_bars):
    """A logic fix, not a tuning: every ladder parameter keeps its reference value."""
    ref, fixed = QuoteLadder(), ql.QuoteLadderFixed()
    assert ref.params() == fixed.params()
    for k in ("inventory_cap", "min_spread", "gamma", "k"):
        assert getattr(ref, k) == getattr(fixed, k)


def test_the_fix_removes_the_same_bar_look_ahead(real_bars):
    """The reference quotes off the bar it then tests; the fix quotes off the last COMPLETED bar.

    Instrumented directly: on a close-only series the reference's fill test can never be true,
    while the fixed test is a close-cross that IS true on some bars.
    """
    hist: list = []
    ref_true = fixed_true = 0
    ref = QuoteLadder()
    fixed = ql.QuoteLadderFixed()
    acct = ql.AccountState(balance=10_000.0, equity=10_000.0, day_start_equity=10_000.0,
                           positions=[], peak_equity=10_000.0)
    for bar in real_bars[:400]:
        if hist:
            sigma = QuoteLadder._sigma_estimate(hist)
            q_same = ref.quote(mid=bar.close, inventory=0.0, sigma=sigma, horizon=0.5)
            if bar.low <= q_same["bid"] or bar.high >= q_same["ask"]:
                ref_true += 1
            if fixed.on_bar(bar, hist, acct).action in ("buy", "sell"):
                fixed_true += 1
        hist.append(bar)
    assert ref_true == 0
    assert fixed_true > 0


# --------------------------------------------------------- 5 the extractor


def test_extractor_reproduces_run_e2e_exactly(real_bars):
    """If the extractor diverged from the gate, every attribution number would be meaningless.

    RE-POINTED BY WAVE_FIX2 UNIT G6. F6's `simulate` mirrors the OLD (unfixed) fill model, so
    after G6 corrected `run_e2e` the two no longer agree — the difference IS the phantom. The
    equality is therefore asserted against the CORRECTED extractor (`g6_quote_ladder`), and the
    stale mirror is shown to OVERSTATE the gate, which is the point of the fix.
    """
    stale = ql.verify_extractor(ql.QuoteLadderFixed, real_bars)
    assert (stale["trades_match"] is False) or (stale["return_match"] is False)
    assert stale["e2e_total_return"] < stale["sim_total_return"]      # old mirror overstates

    from mql5bots.respec.g6_quote_ladder import verify_corrected_extractor
    vc = verify_corrected_extractor(ql.QuoteLadderFixed, real_bars)
    assert vc["trades_match"] is True
    assert vc["return_match"] is True
    assert vc["pnls_match"] is True


def test_extractor_requires_exactly_one_cost_convention(dev_bars):
    with pytest.raises(ValueError):
        ql.simulate(ql.QuoteLadderFixed, dev_bars)
    with pytest.raises(ValueError):
        ql.simulate(ql.QuoteLadderFixed, dev_bars, cost_abs_per_side=0.3,
                    cost_bps_per_side=22.185)


# --------------------------------------------------------- 6-7 the harness stop-fill defect


class _GapBuyProbe:
    """Emits ONE long whose stop sits ABOVE the next bar's open — a gapped entry.

    Not a strategy; a probe. It exists to expose a fill-model defect in the FROZEN harness.
    """

    name = "gap_buy_probe"
    limits = RiskLimits()
    requires_intrabar_range = False

    def __init__(self):
        self._done = False

    def on_bar(self, bar, history, account):
        if self._done or not history:
            return Decision(action="hold")
        self._done = True
        return Decision(action="buy", lots=1.0, stop=60.0)      # entry will be 50.0

    def params(self):
        return {}

    def set_params(self, params):
        return None


def _probe_bars():
    return [Bar(time=1_760_000_000 + i * 86_400, open=c, high=c, low=c, close=c, tick_volume=1.0)
            for i, c in enumerate((100.0, 50.0, 50.0, 50.0))]


def test_harness_no_longer_books_a_phantom_profit_when_the_fill_gaps_past_the_stop():
    """THE DEFECT, minimised — and now REPAIRED: a long entered at 50 with its stop at 60 LOSES.

    A long cannot profit by being stopped out. F6 measured the defect here and reported it
    unrepaired (it did not own `harness/evaluate.py`). WAVE_FIX2 UNIT G6 fixed it: a stop now
    fills at `min(pos.stop, bar.open)` for a long, so a bar that OPENED beyond the stop fills at
    that open. The same probe now books `-0.30` (zero price move, one cost leg) instead of
    `+9.70`. The old expectation is kept in the message so the reversal is visible, not silent.
    """
    res = run_e2e(_GapBuyProbe, _probe_bars(), spread=0.30)
    assert res.trades == 1
    assert res.pnls[0] < 0.0                     # NO LONGER a GAIN on a stopped-out long
    assert abs(res.pnls[0] - (-0.30)) < 1e-9
    assert abs(res.pnls[0] - 9.70) > 1e-9        # the F6 phantom value is gone


def test_realised_stop_model_removes_the_phantom_and_keeps_the_costs():
    """With the strict stop the same trade books `-2 x cost` — the market truth."""
    sim = ql.simulate(_GapBuyProbe, _probe_bars(), cost_abs_per_side=0.30, strict_stop=True)
    assert len(sim.trades) == 1
    assert sim.trades[0].exit_reason == "stop_gap"
    assert abs(sim.trades[0].net_pnl - (-0.60)) < 1e-9
    assert sim.trades[0].net_pnl < 0.0


def test_strict_stop_changes_nothing_when_the_stop_is_on_the_correct_side(real_bars):
    """The correction is surgical: it removes phantom STOP WINS and touches nothing else.

    It does not claim an identical trade list — closing a position immediately changes the timing
    of everything after it — only that no stopped-out long can ever show a profit again.
    """
    loose = ql.simulate(ql.QuoteLadderFixed, real_bars[:400], cost_abs_per_side=0.30)
    strict = ql.simulate(ql.QuoteLadderFixed, real_bars[:400], cost_abs_per_side=0.30,
                         strict_stop=True)
    loose_phantom = [t for t in loose.trades if t.exit_reason == "stop" and t.net_pnl > 0.0]
    strict_phantom = [t for t in strict.trades if t.exit_reason == "stop" and t.net_pnl > 0.0]
    assert loose_phantom                      # the defect is present in the loose run
    assert strict_phantom == []               # and gone under the realised model
    assert all(t.net_pnl <= 0.0 for t in strict.trades if t.exit_reason == "stop_gap")


def test_the_phantom_dominates_the_loose_net_on_test(protocol):
    """On TEST the harness model's whole net is phantom: the share exceeds 100%."""
    ph = protocol["test_loose"]["phantom"]
    assert ph["stop_exits"] > 0
    assert ph["stop_exits_that_won"] > 0
    assert ph["phantom_net"] > ph["total_net"] > 0.0
    assert ph["phantom_share_of_net"] > 1.0


def test_the_controls_win_under_the_loose_model_and_lose_under_the_realised_one(protocol):
    """The falsification, on the TEST window: no drift to harvest, yet the loose model profits.

    A market-neutral spread-capture rule must not earn money on a zero-drift random walk, nor on
    the same series run backwards. It does on both under the harness's fill model, and on neither
    under the realised one.
    """
    ctrl = {(c["control"], c["model"]): c for c in protocol["test_controls"]}
    assert ctrl[("zero-drift GBM", "loose")]["net"] > 0.0
    assert ctrl[("reversed series", "loose")]["net"] > 0.0
    assert ctrl[("zero-drift GBM", "realised")]["net"] < 0.0
    assert ctrl[("reversed series", "realised")]["net"] < 0.0


# --------------------------------------------------------- 8 attribution


def test_exactly_one_feature_separates_on_dev(protocol):
    """`touch_dist_bps` is the ONLY feature with |AUC-0.5| >= 0.10 on the harness-model DEV run."""
    rows = {r["feature"]: r for r in protocol["dev_loose"]["separation"]}
    assert rows["touch_dist_bps"]["auc"] is not None
    assert abs(rows["touch_dist_bps"]["auc"] - 0.5) >= 0.10
    for name, r in rows.items():
        if name in ("touch_dist_bps", "inventory"):
            continue
        assert r["auc"] is not None
        assert abs(r["auc"] - 0.5) < 0.10, name
    assert rows["inventory"]["auc"] is None              # no variation -> NOT MEASURED


def test_separation_reports_not_measured_rather_than_zero(dev_bars):
    """A constant feature is NOT MEASURED. `None`, never 0.0 or 0.5."""
    rows = [{"const": 1.0, "varies": float(i)} for i in range(6)]
    rep = separation(rows, [True, False, True, False, True, False])
    assert rep["const"].auc is None
    assert rep["varies"].auc is not None
    assert rep["const"].separates() is False


def test_separation_refuses_a_length_mismatch(dev_bars):
    with pytest.raises(ValueError):
        separation([{"a": 1.0}], [True, False])


def test_inventory_is_inert_at_the_reference_sizing():
    """A finding: lots=1.0 against cap=5.0 means the inventory control NEVER engages."""
    strat = ql.QuoteLadderFixed()
    assert strat.inventory_cap == 5.0
    assert 1.0 < strat.inventory_cap                  # one position can never reach the cap
    for _ in range(50):
        strat.on_bar(Bar(time=1, open=1.0, high=1.0, low=1.0, close=1.0), [], ql.AccountState(
            balance=1.0, equity=1.0, day_start_equity=1.0, positions=[], peak_equity=1.0))
    assert strat.stats()["closed_cap"] == 0
    assert strat.stats()["blocked_cap"] == 0


# --------------------------------------------------------- 9-12 pre-registration


def test_record_is_pre_registered_and_derives_its_own_verdict(protocol):
    rec = protocol["respec"]
    assert isinstance(rec, ReSpec)
    assert rec.is_pre_registered()
    assert rec.attribution["chosen_feature"] == "touch_dist_bps"
    assert rec.test_result().gate_passed is False
    assert rec.verdict() == "still-losing"            # derived, never declared


def test_test_window_cannot_be_read_before_the_freeze():
    rec = ReSpec(bot_id="probe", dev=("2019-01-01", "2022-12-31"),
                 test=("2023-01-01", "2024-12-31"))
    with pytest.raises(NotPreRegistered):
        rec.test_result()
    with pytest.raises(NotPreRegistered):
        rec.record_test(total_return=1.0)
    rec.pre_register(rule="r", attribution={"separation": {"f": {"auc": 0.7}}})
    with pytest.raises(AlreadyPreRegistered):
        rec.pre_register(rule="again")


def test_attribution_without_measured_separation_is_refused():
    rec = ReSpec(bot_id="probe", dev=("2019-01-01", "2022-12-31"),
                 test=("2023-01-01", "2024-12-31"))
    with pytest.raises(NotPreRegistered):
        rec.pre_register(rule="r", attribution={"separation": None})


def test_overlapping_windows_are_refused():
    with pytest.raises(WindowOverlap):
        ReSpec(bot_id="probe", dev=("2019-01-01", "2022-12-31"),
               test=("2022-01-01", "2024-12-31"))


def test_verdict_is_derived_from_the_measurement_not_from_intent():
    rec = ReSpec(bot_id="probe", dev=("2019-01-01", "2022-12-31"),
                 test=("2023-01-01", "2024-12-31"))
    rec.pre_register(rule="r", attribution={"separation": {"f": {"auc": 0.7}}})
    rec.record_test(total_return=-0.05, gate_passed=False)
    assert rec.verdict() == "still-losing"
    rec2 = ReSpec(bot_id="probe2", dev=("2019-01-01", "2022-12-31"),
                  test=("2023-01-01", "2024-12-31"))
    rec2.pre_register(rule="r", attribution={"separation": {"f": {"auc": 0.7}}})
    rec2.record_test(total_return=0.05, gate_passed=False)
    assert rec2.verdict() == "improved-not-passing"


# --------------------------------------------------------- 13 the honest conclusion


@pytest.mark.e2e
def test_loose_model_would_have_passed_but_the_realised_net_fails(protocol):
    """Both readings, held at once. The record carries the REALISED one."""
    loose, realised = protocol["test_loose"], protocol["test_realised"]
    assert loose["gate_passed"] is True                   # the harness model says PASS
    assert loose["total_return"] > 0.0
    assert realised["gate_passed"] is False               # the realised net says FAIL
    assert realised["total_return"] < 0.0
    assert realised["years_positive"] == 0


def test_the_port_was_not_done_because_the_gate_was_not_cleared(protocol):
    assert protocol["verdict"] == "still-losing"
    assert protocol["respec"].test_result().gate_passed is False


def test_cost_model_is_the_measured_mean_not_the_flat_rate():
    assert ql.MEASURED_COST_BPS == pytest.approx(22.185)
    assert ql.MEASURED_COST_BPS / ql.FLAT_COST_BPS_SWEPT == pytest.approx(4.437)
