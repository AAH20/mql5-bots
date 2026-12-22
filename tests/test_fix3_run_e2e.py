"""M2 — `harness.evaluate.run_e2e` cannot score FX. Written BEFORE the fix (TDD).

THE DEFECT (found by WAVE_FIX3 unit F1)
---------------------------------------
`run_e2e` booked `pnl = direction * (price - entry) * lots` — a bare PRICE difference, with no
contract multiplier. For a 5-digit FX major one lot is 100,000 units, so a 100-pip EURUSD move
(1.0800 -> 1.0900) is $1,000, not $0.01. Every FX number the harness ever produced was therefore
~100,000x too small, and because the price term had collapsed to nothing, the ONE term that still
had a magnitude — the flat `spread=0.30` default — silently became the entire result. F1 measured
EURUSD with `spread=0.00` at -$0.13 over 1,470 trades, and the same book at `spread=0.30` at
-8.8%: the "cost" WAS the -8.8%.

THE FIX (this unit, `harness/evaluate.py`)
------------------------------------------
1. `contract_size` — a units-per-lot multiplier. P&L and the spread leg are BOTH multiplied by it,
   so every figure lands in ACCOUNT CURRENCY. It defaults to 1.0, which is byte-identical to the
   old behaviour, so no existing measurement moves and no mirror loses parity.
2. `FX_CONTRACT_SIZE = 100_000.0` — the declared EURUSD (and every 5-digit major) contract size.
3. The spread is no longer silently defaulted when FX pricing is declared. `spread=None` with
   `contract_size != 1.0` raises `ConfigError`: the caller must say what the spread is. A silent
   flat `0.30` on EURUSD is a 3,000-pip spread, and a default that manufactures the result is not
   a cost model.

DISCLOSURE: no window in this programme is virgin. These probes are deterministic synthetic bars
built to expose the arithmetic; they make no market claim.
"""
from __future__ import annotations

import pytest

from harness.evaluate import FX_CONTRACT_SIZE, run_e2e
from mql5bots.core import Bar, ConfigError, Decision, RiskLimits

_T0 = 1_760_000_000


# --------------------------------------------------------------------------- probes & bars


class _OneShotProbe:
    """Emit exactly ONE entry at `emit_index`, then never again. A probe, not a strategy."""

    name = "one_shot_probe"
    limits = RiskLimits()
    requires_intrabar_range = False
    side = "buy"
    stop = None
    take = None
    emit_index = 1

    def __init__(self):
        self._emitted = False

    def on_bar(self, bar, history, account):
        if self._emitted or len(history) != self.emit_index:
            return Decision(action="hold")
        self._emitted = True
        return Decision(action=self.side, lots=1.0, stop=self.stop, take=self.take)

    def params(self):
        return {}

    def set_params(self, params):
        return None


def _bar(i, o, h, l, c):
    return Bar(time=_T0 + i * 86_400, open=o, high=h, low=l, close=c, tick_volume=1.0)


def _flat(i, c):
    return _bar(i, c, c, c, c)


class _StopProbe(_OneShotProbe):
    """One long, entry 100 (bars[2].open), stopped at 95 and filled at the stop price."""

    name = "stop_probe"
    stop = 95.0


def _stop_bars():
    """Entry at bars[2].open == 100; bar 3 opens AT the stop (95) and dips to 90 -> fill 95."""
    return [_flat(0, 100.0), _flat(1, 100.0), _flat(2, 100.0), _bar(3, 95.0, 98.0, 90.0, 95.0)]


class _TakeProbe(_OneShotProbe):
    """One long, entry 1.0800 (bars[2].open), take-profit at 1.0900."""

    name = "take_probe"
    stop = 1.0700
    take = 1.0900


def _eurusd_bars():
    """A EURUSD-scale series: entry 1.0800, the next bar trades up to 1.0950 and fills the take."""
    return [_flat(0, 1.0800), _flat(1, 1.0800), _flat(2, 1.0800),
            _bar(3, 1.0900, 1.0950, 1.0900, 1.0900)]


# ------------------------------------------------------- (1) the defect, minimised (RED)


def test_a_price_move_is_multiplied_by_the_contract_size_into_account_currency():
    """THE DEFECT, minimised: the same -5.0 price move must be -500,000 with a 100,000 multiplier.

    Without the multiplier the second run is impossible — `run_e2e` has no way to say that one lot
    is 100,000 units, so an FX book can only ever be priced 100,000x too small.
    """
    base = run_e2e(_StopProbe, _stop_bars(), spread=0.0)
    fx = run_e2e(_StopProbe, _stop_bars(), spread=0.0, contract_size=FX_CONTRACT_SIZE)

    assert base.trades == 1 and fx.trades == 1
    assert abs(base.pnls[0] - (-5.0)) < 1e-9, base.pnls[0]
    assert abs(fx.pnls[0] - (-500_000.0)) < 1e-9, fx.pnls[0]
    assert abs(fx.pnls[0] / base.pnls[0] - FX_CONTRACT_SIZE) < 1e-9


def test_the_default_contract_size_is_one_unit_so_no_existing_measurement_moves():
    """Backward compatibility is a hard requirement: this module is shared by every other unit.

    The default is 1.0 (price units ARE account currency), so `evolve`, `fleet_bench` and every
    mirror that reproduces `run_e2e` keep their exact figures.
    """
    default = run_e2e(_StopProbe, _stop_bars(), spread=0.0)
    explicit = run_e2e(_StopProbe, _stop_bars(), spread=0.0, contract_size=1.0)
    assert default.metrics["contract_size"] == 1.0
    assert default.pnls == explicit.pnls
    assert default.metrics["final_equity"] == explicit.metrics["final_equity"]


def test_the_fx_contract_size_is_the_declared_constant():
    """One standard lot of a 5-digit FX major is 100,000 units — a named constant, not a magic."""
    assert FX_CONTRACT_SIZE == 100_000.0
    # the same arithmetic stated in pips: 1 pip = 0.0001 price = $10 per lot at 100,000 units.
    assert abs(FX_CONTRACT_SIZE * 0.0001 - 10.0) < 1e-9


# ------------------------------------------------------- (2) FX priced in account currency


def test_a_eurusd_take_profit_is_priced_in_account_currency():
    """A 100-pip EURUSD winner (1.0800 -> 1.0900, one lot) is $1,000, net of the declared spread.

    This is the measurement the old harness could not make: it booked $0.01 for the same trade.
    """
    res = run_e2e(_TakeProbe, _eurusd_bars(), spread=0.00012, contract_size=FX_CONTRACT_SIZE)

    assert res.trades == 1
    gross = 0.01 * FX_CONTRACT_SIZE                  # 0.0100 price move x 100,000 units
    cost_per_side = 0.00012 * FX_CONTRACT_SIZE       # 1.2 pips
    assert abs(gross - 1000.0) < 1e-9
    assert abs(cost_per_side - 12.0) < 1e-9
    # the exit leg carries one cost leg; the entry leg was charged when the position opened.
    assert abs(res.pnls[0] - (gross - cost_per_side)) < 1e-9, res.pnls[0]
    assert abs(res.metrics["final_equity"] - (10_000.0 - 2 * cost_per_side + gross)) < 1e-9


def test_the_old_price_only_model_understates_the_same_trade_by_100_000x():
    """The same trade on the SAME bars, priced the old way: $0.01 instead of $1,000."""
    old = run_e2e(_TakeProbe, _eurusd_bars(), spread=0.0)
    new = run_e2e(_TakeProbe, _eurusd_bars(), spread=0.0, contract_size=FX_CONTRACT_SIZE)
    assert abs(old.pnls[0] - 0.01) < 1e-12, old.pnls[0]
    assert abs(new.pnls[0] - 1000.0) < 1e-9, new.pnls[0]
    assert abs(new.pnls[0] / old.pnls[0] - 100_000.0) < 1e-6


def test_the_cost_leg_is_in_account_currency_too():
    """Cost is not exempt: the spread is charged per lot in ACCOUNT currency on both legs."""
    res = run_e2e(_TakeProbe, _eurusd_bars(), spread=0.00012, contract_size=FX_CONTRACT_SIZE)
    assert abs(res.metrics["cost_per_lot_per_side"] - 12.0) < 1e-9
    # entry leg + exit leg, both charged, both at the FX scale.
    assert abs(res.metrics["total_cost"] - 24.0) < 1e-9


# ------------------------------------------------------- (3) the default must not be silent


def test_a_silent_flat_spread_is_refused_when_fx_pricing_is_declared():
    """`spread=None` + an FX contract size raises: the caller must declare the spread.

    The default flat `0.30` is 3,000 pips on EURUSD. Leaving it implicit is what produced the
    whole -8.8% that was once attributed to the strategies.
    """
    with pytest.raises(ConfigError):
        run_e2e(_TakeProbe, _eurusd_bars(), contract_size=FX_CONTRACT_SIZE)


def test_the_legacy_flat_default_is_unchanged_for_unit_multiplier_runs():
    """No spread + the default multiplier is still the legacy 0.30 — existing callers do not move."""
    res = run_e2e(_StopProbe, _stop_bars())
    assert abs(res.pnls[0] - (-5.30)) < 1e-9, res.pnls[0]
    assert abs(res.metrics["spread"] - 0.30) < 1e-12


def test_the_flat_default_alone_turns_a_winner_into_a_loser_on_eurusd():
    """The measured shape of the defect: a +0.01 gross move cannot survive a 0.30 flat 'cost'.

    Under the legacy model the 0.30 spread is 30x the entire price move, so the sign of the book
    is decided by the spread, not by the strategy.
    """
    gross_move = 0.01
    legacy = run_e2e(_TakeProbe, _eurusd_bars())          # no spread declared, no multiplier
    assert legacy.pnls[0] < 0.0, legacy.pnls[0]
    assert abs(legacy.pnls[0] - (gross_move - 0.30)) < 1e-9
    assert 0.30 / gross_move == pytest.approx(30.0)


# ------------------------------------------------------- (4) the result carries its basis


def test_the_result_records_the_pricing_basis_it_was_scored_on():
    """A number that cannot be read without its contract size and spread is not a measurement."""
    res = run_e2e(_TakeProbe, _eurusd_bars(), spread=0.00012, contract_size=FX_CONTRACT_SIZE)
    assert res.metrics["contract_size"] == FX_CONTRACT_SIZE
    assert abs(res.metrics["spread"] - 0.00012) < 1e-15
    assert abs(res.metrics["cost_per_lot_per_side"] - 12.0) < 1e-9


def test_a_non_positive_contract_size_is_refused():
    """A multiplier of 0 or less would silently zero the book — refuse it, never round it."""
    with pytest.raises(ConfigError):
        run_e2e(_TakeProbe, _eurusd_bars(), spread=0.00012, contract_size=0.0)
    with pytest.raises(ConfigError):
        run_e2e(_TakeProbe, _eurusd_bars(), spread=0.00012, contract_size=-100_000.0)
