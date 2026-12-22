"""TDD tests for the tier gating model. Written BEFORE the implementation.

A tier string is a security-relevant identifier: a typo must raise, never silently
collapse to the lowest (over-expose) or highest (over-grant) tier.
"""
from __future__ import annotations
import pytest

from mql5bots.eval import tiers


# --------------------------------------------------------------- ordering constant
def test_tiers_is_the_declared_order():
    assert tiers.TIERS == ("FREE", "PREMIUM", "DESK")


def test_tiers_is_ordered_low_to_high():
    assert list(tiers.TIERS) == sorted(tiers.TIERS, key=tiers.TIERS.index)


# --------------------------------------------------------------- at_least: every ordered pair
def test_at_least_is_correct_for_every_ordered_pair():
    for tier in tiers.TIERS:
        for required in tiers.TIERS:
            expected = tiers.TIERS.index(tier) >= tiers.TIERS.index(required)
            got = tiers.at_least(tier, required)
            assert got is expected, "at_least(%r, %r) -> %r, expected %r" % (
                tier, required, got, expected)


def test_at_least_returns_a_bool_not_a_truthy_value():
    assert isinstance(tiers.at_least("DESK", "FREE"), bool)
    assert isinstance(tiers.at_least("FREE", "DESK"), bool)


def test_at_least_is_reflexive():
    for tier in tiers.TIERS:
        assert tiers.at_least(tier, tier) is True


def test_at_least_free_does_not_reach_premium_or_desk():
    assert tiers.at_least("FREE", "PREMIUM") is False
    assert tiers.at_least("FREE", "DESK") is False


# --------------------------------------------------------------- visible_items
CATALOGUE = {
    "core_indicators": "FREE",
    "basic_backtest": "FREE",
    "walk_forward": "PREMIUM",
    "monte_carlo": "PREMIUM",
    "fleet_live_execution": "DESK",
    "capital_allocation": "DESK",
}


def test_free_sees_only_free_items():
    assert tiers.visible_items("FREE", CATALOGUE) == [
        "basic_backtest", "core_indicators"]


def test_premium_sees_free_and_premium_but_not_desk():
    assert tiers.visible_items("PREMIUM", CATALOGUE) == [
        "basic_backtest", "core_indicators", "monte_carlo", "walk_forward"]


def test_desk_sees_everything():
    assert tiers.visible_items("DESK", CATALOGUE) == sorted(CATALOGUE)


def test_visible_items_is_a_subset_of_the_catalogue():
    seen = tiers.visible_items("PREMIUM", CATALOGUE)
    assert set(seen) <= set(CATALOGUE)


def test_visible_items_is_deterministic_across_insertion_order():
    shuffled = {k: CATALOGUE[k] for k in reversed(list(CATALOGUE))}
    assert tiers.visible_items("DESK", CATALOGUE) == \
        tiers.visible_items("DESK", shuffled)


def test_visible_items_empty_catalogue_is_empty():
    assert tiers.visible_items("DESK", {}) == []


# --------------------------------------------------------------- unknown tier raises, naming it
@pytest.mark.parametrize("bad", ["FRE", "free", "GOLD", "PREMIUN", "DESKTOP", ""])
def test_at_least_unknown_tier_raises_naming_it(bad):
    with pytest.raises(ValueError) as exc:
        tiers.at_least(bad, "FREE")
    assert bad in str(exc.value)


@pytest.mark.parametrize("bad", ["FRE", "free", "GOLD", "PREMIUN", "DESKTOP", ""])
def test_at_least_unknown_required_raises_naming_it(bad):
    with pytest.raises(ValueError) as exc:
        tiers.at_least("DESK", bad)
    assert bad in str(exc.value)


@pytest.mark.parametrize("bad", ["FRE", "GOLD", "desk", ""])
def test_visible_items_unknown_tier_raises_naming_it(bad):
    with pytest.raises(ValueError) as exc:
        tiers.visible_items(bad, CATALOGUE)
    assert bad in str(exc.value)


def test_visible_items_unknown_catalogue_tier_raises_naming_it():
    bad_catalogue = {"broken_item": "GOLD"}
    with pytest.raises(ValueError) as exc:
        tiers.visible_items("DESK", bad_catalogue)
    assert "GOLD" in str(exc.value)


def test_unknown_tier_never_silently_grants_lowest_or_highest():
    # The whole point: a typo must not behave like FREE (over-expose) ...
    with pytest.raises(ValueError):
        tiers.visible_items("FRE", CATALOGUE)
    # ... nor like DESK (over-grant).
    with pytest.raises(ValueError):
        tiers.visible_items("DESKX", CATALOGUE)
