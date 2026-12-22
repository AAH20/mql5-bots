"""G6 — the harness stop-fill phantom: test-first, then the fix, then the re-measurement.

THE DEFECT (in the HARNESS, not the bot)
----------------------------------------
`harness.evaluate.run_e2e` managed an open position against the bar's low/high and, on a stop
touch, exited at `pos.stop` UNCONDITIONALLY — with no check that the fill was on the correct
side of the stop. A long that GAPPED PAST its stop (the bar OPENED below the stop) was therefore
booked at `pos.stop`, i.e. `stop - entry` — a GAIN on a losing trade.

MEASURED CONSEQUENCE (WAVE_FIX unit F6, real FRED SP500 daily series, TEST 2023-2024):
    85 of 138 stop exits were 'winners'; the phantom gains were 248.9% of the entire reported
    net. A zero-drift GBM and a TIME-REVERSED series BOTH 'profited' under this model and BOTH
    lost under a realised one.

THE FIX (this unit, `harness/evaluate.py`)
------------------------------------------
A stop is a MARKET order. If the bar OPENED beyond the stop, the fill is the bar's OPEN;
otherwise the fill is the stop price. For the exit fill `F`:

    long  (stop below the entry):  F = min(pos.stop, bar.open)
    short (stop above the entry):  F = max(pos.stop, bar.open)

So a stop can NEVER fill better than the stop price, and a gap is paid at the open. The change
is surgical: when no bar opens beyond its stop the fill is byte-identical to the old model.

DISCLOSURE (required): no window in this programme is virgin. The FRED SP500 series has been
read by earlier waves; the protocol is a DISCIPLINE, not a claim of uncontaminated data.

Every assertion below is a measurement, not a restatement of prose.
"""
from __future__ import annotations

import math

import pytest

from harness.evaluate import run_e2e
from mql5bots.core import Bar, Decision, RiskLimits


# --------------------------------------------------------------------------- probes


class _Probe:
    """Emit exactly ONE entry at a chosen bar, then never again. A probe, not a strategy."""

    name = "probe"
    limits = RiskLimits()
    requires_intrabar_range = False
    side = "buy"
    stop = None
    emit_index = 1          # emit when len(history) == emit_index (bar index)

    def __init__(self):
        self._emitted = False

    def on_bar(self, bar, history, account):
        if self._emitted or len(history) != self.emit_index:
            return Decision(action="hold")
        self._emitted = True
        return Decision(action=self.side, lots=1.0, stop=self.stop)

    def params(self):
        return {}

    def set_params(self, params):
        return None


class _GapBuyProbe(_Probe):
    """ONE long whose stop (60) sits ABOVE the next bar's open (50) — a gapped-down entry."""

    name = "gap_buy_probe"
    side = "buy"
    stop = 60.0
    emit_index = 1


class _GapSellProbe(_Probe):
    """ONE short whose stop (160) sits BELOW the bar's open (200) — a gapped-up entry."""

    name = "gap_sell_probe"
    side = "sell"
    stop = 160.0
    emit_index = 1


class _WrongSideLongProbe(_Probe):
    """A long with its stop permanently on the WRONG side (60 above an entry of 50).

    Re-enters whenever flat, so it exercises the invariant many times: a long whose stop is
    above its entry can never book a profit.
    """

    name = "wrong_side_long_probe"
    side = "buy"
    stop = 60.0

    def on_bar(self, bar, history, account):
        if not history:
            return Decision(action="hold")
        return Decision(action="buy", lots=1.0, stop=self.stop)

    def params(self):
        return {}

    def set_params(self, params):
        return None


def _flat_bars(closes):
    return [Bar(time=1_760_000_000 + i * 86_400, open=c, high=c, low=c, close=c, tick_volume=1.0)
            for i, c in enumerate(closes)]


def _probe_bars():
    """100 -> 50 -> 50 -> 50. The probe enters on bar 1, so the fill is bars[2].open == 50."""
    return _flat_bars((100.0, 50.0, 50.0, 50.0))


def _gap_up_bars():
    """100 -> 150 -> 150 -> 200. The probe enters on bar 1; the fill is bars[2].open == 150."""
    return _flat_bars((100.0, 150.0, 150.0, 200.0))


# --------------------------------------------------- (1) the minimal reproducers (RED first)


def test_a_long_that_gaps_past_its_stop_is_not_paid():
    """A long entered at 50 with its stop at 60 must book a LOSS, never `60 - 50`.

    Old model: exit at `pos.stop` = 60 -> pnl +9.70 (a gain on a stopped-out long).
    Fixed model: the bar OPENED at 50, beyond the stop, so the fill is 50 -> pnl -0.30.
    """
    res = run_e2e(_GapBuyProbe, _probe_bars(), spread=0.30)
    assert res.trades == 1
    assert res.pnls[0] < 0.0, "a stopped-out long booked a GAIN: %r" % (res.pnls[0],)
    assert abs(res.pnls[0] - (-0.30)) < 1e-9


def test_a_short_that_gaps_past_its_stop_pays_the_gap():
    """A short entered at 150 with its stop at 160 must pay the OPEN (200), not the stop.

    Old model: exit at 160 -> -10.30. Fixed model: the bar opened at 200, beyond the stop,
    so the fill is 200 -> -50.30.
    """
    res = run_e2e(_GapSellProbe, _gap_up_bars(), spread=0.30)
    assert res.trades == 1
    assert abs(res.pnls[0] - (-50.30)) < 1e-9, "short gap not paid at the open: %r" % (res.pnls[0],)


def test_a_gapped_stop_fills_at_the_open_not_at_the_stop_price():
    """The exit price, recovered from the pnl, is the bar's OPEN — never better than the stop."""
    res = run_e2e(_GapBuyProbe, _probe_bars(), spread=0.30)
    entry, stop, cost = 50.0, 60.0, 0.30
    implied_exit = res.pnls[0] + cost + entry        # long: pnl = (exit - entry) - cost
    assert abs(implied_exit - 50.0) < 1e-9, "exit was %r, expected the open 50.0" % implied_exit
    assert implied_exit <= stop + 1e-12


def test_a_stop_is_never_filled_better_than_the_stop_price():
    """Aggregate invariant: a long whose stop is permanently on the wrong side cannot win."""
    bars = _flat_bars([100.0] + [50.0] * 10)
    res = run_e2e(_WrongSideLongProbe, bars, spread=0.30)
    assert res.trades > 1
    assert all(p < 0.0 for p in res.pnls), res.pnls
    assert res.metrics["hit_rate"] == 0.0
    assert res.metrics["total_return"] < 0.0


# --------------------------------------------------- (2) the fix is SURGICAL


def test_a_normal_stop_still_fills_at_the_stop_price():
    """When the bar does NOT open beyond the stop, the fill is unchanged: exactly the stop.

    Entry 100, stop 90; the exit bar opens at 95 (correct side) and dips to 85. The stop is
    touched intrabar, so the fill is the stop price 90 -> pnl -10.30. This must be identical
    before and after the fix.
    """
    bars = _flat_bars((100.0, 100.0, 100.0))
    bars.append(Bar(time=1_760_000_000 + 3 * 86_400, open=95.0, high=98.0, low=85.0, close=95.0,
                    tick_volume=1.0))

    class _NormalStopProbe(_Probe):
        name = "normal_stop_probe"
        side = "buy"
        stop = 90.0
        emit_index = 1

    res = run_e2e(_NormalStopProbe, bars, spread=0.30)
    assert res.trades == 1
    assert abs(res.pnls[0] - (-10.30)) < 1e-9, res.pnls[0]


def test_no_gap_means_no_change_versus_the_unfixed_mirror():
    """The fix changes NOTHING when no bar opens beyond its stop.

    `mql5bots.respec.quote_ladder.simulate` (WAVE_FIX unit F6) mirrors the OLD harness fill
    model. On a series with no stop gaps, the corrected `run_e2e` must reproduce it exactly —
    which is what makes this a surgical fix rather than a re-modelling.
    """
    ql = pytest.importorskip("mql5bots.respec.quote_ladder")
    bars = _flat_bars((100.0, 100.0, 100.0, 100.0, 100.0, 100.0))

    class _NoGapProbe(_Probe):
        name = "no_gap_probe"
        side = "buy"
        stop = 90.0
        emit_index = 1

    e2e = run_e2e(_NoGapProbe, bars, spread=0.30)
    old = ql.simulate(_NoGapProbe, bars, cost_abs_per_side=0.30)
    assert e2e.trades == len(old.trades)
    assert e2e.metrics["total_return"] is not None
    assert abs(e2e.metrics["total_return"] - old.total_return) < 1e-9


# --------------------------------------------------- (3) the re-measurement on real data


@pytest.fixture(scope="module")
def g6_protocol():
    """The whole G6 protocol over the real FRED SP500 series, run once. Deterministic."""
    from mql5bots.respec.g6_quote_ladder import run_protocol
    return run_protocol(verbose=False)


def test_corrected_extractor_is_run_e2e(g6_protocol):
    """The re-measurement is only admissible if the extractor IS the corrected gate."""
    vc = g6_protocol["extractor_check"]
    assert vc["trades_match"] is True
    assert vc["return_match"] is True
    assert vc["pnls_match"] is True


def test_the_minimal_defect_flips_from_gain_to_loss(g6_protocol):
    """The same probe: +9.40 (round-trip) under the old model, -0.60 under the corrected one."""
    d = g6_protocol["defect_reproducer"]
    assert d["old_booked_a_gain"] is True
    assert abs(d["old_model_net_pnl"] - 9.40) < 1e-9
    assert d["corrected_booked_a_gain"] is False
    assert abs(d["corrected_net_pnl"] - (-0.60)) < 1e-9
    assert abs(d["run_e2e_total_return"] - d["corrected_total_return"]) < 1e-9


def test_the_discrepancy_is_resolved_on_the_test_window(g6_protocol):
    """F6's +11.56% PASS was the phantom; the corrected engine says the re-spec FAILS.

    This is the honest resolution of the discrepancy the brief demanded: the OLD harness fill
    model PASSES the frozen re-spec on TEST with a 248.9% phantom, and the CORRECTED engine —
    which cannot pay a gap — fails it at the 20% drawdown halt.
    """
    tr = g6_protocol["measurements"]["TEST-respec"]
    # F6's finding, reproduced exactly: a positive net whose phantom EXCEEDS the whole net.
    assert tr["old_net"] > 0.0
    assert tr["old_phantom"]["stop_exits_that_won"] > 0
    assert tr["old_phantom"]["phantom_share_of_net"] > 1.0
    # the corrected engine: NO phantom stop win is possible, and the re-spec fails the gate.
    assert tr["corrected_phantom"]["stop_exits_that_won"] == 0
    assert tr["corrected_net"] < 0.0
    assert tr["corrected_gate"]["gate_passed"] is False


def test_controls_do_not_profit_on_the_corrected_engine(g6_protocol):
    """A zero-drift GBM and a TIME-REVERSED series profit under the old model, lose under the fix."""
    controls = {c["control"]: c for c in g6_protocol["controls"]}
    assert set(controls) == {"reversed series", "zero-drift GBM"}
    for c in controls.values():
        assert c["old_net"] > 0.0          # the phantom paid a market-neutral rule
        assert c["corrected_net"] < 0.0    # the corrected engine does not


def test_the_baseline_is_not_measured_and_the_verdict_is_not_fixed(g6_protocol):
    """The unmodified bot still makes 0 trades, so `fixed` is unreachable and NOT claimed."""
    b = g6_protocol["baseline_unmodified"]
    assert b["trades"] == 0
    assert b["total_return"] is None       # NOT MEASURED, never 0.0
    assert g6_protocol["verdict"] == "still-losing"


def test_the_record_is_written_with_the_required_fields():
    """A MISSING RECORD FAILS THE UNIT: `out/wave_fix2/G6.json` must exist and carry the facts."""
    import json
    import os
    from mql5bots.respec.g6_quote_ladder import RECORD_JSON
    assert os.path.exists(RECORD_JSON), "the G6 record is missing: %s" % RECORD_JSON
    with open(RECORD_JSON, "r", encoding="utf-8") as fh:
        rec = json.load(fh)
    for key in ("unit", "bot_id", "defect", "fix", "test_old_model", "test_corrected_engine",
                "verdict", "disclosure", "baseline_unmodified"):
        assert key in rec, "the record is missing %r" % key
    assert rec["unit"] == "G6"
    assert rec["test_old_model"]["net"] > 0.0
    assert rec["test_corrected_engine"]["net"] < 0.0
    assert rec["test_corrected_engine"]["phantom"]["stop_exits_that_won"] == 0

