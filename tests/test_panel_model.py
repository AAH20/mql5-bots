"""
TDD contract for the on-chart trade panel's PYTHON REFERENCE model.

Written BEFORE the implementation, and first run against a stub whose recompute() returned
0.0 and whose apply_action() returned the same object it was given. Every assertion below
therefore failed on the first run for the right reason (an AssertionError or a
DID-NOT-RAISE failure), never an import error.

What the panel model is:
  * PanelState carries the fields a trader edits in the panel (symbol, risk %, stop
    distance, account equity) plus the derived position size (lots).
  * recompute() turns a risk PERCENTAGE and a stop distance into lots:
        lots = account_equity * (risk_pct / 100) / stop_distance
    (risk_pct is a percentage in (0, 100], so 1.0 means 1% — matching the hand-verified
     "10k equity, 1% risk, 10-point stop -> 10 lots" example in tests/test_risk_governor.py.)
  * apply_action(state, action) folds a UI event into a NEW state. The state passed in is
    NEVER mutated in place, so a rendered frame can be diffed against the previous one.

Every rejection is a loud ConfigError, never a silent clamp: a bad risk %, a non-positive
stop, or lots above the supplied max_lot all fail the same way the rest of the fleet fails.
"""
from __future__ import annotations

import dataclasses

import pytest

from mql5bots.core import ConfigError
from mql5bots.panel.panel_model import PanelAction, PanelState, apply_action


# --------------------------------------------------------------------------- helpers


def _state(**kw):
    base = dict(symbol="EURUSD", risk_pct=1.0, stop_distance=10.0,
                account_equity=10_000.0, lots=0.0)
    base.update(kw)
    return PanelState(**base)


# --------------------------------------------------------------------------- recompute maths


def test_recompute_derives_lots_from_equity_risk_and_stop():
    # 1% of 10,000 = 100 risk cash; 100 / 10 points = 10.00 lots
    s = _state(risk_pct=1.0, stop_distance=10.0, account_equity=10_000.0)
    assert s.recompute() == pytest.approx(10.0)
    assert s.lots == pytest.approx(10.0)


def test_recompute_hand_verified_second_case():
    # 0.5% of 50,000 = 250 risk cash; 250 / 25 points = 10.00 lots
    s = _state(risk_pct=0.5, stop_distance=25.0, account_equity=50_000.0)
    assert s.recompute() == pytest.approx(10.0)


def test_recompute_hand_verified_third_case():
    # 2% of 2,000 = 40 risk cash; 40 / 40 points = 1.00 lot
    s = _state(risk_pct=2.0, stop_distance=40.0, account_equity=2_000.0)
    assert s.recompute() == pytest.approx(1.0)


def test_recompute_rounds_to_two_decimals():
    # 1% of 10,000 = 100; 100 / 3 = 33.333... -> 33.33 (broker lot step)
    s = _state(risk_pct=1.0, stop_distance=3.0, account_equity=10_000.0)
    assert s.recompute() == pytest.approx(33.33)


def test_recompute_accepts_the_100_percent_boundary():
    # the upper bound is inclusive: 100% of 10,000 = 10,000; / 10 = 1000.00 lots
    s = _state(risk_pct=100.0, stop_distance=10.0, account_equity=10_000.0)
    assert s.recompute() == pytest.approx(1000.0)


def test_recompute_returns_the_value_it_stores():
    s = _state(risk_pct=1.0, stop_distance=10.0, account_equity=10_000.0)
    returned = s.recompute()
    assert returned == s.lots


# --------------------------------------------------------------------------- recompute rejections


def test_recompute_rejects_zero_risk_pct():
    with pytest.raises(ConfigError):
        _state(risk_pct=0.0).recompute()


def test_recompute_rejects_negative_risk_pct():
    with pytest.raises(ConfigError):
        _state(risk_pct=-1.0).recompute()


def test_recompute_rejects_risk_pct_above_100():
    with pytest.raises(ConfigError):
        _state(risk_pct=100.01).recompute()


def test_recompute_rejects_zero_stop_distance():
    with pytest.raises(ConfigError):
        _state(stop_distance=0.0).recompute()


def test_recompute_rejects_negative_stop_distance():
    with pytest.raises(ConfigError):
        _state(stop_distance=-5.0).recompute()


def test_recompute_rejects_lots_above_supplied_max_lot():
    # computes 10.00 lots, max_lot 1.5 supplied -> reject, never silently clamp
    s = _state(risk_pct=1.0, stop_distance=10.0, account_equity=10_000.0)
    with pytest.raises(ConfigError):
        s.recompute(max_lot=1.5)


def test_recompute_does_not_touch_lots_when_it_rejects():
    s = _state(lots=7.0, risk_pct=1.0, stop_distance=10.0, account_equity=10_000.0)
    with pytest.raises(ConfigError):
        s.recompute(max_lot=1.5)
    assert s.lots == pytest.approx(7.0)


def test_recompute_allows_lots_equal_to_max_lot():
    # the cap is inclusive: exactly 10 lots against max_lot 10 is allowed
    s = _state(risk_pct=1.0, stop_distance=10.0, account_equity=10_000.0)
    assert s.recompute(max_lot=10.0) == pytest.approx(10.0)


# --------------------------------------------------------------------------- apply_action


def test_apply_action_set_risk_returns_a_new_sized_state():
    s = _state(risk_pct=1.0, stop_distance=10.0, account_equity=10_000.0)
    s.recompute()
    new = apply_action(s, PanelAction("set_risk", {"risk_pct": 2.0}))
    assert isinstance(new, PanelState)
    assert new is not s
    assert new.risk_pct == pytest.approx(2.0)
    # 2% of 10,000 = 200; / 10 = 20.00 lots
    assert new.lots == pytest.approx(20.0)


def test_apply_action_set_stop_returns_a_new_sized_state():
    s = _state(risk_pct=1.0, stop_distance=10.0, account_equity=10_000.0)
    new = apply_action(s, PanelAction("set_stop", {"stop_distance": 20.0}))
    assert new is not s
    assert new.stop_distance == pytest.approx(20.0)
    # 1% of 10,000 = 100; / 20 = 5.00 lots
    assert new.lots == pytest.approx(5.0)


def test_apply_action_place_commits_the_sized_lots():
    s = _state(risk_pct=1.0, stop_distance=10.0, account_equity=10_000.0, lots=0.0)
    new = apply_action(s, PanelAction("place"))
    assert new is not s
    assert new.lots == pytest.approx(10.0)


def test_apply_action_close_zeroes_lots_and_keeps_the_setup():
    s = _state(risk_pct=1.0, stop_distance=10.0, account_equity=10_000.0, lots=10.0)
    new = apply_action(s, PanelAction("close"))
    assert new is not s
    assert new.lots == 0.0
    assert new.risk_pct == pytest.approx(1.0)
    assert new.stop_distance == pytest.approx(10.0)


def test_apply_action_toggle_flips_enabled_without_touching_lots():
    s = _state(lots=10.0)
    off = apply_action(s, PanelAction("toggle"))
    assert off is not s
    assert off.enabled is False
    assert off.lots == pytest.approx(10.0)
    on = apply_action(off, PanelAction("toggle"))
    assert on.enabled is True


def test_apply_action_leaves_the_original_untouched():
    s = _state(risk_pct=1.0, stop_distance=10.0, account_equity=10_000.0)
    s.recompute()
    before = dataclasses.asdict(s)
    apply_action(s, PanelAction("set_risk", {"risk_pct": 5.0}))
    apply_action(s, PanelAction("set_stop", {"stop_distance": 3.0}))
    apply_action(s, PanelAction("place"))
    apply_action(s, PanelAction("close"))
    apply_action(s, PanelAction("toggle"))
    assert dataclasses.asdict(s) == before
    assert s.risk_pct == pytest.approx(1.0)
    assert s.stop_distance == pytest.approx(10.0)
    assert s.lots == pytest.approx(10.0)
    assert s.enabled is True


def test_apply_action_rejection_leaves_the_original_untouched():
    s = _state(risk_pct=1.0)
    s.recompute()
    before = dataclasses.asdict(s)
    with pytest.raises(ConfigError):
        apply_action(s, PanelAction("set_risk", {"risk_pct": 0.0}))
    assert dataclasses.asdict(s) == before


def test_actions_preserve_the_symbol():
    s = _state(symbol="XAUUSD")
    assert apply_action(s, PanelAction("close")).symbol == "XAUUSD"
    assert apply_action(s, PanelAction("toggle")).symbol == "XAUUSD"


# --------------------------------------------------------------------------- apply_action rejections


def test_apply_action_rejects_set_risk_out_of_range():
    s = _state()
    with pytest.raises(ConfigError):
        apply_action(s, PanelAction("set_risk", {"risk_pct": 0.0}))
    with pytest.raises(ConfigError):
        apply_action(s, PanelAction("set_risk", {"risk_pct": 150.0}))


def test_apply_action_rejects_set_stop_non_positive():
    s = _state()
    with pytest.raises(ConfigError):
        apply_action(s, PanelAction("set_stop", {"stop_distance": 0.0}))
    with pytest.raises(ConfigError):
        apply_action(s, PanelAction("set_stop", {"stop_distance": -1.0}))


def test_apply_action_rejects_lots_above_supplied_max_lot():
    # 5% of 100,000 = 5,000; / 10 = 500 lots, far above the supplied max_lot of 1.5
    s = _state(risk_pct=5.0, stop_distance=10.0, account_equity=100_000.0)
    with pytest.raises(ConfigError):
        apply_action(s, PanelAction("place"), max_lot=1.5)


def test_apply_action_never_lets_lots_exceed_max_lot():
    s = _state(risk_pct=1.0, stop_distance=10.0, account_equity=10_000.0)
    new = apply_action(s, PanelAction("place"), max_lot=20.0)
    assert new.lots <= 20.0
    assert new.lots == pytest.approx(10.0)
    # raising risk past the cap is rejected outright, so lots can never cross it
    with pytest.raises(ConfigError):
        apply_action(s, PanelAction("set_risk", {"risk_pct": 50.0}), max_lot=20.0)


def test_apply_action_requires_the_payload_key():
    s = _state()
    with pytest.raises(ConfigError):
        apply_action(s, PanelAction("set_risk", {}))
    with pytest.raises(ConfigError):
        apply_action(s, PanelAction("set_stop", {}))


def test_place_requires_the_panel_to_be_enabled():
    s = _state()
    off = apply_action(s, PanelAction("toggle"))
    assert off.enabled is False
    with pytest.raises(ConfigError):
        apply_action(off, PanelAction("place"))


# --------------------------------------------------------------------------- PanelAction shape


def test_panel_action_rejects_an_unknown_action_name():
    with pytest.raises(ConfigError):
        PanelAction("bogus")


def test_panel_action_is_frozen():
    a = PanelAction("close")
    with pytest.raises(dataclasses.FrozenInstanceError):
        a.action = "place"   # type: ignore[misc]
