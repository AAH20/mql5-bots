"""
TDD contract for the on-chart panel text renderer (MT5 panel analogue).

Written before the implementation. This is the interface a UI consumes: a *rendered*
fixed-width layout, not a re-derivation of the numbers. The single invariant that makes a
monospace panel safe to display is that every emitted line is EXACTLY `width` characters —
truncated or padded — so a long label or a missing metric can never shift the border.

Hermetic and stdlib only. No terminal, no fonts, no platform.
"""
from __future__ import annotations

from mql5bots.panel.render import render_panel, render_table

WIDTH = 48


def _lines_widths(lines):
    return [len(line) for line in lines]


def _assert_all_width(lines, width):
    widths = _lines_widths(lines)
    assert widths, "renderer produced no lines"
    assert all(w == width for w in widths), f"ragged panel: {widths}"


# --- render_panel ---------------------------------------------------------------

def test_panel_every_line_is_exactly_width():
    state = {"title": "BOT FLEET", "equity": 10_000.0, "sharpe": None, "trades": 7}
    rows = [("Equity", "equity"), ("Sharpe", "sharpe"), ("Trades", "trades")]
    lines = render_panel(state, rows, WIDTH)
    _assert_all_width(lines, WIDTH)


def test_panel_none_metric_renders_not_measured():
    state = {"title": "PANEL", "sharpe": None}
    rows = [("Sharpe", "sharpe")]
    lines = render_panel(state, rows, WIDTH)
    body = "\n".join(lines)
    assert "NOT MEASURED" in body
    # The literal must be exact and intact on its own line.
    assert any("NOT MEASURED" in line for line in lines)


def test_panel_missing_key_is_not_measured():
    lines = render_panel({"title": "PANEL"}, [("Ghost", "does_not_exist")], WIDTH)
    assert any("NOT MEASURED" in line for line in lines)


def test_panel_long_label_is_truncated_and_line_stays_exact_width():
    long_label = "L" * 200
    state = {"title": "PANEL", "v": 1.0}
    lines = render_panel(state, [(long_label, "v")], WIDTH)
    _assert_all_width(lines, WIDTH)
    body = "\n".join(lines)
    assert "..." in body, "long label must be truncated with an ellipsis"
    assert long_label not in body, "the full 200-char label must not survive"


def test_panel_empty_rows_still_renders_a_bordered_box():
    lines = render_panel({"title": "EMPTY"}, [], WIDTH)
    _assert_all_width(lines, WIDTH)
    assert len(lines) >= 2, "an empty panel is still a bordered box"
    assert lines[0].startswith("+") and lines[0].endswith("+")
    assert lines[-1].startswith("+") and lines[-1].endswith("+")
    assert all(line.startswith("|") or line.startswith("+") for line in lines)


def test_panel_is_deterministic():
    state = {"title": "BOT FLEET", "equity": 10_000.0, "sharpe": None}
    rows = [("Equity", "equity"), ("Sharpe", "sharpe")]
    first = render_panel(state, rows, WIDTH)
    second = render_panel(state, rows, WIDTH)
    assert first == second


def test_panel_accepts_bare_string_rows():
    state = {"title": "PANEL", "equity": 1.0}
    lines = render_panel(state, ["equity"], WIDTH)
    _assert_all_width(lines, WIDTH)
    assert "equity" in "\n".join(lines)


def test_panel_honours_a_range_of_widths():
    state = {"title": "A VERY LONG PANEL TITLE THAT SHOULD NOT BREAK THE BOX", "x": None}
    for width in (12, 20, 33, 48, 80, 200):
        lines = render_panel(state, [("A long metric label here", "x")], width)
        _assert_all_width(lines, width)


# --- render_table ---------------------------------------------------------------

def test_table_every_line_is_exactly_width():
    rows = [["equity", 10_000.0, "OK"], ["sharpe", None, "WARN"]]
    lines = render_table(rows, ["Metric", "Value", "Flag"], WIDTH)
    _assert_all_width(lines, WIDTH)


def test_table_none_cell_renders_not_measured():
    lines = render_table([[None]], ["Metric"], WIDTH)
    _assert_all_width(lines, WIDTH)
    assert any("NOT MEASURED" in line for line in lines)


def test_table_long_cell_is_truncated_and_line_stays_exact_width():
    lines = render_table([["X" * 200]], ["Metric"], WIDTH)
    _assert_all_width(lines, WIDTH)
    assert "..." in "\n".join(lines)


def test_table_empty_rows_still_renders_a_valid_bordered_box():
    lines = render_table([], ["Metric", "Value"], WIDTH)
    _assert_all_width(lines, WIDTH)
    assert lines[0].startswith("+") and lines[0].endswith("+")
    assert lines[-1].startswith("+") and lines[-1].endswith("+")


def test_table_is_deterministic():
    rows = [["equity", 1.0], ["sharpe", None]]
    assert render_table(rows, ["Metric", "Value"], WIDTH) == render_table(
        rows, ["Metric", "Value"], WIDTH
    )


def test_table_honours_a_range_of_widths():
    rows = [["a", "b", "c"], ["d", None, "f"]]
    for width in (13, 24, 48, 80):
        lines = render_table(rows, ["One", "Two", "Three"], width)
        _assert_all_width(lines, width)
