"""
TDD contract for the read-only risk view a panel renders.

Written BEFORE the implementation. The first run is against a STUB that returns
plausible-but-wrong answers (every value 0.0, and format_rows printing "0.00" for a None),
so every assertion below is known to be able to fail — the None paths and the
"distinguishable from 0" test in particular.

THE RULE THIS PINS
------------------
`None` means NOT MEASURED and is never coerced to 0. A value that cannot be computed
(no open positions, a zero stop distance, unknown equity, a missing risk fraction) must
carry value None and render as the explicit token 'NOT MEASURED'. A genuinely computed
zero (e.g. risk 0% of a known equity) is a different claim and renders '0.00'. A reader
must be able to tell "this is zero" from "this was never measured".
"""
from __future__ import annotations

import pytest

from mql5bots.core import Position
from mql5bots.panel.risk_view import (NOT_MEASURED, format_rows, risk_rows)

# --------------------------------------------------------------------------- fixtures


def _pos(lots=0.5, entry=2000.0, side="buy", ticket=1):
    return Position(symbol="FIXTURE", side=side, lots=lots, entry=entry,
                    stop=entry - 10.0, ticket=ticket)


def _labels(rows):
    return [r[0] for r in rows]


def _values(rows):
    return {r[0]: r[1] for r in rows}


EXPECTED_LABELS = ["Risk amount", "Position size", "Exposure", "Margin estimate"]


# --------------------------------------------------------------------------- shape


def test_rows_are_label_value_unit_triples_in_a_stable_order():
    rows = risk_rows(10_000.0, 0.01, 10.0, [_pos()])
    assert _labels(rows) == EXPECTED_LABELS
    for row in rows:
        assert isinstance(row, tuple) and len(row) == 3
        label, value, unit = row
        assert isinstance(label, str) and label
        assert value is None or isinstance(value, float)
        assert isinstance(unit, str) and unit


def test_order_is_stable_across_different_inputs():
    """The panel column order must not depend on which values are measurable."""
    full = risk_rows(10_000.0, 0.01, 10.0, [_pos()])
    empty = risk_rows(None, None, 0.0, [])
    assert _labels(full) == EXPECTED_LABELS
    assert _labels(empty) == EXPECTED_LABELS


# --------------------------------------------------------------------------- happy path


def test_happy_path_computes_every_row():
    """equity 10k, risk 1% -> 100 cash; stop 10 pts -> 10 lots; 0.5 lot @ 2000 -> 1000 exposure."""
    rows = risk_rows(10_000.0, 0.01, 10.0, [_pos(lots=0.5, entry=2000.0)])
    v = _values(rows)
    assert v["Risk amount"] == pytest.approx(100.0)
    assert v["Position size"] == pytest.approx(10.0)
    assert v["Exposure"] == pytest.approx(1_000.0)
    assert v["Margin estimate"] is not None and v["Margin estimate"] > 0.0
    # margin is a fraction of exposure, never larger than it
    assert v["Margin estimate"] < v["Exposure"]


def test_exposure_sums_every_open_position():
    rows = risk_rows(10_000.0, 0.01, 10.0,
                     [_pos(lots=0.5, entry=2000.0), _pos(lots=0.25, entry=1000.0, ticket=2)])
    assert _values(rows)["Exposure"] == pytest.approx(0.5 * 2000.0 + 0.25 * 1000.0)


# --------------------------------------------------------------------------- format_rows


def test_format_rows_renders_none_as_exactly_not_measured():
    out = format_rows([("Risk amount", None, "USD")])
    assert out == [("Risk amount", "NOT MEASURED", "USD")]
    assert out[0][1] == NOT_MEASURED
    assert out[0][1] == "NOT MEASURED"


def test_zero_point_zero_renders_as_0_00_and_is_distinguishable_from_none():
    out = format_rows([("Risk amount", 0.0, "USD"), ("Position size", None, "lots")])
    assert out[0][1] == "0.00"
    assert out[1][1] == "NOT MEASURED"
    assert out[0][1] != out[1][1], "a computed zero must not read like a missing measurement"


def test_format_rows_never_emits_a_bare_zero_for_a_none_value():
    out = format_rows([(lbl, None, "USD") for lbl in EXPECTED_LABELS])
    assert all(cell[1] == NOT_MEASURED for cell in out)
    assert not any(cell[1] in ("0", "0.00", "n/a", "") for cell in out)


def test_format_rows_rounds_numbers_to_two_places():
    out = format_rows([("Exposure", 1234.5, "USD"), ("Risk amount", 100.0, "USD")])
    assert out[0][1] == "1234.50"
    assert out[1][1] == "100.00"


def test_format_rows_preserves_order_and_labels():
    rows = risk_rows(10_000.0, 0.01, 10.0, [])
    out = format_rows(rows)
    assert [c[0] for c in out] == EXPECTED_LABELS
    assert all(c[1] == NOT_MEASURED or c[1].replace(".", "", 1).isdigit() for c in out)


# --------------------------------------------------------------------------- None paths


def test_unknown_equity_makes_risk_amount_not_measured():
    v = _values(risk_rows(None, 0.01, 10.0, [_pos()]))
    assert v["Risk amount"] is None


def test_unknown_equity_makes_position_size_not_measured():
    v = _values(risk_rows(None, 0.01, 10.0, [_pos()]))
    assert v["Position size"] is None


def test_zero_stop_distance_makes_position_size_not_measured():
    v = _values(risk_rows(10_000.0, 0.01, 0.0, [_pos()]))
    assert v["Position size"] is None


def test_missing_stop_distance_makes_position_size_not_measured():
    v = _values(risk_rows(10_000.0, 0.01, None, [_pos()]))
    assert v["Position size"] is None


def test_missing_risk_pct_makes_risk_amount_and_size_not_measured():
    v = _values(risk_rows(10_000.0, None, 10.0, [_pos()]))
    assert v["Risk amount"] is None
    assert v["Position size"] is None


def test_no_open_positions_makes_exposure_not_measured():
    v = _values(risk_rows(10_000.0, 0.01, 10.0, []))
    assert v["Exposure"] is None


def test_no_open_positions_makes_margin_not_measured():
    v = _values(risk_rows(10_000.0, 0.01, 10.0, []))
    assert v["Margin estimate"] is None


def test_none_open_positions_is_the_same_as_empty():
    v = _values(risk_rows(10_000.0, 0.01, 10.0, None))
    assert v["Exposure"] is None
    assert v["Margin estimate"] is None


def test_missing_measurements_are_never_zero():
    """The whole point: an uncomputable row is None, NOT 0.0."""
    v = _values(risk_rows(None, None, 0.0, []))
    assert v["Risk amount"] is None and v["Risk amount"] != 0.0
    assert v["Position size"] is None and v["Position size"] != 0.0
    assert v["Exposure"] is None and v["Exposure"] != 0.0
    assert v["Margin estimate"] is None and v["Margin estimate"] != 0.0


# --------------------------------------------------------------------------- zero vs None


def test_a_computed_zero_is_a_number_not_none():
    """Risk 0% of a KNOWN equity is a real, measured zero — distinct from NOT MEASURED."""
    v = _values(risk_rows(10_000.0, 0.0, 10.0, [_pos()]))
    assert v["Risk amount"] == 0.0
    assert v["Risk amount"] is not None


def test_exposure_is_measurable_even_when_equity_is_unknown():
    """Exposure depends on open positions, not on equity — it must not be dragged to None."""
    v = _values(risk_rows(None, 0.01, 10.0, [_pos(lots=0.5, entry=2000.0)]))
    assert v["Exposure"] == pytest.approx(1_000.0)
    assert v["Margin estimate"] is not None


# --------------------------------------------------------------------------- end-to-end


def test_full_not_measured_case_renders_entirely_as_the_token():
    rows = risk_rows(None, None, 0.0, [])
    out = format_rows(rows)
    assert [c[1] for c in out] == [NOT_MEASURED] * 4


def test_position_may_be_a_mapping():
    """Sibling modules pass plain records too; the view must read lots/entry either way."""
    v = _values(risk_rows(10_000.0, 0.01, 10.0, [{"lots": 0.5, "entry": 2000.0}]))
    assert v["Exposure"] == pytest.approx(1_000.0)
