"""TDD tests for the roadmap GATES (L7 and L8) — written BEFORE the implementation.

The subject is a hard honesty constraint, not a feature: an unsellable roadmap tier
must be unable to be quietly marketed. These tests pin that:

  * L7 and L8 are both unsellable and not present;
  * ``missing`` names every required-but-absent item, exactly;
  * ``assert_not_sellable`` raises the moment a gate is flipped sellable;
  * no gate states a latency figure as a measured fact;
  * every note that mentions latency states the layer or says it is unmeasured.

A missing module must FAIL loudly, so ``gates`` is imported directly, never skipped.
"""
from __future__ import annotations

import dataclasses
import os
import re
import sys

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(_HERE)
for _p in (REPO_ROOT, os.path.join(REPO_ROOT, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from mql5bots.evidence import gates  # noqa: E402  (hard import: missing module must FAIL)

L7_REQUIRED = (
    "colocation",
    "wire-latency measurement",
    "tick-to-trade measurement",
    "live track record",
)
L8_REQUIRED = (
    "recorded DOM history",
    "queue-position semantics",
)


# --------------------------------------------------------------------- shape
def test_gate_is_frozen():
    g = gates.Gate("L9", "Test", ("a",), False, False, "note")
    with pytest.raises(Exception):
        g.sellable = True


def test_gates_covers_exactly_l7_and_l8():
    assert gates.levels() == ["L7", "L8"]
    assert set(gates.GATED_LEVELS) == {"L7", "L8"}


def test_gate_is_addressable_by_string_int_and_case():
    for key in ("L7", "l7", 7):
        assert gates.gate(key).level == "L7"


def test_unknown_level_raises_rather_than_reading_as_unsellable():
    with pytest.raises(Exception):
        gates.is_sellable("L99")
    with pytest.raises(Exception):
        gates.missing("L99")


# --------------------------------------------------------------------- the gate
def test_l7_and_l8_are_both_unsellable():
    assert gates.is_sellable("L7") is False
    assert gates.is_sellable("L8") is False


def test_every_gated_tier_is_marked_not_present_and_not_sellable():
    assert gates.GATES, "there must be at least one gated tier"
    for g in gates.GATES:
        assert g.present is False, g.level
        assert g.sellable is False, g.level


def test_l7_required_items_are_exactly_the_named_four():
    assert tuple(gates.gate("L7").required) == L7_REQUIRED


def test_l8_required_items_are_exactly_the_named_two():
    assert tuple(gates.gate("L8").required) == L8_REQUIRED


# --------------------------------------------------------------------- missing
def test_missing_names_every_required_but_absent_item_for_l7():
    assert sorted(gates.missing("L7")) == sorted(L7_REQUIRED)
    assert len(gates.missing("L7")) == len(L7_REQUIRED)


def test_missing_names_every_required_but_absent_item_for_l8():
    assert sorted(gates.missing("L8")) == sorted(L8_REQUIRED)


def test_missing_is_empty_when_every_requirement_is_present():
    complete = gates.Gate("L7", "Whales / Family Office", L7_REQUIRED, True, True, "note")
    assert complete.missing() == []


def test_missing_returns_a_copy_not_the_gate_internals():
    got = gates.missing("L7")
    got.append("injected")
    assert "injected" not in gates.missing("L7")


# --------------------------------------------------------------------- assert
def test_assert_not_sellable_is_silent_for_the_real_gates():
    assert gates.assert_not_sellable("L7") is None
    assert gates.assert_not_sellable("L8") is None


def test_gate_error_is_a_config_error():
    assert issubclass(gates.GateError, gates.ConfigError)


@pytest.fixture
def flipped_sellable(monkeypatch):
    """Flip L7 to sellable in the registry, as a marketing shortcut would."""
    flipped = dataclasses.replace(gates.gate("L7"), sellable=True)
    monkeypatch.setattr(gates, "GATES", [flipped])
    return flipped


def test_flipping_a_gate_sellable_is_visible(flipped_sellable):
    assert gates.is_sellable("L7") is True


def test_assert_not_sellable_raises_when_a_gate_is_flipped_sellable(flipped_sellable):
    with pytest.raises(gates.GateError):
        gates.assert_not_sellable("L7")


def test_assert_not_sellable_raises_for_a_flipped_gate_object_too(flipped_sellable):
    with pytest.raises(gates.GateError):
        gates.assert_not_sellable(flipped_sellable)


def test_the_gate_error_names_the_missing_requirements(flipped_sellable):
    with pytest.raises(gates.GateError) as exc:
        gates.assert_not_sellable("L7")
    message = str(exc.value)
    assert "L7" in message
    assert "colocation" in message


# --------------------------------------------------------------------- honesty
# A latency figure is a number carrying a latency unit (ms/us/ns/...).
_LATENCY_FIGURE = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:ms|us|\u00b5s|ns|milliseconds?|microseconds?|nanoseconds?|seconds?)\b",
    re.I,
)
# A latency statement is disclaimed when it is framed as not-a-measurement.
_DISCLAIMER = re.compile(
    r"(unmeasured|not measured|never measured|no measurement|absent|not a measurement)",
    re.I,
)
# Naming the layer (software-path, wire, NIC, exchange) also disclaims it.
_LAYER_TOKEN = re.compile(
    r"(software[- ]path|\bwire\b|\bnic\b|\bexchange\b|tick-to-trade)", re.I
)


def test_no_gate_claims_a_latency_figure_as_measured():
    for g in gates.GATES:
        for m in _LATENCY_FIGURE.finditer(g.note):
            window = g.note[max(0, m.start() - 80):m.end() + 80]
            assert _DISCLAIMER.search(window), (
                "gate %s states a latency figure %r without marking it unmeasured: %r"
                % (g.level, m.group(0), g.note)
            )


def test_every_note_that_mentions_latency_states_the_layer_or_says_unmeasured():
    mentioned = 0
    for g in gates.GATES:
        note = g.note.lower()
        if "latency" not in note:
            continue
        mentioned += 1
        assert _LAYER_TOKEN.search(note) or _DISCLAIMER.search(note), (
            "gate %s mentions latency but names no layer and does not call it "
            "unmeasured: %r" % (g.level, g.note)
        )
    assert mentioned >= 1, "at least one gate must discuss latency"


def test_l7_note_records_colocation_and_wire_latency_as_absent():
    note = gates.gate("L7").note.lower()
    assert "colocation" in note
    assert "wire" in note
    assert "unmeasured" in note


def test_l8_note_records_quote_ladder_as_a_measured_loser_and_zero_trades():
    note = gates.gate("L8").note.lower()
    assert "quote_ladder" in note
    assert "measured loser" in note
    assert "-20.02%" in note
    assert "zero trades" in note
    assert "close-only" in note
