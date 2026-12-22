"""TDD contract for the commercial pricing ladder — DATA, not prose.

Written before the implementation. The ladder is a fact table: each level states its
price, whether it is sellable, and (when it is not) the exact gate that must be cleared.
An unsellable tier with no gate is a lie by omission, so it raises.
"""
from __future__ import annotations

import pytest

from mql5bots.core import ConfigError
from mql5bots.evidence.pricing import TIERS, Tier, sellable_tiers, validate_ladder


def test_validate_ladder_passes_on_the_shipped_tiers():
    validate_ladder(TIERS)


def test_exactly_eight_tiers_exist():
    assert len(TIERS) == 8
    assert [t.level for t in TIERS] == [1, 2, 3, 4, 5, 6, 7, 8]


def test_unsellable_tier_without_a_gate_raises():
    bad = [
        Tier(level=1, name="Free", price_usd=0.0, sellable=True, gate=None),
        Tier(level=2, name="Ghost", price_usd=None, sellable=False, gate=None),
    ]
    with pytest.raises(ConfigError):
        validate_ladder(bad)


def test_non_monotonic_sellable_price_raises():
    bad = [
        Tier(level=1, name="Free", price_usd=0.0, sellable=True, gate=None),
        Tier(level=2, name="Basic", price_usd=99.0, sellable=True, gate=None),
        Tier(level=3, name="Cheaper", price_usd=39.0, sellable=True, gate=None),
    ]
    with pytest.raises(ConfigError):
        validate_ladder(bad)


def test_negative_price_raises():
    bad = [
        Tier(level=1, name="Free", price_usd=0.0, sellable=True, gate=None),
        Tier(level=2, name="Refund", price_usd=-1.0, sellable=True, gate=None),
    ]
    with pytest.raises(ConfigError):
        validate_ladder(bad)


def test_l7_and_l8_are_both_unsellable_and_both_gated():
    by_level = {t.level: t for t in TIERS}
    for level in (7, 8):
        tier = by_level[level]
        assert tier.sellable is False
        assert tier.price_usd is None
        assert tier.gate


def test_sellable_tiers_are_the_free_through_l5_ladder():
    sellable = sellable_tiers()
    assert [t.level for t in sellable] == [1, 2, 3, 4, 5]
    assert [t.price_usd for t in sellable] == [0.0, 39.0, 69.0, 129.0, 249.0]


def test_l6_is_unsellable_and_names_the_dom_recorder_gate():
    l6 = next(t for t in TIERS if t.level == 6)
    assert l6.sellable is False
    assert l6.gate is not None
    assert "dom" in l6.gate.lower()
    assert "recorder" in l6.gate.lower()


def test_tier_is_frozen():
    tier = TIERS[0]
    with pytest.raises(Exception):
        tier.price_usd = 123.0  # type: ignore[misc]
