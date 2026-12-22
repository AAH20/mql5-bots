"""
Tests for the declared parameter search space (evolution/searchspace.py).

Written FIRST (TDD iron law): the module does not exist yet, so the import fails RED.

The defining property of this module is that sampling is driven ENTIRELY by a PASSED
``random.Random`` instance: two runs seeded identically produce byte-identical parameter
sets, and the global ``random`` module is never touched (so parallel evolution runs cannot
bleed into one another).
"""
from __future__ import annotations

import random

import pytest

from mql5bots.core import ConfigError
from mql5bots.evolution.searchspace import Param, SearchSpace


def _space():
    return SearchSpace([
        Param(name="risk_frac", low=0.002, high=0.010, kind="float"),
        Param(name="lookback", low=5.0, high=40.0, kind="float"),
        Param(name="atr_mult", low=0.5, high=3.0, kind="float"),
        Param(name="max_trades", low=1.0, high=10.0, kind="int"),
    ])


# --------------------------------------------------------------------------- validate()

def test_validate_rejects_empty_list():
    with pytest.raises(ConfigError):
        SearchSpace([]).validate()


def test_validate_rejects_low_equal_to_high():
    with pytest.raises(ConfigError):
        SearchSpace([Param(name="x", low=1.0, high=1.0, kind="float")]).validate()


def test_validate_rejects_low_greater_than_high():
    with pytest.raises(ConfigError):
        SearchSpace([Param(name="x", low=2.0, high=1.0, kind="float")]).validate()


def test_validate_rejects_unknown_kind():
    with pytest.raises(ConfigError):
        SearchSpace([Param(name="x", low=0.0, high=1.0, kind="bool")]).validate()


def test_validate_returns_self_and_accepts_a_sound_space():
    space = _space()
    assert space.validate() is space


# ----------------------------------------------------------------------------- sample()

def test_sample_same_seed_is_identical():
    a = _space().sample(random.Random(20261011), 8)
    b = _space().sample(random.Random(20261011), 8)
    assert a == b


def test_sample_different_seed_differs():
    a = _space().sample(random.Random(1), 8)
    b = _space().sample(random.Random(2), 8)
    assert a != b


def test_sample_returns_n_dicts_with_every_param():
    space = _space()
    draws = space.sample(random.Random(7), 5)
    assert len(draws) == 5
    names = {p.name for p in space.params}
    for draw in draws:
        assert isinstance(draw, dict)
        assert set(draw) == names


def test_sampled_values_lie_within_bounds():
    space = _space()
    for draw in space.sample(random.Random(99), 200):
        for p in space.params:
            assert p.low <= draw[p.name] <= p.high


def test_int_params_sample_as_ints():
    space = _space()
    for draw in space.sample(random.Random(3), 50):
        assert isinstance(draw["max_trades"], int)
        assert not isinstance(draw["max_trades"], bool)
        # float kinds stay floats
        assert isinstance(draw["risk_frac"], float)


def test_sample_never_touches_the_global_random_module():
    space = _space()
    random.seed(1234)
    expected = random.random()
    random.seed(1234)
    space.sample(random.Random(1), 10)
    assert random.random() == expected


def test_sample_zero_returns_empty():
    assert _space().sample(random.Random(1), 0) == []


# ------------------------------------------------------------------------------- clip()

def test_clip_brings_out_of_range_value_back_into_range():
    space = _space()
    clipped = space.clip({"risk_frac": 0.5, "lookback": -100.0, "atr_mult": 2.0,
                          "max_trades": 999})
    assert clipped["risk_frac"] == 0.010   # above high -> high
    assert clipped["lookback"] == 5.0      # below low  -> low
    assert clipped["atr_mult"] == 2.0      # in range   -> unchanged
    assert clipped["max_trades"] == 10     # int kind clamps to int high


def test_clip_lower_bound_is_returned_as_int_for_int_kind():
    space = _space()
    clipped = space.clip({"max_trades": -5})
    assert clipped["max_trades"] == 1
    assert isinstance(clipped["max_trades"], int)


def test_clip_does_not_mutate_the_input_dict():
    space = _space()
    original = {"risk_frac": 0.5}
    snapshot = dict(original)
    space.clip(original)
    assert original == snapshot


def test_clip_of_sampled_values_is_a_no_op():
    space = _space()
    for draw in space.sample(random.Random(5), 20):
        assert space.clip(draw) == draw
