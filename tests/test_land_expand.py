"""TDD tests for the land-and-expand ladder as executable data.

Written BEFORE the implementation: they must fail first (the module does not
exist yet), then pass once ``land_expand`` ships.

The ladder is data, not prose: every rung is an ``Expansion`` and the chain is
validated mechanically, so a gap or a self-loop is a test failure rather than a
paragraph someone forgot to update.
"""
from __future__ import annotations

import os
import sys

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(_HERE)
for _p in (REPO_ROOT, os.path.join(REPO_ROOT, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# A plain import (NOT importorskip): a missing module must FAIL the suite, not
# silently skip it -- a skip would hide an unimplemented ladder behind a green run.
from mql5bots.evidence import land_expand as le  # noqa: E402


# --------------------------------------------------------------------- shape

def test_expansion_is_frozen():
    with pytest.raises(Exception):
        le.EXPANSIONS[0].signal = "mutated"  # frozen dataclass: must refuse


def test_expansion_fields_are_named_as_specified():
    e = le.Expansion(from_level=1, to_level=2,
                     trigger_artifact="artifact", signal="signal")
    assert (e.from_level, e.to_level, e.trigger_artifact, e.signal) == \
        (1, 2, "artifact", "signal")


# --------------------------------------------------------------------- chain

def test_the_chain_is_contiguous_one_through_seven():
    sources = sorted(e.from_level for e in le.EXPANSIONS)
    targets = sorted(e.to_level for e in le.EXPANSIONS)
    assert sources == [1, 2, 3, 4, 5, 6]
    assert targets == [2, 3, 4, 5, 6, 7]


def test_every_rung_advances_exactly_one_level():
    for e in le.EXPANSIONS:
        assert e.to_level == e.from_level + 1


def test_next_level_walks_the_chain():
    assert le.next_level(1) == 2
    assert le.next_level(2) == 3
    assert le.next_level(3) == 4
    assert le.next_level(4) == 5
    assert le.next_level(5) == 6
    assert le.next_level(6) == 7


def test_next_level_of_the_top_is_none():
    assert le.next_level(7) is None


def test_next_level_of_an_unknown_level_is_none():
    assert le.next_level(99) is None


# --------------------------------------------------------------------- content

def test_every_signal_is_non_empty():
    for e in le.EXPANSIONS:
        assert e.signal.strip(), "rung %s->%s has an empty signal" % (
            e.from_level, e.to_level)


def test_every_trigger_artifact_is_non_empty():
    for e in le.EXPANSIONS:
        assert e.trigger_artifact.strip(), "rung %s->%s has no trigger artifact" % (
            e.from_level, e.to_level)


def test_no_level_maps_to_itself():
    for e in le.EXPANSIONS:
        assert e.from_level != e.to_level


# --------------------------------------------------------------------- validation

def test_validate_chain_accepts_the_shipped_chain():
    assert le.validate_chain() is True


def test_a_chain_missing_a_successor_raises():
    broken = [e for e in le.EXPANSIONS if e.from_level != 3]
    with pytest.raises(Exception):
        le.validate_chain(broken)


def test_a_chain_with_an_empty_trigger_artifact_raises():
    broken = list(le.EXPANSIONS)
    broken[0] = le.Expansion(1, 2, "", "signal")
    with pytest.raises(Exception):
        le.validate_chain(broken)


def test_a_level_twice_as_a_source_raises():
    broken = list(le.EXPANSIONS) + [le.Expansion(2, 3, "artifact", "signal")]
    with pytest.raises(Exception):
        le.validate_chain(broken)


def test_a_self_mapping_rung_raises():
    broken = list(le.EXPANSIONS) + [le.Expansion(2, 2, "artifact", "signal")]
    with pytest.raises(Exception):
        le.validate_chain(broken)
